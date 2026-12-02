"""Read the real desktop editor through AT-SPI in a private Wayland session."""
import json, os, pathlib, runpy, shutil, subprocess, sys, time
from unittest.mock import patch
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tests/fixtures')]
from tools.test import private_session, private_plasmashell, stop
from wayland_pointer import Pointer
output = pathlib.Path(sys.argv[1])
output.mkdir(parents=True, exist_ok=True)
with private_session() as env, patch.dict(os.environ, env, clear=True):
    os.environ.update(QT_FORCE_STDERR_LOGGING='1', QT_QUICK_CONTROLS_STYLE='org.kde.desktop', KWIN_COMPOSE='O2', LIBGL_ALWAYS_SOFTWARE='1', LP_NUM_THREADS='1', QT_LINUX_ACCESSIBILITY_ALWAYS_ON='1', QT_ACCESSIBILITY='1', NO_AT_BRIDGE='0', GSETTINGS_BACKEND='memory', XDG_SESSION_TYPE='wayland', XDG_CURRENT_DESKTOP='KDE', LANG='C.UTF-8', LC_ALL='C.UTF-8', LANGUAGE='en_US:en', SPEECHD_ADDRESS='unix_socket:/nonexistent')
    processes = []
    log = (output / 'session.log').open('w')

    def launch(args):
        p = subprocess.Popen(args, stdout=log, stderr=log, start_new_session=True)
        processes.append(p)
        return p

    def wait(fn, reason, seconds=12):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            result = fn()
            if result:
                return result
            time.sleep(0.1)
        raise AssertionError(reason)

    def evaluate(code):
        r = subprocess.run(['busctl', '--user', '--json=short', 'call', 'org.kde.plasmashell', '/PlasmaShell', 'org.kde.PlasmaShell', 'evaluateScript', 's', code], capture_output=True, text=True, timeout=10)
        if r.returncode:
            return None
        return json.loads(r.stdout)['data'][0]
    try:
        home = pathlib.Path(os.environ['HOME'])
        data = pathlib.Path(os.environ['XDG_DATA_HOME'])
        config = pathlib.Path(os.environ['XDG_CONFIG_HOME'])
        share = home / 'share'
        share.mkdir()
        (share / 'plasma').symlink_to('/usr/share/plasma')
        (share / 'monet').symlink_to(ROOT / 'linux/share/monet')
        (share / 'applications').mkdir()
        (share / 'applications/monet-settings.desktop').symlink_to(ROOT / 'linux/share/applications/monet-settings.desktop')
        install = runpy.run_path(str(ROOT / 'tools/install-desktop-preview.py'), run_name='fixture')
        files = install['editor_plan'](share)
        files.update(install['panel_editor_preview_plan'](pathlib.Path(os.environ['MONET_PANEL_EDITOR_BUNDLE'])))
        install['apply'](files)
        look = data / 'plasma/look-and-feel/org.monet.fixture.desktop'
        (look / 'contents/layouts').mkdir(parents=True)
        (look / 'metadata.json').write_text(json.dumps({'KPackageStructure': 'Plasma/LookAndFeel', 'KPlugin': {'Id': 'org.monet.fixture.desktop', 'Name': 'Editor fixture', 'Version': '1.0', 'License': 'MIT'}}))
        (look / 'contents/layouts/org.kde.plasma.desktop-layout.js').write_text('var p=new Panel;p.location="bottom";p.addWidget("org.monet.quick");p.addWidget("org.monet.sound");p.addWidget("org.monet.battery");')
        (config / 'kdeglobals').write_text('[KDE]\nLookAndFeelPackage=org.monet.fixture.desktop\n')
        compositor = home / 'kwin_wayland'
        shutil.copyfile(shutil.which('kwin_wayland'), compositor)
        compositor.chmod(448)
        launch([str(compositor), '--virtual', '--width', '1280', '--height', '900', '--no-lockscreen', '--no-global-shortcuts', '--no-kactivities', '--socket', 'monet-a11y'])
        display = pathlib.Path(os.environ['XDG_RUNTIME_DIR']) / 'monet-a11y'
        wait(display.exists, 'No private display')
        os.environ.update(QT_QPA_PLATFORM='wayland', WAYLAND_DISPLAY='monet-a11y')
        import dbus
        bus = dbus.SessionBus()
        launch(['/usr/libexec/at-spi-bus-launcher', '--launch-immediately'])
        wait(lambda: bus.name_has_owner('org.a11y.Bus'), 'No private accessibility bus')
        os.environ['AT_SPI_BUS_ADDRESS'] = str(bus.get_object('org.a11y.Bus', '/org/a11y/bus').GetAddress(dbus_interface='org.a11y.Bus'))
        launch(['/usr/libexec/at-spi2-registryd'])
        a11y = dbus.bus.BusConnection(os.environ['AT_SPI_BUS_ADDRESS'])
        wait(lambda: a11y.name_has_owner('org.a11y.atspi.Registry'), 'No registry')
        # The private bus has no speech/audio service. Orca's generated speech
        # is recorded in its debug log without playing sound on the host.
        reader = launch(['orca', '--debug-file', str(output / 'orca.log')])
        def speech_seen(phrase):
            path = output / 'orca.log'
            return path.exists() and any(phrase in line and 'SPEECH OUTPUT:' in line
                                         for line in path.read_text().splitlines())
        wait(lambda: (output / 'orca.log').exists()
             and 'ORCA: Starting Atspi main event loop' in (output / 'orca.log').read_text(),
             'Orca did not start its event loop')
        launch(['/usr/libexec/kactivitymanagerd'])
        shell = launch([private_plasmashell(env), '--no-respawn'])
        ids = json.loads(wait(lambda: evaluate('print(JSON.stringify([].concat.apply([],panels().map(p=>p.widgets("org.monet.quick").map(w=>[p.id,w.id])))))'), 'No panel'))
        ids = wait(lambda: json.loads(evaluate('print(JSON.stringify([].concat.apply([],panels().map(p=>p.widgets("org.monet.quick").map(w=>[p.id,w.id])))))') or '[]'), 'No quick control')
        helper = home / '.local/libexec/monet-desktop-preview/layout-editor/monet-quick'
        import pyatspi
        desktop = pyatspi.Registry.getDesktop(0)

        def nodes(root=None):
            stack = [root or desktop]
            seen = 0
            rows = []
            while stack and seen < 2000:
                node = stack.pop()
                seen += 1
                try:
                    states = node.getState()
                    stack.extend((node[i] for i in reversed(range(min(node.childCount, 300)))))
                    try:
                        rect = node.queryComponent().getExtents(pyatspi.DESKTOP_COORDS)
                    except Exception:
                        rect = type('Bounds', (), dict(x=0, y=0, width=0, height=0))()
                    if states.contains(pyatspi.STATE_SHOWING):
                        rows.append((node, {'name': node.name, 'role': node.getRoleName(), 'focused': states.contains(pyatspi.STATE_FOCUSED), 'focusable': states.contains(pyatspi.STATE_FOCUSABLE), 'enabled': states.contains(pyatspi.STATE_ENABLED), 'selected': states.contains(pyatspi.STATE_SELECTED), 'checked': states.contains(pyatspi.STATE_CHECKED), 'bounds': [rect.x, rect.y, rect.width, rect.height]}))
                except Exception:
                    pass
            return rows

        def named(root, name, role=None):
            # Finding a control does not need every node's bounds and complete
            # state set. Those expensive cross-process reads belong to receipts.
            stack = [root]
            visited = 0
            while stack and visited < 2000:
                node = stack.pop(); visited += 1
                try:
                    if node.name == name and (role is None or node.getRoleName() == role):
                        if node.getState().contains(pyatspi.STATE_SHOWING):
                            return node
                    stack.extend(node[i] for i in reversed(range(min(node.childCount, 300))))
                except Exception:
                    continue
            return None

        def find(name, role=None):
            frame = named(desktop, 'Desktop layout', 'frame')
            if name == 'Desktop layout' and role == 'frame':
                return frame
            return named(frame, name, role) if frame is not None else None
        # Scriptable applets exist before their panel view is ready. Opening
        # configuration in that gap can be ignored by Plasma. Wait for the
        # actual control to appear, then issue the one edit request we test.
        wait(lambda: named(desktop, 'Quick Settings', 'button'), 'The panel control did not appear to AT-SPI')
        subprocess.run([str(helper), 'panel-items', str(ids[0][0]), 'edit', str(ids[0][1])],
                       check=True, capture_output=True, timeout=15)
        time.sleep(1)
        (output / 'early-tree.json').write_text(json.dumps([r for n, r in nodes()], indent=2))
        wait(lambda: find('Saved layouts'), 'Editor did not appear to AT-SPI')
        (output / 'initial.json').write_text(json.dumps([r for n, r in nodes()], indent=2))
        pointer = Pointer(display, version=4)
        # A helper launched from the command line has no activation token.
        # Activate the title once, then operate the controls through the keyboard.
        frame = find('Desktop layout', 'frame').queryComponent().getExtents(pyatspi.DESKTOP_COORDS)
        pointer.point(frame.x + frame.width / 2, frame.y + 20)
        pointer.click()
        time.sleep(0.4)

        def key(code):
            pointer.key(code, True)
            time.sleep(0.03)
            pointer.key(code, False)
            time.sleep(0.15)

        def activate(name, role=None):

            def ready():
                node = find(name, role)
                return node if node and node.getState().contains(pyatspi.STATE_ENABLED) else None
            node = wait(ready, 'Missing or disabled control: ' + name)
            assert node.queryComponent().grabFocus(), 'Could not focus ' + name
            wait(lambda: (focused := find(name, role)) is not None
                 and focused.getState().contains(pyatspi.STATE_FOCUSED),
                 'Focus did not reach ' + name)
            # Let the real reader process the focus event before the next key
            # replaces it. Fixed sleeps lose announcements on a busy CI host.
            phrase = {'Sound': 'Sound page tab', 'Notch': 'Notch page tab',
                      'Show volume percentage beside the icon': 'Show volume percentage',
                      'Preview Accessible desktop': 'Preview Accessible desktop'}.get(name)
            if phrase:
                wait(lambda: speech_seen(phrase), 'Orca did not present ' + phrase)
            else:
                time.sleep(0.25)
            key(57)

        def selected(name):
            node = find(name, 'page tab')
            return node and node.getState().contains(pyatspi.STATE_SELECTED)
        assert selected('Taskbar') and selected('Items') and selected('Quick Settings')
        activate('Sound', 'page tab')
        wait(lambda: selected('Sound'), 'Sound selection not exposed')
        name = 'Show volume percentage beside the icon'
        option = wait(lambda: find(name, 'check box'), 'No sound option')
        assert not option.getState().contains(pyatspi.STATE_CHECKED)
        activate(name, 'check box')
        wait(lambda: find(name, 'check box').getState().contains(pyatspi.STATE_CHECKED), 'Sound option did not change')

        def volume():
            return evaluate('var w=panels()[0].widgets("org.monet.sound")[0];w.currentConfigGroup=["General"];print(w.readConfig("showPercent",false))')
        wait(lambda: volume() == 'true', 'Sound setting not saved')
        activate('Undo', 'button')
        wait(lambda: volume() == 'false', 'Undo did not restore setting')
        activate('Saved layouts', 'button')
        wait(lambda: find('Layout name'), 'Saved layouts did not open by keyboard')
        (output / 'saved-layouts.json').write_text(json.dumps([r for n, r in nodes()], indent=2))
        find('Layout name').queryComponent().grabFocus()
        wait(lambda: speech_seen('Layout name'), 'Orca did not present Layout name')
        find('Layout name').queryEditableText().setTextContents('Accessible desktop')
        activate('Save', 'button')
        wait(lambda: find('Preview Accessible desktop'), 'Saved layout not available')
        activate('Preview Accessible desktop', 'button')
        wait(lambda: find('Apply layout'), 'Preview actions unavailable')
        (output / 'preview.json').write_text(json.dumps([r for n, r in nodes()], indent=2))
        sequence = []
        for _ in range(12):
            key(15)
            sequence.append(wait(lambda: [r for n, r in nodes() if r['focused'] and r['focusable']],
                                 'Tab did not reach an accessible control'))
        (output / 'tab-order.json').write_text(json.dumps(sequence, indent=2))
        for step in sequence:
            assert step and all((r['name'] for r in step)), 'Unnamed keyboard control'
            assert all((frame.x <= r['bounds'][0] and frame.y <= r['bounds'][1] and (r['bounds'][0] + r['bounds'][2] <= frame.x + frame.width) and (r['bounds'][1] + r['bounds'][3] <= frame.y + frame.height) for r in step)), step
        activate('Taskbar', 'page tab')
        wait(lambda: selected('Taskbar'), 'Taskbar did not reopen')
        activate('Layout', 'page tab')
        wait(lambda: selected('Layout'), 'Layout selection missing')
        activate('Items', 'page tab')
        wait(lambda: selected('Items'), 'Items selection missing')
        activate('Notch', 'page tab')
        wait(lambda: selected('Notch'), 'Notch selection missing')
        activate('Done', 'button')
        wait(lambda: find('Desktop layout', 'frame') is None, 'Editor did not close')
        time.sleep(0.4)
        speech = [line for line in (output / 'orca.log').read_text().splitlines() if 'SPEECH OUTPUT:' in line]
        (output / 'speech.txt').write_text('\n'.join(speech))
        for phrase in ('Sound page tab', 'Show volume percentage', 'Layout name', 'Preview Accessible desktop', 'Notch page tab'):
            assert any((phrase in line for line in speech)), ('Orca did not present', phrase)
        assert reader.poll() is None, 'Orca exited'
        assert shell.poll() is None, 'Plasma exited'
        print('Editor keyboard and AT-SPI observations saved')
    except Exception:
        if 'nodes' in locals():
            (output / 'failure-tree.json').write_text(json.dumps([r for n, r in nodes()], indent=2))
        raise
    finally:
        for p in reversed(processes):
            if p.poll() is None:
                stop(p)
        log.close()
