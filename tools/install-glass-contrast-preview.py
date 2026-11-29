#!/usr/bin/python3
"""Install or inspect the reversible adaptive-glass trial for this account."""
import argparse,importlib.util,json,runpy
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def plan(bundle,system_share=Path('/usr/share')):
    runtime=runpy.run_path(str(ROOT/'image/glass-contrast/runtime.py'))
    runtime['verify'](bundle)
    desktop=runpy.run_path(str(ROOT/'tools/install-desktop-preview.py'))
    files=desktop['editor_plan'](system_share)
    files.update(desktop['panel_editor_preview_plan'](desktop['PRIVATE']/'editor/monet/panel/native'))
    destination=desktop['PRIVATE']/'editor/monet/contrast'
    for name in (*runtime['FILES'],'client/qmldir','loader/qmldir','runtime.json'):
        files[destination/name]=((bundle/name).read_bytes(),0o755 if name.endswith('.so') else 0o644)
    files[destination/'runtime.py']=((ROOT/'image/glass-contrast/runtime.py').read_bytes(),0o755)
    for source in (ROOT/'image/glass-contrast').rglob('*'):
        if source.is_file() and '__pycache__' not in source.parts:
            files[destination/'source'/source.relative_to(ROOT/'image/glass-contrast')]=(source.read_bytes(),0o644)
    files[destination/'source/LICENSE']=((ROOT/'LICENSE').read_bytes(),0o644)
    revision=runtime['digest'](bundle/runtime['FILES'][0])[:16]
    # Qt keeps native plugins mapped. Give each effect build a distinct path
    # so a live reload cannot silently reuse the previous library.
    files[destination/'revisions'/revision/runtime['FILES'][0]]=((bundle/runtime['FILES'][0]).read_bytes(),0o755)
    loader='import QtQuick\nimport ".." as Native\nItem { Native.ContrastLoader { pluginRoot: Qt.resolvedUrl("../../revisions/'+revision+'/") } }\n'
    files[destination/'loader'/revision/'main.qml']=(loader.encode(),0o644)
    for name in ('clock','weather'):
        package=Path('plasma/plasmoids/org.monet.'+name)
        existing=desktop['DATA']/package
        if not (existing/'metadata.json').exists():existing=system_share/package
        for source in existing.rglob('*'):
            if source.is_file() and source.suffix not in ('.qmlc','.jsc'):
                files[desktop['DATA']/package/source.relative_to(existing)]=(source.read_bytes(),0o644)
        source=ROOT/'linux/share'/package/'contents/ui/main.qml'
        data=source.read_text().replace('@DATADIR@','/usr/share').replace('@LIBEXECDIR@','/usr/libexec').replace('@BINDIR@','/usr/bin')
        files[desktop['DATA']/package/'contents/ui/main.qml']=(data.encode(),0o644)
        ink=(ROOT/'linux/share/monet/widgets/PanelInk.qml').read_text().replace('@DATADIR@',str(desktop['PRIVATE']/'editor'))
        files[desktop['DATA']/package/'contents/ui/PanelInk.qml']=(ink.encode(),0o644)
    from gi.repository import GLib
    entry=GLib.KeyFile()
    for key,value in (('Type','Application'),('Name','Monet adaptive glass'),('Exec','/usr/bin/python3 "'+str(destination/'runtime.py')+'" start'),('OnlyShowIn','KDE;'),('NoDisplay','true')):entry.set_string('Desktop Entry',key,value)
    files[desktop['CONFIG']/'autostart/monet-adaptive-glass-preview.desktop']=(entry.to_data()[0].encode(),0o644)
    return files
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--bundle',type=Path,required=True);parser.add_argument('--apply',action='store_true');args=parser.parse_args()
    files=plan(args.bundle.resolve())
    if args.apply:runpy.run_path(str(ROOT/'tools/install-desktop-preview.py'))['apply'](files)
    else:print(json.dumps({'files':len(files),'feature':'Adaptive contrast on clear and frosted taskbars'},indent=2))
