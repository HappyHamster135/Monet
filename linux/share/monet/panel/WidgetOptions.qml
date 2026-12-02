// Loaded in the selected widget's AppletContext, not the panel's context.
import QtQuick
import QtQuick.Window
import QtQuick.Controls as C
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.plasmoid

ColumnLayout {
    id: options
    objectName: "monetWidgetOptions"
    height: implicitHeight
    spacing: 12
    property var page: null
    property var pageWrapper: null
    property int selectedCategory: -1
    property bool applying: false
    property var pendingKeys: ({})
    property var categories: []
    readonly property var configuration: Plasmoid.configuration
    function applicationWindow() { return applicationHost }
    function categoryKey(row) { return String(row.source || "") + ":" + String(row.configUiModule || "") + ":" + String(row.configUiComponent || "") + ":" + row.name }
    function refreshCategories() {
        const previous = selectedCategory >= 0 ? categoryKey(categories[selectedCategory]) : ""
        const model = configDialog.configModel
        const rows = []
        if (model) for (let i = 0; i < model.count; ++i) {
            const row = model.get(i)
            if (row.visible !== false && (row.source || row.configUiModule)) rows.push(row)
        }
        categories = rows
        selectedCategory = rows.findIndex(row => categoryKey(row) === previous)
        if (selectedCategory < 0 && categories.length) Qt.callLater(() => open(0))
    }

    function flush() {
        if (!saveTimer || !saveTimer.running || !page || applying) return
        saveTimer.stop()
        applying = true
        try {
            if (typeof page.saveConfig === "function") page.saveConfig()
            configuration.keys().forEach(key => {
                const property = "cfg_" + key
                if (pendingKeys[key] && property in page) configuration[key] = page[property]
            })
            configuration.writeConfig()
            pendingKeys = ({})
            monetWidgetSettings.saved()
        } finally { applying = false }
    }
    function changed(key) {
        if (applying) return
        if (key) pendingKeys[key] = true
        else configuration.keys().forEach(name => {
            if ("cfg_" + name in page) pendingKeys[name] = true
        })
        saveTimer.restart()
    }
    function refresh() {
        if (applying || !page) return
        applying = true
        configuration.keys().forEach(key => {
            const property = "cfg_" + key
            // A delayed config reload must not discard an edit waiting for
            // the save timer. Other keys still follow external changes.
            if (!pendingKeys[key] && property in page) page[property] = configuration[key]
        })
        applying = false
    }
    function open(index) {
        flush()
        pendingKeys = ({})
        if (page) { monetWidgetSettings.removePage(page); page = null }
        applicationHost.pageStack.clear()
        if (pageWrapper) { pageWrapper.destroy(); pageWrapper = null }
        selectedCategory = index
        applying = true
        page = monetWidgetSettings.createPage(categories[index], applicationHost.pageStack)
        if (page) {
            // Config roots can be layouts or nested PageRows, not just Pages.
            // Give the outer PageRow a real Page and let each widget retain its
            // own navigation without invalid attached headers or stretched rows.
            pageWrapper = wrapperComponent.createObject(applicationHost.pageStack, {
                width: applicationHost.pageStack.width,
                height: applicationHost.pageStack.height,
                title: page instanceof Kirigami.PageRow ? "" : categories[index].name,
                selfScrolling: page instanceof Kirigami.Page || page instanceof Kirigami.PageRow
            })
            applicationHost.pageStack.push(pageWrapper)
            page.parent = pageWrapper.viewport
            pageWrapper.settingsPage = page
        }
        if (page) configuration.keys().forEach(key => {
            const notify = page["cfg_" + key + "Changed"]
            if (notify && typeof notify.connect === "function") notify.connect(() => changed(key))
        })
        // Use direct connections like the cfg_ notifications above. Retargeting
        // a Connections object to compiled pages crashed Qt 6.11 in live Plasma
        // even though those same pages passed the standalone widget fixture.
        if (page) ["configurationChanged", "settingValueChanged"].forEach(name => {
            const notify = page[name]
            if (notify && typeof notify.connect === "function") notify.connect(() => changed())
        })
        applying = false
    }
    Timer { id: saveTimer; interval: 180; onTriggered: { // flush expects a pending timer
        start(); options.flush()
    } }
    Component {
        id: wrapperComponent
        Kirigami.Page {
            id: wrapper
            property Item settingsPage
            property bool selfScrolling: false
            readonly property Item viewport: selfScrolling ? fixedViewport : scrollViewport.contentItem.contentItem
            padding: 0
            function revealFocus() {
                if (selfScrolling || !settingsPage) return
                const item = wrapper.Window.window?.activeFocusItem
                let ancestor = item
                while (ancestor && ancestor !== settingsPage) ancestor = ancestor.parent
                if (!ancestor) return
                const view = scrollViewport.contentItem
                const bounds = item.mapToItem(view, 0, 0, item.width, item.height)
                const delta = bounds.y < 0 ? bounds.y : Math.max(0, bounds.y + bounds.height - view.height)
                view.contentY = Math.max(0, Math.min(view.contentHeight - view.height, view.contentY + delta))
            }
            Connections {
                target: wrapper.Window.window
                function onActiveFocusItemChanged() { if (wrapper) Qt.callLater(wrapper.revealFocus) }
            }
            contentItem: Item {
                clip: true
                Item { id: fixedViewport; anchors.fill: parent; visible: wrapper.selfScrolling }
                C.ScrollView {
                    id: scrollViewport
                    objectName: "monetEmbeddedSettingsScroll"
                    anchors.fill: parent
                    visible: !wrapper.selfScrolling
                    contentWidth: availableWidth
                    contentHeight: wrapper.settingsPage ? wrapper.settingsPage.implicitHeight : 0
                    C.ScrollBar.horizontal.policy: C.ScrollBar.AlwaysOff
                }
                Binding { target: wrapper.settingsPage; property: "width"; value: wrapper.viewport.width; when: !!wrapper.settingsPage }
                Binding { target: wrapper.settingsPage; property: "height"; value: wrapper.selfScrolling ? fixedViewport.height : wrapper.settingsPage?.implicitHeight ?? 0; when: !!wrapper.settingsPage }
            }
        }
    }
    // Follow the property map's notifications: Applet.configChanged is a slot,
    // not a signal, and KConfigLoader refreshes the map after external restores.
    Connections {
        target: options.configuration
        function onValueChanged(key, value) { if (!options.applying) Qt.callLater(options.refresh) }
    }
    Connections {
        target: configDialog.configModel
        function onCountChanged() { Qt.callLater(options.refreshCategories) }
    }
    Flow {
        Layout.fillWidth: true; Layout.minimumWidth: 0; spacing: 6
        Repeater {
            model: options.categories
            C.Button {
                id: categoryButton
                required property var modelData
                required property int index
                text: modelData.name
                checked: index === options.selectedCategory
                Accessible.role: Accessible.PageTab
                Accessible.selected: checked
                padding: 10
                contentItem: C.Label { text: categoryButton.text; color: Kirigami.Theme.textColor; font.bold: categoryButton.checked }
                background: Rectangle {
                    radius: 10
                    color: categoryButton.checked ? Qt.rgba(Kirigami.Theme.highlightColor.r, Kirigami.Theme.highlightColor.g, Kirigami.Theme.highlightColor.b, 0.18) : Qt.rgba(0.5,0.5,0.5,0.08)
                    border.width: categoryButton.checked || categoryButton.visualFocus ? 1 : 0
                    border.color: Kirigami.Theme.highlightColor
                }
                onClicked: options.open(index)
            }
        }
    }
    Item {
        Layout.fillWidth: true; Layout.minimumWidth: 0
        visible: options.categories.length > 0
        Layout.preferredHeight: 520
        clip: true
        Kirigami.ApplicationItem {
            id: applicationHost
            objectName: "monetWidgetOptionsPage"
            anchors.fill: parent
            wideScreen: true
            pageStack.globalToolBar.style: Kirigami.ApplicationHeaderStyle.Auto
            footer: Item { implicitHeight: 0 }
        }
    }
    C.Label {
        Layout.fillWidth: true; wrapMode: Text.Wrap; opacity: 0.65
        text: options.categories.length ? i18nd("monet", "Changes save automatically.") : i18nd("monet", "This item has no additional settings.")
    }
    Component.onCompleted: refreshCategories()
}
