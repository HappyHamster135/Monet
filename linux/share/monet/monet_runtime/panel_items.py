"""Validated, per-widget taskbar editing through Plasma's live scripting API."""
import json
import re
from pathlib import Path

QUICK_FIELDS = {
    "tiles": ("order", "network,bluetooth,night,quiet"),
    "showBrightness": ("bool", True), "showKeyboard": ("bool", True),
    "showVolume": ("bool", True), "showLight": ("bool", True),
    "showBattery": ("bool", True),
}
SOUND_FIELDS = {
    "showPercent": ("bool", False), "scrollVolume": ("bool", True),
    "middleClickMute": ("bool", True), "showMicrophone": ("bool", True),
    "showApps": ("bool", True),
}
CONTROL_FIELDS = {"showLabel": ("bool", False)}
CATALOG = [
    ("quick", "Quick Settings", "monet-quick-symbolic", "Your choice of tiles, sliders and appearance controls"),
    ("sound", "Sound", "audio-volume-high", "Volume, output devices and the apps playing sound"),
    ("battery", "Battery", "battery", "Charge, remaining time and power mode"),
    ("wifi", "Network", "network-wireless", "Wi-Fi networks and wired connections"),
    ("bluetooth", "Bluetooth", "network-bluetooth", "Paired devices and Bluetooth controls"),
    ("brightness", "Brightness", "brightness-high", "Display and keyboard lighting"),
    ("nightlight", "Night Light", "weather-clear-night", "Screen warmth and Night Light"),
    ("quiet", "Do Not Disturb", "notifications-disabled", "Choose when notifications can interrupt you"),
    ("clock", "Clock", "clock", "The time, date and calendar"),
    ("menu", "Menu", "monet", "Find and open your apps"),
    ("games", "Games", "monet-games", "Your game library"),
    ("system", "System", "utilities-system-monitor", "Live system readings"),
    ("transfers", "Transfers", "folder-download", "Copies, downloads and extractions"),
]
REPLACEMENTS = {
    "org.kde.plasma.volume": "org.monet.sound",
    "org.kde.plasma.battery": "org.monet.battery",
    "org.kde.plasma.networkmanagement": "org.monet.wifi",
    "org.kde.plasma.bluetooth": "org.monet.bluetooth",
    "org.kde.plasma.brightness": "org.monet.brightness",
    "org.kde.plasma.nightcolorcontrol": "org.monet.nightlight",
}


def fields():
    result = {"org.monet.quick": QUICK_FIELDS, "org.monet.sound": SOUND_FIELDS}
    for name in ("battery", "wifi", "bluetooth", "brightness", "nightlight", "quiet"):
        result["org.monet." + name] = {"showLabel": ("bool", name == "battery")}
    return result


def command(args, bus, share, translate=lambda value: value):
    if not args or not re.fullmatch(r"[0-9]{1,10}", args[0]):
        return {"ok": False}
    action = args[1:] or ["list"]
    valid = action in (["list"], ["modernize"])
    if len(action) == 2:
        valid = (action[0] == "add" and action[1] in {"org.monet." + row[0] for row in CATALOG}
                 or action[0] in ("remove", "edit", "reset", "options") and re.fullmatch(r"[0-9]{1,10}", action[1]))
    if len(action) == 3:
        valid = action[0] == "move" and re.fullmatch(r"[0-9]{1,10}", action[1]) and action[2] in ("-1", "1")
    if len(action) == 4:
        valid = (action[0] == "set" and re.fullmatch(r"[0-9]{1,10}", action[1])
                 and action[2] in set(QUICK_FIELDS) | set(SOUND_FIELDS) | set(CONTROL_FIELDS)
                 and (valid_tiles(action[3]) if action[2] == "tiles" else action[3] in ("true", "false")))
    if len(action) == 4 and action[0] == "place":
        valid = (all(re.fullmatch(r"[0-9]{1,10}", value) for value in action[1:3])
                 and action[3] in ("before", "after"))
    if not valid:
        return {"ok": False}
    source = (Path(share) / "monet/panel-items.js").read_text()
    script = source.replace("PANEL_REQUEST", json.dumps({"id": int(args[0]), "action": action,
        "fields": fields(), "replacements": REPLACEMENTS,
        "catalog": [{"plugin": "org.monet." + name, "name": translate(name_text), "icon": icon,
                     "description": translate(description)} for name, name_text, icon, description in CATALOG]}))
    reply = bus("--user", "call", "org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell", "evaluateScript", "s", script)
    try:
        value = json.loads(reply[0])
        return value if isinstance(value, dict) and isinstance(value.get("ok"), bool) else {"ok": False}
    except (ValueError, TypeError, IndexError):
        return {"ok": False}


def valid_tiles(value):
    values = value.split(",") if value else []
    return len(values) == len(set(values)) and set(values) <= {"network", "bluetooth", "night", "quiet", "power", "awake", "microphone"}
