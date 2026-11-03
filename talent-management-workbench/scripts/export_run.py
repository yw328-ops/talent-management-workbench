"""Export only the validated run manifest; no traversal or directory recursion."""
import hashlib
import json
import sys
import zipfile
from pathlib import Path
from validate_run import ARTIFACTS, validate


def export(directory, target):
    base = Path(directory).resolve()
    data = json.loads((base / 'run.json').read_text(encoding='utf-8'))
    errors = validate(data, base)
    if errors:
        raise ValueError('; '.join(errors))
    files = ['run.json'] + ARTIFACTS
    for name in files:
        if (base / name).is_symlink() or (base / name).resolve().parent != base:
            raise ValueError('Unsafe export path')
    target = Path(target).resolve()
    if target.exists():
        raise ValueError('Output exists; choose a new filename')
    manifest = {name: hashlib.sha256((base / name).read_bytes()).hexdigest() for name in files}
    with zipfile.ZipFile(target, 'x', zipfile.ZIP_DEFLATED) as archive:
        for name in files:
            archive.write(base / name, name)
        archive.writestr('manifest.sha256.json', json.dumps(manifest, ensure_ascii=False, indent=2))
    with zipfile.ZipFile(target) as archive:
        if archive.testzip() is not None:
            raise ValueError('Archive verification failed')
    print('Exported ' + str(len(files)) + ' manifest files. Private runs remain private; do not upload.')


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit('Usage: python export_run.py RUN_DIRECTORY OUTPUT.zip')
    export(sys.argv[1], sys.argv[2])
