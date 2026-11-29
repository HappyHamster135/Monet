#!/usr/bin/env python3
"""Editor placement on two private KWin outputs, including scale and reconnect."""
import importlib.machinery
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


def load(name):
    loader = importlib.machinery.SourceFileLoader(name.replace('-', '_'), str(ROOT/'linux/libexec'/name))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


def client():
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtTest import QTest
    app = QGuiApplication(['plasmashell'])
    app.setApplicationName('plasmashell')
    app.setDesktopFileName('org.kde.plasmashell')
    app.setQuitOnLastWindowClosed(False)
    resume = load('monet-resume')
    editor = load('monet-editor-window')
    engine = QQmlApplicationEngine()
    warnings = []
    engine.warnings.connect(lambda values: warnings.extend(v.toString() for v in values))
    engine.loadData(b'''import QtQuick
import QtQuick.Window
Window {
    width:640; height:600; visible:true
    title:"Monet display fixture"
    flags: Qt.Window | Qt.FramelessWindowHint
    Rectangle { anchors.fill:parent; color:"#243d37" }
}''')
    assert engine.rootObjects(), warnings
    window = engine.rootObjects()[0]
    QTest.qWait(700)
    def script(source): return resume.kwin_script(source)
    def state():
        return script('reply(workspace.stackingOrder.filter(w=>w.caption==="Monet display fixture").map(capture));')[0]
    def doctor(*args):
        subprocess.run(['kscreen-doctor', *args], check=True, capture_output=True, timeout=15)
        QTest.qWait(500)
    def geometry(action):
        result = editor.run(action, 'Panel-99990', 'Monet display fixture', runner=script)
        assert result['ok'], result
        QTest.qWait(200)
    try:
        outputs = script('reply(workspace.screens.map(o=>({name:o.name,geometry:rect(o.geometry)})));')
        assert len(outputs) == 2, outputs
        first, second = [o['name'] for o in outputs]
        doctor('output.'+second+'.scale.1.5')
        outputs = script('reply(workspace.screens.map(o=>({name:o.name,geometry:rect(o.geometry)})));')
        target = next(o['geometry'] for o in outputs if o['name'] == second)
        wanted = dict(x=target['x']+20, y=target['y']+20,
                      width=min(640,target['width']-40), height=min(600,target['height']-40))
        script('const w=workspace.stackingOrder.find(w=>w.caption==="Monet display fixture");w.frameGeometry='+json.dumps(wanted)+';reply(true);')
        QTest.qWait(400)
        geometry('capture')
        path = editor.STATE/'Panel-99990.json'
        saved = json.loads(path.read_text())
        assert saved['screen'] == second, saved
        for _ in range(2):
            doctor('output.'+second+'.disable')
            geometry('restore')
            current = state(); r,a = current['rect'],current['area']
            assert current['screen'] == first, current
            assert a['x'] <= r['x'] and r['x']+r['width'] <= a['x']+a['width']+1, current
            assert a['y'] <= r['y'] and r['y']+r['height'] <= a['y']+a['height']+1, current
            geometry('capture')
            assert json.loads(path.read_text()) == saved, 'Fallback overwrote intended display'
            doctor('output.'+second+'.enable')
            geometry('restore')
            current = state()
            assert current['screen'] == second, current
            assert all(abs(current['rect'][key]-saved['rect'][key])<=1 for key in saved['rect']), (current,saved)
        assert not warnings, warnings
        print('Native editor: mixed 100%/150% outputs, two disconnect/reconnect cycles and saved geometry passed', flush=True)
    finally:
        window.close()


def run():
    from tools.test import private_session, stop
    with private_session() as env:
        env.update(KWIN_COMPOSE='O2', LIBGL_ALWAYS_SOFTWARE='1', QT_FORCE_STDERR_LOGGING='1', QT_QUICK_BACKEND='software', LP_NUM_THREADS='1')
        home = Path(env['HOME'])
        compositor = home/'kwin_wayland'
        shutil.copyfile(shutil.which('kwin_wayland'), compositor); compositor.chmod(0o700)
        logpath = home/'editor-displays.log'
        with logpath.open('w') as log:
            process = subprocess.Popen([str(compositor),'--virtual','--width','1280','--height','900',
                '--output-count','2','--no-lockscreen','--no-global-shortcuts','--no-kactivities',
                '--socket','monet-editor-displays'],env=env,stdout=log,stderr=log,start_new_session=True)
            try:
                for _ in range(100):
                    if (Path(env['XDG_RUNTIME_DIR'])/'monet-editor-displays').exists(): break
                    time.sleep(.1)
                env.update(QT_QPA_PLATFORM='wayland', WAYLAND_DISPLAY='monet-editor-displays')
                subprocess.run([sys.executable,__file__,'--client'],env=env,check=True,timeout=60)
            except Exception:
                log.flush(); print(logpath.read_text()[-6000:],file=sys.stderr); raise
            finally: stop(process)


if __name__ == '__main__':
    client() if '--client' in sys.argv else run()
