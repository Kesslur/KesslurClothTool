# KesslurClothTool

An original, local Windows clothing app with genuine GTA V male/female freemode previews, game animations, native clothing and texture editing, compressed-pack imports and FiveM pack builds. No account, activation, subscription, telemetry, cloud storage or runtime internet dependency.

## Start the app

1. On Windows 10 or 11 x64 with a WebGL 2-capable GPU, install the x64 Microsoft Edge WebView2 Evergreen Runtime. Extract **KesslurClothTool-Windows.zip** completely. See [prerequisites](PREREQUISITES.txt).
2. Open the extracted **KesslurClothTool** folder and double-click **KesslurClothTool.exe**.
3. Confirm the suggested `workspace` folder beside the executable, or choose another folder for imports, caches and other working files. The app remembers your choice beside the executable and asks again if that folder is unavailable. Use `--choose-workspace` to change the remembered folder. Select your original workspace to reopen projects that reference its assets. To launch into a known working folder, pass `--workspace "path"`. The optional `--browser` and `--no-browser` modes require that argument.

Keep the whole folder together, including `_internal`. The executable bundles Python and the asset decoder's .NET runtime; users do not need to install those development tools.

The desktop window starts maximized and uses its own minimize, restore and close buttons. The **Getting started** guide is in the clothing library.

The first character preview automatically detects a local **GTA V Legacy** installation and caches the genuine `mp_m_freemode_01` and `mp_f_freemode_01` assets and selected animation clips. This may take a little time on the first run. Game archives are only read. Models, textures and game keys are not downloaded. The distribution ZIP does not contain the extracted game assets or your projects.

Stock characters and the wardrobe room come from Legacy. Native YDD/YTD/YFT intake detects either edition; build settings can write Legacy, Enhanced or both. Enhanced conversion remains experimental and has native round-trip coverage rather than an in-game certification.

If automatic detection cannot find the game, start:

```
KesslurClothTool.exe --game "D:\Your GTA V Legacy Folder"
```

For a headless server without opening a browser:

```
KesslurClothTool.exe --no-browser --port 8765 --workspace "D:\KesslurWorkspace"
```

## Import, equip and edit

For a GTA VI SixNG pedestrian export, use **Import folder** and choose the export root. To import a smaller batch, choose **Clothing**, **Peds**, **Assembled Ped Samples**, or a model subfolder. Keep **Catalog** and **Ped Texture DDS** in their original locations under the export root. ClothTool uses the catalog's primary drawable GLBs and resolves shared color and normal maps by hash. Click **Use** on an assembled ped to load it as the preview character. The reader uses the exported GLBs and DDS files. Raw Xbox resources and wardrobe records require conversion or assembly in SixNG first.

Import self-contained UnityFS `.bundle` files using **Import model** or include them in a folder or archive. The reader supports inline type trees in serialized file version 23. ClothTool creates one GLB per triangle mesh, applies the renderer’s prefab transform hierarchy, and carries over standard base-color and normal texture bindings when available. When the prefab supplies no rotation and both the garment bounds and bind pose indicate Z-up geometry, ClothTool turns the mesh upright. Use **Rig imported mesh for GTA** to bind imported clothing to the GTA freemode rig. Bundle files are limited to 256 MiB.

1. Click **Import clothing** in an empty library or **+ Import** once it contains clothing. Use **Import archive**, **Import model**, or **Import folder**. Use Ctrl-click to select multiple files or folders in the Windows pickers. Keep loose models and their companion textures and material files together. Dragging files or folders into the workspace also works.
2. Find clothing with Search and the gender and category filters. Categories follow the GTA component and prop slots, with separate entries for Tops, Arms / torso, Neck accessories, Undershirts, Earrings, Watches and Bracelets.
3. Click a tile to edit it, or use **Equip**, **Unequip**, and **Remove** on the tile. The outfit strip shows what is worn and lets you select, pin, or unequip pieces. Use **Duplicate for female** or **Duplicate for male** in Clothing settings to create a separate item for the other character. Check the fit on that character before exporting.
4. Choose a texture variation, replace its image, or use **Paint / add logo**. The texture viewer shows the full image. Variation edits are kept separately. Use the fit controls or the shape brush for model adjustments.
5. Use **Arms out** for a static pose, or **Idle**, **Walk**, or **Run** to check movement. The playback toolbar offers **0.5×**, **1×**, and **1.5×** speed presets. The **Character** tab switches default peds and offers GTA wardrobe items, additional animations and saved outfits.

The import dialog's **Advanced library actions** section contains **Last import report**. The report shows skipped or failed files and why they were skipped. You can switch animations or default characters while a clothing pack imports.

Drag model cards before or after other cards in Grid or List view to set their library order. When a move changes the order within an editable drawable group, the app updates that group's drawable numbers.

## Preview controls and loading

| Action | Mouse | Keyboard |
| --- | --- | --- |
| Turn the model | Left-drag | Left and Right arrows |
| Move vertically | Right-drag | Up and Down arrows |
| Zoom the camera | Scroll | + and − |

Focus the preview to use camera shortcuts. Ctrl+Plus and Ctrl+Minus resize the app interface and briefly show the current percentage. Use **Views → Frame** to return to the head-on framing. **Focus** frames the selected clothing and The preview starts in Studio with a seamless blue backdrop and floor shadow. Use **Room** to load the wardrobe on demand and switch between it and Studio. **Warm wardrobe** is the default lighting. **Neutral clothing inspection** and **GTA Legacy · clear noon** are also available. For the outdoor clear-noon look, turn Room off.

