"""Offline controls for the dependency inventory; no external package access."""
import base64
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from dependency_inventory import NPM_LOCKS, PYTHON_LOCKS, inventory, npm_inventory, python_inventory


class InventoryTests(unittest.TestCase):
    def npm(self):
        root = {'name': 'demo', 'version': '1.0.0', 'dependencies': {'a': '1.2.3'}}
        entry = {'version': '1.2.3', 'resolved': 'https://registry.npmjs.org/a/-/a-1.2.3.tgz',
                 'integrity': 'sha512-' + base64.b64encode(b'a' * 64).decode(), 'license': 'MIT'}
        return {'lockfileVersion': 3, 'packages': {'': root.copy(), 'node_modules/a': entry}}, root

    def test_python_pins_and_duplicates(self):
        line = 'demo==1.2.3 --hash=sha256:' + 'a' * 64
        self.assertEqual(python_inventory(line)[0]['version'], '1.2.3')
        for invalid in ('demo>=1.2', line + '\n' + line, line[:-1], '# empty'):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                python_inventory(invalid)

    def test_npm_integrity_and_source(self):
        lock, root = self.npm()
        self.assertEqual(npm_inventory(lock, root)[0]['license'], 'MIT')
        for field, value in [('integrity', 'sha512-abc'), ('resolved', 'https://evil.invalid/a.tgz'), ('version', '^1.2.3')]:
            bad, root = self.npm()
            bad['packages']['node_modules/a'][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                npm_inventory(bad, root)

    def test_manifest_mismatch_and_unknown_license(self):
        lock, root = self.npm()
        del lock['packages']['node_modules/a']['license']
        self.assertIsNone(npm_inventory(lock, root)[0]['license'])
        with self.assertRaises(ValueError):
            npm_inventory(lock, {**root, 'version': '2.0.0'})

    def test_full_manifest_and_tamper(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = []
            for path in PYTHON_LOCKS + NPM_LOCKS:
                target = root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                if path in PYTHON_LOCKS:
                    raw = ('demo==1.2.3 --hash=sha256:' + 'a' * 64 + '\n').encode()
                else:
                    lock, manifest = self.npm()
                    raw = json.dumps(lock).encode()
                    target.with_name('package.json').write_text(json.dumps(manifest), encoding='utf-8')
                target.write_bytes(raw.replace(b'\n', b'\r\n'))
                files.append({'path': path, 'sha256': hashlib.sha256(raw).hexdigest()})
            (root / 'infra/build-lock-manifest.json').write_text(json.dumps({
                'schema': 'qaforge-adopted-build-locks-v1', 'hash_line_endings': 'LF', 'files': files}), encoding='utf-8')
            result = inventory(root)
            self.assertTrue(result['lock_integrity_verified'])
            self.assertFalse(result['vulnerabilities_checked'])
            self.assertFalse(result['licenses_approved'])
            self.assertEqual(len(result['groups']), 4)
            (root / PYTHON_LOCKS[0]).write_text('tampered', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'digest mismatch'):
                inventory(root)


if __name__ == '__main__':
    unittest.main()
