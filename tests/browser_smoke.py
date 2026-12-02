#!/usr/bin/env python3
"""Functional editor checks; --require-compiler also exercises real browser pdfLaTeX.
Uses only synthetic paper data. Does not save browser screenshots as deliverables.
"""
import argparse
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
import threading
import tempfile
import shutil
from zipfile import ZipFile
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]

class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*args,base_path='',**kwargs):
        self.base_path=base_path
        super().__init__(*args,**kwargs)
    def translate_path(self,path):
        if self.base_path and path.startswith(self.base_path+'/'):path=path[len(self.base_path):]
        return super().translate_path(path)
    def log_message(self, *args): pass
    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()

def main(require_compiler,base_path=''):
    base_path='/' + base_path.strip('/') if base_path.strip('/') else ''
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(Handler, directory=str(ROOT/'web'),base_path=base_path))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    address = f'http://127.0.0.1:{server.server_port}'
    try:
        with sync_playwright() as playwright, tempfile.TemporaryDirectory() as temporary:
            import os
            browser = playwright.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE') or None)
            context=browser.new_context(viewport={'width':1512,'height':1050},accept_downloads=True)
            external=[]
            def route_guard(route):
                url=route.request.url
                if url.startswith(('http://','https://')) and not url.startswith(address+'/'):
                    external.append(url);route.abort()
                else:route.continue_()
            context.route('**/*',route_guard)
            page=context.new_page()
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(address+base_path+'/')
            page.wait_for_function('document.querySelector("#latex-source").textContent.includes("begin{document}")')
            page.get_by_role('button', name='Load example', exact=True).click()
            page.locator('[data-step="questions"]').click()
            assert page.locator('[data-question]').count() == 11
            first = page.locator('[data-question]').first
            first.locator('[data-qfield="text"]').first.fill('Calculate 50% of $x^2$ & explain the result.')
            first.get_by_role('button', name='Duplicate question 1', exact=True).click()
            assert page.locator('[data-question]').count() == 12
            page.locator('[data-step="review"]').click()
            assert page.locator('#compile').is_disabled()  # duplicated marks must block final output
            page.locator('[data-step="questions"]').click()
            page.locator('[data-question]').nth(1).get_by_role('button', name='Delete question 2', exact=True).click()
            page.locator('#confirm-yes').click()
            first = page.locator('[data-question]').first
            first.get_by_text('＋ Add OR choice', exact=True).click()
            first.locator('[data-alt] textarea').fill('State the quadratic formula for $ax^2+bx+c=0$.')
            # Tiny valid PNG figure, processed through the real upload path.
            import base64
            image = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAoAAAAKCAIAAAACUFjqAAAAFElEQVR4nGMMayhgwA2Y8MiNYGkAlX8BWnDOqHYAAAAASUVORK5CYII=')
            first.locator('[data-upload]').first.set_input_files({'name':'figure.png','mimeType':'image/png','buffer':image})
            page.wait_for_function('document.querySelectorAll(".image-card").length === 1')
            first = page.locator('[data-question]').first
            first.locator('[data-img-field="caption"]').fill('Synthetic test figure')
            last=page.locator('[data-question]').last
            last.locator('[data-qfield="mode"]').first.select_option('latex')
            last.locator('textarea').first.fill(r'''Explain the following loop and the notation $\mathbb{R}$.
\begin{verbatim}
program sum_loop
  integer :: i, s
  s=0
  do i=1,10
    s=s+i
  end do
end program sum_loop
\end{verbatim}
\begin{enumerate}
\item[(a)] Calculate the sum.
\item[(b)] Explain the loop.
\end{enumerate}''')
            page.locator('[data-step="review"]').click()
            assert page.locator('#compile').is_enabled()
            with page.expect_download() as event:
                page.locator('#download-source').click()
            source_path = Path(temporary)/'source.zip'
            event.value.save_as(source_path)
            with ZipFile(source_path) as archive:
                source = archive.read('main.tex').decode()
                assert r'50\% of $x^2$ \& explain' in source
                assert 'Synthetic test figure' in source
                assert len([n for n in archive.namelist() if n.endswith('.png')]) == 2
                assert archive.testzip() is None
            assert page.evaluate('localStorage.length') == 0
            assert page.evaluate('sessionStorage.length') == 0
            assert page.context.cookies() == []
            assert page.evaluate('navigator.serviceWorker.getRegistrations().then(x => x.length)') == 0
            if require_compiler:
                page.locator('#compile').click()
                page.wait_for_function('!!document.querySelector("#preview-pdf iframe") || (!document.querySelector("#compile")?.disabled && document.querySelector(".compile-status")?.textContent)', timeout=300000)
                if page.locator('#preview-pdf iframe').count()!=1:
                    message=page.locator('.compile-status').inner_text()
                    if page.locator('.log').count():message+='\n'+page.locator('.log').inner_text()
                    raise AssertionError(message)
                assert not external, f'Unexpected external requests: {external}'
                with page.expect_download() as event:
                    page.locator('#download-pdf').click()
                pdf_path = Path(temporary)/'paper.pdf';event.value.save_as(pdf_path)
                assert pdf_path.read_bytes().startswith(b'%PDF-')
            # No paper is recovered by refresh.
            page.reload()
            assert page.locator('[data-meta="course"]').input_value() == ''
            assert page.locator('#summary-filled').inner_text() == '0 / 11'
            # Responsive layout must not create horizontal page scrolling.
            page.set_viewport_size({'width':390,'height':844})
            assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
            assert not errors, errors
            assert not external, f'Unexpected external requests: {external}'
            browser.close()
        print('Browser form, images, OR choice, validation, source ZIP, refresh privacy and mobile layout: PASS')
        if require_compiler: print('Real browser LaTeX compilation and PDF download: PASS')
    finally:
        server.shutdown()

if __name__ == '__main__':
    parser = argparse.ArgumentParser();parser.add_argument('--require-compiler',action='store_true');parser.add_argument('--base-path',default='')
    args=parser.parse_args();main(args.require_compiler,args.base_path)
