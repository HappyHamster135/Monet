# Monet 0.9.9-1 release qualification

This branch follows the 0.9.9 release source. New changes need their own beta
image and qualification; existing beta receipts apply only to their recorded
source. The stable update channel remains separate.

## Update and rollback consistency — 4 December 2026

Updates and rollback now use one deployment snapshot for the running system,
next restart and saved recovery system. Starting a change invalidates older
reads, and every result, including failure, refreshes that shared state. Restart
actions stay disabled until readback confirms the selection; a queued rollback
has one restart action. An automatic update in progress disables conflicting
manual changes and refreshes while the Updates page is visible.

Unattended updates skip an unreadable boot state or a queued rollback. The
privileged update and beta-install helpers also check the boot selection inside
the lock shared with rollback, closing the race between the service condition
and installation. A pending staged update still permits retrying unfinished app
updates. Read-only update checks remain available.

The focused checks pass: 57 Rust unit/CLI cases, 62 backend checks including
native systemd fixtures, all 76 Settings checks and 30 update/recovery checks
against the packaged QML. The local image includes a rebuilt static helper and
matching Qt bytecode, with 145 installed-file hashes verified. The published
beta remains unchanged.

The exact local image also passes a disposable VM upgrade/rollback reboot
roundtrip. Rollback cancels a pending update, repeated rollback keeps the same
selection, subsequent automatic and manual updates are blocked, and the next
restart returns to the original 0.9.9 image digest. Secure Boot, SELinux, desktop
startup and the existing user-data/settings preservation fixtures pass. This is
update/rollback qualification of the local image; fresh Setup installation and
qualification of both graphics variants remain separate release checks.

Installed locally as source snapshot `12ca7979193e`: the new image is selected
for the next boot and its supported userspace changes are live. All 145 expected
files match, Updates and recovery agree, and the previous/pinned systems and
the user's disabled automatic-update preference remain intact. The host was not
rebooted. Reopen Settings to load its new interface, then restart when ready to
complete the system update. Receipts are in `target/update-consistency-20261204`.

## Backup reliability continuation — 4 December 2026

Failed hourly snapshots now stop before retention removes any saved versions,
and creation/deletion errors reach systemd and Recovery. External copies only
advance the last successful backup date and expire old recovery files when
rsync completes successfully. Partial transfers remain retryable. Progress
records are published atomically so concurrent Settings reads never see half
a JSON document. Recovery checks the scheduled external-backup service and does
not flag the normal absence of the transient Copy now service as a failure.

Verification covers 92 focused checks (the five opt-in systemd cases also run
separately), a real rsync permission-failure/retry, and three disposable Btrfs
snapshot scenarios. This continuation does not publish a new beta or qualify
a complete installation/reboot cycle.

Installed locally as `localhost/monet-local:20261204-recovery-reliability`, source
snapshot `cbebfd2e4e8cec1f59ed6235ae9d3ec25c18e003a8ce19706ed4aeb68f3fb963`.
Live application and all 142 tracked installed hashes pass; the same image is
selected for the next boot. Pinned recovery systems and automatic updates off
are retained. The packaged helpers pass 29 additional checks. Evidence is saved
in `recovery-reliability-20261204/verification.json` in the session evidence folder.

## Updates and reliability continuation — 3 December 2026

These are local changes after published `v0.9.9-1-beta.2`; the published release
is unchanged. They were subsequently installed on the development PC as recorded
below. The requested priority is updates, recovery and reliability.

Updates now shows **Running now** and **After restart** with the version, beta
number and short build identity from one deployment snapshot. A finalized update
or selected rollback still appears as the next system; an unused saved system
does not. A failed read is explicit. Refreshing this view uses local status only,
including the read-only system-service fallback for private OSTree repositories.

The automatic-update switch waits for the command and matching readback. A
cancelled authorization, timeout, stopped timer or unreadable status cannot claim
that updates are enabled. Pending writes disable duplicate toggles, old status
replies cannot overwrite a newer result, and failures stay visible with Refresh.
The About helper also uses the actual timer and saved choice instead of assuming
that a missing opt-out file means updates are running.

Beta lookup has separate checking, failure and successful-empty states, with an
explicit retry. Invalid offers are reported as unverified. Turning beta visibility
on during an existing release check schedules a subsequent beta lookup; changing
the choice twice cannot revive the older offer. New offers and confirmed empty
results clear obsolete installation feedback. Check, install and rollback entry
points guard against duplicate or overlapping foreground operations. A null
rollback reply leaves an actionable error instead of breaking its callback.

Saved-system reads now distinguish checking, a confirmed empty list and failure.
They share the validated deployment reader, including typed read-only D-Bus
fallback and build dates on private OSTree repositories. Rollback readback uses
the same fallback. Refresh failure preserves an already confirmed next restart;
duplicate reads and actions are guarded. Recovery diagnostics reject malformed
boot information, distinguish incomplete service status from healthy services,
and keep the previous report with a retry message when a new check fails.

The optional Setup VM desktop tour now injects a VM-only KWin focus observer via
firmware credentials. It verifies the active app before typing and before/after
Files and Settings captures, retries interrupted launches up to three times, and
records qualified apps and incomplete checks in `desktop-tour.json`. The observer
is not installed in Monet. An isolated real KWin session with Qt app fixtures
confirmed that a Steam window cannot qualify as Settings. The beta 2 tour's Steam
login screenshot remains unqualified; these changes do not retroactively pass it.

Final verification: **241 checks, five expected opt-in transient user-service
skips, no failures**, including backend, native Qt interaction, navigation,
recovery and Setup/VM regressions. A final compact-layout adjustment moves the
update action below the description when a long translated button would squeeze
the text; its five focused layout/action checks also pass without skips. Renders
cover 1000×780 and 760×600, light/dark content and Swedish at 150% scaling:
24 offscreen captures and 12 real private Wayland captures, with no QML warnings.
Catalog freshness and placeholders pass. New English messages have Swedish translations; other languages retain
their existing fallback behavior. The final receipts and source hashes are in
`target/updates-reliability-20261203/verification.json` and adjacent logs/images.

