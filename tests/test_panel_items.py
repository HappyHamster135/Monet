"""Taskbar changes preserve identities and validate settings before crossing D-Bus."""
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import Mock
from . import test_settings_navigation as settings

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('panel_items', ROOT/'linux/share/monet/monet_runtime/panel_items.py')
items = importlib.util.module_from_spec(spec); spec.loader.exec_module(items)
if settings.QT:
    from PySide6.QtQml import QJSEngine


@unittest.skipUnless(settings.QT, 'Qt JavaScript engine')
class PanelItems(unittest.TestCase):
    setUpClass = classmethod(settings.SettingsNavigation.setUpClass.__func__)
    tearDownClass = classmethod(settings.SettingsNavigation.tearDownClass.__func__)

    def setUp(self):
        self.engine = QJSEngine()
        self.engine.evaluate('''
        var printed='', nextId=20, failedPlugin='', opened=0, reloaded=0;
        var config={}, widgets=[];
        var knownWidgetTypes=['org.monet.quick','org.monet.sound','org.monet.battery','org.monet.wifi'];
        function print(value) {printed=value;}
        function create(type,id,index,settings) {
            var w={type:type,id:id,index:index,values:settings||{},currentConfigGroup:[],
                readConfig:function(k,v){return this.values[k]===undefined?v:this.values[k]},
                writeConfig:function(k,v){this.values[k]=v},reloadConfig:function(){reloaded++},
                remove:function(){widgets=widgets.filter(x=>x.id!==id)},
                showConfigurationInterface:function(){opened=id}};
            widgets.push(w);
            w._index=index;
            Object.defineProperty(w, 'index', {get:function(){return this._index}, set:function(value){
                var order=widgets.slice().sort((a,b)=>a._index-b._index).filter(item=>item!==w);
                order.splice(Math.max(0,Math.min(order.length-1,value)),0,w); order.forEach((item,i)=>item._index=i);
            }});
            return w;
        }
        create('org.monet.quick',1,0);
        create('org.monet.sound',2,1);
        create('org.kde.plasma.icontasks',3,2,{launchers:['my-app.desktop']});
        create('org.kde.plasma.systemtray',4,3,{extraItems:['org.kde.plasma.battery','org.kde.plasma.networkmanagement','org.kde.plasma.notifications','custom.plugin'],shownItems:['my-app'],hiddenItems:['my-hidden-app']});
        var bar={currentConfigGroup:[], widgets:function(type){return widgets.filter(w=>!type||type===w.type)},
            widgetById:function(id){return widgets.find(w=>w.id===id)},
            addWidget:function(type){return type===failedPlugin ? null : create(type,nextId++,widgets.length)},
            readConfig:function(k,v){return config[k]===undefined?v:config[k]},writeConfig:function(k,v){config[k]=v},
            showConfigurationInterface:function(){opened=7}};
        function panelById(id){return id===7 ? bar : null;}
        ''')

    def call(self,*args):
        def bus(*command):
            value = self.engine.evaluate(command[-1])
            self.assertFalse(value.isError(), value.toString())
            return [self.engine.evaluate('printed').toString()]
        return items.command(['7', *map(str,args)],bus,ROOT/'linux/share')

    def js(self,source):
        return json.loads(self.engine.evaluate('JSON.stringify('+source+')').toString())

    def test_adding_an_existing_control_selects_it_without_duplicate_icons(self):
        before=self.js('widgets.length')
        result=self.call('add','org.monet.sound')
        self.assertTrue(result['ok']);self.assertEqual(result['selected'],2)
        self.assertEqual(self.js('widgets.length'),before)

    def test_live_options_reset_and_order_keep_app_pins(self):
        self.assertEqual(self.call()['items'][0]['settings']['tiles'],'network,bluetooth,night,quiet')
        self.assertTrue(self.call('set',1,'tiles','quiet,network,power')['ok'])
        self.assertEqual(self.call()['items'][0]['settings']['tiles'],'quiet,network,power')
        self.assertTrue(self.call('set',1,'showVolume','false')['ok'])
        self.assertFalse(self.call()['items'][0]['settings']['showVolume'])
        self.assertTrue(self.call('set',2,'showPercent','true')['ok'])
        self.assertFalse(self.call('set',2,'showLight','true')['ok'])
        self.assertTrue(self.call('move',2,'-1')['ok'])
        self.assertEqual(self.js('bar.widgetById(2).index'),0)
        self.assertTrue(self.call('reset',2)['ok'])
        self.assertFalse(self.js('bar.widgetById(2).values.showPercent'))
        self.assertEqual(self.js('bar.widgetById(3).values.launchers'),['my-app.desktop'])

    def test_drop_places_existing_widget_on_either_side_without_losing_settings(self):
        self.assertTrue(self.call('place', 1, 3, 'after')['ok'])
        self.assertEqual([r['id'] for r in self.call()['items']], [2, 3, 1, 4])
        self.assertTrue(self.call('place', 4, 2, 'before')['ok'])
        self.assertEqual([r['id'] for r in self.call()['items']], [4, 2, 3, 1])
        self.assertTrue(self.call('place', 3, 1, 'before')['ok'])
        self.assertEqual([r['id'] for r in self.call()['items']], [4, 2, 3, 1])
        self.assertTrue(self.call('place', 3, 3, 'after')['ok'])
        self.assertFalse(self.call('place', 3, 999, 'after')['ok'])
        self.assertEqual([r['id'] for r in self.call()['items']], [4, 2, 3, 1])
        self.assertEqual(self.js('bar.widgetById(3).values.launchers'), ['my-app.desktop'])
        self.assertTrue(self.call('set', 1, 'tiles', 'microphone,awake,power,network')['ok'])
        self.assertEqual(self.call()['items'][-1]['settings']['tiles'], 'microphone,awake,power,network')

    def test_edit_request_survives_until_editor_reads_it(self):
        self.assertTrue(self.call('edit',2)['ok'])
        self.assertEqual(self.js('opened'),7)
        self.assertEqual(self.call()['selected'],2)
        self.assertEqual(self.call()['selected'],0)

    def test_modernize_replaces_only_native_controls_and_keeps_app_tray(self):
        self.engine.evaluate("create('org.kde.plasma.battery',8,4)")
        result=self.call('modernize')
        self.assertTrue(result['ok'])
        types=[row['plugin'] for row in result['items']]
        self.assertNotIn('org.kde.plasma.battery',types)
        self.assertEqual(types.count('org.monet.battery'),1)
        self.assertIn('org.monet.wifi',types)
        self.assertIn('org.kde.plasma.systemtray',types)
        tray=self.js('bar.widgetById(4).values')
        self.assertEqual(tray['extraItems'],['org.kde.plasma.notifications','custom.plugin'])
        self.assertEqual(tray['shownItems'],['my-app'])
        self.assertIn('my-hidden-app',tray['hiddenItems'])
        self.assertTrue(self.call('modernize')['ok'])
        self.assertEqual(self.js("bar.widgets('org.monet.battery').length"),1)

    def test_unavailable_or_failed_replacement_does_not_remove_originals(self):
        self.engine.evaluate("create('org.kde.plasma.battery',8,4); failedPlugin='org.monet.wifi'")
        before=self.js('widgets.map(w=>w.id)')
        self.assertFalse(self.call('modernize')['ok'])
        self.assertEqual(self.js('widgets.map(w=>w.id)'),before)
        self.assertIn('org.kde.plasma.battery',self.js('bar.widgetById(4).values.extraItems'))
        self.engine.evaluate("failedPlugin='';knownWidgetTypes=[]")
        self.assertFalse(self.call('modernize')['ok'])
        self.assertEqual(self.js('widgets.map(w=>w.id)'),before)

    def test_invalid_input_never_calls_bus_and_missing_applet_is_safe(self):
        for args in [['7;bad'],['7','add','org.kde.anything'],['7','set','2','tiles','true'],
                     ['7','set','1','tiles','network,network'],['7','set','1','tiles','unknown'],
                     ['7','set','2','showPercent','arbitrary'],['7','move','2','10'],['7','place','2','3','outside'],['7','place','2','bad','before']]:
            with self.subTest(args=args):
                bus=Mock();self.assertFalse(items.command(args,bus,ROOT/'linux/share')['ok']);bus.assert_not_called()
        self.assertFalse(self.call('remove',900)['ok'])
        self.assertTrue(self.call('set',1,'tiles','')['ok'])
        self.assertEqual(self.call()['items'][0]['settings']['tiles'],'')


