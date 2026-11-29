"""Keyboard shortcuts that can open a named wheel while Utilities is closed."""
from pathlib import Path
import re

import dbus
from PySide6.QtCore import QKeyCombination, QIODevice, QSaveFile, QStandardPaths, Qt
from PySide6.QtGui import QKeySequence

from actions import tr


def launcher(ident):
    if not re.fullmatch("[0-9a-f]{32}", ident):
        raise ValueError("Invalid wheel ID")
    data = Path(QStandardPaths.writableLocation(QStandardPaths.GenericDataLocation))
    return data / "kglobalaccel" / f"org.monet.Wheel.{ident}.desktop"


def registry():
    obj = dbus.SessionBus().get_object("org.kde.kglobalaccel", "/kglobalaccel")
    return dbus.Interface(obj, "org.kde.KGlobalAccel")


def action(path, name):
    return [path.name, "_launch", tr("Open wheel “%1”").replace("%1", name), tr("Open wheel")]


def write_launcher(path, ident, name, helpers):
    from gi.repository import GLib
    # Desktop Entry Exec and string values have separate escaping rules.
    program = str(helpers / "monet-utilities").replace("%", "%%")
    quoted = re.sub(r'(["`$\\])', lambda match: "\\" + match[0], program)
    entry = GLib.KeyFile()
    for key, value in (("Type", "Application"), ("Name", action(path, name)[2]),
                       ("Icon", "view-more"), ("Exec", f'"{quoted}" wheel {ident}'), ("StartupNotify", "true")):
        entry.set_string("Desktop Entry", key, value)
    data = entry.to_data()[0].encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    output = QSaveFile(str(path))
    if not output.open(QIODevice.WriteOnly) or output.write(data) != len(data) or not output.commit():
        raise OSError(output.errorString())


def activation_modifiers(ident):
    """Read the modifiers of the final chord, including user-rebound shortcuts."""
    component = launcher(ident).name if ident else "org.monet.FavoritesWheel.desktop"
    try:
        obj = dbus.SessionBus().get_object("org.kde.kglobalaccel", "/kglobalaccel", introspect=False)
        keys = obj.shortcutKeys([component, "_launch", "", ""], dbus_interface="org.kde.KGlobalAccel", timeout=.25)
        result = []
        for sequence, in keys:
            last = next((int(key) for key in reversed(sequence) if key), 0)
            if last:
                modifiers = QKeyCombination.fromCombined(last).keyboardModifiers()
                result.append(modifiers & (Qt.ShiftModifier | Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier))
        return result
    except dbus.DBusException:
        return []


def current(ident, name):
    path = launcher(ident)
    if path.is_file():
        keys = registry().shortcutKeys(action(path, name), timeout=2)
        if keys and keys[0][0]:
            return QKeySequence(*(int(key) for key in keys[0][0]))
    return QKeySequence()


def remove(ident, *, pointer=True):
    from pointer_shortcuts import assign as assign_pointer
    if pointer: assign_pointer(ident, None)
    path = launcher(ident)
    if path.exists():
        registry().unregister(path.name, "_launch", timeout=2)
        path.unlink(missing_ok=True)


def rename(ident, name, helpers):
    path = launcher(ident)
    if path.exists():
        write_launcher(path, ident, name, helpers)
        registry().doRegister(action(path, name), timeout=2)


def validate_sequence(sequence):
    if sequence.isEmpty():return
    chord=sequence[0]
    if sequence.count()!=1 or chord.key() in (Qt.Key_Shift,Qt.Key_Control,Qt.Key_Alt,Qt.Key_Meta,Qt.Key_AltGr,Qt.Key_unknown,0):
        raise ValueError(tr('Add a key after the modifiers, or use the Mouse shortcut field.'))
    if chord.key()<Qt.Key_Escape and not chord.keyboardModifiers() & (Qt.ControlModifier|Qt.AltModifier|Qt.MetaModifier):
        raise ValueError(tr('Include Ctrl, Alt or Super with a typing key.'))


def assign(ident, name, helpers, sequence):
    if sequence.isEmpty():
        remove(ident, pointer=False)
        return
    validate_sequence(sequence)
    path = launcher(ident)
    api = registry()
    details = action(path, name)
    # KGlobalAccel returns each sequence as four key codes padded with zero.
    codes = [sequence[i].toCombined() for i in range(sequence.count())]
    keys = dbus.Array(codes + [0] * (4 - len(codes)), signature="i")
    wanted = dbus.Struct((keys,), signature="ai")
    previous = api.shortcutKeys(details, timeout=2)
    existed = path.is_file()
    if existed and wanted in previous and api.actionList(wanted, timeout=2)[:2] == details[:2]:
        return
    if wanted not in previous and not api.globalShortcutAvailable(wanted, path.name, timeout=2):
        from shortcut_catalog import conflict_message
        raise ValueError(conflict_message(api,wanted))
    write_launcher(path, ident, name, helpers)
    api.doRegister(details, timeout=2)
    # NoAutoloading | SetPresent. The daemon owns the binding across sessions.
    actual = api.setShortcutKeys(details, dbus.Array([wanted], signature="(ai)"), dbus.UInt32(6), timeout=2)
    if not actual or api.actionList(wanted, timeout=2)[:2] != details[:2]:
        if existed:
            api.setShortcutKeys(details, previous, dbus.UInt32(6), timeout=2)
        else:
            remove(ident, pointer=False)
        raise ValueError(tr("The desktop couldn’t assign that shortcut. Choose another."))
