"""Exercise the Setup VM's focus observer against real apps on a private KWin."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.test import private_session, stop


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main(output):
    import dbus
    tour = load('tour', 'tools/vm-test.py')
    observer = load('observer', 'tools/vm-desktop-observer.py')
    output.mkdir(parents=True, exist_ok=True)
    with private_session() as env:
        root = Path(env['HOME']).parent
        binary = root / 'kwin_wayland'
        shutil.copyfile(shutil.which('kwin_wayland'), binary)
        binary.chmod(0o700)
        env.update(QT_QPA_PLATFORM='wayland', XDG_SESSION_TYPE='wayland', WAYLAND_DISPLAY='vm-focus-test',
                   LIBGL_ALWAYS_SOFTWARE='1', QT_FORCE_STDERR_LOGGING='1')
        env.pop('QT_QUICK_BACKEND', None)
        processes = []
        log_path = output / 'kwin.log'
        with log_path.open('w') as log:
            try:
                compositor = subprocess.Popen([str(binary), '--virtual', '--socket', env['WAYLAND_DISPLAY'],
                    '--width', '1000', '--height', '780', '--no-lockscreen', '--no-global-shortcuts', '--no-kactivities'],
                    env=env, stdout=log, stderr=log, start_new_session=True)
                processes.append(compositor)
                bus = dbus.bus.BusConnection(env['DBUS_SESSION_BUS_ADDRESS'])
                deadline = time.monotonic() + 20
                while not bus.name_has_owner('org.kde.KWin'):
                    assert compositor.poll() is None and time.monotonic() < deadline, log_path.read_text()
                    time.sleep(.1)
                script = root / 'observe.js'
                script.write_text(observer.OBSERVER)
                scripting = dbus.Interface(bus.get_object('org.kde.KWin', '/Scripting'), 'org.kde.kwin.Scripting')
                ident = int(scripting.loadScript(str(script)))
                assert ident >= 0
                dbus.Interface(bus.get_object('org.kde.KWin', '/Scripting/Script' + str(ident)), 'org.kde.kwin.Script').run()
                class Machine:
                    def serial(self): return log_path.read_text()
                    def type(self, text): raise AssertionError('Typing must be blocked in Steam')
                machine = Machine()
                records = []
                for resource, title in [('monet-settings', 'Settings fixture'), ('steam', 'Steam first-run fixture')]:
                    app = subprocess.Popen([sys.executable, '-c',
                        'from PySide6.QtWidgets import QApplication,QLabel; import sys; '
                        'app=QApplication([]); app.setDesktopFileName(sys.argv[1]); '
                        'w=QLabel(sys.argv[2]); w.setWindowTitle(sys.argv[2]); w.resize(600,400); '
                        'w.show(); w.raise_(); w.activateWindow(); app.exec()', resource, title],
                        env=env, stdout=log, stderr=log, start_new_session=True)
                    processes.append(app)
                    focused = tour.require_focus(machine, {resource}, seconds=15)
                    assert focused['pid'] == app.pid, focused
                    records.append(focused)
                try:
                    tour.require_focus(machine, tour.SETTINGS_WINDOWS, seconds=0)
                except RuntimeError as error:
                    assert 'steam' in str(error)
                else:
                    raise AssertionError('Steam was accepted as Settings')
                (output / 'result.json').write_text(json.dumps(dict(ok=True, windows=records,
                    wrongAppRejected=True, hostDesktopTouched=False), indent=2) + '\n')
                print('Real KWin reported both app identities; Steam was rejected as Settings.')
            finally:
                for process in reversed(processes): stop(process)


if __name__ == '__main__':
    main(Path(sys.argv[1]))
