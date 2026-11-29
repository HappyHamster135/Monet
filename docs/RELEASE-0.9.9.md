# Monet 0.9.9 release qualification

The release source includes the accumulated panel/editor, Spotify, color-picker
and notch-media updates. Publication is gated by the general and native desktop
suites, OS builds and installer checks in GitHub Actions. The sections below are
a chronological development record: earlier preview failures and unfinished
qualification notes describe those earlier candidates, not the final CI result.

## Final-source checks — 29 November 2026

- Rust: 141 tests and Clippy with warnings denied pass.
- Complete native desktop run: 3,079 checks and 19 expected platform/VM skips.
  Its sole failing module was a Task Manager fixture that selected an ambiguous
  same-named label. The fixture now identifies the four aligned table headers
  and clicks those actual controls. The native module passes.
- A packaged upgrade exposed lost pins when restoring the compiled KDE task
  manager's configuration. Launcher lists now remain typed even when the schema
  is embedded in a resource. The native regression loads the actual KDE applet,
  verifies Undo/Redo and saved-layout restoration, and checks pins after a
  Plasma restart. Removing the fix makes the regression fail. All 18 focused
  layout and native-polish checks pass with no skips.
- The first candidate was cancelled before publication after this bug was found.
  Its disposable VM successfully rolled back to 0.9.8-9 beta 2 with four panels,
  eleven widget identities, notch preferences, a shortcut and a document intact.
  Secure Boot and enforcing SELinux remain enabled.
- The corrected packaged candidate passes upgrade, a second ordinary boot and
  rollback to 0.9.8-9 beta 2 in the disposable VM. All four panels, eleven widget
  identities, five pinned launchers, notch preferences, a shortcut and a document
  remain intact. Twelve actual editor operations pass again after the fresh boot.
  Secure Boot stays enabled, SELinux stays enforcing and no failed system services
  remain. Evidence is in the `release099-fixed-*` receipts below. The tested image
  manifest is `sha256:4eccaeefc21a12bf902195360caa7f1f2b9ac22db7cc1496aa30dd9c2cdf408d`.
- Remote panel failures were traced to the Ubuntu runner attaching its host
  AppArmor profile to Fedora Plasma inside the test container. A minimal remote
  reproduction showed `/usr/bin/true` denied with `no new privs`; an identical
  binary at a private path could launch it. Fixtures now run an identical private
  Plasma copy, retaining the container restrictions and all behavior assertions.
  This does not change the installed OS security policy. Required CI must still
  pass before publication. Diagnostic run: `46293018620`.
- Native follow-ups also found an editor-opening event-order race and missing
  initial chart sensor colors. A delayed popup destruction regression fails
  against the old editor and passes with the handoff guard. Chart presets now
  seed missing colors before changing sensor IDs, preserving existing choices;
  actual preset editing, saved colors and restart checks pass. These follow-ups
  postdate the packaged-image manifest above and have separate native receipts.

Local evidence: `target/release099/` and `target/qualification099/package/`.
Physical suspend/resume, docking and controlled battery-drain measurements remain
hardware qualification work; virtual-display and VM checks do not replace them.

The panel work targets 0.9.9, following 0.9.8-9 beta 2. It includes the taskbar
item editor, independent Monet controls, editable Quick Settings, keyboard and
pointer shortcuts, desktop layout history and saved layouts. Local preview
installation leaves the OS deployment and boot options unchanged.

The requested customization implementation and local-preview installation are
complete. The remaining items below are release qualification, not prerequisites
for testing the installed preview. Final delivery integrity checked 52 current
preview payloads with no mismatches and Plasma active with zero automatic restarts
(`local-delivery-integrity.json`). The temporary files-tools preview is excluded
because it was not retained as part of the editor delivery.

## Verified locally on 28 November 2026

- Complete development desktop suite: 3,007 checks, 19 expected platform/VM
  skips, no failed modules, with `--require-desktop`. JavaScript and the pinned
  browser form checks also passed. The matching test image is
  `localhost/monet-099-tests:45` (`add808ddcd00`). Evidence:
  `final-desktop-summary.json` and `final-desktop-run.log`. Stricter native-window
  and drawn-panel follow-ups pass three further checks with no skips or failures
  (`final-inline-window-summary.json`, `final-panel-displays-summary.json`).
  The subsequent nested-widget/history and editor handoff update passes 89
  focused checks with no skips or failed modules (`nested-editor-summary.json`),
  using the rebuilt host-matched native bundle.
- Private Plasma session: one/three-bar transitions, retained widget identities
  and pins across restart, undo/redo, removed Sound restoration with settings,
  Restore start, saved layout preview/apply, presets and rejection of an absent
  plugin before changing the desktop.
