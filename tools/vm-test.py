#!/usr/bin/env python3
"""Boots Monet Setup's USB stick in a virtual machine and walks through it.

    python3 tools/vm-test.py Monet-X-Setup.iso SCREENS/ [--install] [--keep-disk] [--disk-reserve-gib N]

QEMU with KVM and UEFI firmware with Secure Boot on (Microsoft's third-party CA),
the ISO attached as a read-only USB disk, a blank 96 GB disk and a wired network. Waits for Monet Setup,
takes a screenshot of each step, and with --install goes on: types a name and
password, selects/reviews the disposable drive, installs, and restarts from the disk
(QEMU would start the stick first). On the firmware's blue screen it first
chooses Continue boot, as people do by mistake, and watches for the blue
screen to come back (GRUB's fallback); if it doesn't, it starts the stick,
where Setup offers Ask again and restart. Then it confirms Universal Blue's
driver key, and Monet itself has to start (its journal on the serial port, or
its screen).
Then it looks around Monet the way someone would: signs in, and shows the
desktop, the app menu, Files and Settings, then locks the screen, wakes it
and unlocks it with the password (which says whether Monet's lock screen
really lets people back in).
Screenshots go to SCREENS/ (NN-name.png); the exit code says how far the
install got: 0 Monet started and the desktop tour completed; 4 the install didn't finish; 5 no blue screen;
6 neither the fallback nor the stick brought the blue screen back (Monet was
installed, but unqualified); 8 Monet didn't start after the blue screen.
Exit 9 means the host did not have enough disk or memory headroom. The runner
keeps the disposable disk in /var/tmp and removes it when QEMU stops. With
--keep-disk it leaves the disk alongside the VM logs for inspection.
Screenshots and logs stay. The look around prints what it saw.
desktop-tour.json records verified app windows and incomplete checks;
exit 10 means the required desktop tour failed or did not finish.
"""

import argparse
import base64
import fcntl
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from PIL import Image, ImageChops, ImageStat

W, H = 1920, 1080
U = min(W / 1440, H / 900)          # Monet Setup's scale on this screen
OVMF = Path("/usr/share/OVMF")
GIB = 1024 ** 3
VM_MEMORY_MIB = 8192
DISK_RESERVE = 8 * GIB
MEMORY_RESERVE = 4 * GIB
DISK_SCRATCH = Path("/var/tmp")
TERMINAL_WINDOWS = {"konsole", "org.kde.konsole"}
RUNNER_WINDOWS = {"krunner", "org.kde.krunner"}
SETTINGS_WINDOWS = {"monet-settings"}
FILES_WINDOWS = {"dolphin", "org.kde.dolphin"}


def active_window(serial):
    """The observer's last activation, never a caption or a screenshot filename."""
    for line in reversed(serial.splitlines()):
        marker = 'MONET_VM_ACTIVE '
        if marker not in line:
            continue
        try:
            value = json.loads(line.split(marker, 1)[1])
            if (isinstance(value, dict) and isinstance(value.get('resource'), str)
                    and type(value.get('pid')) is int and value['pid'] > 0
                    and value.get('minimized') is False
                    and type(value.get('width')) in (int, float) and value['width'] > 0
                    and type(value.get('height')) in (int, float) and value['height'] > 0):
                return value
        except (ValueError, TypeError):
            pass
        return {}  # A newer missing/invalid activation invalidates an older good one.
    return {}


def require_focus(vm, resources, seconds=15):
    end = time.monotonic() + seconds
    while True:
        current = active_window(vm.serial())
        if current.get('resource') in resources:
            return current
        if time.monotonic() >= end:
            raise RuntimeError('Expected ' + '/'.join(sorted(resources)) + ' in front; observed '
                               + (current.get('resource') or 'no verified app window'))
        time.sleep(.5)


def require_lock(vm, locked, since, seconds=15):
    end = time.monotonic() + seconds
    while True:
        readings = re.findall(r'MONET_VM_LOCKED (true|false|unknown)\b', vm.serial()[since:])
        if readings and readings[-1] == ('true' if locked else 'false'):
            return
        if time.monotonic() >= end:
            raise RuntimeError('No verified screen-lock ' + ('activation' if locked else 'unlock'))
        time.sleep(.5)


