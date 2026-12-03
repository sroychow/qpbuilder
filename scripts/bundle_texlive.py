#!/usr/bin/env python3
"""Stage an immutable TeX Live package subset for same-origin browser use.

Only build machines download from mirrors. No package server is used at runtime.
Archives are read as data, not extracted with tarfile.extractall().
"""
import hashlib
import io
import json
import lzma
from pathlib import Path, PurePosixPath
import re
import tarfile
import tempfile
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / 'web/vendor/texlive'
MIRRORS = [
    'https://ftp.math.utah.edu/pub/tex/historic/systems/texlive/2019/tlnet-final/',
    'https://ftp.tug.org/historic/systems/texlive/2019/tlnet-final/',
]
SEEDS = (
    'collection-basic', 'latex', 'latex-bin', 'latex-fonts', 'latexconfig',
    'l3kernel', 'l3packages', 'l3backend', 'amsmath', 'amsfonts', 'tools',
    'graphics', 'graphics-cfg', 'graphics-def', 'geometry', 'psnfss', 'times',
    'symbol', 'zapfding', 'helvetic', 'courier', 'cm', 'rsfs', 'hyphen-base',
    'knuth-lib', 'tex-ini-files', 'iftex', 'epstopdf-pkg', 'pdftex',
)
# mathptmx's zptmcm7y virtual font uses rsfs10 even without \\mathscr.
# Include every size used by the template's text and math font families.
TEMPLATE_FONTS = (
    'ptmr7t', 'ptmb7t', 'ptmri7t', 'ptmbi7t',
    'zptmcm7t', 'zptmcm7m', 'zptmcm7y', 'zptmcm7v',
    'cmr5', 'cmr7', 'cmr10', 'cmmi5', 'cmmi7', 'cmmi10',
    'cmsy5', 'cmsy7', 'cmsy10', 'cmex10', 'cmtt8', 'cmtt9', 'cmtt10', 'cmtt12',
    'msam5', 'msam7', 'msam10', 'msbm5', 'msbm7', 'msbm10',
    'rsfs5', 'rsfs7', 'rsfs10',
)
REQUIRED_NAMES = {
    'article.cls', 'size11.clo', 'geometry.sty', 'amsmath.sty', 'amssymb.sty',
    'array.sty', 'longtable.sty', 'graphicx.sty', 'mathptmx.sty', 'latex.ltx',
    'pdflatex.ini', 'pdftexconfig.tex', 'cmr10.tfm', 'cmr10.pfb', '8r.enc', 'ptmr7t.tfm', 'pdftex.map',
    'rsfs.map', 'rsfs5.pfb', 'rsfs7.pfb', 'rsfs10.pfb',
} | {name+'.tfm' for name in TEMPLATE_FONTS}
VERSION = 2
# Published frozen database checksum (texlive.tlpdb.sha512, 2020-03-10).
DATABASE_SHA512 = '6b18d0cfb1ee67616835ae73b0b157800c8de67e6f538341fb08c8723a87a402ec98e5eab16134371e0c5c194e9745c531f86388325807f73e866c0f5de5edd4'

def fetch(url,timeout=90):
    request=urllib.request.Request(url,headers={'User-Agent':'UPES-QP-Builder/1.0.2'})
    with urllib.request.urlopen(request,timeout=timeout) as response:
        return response.read()

def mirrored(path, expected=None, attempts=3, timeout=90):
    errors=[]
    for attempt in range(attempts):
        retryable=False
        for base in MIRRORS:
            try:
                data=fetch(base+path,timeout=timeout)
                if expected and hashlib.sha512(data).hexdigest()!=expected.lower():
                    raise ValueError('Archive SHA-512 does not match the frozen package database')
                return data,base
            except OSError as error:
                retryable=True
                errors.append(f'{base}: {type(error).__name__}')
            except ValueError as error:
                errors.append(f'{base}: {error}')
        if not retryable or attempt+1==attempts:break
        print(f'Retrying build dependency {path} ({attempt+2}/{attempts}).',flush=True)
        time.sleep(2**(attempt+1))
    raise RuntimeError(f'Could not download build dependency {path}: '+', '.join(errors))

def parse_database(text):
    packages={}
    for block in re.split(r'\n\s*\n',text):
        record={'depend':[],'runfiles':[],'execute':[],'docfiles':[]}
        section=None
        for line in block.splitlines():
            if line.startswith(' '):
                if section in ('runfiles','docfiles'):
                    record[section].append(line.strip())
                continue
            key,_,value=line.partition(' ')
            section=key
            if key in ('depend','execute'):record[key].append(value)
            elif key not in ('runfiles','docfiles'):record[key]=value.strip()
        if record.get('name'):packages[record['name']]=record
    return packages

