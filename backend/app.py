"""Optional stateless pdfLaTeX API. Default deployment uses browser compilation instead.

Run only inside the restricted container described in README.md when exposed to users.
No content is retained. Authentication and ingress request limits belong at your proxy.
"""
import asyncio
import io
import os
from pathlib import Path
import re
import resource
import subprocess
import tempfile
from zipfile import ZipFile, BadZipFile

from fastapi import FastAPI, Request
from fastapi.responses import Response, PlainTextResponse
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
origins = [s.strip() for s in os.getenv('ALLOWED_ORIGINS', 'http://localhost:8000,http://127.0.0.1:8000').split(',') if s.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=['POST'], allow_headers=['Content-Type'], allow_credentials=False)
LIMIT = 20 * 1024 * 1024
gate = asyncio.Semaphore(1)

@app.middleware('http')
async def no_store(request, call_next):
    response = await call_next(request)
    response.headers['Cache-Control'] = 'no-store, max-age=0'
    response.headers['Pragma'] = 'no-cache'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    return response

def limits():
    resource.setrlimit(resource.RLIMIT_CPU, (25, 25))
    resource.setrlimit(resource.RLIMIT_AS, (512 * 1024**2, 512 * 1024**2))
    resource.setrlimit(resource.RLIMIT_FSIZE, (24 * 1024**2, 24 * 1024**2))
    resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))

def compile_archive(payload):
    try:
        archive = ZipFile(io.BytesIO(payload))
    except BadZipFile:
        return 400, b'Upload a valid LaTeX source ZIP.'
    with archive, tempfile.TemporaryDirectory(prefix='qp-') as temporary:
        directory = Path(temporary)
        files = archive.infolist()
        if len(files) > 100 or sum(f.file_size for f in files) > LIMIT:
            return 413, b'Source archive is too large.'
        names = set()
        for member in files:
            name = member.filename
            if name in names:
                return 400, b'Duplicate archive filename.'
            names.add(name)
            # Never extract paths, styles, symlinks, executable files or precompiled formats.
            if not re.fullmatch(r'(main\.tex|upes-logo\.png|item-[0-9]+\.png|README\.txt)', name):
                return 400, b'Unexpected source filename.'
            (directory / name).write_bytes(archive.read(member))
        if not (directory / 'main.tex').is_file():
            return 400, b'main.tex is required.'
        environment = {'PATH': '/usr/local/bin:/usr/bin:/bin', 'HOME': temporary, 'TMPDIR': temporary,
                       'openin_any': 'p', 'openout_any': 'p', 'shell_escape': 'f',
                       'TEXMFOUTPUT': temporary, 'TEXMFVAR': temporary, 'TEXMFCONFIG': temporary}
        try:
            for _ in range(2):
                # The subprocess's file limit also bounds chatter from malformed TeX.
                log_file = directory / 'compiler-output.txt'
                with log_file.open('wb') as output:
                    run = subprocess.run(['pdflatex', '-no-shell-escape', '-interaction=nonstopmode', '-halt-on-error', 'main.tex'],
                                         cwd=temporary, env=environment, stdin=subprocess.DEVNULL,
                                         stdout=output, stderr=subprocess.STDOUT, timeout=30,
                                         preexec_fn=limits)
                if run.returncode:
                    with log_file.open('rb') as output:
                        output.seek(max(0, log_file.stat().st_size - 16000))
                        return 422, output.read()
            output = directory / 'main.pdf'
            if not output.is_file():
                return 422, b'LaTeX did not produce a PDF.'
            return 200, output.read_bytes()
        except subprocess.TimeoutExpired:
            return 422, b'LaTeX exceeded the 30-second time limit.'
        except FileNotFoundError:
            return 503, b'pdfLaTeX is not installed on this server.'
        except Exception:
            return 422, b'LaTeX compilation failed.'

@app.post('/compile')
async def compile_paper(request: Request):
    if request.headers.get('content-type', '').split(';')[0] != 'application/zip':
        return PlainTextResponse('Expected application/zip.', status_code=415)
    chunks = bytearray()
    async for chunk in request.stream():
        chunks.extend(chunk)
        if len(chunks) > LIMIT:
            return PlainTextResponse('Source archive exceeds 20 MB.', status_code=413)
    async with gate:
        status, result = await asyncio.to_thread(compile_archive, bytes(chunks))
    return Response(result, status_code=status, media_type='application/pdf' if status == 200 else 'text/plain',
                    headers={'Content-Disposition': 'inline; filename="question-paper.pdf"'} if status == 200 else {})