Before installation, read-only checks on the actual PC agreed through CLI and D-Bus: running beta 1,
no pending system, automatic updates off, with the saved 0.9.8-9 local build
available for recovery. No host settings or boot selection were changed. Test
processes were limited to two selected CPUs, with reduced priority and container
CPU quotas. No packaged image, full installation-tour rerun or physical hardware
qualification was performed for this continuation; those remain release gates.

### Local installation — 3 December 2026

At the user's request, the current runtime source was packaged in a complete
0.9.9-1 NVIDIA image, based on the previously qualified native image. The source
comparison identified eight changed runtime files and no native implementation
changes. The candidate passed container lint, 90 installed-file hash checks,
three packaged editor entry-point checks and seven behavioral Settings checks
against its actual installed resources, without skips or failures.

The image was installed from a verified OCI archive and applied successfully to
the running userspace. Settings, Plasma and Spotify were refreshed; the live
filesystem's 90 checked files still match. Spotify's prepared resources match
revision `0c8d18a12d5904b566935e2157a7a000e1c620cafb7703925a8d9f5a38a3e6be`.
The booted beta 1 and pinned recovery systems were retained. Automatic updates
remain off. Build and preparation work used two selected CPUs; the temporary
update-service CPU quota was restored after installation.

The new image is selected for the next restart, but this PC has not rebooted into
it. Running-system identity therefore remains beta 1 until restart. This is a
local build, not a newly published beta or a new full Setup/upgrade/rollback VM
qualification. Image manifest:
`sha256:cef9e996d8487ed7b706f320a5a6c494071be529e8fad29c55869522d67b8ada`.
The source snapshot, package checks, installation receipt and final verification
are retained under `target/local-install-20261203/`.

## Spotify follow-up — 3 December 2026

The artist photograph now continues behind the personal listening list and fades
into the page. It uses the native photograph, updates when the artist changes,
and scrolls with the content. The sticky playlist divider extends across the
same full-width strip as its background without widening the track column.

Sidebar restoration no longer clicks the first button, which can be the song's
More menu. It resolves the explicit close control and both native hide-control
layouts, without relying on translated labels. Intentional menu, Queue and panel
actions retain their existing behavior. The previous code fails the new
menu-before-close regression. The final source passes 56 behavior tests, 20
packaging tests and 36 renderer checks; actual Spotify navigation/menu checks
have no JavaScript errors, and divider pixels match across the pane.

These fixes were installed in the running userspace and the pending local image;
90 packaged/live file hashes match. The image manifest is
`sha256:2a90995c47ba6ebe55e2eaf8cc799885a65305cfcf3d532271e2da86ea836dda`,
and Spotify source revision is
`b400ac66fc80c60ab1fc013621f53d333b60cc71abee80b59f8aab7c6ecc4b17`.
The existing booted and pinned recovery systems and automatic updates off are
preserved. This replaces the earlier pending local image, has not been booted,
and does not change the published beta. The protected installation receipt is
under `/var/lib/monet/local-installs/338d101d7ac0c71d5c6a297dc25b43143b80b13659f9b69ec8aff52452125b06/`.

## Spotify artist alignment and About — 3 December 2026

Personal artist rankings now use Popular's column proportions and number-field
alignment. The rank becomes a play control on hover or keyboard focus; artwork,
titles, stream totals and durations line up with the native list. The volume
control expands with the window and remains compact when space is limited.
Artist biographies retain safe Spotify and website links with explicit color,
underlines and focus feedback. The artist photograph also fades through About,
including details that arrive after the initial render.

Validation passes 56 behavior tests, 20 packaging tests and 46 renderer checks.
Live Spotify checks at 2015, 1280 and 800 CSS pixels confirm matching stream-number
edges, aligned artwork/titles/durations, hover and keyboard controls, and no
player overlap or horizontal overflow. Volume controls measure 280, 205 and
90 pixels respectively. The live checks report no JavaScript errors.

These changes are installed in the running filesystem and selected local
0.9.9-1 image. All 90 installed file hashes match. Spotify reopened normally with
the new source revision, temporary debugging disabled, and playback still paused.
The running and pinned recovery systems and automatic updates off are preserved.
The new image has not been booted or published as another beta.

- Image manifest: `sha256:b405dd6d8bbbeee5e4f956bcc1180792a15844729e6ae8e786ee1bc1bc94de4c`.
- Spotify source: `05a4810ffa0e70e6f979232a9eacf25b54323464a7e5cf21308bb51c14761420`.
- Protected receipt: `/var/lib/monet/local-installs/2e2ca7038295e6529b2e9db59f20cd25de2f44d1db5e5984467d08c382068522/installation.json`.
- Verification and screenshots: `/var/home/jonte/.codex/visualizations/2026/12/02/01a23799-82b9-7443-a3c8-adb28a9bdf32/spotify-alignment-20261203/`.

## Spotify artist controls — 3 December 2026

Artist tabs now have individual button backgrounds over the photograph; the
full-width dark strip and divider are removed. The compact scrolling header
sizes both the native play button and its inner orange circle to 40 pixels,
keeps 12 pixels between the control and title, and contains its shadow. The
header remains 52 pixels tall so playlist column labels retain their alignment.

All 49 renderer checks pass. The previous stylesheet fails the new inner-circle
clipping regression. Live checks at 2015, 1280 and 800 CSS pixels pass after a
clean reload, including hover clearance, transparent tab-strip geometry and no
horizontal overflow. Dark and light screenshots are retained under
`/var/home/jonte/.codex/visualizations/2026/12/02/01a23799-82b9-7443-a3c8-adb28a9bdf32/spotify-bars-20261203/`.

The update is applied live and selected for the next restart; all 90 expected
installed file hashes match. Recovery systems and automatic updates off are
preserved. This local 0.9.9-1 image has not been booted or published as another beta.
Its manifest is
`sha256:fff3f0edf6aa12a717e608cc9197f4cde96e23bc1d280a1167fe3487bdaf3956`,
with Spotify source revision
`65721cc3ef50a990cd8fbad51eafda68dfd264eb3637fd41ec896cb491cea676`.
The protected receipt is under
`/var/lib/monet/local-installs/b7655ab94de4effd8357969d795e23a9151e94f1518086f8d6653367c27d1196/`.

