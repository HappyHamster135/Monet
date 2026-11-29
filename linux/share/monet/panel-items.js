// Operate on one containment and one existing applet. App pins and unrelated
// tray applications retain their identities and configuration.
(function () {
    const request = PANEL_REQUEST;
    const bar = panelById(request.id), action = request.action;
    const reply = value => print(JSON.stringify(value));
    if (!bar) { reply({ok:false}); return; }
    function ordered() { return bar.widgets().sort((a,b) => a.index-b.index); }
    function arrange(order) {
        // Plasma's index setter clamps insertion before the final widget.
        // Build the requested order from the front so drops at the far end
        // work too, without recreating widgets or changing their settings.
        order.slice().reverse().forEach(widget => { widget.index = 0; });
    }
    function configure(widget) { widget.currentConfigGroup = ["General"]; return widget; }
    function disableDuplicate(plugin) {
        const ids = Object.keys(request.replacements).filter(id => request.replacements[id] === plugin);
        if (!ids.length) return;
        bar.widgets("org.kde.plasma.systemtray").forEach(tray => {
            configure(tray);
            function list(key) { return String(tray.readConfig(key, "")).split(",").filter(Boolean); }
            ["extraItems", "shownItems"].forEach(key => tray.writeConfig(key, list(key).filter(id => !ids.includes(id))));
            ["knownItems", "hiddenItems"].forEach(key => tray.writeConfig(key, Array.from(new Set(list(key).concat(ids)))));
            tray.reloadConfig();
        });
    }
    let selected = 0;
    try {
        if (action[0] === "add") {
            if (!knownWidgetTypes.includes(action[1])) throw new Error("unavailable");
            // The everyday controls each represent one system state. Choosing
            // one already on this bar edits it instead of creating duplicates.
            const widget = bar.widgets(action[1])[0] || bar.addWidget(action[1]);
            if (!widget) throw new Error("add");
            selected = widget.id;
            disableDuplicate(action[1]);
        } else if (action[0] === "modernize") {
            // Validate every replacement before touching the existing bar.
            const needed = Object.keys(request.replacements).filter(id => bar.widgets(id).length ||
                bar.widgets("org.kde.plasma.systemtray").some(tray => {
                    configure(tray); return String(tray.readConfig("extraItems", "")).split(",").includes(id);
                }));
            if (needed.some(id => !knownWidgetTypes.includes(request.replacements[id]))) throw new Error("unavailable");
            const created = [];
            try {
                needed.forEach(id => {
                    const plugin = request.replacements[id];
                    if (!bar.widgets(plugin).length) {
                        const widget = bar.addWidget(plugin);
                        if (!widget) throw new Error("add");
                        created.push(widget);
                    }
                });
            } catch (error) { created.forEach(widget => widget.remove()); throw error; }
            // Only retire original controls after every replacement exists.
            needed.forEach(id => {
                const plugin = request.replacements[id], old = bar.widgets(id);
                const replacement = bar.widgets(plugin)[0];
                if (old.length) replacement.index = old[0].index;
                old.forEach(widget => widget.remove());
                disableDuplicate(plugin);
                selected = replacement.id;
            });
        } else if (action[0] !== "list") {
            const widget = bar.widgetById(Number(action[1]));
            if (!widget) throw new Error("missing");
            selected = widget.id;
            if (action[0] === "remove") { widget.remove(); selected = 0; }
            else if (action[0] === "move") {
                const order = ordered(), index = order.findIndex(item => item.id === widget.id);
                const next = Math.max(0, Math.min(order.length-1, index+Number(action[2])));
                if (next !== index) { order.splice(index, 1); order.splice(next, 0, widget); arrange(order); }
            } else if (action[0] === "place") {
                // Resolve both identities at drop time, after any other layout
                // changes. Moving the existing widget preserves all its state.
                const order = ordered(), from = order.findIndex(item => item.id === widget.id);
                const target = order.findIndex(item => item.id === Number(action[2]));
                if (target < 0) throw new Error("missing-target");
                if (target !== from) {
                    const next = target + (action[3] === "after" ? 1 : 0) - (from < target ? 1 : 0);
                    if (next !== from) { order.splice(from, 1); order.splice(next, 0, widget); arrange(order); }
                }
            } else if (action[0] === "edit") {
                bar.currentConfigGroup = ["Monet"];
                bar.writeConfig("selectedItem", widget.id);
                bar.showConfigurationInterface();
                reply({ok:true}); return;
            } else if (action[0] === "options") {
                widget.showConfigurationInterface();
            } else {
                configure(widget);
                const schema = request.fields[widget.type] || {};
                if (action[0] === "reset") Object.keys(schema).forEach(key => widget.writeConfig(key, schema[key][1]));
                else {
                    const field = schema[action[2]];
                    if (!field || (field[0] === "bool" && !["true", "false"].includes(action[3]))) throw new Error("setting");
                    widget.writeConfig(action[2], field[0] === "bool" ? action[3] === "true" : action[3]);
                }
                widget.reloadConfig();
            }
        }
        bar.currentConfigGroup = ["Monet"];
        const requested = Number(bar.readConfig("selectedItem", 0));
        if (requested) { selected = requested; bar.writeConfig("selectedItem", 0); }
        const items = ordered().map(widget => {
            configure(widget);
            const entry = request.catalog.find(row => row.plugin === widget.type);
            const settings = {}, schema = request.fields[widget.type] || {};
            Object.keys(schema).forEach(key => {
                const value = widget.readConfig(key, schema[key][1]);
                settings[key] = schema[key][0] === "bool" ? /^(true|1)$/i.test(String(value)) : String(value);
            });
            return {id:widget.id, plugin:widget.type, name:entry ? entry.name : widget.type,
                    icon:entry ? entry.icon : "application-x-plasma", settings:settings,
                    replacement:request.replacements[widget.type] || ""};
        });
        reply({ok:true, items:items, selected:selected,
               catalog:request.catalog.filter(row => knownWidgetTypes.includes(row.plugin))});
    } catch (error) { reply({ok:false, problem:String(error)}); }
})();
