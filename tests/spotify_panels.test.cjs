const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {test} = require('node:test');
const source = fs.readFileSync(path.join(__dirname, '../linux/share/monet/spotify/theme.js'), 'utf8');
const preferenceCode = source.slice(source.indexOf("    const panelKey ="),
    source.indexOf("    document.addEventListener('pointerdown'"));
const closeCode = source.slice(source.indexOf('    function sidebarCloseButton('), source.indexOf('    function sidebarState('));

function setup(savedHidden, initialHidden, nativeGuard = false) {
    let hidden = initialHidden, clicks = 0, menuClicks = 0, controls = true;
    const frames = [], timers = [], cleanups = [];
    let guards = {};
    const panel = {closest: () => hidden ? {} : null,
        querySelector: selector => selector === 'button' ? menu : controls ? button : null,
        querySelectorAll: () => [menu]};
    const mountGuard = () => {
        panel.__reactFiber$test = {return: {memoizedProps: {value: [
            {context: {sendGuards: guards}}, {send() {}}, {config: {id: 'RightPanelState'}}
        ]}}};
    };
    if (nativeGuard) mountGuard();
    let action, cleanup;
    const events = {addListener(name, fn) { assert.equal(name, 'action'); action = fn; },
        removeListener(name, fn) { assert.equal(name, 'action'); assert.equal(fn, action); action = null; }};
    const button = {closest: () => null, click() { hidden = !hidden; clicks++; }};
    const menu = {closest: () => null, click() { menuClicks++; }};
    const store = {
        getItem: key => key === 'monet.panel-layout.v1' ? {version: 1, rightHidden: savedHidden} : null,
        setItem() {}, getEvents: () => ({addListener() {}})
    };
    const context = vm.createContext({
        setTimeout: fn => timers.push(fn),
        nativeAPI: name => name === 'PlayerAPI' ? {getEvents: () => events} : store,
        window: {addEventListener(name, fn) { assert.equal(name, 'beforeunload'); cleanup = fn; cleanups.push(fn); }},
        library: () => ({}), librarySizeButton: () => null,
        sidebarState: () => ({panel, opener: controls ? button : null}),
        document: {querySelectorAll: () => []},
        requestAnimationFrame: fn => frames.push(fn)
    });
    vm.runInContext(closeCode + preferenceCode, context);
    vm.runInContext('if (typeof attachPanelPlayback === \"function\") attachPanelPlayback()', context);
    return {
        sync() { vm.runInContext('syncPanelPreferences()', context); while (frames.length) frames.shift()(); },
        navigate() { vm.runInContext('restorePanelsAfterNavigation()', context); },
        settle() { while (timers.length) { timers.shift()(); while (frames.length) frames.shift()(); } },
        interact() { vm.runInContext('cancelPanelNavigation()', context); },
        play(name = 'play') { action?.({data: {action: name, context: {uri: 'spotify:playlist:another'}}}); },
        unload() { cleanup(); return action; },
        transition(type, extra = {}) {
            const input = {event: {type, ...extra}, currentPanel: hidden ? 'disabled' : 'now_playing_view', nextPanel: 'now_playing_view'};
            if (Object.values(guards).every(fn => fn(input))) hidden = false;
        },
        guards: () => guards, pendingTimers: () => timers.length,
        remount() { const old = guards; guards = {}; mountGuard(); return old; },
        dispose() { for (const fn of cleanups) fn(); },
        hidden: () => hidden, clicks: () => clicks, menuClicks: () => menuClicks,
        open() { hidden = false; }, close() { hidden = true; }, controls(value) { controls = value; }
    };
}

test('native automatic transitions keep the pane closed before any frame or timer', () => {
    const env = setup(true, true, true);
    env.sync();
    for (const type of ['play_click', 'playback_autoplay', 'playback_autoplay_context_changed']) {
        env.play(); env.transition(type, {playerState: {item: {type: 'track', mediaType: 'video'}}});
        assert.equal(env.hidden(), true);
    }
    env.navigate();
    assert.equal(env.pendingTimers(), 0, 'a guarded transition needs no delayed close retries');
    assert.equal(env.clicks(), 0);
    assert.equal(env.menuClicks(), 0);
});
test('native guard preserves intentional panel actions and advertisement transitions', () => {
    const env = setup(true, true, true);
    env.sync();
    for (const type of ['npv_button_click', 'queue_button_click', 'device_picker_button_click', 'jam_connect_bar_click']) {
        env.close(); env.transition(type); assert.equal(env.hidden(), false, type);
    }
    env.close(); env.transition('playback_autoplay', {playerState: {item: {type: 'ad'}}});
    assert.equal(env.hidden(), false);
});
test('native guard respects an open preference and already open panels', () => {
    const open = setup(false, false, true); open.sync(); open.transition('playback_autoplay_context_changed');
    assert.equal(open.hidden(), false);
    const closed = setup(true, true, true); closed.sync(); closed.open(); closed.transition('play_click');
    assert.equal(closed.hidden(), false);
});
test('remounting the native machine removes the old guard and retains unrelated guards', () => {
    const env = setup(true, true, true);
    const other = () => true; env.guards().other = other;
    env.sync(); env.sync();
    assert.equal(Object.keys(env.guards()).length, 2);
    const old = env.remount(); env.sync();
    assert.deepEqual(old, {other});
    env.transition('play_click'); assert.equal(env.hidden(), true);
    env.dispose(); assert.deepEqual(env.guards(), {});
});

