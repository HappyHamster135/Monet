#!/usr/bin/env python3
"""Exercise actual notch editing on an isolated real Plasma/Wayland desktop."""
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
                # Assemble the installed package in this private home. CI has KDE,
                # not an installed Monet image, and host overrides must not affect
                # which revision this integration test actually exercises.
                system_share = Path(env['HOME'])/'system-share'
                source_share = ROOT/'linux/share'
                for name in ('utilities','panel','widgets','monet_runtime'):
                    shutil.copytree(source_share/'monet'/name,system_share/'monet'/name,
                                    ignore=shutil.ignore_patterns('*.qmlc','*.jsc','__pycache__'))
                package = system_share/'plasma/plasmoids/org.monet.notch'
                shutil.copytree(source_share/'plasma/plasmoids/org.monet.notch',package)
                ui = package/'contents/ui'
                shared = 'PanelInk.qml LayoutGuard.qml LayoutMath.js NoteLogic.js PanelFit.qml ClockFormat.qml TaskManagerAction.qml GlassSettings.qml SessionActivity.qml GraphicsPolicy.qml LaunchController.qml LaunchFeedback.qml FolderOpenController.qml ScrollInput.qml Month.qml DayNotes.qml NoteStore.qml NotesPopup.qml'.split()
                for name in shared:
                    shutil.copyfile(source_share/'monet/widgets'/name,ui/name)
                for name in ('MixerModel.qml','VolumeMixer.qml'):
                    shutil.copyfile(source_share/'monet/settings-app'/name,ui/name)
                shutil.copyfile(source_share/'monet/panel/ResizeGrip.qml',ui/'ResizeGrip.qml')
                # Use the production preview installer over that baseline.
                stage = ('import runpy; m=runpy.run_path(' + repr(str(ROOT/'tools/install-desktop-preview.py'))
                         + ',run_name="fixture"); from pathlib import Path; m["apply"](m["notch_plan"](Path('
                         + repr(str(system_share)) + ')))')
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
                probe = """
    // A test-only config trigger prepares a pinned page before entering edit mode.
    Connections {
        target: root.configuration
        function onWideChanged() {
            if(root.configuration.wide) { navigation.openTab("music"); root.islandOpen=true; root.pinned=true }
            else { root.pinned=false; root.islandOpen=false; root.overview=true; root.utilityPage="" }
        }
    }
    function testGrip() {
        const todo=[pages]
        while(todo.length) { const i=todo.pop(); if(i.objectName === "notchResizeRight") { const p=i.mapToGlobal(i.width/2,i.height/2); return [p.x,p.y] }
            for(const c of i.children) todo.push(c) }
        return null
    }
    property string captured: ""
    Timer { interval: 500; repeat: true; running: root.editPreview
        onTriggered: {
            const key=livePreview.mode+"-"+root.currentRoute+"-"+root.configuration.companionColor+"-"+root.configuration.companionSide
            if(root.captured===key || !root.editCompanion && !root.previewReady) return
            root.captured=key
            const item=root.editCompanion ? root.compactRepresentationItem : pages
            item.grabToImage(result=>result.saveToFile(OUTPUT+"/"+key+".png"))
        }
    }
    Timer { interval: 200; repeat: true; running: !root.embedded
        onTriggered: console.warn("MONET_LIVE_STATE "+JSON.stringify({id:root.widgetId,route:root.currentRoute,
           editing:root.editPreview,mode:livePreview.mode,width:pages.visualWidth,savedWidth:root.configuration.expandedWidth,
           ready:root.previewReady,sections:root.sections.map(s=>s.key),
           closedClock:root.configuration.closedClock,headerClock:root.configuration.headerClock,
           clockText:root.clockText,restWidth:root.restWidth,
           grip:root.editLayout ? testGrip() : null,
           buddyShowing:!!root.compactRepresentationItem?.companion?.showing,
           buddyStyle:root.compactRepresentationItem?.companion?.styleName,
           buddyShape:root.compactRepresentationItem?.companion?.shapeName,
           buddyColor:root.compactRepresentationItem?.companion?.paletteName,
           buddySide:root.compactRepresentationItem?.companion?.side,
           active:livePreview.active,opened:root.islandOpen,pinned:root.pinned,allowed:livePreview.allowed,
           timerMinutes:root.configuration.timerMinutes,deadline:root.configuration.deadline,
           height:pages.height,wanted:pages.wantedHeight,native:!!power.nativeState,lock:power.nativeState?.lockKnown})) }
"""
                source = source.replace('    id: root\n', '    id: root\n' + probe.replace("OUTPUT",json.dumps(str(output))), 1)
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
                launch([str(compositor),'--virtual','--width',str(round(1280*scale)),'--height',str(round(900*scale)),
                    '--no-lockscreen','--no-global-shortcuts','--no-kactivities','--socket','monet-resize'])
                until(lambda: Path(env['XDG_RUNTIME_DIR'],'monet-resize').exists(), 'Private KWin failed')
                env.update(QT_QPA_PLATFORM='wayland', WAYLAND_DISPLAY='monet-resize')
                if scale != 1:
                    outputs = json.loads(subprocess.check_output(['kscreen-doctor','-j'],env=env,text=True,timeout=10))['outputs']
                    subprocess.run(['kscreen-doctor',f'output.{outputs[0]["name"]}.scale.{scale}'],
                                   env=env,check=True,stdout=log,stderr=log,timeout=10)
                launch([sys.executable,str(ROOT/'tests/passwords_bus_fixture.py')])
                launch(['/usr/libexec/kactivitymanagerd'])
                launch([sys.executable, str(ROOT/'tests/fixtures/media-keys-wayland.py'), '--player', 'Music'])
                launch([private_plasmashell(env),'--no-respawn'])
                until(lambda: 'MONET_LIVE_STATE ' in logpath.read_text(), 'Notch did not load', 30)
                state=lambda: json.loads([line.split('MONET_LIVE_STATE ',1)[1] for line in logpath.read_text().splitlines() if 'MONET_LIVE_STATE ' in line][-1])
                widget=int(state()['id'])
                launcher=Path(env['HOME'])/'.local/libexec/monet-desktop-preview/monet-notch-utilities'
                launch([str(launcher),'--pad-service'])
                until(lambda:subprocess.run(['busctl','--user','introspect','org.monet.Utilities','/NotchPreview'],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0,'Preview service did not start')
                subprocess.run(['busctl','--user','call','org.mpris.MediaPlayer2.Music','/org/mpris/MediaPlayer2','org.mpris.MediaPlayer2.Player','Play'],env=env,check=True,stdout=log,stderr=log)
                client=launch([sys.executable,str(ROOT/'tests/fixtures/notch-live-client.py'),str(widget),str(output)])
                until(lambda: client.poll() is not None, 'Live client stalled', 150)
                assert client.returncode == 0,logpath.read_text()[-8000:]
                until(lambda: not state()['active'] and not state()['opened'], 'Preview affected the desktop notch', 10)
                states=[json.loads(line.split('MONET_LIVE_STATE ',1)[1]) for line in logpath.read_text().splitlines() if 'MONET_LIVE_STATE ' in line]
                assert any(state['editing'] and state['opened'] for state in states), 'Desktop edit mode did not open'
                assert state()['route']=='sections', 'Desktop route was not restored'
                failures=[line for line in logpath.read_text().splitlines() if any(word in line for word in ('TypeError:','ReferenceError:','Binding loop','Cannot assign','is not a type','is not available','is unavailable','is not an Item','Cannot create new component'))]
                assert not failures,failures
                (output/'restored.json').write_text(json.dumps(state(),indent=2))
                print((output/'client.json').read_text())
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
