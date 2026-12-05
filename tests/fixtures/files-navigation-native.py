"""One actual Downloads click and a readable Details view in disposable Files."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.test import private_session, stop
from tests.native_archive_session import desktop
from tests.test_files_navigation import places, repair_downloads, details_layout


def wait(check, timeout=15):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = check()
        if value:
            return value
        time.sleep(.04)
    raise AssertionError('Native Files navigation did not finish')


def main(output):
    output.mkdir(parents=True, exist_ok=True)
    with private_session() as env, patch.dict(os.environ, env, clear=True), desktop():
        home, config, data = (Path(os.environ[key]) for key in ('HOME', 'XDG_CONFIG_HOME', 'XDG_DATA_HOME'))
        os.environ.update(TMPDIR=os.environ['XDG_RUNTIME_DIR'], QT_LINUX_ACCESSIBILITY_ALWAYS_ON='1',
            QT_ACCESSIBILITY='1', NO_AT_BRIDGE='0', LANG='C.UTF-8', LC_ALL='C.UTF-8', LANGUAGE='en_US:en')
        for folder in ('Desktop', 'Downloads'):
            (home / folder).mkdir()
        (home / 'Desktop/desktop-only.txt').write_text('Leave this file here.')
        (home / 'Downloads/download-only.txt').write_text('A downloaded document.')
        (home / 'Downloads/Designs').mkdir()
        (config / 'user-dirs.dirs').write_text('XDG_DESKTOP_DIR="$HOME/Desktop"\nXDG_DOWNLOAD_DIR="$HOME/Downloads"\n')
        # Reproduce the old Desktop redirect, including a localized label.
        bookmark = data / 'user-places.xbel'
        bookmark.write_text(places((home / 'Desktop').as_uri()).replace('<title>Downloads</title>', '<title>Personal bookmark</title>').replace('Hämtningar', 'Downloads'))
        assert repair_downloads(bookmark, home / 'Downloads')
        details_layout(data, config, force=True)
        import dbus
        bus = dbus.SessionBus()
        with (output / 'native.log').open('w') as log:
            bridge = subprocess.Popen(['/usr/libexec/at-spi-bus-launcher', '--launch-immediately'],
                stdout=log, stderr=log, start_new_session=True)
            app = None
            try:
                wait(lambda: bus.name_has_owner('org.a11y.Bus'))
                os.environ['AT_SPI_BUS_ADDRESS'] = str(bus.get_object('org.a11y.Bus', '/org/a11y/bus').GetAddress(dbus_interface='org.a11y.Bus'))
                import pyatspi
                root = pyatspi.Registry.getDesktop(0)
                def find(name):
                    stack = [root]; seen = 0
                    while stack and seen < 2000:
                        node = stack.pop(); seen += 1
                        try:
                            if node.name == name and node.getState().contains(pyatspi.STATE_SHOWING):
                                bounds = node.queryComponent().getExtents(pyatspi.DESKTOP_COORDS)
                                if bounds.width > 0 and bounds.height > 0:
                                    return bounds
                            stack.extend(node[i] for i in reversed(range(min(node.childCount, 200))))
                        except Exception:
                            continue
                app = subprocess.Popen(['dolphin', '--new-window', str(home / 'Desktop')], stdout=log, stderr=log, start_new_session=True)
                wait(lambda: find('desktop-only.txt'))
                windows = wait(lambda: subprocess.run(['xdotool', 'search', '--onlyvisible', '--pid', str(app.pid)], capture_output=True, text=True).stdout.splitlines())
                subprocess.run(['xdotool', 'windowfocus', '--sync', windows[0]], check=True)
                bounds = wait(lambda: find('Downloads'))
                # The first Places item's accessible rectangle includes its
                # section heading. Click within the lower (item) part.
                subprocess.run(['xdotool', 'mousemove', str(bounds.x + bounds.width // 2), str(bounds.y + bounds.height * 3 // 4), 'click', '1'], check=True)
                time.sleep(.8)
                subprocess.run([sys.executable, '-c',
                    'from PySide6.QtGui import QGuiApplication;import sys;a=QGuiApplication([]);'
                    'assert a.primaryScreen().grabWindow(int(sys.argv[1])).save(sys.argv[2])',
                    windows[0], str(output / 'after-click.png')], check=True)
                (output / 'places.xbel').write_text(bookmark.read_text())
                wait(lambda: find('download-only.txt'))
                assert not find('desktop-only.txt'), 'Downloads still displays Desktop contents'
                tree = []
                def inspect(node, depth=0):
                    if depth > 16 or len(tree) > 2000: return
                    try:
                        tree.append([node.name, node.getRoleName(), node.getState().contains(pyatspi.STATE_CHECKED)])
                        for i in range(min(node.childCount, 200)): inspect(node[i], depth+1)
                    except Exception: pass
                inspect(root)
                (output / 'accessibility.json').write_text(json.dumps(tree, indent=2))
                columns = ['Name', 'Size', 'Type', 'Modified']
                # Dolphin's painted column headers have no AT-SPI nodes. Its
                # actual native view/column actions expose their checked state.
                checked = {name for name, role, selected in tree if selected}
                assert 'Details' in checked, checked
                assert {'Size', 'Type', 'Modified'} <= checked, checked
                subprocess.run([sys.executable, '-c',
                    'from PySide6.QtGui import QGuiApplication;import sys;a=QGuiApplication([]);'
                    'assert a.primaryScreen().grabWindow(int(sys.argv[1])).save(sys.argv[2])',
                    windows[0], str(output / 'downloads.png')], check=True)
                assert (home / 'Desktop/desktop-only.txt').read_text() == 'Leave this file here.'
                result = dict(all_passed=True, downloads_clicks=1, desktop_unchanged=True, columns=columns,
                    scope='Actual Dolphin, private X server and accessibility bus, disposable profile')
                (output / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
                print(json.dumps(result))
            finally:
                if app is not None:
                    stop(app)
                stop(bridge)


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve())