test('closed startup preference cannot dismiss Connect or Queue opened later', () => {
    const env = setup(true, false);
    env.sync(); assert.equal(env.hidden(), true); assert.equal(env.clicks(), 1);
    env.open();
    for (let i = 0; i < 10; i++) env.sync();
    assert.equal(env.hidden(), false, 'native panel must stay open after user interaction');
    assert.equal(env.clicks(), 1);
});
test('open startup preference does not fight a later close or responsive collapse', () => {
    const env = setup(false, true);
    env.sync(); assert.equal(env.hidden(), false);
    env.close(); env.sync(); assert.equal(env.hidden(), true); assert.equal(env.clicks(), 1);
});
test('already restored closed state respects subsequent native views', () => {
    const env = setup(true, true);
    env.sync(); env.open(); env.sync();
    assert.equal(env.hidden(), false); assert.equal(env.clicks(), 0);
});
test('startup waits for its native control before restoring once', () => {
    const env = setup(true, false);
    env.controls(false); env.sync(); assert.equal(env.clicks(), 0);
    env.controls(true); env.sync(); assert.equal(env.hidden(), true); assert.equal(env.clicks(), 1);
});

test('navigation restores a hidden pane even if native routing reopens it after mount', () => {
    const env = setup(true, true);
    env.sync(); env.navigate(); env.open(); env.settle();
    assert.equal(env.hidden(), true);
    env.navigate(); env.open(); env.settle();
    assert.equal(env.hidden(), true);
});
test('explicit Connect input wins over a pending route restoration', () => {
    const env = setup(true, true);
    env.sync(); env.navigate(); env.interact(); env.open(); env.settle();
    assert.equal(env.hidden(), false);
});
test('starting another playlist keeps a closed sidebar closed without navigation', () => {
    const env = setup(true, true);
    env.sync(); env.play(); env.open(); env.settle();
    assert.equal(env.hidden(), true);
    assert.equal(env.clicks(), 1);
    assert.equal(env.menuClicks(), 0, 'More precedes Close in the actual Spotify panel');
});
test('a remount without its close control never opens the song menu', () => {
    const env = setup(true, true);
    env.sync(); env.controls(false); env.play(); env.open(); env.settle();
    assert.equal(env.menuClicks(), 0);
    assert.equal(env.clicks(), 0);
    env.controls(true); env.sync();
    assert.equal(env.hidden(), true);
    assert.equal(env.menuClicks(), 0);
});
test('immersive Now Playing resolves its named collapse component, not a menu', () => {
    const context = vm.createContext({});
    vm.runInContext(closeCode, context);
    const menu = {closest: () => null, __reactFiber$test: {type: {displayName: 'ContextMenuButton'}}};
    const close = {closest: () => null, __reactFiber$test: {return: {elementType: {displayName: 'CollapseButton'}}}};
    const panel = {querySelector: () => null, querySelectorAll: () => [menu, close]};
    assert.equal(context.sidebarCloseButton(panel), close);
    close.disabled = true;
    assert.equal(context.sidebarCloseButton(panel), null);
});
test('alternate header hide control requires both its glyph and panel contract', () => {
    const context = vm.createContext({});
    vm.runInContext(closeCode, context);
    const paths = ['M5.03 10.53a.75.75 0 1 1-1.06-1.06L5.44 8 3.97 6.53a.75.75 0 0 1 1.06-1.06l2 2a.75.75 0 0 1 0 1.06z',
        'M1 0a1 1 0 0 0-1 1v14a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1V1a1 1 0 0 0-1-1zm.5 1.5h8v13h-8zm13 13H11v-13h3.5z'];
    const header = {memoizedProps: {panel: 0, panelLinkRef: {}, onClose() {}}};
    const close = {closest: () => null, __reactFiber$test: {return: header},
        querySelectorAll: () => paths.map(d => ({getAttribute: () => d}))};
    const menu = {closest: () => null, __reactFiber$test: {return: header}};
    const panel = {querySelector: () => null, querySelectorAll: () => [menu, close]};
    assert.equal(context.sidebarCloseButton(panel), close);
    close.__reactFiber$test.return = {};
    assert.equal(context.sidebarCloseButton(panel), null, 'the same glyph outside a panel header must be ignored');
});
test('deliberately opening Queue during a playback start cancels restoration', () => {
    const env = setup(true, true);
    env.sync(); env.play(); env.interact(); env.open(); env.settle();
    assert.equal(env.hidden(), false);
    assert.equal(env.clicks(), 0);
});
test('an open sidebar preference stays open when a playlist starts', () => {
    const env = setup(false, false);
    env.sync(); env.play(); env.settle();
    assert.equal(env.hidden(), false);
    assert.equal(env.clicks(), 0);
});
test('resume, pause and automatic track updates do not restore panels', () => {
    const env = setup(true, true);
    env.sync(); env.open();
    for (const action of ['resume', 'pause', 'skipToNext', 'update']) env.play(action);
    env.settle();
    assert.equal(env.hidden(), false);
    assert.equal(env.clicks(), 0);
    assert.equal(env.unload(), null);
});
