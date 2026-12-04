"""Blank-surface dragging must leave native controls and rows interactive."""
import ast
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'requires the native Qt test runtime')
class WindowDragging(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtQml import QQmlApplicationEngine
        cls.app = QGuiApplication.instance() or QGuiApplication([])
        tree = ast.parse((ROOT / 'image/task-manager/patch.py').read_text())
        insertion = next(n.args[1].value for n in ast.walk(tree) if isinstance(n, ast.Call)
                         and isinstance(n.func, ast.Name) and n.func.id == 'replace'
                         and isinstance(n.args[0], ast.Constant) and n.args[0].value == '    id: app\n')
        qml = '''import QtQuick
import QtQuick.Controls
import QtQuick.Templates as T
import QtQuick.Window
import Qt.labs.qmlmodels
ApplicationWindow {
''' + insertion + '''
 width: 800; height: 600; visible: true
 property QtObject pageStack: QtObject { property QtObject currentItem: QtObject { property bool edit: false } }
 property int clicks: 0
 Item { id: globalDrawer; property Item contentItem: Item { parent: globalDrawer; anchors.fill: parent }; x: 0; width: 100; height: 600 }
 Button { x: 150; y: 20; width: 140; height: 40; text: "Button"; onClicked: app.clicks++ }
 TextField { objectName: "field"; x: 150; y: 80; width: 200; height: 40 }
 Slider { x: 150; y: 140; width: 200; height: 40 }
 Flickable { x: 150; y: 220; width: 220; height: 150; contentWidth: 220; contentHeight: 150
  MouseArea { anchors.fill: parent }
  Button { x: 10; y: 10; width: 120; height: 30; text: "Nested"; onClicked: app.clicks++ }
 }
 TableView { x: 450; y: 20; width: 300; height: 280; clip: true
  model: TableModel { TableModelColumn { display: "name" }
  rows: [{name:"One"},{name:"Two"}] }
  delegate: Rectangle { implicitWidth: 280; implicitHeight: 40; color: "gray" }
 }
 ListView { x: 450; y: 340; width: 300; height: 200; model: 2; clip: true
  delegate: Rectangle { width: 280; height: 40; color: "gray" }
 }
 Item { x: 150; y: 400; width: 0; height: 0
  Button { width: 180; height: 40; text: "Overflow action"; onClicked: app.clicks++ }
 }
 Item { x: 450; y: 550; width: 200; height: 10; clip: true
  Button { y: 15; width: 180; height: 30; text: "Clipped action"; onClicked: app.clicks++ }
 }
}'''
        cls.engine = QQmlApplicationEngine()
        errors = []
        cls.engine.warnings.connect(lambda warnings: errors.extend(str(w) for w in warnings))
        cls.engine.loadData(qml.encode())
        assert cls.engine.rootObjects(), 'Native drag component failed to load: ' + str(errors)
        cls.window = cls.engine.rootObjects()[0]
        from PySide6.QtTest import QTest
        QTest.qWait(150)

    def press(self, x, y, expected):
        from PySide6.QtCore import QPoint, Qt, QObject
        from PySide6.QtTest import QTest
        QTest.mousePress(self.window, Qt.LeftButton, Qt.NoModifier, QPoint(x, y))
        self.app.processEvents()
        surfaces = self.window.findChildren(QObject, 'monetWindowBackgroundDrag')
        pressed = any(s.property('pressed') for s in surfaces)
        QTest.mouseRelease(self.window, Qt.LeftButton, Qt.NoModifier, QPoint(x, y))
        self.assertEqual(pressed, expected, (x, y))

    def test_blank_surfaces_take_the_press(self):
        for point in [(50, 450), (400, 550), (200, 320), (550, 240), (550, 480), (500, 580)]:
            with self.subTest(point=point): self.press(*point, True)

    def test_controls_rows_and_nested_controls_keep_the_press(self):
        before = self.window.property('clicks')
        for point in [(200, 40), (200, 100), (200, 160), (200, 245), (550, 40), (550, 360), (200, 420)]:
            with self.subTest(point=point): self.press(*point, False)
        self.assertEqual(self.window.property('clicks') - before, 3)
