const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {test} = require('node:test');
const source = fs.readFileSync(path.join(__dirname, '../linux/share/monet/spotify/theme.js'), 'utf8');
const preferenceCode = source.slice(source.indexOf("    const panelKey ="),
    source.indexOf("    document.addEventListener('pointerdown'"));

function setup(savedHidden, initialHidden) {
    let hidden = initialHidden, clicks = 0, controls = true;
    const frames = [], timers = [];
    let action, cleanup;
    const events = {addListener(name, fn) { assert.equal(name, 'action'); action = fn; },
        removeListener(name, fn) { assert.equal(name, 'action'); assert.equal(fn, action); action = null; }};
    const button = {click() { hidden = !hidden; clicks++; }};
    const store = {
        getItem: key => key === 'monet.panel-layout.v1' ? {version: 1, rightHidden: savedHidden} : null,
        setItem() {}, getEvents: () => ({addListener() {}})
    };
    const context = vm.createContext({
        setTimeout: fn => timers.push(fn),
        nativeAPI: name => name === 'PlayerAPI' ? {getEvents: () => events} : store,
        window: {addEventListener(name, fn) { assert.equal(name, 'beforeunload'); cleanup = fn; }},
        library: () => ({}), librarySizeButton: () => null,
        sidebarState: () => ({panel: {closest: () => hidden ? {} : null,
            querySelector: () => controls ? button : null}, opener: controls ? button : null}),
        document: {querySelectorAll: () => []},
        requestAnimationFrame: fn => frames.push(fn)
    });
    vm.runInContext(preferenceCode, context);
    vm.runInContext('if (typeof attachPanelPlayback === \"function\") attachPanelPlayback()', context);
    return {
        sync() { vm.runInContext('syncPanelPreferences()', context); while (frames.length) frames.shift()(); },
        navigate() { vm.runInContext('restorePanelsAfterNavigation()', context); },
        settle() { while (timers.length) { timers.shift()(); while (frames.length) frames.shift()(); } },
        interact() { vm.runInContext('cancelPanelNavigation()', context); },
        play(name = 'play') { action?.({data: {action: name, context: {uri: 'spotify:playlist:another'}}}); },
        unload() { cleanup(); return action; },
        hidden: () => hidden, clicks: () => clicks,
        open() { hidden = false; }, close() { hidden = true; }, controls(value) { controls = value; }
    };
}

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
