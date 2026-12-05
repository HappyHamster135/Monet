# Monet 0.9.9-2 beta preparation

Development record, 5 December 2026. Base: `536c9b2d`, the current main branch
when this work began. Branch: `codex/0.9.9-2-beta`. This is an initial source
implementation, not a published beta or a qualification report for a new image.

## Project map and scope

Monet combines a Bazzite/bootc image, a Plasma desktop, QML Settings and widgets,
Python account/system helpers, native Qt extensions and Rust boot/game tools.
`linux/install.sh` installs desktop defaults into the image; `image/Containerfile`
and `image/setup` produce the OS and installer. `tools/test.py` runs each module
in its own process with a disposable home and private session bus.

| Requested area | Current source work | Remaining qualification or implementation |
| --- | --- | --- |
| Consistent updates | Candidate staging, required installer/VM jobs, signature preflight for both variants, complete-download gates | End-to-end workflow and signed image installation; interrupted registry publication recovery |
| First boot | Steam startup default disabled; explicit personal startup choices preserved; required app and lock evidence | Fresh-account install, apps/Files/Settings and lock/unlock on the candidate image |
| Smoothness and laptops | Opt-in Spotify frame/input timing report; existing adaptive effects retained | Matched laptop traces; native notch/window-switch timing; sleep, wireless, displays and battery matrix below |
| App permissions | Folder grants with read-only/read-write/removal; combined audio access; confirmation and accessible labels | Named/system installations, sign-in and OS-update persistence; portal-specific permission controls |
| Restore apps | Validated app selection, configured-source resolution, persistent per-app progress, cancellation and retry; real Flatpak fixture | Candidate-image recovery, system-source authentication, unavailable sources and slow/offline networks |
| Utilities and accessibility | Multipage feeder PDFs, device-reported source/duplex controls, bounded atomic output; keyboard, named controls and large-text checks | Flatbed add-page/reorder workflow; physical feeder/duplex hardware and broader assistive-technology qualification |
| Desktop consistency | Downloads bookmark repair, Details defaults, explicit startup states, window-based app coverage and CSD/Bambu title-bar rules; native Wayland, installed-preview and actual Bambu AppImage checks | Candidate-image session; additional Bambu packaging and hardware variants |

## Files, Task Manager and window controls

The reported Downloads problem was reproduced in the account's configuration:
XDG correctly selected `~/Downloads`, but KDE's built-in Downloads bookmark still
pointed to Desktop. The repair updates only that system bookmark's location,
preserving custom bookmarks, translated names, IDs, hidden state and other
metadata. It follows later Settings changes, runs at sign-in and on Places/user
directory changes, and retries a concurrent KDE save. Malformed files are left
unchanged. No personal files are moved.

New Files profiles get a native Details view with Name, Size, Type and Modified
columns, folders first, flat rows and breadcrumb navigation. Existing chosen
views survive ordinary login. `monet-files details-layout` explicitly applies the
preset to an existing profile. The reported account's bookmark and view were
repaired with backups under `~/.local/state/monet/files-navigation/`; reopen Files
to pick up the view preferences. Task Manager, title controls and Settings have
also been installed as account-local previews, described below.

Startup now separates editable apps from managed desktop components, shows
enabled/disabled/unavailable counts and filters, and places a visible status
beside each compact row. Application icons appear beside the names in both the
startup list and Add an app picker, with a generic fallback for missing icons.
The icon update is installed locally; the existing native interaction check and
the actual Task Manager's wide/narrow layouts pass (`target/0992-startup-icons*`).
An app's additional startup condition cannot hide a
disabled status. Adding/toggling retains the existing revision checks and user
override behavior. Session restoration remains separate from XDG autostart.
`NoDisplay=true` only hides an app from menus; an ordinary background app remains
editable in Startup. Identified desktop infrastructure and early session phases
stay protected. A minimal `Hidden=true` suppression entry is skipped without a
false unreadable-entry warning or a fallback to the enabled system copy. Complete
disabled app entries remain visible and can be re-enabled.

Startup protection identifies Monet's session and preview components explicitly.
Ordinary `monet-*` launchers, including the `monet-local-*` shortcuts created by
Add an app/AppImage installation and programs installed through Run in Monet,
remain available to add, enable and disable. Previously the broad prefix rule
mistook those personal applications for protected desktop infrastructure. The
regression check creates a real native shortcut, adds it to Startup and toggles
it without executing the application; its icon and command are retained.

