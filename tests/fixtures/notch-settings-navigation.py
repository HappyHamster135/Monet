#!/usr/bin/env python3
"""Real GPU-composited widget navigation must retain its Wayland window."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def client():
    sys.path.insert(0, str(ROOT/'linux/share/monet/utilities'))
    from PySide6.QtCore import QEvent, QObject, QPointF, QSettings, Qt
    from PySide6.QtGui import QColor, QKeySequence, QPalette
    from PySide6.QtQuick import QSGRendererInterface
    from PySide6.QtQuickWidgets import QQuickWidget
    from PySide6.QtQml import QQmlExpression
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QToolButton
    from notch_settings import NotchSettingsWindow
    from notch_settings_style import apply_style
    from window import Window
    from tests.test_resume import r

    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    owner = Window('/usr/libexec', defer_catalog=True)
    owner.settings = QSettings(str(Path.home()/'fixture.ini'), QSettings.IniFormat)
    window = NotchSettingsWindow(owner)
    window.setWindowTitle('Monet tab stability fixture')

    class SurfaceWatch(QObject):
        def __init__(self):
            super().__init__()
            self.events = []

        def eventFilter(self, watched, event):
            if event.type() == QEvent.PlatformSurface:
                self.events.append(str(event.surfaceEventType()))
            return False

    def snapshot():
        return r.kwin_script('reply(workspace.stackingOrder.filter(w=>w.caption==="Monet tab stability fixture")'
                             '.map(w=>({id:String(w.internalId),rect:rect(w.frameGeometry)})));')

    from actions import notch_shortcuts
    requests = []
    state = dict(ok=True, mode='compact', layout={}, options={}, shortcuts=notch_shortcuts(), tabs=['music','activity','time','clipboard'])

    def worker(args, done, *unused, **kwargs):
        requests.append(args[1:])
        assert args[1] in ('notch-screens', 'panel-notch'), args
        if len(args) > 3 and args[3].startswith('tabs-'):
            state['tabs'] = args[3][5:].split(',')
        if len(args) > 3 and args[3].startswith('rail-'):
            _, side, value = args[3].split('-', 2)
            state['layout'][side+'Rail'] = value
        done(json.dumps([dict(id=93, screen=0)] if args[1] == 'notch-screens' else
                        state))

    def control(name):
        quick = window.layout_view
        expression = QQmlExpression(quick.rootContext(), quick.quickWindow(), '''
            (function() {
                const pending = [contentItem];
                while (pending.length) {
                    const item = pending.pop();
                    if (item.objectName === %s) return item;
                    for (const child of item.children) pending.push(child);
                }
                return null;
            })()
        ''' % json.dumps(name))
        item, _ = expression.evaluate()
        assert not expression.hasError(), expression.error().toString()
        assert item is not None, name
        return item

    def center(name):
        item = control(name)
        if name.startswith('notchShortcut-'):
            exp=QQmlExpression(window.layout_view.rootContext(),item,'(function(){let p=parent;while(p){if(p.contentY!==undefined && p.contentItem){const y=mapToItem(p.contentItem,0,0).y;p.contentY=Math.max(0,Math.min(p.contentHeight-p.height,y-p.height/2));break;}p=p.parent;}})()')
            exp.evaluate();assert not exp.hasError(),exp.error().toString();QTest.qWait(30)
        return item.mapToScene(QPointF(item.width()/2,item.height()/2)).toPoint()

    def capture(name):
        if folder := os.environ.get('MONET_NOTCH_SETTINGS_ARTIFACTS'):
            path = Path(folder); path.mkdir(parents=True, exist_ok=True)
            window.layout_view.grabFramebuffer().save(str(path/(name+'.png')))

    watch = SurfaceWatch()
    try:
        with patch.object(owner, 'worker', side_effect=worker), \
                patch('notch_shortcuts.current', return_value=QKeySequence()):
            window.open_page('overview')
            QTest.qWait(700)
            assert requests == [], 'Opening Overview should not load the notch editor'
            window.windowHandle().installEventFilter(watch)
            first = snapshot()
            assert len(first) == 1, first
            # The first click on an Overview card must navigate without
            # accidentally passing clicked(bool) as the destination route.
            QTest.mouseClick(window.pages['overview'].cards[0], Qt.LeftButton)
            QTest.qWait(250)
            assert window.navigation.currentItem().data(Qt.UserRole) == 'layout'
            assert snapshot() == first and watch.events == []
            for route in ('radial', 'layout', 'content', 'activity', 'behavior', 'overview', 'layout'):
                item = next(window.navigation.item(i) for i in range(window.navigation.count())
                            if window.navigation.item(i).data(Qt.UserRole) == route)
                window.navigation.scrollToItem(item)
                QTest.mouseClick(window.navigation.viewport(), Qt.LeftButton,
                                 pos=window.navigation.visualItemRect(item).center())
                QTest.qWait(250)
                assert window.navigation.currentItem() is item, route
                assert watch.events == [], (route, watch.events)
                assert snapshot() == first, (route, first, snapshot())
                if route in ('layout', 'content', 'activity', 'behavior'):
                    page = window.pages['layout']
                    assert page.status() == QQuickWidget.Ready, page.errors()
                    assert page.isVisibleTo(window)
                    assert window.bridge.page == ('layout', 'content', 'activity', 'behavior').index(route)
                    assert page.quickWindow().rendererInterface().graphicsApi() == QSGRendererInterface.OpenGL
            assert requests == [['notch-screens'], ['panel-notch', '93']], requests

            window.select_route('content'); QTest.qWait(100)
            quick = window.layout_view
            start,end = center('notchGrip-music'),center('notchGrip-time')
            end.setY(end.y()+8)
            QTest.mousePress(quick,Qt.LeftButton,pos=start)
            for step in range(1,11): QTest.mouseMove(quick,start+(end-start)*step/10,20)
            assert control('notchPageDragArea').property('moving')
            capture('page-drag')
            QTest.mouseRelease(quick,Qt.LeftButton,pos=end); QTest.qWait(230)
            assert state['tabs'] == ['activity','time','music','clipboard'], requests
            window.select_route('layout'); QTest.qWait(100)
            QTest.mouseClick(quick,Qt.LeftButton,pos=center('notchShortcut-0')); QTest.qWait(80)
            control('notchShortcutCategory').setProperty('currentIndex',2); QTest.qWait(30)
            capture('shortcut-chooser')
            QTest.mouseClick(quick,Qt.LeftButton,pos=center('notchPickShortcut-clipboard')); QTest.qWait(80)
            assert state['layout']['leftRail'] == 'clipboard', requests
            assert snapshot() == first and watch.events == []
            window.select_route('content'); QTest.qWait(100)
            for key in ('music','clipboard','calendar','controls','captures','tool-snippets'):
                control('notchVisualEditor').setProperty('selected',key); QTest.qWait(50)
                capture('preview-'+key)

            # GPU composition must not punch transparent holes through the
            # paper between cards, including after a live appearance change.
            window.select_route('behavior')
            for dark,paper in ((False,'#fbfaf7'),(True,'#1f1e1c'),(False,'#fbfaf7')):
                palette=QPalette(app.palette());palette.setColor(QPalette.Window,QColor(paper))
                app.setPalette(palette);apply_style(window,dark);QTest.qWait(200)
                image=window.pages['layout'].grabFramebuffer()
                for x,y in ((2,2),(image.width()-3,2)):
                    pixel=image.pixelColor(x,y)
                    assert pixel.alpha()==255 and pixel.name()==paper, (dark,x,y,pixel.getRgb())
                assert image.pixelColor(2,image.height()-3).alpha()==255

            # Exercise real compositor drags away from the exact edge: Qt
            # synthetic clicks alone have no Wayland pointer serial to resize.
            sys.path.insert(0,str(ROOT/'tests/fixtures'))
            from wayland_pointer import Pointer
            pointer=Pointer(Path(os.environ['XDG_RUNTIME_DIR'])/os.environ['WAYLAND_DISPLAY'])
            baseline=dict(x=180,y=100,width=840,height=640)
            try:
                for horizontal,vertical in ((-1,0),(1,0),(0,-1),(0,1),(-1,-1),(1,-1),(-1,1),(1,1)):
                    r.kwin_script('const w=workspace.stackingOrder.find(w=>w.caption==="Monet tab stability fixture");'
                                  'w.frameGeometry='+json.dumps(baseline)+';reply(true);')
                    QTest.qWait(150)
                    inset=20 if horizontal and vertical else 9
                    x=baseline['x']+(inset if horizontal<0 else baseline['width']-inset if horizontal>0 else baseline['width']//2)
                    y=baseline['y']+(inset if vertical<0 else baseline['height']-inset if vertical>0 else baseline['height']//2)
                    # The top-right window button keeps its complete target;
                    # grab the roomy margin beside it instead of the button.
                    if horizontal==1 and vertical==-1:x=baseline['x']+baseline['width']-9
                    pointer.point(x,y);QTest.qWait(100)
                    pointer.button(True);QTest.qWait(80)
                    pointer.point(x+30*horizontal,y+25*vertical);QTest.qWait(150)
                    pointer.button(False);QTest.qWait(100)
                    actual=snapshot()[0]['rect']
                    expected=dict(x=180-(30 if horizontal<0 else 0),y=100-(25 if vertical<0 else 0),
                                  width=840+(30 if horizontal else 0),height=640+(25 if vertical else 0))
                    assert actual==expected, (horizontal,vertical,actual,expected)
                    assert snapshot()[0]['id']==first[0]['id'] and watch.events==[], watch.events
            finally:
                pointer.button(False);pointer.sock.close()
            close = window.findChild(QToolButton, 'settings-close')
            QTest.mouseClick(close, Qt.LeftButton)
            assert not window.isVisible()
            window.open_page('overview')
            QTest.qWait(300)
            assert window.isVisible()
            QTest.mouseClick(close, Qt.LeftButton)
            assert not window.isVisible()
            print('Native notch settings: navigation, opaque light/dark paper, all eight resize directions and close/reopen pass')
    finally:
        window.close()
        window.deleteLater()
        owner.deleteLater()
        QTest.qWait(30)


def run():
    from tools.test import private_session, stop
    with private_session() as env:
        env.update(KWIN_COMPOSE='O2', LIBGL_ALWAYS_SOFTWARE='1', LP_NUM_THREADS='1',
                   QT_FORCE_STDERR_LOGGING='1', QSG_RHI_BACKEND='opengl')
        # Software Qt Quick bypasses the surface recreation this test detects.
        # Mesa still renders the real OpenGL composition path on headless hosts.
        env.pop('QT_QUICK_BACKEND', None)
        compositor = Path(env['HOME'])/'kwin_wayland'
        shutil.copyfile(shutil.which('kwin_wayland'), compositor)
        compositor.chmod(0o700)
        logpath = Path(env['HOME'])/'notch-tabs.log'
        with logpath.open('w') as log:
            process = subprocess.Popen([str(compositor), '--virtual', '--width', '1280', '--height', '900',
                '--no-lockscreen', '--no-global-shortcuts', '--no-kactivities', '--socket', 'monet-notch-tabs'],
                env=env, stdout=log, stderr=log, start_new_session=True)
            try:
                for _ in range(100):
                    if (Path(env['XDG_RUNTIME_DIR'])/'monet-notch-tabs').exists():
                        break
                    time.sleep(.1)
                env.update(QT_QPA_PLATFORM='wayland', WAYLAND_DISPLAY='monet-notch-tabs')
                subprocess.run([sys.executable, __file__, '--client'], env=env, check=True, timeout=45)
            except Exception:
                log.flush()
                print(logpath.read_text()[-6000:], file=sys.stderr)
                raise
            finally:
                stop(process)


if __name__ == '__main__':
    client() if '--client' in sys.argv else run()
