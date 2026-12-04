// The standalone notch overlays windows; its invisible host must not reserve
// a full-width strip of the desktop, including after edit-mode/layout restores.
import QtQuick
import org.kde.plasma.shell

QtObject {
    id: policy
    property var panel: null
    property bool standalone: false
    function syncInput() {
        // Plasma versions without resize-mask refresh retain the old clickable
        // width when a content-sized panel grows. Update once layout settles.
        if (!standalone || !panel) return
        if (typeof panel.updateMask === "function") panel.updateMask()
        // Older Plasma exposes the background notification, but keeps its mask
        // updater private. That notification refreshes the same native region
        // without toggling the background or changing a saved panel preference.
        else if (typeof panel.backgroundHintsChanged === "function") panel.backgroundHintsChanged()
    }
    function sync() {
        if (standalone && panel && panel.visibilityMode !== undefined
                && panel.visibilityMode !== Panel.WindowsGoBelow)
            panel.visibilityMode = Panel.WindowsGoBelow
    }
    onPanelChanged: { sync(); Qt.callLater(syncInput) }
    onStandaloneChanged: { sync(); Qt.callLater(syncInput) }
    Component.onCompleted: sync()
    property Connections changes: Connections {
        target: policy.standalone ? policy.panel : null
        ignoreUnknownSignals: true
        function onVisibilityModeChanged() { policy.sync() }
        function onWidthChanged() { Qt.callLater(policy.syncInput) }
        function onHeightChanged() { Qt.callLater(policy.syncInput) }
    }
}
