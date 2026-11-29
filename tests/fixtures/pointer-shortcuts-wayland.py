"""Real mouse/wheel shortcut delivery in an isolated KWin session (never the host)."""
import argparse
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'linux/share/monet/utilities')]
from tools.test import private_session, stop
from wayland_pointer import Pointer


def worker(driver_path, plugin=None):
    import dbus
    from PySide6.QtCore import QObject, Slot, Qt
    from PySide6.QtDBus import QDBusConnection
    from PySide6.QtWidgets import QApplication, QWidget
    from tests.test_resume import r
    import pointer_shortcuts as bindings
    from shortcut_capture import ShortcutCapture
    app = QApplication([])
    if plugin:
        scene=Path.home()/'pointer-preview.qml'
        bus=dbus.SessionBus();scripting=bus.get_object('org.kde.KWin','/Scripting')
        ident=scripting.loadDeclarativeScript(str(scene),'monet-pointer-preview',dbus_interface='org.kde.kwin.Scripting',signature='ss')
        assert ident>=0
        bus.get_object('org.kde.KWin',f'/Scripting/Script{ident}').run(dbus_interface='org.kde.kwin.Script')
        from PySide6.QtTest import QTest
        QTest.qWait(250)
    assert os.environ['WAYLAND_DISPLAY'] == 'monet-pointer-shortcut-test'
    calls = []
    class Receiver(QObject):
        @Slot(str)
        def Present(self, payload): calls.append(json.loads(payload))
    receiver = Receiver()
    qtbus = QDBusConnection.sessionBus()
    assert qtbus.registerService('org.monet.Utilities')
    assert qtbus.registerObject('/Utilities', 'org.monet.Utilities', receiver, QDBusConnection.ExportAllSlots)
    class Target(QWidget):
        def __init__(self):
            super().__init__(); self.events=[];self.scrolls=[]
            self.setWindowTitle('Pointer shortcut target');self.resize(450,350)
        def mousePressEvent(self,e):self.events.append(('down',e.button().value));e.accept()
        def mouseDoubleClickEvent(self,e):self.mousePressEvent(e)
        def mouseReleaseEvent(self,e):self.events.append(('up',e.button().value));e.accept()
        def wheelEvent(self,e):self.scrolls.append(e.angleDelta().y());e.accept()
    def pump(seconds=.10):
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:app.processEvents();time.sleep(.002)
    bus=dbus.SessionBus()
    remote=dbus.Interface(bus.get_object('org.kde.KWin','/org/kde/KWin/EIS/RemoteDesktop'),'org.kde.KWin.EIS.RemoteDesktop')
    fd,cookie=remote.connectToEIS(dbus.Int32(2));fd=fd.take()
    driver=subprocess.Popen([str(driver_path),str(fd)],pass_fds=(fd,),stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    os.close(fd)
    def send(kind,x,y,wait=.07):
        driver.stdin.write(f'{kind} {x} {y}\n');driver.stdin.flush()
        assert driver.stdout.readline().strip()=='sent'
        pump(wait)
    try:
        assert driver.stdout.readline().strip()=='ready'
        target=Target();target.show();pump(.25)
        assert r.kwin_script('''for (const w of windows()) if(w.caption==='Pointer shortcut target') {
            w.frameGeometry={x:100,y:100,width:w.frameGeometry.width,height:w.frameGeometry.height};workspace.activeWindow=w;
        } reply(true)''')
        pointer=Pointer(Path(os.environ['XDG_RUNTIME_DIR'])/os.environ['WAYLAND_DISPLAY'],version=4)
        pointer.point(250,250);pump();pointer.click();pump();target.events.clear()
        assert bindings.available()
        bindings.assign('radial',{'kind':'button','value':16,'modifiers':0});pump()
        send('b',0x114,1);assert calls==[['radial','--pointer']],calls
        # Reload while the button is held: its matching release must still be consumed.
        bindings.assign('radial',None);pump();send('b',0x114,0)
        assert target.events==[],target.events
        send('b',0x114,1);send('b',0x114,0)
        assert target.events==[('down',16),('up',16)],target.events
        target.events.clear()
        bindings.assign('radial',{'kind':'wheel','value':'down','modifiers':(Qt.ControlModifier|Qt.ShiftModifier).value});pump()
        # Unmodified scrolling and the opposite direction remain normal app input.
        send('d',0,120);assert target.scrolls==[-120],target.scrolls
        pointer.key(29,True);pointer.key(42,True);pump()
        for _ in range(8):send('d',0,30,wait=.02)
        assert len(calls)==2,calls
        assert target.scrolls==[-120],target.scrolls
        send('d',0,-120);assert target.scrolls[-1]==120,target.scrolls
        pump(.4);send('d',0,120);assert len(calls)==3,calls
        pointer.key(42,False);pointer.key(29,False);pump()
        # Capturing an already assigned gesture must never launch its old action.
        bindings.assign('radial',{'kind':'button','value':16,'modifiers':0});pump()
        capture=ShortcutCapture(mouse=True,parent=target);capture.setGeometry(20,20,360,46);capture.show()
        geometry=r.kwin_script("const w=windows().find(w=>w.caption==='Pointer shortcut target');reply([w.clientGeometry.x,w.clientGeometry.y])");point=capture.rect().center()+capture.pos();pointer.point(geometry[0]+point.x(),geometry[1]+point.y());pump();pointer.click();pump();assert capture.recording,(capture.text(),geometry,point,target.events)
        send('b',0x114,1);send('b',0x114,0)
        assert capture.binding=={'kind':'button','value':16,'modifiers':0},capture.binding
        assert len(calls)==3,calls
        capture.begin();pump();pointer.key(29,True);pointer.key(42,True);pump();send('d',0,120)
        assert capture.binding=={'kind':'wheel','value':'down','modifiers':(Qt.ControlModifier|Qt.ShiftModifier).value},capture.binding
        pointer.key(42,False);pointer.key(29,False);pump()
        capture.hide();pointer.point(250,250);pump(.55);send('b',0x114,1);send('b',0x114,0)
        assert len(calls)==4,calls
        # No normal left click or release is lost after capturing and opening a menu.
        target.events.clear();pointer.click();pump()
        assert target.events==[('down',1),('up',1)],target.events
        bindings.assign('radial',None);pump()
        Path.home().joinpath('passed').touch()
        print('PASS: Mouse 5, modified wheel, burst debounce, ordinary input, capture, reload and paired releases')
    finally:
        driver.stdin.close();stop(driver);remote.disconnect(cookie)


def run(args):
    with private_session() as env:
        home=Path(env['HOME']);binary=home/'kwin_wayland'
        shutil.copyfile(shutil.which('kwin_wayland'),binary);binary.chmod(0o700)
        dest=home/'plugins/kwin/plugins';dest.mkdir(parents=True)
        shutil.copyfile(args.plugin,dest/'monet_pointer_shortcuts.so')
        if args.qml:
            folder=home/'pointer-qml';folder.mkdir()
            shutil.copyfile(args.plugin,folder/'libmonet_pointer_shortcuts_qml.so')
            (folder/'qmldir').write_text('module org.monet.pointerpreview\nplugin monet_pointer_shortcuts_qml\n')
            (home/'pointer-preview.qml').write_text('import QtQuick\nimport "'+folder.as_uri()+'" as Monet\nItem { Monet.PointerShortcuts {} }\n')
        if not args.qml:env['QT_PLUGIN_PATH']=str(dest.parents[1])
        env.update(QT_LOGGING_RULES='kwin_scripting.debug=true',QT_FORCE_STDERR_LOGGING='1',WAYLAND_DISPLAY='monet-pointer-shortcut-test',
            XDG_SESSION_TYPE='wayland',XDG_CURRENT_DESKTOP='KDE',QT_QPA_PLATFORM='wayland',
            LIBGL_ALWAYS_SOFTWARE='1',LP_NUM_THREADS='1')
        session=home/'session.sh';session.write_text('#!/bin/sh\nexec '+shlex.join([sys.executable,__file__,'--worker',str(args.driver.resolve()), *(['--plugin',str(args.plugin.resolve())] if args.qml else [])])+'\n');session.chmod(0o700)
        server=subprocess.Popen([binary,'--virtual','--width','900','--height','650','--no-lockscreen','--no-kactivities',
            '--socket',env['WAYLAND_DISPLAY'],'--exit-with-session',session],env=env,start_new_session=True)
        try:
            server.wait(timeout=45)
            assert (home/'passed').exists(),'Private mouse shortcut fixture failed'
        finally:stop(server)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--plugin',type=Path);parser.add_argument('--driver',type=Path);parser.add_argument('--worker');parser.add_argument('--qml',action='store_true')
    args=parser.parse_args()
    if args.worker:worker(args.worker,args.plugin)
    else:run(args)