The motion buttons show male or female previews for the active character. They respect the system reduced-motion preference. On Windows 11, change **Settings → Accessibility → Visual effects → Animation effects**.

Thumbnail generation continues in the background. The library shows the model count and remaining thumbnail count, which turns green at zero. Visible clothing gets priority, then the selected gender and category are completed before the rest of the library. Equipping a piece takes priority and starts preloading its texture variations once the model is ready. Recently worn items and generated thumbnails can reuse local caches.

## Review and export

Click **Export pack** to review the pack, then choose FiveM or a portable **Project ZIP**. Use **Check models & textures** for a deeper scan. Findings are grouped by category, with **More details** on individual items. The duplicate checker includes unassigned clothing. **Review & fix** opens a side-by-side comparison with a **Back** control to return to the findings.

**Fix recommended issues** waits for an active inspection to finish so it can work from the complete findings. The bulk repair shows progress and offers a **Cancel** button. You can also review and apply one proposal at a time, ignore findings, or continue to export.

Existing FiveM resources retain their filenames, resource boundaries and metadata. Edits to native models and diffuse texture variations are compiled into the affected files during export. Loose native clothing can be registered into new freemode addon collections with generated YMT and shop metadata. New generated collections default to 128 drawables per category and gender; build settings allow 1–255. Large stream resources can also split by size, with their load order included.

Exports include `INSTALL.txt`, `load-order.cfg`, `pack-report.json` and `external-dependencies.txt`. Explicit dependencies between imported resources are ordered automatically; external dependencies must be installed separately. New collections sort by gender, component and original file number, with **Move earlier / Move later** overrides. Existing resources retain their drawable indices. Copy the generated resource folders into your FiveM server resources and add the listed `ensure` lines to `server.cfg`.

## Editing capabilities

- Actual Michael’s wardrobe geometry, textures, shelves and room props extracted locally from GTA V. Studio toggle remains available. Game assets are cached locally and excluded from distribution.
- Recursive loose-folder/nested-resource intake; automatic category, number and texture-variation grouping. Unmarked gender follows the current character and is flagged by pack checks.
- Pack health report, shared-content review, source-order controls and dependency-aware resource load order. Literal manifest dependencies are read without executing Lua; dynamically computed dependencies cannot be inferred.
- Saved outfit combinations and PNG preview pictures from the character panel.
- Default ped body variants (arms/torso, legs, feet, face and hair), hidden base parts and fit-check arm/elbow posing, saved separately per gender. Body profiles can be saved per garment. Native custom-ped projects are a separate experimental workflow.
- Left-drag turns the model and worn clothing while the room and camera remain fixed. Scroll zooms, right-drag pans, and the automatic turn option rotates the model.
- Wardrobe normal maps, specular-derived roughness, original vertex-light approximations, higher-resolution texture selection, anisotropic filtering, soft overhead shadows and local reflection lighting. Warm wardrobe and neutral inspection lighting are selectable. The static preview redraws on changes; animated clips continue rendering.
- Genuine male and female freemode characters, each with its original 128-bone skeleton; no mannequin substitute.
- Locally sampled GTA idle, walking, running, waving and nightclub dance clips.
- Native Legacy YDD model preview and native YTD diffuse texture decoding.
- Model replacement, fitting transforms, real mesh brushes, duplication, names, search, type filters and outfit visibility.
- Compatible weighted clothing attaches to the chosen ped skeleton by stable GTA bone ID, with bone-name fallback for imported rigs. Model studio also provides initial nearest-body skin transfer for unweighted meshes; inspect the result in motion.
- Original texture previews, native variation selection, image replacement, fabric tinting and painting. PNG, JPEG, WebP and supported DDS images are accepted; DDS painting needs an image-format replacement.
- Paint brush size/colour, fill, undo, centred logos and lettering, PNG download and local application to the model.
- Native YDD mesh/fit export and native YTD texture export with generated mipmaps. Native output is reloaded by the engine after compilation.
- New ordinary freemode addon-component collections with YMT registration, preserved textures and generated clothing catalogs.
- GLB/glTF/OBJ imports for preview/editing, and GLB export. Import glTF companion `.bin` and image files alongside the model. OBJ/MTL companion materials are supported. FBX, PSK, DAE, STL and PLY also load locally. Import PSK base-color images alongside the mesh, using material names or matching Unreal texture names such as `MI_Vest` and `T_Vest_B.png`. PSK imports geometry and material slots for GTA auto-rigging. A separately installed Blender enables headless BLEND imports.
- For a PSK vest with separate shoulder panels, choose **Vest / armor** and **Rigid PSK armor** in the rig dialog. The fitter uses the source weights to identify the panels, then binds the plates to the stock GTA spine and upper arms. Include matching `_N` and `_ORM` images alongside the base color to compile GTA normal and specular maps.
- Custom rigged GLB/glTF characters and their included animation clips.
- Direct ZIP, 7z and RAR intake, including FiveM paths such as `[male]` and `[female]`. ZIP uses the bundled Python library; 7z/RAR use Windows' local libarchive/tar utility. No installed WinRAR or 7-Zip account/license is needed.

## In-game dressing room

