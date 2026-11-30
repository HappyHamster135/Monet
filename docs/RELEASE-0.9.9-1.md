# Monet 0.9.9-1 beta development

This branch follows the 0.9.9 release source. It is development work, not a
published beta or a replacement for the stable update channel.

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
