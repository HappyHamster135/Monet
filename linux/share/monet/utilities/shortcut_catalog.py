"""Bulk shortcut discovery and conflict-safe edits of existing desktop actions."""
import json
import sys
import dbus
from PySide6.QtGui import QKeySequence
from actions import tr
from wheel_shortcuts import registry, validate_sequence


def sequences(keys):
    return [QKeySequence(*(int(code) for code in row[0])) for row in keys if row and any(row[0])]


def packed(values):
    return dbus.Array([dbus.Struct((dbus.Array([value[i].toCombined() for i in range(value.count())]
        + [0]*(4-value.count()),signature='i'),),signature='ai') for value in values if not value.isEmpty()],signature='(ai)')


def key_set(keys):
    # Newer KGlobalAccel versions return a QSet, so alternative keys have no
    # stable order. Compare the chords, including meaningful sequence steps.
    return {tuple(int(code) for code in row[0] if code) for row in keys if row and any(row[0])}


def conflict_message(api, wanted):
    details=api.actionList(wanted,timeout=2)
    if len(details)>=4:
        return tr('That shortcut is already in use by “{action}” ({app}). Choose another shortcut.').format(action=str(details[3] or details[1]),app=str(details[2] or details[0]))
    return tr('That shortcut is already in use. Choose another.')


def list_actions():
    bus=dbus.SessionBus();api=registry();rows=[]
    for path in api.allComponents(timeout=2):
        component=dbus.Interface(bus.get_object('org.kde.kglobalaccel',path),'org.kde.kglobalaccel.Component')
        try:infos=component.allShortcutInfos(timeout=2,signature='')
        except dbus.DBusException:continue
        for info in infos:
            if str(info[4])!='default':continue
            name,title,app,app_title=map(str,info[:4])
            if app.startswith(('org.monet.Notch','org.monet.Wheel.')):continue
            values=[QKeySequence(int(code)).toString(QKeySequence.PortableText) for code in info[6] if code]
            rows.append({'id':app+'\x1f'+name,'title':title or name,'app':app_title or app,
                         'details':[app,name,app_title,title],'keys':values,'kind':'desktop'})
    return sorted(rows,key=lambda row:(row['app'].casefold(),row['title'].casefold()))


def current(details):return sequences(registry().shortcutKeys(details,timeout=2))
def defaults(details):return sequences(registry().defaultShortcutKeys(details,timeout=2))


def assign(details, values):
    api=registry();previous=api.shortcutKeys(details,timeout=2)
    for sequence in values:validate_sequence(sequence)
    wanted=packed(values)
    if len(set(value.toString() for value in values if not value.isEmpty()))!=len(wanted):
        raise ValueError(tr('Each keyboard shortcut must be different.'))
    for key in wanted:
        owner=api.actionList(key,timeout=2)
        owned=key in previous and owner[:2]==details[:2]
        if not owned and (owner and owner[:2]!=details[:2] or not api.globalShortcutAvailable(key,details[0],timeout=2)):
            raise ValueError(conflict_message(api,key))
    try:
        api.setForeignShortcutKeys(details,wanted,timeout=2)
        if key_set(api.shortcutKeys(details,timeout=2))!=key_set(wanted):
            raise ValueError(tr('The desktop did not accept this shortcut.'))
    except (ValueError,dbus.DBusException):
        api.setForeignShortcutKeys(details,previous,timeout=2)
        raise


if __name__=='__main__':
    try:print(json.dumps({'ok':True,'actions':list_actions()}))
    except dbus.DBusException:print(json.dumps({'ok':False,'problem':tr('Shortcut service unavailable. Try refreshing.')}));sys.exit(1)
