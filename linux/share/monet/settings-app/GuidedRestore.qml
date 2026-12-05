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
    property var selectedApps: []
    property int appLimit: 20
    property bool busy: false
    property bool reading: false
    property bool jobLoaded: false
    property string statusError: ""
    property string message: ""
    property int revision: 0
    readonly property bool running: job.state === "running" || job.state === "starting"
    spacing: 12
    Layout.fillWidth: true
    function acceptJob(result) {
        if (sheet.pollingActive && result.state !== job.state && result.message && typeof restore.Accessible.announce === "function")
            restore.Accessible.announce(result.message, Accessible.Polite)
        if (JSON.stringify(job) !== JSON.stringify(result)) job = result
    }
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
        request("preview " + sheet.hex(path), result => {
            restore.preview = result; restore.selected = ["documents"]; restore.selectedApps = []; restore.appLimit = 20
        })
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
                restore.acceptJob(result)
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
        text: i18n("Current files are kept. Different copies are restored beside them; identical files are skipped. Passwords, accounts and startup programs are not restored. Saved layouts can be applied from Desktop layouts. Restored preferences take effect only where no current file exists, after signing in again. Choose apps to reinstall separately below.")
    }
    SettingsControls.Pill {
        objectName: "restoreStart"
        tone: restore.tone; text: i18n("Restore selected files")
        visible: !!restore.preview.token && !restore.running
        enabledPill: !restore.busy && restore.selected.some(key => ((restore.preview.totals || {})[key] || {}).files > 0)
        onClicked: restore.request("start " + restore.preview.token + " " + restore.selected.join(","), result => restore.acceptJob(result))
    }
    SettingsControls.MaintenanceText {
        tone: restore.tone
        visible: !!restore.preview.appMessage || (restore.preview.appSkipped || 0) > 0
        text: restore.preview.appMessage || i18n("%1 invalid app entries were skipped.", restore.preview.appSkipped)
    }
    SettingsControls.Caption {
        tone: restore.tone; text: i18n("Reinstall apps")
        visible: (restore.preview.apps || []).length > 0 && !restore.running
    }
    SettingsControls.MaintenanceText {
        tone: restore.tone; visible: (restore.preview.apps || []).length > 0 && !restore.running
        text: i18n("Select apps to download from sources configured on this computer. Required runtimes are included; accounts and permissions are not copied. Apps already installed are kept. Older app lists use Flathub's stable version for this computer. Availability is checked when installation starts.")
    }
    SettingsControls.Card {
        tone: restore.tone; visible: (restore.preview.apps || []).length > 0 && !restore.running
        Repeater {
            model: (restore.preview.apps || []).slice(0, restore.appLimit)
            SettingsControls.SettingRow {
                id: appRow
                required property var modelData
                required property int index
                objectName: "restoreApp_" + modelData.key
                tone: restore.tone; title: modelData.name; divider: index > 0
                detail: modelData.id + "\n" + modelData.origin + " · " + modelData.branch + " · " + modelData.arch
                    + (modelData.remote ? " · " + (modelData.remote.scope === "user" ? i18n("Only you") : i18n("All users"))
                        + "\n" + modelData.remote.url : "")
                    + (modelData.legacy ? "\n" + i18n("Older backup: original source and version were not saved.") : "")
                    + (modelData.reason ? "\n" + modelData.reason : "")
                checkable: true; checked: restore.selectedApps.includes(modelData.key)
                tappable: !restore.busy && modelData.available === true
                onTapped: restore.selectedApps = checked ? restore.selectedApps.filter(key => key !== modelData.key) : restore.selectedApps.concat([modelData.key])
                SettingsControls.Check { tone: restore.tone; active: appRow.checked }
            }
        }
    }
    SettingsControls.Pill {
        tone: restore.tone; text: i18n("Show more apps")
        visible: !restore.running && (restore.preview.apps || []).length > restore.appLimit
        onClicked: restore.appLimit += 20
    }
    SettingsControls.Pill {
        objectName: "restoreAppsStart"
        tone: restore.tone; text: i18n("Reinstall selected apps (%1)", restore.selectedApps.length)
        visible: (restore.preview.apps || []).length > 0 && !restore.running
        enabledPill: !restore.busy && restore.selectedApps.length > 0
        onClicked: restore.request("apps-start " + restore.preview.token + " " + restore.selectedApps.join(","), result => restore.acceptJob(result))
    }
    SettingsControls.MaintenanceText {
        objectName: "restoreMessage"
        tone: restore.tone
        visible: restore.busy || restore.message !== "" || (restore.job.state || "idle") !== "idle"
        text: restore.message || (restore.busy ? i18n("Checking backup…") : (restore.job.message || ""))
            + (restore.job.total ? "\n" + (restore.job.operation === "apps" ? i18n("%1 of %2 apps installed", restore.job.completed || 0, restore.job.total)
                : i18n("%1 of %2 files", restore.job.completed || 0, restore.job.total)) : "")
    }
    SettingsControls.MaintenanceText {
        objectName: "restoreAppResults"
        tone: restore.tone; visible: restore.job.operation === "apps"
        // A text summary keeps keyboard focus stable while progress changes.
        text: (restore.job.apps || []).map(app => app.name + " — " +
            (app.state === "installing" ? i18n("Installing %1%", app.percent || 0) :
             app.state === "pending" ? i18n("Waiting") : app.state === "installed" ? i18n("Installed") :
             app.state === "present" ? i18n("Already installed") : i18n("Failed")) +
             (app.message && app.state === "failed" ? ": " + app.message : "")).join("\n")
    }
    SettingsControls.Pill {
        objectName: "restoreAppsRetry"
        tone: restore.tone; text: i18n("Retry unfinished apps")
        visible: restore.job.operation === "apps" && !restore.running && restore.job.state !== "done"
        enabledPill: !restore.busy && restore.jobLoaded && !!restore.job.id
        onClicked: restore.request("apps-retry " + restore.job.id, result => restore.acceptJob(result))
    }
    SettingsControls.Pill {
        tone: restore.tone; text: i18n("Cancel restore"); visible: restore.running; enabledPill: !restore.busy
        onClicked: restore.request("cancel", result => restore.acceptJob(result))
    }
}
