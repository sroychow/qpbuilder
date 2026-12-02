#!/usr/bin/env python3
"""Install official SwiftLaTeX release files into the static site. No npm build needed."""
import hashlib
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
BOOTSTRAP_VERSION = 1

# The upstream worker normally locates this file through its remote kpathsea
# callback. Resolve our explicitly preloaded format first, using the same C ABI.
# TeX packages continue to use the configured public package endpoint.
FORMAT_HOOK = r'''
/* QP_LOCAL_FORMAT_V1: format supplied by this deployment, never the package CDN. */
if (UTF8ToString(nameptr) === "swiftlatexpdftex.fmt") {
  const localFormat = WORKROOT + "/swiftlatexpdftex.fmt";
  if (!FS.analyzePath(localFormat).exists) return 0;
  if (typeof stringToNewUTF8 === "function") return stringToNewUTF8(localFormat);
  if (typeof allocateUTF8 === "function") return allocateUTF8(localFormat);
  const length = lengthBytesUTF8(localFormat) + 1;
  const pointer = _malloc(length);
  stringToUTF8(localFormat, pointer, length);
  return pointer;
}
'''

def patch_worker(data):
    source = data.decode('utf-8')
    if 'QP_LOCAL_FORMAT_V1' in source:
        return data
    pattern = r'(function\s+kpse_find_file_impl\s*\(\s*nameptr\s*,\s*format\s*,\s*_mustexist\s*\)\s*\{)'
    source, count = re.subn(pattern, lambda m: m[1] + FORMAT_HOOK, source)
    if count != 1:
        raise RuntimeError('The downloaded worker has an unexpected kpathsea API; refusing to install an unpatched compiler.')
    return source.encode('utf-8')

def installed(destination):
    try:
        manifest = json.loads((destination / 'release.json').read_text())
        if manifest.get('bootstrap_version') != BOOTSTRAP_VERSION:
            return False
        for name in REQUIRED:
            if hashlib.sha256((destination / name).read_bytes()).hexdigest() != manifest['sha256'][name]:
                return False
        return manifest['sha256'][FORMAT_NAME] == FORMAT_SHA256 and (destination / 'FORMAT-LICENSE').is_file() and (destination / 'LICENSE').is_file()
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
    checksums = {}
    for name, data in contents.items():
        if name.endswith('.wasm') and not data.startswith(b'\0asm'):
            raise RuntimeError('Downloaded file is not WebAssembly')
        (DEST / name).write_bytes(data)
        checksums[name] = hashlib.sha256(data).hexdigest()
    # Keep upstream notices and complete upstream source link with the distribution.
    (DEST / 'LICENSE').write_bytes(license_text)
    (DEST / 'FORMAT-LICENSE').write_bytes(format_license)
    manifest = {'release': TAG, 'source': release['html_url'], 'bootstrap_version': BOOTSTRAP_VERSION,
                'format_source': f'{FORMAT_SOURCE}/{FORMAT_NAME}', 'format_size': FORMAT_SIZE, 'sha256': checksums}
    (DEST / 'release.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print('Browser compiler installed. Serve web/ over HTTP, or deploy with GitHub Pages.')

if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        raise SystemExit(f'Compiler installation failed: {exc}\nCheck internet access to GitHub and rerun this script. Source export does not require the browser compiler.')
