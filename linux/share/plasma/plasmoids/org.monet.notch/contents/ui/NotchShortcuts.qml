import QtQuick

QtObject {
    id: shortcuts
    property var catalog: []
    required property var sections
    required property var hidden
    required property var available
    signal routeRequested(string key)
    signal toolRequested(string key)
    signal applicationRequested(string key)

    function entry(key) {
        const row = catalog.find(item => item.key === key)
        const section = sections.find(item => item.key === key)
        if (!row) return section || null
        if (row.action && hidden.includes(row.action)) return null
        // Hiding a page still hides an existing shortcut to that page.
        if (row.page === key && !section) return null
        return Object.assign({}, row, {enabled: !!section || available(key) || !!row.action})
    }
    function entries(value) {
        return String(value || "none").split(",").map(entry).filter(Boolean).slice(0,4)
    }
    function activate(key) {
        const row = entry(key)
        if (!row || row.enabled === false) return
        if (row.external) applicationRequested(row.action)
        else if (row.action && (key.startsWith("tool-") || !available(key))) toolRequested(row.action)
        else routeRequested(key)
    }
}
