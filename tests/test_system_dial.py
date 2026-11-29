"""System readings settle between samples instead of redrawing the desktop."""
import os
from pathlib import Path
import tempfile
import unittest

try:
    from PySide6.QtCore import QObject, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuick import QQuickWindow
    from PySide6.QtTest import QSignalSpy, QTest
except ImportError:
    QGuiApplication = None

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(QGuiApplication, "requires Qt Quick and Kirigami")
class SystemDial(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        os.environ.setdefault("QT_QUICK_BACKEND", "software")
        cls.app = QGuiApplication.instance() or QGuiApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        source = (ROOT / "linux/share/plasma/plasmoids/org.monet.system/contents/ui/main.qml").read_text()
        # Use the actual inline component; only the unrelated sensor backend
        # and Plasma containment are replaced by controllable fixture inputs.
        dial = source[source.index("    component Dial:"):source.index("    fullRepresentation: Item")]
        self.errors = []
        self.engine = QQmlApplicationEngine()
        self.engine.warnings.connect(lambda messages: self.errors.extend(m.toString() for m in messages))
        self.temp = tempfile.TemporaryDirectory(prefix="monet-system-dial-")
        self.addCleanup(self.temp.cleanup)
        fixture = Path(self.temp.name) / "SystemDialFixture.qml"
        fixture.write_text('''import QtQuick
import QtQuick.Layouts
import QtQuick.Shapes
import org.kde.kirigami as Kirigami
Window {
    id:root; width:200; height:160; visible:true
    property bool dashboardSampling:true
    function i18nc(context, text, value) { return text.replace("%1", value) }
    function i18nd(domain, text) { return text }
''' + dial + '''
    Dial { objectName:"reading"; width:180; value:70.1; available:true
        label:"Processor"; detail:"50°"; ink:"#eeeeee"; dim:"#aaaaaa"; lily:"#4db4a0" }
}''')
        self.engine.load(QUrl.fromLocalFile(str(fixture)))
        self.assertTrue(self.engine.rootObjects(), self.errors)
        self.window = self.engine.rootObjects()[0]
        self.dial = self.window.findChild(QObject, "reading")
        QTest.qWait(800)
        self.addCleanup(self.close)

    def close(self):
        self.window.close()
        self.engine.deleteLater()
        QTest.qWait(20)
        self.assertFalse(self.errors, "\n".join(self.errors))

    def test_changes_below_display_precision_leave_the_arc_still(self):
        changes = QSignalSpy(self.dial.shownChanged)
        self.dial.setProperty("value", 70.4)
        QTest.qWait(250)
        self.assertEqual(changes.count(), 0)
        self.assertEqual(self.dial.property("shown"), 70)

    def test_a_new_reading_settles_promptly_and_stays_still(self):
        changes = QSignalSpy(self.dial.shownChanged)
        self.dial.setProperty("value", 91.2)
        QTest.qWait(250)
        self.assertEqual(self.dial.property("shown"), 91)
        count = changes.count()
        QTest.qWait(300)
        self.assertEqual(changes.count(), count)
        self.dial.setProperty("value", 120)
        QTest.qWait(250)
        self.assertEqual(self.dial.property("shown"), 100)

    def test_hidden_or_inactive_readings_do_not_start_animations(self):
        for key in ("hidden", "inactive"):
            with self.subTest(key=key):
                if key == "hidden":
                    self.dial.setProperty("visible", False)
                else:
                    self.dial.setProperty("visible", True)
                    self.window.setProperty("dashboardSampling", False)
                self.dial.setProperty("value", 20 if key == "hidden" else 40)
                self.assertEqual(self.dial.property("shown"), 20 if key == "hidden" else 40)
                changes = QSignalSpy(self.dial.shownChanged)
                QTest.qWait(250)
                self.assertEqual(changes.count(), 0)