def type_in(vm, resources, text):
    require_focus(vm, resources)
    vm.type(text)
    # A first-run app can steal focus during typing. Never press Enter if it did.
    require_focus(vm, resources, seconds=0)


def open_shortcut(vm, shortcut, resources):
    # First-run apps can interrupt one launch. Refocus with bounded retries,
    # and keep input out of the wrong app if the desktop never becomes ready.
    for attempt in range(3):
        vm.keys(shortcut)
        try:
            return require_focus(vm, resources, seconds=10)
        except RuntimeError:
            if attempt == 2:
                raise
            vm.keys('esc')


def host_capacity(paths, *, disk_reserve=DISK_RESERVE, starting=False):
    """Explain why the host cannot start or keep running the VM, if any."""
    for path in paths:
        folder = path.resolve()
        while not folder.exists():
            folder = folder.parent
        free = shutil.disk_usage(folder).free
        if free < disk_reserve:
            return f"{folder} has {free / GIB:.1f} GiB free. This test keeps {disk_reserve // GIB} GiB free on the host."
    with Path("/proc/meminfo").open() as memory:
        available = next((int(line.split()[1]) * 1024 for line in memory if line.startswith("MemAvailable:")), None)
    if available is None:
        return "Couldn't check available host memory."
    needed = MEMORY_RESERVE + (VM_MEMORY_MIB * 1024 ** 2 if starting else 0)
    if available < needed:
        return f"The host has {available / GIB:.1f} GiB of available memory. This step needs {needed / GIB:.0f} GiB."
    return None


