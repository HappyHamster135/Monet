import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from tests import test_settings_navigation as settings
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'linux/share/monet/utilities'))

@unittest.skipUnless(settings.QT,'Qt shortcut types')
class Catalog(unittest.TestCase):
    def setUp(self):
        import shortcut_catalog as catalog
        from PySide6.QtGui import QKeySequence
        self.c=catalog;self.sequence=QKeySequence
        self.details=['component','action','Application','Action']
        self.previous=catalog.packed([QKeySequence('Meta+F8'),QKeySequence('Meta+F9')]);self.saved=self.previous
        self.owner=self.details;self.available=True;self.fail=False;self.calls=[]
        outer=self
        class API:
            def shortcutKeys(self,*args,**kwargs):return outer.saved
            def actionList(self,*args,**kwargs):return outer.owner
            def globalShortcutAvailable(self,*args,**kwargs):return outer.available
            def setForeignShortcutKeys(self,details,values,**kwargs):
                outer.calls.append(values)
                if outer.fail:outer.fail=False;outer.saved=[]
                else:outer.saved=values
        self.api=API()

    def test_multiple_bindings_clear_and_roundtrip(self):
        with patch.object(self.c,'registry',return_value=self.api):
            self.owner=[]
            values=[self.sequence('Meta+F10'),self.sequence('Ctrl+F12')]
            self.c.assign(self.details,values)
            self.assertEqual([v.toString() for v in self.c.current(self.details)],[v.toString() for v in values])
            self.c.assign(self.details,[]);self.assertFalse(self.saved)

    def test_same_component_conflict_names_owner_and_preserves_existing(self):
        self.owner=['component','other','Application','Other action']
        with patch.object(self.c,'registry',return_value=self.api), self.assertRaisesRegex(ValueError,'Other action'):
            self.c.assign(self.details,[self.sequence('Meta+F10')])
        self.assertEqual(self.saved,self.previous);self.assertEqual(self.calls,[])

    def test_daemon_rejection_restores_all_original_bindings(self):
        self.owner=[];self.fail=True
        with patch.object(self.c,'registry',return_value=self.api), self.assertRaises(ValueError):
            self.c.assign(self.details,[self.sequence('Meta+F10')])
        self.assertEqual(self.saved,self.previous)

    def test_invalid_or_duplicate_bindings_never_write(self):
        with patch.object(self.c,'registry',return_value=self.api):
            for values in ([self.sequence('A')],[self.sequence('Ctrl+F8')]*2):
                with self.assertRaises(ValueError):self.c.assign(self.details,values)
        self.assertEqual(self.calls,[])

    def test_registry_may_return_alternative_shortcuts_in_any_order(self):
        self.owner=[]
        original=self.api.setForeignShortcutKeys
        def unordered(details,values,**kwargs):original(details,list(reversed(values)),**kwargs)
        self.api.setForeignShortcutKeys=unordered
        with patch.object(self.c,'registry',return_value=self.api):
            self.c.assign(self.details,[self.sequence('Ctrl+F8'),self.sequence('Ctrl+F9')])
        self.assertEqual(len(self.calls),1)

@unittest.skipUnless(settings.QT,'Qt widgets')
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])

    def test_search_keeps_in_progress_binding_and_named_wheels_are_listed(self):
        from PySide6.QtGui import QKeySequence
        from PySide6.QtCore import QSettings
        from PySide6.QtTest import QTest
        from types import SimpleNamespace
        import json
        import shortcuts_page as page
        import notch_shortcuts
        from wheel_profiles import save_profile,Profile
        prefs=QSettings('Monet','ShortcutPageTest');prefs.clear()
        ident=save_profile(prefs,None,Profile('Media wheel',()))
        response={'ok':True,'actions':[{'id':'kwin\x1fclose','title':'Close window','app':'Window controls',
                  'kind':'desktop','details':['kwin','close','KWin','Close window'],'keys':['Alt+F4']}]}
        owner=SimpleNamespace(settings=prefs,helpers=ROOT/'linux/libexec',worker=lambda args,done,failed:done(json.dumps(response)))
        with patch.object(page,'notch_current',return_value=QKeySequence('Ctrl+Shift+Space')), \
             patch.object(notch_shortcuts,'current',return_value=QKeySequence('Ctrl+Shift+Space')), \
             patch('wheel_shortcuts.current',return_value=QKeySequence()),patch('pointer_shortcuts.current',return_value=None):
            widget=page.ShortcutsPage(owner);widget.resize(500,700);widget.show();QTest.qWait(30)
            self.assertEqual(widget.list.count(),4)
            card=widget.card;card.edit();card.recorder.setBinding(QKeySequence('Meta+F10'))
            widget.search.setText('Radial');QTest.qWait(10)
            self.assertIs(widget.card,card)
            self.assertEqual(card.recorder.binding,QKeySequence('Meta+F10'))
            widget.search.setText('Media wheel');QTest.qWait(10)
            self.assertEqual(widget.selected_id,ident)
            widget.search.setText('nothing matches');self.assertIsNone(widget.card)
            widget.close();widget.deleteLater();QTest.qWait(10)

    def test_foreign_editor_keeps_multiple_shortcuts_and_reset_is_staged(self):
        from PySide6.QtGui import QKeySequence
        from PySide6.QtTest import QTest
        import shortcuts_page as page
        with patch.object(page.catalog,'current',return_value=[QKeySequence('Meta+F8'),QKeySequence('Meta+F9')]), \
             patch.object(page.catalog,'defaults',return_value=[QKeySequence('Meta+F7')]), \
             patch.object(page.catalog,'assign') as save:
            widget=page.DesktopShortcutCard(['app','action','App','Action']);widget.show();QTest.qWait(10)
            self.assertEqual(len(widget.recorders),2)
            widget.reset();save.assert_not_called()
            self.assertEqual(widget.recorders[0].binding,QKeySequence('Meta+F7'))
            widget.save();self.assertEqual(save.call_args.args[1],[QKeySequence('Meta+F7')])
            widget.close();widget.deleteLater();QTest.qWait(10)

    def test_all_existing_alternatives_survive_an_unmodified_save(self):
        from PySide6.QtGui import QKeySequence
        from PySide6.QtTest import QTest
        import shortcuts_page as page
        values=[QKeySequence('Ctrl+F'+str(i)) for i in range(1,7)]
        with patch.object(page.catalog,'current',return_value=values),patch.object(page.catalog,'assign') as save:
            widget=page.DesktopShortcutCard(['app','action','App','Action'])
            widget.save()
            self.assertEqual(save.call_args.args[1],values)
            widget.close();widget.deleteLater();QTest.qWait(10)
