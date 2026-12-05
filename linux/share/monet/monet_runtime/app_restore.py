"""Reviewed app inventories and resumable Flatpak reinstalls.

A backup supplies identifiers, never repositories, commands or sandbox overrides.
Resolution uses local configuration only; network access starts in the worker.
"""
import json
import os
from pathlib import Path
import re
import stat
import threading
import time

try:
    from .control_jobs import Problem
except ImportError:
    from control_jobs import Problem

MAX_BYTES = 1024 * 1024
MAX_APPS = 500
APP_ID = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*(?:\.[A-Za-z_][A-Za-z0-9_-]*){2,}")
PART = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}")


def inventory(text):
    if len(text.encode("utf-8")) > MAX_BYTES:
        raise Problem("The saved app list is too large to review.")
    data = json.loads(text)
    if not isinstance(data, dict) or data.get("format") not in (1, 2) or not isinstance(data.get("apps"), list):
        raise Problem("This backup has an unsupported app list.")
    if len(data["apps"]) > MAX_APPS:
        raise Problem("The saved app list has too many apps to review.")
    rows, seen, skipped = [], set(), 0
    for entry in data["apps"]:
        if not isinstance(entry, dict):
            skipped += 1
            continue
        app = entry.get("id", "")
        if not isinstance(app, str) or len(app) > 255 or not APP_ID.fullmatch(app):
            skipped += 1
            continue
        origin, branch, arch = (entry.get(key, "") for key in ("origin", "branch", "arch"))
        if data["format"] == 2 and any(not isinstance(value, str) or not PART.fullmatch(value)
                                       for value in (origin, branch, arch)):
            skipped += 1
            continue
        key = (app, origin, branch, arch) if data["format"] == 2 else (app,)
        if key in seen:
            continue
        seen.add(key)
        name = entry.get("name")
        name = " ".join(name.split())[:160] if isinstance(name, str) else app
        rows.append(dict(id=app, name=name or app, origin=origin, branch=branch, arch=arch,
                         installation=entry.get("installation", ""), legacy=data["format"] == 1))
    return rows, skipped