A separate `clothroom_inspector` resource is included in FiveM exports. Open it with **`/clothroom`**.

The menu supports male/female local preview characters, clothing categories, loaded collections, next/previous styles, texture variations and emote buttons. Newly generated packs include named catalog entries for quick selection. A camera follows the preview ped while the menu is open. Escape closes the menu.

Additional commands remain available:

- `/ctped male` or `/ctped female`: create a local freemode preview ped.
- `/ctwear slot drawable texture [collection]`: apply a component.
- `/ctprop slot drawable texture`: set a prop; drawable `-1` clears it.
- `/ctemote idle`, `walk`, `wave`, `dance` or `handsup`.
- `/ctclear`: remove the preview ped.

The command helpers use your player character when no preview ped exists. The inspector uses local client state and native APIs; it has no external service or cloud storage.

## Current boundaries

Native files and generated metadata have passed read/write round-trip checks. FiveM appearance depends on the pack, server and game build. Pixel-exact visual parity remains unfinished. See the [controlled comparison notes](docs/update-01330.md).

- Material rendering, cloth physics, automatic fitting/rigging, pose clipping, hair compression and heel previews approximate the game. Native files are compiled and reloaded, but visual/runtime checks in FiveM remain necessary.
- Cloth preview links an existing matching YLD; it does not author new GTA cloth constraints. Native facial head-blend sliders and native YCD animation authoring are not included. Compatible imported ped skeletons can use the sampled local game clips; imported GLB clips remain supported.
- Mesh conversion and custom-ped partitioning are experimental. Dense or unusual rigs may need manual weights or edits in Blender. Optional BLEND import requires your own local Blender installation.
- Pairings, alternatives and outfit presets are implemented by the exported KesslurClothTool menu. Other appearance frameworks need their own integration; those rules are not installed globally into unrelated scripts.
- Model brushes edit the highest-detail mesh. Existing LODs receive fitting transforms; use the optimizer's LOD generator after reshaping when needed.
- Fully embedded texture dictionaries have a dedicated material editor. Main garment painting still expects a usable diffuse variation for native recompilation.
- Encrypted/Asset Escrow assets are preserved as files, not decrypted or editable. Password-protected and multipart compressed archives are not supported by this build.
- Uploads accept up to 100 GB (100 × 1024³ bytes) per file/archive. Archive expansion allows 100 GiB total and 100,000 entries, with 100 GiB per extracted file. Folder imports share the 100 GiB combined limit, including both nested archives and their extracted contents. Uploads use 4 MB chunks, archive extraction reads once into disk-backed staging, and pack/portable exports stream from disk. Free disk space is required for source assets, extraction and exports.

## Everything stays on disk

The folder you choose at launch holds imported assets, preview caches, WebView2 data and scratch files. Choose a drive with enough space for your packs. You can reopen an older local project by choosing its existing workspace.

Find **App status & storage** under **Import → Advanced library actions**. It shows the GTA V Legacy location and offers controls for cleaning rebuildable preview files and opening the workspace folder.

**Save** or **Ctrl+S** opens a file picker so you can choose where to write the `.clothroom` project. The file stores project settings and references the assets in your chosen workspace. Save progress is shown in the app. Project documents are written only when you choose to save.

**Open** lists saved `.clothroom` files in the workspace or its parent, plus recently saved projects in other folders. Click a row to reopen it directly, or choose **Open project file** to browse. Keep the original workspace available. To back up a project together with its assets or move it to another computer, use **Export pack → Project ZIP**, then restore it through **Import archive**.

The local server binds only to `127.0.0.1`, checks the Host header and requires a per-launch token for writes. Archive member paths are validated. Native texture names are checked before extraction. Imported manifests and scripts are not executed by the desktop app.

## Source and testing

Use Python 3.14 on Windows. From the repository root, install the development dependencies and generate the browser bundle.

```powershell
python -m pip install -r requirements-dev.txt
python tools/build_frontend.py
python server.py
```

The public repository contains source and browser dependencies. Native previews use assets from your local GTA V Legacy installation. The native bridge and optional archive and Unreal tools need these dependencies in your local checkout.

| Feature | Local dependencies |
| --- | --- |
| Native GTA integration | Place compatible `CodeWalker.Core.dll`, `SharpDX.dll`, `SharpDX.Mathematics.dll`, and `ShadersGen9Conversion.xml` from your CodeWalker build in `tools/native/deps/`. Build the bridge with the command below. |
| 7-Zip and RAR archive tooling | Use the x64 7-Zip build specified in `tools/archive/manifest.json`. Place the listed files in `tools/archive/` before packaging. |
| Unreal import | Select a compatible local `cue4parse.exe` or `umodel.exe` in the importer settings. The bundled-tool paths are `vendor/unreal/cue4parse.exe` and `vendor/unreal/retoc.exe`. |

Some tests also require a local game installation, native helpers, or locally generated fixtures.

```
python -B tests/test_server.py
python -B tests/test_native.py
python -B tests/native_smoke.py
python -B tests/revision_smoke.py
python -B tests/features_smoke.py
python -B tests/packaged_smoke.py
```

Browser tests require Playwright and its Chromium download during developer setup. All browser testing runs headlessly. Tests cover genuine characters and animation clips, native mesh/texture/metadata round trips, archive formats, local project persistence, fresh FiveM builds, existing resource exports, the in-game menu UI and the standalone executable.

