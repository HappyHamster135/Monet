#!/usr/bin/python3
"""Runtime-checked, account-local loader for Monet's mouse shortcut preview."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import time

NAME='monet-pointer-shortcuts-preview'
BINARY='libmonet_pointer_shortcuts_qml.so'


def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def command(*args):return subprocess.check_output(args,text=True,stderr=subprocess.STDOUT)


def seal(folder):
    # The preview imports into KWin itself. Match its executable, private library
    # and every directly linked library byte-for-byte, not only the ABI version.
    binary=folder/BINARY
    dynamic=command('readelf','-d',str(binary))
    if '(RPATH)' in dynamic or '(RUNPATH)' in dynamic:raise ValueError('Build-time library search path')
    needed=set(re.findall(r'\(NEEDED\).*\[(.*?)\]',dynamic))
    linked=command('ldd','-r',str(binary))
    if 'not found' in linked or 'undefined symbol' in linked:raise ValueError('Unresolved preview dependency')
    paths={name:Path(path).resolve() for name,path in re.findall(r'(\S+) => (/\S+)',linked)}
    if not needed <= paths.keys():raise ValueError('Missing dependency paths')
    dependencies={str(paths[name]):digest(paths[name]) for name in needed}
    dependencies['/usr/bin/kwin_wayland']=digest('/usr/bin/kwin_wayland')
    if not any('libkwin.so' in path for path in dependencies):raise ValueError('Missing private KWin dependency')
    data={'binary':digest(binary),'dependencies':dependencies,
          'sources':{name:digest(Path(__file__).parent/name) for name in ('pointershortcuts.cpp','windowpalette.h','CMakeLists.txt')}}
    (folder/'pointer-runtime.json').write_text(json.dumps(data,indent=2)+'\n')


def verify(folder):
    data=json.loads((folder/'pointer-runtime.json').read_text())
    dependencies=data['dependencies']
    if not 5<=len(dependencies)<=32 or '/usr/bin/kwin_wayland' not in dependencies:
        raise ValueError('Invalid pointer preview runtime manifest')
    for path,expected in dependencies.items():
        if path != '/usr/bin/kwin_wayland' and not re.fullmatch(r'/usr/lib(?:64)?/lib[A-Za-z0-9_.+-]+\.so(?:\.[0-9]+)*',path):
            raise ValueError('Invalid preview library path')
        if digest(path)!=expected:raise ValueError('Desktop runtime changed; rebuild the mouse shortcut preview')
    sources=folder/'source' if (folder/'source').is_dir() else Path(__file__).parent
    for name in ('pointershortcuts.cpp','windowpalette.h','CMakeLists.txt'):
        if digest(sources/name)!=data.get('sources',{}).get(name):raise ValueError('Mouse shortcut source changed; rebuild the preview')
    binary=folder/BINARY
    if digest(binary)!=data['binary']:raise ValueError('Pointer preview checksum mismatch')
    linked=command('ldd','-r',str(binary))
    if 'not found' in linked or 'undefined symbol' in linked:raise ValueError('Unresolved preview dependency')
    return binary


def start(folder):
    import dbus
    bus=dbus.SessionBus()
    def available():
        try:return bool(bus.get_object('org.kde.KWin','/MonetPointerShortcuts',introspect=False).available(
            dbus_interface='org.monet.PointerShortcuts',timeout=1))
        except dbus.DBusException:return False
    if available():return
    verify(folder)
    obj=bus.get_object('org.kde.KWin','/Scripting')
    identifier=obj.loadDeclarativeScript(str(folder/'main.qml'),NAME,dbus_interface='org.kde.kwin.Scripting',signature='ss')
    if identifier<0:raise RuntimeError('Could not load mouse shortcut preview')
    bus.get_object('org.kde.KWin',f'/Scripting/Script{identifier}').run(dbus_interface='org.kde.kwin.Script')
    for _ in range(20):
        if available():return
        time.sleep(.1)
    raise RuntimeError('Mouse shortcut preview did not initialize')


if __name__=='__main__':
    action=sys.argv[1];folder=Path(sys.argv[2]) if len(sys.argv)>2 else Path(__file__).resolve().parent
    if action=='seal':seal(folder)
    elif action=='verify':verify(folder)
    elif action=='start':start(folder)
    else:raise ValueError('Expected seal, verify or start')
