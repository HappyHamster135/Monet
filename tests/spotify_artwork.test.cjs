const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {test} = require('node:test');
const source = fs.readFileSync(path.join(__dirname, '../linux/share/monet/spotify/theme.js'), 'utf8');
const code = source.slice(source.indexOf('    function artistLetterboxBounds('), source.indexOf('    let artistArtwork ='));
const context = vm.createContext({}); vm.runInContext(code, context);
function photo(top = 0, bottom = 0) {
    const width = 96, height = 256, data = new Uint8ClampedArray(width * height * 4);
    for (let y = 0; y < height; y++) for (let x = 0; x < width; x++) {
        const i = (y * width + x) * 4, black = y < top || y >= height - bottom;
        data[i] = data[i + 1] = data[i + 2] = black ? 0 : 150; data[i + 3] = 255;
    }
    return {data, width, height};
}
const bounds = p => context.artistLetterboxBounds(p.data, p.width, p.height);
test('paired black letterboxing is excluded with a one-sample inset', () => {
    const crop = bounds(photo(38, 38));
    assert.equal(crop.top, 39 / 256); assert.equal(crop.bottom, 39 / 256);
});
test('normal photographs retain their framing', () => { assert.equal(bounds(photo()), null); });
test('dark scenes and a single dark edge are not treated as letterboxing', () => {
    assert.equal(bounds(photo(256, 0)), null);
    assert.equal(bounds(photo(38, 0)), null);
    assert.equal(bounds(photo(38, 16)), null);
    assert.equal(bounds(photo(2, 2)), null);
    const p = photo(38, 38);
    for (let y = 0; y < 38; y++) p.data[(y * p.width + 42) * 4] = 20;
    assert.equal(bounds(p), null, 'visible detail in dark rows must be preserved');
});
test('transparent padding never qualifies as solid black borders', () => {
    const p = photo(38, 38);
    for (let y = 0; y < 38; y++) for (let x = 0; x < p.width; x++) p.data[(y * p.width + x) * 4 + 3] = 0;
    assert.equal(bounds(p), null);
});
test('crop analysis is cached and unavailable images fall back without throwing', async () => {
    let loads = 0;
    const ctx = vm.createContext({Image: class {async decode() {loads++; throw Error('Image unavailable');}}});
    vm.runInContext(code, ctx);
    const first = ctx.artistPhotoCrop('url("https://example.test/artist.jpg")');
    assert.equal(ctx.artistPhotoCrop('url("https://example.test/artist.jpg")'), first);
    assert.equal(await first, null); assert.equal(loads, 1);
    assert.equal(await ctx.artistPhotoCrop('none'), null);
});
const galleryCode = source.slice(source.indexOf('    function artistPhotoSources('), source.indexOf('    let artistArtwork ='));
const art = (photo, width, height) => ({photo, width, height, top: 0, bottom: 0});
test('page selection keeps portraits for About and distinct wider frames for releases', () => {
    const photos = [art('portrait', 600, 900), art('wide', 1600, 900), art('landscape', 1500, 1000), art('square', 800, 800), art('medium', 1200, 1000)];
    const pages = context.artistPhotoPages(photos);
    assert.equal(pages.about.photo, 'portrait'); assert.equal(pages.all.photo, 'wide');
    assert.equal(pages.album.photo, 'landscape'); assert.equal(pages.single.photo, 'medium');
    assert.equal(new Set(Object.values(pages).map(p => p.photo)).size, 5);
    assert.equal(context.artistPhotoPages([art('tiny', 160, 160)]).album, undefined);
    assert.equal(context.artistPhotoPages([photos[0]]).album.photo, 'portrait');
});
test('small photos retain their proportions and are never enlarged beyond 25 percent', () => {
    for (const width of [400, 900, 2000, 3600]) {
        const photo = art('portrait', 426, 640), frame = context.artistPhotoFrame(photo, width, 700, false);
        const [w, h] = frame.size.split(' ').map(parseFloat), [x, y] = frame.position.split(' ').map(parseFloat);
        assert(frame.side); assert(w <= 426 * 1.25); assert(h <= 640 * 1.25);
        assert(Math.abs(w / h - 426 / 640) < .001); assert(x >= 0); assert(y === 0);
        assert(Math.abs(x + w - width) < .01);
        assert.equal(frame.left, x); assert.equal(frame.fadeHeight, h);
        assert(frame.blend > x && frame.blend < x + w);
    }
});
test('large landscape photographs fill wide pages but extreme crops use side framing', () => {
    const frame = context.artistPhotoFrame(art('wide', 2000, 1200), 1600, 1000, false);
    assert.equal(frame.side, false);
    assert.equal(context.artistPhotoFrame(art('wide', 2000, 1200), 400, 1100, false).side, true);
});
test('candidate sources use the largest supplied variant, deduplicate and reject unsafe URLs', () => {
    const ctx = vm.createContext({URL}); vm.runInContext(galleryCode, ctx);
    const info = {visuals:{gallery:{items:[{sources:[{url:'https://example.test/tiny',width:160,height:160},
        {url:'https://example.test/photo',width:640,height:640}]}, {sources:[{url:'javascript:alert(1)'}]}]},
        avatarImage:{sources:[{url:'https://example.test/photo',width:640,height:640}]}}};
    assert.deepEqual(Array.from(ctx.artistPhotoSources(info)), ['url("https://example.test/photo")']);
});
