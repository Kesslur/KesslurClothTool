# v0.13.17 — native ambient lighting

Daylight inspection now evaluates the authored natural and artificial ambient
hemispheres separately. Each uses its own vertex-color mask. Directional ambient
is added without those masks, following the local CodeWalker Common.hlsli
GlobalLighting/AmbientLight reference. This replaces multiplying all indirect
diffuse lighting by one blended mask. Native ambient uses the same exposure
normalization as the renderer's direct Lambert response. Studio presets retain
their previous behavior; this change is active in Daylight inspection.

GPU tests verify upward/downward normals, additive masks, unmasked directional
ambient, cloned materials and live switching back to studio lighting. Existing
normal, detail, packed specular, UV, opacity and emission checks remain.

The developer reference alignment helper uses captured FOV, aspect ratio,
entity-relative camera position and the exact animation dictionary and phase.
It rejects missing clips, incompatible character gender and rolled cameras.
These checks establish the coordinate mapping, not a pixel-perfect visual match.

An optional local FiveM capture resource was prepared against the official
citizenfx/screenshot-basic dependency at commit
5e89d4afb3e28b490344e84b5e2b5ac8cc5d9c75. It requests PNG only after an explicit
local command and saves within its own captures folder. It has not been verified
live. Automatic approval review blocked restarting the local test server and
separately blocked creating/running a comparison-render utility; both rejections
gave only “blocked by policy.” Those actions were not retried through another
mechanism. The older resized JPEG remains unsuitable for pixel-exact metrics.

Exact GTA/FiveM 1:1 rendering remains unfinished. BRDF, reflection, shadow,
exposure and game postprocessing differences still require aligned lossless
captures and further validation. No native-size capture or parity percentage is
claimed for this release.
