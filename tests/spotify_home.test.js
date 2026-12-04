/* Run in the prepared client's DevTools context on Home. Verifies that a
   bounded first render prepares the remaining feed before it is scrolled. */
(async () => {
    const passed = [];
    const check = (label, value) => { if (!value) throw Error(label); passed.push(label); };
    const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
    const page = () => document.querySelector('[data-testid="home-page"]');
    const viewport = () => page()?.closest('[data-overlayscrollbars-viewport]');
    const filter = name => [...document.querySelectorAll('.main-view-container [role="checkbox"]')]
        .find(button => button.getAttribute('aria-label') === name);
    const shelves = () => page()?.querySelector('.contentSpacing')?.children.length || 0;
    check('Home is loaded', !!page());
    const previous = ['All', 'Music', 'Podcasts', 'Audiobooks'].find(name => filter(name)?.getAttribute('aria-checked') === 'true') || 'All';
    try {
        // Some accounts/regions do not expose Audiobooks. When it is offered,
        // an empty recent-listening shelf must not hide the populated catalogue.
        for (const name of [filter('Audiobooks') && 'Audiobooks', 'Music', 'Podcasts', 'All'].filter(Boolean)) {
            if (viewport()) viewport().scrollTop = 0;
            if (filter(name).getAttribute('aria-checked') !== 'true') filter(name).click();
            for (let tries = 0; tries < 60 && filter(name)?.getAttribute('aria-checked') !== 'true'; tries++) await wait(100);
            await wait(400);
            for (let tries = 0; tries < 100 && !shelves(); tries++) await wait(100);
            check(name + ' selects its native feed', filter(name)?.getAttribute('aria-checked') === 'true');
            check(name + ' shows content', shelves() > 0);
            if (name === 'Audiobooks') {
                check('Audiobooks exposes real book links', !!page().querySelector('a[href^="/show/"]'));
                check('Audiobooks does not show the music-following empty state',
                    !document.querySelector('.main-view-container').textContent.includes('no more new releases from artists you follow'));
            }
        }
        const before = shelves();
        // Reduced mode prepares one spare shelf; full mode warms the whole feed.
        if (window.MonetPerformance?.mode === 'reduced') {
            await wait(3000);
            const warmed = shelves(); await wait(2000);
            check('reduced mode stops background mounting', shelves() === warmed);
            check('reduced mode bounds the initial feed', warmed <= MonetHome.initialLimit(innerHeight) + 2);
        } else {
            for (let attempt = 0; attempt < 160 && page().querySelector('.monet-home-more'); attempt++) await wait(100);
            check('Home prepares the complete feed before scrolling', !page().querySelector('.monet-home-more') && shelves() >= before);
        }
        check('background preparation preserves scroll position', viewport().scrollTop < 1);
        filter('Music').click(); await wait(500);
        for (let attempt = 0; attempt < 50 && page().querySelector('.monet-home-more'); attempt++) {
            viewport().scrollTop = viewport().scrollHeight; await wait(250);
        }
        check('fast scrolling still reaches the complete feed', !page().querySelector('.monet-home-more'));
        viewport().scrollTop = 0; filter('Podcasts').click(); await wait(100);
        filter('All').click(); await wait(1000);
        check('old background work cannot restore a previous filter', filter('All').getAttribute('aria-checked') === 'true' && shelves() > 0);
    } finally {
        if (viewport()) viewport().scrollTop = 0;
        if (filter(previous)?.getAttribute('aria-checked') !== 'true') filter(previous)?.click();
    }
    return {passed: passed.length, checks: passed};
})();
