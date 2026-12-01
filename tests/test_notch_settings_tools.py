"""Exercise settings and local tools without running capture or desktop actions."""
import json
from pathlib import Path
import shutil
import tempfile
import subprocess
import sys
import unittest
from unittest.mock import patch

from tests import test_notch_compact_tools as compact
from PySide6.QtCore import QObject, QPoint, QPointF, QSettings, Qt, QUrl
from PySide6.QtQuick import QQuickView
from PySide6.QtGui import QFont, QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QComboBox, QLabel, QLineEdit, QPushButton, QToolButton, QWidget
from actions import preferences, stored, notch_shortcuts
from notch_preferences import RADIAL_DEFAULT, RADIAL_PRESETS, radial_slots, save_radial
from notch_settings import LayoutBridge, NotchSettingsWindow, WindowEdge, present, SERVICE
from quick_text_colors import ColorToolsPage, color_values, transform_text
from window import Window

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / 'linux/share/plasma/plasmoids/org.monet.notch/contents/ui'


@unittest.skipUnless(shutil.which('kwin_wayland'), 'native KWin display runtime')
class NativeSettingsNavigation(unittest.TestCase):
    def test_first_quick_tab_does_not_recreate_the_native_window(self):
        subprocess.run([sys.executable, str(ROOT/'tests/fixtures/notch-settings-navigation.py')],
                       check=True, timeout=60)


class LocalTools(unittest.TestCase):
    setUpClass = classmethod(compact.CompactTools.setUpClass.__func__)
    setUp = compact.CompactTools.setUp
    tearDown = compact.CompactTools.tearDown
    show = compact.CompactTools.show

    def test_text_operations_undo_and_explicit_copy(self):
        original = '  Ångström  \n\nrepeat\nrepeat\n'
        self.assertEqual(transform_text(original, 'trim'), 'Ångström\n\nrepeat\nrepeat')
        self.assertEqual(transform_text(original, 'unique'), '  Ångström  \n\nrepeat')
        self.assertEqual(transform_text(original, 'lines'), '  Ångström  \nrepeat\nrepeat')
        copies = []
        with patch('notch_pages.copy_text', side_effect=lambda host, text, done: (copies.append(text), done(True))):
            page = self.show('text-tools')
            self.assertEqual(copies, [])
            page.edit.setPlainText(original)
            page.mode.setCurrentIndex(page.mode.findData('upper'))
            page.apply()
            self.assertEqual(page.edit.toPlainText(), original.upper())
            page.edit.undo()
            self.assertEqual(page.edit.toPlainText(), original)
            page.copy_button.click()
            self.assertEqual(copies, [original])
            self.show('emoji')
            self.assertIs(self.show('text-tools'), page)
            self.assertEqual(page.edit.toPlainText(), original)

    def test_palette_validation_conversion_and_persistence(self):
        self.assertEqual(color_values('#ff0000'), ['#FF0000', 'rgb(255, 0, 0)', 'hsl(0, 100%, 50%)'])
        for invalid in ('red', '#FFF', '#00zz00', '#ffffffff'):
            self.assertIsNone(color_values(invalid))
        page = self.show('color-tools')
        self.assertFalse(self.window.settings.contains('notchPalette'))
        page.input.setText('#ff0000'); page.save_button.click(); page.save_button.click()
        self.assertEqual(page.colors, ['#FF0000'])
        page.format.setCurrentIndex(1)
        self.assertEqual(page.value.text(), 'rgb(255, 0, 0)')
        page.input.setText('bad')
        self.assertFalse(page.save_button.isEnabled())
        self.assertFalse(page.copy_button.isEnabled())
        restored = ColorToolsPage(self.window)
        self.assertEqual(restored.colors, ['#FF0000'])
        restored.palette_list.setCurrentRow(0); restored.remove()
        self.assertEqual(stored(self.window.settings, 'notchPalette', []), [])
        restored.deleteLater()

    def test_new_tools_fit_narrow_and_wide_notches(self):
        for width in (288, 414):
            for key in ('text-tools', 'color-tools'):
                page = self.show(key, width, 290)
                self.assertEqual(self.tools.scroll.horizontalScrollBar().maximum(), 0)
                for control in page.findChildren(QWidget):
                    if isinstance(control, (QPushButton, QLineEdit, QComboBox)) and control.isVisibleTo(page):
                        pos = control.mapTo(page, control.rect().topLeft())
                        self.assertGreaterEqual(pos.x(), 0)
                        self.assertLessEqual(pos.x() + control.width(), page.width(), (key, width, control.accessibleName()))


