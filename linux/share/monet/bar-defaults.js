// Everyday controls in view; specialist tools remain in Settings and Configure System Tray.
// Applied once when adopting Monet's look, never on --keep upgrades.
function monetTray(tray) {
    tray.currentConfigGroup = ["General"];
    function list(key) { return String(tray.readConfig(key, "")).split(",").filter(Boolean); }
    function union(a, b) { return a.concat(b.filter(function (id) { return a.indexOf(id) < 0; })); }
    // Sound, Bluetooth and brightness are Monet's own, in Quick Settings and beside it.
    var removed = ["org.kde.plasma.battery", "org.kde.plasma.networkmanagement", "org.kde.plasma.brightness", "org.kde.plasma.volume", "org.kde.plasma.bluetooth",
        "org.kde.plasma.weather", "org.kde.kscreen", "org.kde.plasma.manage-inputmethod",
        "org.kde.plasma.keyboardindicator", "org.kde.plasma.vault"];
    // Keyboard layout switching stays available for multilingual users. Camera/privacy
    // indicators, print jobs and other apps retain their normal active/passive behavior.
    var visible = [];
    var overflow = ["org.kde.plasma.clipboard"];
    var enabled = overflow.concat(["org.kde.plasma.notifications",
        "org.kde.plasma.devicenotifier"]);
    tray.writeConfig("knownItems", union(list("knownItems"), removed.concat(enabled)));
    tray.writeConfig("extraItems", union(list("extraItems").filter(function (id) { return removed.indexOf(id) < 0; }), enabled));
    tray.writeConfig("shownItems", union(list("shownItems").filter(function (id) { return removed.concat(overflow).indexOf(id) < 0; }), visible));
    tray.writeConfig("hiddenItems", union(list("hiddenItems").filter(function (id) { return visible.indexOf(id) < 0; }), overflow.concat(removed)));
    // Hide only its status icon; the compatibility service continues screen sharing.
    tray.writeConfig("disabledStatusNotifiers", union(list("disabledStatusNotifiers"), ["Xwayland Video Bridge"]));
    tray.reloadConfig();
}

panels().forEach(function (panel) {
    if (!panel.widgets("org.monet.quick").length) return;
    ["org.monet.wifi", "org.monet.battery"].forEach(function (type) { if (!panel.widgets(type).length) panel.addWidget(type); });
    panel.widgets("org.kde.plasma.systemtray").forEach(monetTray);
    if (!panel.widgets("org.monet.weather").length) {
        var weather = panel.addWidget("org.monet.weather");
        weather.index = panel.widgets("org.monet.quick")[0].index;
    }
});
