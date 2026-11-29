/* Bound the native Home feed's initial React work. Spotify still renders every
   shelf and owns its data, actions and playback; more shelves mount near view. */
(() => {
    const initialLimit = height => Math.max(3, Math.ceil((height - 170) / 360) + 1);
    function useLimit(React, total, source) {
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
            let pending = false;
            const load = () => {
                if (pending) return;
                pending = true;
                // Let a new filter click take priority over offscreen shelves.
                React.startTransition(() => setState(previous => ({source,
                    limit: Math.min(total, (previous.source === source ? previous.limit : initial) + 2)})));
            };
            more.addEventListener('click', load);
            content.append(more);
            const observer = new IntersectionObserver(entries => {
                if (entries.some(entry => entry.isIntersecting)) load();
            }, {root: page.closest('[data-overlayscrollbars-viewport]'), rootMargin: '0px 0px 500px'});
            observer.observe(more);
            return () => { observer.disconnect(); more.remove(); };
        }, [source, total, limit]);
        return limit;
    }
    window.MonetHome = {useLimit, initialLimit};
})();
