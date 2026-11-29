import QtQuick
import org.kde.plasma.plasma5support as P5Support

Item {
    id: history
    visible: false
    required property string helper
    property bool watching: false
    property bool suspended: false
    property bool ready: false
    property bool busy: false
    property bool canUndo: false
    property bool canRedo: false
    property bool canRestore: false
    property string session: ""
    property string problem: ""
    property var layouts: []
    property var preview: []
    property string previewId: ""
    property int serial: 0
    readonly property string connectedScreens: JSON.stringify(Application.screens.map(screen => screen.name).sort())
    onConnectedScreensChanged: checkpoint()
    signal restored()
    signal aboutToRequest(string action)
    function start() {
        if (watching && session) return
        session = Date.now().toString(36) + "-" + Math.random().toString(36).slice(2)
        ready = false; canUndo = false; canRedo = false; canRestore = false
        request("begin")
    }
    function checkpoint() { if (ready && watching && !suspended) settle.restart() }
    Timer { id: settle; interval: 350; onTriggered: if (!history.busy && !history.suspended) history.request("capture") }
    function request(action, argument = "") {
        if (busy || !session) return
        aboutToRequest(action)
        if (action === "begin" || action === "capture") argument = encode(connectedScreens)
        if (action === "preview") { previewId = argument; preview = [] }
        busy = true
        problem = ""
        const quote = value => "'" + String(value).replace(/'/g,"'\\''") + "'"
        runner.connectSource(helper + " desktop-layout " + quote(session) + " " + action +
            (argument ? " " + quote(argument) : "") + " # layout-" + (++serial))
    }
    function save(name) {
        request("save", encode(name))
    }
    function encode(value) {
        // Encode Unicode without passing user-supplied shell syntax.
        const bytes = unescape(encodeURIComponent(value))
        return Array.from(bytes).map(c => c.charCodeAt(0).toString(16).padStart(2,"0")).join("")
    }
    P5Support.DataSource {
        id: runner
        engine: "executable"
        onNewData: (source, data) => {
            disconnectSource(source)
            history.busy = false
            try {
                const reply = JSON.parse(data.stdout)
                if (data["exit code"] !== 0 || !reply.ok) throw new Error(reply.problem || qsTr("Could not read the desktop layout."))
                history.ready = true
                history.canUndo = reply.canUndo; history.canRedo = reply.canRedo; history.canRestore = reply.canRestore
                if (reply.layouts) history.layouts = reply.layouts
                if (reply.preview) history.preview = reply.preview
                if (/ (undo|redo|restore|apply) /.test(source)) history.restored()
            } catch (error) { history.problem = String(error.message || error) }
        }
    }
    // Observe direct applet drags and native config pages as well as Monet's
    // controls. This timer stops completely when the editor is closed.
    Timer { interval: 5000; repeat: true; running: history.watching && history.ready && !history.suspended && !history.busy
        onTriggered: history.request("capture") }
}
