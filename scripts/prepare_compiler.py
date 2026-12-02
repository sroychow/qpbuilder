#!/usr/bin/env python3
"""Install official SwiftLaTeX release files into the static site. No npm build needed."""
import hashlib
import io
import json
from pathlib import Path
import urllib.request
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
TAG = 'v20022022'
API = f'https://api.github.com/repos/SwiftLaTeX/SwiftLaTeX/releases/tags/{TAG}'
DEST = ROOT / 'web/vendor/swiftlatex'
REQUIRED = {'swiftlatexpdftex.js', 'swiftlatexpdftex.wasm'}

def fetch(url):
    request = urllib.request.Request(url, headers={'User-Agent': 'UPES-QP-Builder', 'Accept': '*/*'})
    with urllib.request.urlopen(request, timeout=90) as response:
        return response.read()

def main():
    DEST.mkdir(parents=True, exist_ok=True)
    if all((DEST / name).is_file() and (DEST / name).stat().st_size > 1000 for name in REQUIRED) and (DEST / 'LICENSE').is_file() and (DEST / 'release.json').is_file():
        print('Browser compiler already installed.')
        return
    release = json.loads(fetch(API))
    if release.get('tag_name') != TAG:
        raise RuntimeError('Unexpected compiler release tag')
    assets = [a for a in release['assets'] if a['name'].lower().endswith('.zip')]
    if not assets:
        raise RuntimeError(f'No compiler ZIP in official release {TAG}. See {release["html_url"]}')
    contents = {}
    for asset in assets:
        print(f'Downloading official SwiftLaTeX {TAG}: {asset["name"]}')
        with ZipFile(io.BytesIO(fetch(asset['browser_download_url']))) as archive:
            for name in archive.namelist():
                base = name.rsplit('/', 1)[-1]
                if base in REQUIRED:
                    contents[base] = archive.read(name)
        if REQUIRED <= contents.keys():
            break
    if REQUIRED - contents.keys():
        raise RuntimeError(f'Missing compiler files: {REQUIRED - contents.keys()}')
    license_text = fetch(f'https://raw.githubusercontent.com/SwiftLaTeX/SwiftLaTeX/{TAG}/LICENSE')
    checksums = {}
    for name, data in contents.items():
        if name.endswith('.wasm') and not data.startswith(b'\0asm'):
            raise RuntimeError('Downloaded file is not WebAssembly')
        (DEST / name).write_bytes(data)
        checksums[name] = hashlib.sha256(data).hexdigest()
    # Keep upstream notices and complete upstream source link with the distribution.
    (DEST / 'LICENSE').write_bytes(license_text)
    manifest = {'release': TAG, 'source': release['html_url'], 'sha256': checksums}
    (DEST / 'release.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print('Browser compiler installed. Serve web/ over HTTP, or deploy with GitHub Pages.')

if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        raise SystemExit(f'Compiler installation failed: {exc}\nCheck internet access to GitHub and rerun this script. Source export does not require the browser compiler.')
