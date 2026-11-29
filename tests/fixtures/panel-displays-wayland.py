#!/usr/bin/env python3
"""Qualify real Plasma panel assignments on two disposable Wayland displays."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.test import private_session, private_plasmashell, stop

output = Path(sys.argv[1]).resolve()
output.mkdir(parents=True, exist_ok=True)
with private_session() as env:
    env.update(KWIN_COMPOSE='O2', LIBGL_ALWAYS_SOFTWARE='1', LP_NUM_THREADS='1', QT_FORCE_STDERR_LOGGING='1')
    processes = []
    log = (output/'session.log').open('w')
    def launch(args):
        process = subprocess.Popen(args, env=env, stdout=log, stderr=log, start_new_session=True)
        processes.append(process)
        return process
    def evaluate(script):
        result = subprocess.run(['busctl', '--address='+env['DBUS_SESSION_BUS_ADDRESS'], '--json=short',
            'call', 'org.kde.plasmashell', '/PlasmaShell', 'org.kde.PlasmaShell', 'evaluateScript', 's', script],
            env=env, capture_output=True, text=True, timeout=10)
        result.check_returncode()
        return json.loads(result.stdout)['data'][0]
    def state(expression): return json.loads(evaluate('print(JSON.stringify('+expression+'))'))
    def wait_for(condition, message):
        for _ in range(100):
            try:
                if condition(): return
            except (subprocess.CalledProcessError, ValueError): pass
            time.sleep(.1)
        raise AssertionError(message)
    def doctor(*args):
        subprocess.run(['kscreen-doctor', *args], env=env, check=True, capture_output=True, timeout=10)
        time.sleep(.5)
    def drawn_panels():
        query = ('import json,runpy,sys; m=runpy.run_path(sys.argv[1],run_name="fixture"); '
                 'print(json.dumps(m["kwin_script"](sys.argv[2])))')
        body = ('reply(workspace.stackingOrder.filter(w=>w.dock && w.pid==='+str(shell.pid)+')'
                '.map(w=>({output:w.output.name,rect:rect(w.frameGeometry),screen:rect(w.output.geometry)})));')
        result = subprocess.run([sys.executable,'-c',query,str(ROOT/'linux/libexec/monet-resume'),body],
                                env=env,capture_output=True,text=True,timeout=10)
        result.check_returncode()
        return json.loads(result.stdout)
    try:
        # Inert faces keep networking, audio and device services out of this
        # placement test. PanelView and Plasma's display mapping are real.
        package = Path(env['XDG_DATA_HOME'])/'plasma/plasmoids/org.monet.fixture.display'
        (package/'contents/ui').mkdir(parents=True)
        (package/'metadata.json').write_text(json.dumps({'KPackageStructure':'Plasma/Applet',
            'KPlugin':{'Id':'org.monet.fixture.display','Name':'Display fixture','Version':'1.0','License':'MIT'},
            'X-Plasma-API-Minimum-Version':'6.0'}))
        (package/'contents/ui/main.qml').write_text('import QtQuick\nimport org.kde.plasma.plasmoid\n'
            'PlasmoidItem { implicitWidth:40; implicitHeight:40 }')
        look = Path(env['XDG_DATA_HOME'])/'plasma/look-and-feel/org.monet.fixture.desktop'
        (look/'contents/layouts').mkdir(parents=True)
        (look/'metadata.json').write_text(json.dumps({'KPackageStructure':'Plasma/LookAndFeel',
            'KPlugin':{'Id':'org.monet.fixture.desktop','Name':'Display fixture','Version':'1.0','License':'MIT'}}))
        (look/'contents/layouts/org.kde.plasma.desktop-layout.js').write_text(
            'var p=new Panel;p.location="bottom";p.screen=0;p.addWidget("org.monet.fixture.display");')
        Path(env['XDG_CONFIG_HOME'],'kdeglobals').write_text('[KDE]\nLookAndFeelPackage=org.monet.fixture.desktop\n')
        compositor = Path(env['HOME'])/'kwin_wayland'
        shutil.copyfile(shutil.which('kwin_wayland'), compositor); compositor.chmod(0o700)
        display = launch([str(compositor),'--virtual','--width','1280','--height','900','--output-count','2',
            '--no-lockscreen','--no-global-shortcuts','--no-kactivities','--socket','monet-panel-displays'])
        wait_for(lambda: Path(env['XDG_RUNTIME_DIR'],'monet-panel-displays').exists(), 'Private display did not start')
        env.update(QT_QPA_PLATFORM='wayland', WAYLAND_DISPLAY='monet-panel-displays')
        launch(['/usr/libexec/kactivitymanagerd'])
        shell = launch([private_plasmashell(env),'--no-respawn'])
        wait_for(lambda: state('screenCount') == 2 and state('panels().length') == 1, 'Private panels did not start')
        outputs = json.loads(subprocess.check_output(['kscreen-doctor','-j'],env=env,text=True))['outputs']
        names = [row['name'] for row in outputs if row['connected'] and row['enabled']]
        assert len(names) == 2, names
        names.sort(key=lambda name: state('screenForConnector('+json.dumps(name)+')'))
        first, second = names
        doctor('output.'+second+'.scale.1.5')
        existing = state('panels()[0].id')
        added = state('(function(){var p=new Panel;p.location="top";p.screen=screenForConnector('+json.dumps(second)+');'
            'p.lengthMode="custom";p.minimumLength=420;p.maximumLength=420;p.height=48;'
            'p.addWidget("org.monet.fixture.display");return p.id;})()')
        time.sleep(.5)
        identities = state('panels().map(p=>({id:p.id,widgets:p.widgets().map(w=>w.id)})).sort((a,b)=>a.id-b.id)')
        def check():
            assert shell.poll() is None, 'Private Plasma stopped'
            assert state('panelById('+str(existing)+').screen') == state('screenForConnector('+json.dumps(first)+')')
            assert state('panelById('+str(added)+').screen') == state('screenForConnector('+json.dumps(second)+')')
            assert state('panels().map(p=>({id:p.id,widgets:p.widgets().map(w=>w.id)})).sort((a,b)=>a.id-b.id)') == identities
            assert state('panelById('+str(added)+').maximumLength') == 420
            assert state('panelById('+str(added)+').height') == 48
            drawn = drawn_panels()
            assert sorted(row['output'] for row in drawn) == sorted(names), drawn
            for row in drawn:
                rect, screen = row['rect'], row['screen']
                assert screen['x']-1 <= rect['x'] and rect['x']+rect['width'] <= screen['x']+screen['width']+1, row
                assert screen['y']-1 <= rect['y'] and rect['y']+rect['height'] <= screen['y']+screen['height']+1, row
            (output/'drawn-panels.json').write_text(json.dumps(drawn,indent=2))
        check()
        for _ in range(2):
            doctor('output.'+second+'.disable')
            wait_for(lambda: state('screenCount') == 1, 'Display did not disconnect')
            assert state('panelById('+str(existing)+').screen') == 0, 'Primary panel moved on unplug'
            doctor('output.'+second+'.enable')
            wait_for(lambda: state('screenCount') == 2, 'Display did not reconnect')
            check()
        doctor('output.'+second+'.scale.1')
        check()
        report = {'passed':True, 'cycles':2, 'scales':[1,1.5], 'panels':identities,
                  'scope':'Private Plasma outputs; physical docking remains a hardware check.'}
        (output/'result.json').write_text(json.dumps(report,indent=2))
        print('Native panels retain displays, dimensions and widget identities through two reconnects and scale changes')
    finally:
        for process in reversed(processes):
            if process.poll() is None: stop(process)
        log.close()
