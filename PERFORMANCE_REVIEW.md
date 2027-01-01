# Loading performance investigation

Inspected installed Durty Cloth Tool 4.0.2-experimental.62 and KesslurClothTool 0.10.0. No Durty UI was launched, application files were not modified, and no licensing/account data was opened. The Kesslur saved project and source assets were read only.

## Confirmed installed-build evidence

- .NET 10 Windows Desktop runtime with CodeWalker.Core, SharpDX.Direct3D11, HelixToolkit.SharpDX and DirectXTexNet assembly references.
- Referenced APIs include YddFile.Load, YtdFile.Load, Direct3D11.Buffer.Create, Texture2D construction, ShaderResourceView, UpdateSubresource and DrawIndexed/DrawIndexedInstanced.
- Renderer types expose RenderableGeometry vertex/index buffers, RenderableTexture.Texture2D, RenderableCache, cached renderable/texture counts, load queues, LoadProc and RenderThreadSync.
- The installed build also contains Services.Thumbnails.Rendering.ChromiumThumbnailRenderer. It would be incorrect to explain its speed solely as native versus browser. Metadata establishes the available architecture, not which thumbnail path was active for a particular user action.
- ThumbnailBrowser/Cache includes the downloaded Chromium runtime and resources; its approximately 723 MB size is not evidence of 723 MB of cached clothing thumbnails.

## Measured Kesslur bottleneck

A saved vest with 4.38 MB of YDD data and 1.49 MB of YTD data produced 102.51 MB of JSON preview data.

88.57 MB (86.4% of the entire payload) was duplicated texture data URI text. Across its meshes there were 95.96 million texture URI characters, but only 7.38 million unique characters. The frontend deduplicates texture objects after JSON parsing; that does not avoid sending the duplicate text.

Estimated packed geometry attributes/indices for this sample: 3.39 MB. Unique PNG bytes: 5.54 MB. These are size estimates, not a measured replacement implementation.

Cold backend preview construction for the vest took 1.28 s, plus 0.28 s to encode JSON. Native decoder calls accounted for roughly 0.40 s; Python geometry/texture conversion took 0.82 s.

Additional representative source models:

| Category | Native model MB | Texture MB | Preview JSON MB | Cold conversion s |
|---|---:|---:|---:|---:|
| berd | 6.00 | 0.19 | 35.35 | 2.09 |
| task | 4.38 | 1.49 | 102.51 | 1.28 |
| p_head | 3.76 | 2.62 | 41.68 | 0.90 |
| jbib | 3.52 | 3.21 | 10.38 | 0.67 |
| accs | 3.37 | 2.91 | 13.49 | 0.91 |
| hand | 2.99 | 2.97 | 11.96 | 0.75 |

## GPU measurement limitation

Both fresh headless Chromium configurations reported ANGLE/SwiftShader in this execution environment, including the configuration without explicitly forcing software rendering. This does not establish whether the user's normal Brave session uses hardware acceleration. No live, timed Durty-versus-Kesslur comparison was performed.

The isolated vest browser test measured about 64–75 ms fetching the local packet and 24–25 ms parsing JSON. Mesh construction/texture decoding ranged from 65–449 ms across the two fresh browser runs. The large variation and software GPU mean these are diagnostic samples, not a universal latency guarantee.

## Recommended implementation order

1. Replace per-mesh base64 texture strings with a deduplicated texture table and content-addressed binary texture assets. This directly removes the measured duplicate payload without requiring a new GUI framework.
2. Transfer geometry using cached packed Float32/Uint16/Uint32 buffers instead of decimal JSON arrays; parse GTA assets directly into the preview format rather than serializing XML and reparsing it in Python.
3. Keep a persistent local native conversion worker. Decode YDD/YTD in process and reuse parsed assets, rather than launching Native.exe for individual cold conversions.
4. Reuse GPU geometry/material/texture resources for repeated selections, with explicit ownership, reference counts and byte budgets. Retain the existing stable virtual catalog and visible-first thumbnail queue.
5. Profile/replace repeated CPU nearest-normal searches for hair; use an indexed or cached result rather than repeating a nested vertex search.
6. Check hardware acceleration in the actual user-facing browser/native window and benchmark identical packs under matched conditions before deciding whether to replace the renderer or desktop shell.

