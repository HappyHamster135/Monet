"""Account-local, cancellable work for Settings; never needs a root helper."""
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import threading
import time
import uuid


class Problem(Exception):
    pass


def command(*args, timeout=15):
    try:
        result = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True,
                                text=True, timeout=timeout, env=dict(os.environ, LC_ALL="C"))
    except FileNotFoundError:
        raise Problem(f"{args[0]} is not installed.") from None
    except subprocess.TimeoutExpired:
        raise Problem("The device or service did not respond in time. Refresh and try again.") from None
    if result.returncode:
        raise Problem((result.stderr.strip() or result.stdout.strip() or "The operation failed.")[:600])
    return result.stdout


def unhex(value):
    if not re.fullmatch(r"(?:[0-9a-f]{2}){1,8192}", value):
        raise Problem("Choose a valid file or device.")
    value = bytes.fromhex(value).decode("utf-8")
    if "\0" in value:
        raise Problem("Invalid path.")
    return value


def atomic_json(path, data):
    temp = path.with_suffix(".new-" + uuid.uuid4().hex)
    try:
        with temp.open("x", encoding="utf-8") as stream:
            os.chmod(temp, 0o600)
            json.dump(data, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


class Jobs:
    def __init__(self, kind, root=None):
        if kind not in ("restore", "scan"):
            raise Problem("Unknown operation.")
        self.kind = kind
        self.root = Path(root or Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "monet/settings-jobs") / kind
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.status_file = self.root / "status.json"

    def lock(self):
        stream = (self.root / "worker.lock").open("a")
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            stream.close()
            raise Problem("An operation is already running.") from None
        return stream

    def status(self):
        try:
            data = json.loads(self.status_file.read_text())
        except (OSError, ValueError):
            return {"ok": True, "state": "idle"}
        if data.get("state") in ("running", "starting"):
            try:
                with self.lock():
                    # The worker may have finished between our read and lock.
                    data = json.loads(self.status_file.read_text())
                    if data.get("state") in ("running", "starting"):
                        self.cleanup_staging(data.get("staging"))
                        self.cleanup_pages(data.get("stagingDirectory"))
                        message = ("Interrupted. Installed apps are kept; retry unfinished apps."
                                   if data.get("operation") == "apps" else
                                   "Interrupted. Completed files are safe; you can preview and retry.")
                        data.update(state="interrupted", message=message)
                        atomic_json(self.status_file, data)
            except Problem:
                pass
        return dict(data, ok=True)

    def cleanup_staging(self, path):
        if not path:
            return
        path = Path(path)
        prefix = ".monet-restore-" if self.kind == "restore" else ".monet-scan-"
        if not path.is_absolute() or not path.name.startswith(prefix):
            return
        try:
            # A stale staging path never authorizes following a symlink or
            # removing another account's file after an interrupted operation.
            fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                info = os.stat(path.name, dir_fd=fd, follow_symlinks=False)
                if stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid():
                    os.unlink(path.name, dir_fd=fd)
            finally:
                os.close(fd)
        except OSError:
            pass

    def update(self, **data):
        atomic_json(self.status_file, dict(ok=True, **data))

    def cleanup_pages(self, path):
        if self.kind != "scan" or not path:
            return
        path = Path(path)
        if path.parent != self.root or not path.name.startswith(".monet-scan-pages-"):
            return
        try:
            info = path.lstat()
            if stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid():
                shutil.rmtree(path)
        except OSError:
            pass

    def start(self, request):
        lock = self.lock()
        try:
            try:
                previous = json.loads(self.status_file.read_text())
            except (OSError, ValueError):
                previous = {}
            if request.get("retryOf"):
                if previous.get("id") != request["retryOf"]:
                    raise Problem("The restore job changed. Refresh its status.")
            if previous.get("state") in ("running", "starting"):
                self.cleanup_staging(previous.get("staging"))
                self.cleanup_pages(previous.get("stagingDirectory"))
            request_id = uuid.uuid4().hex
            request = dict(request, id=request_id)
            atomic_json(self.root / "request.json", request)
            (self.root / "cancel").unlink(missing_ok=True)
            detail = {"operation": "apps", "apps": request["apps"], "total": len(request["apps"])} if request.get("operation") == "apps" else {}
            self.update(state="starting", message="Starting…", completed=0, id=request_id, **detail)
            # Inherit the held flock: status and a second Settings process cannot
            # race the worker's startup. No subprocess PID is used as authority.
            process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), self.kind,
                              str(self.root.parent), str(lock.fileno())], pass_fds=(lock.fileno(),),
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
            threading.Thread(target=process.wait, daemon=True).start()
        finally:
            lock.close()
        return self.status()

    def cancel(self):
        (self.root / "cancel").touch(mode=0o600)
        return self.status()

    def check_cancel(self):
        if (self.root / "cancel").exists():
            raise Problem("Cancelled. Completed files are safe.")


def worker(kind, root, fd):
    jobs = Jobs(kind, root)
    # Keep the inherited lock until all publication/cleanup has finished.
    with os.fdopen(int(fd), "a"):
        try:
            request = json.loads((jobs.root / "request.json").read_text())
            if kind == "restore":
                if request.get("operation") == "apps":
                    from app_restore import restore
                else:
                    from guided_restore import restore
                result = restore(request, jobs)
            else:
                if request.get("operation") == "document":
                    from scan_document import scan
                else:
                    from printer_controls import scan
                result = scan(request, jobs)
            jobs.update(**dict(result, state=result.get("state", "done")))
        except Exception as exc:
            cancelled = (jobs.root / "cancel").exists()
            current = jobs.status()
            current.pop("ok", None)
            current.pop("staging", None)
            current.pop("stagingDirectory", None)
            jobs.update(**dict(current, state="cancelled" if cancelled else "failed", message=str(exc)[:600]))


if __name__ == "__main__":
    worker(*sys.argv[1:])
