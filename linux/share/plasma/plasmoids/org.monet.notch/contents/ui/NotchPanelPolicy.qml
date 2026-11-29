// The standalone notch overlays windows; its invisible host must not reserve
// a full-width strip of the desktop, including after edit-mode/layout restores.
import QtQuick
import org.kde.plasma.shell

QtObject {
    id: policy
    property var panel: null
    property bool standalone: false
    function sync() {
        if (standalone && panel && panel.visibilityMode !== undefined
                && panel.visibilityMode !== Panel.WindowsGoBelow)
            panel.visibilityMode = Panel.WindowsGoBelow
    }
    onPanelChanged: sync()
    onStandaloneChanged: sync()
    Component.onCompleted: sync()
    property Connections changes: Connections {
        target: policy.standalone ? policy.panel : null
        ignoreUnknownSignals: true
        function onVisibilityModeChanged() { policy.sync() }
    }
}
