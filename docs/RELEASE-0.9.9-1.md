# Monet 0.9.9-1 beta development

This branch follows the 0.9.9 release source. New changes need their own beta
image and qualification; existing beta receipts apply only to their recorded
source. The stable update channel remains separate.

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
