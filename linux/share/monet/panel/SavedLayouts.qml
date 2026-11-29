import QtQuick
import QtQuick.Controls as C
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

ColumnLayout {
    id: view
    required property QtObject history
    spacing: 14
    component Label: C.Label { Layout.fillWidth: true; Layout.minimumWidth: 0; wrapMode: Text.Wrap }
    component Button: C.Button {
        id: button
        property bool primary: false
        Layout.minimumWidth: 0; padding: 12; Accessible.name: text
        background: Rectangle {
            radius: 12
            color: button.primary ? Kirigami.Theme.highlightColor : Qt.rgba(0.5,0.5,0.5,button.down ? 0.22 : button.hovered ? 0.15 : 0.085)
            opacity: button.enabled ? 1 : 0.45
            border.width: button.visualFocus ? 2 : 0; border.color: Kirigami.Theme.highlightColor
        }
        contentItem: C.Label {
            text: button.text; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
            color: button.primary ? Kirigami.Theme.highlightedTextColor : Kirigami.Theme.textColor
            opacity: button.enabled ? 1 : 0.45; elide: Text.ElideRight
        }
    }
    function itemName(plugin) {
        const names = {quick:qsTr("Quick Settings"),sound:qsTr("Sound"),battery:qsTr("Battery"),wifi:qsTr("Network"),
            bluetooth:qsTr("Bluetooth"),brightness:qsTr("Brightness"),nightlight:qsTr("Night Light"),quiet:qsTr("Do Not Disturb"),
            menu:qsTr("Menu"),clock:qsTr("Clock"),games:qsTr("Games"),notch:qsTr("Notch"),system:qsTr("System"),
            icontasks:qsTr("Apps"),taskmanager:qsTr("Apps"),systemtray:qsTr("Background apps"),marginsseparator:qsTr("Divider"),
            panelspacer:qsTr("Space"),trash:qsTr("Trash")}
        const id = plugin.replace("org.monet.","").replace("org.kde.plasma.","")
        return names[id] || id
    }
    Label { text: qsTr("Saved layouts"); font.pointSize: Kirigami.Theme.defaultFont.pointSize * 1.6; font.family: "Fraunces 72pt SuperSoft" }
    Label { text: qsTr("Keep your taskbars, notch and Quick Settings together. Preview a layout before applying it. You can undo the change."); opacity: 0.7 }
    C.Pane {
        Layout.fillWidth: true; padding: 14
        background: Rectangle { color: Qt.rgba(0.5,0.5,0.5,0.08); radius: 16 }
        contentItem: ColumnLayout {
            Label { text: qsTr("Save this desktop"); font.bold: true }
            RowLayout {
                Layout.fillWidth: true
                C.TextField { id: name; objectName: "layoutName"; Layout.fillWidth: true; Layout.minimumWidth: 0
                    placeholderText: qsTr("Layout name"); maximumLength: 64; padding: 12
                    background: Rectangle { radius: 10; color: Kirigami.Theme.backgroundColor
                        border.width: name.activeFocus ? 2 : 1
                        border.color: name.activeFocus ? Kirigami.Theme.highlightColor : Qt.rgba(0.5,0.5,0.5,0.18) } Accessible.name: qsTr("Layout name")
                    onAccepted: if (text.trim() && !view.history.busy) view.history.save(text.trim()) }
                Button { text: qsTr("Save"); primary: true; objectName: "saveDesktopLayout"; enabled: name.text.trim().length > 0 && !view.history.busy
                    onClicked: view.history.save(name.text.trim()) }
            }
        }
    }
    Repeater {
        model: view.history.layouts
        C.Pane {
            id: card
            required property var modelData
            Layout.fillWidth: true; padding: 14
            background: Rectangle { radius: 16; color: Qt.rgba(0.5,0.5,0.5,0.06)
                border.width: view.history.previewId === card.modelData.id ? 1 : 0; border.color: Kirigami.Theme.highlightColor }
            contentItem: ColumnLayout {
                RowLayout {
                    Layout.fillWidth: true
                    ColumnLayout {
                        Layout.fillWidth: true; Layout.minimumWidth: 0
                        Label { text: card.modelData.name; font.bold: true; textFormat: Text.PlainText }
                        Label { text: card.modelData.description; opacity: 0.7; textFormat: Text.PlainText }
                    }
                    Button { text: qsTr("Preview"); enabled: !view.history.busy
                        Accessible.name: qsTr("Preview %1").arg(card.modelData.name)
                        onClicked: view.history.request("preview",card.modelData.id) }
                }
                ColumnLayout {
                    visible: view.history.previewId === card.modelData.id && view.history.preview.length > 0
                    Layout.fillWidth: true; spacing: 10
                    Repeater {
                        model: view.history.previewId === card.modelData.id ? view.history.preview : []
                        ColumnLayout {
                            id: panel
                            required property var modelData
                            Layout.fillWidth: true
                            Label { text: panel.modelData.screen + " · " + panel.modelData.edge + " · " + panel.modelData.height + " px"; opacity: 0.7 }
                            Flow {
                                Layout.fillWidth: true; spacing: 5
                                Repeater {
                                    model: panel.modelData.items
                                    C.Label { required property string modelData
                                        text: view.itemName(modelData); padding: 8; width: Math.min(implicitWidth, parent.width); elide: Text.ElideRight
                                        background: Rectangle { radius: 8; color: Qt.rgba(0.5,0.5,0.5,0.12) } }
                                }
                            }
                        }
                    }
                    RowLayout {
                        Button { text: qsTr("Apply layout"); primary: true; Layout.fillWidth: true; objectName: "applySavedLayout"; enabled: !view.history.busy
                            onClicked: view.history.request("apply",card.modelData.id) }
                        Button { visible: !card.modelData.preset; Layout.fillWidth: true; text: qsTr("Delete…"); enabled: !view.history.busy
                            onClicked: { removeDialog.layoutId = card.modelData.id; removeDialog.layoutName = card.modelData.name; removeDialog.open() } }
                    }
                }
            }
        }
    }
    C.Dialog {
        id: removeDialog
        property string layoutId: ""
        property string layoutName: ""
        title: qsTr("Delete saved layout?")
        parent: C.Overlay.overlay; anchors.centerIn: parent
        width: Math.min(360,parent.width-32)
        standardButtons: C.Dialog.Cancel | C.Dialog.Ok
        contentItem: C.Label { text: qsTr("Delete “%1” from your saved layouts? Your current desktop stays as it is.").arg(removeDialog.layoutName); wrapMode: Text.Wrap }
        onAccepted: view.history.request("delete",layoutId)
    }
}
