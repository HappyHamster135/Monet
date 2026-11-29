"""Persistent desktop shortcuts for the floating radial menu and the notch."""
import json
from pathlib import Path
import re

import dbus
from PySide6.QtCore import QIODevice, QSaveFile, QStandardPaths, Qt, Signal
from PySide6.QtDBus import QDBusConnection, QDBusMessage
from PySide6.QtGui import QCursor, QKeySequence
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout
from actions import tr
from wheel_shortcuts import registry, validate_sequence

LAUNCHER = None
SHORTCUTS = {'radial': ('org.monet.NotchRadial.desktop', 'Radial menu'),
             'toggle': ('org.monet.NotchToggle.desktop', 'Open or close the notch')}


def details(key):
    filename, title = SHORTCUTS[key]
    return [filename, '_launch', tr(title), tr(title)]


def path_for(key):
    return Path(QStandardPaths.writableLocation(QStandardPaths.GenericDataLocation)) / 'kglobalaccel' / SHORTCUTS[key][0]


def current(key):
    keys = registry().shortcutKeys(details(key), timeout=2)
    return QKeySequence(*(int(code) for code in keys[0][0])) if keys and keys[0][0] else QKeySequence()


def write_launcher(key, helpers):
    from gi.repository import GLib
    program = str(LAUNCHER or helpers / 'monet-utilities').replace('%', '%%')
    quoted = re.sub(r'(["`$\\])', lambda match: '\\' + match[0], program)
    entry = GLib.KeyFile()
    command = 'radial' if key == 'radial' else f'notch-shortcut {key}'
    for name, value in (('Type', 'Application'), ('Name', tr(SHORTCUTS[key][1])), ('Icon', 'view-more'),
                        ('Exec', f'"{quoted}" {command}'), ('StartupNotify', 'false')):
        entry.set_string('Desktop Entry', name, value)
    data = entry.to_data()[0].encode()
    path = path_for(key); path.parent.mkdir(parents=True, exist_ok=True)
    file = QSaveFile(str(path))
    if not file.open(QIODevice.WriteOnly) or file.write(data) != len(data) or not file.commit():
        raise OSError(file.errorString())


def assign(key, helpers, sequence):
    api = registry(); action = details(key); path = path_for(key)
    previous = api.shortcutKeys(action, timeout=2)
    if sequence.isEmpty():
        if previous: api.unregister(action[0], action[1], timeout=2)
        path.unlink(missing_ok=True)
        return
    validate_sequence(sequence)
    chord = sequence[0]
    wanted = dbus.Struct((dbus.Array([chord.toCombined(), 0, 0, 0], signature='i'),), signature='ai')
    owned = wanted in previous and api.actionList(wanted, timeout=2)[:2] == action[:2]
    if not owned and not api.globalShortcutAvailable(wanted, action[0], timeout=2):
        from shortcut_catalog import conflict_message
        raise ValueError(conflict_message(api,wanted))
    old_file = path.read_bytes() if path.exists() else None
    try:
        write_launcher(key, helpers)
        api.doRegister(action, timeout=2)
        actual = api.setShortcutKeys(action, dbus.Array([wanted], signature='(ai)'), dbus.UInt32(6), timeout=2)
        if not actual or api.actionList(wanted, timeout=2)[:2] != action[:2]:
            raise ValueError(tr('The desktop could not assign that shortcut. Try another.'))
    except (OSError, ValueError, dbus.DBusException):
        try:
            if previous: api.setShortcutKeys(action, previous, dbus.UInt32(6), timeout=2)
            else: api.unregister(action[0], action[1], timeout=2)
        finally:
            if old_file is None: path.unlink(missing_ok=True)
            else: path.write_bytes(old_file)
        raise


def trigger(owner, key):
    """Open the floating radial menu, or toggle the notch on the pointer's display."""
    if key not in SHORTCUTS: return
    if key == 'radial':
        # Also honor bindings created by the earlier notch-only launcher.
        owner.wheel('radial')
        return
    try:
        shell = dbus.SessionBus().get_object('org.kde.plasmashell', '/PlasmaShell')
        script = '''print(JSON.stringify(panels().reduce((rows,p) => {
            var r = screenGeometry(p.screen);
            p.widgets("org.monet.notch").forEach(w => rows.push({id:String(w.id),x:r.x,y:r.y,w:r.width,h:r.height}));
            return rows;
        }, [])));'''
        rows = json.loads(str(shell.evaluateScript(script, dbus_interface='org.kde.PlasmaShell', timeout=2)))
        point = QCursor.pos()
        target = next((row for row in rows if row['x'] <= point.x() < row['x'] + row['w']
                       and row['y'] <= point.y() < row['y'] + row['h']), rows[0] if rows else None)
        if not target:
            owner.show_notch_settings('overview')
            return
        message = QDBusMessage.createSignal('/NotchShortcuts', 'org.monet.Utilities', 'NotchShortcut')
        message.setArguments([target['id'], key])
        QDBusConnection.sessionBus().send(message)
        owner.panelDismissed.emit()
    except (dbus.DBusException, ValueError, KeyError, TypeError):
        owner.issue(tr('Could not reach the notch. Open Notch & Tools and try again.'))


