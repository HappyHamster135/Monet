#!/usr/bin/env python3
"""Disposable real NM/WireGuard, IPP/CUPS and SANE qualification.

Run ONLY in a rootless test container, with --network=none --cap-add=NET_ADMIN.
No host bus, devices, home or network are mounted. Source is read-only.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

if not Path('/run/.containerenv').exists() or os.environ.get('MONET_DEVICE_FIXTURE') != '1':
    raise SystemExit('This fixture requires a disposable container with MONET_DEVICE_FIXTURE=1.')
sys.path.insert(0, '/src/linux/share/monet')
from monet_runtime import vpn_controls as vpn, printer_controls as printer, control_jobs as jobs

root = Path(tempfile.mkdtemp(prefix='monet-devices-'))
root.chmod(0o755)
processes = []
checks = []

def run(*args, **kwargs):
    return subprocess.check_output(args, text=True, stderr=subprocess.STDOUT, **kwargs).strip()

def start(*args):
    output = (root / ('service-' + str(len(processes)) + '.log')).open('w')
    process = subprocess.Popen(args, stdout=output, stderr=output)
    processes.append((process, output))
    return process

def wait(predicate, seconds=15):
    deadline = time.monotonic() + seconds
    last = None
    while time.monotonic() < deadline:
        try:
            value = predicate()
            if value: return value
        except Exception as exc: last = exc
        time.sleep(.1)
    raise AssertionError('Service wait failed: ' + str(last))

try:
    # A new account receives a different UID from the backup's owner.
    backup = root / 'backup-account'; backup.mkdir(mode=0o755)
    (backup / 'Documents').mkdir(mode=0o755)
    old = backup / 'Documents/report.txt'; old.write_text('backed up document'); old.chmod(0o644)
    os.chown(old, 4242, 4242)
    fresh = root / 'fresh-account'; fresh.mkdir(mode=0o700); os.chown(fresh, 1000, 1000)
    script = """
