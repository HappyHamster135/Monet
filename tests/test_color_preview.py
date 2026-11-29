"""A native color-preview bundle must never load against a changed runtime."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('color_preview_runtime', ROOT / 'image/color-preview/runtime.py')
runtime = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)


class NativeBundle(unittest.TestCase):
    def test_runtime_binary_and_source_changes_reject_bundle(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            for name in runtime.FILES:
                p = folder / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(b'fixture module')
            for name in runtime.SOURCES:
                p = folder / 'source' / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(b'fixture source')
            manifest = {'dependencies': {'/usr/bin/kwin_wayland': 'matching-runtime'},
                        'files': {n: runtime.digest(folder/n) for n in runtime.FILES},
                        'sources': {n: runtime.digest(folder/'source'/n) for n in runtime.SOURCES}}
            (folder/'runtime.json').write_text(json.dumps(manifest))
            original = runtime.digest
            def digest(path):
                return 'matching-runtime' if str(path) == '/usr/bin/kwin_wayland' else original(path)
            with patch.object(runtime, 'digest', side_effect=digest):
                runtime.verify(folder)
                module = folder/runtime.FILES[0]
                module.write_bytes(b'changed binary')
                with self.assertRaisesRegex(ValueError, 'Changed color preview module'):
                    runtime.verify(folder)
                module.write_bytes(b'fixture module')
                source = folder/'source'/runtime.SOURCES[0]
                source.write_bytes(b'changed source')
                with self.assertRaisesRegex(ValueError, 'Changed color preview source'):
                    runtime.verify(folder)
                source.write_bytes(b'fixture source')
            with patch.object(runtime, 'digest', return_value='new-runtime'):
                with self.assertRaisesRegex(ValueError, 'Desktop runtime changed'):
                    runtime.verify(folder)


if __name__ == '__main__':
    unittest.main()
