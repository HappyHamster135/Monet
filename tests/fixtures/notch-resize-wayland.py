#!/usr/bin/env python3
"""Exercise the real notch popup and record its rendered resize geometry in KWin."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.test import private_session, private_plasmashell, stop


def run(output, width=464, scale=1, motion=True, capture=False):
    output.mkdir(parents=True, exist_ok=True)
    installed = Path.home()/'.local/share/plasma/plasmoids/org.monet.notch'
    with private_session() as env:
        env.update(KWIN_COMPOSE='O2', LIBGL_ALWAYS_SOFTWARE='1', LP_NUM_THREADS='2',
                   QSG_RHI_BACKEND='opengl', QT_FORCE_STDERR_LOGGING='1')
        env.pop('QT_QUICK_BACKEND', None)
        processes = []
        logpath = output / 'session.log'
        with logpath.open('w') as log:
            def launch(args):
                process = subprocess.Popen(args, env=env, stdout=log, stderr=log, start_new_session=True)
                processes.append(process)
                return process

            def until(check, message, timeout=20):
                end = time.monotonic() + timeout
                while time.monotonic() < end:
                    if check():
                        return
                    time.sleep(.1)
                raise AssertionError(message + '\n' + logpath.read_text()[-4000:])

            try:
                if installed.is_dir():
                    shutil.copytree(installed, Path(env['XDG_DATA_HOME'])/'plasma/plasmoids/org.monet.notch',
                                    ignore=shutil.ignore_patterns('*.qmlc','*.jsc','__pycache__'))
                # The production installer stages source plus the installed shared components.
                stage = ('import runpy; m=runpy.run_path(' + repr(str(ROOT/'tools/install-desktop-preview.py'))
                         + ',run_name="fixture"); m["apply"](m["notch_plan"]())')
                subprocess.run([sys.executable, '-c', stage], env=env, check=True, stdout=log, stderr=log, timeout=30)
                data = Path(env['XDG_DATA_HOME'])
                helper = data/'monet-desktop-preview/notch/utilities/player.py'
                helper.write_text('''import json,sys
selection=json.loads(bytes.fromhex(sys.argv[1]))
result={key:selection[key] for key in ('service','trackId')}
result['owner']=':1.fixture'
if selection['detail']=='lyrics':
 result['lyrics']={'timed':[{'at':i*1000,'text':'Synthetic lyric line '+str(i+1)} for i in range(60)],'text':''}
else:
 result.update(queueReadOnly=True,queue=[{'id':'/queue/'+str(i),'title':'Upcoming song '+str(i+1),'artist':'Test artist','art':''} for i in range(20)])
print(json.dumps(result))
''')
                package = data/'plasma/plasmoids/org.monet.notch'
                main = package/'contents/ui/NotchView.qml'
                source = main.read_text()
                # Instrument only the disposable copy; no probes ship to the user's desktop.
                probe = '''
    property var resizeFrames: []
    property int resizeStep: -1
    property bool resizeDone: false
    property double resizeStart: 0
    property var resizeCaptures: ({})
    Loader {
        id: copiedHistoryProbe
        source: "CopiedCaptures.qml"
        visible: false; width: 300; height: 80
    }
    function resizeSample(settled) {
        return {step:resizeStep,route:currentRoute,settled:settled,
            t:Date.now()-resizeStart,nativeHeight:popup.height,nativeY:popup.y,
            height:pages.height,visual:pages.visualHeight,wanted:pages.wantedHeight,
            reveal:pages.revealProgress,content:skin.height,body:body.height,
            outline:pageSurface.height,radius:pageSurface.bottomRadius,
            visible:body.item?.visible,power:power.active,bodyView:body.item?.view,bodySource:body.item?.service,bodyParent:body.parent?.height,lyrics:body.item?.lines?.length||0,queue:body.item?.details?.queue?.length||0,
            sectionKeys:root.sections.map(row=>row.key),shortcutCount:shortcuts.catalog.length,copiedHistoryReady:!!copiedHistoryProbe.item?.history}
    }
    property var resizeSteps: [
        ["music",700], ["lyrics",500], ["queue",500], ["music",500],
        ["queue",500], ["music",500], ["lyrics",70], ["music",70],
        ["queue",500], ["music",500], ["lyrics",500], ["music",500]]
    Timer {
        id: resizeProbe; interval: 3500; running: true
        onTriggered: {
            root.pinned = true
            if (root.resizeStep >= 0) root.resizeFrames.push(root.resizeSample(true))
            root.resizeStep++
            if (root.resizeStep === root.resizeSteps.length) {
                root.resizeDone = true
                console.warn("MONET_RESIZE_RESULT " + JSON.stringify(root.resizeFrames))
                return
            }
            const step = root.resizeSteps[root.resizeStep]
            root.resizeStart = Date.now()
            root.displayRoute(step[0], step[0] === "music")
            root.islandOpen = true
            interval = step[1]
            restart()
        }
    }
    Connections {
        target: popup
        function onFrameSwapped() {
            if (root.resizeStep < 0 || root.resizeDone) return
            root.resizeFrames.push(root.resizeSample(false))
            if (CAPTURE && [1,3].includes(root.resizeStep) && pages.visualHeight > 275 && pages.visualHeight < 300
                    && !root.resizeCaptures[root.resizeStep]) {
                const step=root.resizeStep
                root.resizeCaptures[step]=true
                pages.grabToImage(image => image.saveToFile(OUTPUT + "/mid-"+step+".png"))
            }
        }
    }
    FrameAnimation { running: root.resizeStep >= 0 && !root.resizeDone }
'''
                probe = probe.replace('CAPTURE', str(capture).lower()).replace('OUTPUT', json.dumps(str(output)))
                source = source.replace('    id: root\n', '    id: root\n' + probe, 1)
                main.write_text(source)
                look = data/'plasma/look-and-feel/org.monet.fixture.desktop'
                (look/'contents/layouts').mkdir(parents=True)
                (look/'metadata.json').write_text(json.dumps({'KPackageStructure':'Plasma/LookAndFeel',
                    'KPlugin':{'Id':'org.monet.fixture.desktop','Name':'Resize fixture','Version':'1.0','License':'MIT'}}))
                (look/'contents/layouts/org.kde.plasma.desktop-layout.js').write_text(
                    'var p=new Panel;p.location="top";p.height=25;p.lengthMode="fit";p.alignment="center";p.floating=false;'
                    'var w=p.addWidget("org.monet.notch");w.currentConfigGroup=["General"];'
                    f'w.writeConfig("expandedWidth",{width});'
                    'w.writeConfig("pageOrder","clipboard,music,lyrics,queue,tool-snippets,captures");w.reloadConfig();' )
                Path(env['XDG_CONFIG_HOME'],'kdeglobals').write_text(
                    '[KDE]\nLookAndFeelPackage=org.monet.fixture.desktop\n'
                    f'AnimationDurationFactor={1 if motion else 0}\n')
                compositor = Path(env['HOME'])/'kwin_wayland'
                shutil.copyfile(shutil.which('kwin_wayland'), compositor)
                compositor.chmod(0o700)
                launch([str(compositor),'--virtual','--width','1280','--height','900',
                    '--no-lockscreen','--no-global-shortcuts','--no-kactivities','--socket','monet-resize'])
                until(lambda: Path(env['XDG_RUNTIME_DIR'],'monet-resize').exists(), 'Private KWin failed')
                env.update(QT_QPA_PLATFORM='wayland', WAYLAND_DISPLAY='monet-resize')
                if scale != 1:
                    outputs = json.loads(subprocess.check_output(['kscreen-doctor','-j'],env=env,text=True,timeout=10))['outputs']
                    subprocess.run(['kscreen-doctor',f'output.{outputs[0]["name"]}.scale.{scale}'],
                                   env=env,check=True,stdout=log,stderr=log,timeout=10)
                launch(['/usr/libexec/kactivitymanagerd'])
                launch([sys.executable, str(ROOT/'tests/fixtures/media-keys-wayland.py'), '--player', 'Music'])
                launch([private_plasmashell(env),'--no-respawn'])
                until(lambda: 'MONET_RESIZE_RESULT ' in logpath.read_text(), 'Resize probe failed', 30)
                line = next(line.split('MONET_RESIZE_RESULT ',1)[1] for line in logpath.read_text().splitlines()
                            if 'MONET_RESIZE_RESULT ' in line)
                frames = json.loads(line)
                (output/'frames.json').write_text(json.dumps(frames, indent=2))
                summary = []
                for step in sorted(set(frame['step'] for frame in frames)):
                    part = [frame for frame in frames if frame['step']==step and frame['reveal']==1 and not frame['settled']]
                    if not part:
                        continue
                    summary.append(dict(step=step, route=part[0]['route'], frames=len(part),
                        max_content_error=max(abs(f['content']-f['visual']) for f in part),
                        max_native_error=max(abs(f['nativeHeight']-f['visual']) for f in part),
                        max_frame_gap=max([b['t']-a['t'] for a,b in zip(part,part[1:])] or [0])))
                (output/'summary.json').write_text(json.dumps(summary,indent=2))
                settled = [frame for frame in frames if frame['settled']]
                assert len(settled)==12, settled
                for frame in frames:
                    assert abs(frame['content']-frame['visual'])<=.51, ('Content jumped ahead of outline',frame)
                    assert frame['outline']==frame['content'], ('Outline and layout differ',frame)
                    assert frame['nativeHeight']>=frame['content'], ('Window clips content',frame)
                    assert frame['radius']==22, ('Corners stretch during resize',frame)
                for frame in settled:
                    assert frame['sectionKeys'] == ['clipboard','music','lyrics','queue','tool-snippets','captures'], frame
                    assert frame['shortcutCount'] > 70, ('Missing full shortcut catalog',frame)
                    assert frame['copiedHistoryReady'], ('Copied images history failed to load',frame)
                    if frame['step'] not in (6,7):
                        assert frame['height']==frame['wanted']==frame['content'], ('Did not settle',frame)
                    if frame['route']=='lyrics':
                        assert frame['lyrics']==60, ('Missing loaded lyrics',frame)
                    elif frame['route']=='queue':
                        assert frame['queue']==20, ('Missing loaded queue',frame)
                if motion and width>=402:
                    reversal = [f for f in frames if f['step']==7]
                    assert all(f['nativeHeight']==316 for f in reversal), ('Buffer shrank mid-reversal',reversal)
                    for step in (1,3,4,5,9,10,11):
                        part=[f for f in frames if f['step']==step and not f['settled']]
                        assert len(set(round(f['visual']) for f in part))>=5, ('Animation skipped frames',step,part)
                        # Catch a per-frame native resize halving the Wayland animation rate.
                        assert next(f['t'] for f in part if abs(f['visual']-f['wanted'])<1)<300, (step,part)
                print(json.dumps(summary,indent=2))
            finally:
                for process in reversed(processes):
                    stop(process)


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('--width',type=int,default=464)
    parser.add_argument('--scale',type=float,default=1)
    parser.add_argument('--no-motion',action='store_true')
    parser.add_argument('--capture',action='store_true')
    args=parser.parse_args()
    run(args.output.resolve(),args.width,args.scale,not args.no_motion,args.capture)
