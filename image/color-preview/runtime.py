#!/usr/bin/python3
"""Verify, install and load the color preview against the exact compositor runtime."""
import hashlib,json,re,shutil,subprocess,sys,time
from pathlib import Path
FILES=('kwin/effects/plugins/monetcolorpreview.so','loader/libmonetcolorpreviewloader.so')
SOURCES=('CMakeLists.txt','effect.cpp','loader.cpp','metadata.json')
NAME='monet-color-preview'
def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def command(*args):return subprocess.check_output(args,text=True,stderr=subprocess.STDOUT)
def capture(path):
    linked=command('ldd','/usr/bin/kwin_wayland')
    if 'not found' in linked:raise ValueError('Unresolved compositor dependency')
    paths={'/usr/bin/kwin_wayland', *re.findall(r'(?:=>\s+|^\s*)(/\S+)',linked,re.M)}
    path.write_text(json.dumps({str(Path(p).resolve()):digest(p) for p in paths})+'\n')
def check(path):
    for name,expected in json.loads(path.read_text()).items():
        if digest(name)!=expected:raise ValueError('Desktop runtime changed during the build: '+name)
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
    if set(data['files'])!=set(FILES) or '/usr/bin/kwin_wayland' not in data['dependencies']:raise ValueError('Invalid color preview bundle manifest')
    for path,expected in data['dependencies'].items():
        if path!='/usr/bin/kwin_wayland' and not re.fullmatch(r'/usr/lib(?:64)?/lib[A-Za-z0-9_.+-]+\.so(?:\.[0-9]+)*',path):raise ValueError('Invalid runtime path')
        if digest(path)!=expected:raise ValueError('Desktop runtime changed; rebuild color preview')
    for name,expected in data['files'].items():
        if digest(folder/name)!=expected:raise ValueError('Changed color preview module')
    source=folder/'source' if (folder/'source').exists() else Path(__file__).parent
    for name in SOURCES:
        if digest(source/name)!=data['sources'].get(name):raise ValueError('Changed color preview source; rebuild the preview')
def start(folder):
    import dbus
    bus=dbus.SessionBus()
    effects=bus.get_object('org.kde.KWin','/Effects')
    if effects.isEffectLoaded('monetcolorpreview',dbus_interface='org.kde.kwin.Effects'):return
    verify(folder)
    revision=digest(folder/FILES[0])[:16]
    versioned=folder/'revisions'/revision/FILES[0]
    if digest(versioned)!=digest(folder/FILES[0]):raise ValueError('Changed versioned color preview effect')
    scripts=bus.get_object('org.kde.KWin','/Scripting')
    name=NAME+'-'+revision
    for stale in (NAME,name):
        if scripts.isScriptLoaded(stale,dbus_interface='org.kde.kwin.Scripting'):
            scripts.unloadScript(stale,dbus_interface='org.kde.kwin.Scripting')
    for _ in range(20):
        if not scripts.isScriptLoaded(name,dbus_interface='org.kde.kwin.Scripting'):break
        time.sleep(.05)
    ident=scripts.loadDeclarativeScript(str(folder/'loader'/revision/'main.qml'),name,dbus_interface='org.kde.kwin.Scripting',signature='ss')
    if ident<0:raise RuntimeError('Could not load color preview')
    bus.get_object('org.kde.KWin',f'/Scripting/Script{ident}').run(dbus_interface='org.kde.kwin.Script')
    for _ in range(30):
        if effects.isEffectLoaded('monetcolorpreview',dbus_interface='org.kde.kwin.Effects'):return
        time.sleep(.1)
    raise RuntimeError('Color preview did not initialize')
def reload(folder):
    import dbus
    verify(folder)
    effects=dbus.SessionBus().get_object('org.kde.KWin','/Effects')
    effects.unloadEffect('monetcolorpreview',dbus_interface='org.kde.kwin.Effects')
    for _ in range(30):
        if not effects.isEffectLoaded('monetcolorpreview',dbus_interface='org.kde.kwin.Effects'):break
        time.sleep(.05)
    else:raise RuntimeError('Previous color preview effect did not unload')
    start(folder)
def install(folder):
    verify(folder)
    destination=Path('/usr/lib64/qt6/plugins')/FILES[0]
    destination.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(folder/FILES[0],destination);destination.chmod(0o755)
    docs=Path('/usr/share/doc/monet-color-preview')
    shutil.copytree(folder/'source',docs/'source',dirs_exist_ok=True)
    shutil.copyfile(folder/'runtime.json',docs/'runtime.json')
if __name__=='__main__':
    action=sys.argv[1];folder=Path(sys.argv[2]).resolve() if len(sys.argv)>2 else Path(__file__).resolve().parent
    {'capture':capture,'check':check,'seal':seal,'verify':verify,'start':start,'reload':reload,'install':install}[action](folder)