- Private KWin session: actual global shortcut assignment, alternate keys,
  same-component conflict identification and clearing. Shortcut alternatives are
  compared as sets because the native registry can return them in any order.
- Actual Quick Settings and all seven standalone control representations with
  private service fixtures: inline navigation, 32/64/120-pixel compact widths,
  bounded status labels and Space-key activation. No host wireless state changed.
- Editor input and geometry: 33 checks pass, including full-size desktop editing,
  stable resizing, scroll protection, keyboard navigation and inline options.
- Connector tracking and intended editor placement passed two disconnect/reconnect
  cycles in a private native Wayland session with 100% and 150% outputs. This
  exercises the real placement helper; physical docking remains unqualified.
- Real Plasma panels also retained their intended outputs, dimensions and widget
  identities through two disconnect/reconnect cycles and 100%/150% scale changes
  (`panel-display-reconnect/result.json`). The original panel stayed on the
  primary display while the second display was absent. A further check observes
  the actual KWin panel surfaces on their intended outputs and within the screen
  bounds (`panel-display-drawn/drawn-panels.json`), not just the requested settings.
- Saved layouts were visually checked at 420 pixels wide with large text. Item
  options also pass a 360-pixel / 20-point-font check with seven controls. Text
  follows the desktop font and buttons allow enough room for their padding.
- Layout history excludes transient timer and transfer activity, so undoing a
  visual change does not reopen a completed transfer or rewind its state.
- Both live Plasma reloads retained all panel and widget IDs. The installed editor
  reopened without related QML warnings. The final reload also replaces any shared
  QML components that the shell retained after a source-only preview update.
- Rebuilt native dock: overflow controls, repeated pointer drags, hover recovery,
  and edge changes pass in both left-to-right and right-to-left layouts. Camera
  hotplug/locking and native audio state/volume retention also pass.
- Crowded full taskbar: 20 pinned apps, grouped windows and eight Monet controls
  fit at 100%, 125%, 150% and 200% scaling on a private 1280×900 display. At 200%,
  the old arrow controls left only five pixels for task icons. Narrow task areas
  now use a bounded, searchable Apps popup. Pointer activation through the wider
  bar, grouped-window keyboard activation, pinned-app launch, reopening and Escape
  pass. The dock and preview suites pass 27 checks without skips or failures
  (`crowded-focused-suite-final.log`). Source and binaries were built against the
  host's Qt/Plasma package versions; the host bundle additionally captures and
  verifies its installed Monet base applets. The final host smoke check confirms
  the new native task applet is mapped, every panel/widget ID remains intact, and
  Plasma is active with zero automatic restarts (`crowded-host-smoke.json`).
- Embedded settings accessibility: a long widget page reproduced keyboard focus
  below the visible viewport. Plain configuration pages now live in the scroll
  container's scrolling content, and keyboard focus reveals the selected control.
  Actual wheel scrolling, unchanged selector values, Qt accessibility names,
  Space-key activation, compiled clock/tray navigation and nested history pass
  (`panel-a11y-final/`). A real-Plasma editor open/close and nested undo/redo/save
  round trip also passes (`panel-a11y-live/`). The installed editor closes through
  its normal window action, retains all widget IDs and leaves Plasma active
  (`panel-a11y-host-smoke.json`). This checks Qt's accessibility interface;
  the screen-reader follow-up below adds the editor's core workflows.
- Actual Orca/AT-SPI walkthrough in a private native Wayland/Plasma session:
  selecting Sound, keyboard-changing an option, Undo, naming/saving/previewing a
  layout, tab traversal, Taskbar/Notch navigation and Done all pass. The selected
  item and navigation tabs now expose their page-tab role and selected state.
  Named focused controls stay inside the editor viewport. Orca's generated
  speech confirms the tabs, checkbox state and layout controls; audio output was
  disabled on the private bus (`editor-atspi-ready/`). This does not qualify
  every third-party page or other screen readers.
- The shortcut recorder previously swallowed ordinary Space releases, preventing
  keyboard activation. Space now opens recording, Escape cancels it, and the
  release of a captured shortcut does not reopen it. Its accessible name includes
  the saved binding and recording instructions. The focused editor/shortcut
  suites and native reader check pass 52 distinct checks without skips
  (`editor-accessibility-focused-summary.json`,
  `editor-accessibility-native-summary.json`). The first editor-window fixture
  lacked its native bundle; that one check passes when supplied the matching
  bundle in the native follow-up. The local install matches its receipt, retains
  every panel/widget ID and leaves Plasma active without automatic restarts
  (`editor-accessibility-host-smoke.json`).
- The declared light/dark palette's normal, selection and secondary text colours
  measure at least 4.74:1 contrast (`editor-palette-contrast.json`). This covers
  opaque palette colours, not every translucent surface over arbitrary wallpaper.
