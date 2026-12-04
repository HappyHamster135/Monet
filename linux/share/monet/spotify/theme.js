/* Spotify owns navigation, playback and account data. Monet arranges its real
   controls and hands blank-space drags to the local compositor when available. */
(() => {
    const root = document.documentElement;
    const light = matchMedia('(prefers-color-scheme: dark)');
    root.dataset.monetSpotify = '1';
    const update = () => { root.dataset.monetLight = light.matches ? 'smoke' : 'mist'; };
    light.addEventListener('change', update);
    update();

    // Add named entry points without moving React-owned nodes or replacing its
    // router. The proxies always resolve the current native control at click time.
    const find = (id, parent = document) => parent.querySelector('[data-testid="' + id + '"]');
    // Spotify observes attributes too. Rewriting an unchanged attribute makes
    // its scroll containers measure again, which is expensive during resizing.
    const setData = (node, name, value) => {
        if (node && node.dataset[name] !== String(value)) node.dataset[name] = String(value);
    };
    const library = () => document.querySelector('.YourLibraryX');
    const librarySizeButton = () => library()?.querySelector('header button[data-encore-id="buttonTertiary"]');
    const libraryOpener = () => library()?.querySelector('header button:has(> span > svg)');
    const libraryExpanded = () => {
        const h = library()?.querySelector('header h1');
        // The collapsed rail also keeps a screen-reader-only heading. It is
        // not the expanded library and must not hide the current page.
        return !!h && !h.closest('button,[data-encore-id="visuallyHidden"]');
    };
    let expandWhenReady = false;
    let libraryNavigation = 0;
    function leaveLibrary() {
        expandWhenReady = false;
        const navigation = ++libraryNavigation;
        const collapse = attempt => {
            if (navigation !== libraryNavigation || !libraryExpanded()) return;
            librarySizeButton()?.click();
            // Spotify ignores the minimize action during its opening
            // transition. Honor a quick Home/Browse click once it settles.
            if (attempt < 5) setTimeout(() => collapse(attempt + 1), 120);
        };
        collapse(0);
    }
    function openLibrary() {
        ++libraryNavigation;
        const size = librarySizeButton();
        if (size) { size.click(); return; }
        const open = libraryOpener();
        if (open) {
            expandWhenReady = true;
            const queue = find('control-button-queue');
            if (queue?.getAttribute('aria-pressed') === 'true') {
                // On narrow windows Spotify spends the first Library action
                // dismissing Queue. Finish that change before opening the rail.
                queue.click();
                requestAnimationFrame(() => {
                    if (expandWhenReady && !librarySizeButton()) libraryOpener()?.click();
                });
            } else open.click();
            setTimeout(() => { expandWhenReady = false; }, 1000);
        }
    }
    function entry(id, text, icon, action) {
        const button = document.createElement('button');
        button.type = 'button';
        button.dataset.monetEntry = id;
        button.className = 'monet-nav-entry';
        button.setAttribute('aria-label', text);
        if (icon) {
            const graphic = icon.cloneNode(true);
            graphic.removeAttribute('id');
            graphic.setAttribute('aria-hidden', 'true');
            button.append(graphic);
        }
        const label = document.createElement('span');
        label.textContent = text;
        button.append(label);
        button.addEventListener('click', action);
        return button;
    }
    let observedSidebar = null;
    let sidebarObserver = null;
    let focusReopenedSidebar = false;
    function sidebarCloseButton(panel) {
        // The first button can be the track's More menu. Only use Spotify's
        // explicit panel close control, or its named immersive-view component.
        const close = panel?.querySelector('[data-testid="PanelHeader_CloseButton"] button,button[data-testid="PanelHeader_CloseButton"]');
        const available = button => button && !button.disabled && !button.closest('[inert],[aria-hidden="true"]');
        if (available(close)) return close;
        for (const button of panel?.querySelectorAll('button') || []) {
            if (!available(button)) continue;
            // The alternate PanelHeader uses its pane-collapse glyph instead
            // of the close test id. Match both the glyph and header contract;
            // labels are translated and unrelated menu/expand buttons coexist.
            const paths = [...button.querySelectorAll?.('svg[viewBox="0 0 16 16"] path') || []].map(path => path.getAttribute('d'));
            const hideGlyph = paths.length === 2
                && paths[0] === 'M5.03 10.53a.75.75 0 1 1-1.06-1.06L5.44 8 3.97 6.53a.75.75 0 0 1 1.06-1.06l2 2a.75.75 0 0 1 0 1.06z'
                && paths[1] === 'M1 0a1 1 0 0 0-1 1v14a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1V1a1 1 0 0 0-1-1zm.5 1.5h8v13h-8zm13 13H11v-13h3.5z';
            let fiber = button[Object.keys(button).find(key => key.startsWith('__reactFiber$'))];
            for (let depth = 0; fiber && depth < 32; depth++, fiber = fiber.return) {
                if ([fiber.type, fiber.elementType, fiber.type?.type].some(type => type?.displayName === 'CollapseButton'))
                    return button;
                if (hideGlyph && fiber.memoizedProps?.panel !== undefined && fiber.memoizedProps?.panelLinkRef
                        && typeof fiber.memoizedProps?.onClose === 'function') return button;
                if (fiber.stateNode === panel) break;
            }
        }
        return null;
    }
    function sidebarState() {
        const panel = document.getElementById('Desktop_PanelContainer_Id');
        let sidebar = panel;
        while (sidebar?.parentElement && !sidebar.parentElement.hasAttribute('data-right-sidebar-hidden'))
            sidebar = sidebar.parentElement;
        if (!sidebar?.parentElement?.hasAttribute('data-right-sidebar-hidden')) return {};
        // Spotify keeps the collapsed content mounted but inert. Resolve its
        // one remaining native button without depending on translated labels.
        const collapsed = !!panel.closest('[inert]');
        const openers = collapsed ? [...sidebar.querySelectorAll('button')]
            .filter(button => !button.closest('[inert],[aria-hidden="true"]')) : [];
        return {panel, sidebar, shell: sidebar.parentElement, opener: openers.length === 1 ? openers[0] : null};
    }
    function syncRightSidebar() {
        const {panel, sidebar, shell, opener} = sidebarState();
        const profile = find('user-widget-link');
        let button = document.querySelector('[data-monet-sidebar-open]');
        if (!button && profile && sidebar) {
            button = document.createElement('button');
            button.type = 'button'; button.dataset.monetSidebarOpen = '1'; button.hidden = true;
            button.setAttribute('aria-controls', 'Desktop_PanelContainer_Id');
            button.setAttribute('aria-expanded', 'false');
            const icon = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
            icon.setAttribute('viewBox', '0 0 24 24'); icon.setAttribute('aria-hidden', 'true');
            const path = document.createElementNS(icon.namespaceURI, 'path');
            path.setAttribute('d', 'M5 4h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2Zm10 0v16M11 9l-3 3 3 3M8 12h5');
            icon.append(path); button.append(icon);
            button.addEventListener('click', () => {
                const current = sidebarState();
                if (!current.opener) return;
                focusReopenedSidebar = true;
                current.opener.click();
            });
            profile.before(button);
        }
        if (sidebar !== observedSidebar) {
            sidebarObserver?.disconnect();
            observedSidebar = sidebar || null;
            if (sidebar) {
                sidebarObserver = new MutationObserver(syncRightSidebar);
                sidebarObserver.observe(sidebar, {attributes: true, subtree: true, attributeFilter: ['inert']});
            }
        }
        // Remove the rail only when its replacement control is available.
        // Unknown native panel structures retain Spotify's original behavior.
        const hidden = !!opener && !!button?.isConnected;
        for (const old of document.querySelectorAll('[data-monet-right-collapsed="true"]')) {
            if (old !== shell) setData(old, 'monetRightCollapsed', false);
        }
        setData(shell, 'monetRightCollapsed', hidden);
        if (button) {
            button.hidden = !hidden;
            if (opener) {
                const label = opener.getAttribute('aria-label') || 'Show right sidebar';
                if (button.title !== label) {
                    button.title = label; button.setAttribute('aria-label', label);
                }
            }
        }
        if (focusReopenedSidebar && panel && !panel.closest('[inert]')) {
            focusReopenedSidebar = false;
            panel.focus({preventScroll: true});
        }
        syncPanelPreferences();
    }
    // Use the client's existing router: no page reload, duplicated account
    // data or replacement playback controls. This adapter is version-pinned
    // by the installer; if it is unavailable the original artist page stays.
    let nativeHistory = null;
    let nativePlatform = null;
    function nativeAPI(name) {
        try {
            const registry = nativePlatform?.getRegistry();
            const key = [...(registry?._map?.keys() || [])].find(key => key.description === name);
            return key ? registry.resolve(key) : null;
        } catch { return null; }
    }
    let freshShuffleAttached = false;
    function attachFreshShuffle() {
        const player = nativeAPI('PlayerAPI');
        if (!player?.getEvents || typeof crypto?.randomUUID !== 'function') return false;
        const fresh = event => {
            const {action, context, options} = event.data || {};
            // A new playlist shuffle should not reuse its previous session's
            // deterministic order. Spotify still supplies Smart Shuffle picks,
            // restrictions and queue management. Explicit track clicks stay exact.
            if (action === 'play' && /^spotify:playlist:[a-zA-Z0-9]+$/.test(context?.uri)
                    && options?.shuffle === true && !options.skipTo)
                options.sessionId = crypto.randomUUID();
        };
        const events = player.getEvents();
        events.addListener('action', fresh);
        window.addEventListener('beforeunload', () => events.removeListener('action', fresh), {once: true});
        return true;
    }
    let videoVolumeAttached = false;
    function attachVideoVolume() {
        const playback = nativeAPI('PlaybackAPI'), player = nativeAPI('PlayerAPI');
        const connect = nativeAPI('ConnectDevicesAPI'), video = nativeAPI('VideoAPI')?._player;
        if (!playback?.getVolume || !player?.getState || !connect?.getActiveDevice
                || !video?.getVolume || !video?.setVolume || !video?.addListener) return false;
        // The desktop video engine can retain its pre-transfer volume while
        // PlaybackAPI (and the visible slider) already refer to this computer.
        // Reconcile the two native volume values; preserve Spotify's volume
        // curve, normalization, mute handling and the user's actual setting.
        let queued = false, running = false, disposed = false, revision = 0, identity = '';
        const eligible = () => {
            const item = player.getState()?.item;
            return playback._isLocal === true && connect.getActiveDevice()?.isLocal === true
                && item?.type === 'track' && item.mediaType === 'video';
        };
        const schedule = () => {
            revision++;
            if (disposed || queued || running) return;
            queued = true;
            requestAnimationFrame(async () => {
                queued = false;
                if (disposed || !eligible()) return;
                running = true;
                const current = revision;
                try {
                    const volume = await playback.getVolume();
                    const actual = await video.getVolume();
                    if (!disposed && current === revision && eligible()
                            && Number.isFinite(volume) && volume >= 0 && volume <= 1
                            && Number.isFinite(actual) && Math.abs(actual - volume) > 1 / 65535)
                        await video.setVolume(volume);
                } catch { /* Retain native playback if this SDK is unavailable. */ }
                finally {
                    running = false;
                    if (!disposed && revision !== current) schedule();
                }
            });
        };
        const transition = () => {
            const state = player.getState();
            const next = [state?.playbackId, state?.item?.uri, connect.getActiveDevice()?.isLocal].join(':');
            if (next !== identity) { identity = next; schedule(); }
        };
        const listeners = [
            [playback.getEvents(), 'volume', schedule],
            [playback.getEvents(), 'muted_changed', schedule],
            [player.getEvents(), 'update', transition],
            [connect.getEvents(), 'update', transition],
            [video, 'STATE_CHANGED', schedule],
            [video, 'VOLUME_CHANGED', schedule]
        ];
        for (const [events, name, handler] of listeners) events.addListener(name, handler);
        window.addEventListener('beforeunload', () => {
            disposed = true;
            for (const [events, name, handler] of listeners) events.removeListener(name, handler);
        }, {once: true});
        transition();
        return true;
    }
    function propsFor(node, name) {
        let fiber = node?.[Object.keys(node).find(key => key.startsWith('__reactFiber$'))];
        for (let depth = 0; fiber && depth < 80; depth++, fiber = fiber.return) {
            if (fiber.memoizedProps?.[name]) return fiber.memoizedProps[name];
        }
        return null;
    }
    // Keep layout choices in Spotify's account-scoped storage. Its startup
    // policy can reopen Now Playing even after the user explicitly hides it.
    const panelKey = 'monet.panel-layout.v1';
    const panelFields = {
        'left-sidebar-state': 'leftState',
        'left-sidebar-default-state-width': 'leftWidth',
        'left-sidebar-expanded-state-width': 'expandedWidth',
        'panel-width': 'rightWidth'
    };
    let panelStore = null, panelPrefs = null, panelVisibilityRestored = false, libraryStateRestored = false;
    const panelsRestored = new Set();
    let panelRestoring = false, panelIntentUntil = 0;
    let panelContentTimer = 0;
    let panelNavigation = 0;
    let panelPlaybackAttached = false;
    let panelGuard = null;
    function syncPanelGuard(panel) {
        // Use the same guard registry as Spotify's registerPanelSendGuard hook.
        // Reject automatic Now Playing transitions before React opens/resizes
        // the pane; user buttons and other native guards keep their behavior.
        let fiber = panel?.[Object.keys(panel).find(key => key.startsWith('__reactFiber$'))];
        let guards = null;
        for (let depth = 0; fiber && depth < 256; depth++, fiber = fiber.return) {
            const value = fiber.memoizedProps?.value;
            if (!Array.isArray(value) || value[2]?.config?.id !== 'RightPanelState'
                    || typeof value[1]?.send !== 'function') continue;
            guards = value[0]?.context?.sendGuards;
            break;
        }
        if (!guards || typeof guards !== 'object' || !Object.isExtensible(guards)) guards = null;
        if (panelGuard?.guards === guards) return !!guards;
        panelGuard?.dispose();
        panelGuard = null;
        if (!guards) return false;
        const key = 'monet-preserve-closed-panel';
        const previous = guards[key];
        const guard = ({event, currentPanel, nextPanel}) => {
            if (previous && !previous({event, currentPanel, nextPanel})) return false;
            return !(panelPrefs?.rightHidden && currentPanel === 'disabled' && nextPanel === 'now_playing_view'
                && ['play_click', 'playback_autoplay', 'playback_autoplay_context_changed'].includes(event?.type)
                && event?.playerState?.item?.type !== 'ad');
        };
        guards[key] = guard;
        panelGuard = {guards, dispose() {
            if (guards[key] !== guard) return;
            if (previous) guards[key] = previous;
            else delete guards[key];
        }};
        return true;
    }
    window.addEventListener('beforeunload', () => panelGuard?.dispose(), {once: true});
    function cancelPanelNavigation() { ++panelNavigation; }
    function attachPanelPlayback() {
        const events = nativeAPI('PlayerAPI')?.getEvents?.();
        if (!events?.addListener) return false;
        const play = event => {
            // Starting a context can reopen Now Playing without navigating.
            // Resume, pause and automatic track changes keep the current pane.
            if (event.data?.action === 'play') restorePanelsAfterNavigation();
        };
        events.addListener('action', play);
        window.addEventListener('beforeunload', () => events.removeListener('action', play), {once: true});
        return true;
    }
    function restorePanelsAfterNavigation() {
        const navigation = ++panelNavigation;
        if (panelGuard) {
            libraryStateRestored = false;
            syncPanelPreferences();
            return;
        }
        // Native navigation and playback starts can reopen a pane afterward.
        // Compatibility fallback if this client lacks the native guard contract.
        // Bound retries to the transition, and cancel on explicit panel input.
        for (const delay of [0, 120, 400, 1000]) setTimeout(() => {
            if (navigation !== panelNavigation || panelContentTimer) return;
            panelVisibilityRestored = false;
            libraryStateRestored = false;
            syncPanelPreferences();
        }, delay);
    }
    const validPanelValue = (name, value) => Number.isFinite(value) && (name === 'leftState'
        ? [0, 1, 2].includes(value) : value >= 72 && value <= 1600);
    function savePanelPreferences() {
        if (panelStore && panelPrefs) {
            try { panelStore.setItem(panelKey, {...panelPrefs}); } catch { /* Storage can be unavailable. */ }
        }
    }
    function rememberLibraryState() {
        // Spotify deliberately saves DEFAULT while the full Library is open.
        // Read the rendered state too, so an explicit expansion survives restart.
        requestAnimationFrame(() => requestAnimationFrame(() => {
            if (!panelStore || !panelPrefs || panelRestoring) return;
            const state = libraryExpanded() ? 2 : panelStore.getItem('left-sidebar-state');
            if (validPanelValue('leftState', state) && panelPrefs.leftState !== state) {
                panelPrefs.leftState = state; savePanelPreferences();
            }
        }));
    }
    function panelResizers() {
        return [...document.querySelectorAll('[data-testid="LayoutResizer__resize-bar"]')].map(node => {
            let fiber = node[Object.keys(node).find(key => key.startsWith('__reactFiber$'))];
            for (let depth = 0; fiber && depth < 12; depth++, fiber = fiber.return) {
                const props = fiber.memoizedProps;
                if (typeof props?.onResize === 'function' && Number.isFinite(props.size) && props.placement)
                    return {node, props};
            }
            return null;
        }).filter(Boolean);
    }
    function syncPanelPreferences() {
        if (panelRestoring) return;
        const api = nativeAPI('LocalStorageAPI');
        const state = sidebarState();
        if (!api?.getItem || !api?.setItem || !state.panel || !library()) return;
        if (!panelStore) {
            let saved;
            try { saved = api.getItem(panelKey); } catch { return; }
            panelStore = api;
            panelPrefs = {version: 1};
            for (const [key, name] of Object.entries(panelFields)) {
                const value = saved?.version === 1 && validPanelValue(name, saved[name]) ? saved[name] : api.getItem(key);
                if (validPanelValue(name, value)) panelPrefs[name] = value;
            }
            panelPrefs.rightHidden = saved?.version === 1 && typeof saved.rightHidden === 'boolean'
                ? saved.rightHidden : !!state.panel.closest('[inert]');
            savePanelPreferences();
            // Only explicit interactions update the saved sizes. Window-size
            // clamps and Spotify's automatic startup changes are temporary.
            api.getEvents?.().addListener('update', event => {
                if (panelRestoring || performance.now() > panelIntentUntil) return;
                const {key, value} = event.data || {};
                const name = panelFields[key];
                if (name && validPanelValue(name, value)) {
                    panelPrefs[name] = value;
                    savePanelPreferences();
                }
            });
        }
        syncPanelGuard(state.panel);
        const resizers = panelsRestored.has('inline-end') && panelsRestored.has('inline-start') ? [] : panelResizers();
        if (resizers.length) {
            panelRestoring = true;
            for (const {node, props} of resizers) {
                if (panelsRestored.has(props.placement)) continue;
                panelsRestored.add(props.placement);
                const left = props.placement === 'inline-end';
                const width = left ? panelPrefs.leftState === 1 ? 72 : panelPrefs.leftWidth : panelPrefs.rightWidth;
                if (!Number.isFinite(width) || Math.abs(props.size - width) < 1) continue;
                const input = node.querySelector('input');
                const size = left ? width : Math.max(Number(input?.min) || 280, Math.min(Number(input?.max) || 1600, width));
                props.onResize(size);
            }
            panelRestoring = false;
        }
        if (!libraryStateRestored && panelPrefs.leftState === 1) {
            if (api.getItem('left-sidebar-state') !== 1) api.setItem('left-sidebar-state', 1);
            libraryStateRestored = true;
        }
        if (!libraryStateRestored && librarySizeButton()) {
            libraryStateRestored = true;
            if (panelPrefs.leftState === 2 && !libraryExpanded()) {
                // Expansion is a native view state, not just a wider sidebar.
                // Restore it through the same control used by the Library tab.
                if (Number.isFinite(panelPrefs.expandedWidth))
                    api.setItem('left-sidebar-expanded-state-width', panelPrefs.expandedWidth);
                librarySizeButton().click();
            }
        }
        const hidden = !!state.panel.closest('[inert]');
        // Restore at startup and route transitions, never continually. The same
        // pane hosts Connect/Queue, and explicit input cancels route restoration.
        if (!panelVisibilityRestored && !panelContentTimer) {
            if (panelPrefs.rightHidden === hidden) {
                panelVisibilityRestored = true;
                return;
            }
            const button = hidden ? state.opener : sidebarCloseButton(state.panel);
            if (button) {
                panelVisibilityRestored = true;
                panelRestoring = true;
                button.click();
                requestAnimationFrame(() => { panelRestoring = false; });
            }
        }
    }
    document.addEventListener('pointerdown', event => {
        if (event.isTrusted && event.target.closest?.('[data-testid="LayoutResizer__resize-bar"]')) panelIntentUntil = Infinity;
    }, true);
    for (const name of ['pointerup', 'pointercancel']) document.addEventListener(name, () => {
        if (panelIntentUntil === Infinity) {
            panelIntentUntil = performance.now() + 800;
            rememberLibraryState();
        }
    }, true);
    document.addEventListener('keydown', event => {
        if (event.isTrusted && event.target.closest?.('[data-testid="LayoutResizer__resize-bar"]')) {
            panelIntentUntil = performance.now() + 800;
            rememberLibraryState();
        }
    }, true);
    document.addEventListener('click', event => {
        if (!event.isTrusted || !panelPrefs) return;
        const button = event.target.closest?.('button');
        if (!button) return;
        const state = sidebarState();
        const hidden = !!state.panel?.closest('[inert]');
        const opener = button === state.opener || button.matches('[data-monet-sidebar-open]');
        const closer = !hidden && button === sidebarCloseButton(state.panel);
        const contentAction = button === find('control-button-queue') || button === find('cover-art-button')
            || button.getAttribute('aria-describedby')?.split(/\s+/).includes('connect-message-nudge');
        if (opener || closer) {
            panelPrefs.rightHidden = closer;
            savePanelPreferences();
        }
        if (contentAction) {
            // Queue and cover-art controls can switch, open or hide the pane.
            // Save their result after the native transition, without fighting it.
            clearTimeout(panelContentTimer);
            panelContentTimer = setTimeout(() => {
                panelContentTimer = 0;
                const panel = sidebarState().panel;
                if (panel) {
                    panelPrefs.rightHidden = !!panel.closest('[inert]');
                    savePanelPreferences();
                }
            }, 350);
        }
        const libraryAction = button.closest('.YourLibraryX header,[data-monet-entry="library"]')
            || button === find('home-button') || button.dataset.monetEntry === 'browse';
        if (opener || closer || contentAction || libraryAction) {
            cancelPanelNavigation();
            panelVisibilityRestored = true;
            panelIntentUntil = performance.now() + 1000;
        }
        if (libraryAction) rememberLibraryState();
    }, true);
    const nativeScrollers = new WeakMap();
    function scrollerFor(host) {
        const cached = nativeScrollers.get(host);
        if (cached && !cached.state().destroyed) return cached;
        // Use the existing OverlayScrollbars instance, never create a second
        // scroller or move React-owned children. As with propsFor, an unknown
        // native component simply retains Spotify's own behavior.
        let fiber = host[Object.keys(host).find(key => key.startsWith('__reactFiber$'))];
        for (let depth = 0; fiber && depth < 6; depth++, fiber = fiber.return) {
            let hook = fiber.memoizedState;
            for (let index = 0; hook && index < 24; index++, hook = hook.next) {
                const instance = hook.memoizedState?.current;
                if (typeof instance?.options !== 'function' || typeof instance?.elements !== 'function'
                        || typeof instance?.state !== 'function' || typeof instance?.update !== 'function') continue;
                if (instance.elements().host !== host || instance.state().destroyed) continue;
                nativeScrollers.set(host, instance);
                return instance;
            }
        }
        return null;
    }
    function syncScrollers(refresh = false) {
        for (const host of document.querySelectorAll('[data-overlayscrollbars]')) {
            try {
                const instance = scrollerFor(host);
                const debounce = instance?.options().update?.debounce;
                if (!debounce || typeof debounce !== 'object' || Array.isArray(debounce)) continue;
                // A trailing 100ms timeout never fires during a continuous
                // corner drag. RAF plus a max wait keeps both resize and zoom
                // updates live. Leave mutation/event policy and scrolling alone.
                const live = value => Array.isArray(value) && value[0] === 0 && value[1] === 32;
                if (!live(debounce.resize) || !live(debounce.env))
                    instance.options({update: {debounce: {resize: [0, 32], env: [0, 32]}}});
                if (refresh) instance.update();
            } catch { nativeScrollers.delete(host); }
        }
    }
    let nativeMenuAlignment = null;
    function alignNativeMenu() {
        const button = find('top-bar-back-button');
        const control = nativeAPI('ControlMessageAPI');
        if (!button || !control?.setTitlebarHeight) return;
        if (nativeMenuAlignment?.control !== control) {
            nativeMenuAlignment?.dispose();
            const original = control.setTitlebarHeight;
            const zoomAPI = nativeAPI('ZoomAPI');
            let observed = null, lastHeight = 0, zoom = 1, ratio = 0, pendingZoom = null;
            // The menu is native: its height uses unzoomed device-independent
            // pixels, while DOM measurements use CSS pixels. Spotify's zoom
            // level advances in hundredths of a 1.2 scale step.
            const refreshZoom = () => {
                if (pendingZoom) return pendingZoom;
                const currentRatio = window.devicePixelRatio;
                if (ratio === currentRatio) return Promise.resolve();
                pendingZoom = Promise.resolve().then(() => zoomAPI?.getZoomLevel()).then(level => {
                    zoom = Number.isFinite(level) ? Math.pow(1.2, level / 100) : 1;
                    ratio = currentRatio;
                }).catch(() => { ratio = 0; }).finally(() => { pendingZoom = null; });
                return pendingZoom;
            };
            const alignedHeight = fallback => refreshZoom().then(() => {
                const current = find('top-bar-back-button');
                const bounds = current?.getBoundingClientRect();
                // Native controls center on whole DIP coordinates; an even
                // height avoids rounding the midpoint upward at fractional zoom.
                const height = bounds?.height > 0 ? 2 * Math.round((bounds.y + bounds.height / 2) * zoom) : fallback;
                if (!Number.isFinite(height) || height <= 0 || height === lastHeight) return;
                lastHeight = height;
                return Promise.resolve().then(() => original.call(control, height)).catch(error => {
                    lastHeight = 0; throw error;
                });
            });
            // Spotify sends its stock height again after startup and zoom.
            // Normalize those requests at the same boundary so they cannot
            // undo an earlier alignment. No polling or competing height loop.
            control.setTitlebarHeight = alignedHeight;
            const observer = new ResizeObserver(() => { alignedHeight().catch(() => {}); });
            observer.observe(document.body);
            nativeMenuAlignment = {control, align(current) {
                if (observed !== current) {
                    if (observed) observer.unobserve(observed);
                    observed = current; observer.observe(current);
                }
                alignedHeight().catch(() => {});
            }, dispose() {
                observer.disconnect();
                if (control.setTitlebarHeight === alignedHeight) control.setTitlebarHeight = original;
            }};
        }
        nativeMenuAlignment.align(button);
    }
    const artistChoices = new Map();
    function releaseFilter(page) {
        for (const button of page.querySelectorAll('[role="combobox"]')) {
            let fiber = button[Object.keys(button).find(key => key.startsWith('__reactFiber$'))];
            for (let depth = 0; fiber && depth < 24; depth++, fiber = fiber.return) {
                const props = fiber.memoizedProps;
                if (typeof props?.onSelect === 'function' && Array.isArray(props.options)
                        && ['all', 'ALBUM', 'SINGLE'].every(key => props.options.some(option => option.key === key))) return props;
            }
        }
        return null;
    }
    function selectRelease(page, release) {
        const filter = releaseFilter(page);
        const option = filter?.options.find(option => option.key.toLowerCase() === release);
        if (!option) return false;
        if (filter.selected?.key !== option.key) filter.onSelect(option.key);
        return true;
    }
    const releaseIndexes = new Map();
    const releaseSearches = new WeakMap();
    const normalizeRelease = value => String(value || '').normalize('NFKD').replace(/\p{M}/gu, '').toLocaleLowerCase();
    function releaseIndex(uri) {
        if (releaseIndexes.has(uri)) return releaseIndexes.get(uri);
        const pending = (async () => {
            const albums = new Map();
            let offset = 0, total = Infinity;
            while (offset < total) {
                const result = await nativePlatform.getGraphQLLoader()({name: 'queryArtistDiscographyAll', operation: 'query',
                    sha256Hash: '5e07d323febb57b4a56a42abbf781490e58764aa45feb6e3dc0591564fc56599', value: null},
                    {uri, offset, limit: 100, order: 'DATE_DESC'});
                const group = result?.data?.artistUnion?.discography?.all;
                if (!Array.isArray(group?.items) || !Number.isFinite(group.totalCount)) throw Error('Release list unavailable');
                total = group.totalCount;
                if (!group.items.length && offset < total) throw Error('Incomplete release list');
                for (const item of group.items) {
                    // Match the native discography's representative of each release.
                    const album = item.releases?.items?.[0];
                    if (/^spotify:album:[a-zA-Z0-9]+$/.test(album?.uri)) albums.set(album.uri, album);
                }
                offset += group.items.length;
            }
            return [...albums.values()];
        })();
        releaseIndexes.set(uri, pending);
        pending.catch(() => { if (releaseIndexes.get(uri) === pending) releaseIndexes.delete(uri); });
        if (releaseIndexes.size > 20) releaseIndexes.delete(releaseIndexes.keys().next().value);
        return pending;
    }
    function syncReleaseSearch(page, uri, release, history) {
        const toolbar = [...page.children].find(node => node.querySelector(':scope > [role="combobox"]'));
        if (!toolbar) return;
        setData(toolbar, 'monetReleaseToolbar', '1');
        let state = releaseSearches.get(page);
        if (!state || state.uri !== uri || !state.input.isConnected) {
            state?.observer.disconnect(); state?.field.remove(); state?.results.remove();
            const field = element('label', 'monet-release-search');
            const caption = element('span', '', 'Search releases');
            const input = document.createElement('input');
            input.type = 'search'; input.placeholder = 'Search releases'; input.autocomplete = 'off';
            input.setAttribute('aria-label', 'Search this artist’s releases');
            field.append(caption, input);
            toolbar.insertBefore(field, toolbar.querySelector('[role="combobox"]'));
            const results = element('section', 'monet-release-results'); results.hidden = true;
            results.setAttribute('aria-label', 'Matching releases'); toolbar.after(results);
            state = {uri, field, input, results, data: null, pending: false, error: false, key: ''};
            releaseSearches.set(page, state);
            // Native sorting changes text nodes, and switching list/grid changes
            // the icon. Observe only this toolbar, not every playback text update.
            let scheduled = false;
            state.observer = new MutationObserver(() => {
                if (scheduled) return;
                scheduled = true;
                requestAnimationFrame(() => {
                    scheduled = false;
                    if (page.isConnected && releaseSearches.get(page) === state) syncArtist();
                });
            });
            state.observer.observe(toolbar, {childList: true, characterData: true, subtree: true,
                attributes: true, attributeFilter: ['aria-expanded', 'aria-label', 'd']});
            input.addEventListener('input', () => { state.key = ''; syncArtist(); });
            input.addEventListener('keydown', event => {
                if (event.key === 'Escape') { input.value = ''; state.key = ''; syncArtist(); }
            });
        }
        const query = normalizeRelease(state.input.value.trim());
        setData(page, 'monetReleaseSearching', !!query);
        state.results.hidden = !query;
        if (!query) { state.key = ''; return; }
        if (!state.data && !state.pending && !state.error) {
            state.pending = true;
            releaseIndex(uri).then(data => { state.data = data; }, () => { state.error = true; }).finally(() => {
                state.pending = false;
                if (page.isConnected && releaseSearches.get(page) === state) { state.key = ''; syncArtist(); }
            });
        }
        // Read the current native sort context without subscribing a second UI.
        let sort = {by: 'DATE', order: 'desc'};
        let fiber = toolbar[Object.keys(toolbar).find(key => key.startsWith('__reactFiber$'))];
        for (let depth = 0; fiber && depth < 30; depth++, fiber = fiber.return) {
            if (fiber.memoizedProps?.value?.sortState) { sort = fiber.memoizedProps.value.sortState; break; }
        }
        const view = propsFor(toolbar.querySelector('[aria-controls="sort-and-view-picker"]'), 'displayMode') || 'list';
        setData(state.results, 'monetReleaseView', view);
        const key = JSON.stringify([query, release, sort.by, sort.order, view, state.data?.length, state.error]);
        if (state.key === key) return;
        state.key = key; state.results.replaceChildren();
        const status = element('p', 'monet-release-search-status'); status.setAttribute('role', 'status');
        state.results.append(status);
        if (!state.data) {
            status.textContent = state.error ? 'Couldn’t search releases.' : 'Searching releases…';
            if (state.error) {
                const retry = element('button', 'monet-release-toggle', 'Try again'); retry.type = 'button';
                retry.addEventListener('click', () => { state.error = false; state.key = ''; syncArtist(); });
                state.results.append(retry);
            }
            return;
        }
        const words = query.split(/\s+/);
        const matches = state.data.filter(album => (release === 'all' || album.type.toLowerCase() === release)
            && words.every(word => normalizeRelease(album.name + ' ' + (album.date?.year || '')).includes(word)));
        const direction = sort.order === 'asc' ? 1 : -1;
        matches.sort((a, b) => direction * (sort.by === 'NAME'
            ? a.name.localeCompare(b.name) : String(a.date?.isoString || '').localeCompare(b.date?.isoString || '')));
        status.textContent = matches.length ? matches.length + (matches.length === 1 ? ' release' : ' releases') : 'No releases match your search.';
        const list = element('div', 'monet-release-search-list'); state.results.append(list);
        for (const album of matches) {
            const link = element('a', 'monet-release-result'); link.href = '/album/' + album.uri.split(':')[2];
            const image = document.createElement('img'); image.alt = ''; image.loading = 'lazy';
            image.src = album.coverArt?.sources?.find(image => image.width === 300)?.url || album.coverArt?.sources?.[0]?.url || '';
            const text = element('div', ''); text.append(element('strong', '', album.name),
                element('span', '', [album.type === 'SINGLE' ? 'Single / EP' : 'Album', album.date?.year,
                    album.tracks?.totalCount ? album.tracks.totalCount + (album.tracks.totalCount === 1 ? ' track' : ' tracks') : ''].filter(Boolean).join(' · ')));
            link.append(image, text);
            link.addEventListener('click', event => {
                if (event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
                event.preventDefault(); history.push(link.getAttribute('href'));
            });
            list.append(link);
        }
    }
    function historyFor(node) {
        if (nativeHistory) return nativeHistory;
        let fiber = node?.[Object.keys(node).find(key => key.startsWith('__reactFiber$'))];
        for (let depth = 0; fiber && depth < 256; depth++, fiber = fiber.return) {
            const value = fiber.memoizedProps?.value;
            if (typeof value?.getHistory !== 'function') continue;
            const history = value.getHistory();
            if (typeof history?.push === 'function' && typeof history?.listen === 'function') {
                nativePlatform = value;
                nativeHistory = history;
                history.listen(() => {
                    restorePanelsAfterNavigation();
                    requestAnimationFrame(syncLayout);
                });
                return history;
            }
        }
        return null;
    }
    function artistLetterboxBounds(pixels, width, height) {
        const matte = row => {
            for (let x = 0; x < width; x++) {
                const i = (row * width + x) * 4;
                if (pixels[i] > 8 || pixels[i + 1] > 8 || pixels[i + 2] > 8 || pixels[i + 3] < 250) return false;
            }
            return true;
        };
        let top = 0, bottom = 0;
        while (top < height / 4 && matte(top)) top++;
        while (bottom < height / 4 && matte(height - 1 - bottom)) bottom++;
        // Only paired, nearly identical solid margins qualify. A dark portrait
        // or sky with detail must retain its original framing.
        if (top < height * .025 || bottom < height * .025 || top >= height / 4 || bottom >= height / 4
                || Math.abs(top - bottom) > Math.max(2, height * .015)) return null;
        return {top: (top + 1) / height, bottom: (bottom + 1) / height};
    }
    const artistPhotoCrops = new Map();
    function artistPhotoCrop(photo) {
        if (artistPhotoCrops.has(photo)) return artistPhotoCrops.get(photo);
        const pending = (async () => {
            const url = photo.match(/^url\(["']?(.*?)["']?\)$/)?.[1];
            if (!url) return null;
            const image = new Image(); image.crossOrigin = 'anonymous'; image.decoding = 'async'; image.src = url;
            await image.decode();
            // Read a small sample once per photo, never during scrolling.
            const canvas = document.createElement('canvas'); canvas.width = 96; canvas.height = 256;
            const context = canvas.getContext('2d', {willReadFrequently: true});
            context.drawImage(image, 0, 0, canvas.width, canvas.height);
            const bounds = artistLetterboxBounds(context.getImageData(0, 0, canvas.width, canvas.height).data, canvas.width, canvas.height);
            return {...(bounds || {top: 0, bottom: 0}), width: image.naturalWidth, height: image.naturalHeight};
        })().catch(() => null); // An unavailable/CORS-blocked image keeps native framing.
        artistPhotoCrops.set(photo, pending);
        if (artistPhotoCrops.size > 20) artistPhotoCrops.delete(artistPhotoCrops.keys().next().value);
        return pending;
    }
    function artistPhotoSources(info) {
        const groups = info?.visuals?.gallery?.items || [];
        const seen = new Set(), photos = [];
        for (const group of [...groups, info?.visuals?.avatarImage]) {
            const source = [...(group?.sources || [])].filter(source => {
                try { return new URL(source.url).protocol === 'https:'; } catch { return false; }
            }).sort((a, b) => (b.width || 0) * (b.height || 0) - (a.width || 0) * (a.height || 0))[0];
            if (!source || seen.has(source.url)) continue;
            seen.add(source.url); photos.push('url(' + JSON.stringify(source.url) + ')');
            if (photos.length === 8) break;
        }
        return photos;
    }
    function artistPhotoPages(photos) {
        // Allocate different photographs to the pages they suit best. Portraits
        // stay intact beside the biography; wider frames suit release shelves.
        const available = photos.filter(photo => photo.width >= 300 && photo.height >= 300);
        const used = new Set(), pages = {};
        for (const [view, aspect] of [['about', .75], ['all', 1.8], ['album', 1.5], ['single', 1.2], ['more', 1]]) {
            let pool = available.filter(photo => !used.has(photo.photo));
            if (!pool.length) pool = available;
            const score = photo => Math.abs(Math.log(photo.width / (photo.height * (1 - photo.top - photo.bottom)) / aspect))
                + Math.max(0, 800 - photo.width) / 1600;
            const selected = [...pool].sort((a, b) => score(a) - score(b))[0];
            if (selected) { pages[view] = selected; used.add(selected.photo); }
        }
        return pages;
    }
    const artistGalleries = new Map(), artistHeaders = new Map();
    function artistGallery(uri) {
        if (artistGalleries.has(uri)) return artistGalleries.get(uri);
        const pending = artistInfo(uri).then(async info => {
            const sources = artistPhotoSources(info), photos = new Array(sources.length);
            let cursor = 0;
            const next = async () => {
                while (cursor < sources.length) {
                    const index = cursor++, photo = sources[index];
                    const dimensions = await artistPhotoCrop(photo);
                    if (dimensions) photos[index] = {photo, ...dimensions};
                }
            };
            // Decode at most two small images together, once per artist, never
            // on scroll or on each DOM mutation. The actual dimensions matter:
            // Spotify sometimes labels every gallery image as a 640px square.
            await Promise.all([next(), next()]);
            return artistPhotoPages(photos.filter(Boolean));
        }).catch(() => ({}));
        artistGalleries.set(uri, pending);
        if (artistGalleries.size > 20) artistGalleries.delete(artistGalleries.keys().next().value);
        return pending;
    }
    function artistPhotoFrame(crop, width, height, header) {
        if (!crop || (header && !crop.top && !crop.bottom)) return {size: 'cover', position: 'center 35%', side: false};
        const contentHeight = crop.height * (1 - crop.top - crop.bottom);
        const cover = Math.max(width / crop.width, height / contentHeight);
        const retained = width * height / (crop.width * contentHeight * cover * cover);
        // Small images are decorative side portraits, not blurry giant crops.
        const side = !header && (cover > 1.35 || retained < .65 || crop.width / contentHeight < 1.2);
        const scale = side ? Math.min(1.25, width * (width > 800 ? .65 : 1) / crop.width, height / contentHeight) : cover;
        const imageWidth = crop.width * scale, imageHeight = crop.height * scale;
        return {size: imageWidth + 'px ' + imageHeight + 'px', side,
            fadeHeight: contentHeight * scale, left: width - imageWidth, blend: width - imageWidth * .55,
            position: (side ? width - imageWidth : (width - imageWidth) / 2) + 'px '
                + ((side ? 0 : (height - contentHeight * scale) * .35) - crop.top * imageHeight) + 'px'};
    }
    let artistArtwork = null;
    function syncArtistArtwork(page, hero, content, background) {
        const personal = page?.querySelector('.monet-personal');
        const about = page?.querySelector('.monet-artist-about');
        const uri = page?.getAttribute('data-test-uri');
        const nodes = [page, hero, content, background, personal, about];
        if (artistArtwork && (uri !== artistArtwork.uri || nodes.some((node, i) => node !== artistArtwork.nodes[i]))) {
            artistArtwork.resize.disconnect();
            artistArtwork.image.disconnect();
            delete artistArtwork.nodes[0].dataset.monetArtistArtwork;
            delete artistArtwork.nodes[0].dataset.monetArtistPhotoSide;
            if (artistArtwork.nodes[3]) delete artistArtwork.nodes[3].dataset.monetArtistBackdropReplaced;
            if (artistArtwork.body) delete artistArtwork.body.dataset.monetArtistBody;
            artistArtwork = null;
        }
        if (!page || (!hero && page.dataset.monetArtistView !== 'releases')) return;
        if (!artistArtwork) {
            const body = content?.parentElement;
            let lastPhoto = '', crop = null, gallery = {};
            const update = () => {
                const view = page.dataset.monetArtistView;
                const choice = view === 'releases' ? page.dataset.monetArtistRelease : view;
                const nativePhoto = hero && background?.style.backgroundImage;
                if (nativePhoto && nativePhoto !== 'none' && uri) {
                    artistHeaders.set(uri, nativePhoto);
                    if (artistHeaders.size > 20) artistHeaders.delete(artistHeaders.keys().next().value);
                }
                let selected = gallery[choice];
                // About uses an immersive cover. Prefer the larger native artist
                // image when a gallery portrait would need heavy enlargement.
                if (view === 'about' && nativePhoto && (!selected || selected.width < 1200
                        || selected.width / (selected.height * (1 - selected.top - selected.bottom)) < 1.2)) selected = null;
                const photo = selected?.photo || nativePhoto || artistHeaders.get(uri);
                const ready = !!photo && photo !== 'none';
                setData(page, 'monetArtistArtwork', ready ? '1' : false);
                setData(background, 'monetArtistBackdropReplaced', ready ? '1' : false);
                setData(body, 'monetArtistBody', ready ? '1' : false);
                if (!ready) return;
                if (photo !== lastPhoto) {
                    lastPhoto = photo; crop = selected || null;
                    if (!crop) artistPhotoCrop(photo).then(value => {
                        if (artistArtwork?.update !== update || lastPhoto !== photo) return;
                        crop = value;
                        if (crop) update();
                    });
                }
                const pageBounds = page.getBoundingClientRect();
                const origin = pageBounds.top;
                const heroEnd = hero ? hero.getBoundingClientRect().bottom - origin : 0;
                const section = view === 'about' ? about : ['more', 'releases'].includes(view) ? content : personal;
                const end = section?.getBoundingClientRect().bottom - origin || heroEnd;
                const height = Math.ceil(Math.max(heroEnd, Math.min(end + 28, heroEnd + 700)));
                const frame = artistPhotoFrame(crop, pageBounds.width, height, !selected || view === 'about');
                setData(page, 'monetArtistPhotoSide', frame.side ? '1' : false);
                for (const [name, value] of [['--monet-artist-photo', photo], ['--monet-artist-artwork-height', height + 'px'],
                    ['--monet-artist-photo-size', frame.size], ['--monet-artist-photo-position', frame.position],
                    ['--monet-artist-photo-fade-height', (frame.fadeHeight || height) + 'px'],
                    ['--monet-artist-photo-left', (frame.left || 0) + 'px'], ['--monet-artist-photo-blend', (frame.blend || 0) + 'px']])
                    if (page.style.getPropertyValue(name) !== value) page.style.setProperty(name, value);
            };
            const resize = new ResizeObserver(update);
            for (const node of new Set([page, hero, personal, content, about].filter(Boolean))) resize.observe(node);
            const image = new MutationObserver(update);
            if (background) image.observe(background, {attributes: true, attributeFilter: ['style']});
            artistArtwork = {nodes, uri, body, resize, image, update};
            if (uri) artistGallery(uri).then(value => {
                if (artistArtwork?.update !== update || page.getAttribute('data-test-uri') !== uri) return;
                gallery = value; update();
            });
        }
        artistArtwork.update();
    }
    function syncArtist() {
        const page = find('artist-page');
        if (!page) { syncArtistArtwork(); return; }
        const history = historyFor(page);
        const uri = page.getAttribute('data-test-uri');
        const id = uri?.match(/^spotify:artist:([a-zA-Z0-9]+)$/)?.[1];
        if (!history || !id) return;
        if (page.dataset.monetArtistAboutReady && page.dataset.monetArtistAboutReady !== uri)
            delete page.dataset.monetArtistAboutReady;
        const base = '/artist/' + id;
        const path = history.location.pathname;
        if (!path.startsWith(base)) return;
        const release = path.match(/\/discography\/(all|album|single|compilation)$/)?.[1];
        const title = find('adaptiveEntityTitle', page) || find('entityTitle', page);
        // Related-artist / playlist routes keep their own native navigation.
        if (!title && !release) return;
        const hero = title?.closest('.contentSpacing')?.parentElement;
        const content = title && find("track-list", page)?.closest(".contentSpacing");
        if (title && (!hero || !content || !content.querySelector('[data-testid="track-list"]'))) return;
        const choice = release || artistChoices.get(id) || 'overview';
        // Native discography keeps its filter in component state. A route-only
        // push changes the URL but leaves the first filter's releases on screen.
        // Synchronize it on Back/Forward as well as clicks on our own tabs.
        if (release) selectRelease(page, release);
        setData(page, 'monetArtistView', release ? 'releases' : choice);
        setData(page, 'monetArtistRelease', release || false);
        if (hero) {
            setData(hero, 'monetArtistHero', '1');
            const background = find('background-image', document.querySelector('.main-view-container'));
            setData(background, 'monetArtistBackdrop', '1');
            setData(content, 'monetArtistContent', '1');
            for (const block of content.children) {
                if (block.matches('.monet-personal,.monet-artist-about')) continue;
                const group = block.querySelector('[data-testid="track-list"]') ? 'overview'
                    : block.querySelector('button[style*="background-image"]') ? 'about' : 'more';
                setData(block, 'monetArtistSection', group);
            }
        }
        let tabs = page.querySelector('.monet-artist-tabs');
        if (tabs && tabs.dataset.artistId !== id) {
            tabs.remove();
            tabs = null;
        }
        if (!tabs) {
            tabs = document.createElement('nav');
            tabs.className = 'monet-artist-tabs';
            tabs.dataset.artistId = id;
            tabs.setAttribute('aria-label', 'Artist sections');
            const entries = [['overview', 'Overview'], ['album', 'Albums'], ['single', 'Singles & EPs'],
                ['all', 'All releases'], ['about', 'About'], ['more', 'More']];
            for (const [key, label] of entries) {
                const button = document.createElement('button');
                button.type = 'button'; button.textContent = label;
                button.dataset.artistTab = key;
                button.addEventListener('click', () => {
                    if (['all', 'album', 'single'].includes(key)) {
                        const destination = base + '/discography/' + key;
                        if (!history.location.pathname.includes('/discography/') || !selectRelease(page, key)) {
                            if (history.location.pathname !== destination) history.push(destination);
                        }
                    } else {
                        artistChoices.set(id, key);
                        if (artistChoices.size > 20) artistChoices.delete(artistChoices.keys().next().value);
                        if (history.location.pathname !== base) history.push(base);
                        else syncArtist();
                    }
                });
                tabs.append(button);
            }
        }
        // React can reuse the page root when returning from discography.
        // Put our navigation back after the newly mounted cover each time.
        if (hero && hero.nextElementSibling !== tabs) hero.after(tabs);
        else if (!hero && page.firstElementChild !== tabs) page.prepend(tabs);
        for (const button of tabs.children) {
            const current = button.dataset.artistTab === choice;
            if (button.getAttribute('aria-current') !== String(current)) button.setAttribute('aria-current', String(current));
        }
        if (!release && content) syncPersonal(page, content, uri);
        if (!release && content) {
            if (choice === 'about') syncArtistAbout(page, content, uri);
            else artistInfo(uri); // Warm this artist's About data before the tab is opened.
        }
        syncArtistArtwork(page, hero, content || (release && page.querySelector('section.contentSpacing')),
            hero ? find('background-image', document.querySelector('.main-view-container')) : null);
        if (release) {
            syncReleaseSearch(page, uri, release, history);
            // Spotify's full release list retains sorting, loading, native
            // playback, saving and downloads. Only the song lists collapse.
            for (const tracks of page.querySelectorAll('[data-testid="track-list"]')) {
                const songs = tracks.parentElement?.parentElement;
                const album = songs?.parentElement;
                const header = album?.firstElementChild;
                if (!header?.querySelector('[data-testid="release-date"]') || songs === header) continue;
                if (album.hasAttribute('data-monet-release')) continue;
                setData(album, 'monetRelease', 'collapsed');
                setData(header, 'monetReleaseHeader', '1');
                setData(songs, 'monetReleaseSongs', '1');
                const button = document.createElement('button');
                button.type = 'button'; button.className = 'monet-release-toggle';
                button.textContent = 'Show tracks'; button.setAttribute('aria-expanded', 'false');
                const name = header.querySelector('a[href^="/album/"]')?.textContent || 'release';
                button.setAttribute('aria-label', 'Show tracks for ' + name);
                const toggle = () => {
                    const expanded = album.dataset.monetRelease !== 'expanded';
                    setData(album, 'monetRelease', expanded ? 'expanded' : 'collapsed');
                    button.textContent = expanded ? 'Hide tracks' : 'Show tracks';
                    button.setAttribute('aria-expanded', String(expanded));
                    button.setAttribute('aria-label', button.textContent + ' for ' + name);
                };
                button.addEventListener('click', toggle);
                // Artwork and blank space expand tracks. Album names retain
                // their native link to the full album view.
                header.addEventListener('click', event => {
                    if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
                    const target = event.target.closest('button,a,[role="button"]');
                    if (target) return;
                    event.preventDefault(); event.stopPropagation(); toggle();
                }, true);
                const link = header.querySelector('a[href^="/album/"]');
                if (link) {
                    const open = document.createElement('a');
                    open.href = link.getAttribute('href'); open.textContent = 'Open album';
                    open.className = 'monet-open-album';
                    open.addEventListener('click', event => {
                        if (event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
                        event.preventDefault(); history.push(open.getAttribute('href'));
                    });
                    header.append(open);
                }
                header.append(button);
            }
        }
    }
    // Spotify's own profile query supports PLAY_COUNT and LONG_TERM. Keep its
    // ordering; do not derive personal rankings from likes or public popularity.
    const topQuery = {name: 'userTopContent', operation: 'query',
        sha256Hash: '49ee15704de4a7fdeac65a02db20604aa11e46f02e809c55d9a89f6db9754356', value: null};
    const personal = {byArtist: new Map(), known: new Set(), offset: 0, total: Infinity, pending: null, error: false, startedAt: 0, seeded: false};
    const personalArtwork = track => window.MonetPersonalCache?.artwork(track);
    let personalCache = null;
    function ensurePersonalCache() {
        if (personalCache) return;
        const storage = nativeAPI('LocalStorageAPI');
        if (!storage?.getItem || !storage?.setItem || !window.MonetPersonalCache) return;
        personalCache = window.MonetPersonalCache.create(storage);
        window.addEventListener('pagehide', () => personalCache.flush());
    }
    const livePersonalFor = uri => personal.byArtist.get(uri) || [];
    const personalFor = uri => {
        const live = livePersonalFor(uri), cached = personalCache?.get(uri);
        // Don't replace a saved top ten with a half-finished background search.
        return cached && (cached.fresh || live.length < 10 && personal.offset < personal.total) ? cached.tracks : live;
    };
    function savePersonal(uri) {
        const tracks = livePersonalFor(uri);
        personalCache?.put(uri, tracks, tracks.length >= 10 || personal.offset >= personal.total, personal.startedAt);
        if (personalCache && !personal.seeded && personal.offset >= personal.total) {
            personalCache.seed(personal.byArtist, personal.startedAt);
            personalCache.get(uri); // Keep the artist being viewed most recent.
            personal.seeded = true;
        }
    }
    async function loadPersonal(uri) {
        ensurePersonalCache();
        if (personalCache?.get(uri)?.fresh) return;
        if (personal.pending) { await personal.pending; return loadPersonal(uri); }
        if (find('artist-page')?.getAttribute('data-test-uri') !== uri) return;
        if (personal.startedAt && Date.now() - personal.startedAt >= 6 * 60 * 60 * 1000) {
            Object.assign(personal, {byArtist: new Map(), known: new Set(), offset: 0, total: Infinity, error: false, startedAt: 0, seeded: false});
        }
        if (personal.error) return;
        if (livePersonalFor(uri).length >= 10 || personal.offset >= personal.total) {
            savePersonal(uri);
            renderPersonal(); return;
        }
        const loader = nativePlatform?.getGraphQLLoader();
        if (typeof loader !== 'function') { personal.error = true; return; }
        if (!personal.startedAt) personal.startedAt = Date.now();
        personal.pending = (async () => {
            try {
                const result = await loader(topQuery, {
                    includeTopArtists: false,
                    topArtistsInput: {offset: 0, limit: 1, sortBy: 'PLAY_COUNT', timeRange: 'LONG_TERM'},
                    includeTopTracks: true,
                    topTracksInput: {offset: personal.offset, limit: 50, sortBy: 'PLAY_COUNT', timeRange: 'LONG_TERM'}
                });
                const tracks = result?.data?.me?.profile?.topTracks;
                if (tracks?.__typename !== 'TrackPageV2' || !Array.isArray(tracks.items)) throw Error('No personal ranking');
                personal.total = Math.min(Number(tracks.totalCount) || 0, 10000);
                personal.offset += tracks.items.length;
                if (!tracks.items.length) personal.total = personal.offset;
                for (const {data} of tracks.items) {
                    if (data?.__typename !== 'Track' || !/^spotify:track:[a-zA-Z0-9]+$/.test(data.uri) || personal.known.has(data.uri)) continue;
                    personal.known.add(data.uri);
                    // Index once in Spotify's ranking order; rendering needn't
                    // rescan thousands of full response objects for each artist.
                    const image = personalArtwork(data);
                    const compact = {uri: data.uri, name: data.name, playcount: window.MonetPersonalCache.playCount(data),
                        duration: {totalMilliseconds: data.duration?.totalMilliseconds},
                        albumOfTrack: {name: data.albumOfTrack?.name, coverArt: {sources:
                            image ? [{width: image.width, url: image.url}] : []}}};
                    const track = personalCache?.canonical(compact) || compact;
                    for (const artist of data.artists?.items || []) {
                        if (!/^spotify:artist:[a-zA-Z0-9]+$/.test(artist.uri)) continue;
                        let ranked = personal.byArtist.get(artist.uri);
                        if (!ranked) { ranked = []; personal.byArtist.set(artist.uri, ranked); }
                        if (ranked.length < 10 && !ranked.some(item => window.MonetPersonalCache.sameRecording(item, track))) ranked.push(track);
                    }
                }
            } catch { personal.error = true; }
        })();
        await personal.pending;
        personal.pending = null;
        const tracks = livePersonalFor(uri);
        if (!personal.error) savePersonal(uri);
        renderPersonal();
        // Yield to input between pages, and stop loading when the artist closes.
        const current = find('artist-page')?.getAttribute('data-test-uri');
        if (!personal.error && current && current !== uri)
            setTimeout(() => loadPersonal(current), 40);
        else if (!personal.error && tracks.length < 10 && personal.offset < personal.total)
            setTimeout(() => loadPersonal(uri), 40);
    }
    const element = (tag, className, text) => {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text) node.textContent = text;
        return node;
    };
    function spotifyLink(uri, label, className) {
        const link = element('a', className, label);
        const path = '/' + uri.split(':').slice(1).join('/');
        link.href = path;
        link.addEventListener('click', event => {
            if (event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
            event.preventDefault(); nativeHistory?.push(path);
        });
        return link;
    }
    function picture(source, className) {
        const url = typeof source === 'string' ? source : source?.url;
        if (!/^(https:\/\/i\.scdn\.co\/image\/[a-zA-Z0-9]+|spotify:(image:[a-zA-Z0-9]+|mosaic:[a-zA-Z0-9:]+))$/.test(url || '')) return null;
        const image = element('img', className);
        image.src = url; image.alt = ''; image.loading = 'lazy'; image.decoding = 'async';
        return image;
    }
    async function playPersonal(uri, index = null) {
        const tracks = personalFor(uri), player = nativeAPI('PlayerAPI');
        if (!tracks.length || !player) throw Error('Personal playback unavailable');
        const state = player.getState();
        if (index === null && state?.context?.metadata?.['monet.artist'] === uri && state.context.metadata?.['monet.personal'] === '1') {
            return state.isPaused ? player.resume() : player.pause();
        }
        return player.play({uri, metadata: {'monet.personal': '1', 'monet.artist': uri, context_description: 'Most listened to by you'},
            pages: [{items: tracks.map(track => ({uri: track.uri, uid: null, provider: null}))}]},
            {featureIdentifier: 'artist', viewURI: uri}, {skipTo: {index: index ?? 0}, shuffle: false});
    }
    const artworkQuery = {name: 'getTrack', operation: 'query',
        sha256Hash: '1a2f0cce77c90a4a5b1730beecc4da7e34290d684324c16663bf09a268ebce48', value: null};
    const artworkRequests = new Set(), artworkResults = new Map();
    function repairPersonalArtwork(uri, tracks) {
        const loader = nativePlatform?.getGraphQLLoader();
        if (typeof loader !== 'function') return;
        for (const track of tracks.slice(0, 10)) {
            const image = personalArtwork(track);
            // A video thumbnail is only a reason to ask Spotify for metadata;
            // merging requires its explicit audio association, never a title match.
            const maybeVideo = image?.url.includes('ab6742d3');
            if (image && !maybeVideo && window.MonetPersonalCache.playCount(track) !== null
                || artworkRequests.has(track.uri) || artworkResults.has(track.uri)) continue;
            artworkRequests.add(track.uri);
            // Only repair metadata for the displayed top ten. Never
            // delay their text/playback or repeat the full history scan.
            Promise.resolve().then(() => loader(artworkQuery, {uri: track.uri, includeVideoAssociationItems: false})).then(async result => {
                const data = result?.data?.trackUnion, image = personalArtwork(data);
                const count = window.MonetPersonalCache.playCount(data);
                if (count !== null && data?.uri === track.uri) {
                    personalCache?.setPlayCount(track.uri, count);
                    track.playcount = count;
                    for (const ranked of personal.byArtist.values()) for (const item of ranked) {
                        if (item.uri === track.uri) item.playcount = count;
                    }
                }
                if (image) {
                    personalCache?.setArtwork(track.uri, image);
                    track.albumOfTrack.coverArt.sources = [image];
                    for (const ranked of personal.byArtist.values()) for (const item of ranked) {
                        if (item.uri === track.uri && !personalArtwork(item)) item.albumOfTrack.coverArt.sources = [image];
                    }
                }
                const associated = data?.mediaType === 'VIDEO'
                    ? data.associationsV3?.audioAssociations?.items?.map(item => item.trackAudio?.data)
                        .find(audio => audio?.__typename === 'Track' && /^spotify:track:[a-zA-Z0-9]+$/.test(audio.uri)) : null;
                if (associated && personalCache) {
                    let audio = personalCache.findTrack(associated.uri);
                    if (!audio) {
                        const response = await loader(artworkQuery, {uri: associated.uri, includeVideoAssociationItems: false});
                        const candidate = response?.data?.trackUnion;
                        if (candidate?.__typename === 'Track' && candidate.mediaType === 'AUDIO'
                            && candidate.playability?.playable !== false) audio = candidate;
                    }
                    if (audio) {
                        personalCache.setVersion(track.uri, audio);
                        for (const [artist, ranked] of personal.byArtist) personal.byArtist.set(artist, personalCache.combine(ranked));
                    }
                }
                const current = find('artist-page')?.getAttribute('data-test-uri');
                if (current) { renderPersonal(); if (!personal.pending) loadPersonal(current); }
            }).catch(() => { /* Keep the stable placeholder if Spotify has no usable cover. */ })
                .finally(() => {
                    artworkRequests.delete(track.uri);
                    artworkResults.set(track.uri, true);
                    while (artworkResults.size > 256) artworkResults.delete(artworkResults.keys().next().value);
                });
        }
    }
    function renderPersonal() {
        const page = find('artist-page'), section = page?.querySelector('.monet-personal');
        if (!section) return;
        const uri = page.getAttribute('data-test-uri'), tracks = personalFor(uri);
        const complete = personalCache?.get(uri)?.fresh || personal.offset >= personal.total;
        const signature = JSON.stringify([uri, tracks.map(t => [t.uri, t.name, t.albumOfTrack?.name,
            t.duration?.totalMilliseconds, personalArtwork(t)?.url, window.MonetPersonalCache.playCount(t)]), personal.error, complete]);
        if (section.dataset.signature === signature) return;
        section.dataset.signature = signature;
        section.replaceChildren(element('h2', '', 'Most listened to by you'));
        const status = element('p', 'monet-personal-note', tracks.length ? 'Your long-term favourites, with linked audio and music videos combined.'
            : personal.error ? 'Your listening ranking is unavailable right now. Popular tracks still work below.'
            : complete ? 'No ranked listening history for this artist yet.' : 'Finding your most-played songs…');
        status.setAttribute('role', 'status'); section.append(status);
        if (personal.error) {
            const retry = element('button', 'monet-release-toggle', 'Try again'); retry.type = 'button';
            retry.onclick = () => { personal.error = false; renderPersonal(); loadPersonal(uri); };
            section.append(retry);
        }
        const list = element('ol', 'monet-personal-tracks');
        tracks.forEach((track, index) => {
            const row = element('li', 'monet-personal-track');
            const play = element('button', 'monet-personal-play'); play.type = 'button';
            play.setAttribute('aria-label', 'Play ' + track.name);
            const rank = element('span', 'monet-track-number', String(index + 1));
            const icon = element('span', 'monet-personal-play-icon', '▶');
            rank.setAttribute('aria-hidden', 'true'); icon.setAttribute('aria-hidden', 'true');
            play.append(rank, icon);
            play.onclick = async () => {
                play.disabled = true;
                try { await playPersonal(uri, index); }
                catch { status.textContent = 'Could not start playback. Try again.'; }
                finally { play.disabled = false; }
            };
            row.append(play);
            const song = element('div', 'monet-personal-song');
            const cover = element('div', 'monet-personal-art', '♪');
            cover.setAttribute('aria-hidden', 'true');
            const art = picture(personalArtwork(track));
            if (art) {
                art.addEventListener('error', () => art.remove(), {once: true});
                cover.append(art);
            }
            song.append(cover);
            const text = element('div', 'monet-personal-title');
            text.append(spotifyLink(track.uri, track.name), element('span', '', track.albumOfTrack?.name || ''));
            song.append(text); row.append(song);
            const count = window.MonetPersonalCache.playCount(track);
            const plays = element('span', 'monet-track-plays', count === null ? '—' : count.toLocaleString());
            plays.title = count === null ? 'Spotify play count unavailable' : 'Total plays on Spotify';
            plays.setAttribute('aria-label', count === null ? plays.title : count.toLocaleString() + ' total plays on Spotify');
            row.append(plays);
            const seconds = Math.floor((track.duration?.totalMilliseconds || 0) / 1000);
            row.append(element('span', 'monet-track-duration', Math.floor(seconds / 60) + ':' + String(seconds % 60).padStart(2, '0')));
            list.append(row);
        });
        section.append(list);
        repairPersonalArtwork(uri, tracks);
    }
    function syncPersonal(page, content, uri) {
        ensurePersonalCache();
        let section = page.querySelector('.monet-personal');
        if (!section) {
            section = element('section', 'monet-personal');
            section.dataset.monetArtistSection = 'overview';
            const popular = content.querySelector('[data-monet-artist-section="overview"]');
            if (!popular) return;
            popular.before(section);
        }
        renderPersonal();
        if (!personal.pending) loadPersonal(uri);
    }
    document.addEventListener('click', async event => {
        const button = event.target.closest?.('[data-testid="play-button"]');
        const page = find('artist-page'), uri = page?.getAttribute('data-test-uri');
        if (!button || !uri || page.dataset.monetArtistView === 'releases' || button.dataset.monetFallback) return;
        if (!button.closest('[data-testid="action-bar"], [data-testid="topbar-content"]') || !page.querySelector('.monet-personal')) return;
        event.preventDefault(); event.stopImmediatePropagation();
        if (button.getAttribute('aria-busy') === 'true') return;
        button.setAttribute('aria-busy', 'true');
        try {
            // A click during the first load waits for the first personal match;
            // it must not silently start the public Popular ordering instead.
            while (!personalFor(uri).length && !personal.error && personal.offset < personal.total && !personalCache?.get(uri)?.fresh) {
                if (find('artist-page') !== page || page.getAttribute('data-test-uri') !== uri) return;
                await loadPersonal(uri);
            }
            if (find('artist-page') !== page || page.getAttribute('data-test-uri') !== uri) return;
            await playPersonal(uri);
        } catch {
            button.dataset.monetFallback = '1'; button.click(); delete button.dataset.monetFallback;
        } finally { button.removeAttribute('aria-busy'); }
    }, true);

    const artistDetails = new Map();
    function appendArtistBiography(target, markup) {
        // Keep real links, but never attach service-provided markup or handlers.
        const template = document.createElement('template');
        template.innerHTML = String(markup || '');
        let paragraph = element('p');
        const flush = () => {
            if (paragraph.textContent.trim()) target.append(paragraph);
            paragraph = element('p');
        };
        const visit = node => {
            if (node.nodeType === Node.TEXT_NODE) {
                node.textContent.split(/\n\s*\n/).forEach((text, index) => {
                    if (index) flush();
                    paragraph.append(document.createTextNode(text));
                });
                return;
            }
            if (node.nodeType !== Node.ELEMENT_NODE) return;
            if (/^(SCRIPT|STYLE|TEMPLATE|IFRAME|OBJECT|SVG|MATH)$/.test(node.tagName)) return;
            if (node.tagName === 'BR') { flush(); return; }
            if (node.tagName === 'A') {
                const href = node.getAttribute('href') || '', label = node.textContent;
                let link;
                const route = href.match(/^(?:spotify:|\/|https:\/\/open\.spotify\.com\/)(artist|album|track|playlist)[/:]([a-zA-Z0-9]+)(?:[?#].*)?$/);
                if (route) link = spotifyLink('spotify:' + route[1] + ':' + route[2], label);
                else {
                    let url; try { url = new URL(href); } catch {}
                    if (url && ['https:', 'http:'].includes(url.protocol)) {
                        link = element('a', '', label); link.href = url.href;
                        link.target = '_blank'; link.rel = 'noopener noreferrer';
                    }
                }
                paragraph.append(link || document.createTextNode(label));
                return;
            }
            const block = /^(P|DIV)$/.test(node.tagName);
            if (block) flush();
            for (const child of node.childNodes) visit(child);
            if (block) flush();
        };
        for (const child of template.content.childNodes) visit(child);
        flush();
    }
    function artistInfo(uri) {
        let pending = artistDetails.get(uri);
        if (!pending) {
            pending = Promise.resolve().then(() => nativePlatform.getGraphQLLoader()({name: 'queryArtistOverview', operation: 'query',
                sha256Hash: '1ac33ddab5d39a3a9c27802774e6d78b9405cc188c6f75aed007df2a32737c72', value: null},
                {uri, locale: null})).then(result => result?.data?.artistUnion).catch(() => null).then(info => {
                    // A failed warm-up must not poison a later explicit visit.
                    if (!info?.profile && artistDetails.get(uri) === pending) artistDetails.delete(uri);
                    return info;
                });
            artistDetails.set(uri, pending);
            if (artistDetails.size > 100) artistDetails.delete(artistDetails.keys().next().value);
        }
        return pending;
    }
    function syncArtistAbout(page, content, uri) {
        let section = content.querySelector('.monet-artist-about');
        if (section?.dataset.artistUri === uri) return;
        section?.remove();
        section = element('section', 'monet-artist-about');
        section.dataset.monetArtistSection = 'about';
        section.dataset.artistUri = uri;
        section.setAttribute('aria-label', 'About the artist');
        const status = element('p', 'monet-artist-about-status', 'Loading artist details…');
        status.setAttribute('role', 'status');
        section.append(status); content.append(section);
        const load = async () => {
            // Keep the native card hidden while our details load. Revealing it
            // until the request resolves flashes a second design on slow loads.
            setData(page, 'monetArtistAboutState', 'loading');
            section.setAttribute('aria-busy', 'true');
            const info = await artistInfo(uri);
            if (!page.isConnected || page.getAttribute('data-test-uri') !== uri || !section.isConnected) return;
            section.replaceChildren();
            section.setAttribute('aria-busy', 'false');
            if (!info?.profile) {
                setData(page, 'monetArtistAboutState', 'error');
                section.append(element('p', '', 'Couldn’t load artist details. You can still open Spotify’s artist card below.'));
                const retry = element('button', '', 'Try again'); retry.type = 'button';
                retry.addEventListener('click', () => {
                    artistDetails.delete(uri); section.replaceChildren(status); load();
                });
                section.append(retry); return;
            }
            setData(page, 'monetArtistAboutState', 'ready');
            setData(page, 'monetArtistAboutReady', uri);
            const number = new Intl.NumberFormat();
            const heading = element('header', 'monet-artist-about-heading');
            heading.append(element('h2', '', 'About ' + info.profile.name));
            if (info.profile.verified) heading.append(element('span', 'monet-artist-verified', 'Verified artist'));
            section.append(heading);
            const stats = element('dl', 'monet-artist-stats');
            for (const [label, value] of [['Monthly listeners', info.stats?.monthlyListeners], ['Followers', info.stats?.followers],
                    ['World ranking', info.stats?.worldRank > 0 ? info.stats.worldRank : null]]) {
                if (!Number.isFinite(value)) continue;
                const card = element('div', 'monet-artist-stat');
                card.append(element('dt', '', label), element('dd', '', number.format(value))); stats.append(card);
            }
            if (stats.children.length) section.append(stats);
            const columns = element('div', 'monet-artist-about-columns');
            const biography = element('article', 'monet-artist-biography');
            biography.append(element('h3', '', 'Biography'));
            appendArtistBiography(biography, info.profile.biography?.text);
            if (!biography.querySelector('p')) biography.append(element('p', '', 'Spotify hasn’t supplied a biography for this artist.'));
            const links = element('div', 'monet-artist-links');
            for (const link of info.profile.externalLinks?.items || []) {
                let url; try { url = new URL(link.url); } catch { continue; }
                if (url.protocol !== 'https:' && url.protocol !== 'http:') continue;
                const anchor = element('a', '', String(link.name || url.hostname).replace(/_/g, ' ').toLowerCase());
                anchor.href = url.href; anchor.target = '_blank'; anchor.rel = 'noopener noreferrer'; links.append(anchor);
            }
            if (links.children.length) biography.append(links);
            columns.append(biography);
            const cities = element('aside', 'monet-artist-cities');
            cities.append(element('h3', '', 'Top listener cities'));
            const list = element('ol', '');
            for (const city of info.stats?.topCities?.items || []) {
                if (!city.city || !Number.isFinite(city.numberOfListeners)) continue;
                const item = element('li', '');
                item.append(element('strong', '', [city.city, city.country].filter(Boolean).join(', ')),
                    element('span', '', number.format(city.numberOfListeners) + ' listeners'));
                list.append(item);
            }
            if (list.children.length) cities.append(list);
            else cities.append(element('p', '', 'Listener locations aren’t available for this artist.'));
            columns.append(cities); section.append(columns);
        };
        load();
    }
    async function fillCollectionDetails(aside, artists, primaryCount) {
        const generation = aside.dataset.artistGeneration;
        const alive = () => aside.isConnected && aside.dataset.artistGeneration === generation;
        const discoveries = new Map();
        const sources = new Map();
        let cursor = 0;
        const renderTags = () => {
            const section = aside.querySelector('.monet-discovery');
            const tags = section.querySelector('.monet-discovery-tags');
            // These are real Spotify discovery collections, not guessed genres.
            discoveries.clear();
            for (let index = 0; index < primaryCount; index++) {
                for (const mix of sources.get(index) || []) if (!discoveries.has(mix.uri)) discoveries.set(mix.uri, mix);
            }
            tags.replaceChildren(...[...discoveries.values()].slice(0, 6).map(mix => {
                const link = spotifyLink(mix.uri, mix.name, 'monet-discovery-tag');
                link.title = 'Explore ' + mix.name; return link;
            }));
            section.hidden = !discoveries.size;
        };
        const next = async () => {
            while (cursor < artists.length && alive()) {
                const index = cursor++, artist = artists[index];
                const info = await artistInfo(artist.uri);
                if (!alive()) return;
                const pictures = info?.visuals?.avatarImage?.sources;
                const image = picture(pictures?.find(i => i.width === 160) || pictures?.[0]);
                const link = [...aside.querySelectorAll('.monet-album-artist')].find(link => link.getAttribute('href') === '/artist/' + artist.uri.split(':')[2]);
                if (image) link?.querySelector('.monet-artist-monogram')?.replaceWith(image);
                if (index < primaryCount) {
                    const related = info?.relatedContent;
                    const mixes = [...(related?.discoveredOnV2?.items || []), ...(related?.featuringV2?.items || [])]
                        .map(item => item.data).filter(mix => mix?.uri?.startsWith('spotify:playlist:') &&
                            mix.uri !== aside.dataset.collectionUri && mix.name);
                    // Spotify-curated discovery mixes first; artist radio is a
                    // useful fallback when the service has no genre collections.
                    const curated = mixes.filter(mix => mix.uri.startsWith('spotify:playlist:37i9dQZF1D') && !/^This Is /i.test(mix.name));
                    const radio = mixes.filter(mix => mix.name === artist.name + ' Radio');
                    sources.set(index, [...curated.slice(0, primaryCount > 1 ? 2 : 6), ...radio].slice(0, 6));
                    renderTags();
                }
            }
        };
        await Promise.all([next(), next()]);
    }

    function rankPlaylistArtists(tracks) {
        const artists = new Map();
        for (const track of tracks) {
            if (track.type && track.type !== 'track') continue;
            const seen = new Set();
            for (const artist of track.artists || []) {
                if (!/^spotify:artist:[a-zA-Z0-9]+$/.test(artist.uri || '') || seen.has(artist.uri)) continue;
                seen.add(artist.uri);
                const entry = artists.get(artist.uri) || {...artist, count: 0};
                entry.count++;
                artists.set(artist.uri, entry);
            }
        }
        return [...artists.values()].sort((a, b) => b.count - a.count || a.name.localeCompare(b.name)).slice(0, 10);
    }
    async function playlistArtists(uri, alive) {
        const api = nativeAPI('PlaylistAPI');
        if (!api) throw Error('Playlist unavailable');
        // Read the full playlist, including tracks outside the virtualized view.
        // Sequential requests keep large playlists off the UI's critical path.
        const tracks = [];
        let total = Infinity;
        while (tracks.length < total) {
            if (!alive()) return null;
            const batch = await api.getContents(uri, {offset: tracks.length, limit: 200});
            if (!Array.isArray(batch?.items) || !Number.isFinite(batch.totalLength)) throw Error('Playlist unavailable');
            total = batch.totalLength;
            if (!batch.items.length && tracks.length < total) throw Error('Incomplete playlist');
            tracks.push(...batch.items);
        }
        return rankPlaylistArtists(tracks);
    }
    function renderCollectionArtists(aside, artists, playlist, expanded = false) {
        const list = aside.querySelector('.monet-album-artists');
        const visible = playlist || expanded ? artists : artists.slice(0, 8);
        aside.dataset.artistGeneration = String(Number(aside.dataset.artistGeneration || 0) + 1);
        list.replaceChildren();
        for (const artist of visible) {
            const row = element('li'), link = spotifyLink(artist.uri, '', 'monet-album-artist');
            const image = picture(artist.images?.find(i => i.width === 160) || artist.images?.[0]);
            const name = element('span', 'monet-album-artist-name', artist.name);
            link.append(image || element('span', 'monet-artist-monogram', artist.name?.slice(0, 1) || '♪'), name);
            if (playlist) name.append(element('small', '', artist.count + (artist.count === 1 ? ' track' : ' tracks')));
            row.append(link); list.append(row);
        }
        aside.querySelector('.monet-credits-toggle')?.remove();
        if (!playlist && artists.length > 8) {
            const toggle = element('button', 'monet-credits-toggle', expanded ? 'Show fewer artists' : 'Show all ' + artists.length + ' artists');
            toggle.type = 'button'; toggle.setAttribute('aria-expanded', String(expanded));
            toggle.onclick = () => renderCollectionArtists(aside, artists, playlist, !expanded);
            list.after(toggle);
        }
        aside.querySelector('.monet-album-credits .monet-album-credit-note').textContent = artists.length
            ? (playlist ? 'Ranked by appearances across this playlist.' : 'Artists credited on the album and its tracks.')
            : (playlist ? 'No credited artists in this playlist yet.' : 'Artist credits are unavailable.');
        // Resolve only the visible credits. Large compilation albums can have
        // dozens of artists; their portraits need not block the first screen.
        fillCollectionDetails(aside, visible, playlist ? Math.min(3, visible.length) : Math.min(1, visible.length)).catch(() => {});
    }

    let collectionSizeObserver = null;
    function syncCollection() {
        const page = find('album-page') || find('playlist-page');
        if (!page) { collectionSizeObserver?.disconnect(); collectionSizeObserver = null; return; }
        const playlist = page.dataset.testid === 'playlist-page';
        const model = propsFor(page, playlist ? 'playlist' : 'album');
        const metadata = playlist ? model?.metadata : model;
        const title = find('adaptiveEntityTitle', page) || find('entityTitle', page);
        const hero = title?.closest('.contentSpacing')?.parentElement;
        const tracks = find(playlist ? 'playlist-tracklist' : 'track-list', page)?.closest('.contentSpacing');
        const action = find('action-bar', page);
        if (!metadata?.uri || !hero || !tracks || !action || hero.parentElement !== page) return;
        let wrapper = playlist ? tracks.parentElement : page;
        if (playlist) {
            while (wrapper.parentElement && wrapper.parentElement !== page) wrapper = wrapper.parentElement;
            if (wrapper.parentElement !== page || !wrapper.contains(action)) return;
        }
        const key = metadata.uri + ':' + (playlist ? metadata.unfilteredTotalLength ?? metadata.totalLength : metadata.items?.length || 0);
        if (page.querySelector('.monet-album-aside')?.dataset.collectionKey === key) return;
        page.querySelector('.monet-album-aside')?.remove();
        const art = playlist ? find('playlist-image', hero)?.parentElement : hero.querySelector('button:has(img)');
        const originalImage = art?.querySelector('img');
        const cover = picture(metadata.images?.find(i => i.width >= 640) || originalImage?.getAttribute('src') || metadata.images?.[0], 'monet-album-cover');
        // Opt in only when native artwork and the expected structure are known.
        if (!cover) { delete page.dataset.monetCollection; return; }
        setData(page, 'monetCollectionType', playlist ? 'playlist' : 'album');
        setData(hero, 'monetCollectionHero', '1');
        setData(tracks, 'monetCollectionTracks', '1');
        if (playlist) setData(wrapper, 'monetCollectionWrapper', '1');
        let actionContainer = action;
        while (actionContainer.parentElement && actionContainer.parentElement !== wrapper) actionContainer = actionContainer.parentElement;
        setData(actionContainer, 'monetCollectionActions', '1');
        if (art) setData(art, 'monetCollectionOriginalArt', '1');
        const aside = element('aside', 'monet-album-aside'); aside.dataset.collectionKey = key;
        aside.dataset.collectionUri = metadata.uri;
        aside.setAttribute('aria-label', playlist ? 'Playlist artwork, discovery and artists' : 'Album artwork, discovery and artists');
        const artButton = playlist ? find('edit-image-button', art || hero) : art;
        if (artButton) {
            const enlarge = element('button', 'monet-album-enlarge'); enlarge.type = 'button';
            enlarge.setAttribute('aria-label', playlist ? 'Edit playlist artwork' : 'Enlarge album artwork');
            enlarge.append(cover); enlarge.onclick = () => artButton.click(); aside.append(enlarge);
        } else aside.append(cover);
        const discovery = element('section', 'monet-discovery'); discovery.hidden = true;
        discovery.append(element('h2', '', 'Discover similar'), element('div', 'monet-discovery-tags'),
            element('p', 'monet-album-credit-note', 'Mixes featuring these artists.'));
        const credits = element('section', 'monet-album-credits');
        credits.append(element('h2', '', playlist ? 'Most featured artists' : 'On this album'),
            element('ul', 'monet-album-artists'), element('p', 'monet-album-credit-note', 'Loading artists…'));
        aside.append(discovery, credits); page.append(aside);
        let started = false;
        const loadDetails = async () => {
            if (started) return;
            started = true;
            try {
                let artists;
                if (playlist) artists = await playlistArtists(metadata.uri, () => aside.isConnected);
                else {
                    const unique = new Map();
                    for (const artist of [...(metadata.artists || []), ...(metadata.items || []).flatMap(track => track.artists || [])]) {
                        if (artist.uri && !unique.has(artist.uri)) unique.set(artist.uri, artist);
                    }
                    artists = [...unique.values()];
                }
                if (artists && aside.isConnected) renderCollectionArtists(aside, artists, playlist);
            } catch {
                if (aside.isConnected) aside.querySelector('.monet-album-credits .monet-album-credit-note').textContent = 'Artists could not be loaded. Reopen this page to try again.';
            }
        };
        collectionSizeObserver?.disconnect();
        collectionSizeObserver = new ResizeObserver(entries => {
            // Border-box width is unchanged by our own padding. This avoids a
            // layout loop at the breakpoint and also responds to native sidebars.
            const width = entries[0].borderBoxSize?.[0]?.inlineSize || page.getBoundingClientRect().width;
            const wide = width > 780;
            setData(page, 'monetCollection', wide ? 'wide' : 'compact');
            if (wide) loadDetails();
        });
        collectionSizeObserver.observe(page);
    }

    let notchMedia = null;
    const lyricsView = window.MonetLyrics?.create({
        platform: () => nativePlatform, player: () => nativeAPI('PlayerAPI'),
        history: () => nativeHistory, artistInfo
    });
    let headingObserver = null, headingViewport = null, headingOffset = -1;
    const observedHeadings = new Map();
    function syncTopbar() {
        const main = document.querySelector('.main-view-container');
        const viewport = main?.querySelector('[data-overlayscrollbars-viewport]') || main;
        // Read before changing styles. Sticky geometry is delivered after
        // layout by IntersectionObserver, never forced during a scroll frame.
        const scrolled = viewport?.scrollTop > 48;
        const bar = find('topbar'), content = bar && (find('topbar-content', bar)
            || find('topbar-content-wrapper', bar));
        const empty = !(content && (content.textContent.trim()
            || content.querySelector('button,a,input,[role="button"]')));
        setData(root, 'monetScrolled', scrolled ? 'true' : 'false');
        setData(root, 'monetTopbarEmpty', empty ? 'true' : 'false');
        if (bar) setData(bar, 'monetEmpty', empty ? 'true' : 'false');
        const offset = empty ? 0 : 52;
        if (viewport !== headingViewport || offset !== headingOffset) {
            headingObserver?.disconnect();
            observedHeadings.clear();
            headingViewport = viewport;
            headingOffset = offset;
            headingObserver = viewport ? new IntersectionObserver(entries => {
                if (headingViewport !== viewport || headingOffset !== offset) return;
                for (const entry of entries) {
                    if (!observedHeadings.has(entry.target)) continue;
                    const stuck = !!entry.rootBounds && entry.boundingClientRect.height > 0
                        && entry.boundingClientRect.top <= entry.rootBounds.top;
                    observedHeadings.set(entry.target, stuck);
                    setData(entry.target, 'monetStuck', root.dataset.monetScrolled === 'true' && stuck ? 'true' : 'false');
                }
            }, {root: viewport, rootMargin: `-${offset + .5}px 0px 0px 0px`, threshold: [0, 1]}) : null;
        }
        for (const [heading, stuck] of observedHeadings) {
            if (!heading.isConnected) {
                headingObserver?.unobserve(heading);
                observedHeadings.delete(heading);
            } else setData(heading, 'monetStuck', scrolled && stuck ? 'true' : 'false');
        }
        for (const heading of main?.querySelectorAll('[data-monet-track-heading]') || []) {
            if (!observedHeadings.has(heading)) {
                observedHeadings.set(heading, false);
                setData(heading, 'monetStuck', 'false');
                headingObserver?.observe(heading);
            }
        }
    }
    let topbarFrame = 0;
    document.addEventListener('scroll', event => {
        if (event.target.closest?.('.main-view-container') && !topbarFrame)
            topbarFrame = requestAnimationFrame(() => { topbarFrame = 0; syncTopbar(); });
    }, {capture: true, passive: true});
    function syncLayout() {
        syncScrollers();
        historyFor(find('home-button') || document.querySelector('main'));
        if (!panelPlaybackAttached) panelPlaybackAttached = attachPanelPlayback();
        if (!videoVolumeAttached) videoVolumeAttached = attachVideoVolume();
        if (!freshShuffleAttached) freshShuffleAttached = attachFreshShuffle();
        lyricsView?.sync();
        notchMedia?.sync();
        alignNativeMenu();
        syncRightSidebar();
        const collection = find('album-page') || find('playlist-page');
        setData(root, 'monetRoute', collection ? 'collection' : find('artist-page') ? 'artist' : 'other');
        for (const grid of document.querySelectorAll('[data-testid="track-list"],[data-testid="playlist-tracklist"]')) {
            const heading = [...grid.children].find(child => child.getAttribute('role') === 'presentation' && child.querySelector('[role="columnheader"]'));
            if (heading) setData(heading, 'monetTrackHeading', '1');
        }
        syncTopbar();
        syncCollection();
        syncArtist();
        if (expandWhenReady && librarySizeButton()) {
            expandWhenReady = false;
            if (!libraryExpanded()) librarySizeButton().click();
        }
        const home = find('home-button'), browse = find('browse-button');
        if (home && browse && !document.querySelector('[data-monet-entry="browse"]')) {
            const button = entry('browse', browse.getAttribute('aria-label') || 'Browse', browse.querySelector('svg'), () => {
                leaveLibrary(); find('browse-button')?.click();
            });
            home.after(button);
            setData(home.parentElement, 'monetNavigation', '1');
        }
        if (home && (librarySizeButton() || libraryOpener()) && !document.querySelector('[data-monet-entry="library"]')) {
            const button = entry('library', 'Library', null, openLibrary);
            // A simple book-spine icon matches the native outline icon family.
            const graphic = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
            graphic.setAttribute('viewBox', '0 0 24 24');
            graphic.setAttribute('aria-hidden', 'true');
            const path = document.createElementNS(graphic.namespaceURI, 'path');
            path.setAttribute('d', 'M4 4v16M9 4v16M15 4l5 15');
            path.setAttribute('fill', 'none'); path.setAttribute('stroke', 'currentColor');
            path.setAttribute('stroke-width', '2'); path.setAttribute('stroke-linecap', 'round');
            graphic.append(path); button.prepend(graphic);
            (document.querySelector('[data-monet-entry="browse"]') || home).after(button);
        }
        setData(browse, 'monetProxy', !!document.querySelector('[data-monet-entry="browse"]'));
        const expanded = libraryExpanded();
        setData(root, 'monetLibraryExpanded', expanded);
        const libEntry = document.querySelector('[data-monet-entry="library"]');
        setData(libEntry, 'active', expanded);
        setData(home, 'monetActive', !expanded && !!find('home-page'));
        const browseEntry = document.querySelector('[data-monet-entry="browse"]');
        setData(browseEntry, 'active', !expanded && !find('home-page') &&
            !!document.querySelector('.main-view-container a[href^="/genre/"] > div[style*="background-color:"]'));
        for (const button of [libEntry, browseEntry]) {
            if (button && button.getAttribute('aria-pressed') !== button.dataset.active)
                button.setAttribute('aria-pressed', button.dataset.active);
        }

        // Opt in only when the known controls share the expected native row.
        // If Spotify changes its structure, its original player remains usable.
        const bar = find('now-playing-bar');
        const widget = find('now-playing-widget', bar || document);
        const player = find('player-controls', bar || document);
        const extras = find('volume-bar', bar || document);
        const row = widget?.parentElement?.parentElement;
        if (bar && row && player?.parentElement?.parentElement === row &&
                extras?.parentElement?.parentElement?.parentElement === row) {
            setData(bar, 'monetPlayer', '1');
            setData(row, 'monetPlayerRow', '1');
            setData(widget.parentElement, 'monetTrack', '1');
            setData(player.parentElement, 'monetTransport', '1');
            setData(extras.parentElement.parentElement, 'monetPlayerTools', '1');
        }
    }
    function startLayout() {
        // Keep prepared content in memory, but defer distant shelves' rendering
        // with measured placeholders. Rendering every offscreen carousel also
        // increases layer work on fast machines. Focused content stays live.
        const cards = new Map();
        const cardSelector = '[data-testid="component-shelf"],[data-carousel-gridlist-item]';
        let resizeTimer = 0;
        let viewportFrame = 0;
        let resizing = false;
        const deferCard = (node, state) => {
            const defer = !state.near && state.height > 0 && !node.contains(document.activeElement);
            if (defer && !node.hasAttribute('data-monet-deferred')) {
                node.style.setProperty('--monet-measured-height', state.height + 'px');
                node.setAttribute('data-monet-deferred', '');
            } else if (!defer) {
                node.removeAttribute('data-monet-deferred');
                node.style.removeProperty('--monet-measured-height');
            }
        };
        const intersection = new IntersectionObserver(entries => {
            for (const entry of entries) {
                const state = cards.get(entry.target);
                if (!state) continue;
                state.near = entry.isIntersecting;
                deferCard(entry.target, state);
            }
        }, {rootMargin: '400px'});
        const measurements = new ResizeObserver(entries => {
            for (const entry of entries) {
                const state = cards.get(entry.target);
                if (state && !entry.target.hasAttribute('data-monet-deferred')) {
                    state.height = entry.borderBoxSize?.[0]?.blockSize || entry.contentRect.height;
                }
            }
        });
        const watchCards = node => {
            if (node.nodeType !== 1) return;
            const found = [...(node.matches(cardSelector) ? [node] : []), ...node.querySelectorAll(cardSelector)];
            for (const card of found) {
                if (cards.has(card)) continue;
                if (card.hasAttribute('data-carousel-gridlist-item')) {
                    const play = find('play-button', card);
                    const overlay = play?.parentElement?.parentElement;
                    if (overlay && card.contains(overlay)) setData(overlay, 'monetCardPlay', '1');
                }
                // A shelf is already one visibility boundary. Hiding its cards
                // separately repeatedly changes the carousel's intrinsic size
                // and makes native scrollbar measurements unlock more layout.
                if (card.parentElement?.closest('[data-testid="component-shelf"]')) continue;
                cards.set(card, {near: true, height: 0});
                measurements.observe(card);
                intersection.observe(card);
            }
        };
        window.addEventListener('resize', () => {
            if (!viewportFrame) viewportFrame = requestAnimationFrame(() => {
                viewportFrame = 0;
                syncScrollers();
            });
            clearTimeout(resizeTimer);
            if (!resizing) {
                resizing = true;
                for (const [node, state] of cards) deferCard(node, state);
            }
            resizeTimer = setTimeout(() => {
                resizing = false;
                for (const [node, state] of cards) {
                    deferCard(node, state);
                    if (!node.isConnected) {
                        cards.delete(node);
                        intersection.unobserve(node);
                        measurements.unobserve(node);
                    }
                }
            }, 180);
        }, {passive: true});
        document.addEventListener('visibilitychange', () => {
            if (!document.hidden) syncScrollers(true);
        });
        document.addEventListener('focusin', event => {
            for (const [node, state] of cards) {
                if (node.contains(event.target)) deferCard(node, state);
            }
        });
        watchCards(document.body);
        let pending = false;
        const addedRoots = new Set();
        let removedCards = false;
        const schedule = () => {
            if (pending) return;
            pending = true;
            requestAnimationFrame(() => {
                pending = false;
                if (removedCards) {
                    removedCards = false;
                    for (const node of cards.keys()) {
                        if (!node.isConnected) {
                            cards.delete(node);
                            intersection.unobserve(node);
                            measurements.unobserve(node);
                        }
                    }
                }
                // Observe only inserted subtrees. Navigation/control updates
                // must not rescan every shelf and card already on the page.
                for (const node of addedRoots) {
                    if (!node.isConnected) continue;
                    let parent = node.parentElement;
                    while (parent && !addedRoots.has(parent)) parent = parent.parentElement;
                    if (!parent) watchCards(node);
                }
                addedRoots.clear();
                syncLayout();
            });
        };
        const landmarks = '[data-testid="home-button"],[data-testid="browse-button"],'
            + '[data-testid="user-widget-link"],#Desktop_PanelContainer_Id,'
            + '[data-testid="home-page"],[data-testid="player-controls"],'
            + '[data-testid="now-playing-widget"],[data-testid="volume-bar"],'
            + '[data-testid="lyrics-button"],[data-testid="control-button-queue"],'
            + '.YourLibraryX header,header h1,.main-view-container,[data-overlayscrollbars-initialize],'
            + '[data-testid="artist-page"],[data-testid="album-page"],[data-testid="playlist-page"],[data-testid="release-date"],'
            + '[data-testid="component-shelf"],[data-testid="adaptiveEntityTitle"],'
            + '[data-testid="entityTitle"],[data-testid="track-list"],[data-testid="playlist-tracklist"],[data-carousel-gridlist-item]';
        // Ignore playback text and virtualized rows. Only remounted controls or
        // page roots can change this layout; scanning the whole page per row
        // update competes with Spotify's own layout work.
        new MutationObserver(records => {
            let changed = false;
            for (const record of records) {
                if (record.target.closest?.('.YourLibraryX header,[data-monet-release-toolbar]')) changed = true;
                for (const node of record.addedNodes) {
                    if (node.nodeType !== 1 || !(node.matches(landmarks) || node.querySelector(landmarks))) continue;
                    addedRoots.add(node);
                    changed = true;
                }
                for (const node of record.removedNodes) {
                    if (node.nodeType !== 1 || !(node.matches(landmarks) || node.querySelector(landmarks))) continue;
                    removedCards = true;
                    changed = true;
                }
            }
            if (changed) schedule();
        }).observe(document.body, {childList: true, subtree: true});
        document.addEventListener('click', event => {
            if (event.target.closest?.('[data-testid="home-button"], [data-testid="search-input"]')) leaveLibrary();
        }, true);
        syncLayout();
    }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', startLayout, {once: true});
    else startLayout();

    const controls = 'button,a,input,textarea,select,label,summary,h1,h2,h3,h4,h5,h6,p,span,' +
        'svg,img,video,audio,canvas,iframe,[contenteditable]:not([contenteditable="false"]),' +
        '[draggable="true"],[role="button"],[role="link"],[role="slider"],[role="checkbox"],' +
        '[role="switch"],[role="row"],[role="gridcell"],[role="menu"],[role="dialog"],' +
        '[role="listbox"],[data-testid="tracklist-row"],[data-testid="progress-bar"],' +
        '[data-testid="LayoutResizer__resize-bar"],[data-testid="volume-bar"],.os-scrollbar';
    function blank(event) {
        const target = event.target;
        if (!(target instanceof HTMLElement) || target.closest(controls) || document.fullscreenElement)
            return false;
        if ([...target.childNodes].some(n => n.nodeType === Node.TEXT_NODE && n.textContent.trim()))
            return false;
        for (let item = target; item && item !== document.body; item = item.parentElement) {
            const style = getComputedStyle(item);
            if (style.cursor === 'pointer' || item.tabIndex >= 0 && !item.matches('[data-overlayscrollbars-viewport]'))
                return false;
            // Leave native scrollbars and the resize grip alone.
            const r = item.getBoundingClientRect();
            if (item.scrollHeight > item.clientHeight && event.clientX > r.right - 14)
                return false;
        }
        return true;
    }
    fetch('/monet-native.json', {cache: 'no-store'}).then(r => r.ok ? r.json() : null).then(native => {
        if (!native || !/^http:\/\/127\.0\.0\.1:\d+\/move$/.test(native.url) || typeof native.token !== 'string')
            return;
        notchMedia = window.MonetNotchMedia?.create({player: () => nativeAPI('PlayerAPI'),
            lyrics: (item, signal) => lyricsView.read(item, signal)}, native);
        root.dataset.monetNativeDrag = '1';
        let press = null;
        const clear = () => { press = null; };
        document.addEventListener('pointerdown', event => {
            press = event.isTrusted && event.button === 0 && !event.altKey && !event.ctrlKey &&
                !event.metaKey && !event.shiftKey && blank(event)
                ? {id: event.pointerId, x: event.clientX, y: event.clientY} : null;
        }, {capture: true, passive: true});
        document.addEventListener('pointermove', event => {
            if (!press || event.pointerId !== press.id) return;
            if (event.buttons !== 1 || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) {
                clear(); return;
            }
            if (Math.hypot(event.clientX - press.x, event.clientY - press.y) < 7) return;
            clear();
            fetch(native.url, {method: 'POST', headers: {Authorization: 'Bearer ' + native.token}}).catch(() => {});
        }, {capture: true, passive: true});
        document.addEventListener('pointerup', clear, true);
        document.addEventListener('pointercancel', clear, true);
        window.addEventListener('blur', clear);
    }).catch(() => {});
})();
