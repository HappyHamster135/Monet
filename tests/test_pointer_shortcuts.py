"""Record real input, preserve existing bindings, and keep ordinary scrolling untouched."""
import sys
from pathlib import Path
import unittest
from unittest.mock import patch, MagicMock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'linux/share/monet/utilities'))
try:
    from PySide6.QtCore import Qt, QPoint, QPointF, QSettings
    from PySide6.QtGui import QKeySequence, QWheelEvent
    from PySide6.QtWidgets import QApplication
    from PySide6.QtTest import QTest
    from shortcut_capture import ShortcutCapture
    import pointer_shortcuts as pointer
except ImportError as error:
    raise unittest.SkipTest("requires PySide6 and the desktop runtime") from error


class Capture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        self.api=MagicMock();self.enterContext(patch('shortcut_capture.registry',return_value=self.api))
        self.enterContext(patch('pointer_shortcuts.capture'))
        self.button=ShortcutCapture(mouse=True);self.button.resize(360,44);self.button.show();QTest.qWait(30)
    def tearDown(self):self.button.close();self.button.deleteLater();QTest.qWait(10)
    def scroll(self,modifiers=Qt.NoModifier,down=True):
        event=QWheelEvent(QPointF(15,15),QPointF(15,15),QPoint(),QPoint(0,-120 if down else 120),Qt.NoButton,modifiers,Qt.NoScrollPhase,False)
        QApplication.sendEvent(self.button,event);return event
    def test_scrolling_does_not_edit_until_explicit_capture(self):
        event=self.scroll(Qt.ControlModifier|Qt.ShiftModifier)
        self.assertIsNone(self.button.binding);self.assertFalse(event.isAccepted())
        self.button.begin();self.scroll();self.assertTrue(self.button.recording);self.assertIsNone(self.button.binding)
        self.scroll(Qt.ControlModifier|Qt.ShiftModifier)
        self.assertEqual(self.button.binding,{'kind':'wheel','value':'down','modifiers':(Qt.ControlModifier|Qt.ShiftModifier).value})
        self.assertFalse(self.button.recording)
        self.assertEqual([call.args[0] for call in self.api.blockGlobalShortcuts.call_args_list],[True,False])
    def test_mouse_5_and_escape_preserve_saved_value(self):
        self.button.begin();QTest.mouseClick(self.button,Qt.ForwardButton)
        value={'kind':'button','value':16,'modifiers':0}
        self.assertEqual(self.button.binding,value)
        self.button.begin();QTest.keyClick(self.button,Qt.Key_Shift);self.assertTrue(self.button.recording)
        QTest.keyClick(self.button,Qt.Key_Escape)
        self.assertEqual(self.button.binding,value);self.assertFalse(self.button.recording)
        self.button.begin();self.button.hide();self.assertFalse(self.button.inhibited)
    def test_keyboard_modifier_only_and_space_release_do_not_restart_capture(self):
        self.button.close();self.button=ShortcutCapture();self.button.show();QTest.qWait(20)
        self.button.begin();QTest.keyClick(self.button,Qt.Key_Control)
        self.assertTrue(self.button.binding.isEmpty());self.assertTrue(self.button.recording)
        QTest.keyClick(self.button,Qt.Key_Space,Qt.ControlModifier|Qt.ShiftModifier)
        self.assertEqual(self.button.binding,QKeySequence('Ctrl+Shift+Space'));self.assertFalse(self.button.recording)
    def test_keyboard_can_open_cancel_and_reopen_each_recorder(self):
        for mouse in (False, True):
            with self.subTest(mouse=mouse):
                self.button.close();self.button.deleteLater()
                self.button=ShortcutCapture(mouse=mouse);self.button.show();self.button.setFocus();QTest.qWait(20)
                QTest.keyClick(self.button,Qt.Key_Space)
                self.assertTrue(self.button.recording)
                QTest.keyClick(self.button,Qt.Key_Escape)
                self.assertFalse(self.button.recording)
                QTest.keyClick(self.button,Qt.Key_Space)
                self.assertTrue(self.button.recording)
                self.button.cancel()
    def test_accessible_name_includes_saved_binding_and_capture_instructions(self):
        for mouse, binding in ((False,QKeySequence('Ctrl+Shift+Space')),
                               (True,{'kind':'button','value':16,'modifiers':0})):
            with self.subTest(mouse=mouse):
                self.button.close();self.button.deleteLater()
                self.button=ShortcutCapture(mouse=mouse);self.button.show();QTest.qWait(20)
                self.button.setBinding(binding)
                saved=self.button.text()
                self.assertIn(saved,self.button.accessibleName())
                self.button.begin()
                self.assertIn(self.button.text(),self.button.accessibleName())
                self.button.cancel()
                self.assertIn(saved,self.button.accessibleName())
    def test_invalid_and_conflicting_bindings_preserve_preferences(self):
        s=QSettings('Monet','PointerShortcuts');s.clear();s.sync()
        with patch.object(pointer,'available',return_value=True):
            value={'kind':'button','value':16,'modifiers':0};pointer.assign('radial',value)
            with self.assertRaises(ValueError):pointer.assign('toggle',value)
            with self.assertRaises(ValueError):pointer.assign('radial',{'kind':'button','value':1,'modifiers':0})
            with self.assertRaises(ValueError):pointer.assign('radial',{'kind':'wheel','value':'down','modifiers':0})
            self.assertEqual(pointer.current('radial'),value)
            pointer.assign('radial',None);self.assertIsNone(pointer.current('radial'))
