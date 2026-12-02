#!/usr/bin/env python3
"""Install official SwiftLaTeX release files into the static site. No npm build needed."""
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import re
import urllib.request
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
TAG = 'v20022022'
API = f'https://api.github.com/repos/SwiftLaTeX/SwiftLaTeX/releases/tags/{TAG}'
DEST = ROOT / 'web/vendor/swiftlatex'
ENGINE_FILES = {'swiftlatexpdftex.js', 'swiftlatexpdftex.wasm'}
FORMAT_NAME = 'swiftlatexpdftex.fmt'
FORMAT_REVISION = '4d2217c4'
FORMAT_SOURCE = f'https://raw.githubusercontent.com/SwiftLaTeX/Texlive-Ondemand/{FORMAT_REVISION}'
FORMAT_SHA256 = '3134ef8cbfa829780fc0b63b5320fb680e8f895f0c7f48ecb82af159098760ec'
FORMAT_SIZE = 10360227
REQUIRED = ENGINE_FILES | {FORMAT_NAME}
BOOTSTRAP_VERSION = 2
RUNTIME_DEST = ROOT / 'web/vendor/texlive'

def recipe_hash():
    digest=hashlib.sha256()
    for name in ['prepare_compiler.py','bundle_texlive.py','texlive-worker.js','build_browser_format.py']:
        digest.update(name.encode());digest.update((ROOT/'scripts'/name).read_bytes())
    return digest.hexdigest()

def patch_worker(data):
    source = data.decode('utf-8')
    if 'QP_LOCAL_TEX_V2' in source:
        return data
    pattern = r'(function\s+kpse_find_file_impl\s*\(\s*nameptr\s*,\s*format\s*,\s*_mustexist\s*\)\s*\{)'
    source, count = re.subn(pattern, lambda m: m[1] + '\n/* QP_LOCAL_TEX_V2 */ return qpFindFile(nameptr,format);\n', source)
    if count != 1:
        raise RuntimeError('The downloaded worker has an unexpected kpathsea API; refusing to install an unpatched compiler.')
    adapter=(ROOT/'scripts/texlive-worker.js').read_text()
    return (adapter+'\n'+source).encode('utf-8')

def bundle_runtime():
    spec=importlib.util.spec_from_file_location('qp_texlive_bundle',ROOT/'scripts/bundle_texlive.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module.build(RUNTIME_DEST)

def installed(destination):
    try:
        manifest = json.loads((destination / 'release.json').read_text())
        if manifest.get('bootstrap_version') != BOOTSTRAP_VERSION:
            return False
        if manifest.get('recipe_sha256')!=recipe_hash():return False
        for name in REQUIRED:
            if hashlib.sha256((destination / name).read_bytes()).hexdigest() != manifest['sha256'][name]:
                return False
        runtime=json.loads((RUNTIME_DEST/'manifest.json').read_text())
        if runtime.get('version')!=2 or not (RUNTIME_DEST/'manifest.js').is_file():return False
        if not runtime.get('sizes') or 'article.cls' not in runtime.get('files',{}):return False
        if hashlib.sha256((RUNTIME_DEST/'manifest.json').read_bytes()).hexdigest()!=manifest.get('runtime_manifest_sha256'):return False
        for path,size in runtime['sizes'].items():
            if not re.fullmatch(r'files/[a-f0-9]{64}',path):return False
            if (RUNTIME_DEST/path).stat().st_size!=size:return False
        format_ok=manifest.get('format_origin')=='built-with-bundled-texlive' or manifest['sha256'][FORMAT_NAME]==FORMAT_SHA256
        return format_ok and (destination / 'FORMAT-LICENSE').is_file() and (destination / 'LICENSE').is_file()
    except (OSError, ValueError, KeyError):
        return False

def fetch(url):
    request = urllib.request.Request(url, headers={'User-Agent': 'UPES-QP-Builder', 'Accept': '*/*'})
    with urllib.request.urlopen(request, timeout=90) as response:
        return response.read()

def main():
    DEST.mkdir(parents=True, exist_ok=True)
    if installed(DEST):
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
                if base in ENGINE_FILES:
                    contents[base] = archive.read(name)
        if ENGINE_FILES <= contents.keys():
            break
    if ENGINE_FILES - contents.keys():
        raise RuntimeError(f'Missing compiler files: {ENGINE_FILES - contents.keys()}')
    print('Downloading the pinned SwiftLaTeX LaTeX format.')
    format_data = fetch(f'{FORMAT_SOURCE}/{FORMAT_NAME}')
    if len(format_data) != FORMAT_SIZE or hashlib.sha256(format_data).hexdigest() != FORMAT_SHA256:
        raise RuntimeError('The downloaded LaTeX format does not match the pinned version; refusing to install it.')
    contents[FORMAT_NAME] = format_data
    contents['swiftlatexpdftex.js'] = patch_worker(contents['swiftlatexpdftex.js'])
    license_text = fetch(f'https://raw.githubusercontent.com/SwiftLaTeX/SwiftLaTeX/{TAG}/LICENSE')
    format_license = fetch(f'{FORMAT_SOURCE}/LICENSE')
    bundle_runtime()
    checksums = {}
    for name, data in contents.items():
        if name.endswith('.wasm') and not data.startswith(b'\0asm'):
            raise RuntimeError('Downloaded file is not WebAssembly')
        (DEST / name).write_bytes(data)
        checksums[name] = hashlib.sha256(data).hexdigest()
    # Keep upstream notices and complete upstream source link with the distribution.
    (DEST / 'LICENSE').write_bytes(license_text)
    (DEST / 'FORMAT-LICENSE').write_bytes(format_license)
    manifest = {'release': TAG, 'source': release['html_url'], 'bootstrap_version': BOOTSTRAP_VERSION,'recipe_sha256':recipe_hash(),
                'format_source': f'{FORMAT_SOURCE}/{FORMAT_NAME}', 'format_origin':'upstream-bootstrap',
                'runtime_manifest_sha256':hashlib.sha256((RUNTIME_DEST/'manifest.json').read_bytes()).hexdigest(),
                'format_size': FORMAT_SIZE, 'sha256': checksums}
    (DEST / 'release.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print('Engine and TeX packages installed. Run python3 scripts/build_browser_format.py to generate the matching browser format before deployment.')

if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        raise SystemExit(f'Compiler installation failed: {exc}\nCheck internet access to GitHub and rerun this script. Source export does not require the browser compiler.')
