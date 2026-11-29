"""Close and reopen real Wayland windows in a disposable KWin session."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

if len(sys.argv) > 1:
    from PySide6.QtWidgets import QApplication, QWidget
    from PySide6.QtCore import Qt, QTimer
    app = QApplication([])
    app.setDesktopFileName(sys.argv[1])
    class StretchClient(QWidget):
        def mousePressEvent(self, event):
            if event.position().y() >= self.height() - 16:
                self.windowHandle().startSystemResize(Qt.Edge.BottomEdge)
            else:
                self.windowHandle().startSystemMove()

    w = StretchClient() if sys.argv[2] == 'stretched' or sys.argv[1].startswith('org.example.Scaled') else QWidget()
    if isinstance(w, StretchClient):
        w.setWindowFlag(Qt.WindowType.FramelessWindowHint)
    w.setWindowTitle(sys.argv[2])
    w.setMinimumSize(230, 150)
    w.resize(470, 330)
    w.show()
    if sys.argv[2] == 'late geometry':
        QTimer.singleShot(140, lambda: w.resize(510, 350))
    sys.exit(app.exec())

from tools.test import private_session, stop
from tests.test_resume import r
from PySide6.QtCore import QCoreApplication

with private_session() as env:
    os.environ.update(env)
    app = QCoreApplication([])
    config = Path(env['XDG_CONFIG_HOME'])
    config.joinpath('kwinrc').write_text('[Plugins]\nmonet-workEnabled=true\nmonet-snapEnabled=true\n'
                                         '[Windows]\nElectricBorderMaximize=false\nElectricBorderTiling=false\n')
    for plugin in ('monet-work', 'monet-snap'):
        shutil.copytree(ROOT/'linux/share/kwin/scripts'/plugin, Path(env['XDG_DATA_HOME'])/'kwin/scripts'/plugin)
    kwin = Path(env['HOME'])/'kwin_wayland'
    shutil.copyfile(shutil.which('kwin_wayland'), kwin)
    kwin.chmod(0o700)
    env.update(KWIN_COMPOSE='O2', LIBGL_ALWAYS_SOFTWARE='1',
               QT_FORCE_STDERR_LOGGING='1')
    log = Path(env['HOME'])/'fixture.log'
    processes = []
    script = Path(__file__).resolve()

    def start(argv):
        with log.open('a') as stream:
            child = subprocess.Popen(argv, env=env, stdout=stream,
                                     stderr=subprocess.STDOUT, start_new_session=True)
        processes.append(child)
        return child

    def until(check, description, timeout=8):
        deadline = time.monotonic() + timeout
        last = None
        while time.monotonic() < deadline:
            try:
                if check():
                    return
            except RuntimeError as e:
                last = e
            time.sleep(.045)
        raise AssertionError((description, last))

    def server(outputs=1, width=1280, height=800):
        process = start([str(kwin), '--virtual', '--output-count', str(outputs),
                         '--width', str(width), '--height', str(height),
                         '--no-lockscreen', '--no-global-shortcuts', '--no-kactivities',
                         '--socket', 'monet-placement-fixture'])
        until(lambda: process.poll() is None and r.kwin_script('reply(workspace.screens.length)') == outputs,
              'Private compositor did not start')
        return process

    def state():
        return r.kwin_script('reply(windows().map(w => ({title:w.caption, rect:rect(w.frameGeometry), '
                             'screen:w.output.name, mode:Number(w.maximizeMode), full:w.fullScreen})))')

    def window(title):
        return next((w for w in state() if w['title'] == title), {})

    def action(title, body):
        assert r.kwin_script('const w = windows().find(w => w.caption === '
                             + json.dumps(title) + ');\nif (w) {' + body + '}\nreply(!!w);')

    def open_client(title, app_id='org.example.Placement'):
        child = start([sys.executable, str(script), app_id, title])
        until(lambda: child.poll() is None and window(title), f'Map {title}')
        return child

    def close_client(child, title):
        action(title, 'w.closeWindow();')
        until(lambda: child.poll() is not None and not window(title), f'Close {title}')

    def expect(title, x, y, width, height):
        target = dict(x=x, y=y, width=width, height=height)
        try:
            until(lambda: window(title).get('rect') == target, (title, target), timeout=4)
        except AssertionError:
            print('Actual:', state(), flush=True)
            raise

    try:
        compositor = server()
        env.update(QT_QPA_PLATFORM='wayland', WAYLAND_DISPLAY='monet-placement-fixture')
        first = open_client('first')
        time.sleep(.4)
        action('first', 'w.frameGeometry = {x:207, y:121, width:676, height:467};')
        expect('first', 207, 121, 676, 467)
        close_client(first, 'first')
        other = open_client('other', 'org.example.Other')
        time.sleep(.35)
        assert window('other')['rect']['width'] != 676, state()
        close_client(other, 'other')
        fresh = open_client('late geometry')
        expect('late geometry', 207, 121, 676, 467)
        sibling = open_client('sibling')
        time.sleep(.5)
        assert window('sibling')['rect'] != window('late geometry')['rect'], state()
        expect('late geometry', 207, 121, 676, 467)
        close_client(sibling, 'sibling')
        action('late geometry', 'w.setMaximize(true, true);')
        until(lambda: window('late geometry').get('mode') == 3, 'maximize')
        close_client(fresh, 'late geometry')
        stop(compositor)
        compositor = server()
        reopened = open_client('reopened')
        until(lambda: window('reopened').get('mode') == 3, 'Restored maximized state')
        action('reopened', 'w.setMaximize(false, false);')
        expect('reopened', 207, 121, 676, 467)
        action('reopened', 'w.fullScreen = true;')
        until(lambda: window('reopened').get('full'), 'Enter fullscreen')
        # The compositor can go away before any window closes during sign-out.
        from PySide6.QtCore import QSettings
        history = QSettings(str(config / 'monet/window-placements.conf'), QSettings.IniFormat)
        def saved_fullscreen():
            history.sync()
            value = history.value('apps/org.example.Placement', '{}')
            return json.loads(value).get('fullscreen') is True
        until(saved_fullscreen, 'Persist fullscreen while the window is still open')
        stop(compositor)
        if reopened.poll() is None:
            stop(reopened)
        compositor = server()
        resumed = open_client('fullscreen after restart')
        until(lambda: window('fullscreen after restart').get('full'), 'Restore fullscreen after restart')
        action('fullscreen after restart', 'w.fullScreen = false;')
        expect('fullscreen after restart', 207, 121, 676, 467)
        close_client(resumed, 'fullscreen after restart')
        stretched = open_client('stretched', 'org.example.Stretched')
        time.sleep(.4)
        action('stretched', 'w.frameGeometry = {x:130, y:80, width:610, height:420};')
        expect('stretched', 130, 80, 610, 420)
        from wayland_pointer import Pointer
        pointer = Pointer(Path(env['XDG_RUNTIME_DIR'])/env['WAYLAND_DISPLAY'])
        pointer.point(400, 495)
        until(lambda: r.kwin_script('reply(workspace.cursorPos.y)') == 495, 'Point at bottom grip')
        time.sleep(.08)
        pointer.button(True)
        time.sleep(.08)
        pointer.point(400, 610)
        until(lambda: window('stretched')['rect']['height'] > 520, 'Move the bottom edge')
        pointer.point(400, 799)
        until(lambda: window('stretched')['rect']['height'] > 700, 'Stretch to bottom')
        pointer.button(False)
        expect('stretched', 130, 0, 610, 800)
        pointer.point(410, 50)
        until(lambda: r.kwin_script('reply(workspace.cursorPos.y)') == 50, 'Point at window header')
        time.sleep(.08)
        pointer.button(True)
        time.sleep(.08)
        pointer.point(430, 50)
        until(lambda: window('stretched')['rect']['x'] > 140, 'Move the stretched window')
        pointer.point(557, 51)
        expect('stretched', 277, 0, 610, 800)
        time.sleep(.5)  # Pausing under the animated layout picker must not select a tile.
        pointer.button(False)
        pointer.sock.close()
        until(lambda: not r.kwin_script("reply(windows().some(w => w.move))"), 'Release stretched window')
        checkpoint = next(w for w in r.window_snapshot() if w['app'] == 'org.example.Stretched.desktop')
        assert checkpoint['maximizeMode'] == 1, checkpoint
        close_client(stretched, 'stretched')
        stop(compositor)
        compositor = server(height=900)
        stretched = open_client('stretched again', 'org.example.Stretched')
        expect('stretched again', 277, 0, 610, 900)
        assert window('stretched again')['mode'] == 1
        assert r.place_windows([checkpoint], r.window_snapshot(), set())
        expect('stretched again', 277, 0, 610, 900)
        action('stretched again', 'w.setMaximize(false, false);')
        expect('stretched again', 277, 80, 610, 420)
        # Replay the earlier checkpoint on a floating window, as during sign-in.
        assert r.place_windows([checkpoint], r.window_snapshot(), set())
        until(lambda: window('stretched again')['mode'] == 1, 'Restore vertical checkpoint')
        expect('stretched again', 277, 0, 610, 900)
        action('stretched again', 'w.setMaximize(false, false);')
        expect('stretched again', 277, 80, 610, 420)
        close_client(stretched, 'stretched again')
        stop(compositor)
        compositor = server(outputs=2)
        second = open_client('on external display')
        expect('on external display', 207, 121, 676, 467)
        action('on external display', 'w.frameGeometry = {x:1500, y:270, width:1040, height:520};')
        expect('on external display', 1500, 270, 1040, 520)
        close_client(second, 'on external display')

        # Unplugged, the former rectangle doesn't fit the laptop screen.
        stop(compositor)
        compositor = server(width=960, height=600)
        laptop = open_client('laptop')
        expect('laptop', 0, 80, 960, 520)
        close_client(laptop, 'laptop')

        # Closing the clamped window must not forget the preferred display.
        stop(compositor)
        compositor = server(outputs=2)
        docked = open_client('docked')
        expect('docked', 1500, 270, 1040, 520)
        close_client(docked, 'docked')

        # Scaling the SAME display down is also temporary. Closing a fitted
        # window must not replace the preferred size with its smaller fallback.
        scaled_app = 'org.example.ScaledPlacement'
        large = open_client('before scale', scaled_app)
        time.sleep(.4)
        action('before scale', 'w.frameGeometry = {x:120, y:80, width:900, height:610};')
        expect('before scale', 120, 80, 900, 610)
        close_client(large, 'before scale')
        first_output = r.kwin_script('reply(workspace.screens[0].name)')
        def scale(value):
            subprocess.run(['kscreen-doctor', 'output.'+first_output+'.scale.'+str(value)],
                           env=env, check=True, capture_output=True, timeout=10)
            time.sleep(.45)
        scale(1.5)
        small = open_client('scaled down', scaled_app)
        area = r.kwin_script('const w=windows().find(w=>w.caption==="scaled down"); reply(rect(workspace.clientArea(KWin.MaximizeArea,w)));')
        until(lambda: all(abs(window('scaled down')['rect'][k]-area[k]) <= 1 for k in area),
              'Scaled window fits the fractional logical work area')
        # A script update/reload must not turn the fitted frame into a preference.
        r.dbus('org.kde.KWin', '/Scripting', 'org.kde.kwin.Scripting', 'unloadScript', 'monet-work')
        ident = r.dbus('org.kde.KWin', '/Scripting', 'org.kde.kwin.Scripting', 'loadDeclarativeScript',
                       str(Path(env['XDG_DATA_HOME'])/'kwin/scripts/monet-work/contents/ui/main.qml'), 'monet-work')[0]
        assert ident >= 0
        r.dbus('org.kde.KWin', '/Scripting', 'org.kde.kwin.Scripting', 'start')
        def scaled_checkpoint():
            return next(w for w in r.window_snapshot() if w['app'] == scaled_app+'.desktop')
        try:
            until(lambda: 'preferredPlacement' in scaled_checkpoint(), 'Checkpoint retains the preferred bounds')
        except AssertionError:
            history.sync()
            print('Preference:', history.value('apps/'+scaled_app), 'Checkpoint:', scaled_checkpoint(), flush=True)
            raise
        checkpoint = scaled_checkpoint()
        assert checkpoint['rect']['width'] < 900, checkpoint
        close_client(small, 'scaled down')
        scale(1)
        restored = open_client('scale restored', scaled_app)
        expect('scale restored', 120, 80, 900, 610)
        assert r.place_windows([checkpoint], r.window_snapshot(), set())
        expect('scale restored', 120, 80, 900, 610)
        # The same transition with the window left open must recover as well.
        scale(1.5)
        until(lambda: all(abs(window('scale restored')['rect'][k]-area[k]) <= 1 for k in area),
              'Live window fits the smaller work area')
        scale(1)
        expect('scale restored', 120, 80, 900, 610)
        scale(1.5)
        until(lambda: all(abs(window('scale restored')['rect'][k]-area[k]) <= 1 for k in area),
              'Live window fits again')
        # A deliberate drag on the smaller screen replaces the old preference.
        pointer = Pointer(Path(env['XDG_RUNTIME_DIR'])/env['WAYLAND_DISPLAY'])
        frame = window('scale restored')['rect']
        x, y = round(frame['x']+frame['width']/2), round(frame['y']+frame['height']-8)
        pointer.point(x, y); time.sleep(.08); pointer.button(True); time.sleep(.08)
        pointer.point(x, y-90)
        until(lambda: window('scale restored')['rect']['height'] < frame['height']-70, 'User resizes fitted window')
        pointer.button(False); pointer.sock.close(); time.sleep(.5)
        chosen = window('scale restored')['rect']
        scale(1)
        until(lambda: all(abs(window('scale restored')['rect'][k]-chosen[k]) <= 1 for k in chosen),
              'Returning to the larger work area respects the user resize')
        close_client(restored, 'scale restored')
        chosen_again = open_client('chosen size reopened', scaled_app)
        until(lambda: all(abs(window('chosen size reopened')['rect'][k]-chosen[k]) <= 1 for k in chosen),
              'Explicit size survives closing and reopening')
        close_client(chosen_again, 'chosen size reopened')

        # Maximize/fullscreen on the constrained display must retain the same
        # floating bounds when the user returns to the original screen size.
        for mode in ('maximized', 'fullscreen'):
            ident = 'org.example.Scaled'+mode.title()
            client = open_client(mode, ident)
            time.sleep(.4)
            action(mode, 'w.frameGeometry = {x:120, y:80, width:900, height:610};')
            expect(mode, 120, 80, 900, 610)
            time.sleep(.4)
            scale(1.5)
            until(lambda: all(abs(window(mode)['rect'][k]-area[k]) <= 1 for k in area), 'Fit '+mode)
            action(mode, 'w.setMaximize(true,true);' if mode == 'maximized' else 'w.fullScreen=true;')
            time.sleep(.4)
            scale(1)
            action(mode, 'w.setMaximize(false,false);' if mode == 'maximized' else 'w.fullScreen=false;')
            expect(mode, 120, 80, 900, 610)
            close_client(client, mode)

        # Dragging a maximized window back to floating is a deliberate new
        # position, even if a display change occurred while it was maximized.
        dragged = open_client('drag from maximized', 'org.example.ScaledDrag')
        time.sleep(.4)
        action('drag from maximized', 'w.frameGeometry={x:120,y:80,width:900,height:610};')
        expect('drag from maximized', 120, 80, 900, 610)
        time.sleep(.4)
        scale(1.5)
        action('drag from maximized', 'w.setMaximize(true,true);')
        time.sleep(.4)
        scale(1)
        pointer = Pointer(Path(env['XDG_RUNTIME_DIR'])/env['WAYLAND_DISPLAY'])
        pointer.point(500, 40); time.sleep(.08); pointer.button(True); time.sleep(.08)
        pointer.point(700, 200)
        until(lambda: window('drag from maximized')['mode'] == 0, 'Drag restores the floating window')
        pointer.button(False); pointer.sock.close(); time.sleep(.12)
        dragged_bounds = window('drag from maximized')['rect']
        time.sleep(.5)
        assert window('drag from maximized')['rect'] == dragged_bounds, state()
        assert dragged_bounds['x'] != 120 or dragged_bounds['y'] != 80, dragged_bounds
        close_client(dragged, 'drag from maximized')

        siblings = [open_client('first document', 'org.example.Documents'),
                    open_client('second document', 'org.example.Documents')]
        time.sleep(.4)
        action('first document', 'w.frameGeometry={x:120,y:80,width:900,height:610};')
        action('second document', 'w.frameGeometry={x:640,y:400,width:580,height:300};')
        expect('first document', 120, 80, 900, 610)
        expect('second document', 640, 400, 580, 300)
        time.sleep(.4)
        scale(1.5)
        scale(1)
        expect('first document', 120, 80, 900, 610)
        expect('second document', 640, 400, 580, 300)
        for child, title in zip(siblings, ('first document', 'second document')):
            close_client(child, title)
        logs = log.read_text()
        assert not any(error in logs for error in ('TypeError:', 'ReferenceError:', 'Component failed to load:')), logs
        print('Native application placement verified')
    except Exception:
        print(log.read_text()[-12500:], file=sys.stderr)
        raise
    finally:
        for process in reversed(processes):
            if process.poll() is None:
                stop(process)
