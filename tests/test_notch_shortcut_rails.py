"""The editor's full catalog must route only explicit shortcut activation."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'linux/share/monet/utilities'))
from actions import ACTIONS, FULL_APPLICATIONS, notch_shortcuts
try:
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine
except ImportError:
    QQmlApplicationEngine = None


@unittest.skipUnless(QQmlApplicationEngine, 'requires Qt QML')
class Shortcuts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def test_catalog_includes_every_tool_and_native_detail_page(self):
        rows = notch_shortcuts()
        self.assertEqual(len({r['key'] for r in rows}),len(rows))
        self.assertEqual({r['action'] for r in rows if r['action']},set(ACTIONS))
        self.assertEqual({r['action'] for r in rows if r['external']},FULL_APPLICATIONS)
        self.assertTrue({'captures','lyrics','queue','system','sections'} <= {r['key'] for r in rows})
        for row in rows:
            self.assertTrue(set(row['enables']) <= set(ACTIONS))
            self.assertTrue(row['group'] and row['groupLabel'])
        pages=[r for r in rows if r['pageChoice']]
        self.assertEqual(len(pages),24)
        self.assertFalse(any(r['external'] for r in pages))
        self.assertTrue({'lyrics','queue','captures','tool-snippets','tool-emoji'} <= {r['key'] for r in pages})
        self.assertFalse({'tool-lock-screen','tool-files','watch'} & {r['key'] for r in pages})

    def test_passive_entries_and_explicit_native_inline_and_application_routing(self):
        with tempfile.TemporaryDirectory() as folder:
            scene = Path(folder)/'Shortcuts.qml'
            source = (ROOT/'linux/share/plasma/plasmoids/org.monet.notch/contents/ui').as_uri()
            scene.write_text('import QtQuick\nimport "'+source+'" as Monet\nMonet.NotchShortcuts {\n'
                'catalog: '+json.dumps(notch_shortcuts())+'\n'
                'sections: [{key:"clipboard"},{key:"tools"},{key:"captures"}]\n'
                'hidden: []\navailable: key => ["clipboard","captures","tools","lyrics"].includes(key)\n'
                'property var events: []\n'
                'onRouteRequested: key => events = events.concat("page:"+key)\n'
                'onToolRequested: key => events = events.concat("tool:"+key)\n'
                'onApplicationRequested: key => events = events.concat("app:"+key)\n}')
            engine = QQmlApplicationEngine()
            warnings=[]
            engine.warnings.connect(lambda errors: warnings.extend(e.toString() for e in errors))
            engine.load(QUrl.fromLocalFile(str(scene)))
            self.assertEqual(len(engine.rootObjects()),1,warnings)
            root = engine.rootObjects()[0]
            entries=root.entries('clipboard,tool-color,tool-files,tool-lock-screen').toVariant()
            self.assertEqual(len(entries),4)
            self.assertEqual(root.property('events').toVariant(),[])
            for key in ('clipboard','captures','lyrics','tool-color','tool-files','tool-lock-screen'):
                root.activate(key)
            self.assertEqual(root.property('events').toVariant(),['page:clipboard','page:captures','page:lyrics','tool:color','app:files','tool:lock-screen'])
            root.setProperty('events',[]); root.setProperty('hidden',['color'])
            for key in ('none','unknown','tool-color','notes'):
                root.activate(key)
            self.assertEqual(root.entries('tool-color,notes,unknown,none').toVariant(),[])
            self.assertEqual(root.property('events'),[])
            self.assertFalse(warnings,warnings)
