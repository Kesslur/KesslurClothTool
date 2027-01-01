# v0.13.27 — measured poses and ped specular channels

Live Legacy 3889 captures now record the actual animation phase, playback state,
and 17 named skeleton joint positions. The reference helper supports deterministic
front, side and back cameras. It uses ped bone IDs from the local freemode
skeleton; generic entity-name lookup did not expose the ped's joints reliably.

The comparison camera now derives GTA's entity origin from the captured root
joint after posing. The imported model container previously introduced a shared
offset of about 12.6 mm. Front-view residuals across the 17 measured joints are
0.183 mm RMS and at most 0.134 pixels; the independently captured back view is
within 0.156 pixels. These are joint-alignment measurements, not renderer parity
percentages. Meshes, skin weights and saved fitting transforms are unchanged.
Invalid root metadata is rejected before changing the view; legacy reference
metadata without joints keeps its previous behavior.

A developer-only shader probe reads the installed game's FXC files using the
existing CodeWalker library and Windows shader disassembler. Local output stays
under `build/local-game-shaders`; game shader bytecode and disassembly are not
included in the distribution. The game archives are read only.

The local ped deferred shader and ped_alpha forward shader establish a distinct
specular layout: squared red controls intensity and squared green controls gloss.
Those two verified shader names now use this layout rather than generic
specMapIntMask strength and alpha-channel gloss. Generic shaders retain their
existing path. The final specular response still uses Three.js, so correcting
the inputs does not establish exact game BRDF or reflection parity.

Native PNG decoding now uses ImageBitmap with premultiplication and color-space
conversion disabled. This preserves packed normal/specular RGB independently of
alpha, including zero alpha. Diffuse color-space tagging remains on the texture.
Decoded images retain the existing bounded CPU cache and per-model GPU ownership.
Library and stock thumbnails are versioned to refresh the old material output.

GPU tests cover the real PNG-to-GPU path, red strength, green gloss, alpha/blue
independence, cloning, ped_alpha, manual roughness overrides, and generic material
regressions. Live front/back captures, invalid-root checks, texture replacement
parity and disposal, loading/cancellation, hair/glass/metal, and the reported
sheriff badge were checked. The cancellation test now holds obsolete jobs until
scrolling rather than racing a 650 ms preparation timer under load.

Remaining differences include fabric shading, skin response, reflections,
environment lighting and postprocessing. The aligned front cloth region still
has about 17.25/255 mean absolute channel error; it is not pixel-identical. No
universal 1:1 claim is made.
