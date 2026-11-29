/* Run in the prepared client's DevTools context on an artist's Overview page.
   Exercises Spotify's real release-filter state, not just Monet's highlighted
   tab. Navigation is restored afterwards; playback and library data are untouched. */
(async () => {
    const initial = document.querySelector('[data-testid="artist-page"]');
    if (!initial) throw Error('Open an artist page before running this check');
    const uri = initial.getAttribute('data-test-uri');
    const previous = document.querySelector('[data-artist-tab][aria-current="true"]')?.dataset.artistTab || 'overview';
    const passed = [];
    const check = (name, value) => { if (!value) throw Error(name); passed.push(name); };
    const waitFor = async predicate => {
        for (let attempt = 0; attempt < 80; attempt++) {
            if (predicate()) return;
            await new Promise(resolve => setTimeout(resolve, 100));
        }
        throw Error('Artist view did not settle');
    };
    const nativeFilter = () => {
        for (const button of document.querySelectorAll('[data-testid="artist-page"] [role="combobox"]')) {
            let fiber = button[Object.keys(button).find(key => key.startsWith('__reactFiber$'))];
            for (let depth = 0; fiber && depth < 24; depth++, fiber = fiber.return) {
                const props = fiber.memoizedProps;
                if (props?.options?.some(option => option.key === 'ALBUM')) return props.selected?.key;
            }
        }
        return null;
    };
    try {
        for (const tab of ['album', 'all', 'single', 'album', 'all']) {
            const button = document.querySelector('[data-artist-tab="' + tab + '"]');
            check('release tab exists: ' + tab, !!button);
            button.click();
            await waitFor(() => nativeFilter()?.toLowerCase() === tab);
            check('native release filter follows ' + tab, nativeFilter()?.toLowerCase() === tab);
            check('highlight follows native ' + tab, document.querySelector('[data-artist-tab][aria-current="true"]')?.dataset.artistTab === tab);
        }
        document.querySelector('[data-artist-tab="about"]').click();
        await waitFor(() => document.querySelector('.monet-artist-about[data-artist-uri="' + uri + '"] .monet-artist-cities'));
        check('About shows listener locations inline', !!document.querySelector('.monet-artist-cities h3'));
        check('About shows the biography inline', !!document.querySelector('.monet-artist-biography p'));
        check('About does not require a modal', !document.querySelector('dialog[open]'));
        check('artist identity is preserved across tabs', document.querySelector('[data-testid="artist-page"]')?.getAttribute('data-test-uri') === uri);
    } finally { document.querySelector('[data-artist-tab="' + previous + '"]')?.click(); }
    return {passed: passed.length, checks: passed};
})();