The subsequent volume refinement shortens the wide-window control from 280 to
240 pixels, using `clamp(120px, 14vw, 240px)` and retaining the compact 90-pixel
size. Live checks at 2015, 1280 and 800 CSS pixels measure 240, 179 and 90 pixels,
with no overlap or horizontal overflow after a clean reload. This is applied
live and included in the selected local image, with all 90 installed hashes
matching. Manifest:
`sha256:08b4ad9ecf9a782b47086449d18a20cdb822153ab7e1bbcf9023c9fbf2d8d005`.
Spotify source:
`6fb9d6bbd55d7e45fe2a94f2af9790aebb6d023a62bdb9faa21122086a68fe9c`.
Receipt:
`/var/lib/monet/local-installs/9506c07784610f7110964694c1a3bc21b7ed38c622aff370a9da03249d32c94f/installation.json`.

The compact volume follow-up caps the entire control at 136 pixels, including
the 32-pixel mute button. Its visible slider is therefore 104 pixels rather than
208 on wide windows. Clean-reload checks at 2015, 1280 and 800 CSS pixels confirm
visible slider widths of 104, 80 and 58 pixels with no overlap or overflow.
The update is applied live and selected for restart, with all 90 installed
hashes matching. Manifest:
`sha256:aac217a0aa91d3778f295943e08aa06376c1678e4fb884a5c3d4aafec962a9b4`.
Spotify source:
`4eeaa571eae6e831035cd43c9f6a35c13269f69fd67ee68a0baa47ab2e5a0813`.
Receipt:
`/var/lib/monet/local-installs/9db34fd23a4abe6c2c923459263bf11f1ca7ea863070181e8ced0d14d7a58b4a/installation.json`.

## Spotify More background — 3 December 2026

The More tab now continues the same artist photograph behind its visible
sections. The fade follows content as sections finish loading and retains the
same bounded extent as Overview and About. All 52 renderer checks pass, and the
installed resources render correctly at 2015, 1280 and 800 CSS pixels.

The change is applied live and included in the pending local 0.9.9-1 image.
All 90 installed file hashes match. Spotify reopened normally with temporary
debugging disabled and the same song retained. Recovery systems and automatic
updates off are preserved; this image has not been rebooted into or published.
Manifest:
`sha256:af79cd140c3c8c15f2843ab7b9694f9184de467f350a74386e9c24e0ae9df8cb`.
Spotify source:
`312b47779de29b3930db4eca23e52137fc5b2299870d15bd0426aad045d80edb`.
Receipt:
`/var/lib/monet/local-installs/035f1e67f98ded879540030a1244032b4ba37ac3aec0d0573feb416dc5cf89fc/installation.json`.
Verification and screenshot:
`/var/home/jonte/.codex/visualizations/2026/12/02/01a23799-82b9-7443-a3c8-adb28a9bdf32/spotify-more-20261203/`.

## Spotify sidebar transitions and layout work — 3 December 2026

A hidden right sidebar now uses Spotify's native panel transition guard to
reject automatic Now Playing openings before they render. Explicit sidebar,
Queue and Connect actions retain their behavior. The guard follows a remounted
native state machine and releases its registration on unload. Clients without
the recognized guard contract retain the bounded compatibility fallback.
The supported client no longer needs delayed panel-close retries on switches.

Card discovery now inspects newly inserted subtrees instead of rescanning every
shelf after control and route updates. Removed cards still release their
observers, and panel sizes already restored no longer repeat the resizer scan.
In a 400-shelf test with 12 control replacements and a late shelf, whole-page
scans fell from 16 to 1 and card visits from 5,602 to 401. This measures card
scanning work, not an overall frame-rate improvement.

All 30 panel/control behavior tests and 52 renderer checks pass. The native
context-change regression reproduced 7 visible/narrowed frames with the old
code and zero with the guard. Manual sidebar, Queue, Connect, and artist/playlist
navigation pass at 2015, 1280 and 800 CSS pixels without uncaught script errors.
The scrolling console check reported only Spotify's native missing episode
transcript responses (HTTP 404), with no Monet or ResizeObserver errors.
Playback and queue were preserved throughout the UI transition tests.

The fixes are applied live and selected in the pending local 0.9.9-1 image.
All 90 installed hashes match. Spotify reopened normally with debugging disabled
and the same song still paused. Recovery systems and automatic updates off are
preserved. Build work used two CPUs; the temporary update-service quota was
restored. The image has not been rebooted into or published.
Manifest:
`sha256:74308bd2e62feb690753e76dd7890e3c357f977bae62aa4da43a1cf094f4c232`.
Spotify source:
`85ad1640d6c753ca18958e8febcb434a58cac7f066b074568090054a99c74fcc`.
Receipt:
`/var/lib/monet/local-installs/d1b6e4997f0645e686dff296c527fa03c72fedc5d8431caafda352cf12e02c2e/installation.json`.
Verification and screenshot:
`/var/home/jonte/.codex/visualizations/2026/12/02/01a23799-82b9-7443-a3c8-adb28a9bdf32/spotify-smooth-20261203/`.

## Spotify artist photograph cleanup — 3 December 2026

Artist backgrounds now use one continuous fade with an even tint. The previous
gradient darkened the title area and became transparent again below it, leaving
a horizontal band across every photograph. Photos with matching solid black
top and bottom margins are cropped within the page background; the original
image remains unchanged. Detailed dark scenes, asymmetric borders and failed
image reads retain their normal framing. Border analysis runs once per cached
photo, and stale image results cannot affect a different artist.

Five image-analysis tests and all 55 renderer checks pass. Live Spotify checks
cover The Marías and Bruno Mars across Overview, About and More at 2015, 1280
and 800 CSS pixels: all 18 states pass with no uncaught script errors. Dark and
light captures confirm the black margins and middle band are removed.