def saved_inventory(plan):
    try:
        from .guided_restore import APP_LIST, directory, identity
    except ImportError:
        from guided_restore import APP_LIST, directory, identity
    entry = next((entry for entry in plan["entries"] if entry["path"] == APP_LIST), None)
    if not entry:
        return [], 0
    if entry["identity"][2] > MAX_BYTES:
        raise Problem("The saved app list is too large to review.")
    root = os.stat(plan["source"], follow_symlinks=False)
    if [root.st_dev, root.st_ino] != plan["sourceIdentity"]:
        raise Problem("The backup drive changed. Review it again.")
    folder = directory(plan["source"], str(Path(APP_LIST).parent))
    try:
        fd = os.open(Path(APP_LIST).name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
        with os.fdopen(fd, "rb") as stream:
            before = os.fstat(fd)
            if not stat.S_ISREG(before.st_mode) or identity(before) != entry["identity"]:
                raise Problem("The saved app list changed. Review the backup again.")
            text = stream.read(MAX_BYTES + 1)
            if len(text) > MAX_BYTES or identity(os.fstat(fd)) != entry["identity"]:
                raise Problem("The saved app list changed or is too large.")
    finally:
        os.close(folder)
    return inventory(text.decode("utf-8"))


class Flatpaks:
    def __init__(self):
        import gi
        gi.require_version("Flatpak", "1.0")
        from gi.repository import Flatpak, Gio, GLib
        self.api, self.gio, self.glib = Flatpak, Gio, GLib
        self.installations = {"user": Flatpak.Installation.new_user(None)}
        for installation in Flatpak.get_system_installations(None):
            name = installation.get_id()
            self.installations["system" if name in (None, "default") else name] = installation
        for installation in self.installations.values():
            installation.set_no_interaction(True)

    def snapshot(self):
        remotes, installed = [], set()
        for scope, installation in self.installations.items():
            installation.drop_caches(None)
            installed.update(ref.get_name() for ref in installation.list_installed_refs_by_kind(self.api.RefKind.APP, None))
            for remote in installation.list_remotes(None):
                if remote.get_disabled():
                    continue
                remotes.append(dict(scope=scope, name=remote.get_name(), url=remote.get_url(),
                                    verify=remote.get_gpg_verify(), collection=remote.get_collection_id() or ""))
        return dict(remotes=remotes, installed=installed, arch=self.api.get_default_arch(),
                    arches=list(self.api.get_supported_arches()))

    def install(self, row, progress, cancelled):
        api, gio, glib = self.api, self.gio, self.glib
        cancel = gio.Cancellable()
        stopped = threading.Event()
        deadline = time.monotonic() + 1800
        def watch():
            while not stopped.wait(0.2):
                if cancelled() or time.monotonic() > deadline:
                    cancel.cancel()
                    return
        watcher = threading.Thread(target=watch, daemon=True)
        watcher.start()
        error = []
        try:
            installation = self.installations[row["remote"]["scope"]]
            transaction = api.Transaction.new_for_installation(installation, cancel)
            transaction.set_no_interaction(True)
            transaction.add_default_dependency_sources()
            transaction.connect("add-new-remote", lambda *args: False)
            # Dependencies may use already configured sources, never a URL from
            # the saved inventory or a new runtime repository.
            transaction.connect("choose-remote-for-ref", lambda t, app, ref, remotes: 0 if remotes else -1)
            steps = {"total": 1, "index": -1}
            def ready(t):
                steps["total"] = max(1, len(t.get_operations()))
                return not cancelled()
            def operation(t, op, meter):
                steps["index"] += 1
                index = steps["index"]
                meter.set_update_frequency(500)
                meter.connect("changed", lambda p: progress((index * 100 + p.get_progress()) / steps["total"], op.get_ref()))
            def failed(t, op, exc, details):
                error.append(exc.message[:600])
                return False
            transaction.connect("new-operation", operation)
            transaction.connect("ready", ready)
            transaction.connect("operation-error", failed)
            transaction.add_install(row["remote"]["name"], row["ref"], None)
            if cancelled():
                cancel.cancel()
            if not transaction.run(cancel):
                raise Problem(error[-1] if error else "The app could not be installed.")
            _, name, arch, branch = row["ref"].split("/")
            installation.drop_caches(None)
            installation.get_installed_ref(api.RefKind.APP, name, arch, branch, None)
        except glib.Error as exc:
            if time.monotonic() > deadline:
                raise Problem("Installation timed out. Check your connection and retry.") from None
            raise Problem(error[-1] if error else exc.message[:600]) from None
        finally:
            stopped.set()
            watcher.join(timeout=1)


def resolve(entries, snapshot):
    rows = []
    for index, entry in enumerate(entries):
        row = dict(entry, key=str(index), available=False, reason="")
        origin = "flathub" if entry["legacy"] else entry["origin"]
        branch = "stable" if entry["legacy"] else entry["branch"]
        arch = snapshot["arch"] if entry["legacy"] else entry["arch"]
        row.update(origin=origin, branch=branch, arch=arch, ref=f"app/{entry['id']}/{arch}/{branch}")
        sources = [remote for remote in snapshot["remotes"] if remote["name"] == origin]
        sources.sort(key=lambda remote: (remote["scope"] != entry["installation"], remote["scope"] != "user"))
        if entry["id"] in snapshot["installed"]:
            row["reason"] = "Already installed"
        elif arch not in snapshot["arches"]:
            row["reason"] = "Not supported by this computer's architecture"
        elif not sources:
            row["reason"] = f"Source {origin} is not configured or is disabled"
        else:
            row.update(available=True, remote=sources[0])
        rows.append(row)
    return rows


def review(plan, backend=None):
    entries, skipped = saved_inventory(plan)
    rows = resolve(entries, (backend or Flatpaks()).snapshot()) if entries else []
    return dict(apps=rows, appSkipped=skipped)


def prepare(jobs, token, keys):
    plan = json.loads((jobs.root / "preview.json").read_text())
    if token != plan["token"] or time.time() - plan["created"] > 3600:
        raise Problem("This preview expired. Review the backup again.")
    chosen = set(keys.split(","))
    rows = [row for row in plan.get("apps", []) if row["key"] in chosen]
    if not rows or len(rows) != len(chosen) or any(not row["available"] for row in rows):
        raise Problem("Choose available apps from this preview.")
    return dict(operation="apps", apps=[dict(row, state="pending", percent=0, message="") for row in rows])


def retry(jobs, request_id):
    status = jobs.status()
    request = json.loads((jobs.root / "request.json").read_text())
    if status.get("id") != request_id or request.get("id") != request_id or request.get("operation") != "apps":
        raise Problem("The restore job changed. Refresh its status.")
    if status["state"] in ("running", "starting"):
        raise Problem("An operation is already running.")
    done = {row["key"] for row in status.get("apps", []) if row["state"] in ("installed", "present")}
    rows = [row for row in request["apps"] if row["key"] not in done]
    if not rows:
        raise Problem("All selected apps have been restored.")
    return dict(operation="apps", apps=[dict(row, state="pending", percent=0, message="") for row in rows],
                retryOf=request_id)


def restore(request, jobs, backend=None):
    backend = backend or Flatpaks()
    rows = [dict(row) for row in request["apps"]]
    def publish(state="running", message="Restoring selected apps…"):
        data = dict(id=request["id"], operation="apps", apps=rows, total=len(rows),
                    completed=sum(row["state"] in ("installed", "present") for row in rows), message=message)
        jobs.update(state=state, **data)
        return data
    for row in rows:
        if (jobs.root / "cancel").exists():
            break
        row.update(state="installing", percent=0, message="Resolving app and required runtimes…")
        publish()
        try:
            snapshot = backend.snapshot()
            if row["id"] in snapshot["installed"]:
                row.update(state="present", percent=100, message="Already installed")
                continue
            if row["remote"] not in snapshot["remotes"]:
                raise Problem("The configured source changed. Review the backup again.")
            def progress(percent, ref):
                row.update(percent=max(0, min(100, int(percent))), message=ref)
                publish()
            backend.install(row, progress, lambda: (jobs.root / "cancel").exists())
            row.update(state="installed", percent=100, message="Installed")
        except Exception as exc:
            row.update(state="failed", message=str(exc)[:600] or "Installation failed. Try again.")
        finally:
            publish()
    cancelled = (jobs.root / "cancel").exists()
    incomplete = any(row["state"] not in ("installed", "present") for row in rows)
    state = "cancelled" if cancelled and incomplete else "partial" if incomplete else "done"
    message = ("Stopped. Installed apps are kept; unfinished apps can be retried." if cancelled and incomplete else
               "Some apps could not be installed. Review the results and retry unfinished apps." if incomplete else
               "All selected apps are installed. Open them to sign in again.")
    return dict(publish(state, message), state=state)
