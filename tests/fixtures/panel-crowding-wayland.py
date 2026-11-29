#!/usr/bin/env python3
"""A real crowded Plasma taskbar with Monet controls, on a private display."""
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.test import private_session, stop
from wayland_pointer import Pointer

output = Path(sys.argv[1]).resolve(); output.mkdir(parents=True, exist_ok=True)
with private_session() as env:
    env.update(KWIN_COMPOSE='O2', LIBGL_ALWAYS_SOFTWARE='1', LP_NUM_THREADS='1', QT_FORCE_STDERR_LOGGING='1')
    if len(sys.argv)>2:
        bundle=Path(sys.argv[2]).resolve()
        module=runpy.run_path(str(ROOT/'image/dock/bundle.py'),run_name='fixture')
        plugins=Path(env['HOME'])/'plugins/plasma/applets';plugins.mkdir(parents=True)
        for source in module['verified_binaries'](bundle): shutil.copyfile(source,plugins/source.name)
        env['QT_PLUGIN_PATH']=str(plugins.parents[1])
    processes = []
    log = (output/'session.log').open('w')
    def launch(args):
        p = subprocess.Popen(args, env=env, stdout=log, stderr=log, start_new_session=True)
        processes.append(p); return p
    def evaluate(script):
        r = subprocess.run(['busctl','--address='+env['DBUS_SESSION_BUS_ADDRESS'],'--json=short','call',
            'org.kde.plasmashell','/PlasmaShell','org.kde.PlasmaShell','evaluateScript','s',script],
            env=env,capture_output=True,text=True,timeout=10)
        r.check_returncode(); return json.loads(r.stdout)['data'][0]
    def state(script): return json.loads(evaluate('print(JSON.stringify('+script+'))'))
    def until(predicate, message):
        deadline = time.monotonic()+12
        while time.monotonic()<deadline:
            try:
                if predicate(): return
            except (ValueError, subprocess.CalledProcessError): pass
            time.sleep(.1)
        raise AssertionError(message)
    def kwin(script):
        code = 'import json,runpy,sys;m=runpy.run_path(sys.argv[1],run_name="fixture");print(json.dumps(m["kwin_script"](sys.argv[2])))'
        return json.loads(subprocess.check_output([sys.executable,'-c',code,str(ROOT/'linux/libexec/monet-resume'),script],env=env,text=True,timeout=10))
    try:
        # Stage the exact candidate control packages assembled by the installer.
        share=Path(env['HOME'])/'share';share.mkdir()
        (share/'plasma').symlink_to('/usr/share/plasma');(share/'monet').symlink_to(ROOT/'linux/share/monet')
        (share/'applications').mkdir()
        (share/'applications/monet-settings.desktop').symlink_to(ROOT/'linux/share/applications/monet-settings.desktop')
        stage = ('import runpy,sys; from pathlib import Path; m=runpy.run_path(sys.argv[1],run_name="fixture"); '
                 'files={p:v for p,v in m["editor_plan"](Path(sys.argv[2])).items() if "/plasma/plasmoids/org.monet." in str(p)}; m["apply"](files)')
        subprocess.run([sys.executable,'-c',stage,str(ROOT/'tools/install-desktop-preview.py'),str(share)],env=env,check=True,stdout=log,stderr=log,timeout=30)
        helper = Path(env['HOME'])/'.local/libexec/monet-desktop-preview/layout-editor/monet-quick'
        helper.parent.mkdir(parents=True,exist_ok=True)
        helper.write_text('#!/usr/bin/python3\nimport json,sys\nr=dict(wifi=True,network="Very long wireless network name for the taskbar",bluetooth=True,night=False,quiet=False,brightness=60,volume=50,battery=80,charging=False,plugged=False)\nif sys.argv[1:]==["sound"]:r=dict(outputs=[],inputs=[],apps=[],microphone=None)\nprint(json.dumps(r))\n')
        helper.chmod(0o755)
        data = Path(env['XDG_DATA_HOME'])
        package = data/'plasma/plasmoids/org.monet.fixture.crowding'
        (package/'contents/ui').mkdir(parents=True); (package/'contents/config').mkdir()
        (package/'metadata.json').write_text(json.dumps({'KPackageStructure':'Plasma/Applet','KPlugin':{'Id':'org.monet.fixture.crowding','Name':'Probe','Version':'1.0','License':'MIT'},'X-Plasma-API-Minimum-Version':'6.0'}))
        shutil.copyfile(ROOT/'tests/fixtures/panel-crowding.qml',package/'contents/ui/main.qml')
        (package/'contents/config/main.xml').write_text('<kcfg xmlns="http://www.kde.org/standards/kcfg/1.0"><kcfgfile name=""/><group name="General"><entry name="request" type="Int"><default>0</default></entry><entry name="report" type="String"/><entry name="capture" type="String"/></group></kcfg>')
        apps = data/'applications'; apps.mkdir()
        worker = Path(env['HOME'])/'window.py'
        worker.write_text('import sys\nfrom PySide6.QtWidgets import QApplication,QWidget\napp=QApplication([]);app.setDesktopFileName(sys.argv[1]);w=QWidget();w.setWindowTitle(sys.argv[-1]);w.resize(300,200);w.show();app.exec()\n')
        for i in range(20):
            (apps/f'monet-crowding-{i}.desktop').write_text(f'[Desktop Entry]\nType=Application\nName=Crowding app {i}\nIcon=applications-other\nExec={sys.executable} {worker} monet-crowding-{i}\nStartupNotify=false\n')
        subprocess.run(['kbuildsycoca6','--noincremental'],env=env,check=True,stdout=log,stderr=log,timeout=15)
        look=data/'plasma/look-and-feel/org.monet.fixture.desktop'
        (look/'contents/layouts').mkdir(parents=True)
        (look/'metadata.json').write_text(json.dumps({'KPackageStructure':'Plasma/LookAndFeel','KPlugin':{'Id':'org.monet.fixture.desktop','Name':'Crowding fixture','Version':'1.0','License':'MIT'}}))
        controls=['quick','sound','battery','wifi','bluetooth','brightness','nightlight','quiet']
        plugins=['org.kde.plasma.icontasks','org.kde.plasma.trash']+['org.monet.'+name for name in controls]+['org.kde.plasma.systemtray','org.kde.plasma.digitalclock','org.monet.fixture.crowding']
        layout='var p=new Panel;p.location="bottom";p.height=64;p.lengthMode="fill";p.floating=false;\n'
        layout+=''.join('p.addWidget('+json.dumps(name)+');\n' for name in plugins)
        layout+='var t=p.widgets("org.kde.plasma.icontasks")[0];t.currentConfigGroup=["General"];t.writeConfig("maxStripes",1);t.writeConfig("launchers",'+json.dumps([f'applications:monet-crowding-{i}.desktop' for i in range(20)])+');t.reloadConfig();\n'
        layout+='p.widgets().forEach(w=>{if(w.type.startsWith("org.monet.")){w.currentConfigGroup=["General"];w.writeConfig("showLabel",true);w.writeConfig("showPercent",true);w.reloadConfig();}});'
        (look/'contents/layouts/org.kde.plasma.desktop-layout.js').write_text(layout)
        Path(env['XDG_CONFIG_HOME'],'kdeglobals').write_text('[KDE]\nLookAndFeelPackage=org.monet.fixture.desktop\n')
        compositor=Path(env['HOME'])/'kwin_wayland'; shutil.copyfile(shutil.which('kwin_wayland'),compositor);compositor.chmod(0o700)
        launch([str(compositor),'--virtual','--width','1280','--height','900','--no-lockscreen','--no-global-shortcuts','--no-kactivities','--socket','monet-crowding'])
        until(lambda:Path(env['XDG_RUNTIME_DIR'],'monet-crowding').exists(),'Private display did not start')
        env.update(QT_QPA_PLATFORM='wayland',WAYLAND_DISPLAY='monet-crowding')
        launch(['/usr/libexec/kactivitymanagerd'])
        shell=launch(['plasmashell','--no-respawn'])
        until(lambda: state('panels().length')==1,'Panel did not start')
        probe=state('panels()[0].widgets("org.monet.fixture.crowding")[0].id')
        serial=0
        def report():
            global serial
            serial+=1
            evaluate(f'var w=panels()[0].widgetById({probe});w.currentConfigGroup=["General"];w.writeConfig("request",{serial});w.reloadConfig();')
            def snapshot():
                return state(f'(function(){{var w=panels()[0].widgetById({probe});w.currentConfigGroup=["General"];return w.readConfig("report","");}})()')
            until(lambda: bool(snapshot()) and json.loads(snapshot())['serial']==serial,'Panel geometry report missing')
            return json.loads(snapshot())
        time.sleep(2)
        initial=report();(output/'initial.json').write_text(json.dumps(initial,indent=2))
        assert len(initial['items'])>=len(plugins)-1, initial
        for row in initial['items']:
            r=row['rect'];assert r['x']>=-1 and r['x']+r['width']<=initial['width']+1, ('Outside panel',row)
        assert initial['overflow'] and initial['viewport']['clip'],initial
        output_name=json.loads(subprocess.check_output(['kscreen-doctor','-j'],env=env,text=True))['outputs'][0]['name']
        pointer=Pointer(Path(env['XDG_RUNTIME_DIR'])/'monet-crowding',version=4)
        def key(code): pointer.key(code,True);pointer.key(code,False);time.sleep(.08)
        def windows():
            return kwin('reply(workspace.stackingOrder.filter(w=>!w.dock).map(w=>({caption:w.caption,active:w.active})));')
        for app,title in ((0,'Crowding window 0'),(19,'Crowding window 19 A'),(19,'Crowding window 19 B')):
            launch([sys.executable,str(worker),f'monet-crowding-{app}',title])
        until(lambda: len([w for w in windows() if w['caption'].startswith('Crowding window')])==3,'App windows missing')
        kwin('workspace.activeWindow=workspace.stackingOrder.find(w=>w.caption==="Crowding window 19 B");reply(true);')
        until(lambda: any(w['active'] and w['caption']=='Crowding window 19 B' for w in windows()),'Initial window focus missing')
        def panel_origin():
            return kwin('reply(workspace.stackingOrder.filter(w=>w.dock && w.pid==='+str(shell.pid)+').map(w=>({x:w.frameGeometry.x,y:w.frameGeometry.y})));')[0]
        def click_panel(rect):
            panel=panel_origin()
            pointer.point(panel['x']+rect['x']+rect['width']/2,panel['y']+rect['y']+rect['height']/2)
            pointer.click()
        # Scroll back to a real running app and activate it through the icon.
        for _ in range(10):
            current=report()
            previous=next(b for b in current['buttons'] if b['name']=='monetPreviousTasks')
            if not previous['enabled']: break
            click_panel(previous['rect'])
        current=report()
        first=next(t for t in current['tasks'] if t['appId']=='monet-crowding-0')
        view=current['viewport']['rect']
        assert first['rect']['x']>=view['x'] and first['rect']['x']+first['rect']['width']<=view['x']+view['width'],first
        click_panel(first['rect'])
        until(lambda: any(w['active'] and w['caption']=='Crowding window 0' for w in windows()),'Overflow icon did not activate its window')
        for scale in (1.25,1.5,2,1):
            subprocess.run(['kscreen-doctor',f'output.{output_name}.scale.{scale}'],env=env,check=True,capture_output=True,timeout=10)
            time.sleep(.4)
            current=report();(output/f'scale-{scale}.json').write_text(json.dumps(current,indent=2))
            for row in current['items']:
                r=row['rect'];assert r['x']>=-1 and r['x']+r['width']<=current['width']+1, ('Outside panel',scale,row,current['width'])
            if current['compact']:
                button=next(b for b in current['buttons'] if b['name']=='monetCompactApps')
                assert button['visible'] and button['rect']['width']>=24,button
                click_panel(button['rect'])
                until(lambda: (report()['popup'] or {}).get('visible',False),'Apps popup did not open')
                opened=report();(output/'apps-popup.json').write_text(json.dumps(opened,indent=2))
                assert len(opened['popup']['rows'])==21,opened['popup']
                assert opened['popup']['width']<=640 and opened['popup']['height']<=450,opened['popup']
                evaluate(f'var w=panels()[0].widgetById({probe});w.currentConfigGroup=["General"];w.writeConfig("capture",{json.dumps(str(output/"apps-popup.png"))});w.reloadConfig();')
                until(lambda: (output/'apps-popup.png').exists(),'Popup image missing')
                key(2);key(10)  # Search for 19 using the actual focused field.
                until(lambda: len(report()['popup']['rows'])==2,'Search did not expose grouped windows')
                names=[r['title'] for r in report()['popup']['rows']]
                key(108);key(108);key(28)  # Down into list, next window, Enter.
                until(lambda: any(w['active'] and w['caption']==names[1] for w in windows()),'Keyboard did not activate chosen grouped window')
                assert not report()['popup']['visible'],'Apps popup remained after activation'
                pointer.click()
                until(lambda: report()['popup']['visible'],'Apps popup did not reopen')
                key(1)
                until(lambda: not report()['popup']['visible'],'Escape did not close Apps')
                click_panel(button['rect'])
                until(lambda: report()['popup']['visible'],'Apps popup did not reopen for launching')
                key(3)  # Search 2: the pinned second app precedes app 12.
                until(lambda: report()['popup']['rows'][0]['title']=='Crowding app 2','Pinned app search failed')
                key(108);key(28)
                try:
                    until(lambda: any(w['caption']=='monet-crowding-2' for w in windows()),'Pinned app did not launch')
                except AssertionError:
                    print(json.dumps(dict(panel=report(), windows=windows()),indent=2),flush=True)
                    raise
            else:
                assert current['viewport']['rect']['width']>=24, ('Unreachable apps',scale,current['viewport'])
        print('Crowded panel fits through scaling; compact Apps exposes all pins and grouped windows, search, activation and Escape pass')
    finally:
        for process in reversed(processes):
            if process.poll() is None: stop(process)
        log.close()
