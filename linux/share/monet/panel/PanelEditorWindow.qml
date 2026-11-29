import QtQuick
EditorAppWindow {
    id: window
    required property QtObject panel
    required property QtObject plasmoid
    readonly property bool contentReady: page.status === Loader.Ready
    required property url pageSource
    property QtObject layoutHistory: history
    readonly property bool historyBusy: !!page.item?.historyBusy
    property QtObject configDialog: window
    property int openingRequest: 0
    property bool requestDismissed: false
    function settleRequest() {
        requestDeadline.stop()
        if (closingPending || !openingRequest) return
        openingRequest = 0
        requestDismissed = false
        plasmoid.corona.editMode = true
    }
    function completeRequest() {
        requestDismissed = true
        if (active) settleRequest()
        else { requestActivate(); requestDeadline.restart() }
    }
    onActiveChanged: if (active && requestDismissed) settleRequest()
    Timer { id: requestDeadline; interval: 1000; onTriggered: window.settleRequest() }
    property QtObject panelConfiguration: QtObject {
        property QtObject panelRulerView: QtObject { property bool visible: false }
    }
    geometryKey: "Panel-" + plasmoid.id
    initialScreenName: panel.screenToFollow?.name || ""
    title: i18nd("monet", "Desktop layout")
    function editPanel(nextPanel, nextPlasmoid, source) {
        const notch = Array.from(nextPlasmoid.applets || []).some(a => a.pluginName === "org.monet.notch")
        // A notch on this screen belongs to the same desktop editor. Retain the
        // taskbar context so switching back does not open a second window.
        if (nextPlasmoid === plasmoid || (notch && nextPanel.screenToFollow === panel.screenToFollow)) {
            page.item?.selectPage?.(notch ? 3 : 5)
            if (!notch) page.item?.refreshRequestedItem?.()
            return
        }
        page.source = ""
        panel = nextPanel
        plasmoid = nextPlasmoid
        pageSource = source
        page.setSource(source, {panelConfiguration: window.panelConfiguration})
    }
    function showAddWidgetDialog() { plasmoid.internalAction("add widgets")?.trigger() }
    function finishEditing() { plasmoid.corona.editMode = false; close() }
    Connections {
        target: window.plasmoid.corona
        // Plasma clears edit mode when its temporary configuration popup loses
        // focus. That handoff must not close the managed editor it just opened.
        function onEditModeChanged() { if (!window.plasmoid.corona.editMode && !window.openingRequest) window.close() }
    }
    onFinished: {
        if (host.panelWindow === window) host.panelWindow = null
        if (plasmoid?.corona.editMode) plasmoid.corona.editMode = false
        Qt.callLater(window.destroy)
    }
    Loader {
        id: page
        anchors.fill: parent
        onLoaded: item.panelConfiguration = window.panelConfiguration
        // Required properties must be supplied before construction.
        Component.onCompleted: setSource(window.pageSource, {panelConfiguration: window.panelConfiguration})
    }
}
