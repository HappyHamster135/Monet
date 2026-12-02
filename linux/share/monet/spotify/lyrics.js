/* Monet lyrics. Spotify supplies lyrics and playback; public Genius annotations
   are fetched separately. No Spotify credentials leave its request builder;
   lyrics and annotations are never persisted locally. */
(() => {
    'use strict';
    const PREFS = 'monet.spotify.lyrics.v1';
    const clamp = (n, low, high) => Math.max(low, Math.min(high, n));
    const el = (tag, cls, text) => {
        const node = document.createElement(tag);
        if (cls) node.className = cls;
        if (text !== undefined) node.textContent = text;
        return node;
    };
    const paths = {
        close: 'm6 6 12 12M6 18 18 6',
        expand: 'M14 3h7v7M21 3l-8 8M10 21H3v-7M3 21l8-8',
        collapse: 'M9 3v6H3m18 6h-6v6M9 9 3 3m12 12 6 6',
        clock: 'M12 8v5l3 2M8 3h8M12 3v2M6 6l-2-2M20 4l-2 2M12 5a8 8 0 1 0 0 16 8 8 0 0 0 0-16Z',
        translate: 'M3 5h12M9 3v2M12 5c0 7-4 10-9 12M5 9c2 4 5 6 9 8M14 21l4-10 4 10M16 17h4',
        notes: 'M5 3h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2h-6l-5 4v-4H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2ZM7 8h10M7 12h7',
        share: 'M12 16V3M7 8l5-5 5 5M5 13H3v8h18v-8h-2',
        play: 'm9 5 11 7-11 7Z', pause: 'M9 5v14M16 5v14',
        lyrics: 'M5 4h14M5 9h14M5 14h10M5 19h6'
    };
    function icon(name) {
        const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
        svg.setAttribute('viewBox', '0 0 24 24'); svg.setAttribute('aria-hidden', 'true');
        const path = document.createElementNS(svg.namespaceURI, 'path');
        path.setAttribute('d', paths[name] || paths.lyrics); svg.append(path); return svg;
    }
    function button(label, graphic, action, compact = false) {
        const node = el('button', 'monet-lyrics-button' + (compact ? ' icon-only' : ''));
        node.type = 'button'; node.title = label; node.setAttribute('aria-label', label);
        if (graphic) node.append(icon(graphic));
        if (!compact) node.append(el('span', '', label));
        node.onclick = action; return node;
    }
    function preferences(value) {
        const p = value?.popupPosition, s = value?.popupSize;
        return {sync: value?.sync !== false, size: clamp(Number(value?.size) || 28, 18, 42),
            breakdowns: value?.breakdowns === true, translation: value?.translation === true,
            language: typeof value?.language === 'string' ? value.language.slice(0, 24) : 'original',
            popupPosition: Number.isFinite(p?.x) && Number.isFinite(p?.y)
                ? {x: clamp(p.x, 0, 1), y: clamp(p.y, 0, 1)} : null,
            popupSize: Number.isFinite(s?.width) && Number.isFinite(s?.height)
                ? {width: clamp(s.width, 360, 2400), height: clamp(s.height, 360, 2400)} : null};
    }
    function popupLimits(width, height, viewportWidth, bottom) {
        return {left: 12, top: 12, right: Math.max(12, viewportWidth - width - 12),
            bottom: Math.max(12, bottom - height)};
    }
    function fitPopupSize(size, width, height) {
        return {width: clamp(size?.width || 440, Math.min(360, width), width),
            height: clamp(size?.height || 560, Math.min(360, height), height)};
    }
    function resizePopup(rect, edge, dx, dy, bounds) {
        const minWidth = Math.min(360, bounds.right - bounds.left), minHeight = Math.min(360, bounds.bottom - bounds.top);
        let left = rect.x, top = rect.y, right = rect.x + rect.width, bottom = rect.y + rect.height;
        if (edge.includes('w')) left = clamp(left + dx, bounds.left, right - minWidth);
        if (edge.includes('e')) right = clamp(right + dx, left + minWidth, bounds.right);
        if (edge.includes('n')) top = clamp(top + dy, bounds.top, bottom - minHeight);
        if (edge.includes('s')) bottom = clamp(bottom + dy, top + minHeight, bounds.bottom);
        return {x: left, y: top, width: right - left, height: bottom - top};
    }
    function normalize(body) {
        const raw = body?.lyrics;
        if (!Array.isArray(raw?.lines) || !raw.lines.length) return {lines: [], timed: false, translations: []};
        const timed = raw.syncType !== 'UNSYNCED' && raw.lines.some(line => Number(line.startTimeMs) > 0);
        const lines = raw.lines.map(line => ({text: String(line.words || ''),
            start: timed && Number.isFinite(Number(line.startTimeMs)) ? Math.max(0, Number(line.startTimeMs)) : null}));
        // Never invent alignment: a translation must have one entry per source
        // line, or explicit timestamps that match the source line timestamps.
        const translations = (Array.isArray(raw.alternatives) ? raw.alternatives : []).flatMap(alt => {
            if (!alt?.language || !Array.isArray(alt.lines)) return [];
            let translated = alt.lines.map(line => typeof line === 'string' ? line : line?.words || '');
            const timestamped = alt.lines.every(line => typeof line === 'object' && line?.startTimeMs != null);
            if (timestamped) {
                if (!timed) return [];
                const times = new Map(alt.lines.map(line => [Number(line.startTimeMs), line.words || '']));
                translated = lines.map(line => times.get(line.start) || '');
            } else if (alt.lines.length !== lines.length) return [];
            return translated.some(Boolean) ? [{language: String(alt.language), lines: translated}] : [];
        });
        const ordered = lines.every((line, i) => line.start !== null && (!i || line.start >= lines[i - 1].start));
        return {lines, timed: timed && ordered, translations, language: raw.language || '',
            rtl: !!raw.isRtlLanguage, provider: raw.providerDisplayName || raw.provider || 'Spotify'};
    }
    function activeIndex(lines, position) {
        let low = 0, high = lines.length;
        while (low < high) { const mid = (low + high) >>> 1; if (lines[mid].start <= position) low = mid + 1; else high = mid; }
        return low - 1;
    }
    function position(state, now = Date.now()) {
        const elapsed = !state?.isPaused && !state?.isBuffering ? Math.max(0, now - (state?.timestamp || now)) * (state?.speed || 1) : 0;
        return clamp((Number(state?.positionAsOfTimestamp) || 0) + elapsed, 0, Number(state?.duration) || Infinity);
    }
    const time = ms => Math.floor(ms / 60000) + ':' + String(Math.floor(ms / 1000) % 60).padStart(2, '0');
    const languageName = code => {
        try { return new Intl.DisplayNames([navigator.language], {type: 'language'}).of(code) || code; }
        catch { return code; }
    };

    const lyricKey = text => String(text || '').normalize('NFKD').toLowerCase()
        .replace(/\p{M}/gu, '').replace(/['’ʼ]/g, '').replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
    function matchingReferents(data, text, before = '', after = '') {
        const line = lyricKey(text), context = [lyricKey(before), lyricKey(after)].filter(s => s.split(' ').length >= 3);
        if (!line) return [];
        return (data?.referents || []).map(ref => {
            const fragment = lyricKey(ref.fragment), whole = ' ' + fragment + ' ';
            let score = fragment === line ? 100 : String(ref.fragment || '').split('\n').some(part => lyricKey(part) === line) ? 90
                : line.split(' ').length >= 3 && whole.includes(' ' + line + ' ') ? 70
                : fragment.split(' ').length >= 3 && (' ' + line + ' ').includes(whole) ? 60 : 0;
            if (score) score += context.filter(part => whole.includes(' ' + part + ' ')).length * 5;
            return {ref, score};
        }).filter(item => item.score > 0).sort((a, b) => b.score - a.score).slice(0, 3).map(item => item.ref);
    }
    const geniusUrl = value => {
        try { const url = new URL(value); return url.protocol === 'https:' && ['genius.com', 'www.genius.com'].includes(url.hostname)
            && !url.username && !url.password && (!url.port || url.port === '443') ? url.href : ''; } catch { return ''; }
    };

    function create(adapter) {
        let prefs; try { prefs = preferences(JSON.parse(localStorage.getItem(PREFS))); } catch { prefs = preferences(); }
        const views = new Set(), cache = new Map();
        let player, unsubscribe, timer = 0, popup = null, full = null, current = null, model = null;
        let generation = 0, controller = null, state = null, itemKey = null, error = false, lastRoute = '', returnRoute = '/';
        let layoutFrame = 0, resizeObserver = null, originalButton = null;
        let fullRoute = '', closedView = null;
        const routeKey = () => {
            const location = adapter.history()?.location;
            return (location?.pathname || '/') + (location?.search || '') + (location?.hash || '');
        };
        let pendingSeek = null, seekTimeout = 0;
        const annotationCache = new Map();
        let annotationRequest = null, nativeConfig = null, breakdownIndex = null;
        const stopAnnotations = () => { annotationRequest?.controller.abort(); annotationRequest = null; };
        async function requestAnnotations(item, signal) {
            if (adapter.annotations) return adapter.annotations(item, signal);
            if (!nativeConfig) nativeConfig = fetch('/monet-native.json', {cache: 'no-store', signal})
                .then(r => { if (!r.ok) throw Error('bridge'); return r.json(); })
                .catch(error => { nativeConfig = null; throw error; });
            const config = await nativeConfig;
            if (!/^http:\/\/127\.0\.0\.1:\d+\/genius$/.test(config?.genius) || typeof config.token !== 'string') throw Error('bridge');
            const response = await fetch(config.genius, {method: 'POST', signal, credentials: 'omit',
                headers: {Authorization: 'Bearer ' + config.token, 'Content-Type': 'application/json'},
                body: JSON.stringify({title: String(item.name || '').slice(0, 300),
                    artists: (item.artists || []).slice(0, 8).map(artist => String(artist.name || '').slice(0, 160))})});
            if (!response.ok) throw Error('Genius unavailable');
            return response.json();
        }
        function annotations(item, retry = false) {
            const cached = annotationCache.get(item.uri);
            if (!retry && cached && Date.now() - cached.at < 900000) return Promise.resolve(cached.data);
            if (annotationRequest?.uri === item.uri) return annotationRequest.promise;
            stopAnnotations();
            const request = {uri: item.uri, controller: new AbortController()};
            const timeout = setTimeout(() => request.controller.abort(), 25000);
            request.promise = requestAnnotations(item, request.controller.signal).then(data => {
                if (!['ok', 'unmatched'].includes(data?.status) || !Array.isArray(data.referents)) throw Error('Genius response');
                if (request.controller.signal.aborted) throw Error('cancelled');
                annotationCache.set(item.uri, {data, at: Date.now()});
                if (annotationCache.size > 24) annotationCache.delete(annotationCache.keys().next().value);
                return data;
            }).finally(() => { clearTimeout(timeout); if (annotationRequest === request) annotationRequest = null; });
            annotationRequest = request;
            return request.promise;
        }
        function indexedBreakdowns(data) {
            if (!model || !data) return [];
            if (breakdownIndex?.model === model && breakdownIndex.data === data) return breakdownIndex.lines;
            // Match once per song/data response, never in the playback timer.
            const lines = model.lines.map((line, index) => {
                const seen = new Set();
                return matchingReferents(data, line.text, model.lines[index - 1]?.text, model.lines[index + 1]?.text)
                    .flatMap(ref => ref.annotations || []).filter(note => {
                        if (!note.text || !geniusUrl(note.url) || seen.has(note.id)) return false;
                        seen.add(note.id); return true;
                    }).slice(0, 3);
            });
            breakdownIndex = {model, data, lines};
            return lines;
        }
        function markBreakdowns(view) {
            const enabled = !!view.breakdownsEnabled, lines = indexedBreakdowns(view.annotationData);
            view.root.dataset.breakdowns = String(enabled); view.geniusHint.hidden = !enabled || view.tab !== 'lyrics';
            let count = 0;
            view.rows.forEach((row, index) => {
                const available = !!lines[index]?.length, content = row.querySelector('.monet-lyric-text');
                if (available) count++;
                row.classList.toggle('has-breakdown', available);
                if (enabled && view.annotationData) {
                    const description = available ? 'Genius breakdown available' : 'No Genius breakdown for this line';
                    content.title = description; content.setAttribute('aria-description', description);
                } else {
                    content.title = 'Read the Genius breakdown'; content.removeAttribute('aria-description');
                }
            });
            view.geniusHintLabel.textContent = view.annotationData
                ? count ? 'Marked lines have Genius breakdowns' : 'No annotated lines found on Genius'
                : view.annotationFailed ? 'Couldn’t check Genius. Try again in Notes.'
                : model ? model.lines.length ? 'Finding annotated lines…' : 'No lyrics available to annotate'
                : current ? 'Waiting for lyrics…' : 'Play a song to see annotated lines';
        }
        function currentNoteLine(view) {
            if (!model?.lines.length) return -1;
            if (view.noteAnchor >= 0 && model.lines[view.noteAnchor]) return view.noteAnchor;
            if (model.timed) return Math.max(0, activeIndex(model.lines, pendingSeek?.target ?? position(player?.getState())));
            // Static lyrics have no playback position; use the first visible line.
            const visible = view.rows.findIndex(row => view.list.offsetTop + row.offsetTop + row.offsetHeight > view.scroller.scrollTop);
            return Math.max(0, visible);
        }
        function closeNotes(view, disable = false) {
            view.notes.hidden = true;
            if (disable || view.pendingNotes) view.breakdownsEnabled = false;
            view.pendingNotes = false;
            if (!view.breakdownsEnabled && prefs.breakdowns) { prefs.breakdowns = false; save(); }
            view.noteButton.setAttribute('aria-pressed', String(!!view.breakdownsEnabled));
            view.rows[view.selected]?.classList.remove('is-selected');
            markBreakdowns(view);
        }
        function followNotes(view) {
            if (!view.breakdownsEnabled || view.notes.hidden || view.noteAnchor >= 0 || !model?.timed || view.tab !== 'lyrics') return;
            const index = currentNoteLine(view);
            if (index !== view.selected) showNotes(view, index);
        }
        function resumeFollowing(view) {
            view.noteAnchor = -1; view.follow = prefs.sync;
            highlight(view, true);
            if (view.breakdownsEnabled && !view.notes.hidden) showNotes(view, currentNoteLine(view));
            update();
        }
        function viewSettings(view) {
            return view ? {uri: current?.uri, follow: view.follow, noteAnchor: view.noteAnchor,
                breakdownsEnabled: view.breakdownsEnabled, notesHidden: view.notes.hidden,
                annotationData: view.annotationData, annotationFailed: view.annotationFailed,
                translationHidden: view.translation.hidden} : null;
        }
        const clearSeek = () => { pendingSeek = null; clearTimeout(seekTimeout); seekTimeout = 0; };
        const save = () => { try { localStorage.setItem(PREFS, JSON.stringify(prefs)); } catch {} };
        const playingItem = () => player?.getState()?.item;
        function link(uri, label) {
            const anchor = el('a', '', label);
            if (/^spotify:(artist|album|track|playlist):[a-zA-Z0-9]+$/.test(uri || '')) {
                anchor.href = '/' + uri.split(':').slice(1).join('/');
                anchor.onclick = event => {
                    if (event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
                    event.preventDefault(); adapter.history()?.push(anchor.getAttribute('href'));
                };
            }
            return anchor;
        }
        function artwork(item) {
            const source = item?.images?.find(image => image.label === 'large') || item?.images?.[0] || item?.album?.images?.[0];
            if (!/^(spotify:image:[a-zA-Z0-9]+|https:\/\/i\.scdn\.co\/image\/[a-zA-Z0-9]+)$/.test(source?.url || '')) return el('div', 'monet-lyrics-art-placeholder', '♪');
            const image = el('img', 'monet-lyrics-art'); image.src = source.url; image.alt = ''; image.decoding = 'async'; return image;
        }
        function nativeRequest(host, path, endpoint, signal) {
            const builder = adapter.platform()?.getRequestBuilder?.();
            if (!builder) return Promise.reject(Error('Lyrics service is not ready.'));
            return builder.build().withHost(host).withPath(path).withEndpointIdentifier(endpoint)
                .withAbortSignal(signal).withHeaders([{key: 'App-Platform', value: 'WebPlayer'}])
                .withQueryParameters({format: 'json', vocalRemoval: false}).send().then(response => response.body);
        }
        async function readLyrics(item, signal, retry = false) {
            const id = item?.uri?.match(/^spotify:track:([a-zA-Z0-9]+)$/)?.[1];
            if (!id || item.isLocal) return {lines: [], timed: false, translations: []};
            const cached = cache.get(item.uri);
            if (!retry && cached && Date.now() - cached.at < 600000) return cached.model;
            let value;
            try {
                const body = await nativeRequest('https://spclient.wg.spotify.com/color-lyrics/v2',
                    '/track/' + id + '/image/' + encodeURIComponent(item.images?.[0]?.url || ''), '/track/{trackId}', signal);
                value = normalize(body);
            } catch (problem) {
                if (Number(problem?.status || problem?.statusCode) !== 404) throw problem;
                value = {lines: [], timed: false, translations: []};
            }
            if (!signal?.aborted) {
                cache.set(item.uri, {model: value, at: Date.now()});
                if (cache.size > 24) cache.delete(cache.keys().next().value);
            }
            return value;
        }
        async function load(item, retry = false) {
            const token = ++generation;
            clearSeek();
            stopAnnotations();
            breakdownIndex = null;
            controller?.abort(); controller = new AbortController();
            current = item; model = null; error = false;
            for (const view of views) { view.tab = 'lyrics'; renderTrack(view); }
            try {
                const value = await readLyrics(item, controller.signal, retry);
                if (token !== generation || !views.size) return;
                model = value;
            } catch (problem) {
                if (token !== generation || !views.size) return;
                const unavailable = Number(problem?.status || problem?.statusCode) === 404;
                model = {lines: [], timed: false, translations: []}; error = !unavailable;
            }
            renderAll();
        }
        function subscribe() {
            player = adapter.player();
            if (!player) return;
            if (!unsubscribe) unsubscribe = player.getEvents().addListener('update', update);
            update();
        }
        function stopIfIdle() {
            if (views.size) return;
            unsubscribe?.(); unsubscribe = null;
            clearTimeout(timer); timer = 0; controller?.abort(); ++generation;
            stopAnnotations();
            clearSeek();
            current = null; model = null; state = null; itemKey = null;
        }
        function update() {
            if (!views.size || !player) return;
            state = player.getState();
            if (pendingSeek && (state?.item?.uri !== pendingSeek.uri || Math.abs(position(state) - pendingSeek.target) < 1000)) clearSeek();
            const key = state?.item?.uri || '';
            if (itemKey !== key) { itemKey = key; load(state?.item); }
            for (const view of views) {
                const paused = state?.isPaused !== false;
                if (view.play && view.play.dataset.paused !== String(paused)) {
                    view.play.dataset.paused = String(paused);
                    view.play.replaceChildren(icon(paused ? 'play' : 'pause'), el('span', '', paused ? 'Play' : 'Pause'));
                    view.play.setAttribute('aria-label', paused ? 'Play' : 'Pause');
                }
                if (view.play) view.play.disabled = !(paused ? state?.restrictions?.canResume : state?.restrictions?.canPause);
                highlight(view);
                followNotes(view);
            }
            clearTimeout(timer); timer = 0;
            // No animation loop or position polling while closed, paused or
            // hidden. A lyric boundary only changes the old/new line classes.
            if (!document.hidden && state?.isPaused === false && !state.isBuffering
                && model?.timed && [...views].some(view => view.tab === 'lyrics'
                    && (prefs.sync || (view.breakdownsEnabled && !view.notes.hidden && view.noteAnchor < 0))))
                timer = setTimeout(update, 200);
        }
        function renderAll() { for (const view of views) renderLines(view); update(); }
        function renderTrack(view) {
            view.hero.replaceChildren(); view.rows = []; view.active = -2;
            const item = current;
            view.heading.textContent = view.kind === 'full' ? 'Now playing' : 'Lyrics';
            if (!item) {
                view.title.textContent = 'Nothing playing'; view.subtitle.textContent = 'Choose a song to see its lyrics.';
                view.hero.append(view.title, view.subtitle);
            }
            else {
                const image = artwork(item); view.hero.append(image);
                const text = el('div', 'monet-lyrics-track');
                view.title = el(view.kind === 'full' ? 'h1' : 'h2', '', item.name || 'Now playing');
                view.title.title = item.name || ''; text.append(view.title);
                const artists = el('div', 'monet-lyrics-artists');
                (item.artists || []).forEach((artist, index) => { if (index) artists.append(document.createTextNode(' · ')); artists.append(link(artist.uri, artist.name)); });
                text.append(artists);
                if (view.kind === 'full') {
                    if (item.album) text.append(link(item.album.uri, item.album.name));
                    const actions = el('div', 'monet-lyrics-track-actions');
                    view.play = button('Play', 'play', async () => {
                        try { const s = player.getState(); await (s.isPaused ? player.resume() : player.pause()); }
                        catch { view.status.textContent = 'Playback is unavailable. Try the player below.'; }
                    });
                    view.play.classList.add('primary'); actions.append(view.play);
                    if (item.album) { const album = link(item.album.uri, 'Open album'); album.className = 'monet-lyrics-album-link'; actions.append(album); }
                    text.append(actions);
                }
                view.hero.append(text);
            }
            view.creditsLoaded = null; view.relatedLoaded = null; view.extra.replaceChildren();
            const carry = view.carry?.uri === item?.uri ? view.carry : null; view.carry = null;
            view.follow = carry?.follow ?? prefs.sync;
            view.noteAnchor = carry?.noteAnchor ?? -1;
            view.breakdownsEnabled = carry?.breakdownsEnabled ?? prefs.breakdowns;
            view.notes.hidden = !view.breakdownsEnabled || (carry?.notesHidden ?? false);
            view.noteButton.setAttribute('aria-pressed', String(view.breakdownsEnabled)); view.selected = -1;
            view.annotationData = carry?.annotationData || null; view.annotationFailed = carry?.annotationFailed || false;
            view.pendingNotes = view.breakdownsEnabled && !view.notes.hidden;
            view.translation.hidden = carry?.translationHidden ?? !prefs.translation;
            view.translationButton.setAttribute('aria-expanded', String(!view.translation.hidden));
            renderLines(view);
        }
        function changePreferences(updateValues) {
            Object.assign(prefs, updateValues); save();
            for (const view of views) { if (updateValues.sync !== undefined) view.follow = prefs.sync; renderLines(view); }
            update();
        }
        function renderLines(view) {
            const previousScroll = view.scroller.scrollTop;
            view.root.style.setProperty('--lyrics-size', prefs.size + 'px');
            view.size.value = String(prefs.size); view.sizeOutput.textContent = prefs.size + ' px';
            const synced = prefs.sync && !!model?.timed;
            view.syncButton.setAttribute('aria-pressed', String(synced));
            view.syncButton.querySelector('span').textContent = synced ? 'Synced' : 'Static';
            view.syncButton.disabled = !model?.timed;
            view.syncButton.title = model && !model.timed ? 'This song has no timing data' : 'Switch synced or static lyrics';
            view.list.replaceChildren(); view.rows = []; view.active = -2;
            view.status.textContent = !current ? 'Play a song to see its lyrics.' : !model ? 'Finding the words…'
                : error ? 'Lyrics could not be loaded. Check your connection and try again.'
                : !model.lines.length ? 'Lyrics aren’t available for this song.' : '';
            view.retry.hidden = !error; view.status.hidden = !view.status.textContent;
            view.language.replaceChildren(el('option', '', 'Original'));
            view.language.options[0].value = 'original';
            for (const translation of model?.translations || []) {
                const option = el('option', '', languageName(translation.language)); option.value = translation.language; view.language.append(option);
            }
            const translation = model?.translations.find(t => t.language === prefs.language);
            view.language.value = translation?.language || 'original';
            view.language.disabled = !model?.translations.length;
            view.translationNote.textContent = !model ? 'Checking available translations…' : model.translations.length
                ? 'Translations supplied with this song’s lyrics.' : 'No translation is supplied for this song.';
            view.footer.textContent = model?.lines.length ? 'Lyrics by ' + model.provider + (model.language ? ' · ' + languageName(model.language) : '')
                + (model.timed ? ' · Line synced' : ' · Static lyrics') : '';
            view.list.dir = model?.rtl ? 'rtl' : 'auto';
            (model?.lines || []).forEach((line, index) => {
                const row = el('li', 'monet-lyric-line');
                const content = button(line.text || '♪', null, () => activateLine(view, index));
                content.className = 'monet-lyric-text'; content.removeAttribute('aria-label');
                content.title = 'Read the Genius breakdown';
                const badge = el('span', 'monet-lyric-genius'); badge.setAttribute('aria-hidden', 'true'); badge.append(icon('notes'));
                content.querySelector('span').append(badge);
                content.append(el('small', 'monet-lyric-translation', translation?.lines[index] || ''));
                row.append(content); view.list.append(row); view.rows.push(row);
                if (!view.notes.hidden && view.selected === index) row.classList.add('is-selected');
            });
            view.root.dataset.synced = String(prefs.sync && !!model?.timed);
            view.scroller.scrollTop = previousScroll;
            setTab(view, view.tab, false);
            highlight(view, true);
            markBreakdowns(view);
            if (view.pendingNotes) showNotes(view, currentNoteLine(view));
        }
        function highlight(view, force = false) {
            if (!model?.timed || !prefs.sync || !view.rows.length) { view.resume.hidden = true; return; }
            const index = activeIndex(model.lines, pendingSeek?.target ?? position(state));
            if (index !== view.active) {
                const old = view.active;
                if (old >= 0 && view.rows[old]) { view.rows[old].classList.remove('is-current'); view.rows[old].removeAttribute('aria-current'); }
                // Only touch lines whose state changed, including backwards seeks.
                for (let i = Math.max(0, Math.min(old, index)); i <= Math.min(view.rows.length - 1, Math.max(old, index)); i++)
                    view.rows[i].classList.toggle('is-past', i < index);
                if (index >= 0) { view.rows[index].classList.add('is-current'); view.rows[index].setAttribute('aria-current', 'true'); }
                view.active = index; force = true;
            }
            view.resume.hidden = view.follow || view.tab !== 'lyrics';
            if (force && view.follow && view.tab === 'lyrics' && view.rows[index]) {
                const row = view.rows[index];
                const top = view.list.offsetTop + row.offsetTop - view.scroller.clientHeight * .35;
                view.scroller.scrollTo({top: Math.max(0, top), behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth'});
            }
        }
        async function activateLine(view, index) {
            view.noteAnchor = index; view.follow = false;
            showNotes(view, index);
        }
        async function seekLine(view, index) {
            if (!state?.restrictions?.canSeek) { view.status.hidden = false; view.status.textContent = 'Seeking isn’t available for this track.'; return; }
            clearSeek();
            const seek = {target: model.lines[index].start, uri: current?.uri};
            pendingSeek = seek; view.follow = true;
            // A native seek round trip can take a moment. Acknowledge the click
            // immediately, then reconcile with the player's confirmed position.
            for (const visible of views) highlight(visible, true);
            seekTimeout = setTimeout(() => { if (pendingSeek === seek) { clearSeek(); update(); } }, 4000);
            try { await player.seekTo(seek.target); update(); }
            catch {
                if (pendingSeek !== seek) return;
                clearSeek(); update();
                view.status.hidden = false; view.status.textContent = 'Could not seek to that line. Please try again.';
            }
        }
        async function showNotes(view, index = -1, retry = false) {
            view.breakdownsEnabled = true;
            if (!prefs.breakdowns) { prefs.breakdowns = true; save(); }
            view.notes.hidden = false; view.noteButton.setAttribute('aria-pressed', 'true');
            if (view.selected >= 0) view.rows[view.selected]?.classList.remove('is-selected');
            view.selected = index; view.rows[index]?.classList.add('is-selected');
            const sequence = view.noteSequence = (view.noteSequence || 0) + 1, item = current;
            view.pendingNotes = index < 0 && !model && !!item;
            if (retry) view.annotationFailed = false;
            markBreakdowns(view);
            view.resume.hidden = view.follow || !prefs.sync || !model?.timed;
            const header = el('div', 'monet-lyrics-notes-header');
            header.append(el('h3', '', 'Behind the words'), button('Close notes', 'close', () => closeNotes(view), true));
            const following = el('div', 'monet-lyrics-note-follow');
            following.append(el('span', '', view.noteAnchor >= 0 ? 'Pinned to this line' : model?.timed ? 'Following current lyric' : 'Selected lyric'));
            if (view.noteAnchor >= 0 && model?.timed) following.append(button('Follow current lyric', 'clock', () => resumeFollowing(view)));
            const copy = el('div', 'monet-lyrics-notes-copy');
            if (model?.lines[index]) {
                const selection = el('p', 'monet-lyrics-note-selection', model.lines[index].text);
                selection.title = model.lines[index].text; copy.append(selection);
            }
            const seek = model?.timed && index >= 0 ? button('Jump to ' + time(model.lines[index].start), 'play', () => seekLine(view, index), true) : null;
            if (seek) { seek.disabled = !state?.restrictions?.canSeek; seek.classList.add('monet-lyrics-note-seek'); }
            const content = el('div', 'monet-lyrics-breakdown');
            const status = el('p', '', index < 0 ? view.pendingNotes ? 'Waiting for lyrics…' : 'No lyric lines are available for this song.' : 'Finding this line on Genius…');
            status.setAttribute('role', 'status'); content.append(status); copy.append(content);
            const source = el('div', 'monet-lyrics-source-link'), sourceLabel = el('span', '', 'Annotations from Genius');
            source.append(sourceLabel); if (seek) source.append(seek);
            view.notes.replaceChildren(header, following, copy, source);
            if (index < 0 || !item || !model?.lines[index]) return;
            const valid = () => views.has(view) && current?.uri === item.uri && view.noteSequence === sequence && view.breakdownsEnabled;
            try {
                // A failed provider request stays retryable without retrying at
                // every lyric boundary during playback.
                if (view.annotationFailed && !retry) throw Error('Genius unavailable');
                const data = await annotations(item, retry);
                if (!valid()) return;
                view.annotationData = data; markBreakdowns(view);
                const notes = indexedBreakdowns(data)[index] || [];
                content.replaceChildren();
                if (!notes.length) content.append(el('p', '', data.status === 'unmatched'
                    ? 'No confident song match was found on Genius.' : 'No Genius breakdown is available for this line yet.'));
                for (const note of notes) {
                    const article = el('article', 'monet-lyrics-annotation');
                    const label = note.verified ? 'Verified on Genius' : note.state === 'accepted' ? 'Genius community annotation' : 'Genius community note · Unreviewed';
                    article.append(el('small', 'monet-lyrics-annotation-label', label));
                    for (const paragraph of String(note.text).split(/\n\s*\n/)) article.append(el('p', '', paragraph));
                    if (note.authors?.length) article.append(el('small', 'monet-lyrics-annotation-author', 'By ' + note.authors.join(', ')));
                    const credit = el('a', '', 'View source ↗'); credit.href = geniusUrl(note.url); credit.target = '_blank'; credit.rel = 'noopener noreferrer';
                    article.append(credit); content.append(article);
                }
                sourceLabel.textContent = notes.length ? 'Genius · ' + (data.song?.title || item.name) : 'Annotations from Genius';
                sourceLabel.title = sourceLabel.textContent;
                copy.scrollTop = 0;
            } catch {
                if (!valid()) return;
                view.annotationFailed = true; markBreakdowns(view);
                status.textContent = 'Genius couldn’t be reached. Your lyrics are still available.';
                content.append(button('Try again', null, () => showNotes(view, index, true)));
            }
        }
        async function extras(view) {
            const uri = current?.uri, id = uri?.match(/^spotify:track:([a-zA-Z0-9]+)$/)?.[1];
            if (!id) return;
            if (view.tab === 'credits' && view.creditsLoaded !== uri) {
                view.creditsLoaded = uri; view.extra.replaceChildren(el('p', 'monet-lyrics-muted', 'Loading track credits…'));
                try {
                    const body = await nativeRequest('https://spclient.wg.spotify.com/track-credits-view',
                        '/v0/experimental/' + id + '/credits', '/v0/experimental/{trackId}/credits', controller.signal);
                    if (!views.has(view) || current?.uri !== uri || view.tab !== 'credits') { view.creditsLoaded = null; return; }
                    view.extra.replaceChildren();
                    for (const group of body.roleCredits || []) {
                        const section = el('section', 'monet-lyrics-credit-group'); section.append(el('h3', '', group.roleTitle));
                        for (const person of group.artists || []) {
                            const row = el('div', 'monet-lyrics-credit-person'); row.append(link(person.uri, person.name));
                            row.append(el('small', '', (person.subroles || []).join(' · '))); section.append(row);
                        }
                        view.extra.append(section);
                    }
                    view.extra.append(el('p', 'monet-lyrics-muted', body.sourceNames?.length ? 'Source: ' + body.sourceNames.join(', ') : 'No additional credits supplied.'));
                } catch {
                    if (views.has(view) && current?.uri === uri && view.tab === 'credits') {
                        view.creditsLoaded = null;
                        view.extra.replaceChildren(el('p', 'monet-lyrics-muted', 'Credits could not be loaded.'), button('Try again', null, () => extras(view)));
                    }
                }
            } else if (view.tab === 'related' && view.relatedLoaded !== uri) {
                view.relatedLoaded = uri; view.extra.replaceChildren(el('p', 'monet-lyrics-muted', 'Discover more from these artists'));
                for (const artist of current.artists || []) view.extra.append(link(artist.uri, artist.name));
                const info = await adapter.artistInfo?.(current.artists?.[0]?.uri);
                if (!views.has(view) || current?.uri !== uri || view.tab !== 'related') { view.relatedLoaded = null; return; }
                const seen = new Set();
                const mixes = [...(info?.relatedContent?.discoveredOnV2?.items || []), ...(info?.relatedContent?.featuringV2?.items || [])];
                for (const {data} of mixes) {
                    if (!data?.uri?.startsWith('spotify:playlist:') || seen.has(data.uri)) continue;
                    seen.add(data.uri); view.extra.append(link(data.uri, data.name)); if (seen.size >= 6) break;
                }
            }
        }
        function setTab(view, tab, fetch = true) {
            if (view.tab !== tab) { view.creditsLoaded = null; view.relatedLoaded = null; }
            view.tab = tab;
            for (const node of view.tabs?.children || []) {
                const selected = node.dataset.tab === tab;
                node.setAttribute('aria-selected', String(selected)); node.tabIndex = selected ? 0 : -1;
            }
            view.body.hidden = tab !== 'lyrics'; view.toolbar.hidden = tab !== 'lyrics'; view.extra.hidden = tab === 'lyrics';
            view.geniusHint.hidden = tab !== 'lyrics' || !view.breakdownsEnabled;
            view.resume.hidden = tab !== 'lyrics' || view.follow || !prefs.sync || !model?.timed;
            if (fetch && tab !== 'lyrics') extras(view).catch(() => {});
            if (fetch) update();
        }
        function makeView(kind, carry = null) {
            const view = {kind, carry, follow: prefs.sync, tab: 'lyrics', rows: [], active: -2, selected: -1};
            view.root = el('section', 'monet-lyrics-view monet-lyrics-' + kind);
            view.root.setAttribute('aria-label', kind === 'full' ? 'Now playing and lyrics' : 'Lyrics');
            view.root.dataset.monetLyrics = kind;
            const bar = el('header', 'monet-lyrics-header'); view.heading = el('span', 'monet-lyrics-eyebrow', kind === 'full' ? 'Now playing' : 'Lyrics');
            bar.append(view.heading);
            const tools = el('div', 'monet-lyrics-window-tools');
            if (kind === 'popup') tools.append(button('Open full lyrics page', 'expand', openFull, true));
            tools.append(button('Copy song link', 'share', async () => {
                const uri = current?.uri;
                if (!/^spotify:track:[a-zA-Z0-9]+$/.test(uri || '')) return;
                try { await navigator.clipboard.writeText('https://open.spotify.com/track/' + uri.split(':')[2]); view.notice.textContent = 'Song link copied'; }
                catch { view.notice.textContent = 'Could not copy the link'; }
            }, true));
            if (kind === 'full') tools.append(button('Close lyrics', 'close', closeFullRoute, true));
            bar.append(tools); view.root.append(bar);
            if (kind === 'popup') enablePopupDragging(view, bar);
            view.hero = el('div', 'monet-lyrics-hero'); view.root.append(view.hero);
            view.title = el('h2'); view.subtitle = el('p');
            if (kind === 'full') {
                view.tabs = el('div', 'monet-lyrics-tabs'); view.tabs.setAttribute('role', 'tablist'); view.tabs.setAttribute('aria-label', 'Song details');
                for (const [tab, name] of [['lyrics', 'Lyrics'], ['credits', 'Credits'], ['related', 'More like this']]) {
                    const node = button(name, null, () => setTab(view, tab)); node.dataset.tab = tab; node.setAttribute('role', 'tab');
                    view.tabs.append(node);
                }
                view.tabs.onkeydown = event => {
                    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
                    event.preventDefault(); const buttons = [...view.tabs.children]; const i = buttons.indexOf(document.activeElement);
                    const next = event.key === 'Home' ? 0 : event.key === 'End' ? buttons.length - 1 : (i + (event.key === 'ArrowRight' ? 1 : -1) + buttons.length) % buttons.length;
                    buttons[next].focus(); setTab(view, buttons[next].dataset.tab);
                };
                view.root.append(view.tabs);
            }
            view.toolbar = el('div', 'monet-lyrics-toolbar');
            view.syncButton = button('Synced', 'clock', () => changePreferences({sync: !prefs.sync}));
            view.translationButton = button('Translate', 'translate', () => {
                view.translation.hidden = !view.translation.hidden;
                prefs.translation = !view.translation.hidden; save();
                view.translationButton.setAttribute('aria-expanded', String(!view.translation.hidden));
            }); view.translationButton.setAttribute('aria-expanded', 'false');
            view.noteButton = button('Notes', 'notes', () => {
                if (!view.breakdownsEnabled) showNotes(view, currentNoteLine(view)); else closeNotes(view, true);
            }); view.noteButton.setAttribute('aria-pressed', 'false');
            const sizeLabel = el('label', 'monet-lyrics-size'); sizeLabel.append(el('span', '', 'Aa'));
            view.size = el('input'); view.size.type = 'range'; view.size.min = '18'; view.size.max = '42'; view.size.step = '1';
            view.size.setAttribute('aria-label', 'Lyrics font size'); view.size.value = String(prefs.size);
            view.sizeOutput = el('output', '', prefs.size + ' px');
            view.size.oninput = () => {
                prefs.size = Number(view.size.value);
                for (const other of views) { other.root.style.setProperty('--lyrics-size', prefs.size + 'px'); other.size.value = String(prefs.size); other.sizeOutput.textContent = prefs.size + ' px'; }
            };
            view.size.onchange = save; sizeLabel.append(view.size, view.sizeOutput);
            view.toolbar.append(view.syncButton, view.translationButton, view.noteButton, sizeLabel); view.root.append(view.toolbar);
            view.geniusHint = el('div', 'monet-lyrics-genius-hint'); view.geniusHint.hidden = true;
            view.geniusHintLabel = el('span'); view.geniusHintLabel.setAttribute('role', 'status');
            view.geniusHint.append(icon('notes'), view.geniusHintLabel); view.root.append(view.geniusHint);
            view.body = el('div', 'monet-lyrics-body');
            view.translation = el('div', 'monet-lyrics-translation-panel'); view.translation.hidden = true;
            const translationLabel = el('label', '', 'Translation'); view.language = el('select'); view.language.setAttribute('aria-label', 'Lyrics translation language');
            view.language.onchange = () => changePreferences({language: view.language.value}); translationLabel.append(view.language);
            view.translationNote = el('p'); view.translation.append(translationLabel, view.translationNote); view.body.append(view.translation);
            view.scroller = el('div', 'monet-lyrics-scroll'); view.scroller.tabIndex = 0; view.scroller.setAttribute('role', 'region'); view.scroller.setAttribute('aria-label', 'Song lyrics');
            const stopFollowing = () => { if (prefs.sync) { view.follow = false; view.resume.hidden = !model?.timed; } };
            view.scroller.addEventListener('wheel', stopFollowing, {passive: true}); view.scroller.addEventListener('touchstart', stopFollowing, {passive: true});
            view.scroller.addEventListener('keydown', event => { if (['PageUp', 'PageDown', 'Home', 'End', 'ArrowUp', 'ArrowDown'].includes(event.key)) stopFollowing(); });
            view.scroller.addEventListener('pointerdown', event => { if (event.target === view.scroller) stopFollowing(); });
            view.status = el('p', 'monet-lyrics-status'); view.status.setAttribute('role', 'status');
            view.retry = button('Try again', null, () => load(current, true)); view.retry.hidden = true;
            view.list = el('ol', 'monet-lyrics-lines');
            view.footer = el('p', 'monet-lyrics-attribution'); view.scroller.append(view.status, view.retry, view.list, view.footer);
            view.resume = button('Resume following', 'clock', () => resumeFollowing(view));
            view.resume.classList.add('monet-lyrics-resume'); view.resume.hidden = true;
            view.notes = el('aside', 'monet-lyrics-notes'); view.notes.hidden = true;
            view.body.append(view.scroller, view.notes, view.resume); view.root.append(view.body);
            view.extra = el('div', 'monet-lyrics-extra'); view.extra.hidden = true; view.root.append(view.extra);
            view.notice = el('div', 'monet-lyrics-notice'); view.notice.setAttribute('role', 'status'); view.root.append(view.notice);
            if (kind === 'popup') enablePopupResizing(view);
            view.root.addEventListener('keydown', event => {
                if (event.key === 'Escape' && kind === 'full') { event.preventDefault(); event.stopPropagation(); closeFullRoute(); }
            });
            views.add(view);
            if (current) renderTrack(view);
            return view;
        }
        function dispose(view) {
            view.stopDragging?.(true); view.stopResizing?.(true); view.disposeDrag?.(); view.disposeResize?.();
            views.delete(view); view.root.remove(); stopIfIdle();
        }
        function popupBottom() {
            const bar = document.querySelector('[data-testid="now-playing-bar"]');
            const bounds = bar?.getBoundingClientRect();
            return Math.max(12, Math.min(innerHeight - 12, bounds ? bounds.top - 12 : innerHeight - 100));
        }
        function rememberPopup(x, y, limits) {
            prefs.popupPosition = {x: (x - limits.left) / (limits.right - limits.left || 1),
                y: (y - limits.top) / (limits.bottom - limits.top || 1)};
            save();
        }
        function enablePopupDragging(view, handle) {
            let drag = null, frame = 0;
            handle.tabIndex = 0;
            handle.setAttribute('aria-label', 'Move lyrics popup');
            handle.title = 'Drag to move · Arrow keys to move · Home or double-click to reset';
            const controls = 'button,a,input,select,textarea';
            const paint = () => {
                frame = 0;
                if (drag) view.root.style.transform = `translate3d(${drag.x - drag.startX}px, ${drag.y - drag.startY}px, 0)`;
            };
            const finish = (cancel = false) => {
                if (!drag) return;
                const completed = drag; drag = null;
                if (frame) cancelAnimationFrame(frame); frame = 0;
                view.root.style.transform = '';
                view.root.removeAttribute('data-dragging');
                if (handle.hasPointerCapture(completed.id)) handle.releasePointerCapture(completed.id);
                if (!cancel) {
                    view.root.style.left = completed.x + 'px'; view.root.style.top = completed.y + 'px';
                    rememberPopup(completed.x, completed.y, completed.limits);
                }
            };
            view.stopDragging = finish;
            handle.addEventListener('pointerdown', event => {
                if (event.button !== 0 || !event.isPrimary || event.altKey || event.ctrlKey || event.metaKey
                    || event.target.closest(controls)) return;
                event.preventDefault(); event.stopPropagation();
                view.stopResizing?.();
                const rect = view.root.getBoundingClientRect();
                drag = {id: event.pointerId, pointerX: event.clientX, pointerY: event.clientY,
                    startX: rect.x, startY: rect.y, x: rect.x, y: rect.y,
                    limits: popupLimits(rect.width, rect.height, innerWidth, popupBottom())};
                view.root.dataset.dragging = 'true';
                handle.setPointerCapture(event.pointerId); handle.focus({preventScroll: true});
            });
            handle.addEventListener('pointermove', event => {
                if (!drag || event.pointerId !== drag.id) return;
                if (!(event.buttons & 1)) { finish(); return; }
                drag.x = clamp(drag.startX + event.clientX - drag.pointerX, drag.limits.left, drag.limits.right);
                drag.y = clamp(drag.startY + event.clientY - drag.pointerY, drag.limits.top, drag.limits.bottom);
                if (!frame) frame = requestAnimationFrame(paint);
            });
            handle.addEventListener('pointerup', event => { if (event.pointerId === drag?.id) finish(); });
            handle.addEventListener('pointercancel', () => finish(true));
            handle.addEventListener('lostpointercapture', () => finish(true));
            const blur = () => finish(true);
            window.addEventListener('blur', blur);
            view.disposeDrag = () => window.removeEventListener('blur', blur);
            const reset = () => { finish(true); prefs.popupPosition = null; save(); placePopup(); };
            handle.addEventListener('dblclick', event => {
                if (event.target.closest(controls)) return;
                event.preventDefault(); reset();
            });
            handle.addEventListener('keydown', event => {
                if (event.target !== handle) return;
                if (event.key === 'Escape' && drag) {
                    event.preventDefault(); event.stopPropagation(); finish(true); return;
                }
                if (event.key === 'Home') { event.preventDefault(); reset(); return; }
                const direction = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1]}[event.key];
                if (!direction || event.altKey || event.ctrlKey || event.metaKey) return;
                event.preventDefault(); finish();
                const rect = view.root.getBoundingClientRect(), step = event.shiftKey ? 40 : 10;
                const limits = popupLimits(rect.width, rect.height, innerWidth, popupBottom());
                rememberPopup(clamp(rect.x + direction[0] * step, limits.left, limits.right),
                    clamp(rect.y + direction[1] * step, limits.top, limits.bottom), limits);
                placePopup();
            });
        }
        function enablePopupResizing(view) {
            let resize = null, frame = 0;
            const apply = rect => {
                view.root.style.left = rect.x + 'px'; view.root.style.top = rect.y + 'px';
                view.root.style.width = rect.width + 'px'; view.root.style.height = rect.height + 'px';
            };
            const paint = () => { frame = 0; if (resize) apply(resize.rect); };
            const finish = (cancel = false) => {
                if (!resize) return;
                const completed = resize; resize = null;
                if (frame) cancelAnimationFrame(frame); frame = 0;
                apply(cancel ? completed.start : completed.rect);
                view.root.removeAttribute('data-resizing');
                if (completed.handle.hasPointerCapture(completed.id)) completed.handle.releasePointerCapture(completed.id);
                if (!cancel) {
                    const rect = completed.rect;
                    prefs.popupSize = {width: rect.width, height: rect.height};
                    rememberPopup(rect.x, rect.y, popupLimits(rect.width, rect.height, innerWidth, popupBottom()));
                }
            };
            view.stopResizing = finish;
            const blur = () => finish(true);
            window.addEventListener('blur', blur);
            view.disposeResize = () => window.removeEventListener('blur', blur);
            for (const [edge, label] of [['n', 'top'], ['s', 'bottom'], ['w', 'left'], ['e', 'right'],
                ['nw', 'top left'], ['ne', 'top right'], ['sw', 'bottom left'], ['se', 'bottom right']]) {
                const handle = el('button', 'monet-lyrics-resize'); handle.type = 'button'; handle.dataset.edge = edge;
                handle.tabIndex = edge === 'se' ? 0 : -1;
                handle.setAttribute('aria-label', 'Resize lyrics popup from ' + label);
                handle.title = 'Drag to resize · Arrow keys to resize · Double-click to reset size';
                handle.onpointerdown = event => {
                    if (event.button !== 0 || !event.isPrimary || event.altKey || event.ctrlKey || event.metaKey) return;
                    event.preventDefault(); event.stopPropagation(); view.stopDragging?.();
                    const rect = view.root.getBoundingClientRect();
                    resize = {id: event.pointerId, handle, edge, start: rect, rect, x: event.clientX, y: event.clientY,
                        bounds: {left: 12, top: 12, right: innerWidth - 12, bottom: popupBottom()}};
                    view.root.dataset.resizing = edge;
                    handle.setPointerCapture(event.pointerId); handle.focus({preventScroll: true});
                };
                handle.onpointermove = event => {
                    if (!resize || event.pointerId !== resize.id) return;
                    if (!(event.buttons & 1)) { finish(); return; }
                    resize.rect = resizePopup(resize.start, resize.edge, event.clientX - resize.x, event.clientY - resize.y, resize.bounds);
                    if (!frame) frame = requestAnimationFrame(paint);
                };
                handle.onpointerup = event => { if (event.pointerId === resize?.id) finish(); };
                handle.onpointercancel = handle.onlostpointercapture = () => finish(true);
                const reset = () => { finish(true); prefs.popupSize = null; save(); placePopup(); };
                handle.ondblclick = event => { event.preventDefault(); reset(); };
                handle.onkeydown = event => {
                    if (event.key === 'Escape' && resize) { event.preventDefault(); event.stopPropagation(); finish(true); return; }
                    if (event.key === 'Home') { event.preventDefault(); reset(); return; }
                    const direction = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1]}[event.key];
                    if (!direction || event.altKey || event.ctrlKey || event.metaKey) return;
                    event.preventDefault(); finish();
                    const rect = view.root.getBoundingClientRect(), step = event.shiftKey ? 40 : 10;
                    prefs.popupSize = fitPopupSize({width: rect.width + direction[0] * step, height: rect.height + direction[1] * step},
                        innerWidth - 24, popupBottom() - 12);
                    save(); placePopup();
                };
                view.root.append(handle);
            }
        }
        function placePopup() {
            layoutFrame = 0;
            if (!popup) return;
            popup.stopDragging?.(); popup.stopResizing?.();
            const bottom = popupBottom();
            popup.root.style.maxHeight = Math.max(0, bottom - 12) + 'px';
            const size = fitPopupSize(prefs.popupSize || {width: 440, height: Math.min(560, innerHeight * .72)}, innerWidth - 24, bottom - 12);
            popup.root.style.width = size.width + 'px'; popup.root.style.height = size.height + 'px';
            const rect = popup.root.getBoundingClientRect();
            const limits = popupLimits(rect.width, rect.height, innerWidth, bottom), p = prefs.popupPosition;
            popup.root.style.inset = 'auto';
            popup.root.style.left = (p ? limits.left + p.x * (limits.right - limits.left) : Math.max(limits.left, limits.right - 8)) + 'px';
            popup.root.style.top = (p ? limits.top + p.y * (limits.bottom - limits.top) : limits.bottom) + 'px';
        }
        const schedulePlacement = () => { if (popup && !layoutFrame) layoutFrame = requestAnimationFrame(placePopup); };
        function openPopup() {
            if (full || adapter.history()?.location.pathname === '/lyrics') { closeFullRoute(); return; }
            if (popup) { closePopup(true); return; }
            if (!adapter.player()) return;
            popup = makeView('popup', closedView); closedView = null;
            popup.root.setAttribute('popover', 'manual'); popup.root.setAttribute('role', 'dialog');
            document.body.append(popup.root); popup.root.showPopover();
            const view = popup;
            view.root.addEventListener('toggle', event => { if (event.newState === 'closed' && popup === view) closePopup(false); });
            originalButton?.setAttribute('aria-expanded', 'true');
            placePopup();
            resizeObserver = new ResizeObserver(schedulePlacement);
            const bar = document.querySelector('[data-testid="now-playing-bar"]'); if (bar) resizeObserver.observe(bar);
            subscribe(); view.root.querySelector('button')?.focus({preventScroll: true});
        }
        function closePopup(focus) {
            if (!popup) return;
            const view = popup; popup = null;
            resizeObserver?.disconnect(); resizeObserver = null;
            if (layoutFrame) cancelAnimationFrame(layoutFrame); layoutFrame = 0;
            view.root.hidePopover(); dispose(view);
            originalButton?.setAttribute('aria-expanded', 'false');
            if (focus) originalButton?.focus({preventScroll: true});
        }
        function openFull() {
            const host = document.querySelector('.main-view-container')?.parentElement;
            if (!host || !adapter.player()) return;
            // Cover the existing page instead of navigating away. Spotify keeps
            // its virtualized rows, expanded releases and exact scroll position.
            if (!full) {
                fullRoute = routeKey();
                full = makeView('full', viewSettings(popup));
                mountFull(host); subscribe();
            }
            closePopup(false);
            sync();
            full?.root.querySelector('button')?.focus({preventScroll: true});
        }
        function releaseMain() {
            if (!full?.main) return;
            full.main.node.inert = full.main.inert;
            full.main = null;
        }
        function mountFull(host) {
            const main = host.querySelector(':scope > .main-view-container');
            if (main && !full.scroll && adapter.history()?.location.pathname !== '/lyrics') {
                const viewport = main.querySelector('[data-overlayscrollbars-viewport]') || main;
                full.scroll = {top: viewport.scrollTop, left: viewport.scrollLeft};
            }
            if (full.main?.node !== main) {
                releaseMain();
                if (main) { full.main = {node: main, inert: main.inert}; main.inert = true; }
            }
            full.root.parentElement?.removeAttribute('data-monet-lyrics-host');
            host.setAttribute('data-monet-lyrics-host', ''); host.append(full.root);
        }
        function closeFull(restore = true) {
            if (!full) return;
            closedView = viewSettings(full);
            full.root.parentElement?.removeAttribute('data-monet-lyrics-host');
            if (restore && full.scroll && full.main?.node.isConnected) {
                const main = full.main.node, viewport = main.querySelector('[data-overlayscrollbars-viewport]') || main;
                viewport.scrollTop = full.scroll.top; viewport.scrollLeft = full.scroll.left;
            }
            releaseMain(); dispose(full); full = null; fullRoute = '';
        }
        function closeFullRoute() {
            closeFull();
            if (adapter.history()?.location.pathname === '/lyrics') adapter.history().push(/^\/lyrics(?:[?#]|$)/.test(returnRoute) ? '/' : returnRoute);
            sync(); originalButton?.focus({preventScroll: true});
        }
        function sync() {
            player = adapter.player(); const history = adapter.history();
            const route = history?.location.pathname || '/';
            if (routeKey() !== lastRoute) {
                if (route === '/lyrics' && !/^\/lyrics(?:[?#]|$)/.test(lastRoute)) returnRoute = lastRoute || '/';
                lastRoute = routeKey();
            }
            originalButton = document.querySelector('[data-testid="lyrics-button"]');
            const host = document.querySelector('.main-view-container')?.parentElement;
            if (full && routeKey() !== fullRoute) closeFull(false);
            if (route === '/lyrics' && host && player && !full) {
                fullRoute = routeKey();
                full = makeView('full', viewSettings(popup)); mountFull(host);
                subscribe();
                closePopup(false);
            } else if (host && full && (full.root.parentElement !== host || full.main?.node !== host.querySelector(':scope > .main-view-container'))) {
                // Spotify may replace the route host after history.push(). Keep
                // our existing view and its selection rather than rebuilding it.
                mountFull(host);
            }
            if (originalButton && player) {
                if (originalButton.getAttribute('aria-haspopup') !== 'dialog') originalButton.setAttribute('aria-haspopup', 'dialog');
                if (originalButton.getAttribute('aria-expanded') !== String(!!popup || !!full)) originalButton.setAttribute('aria-expanded', String(!!popup || !!full));
                const label = full ? 'Close lyrics' : 'Lyrics';
                if (originalButton.title !== label) originalButton.title = label;
                if (originalButton.getAttribute('aria-label') !== label) originalButton.setAttribute('aria-label', label);
            }
        }
        document.addEventListener('click', event => {
            const trigger = event.target.closest?.('[data-testid="lyrics-button"]');
            if (!trigger || trigger.disabled || !adapter.player()) return;
            event.preventDefault(); event.stopImmediatePropagation();
            openPopup();
        }, true);
        window.addEventListener('resize', schedulePlacement, {passive: true});
        document.addEventListener('visibilitychange', update);
        return {sync, read: readLyrics};
    }
    window.MonetLyrics = Object.freeze({create, normalize, activeIndex, position, preferences, popupLimits, fitPopupSize, resizePopup, matchingReferents});
})();
