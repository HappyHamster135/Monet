/* Run in the prepared client's DevTools context. Exercises the installed CSS
   in an isolated frame; never changes playback or account data. */
(async () => {
    const response = await fetch('/monet.css', {cache: 'no-store'});
    if (!response.ok) throw Error('Prepared Monet stylesheet unavailable');
    const css = await response.text();
    const frame = document.createElement('iframe');
    frame.style.cssText = 'position:fixed;left:-10000px;top:0;width:900px;height:700px;border:0';
    document.body.append(frame);
    const passed = [];
    const check = (name, condition) => {
        if (!condition) throw Error(name);
        passed.push(name);
    };
    try {
        const doc = frame.contentDocument;
        doc.documentElement.dataset.monetSpotify = '1';
        const style = doc.createElement('style');
        style.textContent = css + `
            .main-view-container { width:600px; height:300px; }
            dialog { padding:0; width:500px; max-height:90vh; }
            dialog[open] { display:flex; flex-direction:column; }
            dialog [data-overlayscrollbars-viewport] { overflow:auto; max-height:400px; }
            .artist-copy { height:840px; }
            .toolbar-controls { height:48px; display:flex; align-items:center; }
        `;
        doc.head.append(style);
        doc.body.innerHTML = `
            <div class="main-view-container"><div data-overlayscrollbars="host">
                <div data-overlayscrollbars-viewport>
                    <div data-overlayscrollbars="host"><div data-overlayscrollbars-viewport>
                        <div class="toolbar-controls"><button>Play album</button></div>
                    </div></div>
                </div>
            </div></div>
            <dialog aria-label="About the artist"><div data-overlayscrollbars="host">
                <div data-overlayscrollbars-viewport><div class="artist-copy">
                    <h2>About the artist</h2><p>Monthly listeners</p><p>Top listener cities</p>
                </div></div>
            </div></dialog>`;
        const dialog = doc.querySelector('dialog');
        const viewport = dialog.querySelector('[data-overlayscrollbars-viewport]');
        dialog.showModal();
        await new Promise(resolve => requestAnimationFrame(resolve));
        check('artist dialog derives a visible height from its content', dialog.getBoundingClientRect().height >= 400);
        check('artist details fit the available window height', dialog.getBoundingClientRect().height < frame.contentWindow.innerHeight);
        check('artist biography remains scrollable', viewport.clientHeight >= 400 && viewport.scrollHeight > viewport.clientHeight);
        viewport.scrollTop = 100;
        check('artist details can scroll', Math.abs(viewport.scrollTop - 100) < 1);
        check('main page retains its assigned height', doc.querySelector('.main-view-container').clientHeight === 300);
        const toolbar = doc.querySelector('.toolbar-controls').parentElement;
        check('nested album toolbar derives height from controls', toolbar.clientHeight === 48);
        dialog.close();
        check('artist dialog closes', !dialog.open && dialog.getBoundingClientRect().height === 0);
        dialog.showModal();
        check('artist dialog can reopen without refresh', dialog.open && dialog.getBoundingClientRect().height >= 400);
        dialog.close();
        const dropdown = doc.createElement('div');
        dropdown.id = 'search-dropdown';
        dropdown.style.cssText = 'height:320px;width:500px;position:fixed;top:30px';
        dropdown.innerHTML = '<div data-overlayscrollbars="host" style="height:590px"><div data-overlayscrollbars-viewport style="height:100%;overflow:auto"><div style="height:900px">Recent searches</div></div></div>';
        doc.body.append(dropdown);
        const searchHost = dropdown.firstElementChild, searchViewport = searchHost.firstElementChild;
        check('search results scroll host fits the visible glass panel', searchHost.clientHeight <= dropdown.clientHeight);
        check('search results remain scrollable within the panel', searchViewport.scrollHeight > searchViewport.clientHeight);
        searchViewport.scrollTop = 500;
        check('lower search results can be reached', Math.abs(searchViewport.scrollTop - 500) < 1);
        check('search contents cannot paint outside the rounded panel', frame.contentWindow.getComputedStyle(dropdown).overflow === 'hidden');
        frame.style.width = '1280px'; frame.style.height = '900px';
        doc.body.innerHTML = `<div class="main-view-container" style="width:100%;height:600px"><div data-overlayscrollbars-viewport style="height:550px;overflow:auto">
            <header data-testid="topbar" style="height:88px"><div style="--background-base:red;height:88px"></div>
                <div class="contentSpacing"><div data-testid="topbar-content-wrapper"><div data-testid="topbar-content"><button data-testid="play-button">Play</button><span data-encore-id="text">Artist</span></div></div></div></header>
            <div data-testid="artist-page" data-test-uri="spotify:artist:test">
                <div data-monet-artist-backdrop></div><div data-monet-artist-hero><div class="contentSpacing"><h1>Test artist</h1></div></div>
                <section class="monet-personal"></section><div style="height:1800px">Releases</div>
            </div></div></div>`;
        const theme = await fetch('/monet-theme.js').then(r => r.text());
        const cache = await fetch('/monet-personal-cache.js').then(r => r.text());
        const win = frame.contentWindow;
        win.eval(cache);
        win.eval(`const root = document.documentElement;
            const find = (id, parent = document) => parent.querySelector('[data-testid="'+id+'"]');
            const setData = (node,key,value) => {if(node) node.dataset[key]=value};
            ${theme.slice(theme.indexOf('    function syncTopbar()'), theme.indexOf('    let topbarFrame ='))}
            window.checkTopbar = syncTopbar;`);
        const hero = doc.querySelector('[data-monet-artist-hero]'), photo = doc.querySelector('[data-monet-artist-backdrop]');
        await new Promise(resolve => requestAnimationFrame(resolve));
        check('artist photo has a taller responsive cover', hero.offsetHeight >= 300 && hero.offsetHeight <= 480);
        check('photo and artist title panel share the exact cover height', hero.offsetHeight === photo.offsetHeight);
        const mainScroll = doc.querySelector('[data-overlayscrollbars-viewport]'), bar = doc.querySelector('[data-testid="topbar"]');
        mainScroll.scrollTop = 500; win.checkTopbar();
        check('scrolling shrinks the native header to 52 pixels', bar.offsetHeight === 52);
        const controls = doc.querySelector('[data-testid="topbar-content"]');
        const play = controls.querySelector('button').getBoundingClientRect();
        check('compact playback control fits the header', play.height <= 44);
        controls.replaceChildren(); win.checkTopbar();
        check('empty scrolled header leaves no gray box', bar.offsetHeight === 0);
        mainScroll.scrollTop = 0; win.checkTopbar();
        check('returning to the top restores the native header', bar.offsetHeight === 88);
        win.eval(`const find = (id, parent = document) => parent.querySelector('[data-testid="'+id+'"]');
            const element = (tag, cls, text) => {const node=document.createElement(tag);node.className=cls||'';node.textContent=text||'';return node};
            const personal = {error:false,offset:10,total:10};
            const personalCache = {get:()=>({fresh:true})};
            const personalFor = () => [{uri:'spotify:track:one',name:'First ranked',playcount:'1234567890'},
                {uri:'spotify:track:two',name:'Second ranked',playcount:0}, {uri:'spotify:track:three',name:'Unavailable'}];
            const personalArtwork = () => null, picture = () => null, repairPersonalArtwork = () => {};
            const spotifyLink = (uri,name) => element('a','',name);
            ${theme.slice(theme.indexOf('    function renderPersonal()'), theme.indexOf('    function syncPersonal('))}
            renderPersonal();`);
        const counts = [...doc.querySelectorAll('.monet-track-plays')];
        check('personal ranking shows public counts including a real zero', counts[0].textContent === (1234567890).toLocaleString() && counts[1].textContent === '0');
        check('missing count is explicit and never fabricated', counts[2].textContent === '—' && counts[2].getAttribute('aria-label').includes('unavailable'));
        check('counts are clearly labeled as total Spotify plays', counts[0].getAttribute('aria-label').includes('total plays on Spotify'));
        frame.style.width = '540px';
        await new Promise(resolve => requestAnimationFrame(resolve));
        check('narrow personal rows keep counts visible without horizontal overflow', counts.every(node => node.getBoundingClientRect().width > 0)
            && doc.querySelector('.monet-personal').scrollWidth <= doc.querySelector('.monet-personal').clientWidth);
        check('narrow cover and backdrop still match', hero.offsetHeight === photo.offsetHeight && hero.offsetHeight >= 260);
        frame.style.width = '1280px';
        doc.body.style.margin = '0';
        doc.body.innerHTML = `<div class="main-view-container" style="position:relative;width:100%;height:500px">
            <header data-testid="topbar" style="position:absolute;inset:0 0 auto;height:88px;z-index:5">
                <div data-testid="topbar-content"><button data-testid="play-button">Play</button><span data-encore-id="text">Playlist</span></div>
            </header><div data-overlayscrollbars-viewport style="height:500px;overflow:auto">
                <div style="height:300px">Playlist artwork and controls</div>
                <div data-testid="playlist-tracklist" style="width:70%;height:1600px">
                    <div role="presentation" data-monet-track-heading style="position:sticky;top:64px;height:36px;z-index:2">
                        <div role="row"><span role="columnheader">Title</span><span role="columnheader">Album</span></div>
                    </div><div style="height:1500px">Tracks</div>
                </div></div></div>`;
        const playlistScroll = doc.querySelector('[data-overlayscrollbars-viewport]');
        const trackHeading = doc.querySelector('[data-monet-track-heading]');
        const playlistBar = doc.querySelector('[data-testid="topbar"]');
        const headingGap = () => trackHeading.getBoundingClientRect().top - playlistBar.getBoundingClientRect().bottom;
        win.checkTopbar();
        check('playlist header leaves adjacent artwork visible before scrolling', trackHeading.dataset.monetStuck === 'false'
            && win.getComputedStyle(trackHeading).boxShadow === 'none');
        playlistScroll.scrollTop = 100; win.checkTopbar();
        check('partway through the cover only the toolbar shrinks', playlistBar.offsetHeight === 52 && trackHeading.dataset.monetStuck === 'false');
        playlistScroll.scrollTop = 500; win.checkTopbar();
        check('playlist column labels stick directly below the compact toolbar', Math.abs(headingGap()) < 1);
        check('stuck playlist heading paints a continuous opaque strip', trackHeading.dataset.monetStuck === 'true'
            && win.getComputedStyle(trackHeading).boxShadow !== 'none'
            && /^rgb\(/.test(win.getComputedStyle(trackHeading).backgroundColor));
        check('full-width header paint does not widen the scroll area', playlistScroll.scrollWidth === playlistScroll.clientWidth);
        frame.style.width = '540px';
        await new Promise(resolve => requestAnimationFrame(resolve)); win.checkTopbar();
        check('resizing a scrolled playlist keeps the toolbar and labels aligned', Math.abs(headingGap()) < 1
            && playlistScroll.scrollWidth === playlistScroll.clientWidth);
        doc.querySelector('[data-testid="topbar-content"]').replaceChildren(); win.checkTopbar();
        check('labels move to the pane edge when its empty toolbar is hidden', playlistBar.offsetHeight === 0
            && Math.abs(trackHeading.getBoundingClientRect().top - playlistScroll.getBoundingClientRect().top) < 1);
        playlistScroll.scrollTop = 0; win.checkTopbar();
        check('returning to the cover removes the extended sticky strip', trackHeading.dataset.monetStuck === 'false'
            && win.getComputedStyle(trackHeading).boxShadow === 'none');
    } finally { frame.remove(); }
    return {passed: passed.length, checks: passed};
})();
