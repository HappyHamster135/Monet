/*
 * Quick Settings: Wi-Fi, Bluetooth, Night Light, Do not disturb, sound,
 * brightness and Monet's light, in the clock island. The `monet-quick`
 * helper does the work; this draws it.
 *
 * Tile chevrons open everyday choices in this popup. Advanced configuration
 * remains available through Monet Settings.
 */
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import QtQuick.Shapes
import QtQuick.Window
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasmoid
import org.kde.plasma.components as PlasmaComponents
import org.kde.plasma.extras as PlasmaExtras
import org.kde.plasma.plasma5support as P5Support
import org.kde.kirigami as Kirigami

PlasmoidItem {
    id: root
    readonly property string controlKind: String(Plasmoid.pluginName || "org.monet.quick").replace("org.monet.", "")
    readonly property bool singleControl: controlKind !== "quick"
    readonly property string controlPage: ({battery:"power",wifi:"wifi",bluetooth:"bluetooth",nightlight:"night",quiet:"quiet"})[controlKind] || ""
    readonly property string controlTitle: ({battery:i18n("Battery"),wifi:i18n("Network"),bluetooth:i18n("Bluetooth"),brightness:i18n("Brightness"),nightlight:i18n("Night Light"),quiet:i18n("Do Not Disturb")})[controlKind] || i18n("Quick Settings")
    readonly property string controlIcon: ({battery:info.charging ? "battery-charging" : "battery",wifi:info.lanConnected ? "network-wired" : "network-wireless",bluetooth:"network-bluetooth",brightness:"brightness-high",nightlight:"weather-clear-night",quiet:info.quiet ? "notifications-disabled" : "notifications"})[controlKind] || "monet-quick-symbolic"
    readonly property string controlLabel: controlKind === "battery" ? (typeof info.battery === "number" ? info.battery+"%" : "—")
        : controlKind === "wifi" ? info.lanConnected ? i18n("LAN") : info.network || (info.wifi === undefined ? "—" : info.wifi ? i18n("On") : i18n("Off"))
        : controlKind === "brightness" ? (typeof info.brightness === "number" ? info.brightness+"%" : "—")
        : ({bluetooth:info.bluetooth, nightlight:info.night, quiet:info.quiet})[controlKind] === undefined ? "—"
        : ({bluetooth:info.bluetooth, nightlight:info.night, quiet:info.quiet})[controlKind] ? i18n("On") : i18n("Off")
    readonly property var tileOrder: String(Plasmoid.configuration.tiles ?? "network,bluetooth,night,quiet").split(",").filter(key => ["network","bluetooth","night","quiet","power","awake","microphone"].includes(key) && (key !== "network" || info.wifi !== null || info.lanConnected) && (key !== "bluetooth" || info.bluetooth !== null))
    function shown(key) { return singleControl ? controlKind === "brightness" && ["showBrightness","showKeyboard"].includes(key) : Plasmoid.configuration[key] !== false }
    readonly property alias quickTools: tools
    QuickTools {
        id: tools
        helper: root.helper
        active: root.expanded && activity.active && !root.singleControl
        wantAwake: root.tileOrder.includes("awake")
        wantMicrophone: root.tileOrder.includes("microphone")
    }
    ClockFormat { id: clockFormat }
    Loader {
        id: brightnessBackend
        active: root.expanded && activity.active && root.optionsPage === ""
        source: "DisplayBrightness.qml"
        visible: false
    }
    Loader { active: !root.singleControl; sourceComponent: PanelFit { helper: root.helper } }
    SessionActivity {
        id: activity
        viewVisible: root.visible
        observePower: root.expanded || root.controlKind === "battery"
        onActiveChanged: {
            if (active) {
                Qt.callLater(root.refresh)
                if (root.expanded) root.networkChanged()
            } else {
                root.statusRequest = ""
                root.networkRequest = ""
                networkRefresh.stop()
            }
        }
        onBatteryStateChanged: if (nativeReady) root.info = root.withPower(root.info)
    }

    readonly property string helper: "@LIBEXECDIR@/monet-quick"
    readonly property real speed: Kirigami.Units.longDuration / 200
    // Mist or smoke, the way monet-light set the colors.
    readonly property bool smoke: Kirigami.Theme.backgroundColor.hslLightness < 0.5
    property var info: ({})
    property int requestSerial: 0
    property int networkRevision: 0
    property int statusRevision: 0
    property int requestedNetworkRevision: 0
    property string statusRequest: ""
    property string networkRequest: ""
    property bool outputsBusy: false
    // Speakers, headphones, a screen: where the sound can play.
    property var outputs: []
    // A move to another output underway (its request), the output asked for, and why it didn't move.
    property string outputRequest: ""
    property var outputWanted: null
    property string outputError: ""
    property bool quietBusy: false
    property string quietError: ""
    property string quietRequest: ""
    // While a slider is held, don't let a status refresh move it.
    property bool dragging: false
    property string optionsPage: ""
    property var optionsAnchor: null
    property var optionsItem: null
    property var optionRequests: ({})
    property int optionsRevision: 0
    property int statusOptionsRevision: 0
    onExpandedChanged: { if (!expanded) closeOptions(); else if (singleControl && controlPage) openOptions(controlPage, null) }

    function askOptions(command, callback) {
        const source = requestSource(command)
        optionRequests[source] = callback
        runner.connectSource(source)
    }
    function openOptions(page, anchor) {
        optionRequests = ({})
        optionsAnchor = anchor
        optionsPage = page
    }
    function closeOptions() {
        const anchor = optionsAnchor
        optionRequests = ({})
        optionsPage = ""
        optionsAnchor = null
        if (expanded && anchor) Qt.callLater(() => anchor.forceActiveFocus())
    }

    Plasmoid.icon: root.controlIcon
    TaskManagerAction { id: taskManager; menuApplet: Plasmoid }
    PanelCustomizeAction { id: customize; applet: Plasmoid; helper: root.helper }
    Plasmoid.contextualActions: taskManager.showInAppletMenu ? [customize, taskManager] : [customize]
    toolTipMainText: root.controlTitle
    toolTipSubText: singleControl ? controlLabel : ""

    P5Support.DataSource {
        id: runner
        engine: "executable"
        connectedSources: []
        onNewData: (source, data) => {
            disconnectSource(source)
            const command = source.replace(/ # monet-quick-\d+$/, "")
            if (root.optionRequests[source]) {
                const callback = root.optionRequests[source]
                delete root.optionRequests[source]
                ++root.optionsRevision
                // A network snapshot started before this reply must not undo its radio state.
                if (command.startsWith(root.helper + " quick-options wifi")) {
                    ++root.networkRevision
                    if (root.expanded && activity.active) networkRefresh.start()
                }
                callback(data["stdout"] || "", data["exit code"])
                return
            }
            if (command === root.helper + " status wifi") {
                if (source !== root.networkRequest) return
                root.networkRequest = ""
                if (root.requestedNetworkRevision === root.networkRevision) {
                    try {
                        root.info = Object.assign({}, root.info, JSON.parse(data.stdout))
                        ++root.networkRevision
                    } catch (e) {
                    }
                } else {
                    networkRefresh.start()
                }
            } else if (command === root.helper + " status" || command === root.helper + " status quick") {
                if (source !== root.statusRequest) return
                root.statusRequest = ""
                if (root.statusOptionsRevision !== root.optionsRevision) { root.refresh(); return }
                try {
                    const next = JSON.parse(data.stdout)
                    if (root.statusRevision !== root.networkRevision) {
                        next.wifi = root.info.wifi
                        next.network = root.info.network
                        next.lanConnected = root.info.lanConnected
                    }
                    root.info = root.withPower(next)
                } catch (e) {
                }
            } else if (source === root.helper + " outputs") {
                root.outputsBusy = false
                // A move underway answers with the outputs as they are after it.
                if (root.outputRequest) return
                try {
                    // PipeWire's stand-in on a PC with no speakers isn't a place to play.
                    root.outputs = JSON.parse(data["stdout"]).filter(o => !o.none)
                    if (root.outputs.some(o => o.default && root.sameOutput(o, root.outputWanted))) root.outputError = ""
                } catch (e) {
                }
            } else if (command.startsWith(root.helper + " output ")) {
                if (source !== root.outputRequest) return
                root.outputRequest = ""
                let result = {}
                try {
                    result = JSON.parse(data["stdout"] || "{}")
                } catch (e) {
                }
                if (Array.isArray(result.outputs)) root.outputs = result.outputs.filter(o => !o.none)
                root.outputError = result.ok === true && data["exit code"] === 0 ? "" : root.outputFailure(result.problem)
                root.refresh()
            } else if (source.startsWith(root.helper + " quiet ")) {
                root.quietBusy = false
                try {
                    const result = JSON.parse(data["stdout"] || "{}")
                    if (result.state && typeof result.state.quiet === "boolean")
                        root.info = Object.assign({}, root.info, {
                            quiet: result.state.quiet, quietUntil: result.state.quietUntil,
                            quietIndefinite: result.state.quietIndefinite
                        })
                    root.quietError = result.ok === true && result.state && data["exit code"] === 0
                        ? "" : i18n("Do Not Disturb could not be changed. Try again.")
                } catch (e) {
                    root.quietError = i18n("Do Not Disturb could not be changed. Try again.")
                }
                refresh()
            } else {
                refresh()
            }
        }
    }

    function refresh() {
        if (!activity.active) return
        if (!statusRequest) {
            statusRevision = networkRevision
            statusOptionsRevision = optionsRevision
            statusRequest = requestSource(activity.nativeReady ? "status quick" : "status")
            runner.connectSource(statusRequest)
        }
        if (shown("showVolume") && !outputsBusy && !outputRequest) {
            outputsBusy = true
            runner.connectSource(helper + " outputs")
        }
    }

    Loader {
        id: compactBluetoothEvents
        active: root.controlKind === "bluetooth" && activity.active
        source: "BluetoothEvents.qml"
    }
    Connections {
        target: compactBluetoothEvents.item
        function onChanged() { compactStatusRefresh.restart() }
    }
    Timer { id: compactStatusRefresh; interval: 150; onTriggered: root.refresh() }
    // Night Light and DND can change in other apps. Refresh only these tiny
    // status labels, at a relaxed rate while the display is awake.
    Timer {
        interval: 30000; repeat: true
        running: root.singleControl && ["nightlight","quiet","brightness"].includes(root.controlKind) && activity.active && !root.expanded
        onTriggered: root.refresh()
    }

    // Each request its own source, so a new one is never mistaken for an older one still running.
    function requestSource(command) {
        return helper + " " + command + " # monet-quick-" + (++requestSerial)
    }

    // Plugged in, unplugged, joined or left: just the network again, soon, while the popup is open.
    function networkChanged() {
        if (optionsItem && optionsPage === "wifi") optionsItem.changedExternally()
        if (!activity.active || (!expanded && controlKind !== "wifi")) return
        ++networkRevision
        networkRefresh.start()
    }
    Loader {
        id: networkEvents
        active: (root.expanded || root.controlKind === "wifi") && activity.active
        source: "NetworkEvents.qml"
        onLoaded: root.networkChanged()
    }
    Connections {
        target: networkEvents.item
        function onChanged() { root.networkChanged() }
    }
    Timer {
        id: networkRefresh
        interval: 100
        onTriggered: {
            if (!activity.active || (!root.expanded && root.controlKind !== "wifi") || root.networkRequest) return
            root.requestedNetworkRevision = root.networkRevision
            root.networkRequest = root.requestSource("status wifi")
            runner.connectSource(root.networkRequest)
        }
    }

    function withPower(snapshot) {
        if (!activity.nativeReady) return snapshot
        const power = activity.batteryState
        const known = power.available === true
        return Object.assign({}, snapshot, {battery: known ? power.battery : null,
            charging: known ? power.charging : null, plugged: known ? power.plugged : null,
            minutes: known ? power.minutes : null})
    }

    // One move at a time; it shows as asked for until the helper has seen the sound play there.
    function playThrough(output) {
        if (!output || !Number.isInteger(output.id) || outputRequest) {
            return
        }
        outputWanted = output
        outputError = ""
        outputRequest = requestSource("output " + output.id + deviceKey(output))
        runner.connectSource(outputRequest)
    }
    // The device's own name, as the helper gave it in hex: it still finds the device after PipeWire
    // has numbered it again (plugged in, unplugged, a new profile). Older answers have none.
    function deviceKey(device) {
        return /^(?:[0-9a-f]{2})+$/.test(device.key || "") ? " " + device.key : ""
    }
    function sameOutput(a, b) {
        return !!a && !!b && (a.key && b.key ? a.key === b.key : a.id === b.id)
    }
    function outputFailure(problem) {
        const name = outputWanted ? outputWanted.name : ""
        return problem === "gone" ? i18n("%1 isn't connected now. Connect it and try again.", name)
            : i18nc("%1 is speakers, headphones or a screen", "Sound didn't switch to %1. Try again.", name)
    }

    // Arguments are fixed words or numbers, never user text.
    function run(args) {
        runner.connectSource(helper + " " + args)
    }

    // Sliders send their latest value at most every 120 ms, not every step.
    property var pending: ({})
    function queue(what, value) {
        pending[what] = Math.round(value)
        flush.start()
    }
    Timer {
        id: flush
        interval: 120
        onTriggered: {
            for (const what in root.pending) {
                root.run(what + " " + root.pending[what])
            }
            root.pending = {}
        }
    }

    // h:mm, from minutes.
    function span(minutes) {
        return Math.floor(minutes / 60) + ":" + String(minutes % 60).padStart(2, "0")
    }

    // A page of Settings, in place of this popup.
    function openSettings(page) {
        expanded = false
        run("open " + page)
    }

    function flip(key, command) {
        const on = !info[key]
        const next = Object.assign({}, info)
        next[key] = on
        info = next
        run(command + (on ? " on" : " off"))
    }

    function changeQuiet(mode) {
        if (quietBusy) return
        quietBusy = true
        quietError = ""
        quietRequest = mode
        run("quiet " + mode)
    }

    function quietCaption() {
        if (quietBusy) return i18n("Changing…")
        if (!info.quiet) return i18n("Off")
        if (info.quietIndefinite) return i18n("On")
        const end = new Date(info.quietUntil * 1000), now = new Date()
        const days = (Date.UTC(end.getFullYear(), end.getMonth(), end.getDate())
                      - Date.UTC(now.getFullYear(), now.getMonth(), now.getDate())) / 86400000
        if (days === 1) return i18n("Until tomorrow")
        return i18n("Until %1", days === 0 ? clockFormat.time(end)
                    : Qt.formatDate(end, Qt.locale().dateFormat(Locale.ShortFormat)))
    }

    // A Windows program opened in Files: run it here or open it in Windows (`monet-quick
    // windows-program` rings the doorbell below with "program").
    WindowsProgram {
        id: program
        helper: root.helper
        speed: root.speed
        area: Qt.rect(root.Screen.virtualX, root.Screen.virtualY, root.Screen.width, root.Screen.height)
    }

    // Waits for `monet-quick windows-program`, asks, and waits again.
    property double armed: 0
    P5Support.DataSource {
        id: doorbell
        engine: "executable"
        connectedSources: []
        onNewData: (source, data) => {
            disconnectSource(source)
            const asked = (data["stdout"] || "").trim().split(" ")
            if (asked[0] === "program") {
                program.open()
            }
            // If listening fails straight away, don't spin: try again later.
            rearm.interval = asked[0] === "" && Date.now() - root.armed < 5000 ? 30000 : 100
            rearm.start()
        }
    }
    Timer {
        id: rearm
        onTriggered: {
            root.armed = Date.now()
            doorbell.connectSource(root.helper + " listen")
        }
    }
    // Known before the first opening, so tiles for what the PC hasn't got never show and go.
    Component.onCompleted: {
        if (!singleControl) rearm.start()
        refresh()
    }

    Timer {
        interval: 3000
        repeat: true
        running: root.expanded && activity.active
        triggeredOnStart: true
        onTriggered: if (!root.dragging) root.refresh()
    }

    // The light caught in a pebble's edge.
    component GlassRim: Rectangle {
        required property bool smoke
        anchors.fill: parent
        radius: parent.radius
        color: "transparent"
        border.width: 1
        border.color: smoke ? Qt.rgba(1, 1, 1, 0.14) : Qt.rgba(1, 1, 1, 0.7)
    }

    component Tile: Rectangle {
        id: tile
        property string title
        property string detail
        property string description: detail
        property string icon
        property bool active
        property bool available: true
        // A switch (Wi-Fi on or off), or only a way to its page (LAN, on a cable).
        property bool checkable: true
        property real speed: 1
        // The associated settings page also identifies the tile's inline choices.
        property string page
        signal toggled()
        signal opened()

        implicitHeight: Math.max(Kirigami.Units.gridUnit * 3.4, tileLabels.implicitHeight + 24)
        radius: 18
        // A pebble of clear glass on the glass, as in Apple's Control Center: lighter, not grey.
        readonly property bool smoke: Kirigami.Theme.backgroundColor.hslLightness < 0.5
        color: smoke ? Qt.rgba(1, 1, 1, hover.hovered ? 0.12 : 0.08) : Qt.rgba(1, 1, 1, hover.hovered ? 0.46 : 0.34)
        opacity: available ? 1 : 0.45
        scale: tap.pressed ? 0.97 : 1
        Behavior on scale { NumberAnimation { duration: Math.round(160 * tile.speed); easing.type: Easing.Bezier; easing.bezierCurve: [0.2, 0.9, 0.25, 1.25, 1, 1] } }
        Behavior on color { ColorAnimation { duration: Math.round(140 * tile.speed) } }
        // From the keyboard too: Tab to it, then Space or Enter.
        activeFocusOnTab: true
        Keys.onSpacePressed: if (available) toggled()
        Keys.onReturnPressed: if (available) toggled()
        border.width: activeFocus ? 2 : 0
        border.color: "#357F72"

        GlassRim {
            smoke: tile.smoke
        }

        RowLayout {
            anchors.fill: parent
            anchors.margins: 12
            anchors.rightMargin: tile.page !== "" ? 4 : 12
            spacing: 10

            Rectangle {
                Layout.preferredWidth: 34
                Layout.preferredHeight: 34
                radius: 17
                color: tile.active ? "#357F72" : Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.1)
                Behavior on color { ColorAnimation { duration: Math.round(180 * tile.speed) } }
                Kirigami.Icon {
                    anchors.centerIn: parent
                    width: 18
                    height: 18
                    source: tile.icon
                    isMask: true
                    color: tile.active ? "#FFFFFF" : Kirigami.Theme.textColor
                }
            }

            ColumnLayout {
                id: tileLabels
                Layout.fillWidth: true
                spacing: 0
                PlasmaComponents.Label {
                    Layout.fillWidth: true
                    text: tile.title
                    elide: Text.ElideRight
                    font.weight: Font.DemiBold
                }
                PlasmaComponents.Label {
                    Layout.fillWidth: true
                    text: tile.detail
                    elide: Text.ElideRight
                    opacity: 0.66
                    font: Kirigami.Theme.smallFont
                }
            }

            // Inline choices: a chevron of its own, apart from the switch.
            Rectangle {
                id: more
                objectName: "quickMore-" + tile.page
                visible: tile.page !== ""
                Layout.preferredWidth: 28
                Layout.preferredHeight: 40
                radius: 10
                color: Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b,
                               moreArea.containsMouse ? 0.1 : 0)
                Accessible.role: Accessible.Button
                Accessible.name: i18nc("%1 is a quick setting, like Wi-Fi", "%1 settings", tile.title)
                Accessible.onPressAction: tile.opened()
                activeFocusOnTab: visible
                Keys.onSpacePressed: tile.opened()
                Keys.onReturnPressed: tile.opened()
                border.width: activeFocus ? 2 : 0
                border.color: "#357F72"

                Shape {
                    anchors.centerIn: parent
                    width: 10
                    height: 14
                    preferredRendererType: Shape.CurveRenderer
                    transform: Scale { origin.x: 5; xScale: more.LayoutMirroring.enabled ? -1 : 1 }
                    ShapePath {
                        strokeColor: Kirigami.Theme.textColor
                        strokeWidth: 1.8
                        fillColor: "transparent"
                        capStyle: ShapePath.RoundCap
                        joinStyle: ShapePath.RoundJoin
                        PathPolyline { path: [Qt.point(3, 2), Qt.point(8, 7), Qt.point(3, 12)] }
                    }
                }
                MouseArea {
                    id: moreArea
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: tile.opened()
                }
            }
        }

        HoverHandler { id: hover }
        TapHandler {
            id: tap
            enabled: tile.available
            onTapped: tile.toggled()
        }
        Accessible.role: tile.checkable ? Accessible.CheckBox : Accessible.Button
        Accessible.name: tile.title
        Accessible.description: tile.description
        Accessible.checked: tile.checkable && tile.active
        Accessible.onToggleAction: if (tile.checkable && tile.available) tile.toggled()
        Accessible.onPressAction: if (!tile.checkable && tile.available) tile.toggled()
    }

    compactRepresentation: MouseArea {
        id: compact
        PanelInk { id: panelInk; target: compact }
        readonly property bool battery: root.controlKind === "battery"
        readonly property bool labelled: root.singleControl && !battery && Plasmoid.configuration.showLabel === true && Plasmoid.formFactor !== PlasmaCore.Types.Vertical
        readonly property real preferredContentWidth: battery ? batteryBadge.implicitWidth : 22 + (labelled ? 5 + Math.min(labelSize.width, 96) : 0)
        Layout.minimumWidth: battery && Plasmoid.formFactor !== PlasmaCore.Types.Vertical ? preferredContentWidth + 12 : 32
        Layout.preferredWidth: Math.max(height, preferredContentWidth + 12)
        Layout.maximumWidth: Layout.preferredWidth
        Layout.minimumHeight: 24
        hoverEnabled: true
        activeFocusOnTab: true
        Accessible.role: Accessible.Button
        Accessible.name: root.controlTitle + (root.singleControl ? ": " + root.controlLabel : "")
        Accessible.onPressAction: root.expanded = !root.expanded
        Keys.onSpacePressed: root.expanded = !root.expanded
        Keys.onReturnPressed: root.expanded = !root.expanded
        onClicked: root.expanded = !root.expanded
        TextMetrics { id: labelSize; text: root.controlLabel; font: compactLabel.font }
        RowLayout {
            id: compactRow
            visible: !compact.battery
            anchors.centerIn: parent
            width: Math.max(22, Math.min(compact.width - 12, compact.preferredContentWidth))
            spacing: 5
            Kirigami.Icon { source: root.controlIcon; color: panelInk.text; Layout.preferredWidth: 22; Layout.preferredHeight: 22; active: compact.containsMouse }
            PlasmaComponents.Label { id: compactLabel; color: panelInk.text; objectName: "compactStatusLabel"; visible: compact.labelled && compact.width >= 64; text: root.controlLabel; Layout.fillWidth: true; Layout.minimumWidth: 0; Layout.maximumWidth: 96; elide: Text.ElideRight; font.features: ({"tnum":1}) }
        }
        Item {
            id: batteryBadge
            objectName: "compactBattery"
            visible: compact.battery
            anchors.centerIn: parent
            readonly property bool known: typeof root.info.battery === "number" && isFinite(root.info.battery)
            readonly property int level: known ? Math.max(0,Math.min(100,Math.round(root.info.battery))) : 0
            readonly property color ink: known && level <= 15 && !root.info.plugged ? (panelInk.adaptive && panelInk.backend.light ? "#FFB4A5" : Kirigami.Theme.negativeTextColor) : panelInk.text
            readonly property color fill: root.info.plugged ? Kirigami.Theme.positiveTextColor : ink
            implicitWidth: Math.max(46, Math.ceil(batteryMeasure.width) + 17)
            implicitHeight: 25
            width: Math.min(implicitWidth, Math.max(24,compact.width-4))
            height: Math.min(implicitHeight,compact.height-4)
            TextMetrics { id: batteryMeasure; text: "100%"; font: batteryPercent.font }
            Rectangle {
                id: batteryBody
                width: parent.width-4; height: parent.height
                radius: 5; color: "transparent"
                border.width: 1.5; border.color: batteryBadge.ink
                Rectangle {
                    x: 3; y: 3; height: parent.height-6
                    width: (parent.width-6)*batteryBadge.level/100
                    radius: 2
                    color: Qt.rgba(batteryBadge.fill.r,batteryBadge.fill.g,batteryBadge.fill.b,0.22)
                }
                Text {
                    id: batteryPercent
                    objectName: "compactBatteryPercent"
                    anchors.fill: parent; anchors.margins: batteryBadge.width < 32 ? 2 : 3
                    visible: Plasmoid.configuration.showLabel !== false
                    text: batteryBadge.known ? batteryBadge.level+"%" : "—"
                    color: batteryBadge.ink
                    horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                    font.family: Kirigami.Theme.defaultFont.family
                    font.pixelSize: 12; font.weight: Font.DemiBold; font.features: ({"tnum":1})
                    fontSizeMode: Text.Fit; minimumPixelSize: 6
                }
            }
            Rectangle {
                anchors.left: batteryBody.right; anchors.leftMargin: 1
                anchors.verticalCenter: parent.verticalCenter
                width: 3; height: 9; radius: 1.5; color: batteryBadge.ink
            }
        }
        Rectangle { anchors.fill: parent; anchors.margins: 3; radius: 10; color: "transparent"; border.width: compact.activeFocus ? 2 : 0; border.color: Kirigami.Theme.highlightColor }
    }

    fullRepresentation: PlasmaExtras.Representation {
        id: popup
        objectName: "quickRepresentation"
        readonly property real heightLimit: Math.max(160, Math.min(Screen.height, Screen.desktopAvailableHeight || Screen.height) - 96)
        readonly property real fittedHeight: Math.ceil(Math.min(heightLimit,
            (root.optionsPage !== "" ? 460 : column.implicitHeight) + Kirigami.Units.largeSpacing * 2))
        LayoutMirroring.enabled: Qt.application.layoutDirection === Qt.RightToLeft
        LayoutMirroring.childrenInherit: true
        Layout.minimumWidth: Math.min(320, Math.max(180, Screen.width - 40))
        Layout.preferredWidth: Math.min(Kirigami.Units.gridUnit * 23, Screen.width - 40)
        // Plasma otherwise restores an old popup height, clipping newly enabled
        // tiles. Fit the contents and only scroll when the screen is too small.
        Layout.minimumHeight: fittedHeight
        Layout.preferredHeight: fittedHeight
        // Keep the native popup's frame outside the content constraints. Equal
        // min/max hints can leave a stale Wayland size while tiles are loading.
        function fitWindow() {
            const window = popup.Window.window
            if (window instanceof PlasmaCore.AppletPopup && window.visible)
                window.height = window.minimumHeight
        }
        Connections {
            target: popup.Window.window
            function onMinimumHeightChanged() { Qt.callLater(popup.fitWindow) }
            function onVisibleChanged() { Qt.callLater(popup.fitWindow) }
        }
        collapseMarginsHint: true

        QQC2.ScrollView {
            id: controlsScroll
            objectName: "quickControlsScroll"
            readonly property bool overflowing: contentHeight > availableHeight + 1
            QQC2.ScrollBar.vertical.policy: overflowing ? QQC2.ScrollBar.AsNeeded : QQC2.ScrollBar.AlwaysOff
            visible: root.optionsPage === ""
            anchors.fill: parent
            anchors.margins: Kirigami.Units.largeSpacing
            contentWidth: availableWidth
            contentHeight: column.implicitHeight
            clip: true
            QQC2.ScrollBar.horizontal.policy: QQC2.ScrollBar.AlwaysOff
        ColumnLayout {
            id: column
            objectName: "quickControlsColumn"
            width: controlsScroll.availableWidth
            spacing: Kirigami.Units.largeSpacing

            RowLayout {
                visible: !root.singleControl
                Layout.fillWidth: true
                PlasmaComponents.Label {
                    Layout.fillWidth: true
                    text: i18n("Quick Settings")
                    font.family: "Fraunces 72pt SuperSoft"
                    font.pixelSize: 22
                }
                ActionButton {
                    objectName: "quickCustomize"
                    text: i18n("Edit")
                    Accessible.name: i18n("Choose Quick Settings tiles and sliders")
                    onClicked: { root.expanded = false; customize.trigger() }
                }
            }
            PlasmaComponents.Label {
                visible: root.controlKind === "brightness"
                Layout.fillWidth: true
                text: root.controlTitle
                font.family: "Fraunces 72pt SuperSoft"
                font.pixelSize: 22
                wrapMode: Text.Wrap
            }
            GridLayout {
                Layout.fillWidth: true
                id: tileGrid
                visible: !root.singleControl && root.tileOrder.length > 0
                columns: width < 300 ? 1 : 2
                columnSpacing: 8
                rowSpacing: 8

                Tile {
                    id: networkTile
                    objectName: "quickTile-network"
                    Layout.row: Math.max(0, root.tileOrder.indexOf("network")) / tileGrid.columns | 0
                    Layout.column: Math.max(0, root.tileOrder.indexOf("network")) % tileGrid.columns
                    // On a cable it says LAN, and opens its part of Settings; Wi-Fi stays there.
                    readonly property bool wired: root.info.lanConnected === true
                    Layout.fillWidth: true
                    speed: root.speed
                    // Not there at all on a PC without Wi-Fi (the helper says null) and no cable, as in Windows.
                    visible: root.tileOrder.includes("network") && (root.info.wifi !== null || wired)
                    title: wired ? i18n("LAN") : i18n("Wi-Fi")
                    icon: wired ? "network-wired" : "network-wireless"
                    active: wired || root.info.wifi === true
                    available: wired || typeof root.info.wifi === "boolean"
                    checkable: !wired
                    description: wired ? i18n("Connected to LAN") : detail
                    detail: {
                        if (wired) return i18n("Connected")
                        if (root.info.wifi === true && root.info.network) return root.info.network
                        if (!available) return i18n("Unavailable")
                        return active ? i18n("Not connected") : i18n("Off")
                    }
                    page: wired ? "wifi#lan" : "wifi"
                    onToggled: {
                        if (wired) networkTile.opened()
                        else root.flip("wifi", "wifi")
                    }
                    onOpened: root.openOptions("wifi", networkTile)
                }
                Tile {
                    Layout.fillWidth: true
                    speed: root.speed
                    visible: root.tileOrder.includes("bluetooth") && root.info.bluetooth !== null
                    id: bluetoothTile
                    objectName: "quickTile-bluetooth"
                    Layout.row: Math.max(0, root.tileOrder.indexOf("bluetooth")) / tileGrid.columns | 0
                    Layout.column: Math.max(0, root.tileOrder.indexOf("bluetooth")) % tileGrid.columns
                    title: i18n("Bluetooth")
                    icon: "network-bluetooth"
                    active: root.info.bluetooth === true
                    available: root.info.bluetooth !== null && root.info.bluetooth !== undefined
                    detail: !available ? i18n("Unavailable") : active ? i18n("On") : i18n("Off")
                    page: "bluetooth"
                    onToggled: root.flip("bluetooth", "bluetooth")
                    onOpened: root.openOptions("bluetooth", bluetoothTile)
                }
                Tile {
                    Layout.fillWidth: true
                    speed: root.speed
                    visible: root.tileOrder.includes("night")
                    id: nightTile
                    objectName: "quickTile-night"
                    Layout.row: Math.max(0, root.tileOrder.indexOf("night")) / tileGrid.columns | 0
                    Layout.column: Math.max(0, root.tileOrder.indexOf("night")) % tileGrid.columns
                    title: i18n("Night Light")
                    icon: "weather-clear-night"
                    active: root.info.night === true
                    detail: active ? i18n("Warm after sunset") : i18n("Off")
                    page: "display"
                    onToggled: root.flip("night", "night")
                    onOpened: root.openOptions("night", nightTile)
                }
                Tile {
                    Layout.fillWidth: true
                    speed: root.speed
                    visible: root.tileOrder.includes("quiet")
                    id: quietTile
                    objectName: "quickTile-quiet"
                    Layout.row: Math.max(0, root.tileOrder.indexOf("quiet")) / tileGrid.columns | 0
                    Layout.column: Math.max(0, root.tileOrder.indexOf("quiet")) % tileGrid.columns
                    title: i18n("Do Not Disturb")
                    icon: "notifications-disabled"
                    active: root.info.quiet === true
                    available: !root.quietBusy
                    detail: root.quietCaption()
                    description: !active || root.quietBusy ? detail : root.info.quietIndefinite ? i18n("Until you turn it off")
                        : i18n("Until %1", Qt.formatDateTime(new Date(root.info.quietUntil * 1000), Qt.locale().dateTimeFormat(Locale.ShortFormat)))
                    page: "notifications"
                    onToggled: root.changeQuiet(root.info.quiet ? "off" : "on")
                    onOpened: root.openOptions("quiet", quietTile)
                }
            Tile {
                id: powerTile
                    objectName: "quickTile-power"
                Layout.row: Math.max(0, root.tileOrder.indexOf("power")) / tileGrid.columns | 0
                Layout.column: Math.max(0, root.tileOrder.indexOf("power")) % tileGrid.columns
                visible: !root.singleControl && root.tileOrder.includes("power")
                Layout.fillWidth: true
                title: i18n("Power mode")
                icon: "battery"
                detail: typeof root.info.battery === "number" ? root.info.battery+"%" : i18n("Power settings")
                speed: root.speed
                checkable: false
                onOpened: root.openOptions("power", powerTile)
                onToggled: root.openOptions("power", powerTile)
            }
                Tile {
                    id: awakeTile
                    objectName: "quickTile-awake"
                    Layout.fillWidth: true
                    Layout.row: Math.max(0, root.tileOrder.indexOf("awake")) / tileGrid.columns | 0
                    Layout.column: Math.max(0, root.tileOrder.indexOf("awake")) % tileGrid.columns
                    visible: !root.singleControl && root.tileOrder.includes("awake")
                    title: i18n("Keep awake")
                    icon: "video-display"
                    speed: root.speed
                    active: tools.awake.active === true
                    available: tools.awakeReady && !tools.awakeBusy
                    detail: tools.awakeCaption
                    page: "awake"
                    onToggled: tools.setAwake(active ? "off" : "30")
                    onOpened: root.openOptions("awake", awakeTile)
                }
                Tile {
                    objectName: "quickTile-microphone"
                    Layout.fillWidth: true
                    Layout.row: Math.max(0, root.tileOrder.indexOf("microphone")) / tileGrid.columns | 0
                    Layout.column: Math.max(0, root.tileOrder.indexOf("microphone")) % tileGrid.columns
                    visible: !root.singleControl && root.tileOrder.includes("microphone")
                    title: i18n("Microphone")
                    icon: tools.microphone?.muted ? "microphone-sensitivity-muted" : "audio-input-microphone"
                    speed: root.speed
                    active: tools.microphone?.muted === true
                    available: !!tools.microphone && !tools.microphoneBusy
                    detail: tools.microphoneBusy ? i18n("Updating…") : !tools.microphone ? i18n("No microphone")
                        : tools.microphone.muted ? i18n("Muted") : i18n("On")
                    description: tools.microphone ? tools.microphone.name + ". " + (active ? i18n("Unmute microphone") : i18n("Mute microphone")) : detail
                    onToggled: tools.toggleMicrophone()
                }
            }

            PlasmaComponents.Label {
                Layout.fillWidth: true
                visible: tools.error !== ""
                text: tools.error
                wrapMode: Text.Wrap
            }
            RowLayout {
                visible: root.quietError !== ""
                Layout.fillWidth: true
                PlasmaComponents.Label {
                    Layout.fillWidth: true
                    text: root.quietError
                    wrapMode: Text.Wrap
                    Accessible.name: text
                }
                ActionButton {
                    text: i18n("Try again")
                    enabled: !root.quietBusy
                    onClicked: root.changeQuiet(root.quietRequest)
                }
            }

            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: sliders.implicitHeight + 28
                radius: 18
                color: root.smoke ? Qt.rgba(1, 1, 1, 0.08) : Qt.rgba(1, 1, 1, 0.34)
                visible: (root.shown("showBrightness") && (brightnessRows.count > 0 || typeof root.info.brightness === "number")) || (root.shown("showVolume") && typeof root.info.volume === "number") || (root.shown("showKeyboard") && !!root.info.keyboard)

                GlassRim {
                    smoke: root.smoke
                }

                ColumnLayout {
                    id: sliders
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.margins: 14
                    spacing: 10

                    PlasmaComponents.ComboBox {
                        id: brightnessPicker
                        objectName: "brightnessPicker"
                        implicitWidth: Kirigami.Units.gridUnit * 12
                        implicitHeight: Kirigami.Units.gridUnit * 2
                        Layout.fillWidth: true
                        visible: root.shown("showBrightness") && count > 1
                        Accessible.name: i18n("Display brightness")
                        model: brightnessBackend.item?.displays ?? null
                        textRole: "label"
                        valueRole: "displayName"
                        property string chosen: ""
                        onActivated: chosen = currentValue
                        onCountChanged: Qt.callLater(restoreChoice)
                        function restoreChoice() {
                            const found = indexOfValue(chosen)
                            currentIndex = found >= 0 ? found : count ? 0 : -1
                        }
                    }
                    Repeater {
                        id: brightnessRows
                        model: brightnessBackend.item?.displays ?? null
                        RowLayout {
                            id: outputBrightness
                            objectName: "brightness-" + model.displayName
                            required property var model
                            spacing: 10
                            visible: root.shown("showBrightness") && (brightnessRows.count === 1 || brightnessPicker.currentValue === model.displayName)
                            Kirigami.Icon { source: "brightness-high"; isMask: true; color: Kirigami.Theme.textColor; Layout.preferredWidth: 18; Layout.preferredHeight: 18 }
                            PlasmaComponents.Slider {
                                Layout.fillWidth: true
                                enabled: outputBrightness.model.maxBrightness > 0
                                from: 0
                                to: 100
                                stepSize: 1
                                value: enabled ? Math.round(outputBrightness.model.brightness * 100 / outputBrightness.model.maxBrightness) : 0
                                Accessible.name: i18n("Brightness on %1", outputBrightness.model.label || outputBrightness.model.displayName)
                                onMoved: brightnessBackend.item?.setBrightness(outputBrightness.model.displayName,
                                    Math.round(value * outputBrightness.model.maxBrightness / 100))
                            }
                        }
                    }
                    RowLayout {
                        visible: root.shown("showBrightness") && !brightnessRows.count && (brightnessBackend.status === Loader.Error || root.info.legacyBrightness === true) && typeof root.info.brightness === "number"
                        spacing: 10
                        Kirigami.Icon { source: "brightness-high"; isMask: true; color: Kirigami.Theme.textColor; Layout.preferredWidth: 18; Layout.preferredHeight: 18 }
                        PlasmaComponents.Slider {
                            Layout.fillWidth: true
                            from: 1
                            to: 100
                            stepSize: 1
                            // ?? not ||: at its dimmest the screen reads 0, which is no reason to show 50.
                            value: root.info.brightness ?? 50
                            Accessible.name: i18n("Brightness")
                            onPressedChanged: root.dragging = pressed
                            onMoved: root.queue("brightness", value)
                        }
                    }
                    // The keyboard's light, on laptops that have one: a few steps, off at the left.
                    RowLayout {
                        visible: root.shown("showKeyboard") && !!root.info.keyboard
                        spacing: 10
                        Kirigami.Icon { source: "input-keyboard-brightness"; isMask: true; color: Kirigami.Theme.textColor; Layout.preferredWidth: 18; Layout.preferredHeight: 18 }
                        PlasmaComponents.Slider {
                            Layout.fillWidth: true
                            from: 0
                            to: root.info.keyboard ? root.info.keyboard.levels : 1
                            stepSize: 1
                            value: root.info.keyboard ? root.info.keyboard.level : 0
                            Accessible.name: i18n("Keyboard light")
                            onPressedChanged: root.dragging = pressed
                            onMoved: root.queue("keyboard", value)
                        }
                    }
                    RowLayout {
                        visible: root.shown("showVolume") && typeof root.info.volume === "number"
                        spacing: 10
                        Kirigami.Icon { source: "audio-volume-high"; isMask: true; color: Kirigami.Theme.textColor; Layout.preferredWidth: 18; Layout.preferredHeight: 18 }
                        PlasmaComponents.Slider {
                            Layout.fillWidth: true
                            from: 0
                            to: 100
                            stepSize: 1
                            value: root.info.volume || 0
                            Accessible.name: i18n("Volume")
                            onPressedChanged: root.dragging = pressed
                            onMoved: root.queue("volume", value)
                        }
                    }
                    // Where the sound plays, when it could play in more than one place: a tap moves it.
                    Flow {
                        Layout.fillWidth: true
                        Layout.leftMargin: 28
                        visible: root.shown("showVolume") && root.outputs.length > 1 && typeof root.info.volume === "number"
                        spacing: 6
                        Repeater {
                            model: root.outputs
                            Rectangle {
                                id: place
                                required property var modelData
                                readonly property bool chosen: modelData.default === true
                                // Asked for, and not yet seen playing there.
                                readonly property bool moving: root.outputRequest !== "" && root.sameOutput(modelData, root.outputWanted)
                                implicitWidth: Math.min(placeName.implicitWidth, 170) + 22
                                implicitHeight: 26
                                radius: 13
                                color: chosen ? "#357F72" : moving ? Qt.rgba(0.208, 0.498, 0.447, 0.4)
                                    : root.smoke ? Qt.rgba(1, 1, 1, placeHover.hovered ? 0.14 : 0.08) : Qt.rgba(1, 1, 1, placeHover.hovered ? 0.5 : 0.34)
                                SequentialAnimation on opacity {
                                    running: place.moving && root.speed > 0
                                    loops: Animation.Infinite
                                    onRunningChanged: if (!running) place.opacity = 1
                                    NumberAnimation { to: 0.55; duration: Math.round(420 * root.speed) }
                                    NumberAnimation { to: 1; duration: Math.round(420 * root.speed) }
                                }
                                activeFocusOnTab: true
                                Keys.onSpacePressed: root.playThrough(modelData)
                                Keys.onReturnPressed: root.playThrough(modelData)
                                border.width: activeFocus ? 2 : chosen ? 0 : 1
                                border.color: activeFocus ? "#357F72" : root.smoke ? Qt.rgba(1, 1, 1, 0.14) : Qt.rgba(1, 1, 1, 0.7)
                                Accessible.role: Accessible.RadioButton
                                Accessible.name: i18nc("%1 is speakers, headphones or a screen", "Play through %1", modelData.name)
                                Accessible.description: moving ? i18n("Changing…") : ""
                                Accessible.checked: chosen
                                Text {
                                    id: placeName
                                    anchors.centerIn: parent
                                    width: Math.min(implicitWidth, 170)
                                    horizontalAlignment: Text.AlignHCenter
                                    text: place.modelData.name
                                    elide: Text.ElideRight
                                    color: place.chosen ? "#FFFFFF" : Kirigami.Theme.textColor
                                    font.family: "Inter"
                                    font.pixelSize: 12
                                }
                                HoverHandler {
                                    id: placeHover
                                    cursorShape: Qt.PointingHandCursor
                                }
                                TapHandler {
                                    onTapped: root.playThrough(place.modelData)
                                }
                            }
                        }
                    }
                    // Still playing where it was: why, and another go at the same output.
                    RowLayout {
                        Layout.fillWidth: true
                        Layout.leftMargin: 28
                        visible: root.outputError !== ""
                        PlasmaComponents.Label {
                            Layout.fillWidth: true
                            text: root.outputError
                            wrapMode: Text.Wrap
                            Accessible.name: text
                        }
                        ActionButton {
                            text: i18n("Try again")
                            enabled: root.outputRequest === "" && root.outputWanted !== null
                            onClicked: root.playThrough(root.outputWanted)
                        }
                    }
                }
            }

            ColumnLayout {
                visible: root.shown("showLight")
                Layout.fillWidth: true
                spacing: 8

                Text {
                    horizontalAlignment: Text.AlignLeft
                    text: i18n("Light")
                    color: Kirigami.Theme.textColor
                    font.family: "Fraunces 72pt SuperSoft"
                    font.pixelSize: 18
                    Layout.leftMargin: 2
                }

                // Hours follows the paintings; Mist and Smoke stay put.
                Rectangle {
                    id: lights
                    Layout.fillWidth: true
                    Layout.preferredHeight: 40
                    radius: 14
                    color: root.smoke ? Qt.rgba(1, 1, 1, 0.08) : Qt.rgba(1, 1, 1, 0.34)

                    GlassRim {
                        smoke: root.smoke
                    }

                    // The chosen light's pebble glides to it.
                    Rectangle {
                        readonly property int picked: Math.max(0, ["hours", "mist", "smoke"].indexOf(root.info.light || "hours"))
                        readonly property real slot: (lights.width - 16) / 3
                        // From the right in right-to-left languages, as the choices are.
                        x: LayoutMirroring.enabled ? lights.width - 4 - slot - picked * (slot + 4) : 4 + picked * (slot + 4)
                        y: 4
                        width: slot
                        height: lights.height - 8
                        radius: 10
                        color: Qt.rgba(Kirigami.Theme.backgroundColor.r, Kirigami.Theme.backgroundColor.g, Kirigami.Theme.backgroundColor.b, 0.9)
                        Behavior on x {
                            NumberAnimation { duration: Math.round(320 * root.speed); easing.type: Easing.Bezier; easing.bezierCurve: [0.2, 0.9, 0.25, 1.08, 1, 1] }
                        }
                    }

                    RowLayout {
                        anchors.fill: parent
                        anchors.margins: 4
                        spacing: 4
                        Repeater {
                            model: [["hours", i18n("Hours")], ["mist", i18n("Mist")], ["smoke", i18n("Smoke")]]
                            Item {
                                id: choice
                                readonly property bool picked: (root.info.light || "hours") === modelData[0]
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                activeFocusOnTab: true
                                Keys.onSpacePressed: choice.pick()
                                Keys.onReturnPressed: choice.pick()

                                function pick() {
                                    const next = Object.assign({}, root.info)
                                    next.light = modelData[0]
                                    root.info = next
                                    root.run("light " + modelData[0])
                                }

                                Rectangle {
                                    anchors.fill: parent
                                    radius: 10
                                    color: "transparent"
                                    border.width: choice.activeFocus ? 2 : 0
                                    border.color: "#357F72"
                                }
                                PlasmaComponents.Label {
                                    anchors.centerIn: parent
                                    text: modelData[1]
                                    font.weight: Font.DemiBold
                                    opacity: choice.picked ? 1 : choiceHover.hovered ? 0.85 : 0.66
                                    Behavior on opacity { NumberAnimation { duration: Math.round(160 * root.speed) } }
                                }
                                HoverHandler { id: choiceHover }
                                TapHandler {
                                    onTapped: choice.pick()
                                }
                                Accessible.role: Accessible.RadioButton
                                Accessible.name: modelData[1]
                                Accessible.checked: picked
                            }
                        }
                    }
                }
                // What the chosen light does, in Settings' words.
                PlasmaComponents.Label {
                    Layout.leftMargin: 2
                    opacity: 0.66
                    font: Kirigami.Theme.smallFont
                    text: root.info.light === "mist" ? i18n("Light colors all day")
                        : root.info.light === "smoke" ? i18n("Dark colors all day") : i18n("Mist by day, smoke after dark")
                }
            }

            RowLayout {
                Layout.fillWidth: true
                ActionButton {
                    id: batteryOptions
                    objectName: "quickBatteryOptions"
                    Layout.fillWidth: true
                    visible: root.shown("showBattery") && typeof root.info.battery === "number"
                    onClicked: root.openOptions("power", batteryOptions)
                    text: root.info.charging ? i18n("Battery %1%, charging", root.info.battery)
                        : root.info.plugged ? i18n("Battery %1%, plugged in", root.info.battery)
                        : root.info.minutes ? i18nc("%2 is how long it lasts, like 2:15", "Battery %1%, %2 left", root.info.battery, root.span(root.info.minutes))
                        : i18n("Battery %1%", root.info.battery)
                }
                Item { Layout.fillWidth: !root.shown("showBattery") || typeof root.info.battery !== "number" }
                // All of Settings: a pebble of glass like the tiles, with Settings' own sign.
                Rectangle {
                    id: allSettings
                    implicitWidth: allRow.implicitWidth + 28
                    implicitHeight: Math.max(36, allRow.implicitHeight + 16)
                    radius: 18
                    color: root.smoke ? Qt.rgba(1, 1, 1, allHover.hovered ? 0.14 : 0.08)
                        : Qt.rgba(1, 1, 1, allHover.hovered ? 0.48 : 0.34)
                    scale: allTap.pressed ? 0.97 : 1
                    Behavior on scale { NumberAnimation { duration: Math.round(160 * root.speed) } }
                    activeFocusOnTab: true
                    Keys.onSpacePressed: root.openSettings("")
                    Keys.onReturnPressed: root.openSettings("")
                    border.width: activeFocus ? 2 : 0
                    border.color: "#357F72"
                    Accessible.role: Accessible.Button
                    Accessible.name: i18n("All Settings")
                    Accessible.onPressAction: root.openSettings("")
                    GlassRim {
                        smoke: root.smoke
                    }
                    RowLayout {
                        id: allRow
                        anchors.centerIn: parent
                        spacing: 8
                        // Settings' mark: two sliders, as in the app menu.
                        Shape {
                            Layout.preferredWidth: 16
                            Layout.preferredHeight: 16
                            preferredRendererType: Shape.CurveRenderer
                            ShapePath {
                                scale: Qt.size(16 / 24, 16 / 24)
                                strokeColor: Kirigami.Theme.textColor
                                strokeWidth: 2.4
                                fillColor: "transparent"
                                capStyle: ShapePath.RoundCap
                                PathSvg { path: "M4 7h10M18 7h2M4 17h4M12 17h8M16 4v6M10 14v6" }
                            }
                        }
                        PlasmaComponents.Label {
                            text: i18n("All Settings")
                            font.weight: Font.DemiBold
                        }
                    }
                    HoverHandler {
                        id: allHover
                        cursorShape: Qt.PointingHandCursor
                    }
                    TapHandler {
                        id: allTap
                        onTapped: root.openSettings("")
                    }
                }
            }
        }
        }
        Loader {
            id: optionsView
            anchors.fill: parent
            anchors.margins: Kirigami.Units.largeSpacing
            active: root.optionsPage !== ""
            sourceComponent: Component {
                QuickOptions {
                    bridge: root
                    page: root.optionsPage
                    onDismissed: { if (root.singleControl) root.expanded = false; else root.closeOptions() }
                }
            }
            onLoaded: { root.optionsItem = item; item.focusFirst() }
            onActiveChanged: if (!active) root.optionsItem = null
        }
        Loader {
            id: bluetoothEvents
            active: root.expanded && root.optionsPage === "bluetooth"
            source: "BluetoothEvents.qml"
        }
        Connections {
            target: bluetoothEvents.item
            function onChanged() { if (optionsView.item) optionsView.item.changedExternally() }
        }

    }
}
