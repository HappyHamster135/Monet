# Live screen color preview

An enabled-by-default KWin effect shows an 11×11 magnified pixel grid, a color
swatch and HEX value beside the pointer during native color picking. The center
pixel has a black-and-white outline, and enlarged pixels are never smoothed.
Clicking still uses KWin's picker;
Escape cancels without changing the clipboard. It does not intercept input.

The sample comes from the composed windows before the software cursor overlay,
so the crosshair never becomes the sampled color. A tiny 12×11 readback holds the
neighborhood and one separate exact sample, preserving the selected pixel's
sampling footprint at fractional display scales. Off-screen neighbors remain
blank. Pointer movement and damage beneath a stationary pointer refresh the
preview, including changes to neighbors with an unchanged center color; there is
no timer or sampling while inactive. The card stays inside its output and renders
at the output's scale.

The image builds this private-ABI effect against its exact KWin/Qt runtime, checks
that installing headers did not change that runtime, and verifies the binary and
runtime hashes again at installation. Complete source is shipped in
`/usr/share/doc/monet-color-preview/source`. Unsupported renderers retain KWin's
ordinary picker without a live preview.

For a locally built matching bundle, `tools/install-color-preview.py --bundle
<build> --apply` installs an account-local preview and an undo receipt. Run the
installed `runtime.py start` to activate it without restarting the desktop. Its
autostart loader refuses mismatched runtimes; a later OS-provided effect takes
precedence.

Verification: `MONET_COLOR_PREVIEW_BUILD=<absolute-build-path> python3
tests/fixtures/screen-color-wayland.py`. This exercises actual hover samples,
stationary backdrop changes, cancellation and clipboard behavior in a private
Wayland compositor.
