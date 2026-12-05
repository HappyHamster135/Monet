"""Both signed candidates and every qualification job precede channel publication."""
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from tests.test_beta_release import FakeRegistry, NVIDIA, AMD, digest, workflow

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('release_images', ROOT / 'tools/release-images.py')
release = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(release)


class StagedRelease(unittest.TestCase):
    def setUp(self):
        self.registry = FakeRegistry({NVIDIA + ':latest': digest('a'), AMD + ':latest': digest('a')})
        self.digests = [digest('b'), digest('c')]
        self.published = Mock()
        self.candidate = Mock()

    def promote(self, mode='versions'):
        release.promote('0.9.9-2', self.digests, mode, self.registry, self.published, self.candidate)

    def test_versions_first_then_public_release_then_channel(self):
        self.promote()
        self.assertEqual(self.registry.copies, [NVIDIA + ':0.9.9-2', AMD + ':0.9.9-2'])
        self.assertEqual(self.registry.tags[NVIDIA + ':latest'], digest('a'))
        self.published.assert_not_called()
        self.promote('rolling')
        self.published.assert_called_with('0.9.9-2')
        self.assertEqual(self.registry.tags[AMD + ':latest'], digest('c'))
        copies = list(self.registry.copies)
        self.promote()
        self.promote('rolling')
        self.assertEqual(self.registry.copies, copies)

    def test_second_signature_failure_changes_neither_image(self):
        self.registry.refuse.add(AMD + '@' + digest('c'))
        for mode in ('versions', 'rolling'):
            with self.subTest(mode=mode), self.assertRaises(subprocess.CalledProcessError):
                self.promote(mode)
        self.assertEqual(self.registry.copies, [])

    def test_existing_second_version_blocks_both(self):
        self.registry.tags[AMD + ':0.9.9-2'] = digest('d')
        with self.assertRaisesRegex(RuntimeError, 'Refusing to replace'):
            self.promote()
        self.assertEqual(self.registry.copies, [])

    def test_older_build_finishing_after_a_newer_release_cannot_publish(self):
        self.candidate.side_effect = RuntimeError('A newer full release is already published')
        with self.assertRaises(RuntimeError): self.promote()
        self.assertEqual(self.registry.copies, [])

    def test_failed_or_superseded_release_keeps_channel(self):
        self.published.side_effect = RuntimeError('No complete release')
        with self.assertRaises(RuntimeError): self.promote('rolling')
        self.assertEqual(self.registry.copies, [])

    def test_release_changing_during_verification_keeps_channel(self):
        self.published.side_effect = [None, RuntimeError('Newer release')]
        with self.assertRaises(RuntimeError): self.promote('rolling')
        self.assertEqual(self.registry.copies, [])

    def test_partial_copy_is_repaired_on_retry(self):
        original = self.registry.copy
        def copy(source, target):
            if target == AMD + ':latest': raise RuntimeError('Offline')
            original(source, target)
        with patch.object(self.registry, 'copy', side_effect=copy):
            with self.assertRaises(RuntimeError): self.promote('rolling')
        self.assertEqual(self.registry.tags[NVIDIA + ':latest'], digest('b'))
        self.assertEqual(self.registry.tags[AMD + ':latest'], digest('a'))
        self.promote('rolling')
        self.assertEqual(self.registry.copies, [NVIDIA + ':latest', AMD + ':latest'])

    def test_missing_or_malformed_digest_never_writes(self):
        for values in ([digest('b')], [digest('b'), ''], [digest('b'), 'sha256:broken']):
            self.digests = values
            with self.assertRaises(ValueError): self.promote()
        self.assertEqual(self.registry.copies, [])

    def test_every_installer_and_vm_job_is_required_including_weekly(self):
        text, jobs = workflow('image.yml')
        for name in ('setup', 'setup-vm'):
            block = text.split('\n  ' + name + ':\n')[1].split('\n  ', 1)[0]
            self.assertNotIn('continue-on-error', block)
        tour = next(step for step in jobs['setup-vm']['steps'] if step.get('name', '').startswith('Install Monet'))
        self.assertNotIn('exit 0', tour['run'])
        self.assertEqual(jobs['rolling']['needs'], '[image, image-amd, iso, setup-vm]')
        self.assertIn('!inputs.defer_publication', jobs['rolling']['if'])
        for name in ('image', 'image-amd'):
            candidate = next(step for step in jobs[name]['steps'] if step.get('name') == 'Promote the tested beta')
            self.assertIn('--candidate-only', candidate['run'])
        _, build = workflow('build.yml')
        steps = build['release']['steps']
        names = [step.get('name') for step in steps]
        self.assertLess(names.index('Require every full release download'), names.index('Prepare image publication'))
        self.assertLess(names.index('Publish release'), names.index("Advance the complete release's update channel"))
        names = [step.get('name') for step in build['beta-release']['steps']]
        self.assertLess(names.index('Require every beta download'), names.index('Publish the beta'))


