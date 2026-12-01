const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync(require('node:path').join(__dirname, '../linux/share/monet/spotify/theme.js'), 'utf8');
const code = source.slice(source.indexOf('    function attachFreshShuffle()'), source.indexOf('    let videoVolumeAttached'));
test('native playlist shuffle gets fresh sessions; explicit track and other actions stay exact', () => {
    let action, cleanup, serial = 0;
    const events = {addListener: (name, fn) => action=fn, removeListener: (name, fn) => {assert.equal(fn,action);action=null;}};
    const ctx = vm.createContext({nativeAPI:()=>({getEvents:()=>events}), crypto:{randomUUID:()=>`random-${++serial}`},window:{addEventListener:(name,fn)=>cleanup=fn}});
    vm.runInContext(code+';attachFreshShuffle()',ctx);
    const play = options => ({data:{action:'play',context:{uri:'spotify:playlist:abc123'},options}});
    const first=play({shuffle:true}), next=play({shuffle:true});action(first);action(next);
    assert.notEqual(first.data.options.sessionId,next.data.options.sessionId);
    for (const e of [play({shuffle:false}), play({shuffle:true,skipTo:{trackIndex:0}}),
        {data:{action:'resume',options:{shuffle:true}}},
        {data:{action:'play',context:{uri:'spotify:album:abc123'},options:{shuffle:true}}}]) {
        action(e);assert.equal(e.data.options.sessionId,undefined);
    }
    cleanup();assert.equal(action,null);
});
