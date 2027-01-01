# v0.13.28 — authored ped reflectance

The ped and ped_alpha preview materials now honor specularFresnel. Legacy stores
the complement of normal-incidence reflectance; previously every such surface
used Three.js's fixed dielectric value. Missing parameters retain the previous
0.04 reflectance. Other shader families keep their existing material path.
Library and stock thumbnail caches refresh to show the corrected material.

GPU checks cover authored dark/bright reflectance as well as packed RG channels,
zero-alpha data, cloning and manual roughness. The existing material and measured
camera regression checks pass. The recorded front view remains aligned across
17 joints within 0.134 pixels. This is camera alignment, not a shading score.

The developer-only shader probe now accepts explicit shader filenames and writes
a local archive catalog. Inspection of Legacy's directional lighting confirms
that the remaining work includes the game BRDF, directional ambient bounce,
environment reflections, skin's separate scattering pass and postprocessing.
These have not been replaced by speculative equations in this release.
Game-derived shader research files remain under build and are not distributed.

This release is a verified material-parameter correction, not complete 1:1 parity.
