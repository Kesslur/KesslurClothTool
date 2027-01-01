# Lighting and shader response: 0.13.12

Native clothing and ped materials now use Colour0 red/green as separate natural/artificial ambient-light factors rather than ignoring them or multiplying them into the paint color. Byte channels are normalized. The shader applies the selected ambient factor to indirect diffuse lighting, leaving direct lighting and unrelated blue-channel data unchanged. Comparison material clones retain these bindings. Missing vertex colors retain the prior lighting behavior.

Warm wardrobe uses an approximate 80% artificial/20% natural ambient mix. Neutral inspection and the new Daylight clothing inspection preset use natural ambient. Daylight provides a cool sky, muted ground bounce and a warm directional key with reduced rim/reflection fill. Outdoor floor shadows remain available when the wardrobe room is hidden. These are controlled inspection lighting presets, not extracted GTA time/weather conditions.

Always-on emissive shader variants now add their textured diffuse color as emission; they stay colored without external lights. Night-only variants remain outside this change because the viewer does not yet have a game-time lighting model.

WebGL pixel tests cover separate ambient masks, half-strength byte values, unchanged direct light, unrelated channel independence, cloning, emissive color in darkness, and prior normal/specular/layer/UV behavior. Further verification uses real sheriff accessories, alpha/glass/hair regressions and texture-change geometry/pixel parity.

The current lighting and BRDF still use Three.js. This implements additional GTA material semantics but is not full 1:1 game shader/lighting parity. A matched in-game capture has not yet been acquired.
