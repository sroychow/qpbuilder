> Superseded by version 1.0.2. Apply FIX_PACKAGES.md instead; public package services are no longer used.

# Fix missing SwiftLaTeX format in GitHub Pages deployment

The original installer downloaded the JavaScript and WebAssembly engine but did not include its required `swiftlatexpdftex.fmt`. The engine tried to retrieve this format from a public package service during compilation. That request failed in the reported deployment. The traceback is from the PDF smoke test, not the Pages publishing step.

Version 1.0.1 downloads a pinned compatible format during installation, verifies its SHA-256, and includes it in the published site. The browser loads it into the worker before compilation. A small worker hook resolves this exact filename from the worker's memory filesystem, so it does not depend on the package service's format endpoint. The compiler still checks public package/font services and supports a fallback.

## Apply this update

Extract **the contents** of `UPES_QP_Format_Fix.zip` into your repository root, preserving the directory structure and replacing the matching files. Do not nest the extracted files inside an extra folder. Include `.github/workflows/pages.yml`, which may be hidden in your file manager.

For example, using a terminal:

```bash
unzip -o /path/to/UPES_QP_Format_Fix.zip -d /path/to/qpbuilder
cd /path/to/qpbuilder
git add .github/workflows/pages.yml README.md FIX_FORMAT.md package.json scripts/prepare_compiler.py web/compiler.js web/config.js tests/compiler.test.js tests/test_prepare_compiler.py tests/browser_smoke.py
git commit -m "Bundle and preload the SwiftLaTeX format"
git push
```

Pushing to `main` runs the updated workflow. You can also open **Actions → Check and deploy question paper builder → Run workflow** after committing the update. Re-running an old failed job without committing the fix executes the old code.

Keep the browser compilation test enabled. It now blocks external `.fmt` downloads, checks for a PDF, and only then permits deployment. The installer automatically upgrades an older installation, even if its `.js` and `.wasm` files are already present. Do not manually substitute a native TeX Live `.fmt`: format files must match the WebAssembly engine.

## Updated files

| File | Change |
| --- | --- |
| `scripts/prepare_compiler.py` | Install and verify the compatible format; add the local format resolver; detect incomplete installations |
| `web/compiler.js` | Verify and preload the local format; check public package services and fallback |
| `web/config.js` | Configure primary and fallback package services |
| `.github/workflows/pages.yml` | Run installer regressions; install the complete browser compiler |
| `tests/compiler.test.js` | Check format-loading order, missing/corrupt files and service fallback |
| `tests/test_prepare_compiler.py` | Check old installation upgrades and worker patching |
| `tests/browser_smoke.py` | Require a real PDF while blocking external format downloads |
| `package.json` | Run all JavaScript tests; version 1.0.1 |
| `README.md`, `FIX_FORMAT.md` | Updated setup and repair instructions |

## Verification and remaining dependency

All 12 JavaScript tests and four Python installer tests passed locally. The complete browser compile could not be rerun in the creation workspace because external binary downloads are blocked. GitHub Actions performs that check with the actual engine and format before publishing.

Public TeX packages and fonts still require a reachable, CORS-enabled package service. If the updated workflow reports that no configured package service is reachable, that is a separate dependency failure, now reported before TeX starts. Use your own compatible Texlive-Ondemand service in `web/config.js` if both public services are unavailable.

No question autosave, browser storage, accounts, or persistent user-content caching was introduced.
