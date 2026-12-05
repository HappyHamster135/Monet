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
    property var scanOptions: ({})
    property string scanSource: ""
    property bool duplex: false
    property string scanFormat: "png"
    property string pageCount: "1"
    property string message: ""
    property string scanError: ""
    property string statusError: ""
    property string scanStatusError: ""
    property bool busy: false
    property bool reading: false
    property bool scanReading: false
    property bool loaded: false
    property bool scanLoaded: false
    property bool setup: false
    property int revision: 0
    readonly property bool scanning: scan.state === "running" || scan.state === "starting"
    spacing: 12
    Layout.fillWidth: true
    function acceptScan(result) {
        if (sheet.pollingActive && result.state !== scan.state && result.message && typeof devices.Accessible.announce === "function")
            devices.Accessible.announce(result.message, Accessible.Polite)
        if (JSON.stringify(scan) !== JSON.stringify(result)) scan = result
    }
    function acceptStatus(result) {
        // Passive refresh must not replace unchanged rows or steal keyboard focus.
        if (Array.isArray(result.printers) && JSON.stringify(printers) !== JSON.stringify(result.printers)) printers = result.printers
        if (Array.isArray(result.jobs) && JSON.stringify(jobs) !== JSON.stringify(result.jobs)) jobs = result.jobs
        if (Array.isArray(result.printers) && Array.isArray(result.jobs)) { loaded = true; statusError = "" }
    }
    function refreshStatus() {
        if (busy || reading || !sheet.pollingActive) return
        reading = true
        const ticket = revision
        sheet.ask("printer-controls", (out, code) => {
            if (!devices) return
            devices.reading = false
            if (ticket !== devices.revision) return
            const result = sheet.json(out, {}) || {}
            if (code === 0 && result.ok === true && Array.isArray(result.printers) && Array.isArray(result.jobs)) devices.acceptStatus(result)
            else devices.statusError = (result.ok !== true && result.message) || i18n("Printer status is unavailable. Try Refresh.")
        })
    }
    function refreshScan() {
        if (busy || scanReading || !sheet.pollingActive) return
        scanReading = true
        const ticket = revision
        sheet.ask("printer-controls scan-status", (out, code) => {
            if (!devices) return
            devices.scanReading = false
            if (ticket !== devices.revision) return
            const result = sheet.json(out, {}) || {}
            if (code === 0 && result.ok === true && typeof result.state === "string") {
                devices.acceptScan(result)
                devices.scanLoaded = true
                devices.scanStatusError = ""
            } else devices.scanStatusError = (result.ok !== true && result.message) || i18n("Scan status is unavailable. Try Refresh.")
        })
    }
    function refresh() { refreshStatus(); refreshScan() }
    function request(action, callback) {
        if (!action) { refreshStatus(); return }
        if (busy) return
        busy = true
        const ticket = ++revision
        sheet.ask("printer-controls " + action, (out, code) => {
            if (!devices || ticket !== devices.revision) return
            const result = sheet.json(out, {}) || {}
            devices.busy = false
            const scanAction = action.startsWith("scan-") || action.startsWith("scan ")
            const ok = code === 0 && result.ok === true
            const error = ok ? "" : ((result.ok !== true && result.message) || i18n("The device service is unavailable. Try Refresh."))
            if (scanAction) devices.scanError = error
            else devices.message = ok ? (result.message || "") : error
            if (ok) {
                devices.acceptStatus(result)
                if (scanAction && typeof result.state === "string") { devices.scanLoaded = true; devices.scanStatusError = "" }
                if (callback) callback(result)
            }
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
        if (scanSource || scanFormat === "pdf")
            request("scan-document " + sheet.hex(scanner) + " " + sheet.hex(path) + " " + dpi + " "
                    + (scanSource ? sheet.hex(scanSource) : "default") + " " + (duplex ? "on" : "off") + " "
                    + (scanFormat === "pdf" && scanOptions.feeder ? pageCount : "1"), result => devices.acceptScan(result))
        else request("scan " + sheet.hex(scanner) + " " + sheet.hex(path) + " " + dpi, result => devices.acceptScan(result))
    }
    function readScanOptions(source) {
        request("scan-options " + sheet.hex(scanner) + (source ? " " + sheet.hex(source) : ""), result => {
            devices.scanOptions = result; devices.scanSource = result.source || ""; devices.duplex = false
            if (!result.feeder) devices.pageCount = "1"
        })
    }
    onScannerChanged: {
        scanOptions = {}; scanSource = ""; duplex = false; pageCount = "1"
    }
    // Scanning uses SANE and remains available even when CUPS is offline.
    Component.onCompleted: refresh()
    Component.onDestruction: revision++
    Timer {
        interval: 1000; repeat: true; running: sheet.pollingActive && devices.scanning && !devices.busy && !devices.scanReading
        onTriggered: devices.refreshScan()
    }
    Timer {
        interval: 10000; repeat: true; running: sheet.pollingActive && !devices.busy && !devices.reading
        onTriggered: devices.refreshStatus()
    }
    Connections {
        target: sheet
        function onPollingActiveChanged() { if (sheet.pollingActive) devices.refresh() }
    }
    FileDialog {
        id: scanFile
        title: devices.scanFormat === "pdf" ? i18n("Save scanned document") : i18n("Save scanned page")
        fileMode: FileDialog.SaveFile
        nameFilters: devices.scanFormat === "pdf" ? [i18n("PDF document (*.pdf)")] : [i18n("PNG image (*.png)")]
        defaultSuffix: devices.scanFormat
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
            tone: devices.tone; visible: devices.loaded && devices.printers.length === 0; divider: false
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
        SettingsControls.Pill { tone: devices.tone; text: i18n("Refresh"); enabledPill: !devices.busy && !devices.reading && !devices.scanReading; onClicked: devices.refresh() }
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
        SettingsControls.SettingRow { tone: devices.tone; title: i18n("No waiting jobs"); divider: false; visible: devices.loaded && devices.jobs.length === 0 }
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
    SettingsControls.MaintenanceText {
        tone: devices.tone; visible: devices.statusError !== "" || (!devices.loaded && devices.reading)
        text: devices.statusError || i18n("Checking printers…")
    }
    SettingsControls.Caption { tone: devices.tone; text: i18n("Scanners") }
    SettingsControls.MaintenanceText {
        tone: devices.tone
        text: i18n("Save one page as PNG or PDF, or a chosen number of feeder pages as one PDF. Read the scanner's options to choose its source and supported duplex mode. Existing files are never replaced.")
    }
    SettingsControls.Pill {
        tone: devices.tone; text: i18n("Find scanners"); enabledPill: devices.scanLoaded && !devices.busy && !devices.scanning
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
        Layout.fillWidth: true; spacing: 8; visible: devices.scanner !== ""
        SettingsControls.Pill {
            tone: devices.tone; text: i18n("Read scanner options"); enabledPill: !devices.busy && !devices.scanning
            onClicked: devices.readScanOptions("")
        }
        SettingsControls.Pill { tone: devices.tone; text: i18n("PNG image"); kind: devices.scanFormat === "png" ? "lily" : "plain"; enabledPill: !devices.busy && !devices.scanning; onClicked: devices.scanFormat = "png" }
        SettingsControls.Pill { tone: devices.tone; text: i18n("PDF document"); kind: devices.scanFormat === "pdf" ? "lily" : "plain"; enabledPill: !devices.busy && !devices.scanning; onClicked: devices.scanFormat = "pdf" }
    }
    SettingsControls.Card {
        tone: devices.tone; visible: (devices.scanOptions.sources || []).length > 0
        Repeater {
            model: devices.scanOptions.sources || []
            SettingsControls.SettingRow {
                id: sourceRow
                required property var modelData
                required property int index
                tone: devices.tone; title: modelData.value; divider: index > 0
                checkable: true; checked: devices.scanSource === modelData.value
                tappable: !devices.busy && !devices.scanning
                onTapped: devices.readScanOptions(modelData.value)
                SettingsControls.Check { tone: devices.tone; active: sourceRow.checked }
            }
        }
        SettingsControls.SettingRow {
            tone: devices.tone; title: i18n("Scan both sides"); visible: devices.scanOptions.duplex === true
            checkable: true; checked: devices.duplex; tappable: !devices.busy && !devices.scanning
            onTapped: devices.duplex = !devices.duplex
            SettingsControls.Check { tone: devices.tone; active: devices.duplex }
        }
    }
    SettingsControls.MaintenanceText {
        tone: devices.tone; visible: devices.scanOptions.feeder === true && devices.scanFormat === "pdf"
        text: i18n("Enter 1–50 pages. Count each side for duplex scanning. Load that many pages before starting. If the feeder stops early, jams or is cancelled, no document is saved; reload the paper and try again. Pages stay in the order supplied by the scanner.")
    }
    SettingsControls.Field {
        objectName: "scanPageCount"
        tone: devices.tone; text: devices.pageCount; hint: i18n("Number of pages (1–50)")
        visible: devices.scanOptions.feeder === true && devices.scanFormat === "pdf"
        enabled: !devices.busy && !devices.scanning
        onTextChanged: devices.pageCount = text
    }
    Flow {
        Layout.fillWidth: true;  spacing: 8; visible: devices.scanner !== ""
        SettingsControls.Pill { tone: devices.tone; text: i18n("150 dpi"); kind: devices.dpi === "150" ? "lily" : "plain"; enabledPill: !devices.scanning; onClicked: devices.dpi = "150" }
        SettingsControls.Pill { tone: devices.tone; text: i18n("300 dpi"); kind: devices.dpi === "300" ? "lily" : "plain"; enabledPill: !devices.scanning; onClicked: devices.dpi = "300" }
        SettingsControls.Pill {
            tone: devices.tone; text: i18n("Scan and save…")
            enabledPill: devices.scanLoaded && !devices.busy && !devices.scanning
                && (devices.scanFormat !== "pdf" || !devices.scanOptions.feeder || (/^[1-9][0-9]?$/.test(devices.pageCount) && Number(devices.pageCount) <= 50))
            onClicked: scanFile.open()
        }
    }
    SettingsControls.MaintenanceText {
        tone: devices.tone; visible: devices.scanStatusError !== "" || (!devices.scanLoaded && devices.scanReading)
        text: devices.scanStatusError || i18n("Checking scan status…")
    }
    SettingsControls.MaintenanceText { tone: devices.tone; visible: !!devices.scanError || !!devices.scan.message; text: devices.scanError || devices.scan.message || "" }
    SettingsControls.Pill {
        objectName: "scanCancel"
        tone: devices.tone; text: i18n("Cancel scan"); visible: devices.scanning; enabledPill: !devices.busy
        onClicked: devices.request("scan-cancel", result => devices.acceptScan(result))
    }
}
