"""Exercise the shipped Settings pages, including asynchronous errors and navigation."""
import json
import os
from pathlib import Path
import unittest
from tests import test_settings_feedback as feedback
from tests.settings_support import select_settings_page, visual_item

if feedback.QT:
    from PySide6.QtCore import QObject, Qt
    from PySide6.QtTest import QTest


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
        self.wait_for(lambda: not item.property('busy'))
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
            ticket = self.helper.pending_commands.pop()
            select_settings_page(self.window, 'sound')
            self.helper.done.emit(ticket, '{"ok":true}', 0, '')
            QTest.qWait(50)
            self.assertEqual(self.window.property('page'), 'sound')
        self.assertFalse(warnings, warnings)

    def test_running_scan_remains_available_when_cups_is_offline(self):
        self.helper.held_commands.add('printer-controls')
        select_settings_page(self.window, 'printers')
        page = self.window.findChild(QObject, 'printerControls')
        self.wait_for(lambda: self.helper.pending_commands)
        ticket = self.helper.pending_commands.pop()
        self.helper.done.emit(ticket, '{"ok":false,"message":"CUPS is offline"}', 0, '')
        self.wait_for(lambda: self.helper.pending_commands)
        self.assertEqual(self.helper.commands[-1][2:], ['scan-status'])
        ticket = self.helper.pending_commands.pop()
        self.helper.done.emit(ticket, '{"ok":true,"state":"running","message":"Scanning one page…"}', 0, '')
        self.wait_for(lambda: page.property('scanning') and not page.property('busy'))
        self.assertIn('CUPS', page.property('message'))
        button = visual_item(self.window, 'scanCancel')
        self.assertTrue(button.property('visible'))
        button.forceActiveFocus()
        QTest.keyClick(self.window, Qt.Key_Space)
        self.assertEqual(self.helper.commands[-1][2:], ['scan-cancel'])
        ticket = self.helper.pending_commands.pop()
        self.helper.done.emit(ticket, '{"ok":true,"state":"cancelled","message":"Cancelled"}', 0, '')
        self.wait_for(lambda: not page.property('scanning'))
        self.assertIn('CUPS', page.property('message'))
