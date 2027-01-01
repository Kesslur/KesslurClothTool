"""Measure the real thumbnail and texture queues while opening a large pack."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import archives
import native_assets
import server


def stage_pack(archive):
    started = time.perf_counter()
    warnings = []
    entries = archives.read_archive(
        archive, archive.suffix.lower(), sink=server.store_asset_file,
        stream_sink=server.store_asset_chunks, source_name=archive.name,
        warnings=warnings, data=server.DATA,
    )
    assets = server.import_records(entries, archive.stem)["assets"]
    models = sorted(
        (asset for asset in assets if asset["name"].lower().endswith(".ydd")),
        key=lambda asset: (asset.get("resourceName") or "", asset["name"]),
    )
    scopes = {}
    for asset in assets:
        scopes.setdefault(asset.get("resourceName"), []).append(asset)

    items = []
    seen = set()
    first_by_gender = {}
    textured = []
    variation_count = 0
    texture_ids = set()
    for model in models:
        name = model["name"]
        scope = model.get("resourceName")
        key = (model["id"], name, scope)
        if key in seen:
            continue
        seen.add(key)
        info = native_assets.clothing_info(name)
        component = info["component"]
        gender = "female" if name.lower().startswith("mp_f_") else "male"
        variations = native_assets.companion_textures(name, scopes[scope], True)
        variation_count += len(variations)
        texture_ids.update(asset["id"] for asset in variations)
        item = {
            "id": f"bench-{len(items)}", "name": Path(name).stem, "model": model["id"],
            "nativeSource": model["id"], "sourceName": name, "sourceResource": scope,
            "component": component, "slot": "accessories", "gender": gender,
            "visible": False, "bound": True, "colour": "#ffffff",
            "fit": {"position": [0, 0, 0], "rotation": [0, 0, 0], "scale": [1, 1, 1]},
        }
        items.append(item)
        first_by_gender.setdefault(gender, item["id"])
        if variations and item["id"] != first_by_gender[gender]:
            textured.append((item, variations[0]))
    if not textured:
        raise ValueError("The archive needs multiple drawables and at least one external texture variation.")
    selected, _ = min(
        textured,
        key=lambda pair: (
            pair[0]["component"] != "jbib",
            abs(pair[1]["size"] - 512 * 1024),
            pair[0]["name"],
        ),
    )
    project = {"format": "clothroom/1", "id": "benchmark", "name": "Preview benchmark",
               "gender": selected["gender"], "items": items, "assets": assets}
    server.project_path(project["id"]).write_text(json.dumps(project), encoding="utf-8")
    return selected, {
        "stagingSeconds": round(time.perf_counter() - started, 3), "files": len(assets),
        "models": len(items), "variationReferencesBeforeOpen": variation_count,
        "uniqueVariationFilesBeforeOpen": len(texture_ids), "sourceWarnings": len(warnings),
    }


MONITOR = r"""
window.previewBench = {marks: {}, counters: {}};
const bench = window.previewBench;
const elapsed = () => Math.round(performance.now());
function pending(id) {
  const element = document.getElementById(id);
  return Number((element?.getAttribute('aria-label') || element?.textContent || '')
    .match(/^[\d,]+/)?.[0]?.replaceAll(',', '') ?? -1);
}
function sample() {
  if (!window.clothroom) return;
  bench.marks.studioReadyMs ??= elapsed();
  const list = document.getElementById('item-list');
  if (!bench.marks.firstUsableThumbnailMs && list) {
    const bounds = list.getBoundingClientRect();
    const visible = [...list.querySelectorAll('.item-swatch img')].some(img => {
      const rect = img.getBoundingClientRect();
      return img.naturalWidth > 0 && rect.bottom > bounds.top && rect.top < bounds.bottom;
    });
    if (visible) bench.marks.firstUsableThumbnailMs = elapsed();
  }
  const thumbnails = pending('thumbnail-count');
  const variations = pending('variation-preview-count');
  bench.counters = {thumbnails, variations};
  if (thumbnails > 0) bench.marks.peakThumbnailQueue = Math.max(bench.marks.peakThumbnailQueue || 0, thumbnails);
  if (variations > 0) bench.marks.peakVariationQueue = Math.max(bench.marks.peakVariationQueue || 0, variations);
  if (thumbnails === 0 && bench.marks.firstUsableThumbnailMs)
    bench.marks.thumbnailQueueSettledMs ??= elapsed();
  // A peak above zero ensures the library has registered its variation jobs.
  if (variations === 0 && bench.marks.peakVariationQueue)
    bench.marks.variationQueueSettledMs ??= elapsed();
  if (bench.marks.selectionMs !== undefined) {
    const preview = document.querySelector('#texture-preview');
    const img = preview?.querySelector('img[draggable=true]');
    // A swatch is never draggable. The dataset gates delayed responses from a different item.
    if (preview?.dataset.textureItem === bench.selectedId && img?.naturalWidth > 0) {
      bench.marks.selectedFullPreviewMs ??= elapsed() - bench.marks.selectionMs;
      bench.fullResolution ??= [img.naturalWidth, img.naturalHeight];
    }
  }
}
setInterval(sample, 50);
"""


def measure(browser, url, selected, timeout, save_progress, configure_page=None):
    context = browser.new_context(viewport={"width": 1600, "height": 1000})
    page = context.new_page()
    errors = []
    texture_failures = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    def record_response(response):
        if response.url.endswith("/api/texture-swatch") and not response.ok:
            texture_failures.append(response.status)

    page.on("response", record_response)
    page.add_init_script(MONITOR)
    if configure_page:
        configure_page(page)
    deadline = time.monotonic() + timeout
    try:
        page.goto(url, wait_until="domcontentloaded")
        page.wait_for_function("() => !!window.clothroom", timeout=min(180, timeout)*1000)
        renderer = page.evaluate("""()=>{
            const gl=clothroom.room.renderer.getContext(), info=gl.getExtension('WEBGL_debug_renderer_info');
            return info ? gl.getParameter(info.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
        }""")
        count = page.evaluate("clothroom.project.items.length")
        page.locator("#search").fill(selected["name"])
        card = page.locator(f'#item-list [data-item="{selected["id"]}"] .item-copy')
        card.wait_for(timeout=30000)
        card.evaluate("""(card,id)=>{
            previewBench.selectedId=id;
            previewBench.marks.selectionMs=Math.round(performance.now());
            card.click();
        }""", selected["id"])
        # Restore the unfiltered library so the full queues can drain.
        page.locator("#search").fill("")
        next_progress = 0
        while time.monotonic() < deadline:
            data = page.evaluate("previewBench")
            data.update(renderer=renderer, models=count,
                        textureSwatchHttpFailures=len(texture_failures), pageErrors=errors)
            marks = data["marks"]
            milestones = (
                "firstUsableThumbnailMs", "selectedFullPreviewMs",
                "thumbnailQueueSettledMs", "variationQueueSettledMs",
            )
            done = data["counters"] == {"thumbnails": 0, "variations": 0} and all(
                marks.get(name) is not None for name in milestones
            )
            if done or time.monotonic() >= next_progress:
                data["thumbnailFailures"] = page.evaluate(
                    "clothroom.project.items.filter(item => item.thumbnailError).length"
                )
                data["finished"] = done
                save_progress(data)
                next_progress = time.monotonic() + 15
            if done:
                return
            page.wait_for_timeout(250)
        raise TimeoutError("Preview queues did not settle before the benchmark deadline.")
    finally:
        context.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="Real clothing ZIP, RAR or 7z pack")
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--browser", default=os.environ.get("KCT_TEST_BROWSER"))
    parser.add_argument("--native-bridge", type=Path, help="Use a specific built Native.exe")
    parser.add_argument("--gpu", action="store_true", help="Request hardware acceleration")
    parser.add_argument("--timeout", type=int, default=1800, help="Maximum seconds per open")
    args = parser.parse_args()
    archive = args.archive.resolve(strict=True)
    if args.native_bridge:
        native_assets.BRIDGE = args.native_bridge.resolve(strict=True)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    report = {
        "pack": archive.name, "archiveBytes": archive.stat().st_size,
        "version": (ROOT / "VERSION").read_text(encoding="utf-8").strip(),
        "nativeBridgeSha256": hashlib.sha256(native_assets.BRIDGE.read_bytes()).hexdigest(),
        "frontendBundleSha256": hashlib.sha256((ROOT / "app/runtime/main.js").read_bytes()).hexdigest(),
        "method": "Open the same staged project twice. Cold starts with empty preview caches. "
                  "Warm uses retained server caches and a fresh browser context.",
    }
    print(f"Staging {archive.name}", flush=True)
    (ROOT / "build").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="large-pack-preview-", dir=ROOT / "build", ignore_cleanup_errors=True) as scratch:
        server.DATA = Path(scratch)
        server.ASSETS = server.DATA / "assets"
        server.PROJECTS = server.DATA / "projects"
        server.ASSETS.mkdir()
        server.PROJECTS.mkdir()
        (server.DATA / "welcome-shown").touch()
        selected, workload = stage_pack(archive)
        report.update(workload=workload, selected=selected["name"])
        args.report.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(workload), flush=True)
        http = server.create_server(0)
        report_server_error = http.handle_error

        def handle_error(request, address):
            # Navigation and cancellation can close an in-flight preview socket.
            if not isinstance(sys.exc_info()[1], (ConnectionAbortedError, ConnectionResetError, BrokenPipeError)):
                report_server_error(request, address)

        http.handle_error = handle_error
        threading.Thread(target=http.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as playwright:
                options = {
                    "headless": True,
                    "args": (["--enable-gpu", "--use-angle=d3d11", "--disable-software-rasterizer"] if args.gpu
                             else ["--enable-unsafe-swiftshader", "--use-angle=swiftshader"]),
                }
                if args.browser:
                    options["executable_path"] = args.browser
                browser = playwright.chromium.launch(**options)
                url = f"http://127.0.0.1:{http.server_port}/?project=benchmark"
                for name in ("cold", "warm"):
                    def save_progress(data):
                        report[name] = data
                        args.report.write_text(json.dumps(report, indent=2), encoding="utf-8")
                        print(name, json.dumps(data), flush=True)
                    measure(browser, url, selected, args.timeout, save_progress)
                browser.close()
        finally:
            http.shutdown()
            http.server_close()


if __name__ == "__main__":
    main()
