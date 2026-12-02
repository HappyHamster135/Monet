/* Small, account-scoped metadata cache. Audio and image bytes stay with Spotify. */
(() => {
    const key = 'monet.personal-tracks.v1';
    const freshFor = 6 * 60 * 60 * 1000, retainFor = 30 * 24 * 60 * 60 * 1000;
    const maxArtists = 40, maxBytes = 256 * 1024;
    const artistURI = /^spotify:artist:[a-zA-Z0-9]+$/, trackURI = /^spotify:track:[a-zA-Z0-9]+$/;
    const imageURL = /^(https:\/\/i\.scdn\.co\/image\/[a-zA-Z0-9]+|spotify:image:[a-zA-Z0-9]+)$/;
    const title = value => typeof value === 'string' ? value.slice(0, 512) : '';
    function playCount(track) {
        const value = track?.playcount;
        if (typeof value !== 'number' && !(typeof value === 'string' && /^\d{1,15}$/.test(value))) return null;
        const count = Number(value);
        return Number.isSafeInteger(count) && count >= 0 ? count : null;
    }
    function artwork(track) {
        const sources = track?.albumOfTrack?.coverArt?.sources;
        if (!Array.isArray(sources)) return null;
        // Video tracks often have only 640/1280px thumbnails. Prefer a small
        // usable image, without requiring the 64px size of ordinary albums.
        const score = source => Number.isFinite(source.width) && source.width > 0
            ? source.width >= 64 ? source.width : 100000 - source.width : 200000;
        return sources.filter(source => typeof source?.url === 'string'
            && source.url.length <= 256 && imageURL.test(source.url))
            .reduce((best, source) => !best || score(source) < score(best) ? source : best, null);
    }
    function pack(track) {
        if (!trackURI.test(track?.uri) || !title(track.name)) return null;
        const image = artwork(track)?.url;
        return [track.uri, title(track.name), title(track.albumOfTrack?.name),
            Math.max(0, Math.min(Number(track.duration?.totalMilliseconds) || 0, 24 * 60 * 60 * 1000)),
            imageURL.test(image || '') && image.length <= 256 ? image : '', playCount(track)];
    }
    function unpack(row) {
        if (!Array.isArray(row) || ![5, 6].includes(row.length) || !trackURI.test(row[0])
            || typeof row[1] !== 'string' || !row[1] || row[1].length > 512
            || typeof row[2] !== 'string' || row[2].length > 512
            || !Number.isFinite(row[3]) || row[3] < 0 || row[3] > 86400000
            || typeof row[4] !== 'string' || row[4].length > 256 || row[4] && !imageURL.test(row[4])
            || row.length === 6 && row[5] !== null && playCount({playcount: row[5]}) === null) return null;
        return {uri: row[0], name: row[1], duration: {totalMilliseconds: row[3]}, playcount: row[5] ?? null,
            albumOfTrack: {name: row[2], coverArt: {sources: row[4] ? [{width: 64, url: row[4]}] : []}}};
    }
    // Compare within one artist's ranking. Album/reissue names do not identify a
    // recording; version labels do. Never strip extended, remix, live or edit.
    const recordingTitle = value => String(value || '').normalize('NFKC').toLocaleLowerCase('en')
        .replace(/[’‘]/g, "'").replace(/\s*\((?:official )?(?:music )?video\)\s*/g, ' ')
        .replace(/\s+/g, ' ').trim();
    function sameRecording(a, b) {
        if (a.uri === b.uri) return true;
        const title = recordingTitle(a.name);
        const duration = Number(a.duration?.totalMilliseconds), other = Number(b.duration?.totalMilliseconds);
        return !!title && title === recordingTitle(b.name) && duration > 0 && other > 0
            && Math.abs(duration - other) <= 2000;
    }
    function create(storage, clock = Date.now) {
        const entries = new Map(), versions = new Map();
        let timer = 0, dirty = false;
        const validTime = at => Number.isFinite(at) && at <= clock() + 60000 && clock() - at < retainFor;
        try {
            const saved = storage.getItem(key);
            if (saved?.version === 1 && Array.isArray(saved.entries) && saved.entries.length <= maxArtists) {
                if (Array.isArray(saved.versions) && saved.versions.length <= 128) for (const row of saved.versions) {
                    if (!Array.isArray(row) || row.length !== 3 || !trackURI.test(row[0]) || !validTime(row[1])) continue;
                    const audio = unpack(row[2]);
                    if (audio && audio.uri !== row[0]) versions.set(row[0], {at: row[1], audio});
                }
                for (const entry of saved.entries) {
                    if (!Array.isArray(entry) || entry.length !== 4) continue;
                    const [uri, at, complete, rows] = entry;
                    if (!artistURI.test(uri) || !validTime(at) || typeof complete !== 'boolean'
                        || !Array.isArray(rows) || rows.length > 10) continue;
                    const tracks = rows.map(unpack);
                    if (tracks.some(track => !track)) continue;
                    entries.set(uri, {at, complete, tracks});
                }
            }
        } catch { /* A cache must never prevent loading real listening history. */ }
        function canonical(track) {
            const version = versions.get(track.uri);
            return version && validTime(version.at) ? version.audio : track;
        }
        function combine(tracks) {
            const unique = [];
            for (const track of tracks.map(canonical)) {
                if (!unique.some(previous => sameRecording(previous, track))) unique.push(track);
            }
            return unique;
        }
        function findTrack(uri) {
            for (const entry of entries.values()) {
                const track = entry.tracks.find(track => track.uri === uri);
                if (track) return track;
            }
            return null;
        }
        function setVersion(videoUri, audio) {
            const compact = unpack(pack(audio));
            if (!trackURI.test(videoUri) || !compact || compact.uri === videoUri) return;
            versions.delete(videoUri); versions.set(videoUri, {at: clock(), audio: compact});
            while (versions.size > 128) versions.delete(versions.keys().next().value);
            for (const entry of entries.values()) {
                const count = entry.tracks.length;
                entry.tracks = combine(entry.tracks);
                // A former top ten with a duplicate needs another candidate.
                // Short complete lists already represented all known history.
                if (count === 10 && entry.tracks.length < 10) entry.complete = false;
            }
            changed();
        }
        function get(uri) {
            const entry = entries.get(uri);
            if (!entry || !validTime(entry.at)) { entries.delete(uri); return null; }
            const unique = combine(entry.tracks);
            if (unique.length !== entry.tracks.length) {
                if (entry.tracks.length === 10) entry.complete = false;
                entry.tracks = unique;
                changed();
            }
            entries.delete(uri); entries.set(uri, entry);
            return {...entry, fresh: entry.complete && clock() - entry.at < freshFor};
        }
        function flush() {
            clearTimeout(timer); timer = 0;
            if (!dirty) return;
            const saved = {version: 1, entries: [...entries].map(([uri, entry]) =>
                [uri, entry.at, entry.complete, entry.tracks.map(pack)]),
                versions: [...versions].map(([uri, version]) => [uri, version.at, pack(version.audio)])};
            while ((saved.entries.length || saved.versions.length)
                && new TextEncoder().encode(JSON.stringify(saved)).length > maxBytes) {
                if (saved.entries.length > 1 || !saved.versions.length) entries.delete(saved.entries.shift()[0]);
                else versions.delete(saved.versions.shift()[0]);
            }
            try { storage.setItem(key, saved); dirty = false; } catch { /* Keep in-memory results if storage is full. */ }
        }
        function changed() {
            dirty = true;
            if (!timer) timer = setTimeout(flush, 1000);
        }
        function setArtwork(uri, source) {
            const image = artwork({albumOfTrack: {coverArt: {sources: [source]}}});
            if (!trackURI.test(uri) || !image) return;
            let updated = false;
            for (const entry of entries.values()) for (const track of entry.tracks) {
                if (track.uri !== uri || artwork(track)) continue;
                track.albumOfTrack.coverArt.sources = [{width: image.width, url: image.url}];
                updated = true;
            }
            // Repair old missing-art entries without refreshing their ranking
            // timestamp, changing order, or fetching listening history again.
            if (updated) changed();
        }
        function setPlayCount(uri, count) {
            count = playCount({playcount: count});
            if (!trackURI.test(uri) || count === null) return;
            let updated = false;
            for (const track of [...entries.values()].flatMap(entry => entry.tracks)
                .concat([...versions.values()].map(version => version.audio))) {
                if (track.uri === uri && track.playcount !== count) { track.playcount = count; updated = true; }
            }
            // Metadata repair must not make an old listening ranking fresh.
            if (updated) changed();
        }
        function put(uri, tracks, complete, at = clock()) {
            if (!artistURI.test(uri) || !validTime(at)) return;
            const compact = combine(tracks).slice(0, 10).map(pack).filter(Boolean).map(unpack);
            const old = entries.get(uri);
            // Keep the previous complete result visible during a partial refresh.
            if (!complete && (!compact.length || old && old.tracks.length >= compact.length)) return;
            if (old && old.at === at && old.complete === complete
                && JSON.stringify(old.tracks) === JSON.stringify(compact)) return;
            entries.delete(uri); entries.set(uri, {at, complete, tracks: compact});
            while (entries.size > maxArtists) entries.delete(entries.keys().next().value);
            changed();
        }
        function seed(rankedArtists, at) {
            // Reuse an already completed scan, without fetching extra data or
            // evicting artists the user has explicitly viewed.
            for (const [uri, tracks] of rankedArtists) {
                if (entries.size >= maxArtists) break;
                if (!entries.has(uri)) put(uri, tracks, true, at);
            }
        }
        return {get, put, seed, flush, setArtwork, setPlayCount, canonical, combine, findTrack, setVersion};
    }
    globalThis.MonetPersonalCache = {create, artwork, playCount, sameRecording, key, freshFor, maxArtists, maxBytes};
})();
