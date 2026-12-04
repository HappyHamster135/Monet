const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const {createPolicy} = require('../linux/share/monet/spotify/performance.js');
const busy = {frames: 30, slow: 10, stalled: 400, duration: 1200};
const good = {frames: 72, slow: 0, stalled: 0, duration: 1200};
test('strong and unknown hardware retain full rendering', () => {
    for (const hints of [{}, {cores: 20, memory: 8}, {cores: 0, memory: 0}])
        assert.equal(createPolicy(hints).mode, 'full');
});
test('either limited memory or limited cores selects the lighter baseline', () => {
    for (const hints of [{cores: 4, memory: 8}, {cores: 16, memory: 4}, {cores: 2}]) {
        const p = createPolicy(hints);
        assert.equal(p.mode, 'reduced'); assert.equal(p.reason, 'hardware');
        for (let t = 0; t < 90000; t += 1200) p.observe(good, t);
        assert.equal(p.mode, 'reduced');
    }
});
test('one startup hitch does not lower quality; sustained pressure does', () => {
    const p = createPolicy();
    assert.equal(p.observe(busy, 1200), false);
    p.observe(good, 2400);
    assert.equal(p.observe(busy, 3600), false);
    assert.equal(p.observe(busy, 4800), true);
    assert.equal(p.mode, 'reduced'); assert.equal(p.reason, 'responsiveness');
});
test('long stalls count even when most frames are timely', () => {
    const p = createPolicy(), sample = {...good, stalled: 500};
    p.observe(sample, 1200); p.observe(sample, 2400);
    assert.equal(p.mode, 'reduced');
});
test('partial and invalid windows do not change evidence', () => {
    const p = createPolicy(); p.observe(busy, 1200);
    for (const sample of [{...good, frames: 4}, {...good, duration: 400}, {...good, slow: NaN}, {...good, stalled: -1}])
        assert.equal(p.observe(sample, 2000), false);
    assert.equal(p.observe(busy, 2400), true);
});
test('recovery requires recent healthy interactions and a cooldown', () => {
    const p = createPolicy(); p.observe(busy, 1200); p.observe(busy, 2400);
    for (const t of [3600, 4800, 6000]) assert.equal(p.observe(good, t), false);
    p.observe(busy, 22000); // Break healthy streak, even after the cooldown.
    for (const t of [24000, 25200]) assert.equal(p.observe(good, t), false);
    assert.equal(p.observe(good, 26400), true);
    assert.equal(p.mode, 'full'); assert.equal(p.reason, 'recovered');
});
function renderer() {
    let now = 0, next = 0;
    const callbacks = new Map(), events = new Map();
    const document = {hidden: false, focused: true, documentElement: {dataset: {}},
        hasFocus() {return this.focused;}, addEventListener(name, fn) {events.set(name, fn);}};
    const context = {window: {}, navigator: {hardwareConcurrency: 16, deviceMemory: 8}, document,
        performance: {now: () => now}, requestAnimationFrame(fn) {callbacks.set(++next, fn); return next;},
        cancelAnimationFrame(id) {callbacks.delete(id);}};
    vm.runInNewContext(fs.readFileSync(require.resolve('../linux/share/monet/spotify/performance.js'), 'utf8'), context);
    return {context, callbacks, events, document, advance(ms) {
        now += ms; const queue = [...callbacks.values()]; callbacks.clear(); queue.forEach(fn => fn(now));
    }, input(inside = true) {events.get('wheel')({target: {closest: () => inside}});}};
}
test('monitor sleeps when idle, outside the content, hidden, or unfocused', () => {
    const r = renderer(); assert.equal(r.callbacks.size, 0);
    r.input(false); assert.equal(r.callbacks.size, 0);
    r.input(); assert.equal(r.callbacks.size, 1);
    for (let i = 0; i < 20; i++) r.advance(16);
    assert.equal(r.callbacks.size, 0);
    r.document.focused = false; r.input(); assert.equal(r.callbacks.size, 0);
    r.document.focused = true; r.input(); r.document.hidden = true;
    r.events.get('visibilitychange')(); assert.equal(r.callbacks.size, 0);
    r.input(); assert.equal(r.callbacks.size, 0);
});
test('renderer publishes adaptive changes, subscriptions can be removed', () => {
    const r = renderer(), changes = [], policy = r.context.window.MonetPerformance;
    const remove = policy.subscribe(mode => changes.push(mode));
    for (let i = 0; i < 64; i++) {r.input(); r.advance(50);}
    assert.equal(policy.mode, 'reduced'); assert.deepEqual(changes, ['reduced']);
    assert.equal(r.document.documentElement.dataset.monetPerformance, 'reduced');
    remove(); r.advance(21000); // Idle time alone does not promote quality.
    assert.equal(policy.mode, 'reduced');
    for (let i = 0; i < 240; i++) {r.input(); r.advance(16);}
    assert.equal(policy.mode, 'full'); assert.deepEqual(changes, ['reduced']);
});
