"""Real window discovery/actions and title eligibility in a private KWin session.

Window clients and the compositor are real. Resource rows are injected separately
to exercise late/absent cgroup metadata without requiring the host's systemd tree.
"""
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


def client(kind):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QDialog, QLabel, QVBoxLayout
    app = QApplication([])
    app.setDesktopFileName('com.bambulab.BambuStudio' if kind == 'bambu' else 'org.monet.fixture.' + kind)
    titles = ['Beta editor one', 'Beta editor two'] if kind == 'editor' else ['Beta ' + kind]
    windows = []
    for title in titles:
        window = QLabel(title)
        window.setWindowTitle(title)
        window.resize(320, 180)
        if kind == 'player': window.setWindowFlag(Qt.FramelessWindowHint)
        if kind == 'bambu': window.setWindowRole('mainframe')
        window.show(); windows.append(window)
    if kind == 'bambu':
        dialog = QDialog(windows[0]); dialog.setWindowTitle('Beta Bambu settings')
        dialog.setWindowRole('settings_dialog'); dialog.resize(250, 140)
        layout = QVBoxLayout(dialog); layout.addWidget(QLabel('Settings need window controls'))
        dialog.show(); windows.append(dialog)
    return app.exec()


def worker(output):
    import faulthandler
    faulthandler.dump_traceback_later(35)
    from PySide6.QtCore import QObject, QUrl, Slot
    from PySide6.QtWidgets import QApplication
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from PySide6.QtQuick import QQuickWindow
    from PySide6.QtTest import QTest
    from tests.test_resume import r
    print('Creating native task observer', flush=True)
    app = QApplication([]); app.setDesktopFileName('org.monet.fixture.monitor')
    print('Created Qt application', flush=True)
    class Words(QObject):
        @Slot(str, str, result=str)
        def i18nd(self, domain, text): return text
    engine = QQmlEngine(); words = Words()
    engine.rootContext().setContextObject(words)
    warnings = []; engine.warnings.connect(lambda items: warnings.extend(item.toString() for item in items))
    faces = ROOT / 'linux/share/ksysguard/sensorfaces'
    source = '''import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import org.kde.ksysguard.process as Process
import "APPS" as Monet
import "PERFORMANCE" as Performance
ApplicationWindow {
    id: scene
    visible: true; width: 720; height: 360; title: "Task Manager fixture"
    property var resourceRows: []
    onResourceRowsChanged: resourceModel.modelReset()
    function states() {
        return Performance.MonitorWindows.windows.filter(w => w.title.startsWith("Beta ")).map(w =>
            ({key: w.key, pid: w.pid, appId: w.appId, appName: w.appName, title: w.title, minimized: w.minimized}))
    }
    function listed() { return open.windows.map(w => w.title) }
    function act(key, close) { return Performance.MonitorWindows.act(key, close) }
    function setRows(rows) { resourceRows = rows }
    function filter(text) { fixtureTable.filterString = text }
    Item {
        id: fixtureTable
        property string filterString: "Beta "
        property QtObject sourceModel: QtObject {
            id: resourceModel
            property var enabledAttributes: ["appName", "menuId"]
            signal modelReset()
            function rowCount() { return scene.resourceRows.length }
            function index(row, column) { return {row: row, column: column} }
            function data(index, role) {
                const row = scene.resourceRows[index.row]
                return role === Process.ProcessDataModel.PIDs ? row.pids : row[enabledAttributes[index.column]]
            }
        }
    }
    ColumnLayout {
        anchors.fill: parent; anchors.margins: 16
        Monet.OpenWindows { id: open; table: fixtureTable; active: true }
        Item { Layout.fillHeight: true }
    }
}'''.replace('APPS', (faces / 'org.monet.applications/contents/ui').as_uri()).replace(
        'PERFORMANCE', (faces / 'org.monet.performance/contents/ui').as_uri())
    print('Loading task observer QML', flush=True)
    scene = output / 'fixture.qml'; scene.write_text(source)
    component = QQmlComponent(engine, QUrl.fromLocalFile(str(scene)), QQmlComponent.Asynchronous)
    deadline = time.monotonic() + 10
    while component.isLoading() and time.monotonic() < deadline:
        QTest.qWait(20)
    assert component.isReady(), [error.toString() for error in component.errors()]
    window = component.create()
    assert window is not None, warnings
    print('Loaded native task observer', flush=True)
    def wait(check, label):
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            QTest.qWait(30)
            if check(): return
        raise AssertionError(label + ': ' + str(states()) + '\n' + '\n'.join(warnings))
    def states(): return window.states().toVariant()
    def listed(): return window.listed().toVariant()
    def state(title): return next((row for row in states() if row['title'] == title), {})
    def active(): return r.kwin_script('reply(workspace.activeWindow?.caption || "")')
    clients = []
    try:
        for kind in ('editor', 'player', 'bambu'):
            clients.append(subprocess.Popen([sys.executable, __file__, '--client', kind]))
        print('Started native window clients', flush=True)
        expected = {'Beta editor one', 'Beta editor two', 'Beta player', 'Beta bambu'}
        wait(lambda: expected <= {w['title'] for w in states()}, 'Compositor tasks did not discover all apps')
        wait(lambda: expected <= set(listed()), 'Supplemental app list missed a window')
        keys = [w['key'] for w in states()]
        assert all(keys) and len(keys) == len(set(keys)), ('Window identities collide', states())
        first, second = state('Beta editor one')['key'], state('Beta editor two')['key']
        initial = states()

        # A window on another desktop/output must remain visible in Applications.
        assert r.kwin_script('''workspace.createDesktop(1, "Second fixture desktop");
            const editor=windows().find(w=>w.caption==="Beta editor two");
            editor.desktops=[workspace.desktops[1]]; editor.minimized=true;
            const player=windows().find(w=>w.caption==="Beta player"), g=workspace.screens[1].geometry;
            player.frameGeometry={x:g.x+40,y:g.y+40,width:320,height:180}; reply(true);''')
        wait(lambda: state('Beta editor two').get('minimized'), 'Minimized window disappeared')
        assert expected <= set(listed()), listed()
        window.act(second, False)
        wait(lambda: active() == 'Beta editor two' and not state('Beta editor two').get('minimized'), 'Switch to did not restore the correct window')
        assert r.kwin_script('reply(workspace.currentDesktop===workspace.desktops[1])')

        # Native rows can arrive later. Removing them restores the extra entries.
        window.setRows([dict(appName='Fixture editor', menuId='org.monet.fixture.editor.desktop', pids=[clients[0].pid])])
        wait(lambda: 'Beta editor one' not in listed() and 'Beta editor two' not in listed(), 'Late resource row left duplicates')
        assert 'Beta player' in listed()
        window.setRows([])
        wait(lambda: expected <= set(listed()), 'Removed resource row hid open apps')
        window.filter('editor one, player')
        wait(lambda: set(listed()) == {'Beta editor one', 'Beta player'}, 'Native window search failed')
        window.filter('Beta ')

        # Real KWin objects: bare ordinary frames need Monet; CSD/Bambu main
        # windows must not, but Bambu's transient settings dialog still does.
        hover = (ROOT / 'linux/share/kwin/scripts/monet-titles/contents/ui/hover.js').read_text().replace('.pragma library', '', 1)
        title_state = r.kwin_script(hover + '''\nreply(workspace.windowList().filter(w=>w.caption.startsWith("Beta ")).map(w=>({
            title:w.caption, own:ownControls(w), eligible:titleless(w), noBorder:w.noBorder,
            normal:w.normalWindow, dialog:w.dialog, transient:w.transient,
            resourceClass:w.resourceClass, desktopFileName:w.desktopFileName,
            alpha:w.decorationHasAlpha, frameTop:w.frameGeometry.y, clientTop:w.clientGeometry.y})));''')
        by_title = {item['title']: item for item in title_state}
        assert by_title['Beta editor two']['eligible'], title_state
        assert not by_title['Beta player']['eligible'], title_state
        assert by_title['Beta bambu']['own'] and not by_title['Beta bambu']['eligible'], title_state
        assert by_title['Beta Bambu settings']['eligible'], title_state

        # Close only one of two windows in the same process, then reject a stale
        # identity without ever acting on the sibling that takes its old row.
        assert window.act(first, True)
        wait(lambda: not state('Beta editor one'), 'Close did not reach the selected window')
        assert state('Beta editor two')['key'] == second
        assert not window.act(first, True)
        assert window.act(second, False)
        wait(lambda: active() == 'Beta editor two', 'Stable identity changed after row removal')
        window.show(); window.requestActivate(); QTest.qWait(150)
        assert window.grabWindow().save(str(output / 'applications.png'))
        result = dict(ok=True, initial=initial, final=states(), title_controls=title_state,
            checks=['real Wayland discovery', 'distinct stable window IDs', 'other desktop and output',
                    'minimize and restore', 'late and removed resource rows', 'comma-separated search',
                    'bare/CSD/Bambu main and dialog eligibility', 'close one sibling and reject stale IDs'],
            scope='Private KWin and Qt clients; injected cgroup rows; Bambu window identity fixture, not the Bambu application')
        assert not warnings, warnings
        (output / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
        print(json.dumps(result), flush=True)
    finally:
        faulthandler.cancel_dump_traceback_later()
        for child in clients:
            child.terminate()
            child.wait(timeout=5)
        window.close()
        engine.deleteLater(); QTest.qWait(10)


def parent(output):
    from tools.test import private_session, stop
    output.mkdir(parents=True, exist_ok=True)
    with private_session() as env:
        home, data, config = (Path(env[key]) for key in ('HOME', 'XDG_DATA_HOME', 'XDG_CONFIG_HOME'))
        binary = home / 'kwin_wayland'; shutil.copyfile(shutil.which('kwin_wayland'), binary); binary.chmod(0o700)
        shutil.copytree(ROOT / 'linux/share/aurorae/themes/MonetBare', data / 'aurorae/themes/MonetBare')
        (config / 'kwinrc').write_text('[org.kde.kdecoration2]\nlibrary=org.kde.kwin.aurorae\ntheme=__aurorae__svg__MonetBare\n')
        apps = data / 'applications'; apps.mkdir()
        for kind in ('editor', 'player', 'bambu', 'monitor'):
            app_id = 'com.bambulab.BambuStudio' if kind == 'bambu' else 'org.monet.fixture.' + kind
            (apps / (app_id + '.desktop')).write_text('[Desktop Entry]\nType=Application\nName=Fixture ' + kind + '\nExec=/usr/bin/false\n')
        subprocess.run(['kbuildsycoca6', '--noincremental'], env=env, check=True, capture_output=True)
        env.update(QT_QPA_PLATFORM='wayland', XDG_SESSION_TYPE='wayland', XDG_CURRENT_DESKTOP='KDE',
            WAYLAND_DISPLAY='monet-applications-test', LP_NUM_THREADS='1', QT_FORCE_STDERR_LOGGING='1')
        env['KWIN_DRM_DEVICES'] = os.environ.get('MONET_TEST_RENDER_DEVICE', '/dev/dri/renderD128')
        for key in ('QT_SCALE_FACTOR', 'QT_SCREEN_SCALE_FACTORS', 'QT_AUTO_SCREEN_SCALE_FACTOR',
                    'QT_QUICK_BACKEND', 'LIBGL_ALWAYS_SOFTWARE', 'KWIN_COMPOSE'):
            env.pop(key, None)
        session = home / 'session.sh'
        session.write_text('#!/bin/sh\nexec ' + shlex.join([sys.executable, __file__, '--worker', str(output)]) + '\n')
        session.chmod(0o700)
        with (output / 'kwin.log').open('w') as log:
            server = subprocess.Popen([str(binary), '--virtual', '--output-count', '2', '--width', '1024', '--height', '768',
                '--no-lockscreen', '--no-kactivities', '--no-global-shortcuts', '--socket', env['WAYLAND_DISPLAY'],
                '--exit-with-session', str(session)], env=env, stdout=log, stderr=log, start_new_session=True)
            try: code = server.wait(timeout=100)
            finally: stop(server)
        assert code == 0, 'Private KWin/fixture failed: ' + str(code)
        assert json.loads((output / 'result.json').read_text())['ok']


if __name__ == '__main__':
    if sys.argv[1] == '--client': sys.exit(client(sys.argv[2]))
    elif sys.argv[1] == '--worker': worker(Path(sys.argv[2]))
    else: parent(Path(sys.argv[1]).resolve())
