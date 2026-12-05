const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const {createPolicy, summarize} = require('../linux/share/monet/spotify/performance.js');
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
    const add = (name, fn) => {const old = events.get(name); events.set(name, old ? (...args) => {old(...args); fn(...args);} : fn);};
    const document = {hidden: false, focused: true, documentElement: {dataset: {}},
        hasFocus() {return this.focused;}, addEventListener: add, removeEventListener() {}};
    const timers = new Map();
    const context = {window: {addEventListener: add, removeEventListener() {}}, navigator: {hardwareConcurrency: 16, deviceMemory: 8}, document,
        setTimeout(fn) {timers.set(++next, fn); return next;}, clearTimeout(id) {timers.delete(id);},
        performance: {now: () => now}, requestAnimationFrame(fn) {callbacks.set(++next, fn); return next;},
        cancelAnimationFrame(id) {callbacks.delete(id);}};
    vm.runInNewContext(fs.readFileSync(require.resolve('../linux/share/monet/spotify/performance.js'), 'utf8'), context);
    return {context, callbacks, events, document, timers, advance(ms) {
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
test('measurement reports percentiles without treating missing input as zero delay', async () => {
    assert.deepEqual(summarize([]), {samples: 0, p50Ms: null, p95Ms: null, p99Ms: null, maxMs: null});
    assert.equal(summarize([10, 20, 30, NaN, -1, Infinity]).p95Ms, 30);
    const r = renderer(), api = r.context.window.MonetPerformance;
    assert.equal(r.callbacks.size, 0); // Recording is opt-in.
    const pending = api.measure('Home scrolling', {durationMs: 1000, refreshHz: 120});
    await assert.rejects(api.measure('overlapping recording'));
    r.advance(10);
    for (let i = 0; i < 99; i++) r.advance(10);
    const report = await pending;
    assert.equal(report.status, 'complete');
    assert.equal(report.frame.samples, 99);
    assert.equal(report.frame.p95Ms, 10);
    assert.equal(report.frame.overBudgetFrames, 0);
    assert.equal(report.discreteInput.availability, 'unavailable');
    assert.equal(report.discreteInput.processingDelay.p95Ms, null);
    assert.equal(r.callbacks.size, 0);
    assert.equal(r.timers.size, 0);
});
test('losing focus interrupts a recording and releases its timer', async () => {
    const r = renderer(), api = r.context.window.MonetPerformance;
    const pending = api.measure('Artist page', {durationMs: 1000});
    r.advance(16); r.document.focused = false; r.events.get('blur')();
    assert.equal((await pending).status, 'interrupted');
    assert.equal(r.callbacks.size, 0); assert.equal(r.timers.size, 0);
    await assert.rejects(api.measure('not focused'));
    r.document.focused = true;
    for (const options of [{durationMs: NaN}, {durationMs: 61000}, {refreshHz: 0}])
        await assert.rejects(api.measure('invalid', options));
});
test('Event Timing is bounded and records delays without event targets or contents', async () => {
    const r = renderer(); let callback, disconnected = false;
    r.context.PerformanceObserver = class {
        static supportedEntryTypes = ['event'];
        constructor(fn) {callback = fn;}
        observe(options) {assert.equal(options.durationThreshold, 16); assert.equal(options.buffered, false);}
        takeRecords() {return [];}
        disconnect() {disconnected = true;}
    };
    const pending = r.context.window.MonetPerformance.measure('Lyrics', {durationMs: 1000});
    callback({getEntries: () => [{startTime: 50, processingStart: 75, duration: 40, target: 'private text'},
        {startTime: -100, processingStart: 0, duration: 100}]});
    for (let i = 0; i < 20; i++) r.advance(50);
    const report = await pending;
    assert.equal(report.discreteInput.availability, 'available');
    assert.equal(report.discreteInput.processingDelay.p95Ms, 25);
    assert.equal(report.discreteInput.eventDuration.p95Ms, 40);
    assert.equal(report.frame.overBudgetFrames, 19);
    assert.equal(JSON.stringify(report).includes('private'), false);
    assert.equal(disconnected, true);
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
