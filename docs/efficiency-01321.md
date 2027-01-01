# Reliability and simpler workflows — 0.13.21

- Automatic game, workspace space and graphics health checks. App status & storage is available under Getting started. Missing game files can be configured with the native folder picker.
- Explicit Edit/Equip remains the interaction model. Preparing a replacement keeps the current same-character outfit visible and allows camera controls. Superseded requests are aborted or discarded before scene commit.
- Exact model content hashes remember user-confirmed gender/category choices. Canonical filenames take priority. Both-gender choices recreate paired items; low-confidence automatic suggestions are not memorized as confirmed choices.
- A failed archive within a multi-file import rolls back that archive, retains successful imports and retries only failed selections. Content and resource identities prevent duplicate library items.
- Export remembers the FiveM version independently of the project. Split limits stay under Advanced; target presets are applied automatically after the first choice.
- A finished-export dialog shows the actual saved path in the desktop app, reveals that file in Explorer, and copies instructions read from the generated archive. Remaining review findings and external dependencies stay visible. The optional browser mode shows its download handoff instead.
- Recovery checkpoints are separate from saved project files, limited to explicitly saved projects, coalesced while busy and based on a saved-version fingerprint. An older request cannot supersede a later save. Startup offers Recover edits or Keep saved version. Clean discard waits for any journal write and removes it. Project history writes are atomic and skip damaged entries.
- Only native-cache, cloth-cache and stock-preview-packets qualify for automatic cleanup. Launch-time cleanup targets files older than 14 days or above the selected budget, retains files modified in the last 24 hours, skips links/junctions and skips an active workspace. Assets, projects, history, defaults and recovery are excluded. Cache policy can be changed or disabled in App status & storage.

No renderer or shader changes, installer downloads, or project-format migration are introduced. WebView2 remains a separate Evergreen prerequisite.
