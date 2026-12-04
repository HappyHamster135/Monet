import QtQuick
import QtQuick.Controls as C

NotchCompactButton {
    id: button
    required property var awake
    property bool pointerInside: false
    objectName: "notchCompactAwake"
    glyphSize: 15
    icon.name: "preferences-system-power-management"
    tint: "#ffd477"
    text: checked ? i18n("Turn off Keep awake") : i18n("Keep this PC awake")
    checked: !!awake?.active
    enabled: !!awake && !awake.busy
    Accessible.checkable: true
    Accessible.checked: checked
    Accessible.description: awake?.failed ? i18n("Could not change Keep awake. Try again.")
        : checked ? i18n("On. Click to allow normal sleep.") : i18n("Off. Click to keep awake until you turn it off.")
    onClicked: awake.toggle()
    C.ToolTip {
        // An item popup is confined to the tiny panel and can cover its button.
        popupType: C.Popup.Window
        y: button.height + 6
        visible: button.hovered || button.pointerInside || button.visualFocus
        text: button.awake?.failed ? button.Accessible.description : button.text
        delay: 500
    }
}
