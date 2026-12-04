const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {test} = require('node:test');
const source = fs.readFileSync(path.join(__dirname, '../linux/share/monet/spotify/theme.js'), 'utf8');
const code = 'const artistDetails = new Map();' + source.slice(source.indexOf('    function artistInfo('), source.indexOf('    function syncArtistAbout('));

test('Overview warm-up and About share one pending request and cache its result', async () => {
    let calls = 0, finish;
    const ctx = vm.createContext({nativePlatform: {getGraphQLLoader: () => () => {
        calls++; return new Promise(resolve => {finish = resolve;});
    }}});
    vm.runInContext(code, ctx);
    const warm = ctx.artistInfo('spotify:artist:first');
    assert.equal(warm, ctx.artistInfo('spotify:artist:first'));
    await Promise.resolve();
    const artist = {profile: {name: 'First artist'}};
    finish({data: {artistUnion: artist}});
    assert.equal(await warm, artist);
    assert.equal(await ctx.artistInfo('spotify:artist:first'), artist);
    assert.equal(calls, 1);
});

for (const failure of ['throw', 'reject', 'empty']) test('failed ' + failure + ' warm-up can retry on About', async () => {
    let calls = 0;
    const artist = {profile: {name: 'Recovered artist'}};
    const ctx = vm.createContext({nativePlatform: {getGraphQLLoader: () => () => {
        if (++calls > 1) return Promise.resolve({data: {artistUnion: artist}});
        if (failure === 'throw') throw Error('Not ready');
        if (failure === 'reject') return Promise.reject(Error('Offline'));
        return Promise.resolve({data: {artistUnion: null}});
    }}});
    vm.runInContext(code, ctx);
    assert.equal(await ctx.artistInfo('spotify:artist:first'), null);
    assert.equal(await ctx.artistInfo('spotify:artist:first'), artist);
    assert.equal(calls, 2);
});
