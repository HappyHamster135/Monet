"""Contrast of rendered notch-settings controls in both Monet appearances."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'linux/share/monet/utilities'))
try:
    from PySide6.QtGui import QPalette
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QLabel, QMainWindow, QPushButton, QVBoxLayout, QWidget
    from notch_settings_style import apply_style
    from shortcut_capture import ShortcutCapture
except ImportError as error:
    raise unittest.SkipTest("requires PySide6 and the desktop runtime") from error


def luminance(color):
    values = (color.redF(), color.greenF(), color.blueF())
    linear = [value / 12.92 if value <= .04045 else ((value + .055) / 1.055) ** 2.4 for value in values]
    return sum(value * weight for value, weight in zip(linear, (.2126, .7152, .0722)))


def contrast(first, second):
    low, high = sorted((luminance(first), luminance(second)))
    return (high + .05) / (low + .05)


class SettingsContrast(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = QMainWindow()
        self.page = QWidget()
        self.page.setObjectName('settingsPage')
        self.window.setCentralWidget(self.page)
        self.box = QVBoxLayout(self.page)
        self.window.resize(440, 300)

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        QTest.qWait(10)

    def render(self, widget, dark):
        apply_style(self.window, dark)
        self.window.show()
        self.page.setFocus()
        QTest.qWait(30)
        image = widget.grab().toImage()
        # Selected choices align their text at the left. Sample above the
        # glyphs, away from both text and rounded border antialiasing.
        background = image.pixelColor(image.width() // 2, 5)
        return image, background

    def test_enabled_button_text_has_contrast_on_its_actual_background(self):
        # Primary fills, selected text and destructive actions use different
        # treatments. Test the resolved Qt palette against the painted surface.
        for kind in ('primary', 'choice', 'danger'):
            button = QPushButton('MMMM ' + kind)
            button.setProperty(kind, True)
            if kind == 'choice':
                button.setCheckable(True)
                button.setChecked(True)
            self.box.addWidget(button)
            for dark in (False, True):
                with self.subTest(kind=kind, dark=dark):
                    image, background = self.render(button, dark)
                    pixels = [image.pixelColor(x, y)
                              for y in range(12, image.height() - 12)
                              for x in range(20, image.width() - 20)]
                    foreground = max(pixels, key=lambda pixel: contrast(pixel, background))
                    self.assertGreaterEqual(contrast(foreground, background), 4.5,
                                            (foreground.name(), background.name()))
            self.box.removeWidget(button)
            button.hide()
            button.deleteLater()

    def test_muted_sidebar_text_remains_readable(self):
        label = QLabel('Secondary information')
        label.setProperty('muted', True)
        self.box.addWidget(label)
        for dark in (False, True):
            with self.subTest(dark=dark):
                self.render(label, dark)
                # Labels are transparent, with the window/sidebar below them.
                background = self.window.grab().toImage().pixelColor(2, 2)
                self.assertGreaterEqual(contrast(label.palette().color(QPalette.WindowText), background), 4.5)

    def test_recording_prompt_paints_readable_ink(self):
        recorder = ShortcutCapture()
        self.box.addWidget(recorder)
        # No global input capture is needed to qualify this visual state.
        recorder.recording = True
        recorder.setProperty('recording', True)
        recorder.setText('Press your shortcut…')
        for dark in (False, True):
            with self.subTest(dark=dark):
                image, background = self.render(recorder, dark)
                pixels = [image.pixelColor(x, y)
                          for y in range(10, image.height() - 10)
                          for x in range(20, image.width() - 20)]
                # Use the strongest interior text pixel; antialiasing pixels
                # can be weaker, but even solid glyph interiors must qualify.
                strongest = max(contrast(pixel, background) for pixel in pixels)
                self.assertGreaterEqual(strongest, 4.5)
        recorder.recording = False
