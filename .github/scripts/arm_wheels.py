"""Combine same-version macOS wheels for PyInstaller's single-architecture build."""
import importlib.metadata
from pathlib import Path
import site
import os
import json
import subprocess
import sys
import tempfile

MAGIC = {bytes.fromhex(value) for value in ('feedface', 'cefaedfe', 'feedfacf', 'cffaedfe',
                                           'cafebabe', 'bebafeca', 'cafebabf', 'bfbafeca')}


def slices(file):
    if not file.is_file() or file.is_symlink():
        return set()
    with file.open('rb') as stream:
        if stream.read(4) not in MAGIC:
            return set()
    output = subprocess.check_output(['lipo', '-archs', file], text=True)
    return set(output.split())


def prepare():
    root = Path(site.getsitepackages()[0])
    wanted = {}
    for dist in importlib.metadata.distributions(path=[str(root)]):
        for item in dist.files or ():
            path = Path(dist.locate_file(item)).resolve()
            if not path.is_relative_to(root):
                continue
            arches = slices(path)
            if arches and 'arm64' not in arches:
                wanted.setdefault(f'{dist.name}=={dist.version}', []).append(path.relative_to(root))
    manifest = Path(os.environ['RUNNER_TEMP']) / 'wheel-libraries.json'
    libraries = {'omit': [], 'include': []}
    manifest.write_text(json.dumps(libraries))
    if not wanted:
        return
    with tempfile.TemporaryDirectory() as temp:
        subprocess.run([sys.executable, '-m', 'pip', 'install', '--only-binary=:all:', '--no-deps',
                        '--platform', 'macosx_14_0_arm64', '--no-compile', '--target', temp,
                        *sorted(wanted)], check=True)
        # Different wheel builds can link different versions of bundled libraries.
        # Leave Intel-only dependencies available for importing modules on the host.
        for arm in Path(temp).rglob('*.dylib'):
            relative = arm.relative_to(temp)
            native = root / relative
            if not native.exists() and 'arm64' in slices(arm):
                native.parent.mkdir(parents=True, exist_ok=True)
                arm.replace(native)
                libraries['include'].append(str(native))
        for name, records in wanted.items():
            print(name, len(records), flush=True)
            for relative in records:
                arm = Path(temp) / relative
                native = root / relative
                if not arm.exists() and native.suffix == '.dylib':
                    libraries['omit'].append(str(native))
                    continue
                if 'arm64' not in slices(arm):
                    raise RuntimeError(f'No matching Apple Silicon slice for {relative}')
                new = native.with_name(native.name + '.universal')
                subprocess.run(['lipo', '-create', native, arm, '-output', new], check=True)
                if not {'arm64','x86_64'} <= slices(new):
                    raise RuntimeError(f'Not a universal file: {relative}')
                new.chmod(native.stat().st_mode)
                new.replace(native)
        manifest.write_text(json.dumps(libraries))


def dependencies(commands):
    for entry in commands.split('Load command ')[1:]:
        fields = [row.strip() for row in entry.splitlines()]
        # LC_ID_DYLIB is the install name of the file itself, never an import.
        if not any(row in {'cmd LC_LOAD_DYLIB', 'cmd LC_LOAD_WEAK_DYLIB',
                           'cmd LC_REEXPORT_DYLIB', 'cmd LC_LOAD_UPWARD_DYLIB',
                           'cmd LC_LAZY_LOAD_DYLIB'} for row in fields):
            continue
        row = next(field for field in fields if field.startswith('name '))
        yield row[5:].rsplit(' (offset ', 1)[0]


def check(app):
    count = 0
    total_imports = 0
    errors = set()
    for path in app.rglob('*'):
        arches = slices(path)
        if not arches:
            continue
        if 'arm64' not in arches:
            raise RuntimeError(f'Intel-only code in ARM package: {path}')
        deps = subprocess.check_output(['otool', '-arch', 'arm64', '-l', path], text=True)
        for dep in dependencies(deps):
            total_imports += 1
            if not dep or dep.startswith(('/usr/lib/', '/System/Library/')):
                continue
            if dep.startswith('@rpath/'):
                target = app / 'Contents/Frameworks' / dep[7:]
            elif dep.startswith('@loader_path/'):
                target = path.parent / dep[13:]
            elif dep.startswith('@executable_path/'):
                target = app / 'Contents/MacOS' / dep[17:]
            else:
                errors.add(f'External library: {dep}')
                continue
            if not target.is_file() or not target.resolve().is_relative_to(app.resolve()):
                errors.add(f'Missing dependency: {dep}')
        count += 1
    if errors:
        raise RuntimeError(' | '.join(sorted(errors)))
    if total_imports < 20:
        raise RuntimeError(f'Unexpected import count: {total_imports}')
    if count < 20:
        raise RuntimeError(f'Unexpected binary count: {count}')
    print('Verified arm64 support across', count, 'Mach-O files')


if __name__ == '__main__':
    if len(sys.argv) == 1:
        prepare()
    else:
        check(Path(sys.argv[1]))
