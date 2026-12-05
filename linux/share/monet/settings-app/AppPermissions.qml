import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Dialogs
import QtQuick.Layouts

ColumnLayout {
    id: access
    objectName: "appPermissions"
    property var tone
    property var apps: []
    property var current: ({})
    property bool busy: false
    property string message: ""
    property int revision: 0
    spacing: 12
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    Layout.maximumWidth: parent && parent.width > 0 ? parent.width : Infinity

    function folderLabel(value) {
        const denied = value.startsWith("!")
        const clean = value.replace(/^!/, "").replace(/:(ro|rw|create)$/, "")
        const names = {"home": i18n("Home folder"), "host": i18n("All files"),
            "host-os": i18n("System files"), "host-etc": i18n("System configuration"),
            "xdg-desktop": i18n("Desktop"), "xdg-documents": i18n("Documents"),
            "xdg-download": i18n("Downloads"), "xdg-music": i18n("Music"),
            "xdg-pictures": i18n("Pictures"), "xdg-videos": i18n("Videos")}
        const base = clean.split("/")[0]
        const label = names[base] ? names[base] + clean.slice(base.length) : clean
        if (denied) return i18n("Not shared: %1", label)
        return value.endsWith(":ro") ? i18n("%1 (read only)", label) : i18n("%1 (read and write)", label)
    }

    function refresh() {
        if (busy) return
        busy = true
        current = {}
        const request = ++revision
        sheet.ask("app-permissions", (out, code) => {
            if (!access || request !== access.revision) return
            const result = sheet.json(out, {})
            const confirmed = code === 0 && result.ok === true && Array.isArray(result.apps)
            access.apps = confirmed ? result.apps : []
            access.message = confirmed ? (access.apps.length ? "" : i18n("No Flatpak apps are installed."))
                                      : i18n("App access could not be read. Try Refresh.")
            access.busy = false
        })
    }
    function select(app) {
        if (busy) return
        busy = true
        current = {}
        message = ""
        const request = ++revision
        sheet.ask("app-permissions review " + app.id + " " + app.installation, (out, code) => {
            if (!access || request !== access.revision) return
            const result = sheet.json(out, {})
            const confirmed = code === 0 && result.ok === true
            access.current = confirmed ? result : {}
            access.message = confirmed ? "" : i18n("This app's access could not be read. Try Refresh.")
            access.busy = false
        })
    }
    function toggleNetwork() { change("network", current.network ? "off" : "on") }
    function change(kind, arguments) {
        if (busy || !current.ok) return
        busy = true
        const request = ++revision
        sheet.ask("app-permissions " + kind + " " + current.id + " " + current.installation + " "
                  + current.token + " " + arguments, (out, code) => {
            if (!access || request !== access.revision) return
            const result = sheet.json(out, {})
            const confirmed = code === 0 && result.ok === true
            if (confirmed) access.current = result
            access.message = confirmed
                ? (result.restartRequired ? i18n("Saved. Quit and reopen the app to apply this change.") : i18n("Already set."))
                : result.problem === "changed" ? i18n("This app's permissions changed. Refresh before trying again.")
                : i18n("The change could not be confirmed. Refresh to check the current access.")
            access.busy = false
        })
    }
    FolderDialog {
        id: sharedFolder
        title: i18n("Share a folder with this app (read only)")
        property string reviewedApp: ""
        property string reviewedToken: ""
        onAccepted: {
            if (access.current.id !== reviewedApp || access.current.token !== reviewedToken) return
            const path = decodeURIComponent(selectedFolder.toString().replace(/^file:\/\//, ""))
            access.change("folder", sheet.hex(path) + " ro")
        }
    }
    Component.onCompleted: refresh()
    Component.onDestruction: revision++

    SettingsControls.Caption { tone: access.tone; text: i18n("App access") }
    SettingsControls.MaintenanceText {
        tone: access.tone
        text: i18n("Review Flatpak apps and control their direct network, folder and sound access. Changes apply to every installed copy of the app in this account. Other desktop apps do not use these sandbox controls.")
        color: access.tone.dim
    }
    RowLayout {
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        SettingsControls.Field {
            id: search
            objectName: "appAccessSearch"
            Layout.minimumWidth: 0
            Layout.preferredWidth: 240
            tone: access.tone
            hint: i18n("Find an app…")
        }
        SettingsControls.Pill {
            tone: access.tone
            text: i18n("Refresh")
            enabledPill: !access.busy
            onClicked: access.refresh()
        }
    }
    SettingsControls.Card {
        tone: access.tone
        ListView {
            id: appList
            objectName: "appAccessList"
            Layout.fillWidth: true
            implicitHeight: Math.min(288, contentHeight)
            clip: true
            activeFocusOnTab: count > 0
            keyNavigationEnabled: true
            boundsBehavior: Flickable.StopAtBounds
            model: access.apps.filter(app => (app.name + " " + app.id).toLowerCase().includes(search.text.toLowerCase()))
            highlightMoveDuration: 0
            highlight: Rectangle {
                color: "transparent"
                radius: 14
                border.width: appList.activeFocus ? 2 : 0
                border.color: access.tone.lily
            }
            Controls.ScrollBar.vertical: Controls.ScrollBar { policy: Controls.ScrollBar.AsNeeded }
            Accessible.role: Accessible.List
            Accessible.name: i18n("Installed apps")
            function chooseCurrent() {
                const app = model[currentIndex]
                if (app && !access.busy) access.select(app)
            }
            Keys.onReturnPressed: chooseCurrent()
            Keys.onEnterPressed: chooseCurrent()
            Keys.onSpacePressed: event => { if (!event.isAutoRepeat) chooseCurrent() }
            Keys.onPressed: event => {
                if (event.key === Qt.Key_Home) { currentIndex = 0; event.accepted = true }
                else if (event.key === Qt.Key_End) { currentIndex = count - 1; event.accepted = true }
            }
            delegate: SettingsControls.SettingRow {
                id: appRow
                required property var modelData
                required property int index
                width: appList.width
                height: implicitHeight
                activeFocusOnTab: false
                tone: access.tone
                title: modelData.name
                detail: modelData.id + " · " + modelData.installation
                divider: index > 0
                tappable: !access.busy
                checkable: true
                checked: access.current.id === modelData.id && access.current.installation === modelData.installation
                onTapped: { appList.currentIndex = index; access.select(modelData) }
                SettingsControls.Check { tone: access.tone; active: appRow.checked }
            }
        }
    }
    SettingsControls.MaintenanceText {
        tone: access.tone
        objectName: "appAccessMessage"
        visible: access.busy || access.message !== ""
        text: access.busy ? i18n("Checking app access…") : access.message
        color: access.tone.ink
        Accessible.role: Accessible.StaticText
    }
    SettingsControls.Card {
        tone: access.tone
        visible: access.current.ok === true
        SettingsControls.SettingRow {
            objectName: "appNetworkPermission"
            tone: access.tone
            title: i18n("Direct network access")
            detail: access.apps.filter(app => app.id === access.current.id).length > 1
                ? i18n("Applies to all installed copies of %1 in this account. Blocking access may stop online features from working.", access.current.name || "")
                : i18n("For %1 in this account. Blocking access may stop online features from working.", access.current.name || "")
            divider: false
            tappable: !access.busy && access.current.ok === true
            checkable: true
            checked: access.current.network === true
            onTapped: access.toggleNetwork()
            SettingsControls.Switch { tone: access.tone; active: access.current.network === true }
        }
        SettingsControls.SettingRow {
            tone: access.tone
            title: i18n("Files shared with this app")
            detail: (access.current.filesystems || []).map(value => access.folderLabel(value)).join("\n") || i18n("No additional folders shared directly. Files chosen through a file picker may still be available.")
        }
        SettingsControls.SettingRow {
            tone: access.tone
            objectName: "appAudioPermission"
            title: i18n("Audio input and output")
            detail: i18n("Sound-server access includes both playback and microphone recording. They cannot be switched separately here.")
            tappable: !access.busy && access.current.ok === true
            checkable: true
            checked: access.current.audio === true
            onTapped: access.change("audio", access.current.audio ? "off" : "on")
            SettingsControls.Switch { tone: access.tone; active: access.current.audio === true }
        }
        SettingsControls.SettingRow {
            tone: access.tone
            title: i18n("Devices")
            detail: (access.current.devices || []).join(", ") || i18n("No devices shared directly")
        }
        SettingsControls.SettingRow {
            tone: access.tone
            title: i18n("Desktop access")
            detail: access.current.sessionBus ? i18n("Unfiltered access to this session's desktop services")
                : access.current.legacyDisplay ? i18n("Can use the older X11 display connection, which can expose other X11 apps")
                : i18n("No unfiltered desktop bus or X11 display access")
        }
    }
    SettingsControls.Caption { tone: access.tone; text: i18n("Shared folders"); visible: access.current.ok === true }
    SettingsControls.MaintenanceText {
        tone: access.tone; visible: access.current.ok === true
        text: i18n("Change or remove individual folder grants. Other grants, including broader folders and specific subfolders, may still allow access. Files selected through a file picker and the app's own data are separate.")
    }
    Repeater {
        model: access.current.ok ? (access.current.folderGrants || []) : []
        ColumnLayout {
            required property var modelData
            Layout.fillWidth: true
            SettingsControls.MaintenanceText {
                tone: access.tone
                text: access.folderLabel(modelData.mode === "off" ? "!" + modelData.path : modelData.path + ":" + modelData.mode)
            }
            Flow {
                Layout.fillWidth: true; spacing: 8
                SettingsControls.Pill {
                    tone: access.tone; text: i18n("Read only"); kind: modelData.mode === "ro" ? "lily" : "plain"
                    Accessible.name: i18n("Read only access to %1", modelData.path)
                    enabledPill: !access.busy
                    onClicked: access.change("folder", sheet.hex(modelData.path) + " ro")
                }
                SettingsControls.Pill {
                    tone: access.tone; text: i18n("Read and write"); kind: modelData.mode === "rw" ? "lily" : "plain"
                    Accessible.name: i18n("Read and write access to %1", modelData.path)
                    enabledPill: !access.busy
                    onClicked: access.change("folder", sheet.hex(modelData.path) + " rw")
                }
                SettingsControls.Pill {
                    tone: access.tone; text: modelData.mode === "off" ? i18n("Grant removed") : i18n("Remove grant")
                    Accessible.name: i18n("Remove direct access to %1", modelData.path)
                    enabledPill: !access.busy && modelData.mode !== "off"
                    onClicked: access.change("folder", sheet.hex(modelData.path) + " off")
                }
            }
        }
    }
    SettingsControls.Pill {
        objectName: "appShareFolder"
        tone: access.tone; text: i18n("Share folder…"); visible: access.current.ok === true; enabledPill: !access.busy
        onClicked: {
            sharedFolder.reviewedApp = access.current.id
            sharedFolder.reviewedToken = access.current.token
            sharedFolder.open()
        }
    }
}