class VM:
    def __init__(self, iso, work, *, runtime=None, keep_disk=False):
        self.work = Path(work)
        self.work.mkdir(parents=True, exist_ok=True)
        runtime = self.work if runtime is None else Path(runtime)
        self.sock = runtime / "qmp.sock"
        self.disk = (self.work if keep_disk else runtime) / "disk.qcow2"
        self.keep_disk = keep_disk
        self.proc = None
        # Reserve this filename without overwriting an earlier test's disk.
        self.disk.touch(mode=0o600, exist_ok=False)
        try:
            self.start(iso)
        except BaseException:
            self.stop()
            raise

    def start(self, iso):
        subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", str(self.disk), "96G"], check=True)
        code, vars_ = OVMF / "OVMF_CODE_4M.ms.fd", self.work / "vars.fd"
        shutil.copy(OVMF / "OVMF_VARS_4M.ms.fd", vars_)
        cmd = ["qemu-system-x86_64", "-machine", "q35,smm=on", "-accel", "kvm", "-cpu", "host", "-smp", "4",
               "-m", str(VM_MEMORY_MIB), "-global", "driver=cfi.pflash01,property=secure,value=on",
               "-drive", f"if=pflash,format=raw,unit=0,readonly=on,file={code}",
               "-drive", f"if=pflash,format=raw,unit=1,file={vars_}",
               "-drive", f"file={self.disk},if=none,id=hd,format=qcow2", "-device", "virtio-blk-pci,drive=hd,bootindex=2,id=disk",
               "-device", f"VGA,edid=on,xres={W},yres={H},vgamem_mb=64",
               "-device", "qemu-xhci",
               "-drive", f"file={iso},format=raw,readonly=on,if=none,id=usb",
               "-device", "usb-storage,drive=usb,removable=on,bootindex=1,id=stick",
               "-device", "usb-tablet", "-device", "usb-kbd",
               "-nic", "user,model=virtio-net-pci", "-display", "none",
               "-qmp", f"unix:{self.sock},server,nowait", "-serial", f"file:{self.work / 'serial.log'}"]
        # The journal on the serial port too, so serial.log says why when a screen never comes.
        # systemd (256+) reads these credentials from the VM's firmware; the stick stays as it is.
        observer = base64.b64encode(Path(__file__).with_name('vm-desktop-observer.py').read_bytes()).decode()
        for name, text in [
            ("systemd.extra-unit.monet-vm-journal.service",
             "[Service]\nExecStart=/bin/sh -c 'exec journalctl -b -f -o short-monotonic >/dev/ttyS0'\n"),
            ("systemd.unit-dropin.sysinit.target", "[Unit]\nWants=monet-vm-journal.service\n"),
            ("systemd.extra-unit.monet-vm-desktop-observer.service",
             '[Service]\nEnvironment=MONET_VM_TEST=1\nExecStart=/usr/bin/python3 -c "import base64;exec(base64.b64decode(\''
             + observer + '\'))"\n'),
            ("systemd.unit-dropin.multi-user.target", "[Unit]\nWants=monet-vm-desktop-observer.service\n"),
        ]:
            cmd += ["-smbios", f"type=11,value=io.systemd.credential.binary:{name}={base64.b64encode(text.encode()).decode()}"]
        with (self.work / "qemu.log").open("w") as log:
            self.proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT)
        for _ in range(100):
            if self.sock.exists():
                break
            time.sleep(0.1)

    def qmp(self, *cmds):
        s = socket.socket(socket.AF_UNIX)
        s.connect(str(self.sock))
        f = s.makefile("rw")
        json.loads(f.readline())
        out = []
        for c in [{"execute": "qmp_capabilities"}, *cmds]:
            f.write(json.dumps(c) + "\n")
            f.flush()
            while True:
                r = json.loads(f.readline())
                if "event" not in r:
                    out.append(r)
                    break
        s.close()
        return out[1:]

    def start_first(self, drive):
        """The drive the firmware starts from at the next reset, "disk" or "stick": QEMU hands the
        firmware the drives in bootindex order at every reset (the disk's is 2). A PC starts from
        the stick only when asked; this one starts from it first unless told, and its own blue
        screen and Setup would then stand in for Monet's."""
        self.qmp({"execute": "qom-set", "arguments": {"path": "/machine/peripheral/stick", "property": "bootindex",
                                                      "value": 1 if drive == "stick" else 3}})

    def reset(self):
        self.qmp({"execute": "system_reset"})

    def serial(self):
        try:
            return (self.work / "serial.log").read_text(errors="replace")
        except OSError:
            return ""

    def screen(self):
        ppm = self.work / "now.ppm"
        self.qmp({"execute": "screendump", "arguments": {"filename": str(ppm)}})
        return Image.open(ppm).convert("RGB")

    def point(self, x, y):
        img = self.screen()
        ax, ay = int(x * 32767 / (img.width - 1)), int(y * 32767 / (img.height - 1))
        self.qmp({"execute": "input-send-event", "arguments": {"events": [
            {"type": "abs", "data": {"axis": "x", "value": ax}}, {"type": "abs", "data": {"axis": "y", "value": ay}}]}})
        time.sleep(0.3)

    def click(self, x, y):
        self.point(x, y)
        for down in (True, False):
            self.qmp({"execute": "input-send-event",
                      "arguments": {"events": [{"type": "btn", "data": {"down": down, "button": "left"}}]}})
            time.sleep(0.1)

    def keys(self, *combos):
        for combo in combos:
            self.qmp({"execute": "send-key", "arguments": {"keys": [{"type": "qcode", "data": k}
                                                                       for k in combo.split("-")]}})
            time.sleep(0.25)

    def type(self, text):
        names = {" ": "spc", ".": "dot", "-": "minus", "/": "slash", "'": "apostrophe", ";": "semicolon"}
        for ch in text:
            keys = ["shift", ch.lower()] if ch.isupper() else [names.get(ch, ch)]
            self.qmp({"execute": "send-key", "arguments": {"keys": [{"type": "qcode", "data": k} for k in keys]}})
            time.sleep(0.08)

    def stop(self):
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
        if not self.keep_disk:
            self.disk.unlink(missing_ok=True)


def u(n):
    return round(n * U)


# Where things are in Monet Setup (its 1440 x 900 grid, scaled).
SHEET = (u(64), u(64), u(604), H - u(64))
NEXT = (u(540), H - u(123))                               # inside Continue, Restart and Install
NAME_FIELD = (u(300), u(279))                             # person step: name entry
PASSWORD_FIELD = (u(300), u(388))                         # person step: password entry
AGAIN_FIELD = (u(300), u(475))                            # person step: the password again
TRY_AGAIN = (u(130), u(258))                              # failed step: Try again
ASK_AGAIN = (u(214), u(656))                              # Hello, Monet here can't start: Ask again and restart
DETAILS = (u(279), u(258))                                # failed step: Details (the install's log)


def brightness(img, box):
    return ImageStat.Stat(img.crop(box).convert("L")).mean[0]


def is_ink(img, point):
    r, g, b = img.getpixel(point)
    return r < 70 and g < 70 and b < 70


