"""Install from a local repository into a disposable account, then retry a missing app."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.test import private_session

with private_session() as env, tempfile.TemporaryDirectory(prefix='monet-app-restore-') as directory:
    root = Path(directory)
    env['PYTHONPATH'] = str(ROOT / 'linux/share/monet')
    env['RESTORE_FIXTURE_ROOT'] = str(root)
    def command(*args):
        result = subprocess.run(args, env=env, text=True, capture_output=True, timeout=90)
        if result.returncode:
            raise RuntimeError(result.stdout[-2000:] + result.stderr[-3000:])
        return result.stdout

    def export(name):
        build = root / name
        (build / 'files/bin').mkdir(parents=True)
        (build / 'metadata').write_text('[Application]\nname=org.monet.' + name + '\nruntime=org.freedesktop.Platform/x86_64/25.08\nsdk=org.freedesktop.Platform/x86_64/25.08\ncommand=fixture\n')
        launcher = build / 'files/bin/fixture'
        launcher.write_text('#!/bin/sh\necho restored\n'); launcher.chmod(0o755)
        command('flatpak', 'build-finish', str(build))
        command('flatpak', 'build-export', '--disable-sandbox', str(root / 'repo'), str(build))

    export('RestoreOne')
    command('flatpak', 'remote-add', '--user', '--no-gpg-verify', 'restore-fixture', str(root / 'repo'))
    script = root / 'fixture.py'
    script.write_text('''
import json, os, time
from pathlib import Path
from monet_runtime import app_restore, guided_restore, control_jobs
root = Path(os.environ['RESTORE_FIXTURE_ROOT'])
jobs = control_jobs.Jobs('restore')
def wait():
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        status = jobs.status()
        if status['state'] not in ('running', 'starting'): return status
        time.sleep(.1)
    jobs.cancel()
    raise AssertionError('worker did not finish')
if not (root / 'first.json').exists():
    source = root / 'backup'
    path = source / guided_restore.APP_LIST
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(dict(format=2, apps=[dict(id='org.monet.' + name, name=name,
        installation='user', origin='restore-fixture', branch='master', arch='x86_64')
        for name in ('RestoreOne', 'RestoreTwo')])))
    preview = guided_restore.preview(source, jobs)
    assert len(preview['apps']) == 2, preview
    jobs.start(app_restore.prepare(jobs, preview['token'], '0,1'))
    status = wait()
    assert status['state'] == 'partial' and status['completed'] == 1, status
    assert status['apps'][0]['state'] == 'installed', status
    (root / 'first.json').write_text(json.dumps(status))
else:
    previous = json.loads((root / 'first.json').read_text())
    request = app_restore.retry(jobs, previous['id'])
    assert len(request['apps']) == 1 and request['apps'][0]['id'] == 'org.monet.RestoreTwo', request
    jobs.start(request)
    status = wait()
    assert status['state'] == 'done' and status['completed'] == 1, status
print(json.dumps(status))
''')
    first = json.loads(command(sys.executable, str(script)))
    export('RestoreTwo')
    # A new worker and a new process read the persisted failed job.
    last = json.loads(command(sys.executable, str(script)))
    for name in ('RestoreOne', 'RestoreTwo'):
        assert command('flatpak', 'run', '--user', 'org.monet.' + name).strip() == 'restored'
    print(json.dumps(dict(ok=True, firstState=first['state'], finalState=last['state'],
                         completedAppsKept=True, retryAfterRestart=True,
                         installation='disposable user installation')))
