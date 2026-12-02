const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {test} = require('node:test');
const root = path.resolve(__dirname, '../linux/share/monet/spotify');
const moduleSource = fs.readFileSync(path.join(root, 'personal-cache.js'), 'utf8');
const themeSource = fs.readFileSync(path.join(root, 'theme.js'), 'utf8');
const artist = 'spotify:artist:example';
const track = (id, name = 'Song ' + id) => ({uri: 'spotify:track:' + id, name,
    artists: {items: [{uri: artist}]}, __typename: 'Track', duration: {totalMilliseconds: 123456},
    albumOfTrack: {name: 'An album', coverArt: {sources: [{width: 64, url: 'https://i.scdn.co/image/abc123'}]}},
    unused: 'Native response fields must not be persisted'});
const copy = value => value === undefined ? undefined : JSON.parse(JSON.stringify(value));
function setup(saved, initialTime = 1800000000000) {
    let value = copy(saved), writes = 0, time = initialTime;
    const timers = new Map(); let nextTimer = 0;
    const storage = {getItem: () => copy(value), setItem: (_, data) => { value = copy(data); writes++; }};
    const context = vm.createContext({TextEncoder, setTimeout: fn => { timers.set(++nextTimer, fn); return nextTimer; },
        clearTimeout: id => timers.delete(id), Date: {now: () => time}});
    vm.runInContext(moduleSource, context);
    const api = context.MonetPersonalCache;
    const cache = api.create(storage, () => time);
    return {api, cache, storage, context, timers, advance: ms => time += ms, saved: () => value, writes: () => writes};
}
test('public play counts survive caching without changing personal rank', () => {
    const env = setup();
    env.cache.put(artist, [{...track('first'), playcount: '1234567890'}, {...track('second'), playcount: 0}], true);
    env.cache.flush();
    const saved = setup(env.saved()).cache.get(artist);
    assert.deepEqual(Array.from(saved.tracks, t => [t.uri, t.playcount]),
        [['spotify:track:first', 1234567890], ['spotify:track:second', 0]]);
    for (const value of [undefined, null, '', '12 plays', -1, 1.5, Infinity, true, '999999999999999999999'])
        assert.equal(env.api.playCount({playcount: value}), null);
});
test('old cached rows acquire counts without refreshing their history timestamp', () => {
    const env = setup(); env.cache.put(artist, [track('old')], true); env.cache.flush();
    const saved = copy(env.saved()); saved.entries[0][3][0].pop(); // v1's original five-field row
    const restored = setup(saved); const before = restored.cache.get(artist).at;
    assert.equal(restored.api.playCount(restored.cache.get(artist).tracks[0]), null);
    restored.advance(1000); restored.cache.setPlayCount('spotify:track:old', '42000'); restored.cache.flush();
    const result = setup(restored.saved()).cache.get(artist);
    assert.equal(result.at, before); assert.equal(result.tracks[0].playcount, 42000);
});
test('compact results survive restart without full responses, image bytes, or ranking changes', () => {
    const env = setup();
    env.cache.put(artist, [track('b'), track('a')], true); env.cache.flush();
    const restarted = setup(env.saved()), result = restarted.cache.get(artist);
    assert.equal(result.fresh, true);
    assert.deepEqual(Array.from(result.tracks, t => t.uri), ['spotify:track:b', 'spotify:track:a']);
    assert.equal(result.tracks[0].albumOfTrack.name, 'An album');
    assert.equal(result.tracks[0].duration.totalMilliseconds, 123456);
    assert.equal(JSON.stringify(env.saved()).includes('unused'), false);
    assert.equal(env.writes(), 1);
    for (let i = 0; i < 100; i++) env.cache.get(artist);
    assert.equal(env.writes(), 1, 'rendering must not write to storage');
});
test('video thumbnails and alternate sizes survive caching without downloading image bytes', () => {
    const env = setup(), video = track('video');
    video.albumOfTrack.coverArt.sources = [
        {width: 1280, url: 'https://i.scdn.co/image/large'},
        {width: 640, url: 'https://i.scdn.co/image/small'},
        {width: 32, url: 'https://i.scdn.co/image/tiny'}
    ];
    assert.equal(env.api.artwork(video).url, 'https://i.scdn.co/image/small');
    env.cache.put(artist, [video], true); env.cache.flush();
    assert.equal(setup(env.saved()).cache.get(artist).tracks[0].albumOfTrack.coverArt.sources[0].url,
        'https://i.scdn.co/image/small');
    video.albumOfTrack.coverArt.sources.push({width: 64, url: 'https://i.scdn.co/image/album'});
    assert.equal(env.api.artwork(video).url, 'https://i.scdn.co/image/album');
    video.albumOfTrack.coverArt.sources = [{width: 64, url: 'javascript:bad'},
        {url: 'https://i.scdn.co/image/unsized'}, {width: 32, url: 'spotify:image:tiny'}];
    assert.equal(env.api.artwork(video).url, 'spotify:image:tiny');
    assert.equal(env.api.artwork({}), null);
});
test('artwork repair preserves ranking age and order across artists and restart', () => {
    const env = setup(), missing = track('missing'); missing.albumOfTrack.coverArt.sources = [];
    env.cache.put(artist, [missing, track('other')], true);
    env.cache.put('spotify:artist:collaborator', [missing], true); env.cache.flush();
    const before = env.saved().entries[0]; env.advance(60000);
    env.cache.setArtwork(missing.uri, {width: 640, url: 'https://i.scdn.co/image/repaired'});
    env.cache.flush();
    const after = env.saved().entries[0];
    assert.equal(after[1], before[1], 'artwork must not extend the ranking freshness');
    assert.equal(after[2], before[2]);
    assert.deepEqual(after[3].map(t => t[0]), before[3].map(t => t[0]));
    const restarted = setup(env.saved());
    for (const uri of [artist, 'spotify:artist:collaborator'])
        assert.equal(restarted.cache.get(uri).tracks[0].albumOfTrack.coverArt.sources[0].url,
            'https://i.scdn.co/image/repaired');
    env.cache.setArtwork(missing.uri, {url: 'https://i.scdn.co/image/repaired'}); env.cache.flush();
    assert.equal(env.writes(), 2, 'unchanged artwork does not cause repeated writes');
});
test('six-hour expiry keeps stale tracks usable until refreshed, then expires old data', () => {
    const env = setup(); env.cache.put(artist, [track('old')], true);
    env.advance(env.api.freshFor + 1);
    assert.equal(env.cache.get(artist).fresh, false);
    env.cache.put(artist, [], false);
    assert.equal(env.cache.get(artist).tracks[0].uri, 'spotify:track:old');
    env.cache.put(artist, [track('new')], true);
    assert.equal(env.cache.get(artist).tracks[0].uri, 'spotify:track:new');
    env.advance(31 * 24 * 60 * 60 * 1000);
    assert.equal(env.cache.get(artist), null); env.cache.flush();
});
test('known empty history is cached, partial history is still refreshed', () => {
    const env = setup(); env.cache.put(artist, [], true);
    assert.equal(env.cache.get(artist).fresh, true);
    env.cache.put('spotify:artist:partial', [track('a')], false);
    assert.equal(env.cache.get('spotify:artist:partial').fresh, false); env.cache.flush();
});
test('artist count is bounded and recently viewed entries survive eviction', () => {
    const env = setup();
    for (let i = 0; i < 40; i++) env.cache.put('spotify:artist:a' + i, [track('t' + i)], true);
    env.cache.get('spotify:artist:a0'); env.cache.put('spotify:artist:next', [track('new')], true); env.cache.flush();
    assert.equal(env.saved().entries.length, 40);
    assert.ok(env.cache.get('spotify:artist:a0'));
    assert.equal(env.cache.get('spotify:artist:a1'), null);
});
test('serialized UTF-8 storage stays below 256 KiB even with long Unicode titles', () => {
    const env = setup();
    for (let i = 0; i < 40; i++) env.cache.put('spotify:artist:a' + i,
        Array.from({length: 20}, (_, j) => track('t' + i + 'x' + j, String(j) + '音'.repeat(509))), true);
    env.cache.flush();
    assert.ok(Buffer.byteLength(JSON.stringify(env.saved())) <= env.api.maxBytes);
    assert.ok(env.saved().entries.length < 40);
    assert.ok(env.saved().entries.every(entry => entry[3].length === 10));
});
test('a completed scan fills spare cache slots without evicting viewed artists', () => {
    const env = setup(); env.cache.put(artist, [track('saved')], true);
    env.cache.seed(Array.from({length: 60}, (_, i) => ['spotify:artist:a' + i, [track('t' + i)]]), 1800000000000);
    env.cache.flush(); assert.equal(env.saved().entries.length, 40);
    assert.equal(env.cache.get(artist).tracks[0].uri, 'spotify:track:saved');
    assert.equal(setup(env.saved()).cache.get('spotify:artist:a0').fresh, true);
});
test('malformed cache and unavailable storage cannot break the live fallback', () => {
    for (const value of [{version: 0, entries: []}, {version: 1, entries: [[artist, 1800000000000, true, [[null]]]]}])
        assert.equal(setup(value).cache.get(artist), null);
    const env = setup();
    const cache = env.api.create({getItem() { throw Error('unavailable'); }, setItem() { throw Error('full'); }});
    cache.put(artist, [track('safe')], true); assert.doesNotThrow(() => cache.flush());
    assert.equal(cache.get(artist).tracks[0].name, 'Song safe');
    assert.equal(setup().cache.get(artist), null, 'another account has a separate store');
});

