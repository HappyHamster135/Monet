"""Exercise Task Manager's dropdown controls and script reload on private KWin."""
import json
import importlib.util
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def worker(output):
    from tests.test_resume import r
    from tools.test import stop
    from wayland_pointer import Pointer
    pointer = Pointer(Path(os.environ['XDG_RUNTIME_DIR']) / os.environ['WAYLAND_DISPLAY'])

    def snapshot():
        return r.kwin_script('''reply(workspace.windowList().filter(w=>String(w.resourceClass).includes("systemmonitor")
            || w.caption==="Monet title bar").map(w=>({id:String(w.internalId),title:w.caption,
            app:w.resourceClass,minimized:w.minimized,mode:Number(w.maximizeMode),active:w.active,
            frame:rect(w.frameGeometry),client:rect(w.clientGeometry),noBorder:w.noBorder,alpha:w.decorationHasAlpha})));''')

    def wait(check, label):
        end = time.monotonic() + 6
        while time.monotonic() < end:
            result = check()
            if result: return result
            time.sleep(.025)
        raise AssertionError((label, snapshot()))

    def target():
        return next((w for w in snapshot() if 'systemmonitor' in w['app']), {})

    def bar():
        return next((w for w in snapshot() if w['title'] == 'Monet title bar'), {})

    def change(body):
        assert r.kwin_script('const w=windows().find(w=>String(w.resourceClass).includes("systemmonitor"));'
                            'if(w){' + body + '}reply(!!w);')

    def reveal():
        pointer.point(30, 740); time.sleep(.4)
        bounds = target()['client']
        pointer.point(bounds['x'] + 150, bounds['y'] + 2)
        return wait(bar, 'Hover did not reveal the title controls')

    with (output / 'monitor.log').open('w') as log:
        process = subprocess.Popen(['/usr/bin/plasma-systemmonitor', '--page-id', 'monet-startup'],
                                   stdout=log, stderr=log, start_new_session=True)
    try:
        wait(target, 'Task Manager did not open')
        change('w.frameGeometry={x:180,y:140,width:850,height:620};workspace.activeWindow=w;')
        time.sleep(2.5)  # Wait out the new-window preview, then test actual hover.
        initial = reveal()
        assert initial['frame']['height'] == 40, initial
        (output / 'initial.json').write_text(json.dumps(snapshot(), indent=2) + '\n')

        # Keep a later script alive: removing Titles then creates a hole in the
        # numeric IDs. A reload must not call that other script's run() object.
        data = Path(os.environ['XDG_DATA_HOME'])
        sentinel = data / 'monet-title-reload-sentinel.js'
        sentinel.write_text('var titleReloadSentinel = true;\n')
        assert r.dbus('org.kde.KWin', '/Scripting', 'org.kde.kwin.Scripting', 'loadScript',
                      str(sentinel), 'monet-title-reload-sentinel')[0] >= 0
        r.dbus('org.kde.KWin', '/Scripting', 'org.kde.kwin.Scripting', 'start')
        spec = importlib.util.spec_from_file_location('preview', ROOT / 'tools/install-desktop-preview.py')
        preview = importlib.util.module_from_spec(spec); spec.loader.exec_module(preview)
        preview.apply(preview.titles_plan())
        assert preview.reload_titles()['reloaded']
        time.sleep(.3)
        reloaded = reveal()
        def hover_enabled(enabled):
            subprocess.run(['kwriteconfig6', '--file', 'kwinrc', '--group', 'Script-monet-titles',
                            '--key', 'Hover', str(enabled).lower()], check=True, timeout=5)
            r.dbus('org.kde.KWin', '/KWin', 'org.kde.KWin', 'reconfigure')
        hover_enabled(False)
        wait(lambda: not bar(), 'Disabling titles left controls visible')
        hover_enabled(True)
        wait(bar, 'Re-enabling titles required moving the pointer')
        change('workspace.createDesktop(1,"Other");w.desktops=[workspace.desktops[0]];'
               'workspace.currentDesktop=workspace.desktops[1];')
        wait(lambda: not bar(), 'Controls remained on the wrong desktop')
        change('workspace.currentDesktop=workspace.desktops[0];')
        wait(bar, 'Returning to the window required moving the pointer')
        subprocess.run(['spectacle', '--new-instance', '-b', '-n', '-f', '-o', str(output / 'controls.png')],
                       capture_output=True, check=True, timeout=12)
        # Click actual controls on the popup, not the underlying app toolbar.
        for action, offset in [('minimize', -110), ('maximize', -66), ('restore', -66), ('close', -22)]:
            if action == 'maximize':
                change('w.minimized=false;workspace.activeWindow=w;')
            bounds = reveal()['frame']
            pointer.point(bounds['x'] + bounds['width'] + offset, bounds['y'] + 20)
            time.sleep(.15); pointer.click()
            if action == 'minimize': wait(lambda: target().get('minimized'), action)
            elif action == 'maximize': wait(lambda: target().get('mode') == 3, action)
            elif action == 'restore': wait(lambda: target().get('mode') == 0, action)
            else: wait(lambda: not target(), action)
        (output / 'result.json').write_text(json.dumps(dict(ok=True, initial=initial, reloaded=reloaded,
            checks=['real Task Manager hover', 'fresh-URL script reload', 'stationary-pointer preference toggle',
                    'stationary-pointer desktop switch', 'minimize', 'maximize', 'restore', 'close'],
            scope='Private KWin, native Task Manager and compositor fake input; no host windows or pointer'), indent=2) + '\n')
    finally:
        stop(process)
        pointer.sock.close()


