"""Export only the validated run manifest; no traversal or directory recursion."""
import hashlib
import json
import os
import tempfile
import sys
import zipfile
from pathlib import Path
from validate_run import validate


def export(directory, target):
    base = Path(directory).resolve()
    data = json.loads((base / 'run.json').read_text(encoding='utf-8'))
    errors = validate(data, base)
    if errors:
        raise ValueError('; '.join(errors))
    files = ['run.json'] + data['artifacts']
    for name in files:
        if (base / name).is_symlink() or (base / name).resolve().parent != base:
            raise ValueError('Unsafe export path')
    target = Path(target).resolve()
    if target.exists():
        raise ValueError('Output exists; choose a new filename')
    from contextlib import suppress
    manifest = {}
    # Build and verify a private temporary archive, then publish without overwriting.
    temporary = tempfile.NamedTemporaryFile(dir=target.parent, delete=False)
    staged = Path(temporary.name)
    temporary.close()
    try:
        with zipfile.ZipFile(staged, 'w', zipfile.ZIP_DEFLATED) as archive:
            def add(name, payload):
                archive.writestr(name, payload)
                manifest[name] = hashlib.sha256(payload).hexdigest()

            for name in files:
                add(name, (base / name).read_bytes())
            if data['schema_version'] == 3:
                from assessment_reports import compile_reports
                for name, payload in compile_reports(data):
                    add(name, payload)
            archive.writestr('manifest.sha256.json', json.dumps(manifest, ensure_ascii=False, indent=2))
        with zipfile.ZipFile(staged) as archive:
            if archive.testzip() is not None:
                raise ValueError('Archive verification failed')
        # Exclusive creation works on shared/removable volumes without hard links.
        with target.open('xb') as destination:
            try:
                with staged.open('rb') as source:
                    import shutil
                    shutil.copyfileobj(source, destination)
                destination.flush()
            except BaseException:
                destination.close()
                with suppress(FileNotFoundError):
                    target.unlink()
                raise
    finally:
        staged.unlink(missing_ok=True)
    print('Exported ' + str(len(manifest)) + ' files.')


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit('Usage: python export_run.py RUN_DIRECTORY OUTPUT.zip')
    export(sys.argv[1], sys.argv[2])
