# Large-pack preview benchmark

Use a real clothing pack with roughly 1,400 drawables and 10,000 texture variation references. From the source checkout with the native bridge and Playwright available, run:

```powershell
python tests/large_pack_preview_benchmark.py "C:\path\to\clothing-pack.rar" --browser "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" --gpu --report build\large-pack-preview-baseline.json
```

Use the same archive, browser, GPU mode, viewport, and native bridge across comparisons. Add `--native-bridge` followed by the path to the built `Native.exe` when comparing the packaged decoder. The report records the actual renderer and the hashes of the decoder and browser bundle. Omit `--gpu` for a software-rendered comparison.

The benchmark reads the source archive and stages its assets, a test project, and its preview caches in a disposable workspace. It opens the same staged project twice. The cold run starts with empty project preview caches. The warm run retains the server-side preview caches and uses a fresh browser context. Windows and GPU driver caches may be warm in either run.

| Measurement | Start and end |
| --- | --- |
| First usable thumbnail | Project navigation to the first decoded thumbnail visible in the library |
| Selected full-resolution preview | Selecting a variation-bearing card other than the app’s default selection to the first decoded image that can be dragged from the large preview |
| Thumbnail queue settles | Project navigation to no remaining thumbnail jobs |
| Variation queue settles | Project navigation to no remaining swatch jobs |

The benchmark records thumbnail failures and swatch HTTP failures separately. A drained queue can include failed previews. Variation references count each clothing slot. Unique variation files count distinct source contents, since several slots can share an image. The separate staging time measures archive extraction into the disposable workspace. Browser milestones are sampled every 50 ms.
