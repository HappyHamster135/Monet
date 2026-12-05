# Monet design

Monet should feel calm and obvious. If something needs explaining, the design
isn't finished.

## Principles

1. **It just works.** Good defaults instead of settings. No terminal for
   everyday use.
2. **One thing at a time.** One main action per screen, one question per dialog.
3. **Plain words.** Say what will happen, in the user's words.
4. **Quiet.** No ads, no badges, no numbers nobody asked for.
5. **Honest.** Say what didn't work and what to do next. Never pretend.

## Words

Short sentences. Sentence case. Talk about games and the PC, not boot entries.

| Write | Not |
|---|---|
| Restart in Windows? | Set BootNext to Boot0000 and reboot? |
| Play on Windows | Launch via Windows Boot Manager |
| Back to Monet | Return to Linux bootloader |
| Windows wasn't found on this PC. | ERROR: no EFI load option matching bootmgfw.efi |
| Your PC will restart. Open apps will close. | Unsaved data may be lost. Continue? (Y/N) |

Buttons name the action: **Restart**, **Play**, **Cancel**. Never "OK" when a
word would be clearer, except where Windows forces it.

### In every language

Monet's words are written in English in the code and translated in `po/`
(one file per language, 29 besides English; `po/monet.pot` is the list).
`tools/make-translations.py` gathers every text from the sources (QML's
`i18n` calls, Setup's `tr`, the helpers' and scripts' `say`, the Rust tools'
`t!`, menu entries and widgets' names) and builds what each part reads:

- `linux/share/locale/<language>/LC_MESSAGES/monet.mo`, one catalog that
  install.sh also links under the names Plasma looks for a widget's words by
  (`plasma_applet_<widget>.mo`, `plasma_wallpaper_org.monet.hours.mo`). KDE's
  own screens that Monet replaces (lock, shut down, the widget gallery, edit
  mode, the password prompt) ask for `monet` by name (`i18nd`).
- `setup/locale/<language>/LC_MESSAGES/monet-setup.mo`: Monet Setup switches
  language as soon as one is picked, and mirrors for Arabic and Hebrew.
- The menu entries' and widgets' own names (`Name[de]=` and the like), the
  apps' plain names (`linux/share/monet/names.tsv`, which `monet-look` gives
  the apps it renames) and the USB stick maker's table (it picks Windows'
  display language).