- Rendered notch-settings controls revealed weaker text contrast than the base
  palette: primary buttons, selected choices, destructive actions, sidebar help
  and shortcut recording prompts now use readable colours in both appearances.
  The text checks use the [4.5:1 normal-text criterion](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html);
  this is a targeted check, not a claim of complete accessibility conformance.
  The contrast and related shortcut/settings suites pass 28 checks without skips
  (`settings-contrast-suite.json`). One further QML check verifies the actual
  dropdown title-bar colour/opacity with both Monet palettes over black and white
  content (`title-contrast.json`); arbitrary third-party palettes remain outside
  that check. Both appearances were visually inspected. The local Python files
  match the source and Plasma remains active with zero automatic restarts
  (`settings-contrast-install.json`).
- Desktop rendering follow-up: temporarily hiding only the System widget made
  the desktop settle to zero redraws in the final five-second hidden interval;
  restoring it resumed the redraws (`desktop-render-isolation.json`). Its arcs
  now use the same whole-percent precision as their labels, settle within a short
  transition, and do not start animations while hidden or inactive. Three actual
  QML regressions fail against the old component and pass against the new one;
  the native System widget's sensor pause/resume check also passes (four checks,
  zero skips or failures in `system-dial-summary.json`). The installed source
  matches the candidate, all panel/widget IDs survived the shell reload, and
  Plasma remains active without automatic restarts (`system-dial-host-smoke.json`).
- Compiled and filesystem widget settings now use the applet's existing QML
  engine inside the editor. Native Wayland checks cover initial values, pointer
  edits, autosave before switching, external restore, scroll protection, clock
  time-zone navigation, tray categories, and widget deletion with settings open.
  A separate real-Plasma fixture verifies opening and closing the embedded tray
  page. The final live installation retained every panel/widget ID and passed
  opening/closing without a shell restart or editor page-stack errors.
- Undo clears newly introduced preferences from the embedded tray's actual
  configuration group. A real-Plasma snapshot/change/undo round trip passes in
  `inline-plasma-tray-undo/`. Nested preferences now use the live Plasma native
  bridge: defaults, escaped string lists, colours, identity retention, visible
  settings refresh and tray recreation pass. The real-Plasma fixture also passes
  child edits, Undo, Redo, named-layout save/apply and removal/recreation of its
  parent tray (`nested-tray-handoff/`, repeated by `nested-editor-summary.json`).
  Newly available tray services are retained when an older layout is restored.
- Fixed the editor-opening handoff: Plasma can clear edit mode when its temporary
  configuration popup loses focus. The managed editor now survives that request's
  destruction, and normal explicit close/edit-mode exit still closes it. Both
  the focused Qt regression and full private-Plasma tests pass.
- Final host smoke check: all panel/widget IDs were preserved; one managed editor
  opened and closed, and the native bridge captured 13 tray children. Plasma
  remained active with zero automatic restarts (`nested-install-smoke.json`).
- Earlier native embedding previews exposed a cross-engine signal crash and an
  empty page-stack warning; both previews were rolled back. The final version
  reuses the live applet engine and uses direct page signal connections. The
  standalone fixture also uses a private Wayland display: Qt's offscreen backend
  cannot host the real tray's native clipboard service. Widget-owned time-zone
  map and tray teardown warnings remain in the isolated fixture; this is not a
  claim that all upstream widgets have warning-free diagnostics.
- The installed older beta exposed a lock-screen retry bug: a failed password
  could leave the input permanently disabled. The rejection animation now targets
  the item that owns the retry-delay binding, and keyboard focus returns when the
  delay ends. The regression fails against the old component; all three native
  lock-screen checks pass, covering the retry, clock/password layouts and cleaning
  mode (`package/lock-regression-before/`, `package/lock-screen-final.json`). A
  separate native greeter in the disposable guest rejected a wrong password and
  then accepted the correct password without another pointer click
  (`package/lock-retry-final-native.log`). The fix is installed in the local shell
  preview with a matching source hash; Plasma remains active with zero automatic
  restarts (`package/lock-screen-local-install.json`). The host was not locked.

Evidence from this work is under `target/qualification099/`. The passing desktop
suite qualifies the development source and matching test runtime; a packaged OS
upgrade, hardware suspend/resume and physical docking still need their own checks.
The 30-second process sample there is an observation of a running desktop, not a
battery benchmark. The battery reported no usable power measurement.
The subsequent 60-second sample with editing closed throughout averaged 9.85% of
one CPU core for Plasma and ended at 541 MiB RSS
(`editor-closed-process-sample.json`). Ordinary desktop activity continued; this
is not a controlled idle or battery result. After isolating the System widget's
animations, comparable 25-second host observations measured 10.36% before and
4.24% after the fix (`system-dial-before-process.json`,
`system-dial-after-process.json`). Five-second desktop frame counts also fell
(`system-dial-before-frames.json`, `system-dial-after-frames.json`). The observations
include normal desktop use and changing sensor values, so they establish a
reproduced rendering cause and a local improvement, not a controlled idle/battery
qualification or a promised percentage saving on other machines.

