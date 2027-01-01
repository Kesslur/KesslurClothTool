# Feature audit and documentation review — 17 November 2026

This is a source audit, not a claim of Durty Cloth Tool parity. Available means a usable implementation exists; Partial means narrower scope or material limitations; Missing means no matching workflow was found. Individual features have not all been manually retested during this audit.

Reviewed the public index and the structure of all 73 indexed pages; focused reading on optimization, model/texture tools, skin data, physics, build constraints and visual exports. License, setup and marketing pages are reference context, not product instructions. Raw reference pages remain internal build research.

## Complete comparison

| Requested option | Our status | Evidence | Practical scope / gap |
|---|---|---|---|
| 3D Preview | Available | [app/scene.js](../app/scene.js) | Real GTA character and clothing preview; WebGL in standalone WebView2. |
| In-game Clothing Inspector | Available | [fivem/clothroom_inspector](../fivem/clothroom_inspector) | Exported inspector resource; requires a running FiveM server. |
| Clothing materials | Available | [app/materials.js](../app/materials.js) | Native shader parameters and embedded texture editing; not full GTA renderer parity. |
| Live colours and effects | Partial | [app/materials.js](../app/materials.js) | Tint/material controls exist; not all game timecycle and shader effects. |
| Live Texture Editing | Available | [app/workflows.js](../app/workflows.js) | Local edit folder and file watcher. |
| Cloth physics & wind | Partial | [app/cloth_physics.js](../app/cloth_physics.js) | YLD-based preview with wind; approximate simulation and body capsules. |
| Body Presets & ped profiles | Partial | [app/features.js](../app/features.js) | Per-gender body settings and custom peds; no complete portable named profile system. |
| Textured wireframe | Available | [app/inspection.js](../app/inspection.js) | Preview inspection modes. |
| Outfit on the Ped | Available | [app/outfits.js](../app/outfits.js) | Multiple pieces, pinned clothing and saved outfits. |
| 3D tattoo placement | Partial | [app/tattoos.js](../app/tattoos.js) | Interactive placement and UV-based overlays; no claim of identical projection tooling. |
| Quick Look | Available | [app/workflows.js](../app/workflows.js) | Separate model preview without adding it to the active wardrobe. |
| Menyoo outfit import | Missing | [app/outfits.js](../app/outfits.js) | Saved app outfits exist; no Menyoo XML importer found. |
| Custom animations | Available | [app/animation_library.js](../app/animation_library.js) | Installed-game animation library and imported clips. |
| Skin-tone overlays | Partial | [app/skin_matching.js](../app/skin_matching.js) | Approximate colour matching and facial overlays; not complete authored skin-tone blend data composition. |
| Hats & high heels | Partial | [app/metadata.js](../app/metadata.js) | Prop attachment and heel metadata; individual game behaviour still needs validation. |
| GTA V cloth options | Partial | [app/metadata.js](../app/metadata.js) | Several flags/audio/alternate settings; not every engine behaviour is exposed or faithfully simulated. |
| Dockable workspace | Missing | [app/experience.js](../app/experience.js) | Resizable fixed columns and layout presets, not arbitrary dockable panels. |
| Cached hover previews | Partial | [app/catalog.js](../app/catalog.js) | Persistent thumbnails and next-item preparation; no dedicated animated hover-preview system. |
| Reduce body clipping in preview | Partial | [app/features.js](../app/features.js) | Body variants, covered-part visibility and fit tools; not automatic reliable geometric clipping elimination. |
| Detachable preview tools | Partial | [app/workflows.js](../app/workflows.js) | Linked separate preview window; individual tool panels cannot be torn off. |
| Custom addon peds | Partial | [app/peds.js](../app/peds.js) | Custom ped preview/import workflow; not complete arbitrary addon-ped game packaging parity. |
| Mass import | Available | [app/import_feedback.js](../app/import_feedback.js) | Folders, archives and resource intake with whole-job progress. |
| Auto data resolving | Partial | [pack_tools.py](../pack_tools.py) | Filename/resource/gender/category inference and fit review; metadata coverage is limited. |
| Duplicate review on import | Partial | [app/import_feedback.js](../app/import_feedback.js) | Automatic duplicate skipping; no full keep/skip/merge variation comparison workflow. |
| Filters & tags | Available | [app/workflows.js](../app/workflows.js) | Search, categories, genders, favourites, tags and saved filters. |
| Bulk metadata edit | Partial | [app/workspace.js](../app/workspace.js) | Bulk names, categories and tags; most game/shop metadata remains individual. |
| Reorder & bulk rename | Available | [app/workspace.js](../app/workspace.js) | Selection rename and order controls. |
| Import built resources | Available | [pack_tools.py](../pack_tools.py) | Existing resource metadata and streamed files retained. |
| Embedded textures | Available | [app/materials.js](../app/materials.js) | Inspect, replace, rename, remove and export embedded images. |
| Recolour textures | Available | [app/texture_studio.js](../app/texture_studio.js) | Texture painting and colour changes. |
| Texture Studio | Available | [app/texture_studio.js](../app/texture_studio.js) | Layers, images, paint and export; feature depth differs. |
| Model Studio (Experimental) | Partial | [app/model_studio.js](../app/model_studio.js) | Local geometry, fit and rig editing; experimental conversion. |
| Shop metadata | Partial | [app/metadata.js](../app/metadata.js) | Individual shop fields and generated metadata; not exhaustive game shop semantics. |
| YLD XML support | Partial | [cloth_physics.py](../cloth_physics.py) | XML decode intermediates exist; dedicated direct .yld.xml intake is not established. |
| Placeholder IDs | Missing | [pack_builder.py](../pack_builder.py) | No deliberate dummy drawable/prop slot authoring workflow found. |
| Tattoo designs & overlays | Available | [app/tattoos.js](../app/tattoos.js) | Image drops, saved library and overlay collection export. |
| Integrated search | Partial | [app/catalog.js](../app/catalog.js) | Wardrobe and animation searches; no single global action/settings search. |
| Command palette | Missing | [app/main.js](../app/main.js) | No searchable global command launcher found. |
| Custom shortcuts | Missing | [app/main.js](../app/main.js) | Fixed shortcuts exist; no keybinding editor. |
| 14+ languages | Missing | [app/index.html](../app/index.html) | English UI; no translation catalogs or language selector found. |
| Editor state memory | Available | [workspace_preferences.py](../workspace_preferences.py) | Layout, camera and editor state persistence. |
| Duplicate clothing and props | Available | [app/workspace.js](../app/workspace.js) | Duplicate selected items with independent IDs. |
| Cloth Analysis | Partial | [pack_review.py](../pack_review.py) | Native mesh, texture and pack findings; fewer diagnostic rules. |
| Error List fixes | Available | [app/export_wizard.js](../app/export_wizard.js) | Grouped issue cards, original/fixed review, individual and batch fixes. |
| Ignored findings | Available | [app/export_wizard.js](../app/export_wizard.js) | Ignore and restore findings, respected by batch repair. |
| Wasted UV validation | Missing | [native_tools.py](../native_tools.py) | Atlas bounds exist; no complete wasted-area detection/reclaim rule. |
| Texture Optimizer | Partial | [texture_tools.py](../texture_tools.py) | Bulk size/compression/mips; protected maps now preserved. No role-specific plan grid or full channel-aware resampling. |
| Compare textures | Available | [app/workspace.js](../app/workspace.js) | Side-by-side image comparison and zoom. |
| UV crop & remap | Partial | [native_tools.py](../native_tools.py) | Basic shared atlas remapping; not a safe whole-family crop/island-repacking system. |
| Rig repairs | Partial | [app/model_studio.js](../app/model_studio.js) | Weights/binding and repair tools; no guarantee for every rig format. |
| Fit & combine in 3D | Partial | [app/model_studio.js](../app/model_studio.js) | Fit/transform/combine operations; limited automatic garment fitting. |
| Check clipping in poses | Partial | [app/intersections.js](../app/intersections.js) | Pose and intersection inspection, not exhaustive motion validation. |
| Model Optimizer | Partial | [native_tools.py](../native_tools.py) | Mesh reduction and LOD generation; authored smaller LODs retained; cloth topology protected. Fewer controls and bulk planning options. |
| Map Generator | Partial | [studio_native.py](../studio_native.py) | Diffuse-derived normal/specular baselines; not artist-authored maps or universal channel-safe results. |
| Find duplicates | Partial | [pack_tools.py](../pack_tools.py) | Content duplicate reporting; no complete visual choose-kept-copy/merge-variations tool. |
| Thumbnail Generator | Available | [app/catalog.js](../app/catalog.js) | Persistent generated previews and visual exports. |
| FiveM limit check | Partial | [pack_review.py](../pack_review.py) | Known collection, texture and file checks; not runtime/server certification. |
| Diagnostics panes | Partial | [app/inspection.js](../app/inspection.js) | Inspection reports and console performance timings; no unified dockable diagnostics workspace. |
| Project Logs | Partial | [server.py](../server.py) | Local application logs; no complete searchable/exportable in-app project log pane. |
| Performance at scale | Partial | [app/preview_companions.js](../app/preview_companions.js) | Virtualized library, bounded caches, shared decoding and idle preparation; improvement remains measurable work, not a completed feature. |
| Build Project | Available | [build_services.py](../build_services.py) | Native resource and portable project build pipelines. |
| FiveM Enhanced | Partial | [build_services.py](../build_services.py) | Experimental conversion and build targets; no server validation supplied. |
| Resource splitting | Available | [pack_builder.py](../pack_builder.py) | Collection/category and stream-size splitting. |
| Singleplayer splitting | Missing | [pack_builder.py](../pack_builder.py) | No complete singleplayer DLC/RPF split builder. |
| Pack replacements | Available | [app/metadata.js](../app/metadata.js) | Original-slot replacement mode with its inherent slot restrictions. |
| Escrow clothing | Missing | [build_services.py](../build_services.py) | No escrow encryption/authoring or decryption. Retaining opaque source files is not escrow editing support. |
| Project History | Available | [project_history.py](../project_history.py) | Snapshots and project/item/variation recovery. |
| Backups & recovery | Available | [project_history.py](../project_history.py) | Restore points and exact-content missing-file recovery. |
| Import & export | Partial | [server.py](../server.py) | Many native/model/image/archive formats; no promise of proprietary DCT package compatibility. |
| GLB export | Available | [app/scene.js](../app/scene.js) | Preview model scene export. |
| Cloth image generation | Available | [app/workspace.js](../app/workspace.js) | Rendered clothing images and ZIP export. |
| Themes & settings | Partial | [app/experience.js](../app/experience.js) | Presentation and workspace settings; no broad named theme gallery or full localization settings. |

