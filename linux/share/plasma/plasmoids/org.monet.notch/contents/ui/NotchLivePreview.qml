import QtQuick
import org.kde.plasma.workspace.dbus as DBus

// An owner-scoped lease shares live state and temporarily edits the desktop notch.
Item {
    id: preview
    required property string widgetId
    required property QtObject settings
    required property NotchTimer timer
    required property bool allowed
    property string token: ""
    property string mode: ""
    signal editRequested(string mode, string key)
    signal editFinished()
    signal sizeRequested(int width, int height)
    readonly property bool active: !!token
    readonly property var snapshot: {
        const result = {}
        for (const key of schema.keys) result[key] = settings[key]
        return result
    }
    NotchPreviewConfig { id: schema }
    function call(data) {
        return DBus.SessionBus.asyncCall({service:"org.monet.Utilities",path:"/NotchPreview",iface:"org.monet.Utilities",
            member:"Preview",signature:"(s)",arguments:[JSON.stringify(data)]})
    }
    function publish() {
        if (active && allowed) call({action:"state",id:token,settings:snapshot,source:Qt.resolvedUrl("NotchPreviewScene.qml").toString()})
    }
    function stop(notify = false) {
        const previous = token
        const wasEditing = active && !!mode
        token = ""; lease.stop(); update.stop()
        mode = ""
        if (wasEditing) editFinished()
        if (notify && previous) call({action:"ended",id:previous})
    }
    function saveSize(width,height) {
        if (active && mode === "layout") call({action:"command",id:token,width:width,height:height})
    }
    function request(data) {
        if (!enabled || String(data.widget) !== widgetId) return
        if (data.action === "stop") { if (data.id === token) stop(); return }
        if (!allowed) return
        if (data.action === "connect") {
            stop(); mode=data.mode || ""; token=data.id; lease.restart(); update.restart()
            if (mode) editRequested(mode,data.key)
            return
        }
        if (!token || data.id !== token) return
        if (data.action === "select" && mode) { mode=data.mode; editRequested(mode,data.key); return }
        if (data.action === "size" && mode === "layout") { sizeRequested(data.width,data.height); return }
        if (data.action === "edit" && schema.editable.includes(data.key)) settings[data.key] = data.value
        else if (data.action === "timer") {
            if (data.operation === "start") timer.start(data.focus === true, Date.now())
            else if (data.operation === "pause") timer.pause(Date.now())
            else if (data.operation === "resume") timer.resume(Date.now())
            else if (data.operation === "cancel") timer.cancel()
            else if (data.operation === "dismiss") timer.dismiss()
        }
        update.restart()
    }
    DBus.SignalWatcher {
        enabled: preview.enabled
        busType: DBus.BusType.Session; service:"org.monet.Utilities"; path:"/NotchPreview"; iface:"org.monet.Utilities"
        function dbusPreviewRequest(value) { try { preview.request(JSON.parse(String(value))) } catch (_) {} }
        function dbusPreviewKeep(value) { try { if (JSON.parse(String(value)).id === preview.token) lease.restart() } catch (_) {} }
        function dbusPreviewState(value) {}
        function dbusPreviewEnded(value) {}
        function dbusPreviewCommand(value) {}
    }
    Timer { id: lease; interval: 6000; onTriggered: preview.stop(true) }
    Timer { id: update; interval: 0; onTriggered: preview.publish() }
    onSnapshotChanged: if (active) update.restart()
    onAllowedChanged: if (!allowed) stop(true)
    Component.onDestruction: stop(true)
}
