"""The appearance repair reports real failures and keeps its result visible."""
import importlib.machinery
import importlib.util
import gettext
import json
import os
from pathlib import Path
import time
from tests.settings_support import select_settings_page, visual_item
import unittest
from unittest.mock import patch

from tests.test_look import quick_helper

ROOT = Path(__file__).resolve().parents[1]
try:
    from PySide6.QtCore import QEvent, QObject, QMetaObject, QPointF, QTimer, QUrl, Signal, Slot, Q_ARG, Qt
    from PySide6.QtGui import QGuiApplication, QKeyEvent, QWindow
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuick import QQuickWindow
    from PySide6.QtTest import QTest
    QT = True
except ImportError:
    QT = False


class LookRepair(unittest.TestCase):
    def test_profile_transport_rejects_invalid_requests_and_failed_responses(self):
        import subprocess
        q = quick_helper()
        with patch.object(q.subprocess, 'run') as run:
            self.assertFalse(q.profile_recovery(['../../file', 'x'])['ok'])
            run.assert_not_called()
        for response, code in (('{}', 0), ('{"ok":true}', 1), ('bad', 0)):
            with patch.object(q.subprocess, 'run', return_value=subprocess.CompletedProcess([], code, response, '')):
                self.assertFalse(q.profile_recovery([])['ok'])
        with patch.object(q.subprocess, 'run', side_effect=subprocess.TimeoutExpired('profile', 120)):
            self.assertEqual(q.profile_recovery([])['state'], 'unavailable')

    def test_failed_commands_cannot_report_success(self):
        q = quick_helper()
        with patch.object(q, "run", return_value="") as run, patch.object(q, "set_dodge", return_value=True) as dodge, \
                patch.object(q, "set_snap", return_value=True), patch.object(q, "prefs", return_value={"dodge": True, "snap": True}):
            self.assertEqual(q.look_reset(), {"done": True})
            run.side_effect = [None, ""]
            self.assertEqual(q.look_reset(), {"done": False})
            run.side_effect = ["", None]
            self.assertEqual(q.look_reset(), {"done": False})
            run.side_effect = None; dodge.return_value = False
            self.assertEqual(q.look_reset(), {"done": False})

    def test_snap_reports_a_failed_write_or_reconfigure(self):
        q = quick_helper()
        with patch.object(q, "kwrite", side_effect=[True, False, True]), patch.object(q, "busctl", return_value=""):
            self.assertFalse(q.set_snap(True))
        with patch.object(q, "kwrite", return_value=True), patch.object(q, "busctl", return_value=None):
            self.assertFalse(q.set_snap(True))


if QT:
    class FakeHelper(QObject):
        done = Signal(int, str, int, str)
        wanted = Signal(str)
        def __init__(self):
            super().__init__(); self.ticket = 0; self.reply = ('{"done":true}', 0); self.resets = 0
            self.commands = []; self.hold_status = False; self.pending_status = []; self.scale_ticket = None
            self.hold_history = False; self.pending_history = []
            self.replies = {"previous": '{"ok":true,"previous":{}}'}; self.held_commands = set(); self.pending_commands = []
            self.methods = {}; self.staged = False

        def history(self, value=None):
            """One coherent fake deployment snapshot, as the real helper returns."""
            data = dict(ok=True, items=[], state="idle", staged=self.staged) if value is None else value
            if not isinstance(data, dict): return json.dumps(data)
            saved = json.loads(self.replies['previous'])
            previous = saved.get('previous') if isinstance(saved, dict) and saved.get('ok') else None
            if value is None and isinstance(previous, dict) and previous.get('pending'): data['staged'] = True
            if 'builds' not in data and type(data.get('staged')) is bool:
                current = dict(version='0.9.9-1', beta=1, build='aaaaaaaa', localBuild=False)
                data['builds'] = dict(ok=True, current=current, next=dict(current, build='bbbbbbbb') if data['staged'] else None,
                                      staged=data['staged'], previous=previous)
            elif isinstance(data.get('builds'), dict) and data['builds'].get('ok'):
                data['builds'].setdefault('previous', previous)
            return json.dumps(data)

        def complete(self, ticket, out, code=0, error=''):
            method = self.methods.get(ticket)
            try: value = json.loads(out)
            except ValueError: value = None
            if code == 0 and isinstance(value, dict):
                if method in ('update', 'install-beta') and type(value.get('staged')) is bool:
                    self.staged = value['staged']
                    saved = json.loads(self.replies['previous'])
                    if value.get('ok') and saved.get('previous'): saved['previous']['pending'] = False
                    self.replies['previous'] = json.dumps(saved)
                elif method == 'rollback' and value.get('ok') and isinstance(value.get('previous'), dict):
                    self.replies['previous'] = json.dumps(dict(ok=True, previous=value['previous']))
                    self.staged = value['previous'].get('pending', False)
                elif method == 'update-history': out = self.history(value)
            self.done.emit(ticket, out, code, error)

        @Slot("QVariantList", result=int)
        def run(self, command):
            self.ticket += 1
            ticket = self.ticket
            self.commands.append(list(command))
            self.methods[ticket] = command[1]
            if command[1] in self.held_commands:
                self.pending_commands.append(ticket)
                return ticket
            if command[1] == "update-history" and self.hold_history:
                self.pending_history.append(ticket)
                return ticket
            if command[1] == "access-scale":
                self.scale_ticket = ticket
                return ticket
            if command[1] == "status" and self.hold_status:
                self.pending_status.append(ticket)
                return ticket
            if len(command) > 1 and command[1] == "look-reset":
                self.resets += 1
                out, code = self.reply
                QTimer.singleShot(60, lambda: self.complete(ticket, out, code, ""))
            else:
                out = self.replies.get(command[1], self.history() if command[1] == 'update-history' else "{}")
                QTimer.singleShot(1, lambda: self.complete(ticket, out, 0, ""))
            return ticket


