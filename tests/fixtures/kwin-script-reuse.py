"""Exercise production window helpers after KWin reuses a live script's ID."""
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def worker(output):
    import dbus
    from PySide6.QtCore import QSettings
    from PySide6.QtDBus import QDBusConnection
    from PySide6.QtWidgets import QApplication, QWidget
    from tests.test_resume import r
    from tests.test_rest import rest
    from wayland_pointer import Pointer
    sys.path.insert(0, str(ROOT / 'linux/share/monet/utilities'))
    from window import Window, Receiver, SERVICE

    assert os.environ['WAYLAND_DISPLAY'] == 'monet-script-reuse'
    assert Path.home().parent.name.startswith('monet-tests-')
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    app.setDesktopFileName('org.monet.ScriptReuseFixture')
    window = QWidget(); window.setWindowTitle('Script reuse fixture'); window.resize(320, 180); window.show()
    bus = dbus.SessionBus()
    scripting = dbus.Interface(bus.get_object('org.kde.KWin', '/Scripting'), 'org.kde.kwin.Scripting')

    def wait(check, reason):
        end = time.monotonic() + 6
        while time.monotonic() < end:
            app.processEvents()
            value = check()
            if value: return value
            time.sleep(.02)
        raise AssertionError(reason)

    wait(lambda: window.windowHandle().isExposed(), 'Fixture window did not map')
    # Keep the last ID live, but remove an earlier entry. Each transient helper
    # now gets that already-exported numeric path. Registration alone must never
    # be accepted as evidence that its script executed.
    source = Path.home() / 'sentinel.js'; source.write_text('var retained = true;\n')
    ids = [int(scripting.loadScript(str(source), name, signature='ss')) for name in ('fixture-hole', 'fixture-kept-a', 'fixture-kept-b')]
    assert min(ids) >= 0 and ids[-1] == ids[0] + 2, ids
    scripting.start()
    assert scripting.unloadScript('fixture-hole')
    wait(lambda: not scripting.isScriptLoaded('fixture-hole'), 'Script did not unload')
    results = {}
    def check(name, action):
        try:
            action()
            results[name] = dict(ok=True)
        except Exception as exc:
            results[name] = dict(ok=False, error=str(exc))

    def checkpoint():
        for _ in range(3):
            windows = r.window_snapshot()
            assert any(row['pid'] == os.getpid() for row in windows), windows
    check('repeated_window_checkpoints', checkpoint)

    def memory_windows():
        for _ in range(3):
            windows = rest.windows()
            assert windows is not None and any(row['pid'] == os.getpid() for row in windows), windows
    check('memory_helper_window_observation', memory_windows)

    qtbus = QDBusConnection.sessionBus()
    settings = QSettings('Monet', 'Utilities')
    settings.setValue('favorites', '["notes", "files"]'); settings.sync()
    utilities = Window(str(ROOT / 'linux/libexec'))
    receiver = Receiver(utilities)
    assert qtbus.registerService(SERVICE)
    assert qtbus.registerObject('/Utilities', SERVICE, receiver, QDBusConnection.ExportAllSlots)
    pointer = Pointer(Path(os.environ['XDG_RUNTIME_DIR']) / os.environ['WAYLAND_DISPLAY'])
    try:
        def wheel():
            # Place the pointer well away from KWin's ordinary centered placement.
            pointer.point(180, 170)
            for _ in range(3):
                utilities.Open(['wheel'])
                wait(lambda: utilities.favorites_wheel.isVisible() and utilities.wheel_placement is None,
                     'Wheel placement did not finish')
                # Wayland does not report global window positions back to Qt.
                # Check the compositor's geometry, not QWidget's stale origin.
                title = json.dumps(utilities.favorites_wheel.windowTitle())
                def positioned():
                    bounds = r.kwin_script('const w=workspace.windowList().find(w=>w.pid===' + str(os.getpid())
                        + ' && w.captionNormal===' + title + ');reply(w ? rect(w.frameGeometry) : null);')
                    return bounds and bounds['x'] < 80 and bounds['y'] < 80
                wait(positioned, 'Wheel was not positioned by the pointer')
                utilities.favorites_wheel.hide()
                utilities.wheel_dismissed()
                app.processEvents()
        check('repeated_favorites_wheel_position', wheel)
    finally:
        pointer.sock.close()
        qtbus.unregisterObject('/Utilities'); qtbus.unregisterService(SERVICE)
        utilities.close(); window.close()
    result = dict(ok=all(item['ok'] for item in results.values()), checks=results,
                  scope='Real KWin and production helpers in a disposable desktop; no host inputs or windows')
    (output / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    assert result['ok'], results


def parent(output):
    from tools.test import private_session, stop
    output.mkdir(parents=True, exist_ok=True)
    with private_session() as env:
        home = Path(env['HOME'])
        applications = Path(env['XDG_DATA_HOME']) / 'applications'; applications.mkdir()
        (applications / 'org.monet.ScriptReuseFixture.desktop').write_text(
            '[Desktop Entry]\nType=Application\nName=Script reuse fixture\nExec=/usr/bin/true\n')
        binary = home / 'kwin_wayland'; shutil.copy2('/usr/bin/kwin_wayland', binary)
        env.update(QT_QPA_PLATFORM='wayland', XDG_SESSION_TYPE='wayland', XDG_CURRENT_DESKTOP='KDE',
                   WAYLAND_DISPLAY='monet-script-reuse', LIBGL_ALWAYS_SOFTWARE='1', LP_NUM_THREADS='1',
                   QT_FORCE_STDERR_LOGGING='1')
        for key in ('KWIN_DRM_DEVICES', 'KWIN_COMPOSE', 'QT_SCALE_FACTOR', 'QT_SCREEN_SCALE_FACTORS'):
            env.pop(key, None)
        session = home / 'worker'
        session.write_text('#!/bin/sh\nexec ' + shlex.join([sys.executable, __file__, '--worker', str(output)]) + '\n')
        session.chmod(0o700)
        with (output / 'kwin.log').open('w') as log:
            server = subprocess.Popen([str(binary), '--virtual', '--width', '1280', '--height', '800',
                '--no-lockscreen', '--no-global-shortcuts', '--no-kactivities', '--socket', env['WAYLAND_DISPLAY'],
                '--exit-with-session', str(session)], env=env, stdout=log, stderr=log, start_new_session=True)
            try: code = server.wait(timeout=60)
            finally: stop(server)
        assert code == 0, (code, str(output / 'kwin.log'))
        assert json.loads((output / 'result.json').read_text())['ok']


if __name__ == '__main__':
    if sys.argv[1] == '--worker': worker(Path(sys.argv[2]))
    else: parent(Path(sys.argv[1]).resolve())
