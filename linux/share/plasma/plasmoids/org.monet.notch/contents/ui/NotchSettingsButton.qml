import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as C

IslandButton {
    id: button
    objectName: "notchSettingsButton"
    property bool showLabel: true
    text: i18n("Notch settings")
    icon.name: "notch-settings"
    implicitWidth: showLabel ? Math.min(140, label.implicitWidth + 44) : 34
    implicitHeight: 30
    leftPadding: showLabel ? 10 : 8; rightPadding: leftPadding
    contentItem: RowLayout {
        spacing: 6
        IslandGlyph {
            Layout.preferredWidth: 18; Layout.preferredHeight: 18
            source: button.icon.name; color: button.tint
        }
        Text {
            id: label
            visible: button.showLabel
            Layout.fillWidth: true; Layout.minimumWidth: 0
            text: i18n("Settings"); textFormat: Text.PlainText
            font.pixelSize: 12; font.weight: Font.Medium; color: button.tint
            elide: Text.ElideRight
        }
    }
    C.ToolTip.visible: hovered || visualFocus
    C.ToolTip.text: text
    C.ToolTip.delay: 500
}
