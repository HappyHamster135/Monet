#!/usr/bin/env python3
"""Move real Plasma applets on a private virtual Wayland desktop; never the host."""
import json
import configparser
import shutil
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.test import private_session, private_plasmashell, stop
from tests.test_look import quick_helper

with private_session() as env:
    assert env['HOME'].startswith('/tmp/monet-tests-')
    aliases = {name: 'org.monet.fixture.'+name.rsplit('.',1)[1] for name in ('org.kde.plasma.icontasks', 'org.kde.plasma.systemtray', 'org.kde.plasma.marginsseparator', 'org.kde.plasma.trash')}
    def inert(script):
        for original, substitute in aliases.items(): script=script.replace(original,substitute)
        return script
    env.update(KWIN_COMPOSE="O2", LIBGL_ALWAYS_SOFTWARE="1", QT_FORCE_STDERR_LOGGING="1")
    processes = []
    logpath = Path(env['HOME']) / 'panel-fixture.log'
    log = logpath.open('w')
    def launch(args):
        process = subprocess.Popen(args, env=env, stdout=log, stderr=log, start_new_session=True)
        processes.append(process)
        return process
    def evaluate(script):
        assert compositor_process.poll() is None, 'Private compositor stopped'
        result = subprocess.run(['busctl', '--address='+env['DBUS_SESSION_BUS_ADDRESS'], '--json=short',
            'call', 'org.kde.plasmashell', '/PlasmaShell', 'org.kde.PlasmaShell', 'evaluateScript', 's', inert(script)],
            env=env, capture_output=True, text=True, timeout=10)
        if result.returncode: raise RuntimeError(result.stderr)
        return json.loads(result.stdout)['data']
    def state(script):
        return json.loads(evaluate('print(JSON.stringify('+script+'))')[0])
    def ready():
        for _ in range(100):
            try:
                if state('screenCount') > 0: return
            except (RuntimeError, ValueError): pass
            time.sleep(.1)
        raise AssertionError('Private Plasma did not start')
    try:
        print('Native panels: starting private display', flush=True)
        # Keep widget faces inert so no session services are started. KDE plugin
        # aliases keep tray/session services out during migration. The history
        # checks below additionally load the real compiled task manager.
        for name in ('menu','games','weather','quick','sound','wifi','battery','clock','transfers','custom', 'org.kde.plasma.icontasks', 'org.kde.plasma.systemtray', 'org.kde.plasma.marginsseparator', 'org.kde.plasma.trash'):
            plugin=inert(name) if name.startswith('org.') else 'org.monet.'+name
            package=Path(env['XDG_DATA_HOME'])/'plasma/plasmoids'/plugin
            (package/'contents/ui').mkdir(parents=True)
            (package/'metadata.json').write_text(json.dumps({'KPackageStructure':'Plasma/Applet',
                'KPlugin':{'Id':plugin,'Name':name,'Version':'1.0','License':'MIT'},'X-Plasma-API-Minimum-Version':'6.0'}))
            (package/'contents/ui/main.qml').write_text('import QtQuick\nimport org.kde.plasma.plasmoid\nPlasmoidItem { preferredRepresentation: fullRepresentation; fullRepresentation: Rectangle { implicitWidth:32; implicitHeight:32; color: "red" } }\n')
        # A controlled initial layout also keeps stock tray/session services out
        # of the fixture. The unrelated top panel must survive every switch.
        look = Path(env['XDG_DATA_HOME'])/'plasma/look-and-feel/org.monet.fixture.desktop'
        (look/'contents/layouts').mkdir(parents=True)
        (look/'metadata.json').write_text(json.dumps({'KPackageStructure':'Plasma/LookAndFeel',
            'KPlugin':{'Id':'org.monet.fixture.desktop','Name':'Panel fixture','Version':'1.0','License':'MIT'}}))
        (look/'contents/layouts/org.kde.plasma.desktop-layout.js').write_text(
            'var p=new Panel; p.location="top"; p.addWidget("org.monet.custom");\n')
        Path(env['XDG_CONFIG_HOME'],'kdeglobals').write_text('[KDE]\nLookAndFeelPackage=org.monet.fixture.desktop\n')
        # Fedora marks KWin with CAP_SYS_NICE. A cap-drop=ALL test container
        # correctly refuses to execute that file. A byte copy has no file
        # capabilities and needs none for this virtual, software-only display.
        compositor = Path(env['HOME']) / 'kwin_wayland'
        shutil.copyfile(shutil.which('kwin_wayland'), compositor)
        compositor.chmod(0o700)
        compositor_process=launch([str(compositor),'--virtual','--width','1280','--height','800','--no-lockscreen',
                '--no-global-shortcuts','--no-kactivities','--socket','monet-panel-test'])
        for _ in range(100):
            if Path(env['XDG_RUNTIME_DIR'],'monet-panel-test').exists(): break
            time.sleep(.1)
        env.update(QT_QPA_PLATFORM='wayland', WAYLAND_DISPLAY='monet-panel-test')
        launch(['/usr/libexec/kactivitymanagerd'])
        shell=launch([private_plasmashell(env),'--no-respawn']); ready()
        print('Native panels: creating initial bars', flush=True)
        time.sleep(1)
        other = state('panels().filter(p=>p.location!=="bottom").map(p=>[p.id,p.widgets().map(w=>w.id)])')
        assert len(other) == 1 and len(other[0][1]) == 1, other
        for align, body in [
            ('left', "p.addWidget('org.monet.menu'); p.addWidget('org.monet.games');"),
            ('center', "var t=p.addWidget('org.kde.plasma.icontasks'); t.currentConfigGroup=['General']; t.writeConfig('launchers',['applications:org.kde.konsole.desktop']);"),
            ('right', "p.addWidget('org.monet.quick'); p.addWidget('org.monet.sound'); p.addWidget('org.monet.transfers'); p.addWidget('org.kde.plasma.systemtray'); var extra=p.addWidget('org.monet.custom'); extra.currentConfigGroup=['General']; extra.writeConfig('preserved','yes');")]:
            ident=json.loads(evaluate("var p=new Panel; p.location='bottom'; p.screen=0; p.alignment="+json.dumps(align)+"; p.height=60; p.lengthMode='fit'; print(JSON.stringify(p.id));")[0])
            time.sleep(.5)
            evaluate('var p=panelById('+str(ident)+'); '+body)
        time.sleep(.5)
        selected=state('panels().find(p=>p.widgets("org.monet.quick").length).id')
        original=state('[].concat.apply([],panels().filter(p=>p.location==="bottom").map(p=>p.widgets().map(w=>w.id)))')
        q=quick_helper()
        def snapshot():
            return state('panels().filter(p=>p.location==="bottom").map(p=>({id:p.id,mode:p.lengthMode,widgets:p.widgets().map(w=>({id:w.id,type:w.type,index:w.index})).sort((a,b)=>a.index-b.index)}))')
        with patch.object(q,'DATADIR',str(ROOT/'linux/share')), patch.object(q,'busjson',side_effect=lambda *args:evaluate(args[-1])):
            for choice in ('one','three','one'):
                print('Native panels: switching to '+choice, flush=True)
                result=q.panel_layout(str(selected),choice)
                assert result.get('ok'), result
                time.sleep(.4)
                data=snapshot(); assert len(data)==(1 if choice=='one' else 3), data
                widgets=[w for p in data for w in p['widgets']]
                assert all(w['index'] >= 0 for w in widgets), data
                assert all(any(w['id']==ident for w in widgets) for ident in original), data
                assert len([w for w in widgets if w['type']=='org.monet.sound'])==1, data
                if choice=='one': assert data[0]['widgets'][0]['type']=='org.monet.menu', data
                assert state('panels().filter(p=>p.location!=="bottom").map(p=>[p.id,p.widgets().map(w=>w.id)])') == other
            task='panelById('+str(selected)+').widgets("org.kde.plasma.icontasks")[0]'
            assert json.loads(evaluate('var t='+task+'; t.currentConfigGroup=["General"]; print(JSON.stringify(t.readConfig("launchers",[])));')[0])==['applications:org.kde.konsole.desktop']
            assert json.loads(evaluate('var w=panelById('+str(selected)+').widgets("org.monet.custom")[0]; w.currentConfigGroup=["General"]; print(JSON.stringify(w.readConfig("preserved","")));')[0])=='yes'
            # Wait for Plasma's normal KConfig sync, then restart only this
            # process group. SIGTERM can run session-shutdown handlers in CI.
            saved = Path(env['XDG_CONFIG_HOME'])/'plasma-org.kde.plasma.desktop-appletsrc'
            section = 'Containments]['+str(selected)+'][MonetBar'
            for _ in range(200):
                config = configparser.ConfigParser(interpolation=None, strict=False)
                config.read(saved)
                if config.get(section, 'role', fallback='') == 'one' and all(
                    config.get('Containments]['+str(selected)+'][Applets]['+str(w['id']), 'plugin', fallback='') == w['type']
                    for w in data[0]['widgets']): break
                time.sleep(.1)
            else: raise AssertionError('Plasma did not save the chosen layout')
            print('Native panels: restarting private Plasma', flush=True)
            stop(shell)
            shell=launch([private_plasmashell(env),'--no-respawn']); ready(); time.sleep(.4)
            assert q.panel_layout(str(selected))['layout']=='one'
            data=snapshot(); assert len(data)==1, data
            assert all(any(w['id']==ident for w in data[0]['widgets']) for ident in original), data
            assert q.panel_layout(str(selected),'three')['ok']
            # Use real Plasma configuration and widget objects for edit history.
            sys.path.insert(0,str(ROOT/'linux/share/monet/monet_runtime'))
            from desktop_layouts import Layouts
            layouts=Layouts(lambda *args:evaluate(args[-1]) if '/PlasmaShell' in args else None,ROOT/'linux/share',
                state=Path(env['XDG_STATE_HOME'])/'layouts',data=Path(env['XDG_DATA_HOME'])/'layouts')
            # Keep migration fixtures inert, but catch compiled-schema type loss
            # with a real task manager for every layout-history operation.
            aliases.pop('org.kde.plasma.icontasks')
            evaluate('panels().find(p=>p.widgets("org.monet.quick").length).addWidget("org.kde.plasma.icontasks");')
            time.sleep(.5)
            expected_pins=['applications:org.kde.konsole.desktop','preferred://filemanager']
            evaluate('panels().forEach(p=>p.widgets("org.kde.plasma.icontasks").forEach(w=>{w.currentConfigGroup=["General"];w.writeConfig("launchers",'+json.dumps(expected_pins)+');w.reloadConfig();}));')
            def check_pins():
                pins=state('[].concat.apply([],panels().map(p=>p.widgets("org.kde.plasma.icontasks").map(w=>{w.currentConfigGroup=["General"];return w.readConfig("launchers",[]);})))')
                assert pins==[expected_pins], pins
            check_pins()
            result=layouts.command('native','begin');assert result['ok'],result
            original_layout=layouts.snapshot()
            task_snapshot=next(w for p in original_layout['panels'] for w in p['widgets'] if w['plugin']=='org.kde.plasma.icontasks')
            assert next(g['values']['launchers'] for g in task_snapshot['config'] if g['path']==['General'])==expected_pins
            evaluate('panels().forEach(p=>p.widgets("org.monet.transfers").forEach(w=>{w.currentConfigGroup=["General"];w.writeConfig("openRequest","completed-job");w.writeConfig("hiddenTransfers",["finished-job"]);}));')
            assert layouts.snapshot()==original_layout, 'Transfer activity entered the layout history'
            original_ids=state('[].concat.apply([],panels().map(p=>p.widgets().map(w=>w.id)))')
            bar=state('panels().find(p=>p.widgets("org.monet.quick").length).id')
            evaluate('var p=panelById('+str(bar)+');p.height=88;var w=p.widgets("org.monet.quick")[0];w.currentConfigGroup=["General"];w.writeConfig("showVolume",false);w.reloadConfig();')
            changed=layouts.snapshot();assert changed!=original_layout
            assert layouts.command('native','undo')['canRedo']
            assert layouts.snapshot()==original_layout, (layouts.snapshot(),original_layout)
            check_pins()
            assert state('[].concat.apply([],panels().map(p=>p.widgets().map(w=>w.id)))')==original_ids
            layouts.command('native','redo');assert layouts.snapshot()==changed
            check_pins()
            # Removing a widget and undoing must recover its preferences/order.
            removed=state('panelById('+str(bar)+').widgets("org.monet.sound")[0].id')
            evaluate('var w=panelById('+str(bar)+').widgetById('+str(removed)+');w.currentConfigGroup=["General"];w.writeConfig("showPercent",true);w.reloadConfig();')
            layouts.command('native','capture')
            before_remove=layouts.snapshot()
            evaluate('panelById('+str(bar)+').widgetById('+str(removed)+').remove();')
            time.sleep(.3)
            layouts.command('native','undo');assert layouts.snapshot()==before_remove
            layouts.command('native','restore');assert layouts.snapshot()==original_layout
            layouts.command('native','save','Laptop å'.encode().hex())
            saved=next(row for row in layouts.catalog() if not row['preset'])
            assert layouts.command('native','preview',saved['id'])['preview']
            # A missing plugin is rejected before the current desktop is touched.
            import copy
            invalid=copy.deepcopy(original_layout);invalid['panels'][0]['widgets'][0]['plugin']='org.monet.missing.fixture'
            try:layouts.apply(invalid)
            except ValueError:pass
            else:raise AssertionError('Missing plugin was accepted')
            assert layouts.snapshot()==original_layout
            layouts.command('native','apply','preset-minimal')
            assert layouts.command('native','undo')['ok']
            assert layouts.snapshot()==original_layout
            layouts.command('native','apply',saved['id']);assert layouts.snapshot()==original_layout
            check_pins()
            # Re-read persisted pins through a fresh compiled applet as well.
            # The live task model may delay consuming configuration changes.
            time.sleep(2)
            stop(shell)
            shell=launch([private_plasmashell(env),'--no-respawn']);ready();time.sleep(.5)
            check_pins()
            print('Native layout undo/redo, removal, restore, saved preview/apply and failed-plugin recovery: passed',flush=True)

        print('Native panel round trip, pins, widget identity and restart: passed')
    except Exception:
        log.flush(); print(logpath.read_text()[-8000:],file=sys.stderr); raise
    finally:
        print('Native panels: stopping private processes', flush=True)
        for process in reversed(processes):
            if process.poll() is None:
                # This is a disposable session. Stop its process groups without
                # running compositor logout/session-shutdown handlers.
                stop(process)
        log.close()
