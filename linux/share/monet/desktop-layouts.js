// Capture/reconcile live panels through Plasma, without rewriting its config file.
(function () {
    const request = LAYOUT_REQUEST;
    const reply = value => print(JSON.stringify(value));
    const transient = new Set(['selectedItem', 'AppletOrder', 'lastScreen', 'SystrayContainmentId']);
    const runtime = new Set(['deadline','warnedDevices','timerResult','timerPaused','focusRound','focus','watchStart','watchElapsed']);
    function isRuntime(object, key) {
        return (object.type === 'org.monet.notch' && runtime.has(key)) ||
            (object.type === 'org.monet.transfers' && ['openRequest','hiddenTransfers'].includes(key)) ||
            (object.type === 'org.monet.menu' && key === 'favoritesPinned');
    }
    const properties = ['location','alignment','offset','lengthMode','minimumLength','maximumLength','height','hiding','floating','floatingApplets','opacity'];
    function identity(object, prefix) {
        object.currentConfigGroup = ['MonetLayout'];
        return String(object.readConfig('identity', prefix + object.id));
    }
    function groups(object, path, result, defaults) {
        if (path.length > 8) throw new Error('Settings nesting is too deep.');
        object.currentConfigGroup = path;
        const schema = defaults[path.join('/')] || {};
        const keys = Array.from(new Set(Array.from(object.configKeys).concat(Object.keys(schema)))).sort();
        const children = Array.from(object.configGroups).filter(key => !['Applets','Configuration','MonetLayout'].includes(key)).sort();
        const values = {};
        keys.forEach(key => {
            if (transient.has(key) || isRuntime(object,key)) return;
            // Structural containment keys are owned by Plasma, not preferences.
            if (!path.length && ['plugin','immutability','formfactor','location','activityId','wallpaperplugin'].includes(key)) return;
            values[key] = object.readConfig(key, schema[key] === undefined ? '' : schema[key]);
        });
        if (Object.keys(values).length) result.push({path:path, values:values});
        children.forEach(child => groups(object, path.concat([child]), result, defaults));
    }
    function config(object) {
        const result = [];
        const defaults = request.defaults[object.type] || {};
        groups(object, [], result, defaults);
        // Default-only groups don't appear in configGroups yet.
        Object.keys(defaults).forEach(path => {
            if (!result.some(row => row.path.join('/') === path)) groups(object, path.split('/'), result, defaults);
        });
        return result.sort((a,b) => a.path.join('/').localeCompare(b.path.join('/')));
    }
    function snapshot() {
        return {schema:1, panels:panels().map(panel => {
            const widgets = panel.widgets().sort((a,b) => a.index-b.index).map(widget => {
                const row = {key:identity(widget,'w'), plugin:widget.type, config:config(widget)};
                widget.currentConfigGroup = [];
                const embedded = Array.from(widget.configGroups).includes('Applets') ||
                    (widget.type === 'org.kde.plasma.systemtray' &&
                     (Array.from(widget.configKeys).includes('plugin') || widget.readConfig('SystrayContainmentId',0)));
                if (Object.prototype.hasOwnProperty.call(request.nested || {}, String(widget.id))) row.nested = request.nested[String(widget.id)];
                else if (embedded) throw new Error('Reopen the desktop editor to capture the widgets inside this panel item.');
                return row;
            });
            const geometry = {};
            properties.forEach(key => geometry[key] = panel[key]);
            // Fit/fill lengths depend on running applications and screen size.
            if (geometry.lengthMode !== 'custom') { geometry.minimumLength = 0; geometry.maximumLength = 0; }
            return {key:identity(panel,'p'), screen:panel.screen,
                connector:(request.screens || []).find(s => screenForConnector(s) === panel.screen) || '',
                geometry:geometry, config:config(panel), widgets:widgets};
        }).sort((a,b) => a.key.localeCompare(b.key))};
    }
    function findWidget(key) {
        for (const panel of panels()) for (const widget of panel.widgets())
            if (identity(widget,'w') === key) return {panel:panel,widget:widget};
        return null;
    }
    function writeConfig(object, saved) {
        const wanted = {};
        saved.forEach(group => wanted[group.path.join('/')] = group.values);
        // Delete preferences introduced after the snapshot. The ConfigFile
        // wrapper shares Plasma's KConfig and leaves unrelated applet data alone.
        const base = ['Containments',String(object.id)];
        let owner = null;
        if (object.type !== 'org.kde.panel') {
            owner = panels().find(p => p.widgetById(object.id));
            if (owner) {
                object.currentConfigGroup = [];
                // Embedded containments (including the current system tray)
                // use their own root group; ordinary applets add Configuration.
                // Deleting in the wrong group leaves a changed default stuck
                // after undo, even though writeConfig uses the correct object.
                const embedded = Array.from(object.configKeys).includes('plugin');
                base.splice(1,1,String(owner.id),'Applets',String(object.id));
                if (!embedded) base.push('Configuration');
            }
        }
        function clear(path) {
            object.currentConfigGroup = path;
            const keys = Array.from(object.configKeys), children = Array.from(object.configGroups);
            const keep = wanted[path.join('/')] || {};
            const file = new ConfigFile('plasma-org.kde.plasma.desktop-appletsrc');
            let group = file;
            base.concat(path).forEach(part => group = new ConfigFile(group,part));
            keys.forEach(key => {
                if (!transient.has(key) && !isRuntime(object,key) &&
                    !['plugin','immutability','formfactor','location','activityId','wallpaperplugin'].includes(key) && !(key in keep))
                    group.deleteEntry(key);
            });
            children.filter(key => !['Applets','Configuration','MonetLayout'].includes(key)).forEach(child => clear(path.concat([child])));
        }
        clear([]);
        saved.forEach(group => {
            object.currentConfigGroup = group.path;
            Object.keys(group.values).filter(key => !transient.has(key) && !isRuntime(object,key))
                .forEach(key => object.writeConfig(key,group.values[key]));
        });
        object.reloadConfig();
    }
    try {
        if (request.action === 'capture') { reply({ok:true, snapshot:snapshot()}); return; }
        const saved = request.snapshot, plan = request.plan || {stage:'prepare'};
        if (plan.stage === 'prepare') {
            function plugins(rows) { return [].concat.apply([], rows.map(w => [w.plugin].concat(plugins(w.nested || [])))); }
            const missing = Array.from(new Set([].concat.apply([],saved.panels.map(p => plugins(p.widgets)))))
                .filter(plugin => !knownWidgetTypes.includes(plugin));
            if (missing.length) throw new Error('Install these widgets before applying this layout: ' + missing.join(', '));
            plan.panels = []; plan.moves = []; plan.createdWidgets = []; plan.createdPanels = [];
            try {
                saved.panels.forEach(entry => {
                    let panel = panels().find(p => identity(p,'p') === entry.key);
                    if (!panel) {
                        panel = new Panel(); plan.createdPanels.push(panel.id);
                        panel.currentConfigGroup = ['MonetLayout']; panel.writeConfig('identity',entry.key);
                    }
                    const target = {key:entry.key,id:panel.id,widgets:[]}; plan.panels.push(target);
                    entry.widgets.forEach(row => {
                        let found = findWidget(row.key);
                        if (found && found.widget.type !== row.plugin) throw new Error('This layout has a conflicting widget identity.');
                        let widget = found?.widget;
                        if (!widget) {
                            widget = panel.addWidget(row.plugin);
                            if (!widget) throw new Error('Could not add ' + row.plugin);
                            plan.createdWidgets.push({panel:panel.id,id:widget.id});
                            widget.currentConfigGroup = ['MonetLayout']; widget.writeConfig('identity',row.key);
                        } else if (found.panel.id !== panel.id) plan.moves.push({key:row.key,to:panel.id});
                        target.widgets.push({key:row.key,id:widget.id});
                    });
                });
            } catch (error) {
                plan.createdWidgets.forEach(w => panelById(w.panel)?.widgetById(w.id)?.remove());
                plan.createdPanels.forEach(id => panelById(id)?.remove());
                throw error;
            }
            plan.stage = 'move'; reply({ok:true,pending:plan}); return;
        }
        if (plan.stage === 'move') {
            if (plan.panels.some(row => panelById(row.id)?.widgets().some(w => w.index < 0))) {
                reply({ok:true,pending:plan}); return;
            }
            if (plan.moves.length) {
                const move = plan.moves.shift(), found = findWidget(move.key);
                if (!found) throw new Error('An item disappeared while restoring the layout.');
                panelById(move.to).addWidget(found.widget);
                reply({ok:true,pending:plan}); return;
            }
            plan.stage = 'configure';
        }
        if (plan.stage === 'configure') {
            plan.nested = {};
            saved.panels.forEach(entry => {
                const record = plan.panels.find(p => p.key === entry.key), panel = panelById(record.id);
                if (!panel) throw new Error('A panel disappeared while restoring the layout.');
                const connector = entry.connector ? screenForConnector(entry.connector) : entry.screen;
                if (connector >= 0 && connector < screenCount) panel.screen = connector;
                else if (panel.screen < 0) panel.screen = 0;
                const size = screenGeometry(panel.screen), vertical = ['left','right'].includes(entry.geometry.location);
                const extent = vertical ? size.height : size.width;
                writeConfig(panel,entry.config);
                properties.filter(key => !['minimumLength','maximumLength','offset'].includes(key)).forEach(key => panel[key] = entry.geometry[key]);
                if (entry.geometry.lengthMode === 'custom') {
                    const maximum = Math.min(extent, Math.max(80,entry.geometry.maximumLength));
                    panel.maximumLength = Math.max(panel.maximumLength,maximum);
                    panel.minimumLength = Math.min(maximum,Math.max(80,entry.geometry.minimumLength));
                    panel.maximumLength = maximum;
                    panel.offset = Math.min(Math.max(0,entry.geometry.offset), Math.max(0,extent-maximum)/(entry.geometry.alignment === 'center' ? 2 : 1));
                } else panel.offset = Math.max(0,Math.min(extent-80,entry.geometry.offset));
                entry.widgets.forEach(row => writeConfig(panel.widgetById(record.widgets.find(w => w.key === row.key).id),row.config));
                entry.widgets.filter(row => row.nested !== undefined).forEach(row => {
                    plan.nested[String(record.widgets.find(w => w.key === row.key).id)] = row.nested;
                });
                record.widgets.slice().reverse().forEach(row => panel.widgetById(row.id).index = 0);
            });
            plan.stage = 'nested'; reply({ok:true,pending:plan}); return;
        }
        if (plan.stage !== 'retire') throw new Error('The desktop editor must restore nested widget settings first.');
        // Retire unwanted objects only after all replacements have been created,
        // moved and configured on a subsequent event-loop turn.
        const ids = [].concat.apply([],plan.panels.map(p => p.widgets.map(w => w.id)));
        panels().forEach(panel => {
            panel.widgets().filter(w => !ids.includes(w.id)).forEach(w => w.remove());
            if (!plan.panels.some(p => p.id === panel.id)) panel.remove();
        });
        reply({ok:true});
    } catch (error) { reply({ok:false,problem:String(error)}); }
})();