The fixes are applied live and selected in the pending local 0.9.9-1 image.
All 90 installed file hashes match. Spotify reopened normally with the updated
theme, debugging disabled and the same song still paused. Recovery systems and
automatic updates off are preserved. Build work used two CPUs and the temporary
update-service quota was restored. The image has not been booted or published.

- Image manifest: `sha256:68fee1b5e2b7dd51e1c682024e067df828fa7cba9bd2e11b75ecf0f4bccf4467`.
- Spotify source: `c5315ffcc80dbc96b5085cddf962080ed8560840249937ca92882be6d1959f94`.
- Protected receipt: `/var/lib/monet/local-installs/641296ad1b49bd42e41c3404d87d74c72ea35d8cfa124a79665acf7dcd281326/installation.json`.
- Verification and screenshots: `/var/home/jonte/.codex/visualizations/2026/12/02/01a23799-82b9-7443-a3c8-adb28a9bdf32/spotify-artwork-20261203/`.

## Rollback reliability

Settings waits for Go back to finish before offering a restart. A failed or
unconfirmed request keeps the saved-system card available and shows the actual
error, instead of briefly claiming that the earlier system will start. Duplicate
clicks are disabled while the request runs, and an older status reply cannot
overwrite a confirmed result.

The privileged helper reads the saved deployment identities before changing the
boot order and verifies the exact selected identity afterward. Repeating an
already queued request leaves it queued. Local OCI imports and deployments with
rpm-ostree customizations use rpm-ostree; ordinary image deployments keep bootc.
When a customized system has a pending update, the helper cancels that pending
update and rechecks the saved systems before selecting the rollback. Retained
systems stay available. Errors from either backend remain visible. Local OCI
archives also receive the local-build label in Settings.

The 2 December report concerned a recovered ChatGPT profile and an unsuccessful
rollback, not a confirmed failure of several applications. These changes do not
reset application profiles or change database permissions. Source and isolated
VM verification are recorded in `docs/TESTING.md`; they do not qualify a newly
packaged beta image by themselves.

## Desktop and media refinements

Embedded widget settings keep pending edits separate from background configuration
refreshes. A reload during the autosave delay no longer resets the edited control
or stops its save; unrelated refreshed settings are preserved. History requests
already flush pending edits before undo or restore. The native regression changes
another configuration key during a pointer edit and checks both saved values and
the displayed control, alongside the existing switch, restore and live editor checks.

The release registry now uses `ghcr.io/jonathanwenell/monet` and `monet-amd`
following the GitHub account rename. Installer defaults, release signing and
update checks use these exact repositories. Historical deployment identities
remain recognized, and an explicit beta installation maps the former namespace
to the corresponding current variant with signature enforcement retained.
Trust rules keep the same Monet signing key and require matching repository
identities; they do not accept arbitrary renamed repositories or unsigned images.

Zen's restored normal windows are matched using unique fingerprints of their
active-tab captions, with a bounded wait for captions and geometry to settle.
Plaintext captions are not persisted. Ambiguous or mixed private-window sessions
retain the browser's own restoration rather than guessing which frame belongs
to which window.

The native shutdown service keeps a pending power request when an application
blocks logout. Monet's cover stays visible and offers cancellation or an explicit
Restart/Shut down anyway action with an unsaved-work warning. The latter uses
normal logind authorization and shutdown, never a hard reset. Firmware restart
keeps its existing separate handling. Private native-service tests cover idle,
logout, cancellation, blocked restart/shutdown and denied authorization; a real
isolated Wayland compositor checks the cover when a confirmation window appears.

The password screen retains native authentication and recovery controls, with a
Monet clock/painting column and rounded password card on wide displays, and a
compact centered layout on smaller ones. Native rendering and authentication
retry fixtures cover both arrangements.

Spotify preserves panel visibility and widths across route changes and playback
context starts, without overriding deliberate Connect, queue or panel clicks.
Starting another playlist can reopen Now Playing without changing routes, so
the native play action also restores the saved panel preference. The bounded
restoration is cancelled by explicit panel input; pause, resume and automatic
track changes do not trigger it. Shuffled playlist context
starts receive fresh native session IDs; explicit track choices and resume are
unchanged. Duplicate-release matching uses normalized title and a conservative
duration tolerance after video-to-audio matching, retaining extended/live/remix
labels. Cached results are repaired without extending their freshness. The
search popup constrains its scroll host to its glass surface. Unit tests and the
installed Spotify renderer check navigation, layout and the native shuffle path.

Artist photography has a taller responsive cover. Most listened to by you keeps
the personal ranking and shows Spotify's total play count for each track, as in
Popular; unavailable counts remain explicitly unavailable. Older cached rankings
can acquire these counts without changing their order or freshness. Scrolling
reduces the header to a compact bar and removes empty header backgrounds.
Playlist column labels stay directly below that compact bar. Their opaque
background spans the pane while pinned, avoiding a cut-off strip beside the
track column without covering the artwork before scrolling.

Expanding lyrics closes the small popup and keeps the underlying page mounted.
The microphone, close button and Escape leave full lyrics at the same scroll
position, with expanded releases preserved. Full lyrics cannot open a second
popup. A later microphone click can reopen the small view with the saved reading
settings. Deliberate navigation dismisses full lyrics normally.

Quick Settings uses the shared per-app mixer without a master slider. Private
PipeWire tests verify grouped streams, independent application volume and an
unchanged master output. Separate closed/open notch clock preferences use the
existing time format, update at minute boundaries and resume after sleep.

## Notch page sections and previews

The shortcut chooser groups the complete catalog into Media, Writing, Capture,
Planning, Files, System, Desktop, Mouse and keyboard, and Display. Search works
across the chosen section. The secondary Layout chooser uses this same picker.
Pages offers 24 safe page choices and a section filter; drag ordering uses the
full list, while the arrows remain available in a filtered list.

