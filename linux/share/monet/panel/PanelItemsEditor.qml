pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as C
import org.kde.kirigami as Kirigami

Item {
    id: view
    required property var controller
    signal appBehaviorRequested()
    signal previewRequested(int appletId)
    property var applet: null
    signal optionsSaved()
    function flush() { widgetSettings.item?.flush() }
    implicitHeight: body.implicitHeight
    readonly property color accent: Kirigami.Theme.highlightColor
    readonly property var selected: controller.selected
    readonly property bool quick: selected?.plugin === "org.monet.quick"
    readonly property bool sound: selected?.plugin === "org.monet.sound"
    readonly property var tileChoices: [
        {key:"network",name:i18nd("monet","Network"),icon:"network-wireless"},
        {key:"bluetooth",name:i18nd("monet","Bluetooth"),icon:"network-bluetooth"},
        {key:"night",name:i18nd("monet","Night Light"),icon:"weather-clear-night"},
        {key:"quiet",name:i18nd("monet","Do Not Disturb"),icon:"notifications-disabled"},
        {key:"power",name:i18nd("monet","Power mode"),icon:"battery"},
        {key:"awake",name:i18nd("monet","Keep awake"),icon:"video-display"},
        {key:"microphone",name:i18nd("monet","Microphone"),icon:"audio-input-microphone"}]
    readonly property var tiles: String(controller.enabled("tiles", "network,bluetooth,night,quiet")).split(",").filter(Boolean)
    function name(row) {
        return ({"org.kde.plasma.icontasks":i18nd("monet","Apps"), "org.kde.plasma.taskmanager":i18nd("monet","Apps"),
            "org.kde.plasma.systemtray":i18nd("monet","App icons"), "org.kde.plasma.trash":i18nd("monet","Trash"),
            "org.kde.plasma.panelspacer":i18nd("monet","Space"), "org.kde.plasma.marginsseparator":i18nd("monet","Separator")})[row.plugin] || row.name
    }
    function icon(row) { return row.plugin.includes("task") ? "view-grid" : row.icon }
    function toggleTile(key) { controller.set("tiles", tiles.includes(key) ? tiles.filter(v => v !== key).join(",") : tiles.concat([key]).join(",")) }
    function moveTile(key, delta) {
        const order = tiles.slice(), from = order.indexOf(key), to = Math.max(0, Math.min(order.length-1, from+delta))
        if (from < 0 || from === to) return
        order.splice(from,1); order.splice(to,0,key); controller.set("tiles", order.join(","))
    }
    component Label: C.Label { Layout.fillWidth: true; Layout.minimumWidth: 0; wrapMode: Text.Wrap }
    component Card: C.Pane {
        Layout.fillWidth: true; Layout.minimumWidth: 0; padding: 16
        background: Rectangle { radius: 18; color: Qt.rgba(0.5,0.5,0.5,0.075) }
    }
    component Button: C.Button {
        id: button
        Layout.minimumWidth: 0
        padding: 10; implicitHeight: Math.max(36, implicitContentHeight+topPadding+bottomPadding)
        contentItem: C.Label { text: button.text; font: button.font; color: Kirigami.Theme.textColor
            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; wrapMode: Text.Wrap; opacity: button.enabled ? 1 : 0.45 }
        background: Rectangle { radius: 11; color: button.checked || button.down ? Qt.rgba(view.accent.r,view.accent.g,view.accent.b,0.18)
            : Qt.rgba(0.5,0.5,0.5,button.hovered ? 0.15 : 0.08)
            border.width: button.checked || button.visualFocus ? 1 : 0; border.color: view.accent }
    }
    component Toggle: C.Switch {
        id: toggle
        required property string setting
        property bool defaultValue: true
        objectName: "itemSetting-"+setting
        Layout.fillWidth: true; Layout.minimumWidth: 0
        enabled: !view.controller.changing
        checked: view.controller.enabled(setting, defaultValue)
        onClicked: view.controller.set(setting, checked)
        contentItem: C.Label { text: toggle.text; leftPadding: toggle.indicator.width+toggle.spacing
            verticalAlignment: Text.AlignVCenter; wrapMode: Text.Wrap }
    }
    ColumnLayout {
        id: body
        width: parent.width; spacing: 16
        Label { text: i18nd("monet","Make the taskbar yours"); font.family: "Fraunces 72pt SuperSoft"; font.pointSize: Kirigami.Theme.defaultFont.pointSize * 1.6 }
        Label { text: i18nd("monet","Click an item below or on your taskbar to change it. Drag items here or on the taskbar to rearrange them. Release to place; Esc cancels."); opacity: 0.7 }
        Card {
            contentItem: ColumnLayout {
                spacing: 12
                Label { text: i18nd("monet","On this taskbar"); font.bold: true }
                Item {
                    Layout.fillWidth: true; Layout.minimumWidth: 0; implicitHeight: itemFlow.implicitHeight
                    Flow {
                        id: itemFlow; width: parent.width; spacing: 6
                        Repeater {
                            id: itemCards
                            model: view.controller.rows
                            Button {
                                required property var modelData
                                objectName: "panelItem-"+modelData.id
                                width: Math.max(72, Math.min(108, (parent.width-12)/(parent.width < 380 ? 3 : 4))); height: Math.max(76, implicitContentHeight + topPadding + bottomPadding)
                                checked: view.selected?.id === modelData.id
                                Accessible.role: Accessible.PageTab
                                Accessible.selected: checked
                                Accessible.name: view.name(modelData)
                                onClicked: view.controller.select(modelData.id)
                                contentItem: ColumnLayout {
                                    spacing: 5
                                    Kirigami.Icon { Layout.alignment: Qt.AlignHCenter; source: view.icon(parent.parent.modelData); Layout.preferredWidth: 24; Layout.preferredHeight: 24 }
                                    C.Label { Layout.fillWidth: true; Layout.minimumWidth: 0; text: view.name(parent.parent.modelData); wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight; horizontalAlignment: Text.AlignHCenter; font.pointSize: Kirigami.Theme.defaultFont.pointSize }
                                }
                            }
                        }
                    }
                    PanelItemDragArea {
                        anchors.fill: parent
                        enabled: !view.controller.changing || settling
                        commitPending: view.controller.changing
                        entries: { const rows = view.controller.rows; const count = itemCards.count;
                            return rows.map((row, i) => ({id:row.id, item:itemCards.itemAt(i)})) }
                        onChosen: id => view.controller.select(id)
                        onReordered: (id, target, after) => view.controller.request(["place", id, target, after ? "after" : "before"])
                    }
                }
                Label { visible: view.controller.rows.length === 0; text: i18nd("monet","Start by adding a control below."); opacity: 0.7 }
            }
        }
        Card {
            visible: !!view.selected
            contentItem: ColumnLayout {
                spacing: 12
                RowLayout {
                    Layout.fillWidth: true
                    Kirigami.Icon { source: view.selected ? view.icon(view.selected) : ""; Layout.preferredWidth: 28; Layout.preferredHeight: 28 }
                    Label { text: view.selected ? view.name(view.selected) : ""; font.pointSize: Kirigami.Theme.defaultFont.pointSize * 1.35; font.bold: true }
                }
                RowLayout {
                    Layout.fillWidth: true
                    Button { text: i18nd("monet","Move earlier"); Layout.fillWidth: true; enabled: !view.controller.changing && view.controller.rows[0]?.id !== view.selected?.id
                        onClicked: view.controller.request(["move",view.selected.id,-1]) }
                    Button { text: i18nd("monet","Move later"); Layout.fillWidth: true; enabled: !view.controller.changing && view.controller.rows[view.controller.rows.length-1]?.id !== view.selected?.id
                        onClicked: view.controller.request(["move",view.selected.id,1]) }
                }
                ColumnLayout {
                    visible: view.quick; Layout.fillWidth: true; spacing: 10
                    Label { text: i18nd("monet","Tiles"); font.bold: true }
                    Label { text: i18nd("monet","Choose what appears in Quick Settings. The preview follows your tile order."); opacity: 0.7 }
                    GridLayout {
                        Layout.fillWidth: true; columns: width < 330 ? 1 : 2; columnSpacing: 8; rowSpacing: 8
                        Repeater {
                            model: view.tiles
                            C.Pane {
                                id: tile
                                required property string modelData
                                readonly property var entry: view.tileChoices.find(row=>row.key===modelData)
                                Layout.fillWidth: true; Layout.minimumWidth: 0; padding: 10
                                background: Rectangle { radius: 14; color: Qt.rgba(view.accent.r,view.accent.g,view.accent.b,0.13) }
                                contentItem: RowLayout {
                                    Kirigami.Icon { source: parent.parent.entry?.icon || ""; Layout.preferredWidth: 22; Layout.preferredHeight: 22 }
                                    Label { text: parent.parent.entry?.name || ""; font.bold: true }
                                    Button { text: "−"; Accessible.name: i18nd("monet","Remove %1 tile", tile.entry?.name || ""); enabled: !view.controller.changing; onClicked: view.toggleTile(tile.modelData) }
                                }
                            }
                        }
                    }
                    Repeater {
                        model: view.tileChoices
                        RowLayout {
                            id: tileRow
                            required property var modelData
                            Layout.fillWidth: true
                            C.CheckBox {
                                Layout.fillWidth: true; Layout.minimumWidth: 0; text: parent.modelData.name
                                objectName: "quickTile-"+parent.modelData.key
                                checked: view.tiles.includes(parent.modelData.key); enabled: !view.controller.changing
                                onClicked: view.toggleTile(parent.modelData.key)
                                contentItem: C.Label { text: parent.text; leftPadding: parent.indicator.width+parent.spacing; wrapMode: Text.Wrap; verticalAlignment: Text.AlignVCenter }
                            }
                            Button { text: "↑"; Accessible.name: i18nd("monet","Move %1 earlier", tileRow.modelData.name); enabled: !view.controller.changing && view.tiles.indexOf(parent.modelData.key)>0; onClicked: view.moveTile(parent.modelData.key,-1) }
                            Button { text: "↓"; Accessible.name: i18nd("monet","Move %1 later", tileRow.modelData.name); enabled: !view.controller.changing && view.tiles.indexOf(parent.modelData.key)>=0 && view.tiles.indexOf(parent.modelData.key)<view.tiles.length-1; onClicked: view.moveTile(parent.modelData.key,1) }
                        }
                    }
                    Label { text: i18nd("monet","Sliders and appearance"); font.bold: true }
                    Toggle { setting:"showBrightness"; text:i18nd("monet","Display brightness") }
                    Toggle { setting:"showKeyboard"; text:i18nd("monet","Keyboard backlight") }
                    Toggle { setting:"showVolume"; text:i18nd("monet","Volume") }
                    Toggle { setting:"showLight"; text:i18nd("monet","Light appearance chooser") }
                    Toggle { setting:"showBattery"; text:i18nd("monet","Battery summary") }
                }
                ColumnLayout {
                    visible: view.sound; Layout.fillWidth: true
                    Toggle { setting:"showPercent"; defaultValue:false; text:i18nd("monet","Show volume percentage beside the icon") }
                    Toggle { setting:"scrollVolume"; text:i18nd("monet","Scroll over the icon to change volume") }
                    Toggle { setting:"middleClickMute"; text:i18nd("monet","Middle-click the icon to mute") }
                    Toggle { setting:"showMicrophone"; text:i18nd("monet","Show microphone controls") }
                    Toggle { setting:"showApps"; text:i18nd("monet","Show individual app volumes") }
                }
                Toggle {
                    visible: view.selected?.settings.showLabel !== undefined
                    setting:"showLabel"; defaultValue:view.selected?.plugin === "org.monet.battery"
                    text:view.selected?.plugin === "org.monet.battery" ? i18nd("monet","Show battery percentage") : i18nd("monet","Show status beside the icon")
                }
                Label { visible: !!view.selected?.replacement; text:i18nd("monet","This is a native control. Use Monet controls below to replace it with the matching Monet design."); opacity:0.7 }
                Button { visible: view.selected?.plugin.includes("task") || false; text:i18nd("monet","App icon behavior…"); Layout.fillWidth:true; onClicked:view.appBehaviorRequested() }
                Label { visible: view.selected?.plugin === "org.kde.plasma.systemtray"; text:i18nd("monet","Background apps keep their icons here. Battery, network and sound can be added as separate Monet controls."); opacity:0.7 }
                RowLayout {
                    Layout.fillWidth:true
                    Button { text:i18nd("monet","Open control"); Layout.fillWidth:true; onClicked: if(view.selected) view.previewRequested(view.selected.id) }
                    Button { visible: view.selected && Object.keys(view.selected.settings).length > 0; text:i18nd("monet","Reset options"); Layout.fillWidth:true; enabled:!view.controller.changing; onClicked:view.controller.request(["reset",view.selected.id]) }
                    Button { text:i18nd("monet","Remove"); Layout.fillWidth:true; enabled:!view.controller.changing; onClicked:view.controller.request(["remove",view.selected.id]) }
                }
                Loader {
                    id: widgetSettings
                    Layout.fillWidth: true; Layout.minimumWidth: 0
                    active: !!view.applet && !!view.selected && !Object.keys(view.selected.settings).length && !view.selected.plugin.includes("task")
                    visible: active
                    source: active ? "InlineWidgetSettings.qml" : ""
                    onLoaded: item.applet = Qt.binding(() => view.applet)
                }
                Connections { target: widgetSettings.item; function onSaved() { view.optionsSaved() } }
                Label {
                    visible: widgetSettings.status === Loader.Error || !!widgetSettings.item?.error
                    text: i18nd("monet", "This item's settings could not be loaded.")
                    color: Kirigami.Theme.negativeTextColor
                }
            }
        }
        Card {
            contentItem: ColumnLayout {
                spacing:10
                Label { text:i18nd("monet","Add a control"); font.bold:true; font.pointSize:Kirigami.Theme.defaultFont.pointSize * 1.2 }
                Label { text:i18nd("monet","Keep things together in Quick Settings, or give your everyday controls their own place."); opacity:0.7 }
                GridLayout {
                    Layout.fillWidth:true; columns: width < 360 ? 1 : 2; columnSpacing:8; rowSpacing:8
                    Repeater {
                        model:view.controller.catalog
                        Button {
                            id: add
                            required property var modelData
                            readonly property bool alreadyAdded: view.controller.rows.some(row => row.plugin === add.modelData.plugin)
                            objectName:"panelAddItem-"+modelData.plugin
                            Layout.fillWidth:true; Layout.preferredWidth:1; enabled:!view.controller.changing
                            Accessible.name:add.alreadyAdded ? i18nd("monet","Edit %1",add.modelData.name) : i18nd("monet","Add %1",add.modelData.name)
                            onClicked:view.controller.request(["add",modelData.plugin])
                            contentItem: RowLayout {
                                spacing:9
                                Kirigami.Icon { source:add.modelData.icon; Layout.preferredWidth:24; Layout.preferredHeight:24 }
                                ColumnLayout {
                                    Layout.fillWidth:true; Layout.minimumWidth:0; spacing:3
                                    Label { text:add.modelData.name; font.bold:true }
                                    Label { text:add.modelData.description; opacity:0.65; font.pointSize:Kirigami.Theme.defaultFont.pointSize }
                                }
                                C.Label { text:add.alreadyAdded ? "✓" : "+"; font.pointSize:Kirigami.Theme.defaultFont.pointSize * 1.35; color:view.accent }
                            }
                        }
                    }
                }
                Button { objectName:"panelModernizeControls"; text:i18nd("monet","Use Monet controls"); Layout.fillWidth:true; enabled:!view.controller.changing; onClicked:view.controller.request(["modernize"]) }
                Label { text:i18nd("monet","Replace native battery, network, Bluetooth and sound controls on this bar. Your apps and pinned icons stay in place."); opacity:0.65; font.pointSize:Kirigami.Theme.defaultFont.pointSize }
            }
        }
        Label { visible:view.controller.problem !== ""; text:view.controller.problem; color:Kirigami.Theme.negativeTextColor }
        Button { visible:view.controller.problem !== ""; text:i18nd("monet","Try again"); onClicked:view.controller.refresh() }
    }
}
