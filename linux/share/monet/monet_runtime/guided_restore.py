"""Preview a home-folder backup and restore without replacing current files.

Only visible personal files, a small preference allowlist, saved Monet layouts
and the backup's app inventory are included. Wallets, tokens, autostart and app
executables are deliberately outside this workflow. No old UID is retained.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import time
import uuid

try:
    from .control_jobs import Jobs, Problem, atomic_json, unhex
except ImportError:
    from control_jobs import Jobs, Problem, atomic_json, unhex

PREFERENCES = {".config/kdeglobals", ".config/kcminputrc", ".config/kglobalshortcutsrc",
               ".config/plasmanotifyrc", ".config/plasma-org.kde.plasma.desktop-appletsrc",
               ".config/monet/prefs.json", ".config/monet/light", ".config/monet/weather.json",
               ".config/monet/audio-names.json"}
CATEGORIES = ("documents", "preferences", "layouts", "apps")
APP_LIST = ".local/share/monet/backup-apps.json"


def category(name):
    if not name.startswith("."):
        return "documents"
    if name in PREFERENCES:
        return "preferences"
    if name.startswith(".local/share/monet/layouts/") and name.endswith(".json"):
        return "layouts"
    if name == APP_LIST:
        return "apps"
    return None


def identity(info):
    return [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, stat.S_IMODE(info.st_mode)]


def directory(root, relative="", create=False):
    """Open every directory without following links, including the root."""
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in Path(relative).parts:
            if part in ("..", "/"):
                raise Problem("Invalid restore path.")
            if create:
                try:
                    os.mkdir(part, 0o700, dir_fd=fd)
                except FileExistsError:
                    pass
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
        return fd
    except BaseException:
        os.close(fd)
        raise


def preview(source, jobs, home=None):
    source = Path(source).resolve(strict=True)
    home = Path(home or Path.home()).resolve(strict=True)
    if source == home or source in home.parents or home in source.parents:
        raise Problem("Choose the saved account folder on your backup drive or in an earlier version, not your current home.")
    if (source / "Monet Backup").is_dir():
        source = (source / "Monet Backup").resolve(strict=True)
    if source == home or source in home.parents or home in source.parents:
        raise Problem("Choose the saved account folder on your backup drive or in an earlier version, not your current home.")
    if source.name == "Monet Backup":
        accounts = [dict(name=child.name, path=str(child)) for child in sorted(source.iterdir())
                    if child.is_dir() and not child.is_symlink() and (child / ".config").is_dir()]
        if not accounts:
            raise Problem("No account backup found here. Choose the saved account folder, not the drive or its earlier-files folder.")
        return {"ok": True, "accounts": accounts[:80], "source": str(source)}
    root_info = source.stat()
    if not stat.S_ISDIR(root_info.st_mode):
        raise Problem("Choose the account folder inside Monet Backup.")
    entries, skipped, totals = [], 0, {name: {"files": 0, "bytes": 0, "conflicts": 0, "examples": []} for name in CATEGORIES}
    deadline = time.monotonic() + 45
    # fwalk opens directories without following symlinks. Hidden subtrees not
    # used by the selected categories are pruned before touching their content.
    allowed_parents = {str(parent) for name in PREFERENCES | {APP_LIST, ".local/share/monet/layouts/item.json"}
                       for parent in Path(name).parents}
    for folder, dirs, files, fd in os.fwalk(source, follow_symlinks=False):
        if time.monotonic() > deadline:
            raise Problem("This backup is too large to review at once. Choose a smaller folder.")
        relative = Path(folder).relative_to(source)
        for name in dirs[:]:
            rel = (relative / name).as_posix()
            if stat.S_ISLNK(os.stat(name, dir_fd=fd, follow_symlinks=False).st_mode):
                skipped += 1
                dirs.remove(name)
            elif rel.startswith(".") and rel not in allowed_parents and not rel.startswith(".local/share/monet/layouts/"):
                dirs.remove(name)
        for name in files:
            rel = (relative / name).as_posix()
            group = category(rel)
            if not group:
                continue
            info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            if not stat.S_ISREG(info.st_mode):
                skipped += 1
                continue
            entries.append({"path": rel, "category": group, "identity": identity(info)})
            totals[group]["files"] += 1
            totals[group]["bytes"] += info.st_size
            totals[group]["conflicts"] += int(os.path.lexists(home / rel))
            if len(totals[group]["examples"]) < 3:
                totals[group]["examples"].append(rel)
            if len(entries) > 100000 or time.monotonic() > deadline:
                raise Problem("This backup is too large to review at once. Choose a smaller folder.")
    if not entries:
        raise Problem("No restorable files found. Choose the saved account folder inside Monet Backup.")
    token = uuid.uuid4().hex
    plan = {"token": token, "source": str(source), "sourceIdentity": [root_info.st_dev, root_info.st_ino],
            "home": str(home), "created": time.time(), "entries": entries, "totals": totals}
    # A bad inventory must not prevent recovery of personal files.
    try:
        try:
            from .app_restore import review
        except ImportError:
            from app_restore import review
        app_review = review(plan)
    except Exception as exc:
        app_review = {"apps": [], "appMessage": "App list unavailable: " + str(exc)[:400]}
    plan.update(app_review)
    atomic_json(jobs.root / "preview.json", plan)
    return {"ok": True, "token": token, "source": str(source), "totals": totals,
            "skipped": skipped, "free": shutil.disk_usage(home).free, **app_review}


def prepare(jobs, token, categories):
    plan = json.loads((jobs.root / "preview.json").read_text())
    if token != plan["token"] or time.time() - plan["created"] > 3600:
        raise Problem("This preview expired. Review the backup again.")
    chosen = set(categories.split(","))
    if not chosen or not chosen <= set(CATEGORIES):
        raise Problem("Choose what to restore.")
    plan["entries"] = [entry for entry in plan["entries"] if entry["category"] in chosen]
    if not plan["entries"]:
        raise Problem("The selected categories contain no files.")
    size = sum(entry["identity"][2] for entry in plan["entries"])
    if shutil.disk_usage(plan["home"]).free < size + 16 * 1024 * 1024:
        raise Problem("Not enough free space. Free some space or select fewer categories.")
    return plan


def equal_file(fd, name, digest, jobs):
    try:
        other = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    except OSError:
        return False
    with os.fdopen(other, "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            return False
        check = hashlib.sha256()
        while chunk := stream.read(1024 * 1024):
            jobs.check_cancel()
            check.update(chunk)
        return check.digest() == digest


def conflict_name(relative, attempt, directory_fd):
    marker = f" (restored {attempt})"
    name = relative.stem + marker + relative.suffix
    limit = os.fpathconf(directory_fd, "PC_NAME_MAX")
    if limit < 0 or len(os.fsencode(name)) <= limit:
        return name

    def shortened(text, budget):
        # Count filesystem bytes without splitting a Unicode character.
        while len(os.fsencode(text)) > budget:
            text = text[:-1]
        return text

    # Preserve ordinary extensions and distinguish names sharing a long prefix.
    # The deterministic name also makes retry find its already-restored copy.
    marker = "-" + hashlib.sha256(os.fsencode(relative.name)).hexdigest()[:10] + marker
    budget = limit - len(os.fsencode(marker))
    if budget < 1:
        raise Problem("The destination cannot store restored filenames this long.")
    extension = shortened(relative.suffix, min(32, budget // 2))
    stem = shortened(relative.stem, budget - len(os.fsencode(extension)))
    return stem + marker + extension


def restore(plan, jobs):
    source, home = Path(plan["source"]), Path(plan["home"])
    root_info = source.stat()
    if [root_info.st_dev, root_info.st_ino] != plan["sourceIdentity"]:
        raise Problem("The backup drive changed. Preview it again.")
    copied = unchanged = conflicts = 0
    for index, entry in enumerate(plan["entries"]):
        jobs.check_cancel()
        relative = Path(entry["path"])
        jobs.update(state="running", completed=index, total=len(plan["entries"]), message=str(relative))
        src = directory(source, str(relative.parent))
        try:
            dst = directory(home, str(relative.parent), create=True)
        except BaseException:
            os.close(src)
            raise
        temporary = ".monet-restore-" + uuid.uuid4().hex
        try:
            jobs.update(state="running", completed=index, total=len(plan["entries"]), message=str(relative),
                        staging=str(home / relative.parent / temporary))
            file_fd = os.open(relative.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=src)
            with os.fdopen(file_fd, "rb") as original:
                if not stat.S_ISREG(os.fstat(file_fd).st_mode) or identity(os.fstat(file_fd)) != entry["identity"]:
                    raise Problem("A backup file changed. Preview again before restoring: " + str(relative))
                out_fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=dst)
                digest = hashlib.sha256()
                with os.fdopen(out_fd, "wb") as output:
                    while chunk := original.read(1024 * 1024):
                        jobs.check_cancel()
                        output.write(chunk)
                        digest.update(chunk)
                    if identity(os.fstat(file_fd)) != entry["identity"]:
                        raise Problem("The backup changed during copying. Preview it again.")
                    output.flush()
                    os.fchmod(out_fd, entry["identity"][4] & 0o777)
                    os.utime(out_fd, ns=(entry["identity"][3], entry["identity"][3]))
                    os.fsync(out_fd)
            jobs.check_cancel()
            for attempt in range(10000):
                name = relative.name if not attempt else conflict_name(relative, attempt, dst)
                try:
                    os.link(temporary, name, src_dir_fd=dst, dst_dir_fd=dst, follow_symlinks=False)
                    copied += 1
                    conflicts += int(attempt > 0)
                    os.fsync(dst)
                    break
                except FileExistsError:
                    if equal_file(dst, name, digest.digest(), jobs):
                        unchanged += 1
                        break
            else:
                raise Problem("Too many copies of " + str(relative))
        finally:
            try:
                os.unlink(temporary, dir_fd=dst)
            except FileNotFoundError:
                pass
            os.close(src)
            os.close(dst)
    return {"completed": len(plan["entries"]), "copied": copied, "unchanged": unchanged, "conflicts": conflicts,
            "message": f"Restored {copied} files; {unchanged} already present; {conflicts} kept beside current files. Existing files were not replaced."}


def dispatch(args):
    try:
        jobs = Jobs("restore")
        if args == ["status"] or not args:
            return jobs.status()
        if args == ["cancel"]:
            return jobs.cancel()
        if len(args) == 2 and args[0] == "preview":
            return preview(unhex(args[1]), jobs)
        if len(args) == 3 and args[0] == "start":
            return jobs.start(prepare(jobs, args[1], args[2]))
        if args and args[0] in ("apps-start", "apps-retry"):
            try:
                from . import app_restore
            except ImportError:
                import app_restore
            if len(args) == 3 and args[0] == "apps-start":
                return jobs.start(app_restore.prepare(jobs, args[1], args[2]))
            if len(args) == 2 and args[0] == "apps-retry":
                return jobs.start(app_restore.retry(jobs, args[1]))
        raise Problem("Unknown restore action.")
    except (Problem, OSError, ValueError, KeyError) as exc:
        return {"ok": False, "message": str(exc)[:600]}
