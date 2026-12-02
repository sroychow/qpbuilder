# UPES question paper builder

A static, form based question paper editor using the pre-loaded QP template. It generates a confidential setter cover sheet and a student paper with the logo, course details, instructions, and Question / Marks / CO columns.

**GitHub Pages serves static files and cannot execute a Python or LaTeX backend.** This project therefore supports two compilation arrangements:

| Mode | Where the editor runs | Where LaTeX runs | Hosting needed |
| --- | --- | --- | --- |
| Browser (default) | GitHub Pages | pdfTeX WebAssembly in a temporary browser worker | GitHub Pages only |
| Server (optional) | GitHub Pages | A stateless pdfLaTeX API | GitHub Pages and a separately hosted container |

The browser mode keeps questions and images in the user's tab. It downloads public TeX support files from SwiftLaTeX by filename. Those downloads require internet access; this version is not an offline application.

## Included features

- End semester, mid semester, supplementary and CCT presets.
- Editable sections, instructions, questions, marks, COs and paper metadata.
- Add, duplicate, move and delete questions; add or move sections.
- Text + math input, full LaTeX input, and shortcuts for equations, subparts and code.
- Optional OR alternatives with their own COs; marks counted once.
- PNG, JPEG and WebP figures, converted to PNG in memory and resized to at most 1600 pixels on the longest edge. PNG preserves diagrams; file size may increase for photographs.
- Up to four figures per question or alternative; captions and relative width controls.
- Live layout draft, generated LaTeX view, compiled PDF preview and downloads.
- Marks validation and required-field checks before compilation.
- Optional confidential cover sheet with setter information and SRE fields.
- US Letter, matching the supplied file, or A4.
- No accounts, autosave, localStorage, sessionStorage, IndexedDB, service worker, analytics, or question database.

## Start locally

Python 3.10+ is sufficient to serve the editor. Node 20+ is needed only to run the JavaScript tests.

From the extracted `UPES_QP_Builder` directory:

```bash
python3 scripts/prepare_compiler.py
python3 scripts/serve.py
```

The preparation command downloads the official SwiftLaTeX `v20022022` release and installs the browser engine under `web/vendor/swiftlatex/`. Those binaries are installed automatically by the supplied Pages workflow. They are not bundled in this source archive. The installer records the downloaded file hashes and retains upstream notices. It needs access to `api.github.com`, `github.com` and `raw.githubusercontent.com`.

If the compiler download fails, the editor and LaTeX ZIP export still work. Rerun the installer with working internet access, or select the optional server mode.

## Deploy on GitHub Pages

1. Create a GitHub repository, for example `upes-qp-builder`, with a `main` branch.
2. Add **the contents of this project directory** to the repository root. Keep `web`, `scripts`, `tests`, `package.json`, and `.github/workflows/pages.yml` in their current locations. Enable hidden files in your file manager so the `.github` directory is included.
3. Open the repository's **Settings → Pages**. Under **Build and deployment**, choose **GitHub Actions** as the source.
4. Push the files to `main`, or run **Actions → Check and deploy question paper builder → Run workflow**.
5. The workflow checks the model and source generation, downloads the compiler, and requires a real Chromium PDF compilation to pass. It publishes only `web/` after the checks pass.
6. Open the URL shown by the `deploy` job, normally `https://YOUR-USERNAME.github.io/upes-qp-builder/`.

Using Git locally:

```bash
git init
git add .
git commit -m "Add question paper builder"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/upes-qp-builder.git
git push -u origin main
```

All paths within the editor are relative, so both repository sites and `USERNAME.github.io` sites are supported. For another default branch, update `branches: [main]` in the workflow.

The workflow uses public compiler package downloads. If the upstream package service is unavailable, the PDF check intentionally stops publication. See the failed job log rather than bypassing that check.

## Use the editor

1. Select an examination and enter the course, programme, semester, duration, maximum marks and instructions.
2. Fill questions and assign marks and COs. A CO field can contain, for example, `CO1` or `CO1, CO2`.
3. Add any OR choice or image. Image width is relative to the question text column. Captions are ordinary text.
4. Open **Review & export**. Resolve missing questions or a marks mismatch.
5. Choose **Compile PDF**, inspect the PDF, and download it.
6. Download the **LaTeX + images ZIP** for a durable editable copy. This export is also available for unfinished papers. Keep the PNG files alongside `main.tex` when compiling elsewhere.

There is no automatic recovery or saved draft. Refreshing, closing or returning to a page restored from browser history creates a fresh session. Downloaded PDFs and ZIPs are explicit user exports and remain on the user's device.

