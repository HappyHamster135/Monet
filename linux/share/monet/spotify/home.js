/* Render the first screen promptly, then prepare the rest before it is needed.
   Spotify still renders every shelf and owns its data, actions and playback. */
(() => {
    const policy = window.MonetPerformance || {mode: 'full', interacting: false, subscribe: () => () => {}};
    const initialLimit = height => Math.max(3, Math.ceil((height - 170) / 360) + 1);
    function useLimit(React, total, source) {
        const [mode, setMode] = React.useState(() => policy.mode);
        React.useEffect(() => {
            setMode(policy.mode);
            return policy.subscribe(setMode);
        }, []);
        const initial = initialLimit(window.innerHeight);
        const [state, setState] = React.useState(() => ({source, limit: initial}));
        // A different filter starts with its first screen, even after the user
        // reached the end of another feed. Reset before committing its children.
        if (state.source !== source) setState({source, limit: initial});
        const limit = Math.min(total, state.source === source ? state.limit : initial);
        React.useEffect(() => {
            if (limit >= total) return;
            const page = document.querySelector('[data-testid="home-page"]');
            const content = page?.querySelector(':scope > .contentSpacing');
            if (!content) return;
            const more = document.createElement('button');
            more.type = 'button'; more.className = 'monet-home-more';
            more.textContent = 'Show more';
            let pending = false, active = true, idle = 0, retry = 0;
            const load = (count = mode === 'reduced' ? 1 : 2) => {
                if (pending || !active) return;
                pending = true;
                // Let a new filter click take priority over offscreen shelves.
                React.startTransition(() => setState(previous => previous.source !== source ? previous : ({source,
                    limit: Math.min(total, previous.limit + count)})));
            };
            more.addEventListener('click', () => load());
            content.append(more);
            const observer = new IntersectionObserver(entries => {
                if (entries.some(entry => entry.isIntersecting)) load();
            }, {root: page.closest('[data-overlayscrollbars-viewport]'), rootMargin: '0px 0px 500px'});
            observer.observe(more);
            // Waiting for the scroll edge caused React mounts, image decoding
            // and layout to land in the middle of the user's scrolling gesture.
            // Warm one shelf per idle opportunity, keeping the native content
            // in memory. The edge observer/button still handles fast scrolling.
            const warm = () => {
                if (window.requestIdleCallback) window.cancelIdleCallback(idle);
                else window.clearTimeout(idle);
                window.clearTimeout(retry);
                if (document.hidden || pending || !active) return;
                // Small machines keep one spare shelf, instead of eagerly
                // mounting the entire feed. Scrolling still reaches everything.
                if (mode === 'reduced' && limit >= initial + 1) return;
                const prepare = () => {
                    if (document.hidden || !active) return;
                    if (policy.interacting) { retry = window.setTimeout(warm, 250); return; }
                    load(1);
                };
                // No forced deadline: background mounts must not interrupt a
                // gesture just because an idle callback's timeout has expired.
                if (window.requestIdleCallback) idle = window.requestIdleCallback(prepare);
                else idle = window.setTimeout(prepare, 200);
            };
            document.addEventListener('visibilitychange', warm);
            warm();
            return () => {
                active = false;
                if (window.requestIdleCallback) window.cancelIdleCallback(idle);
                else window.clearTimeout(idle);
                window.clearTimeout(retry);
                document.removeEventListener('visibilitychange', warm);
                observer.disconnect(); more.remove();
            };
        }, [source, total, limit, mode]);
        return limit;
    }
    window.MonetHome = {useLimit, initialLimit};
})();
