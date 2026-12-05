/* Scale optional rendering work, never playback or the process's CPU budget.
   Hardware hints choose a starting point; sustained interactive frame pressure
   can lower it. Idle time alone never counts as evidence of recovery. */
(() => {
    function summarize(values) {
        const sorted = values.filter(value => Number.isFinite(value) && value >= 0).sort((a, b) => a - b);
        const percentile = fraction => sorted.length ? sorted[Math.max(0, Math.ceil(sorted.length * fraction) - 1)] : null;
        return {samples: sorted.length, p50Ms: percentile(.5), p95Ms: percentile(.95), p99Ms: percentile(.99),
            maxMs: sorted.length ? sorted[sorted.length - 1] : null};
    }
    function createPolicy({cores, memory} = {}) {
        const constrained = (cores > 0 && cores <= 4) || (memory > 0 && memory <= 4);
        let mode = constrained ? 'reduced' : 'full';
        let reason = constrained ? 'hardware' : 'default';
        let bad = 0, good = 0, changedAt = -Infinity;
        return {
            get mode() { return mode; },
            get reason() { return reason; },
            observe({frames, slow, stalled, duration}, now) {
                if (constrained || ![frames, slow, stalled, duration, now].every(Number.isFinite)
                        || frames < 8 || slow < 0 || slow > frames || stalled < 0 || duration < 900) return false;
                const busy = slow / frames >= .2 || stalled / duration >= .25;
                const smooth = slow / frames <= .08 && stalled / duration <= .08;
                bad = busy ? bad + 1 : 0;
                good = smooth ? good + 1 : 0;
                if (mode === 'full' && bad >= 2) {
                    mode = 'reduced'; reason = 'responsiveness'; changedAt = now;
                } else if (mode === 'reduced' && good >= 3 && now - changedAt >= 20000) {
                    mode = 'full'; reason = 'recovered'; changedAt = now;
                } else return false;
                bad = good = 0;
                return true;
            }
        };
    }
    if (typeof module !== 'undefined' && module.exports) {
        module.exports = {createPolicy, summarize};
        return;
    }
    const policy = createPolicy({cores: navigator.hardwareConcurrency, memory: navigator.deviceMemory});
    const listeners = new Set();
    let lastInput = -Infinity, frame = 0, previous = 0, start = 0, frames = 0, slow = 0, stalled = 0;
    const publish = () => {
        document.documentElement.dataset.monetPerformance = policy.mode;
        for (const listener of listeners) listener(policy.mode);
    };
    const reset = now => { start = previous = now; frames = slow = stalled = 0; };
    const report = now => {
        if (policy.observe({frames, slow, stalled, duration: now - start}, now)) publish();
        reset(now);
    };
    const tick = now => {
        frame = 0;
        if (document.hidden || !document.hasFocus()) return;
        const elapsed = now - previous;
        previous = now; frames++;
        if (elapsed > 40) slow++;
        stalled += Math.max(0, elapsed - 25);
        if (now - start >= 1200) report(now);
        if (now - lastInput < 250) frame = requestAnimationFrame(tick);
        else if (now - start >= 900) report(now);
    };
    const activity = event => {
        if (document.hidden || !event.target.closest?.('.main-view-container')) return;
        lastInput = performance.now();
        if (!frame && document.hasFocus()) {
            reset(lastInput);
            frame = requestAnimationFrame(tick);
        }
    };
    for (const event of ['wheel', 'scroll', 'pointerdown', 'keydown'])
        document.addEventListener(event, activity, {passive: true, capture: true});
    document.addEventListener('visibilitychange', () => {
        if (document.hidden) { cancelAnimationFrame(frame); frame = 0; lastInput = -Infinity; }
    });
    let measuring = false;
    function measure(label, {durationMs = 15000, refreshHz = 60} = {}) {
        if (measuring || typeof label !== 'string' || !label.trim() || label.length > 80
                || !Number.isFinite(durationMs) || durationMs < 1000 || durationMs > 60000
                || !Number.isFinite(refreshHz) || refreshHz < 30 || refreshHz > 360
                || document.hidden || !document.hasFocus())
            return Promise.reject(new Error('Choose a label, 1–60 seconds and 30–360 Hz in a focused Spotify window; one recording at a time.'));
        measuring = true;
        return new Promise(resolve => {
            const started = performance.now(), intervals = [], delays = [], durations = [], modes = [];
            let previousFrame = null, handle = 0, observer = null, timer = null, done = false;
            let eventTiming = 'unavailable';
            const modeChanged = mode => modes.push({afterMs: performance.now() - started, mode, reason: policy.reason});
            modeChanged(policy.mode);
            listeners.add(modeChanged);
            const collect = entries => {
                for (const entry of entries) {
                    // Event Timing reports discrete events above its 16ms threshold,
                    // not wheel/scroll latency. Never retain keys, targets or text.
                    if (entry.startTime < started || delays.length >= 5000) continue;
                    const delay = entry.processingStart - entry.startTime;
                    if (Number.isFinite(delay) && delay >= 0 && Number.isFinite(entry.duration) && entry.duration >= 0) {
                        delays.push(delay); durations.push(entry.duration);
                    }
                }
            };
            const finish = status => {
                if (done) return;
                done = true;
                cancelAnimationFrame(handle);
                clearTimeout(timer);
                if (observer) { collect(observer.takeRecords()); observer.disconnect(); }
                listeners.delete(modeChanged);
                document.removeEventListener('visibilitychange', visibility);
                window.removeEventListener('blur', blurred);
                measuring = false;
                const budget = 1000 / refreshHz;
                resolve({schema: 1, label, status, durationMs: performance.now() - started, refreshHz,
                    scope: 'Renderer animation-frame intervals; discrete Event Timing samples of at least 16ms, not compositor presentation or scroll input latency',
                    hardwareHints: {cores: navigator.hardwareConcurrency || null, memoryGiB: navigator.deviceMemory || null},
                    frame: {...summarize(intervals), budgetMs: budget,
                        overBudgetFrames: intervals.filter(value => value > budget * 1.5).length},
                    discreteInput: {availability: eventTiming, minimumEventDurationMs: 16,
                        processingDelay: summarize(delays), eventDuration: summarize(durations)}, modes});
            };
            const visibility = () => { if (document.hidden) finish('interrupted'); };
            const blurred = () => finish('interrupted');
            const tick = now => {
                if (document.hidden || !document.hasFocus()) { finish('interrupted'); return; }
                if (previousFrame !== null) intervals.push(now - previousFrame);
                previousFrame = now;
                if (now - started >= durationMs) { finish('complete'); return; }
                handle = requestAnimationFrame(tick);
            };
            try {
                if (typeof PerformanceObserver !== 'undefined' && PerformanceObserver.supportedEntryTypes?.includes('event')) {
                    observer = new PerformanceObserver(list => collect(list.getEntries()));
                    observer.observe({type: 'event', buffered: false, durationThreshold: 16});
                    eventTiming = 'available';
                }
            } catch (_) {
                observer?.disconnect(); observer = null;
            }
            document.addEventListener('visibilitychange', visibility);
            window.addEventListener('blur', blurred);
            // A throttled renderer must also finish, with an honest incomplete status.
            timer = setTimeout(() => finish('interrupted'), durationMs + 2000);
            handle = requestAnimationFrame(tick);
        });
    }
    window.MonetPerformance = {
        get mode() { return policy.mode; },
        get reason() { return policy.reason; },
        get interacting() { return performance.now() - lastInput < 250; },
        measure,
        subscribe(listener) { listeners.add(listener); return () => listeners.delete(listener); }
    };
    publish();
})();
