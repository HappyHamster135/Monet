"""Validated desktop mouse triggers, shared with the compositor input filter."""
import json
import re

import dbus
from PySide6.QtCore import QSettings, Qt
from PySide6.QtDBus import QDBusConnection, QDBusMessage
from actions import tr

MODIFIERS = Qt.ControlModifier | Qt.AltModifier | Qt.ShiftModifier | Qt.MetaModifier
BUTTONS = {4: 'Middle click', 8: 'Mouse 4', 16: 'Mouse 5', 32: 'Mouse 6', 64: 'Mouse 7',
           128: 'Mouse 8', 256: 'Mouse 9'}
DIRECTIONS = {'up': 'Wheel up', 'down': 'Wheel down', 'left': 'Wheel left', 'right': 'Wheel right'}


def valid_target(target):
    return target in ('radial', 'toggle') or bool(re.fullmatch('[0-9a-f]{32}', target))


def validate(value):
    if value is None: return None
    if not isinstance(value, dict) or set(value) != {'kind', 'value', 'modifiers'}:
        raise ValueError(tr('Choose a mouse button or a modified wheel gesture.'))
    modifiers = value['modifiers']
    if type(modifiers) is not int or modifiers & ~MODIFIERS.value:
        raise ValueError(tr('Invalid shortcut modifiers.'))
    if value['kind'] == 'button' and type(value['value']) is int and value['value'] in BUTTONS:
        return dict(value)
    if value['kind'] == 'wheel' and isinstance(value['value'], str) and value['value'] in DIRECTIONS and modifiers:
        return dict(value)
    raise ValueError(tr('Use a side button, middle click, or hold Ctrl, Shift, Alt or Super while scrolling.'))


def label(value):
    if value is None: return tr('Add mouse shortcut')
    names = [name for mod, name in ((Qt.ControlModifier,'Ctrl'), (Qt.AltModifier,'Alt'),
             (Qt.ShiftModifier,'Shift'), (Qt.MetaModifier,'Super')) if value['modifiers'] & mod.value]
    names.append(tr(BUTTONS[value['value']] if value['kind'] == 'button' else DIRECTIONS[value['value']]))
    return ' + '.join(names)


def read():
    settings = QSettings('Monet', 'PointerShortcuts'); settings.sync()
    try: rows = json.loads(settings.value('bindings', '{}'))
    except (ValueError, TypeError): return {}
    if not isinstance(rows, dict): return {}
    result = {}
    for key, value in rows.items():
        try:
            if valid_target(key) and value is not None: result[key] = validate(value)
        except (ValueError, TypeError): pass
    return result


def current(target): return read().get(target)


def available():
    obj = dbus.SessionBus().get_object('org.kde.KWin', '/MonetPointerShortcuts', introspect=False)
    return bool(obj.available(dbus_interface='org.monet.PointerShortcuts', timeout=1))


def assign(target, value):
    if not valid_target(target): raise ValueError('Invalid shortcut target')
    value = validate(value)
    rows = read()
    if value:
        conflict = next((key for key,binding in rows.items() if key != target and binding == value), None)
        if conflict:
            title = {'radial':tr('Radial menu'),'toggle':tr('Open or close the notch')}.get(conflict)
            if not title:
                from wheel_profiles import profiles
                profile = profiles(QSettings('Monet','Utilities')).get(conflict)
                title = profile.name if profile else tr('another Monet menu')
            raise ValueError(tr('That mouse shortcut is already assigned to “{name}”.').format(name=title))
        if not available(): raise ValueError(tr('Mouse shortcuts are unavailable in this desktop session.'))
        rows[target] = value
    else: rows.pop(target, None)
    settings = QSettings('Monet', 'PointerShortcuts')
    settings.setValue('bindings', json.dumps(rows, sort_keys=True)); settings.sync()
    if settings.status() != QSettings.NoError: raise OSError(tr('Could not save the mouse shortcut.'))
    message = QDBusMessage.createSignal('/org/monet/PointerShortcuts', 'org.monet.PointerShortcuts', 'Changed')
    QDBusConnection.sessionBus().send(message)


def capture(enabled):
    obj = dbus.SessionBus().get_object('org.kde.KWin', '/MonetPointerShortcuts', introspect=False)
    obj.capture(enabled, dbus_interface='org.monet.PointerShortcuts', timeout=1)
