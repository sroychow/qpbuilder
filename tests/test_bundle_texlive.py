import hashlib
import importlib.util
import io
import json
import lzma
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('bundle_texlive',Path(__file__).resolve().parents[1]/'scripts/bundle_texlive.py')
bundle=importlib.util.module_from_spec(spec);spec.loader.exec_module(bundle)

def archive(files):
    out=io.BytesIO()
    with tarfile.open(fileobj=out,mode='w:xz') as tar:
        for name,data in files.items():
            member=tarfile.TarInfo(name);member.size=len(data);tar.addfile(member,io.BytesIO(data))
    return out.getvalue()

class BundleTests(unittest.TestCase):
    def test_package_database_and_transitive_dependencies_ignore_native_binaries(self):
        text='name seed\ndepend base\ndepend engine.ARCH\nrunfiles size=1\n RELOC/tex/latex/demo.sty\n\nname base\ndepend seed\nrunfiles size=1\n texmf-dist/tex/generic/base.tex\n'
        db=bundle.parse_database(text)
        self.assertEqual(bundle.dependencies(db,['seed']),['base','seed'])
        self.assertEqual(db['seed']['runfiles'],['RELOC/tex/latex/demo.sty'])
        with self.assertRaises(RuntimeError):bundle.dependencies(db,['does-not-exist'])

    def test_archives_are_read_as_data_and_relocated_paths_are_normalized(self):
        data=archive({'RELOC/tex/latex/base/article.cls':b'class','texmf-dist/fonts/tfm/cm.tfm':b'font','bin/program':b'not shipped'})
        self.assertEqual(bundle.read_runtime_archive(data),{'tex/latex/base/article.cls':b'class','fonts/tfm/cm.tfm':b'font'})
        for path in ['../escape','/tmp/escape','RELOC/tex/../../escape']:
            with self.assertRaises(ValueError):bundle.read_runtime_archive(archive({path:b'bad'}))

    def test_font_maps_include_base_fourteen_aliases_with_bundled_font_files(self):
        data=bundle.make_pdftex_map({'fonts/map/dvips/times/utm.map':b'utmr8r NimbusRoman <8r.enc <utmr8a.pfb\n'})
        self.assertIn(b'ptmr8r NimbusRoman <8r.enc <utmr8a.pfb',data)

    def test_manifest_prefers_latex_and_uses_content_addressed_static_paths(self):
        files={'tex/plain/article.cls':b'plain','tex/latex/base/article.cls':b'\\ProvidesClass{article}',
               'fonts/map/dvips/cm.map':b'cmr10 CMR10 <cmr10.pfb\n'}
        with tempfile.TemporaryDirectory() as folder,patch.object(bundle,'REQUIRED_NAMES',{'article.cls','pdftex.map'}):
            result=bundle.write_bundle(files,[],Path(folder),'db-hash')
            name=result['files']['article.cls'];self.assertRegex(name,r'^files/[0-9a-f]{64}$')
            self.assertEqual((Path(folder)/name).read_bytes(),b'\\ProvidesClass{article}')
            self.assertEqual(name.split('/')[-1],hashlib.sha256((Path(folder)/name).read_bytes()).hexdigest())
            self.assertIn('self.QP_TEX_RUNTIME=',(Path(folder)/'manifest.js').read_text())
            self.assertEqual((Path(folder)/result['files']['language.dat']).read_bytes(),b'english hyphen.tex\n')

    def test_corrupt_mirror_downloads_cannot_be_installed(self):
        with patch.object(bundle,'fetch',return_value=b'corrupt'),patch.object(bundle,'MIRRORS',['https://example.test/']):
            with self.assertRaises(RuntimeError):bundle.mirrored('archive/test.tar.xz','0'*128)

    def test_complete_build_checks_database_and_archive_then_retains_license_archive(self):
        package=archive({'RELOC/tex/latex/base/article.cls':b'\\ProvidesClass{article}',
                         'RELOC/fonts/map/dvips/cm.map':b'cmr10 CMR10 <cmr10.pfb\n'})
        docs=archive({'doc/latex/base/README.md':b'Original license notice'})
        db=('name seed\nrevision 42\ncontainerchecksum '+hashlib.sha512(package).hexdigest()+
            '\ndoccontainerchecksum '+hashlib.sha512(docs).hexdigest()+
            '\nrunfiles size=1\n RELOC/tex/latex/base/article.cls\ndocfiles size=1\n doc/latex/base/README.md\n').encode()
        def fetch(url, , **kwargs):
            if url.endswith('texlive.tlpdb.xz'):return lzma.compress(db)
            if url.endswith('texlive.tlpdb.sha512'):return (hashlib.sha512(db).hexdigest()+' texlive.tlpdb\n').encode()
            if url.endswith('seed.doc.tar.xz'):return docs
            if url.endswith('seed.tar.xz'):return package
            raise AssertionError(url)
        with tempfile.TemporaryDirectory() as folder,patch.object(bundle,'SEEDS',('seed',)),patch.object(bundle,'REQUIRED_NAMES',{'article.cls','pdftex.map'}),patch.object(bundle,'DATABASE_SHA512',hashlib.sha512(db).hexdigest()),patch.object(bundle,'fetch',side_effect=fetch):
            result=bundle.build(Path(folder))
            self.assertEqual(result['packages'][0]['revision'],'42')
            self.assertEqual((Path(folder)/'archives/seed.doc.tar.xz').read_bytes(),docs)

if __name__=='__main__':unittest.main()
