# 0.13.5 requested update

Implemented explicit-first-save and five-minute autosave scheduling, universal Redo, shared current-appearance thumbnail keys, visible export thumbnail scheduling, pinned export footers and close control, detailed texture/LOD findings and numeric targets, asset-size comparison, aggregate progress, bundled version choices, completion GIF, synchronized comparison rotation, close-up focus, drop-overlay cleanup, American English display text, compact viewer badges, blue studio, female face 45 for new defaults, 2048 texture default, collapsed wardrobe and reordered ped controls.

Native animation sampling now interpolates and respects clip playback rates. Male multiplayer defines only Run in the installed game; male Walk and Idle use generic clips. Female movement uses multiplayer clips. The full animation browser filters opposite-gender dictionaries.

Inspection reports are keyed by both source geometry and companion texture signature. Resolved findings disappear; protected-map or shape-preserving reduction limits remain visible. No-op repair attempts do not create another edited copy. Archive and converter timeouts return readable errors instead of dropping the HTTP connection. ZIP extraction reports actual supported bytes; RAR/7z directory counting precedes per-file extraction progress.

Exact GTA visual parity is deferred at the user's request. Actual accessories were checked for skinning invariance during rotation, closer zoom, and stale-bounds culling. Existing alpha/glass/hair checks passed. All 31 reported hats passed, with source files unchanged.

Validation artifacts and logs are under tests/artifacts and build. Performance measurements taken concurrently with GPU regression tests are not suitable for speed comparisons.

## 0.13.6 follow-up verification

Import and repair comparisons now share one camera synchronizer, copying orientation, target, rotation and zoom synchronously. A 120-update bidirectional check passed with no measured difference. Native textures use anisotropic filtering to reduce oblique-angle shimmer. Texture-change pixels still match a full model rebuild.

An isolated 512-file / 512 MiB ZIP test passed byte-for-byte verification and monotonic extraction progress in 5.06 seconds (highly compressible fixture; not a general pack-speed promise). Male/female import completion flows passed, including the final Both choice. Each gender's Idle, Walk and Run passed three simulated animation cycles and loop-boundary checks. These checks do not establish every arbitrary custom animation is seamless.

An isolated GPU loading measurement showed six initial thumbnails in 995.9 ms, six repeated thumbnails in 34.2 ms, and variation changes in 34.4–41.6 ms. This is comparable to the prior release, not evidence of a large new speedup. Full GTA appearance parity remains deferred. Exact problematic third-party assets may still require source-specific visual checks; no source clothing files were modified.
