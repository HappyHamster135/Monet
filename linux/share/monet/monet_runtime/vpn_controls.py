"""NetworkManager VPN controls; credentials stay with the desktop secret agent."""
import os
from pathlib import Path
import pwd
import re

from .control_jobs import Problem, command, unhex

UUID = re.compile(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")


def fields(line):
    result, field, escaped = [], "", False
    for char in line:
        if escaped:
            field += char
            escaped = False
        elif char == "\\":
            escaped = True
        elif char == ":":
            result.append(field)
            field = ""
        else:
            field += char
    return result + [field]


def inventory(run=command):
    text = run("nmcli", "-t", "-f", "UUID,TYPE,NAME,ACTIVE", "connection", "show")
    profiles = []
    for line in text.splitlines():
        row = fields(line)
        if len(row) == 4 and UUID.fullmatch(row[0]) and row[1] in ("vpn", "wireguard"):
            profiles.append(dict(id=row[0], kind=row[1], name=row[2], connected=row[3] == "yes"))
    return {"ok": True, "profiles": profiles}


def toggle(identifier, connect, run=command):
    if not UUID.fullmatch(identifier):
        raise Problem("Select a saved VPN.")
    selected = next((row for row in inventory(run)["profiles"] if row["id"] == identifier), None)
    if not selected:
        raise Problem("This VPN no longer exists. Refresh the list.")
    if selected["connected"] != connect:
        run("nmcli", "--wait", "45", "connection", "up" if connect else "down", "uuid", identifier, timeout=50)
    state = inventory(run)
    current = next((row for row in state["profiles"] if row["id"] == identifier), None)
    if not current or current["connected"] != connect:
        raise Problem("The connection change could not be confirmed. Refresh to check its current state.")
    return dict(state, message="Connected." if connect else "Disconnected.")


def save_profile(path, kind):
    """Parse offline, then publish with autoconnect blocked from the first instant."""
    import gi
    gi.require_version("NM", "1.0")
    from gi.repository import Gio, GLib, NM
    try:
        if kind == "wireguard":
            connection = NM.conn_wireguard_import(str(path))
        else:
            info = next((item for item in NM.VpnPluginInfo.list_load() if item.get_service() == "org.freedesktop.NetworkManager.openvpn"), None)
            if info is None:
                raise Problem("The OpenVPN plugin is not installed.")
            connection = info.load_editor_plugin().import_(str(path))
        setting = connection.get_setting_connection()
        setting.set_property("autoconnect", False)
        setting.set_property("permissions", [])
        setting.add_permission("user", pwd.getpwuid(os.getuid()).pw_name, None)
        connection.normalize(None)
        connection.verify()
        flags = NM.SettingsAddConnection2Flags.TO_DISK | NM.SettingsAddConnection2Flags.BLOCK_AUTOCONNECT
        parameters = GLib.Variant.new_tuple(connection.to_dbus(NM.ConnectionSerializationFlags.ALL),
                                            GLib.Variant("u", int(flags)), GLib.Variant("a{sv}", {}))
        bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        bus.call_sync("org.freedesktop.NetworkManager", "/org/freedesktop/NetworkManager/Settings",
                      "org.freedesktop.NetworkManager.Settings", "AddConnection2", parameters,
                      GLib.VariantType.new("(oa{sv})"), Gio.DBusCallFlags.ALLOW_INTERACTIVE_AUTHORIZATION, 25000, None)
        return connection.get_uuid()
    except GLib.Error:
        # Parsers may include a config line in the error. Do not echo private
        # keys or provider credentials into the UI or a diagnostic log.
        raise Problem("The VPN profile could not be imported. Check its format, required plugin and your permission to add connections.") from None


def import_profile(path, kind, run=command):
    path = Path(path).resolve(strict=True)
    if kind not in ("openvpn", "wireguard") or not path.is_file() or path.stat().st_size > 2 * 1024 * 1024:
        raise Problem("Choose an OpenVPN (.ovpn) or WireGuard (.conf) profile smaller than 2 MB.")
    identifier = save_profile(path, kind)
    after = inventory(run)
    added = next((row for row in after["profiles"] if row["id"] == identifier), None)
    if not added:
        raise Problem("Import could not be confirmed. Refresh the list before importing again.")
    return dict(after, message="Imported. Select Connect when you are ready.")


def dispatch(args):
    try:
        if not args:
            return inventory()
        if len(args) == 2 and args[0] in ("connect", "disconnect"):
            return toggle(args[1], args[0] == "connect")
        if len(args) == 3 and args[0] == "import":
            return import_profile(unhex(args[2]), args[1])
        raise Problem("Unknown VPN action.")
    except (Problem, OSError, ValueError, ImportError) as exc:
        return {"ok": False, "message": str(exc)[:600]}
