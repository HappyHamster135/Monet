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
            <header data-testid="topbar" style="height:88px;position:relative;display:flex;align-items:center"><div style="--background-base:red;height:88px;position:absolute;inset:0"></div>
                <div class="contentSpacing" style="display:flex;align-items:center"><div data-testid="topbar-content-wrapper"><div data-testid="topbar-content" style="display:flex"><div><button data-testid="play-button" style="border:0"><span style="display:flex;width:48px;height:48px">▶</span></button></div><span data-encore-id="text">Artist</span></div></div></div></header>
            <div data-testid="artist-page" data-test-uri="spotify:artist:test">
                <div data-monet-artist-backdrop></div><div data-monet-artist-hero><div class="contentSpacing"><h1>Test artist</h1></div></div>
                <nav class="monet-artist-tabs"><button aria-current="true">Overview</button><button>About</button></nav>
                <section class="monet-personal"></section><div style="height:1800px">Releases</div>
            </div></div></div>`;
        const theme = await fetch('/monet-theme.js').then(r => r.text());
        const cache = await fetch('/monet-personal-cache.js').then(r => r.text());
        const win = frame.contentWindow;
        win.eval(cache);
        win.eval(`const root = document.documentElement;
            const find = (id, parent = document) => parent.querySelector('[data-testid="'+id+'"]');
            const setData = (node,key,value) => {if(node) node.dataset[key]=value};
            ${theme.slice(theme.indexOf('    let headingObserver ='), theme.indexOf('    let topbarFrame ='))}
            window.checkTopbar = syncTopbar;`);
        const hero = doc.querySelector('[data-monet-artist-hero]'), photo = doc.querySelector('[data-monet-artist-backdrop]');
        await new Promise(resolve => requestAnimationFrame(resolve));
        check('artist photo has a taller responsive cover', hero.offsetHeight >= 300 && hero.offsetHeight <= 480);
        check('photo and artist title panel share the exact cover height', hero.offsetHeight === photo.offsetHeight);
        const mainScroll = doc.querySelector('[data-overlayscrollbars-viewport]'), bar = doc.querySelector('[data-testid="topbar"]');
        mainScroll.scrollTop = 500; win.checkTopbar(); await new Promise(resolve => setTimeout(resolve, 50));
        check('scrolling shrinks the native header to 52 pixels', bar.offsetHeight === 52);
        const controls = doc.querySelector('[data-testid="topbar-content"]');
        const play = controls.querySelector('button').getBoundingClientRect();
        check('compact playback control fits the header', play.height <= 44);
        const circle = controls.querySelector('button > span').getBoundingClientRect();
        const title = controls.querySelector('[data-encore-id="text"]').getBoundingClientRect();
        check('native orange circle fits its button instead of clipping the header', Math.abs(circle.width - play.width) < 1
            && Math.abs(circle.height - play.height) < 1 && circle.top >= bar.getBoundingClientRect().top + 4
            && circle.bottom <= bar.getBoundingClientRect().bottom - 4);
        check('compact header title clears the visible play circle', title.left - circle.right >= 11);
        const playToolbar = doc.createElement('div'); playToolbar.dataset.testid = 'action-bar-row';
        playToolbar.innerHTML = '<div style="width:56px;height:56px;transform:scale(1.04)"><div><button data-testid="play-button" style="width:56px;height:56px">Play</button></div></div>';
        doc.body.append(playToolbar);
        check('playlist play wrapper cannot enlarge into the playToolbar clip area',
            Math.abs(playToolbar.firstElementChild.getBoundingClientRect().width - 56) < .1);
        playToolbar.remove();
        const tabs = doc.querySelector('.monet-artist-tabs');
        check('artist tabs leave the photograph visible between buttons', win.getComputedStyle(tabs).backgroundColor === 'rgba(0, 0, 0, 0)'
            && win.getComputedStyle(tabs).borderBottomWidth === '0px'
            && win.getComputedStyle(tabs.lastElementChild).backgroundColor !== 'rgba(0, 0, 0, 0)');
        controls.replaceChildren(); win.checkTopbar(); await new Promise(resolve => setTimeout(resolve, 50));
        check('empty scrolled header leaves no gray box', bar.offsetHeight === 0);
        mainScroll.scrollTop = 0; win.checkTopbar(); await new Promise(resolve => setTimeout(resolve, 50));
        check('returning to the top restores the native header', bar.offsetHeight === 88);
        win.eval(`const find = (id, parent = document) => parent.querySelector('[data-testid="'+id+'"]');
            const element = (tag, cls, text) => {const node=document.createElement(tag);node.className=cls||'';node.textContent=text||'';return node};
            const personal = {error:false,offset:10,total:10};
            const personalCache = {get:()=>({fresh:true})};
            const personalFor = () => [{uri:'spotify:track:one',name:'First ranked',playcount:'1234567890'},
                {uri:'spotify:track:two',name:'Second ranked',playcount:0}, {uri:'spotify:track:three',name:'Unavailable'}];
            const personalArtwork = () => null, picture = () => null, repairPersonalArtwork = () => {};
            const playPersonal = async (uri, index) => { window.playedPersonal = {uri, index}; };
            const spotifyLink = (uri,name) => element('a','',name);
            ${theme.slice(theme.indexOf('    function renderPersonal()'), theme.indexOf('    function syncPersonal('))}
            renderPersonal();`);
        const counts = [...doc.querySelectorAll('.monet-track-plays')];
        check('personal ranking shows public counts including a real zero', counts[0].textContent === (1234567890).toLocaleString() && counts[1].textContent === '0');
        check('missing count is explicit and never fabricated', counts[2].textContent === '—' && counts[2].getAttribute('aria-label').includes('unavailable'));
        check('counts are clearly labeled as total Spotify plays', counts[0].getAttribute('aria-label').includes('total plays on Spotify'));
        const firstRow = doc.querySelector('.monet-personal-track'), rankButton = firstRow.querySelector('button');
        check('rank and play share one column with an accessible song label', firstRow.children.length === 4
            && rankButton.contains(firstRow.querySelector('.monet-track-number')) && rankButton.getAttribute('aria-label') === 'Play First ranked');
        check('ranks are visible before interaction', win.getComputedStyle(rankButton.querySelector('.monet-track-number')).visibility === 'visible'
            && win.getComputedStyle(rankButton.querySelector('.monet-personal-play-icon')).visibility === 'hidden');
        rankButton.focus();
        check('keyboard focus swaps the rank for the play icon', win.getComputedStyle(rankButton.querySelector('.monet-track-number')).visibility === 'hidden'
            && win.getComputedStyle(rankButton.querySelector('.monet-personal-play-icon')).visibility === 'visible');
        doc.querySelectorAll('.monet-personal-play')[1].click();
        await new Promise(resolve => requestAnimationFrame(resolve));
        check('the shared rank control plays its own ranked song', win.playedPersonal?.index === 1 && !doc.querySelectorAll('.monet-personal-play')[1].disabled);
        rankButton.blur();
        win.eval(`const artistInfo = () => Promise.resolve(null);
            const setData = (node,key,value) => {if(node && node.dataset[key] !== String(value)) node.dataset[key]=String(value)};
            ${theme.slice(theme.indexOf('    function artistLetterboxBounds('), theme.indexOf('    function syncArtist()'))}
            window.checkArtistArtwork = syncArtistArtwork;`);
        const artistPage = doc.querySelector('[data-testid="artist-page"]');
        const personalSection = doc.querySelector('.monet-personal');
        photo.style.backgroundImage = 'url("/monet-mist.jpg")';
        win.checkArtistArtwork(artistPage, hero, personalSection, photo);
        check('artist photograph continues behind personal tracks', artistPage.dataset.monetArtistArtwork === '1'
            && parseFloat(artistPage.style.getPropertyValue('--monet-artist-artwork-height')) > hero.offsetHeight);
        check('extended photograph fades without covering controls', win.getComputedStyle(artistPage, '::before').maskImage.includes('linear-gradient')
            && win.getComputedStyle(artistPage, '::before').pointerEvents === 'none');
        photo.style.backgroundImage = 'url("/monet-smoke.jpg")';
        await new Promise(resolve => requestAnimationFrame(resolve));
        check('reused artist background updates to the new photograph', artistPage.style.getPropertyValue('--monet-artist-photo').includes('monet-smoke.jpg'));
        const aboutSection = doc.createElement('section');
        aboutSection.className = 'monet-artist-about'; aboutSection.style.height = '450px';
        personalSection.after(aboutSection); personalSection.style.display = 'none';
        artistPage.dataset.monetArtistView = 'about';
        win.checkArtistArtwork(artistPage, hero, personalSection, photo);
        const aboutHeight = parseFloat(artistPage.style.getPropertyValue('--monet-artist-artwork-height'));
        check('About uses its visible content for the photograph fade', aboutHeight > hero.offsetHeight + 400);
        aboutSection.style.height = '600px';
        await new Promise(resolve => setTimeout(resolve, 80));
        check('loading more biography text updates the fade without a scroll handler', parseFloat(artistPage.style.getPropertyValue('--monet-artist-artwork-height')) > aboutHeight);
        win.eval(`const element = (tag, cls, text) => {const node=document.createElement(tag);node.className=cls||'';node.textContent=text||'';return node};
            const nativeHistory = {push:path=>{window.biographyRoute=path}};
            ${theme.slice(theme.indexOf('    function spotifyLink('), theme.indexOf('    function picture('))}
            ${theme.slice(theme.indexOf('    function appendArtistBiography('), theme.indexOf('    function artistInfo('))}
            window.checkBiography = appendArtistBiography;`);
        const bio = doc.createElement('article'); bio.className = 'monet-artist-biography'; aboutSection.append(bio);
        win.checkBiography(bio, '<p>With <a href="spotify:artist:abcd" onclick="window.bad=1">First artist</a> and <a href="https://open.spotify.com/artist/efgh?si=example">Second artist</a>.</p><p><a href="https://example.com" onmouseover="window.bad=1">Official site</a> <a href="javascript:alert(1)">Plain label</a></p><script>window.bad=1</script><img src="invalid" onerror="window.bad=1">');
        const bioLinks = [...bio.querySelectorAll('a')];
        check('biography preserves safe artist and website links', bioLinks.length === 3 && bioLinks[0].getAttribute('href') === '/artist/abcd'
            && bioLinks[1].getAttribute('href') === '/artist/efgh' && bioLinks[2].rel === 'noopener noreferrer');
        check('biography never attaches remote handlers or active markup', !bio.querySelector('script,img,[onclick],[onmouseover]')
            && !win.bad && bio.textContent.includes('Plain label') && bio.querySelectorAll('p').length === 2);
        bioLinks[0].click();
        check('biography artist links use native navigation', win.biographyRoute === '/artist/abcd');
        check('biography links are underlined as well as highlighted', win.getComputedStyle(bioLinks[0]).textDecorationLine.includes('underline')
            && win.getComputedStyle(bioLinks[0]).color !== win.getComputedStyle(bio).color);
        personalSection.style.display = ''; aboutSection.remove(); artistPage.dataset.monetArtistView = 'overview';
        const moreContent = doc.createElement('div');
        moreContent.innerHTML = '<section style="height:180px">Related artists</section>';
        personalSection.after(moreContent); personalSection.style.display = 'none';
        artistPage.dataset.monetArtistView = 'more';
        win.checkArtistArtwork(artistPage, hero, moreContent, photo);
        const moreHeight = parseFloat(artistPage.style.getPropertyValue('--monet-artist-artwork-height'));
        check('More continues the photograph behind its visible sections', moreHeight > hero.offsetHeight + 180);
        moreContent.firstElementChild.style.height = '400px';
        await new Promise(resolve => setTimeout(resolve, 80));
        check('More background follows sections that finish loading later', parseFloat(artistPage.style.getPropertyValue('--monet-artist-artwork-height')) > moreHeight);
        moreContent.firstElementChild.style.height = '4000px';
        await new Promise(resolve => setTimeout(resolve, 80));
        const moreFadeEnd = parseFloat(artistPage.style.getPropertyValue('--monet-artist-artwork-height'));
        const heroEnd = hero.getBoundingClientRect().bottom - artistPage.getBoundingClientRect().top;
        check('a long More page keeps the same bounded photograph fade', Math.abs(moreFadeEnd - heroEnd - 700) <= 1);
        const pendingPhotos = new Map();
        win.artistPhotoCrop = key => new Promise(resolve => pendingPhotos.set(key, resolve));
        photo.style.backgroundImage = 'url("/old-letterbox.jpg")';
        await new Promise(resolve => requestAnimationFrame(resolve));
        const oldPhoto = photo.style.backgroundImage;
        photo.style.backgroundImage = 'url("/current-letterbox.jpg")';
        await new Promise(resolve => requestAnimationFrame(resolve));
        const currentPhoto = photo.style.backgroundImage;
        pendingPhotos.get(oldPhoto)({top: .15, bottom: .15, width: 2660, height: 1140});
        await new Promise(resolve => requestAnimationFrame(resolve));
        check('an old photo finishing later cannot crop the new artist', artistPage.style.getPropertyValue('--monet-artist-photo-size') === 'cover');
        pendingPhotos.get(currentPhoto)({top: .15, bottom: .15, width: 2660, height: 1140});
        frame.style.width = '900px';
        await new Promise(resolve => setTimeout(resolve, 80));
        const [imageWidth, imageHeight] = artistPage.style.getPropertyValue('--monet-artist-photo-size').split(' ').map(parseFloat);
        const [imageX, imageY] = artistPage.style.getPropertyValue('--monet-artist-photo-position').split(' ').map(parseFloat);
        check('resized artist artwork fills its box with both black margins outside it', imageX <= 0
            && imageX + imageWidth >= artistPage.getBoundingClientRect().width - 1
            && imageY + imageHeight * .15 <= 1 && imageY + imageHeight * .85 >= moreFadeEnd - 1);
        photo.style.backgroundImage = 'url("/normal-portrait.jpg")';
        await new Promise(resolve => requestAnimationFrame(resolve));
        check('switching photographs clears the previous crop before loading', artistPage.style.getPropertyValue('--monet-artist-photo-size') === 'cover'
            && artistPage.style.getPropertyValue('--monet-artist-photo-position') === 'center 35%');
        pendingPhotos.get(photo.style.backgroundImage)(null);
        moreContent.remove(); personalSection.style.display = ''; artistPage.dataset.monetArtistView = 'overview';
        win.checkArtistArtwork();
        check('leaving an artist releases its backdrop and observers', !artistPage.hasAttribute('data-monet-artist-artwork')
            && !photo.hasAttribute('data-monet-artist-backdrop-replaced'));
        const releases = doc.createElement('section');
        releases.dataset.testUri = 'spotify:artist:first'; releases.dataset.monetArtistView = 'releases';
        releases.dataset.monetArtistRelease = 'album';
        const releaseContent = doc.createElement('section'); releaseContent.style.height = '1000px';
        releases.append(releaseContent); doc.body.append(releases);
        const galleries = new Map();
        win.artistGallery = uri => new Promise(resolve => galleries.set(uri, resolve));
        win.checkArtistArtwork(releases, null, releaseContent, null);
        releases.dataset.testUri = 'spotify:artist:second';
        win.checkArtistArtwork(releases, null, releaseContent, null);
        galleries.get('spotify:artist:first')({album:{photo:'url("/old-gallery.jpg")',width:640,height:640,top:0,bottom:0}});
        await new Promise(resolve => requestAnimationFrame(resolve));
        check('an old gallery cannot decorate a different artist after navigation', !releases.style.getPropertyValue('--monet-artist-photo'));
        galleries.get('spotify:artist:second')(Object.fromEntries(['album','single','all'].map(view =>
            [view, {photo:'url("/'+view+'.jpg")',width:426,height:640,top:0,bottom:0}])));
        await new Promise(resolve => requestAnimationFrame(resolve));
        for (const view of ['album', 'single', 'all']) {
            releases.dataset.monetArtistRelease = view;
            win.checkArtistArtwork(releases, null, releaseContent, null);
            check(view + ' releases have their own bounded artist photo without requiring an overview visit',
                releases.dataset.monetArtistArtwork === '1' && releases.dataset.monetArtistPhotoSide === '1'
                && releases.style.getPropertyValue('--monet-artist-photo').includes('/'+view+'.jpg')
                && parseFloat(releases.style.getPropertyValue('--monet-artist-artwork-height')) === 700
                && parseFloat(releases.style.getPropertyValue('--monet-artist-photo-size')) <= 426 * 1.25);
        }
        win.checkArtistArtwork(); releases.remove();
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
        win.checkTopbar(); await new Promise(resolve => setTimeout(resolve, 50));
        check('playlist header leaves adjacent artwork visible before scrolling', trackHeading.dataset.monetStuck === 'false'
            && win.getComputedStyle(trackHeading).boxShadow === 'none');
        playlistScroll.scrollTop = 100; win.checkTopbar(); await new Promise(resolve => setTimeout(resolve, 50));
        check('partway through the cover only the toolbar shrinks', playlistBar.offsetHeight === 52 && trackHeading.dataset.monetStuck === 'false');
        playlistScroll.scrollTop = 500; win.checkTopbar(); await new Promise(resolve => setTimeout(resolve, 50));
        check('playlist column labels stick directly below the compact toolbar', Math.abs(headingGap()) < 1);
        check('stuck playlist heading paints a continuous opaque strip', trackHeading.dataset.monetStuck === 'true'
            && win.getComputedStyle(trackHeading).boxShadow !== 'none'
            && /^rgb\(/.test(win.getComputedStyle(trackHeading).backgroundColor));
        check('full-width header paint does not widen the scroll area', playlistScroll.scrollWidth === playlistScroll.clientWidth);
        check('stuck playlist divider extends with the background', win.getComputedStyle(trackHeading, '::after').boxShadow !== 'none'
            && win.getComputedStyle(trackHeading, '::after').height === '1px'
            && win.getComputedStyle(trackHeading, '::after').pointerEvents === 'none');
        frame.style.width = '540px';
        await new Promise(resolve => requestAnimationFrame(resolve)); win.checkTopbar(); await new Promise(resolve => setTimeout(resolve, 50));
        check('resizing a scrolled playlist keeps the toolbar and labels aligned', Math.abs(headingGap()) < 1
            && playlistScroll.scrollWidth === playlistScroll.clientWidth);
        doc.querySelector('[data-testid="topbar-content"]').replaceChildren(); win.checkTopbar(); await new Promise(resolve => setTimeout(resolve, 50));
        check('labels move to the pane edge when its empty toolbar is hidden', playlistBar.offsetHeight === 0
            && Math.abs(trackHeading.getBoundingClientRect().top - playlistScroll.getBoundingClientRect().top) < 1);
        playlistScroll.scrollTop = 0; win.checkTopbar(); await new Promise(resolve => setTimeout(resolve, 50));
        check('returning to the cover removes the extended sticky strip', trackHeading.dataset.monetStuck === 'false'
            && win.getComputedStyle(trackHeading).boxShadow === 'none');
        const adaptiveCard = doc.createElement('div'); adaptiveCard.dataset.encoreId = 'card';
        adaptiveCard.innerHTML = '<div data-monet-card-play><button>Play</button></div><img data-testid="card-image" data-image-status="loaded" style="opacity:0;animation:fade 10s;transition:opacity 10s">';
        doc.body.append(adaptiveCard);
        // The prepared sheet binds panels to Spotify's version-specific grid
        // classes. Copy the real main panel identity into this fixture.
        let nativePanel = document.querySelector('.main-view-container');
        while (nativePanel && getComputedStyle(nativePanel).gridArea.split('/')[0].trim() !== 'main-view') nativePanel = nativePanel.parentElement;
        check('adaptive panel fixture uses the native main slot', !!nativePanel);
        doc.querySelector('.main-view-container').className += ' ' + nativePanel.className;
        doc.documentElement.dataset.monetPerformance = 'reduced';
        check('reduced mode removes costly panel shadows', win.getComputedStyle(doc.querySelector('.main-view-container')).boxShadow === 'none');
        check('reduced mode leaves loaded artwork visible', win.getComputedStyle(adaptiveCard.querySelector('img')).opacity === '1');
        check('reduced mode removes artwork shadows', win.getComputedStyle(adaptiveCard.querySelector('img')).boxShadow === 'none');
        check('reduced mode skips decorative artwork animation', win.getComputedStyle(adaptiveCard.querySelector('img')).animationName === 'none');
        check('reduced mode keeps play controls available', adaptiveCard.querySelector('button').getClientRects().length > 0);
        doc.documentElement.dataset.monetPerformance = 'full';
        check('full mode restores the richer panel styling', win.getComputedStyle(doc.querySelector('.main-view-container')).boxShadow !== 'none');
    } finally { frame.remove(); }
    return {passed: passed.length, checks: passed};
})();
