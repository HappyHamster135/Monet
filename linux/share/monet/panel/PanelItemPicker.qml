import QtQuick
import org.kde.kirigami as Kirigami

// Own the edit gesture so it also works with a standalone editor window.
// Normal applet interaction resumes immediately when editing ends.
Item {
    id: picker
    required property Item surface
    required property var applets
    property bool editing: false
    property bool commitPending: false
    property int selectedId: 0
    readonly property var selectedApplet: Array.from(applets || []).find(applet => applet.id === selectedId) || null
    readonly property Item selectedItem: selectedApplet && containmentItem ? containmentItem.itemFor(selectedApplet) : null
    signal selected(int appletId)
    signal reordered(int appletId, int targetId, bool after)
    parent: surface
    anchors.fill: parent
    z: 100000
    visible: editing
    readonly property var containmentItem: surface.children.find(child => child.containment)?.containment || null
    // Parent to the live applet so movement, scaling and reordering update the
    // outline in the same frame. No polling and no padded panel-size rectangle.
    Rectangle {
        objectName: "selectedPanelItemOutline"
        parent: picker.selectedItem || picker
        anchors.fill: parent
        anchors.margins: 1
        visible: picker.editing && !!picker.selectedItem
        z: 100001
        radius: Math.min(10, height / 2)
        color: "transparent"
        border.width: 2
        border.color: Kirigami.Theme.highlightColor
    }
    PanelItemDragArea {
        anchors.fill: parent
        enabled: picker.editing
        commitPending: picker.commitPending
        vertical: picker.height > picker.width
        entries: Array.from(picker.applets || []).filter(a => a.pluginName !== "org.monet.notch")
            .map(a => ({id:a.id, item:picker.containmentItem?.itemFor(a)}))
        onChosen: id => picker.selected(id)
        onReordered: (id, target, after) => picker.reordered(id, target, after)
    }
}
