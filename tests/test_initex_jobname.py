from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

@unittest.skipUnless(shutil.which('pdftex'),'Native pdfTeX is optional; the browser workflow checks the actual WASM engine.')
class InitexJobNameTests(unittest.TestCase):
    def test_input_basename_controls_the_dump_name(self):
        with tempfile.TemporaryDirectory() as folder:
            directory=Path(folder)
            hashed='0674433339861c903b29a7890a23832567a36dbeec3ef0988cdd61c28578b6fc'
            for stem in [hashed,'pdflatex']:
                (directory/(stem+'.ini')).write_text('\\dump\n')
                result=subprocess.run(['pdftex','-ini','-interaction=nonstopmode','-halt-on-error',stem+'.ini'],cwd=directory,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=20)
                self.assertEqual(result.returncode,0,result.stdout.decode(errors='replace'))
                self.assertTrue((directory/(stem+'.fmt')).is_file())
                if stem==hashed:self.assertFalse((directory/'pdflatex.fmt').exists())

if __name__=='__main__':unittest.main()
