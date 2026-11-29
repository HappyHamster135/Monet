import QtQuick
import QtQuick.Window
import org.kde.kirigami as Kirigami

// Compact panel controls only. Popups, apps and colorful artwork keep their
// own palette. A missing or unavailable sampler falls back to the theme.
Item {
    id: ink
    visible: false
    property Item target: parent
    property QtObject backend: null
    readonly property bool available: backend !== null
    readonly property bool preferenceEnabled: backend?.enabled ?? false
    readonly property bool glass: backend?.glass ?? false
    readonly property bool adaptive: backend?.ready ?? false
    property color text: adaptive ? (backend.light ? "#F6F3ED" : "#22211F") : Kirigami.Theme.textColor
    readonly property color secondary: Qt.rgba(text.r,text.g,text.b,adaptive ? 0.86 : 0.62)
    readonly property color shadow: adaptive ? (backend.light ? "#66000000" : "#44FFFFFF") : "transparent"
    function setEnabled(value) { if(backend) backend.enabled=value }
    Behavior on text { ColorAnimation { duration: Math.min(160,Kirigami.Units.longDuration) } }
    Component.onCompleted: {
        try {
            backend=Qt.createQmlObject('import QtQuick; import "file://@DATADIR@/monet/contrast/client" as Native; Native.PanelContrast {}',ink,"MonetGlassContrast")
            backend.surface=Qt.binding(() => ink.target?.Window.window || null)
        } catch (error) { backend=null }
    }
}
