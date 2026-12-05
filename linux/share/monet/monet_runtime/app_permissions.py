"""Review effective Flatpak access and change individual account-level grants.

Native applications are not represented as sandboxed. Commands use verified
installed identities, never shell strings. An edit requires the reviewed state
to remain current, and is read back before success is reported.
"""
import configparser
import hashlib
import posixpath
import re

APP_ID = re.compile(r"[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+){2,}")
INSTALLATION = re.compile(r"[A-Za-z0-9_-]{1,64}")
FOLDERS = {"home", "host", "host-os", "host-etc", "xdg-desktop", "xdg-documents",
           "xdg-download", "xdg-music", "xdg-pictures", "xdg-videos", "xdg-public-share",
           "xdg-templates", "xdg-config", "xdg-cache", "xdg-data", "xdg-run"}


def filesystem(value):
    """One direct Flatpak grant, not a claim about all routes to this folder."""
    if not isinstance(value, str) or not value or len(value) > 4096:
        return None
    denied = value.startswith("!")
    value = value.removeprefix("!")
    path, separator, mode = value.rpartition(":")
    if not separator:
        path, mode = value, "rw"
    if mode not in ("ro", "rw", "create") or any(ord(c) < 32 or c in ":;\\" for c in path):
        return None
    base = path.split("/", 1)[0]
    if not (path.startswith(("/", "~/")) or base in FOLDERS):
        return None
    if path == "/" or posixpath.normpath(path) != path or any(p in (".", "..") for p in path.split("/")):
        return None
    if base in ("host", "host-os", "host-etc") and "/" in path:
        return None
    return {"path": path, "mode": "off" if denied else mode}


def inventory(run):
    text = run("flatpak", "list", "--app", "--columns=application,name,installation")
    if text is None or len(text) > 1_000_000:
        return {"ok": False, "problem": "unavailable", "apps": []}
    apps = {}
    for line in text.splitlines():
        fields = line.split("\t")
        if len(fields) != 3:
            continue
        app, name, installation = (value.strip() for value in fields)
        if APP_ID.fullmatch(app) and INSTALLATION.fullmatch(installation):
            apps[(app, installation)] = {"id": app, "name": name or app,
                                          "installation": installation}
    return {"ok": True, "apps": sorted(apps.values(), key=lambda row: (row["name"].casefold(), row["installation"]))}


def review(run, app, installation):
    if not isinstance(app, str) or not APP_ID.fullmatch(app) or not isinstance(installation, str) or not INSTALLATION.fullmatch(installation):
        return {"ok": False, "problem": "invalid"}
    installed = inventory(run)
    if not installed["ok"]:
        return installed
    selected = next((row for row in installed["apps"] if row["id"] == app and row["installation"] == installation), None)
    if not selected:
        return {"ok": False, "problem": "missing"}
    scope = "--" + installation if installation in ("user", "system") else "--installation=" + installation
    text = run("flatpak", "info", scope, "--show-permissions", app)
    if text is None or len(text) > 262144:
        return {"ok": False, "problem": "unavailable"}
    parser = configparser.ConfigParser(interpolation=None, strict=True)
    try:
        parser.read_string(text)
        if not parser.has_section("Context"):
            raise ValueError("Missing effective context")
    except (configparser.Error, ValueError):
        return {"ok": False, "problem": "unavailable"}

    def values(key):
        return [value for value in parser.get("Context", key, fallback="").split(";") if value]

    sockets = values("sockets")
    result = dict(selected, ok=True, network="network" in values("shared"),
                  filesystems=values("filesystems"), devices=values("devices"),
                  audio="pulseaudio" in sockets, legacyDisplay="x11" in sockets or "fallback-x11" in sockets,
                  sessionBus="session-bus" in sockets)
    result["folderGrants"] = [grant for value in result["filesystems"] if (grant := filesystem(value))]
    # Include unpresented fields too: changing access while the sheet is open
    # invalidates its review, even when the visible network switch is unchanged.
    result["token"] = hashlib.sha256((app + "\0" + installation + "\0" + text).encode()).hexdigest()
    return result


def set_network(run, app, installation, expected, allowed):
    return set_switch(run, app, installation, expected, "network", allowed)


def set_switch(run, app, installation, expected, kind, allowed):
    if kind not in ("network", "audio") or type(allowed) is not bool or not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
        return {"ok": False, "problem": "invalid"}
    before = review(run, app, installation)
    if not before["ok"]:
        return before
    if before["token"] != expected:
        return {"ok": False, "problem": "changed"}
    if before[kind] == allowed:
        return dict(before, restartRequired=False)
    # User overrides affect this account for both system and user installations.
    # Do not reset overrides: file grants, environment and other choices remain.
    option = ("--share=network" if allowed else "--unshare=network") if kind == "network" else (
        "--socket=pulseaudio" if allowed else "--nosocket=pulseaudio")
    if run("flatpak", "override", "--user", option, app) is None:
        return {"ok": False, "problem": "write"}
    after = review(run, app, installation)
    if not after["ok"] or after[kind] != allowed:
        return {"ok": False, "problem": "unconfirmed"}
    return dict(after, restartRequired=True)


def set_folder(run, app, installation, expected, path, mode):
    grant = filesystem(path)
    if (grant is None or grant["path"] != path or mode not in ("ro", "rw", "off")
            or not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected)):
        return {"ok": False, "problem": "invalid"}
    before = review(run, app, installation)
    if not before["ok"]:
        return before
    if before["token"] != expected:
        return {"ok": False, "problem": "changed"}
    existing = next((row for row in before["folderGrants"] if row["path"] == path), None)
    # New grants come from the folder picker. Broad symbolic grants can only be
    # adjusted if they were already present in the reviewed configuration.
    if existing is None and (mode == "off" or not path.startswith("/")):
        return {"ok": False, "problem": "invalid"}
    if existing and existing["mode"] == mode:
        return dict(before, restartRequired=False)
    option = "--nofilesystem=" + path if mode == "off" else "--filesystem=" + path + ":" + mode
    if run("flatpak", "override", "--user", option, app) is None:
        return {"ok": False, "problem": "write"}
    after = review(run, app, installation)
    if not after["ok"]:
        return {"ok": False, "problem": "unconfirmed"}
    actual = next((row["mode"] for row in after["folderGrants"] if row["path"] == path), "off")
    if actual != mode:
        return {"ok": False, "problem": "unconfirmed"}
    return dict(after, restartRequired=True)


def dispatch(run, args):
    if not args:
        return inventory(run)
    if len(args) == 3 and args[0] == "review":
        return review(run, args[1], args[2])
    if len(args) == 5 and args[0] in ("network", "audio") and args[4] in ("on", "off"):
        return set_switch(run, args[1], args[2], args[3], args[0], args[4] == "on")
    if len(args) == 6 and args[0] == "folder" and re.fullmatch(r"(?:[0-9a-f]{2}){1,4096}", args[4]):
        try:
            path = bytes.fromhex(args[4]).decode("utf-8")
        except ValueError:
            return {"ok": False, "problem": "invalid"}
        return set_folder(run, args[1], args[2], args[3], path, args[5])
    return {"ok": False, "problem": "invalid"}
