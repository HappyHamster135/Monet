import QtQuick
import QtQuick.Controls as C
import org.kde.kirigami as K

// App identity only. The existing preview owns delivery, expiry and privacy.
C.AbstractButton {
    id: badge
    property string appIcon: ""
    property string sender: ""
    implicitWidth: 28
    implicitHeight: 26
    padding: 4
    hoverEnabled: true
    text: sender ? i18n("Notification from %1", sender) : i18n("Notification")
    Accessible.name: text
    Accessible.onPressAction: click()
    Keys.onReturnPressed: click()
    Keys.onEnterPressed: click()
    C.ToolTip.visible: hovered
    C.ToolTip.delay: 600
    C.ToolTip.text: text
    background: Rectangle {
        radius: 9
        color: badge.down ? "#31453f" : badge.hovered ? "#202b28" : "#101615"
        border.width: 1
        border.color: badge.visualFocus ? "#90cfbb" : "#304a40"
        Rectangle {
            width: 5; height: 5; radius: 2.5
            anchors.right: parent.right; anchors.bottom: parent.bottom
            anchors.margins: 2
            color: "#90cfbb"
        }
    }
    contentItem: K.Icon {
        source: badge.appIcon || "notifications"
        fallback: "notifications"
        isMask: false
        color: "#f5f5f7"
    }
}