import os, sys
from pathlib import Path
sys.path.insert(0, '/src/linux/share/monet')
from monet_runtime import guided_restore as restore, control_jobs as jobs
source, home = Path(sys.argv[1]), Path(sys.argv[2])
manager = jobs.Jobs('restore', home / 'state')
review = restore.preview(source, manager, home)
plan = restore.prepare(manager, review['token'], 'documents')
assert restore.restore(plan, manager)['copied'] == 1
assert (home / 'Documents/report.txt').stat().st_uid == os.getuid() == 1000
assert restore.restore(plan, manager)['unchanged'] == 1
"""
    run('setpriv', '--reuid=1000', '--regid=1000', '--clear-groups', sys.executable, '-c', script, str(backup), str(fresh))
    checks.append('Real fresh-account restore from UID 4242 to UID 1000 and duplicate-free retry')
    Path('/run/dbus').mkdir(exist_ok=True)
    run('dbus-daemon', '--system', '--fork', '--nopidfile')
    nmconf = root / 'NetworkManager.conf'
    nmconf.write_text('[main]\nplugins=keyfile\ndns=none\n[logging]\nlevel=ERR\n[keyfile]\nunmanaged-devices=interface-name:wgpeer\n')
    start('NetworkManager', '--no-daemon', '--config=' + str(nmconf))
    wait(lambda: run('nmcli', '-t', '-f', 'RUNNING', 'general') == 'running')
    # A private WireGuard peer in this same isolated network namespace.
    private = run('wg', 'genkey'); public = run('wg', 'pubkey', input=private)
    peer_private = run('wg', 'genkey'); peer_public = run('wg', 'pubkey', input=peer_private)
    key = root / 'peer.key'; key.write_text(peer_private); key.chmod(0o600)
    run('ip', 'link', 'add', 'wgpeer', 'type', 'wireguard')
    run('ip', 'address', 'add', '10.199.99.2/32', 'dev', 'wgpeer')
    run('wg', 'set', 'wgpeer', 'listen-port', '52345', 'private-key', str(key), 'peer', public, 'allowed-ips', '10.199.99.1/32')
    run('ip', 'link', 'set', 'wgpeer', 'up')
    run('ip', 'route', 'add', '10.199.99.1/32', 'dev', 'wgpeer')
    profile = root / 'monettest.conf'
    profile.write_text(f'[Interface]\nPrivateKey = {private}\nAddress = 10.199.99.1/32\n[Peer]\nPublicKey = {peer_public}\nAllowedIPs = 10.199.99.2/32\nEndpoint = 127.0.0.1:52345\nPersistentKeepalive = 1\n')
    profile.chmod(0o600)
    state = vpn.import_profile(profile, 'wireguard')
    row = next(item for item in state['profiles'] if item['name'] == 'monettest')
    assert not row['connected'], state
    assert run('nmcli', '-g', 'connection.autoconnect', 'connection', 'show', row['id']) == 'no'
    permissions = run('nmcli', '-e', 'no', '-g', 'connection.permissions', 'connection', 'show', row['id'])
    assert 'user:root' in permissions, permissions
    assert vpn.toggle(row['id'], True)['profiles'][0]['connected']
    # Kernel handshake proves actual tunnel establishment. The peer IP is local
    # to this namespace, so a ping alone would not prove encryption.
    wait(lambda: int(run('wg', 'show', 'monettest', 'latest-handshakes').split()[-1]) > 0)
    assert not vpn.toggle(row['id'], False)['profiles'][0]['connected']
    assert vpn.toggle(row['id'], True)['profiles'][0]['connected']
    vpn.toggle(row['id'], False)
    checks += ['WireGuard offline import, autoconnect blocked and account scope', 'Real tunnel handshake, connect, disconnect and reconnect']
    # OpenVPN imports through the installed plugin; no unreachable provider is
    # called and no fake credentials are submitted to a real service.
    ovpn = root / 'sample.ovpn'
    run('openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-subj', '/CN=Disposable VPN CA', '-keyout', str(root / 'ca.key'), '-out', str(root / 'ca.crt'), '-days', '1')
    ovpn.write_text('client\ndev tun\nproto udp\nremote 192.0.2.1 1194\nauth-user-pass\nremote-cert-tls server\nca ' + str(root / 'ca.crt') + '\n')
    assert vpn.import_profile(ovpn, 'openvpn')['ok']
    checks.append('Real OpenVPN plugin import')

    cupsconf = root / 'cupsd.conf'
    cupsconf.write_text('Listen 127.0.0.1:8631\nBrowsing Off\nWebInterface No\nPreserveJobHistory Yes\nDefaultAuthType None\n<Location />\nOrder allow,deny\nAllow all\n</Location>\n<Location /admin>\nOrder allow,deny\nAllow all\n</Location>\n<Policy default>\n<Limit All>\nOrder allow,deny\nAllow all\n</Limit>\n</Policy>\n')
    os.environ['CUPS_SERVER'] = '127.0.0.1:8631'
    start('cupsd', '-f', '-c', str(cupsconf))
    wait(lambda: 'running' in run('lpstat', '-r'))
    spool = root / 'ipp'; spool.mkdir(); spool.chmod(0o777)
    start('ippeveprinter', '-n', 'localhost', '-r', 'off', '-p', '8632', '-d', str(spool), '-k', '-f', 'application/pdf,image/pwg-raster,image/urf,image/jpeg', 'Monet Virtual Printer')
    wait(lambda: run('ipptool', '-q', 'ipp://localhost:8632/ipp/print', '/usr/share/cups/ipptool/get-printer-attributes.test') == '')
    state = printer.add('MonetTest', 'ipp://localhost:8632/ipp/print')
    assert any(item['name'] == 'MonetTest' for item in state['printers'])
    assert printer.printer_action('default', 'MonetTest')['printers'][0]['default']
    printer.printer_action('test', 'MonetTest')
    wait(lambda: list(spool.glob('*.pwg')) or list(spool.glob('*.pdf')) or list(spool.glob('*.urf')), 30)
    wait(lambda: not printer.inventory()['jobs'], 30)
    run('cupsdisable', 'MonetTest')
    printer.printer_action('test', 'MonetTest')
    state = printer.inventory()
    job = state['jobs'][0]['id']
    assert 'disabled' in state['printers'][0]['detail']
    assert not printer.cancel_job(job)['jobs']
    run('cupsenable', 'MonetTest')
    checks += ['Driverless IPP setup, default, rendered test page received by virtual printer', 'Disabled printer state, queued job and confirmed cancellation']

    sane = root / 'sane'; sane.mkdir()
    (sane / 'dll.conf').write_text('test\n')
    os.environ['SANE_CONFIG_DIR'] = str(sane)
    devices = printer.scanners()['devices']; assert devices
    request = printer.prepare_scan(devices[0]['id'], root / 'scan.png', '150')
    manager = jobs.Jobs('scan', root / 'jobs')
    manager.start(request)
    wait(lambda: manager.status()['state'] not in ('running', 'starting'), 30)
    assert manager.status()['state'] == 'done', manager.status()
    from PIL import Image
    with Image.open(root / 'scan.png') as image:
        image.verify()
    try: printer.prepare_scan(devices[0]['id'], root / 'scan.png', '150')
    except jobs.Problem: pass
    else: raise AssertionError('Existing scan was not protected')
    # Slow test backend makes cancellation deterministic without hardware.
    (sane / 'test.conf').write_text('read-delay true\nread-delay-duration 100000\n')
    request = printer.prepare_scan(devices[0]['id'], root / 'cancelled.png', '300')
    manager.start(request)
    wait(lambda: manager.status()['state'] == 'running')
    manager.cancel()
    wait(lambda: manager.status()['state'] not in ('running', 'starting'))
    assert manager.status()['state'] == 'cancelled', manager.status()
    assert not (root / 'cancelled.png').exists()
    assert not list(root.glob('.monet-scan-*'))
    (sane / 'test.conf').write_text('read-status-code "SANE_STATUS_IO_ERROR"\n')
    request = printer.prepare_scan(devices[0]['id'], root / 'failed.png', '150')
    manager.start(request)
    wait(lambda: manager.status()['state'] not in ('running', 'starting'))
    assert manager.status()['state'] == 'failed', manager.status()
    assert not (root / 'failed.png').exists()
    (sane / 'dll.conf').write_text('')
    assert not printer.scanners()['devices']
    checks.append('Real scanner I/O failure and no-device discovery')
    checks += ['Real SANE scanner discovery and valid PNG publication', 'Existing file protection and real scan cancellation without partial output']
    print(json.dumps(dict(ok=True, checks=checks), indent=2))
except BaseException:
    for process, stream in processes:
        stream.flush()
        print(stream.name, Path(stream.name).read_text()[-1800:], file=sys.stderr)
    raise
finally:
    for process, stream in reversed(processes):
        process.terminate()
        try: process.wait(timeout=3)
        except subprocess.TimeoutExpired: process.kill(); process.wait()
        stream.close()
    shutil.rmtree(root)