Native engine build (development only, .NET 8 SDK):

```
dotnet publish tools/native/Native.csproj -c Release -r win-x64 --self-contained true -o tools/native/publish
python tools/build_windows.py
```

The ZIP includes an empty `workspace/` folder. The local game cache is built on first use. Increase the patch number in `VERSION` before releasing an updated ZIP. The app and its API read that file, and the build rejects a version already used in the release ZIP.

Original KesslurClothTool code is MIT-licensed with no activation system. Bundled dependencies include CodeWalker Core, SharpDX, Three.js, Pillow, Python and the .NET runtime; their notices are retained in the distribution. The native bridge uses the existing local CodeWalker libraries, not Durty Cloth Tool's licensed executable.

## Historical releases through 0.13.30

These entries describe earlier releases. Use the setup and workflow sections above for current behavior.

Version 0.13.30 adds locally sourced Legacy display/ambient settings, outdoor reflections, selective skin diffusion, ambient occlusion, normal_spec highlights, and native high-heel expression alignment. Controlled male/female comparisons improve, but pixel-exact game parity remains unfinished; see docs/update-01330.md.

Version 0.13.29 improves ped direct lighting using the Legacy highlight response. Exact game rendering parity remains unfinished; see docs/update-01329.md.

Version 0.13.26 improves Daylight inspection using the installed game’s noon sun arc and a display exposure calibrated against a native-size FiveM cloth capture. It also fixes the local lossless reference capture workflow. Exact game rendering parity remains unfinished; see docs/update-01326.md.

Version 0.13.25 fixes solid lettering and badge hardware disappearing when rotated on blended GTA clothing. Fully opaque pixels reserve depth before transparency is blended, preserving see-through areas. Models and textures remain unchanged, and affected thumbnails regenerate.

Version 0.13.21 streamlines imports and exports, remembers confirmed model assignments and FiveM target settings, keeps the current preview interactive during replacement loading, and adds startup status/storage checks. Saved projects get a separate recovery checkpoint for unsaved edits roughly every 15 seconds while idle. New packs still require an explicit Save before recovery copies or autosaves are written. Rebuildable preview caches are cleaned at launch with a 2 GB budget and 14-day age policy; recent files, active workspaces, source assets, saves and recovery data are preserved. Export completion offers the destination folder and instructions from the generated ZIP.


Version 0.13.4 fixes misplaced props carrying stray skin weights or an explicitly non-skinned model with a copied ped skeleton. The preview now respects attachment-local geometry, retains genuinely authored skinning, and refreshes affected cached previews and thumbnails. Source assets and saved fit settings are unchanged.

Version 0.13.21 uses the installed Microsoft Edge WebView2 Evergreen Runtime as a prerequisite. The browser runtime is no longer bundled. Install it from https://developer.microsoft.com/microsoft-edge/webview2/ before launching. See [prerequisites](PREREQUISITES.txt).

Version 0.13.2 bundles frontend modules, revalidates cached frontend files by content, removes unnecessary small-model frame waits and avoids a duplicate first render. Thumbnail shader programs stay reusable in a tail bounded to eight material batches / 32 MB of estimated texture memory; geometry and skeletons are released immediately. See [the measured performance report](docs/performance-0132.md).

Version 0.13.1 protects packed/special-purpose maps during texture optimization, keeps texture aspect ratios, preserves smaller authored LODs, and excludes cloth-physics topology from automatic reduction. See [the complete feature audit](docs/feature-audit-2026-11-17.md).

Version 0.13.0 indexes native texture companions incrementally, shares converted PNGs across identical dictionaries in a bounded 64 MB cache, and skips redundant alpha scans without changing preview pixels or material settings. The cache detects modified source and converted files.

Version 0.12.9 opens in a dedicated WebView2 Windows window by default, using the existing GPU-accelerated renderer and a CPU-aware native decode pool. Native exports stream directly to disk through a Save dialog. Export now separates thumbnail-based review tabs (Ignore/Skip supported) from format and FiveM-version selection with conservative split presets. `--browser` remains an explicit optional mode, and `--no-browser` starts only the local service. That release required an installed Microsoft Edge WebView2 Runtime; versions 0.13.3–0.13.19 bundled their own copy; 0.13.21 uses the installed runtime.

Version 0.12.8 centers the pack name and save status in the top bar and adds universal Undo beside the logo. It shares project undo/redo across editors, ignores thumbnail cache updates, bounds history memory, and resets history when switching projects.

Version 0.12.7 adds export repair review: original and proposed-fix 3D views, synchronized inspection, LOD selection, combined model/texture proposals, per-item Apply, Apply All, rechecks and pack-level Undo. Missing files remain flagged while other items can be repaired.

Version 0.12.6 fixes rigid prop attachment, blended ped materials, category persistence, ZIP rollback signals, and saved texture/image drops. It adds real work progress bars, gender-aware motion GIFs, tattoo rotation/library controls, and per-card removal. Texture-only exports keep original YDD bytes. Temporary installations migrate saves to LocalAppData; shutdown removes rebuildable native-builds while preserving saved work.

Version 0.12.5 fixes native DDS export for valid non-square uncompressed mip chains without dropping mip levels or changing texture bytes. It adds resumable full-resource audit/staging, indexed large-pack analysis, and `--workspace` for isolated projects.