class ReleaseDownloads(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        for suffix in release.DOWNLOADS:
            (self.folder / ('Monet-0.9.9-2-' + suffix)).write_bytes(b'qualified download')
        self.commit = 'a' * 40
        self.release = None
        self.calls = []
        self.fail_upload = False
        self.missing_asset = False

    def invoke(self, args, **kwargs):
        self.calls.append(args)
        action = args[2]
        if action == 'list':
            fields = args[args.index('--json') + 1].split(',')
            self.assertTrue(set(fields) <= {'tagName', 'isDraft'})
            value = [{key: self.release[key] for key in fields}] if self.release else []
        elif action == 'create':
            self.release = dict(tagName=args[3], isDraft=True, targetCommitish=self.commit,
                                isPrerelease='--prerelease=true' in args, assets=[])
            value = {}
        elif action == 'upload':
            if self.fail_upload: raise subprocess.CalledProcessError(1, args)
            self.release['assets'] = [dict(name=Path(p).name, size=Path(p).stat().st_size)
                                      for p in args[4:] if not str(p).startswith('--')]
            if self.missing_asset: self.release['assets'].pop(0)
            value = {}
        elif action == 'edit':
            self.release['isDraft'] = False
            value = {}
        elif action == 'view':
            value = self.release
        else: raise AssertionError(args)
        return subprocess.CompletedProcess(args, 0, json.dumps(value), '')

    def publish(self, beta=None, draft_only=False):
        release.publish_downloads('0.9.9-2', self.commit, self.folder, self.folder / 'notes', beta=beta, draft_only=draft_only, run=self.invoke)

    def test_prepared_beta_stays_draft_on_initial_run_and_retry(self):
        for _ in range(2):
            self.publish(beta=1, draft_only=True)
            self.assertTrue(self.release['isDraft'])
            self.assertEqual(len(self.release['assets']), 6)
            self.assertFalse(any(c[2] == 'edit' for c in self.calls))
        self.publish(beta=1)
        self.assertFalse(self.release['isDraft'])
        self.calls.clear()
        with self.assertRaisesRegex(RuntimeError, 'already public'):
            self.publish(beta=1, draft_only=True)
        self.assertFalse(any(c[2] in ('create', 'upload', 'edit') for c in self.calls))

    def test_every_download_uploads_to_a_draft_before_publication(self):
        self.publish()
        self.assertEqual([c[2] for c in self.calls], ['list', 'create', 'upload', 'view', 'edit', 'view'])
        self.assertFalse(self.release['isDraft'])
        self.assertIn('--latest', self.calls[-2])
        self.assertEqual(len((self.folder / 'SHA256SUMS.txt').read_text().splitlines()), 5)
        self.calls.clear()
        self.publish()
        self.assertEqual([c[2] for c in self.calls], ['list', 'view', 'view'])  # No public replacement.

    def test_interrupted_upload_stays_draft_and_can_be_retried(self):
        self.fail_upload = True
        with self.assertRaises(subprocess.CalledProcessError): self.publish()
        self.assertTrue(self.release['isDraft'])
        self.calls.clear(); self.fail_upload = False
        self.publish()
        self.assertEqual([c[2] for c in self.calls], ['list', 'view', 'upload', 'view', 'edit', 'view'])

    def test_incomplete_upload_is_not_made_public(self):
        self.missing_asset = True
        with self.assertRaises(RuntimeError): self.publish()
        self.assertTrue(self.release['isDraft'])
        self.assertFalse(any(c[2] == 'edit' for c in self.calls))

    def test_beta_does_not_replace_the_latest_full_release(self):
        self.publish(beta=3)
        self.assertEqual(self.release['tagName'], 'v0.9.9-2-beta.3')
        self.assertTrue(self.release['isPrerelease'])
        self.assertIn('--latest=false', self.calls[-2])

    def test_changed_source_and_missing_local_downloads_fail_before_upload(self):
        self.release = dict(tagName='v0.9.9-2', isDraft=True, targetCommitish='b' * 40)
        with self.assertRaises(RuntimeError): self.publish()
        self.assertEqual([c[2] for c in self.calls], ['list', 'view'])
        self.calls.clear()
        (self.folder / 'Monet-0.9.9-2-Setup.iso').unlink()
        with self.assertRaises(RuntimeError): self.publish()
        self.assertEqual(self.calls, [])


if __name__ == '__main__': unittest.main()
