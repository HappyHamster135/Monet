#!/usr/bin/env python3
"""VM-only focus evidence, injected through QEMU firmware, never installed in Monet."""
import os
from pathlib import Path
import pwd
import subprocess
import time


OBSERVER = '''
function reportActive() {
    const w = workspace.activeWindow;
    console.warn("MONET_VM_ACTIVE " + JSON.stringify(w ? {
        resource: String(w.resourceClass), pid: w.pid, minimized: w.minimized,
        width: w.frameGeometry.width, height: w.frameGeometry.height
    } : {resource: "", pid: 0, minimized: false, width: 0, height: 0}));
}
workspace.windowActivated.connect(reportActive);
reportActive();
'''


def lock_state(command, run=subprocess.run):
    result = run(command + ['org.freedesktop.ScreenSaver', '/ScreenSaver',
                           'org.freedesktop.ScreenSaver', 'GetActive'],
                 capture_output=True, text=True, timeout=5)
    return {'b true': 'true', 'b false': 'false'}.get(result.stdout.strip(), 'unknown') if result.returncode == 0 else 'unknown'


def main():
    if os.environ.get('MONET_VM_TEST') != '1' or os.geteuid() != 0:
        raise SystemExit('Only for the marked disposable Setup VM')
    kind = subprocess.run(['systemd-detect-virt', '--vm'], capture_output=True, text=True, timeout=5)
    if kind.returncode or kind.stdout.strip() not in ('kvm', 'qemu'):
        raise SystemExit('Only for the disposable QEMU guest')
    script = Path('/run/monet-vm-desktop-observer.js')
    script.write_text(OBSERVER)
    script.chmod(0o644)
    # Setup creates its first regular account as uid 1000. Waiting also avoids
    # touching the installer session on the live USB.
    deadline = time.monotonic() + 1800
    while time.monotonic() < deadline:
        try:
            account = pwd.getpwuid(1000)
            runtime = '/run/user/1000'
            if not Path(runtime, 'bus').is_socket():
                raise RuntimeError('No signed-in session')
            session = ['runuser', '-u', account.pw_name, '--', 'env',
                       'XDG_RUNTIME_DIR=' + runtime, 'DBUS_SESSION_BUS_ADDRESS=unix:path=' + runtime + '/bus',
                       'busctl', '--user', '--allow-interactive-authorization=no', 'call']
            command = session + ['org.kde.KWin']
            loaded = subprocess.run(command + ['/Scripting', 'org.kde.kwin.Scripting', 'loadScript', 'ss',
                                               str(script), 'monet-vm-desktop-observer'],
                                    capture_output=True, text=True, timeout=10, check=True)
            signature, value = loaded.stdout.split()
            if signature != 'i' or int(value) < 0:
                raise ValueError('Observer not loaded')
            subprocess.run(command + ['/Scripting', 'org.kde.kwin.Scripting', 'start'],
                           capture_output=True, timeout=10, check=True)
            break
        except (KeyError, OSError, RuntimeError, ValueError, subprocess.SubprocessError):
            time.sleep(5)
    else:
        raise SystemExit('No installed desktop session became available')
    # Read-only, VM-only lock evidence. Failed reads invalidate earlier evidence;
    # the host must observe a real transition after each lock/unlock action.
    previous = None
    deadline = time.monotonic() + 1800
    while time.monotonic() < deadline:
        try:
            state = lock_state(session)
        except (OSError, subprocess.SubprocessError):
            state = 'unknown'
        if state != previous:
            print('MONET_VM_LOCKED ' + state, flush=True)
            previous = state
        time.sleep(1)


if __name__ == '__main__':
    main()
