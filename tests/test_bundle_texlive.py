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

def virtual_font(*names):
    # VF preamble, one font definition per name, and postamble. No glyphs.
    data=bytes((247,202,0))+bytes(8)
    for number,name in enumerate(names):
        encoded=name.encode('ascii')
        data+=bytes((243,number))+bytes(12)+bytes((0,len(encoded)))+encoded
    return data+bytes((248,))

class BundleTests(unittest.TestCase):
    def test_missing_packages_are_reported_together_instead_of_one_per_build(self):
        with self.assertRaisesRegex(RuntimeError,'first, second'):
            bundle.dependencies({},['second','first'])

    def test_seed_list_excludes_the_nonexistent_tetex_package(self):
        self.assertNotIn('tetex',bundle.SEEDS)

    def test_preflight_checks_file_providers_without_downloading_archives(self):
        db=bundle.parse_database('name seed\nrunfiles size=1\n RELOC/tex/latex/base/article.cls\n')
        with patch.object(bundle,'SEEDS',('seed',)),patch.object(bundle,'REQUIRED_NAMES',{'article.cls','pdftex.map','pdflatex.ini'}):
            self.assertEqual(bundle.check_packages(db),['seed'])
        with patch.object(bundle,'SEEDS',('seed',)),patch.object(bundle,'REQUIRED_NAMES',{'missing.sty'}):
            with self.assertRaisesRegex(RuntimeError,'missing.sty'):bundle.check_packages(db)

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

    def test_form_feed_in_font_map_comment_does_not_create_a_bogus_font(self):
        data=bundle.make_pdftex_map({'fonts/map/dvips/tetex/pdftex35.map':
            b'% \x0c New Century Schoolbook\nptmr8r Times-Roman <8r.enc <utmr8a.pfb\n'})
        self.assertNotIn(b'New Century Schoolbook',data)
        self.assertIn(b'ptmr8r Times-Roman',data)

    def test_rsfs_fonts_are_required_before_any_archives_are_downloaded(self):
        self.assertIn('rsfs',bundle.SEEDS)
        self.assertTrue({f'rsfs{size}.{extension}' for size in (5,7,10) for extension in ('tfm','pfb')}<=bundle.REQUIRED_NAMES)

    def test_virtual_font_reader_skips_glyph_packets_and_accepts_long_font_numbers(self):
        data=virtual_font('cmr10')[:-1]
        data+=bytes((2,65,0,0,0,243,255)) # Short packet whose glyph bytes resemble a font definition.
        data+=bytes((242,))+int(2).to_bytes(4,'big')+bytes(8)+bytes((243,255))
        name=b'rsfs10'
        data+=bytes((246,))+bytes(4+12)+bytes((0,len(name)))+name+bytes((248,))
        self.assertEqual(bundle.virtual_font_dependencies(data),{'cmr10','rsfs10'})
        for invalid in (b'',data[:-1],bytes((247,202,0))+bytes(8)+bytes((249,))):
            with self.assertRaises(ValueError):bundle.virtual_font_dependencies(invalid)

    def test_indirect_font_metrics_and_outlines_are_both_checked(self):
        files={'fonts/tfm/zptmcm7y.tfm':b'metrics',
               'fonts/vf/zptmcm7y.vf':virtual_font('rsfs10')}
        font_map=b'rsfs10 rsfs10 <rsfs10.pfb\n'
        with patch.object(bundle,'REQUIRED_NAMES',{'zptmcm7y.tfm'}):
            with self.assertRaisesRegex(RuntimeError,r'rsfs10.tfm.*zptmcm7y.vf'):
                bundle.validate_font_dependencies(files,font_map)
            files['fonts/tfm/rsfs10.tfm']=b'metrics'
            with self.assertRaisesRegex(RuntimeError,r'rsfs10.pfb'):
                bundle.validate_font_dependencies(files,font_map)
            files['fonts/type1/rsfs10.pfb']=b'outline'
            bundle.validate_font_dependencies(files,font_map)
            with self.assertRaisesRegex(RuntimeError,'no embeddable Type 1'):
                bundle.validate_font_dependencies(files,b'rsfs10 rsfs10\n')

    def test_missing_font_encodings_are_reported_before_publication(self):
        files={'fonts/tfm/ptmr8r.tfm':b'metrics','fonts/type1/utmr8a.pfb':b'outline'}
        with patch.object(bundle,'REQUIRED_NAMES',{'ptmr8r.tfm'}):
            with self.assertRaisesRegex(RuntimeError,r'8r.enc'):
                bundle.validate_font_dependencies(files,b'ptmr8r Times-Roman <8r.enc <utmr8a.pfb\n')

    def test_indirect_metrics_resolve_only_to_unambiguous_runtime_providers(self):
        files={'fonts/vf/adobe/times/zpzccmry.vf':virtual_font('pzcmi8r')}
        db=bundle.parse_database('name zapfchan\ncontainerchecksum checksum\nrunfiles size=1\n RELOC/fonts/tfm/adobe/zapfchan/pzcmi8r.tfm\n')
        self.assertEqual(bundle.font_dependency_packages(db,files),['zapfchan'])
        files['fonts/tfm/pzcmi8r.tfm']=b'metrics'
        self.assertEqual(bundle.font_dependency_packages(db,files),[])
        del files['fonts/tfm/pzcmi8r.tfm']
        db['other']=dict(db['zapfchan'])
        with self.assertRaisesRegex(RuntimeError,'ambiguous providers: other, zapfchan'):
            bundle.font_dependency_packages(db,files)
        with self.assertRaisesRegex(RuntimeError,'pzcmi8r.tfm has no runtime provider'):
            bundle.font_dependency_packages({},files)

    def font_chain_fixture(self,folder,inconsistent=False,corrupt=False):
        contents={
            'seed':{'RELOC/tex/latex/base/article.cls':b'\\ProvidesClass{article}',
                    'RELOC/fonts/map/dvips/cm.map':b'cmr10 CMR10 <cmr10.pfb\n',
                    'RELOC/fonts/vf/times/zpzccmry.vf':virtual_font('pzcmi8r')},
            'zapfchan':{'RELOC/fonts/tfm/zapfchan/pzcmi8r.tfm':b'metrics',
                        'RELOC/fonts/vf/example/another.vf':virtual_font('lastfont')},
            'last-provider':{'RELOC/fonts/tfm/example/lastfont.tfm':b'metrics'},
            'font-config':{'RELOC/tex/generic/config/font.cfg':b'configuration'},
        }
        archives={name:archive(files) for name,files in contents.items()}
        db={name:{'depend':['font-config'] if name=='zapfchan' else [],
                  'runfiles':list(files),'docfiles':[],
                  'containerchecksum':hashlib.sha512(archives[name]).hexdigest()}
            for name,files in contents.items()}
        if inconsistent:
            archives['zapfchan']=archive({'RELOC/tex/generic/other.tex':b'no advertised metric'})
            db['zapfchan']['containerchecksum']=hashlib.sha512(archives['zapfchan']).hexdigest()
        downloads=[]
        def fetch(url,**kwargs):
            name=url.rsplit('/',1)[-1].removesuffix('.tar.xz')
            downloads.append(name)
            return b'corrupt archive' if corrupt and name=='zapfchan' else archives[name]
        with patch.object(bundle,'load_database',return_value=(db,b'pinned database fixture')),patch.object(bundle,'SEEDS',('seed',)),patch.object(bundle,'REQUIRED_NAMES',{'article.cls','pdftex.map'}),patch.object(bundle,'fetch',side_effect=fetch):
            return bundle.build(Path(folder)),downloads

    def test_build_resolves_indirect_font_packages_and_their_dependencies_until_complete(self):
        with tempfile.TemporaryDirectory() as folder:
            result,downloads=self.font_chain_fixture(folder)
            self.assertEqual(set(downloads),{'seed','zapfchan','last-provider','font-config'})
            self.assertEqual(len(downloads),len(set(downloads)))
            self.assertEqual({p['name'] for p in result['packages']},set(downloads))
            self.assertIn('pzcmi8r.tfm',result['files'])
            self.assertIn('lastfont.tfm',result['files'])

    def test_inconsistent_provider_archive_fails_instead_of_looping(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(RuntimeError,'archives did not provide: zapfchan'):
                self.font_chain_fixture(folder,inconsistent=True)
            self.assertFalse((Path(folder)/'manifest.json').exists())

    def test_automatically_added_font_archives_still_require_correct_checksums(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(RuntimeError,'SHA-512'):
                self.font_chain_fixture(folder,corrupt=True)
            self.assertFalse((Path(folder)/'manifest.json').exists())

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

    def test_network_failure_retries_both_mirrors_then_checks_recovered_bytes(self):
        data=b'verified runtime'
        with patch.object(bundle,'fetch',side_effect=[TimeoutError(),bundle.urllib.error.URLError('mirror unavailable'),data]) as fetch,patch.object(bundle.time,'sleep') as sleep,patch.object(bundle,'MIRRORS',['https://first.test/','https://second.test/']):
            result,base=bundle.mirrored('archive/test.tar.xz',hashlib.sha512(data).hexdigest())
            self.assertEqual(result,data)
            self.assertEqual(base,'https://first.test/')
            self.assertEqual([call.args[0] for call in fetch.call_args_list],['https://first.test/archive/test.tar.xz','https://second.test/archive/test.tar.xz','https://first.test/archive/test.tar.xz'])
            sleep.assert_called_once_with(2)

    def build_fixture(self,folder,doc_error=False,runtime_error=False):
        package=archive({'RELOC/tex/latex/base/article.cls':b'\\ProvidesClass{article}',
                         'RELOC/fonts/map/dvips/cm.map':b'cmr10 CMR10 <cmr10.pfb\n'})
        docs=archive({'doc/latex/base/README.md':b'Original license notice'})
        db=('name seed\nrevision 42\ncontainerchecksum '+hashlib.sha512(package).hexdigest()+
            '\ndoccontainerchecksum '+hashlib.sha512(docs).hexdigest()+
            '\nrunfiles size=1\n RELOC/tex/latex/base/article.cls\ndocfiles size=1\n doc/latex/base/README.md\n').encode()
        def fetch(url,**kwargs):
            if url.endswith('texlive.tlpdb.xz'):return lzma.compress(db)
            if url.endswith('texlive.tlpdb.sha512'):return (hashlib.sha512(db).hexdigest()+' texlive.tlpdb\n').encode()
            if url.endswith('seed.doc.tar.xz'):
                if doc_error:raise TimeoutError('documentation mirror unavailable')
                return docs
            if url.endswith('seed.tar.xz'):
                if runtime_error:raise TimeoutError('runtime mirror unavailable')
                return package
            raise AssertionError(url)
        with patch.object(bundle,'SEEDS',('seed',)),patch.object(bundle,'REQUIRED_NAMES',{'article.cls','pdftex.map'}),patch.object(bundle,'DATABASE_SHA512',hashlib.sha512(db).hexdigest()),patch.object(bundle,'fetch',side_effect=fetch),patch.object(bundle.time,'sleep'):
            return bundle.build(Path(folder)),docs

    def test_complete_build_checks_database_and_archive_then_retains_license_archive(self):
        with tempfile.TemporaryDirectory() as folder:
            result,docs=self.build_fixture(folder)
            self.assertEqual(result['packages'][0]['revision'],'42')
            self.assertEqual(result['packages'][0]['documentation_status'],'bundled')
            self.assertEqual((Path(folder)/'archives/seed.doc.tar.xz').read_bytes(),docs)

    def test_documentation_outage_does_not_block_verified_runtime_manifest(self):
        with tempfile.TemporaryDirectory() as folder:
            result,_=self.build_fixture(folder,doc_error=True)
            package=result['packages'][0]
            self.assertEqual(package['documentation_status'],'unavailable')
            self.assertTrue(package['documentation_sources'][0].endswith('archive/seed.doc.tar.xz'))
            self.assertTrue((Path(folder)/'manifest.json').is_file())
            self.assertTrue((Path(folder)/'archives/seed.tar.xz').is_file())
            self.assertFalse((Path(folder)/'archives/seed.doc.tar.xz').exists())

    def test_runtime_archive_outage_remains_fatal_and_no_manifest_is_published(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(RuntimeError,'archive/seed.tar.xz'):
                self.build_fixture(folder,runtime_error=True)
            self.assertFalse((Path(folder)/'manifest.json').exists())

if __name__=='__main__':unittest.main()
