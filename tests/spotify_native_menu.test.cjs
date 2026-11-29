const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {test} = require('node:test');
const source = fs.readFileSync(path.resolve(__dirname, '../linux/share/monet/spotify/theme.js'), 'utf8');
const start = source.indexOf('    let nativeMenuAlignment =');
const end = source.indexOf('    const artistChoices =', start);
const settle = () => new Promise(resolve => setImmediate(resolve));
function setup() {
    const heights = [], observers = []; let level = 0, zoomReads = 0;
    let button = {getBoundingClientRect: () => ({y: 27, height: 42})};
    const control = {async setTitlebarHeight(height) { heights.push(height); }};
    const zoom = {async getZoomLevel() { zoomReads++; return level; }};
    const context = vm.createContext({window: {devicePixelRatio: 1.90625}, document: {body: {}},
        find: () => button, nativeAPI: name => name === 'ControlMessageAPI' ? control : zoom,
        ResizeObserver: class {
            constructor(callback) { this.callback = callback; this.targets = new Set(); observers.push(this); }
            observe(node) { this.targets.add(node); }
            unobserve(node) { this.targets.delete(node); }
            disconnect() { this.targets.clear(); }
        }});
    vm.runInContext(source.slice(start, end) + '\nthis.align = alignNativeMenu;', context);
    return {context, control, heights, observers, align: context.align, zoomReads: () => zoomReads,
        setZoom(value) { level = value; context.window.devicePixelRatio = 1.90625 * Math.pow(1.2, level / 100); },
        setButton(value) { button = value; }};
}
test('late native startup requests cannot reset the menu to the stock height', async () => {
    const env = setup(); env.align(); await settle();
    assert.deepEqual(env.heights, [96]);
    await env.control.setTitlebarHeight(64);
    assert.deepEqual(env.heights, [96]);
});
test('zoom and compact spacing align native pixels with the DOM navigation center', async () => {
    const env = setup(); env.align(); await settle();
    env.setZoom(100); await env.control.setTitlebarHeight(64 * 1.2);
    assert.equal(env.heights.at(-1), 116);
    env.setButton({getBoundingClientRect: () => ({y: 19, height: 42})}); env.align(); await settle();
    assert.equal(env.heights.at(-1), 96);
    env.setZoom(0); env.observers[0].callback(); await settle();
    assert.equal(env.heights.at(-1), 80);
});
test('unchanged layout sends no repeated native requests or zoom reads', async () => {
    const env = setup(); env.align(); await settle();
    for (let i = 0; i < 100; i++) env.align();
    await settle();
    assert.deepEqual(env.heights, [96]); assert.equal(env.zoomReads(), 1);
});
test('a remounted navigation button replaces the detached observer target', async () => {
    const env = setup(); env.align(); await settle();
    const replacement = {getBoundingClientRect: () => ({y: 20, height: 40})};
    env.setButton(replacement); env.align(); await settle();
    assert.equal(env.observers.length, 1); assert.equal(env.observers[0].targets.size, 2);
    assert.ok(env.observers[0].targets.has(replacement)); assert.equal(env.heights.at(-1), 80);
});
test('views without navigation retain the requested native height', async () => {
    const env = setup(); env.align(); await settle(); env.setButton(null);
    await env.control.setTitlebarHeight(64); assert.equal(env.heights.at(-1), 64);
    env.setButton({getBoundingClientRect: () => ({y: 27, height: 42})}); env.align(); await settle();
    assert.equal(env.heights.at(-1), 96);
});
