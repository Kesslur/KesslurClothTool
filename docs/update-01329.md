# v0.13.29 — Legacy ped direct lighting

Ped and ped_alpha now use the Legacy direct-light highlight response rather than
Three.js's GGX response. This includes the squared green gloss input, its authored
piecewise exponent mapping, normalized highlight, light/half-vector Fresnel and
view-dependent diffuse energy reduction. Squared red still controls strength;
authored Fresnel still controls normal-incidence reflectance. The common viewport
light-energy scale remains unchanged.

Other material families retain their existing direct lighting. Manual roughness
edits use the previous editable physical-material path. Shadows, packed normal
decoding, transparency and the badge's opaque depth pass are retained. Degenerate
half vectors and zero gloss have defined arithmetic. No DirectX viewport returns.

Against the existing native-size CLEAR/noon Legacy 3889 captures, mean absolute
RGB error over the common nonblack app foreground changes from 18.6297 to 18.5239
at the front, and from 19.8432 to 18.9784 at the back (0–255 channel scale). This is
about 0.6% and 4.4% lower error in these two views, not a universal parity score.
Camera residuals remain below 0.156 pixels across the 17 recorded joints.

An additional ambient-energy change was tested and removed: it worsened the
front view while ambient lighting itself still differs from GTA. Ambient bounce,
reflection sampling, skin scattering and postprocessing remain separate work.
Environment highlights still use the physical-material approximation.

GPU checks cover the known flat-surface highlight, specular channel independence,
Fresnel, clones, manual roughness and generic material regressions. The reported
badge passes nearest-solid-surface checks across five angles with transparency
unchanged. Thumbnail caches refresh to reflect the new shading.
