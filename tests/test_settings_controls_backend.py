"""Real-file restore safety, confirmed device operations and bounded background work."""
import json
import os
from pathlib import Path
import shutil
import stat
import sys
import tempfile
import time
import unittest
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'linux/share/monet'))
from monet_runtime import control_jobs as work, guided_restore as restore, vpn_controls as vpn, printer_controls as printer


class Restore(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / 'Monet Backup' / 'old-user'
        self.home = self.root / 'new-user'
        self.source.mkdir(parents=True)
        self.home.mkdir()
        self.jobs = work.Jobs('restore', self.root / 'state')

    def file(self, relative, contents=b'old document', mode=0o640):
        path = self.source / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(contents)
        path.chmod(mode)
        return path

    def plan(self, categories='documents'):
        preview = restore.preview(self.source, self.jobs, self.home)
        return restore.prepare(self.jobs, preview['token'], categories)

    def test_fresh_account_conflicts_permissions_and_safe_retry(self):
        self.file('Documents/letter.txt')
        self.file('Pictures/photo.png', b'photo')
        self.file('Documents/private', b'private', 0o600)
        (self.home / 'Documents').mkdir()
        (self.home / 'Documents/letter.txt').write_text('newer document')
        plan = self.plan()
        result = restore.restore(plan, self.jobs)
        self.assertEqual(result['conflicts'], 1)
        self.assertEqual((self.home / 'Documents/letter.txt').read_text(), 'newer document')
        self.assertEqual((self.home / 'Documents/letter (restored 1).txt').read_bytes(), b'old document')
        self.assertEqual(stat.S_IMODE((self.home / 'Documents/private').stat().st_mode), 0o600)
        self.assertEqual((self.home / 'Documents/private').stat().st_uid, os.getuid())
        self.assertEqual(restore.restore(plan, self.jobs)['unchanged'], 3)
        self.assertFalse(list(self.home.rglob('*.new*')))
        self.assertEqual(len(list((self.home / 'Documents').iterdir())), 3)

    def test_credentials_startup_hidden_apps_and_links_excluded(self):
        self.file('Documents/a')
        for name in ('.ssh/id_ed25519', '.config/monet/steam-key', '.config/autostart/evil.desktop', '.local/share/kwalletd/wallet.kwl', '.var/app/example/data'):
            self.file(name, b'secret')
        self.file('.config/monet/prefs.json', b'{}')
        self.file('.local/share/monet/layouts/123.json', b'{}')
        self.file(restore.APP_LIST, b'{"apps":[]}')
        (self.source / 'Documents/link').symlink_to(self.root)
        plan = self.plan('documents,preferences,layouts,apps')
        self.assertEqual(len(plan['entries']), 4)
        restore.restore(plan, self.jobs)
        self.assertFalse((self.home / '.ssh').exists())
        self.assertFalse((self.home / 'Documents/link').exists())
        self.assertTrue((self.home / '.config/monet/prefs.json').exists())

    def test_stale_missing_and_replaced_source_are_rejected(self):
        item = self.file('a')
        plan = self.plan()
        item.write_bytes(b'changed')
        with self.assertRaises(work.Problem): restore.restore(plan, self.jobs)
        item.unlink()
        item.symlink_to('/etc/passwd')
        with self.assertRaises(OSError): restore.restore(plan, self.jobs)
        self.assertFalse((self.home / 'a').exists())
        with self.assertRaises(work.Problem): restore.prepare(self.jobs, 'stale', 'documents')
        with self.assertRaises(OSError): restore.preview(self.root / 'unmounted', self.jobs, self.home)

    def test_destination_link_does_not_write_outside_home(self):
        self.file('Documents/a')
        outside = self.root / 'outside'; outside.mkdir()
        (self.home / 'Documents').symlink_to(outside)
        plan = self.plan()
        with self.assertRaises(OSError): restore.restore(plan, self.jobs)
        self.assertFalse(list(outside.iterdir()))

    def test_cancel_low_space_and_failed_flush_leave_no_partial_file(self):
        self.file('a', b'x' * 100)
        plan = self.plan()
        with patch.object(restore.shutil, 'disk_usage', return_value=shutil._ntuple_diskusage(100, 100, 0)):
            with self.assertRaises(work.Problem): restore.prepare(self.jobs, plan['token'], 'documents')
        self.jobs.cancel()
        with self.assertRaises(work.Problem): restore.restore(plan, self.jobs)
        (self.jobs.root / 'cancel').unlink()
        with patch.object(restore.os, 'fsync', side_effect=OSError('Disk full')):
            with self.assertRaises(OSError): restore.restore(plan, self.jobs)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_backup_drive_offers_accounts_instead_of_copying_nested_backups(self):
        self.file('.config/monet/prefs.json', b'{}')
        self.file('Documents/a')
        result = restore.preview(self.source.parent, self.jobs, self.home)
        self.assertEqual(result['accounts'], [dict(name='old-user', path=str(self.source))])
        self.assertNotIn('token', result)

    def test_long_conflicting_names_restore_and_retry_without_losing_unicode(self):
        names = ['a' * 251 + '.txt', 'ö' * 125 + '.txt', 'z.' + 'b' * 253]
        for name in names:
            self.file(name)
            (self.home / name).write_bytes(b'current file')
        plan = self.plan()
        result = restore.restore(plan, self.jobs)
        self.assertEqual(result['conflicts'], len(names))
        restored = [p for p in self.home.iterdir() if p.name not in names]
        self.assertEqual(len(restored), len(names))
        for path in restored:
            path.name.encode('utf-8', errors='strict')
            self.assertLessEqual(len(os.fsencode(path.name)), os.pathconf(self.home, 'PC_NAME_MAX'))
            self.assertEqual(path.read_bytes(), b'old document')
        self.assertEqual(restore.restore(plan, self.jobs)['unchanged'], len(names))
        self.assertEqual(len(list(self.home.iterdir())), 2 * len(names))
        for name in names:
            self.assertEqual((self.home / name).read_bytes(), b'current file')

    def test_backup_alias_cannot_redirect_preview_to_current_home(self):
        drive = self.root / 'drive'; drive.mkdir()
        (drive / 'Monet Backup').symlink_to(self.home, target_is_directory=True)
        (self.home / 'document.txt').write_text('current document')
        with self.assertRaisesRegex(work.Problem, 'current home'):
            restore.preview(drive, self.jobs, self.home)

    def test_interrupted_job_cleans_only_its_owned_staging_file(self):
        partial = self.home / '.monet-restore-test'; partial.write_bytes(b'partial')
        original = self.home / 'keep'; original.write_bytes(b'original')
        self.jobs.update(state='running', staging=str(partial))
        self.assertEqual(self.jobs.status()['state'], 'interrupted')
        self.assertFalse(partial.exists())
        partial.symlink_to(original)
        self.jobs.update(state='running', staging=str(partial))
        self.jobs.status()
        self.assertEqual(original.read_bytes(), b'original')
        self.assertTrue(partial.is_symlink())

    def test_background_worker_lock_status_completion_and_retry(self):
        self.file('Documents/a')
        plan = self.plan()
        lock = self.jobs.lock()
        try:
            with self.assertRaises(work.Problem): self.jobs.start(plan)
        finally: lock.close()
        self.jobs.start(plan)
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            status = self.jobs.status()
            if status['state'] not in ('starting', 'running'): break
            time.sleep(.03)
        self.assertEqual(status['state'], 'done', status)
        self.assertEqual((self.home / 'Documents/a').read_bytes(), b'old document')
        self.jobs.update(state='running')
        self.assertEqual(self.jobs.status()['state'], 'interrupted')


class VPN(unittest.TestCase):
    identifier = '11111111-1111-1111-1111-111111111111'
    def test_escape_name_and_skip_ethernet(self):
        data = f'{self.identifier}:vpn:Work\\: VPN\\\\Home:yes\n{self.identifier}:802-3-ethernet:Ethernet:yes'
        result = vpn.inventory(lambda *a: data)
        self.assertEqual(len(result['profiles']), 1)
        self.assertEqual(result['profiles'][0]['name'], 'Work: VPN\\Home')
        self.assertTrue(result['profiles'][0]['connected'])

    def test_connect_disconnect_are_read_back_and_do_not_request_secrets_on_cli(self):
        connected = False
        commands = []
        def run(*args, **kwargs):
            nonlocal connected
            commands.append(args)
            if 'up' in args: connected = True
            elif 'down' in args: connected = False
            return f'{self.identifier}:vpn:Work:{"yes" if connected else "no"}\n'
        self.assertTrue(vpn.toggle(self.identifier, True, run)['profiles'][0]['connected'])
        self.assertFalse(vpn.toggle(self.identifier, False, run)['profiles'][0]['connected'])
        self.assertFalse(any('--ask' in row or '--show-secrets' in row for row in commands))

    def test_failed_auth_missing_plugin_removed_profile_and_false_success(self):
        def missing(*args, **kwargs): return ''
        with self.assertRaises(work.Problem): vpn.toggle(self.identifier, True, missing)
        def denied(*args, **kwargs):
            if 'up' in args: raise work.Problem('Authentication failed')
            return f'{self.identifier}:vpn:Work:no'
        with self.assertRaisesRegex(work.Problem, 'Authentication'): vpn.toggle(self.identifier, True, denied)
        with self.assertRaisesRegex(work.Problem, 'confirmed'):
            vpn.toggle(self.identifier, True, lambda *a, **kw: f'{self.identifier}:vpn:Work:no')
        with tempfile.NamedTemporaryFile(suffix='.ovpn') as profile, patch.object(vpn, 'save_profile', side_effect=work.Problem('VPN plugin missing')):
            with self.assertRaisesRegex(work.Problem, 'plugin'): vpn.import_profile(profile.name, 'openvpn')

    def test_import_confirms_published_profile_and_never_connects(self):
        commands = []
        def run(*args, **kwargs):
            commands.append(args)
            return f'{self.identifier}:wireguard:Private:no'
        with tempfile.NamedTemporaryFile(suffix='.conf') as profile, patch.object(vpn, 'save_profile', return_value=self.identifier):
            self.assertTrue(vpn.import_profile(profile.name, 'wireguard', run)['ok'])
        self.assertFalse(any('up' in row for row in commands))


class Devices(unittest.TestCase):
    def scan_fixture(self, payload, *, size=None, errors=b''):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        folder = Path(temporary.name)
        info = folder.stat()
        request = dict(device='test:0', destination=str(folder / 'scan.png'), dpi='150',
                       parentIdentity=[info.st_dev, info.st_ino])
        manager = work.Jobs('scan', folder / 'state')

        def finish(*args, **kwargs):
            output = kwargs['stdout']; output.write(payload); output.flush()
            if size is not None: os.ftruncate(output.fileno(), size)
            kwargs['stderr'].write(errors); kwargs['stderr'].flush()
            return SimpleNamespace(returncode=0, poll=lambda: 0)
        return folder, request, manager, finish

    def test_fast_scan_cannot_bypass_output_or_error_size_limits(self):
        for size, errors in [(256 * 1024 * 1024 + 1, b''), (None, b'e' * (1024 * 1024 + 1))]:
            with self.subTest(size=size, errors=len(errors)):
                folder, request, manager, finish = self.scan_fixture(b'\x89PNG\r\n\x1a\n', size=size, errors=errors)
                with patch.object(printer.subprocess, 'Popen', side_effect=finish):
                    with self.assertRaisesRegex(work.Problem, 'limit'):
                        printer.scan(request, manager)
                self.assertFalse((folder / 'scan.png').exists())
                self.assertFalse(list(folder.glob('.monet-scan-*')))

    def test_successful_exit_with_truncated_png_is_not_published(self):
        folder, request, manager, finish = self.scan_fixture(b'\x89PNG\r\n\x1a\n')
        with patch.object(printer.subprocess, 'Popen', side_effect=finish):
            with self.assertRaisesRegex(work.Problem, 'valid PNG'):
                printer.scan(request, manager)
        self.assertFalse((folder / 'scan.png').exists())
        self.assertFalse(list(folder.glob('.monet-scan-*')))

    def test_complete_png_is_published_and_keeps_existing_file_protection(self):
        from PIL import Image
        buffer = BytesIO(); Image.new('RGB', (16, 16), 'green').save(buffer, format='PNG')
        folder, request, manager, finish = self.scan_fixture(buffer.getvalue())
        with patch.object(printer.subprocess, 'Popen', side_effect=finish):
            result = printer.scan(request, manager)
            self.assertEqual(Path(result['path']).read_bytes(), buffer.getvalue())
            with self.assertRaises(FileExistsError): printer.scan(request, manager)
        self.assertEqual((folder / 'scan.png').read_bytes(), buffer.getvalue())
        self.assertFalse(list(folder.glob('.monet-scan-*')))

    def test_empty_cups_server_can_be_used_for_first_printer(self):
        def run(*args):
            if '-p' in args: raise work.Problem('lpstat: No destinations added.')
            return ''
        self.assertEqual(printer.inventory(run)['printers'], [])
        def broken(*args): raise work.Problem('Cannot connect to server')
        with self.assertRaises(work.Problem): printer.inventory(broken)

    def test_inventory_reports_disabled_jobs_and_default(self):
        def run(*args):
            if '-p' in args: return 'printer Office disabled since Sunday -\n    Offline\n'
            if '-d' in args: return 'system default destination: Office\n'
            return f'Office-42 {printer.getpass.getuser()} 1024 Sunday\n'
        state = printer.inventory(run)
        self.assertIn('disabled', state['printers'][0]['detail'])
        self.assertTrue(state['printers'][0]['default'])
        self.assertTrue(state['jobs'][0]['mine'])

    def test_never_replaces_queue_or_cancels_other_users_job(self):
        def run(*args):
            if '-p' in args: return 'printer Office is idle.\n'
            if '-o' in args: return 'Office-42 another-user 1024 Sunday\n'
            return ''
        with self.assertRaisesRegex(work.Problem, 'exists'): printer.add('Office', 'ipp://localhost/printer', run)
        with self.assertRaises(work.Problem): printer.cancel_job('Office-42', run)
        for value in ('file:///tmp/a', 'ipp://user:password@host/print', 'ipp://host/ bad'):
            with self.assertRaises(work.Problem): printer.address(value)

    def test_print_and_cancel_failures_do_not_report_success(self):
        def run(*args, **kwargs):
            if '-p' in args: return 'printer Office is idle.\n'
            if args[0] == 'lp': raise work.Problem('Printer is offline')
            return ''
        with self.assertRaisesRegex(work.Problem, 'offline'): printer.printer_action('test', 'Office', run)

    def test_scan_discovery_filters_webcams_and_preserves_spaces(self):
        found = printer.scanners(lambda *a, **kw: 'v4l:/dev/video0\tCamera\tvideo\ntest:0\tSANE Test scanner\tflatbed scanner\n')
        self.assertEqual(found['devices'], [dict(id='test:0', name='SANE Test scanner', kind='flatbed scanner')])

    def test_scan_destination_and_existing_file_checked_before_start(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(printer, 'scanners', return_value=dict(devices=[dict(id='test:0')])):
            path = Path(folder) / 'scan.png'; path.write_bytes(b'keep')
            with self.assertRaisesRegex(work.Problem, 'exists'): printer.prepare_scan('test:0', path, '150')
            self.assertEqual(path.read_bytes(), b'keep')
            with self.assertRaises(work.Problem): printer.prepare_scan('missing', path, '150')
            with self.assertRaises(work.Problem): printer.prepare_scan('test:0', path, '1200')

    def test_command_missing_timeout_and_nonzero_are_errors(self):
        import subprocess
        for error in (FileNotFoundError(), subprocess.TimeoutExpired('service', 1)):
            with patch.object(work.subprocess, 'run', side_effect=error):
                with self.assertRaises(work.Problem): work.command('missing')
        with patch.object(work.subprocess, 'run', return_value=subprocess.CompletedProcess([], 1, '', 'Denied')):
            with self.assertRaisesRegex(work.Problem, 'Denied'): work.command('service')


if __name__ == '__main__': unittest.main()
