import QtQuick
import org.kde.plasma.workspace.dbus as DBus

// A lease keeps only the chosen desktop notch in edit mode. No second renderer.
Item {
    id: edit
    property int widgetId: 0
    property string mode: "pages"
    property string pageKey: "sections"
    property int draftWidth: 464
    property int draftHeight: 420
    property bool requested: false
    property bool hostActive: true
    readonly property bool watching: requested && hostActive && visible && widgetId > 0
    property string token: ""
    property bool ready: false
    property string problem: ""
    property int epoch: 0
    property int operationEpoch: 0
    property DBus.DBusPendingReply pending
    signal finished()
    signal commandRequested(string command)
    function call(data) {
        return DBus.SessionBus.asyncCall({service:"org.monet.Utilities",path:"/NotchPreview",iface:"org.monet.Utilities",
            member:"Preview",signature:"(s)",arguments:[JSON.stringify(data)]})
    }
    function stop() {
        epoch++
        if (token) call({action:"stop",id:token})
        token=""; ready=false; pending=null; firstState.stop()
    }
    function start() {
        stop(); problem=""
        if (!watching) return
        operationEpoch=epoch
        pending=call({action:"start",widget:widgetId,mode:mode,key:pageKey})
        firstState.restart()
        if (pending.isFinished) accepted()
    }
    function accepted() {
        if (!pending?.isFinished) return
        const reply=pending, current=operationEpoch===epoch
        pending=null
        try {
            const data=reply.isValid ? JSON.parse(String(reply.value)) : {ok:false}
            if (!current || !watching) { if (data.id) call({action:"stop",id:data.id}); return }
            if (!data.ok) throw new Error("Unavailable")
            token=data.id; selection.restart()
        } catch (_) { stop(); problem=qsTr("Could not enter notch edit mode. Try again.") }
    }
    function select() {
        if (!token) return
        call({action:"select",id:token,mode:mode,key:pageKey})
        size.restart()
    }
    function resize() {
        if (token && mode === "layout") call({action:"size",id:token,width:draftWidth,height:draftHeight})
    }
    Connections { target: edit.pending; function onFinished() { edit.accepted() } }
    onWatchingChanged: if (watching) start(); else stop()
    onWidgetIdChanged: start()
    onModeChanged: selection.restart()
    onPageKeyChanged: selection.restart()
    onDraftWidthChanged: size.restart()
    onDraftHeightChanged: size.restart()
    Component.onDestruction: stop()
    Timer { id: selection; interval: 0; onTriggered: edit.select() }
    Timer { id: size; interval: 16; onTriggered: edit.resize() }
    Timer { interval: 900; repeat: true; running: edit.watching && !!edit.token
        onTriggered: edit.call({action:"keep",id:edit.token}) }
    Timer { id: firstState; interval: 10000
        onTriggered: { edit.stop(); edit.problem=qsTr("Could not enter notch edit mode. Try again.") } }
    DBus.SignalWatcher {
        enabled: edit.watching; busType: DBus.BusType.Session; service:"org.monet.Utilities"; path:"/NotchPreview"; iface:"org.monet.Utilities"
        function dbusPreviewRequest(value) {}
        function dbusPreviewKeep(value) {}
        function dbusPreviewState(value) {
            try { if (JSON.parse(String(value)).id === edit.token) { edit.ready=true; firstState.stop(); edit.problem="" } } catch (_) {}
        }
        function dbusPreviewEnded(value) {
            try { if (JSON.parse(String(value)).id === edit.token) { edit.stop(); edit.finished() } } catch (_) {}
        }
        function dbusPreviewCommand(value) {
            try { const data=JSON.parse(String(value)); if (data.id === edit.token) edit.commandRequested(data.command) } catch (_) {}
        }
    }
}
