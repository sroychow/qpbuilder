# Remove the public TeX package service dependency

Version **1.0.2** supersedes the previous format-only fix. Both public SwiftLaTeX package services were unreachable in the reported build. Changing their URL or adding another fallback does not make this deployment reliable.

This update publishes the required macro packages, font metrics, font maps and font files with the site. The browser's file resolver reads only files on the site's own origin or its private memory filesystem. It never asks a public TeX package service for a missing file.

The build also generates the LaTeX format with the actual WebAssembly engine and the same bundled macro files. This avoids depending on compatibility between unrelated formats and package versions.

## Apply the update

1. Extract the contents of `UPES_QP_Self_Contained_Fix.zip` into the root of your `qpbuilder` repository, replacing matching files and preserving folders. Include the hidden `.github` directory.
2. Commit and push all the updated and newly added files. This starts the updated workflow on `main`.
3. Wait for the package-bundling step, format-generation step and real PDF test to finish. The first build downloads the compiler and frozen TeX package archives and can take several minutes.

Do not re-run a job from the old commit: it still uses the public-service-dependent code. Do not disable the PDF check.

The patch includes these new build files, all of which must be committed:

- `scripts/bundle_texlive.py`
- `scripts/texlive-worker.js`
- `scripts/build_browser_format.py`
- `tests/test_bundle_texlive.py`
- `tests/texlive-worker.test.js`

It also replaces the installer, browser compiler/configuration, workflow, relevant tests and documentation. No separate backend or CORS proxy is required for the default browser mode.

## What the workflow checks

The workflow downloads a frozen TeX Live package set using checksums from its package database. It stages ordinary static files under `web/vendor/texlive/`, then generates the format with Chromium and the actual WASM compiler. Finally it tests the form, images, OR choice, code listing, mathematics, source export and PDF compilation under `/qpbuilder/` while blocking external browser requests. Publication happens only after those checks pass.

Build-time downloads still need internet access to GitHub and the TeX Live archive mirrors. Users of the published site need only access to the site itself. This does not create an offline/service-worker cache.

## Local use

```bash
python3 -m pip install playwright
python3 -m playwright install chromium
python3 scripts/prepare_compiler.py
python3 scripts/build_browser_format.py
python3 tests/browser_smoke.py --require-compiler --base-path /qpbuilder
python3 scripts/serve.py
```

The app still keeps user content only in the current tab. Refreshing clears it. Public static compiler/package files may use normal browser HTTP caching; no user questions are saved.

## Validation limits

Local unit tests check the installer, package handling and actual resolver JavaScript using synthetic inputs. A complete WASM compile could not be executed in the creation workspace because binary downloads are blocked and Chromium is unavailable. The revised GitHub Actions workflow performs the real format and PDF build with all external browser requests blocked. That check remains required before deployment.
