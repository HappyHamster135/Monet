import QtQuick
import QtQuick.Window
import QtQuick.Layouts

Window {
    id: overlay
    objectName: "notificationPositionOverlay"
    required property var tone
    property int horizontal: 6000
    property int vertical: 0
    signal chosen(int horizontal, int vertical)
    flags: Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
    modality: Qt.ApplicationModal
    color: "#18000000"
    title: i18n("Move notification preview")
    function open() {
        width = screen.width
        height = screen.height
        preview.x = Math.max(8, Math.min(width - preview.width - 8, horizontal / 10000 * width))
        preview.y = Math.max(8, Math.min(height - preview.height - 8, vertical / 10000 * height))
        showFullScreen()
        requestActivate()
        canvas.forceActiveFocus()
    }
    onWidthChanged: if (visible) fit()
    onHeightChanged: if (visible) fit()
    function fit() {
        preview.x = Math.max(8, Math.min(width - preview.width - 8, preview.x))
        preview.y = Math.max(8, Math.min(height - preview.height - 8, preview.y))
    }
    function save() {
        const x = Math.round(preview.x / width * 10000), y = Math.round(preview.y / height * 10000)
        hide()
        chosen(x, y)
    }
    Item {
        id: canvas
        anchors.fill: parent
        focus: true
        Keys.onEscapePressed: overlay.hide()
        Keys.onReturnPressed: overlay.save()
        Keys.onEnterPressed: overlay.save()
        Keys.onLeftPressed: event => { preview.x -= event.modifiers & Qt.ShiftModifier ? 10 : 1; overlay.fit() }
        Keys.onRightPressed: event => { preview.x += event.modifiers & Qt.ShiftModifier ? 10 : 1; overlay.fit() }
        Keys.onUpPressed: event => { preview.y -= event.modifiers & Qt.ShiftModifier ? 10 : 1; overlay.fit() }
        Keys.onDownPressed: event => { preview.y += event.modifiers & Qt.ShiftModifier ? 10 : 1; overlay.fit() }
        Rectangle {
            id: preview
            objectName: "draggableNotificationPreview"
            width: Math.min(360, overlay.width - 16)
            height: previewContent.implicitHeight + 32
            radius: 18
            color: Qt.rgba(overlay.tone.paper.r, overlay.tone.paper.g, overlay.tone.paper.b, 0.98)
            border.color: overlay.tone.lily
            border.width: 2
            Accessible.role: Accessible.Pane
            Accessible.name: i18n("Notification preview. Drag to move, or use the arrow keys.")
            ColumnLayout {
                id: previewContent
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: 16 }
                spacing: 6
                Text { text: i18n("Notification preview"); color: overlay.tone.ink; font.pixelSize: 17; font.bold: true }
                Text { Layout.fillWidth: true; text: i18n("Drag this box to where you want notifications."); color: overlay.tone.dim; font.pixelSize: 14; wrapMode: Text.WordWrap }
            }
            MouseArea {
                anchors.fill: parent
                cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
                drag.target: preview
                drag.minimumX: 8; drag.maximumX: overlay.width - preview.width - 8
                drag.minimumY: 8; drag.maximumY: overlay.height - preview.height - 8
            }
        }
        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            // Stay out of the way when the preview is at the bottom.
            y: preview.y > overlay.height / 2 ? 24 : overlay.height - height - 24
            width: Math.min(520, overlay.width - 32)
            height: commands.implicitHeight + 32
            radius: 18
            color: Qt.rgba(overlay.tone.paper.r, overlay.tone.paper.g, overlay.tone.paper.b, 0.98)
            border.color: overlay.tone.line
            ColumnLayout {
                id: commands
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: 16 }
                spacing: 12
                Text { Layout.fillWidth: true; text: i18n("Move with the mouse or arrow keys. Esc cancels."); color: overlay.tone.ink; font.pixelSize: 14; wrapMode: Text.WordWrap; horizontalAlignment: Text.AlignHCenter }
                RowLayout {
                    Layout.alignment: Qt.AlignHCenter
                    spacing: 12
                    SettingsControls.Pill { tone: overlay.tone; text: i18n("Cancel"); onClicked: overlay.hide() }
                    SettingsControls.Pill { objectName: "saveNotificationPosition"; tone: overlay.tone; kind: "lily"; text: i18n("Use this position"); onClicked: overlay.save() }
                }
            }
        }
    }
}
