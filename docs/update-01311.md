# Layered clothing textures: 0.13.11

Native previews now load DiffuseSampler2 and blend its RGBA using the second texture-coordinate channel. Primary-map transforms do not move this independent layer. When a second coordinate channel is absent, the preview falls back to the primary coordinates. The extra vertex attribute aliases existing UV buffers, avoiding a second allocation. Shared texture reuse, material cloning, disposal and texture-only updates preserve the layer. Native/model/body and thumbnail caches invalidate older results.

WebGL pixel tests cover independent UVs, opaque and transparent overlay pixels, cloned materials, and existing authored transform, normal, packed specular and detail-normal behavior. A backend fixture verifies separate primary/secondary image resolution. Source game-material and loading tests do not establish pixel parity with an actual GTA capture.

GTA V Legacy remains the target. Lighting, specialized shader behavior and a matched in-game comparison remain outstanding. No exact 1:1 claim is made.
