# Remove the public TeX package service dependency

## Current correction: remove GitHub API release discovery

The pinned SwiftLaTeX release and ZIP filename are already known. The installer no longer calls `api.github.com` to discover them. It downloads the public release asset directly from `https://github.com/SwiftLaTeX/SwiftLaTeX/releases/download/v20022022/20-02-2022.zip`. This removes the unauthenticated API quota from this installation path; no GitHub token or workflow environment variable is needed for it. Download errors now identify the failing URL.

Apply the complete updated `UPES_QP_Self_Contained_Fix.zip` at the repository root and commit all extracted changes, including `scripts/prepare_compiler.py` and `tests/test_prepare_compiler.py`. The existing format and browser PDF steps remain required. Tests verify the direct first request, the absence of API requests throughout a simulated complete installation, the retained format checks, and that a complete existing installation does not download again. Live binary download and browser compilation could not be verified in this workspace.

## Earlier correction: resolve indirect font packages automatically

The Times package also contains `zpzccmry.vf`, which references `pzcmi8r.tfm` from `zapfchan`. The earlier validator correctly found this missing metric, but the bundler still depended on a manually selected package list to supply it.

The bundler now finds providers for missing virtual-font metrics in the checksum-pinned frozen package database, installs those packages and their declared dependencies, then repeats until the included virtual fonts' metrics are complete. Added archives pass the same SHA-512 checks as the original seeds. Ambiguous or absent providers, corrupt archives, and a provider archive missing its advertised file still fail explicitly. Each package is installed at most once, and an inconsistent database/archive pair cannot cause an infinite loop.

Apply the complete `UPES_QP_Self_Contained_Fix.zip` at the repository root, replacing matching files, then commit and push all changes. It includes the matching `scripts/bundle_texlive.py` and `tests/test_bundle_texlive.py`; replace them together. The workflow does not need another edit for this correction. An expected new log line is `Adding indirect font dependency packages: zapfchan`.

Regression tests exercise repeated dependency resolution across multiple packages, declared package dependencies, ambiguous and absent providers, inconsistent archives and checksum failures. A local check using installed font files reproduces the exact `zpzccmry.vf` / `pzcmi8r.tfm` failure and resolves it through `zapfchan`. These checks do not constitute a full download of the frozen 2019 packages or a SwiftLaTeX browser compilation; the GitHub Actions PDF test remains required.

## Earlier correction: documentation mirror timeout

Replace `scripts/bundle_texlive.py` with the updated file, commit and push a new commit. A failure downloading `archive/unicode-data.doc.tar.xz` is a supplementary documentation download failure, not a missing compiler input. Previously this stopped the whole installation.

Documentation archives now use a shorter timeout and become a warning when unavailable. The manifest records the omitted documentation archive's upstream URLs. Original runtime archives and the notices within them are retained; available documentation archives are still retained as well. Required runtime downloads remain mandatory, retain their checksum checks and retry transient network errors across both mirrors up to three rounds with a short delay. Corrupt downloads are never installed.

Regression tests exercise the build with a documentation timeout and confirm that it still writes a runtime manifest. A separate runtime-archive timeout test confirms that installation still fails and no new manifest is written. These tests simulate network responses; they do not verify that the public mirrors are currently reachable.

## Earlier correction: missing rsfs10.tfm during PDF output

Replace `scripts/bundle_texlive.py` with the updated file, commit and push. The essential package correction is adding `'rsfs'` to `SEEDS`. `mathptmx` uses the Times virtual font `zptmcm7y.vf`, which internally references `rsfs10.tfm`. Supplying only the Times metrics leaves this dependency missing. The RSFS package supplies its metrics, Type 1 outlines and font map, including sizes 5, 7 and 10.

The updated script checks the template font families, reads bundled virtual fonts to find indirect metric dependencies, and checks that the template fonts' maps reference bundled outlines and encodings. It also fixes a separate map-parser bug: Python's `splitlines()` treats the form feed in the comment `% \f New Century Schoolbook` as a newline, incorrectly adding a font called `New`. Font maps are now split on LF only.

The installer hashes its build scripts, so this change automatically rebuilds the runtime; no manual cache deletion or workflow edit is required with the current workflow. Keep the format-generation and browser PDF checks enabled.

Verification: a native pdfTeX compilation with the RSFS metrics deliberately absent reproduced the reported missing-font failure. Restoring the RSFS metrics and outlines allowed the same document to compile in two passes with Times, script mathematics, blackboard-bold mathematics and a longtable. The font-map warning about `New` disappeared. This native check and the regression tests do not constitute a full SwiftLaTeX/WASM browser run; that final check still runs in GitHub Actions.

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

## Correction for the missing tetex error

Remove `tetex` from the `SEEDS` tuple in `scripts/bundle_texlive.py`; it is not a package in this frozen database. No replacement seed is needed for this correction. Commit and push the edited file. The current installer also reports missing packages together and the workflow runs `python scripts/bundle_texlive.py --check-packages` against the real frozen database before downloading the compiler.

## Browser runtime incomplete or outdated during the PDF test

Run `python scripts/build_browser_format.py` immediately before the PDF smoke test, after Playwright/Chromium installation and after `prepare_compiler.py`, in the same job. The installer sets `format_origin` to `upstream-bootstrap`; format generation updates it to `built-with-bundled-texlive`. The app requires that generated-format state.

Update the existing active workflow file under `.github/workflows/`. Copying only visible files can miss this hidden directory. The complete `pages.yml` supplied with this correction includes format generation, then a metadata/size/checksum check, then the PDF test under `/qpbuilder/`. The metadata check prints the actual version and format status if files are mixed or a step is missing. Commit the workflow update before starting a new run.

## INITEX succeeds but returns a hashed format filename

If the log says `Beginning to dump on file <hash>.fmt`, INITEX generated the format, but the upstream worker looks for `pdflatex.fmt`. Version 1.0.2's format builder is corrected to fetch the bundled init entry and preload it in worker memory as `pdflatex.ini` before `compileformat`. This keeps the entry basename and output job name stable. Replace `scripts/build_browser_format.py` with the corrected file, commit and push.

The regression checks run the actual format-builder JavaScript with the actual local resource resolver and a worker-protocol harness. A native pdfTeX INITEX test also reproduces the hashed/stable input-name behavior. These checks do not substitute for running the full WASM compilation in GitHub Actions.
