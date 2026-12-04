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
            command = ['runuser', '-u', account.pw_name, '--', 'env',
                       'XDG_RUNTIME_DIR=' + runtime, 'DBUS_SESSION_BUS_ADDRESS=unix:path=' + runtime + '/bus',
                       'busctl', '--user', '--allow-interactive-authorization=no', 'call', 'org.kde.KWin']
            loaded = subprocess.run(command + ['/Scripting', 'org.kde.kwin.Scripting', 'loadScript', 'ss',
                                               str(script), 'monet-vm-desktop-observer'],
                                    capture_output=True, text=True, timeout=10, check=True)
            signature, value = loaded.stdout.split()
            if signature != 'i' or int(value) < 0:
                raise ValueError('Observer not loaded')
            subprocess.run(command + ['/Scripting/Script' + str(int(value)), 'org.kde.kwin.Script', 'run'],
                           capture_output=True, timeout=10, check=True)
            return
        except (KeyError, OSError, RuntimeError, ValueError, subprocess.SubprocessError):
            time.sleep(5)
    raise SystemExit('No installed desktop session became available')


if __name__ == '__main__':
    main()
