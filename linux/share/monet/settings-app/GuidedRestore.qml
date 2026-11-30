import QtQuick
import QtQuick.Layouts
import QtQuick.Dialogs

ColumnLayout {
    id: restore
    objectName: "guidedRestore"
    property var tone
    property var preview: ({})
    property var job: ({})
    property var selected: ["documents"]
    property bool busy: false
    property bool reading: false
    property bool jobLoaded: false
    property string statusError: ""
    property string message: ""
    property int revision: 0
    readonly property bool running: job.state === "running" || job.state === "starting"
    spacing: 12
    Layout.fillWidth: true
    function request(action, callback) {
        if (busy) return
        busy = true
        const ticket = ++revision
        sheet.ask("guided-restore " + action, (out, code) => {
            if (!restore || ticket !== restore.revision) return
            const result = sheet.json(out, {}) || {}
            restore.busy = false
            if (code === 0 && result.ok === true) {
                restore.message = ""
                if (typeof result.state === "string") { restore.jobLoaded = true; restore.statusError = "" }
                callback(result)
            } else restore.message = (result.ok !== true && result.message) || i18n("The operation could not be completed. Try again.")
        })
    }
    function review(path) {
        if (busy || running || !jobLoaded) return
        preview = {}
        request("preview " + sheet.hex(path), result => { restore.preview = result; restore.selected = ["documents"] })
    }
    function poll() {
        if (busy || reading || !sheet.pollingActive) return
        reading = true
        const ticket = revision
        sheet.ask("guided-restore status", (out, code) => {
            if (!restore) return
            restore.reading = false
            if (ticket !== restore.revision) return
            const result = sheet.json(out, {}) || {}
            if (code === 0 && result.ok === true && typeof result.state === "string") {
                restore.job = result
                restore.jobLoaded = true
                restore.statusError = ""
            } else restore.statusError = (result.ok !== true && result.message) || i18n("Restore status is unavailable. Try Refresh status.")
        })
    }
    Component.onCompleted: poll()
    Component.onDestruction: revision++
    Timer { interval: 1000; repeat: true; running: sheet.pollingActive && restore.running && !restore.busy && !restore.reading; onTriggered: restore.poll() }
    Connections {
        target: sheet
        function onPollingActiveChanged() { if (sheet.pollingActive) restore.poll() }
    }
    FolderDialog {
        id: backupFolder
        title: i18n("Choose the saved account folder inside Monet Backup")
        onAccepted: restore.review(decodeURIComponent(selectedFolder.toString().replace(/^file:\/\//, "")))
    }
    SettingsControls.Caption { tone: restore.tone; text: i18n("Guided restore") }
    SettingsControls.MaintenanceText {
        tone: restore.tone
        text: i18n("Choose your saved account folder on a mounted backup drive, or inside an earlier version. Unlock encrypted drives in Files first.")
    }
    Flow {
        Layout.fillWidth: true; spacing: 8
        SettingsControls.Pill {
            tone: restore.tone; text: i18n("Choose backup…"); enabledPill: restore.jobLoaded && !restore.busy && !restore.running
            onClicked: backupFolder.open()
        }
        SettingsControls.Pill {
            tone: restore.tone; text: i18n("Refresh status"); enabledPill: !restore.busy && !restore.reading
            onClicked: restore.poll()
        }
    }
    SettingsControls.MaintenanceText {
        tone: restore.tone; visible: restore.statusError !== "" || (!restore.jobLoaded && restore.reading)
        text: restore.statusError || i18n("Checking restore status…")
    }
    SettingsControls.MaintenanceText { tone: restore.tone; visible: !!restore.preview.token; text: restore.preview.source || "" }
    SettingsControls.Card {
        tone: restore.tone
        visible: (restore.preview.accounts || []).length > 0
        Repeater {
            model: restore.preview.accounts || []
            SettingsControls.SettingRow {
                required property var modelData
                tone: restore.tone; title: modelData.name; detail: i18n("Saved account")
                tappable: !restore.busy
                onTapped: restore.review(modelData.path)
            }
        }
    }
    SettingsControls.Card {
        tone: restore.tone
        visible: !!restore.preview.token && !restore.running
        Repeater {
            model: [["documents", i18n("Personal files")], ["preferences", i18n("Desktop preferences")],
                    ["layouts", i18n("Saved desktop layouts")], ["apps", i18n("App list")]]
            SettingsControls.SettingRow {
                id: categoryRow
                required property var modelData
                required property int index
                readonly property var totals: (restore.preview.totals || {})[modelData[0]] || ({})
                tone: restore.tone; title: modelData[1]; divider: index > 0
                detail: i18n("%1 files · %2 · %3 existing paths", totals.files || 0, sheet.bytes(totals.bytes || 0), totals.conflicts || 0)
                    + ((totals.examples || []).length ? "\n" + totals.examples.join("\n") : "")
                checkable: true; checked: restore.selected.includes(modelData[0])
                tappable: !restore.busy && (totals.files || 0) > 0
                onTapped: restore.selected = checked ? restore.selected.filter(value => value !== modelData[0]) : restore.selected.concat([modelData[0]])
                SettingsControls.Check { tone: restore.tone; active: categoryRow.checked }
            }
        }
    }
    SettingsControls.MaintenanceText {
        tone: restore.tone
        visible: !!restore.preview.token
        text: i18n("Current files are kept. Different copies are restored beside them; identical files are skipped. Passwords, accounts, startup programs and installed apps are not restored. Saved layouts can be applied from Desktop layouts. Restored preferences take effect only where no current file exists, after signing in again.")
    }
    SettingsControls.Pill {
        objectName: "restoreStart"
        tone: restore.tone; text: i18n("Restore selected files")
        visible: !!restore.preview.token && !restore.running
        enabledPill: !restore.busy && restore.selected.some(key => ((restore.preview.totals || {})[key] || {}).files > 0)
        onClicked: restore.request("start " + restore.preview.token + " " + restore.selected.join(","), result => restore.job = result)
    }
    SettingsControls.MaintenanceText {
        objectName: "restoreMessage"
        tone: restore.tone
        visible: restore.busy || restore.message !== "" || (restore.job.state || "idle") !== "idle"
        text: restore.message || (restore.busy ? i18n("Checking backup…") : (restore.job.message || ""))
            + (restore.job.total ? "\n" + i18n("%1 of %2 files", restore.job.completed || 0, restore.job.total) : "")
    }
    SettingsControls.Pill {
        tone: restore.tone; text: i18n("Cancel restore"); visible: restore.running; enabledPill: !restore.busy
        onClicked: restore.request("cancel", result => restore.job = result)
    }
}