## Changes applied from this review

- Generic texture optimization only resamples ordinary diffuse images. Packed, normal, specular, palette, lookup, blend and unknown maps are copied byte-for-byte with preserved reasons. These maps may still need manual optimization.
- Embedded image cleanup is opt-in; the default retains images that companions might reference.
- Rectangular textures shrink both axes together. Unsupported NPOT layouts are preserved and reported rather than stretched.
- Existing lower LODs survive when a generated replacement would increase vertex or triangle count.
- Linked physics and native cloth control vertices block geometry reduction. Export repair can still process textures.
- README now describes the standalone WebView2 application accurately.

## Next improvements worth building

1. A per-texture Current/Proposed plan with previews, include/exclude controls, role-specific settings and measurable byte savings.
2. Correct channel-aware normal/specular filtering and cutout mip alpha coverage; avoid blanket image compression rules.
3. Transactional UV crop/island packing across all variations, embedded maps and companions, with exclusions for tiled and skin-tone data.
4. Interactive duplicate comparison and variation merging, then Menyoo import and reusable ped/body profiles.
5. Configurable shortcuts, command palette and translations; dockable tools after the core workflows are stable.

The documented 30k/15k/7.5k triangle defaults are DCT product guidance, not universal GTA limits. Existing project budgets were not silently replaced. Physics and optimized assets still need target-game validation. No FiveM server was available.

## Sources

- [Public documentation index](https://docs.gta.clothing/llms.txt)
- [Optimizing clothes](https://docs.gta.clothing/basics/essential-knowledge/optimizing-clothes)
- [Texture optimizer](https://docs.gta.clothing/basics/essential-knowledge/texture-optimizer)
- [Model optimizer](https://docs.gta.clothing/basics/essential-knowledge/model-optimizer)
- [Skin tone data](https://docs.gta.clothing/game-mechanics/skin-tone-data)
- [YLD physics](https://docs.gta.clothing/game-mechanics/mesh-physics-yld)
