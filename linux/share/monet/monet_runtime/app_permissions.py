"""Review effective Flatpak access and change one account-level permission.

Native applications are not represented as sandboxed. Commands use verified
installed identities, never shell strings. An edit requires the reviewed state
to remain current, and is read back before success is reported.
"""
import configparser
import hashlib
import re

APP_ID = re.compile(r"[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+){2,}")
INSTALLATION = re.compile(r"[A-Za-z0-9_-]{1,64}")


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
    # Include unpresented fields too: changing access while the sheet is open
    # invalidates its review, even when the visible network switch is unchanged.
    result["token"] = hashlib.sha256((app + "\0" + installation + "\0" + text).encode()).hexdigest()
    return result


def set_network(run, app, installation, expected, allowed):
    if type(allowed) is not bool or not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
        return {"ok": False, "problem": "invalid"}
    before = review(run, app, installation)
    if not before["ok"]:
        return before
    if before["token"] != expected:
        return {"ok": False, "problem": "changed"}
    if before["network"] == allowed:
        return dict(before, restartRequired=False)
    # User overrides affect this account for both system and user installations.
    # Do not reset overrides: file grants, environment and other choices remain.
    option = "--share=network" if allowed else "--unshare=network"
    if run("flatpak", "override", "--user", option, app) is None:
        return {"ok": False, "problem": "write"}
    after = review(run, app, installation)
    if not after["ok"] or after["network"] != allowed:
        return {"ok": False, "problem": "unconfirmed"}
    return dict(after, restartRequired=True)


def dispatch(run, args):
    if not args:
        return inventory(run)
    if len(args) == 3 and args[0] == "review":
        return review(run, args[1], args[2])
    if len(args) == 5 and args[0] == "network" and args[4] in ("on", "off"):
        return set_network(run, args[1], args[2], args[3], args[4] == "on")
    return {"ok": False, "problem": "invalid"}