Applications supplements KDE's cgroup resource table with compositor window
records for apps without their own row. This covers terminal-launched programs
and AppImages, including minimized windows, without inventing independent CPU or
memory figures. Existing accounting remains authoritative. Additional windows
support search, Switch to and graceful Close, using stable window identities
instead of saved row positions or PIDs. A late native app row removes the
supplemental duplicate. An unrelated child app's title no longer labels its
parent terminal. App/window titles render as plain text.
Unrelated apps with the same display name, and instances outside a represented
process group, remain visible. Matching names alone cannot hide a window.
The System and Other process rows now inherit the labels' KDE theme background;
this fixes dark backgrounds with unreadable dark text in the light palette.

Monet Titles now rejects client-side/undecorated windows explicitly. Bambu
Studio's mainframe supplies its own controls even with a server-side frame, so
that window is excluded; settings/transient dialogs retain Monet's controls.
The distinction follows Bambu's
[mainframe and settings-dialog implementation](https://github.com/bambulab/BambuStudio/blob/master/src/slic3r/GUI/MainFrame.cpp).
The official [Bambu Studio 2.9.2.62 Ubuntu 24 AppImage](https://github.com/bambulab/BambuStudio/releases/tag/v02.09.02.62)
was downloaded and checked against its release SHA-256, then run in a disposable
KWin Wayland/XWayland session with the candidate title script and actual Task
Manager. Fourteen checks passed: no duplicate bar while floating or maximized;
Bambu's maximize, minimize and close buttons; Monet controls on Preferences and
the file picker; closing either dialog while preserving the main window; and
Task Manager listing, retaining and restoring the minimized Bambu window.
Evidence, actions, screenshots and source hashes are in
`target/beta0992/bambu-controls/result.json` and adjacent files. Optional usage
reporting and the network plug-in were disabled; no account or printer was used.

Bambu's own restore-from-maximized button did not restore the window in this
build. The same behavior reproduced after unloading Monet Titles and changing
to stock Breeze decorations; KWin's Restore button did work. This is a known
limitation of the tested application/session, not a passing restore-button
check. Flatpak packaging, printing and the final candidate-image session are
separate qualification scopes.

Native verification includes one physical sidebar click in disposable Dolphin,
actual checked Details/column actions, and screenshots. Task Manager fixtures
exercise missing/late rows, minimized windows, filtering, keyboard activation,
reordered/closed windows and unchanged resource totals. Startup renders at wide
and narrow widths and tests disabled conditions, missing apps and protected
components. Host `QT_STYLE_OVERRIDE` is excluded from private test sessions so
the host's widget-style choice cannot break isolated QML fixtures.
Private fixtures also isolate `TMPDIR`: native single-instance Qt applications
use temporary sockets independently of their D-Bus and runtime directories.
The harness checks that two sessions with the same Qt server name cannot connect.

`tests/fixtures/task-manager-wayland.py` runs actual Qt clients and a private KWin
compositor. It verifies separate stable window identities, another desktop and
output, minimizing/restoring, late/removed resource rows, search, closing one of
two sibling windows, and rejecting a closed window's stale ID. Real KWin objects
also exercise ordinary frames, client-side frames and Bambu-like main/dialog
identities. Resource rows are injected for that fixture; it is not an actual
Bambu Studio run or a complete systemd application-accounting qualification.

## Installed local preview — 5 December

The account now has the Task Manager, title-control and Settings previews.
Settings includes the folder-permission controls, app-reinstall restore flow and
multipage scanning controls. The installer preserves system helper dependencies,
supplies the matching Downloads module, resolves QML helper paths and removes
stale adjacent QML bytecode. Native binaries remain the installed versions.

`target/0992-local-preview-verified.json` records 219 verified source files or
resource/helper links and six rollback receipts. The startup helper reads all
24 current entries without unreadable-entry warnings. The already-enabled title
script was reloaded under its normal identity using a fresh source URL. Reopen
Task Manager and Settings from the application menu to load their previews;
already-open windows retain their original code.

The actual installed Task Manager binary and preview Settings launcher passed
in private native Wayland sessions with Monet's light and dark palettes. Checks
include Applications discovery, the actual Switch to/Close buttons, preserving
a sibling window, hidden-menu/disabled Startup entries, and the Privacy, Backups
and Printers pages. Screenshots and results are in
`target/0992-beta-installed-final-light/` and `target/0992-beta-installed-final-dark/`.
These sessions have isolated homes, buses and temporary sockets. Hardware-backed
restore/printing operations were not performed against the account.

Backups are under `~/.local/state/monet/desktop-preview/`. To undo this batch, use
`tools/install-desktop-preview.py --restore RECEIPT` for its recorded receipts in
reverse order; later personal edits are preserved. Reopening apps/signing in
again loads the restored code. The earlier Files preference/bookmark backup is
separate under `~/.local/state/monet/files-navigation/`.

This is a local UI preview, not a new bootable OS image. The installed OS version,
selected next-boot image and retained recovery deployments are unchanged. The
full candidate build, installer/update roundtrip and beta publication remain.

### Dropdown-control reload repair

The earlier title-preview reload registered the script but did not start its
controls. KWin assigns script IDs from the current script count, so unloading
and reloading a script can reuse another script's numeric D-Bus path. Calling
that path's `run()` can succeed without starting the replacement. See the
[KWin scripting implementation](https://github.com/KDE/kwin/blob/master/src/scripting/scripting.cpp).
The earlier registration-only receipt was insufficient evidence of working
dropdown controls.

`tools/install-desktop-preview.py --reload-titles` now waits for removal and
starts the replacement through the scripting manager. It preserves an inactive
title script and existing preferences. This repair has been applied to the
running account without restarting or repositioning Task Manager.

`tests/fixtures/task-manager-titles-wayland.py` reproduces the reload conditions
in a private native Wayland session and checks actual Task Manager hover,
minimize, maximize, restore and close controls. All passed, along with 25 preview
installer checks. Evidence is in `target/0992-task-manager-title-final/`,
`target/0992-title-reload-tests.json` and `target/0992-title-reload-local.json`.
Button clicks were confined to the private session.

### Follow-up consistency audit

The same numeric-script-path problem was present in the production checkpoint,
memory-management window observer, app-based Keep awake rules and favorites-wheel
placement. A private native KWin session reproduced a checkpoint timeout, a
missing window list, an undetected selected app and incorrect wheel placement.
All four helpers now start through the scripting manager. The VM focus observer
and Files timing observer use the same corrected entry point. Existing reply
deadlines and cleanup remain in place; loading a script is not treated as proof
that it executed.

`tests/fixtures/kwin-script-reuse.py` keeps a later script alive while removing an
earlier one, then exercises three consecutive checkpoint, window-observation and
wheel-placement operations. Wheel positions are checked through the compositor;
Wayland does not return global positions to `QWidget`. The Keep awake native
fixture now uses the same ID-reuse setup before checking an already-open app,
minimized windows, closing and reopening. Both fixtures pass with software
rendering and are included in the regular test modules.

Dropdown controls now reevaluate a stationary pointer when hover controls are
reenabled or the virtual desktop changes. The script no longer listens for the
nonexistent `stackingOrderChanged` signal; KWin's actual window lifecycle and
activation signals remain responsible for window changes. The
[Workspace API](https://github.com/KDE/kwin/blob/master/src/scripting/workspace_wrapper.h)
exposes `stackingOrder` without a notification signal. Native Task Manager checks
cover preference toggling and returning from another desktop without moving the
pointer, followed by minimize, maximize, restore and close.

Privacy previously accepted an `ok` response even if the helper exited with an
error. It now requires both successful execution and a successful response for
inventory, review and permission edits. Failed network, audio and folder edits
retain the last confirmed state and offer Refresh. Missing or invalid inventory
arrays leave the page recoverable instead of breaking the list or claiming that
no apps are installed. The native QML regressions reproduce the old false
confirmation and verify the repaired failure/retry paths.

The updated dropdown and Privacy page are installed in the account preview;
219 planned files and resource links match. Dropdown changes are active now;
reopen Settings to load its new page. Checkpoint, memory, Keep awake and wheel
helper fixes are source changes for the next image, not claims that the running
system helpers were replaced. Rollback receipts for this installation are in
`target/0992-audit-installed-files.json`.

Verification for this pass:

- `target/0992-audit-verified.json`: 364 distinct Python checks across 23 modules,
  with no failures or skips. This combines the latest passing result per module;
  the initial host pass skipped the Files accessibility fixture, which then
  passed in the existing desktop-test container.
- `target/0992-spotify-audit.log`: all 84 Spotify JavaScript checks passed.
- `target/0992-title-edge-native/` and `target/0992-applications-audit/`: real
  Task Manager controls, window discovery, other desktops/outputs, sibling-window
  safety, stale identities and Bambu-like main/dialog eligibility. This still
  uses a Bambu identity fixture, not the actual Bambu application.
- `target/0992-audit-installed/`: actual installed preview launchers open Task
  Manager and Settings in a private desktop. Applications Switch to/Close,
  sibling preservation, Startup entries and Privacy/Backups/Printers entry
  points pass. Startup, Privacy and dropdown screenshots were visually inspected.
- `target/0992-script-reuse-before/`, `target/0992-script-reuse-after/` and
  `target/0992-awake-reuse-before.log`: failure reproductions and repaired native
  behavior; the final software-rendered fixture passes in
  `target/0992-resume-final.json` and the Keep awake result is in
  `target/0992-script-helper-regressions.json`.
- `target/0992-permissions-audit-native.log` and
  `target/0992-restore-audit-native.log`: real Flatpak network isolation across an
  app update, folder read-only/write/revoke, and partial app restoration followed
  by persisted retry and launching both restored apps. Installations are disposable.
- The three actual SANE worker checks pass in the combined report: completed
  multipage PDF, short feeder with no partial output, and cancellation cleanup.

These are component and private-session checks. The new signed candidate image,
full installer/update/rollback tour, actual Bambu package, physical scanner and
laptop power/reconnection/display matrix remain unqualified.

## Release consistency

`tools/push-image.sh` uploads ordinary builds to a unique
`candidate-RUN_ID-RUN_ATTEMPT` tag and records their digest. An existing candidate
is never replaced. Numbered beta tags remain immutable staging references;
the beta update channel only moves after the complete prerelease is published.
Reusing a tested beta initially records its digest without advancing any tag.

Both installer jobs now run for weekly rebuilds too. Missing bootc settings,
failed Setup builds, failed Secure Boot recovery and incomplete desktop tours
are blocking failures. Diagnostic screenshots remain available on failure.
Both stable and beta release jobs require nonempty Setup ISO, fallback installer
ISO, USB maker, Linux package and Windows package before publication.
Downloads and checksums are uploaded into a draft first. A failed or incomplete
upload leaves the draft unpublished; a retry may replace only draft assets for
the exact same source commit. Published assets are not overwritten. The helper
uses the documented [release list](https://cli.github.com/manual/gh_release_list),
[release view](https://cli.github.com/manual/gh_release_view) and
[draft publication](https://cli.github.com/manual/gh_release_edit) interfaces.

`tools/release-images.py` preflights both targets and verifies both signatures
before changing either target. Version tags cannot overwrite a different digest.
The complete public release, including downloads, must exist before `latest`
moves. A newer published release prevents an older candidate from taking over.
Stable, beta, weekly and locally qualified publication jobs share a concurrency
group. Reusable image workflows defer publication to their caller, including
when the caller was manually triggered.

The export-based qualified workflow now stages by default. Its explicit
promotion path also requires the complete public release before and after
signature verification. A plain beta promotion no longer moves `latest`.

Registry updates across two repositories are not atomic. A network failure
after the first copy can leave one channel ahead of the other, but both sources
have already passed qualification. Retrying the same final publication operation
repairs the second tag without replacing version tags. This limitation is not
represented as an all-or-nothing transaction.

Before enabling delivery, run a new beta workflow against the exact candidate
source. Retain the staged digests, download checksums, VM screenshots and
`desktop-tour.json`. Exercise second-image failure, installer failure and tour
failure, confirming that neither update channel advances. Then complete a run,
install its pinned digest and verify the updater offers that same release.

## First boot and evidence

The image installs a disabled system Steam startup entry before desktop autostart
generation and removes the base image's skeleton startup entry. This avoids
Steam's first-launch updater taking focus during a new account's first session.
The normal Steam launcher remains available. A personal startup entry has XDG
precedence; Startup apps can still enable it explicitly. Delaying Steam or passing
`-silent` alone does not reliably suppress its first-launch updater.

The VM tour verifies Terminal, application-menu search, Files and Settings by
window identity. Lock/unlock now requires fresh `GetActive` state transitions
from the session's screen-lock service. An old reading, a failed read or a similar
looking screenshot cannot qualify an unlock. The observer remains a read-only,
VM-only firmware-injected diagnostic. Exit 10 means the desktop tour failed or
was incomplete; the install workflow retains its diagnostic artifacts and stops.

Fresh-account checks must include offline/slow app downloads, default Steam
startup off, explicit startup on, the first manual Steam launch, app-menu typing,
Files and Settings keyboard navigation, lock/wake/unlock and a subsequent login.

## Permission controls

`monet_runtime/app_permissions.py` extends the existing reviewed-token and
readback model. Each operation changes only the chosen user override, affecting
all installed copies of the app for this account. Stale reviews, failed writes
and unconfirmed readback do not report success. The page retains confirmed state
until a response arrives and tells the person to restart the app.

Folder selection initially grants read-only access. Existing individual grants
can be made read-only, writable or removed. Symbolic grants such as `home` are
editable only if already in the reviewed configuration. The UI explains that
other grants and file-picker portals can still provide access. It does not
represent removal of one grant as a universal folder block. Sound-server access
is one combined playback/microphone switch.

These distinctions follow Flatpak's
[sandbox permissions](https://docs.flatpak.org/en/latest/sandbox-permissions.html)
and [override semantics](https://docs.flatpak.org/en/latest/flatpak-command-reference.html#flatpak-override).
Portal grants, independent microphone control and native-app sandboxing are not
implemented by these changes.

## Smoothness measurements

Spotify already selects lighter effects on constrained hardware and can reduce
effects after sustained interactive frame pressure. Strong/unknown hardware
starts with full effects and can recover quality after sustained healthy input.
The new `window.MonetPerformance.measure` API adds bounded, opt-in measurement;
it creates no recording timer or observer until explicitly invoked.

From the prepared Spotify client's DevTools, start a recording with a brief delay
to return focus to the app. Use the actual display refresh rate:

```js
setTimeout(async () => {
    window.monetMeasurement = await MonetPerformance.measure("Home scrolling", {
        durationMs: 15000,
        refreshHz: 60
    });
}, 3000);
```

After the run, use DevTools' `copy(JSON.stringify(window.monetMeasurement, null, 2))`
to save the report. Record the source/image digest, laptop CPU/GPU/RAM, driver,
display refresh/scaling, power source/profile and scenario beside it. Repeat Home
scrolling, artist navigation and lyrics interactions with the same content and
cache state. Alternate old/new builds across at least five samples per scenario;
keep raw reports and compare p50/p95/p99, long-frame counts and mode transitions.

The report measures renderer animation-frame intervals, not compositor-presented
frames. Event Timing, when supported, reports discrete events at its 16ms minimum
duration threshold; it does not measure continuous wheel/scroll latency. Missing
input observations are null, not zero. Losing focus, hiding the app or exceeding
the timer deadline marks the run interrupted. Do not mix those runs with complete
ones or infer a laptop performance improvement from the synthetic tests.

Native notch expansion and window switching need a separate presentation/input
trace or high-speed input-to-display recording. Include integrated graphics,
lower-memory hardware and stronger hardware, on AC and battery. Keep refresh
rate, scaling, workload and power profile fixed for each comparison. Prefer
scenario-specific measured reductions in expensive effects over blanket CPU caps.

| Laptop qualification | Evidence to retain |
| --- | --- |
| Sleep/wake, repeated cycles | Wake success, time to usable input, journal and resumed app state |
| Wi-Fi and Bluetooth | Reconnection time, access-point/device identity, playback and input recovery |
| External displays and mixed scaling | Dock/hotplug, lid changes, scale/refresh combinations, window placement and screenshots |
| Battery | Energy decrease over a fixed workload/time, brightness, radios, refresh rate, thermal state and power profile; real discharge rather than time-remaining estimates |
| Accessibility | Keyboard-only traversal, named controls and focus visibility, screen-reader announcements, large text, narrow windows and contrast in each appearance mode |

## App reinstallation from backups

New backups atomically save a format-2 inventory with app ID, name, installation,
origin, branch and architecture. Guided restore validates the inventory separately
from personal files; an invalid, changed or oversized app list does not block file
recovery. Limits are 1 MiB and 500 entries, with duplicates removed and malformed
entries reported. App selection starts empty and the UI presents 20 entries at a
time, with an explicit Show more control.

`monet_runtime/app_restore.py` resolves sources from current local Flatpak
configuration. It displays the selected source URL, branch, architecture and
installation scope before installation. It preserves the saved scope when that
source exists there, otherwise uses another configured copy of the same source.
A format-1 inventory explicitly offers Flathub stable for the current architecture;
it does not claim that this recreates the original source/version. Unknown sources,
unsupported architectures and already-installed IDs are not selectable. No source
URLs, executables, account tokens or permission overrides are imported from backup.

The account-local restore worker serializes app and file jobs. It rechecks each
source before installation, uses Flatpak transactions for apps and required
runtimes, and reuses system runtimes where available. New repository requests are
rejected; dependencies may use existing configured sources. An app's existing
installation is kept even if it appeared after preview or a prior commit lost its
receipt. Progress, individual failures and job identity persist outside Settings.
Cancellation leaves completed apps installed. Retry submits only unfinished apps
and rejects an outdated job identity, including a race with another Settings
process. Changed sources require a new review. Installation has a 30-minute bound
per app and remains cancellable during resolution/download.

The transaction and dependency behavior uses the documented
[libflatpak APIs](https://docs.flatpak.org/en/latest/libflatpak-api-reference.html).
No app availability is claimed by the local preview: the remote may be offline,
filtered, require authentication, or no longer carry that branch. Those cases are
reported per app. Automatic addition of missing sources, source remapping and
restoring login sessions remain outside this flow.

The real Flatpak fixture builds a local repository and uses a disposable account.
One app installs while a second ref is missing. A new process then reads the saved
job, retries only that app after it becomes available, and successfully launches
both apps. Unit/native tests also cover old inventories, malformed entries,
changed sources, cancellation, interruption after commit, stale retries and
keyboard-operated selection. Candidate-image recovery, system-source authorization
and slow/offline remote behavior still need qualification.

## Document scanning and accessibility

`monet_runtime/scan_document.py` adds PDF output and explicit feeder batches of
1–50 pages. The original single-page PNG path remains available. Read scanner
options obtains source values from the device; selecting a source rechecks whether
a separate duplex switch is active. Duplex sources can also be chosen directly.
Unreported options are not invented. Source selection precedes setting resolution,
and the worker rechecks the selected source before acquiring pages. This uses
[SANE's documented scanimage source and batch options](https://sane-project.gitlab.io/website/man/scanimage.1.html).

Users choose the page count, counting both sides for duplex scanning. Pages remain
in the order delivered by the backend. A short feed, jam, invalid PNG, cancellation
or size/time failure publishes no document. The UI explains that the paper must be
reloaded for another attempt. This pass does not implement automatic end-of-feeder
acceptance, partial-document acceptance, flatbed add-page sessions or page
preview/reordering; those remain the next scanning workflow work.

Pages are acquired in a private job directory. Both PNG and PDF paths validate chunk checksums and decode pixel data before
publication. Each page is limited to 256 MiB and 30 million decoded pixels; documents are limited to 2 GiB and acquisition to at
most 30 minutes. Qt writes the PDF one decoded page at a time, retaining physical
page dimensions from the selected resolution and portrait/landscape orientation.
The finished output is flushed and linked atomically into the chosen directory
without replacing existing files. Cancellation stops the scanner process group;
interruption cleanup is restricted to Monet's staging files and private job pages.

Tests exercise an actual detached worker with SANE's test backend: a three-page
PDF, an eleven-page request against a ten-page feeder, and cancellation. The PDF
is parsed and all three pages are rendered with Poppler and inspected. Separate
fixtures verify mixed page orientation, dimensions, color/page order, corrupt
images, fast-output limits, source validation, destination replacement and failed
flushes. Test-container dependencies now explicitly include Poppler utilities.
Physical flatbed/feeder/duplex devices still need paper-size, ordering, unplugging,
empty-tray, jam, repeated-scan and mixed-device qualification.

The restore and scan pages announce job state changes without announcing every
progress update. App selection, retry, source choices and page counts remain
keyboard operable; accessible names/check states and 150% text are checked in the
native QML runtime. A full desktop screen-reader session, large-text review across
all pages and the light/dark contrast matrix remain release qualification work.

## Source verification

Local receipts are under `target/0992-*` (ignored build artifacts): release and
installer regressions, native Settings/accessibility/update regressions, Spotify
Node regressions and the disposable Flatpak sandbox fixture. The native Privacy
page was rendered and inspected. No new signed OS image, full installation tour,
physical battery run or multi-laptop comparison is claimed here.

- Desktop consistency: `0992-desktop-verified.json` merges the latest passing
  receipts for 165 distinct focused checks. `0992-desktop-final.json`
  contains 106 desktop/profile checks; `0992-applications-final.json` reruns the
  35 application checks after the last search/title refinements. `0992-files-final.json`
  contains 13 Files checks, including actual Dolphin navigation; the 46 title-bar
  checks passed in `0992-desktop-consistency.json` before the test-harness fixes.
  `0992-files-navigation/result.json` and `0992-desktop/*.png` retain native
  navigation and UI evidence. The final focused sets have no failures or skips.

- Local-preview follow-up: `0992-local-followup-tests.json` combines 80 distinct
  passing checks: 14 Startup backend, 36 app identity/accounting/action, 23 preview
  installer/rollback and seven test-harness checks. It uses the final receipts
  for each module. `0992-task-manager-wayland-verified/result.json` retains the
  native compositor checks; the installed native sessions are listed above.

- `0992-publication-verified.json`: 79 release, installer-publication, Steam
  startup and VM-tour checks; no failures or skips.
- `0992-integration.json`: 190 Settings, accessibility, restore/scanner, Spotify
  integration and update checks; no failures or skips.
- `0992-final-refinements.json`: 17 startup, lock-evidence and native permission
  UI checks after the final control refinements; no failures or skips.
- `0992-spotify.log`: 84 Node tests, including the measurement collector; all pass.
  The separate live-client DevTools scripts were not qualified in this pass.
- `0992-flatpak.log`: real network isolation, persistence across an app update,
  read-only folder access, writable access and revocation in a disposable user
  installation, preserving unrelated permissions.
- `0992-recovery-verification.json`: 165 recovery, scanning, backup, native Settings
  navigation, accessibility and polling checks; no failures or skips.
- `0992-large-text.json`: focused rerun with actual rendered text enlarged to 150%,
  including accessible names/check states and narrow-window captures. This checks
  control layout, not a physical screen-reader or OS text-size-setting session.
- `0992-scan-validation.json`: 38 checks after the final PNG pixel-decoding fix,
  including the real SANE worker and the original single-page PNG path.
- `0992-app-restore-flatpak.log`: real app installation, partial failure, saved-job
  retry from a new process and launching both restored apps in a disposable account.
- `0992-scan-sane/`: three-page PDF, Poppler renders and real-worker receipt.
  `0992-controls/` contains the inspected native Settings captures.

Workflow YAML parsing, Python compilation, shell syntax and whitespace checks
also pass. These results establish source behavior under the tested fixtures;
the new GitHub workflow and OS installation still require a candidate run.
The version, first-login stamp and release notes now identify 0.9.9-2. Build's
manual `prepare_beta` option runs the release gates and retains the complete
downloads as a draft without advancing either public update channel. The full
desktop run also exposed two fixture issues: nested TMPDIR paths violated the
native launcher's isolation assertion, and Qt's test wait could starve the
Python AppImage worker. Both fixtures are corrected; the launcher checks pass
and five consecutive AppImage modules pass (35 checks, no skips).

Candidate qualification found missing search shortcuts after Files closed.
KRunner's desktop definition lives in KDE's `kglobalaccel` directory, which the
default-key reader had missed. Its default shortcuts are now read correctly and
restored for unchanged Monet-owned bindings. Newer Screenshot defaults also
claim Super+R: Monet keeps its other recording shortcuts while freeing Super+R
for the Command Bar. Custom search and recording bindings remain unchanged.
The walkthrough now exercises Super+R and verifies the active application before
typing or capturing Settings. An incomplete walkthrough still blocks the draft.

The signed `0.9.9-2-beta.2` AMD/Intel candidate completed an upgrade from the public
`0.9.9-1-beta.2`, a second boot, and a rollback through Settings in an isolated
Secure Boot VM with SELinux enforcing. Downloads navigation, editable Startup
entries and icons, Task Manager controls, real Flatpak permission changes and app
restore/retry were checked on the installed image. Bambu Studio's official
2.9.2.62 AppImage opened and sliced a local cube; its main window did not receive
duplicate Monet controls, its dialogs retained controls, and Task Manager found
and restored its minimized window. Bambu's own restore-from-maximized button did
not restore the window; Alt+F3's Maximize toggle did. The same limitation occurred
without Monet's title script and with Breeze, so it remains a documented app
compatibility limitation. These candidate results do not replace the required
fresh-install walkthrough or physical hardware qualification.
