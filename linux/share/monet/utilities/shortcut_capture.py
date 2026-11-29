"""A compact, accessible shortcut recorder with explicit capture and cancellation."""
from PySide6.QtCore import Qt, Signal, QTimer, QRectF, QElapsedTimer
from PySide6.QtCore import QKeyCombination
from PySide6.QtGui import QKeySequence, QPainter, QColor, QPalette, QPen
from PySide6.QtWidgets import QPushButton, QStyle, QStyleOptionButton
import dbus
from actions import tr
import pointer_shortcuts as pointer
from wheel_shortcuts import registry


class ShortcutCapture(QPushButton):
    changed = Signal()
    captureChanged = Signal(bool)

    def __init__(self, mouse=False, parent=None):
        super().__init__(parent)
        self.mouse = mouse
        self.binding = None if mouse else QKeySequence()
        self.recording = False
        self.captured_releases = set()
        self.settle = QElapsedTimer()
        self.inhibited = False
        self.setProperty('shortcut', True)
        self.setMinimumHeight(42)
        self.setMinimumWidth(0)
        self.setAccessibleName(tr('Mouse shortcut' if mouse else 'Keyboard shortcut'))
        self.clicked.connect(self.begin)
        self.timeout = QTimer(self, singleShot=True, interval=15000)
        self.timeout.timeout.connect(self.cancel)
        self.refresh()

    def setText(self, text):
        super().setText(text)
        label = tr('Mouse shortcut' if self.mouse else 'Keyboard shortcut')
        self.setAccessibleName(f'{label}: {text}')

    def paintEvent(self, event):
        # The whole row is a hit target; the saved shortcut reads as small keycaps.
        option = QStyleOptionButton(); self.initStyleOption(option)
        text = option.text; option.text = ''
        painter = QPainter(self); painter.setRenderHint(QPainter.Antialiasing)
        self.style().drawControl(QStyle.CE_PushButton, option, painter, self)
        tokens = text.split(' + ')
        saved = bool(self.binding) if self.mouse else not self.binding.isEmpty()
        metrics = painter.fontMetrics(); sizes = [metrics.horizontalAdvance(t)+16 for t in tokens]
        total = sum(sizes) + 5 * (len(tokens)-1)
        ink = self.palette().color(QPalette.ButtonText)
        if self.recording or not saved or total > self.width()-24:
            # Keep instructions in readable button ink; the border marks capture.
            painter.setPen(ink)
            painter.drawText(self.rect().adjusted(12,0,-12,0), Qt.AlignCenter,
                             metrics.elidedText(text,Qt.ElideRight,self.width()-24))
            return
        x = (self.width()-total)/2; h = metrics.height()+8
        fill = QColor(ink); fill.setAlpha(14)
        edge = QColor(ink); edge.setAlpha(28)
        for token, width in zip(tokens,sizes):
            rect = QRectF(x,(self.height()-h)/2,width,h)
            painter.setPen(QPen(edge,1));painter.setBrush(fill);painter.drawRoundedRect(rect,5,5)
            painter.setPen(ink);painter.drawText(rect,Qt.AlignCenter,token)
            x += width+5

    def setBinding(self, binding):
        self.cancel()
        self.binding = binding
        self.refresh()

    def refresh(self):
        if self.recording: return
        self.setText(pointer.label(self.binding) if self.mouse else
            (self.binding.toString(QKeySequence.NativeText).replace('Meta', 'Super').replace('+', ' + ') or tr('Add keyboard shortcut')))

    def begin(self):
        if self.recording: return
        try:
            registry().blockGlobalShortcuts(True, timeout=1)
            self.inhibited = True
            try: pointer.capture(True)
            except dbus.DBusException: pass
        except dbus.DBusException:
            # Do not capture without inhibition: a recorded shortcut could close this window.
            self.setText(tr('Shortcut service unavailable'))
            return
        self.recording = True
        self.setProperty('recording', True)
        self.style().unpolish(self); self.style().polish(self)
        self.setText(tr('Press a mouse button or scroll…' if self.mouse else 'Press your shortcut…'))
        self.setFocus(Qt.OtherFocusReason)
        self.timeout.start()
        self.captureChanged.emit(True)

    def cancel(self):
        self.timeout.stop()
        if self.inhibited:
            try: pointer.capture(False)
            except dbus.DBusException: pass
            try: registry().blockGlobalShortcuts(False, timeout=1)
            except dbus.DBusException: pass
            self.inhibited = False
        was = self.recording
        self.recording = False
        self.setProperty('recording', False)
        self.style().unpolish(self); self.style().polish(self)
        self.refresh()
        if was: self.captureChanged.emit(False)

    def acceptBinding(self, binding):
        if self.recording and self.mouse and binding and binding['kind']=='wheel':self.settle.start()
        self.binding = binding
        self.cancel()
        self.changed.emit()

    def clear(self): self.acceptBinding(None if self.mouse else QKeySequence())

    def keyPressEvent(self, event):
        if not self.recording:
            return super().keyPressEvent(event)
        event.accept()
        if event.isAutoRepeat(): return
        key = event.key()
        self.captured_releases.add(key)
        if key == Qt.Key_Escape: self.cancel(); return
        if key in (Qt.Key_Shift, Qt.Key_Control, Qt.Key_Alt, Qt.Key_Meta, Qt.Key_AltGr): return
        if self.mouse: return
        if key in (Qt.Key_Backspace, Qt.Key_Delete) and event.modifiers() == Qt.NoModifier:
            self.clear(); return
        modifiers = event.modifiers() & pointer.MODIFIERS
        if key < Qt.Key_Escape and not modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier):
            self.setText(tr('Include Ctrl, Alt or Super')); return
        self.acceptBinding(QKeySequence(QKeyCombination(modifiers, Qt.Key(key))))

    def keyReleaseEvent(self, event):
        # A captured Space must not click again after acceptBinding stops
        # recording. Ordinary Space still activates the focused button.
        if self.recording or event.key() in self.captured_releases:
            if not event.isAutoRepeat(): self.captured_releases.discard(event.key())
            event.accept()
            return
        super().keyReleaseEvent(event)

    def mousePressEvent(self, event):
        if self.recording and self.mouse:
            event.accept()
            button = event.button().value
            if button in pointer.BUTTONS:
                self.acceptBinding({'kind':'button', 'value':button, 'modifiers':(event.modifiers() & pointer.MODIFIERS).value})
            return
        if self.recording: self.cancel(); event.accept(); return
        super().mousePressEvent(event)

    def wheelEvent(self, event):
        if not self.recording and self.settle.isValid() and self.settle.elapsed()<500:
            self.settle.restart();event.accept();return
        if not self.recording or not self.mouse:
            event.ignore(); return
        event.accept()
        delta = event.angleDelta()
        if delta.isNull(): return
        modifiers = (event.modifiers() & pointer.MODIFIERS).value
        if not modifiers:
            self.setText(tr('Hold a modifier while scrolling…')); return
        if abs(delta.y()) >= abs(delta.x()): value = 'up' if delta.y() > 0 else 'down'
        else: value = 'left' if delta.x() > 0 else 'right'
        # Qt's delta includes natural scrolling, as does the compositor event.
        self.acceptBinding({'kind':'wheel', 'value':value, 'modifiers':modifiers})

    def focusOutEvent(self, event):
        self.captured_releases.clear()
        self.cancel(); super().focusOutEvent(event)

    def hideEvent(self, event):
        self.captured_releases.clear()
        self.cancel(); super().hideEvent(event)