## Evidence files

- tests/artifacts/durty-installed-metadata.json (assembly metadata only)
- tests/artifacts/loading-pipeline-research.json (six representative saved models)
- tests/artifacts/loading-payload-research.json (payload duplication and isolated browser timings)

Primary renderer reference: https://github.com/helix-toolkit/helix-toolkit (DirectX 11 backend documentation).


## Implemented in 0.11.0

- Binary KCTP v1 preview packets and SHA-addressed PNG resources remove repeated inline textures; cached packets stream directly from disk. First binary generation avoids writing the former large JSON cache. Browser editing retains JSON compatibility for other callers.
- Actual vest benchmark: 102,512,146 bytes JSON -> 3,424,552 bytes geometry + 5,535,866 bytes unique textures = 8,960,418 bytes, 91.26% smaller. Packet encoding measured 30 ms. See `tests/artifacts/packed-preview-benchmark.json`.
- Two persistent native decode workers with serialized per-worker requests, timeouts, bad-input isolation and one-shot compatibility for older helpers.
- Exact nearest-cap hair normals use a cached spatial tree instead of comparing every hair vertex against every cap vertex.
- Actual Direct3D 11 desktop viewport, immutable retained GPU buffers, mipmapped textures, GPU skinning, alpha cutouts/blending, shadow mapping and MSAA. Resource bytes are read directly from the workspace cache. Pose matrices cross the UI bridge; GPU resources are reused. Static scenes stop drawing.
- Full isolated room verification rendered 102 meshes, 102 geometry resources and 117 texture views. Offscreen WARP pixel tests covered geometry, cutout holes and bone translation. Hardware FPS has not been measured.
- Browser-based editing remains automatic for unsupported native operations. This is not yet a complete GTA rendering engine; exact game shaders and native thumbnail/editing passes remain.


## 0.12.1 runtime rollback

At the user's request, the DirectX desktop renderer and native rendering workers were removed after visual and performance regressions. All active previews use browser rendering again. Binary asset packets and the resident GTA asset decoder remain. Earlier DirectX measurements and implementation descriptions above are historical.

## 0.12.2 browser preview reuse

Prepared character packets now share a 64 MiB decoded-data LRU cache across browser views. Clothing preview data uses a separate 64 MiB cache per view instead of only a 12-entry count. Each cache retains at most 24 entries, deduplicates concurrent loads and retries failures. Oversized previews remain loadable but are not retained. These caches store immutable source data; editable geometry, materials and textures remain independently owned by each scene. Browser regression coverage verifies one fetch for concurrent/repeated character loads, byte/count budgets, LRU eviction and error recovery. Cold-load latency and hardware GPU performance are not established by this test.

## 0.12.3 responsiveness and loading diagnostics

- The main room view defers its unused studio reflection until neutral lighting or fallback needs it. Comparison views retain their studio environment.
- Visible thumbnail jobs are cancelled when their cards leave the viewport or a foreground operation starts. A single background worker prepares only the next rendered row after the visible queue settles; persistent thumbnail hits still avoid rendering entirely.
- Native texture variations keep the model, skeleton, edited geometry and unchanged GPU textures when the immutable source geometry matches. A mismatch or cloth control bindings falls back to the full build. Pixel tests compare the optimized result against a complete rebuild. Replacement images reuse decoded pixels, release superseded textures and restore the original map on clear.
- Startup shows independent room, character, clothing and lighting states. Local bounded timing summaries and recent events are available as `clothroomPerformance.snapshot()`; diagnostics contain stage names and timings, not source names or project contents. Nothing is transmitted externally.

### Diagnostic comparison

