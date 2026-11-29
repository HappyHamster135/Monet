const assert = require('node:assert/strict');
const {EventEmitter} = require('node:events');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {test} = require('node:test');
const source = fs.readFileSync(path.join(__dirname, '../linux/share/monet/spotify/theme.js'), 'utf8');
const code = source.slice(source.indexOf('    function attachVideoVolume()'), source.indexOf('    function propsFor('));

function setup() {
    let desired = .7, actual = .4, local = true, unload;
    let state = {playbackId: 'one', item: {uri: 'spotify:track:video', type: 'track', mediaType: 'video'}};
    const writes = [], frames = [], pe = new EventEmitter(), ce = new EventEmitter(), ve = new EventEmitter();
    const video = Object.assign(new EventEmitter(), {getVolume: async () => actual,
        setVolume: async value => { actual = value; writes.push(value); video.emit('VOLUME_CHANGED'); }});
    const playback = {_isLocal: true, getVolume: async () => desired, getEvents: () => ve};
    const apis = {PlaybackAPI: playback, PlayerAPI: {getEvents: () => pe, getState: () => state},
        ConnectDevicesAPI: {getEvents: () => ce, getActiveDevice: () => ({isLocal: local})}, VideoAPI: {_player: video}};
    const context = vm.createContext({nativeAPI: name => apis[name], requestAnimationFrame: fn => frames.push(fn),
        window: {addEventListener: (name, fn) => { if (name === 'beforeunload') unload = fn; }}});
    vm.runInContext(code, context);
    assert.equal(vm.runInContext('attachVideoVolume()', context), true);
    return {writes, playback, video, ve, pe, ce, frames,
        flush: async () => { while (frames.length) await frames.shift()(); },
        volume(value) { desired = value; ve.emit('volume'); },
        stale(value) { actual = value; video.emit('VOLUME_CHANGED'); },
        local(value) { local = value; playback._isLocal = value; ce.emit('update'); },
        item(value) { state = {...state, item: value}; pe.emit('update'); },
        dispose() { unload(); }
    };
}

test('music video follows the current local slider without changing the slider or applying gain', async () => {
    const env = setup(); await env.flush(); assert.deepEqual(env.writes, [.7]);
    env.volume(.5); await env.flush(); assert.deepEqual(env.writes, [.7, .5]);
    env.stale(.3); await env.flush(); assert.deepEqual(env.writes, [.7, .5, .5]);
    for (let i = 0; i < 20; i++) env.video.emit('STATE_CHANGED');
    await env.flush(); assert.equal(env.writes.length, 3, 'matching volumes require no writes');
});
test('mute and unmute use native zero and restored volume', async () => {
    const env = setup(); env.volume(0); await env.flush();
    env.volume(.65); await env.flush(); assert.deepEqual(env.writes, [0, .65]);
});
test('remote playback, audio tracks and podcasts retain native behavior', async () => {
    const env = setup(); env.local(false); await env.flush(); assert.deepEqual(env.writes, []);
    env.item({uri: 'audio', type: 'track', mediaType: 'audio'}); env.local(true); await env.flush();
    env.item({uri: 'podcast', type: 'episode', mediaType: 'video'}); await env.flush();
    assert.deepEqual(env.writes, []);
    env.item({uri: 'video', type: 'track', mediaType: 'video'}); await env.flush(); assert.deepEqual(env.writes, [.7]);
});
test('a stale async volume read cannot override a newer slider change', async () => {
    const env = setup(); let resolve;
    env.playback.getVolume = () => new Promise(done => { resolve = done; });
    const checking = env.frames.shift()();
    env.volume(.2); env.playback.getVolume = async () => .2; resolve(.7);
    await checking; await env.flush(); assert.deepEqual(env.writes, [.2]);
});
test('a device transfer during a pending check cannot change remote playback', async () => {
    const env = setup(); let resolve;
    env.playback.getVolume = () => new Promise(done => { resolve = done; });
    const checking = env.frames.shift()(); env.local(false); resolve(.7);
    await checking; await env.flush(); assert.deepEqual(env.writes, []);
});
test('invalid readings and unavailable SDK retain native playback', async () => {
    const env = setup();
    for (const value of [-1, 2, NaN, undefined]) { env.volume(value); await env.flush(); }
    env.video.getVolume = async () => { throw Error('Player not initialized'); };
    env.volume(.5); await env.flush(); assert.deepEqual(env.writes, []);
});
test('unload removes native listeners and cancels queued reconciliation', async () => {
    const env = setup(); env.dispose(); await env.flush();
    for (const emitter of [env.pe, env.ce, env.ve, env.video]) assert.deepEqual(emitter.eventNames(), []);
    assert.deepEqual(env.writes, []);
});
