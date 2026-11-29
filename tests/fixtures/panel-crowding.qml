// Diagnostic applet used only on the private crowding-test desktop.
import QtQuick
import QtQuick.Window
import QtQuick.Layouts
import org.kde.plasma.plasmoid
PlasmoidItem {
    id: probe
    preferredRepresentation: fullRepresentation
    fullRepresentation: Item { Layout.minimumWidth: 1; Layout.preferredWidth: 1; Layout.maximumWidth: 1 }
    function descendants(item) {
        let rows = [item]
        for (const child of item.children || []) rows = rows.concat(descendants(child))
        return rows
    }
    function rect(item) {
        const p = item.mapToItem(probe.Window.window.contentItem, 0, 0)
        return {x:p.x, y:p.y, width:item.width, height:item.height}
    }
    function report() {
        if (!probe.Window.window) return
        const all = descendants(probe.Window.window.contentItem)
        const containers = all.filter(item => item.isAppletContainer && item.visible && item.applet)
        const rows = containers.map(item => ({plugin:item.applet.plasmoid?.pluginName || item.applet.Plasmoid?.pluginName,
            rect:rect(item), minimum:item.Layout.minimumWidth, preferred:item.Layout.preferredWidth,
            labels:descendants(item).filter(n=>n.objectName==="compactStatusLabel").map(n=>({text:n.text, visible:n.visible, rect:rect(n)}))}))
        const tasks = containers.find(item => (item.applet.plasmoid?.pluginName || item.applet.Plasmoid?.pluginName) === "org.kde.plasma.icontasks")?.applet
        const children = tasks ? descendants(tasks) : []
        const viewport = children.find(n=>n.objectName==="monetTaskViewport")
        const buttons = children.filter(n=>["monetNextTasks","monetPreviousTasks","monetCompactApps"].includes(n.objectName))
        const popup = tasks?.monetAppsPopup
        const popupItems = popup ? descendants(popup.mainItem) : []
        const list = popupItems.find(n=>n.objectName==="monetAppsList")
        const search = popupItems.find(n=>n.objectName==="monetAppsSearch")
        Plasmoid.configuration.report = JSON.stringify({serial:Plasmoid.configuration.request, width:probe.Window.window.width,
            height:probe.Window.window.height, items:rows, overflow:tasks?.monetOverflow || false,
            compact:tasks?.monetCompactOverflow || false,
            popup:popup ? {visible:popup.visible, active:popup.active, width:popup.width, height:popup.height,
                rows:popup.rows.map(n=>({title:n.title,name:n.name,active:n.active,launch:n.launch,url:n.url})),
                index:list?.currentIndex, currentItem:!!list?.currentItem, listFocus:list?.activeFocus,
                search:search?.text, searchFocus:search?.activeFocus, launchStates:tasks?.monetLauncher?.states} : null,
            viewport:viewport ? {rect:rect(viewport), offset:viewport.contentX, contentWidth:viewport.contentWidth, clip:viewport.clip} : null,
            buttons:buttons.map(n=>({name:n.objectName,enabled:n.enabled,visible:n.visible,rect:rect(n)})),
            tasks:children.filter(n=>n.inPopup===false && n.index>=0).map(n=>({appId:n.appId,index:n.index,rect:rect(n)}))})
    }
    function capture() {
        const task = descendants(probe.Window.window.contentItem).find(n=>n.monetAppsPopup!==undefined)
        if (task?.monetAppsPopup?.visible)
            task.monetAppsPopup.mainItem.grabToImage(result=>result.saveToFile(Plasmoid.configuration.capture))
    }
    Connections { target: Plasmoid.configuration; function onRequestChanged() { settled.restart() } function onCaptureChanged() { probe.capture() } }
    Timer { id:settled; interval:180; onTriggered:probe.report() }
}
