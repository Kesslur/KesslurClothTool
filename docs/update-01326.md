# v0.13.26 — live FiveM daylight reference

The isolated Legacy 3889 server and FiveM session were started and controlled
locally. The first native-size lossless reference is now available at
`tests/artifacts/gta-reference-20261118.png`, with matching camera/outfit/pose
metadata in the adjacent JSON. The PNG is 1920×1080, matching the game-reported
resolution. The reference is the streamed male sheriff accessory and stock white
shorts, outdoors in CLEAR weather at noon.

The capture dependency originally failed because its Node filesystem API could
not write into another resource. The capture now requests a PNG data URI,
validates and decodes it, and writes within its own resource using
`SaveResourceFile`. It retains localhost-only access, adds explicit status/error
messages, rejects overlapping captures and stale callbacks, and allows ten
seconds to close F8. No filesystem security setting was relaxed.

Daylight inspection now derives the noon sun direction from the installed game's
`time.xml` sun roll, converting GTA Z-up to the viewport's Y-up coordinates. The
arc follows [CodeWalker Renderer.cs](https://github.com/dexyfex/CodeWalker/blob/master/CodeWalker/Rendering/Renderer.cs).
Previously it used a fixed studio direction that lit the front of the model
while the captured game scene lit its back and shoulders. Its display exposure
is calibrated to 3.4 for this controlled CLEAR/noon cloth reference. Warm wardrobe
and neutral studio lighting retain their settings. This fixed inspection
exposure does not reproduce dynamic in-game auto-exposure.

The comparison helper now refuses deferred/empty animation tracks before
changing the scene. The developer render loads actual matching animation data
and writes the preview at native game dimensions through the display output,
including sRGB conversion and tone mapping. Original game pixels are preserved.

`tests/artifacts/live-parity-baseline-20261118.json` records capture provenance
and diagnostic fabric-region color means. These are diagnostics, not a parity
percentage: small pose/silhouette offsets, skin shading, specular reflections,
scene-dependent exposure and specialized shaders still differ. Exact 1:1 is
unfinished. No model, texture, game archive, or user project was changed.
