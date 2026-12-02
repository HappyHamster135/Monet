"""Qualify the actual widget configuration host, including compiled applets."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

@unittest.skipUnless(os.environ.get('MONET_INLINE_SETTINGS_FIXTURE'), 'native inline widget settings fixture')
class InlineWidgetSettings(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('MONET_PANEL_EDITOR_BUNDLE') and shutil.which('orca'),
                         'native editor bundle and Orca screen reader')
    def test_keyboard_history_and_layouts_are_exposed_to_orca(self):
        with tempfile.TemporaryDirectory(prefix='monet-editor-accessibility-') as output:
            try:
                subprocess.run([sys.executable, str(ROOT/'tests/fixtures/editor-accessibility.py'), output],
                               check=True, timeout=180)
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
                for name in ('failure-tree.json', 'session.log', 'speech.txt', 'orca.log'):
                    path = Path(output)/name
                    if path.exists():
                        print(path.read_text()[-6000:], file=sys.stderr)
                raise

    def test_native_widget_pages_save_in_one_window_and_follow_restore(self):
        with tempfile.TemporaryDirectory(prefix='monet-inline-settings-') as output:
            subprocess.run([sys.executable, str(ROOT/'tests/fixtures/inline-widget-settings.py'), output], check=True, timeout=60)

    @unittest.skipUnless(os.environ.get('MONET_PANEL_EDITOR_BUNDLE'), 'native inline widget settings bundle')
    def test_live_plasma_opens_and_closes_compiled_tray_settings(self):
        with tempfile.TemporaryDirectory(prefix='monet-live-editor-') as output:
            subprocess.run([sys.executable, str(ROOT/'tests/fixtures/panel-editor-live.py'), output], check=True, timeout=90)
