"""Only standalone notch hosts avoid reserving the desktop's top edge."""
from pathlib import Path
import unittest
try:
    from PySide6.QtCore import QObject, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlComponent, QQmlEngine
except ImportError as error:
    raise unittest.SkipTest("requires PySide6 and the desktop runtime") from error

UI=Path(__file__).resolve().parents[1]/'linux/share/plasma/plasmoids/org.monet.notch/contents/ui'


class PanelPolicy(unittest.TestCase):
    def test_existing_and_restored_notches_overlay_but_shared_panels_keep_their_mode(self):
        app=QGuiApplication.instance() or QGuiApplication([])
        engine=QQmlEngine();component=QQmlComponent(engine)
        component.setData(('''import QtQuick
import org.kde.plasma.shell
import "'''+UI.as_uri()+'''" as Monet
Item {
    property alias standalone: policy.standalone
    property int overlayMode: Panel.WindowsGoBelow
    QtObject { id: host; objectName: "host"; property int visibilityMode: Panel.NormalPanel }
    Monet.NotchPanelPolicy { id: policy; panel: host; standalone: false }
}''').encode(),QUrl())
        root=component.create()
        self.assertIsNotNone(root,[e.toString() for e in component.errors()])
        host=root.findChild(QObject,'host')
        self.assertEqual(host.property('visibilityMode'),0)
        root.setProperty('standalone',True)
        self.assertEqual(host.property('visibilityMode'),root.property('overlayMode'))
        # A restored old layout or an editor must not reintroduce the gap.
        host.setProperty('visibilityMode',0)
        self.assertEqual(host.property('visibilityMode'),root.property('overlayMode'))
        root.setProperty('standalone',False)
        host.setProperty('visibilityMode',0)
        self.assertEqual(host.property('visibilityMode'),0)
        root.deleteLater();app.processEvents()
