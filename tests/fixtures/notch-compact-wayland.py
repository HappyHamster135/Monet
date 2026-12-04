#!/usr/bin/env python3
"""Click the compact controls through a real Plasma panel and Wayland pointer."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.test import private_session, private_plasmashell, stop
from tests.notch_fixture import system_share
from wayland_pointer import Pointer


def overlap_client(click_log):
    from PySide6.QtWidgets import QApplication, QWidget
    app = QApplication([])
    app.setDesktopFileName('org.monet.NotchOverlapFixture')
    class Client(QWidget):
        def mousePressEvent(self, event):
            with click_log.open('a') as log:
                log.write(json.dumps(dict(x=event.globalPosition().x(),y=event.globalPosition().y()))+'\n')
            super().mousePressEvent(event)
    window=Client();window.setWindowTitle('Notch overlap fixture');window.showMaximized()
    return app.exec()


def run(output, scale, installed=False, height=25, hover=False, overlap=False, quick=False, edge=False, steady=False):
    output.mkdir(parents=True, exist_ok=True)
    with private_session() as env:
        env.update(KWIN_COMPOSE='O2', LIBGL_ALWAYS_SOFTWARE='1', LP_NUM_THREADS='2',
                   QSG_RHI_BACKEND='opengl', QT_FORCE_STDERR_LOGGING='1',
                   MONET_KEEP_AWAKE_PRIVATE_BUS='1', XDG_SESSION_ID='notch-panel-test')
        env.pop('QT_QUICK_BACKEND', None)
        # Exercise Plasma's own desktop controls instead of the offscreen suite's Basic style.
        env.pop('QT_QUICK_CONTROLS_STYLE', None)
        env.pop('QT_QPA_PLATFORMTHEME', None)
        processes = []
        logpath = output / 'session.log'
        with logpath.open('w') as log:
            def launch(args):
                p = subprocess.Popen(args, env=env, stdout=log, stderr=log, start_new_session=True)
                processes.append(p)
                return p

            def until(check, why, timeout=15):
                end = time.monotonic() + timeout
                while time.monotonic() < end:
                    if check(): return
                    time.sleep(.05)
                raise AssertionError(why + '\n' + logpath.read_text()[-6000:])

            def state():
                rows = [line.split('MONET_COMPACT ', 1)[1] for line in logpath.read_text().splitlines() if 'MONET_COMPACT ' in line]
                return json.loads(rows[-1]) if rows else {}

            def bus(*args):
                return subprocess.check_output(['busctl', '--user', *args], env=env, text=True, timeout=5).strip()

            def window_state():
                script='reply(workspace.stackingOrder.filter(w=>!w.deleted).map(w=>({title:w.caption,dock:w.dock,hidden:w.hidden,rect:rect(w.frameGeometry),client:rect(w.clientGeometry)})))'
                return json.loads(subprocess.check_output([sys.executable,'-c','import json;from tests.test_resume import r;print(json.dumps(r.kwin_script('+repr(script)+')))'],cwd=ROOT,env=env,text=True,timeout=10))

            try:
                share = Path('/usr/share') if installed else system_share(Path(env['HOME']) / 'system-share')
                stage = ('import runpy; from pathlib import Path; m=runpy.run_path('
                         + repr(str(ROOT/'tools/install-desktop-preview.py'))
                         + ',run_name="fixture");m["apply"](m["notch_plan"](Path('+repr(str(share))+')))')
                subprocess.run([sys.executable, '-c', stage], env=env, check=True, stdout=log, stderr=log, timeout=30)
                data = Path(env['XDG_DATA_HOME'])
                if installed:
                    package=data/'plasma/plasmoids/org.monet.notch'
                    shutil.rmtree(package)
                    shutil.copytree('/usr/share/plasma/plasmoids/org.monet.notch',package)
                # Instrument the unchanged applet entry, keeping the actual
                # NotchView and control bytecode intact in packaged-image tests.
                main = data/'plasma/plasmoids/org.monet.notch/contents/ui/main.qml'
                probe = '''
    function compactState() {
        const todo=[scene.compactRepresentationItem], controls={}
        while(todo.length) {
            const item=todo.pop()
            if(!item)continue
            if(item.objectName && item.objectName.startsWith("notchCompact")) {
                const p=item.mapToGlobal(item.width/2,item.height/2), ancestors=[]
                let a=item
                while(a) { const g=a.mapToGlobal(0,0);ancestors.push({name:a.objectName,type:String(a),x:g.x,y:g.y,w:a.width,h:a.height,clip:a.clip});a=a.parent }
                controls[item.objectName]={x:p.x,y:p.y,w:item.width,h:item.height,visible:item.visible,enabled:item.enabled,checked:!!item.checked,ancestors:ancestors}
            }
            for(const child of item.children)todo.push(child)
        }
        return {controls:controls,playing:scene.playing,opened:scene.islandOpen,route:scene.currentRoute,
                editing:scene.editing,preview:scene.editPreview,ownEdge:scene.ownEdge,awake:!!controls.notchCompactAwake?.checked,title:scene.media?.track}
    }
    property string lastOpeningGeometry: ""
    Timer { interval:8;repeat:true;running:true
        onTriggered: {
            const pill=scene.compactRepresentationItem, face=pill?.background?.children[0], pages=scene.panelSurface
            if (!face) return
            const next=JSON.stringify({pressed:pill.down,opened:scene.islandOpen,restWidth:scene.restWidth,
                faceWidth:face.width*face.scale,faceHeight:face.height*face.scale,
                progress:pages.revealProgress,drawnWidth:pages.drawnWidth,finalWidth:pages.visualWidth})
            if(next!==applet.lastOpeningGeometry) {applet.lastOpeningGeometry=next;console.warn("MONET_OPEN_GEOMETRY "+next)}
        }
    }
    property string lastCompactState: ""
    Timer { interval:100;repeat:true;running:true
        onTriggered: {
            const next=JSON.stringify(applet.compactState())
            if(next!==applet.lastCompactState) {applet.lastCompactState=next;console.warn("MONET_COMPACT "+next)}
        }
    }
'''
                main.write_text(main.read_text().replace('    id: applet\n', '    id: applet\n'+probe, 1))
                main.with_suffix('.qmlc').unlink(missing_ok=True)
                look=data/'plasma/look-and-feel/org.monet.fixture.desktop'
                (look/'contents/layouts').mkdir(parents=True)
                (look/'metadata.json').write_text(json.dumps({'KPackageStructure':'Plasma/LookAndFeel','KPlugin':{'Id':'org.monet.fixture.desktop','Name':'Compact panel test','Version':'1','License':'MIT'}}))
                (look/'contents/layouts/org.kde.plasma.desktop-layout.js').write_text(
                    f'var p=new Panel;p.location="top";p.height={height};p.lengthMode="fit";p.alignment="center";p.floating=false;'
                    'var w=p.addWidget("org.monet.notch");w.currentConfigGroup=["General"];'
                    f'w.writeConfig("hoverControls",{str(hover).lower()});w.writeConfig("alerts",false);w.writeConfig("previews",false);'
                    'w.writeConfig("notificationBadge",false);w.writeConfig("awake",true);'
                    'w.writeConfig("closedClock",true);w.writeConfig("levels",true);w.reloadConfig();')
                Path(env['XDG_CONFIG_HOME'],'kdeglobals').write_text('[KDE]\nLookAndFeelPackage=org.monet.fixture.desktop\nAnimationDurationFactor=1\n[General]\nfont=Inter,12,-1,5,400,0,0,0,0,0,0,0,0,0,0,1\n')
                Path(env['XDG_CONFIG_HOME'],'plasmarc').write_text('[Theme]\nname=monet\n')
                if overlap:
                    config_dir=Path(env['XDG_CONFIG_HOME'])
                    (config_dir/'kwinrc').write_text('[MouseBindings]\nCommandWindow1=Activate, raise and pass click\n'
                        '[Plugins]\nmonet-titlesEnabled=true\n'
                        '[org.kde.kdecoration2]\nlibrary=org.kde.kwin.aurorae\ntheme=__aurorae__svg__MonetBare\n')
                    shutil.copytree(ROOT/'linux/share/aurorae/themes/MonetBare',data/'aurorae/themes/MonetBare')
                    titles=data/'kwin/scripts/monet-titles'
                    shutil.copytree('/usr/share/kwin/scripts/monet-titles' if installed else ROOT/'linux/share/kwin/scripts/monet-titles',titles)
                    if not installed:
                        qml=titles/'contents/ui/TitleBar.qml';qml.write_text(qml.read_text().replace('@DATADIR@',str(ROOT/'linux/share')))
                services=Path(env['HOME'])/'services';services.mkdir()
                (services/'org.monet.KeepAwake.service').write_text('[D-BUS Service]\nName=org.monet.KeepAwake\nExec='+str(ROOT/'linux/libexec/monet-keep-awake')+'\n')
                config=Path(env['HOME']).parent/'bus.conf'
                config.write_text(config.read_text().replace('</busconfig>','<servicedir>'+str(services)+'</servicedir></busconfig>'))
                bus('call','org.freedesktop.DBus','/org/freedesktop/DBus','org.freedesktop.DBus','ReloadConfig')
                compositor=Path(env['HOME'])/'kwin_wayland';shutil.copyfile(shutil.which('kwin_wayland'),compositor);compositor.chmod(0o700)
                launch([str(compositor),'--virtual','--width',str(round(1280*scale)),'--height',str(round(900*scale)),
                        '--no-lockscreen','--no-global-shortcuts','--no-kactivities','--socket','monet-compact'])
                until(lambda:Path(env['XDG_RUNTIME_DIR'],'monet-compact').exists(),'KWin did not start')
                env.update(QT_QPA_PLATFORM='wayland',WAYLAND_DISPLAY='monet-compact')
                if scale!=1:
                    outputs=json.loads(subprocess.check_output(['kscreen-doctor','-j'],env=env,text=True))['outputs']
                    subprocess.run(['kscreen-doctor',f'output.{outputs[0]["name"]}.scale.{scale}'],env=env,check=True,stdout=log,stderr=log)
                launch([sys.executable,str(ROOT/'tests/fixtures/keep-awake-native.py'),'fake'])
                launch(['/usr/libexec/kactivitymanagerd'])
                launch([sys.executable,str(ROOT/'tests/fixtures/media-keys-wayland.py'),'--player','Music'])
                if os.environ.get('MONET_NOTCH_WAYLAND_DEBUG'):
                    env['WAYLAND_DEBUG']='client'
                launch([private_plasmashell(env),'--no-respawn'])
                until(lambda:state().get('controls',{}).get('notchCompactPlay',{}).get('enabled'),'Notch did not load',30)
                assert state()['ownEdge'] and not state()['editing'],state()
                if overlap:
                    launch([sys.executable,__file__,'--client',str(output/'behind-clicks.jsonl')])
                    until(lambda:any(w['title']=='Notch overlap fixture' for w in window_state()),'Background window did not map')
                    time.sleep(.5)
                    (output/'windows-before.json').write_text(json.dumps(window_state(),indent=2)+'\n')
                events=Path(env['HOME'])/'events'
                calls=lambda:events.read_text().splitlines() if events.exists() else []
                pointer=Pointer(Path(env['XDG_RUNTIME_DIR'])/'monet-compact',version=4)
                if steady:
                    before=state()['controls']['notchCompactNext']
                    pointer.point(before['x'],before['y']);time.sleep(.3)
                    bus('call','org.mpris.MediaPlayer2.Music','/org/mpris/MediaPlayer2','org.monet.TestPlayer','SetTitle','s','A much longer track title arrives while reaching for the next button')
                    until(lambda:state().get('title','').startswith('A much longer'),'New metadata did not arrive')
                    time.sleep(.25)
                    after=state()['controls']['notchCompactNext']
                    assert abs(after['x']-before['x'])<1 and abs(after['y']-before['y'])<1,dict(reason='Track change moved the control away from the pointer',before=before,after=after)
                    pointer.point(150,150);time.sleep(.25)
                def click(name, offset=0, hover=.4):
                    if overlap:
                        pointer.point(640,150) if quick else pointer.point(150,1)
                        time.sleep(.25)
                    item=state()['controls'][name];assert item['visible'] and item['enabled'],item
                    pointer.point(item['x'],0 if edge and offset==-8 else item['y']+offset);time.sleep(.01 if quick else hover);pointer.click()
                # Click the visible top, middle and bottom, including after a long hover.
                for offset in (-8, 0, 8):
                    for name,expected in [('Play','Music Play'),('Next','Music Next'),('Previous','Music Previous'),('Play','Music Pause')]:
                        count=len(calls());click('notchCompact'+name,offset)
                        until(lambda:len(calls())==count+1 and calls()[-1]==expected,'Panel click did not send '+expected,3)
                        assert not state()['opened'],'A control opened the parent notch'
                    click('notchCompactAwake',offset,.8);until(lambda:state()['awake'],'Awake button did not turn on',4)
                    click('notchCompactAwake',offset,.8);until(lambda:not state()['awake'],'Awake button did not turn off',4)
                    assert not state()['opened']
                if hover:
                    click('notchCompactTitle',hover=.02)
                else:
                    def geometry():
                        return [json.loads(line.split('MONET_OPEN_GEOMETRY ',1)[1]) for line in logpath.read_text().splitlines() if 'MONET_OPEN_GEOMETRY ' in line]
                    title=state()['controls']['notchCompactTitle']
                    pointer.point(title['x'],title['y']);time.sleep(.3)
                    before=geometry()[-1];start=len(geometry())
                    pointer.button(True);time.sleep(.18);pointer.button(False)
                    until(lambda:state().get('opened') and geometry()[-1]['progress']==1,'Opening animation did not finish',4)
                    samples=geometry()[start:]
                    (output/'opening-geometry.json').write_text(json.dumps(dict(before=before,samples=samples),indent=2)+'\n')
                    pressed=[g for g in samples if g['pressed'] and not g['opened']]
                    assert pressed,'The compact background did not receive the held press'
                    assert all(abs(g['faceWidth']-before['faceWidth'])<1 and abs(g['faceHeight']-before['faceHeight'])<1 for g in pressed),'Pressing the compact notch shrank its outline'
                    opened=[g for g in samples if g['opened']]
                    assert all(abs(g['restWidth']-before['restWidth'])<1 for g in opened),'The compact layout collapsed before the popup covered it'
                    widths=[before['faceWidth']]+[g['drawnWidth'] for g in opened]
                    direction=1 if opened[-1]['finalWidth']>=before['faceWidth'] else -1
                    assert all(direction*(b-a)>=-1 for a,b in zip(widths,widths[1:])),dict(reason='Opening changed size in the wrong direction',widths=widths)
                until(lambda:state()['opened'],'Background click did not open notch',3)
                assert state()['route']=='sections',state()
                if overlap:
                    assert not (output/'behind-clicks.jsonl').exists(),'A notch click reached the window behind it'
                failures=[line for line in logpath.read_text().splitlines() if any(token in line for token in ('TypeError:','ReferenceError:','Binding loop','Cannot assign','is not a type'))]
                assert not failures,failures
                report=dict(ok=True,scale=scale,panelHeight=height,hoverOpening=hover,installed=installed,overlap=overlap,quick=quick,screenEdge=edge,steadyMetadata=steady,calls=calls(),state=state())
                (output/'result.json').write_text(json.dumps(report,indent=2)+'\n')
                print(json.dumps({k:v for k,v in report.items() if k!='state'}))
            finally:
                (output/'last-state.json').write_text(json.dumps(state(),indent=2)+'\n')
                if overlap:
                    try:(output/'windows-after.json').write_text(json.dumps(window_state(),indent=2)+'\n')
                    except Exception:pass
                for p in reversed(processes):stop(p)


if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='--client':sys.exit(overlap_client(Path(sys.argv[2])))
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('output',type=Path);parser.add_argument('--scale',type=float,default=1);parser.add_argument('--height',type=int,default=25);parser.add_argument('--installed',action='store_true');parser.add_argument('--hover',action='store_true')
    parser.add_argument('--overlap',action='store_true')
    parser.add_argument('--quick',action='store_true')
    parser.add_argument('--edge',action='store_true')
    parser.add_argument('--steady',action='store_true')
    args=parser.parse_args();run(args.output.resolve(),args.scale,args.installed,args.height,args.hover,args.overlap,args.quick,args.edge,args.steady)