Latest local preview receipts:

- Editor/control updates: `~/.local/state/monet/desktop-preview/20261128T002103.931276Z/receipt.json`
- Shortcut follow-up: `~/.local/state/monet/desktop-preview/20261128T002112.117268Z/receipt.json`
- Large-text item controls: `~/.local/state/monet/desktop-preview/20261128T003735.528964Z/receipt.json`
- Activity-state exclusion: `~/.local/state/monet/desktop-preview/20261128T004601.715959Z/receipt.json`
- Native widget settings: `~/.local/state/monet/desktop-preview/20261128T022238.130526Z/receipt.json`
- Tray undo correction: `~/.local/state/monet/desktop-preview/20261128T023132.883313Z/receipt.json`
- Nested tray settings and editor handoff: `~/.local/state/monet/desktop-preview/20261128T031332.421314Z/receipt.json`
- Crowded taskbar overflow: `~/.local/state/monet/desktop-preview/20261128T033755.161914Z/receipt.json`
- Embedded settings scrolling: `~/.local/state/monet/desktop-preview/20261128T034552.561300Z/receipt.json`
- System widget rendering: `~/.local/state/monet/desktop-preview/20261128T040311.464694Z/receipt.json`
- Editor and shortcut accessibility: `~/.local/state/monet/desktop-preview/20261128T041827.075081Z/receipt.json`
- Notch-settings contrast: `~/.local/state/monet/desktop-preview/20261128T042909.497882Z/receipt.json`
- Lock-screen password retry: `~/.local/state/monet/desktop-preview/20261128T054148.417771Z/receipt.json`

Native embedding evidence: `inline-native-wayland/`,
`inline-full-plasma-final/`, `inline-shared-live-result.json`, and
`inline-shared-editor-checks.json` (59 checks, no skips or failed modules).
The stronger managed-window check in `inline-plasma-managed-window-final/`
also observes one normal editor window in KWin while open and none after leaving
edit mode, rather than checking only that the shell process survives.

Earlier qualification used an outdated test image and found missing dependencies
and fixture resources. Those failures are superseded by the complete passing run
above. Private compositor checks received only `/dev/udmabuf` and the render node
`/dev/dri/renderD128`; no host display, session bus or input devices were exposed.
New catalog strings fall back to English where translations are still missing.

An AppImage installer Enter-key fix found by that run is in the source and passes
its focused checks; it is not part of the locally installed editor preview.

## Packaged upgrade qualification in progress

The local build uses the full `image/Containerfile`, with the AMD/Intel base and
version 0.9.9. Its input is a separate 3,062-file worktree snapshot; the manifest
records the base commit, every file hash and file mode. Evidence and build logs
are in `target/qualification099/package/`. The candidate tag is
`localhost/monet-099-qualification:amd`; it is unpublished. A running build is
not a qualified image.

The baseline is the published `v0.9.8-9-beta.2` Setup ISO, verified against its
published SHA-256 (`9ccfbc50ec330b5b5aeaed670ae3226f472b0efea567e1e941c79c8f86da3980`).
Its installer selected the signed AMD/Intel image
`sha256:97ad8cf5bad1cb29cf5f7739057c8facd96f5969491449797c7075c12a9a7f4a`.
Installation completed in rootless QEMU/KVM on a newly created 96 GiB virtual
disk. The installed baseline reached its desktop with that exact signed image,
Secure Boot enabled and SELinux enforcing (`package/baseline-system.json`).
Only the VM receives the test account and SSH key. The host's physical
drives, installed deployment and boot entries are not exposed to this installer.
This run is not a boot-speed or battery benchmark: image building continues
concurrently on the host.

Following the baseline installer's instruction to remove the USB before pressing
Restart exposed a completion-flow bug: the live SquashFS still needed files from
that USB, and Python's resulting `SubprocessError` left the button stuck on
“Restarting…”. The target had already been synced and unmounted; resetting only
the VM allowed its installed system to boot. Setup now tells the user to leave
the USB connected until Monet's sign-in screen appears, and a subprocess failure
returns the button to its retry state. The reproduced retry regression fails
against the original source and the updated installer window suite passes all
19 checks (`package/setup-regression-before/result.log`,
`package/setup-window-after.log`). The rebuilt-ISO follow-up is recorded below; this Setup-only fix is not an
installed desktop-preview change.

