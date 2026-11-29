#!/usr/bin/env python3
"""Exercise inline settings inside a real, disposable Plasma desktop."""
import json
import base64
import copy
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.test import private_session, stop

output = Path(sys.argv[1]).resolve()
output.mkdir(parents=True, exist_ok=True)
bundle = Path(os.environ['MONET_PANEL_EDITOR_BUNDLE']).resolve()
with private_session() as env:
    processes = []
    log = (output/'session.log').open('w')
    env.update(QT_FORCE_STDERR_LOGGING='1', QT_QUICK_CONTROLS_STYLE='org.kde.desktop', KWIN_COMPOSE='O2', LIBGL_ALWAYS_SOFTWARE='1')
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
    def editor_windows(phase):
        query = ('import json,runpy,sys; m=runpy.run_path(sys.argv[1],run_name="fixture"); '
                 'print(json.dumps(m["kwin_script"](sys.argv[2])))')
        body = 'reply(workspace.stackingOrder.filter(w=>w.pid==='+str(shell.pid)+').map(w=>({id:String(w.internalId),title:w.caption,normal:w.normalWindow,dialog:w.dialog,pid:w.pid,x:w.frameGeometry.x,y:w.frameGeometry.y,width:w.frameGeometry.width,height:w.frameGeometry.height})));'
        result = subprocess.run([sys.executable, '-c', query, str(ROOT/'linux/libexec/monet-resume'), body],
                                env=env, capture_output=True, text=True, timeout=10)
        result.check_returncode()
        windows = json.loads(result.stdout)
        (output/('windows-'+phase+'.json')).write_text(json.dumps(windows,indent=2))
        return [window for window in windows if window['normal']]
    try:
        # Provide Monet resources from this checkout, so the same test also
        # runs on the stock Plasma test image without changing /usr/share.
        share = Path(env['HOME'])/'share'
        share.mkdir()
        (share/'plasma').symlink_to('/usr/share/plasma')
        (share/'monet').symlink_to(ROOT/'linux/share/monet')
        (share/'applications').mkdir()
        (share/'applications/monet-settings.desktop').symlink_to(ROOT/'linux/share/applications/monet-settings.desktop')
        install = ('import runpy,sys; from pathlib import Path; '
            'm=runpy.run_path(sys.argv[1],run_name="fixture_install"); '
            'files=m["editor_plan"](Path(sys.argv[2])); '
            'files.update(m["panel_editor_preview_plan"](Path(sys.argv[3]))); m["apply"](files)')
        result = subprocess.run([sys.executable, '-c', install, str(ROOT/'tools/install-desktop-preview.py'),
            str(share), str(bundle)], env=env, capture_output=True, text=True, timeout=40)
        (output/'install.log').write_text(result.stdout+result.stderr)
        result.check_returncode()
        # Observe the real applet geometry in the private panel, then deliver
        # pointer input through KWin instead of invoking the reorder backend.
        picker = Path(env['XDG_DATA_HOME'])/'monet-desktop-preview/editor/monet/panel/PanelItemPicker.qml'
        source = picker.read_text()
        timer = """
    Timer { interval: 250; repeat: true; running: picker.editing
        onTriggered: {
            const rows = Array.from(picker.applets || []).map(a => {
                const item = picker.containmentItem?.itemFor(a)
                if (!item) return null
                const p = item.mapToGlobal(0, 0)
                return {id:a.id, plugin:a.pluginName, x:p.x, y:p.y, width:item.width, height:item.height}
            }).filter(Boolean)
            console.warn("MONET_DRAG_GEOMETRY " + JSON.stringify(rows))
        }
    }
"""
        picker.write_text(source[:source.rfind('}')] + timer + '}\n')
        cards = picker.with_name('PanelItemsEditor.qml')
        source = cards.read_text()
        timer = """
    Timer { interval:250; repeat:true; running:view.visible
        onTriggered: console.warn("MONET_CARD_GEOMETRY " + JSON.stringify(view.controller.rows.map((row,i) => {
            const item=itemCards.itemAt(i); if (!item) return null
            const p=item.mapToItem(null,0,0)
            return {id:row.id,x:p.x,y:p.y,width:item.width,height:item.height}
        }).filter(Boolean)))
    }
"""
        cards.write_text(source[:source.rfind('}')] + timer + '}\n')
        drag_area = picker.with_name('PanelItemDragArea.qml')
        source = drag_area.read_text()
        timer = """
    Timer { interval:40; repeat:true; running:area.moving
        onTriggered: console.warn("MONET_DRAG_PREVIEW " + JSON.stringify(area.children
            .filter(item => item.objectName.startsWith("panelDragPreview-"))
            .map(item => ({id:item.modelData.id,x:item.x,y:item.y,width:item.width,height:item.height,
                originalX:item.modelData.rect.x,originalY:item.modelData.rect.y,visible:item.visible}))))
    }
"""
        drag_area.write_text(source[:source.rfind('}')] + timer + '}\n')
        model = picker.with_name('PanelItemsModel.qml')
        model.write_text(model.read_text().replace('model.busy = false',
            'console.warn("MONET_ITEMS_RESULT " + source + " " + JSON.stringify(data)); model.busy = false'))
        drag_area.write_text(drag_area.read_text().replace('onReleased: mouse => {',
            'onReleased: mouse => { console.warn("MONET_DRAG_RELEASE", mouse.x, mouse.y, moving, JSON.stringify(destination));')
            .replace('onCanceled: if (!settling) reset()',
                'onCanceled: { console.warn("MONET_DRAG_CANCEL", moving, settling); if (!settling) reset() }'))
        if os.environ.get('MONET_EDITOR_TRACE'):
            private = Path(env['XDG_DATA_HOME'])/'monet-desktop-preview/editor/monet/panel'
            for name, old, new in (
                ('PanelEditorWindow.qml', 'function onEditModeChanged() {', 'function onEditModeChanged() { console.warn("EDITOR TRACE edit mode", window.plasmoid.corona.editMode);'),
                ('EditorAppWindow.qml', 'function present() {', 'function present() { console.warn("EDITOR TRACE present", title);'),
                ('EditorAppWindow.qml', 'onClosing: event => {', 'onClosing: event => { console.warn("EDITOR TRACE closing", title, closeReady);')):
                path = private/name
                path.write_text(path.read_text().replace(old, new))
        look = Path(env['XDG_DATA_HOME'])/'plasma/look-and-feel/org.monet.fixture.desktop'
        (look/'contents/layouts').mkdir(parents=True)
        (look/'metadata.json').write_text(json.dumps({'KPackageStructure':'Plasma/LookAndFeel',
            'KPlugin':{'Id':'org.monet.fixture.desktop','Name':'Editor fixture','Version':'1.0','License':'MIT'}}))
        (look/'contents/layouts/org.kde.plasma.desktop-layout.js').write_text(
            'var p=new Panel; p.location="bottom"; p.addWidget("org.kde.plasma.systemtray");')
        Path(env['XDG_CONFIG_HOME'],'kdeglobals').write_text('[KDE]\nLookAndFeelPackage=org.monet.fixture.desktop\n')
        compositor = Path(env['HOME'])/'kwin_wayland'
        shutil.copyfile(shutil.which('kwin_wayland'),compositor); compositor.chmod(0o700)
        launch([str(compositor),'--virtual','--width','1280','--height','900','--no-lockscreen','--no-global-shortcuts','--no-kactivities','--socket','monet-inline-test'])
        for _ in range(100):
            if Path(env['XDG_RUNTIME_DIR'],'monet-inline-test').exists(): break
            time.sleep(.1)
        else: raise AssertionError('Private display did not start')
        env.update(QT_QPA_PLATFORM='wayland', WAYLAND_DISPLAY='monet-inline-test')
        launch(['/usr/libexec/kactivitymanagerd'])
        shell=launch(['plasmashell','--no-respawn'])
        for _ in range(100):
            assert shell.poll() is None, 'Private Plasma stopped during startup'
            try:
                ids=json.loads(evaluate('print(JSON.stringify([].concat.apply([],panels().map(p=>p.widgets("org.kde.plasma.systemtray").map(w=>[p.id,w.id])))))'))
                if ids: break
            except (subprocess.CalledProcessError, ValueError): pass
            time.sleep(.1)
        else: raise AssertionError('Private panel did not start')
        time.sleep(.5)
        evaluate('var p=panelById('+str(ids[0][0])+');p.addWidget("org.monet.sound");p.addWidget("org.monet.battery");')
        helper=Path(env['HOME'])/'.local/libexec/monet-desktop-preview/layout-editor/monet-quick'
        result=subprocess.run([str(helper),'panel-items',str(ids[0][0]),'edit',str(ids[0][1])],env=env,capture_output=True,text=True,timeout=20)
        assert result.returncode==0 and json.loads(result.stdout)['ok'], result.stdout+result.stderr
        for _ in range(30):
            assert shell.poll() is None, 'Private Plasma stopped while opening embedded tray settings'
            time.sleep(.1)
        assert 'libmonetpanelplugin.so' in Path('/proc',str(shell.pid),'maps').read_text(), 'Inline module did not load in Plasma'
        deadline = time.monotonic()+5
        while True:
            editors = editor_windows('open')
            assert len(editors) <= 1, 'Widget options opened another managed editor window'
            if editors: break
            assert time.monotonic() < deadline, 'Managed editor window did not appear'
            time.sleep(.1)
        from tests.fixtures.wayland_pointer import Pointer
        pointer = Pointer(Path(env['XDG_RUNTIME_DIR'])/'monet-inline-test')
        def geometry():
            log.flush()
            entries = [line.split('MONET_DRAG_GEOMETRY ',1)[1] for line in (output/'session.log').read_text().splitlines() if 'MONET_DRAG_GEOMETRY ' in line]
            return json.loads(entries[-1]) if entries else []
        for _ in range(40):
            rows=geometry()
            if len(rows)>=3 and all(r['width']>0 for r in rows): break
            time.sleep(.1)
        assert len(rows)>=3, 'Real panel drag targets missing'
        def order():
            return json.loads(evaluate('print(JSON.stringify(panelById('+str(ids[0][0])+').widgets().sort((a,b)=>a.index-b.index).map(w=>w.id)))'))
        original = order()
        sound = next(r for r in rows if r['plugin']=='org.monet.sound')
        clock = next(r for r in rows if r['plugin']=='org.monet.battery')
        pointer.point(sound['x']+sound['width']/2,sound['y']+sound['height']/2); time.sleep(.1); pointer.button(True)
        start=sound['x']+sound['width']/2; finish=clock['x']+clock['width']-4
        for step in range(1,13):
            pointer.point(start+(finish-start)*step/12,clock['y']+clock['height']/2);time.sleep(.04)
        time.sleep(.2)
        log.flush()
        previews=[line.split('MONET_DRAG_PREVIEW ',1)[1] for line in (output/'session.log').read_text().splitlines() if 'MONET_DRAG_PREVIEW ' in line]
        preview=json.loads(previews[-1])
        held=next(row for row in preview if row['id']==sound['id'])
        neighbor=next(row for row in preview if row['id']==clock['id'])
        assert held['visible'] and abs(held['x']-held['originalX'])>5, 'Held widget did not follow the pointer'
        assert neighbor['visible'] and neighbor['x']<neighbor['originalX']-5, 'Neighbor did not move aside before release'
        assert order()==original, 'Dragging saved a partial layout before release'
        (output/'live-preview.json').write_text(json.dumps(preview,indent=2))
        subprocess.run(['spectacle','--background','--nonotify','--fullscreen','--output',str(output/'live-drag.png')],env=env,capture_output=True,timeout=15)
        pointer.button(False)
        expected=[ident for ident in original if ident!=sound['id']]
        expected.insert(expected.index(clock['id'])+1,sound['id'])
        for _ in range(60):
            if order()==expected: break
            time.sleep(.1)
        assert order()==expected and expected!=original, 'Dragging the live bar did not move the existing applet: '+repr((original,order(),expected,rows))
        (output/'drag-result.json').write_text(json.dumps(dict(before=original,after=order(),identitiesPreserved=sorted(original)==sorted(order()),pointer='private KWin'),indent=2))
        time.sleep(.4)
        rows=geometry()
        assert next(r for r in rows if r['id']==sound['id'])['x']>next(r for r in rows if r['id']==clock['id'])['x'], 'The live bar did not follow the saved order'
        managed = editor_windows('before-card-drag')[0]
        def cards_geometry():
            log.flush()
            entries=[line.split('MONET_CARD_GEOMETRY ',1)[1] for line in (output/'session.log').read_text().splitlines() if 'MONET_CARD_GEOMETRY ' in line]
            rows=json.loads(entries[-1]) if entries else []
            return [dict(row,x=row['x']+managed['x'],y=row['y']+managed['y']) for row in rows]
        for _ in range(40):
            rows=cards_geometry()
            if len(rows)>=3: break
            time.sleep(.1)
        assert len(rows)>=3, 'Editor drag cards missing'
        # The selected widget's native options can have scrolled the editor.
        # Scroll back to the cards, as a user would, before grabbing one.
        pointer.point(managed['x']+260,managed['y']+350)
        for _ in range(12):
            pointer.send(4,3,struct.pack('=Ii',0,-120*256));time.sleep(.08)
        time.sleep(.3);rows=cards_geometry()
        assert all(0<r['y']<800 for r in rows), 'Editor cards are outside the viewport: '+repr(rows)
        source=next(r for r in rows if r['id']==clock['id']); target=next(r for r in rows if r['id']==original[0])
        pointer.point(source['x']+source['width']/2,source['y']+source['height']/2);time.sleep(.1);pointer.button(True)
        for step in range(1,13):
            x=source['x']+source['width']/2+(target['x']+4-source['x']-source['width']/2)*step/12
            y=source['y']+source['height']/2+(target['y']+target['height']/2-source['y']-source['height']/2)*step/12
            pointer.point(x,y);time.sleep(.04)
        pointer.button(False)
        card_order=[clock['id']]+[ident for ident in expected if ident!=clock['id']]
        for _ in range(60):
            if order()==card_order: break
            time.sleep(.1)
        assert order()==card_order, 'Editor card drag did not update the taskbar: '+repr((order(),card_order,rows))
        (output/'card-drag-result.json').write_text(json.dumps(dict(before=expected,after=order(),identitiesPreserved=sorted(original)==sorted(order())),indent=2))
        pointer.sock.close()
        subprocess.run(['busctl','--address='+env['DBUS_SESSION_BUS_ADDRESS'],'set-property','org.kde.plasmashell','/PlasmaShell','org.kde.PlasmaShell','editMode','b','false'],env=env,check=True,capture_output=True,timeout=10)
        deadline = time.monotonic()+5
        while editor_windows('closed'):
            assert time.monotonic() < deadline, 'Editor window remained open after leaving edit mode'
            time.sleep(.1)
        assert shell.poll() is None, 'Private Plasma stopped when closing editor'
        log.flush()
        diagnostics = (output/'session.log').read_text()
        assert 'verifyPages' not in diagnostics, 'Native page stack failed to populate'
        assert not any('WidgetOptions.qml' in line and ('TypeError' in line or 'ReferenceError' in line) for line in diagnostics.splitlines()), diagnostics[-3000:]
        # Embedded containments use a different KConfig base from normal
        # applets. Undo must remove keys introduced after the snapshot there.
        sys.path.insert(0, str(ROOT/'linux/share/monet/monet_runtime'))
        from desktop_layouts import Layouts
        def bus(*args):
            result = subprocess.run(['busctl', '--address='+env['DBUS_SESSION_BUS_ADDRESS'], '--json=short',
                *[arg for arg in args if arg != '--user']], env=env, capture_output=True, text=True, timeout=10)
            result.check_returncode()
            return json.loads(result.stdout)['data']
        layouts = Layouts(bus, ROOT/'linux/share',
            state=Path(env['XDG_STATE_HOME'])/'layouts', data=Path(env['XDG_DATA_HOME'])/'layouts')
        assert layouts.command('native-tray','begin')['ok']
        before = layouts.snapshot()
        (output/'layout-before.json').write_text(json.dumps(before, indent=2))
        assert any(w.get('nested') for p in before['panels'] for w in p['widgets']), 'Tray children missing from snapshot'
        evaluate('var w=panelById('+str(ids[0][0])+').widgetById('+str(ids[0][1])+');'
                 'w.currentConfigGroup=["General"];w.writeConfig("monetFixtureAdded","changed");w.reloadConfig();')
        assert layouts.snapshot() != before
        assert layouts.command('native-tray','undo')['ok']
        after = layouts.snapshot()
        (output/'layout-after.json').write_text(json.dumps(after, indent=2))
        assert after == before, 'Undo left a new preference in the embedded containment'
        parent = next(w for p in before['panels'] for w in p['widgets'] if w.get('nested'))
        changed = copy.deepcopy(parent['nested'])
        ini = base64.b64decode(changed[0]['settings'])
        changed[0]['settings'] = base64.b64encode(ini+b'\n[Preferences][MonetFixture]\ncaption=Saved child preferences\n').decode()
        layouts.native('restore', {str(ids[0][1]):changed})
        mutated = layouts.snapshot()
        assert mutated != before, 'Nested edit did not reach the live tray'
        layouts.command('native-tray','undo')
        assert layouts.snapshot() == before, 'Undo lost child settings'
        layouts.command('native-tray','redo')
        assert layouts.snapshot() == mutated, 'Redo lost child settings'
        saved = next(row for row in layouts.command('native-tray','save','Nested tray'.encode().hex())['layouts'] if not row['preset'])
        evaluate('panelById('+str(ids[0][0])+').widgetById('+str(ids[0][1])+').remove();')
        time.sleep(.3)
        layouts.command('native-tray','apply',saved['id'])
        restored = layouts.snapshot()
        (output/'layout-recreated.json').write_text(json.dumps(restored, indent=2))
        assert restored == mutated, 'Applying a saved layout lost nested settings after tray removal'
        print('Live Plasma inline settings: opening, native module loading and closing passed')
        print('Live Plasma nested layouts: edit, undo, redo, save and tray recreation passed')
    finally:
        for process in reversed(processes):
            if process.poll() is None: stop(process)
        log.close()
