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

Before publishing this beta, extend review and controls with folder grants and
portal permissions where a reliable supported interface exists. Test permissions
in actual system/user installations and across logout/login. Permissions such
as the sound-server socket must not be presented as independent microphone and
speaker switches when the backend grants them together.

## Guided restore to a fresh installation

Build on Monet's existing backups and saved layouts. The workflow should identify
a backup, preview available documents/preferences/layouts/app lists, explain
conflicts and restore into a new account without silently replacing newer files.

Acceptance tests: an actual clean-install restore, missing/unmounted backup media,
wrong passphrase, low space, cancellation/interruption, safe retry, changed user
IDs, conflicting documents and preserved permissions. App availability and secret
storage need separate treatment from copying ordinary configuration files.

## VPN and connection controls

Use the existing NetworkManager backend for a Monet page that lists saved VPNs,
connects/disconnects, reports real connection errors, and offers supported profile
import. Keep authentication in the desktop's existing secret-agent flow.

Acceptance tests: correct/wrong credentials, unavailable network, reconnect after
sleep, disconnect, missing VPN plugin and refusal to label a failed connection as
connected. Use private service fixtures first and a disposable real connection
before release; do not disrupt the active development connection.

## Printers and scanners

Extend the existing printer list/default-printer controls with discovery, setup,
test page and queue management. Provide scanner discovery and a bounded scan
workflow with an explicit destination and clear errors.

Acceptance tests: PDF/virtual printer, failed and cancelled jobs, disconnected
devices, discovery timeouts, unavailable scanner and an actual supported physical
printer/scanner when available. A virtual device pass does not qualify all hardware.

## Release gates

Run the complete general and required desktop suites, package sanity checks and
a disposable update/reboot/rollback round trip. Verify that the beta update leaves
Spotify customizations, personal files, panel layouts and saved permissions intact.
Document hardware coverage separately from simulated tests. Publish through the
beta workflow only after those checks pass; do not move stable image tags.