The baseline account now contains non-default panel dimensions, notch settings,
a custom radial-menu shortcut and a document for preservation checks
(`package/baseline-preferences-complete.json`). A fixture correction changed its
configuration reader to use a string default: Plasma's scripting API returned
undefined with a null default even for existing keys. The complete reference was
recorded before any upgrade; the initial incomplete reference remains archived.
An ordinary reboot and sign-in of the baseline preserved all four panels, all
11 widgets, the changed notch preferences, shortcut and document
(`package/baseline-preserved-after-reboot.json`). This establishes the baseline;
it does not yet verify preservation across the 0.9.9 upgrade.
The first full image build completed successfully, including native components,
686 precompiled QML/JavaScript files and the image sanity checks. Its image ID is
`d51c85064c8a2b21f5a45bb350dfc79ae8b79dcc36e625580ad796bb67386aae`.
It predates the Setup and lock-screen corrections, so it is not the final
candidate. The refreshed, separately manifested snapshot in `package/source-final`
also built successfully (`package/build-final.log`, 14 image checks passed, one
skipped). Its image ID is
`14f9a81e6d5b03c057bbfe2a215760608442538664af11cf0bc5b7c46309a1d9`.
An inspection of its packaged files confirms the new editor/layout helper and
the exact verified lock-screen source (`package/final-package-payload.json`).
The image was exported with a recorded checksum (`package/export-result.json`)
and booted on the retained older-beta VM. This uses a local OCI archive,
not the public signed update feed; the existing signature policy is unchanged.
The booted manifest is
`sha256:97646fa093d61798f9001efd32bffbcc8d7fa879c9ce3ebf4d9f5c2dc22f2330`.
Secure Boot remains enabled, SELinux enforcing, and no system services failed
(`package/candidate-first-boot.json`). All four panels, 11 widget identities,
custom notch preferences, shortcut and document survived the upgrade
(`package/candidate-preservation.json`). The actual preview retirement command
removed the 23 matching preview files and five empty directories while retaining
the later personal edit (`package/candidate-retire-preview.json`). This checks
the explicit retirement command, not an automatic upgrade hook.

The packaged editor then exposed a real release blocker: `linux/install.sh`
omitted `EditorWindowPlacement.qml`, which the local preview did include. Qt
therefore rejected the Monet editor entry point and fell back to KDE's editor.
The installer now includes that component. The image build also resolves the
actual installed editor entry points with Qt, without creating any windows or
changing user settings. That gate fails on the incomplete image and passes with
the missing component supplied (`package/editor-package-before.log`,
`package/editor-package-after.log`). A full rebuild from the separately verified
3,063-file `package/source-packaged-fix` snapshot is in progress. The previous
image is not qualified for release, and its packaged editor workflow did not
pass. An unrelated fixture cleanup error had masked the original failure; its
void D-Bus reply handling is corrected before the next run.

The same booted candidate passed the actual session-lock retry: a wrong password
was rejected, focus returned to the input, and typing the correct password
unlocked the session without another pointer click
(`package/candidate-lock-retry-completed.json`, `package/vm/candidate-retry-*.png`).
An earlier manual observation exceeded the lock form's ten-second idle timeout;
that attempt is not the passing retry receipt. The desktop's initial black
background was transient: its wallpaper, weather and taskbars subsequently drew
normally (`package/vm/candidate-current.png`).

Virtual-machine suspend is **not qualified**. QMP observed the guest enter
`suspended`, then `running` after wake, but neither SSH nor a usable desktop
returned. A virtual console switch did not recover it. The guest's serial log and
CPU state are retained (`package/candidate-suspend-serial.log`,
`package/candidate-resume-registers.txt`); only the disposable VM was reset for
recovery. The published 0.9.8-9 beta 2 reproduces the same failed deep-sleep
resume on the same VM (`package/baseline-suspend-comparison.json`), so this is not
evidence of a 0.9.9-only regression. Both tests require a cold virtual power
cycle to recover. No host suspend was run; hardware sleep remains unqualified.

Actual `bootc rollback` followed by an ordinary reboot returned the VM to the
signed 0.9.8-9 beta 2 deployment with zero failed system services
(`package/rollback-system.json`). Signing in retained all four panels, all 11
widgets, notch preferences, the radial shortcut and the document
(`package/rollback-preservation-session.json`).

