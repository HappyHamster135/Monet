"""Real SANE test driver and detached document workers, without physical devices."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'linux/share/monet'))
from monet_runtime import scan_document as scan, control_jobs as work


@unittest.skipUnless(shutil.which('scanimage') and shutil.which('pdfinfo'), 'requires SANE and Poppler')
class SaneDocuments(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.config = self.root / 'sane'; self.config.mkdir()
        (self.config / 'dll.conf').write_text('test\n')
        (self.config / 'test.conf').write_text('test-picture "Color pattern"\n')
        self.env = patch.dict(os.environ, SANE_CONFIG_DIR=str(self.config))
        self.env.start(); self.addCleanup(self.env.stop)
        self.jobs = work.Jobs('scan', self.root / 'jobs')

    def wait(self):
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            status = self.jobs.status()
            if status['state'] not in ('running', 'starting'):
                return status
            time.sleep(.05)
        self.jobs.cancel()
        self.fail('Scanner worker did not finish in time')

    def start(self, pages=3):
        request = scan.prepare('test:0', self.root / 'Document.pdf', '150', 'Automatic Document Feeder', 'off', str(pages))
        self.jobs.start(request)

    def test_real_feeder_worker_saves_three_page_pdf_and_renders(self):
        options = scan.capabilities('test:0')
        self.assertIn('Automatic Document Feeder', [row['value'] for row in options['sources']])
        self.assertFalse(options['duplex'])
        self.start()
        status = self.wait()
        self.assertEqual(status['state'], 'done', status)
        path = Path(status['path'])
        info = subprocess.run(['pdfinfo', str(path)], capture_output=True, text=True, check=True).stdout
        self.assertRegex(info, r'Pages:\s+3')
        output = os.environ.get('MONET_SCAN_ARTIFACTS')
        if output:
            output = Path(output); output.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, output / 'three-pages.pdf')
            subprocess.run(['pdftoppm', '-scale-to', '850', '-png', str(path), str(output / 'page')], check=True, capture_output=True)
            (output / 'receipt.json').write_text(json.dumps(status))
        self.assertFalse(list(self.jobs.root.glob('.monet-scan-pages-*')))
        with self.assertRaises(work.Problem): self.start()

    def test_real_empty_feeder_never_publishes_partial_pdf(self):
        # SANE's test feeder has ten pages; request eleven to exercise NO_DOCS.
        self.start(pages=11)
        status = self.wait()
        self.assertEqual(status['state'], 'failed', status)
        self.assertIn('No document was saved', status['message'])
        self.assertFalse((self.root / 'Document.pdf').exists())
        self.assertFalse(list(self.jobs.root.glob('.monet-scan-pages-*')))

    def test_real_cancelled_worker_cleans_pages_and_destination(self):
        (self.config / 'test.conf').write_text('read-delay true\nread-delay-duration 100000\n')
        self.start()
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and self.jobs.status()['state'] == 'starting':
            time.sleep(.02)
        self.jobs.cancel()
        status = self.wait()
        self.assertEqual(status['state'], 'cancelled', status)
        self.assertFalse((self.root / 'Document.pdf').exists())
        self.assertFalse(list(self.jobs.root.glob('.monet-scan-pages-*')))


if __name__ == '__main__': unittest.main()