def dependencies(database,seeds):
    selected=set()
    missing=set()
    pending=list(seeds)
    while pending:
        name=pending.pop()
        if name in selected or name.endswith('.ARCH') or name.startswith('setting_'):
            continue
        if name not in database:
            missing.add(name)
            continue
        selected.add(name)
        pending.extend(database[name]['depend'])
    if missing:
        raise RuntimeError('Frozen TeX packages are missing from the database: '+', '.join(sorted(missing)))
    return sorted(selected)

def normalize_path(name):
    name=name.removeprefix('./')
    path=PurePosixPath(name)
    if path.is_absolute() or '..' in path.parts or '\\' in name:
        raise ValueError(f'Unsafe path in TeX archive: {name}')
    parts=list(path.parts)
    if parts and parts[0] in ('RELOC','texmf-dist'):parts=parts[1:]
    return '/'.join(parts)

def runtime_path(name):
    return name.startswith(('tex/','fonts/','web2c/','bibtex/'))

def read_runtime_archive(data):
    files={}
    with tarfile.open(fileobj=io.BytesIO(data),mode='r:xz') as archive:
        for member in archive:
            name=normalize_path(member.name)
            if not member.isfile():continue
            if not runtime_path(name):continue
            if member.size>32*1024*1024:raise ValueError('Unexpectedly large runtime file')
            files[name]=archive.extractfile(member).read()
    return files

def priority(path):
    # LaTeX configuration precedes plain/ConTeXt files with identical basenames.
    if path.startswith('tex/latex/'):return (0,path)
    if path.startswith('tex/generic/'):return (1,path)
    if path.startswith('tex/plain/'):return (2,path)
    return (3,path)

def make_pdftex_map(files):
    entries={}
    for path in sorted(files):
        if not (path.startswith('fonts/map/dvips/') and path.endswith('.map')):continue
        # TeX map comments contain form feeds. splitlines() treats a form feed
        # as a new line, turning "% \\f New Century Schoolbook" into a font.
        for line in files[path].decode('latin1').split('\n'):
            clean=line.strip()
            if not clean or clean.startswith(('%','#')):continue
            key=clean.split()[0]
            # Prefer embeddable entries when multiple maps define a base font.
            if key not in entries or ('.pfb' in line and '.pfb' not in entries[key]):entries[key]=line
    if not entries:raise RuntimeError('No Type 1 font maps were found in the selected packages')
    for key,line in list(entries.items()):
        for urw,adobe in [('utm','ptm'),('uhv','phv'),('ucr','pcr'),('usy','psy'),('uzd','pzd')]:
            if key.startswith(urw):
                alias=adobe+key[len(urw):]
                entries.setdefault(alias,alias+line[len(key):])
    return ('% Generated from unmodified bundled TeX Live font map entries.\n'+'\n'.join(entries[k] for k in sorted(entries))+'\n').encode('latin1')

def virtual_font_dependencies(data):
    """Read font definitions, skipping glyph packets, in a standard TeX VF."""
    if len(data)<11 or data[:2]!=bytes((247,202)):
        raise ValueError('Invalid virtual font header')
    position=3+data[2]+8
    fonts=set()
    while position<len(data):
        opcode=data[position];position+=1
        if opcode==248:return fonts
        if opcode<=241:
            position+=4+opcode
        elif opcode==242:
            if position+12>len(data):break
            length=int.from_bytes(data[position:position+4],'big')
            position+=12+length
        elif 243<=opcode<=246:
            position+=opcode-242+12
            if position+2>len(data):break
            area_length,name_length=data[position:position+2];position+=2
            end=position+area_length+name_length
            if end>len(data):break
            fonts.add(PurePosixPath(data[position:end].decode('ascii')).name)
            position=end
        else:
            raise ValueError(f'Invalid virtual font opcode: {opcode}')
    raise ValueError('Truncated virtual font')