def parent(output):
    from tools.test import private_session, stop
    output.mkdir(parents=True, exist_ok=True)
    with private_session() as env:
        home, data, config = (Path(env[k]) for k in ('HOME', 'XDG_DATA_HOME', 'XDG_CONFIG_HOME'))
        package = data / 'kwin/scripts/monet-titles'
        shutil.copytree(ROOT / 'linux/share/kwin/scripts/monet-titles', package)
        for source in package.rglob('*.qml'):
            source.write_text(source.read_text().replace('@DATADIR@', '/usr/share'))
        shutil.copytree(ROOT / 'linux/share/aurorae/themes/MonetBare', data / 'aurorae/themes/MonetBare')
        (config / 'kwinrc').write_text('[Plugins]\nmonet-titlesEnabled=true\n'
            '[org.kde.kdecoration2]\nlibrary=org.kde.kwin.aurorae\ntheme=__aurorae__svg__MonetBare\n')
        binary = home / 'kwin_wayland'; shutil.copyfile('/usr/bin/kwin_wayland', binary); binary.chmod(0o700)
        env.update(QT_QPA_PLATFORM='wayland', XDG_SESSION_TYPE='wayland', XDG_CURRENT_DESKTOP='KDE',
                   WAYLAND_DISPLAY='monet-titles-fixture', KWIN_DRM_DEVICES='/dev/dri/renderD128',
                   QT_FORCE_STDERR_LOGGING='1', LANG='C.UTF-8', LANGUAGE='en')
        for key in ('QT_QUICK_BACKEND', 'LIBGL_ALWAYS_SOFTWARE', 'KWIN_COMPOSE', 'QT_SCALE_FACTOR', 'QT_SCREEN_SCALE_FACTORS'):
            env.pop(key, None)
        session = home / 'session.sh'
        session.write_text('#!/bin/sh\nexec ' + shlex.join([sys.executable, __file__, '--worker', str(output)]) + '\n')
        session.chmod(0o700)
        with (output / 'kwin.log').open('w') as log:
            server = subprocess.Popen([str(binary), '--virtual', '--width', '1280', '--height', '800',
                '--no-lockscreen', '--no-global-shortcuts', '--no-kactivities', '--socket', env['WAYLAND_DISPLAY'],
                '--exit-with-session', str(session)], env=env, stdout=log, stderr=log, start_new_session=True)
            try: code = server.wait(timeout=90)
            finally: stop(server)
        assert code == 0, code
        assert json.loads((output / 'result.json').read_text())['ok']
        assert 'onStackingOrderChanged' not in (output / 'kwin.log').read_text()


if __name__ == '__main__':
    if sys.argv[1] == '--worker': worker(Path(sys.argv[2]))
    else: parent(Path(sys.argv[1]).resolve())
