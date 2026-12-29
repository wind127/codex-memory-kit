import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class SetupLanguage(unittest.TestCase):
    def test_english_preview_and_install_preserve_filenames(self):
        script = Path(__file__).resolve().parents[1] / 'init.py'
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory).resolve() / 'sample'
            def invoke(*options):
                return subprocess.check_output(
                    [sys.executable, '-I', '-B', '-X', 'utf8', str(script), '--home', str(home), *options],
                    encoding='utf8')
            self.assertIn('仅预览', invoke())
            self.assertIn('No files written', invoke('--lang', 'en'))
            self.assertFalse(home.exists())
            self.assertIn('Daily review is off', invoke('--apply', '--lang', 'en'))
            original = {p.relative_to(home): p.read_bytes() for p in home.rglob('*') if p.is_file()}
            self.assertIn(Path('GLOBAL.md'), original)
            self.assertIn('Existing private directory', invoke('--extend', '--lang', 'en'))
            self.assertEqual(original, {p.relative_to(home): p.read_bytes() for p in home.rglob('*') if p.is_file()})