The Setup regression ISO built successfully with its Secure Boot packaging check
and booted into the actual Setup UI. Its SHA-256 is
`40180a25e35f4150a8b5d1123aaa0d4b06bfa0035c3d8a20d7fdbbc4ff39d7da`.
It installs the previously verified signed older beta onto a separate blank
virtual disk, solely to check the corrected completion/restart flow. Installation
completed and the revised completion instructions were visible. Pressing Restart
with the USB connected successfully reached firmware and key enrollment, with no
live-filesystem removal failure (`package/setup-vm/setup-all-set.png`). The
virtual machine then forced USB boot again because its harness assigned the USB
`bootindex=1`, overriding the installer-created Monet-first BootOrder. The test
harness now gives the installed disk priority while keeping the USB attached
(`package/setup-boot-priority-correction.json`). The installed system then booted
the exact signed beta image with Secure Boot enabled, SELinux enforcing and no
failed system services (`package/setup-installed-system.json`). The USB was
still attached, and the sign-in screen was observed
(`package/setup-vm/setup-login-visible.png`). Both disposable VMs were shut down
after collecting evidence. This qualifies the corrected button/USB lifetime and installed
boot, with the explicit virtual boot-priority intervention described above.

## Notch window and top-edge repair (2026-11-28)

Notch & Tools now has permanent minimize, maximize/restore and close controls,
native edge resizing, and Ctrl+W. Its outer surface explicitly follows the settings
palette. Standalone notch panels enforce WindowsGoBelow on creation and visibility
changes, so an older layout cannot reserve a full-width top strip. Shared panels
retain their visibility choice. Layout validation also accepts Plasma's actual
`windowsgobelow` spelling.

Installed in the account preview with receipt `20261128T101238.544771Z`.
The 48 focused checks passed, including private Plasma layout persistence and
pointer reveal. An installed Wayland window passed close-button, reopen and
Ctrl+W checks. After the shell refresh, the host's maximized work area started at
y=0 instead of y=44; panel IDs and widget IDs were preserved. Evidence is in
`target/notch-window-repair/` and `target/notch-window-fix-tests.json` /
`target/notch-panel-regression-tests.json`. These changes postdate the packaged
candidate snapshot and still need inclusion in final image qualification.

## Notch settings appearance (2026-11-28)

Notch & Tools now uses main Settings' Fraunces headings, painted category swatches
and window buttons, rounded paper page, warm light/dark palette, and shared glass
blur helper. The frame follows the existing clear/frosted/matte/solid preference;
without compositor blur it stays opaque. Controls use Settings' readable body
size, and the shared notch editor uses matching card colours and outlines.

Installed with account-preview receipt `20261128T102855.868281Z`; all nine changed
payloads match their recorded hashes. The 34 focused settings, contrast and preview
checks pass without skips. Light/dark Overview, Radial menu and Behavior renders
were inspected. The installed Wayland window initialized blur and passed close,
reopen and Ctrl+W checks after waiting for native activation. The maximized work
area still starts at y=0, and Plasma is active with zero automatic restarts.
Evidence: `target/notch-settings-style/` and `target/notch-settings-style-tests.json`.
This local appearance update also postdates the packaged candidate snapshot.

## Notch settings first-tab navigation (2026-11-28)

The first layout-tab click added a GPU-backed Quick widget to an already visible
raster window. Native Wayland reproduction recorded destruction of that surface
and a new KWin window ID. The Quick host is now attached before first show; its
QML and panel discovery remain lazy. Switching tabs retains the original window,
geometry, compositor blur and navigation state.

All 18 focused checks pass without skips, including a private Wayland/OpenGL
regression that clicks the sidebar and checks native surface events and KWin
identity. Software-only Qt Quick tests cannot detect this remapping. The installed
window also passed first/repeated navigation, close, reopen and Ctrl+W on the host.
Receipt: `20261128T103740.012125Z`; evidence: `target/notch-tab-switch/`.
This fix still needs inclusion in the final packaged image.

## Notch page background and resize targets (2026-11-28)

The GPU-composited notch pages were clearing with the frameless window's
transparent palette role. They now clear with the explicit Settings paper colour,
including live light/dark changes, so the areas around and between cards remain
opaque. Window resize targets grew from 4 to 12 logical pixels along edges and
from 8 to 28 at corners. The content margin reserves the edge area, and grip masks
preserve every minimize/maximize/close button's complete target.

All 19 focused checks pass. Native Wayland/OpenGL coverage verifies opaque page
pixels in both appearances and actual pointer drags in all eight resize directions
at 9 pixels from edges and 20 pixels inside corners (the top-right grip uses the
margin beside the close button). Navigation retains its native surface. The
installed host window also passes background, hit-target, navigation and closing
checks; its rendered Behavior page was inspected. Receipt:
`20261128T104952.089848Z`; evidence: `target/notch-surface-resize/`. Include these
local changes in final packaged-image qualification.

## Remaining before release

- Repeat release qualification on the final packaged OS image. The development
  source's passing complete suite does not replace an actual upgrade/boot check.
