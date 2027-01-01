# Verified list follow-up: 0.13.8

The reported civilian ZIP failure was reproduced: upload-chunk returned ERR_CONNECTION_TIMED_OUT. The updated app uses persistent local HTTP connections, verifies retransmitted chunks before acknowledging them, retries transient chunk failures, and hashes uploads incrementally. Completed uploads move to asset storage without another full-file read/copy.

Actual packaged imports: LEO ZIP, 1,971,258,309 compressed bytes, 395 models, 85.34 s in the prior build; civilian ZIP, 7,980,445,511 compressed bytes, 2,259 models, 367.67 s in the fixed build, no failed requests or JavaScript errors. These are functionality measurements, not comparable speed benchmarks. Originals were read only.

The three real RAR packs passed extraction, including SAFR: 1,620 supported files, 3,389,282,773 uncompressed bytes. A real 5.2 GB 7z archive initially failed Windows tar directory reading. Bundled upstream 7zr 26.06 now decodes 7z in a single pass and verifies each entry CRC. That pack passed: 12,501 supported files, 6,638,637,823 decoded bytes in 84.33 s. Complete decoder source and LGPL notices ship with the app.

Posed-geometry bounds replace cached bind-pose bounds for Focus and comparison framing. Exact 70s sheriff accessories were rendered at multiple angles and distances. Native meshes use anisotropic filtering; existing alpha/glass/hair regressions and variation pixel comparisons remain required.

Texture slots are tracked independently of content hashes so identical texture copies can still export with distinct A–Z names. Portable restore accepts up to 100,000 entries within the existing 40 GB limit, allowing combined source packs and generated thumbnails.

Artifacts: actual-archive-import.json, actual-rar-extraction.json, actual-7z-extraction.json and badge-*.png under tests/artifacts. Full unit and packaged end-to-end checks are recorded in build logs.

Next phase: match actual GTA V Legacy clothing/model rendering. Exact visual equivalence is not claimed by this update and requires matched reference captures.
