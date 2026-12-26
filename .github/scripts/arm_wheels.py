"""Combine same-version macOS wheels for PyInstaller's single-architecture build."""
import importlib.metadata
from pathlib import Path
import site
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
    if not wanted:
        return
    with tempfile.TemporaryDirectory() as temp:
        subprocess.run([sys.executable, '-m', 'pip', 'install', '--only-binary=:all:', '--no-deps',
                        '--platform', 'macosx_14_0_arm64', '--no-compile', '--target', temp,
                        *sorted(wanted)], check=True)
        for name, records in wanted.items():
            print(name, len(records), flush=True)
            for relative in records:
                arm = Path(temp) / relative
                native = root / relative
                if 'arm64' not in slices(arm):
                    raise RuntimeError(f'No matching Apple Silicon slice for {relative}')
                new = native.with_name(native.name + '.universal')
                subprocess.run(['lipo', '-create', native, arm, '-output', new], check=True)
                if not {'arm64','x86_64'} <= slices(new):
                    raise RuntimeError(f'Not a universal file: {relative}')
                new.chmod(native.stat().st_mode)
                new.replace(native)


def check(app):
    count = 0
    for path in app.rglob('*'):
        arches = slices(path)
        if not arches:
            continue
        if 'arm64' not in arches:
            raise RuntimeError(f'Intel-only code in ARM package: {path}')
        count += 1
    if count < 20:
        raise RuntimeError(f'Unexpected binary count: {count}')
    print('Verified arm64 support across', count, 'Mach-O files')


if __name__ == '__main__':
    if len(sys.argv) == 1:
        prepare()
    else:
        check(Path(sys.argv[1]))
