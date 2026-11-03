import importlib.util
import tempfile
import unittest
from pathlib import Path

P = Path(__file__).resolve().parents[1] / 'scripts' / 'build_release.py'
s = importlib.util.spec_from_file_location('release', P)
m = importlib.util.module_from_spec(s)
s.loader.exec_module(m)


class ReleaseSafety(unittest.TestCase):
    def test_unlisted_private_file_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'allowed.md').write_text('generic method', encoding='utf-8')
            (root / 'private.md').write_text('private', encoding='utf-8')
            self.assertTrue(any('Unexpected' in e for e in m.check(root, ['allowed.md'])))

    def test_absolute_paths_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'allowed.md').write_text('C' + ':/' + 'Users/' + 'private/person.txt', encoding='utf-8')
            self.assertTrue(any('private path' in e for e in m.check(root, ['allowed.md'])))

    def test_external_private_reference_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'allowed.md').write_text('arbitrary private token', encoding='utf-8')
            self.assertTrue(any('restricted token' in e.lower() for e in m.check(root, ['allowed.md'], ['private token'])))

    def test_manifest_traversal_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertTrue(any('Unsafe' in e for e in m.check(Path(folder), ['../outside.md'])))


if __name__ == '__main__':
    unittest.main()
