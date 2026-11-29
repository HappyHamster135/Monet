// SPDX-License-Identifier: GPL-3.0-or-later
// A compact taskbar still exposes every pinned app and every grouped window.
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Window
import QtQuick.Layouts
import QtQuick.Controls as Controls
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.components as PlasmaComponents
import org.kde.kirigami as Kirigami
import org.kde.taskmanager as TaskManager

PlasmaCore.PopupPlasmaWindow {
    id: popup
    required property var tasksModel
    required property var launcher
    property var rows: []
    property string query: ""
    objectName: "monetAppsPopup"
    width: body.implicitWidth + leftPadding + rightPadding
    height: body.implicitHeight + topPadding + bottomPadding
    popupDirection: Qt.TopEdge
    animated: Kirigami.Units.shortDuration > 0
    function refresh() {
        if (!visible) return
        const selected = rows[apps.currentIndex]?.key
        let result = []
        function append(index) {
            const value = role => tasksModel.data(index, role)
            const name = String(value(TaskManager.AbstractTasksModel.AppName) || "")
            const title = String(value(Qt.DisplayRole) || name)
            const url = String(value(TaskManager.AbstractTasksModel.LauncherUrlWithoutIcon) || "")
            const windows = value(TaskManager.AbstractTasksModel.WinIdList) || []
            if (query && !(name+" "+title).toLowerCase().includes(query.toLowerCase())) return
            result.push({key:JSON.stringify([url,windows]), index:index, title:title, name:name,
                icon:value(Qt.DecorationRole), url:url,
                launch:value(TaskManager.AbstractTasksModel.IsLauncher) || value(TaskManager.AbstractTasksModel.IsStartup),
                active:!!value(TaskManager.AbstractTasksModel.IsActive)})
        }
        for (let i=0; i<tasksModel.count; ++i) {
            const index = tasksModel.makeModelIndex(i)
            if (tasksModel.data(index,TaskManager.AbstractTasksModel.IsGroupParent)) {
                for (let j=0; j<tasksModel.rowCount(index); ++j) append(tasksModel.makeModelIndex(i,j))
            } else append(index)
        }
        rows = result
        const retained = result.findIndex(row=>row.key===selected)
        apps.currentIndex = retained >= 0 ? retained : result.length ? 0 : -1
    }
    function activate(key) {
        // Resolve again: windows may disappear between a press and release.
        refresh()
        const row = rows.find(item=>item.key===key)
        if (!row) return
        visible = false
        if (!row.launch || !launcher?.openForLauncher(row.url,visualParent,false))
            tasksModel.requestActivate(row.index)
    }
    function open() {
        search.text = ""
        visible = true
        refresh()
        search.forceActiveFocus()
    }
    onQueryChanged: refresh()
    onActiveChanged: if (!active) closeLater.restart()
    Timer { id:closeLater; interval:100; onTriggered: if (!popup.active) popup.visible=false }
    Connections {
        target: popup.tasksModel
        function onDataChanged() { if (popup.visible) Qt.callLater(popup.refresh) }
        function onRowsInserted() { if (popup.visible) Qt.callLater(popup.refresh) }
        function onRowsRemoved() { if (popup.visible) Qt.callLater(popup.refresh) }
        function onRowsMoved() { if (popup.visible) Qt.callLater(popup.refresh) }
        function onModelReset() { if (popup.visible) Qt.callLater(popup.refresh) }
        function onLayoutChanged() { if (popup.visible) Qt.callLater(popup.refresh) }
    }
    mainItem: FocusScope {
        id: body
        implicitWidth: Math.min(360, (Screen.width || 640)-40)
        implicitHeight: Math.min((Screen.height || 480)-100, 400)
        Keys.onEscapePressed: { popup.visible=false; popup.visualParent?.forceActiveFocus() }
        ColumnLayout {
            anchors.fill: parent
            spacing: Kirigami.Units.smallSpacing
            PlasmaComponents.Label {
                Layout.fillWidth: true
                Layout.margins: Kirigami.Units.smallSpacing
                text: i18nd("monet","Apps")
                font.bold: true
            }
            PlasmaComponents.TextField {
                id: search
                objectName: "monetAppsSearch"
                Layout.fillWidth: true
                placeholderText: i18nd("monet","Find an app…")
                Accessible.name: placeholderText
                onTextChanged: popup.query=text
                Keys.onDownPressed: { if (apps.count) { apps.currentIndex=Math.max(0,apps.currentIndex); apps.forceActiveFocus() } }
            }
            Controls.ScrollView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.minimumHeight: 0
                contentWidth: availableWidth
                Controls.ScrollBar.horizontal.policy: Controls.ScrollBar.AlwaysOff
                ListView {
                    id: apps
                    objectName: "monetAppsList"
                    clip: true
                    model: popup.rows
                    keyNavigationEnabled: true
                    activeFocusOnTab: true
                    spacing: 2
                    Keys.onReturnPressed: if (currentItem) currentItem.clicked()
                    Keys.onEnterPressed: if (currentItem) currentItem.clicked()
                    delegate: PlasmaComponents.ItemDelegate {
                        id: entry
                        required property var modelData
                        required property int index
                        width: ListView.view.width
                        height: Math.max(44, contentItem.implicitHeight+16)
                        highlighted: ListView.isCurrentItem
                        text: modelData.title
                        Accessible.name: text+(modelData.active ? ", "+i18nd("monet","Active") : "")
                        onClicked: popup.activate(modelData.key)
                        background: Rectangle {
                            radius: 8
                            color: entry.highlighted ? Qt.alpha(Kirigami.Theme.highlightColor, .18)
                                : entry.hovered ? Qt.alpha(Kirigami.Theme.textColor, .06) : "transparent"
                            border.width: entry.highlighted ? 1 : 0
                            border.color: Qt.alpha(Kirigami.Theme.highlightColor, .7)
                        }
                        contentItem: RowLayout {
                            spacing: 10
                            Kirigami.Icon { source:entry.modelData.icon; Layout.preferredWidth:24; Layout.preferredHeight:24 }
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 0
                                PlasmaComponents.Label { text:entry.text; Layout.fillWidth:true; elide:Text.ElideRight }
                                PlasmaComponents.Label {
                                    visible: entry.modelData.name && entry.modelData.name!==entry.text
                                    text:entry.modelData.name; Layout.fillWidth:true; elide:Text.ElideRight
                                    opacity:.65; font.pointSize:Kirigami.Theme.smallFont.pointSize
                                }
                            }
                            Rectangle { visible:entry.modelData.active; width:6; height:6; radius:3; color:Kirigami.Theme.highlightColor }
                        }
                    }
                    PlasmaComponents.Label {
                        anchors.centerIn: parent
                        visible: apps.count===0
                        text: i18nd("monet","No matching apps")
                    }
                }
            }
        }
    }
}
