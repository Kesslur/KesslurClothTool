# Authored clothing texture placement: 0.13.10

The native material renderer now honors GTA globalAnimUV0/globalAnimUV1 rows for diffuse, normal and packed specular textures. The transform runs in the vertex shader before each map transform. It preserves authored scale, offset and rotation without modifying shared texture objects or stored mesh UVs. Materials with no authored transform keep their existing coordinates. Cloned preview materials preserve the transform. Thumbnail cache versions invalidate earlier pictures.

Active WebGL pixel checks verify that an authored UV offset selects the correct color, cloning preserves the result, and another material using the same texture remains unchanged. Existing packed shine, detail normal, bump-strength and tangent tests passed.

Still outstanding for exact GTA V Legacy matching: the renderer retains Three.js lighting and specular BRDF; game time/weather lighting and specialized shader behavior require further work and matched in-game reference captures. CodeWalker provides a useful local shader reference, not proof of exact game output. No custom DirectX renderer was reintroduced.
