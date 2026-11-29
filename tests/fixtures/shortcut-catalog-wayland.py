#!/usr/bin/env python3
"""Exercise foreign shortcut edits against a private real KGlobalAccel daemon."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import time
from unittest.mock import patch
import dbus
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'linux/share/monet/utilities')]
from tools.test import private_session,stop
from PySide6.QtGui import QKeySequence
import shortcut_catalog as catalog

with private_session() as env:
    processes=[];log=open('/tmp/monet-shortcut-native-daemon.log','w')
    def launch(args):
        p=subprocess.Popen(args,env=env,stdout=log,stderr=log,start_new_session=True);processes.append(p);return p
    try:
        executable=Path(env['HOME'])/'kwin_wayland';shutil.copyfile(shutil.which('kwin_wayland'),executable);executable.chmod(0o700)
        env.update(KWIN_COMPOSE='O2',LIBGL_ALWAYS_SOFTWARE='1')
        launch([str(executable),'--virtual','--width','800','--height','600','--no-lockscreen','--no-kactivities','--socket','shortcut-test'])
        for _ in range(100):
            if Path(env['XDG_RUNTIME_DIR'],'shortcut-test').exists():break
            time.sleep(.05)
        else:raise AssertionError('Private compositor failed to start')
        env.update(QT_QPA_PLATFORM='wayland',WAYLAND_DISPLAY='shortcut-test')
        # Wayland KWin hosts KGlobalAccel itself. A second daemon would compete
        # for its D-Bus name and cannot register input on the private compositor.
        bus=dbus.bus.BusConnection(env['DBUS_SESSION_BUS_ADDRESS'])
        for _ in range(100):
            if bus.name_has_owner('org.kde.kglobalaccel'):break
            time.sleep(.05)
        else:raise AssertionError('Private shortcut daemon failed to start')
        api=dbus.Interface(bus.get_object('org.kde.kglobalaccel','/kglobalaccel'),'org.kde.KGlobalAccel')
        action=['monet-test','first','Monet test','First action'];other=['monet-test','second','Monet test','Second action']
        for details,key in [(action,'Ctrl+Alt+Shift+F18'),(other,'Ctrl+Alt+Shift+F19')]:
            api.doRegister(details);api.setShortcutKeys(details,catalog.packed([QKeySequence(key)]),dbus.UInt32(6))
        with patch.object(catalog,'registry',return_value=api):
            catalog.assign(action,[QKeySequence('Ctrl+Alt+Shift+F20'),QKeySequence('Ctrl+Alt+Shift+F21')])
            assert {s.toString() for s in catalog.current(action)}=={'Ctrl+Alt+Shift+F20','Ctrl+Alt+Shift+F21'}
            try:catalog.assign(action,[QKeySequence('Ctrl+Alt+Shift+F19')])
            except ValueError as error:assert 'Second action' in str(error),error
            else:raise AssertionError('Conflicting key was accepted')
            assert len(catalog.current(action))==2
            catalog.assign(action,[]);assert not catalog.current(action)
        print('PASS: native shortcut assignment, alternate keys, same-component conflict and clear')
    finally:
        for process in reversed(processes):
            if process.poll() is None:stop(process)
        log.close()
