#!/usr/bin/python3
"""Guard the experimental compositor module against runtime changes."""
import hashlib,json,re,subprocess,sys,time
from pathlib import Path
FILES=('kwin/effects/plugins/monetcontrast.so','loader/libmonetcontrastloader.so','client/libmonetcontrastclient.so')
SOURCES=('CMakeLists.txt','effect.cpp','settings.h','policy.h','client.cpp','loader.cpp','metadata.json')
NAME='monet-adaptive-glass-preview'
def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def command(*args):return subprocess.check_output(args,text=True,stderr=subprocess.STDOUT)
def seal(folder):
    dependencies={'/usr/bin/kwin_wayland':digest('/usr/bin/kwin_wayland')}
    for name in FILES:
        dynamic=command('readelf','-d',str(folder/name))
        if '(RPATH)' in dynamic or '(RUNPATH)' in dynamic:raise ValueError('Build-time library path')
        needed=set(re.findall(r'\(NEEDED\).*\[(.*?)\]',dynamic))
        linked=command('ldd','-r',str(folder/name))
        if 'not found' in linked or 'undefined symbol' in linked:raise ValueError('Unresolved module dependency')
        paths={name:Path(path).resolve() for name,path in re.findall(r'(\S+) => (/\S+)',linked)}
        if not needed<=paths.keys():raise ValueError('Missing runtime paths')
        dependencies.update({str(paths[name]):digest(paths[name]) for name in needed})
    (folder/'runtime.json').write_text(json.dumps({'files':{name:digest(folder/name) for name in FILES},'dependencies':dependencies,'sources':{name:digest(Path(__file__).parent/name) for name in SOURCES}},indent=2)+'\n')
def verify(folder):
    data=json.loads((folder/'runtime.json').read_text())
    if set(data['files'])!=set(FILES) or '/usr/bin/kwin_wayland' not in data['dependencies']:raise ValueError('Invalid glass bundle manifest')
    for path,expected in data['dependencies'].items():
        if path!='/usr/bin/kwin_wayland' and not re.fullmatch(r'/usr/lib(?:64)?/lib[A-Za-z0-9_.+-]+\.so(?:\.[0-9]+)*',path):raise ValueError('Invalid runtime path')
        if digest(path)!=expected:raise ValueError('Desktop runtime changed; rebuild adaptive glass')
    for name,expected in data['files'].items():
        if digest(folder/name)!=expected:raise ValueError('Changed glass module')
    source=folder/'source' if (folder/'source').exists() else Path(__file__).parent
    for name in SOURCES:
        if digest(source/name)!=data['sources'].get(name):raise ValueError('Changed glass source; rebuild the preview')
def start(folder):
    import dbus
    verify(folder);bus=dbus.SessionBus()
    effects=bus.get_object('org.kde.KWin','/Effects')
    if effects.isEffectLoaded('monetcontrast',dbus_interface='org.kde.kwin.Effects'):return
    revision=digest(folder/FILES[0])[:16]
    versioned=folder/'revisions'/revision/FILES[0]
    if digest(versioned)!=digest(folder/FILES[0]):raise ValueError('Changed versioned glass effect')
    scripts=bus.get_object('org.kde.KWin','/Scripting')
    name=NAME+'-'+revision
    for stale in (NAME,name):
        if scripts.isScriptLoaded(stale,dbus_interface='org.kde.kwin.Scripting'):
            scripts.unloadScript(stale,dbus_interface='org.kde.kwin.Scripting')
    for _ in range(20):
        if not scripts.isScriptLoaded(name,dbus_interface='org.kde.kwin.Scripting'):break
        time.sleep(.05)
    ident=scripts.loadDeclarativeScript(str(folder/'loader'/revision/'main.qml'),name,dbus_interface='org.kde.kwin.Scripting',signature='ss')
    if ident<0:raise RuntimeError('Could not load adaptive glass')
    bus.get_object('org.kde.KWin',f'/Scripting/Script{ident}').run(dbus_interface='org.kde.kwin.Script')
    for _ in range(30):
        if effects.isEffectLoaded('monetcontrast',dbus_interface='org.kde.kwin.Effects'):return
        time.sleep(.1)
    raise RuntimeError('Adaptive glass did not initialize')
def reload(folder):
    import dbus
    verify(folder)
    effects=dbus.SessionBus().get_object('org.kde.KWin','/Effects')
    effects.unloadEffect('monetcontrast',dbus_interface='org.kde.kwin.Effects')
    for _ in range(30):
        if not effects.isEffectLoaded('monetcontrast',dbus_interface='org.kde.kwin.Effects'):break
        time.sleep(.05)
    else:raise RuntimeError('Previous glass effect did not unload')
    start(folder)
if __name__=='__main__':
    action=sys.argv[1];folder=Path(sys.argv[2]).resolve() if len(sys.argv)>2 else Path(__file__).resolve().parent
    {'seal':seal,'verify':verify,'start':start,'reload':reload}[action](folder)
