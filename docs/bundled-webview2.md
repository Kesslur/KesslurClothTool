> Historical notes for versions 0.13.3–0.13.19. Current releases use the installed Evergreen Runtime; see [prerequisites](../PREREQUISITES.txt).

# Bundled Microsoft WebView2 — v0.13.3

The Windows x64 portable ZIP includes Microsoft Fixed Version WebView2 157.0.4341.60 under `WebView2/157.0.4341.60`. Keep that folder, `_internal`, and the executable together. Extract the complete archive to a local drive before opening it.

The app explicitly selects this runtime. It neither installs a global runtime nor depends on an installed Edge browser or Evergreen WebView2. Startup works offline without a runtime download or administrator prompt when extracted into a folder the user owns. Profiles remain under the user's LocalAppData.

On Windows 10, Microsoft's required app-container read/execute permissions are applied only to this app's runtime directory. Windows 11 does not need that additional step. Windows 10 behaviour is covered by scoped-command tests; a Windows 10 machine was not available for an end-to-end test.

Packaging pins the official Microsoft CAB URL, version and SHA256 in `tools/webview2-runtime.json`. The build verifies that hash and the Microsoft Authenticode signature and version of `msedgewebview2.exe`, retains all runtime files, and includes Microsoft's Fixed Version license and third-party notices.

The pinned runtime does not auto-update independently. Maintainers must refresh it from Microsoft's download page and ship the tested replacement in app updates. Normal application use needs no compiler or build tools.

Validation records the actual running browser executable path and runtime version, so an installed system runtime cannot silently make the bundled-runtime check pass. It does not remove or modify the computer's installed WebView2.

Sources: [Microsoft deployment instructions](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/distribution#the-fixed-version-runtime-distribution-mode), [official runtime downloads](https://developer.microsoft.com/en-us/microsoft-edge/webview2/).
