#!/usr/bin/env python3
"""Exercise the built shutdown service against private mock buses, never logind."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop

spec = importlib.util.spec_from_file_location('firmware_fixture', Path(__file__).with_name('firmware-shutdown.py'))
f = importlib.util.module_from_spec(spec); spec.loader.exec_module(f)

class Logind(dbus.service.Object):
    def __init__(self, bus, denied=False):
        self.name = dbus.service.BusName('org.freedesktop.login1', bus, do_not_queue=True)
        super().__init__(self.name, '/org/freedesktop/login1')
        self.events = []; self.denied = denied
    def record(self, action, interactive):
        assert interactive
        self.events.append(action)
        if self.denied:
            raise dbus.exceptions.DBusException('Denied', name='org.freedesktop.DBus.Error.AccessDenied')
    @dbus.service.method('org.freedesktop.login1.Manager', in_signature='b')
    def Reboot(self, interactive): self.record('reboot', interactive)
    @dbus.service.method('org.freedesktop.login1.Manager', in_signature='b')
    def PowerOff(self, interactive): self.record('poweroff', interactive)


def check(binary, outcome):
    with f.private_session() as env:
        env['DBUS_SYSTEM_BUS_ADDRESS'] = env['DBUS_SESSION_BUS_ADDRESS']
        bus = dbus.bus.BusConnection(env['DBUS_SESSION_BUS_ADDRESS'], mainloop=DBusGMainLoop())
        cover = dbus.service.BusName('org.monet.ShutdownCover', bus, do_not_queue=True) if outcome != 'no-cover' else None
        x11, wayland, logind = f.X11Session(bus), f.WaylandSession(bus), Logind(bus, outcome == 'denied')
        blocked = []
        bus.add_signal_receiver(lambda: blocked.append(True), signal_name='shutdownBlocked', dbus_interface='org.kde.Shutdown')
        process = subprocess.Popen([binary], env=env, start_new_session=True)
        try:
            f.wait_for(lambda: bus.name_has_owner('org.kde.Shutdown'))
            def call(method):
                cmd = subprocess.Popen(['busctl', '--user', 'call', 'org.kde.Shutdown', '/Shutdown', 'org.kde.Shutdown', method], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
                try:
                    f.wait_for(lambda: cmd.poll() is not None)
                    out, err = cmd.communicate(); assert cmd.returncode == 0, err
                    return out.strip()
                finally: f.stop(cmd)
            assert call('forcePendingShutdown') == 'b false'
            assert call('cancelPendingShutdown') == 'b false'
            assert not logind.events
            call('logout' if outcome == 'logout' else 'logoutAndShutdown' if outcome == 'poweroff' else 'logoutAndReboot')
            f.wait_for(lambda: x11.pending is not None)
            if outcome in ('no-cover', 'logout'):
                assert call('forcePendingShutdown') == 'b false'
                x11.pending[0](False)
                f.wait_for(lambda: process.poll() is not None)
                assert not logind.events
            elif outcome == 'cancel':
                assert call('cancelPendingShutdown') == 'b true'
                f.wait_for(lambda: process.poll() is not None and x11.reset)
                assert not logind.events
            else:
                x11.pending[0](True)
                f.wait_for(lambda: wayland.pending is not None)
                wayland.pending[0](False)
                f.wait_for(lambda: bool(blocked))
                assert process.poll() is None and not logind.events
                assert call('forcePendingShutdown') == ('b false' if outcome == 'denied' else 'b true')
                if outcome == 'denied':
                    assert process.poll() is None
                    assert call('cancelPendingShutdown') == 'b true'
                f.wait_for(lambda: process.poll() is not None)
                assert logind.events == ['poweroff' if outcome == 'poweroff' else 'reboot']
            return dict(blocked=bool(blocked), mock_power_calls=logind.events, exited=process.returncode == 0)
        finally:
            f.stop(process)
            del cover
            bus.close()

if __name__ == '__main__':
    binary = str(Path(sys.argv[1]).resolve(strict=True))
    print(json.dumps({case: check(binary, case) for case in ('no-cover', 'logout', 'cancel', 'restart', 'poweroff', 'denied')}, indent=2))
