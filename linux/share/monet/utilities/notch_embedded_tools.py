"""Native tool controls parented to the Settings Quick widget, never a desktop popup."""
from PySide6.QtCore import QObject, QPoint, QRect, Qt, QTimer, Slot
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QFrame, QScrollArea, QVBoxLayout, QWidget
from actions import ACTIONS, DESKTOP_TOOLS, FULL_APPLICATIONS, preferences, tr

class PreviewWords(QObject):
    @staticmethod
    def fill(text, values):
        for i,value in reversed(list(enumerate(values,1))):
            if isinstance(value,float) and value.is_integer(): value=int(value)
            text=text.replace('%'+str(i),str(value))
        return text
    @Slot(str,result=str)
    @Slot(str,'QVariant',result=str)
    @Slot(str,'QVariant','QVariant',result=str)
    @Slot(str,'QVariant','QVariant','QVariant',result=str)
    @Slot(str,'QVariant','QVariant','QVariant','QVariant',result=str)
    def i18n(self,text,*values): return self.fill(tr(text),values)
    @Slot(str,str,result=str)
    @Slot(str,str,'QVariant',result=str)
    @Slot(str,str,'QVariant','QVariant',result=str)
    def i18nc(self,context,text,*values): return self.i18n(text,*values)
    @Slot(str,str,result=str)
    @Slot(str,str,'QVariant',result=str)
    @Slot(str,str,'QVariant','QVariant',result=str)
    def i18nd(self,domain,text,*values): return self.i18n(text,*values)
    @Slot(str,str,'QVariant',result=str)
    @Slot(str,str,'QVariant','QVariant',result=str)
    def i18np(self,one,many,count,*values):
        return self.fill(tr.__self__.ngettext(one,many,int(count)),(count,*values))

class EmbeddedTools(QObject):
    def __init__(self, view, owner):
        super().__init__(view)
        self.view,self.owner=view,owner
        self.area=None; self.key=''; self.token=''; self.pages={}

    def build(self):
        self.area=QWidget(self.view)
        self.area.setObjectName('embeddedNotchTool')
        palette=QPalette(self.area.palette())
        for role,color in ((QPalette.Window,'#17171b'),(QPalette.Base,'#202024'),(QPalette.Button,'#303035'),
                           (QPalette.WindowText,'#f5f5f7'),(QPalette.Text,'#f5f5f7'),(QPalette.ButtonText,'#f5f5f7'),
                           (QPalette.Highlight,'#526d95'),(QPalette.PlaceholderText,'#afb0ba'),(QPalette.HighlightedText,'#ffffff')):
            palette.setColor(role,QColor(color))
        self.area.setPalette(palette)
        from notch_style import style_surface
        style_surface(self.area)
        layout=QVBoxLayout(self.area); layout.setContentsMargins(0,0,0,0)
        self.scroll=QScrollArea(self.area); self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setWidgetResizable(True); self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        layout.addWidget(self.scroll)
        from inline_dialogs import InlineDialogs
        self.dialogs=InlineDialogs(self.scroll)
        self.area.hide()

    @Slot(str)
    def close(self, token):
        if token!=self.token:return
        self.token=''; self.key=''
        if self.area:
            self.dialogs.close(); self.area.hide()
            widget=self.scroll.takeWidget()
            if widget: widget.hide(); widget.setParent(self.area)

    @Slot(str,str,float,float,float,float,result=bool)
    def show(self,token,key,x,y,width,height):
        if key not in ACTIONS or key in DESKTOP_TOOLS or key in FULL_APPLICATIONS or key in preferences(self.owner.settings)[1]:return False
        if width<40 or height<24:return False
        if not self.area:self.build()
        if key!=self.key or token!=self.token:
            self.close(self.token)
            from tool_pages import create_tool_page, activate_tool_page
            if key not in self.pages:
                self.pages[key]=create_tool_page(key,self.owner,lambda:self.close(self.token))
            widget=self.pages[key]
            if not widget:return False
            widget.setAttribute(Qt.WA_StyledBackground,True);widget.setProperty('notchInline',True)
            self.scroll.setWidget(widget);self.dialogs.attach(widget)
            self.key,self.token=key,token
            widget.show(); QTimer.singleShot(0,widget,lambda:activate_tool_page(widget))
        # Bounds are in the Quick widget's coordinates, including popup reparenting
        # and scroll offsets. Being a QWidget child provides native clipping.
        self.area.setGeometry(round(x),round(y),round(width),round(height))
        self.area.show();self.area.raise_()
        return True
