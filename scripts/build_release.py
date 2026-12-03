"""Audit an explicit public manifest and create a fresh archive; never uploads."""
import argparse
import hashlib
import json
import re
import zipfile
from pathlib import Path

TEXT_TYPES = {'.md', '.json', '.py', '.yaml', '.yml', ''}


def check(root, files, restricted=()):
    root = Path(root).resolve()
    errors = []
    if len(files) != len(set(files)):
        errors.append('Duplicate manifest path')
    safe = []
    for name in files:
        path = Path(name)
        if path.is_absolute() or '..' in path.parts or '\\' in name or ':' in name:
            errors.append('Unsafe manifest path')
            continue
        full = root / path
        if full.is_symlink() or not full.resolve().is_relative_to(root):
            errors.append('Unsafe linked path: ' + name)
            continue
        safe.append(name)
        if not full.is_file():
            errors.append('Missing: ' + name)
            continue
        if full.suffix not in TEXT_TYPES:
            errors.append('Unexpected binary/extension: ' + name)
            continue
        text = full.read_text(encoding='utf-8')
        # Pattern fragments prevent the scanner's own implementation matching itself.
        if re.search(r'[A-Za-z]' + r':[/\\]|/(?:Users|home)/[^\s/]+', re.sub(r'https?://', 'web/', text)):
            errors.append('Potential private path: ' + name)
        if re.search(r'\[\[' + r'(?:Wiki|Projects)/', text):
            errors.append('Private knowledge reference: ' + name)
        if re.search(r'(?:sk|ghp)' + r'[-_][A-Za-z0-9]{20,}', text):
            errors.append('Potential credential: ' + name)
        if any(token and token.casefold() in text.casefold() for token in restricted):
            errors.append('Restricted token detected: ' + name)
    actual = {p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file() and '__pycache__' not in p.parts}
    for name in sorted(actual - set(safe)):
        errors.append('Unexpected file outside public manifest: ' + name)
    for parent in root.rglob('*'):
        if parent.is_dir() and parent.name in ['.git', '.env', 'runs', 'node_modules']:
            errors.append('Unexpected sensitive directory: ' + parent.relative_to(root).as_posix())
    return errors


def build(root, manifest, output, restricted):
    files = json.loads(Path(manifest).read_text(encoding='utf-8'))['files']
    root, target = Path(root).resolve(), Path(output).resolve()
    if target.is_relative_to(root):
        raise ValueError('Archive must be outside public source directory')
    errors = check(root, files, restricted)
    if errors:
        raise ValueError('\n'.join(errors))
    hashes = {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in files}
    with zipfile.ZipFile(target, 'x', zipfile.ZIP_DEFLATED) as archive:
        for name in files:
            archive.write(root / name, name)
        archive.writestr('manifest.sha256.json', json.dumps(hashes, ensure_ascii=False, indent=2))
    with zipfile.ZipFile(target) as archive:
        if set(archive.namelist()) != set(files) | {'manifest.sha256.json'} or archive.testzip():
            raise ValueError('Archive contents mismatch')
        for name, digest in hashes.items():
            if hashlib.sha256(archive.read(name)).hexdigest() != digest:
                raise ValueError('Archive hash mismatch')
    print('PASS: explicit public files and archive hashes checked: ' + str(len(files)))
    print('This is a local package, not a publication or guarantee of anonymization.')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('root')
    ap.add_argument('manifest')
    ap.add_argument('output')
    ap.add_argument('--restricted-file', help='Private local JSON list; never included in release')
    a = ap.parse_args()
    restricted = json.loads(Path(a.restricted_file).read_text(encoding='utf-8')) if a.restricted_file else []
    build(a.root, a.manifest, a.output, restricted)
