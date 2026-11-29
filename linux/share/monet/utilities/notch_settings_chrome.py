"""Widget counterpart of MonetWindow: shared glass, painted controls and outline.

The tools keep their native widget editors. Their frame uses Settings' artwork,
WindowGlass colors/preferences and the same compositor blur helper.
"""
from functools import lru_cache
from importlib.machinery import SourceFileLoader
import importlib.util
from pathlib import Path

from PySide6.QtCore import QEvent, QFileSystemWatcher, QRectF, QStandardPaths, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap, QRegion
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QToolButton, QWidget
from notch_settings_style import asset


@lru_cache(maxsize=1)
def window_helpers(helpers):
    loader=SourceFileLoader('notch_window_helpers',str(Path(helpers)/'monet-games'))
    module=importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name,loader))
    loader.exec_module(module)
    return module


class SettingsSurface(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.setObjectName('settingsSurface')
        self.dark=False;self.blurred=False;self.glazed=False
        self.brush=QPixmap(str(asset('textures/brush.png')))
        self.config=Path(QStandardPaths.writableLocation(QStandardPaths.GenericConfigLocation))/'monet'
        self.watcher=QFileSystemWatcher(self)
        self.watcher.directoryChanged.connect(self.refresh_glass)
        self.refresh_glass()

    def refresh_glass(self):
        for path in (self.config.parent,self.config):
            if path.is_dir() and str(path) not in self.watcher.directories():self.watcher.addPath(str(path))
        self.glass_level=next((name for name in ('off','matte','frosted') if (self.config/('glass-'+name)).exists()),'clear')
        self.update()

    def set_dark(self,dark):
        self.dark=dark;self.update()
        for button in self.window().findChildren(FrameButton):button.update()

    @property
    def radius(self):
        return 0 if self.window().isMaximized() or self.window().isFullScreen() else 14

    def update_outline(self):
        handle=self.window().windowHandle()
        if handle:
            handle.setProperty('frameRadius',self.radius)
            path=QPainterPath();path.addRoundedRect(QRectF(self.window().rect()),self.radius,self.radius)
            handle.setMask(QRegion(path.toFillPolygon().toPolygon()))
        self.update()

    def showEvent(self,event):
        super().showEvent(event);self.update_outline()
        if not self.glazed and QApplication.platformName() in ('wayland','xcb'):
            self.glazed=True
            try:
                handle=self.window().windowHandle()
                # Monet's shared helper normally repaints a QQuickWindow.
                # This native QWindow delegates repainting to its owning widget.
                if not hasattr(handle,'update'):handle.update=self.window().update
                window_helpers(str(self.window().owner.helpers)).glaze(handle,self)
            except (OSError,ImportError,AttributeError):pass  # Solid paper is Settings' fallback too.

    def setContextProperty(self,name,value):
        # Adapter for the shared Monet window helper, which normally serves QML.
        if name=='blurBehind':self.blurred=bool(value);self.update()

    def paintEvent(self,event):
        painter=QPainter(self);painter.setRenderHint(QPainter.Antialiasing)
        path=QPainterPath();path.addRoundedRect(QRectF(self.rect()),self.radius,self.radius)
        painter.setClipPath(path)
        paper=QColor('#1E1D1B' if self.dark else '#ECE9E3')
        wash=1 if not self.blurred or self.glass_level=='off' else {'matte':.8,'frosted':.56,'clear':.42}[self.glass_level]
        paper.setAlphaF(wash);painter.fillPath(path,paper)
        if not self.brush.isNull():
            painter.setOpacity(.05 if self.dark else .07)
            painter.drawTiledPixmap(self.rect().adjusted(14,40,-14,-14),self.brush)
        painter.end()


class FrameButton(QToolButton):
    """The exact 26px brushed signs used by Settings and Store, with a fallback."""
    def __init__(self,kind,parent=None):
        super().__init__(parent)
        self.kind=kind;self.renderers={}
        self.setFixedSize(40,32);self.setFocusPolicy(Qt.StrongFocus)
        self.setAutoRaise(True)

    def event(self,event):
        if event.type() in (QEvent.Enter,QEvent.Leave,QEvent.WindowActivate,QEvent.WindowDeactivate):self.update()
        return super().event(event)

    def paintEvent(self,event):
        window=self.window();dark=getattr(getattr(window,'surface',None),'dark',False)
        kind='restore' if self.kind=='maximize' and window.isMaximized() else self.kind
        state='pressed' if self.isDown() else 'hover' if self.underMouse() or self.hasFocus() else 'active' if window.isActiveWindow() else 'inactive'
        name=('MonetSmoke' if dark else 'Monet')+'-'+kind+'-'+state+'.svg'
        if name not in self.renderers:self.renderers[name]=QSvgRenderer(str(asset('window-buttons/'+name)))
        painter=QPainter(self);painter.setRenderHint(QPainter.Antialiasing)
        ink=QColor('#F1EEE8' if dark else '#1C1B19')
        if self.hasFocus():
            painter.setPen(QPen(ink,1));painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(QRectF(self.rect()).adjusted(.5,.5,-.5,-.5),9,9)
        art=self.renderers[name]
        if art.isValid():art.render(painter,QRectF((self.width()-26)/2,(self.height()-26)/2,26,26))
        else:
            painter.setPen(ink)
            painter.drawText(self.rect(),Qt.AlignCenter,{'minimize':'−','maximize':'□','restore':'❐','close':'×'}[kind])
        painter.end()
