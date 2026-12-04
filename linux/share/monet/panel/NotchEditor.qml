pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as C
import QtQuick.Templates as T
import org.kde.kirigami as K

ColumnLayout {
    id: editor
    objectName: "notchVisualEditor"
    property var notchState: ({})
    property bool busy: false
    property bool previewActive: !!Window.window?.visible && Window.window.visibility !== Window.Minimized
    property int page: 0
    property bool showNavigation: true
    property bool showIntroduction: true
    property string selected: "sections"
    property bool editPaused: false
    onPageChanged: editPaused = false
    property string shortcutSide: "left"
    readonly property var choices: notchState.layout || ({})
    property int draftWidth: 464
    property int draftHeight: 420
    property bool resizing: false
    function syncSize() {
        if (resizing || busy) return
        draftWidth = choices.expandedWidth || 464
        draftHeight = choices.toolHeight || 420
    }
    onChoicesChanged: Qt.callLater(syncSize)
    property string pendingDesktopCommand: ""
    onBusyChanged: if (!busy) Qt.callLater(() => {
        if (busy) return
        syncSize()
        if (pendingDesktopCommand) { const command=pendingDesktopCommand; pendingDesktopCommand=""; requested(command) }
    })
    function previewSize(width, height) {
        draftWidth = Math.max(340, Math.min(640, Math.round(width/2)*2))
        draftHeight = Math.max(316, Math.min(640, Math.round(height/2)*2))
    }
    function saveSize() {
        resizing = false
        if (draftWidth !== (choices.expandedWidth || 464) || draftHeight !== (choices.toolHeight || 420))
            requested("size-"+draftWidth+"-"+draftHeight)
    }
    readonly property var options: notchState.options || ({})
    readonly property var tabs: notchState.pages || notchState.tabs || []
    readonly property bool enabledNotch: !!notchState.mode && notchState.mode !== "off"
    readonly property color accent: dark ? "#4DB4A0" : "#357F72"
    readonly property bool dark: K.Theme.backgroundColor.hslLightness < 0.5
    readonly property color ink: dark ? "#F1EEE8" : "#1C1B19"
    readonly property color surface: dark ? "#2a2927" : "#F3F2EF"
    readonly property color field: dark ? "#1F1E1C" : "#FBFAF7"
    readonly property color outline: dark ? "#353432" : "#E9E8E5"
    readonly property var basicSections: [
        {key:"music",name:qsTr("Music"),icon:"media-playback-start"}, {key:"activity",name:qsTr("Activity"),icon:"view-history"},
        {key:"time",name:qsTr("Time"),icon:"chronometer"}, {key:"calendar",name:qsTr("Calendar"),icon:"view-calendar"},
        {key:"notes",name:qsTr("Notes"),icon:"document-edit"}, {key:"camera",name:qsTr("Camera"),icon:"camera-web"},
        {key:"clipboard",name:qsTr("Clipboard"),icon:"edit-paste"}, {key:"tools",name:qsTr("Tools"),icon:"applications-utilities"},
        {key:"agents",name:qsTr("AI agents"),icon:"dialog-scripts"}, {key:"notifications",name:qsTr("Notifications"),icon:"notifications"}]
    readonly property var basicShortcuts: [
        {key:"controls",name:qsTr("Controls"),icon:"configure"}, {key:"mixer",name:qsTr("Volume mixer"),icon:"audio-volume-high"},
        {key:"files",name:qsTr("File shelf"),icon:"folder-open"}].concat(basicSections)
    readonly property var allShortcuts: [{key:"none",name:qsTr("None"),icon:"list-add"}].concat(
        notchState.shortcuts?.length ? notchState.shortcuts.map(row => Object.assign({},row,{name:row.label})) : basicShortcuts)
    readonly property var sections: notchState.shortcuts?.length ? allShortcuts.filter(row => row.pageChoice) : basicSections
    readonly property var ordered: tabs.concat(basicSections.map(s => s.key).filter(key => !tabs.includes(key)))
    readonly property var pickerGroups: [{key:"all",label:qsTr("All sections")},
        {key:"media",label:qsTr("Media")},{key:"writing",label:qsTr("Writing")},
        {key:"capture",label:qsTr("Capture")},{key:"planning",label:qsTr("Planning")},
        {key:"files",label:qsTr("Files")},{key:"system",label:qsTr("System")},
        {key:"desktop",label:qsTr("Desktop")},{key:"input",label:qsTr("Mouse and keyboard")},
        {key:"display",label:qsTr("Display")}]
    readonly property var pageGroups: pickerGroups.filter(group => group.key === "all" || sections.some(row => row.group === group.key))
    function pageCommand(key, operation) { return (notchState.pages ? "page-" : "tab-")+key+"-"+operation }
    ListModel { id: sectionRows }
    function syncRows() {
        if (!sectionRows.count) ordered.forEach(key => sectionRows.append({key:key}))
        else ordered.forEach((key,index) => {
            if (!Array.from({length:sectionRows.count},(_,i)=>sectionRows.get(i).key).includes(key)) sectionRows.append({key:key})
            for (let at=index; at<sectionRows.count; at++) {
                if (sectionRows.get(at).key === key) { if (at !== index) sectionRows.move(at,index,1); break }
            }
        })
        while (sectionRows.count > ordered.length) sectionRows.remove(sectionRows.count-1)
    }
    Component.onCompleted: { syncRows(); syncSize() }
    onOrderedChanged: syncRows()
    signal requested(string command)
    spacing: 14
    function info(key) { return allShortcuts.find(s => s.key === key) || allShortcuts[0] }
    function rail(side) { const value = choices[side+"Rail"] ?? (side === "left" ? "time" : "controls,mixer,files"); return value === "none" ? [] : String(value).split(",") }
    function setShortcut(index, key) {
        if (busy || index < 0 || index >= 4) return
        let rows = rail(shortcutSide).slice(); rows[index] = key
        rows = rows.filter((value, at) => value && value !== "none" && rows.indexOf(value) === at)
        if (rows.join(",") !== rail(shortcutSide).join(","))
            requested("rail-"+shortcutSide+"-"+(rows.join(",") || "none"))
    }
    function moveTab(key, target, after) {
        const rows = tabs.filter(value => value !== key), to = rows.indexOf(target)
        if (!tabs.includes(key) || to < 0 || busy) return
        rows.splice(to+(after ? 1 : 0), 0, key)
        if (rows.join(",") !== tabs.join(",")) { selected="sections"; requested((notchState.pages ? "pages-" : "tabs-")+rows.join(",")) }
    }
    function editShortcut(button, side, index) {
        if (busy) return
        shortcutPicker.addingPage = false
        shortcutSide = side
        shortcutPicker.slot = index
        const point = button.mapToItem(shortcutPicker.parent, 0, button.height+6)
        shortcutPicker.x = Math.max(12, Math.min(point.x, shortcutPicker.parent.width-shortcutPicker.width-12))
        shortcutPicker.y = Math.max(12, Math.min(point.y, shortcutPicker.parent.height-shortcutPicker.height-12))
        shortcutPicker.open()
    }
    C.Popup {
        id: shortcutPicker
        objectName: "notchShortcutPicker"
        parent: C.Overlay.overlay
        property int slot: 0
        property bool addingPage: false
        readonly property string currentKey: addingPage ? "none" : editor.rail(editor.shortcutSide)[slot] || "none"
        width: Math.min(380, parent ? parent.width-24 : 380)
        height: Math.min(520, parent ? parent.height-24 : 520)
        padding: 14; focus: true
        onOpened: {
            shortcutCategory.currentIndex = 0
            shortcutSearch.clear()
            shortcutChoices.currentIndex = Math.max(0,shortcutChoices.model.findIndex(row => row.key === currentKey))
            shortcutChoices.forceActiveFocus()
        }
        background: Rectangle { radius: 16; color: editor.surface; border.color: editor.outline }
        contentItem: ColumnLayout {
            spacing: 8
            Title { text: shortcutPicker.addingPage ? qsTr("Add page") : shortcutPicker.currentKey === "none" ? qsTr("Add shortcut") : qsTr("Replace shortcut") }
            Help { text: shortcutPicker.addingPage ? qsTr("Choose a page for your notch. You can drag it into place afterward.") : qsTr("Choose a section or search for a feature.") }
            C.TextField {
                id: shortcutSearch
                objectName: "notchShortcutSearch"
                Layout.fillWidth: true; color: editor.ink; selectByMouse: true
                placeholderText: qsTr("Find a feature…")
                Accessible.name: placeholderText
                background: Rectangle { radius: 10; color: editor.field; border.color: shortcutSearch.activeFocus ? editor.accent : editor.outline }
                onAccepted: if (shortcutChoices.count) shortcutChoices.choose(Math.max(0,shortcutChoices.currentIndex))
                Keys.onDownPressed: { shortcutChoices.forceActiveFocus(); shortcutChoices.currentIndex = 0 }
            }
            MenuChoice {
                id: shortcutCategory
                objectName: "notchShortcutCategory"
                Layout.fillWidth: true; model: shortcutPicker.addingPage ? editor.pageGroups : editor.pickerGroups; textRole: "label"
                Accessible.name: qsTr("Feature section")
            }
            ListView {
                id: shortcutChoices
                objectName: "notchShortcutChoices"
                Layout.fillWidth: true; Layout.fillHeight: true
                clip: true; spacing: 3
                model: {
                    const words = shortcutSearch.text.toLocaleLowerCase().trim().split(/\s+/).filter(Boolean)
                    const group = shortcutCategory.model[shortcutCategory.currentIndex]?.key || "all"
                    return editor.allShortcuts.filter(row => (!shortcutPicker.addingPage || row.pageChoice && !editor.tabs.includes(row.key))
                        && (group === "all" || row.group === group)
                        && words.every(word => (row.name+" "+(row.terms || "")).toLocaleLowerCase().includes(word)))
                        .sort((a,b) => editor.pickerGroups.findIndex(g=>g.key===a.group)-editor.pickerGroups.findIndex(g=>g.key===b.group)
                            || Number(!!b.pageChoice)-Number(!!a.pageChoice) || a.name.localeCompare(b.name))
                }
                onModelChanged: currentIndex = Math.max(0,model.findIndex(row => row.key === shortcutPicker.currentKey))
                onCurrentIndexChanged: positionViewAtIndex(currentIndex, ListView.Contain)
                highlightMoveDuration: 0
                keyNavigationEnabled: true
                C.ScrollBar.vertical: C.ScrollBar {}
                Keys.onReturnPressed: shortcutChoices.choose(currentIndex)
                Keys.onEnterPressed: shortcutChoices.choose(currentIndex)
                function choose(index) {
                    const key = model[index]?.key
                    if (!key) return
                    shortcutPicker.close()
                    if (shortcutPicker.addingPage) {
                        editor.selected = key
                        editor.requested(editor.pageCommand(key,"show"))
                    } else editor.setShortcut(shortcutPicker.slot, key)
                }
                delegate: Column {
                    id: featureRow
                    required property var modelData
                    required property int index
                    width: shortcutChoices.width; spacing: 5
                    TextLabel {
                        width: parent.width
                        visible: !!featureRow.modelData.groupLabel && (featureRow.index === 0 || shortcutChoices.model[featureRow.index-1]?.group !== featureRow.modelData.group)
                        text: featureRow.modelData.groupLabel || ""
                        font.pixelSize: 12; font.weight: Font.DemiBold; opacity: .65
                        topPadding: 8; bottomPadding: 3
                    }
                    ActionButton {
                        objectName: "notchPickShortcut-"+featureRow.modelData.key
                        width: parent.width
                        text: featureRow.modelData.key === "none" ? qsTr("Remove shortcut") : featureRow.modelData.name
                        Accessible.description: featureRow.modelData.external ? qsTr("Opens in its own window") : ""
                        icon.name: featureRow.modelData.key === "none" ? "edit-delete" : featureRow.modelData.icon
                        checked: !shortcutPicker.addingPage && shortcutPicker.currentKey === featureRow.modelData.key
                        marked: shortcutChoices.activeFocus && shortcutChoices.currentIndex === featureRow.index
                        enabled: !editor.busy && (featureRow.modelData.key !== "none" || shortcutPicker.currentKey !== "none")
                        onClicked: shortcutChoices.choose(featureRow.index)
                    }
                }
                TextLabel { anchors.centerIn: parent; visible: !shortcutChoices.count; text: qsTr("No matching features") }
            }
        }
    }
    component TextLabel: C.Label { color: editor.ink }
    component Title: TextLabel { Layout.fillWidth: true; wrapMode: Text.Wrap; font.weight: Font.DemiBold; font.pixelSize: 16 }
    component Help: TextLabel { Layout.fillWidth: true; wrapMode: Text.Wrap; opacity: 0.65; font.pixelSize: 13 }
    component Card: C.Pane {
        Layout.fillWidth: true; Layout.minimumWidth: 0; padding: 20
        background: Rectangle { radius: 16; color: editor.surface; border.width: 1; border.color: editor.outline }
    }
    // Fully styled here. The desktop style's editable cursor assumes a TextField
    // and cannot be inherited when the visible content is our own label.
    component MenuChoice: T.ComboBox {
        id: choice
        displayText: currentText.length ? currentText[0].toUpperCase()+currentText.slice(1) : ""
        wheelEnabled: false; hoverEnabled: true
        implicitWidth: Math.max(120, implicitContentWidth + leftPadding + rightPadding)
        implicitHeight: 40; leftPadding: 12; rightPadding: 30
        contentItem: TextLabel { text: choice.displayText; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight; color: editor.ink }
        indicator: TextLabel { text: "⌄"; x: choice.width-width-12; anchors.verticalCenter: parent.verticalCenter; color: editor.ink }
        background: Rectangle { radius: 10; color: editor.field; border.color: choice.visualFocus ? editor.accent : editor.outline }
        popup: C.Popup {
            y: choice.height+4; width: choice.width; padding: 5
            height: Math.min(280,contentItem.implicitHeight+10)
            background: Rectangle { radius: 12; color: editor.surface; border.color: editor.outline }
            contentItem: ListView {
                clip: true; implicitHeight: contentHeight; model: choice.popup.visible ? choice.delegateModel : null
                currentIndex: choice.highlightedIndex; C.ScrollBar.vertical: C.ScrollBar {}
            }
        }
        delegate: C.ItemDelegate {
            required property int index; required property var modelData
            width: choice.width-10; text: choice.textRole ? modelData[choice.textRole] : modelData
            highlighted: choice.highlightedIndex===index
            contentItem: TextLabel { text: parent.text; color: editor.ink; elide: Text.ElideRight; verticalAlignment: Text.AlignVCenter }
            background: Rectangle { radius: 7; color: parent.highlighted ? Qt.rgba(editor.accent.r,editor.accent.g,editor.accent.b,.2) : "transparent" }
        }
    }
    component Level: C.Slider {
        id: level; implicitHeight: 32; wheelEnabled: false
        background: Rectangle {
            x: level.leftPadding; y: level.topPadding+(level.availableHeight-height)/2
            width: level.availableWidth; height: 5; radius: 3; color: editor.outline
            Rectangle { width: level.visualPosition*parent.width; height: parent.height; radius: 3; color: editor.accent }
        }
        handle: Rectangle {
            x: level.leftPadding+level.visualPosition*(level.availableWidth-width)
            y: level.topPadding+(level.availableHeight-height)/2; width: 20; height: 20; radius: 10
            color: "#f4f6f5"; border.color: level.visualFocus ? editor.accent : "#bcc5c1"
        }
    }
    component ActionButton: C.Button {
        id: action
        property bool marked: false
        padding: 10; leftPadding: 12; rightPadding: 12; implicitHeight: Math.max(38,implicitContentHeight+20)
        contentItem: RowLayout {
            spacing: 8
            IslandGlyph { source: action.icon.name; visible: !!action.icon.name; Layout.preferredWidth: 18; Layout.preferredHeight: 18; color: editor.ink }
            TextLabel { text: action.text; Layout.fillWidth: true; elide: Text.ElideRight; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
        }
        background: Rectangle { radius: 10; color: action.checked ? Qt.rgba(editor.accent.r,editor.accent.g,editor.accent.b,.18) : action.flat && !action.hovered ? "transparent" : editor.field; border.width: action.flat && !action.visualFocus && !action.marked ? 0 : 1; border.color: action.checked || action.visualFocus || action.marked ? editor.accent : editor.outline }
    }
    component PageCheck: C.CheckBox {
        id: check; spacing: 10; implicitWidth: text ? implicitContentWidth+36 : 28; implicitHeight: 32
        indicator: Rectangle {
            x: 4; y: (check.height-height)/2; width: 20; height: 20; radius: 6
            color: check.checked ? editor.accent : editor.field
            border.color: check.visualFocus ? editor.accent : editor.outline
            TextLabel { anchors.centerIn: parent; text: check.checked ? "✓" : ""; color: "white"; font.pixelSize: 14 }
        }
        contentItem: TextLabel { text: check.text; leftPadding: check.text ? 34 : 0; verticalAlignment: Text.AlignVCenter; wrapMode: Text.Wrap }
    }
    component IconAction: C.ToolButton {
        id: action; implicitWidth: 30; implicitHeight: 30
        contentItem: TextLabel { text: action.icon.name === "arrow-up" ? "↑" : "↓"; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; opacity: action.enabled ? 1 : .3 }
        background: Rectangle { radius: 8; color: action.hovered ? editor.field : "transparent"; border.color: action.visualFocus ? editor.accent : "transparent" }
    }
    component Tile: C.Button {
        id: tile
        property string symbol: ""
        Layout.fillWidth: true; Layout.minimumWidth: 0
        Layout.preferredWidth: 1
        padding: 14; implicitHeight: Math.max(88, implicitContentHeight+28); checkable: false
        contentItem: ColumnLayout {
            spacing: 7
            IslandGlyph { visible: !!tile.symbol; source: tile.symbol; Layout.alignment: Qt.AlignHCenter; Layout.preferredWidth: 23; Layout.preferredHeight: 23; color: tile.checked ? editor.accent : editor.ink }
            TextLabel { text: tile.text; color: editor.ink; font.weight: tile.checked ? Font.DemiBold : Font.Normal; Layout.fillWidth: true; wrapMode: Text.Wrap; horizontalAlignment: Text.AlignHCenter }
        }
        background: Rectangle { radius: 13; color: tile.checked ? Qt.rgba(editor.accent.r,editor.accent.g,editor.accent.b,0.14) : Qt.rgba(0.5,0.5,0.5,tile.hovered ? 0.17 : 0.08); border.width: tile.checked || tile.visualFocus ? 1 : 0; border.color: editor.accent }
    }
    component Toggle: C.AbstractButton {
        id: toggle
        property string option: ""
        property string detail: ""
        Layout.fillWidth: true; Layout.minimumWidth: 0
        implicitHeight: Math.max(58, contentItem.implicitHeight + 20)
        objectName: "notchOption-" + option
        padding: 10; checked: !!editor.options[option]; enabled: !editor.busy
        onClicked: editor.requested(option+(editor.options[option] ? "-off" : "-on"))
        contentItem: RowLayout {
            ColumnLayout {
                Layout.fillWidth: true; Layout.minimumWidth: 0; spacing: 4
                TextLabel { text: toggle.text; Layout.fillWidth: true; wrapMode: Text.Wrap }
                Help { visible: !!toggle.detail; text: toggle.detail }
            }
            Rectangle {
                Layout.preferredWidth: 38; Layout.preferredHeight: 22; radius: 11
                color: toggle.checked ? editor.accent : Qt.rgba(0.5,0.5,0.5,0.4)
                Rectangle { width: 16; height: 16; radius: 8; y: 3; x: toggle.checked ? 19 : 3; color: "white" }
            }
        }
        background: Rectangle { radius: 10; color: toggle.hovered ? Qt.rgba(0.5,0.5,0.5,0.08) : "transparent"; border.width: toggle.visualFocus ? 1 : 0; border.color: editor.accent }
    }
    NotchDesktopEdit {
        id: desktopEdit; objectName: "notchDesktopEdit"
        Layout.preferredHeight: 0; Layout.preferredWidth: 0
        widgetId: Number(editor.notchState.widgetId || 0)
        hostActive: editor.previewActive
        requested: editor.enabledNotch && editor.page < 3 && !editor.editPaused
        mode: editor.page === 0 ? "layout" : editor.page === 1 ? "pages" : "companion"
        pageKey: editor.page === 1 ? editor.selected : "sections"
        draftWidth: editor.draftWidth; draftHeight: editor.draftHeight
        onFinished: editor.editPaused = true
        onCommandRequested: command => { if (editor.busy) editor.pendingDesktopCommand=command; else editor.requested(command) }
    }
    Card {
        visible: editor.enabledNotch && editor.page < 3
        contentItem: ColumnLayout {
            RowLayout {
                Title { text: desktopEdit.ready ? qsTr("Editing your notch") : editor.editPaused ? qsTr("Notch edit mode paused") : qsTr("Edit on your notch") }
                ActionButton {
                    objectName: "notchEditToggle"
                    text: desktopEdit.ready ? qsTr("Done") : qsTr("Show on notch")
                    onClicked: {
                        if (desktopEdit.ready) editor.editPaused = true
                        else if (editor.editPaused) editor.editPaused = false
                        else desktopEdit.start()
                    }
                }
            }
            Help { text: desktopEdit.problem || (editor.page === 0
                ? qsTr("Resize the real notch using its lower corners or the sliders below. Changes appear as you drag.")
                : editor.page === 1 ? qsTr("Choose a page below to see it on your notch. Arrange pages, then use All pages to see their order.")
                : qsTr("Your companion stays visible on the real notch while you change its style, shape, color and side.")) }
            Help { text: qsTr("Leaving this page or closing Settings returns the notch to normal. Your changes are saved.") }
            ActionButton {
                objectName: "notchShowAllPages"; visible: editor.page === 1
                text: qsTr("All pages"); icon.name: "view-grid"
                onClicked: { editor.selected = "sections"; desktopEdit.select() }
            }
        }
    }
    component PagesCard: Card {
        id: pagesCard
        readonly property string group: editor.pageGroups[pageCategory.currentIndex]?.key || "all"
        contentItem: ColumnLayout {
            spacing: 6
            RowLayout {
                Title { text: qsTr("Pages") }
                ActionButton {
                    objectName: "notchAddPage"; text: qsTr("Add page…"); icon.name: "list-add"
                    enabled: !editor.busy && !!editor.notchState.pages
                    onClicked: {
                        shortcutPicker.addingPage = true
                        shortcutPicker.x = Math.max(12,(shortcutPicker.parent.width-shortcutPicker.width)/2)
                        shortcutPicker.y = Math.max(12,(shortcutPicker.parent.height-shortcutPicker.height)/2)
                        shortcutPicker.open()
                    }
                }
            }
            Help { text: qsTr("Drag the grip to reorder. Use the checkbox to show or hide a page.") }
            MenuChoice {
                id: pageCategory; objectName: "notchPageCategory"
                Layout.fillWidth: true; model: editor.pageGroups; textRole: "label"
                Accessible.name: qsTr("Page section")
            }
            Help { visible: pagesCard.group !== "all"; text: qsTr("Choose All sections to drag pages into order. The arrows move them in the full list.") }
            Item {
                id: pageList
                Layout.fillWidth: true
                implicitHeight: pageColumn.implicitHeight
                function refreshEntries() {
                    const rows = []
                    for (let i=0; i<pageRepeater.count; i++) {
                        const item = pageRepeater.itemAt(i)
                        if (item && editor.tabs.includes(item.key))
                            rows.push({id:editor.sections.findIndex(section => section.key === item.key)+1, item:item})
                    }
                    pageDrag.entries = rows
                }
                Connections { target: editor; function onOrderedChanged() { Qt.callLater(pageList.refreshEntries) } }
                Column {
                    id: pageColumn
                    width: parent.width; spacing: 6
                    Repeater {
                        id: pageRepeater
                        model: sectionRows
                        onItemAdded: Qt.callLater(pageList.refreshEntries)
                        onItemRemoved: Qt.callLater(pageList.refreshEntries)
                        Rectangle {
                            id: section; required property string key; required property int index
                            readonly property string modelData: key
                            visible: pagesCard.group === "all" || editor.info(key).group === pagesCard.group
                            width: pageColumn.width; height: 48; radius: 10
                            color: editor.selected === modelData ? Qt.rgba(editor.accent.r,editor.accent.g,editor.accent.b,0.13) : "transparent"
                            RowLayout {
                                anchors.fill: parent; anchors.margins: 4; spacing: 5
                                Item {
                                    objectName: "notchGrip-"+section.modelData
                                    Layout.preferredWidth: 22; Layout.fillHeight: true
                                    TextLabel { anchors.centerIn: parent; text: "⠿"; opacity: 0.5 }
                                }
                                PageCheck { objectName: "notchTab-"+section.modelData; checked: editor.tabs.includes(section.modelData); Accessible.name: qsTr("Show %1").arg(editor.info(section.modelData).name); enabled: !editor.busy; onClicked: editor.requested(editor.pageCommand(section.modelData,checked ? "show" : "hide")) }
                                ActionButton { objectName: "notchPreviewPage-"+section.modelData; text: editor.info(section.modelData).name; icon.name: editor.info(section.modelData).icon; flat: true; Layout.fillWidth: true; Layout.minimumWidth: 0; onClicked: editor.selected = section.modelData }
                                IconAction { objectName: "notchEarlier-"+section.modelData; icon.name: "arrow-up"; Accessible.name: qsTr("Move %1 earlier").arg(editor.info(section.modelData).name); enabled: !editor.busy && editor.tabs.includes(section.modelData) && section.index > 0; onClicked: editor.requested(editor.pageCommand(section.modelData,"earlier")) }
                                IconAction { objectName: "notchLater-"+section.modelData; icon.name: "arrow-down"; Accessible.name: qsTr("Move %1 later").arg(editor.info(section.modelData).name); enabled: !editor.busy && editor.tabs.includes(section.modelData) && section.index < editor.tabs.length-1; onClicked: editor.requested(editor.pageCommand(section.modelData,"later")) }
                            }
                        }
                    }
                }
                PanelItemDragArea {
                    id: pageDrag
                    objectName: "notchPageDragArea"
                    width: 30; height: pageList.height; boundsWidth: pageList.width
                    entries: []; vertical: true; commitPending: editor.busy
                    liftedBackground: editor.field
                    enabled: editor.page === 1 && editor.enabledNotch && pagesCard.group === "all"
                    onChosen: id => editor.selected = editor.sections[id-1].key
                    onReordered: (id,target,after) => editor.moveTab(editor.sections[id-1].key, editor.sections[target-1].key, after)
                }
            }
        }
    }
    RowLayout {
        Layout.fillWidth: true
        ColumnLayout {
            Layout.fillWidth: true
            Title { text: editor.showIntroduction ? qsTr("Make the notch yours") : qsTr("Enable notch"); font.pixelSize: editor.showIntroduction ? 22 : 16 }
            Help { visible: editor.showIntroduction; text: qsTr("Arrange your pages, choose shortcuts, and decide what appears.") }
        }
        C.Switch {
            id: enableSwitch
            indicator: Rectangle {
                implicitWidth: 38; implicitHeight: 22; radius: 11
                x: enableSwitch.leftPadding; y: (enableSwitch.height-height)/2
                color: enableSwitch.checked ? editor.accent : editor.outline
                border.color: enableSwitch.visualFocus ? editor.accent : "transparent"
                Rectangle { x: enableSwitch.checked ? 19 : 3; y: 3; width: 16; height: 16; radius: 8; color: "white" }
            }
            objectName: "notchEnabled"; Accessible.name: qsTr("Enable notch"); checked: editor.enabledNotch; enabled: !editor.busy && !!editor.notchState.mode; onClicked: editor.requested(checked ? "add" : "off") }
    }
    RowLayout {
        visible: editor.showNavigation
        Layout.fillWidth: true; spacing: 4; enabled: editor.enabledNotch
        Repeater {
            model: [qsTr("Layout"),qsTr("Content"),qsTr("Activity"),qsTr("Behavior")]
            ActionButton {
                id: sectionTab
                required property int index; required property string modelData
                padding: 8; implicitHeight: Math.max(38, implicitContentHeight+16)
                contentItem: TextLabel { text: sectionTab.text; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; color: editor.ink; font.weight: sectionTab.checked ? Font.DemiBold : Font.Normal; elide: Text.ElideRight }
                background: Rectangle { radius: 9; color: parent.checked ? Qt.rgba(editor.accent.r,editor.accent.g,editor.accent.b,0.16) : Qt.rgba(0.5,0.5,0.5,0.09); border.width: parent.visualFocus ? 1 : 0; border.color: editor.accent }
                objectName: ["notchLayoutTab","editNotchTabs","notchActivityTab","notchBehaviorTab"][index]
                Accessible.role: Accessible.PageTab
                Accessible.selected: checked
                Layout.fillWidth: true; Layout.minimumWidth: 0; Layout.preferredWidth: 1; text: modelData; checked: editor.page === index
                onClicked: editor.page = index
            }
        }
    }
    Card {
        visible: !editor.enabledNotch
        contentItem: ColumnLayout {
            Title { text: qsTr("Your tools, one click away") }
            Help { text: qsTr("Turn on the notch to customize it. Your saved choices will return.") }
            ActionButton { objectName: "notchEnable"; text: qsTr("Add notch"); enabled: !editor.busy; onClicked: editor.requested("add") }
        }
    }
    Card {
        visible: editor.enabledNotch && editor.page === 0
        contentItem: ColumnLayout {
            spacing: 12
            Title { text: qsTr("Size") }
            RowLayout {
                Repeater {
                    model: [{title:qsTr("Compact"),w:414,h:380},{title:qsTr("Comfortable"),w:464,h:420},{title:qsTr("Spacious"),w:560,h:520}]
                    Tile {
                        required property var modelData
                        text: modelData.title; symbol: "view-preview"
                        checked: editor.draftWidth === modelData.w && editor.draftHeight === modelData.h
                        enabled: !editor.busy
                        onClicked: { editor.previewSize(modelData.w,modelData.h); editor.saveSize() }
                    }
                }
            }
            Repeater {
                model: [{key:"expandedWidth",title:qsTr("Open width"),low:340,fallback:464},{key:"toolHeight",title:qsTr("Tool page height"),low:316,fallback:420}]
                ColumnLayout {
                    id: sizeRow; required property var modelData; Layout.fillWidth: true
                    RowLayout { TextLabel { text: sizeRow.modelData.title; Layout.fillWidth: true } TextLabel { text: Math.round(sizeSlider.value)+" px"; opacity: 0.65 } }
                    Level {
                        id: sizeSlider; objectName: "notchSize-"+sizeRow.modelData.key
                        Layout.fillWidth: true; from: sizeRow.modelData.low; to: 640; stepSize: 2
                        value: sizeRow.modelData.key === "expandedWidth" ? editor.draftWidth : editor.draftHeight
                        enabled: !editor.busy; wheelEnabled: false; Accessible.name: sizeRow.modelData.title
                        onMoved: editor.previewSize(sizeRow.modelData.key === "expandedWidth" ? value : editor.draftWidth,sizeRow.modelData.key === "toolHeight" ? value : editor.draftHeight)
                        onPressedChanged: { if (pressed) editor.resizing = true; else editor.saveSize() }
                        Keys.onReleased: event => { if ([Qt.Key_Left,Qt.Key_Right,Qt.Key_Home,Qt.Key_End,Qt.Key_PageUp,Qt.Key_PageDown].includes(event.key)) editor.saveSize() }
                    }
                }
            }
            ActionButton { objectName: "notchResetSize"; text: qsTr("Reset size"); enabled: !editor.busy; onClicked: { editor.previewSize(464,420); editor.saveSize() } }
            PageCheck { text: qsTr("Wider closed notch"); checked: editor.notchState.mode === "wide"; enabled: !editor.busy; onClicked: editor.requested(checked ? "wide" : "compact") }
        }
    }
    Card {
        visible: editor.enabledNotch && editor.page === 0
        contentItem: ColumnLayout {
            spacing: 10
            Title { text: qsTr("Side shortcuts") }
            RowLayout {
                ActionButton { text: qsTr("Left"); Layout.fillWidth: true; checked: editor.shortcutSide === "left"; onClicked: editor.shortcutSide = "left" }
                ActionButton { text: qsTr("Right"); Layout.fillWidth: true; checked: editor.shortcutSide === "right"; onClicked: editor.shortcutSide = "right" }
            }
            Repeater {
                model: Math.min(4,editor.rail(editor.shortcutSide).length+1)
                RowLayout {
                    id: shortcut; required property int index; Layout.fillWidth: true
                    TextLabel { text: String(shortcut.index+1); opacity: 0.6 }
                    ActionButton {
                        id: shortcutChoice
                        objectName: "notchShortcut-" + shortcut.index
                        Layout.fillWidth: true; Layout.minimumWidth: 0
                        text: editor.info(editor.rail(editor.shortcutSide)[shortcut.index] || "none").name
                        icon.name: editor.info(editor.rail(editor.shortcutSide)[shortcut.index] || "none").icon
                        Accessible.name: qsTr("Shortcut %1: %2").arg(shortcut.index+1).arg(text); enabled: !editor.busy
                        onClicked: editor.editShortcut(shortcutChoice,editor.shortcutSide,shortcut.index)
                    }
                }
            }
            Help { text: qsTr("Up to four on each side. Adding a hidden feature makes it visible. Back always stays available.") }
        }
    }
    PagesCard { visible: editor.enabledNotch && editor.page === 1 }
    Card {
        visible: editor.enabledNotch && editor.page === 2
        contentItem: ColumnLayout {
            spacing: 14
            Title { text: qsTr("On the small notch") }
            Help { text: qsTr("Choose what stays visible when your notch is closed.") }
            GridLayout {
                Layout.fillWidth: true; columns: editor.width >= 480 ? 3 : 2; columnSpacing: 10; rowSpacing: 10
                Repeater {
                    model: [{key:"compactControls",title:qsTr("Playback buttons"),icon:"media-playback-start"},
                        {key:"compactTitle",title:qsTr("Song title"),icon:"audio-x-generic"},
                        {key:"compactArtwork",title:qsTr("Cover artwork"),icon:"view-preview"},
                        {key:"closedClock",title:qsTr("Clock on the notch"),icon:"clock"},
                        {key:"headerClock",title:qsTr("Clock inside the notch"),icon:"clock"},
                        {key:"levels",title:qsTr("Music levels"),icon:"audio-volume-high"},
                        {key:"combined",title:qsTr("Music + timer"),icon:"media-playback-start"},
                        {key:"countdown",title:qsTr("Running timers"),icon:"chronometer"},
                        {key:"awake",title:qsTr("Keep awake button"),icon:"weather-clear"},
                        {key:"notificationBadge",title:qsTr("Notification app icon"),icon:"preferences-desktop-notification-bell"},
                        {key:"previews",title:qsTr("Notification text"),icon:"notifications"},
                        {key:"alerts",title:qsTr("Battery alerts"),icon:"battery"}]
                    Tile {
                        required property var modelData
                        objectName: "notchOption-"+modelData.key
                        text: modelData.title; symbol: modelData.icon
                        checked: !!editor.options[modelData.key]; enabled: !editor.busy
                        Accessible.checkable: true; Accessible.checked: checked
                        onClicked: editor.requested(modelData.key+(checked ? "-off" : "-on"))
                        TextLabel { anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 8; text: parent.checked ? "✓" : "+"; color: editor.accent; font.pixelSize: 14 }
                    }
                }
            }
            Help { text: qsTr("The notch grows to fit your choices. Keep awake switches on or off directly. Long song titles shorten when space runs out.") }
        }
    }
    Card {
        visible: editor.enabledNotch && editor.page === 2
        contentItem: ColumnLayout {
            Title { text: qsTr("Companion") }
            Toggle { option: "companion"; text: qsTr("Show a companion") }
            ActionButton {
                text: qsTr("Say hello"); icon.name: "face-smile"
                enabled: !editor.busy && !!editor.options.companion && desktopEdit.ready
                onClicked: editor.requested("hello")
            }
            GridLayout {
                visible: !!editor.options.companion; Layout.fillWidth: true; columns: editor.width > 500 ? 2 : 1
                Repeater {
                    model: [{key:"style",title:qsTr("Style"),values:["soft","robot"]}, {key:"shape",title:qsTr("Shape"),values:["round","egg","square","pill"]},
                        {key:"color",title:qsTr("Color"),values:["mint","pearl","lemon","peach","rose","lilac","sky"]}, {key:"side",title:qsTr("Side"),values:["left","right"]},
                        {key:"visits",title:qsTr("Visits"),values:["off","rare","normal","frequent"]}, {key:"reactions",title:qsTr("Reactions"),values:["on","off"]}, {key:"rest",title:qsTr("Between visits"),values:["show","hide"]}]
                    ColumnLayout {
                        id: companionField; required property var modelData; Layout.fillWidth: true
                        TextLabel { text: companionField.modelData.title }
                        MenuChoice {
            wheelEnabled: false; Layout.fillWidth: true; Layout.minimumWidth: 0; objectName: "companion-"+companionField.modelData.key; Accessible.name: companionField.modelData.title; model: companionField.modelData.values; enabled: !editor.busy; currentIndex: model.indexOf((editor.notchState.companionSettings || {})[companionField.modelData.key]); onActivated: index => editor.requested("companion-"+companionField.modelData.key+"-"+model[index]) }
                    }
                }
            }
        }
    }
    Card {
        visible: editor.enabledNotch && editor.page === 3
        contentItem: ColumnLayout {
            spacing: 14
            Title { text: qsTr("Opening") }
            RowLayout {
                Tile { text: qsTr("Click to open"); symbol: "input-mouse"; checked: !editor.options.hoverControls; enabled: !editor.busy; onClicked: editor.requested("hoverControls-off") }
                Tile { text: qsTr("Preview on hover"); symbol: "view-preview"; checked: !!editor.options.hoverControls; enabled: !editor.busy; onClicked: editor.requested("hoverControls-on") }
            }
            Help { text: qsTr("Hover opens a preview without taking keyboard focus. Move away to close it, or click inside to keep it open.") }
            Toggle {
                option: "autoHide"
                text: qsTr("Hidden until hover")
                detail: qsTr("Hide the closed notch when idle. Move to its spot at the top of the screen to reveal it. It stays visible while editing.")
            }
        }
    }
    Card {
        visible: editor.enabledNotch && editor.page === 3
        contentItem: ColumnLayout {
            spacing: 12
            Title { text: qsTr("Navigation") }
            Toggle { option: "gestures"; text: qsTr("Notch gestures"); detail: qsTr("Scroll to open or close. Swipe over music to change tracks.") }
            Toggle { option: "openActivity"; text: qsTr("Open the visible activity"); detail: qsTr("Go straight to the music, timer, or activity shown in the closed notch.") }
            Title { text: qsTr("Default page") }
            RowLayout {
                Tile { objectName: "notchReopenSections"; text: qsTr("Home"); symbol: "view-grid"; checked: editor.choices.reopen !== "last"; enabled: !editor.busy; onClicked: editor.requested("reopen-sections") }
                Tile { objectName: "notchReopenLast"; text: qsTr("Last page"); symbol: "view-history"; checked: editor.choices.reopen === "last"; enabled: !editor.busy; onClicked: editor.requested("reopen-last") }
            }
        }
    }
}