def font_dependency_packages(database,files):
    """Resolve undeclared VF metric dependencies using the pinned database."""
    available={PurePosixPath(path).name for path in files}
    missing={name+'.tfm' for path,data in files.items() if path.endswith('.vf')
             for name in virtual_font_dependencies(data) if name+'.tfm' not in available}
    if not missing:return []
    providers={name:set() for name in missing}
    for package,record in database.items():
        if not record.get('containerchecksum') or package.endswith('.ARCH'):continue
        for path in record['runfiles']:
            path=normalize_path(path)
            name=PurePosixPath(path).name
            if name in providers and path.startswith('fonts/tfm/'):
                providers[name].add(package)
    errors=[]
    for name,packages in sorted(providers.items()):
        if not packages:errors.append(name+' has no runtime provider in the frozen database')
        elif len(packages)>1:errors.append(name+' has ambiguous providers: '+', '.join(sorted(packages)))
    if errors:raise RuntimeError('Cannot resolve font dependencies: '+'; '.join(errors))
    return sorted({next(iter(packages)) for packages in providers.values()})

def validate_font_dependencies(files,font_map):
    """Check indirect metrics and the template fonts' embeddable outlines."""
    by_name={PurePosixPath(path).name:data for path,data in files.items()}
    virtual={}
    missing=set()
    for path,data in files.items():
        if not path.endswith('.vf'):continue
        references=virtual_font_dependencies(data)
        virtual[PurePosixPath(path).stem]=references
        for name in references:
            if name+'.tfm' not in by_name:
                missing.add(name+'.tfm (referenced by '+PurePosixPath(path).name+')')
    entries={line.split()[0]:line for line in font_map.decode('latin1').split('\n')
             if line.strip() and not line.lstrip().startswith(('%','#'))}
    pending=[name[:-4] for name in REQUIRED_NAMES if name.endswith('.tfm')]
    checked=set()
    while pending:
        name=pending.pop()
        if name in checked:continue
        checked.add(name)
        if name+'.tfm' not in by_name:
            missing.add(name+'.tfm');continue
        if name in virtual:
            pending.extend(virtual[name]);continue
        line=entries.get(name,'')
        resources=re.findall(r'<{1,2}\[?([^<>\s\"]+)',line)
        if not any(resource.endswith(('.pfb','.pfa','.t1')) for resource in resources):
            missing.add(name+' (no embeddable Type 1 font map entry)')
        for resource in resources:
            if resource not in by_name:missing.add(resource+' (font map for '+name+')')
    if missing:
        raise RuntimeError('The bundled font dependencies are incomplete: '+', '.join(sorted(missing)))

def write_bundle(files,packages,destination,database_hash):
    destination.mkdir(parents=True,exist_ok=True)
    files=dict(files)
    files['tex/generic/config/language.dat']=b'english hyphen.tex\n'
    files['tex/generic/config/language.def']=b'\\addlanguage{english}{hyphen}{}{2}{3}\n'
    # Build this format with the same WASM engine, not native pdfLaTeX.
    files['tex/latex/qp/pdflatex.ini']=b'\\input pdftexconfig.tex\n\\input latex.ltx\n\\endinput\n'
    font_map=make_pdftex_map(files)
    validate_font_dependencies(files,font_map)
    files['fonts/map/pdftex/qp/pdftex.map']=font_map
    files['fonts/map/dvips/qp/psfonts.map']=font_map
    names={}
    runtime_files={}
    digests={}
    for path in sorted(files,key=priority,reverse=True):
        name=PurePosixPath(path).name
        data=files[path]
        digest=hashlib.sha256(data).hexdigest()
        # Content address prevents traversal and file-name collisions in URLs.
        relative=f'files/{digest}'
        target=destination/relative
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(data)
        names[name]=relative
        names[path]=relative
        names['/qptex/'+digest]=relative
        names['/qptex/'+digest+PurePosixPath(path).suffix]=relative
        runtime_files[relative]=len(data)
        digests[relative]=digest
    # These generated files must win basename collisions.
    for path in ['tex/generic/config/language.dat','tex/generic/config/language.def',
                 'tex/latex/qp/pdflatex.ini','fonts/map/pdftex/qp/pdftex.map','fonts/map/dvips/qp/psfonts.map']:
        names[PurePosixPath(path).name]=names[path]
    missing=REQUIRED_NAMES-names.keys()
    if missing:raise RuntimeError('The bundled package set is incomplete: '+', '.join(sorted(missing)))
    manifest={'version':VERSION,'distribution':'TeX Live 2019 final (2020-03-10)',
              'database_sha256':database_hash,'packages':packages,'files':names,
              'sizes':runtime_files,'sha256':digests}
    manifest_bytes=json.dumps(manifest,sort_keys=True,separators=(',',':')).encode()
    (destination/'manifest.json').write_bytes(manifest_bytes)
    # Loaded by the worker before the upstream engine initializes.
    worker={'version':VERSION,'files':names}
    (destination/'manifest.js').write_text('self.QP_TEX_RUNTIME='+json.dumps(worker,sort_keys=True,separators=(',',':'))+';\n')
    (destination/'NOTICE.txt').write_text(
        'TeX Live 2019 final runtime subset for UPES question papers.\n'
        'The original files and notices remain unmodified except for the generated English-only language configuration and combined font map.\n'
        'Packages, source archives and their license information are in the frozen upstream repository:\n'+MIRRORS[0]+'\n'
        'Original runtime archives and available supplementary license/documentation archives are retained in archives/.\n'
        'See manifest.json package documentation fields for upstream archives that could not be retrieved.\n'
        'LaTeX files are generally LPPL; fonts and other packages retain their own licenses.\n')
    return manifest

