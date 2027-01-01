# Local studio expansion — v0.6

Authoritative source: KesslurCloth. The older ClothTool folder is read-only
history. The user's project 9f130761-306f-4180-b3e8-dd18cc345dbb retains zero
library items after removal of the 27 custom garments. Do not restore them.
The portable ZIP excludes projects, source game archives and extracted assets.

Implemented local workflows:

- Native material/shader parameters and embedded images; generated surface maps.
- Editable texture layers, fabric/patch/text/image/paint, model placement and seam
  projection, UV guides and layered PSD export.
- Selection/transforms, relaxation/pinch/sculpting, skin painting, automatic
  initial rigging/fitting, merge/repair and approximate pose clipping checks.
- Existing YLD linking, control-point simulation, wind and approximate collision.
- Tattoo and facial-overlay authoring with native collection/YTD output.
- Native custom-ped intake/builds and experimental mesh-to-ped conversion.
- Local FBX/DAE/STL/PLY/OBJ+MTL and GLB/glTF intake; optional local Blender for BLEND.
- Legacy/Enhanced native roundtrips and build edition selection.
- Texture/UV optimization and atlases, props, heel/hair expressions, shop labels,
  prices/audio, garment pairings, alternatives and shared saved outfit presets.
- Build plans, collection/stream splitting, original-slot replacement and audits.
- General undo/redo, persistent project/garment/colour history and local backups.
- Bulk names/tags/types/order, saved filters, recovery, comparisons and PNG batches.
- Local image/model edit folders and optional Blender export link.
- Resizable/focused workspace, linked preview window and projectless Quick Look.
- Expanded FiveM menu: thumbnails, outfits, alternatives, tattoos and loaded checks.

Verification completed:

- 29 unittest regressions pass.
- studio_native_smoke: genuine material/embedded edits, rigging/fitting, repair,
  Legacy/Enhanced YDD/YTD, native prop registration.
- studio_data_smoke: PSD, history, interrupted editor saves, real YLD roundtrip,
  native tattoo/overlay output, custom-ped body partitioning/YFT, expression RBF,
  and split-resource dependencies.
- studio_ui_smoke: real layers/PSD/reopen, surface maps, bulk edits, undo/redo,
  save/reload/history, shared outfits/alternatives/shop-label/thumbnail export,
  linked preview and no external requests/browser errors.
- preview_modules_smoke: all five extra loaders and pinned/windy cloth behavior.
- native_smoke and features_smoke: real default characters, clips, RAR imports,
  native exports, body choices, isolated rotation, thumbnails and room materials.
- menu_smoke: props/alternatives/outfit/tattoo/health callback wiring (mock natives).
- release_smoke: actual portable v0.6 executable, bundled WASM optimizer/LOD,
  stock DLC/props, real wardrobe and empty migrated user project.
- release_studio_smoke: shipped material inspection, NumPy skin transfer and
  compiled Enhanced-native export.

Practical boundaries remain explicit in README and the UI: automatic rigging,
custom-ped partitioning, cloth physics, clipping and expression previews are
approximations. Existing YLD data is linked; creating new cloth constraints,
head-blend sliders and native YCD authoring are not implemented. Pairings are
applied in the Clothroom menu, not globally in other appearance frameworks.
Optional Blender integration and the actual FiveM runtime have not been run
here. Native roundtrips and mocked NUI checks do not establish in-game parity
with Durty Cloth Tool. Never claim full DCT equivalence.

## v0.7 follow-up

Latest portable release: dist/Clothroom-v0.7. Runtime URL is in that folder's
workspace/runtime.json. The user project still contains zero custom garments.
The library now uses ~43% width and a thumbnail grid/list, with tools in a menu
and settings in a closable drawer over the model stage. tests/catalog_layout_smoke.py
checks 400 disposable items, filtering, scrolling, card preview/edit and drawers.

Female defaults: uppr15/lowr15/feet5. Body options now derive from the full local
stock catalog, including official DLC and 17 component/prop categories. Props
use existing stock preview handling; dropdown selections remain per gender.
Arms default 45 degrees down; poseConvention2 migrates old slider directions.
Visible footwear geometry is grounded against the local room floor. Hair uses
cutout alpha, corrected UV orientation, neutral preview tint from the packed
strand channel, reduced surface maps and a user hair colour. This remains an
approximation of native hair shading, rather than GTA shader equivalence.

tests/appearance_smoke.py and 29 unittest regressions passed. The real v0.7
executable passed female defaults/options, rotated A-pose, library/drawer, empty
user project and ZIP cleanliness checks. The final scene.js static asset was
synchronized into the distribution and ZIP; its ZIP bytes match source.
The prior auto-review usage failure cleared, and packaging subsequently passed.

## v0.7.1 follow-up

Updated existing dist/Clothroom-v0.7 installation in place; API/header version
0.7.1. Same user address http://127.0.0.1:63102/ and unchanged project.
Room cache10 is wardrobe-world coordinates. room_geometry.py bakes transforms,
clips shared MLO shells to wardrobe bounds, prunes unused textures and closes
the screen-left opening (positive world X) with the original GTA door mesh.
A small backing enclosure prevents gaps at trimmed boundaries. Triangle count
50776 -> 47233 including the closed door/enclosure. Camera max distance3.1,
centered frame; custom right-drag vertical only, bounded target .15..2.15.
Left model rotation remains independent. Add dialog has wardrobe/files/folder/
archive; sample shortcuts removed. Folder button uses recursive existing intake.

wardrobe_navigation_smoke.py passed real geometry bounds, door visibility,
wheel limit, constrained pan, independent rotation and actual nested-folder
OBJ imports. Unittest suite passed (29 run, one optional fixture skipped).
Actual executable verified enclosed room, import UI, unchanged project and ZIP.

Builder now preserves existing workspace in place and removes binary staging.
IMPORTANT: stop all Clothroom processes using this exact installation before
replacing binaries; runtime.json may name just one of several copies. The prior
update first hit a Windows lock from another copy and then succeeded after
closing that exact executable's remaining process. Do not stop unrelated apps.
