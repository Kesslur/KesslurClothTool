# v0.13.18 — hair highlights and channel-masked decals

Hair materials retain authored packed specular textures instead of discarding them during construction or surface setup. Gloss/intensity channels now reach the same GTA material shader used for other packed specular maps, including cloned hair materials. The underlying Three.js hair BRDF and dye approximation remain approximations.

The decal_dirt shader uses DirtDecalMask (with TextureAlphaMask fallback) to derive coverage from raw texture channels, then applies AlphaScale. Mask textures are sampled as data, avoiding sRGB conversion of coverage values. Diffuse is black, ordinary vertex-opacity multiplication is excluded for this shader, and masks blend even when the texture alpha channel is fully opaque. These semantics follow the local CodeWalker BasicPS.hlsl IsDecal=2 path and BasicShader.cs decal_dirt dispatch. Other decal and opaque palette behavior is retained.

Preview/body/stock metadata and thumbnail appearance caches are versioned so old shader results are refreshed. No source clothing or game files are modified.

GPU tests cover R/G/B/A masks, opacity scaling, absent masks, cloned materials, zero vertex alpha, ordinary opaque materials and authored hair specular. Existing tests cover real GTA hair styles and LODs, cutouts, glass, metal, normal/specular maps and ambient lighting.

This release does not complete 1:1 GTA/FiveM parity. Lossless live-game validation remains pending; the running FiveM test session was not restarted.
