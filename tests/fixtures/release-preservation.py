#!/usr/bin/env python3
"""Seed/check persistent data in the marked disposable release VM, never the host.

Run as root with MONET_RELEASE_VM=1 and an existing `beta` test account.
Requires the system org.freedesktop.Platform//25.08 test runtime. Run `seed`
on the old release, then `check` after updating, signing in again and rolling back.
The separate preservation.py qualification fixture covers the live Plasma layout.
"""
import hashlib
import json
import os
from pathlib import Path
import pwd
import subprocess
import sys

if (os.environ.get("MONET_RELEASE_VM") != "1" or os.geteuid() != 0
        or not Path("/run/monet099-qualification").is_file()
        or subprocess.check_output(["systemd-detect-virt"], text=True).strip() not in ("kvm", "qemu")):
    raise SystemExit("This fixture requires the explicitly marked disposable release VM.")

account = pwd.getpwnam("beta")
home = Path(account.pw_dir)
root = Path("/var/tmp/monet-release-preservation")
app = "org.monet.ReleasePermissionFixture"
environment = dict(os.environ, HOME=str(home), USER="beta", LOGNAME="beta",
                   XDG_RUNTIME_DIR=f"/run/user/{account.pw_uid}",
                   DBUS_SESSION_BUS_ADDRESS=f"unix:path=/run/user/{account.pw_uid}/bus")


def run(*args, user=True):
    prefix = ["setpriv", f"--reuid={account.pw_uid}", f"--regid={account.pw_gid}", "--init-groups"] if user else []
    result = subprocess.run([*prefix, *map(str, args)], env=environment, text=True,
                            capture_output=True, timeout=90)
    if result.returncode:
        raise AssertionError(f"{args[0]} failed: {result.stderr[-1600:]}")
    return result.stdout.strip()


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def seed():
    if root.exists():
        raise SystemExit("A preservation baseline already exists; refusing to replace it.")
    root.mkdir(mode=0o755)
    os.chown(root, account.pw_uid, account.pw_gid)
    build = root / "build"
    run("mkdir", "-p", build / "files/bin")
    metadata = ("[Application]\nname=" + app + "\nruntime=org.freedesktop.Platform/x86_64/25.08\n"
                "sdk=org.freedesktop.Platform/x86_64/25.08\ncommand=readlink\n")
    (build / "metadata").write_text(metadata)
    os.chown(build / "metadata", account.pw_uid, account.pw_gid)
    run("flatpak", "build-finish", "--share=network", "--filesystem=xdg-music:ro",
        "--env=MONET_KEPT=yes", build)
    run("flatpak", "build-export", "--disable-sandbox", root / "repo", build)
    for scope in ("system", "user"):
        run("flatpak", "install", "--" + scope, "--assumeyes", "--noninteractive",
            "--no-deps", "--no-related", root / "repo", app, user=scope == "user")
    run("flatpak", "override", "--user", "--unshare=network", "--filesystem=xdg-documents:ro", app)
    files = {
        "Documents/Release preservation.txt": "Personal file survives update and rollback.\n",
        ".config/spicetify/config-xpui.ini": "[Setting]\ncurrent_theme = Monet\ncolor_scheme = Smoke\ninject_css = 1\n",
    }
    for relative, content in files.items():
        path = home / relative
        if path.exists():
            raise AssertionError("Refusing to replace existing fixture path: " + relative)
        run("mkdir", "-p", path.parent)
        path.write_text(content)
        path.chmod(0o600)
        os.chown(path, account.pw_uid, account.pw_gid)
    files[".local/share/flatpak/overrides/" + app] = ""
    layouts = list((home / ".local/share/monet/layouts").glob("*.json"))
    assert layouts, "Save a real desktop layout before seeding preservation checks"
    for path in layouts:
        json.loads(path.read_text())
        files[str(path.relative_to(home))] = ""
    baseline = {relative: {"sha256": digest(home / relative), "mode": (home / relative).stat().st_mode & 0o777}
                for relative in files}
    (root / "baseline.json").write_text(json.dumps(baseline, indent=2) + "\n")


def check():
    baseline = json.loads((root / "baseline.json").read_text())
    for relative, expected in baseline.items():
        path = home / relative
        assert digest(path) == expected["sha256"], relative + " changed"
        assert path.stat().st_uid == account.pw_uid, relative + " ownership changed"
        assert path.stat().st_mode & 0o777 == expected["mode"], relative + " permissions changed"
    host_network = run("readlink", "/proc/self/ns/net")
    for scope in ("user", "system"):
        actual = run("flatpak", "run", "--" + scope, "--command=readlink", app, "/proc/self/ns/net")
        assert actual != host_network, scope + " app regained network access"
        permission = run("flatpak", "info", "--" + scope, "--show-permissions", app)
        assert "xdg-music:ro" in permission and "xdg-documents:ro" in permission and "MONET_KEPT=yes" in permission
    module = Path("/usr/share/monet/monet_runtime/app_permissions.py")
    if module.exists():
        for scope in ("user", "system"):
            reply = json.loads(run("/usr/libexec/monet-quick", "app-permissions", "review", app, scope))
            assert reply.get("ok") and not reply["network"], reply
    print(json.dumps({"ok": True, "preservedFiles": baseline, "networkDenied": ["user", "system"],
                      "unrelatedPermissionsPreserved": True}, indent=2))


if sys.argv[1:] == ["seed"]:
    seed()
elif sys.argv[1:] != ["check"]:
    raise SystemExit("Use seed or check")
check()