@unittest.skipUnless(settings.QT, 'Qt Quick input')
class PanelPicker(unittest.TestCase):
    setUpClass = classmethod(settings.SettingsNavigation.setUpClass.__func__)
    tearDownClass = classmethod(settings.SettingsNavigation.tearDownClass.__func__)

    def test_direct_drag_selects_inserts_cancels_and_restores_normal_clicks(self):
        from PySide6.QtCore import QObject, QPoint, Qt, QUrl
        from PySide6.QtQml import QQmlApplicationEngine
        from PySide6.QtTest import QTest
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            qml=Path(folder)/'picker.qml'
            qml.write_text('''
import QtQuick
import QtQuick.Window
import "'''+(ROOT/'linux/share/monet/panel').as_uri()+'''" as Editor
Window {
    id: window; width: vertical ? 100 : 400; height: vertical ? 400 : 100; visible: true
    property bool vertical: false
    property int picked: 0
    property bool popup: icon.expanded
    property var drops: []
    property bool editing: true
    property bool commitPending: false
    property var applets: [{id:11,pluginName:"org.monet.sound"},{id:22,pluginName:"org.monet.quick"}]
    Item {
        id: panelSurface; anchors.fill: parent
        Item { property QtObject containment: QtObject { function itemFor(applet) { return applet.id === 11 ? icon : second } } }
        Rectangle {
            id: icon; x:20; y:20; width:50; height:50; color:"teal"
            property bool expanded:false
            MouseArea { anchors.fill:parent; onClicked:icon.expanded=!icon.expanded }
        }
        Rectangle { id:second; x:window.vertical ? 20 : 180; y:window.vertical ? 180 : 20; width:50; height:50; color:"gold" }
    }
    Editor.PanelItemPicker {
        surface:panelSurface; applets:window.applets; editing:window.editing; selectedId:window.picked; commitPending:window.commitPending
        onSelected:id=>window.picked=id
        onReordered:(id,target,after)=>window.drops=window.drops.concat([[id,target,after]])
    }
}''')
            engine=QQmlApplicationEngine(); errors=[]
            engine.warnings.connect(lambda values:errors.extend(v.toString() for v in values))
            engine.load(QUrl.fromLocalFile(str(qml)))
            self.assertTrue(engine.rootObjects(),errors)
            window=engine.rootObjects()[0]; QTest.qWait(40)
            def find(name):
                def walk(item):
                    if item.objectName()==name: return item
                    for child in item.childItems():
                        found=walk(child)
                        if found is not None: return found
                return walk(window.contentItem())
            def drops(): return window.property('drops').toVariant()
            def begin(point):
                QTest.mousePress(window,Qt.LeftButton,Qt.NoModifier,QPoint(45,45))
                QTest.mouseMove(window,point,20)
                QTest.qWait(20)
            def release(point):
                QTest.mouseRelease(window,Qt.LeftButton,Qt.NoModifier,point); QTest.qWait(220)
            QTest.mouseClick(window,Qt.LeftButton,Qt.NoModifier,QPoint(45,45)); QTest.qWait(30)
            self.assertEqual(window.property('picked'),11)
            self.assertFalse(window.property('popup'))
            outline=window.findChild(QObject,'selectedPanelItemOutline')
            self.assertTrue(outline.property('visible')); self.assertEqual(outline.property('width'),48)
            self.assertIsNone(window.findChild(QObject,'panelDropMarker'))
            for point,after in [(QPoint(225,45),True),(QPoint(185,45),False)]:
                begin(point)
                held=find('panelDragPreview-11')
                neighbor=find('panelDragPreview-22')
                self.assertTrue(held.property('visible'))
                self.assertAlmostEqual(held.property('x'),point.x()-25,delta=1)
                QTest.qWait(150)
                self.assertAlmostEqual(neighbor.property('x'),20 if after else 180,delta=1)
                if after:
                    image=window.grabWindow()
                    self.assertEqual(image.pixelColor(point).name(),'#008080','The held widget is not rendered under the pointer')
                    self.assertEqual(image.pixelColor(45,45).name(),'#ffd700','The neighboring widget did not slide into the gap')
                self.assertEqual(len(drops()),0 if after else 1,'Saved order changed before release')
                release(point)
                self.assertEqual(drops()[-1],[11,22,after])
                self.assertIsNone(find('panelDragPreview-11'))
            begin(QPoint(225,45)); QTest.keyClick(window,Qt.Key_Escape); release(QPoint(225,45))
            self.assertEqual(len(drops()),2)
            begin(QPoint(225,45)); release(QPoint(225,120))
            self.assertEqual(len(drops()),2)
            window.setProperty('vertical',True); QTest.qWait(30)
            begin(QPoint(45,225)); release(QPoint(45,225)); self.assertEqual(drops()[-1],[11,22,True])
            begin(QPoint(45,185)); release(QPoint(45,185)); self.assertEqual(drops()[-1],[11,22,False])
            window.setProperty('vertical',False); QTest.qWait(30)
            begin(QPoint(225,45)); window.setProperty('commitPending',True); release(QPoint(225,45))
            settled=find('panelDragPreview-11')
            self.assertIsNotNone(settled,'Preview disappeared while the layout was being saved')
            self.assertAlmostEqual(settled.property('x'),180,delta=1)
            window.setProperty('commitPending',False); QTest.qWait(220)
            self.assertIsNone(find('panelDragPreview-11'))
            window.setProperty('editing',False)
            QTest.mouseClick(window,Qt.LeftButton,Qt.NoModifier,QPoint(45,45)); QTest.qWait(30)
            self.assertTrue(window.property('popup'))
            window.close(); engine.deleteLater(); QTest.qWait(20)
            self.assertFalse(errors,errors)