- Exercise physical mixed-scale multi-monitor sessions, including unplug/replug.
  Private-output reconnect, placement and crowded-taskbar app access already pass.
- Continue the consistency audit for third-party configuration pages. Native
  compiled clock/tray pages, controlled nested preferences and actual tray-child
  history now pass; that does not qualify every third-party applet or older Plasma
  version. Layouts saved before nested capture was added remain readable, but
  naturally cannot restore child preferences they never contained.
- Extend screen-reader coverage to third-party pages and finish the
  translucent-surface contrast audit, then qualify accessibility and controlled
  idle/battery usage on the final image. Core editor workflows have an actual
  Orca walkthrough; keyboard focus, Qt accessible names, opaque text contrast
  and reduced dock motion also have development checks. The host is connected to AC and reports zero
  battery power draw, so it cannot currently provide a battery-drain benchmark.
- Upgrade a retained 0.9.8-9 installation to the packaged 0.9.9 image, then verify
  reboot, suspend/resume, rollback and preview retirement without losing settings.
- Publish only after the exact source/image passes the release checks. No release
  or tag has been published by this preview work.

### Taskbar dragging and Quick Settings fit — 28 November

The standalone editor now handles live taskbar widget dragging and dragging the
matching editor cards. Widgets follow the pointer while neighboring items slide
aside, with no insertion line. Releasing outside or pressing Escape cancels.
The final preview remains in place while the saved order catches up. Reordering
retains widget identities and configuration, including at the end of a bar.
The keyboard move buttons use the same corrected placement behavior.

Quick Settings offers optional Keep awake and Microphone tiles, alongside
Network, Bluetooth, Night Light, Do Not Disturb and Power mode. An Edit button
opens that item's configuration. Keep awake duration choices stay in the popup;
microphone changes use the existing verified device identity and report errors.
Existing tile selections are preserved. Additional status polling runs only
while the popup is visible and the corresponding tile is enabled.

The standalone battery control draws a battery outline with the full percentage
inside it, replacing the energy symbol and truncated side label. It reserves
room for 100%, fits narrow panels, and shows unknown charge as a dash.

Popup height follows its contents and native frame, including after controls
load or the tile list changes. Normal content has no scrollbar; a bounded
scrolling fallback keeps controls reachable on small screens.

Validation is recorded under `target/panel-drag-quick-fit/`: focused editor,
backend, Quick Settings, layout and installer checks; an actual private KWin
desktop dragging both live applets and editor cards; native popup growing and
shrinking; microphone failure/removal, keep-awake duration controls, and widget
activity checks. The installed popup was visually checked with its footer
fully visible and no scrollbar (`installed-quick-crop.png`). Host widget IDs
and order were compared before and after the shell refresh; the temporary
activation shortcut used for the check was restored.

Local installation receipt: `/var/home/jonte/.local/state/monet/desktop-preview/20261128T113503.692953Z/receipt.json`.
These source/local changes still need to be included in the release image and
its packaged qualification run.

Follow-up validation under `target/panel-live-drag/` checks rendered pointer
following and neighboring movement before release, cancellation and delayed
commits, live Plasma reordering, and battery percentages at 0%, 9%, 80% and 100%
across compact sizes. The local update preserved panel IDs and widget order.
Latest local installation receipt: `/var/home/jonte/.local/state/monet/desktop-preview/20261128T121410.456541Z/receipt.json`.

## Spotify payload and live color preview — 29 November 2026

The current Monet Spotify remake is now an input of the Linux release package
and OS image, including the glass theme, navigation/layout fixes, lyrics and
Genius integration, personal-track cache, audio/video deduplication and local
video-volume reconciliation. Deferred session maintenance integrates an installed
Spotify. The launcher prefers the OS source bundle over an older account-local
preview and compares a source fingerprint as well as Spotify's commit before
reusing generated resources. A Monet-only update therefore refreshes the theme;
the Original action and validation failure fallback remain available.

Color picking now has a native pointer-adjacent swatch and HEX preview. The image
build includes a runtime-matched KWin effect; its account-local installation is
persistent and guarded against incompatible compositor updates. This addition
does not change the native selection or clipboard format preference.

These are source/package changes and local verification, not a newly published
release or a completed full-image qualification run.

Focused verification: 19 Spotify builder/launcher checks and 5 native-picker/
bundle checks pass. Private Wayland runs cover pointer movement, changing pixels
under a stationary pointer, screen-edge placement, 100%/150% output scale,
rendered swatch position, click/cancel, clipboard delivery and no inactive
sampling. The native bundle also passed its guarded install in a disposable
runtime container. Local preview receipts are retained for undo.

