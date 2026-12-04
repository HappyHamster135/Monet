pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasma5support as P5

PlasmoidItem {
    id: applet
    Plasmoid.backgroundHints: PlasmaCore.Types.NoBackground
    // The top-edge face must receive input across the panel's theme margins.
    Plasmoid.constraintHints: scene.ownEdge ? PlasmaCore.Applet.CanFillArea : PlasmaCore.Applet.NoHint
    fullRepresentation: Item {}
    preferredRepresentation: compactRepresentation
    compactRepresentation: Loader {
        sourceComponent: scene.compactRepresentation
        Layout.minimumWidth: item?.Layout.minimumWidth ?? implicitWidth
        Layout.maximumWidth: item?.Layout.maximumWidth ?? implicitWidth
        Layout.minimumHeight: item?.Layout.minimumHeight ?? implicitHeight
        Layout.maximumHeight: item?.Layout.maximumHeight ?? implicitHeight
    }
    toolTipMainText: ""
    toolTipSubText: ""
    onExpandedChanged: if (expanded) { expanded = false; scene.openPill() }
    Plasmoid.contextualActions: [
        PlasmaCore.Action {
            text: i18n("Notch & Tools settings…"); icon.name: "configure"
            onTriggered: scene.openNotchSettings()
        },
        PlasmaCore.Action {
            text: i18n("Edit notch…"); icon.name: "configure"
            onTriggered: scene.editPanel()
        }
    ]
    NotchView {
        id: scene
        configuration: Plasmoid.configuration
        widgetId: String(Plasmoid.id)
        containment: Plasmoid.containment
        location: Plasmoid.location
        compactRepresentationItem: applet.compactRepresentationItem?.item ?? null
        function editPanel() {
            collapse()
            editRunner.connectSource("@LIBEXECDIR@/monet-quick panel-configure " + Plasmoid.containment.id)
        }
    }
    // Keep the context action's process source outside the shared page scene.
    P5.DataSource { id: editRunner; engine: "executable"; connectedSources: []
        onNewData: (source, data) => disconnectSource(source) }
}