class Settings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.owner = Window('/usr/libexec', defer_catalog=True)
        self.owner.settings = QSettings(self.folder.name + '/settings.ini', QSettings.IniFormat)
        self.dialog = NotchSettingsWindow(self.owner)

    def tearDown(self):
        self.dialog.close(); self.dialog.deleteLater(); self.owner.deleteLater()
        QTest.qWait(30); self.folder.cleanup()

    def layout_fixture(self, route, full_pages=False):
        self.commands = []
        state = dict(ok=True, mode='compact', layout={}, options={}, shortcuts=notch_shortcuts(),
                     tabs=['music','activity','time','calendar','notes'])
        if full_pages: state['pages'] = state['tabs'].copy()
        def worker(argv, done, failed=None, **kwargs):
            if argv[1] == 'notch-screens':
                done(json.dumps([dict(id=93, screen=0)])); return
            command = argv[3] if len(argv) > 3 else ''
            if command:
                self.commands.append(command)
                if command.startswith('tabs-'): state['tabs'] = command[5:].split(',')
                if command.startswith('pages-'): state['pages'] = command[6:].split(',')
                if command.startswith('page-'):
                    key,action = command[5:].rsplit('-',1)
                    if action == 'show' and key not in state['pages']: state['pages'].append(key)
                    if action == 'hide': state['pages'] = [p for p in state['pages'] if p != key]
                if command.startswith('rail-'):
                    _, side, value = command.split('-', 2)
                    state['layout'][side+'Rail'] = value
            done(json.dumps(state))
        self.worker_patch = patch.object(self.owner, 'worker', side_effect=worker)
        self.worker_patch.start(); self.addCleanup(self.worker_patch.stop)
        self.dialog.open_page(route); QTest.qWait(100)
        return state

    def quick_item(self, name):
        from PySide6.QtQml import QQmlExpression
        quick = self.dialog.layout_view
        expression = QQmlExpression(quick.rootContext(), quick.quickWindow(), '''
            (function() {
                const pending = [contentItem];
                while (pending.length) {
                    const item = pending.pop();
                    if (item.objectName === %s) return item;
                    for (const child of item.children) pending.push(child);
                }
                return null;
            })()
        ''' % json.dumps(name))
        item, _ = expression.evaluate()
        self.assertFalse(expression.hasError(), expression.error().toString())
        self.assertIsNotNone(item, 'Missing control: '+name)
        return item

    def click_quick(self, name):
        item = self.quick_item(name)
        if name.startswith('notchShortcut-'):
            from PySide6.QtQml import QQmlExpression
            exp=QQmlExpression(self.dialog.layout_view.rootContext(),item,'(function(){let p=parent;while(p){if(p.contentY!==undefined && p.contentItem){const y=mapToItem(p.contentItem,0,0).y;p.contentY=Math.max(0,Math.min(p.contentHeight-p.height,y-p.height/2));break;}p=p.parent;}})()')
            exp.evaluate();self.assertFalse(exp.hasError(),exp.error().toString());QTest.qWait(30)
        point = item.mapToScene(QPointF(item.width()/2, item.height()/2)).toPoint()
        quick = self.dialog.layout_view
        self.assertTrue(quick.rect().contains(point), (name,point,quick.size()))
        QTest.mouseClick(quick, Qt.LeftButton, pos=point); QTest.qWait(50)

    def test_overview_cards_open_their_pages_with_mouse_and_keyboard(self):
        self.layout_fixture('overview')
        for index,route in enumerate(('layout','content','activity','behavior','shortcuts','radial','tools')):
            self.dialog.select_route('overview'); QTest.qWait(30)
            card = self.dialog.pages['overview'].cards[index]
            self.dialog.containers['overview'].ensureWidgetVisible(card)
            if index % 2:
                card.setFocus(); QTest.keyClick(card, Qt.Key_Space)
            else:
                QTest.mouseClick(card, Qt.LeftButton)
            QTest.qWait(50)
            self.assertEqual(self.dialog.navigation.currentItem().data(Qt.UserRole), route)
            self.assertTrue(self.dialog.stack.currentWidget().isVisibleTo(self.dialog))
        self.assertEqual(self.commands, [])

    def test_widget_page_drag_previews_commits_once_and_escape_cancels(self):
        self.layout_fixture('content')
        quick = self.dialog.layout_view
        def drag(release):
            grip = self.quick_item('notchGrip-music')
            target = self.quick_item('notchGrip-time')
            start = grip.mapToScene(QPointF(grip.width()/2,grip.height()/2)).toPoint()
            end = target.mapToScene(QPointF(target.width()/2,target.height()/2+8)).toPoint()
            QTest.mousePress(quick, Qt.LeftButton, pos=start)
            for step in range(1,11): QTest.mouseMove(quick,start+(end-start)*step/10,20)
            area = self.quick_item('notchPageDragArea')
            self.assertTrue(area.property('moving'))
            self.assertEqual(self.commands, [])
            music_id = [r['key'] for r in notch_shortcuts() if r['pageChoice']].index('music')+1
            preview = self.quick_item('panelDragPreview-'+str(music_id))
            self.assertTrue(preview.isVisible())
            if not release: QTest.keyClick(quick,Qt.Key_Escape)
            QTest.mouseRelease(quick,Qt.LeftButton,pos=end); QTest.qWait(230)
            self.assertFalse(area.property('moving'))
        drag(False)
        self.assertEqual(self.dialog.bridge.state['tabs'][:3],['music','activity','time'])
        drag(True)
        self.assertEqual(self.commands,['tabs-activity,time,music,calendar,notes'])
        self.assertEqual(self.dialog.bridge.state['tabs'][:3],['activity','time','music'])

    def test_preview_shortcuts_replace_add_remove_and_survive_navigation(self):
        self.layout_fixture('layout')
        quick = self.dialog.layout_view
        for slot,key,command in ((0,'clipboard','rail-left-clipboard'),(1,'notes','rail-left-clipboard,notes'),
                                 (0,'none','rail-left-notes')):
            self.click_quick('notchShortcut-'+str(slot))
            choices = self.quick_item('notchShortcutChoices')
            keys = [r['key'] for r in choices.property('model')]
            choices.setProperty('currentIndex', keys.index(key)); QTest.qWait(30)
            self.click_quick('notchPickShortcut-'+key)
            self.assertEqual(self.commands[-1],command)
            self.assertEqual(self.quick_item('notchVisualEditor').property('page'),0)
        self.dialog.select_route('content'); self.dialog.select_route('layout'); QTest.qWait(30)
        self.assertEqual(self.dialog.bridge.state['layout']['leftRail'],'notes')
        self.click_quick('notchShortcut-0')
        QTest.keyClick(quick,Qt.Key_Escape); QTest.qWait(30)
        self.assertEqual(len(self.commands),3)
        self.click_quick('notchShortcut-0')
        self.quick_item('notchShortcutSearch').setProperty('text','camera'); QTest.qWait(30)
        choices=self.quick_item('notchShortcutChoices')
        choices.setProperty('currentIndex',[row['key'] for row in choices.property('model')].index('camera'))
        QTest.keyClick(quick,Qt.Key_Return); QTest.qWait(30)
        self.assertEqual(self.commands[-1],'rail-left-camera')

    def test_shortcut_search_selects_tools_captures_and_apps_without_running_them(self):
        self.layout_fixture('layout')
        for query,key in (('screen color','tool-color'),('recent captures','captures'),('browse rename','tool-files')):
            self.click_quick('notchShortcut-0')
            self.quick_item('notchShortcutSearch').setProperty('text',query); QTest.qWait(40)
            self.assertEqual(self.quick_item('notchShortcutChoices').property('count'),1)
            self.click_quick('notchPickShortcut-'+key)
            self.assertEqual(self.commands[-1],'rail-left-'+key)
        self.click_quick('notchShortcut-0')
        self.quick_item('notchShortcutSearch').setProperty('text','no-matching-feature'); QTest.qWait(40)
        self.assertEqual(self.quick_item('notchShortcutChoices').property('count'),0)
        QTest.keyClick(self.dialog.layout_view,Qt.Key_Return)
        self.assertEqual(len(self.commands),3)
        QTest.keyClick(self.dialog.layout_view,Qt.Key_Escape)
        self.dialog.select_route('content'); self.dialog.select_route('layout'); QTest.qWait(30)
        self.assertEqual(self.dialog.bridge.state['layout']['leftRail'],'tool-files')

    def test_sections_add_pages_select_live_preview_without_mutating_preferences(self):
        state = self.layout_fixture('content', full_pages=True)
        self.click_quick('notchAddPage')
        category = self.quick_item('notchShortcutCategory')
        category.setProperty('currentIndex',1); QTest.qWait(30)
        choices = self.quick_item('notchShortcutChoices')
        self.assertEqual({row['key'] for row in choices.property('model')}, {'mixer','lyrics','queue'})
        self.click_quick('notchPickShortcut-lyrics')
        self.assertEqual(self.commands,['page-lyrics-show'])
        self.assertEqual(state['pages'][-1],'lyrics')
        editor = self.quick_item('notchVisualEditor')
        self.assertEqual(editor.property('selected'),'lyrics')
        warnings=[]
        self.dialog.layout_view.engine().warnings.connect(lambda errors: warnings.extend(e.toString() for e in errors))
        for row in notch_shortcuts():
            if not row['pageChoice']: continue
            editor.setProperty('selected',row['key']); QTest.qWait(15)
            body=self.quick_item('notchDesktopEdit')
            self.assertFalse(body.property('ready'))
            # No sample data is substituted when there is no real notch in this fixture.
            image=self.dialog.layout_view.grabFramebuffer()
            self.assertFalse(image.isNull())
        self.assertFalse(warnings,warnings)
        self.assertEqual(self.commands,['page-lyrics-show'])
        category=self.quick_item('notchPageCategory')
        category.setProperty('currentIndex',1); QTest.qWait(20)
        self.assertTrue(self.quick_item('notchPreviewPage-music').isVisible())
        self.assertFalse(self.quick_item('notchPreviewPage-calendar').isVisible())
        self.assertFalse(self.quick_item('notchPageDragArea').property('enabled'))
        # Previewing a page is selection, not activation or a settings mutation.
        self.click_quick('notchPreviewPage-music')
        self.assertEqual(editor.property('selected'),'music')
        self.assertEqual(self.commands,['page-lyrics-show'])

    def test_permanent_close_control_survives_navigation_scrolling_and_reopening(self):
        dismissed=[];self.owner.panelDismissed.connect(lambda:dismissed.append(True))
        self.assertTrue(self.dialog.windowFlags() & Qt.FramelessWindowHint)
        close=self.dialog.findChild(QToolButton,'settings-close')
        for route in ('radial','tools','radial'):
            self.dialog.resize(640,460);self.dialog.open_page(route);QTest.qWait(80)
            container=self.dialog.containers[route]
            if hasattr(container,'verticalScrollBar'):
                scroll=container.verticalScrollBar();scroll.setValue(scroll.maximum())
            self.assertTrue(close.isVisible())
            point=close.mapTo(self.dialog,close.rect().center())
            self.assertTrue(self.dialog.rect().contains(point))
            self.assertIs(self.dialog.childAt(point),close)
            QTest.mouseClick(close,Qt.LeftButton);QTest.qWait(10)
            self.assertFalse(self.dialog.isVisible())
        self.assertEqual(len(dismissed),3)
        self.dialog.open_page('tools');QTest.qWait(20)
        QTest.keyClick(self.dialog,Qt.Key_W,Qt.ControlModifier);QTest.qWait(10)
        self.assertFalse(self.dialog.isVisible())

    def test_window_controls_maximize_restore_and_minimize(self):
        self.dialog.open_page('tools');QTest.qWait(30)
        maximize=self.dialog.findChild(QToolButton,'settings-maximize')
        QTest.mouseClick(maximize,Qt.LeftButton);QTest.qWait(30)
        self.assertTrue(self.dialog.isMaximized())
        self.assertEqual(maximize.accessibleName(),'Restore')
        self.assertFalse(any(edge.isVisible() for edge in self.dialog.resize_edges))
        QTest.mouseClick(maximize,Qt.LeftButton);QTest.qWait(30)
        self.assertFalse(self.dialog.isMaximized())
        self.assertTrue(all(edge.isVisible() for edge in self.dialog.resize_edges))
        minimize=self.dialog.findChild(QToolButton,'settings-minimize')
        QTest.mouseClick(minimize,Qt.LeftButton);QTest.qWait(30)
        self.assertTrue(self.dialog.isMinimized())
        self.dialog.open_page('tools');QTest.qWait(30)
        self.assertFalse(self.dialog.isMinimized())

    def test_resize_targets_are_forgiving_without_covering_window_buttons(self):
        self.dialog.open_page('overview');QTest.qWait(50)
        for width,height in ((1000,780),(640,460)):
            self.dialog.resize(width,height);QTest.qWait(50)
            targets=((9,height//2,Qt.LeftEdge),(width-10,height//2,Qt.RightEdge),
                     (width//2,9,Qt.TopEdge),(width//2,height-10,Qt.BottomEdge),
                     (20,20,Qt.LeftEdge|Qt.TopEdge),(width-10,20,Qt.RightEdge|Qt.TopEdge),
                     (20,height-21,Qt.LeftEdge|Qt.BottomEdge),(width-21,height-21,Qt.RightEdge|Qt.BottomEdge))
            for x,y,edges in targets:
                point=QPoint(x,y);hit=self.dialog.childAt(point)
                self.assertIsInstance(hit,WindowEdge,(width,height,x,y,hit))
                self.assertEqual(hit.edges,edges)
            for name in ('minimize','maximize','close'):
                button=self.dialog.findChild(QToolButton,'settings-'+name)
                for point in (QPoint(2,2),QPoint(button.width()-3,2),button.rect().center()):
                    self.assertIs(self.dialog.childAt(button.mapTo(self.dialog,point)),button)

    def test_sidebar_and_header_paint_the_settings_palette(self):
        from notch_settings_style import apply_style
        from tests.test_notch_settings_contrast import contrast
        self.dialog.open_page('tools')
        for dark,expected in ((True,'#1e1d1b'),(False,'#ece9e3')):
            apply_style(self.dialog,dark);QTest.qWait(30)
            image=self.dialog.centralWidget().grab().toImage()
            background=image.pixelColor(2,80)
            self.assertEqual(background.name(),expected)
            self.assertEqual(image.pixelColor(0,0).alpha(),0)
            close=self.dialog.findChild(QToolButton,'settings-close')
            art=close.grab().toImage()
            pixels=[art.pixelColor(x,y) for y in range(art.height()) for x in range(art.width())
                    if art.pixelColor(x,y).alpha()>230]
            self.assertTrue(pixels)
            self.assertGreaterEqual(max(contrast(pixel,background) for pixel in pixels),3)

    def test_radial_choices_validate_and_do_not_write_on_open(self):
        self.assertEqual(radial_slots(self.owner.settings), RADIAL_DEFAULT)
        self.dialog.open_page('radial')
        page = self.dialog.pages['radial']
        self.assertFalse(self.owner.settings.contains('notchRadial'))
        page.preset(RADIAL_PRESETS['Writing'])
        self.assertEqual(radial_slots(self.owner.settings), RADIAL_PRESETS['Writing'])
        choices = [''] * 8; choices[5] = 'emoji'
        save_radial(self.owner.settings, choices)
        page.refresh()
        self.assertEqual(page.preview.keys, choices)
        with self.assertRaises(ValueError): save_radial(self.owner.settings, ['wheel'] * 8)
        self.owner.settings.setValue('notchRadial', '["missing",null,"emoji"]')
        self.assertEqual(radial_slots(self.owner.settings), ['', '', 'emoji', '', '', '', '', ''])

    def test_search_favorites_and_visibility_keep_saved_order(self):
        self.owner.settings.setValue('favorites', '["emoji","plain"]')
        self.dialog.open_page('tools')
        page = self.dialog.pages['tools']
        self.assertEqual(preferences(self.owner.settings)[0], ['emoji', 'plain'])
        rows = {page.tree.topLevelItem(i).data(0, Qt.UserRole):page.tree.topLevelItem(i) for i in range(page.tree.topLevelItemCount())}
        rows['text-tools'].setCheckState(2, Qt.Checked)
        self.assertEqual(preferences(self.owner.settings)[0], ['emoji', 'plain', 'text-tools'])
        rows['emoji'].setCheckState(1, Qt.Unchecked)
        self.assertEqual(preferences(self.owner.settings)[0], ['plain', 'text-tools'])
        self.assertEqual(rows['emoji'].checkState(2), Qt.Unchecked)
        self.dialog.search.setText('wheel')
        self.assertEqual(self.dialog.navigation.currentItem().data(Qt.UserRole), 'radial')
        self.assertIs(self.dialog.stack.currentWidget(), self.dialog.containers['radial'])
        self.dialog.search.setText('no matching page')
        self.assertTrue(self.dialog.no_matches.isVisible())

    def test_layout_sidebar_and_editor_navigation_stay_in_sync(self):
        commands = []
        state = dict(ok=True, mode='wide', layout=dict(expandedWidth=464, toolHeight=416),
                     options={}, tabs=['music', 'time', 'tools'])
        def worker(argv, done, failed=None, **kwargs):
            commands.append(argv[1:])
            done(json.dumps([dict(id=93, screen=0)] if argv[1] == 'notch-screens' else state))
        with patch.object(self.owner, 'worker', side_effect=worker):
            self.dialog.open_page('content'); QTest.qWait(80)
            quick = self.dialog.pages['layout']
            self.assertIsNotNone(quick.rootObject(), [e.toString() for e in quick.errors()])
            editor = quick.rootObject().findChild(QObject, 'notchVisualEditor')
            self.assertEqual(editor.property('page'), 1)
            editor.setProperty('page', 0)
            self.assertEqual(self.dialog.navigation.currentItem().data(Qt.UserRole), 'layout')
            self.dialog.open_page('behavior')
            self.assertEqual(editor.property('page'), 3)
            self.dialog.open_page('activity')
            self.assertEqual(editor.property('page'), 2)
            self.assertEqual(commands[0], ['notch-screens'])
            self.assertTrue(all(command == ['panel-notch','93'] for command in commands[1:]))
            self.assertFalse(self.owner.settings.allKeys())

    def test_layout_errors_leave_a_useful_message(self):
        with patch.object(self.owner, 'worker', side_effect=lambda argv, done, failed:done('[]')):
            self.dialog.bridge.discover()
        self.assertIn('No desktop panel', self.dialog.bridge.problem)
        with patch.object(self.owner, 'worker', side_effect=lambda argv, done, failed:done('not json')):
            self.dialog.bridge.discover()
        self.assertIn('Could not load', self.dialog.bridge.problem)

    def test_preferences_fit_small_windows_with_large_fonts(self):
        self.dialog.setFont(QFont('Sans Serif', 16))
        self.dialog.resize(640, 460)
        for key in ('radial', 'cleaning', 'color-tools'):
            self.dialog.open_page(key);QTest.qWait(150)
            page = self.dialog.pages[key]
            scroll = self.dialog.containers[key]
            self.assertLessEqual(page.width(), scroll.viewport().width())
            for label in page.findChildren(QLabel):
                if label.wordWrap() and label.isVisibleTo(page):
                    self.assertGreaterEqual(label.height(), label.heightForWidth(label.width()), label.text())
            for control in page.findChildren(QWidget):
                if isinstance(control, (QPushButton,QLineEdit,QComboBox)) and control.isVisibleTo(page):
                    x=control.mapTo(page,control.rect().topLeft()).x()
                    self.assertGreaterEqual(x,0)
                    self.assertLessEqual(x+control.width(),page.width(),(key,control.accessibleName()))
            self.assertFalse(self.dialog.grab().isNull())
            QTest.qWait(100)
            self.assertFalse(scroll.settle.isActive(), key)


class Radial(unittest.TestCase):
    setUpClass = classmethod(Settings.setUpClass.__func__)

    def test_keyboard_actions_and_geometry(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'Test.qml'
            path.write_text('import QtQuick\nimport "' + UI.as_uri() + '" as Monet\n' + '''
            Monet.NotchRadial {
                width:288; height:290
                slots:["screenshot","record","color","text-tools","emoji","snippets","mic","awake"]
                rows:slots.map(key => ({key:key,label:key}))
                property string chosen:""
                onSelected:key=>chosen=key
                function slotItems() {
                    let pending=[this], result=[]
                    while(pending.length) {
                        const item=pending.pop()
                        if (item.objectName.startsWith("radialSlot")) result.push(item)
                        else pending=pending.concat(Array.from(item.children || []))
                    }
                    return result.sort((a,b)=>a.index-b.index)
                }
                function focusSlot(index) { slotItems()[index].forceActiveFocus() }
                function measurements() {
                    return JSON.stringify(slotItems().map(item=>{
                        const p=item.mapToItem(this,0,0)
                        return {index:item.index,x:p.x,y:p.y,w:item.width,h:item.height}
                    }))
                }
            }''')
            view = QQuickView(); warnings=[]
            view.engine().warnings.connect(lambda errors:warnings.extend(e.toString() for e in errors))
            view.setSource(QUrl.fromLocalFile(str(path)))
            self.assertEqual(view.status(), QQuickView.Ready, [e.toString() for e in view.errors()])
            view.show(); QTest.qWait(100)
            page = view.rootObject()
            for width,height in ((288,290),(414,290),(288,210)):
                page.setWidth(width);page.setHeight(height);QTest.qWait(40)
                buttons=json.loads(page.measurements())
                self.assertEqual(len(buttons), 8)
                for button in buttons:
                    self.assertGreaterEqual(button['x'], 0);self.assertGreaterEqual(button['y'], 0)
                    self.assertLessEqual(button['x']+button['w'], width)
                    self.assertLessEqual(button['y']+button['h'], height)
                    for other in buttons:
                        if other is button:continue
                        overlap=(min(button['x']+button['w'],other['x']+other['w'])>max(button['x'],other['x']) and
                                 min(button['y']+button['h'],other['y']+other['h'])>max(button['y'],other['y']))
                        self.assertFalse(overlap, (button,other))
                    page.focusSlot(button['index'])
                    QTest.keyClick(view, Qt.Key_Return)
                    self.assertEqual(page.property('chosen'), RADIAL_DEFAULT[button['index']])
                QTest.keyClick(view, Qt.Key_5);QTest.keyClick(view, Qt.Key_Return)
                self.assertEqual(page.property('chosen'), 'emoji')
                QTest.keyClick(view, Qt.Key_Right);QTest.keyClick(view, Qt.Key_Return)
                self.assertEqual(page.property('chosen'), 'snippets')
            self.assertFalse(warnings, warnings)
            view.close();view.deleteLater();QTest.qWait(30)


class SettingsProcess(unittest.TestCase):
    setUpClass = classmethod(Settings.setUpClass.__func__)

    def test_settings_launches_once_and_accepts_navigation(self):
        from PySide6.QtDBus import QDBusConnection
        modules = ROOT / 'linux/share/monet/utilities'
        bus = QDBusConnection.sessionBus()
        self.assertFalse(bus.interface().isServiceRegistered(SERVICE).value())
        with tempfile.TemporaryDirectory() as folder:
            # Opening preferences may read layout, but must not run any action.
            helper = Path(folder) / 'monet-quick'
            helper.write_text('#!/usr/bin/python3\nprint("[]")\n')
            helper.chmod(0o755)
            child = subprocess.Popen([sys.executable,str(modules/'notch_settings.py'),str(modules),folder,'radial'],
                                     stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                for _ in range(100):
                    if bus.interface().isServiceRegistered(SERVICE).value():break
                    if child.poll() is not None:self.fail(child.communicate()[1])
                    QTest.qWait(30)
                self.assertTrue(bus.interface().isServiceRegistered(SERVICE).value())
                self.assertTrue(present('text-tools'))
                self.assertTrue(present('color-tools'))
                self.assertTrue(present('layout'))
                forwarded = subprocess.run([sys.executable,str(modules/'notch_settings.py'),str(modules),folder,'tools'],
                                           capture_output=True,text=True,timeout=10)
                self.assertEqual(forwarded.returncode,0,forwarded.stderr)
                self.assertIsNone(child.poll())
                self.assertFalse(QSettings('Monet','Utilities').contains('notchRadial'))
            finally:
                child.terminate()
                _, errors = child.communicate(timeout=10)
            self.assertNotIn('Traceback', errors)
            self.assertNotIn('ReferenceError', errors)

    def test_split_preview_bootstrap_loads_shared_dependencies_before_tool_pages(self):
        import shutil
        from PySide6.QtDBus import QDBusConnection
        modules=ROOT/'linux/share/monet/utilities'
        bus=QDBusConnection.sessionBus()
        with tempfile.TemporaryDirectory() as folder:
            private=Path(folder)/'preview';private.mkdir()
            for name in ('notch_settings.py','notch_settings_style.py','notch_settings_chrome.py','tool_pages.py','compact_system.py',
                         'notch_pages.py','notch_preferences.py','radial_actions.py','actions.py','links.py'):
                shutil.copy2(modules/name,private/name)
            helper=Path(folder)/'monet-quick';helper.write_text('#!/usr/bin/python3\nprint("{}")\n');helper.chmod(0o755)
            child=subprocess.Popen([sys.executable,str(private/'notch_settings.py'),str(modules),folder,'sound'],
                                   stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                for _ in range(100):
                    if bus.interface().isServiceRegistered(SERVICE).value():break
                    if child.poll() is not None:self.fail(child.communicate()[1])
                    QTest.qWait(30)
                self.assertTrue(bus.interface().isServiceRegistered(SERVICE).value())
                self.assertTrue(present('screenshot'))
                self.assertTrue(present('record'))
                QTest.qWait(60);self.assertIsNone(child.poll())
            finally:
                child.terminate();_,errors=child.communicate(timeout=10)
            self.assertNotIn('Traceback',errors)
