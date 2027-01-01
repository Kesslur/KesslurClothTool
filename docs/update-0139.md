# Clothing materials: 0.13.9

Native previews retain authored tangents and tangent handedness. GTA normal maps use their red and green channels with reconstructed depth and authored bump strength. Packed specular maps retain independent intensity masks and alpha gloss; detail normals use their authored tiling and specular-alpha mask. Cloned materials and texture variations preserve these bindings. Thumbnail and native-preview cache versions invalidate older material results.

The channel math was checked against the local CodeWalker shader reference (Common.hlsli NormalMap and BasicPS.hlsl). Lighting and the specular BRDF still use the existing Three.js renderer; conversion from GTA falloff to roughness remains an approximation. This update does not establish 1:1 GTA V Legacy visual parity. Matched game captures and further lighting/shader work remain necessary.

Validation: 97 unit tests passed (5 obsolete DirectX tests skipped). Active WebGL pixel tests cover blue-channel independence, authored bump strength, packed specular masks/intensity/gloss, detail normals, and cloned bindings. Loading tests passed variation-versus-full-build pixel parity, retained geometry, obsolete texture disposal, thumbnail cancellation and visible-row priority. Existing transparency, glass and hair regressions also passed.
