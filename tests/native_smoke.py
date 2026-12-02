#!/usr/bin/env python3
"""Compile generated sample sources with a normally configured native TeX Live."""
from pathlib import Path
import subprocess
import shutil
import sys

ROOT=Path(__file__).resolve().parents[1]
if not shutil.which('pdflatex'):
    raise SystemExit('Install TeX Live with pdfLaTeX first.')
for exam in ['end','mid','supplementary','cct']:
    directory=ROOT/'test-results/native'/exam
    if not (directory/'main.tex').is_file():
        raise SystemExit('Run node tests/export_samples.mjs first.')
    for _ in range(2):
        result=subprocess.run(['pdflatex','-no-shell-escape','-interaction=nonstopmode','-halt-on-error','main.tex'],cwd=directory,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=40)
        if result.returncode:
            print(result.stdout.decode(errors='replace')[-6000:]);sys.exit(1)
    assert (directory/'main.pdf').read_bytes().startswith(b'%PDF-')
    print(exam, 'PDF: PASS')
