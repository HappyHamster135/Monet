import QtQuick
import QtQuick.Controls as C
import "IslandLayout.js" as IslandLayout
import org.kde.kirigami as K

C.AbstractButton {
    id: button
    property bool tile: false
    property bool plain: false
    property bool caption: false
    property string detail: ""
    property color tint: "#f5f5f7"
    property color base: plain ? "transparent" : tile ? "#10ffffff" : "#29292c"
    property bool prominent: false
    property real glyphSize: tile ? 21 : 15
    property bool solidGlyph: false
    property real visualInset: 0
    implicitWidth: tile ? 95 : caption ? tag.implicitWidth + 25 : 32
    implicitHeight: tile ? IslandLayout.tileHeight : plain ? 29 : 32
    padding: 0
    hoverEnabled: true
    opacity: enabled ? 1 : 0.4



    Accessible.name: text
    Accessible.onPressAction: click()
    Keys.onReturnPressed: click()
    Keys.onEnterPressed: click()
    // Animate the artwork, never the input target underneath the pointer.
    background: Rectangle {
        x: button.visualInset; y: button.visualInset
        width: button.width - 2 * button.visualInset; height: button.height - 2 * button.visualInset
        scale: button.down ? 0.95 : 1
        Behavior on scale { NumberAnimation { duration: K.Units.shortDuration; easing.type: Easing.OutCubic } }
        radius: button.tile ? 15 : height / 2
        color: button.down ? "#525258" : button.checked || button.prominent ? "#f3f3f5" : button.hovered ? "#3c3c41" : button.base
        border.width: button.visualFocus ? 1.5 : button.tile ? 1 : 0
        border.color: button.visualFocus ? "#a3ccff" : "#0cffffff"
    }
    contentItem: Item {
        scale: button.down ? 0.95 : 1
        Behavior on scale { NumberAnimation { duration: K.Units.shortDuration; easing.type: Easing.OutCubic } }
        Column {
            width: parent.width - 6
            anchors.centerIn: parent
            spacing: button.tile && !button.detail ? 4 : 2
            IslandGlyph {
                anchors.horizontalCenter: parent.horizontalCenter
                width: button.glyphSize; height: width
                visible: !button.caption
                source: button.icon.name
                solid: button.solidGlyph
                color: !button.enabled ? "#77777e" : button.checked || button.prominent ? "#161618" : button.tint
            }
            Text {
                id: tag
                width: parent.width
                visible: button.tile || button.caption; text: button.text; color: button.checked || button.prominent ? "#161618" : button.tile ? "#f5f5f7" : button.tint
                textFormat: Text.PlainText; font.pixelSize: 12; font.weight: Font.Medium
                horizontalAlignment: Text.AlignHCenter; elide: Text.ElideRight
                wrapMode: button.tile ? Text.Wrap : Text.NoWrap; maximumLineCount: button.tile ? 2 : 1
            }
            Text {
                visible: !!button.detail; width: parent.width; text: button.detail; textFormat: Text.PlainText
                horizontalAlignment: Text.AlignHCenter; elide: Text.ElideRight; color: "#b8b8c1"; font.pixelSize: 10
                Accessible.ignored: true
            }
        }
    }
}
