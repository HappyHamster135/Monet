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
    } finally { frame.remove(); }
    return {passed: passed.length, checks: passed};
})();
