# Thumbnail resource reuse

Native thumbnails reuse decoded GPU texture objects from the existing bounded material tail. Materials remain separate, so item colors and effects do not carry between items. Rendering on the shared thumbnail context is serialized; native model extraction remains parallel. Retiring a material preserves textures still referenced by another retained batch. The existing eight-batch / 32 MiB retention limit remains.

Validation: six real stock fixtures produce identical PNGs with fresh versus reused textures in the same browser context. The benchmark also checks four concurrent requests per fixture. A 48-render stress run retained 15 textures, two programs and one geometry at both early and late checkpoints. Loading responsiveness, cancellation and variation parity checks pass.

Initial software-renderer timings were 168.8 ms before versus 141.8 ms after for six warm thumbnails. These are exploratory measurements while FiveM is running, not an end-user performance guarantee. Cross-session PNG hashes vary, so visual validation uses fresh/reused comparisons within one context.

Run: `KCT_REUSE_PARITY=1 python tests/loading_pipeline_benchmark.py LABEL` with the test browser environment configured.
