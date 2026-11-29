import QtQuick
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasma5support as P5Support

PlasmaCore.Action {
    id: action
    required property var applet
    required property string helper
    text: i18nd("monet", "Customize this item…")
    icon.name: "configure"
    visible: !!applet.containment && [1,128].includes(applet.containment.containmentType)
    onTriggered: runner.connectSource(helper + " panel-items " + applet.containment.id + " edit " + applet.id)
    property QtObject runner: P5Support.DataSource {
        engine: "executable"
        onNewData: (source,data) => disconnectSource(source)
    }
}
