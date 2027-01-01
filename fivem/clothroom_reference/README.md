# GTA Legacy visual reference

Use on a controlled FiveM test server with the clothing resource installed. The capture setup has been exercised in a local FiveM Legacy build 3889 session. Use the lossless PNG capture described below for image measurements. It uses a local clone of your current freemode character and outfit; it does not change your player outfit or send network events.

1. Copy this resource to the server resources folder and run `ensure clothroom_reference`.
2. In GTA Legacy/FiveM, equip the test clothing and stand outdoors on level ground, away from nearby lights. Disable graphics mods and other camera tools. Use the same game build as the exported pack.
3. Run `/ctreference start`. The fixture holds CLEAR weather at noon, heading 0, idle animation at phase 0.5, and a 33 degree camera.
4. Capture the game screen and copy the `KCT_REFERENCE` JSON line from the F8 console (`/ctreference info` prints it again). Include your graphics settings and location; local lights, reflections, graphics mods and exposure affect appearance. Do not edit or resize the screenshot before pixel comparison.
5. Run `/ctreference stop`. The clone and scripted camera are removed, and this tool releases its local weather and clock overrides. Stop the resource if a script error interrupts the view.

Do not run alongside weather/time controllers when measuring: they can override the fixture. Stopping releases overrides rather than restoring another script's private override state. The original player stays at the original location. The tool does not capture or upload images automatically.

A matching screenshot plus metadata is required to validate game parity. A successful script syntax check or renderer unit test does not validate in-game appearance.

## Lossless local capture

On the isolated localhost test server, install the sibling `clothroom_capture`
resource and the official `citizenfx/screenshot-basic` dependency. Ensure
`screenshot-basic`, `clothroom_reference`, and `clothroom_capture` in that order.
With the reference scene active, run `kctcapture` in F8 and close F8 within
10 seconds. The explicit command saves `captures/reference.png` and its camera,
outfit and pose metadata as `captures/reference.json` inside `clothroom_capture`.
It reports success, rejection, timeout, or file errors in both consoles. The
capture resource writes its own files through `SaveResourceFile`; extra
cross-resource filesystem permissions are unnecessary. Only localhost players
are accepted, and images are never uploaded to an external service.

This path was verified live in Legacy build 3889 on November 18, 2026: a native
1920×1080 PNG matched the recorded resolution. Earlier resized desktop JPEGs
remain unsuitable for pixel-error measurements.

For repeatable angles, use `/ctreference view front`, `right`, `back`, or `left`
while the fixture is active, then capture again after exposure has settled.
Schema 2 metadata records actual animation phase and named root/limb joint
positions. The app comparison helper uses the measured root joint to distinguish
GTA's entity origin from the imported model container.

The fixture now holds both weather types at CLEAR and cloud opacity at zero to remove moving cloud shadows. It saves/restores the previous weather transition and cloud opacity when stopped, and prevents the idle cinematic camera from taking over. Schema 2 also records the final rendered camera and native screen projections. Female tests use face 45 and barefoot shoes by default; `/ctreference component 6 0 0` selects the base high heels. GTA’s heel expression moves rendered vertices without changing the queried bone positions.

For addon clothing, `/ctreference collection 6 collection_name 0 0` selects a
collection-local shoe drawable and texture on the clone. It validates the slot,
collection, drawable and texture before changing the fixture. Schema 2 records
the game's brightness profile value as well as each selected collection/local index.