- `linux/share/locale/<language>@monet/LC_MESSAGES/<app>.mo`: KDE's apps
  that Monet renames (Files, Terminal, Photos...) say their own name through
  their translations, and Qt ends every window title with it ("Home —
  Dolphin"). These small catalogs, one language of Monet's own for each of
  its languages and English, hold only those names (`APP_NAMES`, from the apps'
  own catalogs), and `monet-names.sh` (Plasma sources it as it starts, from
  `plasma-workspace/env`) puts that language before the session's: "Home —
  Files", in Swedish "Filer", and every other word as before. A display
  language picked in KDE's own Region settings comes later in Plasma's start
  and wins: then the titles are KDE's again.
- Scripts say things through `monet-quick say TEXT VALUE...`; the Windows
  setup's progress lines carry their values beside the text.

Every translation keeps the English `%1`s (`--check`, and a test). A text
whose meaning depends on where it shows gets a note (`i18nc`), as "Play"
does for a game and for music. Monet's own windows mirror for right-to-left
languages (`LayoutMirroring` on each window's root).

## The idea: Impression

Monet is painted, not machined. It's named after the painter, so the desktop
is a painting: *Impression, soleil levant* (1872), the harbor at Le Havre in
the morning mist, with one bright orange sun. Everything else follows from it.

- **The Hours.** One harbor in four lights: dawn, midday, dusk and night. The
  wallpaper drifts from one to the next as the day goes, over 45 minutes, the
  way Monet painted the same view at different times: at this place's own
  sunrise and sunset (dawn an hour before sunrise, midday two hours after it,
  dusk an hour and a half before sunset, night just after; the sunrise
  equation, offline, from the Weather widget's place or else the time zone's
  city in `zone1970.tab`, which `monet-light` hands the wallpaper as `Place`),
  falling back to 5, 10, 17 and 21 where the sun doesn't rise and set.
  **The Magpie** (after *La Pie*, 1869) is the fourth: a farm under snow,
  trees in hoarfrost, a wattle fence and gate with one magpie, Monet's
  colored shadows on snow, all laid in strokes of a flat brush.
  **Through the year** hangs one series a season: The Hours in spring, Water
  Lilies in summer, Haystacks in autumn, The Magpie in winter (half a year on
  south of the equator; `monet-light`'s `season_series`). Rain,
  fog and snow there (Open-Meteo, every half hour; Light & Wallpaper turns it
  off) lay a veil of mist over the painting, darker in the dusk and night
  lights, drifting in over three minutes. Two more of his series
  hang beside it, chosen in Light & Wallpaper, each in the same four lights:
  **Water Lilies** (the pond at Giverny from above: no sky but its
  reflection, the willows' reflections falling down it, islands of pads with
  a flower here and there) and **Haystacks** (two stacks in a field after
  the harvest, glowing on the side the light comes from, their long shadows
  colored by it). All are painted by `tools/make-paintings.py` with the same
  brushwork, so each series drifts through the day like The Hours; the
  placard names the one on the wall ("Water Lilies, dusk"). Every stroke is
  laid with a loaded flat brush: its bristles streak the paint, and its
  tail breaks up where the brush runs dry.
- **One sun.** The only bright color is the sun, and it's kept for the one
  thing that matters: **Play**, **Restart & Play**, **Erase & Install**.
- **Glass.** Panels, popovers and app windows are see-through, with the
  painting blurred behind them. Mist while it's light out, smoke after dark.
- **A placard.** Like the card next to a painting in a museum: the time in a
  soft serif, the date, and which light the painting is in.

The design canvas has all of it, clickable: Desktop, Play on Windows, The
Hours, Language, and the installer concept.

## Layout: three islands

No menu bar, no dock. Three floating glass islands along the bottom:

| Island | What |
|---|---|
| Left | The Monet menu (the sun) and Games (the sun as a play button) |
| Middle | Apps and open windows, then Trash. Running apps get a small dab of sun under them: longer for the window you're in, faint when it's minimized, with a warm wash when an app asks for you. Pointing at one raises a pebble of glass |
| Right | Quick Settings, Sound, status icons, the clock. Brightness and Night Light live in Quick Settings, beside Mist and Smoke, so KDE's own Brightness panel (with its second "Dark Mode" switch) stays out. Sound (`org.monet.sound`) is Monet's own, beside Quick Settings rather than in the tray, where KDE gives every item's popover its own header and box: the icon follows the volume, the wheel turns it, a middle click mutes, and its popover has the volume, where the sound plays and the apps playing (wpctl, `monet-quick sound`). KDE's volume item is known but not chosen in the tray; the volume keys and their on-screen level are KDE's audio shortcuts service, which needs no item. The open icon's pebble keeps to its own cell: Plasma grows it by the island's margins on every side, so the style draws it inset by them |

The islands step aside: each is a "dodge windows" panel, so it slides away
when a window comes over it and back when the pointer touches the bottom edge
(KWin's sliding popups, 240 ms going and 200 ms coming). Light & Wallpaper's
"Bar steps aside" keeps them in view. 0.9.0 made it the default and 0.9.1 took
it back: KWin brings a hidden island back only for a pointer pushed past the
last row of pixels, which a pen, a touchscreen or a VM's mouse can't do. Since
0.9.4 `monet-look` sets KWin's `ElectricBorderPushbackPixels=0`, so touching
the edge is enough, the layout has `hiding: dodgewindows` again, and accounts
that hadn't chosen get it once (`bar-steps-aside`). Kept in view, all three
islands are alike: "windows go below" panels, over windows, none keeping room
of its own. Plasma gives an always-shown panel room of its own and KWin stacks
those rooms, so islands stood a bar's height above each other, and the middle
one alone sat flat on the edge (found by the test bench and the owner).

Where the processor draws the screen (a VM, a graphics card whose driver
didn't load: no render node in /dev/dri) KWin leaves every animation out, the
islands' slide too. With 6 or more processor threads Monet keeps them:
`/etc/xdg/plasma-workspace/env/monet-motion.sh` exports
`KWIN_EFFECTS_FORCE_ANIMATIONS=1` before KWin starts.

The placard sits on the painting, top left.

## Color

| Name | Hex | Use |
|---|---|---|
| Sun | `#F2552C` | Play and the one thing to do next. Nothing else |
| Lily | `#357F72` | Accent: selection, toggles, links, focus (lighter `#4DB4A0` on dark) |
| Paper | `#F3F1EC` | Light ground (Monet Light) |
| Smoke | `#242321` | Dark ground (Monet Dark) |
| Ink | `#1C1B19` | Text on light |

Color schemes: `MonetLight` and `MonetDark`. Their title-bar color has an
alpha value, for apps that draw their own title bars.

## Glass

### Spotify appearance trial

`linux/share/monet/spotify` is a local, opt-in appearance layer for the Spotify
Flatpak. It uses Monet's Mist and Smoke paintings behind translucent library,
content and playback surfaces, Fraunces headings, lily selections and a sun
play button. Spotify's window remains opaque: the glass is inside the client,
not a view of applications behind it. The client-reported system color scheme
updates the appearance in both directions without restarting.

The navigation and player arrangement draw on Juxtopposed's
[Spotify UI redesign](https://www.youtube.com/watch?v=suhEIUapSJQ&t=932s):
Home, Browse and Library have visible labels; Library opens Spotify's own expanded
view, including from its collapsed rail. Category filters wrap into readable rows
instead of hiding behind carousel arrows. Following the later player reference,
the compact player puts play/pause first, then previous/next, shuffle, repeat and
the straight timeline on the left, artwork and track details in the middle, and
native tools on the right. Below 1100px the timeline wraps underneath so seeking
and all playback actions remain available. Colored Browse tiles retain a light
text palette even in Mist.

The reference's structure is adapted to Monet rather than replacing Spotify's
data model: saved items, sorting, searching, lyrics, queues and playback still use
native controls. Monet adds two navigation proxies and styles existing nodes; it
does not reparent React-owned content, rebuild virtualized library lists, or invent
unavailable features from the video. A coalesced observer handles native remounts
without polling, deduplicating attribute writes and ignoring playback-text updates.
Player layout opts in only when its expected control structure is present. Real
album artwork, Spotify's recommendation ordering and its existing queue contents
remain intact.

Artist pages have a compact cover and Overview, Albums, Singles & EPs, All
releases, About and More sections. Release tabs use the authenticated client's
existing history router and full discography filters, keeping sorting, playback,
saving and loading native. Clicking a release header, artwork or title expands
its track list; play/save/menu buttons retain their separate actions. “Open album”
opens the album page, which uses a responsive grid: native tracks and actions on
the left, artwork and credited artists in a static, normal-flow column on the
right. The title and controls use content-sized rows, with any extra sidebar
height assigned below them; a compilation's credits cannot push its tracks out
of the first screen. Album credits initially show eight artists, with an explicit
button to reveal all; only visible portraits are requested. Its full height
reserves space above merchandise and recommendations.
Playlists use the same layout, with up to ten artists ranked by track appearances
across the complete, paginated playlist, including collaborative tracks. Albums
and playlists show discovery chips above the credits linking to real Spotify
curated mixes (or artist radio) from the credited artists' native overview data;
they exclude the current playlist and do not assert guessed album genres. Artist metadata and portraits are cached
in memory and loaded two at a time. Main panes at 780 px or narrower return to
Spotify's original compact layout, with the extra sidebar hidden. Artists come
from album and track metadata; available portraits use the native artist query,
with initials as the fallback.

“Most listened to by you” precedes Popular. It uses Spotify's authenticated
`userTopContent` query with `PLAY_COUNT` / `LONG_TERM`, preserving the service's
ranking while filtering by artist. Requests paginate in the background, are shared
and cached in memory for the session, and stop after ten matches or the available
ranking. Compact results also persist in Spotify's account-scoped storage: up to
40 artists and 256 KiB, fresh for six hours with stale results usable during a
background refresh. No separate credentials or audio files are stored. The
artist's main Play starts this ordered context of up to ten tracks with shuffle off; repeated
clicks pause/resume it. Empty or unavailable personal rankings retain native public
playback and show an explicit empty/error state. Profile queries are version-pinned
with the appearance layer, and failures never substitute likes for play counts.
Confirmed native audio/video associations collapse to one audio track at the
earliest position in the ranking. Titles alone never merge remixes or live
recordings. Up to 128 compact associations persist within the same storage
budget, and a shortened top ten is refilled with unique songs. Spotify does not
provide numeric personal counts here, so the adapter does not invent summed
audio/video play counts.
The native menu's title-bar height follows the navigation row's center; CSS alone
cannot position the native three-dot control.
The adapter guards the known page structure and leaves unrecognized artist routes
alone; it does not move React-owned nodes. Asynchronous shelves and route reuse
are handled so section controls neither disappear nor drift above the cover.

Distant shelves and cards keep measured placeholders with explicit
`content-visibility: hidden`; an IntersectionObserver restores them 400px before
they enter view. Focused content stays live. Unlike `content-visibility: auto`,
this does not let native carousel measurements repeatedly unlock off-screen
subtrees. Visible cards reflow during resize, and observers register only on
structural mounts rather than every hover or playback-text mutation. A local
Home scrolling comparison reduced renderer task time from 2.03s to 1.45s;
resizing still showed long frames, so this is not a claim of uniformly smooth
resizing. The bottleneck is Chromium layout, not background compute that moving
to Rust would directly fix.
The outer application grid fills the viewport directly, with zero minimum sizes
on its ancestors and the main pane. This avoids the body's native flexbox
intrinsic-size negotiation during interactive resizing without freezing the
content, throttling native resize events, or changing the display scale.
Play buttons fade in place instead of sliding and scaling simultaneously.
Navigation and playback stay out of view-transition snapshots so rapid clicks
reach live controls. Named content panes retain a short transition, respecting
reduced motion. Spotify's native renderer still has frame-time spikes when
resizing a large feed; this is not a guarantee of a constant frame rate.

Prepare and install the appearance for this account's normal **Spotify** launcher:

```sh
python3 tools/prepare-spotify-theme.py \
  --output "$HOME/.var/app/com.spotify.Client/data/monet/spotify/theme/Apps" \
  --install-default
```

The user-level `com.spotify.Client.desktop` keeps Spotify's app identity, pinned
icon and URI handler, but runs the Monet launcher. An existing personal launcher
is backed up once as `com.spotify.Client.desktop.before-monet`. The former preview
entry stays as a hidden compatibility entry for old pins. `--install-preview`
instead adds only the separate **Spotify (Monet preview)** launcher.
Quit Spotify before switching appearances; an already running instance keeps
its appearance. The launcher's **Open original Spotify** action opens the stock
client. To restore the stock launch behavior, remove the user-level
`com.spotify.Client.desktop` override (or restore its personal backup).
Generated resources live under `~/.var/app/com.spotify.Client/data/monet/spotify/theme`;
neither Spotify's installed files nor its preferences are patched.

The preparation step resolves the installed client's layout classes from their
grid roles and refuses unknown layouts. Installation also saves a self-contained
theme builder and its assets under `~/.local/lib/monet/spotify/source`. After a
Flatpak update, the launcher rebuilds once against the new deployment before
opening Spotify; ordinary launches reuse the prepared copy. Preparation validates
and stages resources before replacing them, keeping `Apps.previous` as a backup.
If rebuilding fails or the layout is unknown, the launcher opens original Spotify.
The explicit Original action and forwarding to a running client skip rebuilding.
No debugging port is enabled by the launcher. Home's top promotional
banner is hidden, including its reserved space. Navigation, sign-in, playback
and account controls remain Spotify's.

The preview uses Spotify's X11 compatibility mode on this Wayland desktop to
support native window movement. Its Linux CEF host consumes CSS drag regions
without starting a move in our local checks. Instead, a small local helper
hands a held-left-button drag on blank space to KWin. It accepts only the
Spotify page origin and a per-launch token, checks that Spotify is focused and
the pointer is inside it, and exposes no other operation. It runs only while
the preview is open; the normal Flatpak permissions are unchanged. Subsequent
launches forward to the running client without replacing its helper. Text,
artwork, tracks, controls, sliders, scrollbars and modified gestures retain
their normal behavior. Without X11 the appearance still works, using the
client's normal window movement.

Validated with the authenticated Spotify 1.2.95.453 client: saved-playlist
navigation, play/pause, queue opening/closing, playlist scrolling, blank-player
dragging without a geometry jump, and 850/1100/1450px windows in both light
modes. Playlist actions wrap when space runs out. Large surfaces use a
pre-softened painting rather than multiple full-panel live blur layers.
Editorial playlist photo/gradient layers outside the scroll route are suppressed
on collection pages, and sticky title/column headers use an opaque Monet surface
so scrolled text cannot show through. The Browse proxy is marked directly rather
than using a document-wide `:has()` selector: native tooltip mutations must not
invalidate styles across the entire page. Transport columns size to their actual
controls so the cover cannot overlap Repeat at compact widths.
Track-row play/pause icons use Monet's foreground in both light modes.
Collapsing the right panel removes its rail and gives the full column back to
the current page. A small panel button beside the profile control reopens it
through Spotify's native action and moves keyboard focus into the panel.
The adapter watches the native inert state, so Queue and other open panels keep
their normal layout. Unknown panel structures retain the original rail.
Saved visibility is restored once at startup; it must not repeatedly close
Connect or Queue when the user opens them. Device-picker actions also persist
their resulting panel state.
Local music videos reconcile their native SDK volume with the active desktop
slider after playback/device transitions and native volume events. This repairs
a stale video volume after a Connect transfer without modifying the slider,
Spotify's cubic volume curve, normalization settings, or system volume. The
check is event driven and skips remote playback, audio tracks and podcasts.
Matched ten-second excerpts of Timeless measured -14.3/-14.4 LUFS at full
volume and approximately -32.4 LUFS at half volume after reconciliation; this
does not guarantee identical loudness for different audio/video mixes.
Track names, artist photography, progress bars and device status each keep an
appropriate contrasting palette. The sample-library fixture remains only a
fixture, not evidence of account or playback integration. Recheck the actual
client when preparing a trial for a new Spotify version.

The player’s Lyrics button opens a nonmodal Monet popup; its expand control opens
the full song page, with Lyrics, Credits and More like this tabs. Collapse returns
to the previous route. The popup stays open across outside clicks, Escape and
page navigation; pressing the player’s Lyrics button again dismisses it without
interrupting playback. Clicking a lyric opens its Genius breakdown inside Notes.
Enabling Notes immediately selects the current playback line, then follows lyric
boundaries as the song plays. Clicking a lyric pins its breakdown until the user
chooses Follow current lyric (or Resume following). The card labels both states.
Manual scrolling pauses text scrolling without pinning the breakdown. Untimed
lyrics use the first visible line. While Notes
is enabled, mint speech-bubble markers and subtle underlines identify lines with
available Genius annotations. A legend explains the markers and lookup status.
Closing the breakdown card reveals the lyrics while keeping those markers visible;
pressing Notes again turns the mode off.
Matching is cached once per song response rather than repeated on playback ticks.
The breakdown only redraws when its line changes; a provider failure requires an
explicit retry rather than triggering requests at each lyric boundary.
The card's explicit Jump to control seeks through the native player.
Dragging the popup's header moves it inside the Spotify window, with the player
controls kept clear. Its relative position is saved and adapts to window resizing.
Header arrow keys move it, Shift moves in larger steps, Home or a double-click
resets placement, and Escape during a drag cancels that move. Pointer capture and
frame-coalesced transforms keep movement continuous without moving the app window.
All eight edges and corners resize the popup live, with generous hit areas and
a visible bottom-right grip. The grip also accepts arrow keys (Shift for larger
steps); Home or a double-click resets the size. Escape cancels an active resize.
The chosen size is saved separately from position. Smaller Spotify windows fit
the popup into the available space; expanding restores the preferred size.
Manual scrolling pauses following until Resume following is chosen. Static mode,
font size, translation choice and controls, and Genius mode are saved locally.
Expanding or collapsing transfers the open/closed breakdown card, pin or automatic
mode, and reading settings without cancelling an in-flight lyric or annotation
request. Pins are specific to the current song; a new song follows its own lyrics.
Replacing Spotify's route host reparents the existing lyrics view to retain state.
Short windows use a compact song header and
icon controls to preserve the reading area. Both Monet light modes are supported.

`lyrics.js` obtains lyrics and track credits through the authenticated client’s
existing request builder. No credentials are extracted and lyrics are not stored
on disk. Timing is line-level; missing timing becomes static text. Translations
are offered only when supplied and aligned by the service. Genius breakdowns are
fetched on demand from its public search and referents endpoints through Monet's
local bridge. The lookup requires a matching title and primary artist, preserves
distinct live/remix/translation versions, and then matches the selected lyric
against annotated fragments. Missing song matches, unannotated lines and network
failures have distinct inline states; no explanation is invented. Content is
rendered as plain text with contributor attribution, review status and an optional
Genius source link. A line click itself never opens a website.

Only the title and artist names are sent to Genius, with no Spotify credentials.
The bridge accepts bounded metadata requests from the authenticated Spotify
origin, constructs fixed Genius API paths, rejects redirects and keeps at most
two network lookups active. Annotation work does not block native window movement.
Both renderer and bridge use bounded 15-minute memory caches; annotation content
is not written to disk. Track changes abort renderer requests, and late responses
cannot replace a newly selected line or song. Errors remain retryable.
In compact views, Notes opens inside the reading area instead of an offscreen grid
column. Its heading, close control and Genius attribution remain visible while
long selections and breakdowns scroll within the card. Wide views keep Notes
alongside the lyrics.
Track changes abort requests and reject stale
responses. A bounded memory cache is shared between views. The position timer
runs only for visible, playing, synced lyrics; only changed line states are
updated. The reading area has its own contained scroller, without live blur.

Lyrics validation on Spotify 1.2.95.453: 25 packaging/bridge/provider tests, 81 synthetic
model/lifecycle checks in `tests/spotify_lyrics.test.js` (evaluate in the prepared
client’s DevTools context), and live popup, route, credits, preference, seeking,
and light/dark responsive checks. The 900×620 window leaves 152 CSS px for full
lyrics and 262 px in the popup, with no horizontal overflow. A 70-step resize
profile recorded 19.5ms median and 70.2ms p95 frames; no samples were attributed
to the lyrics module, but native renderer frame-time spikes remain. Actual-client
resize checks cover all eight handles, movement before release, cancellation,
keyboard sizing, reopen/reload persistence, small-window fitting and restoration,
and visible Genius controls without horizontal overflow at minimum and wide sizes.
Inline Genius validation also covers a real annotation in the running client,
compact 360×420 light/dark popups, full-page Notes, no website navigation on line
click, cached line switching, stale results, text-only rendering and retry states.
Automatic Genius checks cover playback-clock progression, backward seeks, manual
pins, resuming on the same line, Static scrolling, and avoiding retries after
provider errors. Live client checks verify position-following, pinned selection,
expansion/collapse state, and visible follow controls in a 360×420 popup; playback
and saved preferences are restored after validation.

Monet's native Qt theme also allows window movement from empty tab bars,
toolbars and suitable sidebar space, with button dragging disabled. Checked
in Files, Terminal and Documents: these surfaces move the window, while file
selection, terminal text selection and document panning do not. Terminal's
glass is slightly denser (90% Mist, 88% Smoke), and Mist's ANSI colors use
readable ink, including applications that request bright white text.

### Desktop glass

Two kinds, chosen by the light (Quick Settings → Light: Hours, Mist or Smoke):

- **Mist** (dawn and midday): paper at about 10% on the bar, 34% on popovers.
- **Smoke** (dusk and night): smoke at about the same.

Clear rather than frosted, as Apple's Liquid Glass is: the painting's
strokes still show through. The rim catches the light where it falls on
the pane (the top left) and where it leaves (the bottom right), dim at the
other two corners, a lens of light just inside the edge fades into the
middle (`LENS`, thinner on the bar's short islands), and a soft sheen sits
under the top edge. Quick Settings' tiles, sliders and light choices are
pebbles of lighter glass with a bright edge, as in Apple's Control Center.

Behind both: KWin's blur (strength 3, about as soft as the desktop widgets'
`Glass.qml`, no noise, which read as matte, and saturation 1.7 in kwinrc since
KWin 6.7 folded its contrast effect into the blur), so the glass carries the
painting's light instead of looking grey. Popovers, Settings and Plasma's own
popups paint 24% of the background color over it, the bar 10%; fields on the
glass (the menu's search, the Weather's place, a day's note) are pebbles of
lighter glass with a white rim, never darkened wells. KWin blurs whole
pixels with a hard edge behind panels and popovers, so each frame's mask
rounds its corners 1 px inside the glass's, as Breeze does, and the blur
stays under the glass's soft edge instead of making a jagged halo.

Light in the glass: a rim brightest along the top that fades down the sides
(the sides stretch, so it fades over the whole height), the way light gathers
in the thickness of a pane, and a soft sheen under the top edge. A hairline
of ink outside it keeps the edge. In the corners all three follow the glass's
own arc, so they run on from the straight edges without a step. Tooltips
leave the rim out: on glass that small, a bright line just inside the
hairline reads as a second box inside the first.

| Where | How |
|---|---|
| Islands, popovers, tooltips | Plasma style `monet` (`tools/make-plasma-style.py`), radius 22 / 20 / 12, soft shadow that sits lower than the glass. A solid copy of each (`solid/`) and an opaque one (`opaque/`) without compositing, so they never turn into Breeze. Adaptive transparency is off: a window touching the islands leaves them in the glass Settings has, blur and all, even as they slide away (they turned white on the way down) |
| On the glass | The same style draws everything Plasma puts on it, so the app menu, search, the popovers, notifications, the lock screen and Alt+Tab are Monet's too: pebble buttons (radius 8, so check boxes stay round), a well with a lily ring for typing, soft highlights (an ink wash to point, lily for what's chosen), Monet Settings' switch and slider, glass tabs, hairline headings, a lily progress bar and a lily arc for "working" |
| App windows (Files, Kate, ...) | Kvantum themes `Monet` and `MonetDark` (`tools/make-kvantum.py`): glass at the edges (title, toolbar, sidebar), paper or smoke under the content, rounded controls, a soft Lily selection. Menus and tooltips cast a soft shadow, blur with rounded corners, part groups with a hairline and highlight the item in lily, inset from the edge |
| GTK apps (the Store, Flathub's) | `tools/make-gtk.py`: KDE's own colors for GTK first, then paper or smoke, lily and the sun, as named colors and, for libadwaita 1.6 and newer, as CSS variables. GTK 4 apps draw their own title bar, so they also get Monet's window buttons: the sign alone, and under the pointer the title bars' dab (lily, ochre, the sun). Their page and section titles are in Fraunces. `monet-light` puts the sheet in place of KDE's own `gtk.css`, which for GTK 4 also imports KDE's window shape (`kde_window_geometry.css`); Monet's imports it too. Until 0.9.4 that second import made KDE's file look like someone's own, so GTK 4 apps never got Monet's sheet |
| Zen, the browser | `linux/share/monet/zen`, which `monet-quick zen` copies into each Zen profile and imports from `userChrome.css` and `userContent.css` (at sign-in, and as Zen arrives or makes its profile: `monet-zen.path`; before Zen's first start, Monet makes its profile, already dressed). Behind the sidebar and around the page, the painting blurred and washed in paper or smoke (`tools/make-zen.py`); lily for the accent; Monet's paper and smoke for what pops up; radius 12. Tabs: an ink wash under the pointer, the open one on a pebble of paper. The address field is a well with a lily ring while you type; on a page it floats as a sheet with Monet's soft shadow. The space's name in Fraunces. Zen's welcome and its default-browser question are skipped: Monet makes it the browser. A new tab opens on the painting itself, by daylight in Mist and by night in Smoke. Zen follows the PC's light. Its own theme picker can't override Monet's colors; uninstalling Monet gives Zen its own look back |
| Monet Settings | An app window in Monet's frame, as Games: the list on glass, a solid paper page |
| Title bars | Monet's own window frames (`tools/make-decoration.py`, KWin's Aurorae): the app style's glass, so title bar and window are one sheet, radius 14 at the top and 10 below, a wide soft shadow in ink. The buttons are signs brushed in ink; under the pointer a dab of paint swells up beneath the sign (lily to minimize, ochre to maximize, the sun to close). One frame per light and glass (`Monet`, `MonetSmoke`, and `Solid` of each), switched by `monet-light`. While title bars appear when you point at the top (the default since 0.9.8-7), `MonetBare` instead: the shadow alone, and Monet Titles brings the title bar |
| Terminal | Konsole color schemes with opacity and blur; a thin cursor, room around the text, the menu behind a button |

Two global themes carry this into KDE's settings: **Mist** and **Smoke**
(`org.monet.desktop`, `org.monet.smoke.desktop`), KDE's Light and Dark. They
differ only in colors, name Monet's glass app style (`widgetStyle=kvantum`) and
never the wallpaper, so choosing one keeps the glass and The Hours. Until
0.9.4 they named no style, and KDE then wrote Qt's plain Windows style as the
default and dropped the account's: every window and menu turned plain (found by
the owner). `monet-light` puts the glass style back too, at every apply and
right after KDE's buttons (`sync`), unless the account set a style of its own;
and `monet-look` found Kvantum at all only from 0.9.4: it asked with one `ls`
of two library folders, which fails when either is missing (Fedora has only
lib64), so until then KDE's own style drew every app. Picking one on the first page of
KDE's settings keeps Mist or Smoke, and its Automatic is Follow the hours
(`monet-light sync`); KDE's own Global Theme page, with its "Dark Mode", is
hidden. Mist and Smoke are the colors; the painting goes through the whole
day, dawn to night, whatever colors were picked, while Light & Wallpaper's
Through the day is on (and through the seasons with Through the year). Off,
it stays: on midday with Mist, on night with Smoke (`monet-light paint`).
Until 0.9.4, Mist drifted only between dawn and midday and Smoke between dusk
and night; people wanted the day on the wall with the colors they'd picked.

When something in More settings changed how Monet looks, Light & Wallpaper's
**Monet's look → Put back** brings it back for that account in a few seconds,
no restart: `monet-quick look-reset` runs `monet-look --reset` (an update's
pass, keeping the panels, but every one of Monet's settings again, what was
changed since included) and `monet-light paint wall`, which also brings The
Hours back to a desktop where KDE's dialog put another wallpaper (choosing a
painting in Settings does that too: it used to do nothing there). While it works
the card says Putting it back…, then its pill says Done in lily for a few
seconds (it had looked as if nothing happened). Reset this PC
is the heavier way, for every account at the next start.

KDE's System Settings, opened as More settings, says so in its windows' titles
("Display Configuration — More settings"), through the same `<lang>@monet`
catalogs that call Dolphin Files (`APP_NAMES` in `make-translations.py`, which
takes a name that isn't a menu's from Monet Settings' own words).

Switching takes about a second (it took three, and held up the bar): the
switch reads KDE's settings from the files themselves rather than a
`kreadconfig6` for each, the colors, app style, frames and terminal change side
by side, and the painting goes to Plasma only when something about it changed
(`$XDG_RUNTIME_DIR/monet-painted`), so Mist to Smoke doesn't reload it.

Glass is for edges; anything you read sits on paper (or smoke). **Glass** in
Light & Wallpaper is a slider of four steps (`monet-quick glass LEVEL`, saved
as `"glass"` in prefs.json; 0.9.3's true and false are Clear and Solid):

| Step | Panels and popovers | Apps | Frames | KWin's blur | Desktop widgets |
|---|---|---|---|---|---|
| Clear | `monet` | `Monet` | `Monet` | strength 3, no grain | the painting's strokes softened, with the lens |
| Frosted | `monet` | `Monet` | `Monet` | strength 8, grain 3 | blurred twice as much, a heavier wash (`glass-frosted`) |
| Matte | `monet-matte` | `MonetMatte` | `MonetMatte` | strength 12, grain 5 | only the painting's color, no lens (`glass-matte`) |
| Solid | `monet-solid` | `MonetSolid` | `MonetSolid` | (no glass) | paper (`glass-off`) |

Matte's themes are the glass ones taken 70% of the way to solid
(`tools/make-plasma-style.py`, `make-kvantum.py`, `make-decoration.py`): the
painting's color comes through, its strokes don't, and KWin's grain makes it
read as etched glass rather than a grey film. `monet-light` loads KWin's blur
whenever there's glass: on the first sign-in KWin can start without it, and
glass without blur is a sharp see-through window (found by the test bench).

Monet's own app windows (Games, Settings, the Store) are glass too, the way
Settings' column was while it was a sheet of Quick Settings: each window is
see-through, `glaze` (monet-games) asks KWin to blur behind it through KDE's own
library (`KWindowEffects::enableBlurBehind`, called with ctypes, as there's no
Python binding; the request is taken with the window's next frame), and
`WindowGlass.qml` washes mist or smoke over the blur: 42% on Clear, 56%
Frosted, 80% Matte, paper on Solid, following the slider at once through the
same flags as the desktop widgets. The pages stay all paper. Without KWin's
blur (another desktop, a PC whose processor draws the screen) they're paper.
Monet picks Solid by itself where the processor draws the screen (no graphics
driver, or a virtual machine), until it's chosen. `glass-off` also makes the
lock screen skip its full-screen blur: with the widgets' live frost, the two
heaviest things to draw on an old PC.

An older PC (8 GB of memory or less, or `/sysroot` on a spinning disk:
`monet-quick older-pc`) gets three things at each sign-in from
`monet-session`: `~/.config/monet/glass-lite`, so `Glass.qml` frosts to the
edge without the lens's second grab and blur; Baloo's "only basic indexing"
(names, not contents), once, unless it's been set; and Steam's autostart
hidden by a user copy marked `X-Monet=true`, with Steam started 45 s later
by a transient `monet-steam-later` timer. A PC that's no longer older gets
its glass and Steam back; a Steam autostart of the user's own is left alone.
The answer is kept in `~/.cache/monet/older-pc` with the Monet version and
`MemTotal` it was worked out for, so Python starts for it only when those
change.

Every PC's sign-in leaves what can wait until the desktop is up: framing the
apps Monet hasn't painted, games on the right graphics and Zen's look run
as `monet-session --later`, a minute after sign-in at nice 19 and idle I/O
(a transient `monet-after-sign-in` timer), and only when this Monet, the
menu's app folders, Zen's profiles or the graphics the PC starts on changed
since they last ran (`~/.cache/monet/apps-seen`); while signed in, their
`.path` units keep them current.

Games on the right graphics (`monet-look --games-gpu`): a menu entry's
`PrefersNonDefaultGPU` starts an app on the graphics the PC doesn't start on
(`boot_vga`), the strong one on a hybrid laptop but the weak one on a desktop
that starts on its card with the processor's graphics on too, and Steam's
entry has it (its games inherit it). Which graphics are the processor's:
Intel's on the root bus (`00:02.0`), a Ryzen's behind AMD's internal bridge
(`00:08.x`), never NVIDIA's; anything else is a card (or a laptop's chip)
behind a port of its own. On a laptop (a battery that isn't a device's, or
the firmware's chassis type) with NVIDIA's driver, starting on its built-in
graphics, games and emulators get copies of their entries that ask for the
NVIDIA chip (`X-Monet-GPU=prefer`). On a PC that starts on a card with the
processor's graphics present, every entry that asks for the other graphics
(`PrefersNonDefaultGPU` or KDE's `X-KDE-RunOnDiscreteGpu`) gets a copy
without it (`X-Monet-GPU=default`). The copies are marked `X-Monet=true`,
made again when the original changes, and taken back (`monet-profile
remove`, only while they're as Monet made them) when the PC no longer needs
them; a person's own copy is left alone. Steam starting with the PC needs
none: systemd's autostart doesn't read the key. Before the sign-in screen, `monet-ready-boot` only starts after a
trip to Windows, and `monet-keep-prepare` stops starting once
`/var/lib/monet/home-subvolume` says the homes need nothing more.

While you use the desktop, two of Monet's services keep it responsive.
`monet-rest` (`monet-rest.timer`, every two minutes, a look at
`/proc/meminfo` while there's room) rests the apps you've left when memory
runs low: their least used memory goes to zram (the unit's cgroup
`memory.reclaim`), never an app with a window on screen, playing sound, at
work, or with a game in it. A game is a process whose environment names one
(Steam's `SteamAppId`, `SteamGameId`, Proton's `STEAM_COMPAT_APP_ID`, not 0;
Lutris's `LUTRIS_GAME_UUID`), Wine's server (any Windows game or app) or
gamescope; read only of the units otherwise left, since a paused game
brought back from zram stutters for minutes. While one runs anywhere in the
account, KWin is asked which windows are on screen every ten minutes at most.
`monet-priority.service` decides who gets the PC first. Steam's shader
processing (`fossilize_replay`, which "Processing Vulkan shaders" and the
background pre-caching run on every processor) gets niceness 5, preserving an
existing lower CPU priority, and best-effort I/O priority 7. This lets compilation
make progress under load while interactive apps keep a larger CPU share.
Its helpers and threads inherit the priority. It reads only
`/proc/PID/stat` of each process (the tool's own `exe` and `status` too),
remembers what it has done by process number and start time, and looks
every two seconds while `~/.steam/steam.pid` names a running Steam,
otherwise every half minute for Steam alone. And games come first, as in
Windows' Game Mode: the Monet Work KWin script tells it (`org.monet.Priority`
`Front`, a quarter second after a change, only when it differs) the process
of the active window and of any window full screen on another screen. When
one of their units has a game in it (`monet-rest`'s test) for two seconds,
every other unit in `app.slice` gets `CPUWeight=20` and `IOWeight=20`
(`systemctl --user set-property --runtime`, only weights above that, what
they were noted in `$XDG_RUNTIME_DIR/monet/priority.json`), and every ten
seconds after, apps that started or began to play sound are seen to. Never
the game's unit, one in front beside it, an app playing or recording sound,
the desktop's own services (Plasma, KWin, PipeWire, portals, polkit, input
methods, Monet's) or anything outside `app.slice`. Weights only count under
contention. They're put back exactly when nothing in front is a game any
more, when the service stops (SIGTERM), and after a crash at its next start
from the note; being `--runtime`, signing out ends them anyway.

Monet comes in two images from one Containerfile (`ARG BASE`): `monet`, on
Bazzite's NVIDIA image (NVIDIA's open driver, Turing and newer: GTX 16 / RTX
20, PCI ids from `1e00`), and `monet-amd`, on Bazzite's AMD and Intel one
(Mesa, whose nouveau also draws with older NVIDIA cards). Both installers
choose by the PC's graphics: the kickstart's `%pre` writes the
`ostreecontainer` line it `%include`s, and Monet Setup uses `pc.image_for`.
Updates follow the image installed.

Monet Setup checks the PC from its first page (`setup/monet_setup/pc.py`):
under 3 GB of memory can't install; an NVIDIA card older than Turing (alone
or beside built-in graphics), or under 7 GB, is said on Ready.
UEFI needs no check: the stick only starts that way.

KDE's System Settings and other apps written in QML keep solid backgrounds
(they draw their own), in Monet's colors. That's why Monet has its own
Settings in front of it.

## Type

- **Fraunces** (SuperSoft, 72pt optical size; SIL OFL, shipped in
  `linux/share/fonts/monet`) for moments: the clock, titles, greetings,
  window titles.
- **Inter** for everything you read and click. Regular and semibold.

## Icons

- **Monet**: the sun and three strokes of its reflection. No container.
- **Games**: the same, with the sun turned into a play button.
- **Every icon is a small oil painting** (`tools/make-icons.py`): short
  strokes of unmixed color side by side, shadows in violet and blue instead
  of grey, light in warm cream, and paint thick enough to catch the light
  from the top left. No tile or circle behind them.
- **Motifs from Monet's world, not a computer's:** a painter's palette for
  Settings, a night canvas on an easel for Terminal, the harbor's masts
  rising like a graph for System Monitor, a market bouquet for the Store, a
  garden pot from Giverny for Trash. KDE's apps too: a gilt frame
  (pictures), an open book (documents), an abacus, a little stage (videos), a gramophone (music),
  a sunflower (disk usage), a letter and quill (text), a chest (archives),
  a box camera (screenshots). The app menu's categories as well, and
  Monet's widgets: the sun behind a cloud (Weather), the card beside a gilt
  frame (Placard). In a bar Plasma asks for Trash's "-symbolic" names, so
  the pot's painting answers those too, and Files' menus get the pot's ink
  sign from the menu-size folder, which comes first.
- **Toolbars and menus are ink too**: the signs KDE's standard menus and the
  everyday apps' toolbars ask for (save as, print, recent, find and replace,
  zoom to fit, full screen, rotate and crop, shuffle and repeat, and so on),
  brushed like the bar's and tinted with the light, so no flat Breeze sign is
  left among them. Rotate sweeps round a picture's corner, so it never reads
  as the padlock.
- **Big apps people add keep their own marks**, painted the same way, so
  they're known at a glance: Zen's three rings as ripples on a night pond,
  Discord's Clyde in blurple, Spotify's green sun with its three waves,
  OBS's three wheeling rings, Krita's veils of color under its brush,
  LibreOffice's pages with the corner folded in each app's color,
  Thunderbird's blue bird round a letter, Chrome's wheel, VLC's striped cone
  and Telegram's paper plane. For games: Heroic's shield and sword, Prism
  Launcher's colored hexagon, RetroArch's space invader, Bottles' three
  bottles. For making things: GIMP's Wilber with his brush, Blender's orange
  eye, Kdenlive's clips and playhead, Audacity's headphones round a wave, VS
  Code's folded ribbon, Obsidian's crystal, Signal's bubble in its ring of
  dashes. Each answers its Flathub name and its plain one.
- **Every other app sits on Monet's canvas**: a small primed canvas, painted
  once (`frame-canvas.png` in textures), with the app's own icon on it and
  the paint's relief (`frame-relief.png`) laid over both, so a flat icon
  looks painted too. `monet-quick frames` makes them in the account's own
  copy of the theme, found before the PC's: at sign-in and whenever the
  Store adds or removes an app (`monet-frames.path`). It frames each menu
  app Monet hasn't painted with the icon KDE would have shown (Breeze's,
  then the app's own), takes a frame away once Monet paints that app or it
  is gone, and leaves any icon it didn't make alone. Steam's games get one
  too.
- **Account pictures** (`tools/make-avatars.py`, what Change Avatar offers):
  pieces of The Hours and small paintings from Monet's world (a water lily,
  poppies, the Japanese bridge, a haystack, the magpie, irises, a parasol,
  a sailboat) with the icons' brush, square to the edges since they're
  shown round. On the image they replace KDE's dragon and photos.
- **Folders** are cut from the paintings: the front of each folder is a piece
  of one of the Hours (Home and the plain folder at dawn, Desktop at midday,
  Pictures, Music and Videos at dusk, Downloads and Games at night), with a
  small white mark for what's inside. Documents is paper with lines of ink.
- **Files** are sheets of paper with something painted on them: lines of
  ink for text, three inks for code, a piece of dawn for pictures, a note
  for music, dusk with the play sign for films, a wax seal for PDFs, a lily
  grid for spreadsheets, the play sign for programs; archives are the chest.
  **Drives** are what a painter carries colors in: a paint box for disks, a
  tube of paint for USB sticks, a disc for discs. Breeze has an icon for
  nearly every exact file type, found before the generic one, so `aliases`
  lists the names and `install.sh` links them to the paintings.
- **The bar's signs** (sound, network, Bluetooth, battery, brightness, media,
  notifications, clipboard, drives, the arrow that opens the rest) are
  brushed in ink, tapering like a brush, and recolor with the light. Sleep is
  the moon, shut down the setting sun. Plasma 6.7 takes them from the icon
  theme by name (`status/`, drawn with the Plasma style's brush), never from
  the Plasma style, and tints them because the theme follows the color
  scheme. A drive gets its sign under its exact `-symbolic` name, or KDE would
  shorten the name to its painting.
- **Message boxes** (Monet's own questions and every app's) carry the same
  ink: a ring with i or ? in lily, ! in amber, a cross in vermilion, a tick
  in green. Never Breeze's warning triangle. Monet's questions are questions
  (a question sign, the answer on the button), not warnings, and when
  something fails the box says why in plain words, with the details behind
  a button instead of a file's path.
- **One grid.** Every motif is laid out on a 128 grid and fills about 0.8 of
  it along its long side, centered, so the dock reads evenly. Painted at
  512 px, kept at 256 inside SVGs.
- **What Bazzite brings** gets Monet's motifs too, so nothing on the dock or in
  the menu is someone else's: a window thrown open onto the harbor for the
  browser, a locomotive steaming into Saint-Lazare for Steam, a rowing boat on
  the Seine for Lutris, the Japanese footbridge at Giverny for Bazzite Portal,
  a sealed letter for Flatseal, market crates for Warehouse, a brass gear for
  Gear Lever, pigment jars for DistroShelf, a balloon for ProtonUp, a watering
  can for Waydroid, piano keys for Input Remapper, café cups for the forum, a
  teapot for Bold Brew. Bazzite's own entries name their pictures by path, so
  the image points them at these.
- **Menus and toolbars** get signs brushed in ink like the bar's (in the
  icon theme's `actions/`, recolored with the light): the desktop's
  right-click menu, Files' toolbar and context menu, the power buttons.
  Names that are also settings pages get their sign only at menu size
  (`actions/16`, first in the theme's folders), so More settings keeps its
  swatches. Signs Monet hasn't drawn yet are Breeze's, in Monet's colors.
- Everything is in the `Monet` icon theme (`tools/make-icons.py`). Games keep
  their covers.
- **After an update**, KDE would draw Monet's new pictures with what it
  measured in the old ones (it keeps that by file and time, and on Monet's
  image every file keeps its time), so `monet-fresh` clears KDE's caches
  once, at the first sign-in of a new version, before KWin and Plasma start.

## Pointer

`Monet-cursors` (`tools/make-cursors.py`): ink with a paper edge and a soft
shadow, at 24 to 64 px. While something works, Monet's sun breathes over its
rippling reflection, as at start. Resize, move, text, hand and the rest in
the same ink; anything not drawn falls back to Breeze.

## Starting and signing in

- **Boot screen** (Plymouth `monet`, shared with Monet Setup): black with a
  small dim wordmark. Restart and shutdown stay black; the next boot never
  brings back a full-brightness painting. Disk-password prompts remain white
  text with a dot per letter. Built into the image's initramfs.
- **Sign-in** (KDE's Plasma Login Manager, as Bazzite's desktop has it): the
  harbor at night, with Monet's fields, buttons, colors, icons and pointer
  (its home links to Monet's at every boot). Its layout is built into it, so
  it stays KDE's.
- **Lock screen** (`linux/share/monet/lockscreen`): at rest, the painting
  and the desktop's placard, low on the left. A key or the mouse softens the
  painting (blurred, washed in mist or smoke) and raises a sheet of glass
  (Rise): your face or your initial on a dab of lily, "Welcome back" in
  Fraunces, the time and date, the password well and the sun to unlock,
  then Sleep and Switch user. A wrong password shakes the sheet. Plasma 6.7
  reads the lock screen from its desktop shell, not the global theme, so the
  image puts `MonetLockScreen.qml` beside KDE's files there and swaps KDE's
  `LockScreen.qml` for one that opens Monet's, or KDE's own if Monet's can't
  load. Everything that unlocks works as in KDE's `LockScreenUi.qml`.
- **Restart and shut down** (`linux/share/monet/logout`, put into both global
  themes' `logout/` by install.sh): the desktop softens behind a sheet of
  glass with one question. Asked to restart, shut down or sign out, it says
  "Restart now?" in Fraunces, counts down from 30 ("Your PC restarts in 30
  seconds. Open apps close, so save your work first.") and puts the sun on
  the answer beside Cancel. From the menu's power sign, Ctrl+Alt+Del or the
  power button, it offers all of them under your face and "See you soon":
  the moon to sleep, restart, the setting sun to shut down, sign out. Going
  ahead, the screen fades to night (Sunset) first; Esc or a click outside
  cancels; a key on any screen stops the countdown on all of them (`timer.js`).
  KDE's logout greeter shows KDE's own if this can't load.
- **Password prompt** (`image/password`): when an app needs more rights, a
  sheet of paper or smoke says "Allow this?", what the app wants in its own
  words and for whom, then the password well, Cancel and the sun to allow;
  Details shows what exactly is asked for. A wrong password shakes it. KDE's
  agent builds its page into itself, so the image builds the agent (the same
  version as its Plasma) with Monet's page instead, keeping KDE's inside for
  when Monet's can't load, and starts that build in KDE's place. If the
  build fails, the image keeps KDE's prompt.

## Widgets

Like a desk: glass cards on the painting, added from the desktop's widget
gallery. A fresh desktop has the placard, Weather and Calendar: on the image a
new account starts with Monet's look, so Plasma lays them out itself as it
first starts, and `monet-widgets` gives any desktop without Weather or Calendar
all three, once (one laid out before there were widgets, or where Plasma's
first layout found no desktop). It looks at every desktop whatever its
activity, and counts it done only once Plasma had one, so a slow first start
is tried again at the next sign-in.

- **The glass** (`linux/share/monet/widgets/Glass.qml`, copied into each widget
  by install.sh): widgets share the desktop's surface with the wallpaper, so
  KWin can't blur behind them. The glass finds The Hours in the scene and
  shows the patch of painting it covers (following the light as it drifts,
  and the widget as it's moved), as through clear glass: the strokes only
  softened, washed lightly in mist or smoke, and along the edge a lens that
  magnifies and brightens them, fading into the middle. The rim catches the
  light at the top left and bottom right (a Shape ring with a diagonal
  gradient); a hairline and a soft shadow outside. Elsewhere, or with glass
  off, paper.
- **Weather**: the temperature in Fraunces, the sky painted beside it (the
  sun and its reflection for a clear day, a crescent at night, clouds, rain,
  snow, fog, a storm) and the next four days. Setup's city supplies the first
  place and its country's Celsius or Fahrenheit convention, independently of
  the interface language. Its coordinates come from tzdata, so an offline
  install can prepare Weather too. Forecasts come from Open-Meteo: no account,
  only the place is sent. Another place is chosen right on
  the card ("Where are you?", a town, then one of three matches), never in
  KDE's settings window; click the place's name for another. Saved places
  and unit choices survive later sign-ins and upgrades. Every place
  chosen is kept (`places`, in order): ‹ › beside the name go through them,
  each keeps its last forecast so going back is instant, and the widget's
  right-click menu adds one or forgets the one shown.
- **System**: a dial each for the processor, the graphics and the memory,
  a stroke of paint in lily, ochre past 60% and the sun past 85%, the
  temperature (or the memory used) beneath and the network along the foot.
  KDE's own sensors (`org.kde.ksysguard.sensors`, as System Monitor); of two
  graphics chips the busier counts, and a part the PC can't measure leaves.
- **Recently Played**: the games played last (`monet-quick played`, newest
  first): Steam's (the appmanifests and each account's localconfig, Steam's
  tools left out), Heroic's (its `store/timestamp.json`), Lutris' (`lastplayed`
  in its pga.db) and the ones Monet sent to Windows (`monet` records each
  trip's game in `~/.local/state/monet/played-windows.json`); the latest of a
  game played on both sides counts. Each its tall cover (Steam's picture cache
  or its store's, Lutris' cover art) or a painted card with its name, and
  when it was played; the sun comes up over a cover under the pointer, and a
  click starts it the way its launcher does (`monet-quick play`), or, for one
  played in Windows last, asks before restarting there (`monet play …
  --confirm`, as the app menu's games). As many as the card is wide.
- **Timer**: the sun goes round a ring as the time runs out; 3, 5, 10 or 25
  minutes, or the wheel over the time. The end is kept, not the count, so it
  keeps going if Plasma starts again; when it's up, `monet-quick ring` says
  so in a notification and plays the sound theme's alarm. **Focus** makes it
  a plein-air session: Do Not Disturb until it ends, and The Hours runs a
  whole day, dawn to night, over the session (`monet-quick focus`, which
  hands the wallpaper `Focus=start,end`).
- **World Clock**: towns from KDE's time zones (their names in your
  language), each a little face, paper by day and smoke by night, how far
  ahead or behind it is, and its time in Fraunces.
- **Batteries**: everything with a battery, as Apple's widget has it, from
  UPower (`monet-quick batteries`, every minute): this laptop first, then
  the mouse, the keyboard, controllers and headphones, each a ring of paint
  round its sign (Monet Settings' device glyphs), lily while there's plenty,
  ochre under 20% and the sun under 10%, and a dab of the sun beside the
  number while it charges. With nothing to show, a line saying what will.
- **Calendar**: just the month at first, in Fraunces, today on a dab of
  the sun. The arrows or the wheel turn the month, a click on its name comes
  back to today; the arrow keys move the chosen day. A click chooses a day:
  a day with a note has a dot of lily (point at it to read the note), and
  the line under the month says the chosen day's note, or "Nothing planned".
  The Notes button, that line, or a click on the chosen day brings the notes
  out in a panel beside the card (on the side the month reads towards):
  the date in Fraunces (today's in the sun's color), ‹ › to the day before
  or after, Today, the note on a sheet, kept as you type, and what's coming
  up. Wide enough, month and notes sit side by side on the card.
- **Clock** (in the right island, instead of KDE's): the time over the date
  in Inter; a click opens the day in Fraunces and its month, drawn as the
  Calendar draws it, and the same notes come out beside the month. Both
  widgets share `Month.qml`, `DayNotes.qml` and `NoteStore.qml`
  (`linux/share/monet/widgets`, copied into each package by install.sh);
  the notes themselves are `monet-quick notes`/`note`, one JSON file by date
  (`~/.local/share/monet/notes.json`), written whole and swapped in, so a
  note written at the clock shows on the desktop. The Calendar's older
  notes, kept in its own settings, are handed over once (`notes-merge`,
  which never writes over a day already kept).
- **Now Playing**: the cover, the track in Fraunces, back, play or pause on
  the sun, and next; a thin line of how far along, the time gone and left
  at its ends, to click or drag; the cover brings the player forward. With
  nothing playing, the empty stage and "Play something with": chips for the
  music apps there are (`monet-quick music`, the PC's own player first), or
  the Store to find one.
- **Note**: paper pinned with a dab of lily; kept as you type.
- **Photo Frame**: your Pictures in a gilt frame, a new one every ten
  minutes, fading from one to the next; ‹ › on pebbles of glass while
  pointed at, and a click opens the picture in Photos.
- **The gallery** (`linux/share/monet/explorer`), after the way a Mac edits
  its widgets: from the desktop's right-click menu (Add or Manage Widgets,
  which KDE leaves out of it and `monet-fresh` puts back before Plasma
  starts) or Settings → Light & Wallpaper → Edit widgets. Missing right-click
  bindings are repaired even when an older menu migration already ran; an
  explicit disabled or alternative mouse action stays. Glass down half the
  screen with "Widgets" in Fraunces and Done; down its left a search well and
  Monet's widgets for where you're adding one (the desktop's or the bar's),
  each with its painted icon, then More widgets; beside them big cards, two
  side by side or the chosen one alone, each with the widget's name, what it
  does, a picture of it, + Add in lily, and "On your desktop" with Remove for
  the ones out already. Everyone else's widgets (KDE's too) are a plain list
  under More widgets. Click a card to add it, or drag it where you want it.
- **The desktop's right-click menu**, as Windows has it: Create New, Paste,
  Undo and Icons (Files' part), Open Terminal and Add or Manage Widgets, then
  **Display settings** and **Personalize**, which open Monet Settings' Display
  and Light & Wallpaper pages, in Windows' own words in each language. The
  Hours adds those two (a wallpaper's entries are the only ones Plasma's menu
  takes in), with the runner that opens Settings made only when one is clicked,
  as the lock screen shows The Hours too. KDE's Desktop and Wallpaper and
  Display Configuration (they opened KDE's dialogs), its edit mode, Lock Screen
  and Show Logout Screen are out (`monet-fresh`, once per account, again after
  a fresh layout). With a wallpaper other than The Hours, Light & Wallpaper's
  Put back brings it and the two entries back.
  The pictures are just the widget, cut out with its shadow: its glass as
  it frosts The Hours, but no painting around it. In mist and in smoke
  (`contents/screenshot.png` and `screenshot-smoke.png`, which KDE's
  gallery shows too); the bar's are their islands. Plasma reads the gallery
  from its desktop shell, so the image keeps KDE's as `KdeWidgetExplorer.qml`
  and swaps in a `WidgetExplorer.qml` that opens Monet's, or KDE's if
  Monet's can't load.
- **Edit mode** (`linux/share/monet/editmode`), while the gallery is open or
  after a press and hold on a widget: Plasma shrinks the desktop beside the
  gallery, as the column of current widgets on a Mac. Monet puts it in a
  frame of paper or smoke on a wash of mist or smoke, with a line on how to
  move, resize and remove widgets, More (bars and desktops), Add widgets and
  Done. KDE's edit mode blurs the whole desktop behind the frame and draws it
  twice, at every change, which stutters wherever the processor draws the
  screen (as in a virtual machine); the wash doesn't. Shell file, kept KDE's
  and swapped as with the gallery (`DesktopEditMode.qml`). The bar's islands
  stay on one row: while editing, Plasma gives each its own strip of the screen,
  and KWin used to pile them up a bar's height apart. Monet Snap moves each one
  back down. Plasma widens the islands for editing a moment after it piles them
  up, so the move uses the new width (worked out from where KWin put the
  island), not the one it still has; using that would have sent Plasma's
  width back to it.

## The menu

The sun in the left island (`org.monet.menu`, instead of KDE's Kickoff):
one sheet on the popover's glass. At the top a search well, typed into
straight away; then **Pinned**, six to a row, and **Recent**, the files you
opened last, each with where it is. All apps lists everything from A to Z
under letters in Fraunces, and typing anywhere searches apps, files and
settings at once, with lily on the result Enter opens. At the foot, your
face (or your initial on a dab of lily) and name, which open Accounts, then
Lock and the power sign, which asks on the restart and shut-down screen.
The Meta key and Alt+F1 open it. Right-click an app to pin or unpin it.

KDE's menu models do the work (`org.kde.plasma.private.kicker`), so the
pins are KDE's: a new account starts with Monet's (`kicker-extra-favoritesrc`)
and one that had KDE's menu keeps its own. `monet-look` puts it where KDE's
menu was on kept panels, with its shortcut, once.

## Apps

**Apps and Games** keep the last working library when a refresh fails. A first
load says Loading, and a failed read has Try again, reachable by keyboard.
Overlapping refresh requests wait for one fresh follow-up. An unchanged list
keeps its scroll position and keyboard selection. Alt+Left and the mouse's Back
button return from a detail page; an open confirmation is dismissed first.
Games puts sorting below its heading on a narrow window. Its covers, pages and
dialogs remain visible when Qt uses its software renderer.

Monet's own windows return to their maximized or fullscreen state when opened
again after minimizing. Maximized window controls reach the top and right screen
edges. Settings and the Store preserve a normal window's chosen size when it
fits the screen; only an oversized window is reduced to leave room around it.
This also prevents Wayland's temporary Windowed state during minimization from
shrinking a maximized window.

Escape in Settings dismisses an open form or confirmation and returns focus to
its opening control. An in-progress password change or recovery operation stays
open. Without a question to dismiss, Escape clears search, then closes Settings.
Unreadable helper replies keep the expected object or list shape, so search can
report a failure and accept another attempt.

**Files** (Dolphin with the Monet app style): glass title, toolbar and
sidebar; the files on paper; folders big enough to see their paintings
(80 px, previews on); a soft Lily wash for the selection instead of a solid
block.

Downloads start on the account's Desktop (including its localized name).
An existing custom download folder stays. A folder's right-click menu has
**Set as download path**, which updates XDG user directories and Browser's
download preferences; Browser takes the new directory after restarting.
Old downloads remain where they were. Settings → Storage shows the active path.

Double-clicking an archive opens **Extract archive**, initially targeting a
new folder on the Desktop. Drop a destination folder on its box to extract
there, or use Choose location and Extract. Ark handles formats and passwords;
Files opens the result. Existing folders are never overwritten, and partial
output stays available after failure or cancellation. **Extract and find
applications** remains a separate right-click action.

**Quick preview** opens with Space while a local item is focused in Files.
Space or Escape closes it; inline renaming still accepts spaces. Images,
the first PDF page, text, Word/OpenDocument text and archive listings are read
in a disposable worker with a timeout and bounded output. Preview never
extracts an archive or runs its contents. Open in application uses the usual
file association. The image's native Files build adds Preview and Transfers
to its Tools menu and carries Wayland activation to the preview window.

**Desktop stacks** are optional, from the desktop's right-click menu or the
widget gallery. Type and Date group the real Desktop's files without moving
them. Groups expand to file actions and previews. The widget temporarily
hides ordinary desktop icons using Folder View's filter and saves its previous
values. Turning stacks off or removing the widget restores those values;
later custom filters win. Sign-in repairs a stale filter after an interrupted
removal. Each screen/activity keeps its own saved filter.

**Transfers**, in the bar and Files' Tools menu, combines Plasma's native KIO
jobs with Store downloads and Monet's extraction queue. Native copies keep
their existing undo history. Pause/resume/cancel are offered where the job
supports them; failed, cancelled and interrupted extractions and Store jobs
can be retried. Extraction runs independently of its dialog, reveals the
finished folder, and keeps partial output on failure. Retrying reserves a
different folder. Native Ark progress for an already represented extraction
is hidden to avoid duplicate rows. Browser downloads appear here when the
browser exposes native Plasma jobs; this does not change browser extensions.

Files' new defaults skip background directory-size counting and remote
thumbnails, preserve explicit settings, and reuse an existing Files window for
external locations. The native roles updater yields after a 32 ms work budget
instead of 200 ms and prefetches two pages each way instead of five. Visible
items keep priority and normal image previews remain enabled. These are work
budgets, not a measured claim about overall folder-opening speed.

Setup's continent and city also choose the clock format and measurement locale,
without changing the chosen interface language. The same regional module seeds
older accounts before Plasma starts, once, preserving explicit saved choices.

**Monet Settings** (`monet-settings`, its window `share/monet/settings-app/MonetSettings.qml`):
one window, about 1000 × 780. What other systems have, Monet's way: Sound
lists the apps playing and gives each its own volume (`wpctl` streams, as
Windows' mixer does); Quick Settings picks where sound plays under its
volume; Wi-Fi offers a hotspot (NetworkManager's own, named after the PC
with a password it makes up, both shown); and Power & Sleep, where the
battery can do it (`charge_control_end_threshold`, as on ThinkPads),
offers Protect the battery: charging stops at 80% (`monet-charge`, the one
root program Monet's polkit rule allows besides `monet`, kept in
`/var/lib/monet/charge-limit` and put back at every start by
`monet-charge.service`). A new account's first sign-in opens Settings on a
welcome page (`monet-quick open welcome`, once): Quick Settings, the
widgets, Play on Windows, the light and search, each with its way there. Play
on Windows offers Ready when you come back (off until chosen, as it signs
in without asking first): Linux can't hibernate with Secure Boot (the
kernel's lockdown), so Monet can't stay in memory while Windows runs
(and Windows doesn't either: Back to Monet restarts it, as a hibernated PC
stays off until the power button); instead, `monet-ready-leave.service` arms at shutdown when
BootNext is Windows' boot manager, `monet-ready-boot.service` (before every
sign-in screen) writes a one-time `[Autologin]` for `plasmalogin` when the
trip is fresh (a day at most) and clears it otherwise, and the session's
`monet-ready-lock.service` (after KWin, before plasmashell) locks a sign-in
whose PAM service is `plasmalogin-autologin`, so the lock screen shows
first and the desktop starts behind it. About shows the last start: the
PC's own (firmware), Monet's (loader, kernel, system: `systemd-analyze`)
and the desktop's (sign-in to plasmashell), and **Save a report** writes one
text file into Documents (`monet-quick report`): Monet's version and `monet
doctor`, `rpm-ostree status`, the PC (DMI, `lscpu`, `lspci -nnk`, `lsusb`, disks),
the screens and KWin's support information, battery (`upower`), network,
radios, Bluetooth and sound, the start's timing, failed services, this start's
errors and the kernel's warnings, sleep and waking, the session's errors,
Monet's services, the start before's errors and how it ended, a week's
crashes, and Monet's records (trips to Windows, going back, Windows' setup),
each cut to its useful end. Headings in English, for whoever it's sent to; it
stays on the PC until it's sent, and a notification shows it in Files. On the glass: the name in Fraunces, search,
and the pages, each marked by a swatch cut from the paintings with a white
glyph, in three groups: the light, the network, printers, the screen, sound,
the clock and you; the pointer, power and locking, privacy, notifications,
accessibility, default apps and storage; and games and controllers, Windows,
Updates and About. Every page is Monet's own, each with a "More…" button at
its foot for KDE's page of the rarer settings. A pebble of glass glides to the page
you're on. On the paper: the page under its swatch, title and a line saying
how things stand ("Connected to Harbor"), in rounded cards with switches
(Lily when on), devices with what they are (headphones, a controller, a
mouse) in a chip that turns lily while connected, and the sun only for
Restart in Windows. Updates looks for a new Monet, app updates and the PC's
own firmware (UEFI, disks, docks: fwupd, from their makers through LVFS)
together, and installs each from its own button; firmware that installs
during a restart says so. Monet and the apps also update by themselves once
a day (`monet-update.timer`, at low priority: the apps at once, a new Monet
put in place for the next restart, never while you work), until Update
automatically is turned off (`monet auto-updates off`, kept as
`/var/lib/monet/auto-updates-off`). Bazzite's and KDE's own updaters stay
masked, so only Monet's runs. Betas are for whoever turns on Show beta
versions (kept in Settings' own `settings.conf`, not the PC's): the check then
also asks `:beta`, and offers the newest beta that's fully out and newer than
this Monet, with its release notes and its own Install beta. That switches the
PC to the beta's own tag (`bootc switch --enforce-container-sigpolicy
…:0.9.8-7-beta.1`, signed and checked like every release), which never moves,
so automatic updates bring no beta. On a beta, the daily update and Check for
updates look only at `:latest` and switch back to it once that's the beta's
version or newer (not one that already went back on this PC). Updates names
the beta it runs ("Monet 0.9.8-7 beta 1", from the running deployment's tag).
A beta's installers keep the PC on that beta the same way. Date & Time shows the time as your clocks will,
sets it from the internet and finds a time zone by its city; 24-hour time
switches the locale Plasma exports at sign-in (`plasma-localerc`'s
`[Formats] LC_TIME`, en_US ↔ en_GB, so dates follow), which Monet's clock,
the placard and the lock screen show. Accounts shows you with your picture
(or your initial on lily), changes your name (AccountsService) and your
password (`passwd` in a terminal of its own, the password sealed with a
one-time pad on its way), and lists the other people; adding or removing
someone is KDE's page, More account settings. Mouse & Keyboard sets every
mouse alike and every touchpad alike (speed, tap to click, natural
scrolling, left-handed, off while typing) through KWin's input devices on
D-Bus, which keep what's set, and keeps the layouts you type in (kxkbrc,
which KWin watches), searched by name, the first one first. Power & Sleep
offers the power mode as three choices (power-profiles-daemon, at once) and,
plugged in and on battery, when the screen turns off and when the PC
sleeps, then what the power button and the lid do: PowerDevil's own
settings in `powerdevilrc`, reread as they change. The same page owns the
automatic screen-lock timer and password-after-sleep choice (KDE's screen
locker, `kscreenlockerrc`), shared by both power profiles. Locking is separate
from screen-off and sleep; turning either off does not turn locking off.
Choices of a few are Segments: the chosen one on a pebble. Notifications has
Do Not Disturb, the
sounds, when it goes quiet by itself (fullscreen, sharing the screen, urgent
ones let through), where popups go and how long they stay, and each app that
has notified, to let it pop up or not (`plasmanotifyrc`, watched by
Plasma). Default Apps shows what opens web links, mail, folders, music,
video, photos, PDFs and text, and the apps that can, set in
`mimeapps.list`; a kind with no app at all offers the Store. Accessibility
sets the size of everything (each screen's scale, `kscreen-doctor`), the
pointer's size, less motion (KDE's animation speed at 0, which Monet's own
pieces follow too, and which Monet's look then leaves alone), the screen
reader where Orca is, and the magnifier: KWin's Zoom effect, loaded and
unloaded over D-Bus (`org.kde.kwin.Effects`) and kept in `kwinrc`, with
KWin's own shortcuts (Windows key and + or −).

**Phone** is KDE Connect (Bazzite's, with its menu entry renamed Phone), in
Monet's words and never by its name: `kdeconnect-cli --list-devices` (read in
English) for the phones paired and near, their battery from KDE Connect's
D-Bus (`…/battery`, `charge` and `isCharging`), and Pair, Ring, Send a file…
(KDE's file dialog, then `--share`), Texts (`kdeconnect-sms`), Files on your
phone (`kdeconnect://`) and Forget. With no phone yet, a QR code
(`phone-qr.png`, made by `make-icons.py` with segno: ink on a white tile)
leads to KDE Connect's download page, for Android and iPhone alike. The page
looks again every four seconds while it's open, as phones join the Wi-Fi and
pairings are answered on the phone.

**Fingerprint** (Privacy) shows with a reader (`fprintd-list`, read in
English): set up, a finger unlocks the screen and answers administrator
questions (polkit, `sudo`). Bazzite has fprintd but leaves authselect's
fingerprint step off; the image turns it on (`authselect enable-feature
with-fingerprint`, as Bluefin does), and Monet's lock screen already says "or
scan your fingerprint". Setting a finger up is KDE's Accounts page. The
sign-in screen (Plasma Login Manager) can't take a finger yet.

**Text from a picture** is Screenshot's (Spectacle's) Extract Text, all on the
PC (Tesseract). Bazzite has fifteen of Monet's languages' data; the image adds
the rest, and `monet-look` sets Spectacle's `ocrLanguages` to your language
and English once (`ocr_language`: `sv_SE.UTF-8` is `swe`), unless you've
chosen others. Storage shows what fills the disk in one bar (games,
apps, your files, Monet) and makes room: the Trash, asked once more before
it's emptied, and Downloads, opened in Files. Its OneDrive card puts OneDrive in
Files: `monet-quick onedrive-connect` answers rclone's setup questions with their
defaults (`rclone config create --non-interactive`, then `config update
--continue` for each step) except that the sign-in happens in the browser here,
then `monet-onedrive.service` mounts it at `~/OneDrive` at each sign-in, with a
place of its own in Files (`files_place`'s `monet-onedrive`). Files come down as
they're opened and stay cached a month (up to 20 GB). While the browser's
sign-in waits, Cancel stops rclone (`onedrive-cancel`), and whatever rclone kept
of the unfinished sign-in is deleted. Disconnect stops the
mount, forgets the account here and takes the place away. Updates offers the Monet
before the last update, kept by bootc: Go back, asked once more, starts it
at the next restart, and lists what's new in this Monet (the newest "New in"
section of the release notes, which the package carries); once after an
update, a note offers it at sign-in. Games & Controllers lists the
controllers connected (the kernel's joysticks, with the battery a wireless
one reports), pairs a new one (KDE's Bluetooth wizard) and tests its buttons
(KDE's page), switches the performance overlay (MangoHud, from the next
sign-in, in Monet's colors unless you've made your own) and shows where games
are kept (Steam's libraries, and ~/Games for Heroic and Lutris), each opened
in Files. Privacy sets whether Files and the menu remember what you opened,
with forgetting it (asked once more). Printers
shows each printer (the ones on the network turn up by themselves), its
state and what's waiting, and makes one your default (yours alone, no
password); adding one is KDE's page. Mouse & Keyboard ends with the keys to
learn by, as key caps, the Windows key as its four panes. The `monet-quick`
helper does the work. Settings is an app of its own (`monet-settings`, since
0.9.4; a sheet of Quick Settings before), built from Games' pieces: Qt for
Python, Monet's words through KDE's i18n calls (`Words`), `helper.run` for
monet-quick and monet, and one window (a local socket hands a second start's
page and activation token to the open one, which goes to that page). Its
window is `linux/share/monet/settings-app/MonetSettings.qml`, in Monet's frame:
KWin resizes it, fills the screen with it and snaps it, a bar restart doesn't
close it, it keeps its size (QtCore's Settings), and it takes the keyboard (its
search, Esc to close). The menu, the dock and Windows+I start it directly;
Quick Settings, the desktop's menu, links and notifications go through
`monet-quick open [page]`, which starts it in a scope of its own (systemd-run,
app.slice), or KDE's System Settings where it isn't installed. Opened again
from the bar, an open Settings has no token of the desktop's to come forward
with, so Monet Snap lets Monet's own apps (Settings, Games) forward when they
ask (KWin only flashed them in the taskbar). It opens in about 1.3 seconds in
the test VM, which draws on the processor; the sheet was there at once, as
part of the bar. Pictures come from `make-icons.py` into
`linux/share/monet/settings`.

**More settings** is KDE's System Settings, one click away from Monet
Settings for anything rarer, and it shouldn't feel like another product.
Its list has Monet Settings' marks: the same swatches cut from the
paintings with a white sign, one painting per part of the list
(`make-icons.py`, `MARKS`). It leaves out the pages for what Monet's look
and light take care of (KDE's Global Theme with its Dark Mode, Day-Night
Cycle, colors, styles, window frames, icons, splash and sign-in screens,
effects), KDE's updater, and the pages about what's inside, like About
this System. KDE's own first page (Quick Settings, with its own theme
buttons and wallpaper), its wallpaper page, Activities and KDE Wallet go
too. The list is one file, `share/monet/hidden-settings-pages`: `install.sh`
adds it to `/etc/xdg/kdeglobals` for everyone, since Bazzite locks that
group there (`[$i]`) and KDE then ignores an account's own copy, which
`monet-look` still writes for systems without the lock. Without its first
page KDE's settings would open on a page saying Plasma, so Monet always
opens them at a page: the one for where you are in Monet Settings (Light &
Wallpaper goes to Fonts), otherwise General Behavior (`KDE_PAGES` in
`monet-quick`, `kdePage()` in Settings, and the hidden menu entry's `Exec`).
Its groups say what Monet Settings says (Display, Sound, Default Apps,
Desktop): user-level copies of KDE's group files, which it reads first. The
pages keep KDE's names, which are built into each page. Help menus don't
offer About KDE (KDE's kiosk settings, written by `monet-look`).

An update runs `monet-look` again (`--keep`, once per Monet version). It writes
a setting only where it still holds what Monet wrote last time
(`~/.config/monet/look-written`), so a font, pointer, sound or screen edge
someone picked since stays theirs; the global theme's pointer is kept around
its re-apply too. An account from before that record gets Monet's values once
more, as every update did before.

**Built in** (`image/Containerfile`): the everyday apps are part of Monet,
not downloads: Photos, Documents, Video, Music, Calculator and Archives,
built against the Plasma already there (tens of megabytes, where Flathub
would bring KDE's gigabyte runtime), in Monet's glass app style, and there at
the first sign-in. With them come previews of PDFs and videos in Files. Each
kind of file opens in its app from the start (`/etc/xdg/mimeapps.list`,
written by install.sh): pictures in Photos, PDFs and e-books in Documents,
films in Video, songs in Music, archives in Archives, text in the Text
Editor, rather than in whichever app claims it first. Zen and the big apps
come from Flathub (`monet-apps`), which skips anything built in. Carlito and
Caladea, as wide as Calibri and Cambria, keep Word and PowerPoint files' lines
and pages in the office apps (the base has Liberation for Arial, Times New
Roman and Courier New).

Files lists only what people open under Devices: USB sticks, other disks and
Windows' drive. Monet's own disk (Setup's `monet`, btrfs or its encrypted
container) and its start-up files (`boot`) are left out by
`90-monet-system.rules`, and the read-only system root, which Files showed as
a nameless drive with a full red bar, by a hidden place (`monet-quick
files-place` at sign-in, as Files' own Hide does it).

Apps go by what they are, not their project names: Files, Terminal, Text
Editor, Photos, Documents, Screenshot, Store. KDE's and Bazzite's own tools
(Info Center, Welcome Center, Bazzite's portal, links and updater, the
input-method and app-style tools) stay out of the menu, and nothing greets you from Bazzite or KDE. The Store is
Monet's own (below).

When an app closes unexpectedly, a short note says so, with its name and
picture and **Open it again** (`monet-crash@.service`, which install.sh
links in beside each crash `systemd-coredump@` catches, hands it to
`monet-quick crashed` in that person's session). It says nothing while the
app is still open (only a tab, or a game under Steam, stopped), or for what
isn't in the menu. KDE's crash reporter isn't there: Bazzite leaves it out.

**Task Manager** (KDE's System Monitor, with Monet's pages in
`share/plasma-systemmonitor` and faces in `share/ksysguard/sensorfaces`)
says what is what. KDE names an app's row by the menu entry its systemd unit
is named after (libksysguard's `processcore/cgroup.cpp`: the ID in
`app-[LAUNCHER-]ID-RANDOM.scope`, looked up as `ID.desktop`). Steam starts
each game in `app-steam-app<id>-<n>.scope`, so KDE looked for
`app3241660.desktop` and showed that. `monet-quick game-names` keeps a hidden
entry of that name for each Steam game installed (`NoDisplay`, `X-Monet`,
`X-Monet-Steam-Game`): the name from its `appmanifest_<id>.acf` in any
library, the icon Steam's own (`steam_icon_<id>` in the icon theme, else its
picture cache), written only when they change, gone once the game is
uninstalled (a drive that isn't mounted keeps its games'), and never over
someone's own entry. `monet-game-names.path` runs it as Steam's libraries
change, and the jobs after sign-in once. Rows KDE still couldn't name (a game
started before its entry, a Flatpak app whose entry KDE missed) are asked of
`monet-quick app-names` once and named through KDE's own overrides
(`AppNames.qml`), which search, Quit and the details sidebar read too.

Under each app's name its first cell (`AppCell.qml`, in place of KDE's) says
what its front window shows, from Plasma's window list matched to the row's
processes by the window's process (`MonitorWindows.qml`): a browser's
"ChatGPT, and 3 more", without the browser's name at the end; a web app's
window by the web app's own name and icon. Only titles, never what's in a
window. On the Processes page each process says its app, by the same names
(`ProcessCell.qml`: each process in the list, where the app's group begins in
the tree). Monet's faces find KDE's tables at run time and leave them KDE's
own if they look different; the Task Manager build (`image/task-manager`)
refuses a KDE source whose tables changed, so that's seen first.

The Applications rows add up to the cards above them (`Accounting.qml`). KDE's
rows hold this account's apps and Background Services, from units under its
own systemd manager, so a program run from an SSH login, a timer or
`systemd-run`, or one an app moved into a unit of its own, was in no row: on the
owner's PC eight `java` processes using fourteen cores, the rows at 20% and the
card at 88%. Every process of the account now joins the row of the app that
started it (KDE's sums for that row become its own processes' and theirs,
through the same overrides), else Other, named for its program when that's
most of it ("Java (8)"); System is the rest of each card: the PC's services,
other accounts, and the kernel with its interrupts. Both are rows of Monet's
under KDE's (`PinnedRow.qml`), each opening to its busiest processes. CPU is
the same measure on both sides (KDE's rows scaled to every processor, as the
card is).

## Motion

| Name | Duration | Curve | Used for |
|---|---|---|---|
| Rise | 380 ms | `cubic-bezier(.2, .9, .25, 1.08)` | popovers, sheets, toasts |
| Glide | 320 ms | `cubic-bezier(.2, .9, .25, 1.08)` | a pebble moving to what you chose: Settings' pages, Quick Settings' light |
| Settle | 200 ms | `cubic-bezier(.4, 0, 1, 1)` | closing: leaving is quicker than arriving |
| Press | 160 ms | `cubic-bezier(.2, .9, .25, 1.25)` | buttons, tiles, the islands |
| Sunset | 900 ms | `cubic-bezier(.4, 0, .2, 1)` | the screen fades to night before Windows, a restart or shutting down |

Desktop animation speed 0.8x. Windows scale gently in and out. With
animations turned off in More settings, Monet's widgets fade or cut.

## Windows, snapped as in Windows

Monet Snap (a KWin script, `share/kwin/scripts/monet-snap`) does what Windows 11
does with a window you drag, in Monet's glass. Settings → Light & Wallpaper →
**Snap layouts** turns it off (`monet-quick pref snap`). Off, the script's
snapping stops (kwinrc `[Script-monet-snap] Snapping`), KWin's own edges and
top take a window again (half the screen, all of it), and Windows+Z leaves the
shortcut list. The script itself stays loaded, since it also keeps the bar's
islands on one row while widgets are edited. An update keeps the choice
(`monet-look`'s record), and Put back does too.

- **Snap layouts.** While a window is dragged, a sliver of glass waits at the top
  of its screen (rise). Bring the window up to it and it opens into five layouts
  (halves; two thirds and a third; thirds; a half and two quarters; quarters).
  The part under the pointer lights in lily and a pane of lily-tinted glass shows
  where the window goes (glide between parts); let go and it's there.
- **Edges and corners.** The left and right edges take halves, the corners
  quarters, the top the whole screen, with the same preview. KWin's own edge
  tiling and top-edge maximizing are off (`monet-look`), as they'd answer the
  same drags with KDE's outline.
- **Snap Assist.** After a snap, from a drag, Windows+Left/Right or Windows+Z,
  the rest of the layout offers the other windows as pictures on a pane of glass,
  one part at a time; a picked window takes its part and comes to the front; a
  click anywhere else, the pane's empty glass too, and it's gone. The arrows
  and Tab walk the pictures (a lily ring), Enter or Space picks, Esc closes it.
- **Windows+Z** shows the layouts for the window you're in, to click, or to
  walk with the keys: left and right go part by part through all the layouts,
  up and down from layout to layout, Enter or Space chooses, Esc puts them away.
  Or Windows' numbers: each layout has its number under it, and once one is
  picked (its number turns lily), its parts show theirs, and a part's number
  puts the window there. Monet Snap borrows 1 to 9 too while it's up.
- **Notifications inside the screen.** Plasma places a notification by its
  content's width, which Monet's glass frame is wider than, so Monet Snap moves
  one that reaches past its screen's edge back inside (`keepInside`, on every
  change of its geometry). It then ends where the islands do.
- **Its own size back.** A window Monet Snap put somewhere goes back to its own
  size when it's dragged away, held where it was held.
- **Edges shared.** Snapped windows share their edges, as in Windows: one made
  bigger or smaller by an edge moves the edge
  of each snapped window beside it, so neither goes over the other (Settings,
  made wider, went under the store beside it). Dragged away, a window leaves
  the group.
- **Full height.** A window stretched by its top or bottom edge to the screen's
  takes the whole height.
- **Edge to edge.** Snapped windows meet each other and the screen's edges, with
  no gap: each frame fills its part exactly, including apps that draw their own
  title bar. Resizing a shared edge uses those same frame rectangles.
- **Easy to take hold of.** KWin draws Monet's frames with no borders of its own
  (`BorderSize=None`, `monet-look`), so it gives every window room to resize
  outside it, all along the sides and bottom. The theme's padding matches the
  shadow's actual size (`make-decoration.py`). Adding four pixels to it painted
  a pale outline outside Settings and required compensating gaps when snapping;
  that extra rim is gone. Apps using system decorations retain that frame.
- **A continuous frame for Monet's apps.** Settings, Store and Games use the shared
  `monet/games/MonetWindow.qml`: one glass surface behind their title and sidebar,
  following the user's Clear, Frosted, Matte or Solid choice. Its outer corners and
  KWin blur region use the same 14-pixel radius; maximized windows have square corners.
  The title moves the window and double-clicking it maximizes/restores. Eight grips
  cover every edge and corner, including the top, and hand resizing to KWin so snap
  layouts keep working. Minimize, maximize/restore and close have keyboard focus,
  accessible names and tooltips. These apps draw their own frame instead of adding
  an Aurorae title strip with a different opacity.

Monet Motion (a KWin effect, `share/kwin/effects/monet-motion`, in place of
KWin's Stretch) makes windows glide where they're put: maximized and restored,
snapped (just let go of, or moved and resized at once by KWin or a script),
stretched to full height. The old picture grows into the new place and fades
into the new one (300 ms, out cubic). Never a window held by hand, nor one an
app resizes in place: on Wayland an app can resize its window but not move it.

KWin never gives a script's own windows the keyboard (`InternalWindow`
doesn't take focus), so while Snap Assist or Windows+Z is up, Monet Snap makes
KWin shortcuts for the arrows, Tab, Enter, Space and Esc, and removes them
200 ms after both are gone. Gone, KDE switches them off and the keys reach apps
again. The pause is for the layouts handing over to Snap Assist: removing the
old shortcuts while making the new ones switched the new ones off. KDE's
shortcut list (More settings) shows them as "While Snap Assist or the snap
layouts are open". (A full-screen QML effect could have taken the keyboard, but
it replaces the whole picture of the desktop.)

## Title bars that appear when you point at the top

Since 0.9.8-7 the windows KWin frames have no title bar until you point at their
top, as Zen's compact mode does with its toolbar. Settings → Light & Wallpaper →
**Title bars appear when you point at the top**, on unless turned off
(`monet-quick pref titles`, kept in `prefs.json`, which updates and Put back
leave alone), applies at once.

- **The bare frame.** `monet-light` gives windows `MonetBare`
  (`make-decoration.py`): the ink shadow alone, no title bar, buttons or border.
  KWin still gives room to resize along the sides and bottom (Aurorae has none
  above a window, with either frame). Off, the glass frame of the light and glass
  comes back exactly as before.
- **Monet Titles** (a KWin script, `share/kwin/scripts/monet-titles`): the
  pointer resting 150 ms in a window's top 6 pixels, or at the screen's top over
  a window that fills it, slides a 40-pixel bar of the frames' matte glass down
  over the window (220 ms; 160 ms back up 400 ms after the pointer leaves; cut
  with animations off): icon, title in Fraunces, the frames' own buttons. Drag
  to move (KWin's move, so snap layouts work), double-click to fill the screen,
  right-click for KWin's window menu. A frame can't draw over the app, and a
  taller frame would push the app down, so the bar is a window of KWin's own (a
  tooltip to KWin: no focus taken, no scale effect) lying over the window's top;
  the app never moves or changes size.
- **Which windows.** Only those KWin frames with no title bar in the frame
  (`decorationHasAlpha`, a frame top of at most 4 pixels). Apps drawing their own
  (GTK, Chromium, Electron, Zen, Monet's apps) are unchanged; never full-screen
  windows, Plasma's or KWin's own, nor under a menu, another window or a panel
  along that edge (hidden ones too), nor in the overview. Alt+F3 still opens
  KWin's window menu. KWin moves only the active window: the script activates
  it first and waits for an X11 app to take the focus. Touch screens have no
  pointer to bring the bar: on a tablet, turn it off.

## Sound

- **Felt and glass** (`monet`, `tools/make-sounds.py`): one soft instrument,
  felt mallets on warm bars and a little struck glass, in a small room. Quiet,
  and every sound fades out without a click. All in F major, so two sounds at
  once never clash. Notes go up for what arrives (signing in, a message, a
  drive or the charger plugged in) and down for what leaves or goes wrong
  (signing out, unplugging, warnings, errors, a low battery). The few names
  Monet has no sound for play KDE's Ocean.

## Signature moments

- **Start:** a small dim wordmark on black, then the sign-in painting. No
  full-screen wallpaper or idle animation in the boot/power splash.
- **Play on Windows:** a sheet rises with the game's cover. On Restart & Play
  the sun sets: the screen fades to night and the sun sinks into the water.
- **Lock screen and sign-in:** the same painting, in the same light.
- **Restart and shut down:** the desktop softens behind one question, and
  going ahead, the screen fades to night before the PC goes.

## The installer

**Monet Setup** (below) is Monet's installer; the stick gets it whenever the
release has it, which is only once it has installed Monet in a test PC (CI's
`setup-vm`). Make-USB-Stick.exe asks the release for `Monet-<v>-Setup.iso`
first and falls back to the other one. Until then, Fedora's installer
(Anaconda), dressed as Monet, since its screens and wording are fixed:

- **Start menu** (GRUB theme, `image/installer/grub`): the dawn painting,
  Monet's mark and name in Fraunces, the choices on smoked glass and the
  chosen one on paper. Made by `tools/make-boot-menu.py`; loaded by
  `tools/patch-grub.py`, and skipped (plain menu) if anything is missing,
  and with Secure Boot on, where GRUB refuses fonts from the stick. GRUB
  draws the highlight's border outside its line, so lines are spaced by at
  least twice its corner.
- **Installer pages** (`monet.css`, loaded from Anaconda's `conf.d`): the
  painting down the side with the mark, paper pages, Fraunces page titles,
  lily choices, the sun for Begin Installation and Continue, ink for Done,
  and the harbor rising along the foot of the welcome and progress pages.
  Colors and shapes only: Anaconda's screens are laid out for Cantarell at
  its own sizes, and changing either spills labels and buttons out of their
  boxes. `tests/test_installer.py` parses it with GTK 3, because Anaconda
  drops the whole stylesheet on any error.
- **The download** (`/usr/libexec/monet-download`, from the kickstart's
  `%pre-install`): a Monet page over the installer while Monet's 5.7 GB come
  down, with how much and how long; a download that stops moving for four
  minutes starts again, keeping what it has.

## Monet Setup

Monet's own installer (`setup/`), replacing Fedora's: a small live Fedora
(`image/setup`) that starts straight into it, with no menu and Fedora's signed
shim, GRUB and kernel, so it starts with Secure Boot on.

- **The look** is the design board's: the dawn harbor filling the screen, the
  steps on a sheet of frosted glass (the painting blurred in advance by
  `tools/make-setup-art.py` and drawn once with a Canvas, so it needs no
  graphics card: Qt Quick runs in software, in cage), Fraunces titles, Inter
  for reading, ink for Continue and the sun for Erase & Install. Laid out on
  a 1440 x 900 grid and scaled to the screen.
- **The steps:** Hello (language, keyboard and time zone: a region, then a
  city, as Fedora's installer asks; the language's guess, then where the PC
  is from Fedora's location service once it's online, unless chosen; with
  the time there now), Wi-Fi (skipped with a cable), who's using this PC (the password
  twice; any password, or none: then a warning says Monet signs them in by
  itself and anyone at the PC can open the account, and the install deletes
  the password, writes `plasmalogin.conf.d/50-monet-no-password.conf` and
  turns the screen lock off, until `monet-ready boot` sees the account has a
  password), Your apps (Photos, Documents, Video, Music and
  Calculator shown as built in, Zen Browser ticked; Office, Mail, Discord,
  Spotify, Heroic, Prism Launcher, OBS Studio and Krita to tick, in tiles that
  turn lily), Ready (Monet and
  Windows, or next to my Windows, and the disk), installing, All set. Anything that can't go ahead says why on
  the page, in a sentence.
- **Next to Windows, without a full reset** (`monet_setup/disks.py`): with
  too little free space Monet makes room by shrinking Windows' drive with
  `ntfsresize` (the file system first, then the partition with `sfdisk`,
  keeping its start, type and ID). Windows keeps what it uses and half its
  free space, at least 30 GiB. A Windows left asleep (Fast Startup), a drive
  that needs a check, or BitLocker each say what to do instead. **Bring my
  files** copies the account used last's Desktop, Documents, Pictures, Music,
  Videos and Downloads (OneDrive's too) from the drive, read-only, into the
  new account; at the first sign-in `monet-quick bring-files` moves them into
  its folders, named in its language by then, and says so.
- **Installing** (`monet_setup/install.py`, its own process reporting JSON
  lines): partitions (EFI, boot, Monet's btrfs with `root` and `download`
  subvolumes, Windows' share left free), downloads Monet with skopeo into
  `download` (kept across tries; restarted when it stalls), installs it
  with `bootc install to-filesystem`, sets up the person, language, keyboard,
  time zone (the one chosen), Wi-Fi, Windows' waiting state and the apps picked
  (`/var/lib/monet/apps`, which `monet-apps.timer` installs from Flathub
  once Monet is online, until all are in; a PC that never chose gets the
  everyday ones), imports Universal Blue's
  driver key (and leaves a copy at `EFI/Monet/monet-key.der`), and names the
  firmware entry "Monet". All set shows the blue screen at the first start in
  pictures beside the sheet (drawn as shim's MokManager draws it, in its own
  English words), to take a photo of. It opens on Continue boot, which skips
  the key and leaves Monet unable to start ("bad shim signature"). Then GRUB
  falls back (`set fallback=monet-trust` in `/boot/grub2/custom.cfg`, which
  bootupd's grub.cfg reads) to a small start Setup put on the boot partition:
  the stick's own kernel (Fedora's, signed, so Secure Boot takes it) with
  `image/setup/monet-trust` as its only program (`rdinit=`; bash, mount and
  mokutil, packed by `build.sh`) and the key in a second cpio. It asks the
  firmware again with the same password, says so, and restarts: the blue
  screen is back. CI's VM test chooses Continue boot on purpose first. And
  started again, the stick finds the key's copy, sees with `mokutil
  --test-key` that it isn't trusted while Secure Boot is on, and Hello
  offers to ask again (`mokutil --import`, the blue screen waiting) and
  restart.
- **Tested in CI** (`tools/vm-test.py`): QEMU with Secure Boot on installs
  Monet on a blank disk through the real screens and starts it, then looks
  around it: signs in, and shows the desktop, the app menu, Files and
  Settings, then locks the screen and unlocks it with the password (the run's
  summary says whether it did). So every build shows Monet as it really
  looks, KWin's blur and all. The screenshots are kept in the registry:
  `python3 tools/ci-screens.py pull ghcr.io/happyhamster135/monet:ci-screens screens/`
  (or the run's `setup-screens` artifact). It runs with every release and by
  hand from the Actions tab (Monet OS → Run workflow).

## Backups

**Earlier versions.** Every hour `monet-keep` (root, `monet-keep.timer`)
takes a read-only btrfs snapshot of the homes into
`/var/lib/monet/snapshots/"2026-10-23 14.00"`: all from the last day, then the
newest of each day for two weeks and of each week for two months, and the
oldest go first when the disk is over 90% full. Each person reaches only their
own home in them. The homes become a subvolume of their own once, before the
sign-in screen (`monet-keep-prepare.service`: a reflinked copy, then a swap).
Settings → Backups opens your files as they were an hour, a day or a week
ago, and Files' **Earlier versions** lists one file's versions there, each to
show or put back beside it.

**A copy on a drive.** Pick a USB drive once; whenever it's plugged in (looked
for every quarter of an hour), at most once a day, rsync copies the home to
`Monet Backup/<person>` on it, leaving out caches, the Trash and games. What a
copy replaces or deletes is kept beside it by date for three months. A week
without a copy says so once.

## A guest

Settings → Accounts → **Guest** (after an administrator's password: `monet-guest`
isn't on Monet's polkit list) adds a `guest` account with no password, called
Guest in the language Settings speaks ("Gast", "Invité"), a face
from Monet's avatars (through AccountsService) and no screen lock. Its home is a
btrfs subvolume of its own, so the hourly earlier versions of everyone's files
never hold one guest's things for the next (and the guest's Backups page has
none). When the guest signs out, a drop-in on its `user@UID.service`
(`ExecStopPost=+…monet-guest wipe`, as root) ends what they left running,
deletes the subvolume and makes a new one from `/etc/skel`, labelled for
SELinux as useradd would; `monet-guest-wipe.service` does the same before every
sign-in screen, after a crash say, and never while they're signed in. Monet's
own no-password helpers don't apply to a guest (the polkit rule leaves the
`guest` user out): Play on Windows and the rest ask for an administrator.
Settings → Accounts' other people leave the guest out; turning Guest off removes
the account and all it holds. `/var/lib/monet/guest` keeps the uid monet-guest
gave it, and only that account is ever wiped or removed: someone's own account
that happens to be called `guest` is left alone (Guest then doesn't turn on).
A guest can't keep things running after signing out: logind ends what they
left running (`KillUserProcesses` for `guest` only, in `logind.conf.d`), the
polkit rule refuses them lingering, and a wipe ends whatever's left. `su`
never becomes the guest (`pam_succeed_if` in `/etc/pam.d/su`: their empty
password is for the sign-in screen, not for another account here). A wipe
first moves the last guest's home aside, root's only (`/var/home/.guest-…`),
puts a new one in its place, built root's only under another name and given to
the guest when it's ready, and only then removes the old one, subvolumes or
snapshots they made inside it first, deepest first; one that won't all go stays
root's only until the next wipe. What a guest left in `/tmp`, `/var/tmp` and
`/dev/shm`, their mail and their timed jobs go too. Turning Guest off ends the
guest's sessions, waits until nothing of theirs runs, and only forgets the
account when `userdel` has removed it. Windows' Games folder is never the
guest's, and a guest sees nothing of Windows: no games from it in Games or the
menu, no notes about it.

## Safety and recovery

**A new Monet that doesn't start goes back by itself** (`monet-boot`). At
shutdown, a staged update goes on trial (`monet-boot-arm.service`'s
ExecStop, before ostree finalizes it): `/var/lib/monet/trial.json`, and
where GRUB counts tries (Fedora's fallback counting in `grub.cfg`),
`boot_counter=3` in its environment. At its first start
(`monet-boot-check.service`) it has five minutes to bring up the sign-in
screen, which then has to stay up for a minute: the display manager active
and not restarting, and a greeter's or a person's session that stays the
same one (a sign-in screen that keeps crashing comes back as new sessions).
If it doesn't, `bootc rollback` and a restart. A start that hangs before
then is GRUB's: after three it starts the one before (`boot_counter=-1`),
which `bootc rollback` then keeps. Either way `/var/lib/monet/went-back.json`
notes the update; Settings → Updates and the next sign-in say so, and
`monet-update.service`'s ExecCondition skips that image (by digest) until a
newer one is offered. A Monet that starts clears the note.

**Reset this PC** (`monet-reset`, Settings → Updates, after an
administrator's password: it isn't in the polkit rule's list). The reset
happens at the next start, before the sign-in screen
(`monet-reset.service`): a snapshot of the homes first (Earlier versions),
then each path `ostree admin config-diff` shows changed in /etc goes back to
the image's `/usr/etc` (Monet's copy goes in beside it first; what was there
moves to `/var/lib/monet/before-reset/<date>/etc`), except what makes the PC
this one: accounts and passwords, its name and identity, disks and
encryption, language, keyboard and time zone, Wi-Fi, printers and keys.
Monet's own (Earlier versions, battery care, Ready when you come back,
automatic updates) go back to how they come. Each account's desktop settings
(KDE's `k*rc` and `plasma*`, GTK, Kvantum, autostart, Monet's own, its
default apps) move to `~/.local/share/monet/before-reset/<date>` and its
cache is emptied, as that account (a home is its owner's to arrange, so root
never moves things in it). Files, games, apps and their data stay.

**An encrypted disk that unlocks by itself.** On a PC with a TPM 2.0,
Monet Setup's **Encrypt this PC** is ticked: Monet's btrfs goes inside
LUKS2. The TPM can't learn the PC under Setup (Monet's kernel is signed with
Universal Blue's key, so Secure Boot's measurement differs from the stick's),
so the disk's key waits on the boot partition (`rd.luks.key`) for Monet's
first start, when `monet-seal` enrolls the TPM using `systemd-cryptenroll`
with PCR 7. It stages boot arguments without `rd.luks.key` using
`rpm-ostree kargs`. If power is lost before OSTree publishes those arguments,
the old boot entry can still use the temporary key. After a boot with the
updated arguments, Monet updates any retained boot entries that reference
the temporary key. It holds the OSTree deployment lock, reads the entries
back and syncs the boot partition before retiring the slot and file. The TPM
must still unlock the disk. The recovery key (64 letters that type the same
on every keyboard layout) is shown once on Setup's last page and kept
nowhere. A start the TPM can't vouch for asks for it; that start
`monet-seal relearn` reads the key typed from root's kernel keyring
(`KeyringMode=shared`) and enrolls the TPM again, so the next start doesn't
ask. The image's initramfs carries the TPM's libraries (`--add tpm2-tss`).
Fedora's installer doesn't encrypt.

## Security at a glance

Settings → Security puts one next step above Device security, Firewall &
networks, Sign-in, Updates & recovery and Protection history. It uses the
same dusk shield and glass as the rest of Settings. A lily mark confirms a
check, amber calls for a look, and an empty ring means Monet could not check
or the feature is unavailable. Opening the page does not change the system.

`monet-quick security` reads the firmware's Secure Boot variable and checks
whether Monet's boot key is enrolled. It traces the mounted system disk to
its encryption layer and checks for Setup's temporary boot keys or a pending
cleanup receipt. It also reads the SELinux mode, firewalld's status, the
automatic update timer and staged deployment, and the user's backup choices.
Firmware checks reuse the Updates page's fwupd integration. Sign-in links
to Accounts and the screen lock control. Protection history reads confirmed
firewall changes and automatic update failures from the local journal.

The network section shows active interfaces, their firewalld zones and the
ports and services listed for each zone. Monet's default zone still covers
KDE Connect, local discovery and Steam. Choose a connection profile using
Monet's default zone to share the ports listed under Shared ports. This sets
that NetworkManager profile to `monet-shared`. Turning sharing off restores
the default-zone setting for that profile. The app presets and listener
requests open ports to the host only from the sharing zone. An opening
applies to the port and can be used by any process that listens there. A
wired profile can be used on more than one network.

Rules from earlier releases applied across zones. The page lists them for
review and can remove them as a group after administrator approval. New
rules use the sharing zone. The listener service only asks while a sharing
connection is active and remembers an answer only after it succeeds.

Firewall changes and boot key enrollment use `monet-secure` through Polkit.
Play on Windows has a separate entry point for the active local session.
It accepts only the game, task and return checkpoint. Windows preparation,
rollback and the other system helpers use normal administrator approval.
The session still waits for apps to close before setting the next boot.

## Bluetooth in both

A Bluetooth device keeps one pairing key for the PC, and Monet and Windows
share its radio, so pairing in one used to make the device forget the other.
At every start `monet-pairings.service` (after `bluetooth.service`) reads
Windows' SYSTEM registry file straight off its drive with `ntfscat` (never
mounted or written; an encrypted Windows is skipped), parses it read-only
(`Hive` in `monet-pairings`), and for each device both have paired takes
Windows' key into BlueZ's `info` when Windows paired it again since Monet last
looked (`/var/lib/monet/pairings.json`; the first time, when Windows' key is
newer than Monet's file). Classic devices take the link key; Low Energy ones
the long-term key as it is, EDIV and ERand as numbers, the identity key
reversed (packet captures showed it; other tools disagree), `Authenticated=2`
for Secure Connections (no EDIV or Rand, so it works in either role), and the
device's `Address` value as its name when Windows filed it under a passing
one. bluetoothd is stopped while files change and started again, only when
something changed (it hands keys to the kernel as it starts). Windows may
keep a fresh pairing in its registry's logs for a while; then it comes over
at a later start. So: pair in Monet, then once in
Windows, and the device works in both. Monet doesn't write Windows' registry:
Windows only learns a device by pairing it itself.

Wi-Fi works in both the same way. Whenever Windows' drive is open
(`monet-windows-drive`, at start), the networks Monet knows that Windows
wasn't given yet, or whose password changed (a hash of each profile in
`/var/lib/monet/wifi-given.json`), go to `C:\ProgramData\Monet\wifi` as
WLAN profiles, made as Monet Setup makes them for a Windows it installs
(`monet-prepare-windows`' `wifi_profiles`); Monet Bridge adds them for
everyone at its next start (`netsh wlan add profile … user=all`) and removes
the files, which hold the passwords. Bridge makes that folder for
administrators only, and Monet writes there only when it's there: Linux's
NTFS drivers give a file they make its folder's permissions (ntfs3 does), so
one Monet made itself would let every Windows account read them. The other way, Bridge exports Windows'
networks on the way back (`netsh wlan export profile key=clear`) into
`wifi-out`, a folder only administrators can read, and at Monet's next start
each one NetworkManager doesn't know (by name) becomes a profile for
everyone (`system-connections`, 0600: WPA, WPA3 or open; work and school
ones need more than a password and stay in Windows); the exported files go.

The PC's clock keeps UTC for both: Monet Bridge's installer sets Windows'
`RealTimeIsUniversal`, so Windows' clock isn't off by the time zone after a
switch. And each trip's request carries Monet's time zone as Windows names it
(`tz`, from `monet-prepare-windows --windows-zone`'s list, checked to be a
name Windows could have; a Bridge from before it ignores it), and Bridge sets
it with `tzutil` when Windows' differs, so after a journey both show the
same time.

A Windows that Monet installed wears The Hours (`wallpaper.jpg` in the
Windows package, set by `Install-Monet.ps1 -FromMonet`); a Windows kept from
before keeps its own, as its setup (`windows_setup.rs`' payload) carries no
painting.

Monet Bridge keeps itself up to date: a newer Bridge downloads while Windows
is in use and installs on the way out. Two minutes after sign-in the
`\Monet\StageUpdate` task (`Update-Monet.ps1 -Stage`, as SYSTEM, so no
window ever flashes over a game) asks GitHub for Monet's releases at most
once a day (every Monet is a pre-release while it's a preview, so not
`releases/latest`; a release still missing its Windows package or
`SHA256SUMS.txt` is passed over, and so is a beta, `v0.9.8-7-beta.1`, which
`ReleaseOrder` doesn't take for a release: Bridge follows releases only, even
on a PC whose Monet is a beta), and when the newest is newer than Bridge it
downloads `Monet-X-Windows.zip`, checks it against the release's
`SHA256SUMS.txt` (listed there exactly once) and only then moves it, in one
step, to `update-ready`. `update-checked` records the last look, and
`update.lock` keeps two downloads from overlapping.

`go_back` sets BootNext and, when an update is waiting in `update-ready` or
there has been no look for three days (`parse::update_on_the_way_out`: a
Windows where the download after sign-in never ran, a trip too short for it,
or a task that couldn't be registered), leaves `update-then-restart` in
`C:\ProgramData\Monet` and starts the `\Monet\Update` task, which renames it
`update-claimed` as it starts; if that hasn't happened within 30 seconds,
Bridge restarts by itself. Otherwise Bridge restarts straight away. The task
moves the waiting update to `update-applying`, checks it again and that it's
newer than Bridge, and runs its `Install-Monet.ps1 -Quiet`, which leaves the
running Update task alone and swaps Bridge's program in one step (a copy cut
short never leaves half of it). With nothing waiting and no look in the last
20 hours, it looks and downloads on the way out, as Bridge always did; an
update that isn't downloaded within 75 seconds of taking over installs on the
next trip. A Bridge from before 0.9.8-7 hands over every trip and has no
StageUpdate task, so that way is how it reaches 0.9.8-7, whose installer adds
the task. A task that starts after Bridge has given up on it does nothing, as
Windows is already going down. Its `finally` clears `update-applying` and
restarts the PC whatever happened, so an update never keeps anyone in
Windows and a damaged one is never tried twice; `update-claimed` stays until
Bridge's next hand-over, so even a quick restart reads as taken over. A game
is never interrupted: the download happens beside it, and the install only
after you've chosen to go back.

## A trip to Windows

**The cover.** On a trip Monet Bridge puts Monet's painting over Windows
(`cover.rs`): a full-screen window that never takes the focus and stays off
the taskbar, so a launcher (asking to sign in, say) and the game open over it,
and when the game closes it's what's there, never Windows' desktop. It's the
day painting (`cover.jpg`), dusk drawn up from a little above the words, the
mark and "Monet" top right as in Setup, and the words bottom left (bottom
right in Arabic and Hebrew): a small caption, a title in Fraunces (Windows'
own font for a title in another script), a sentence, and buttons. Painted
off-screen with GDI+ (painting, mark, rounded shapes) and GDI (words, which
GDI finds a font for in every script, laid out right to left where it should
be), at the screen's own pixels. Its scenes: **Starting** (the game's name,
Back to Monet now), **Back** (the 15-second countdown that used to be a
message box: Go now, or Stay in Windows; it comes to the front and takes
Enter and Esc), **Launchers** and **Updating**. Its words come from `po/`
through `crates/monet-bridge/src/words_table.rs`, in Windows' language (Make
USB Stick's lookup, `words.rs`, shared). `monet-bridge cover-preview SCENE
OUT.png` paints a scene into a PNG (`MONET_LANGID=0x407` for German). A
Windows that Monet installed also hides its taskbar until it's pointed at.

**Signing in once** (Settings → Play on Windows → Game launchers, `monet
windows --launchers`): the request carries `"task": "launchers"`, and the
cover lists the launchers Windows has (`launchers.rs`: Steam, Epic Games,
Riot Client, Battle.net, EA app, Ubisoft Connect, GOG Galaxy), each with Sign
in, opened as the person through the `\Monet\Launch` task (never as
administrator). Where a launcher's own files say it keeps you signed in, the
card says so instead (Steam's `AutoLoginUser`, Epic's `[RememberMe]`, the
Riot Client's saved `ssid`), looked at again every five seconds. Back to
Monet ends it.

**Updating, then off** (Settings → Update Windows games, `monet windows
--update`, `"task": "update"`): Windows Update (`Update-Windows.ps1`: Windows'
own updates, not drivers, none that would ask something; its progress in
`windows-update.json`) and every launcher, opened quietly as the person (Steam
and Epic with `-silent`), until it's all quiet (`parse::updates_settled`):
Windows Update finished, no Steam game mid-update (StateFlags 256 or 1024),
the network cards' downloads under 250 kB/s for five minutes, after at least
ten; at most an hour and a half. If Windows wants a restart to finish and
signs in by itself, Bridge sets BootNext to Windows, restarts, and the agent
picks the trip up again (`update-trip.json`) before switching off. When it's
done, `games-updated` goes into the games list (`games_updated`) and Settings
says when it was last done. Switch off now stops it there. A Monet Bridge
from before tasks reads either request as opening Windows.

**FACEIT, for Counter-Strike 2.** CS2 plays in Monet; FACEIT's matches and
its anti-cheat only in Windows. Its page in Games has a FACEIT card
(`monet-quick faceit`): whether Windows has FACEIT, how setting it up last went,
Secure Boot and TPM 2.0 as Monet sees them (and virtualization-based security
as Windows said it on the last trip), and one action. **Set up FACEIT** asks
first, then restarts with `"task": "faceit-setup"` (`monet windows --faceit`):
Bridge downloads FACEIT's own installers (`faceit.rs`: the anti-cheat, then the
app, from `faceit-cdn.net` over HTTPS only, with Windows' curl) into
`ProgramData\Monet\faceit`, which only administrators change, runs each only
when `Get-AuthenticodeSignature` says it's valid and signed by FACEIT LTD, and
opens it as the person (the `\Monet\Launch` task, which checks it again), in
its own window: its terms are the person's to accept, and Windows asks for an
administrator itself. The cover (Setting up FACEIT) says what's happening and
keeps Back to Monet. Then FACEIT opens, and the cover lists it and Steam to
sign in to, as on the trip to sign in to launchers. **Play on FACEIT**
(`monet play steam:730 --faceit`, `"task": "faceit"` with the game) opens
FACEIT's anti-cheat and app as the person, waits up to a minute for the
anti-cheat to run, then starts the game as any trip does, and back. How it went,
which parts are there (looked at each sign-in) and what Windows says of its
protections go into `ProgramData\Monet\faceit.json`; at Monet's next start
`monet-windows-drive` reads it, with FACEIT's programs and Start menu shortcuts
on the drive, into the drive's note (`faceit`). Nothing is ever turned off:
Secure Boot goes on through Settings → Security, the rest in the firmware.
A Monet Bridge from before it only opens Windows (and brings itself up to date
on the way back). Another platform's anti-cheat (Riot's Vanguard) would be
another `Kit`.

**Your apps again.** A trip restarts the PC, so open apps close. Just before
it, `monet` (the person's side, before it asks the helper to switch) runs
`monet-quick remember-apps`: the apps running now, from the systemd units
Plasma starts each app in (`app-[LAUNCHER-]ID@RANDOM.service` or
`app-[LAUNCHER-]ID-RANDOM.scope`, the menu entry's name with its dashes
escaped), without Steam, Monet's own, the hidden ones and those that start at
every sign-in anyway, at most 64, with KWin's places for their windows and the
documents, Files tabs and Zen session `monet-resume` knows how to reopen, into
`~/.local/state/monet/trip-apps.json`, bound to that trip. At the sign-in back
from Windows `monet-session` starts them again, once, those not running yet
(docs/RESTORATION.md has the details). **Reopen your work** turns it off
(`~/.config/monet/trip-apps-off`), the same switch as after a restart, below.

**Your work after a restart.** The same happens after any restart, shutdown
or sign-out, and after a crash or a power cut, with nothing to do first. KDE's
own restore can't do it on Wayland: at a Plasma sign-out
`plasma-fallback-session-save` writes only each app's id (one per app, no
windows) to `plasmasessionrestorerc` and `plasma-fallback-session-restore`
starts them again plainly, without places, documents or a second window;
KWin 6.8 keeps X11 apps' places only, and its xdg-session-management-v1
restore needs apps that ask for it with the session id they were started
with (Qt 6.11, Monet's, speaks only the older xx- version). Nothing at all is
saved for `systemctl reboot`, a crash or a power cut. So Monet keeps its own,
the trip's picture of your work (version 4 in `monet-resume`), fresh while the
desktop is used:

- *Watching.* The Monet Work KWin script (`share/kwin/scripts/monet-work`)
  tells `monet-work.service` (`libexec/monet-work`, one per sign-in, on the
  session bus as `org.monet.Work`) when windows open, move or change desktop,
  screen, size or state (at most once a second), and the KWin id of each
  window that closes, at once. Never a title or anything a window shows.
  (The same script tells `monet-priority` which windows are in front, by
  process, for games first.)
- *Pictures.* `monet-work` takes one (`monet-quick capture_work`: the KWin
  snapshot, the apps that reopen and their documents and tabs, nothing
  private) three quiet seconds after a change, half a minute at most while
  changes keep coming, every five minutes while Kate, KWrite, Files or
  Documents is open (their tabs change without their windows), and writes it
  to `~/.local/state/monet/work.json` only when it differs. Nothing while the
  screen is locked, while a switch to Windows is closing the apps (the trip
  has its own), or while the last sign-in's work is still reopening.
- *While a game runs* (`monet-rest`'s test, asked only when a picture is
  due): the KWin snapshot is a script KWin loads and runs on the thread that
  draws the screen, so a picture after every Alt+Tab would make the game hitch
  a few seconds later. A picture that's due waits until the game has quit
  (looked at every fifteen seconds, or at the next change) or five minutes
  have passed since the last one. Windows closed meanwhile are taken out of
  the last picture as soon as things settle (`trim_work`: a file, not KWin).
- *A restart begins.* Plasma starts `org.kde.Shutdown` (plasma-shutdown, a
  D-Bus-activated service) for each restart, shutdown and sign-out, before
  ksmserver and KWin ask a single app to close, and ends it when one is
  cancelled; `systemctl reboot` and the like come with logind's
  `PrepareForShutdown`. `monet-work` watches both (watching never starts
  either): the windows you closed since the last picture are taken out of it
  and nothing more is written, so what the restart itself closes comes back.
  A cancelled sign-out starts pictures again half a minute later.
- *The next sign-in.* `monet-session` runs `monet-quick trip-apps-again` at
  every sign-in: a trip's return first, then the last sign-in's picture
  (another logind session, also after a sign-out on the same boot) becomes
  `work-return.json`, once, and reopens with the trip's machinery: no app
  twice (those running already, starting by themselves at sign-in, or just
  reopened by a trip are left alone, and a trip that ended the last session
  keeps its own return), each window on its monitor (by its maker, model and
  serial, wherever it's plugged in now, else its port, else where it opens),
  desktop, place, size, maximized, full screen, above, minimized, with the
  order and the active window on an untouched desktop. Slow apps get forty
  seconds after a start. A browser whose own session can't be confirmed opens
  as from the menu; private browsing stays closed. With everything back,
  nothing is said; what couldn't reopen gets one notice and a summary with
  Retry on Power & Sleep.
- *KDE's restore* is off so nothing opens twice (`/etc/xdg/ksmserverrc` and
  `monet-look`: `loginMode=emptySession`); the first sign-in after updating
  reopens what KDE saved at its last sign-out, once. An account that chooses
  KDE's own in KDE's Desktop Session settings keeps KDE's for restarts.
- Settings → Power & Sleep → **Reopen your work** (and the same switch on Play
  on Windows) turns it all off and forgets what was waiting, never files.

## The last 30 seconds

Games & Controllers turns on `monet-replay.service` (per person): GPU Screen
Recorder from Flathub (installed the first time) keeps the last 30 seconds
of the screen and its sound in memory, through KDE's screen-sharing question
asked once and then kept. Windows+Alt+G, as Xbox Game Bar has it
(`monet-replay.desktop`'s shortcut, set once by `monet-look`), sends the
recorder SIGUSR1 (it alone: its flatpak and sandbox would stop on it) and it
saves an MP4 in Videos.

## Which games need Windows

`monet-quick game-marks` reads AreWeAntiCheatYet's list (MIT, fetched at most
every three days, kept as Steam ids and a word): Supported and Running play in
Monet, Broken, Denied and Planned need Windows; games it doesn't list mostly
have no anti-cheat and get no mark. Epic's games are marked by their
namespace, which Heroic's library knows too. Play on Windows' covers mark
those that play here too, and Games & Controllers lists the games installed
here that need Windows, with Play on Windows when they're there too.

Players' reports count too, from ProtonDB: a Steam game installed here that
ProtonDB rates borked, overall and by its recent reports, plays on Windows as
an anti-cheat one does (AreWeAntiCheatYet's word wins where it has one), and
its sheet says players report it doesn't run in Monet. Only the Steam games
installed here are asked about (its summaries, one per game), each at most once
a week, by `monet-quick protondb-refresh` in the background after the gallery
opens, at most every ten minutes when it couldn't get through; nothing waits on
it. Reports can be out of date, so the game's menu has Play in Monet. They
speak for Proton only, so they count only for a game whose Windows build Steam
installed here (a program for Windows in its folder); one with a Linux build of
its own runs that.

## Windows' keys

Hands that learned Windows find its keys here: Ctrl+Shift+Esc shows what's
running (System Monitor), Windows+I opens Settings, Windows+A Quick Settings,
Windows+G Games (Windows' Game Bar), Windows+R runs or finds
something, Windows+E opens Files, Windows+Shift+S takes part of the screen, and
Windows+Up and Down maximize and minimize a window (KWin had them tile to the
top and bottom), Windows+Z shows the snap layouts, and Windows+Space switches to
the next keyboard layout (beside KDE's Meta+Alt+K; since 0.9.4, once for every
account, `keys-094`), and Windows+Tab shows all the windows, as Windows' Task View (it was a second Alt+Tab). Each adds to the keys a tool has: its own stay.
`monet-keys.service` sets them once per account before KWin reads its keys
(`monet-look --keys`, into `kglobalshortcutsrc`), so they work from the first
sign-in; Windows+A and Windows+G are the widgets' own keys, given once Plasma's
running (`monet-look --widget-keys`). A key someone changes afterwards stays
theirs. Settings → Mouse & Keyboard lists them to learn them by.

## Windows programs

A Windows program or installer opened in Files (an `.exe` or `.msi`; Monet's entry
is the default for them) brings up Monet's sheet, which Quick Settings shows as
it shows Settings (`monet-quick windows-program` rings the same doorbell): the
program's name and a choice. **Run in Monet** runs it through Proton, as Windows
games run here (`umu-run`, in the image, in a Windows of Monet's own for
programs, `~/.local/share/monet/windows-programs`, with Steam's Proton when
Steam has one and umu's own otherwise; the first time, a note says umu is
getting ready). It runs in a user unit of its own, and afterwards each program
an installer put in the Start menu becomes an entry in Monet's app menu (its
shortcut's target, read from the `.lnk`'s LinkInfo; uninstallers left out,
entries whose program is gone removed). **Open in Windows** copies it into the
folder for files on both sides (`C:\Shared with Monet` in Windows, where it
stays to open again; one saved there already isn't copied at all) and restarts
with `program:<its place there>`; Monet Bridge finds it there and starts it as you, never as administrator, and Windows stays, as when
it's opened from Monet. When Windows' drive isn't open this time, is someone
else's, or has no room, the sheet says so and Open in Windows waits. Files'
menu on a Windows program has Run in Monet and Open in Windows… too.

**Your Windows apps** (Word, Photoshop, iCloud's, G Hub) are in Monet's app menu
and its search, each saying "Opens in Windows". When Windows' drive opens,
`monet-windows-drive bring` reads the Start menu (the person's own Windows
account's, then everyone's). It reads each shortcut's target from its LinkInfo,
or from the path it keeps with environment variables. It leaves out:
- Windows' own tools, and its system folders in the menu.
- Games and their launchers: Games has them.
- Browsers, since Zen has their bookmarks, and OneDrive, since Files has it.
- Uninstallers and help, and shortcuts whose program is gone.

Each app's icon comes from its program's own resources (PE icon groups, a PNG or
a bitmap turned into one with Pillow). The icons go into the person's icon theme
(`hicolor/256x256/apps/monet-windows-app-*.png`), where Monet frames them as it
frames any app's. The list goes beside them (`~/.local/share/monet/windows-apps.json`).

At sign-in, `monet-quick windows-apps` turns the list into entries
(`monet-windows-app-*.desktop`), unless Monet has an app of that name itself
(Discord, Spotify). Choosing one rings the same doorbell as a program
(`windows-app`): the sheet shows the app with its icon and one bright Open in
Windows, and the restart carries `app:<slug of the shortcut's place under
Programs>`. Monet Bridge looks the id up as the person (`scan_apps`, so their own
Start menu counts) and opens the shortcut itself, so its arguments and folder are
Windows' own. Windows stays, as for programs. Without Quick Settings, `monet play
app:… --confirm` asks instead.

**Microsoft Store apps** (iCloud, WhatsApp, the new Teams) have no shortcut on
the drive, so Windows lists them itself.
- **Listing them:** at each sign-in, Monet Bridge's Agent (which runs as the
  person) asks `Get-StartApps` for the apps whose ids are a Store app's
  (`Family_PublisherId!App`). It keeps a checked list in the shared Games
  folder's `.monet/store-apps.json` (`parse::store_apps`).
- **Reading them here:** `monet-windows-drive` reads that list, leaving out
  Windows' own apps (Calculator, Photos, Settings), Xbox's and the like.
- **Logos:** each logo comes from the app's package on the drive (`Program
  Files/WindowsApps`, the newest version). That's its manifest's
  `Square44x44Logo`, the biggest file of it, unplated first.
- **Opening one:** Bridge opens it with `explorer.exe shell:AppsFolder\<id>`.

Advertised shortcuts (an older Office's), which lead to no program, aren't
listed. The app menu's search finds them, and so does the Store's.

## The Store

The Store is Monet's own window (`monet-store`, Qt for Python as Games and
Settings are), in place of Bazaar, which couldn't take results from outside and
didn't look like Monet. It's built from what's on the PC already:
- **The catalog** is Flathub's AppStream file, which Flatpak keeps up to date
  (`/var/lib/flatpak/appstream/flathub/x86_64/active`), read with ElementTree in
  under a second: names, summaries, descriptions, keywords and screenshot
  captions in the nearest language (each is given once per language), its
  cached icons, whether Flathub checked the developer, the licence and the last
  release. A new Monet without the file asks Flatpak for it first.
- **What's kept out:** Bazzite's blocklist (`/usr/share/ublue-os/bazaar/
  blocklist.yaml`, the blocks without conditions and the ones for KDE), runtimes,
  and anything without a proper app id.
- **Hung like a gallery**, so it isn't one more grid of cards:
  - **Today's pick** opens the front page: a screenshot hung in a paper mat on
    the painting of what the app is for, with a placard to install it from (one
    of Monet's picks, another each day).
  - **Rooms:** each row of Monet's picks (`store/content.yaml`) is a strip of
    The Hours with its placard pinned to the edge, the first apps framed (their
    screenshot in a mat, the app's picture pinned to it, the label under it),
    the rest as a wall of small tiles that say what they're for under the
    pointer.
  - **Most installed this month**, numbered in Fraunces, after the first room;
    **Fresh paint** (apps people use with a release in the last 30 days) on a
    band of brushstrokes after the third.
  - **Sections** each have their own painting, cut from all four series by
    daylight and by night (`make-store.py`), with the section's name on a
    placard. They sort by Popular (Flathub's monthly installs, kept a day in
    `~/.cache/monet/store/popular.json`), Recently updated or Name (kept for next
    time), narrow to a kind of app (`KINDS`: Strategy, Emulators, Making music,
    Code editors…, each with how many), and to the apps Flathub checked. In the
    Popular order the top three stand on a podium, framed and numbered.
  - **An app's page** is under its section's painting, fading into the paper,
    with its picture on a paper tile over the painting's edge; its screenshots
    as a gallery (one big in a mat, a caption in Fraunces, the rest to pick
    from), and More like this at the end (the most AppStream categories in
    common, a kind counting more than a section).
- **Scrolling** glides: Kirigami's WheelHandler on every page (a notch is 96
  pixels, as smooth scrolling is set in Plasma), and no sideways list on a page
  catches the wheel.
- **Search** wants every word somewhere (name first, then keywords, the id and
  the summary) and breaks ties by installs. It also looks through the apps in
  the person's Windows (`windows-apps.json`, opening there). An app only made
  for Windows (Photoshop, Office, Premiere) gets a note with what does the same
  here; when it's in their Windows, it's listed under it.
- **An app's page:** screenshots (Flathub's own copies, kept on disk), the
  description, what it can reach (its Flatpak metadata from `flatpak
  remote-info`, said plainly: programs outside, all files, the home folder,
  devices, the internet), download and disk sizes, version and website.
- **Install and remove** run `monet-store --do` in a process of its own, which
  uses libflatpak (PyGObject) and prints its progress as lines of JSON. An
  install downloads first, in one more process (`--install-worker`), and only
  installs once the download is whole. A download with no progress for 45
  seconds has lost Flathub and is stopped, as is one cancelled; the install
  that follows runs to its end. While a fully downloaded part is copied into
  the system's store, which reports no progress, the 45 seconds wait.
  Flatpak's polkit rule lets an administrator in without a password; anyone
  else is told only an administrator can.
- **Everywhere:** the bar's and the menu's Store, `appstream://` links
  (`mimeapps.list`), and a Bazaar or Discover pinned before: `monet-look` leaves
  each a hidden menu entry that opens the Store.

## One game library

Games is an app of its own (`monet-games`, Qt for Python as Monet Setup is, with
its window in `linux/share/monet/games`), opened by the Games button in the bar
(the sun as a play button, left island, now only a launcher), Windows+G, or the
menu; opening it again brings its window forward (one window, by a local
socket that also hands over the desktop's activation token). It's a library the
size of Settings, after Steam's but in Monet's look: down the glass side, the
name, search, the sections (All games, Favorites, Recently played, Plays on
Monet and Plays on Windows when there are both) and under Stores each store with
games, each with its count and a swatch or the launcher's picture; on the paper,
the section's covers, tall (Steam's 600×900 library art, from its cache or its
CDN; Lutris' cover art; Heroic's square art; otherwise a glaze from the
paintings with the game's banner hung on it and its name), sorted by Recent,
Name, Play time or Size (kept with the window's size, QtCore's Settings).
Above every game, Continue playing shows the four played last, wide. A cover
opens its game's page: its wide hero picture with the name, Play (Play on
Windows for one that needs it), where it plays, when it was last played, the
play time and the size on disk, the star and a menu, and a note about where it
plays (installed once for both, its anti-cheat, players' reports) or its
download; Counter-Strike 2's also has FACEIT (see A trip to Windows). Hovering a cover shows the star (favorites keep it) and the sun,
which plays it without the page. Favorites are kept in
`~/.config/monet/favorite-games.json` (`monet-quick favorite GAME on|off`).
Play time comes from each launcher's own count (Steam's localconfig Playtime,
which covers every PC the account plays on; Heroic's timestamps; Lutris'
hours) and, for Windows, from Monet Bridge, which times each game a trip
started from when it appears until it closes (`playtime.json` in
ProgramData\Monet, `minutes` in the games list); a Steam game counts the larger
of the two, anything else both added. The size is Steam's SizeOnDisk or
Heroic's install size. The window uses nothing of Plasma's: Kirigami's colors
only, its own pills, menu and sheets, and Monet's words through KDE's i18n
calls answered from the same catalog (`Words`), so the translation tools find
them as they find the widgets'. Pictures from the web are kept in a disk cache.

The library (`monet-quick library`) has Steam's games installed here (its appmanifests),
Heroic's (Epic through legendary, GOG, Amazon through nile and games added by
hand: what each store's file says is installed, titles and covers from
Heroic's `store_cache`, in `~/.config/heroic` or the Flatpak's), Lutris'
(its `pga.db`, read-only, without the games it plays through Steam; its
banners as covers, started with `lutris:rungameid/…`), and the
games Play on Windows offers (Monet Bridge's list and the extras; an Epic or
GOG game only Windows has takes its cover from Heroic's library cache, which
lists every game you own). A game on
both sides is one: Steam's by its id, Epic's by its app name, the same in
Heroic and in Windows. Each says where it plays: **Plays on Monet** when it's
installed here and its anti-cheat doesn't want Windows, otherwise **Plays on
Windows**. Play starts a Monet game right away, the way Steam's Play or
Heroic's own shortcuts do (`steam://rungameid/…`, `heroic://launch?…`), and a
Windows game the way Play on Windows always has: asked once, the sun sets,
the PC restarts in Windows with it. A game installed here that needs Windows
but isn't there yet says so, and Restart opens Windows to install it. Only
ids of letters, digits, dots, dashes and underscores are listed, as they go
on a command line. Find a game, at the top of the side (or Ctrl+F), finds one
by name, accents and capitals aside, and Enter plays the only one it finds. A game that needs
Windows and is still in Monet's own Steam folder, while Steam here has Windows
games, asks to be moved there instead (Show in Steam opens its page:
Properties, Installed Files, Move install folder), so it plays in Windows with
nothing to download. A right-click (or the Menu key) on a game offers Play on
Windows for one that plays on both sides, and Show in Steam and Uninstall…
(Steam's own question, `steam://uninstall/…`) for Steam's. A game
Steam is downloading says how far it is, with a lily line along its cover,
looked at again every few seconds while Games is on screen; with none yet,
Open Steam is there to get some. It works from the keys too: typing on the
covers finds a game; the arrows move a ring between games, Enter or Space opens
the page of the one it's on (where Enter plays), Esc goes back, the Menu key
opens its menu, and Up from the top row goes back to the search. A game that
plays on both sides says so on its cover (Monet · Windows), as Windows' do.
The list itself puts the games played in the last 30 days first, newest first,
then the rest by name (when each was played, as Recently played knows it).
AreWeAntiCheatYet's list is fetched again in the background when it's three
days old, so opening Games never waits on the internet but the first time.

**Every game you own, installed or not.** Games is a launcher and a place to
look through your games, so it lists what each launcher you're signed in to
says you own, not only what's installed, each marked Installed, Downloading
(with how far), or Not installed (with its size when the launcher has said).
Above the covers, All, Installed and Not installed choose which; Recent puts
what's downloading first, then what's installed, then the rest, each by when
it was played, and Continue playing only has installed games. A game not
installed shows its cover faded with Not installed on it, and its sun becomes
an arrow: Install (or Install with Steam on its page) opens the launcher's own
installer, where you choose where it goes (`monet-quick install`):
`steam://install/APPID`; Heroic's `heroic://launch?appName=…&runner=…`, which
for a game Heroic hasn't installed asks whether to install it and opens its
install dialog (Heroic's `protocol.ts`); `lutris:install/SERVICE:ID`, which
installs a game a Lutris service lists. One that's downloading opens the
launcher's downloads instead (`steam://open/downloads`; Heroic and Lutris
opened). A game owned in a launcher here and installed in Windows is one game,
as before; its menu adds Install in Monet when it can play here. One whose
anti-cheat wants Windows has nothing to install here, and Play asks to go to
Windows to install it there.

Where each list comes from. **Steam**'s own files only know what's installed:
each library's `appmanifest_*.acf`, whose StateFlags say ready (4), an update
waiting (2 with 4), updating or downloading (256, 1024, 262144 and up: adding
files, preallocating, downloading, staging, committing), paused (512) or
waiting to start (2 alone), and BytesDownloaded/BytesToDownload how far
(the flags as Lutris' `docs/steam.rst` lists them). No file Steam documents
lists what an account owns: Depressurizer reads the account's licenses from
`localconfig.vdf` and Steam's binary `packageinfo.vdf`/`appinfo.vdf` caches
(SteamDatabase's SteamAppInfo documents their formats, changed as recently as
2024), but they cache every account that signed in, keep expired licenses,
and aren't Valve's to rely on. So the list comes from Valve's documented Web
API, `IPlayerService/GetOwnedGames` (include_appinfo, include_played_free_games,
skip_unvetted_apps=false), as Lutris and Playnite do; Lutris ships a key of
its own, which only sees public profiles, while Playnite asks for the
person's own key, which Steam answers for its own account even with its game
details private. Monet does the same: in Games, Add Steam key explains it once
and opens steamcommunity.com/dev/apikey (Steam asks for a domain name, any will
do, and for approval in the Steam app on the phone, Steam Guard's mobile
authenticator being required since 2023). The key goes to `monet-quick
steam-key` on stdin, never a command line, into `~/.config/monet/steam-key`
(0600); Forget key removes it and every list it fetched. Never a password.
The account is the one signed in last (`config/loginusers.vdf`: MostRecent,
then Timestamp, of Valve's Steam and Flathub's); its list is kept in
`~/.cache/monet/owned/steam-STEAMID.json` (0600) with when it was fetched,
asked again in the background (`monet-quick owned-refresh`) when Games opens
or comes forward, at most every quarter of an hour, and shown from there
offline. A key Steam turns away (401, 403) or an account whose games it won't
share (an empty answer: a key from another account, game details private) says
so above the covers, with Change key; offline, the list kept is used. Play
time and when it was last played come from the account's `localconfig.vdf`
too. Covers come from Steam's picture cache, read once per look
(`steam_pictures`), else its CDN. **Heroic** keeps each store's library in
`store_cache/{legendary,gog,nile}_library.json`, what you own there, and
empties it when you sign out of that store, so those are owned; installed is
`installed.json` as before; the size once installed is in its install
dialog's cache (`*_install_info.json`, `manifest.disk_size`) when that was
opened; what's downloading is its download manager's queue
(`store/download-manager.json`, the first one downloading while Heroic is open,
the rest waiting); how far, Heroic tells only its own window. **Lutris** lists
what each service connected to it says you own in `pga.db`'s `service_games`
(Epic, GOG, Amazon, Humble, itch.io, EA, Ubisoft, Battle.net, ZOOM: not
Steam's, which Steam's own list has, nor its website's or the desktop's),
minus what it installed (`games.service`/`service_id`). Downloads are looked
at again every five seconds only while Games is on screen (WindowActivity, as
Settings), and a library that came back the same changes nothing on screen.

Monet Bridge's list of Windows' games has Steam's, Epic's, Riot's, GOG's in the
shared folder, and, found as Playnite finds them: Ubisoft Connect's (its own
`Ubisoft\Launcher\Installs` key, started with `uplay://launch/ID`), Battle.net's
(Blizzard's uninstaller is given the game's uid, which names the code its client
starts it by: `Battle.net.exe --exec="launch AUKS"` for Call of Duty) and
Rockstar's (its uninstaller's `-uninstall=gta5`, started with the Rockstar Games
Launcher's `-launchTitleInFolder`) and EA's: every folder the EA app installs
a game in has `__Installer\installerdata.xml`, which names the game and the
offer ids the EA app starts it by (`origin2://game/launch?offerIds=…&autoDownload=1`,
as Lutris starts them), found where Windows' list of programs says EA's games
are, in `Program Files\EA Games` and in the shared Games folder. So those play
on Windows from Games with nothing added by hand.

A game a launcher starts seems to start from Monet. While the EA app (or
Battle.net, Ubisoft Connect, Epic's, Rockstar's or the Riot Client) opens and
starts the game, Monet's painting stays in front of it (the cover, held
topmost without taking the keyboard); as soon as the game's own program runs,
the painting goes to the back, under the game, and the launcher's windows are
minimized. If the game hasn't started within a minute the launcher must want
something (signing in the first time, an update), so the painting steps aside
and lets it be seen. When the game closes, the trip back to Monet restarts the
PC, which closes everything; if you stay in Windows instead, the launcher is
closed for you once the network has been quiet for a few seconds (its cloud
saves done), every program in its own folder but its Windows services and the
game's. Steam isn't closed: it's where friends and chat are. In Monet the same
idea goes as far as the launchers allow: Play starts Steam in its tray
(`-silent`) when it wasn't running, and Heroic without its window (`--no-gui`).

## Install a game once

**BitLocker.** Device encryption is on by default on many Windows 11 laptops.
Settings → Games & Controllers → Shared with Windows asks for the drive's
recovery key (48 digits) once, with where to find it (the Microsoft account,
aka.ms/myrecoverykey, or Windows' Manage BitLocker). How it travels and is used:
- **From Settings to root:** sealed with the helper's one-time pad, as a
  password is, then handed to root's `monet-windows-drive unlock` on its stdin
  (pkexec, no password, as Settings' other helpers), never on a command line.
- **Checking it:** the key is first tested against each BitLocker partition
  (`cryptsetup open --type bitlk --test-passphrase`). The one it fits opens as
  `/dev/mapper/monet-windows-…`, where everything else finds Windows as on a
  drive that isn't encrypted.
- **Keeping it:** sealed with `systemd-creds` (the PC's TPM where there is one,
  and the system's own key) in `/var/lib/monet/bitlocker/<uuid>.cred`, root's
  only. At every start it opens the drive before Windows' setup
  (`ExecStartPre` of `monet-windows-setup.service`, which can then put Monet
  Bridge in) and before the shared folders look for Windows.
- **No Bridge yet:** Settings says Bridge installs itself at Windows' next start.

**Windows hands its key over** when it gets encrypted after Monet put Monet
Bridge in. That happens when Windows 11 turns device encryption on as someone
signs in with a Microsoft account, or when BitLocker is turned on. Nobody types
48 digits then:
- **Monet's lock:** a 3072-bit RSA key pair, made the first time and sealed with
  `systemd-creds` as the typed keys are (`/var/lib/monet/bitlocker/handover.cred`).
  While Windows' drive is open, `monet-windows-drive` leaves the public half, as
  .NET's `RSAKeyValue` XML, in `ProgramData\Monet\from-monet`. Bridge makes that
  folder for administrators only, so no other Windows account can leave a lock of
  its own there.
- **In Windows:** at each sign-in, Bridge's Agent (the person, as administrator)
  asks BitLocker's own WMI class (`Win32_EncryptableVolume`) for the system
  drive's numerical-password protectors, once the drive is fully encrypted.
  Windows PowerShell's RSA locks each one (OAEP), and Bridge leaves them on the
  EFI partition (`EFI/Monet/bitlocker.json`), once for each protector (noted in
  the same folder). Only locked keys leave PowerShell.
- **At Monet's next start:** `unlock_saved` reads that file. The private half
  reaches openssl through a pipe, never a file or a command line. Each key is
  tried and kept sealed as a typed one, then the file is deleted from the EFI
  partition.
- **Settings:** once the lock has been left, the BitLocker card says to start
  Windows once, or type the key.
- **Not covered:** a Monet installed beside a Windows that was already
  encrypted. Bridge isn't in it yet, so the key is typed once; after that Bridge
  is put in and hands over later keys (a new one after Windows changes it).

cryptsetup can't open Vista's BitLocker or a partly decrypted drive, and it
never changes BitLocker's header. A Windows whose encryption is only waiting
for activation has no recovery key yet: that one stays closed.

Windows can't read Monet's drive, but Monet can write Windows' when Windows has
shut down fully, so a game lives on Windows' drive and both sides play it from
there. At every start `monet-windows-drive.service` (before the sign-in screen)
looks for a Windows with Monet Bridge (`ntfsls`, nothing mounted), opens one
encrypted with BitLocker whose recovery key was typed once (below), and asks
`ntfs-3g.probe --readwrite` whether its
drive is safe to write: not hibernated or asleep with Fast Startup (Bridge's
installer turns that off), no unfinished journal after a crash. Only then is it
mounted, with the kernel's ntfs3 (the newer ntfs, then ntfs-3g, if it can't),
finding names in any case as Windows does where the driver can (`nocase`), at
`/run/monet/windows-drive/c`, inside a folder only root can enter (the drive's
own top folder would let everyone in; not `windows_names`:
Steam may put Proton beside the first game that needs it, and Proton's own
files have names like `c:`). Only its `Games` folder (`C:\Games`) is shared,
bound at `/run/media/Windows games` and owned by the PC's first person, for
them alone (`umask=077`: no other account here reads Windows' files). A
`C:\Games` that leads somewhere else (a junction a Windows account made) is
neither followed nor shared, and Steam's library mark is made without
following links.
Shutting down unmounts it cleanly before any trip. Files doesn't list that
drive among its devices (a udev rule in `/run/udev/rules.d` sets
`UDISKS_IGNORE` for it): opening it there would ask for an administrator,
or, with Windows asleep, put its files at risk.

The folder is a Steam library: `libraryfolder.vdf` as Steam writes one, and
`steamapps/compatdata` and `shadercache` as links to Monet's own Steam, since
Proton's prefixes hold names and links NTFS can't (Valve's advice). Just before
Steam starts with the session (an `ExecStartPre` drop-in on its autostart unit,
`app-steam@autostart.service`), and at sign-in when it isn't running,
`monet-quick steam-share` adds it to Steam here
(`libraryfolders.vdf`, both copies) and gives every game in it Proton
Experimental unless one was chosen (`CompatToolMapping` in `config.vdf`), so
Steam here keeps Windows' build, the one Windows plays, and never swaps in a
Linux one (what breaks a library shared by hand). Steam's files are edited in
place (KeyValues blocks found by their keys, entries added as Steam writes
them), each kept once as `.before-monet`. Settings → Games & Controllers →
**Add to Steam** does it now, closing Steam for a moment. In Windows, Monet
Bridge adds `C:\Games` to Windows' Steam as the person, before Steam starts for
a trip (`share_with_steam`, asking a running Steam to quit first), and scans
it even before Steam lists it. Files Linux makes there let everyone write, so
Steam in Windows can update them. The Games widget marks such a game as on
both sides (`shared`): installed here, and Play on Windows starts it there
without a download. One that needs Windows and is still in Monet's own library
says how to move it (Steam's Move install folder).

Heroic's games can live there too. An Epic game Heroic (legendary) installed
in Windows games is made ready for Epic's own launcher the way legendary's EGL
sync does it: at sign-in `monet-quick epic-share` copies the install's
manifest into the game's `.egstore` with its `.mancpn`, and leaves a note in
`Games\.monet\epic\APP.json` (the catalog ids, version, program, a stable
installation GUID); notes for games no longer there go. At its start Monet
Bridge writes the launcher's `.item` for each note it hasn't got (legendary's
template, `bNeedsValidation` so the launcher checks the files once), and again
when Heroic updated the game while the launcher's entry is still the one Bridge
wrote (`epic-written.json`); one the launcher updated itself, or has elsewhere,
is left alone. It forgets an `.item` in Games whose folder is gone, and closes
a running launcher so it reads them. On the first trip for such a game, a
Windows without Epic's launcher gets it first (`Install-Launcher.ps1`, with no
questions; see Downloading once). GOG's games are DRM-free:
Bridge finds each one's
`goggame-<id>.info` a folder or two into Games and starts its primary play task
itself, as `gog:<id>`, the id Heroic's GOG games have in Monet too.
Without Heroic, the card offers Get Heroic: Flathub's
(`com.heroicgameslauncher.hgl`, installed as Monet installs the replay
recorder) and opened to sign in (`monet-quick get-heroic`).

## Downloading once

A game or a file is downloaded once, for both. Besides the Games folder,
Windows' drive keeps a folder for files on both sides, `C:\Shared with Monet`:
`monet-windows-drive` shares it at `/run/media/Shared with Windows` (the
person's alone, as the Games folder; a junction there is never followed), Files
lists it with your places while it's there ("Shared with Windows", in
`user-places.xbel`, gone again when the drive isn't open), and Explorer's Quick
Access has it in Windows (Bridge pins it once, as you). A download, a mod or an
installer saved there once is in both, and Open in Windows on a program in it
copies nothing.

Folders Monet makes on Windows' drive get its root's permissions from Linux's
NTFS drivers, which let Windows' accounts add folders but not write in them, so
Bridge grants Windows' accounts Modify on the Games folder and the shared one
once, everything in them then (`icacls … /T`, in the background, a marker in
`ProgramData\Monet`): Steam in Windows installs and updates games there.

Launchers come ready: when a game in the Games folder needs a launcher Windows
hasn't got (Epic's for one Heroic put there, Ubisoft Connect or Battle.net for
one theirs in Monet did), `monet-quick launchers` fetches its installer from its
maker into `Games\.monet\installers` while you're in Monet (about 250 MB each
for Epic's and Ubisoft's, Battle.net's a small one), so the first trip installs
it with nothing to download; `monet-windows-drive` notes which launchers
Windows has (by their programs on its drive), and an installer goes once
Windows has the launcher. In Windows, `Install-Launcher.ps1` runs only an
installer its maker signed (Epic Games, Ubisoft, Blizzard Entertainment, by
Authenticode), else fetches it itself: Epic's and Ubisoft's install with no
questions as administrator; Battle.net's shows its own window, so it runs as
you, and Bridge waits for it.

Discord comes along the same way, for calls during a trip:
- **Fetched here:** someone who uses it in Monet (Discord's or Vesktop's
  Flatpak) gets its Windows installer fetched too (`DiscordSetup.exe`, signed by
  Discord).
- **Installed there:** on the trip to sign in to launchers, Bridge puts it in
  first, as the person, since Discord installs for one account
  (`%LOCALAPPDATA%\Discord`). Then it's on the list to sign in to.
- **After that:** Windows starts it at every sign-in, so a call carries on after
  the switch. `monet-windows-drive` sees it in the person's own Windows account
  (`AppData\Local\Discord\Update.exe`), and Bridge opens it through its
  updater (`--processStart Discord.exe`).

Battle.net's and Ubisoft's games install once too, through their launchers in
Monet (Lutris, Wine): in each Wine prefix in `~/Games`, drive W: is the Games
folder (`dosdevices/w:`, one someone made stays), and Lutris and Heroic from
Flathub are let see it (`flatpak override --filesystem`). A Battle.net game
installed on W: has the `.build.info` Battle.net writes, which names it; Bridge
lists it from there (`battlenet:CODE`), and Windows' Battle.net, asked to play
it the first time, offers to locate it (the Play sheet says where:
`C:\Games\…`, from the games list's `locate`). A Ubisoft game's install
(the Wine prefix's `system.reg`, `Ubisoft\Launcher\Installs\ID`) is noted
in `Games\.monet\ubisoft\ID.json`, and Bridge writes the same key in
Windows (the folder in `C:\Games`) for Ubisoft Connect, leaving one it has
already alone.

The EA app works the same way (Lutris' `ea-app`, on drive W: too). Its games
need nothing noted: Monet Bridge reads their `installerdata.xml` in the shared
Games folder. The EA app in Windows has no Locate, so for one it doesn't know
yet Play opens its page without downloading and the sheet in Monet says to
choose Download with `C:\Games` as the place: the EA app finds the game there
and only checks it.

Getting them is one tap: Settings' Get Battle.net, Get Ubisoft Connect and Get EA app have
Lutris (Flathub's, when there's none) install them with its own installers
(`lutris:battlenet`, `lutris:ubisoft-connect`), and Monet gives the new prefix
drive W: as soon as it's there (`monet-quick wine-watch`); once one's here, the
button opens it. The gallery lists a Battle.net game on W: before Windows has
(Monet reads its `.build.info` as Bridge does, with the same table of codes),
and opening the gallery runs the sharing steps again in the background (at
most every ten minutes), so a game installed since sign-in has its launcher's
installer fetched before the trip. While Windows installs a launcher, Monet's
cover says so ("Getting Battle.net ready") instead of Windows' desktop.

What Windows' own capture tools saved comes over too: after the drive is open,
`monet-windows-files.service` moves the person's own Windows account's
`Pictures\Screenshots` and `Videos\Captures` (pictures and videos only; their
account is the one called as they are here, as Monet's Windows names it, or the
only one there is, never someone else's) into
the first person's Pictures › Screenshots and Videos, named in their language
(`user-dirs.dirs`). Read as root, written as the person (so a link of theirs
can't send it elsewhere), checked, then removed from Windows; a file of the
same name gets a number unless it's the same one. Steam's own screenshots (F12)
in Windows' Steam are copied there too, not moved, as Steam in Windows lists
them, each once (`/var/lib/monet/windows-steam-shots.json`), only those of the
Steam accounts the person uses in Monet too. The next sign-in
says so once.

So do the browsers' bookmarks. The same service reads what Edge, Chrome, Brave,
Vivaldi and Opera keep (each profile's `Bookmarks`, JSON) and Firefox
(`places.sqlite`, copied first with its journal and read read-only) in the
person's own Windows account. Only web addresses are kept, and empty folders
are left out. It writes them as the person into one bookmarks file
(`~/.local/share/monet/windows-bookmarks.html`, Netscape's format, which every
browser imports), with a note of which browsers and how many
(`windows-bookmarks.json`):
- **One browser:** its bar becomes Zen's toolbar, and the rest Zen's bookmarks.
- **Several:** a folder for each, the one with most bookmarks first.

`monet-quick zen` (at sign-in, and when that file changes: `monet-zen.path`)
puts it in a Zen profile that hasn't started yet as `bookmarks.html`.
Firefox's own first start imports that file into a new profile in place of its
few default bookmarks, so nothing of Monet writes Zen's database. A Zen
already in use is never touched. For it, Settings → Default Apps → From Windows
has Add to Zen: the file goes into Downloads as "Bookmarks from Windows", and
Zen's bookmarks window opens (`-chrome
chrome://browser/content/places/places.xhtml`), where Import and Backup adds
it beside Zen's own.

History doesn't come over: a bookmarks file can't carry it, and writing Zen's
database by hand isn't safe. Passwords can't either: Windows seals them
(DPAPI, and Chrome's app-bound keys), so the card says how. Export them from
Edge or Chrome into Shared with Monet, then use Zen's about:logins → Import
from a File, with Show the folder.

## Your photo, painted

Light & Wallpaper's sixth painting is a photo of yours, in Monet's hand and in
The Hours' four lights, so the desktop still drifts from dawn to night with it.
**Choose a photo…** (Qt's file dialog) hands it to `monet-quick paint-photo`,
which paints it in its own unit (`monet-paint.service`, nice 10, idle I/O)
while Settings shows how far it is; the wall changes to it by itself when it's
done, and the last one stays until the new one has all four lights.
`monet-paint` (NumPy and Pillow, in the image) uses the brush The Hours were
painted with (`tools/make-paintings.py`' bristle stamps): the photo the right
way up and cropped to the screen's shape (2560 × 1440, or 3840 × 2160 for a 4K
screen), a little more color, a blurred underpainting, then four layers of
strokes from broad to fine, each along the picture's edges (its smoothed
structure tensor) or level where it's smooth, in the color under it, the finer
ones only where the canvas still strays from the picture. The four lights are
the same strokes, each mapped onto that light's palette from The Hours (rose
and lavender at dawn, near the photo at midday, orange and violet at dusk,
moonlit blue at night), into `~/.local/share/monet/paintings/photo/` with a
preview tile beside them. `monet-light` hands the wallpaper the folder
(`PhotoFolder`), on the desktop and the lock screen, and falls back to The
Hours if it's gone; the placard calls it "Your photo, dusk".

## Not Apple

Monet takes Apple's simplicity, not its look: no menu bar, no dock, no traffic
lights, no San Francisco, no Apple wallpapers or names. Its identity is its
own: the painting, the hours, one sun.

## Making the artwork

Everything is generated, so it can be changed and rendered again:

```sh
python3 tools/make-paintings.py   # The Hours, Water Lilies and Haystacks (4K)
python3 tools/make-branding.py    # marks, Windows icon, installer art
python3 tools/make-icons.py       # icon theme, brush texture
python3 tools/make-cursors.py     # pointer
python3 tools/make-sounds.py      # sounds (needs soundfile)
python3 tools/make-plasma-style.py
python3 tools/make-decoration.py  # window frames (after make-icons.py's painter)
python3 tools/make-kvantum.py
python3 tools/make-gtk.py
python3 tools/make-zen.py         # Zen's window ground and new-tab paintings
```
