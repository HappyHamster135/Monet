"""Real compiled/widget configuration pages in an isolated Qt/Plasma profile."""
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.test import private_session, stop

output = Path(sys.argv[1]); output.mkdir(parents=True, exist_ok=True)
with private_session() as env:
    package = Path(env['XDG_DATA_HOME']) / 'plasma/plasmoids/org.monet.fixture.settings'
    (package/'contents/ui').mkdir(parents=True)
    (package/'contents/config').mkdir()
    (package/'metadata.json').write_text(json.dumps({'KPackageStructure':'Plasma/Applet',
        'KPlugin':{'Id':'org.monet.fixture.settings','Name':'Fixture settings','License':'MIT','Version':'1.0'},
        'X-Plasma-API-Minimum-Version':'6.0'}))
    (package/'contents/ui/main.qml').write_text('import QtQuick\nimport org.kde.plasma.plasmoid\nPlasmoidItem { implicitWidth:32; implicitHeight:32 }')
    (package/'contents/config/main.xml').write_text('''<kcfg xmlns="http://www.kde.org/standards/kcfg/1.0"><kcfgfile name=""/><group name="General">
      <entry name="enabled" type="Bool"><default>false</default></entry>
      <entry name="caption" type="String"><default>Initial caption</default></entry>
      <entry name="mode" type="Int"><default>1</default></entry>
    </group></kcfg>''')
    (package/'contents/config/config.qml').write_text('''import org.kde.plasma.configuration
ConfigModel { ConfigCategory { name: "Appearance"; source: "options.qml" } }''')
    (package/'contents/ui/options.qml').write_text('''import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import org.kde.plasma.plasmoid
ColumnLayout {
    objectName: "fixtureSettingsPage"
    property alias cfg_enabled: toggle.checked
    property alias cfg_caption: caption.text
    property alias cfg_mode: mode.currentIndex
    property string observedCaption
    property int observedApplet
    CheckBox { id:toggle; objectName:"fixtureEnabled"; text:"Show a status label" }
    TextField { id:caption; Layout.fillWidth:true }
    ComboBox { id:mode; objectName:"fixtureMode"; model:["First", "Second", "Third"]; wheelEnabled:true }
    Item { Layout.preferredHeight:640 }
    CheckBox { objectName:"fixtureLast"; text:"Last option" }
    Component.onCompleted: { observedCaption=cfg_caption; observedApplet=Plasmoid.id }
}''')
    env.update(DBUS_SYSTEM_BUS_ADDRESS=env['DBUS_SESSION_BUS_ADDRESS'], QT_QUICK_BACKEND='software',
               QT_FORCE_STDERR_LOGGING='1', KWIN_COMPOSE='O2', LIBGL_ALWAYS_SOFTWARE='1', LP_NUM_THREADS='1')
    binary = os.environ['MONET_INLINE_SETTINGS_FIXTURE']
    bundle = Path(binary).parent.parent
    if (bundle/'libmonetpanelplugin.so').is_file():
        imports = Path(env['HOME'])/'qml'
        module = imports/'org/monet/panel'; module.mkdir(parents=True)
        for name in ('qmldir', 'libmonetpanelplugin.so'): shutil.copyfile(bundle/name, module/name)
        env['MONET_INLINE_SETTINGS_QML'] = str(imports)
    command = [binary, os.environ.get('MONET_INLINE_SETTINGS_SOURCE', str(ROOT/'linux/share/monet/panel/WidgetOptions.qml')), str(output)]
    if os.environ.get('MONET_INLINE_SETTINGS_DEBUG'):
        command = ['gdb', '--return-child-result', '--batch', '-ex', 'set debuginfod enabled off', '-ex', 'run', '-ex', 'bt 16', '--args', *command]
    # Real tray applets include Klipper, whose native clipboard backend cannot
    # run on Qt's offscreen platform. Use an isolated Wayland display, never the
    # user's compositor or clipboard. Copy KWin to avoid its host capabilities.
    compositor = Path(env['HOME'])/'kwin_wayland'
    shutil.copyfile(shutil.which('kwin_wayland'), compositor); compositor.chmod(0o700)
    with (output/'display.log').open('w') as log:
        display = subprocess.Popen([str(compositor), '--virtual', '--width', '1280', '--height', '900',
            '--no-lockscreen', '--no-global-shortcuts', '--no-kactivities', '--socket', 'monet-inline-native'],
            env=env, stdout=log, stderr=log, start_new_session=True)
        try:
            for _ in range(100):
                assert display.poll() is None, 'Private display stopped during startup'
                if Path(env['XDG_RUNTIME_DIR'], 'monet-inline-native').exists(): break
                time.sleep(.1)
            else: raise AssertionError('Private display did not start')
            env.update(QT_QPA_PLATFORM='wayland', WAYLAND_DISPLAY='monet-inline-native')
            result = subprocess.run(command, env=env, capture_output=True, text=True, timeout=45)
            (output/'fixture.log').write_text(result.stdout+result.stderr)
            if result.returncode: print((result.stdout+result.stderr)[-6500:])
            result.check_returncode()
        finally:
            stop(display)
    print('Native inline widget settings passed')
