"""The real permissions page commits only confirmed changes and remains usable."""
import json
import unittest
from tests import test_settings_feedback as feedback
from tests.settings_support import select_settings_page, visual_item

if feedback.QT:
    from PySide6.QtCore import QObject, QPoint, QPointF, Qt
    from PySide6.QtGui import QGuiApplication, QWheelEvent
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

    def test_failed_helper_exit_cannot_confirm_permission_changes(self):
        app = dict(id="org.monet.Fixture", name="Fixture", installation="user")
        data = dict(app, ok=True, token="a" * 64, network=True, audio=True,
                    folderGrants=[dict(path="xdg-music", mode="ro")])
        self.helper.replies["app-permissions"] = json.dumps(dict(ok=True, apps=[app]))
        select_settings_page(self.window, "privacy")
        page = self.window.findChild(QObject, "appPermissions")
        self.wait_for(lambda: not page.property("busy"))
        self.helper.replies["app-permissions"] = json.dumps(data)
        page.select(app)
        self.wait_for(lambda: not page.property("busy"))
        self.helper.held_commands.add("app-permissions")
        for kind, args in [("network", "off"), ("audio", "off"), ("folder", "xdg-music".encode().hex() + " off")]:
            page.change(kind, args)
            changed = dict(data, network=False, audio=False, folderGrants=[], restartRequired=True)
            self.helper.done.emit(self.helper.pending_commands.pop(), json.dumps(changed), 1, "Interrupted")
            self.wait_for(lambda: not page.property("busy"))
            self.assertTrue(self.window.findChild(QObject, "appNetworkPermission").property("checked"))
            self.assertTrue(self.window.findChild(QObject, "appAudioPermission").property("checked"))
            self.assertIn("could not be confirmed", page.property("message"))
        page.select(app)
        self.helper.done.emit(self.helper.pending_commands.pop(), json.dumps(data), 1, "Interrupted")
        self.wait_for(lambda: not page.property("busy"))
        self.assertIn("could not be read", page.property("message"))
        self.assertFalse(self.window.findChild(QObject, "appNetworkPermission").property("tappable"))

    def test_failed_or_malformed_inventory_can_be_refreshed(self):
        warnings = []
        self.engine.warnings.connect(lambda errors: warnings.extend(str(e) for e in errors))
        self.helper.held_commands.add("app-permissions")
        select_settings_page(self.window, "privacy")
        page = self.window.findChild(QObject, "appPermissions")
        for index, (payload, code) in enumerate([('{"ok":true,"apps":[]}', 1), ('{"ok":true}', 0),
                                                ('{"ok":true,"apps":null}', 0), ('null', 0)]):
            if index: page.refresh()
            self.helper.done.emit(self.helper.pending_commands.pop(), payload, code, "")
            self.wait_for(lambda: not page.property("busy"))
            self.assertIn("could not be read", page.property("message"))
        page.refresh()
        self.helper.done.emit(self.helper.pending_commands.pop(), '{"ok":true,"apps":[]}', 0, "")
        self.wait_for(lambda: not page.property("busy"))
        self.assertIn("No Flatpak apps", page.property("message"))
        self.assertFalse(warnings, warnings)

    def test_folder_change_and_combined_audio_control_are_keyboard_accessible(self):
        app = dict(id="org.monet.Fixture", name="Fixture", installation="user")
        data = dict(app, ok=True, token="a" * 64, network=True, audio=True,
                    filesystems=["xdg-music:ro"], folderGrants=[dict(path="xdg-music", mode="ro")])
        self.helper.replies["app-permissions"] = json.dumps(dict(ok=True, apps=[app]))
        warnings = []
        self.engine.warnings.connect(lambda errors: warnings.extend(str(e) for e in errors))
        select_settings_page(self.window, "privacy")
        page = self.window.findChild(QObject, "appPermissions")
        self.wait_for(lambda: not page.property("busy"))
        self.helper.replies["app-permissions"] = json.dumps(data)
        page.select(app)
        self.wait_for(lambda: not page.property("busy"))
        self.helper.held_commands.add("app-permissions")
        row = self.window.findChild(QObject, "appAudioPermission")
        row.forceActiveFocus()
        QTest.keyClick(self.window, Qt.Key_Space)
        self.assertEqual(self.helper.commands[-1][-2:], ["a" * 64, "off"])
        self.assertEqual(self.helper.commands[-1][2], "audio")
        self.assertTrue(row.property("checked"))
        self.helper.done.emit(self.helper.pending_commands.pop(), json.dumps(dict(data, audio=False)), 0, "")
        self.wait_for(lambda: not page.property("busy"))
        self.assertFalse(row.property("checked"))
        page.change("folder", "xdg-music".encode().hex() + " off")
        self.assertEqual(self.helper.commands[-1], ["helper", "app-permissions", "folder", app["id"], "user", "a" * 64, "xdg-music".encode().hex(), "off"])
        self.helper.done.emit(self.helper.pending_commands.pop(), '{"ok":false,"problem":"unconfirmed"}', 0, "")
        self.wait_for(lambda: not page.property("busy"))
        self.assertIn("could not be confirmed", page.property("message"))
        for width in (680, 1200):
            self.window.setWidth(width)
            QTest.qWait(50)
            self.assertLessEqual(page.width(), page.parentItem().width() + 1)
        self.assertFalse(warnings, warnings)

    def test_long_app_list_stays_bounded_and_keyboard_reaches_last_app(self):
        warnings = []
        self.engine.warnings.connect(lambda errors: warnings.extend(str(e) for e in errors))
        apps = [dict(id="org.monet.Fixture" + str(i), name="App " + str(i), installation="user")
                for i in range(80)]
        self.helper.replies["app-permissions"] = json.dumps(dict(ok=True, apps=apps))
        select_settings_page(self.window, "privacy")
        page = self.window.findChild(QObject, "appPermissions")
        self.wait_for(lambda: not page.property("busy"))
        listing = visual_item(self.window, "appAccessList")
        QTest.qWait(50)
        self.assertEqual(listing.property("count"), 80)
        self.assertGreater(listing.height(), 100)
        self.assertLessEqual(listing.height(), 288)
        self.assertLessEqual(page.width(), page.parentItem().width() + 1)
        scroller = visual_item(self.window, "settingsScroller")
        outer_y = scroller.property("contentY")
        point = listing.mapToScene(QPointF(listing.width() / 2, listing.height() / 2))
        event = QWheelEvent(point, QPointF(self.window.mapToGlobal(point.toPoint())),
                            QPoint(), QPoint(0, -120), Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
        QGuiApplication.sendEvent(self.window, event)
        self.wait_for(lambda: listing.property("contentY") > 0)
        self.assertEqual(scroller.property("contentY"), outer_y)
        listing.forceActiveFocus()
        QTest.keyClick(self.window, Qt.Key_End)
        self.wait_for(lambda: listing.property("currentIndex") == 79)
        self.helper.replies["app-permissions"] = json.dumps(dict(apps[-1], ok=True, network=False))
        QTest.keyClick(self.window, Qt.Key_Return)
        self.wait_for(lambda: not page.property("busy"))
        self.assertEqual(self.helper.commands[-1], ["helper", "app-permissions", "review", apps[-1]["id"], "user"])
        search = visual_item(self.window, "appAccessSearch")
        search.setProperty("text", "Fixture79")
        self.wait_for(lambda: listing.property("count") == 1)
        self.assertFalse(warnings, warnings)
