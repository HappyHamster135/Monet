"""Backup app selection, source integrity, partial recovery and persistent retry."""
import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'linux/share/monet'))
from monet_runtime import app_restore as apps, guided_restore, control_jobs as work

REMOTE = dict(scope='user', name='flathub', url='https://dl.flathub.org/repo/', verify=True, collection='')


class Backend:
    def __init__(self):
        self.data = dict(remotes=[REMOTE.copy()], installed=set(), arch='x86_64', arches=['x86_64', 'i386'])
        self.calls, self.failures = [], set()
        self.after = lambda: None

    def snapshot(self): return copy.deepcopy(self.data)

    def install(self, row, progress, cancelled):
        self.calls.append(row['id'])
        progress(50, row['ref'])
        if row['id'] in self.failures:
            raise work.Problem('Network unavailable')
        self.data['installed'].add(row['id'])
        self.after()


class AppRestore(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source, self.home = self.root / 'saved', self.root / 'home'
        self.source.mkdir(); self.home.mkdir()
        self.jobs = work.Jobs('restore', self.root / 'state')
        self.backend = Backend()

    def entry(self, suffix='One', **kwargs):
        return dict(id='org.monet.' + suffix, name=suffix, installation='user', origin='flathub', branch='stable', arch='x86_64', **kwargs)

    def preview(self, entries=None, version=2):
        path = self.source / guided_restore.APP_LIST
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(dict(format=version, apps=entries if entries is not None else [self.entry()])))
        with patch.object(apps, 'Flatpaks', return_value=self.backend):
            return guided_restore.preview(self.source, self.jobs, self.home)

    def request(self, entries=None, keys='0'):
        preview = self.preview(entries)
        return dict(apps.prepare(self.jobs, preview['token'], keys), id='job1')

    def run_job(self, request):
        work.atomic_json(self.jobs.root / 'request.json', request)
        # Match the worker's inherited lock, including progress status reads.
        with self.jobs.lock():
            return apps.restore(request, self.jobs, self.backend)

    def test_future_inventory_preserves_origin_branch_and_arch(self):
        entry = self.entry(); entry['branch'] = 'beta'
        result = self.preview([entry])['apps'][0]
        self.assertEqual(result['ref'], 'app/org.monet.One/x86_64/beta')
        self.assertEqual(result['remote'], REMOTE)
        self.assertTrue(result['available'])
        self.assertFalse(result['legacy'])

    def test_old_inventory_explicitly_resolves_flathub_stable(self):
        row = self.preview([dict(id='org.monet.One', name='One', installation='system')], version=1)['apps'][0]
        self.assertTrue(row['legacy'])
        self.assertEqual(row['ref'], 'app/org.monet.One/x86_64/stable')
        self.assertEqual(row['remote']['scope'], 'user')

    def test_unknown_sources_and_foreign_arch_are_unavailable(self):
        unknown, foreign = self.entry(), self.entry('Two')
        unknown['origin'] = 'unknown'; foreign['arch'] = 'aarch64'
        rows = self.preview([unknown, foreign])['apps']
        self.assertFalse(any(row['available'] for row in rows))
        self.assertIn('not configured', rows[0]['reason'])
        self.assertIn('architecture', rows[1]['reason'])

    def test_malformed_duplicate_and_command_like_values_are_not_instructions(self):
        good = self.entry()
        bad = dict(good, branch='stable; touch /tmp/evil')
        result = self.preview([good, good, {}, None, dict(good, id='--help'), bad])
        self.assertEqual(len(result['apps']), 1)
        self.assertEqual(result['appSkipped'], 4)

    def test_oversized_and_invalid_list_do_not_prevent_file_restore(self):
        (self.source / 'letter').write_text('kept')
        for value in ('not JSON', json.dumps(dict(format=2, apps=[self.entry()] * (apps.MAX_APPS + 1))), ' ' * (apps.MAX_BYTES + 1)):
            path = self.source / guided_restore.APP_LIST
            path.parent.mkdir(parents=True, exist_ok=True); path.write_text(value)
            preview = guided_restore.preview(self.source, self.jobs, self.home)
            self.assertTrue(preview['appMessage'])
            plan = guided_restore.prepare(self.jobs, preview['token'], 'documents')
            self.assertEqual(guided_restore.restore(plan, self.jobs)['completed'], 1)

    def test_replaced_inventory_and_symlink_are_rejected(self):
        preview = self.preview()
        plan = json.loads((self.jobs.root / 'preview.json').read_text())
        path = self.source / guided_restore.APP_LIST
        path.unlink(); path.symlink_to('/etc/passwd')
        with self.assertRaises(OSError): apps.saved_inventory(plan)

    def test_selection_rejects_stale_unknown_or_unavailable_rows(self):
        self.backend.data['installed'].add('org.monet.One')
        preview = self.preview()
        for token, keys in [('stale', '0'), (preview['token'], 'no'), (preview['token'], '0')]:
            with self.assertRaises(work.Problem): apps.prepare(self.jobs, token, keys)
        plan = json.loads((self.jobs.root / 'preview.json').read_text())
        plan['created'] = time.time() - 3601
        work.atomic_json(self.jobs.root / 'preview.json', plan)
        with self.assertRaises(work.Problem): apps.prepare(self.jobs, preview['token'], '0')

    def test_changed_remote_is_not_used(self):
        request = self.request()
        self.backend.data['remotes'][0]['url'] = 'https://different.example/repo'
        result = self.run_job(request)
        self.assertEqual(result['state'], 'partial')
        self.assertIn('changed', result['apps'][0]['message'])
        self.assertFalse(self.backend.calls)

    def test_partial_completion_retries_only_unfinished_apps(self):
        request = self.request([self.entry(), self.entry('Two')], '0,1')
        self.backend.failures.add('org.monet.Two')
        result = self.run_job(request)
        self.assertEqual(result['state'], 'partial')
        self.assertEqual(result['completed'], 1)
        retry = apps.retry(self.jobs, 'job1')
        self.assertEqual([row['id'] for row in retry['apps']], ['org.monet.Two'])
        self.backend.failures.clear()
        self.assertEqual(self.run_job(dict(retry, id='job2'))['state'], 'done')
        self.assertEqual(self.backend.calls, ['org.monet.One', 'org.monet.Two', 'org.monet.Two'])

    def test_cancel_keeps_completed_apps_and_leaves_pending_for_retry(self):
        request = self.request([self.entry(), self.entry('Two')], '0,1')
        self.backend.after = self.jobs.cancel
        result = self.run_job(request)
        self.assertEqual(result['state'], 'cancelled')
        self.assertEqual([row['state'] for row in result['apps']], ['installed', 'pending'])
        self.assertEqual(self.backend.data['installed'], {'org.monet.One'})
        self.assertEqual(len(apps.retry(self.jobs, 'job1')['apps']), 1)

    def test_interruption_after_commit_is_idempotent(self):
        request = self.request()
        work.atomic_json(self.jobs.root / 'request.json', request)
        self.jobs.update(id='job1', operation='apps', apps=request['apps'], state='running')
        self.backend.data['installed'].add('org.monet.One')
        self.assertEqual(self.jobs.status()['state'], 'interrupted')
        retry = apps.retry(self.jobs, 'job1')
        result = self.run_job(dict(retry, id='job2'))
        self.assertEqual(result['apps'][0]['state'], 'present')
        self.assertFalse(self.backend.calls)

    def test_retry_cannot_replace_newer_job(self):
        request = self.request()
        self.backend.failures.add('org.monet.One')
        self.run_job(request)
        retry = apps.retry(self.jobs, 'job1')
        self.jobs.update(id='job2', state='done')
        with self.assertRaises(work.Problem): self.jobs.start(retry)
        self.assertEqual(json.loads((self.jobs.root / 'request.json').read_text())['id'], 'job1')

    def test_worker_failure_retains_retry_context(self):
        request = self.request()
        work.atomic_json(self.jobs.root / 'request.json', request)
        self.jobs.update(state='starting', id='job1', operation='apps', apps=request['apps'])
        # worker imports its siblings when launched by file path.
        with patch.dict(sys.modules, {'app_restore': apps}), patch.object(apps, 'Flatpaks', side_effect=RuntimeError('Unavailable')):
            with self.jobs.lock() as lock:
                work.worker('restore', self.jobs.root.parent, os.dup(lock.fileno()))
        result = self.jobs.status()
        self.assertEqual(result['state'], 'failed')
        self.assertEqual(result['id'], 'job1')
        self.assertEqual(len(apps.retry(self.jobs, 'job1')['apps']), 1)


if __name__ == '__main__': unittest.main()
