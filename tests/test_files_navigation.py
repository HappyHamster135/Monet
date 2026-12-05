"""Keep Files' native Places bookmark and details defaults consistent."""
import os
import importlib.util
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'linux/share/monet'))
from monet_files.navigation import repair_downloads, details_layout


def places(destination):
    return '''<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE xbel>
<xbel xmlns:bookmark="http://www.freedesktop.org/standards/desktop-bookmarks">
<!-- Keep my labels and metadata -->
<bookmark href="''' + destination + '''"><title>Hämtningar</title><info>
<metadata owner="http://freedesktop.org"><bookmark:icon name="folder-downloads"/></metadata>
<metadata owner="http://www.kde.org"><ID>original-id</ID><isSystemItem>true</isSystemItem><isHidden>false</isHidden></metadata>
</info></bookmark>
<bookmark href="file:///keep"><title>Downloads</title><info>
<metadata owner="http://freedesktop.org"><bookmark:icon name="folder-downloads"/></metadata>
</info></bookmark></xbel>'''


class Bookmarks(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / 'user-places.xbel'
        self.target = self.root / 'Incoming & å'

    def test_only_builtin_location_changes_and_the_repair_is_idempotent(self):
        original = places('file:///Desktop')
        self.path.write_text(original); self.path.chmod(0o640)
        self.assertTrue(repair_downloads(self.path, self.target))
        self.assertEqual(self.path.read_text(), original.replace('file:///Desktop', self.target.as_uri()))
        self.assertEqual(ET.fromstring(self.path.read_text()).find('bookmark').get('href'), self.target.as_uri())
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o640)
        before = self.path.stat().st_mtime_ns
        self.assertFalse(repair_downloads(self.path, self.target))
        self.assertEqual(self.path.stat().st_mtime_ns, before)
        self.assertFalse(self.target.exists())  # A repair never moves or creates personal files.

    def test_desktop_and_custom_bookmarks_remain_unchanged(self):
        original = places('file:///Desktop').replace('folder-downloads', 'user-desktop', 1)
        self.path.write_text(original)
        self.assertFalse(repair_downloads(self.path, self.target))
        self.assertEqual(self.path.read_text(), original)

    def test_missing_malformed_and_symlinked_lists_are_not_replaced(self):
        self.assertFalse(repair_downloads(self.path, self.target))
        self.path.write_text('<xbel>unfinished')
        with self.assertRaises(ValueError): repair_downloads(self.path, self.target)
        self.assertEqual(self.path.read_text(), '<xbel>unfinished')
        real = self.root / 'real'; self.path.rename(real); self.path.symlink_to(real)
        with self.assertRaises(ValueError): repair_downloads(self.path, self.target)
        self.assertTrue(self.path.is_symlink())

    def test_a_concurrent_kde_save_is_reloaded_and_kept(self):
        self.path.write_text(places('file:///Desktop'))
        read_bytes = Path.read_bytes
        calls = 0
        def changed(path):
            nonlocal calls
            if path == self.path and calls == 0:
                calls += 1
                path.write_text(path.read_text().replace('original-id', 'KDE-added-metadata'))
            return read_bytes(path)
        with patch.object(Path, 'read_bytes', changed):
            self.assertTrue(repair_downloads(self.path, self.target))
        self.assertIn('KDE-added-metadata', self.path.read_text())
        self.assertEqual(list(self.root.glob('.monet-places-*')), [])


@unittest.skipUnless(shutil.which('kwriteconfig6') and shutil.which('kreadconfig6'), 'native KDE config tools')
class Details(unittest.TestCase):
    def test_native_config_preserves_chosen_views_and_supports_explicit_preset(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); data, config = root / 'data', root / 'config'; config.mkdir()
            self.assertTrue(details_layout(data, config))
            view = data / 'dolphin/view_properties/global/.directory'
            def read(file, group, key):
                return subprocess.check_output(['kreadconfig6', '--file', str(file), '--group', group, '--key', key], text=True).strip()
            self.assertEqual(read(view, 'Dolphin', 'ViewMode'), '1')
            self.assertEqual(read(view, 'Dolphin', 'VisibleRoles'), 'Details_text,Details_size,Details_type,Details_modificationtime,CustomizedDetails')
            view.write_text('[Dolphin]\nVersion=4\nViewMode=0\n[Desktop Entry]\nIcon=custom-folder\n')
            self.assertFalse(details_layout(data, config))
            self.assertEqual(read(view, 'Dolphin', 'ViewMode'), '0')
            self.assertTrue(details_layout(data, config, force=True))
            self.assertEqual(read(view, 'Dolphin', 'ViewMode'), '1')
            self.assertEqual(read(view, 'Desktop Entry', 'Icon'), 'custom-folder')
            self.assertEqual(read(config / 'dolphinrc', 'DetailsMode', 'ExpandableFolders'), 'false')
            # A choice saved as native metadata must also survive ordinary login.
            view.unlink()
            os.setxattr(view.parent, 'user.kde.fm.viewproperties#1', b'[Dolphin]\nVersion=4\nViewMode=0\n')
            self.assertFalse(details_layout(data, config))
            self.assertFalse(view.exists())

    def test_failed_config_write_leaves_existing_layout_untouched(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); view = root / 'dolphin/view_properties/global/.directory'
            view.parent.mkdir(parents=True); view.write_text('[Dolphin]\nViewMode=0\n')
            with patch('monet_files.navigation.subprocess.run', side_effect=subprocess.CalledProcessError(1, 'kwriteconfig6')):
                with self.assertRaises(subprocess.CalledProcessError): details_layout(root, root, force=True)
            self.assertEqual(view.read_text(), '[Dolphin]\nViewMode=0\n')
            self.assertEqual(list(view.parent.glob('.monet-view-*')), [])


@unittest.skipUnless(all(shutil.which(name) for name in ('dolphin', 'Xvfb', 'xdotool'))
                     and importlib.util.find_spec('pyatspi'), 'native Files accessibility runtime')
class NativeNavigation(unittest.TestCase):
    def test_one_downloads_click_and_real_details_view(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            log = root / 'fixture.log'
            with log.open('w') as stream:
                result = subprocess.run([sys.executable, str(ROOT / 'tests/fixtures/files-navigation-native.py'), str(root / 'files')],
                    stdout=stream, stderr=stream, timeout=60)
            self.assertEqual(result.returncode, 0, log.read_text())
