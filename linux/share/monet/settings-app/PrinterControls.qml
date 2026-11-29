import QtQuick
import QtQuick.Layouts
import QtQuick.Dialogs

ColumnLayout {
    id: devices
    objectName: "printerControls"
    property var tone
    property var printers: []
    property var jobs: []
    property var found: []
    property var scanners: []
    property var scan: ({})
    property string scanner: ""
    property string dpi: "150"
    property string message: ""
    property string scanError: ""
    property bool busy: false
    property bool setup: false
    property int revision: 0
    readonly property bool scanning: scan.state === "running" || scan.state === "starting"
    spacing: 12
    Layout.fillWidth: true
    function request(action, callback, settled) {
        if (busy) return
        busy = true
        const ticket = ++revision
        sheet.ask("printer-controls " + action, out => {
            if (!devices || ticket !== devices.revision) return
            const result = sheet.json(out, {ok:false})
            devices.busy = false
            const scanAction = action === "scan-status" || action === "scan-cancel" || action.startsWith("scan ")
            const error = result.ok ? "" : (result.message || i18n("The device service is unavailable. Try Refresh."))
            if (scanAction) devices.scanError = error
            else devices.message = result.message || error
            if (result.ok) {
                if (result.printers) devices.printers = result.printers
                if (result.jobs) devices.jobs = result.jobs
                if (callback) callback(result)
            }
            if (settled) settled()
        })
    }
    function refreshScanners() {
        request("scanners", result => {
            devices.scanners = result.devices || []
            if (!devices.scanners.some(item => item.id === devices.scanner))
                devices.scanner = devices.scanners.length ? devices.scanners[0].id : ""
        })
    }
    function scanTo(path) {
        request("scan " + sheet.hex(scanner) + " " + sheet.hex(path) + " " + dpi, result => devices.scan = result)
    }
    // Scanning uses SANE and remains available even when CUPS is offline.
    Component.onCompleted: request("", null, () => devices.request("scan-status", result => devices.scan = result))
    Component.onDestruction: revision++
    Timer {
        interval: 1000; repeat: true; running: devices.scanning && !devices.busy
        onTriggered: devices.request("scan-status", result => devices.scan = result)
    }
    Timer {
        interval: 10000; repeat: true; running: sheet.pollingActive && devices.jobs.length > 0 && !devices.busy && !devices.scanning
        onTriggered: devices.request("")
    }
    FileDialog {
        id: scanFile
        title: i18n("Save scanned page")
        fileMode: FileDialog.SaveFile
        nameFilters: [i18n("PNG image (*.png)")]
        defaultSuffix: "png"
        onAccepted: devices.scanTo(decodeURIComponent(selectedFile.toString().replace(/^file:\/\//, "")))
    }
    SettingsControls.Card {
        tone: devices.tone
        Repeater {
            model: devices.printers
            SettingsControls.SettingRow {
                required property var modelData
                required property int index
                tone: devices.tone; title: modelData.name; divider: index > 0
                detail: (modelData.default ? i18n("Your default") + " · " : "") + modelData.detail
                Row {
                    spacing: 8
                    SettingsControls.Pill {
                        tone: devices.tone; text: i18n("Make default"); visible: !modelData.default; enabledPill: !devices.busy
                        onClicked: devices.request("default " + sheet.hex(modelData.name))
                    }
                    SettingsControls.Pill {
                        tone: devices.tone; text: i18n("Test page"); enabledPill: !devices.busy
                        onClicked: devices.request("test " + sheet.hex(modelData.name))
                    }
                }
            }
        }
        SettingsControls.SettingRow {
            tone: devices.tone; visible: devices.printers.length === 0; divider: false
            title: i18n("No configured printers")
            detail: i18n("Turn on your printer and connect it to this network, or use USB.")
        }
    }
    Flow {
        Layout.fillWidth: true;  spacing: 8
        SettingsControls.Pill {
            tone: devices.tone; text: i18n("Add printer…"); enabledPill: !devices.busy
            onClicked: { devices.setup = !devices.setup; if (devices.setup) devices.request("discover", result => devices.found = result.devices || []) }
        }
        SettingsControls.Pill { tone: devices.tone; text: i18n("Refresh"); enabledPill: !devices.busy; onClicked: devices.request("") }
        SettingsControls.Pill { tone: devices.tone; text: i18n("Advanced…"); onClicked: sheet.ask("kde printers") }
    }
    ColumnLayout {
        Layout.fillWidth: true; visible: devices.setup; spacing: 10
        SettingsControls.MaintenanceText { tone: devices.tone; text: i18n("Set up an IPP printer without a driver. For USB, older printers or administrator authentication, use Advanced.") }
        Repeater {
            model: devices.found
            SettingsControls.SettingRow {
                required property string modelData
                tone: devices.tone; title: modelData; tappable: !devices.busy
                onTapped: printerAddress.text = modelData
            }
        }
        SettingsControls.Field { id: printerName; objectName: "printerName"; tone: devices.tone; hint: i18n("Printer name, for example Office") }
        SettingsControls.Field { id: printerAddress; objectName: "printerAddress"; tone: devices.tone; hint: i18n("ipp://printer.local/ipp/print") }
        SettingsControls.Pill {
            objectName: "printerAdd"
            tone: devices.tone; text: i18n("Add printer")
            enabledPill: !devices.busy && printerName.text.trim() !== "" && printerAddress.text.trim() !== ""
            onClicked: devices.request("add " + sheet.hex(printerName.text.trim()) + " " + sheet.hex(printerAddress.text.trim()), () => devices.setup = false)
        }
    }
    SettingsControls.Caption { tone: devices.tone; text: i18n("Print queue") }
    SettingsControls.Card {
        tone: devices.tone
        SettingsControls.SettingRow { tone: devices.tone; title: i18n("No waiting jobs"); divider: false; visible: devices.jobs.length === 0 }
        Repeater {
            model: devices.jobs
            SettingsControls.SettingRow {
                required property var modelData
                required property int index
                tone: devices.tone; title: modelData.id; detail: modelData.owner + " · " + modelData.detail; divider: index > 0
                SettingsControls.Pill {
                    tone: devices.tone; text: i18n("Cancel job"); enabledPill: !devices.busy; visible: modelData.mine
                    onClicked: devices.request("cancel " + sheet.hex(modelData.id))
                }
            }
        }
    }
    SettingsControls.MaintenanceText {
        objectName: "printerMessage"
        tone: devices.tone; visible: devices.busy || devices.message !== ""
        text: devices.busy ? i18n("Waiting for the device service…") : devices.message
    }
    SettingsControls.Caption { tone: devices.tone; text: i18n("Scanners") }
    SettingsControls.MaintenanceText {
        tone: devices.tone
        text: i18n("Scan one page to a PNG image. Choose a scanner and resolution, then choose where to save. Existing files are never replaced.")
    }
    SettingsControls.Pill {
        tone: devices.tone; text: i18n("Find scanners"); enabledPill: !devices.busy && !devices.scanning
        onClicked: devices.refreshScanners()
    }
    SettingsControls.Card {
        tone: devices.tone
        Repeater {
            model: devices.scanners
            SettingsControls.SettingRow {
                id: scannerRow
                required property var modelData
                required property int index
                tone: devices.tone; title: modelData.name; detail: modelData.kind; divider: index > 0
                checkable: true; checked: devices.scanner === modelData.id; tappable: !devices.busy && !devices.scanning
                onTapped: devices.scanner = modelData.id
                SettingsControls.Check { tone: devices.tone; active: scannerRow.checked }
            }
        }
    }
    Flow {
        Layout.fillWidth: true;  spacing: 8; visible: devices.scanner !== ""
        SettingsControls.Pill { tone: devices.tone; text: i18n("150 dpi"); kind: devices.dpi === "150" ? "lily" : "plain"; enabledPill: !devices.scanning; onClicked: devices.dpi = "150" }
        SettingsControls.Pill { tone: devices.tone; text: i18n("300 dpi"); kind: devices.dpi === "300" ? "lily" : "plain"; enabledPill: !devices.scanning; onClicked: devices.dpi = "300" }
        SettingsControls.Pill { tone: devices.tone; text: i18n("Scan and save…"); enabledPill: !devices.busy && !devices.scanning; onClicked: scanFile.open() }
    }
    SettingsControls.MaintenanceText { tone: devices.tone; visible: !!devices.scanError || !!devices.scan.message; text: devices.scanError || devices.scan.message || "" }
    SettingsControls.Pill {
        objectName: "scanCancel"
        tone: devices.tone; text: i18n("Cancel scan"); visible: devices.scanning; enabledPill: !devices.busy
        onClicked: devices.request("scan-cancel", result => devices.scan = result)
    }
}
