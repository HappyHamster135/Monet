"""The real permissions page commits only confirmed changes and remains usable."""
import json
import unittest
from tests import test_settings_feedback as feedback
from tests.settings_support import select_settings_page

if feedback.QT:
    from PySide6.QtCore import QObject, Qt
    from PySide6.QtTest import QTest


@unittest.skipUnless(feedback.QT, "requires PySide6 and Kirigami")
class AppAccess(unittest.TestCase):
    setUp = feedback.LookFeedback.setUp
    tearDown = feedback.LookFeedback.tearDown
    wait_for = feedback.LookFeedback.wait_for

    @classmethod
    def setUpClass(cls):
        feedback.LookFeedback.setUpClass.__func__(cls)

    def test_network_change_waits_for_confirmation_and_keeps_failed_state(self):
        app = dict(id="org.monet.Fixture", name="Fixture", installation="user")
        self.helper.replies["app-permissions"] = json.dumps(dict(ok=True, apps=[app]))
        warnings = []
        self.engine.warnings.connect(lambda errors: warnings.extend(str(e) for e in errors))
        select_settings_page(self.window, "privacy")
        page = self.window.findChild(QObject, "appPermissions")
        self.assertIsNotNone(page)
        self.wait_for(lambda: not page.property("busy"))
        data = dict(app, ok=True, token="a" * 64, network=True, filesystems=["xdg-music:ro"], devices=[], audio=True)
        self.helper.replies["app-permissions"] = json.dumps(data)
        page.select(app)
        self.wait_for(lambda: not page.property("busy"))
        row = self.window.findChild(QObject, "appNetworkPermission")
        self.assertTrue(row.property("checked"))
        self.helper.held_commands.add("app-permissions")
        row.forceActiveFocus()
        QTest.keyClick(self.window, Qt.Key_Space)
        self.assertTrue(page.property("busy"))
        self.assertFalse(row.property("tappable"))
        self.assertTrue(row.property("checked"))
        self.assertEqual(self.helper.commands[-1], ["helper", "app-permissions", "network", app["id"], "user", "a" * 64, "off"])
        ticket = self.helper.pending_commands.pop()
        self.helper.done.emit(ticket, json.dumps(dict(data, network=False, restartRequired=True)), 0, "")
        self.wait_for(lambda: not page.property("busy"))
        self.assertFalse(row.property("checked"))
        self.assertIn("reopen", page.property("message"))
        QTest.keyClick(self.window, Qt.Key_Space)
        self.helper.done.emit(self.helper.pending_commands.pop(), '{"ok":false,"problem":"changed"}', 0, "")
        self.wait_for(lambda: not page.property("busy"))
        self.assertFalse(row.property("checked"))
        self.assertIn("Refresh", page.property("message"))
        for width in (680, 1200):
            self.window.setWidth(width)
            QTest.qWait(50)
            self.assertGreater(row.width(), 100)
            self.assertLessEqual(row.width(), self.window.width())
        self.assertFalse(warnings, warnings)

    def test_leaving_the_page_ignores_a_late_permissions_reply(self):
        warnings = []
        self.engine.warnings.connect(lambda errors: warnings.extend(str(e) for e in errors))
        self.helper.held_commands.add("app-permissions")
        select_settings_page(self.window, "privacy")
        self.wait_for(lambda: self.helper.pending_commands)
        ticket = self.helper.pending_commands.pop()
        select_settings_page(self.window, "sound")
        self.helper.done.emit(ticket, '{"ok":true,"apps":[]}', 0, "")
        QTest.qWait(50)
        self.assertEqual(self.window.property("page"), "sound")
        self.assertFalse(warnings, warnings)
