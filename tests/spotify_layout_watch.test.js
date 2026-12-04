/* Exercise card discovery and deferral in an isolated real renderer. */
(async () => {
    const theme = await fetch('/monet-theme.js').then(r => r.text());
    const frame = document.createElement('iframe');
    frame.style.cssText = 'position:fixed;left:-10000px;top:0;width:900px;height:700px;border:0';
    document.body.append(frame);
    try {
        const win = frame.contentWindow, doc = frame.contentDocument;
        doc.head.innerHTML = '<style>[data-monet-deferred]{content-visibility:hidden;contain-intrinsic-block-size:var(--monet-measured-height)}</style>';
        doc.body.innerHTML = '<main>' + Array.from({length: 400}, (_, i) => '<section data-testid="component-shelf" style="height:80px">Shelf '+i+'<div data-carousel-gridlist-item><div><div><button data-testid="play-button">Play</button></div></div></div></section>').join('') + '</main>';
        const scanned = [], observed = new Set();
        const originalQuery = win.Element.prototype.querySelectorAll;
        win.Element.prototype.querySelectorAll = function(selector) {
            const result = originalQuery.call(this, selector);
            if (selector === '[data-testid="component-shelf"],[data-carousel-gridlist-item]') scanned.push({body: this === doc.body, count: result.length});
            return result;
        };
        const NativeIntersectionObserver = win.IntersectionObserver;
        win.IntersectionObserver = class extends NativeIntersectionObserver {
            observe(node) { observed.add(node); super.observe(node); }
            unobserve(node) { observed.delete(node); super.unobserve(node); }
        };
        win.eval(`const find=(id,parent=document)=>parent.querySelector('[data-testid="'+id+'"]');
            const setData=(node,key,value)=>{if(node&&node.dataset[key]!==String(value))node.dataset[key]=String(value)};
            const syncScrollers=()=>{},syncLayout=()=>{},leaveLibrary=()=>{};
            ${theme.slice(theme.indexOf('    function startLayout()'), theme.indexOf("    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', startLayout"))}
            startLayout();`);
        const settle = () => new Promise(resolve => setTimeout(resolve, 70));
        await settle();
        const initialObserved = observed.size;
        if (doc.querySelectorAll('[data-monet-card-play]').length !== 400) throw Error('Nested play controls lost their styling');
        if (!doc.querySelector('section[data-monet-deferred]')) throw Error('Distant shelves must defer rendering while retaining their children');
        if (doc.querySelector('[data-carousel-gridlist-item][data-monet-deferred]')) throw Error('Nested cards must not be hidden independently');
        const control = doc.createElement('div'); doc.body.append(control);
        for (let i=0;i<12;i++) {
            control.innerHTML = '<div data-testid="player-controls"><button>Play</button></div>';
            await settle();
        }
        const card = doc.createElement('section'); card.dataset.testid='component-shelf';card.style.height='96px';card.textContent='Late shelf';
        const nested=doc.createElement('div');doc.body.append(nested);nested.append(card);
        await settle();
        const lateObserved=observed.has(card);
        const scansBeforeRemoval=scanned.length;
        doc.querySelector('main').remove();
        await settle();
        const remainingObserved=observed.size;
        card.remove(); await settle();
        const result={initialObserved,lateObserved,remainingObserved,finalObserved:observed.size,
            fullPageScans:scanned.filter(s=>s.body).length,cardsVisited:scanned.reduce((sum,s)=>sum+s.count,0),scansBeforeRemoval};
        if(initialObserved!==400||!lateObserved||remainingObserved!==1||observed.size!==0)throw Error('Card observation or cleanup failed: '+JSON.stringify(result));
        return result;
    } finally { frame.remove(); }
})();