An optional `pageOrder` preserves the full selection without changing legacy tab
indices. Existing configurations retain their original sections until edited;
new choices survive saved layouts and disabling/re-enabling the notch. Selecting
a hidden native page as a shortcut also restores it to the explicit page order.

Pages, Layout and Activity now lease a desktop edit mode on the selected notch.
There is no miniature or second renderer in these editors. Pages selects actual
live content and All pages shows the configured section order. Layout draws
corner grips on the real notch and previews slider values without saving every
frame. A bounded resize request commits through the normal settings helper on
release. The Wayland buffer stays stable during a corner drag so moving its native
origin cannot cancel the pointer grab. Companion editing shows the real companion
even when normally hidden between visits; appearance, side and greetings use the
existing controls and preferences.

The owner-checked D-Bus lease preserves the previous open state, route, history and
pin state. Done, leaving the editing pages, minimizing/hiding/closing Settings,
locking the session, losing either process or lease expiry ends edit mode. Opening
the editor does not steal keyboard focus. Changes explicitly made to settings are
saved, while temporary size drafts and forced companion visibility are discarded.

The native fixture passes at 100% and 200% scaling, exercising all 24 pages,
real compositor pointer drags, size persistence, section reordering, companion
appearance and idle visibility, prior pinned-page restoration, and
minimize/resume/lock cleanup. Settings and panel-editor regressions cover shortcut
selection, scrolling and size drafts; the desktop media-resize fixture guards
normal notch animations. Local testing does not replace packaged-image release
qualification.

## Notch settings interactions

Overview cards discard the button's checked argument before navigating. Page
grips use a live row preview and save once on release; Escape cancels. Drag focus
stays at the grabbed point so the scroll view cannot shift the drop target.
Layout's side icons open a shortcut chooser directly, including add and remove.
Adding a hidden page enables that page while preserving existing page order and
the other side's shortcuts. Choices use the same persistent panel configuration
as the desktop editor and survive disabling and re-enabling the notch.

Regression coverage includes real mouse/keyboard events in QQuickWidget and the
panel editor, private GPU-composited Wayland navigation without recreating the
window, shortcut persistence and backend validation. These source changes still
need the usual packaged-image qualification before the beta is published.

## Clipboard and all-feature notch shortcuts

Clipboard shows only text history, with compact cards that fit three copies in
one page and no repeated “Text” heading. Copied images remain in Recent Captures;
the Images and Videos filters keep their respective content separate. Filtering
does not delete clipboard entries or duplicate image storage.

The Layout shortcut chooser searches a shared catalog containing every Utilities
action, native notch pages, Recent Captures, lyrics and Up next. App launchers
open normal windows; inline tools open inside the notch. Browsing and hovering
never runs an action. Adding a hidden shortcut reveals only its dependencies,
preserves other visibility choices and notifies the already running notch.
Saved layouts and disabling/re-enabling the notch retain the selected shortcuts.

Isolated Qt tests cover mixed clipboard history, three-card geometry, image
retention, every catalog action, actual picker mouse/keyboard input, action
routing, cross-process visibility updates and persisted layouts.

## Notification placement and notch identity

Settings → Notifications begins with a visual position picker. **By the notch**
offers top-left, top-center and top-right positions; **By the taskbar** offers
bottom-left, bottom-center and bottom-right, or following the taskbar's
notification icon when it moves. Clicking the screen preview selects a position.
The saved native Plasma preference is read back before confirming the change;
existing `clock` and `topcenter` helper commands remain compatible aliases.
**Send test notification** sends a temporary native notification using the saved
position and popup duration. It respects Do Not Disturb, reports delivery errors,
and leaves notification preferences unchanged.

**Move freely…** opens a full-screen positioning preview. Drag the notification
or use arrow keys (Shift moves ten pixels), then choose **Use this position**.
Cancel/Escape leaves the saved placement alone. **Right of the notch** reads the
actual notch panel geometry and places the popup near the top edge beside it.
The native applet watches one atomic screen-relative coordinate, clamps popups
after screen/scale changes and stacks additional popups toward the screen's
interior. Selecting a standard position clears the custom override.
The compiled applet passed private Wayland checks for initial placement, stacking,
live movement, screen-edge clamping, standard-position reset and shell reload.
The local installation matched 108 runtime packages and retained the existing
dock preview. A live test appeared beside the notch, eight logical pixels below
the top edge. Evidence: `target/notification-placement/custom-native/` and
`custom-live.json`; Settings/backend tests cover dragging, keyboard movement,
cancel/save and preference validation.

A small app icon beside the closed notch identifies each new notification.
Clicking it opens that notification, including when the normal notch opening
preference is All sections. It briefly reveals an auto-hidden notch without
changing the panel geometry. The icon and notification text have separate
switches under Notch → Activity; enabling the icon does not enable message text.
The indicator follows the popup duration, per-app popup permissions and existing
lock-screen, inactive-session and Do Not Disturb gates. It does not replay old
notifications when the desktop becomes active again.

Checked on 1 December: native notification delivery/replacement, muted-app
history, badge activation and expiry, placement readback/failure handling,
keyboard operation, editor persistence, translations and panel layout regressions.
A private Wayland desktop verified the actual badge beside the notch, explicit
notification opening, hiding on lock, no replay on unlock and unchanged panel
geometry. Local Settings/notch/editor installation verified 753 planned files
and links, preserved the existing panel preferences, and reloaded Plasma without
new notch QML errors. Evidence is under `target/notification-placement/`.
These additions are a local development preview; earlier image qualification
does not qualify this newer notification change for publication.

The follow-up fixes a preview installation conflict: the editor had replaced the
Settings shortcut with a host containing older OS pages. Settings and editor
installation now share one complete Settings runtime and launcher, including the
legacy editor launcher URL. Both installation orders are tested. All seven saved
positions, keyboard selection, failed-save feedback and the visible picker layout
are checked in the actual Settings page.

## App permissions

Implemented first: Settings → Privacy → App access. It lists installed Flatpak
apps, shows their effective direct access and allows changing network access for
the current account. Ordinary desktop apps are explicitly outside these sandbox
controls. File, audio, device and desktop access are currently review-only.