Version 0.12.4 separates geometry from texture updates, persists rig-mapped geometry and converted texture images across restarts, prepares one likely next selection while idle, and sends only relevant companion files for previews. Alternate `Data2` vertex streams are supported in previews and editing tools; this fixes empty previews found in the 77eup test pack.

Version 0.12.3 adds visible-first thumbnail cancellation, idle preparation of the next row, separate startup stages, and material-only texture variation changes when geometry matches. Unchanged GPU textures are retained and superseded replacement maps are released. Local session timings are available through `clothroomPerformance.snapshot()` in the browser console; no performance data leaves this computer.

Version 0.12.2 reuses decoded character previews across switches and bounds clothing preview memory by size as well as count. Concurrent requests share one load; failed loads remain retryable.

## Feature research

The official [Durty Cloth Tool V4 feature guide](https://gta.clothing/v4/) describes preview/animation, fitting, texture and model editing, analysis, optimization, outfits, thumbnails, tattoos, peds, metadata and server builds. KesslurClothTool implements its own simplified local workflow; it is not feature-equivalent to DCT. The v0.6 studio adds local workflows in those areas, with experimental approximations and supported input boundaries described above. No proprietary DCT code or licensed runtime is used.


## Clothing tools in v0.5

- Add, duplicate, replace and remove up to 26 texture variations per model. Each colour has a separate native YTD. When a colour count changes, FiveM export makes a new addon collection with matching texture metadata.
- Remap diffuse, normal and specular materials into a padded 512–4096 px atlas. UVs change consistently across all existing LODs and every diffuse variation is baked. Shared normal/specular atlases are embedded in the model. Unsupported extra shader samplers are rejected with an explanation.
- Optimize native meshes locally with the bundled MIT meshoptimizer WASM. Retained vertices preserve their original skin weights, UVs, colours, normals and tangents. Review the character preview and counts before applying; undo the last tool operation. Medium/low LOD generation is optional. Protected seams can prevent a target from being reached.
- The 10,000 high-LOD vertices, medium at half high, and low below 500 vertices are community clothing recommendations, not universal FiveM triangle limits. The triangle budget is adjustable. Reports flag unmet recommendations and the native per-geometry vertex capacity.
- Browse base-game and installed official DLC male/female clothing directly from local Legacy archives. Try on components and bone-attached props, choose colour variations, hide previews or copy garments into the editable library. Original placeholder drawables are identified after extraction. DLC availability on a server depends on its enforced game build. Uncopied wardrobe previews are excluded from FiveM packs.
- New hat, glasses, earring, watch and bracelet collections include prop registration and anchors. Heel/hair expressions generate native creature metadata. Shop labels and prices are included.

All scans, extraction, preview rendering and editing run locally. Game archives are read-only. The portable distribution contains no GTA game assets.


## Expanded studio in v0.6

- **Design textures**: fabric, lettering, image, patch and paint layers; position, mirror, turn, opacity, finish presets, on-model placement/painting, seam projection, UV guide and layered PSD export. Designs stay editable in the project and separate by colour variation.
- **Materials & embedded images**: native shader parameters, embedded texture replacement/rename/export, generated normal/shine maps and repair tools. Unknown native parameters are retained.
- **Model studio**: brush/box/lasso/connected vertex selection, transforms, skin-weight painting, initial auto-rigging, surface fitting, compatible garment merging and repair. Pose intersection diagnostics show potential collisions and provide a reversible push-out operation. Shape brushes include outward, inward, relaxation and pinch.
- **Cloth physics**: link original YLD controls, adjust wind and inspect motion with approximate body collision. Original native physics data stays available for export.
- **Tattoos & body artwork**: male/female placement and native decoration/YTD resource output. Facial-overlay dictionaries come from your local game and allow style painting or image replacement while retaining other entries.
- **Custom characters**: import a native ped with its companions or convert a whole-body mesh into an experimental native ped. Body profiles retain arms, other body choices and pose per garment.
- **Wear together**: matching pieces, alternative versions and named outfits. The in-game menu includes presets, tattoos, cached clothing thumbnails and checks for missing registered drawables/colours.
- **Project tools**: bulk names/tags/category/order/duplication, filters and saved presets, texture analysis/optimization, exact-file recovery, comparisons and batch images. General undo/redo complements persistent project/garment/colour restore points.
- **Local editor folder**: save PNGs from an image editor or GLBs from a model editor to refresh locally. An optional Blender link plugin exports into that folder. No cloud upload or editor subscription is required by KesslurClothTool.
- **Workspace**: resize side panels, enlarge/focus the preview, open a linked preview window or inspect loose files with Quick Look.
- **Build settings**: adjustable collection size, stream-size splitting, edition conversion, original-slot replacement mode, build plans and local server-folder audits. Replacement mode requires an existing original slot and cannot add new texture slots or behavior metadata.

Developer integration checks also include `tests/studio_native_smoke.py`, `tests/studio_data_smoke.py`, `tests/studio_ui_smoke.py` and `tests/preview_modules_smoke.py`. Optional external Blender UI behavior and the actual FiveM game runtime have not been tested in this environment.

In v0.6.1, Getting started is in the header. Character controls use the existing Character tab, and the GTA Online wardrobe opens from the ＋ Add clothing dialog.

In v0.6.2, the right inspector tabs are Character, Clothing, and Tattoos & body artwork. Tattoo tools stay in the side panel while placing artwork on the model.

## Library and character preview in v0.7

The workspace uses a wide thumbnail catalog beside the model, with settings in a drawer. Click a piece to preview it and Edit piece to open settings. Library tools groups imports, checks, history and project tools. Grid and compact-list views share gender/tag/category filters. The catalog was checked with 400 temporary items, which are excluded from the user project.

The default female body uses arms/torso 15, legs 15 and feet 5. Body dropdowns include base-game and locally installed official DLC components, with more clothing and props in the expandable section. Hair uses alpha-cutout rendering and a selectable tint. Preview floor alignment uses the visible footwear geometry. Arms default to a 45-degree downward A-pose; the sliders use positive values for downward angles. Existing saved poses are migrated to preserve their direction. Source game files remain unchanged.

In v0.8.9 the viewport limits zoom-out to stay inside the wardrobe, and right-drag moves vertically while remaining focused on the model. The left doorway uses the original closed GTA door. Shared MLO shell triangles are clipped to the wardrobe and unused room textures are omitted from the scene data. Add clothing includes explicit recursive folder import; redundant Default Top/Pants/Shoes shortcuts are removed. Builds retain the existing workspace in place and remove temporary binary staging after packaging.

In v0.8.9, the GTA clothing toggle adds base-game and installed DLC pieces to the main library, with shared search, gender and clothing filters. Source and collection filters narrow the original catalog. Try-on stays separate from exported items; Edit copy adds an editable piece. Original thumbnails are generated locally on demand. Playback and speed controls now sit above the viewport.

Version 0.8.9 applies the Midnight Workshop navy and ice-blue theme throughout the library, controls, settings and editing dialogs. The compact list is selected once on the first themed launch; Grid/List choices continue to be remembered afterward. Game textures and preview lighting are unchanged.

Version 0.8.9 workflow and rendering improvements:
- Recursive file/folder/archive imports close the Add menu immediately and show cancellable progress. Cancel restores the previous project; archive extraction also checks cancellation. Completed imports show a gender/category/duplicate summary and correction controls, plus Undo import. New pieces are not all worn at once.
- The virtual library renders visible rows with a small overscan, including GTA catalog entries. Source, worn-item, category and favourite filters share the catalog. Thumbnail textures are prepared ahead of visible work, cached, disposed after use and shown against a consistent navy background; native front-facing orientation and weighted-prop placement are retained.
- Common wear/hide, body masks, body variant presets, small fit nudges and A–Z colour swatches appear together. Detailed geometry/material controls are behind Advanced. Opening settings shifts the camera projection into the unoccluded viewport without changing model yaw or zoom.
- Native shader alpha semantics distinguish palette/material masks from cutout or glass. Hair-only tinting applies only to the hair component, so badges using hair-cutout shaders keep their colours. High-detail geometry is used for inspection, including small scalp/cutout meshes. Both preview windows and thumbnails share the material handling and local procedural reflection lighting. Weighted accessories bind to the skeleton; rigid props attach to their named anchor. Shoe grounding includes heel-height changes.
- Guided export checks flag missing files, unassigned gender/category, conflicting resource paths and excess texture variants. Optional cached model/texture inspection checks geometry, LODs, dimensions and mipmaps. Safe duplicate-reference cleanup has Undo; texture optimization creates editable copies, and geometry recommendations open the existing optimizer preview. Triangle recommendations are targets, not universal FiveM hard limits.
- The native metadata reader inspects external YTD dimensions/mips without extracting all their DDS images. No accounts, cloud services, new end-user prerequisites or GTA runtime are introduced. Existing project identifiers and archive formats remain compatible.

Rendering references: Three.js material transparency (https://threejs.org/docs/pages/Material.html), PBR environment lighting (https://threejs.org/docs/pages/MeshStandardMaterial.html), and Sollumz shader handling (https://github.com/Sollumz/Sollumz/blob/main/ydr/shader_materials.py). This renderer approximates GTA materials; it does not embed or run the GTA game engine.

The hair preview retains source High LOD geometry but excludes the spiked shader's order-1 normals-only pass from visible colour rendering. Native UVs repeat at atlas boundaries; hair tint intensity reads the packed red channel. Source geometry, including the auxiliary pass, remains available for native editing/export. Reference: [GTA ped-material analysis](https://blancodagoat.dev/gtav-rage-formats/ped-materials/).

## 0.8.9 preview and library changes

The category dropdown has been replaced with category buttons. Ped import and preview lighting sit directly below male/female selection; the large decorative character card is removed. The base top starts hidden for both default peds. Changing a head automatically matches the original body's skin colour as a preview-only colour transfer, preserving non-skin areas; this approximates GTA skin composition.

Original GTA thumbnails use three bounded workers, cached catalog indexes, a small cached rig and directly prepared High-detail models. A fixed 12-thumbnail head/top batch measured 5.98 seconds before and 2.20 seconds after on this machine (2.72x throughput). Raw stock asset files were already extracted in both measurements; this is not a guarantee for first-time game extraction or every model. Backward native thumbnail cameras were corrected and the thumbnail cache version advanced.

Hair stays on High LOD, uses depth-writing cutouts at 128/255, and uses the auxiliary scalp normals to smooth card lighting. The viewer still approximates GTA's hair tint and multi-pass shading; it is not a complete RAGE engine or a claim of pixel-identical GTA rendering. Native source files are unchanged.

## 0.8.9 character wardrobe

Base-game and installed DLC garments and props are selected exclusively through Character settings, with dropdowns for every component and prop slot. The left library contains imported pieces and editable project copies. The screenshot defaults are applied once to existing projects and used for new characters and Reset body: arms/torso 15, face/hair 0, hidden top, Valentines 02 legs (male 1, female 0), and Apartment feet 1 for both. Later character choices persist. The specified DLC slots are resolved against each local installation instead of hardcoded asset hashes.

## 0.8.9 startup and animation browser

The preview shows a centered loading status immediately. Body previews are cached, room and ped loading run concurrently, room textures preload with bounded concurrency, and animation tracks load only when first played. Content-addressed assets can be reused by the browser. Initial game extraction still takes additional time on a new installation.

The left library always shows imported pieces; the redundant source filter is removed. Toolbar controls reflow beside the settings drawer. Character settings includes a searchable browser of all local GTA/DLC animation dictionaries (20,309 on this installation), reading clip names and decoding the chosen clip on demand. Some animations require another ped, props, or game scripting to reproduce the complete scene. The four top-bar motion buttons remain unchanged. Duplicate clip identities are removed; different animation dictionaries are clearly labeled. The reset-ped button reads "Return the ped to default".

## 0.8.9 default ped orientation

Default male and female previews retain their front-facing root orientation independently of animation tracks. Deferring animation loading no longer leaves either ped in the backward-facing bind pose. Arms out and body fitting use the same orientation before and after a motion clip is loaded.

## 0.8.9 import, previews and permanent settings

Character, Clothing and Tattoos now share a permanently visible right settings panel, with their tabs at its top. Texture selection keeps Clothing settings open. Library checkboxes mean "keep equipped": checked pieces remain while unpinned previews replace one another across categories. Bulk editing selection has moved into Project tools.

Folder imports show one monotonic, whole-job percentage and a filling progress bar. The percentage combines bytes/files uploaded with local model sorting; archive extraction is a processing stage rather than a per-file percentage reset. Import review shows one uncertain item at a time on the male and female bodies. "Just Add All" uses local geometry-fit suggestions, falling back to the current character for low-confidence cases. Suggestions can be corrected later and are not a guarantee of garment compatibility.

Visible imported thumbnails render through four bounded workers, with native conversions allowed concurrently using per-model cache locks. Loading previews show a spinner; failed previews are marked separately. The distribution retains the forward-facing ped fix from 0.8.4.

A fixed 12-item imported-native thumbnail batch measured 9.67 seconds with one worker and 4.59 seconds with four workers on this machine (2.11x throughput). Both measurements used a fresh native preview cache and existing raw stock files. First-time extraction and model complexity still affect timings.

## 0.8.9 review, texture downloads and scrolling

Both comparison canvases show loading overlays immediately when the review advances, and assignment buttons wait for the render to finish. The centered "Use Both" button creates confirmed male and female clothing entries sharing the same original model and texture assets, with independent item edits and generated export collection assignments. Repeating or changing that decision during review does not accumulate duplicate paired copies.

Clothing settings includes an Export PNG button with PNG, lossless WebP and DDS options. Native exports read the selected full-resolution YTD diffuse or embedded diffuse, preserving transparency; replaced images and embedded preview-format textures are supported. Browser preview lighting is not baked into the exported image.

The virtual library now uses a stable-height content surface with explicitly positioned visible cards, bounded DOM reuse and visible-item anchoring. Scrolling no longer depends on replacing variable-height spacer rows or browser scroll anchoring. Tests cover 1,600 items in grid and list views through repeated paints and refreshes.

## 0.8.9 finishing import review

Choosing Male, Both or Female on the final review item now completes and closes the review after applying the choice. Earlier choices still advance to the next item. Previously the final choice was applied but the same item was rendered again, making review appear stuck.

## 0.8.9 tool actions and no-decision imports

"Just Add All" is disabled when every imported piece already has a gender and supported category. Its disabled cursor indicates an unavailable action rather than loading.

Optimizer and atlas dialogs open without inspecting the model in the background. Apply changes is immediately available and performs inspection, processing and application on demand, with a centered loading screen inside the dialog. Build preview remains optional. Changed settings invalidate a previously generated result; errors leave editable controls available with an inline explanation. Close and Escape are blocked only while a tool is actually processing. Protected-seam targets that cannot be reached are reported when applying.


Loading improvements in 0.8.9: reusable local thumbnails across projects and reimports,
visible-first scheduling while scrolling, parallel texture decoding with a 64 MB pixel
cache, compact streamed native preview packets, shared native decoding across texture
variants and genders, and a six-item inactive model cache. High LOD is retained.
Representative headless software-renderer measurements are in tests/artifacts/loading-cache-089.json
and tests/artifacts/startup-089.json. First-time game extraction and rendering still take time;
repeat thumbnail loads bypass that work. No network services are used.


Visual update — 0.9.0

The midnight blue workspace now uses quieter cards with category, gender and texture
counts, plus separate selected/equipped/pinned states. The outfit strip below the
library supports selecting, pinning and removing equipped pieces. Common texture
controls remain open; identity, fit, placement, animation and display settings have
persistent collapsible sections. Larger texture swatches and consistent control
sizes improve readability.

Wardrobe lighting has softer fill and stronger separation; neutral inspection uses
white lighting and the neutral reflection environment. Category framing and a soft
studio backdrop improve thumbnails. Existing thumbnails refresh once for this new
presentation, then reuse the persistent local cache. Model switches retain the last
rendered view with a compact loading indicator. Transitions respect reduced-motion
preferences. No postprocessing downloads or additional prerequisites were added.


Inspection and workflow update — 0.10.0

- Views menu: front, back, either side, face, torso and feet, with optional focus on selected clothing.
- Before / after: two previews on the current ped with linked rotation and zoom. The original uses the earliest surviving imported source and strips fit, mesh and texture edits. Replaced source models are retained for future comparisons.
- Inspect clipping: highlights sampled visible skin protrusions within 12 mm of garment triangles in the current paused pose. This is a near-surface visual aid, not a watertight collision or animation guarantee. Covered body variants remain directly accessible.
- Character wardrobe: searchable, paginated pickers with cached thumbnails for all available local base-game and DLC entries. Hairstyles are shown on a head. GTA clothing stays out of the imported library.
- Texture Studio: separate UV overlay, safe UV guide export, transparent-base designs, PNG export and numeric logo positions alongside existing size/rotation/layer controls. UV guides never enter the exported artwork. In-game transparency still depends on the garment shader.
- Import report: uploaded, ignored and failed files with reasons; valid files can finish when an individual upload fails. Retry failed selections during the current session. Failed archive jobs retain the established rollback behavior.
- Export readiness: grouped assignments, missing files, original-resource index conflicts, texture/model budgets and other issues, with links to corrective settings and existing model inspection/optimization tools.
- Workspace preferences: camera, lighting, focus, panel widths and settings sections saved in workspace/workspace-preferences.json, separate from clothing projects and independent of the launch port. Reset is available under Getting started.

All processing remains local. No extra runtime installation, account or cloud service is introduced.


## Historical: 0.11 loading pipeline and native viewport

**DirectX was removed in 0.12.1. The desktop build instructions in this historical section no longer apply.**

Native previews use versioned binary vertex/index buffers and content-addressed texture files. Textures appear once, rather than being embedded repeatedly in model JSON. The saved largest vest measured 102,512,146 bytes before and 8,960,418 bytes including unique textures after (91.26% less); its geometry packet is 3,424,552 bytes. These are transfer sizes, not a promise of a 91% reduction in every loading time. Resident native decode workers avoid launching a new converter per file. Hair-cap normal matching uses an exact spatial tree and caches its results.

The desktop viewport uses our own Direct3D 11 vertex/index buffers, GPU bone palettes, material shaders, mipmapped texture resources, alpha cutouts, transparent surfaces, a shadow pass and four-sample anti-aliasing when supported. It reads GPU resources directly from the local asset cache and retains inactive resources within a 512 MB cache budget. Idle scenes stop submitting frames. The header button switches between DirectX and browser rendering. The existing WebGL renderer still generates thumbnails and comparison previews; its smaller binary inputs and texture caching benefit both modes.

This is the first native engine stage. Lighting and materials are our approximation, not the complete GTA shader system. Cloth simulation, painting, fitting handles, diagnostic lines, morph targets, compressed replacement textures and unsupported material layouts automatically use the existing browser renderer. Exact game shader parity, native versions of those editing passes, and moving thumbnail rendering into the native worker remain separate engine work. Headless DirectX verification used Windows WARP: it proves real D3D11 rendering and skinning but does not establish hardware FPS. No Durty renderer code or proprietary application files are distributed.

Development builds publish both helpers before packaging:

```powershell
./build/dotnet-sdk/dotnet.exe publish tools/native/Native.csproj -c Release -r win-x64 --self-contained true -o tools/native/publish
./build/dotnet-sdk/dotnet.exe publish tools/desktop/Desktop.csproj -c Release -r win-x64 --self-contained true -o tools/desktop/publish
python tools/build_windows.py
```


## Historical: 0.12 game material rendering

**The native rendering paths described here were removed in 0.12.1.**

The DirectX viewport, clothing thumbnails, gender review and original/edited comparison can now share the native material renderer. Native comparison images travel through a resident worker and bounded memory cache; moving a preview does not write an image to disk for every frame. Native outfit photos and dialog backgrounds retain the native material appearance. Unsupported editing layouts still use browser rendering.

Original material names, parameters, compressed DDS samplers/mipmaps, tangents, UV sets and vertex colours are preserved. Native passes handle packed normal/specular inputs, detail normals, palette tinting, hair dye and anisotropic highlights, skin scattering approximation, glass, emissive materials, decals and planar mirrors. The wardrobe uses its 15 embedded lights with source attenuation, active hours, no-specular/reflection/culling flags and a shadow from the main source spotlight. Lighting and reflections stay in a linear HDR buffer until exposure and final display mapping.

**This is not certified full GTA shader parity.** The renderer has behavioral and pixel tests, but no matched in-game reference frame has been captured. Exact game skin/hair/eye equations, complete timecycle/LUT/GI behavior, every shader variant and all multi-light shadow/deferred decal cases are not established. See the historical shader development notes for implemented coverage, test evidence and remaining differences.

Frontend development: run `python tools/build_frontend.py` after changing app JavaScript. Windows packaging runs this automatically. esbuild 0.28.2 is a pinned, integrity-checked build-only dependency; normal app use needs no Node, npm, compiler or internet connection.
