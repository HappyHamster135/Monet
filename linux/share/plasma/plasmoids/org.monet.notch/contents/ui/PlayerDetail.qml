import QtQuick
import org.kde.plasma.plasma5support as P5

// One bounded snapshot per detail tab, scoped to the selected player and track.
// Separate readers let Up next respond while a lyric provider is still loading.
Item {
    id: request
    visible: false
    required property string selection
    required property string detail
    required property string command
    required property bool selected
    property var snapshot: ({})
    property int revision: 0
    property int loadedRevision: -1
    property bool inFlight: false
    property int requestedRevision: -1
    property string requestedSelection: ""
    property string signature: ""
    property double expiresAt: 0
    readonly property bool fresh: loadedRevision === revision
    readonly property bool busy: selected && !fresh

    function invalidate(clear = false) {
        ++revision
        expiresAt = 0
        if (clear) { snapshot = ({}); signature = "" }
        if (selected && selection) dispatch.restart()
    }
    function ensure() {
        if (!selected || !selection) return
        if (fresh && Date.now() >= expiresAt) invalidate()
        if (!fresh && !inFlight) dispatch.restart()
    }
    onSelectionChanged: invalidate(true)
    onSelectedChanged: if (selected) ensure()
    Component.onCompleted: ensure()

    Timer {
        id: dispatch
        interval: 0
        onTriggered: {
            if (request.inFlight || !request.selected || !request.selection || request.fresh) return
            const payload = JSON.parse(request.selection)
            payload.detail = request.detail
            // The executable engine retains source results briefly after disconnect.
            // An explicit refresh must not receive a previous process's cached reply.
            payload.requestId = request.revision + ":" + Date.now()
            const bytes = unescape(encodeURIComponent(JSON.stringify(payload)))
            const key = Array.from(bytes, c => c.charCodeAt(0).toString(16).padStart(2, "0")).join("")
            request.requestedRevision = request.revision
            request.requestedSelection = request.selection
            request.inFlight = true
            reader.connectSource(request.command + key)
        }
    }
    P5.DataSource {
        id: reader
        engine: "executable"; connectedSources: []
        onNewData: (source, data) => {
            disconnectSource(source)
            request.inFlight = false
            if (request.requestedRevision !== request.revision || request.requestedSelection !== request.selection) {
                request.ensure()
                return
            }
            let state = {}
            try { state = JSON.parse(data.stdout) } catch (_) {}
            const expected = JSON.parse(request.requestedSelection)
            if (!state || typeof state !== "object" || state.service !== expected.service ||
                    (expected.trackId && state.trackId !== expected.trackId)) state = ({})
            const available = !!state.service
            delete state.playing // Playback state is already live on the selected MPRIS player.
            // Reconfirm freshness without resetting an unchanged ListView model.
            const signature = JSON.stringify(state)
            if (signature !== request.signature) {
                request.snapshot = state
                request.signature = signature
            }
            request.expiresAt = Date.now() + (!available || state.lyrics?.status === "unavailable" ? 5000
                : request.detail === "queue" ? 30000 : state.lyrics?.status === "missing" ? 60000 : 3600000)
            request.loadedRevision = request.revision
        }
    }
}
