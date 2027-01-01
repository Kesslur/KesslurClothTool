# v0.13.30 — Legacy lighting and render expressions

The GTA Legacy clear-noon inspection preset now reads the installed game's
filmic curve, color correction, sky colors, ambient wrap and ped occlusion
strength. Native diffuse maps use Legacy's squared color response in this preset.
All native material paths initialize these settings on their first draw.
Warm wardrobe and neutral inspection retain their existing display settings.

Ped skin receives selective, depth-aware screen diffusion. Fabric and transparent
cutouts remain separate. An ambient-only pass supplies depth-based occlusion;
the final display transform runs once after composition. Targets are reused,
resized and disposed, and interrupted auxiliary passes restore scene state.
These additional passes run only in the Legacy inspection preset. Outdoor
reflection lighting replaces the studio softboxes in that preset.

The common normal_spec material now uses the independently checked Legacy
highlight equation in Legacy inspection: squared red/green and linear blue
strength masks, alpha gloss, authored intensity and Fresnel. Edited roughness
continues to use the editable physical-material path.

High heels use the native female shoe-expression selector extracted from local
creature/shop metadata. Rendered skin, CPU picking vertices, rigid props, skeleton
display and linked cloth share the lift while queried animation bones remain
unchanged. The game metadata control retains adjustable heel height. A live four-height
FiveM fixture confirms the expression amount scales the lift; imported collection
variation metadata supplies its authored amount. Imported shoe expressions follow their own resource and explicit shop
collection links. Addon copies retain that behavior even when not equipped first;
an explicit user override takes precedence. Decoding is cached, and unrelated
clothing keeps its existing preview-cache keys. No source game archives are modified.
Stock shoe profiles also read the amount from each drawable's variation metadata;
an expression selector with a zero amount no longer lifts flat shoes.

Controlled FiveM Legacy 3889 comparisons use matching native-size cameras,
outfits, idle phase and 17 joints. The female clear-noon comparisons reduce
common foreground mean absolute RGB error from 25.64 to 22.96 (front), 22.92 to
16.26 (right), 20.57 to 16.58 (back), and 18.07 to 16.26 (left), on the 0–255
channel scale. This comparison switches the new lighting path against the
previous lighting path with otherwise matching geometry; it is not a universal
parity percentage. Joint projection residuals stay below 0.33 pixels.

Independent GPU checks verify the filmic transform within one output channel
level, normal_spec channel handling and highlight magnitude, repeated heel
transitions and CPU/palette agreement. The intended male fabric fixture is
unchanged by selective skin diffusion. Repeated render-target resizing shows
no resource growth, and an injected auxiliary-pass exception restores state.

Exact game rendering parity is still not established. The outdoor reflection
environment lacks the game's surrounding geometry and uses different filtering;
ambient bounce and automatic exposure are not identical. Skin diffusion and AO
are approximations, and other shader families retain existing approximations.
Live export checks also found and fixed incorrect drawable-type and texture-race
registration: racial `_r` models now emit their actual type, and each texture
keeps its race ID, including Korean maps. `_m` names are preserved too. The
installed game confirms the base heel uses type mask 17 and white texture ID 1.

Game graphics settings, local lights, weather and time also affect appearance.
The fixed Legacy preset is a reproducible inspection condition, not a recreation
of every server's lighting. No custom DirectX viewport has been restored.

Model and stock thumbnail cache versions advance to refresh changed materials.
Game-derived research dumps and local test captures are not included in releases.
