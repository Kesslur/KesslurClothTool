# Loading performance — v0.13.2

Measured on the AMD Radeon RX 7900 XT through the existing WebGL renderer. These are medians of three alternating original/optimized runs, without browser request interception. Each run used a disposable project. GTA extraction caches were already present. Startup measures navigation to a ready studio with its local service already running, not the full EXE launch or initial game extraction.

| Measurement | Before | After | Reduction |
|---|---:|---:|---:|
| Studio readiness | 2.13 s | 2.06 s | 3.1% |
| First pass: six native thumbnails | 989.10 ms | 936.60 ms | 5.3% |
| Repeat pass: six native thumbnails | 63.20 ms | 33.40 ms | 47.2% |

Changes:

- Reuse compiled thumbnail shader programs by retaining the last eight material batches within a 32 MB estimated texture budget. Discard geometry and skeletons immediately. A 48-render stress run stayed at eight batches, 18 GPU textures, one background geometry and two programs.
- Small model builds yield only after their work slice reaches eight milliseconds instead of waiting on the first mesh and every fourth mesh unconditionally.
- Avoid rendering the same initial frame twice.
- Bundle 63 modules into 12 output files, with optional format loaders remaining separate; initial script requests fell from 55 to six. Windows packaging automatically regenerates the bundle.
- Content-validated frontend ETags allow cached code and images to be reused. HTML and API responses remain uncached; changed content receives a new ETag.

Validation compares old/new thumbnail builders within the same GPU context, checks texture-only updates against complete rebuilds, exercises visible-first scrolling cancellation and monitors resource retention. Cross-process thumbnail PNG hashes were not used as a visual equality guarantee. The rendering engine, texture resolution and material rules were preserved. The retired custom DirectX renderer remains removed.

First-time thumbnail preparation and initial game extraction still have room for improvement. Texture switching showed no clear improvement in this round. These six samples are not a whole-library throughput claim.

Detailed evidence: [performance summary](../tests/artifacts/performance-0132-summary.json). The existing 469-item installed project is checked separately from disposable test projects.

Build tool reference: [esbuild bundling documentation](https://esbuild.github.io/api/#bundle). esbuild is used only during builds; the application remains offline.