The color preview now also contains an 11×11 magnified neighborhood with crisp
pixel cells and a contrasting center outline. A single small readback preserves
the exact selected sample alongside the neighborhood; the card also refreshes
when only adjacent colors change. Rendered tests at 100% and 150% verify the
asymmetric neighbor colors, orientation, center/swatch agreement, placement and
unchanged native clipboard output. This uses the existing persistent preview
and OS build integration.


## Notch lyrics and player queues — 29 November 2026

The notch now requests Spotify lyrics and the first 20 entries of its real
manual/context queue through the bundled renderer and authenticated local
bridge. Spotify keeps its own authentication; no Spotify tokens are exported.
Track URI checks on both sides reject results from a previous song. Queue
notifications refresh the visible view, with no background lyric fetching or
DOM scanning. Spotify queue entries are informational; native MPRIS TrackList
players retain their existing guarded GoTo/Play controls.

Other players retain MPRIS lyrics and local LRC sidecars. If they supply a song
title, artist and duration, the Lyrics tab can look up an exact LRCLIB match.
These requests send only track metadata, use a three-second network timeout,
and keep at most 16 bounded entries in the private login-session runtime folder.
Failures and rate limits are cached briefly. Unknown songs, instrumentals,
connection failures and players that do not share a queue have distinct states;
recommendations are never presented as an actual upcoming queue. Browser video
services that do not expose a TrackList still cannot supply Up next through the
standard desktop interface.

The source fingerprint and install payload include the new Spotify bridge and
renderer module. The local notch preview installs its matching reader modules.
Verification: 36 Python checks, four renderer adapter checks and 81 existing
lyrics UI assertions pass. Live Spotify returned 60 timed lines for the current
song and 20 queue entries; an independent LRCLIB lookup returned timed lyrics.
Rendered checks of both notch tabs are under `target/notch-media/`.

Live notification verification also checks that a queue-change signal refreshes
an already-open notch tab; a native QML regression test covers the D-Bus string
conversion that initially prevented this. Latest local notch receipt:
`20261129T140626.734762Z` (reader), following `20261129T140520.871255Z`
(notification refresh) and `20261129T140142.742217Z` (initial bridge install).


## Notch media tab responsiveness — 29 November 2026

Music now keeps separate, track-scoped snapshots for Lyrics and Up next. Tab
changes reuse those snapshots and the existing queue view instead of clearing
the content, spawning another reader and rebuilding the list. Queue and lyric
requests run independently, so a slow lyric lookup does not delay Up next.
Changes to an inactive queue invalidate its snapshot without fetching until it
is selected. Unchanged refreshes preserve list models and scroll positions;
track/source changes clear cached data and reject late replies. The small
player retains its level view while pausing monitoring when it is hidden.

Actual refresh requests carry a unique request ID because Plasma's executable
engine can briefly replay a disconnected source's cached result. This keeps a
real refresh separate from the intentional in-memory tab cache.

A live Spotify comparison of the same 13 view changes used two requests instead
of nine. Revisited detail data was ready in a median 0.52 ms instead of 130.84 ms
in the QML test scene; this measures data readiness, not compositor frame time.
The first lyric/queue lookup still loads on demand. Thirty focused native checks
pass, covering slow providers, rapid switching, scroll/model reuse, stale-song
responses, queue notifications, controls, navigation and local installation.
Evidence: `target/notch-media-transitions/`. Local installation receipt:
`20261129T145151.330918Z`; the desktop shell was reloaded to activate it.

## Notch media resize alignment — 29 November 2026

The small player and the Lyrics/Up next views now lay out their content at the
same animated height as the notch outline. Previously the content immediately
jumped by 64 px while the outline was still resizing. The corners now retain
their radius instead of stretching a path drawn at the destination size.
Rapid reversals preserve the existing native buffer until the animation ends,
then release the unused space. Keeping the buffer stable during the transition
avoids a Wayland window resize on every animation frame.

The real Plasma applet was exercised under private KWin sessions with loaded
synthetic lyrics and queues, including interrupted transitions, 150% display
scaling, a narrow notch, and disabled animations. Rendered frames keep content
and outline aligned within half a logical pixel of animation rounding; the
settled native window matches the visible notch. Mid-transition images were
also inspected. The 32 related playback, popup, navigation and installation
checks pass. Reproduce the compositor checks with
`python3 tests/fixtures/notch-resize-wayland.py target/notch-resize/check`
(options: `--scale 1.5`, `--width 340`, `--no-motion`, `--capture`).

Evidence: `target/notch-resize/`. Local installation receipt:
`20261129T150444.844288Z`; only the notch's `main.qml` changed in this install,
and the desktop shell was reloaded successfully. Source packaging includes the
same fix for subsequent builds.
