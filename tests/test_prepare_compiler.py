import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

spec=importlib.util.spec_from_file_location('prepare_compiler',Path(__file__).resolve().parents[1]/'scripts/prepare_compiler.py')
installer=importlib.util.module_from_spec(spec);spec.loader.exec_module(installer)

class CompilerInstallTests(unittest.TestCase):
    def test_legacy_install_is_incomplete_even_with_engine_files(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for name in installer.ENGINE_FILES|{'LICENSE'}:(root/name).write_bytes(b'existing')
            (root/'release.json').write_text(json.dumps({'release':installer.TAG}))
            self.assertFalse(installer.installed(root))

    def test_installs_format_upgrades_worker_and_checks_complete_install(self):
        fmt=b'synthetic format for isolated installer tests'
        data=io.BytesIO()
        with ZipFile(data,'w') as z:
            z.writestr('release/swiftlatexpdftex.js','function kpse_find_file_impl(nameptr,format,_mustexist){return 123;}')
            z.writestr('release/swiftlatexpdftex.wasm',b'\0asm1234')
        release={'tag_name':installer.TAG,'html_url':'https://github.com/example/release','assets':[{'name':'engines.zip','browser_download_url':'https://github.com/example/engines.zip'}]}
        def fetch(url):
            if url==installer.API:return json.dumps(release).encode()
            if url.endswith('engines.zip'):return data.getvalue()
            if url.endswith('.fmt'):return fmt
            return b'license text'
        with tempfile.TemporaryDirectory() as folder, patch.object(installer,'DEST',Path(folder)),patch.object(installer,'RUNTIME_DEST',Path(folder)/'texlive'),patch.object(installer,'FORMAT_SIZE',len(fmt)),patch.object(installer,'FORMAT_SHA256',hashlib.sha256(fmt).hexdigest()),patch.object(installer,'fetch',side_effect=fetch),contextlib.redirect_stdout(io.StringIO()):
            def bundle():
                runtime=Path(folder)/'texlive';runtime.mkdir(exist_ok=True)
                key='files/'+'a'*64
                (runtime/'files').mkdir(exist_ok=True)
                (runtime/key).write_bytes(b'article')
                (runtime/'manifest.json').write_text(json.dumps({'version':2,'sizes':{key:7},'files':{'article.cls':key}}))
                (runtime/'manifest.js').write_text('self.QP_TEX_RUNTIME={version:2,files:{}};')
            with patch.object(installer,'bundle_runtime',side_effect=bundle):installer.main()
            self.assertEqual((Path(folder)/installer.FORMAT_NAME).read_bytes(),fmt)
            self.assertIn('QP_LOCAL_TEX_V2',(Path(folder)/'swiftlatexpdftex.js').read_text())
            self.assertTrue(installer.installed(Path(folder)))
            with patch.object(installer,'fetch',side_effect=AssertionError('Complete install must not redownload')):installer.main()
            (Path(folder)/installer.FORMAT_NAME).unlink()
            self.assertFalse(installer.installed(Path(folder)))

    def test_worker_hook_does_not_depend_on_whitespace_or_apply_twice(self):
        source=b'function kpse_find_file_impl (nameptr, format, _mustexist) {return 0;}'
        patched=installer.patch_worker(source)
        self.assertEqual(patched.count(b'QP_LOCAL_TEX_V2'),1)
        self.assertEqual(installer.patch_worker(patched),patched)
        with self.assertRaises(RuntimeError):installer.patch_worker(b'unexpected upstream API')

    def test_format_resolver_returns_a_c_string_for_the_preloaded_worker_file(self):
        # Exercise the injected callback's C-string ABI, rather than only looking
        # for a marker in generated JavaScript. No filename uses upstream lookup.
        source=installer.patch_worker(b'function kpse_find_file_impl(nameptr,format,_mustexist){return 123;}')
        script=r'''
const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
const source=fs.readFileSync(0,'utf8'),heap=new Uint8Array(1024);
let requested='swiftlatexpdftex.fmt',exists=true;
const context={WORKROOT:'/work',UTF8ToString:()=>requested,importScripts:()=>{},QP_TEX_RUNTIME:{version:2,files:{}},
 FS:{analyzePath:p=>({exists:exists&&p==='/work/swiftlatexpdftex.fmt'})},
 lengthBytesUTF8:s=>Buffer.byteLength(s),_malloc:()=>64,
 stringToUTF8:(s,p,n)=>{const b=Buffer.from(s);assert.equal(n,b.length+1);heap.set(b,p);heap[p+b.length]=0;}};
context.self=context;vm.createContext(context);vm.runInContext(source,context);
assert.equal(context.kpse_find_file_impl(1,10,1),64);
const end=heap.indexOf(0,64);
assert.equal(Buffer.from(heap.slice(64,end)).toString(),'/work/swiftlatexpdftex.fmt');
exists=false;assert.equal(context.kpse_find_file_impl(1,10,1),0);
requested='article.cls';assert.equal(context.kpse_find_file_impl(1,26,1),0);
'''
        subprocess.run(['node','-e',script],input=source,check=True,capture_output=True)

if __name__=='__main__':unittest.main()
