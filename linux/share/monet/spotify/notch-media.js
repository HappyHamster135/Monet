/* Notch data uses Spotify's player APIs, never DOM scraping or recommendations.
   One idle long-poll carries on-demand requests; no timers fetch music data. */
(() => {
    'use strict';
    const art = item => {
        const url = item?.images?.find(image => image.label === 'small')?.url || item?.images?.[0]?.url || item?.album?.images?.[0]?.url || '';
        return url.startsWith('spotify:image:') ? 'https://i.scdn.co/image/' + url.slice(14) : /^https:\/\//.test(url) ? url : '';
    };
    const queueItems = queue => Array.isArray(queue?.queued) && Array.isArray(queue?.nextUp)
        ? [...queue.queued, ...queue.nextUp].slice(0, 20) : null;
    async function snapshot(adapter, request, signal) {
        const player = adapter.player(), state = player?.getState(), item = state?.item;
        if (!item?.uri || item.uri !== request.uri) return {status: 'stale'};
        let result = {uri: item.uri, status: 'ok'};
        if (request.detail === 'queue') {
            const queue = await player.getQueue(), items = queueItems(queue);
            if (!items || queue.current?.uri !== item.uri) return {status: 'unavailable'};
            result.queue = items.map((entry, index) => ({id: entry.uid || entry.uri + ':' + index,
                title: entry.name || '', artist: (entry.artists || []).map(a => a.name).join(', '), art: art(entry),
                kind: entry.mediaType === 'video' ? 'video' : entry.type === 'episode' ? 'episode' : 'song'}));
        } else {
            const lyrics = await adapter.lyrics(item, signal);
            result.lyrics = {timed: lyrics.timed ? lyrics.lines.map(line => ({at: line.start, text: line.text})) : [],
                text: lyrics.timed ? '' : lyrics.lines.map(line => line.text).join('\n'), provider: lyrics.provider || 'Spotify'};
        }
        // A remote Connect device or next-track action can change playback mid-request.
        return player.getState()?.item?.uri === item.uri && !signal?.aborted ? result : {status: 'stale'};
    }
    function create(adapter, native) {
        if (!/^http:\/\/127\.0\.0\.1:\d+\/media$/.test(native?.media) || typeof native?.token !== 'string') return null;
        let stopped = false, player = null, off = [], uri = '', changedTimer = 0, changedKind = '', retry = 0;
        const controller = new AbortController();
        const post = async (path, data, signal = controller.signal) => {
            const response = await fetch(native.media + path, {method: 'POST', signal,
                headers: {Authorization: 'Bearer ' + native.token, 'Content-Type': 'application/json'}, body: JSON.stringify(data)});
            if (!response.ok) throw Error('Notch connection unavailable');
            return response.status === 204 ? null : response.json();
        };
        function notify(kind) {
            if (stopped) return;
            if (kind === 'track' || !changedKind) changedKind = kind;
            clearTimeout(changedTimer);
            changedTimer = setTimeout(() => { const kind = changedKind; changedKind = '';
                post('/changed', {kind, uri: player?.getState()?.item?.uri || ''}).catch(() => {}); }, 120);
        }
        function sync() {
            const next = adapter.player();
            if (!next || next === player) return;
            off.forEach(fn => fn?.()); off = []; player = next;
            const update = () => { const current = player.getState()?.item?.uri || '';
                if (current !== uri) { uri = current; notify('track'); } };
            off.push(player.getEvents().addListener('update', update));
            off.push(player.getEvents().addListener('queue_update', () => notify('queue')));
            update();
        }
        async function loop() {
            if (stopped) return;
            try {
                const request = await post('/commands', {});
                if (request?.id) {
                    sync();
                    const timeout = new AbortController(), abort = () => timeout.abort();
                    const timer = setTimeout(abort, 4000); controller.signal.addEventListener('abort', abort, {once: true});
                    let result;
                    try { result = await snapshot(adapter, request, timeout.signal); }
                    catch { result = {status: 'unavailable'}; }
                    finally { clearTimeout(timer); controller.signal.removeEventListener('abort', abort); }
                    await post('/reply', {id: request.id, result});
                }
                if (!stopped) loop();
            } catch { if (!stopped) retry = setTimeout(loop, 5000); }
        }
        function stop() {
            stopped = true; controller.abort(); off.forEach(fn => fn?.()); off = [];
            clearTimeout(changedTimer); clearTimeout(retry);
        }
        sync(); loop();
        window.addEventListener('pagehide', stop, {once: true});
        return {sync, stop};
    }
    window.MonetNotchMedia = {create, snapshot, queueItems};
})();
