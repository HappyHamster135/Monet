// Created in the lifetime of the panel/desktop, never in a temporary popup.
import QtQuick
Item {
    id: host
    visible: false
    objectName: "monetEditorHost"
    Loader { id: layoutState; active: false; source: "NativeLayoutState.qml" }
    function prepareHistory(applet) {
        layoutState.active = true
        if (layoutState.item) layoutState.item.applet = applet
    }
    LayoutHistory {
        id: history
        helper: "@LIBEXECDIR@/monet-quick"
        watching: !!host.panelWindow?.visible || !!host.widgetWindow?.visible
        suspended: !!host.panelWindow?.historyBusy
    }
    property var panelWindow: null
    property var widgetWindow: null
    property int panelRequestSerial: 0
    property Component panelFactory: Component { PanelEditorWindow {} }
    property Component widgetFactory: Component { WidgetEditorWindow {} }
    function openPanel(panel, plasmoid, page) {
        if (panelWindow?.closingPending) panelWindow.completeClose()
        prepareHistory(plasmoid)
        if (!panelWindow && !widgetWindow) history.start()
        plasmoid.corona.editMode = true
        const request = ++panelRequestSerial
        if (!panelWindow) panelWindow = panelFactory.createObject(host, {panel: panel, plasmoid: plasmoid, pageSource: page, openingRequest: request})
        else { panelWindow.openingRequest = request; panelWindow.editPanel(panel, plasmoid, page) }
        if (!panelWindow || !panelWindow.contentReady) {
            if (panelWindow) panelWindow.destroy()
            panelWindow = null
            return false
        }
        panelWindow.present()
        return true
    }
    function finishPanelRequest(request) {
        if (panelWindow?.openingRequest === request && !panelWindow.closingPending)
            panelWindow.completeRequest()
    }
    function openWidgets(containment, desktopRoot, timer, page) {
        if (widgetWindow?.closingPending) widgetWindow.completeClose()
        prepareHistory(containment)
        if (!widgetWindow && !panelWindow) history.start()
        if (!widgetWindow) widgetWindow = widgetFactory.createObject(host, {
            containment: containment, desktopRoot: desktopRoot, pendingUninstallTimer: timer, pageSource: page})
        else widgetWindow.containment = containment
        if (!widgetWindow || !widgetWindow.contentReady) {
            if (widgetWindow) widgetWindow.destroy()
            widgetWindow = null
            return false
        }
        widgetWindow.present()
        return true
    }
}