The confidential cover sheet is a separate first page. Exclude it from student printing. The live layout draft shows it in an expandable panel below the student layout for convenience; its PDF placement is first.

## Examination patterns

Only the end-semester layout was supplied. Mid semester and CCT use **starter patterns** that must be checked against the institution's actual policy. They can be changed in `web/model.js`, or adjusted in the form.

| Preset | Section A | Section B | Section C | Total |
| --- | --- | --- | --- | --- |
| End semester | 5 × 4 | 4 × 10 | 2 × 20 | 100 |
| Supplementary | 5 × 4 | 4 × 10 | 2 × 20 | 100 |
| Mid semester (starter) | 5 × 2 | 4 × 5 | 2 × 10 | 50 |
| CCT (starter) | 5 × 5 | — | — | 25 |

Changing the examination format loads its section pattern. A confirmation is shown if work would be discarded. Course and setter details are retained; the maximum marks and duration use the selected preset.

## LaTeX input

**Text + math** escapes ordinary text such as `%`, `&`, `_` and `#`, preserving mathematics explicitly delimited by `$...$`, `$$...$$`, `\(...\)` or `\[...\]`.

```text
Calculate 50% of the value of $f(x)=x^2$ at $x=2$.
Find the integral \[I=\int_0^1 x^2\,dx.\]
```

**Full LaTeX** accepts the contents of a question cell directly. Escape special characters in ordinary text. Do not include `\documentclass`, a preamble, or `\begin{document}`. Use LaTeX commands for non-ASCII mathematics, for example `$\pi$` rather than a literal π. The bundled pdfTeX engine is intended for English text; arbitrary Unicode scripts require a different engine and fonts.

```latex
\begin{enumerate}
\item[(a)] State Euler's method. (5 marks)
\item[(b)] Solve $y'=x+y$ for two steps with $h=0.1$. (5 marks)
\end{enumerate}
```

```latex
Explain the output of the following program.
\begin{verbatim}
program sum_loop
  implicit none
  integer :: i, s
  s = 0
  do i = 1, 10
    s = s + i
  end do
  print *, s
end program sum_loop
\end{verbatim}
```

The template includes `geometry`, `amsmath`, `amssymb`, `graphicx`, `array`, `longtable` and `mathptmx`. Add further packages to `web/templates/soae.tex` if necessary; browser compilation also depends on their availability from the public package service.

The layout draft deliberately shows LaTeX markup; the **compiled PDF** renders mathematics and determines page breaks. It is not a screenshot of the web preview. The main table uses `longtable` to continue across pages and repeats its column headings. A question row cannot split across pages. Keep a question and its figures within one page; split unusually long content into separate rows. Figure height is limited to 28% of the printable text height. A requested figure width may reduce further to preserve that height limit.

## Change the template

The fixed print layout is in **`web/templates/soae.tex`**. The application substitutes `@@FIELD@@` tokens, escapes metadata, and fills the question rows. The source logo comes directly from the attached Word file and is in `web/assets/upes-logo.png`.

| File | Purpose |
| --- | --- |
| `web/index.html`, `web/styles.css` | Editor layout and responsive styling |
| `web/app.js` | Form interactions, uploads, preview and downloads |
| `web/model.js` | Exam presets, paper structure and validation |
| `web/latex.js` | Text escaping and LaTeX generation |
| `web/templates/soae.tex` | Fixed LaTeX question paper layout |
| `web/compiler.js`, `web/config.js` | Browser worker or optional server compilation |
| `web/zip.js` | Dependency-free ZIP creation |
| `backend/` | Optional stateless pdfLaTeX API and container |
| `.github/workflows/pages.yml` | Checks and deployment |

The template and assets are public static files when published to Pages. No confidential questions or setter details are committed by the application.

## Privacy and caching

"No cached memory" is implemented as **no persistence of question paper content**:

- No autosave or persistence APIs are used.
- Each compile creates a new worker and terminates it afterwards, releasing the in-memory TeX filesystem.
- Clear paper releases image and PDF object URLs and resets the paper state.
- Browser back/forward restoration resets the paper.
- Question content is not placed in URLs, application logs, analytics, requests to GitHub, or the compiler package service.
- Default browser compilation sends only public resource download requests, such as package and font filenames. Do not put confidential content into custom `\input{...}` filenames.
- This app cannot control operating system swap, browser crash/session restoration, extensions, downloaded files, or the browser's ordinary HTTP cache for public static assets. GitHub Pages does not provide per-file response-header controls. Do not interpret this design as guaranteed forensic erasure.

The development server sends `Cache-Control: no-store`. GitHub Pages may cache the public application, compiler and standard package files. These contain no question paper content. No service worker or offline cache is installed.