A change requires the reviewed configuration to remain current, preserves other
overrides, and reads back the effective result before reporting success. The page
keeps the previous state during a pending operation or failed confirmation. It
explains that an app must be quit and reopened for new sandbox permissions to apply.

Verification on 29 November 2026:

- Six backend tests cover allow/revoke, stale state, removed apps, malformed
  input, failed writes, failed readback and distinct user/system/named installation
  reviews. Account overrides affect every installed copy of the same app; the
  page explains this when it finds multiple copies.
- The real Settings page passes keyboard operation, pending-state feedback,
  failure handling and narrow/wide layout checks. Leaving the page safely ignores
  a late response without touching the next page. The bounded app list keeps
  permission controls close by and supports search and keyboard navigation;
  an 80-app fixture verifies reaching and choosing the last app.
- `tests/fixtures/app-permissions-flatpak.py` creates a temporary Flatpak user
  installation, verifies network isolation in the actual running sandbox, restores
  network access, and checks that unrelated file and environment permissions stay
  intact. A second app build is installed over the first, and the denied network
  permission still isolates the updated app. No installed personal app is modified.

This beta's editable permission is network access. Folder grants and portal
permission editing are follow-up work, not advertised controls in this release.
Qualification must check actual system/user installations and persistence across
sign-in and OS updates. Permissions such as the sound-server socket must not be
presented as independent microphone and speaker switches when the backend grants
them together.

## Guided restore

Implemented in Settings → Backups. Choose a mounted backup drive, its Monet
Backup folder or a saved account. The account chooser prevents restoring an
entire collection of accounts as a nested Documents folder. Preview counts,
space, existing paths and sample filenames for personal files, the supported
desktop preferences, saved Monet layouts and the app inventory.

Restore runs in a separate account-local worker. It does not replace current
files: differing copies get a “restored” suffix, identical copies are skipped.
Each file is staged, flushed and published atomically; private file modes are
retained, special permission bits and the old owner are not. Symlinks, special
files, credentials, autostart entries and installed app code are excluded. A
small allowlist limits restored desktop preferences. Saved layouts are restored
for explicit application through Desktop layouts; existing preferences stay in
use. Future drive backups include a small Flatpak app inventory, not downloaded
app packages or credentials. Older backups may not contain that inventory.

Cancellation, interruption status, staging cleanup and retry are supported.
An encrypted drive is unlocked in Files before selection; the restore tool does
not introduce another archive format or collect its own passphrase. Missing or
unreadable backup media and changed source files produce errors. The space
preview is conservative because conflicts can require a second copy. Directory
metadata, extended ACLs and empty folders are not currently restored.

## VPN controls

Implemented in Settings → Internet. Saved NetworkManager VPN and WireGuard
profiles can be connected/disconnected with actual state readback. Imports use
libNM and the OpenVPN plugin to parse offline, normalize the profile and publish
it with autoconnect disabled, the importing account's permission and NetworkManager's
BLOCK_AUTOCONNECT flag. Importing cannot automatically switch the network route.
Credentials remain in the desktop's existing secret-agent flow, and parser errors
do not echo configuration lines that could contain keys. Advanced opens the
existing connection editor for provider-specific options.

## Printers and scanners

Implemented in Settings → Printers. Discover IPP printers, enter an IPP/IPPS URI,
create a driverless queue without replacing an existing queue, choose the default,
print a test page, view waiting jobs and cancel your own jobs. Discovery and device
commands have time limits. USB/legacy setup and administrator authentication
remain available through Advanced.

SANE discovery excludes webcam capture devices. A single page can be scanned to
an explicitly chosen PNG at 150 or 300 dpi. A background worker limits scans to
two minutes/256 MB, supports cancellation and publishes only successful output
without replacing an existing file. Scanner-specific mode, feeder, duplex and
multi-page PDF controls are not part of this first beta implementation.

## Verification for the local preview

- 552 relevant automated checks passed with no skips, including existing Settings,
  backup, app-access and preview-installation regressions. Local receipts and
  machine-readable results are in `target/controls0991/final-verification.json`.
- Native QML tests exercise the real Settings pages, keyboard activation, pending
  and failed operations, narrow/wide layouts and navigation during a pending
  response. Screenshots were visually checked.
- Real-file tests cover conflict-safe restore, private modes, credential/link
  exclusion, stale/missing sources, symlink destinations, low space, failed flush,
  cancellation, background worker serialization, interruption cleanup and retry.
- `tests/fixtures/settings-device-services.py` runs in a disposable rootless
  container with an isolated network namespace and system bus. It restores from
  UID 4242 into a fresh UID 1000 account, imports OpenVPN through the real plugin,
  establishes a real WireGuard handshake, disconnects/reconnects, sets up a
  driverless virtual IPP printer, receives the rendered test page, cancels a
  queued job and exercises the real SANE test backend. No host networking or
  personal files are changed by the fixture.
- Device failure/authentication, unavailable dependencies, stale state and
  unconfirmed success have focused backend tests. Physical printer/scanner
  compatibility, provider credential dialogs and hardware suspend/resume are
  outside this virtual qualification. The beta notes must retain that coverage
  limit; a private virtual device pass does not certify those paths or devices.

Local installation uses `tools/install-desktop-preview.py --settings --apply`.
It backs up changed files with a restore receipt, updates only Settings and its
user-scoped backend, and preserves other desktop/Spotify previews. The source
and image dependencies include the same controls for future packaged updates.
The 29 November installation verified all 101 planned files/links, confirmed
the installed helper's live restore/VPN/printer status calls, and opened the
installed Backups page without QML errors (first frame about 443 ms). This is a
local development preview, not a published beta or an OS-image upgrade.

### Additional hardening on 30 November

- Restore handles conflicting filenames already at the filesystem's byte limit,
  including Unicode and unusually long extensions. It preserves the current
  copy and finds the same restored copy on retry. A backup-folder alias cannot
  redirect selection into the current home.
