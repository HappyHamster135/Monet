import QtQuick

// Preview the real items without fighting Plasma's layout or writing settings
// on every pointer event. Only the final drop changes the saved order.
MouseArea {
    id: area
    objectName: "panelItemDragArea"
    required property var entries
    property bool vertical: false
    // A narrow grip can drag a full row without intercepting its controls.
    property real boundsWidth: width
    property color liftedBackground: "transparent"
    property bool commitPending: false
    readonly property bool reversed: !vertical && Qt.application.layoutDirection === Qt.RightToLeft
    property int heldId: 0
    property point origin
    property point pointer
    property bool moving: false
    property bool settling: false
    property var destination: null
    property var snapshots: []
    property var positions: ({})
    signal chosen(int appletId)
    signal reordered(int appletId, int targetId, bool after)
    acceptedButtons: Qt.LeftButton
    hoverEnabled: true
    preventStealing: moving
    cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
    // Focus the grabbed point, not the whole list. Scroll views otherwise
    // reveal the bottom of a tall drag area mid-gesture and move the target.
    Item { id: focusPoint; x: area.origin.x; y: area.origin.y; width: 1; height: 1 }

    function rect(entry) {
        const item = entry.item
        if (!item || !item.visible || item.width <= 0 || item.height <= 0) return null
        const p = item.mapToItem(area, 0, 0)
        return Qt.rect(p.x, p.y, item.width, item.height)
    }
    function inside(r, x, y) { return r && x >= r.x && y >= r.y && x < r.x+r.width && y < r.y+r.height }
    function reset() {
        moving = false; settling = false; heldId = 0; destination = null
        snapshots = []; positions = ({})
    }
    function capture() {
        snapshots = entries.map(entry => ({id:entry.id, item:entry.item, rect:rect(entry)}))
            .filter(entry => entry.rect).sort((a,b) => {
                if (vertical) return a.rect.y-b.rect.y
                if (a.rect.y >= b.rect.y+b.rect.height) return 1
                if (b.rect.y >= a.rect.y+a.rect.height) return -1
                return reversed ? b.rect.x-a.rect.x : a.rect.x-b.rect.x
            })
        arrange()
    }
    function arrange() {
        const order = snapshots.filter(entry => entry.id !== heldId)
        const held = snapshots.find(entry => entry.id === heldId)
        if (!held) return
        const target = destination && order.findIndex(entry => entry.id === destination.id)
        if (destination && target >= 0) order.splice(target+(destination.after ? 1 : 0), 0, held)
        else order.splice(snapshots.indexOf(held), 0, held)
        const wrapped = !vertical && snapshots.some((entry,i) => i>0 && entry.rect.y >= snapshots[i-1].rect.y+snapshots[i-1].rect.height)
        const next = {}
        let cursor = vertical ? snapshots[0].rect.y : reversed ? snapshots[0].rect.x+snapshots[0].rect.width : snapshots[0].rect.x
        order.forEach((entry,i) => {
            const r = entry.rect
            const slot = snapshots[i].rect
            next[entry.id] = wrapped ? Qt.point(slot.x,slot.y)
                : vertical ? Qt.point(r.x,cursor) : Qt.point(reversed ? cursor-r.width : cursor,r.y)
            if (i+1 < snapshots.length) {
                const following = snapshots[i+1].rect
                const gap = vertical ? following.y-slot.y-slot.height
                    : reversed ? slot.x-following.x-following.width : following.x-slot.x-slot.width
                cursor += (vertical ? r.height+gap : (r.width+gap)*(reversed ? -1 : 1))
            }
        })
        positions = next
    }
    function updateDrop(x, y) {
        pointer = Qt.point(x,y)
        let next = null
        if (x >= 0 && y >= 0 && x <= boundsWidth && y <= height) {
            let best = Infinity
            for (const entry of snapshots) {
                if (entry.id === heldId) continue
                const r = entry.rect
                const dx = Math.max(r.x-x, 0, x-r.x-r.width)
                const dy = Math.max(r.y-y, 0, y-r.y-r.height)
                const distance = dx*dx + dy*dy
                if (distance >= best) continue
                best = distance
                const end = vertical ? y >= r.y+r.height/2 : x >= r.x+r.width/2
                next = {id:entry.id, after:reversed ? !end : end}
            }
        }
        if (next?.id !== destination?.id || next?.after !== destination?.after) {
            destination = next
            arrange()
        }
    }
    onPressed: mouse => {
        if (settling || commitPending) { mouse.accepted = false; return }
        reset()
        const entry = entries.find(e => inside(rect(e), mouse.x, mouse.y))
        if (!entry) { mouse.accepted = false; return }
        heldId = entry.id
        origin = Qt.point(mouse.x, mouse.y); pointer = origin
        capture()
        focusPoint.forceActiveFocus()
    }
    onPositionChanged: mouse => {
        if (!heldId || !pressed || settling) return
        if (Math.hypot(mouse.x-origin.x, mouse.y-origin.y) >= Qt.styleHints.startDragDistance) moving = true
        if (moving) updateDrop(mouse.x, mouse.y)
    }
    onReleased: mouse => {
        if (moving) {
            updateDrop(mouse.x, mouse.y)
            if (destination) {
                settling = true; moving = false
                reordered(heldId, destination.id, destination.after)
                return
            }
        } else if (heldId) chosen(heldId)
        reset()
    }
    onCanceled: if (!settling) reset()
    onEnabledChanged: if (!enabled) reset()
    Keys.onEscapePressed: event => { if (heldId && !settling) { reset(); event.accepted = true } else event.accepted = false }
    // Keep the preview in its final position until the saved layout catches up,
    // avoiding a flash back to the old order during the asynchronous commit.
    Timer { interval: 180; repeat: true; running: area.settling; onTriggered: if (!area.commitPending) area.reset() }
    Repeater {
        model: area.snapshots
        ShaderEffectSource {
            id: preview
            required property var modelData
            objectName: "panelDragPreview-"+modelData.id
            readonly property bool held: modelData.id === area.heldId
            readonly property point slot: area.positions[modelData.id] || Qt.point(modelData.rect.x,modelData.rect.y)
            visible: area.moving || area.settling
            sourceItem: modelData.item
            hideSource: visible
            live: true
            smooth: true
            width: modelData.rect.width; height: modelData.rect.height
            x: held && area.moving ? Math.max(0,Math.min(area.boundsWidth-width,modelData.rect.x+area.pointer.x-area.origin.x)) : slot.x
            y: held && area.moving ? Math.max(0,Math.min(area.height-height,modelData.rect.y+area.pointer.y-area.origin.y)) : slot.y
            z: held ? 2 : 1
            Rectangle { anchors.fill: parent; z: -1; radius: 10; color: preview.held ? area.liftedBackground : "transparent" }
            Behavior on x { enabled: (area.moving && !preview.held) || area.settling; NumberAnimation { duration: 120; easing.type: Easing.OutCubic } }
            Behavior on y { enabled: (area.moving && !preview.held) || area.settling; NumberAnimation { duration: 120; easing.type: Easing.OutCubic } }
        }
    }
}
