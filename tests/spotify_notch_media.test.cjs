const test = require('node:test'), assert = require('node:assert/strict');
const vm = require('node:vm'), fs = require('node:fs'), path = require('node:path');
const sandbox = {window: {}};
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../linux/share/monet/spotify/notch-media.js'), 'utf8'), sandbox);
const {snapshot, queueItems} = sandbox.window.MonetNotchMedia;
const item = (id, name = id) => ({uri: 'spotify:track:' + id, uid: id, name, artists: [{name:'Artist'}], images:[{url:'spotify:image:abc'}]});
const adapter = (queue, state = {item:item('current')}) => ({player:()=>({getState:()=>state,getQueue:async()=>queue}),
    lyrics:async()=>({timed:true,lines:[{start:1000,text:'Synthetic line'}],provider:'Test'})});
test('manual queue stays before context and artwork becomes a portable URL',async()=>{
    const a=adapter({current:item('current'),queued:[item('manual')],nextUp:[item('next')]});
    const value=await snapshot(a,{uri:'spotify:track:current',detail:'queue'});
    assert.equal(value.queue[0].id,'manual');assert.equal(value.queue[1].title,'next');assert.equal(value.queue[0].art,'https://i.scdn.co/image/abc');
});
test('queues are bounded, real empty queues remain empty, unknown is unavailable',async()=>{
    assert.equal(queueItems({queued:[],nextUp:Array.from({length:80},(_,i)=>item(''+i))}).length,20);
    assert.equal((await snapshot(adapter({current:item('current'),queued:[],nextUp:[]}),{uri:'spotify:track:current',detail:'queue'})).queue.length,0);
    assert.equal((await snapshot(adapter({}),{uri:'spotify:track:current',detail:'queue'})).status,'unavailable');
});
test('track changes and a stale queue never leak data for another song',async()=>{
    const a=adapter({current:item('old'),queued:[],nextUp:[]});
    assert.equal((await snapshot(a,{uri:'spotify:track:other',detail:'lyrics'})).status,'stale');
    assert.equal((await snapshot(a,{uri:'spotify:track:current',detail:'queue'})).status,'unavailable');
    const state={item:item('current')}, b=adapter({},state);
    b.lyrics=async()=>{state.item=item('new');return {timed:false,lines:[]}};
    assert.equal((await snapshot(b,{uri:'spotify:track:current',detail:'lyrics'})).status,'stale');
});
test('lyrics are normalized for the notch without a lyrics popup',async()=>{
    const value=await snapshot(adapter({}),{uri:'spotify:track:current',detail:'lyrics'});
    assert.equal(value.lyrics.timed[0].at,1000);assert.equal(value.lyrics.provider,'Test');
});
