/* Scale optional rendering work, never playback or the process's CPU budget.
   Hardware hints choose a starting point; sustained interactive frame pressure
   can lower it. Idle time alone never counts as evidence of recovery. */
(() => {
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
        module.exports = {createPolicy};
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
    window.MonetPerformance = {
        get mode() { return policy.mode; },
        get reason() { return policy.reason; },
        get interacting() { return performance.now() - lastInput < 250; },
        subscribe(listener) { listeners.add(listener); return () => listeners.delete(listener); }
    };
    publish();
})();
