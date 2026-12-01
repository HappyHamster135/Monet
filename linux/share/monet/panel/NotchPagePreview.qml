import QtQuick
import QtQuick.Controls as C
import org.kde.plasma.workspace.dbus as DBus

Item {
    id: preview
    property string pageKey: "music"
    property int widgetId: 0
    property bool requested: false
    property bool hostActive: !!Window.window?.visible && Window.window.visibility !== Window.Minimized
    readonly property bool watching: requested && visible && hostActive
    property string token: ""
    property var values: ({})
    property string sceneSource: ""
    property string problem: ""
    readonly property bool ready: !!scene.item?.previewReady
    readonly property string currentPage: scene.item?.currentRoute || pageKey
    readonly property real actualWidth: scene.item?.previewWidth || 464
    readonly property real actualHeight: scene.item?.previewHeight || 316
    readonly property real aspectRatio: actualHeight/actualWidth
    property int epoch: 0
    property int operationEpoch: 0
    property DBus.DBusPendingReply pending
    Accessible.name: qsTr("Interactive notch preview")
    function call(data) {
        return DBus.SessionBus.asyncCall({service:"org.monet.Utilities",path:"/NotchPreview",iface:"org.monet.Utilities",
            member:"Preview",signature:"(s)",arguments:[JSON.stringify(data)]})
    }
    function stop() {
        epoch++
        if (token) call({action:"stop",id:token})
        token = ""; pending = null; firstState.stop(); enlarged.close()
        scene.source = ""; sceneSource = ""; values = ({})
    }
    function start() {
        stop(); problem = ""
        if (!watching || !widgetId) return
        operationEpoch = epoch
        pending = call({action:"start",widget:widgetId,key:pageKey})
        firstState.restart()
        if (pending.isFinished) finished()
    }
    function finished() {
        if (!pending?.isFinished) return
        const reply = pending, current = operationEpoch === epoch
        pending = null
        try {
            const data = reply.isValid ? JSON.parse(String(reply.value)) : {ok:false}
            if (!current || !watching) { if (data.id) call({action:"stop",id:data.id}); return }
            if (!data.ok) throw new Error("Unavailable")
            token = data.id
        } catch (_) { stop(); problem = qsTr("Interactive preview is unavailable. Try again.") }
    }
    function edit(key,value) { if (token) call({action:"edit",id:token,key:key,value:value}) }
    function timer(operation,focus) { if (token) call({action:"timer",id:token,operation:operation,focus:focus}) }
    Connections { target: preview.pending; function onFinished() { preview.finished() } }
    onPageKeyChanged: if (scene.item) scene.item.selectedPage = pageKey
    onWidgetIdChanged: start()
    onWatchingChanged: if (watching) start(); else stop()
    Component.onDestruction: stop()
    Timer { interval: 900; repeat: true; running: preview.watching && !!preview.token
        onTriggered: preview.call({action:"keep",id:preview.token}) }
    Timer { id: firstState; interval: 10000
        onTriggered: { preview.stop(); preview.problem = qsTr("This page could not be previewed. Try again.") } }
    DBus.SignalWatcher {
        enabled: preview.watching; busType: DBus.BusType.Session; service:"org.monet.Utilities"; path:"/NotchPreview"; iface:"org.monet.Utilities"
        function dbusPreviewRequest(value) {}
        function dbusPreviewKeep(value) {}
        function dbusPreviewState(value) {
            try {
                const state = JSON.parse(String(value))
                if (state.id !== preview.token) return
                preview.values = state.settings
                if (!scene.item && !preview.sceneSource) {
                    preview.sceneSource = state.source
                    scene.setSource(state.source,{values:state.settings,selectedPage:preview.pageKey,widgetId:String(preview.widgetId),
                        embeddedTools:typeof notchEmbeddedTools !== "undefined" ? notchEmbeddedTools : null})
                }
                preview.problem = ""; firstState.stop()
            } catch (_) { preview.problem = qsTr("Interactive preview is unavailable. Try again.") }
        }
        function dbusPreviewEnded(value) {
            try { if (JSON.parse(String(value)).id === preview.token) {
                preview.stop(); preview.problem = qsTr("Preview paused. Resume to try this page.")
            }} catch (_) {}
        }
    }
    Loader {
        id: scene
        objectName: "notchPreviewLoader"
        parent: enlarged.opened ? enlarged.contentItem : preview
        width: preview.actualWidth; height: preview.actualHeight
        readonly property real fit: Math.min(parent.width/width,parent.height/height)
        scale: Math.max(0.1,fit); transformOrigin: Item.TopLeft
        x: (parent.width-width*scale)/2; y: (parent.height-height*scale)/2
        onStatusChanged: if (status === Loader.Error) preview.problem = qsTr("Interactive preview is unavailable. Try again.")
    }
    Binding { target: scene.item; property: "values"; value: preview.values; when: !!scene.item }
    Connections {
        target: scene.item
        function onSettingsEdited(key,value) { preview.edit(key,value) }
        function onTimerRequested(operation,focus) { preview.timer(operation,focus) }
    }
    Column {
        anchors.centerIn: parent; width: parent.width-20; spacing: 10
        visible: !scene.item
        C.BusyIndicator { anchors.horizontalCenter: parent.horizontalCenter; running: !preview.problem && preview.watching }
        C.Label { width: parent.width; text: preview.problem || qsTr("Opening interactive preview…"); color: "#d2d2db"; wrapMode: Text.Wrap; horizontalAlignment: Text.AlignHCenter; font.pixelSize: 12 }
        C.Button { anchors.horizontalCenter: parent.horizontalCenter; visible: !!preview.problem; text: qsTr("Retry"); onClicked: preview.start() }
    }
    function enlarge() { if (scene.item) enlarged.open() }
    C.Popup {
        id: enlarged
        objectName: "enlargedNotchPreview"
        parent: C.Overlay.overlay
        width: Math.min(preview.actualWidth+24,parent ? parent.width-24 : preview.actualWidth+24)
        height: Math.min((width-24)*preview.aspectRatio+24,parent ? parent.height-24 : preview.actualHeight+24)
        x: (parent.width-width)/2; y: (parent.height-height)/2
        padding: 12; focus: true; modal: true
        background: Rectangle { radius: 18; color: "#242427"; border.color: "#55555e" }
        contentItem: Item {}
    }
}
