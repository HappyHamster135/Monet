"""Exercise actual Flatpak network isolation in a disposable user installation."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.test import private_session

spec = importlib.util.spec_from_file_location("permissions", ROOT / "linux/share/monet/monet_runtime/app_permissions.py")
permissions = importlib.util.module_from_spec(spec)
spec.loader.exec_module(permissions)
APP = "org.monet.PermissionFixture"

with private_session() as env, tempfile.TemporaryDirectory(prefix="monet-permission-fixture-") as directory:
    root = Path(directory)
    build = root / "build"
    (build / "files/bin").mkdir(parents=True)
    (build / "metadata").write_text("[Application]\nname=" + APP + "\nruntime=org.freedesktop.Platform/x86_64/25.08\nsdk=org.freedesktop.Platform/x86_64/25.08\ncommand=fixture\n")
    launcher = build / "files/bin/fixture"
    launcher.write_text('#!/bin/sh\nexec "$@"\n')
    launcher.chmod(0o755)

    def command(*args):
        result = subprocess.run(args, env=env, text=True, capture_output=True, timeout=45)
        if result.returncode:
            raise RuntimeError(result.stderr[-2000:])
        return result.stdout

    command("flatpak", "build-finish", "--share=network", "--filesystem=xdg-music:ro", "--env=KEPT=yes", str(build))
    command("flatpak", "build-export", "--disable-sandbox", str(root / "repo"), str(build))
    command("flatpak", "install", "--user", "--assumeyes", "--no-deps", "--no-related", str(root / "repo"), APP)
    before = permissions.review(command, APP, "user")
    assert before["ok"] and before["network"], before
    host = os.readlink("/proc/self/ns/net")

    def namespace():
        return command("flatpak", "run", "--user", "--command=readlink", APP, "/proc/self/ns/net").strip()

    assert namespace() == host
    denied = permissions.set_network(command, APP, "user", before["token"], False)
    assert denied["ok"] and not denied["network"], denied
    assert namespace() != host
    # An app update must not silently restore network access from its manifest.
    initial_commit = command("flatpak", "info", "--user", "--show-commit", APP).strip()
    (build / "files/version").write_text("second build\n")
    command("flatpak", "build-export", "--disable-sandbox", str(root / "repo"), str(build))
    command("flatpak", "update", "--user", "--assumeyes", "--no-deps", "--no-related", APP)
    assert command("flatpak", "info", "--user", "--show-commit", APP).strip() != initial_commit
    updated = permissions.review(command, APP, "user")
    assert updated["ok"] and not updated["network"], updated
    assert namespace() != host
    allowed = permissions.set_network(command, APP, "user", updated["token"], True)
    assert allowed["ok"] and allowed["network"], allowed
    assert namespace() == host
    assert allowed["filesystems"] == before["filesystems"]
    assert "KEPT=yes" in command("flatpak", "info", "--user", "--show-permissions", APP)
    shared = Path(env["HOME"]) / "Shared folder"
    shared.mkdir()
    (shared / "marker").write_text("folder fixture")
    read_only = permissions.set_folder(command, APP, "user", allowed["token"], str(shared), "ro")
    assert read_only["ok"], read_only
    assert command("flatpak", "run", "--user", "--command=cat", APP, str(shared / "marker")) == "folder fixture"
    def can_write():
        return subprocess.run(["flatpak", "run", "--user", "--command=touch", APP, str(shared / "new")],
                              env=env, capture_output=True, timeout=30).returncode == 0
    assert not can_write()
    writable = permissions.set_folder(command, APP, "user", read_only["token"], str(shared), "rw")
    assert writable["ok"] and can_write(), writable
    revoked = permissions.set_folder(command, APP, "user", writable["token"], str(shared), "off")
    assert revoked["ok"], revoked
    assert subprocess.run(["flatpak", "run", "--user", "--command=cat", APP, str(shared / "marker")],
                          env=env, capture_output=True, timeout=30).returncode != 0
    assert revoked["network"] and "xdg-music:ro" in revoked["filesystems"]
    assert "KEPT=yes" in command("flatpak", "info", "--user", "--show-permissions", APP)
    print(json.dumps(dict(ok=True, deniedNetworkIsolated=True, deniedNetworkSurvivesUpgrade=True,
                         allowedNetworkRestored=True, unrelatedPermissionsPreserved=True,
                         readOnlyFolderVerified=True, writableFolderVerified=True, folderGrantRevoked=True,
                         installation="disposable user installation")))
