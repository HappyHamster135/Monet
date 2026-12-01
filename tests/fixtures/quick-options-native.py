"""Load the actual Plasma applet with a fake helper in a private desktop profile."""
import json
import os
from pathlib import Path
import select
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.test import private_session, stop


def run(output):
    output.mkdir(parents=True, exist_ok=True)
    with private_session() as env:
        home = Path(env['HOME']); helpers = home / 'libexec'; helpers.mkdir()
        helper = helpers / 'monet-quick'
        helper.write_text('''#!/usr/bin/python3
import json,os,sys
from pathlib import Path
args=sys.argv[1:]
with open(os.environ['MONET_QUICK_CALLS'],'a') as stream: stream.write(json.dumps(args)+'\\n')
info=dict(wifi=True,bluetooth=True,night=False,quiet=False,quietUntil=0,quietIndefinite=False,lanConnected=False,
          brightness=60,legacyBrightness=True,volume=50,light='auto',battery=72,plugged=False,charging=False,minutes=90)
state_file=Path(os.environ['MONET_QUICK_CALLS']).with_suffix('.state.json')
state=json.loads(state_file.read_text()) if state_file.exists() else dict(awake=False,muted=False,duration=0)
def awake(): return dict(active=state['awake'],duration=state['duration'],remaining=state['duration'])
def sound(): return dict(outputs=[],apps=[],inputs=[],microphone=None if state.get('missingMic') else dict(id=51,key='6d6963',name='Fixture microphone',muted=state['muted']))
result={}
if args and args[0]=='status': result=info
elif args==['outputs']: result=[]
elif args and args[0]=='sound': result=sound()
elif args==['keep-awake-status']: result=awake()
elif args and args[0]=='keep-awake':
    state['awake']=args[1]!='off';state['duration']={'off':0,'30':1800,'60':3600,'on':-1}[args[1]]
    result=dict(ok=True,state=awake())
elif args and args[0]=='mic-mute':
    if not state.get('failMic'): state['muted']=args[2]=='on'
    result=dict(ok=not state.get('failMic',False),sound=sound())
elif args==['power']: result=dict(mode='automatic',activeMode='balanced',modes=['automatic','power-saver','performance'],
                                hasBattery=True,batterySaverAuto=True,batterySaverThreshold=20,batteryCriticalLevel=5)
elif args and args[0]=='quick-options':
    result={'ok':True}
    if args[1] in ('wifi-list','wifi-scan'): result.update(enabled=True,networks=[
        dict(name='Home',secure=True,known=True,active=True,signal=90),
        dict(name='Coffee shop',secure=True,known=False,active=False,signal=65)])
    elif args[1]=='bluetooth-list': result.update(enabled=True,devices=[dict(name='Headphones',address='AA:BB:CC:DD:EE:FF',connected=True)])
    elif args[1]=='night': result.update(enabled=False,strength=36)
if args==['listen']: sys.exit(0)
if args and args[0] in ('mic-mute','keep-awake'): state_file.write_text(json.dumps(state))
print(json.dumps(result))
''')
        helper.chmod(0o755)
        package = Path(env['XDG_DATA_HOME']) / 'plasma/plasmoids/org.monet.quick'
        shutil.copytree(ROOT / 'linux/share/plasma/plasmoids/org.monet.quick', package)
        ui = package / 'contents/ui'
        shutil.copyfile(ROOT / 'linux/share/monet/settings-app/DisplayBrightness.qml', ui / 'DisplayBrightness.qml')
        shutil.copyfile(ROOT / 'linux/share/monet/panel/PanelCustomizeAction.qml', ui / 'PanelCustomizeAction.qml')
        for common in (ROOT / 'linux/share/monet/widgets').glob('*.qml'):
            shutil.copyfile(common, ui / common.name)
        for source in ui.glob('*.qml'):
            source.write_text(source.read_text().replace('@LIBEXECDIR@', str(helpers)).replace('@BINDIR@', str(helpers))
                              .replace('@DATADIR@', str(ROOT / 'linux/share')))
        for part in ('MixerModel.qml', 'VolumeMixer.qml'):
            shutil.copyfile(ROOT / 'linux/share/monet/settings-app' / part, ui / part)
        # Assemble the same standalone packages as the system installer.
        for name in ('battery','wifi','bluetooth','brightness','nightlight','quiet','sound'):
            standalone = package.parent / ('org.monet.' + name)
            shutil.copytree(ROOT / ('linux/share/plasma/plasmoids/org.monet.'+name), standalone)
            target = standalone / 'contents/ui'
            for source in ui.iterdir():
                if source.suffix == '.qml' and source.name != 'main.qml': shutil.copyfile(source,target/source.name)
            if name != 'sound': shutil.copyfile(ui/'main.qml',target/'main.qml')
            else:
                for part in ('MixerModel.qml','VolumeMixer.qml'):
                    shutil.copyfile(ROOT/'linux/share/monet/settings-app'/part,target/part)
            for source in target.glob('*.qml'):
                source.write_text(source.read_text().replace('@LIBEXECDIR@',str(helpers)).replace('@BINDIR@',str(helpers)).replace('@DATADIR@',str(ROOT/'linux/share')))
        calls = output / 'calls.jsonl'
        calls.unlink(missing_ok=True)
        calls.with_suffix('.state.json').unlink(missing_ok=True)
        env.update(MONET_QUICK_CALLS=str(calls), QT_FORCE_STDERR_LOGGING='1',
                   DBUS_SYSTEM_BUS_ADDRESS=env['DBUS_SESSION_BUS_ADDRESS'])
        with (output / 'activity.log').open('w') as activity_log:
            backend = subprocess.Popen([os.environ['MONET_ACTIVITY_FIXTURE'],'--fixture'],env=env,
                                       stdout=subprocess.PIPE,stderr=activity_log,start_new_session=True)
            try:
                assert select.select([backend.stdout],[],[],5)[0], 'Private battery fixture did not start'
                assert backend.stdout.readline()==b'READY\n', 'Private battery fixture failed to start'
                result = subprocess.run([os.environ['MONET_QUICK_FIXTURE'], str(output)], env=env,
                                        capture_output=True, text=True, timeout=60)
            finally:
                stop(backend); backend.stdout.close()
        (output / 'native.log').write_text(result.stdout + result.stderr)
        assert not any(error in result.stderr for error in ('TypeError:', 'ReferenceError:', 'Could not create attached')), result.stderr
        recorded = [json.loads(line) for line in calls.read_text().splitlines()] if calls.exists() else []
        assert result.returncode == 0, result.stdout + result.stderr + '\nHelper calls: ' + repr(recorded)
        assert not any(args and args[0] in ('open', 'wifi', 'bluetooth', 'night', 'quiet',
                                          'power-mode', 'battery-saver') for args in recorded), recorded
        (output / 'result.json').write_text(json.dumps(dict(ok=True, calls=recorded, scope='Actual Plasma applet/full representation with fake helper; no host session or wireless changes'), indent=2)+'\n')


if __name__ == '__main__': run(Path(sys.argv[1]))