- Scan limits are checked after the device exits as well as while it runs, so a
  fast backend cannot publish oversized output. PNG structure and checksums are
  verified before publication; incomplete output is removed. Cancellation also
  tolerates the scanner exiting just before its process group is stopped.
- The Printers page retrieves an active scan even if CUPS is offline. The scan
  remains cancellable and its status does not erase the printer-service error.

The new regressions reproduce failures against the previous source. The updated
backend passes 24 checks, the native Settings controls pass five, and all nine
isolated device-service checks pass. Detailed results are retained under
`target/hardening0991/`. Image qualification for an earlier commit remains evidence
for that commit only; these runtime changes need their own final package checks.

## Release gates

### Live status and recovery

VPN, printer and restore controls separate passive status reads from foreground
actions. Refreshes retain unchanged VPN/printer rows and their keyboard focus,
leave action feedback visible, and ignore replies superseded by a later action.
An older progress response cannot undo a successful cancellation. Failed helper
processes cannot confirm a change even if their output claims success.

The print queue checks for new jobs even when it was empty. Printer inventory and
scan status load independently, so slow or unavailable CUPS does not delay scan
cancellation. Unconfirmed initial inventories do not claim there are no printers
or jobs. Guided restore offers an explicit status retry after a service error.
Progress polling pauses while Settings is hidden, minimized or inactive and
refreshes on return; the background restore and scan workers continue running.

The native QML regressions cover these races, keyboard operation, status failures,
minimize/resume and late responses after navigation. This pass keeps its source,
local installation and qualification evidence in `target/live-controls0991/`.
Earlier qualification receipts continue to describe only their recorded commit.

### Packaged qualification

The development branch runs the complete general and required desktop suites,
Rust tests and lint, Linux packaging, native Windows checks and Windows packaging.
The desktop job also runs the real isolated NetworkManager/WireGuard, CUPS/IPP,
SANE and fresh-account restore fixture, and retains its JSON receipt. These device
checks run without the host's bus, home, network or devices.

Build both OS variants from the same immutable source snapshot. In a disposable
VM, start with the published 0.9.9 image, sign in, install the unpublished candidate,
reboot and verify its installed controls. Reboot again, then use Monet's own
rollback helper and verify the return to the exact 0.9.9 image digest. Keep Secure
Boot and SELinux enabled. A local OCI archive supplies the unpublished candidate;
the production beta tag and signing/publishing steps remain in the release workflow.

`tests/fixtures/release-preservation.py` adds repeatable state checks to that VM.
It requires root, an explicit opt-in, the qualification marker, virtualization and
the dedicated `beta` account. Seed it only on the old release with the test Flatpak
runtime installed and at least one real saved desktop layout. Check it after each
sign-in, update and rollback. It launches copies of a fixture app in both actual
user and system Flatpak installations, verifies denied network access and retained
file/environment permissions, and checks hashes, ownership and modes of personal
files, Spotify theme preferences and saved layouts. The live Plasma preservation
check additionally verifies panel/widget identities, notch preferences, pins and
the custom shortcut.

Run the opt-in `tests.test_update_schedule.NativeRetry` checks in that VM's user
manager to cover transient-service recovery, bounded retries, metered-network
changes and disabling automatic updates. No real update is launched by this fixture.
Disable the disposable VM's automatic update timer while testing an unpublished
OCI candidate, so a scheduled check cannot contend with the deliberate transaction.

Local build logs, source manifest and machine-readable qualification receipts are
kept in `target/release0991/`. A passing older commit does not qualify later runtime
changes. Publish through the beta workflow only after the source, package and VM
checks pass; do not move stable image tags. Physical-device and provider coverage
remains explicitly limited as described above.

### Local responsiveness follow-up (2026-12-03)

- Spotify sticky headers now observe layout boundaries instead of synchronously
  measuring heading rectangles on each scroll frame. The empty-toolbar rule uses
  an explicit state attribute rather than a document-wide relational selector.
  The full-width playlist strip and its divider are preserved.
- Native Task Manager can be moved by dragging unused sidebar, header, page,
  or table space. Native buttons, search fields, scrollbars, and occupied table
  and list rows retain their input; page-edit mode keeps its editing gestures.
- GPU acceleration and unrestricted Spotify CPU affinity were verified on the
  local Intel Iris Xe. CPU quotas apply to builds, not Spotify. Profiling still
  finds occasional long frames inside Spotify's native renderer; this change
  is not a claim that every source of stutter has been eliminated.
- Spotify appeared in the live Applications table with its memory accounted for
  after relaunch. The originally reported missing-row state was not reproduced.

Validation: 55 rendered Spotify layout checks, native Qt hit tests for blank
surfaces and controls, private-KWin window movement, and the existing Spotify
launcher and Task Manager column suites. `tests/fixtures/task-manager-drag.py`
accepts `--binary` and `--output` to exercise a rebuilt executable without
changing the host Task Manager profile.

### Spotify Home and About responsiveness (2026-12-03)

Home now prepares remaining shelves one at a time during idle opportunities,
using React transitions so urgent input can take priority. It retains prepared
content in memory instead of waiting for the scroll edge to mount every shelf.
The existing edge trigger and Show more button remain available for fast scrolling.
A changed filter cancels the previous feed's work; hidden windows wait until visible.

Artist Overview warms the bounded About cache. About keeps Monet's loading layout
visible until its details arrive, and shows the native artist card only after a
failed request. Retry hides the fallback immediately, and stale responses cannot
replace a different artist. Failed warm-ups are not cached as permanent failures.

These changes address content-loading hitches and the reproduced About flash.
Native renderer frame drops remain under investigation; local measurements do not
justify a general frame-rate or lag-free claim. Runtime CPU and GPU limits are not
introduced. Build processes remain limited to two CPU threads.

### Adaptive Spotify Home rendering (2026-12-03)

Home prepares shelves during idle time and pauses background preparation during
interaction. A shelf now owns visibility for its entire carousel, avoiding
separate hide/show and size calculations for every nested card. Full mode keeps
the complete feed prepared in memory; both modes defer rendering distant shelves
with measured placeholders. Reduced mode keeps one extra shelf prepared and skips
decorative fades and panel shadows. All
filters, the full feed, playback and manually requested media remain available.

