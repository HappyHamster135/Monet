import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.ksysguard.process as Process
import "../../../org.monet.performance/contents/ui" as Performance
import "../../../org.monet.performance/contents/ui/appnames.js" as Names

// Native Applications stays responsible for process metrics and accounting.
// Supplement it with actual open windows when their app has no native row.
ColumnLayout {
    id: open
    objectName: "monetOpenWindows"
    property Item table
    property QtObject names
    property bool active: false
    property var rows: []
    readonly property var windows: Names.missingWindows(Performance.MonitorWindows.windows, rows,
        table && table.filterString !== undefined ? table.filterString : "")
    readonly property QtObject source: table ? table.sourceModel : null
    visible: windows.length > 0
    Layout.fillWidth: true
    spacing: Kirigami.Units.smallSpacing

    function refresh() {
        if (!active || !source) return
        const attributes = source.enabledAttributes || []
        const nameColumn = attributes.indexOf("appName"), menuColumn = attributes.indexOf("menuId")
        const snapshot = []
        if (nameColumn >= 0) {
            for (let row = 0; row < source.rowCount(); ++row) {
                const index = source.index(row, nameColumn)
                const name = String(source.data(index, Qt.UserRole) || "")
                const menu = menuColumn >= 0 ? source.data(source.index(row, menuColumn), Qt.UserRole) : ""
                snapshot.push({name: name, key: names ? names.key(name, menu) : menu || name,
                    pids: source.data(index, Process.ProcessDataModel.PIDs) || []})
            }
        }
        rows = snapshot
    }
    Component.onCompleted: refresh()
    onActiveChanged: if (active) refresh()
    onSourceChanged: Qt.callLater(refresh)
    Connections {
        target: open.source
        ignoreUnknownSignals: true
        function onDataChanged() { later.restart() }
        function onRowsInserted() { later.restart() }
        function onRowsRemoved() { later.restart() }
        function onModelReset() { later.restart() }
        function onLayoutChanged() { later.restart() }
        function onEnabledAttributesChanged() { later.restart() }
    }
    Timer { id: later; interval: 50; onTriggered: open.refresh() }
    Kirigami.Separator { Layout.fillWidth: true }
    Label {
        Layout.fillWidth: true
        text: i18nd("monet", "Other open apps")
        font.bold: true
        wrapMode: Text.Wrap
    }
    ScrollView {
        Layout.fillWidth: true
        Layout.preferredHeight: Math.min(list.contentHeight, 180)
        clip: true
        ListView {
            id: list; objectName: "openApplicationsList"
            model: open.windows
            spacing: Kirigami.Units.smallSpacing
            boundsBehavior: Flickable.StopAtBounds
            delegate: RowLayout {
                id: row
                required property var modelData
                width: list.width
                spacing: Kirigami.Units.smallSpacing
                Kirigami.Icon {
                    source: row.modelData.icon || "application-x-executable"
                    Layout.preferredWidth: Kirigami.Units.iconSizes.smallMedium
                    Layout.preferredHeight: Layout.preferredWidth
                    animated: false
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 0
                    Label {
                        objectName: "openApplicationName"
                        Layout.fillWidth: true
                        text: row.modelData.appName || row.modelData.appId || row.modelData.title || i18nd("monet", "Application")
                        textFormat: Text.PlainText; elide: Text.ElideRight
                    }
                    Label {
                        Layout.fillWidth: true
                        text: row.modelData.title + (row.modelData.minimized ? " · " + i18nd("monet", "Minimized") : "")
                        textFormat: Text.PlainText; elide: Text.ElideRight
                        font: Kirigami.Theme.smallFont
                    }
                }
                Button {
                    objectName: "switchOpenApplication"
                    text: i18nd("monet", "Switch to")
                    enabled: !!row.modelData.key
                    Accessible.name: text + " · " + (row.modelData.title || row.modelData.appName)
                    onClicked: Performance.MonitorWindows.act(row.modelData.key, false)
                }
                ToolButton {
                    objectName: "closeOpenApplication"
                    icon.name: "window-close"
                    text: i18nd("monet", "Close window")
                    display: AbstractButton.IconOnly
                    enabled: !!row.modelData.key
                    Accessible.name: text + " · " + (row.modelData.title || row.modelData.appName)
                    ToolTip.visible: hovered || activeFocus
                    ToolTip.text: text
                    onClicked: Performance.MonitorWindows.act(row.modelData.key, true)
                }
            }
        }
    }
}
