pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import QtQuick.Templates as T

SettingsControls.Card {
    id: picker
    objectName: "notificationPlacement"
    property string place: "taskbar"
    property bool sendingTest: false
    property string testMessage: ""
    property bool testFailed: false
    property int customX: 6000
    property int customY: 0
    readonly property string current: ({clock: "taskbar", topcenter: "notch"})[place] || place
    readonly property bool nearNotch: current === "custom" ? customY < 5000 : current === "notch" || current.startsWith("top")
    signal picked(string place)
    signal testRequested()
    signal moveRequested()
    signal besideRequested()

    component Choice: T.AbstractButton {
        id: choice
        property bool selected: false
        implicitHeight: Math.max(48, contentItem.implicitHeight + 20)
        implicitWidth: contentItem.implicitWidth + 28
        padding: 10
        hoverEnabled: true
        activeFocusOnTab: true
        Accessible.role: Accessible.RadioButton
        Accessible.name: text
        Accessible.checked: selected
        Accessible.onPressAction: click()
        Keys.onReturnPressed: click()
        Keys.onEnterPressed: click()
        background: Rectangle {
            radius: 12
            color: choice.selected ? Qt.rgba(picker.tone.lily.r, picker.tone.lily.g, picker.tone.lily.b, 0.13) : choice.hovered ? picker.tone.press : picker.tone.wash2
            border.width: choice.visualFocus ? 2 : 1
            border.color: choice.visualFocus || choice.selected ? picker.tone.lily : picker.tone.line
        }
        contentItem: Text {
            text: choice.text
            textFormat: Text.PlainText
            color: picker.tone.ink
            font.pixelSize: 16
            font.weight: choice.selected ? Font.DemiBold : Font.Normal
            wrapMode: Text.WordWrap
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }
    }

    SettingsControls.SettingRow {
        tone: picker.tone
        divider: false
        title: i18n("Notification position")
        detail: i18n("Choose an area, then the position. You can also click the screen preview.")
    }
    ColumnLayout {
        Layout.fillWidth: true
        Layout.margins: 18
        Layout.topMargin: 0
        spacing: 14
        RowLayout {
            Layout.fillWidth: true
            spacing: 10
            Choice {
                objectName: "notificationRegion-notch"
                Layout.fillWidth: true
                Layout.preferredWidth: 1
                text: i18n("By the notch")
                selected: picker.nearNotch && picker.current !== "custom"
                onClicked: if (!selected) picker.picked("notch")
            }
            Choice {
                objectName: "notificationRegion-taskbar"
                Layout.fillWidth: true
                Layout.preferredWidth: 1
                text: i18n("By the taskbar")
                selected: !picker.nearNotch && picker.current !== "custom"
                onClicked: if (!selected) picker.picked("taskbar")
            }
        }
        Rectangle {
            id: screen
            objectName: "notificationScreenPreview"
            Layout.fillWidth: true
            implicitHeight: 174
            radius: 14
            color: picker.tone.wash2
            border.width: 1
            border.color: picker.tone.line
            Rectangle {
                anchors.top: parent.top
                anchors.horizontalCenter: parent.horizontalCenter
                width: 58; height: 9; radius: 4
                color: picker.tone.ink
                opacity: 0.65
            }
            Rectangle {
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 7
                anchors.horizontalCenter: parent.horizontalCenter
                width: parent.width * 0.64; height: 10; radius: 5
                color: picker.tone.ink
                opacity: 0.22
            }
            Repeater {
                model: ["topleft", "notch", "topright", "bottomleft", "bottomcenter", "bottomright"]
                Choice {
                    required property string modelData
                    required property int index
                    objectName: "notificationPosition-" + modelData
                    x: 12 + (index % 3) * ((screen.width - 24) / 3)
                    y: index < 3 ? 20 : 100
                    width: (screen.width - 24) / 3 - 6
                    height: 48
                    implicitHeight: 48
                    padding: 6
                    text: [i18n("Left"), i18n("Center"), i18n("Right")][index % 3]
                    Accessible.name: [i18n("Top left"), i18n("Below the notch"), i18n("Top right"),
                        i18n("Bottom left"), i18n("Bottom center"), i18n("Bottom right")][index]
                    selected: picker.current === modelData
                    onClicked: if (!selected) picker.picked(modelData)
                }
            }
            Rectangle {
                visible: picker.current === "custom"
                x: Math.max(4, Math.min(screen.width - width - 4, picker.customX / 10000 * screen.width))
                y: Math.max(4, Math.min(screen.height - height - 4, picker.customY / 10000 * screen.height))
                width: 76; height: 32; radius: 8
                color: Qt.rgba(picker.tone.paper.r, picker.tone.paper.g, picker.tone.paper.b, 1)
                border.color: picker.tone.lily; border.width: 2
                Text { anchors.centerIn: parent; text: i18n("Custom"); color: picker.tone.ink; font.pixelSize: 13 }
                MouseArea { anchors.fill: parent; onClicked: picker.moveRequested(); cursorShape: Qt.PointingHandCursor }
            }
        }
        Choice {
            objectName: "notificationFollowTaskbar"
            Layout.fillWidth: true
            visible: !picker.nearNotch
            text: i18n("Follow the taskbar’s notification icon")
            selected: picker.current === "taskbar"
            onClicked: if (!selected) picker.picked("taskbar")
        }
        Text {
            Layout.fillWidth: true
            text: picker.current === "custom" ? i18n("Your custom position is saved. Move the preview to place it anywhere on screen.")
                : picker.current === "taskbar"
                ? i18n("Moves with your taskbar, including when it is on another edge of the screen.")
                : picker.nearNotch ? i18n("Notifications appear along the top edge, near the notch.")
                : i18n("Notifications appear along the bottom edge, above the taskbar.")
            wrapMode: Text.WordWrap
            textFormat: Text.PlainText
            color: picker.tone.dim
            font.pixelSize: 14
        }
        Flow {
            Layout.fillWidth: true
            spacing: 10
            SettingsControls.Pill {
                objectName: "moveNotificationPosition"
                tone: picker.tone
                text: i18n("Move freely…")
                onClicked: picker.moveRequested()
            }
            SettingsControls.Pill {
                objectName: "notificationBesideNotch"
                tone: picker.tone
                text: i18n("Right of the notch")
                onClicked: picker.besideRequested()
            }
        }
        SettingsControls.Pill {
            objectName: "sendTestNotification"
            tone: picker.tone
            text: picker.sendingTest ? i18n("Sending…") : i18n("Send test notification")
            onClicked: picker.testRequested()
        }
        Text {
            objectName: "notificationTestMessage"
            Layout.fillWidth: true
            text: picker.testMessage || i18n("Uses your current notification position and Do not disturb settings.")
            wrapMode: Text.WordWrap
            textFormat: Text.PlainText
            color: picker.testFailed ? picker.tone.sun : picker.tone.dim
            font.pixelSize: 14
            Accessible.role: Accessible.StaticText
        }
    }
}