The initial mode uses available core/memory hints (four or fewer cores or up to
4 GB reported memory selects reduced). Sustained interactive frame pressure can
also lower quality; recovery requires healthy interactive samples and a cooldown.
The monitor sleeps when idle, hidden or unfocused. It imposes no process resource
quota. Hardware hints are conservative and simulated weak-hardware tests do not
replace testing on an actual older laptop. Native renderer stalls still occur;
this is not a universal frame-rate guarantee.

### Compact notch playback (2026-12-04)

The closed notch now keeps Previous, Play/Pause and Next visible whenever a media
player is available, including when hover previews are disabled. Hovering these
controls does not expand the notch; clicking them controls the selected MPRIS
player without opening the large surface. Unsupported actions are disabled.
Compact controls replace the small waveform, and a narrow notch omits album art
while showing a timer so playback and timer buttons remain inside its face.
The compact Keep Awake status also reads the observer's current session state,
fixing an older binding error when a timed or automatic awake session is active.

The expanded notch uses a recognizable settings gear and a Settings label at
normal widths. Narrow layouts keep the gear, accessible name and tooltip.
Native Qt tests cover real isolated MPRIS commands, keyboard access, hover,
player exit, read-only media, compact/wide layouts, clocks, timer/companion
combinations and settings at 340, 464 and 640 pixels. Existing music, gesture,
auto-hide and panel tests also pass. Changed QML and JavaScript bytecode is rebuilt
with the matching Qt compiler for the local 0.9.9-1 image.

### Customizable compact notch — 4 December 2026

The Activity settings now let users choose playback buttons, song title, and
cover artwork alongside the existing clock, timer, levels, companion and awake
controls. The compact surface measures its contents and grows to fit; long song
titles ellipsize without displacing fixed controls. Timer and Keep Awake controls
remain usable alongside music. Home is the default opening destination, and an
active awake session no longer redirects opening to its detail page.

Keep Awake shortcuts on the small surface, rails, Home and Controls are direct
on/off actions with shared confirmed state and a pending-write guard. Explicitly
turning off also releases an automatic hold until its active conditions clear;
saved automatic rules remain intact. Timed-duration controls retain their existing
semantics. Native interaction, real isolated D-Bus service, automatic-rule,
configuration persistence, desktop restart, navigation and layout checks pass:
65 checks, no skips or failures. The local image keeps version 0.9.9-1.

The local image was then installed and applied to the running userspace. All
129 expected file hashes match. The actual compiled package passed isolated
playback, awake mouse/keyboard, Home opening and adaptive sizing checks. Plasma
and Notch Settings loaded the new bytecode without notch QML errors; the existing
indefinite awake hold and other preferences were preserved. This user's opening
preferences are Home with automatic activity navigation off. Running and pinned
recovery deployments remain available, and automatic updates remain off.

This is a local 0.9.9-1 build, staged for the next boot and active for these
userspace changes; it has not been reboot-qualified or publicly published.
Manifest: `sha256:0fb4e17626bede9671434ced33dc8234677c7c0ac028aa2bfe04c8372a3c7590`.
Evidence is saved in `notch-custom-20261204` under the session's visualization
workspace, including the source manifest, installed hashes, tests and receipts.

### Compact notch pointer correction — 4 December 2026

The standalone notch now asks Plasma to include its theme-margin area in the
applet's bounds. The coffee button uses a separate tooltip window below the
button; the previous tooltip could be confined to the small panel and cover its
controls. New integration checks drive a real Wayland pointer through the
actual Plasma panel, covering the top, center and bottom of every media/awake
button, repeated clicks after long hovers, fractional scaling and taller panels.
The previous package fails the repeated awake interaction; the corrected
package must pass these checks before installation.

### Compact notch over windows — 4 December 2026

Growing the content-sized notch could leave Plasma's native input region at its
old width, allowing clicks to reach the application behind it. The standalone
panel now refreshes that region after layout changes, without changing its
background, stacking mode or saved preferences. Incoming track titles wait until
the pointer leaves before resizing the notch. Compact controls have 32-pixel
targets; their press animation affects the artwork rather than the hit area.

The native regression covers a maximized application and Monet hover title bars
behind the notch, track metadata changes, immediate clicks after growth, screen
edge clicks, long tooltip hovers and fractional scaling. It checks both the
intended media/awake action and that the background app receives no notch clicks.

Pressing the compact notch no longer shrinks its outline. Opening preserves the
compact panel's width and starts the reveal from its currently painted size;
compact controls remain visible until the popup covers them. The native test
holds the press and samples the opening geometry to catch a premature collapse
or a reversal in the animation.

### Window controls over overlapping apps — 4 December 2026

Pointing at an exposed top edge now reveals that window's controls even when
another ordinary app covers part of their position. Hovering keeps the current
focus; minimize, maximize and close operate on the indicated window. Panels,
menus, modal dialogs and fullscreen surfaces retain priority. Private Wayland
and XWayland checks exercise each control over a covering window, alongside
dragging, restoring, snapping and first-click behavior.

### Spotify play controls and artist photography — 4 December 2026

Playlist, album and artist play buttons retain their circular bounds on hover,
focus and press, including the compact scrolling header. Colour provides hover
and press feedback without enlarging the button into its toolbar's clip area.

Albums, Singles & EPs and All releases now share the artist photography treatment.
Gallery photos are assigned consistently across sections using their actual
image dimensions, with portraits preferred for About and wider frames for release
pages. Smaller photos blend into the side of the page without aggressive scaling
or cropping; large suitable images can fill the background. Image analysis is
cached and limited to two concurrent decodes per artist, with no scroll work.
Direct release links and navigation between artists discard stale photo results.

About uses a full-width artist photograph rather than the smaller side treatment.
When an alternate gallery image is too small or narrow, it reuses the larger
native artist cover, retaining the continuous fade behind the biography.