def load_database():
    compressed,base=mirrored('tlpkg/texlive.tlpdb.xz')
    database_bytes=lzma.decompress(compressed)
    # Pin the uncompressed database, not a checksum downloaded alongside it.
    if hashlib.sha512(database_bytes).hexdigest()!=DATABASE_SHA512:
        raise RuntimeError('Frozen TeX package database failed its SHA-512 check')
    database=parse_database(database_bytes.decode('utf-8'))
    return database,database_bytes

def check_packages(database):
    selected=dependencies(database,SEEDS)
    names=set()
    for name in selected:
        for path in database[name]['runfiles']:
            path=normalize_path(path)
            if runtime_path(path):names.add(PurePosixPath(path).name)
    # These two files are deliberately generated by write_bundle().
    missing=REQUIRED_NAMES-{'pdftex.map','pdflatex.ini'}-names
    if missing:
        raise RuntimeError('The selected frozen packages do not provide required files: '+', '.join(sorted(missing)))
    return selected

def build(destination=DEST):
    database,database_bytes=load_database()
    selected=check_packages(database)
    destination=Path(destination)
    destination.mkdir(parents=True,exist_ok=True)
    archives=destination/'archives';archives.mkdir(exist_ok=True)
    files={};metadata=[];processed=set()
    def install_package(name):
        record=database[name]
        checksum=record.get('containerchecksum')
        if not checksum or not record['runfiles']:return
        print(f'Bundling TeX package: {name}',flush=True)
        data,_=mirrored(f'archive/{name}.tar.xz',checksum)
        (archives/f'{name}.tar.xz').write_bytes(data)
        files.update(read_runtime_archive(data))
        package_metadata={'name':name,'revision':record.get('revision'),'sha512':checksum}
        metadata.append(package_metadata)
        # Retain supplementary upstream documents when available. These are
        # not compiler inputs; a documentation mirror outage must not prevent
        # building an otherwise complete, checksum-verified runtime.
        if record.get('doccontainerchecksum') and any(re.search(r'(readme|licen[cs]e|copying|copyright|ofl\.)',p,re.I) for p in record['docfiles']):
            doc_path=f'archive/{name}.doc.tar.xz'
            package_metadata['documentation_sources']=[base+doc_path for base in MIRRORS]
            try:
                docs,_=mirrored(doc_path,record['doccontainerchecksum'],attempts=1,timeout=20)
            except RuntimeError as error:
                package_metadata['documentation_status']='unavailable'
                print(f'Warning: supplementary documentation for {name} is unavailable; continuing with verified runtime files. {error}',flush=True)
            else:
                (archives/f'{name}.doc.tar.xz').write_bytes(docs)
                package_metadata['documentation_status']='bundled'
    pending=selected
    while pending:
        for name in pending:
            install_package(name)
            processed.add(name)
        providers=font_dependency_packages(database,files)
        if not providers:break
        pending=sorted(set(dependencies(database,providers))-processed)
        if not pending:
            raise RuntimeError('Frozen font packages advertise missing metrics that their runtime archives did not provide: '+', '.join(providers))
        print('Adding indirect font dependency packages: '+', '.join(pending),flush=True)
    return write_bundle(files,metadata,destination,hashlib.sha256(database_bytes).hexdigest())

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--check-packages',action='store_true',help='Validate seeds, transitive dependencies and required file providers against the real frozen database without downloading package archives.')
    args=parser.parse_args()
    if args.check_packages:
        database,_=load_database()
        selected=check_packages(database)
        print(f'Validated {len(SEEDS)} requested packages and {len(selected)} packages including dependencies against the frozen database.')
    else:
        manifest=build()
        print(f'Bundled {len(manifest["packages"])} packages; {len(manifest["sizes"])} unique files.')