// Exercise the production history loader against a controlled Spotify API.
function loader(env, fetchPage) {
    Object.assign(env.context, {window: {MonetPersonalCache: env.api, addEventListener() {}},
        nativeAPI: () => env.storage, nativePlatform: {getGraphQLLoader: () => fetchPage},
        find: () => ({getAttribute: () => artist}), renderPersonal() {}});
    const start = themeSource.indexOf('    const topQuery =');
    const end = themeSource.indexOf('    const element =', start);
    vm.runInContext(themeSource.slice(start, end) + '\nthis.subject = {loadPersonal, personalFor, ensurePersonalCache};', env.context);
    env.context.subject.ensurePersonalCache();
    return env.context.subject;
}
const response = tracks => ({data: {me: {profile: {topTracks: {
    __typename: 'TrackPageV2', totalCount: tracks.length, items: tracks.map(data => ({data}))
}}}}});
test('fresh persisted results and an empty cached ranking make zero history requests', async () => {
    for (const tracks of [[track('saved')], []]) {
        const saved = setup(); saved.cache.put(artist, tracks, true); saved.cache.flush();
        const env = setup(saved.saved()); let calls = 0;
        const subject = loader(env, () => { calls++; throw Error('must not fetch'); });
        assert.equal(subject.personalFor(artist).length, tracks.length);
        await subject.loadPersonal(artist); await subject.loadPersonal(artist);
        assert.equal(calls, 0);
    }
});
test('stale results are immediately playable while one shared background request refreshes them', async () => {
    const saved = setup(); saved.cache.put(artist, [track('old')], true); saved.cache.flush();
    const env = setup(saved.saved()); env.advance(env.api.freshFor + 1);
    let resolve, calls = 0;
    const subject = loader(env, () => { calls++; return new Promise(done => resolve = done); });
    const first = subject.loadPersonal(artist), second = subject.loadPersonal(artist);
    assert.equal(subject.personalFor(artist)[0].uri, 'spotify:track:old'); assert.equal(calls, 1);
    resolve(response([track('new')])); await Promise.all([first, second]);
    assert.equal(subject.personalFor(artist)[0].uri, 'spotify:track:new');
    for (const timer of [...env.timers.values()]) timer();
    assert.equal(setup(env.saved(), 1800000000000 + env.api.freshFor + 1).cache.get(artist).tracks[0].uri, 'spotify:track:new');
});
test('a refresh failure preserves saved playback choices', async () => {
    const saved = setup(); saved.cache.put(artist, [track('saved')], true); saved.cache.flush();
    const env = setup(saved.saved()); env.advance(env.api.freshFor + 1);
    const subject = loader(env, () => Promise.reject(Error('offline')));
    await subject.loadPersonal(artist);
    assert.equal(subject.personalFor(artist)[0].uri, 'spotify:track:saved');
});
test('the shared memory index preserves ranking, credits collaborators, and stops at ten', async () => {
    const env = setup(), collaborator = 'spotify:artist:collaborator'; let calls = 0;
    const tracks = Array.from({length: 15}, (_, i) => track('t' + i));
    tracks[0].artists.items.push({uri: collaborator});
    const subject = loader(env, () => { calls++; return Promise.resolve(response([tracks[0], ...tracks])); });
    await subject.loadPersonal(artist); await subject.loadPersonal(artist);
    assert.equal(calls, 1);
    assert.deepEqual(Array.from(subject.personalFor(artist), t => t.uri), tracks.slice(0, 10).map(t => t.uri));
    assert.equal(subject.personalFor(collaborator)[0].uri, tracks[0].uri);
    assert.equal(subject.personalFor(artist)[0].unused, undefined);
    for (const timer of [...env.timers.values()]) timer();
});
test('history loader retains a video image even when Spotify provides no 64px cover', async () => {
    const env = setup(), video = track('video');
    video.albumOfTrack.coverArt.sources = [{width: 640, url: 'https://i.scdn.co/image/video'}];
    const subject = loader(env, () => Promise.resolve(response([video])));
    await subject.loadPersonal(artist);
    assert.equal(env.api.artwork(subject.personalFor(artist)[0]).url, 'https://i.scdn.co/image/video');
    for (const timer of [...env.timers.values()]) timer();
    assert.equal(setup(env.saved()).cache.get(artist).tracks[0].albumOfTrack.coverArt.sources[0].url,
        'https://i.scdn.co/image/video');
});
test('old missing artwork is repaired once without refetching listening history', async () => {
    const saved = setup(), missing = track('missing'); missing.albumOfTrack.coverArt.sources = [];
    saved.cache.put(artist, [missing], true); saved.cache.flush();
    const env = setup(saved.saved()); let calls = 0, resolve;
    const subject = loader(env, (query, variables) => {
        assert.equal(query.name, 'getTrack');
        assert.equal(variables.uri, missing.uri); calls++;
        return new Promise(done => resolve = done);
    });
    const start = themeSource.indexOf('    const artworkQuery =');
    const end = themeSource.indexOf('    function renderPersonal()', start);
    vm.runInContext(themeSource.slice(start, end) + '\nthis.repair = repairPersonalArtwork;', env.context);
    const tracks = subject.personalFor(artist);
    env.context.repair(artist, tracks); env.context.repair(artist, tracks);
    await new Promise(setImmediate); assert.equal(calls, 1);
    resolve({data: {trackUnion: {albumOfTrack: {coverArt: {sources: [{width: 640, url: 'https://i.scdn.co/image/fixed'}]}}}}});
    await new Promise(setImmediate);
    env.context.repair(artist, tracks); await subject.loadPersonal(artist);
    assert.equal(calls, 1);
    for (const timer of [...env.timers.values()]) timer();
    assert.equal(setup(env.saved()).cache.get(artist).tracks[0].albumOfTrack.coverArt.sources[0].url,
        'https://i.scdn.co/image/fixed');
});
test('unavailable artwork does not repeatedly fetch or break cached playback', async () => {
    const saved = setup(), missing = track('missing'); missing.albumOfTrack.coverArt.sources = [];
    saved.cache.put(artist, [missing], true); saved.cache.flush();
    const env = setup(saved.saved()); let calls = 0;
    const subject = loader(env, () => { calls++; return Promise.reject(Error('offline')); });
    const start = themeSource.indexOf('    const artworkQuery =');
    const end = themeSource.indexOf('    function renderPersonal()', start);
    vm.runInContext(themeSource.slice(start, end) + '\nthis.repair = repairPersonalArtwork;', env.context);
    env.context.repair(artist, subject.personalFor(artist)); await new Promise(setImmediate);
    env.context.repair(artist, subject.personalFor(artist)); await new Promise(setImmediate);
    assert.equal(calls, 1);
    assert.equal(subject.personalFor(artist)[0].uri, missing.uri);
});
test('play counts are fetched once for already illustrated cached tracks', async () => {
    const saved = setup(); saved.cache.put(artist, [track('counted')], true); saved.cache.flush();
    const env = setup(saved.saved()); let calls = 0;
    const subject = loader(env, (query, variables) => {
        assert.equal(query.name, 'getTrack'); calls++;
        return Promise.resolve({data: {trackUnion: {...track('counted'), uri: variables.uri, playcount: '7654321'}}});
    });
    const start = themeSource.indexOf('    const artworkQuery =');
    const end = themeSource.indexOf('    function renderPersonal()', start);
    vm.runInContext(themeSource.slice(start, end) + '\nthis.repair = repairPersonalArtwork;', env.context);
    const tracks = subject.personalFor(artist), before = env.cache.get(artist).at;
    env.context.repair(artist, tracks); env.context.repair(artist, tracks); await new Promise(setImmediate);
    assert.equal(calls, 1); assert.equal(subject.personalFor(artist)[0].playcount, 7654321);
    assert.equal(env.cache.get(artist).at, before);
    env.context.repair(artist, tracks); await new Promise(setImmediate); assert.equal(calls, 1);
});
test('confirmed audio/video links combine at the first ranked position and survive restart', () => {
    const env = setup(), video = track('video', 'A song (Music Video)'), audio = track('audio', 'A song');
    env.cache.put(artist, [track('first'), video, track('middle'), audio], true);
    const before = env.cache.get(artist).at;
    env.cache.setVersion(video.uri, audio); env.cache.flush();
    const cached = env.cache.get(artist);
    assert.equal(cached.at, before);
    assert.deepEqual(Array.from(cached.tracks, t => t.uri), ['spotify:track:first', audio.uri, 'spotify:track:middle']);
    assert.equal(cached.tracks[1].name, 'A song');
    const restarted = setup(env.saved());
    assert.equal(restarted.cache.canonical(video).uri, audio.uri);
    restarted.cache.put(artist, [video, audio, track('another')], true);
    assert.deepEqual(Array.from(restarted.cache.get(artist).tracks, t => t.uri), [audio.uri, 'spotify:track:another']);
});
test('same titles with different durations, remixes and live versions remain distinct', () => {
    const env = setup(), tracks = [track('studio', 'Song'), track('other', 'Song'),
        track('remix', 'Song - Remix'), track('live', 'Song - Live')];
    tracks[1].duration.totalMilliseconds += 30000;
    env.cache.put(artist, tracks, true);
    assert.equal(env.cache.get(artist).tracks.length, 4);
    env.cache.setVersion(tracks[0].uri, null);
    env.cache.setVersion(tracks[0].uri, tracks[0]);
    assert.equal(env.cache.get(artist).tracks.length, 4);
});
test('a duplicate in a cached top ten triggers replenishment and does not extend ranking age', () => {
    const env = setup(), tracks = Array.from({length: 10}, (_, i) => track('t' + i));
    env.cache.put(artist, tracks, true); const at = env.cache.get(artist).at;
    env.cache.setVersion(tracks[8].uri, tracks[1]);
    assert.equal(env.cache.get(artist).tracks.length, 9);
    assert.equal(env.cache.get(artist).fresh, false);
    assert.equal(env.cache.get(artist).at, at);
});
test('history indexing fills ten unique songs using saved version links', async () => {
    const env = setup(), audio = track('audio'), video = track('video');
    env.cache.setVersion(video.uri, audio); env.cache.flush();
    const candidates = [video, audio, ...Array.from({length: 9}, (_, i) => track('t' + i))];
    const subject = loader(env, () => Promise.resolve(response(candidates)));
    await subject.loadPersonal(artist);
    const tracks = subject.personalFor(artist);
    assert.equal(tracks.length, 10);
    assert.equal(tracks[0].uri, audio.uri);
    assert.equal(new Set(Array.from(tracks, t => t.uri)).size, 10);
});
test('native association lookup merges differently named versions without an extra history request', async () => {
    const saved = setup(), audio = track('audio', 'Song (feat. Someone)'), video = track('video', 'Song');
    video.albumOfTrack.coverArt.sources = [{width: 640, url: 'https://i.scdn.co/image/ab6742d3video'}];
    saved.cache.put(artist, [audio, video], true); saved.cache.flush();
    const env = setup(saved.saved()); let calls = 0;
    const subject = loader(env, (query, variables) => {
        assert.equal(query.name, 'getTrack'); assert.equal(variables.uri, video.uri); calls++;
        return Promise.resolve({data: {trackUnion: {...video, mediaType: 'VIDEO',
            associationsV3: {audioAssociations: {items: [{trackAudio: {data: {__typename: 'Track', uri: audio.uri}}}]}}}}});
    });
    const start = themeSource.indexOf('    const artworkQuery =');
    const end = themeSource.indexOf('    function renderPersonal()', start);
    vm.runInContext(themeSource.slice(start, end) + '\nthis.repair = repairPersonalArtwork;', env.context);
    env.context.repair(artist, subject.personalFor(artist)); await new Promise(setImmediate);
    assert.equal(calls, 1);
    assert.deepEqual(Array.from(subject.personalFor(artist), t => t.uri), [audio.uri]);
    for (const timer of [...env.timers.values()]) timer();
    assert.equal(setup(env.saved()).cache.canonical(video).uri, audio.uri);
});

test('same recording across albums collapses, but extended/live/remix versions remain', () => {
    const env = setup();
    const album = track('album', "That's It"), single = track('single', 'That’s It');
    single.albumOfTrack.name = 'Single release'; single.duration.totalMilliseconds += 800;
    const extended = track('extended', "That's It - Extended"), live = track('live', "That's It (Live)");
    const longer = track('longer', "That's It"); longer.duration.totalMilliseconds += 40000;
    env.cache.put(artist, [album, single, extended, live, longer], true); env.cache.flush();
    assert.deepEqual(Array.from(setup(env.saved()).cache.get(artist).tracks, t => t.uri),
        [album, extended, live, longer].map(t => t.uri));
});
test('old cached duplicates are repaired without extending freshness', () => {
    const env = setup(); env.cache.put(artist, Array.from({length: 10}, (_, i) => track('t'+i)), true); env.cache.flush();
    const saved = env.saved(); saved.entries[0][3][1][1] = saved.entries[0][3][0][1];
    const repaired = setup(saved).cache.get(artist);
    assert.equal(repaired.tracks.length, 9); assert.equal(repaired.fresh, false);
    assert.equal(repaired.at, saved.entries[0][1]);
});
