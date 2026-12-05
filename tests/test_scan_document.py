"""Feeder source validation, PDF page fidelity and atomic failure handling."""
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'linux/share/monet'))
from monet_runtime import scan_document as scan, control_jobs as work, printer_controls

SOURCE_TEXT = """
    --source Flatbed|ADF Front|ADF Duplex [Flatbed]
        Select source.
    --duplex[=(yes|no)] [inactive]
"""
OPTIONS = dict(ok=True, sources=[dict(value='ADF Front', feeder=True)], source='ADF Front', duplex=False, feeder=True)
HAS_QT = importlib.util.find_spec('PySide6') is not None


class Documents(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.jobs = work.Jobs('scan', self.root / 'jobs')
        info = self.root.stat()
        self.request = dict(id='test', operation='document', destination=str(self.root / 'résumé.pdf'), dpi='150',
                            device='test:0', source='ADF Front', duplex=False, pages=2,
                            parentIdentity=[info.st_dev, info.st_ino])

    def backend(self, count=2, returncode=0, corrupt=False, extra_bytes=0):
        def launch(args, **kw):
            from PIL import Image
            for number in range(1, count + 1):
                path = Path(kw['cwd']) / f'page-{number:03d}.png'
                Image.new('RGB', (150, 300) if number == 1 else (300, 150),
                          'red' if number == 1 else 'blue').save(path)
                if corrupt: path.write_bytes(b'bad png')
                if extra_bytes:
                    with path.open('r+b') as stream: stream.truncate(extra_bytes)
            return SimpleNamespace(returncode=returncode, poll=lambda: returncode)
        return launch

    def run_scan(self, launch=None):
        with patch.object(scan, 'capabilities', return_value=OPTIONS), patch.object(scan.subprocess, 'Popen', side_effect=launch or self.backend()):
            return scan.scan(self.request, self.jobs)

    def assert_clean(self):
        self.assertFalse(Path(self.request['destination']).exists())
        self.assertFalse(list(self.root.glob('.monet-scan-*')))
        self.assertFalse(list(self.jobs.root.glob('.monet-scan-pages-*')))

    def test_only_device_reported_sources_and_active_duplex_are_offered(self):
        calls = []
        def run(*args, **kwargs):
            calls.append(args)
            return SOURCE_TEXT if '--source=ADF Front' not in args else SOURCE_TEXT.replace('[inactive]', '[no]')
        result = scan.capabilities('test:0', run=run)
        self.assertEqual([row['value'] for row in result['sources']], ['Flatbed', 'ADF Front', 'ADF Duplex'])
        self.assertFalse(result['duplex'])
        self.assertTrue(scan.capabilities('test:0', 'ADF Front', run)['duplex'])
        with self.assertRaises(work.Problem): scan.capabilities('test:0', 'Injected source', run)
        self.assertFalse(any('--source=Injected source' in args for args in calls))

    def test_unreported_or_inactive_sources_do_not_invent_feeder_support(self):
        for text in ('No options', SOURCE_TEXT.replace('[Flatbed]', '[inactive]')):
            result = scan.capabilities('test:0', run=lambda *a, **k: text)
            self.assertEqual(result['sources'], [])
            self.assertFalse(result['feeder'])

    def test_page_count_format_source_and_duplex_checked_before_start(self):
        with patch.object(printer_controls, 'scanners', return_value=dict(devices=[dict(id='test:0')])), patch.object(scan, 'capabilities', return_value=OPTIONS):
            valid = scan.prepare('test:0', self.root / 'doc.pdf', '150', 'ADF Front', 'off', '2')
            self.assertEqual(valid['pages'], 2)
            for suffix, pages, duplex in [('.png', '2', 'off'), ('.pdf', '51', 'off'), ('.pdf', '0', 'off'),
                                            ('.pdf', '-2', 'off'), ('.pdf', '2', 'on'), ('.txt', '1', 'off')]:
                with self.assertRaises(work.Problem): scan.prepare('test:0', self.root / ('doc' + suffix), '150', 'ADF Front', duplex, pages)
        with patch.object(printer_controls, 'scanners', return_value=dict(devices=[dict(id='test:0')])), patch.object(scan, 'capabilities', return_value=dict(OPTIONS, feeder=False)):
            with self.assertRaises(work.Problem): scan.prepare('test:0', self.root / 'doc.pdf', '150', 'Flatbed', 'off', '2')

    def test_short_feed_jam_and_corrupt_page_publish_nothing(self):
        for launch in (self.backend(count=1), self.backend(returncode=7), self.backend(corrupt=True)):
            with self.subTest(backend=launch):
                with self.assertRaises(work.Problem): self.run_scan(launch)
                self.assert_clean()

    def test_fast_feeder_output_still_obeys_size_limits(self):
        with self.assertRaises(work.Problem): self.run_scan(self.backend(extra_bytes=scan.MAX_PAGE_BYTES + 1))
        self.assert_clean()

    def test_valid_png_checksums_with_broken_pixels_are_rejected(self):
        from PIL import Image
        import struct
        import zlib
        path = self.root / 'broken.png'
        Image.new('RGB', (16, 16), 'red').save(path)
        data = path.read_bytes(); output = data[:8]; offset = 8
        while offset < len(data):
            size = struct.unpack('>I', data[offset:offset+4])[0]
            kind = data[offset+4:offset+8]; body = data[offset+8:offset+8+size]
            offset += size + 12
            if kind == b'IDAT': body = b'not valid compressed pixels'
            output += struct.pack('>I', len(body)) + kind + body + struct.pack('>I', zlib.crc32(kind + body))
        path.write_bytes(output)
        with Image.open(path) as image: image.verify()  # Structure alone passes.
        with self.assertRaises(work.Problem): scan.png_size(path)

    @unittest.skipUnless(HAS_QT, 'native Qt PDF writer')
    def test_preexisting_file_and_destination_replacement_are_preserved(self):
        destination = Path(self.request['destination'])
        destination.write_text('keep')
        with self.assertRaises(FileExistsError): self.run_scan()
        self.assertEqual(destination.read_text(), 'keep')
        destination.unlink()
        self.request['parentIdentity'] = [0, 0]
        with self.assertRaises(work.Problem): self.run_scan()
        self.assert_clean()

    def test_cancel_during_acquisition_publishes_nothing(self):
        self.jobs.cancel()
        with self.assertRaises(work.Problem): self.run_scan()
        self.assert_clean()

    @unittest.skipUnless(HAS_QT, 'native Qt PDF writer')
    def test_cancel_during_pdf_export_publishes_nothing(self):
        original = scan.pdf
        def cancelled(*args):
            self.jobs.cancel()
            original(*args)
        with patch.object(scan, 'pdf', side_effect=cancelled):
            with self.assertRaises(work.Problem): self.run_scan()
        self.assert_clean()

    @unittest.skipUnless(HAS_QT, 'native Qt PDF writer')
    def test_disk_flush_failure_does_not_publish_pdf(self):
        original = os.fsync
        def fail(fd):
            if os.readlink(f'/proc/self/fd/{fd}').endswith('.pdf'):
                raise OSError('Disk full')
            return original(fd)
        with patch.object(scan.os, 'fsync', side_effect=fail):
            with self.assertRaises(OSError): self.run_scan()
        self.assert_clean()

    @unittest.skipUnless(HAS_QT, 'native Qt PDF writer')
    def test_pdf_page_count_dimensions_orientation_and_order(self):
        from PySide6.QtCore import QCoreApplication, QSize
        from PySide6.QtPdf import QPdfDocument
        app = QCoreApplication.instance() or QCoreApplication([])
        result = self.run_scan()
        self.assertEqual(result['pages'], 2)
        document = QPdfDocument()
        self.assertEqual(document.load(result['path']), QPdfDocument.Error.None_)
        self.assertEqual(document.pageCount(), 2)
        self.assertAlmostEqual(document.pagePointSize(0).width(), 72, delta=1)
        self.assertAlmostEqual(document.pagePointSize(0).height(), 144, delta=1)
        self.assertAlmostEqual(document.pagePointSize(1).width(), 144, delta=1)
        for index, color in [(0, 'red'), (1, 'blue')]:
            image = document.render(index, QSize(80, 80))
            center = image.pixelColor(40, 40)
            self.assertGreater(center.red() if color == 'red' else center.blue(), 245)
        document.close()
        self.assertEqual(Path(result['path']).stat().st_mode & 0o777, 0o600)

    def test_abandoned_pages_are_removed_only_from_job_directory(self):
        inside = self.jobs.root / '.monet-scan-pages-stale'; inside.mkdir(); (inside / 'page.png').write_text('partial')
        outside = self.root / '.monet-scan-pages-outside'; outside.mkdir(); (outside / 'keep').write_text('keep')
        self.jobs.update(state='running', stagingDirectory=str(inside))
        self.assertEqual(self.jobs.status()['state'], 'interrupted')
        self.assertFalse(inside.exists())
        self.jobs.cleanup_pages(str(outside))
        self.assertTrue((outside / 'keep').exists())


if __name__ == '__main__': unittest.main()
