#!/usr/bin/python3
"""Install the native color preview for this account, with an undo receipt."""
import argparse
import json
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def plan(bundle):
    runtime = runpy.run_path(str(ROOT / 'image/color-preview/runtime.py'))
    runtime['verify'](bundle)
    desktop = runpy.run_path(str(ROOT / 'tools/install-desktop-preview.py'))
    destination = desktop['DATA'] / 'monet-color-preview'
    files = {}
    for name in (*runtime['FILES'], 'loader/qmldir', 'runtime.json'):
        files[destination / name] = ((bundle / name).read_bytes(), 0o755 if name.endswith('.so') else 0o644)
    files[destination / 'runtime.py'] = ((ROOT / 'image/color-preview/runtime.py').read_bytes(), 0o755)
    for name in runtime['SOURCES']:
        files[destination / 'source' / name] = ((ROOT / 'image/color-preview' / name).read_bytes(), 0o644)
    files[destination / 'source/LICENSE'] = ((ROOT / 'LICENSE').read_bytes(), 0o644)
    revision = runtime['digest'](bundle / runtime['FILES'][0])[:16]
    files[destination / 'revisions' / revision / runtime['FILES'][0]] = ((bundle / runtime['FILES'][0]).read_bytes(), 0o755)
    loader = ('import QtQuick\nimport ".." as Native\nItem { Native.ColorPreviewLoader { '
              'pluginRoot: Qt.resolvedUrl("../../revisions/' + revision + '/") } }\n')
    files[destination / 'loader' / revision / 'main.qml'] = (loader.encode(), 0o644)
    from gi.repository import GLib
    entry = GLib.KeyFile()
    for key, value in (('Type', 'Application'), ('Name', 'Monet color preview'),
                       ('Exec', '/usr/bin/python3 "' + str(destination / 'runtime.py') + '" start'),
                       ('OnlyShowIn', 'KDE;'), ('NoDisplay', 'true')):
        entry.set_string('Desktop Entry', key, value)
    files[desktop['CONFIG'] / 'autostart/monet-color-preview.desktop'] = (entry.to_data()[0].encode(), 0o644)
    return files


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle', type=Path, required=True)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    files = plan(args.bundle.resolve())
    if args.apply:
        runpy.run_path(str(ROOT / 'tools/install-desktop-preview.py'))['apply'](files)
    else:
        print(json.dumps({'files': len(files), 'feature': 'Live color swatch and HEX while picking'}))
