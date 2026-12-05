"""Failed backups keep recovery data and never advance the last successful copy."""
import io
import json
import os
from pathlib import Path
import shutil
import tempfile
from datetime import datetime
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tests.test_look import keep_helper, quick_helper


class HourlySnapshots(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.keep = keep_helper()
        self.keep.HOME = self.root / 'home'; self.keep.HOME.mkdir()
        self.keep.SNAPSHOTS = self.root / 'snapshots'; self.keep.SNAPSHOTS.mkdir()
        self.keep.OFF = self.root / 'off'
        self.now = datetime(2026, 12, 4, 12)
        self.old = self.keep.SNAPSHOTS / '2026-01-01 12.00'; self.old.mkdir()
        self.fresh = self.keep.SNAPSHOTS / self.now.strftime(self.keep.STAMP)
        self.addCleanup(patch.stopall)
        patch.object(self.keep, 'subvolume', return_value=True).start()

    def test_creation_failure_keeps_every_old_version_and_reports_failure(self):
        with patch.object(self.keep, 'run', return_value=False) as run, \
                patch.object(self.keep, 'thin') as thin:
            with self.assertRaisesRegex(RuntimeError, 'could not be saved'):
                self.keep.snap(self.now)
        run.assert_called_once_with('btrfs', 'subvolume', 'snapshot', '-r', self.keep.HOME, self.fresh)
        thin.assert_not_called()
        self.assertTrue(self.old.is_dir())

    def test_successful_snapshot_precedes_retention_and_repeat_does_not_duplicate_it(self):
        def run(*args):
            if args[2] == 'snapshot': args[-1].mkdir()
            if args[2] == 'delete':
                self.assertTrue(self.fresh.is_dir())
                args[-1].rmdir()
            return True
        with patch.object(self.keep, 'run', side_effect=run) as commands:
            self.keep.snap(self.now)
            self.keep.snap(self.now)
        self.assertEqual(len(commands.call_args_list), 2)
        self.assertFalse(self.old.exists())
        self.assertTrue(self.fresh.is_dir())

    def test_failed_prune_stops_and_keeps_remaining_snapshots(self):
        self.fresh.mkdir()
        other = self.keep.SNAPSHOTS / '2026-02-01 12.00'; other.mkdir()
        with patch.object(self.keep, 'run', return_value=False) as run:
            with self.assertRaisesRegex(RuntimeError, 'could not be removed'):
                self.keep.snap(self.now)
        self.assertEqual(run.call_count, 1)
        self.assertTrue(all(p.exists() for p in (self.old, other, self.fresh)))

    def test_unreadable_snapshot_directory_is_not_an_empty_success(self):
        with patch.object(Path, 'iterdir', side_effect=PermissionError('fixture')):
            with self.assertRaises(PermissionError): self.keep.snapshots()
        self.keep.SNAPSHOTS = self.root / 'not-created-yet'
        self.assertEqual(self.keep.snapshots(), [])

    def test_disabled_snapshots_do_not_run_commands(self):
        self.keep.OFF.touch()
        with patch.object(self.keep, 'run') as run:
            self.keep.snap(self.now)
        run.assert_not_called()


class ExternalCopies(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.home = self.root / 'person'; self.home.mkdir()
        self.drive = self.root / 'drive'; self.drive.mkdir()
        self.q = quick_helper(); self.q.HOME = self.home
        self.q.BACKUP = self.root / 'config' / 'backup.json'
        self.q.save_backup(drive='fixture', last=1234, label='Test drive')
        self.old = self.drive / 'Monet Backup' / 'person earlier' / '2020-01-01'
        self.old.mkdir(parents=True); (self.old / 'saved').write_text('precious earlier copy')
        self.addCleanup(patch.stopall)
        patch.object(Path, 'home', return_value=self.home).start()
        patch.object(self.q, 'backup_drives', return_value=[dict(uuid='fixture', mount=str(self.drive), fstype='ext4')]).start()
        patch.object(self.q, 'run', return_value=None).start()

    def copy_result(self, code):
        proc = SimpleNamespace(pid=987654, stdout=io.StringIO('100%\n'), wait=lambda: code)
        with patch.object(self.q.subprocess, 'Popen', return_value=proc):
            return self.q.backup_run()

    def test_partial_and_failed_transfers_keep_timestamp_and_recovery_files(self):
        for code in (23, 24, 11, 12, -15):
            with self.subTest(code=code):
                self.assertFalse(self.copy_result(code))
                state = self.q.backup_prefs()
                self.assertEqual(state['last'], 1234)
                self.assertIsNone(state['pid'])
                self.assertEqual(state['percent'], 0)
                self.assertTrue(state['error'])
                self.assertEqual((self.old / 'saved').read_text(), 'precious earlier copy')

    def test_complete_copy_updates_timestamp_and_retires_expired_recovery(self):
        self.assertTrue(self.copy_result(0))
        state = self.q.backup_prefs()
        self.assertGreater(state['last'], 1234)
        self.assertEqual(state['percent'], 100)
        self.assertEqual(state['error'], '')
        self.assertFalse(self.old.exists())

    def test_backup_inventory_retains_app_source_branch_and_architecture(self):
        def run(*args, **kwargs):
            if args[:2] == ('flatpak', 'list'):
                return 'org.monet.Test\tTest App\tsystem\tflathub\tbeta\tx86_64\n'
            return None
        with patch.object(self.q, 'run', side_effect=run):
            self.assertTrue(self.copy_result(0))
        path = self.home / '.local/share/monet/backup-apps.json'
        self.assertEqual(json.loads(path.read_text()), dict(format=2, apps=[dict(id='org.monet.Test', name='Test App',
            installation='system', origin='flathub', branch='beta', arch='x86_64')]))
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_launch_failure_keeps_previous_success(self):
        with patch.object(self.q.subprocess, 'Popen', side_effect=FileNotFoundError('fixture')):
            self.assertFalse(self.q.backup_run())
        self.assertEqual(self.q.backup_prefs()['last'], 1234)
        self.assertTrue(self.old.exists())

    def test_command_exit_status_reports_failed_manual_and_automatic_copies(self):
        for cmd in ('backup-run', 'backup-auto'):
            with self.subTest(cmd=cmd), patch.object(self.q, 'backup_run', return_value=False):
                self.assertEqual(self.q.main([cmd]), 1)
            with patch.object(self.q, 'backup_run', return_value=True):
                self.assertEqual(self.q.main([cmd]), 0)

    def test_incomplete_json_write_keeps_last_good_record(self):
        before = self.q.BACKUP.read_bytes()
        def fail(value, out):
            out.write('{"drive":')
            raise OSError('fixture: full disk')
        with patch.object(self.q.json, 'dump', side_effect=fail):
            with self.assertRaises(OSError): self.q.save_backup(percent=25)
        self.assertEqual(self.q.BACKUP.read_bytes(), before)
        self.assertEqual(list(self.q.BACKUP.parent.glob('.backup-*')), [])

    def test_atomic_publication_keeps_record_readable_and_private(self):
        replace = os.replace
        def publish(source, target):
            self.assertEqual(json.loads(target.read_text())['last'], 1234)
            self.assertEqual(json.loads(source.read_text())['percent'], 45)
            replace(source, target)
        with patch.object(self.q.os, 'replace', side_effect=publish):
            self.q.save_backup(percent=45)
        self.assertEqual(self.q.backup_prefs()['percent'], 45)
        self.assertEqual(self.q.BACKUP.stat().st_mode & 0o777, 0o600)

    def test_invalid_json_shape_cannot_crash_backup_settings(self):
        for value in ([], None, True, 3, 'broken'):
            self.q.BACKUP.write_text(json.dumps(value))
            self.assertEqual(self.q.backup_prefs(), {})

    @unittest.skipUnless(shutil.which('rsync') and os.geteuid() != 0, 'requires unprivileged rsync')
    def test_real_rsync_partial_copy_can_be_retried_without_losing_old_files(self):
        readable = self.home / 'document'; readable.write_text('new content')
        unreadable = self.home / 'private'; unreadable.write_text('must be copied too')
        unreadable.chmod(0)
        try:
            self.assertFalse(self.q.backup_run())
            self.assertEqual(self.q.backup_prefs()['last'], 1234)
            self.assertTrue(self.old.exists())
        finally:
            unreadable.chmod(0o600)
        self.assertTrue(self.q.backup_run())
        copied = self.drive / 'Monet Backup' / self.home.name
        self.assertEqual((copied / 'document').read_text(), 'new content')
        self.assertEqual((copied / 'private').read_text(), 'must be copied too')
        self.assertFalse(self.old.exists())


if __name__ == '__main__':
    unittest.main()
