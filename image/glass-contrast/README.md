# Adaptive taskbar contrast (local experiment)

An opt-in trial for readable Monet taskbar text on clear and frosted glass.
Each bar chooses a consistent warm light or dark foreground from its rendered
background. Colorful application artwork and popup palettes stay unchanged.
The clock, weather, sound and standalone Quick Settings controls use the shared
`PanelInk.qml` component. Third-party and KDE tray applets keep their own colors.

The KWin effect downsamples a painted panel to 32 × 8 pixels. A median rejects
sparse foreground glyphs, hysteresis avoids rapid reversals, and a 260 ms settling
period precedes a short color transition. Sampling is limited to roughly three
times per second while a panel is being painted; one deferred repaint confirms a
pending decision. There is no recurring idle timer or screenshot process.
Partial damage triggers one complete panel repaint before sampling; renderer
clipping is disabled only during the tiny downsample and then restored. This
keeps the choice fresh when windows move underneath or the panel reappears.
Partial redraws do not consume the sampling interval, so ongoing activity cannot
starve the deferred full sample. Color-managed targets use explicitly allocated
floating-point storage: KWin's compatibility texture allocator otherwise creates
an 8-bit buffer, which OpenGL ES cannot read as floats. Failed copies or reads
reset the adaptive choice instead of treating uninitialized pixels as black.
Only a foreground choice and panel rectangle cross the session bus. Pixel
samples are transient and are never saved. Fully opaque surfaces and Monet's
matte/solid modes are bypassed. Failed or unavailable sampling leaves theme ink.

Build against the **installed** KWin and Qt development packages:

```sh
cmake -S image/glass-contrast -B target/adaptive-glass/build -DCMAKE_SKIP_RPATH=ON
cmake --build target/adaptive-glass/build -j2
target/adaptive-glass/build/contrast-policy-test
python3 image/glass-contrast/runtime.py seal target/adaptive-glass/build
python3 image/glass-contrast/runtime.py verify target/adaptive-glass/build
MONET_CONTRAST_BUILD="$PWD/target/adaptive-glass/build" python3 tests/fixtures/glass-contrast-live.py target/adaptive-glass/live
python3 tools/install-glass-contrast-preview.py --bundle target/adaptive-glass/build --apply
```

For a container build, seal in the build container and verify on the host before
installation. The manifest verifies the exact KWin executable, module sources,
binaries and directly linked libraries. Rebuild after a desktop runtime update;
the autostart helper refuses incompatible bundles. It never replaces system
libraries. This experiment is not enabled in the release image.

The installer uses the existing desktop-preview backup receipts. Load the effect
without restarting KWin:

```sh
python3 "$HOME/.local/share/monet-desktop-preview/editor/monet/contrast/runtime.py" start
```

After installing a replacement build, use `reload` instead of `start`. Effect
binaries have revision-specific paths so Qt cannot reuse the previous mapped
plugin during an in-session update.

After refreshing Plasma, enable **Taskbar editor → Size & style → Adaptive
contrast on glass**. This is a shared preference for the taskbars on all screens.
Switch it off to immediately restore theme colors. The equivalent command is:

```sh
kwriteconfig6 --file monet/glassrc --group Glass --key AdaptiveContrast --type bool false
```

Validation uses a private Wayland compositor, real glass panel and clock, dark
and bright app backgrounds, matte bypass, the off switch and idle sample counts.
Repeated partial updates are also checked at 190% scaling. Set
`MONET_CONTRAST_COMPOSE=O2ES` to exercise the OpenGL ES path. The local Intel
OpenGL ES desktop has also been checked with repeated bright/dark backgrounds.
Hardware HDR and
mixed-scale monitors still need separate visual testing.
