"""Live page leases, real frames and cleanup on a private session bus."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

# The desktop job requires this suite; the CLI runner has no Qt runtime.
import importlib.util
if importlib.util.find_spec("PySide6") is None:
    raise unittest.SkipTest("requires the native Qt desktop runtime")

from PySide6.QtCore import QObject, QTimer, Qt
from PySide6.QtDBus import QDBusConnection
from PySide6.QtWidgets import QApplication

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'linux/share/monet/utilities'))
from notch_live_preview import NotchLivePreview, SHELL, SETTINGS

class LivePreview(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        self.receiver=QObject(); self.receiver.idle=QTimer(self.receiver); self.receiver.notch_tools=None
        self.service=NotchLivePreview(QDBusConnection.sessionBus(),self.receiver)
        self.service.owner=lambda name: {SHELL:':1.shell',SETTINGS:':1.settings'}[name]
        self.events=[]
        self.service.emit_to=lambda owner,signal,data:self.events.append((owner,signal,data))
        self.runtime=tempfile.TemporaryDirectory()
        self.env=patch.dict(os.environ,XDG_RUNTIME_DIR=self.runtime.name); self.env.start()
        self.addCleanup(self.env.stop); self.addCleanup(self.runtime.cleanup); self.addCleanup(self.service.stop)

    def start(self,key='music'):
        return self.service.handle(dict(action='start',widget=15,key=key),':1.settings')['id']

    def test_owner_checks_and_page_allowlist(self):
        for sender in ('',':1.untrusted'):
            with self.assertRaises(ValueError): self.service.handle(dict(action='start',widget=15,key='music'),sender)
        for widget,key in ((True,'music'),(0,'music'),(1,'tool-lock-screen'),(1,'../../../secret')):
            with self.assertRaises(ValueError): self.service.handle(dict(action='start',widget=widget,key=key),':1.settings')
        token=self.start()
        for action in ('stop','edit','keep','state','timer','ended'):
            with self.assertRaises(ValueError): self.service.handle(dict(action=action,id=token,key='clipboard'),':1.other')
        self.assertIsNotNone(self.service.session)

    def test_state_is_owner_scoped_and_old_session_cannot_overwrite(self):
        token=self.start()
        data=dict(action='state',id=token,settings={'timerMinutes':25},source='file:///notch/NotchPreviewScene.qml')
        self.assertTrue(self.service.handle(data,':1.shell')['ok'])
        self.assertEqual(self.events[-1],(':1.settings','PreviewState',dict(id=token,settings=data['settings'],source=data['source'])))
        self.start()
        self.assertFalse(self.service.handle(data,':1.shell')['ok'])
        self.assertFalse(list(Path(self.runtime.name).iterdir()),'Interactive preview must not save private images')

    def test_expired_disconnected_and_replaced_clients_stop_bridge(self):
        old=self.start(); new=self.start(); self.assertNotEqual(old,new)
        self.assertFalse(self.service.handle(dict(action='stop',id=old),':1.settings')['ok'])
        self.service.handle(dict(action='keep',id=new),':1.settings')
        self.assertEqual(self.events[-1][1],'PreviewKeep')
        self.service.session['expires']=0; self.service.expire(); self.assertIsNone(self.service.session)
        self.start(); self.service.departed(':1.shell'); self.assertIsNone(self.service.session)
        self.start(); self.service.departed(':1.settings'); self.assertIsNone(self.service.session)

    def test_timer_and_preference_edits_are_validated_without_navigation(self):
        token=self.start()
        for operation in ('start','pause','resume','cancel','dismiss'):
            self.assertTrue(self.service.handle(dict(action='timer',id=token,operation=operation),':1.settings')['ok'])
            self.assertEqual(self.events[-1][2]['action'],'timer')
        for key,value in (('timerMinutes',5),('focusSessions',24),('watchStart','123456789'),('watchStart',''),('watchElapsed',12.5)):
            self.assertTrue(self.service.handle(dict(action='edit',id=token,key=key,value=value),':1.settings')['ok'])
        for key,value in (('tabs','none'),('deadline','123'),('timerMinutes',0),('focusSessions',25),('timerMinutes',5.5),('timerMinutes',True),('watchElapsed',float('nan')),('watchStart','../x')):
            with self.assertRaises(ValueError): self.service.handle(dict(action='edit',id=token,key=key,value=value),':1.settings')
        with self.assertRaises(ValueError): self.service.handle(dict(action='timer',id=token,operation='deleteLater'),':1.settings')
        self.assertFalse(any(event[2].get('action') in ('show','select') for event in self.events))

    def test_desktop_edit_selection_and_size_are_owner_checked_and_bounded(self):
        token=self.service.handle(dict(action='start',widget=15,key='sections',mode='layout'),':1.settings')['id']
        self.assertEqual(self.events[-1][2]['mode'],'layout')
        for size in ((340,316),(640,640),(530,480)):
            self.assertTrue(self.service.handle(dict(action='size',id=token,width=size[0],height=size[1]),':1.settings')['ok'])
        for width,height in ((339,420),(464,641),(True,420),(464.5,420)):
            with self.assertRaises(ValueError): self.service.handle(dict(action='size',id=token,width=width,height=height),':1.settings')
        with self.assertRaises(ValueError): self.service.handle(dict(action='command',id=token,width=530,height=480),':1.settings')
        self.service.handle(dict(action='command',id=token,width=530,height=480),':1.shell')
        self.assertEqual(self.events[-1],(':1.settings','PreviewCommand',dict(id=token,command='size-530-480')))
        for mode,key in (('pages','music'),('pages','sections'),('companion','sections')):
            self.service.handle(dict(action='select',id=token,mode=mode,key=key),':1.settings')
            self.assertEqual(self.events[-1][2]['key'],key)
        with self.assertRaises(ValueError): self.service.handle(dict(action='size',id=token,width=464,height=420),':1.settings')
        for mode,key in (('execute','music'),('pages','tool-lock-screen')):
            with self.assertRaises(ValueError): self.service.handle(dict(action='select',id=token,mode=mode,key=key),':1.settings')

    def test_configuration_schema_matches_shipped_notch(self):
        import xml.etree.ElementTree as ET
        import re
        folder=ROOT/'linux/share/plasma/plasmoids/org.monet.notch/contents'
        keys={entry.get('name') for entry in ET.parse(folder/'config/main.xml').findall('.//{*}entry')}
        source=(folder/'ui/NotchPreviewConfig.qml').read_text()
        exported=set(json.loads(re.search(r'property var keys: (.*)',source)[1]))
        self.assertEqual(exported,keys)

class NativeLivePreview(unittest.TestCase):
    def test_real_pages_updates_and_native_editor_lifecycle(self):
        import subprocess
        with tempfile.TemporaryDirectory(prefix='monet-live-results-') as output:
            subprocess.run([sys.executable,str(ROOT/'tests/fixtures/notch-live-wayland.py'),output],
                           check=True,timeout=180,stdout=subprocess.DEVNULL)
