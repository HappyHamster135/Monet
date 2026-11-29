#!/usr/bin/env python3
"""Private KWin + actual glass panel, with controlled bright/dark windows."""
import json, os, shutil, subprocess, sys, time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from tools.test import private_session, private_plasmashell, stop
out=Path(sys.argv[1]).resolve();out.mkdir(parents=True,exist_ok=True)
build=Path(os.environ['MONET_CONTRAST_BUILD']).resolve()
with private_session() as env:
    env.update(QT_FORCE_STDERR_LOGGING='1',QT_QUICK_CONTROLS_STYLE='org.kde.desktop',KWIN_COMPOSE=os.environ.get('MONET_CONTRAST_COMPOSE','O2'),LIBGL_ALWAYS_SOFTWARE='1')
    processes=[];log=(out/'session.log').open('w')
    def launch(args):
        p=subprocess.Popen(args,env=env,stdout=log,stderr=log,start_new_session=True);processes.append(p);return p
    def bus(service,path,interface,method,signature='',*args):
        cmd=['busctl','--address='+env['DBUS_SESSION_BUS_ADDRESS'],'--json=short','call',service,path,interface,method]
        if signature:cmd.extend([signature,*map(str,args)])
        r=subprocess.run(cmd,env=env,capture_output=True,text=True,timeout=10);r.check_returncode()
        return json.loads(r.stdout)['data'] if r.stdout.strip() else []
    def script(text):return bus('org.kde.plasmashell','/PlasmaShell','org.kde.PlasmaShell','evaluateScript','s',text)[0]
    def state():return json.loads(bus('org.kde.KWin','/MonetGlassContrast','org.monet.GlassContrast','state')[0])
    def wait(predicate,description):
        until=time.monotonic()+10
        while time.monotonic()<until:
            try:
                result=predicate()
                if result:return result
            except (subprocess.SubprocessError,ValueError,IndexError):pass
            time.sleep(.15)
        raise AssertionError(description)
    try:
        data=Path(env['XDG_DATA_HOME']);config=Path(env['XDG_CONFIG_HOME']);home=Path(env['HOME'])
        (config/'monet').mkdir();(config/'monet/glassrc').write_text('[Glass]\nAdaptiveContrast=true\n')
        theme=data/'plasma/desktoptheme/monet';theme.parent.mkdir(parents=True)
        shutil.copytree(ROOT/'linux/share/plasma/desktoptheme/monet',theme)
        (config/'plasmarc').write_text('[Theme]\nname=monet\n')
        clock=data/'plasma/plasmoids/org.monet.clock'
        shutil.copytree('/usr/share/plasma/plasmoids/org.monet.clock',clock,symlinks=False)
        ui=clock/'contents/ui'
        for cache in ui.glob('*.qmlc'):cache.unlink()
        s=(ROOT/'linux/share/plasma/plasmoids/org.monet.clock/contents/ui/main.qml').read_text().replace('@LIBEXECDIR@','/usr/libexec').replace('@DATADIR@','/usr/share')
        # Observe the actual rendered control's palette without saving pixels.
        s=s.replace('PanelInk { id: panelInk; target: clockButton }','PanelInk { id: panelInk; target: clockButton; onTextChanged: console.warn("PANEL_INK",text,adaptive); onAdaptiveChanged: console.warn("PANEL_ADAPTIVE",adaptive) }')
        (ui/'main.qml').write_text(s)
        (ui/'PanelInk.qml').write_text((ROOT/'linux/share/monet/widgets/PanelInk.qml').read_text().replace('file://@DATADIR@/monet/contrast/client', (build/'client').as_uri()))
        look=data/'plasma/look-and-feel/org.monet.fixture.desktop';(look/'contents/layouts').mkdir(parents=True)
        (look/'metadata.json').write_text(json.dumps({'KPackageStructure':'Plasma/LookAndFeel','KPlugin':{'Id':'org.monet.fixture.desktop','Name':'Contrast fixture','Version':'1','License':'MIT'}}))
        (look/'contents/layouts/org.kde.plasma.desktop-layout.js').write_text('var p=new Panel;p.location="bottom";p.height=64;p.addWidget("org.monet.clock");')
        (config/'kdeglobals').write_text('[KDE]\nLookAndFeelPackage=org.monet.fixture.desktop\n[Colors:Window]\nBackgroundNormal=245,243,237\nForegroundNormal=34,33,31\n')
        loader=home/'main.qml';loader.write_text('import QtQuick\nimport "'+(build/'loader').as_uri()+'" as Native\nItem { Native.ContrastLoader { pluginRoot: "'+build.as_uri()+'/" } }\n')
        compositor=home/'kwin_wayland';shutil.copyfile(shutil.which('kwin_wayland'),compositor);compositor.chmod(0o700)
        scale=float(os.environ.get('MONET_CONTRAST_SCALE','1'))
        kwin=launch([str(compositor),'--virtual','--width','1280','--height','900','--scale',str(scale),'--no-lockscreen','--no-global-shortcuts','--no-kactivities','--socket','contrast-test'])
        wait(lambda:Path(env['XDG_RUNTIME_DIR'],'contrast-test').exists(),'No private Wayland display')
        env.update(QT_QPA_PLATFORM='wayland',WAYLAND_DISPLAY='contrast-test')
        wait(lambda:bus('org.kde.KWin','/Scripting','org.freedesktop.DBus.Introspectable','Introspect'),'KWin scripting did not start')
        if scale!=1:
            subprocess.run(['kscreen-doctor','output.1.scale.'+str(scale)],env=env,capture_output=True,check=True,timeout=10)
        ident=bus('org.kde.KWin','/Scripting','org.kde.kwin.Scripting','loadDeclarativeScript','ss',loader,'monet-contrast-test')[0]
        bus('org.kde.KWin','/Scripting/Script'+str(ident),'org.kde.kwin.Script','run')
        wait(lambda:bus('org.kde.KWin','/Effects','org.kde.kwin.Effects','isEffectLoaded','s','monetcontrast')[0],'Contrast effect did not load')
        launch(['/usr/libexec/kactivitymanagerd']);shell=launch([private_plasmashell(env),'--no-respawn'])
        wait(lambda:json.loads(script('print(JSON.stringify(panels().map(p=>p.id)))')),'No private panel')
        # Wayland apps cannot position themselves. Place the small bright
        # window through this private compositor so it really passes behind
        # the bar instead of being centered somewhere above it.
        placement=home/'place.js'
        placement.write_text('workspace.windowAdded.connect(w=>{if(w.caption==="Moving bright window"){const g=w.output.geometry;w.frameGeometry={x:g.x,y:g.y+g.height-200,width:g.width,height:200};}});')
        placeId=bus('org.kde.KWin','/Scripting','org.kde.kwin.Scripting','loadScript','ss',placement,'contrast-window-placement')[0]
        bus('org.kde.KWin','/Scripting/Script'+str(placeId),'org.kde.kwin.Script','run')
        colors=home/'color';colors.write_text('#101010')
        app=home/'backdrop.py';app.write_text('''import sys
from PySide6.QtGui import QGuiApplication,QColor
from PySide6.QtQuick import QQuickWindow
from PySide6.QtCore import Qt,QFileSystemWatcher
from pathlib import Path
app=QGuiApplication(sys.argv);g=app.primaryScreen().geometry();w=QQuickWindow();w.setTitle("Contrast backdrop");w.setFlags(Qt.FramelessWindowHint|Qt.WindowStaysOnBottomHint);w.setGeometry(g)
patch=QQuickWindow();patch.setTitle("Moving bright window");patch.setFlags(Qt.FramelessWindowHint);patch.setGeometry(g.x(),g.y()+g.height()-200,g.width(),200);patch.setColor(QColor('#f8f8f8'))
p=Path(sys.argv[1]);watch=QFileSystemWatcher([str(p)])
def update():
    color=p.read_text().strip()
    if color=='patch':patch.show();patch.raise_()
    else:patch.hide();w.setColor(QColor(color))
watch.fileChanged.connect(update);update();w.show();app.exec()
''')
        launch([sys.executable,str(app),str(colors)])
        dark=wait(lambda:state() if any(row['light'] for row in state()) else None,'Dark glass did not choose light text')
        time.sleep(.3)
        log.flush()
        assert 'Type PanelInk unavailable' not in (out/'session.log').read_text(),'Adaptive control failed to load'
        subprocess.run(['spectacle','--background','--nonotify','--fullscreen','--output',str(out/'dark.png')],env=env,capture_output=True,timeout=15)
        assert '#f6f3ed' in (out/'session.log').read_text().lower(),'Clock did not apply light text'
        colors.write_text('#f8f8f8')
        bright=wait(lambda:state() if any(not row['light'] for row in state()) else None,'Bright glass did not choose dark text')
        time.sleep(.3)
        subprocess.run(['spectacle','--background','--nonotify','--fullscreen','--output',str(out/'bright.png')],env=env,capture_output=True,timeout=15)
        assert '#22211f' in (out/'session.log').read_text().lower(),'Clock did not apply dark text'
        # Local damage and a moving window must update both directions too.
        # A full-screen color change alone misses the renderer's scissor state.
        for _ in range(3):
            colors.write_text('#101010')
            wait(lambda:any(row['light'] for row in state()),'Dark background did not restore light text')
            colors.write_text('patch')
            wait(lambda:any(not row['light'] for row in state()),'Bright window behind the bar did not restore dark text')
        # After settling, the effect must not keep asking KWin to repaint an
        # otherwise idle desktop just to resample its own output.
        time.sleep(1.5)
        idleBefore=bus('org.kde.KWin','/MonetGlassContrast','org.monet.GlassContrast','samplingCount')[0]
        time.sleep(1.5)
        idleAfter=bus('org.kde.KWin','/MonetGlassContrast','org.monet.GlassContrast','samplingCount')[0]
        assert idleAfter-idleBefore<=1,('Sampler kept waking the idle compositor',idleBefore,idleAfter)
        # Style changes and the user switch both restore normal theme colors.
        marker=len((out/'session.log').read_text())
        (config/'monet/glass-matte').touch();wait(lambda:not state(),'Matte did not disable adaptive color')
        wait(lambda:'PANEL_ADAPTIVE false' in (out/'session.log').read_text()[marker:],'Clock did not bypass matte')
        marker=len((out/'session.log').read_text())
        (config/'monet/glass-matte').unlink();colors.write_text('#101010')
        wait(lambda:any(row['light'] for row in state()),'Glass did not resume')
        wait(lambda:'PANEL_ADAPTIVE true' in (out/'session.log').read_text()[marker:],'Clock did not resume adaptive glass')
        marker=len((out/'session.log').read_text())
        subprocess.run(['kwriteconfig6','--file','monet/glassrc','--group','Glass','--key','AdaptiveContrast','--type','bool','false'],env=env,check=True)
        # kwriteconfig emits the KConfig notification used by the QML switch.
        wait(lambda:not state(),'Turning adaptive contrast off did not reset')
        assert kwin.poll() is None and shell.poll() is None,'Desktop stopped during contrast changes'
        # The theme and adaptive colors may be identical at this instant, so
        # observe the mode itself instead of requiring a color-change signal.
        wait(lambda:'PANEL_ADAPTIVE false' in (out/'session.log').read_text()[marker:],'Clock did not restore theme colors')
        (out/'result.json').write_text(json.dumps({'ok':True,'dark':dark,'bright':bright,'matteBypassed':True,'switchOffRestoresTheme':True,'idleSamples':idleAfter-idleBefore,'partialRepaintCycles':3,'scale':scale,'compositor':env['KWIN_COMPOSE']},indent=2))
        print('Private compositor: dark/light glass, matte bypass and off switch passed.')
    except Exception:
        try:
            (out/'failed-state.json').write_text(json.dumps({'state':state(),'panels':script('print(JSON.stringify(panels().map(p=>({id:p.id,height:p.height,length:p.length}))))')},indent=2))
            subprocess.run(['spectacle','--background','--nonotify','--fullscreen','--output',str(out/'failed.png')],env=env,capture_output=True,timeout=15)
        except Exception:pass
        raise
    finally:
        for p in reversed(processes):stop(p)
        log.close()
