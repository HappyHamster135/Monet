import QtQuick
import org.kde.plasma.plasma5support as P5Support

// Only query these optional tools while the popup is visible. One request per
// tool prevents a pre-toggle snapshot from overwriting its confirmed result.
Item {
    id: tools
    required property string helper
    property bool active: false
    property bool wantAwake: false
    property bool wantMicrophone: false
    property var awake: ({})
    property bool awakeReady: false
    property var microphone: null
    property string awakeRequest: ""
    property string microphoneRequest: ""
    property bool awakeChanging: false
    property bool microphoneChanging: false
    readonly property bool awakeBusy: awakeChanging
    readonly property bool microphoneBusy: microphoneChanging
    property string awakeError: ""
    property string microphoneError: ""
    readonly property string error: [wantAwake ? awakeError : "", wantMicrophone ? microphoneError : ""].filter(Boolean).join("\n")
    readonly property string awakeCaption: !awakeReady ? i18n("Checking…") : awakeChanging ? i18n("Updating…")
        : awake.paused ? i18n("Paused") : !awake.active ? i18n("Off")
        : awake.duration > 0 ? i18n("%1 min left", Math.max(1, Math.ceil(awake.remaining / 60))) : i18n("Until turned off")
    property int serial: 0
    function source(command) { return helper + " " + command + " # quick-tool-" + (++serial) }
    function refresh() {
        if (!active) return
        if (wantAwake && !awakeRequest) {
            awakeRequest = source("keep-awake-status")
            runner.connectSource(awakeRequest)
        }
        if (wantMicrophone && !microphoneRequest) {
            microphoneRequest = source("sound devices")
            runner.connectSource(microphoneRequest)
        }
    }
    function setAwake(mode) {
        if (awakeChanging || !["off","30","60","on"].includes(mode)) return
        awakeChanging = true; awakeError = ""
        awakeRequest = source("keep-awake " + mode)
        runner.connectSource(awakeRequest)
    }
    function toggleMicrophone() {
        if (microphoneChanging || !microphone || !Number.isInteger(microphone.id)) return
        const key = microphone.key || ""
        if (key && !/^(?:[0-9a-f]{2}){1,1024}$/.test(key)) return
        microphoneChanging = true; microphoneError = ""
        microphoneRequest = source("mic-mute " + microphone.id + (microphone.muted ? " off" : " on") + (key ? " " + key : ""))
        runner.connectSource(microphoneRequest)
    }
    onActiveChanged: if (active) refresh()
    onWantAwakeChanged: if (wantAwake) refresh()
    onWantMicrophoneChanged: if (wantMicrophone) refresh()
    Timer { interval: 5000; repeat: true; running: tools.active && (tools.wantAwake || tools.wantMicrophone); onTriggered: tools.refresh() }
    P5Support.DataSource {
        id: runner
        engine: "executable"
        onNewData: (source, data) => {
            disconnectSource(source)
            let result = {}
            try { result = JSON.parse(data.stdout || "{}") || {} } catch (_) {}
            const good = data["exit code"] === 0
            if (source === tools.awakeRequest) {
                const state = result.state || result
                if (typeof state.active === "boolean") { tools.awake = state; tools.awakeReady = true }
                if (tools.awakeChanging) tools.awakeError = good && result.ok === true ? "" : i18n("Keep awake could not be changed. Try again.")
                else if (!good || typeof state.active !== "boolean") { tools.awakeReady = false; tools.awakeError = i18n("Keep awake is unavailable. Try again shortly.") }
                else tools.awakeError = ""
                tools.awakeChanging = false; tools.awakeRequest = ""
            } else if (source === tools.microphoneRequest) {
                const state = result.sound || result
                if ("microphone" in state) tools.microphone = state.microphone
                else tools.microphone = null
                if (tools.microphoneChanging) tools.microphoneError = good && result.ok === true ? "" : i18n("The microphone changed or could not be updated. Check it and try again.")
                else if (!good) tools.microphoneError = i18n("The microphone is unavailable. Try again shortly.")
                tools.microphoneChanging = false; tools.microphoneRequest = ""
            }
        }
    }
}