class ShortcutCard(QFrame):
    changed = Signal()
    def __init__(self, owner, key, *, title=None, reader=None, writer=None):
        super().__init__(); self.owner = owner; self.key = key; self.loaded = False
        self.reader = reader or (lambda: current(key))
        self.writer = writer or (lambda value: assign(key,owner.helpers,value))
        self.recorder = None; self.mouse_recorder = None
        self.setObjectName('settingsCard')
        box = QVBoxLayout(self); box.setContentsMargins(18,16,18,16); box.setSpacing(10)
        top = QHBoxLayout(); box.addLayout(top)
        title = QLabel(title or tr(SHORTCUTS[key][1])); title.setWordWrap(True)
        title.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        font = title.font(); font.setBold(True); title.setFont(font); top.addWidget(title,1)
        self.value = QPushButton(tr('Change')); self.value.setProperty('quiet',True)
        self.value.clicked.connect(self.edit); top.addWidget(self.value)
        self.summary = QLabel(); self.summary.setWordWrap(True); self.summary.setProperty('muted',True)
        self.summary.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred); box.addWidget(self.summary)
        self.editor = QFrame(); self.editor.hide()
        self.editor_box = QVBoxLayout(self.editor); self.editor_box.setContentsMargins(0,0,0,0); self.editor_box.setSpacing(10)
        box.addWidget(self.editor)
        self.message = QLabel(); self.message.setWordWrap(True); self.message.setProperty('muted',True)
        self.message.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred); box.addWidget(self.message)
        self.refresh()

    def refresh(self):
        if self.recorder is not None: return
        import pointer_shortcuts as pointer
        try:
            self.sequence = self.reader(); self.pointer = pointer.current(self.key); self.loaded = True
            keyboard = self.sequence.toString(QKeySequence.NativeText).replace('Meta','Super').replace('+',' + ')
            self.summary.setText('  ·  '.join(v for v in (keyboard, pointer.label(self.pointer) if self.pointer else '') if v)
                                 or tr('No shortcut assigned'))
            self.message.setText(tr('Global shortcut. Mouse bindings pause when a game captures the pointer or an app inhibits shortcuts.'))
        except dbus.DBusException:
            self.loaded = False; self.message.setText(tr('Shortcut service unavailable. Click Change to retry.'))

    def edit(self):
        if self.recorder is not None: return
        if not self.loaded:
            self.refresh()
            if not self.loaded: return
        from shortcut_capture import ShortcutCapture
        self.recorder = ShortcutCapture(parent=self.editor); self.recorder.setBinding(self.sequence)
        self.mouse_recorder = ShortcutCapture(mouse=True,parent=self.editor); self.mouse_recorder.setBinding(self.pointer)
        for title, recorder in ((tr('Keyboard'),self.recorder),(tr('Mouse'),self.mouse_recorder)):
            row = QHBoxLayout(); row.setSpacing(10); self.editor_box.addLayout(row)
            label = QLabel(title); label.setFixedWidth(max(64,self.fontMetrics().horizontalAdvance(tr('Keyboard'))+8)); row.addWidget(label)
            recorder.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed); row.addWidget(recorder,1)
            clear = QPushButton('×'); clear.setProperty('quiet',True); clear.setFixedWidth(36)
            clear.setAccessibleName(tr('Clear')+' '+title); clear.clicked.connect(recorder.clear); row.addWidget(clear)
        buttons = QHBoxLayout(); self.editor_box.addLayout(buttons)
        reset = QPushButton(tr('Reset')); reset.setProperty('quiet',True)
        reset.clicked.connect(lambda: (self.recorder.setBinding(QKeySequence('Ctrl+Shift+Space') if self.key=='radial' else QKeySequence()),self.mouse_recorder.setBinding(None)))
        buttons.addWidget(reset); buttons.addStretch()
        for label, callback in ((tr('Cancel'),self.cancel),(tr('Save'),self.save)):
            button=QPushButton(label);button.clicked.connect(callback);buttons.addWidget(button)
            if callback==self.save:button.setProperty('primary',True)
        self.summary.hide(); self.value.hide(); self.editor.show()
        self.message.setText(tr('Click a shortcut to record it. Esc cancels recording; Save applies your changes.'))

    def hideEvent(self,event):
        if self.recorder is not None:self.cancel()
        super().hideEvent(event)

    def cancel(self):
        for recorder in (self.recorder,self.mouse_recorder):
            if recorder: recorder.cancel()
        def clear_layout(layout):
            while layout.count():
                item=layout.takeAt(0)
                if item.layout(): clear_layout(item.layout()); item.layout().deleteLater()
                if item.widget(): item.widget().deleteLater()
        clear_layout(self.editor_box)
        self.recorder=None;self.mouse_recorder=None
        self.editor.hide();self.summary.show();self.value.show();self.refresh()

    def save(self):
        import pointer_shortcuts as pointer
        try:
            # Validate both before touching the existing keyboard shortcut.
            wanted=pointer.validate(self.mouse_recorder.binding)
            previous=pointer.current(self.key)
            if wanted != previous: pointer.assign(self.key,wanted)
            try: self.writer(self.recorder.binding)
            except (ValueError,OSError,dbus.DBusException):
                if wanted != previous: pointer.assign(self.key,previous)
                raise
        except (ValueError,OSError) as error:self.message.setText(str(error));return
        except dbus.DBusException:self.message.setText(tr('Could not save the shortcut. Your previous binding is kept.'));return
        self.cancel();self.message.setText(tr('Shortcuts saved.'));self.changed.emit()