def blue_screen(img):
    """shim's blue screen (MokManager): EFI blue across the middle of the screen. OVMF draws it
    as an 80-column box with black on either side, so most of the screen isn't blue; and All
    set's pictures of it are small, never most of the middle."""
    middle = img.convert("RGB").crop((W // 2 - 200, H // 2 - 300, W // 2 + 200, H // 2 + 300)).resize((80, 120))
    pixels = middle.get_flattened_data() if hasattr(middle, "get_flattened_data") else middle.getdata()
    blue = sum(1 for r, g, b in pixels if b > 100 and r < 60 and g < 60)
    return blue > 0.6 * 80 * 120


def monet_started(journal):
    """The installed Monet's journal on the serial port: its hostname is "monet", the stick's
    "monet-setup"."""
    return re.search(r"\] monet [^\s\[]+\[\d+\]: ", journal) is not None


def monet_on_screen(img):
    """A screen that's neither Monet Setup, nor the blue screen, nor dark: Monet's own."""
    return not setup_showing(img) and not blue_screen(img) and brightness(img, (0, 0, W, H)) > 40


def enroll(vm, run, name):
    """On the blue screen: Enroll MOK, Continue, Yes, the password, then Reboot."""
    for _ in range(3):
        vm.keys("down", "ret")
        time.sleep(2)
    vm.type("monetsetup")
    vm.keys("ret")
    time.sleep(2)
    run.shot(name)
    vm.keys("ret")


def setup_showing(img):
    """The glass sheet (light) over the painting."""
    return brightness(img, (u(80), u(300), u(580), u(600))) > 170 and brightness(img, (u(900), u(20), W - 20, u(60))) < 200


def changed(a, b):
    """How different two screenshots are: 0 (the same) to 255."""
    return ImageStat.Stat(ImageChops.difference(a, b).convert("L")).mean[0]


def settle(vm, seconds, every=5, quiet=1.0):
    """The screen once it stops changing (and isn't black), or None after `seconds`.
    The wallpaper's light and the clock move a little; that's below `quiet`."""
    end = time.time() + seconds
    last = vm.screen()
    while time.time() < end:
        time.sleep(every)
        now = vm.screen()
        if changed(last, now) < quiet and brightness(now, (0, 0, now.width, now.height)) > 12:
            return now
        last = now
    return None


PASSWORD = "monet-test"


def tour(vm, run):
    """Monet as people see it, after the first start: the sign-in screen, the
    desktop, the app menu and its search, the restart and shut-down screen, the
    widget gallery, Files, Settings, and the lock screen, at rest, awake and
    unlocked. Returns whether the password unlocked it."""
    # Monet's start screen is a still painting too: the sign-in screen is the settled one after it
    # (0.9.3's test typed the password into the start screen).
    splash = vm.screen()
    end = time.time() + 600
    sign_in = settle(vm, 600, every=10)
    while sign_in and changed(sign_in, splash) < 2 and time.time() < end:
        sign_in = settle(vm, end - time.time(), every=10) or sign_in
    if not sign_in or changed(sign_in, splash) < 2:
        run.shot("sign-in-timeout")
        return False
    # Never Setup's Hello for Monet's sign-in screen (0.9.2's test took one for the other).
    if setup_showing(sign_in):
        run.shot("setup-not-monet")
        return False
    run.shot("sign-in")
    vm.type(PASSWORD)
    vm.keys("ret")
    time.sleep(30)
    # The first sign-in gives the account Monet's look, which redraws the desktop.
    settle(vm, 300, every=10)
    run.shot("first-sign-in")
    # Whatever opened by itself then (Bazzite's portal, Steam): close it, and
    # dismiss the leave screen in case nothing was open.
    for _ in range(3):
        vm.keys("alt-f4")
        time.sleep(3)
        vm.keys("esc")
        time.sleep(2)
    # Only the processor draws this PC's screen, so Monet starts without glass;
    # the look around is to show the glass, so turn it on, as Settings would.
    open_shortcut(vm, "ctrl-alt-t", TERMINAL_WINDOWS)
    run.checked_shot("terminal", TERMINAL_WINDOWS)
    type_in(vm, TERMINAL_WINDOWS, "/usr/libexec/monet-quick pref glass on")
    vm.keys("ret")
    time.sleep(10)
    require_focus(vm, TERMINAL_WINDOWS, seconds=0)
    vm.keys("ctrl-d")
    time.sleep(3)
    desktop = settle(vm, 90) or vm.screen()
    run.shot("desktop")
    vm.keys("meta_l")
    time.sleep(4)
    run.shot("app-menu")
    # Typing goes straight into the menu's search.
    type_in(vm, {"plasmashell", "org.kde.plasmashell"}, "te")
    time.sleep(4)
    run.checked_shot("app-menu", {"plasmashell", "org.kde.plasmashell"})
    vm.keys("esc")
    time.sleep(1)
    vm.keys("esc")
    time.sleep(2)
    # Ctrl+Alt+Del asks what to do: Monet's restart and shut-down screen.
    vm.keys("ctrl-alt-delete")
    time.sleep(5)
    run.shot("leave-screen")
    vm.keys("esc")
    time.sleep(3)
    # The widget gallery, opened the way Add Widgets… does, once Terminal has closed.
    open_shortcut(vm, "ctrl-alt-t", TERMINAL_WINDOWS)
    type_in(vm, TERMINAL_WINDOWS, "setsid -f sh -c 'sleep 4; busctl --user call org.kde.plasmashell /PlasmaShell org.kde.PlasmaShell toggleWidgetExplorer'")
    vm.keys("ret")
    time.sleep(1)
    require_focus(vm, TERMINAL_WINDOWS, seconds=0)
    vm.keys("ctrl-d")
    time.sleep(10)
    run.shot("widget-gallery")
    vm.keys("esc")
    time.sleep(2)
    vm.keys("meta_l-e")
    time.sleep(10)
    settle(vm, 60)
    run.checked_shot("files", FILES_WINDOWS)
    vm.keys("alt-f4")
    time.sleep(3)
    # Monet's Command Bar uses Super+R. Alt+Space belongs to window controls
    # on this desktop and cannot open search when only the desktop is active.
    open_shortcut(vm, "meta_l-r", RUNNER_WINDOWS)
    type_in(vm, RUNNER_WINDOWS, "monet-settings")
    time.sleep(3)
    require_focus(vm, RUNNER_WINDOWS, seconds=0)
    vm.keys("ret")
    time.sleep(8)
    settle(vm, 60)
    run.checked_shot("settings", SETTINGS_WINDOWS)
    vm.keys("esc")
    time.sleep(3)
    lock_mark = len(vm.serial())
    vm.keys("meta_l-l")
    time.sleep(8)
    settle(vm, 60)
    require_lock(vm, True, lock_mark)
    run.tour_checks['lock'] = dict(verified=True)
    run.shot("lock-screen")
    vm.keys("shift_r")
    time.sleep(3)
    awake = run.shot("lock-screen-awake")
    require_lock(vm, True, lock_mark, seconds=0)
    unlock_mark = len(vm.serial())
    vm.type(PASSWORD)
    vm.keys("ret")
    time.sleep(8)
    back = settle(vm, 60) or vm.screen()
    run.shot("unlocked")
    require_lock(vm, False, unlock_mark)
    run.tour_checks['unlock'] = dict(verified=True)
    return True


class Run:
    def __init__(self, vm, out):
        self.vm, self.out, self.n = vm, Path(out), 0
        self.out.mkdir(parents=True, exist_ok=True)
        self.tour_checks = {}

    def checked_shot(self, name, resources):
        before = require_focus(self.vm, resources)
        picture = self.shot(name)
        after = require_focus(self.vm, resources, seconds=0)
        if before != after:
            raise RuntimeError(name + ' changed during capture')
        self.tour_checks[name] = dict(verified=True, window=after)
        return picture

    def tour_result(self, unlocked=False, error=None):
        required = ('terminal', 'app-menu', 'files', 'settings', 'lock', 'unlock')
        result = dict(complete=not error and unlocked and all(self.tour_checks.get(name, {}).get('verified') is True for name in required),
                      unlocked=unlocked, apps=self.tour_checks, error=error)
        (self.out / 'desktop-tour.json').write_text(json.dumps(result, indent=2) + '\n')
        print('tour: ' + ('complete' if result['complete'] else 'INCOMPLETE; see desktop-tour.json'), flush=True)
        return result['complete']

    def desktop_tour(self):
        """An installed desktop must also complete the everyday walkthrough."""
        try:
            unlocked = tour(self.vm, self)
            complete = self.tour_result(unlocked=unlocked)
            print("tour: the lock screen " + ("unlocked with the password" if unlocked else "did NOT unlock"), flush=True)
            return 0 if complete else 10
        except Exception as error:
            self.tour_result(error=str(error))
            print(f"tour: stopped ({error})", flush=True)
            self.shot("tour-stopped")
            return 10

    def shot(self, name):
        self.n += 1
        img = self.vm.screen()
        img.save(self.out / f"{self.n:02d}-{name}.png")
        print(f"{time.strftime('%H:%M:%S')} screenshot {self.n:02d}-{name}", flush=True)
        return img

    def wait(self, test, seconds, every=3, name=None):
        end = time.time() + seconds
        while time.time() < end:
            img = self.vm.screen()
            if test(img):
                return img
            time.sleep(every)
        if name:
            self.shot(name + "-timeout")
        return None


    def exercise(self, full):
        vm, run = self.vm, self
        time.sleep(8)
        run.shot("firmware")
        time.sleep(12)
        run.shot("starting")
        if not run.wait(setup_showing, 300, name="setup"):
            print("Monet Setup didn't appear")
            return 2
        time.sleep(3)
        run.shot("hello")
        vm.click(*NEXT)
        time.sleep(2)
        run.shot("network")
        vm.click(*NEXT)
        time.sleep(2)
        run.shot("person")
        vm.click(*NAME_FIELD)
        vm.type("Test Player")
        vm.click(*PASSWORD_FIELD)
        vm.type("monet-test")
        vm.click(*AGAIN_FIELD)
        vm.type("monet-test")
        time.sleep(1)
        run.shot("person-filled")
        vm.click(*NEXT)
        time.sleep(3)
        run.shot("apps")
        vm.click(*NEXT)
        time.sleep(3)
        run.shot("ready")
        if not full:
            return 0
        # Ready focuses the drive selector. This VM owns one fresh disposable
        # disk and has no TPM. Exercise the same explicit selection/review as a
        # person; no installer-only bypass or preselected destructive target.
        vm.keys('spc', 'home', 'down', 'ret')
        time.sleep(3)
        vm.keys('tab', 'tab', 'tab', 'spc')                 # Refresh, Keep, Erase
        vm.keys('tab', 'tab', 'spc')                        # Gentler, confirm drive
        time.sleep(1)
        run.shot('drive-reviewed')
        vm.click(*NEXT)                                    # Erase drive & install
        # Off the buttons: resting on Restart, the pointer hid it (0.9.1's install was all set
        # at 8 minutes, and the test waited the full hour).
        vm.point(W - u(40), H // 2)
        start = time.time()
        while time.time() - start < 3600:
            time.sleep(60)
            img = run.shot(f"installing-{int((time.time() - start) // 60)}m")
            if is_ink(img, NEXT):                          # Restart: done
                break
            if is_ink(img, TRY_AGAIN):
                run.shot("failed")
                vm.click(*DETAILS)
                time.sleep(2)
                run.shot("failed-details")
                return 3
        else:
            return 4
        run.shot("all-set")
        # The stick taken out, as All set asks: from here the PC starts from its disk.
        vm.start_first("disk")
        vm.click(*NEXT)
        # The firmware's blue screen for Universal Blue's driver key. First Continue boot, as
        # people choose by mistake: Secure Boot refuses Monet, GRUB waits 10 s on its error
        # and falls back to monet-trust, which asks the firmware again and restarts by itself
        # (half a minute after saying so). A picture every 6 s shows the way.
        if not run.wait(blue_screen, 120, name="mok"):
            return 5
        run.shot("mok")
        vm.keys("ret")                                     # Continue boot
        run.wait(lambda img: not blue_screen(img), 30)
        started, back = time.time(), False
        while not back and time.time() - started < 150:
            time.sleep(6)
            back = blue_screen(run.shot(f"after-continue-{int(time.time() - started):03d}s"))
        if back:
            print("fallback: the blue screen came back after Continue boot", flush=True)
        else:
            print("fallback: the blue screen did NOT come back after Continue boot", flush=True)
            # The other way back: started from the stick, Setup sees a Monet that can't start yet
            # and asks again (Ask again and restart), then the PC starts from its disk.
            vm.start_first("stick")
            vm.reset()
            if not run.wait(setup_showing, 240, name="stick"):
                return 6
            time.sleep(5)
            run.shot("stick-hello")
            vm.start_first("disk")
            vm.click(*ASK_AGAIN)
            if not run.wait(blue_screen, 240, name="mok-asked-again"):
                print("stick: Ask again and restart did NOT bring the blue screen back", flush=True)
                return 6
            print("stick: the blue screen came back after Ask again and restart", flush=True)
        run.shot("mok-again")
        # Now as All set shows it: Enroll MOK, Continue, Yes, the password, Reboot.
        mark = len(vm.serial())
        enroll(vm, run, "mok-done")
        # Monet itself must start now (its journal on the serial port, or a screen that's
        # neither Setup nor the blue screen), or Setup doesn't ship.
        # The screen only counts after three minutes: the start's splash is the stick's painting too.
        rebooted = time.time()
        end, up = rebooted + 600, False
        while not up and time.time() < end:
            time.sleep(10)
            up = monet_started(vm.serial()[mark:]) or (time.time() - rebooted > 180 and monet_on_screen(vm.screen()))
        if not up:
            run.shot("monet-didnt-start")
            print("monet: did NOT start after the blue screen", flush=True)
            return 8
        print("monet: " + ("its journal says it started" if monet_started(vm.serial()[mark:])
                           else "its screen is up (no journal on the serial port)"), flush=True)
        run.shot("monet-starting")
        return run.desktop_tour()


def exercise(args, work, paths, runtime):
    finished = threading.Event()
    capacity_failure = threading.Event()
    vm = None

    def watch_host():
        while not finished.wait(1):
            try:
                problem = host_capacity(paths, disk_reserve=args.disk_reserve_gib * GIB)
            except OSError as error:
                problem = f"Couldn't check host capacity ({error})."
            if problem:
                capacity_failure.set()
                print(f"Stopping the Setup VM. {problem}", file=sys.stderr, flush=True)
                vm.stop()
                return

    watcher = threading.Thread(target=watch_host)
    try:
        vm = VM(args.iso, work, runtime=runtime, keep_disk=args.keep_disk)
        watcher.start()
        result = Run(vm, args.screens).exercise(args.install)
    except (OSError, ValueError):
        # The QMP connection can disappear when the capacity check stops QEMU.
        if not capacity_failure.is_set():
            raise
        result = 9
    finally:
        finished.set()
        if watcher.ident is not None:
            watcher.join()
        if vm is not None:
            vm.stop()
    return 9 if capacity_failure.is_set() else result


def main(argv=None):
    parser = argparse.ArgumentParser(description="Exercise Monet Setup in a disposable VM.")
    parser.add_argument("iso")
    parser.add_argument("screens", type=Path)
    parser.add_argument("--install", action="store_true", help="complete installation and boot the guest")
    parser.add_argument("--keep-disk", action="store_true", help="retain the disposable guest disk alongside the VM logs")
    parser.add_argument("--disk-reserve-gib", type=int, default=DISK_RESERVE // GIB,
                        help="keep at least this many GiB free on the output and VM disk filesystems")
    args = parser.parse_args(argv)
    if args.disk_reserve_gib < 1:
        parser.error("--disk-reserve-gib must be positive")

    work = args.screens.parent / "vm-work"
    paths = (work, args.screens) if args.keep_disk else (work, args.screens, DISK_SCRATCH)
    problem = host_capacity(paths, disk_reserve=args.disk_reserve_gib * GIB, starting=True)
    if problem:
        parser.exit(9, f"Setup VM did not start. {problem}\n")

    work.mkdir(parents=True, exist_ok=True)
    # The logs and retained disk in this directory belong to one run at a time.
    with (work / "run.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.exit(1, f"A Setup VM is already using {work}.\n")
        # A short path also keeps the QMP socket usable in deeply nested workspaces.
        with tempfile.TemporaryDirectory(prefix="monet-setup-vm-", dir=DISK_SCRATCH) as scratch:
            return exercise(args, work, paths, Path(scratch))


if __name__ == "__main__":
    def interrupted(signum, _frame):
        raise SystemExit(128 + signum)

    signal.signal(signal.SIGTERM, interrupted)
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
