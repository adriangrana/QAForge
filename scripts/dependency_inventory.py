"""Offline inventory and integrity check of QAForge's adopted dependency locks.

This is not a vulnerability scan or a license approval. No network, package
installation, target access, or runtime dependency is introduced.
"""
from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

PYTHON_LOCKS = (
    'backend/requirements-linux-py313-hashes.lock',
    'backend/requirements-m1-linux-py313.lock',
)
NPM_LOCKS = ('frontend/package-lock.json', 'infra/export-dependencies/package-lock.json')
PIN = re.compile(r'([a-z0-9]+(?:-[a-z0-9]+)*)==([A-Za-z0-9.!+_-]+) --hash=sha256:([a-f0-9]{64})')
NPM_VERSION = re.compile(r'\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?')


def python_inventory(text: str) -> list[dict]:
    rows = {}
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        match = PIN.fullmatch(line)
        if not match or match[1] in rows:
            raise ValueError('Invalid or duplicate hash-locked Python requirement')
        name, version, digest = match.groups()
        rows[name] = {'name': name, 'version': version, 'sha256': digest, 'license': None}
    if not rows:
        raise ValueError('Empty Python lock')
    return list(rows.values())


def npm_inventory(lock: dict, manifest: dict) -> list[dict]:
    if lock.get('lockfileVersion') != 3 or not isinstance(lock.get('packages'), dict):
        raise ValueError('Unsupported npm lock format')
    packages = lock['packages']
    root = packages.get('')
    if not isinstance(root, dict):
        raise ValueError('Missing npm root package')
    for key in ('name', 'version', 'dependencies', 'devDependencies', 'optionalDependencies'):
        if root.get(key) != manifest.get(key):
            raise ValueError('npm root manifest differs from lock')
    result = []
    for path, entry in sorted(packages.items()):
        if not path:
            continue
        if not path.startswith('node_modules/') or not isinstance(entry, dict) or entry.get('link'):
            raise ValueError('Unsupported npm package entry')
        name = path.rsplit('node_modules/', 1)[-1]
        if not re.fullmatch(r'(?:@[a-z0-9_.-]+/)?[a-z0-9_.-]+', name, re.I):
            raise ValueError('Invalid npm package identity')
        version = entry.get('version', '')
        if not isinstance(version, str) or not NPM_VERSION.fullmatch(version):
            raise ValueError('Invalid npm version pin')
        url = urlsplit(entry.get('resolved', ''))
        if (url.scheme != 'https' or url.netloc != 'registry.npmjs.org' or url.query
                or url.fragment or not url.path.endswith('.tgz')):
            raise ValueError('Unapproved npm artifact origin')
        sri = entry.get('integrity', '')
        try:
            valid = isinstance(sri, str) and sri.startswith('sha512-') and len(base64.b64decode(sri[7:], validate=True)) == 64
        except (ValueError, binascii.Error):
            valid = False
        if not valid:
            raise ValueError('Missing or invalid npm SHA-512 integrity')
        license_name = entry.get('license')
        result.append({'name': name, 'version': version, 'path': path, 'integrity': sri,
                       'license': license_name if isinstance(license_name, str) and license_name.strip() else None,
                       'dev': entry.get('dev') is True, 'optional': entry.get('optional') is True})
    if not result:
        raise ValueError('Empty npm lock')
    return result


def inventory(root: Path) -> dict:
    adopted = json.loads((root / 'infra/build-lock-manifest.json').read_text(encoding='utf-8'))
    expected_paths = set(PYTHON_LOCKS + NPM_LOCKS)
    files = adopted.get('files', [])
    if (adopted.get('schema') != 'qaforge-adopted-build-locks-v1' or adopted.get('hash_line_endings') != 'LF'
            or len(files) != len(expected_paths) or {item['path'] for item in files} != expected_paths):
        raise ValueError('Unexpected adopted lock manifest')
    groups = []
    for item in files:
        path = item['path']
        raw = (root / path).read_bytes().replace(b'\r\n', b'\n')
        digest = hashlib.sha256(raw).hexdigest()
        if digest != item['sha256']:
            raise ValueError('Adopted lock digest mismatch: ' + path)
        content = raw.decode('utf-8')
        if path in PYTHON_LOCKS:
            rows = python_inventory(content)
            ecosystem = 'PyPI'
        else:
            rows = npm_inventory(json.loads(content), json.loads((root / path).with_name('package.json').read_text(encoding='utf-8')))
            ecosystem = 'npm'
        groups.append({'lock': path, 'sha256_lf': digest, 'ecosystem': ecosystem, 'packages': rows})
    return {'schema': 'qaforge-dependency-inventory-v1', 'lock_integrity_verified': True,
            'vulnerabilities_checked': False, 'licenses_approved': False,
            'native_packages_included': False, 'groups': groups}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    try:
        result = inventory(args.root)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f'Dependency inventory failed: {exc}\n')
    rendered = json.dumps(result, indent=2, sort_keys=True) + '\n'
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding='utf-8')
    else:
        print(rendered, end='')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
