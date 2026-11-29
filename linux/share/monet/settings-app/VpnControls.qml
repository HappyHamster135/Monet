import QtQuick
import QtQuick.Layouts
import QtQuick.Dialogs

ColumnLayout {
    id: vpn
    objectName: "vpnControls"
    property var tone
    property var profiles: []
    property bool busy: false
    property string message: ""
    property int revision: 0
    spacing: 12
    Layout.fillWidth: true
    function request(action) {
        if (busy) return
        busy = true
        const ticket = ++revision
        sheet.ask("vpn-controls " + action, out => {
            if (!vpn || ticket !== vpn.revision) return
            const result = sheet.json(out, {ok:false})
            vpn.busy = false
            if (result.ok) vpn.profiles = result.profiles || []
            vpn.message = result.message || (result.ok ? "" : i18n("VPN status is unavailable. Try Refresh."))
        })
    }
    Component.onCompleted: request("")
    Component.onDestruction: revision++
    Timer { interval: 10000; repeat: true; running: sheet.pollingActive && !vpn.busy; onTriggered: vpn.request("") }
    FileDialog {
        id: profileFile
        title: i18n("Import VPN profile")
        nameFilters: [i18n("VPN profiles (*.ovpn *.conf)")]
        onAccepted: {
            const path = decodeURIComponent(selectedFile.toString().replace(/^file:\/\//, ""))
            vpn.request("import " + (path.toLowerCase().endsWith(".ovpn") ? "openvpn" : "wireguard") + " " + sheet.hex(path))
        }
    }
    SettingsControls.Caption { tone: vpn.tone; text: i18n("VPN") }
    SettingsControls.MaintenanceText {
        tone: vpn.tone
        text: i18n("Connect a saved VPN or import an OpenVPN or WireGuard profile. Passwords are requested by the desktop's connection dialog.")
    }
    SettingsControls.Card {
        tone: vpn.tone
        Repeater {
            model: vpn.profiles
            SettingsControls.SettingRow {
                required property var modelData
                required property int index
                tone: vpn.tone; title: modelData.name; divider: index > 0
                detail: modelData.connected ? i18n("Connected") : i18n("Disconnected")
                SettingsControls.Pill {
                    tone: vpn.tone; enabledPill: !vpn.busy
                    text: modelData.connected ? i18n("Disconnect") : i18n("Connect")
                    onClicked: vpn.request((modelData.connected ? "disconnect " : "connect ") + modelData.id)
                }
            }
        }
        SettingsControls.SettingRow {
            tone: vpn.tone; visible: !vpn.busy && vpn.profiles.length === 0; divider: false
            title: i18n("No saved VPNs")
            detail: i18n("Ask your provider for a connection profile.")
        }
    }
    Flow {
        Layout.fillWidth: true
        spacing: 8
        SettingsControls.Pill { tone: vpn.tone; text: i18n("Import profile…"); enabledPill: !vpn.busy; onClicked: profileFile.open() }
        SettingsControls.Pill { tone: vpn.tone; text: i18n("Refresh"); enabledPill: !vpn.busy; onClicked: vpn.request("") }
        SettingsControls.Pill { tone: vpn.tone; text: i18n("Advanced…"); onClicked: sheet.ask("kde wifi") }
    }
    SettingsControls.MaintenanceText {
        tone: vpn.tone; visible: vpn.busy || vpn.message !== ""
        text: vpn.busy ? i18n("Waiting for NetworkManager…") : vpn.message
    }
}