Both runs used six identical stock clothing fixtures, three real variations of the same garment, fresh disposable workspaces, installed Brave headless, and ANGLE SwiftShader. These are individual diagnostic samples, not hardware FPS or guaranteed user latency. Sequential raw-thumbnail timings do not measure the visible queue or disk thumbnail hits.

| Measurement | Before | After |
|---|---:|---:|
| Startup to restored studio | 11.304 s | 7.431 s |
| Six cold raw thumbnails | 4.264 s | 4.893 s |
| Six warm raw thumbnail renders | 1.081 s | 1.331 s |
| Geometry retained across three variations | 0/3 | 3/3 |

The startup sample improved. Cold thumbnails and first-time variations remain variable and are not established as faster by this run. The instrumented data identifies native variation preparation as the larger remaining cost, rather than the material update itself. GPU resources are demonstrably retained and offscreen work is demonstrably cancelled; no general speed multiplier is claimed.

Evidence: `tests/artifacts/loading-pipeline-before-0123.json`, `loading-pipeline-after-0123.json`, `loading-responsiveness-0123.json`, `loading-stages-0123.png`. `tests/loading_responsiveness_smoke.py` covers staged loading, texture pixel parity, fallback geometry, resource disposal, scrolling priority and idle preparation.

## 0.12.4 persistent geometry and texture preparation

Rig-mapped geometry now has its own persistent binary cache, keyed by source content, rig, source/component name, requested LOD and parser version. Material-only variation responses carry a geometry identity and shader/texture data, with no vertices or skeleton. Matching browser models retain their geometry; mismatches safely request a full model. Tests verify reuse in a fresh Python process, independent rig/LOD entries and recovery from damaged cache metadata.

Converted PNGs persist by DDS content, resolution and roughness conversion mode, allowing shared maps to survive both dictionary copies and restarts. Source stat changes invalidate in-memory lookups; invalid cached PNGs are regenerated. Preview requests send the selected YTD and applicable YLD records, rather than an entire imported resource. Without an explicit variation, component-matched YTD discovery is preserved.

After visible thumbnails and the next row settle, one likely next visible selection can prepare its full preview and up to three decoded images. This work yields to scrolling and foreground actions. A foreground selection retries a cancelled shared idle request instead of inheriting its cancellation.

### 77eup real-pack checks

The user-provided folder has 36,402 files: 4,033 YDD models and 32,341 YTD dictionaries (about 16.5 GB total). The render benchmark copied only 63,087,573 bytes covering 12 larger male/female model samples and selected companion textures into a disposable workspace. This was not a full-pack import benchmark. Source sizes and modification times remained unchanged; the saved user project was not used for these tests.

Five samples initially produced empty previews because their vertex stream was stored as Data2. Shared readers and writers now support Data and Data2, including optimizer, UV, native edit/export and fit inference. Geometry/body preview cache versions were advanced. All 12 samples subsequently rendered without JavaScript errors. Warm raw thumbnail renders measured 88–316 ms in this headless SwiftShader run. The sampled male top retained its model across two texture changes measured at 275 and 379 ms; each material response was 2,596 bytes versus a 4,334,576-byte full packet for that model, excluding separately fetched texture images.

The separate repeatable 1,000-item catalog test used six actual model fixtures, at most 12 rendered cards, seven completed thumbnails after a rapid end-to-end scroll, and zero thumbnail errors. Final visible thumbnails settled in 4.225 s. These are diagnostic software-GPU samples, not a hardware FPS claim or guaranteed latency for every model. A 32,004-record manifest regression verifies only the selected texture and cloth companion reach the preview request.

Evidence: `tests/artifacts/real-pack-77eup-0124.json`, `real-pack-77eup-before-data2.json`, `77eup-empty-model-diagnostics.json`, `large-pack-0124.json`. Repeat with `python tests/pack_loading_benchmark.py <folder>` and `python tests/large_pack_benchmark.py --items 1000`. Both use disposable projects. `KCT_TEST_BROWSER` optionally selects an installed Chromium browser.