@unittest.skipUnless(QT, "requires PySide6 and Kirigami")
class LookFeedback(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        os.environ.setdefault("QT_QUICK_BACKEND", "software")
        cls.app = QGuiApplication.instance() or QGuiApplication([])
        cls.app.setQuitOnLastWindowClosed(False)
        loader = importlib.machinery.SourceFileLoader("feedback_games", str(ROOT / "linux/libexec/monet-games"))
        cls.games = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(cls.games)

    def setUp(self):
        if os.environ.get('MONET_SETTINGS_TEST_LANGUAGE'):
            words = gettext.translation('monet', localedir=str(ROOT / 'linux/share/locale'),
                                        languages=[os.environ['MONET_SETTINGS_TEST_LANGUAGE']])
            language = patch.object(self.games, 'WORDS', words); language.start(); self.addCleanup(language.stop)
        self.engine = QQmlApplicationEngine(); self.words = self.games.Words(); self.helper = FakeHelper()
        self.activity = self.games.WindowActivity()
        self.clock = self.games.BootClock()
        context = self.engine.rootContext(); context.setContextObject(self.words)
        for name, value in {"helper": self.helper, "windowActivity": self.activity, "bootClock": self.clock, "firstPage": "light", "blurBehind": False,
                            "pictures": QUrl.fromLocalFile(str(ROOT / "linux/share/monet/settings") + "/").toString(),
                            "brush": QUrl.fromLocalFile(str(ROOT / "linux/share/monet/textures/brush.png")).toString()}.items():
            context.setContextProperty(name, value)
        self.engine.load(QUrl.fromLocalFile(str(ROOT / "linux/share/monet/settings-app/MonetSettings.qml")))
        self.assertTrue(self.engine.rootObjects())
        self.window = self.engine.rootObjects()[0]
        select_settings_page(self.window, self.window.property("page"))
        self.activity.watch(self.window); QTest.qWait(100)

    def tearDown(self):
        self.window.close(); self.engine.deleteLater(); QTest.qWait(1)

    def wait_for(self, condition):
        """Wait for a reply, without assuming a loaded renderer meets a short sleep."""
        deadline = time.monotonic() + 2
        while not condition() and time.monotonic() < deadline:
            QTest.qWait(10)
        self.assertTrue(condition(), 'The asynchronous reply did not arrive')

    def test_automatic_update_choice_waits_for_confirmation_and_ignores_old_status(self):
        history = dict(ok=True, items=[], state="idle", automatic="on")
        self.helper.replies["update-history"] = json.dumps(history)
        select_settings_page(self.window, "updates")
        self.wait_for(lambda: self.window.property("autoUpdatesState") == "on")
        row, switch = self.item("autoUpdatesRow"), self.item("autoUpdatesSwitch")
        self.helper.hold_history = True
        QMetaObject.invokeMethod(self.window, "loadUpdateHistory")
        self.wait_for(lambda: self.helper.pending_history)
        self.helper.held_commands.add("auto-updates")
        row.forceActiveFocus()
        QTest.keyClick(self.window, Qt.Key_Return)
        self.wait_for(lambda: self.window.property("autoUpdatesBusy"))
        self.assertTrue(switch.property("active"), "Keep the confirmed setting while saving")
        self.assertFalse(row.property("tappable"))
        QMetaObject.invokeMethod(self.window, "flipAutoUpdates")
        self.assertEqual(self.helper.commands.count(["helper", "auto-updates", "off"]), 1)
        self.helper.complete(self.helper.pending_commands.pop(),
            '{"ok":false,"state":"on","message":"Authorization cancelled"}', 0, "")
        self.wait_for(lambda: not self.window.property("autoUpdatesBusy"))
        self.assertIn("Authorization cancelled", row.property("detail"))
        self.helper.complete(self.helper.pending_history.pop(), json.dumps(dict(history, automatic="off")), 0, "")
        self.wait_for(lambda: self.helper.pending_history)
        self.assertTrue(switch.property("active"), "An earlier read must not undo newer confirmation")
        self.helper.complete(self.helper.pending_history.pop(), json.dumps(history), 0, "")
        self.wait_for(lambda: not self.window.property("updateHistoryBusy"))
        self.assertIn("Authorization cancelled", row.property("detail"))
        self.helper.hold_history = False
        self.helper.replies["update-history"] = json.dumps(dict(history, automatic="off"))
        row.forceActiveFocus()
        QTest.keyClick(self.window, Qt.Key_Return)
        self.wait_for(lambda: self.helper.pending_commands)
        self.helper.complete(self.helper.pending_commands.pop(), '{"ok":true,"state":"off"}', 0, "")
        self.wait_for(lambda: not self.window.property("autoUpdatesBusy"))
        self.assertFalse(switch.property("active"))
        self.assertFalse(self.window.property("autoUpdatesProblem"))

    def test_unknown_automatic_update_status_can_refresh_without_changing_the_choice(self):
        self.helper.replies["about"] = '{"monet":"0.9.9-1","autoUpdates":true}'
        self.helper.replies["update-history"] = '{"ok":false,"items":[],"state":"unknown","automatic":"unknown"}'
        select_settings_page(self.window, "updates")
        self.wait_for(lambda: not self.window.property("updateHistoryBusy"))
        row = self.item("autoUpdatesRow")
        self.assertFalse(row.property("tappable"))
        self.assertFalse(self.item("autoUpdatesSwitch").property("visible"))
        self.assertIn("Couldn't read", row.property("detail"))
        QMetaObject.invokeMethod(self.window, "flipAutoUpdates")
        self.assertFalse(any(c[1] == "auto-updates" for c in self.helper.commands))
        self.helper.replies["update-history"] = '{"ok":true,"items":[],"state":"idle","automatic":"off"}'
        retry = self.item("refreshAutoUpdates")
        retry.forceActiveFocus()
        QTest.keyClick(self.window, Qt.Key_Return)
        self.wait_for(lambda: self.window.property("autoUpdatesState") == "off")
        self.assertTrue(row.property("tappable"))
        self.assertFalse(self.item("autoUpdatesSwitch").property("active"))

    def test_failed_or_malformed_automatic_update_replies_never_confirm_a_change(self):
        self.helper.replies["update-history"] = '{"ok":true,"items":[],"state":"idle","automatic":"off"}'
        self.helper.held_commands.add("auto-updates")
        select_settings_page(self.window, "updates")
        self.wait_for(lambda: self.window.property("autoUpdatesState") == "off")
        for reply, code in (("null", 0), ('{"ok":true,"state":"on"}', 1), ('{"ok":true,"state":"off"}', 0)):
            QMetaObject.invokeMethod(self.window, "flipAutoUpdates")
            self.wait_for(lambda: self.helper.pending_commands)
            self.helper.complete(self.helper.pending_commands.pop(), reply, code, "")
            self.wait_for(lambda: not self.window.property("autoUpdatesBusy"))
            self.assertTrue(self.window.property("autoUpdatesProblem"))
            self.assertFalse(self.item("autoUpdatesSwitch").property("active"))

    def test_updates_names_the_running_and_next_system_and_keeps_unknown_status_honest(self):
        current = dict(version="0.9.9-1", beta=1, build="aaaaaaaa", localBuild=False)
        pending = dict(current, beta=2, build="bbbbbbbb")
        history = dict(ok=True, items=[], state="idle", staged=True,
                       builds=dict(ok=True, current=current, next=pending, staged=True))
        self.helper.replies["update-history"] = json.dumps(history)
        select_settings_page(self.window, "updates")
        self.wait_for(lambda: not self.window.property("updateHistoryBusy"))
        now, after = self.item("runningBuildRow"), self.item("nextBuildRow")
        self.assertEqual(now.property("detail"), "Monet 0.9.9-1 beta 1 · Build aaaaaaaa")
        self.assertEqual(after.property("detail"), "Monet 0.9.9-1 beta 2 · Build bbbbbbbb")
        self.assertFalse(any(c[1] in ("update-check", "update", "rollback") for c in self.helper.commands))
        self.helper.replies["update-history"] = json.dumps(dict(history, builds={"ok": False}, staged=None))
        QMetaObject.invokeMethod(self.item("refreshSystemBuilds"), "clicked")
        self.wait_for(lambda: not self.window.property("updateHistoryBusy"))
        self.assertIn("Couldn't read", now.property("detail"))
        self.assertFalse(after.property("visible"))
        self.assertTrue(self.window.property("updateStaged"), "An unknown read cannot hide a confirmed restart")

    def test_updater_and_rollback_share_one_read_and_keep_only_the_selected_restart(self):
        saved = dict(version='0.9.8-9', date='2026-11-24', build='cccccccc', pending=True)
        self.helper.replies['previous'] = json.dumps(dict(ok=True, previous=saved))
        select_settings_page(self.window, 'updates')
        self.wait_for(lambda: self.window.property('previousCheckState') == 'ready')
        self.assertEqual(self.helper.commands.count(['helper', 'update-history']), 1)
        self.assertNotIn(['helper', 'previous'], self.helper.commands)
        self.assertTrue(self.item('rollbackRestart').property('enabledPill'))
        self.assertFalse(self.item('stagedUpdateRestart').property('visible'))
        self.helper.replies['update'] = json.dumps(dict(ok=False, staged=True, message='Restart before installing another update.'))
        QMetaObject.invokeMethod(self.window, 'installUpdates')
        self.wait_for(lambda: self.window.property('updateState') == 'failed' and self.window.property('previousCheckState') == 'ready')
        self.assertTrue(self.window.property('previous').toVariant()['pending'])
        self.assertTrue(self.item('rollbackRestart').property('enabledPill'))
        self.assertFalse(self.window.property('updateRestartReady'))
        self.assertFalse(self.item('stagedUpdateRestart').property('visible'))

        # A later externally selected update replaces the pending rollback in
        # both displays together. Reopening the page cannot revive the old one.
        self.helper.replies['previous'] = json.dumps(dict(ok=True, previous=dict(saved, pending=False)))
        self.helper.staged = True
        self.window.setProperty('page', 'light'); select_settings_page(self.window, 'updates')
        self.wait_for(lambda: self.window.property('previousCheckState') == 'ready')
        self.assertFalse(self.item('rollbackRestart').property('visible'))
        self.assertTrue(self.window.property('updateRestartReady'))

    def test_an_old_snapshot_during_install_cannot_change_recovery_or_enable_restart(self):
        saved = dict(version='0.9.8-9', date='2026-11-24', pending=False)
        self.helper.replies['previous'] = json.dumps(dict(ok=True, previous=saved))
        select_settings_page(self.window, 'updates')
        self.wait_for(lambda: self.window.property('previousCheckState') == 'ready')
        self.helper.hold_history = True
        QMetaObject.invokeMethod(self.window, 'loadUpdateHistory')
        old = self.helper.pending_history.pop()
        self.helper.held_commands.add('update')
        QMetaObject.invokeMethod(self.window, 'installUpdates')
        self.helper.complete(old, self.helper.history(dict(ok=True, items=[], state='idle', staged=False)), 0, '')
        QTest.qWait(20)
        self.assertEqual(self.window.property('previousCheckState'), 'loading')
        self.assertFalse(self.item('rollbackPc').property('enabledPill'))
        self.assertFalse(self.window.property('updateRestartReady'))
        self.helper.hold_history = False
        self.helper.complete(self.helper.pending_commands.pop(), '{"ok":true,"staged":true}', 0, '')
        self.wait_for(lambda: self.window.property('updateRestartReady'))
        self.assertFalse(self.window.property('previous').toVariant()['pending'])

    def test_automatic_work_blocks_conflicting_actions_and_refresh_restores_them(self):
        saved = dict(version='0.9.8-9', date='2026-11-24', pending=False)
        self.helper.replies['previous'] = json.dumps(dict(ok=True, previous=saved))
        self.helper.replies['update-history'] = self.helper.history(dict(ok=True, items=[], state='running', staged=False))
        select_settings_page(self.window, 'updates')
        self.wait_for(lambda: self.window.property('systemChangeBusy'))
        self.assertFalse(self.item('rollbackPc').property('enabledPill'))
        self.assertFalse(self.item('updateAction').property('enabledPill'))
        self.assertEqual(self.item('updateAction').property('text'), 'Installing…')
        for action in ('goBack', 'installUpdates', 'checkUpdates'): QMetaObject.invokeMethod(self.window, action)
        self.assertFalse(any(c[1] in ('rollback','update','update-check') for c in self.helper.commands))
        self.helper.replies['update-history'] = self.helper.history(dict(ok=True, items=[], state='idle', staged=True))
        QMetaObject.invokeMethod(self.window, 'loadUpdateHistory')
        self.wait_for(lambda: not self.window.property('systemChangeBusy'))
        self.assertTrue(self.item('stagedUpdateRestart').property('enabledPill'))

    def test_beta_lookup_failure_has_retry_and_only_a_successful_empty_result_says_none(self):
        self.helper.replies["update-check"] = '{"ok":true,"system":false,"apps":0,"beta":null,"betaMessage":"Registry unavailable"}'
        select_settings_page(self.window, "updates")
        self.window.setProperty("showBetas", False)
        QMetaObject.invokeMethod(self.window, "flipBetas")
        self.wait_for(lambda: self.window.property("betaCheckState") == "failed")
        row, retry = self.item("betaRow"), self.item("betaCheckRetry")
        self.assertEqual(row.property("title"), self.words.i18n("Couldn't check beta versions"))
        self.assertEqual(row.property("detail"), "Registry unavailable")
        self.assertFalse(self.item("betaInstall").property("visible"))
        self.window.setProperty("betaState", "failed")
        self.window.setProperty("betaMessage", "An earlier installation failed")
        self.helper.replies["update-check"] = '{"ok":true,"system":false,"apps":0,"beta":null,"betaMessage":null}'
        retry.forceActiveFocus()
        QTest.keyClick(self.window, Qt.Key_Return)
        self.wait_for(lambda: self.window.property("betaCheckState") == "ready")
        self.assertEqual(row.property("title"), self.words.i18n("No newer beta right now"))
        self.assertEqual(row.property("detail"), self.words.i18n("When there's one, it shows here."))
        self.assertFalse(retry.property("visible"))
        self.window.setProperty("showBetas", False)

    def test_enabling_betas_during_a_check_follows_up_without_parallel_transactions(self):
        self.helper.held_commands.add("update-check")
        select_settings_page(self.window, "updates")
        self.window.setProperty("showBetas", False)
        QMetaObject.invokeMethod(self.window, "checkUpdates")
        self.wait_for(lambda: self.helper.pending_commands)
        QMetaObject.invokeMethod(self.window, "flipBetas")
        for method in ("checkUpdates", "installUpdates", "installBeta", "goBack"):
            QMetaObject.invokeMethod(self.window, method)
        self.assertEqual(len([c for c in self.helper.commands if c[1] == "update-check"]), 1)
        self.assertFalse(any(c[1] in ("update", "install-beta", "rollback") for c in self.helper.commands))
        self.helper.complete(self.helper.pending_commands.pop(), '{"ok":true,"system":false,"apps":0}', 0, "")
        self.wait_for(lambda: self.helper.pending_commands)
        self.assertIn(["helper", "update-check", "beta"], self.helper.commands)
        self.helper.complete(self.helper.pending_commands.pop(), '{"ok":true,"system":false,"apps":0,"beta":null}', 0, "")
        self.wait_for(lambda: self.window.property("betaCheckState") == "ready")
        self.window.setProperty("showBetas", False)

    def test_old_beta_choice_cannot_revive_an_offer_and_new_offer_clears_old_install_result(self):
        self.helper.held_commands.add("update-check")
        select_settings_page(self.window, "updates")
        self.window.setProperty("showBetas", False)
        QMetaObject.invokeMethod(self.window, "flipBetas")
        self.wait_for(lambda: self.helper.pending_commands)
        QMetaObject.invokeMethod(self.window, "flipBetas")
        QMetaObject.invokeMethod(self.window, "flipBetas")
        def result(number):
            return json.dumps(dict(ok=True, system=False, apps=0,
                beta=dict(version="0.9.9-1", number=number, tag=f"0.9.9-1-beta.{number}")))
        self.helper.complete(self.helper.pending_commands.pop(), result(2), 0, "")
        self.wait_for(lambda: self.helper.pending_commands)
        self.assertIsNone(self.window.property("betaFound"))
        self.helper.complete(self.helper.pending_commands.pop(), result(3), 0, "")
        self.wait_for(lambda: self.window.property("betaCheckState") == "ready")
        self.assertIn("beta 3", self.item("betaRow").property("title"))
        self.window.setProperty("betaState", "done")
        self.window.setProperty("betaStaged", True)
        QMetaObject.invokeMethod(self.window, "checkUpdates")
        self.wait_for(lambda: self.helper.pending_commands)
        self.helper.complete(self.helper.pending_commands.pop(), result(4), 0, "")
        self.wait_for(lambda: self.window.property("betaCheckState") == "ready")
        self.assertIn("beta 4", self.item("betaRow").property("title"))
        self.assertTrue(self.item("betaInstall").property("visible"))
        self.assertEqual(self.window.property("betaState"), "")
        self.assertFalse(any(c[1] == "install-beta" for c in self.helper.commands))
        self.window.setProperty("showBetas", False)

    def test_notification_audio_can_retry_adjust_volume_and_play(self):
        self.helper.replies["notification-audio"] = '{"ok":false}'
        select_settings_page(self.window, "sound")
        self.wait_for(lambda: self.window.property("notificationAudio").toVariant().get("ok") is False)
        row = next(item for item in self.window.findChildren(QObject)
                   if item.property("title") == self.words.i18n("Preview notification sound"))
        button = next(item for item in row.findChildren(QObject)
                      if item.metaObject().indexOfProperty("enabledPill") >= 0)
        slider_row = next(item for item in self.window.findChildren(QObject)
                          if item.property("title") == self.words.i18n("Notification volume"))
        slider = next(item for item in slider_row.findChildren(QObject)
                      if item.metaObject().indexOfProperty("pressed") >= 0 and item.metaObject().indexOfProperty("from") >= 0)
        self.assertFalse(slider.property("enabled"))
        self.assertTrue(button.property("enabled"))
        self.assertEqual(button.property("text"), self.words.i18n("Try again"))
        self.helper.replies["notification-audio"] = '{"ok":true,"volume":35}'
        button.forceActiveFocus()
        QTest.keyClick(self.window, Qt.Key_Return)
        self.wait_for(lambda: slider.property("enabled") and slider.property("value") == 35)

        self.helper.replies["notification-audio"] = '{"ok":true,"volume":36}'
        slider.forceActiveFocus()
        QTest.keyClick(self.window, Qt.Key_Right)
        self.wait_for(lambda: ["helper", "notification-audio", "36"] in self.helper.commands)
        self.wait_for(lambda: button.property("enabled"))
        self.assertEqual(button.property("text"), self.words.i18n("Play test"))
        self.helper.replies["notification-audio-test"] = '{"ok":true}'
        button.forceActiveFocus()
        QTest.keyClick(self.window, Qt.Key_Return)
        self.assertIn(["helper", "notification-audio-test"], self.helper.commands)

    def test_reopening_updates_shows_restart_for_a_downloaded_update_without_a_network_check(self):
        self.helper.replies["update-history"] = '{"ok":false,"items":[],"state":"idle","staged":true}'
        select_settings_page(self.window, "updates")
        action = self.window.findChild(QObject, "stagedUpdateRestart")
        check = self.window.findChild(QObject, "updateAction")
        self.assertIsNotNone(action)
        self.assertIsNotNone(check)
        self.wait_for(lambda: action.property("visible"))
        self.assertEqual(action.property("text"), self.words.i18n("Restart now"))
        self.assertEqual(check.property("text"), self.words.i18n("Check for updates"))
        self.assertNotIn(["helper", "update-check"], self.helper.commands)
        self.assertNotIn(["helper", "update"], self.helper.commands)

        self.assertTrue(QMetaObject.invokeMethod(action, "clicked"))
        self.assertIn(["helper", "restart"], self.helper.commands)

        self.helper.replies["update-history"] = '{"ok":true,"items":[],"state":"idle","staged":false}'
        self.assertTrue(QMetaObject.invokeMethod(self.window, "loadUpdateHistory"))
        self.wait_for(lambda: not action.property("visible"))

    def test_failed_restart_reports_failure_and_successful_retry_clears_it(self):
        self.helper.replies["update-history"] = '{"ok":true,"items":[],"staged":true}'
        self.helper.replies["restart"] = '{"ok":false}'
        select_settings_page(self.window, "updates")
        action = self.window.findChild(QObject, "stagedUpdateRestart")
        feedback = self.window.findChild(QObject, "restartFeedback")
        self.wait_for(lambda: action.property("visible"))
        QMetaObject.invokeMethod(action, "clicked")
        self.wait_for(lambda: bool(self.window.property("restartProblem")))
        self.assertTrue(feedback.property("visible"))
        self.assertEqual(feedback.property("title"), self.words.i18n("Couldn’t open the restart confirmation. Try again."))
        self.assertTrue(self.window.property("updateStaged"))
        self.helper.replies["restart"] = '{"ok":true}'
        retry = next(item for item in feedback.findChildren(QObject) if item.property("text") == self.words.i18n("Try again"))
        QMetaObject.invokeMethod(retry, "clicked")
        self.wait_for(lambda: not self.window.property("restartProblem"))
        self.assertEqual(self.helper.commands.count(["helper", "restart"]), 2)

    def test_a_status_reply_started_before_install_cannot_hide_restart(self):
        self.helper.hold_history = True
        self.helper.replies["update-check"] = '{"ok":true,"system":true,"version":"0.9.8-8"}'
        self.helper.replies["update"] = '{"ok":true,"staged":true}'
        select_settings_page(self.window, "updates")
        action = self.window.findChild(QObject, "updateAction")
        self.assertIsNotNone(action)
        self.wait_for(lambda: self.helper.pending_history)
        self.assertTrue(QMetaObject.invokeMethod(action, "clicked"))
        self.wait_for(lambda: self.window.property("updateState") == "available")
        self.assertTrue(QMetaObject.invokeMethod(action, "clicked"))
        self.wait_for(lambda: self.window.property("updateState") == "done")
        self.assertTrue(self.window.property("updateStaged"))
        self.assertFalse(action.property("restartReady"), "Wait for the coherent post-install read")
        self.helper.complete(self.helper.pending_history.pop(), '{"ok":true,"items":[],"state":"idle","staged":false}', 0, "")
        self.wait_for(lambda: self.helper.pending_history)
        self.assertTrue(self.window.property("updateStaged"))
        self.assertFalse(action.property("restartReady"))
        self.helper.complete(self.helper.pending_history.pop(), '{"ok":true,"items":[],"state":"idle","staged":true}', 0, "")
        self.wait_for(lambda: not self.window.property("updateHistoryBusy"))
        self.assertTrue(action.property("restartReady"))

    def test_restart_follows_the_staged_update_even_if_an_app_update_fails(self):
        select_settings_page(self.window, "updates")
        action = self.window.findChild(QObject, "updateAction")
        self.assertIsNotNone(action)
        self.helper.replies["update-check"] = '{"ok":true,"system":true,"version":"0.9.8-5"}'
        for reply, state, restart_ready in (
            ({"ok": True, "staged": False}, "done", False),
            ({"ok": False, "staged": True, "message": "App update failed"}, "failed", True),
        ):
            with self.subTest(reply=reply):
                self.window.setProperty("updateState", "idle")
                self.helper.replies["update"] = json.dumps(reply)
                action.forceActiveFocus()
                QTest.keyClick(self.window, Qt.Key_Return)
                self.wait_for(lambda: self.window.property("updateState") == "available")
                self.assertEqual(action.property("text"), self.words.i18n("Install"))
                QTest.keyClick(self.window, Qt.Key_Return)
                self.wait_for(lambda: self.window.property("updateState") == state)
                self.wait_for(lambda: self.window.property("previousCheckState") == "ready")
                self.assertEqual(action.property("restartReady"), restart_ready)

    def test_app_remote_failure_keeps_the_system_install_button_available(self):
        select_settings_page(self.window, "updates")
        action = self.window.findChild(QObject, "updateAction")
        message = "App updates couldn't be checked. Remote unavailable."
        self.helper.replies["update-check"] = json.dumps(dict(ok=True, system=True,
            version="0.9.8-5", apps=0, message=message))
        action.forceActiveFocus()
        QTest.keyClick(self.window, Qt.Key_Return)
        self.wait_for(lambda: self.window.property("updateState") == "available")
        self.assertEqual(action.property("text"), self.words.i18n("Install"))
        self.assertEqual(self.window.property("updateMessage"), message)
        self.helper.replies["update"] = '{"ok":true,"staged":true}'
        QTest.keyClick(self.window, Qt.Key_Return)
        self.wait_for(lambda: self.window.property("updateState") == "done")
        self.wait_for(lambda: self.window.property("previousCheckState") == "ready")
        self.assertTrue(action.property("restartReady"))

    def test_unreadable_update_check_recovers_without_losing_a_pending_restart(self):
        self.helper.held_commands = {"update-check"}
        self.helper.replies["update-history"] = '{"ok":true,"items":[],"state":"idle","staged":true}'
        select_settings_page(self.window, "updates")
        action = self.window.findChild(QObject, "updateAction")
        restart = self.window.findChild(QObject, "stagedUpdateRestart")
        self.wait_for(lambda: restart.property("visible"))
        for response, code in (("null", 0), ('{"ok":true}', 0),
                               ('{"ok":true,"system":false,"apps":0}', 1)):
            with self.subTest(response=response, code=code):
                QMetaObject.invokeMethod(action, "clicked")
                self.wait_for(lambda: self.helper.pending_commands)
                self.helper.complete(self.helper.pending_commands.pop(), response, code, "")
                self.wait_for(lambda: self.window.property("updateState") == "failed")
                self.assertTrue(action.property("enabled"))
                self.wait_for(lambda: action.property("restartReady"))
                self.window.setProperty("updateState", "")
        self.helper.held_commands.clear()
        self.helper.replies["update-check"] = '{"ok":true,"system":false,"apps":0}'
        QMetaObject.invokeMethod(action, "clicked")
        self.wait_for(lambda: self.window.property("updateState") == "none")
        self.assertTrue(restart.property("visible"))

    def test_interrupted_install_reply_returns_controls_for_retry(self):
        self.helper.held_commands = {"update"}
        select_settings_page(self.window, "updates")
        action = self.window.findChild(QObject, "updateAction")
        for response, code in (("null", 0), ('{"ok":true,"staged":false}', 1)):
            with self.subTest(response=response, code=code):
                self.window.setProperty("updateState", "available")
                QMetaObject.invokeMethod(action, "clicked")
                self.wait_for(lambda: self.helper.pending_commands)
                self.helper.complete(self.helper.pending_commands.pop(), response, code, "")
                self.wait_for(lambda: self.window.property("updateState") == "failed")
                self.assertEqual(action.property("text"), self.words.i18n("Try again"))
                self.assertTrue(action.property("enabled"))

    def test_beta_failure_recovers_and_a_disabled_beta_offer_stays_hidden(self):
        beta = {"version": "0.9.8-8", "number": 1, "tag": "0.9.8-8-beta.1"}
        self.helper.held_commands = {"update-check", "install-beta"}
        select_settings_page(self.window, "updates")
        self.window.setProperty("showBetas", True)
        self.window.setProperty("betaFound", beta)
        self.window.setProperty("betaChecked", True)
        install = self.window.findChild(QObject, "betaInstall")
        self.wait_for(lambda: not self.window.property("updateHistoryBusy"))
        self.helper.replies["update-history"] = '{"ok":true,"items":[],"state":"idle","staged":true}'
        QMetaObject.invokeMethod(install, "clicked")
        self.wait_for(lambda: self.helper.pending_commands)
        self.helper.complete(self.helper.pending_commands.pop(), "null", 0, "")
        self.wait_for(lambda: self.window.property("betaState") == "failed")
        self.assertTrue(install.property("enabled"))
        self.wait_for(lambda: self.window.property("updateStaged"))

        action = self.window.findChild(QObject, "updateAction")
        QMetaObject.invokeMethod(action, "clicked")
        self.wait_for(lambda: self.helper.pending_commands)
        QMetaObject.invokeMethod(self.window, "flipBetas")
        self.assertFalse(self.window.property("showBetas"))
        self.helper.complete(self.helper.pending_commands.pop(), json.dumps(dict(ok=True, system=False,
                              apps=0, beta=beta)), 0, "")
        self.wait_for(lambda: self.window.property("updateState") == "none")
        self.assertFalse(self.window.property("betaChecked"))
        self.assertIsNone(self.window.property("betaFound"))

    def test_betas_show_only_when_asked_and_install_only_from_their_own_button(self):
        beta = {"version": "0.9.8-7", "number": 1, "tag": "0.9.8-7-beta.1",
                "notes": "https://github.com/HappyHamster135/Monet/releases/tag/v0.9.8-7-beta.1"}
        # The choice is kept (QtCore's Settings): each test starts and ends with it off.
        self.window.setProperty("showBetas", False)
        self.helper.replies["about"] = json.dumps({"monet": "0.9.8-6", "beta": 0})
        self.helper.replies["update-check"] = json.dumps(dict(ok=True, system=False, apps=0, beta=beta, betaMessage=None))
        select_settings_page(self.window, "updates")
        self.wait_for(lambda: self.item("updateTitle").property("text") == "Monet 0.9.8-6")
        switch, row, action = self.item("betaSwitch"), self.item("betaRow"), self.item("updateAction")
        self.assertFalse(self.window.property("showBetas"))
        self.assertFalse(row.property("visible"))

        # Off, the normal check never asks for a beta.
        action.forceActiveFocus()
        QTest.keyClick(self.window, Qt.Key_Return)
        self.wait_for(lambda: self.window.property("updateState") == "none")
        self.assertIn(["helper", "update-check"], self.helper.commands)
        self.assertFalse(row.property("visible"))

        # Turned on, it looks at once and shows the beta, with its notes; nothing installs.
        switch.forceActiveFocus()
        QTest.keyClick(self.window, Qt.Key_Return)
        self.wait_for(lambda: self.window.property("betaCheckState") == "ready")
        self.assertIn(["helper", "update-check", "beta"], self.helper.commands)
        self.assertEqual(row.property("title"), "Monet 0.9.8-7 beta 1")
        self.assertIn("Not fully tested yet", row.property("detail"))
        self.assertTrue(self.item("betaNotes").property("visible"))
        install = self.item("betaInstall")
        self.assertEqual(install.property("text"), self.words.i18n("Install beta"))
        self.assertFalse(any(command[1] in ("update", "install-beta") for command in self.helper.commands))

        # Install beta: exactly the one shown, then a restart.
        self.helper.replies["install-beta"] = '{"ok":true,"staged":true,"message":"Done. Restart your PC to use the beta."}'
        install.forceActiveFocus()
        QTest.keyClick(self.window, Qt.Key_Return)
        self.wait_for(lambda: self.window.property("betaState") == "done")
        self.assertIn(["helper", "install-beta", "0.9.8-7-beta.1"], self.helper.commands)
        self.assertFalse(any(command[1] == "update" for command in self.helper.commands))
        self.wait_for(lambda: self.item("betaRestart").property("visible"))
        self.assertFalse(install.property("visible"))

        # Turned off: no beta shown, and the check is the release's again.
        switch.forceActiveFocus()
        QTest.keyClick(self.window, Qt.Key_Return)
        self.wait_for(lambda: not row.property("visible"))
        count = self.helper.commands.count(["helper", "update-check"])
        action.forceActiveFocus()
        QTest.keyClick(self.window, Qt.Key_Return)
        self.wait_for(lambda: self.helper.commands.count(["helper", "update-check"]) == count + 1)

    def test_a_beta_says_so_and_its_release_is_not_called_fixes(self):
        self.window.setProperty("showBetas", False)
        self.helper.replies["about"] = json.dumps({"monet": "0.9.8-7", "beta": 2})
        select_settings_page(self.window, "updates")
        self.wait_for(lambda: self.item("updateTitle").property("text") == "Monet 0.9.8-7 beta 2")
        self.helper.replies["update-check"] = '{"ok":true,"system":true,"apps":0,"version":"0.9.8-7"}'
        action = self.item("updateAction")
        action.forceActiveFocus()
        QTest.keyClick(self.window, Qt.Key_Return)
        self.wait_for(lambda: self.window.property("updateState") == "available")
        self.assertEqual(self.item("updateTitle").property("text"), "Monet 0.9.8-7 is ready")
        # No beta found, or none could be looked for: said plainly, with nothing to install.
        self.helper.replies["update-check"] = json.dumps(dict(ok=True, system=False, apps=0, beta=None,
                                                              betaMessage="Monet couldn't look for a new version."))
        self.window.setProperty("updateState", "")
        self.item("betaSwitch").forceActiveFocus()
        QTest.keyClick(self.window, Qt.Key_Return)
        row = self.item("betaRow")
        self.wait_for(lambda: self.window.property("betaCheckState") == "failed")
        self.assertEqual(row.property("title"), "Couldn't check beta versions")
        self.assertEqual(row.property("detail"), "Monet couldn't look for a new version.")
        self.assertFalse(self.item("betaInstall").property("visible"))
        self.window.setProperty("showBetas", False)

    def test_saved_system_checks_distinguish_failure_from_none_and_keep_confirmed_restart(self):
        self.helper.held_commands.add("update-history")
        select_settings_page(self.window, "updates")
        row = self.item("previousStatusRow")
        refresh = self.item("previousRefresh")
        self.wait_for(lambda: self.window.property("previousCheckState") == "loading")
        self.assertIn("Checking", row.property("detail"))
        self.assertFalse(refresh.property("enabledPill"))
        QMetaObject.invokeMethod(self.window, "loadPrevious")
        self.assertEqual(self.helper.commands.count(["helper", "update-history"]), 1)
        for response, code in (("null", 0), ("[]", 0), ('{"ok":true,"previous":[]}', 0),
                               ('{"ok":true,"previous":{"pending":true}}', 0),
                               ('{"ok":true,"previous":{}}', 1)):
            ticket = self.helper.pending_commands.pop()
            self.helper.complete(ticket, response, code, "")
            self.wait_for(lambda: self.window.property("previousCheckState") == "failed")
            self.assertIn("Couldn't check", row.property("detail"))
            self.assertTrue(refresh.property("enabledPill"))
            QMetaObject.invokeMethod(self.window, "goBack")
            QMetaObject.invokeMethod(refresh, "clicked")
        ticket = self.helper.pending_commands.pop()
        self.helper.complete(ticket, self.helper.history(), 0, "")
        self.wait_for(lambda: self.window.property("previousCheckState") == "ready")
        self.assertIn("no previous system", row.property("detail"))
        self.assertFalse(self.item("rollbackPc").property("visible"))
        # A failed refresh must not erase a boot selection already confirmed by the helper.
        saved = dict(version="0.9.9-1", date="2026-11-24", pending=True)
        self.window.setProperty("previous", saved)
        QMetaObject.invokeMethod(self.window, "loadPrevious")
        self.helper.complete(self.helper.pending_commands.pop(), '{"ok":false,"previous":{}}', 0, "")
        self.wait_for(lambda: self.window.property("previousCheckState") == "failed")
        self.assertTrue(self.item("rollbackRestart").property("visible"))
        self.assertEqual(self.window.property("previous"), saved)
        self.assertFalse(any(c[1] in ("rollback", "restart") for c in self.helper.commands))

    def test_failed_rollback_never_promises_a_restart_and_allows_retry(self):
        saved = dict(version="0.9.8-9", date="2026-11-24", pending=False)
        self.helper.replies["previous"] = json.dumps(dict(ok=True, previous=saved))
        self.helper.held_commands.add("rollback")
        select_settings_page(self.window, "updates")
        row, button = self.item("previousBuildRow"), self.item("rollbackPc")
        restart = self.item("rollbackRestart")
        self.wait_for(lambda: "0.9.8-9" in row.property("title"))
        self.helper.held_commands.add("update-history")
        QMetaObject.invokeMethod(self.window, "loadPrevious")
        old_read = self.helper.pending_commands.pop()
        QMetaObject.invokeMethod(self.window, "goBack")
        self.assertNotIn(["helper", "rollback"], self.helper.commands)
        self.helper.held_commands.discard("update-history")
        self.helper.complete(old_read, self.helper.history(), 0, "")
        self.wait_for(lambda: self.window.property("previousCheckState") == "ready")
        QMetaObject.invokeMethod(button, "clicked")
        QMetaObject.invokeMethod(button, "clicked")
        self.assertTrue(self.window.property("rollbackBusy"))
        self.assertFalse(button.property("enabledPill"))
        self.assertFalse(restart.property("visible"))
        self.assertNotIn("next restart", row.property("title"))
        QMetaObject.invokeMethod(self.window, "goBack")
        self.assertEqual(self.helper.commands.count(["helper", "rollback"]), 1)
        ticket = self.helper.pending_commands.pop()
        self.helper.complete(ticket, '{"ok":false,"message":"Read-only file system"}', 0, "")
        self.wait_for(lambda: not self.window.property("rollbackBusy"))
        self.wait_for(lambda: self.window.property("previousCheckState") == "ready")
        self.assertEqual(row.property("detail"), "Read-only file system")
        self.assertTrue(button.property("enabledPill"))
        self.assertFalse(restart.property("visible"))

        # A retry changes the message only after the backend confirms the boot selection.
        QMetaObject.invokeMethod(self.window, "goBack")
        ticket = self.helper.pending_commands.pop()
        self.helper.complete(ticket, json.dumps(dict(ok=True, previous=dict(saved, pending=True))), 0, "")
        self.wait_for(lambda: restart.property("visible"))
        self.assertIn("next restart", row.property("title"))
        self.assertFalse(self.window.property("rollbackProblem"))
        self.helper.complete(old_read, json.dumps(saved), 0, "")
        QTest.qWait(20)
        self.assertTrue(restart.property("visible"), "An older status read must not undo the confirmed rollback")
        self.assertNotIn(["helper", "restart"], self.helper.commands)
        QMetaObject.invokeMethod(self.window, "goBack")
        self.assertEqual(self.helper.commands.count(["helper", "rollback"]), 2)

    def test_malformed_or_failed_rollback_response_never_sets_pending(self):
        saved = dict(version="0.9.8-9", date="2026-11-24", pending=False)
        self.helper.replies["previous"] = json.dumps(dict(ok=True, previous=saved))
        self.helper.held_commands.add("rollback")
        select_settings_page(self.window, "updates")
        self.wait_for(lambda: self.window.property("previous").toVariant().get("version") == "0.9.8-9")
        for response, code in (("bad", 0), ("null", 0), ('{"ok":true}', 0),
                               (json.dumps(dict(ok=True, previous=dict(saved, pending=True))), 1)):
            QMetaObject.invokeMethod(self.window, "goBack")
            ticket = self.helper.pending_commands.pop()
            self.helper.complete(ticket, response, code, "")
            self.wait_for(lambda: bool(self.window.property("rollbackProblem")))
            self.wait_for(lambda: self.window.property("previousCheckState") == "ready")
            self.assertFalse(self.window.property("previous").toVariant()["pending"])
            self.assertFalse(self.item("rollbackRestart").property("visible"))

    def test_rollback_labels_distinguish_betas_rebuilds_and_local_test_systems(self):
        self.helper.replies["about"] = json.dumps({"monet": "0.9.8-9", "beta": 3})
        self.helper.replies["previous"] = json.dumps(dict(ok=True, previous=dict(version="0.9.8-9", beta=2, date="2026-11-24", build="abc12345", pending=False)))
        select_settings_page(self.window, "updates")
        row = self.item("previousBuildRow")
        self.wait_for(lambda: row.property("title") == "Go back to Monet 0.9.8-9 beta 2")
        self.assertIn("Build abc12345", row.property("detail"))
        self.assertIn("Built on 2026-11-24", row.property("detail"))
        self.window.setProperty("previous", dict(version="0.9.8-9", beta=3, sameVersion=True, date="2026-11-24"))
        self.assertEqual(row.property("title"), "Go back to the previous build of Monet 0.9.8-9 beta 3")
        self.assertIn("same version number", row.property("detail"))
        self.window.setProperty("previous", dict(version="0.9.8-9", beta=0, localBuild=True,
                                               sameVersion=True, pending=True, date="2026-11-24"))
        self.assertIn("previous build of Monet 0.9.8-9 (local build)", row.property("title"))
        self.assertIn("starts at your next restart", row.property("title"))
        self.assertFalse(self.item("rollbackPc").property("visible"))
        self.assertFalse(any(c[1] in ("rollback", "restart") for c in self.helper.commands))

    def test_updates_identifies_the_running_local_build(self):
        self.helper.replies["about"] = json.dumps({"monet": "0.9.8-9", "beta": 0, "localBuild": True})
        select_settings_page(self.window, "updates")
        self.wait_for(lambda: self.item("updateTitle").property("text") == "Monet 0.9.8-9 (local build)")

    def test_update_action_moves_below_readable_text_in_narrow_windows(self):
        self.engine.rootContext().setContextProperty('windowArea', dict(width=1280, height=960))
        select_settings_page(self.window, 'updates')
        self.window.resize(760, 600)
        grid, description, button = self.item('updateSummary'), self.item('updateDescription'), self.item('updateAction')
        self.wait_for(lambda: grid.property('compact') and button.y() >= description.y() + description.height())
        self.assertGreaterEqual(description.width(), 230)
        self.window.resize(1000, 780)
        self.wait_for(lambda: not grid.property('compact') and button.x() > description.x() + description.width())
        self.assertGreaterEqual(description.width(), 230)

    def test_security_shows_unknown_and_pending_checks_in_the_overview(self):
        state = dict(secureBoot="on", encrypted=True, encryptionSetup="complete",
                     firewall="unavailable", selinux="enforcing", autoUpdates="on",
                     updateWaiting=False, network={"known": True, "devices": []})
        self.helper.replies["security"] = json.dumps(state)
        self.helper.replies["firmware-check"] = '{"ok":true,"updates":[]}'
        select_settings_page(self.window, "security")
        self.wait_for(lambda: self.window.property("securityChecked"))
        overview = self.window.findChild(QObject, "security-overview")
        self.assertIn("couldn’t be completed", overview.property("title"))

        self.helper.replies["security"] = json.dumps(dict(state, firewall="on", encryptionSetup="pending"))
        QMetaObject.invokeMethod(self.window, "loadSecurity", Q_ARG("QVariant", False))
        self.wait_for(lambda: overview.property("title") == "Finishing disk encryption.")
        action = self.window.findChild(QObject, "security-overview-action")
        action.forceActiveFocus()
        QTest.keyClick(self.window, Qt.Key_Return)
        self.wait_for(lambda: self.window.findChild(QObject, "search-security-device").hasActiveFocus())

    def test_security_waits_for_the_first_result_before_showing_errors(self):
        self.helper.held_commands.add("security")
        select_settings_page(self.window, "security")
        self.wait_for(lambda: bool(self.helper.pending_commands))
        self.assertFalse(self.window.property("securityChecked"))
        self.assertEqual(self.item("security-overview").property("title"), "Checking this PC…")
        titles = {"Secure Boot", "Encryption", "App isolation", "Firewall",
                  "Ports for nearby devices", "Automatic updates", "Recent activity"}
        rows = {row.property("title"): row for row in self.window.findChildren(QObject)
                if row.metaObject().indexOfProperty("detail") >= 0 and row.property("title") in titles}
        self.assertEqual(rows.keys(), titles)
        for row in rows.values():
            self.assertEqual(row.property("detail"), "")

        self.helper.complete(self.helper.pending_commands.pop(), "{}", 1, "")
        self.wait_for(lambda: self.window.property("securityChecked"))
        for row in rows.values():
            self.assertIn("couldn’t", row.property("detail").lower())

    def test_security_does_not_turn_a_failed_firewall_action_into_success(self):
        self.helper.replies["security"] = '{"secureBoot":"on","firewall":"off"}'
        self.helper.held_commands.add("firewall-on")
        select_settings_page(self.window, "security")
        self.wait_for(lambda: self.window.property("securityChecked"))
        action = self.window.findChild(QObject, "security-overview-action")
        action.forceActiveFocus()
        QTest.keyClick(self.window, Qt.Key_Return)
        self.wait_for(lambda: self.window.property("securityFixing") == "firewall-on")
        self.helper.complete(self.helper.pending_commands.pop(), "{}", 1, "")
        self.wait_for(lambda: bool(self.window.property("securityProblem"))
                      and not self.window.property("securityChecking"))
        self.assertEqual(self.window.findChild(QObject, "security-overview").property("title"), "The firewall is off.")

    def test_security_ignores_a_firewall_snapshot_started_before_a_change(self):
        network = dict(known=True, complete=True, sharingAsDefault=False, devices=[],
                       sharing={"apps": [], "ports": []},
                       appPorts=dict.fromkeys(("games", "localsend", "syncthing", "sunshine", "deskflow"), []))
        state = dict(secureBoot="on", firewall="on", networkActions=True, network=network)
        self.helper.replies.update(security=json.dumps(state), **{"firewall-sharing": '{"ok":true}'})
        select_settings_page(self.window, "security")
        self.wait_for(lambda: self.window.property("securityChecked"))
        games = self.item("security-sharing-app-games")
        self.assertFalse(games.property("checked"))

        self.helper.held_commands.add("security")
        QMetaObject.invokeMethod(self.window, "loadSecurity", Q_ARG("QVariant", False))
        old = self.helper.pending_commands.pop()
        games.forceActiveFocus(Qt.TabFocusReason)
        QTest.keyClick(self.window, Qt.Key_Space)
        self.wait_for(lambda: bool(self.helper.pending_commands))
        new = self.helper.pending_commands.pop()
        self.assertIn(["helper", "firewall-sharing", "games", "on"], self.helper.commands)
        self.assertFalse(games.property("tappable"))

        updated = dict(state, network=dict(network, sharing={"apps": ["games"], "ports": []}))
        self.helper.complete(new, json.dumps(updated), 0, "")
        self.wait_for(lambda: games.property("checked") and games.property("tappable"))
        self.helper.complete(old, json.dumps(state), 0, "")
        self.assertTrue(games.property("checked"))
        self.assertFalse(self.window.property("securityChecking"))
        self.assertTrue(games.hasActiveFocus())
        for key, text in ((Qt.Key_Space, " "), (Qt.Key_Return, "\r"), (Qt.Key_Enter, "\r")):
            with self.subTest(repeated_key=key):
                repeat = QKeyEvent(QEvent.KeyPress, key, Qt.NoModifier, text, True)
                self.app.sendEvent(self.window, repeat)
                self.assertNotIn(["helper", "firewall-sharing", "games", "off"], self.helper.commands)

    def test_security_network_controls_can_be_tabbed_and_activated(self):
        profile = dict(interface="eth0", uuid="6ac182e3-476f-4074-9600-c591f288c71c", name="Wired",
                       zone="monet", changeable=True)
        network = dict(known=True, complete=True, sharingAsDefault=False, devices=[profile],
                       sharing={"apps": [], "ports": [{"name": "Test", "port": "tcp/8765"}]},
                       appPorts=dict.fromkeys(("games", "localsend", "syncthing", "sunshine", "deskflow"), []))
        state = dict(secureBoot="on", firewall="on", firewallStrict=True, networkActions=True, network=network)
        self.helper.replies["security"] = json.dumps(state)
        select_settings_page(self.window, "security")
        self.wait_for(lambda: self.window.property("securityChecked"))
        self.item("search-security-network").forceActiveFocus(Qt.TabFocusReason)
        view = self.item("settingsScroller")
        actions = (
            ("security-default-firewall", Qt.Key_Return, ["firewall-strict", "off"]),
            ("security-sharing-profile-eth0", Qt.Key_Enter, ["firewall-network", profile["uuid"], "on"]),
            ("security-sharing-app-games", Qt.Key_Space, ["firewall-sharing", "games", "on"]),
            ("security-sharing-port-tcp/8765", Qt.Key_Return, ["firewall-remove-port", "tcp/8765"]),
        )
        for name, _, _ in actions:
            control = self.item(name)
            for _ in range(8):
                QTest.keyClick(self.window, Qt.Key_Tab)
                if control.hasActiveFocus():
                    break
            self.assertTrue(control.hasActiveFocus(), name)
            self.wait_for(lambda: 0 <= control.mapToItem(view, QPointF()).y() <= view.height() - control.height())

        for name, key, command in actions:
            with self.subTest(control=name):
                self.helper.replies[command[0]] = '{"ok":true}'
                self.item(name).forceActiveFocus(Qt.TabFocusReason)
                QTest.keyClick(self.window, key)
                self.wait_for(lambda: not self.window.property("securityFixing"))
                self.assertEqual(self.helper.commands.count(["helper", *command]), 1)

    def test_security_firmware_and_legacy_rules_review_focuses_cancel(self):
        self.helper.replies["security"] = json.dumps(dict(
            secureBoot="off", keyTrusted=True, firmwareRestartAvailable=True, firewall="on", networkActions=True,
            network=dict(known=True, devices=[], legacy=True, legacyPorts=[{"port": "7777"}]),
        ))
        self.helper.replies["firewall-clear-legacy"] = '{"ok":false}'
        self.helper.replies["firmware-setup"] = '{"ok":false}'
        select_settings_page(self.window, "security")
        self.wait_for(lambda: self.window.property("securityChecked"))

        for name, command in (("firmware", "firmware-setup"), ("legacy", "firewall-clear-legacy")):
            with self.subTest(action=name):
                review = self.item(f"security-{name}-review")
                review.forceActiveFocus(Qt.TabFocusReason)
                QTest.keyClick(self.window, Qt.Key_Return)
                cancel = self.item(f"security-{name}-cancel")
                self.assertTrue(cancel.hasActiveFocus())
                repeat = QKeyEvent(QEvent.KeyPress, Qt.Key_Return, Qt.NoModifier, "\r", True)
                self.app.sendEvent(self.window, repeat)
                self.assertTrue(cancel.hasActiveFocus())
                self.assertNotIn(["helper", command], self.helper.commands)
                QTest.keyClick(self.window, Qt.Key_Escape)
                self.assertTrue(self.window.isVisible())
                self.assertTrue(review.hasActiveFocus())
                confirm = self.item(f"security-{name}-confirm")
                self.assertFalse(confirm.isVisible())

                QTest.keyClick(self.window, Qt.Key_Space)
                self.assertTrue(cancel.hasActiveFocus())
                QTest.keyClick(self.window, Qt.Key_Enter)
                self.assertTrue(review.hasActiveFocus())
                self.assertNotIn(["helper", command], self.helper.commands)

                QTest.keyClick(self.window, Qt.Key_Enter)
                QTest.keyClick(self.window, Qt.Key_Tab)
                self.assertTrue(confirm.hasActiveFocus())
                QTest.keyClick(self.window, Qt.Key_Return)
                self.wait_for(lambda: bool(self.window.property("securityProblem")))
                self.assertEqual(self.helper.commands.count(["helper", command]), 1)
                self.assertFalse(confirm.isVisible())
                self.wait_for(lambda: not self.window.property("securityChecking"))

    def test_security_hides_firmware_restart_without_the_session_method(self):
        state = dict(secureBoot="off", keyTrusted=True, firmwareRestartAvailable=False)
        self.helper.replies["security"] = json.dumps(state)
        select_settings_page(self.window, "security")
        self.wait_for(lambda: self.window.property("securityChecked"))
        review = self.item("security-firmware-review")
        self.assertFalse(review.isVisible())
        self.assertIn("at startup", self.item("search-security-device").property("detail"))

        self.helper.replies["security"] = json.dumps(dict(state, firmwareRestartAvailable=True))
        QMetaObject.invokeMethod(self.window, "loadSecurity", Q_ARG("QVariant", False))
        self.wait_for(review.isVisible)
        review.forceActiveFocus(Qt.TabFocusReason)
        QTest.keyClick(self.window, Qt.Key_Return)
        self.assertTrue(self.item("security-firmware-confirm").isVisible())

        self.helper.replies["security"] = json.dumps(state)
        QMetaObject.invokeMethod(self.window, "loadSecurity", Q_ARG("QVariant", False))
        self.wait_for(lambda: self.window.property("securityConfirmation") == "")
        self.assertFalse(review.isVisible())
        self.assertNotIn(["helper", "firmware-setup"], self.helper.commands)

    def test_security_key_enrollment_waits_for_a_separate_restart(self):
        self.helper.replies["security"] = '{"secureBoot":"off","keyTrusted":false}'
        self.helper.replies["trust-key"] = '{"ok":true}'
        select_settings_page(self.window, "security")
        self.wait_for(lambda: self.window.property("securityChecked"))
        action = self.item("security-firmware-review")
        self.assertEqual(action.property("text"), "Trust Monet…")
        action.forceActiveFocus(Qt.TabFocusReason)
        QTest.keyClick(self.window, Qt.Key_Enter)
        self.wait_for(lambda: action.property("text") == "Restart")
        self.assertEqual(self.helper.commands.count(["helper", "trust-key"]), 1)
        self.assertNotIn(["helper", "restart"], self.helper.commands)
        action.forceActiveFocus(Qt.TabFocusReason)
        repeat = QKeyEvent(QEvent.KeyPress, Qt.Key_Enter, Qt.NoModifier, "\r", True)
        self.app.sendEvent(self.window, repeat)
        self.assertNotIn(["helper", "restart"], self.helper.commands)
        QTest.keyClick(self.window, Qt.Key_Enter)
        self.assertEqual(self.helper.commands.count(["helper", "restart"]), 1)

    def test_security_keeps_restart_available_with_automatic_updates_off(self):
        state = dict(secureBoot="on", encrypted=False, firewall="on", autoUpdates="off", updateWaiting=True)
        self.helper.replies["security"] = json.dumps(state)
        self.helper.replies["restart"] = '{"ok":false}'
        select_settings_page(self.window, "security")
        self.wait_for(lambda: self.window.property("securityChecked"))
        self.assertEqual(self.item("security-overview").property("title"), "Device security needs a look.")
        self.assertIn("An update is ready", self.item("search-security-updates").property("detail"))
        action = self.item("security-update-action")
        self.assertEqual(action.property("text"), "Restart")
        action.forceActiveFocus(Qt.TabFocusReason)
        QTest.keyClick(self.window, Qt.Key_Return)
        self.assertIn(["helper", "restart"], self.helper.commands)
        self.assertNotIn(["helper", "auto-updates", "on"], self.helper.commands)
        self.wait_for(lambda: "restart confirmation" in self.window.property("securityProblem"))
        self.assertEqual(action.property("text"), "Restart")
        self.helper.replies["restart"] = '{"ok":true}'
        action.forceActiveFocus(Qt.TabFocusReason)
        QTest.keyClick(self.window, Qt.Key_Return)
        self.wait_for(lambda: not self.window.property("securityFixing"))
        self.assertEqual(self.window.property("securityProblem"), "")

        self.helper.replies["security"] = json.dumps(dict(state, updateWaiting=False, lastUpdateFailed=True))
        QMetaObject.invokeMethod(self.window, "loadSecurity", Q_ARG("QVariant", False))
        self.wait_for(lambda: action.property("text") == "Open Updates")
        self.assertEqual(self.item("search-security-updates").property("detail"), "The last automatic update failed.")
        action.forceActiveFocus(Qt.TabFocusReason)
        QTest.keyClick(self.window, Qt.Key_Return)
        self.assertEqual(self.window.property("page"), "updates")
        self.wait_for(lambda: self.item("search-update-history").hasActiveFocus())

    def test_security_does_not_mark_an_unknown_check_as_healthy(self):
        network = {"known": True, "complete": True, "devices": [], "sharingAsDefault": False,
                   "sharing": {"apps": [], "ports": []}}
        state = dict(secureBoot="on", encrypted=True, encryptionSetup="complete", firewall="on",
                     selinux="enforcing", autoUpdates="on", updateWaiting=False,
                     network=network)
        available = '{"ok":true,"updates":[]}'
        self.helper.replies.update(security=json.dumps(state), **{"firmware-check": available})
        select_settings_page(self.window, "security")
        self.wait_for(lambda: self.window.property("securityChecked") and self.window.property("firmwareState") == "none")
        overview = self.item("security-overview")
        self.assertEqual(overview.property("title"), "The main checks look good.")
        for changes, firmware, firmware_state in (
            ({"secureBoot": "unavailable"}, available, "none"),
            ({"secureBoot": "unknown"}, available, "none"),
            ({"encrypted": None}, available, "none"),
            ({"firewall": "unavailable"}, available, "none"),
            ({"firewall": "unknown"}, available, "none"),
            ({"network": dict(network, complete=False, sharingAsDefault=None)}, available, "none"),
            ({"updateWaiting": None}, available, "none"),
            ({}, '{"ok":false,"unavailable":true}', "unavailable"),
            ({}, '{"ok":false}', "failed"),
        ):
            with self.subTest(changes=changes, firmware=firmware_state):
                self.helper.replies.update(security=json.dumps(dict(state, **changes)), **{"firmware-check": firmware})
                QMetaObject.invokeMethod(self.window, "loadSecurity", Q_ARG("QVariant", False))
                QMetaObject.invokeMethod(self.window, "checkFirmware")
                self.wait_for(lambda: not self.window.property("securityChecking")
                              and self.window.property("firmwareState") == firmware_state)
                self.assertIn("couldn’t be completed", overview.property("title"))
                if "network" in changes:
                    self.assertIn("couldn’t check all firewall rules",
                                  self.item("search-security-network").property("detail"))
                if "updateWaiting" in changes:
                    mark = self.item("security-update-mark")
                    self.assertFalse(mark.property("known"))
                    self.assertFalse(mark.property("good"))

    def test_security_keeps_removal_controls_available_when_the_default_zone_is_unknown(self):
        network = dict(known=True, complete=False, sharingAsDefault=None,
                       devices=[dict(interface="eth0", zone="monet", changeable=True),
                                dict(interface="eth1", zone="monet-shared", changeable=True)],
                       sharing={"apps": ["localsend"], "ports": []},
                       appPorts=dict.fromkeys(("games", "localsend", "syncthing", "sunshine", "deskflow"), []))
        state = dict(secureBoot="on", firewall="on", networkActions=True, network=network)
        self.helper.replies["security"] = json.dumps(state)
        select_settings_page(self.window, "security")
        self.wait_for(lambda: self.window.property("securityChecked"))

        self.assertFalse(self.item("security-sharing-profile-eth0").property("enabledPill"))
        self.assertTrue(self.item("security-sharing-profile-eth1").property("enabledPill"))
        self.assertFalse(self.item("security-sharing-app-games").property("tappable"))
        self.assertTrue(self.item("security-sharing-app-localsend").property("tappable"))

        self.helper.replies["security"] = json.dumps(dict(state, network=dict(network, complete=True, sharingAsDefault=False)))
        QMetaObject.invokeMethod(self.window, "loadSecurity", Q_ARG("QVariant", False))
        self.wait_for(lambda: not self.window.property("securityChecking"))
        self.assertTrue(self.item("security-sharing-profile-eth0").property("enabledPill"))
        self.assertTrue(self.item("security-sharing-app-games").property("tappable"))

    def test_security_keeps_an_in_progress_firmware_update_visible(self):
        state = dict(secureBoot="on", encrypted=True, encryptionSetup="complete", firewall="on",
                     selinux="enforcing", autoUpdates="on", updateWaiting=False,
                     network={"known": True, "complete": True, "devices": [], "sharing": {"apps": [], "ports": []}})
        self.helper.replies.update(security=json.dumps(state), **{
            "firmware-check": '{"ok":true,"updates":[{"device":"Dock","version":"2","restart":true}]}'
        })
        self.helper.held_commands.add("firmware-update")
        select_settings_page(self.window, "security")
        self.wait_for(lambda: self.window.property("securityChecked")
                      and self.window.property("firmwareState") == "available")
        overview = self.item("security-overview")
        QMetaObject.invokeMethod(self.window, "installFirmware")
        self.assertEqual(overview.property("title"), "Updating firmware…")
        checks = self.helper.commands.count(["helper", "firmware-check"])
        QMetaObject.invokeMethod(self.window, "checkFirmware")
        self.assertEqual(self.helper.commands.count(["helper", "firmware-check"]), checks)
        self.helper.complete(self.helper.pending_commands.pop(), '{"ok":true}', 0, "")
        self.wait_for(lambda: self.window.property("firmwareState") == "done")
        self.assertTrue(self.window.property("firmwareRestart"))
        self.assertEqual(overview.property("title"), "Updates need a look.")
        QMetaObject.invokeMethod(self.window, "checkFirmware")
        self.assertEqual(self.helper.commands.count(["helper", "firmware-check"]), checks)
        self.assertEqual(self.window.property("firmwareState"), "done")

    def test_retained_install_review_consent_busy_and_failed_cleanup(self):
        item = dict(id='previous-install-'+'a'*16, token='b'*64, time=1793782800000, homes=1, bytes=None)
        select_settings_page(self.window, 'storage'); QTest.qWait(80)
        self.assertFalse(any(c[1] == 'storage-recovery' for c in self.helper.commands))
        self.helper.replies['storage-recovery'] = json.dumps(dict(ok=True, items=[item]))
        QMetaObject.invokeMethod(self.item('scanRetained'), 'clicked'); QTest.qWait(60)
        self.helper.replies['storage-recovery'] = json.dumps(dict(ok=True, item=item))
        QMetaObject.invokeMethod(self.item('reviewRetained-'+item['id']), 'clicked'); QTest.qWait(80)
        self.assertFalse(self.item('deleteRetained').property('enabledPill'))
        # The function itself also checks consent; invoking a signal cannot bypass it.
        QMetaObject.invokeMethod(self.item('deleteRetained'), 'clicked'); QTest.qWait(20)
        self.assertFalse(any(c[1:3] == ['storage-recovery', 'delete'] for c in self.helper.commands))
        self.window.setProperty('retainedConsent', True)
        self.helper.held_commands.add('storage-recovery')
        QMetaObject.invokeMethod(self.item('deleteRetained'), 'clicked')
        QMetaObject.invokeMethod(self.item('deleteRetained'), 'clicked')
        self.assertEqual(sum(c[1:3] == ['storage-recovery', 'delete'] for c in self.helper.commands), 1)
        self.assertTrue(self.window.property('retainedBusy'))
        self.helper.complete(self.helper.pending_commands[-1], '{"ok":false,"state":"changed"}', 1, '')
        QTest.qWait(40)
        self.assertFalse(self.window.property('retainedBusy'))
        self.assertIsNone(self.window.property('retainedReview'))
        self.assertIn('changed or is in use', self.window.property('retainedMessage'))

    def test_recovery_diagnostics_are_explicit_coalesced_and_previewed(self):
        select_settings_page(self.window, 'recovery'); QTest.qWait(80)
        self.assertFalse(any(c[1] == 'troubleshooting' for c in self.helper.commands))
        self.helper.held_commands.add('troubleshooting')
        for _ in range(3): QMetaObject.invokeMethod(self.item('checkRecoveryHealth'), 'clicked')
        self.assertEqual(sum(c[1] == 'troubleshooting' for c in self.helper.commands), 1)
        data = dict(ok=True, low=True, rollback=True, services=[], report='Monet recovery check\nLow disk space: yes')
        self.helper.complete(self.helper.pending_commands[-1], json.dumps(data), 0, '')
        QTest.qWait(60)
        self.assertEqual(self.item('recoveryReport').property('text'), data['report'])
        self.assertFalse(self.window.property('healthBusy'))
        self.assertFalse(any(c[1] in ('rollback', 'restart', 'update') for c in self.helper.commands))

    def test_failed_or_incomplete_health_reply_keeps_the_previous_report_and_allows_retry(self):
        select_settings_page(self.window, 'recovery')
        self.window.setProperty('health', dict(ok=True, low=False, rollback=None, services=[], report='Previously checked'))
        self.helper.held_commands.add('troubleshooting')
        for result, code in (('null', 0), ('[]', 0), ('{"ok":true}', 0),
                             ('{"ok":true,"services":[],"report":"New"}', 1)):
            QMetaObject.invokeMethod(self.window, 'checkHealth')
            self.helper.complete(self.helper.pending_commands.pop(), result, code, '')
            self.wait_for(lambda: not self.window.property('healthBusy'))
            self.assertTrue(self.window.property('healthError'))
            self.assertEqual(self.window.property('health')['report'], 'Previously checked')
        QMetaObject.invokeMethod(self.window, 'checkHealth')
        self.helper.complete(self.helper.pending_commands.pop(), '{"ok":true,"low":false,"rollback":null,"services":[],"report":"New"}', 0, '')
        self.wait_for(lambda: not self.window.property('healthBusy'))
        self.assertFalse(self.window.property('healthError'))
        self.assertEqual(self.window.property('health').toVariant()['report'], 'New')

    def test_earlier_copy_keeps_selection_coalesces_clicks_and_reports_failure(self):
        item = dict(name='2026-11-04 09.00', time=1793782800000, size=12, folder=False)
        self.window.setProperty('earlier', dict(file='/home/test/letter.txt', name='letter.txt', versions=[item]))
        self.helper.held_commands.add('put-back')
        for _ in range(2):
            self.assertTrue(QMetaObject.invokeMethod(self.window, 'useEarlier',
                            Q_ARG('QVariant', 'put-back'), Q_ARG('QVariant', item)))
        actions = [c for c in self.helper.commands if c[1] == 'put-back']
        self.assertEqual(actions, [['helper', 'put-back', '/home/test/letter.txt'.encode().hex(), item['name'].encode().hex()]])
        self.assertTrue(self.window.property('earlierBusy'))
        self.helper.complete(self.helper.pending_commands[-1], '{"ok":false,"state":"failed"}', 0, '')
        QTest.qWait(30)
        self.assertFalse(self.window.property('earlierBusy'))
        self.assertIn('free space', self.window.property('earlierMessage'))
        self.helper.held_commands.clear()
        self.helper.replies['put-back'] = '{"ok":true,"state":"restored"}'
        QMetaObject.invokeMethod(self.window, 'useEarlier', Q_ARG('QVariant', 'put-back'), Q_ARG('QVariant', item))
        self.wait_for(lambda: not self.window.property('earlierBusy'))
        self.assertIn('beside your file', self.window.property('earlierMessage'))

    def profile_fixture(self):
        item = dict(id='1'*32, fingerprint='a'*64, time=1793782800000, status='done',
                    settings=4, shortcuts=1, remaining=5, areas=['appearance', 'shortcuts'])
        self.helper.replies['profile-recovery'] = json.dumps(dict(ok=True, state='ready', items=[item]))
        select_settings_page(self.window, 'recovery'); QTest.qWait(80)
        return item

    def test_profile_undo_requires_review_and_protects_against_double_submission(self):
        item = self.profile_fixture()
        QMetaObject.invokeMethod(self.window, 'undoProfile')
        self.assertFalse(any(len(c) > 2 and c[1] == 'profile-recovery' for c in self.helper.commands))
        review = self.item('reviewProfile-'+item['id'])
        self.assertIsNotNone(review); QMetaObject.invokeMethod(review, 'clicked'); QTest.qWait(20)
        self.assertIsNotNone(self.window.property('profileReview'))
        cancel = self.item('cancelProfileUndo-'+item['id'])
        QMetaObject.invokeMethod(cancel, 'clicked'); QTest.qWait(10)
        self.assertIsNone(self.window.property('profileReview'))
        QMetaObject.invokeMethod(review, 'clicked')
        self.helper.held_commands.add('profile-recovery')
        confirm = self.item('confirmProfileUndo-'+item['id'])
        QMetaObject.invokeMethod(confirm, 'clicked'); QMetaObject.invokeMethod(confirm, 'clicked')
        actions = [c for c in self.helper.commands if c[1] == 'profile-recovery' and len(c) == 4]
        self.assertEqual(actions, [['helper', 'profile-recovery', item['id'], item['fingerprint']]])
        self.assertTrue(self.window.property('profileRestoring'))
        self.helper.held_commands.clear()
        self.helper.complete(self.helper.pending_commands[-1], '{"ok":false,"state":"conflicts","restored":4,"kept":1}', 0, '')
        QTest.qWait(80)
        self.assertFalse(self.window.property('profileRestoring'))
        self.assertIn('Newer choices', self.window.property('profileMessage'))
        self.assertFalse(any(c[1] in ('restart', 'rollback', 'look-reset') for c in self.helper.commands))

    def test_escape_dismisses_a_review_and_keeps_an_in_progress_undo_open(self):
        item = self.profile_fixture()
        review = self.item('reviewProfile-' + item['id'])
        QMetaObject.invokeMethod(review, 'clicked')
        QTest.qWait(20)
        QTest.keyClick(self.window, Qt.Key_Escape)
        self.assertTrue(self.window.isVisible())
        self.assertIsNone(self.window.property('profileReview'))
        self.assertTrue(review.hasActiveFocus())
        QMetaObject.invokeMethod(review, 'clicked')
        QTest.qWait(20)
        self.helper.held_commands.add('profile-recovery')
        QMetaObject.invokeMethod(self.item('confirmProfileUndo-' + item['id']), 'clicked')
        self.assertTrue(self.window.property('profileRestoring'))
        before = list(self.helper.commands)
        QTest.keyClick(self.window, Qt.Key_Escape)
        self.assertTrue(self.window.isVisible())
        self.assertIsNotNone(self.window.property('profileReview'))
        self.assertEqual(self.helper.commands, before)

    def test_profile_history_failure_is_distinct_from_empty_and_does_not_poll(self):
        self.helper.replies['profile-recovery'] = '{"ok":false,"state":"unavailable"}'
        select_settings_page(self.window, 'recovery'); QTest.qWait(80)
        self.assertEqual(self.window.property('profileState'), 'unavailable')
        status = self.window.findChild(QObject, 'profileHistoryStatus')
        self.assertIn('could not be read', status.property('text'))
        self.helper.commands.clear()
        for _ in range(4): QMetaObject.invokeMethod(self.window, 'refresh')
        self.assertEqual(self.helper.commands, [])
        self.helper.replies['profile-recovery'] = '{"ok":true,"state":"ready","items":[]}'
        QMetaObject.invokeMethod(self.window, 'loadProfileHistory'); QTest.qWait(80)
        self.assertEqual(status.property('text'), 'No saved desktop changes yet.')

    def test_profile_keyboard_review_starts_on_cancel_and_reports_verified_success(self):
        item = self.profile_fixture()
        self.window.setWidth(760); self.window.setHeight(520)
        review = self.item('reviewProfile-'+item['id'])
        review.forceActiveFocus(); QTest.qWait(30)
        QTest.keyClick(self.window, Qt.Key_Return); QTest.qWait(30)
        cancel = self.item('cancelProfileUndo-'+item['id'])
        self.assertTrue(cancel.hasActiveFocus())
        # Reflow the open review without changing focus: the confirmation must
        # remain reachable after the explanatory text grows onto more lines.
        self.window.setWidth(1000); QTest.qWait(80)
        self.window.setWidth(760); QTest.qWait(120)
        point = cancel.mapToScene(cancel.boundingRect().bottomRight())
        self.assertGreater(point.y(), 0); self.assertLess(point.y(), self.window.height())
        selected = self.item('settingsPage-recovery')
        nav_point = selected.mapToScene(selected.boundingRect().center())
        self.assertGreater(nav_point.y(), 155)
        self.assertLess(nav_point.y(), self.window.height()-35)
        QTest.keyClick(self.window, Qt.Key_Return); QTest.qWait(30)
        self.assertIsNone(self.window.property('profileReview'))
        self.assertTrue(review.hasActiveFocus())
        QTest.keyClick(self.window, Qt.Key_Return); QTest.qWait(30)
        QTest.keyClick(self.window, Qt.Key_Tab); QTest.qWait(30)
        self.assertTrue(self.item('confirmProfileUndo-'+item['id']).hasActiveFocus())
        self.helper.held_commands.add('profile-recovery')
        QTest.keyClick(self.window, Qt.Key_Return); QTest.qWait(10)
        self.assertTrue(self.window.property('profileRestoring'))
        self.helper.held_commands.clear()
        item.update(status='rolled-back', remaining=0)
        self.helper.replies['profile-recovery'] = json.dumps(dict(ok=True, state='ready', items=[item]))
        self.helper.complete(self.helper.pending_commands[-1], '{"ok":true,"state":"done","restored":5,"kept":0}', 0, '')
        QTest.qWait(80)
        self.assertIn('Desktop changes undone', self.window.property('profileMessage'))
        self.assertFalse(self.item('reviewProfile-'+item['id']).isVisible())
        self.assertFalse(any(c[1] in ('restart', 'rollback', 'look-reset') for c in self.helper.commands))

    def test_profile_false_success_keeps_a_retryable_result(self):
        for response, code in (('{"ok":true,"state":"done"}', 1), ('{}', 0), ('not json', 0)):
            item = self.profile_fixture()
            QMetaObject.invokeMethod(self.item('reviewProfile-'+item['id']), 'clicked')
            self.helper.held_commands.add('profile-recovery')
            QMetaObject.invokeMethod(self.window, 'undoProfile')
            self.helper.held_commands.clear()
            self.helper.complete(self.helper.pending_commands[-1], response, code, '')
            QTest.qWait(80)
            self.assertIn('could not finish', self.window.property('profileMessage'))

    def test_scale_selection_waits_for_feedback_and_keeps_other_monitor_unchanged(self):
        screens = [dict(name="eDP-1",scale=200,width=3840,height=2400,highDensity=True),
                   dict(name="DP-1",scale=100,width=1920,height=1080,highDensity=False)]
        self.window.setProperty("displaySizes", screens)
        def change():
            QMetaObject.invokeMethod(self.window, "changeScreenSize", Q_ARG("QVariant", "DP-1"), Q_ARG("QVariant", 125))
        change();change()
        commands = [c for c in self.helper.commands if c[1] == "access-scale"]
        self.assertEqual(commands, [["helper", "access-scale", "125", "DP-1".encode().hex()]])
        self.assertTrue(self.window.property("scaleBusy"))
        self.helper.complete(self.helper.scale_ticket, json.dumps({"ok":False,"displays":screens,"error":"Display disconnected"}), 0, "")
        QTest.qWait(10)
        self.assertFalse(self.window.property("scaleBusy"));self.assertEqual(self.window.property("scaleProblem"), "Display disconnected")
        change();screens[1]["scale"] = 125
        self.helper.complete(self.helper.scale_ticket, json.dumps({"ok":True,"displays":screens}), 0, "")
        QTest.qWait(10)
        self.assertEqual(self.window.property("scaleProblem"), "")
        state=self.window.property("displaySizes").toVariant()
        self.assertEqual([screen["scale"] for screen in state], [200,125])

    def test_keep_awake_preserves_policy_coalesces_clicks_and_ignores_old_reads(self):
        self.helper.held_commands |= {'keep-awake-status', 'keep-awake'}
        QMetaObject.invokeMethod(self.window, 'open', Q_ARG('QVariant', 'power'))
        select_settings_page(self.window, self.window.property("page"))
        self.wait_for(lambda: bool(self.helper.pending_commands))
        old_read = self.helper.pending_commands[-1]
        for _ in range(2):
            QMetaObject.invokeMethod(self.window, 'changeKeepAwake', Q_ARG('QVariant', 1800))
        self.assertEqual(self.helper.commands.count(['helper', 'keep-awake', '30']), 1)
        pending = self.helper.pending_commands[-1]
        self.helper.complete(old_read, '{"active":false,"duration":0}', 0, '')
        self.assertTrue(self.window.property('keepAwakeBusy'))
        state = dict(active=True, duration=1800, end=self.clock.now()+1800, remaining=1800,
                     indefinite=False, pending=False, error='')
        self.helper.complete(pending, json.dumps(dict(ok=True, state=state)), 0, '')
        self.wait_for(lambda: not self.window.property('keepAwakeBusy'))
        self.assertGreater(self.window.property('keepAwakeLeft'), 1790)
        self.assertEqual(self.item('keepAwakeDuration').property('current'), 1800)
        self.assertFalse(any(c[1] in ('power-time','lock-after','lock-resume') for c in self.helper.commands))

    def test_keep_awake_backend_recovery_replaces_the_unavailable_message(self):
        state = dict(active=False, duration=1800, end=self.clock.now()+1800, remaining=1800,
                     indefinite=False, pending=True, error='backend-unavailable')
        self.helper.replies['keep-awake'] = json.dumps(dict(ok=False,state=state))
        QMetaObject.invokeMethod(self.window, 'open', Q_ARG('QVariant', 'power'))
        select_settings_page(self.window, self.window.property("page"))
        QTest.qWait(60)
        QMetaObject.invokeMethod(self.window, 'changeKeepAwake', Q_ARG('QVariant', 1800))
        self.wait_for(lambda: 'unavailable' in self.item('search-keep-awake').property('detail'))
        state.update(active=True,pending=False,error='')
        self.helper.replies['keep-awake-status'] = json.dumps(state)
        QMetaObject.invokeMethod(self.window, 'loadKeepAwake')
        self.wait_for(lambda: 'remaining' in self.item('search-keep-awake').property('detail'))
        self.assertEqual(self.item('keepAwakeDuration').property('current'),1800)

    def test_keep_awake_countdown_resyncs_and_hidden_views_do_no_reads(self):
        state = dict(active=True, duration=1800, end=self.clock.now()+65, remaining=65,
                     indefinite=False, pending=False, error='')
        self.helper.replies['keep-awake-status'] = json.dumps(state)
        QMetaObject.invokeMethod(self.window, 'open', Q_ARG('QVariant', 'power#keep-awake'))
        select_settings_page(self.window, self.window.property("page"))
        self.wait_for(lambda: 'remaining' in self.item('search-keep-awake').property('detail'))
        before = self.window.property('keepAwakeLeft')
        self.assertTrue(self.window.property('pollingActive'))
        # Native timer delivery and ceiling the remaining seconds need not
        # coincide with one fixed test sleep, especially in the full suite.
        self.wait_for(lambda: self.window.property('keepAwakeLeft') < before)
        self.window.setVisibility(QWindow.Minimized); QTest.qWait(40)
        self.helper.commands.clear()
        QMetaObject.invokeMethod(self.window, 'loadKeepAwake')
        self.assertNotIn(['helper','keep-awake-status'], self.helper.commands)
        self.window.showNormal()
        self.wait_for(lambda: ['helper','keep-awake-status'] in self.helper.commands)

    def test_keep_awake_keyboard_choices_keep_focus_and_fit_the_window(self):
        from PySide6.QtCore import QPointF
        self.window.resize(760, 520)
        QMetaObject.invokeMethod(self.window, 'open', Q_ARG('QVariant', 'power#keep-awake'))
        select_settings_page(self.window, self.window.property("page"))
        self.wait_for(lambda: self.window.property('pendingAnchor') == '')
        segments = self.item('keepAwakeDuration')
        choices = {}
        for item in segments.childItems()[0].childItems():
            value = item.property('modelData')
            if hasattr(value, 'toVariant'): value = value.toVariant()
            if isinstance(value, list) and len(value) == 2:
                choices[value[0]] = item
        self.assertEqual(set(choices), {0, 1800, 3600, -1})
        for duration, key, mode in ((1800, Qt.Key_Return, '30'), (3600, Qt.Key_Enter, '60'),
                                    (-1, Qt.Key_Space, 'on'), (0, Qt.Key_Return, 'off')):
            state = dict(active=duration != 0, duration=duration, end=self.clock.now()+duration if duration > 0 else 0,
                         remaining=max(0,duration), indefinite=duration == -1, pending=False, error='')
            self.helper.replies['keep-awake'] = json.dumps(dict(ok=True, state=state))
            choice = choices[duration]; choice.forceActiveFocus(Qt.TabFocusReason)
            QTest.keyClick(self.window, key)
            self.wait_for(lambda: not self.window.property('keepAwakeBusy'))
            self.assertEqual(self.helper.commands.count(['helper', 'keep-awake', mode]), 1)
            self.assertTrue(choice.hasActiveFocus())
            self.assertEqual(segments.property('current'), duration)
        left = segments.mapToItem(self.window.contentItem(), QPointF()).x()
        self.assertGreaterEqual(left, 0)
        self.assertLessEqual(left + segments.width(), self.window.width())
        if os.environ.get('MONET_SCALE_CAPTURE'):
            output = Path(os.environ['MONET_SCALE_CAPTURE']); output.mkdir(parents=True, exist_ok=True)
            self.assertTrue(self.window.grabWindow().save(str(output / 'keep-awake.png')))

    def test_open_loads_each_page_snapshot_once(self):
        self.helper.commands.clear()
        QMetaObject.invokeMethod(self.window, 'open', Q_ARG('QVariant', 'power'))
        select_settings_page(self.window, self.window.property("page"))
        QTest.qWait(80)
        self.assertEqual(self.helper.commands.count(['helper', 'power']), 1)
        self.assertEqual(self.helper.commands.count(['helper', 'battery-care']), 1)

    def test_power_and_download_search_targets_are_focused_and_highlighted(self):
        self.helper.replies['battery-care'] = '{"supported":true,"limit":80}'
        self.helper.replies['status'] = '{"battery":100,"charging":false,"plugged":true}'
        self.window.resize(760, 520)
        if os.environ.get('QT_SCALE_FACTOR'):
            self.assertAlmostEqual(self.window.devicePixelRatio(), float(os.environ['QT_SCALE_FACTOR']), places=2)
        for route, target in [('power#lock', 'search-lock'), ('storage#downloads', 'search-downloads'),
                              ('power#battery-limit', 'search-battery-limit')]:
            with self.subTest(route=route):
                QMetaObject.invokeMethod(self.window, 'open', Q_ARG('QVariant', route))
                select_settings_page(self.window, self.window.property("page"))
                self.wait_for(lambda: self.window.property('pendingAnchor') == '')
                item = self.item(target)
                self.assertTrue(item.property('activeFocus'))
                self.assertEqual(self.window.property('highlightedItem'), item)
                self.assertTrue(self.item('searchHighlightOutline').isVisible())
                scroller = self.item('settingsScroller')
                from PySide6.QtCore import QPointF
                top = item.mapToItem(scroller, QPointF()).y()
                self.assertGreaterEqual(top, -2)
                self.assertLess(top, scroller.height())
                if os.environ.get('MONET_SCALE_CAPTURE'):
                    QTest.qWait(350)
                    output = Path(os.environ['MONET_SCALE_CAPTURE']); output.mkdir(parents=True, exist_ok=True)
                    self.assertTrue(self.window.grabWindow().save(str(output / (target + '.png'))))
        self.assertFalse(any(c[1] in ('lock-after', 'battery-limit') for c in self.helper.commands))

    def test_battery_limit_search_explains_unsupported_hardware(self):
        self.helper.replies['battery-care'] = '{"supported":false,"limit":100}'
        QMetaObject.invokeMethod(self.window, 'open', Q_ARG('QVariant', 'power#battery-limit'))
        select_settings_page(self.window, self.window.property("page"))
        self.wait_for(lambda: self.window.property('pendingAnchor') == '')
        item = self.item('search-battery-limit')
        self.wait_for(lambda: 'support' in item.property('detail'))
        self.assertFalse(item.property('tappable'))
        self.assertTrue(item.isVisible())
        self.assertTrue(item.property('activeFocus'))

    def test_battery_limit_search_survives_slow_hardware_reply(self):
        self.helper.held_commands.add('battery-care')
        QMetaObject.invokeMethod(self.window, 'open', Q_ARG('QVariant', 'power#battery-limit'))
        select_settings_page(self.window, self.window.property("page"))
        self.wait_for(lambda: self.window.property('pendingAnchor') == '')
        item = self.item('search-battery-limit')
        self.assertIn('Checking', item.property('detail'))
        QTest.qWait(1200)
        self.helper.complete(self.helper.pending_commands[-1], '{"supported":true,"limit":80}', 0, '')
        self.wait_for(lambda: item.property('tappable'))
        self.assertTrue(item.property('activeFocus'))
        self.assertIn('Stops charging', item.property('detail'))
        self.assertEqual(self.helper.commands.count(['helper', 'battery-care']), 1)

    def test_battery_description_distinguishes_paused_full_and_unplugged(self):
        self.helper.replies['battery-care'] = '{"supported":true,"limit":80}'
        for state, expected in [({'battery':100,'charging':False,'plugged':True}, '80% limit'),
                                ({'battery':70,'charging':False,'plugged':True}, 'not charging'),
                                ({'battery':100,'charging':False,'plugged':False}, 'On battery'),
                                ({'battery':70,'charging':True,'plugged':True}, 'Charging')]:
            self.helper.replies['status'] = json.dumps(state)
            QMetaObject.invokeMethod(self.window, 'open', Q_ARG('QVariant', 'power'))
            select_settings_page(self.window, self.window.property("page"))
            select_settings_page(self.window, 'power')
            self.wait_for(lambda: expected in self.item('batteryStatusRow').property('detail'))
        self.helper.replies['battery-care'] = '{"supported":true,"limit":100}'
        self.helper.replies['status'] = '{"battery":100,"charging":false,"plugged":true}'
        QMetaObject.invokeMethod(self.window, 'open', Q_ARG('QVariant', 'power'))
        select_settings_page(self.window, self.window.property("page"))
        self.wait_for(lambda: 'fully charged' in self.item('batteryStatusRow').property('detail'))

    def item(self, name):
        select_settings_page(self.window, self.window.property("page"))
        # Do not wrap every private Kirigami child just to locate a named control.
        from PySide6.QtQuick import QQuickItem
        named = self.window.findChild(QQuickItem, name)
        if named is not None:
            return named
        named = visual_item(self.window, name)
        if named is not None:
            return named
        self.fail("Missing visible control: " + name)

    def button(self):
        return self.item("restoreLookButton")

    def test_success_stays_visible_and_double_click_does_not_repeat(self):
        QMetaObject.invokeMethod(self.window, "restoreLook")
        self.assertTrue(self.window.property("restoring"))
        self.assertEqual(self.button().property("text"), "Putting it back…")
        QMetaObject.invokeMethod(self.window, "restoreLook")
        self.assertEqual(self.helper.resets, 1)
        QTest.qWait(4300)
        self.assertTrue(self.window.property("restored"))
        self.assertEqual(self.button().property("text"), "Put back again")

    def test_failure_and_malformed_success_remain_retryable(self):
        for reply in (('{"done":false}', 1), ('{}', 0), ('{"done":true}', 1)):
            self.helper.reply = reply
            QMetaObject.invokeMethod(self.window, "restoreLook")
            self.wait_for(lambda: not self.window.property("restoring"))
            self.assertFalse(self.window.property("restored"))
            self.assertTrue(self.window.property("restoreFailed"))
            self.assertEqual(self.button().property("text"), "Try again")
        self.helper.reply = ('{"done":true}', 0)
        QMetaObject.invokeMethod(self.window, "restoreLook")
        self.wait_for(lambda: not self.window.property("restoring"))
        self.assertTrue(self.window.property("restored"))
        self.assertFalse(self.window.property("restoreFailed"))

    def sound_row(self, title):
        pending = [self.window.contentItem()]
        while pending:
            item = pending.pop()
            if item.property("title") == title and item.metaObject().indexOfProperty("tappable") >= 0:
                return item
            pending.extend(item.childItems())
        return None

    def retry(self, row):
        pending = list(row.childItems())
        while pending:
            item = pending.pop()
            if item.metaObject().indexOfProperty("enabledPill") >= 0 and item.property("text") == "Try again":
                return item
            pending.extend(item.childItems())
        self.fail("No Try again beside " + row.property("title"))

    def test_sound_output_waits_for_the_switch_and_tries_the_same_device_again(self):
        speakers = dict(id=65, name="Speakers", default=True, none=False, key="73706b")
        phones = dict(id=73, name="Headphones", default=False, none=False, key="686470")
        self.helper.replies["outputs"] = json.dumps([speakers, phones])
        self.helper.held_commands.add("output")
        select_settings_page(self.window, "sound")
        self.wait_for(lambda: self.sound_row("Headphones") is not None)
        row = self.sound_row("Headphones")
        QMetaObject.invokeMethod(row, "tapped")
        self.wait_for(lambda: bool(self.helper.pending_commands))
        self.assertEqual(self.helper.commands[-1], ["helper", "output", "73", "686470"])
        self.assertEqual(row.property("detail"), "Changing…")
        QMetaObject.invokeMethod(self.sound_row("Speakers"), "tapped")  # one change at a time
        QTest.qWait(20)
        self.assertEqual([cmd for cmd in self.helper.commands if cmd[1] == "output"], [["helper", "output", "73", "686470"]])

        self.helper.complete(self.helper.pending_commands.pop(), json.dumps(
            dict(ok=False, problem="unchanged", outputs=[speakers, phones])), 0, "")
        problem = self.item("outputProblem")
        self.wait_for(lambda: problem.property("visible"))
        self.assertEqual(problem.property("title"), "Sound didn't switch to Headphones. Try again.")
        self.assertEqual(row.property("detail"), "")
        # WirePlumber has numbered the headphones 91 since: Try again still asks for them by name.
        QMetaObject.invokeMethod(self.retry(problem), "clicked")
        self.wait_for(lambda: bool(self.helper.pending_commands))
        self.assertEqual(self.helper.commands[-1], ["helper", "output", "73", "686470"])
        self.assertFalse(problem.property("visible"))
        self.helper.complete(self.helper.pending_commands.pop(), json.dumps(
            dict(ok=True, outputs=[dict(speakers, default=False), dict(phones, id=91, default=True)])), 0, "")
        self.wait_for(lambda: self.window.property("outputBusy") is False)
        self.assertFalse(problem.property("visible"))
        self.assertEqual([o["id"] for o in self.window.property("outputs").toVariant() if o["default"]], [91])

    def test_microphone_choice_says_when_it_has_gone_and_keeps_try_again(self):
        built_in = dict(id=57, name="Built-in Microphone", default=True, key="6d6963")
        scarlett = dict(id=74, name="Focusrite Scarlett 2i2 USB · Input 1", default=False, key="736331")
        self.helper.replies.update(microphones=json.dumps([built_in, scarlett]), outputs="[]")
        self.helper.held_commands.add("input")
        select_settings_page(self.window, "sound")
        self.wait_for(lambda: self.sound_row(scarlett["name"]) is not None)
        QMetaObject.invokeMethod(self.sound_row(scarlett["name"]), "tapped")
        self.wait_for(lambda: bool(self.helper.pending_commands))
        self.assertEqual(self.helper.commands[-1], ["helper", "input", "74", "736331"])
        # Unplugged meanwhile: said so, and the card stays to say it though one microphone is left.
        self.helper.replies["microphones"] = json.dumps([built_in])
        self.helper.complete(self.helper.pending_commands.pop(), json.dumps(
            dict(ok=False, problem="gone", sound=dict(inputs=[built_in]))), 0, "")
        problem = self.item("microphoneProblem")
        self.wait_for(lambda: problem.property("visible"))
        self.assertEqual(problem.property("title"),
                         "Focusrite Scarlett 2i2 USB · Input 1 isn't connected now. Connect it and try again.")
        self.assertTrue(self.item("search-microphone-choice").property("visible"))
        QMetaObject.invokeMethod(self.window, "loadMicrophones"); QTest.qWait(20)
        self.assertTrue(problem.property("visible"))
        # Plugged in again: Try again finds it by name, and once it's in use the message goes.
        QMetaObject.invokeMethod(self.retry(problem), "clicked")
        self.wait_for(lambda: bool(self.helper.pending_commands))
        self.assertEqual(self.helper.commands[-1], ["helper", "input", "74", "736331"])
        chosen = [dict(built_in, default=False), dict(scarlett, id=80, default=True)]
        self.helper.complete(self.helper.pending_commands.pop(), json.dumps(dict(ok=True, sound=dict(inputs=chosen))), 0, "")
        self.wait_for(lambda: not self.window.property("microphoneBusy"))
        self.assertFalse(problem.property("visible"))
        self.assertEqual(self.window.property("microphoneProblem"), "")

    def test_polling_is_scoped_coalesced_and_stops_when_minimized(self):
        select_settings_page(self.window, "about"); QTest.qWait(20)
        self.helper.commands.clear()
        QMetaObject.invokeMethod(self.window, "refresh")
        self.assertEqual(self.helper.commands, [])
        self.helper.hold_status = True
        select_settings_page(self.window, "sound"); QTest.qWait(20)
        for _ in range(8): QMetaObject.invokeMethod(self.window, "refresh")
        select_settings_page(self.window, "power"); QTest.qWait(20)
        status = [cmd for cmd in self.helper.commands if cmd[1] == "status"]
        self.assertEqual(status, [["helper", "status", "sound"]])
        self.helper.hold_status = False
        self.helper.complete(self.helper.pending_status.pop(), '{"volume":42}', 0, "")
        QTest.qWait(20)
        status = [cmd for cmd in self.helper.commands if cmd[1] == "status"]
        self.assertEqual(status[-1], ["helper", "status", "power"])
        self.window.setVisibility(QWindow.Minimized); QTest.qWait(20)
        self.helper.commands.clear()
        QMetaObject.invokeMethod(self.window, "refresh")
        self.assertEqual(self.helper.commands, [])
        self.window.showNormal(); QTest.qWait(20)
        self.assertIn(["helper", "status", "power"], self.helper.commands)

    def test_storage_capacity_loads_without_starting_a_folder_scan(self):
        self.helper.commands.clear()
        select_settings_page(self.window, "storage"); QTest.qWait(30)
        self.assertIn(["helper", "storage-capacity"], self.helper.commands)
        self.assertNotIn(["helper", "storage"], self.helper.commands)
        QMetaObject.invokeMethod(self.window, "measureStorage")
        QMetaObject.invokeMethod(self.window, "measureStorage")
        self.assertEqual(self.helper.commands.count(["helper", "storage"]), 1)
        self.wait_for(lambda: not self.window.property("storageBusy"))
        self.assertTrue(self.window.property("storageProblem"))  # malformed worker response is retryable

    def test_storage_shows_drives_and_requires_confirmation_before_resetting_gpt(self):
        drive = dict(name="Test drive", path="/dev/fixture", size=4 * 1024**3, token="a" * 64,
                     table="gpt", format="", mounts=[], partitions=[], gaps=[],
                     system=False, locked=False, removable=True)
        self.helper.replies["storage-disks"] = json.dumps(dict(ok=True, disks=[drive]))
        select_settings_page(self.window, "storage")
        self.wait_for(lambda: self.window.property("disksLoaded"))
        details = self.item("diskDetails-/dev/fixture")
        QMetaObject.invokeMethod(details, "clicked")
        erase = self.item("diskErase-/dev/fixture")
        QMetaObject.invokeMethod(erase, "clicked")
        dialog = self.window.findChild(QObject, "diskChangeDialog")
        self.assertTrue(dialog.property("visible"))
        self.assertFalse(any(cmd[:3] == ["helper", "storage-disks", "erase"] for cmd in self.helper.commands))
        QMetaObject.invokeMethod(dialog, "reject")
        self.assertFalse(any(cmd[:3] == ["helper", "storage-disks", "erase"] for cmd in self.helper.commands))
        QMetaObject.invokeMethod(erase, "clicked")
        QMetaObject.invokeMethod(dialog, "accept")
        self.assertTrue(any(cmd[:4] == ["helper", "storage-disks", "erase", drive["token"]]
                            for cmd in self.helper.commands))

    def test_internet_shows_wired_details_and_keeps_wifi_controls(self):
        self.helper.replies["status"] = json.dumps(dict(wifi=True, network="Office Wi-Fi", lanConnected=True))
        self.helper.replies["lan"] = json.dumps(dict(available=True, devices=[
            dict(device="enp1s0", profile="Office Ethernet", state="connected", ipv4=["192.0.2.2/24"],
                 ipv6=["2001:db8::2/64"], gateways=["192.0.2.1"], dns=["192.0.2.53"]),
            dict(device="enp2s0", profile="", state="unplugged")]))
        self.helper.replies["wifi-list"] = "[]"
        QMetaObject.invokeMethod(self.window, "open", Q_ARG("QVariant", "wifi#lan"))
        select_settings_page(self.window, self.window.property("page"))

        def texts(item):
            return [item.property("text")] + [text for child in item.childItems() for text in texts(child)]

        content = self.window.contentItem()
        self.wait_for(lambda: "2001:db8::2/64" in texts(content) and "Office Wi-Fi" in texts(content))
        labels = texts(content)
        for label in ("Internet", "LAN (Ethernet)", "Connected to LAN", "Office Ethernet", "Cable unplugged",
                      "192.0.2.53", "Manage wired connections…", "Wi-Fi", "Office Wi-Fi"):
            self.assertIn(label, labels)
        self.assertEqual(self.window.property("page"), "wifi")
        self.assertIn(["helper", "lan"], self.helper.commands)
        self.wait_for(lambda: self.window.property("pendingAnchor") == "")
        self.helper.replies["lan"] = json.dumps(dict(available=True, devices=[
            dict(device="enp1s0", profile="", state="unplugged")]))
        QMetaObject.invokeMethod(self.window, "loadWiredNetwork")
        self.wait_for(lambda: "Connected to Office Wi-Fi" in texts(content))
        self.assertNotIn("192.0.2.53", texts(content))
        # A failed look says so rather than "no adapter".
        self.helper.replies["lan"] = "not json"
        QMetaObject.invokeMethod(self.window, "loadWiredNetwork")
        self.wait_for(lambda: "Wired connection details unavailable" in texts(content))
        self.assertNotIn("No Ethernet adapter detected", texts(content))

    def test_wallet_policy_waits_for_confirmation_and_does_not_poll(self):
        state = dict(enabled=True, policy="session", unlocked=True, manager=True, automaticLogin=True)
        self.helper.replies['wallet-status'] = json.dumps(state)
        select_settings_page(self.window, 'privacy'); QTest.qWait(40)
        QMetaObject.invokeMethod(self.window, 'open', Q_ARG('QVariant', 'privacy#passwords'))
        select_settings_page(self.window, self.window.property("page"))
        QTest.qWait(200)
        self.assertEqual(self.window.property('page'), 'passwords')
        self.assertEqual(self.window.property('pendingAnchor'), '')
        self.assertEqual(self.window.property('walletInfo').toVariant()['policy'], 'session')
        self.helper.held_commands.add('wallet-policy')
        QMetaObject.invokeMethod(self.window, 'walletAction', Q_ARG('QVariant', 'policy'), Q_ARG('QVariant', '10'))
        QMetaObject.invokeMethod(self.window, 'walletAction', Q_ARG('QVariant', 'policy'), Q_ARG('QVariant', '30'))
        self.assertTrue(self.window.property('walletBusy'))
        self.assertEqual(self.window.property('walletInfo').toVariant()['policy'], 'session')
        self.assertEqual(sum(c[1] == 'wallet-policy' for c in self.helper.commands), 1)
        ticket = self.helper.pending_commands.pop()
        self.helper.complete(ticket, '{"ok":false}', 0, ''); QTest.qWait(10)
        self.assertFalse(self.window.property('walletBusy'))
        self.assertTrue(self.window.property('walletProblem'))
        self.assertFalse(self.window.property('walletChanged'))
        self.helper.held_commands.clear()
        self.helper.replies['wallet-policy'] = json.dumps(dict(ok=True, state=dict(state, policy='10')))
        QMetaObject.invokeMethod(self.window, 'walletAction', Q_ARG('QVariant', 'policy'), Q_ARG('QVariant', '10'))
        QTest.qWait(40)
        self.assertEqual(self.window.property('walletInfo').toVariant()['policy'], '10')
        self.assertTrue(self.window.property('walletChanged'))
        self.helper.commands.clear(); QTest.qWait(2200)
        self.assertFalse(any(c[1].startswith('wallet-') for c in self.helper.commands))

    def test_wallet_restore_and_app_badges_have_independent_switches(self):
        wallet = {"enabled": True, "restorePromptControl": True, "restoredWalletPrompts": True}
        self.helper.replies["wallet-status"] = json.dumps(wallet)
        select_settings_page(self.window, "passwords")
        row = self.item("restoredWalletPrompts")
        self.wait_for(lambda: row.property("tappable"))
        self.assertTrue(row.property("checked"))
        self.helper.replies["wallet-restore-prompts"] = json.dumps(
            {"ok": True, "state": dict(wallet, restoredWalletPrompts=False)})
        QMetaObject.invokeMethod(row, "tapped")
        self.wait_for(lambda: not row.property("checked"))
        self.assertIn(["helper", "wallet-restore-prompts", "off"], self.helper.commands)

        app = {"id": "chatgpt", "name": "ChatGPT", "icon": "chatgpt", "popups": True, "badges": True}
        state = {"quiet": False, "apps": [app]}
        self.helper.replies["notify"] = json.dumps(state)
        select_settings_page(self.window, "notifications")
        self.wait_for(lambda: bool(self.window.property("notifyInfo").toVariant().get("apps")))
        row = self.item("taskbarBadge-chatgpt")
        self.assertTrue(row.property("checked"))
        app["badges"] = False
        self.helper.replies["notify"] = json.dumps(state)
        self.helper.replies["notify-badge"] = json.dumps({"ok": True, "state": state})
        QMetaObject.invokeMethod(row, "tapped")
        self.wait_for(lambda: not self.window.property("notifyInfo").toVariant()["apps"][0]["badges"])
        self.assertIn(["helper", "notify-badge", "chatgpt".encode().hex(), "off"], self.helper.commands)
        self.assertTrue(self.window.property("notifyInfo").toVariant()["apps"][0]["popups"])

    def test_app_login_switch_waits_for_service_result(self):
        state = dict(enabled=True, appOffers=False, appOffersAvailable=True, appOffersRunning=False)
        self.helper.replies['wallet-status'] = json.dumps(state)
        select_settings_page(self.window, 'passwords')
        row = self.item('appLoginOffersRow')
        self.wait_for(lambda: row.property('tappable') and not self.window.property('walletBusy'))
        self.assertTrue(row.property('tappable'))
        self.helper.held_commands.add('wallet-app-offers')
        QMetaObject.invokeMethod(row, 'tapped')
        self.assertTrue(self.window.property('walletBusy'))
        self.assertFalse(self.window.property('walletInfo').toVariant()['appOffers'])
        self.assertEqual(self.helper.commands[-1][1:], ['wallet-app-offers', 'on'])
        ticket = self.helper.pending_commands.pop()
        self.helper.complete(ticket, json.dumps(dict(ok=False, state=state)), 0, '')
        self.wait_for(lambda: not self.window.property('walletBusy') and bool(self.window.property('walletProblem')))
        self.assertFalse(self.window.property('walletInfo').toVariant()['appOffers'])
        self.assertTrue(self.window.property('walletProblem'))
        self.helper.held_commands.clear()
        self.helper.replies['wallet-app-offers'] = json.dumps(dict(ok=True, state=dict(state, appOffers=True, appOffersRunning=True)))
        QMetaObject.invokeMethod(row, 'tapped')
        self.wait_for(lambda: not self.window.property('walletBusy')
                      and self.window.property('walletInfo').toVariant().get('appOffers') is True)
        self.assertTrue(self.window.property('walletInfo').toVariant()['appOffers'])
        self.assertFalse(self.window.property('walletChanged'))  # unrelated unlock policy

    def test_passwords_page_opens_native_managers_without_reading_entries(self):
        state = dict(enabled=True, policy='session', unlocked=False, manager=True, preferences=True, browser=True)
        self.helper.replies['wallet-status'] = json.dumps(state)
        QMetaObject.invokeMethod(self.window, 'open', Q_ARG('QVariant', 'passwords'))
        select_settings_page(self.window, self.window.property("page"))
        self.wait_for(lambda: self.window.property('walletInfo').toVariant().get('manager') is True
                      and not self.window.property('walletBusy'))
        pending = [self.window.contentItem()]; buttons = {}
        while pending:
            item = pending.pop()
            if item.objectName().startswith('wallet') and item.objectName().endswith('Button'):
                buttons[item.objectName()] = item
            pending.extend(item.childItems())
        for name, action in (('walletManageButton','manage'), ('walletAccessButton','access'), ('walletBrowserButton','browser'), ('walletZenButton','zen')):
            self.assertTrue(buttons[name].property('enabled'), name)
            self.helper.replies['wallet-' + action] = '{"ok":true}'
            self.assertTrue(QMetaObject.invokeMethod(buttons[name], 'clicked'))
            self.wait_for(lambda: not self.window.property('walletBusy'))
            self.assertEqual(self.helper.commands[-1][1], 'wallet-' + action)
        support = self.item('appLoginSupportButton')
        self.helper.replies['wallet-app-support'] = '{"ok":true}'
        self.assertTrue(QMetaObject.invokeMethod(support, 'clicked'))
        self.wait_for(lambda: not self.window.property('walletBusy'))
        self.assertEqual(self.helper.commands[-1][1], 'wallet-app-support')
        self.assertFalse(any(any(word in str(command) for word in ('readPassword', 'readEntry', 'folderList')) for command in self.helper.commands))

    def test_update_history_loads_on_demand_coalesces_and_recovers(self):
        self.helper.hold_history = True
        select_settings_page(self.window, "updates"); QTest.qWait(30)
        for _ in range(6):
            QMetaObject.invokeMethod(self.window, "loadUpdateHistory")
            QMetaObject.invokeMethod(self.window, "refresh")
        self.assertEqual(self.helper.commands.count(["helper", "update-history"]), 1)
        self.assertNotIn(["helper", "status", "updates"], self.helper.commands)
        self.assertTrue(self.window.property("updateHistoryBusy"))
        ticket = self.helper.pending_history.pop()
        self.helper.complete(ticket, '{"ok":true,"items":[{"time":1793352638000,"result":"failed"}],"state":"idle"}', 0, "")
        QTest.qWait(30)
        state = self.window.property("updateHistory").toVariant()
        self.assertEqual(state["items"][0]["result"], "failed")
        self.assertFalse(self.window.property("updateHistoryBusy"))
        QTest.qWait(2100)
        self.assertEqual(self.helper.commands.count(["helper", "update-history"]), 1)
        for response, code, expected in (("{}", 0, False),
                                          ('{"ok":true,"items":[null],"state":"idle"}', 0, False),
                                          ('{"ok":true,"items":[{"time":1,"result":"unknown"}],"state":"idle"}', 0, False),
                                          ('{"ok":true,"items":[{"time":"today","result":"done"}],"state":"idle"}', 0, False),
                                          ('{"ok":true,"items":[],"state":"idle"}', 1, False),
                                          ('{"ok":true,"items":[],"state":"idle"}', 0, True)):
            QMetaObject.invokeMethod(self.window, "loadUpdateHistory")
            self.helper.complete(self.helper.pending_history.pop(), response, code, "")
            QTest.qWait(20)
            self.assertEqual(self.window.property("updateHistory").toVariant()["ok"], expected)

    def test_detail_reads_coalesce_until_the_previous_reply_finishes(self):
        select_settings_page(self.window, "about"); QTest.qWait(20)
        for method, command, response in (("loadAppsSound", "apps-sound", "[]"),
                                           ("loadBackup", "backup", "{}"),
                                           ("loadPhotoState", "paint-state", '{"state":"ready"}')):
            with self.subTest(command=command):
                self.helper.commands.clear(); self.helper.held_commands = {command}
                for _ in range(8): QMetaObject.invokeMethod(self.window, method)
                self.assertEqual(self.helper.commands, [["helper", command]])
                self.helper.complete(self.helper.pending_commands.pop(), response, 0, "")
                QTest.qWait(10)
                QMetaObject.invokeMethod(self.window, method)
                self.assertEqual(self.helper.commands, [["helper", command]] * 2)
                self.helper.complete(self.helper.pending_commands.pop(), response, 0, "")
                self.helper.held_commands.clear(); QTest.qWait(10)

    def test_detail_timers_pause_when_minimized_and_refresh_on_restore(self):
        self.helper.replies.update({"phones": "[]", "apps-sound": "[]",
            "backup": '{"copying":true,"drives":[]}', "paint-state": '{"state":"painting"}',
            "return-status": '{"items":[],"busy":false,"available":false}'})
        # The native volume mixer receives stream events. Microphone discovery is
        # the sound-page timer shared by the native and fallback mixer paths.
        for page, command in (("sound", "microphones"), ("phone", "phones"),
                               ("windows", "return-status"), ("light", "paint-state"), ("backups", "backup")):
            with self.subTest(page=page):
                select_settings_page(self.window, page); QTest.qWait(100)
                self.assertIn(["helper", command], self.helper.commands)
                self.window.setVisibility(QWindow.Minimized); QTest.qWait(20)
                self.helper.commands.clear()
                QTest.qWait(4200)  # Beyond the longest detail refresh interval.
                self.assertEqual(self.helper.commands, [])
                self.window.showNormal(); QTest.qWait(100)
                self.assertIn(["helper", command], self.helper.commands)
        # A painting can continue in the background without polling its progress
        # from unrelated Settings pages.
        select_settings_page(self.window, "about"); QTest.qWait(50)
        self.helper.commands.clear(); QTest.qWait(1600)
        self.assertEqual(self.helper.commands, [])
