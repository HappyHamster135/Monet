"""Exercise the shipped Settings pages, including asynchronous errors and navigation."""
import json
import os
from pathlib import Path
import unittest
from tests import test_settings_feedback as feedback
from tests.settings_support import select_settings_page, visual_item

if feedback.QT:
    from PySide6.QtCore import QObject, Qt
    from PySide6.QtGui import QWindow
    from PySide6.QtQml import QQmlEngine, QQmlExpression
    from PySide6.QtTest import QTest
    from shiboken6 import isValid


@unittest.skipUnless(feedback.QT, 'requires PySide6 and Kirigami')
class SettingsControls(unittest.TestCase):
    setUp = feedback.LookFeedback.setUp
    tearDown = feedback.LookFeedback.tearDown
    wait_for = feedback.LookFeedback.wait_for

    @classmethod
    def setUpClass(cls): feedback.LookFeedback.setUpClass.__func__(cls)

    def load(self, command, page, name, response):
        self.warnings = []
        self.engine.warnings.connect(lambda errors: self.warnings.extend(str(e) for e in errors))
        self.helper.replies[command] = json.dumps(response)
        select_settings_page(self.window, page)
        item = self.window.findChild(QObject, name)
        self.assertIsNotNone(item, self.warnings)
        self.wait_for(lambda: not any(item.property(prop) for prop in ('busy', 'reading', 'scanReading')))
        return item

    def layouts(self, item, name):
        for width in (680, 1200):
            self.window.setWidth(width)
            QTest.qWait(80)
            self.assertGreater(item.width(), 100)
            self.assertLessEqual(item.width(), item.parentItem().width() + 1)
        directory = os.environ.get('MONET_CONTROLS_SCREENSHOTS')
        if directory:
            Path(directory).mkdir(parents=True, exist_ok=True)
            self.window.grabWindow().save(str(Path(directory) / (name + '.png')))
        self.assertFalse(self.warnings, self.warnings)

    def control(self, text):
        expression = QQmlExpression(QQmlEngine.contextForObject(self.window), self.window, """
            (function() {
                const pending = [contentItem];
                while (pending.length) {
                    const item = pending.pop();
                    if (item.text === %s && item.enabledPill !== undefined) return item;
                    for (const child of item.children) pending.push(child);
                }
                return null;
            })()
        """ % json.dumps(text))
        item, _ = expression.evaluate()
        self.assertFalse(expression.hasError())
        self.assertIsNotNone(item, text)
        return item

    def answer(self, ticket, result, code=0):
        self.helper.done.emit(ticket, json.dumps(result), code, '')

    def test_unchanged_status_refresh_preserves_keyboard_focus(self):
        profile = dict(id='11111111-1111-1111-1111-111111111111', name='Work VPN', connected=False)
        for command, section, name, result, caption in [
            ('vpn-controls', 'wifi', 'vpnControls', dict(ok=True, profiles=[profile]), 'Connect'),
            ('printer-controls', 'printers', 'printerControls', dict(ok=True, state='idle',
                printers=[dict(name='Office', detail='is idle.', default=True)], jobs=[]), 'Test page')]:
            with self.subTest(page=section):
                page = self.load(command, section, name, result)
                button = self.control(caption)
                button.forceActiveFocus()
                self.assertTrue(button.property('activeFocus'))
                if section == 'printers': page.refreshStatus()
                else: page.request('')
                QTest.qWait(80)
                self.assertTrue(isValid(button), 'The unchanged row was recreated')
                self.assertTrue(button.property('activeFocus'))

    def test_vpn_action_is_not_dropped_during_a_status_refresh(self):
        profile = dict(id='11111111-1111-1111-1111-111111111111', name='Work VPN', connected=False)
        page = self.load('vpn-controls', 'wifi', 'vpnControls', dict(ok=True, profiles=[profile]))
        self.helper.held_commands.add('vpn-controls')
        page.request('')
        older = self.helper.pending_commands.pop()
        button = self.control('Connect'); button.forceActiveFocus()
        QTest.keyClick(self.window, Qt.Key_Space)
        self.assertEqual(self.helper.commands[-1][2:], ['connect', profile['id']])
        newer = self.helper.pending_commands.pop()
        self.answer(newer, dict(ok=True, profiles=[dict(profile, connected=True)], message='Connected.'))
        self.answer(older, dict(ok=True, profiles=[profile]))
        self.wait_for(lambda: not page.property('busy'))
        self.assertIsNotNone(self.control('Disconnect'))
        self.assertEqual(page.property('message'), 'Connected.')

    def test_vpn_refresh_does_not_erase_an_action_error(self):
        profile = dict(id='11111111-1111-1111-1111-111111111111', name='Work VPN', connected=False)
        page = self.load('vpn-controls', 'wifi', 'vpnControls', dict(ok=True, profiles=[profile]))
        self.helper.held_commands.add('vpn-controls')
        page.request('connect ' + profile['id'])
        self.answer(self.helper.pending_commands.pop(), dict(ok=False, message='Authentication failed'))
        page.request('')
        self.answer(self.helper.pending_commands.pop(), dict(ok=True, profiles=[profile]))
        self.assertEqual(page.property('message'), 'Authentication failed')

    def test_empty_print_queue_detects_jobs_submitted_elsewhere(self):
        page = self.load('printer-controls', 'printers', 'printerControls',
                         dict(ok=True, state='idle', printers=[], jobs=[]))
        timers = [child for child in page.children() if child.property('interval') == 10000]
        self.assertEqual(len(timers), 1)
        self.helper.replies['printer-controls'] = json.dumps(dict(ok=True, printers=[],
            jobs=[dict(id='Office-7', owner='you', mine=True, detail='Now')]))
        timers[0].setProperty('interval', 60)
        self.wait_for(lambda: len(page.property('jobs').toVariant()) == 1)
        self.assertIsNotNone(self.control('Cancel job'))

    def test_scan_and_restore_polling_pause_when_minimized_and_resume_immediately(self):
        for command, section, name, status in [
            ('guided-restore', 'backups', 'guidedRestore', 'status'),
            ('printer-controls', 'printers', 'printerControls', 'scan-status')]:
            with self.subTest(page=section):
                self.load(command, section, name, dict(ok=True, state='running',
                    message='Working…', completed=1, total=10, printers=[], jobs=[]))
                self.window.setVisibility(QWindow.Minimized)
                QTest.qWait(80)
                self.helper.commands.clear()
                QTest.qWait(1150)
                self.assertFalse([c for c in self.helper.commands if c[1] == command])
                self.window.showNormal()
                QTest.qWait(250)
                self.assertIn(['helper', command, status], self.helper.commands)

    def test_failed_helper_exit_cannot_confirm_a_vpn_change(self):
        profile = dict(id='11111111-1111-1111-1111-111111111111', name='Work VPN', connected=False)
        page = self.load('vpn-controls', 'wifi', 'vpnControls', dict(ok=True, profiles=[profile]))
        self.helper.held_commands.add('vpn-controls')
        page.request('connect ' + profile['id'])
        self.answer(self.helper.pending_commands.pop(), dict(ok=True, profiles=[dict(profile, connected=True)], message='Connected.'), code=1)
        self.assertIsNotNone(self.control('Connect'))
        self.assertTrue(page.property('message'))
        self.assertNotEqual(page.property('message'), 'Connected.')

    def test_restore_preview_select_keyboard_start_and_cancellation(self):
        page = self.load('guided-restore', 'backups', 'guidedRestore', dict(ok=True, state='idle'))
        preview = dict(ok=True, token='a'*32, source='/media/Monet Backup/old-user',
                       totals=dict(documents=dict(files=42, bytes=1024, conflicts=2)))
        self.helper.replies['guided-restore'] = json.dumps(preview)
        page.review('/media/Monet Backup/old-user')
        self.wait_for(lambda: not page.property('busy'))
        self.assertEqual(self.helper.commands[-1][2:], ['preview', '/media/Monet Backup/old-user'.encode().hex()])
        self.helper.held_commands.add('guided-restore')
        button = visual_item(self.window, 'restoreStart')
        button.forceActiveFocus()
        QTest.keyClick(self.window, Qt.Key_Space)
        self.assertTrue(page.property('busy'))
        self.assertFalse(button.property('enabledPill'))
        self.assertEqual(self.helper.commands[-1][2:], ['start', 'a'*32, 'documents'])
        self.helper.done.emit(self.helper.pending_commands.pop(), '{"ok":false,"message":"Not enough free space"}', 0, '')
        self.wait_for(lambda: not page.property('busy'))
        self.assertIn('space', page.property('message'))
        self.layouts(page, 'restore')

    def test_vpn_pending_connect_and_failure_preserve_actual_state(self):
        profile = dict(id='11111111-1111-1111-1111-111111111111', name='Work VPN', connected=False)
        page = self.load('vpn-controls', 'wifi', 'vpnControls', dict(ok=True, profiles=[profile]))
        self.helper.held_commands.add('vpn-controls')
        page.request('connect ' + profile['id'])
        self.assertTrue(page.property('busy'))
        self.helper.done.emit(self.helper.pending_commands.pop(), '{"ok":false,"message":"Authentication failed"}', 0, '')
        self.wait_for(lambda: not page.property('busy'))
        self.assertIn('Authentication', page.property('message'))
        self.layouts(page, 'vpn')

    def test_printer_setup_queue_scanner_and_async_failure(self):
        page = self.load('printer-controls', 'printers', 'printerControls', dict(ok=True,
            state='idle',
            printers=[dict(name='Office', detail='is idle.', default=True)],
            jobs=[dict(id='Office-42', owner='you', mine=True, detail='Today')]))
        page.setProperty('setup', True)
        visual_item(self.window, 'printerName').setProperty('text', 'Office 2')
        visual_item(self.window, 'printerAddress').setProperty('text', 'ipp://office.local/ipp/print')
        self.helper.held_commands.add('printer-controls')
        button = visual_item(self.window, 'printerAdd')
        button.forceActiveFocus()
        QTest.keyClick(self.window, Qt.Key_Space)
        self.assertTrue(page.property('busy'))
        self.helper.done.emit(self.helper.pending_commands.pop(), '{"ok":false,"message":"Permission denied. Use Advanced."}', 0, '')
        self.wait_for(lambda: not page.property('busy'))
        self.assertTrue(page.property('setup'))
        self.assertIn('Permission', page.property('message'))
        self.helper.held_commands.clear()
        self.helper.replies['printer-controls'] = json.dumps(dict(ok=True, devices=[dict(id='test:0', name='Test scanner', kind='flatbed')]))
        page.refreshScanners()
        self.wait_for(lambda: not page.property('busy'))
        self.assertEqual(page.property('scanner'), 'test:0')
        self.helper.held_commands.add('printer-controls')
        page.scanTo('/tmp/scan.png')
        self.assertEqual(self.helper.commands[-1][2:], ['scan', b'test:0'.hex(), b'/tmp/scan.png'.hex(), '150'])
        self.helper.done.emit(self.helper.pending_commands.pop(), '{"ok":true,"state":"done","message":"Scan saved"}', 0, '')
        self.wait_for(lambda: not page.property('busy'))
        self.layouts(page, 'printers')

    def test_leaving_each_page_ignores_late_responses(self):
        warnings = []
        self.engine.warnings.connect(lambda errors: warnings.extend(str(e) for e in errors))
        for command, page in [('guided-restore', 'backups'), ('vpn-controls', 'wifi'), ('printer-controls', 'printers')]:
            self.helper.held_commands.add(command)
            select_settings_page(self.window, page)
            self.wait_for(lambda: self.helper.pending_commands)
            tickets = self.helper.pending_commands[:]
            self.helper.pending_commands.clear()
            select_settings_page(self.window, 'sound')
            for ticket in tickets:
                self.helper.done.emit(ticket, '{"ok":true}', 0, '')
            QTest.qWait(50)
            self.assertEqual(self.window.property('page'), 'sound')
        self.assertFalse(warnings, warnings)

    def test_running_scan_remains_available_when_cups_is_offline(self):
        self.helper.held_commands.add('printer-controls')
        select_settings_page(self.window, 'printers')
        page = self.window.findChild(QObject, 'printerControls')
        self.wait_for(lambda: len(self.helper.pending_commands) == 2)
        self.assertEqual(self.helper.commands[-1][2:], ['scan-status'])
        ticket = self.helper.pending_commands.pop()
        self.helper.done.emit(ticket, '{"ok":true,"state":"running","message":"Scanning one page…"}', 0, '')
        self.wait_for(lambda: page.property('scanning') and not page.property('busy'))
        # Slow/unavailable CUPS must not prevent the independent scan read.
        ticket = self.helper.pending_commands.pop()
        self.helper.done.emit(ticket, '{"ok":false,"message":"CUPS is offline"}', 0, '')
        self.assertIn('CUPS', page.property('statusError'))
        button = visual_item(self.window, 'scanCancel')
        self.assertTrue(button.property('visible'))
        button.forceActiveFocus()
        QTest.keyClick(self.window, Qt.Key_Space)
        self.assertEqual(self.helper.commands[-1][2:], ['scan-cancel'])
        ticket = self.helper.pending_commands.pop()
        self.helper.done.emit(ticket, '{"ok":true,"state":"cancelled","message":"Cancelled"}', 0, '')
        self.wait_for(lambda: not page.property('scanning'))
        self.assertIn('CUPS', page.property('statusError'))

    def test_restore_can_retry_an_initial_status_failure(self):
        page = self.load('guided-restore', 'backups', 'guidedRestore',
                         dict(ok=False, message='Status temporarily unavailable'))
        self.assertFalse(self.control('Choose backup…').property('enabledPill'))
        self.assertIn('unavailable', page.property('statusError'))
        self.helper.replies['guided-restore'] = json.dumps(dict(ok=True, state='running', message='Restoring…'))
        self.control('Refresh status').forceActiveFocus()
        QTest.keyClick(self.window, Qt.Key_Space)
        self.wait_for(lambda: page.property('running'))
        self.assertEqual(page.property('statusError'), '')
        self.assertTrue(self.control('Cancel restore').property('visible'))

    def test_old_progress_read_cannot_undo_cancellation(self):
        for command, section, name, label in [
            ('guided-restore', 'backups', 'guidedRestore', 'Cancel restore'),
            ('printer-controls', 'printers', 'printerControls', 'Cancel scan')]:
            with self.subTest(page=section):
                page = self.load(command, section, name, dict(ok=True, state='running',
                    message='Working…', printers=[], jobs=[]))
                self.helper.held_commands.add(command)
                if section == 'backups': page.poll()
                else: page.refreshScan()
                older = self.helper.pending_commands.pop()
                self.control(label).forceActiveFocus()
                QTest.keyClick(self.window, Qt.Key_Space)
                self.assertEqual(self.helper.commands[-1][2:], ['cancel' if section == 'backups' else 'scan-cancel'])
                self.answer(self.helper.pending_commands.pop(), dict(ok=True, state='cancelled', message='Cancelled'))
                self.answer(older, dict(ok=True, state='running', message='Working…'))
                self.assertFalse(page.property('running' if section == 'backups' else 'scanning'))
                self.assertFalse(self.control(label).property('visible'))
                self.helper.held_commands.clear()

    def test_initial_printer_failure_does_not_claim_empty_queue(self):
        page = self.load('printer-controls', 'printers', 'printerControls',
                         dict(ok=False, message='CUPS is offline'))
        self.assertFalse(page.property('loaded'))
        rows = [item for item in page.findChildren(QObject)
                if item.property('title') in ('No configured printers', 'No waiting jobs')]
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(not item.property('visible') for item in rows))
        self.helper.replies['printer-controls'] = json.dumps(dict(ok=True, state='idle', printers=[], jobs=[]))
        self.control('Refresh').forceActiveFocus()
        QTest.keyClick(self.window, Qt.Key_Space)
        self.wait_for(lambda: page.property('loaded'))
        self.assertTrue(all(item.property('visible') for item in rows))
        self.assertEqual(page.property('statusError'), '')

    def test_invalid_status_reply_is_recoverable_without_qml_errors(self):
        for command, section, name in [('vpn-controls', 'wifi', 'vpnControls'),
                                       ('guided-restore', 'backups', 'guidedRestore'),
                                       ('printer-controls', 'printers', 'printerControls')]:
            with self.subTest(page=section):
                page = self.load(command, section, name, None)
                self.assertTrue(page.property('statusError'))
                self.assertFalse(self.warnings, self.warnings)
                self.assertTrue(self.control('Refresh status' if section == 'backups' else 'Refresh').property('enabledPill'))
