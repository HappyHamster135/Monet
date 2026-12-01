"""Owner-scoped bridge for live notch state, timers, and desktop edit sessions.

The desktop renders edits using its real page components. No screenshots or
polling of private content are needed; a short lease restores normal behavior.
"""
import json
import math
import time
import uuid
from PySide6.QtCore import QTimer
from PySide6.QtDBus import QDBusMessage, QDBusServiceWatcher, QDBusVirtualObject
from actions import notch_shortcuts

SERVICE = 'org.monet.Utilities'
PATH = '/NotchPreview'
SHELL = 'org.kde.plasmashell'
SETTINGS = 'org.monet.NotchSettings'
EDITABLE = dict(timerMinutes=(1,1440),focusSessions=(1,24),shortBreakMinutes=(1,1440),
                longBreakMinutes=(1,1440),longBreakEvery=(1,24),watchElapsed=(0,1e15))

class NotchLivePreview(QDBusVirtualObject):
    def __init__(self, bus, receiver):
        super().__init__(receiver)
        self.bus, self.receiver = bus, receiver
        self.session = None
        self.pages = {row['key'] for row in notch_shortcuts() if row['pageChoice']}
        self.timer = QTimer(self); self.timer.setInterval(500); self.timer.timeout.connect(self.expire)
        self.watcher = QDBusServiceWatcher('', bus, QDBusServiceWatcher.WatchForUnregistration, self)
        self.watcher.serviceUnregistered.connect(self.departed)

    def owner(self, name):
        return self.bus.interface().serviceOwner(name).value() or ''

    def emit_to(self, owner, signal, data):
        message = QDBusMessage.createTargetedSignal(owner, PATH, SERVICE, signal)
        message.setArguments([json.dumps(data)]); self.bus.send(message)

    def request(self, action, **data):
        s = self.session
        self.emit_to(s['shell'], 'PreviewRequest', dict(data,action=action,id=s['id'],widget=s['widget']))

    def stop(self):
        s = self.session
        if not s: return
        self.request('stop'); self.emit_to(s['owner'], 'PreviewEnded', {'id':s['id']})
        self.session = None; self.timer.stop(); self.watcher.setWatchedServices([])

    def departed(self, owner):
        if self.session and owner in (self.session['owner'], self.session['shell']): self.stop()

    def expire(self):
        if self.session and time.monotonic() > self.session['expires']: self.stop()

    def handle(self, data, sender):
        action = data.get('action')
        if action == 'start':
            shell, settings = self.owner(SHELL), self.owner(SETTINGS)
            if not sender or sender not in (shell, settings) or not shell: raise ValueError('owner')
            widget, key = data.get('widget'), data.get('key')
            mode = data.get('mode','')
            if mode not in ('','layout','pages','companion'): raise ValueError('mode')
            if type(widget) is not int or not 1 <= widget <= 2147483647 or key not in self.pages | {'sections'}: raise ValueError('page')
            self.stop()
            self.session = dict(id=uuid.uuid4().hex,owner=sender,shell=shell,widget=widget,mode=mode,expires=time.monotonic()+4)
            self.watcher.setWatchedServices([sender,shell]); self.timer.start(); self.request('connect',mode=mode,key=key)
            return dict(ok=True,id=self.session['id'])
        s = self.session
        if not s or data.get('id') != s['id']: return dict(ok=False)
        if action in ('state','ended','command'):
            if sender != s['shell']: raise ValueError('shell')
            if action == 'ended': self.stop(); return dict(ok=True)
            if action == 'command':
                # The desktop grip delegates a normal settings transaction to its owner.
                if s['mode'] != 'layout': raise ValueError('mode')
                width,height=data.get('width'),data.get('height')
                if type(width) is not int or type(height) is not int or not 340<=width<=640 or not 316<=height<=640: raise ValueError('size')
                self.emit_to(s['owner'],'PreviewCommand',dict(id=s['id'],command=f'size-{width}-{height}'))
                return dict(ok=True)
            if not isinstance(data.get('settings'),dict) or not isinstance(data.get('source'),str): raise ValueError('state')
            self.emit_to(s['owner'],'PreviewState',dict(id=s['id'],settings=data['settings'],source=data['source']))
            return dict(ok=True)
        if sender != s['owner']: raise ValueError('owner')
        if action == 'stop': self.stop(); return dict(ok=True)
        if action == 'keep':
            s['expires']=time.monotonic()+4
            self.emit_to(s['shell'],'PreviewKeep',{'id':s['id']})
            return dict(ok=True)
        if action == 'select':
            mode,key=data.get('mode'),data.get('key')
            if not s['mode'] or mode not in ('layout','pages','companion') or key not in self.pages | {'sections'}: raise ValueError('selection')
            s['mode']=mode; self.request('select',mode=mode,key=key)
            return dict(ok=True)
        if action == 'size':
            width,height=data.get('width'),data.get('height')
            if s['mode']!='layout' or type(width) is not int or type(height) is not int or not 340<=width<=640 or not 316<=height<=640: raise ValueError('size')
            self.request('size',width=width,height=height)
            return dict(ok=True)
        if action == 'timer':
            if data.get('operation') not in ('start','pause','resume','cancel','dismiss'): raise ValueError('operation')
            self.request('timer',operation=data['operation'],focus=data.get('focus') is True)
            return dict(ok=True)
        if action == 'edit':
            key,value=data.get('key'),data.get('value')
            if key == 'watchStart':
                if not isinstance(value,str) or (value and (not value.isascii() or not value.isdigit() or len(value)>16)): raise ValueError('value')
            elif key in EDITABLE:
                lo,hi=EDITABLE[key]
                if type(value) not in (int,float) or not math.isfinite(value) or not lo<=value<=hi: raise ValueError('value')
                if key!='watchElapsed' and value!=int(value): raise ValueError('value')
            else: raise ValueError('key')
            self.request('edit',key=key,value=value)
            return dict(ok=True)
        raise ValueError('action')

    def introspect(self, path):
        return ('<interface name="'+SERVICE+'"><method name="Preview"><arg type="s" direction="in"/>'
                '<arg type="s" direction="out"/></method>'+''.join('<signal name="'+name+'"><arg type="s"/></signal>'
                for name in ('PreviewRequest','PreviewState','PreviewEnded','PreviewKeep','PreviewCommand'))+'</interface>')

    def handleMessage(self, message, connection):
        if message.interface()!=SERVICE or message.member()!='Preview': return False
        try:
            if message.signature()!='s' or len(message.arguments()[0])>16384: raise ValueError('payload')
            data=json.loads(message.arguments()[0])
            if not isinstance(data,dict): raise ValueError('payload')
            result=self.handle(data,message.service())
        except (ValueError,TypeError,KeyError,OSError,RuntimeError,OverflowError): result=dict(ok=False)
        self.receiver.idle.start(); connection.send(message.createReply(json.dumps(result)))
        return True
