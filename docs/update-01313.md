# Game comparison preparation and specular fallback: 0.13.13

Clothing with authored specular masks but no specular texture now uses the reference fallback sample (0.1 in each packed channel) instead of silently falling back to generic material shine. Zero authored intensity disables that contribution. Packed R/G squaring, intensity masks and falloff remain active. Pixel checks cover the textured and missing-texture paths.

The native helper reads CLEAR weather and time sample definitions from the local GTA Legacy archives without modifying them. Noon is selected by its numeric hour, not the sample label or a hardcoded index. Raw HDR lighting values remain intact. The lazy /api/game-lighting-reference endpoint caches these values and invalidates its cache when the game archives change. Actual noon extraction from E:/Grand Theft Auto V Legacy passed. The current warm/neutral/daylight presets are not replaced by raw HDR values: applying those directly to Three.js would not match game exposure or the game lighting pipeline.

The portable app includes reference/clothroom_reference, a controlled local FiveM capture resource. It clones the current freemode outfit, holds CLEAR/noon, uses idle at 50% and a 33 degree camera, and logs camera, model, collection and texture metadata. Stopping removes its clone/camera and releases its clock/weather overrides. Lua syntax was checked; it has not been run in a game session.

Developer tool tools/compare_game_capture.py compares identically sized, aligned game/app captures, optionally inside a clothing region (--roi LEFT TOP RIGHT BOTTOM). It reports pixel differences without rescaling images or claiming universal parity. Originals remain unchanged.

Still unfinished: a matched in-game capture; game-specific BRDF and specialized skin/hair/glass behavior beyond the implemented approximations; environment reflections, local lighting and game post-processing/exposure matching. Exact 1:1 is not achieved or claimed. No GTA or FiveM game process was available for live comparison during this update.
