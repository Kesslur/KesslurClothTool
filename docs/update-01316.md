# v0.13.16

Large libraries keep overlapping cards attached while scrolling and no longer copy the complete catalog on each scroll frame. Searching/filtering avoids sorting the project and recalculating foot-ground intersections. A 50,000-item check mounted 25 cards at the final row and preserved keyboard focus across small scrolls.

Native material conversion uses one shared four-worker image pool, deduplicating sampler jobs per garment. A stress fixture with four random 2048-pixel DDS textures measured a modest 3.6% reduction in median cold conversion time; this is not a claimed general app speedup. Detail and secondary diffuse images now use content-addressed texture resources, matching the other material maps, rather than large inline packet strings. Updated packet cache names prevent reuse of older packets.

Model inspection sends only the selected item, its referenced files and all companion texture slots. A synthetic 5,000-item fixture shrank a request from 338,193 to 474 bytes without dropping A/B variations. Export findings have Previous/Next pages beyond 80 items. Refreshed/scrolled export lists resume thumbnail work. Fixed an issue-list exception for items without native sources or repair history.

Authored AlphaScale and decal vertex alpha are honored without interpreting ordinary opaque material masks as opacity. GPU tests cover half/zero opacity, byte vertex alpha, cloning and opaque masks. Daylight lazily reads local CLEAR/noon weather values and applies their linear sun/ambient color ratios at a common exposure scale, with a fallback when the game reference is unavailable. Stale requests cannot overwrite a different selected lighting mode. Three.js BRDF, reflections, exposure and camera differences remain: exact in-game 1:1 parity is not complete.

The update can be built beside a running installation using `python tools/build_windows.py --output-dir dist/KesslurClothTool-v0.13.16`. New builds do not copy the developer workspace; existing installation workspaces remain intact.
