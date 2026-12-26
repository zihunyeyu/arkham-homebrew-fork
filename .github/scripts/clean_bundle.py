"""Check native deliverables. Never run a packaged app in the staged folder."""
import hashlib
import sys
from pathlib import Path

root = Path(sys.argv[1])
if not root.is_dir():
    raise SystemExit(f'Missing {root}')
private = {
    'workspace', 'logs', 'output', '.git', '.env', '.codex', 'recent_directories.json',
    'global_config.json', 'text_box_cache.json', 'claude.md', 'agents.md', '.ds_store',
    'node_modules', 'push_profiles.json', 'keyring.json', '.ssh', 'user_data',
}
for path in root.rglob('*'):
    if (path.name.casefold() in private or path.name.lower().startswith('.env.')
            or path.suffix.lower() in {'.card', '.log', '.psd', '.db', '.sqlite', '.sqlite3'}):
        raise SystemExit(f'Unexpected user or development file: {path}')
    if path.is_symlink() and not path.resolve().is_relative_to(root.resolve()):
        raise SystemExit(f'External link: {path}')

base = root / ('Contents/Resources' if root.suffix == '.app' else '_internal')
for rel in ['fonts/language_config.json', 'static/index.html', 'static/official-icons/footer.json',
            'static/official-icons/encounter.json', 'templates/General.json', 'cardback/player-back.jpg',
            'arkham-app/src/config/glossary.json', 'arkham-app/src/config/textIcons.json',
            'arkham-app/src/config/glossary-ja.json', 'localizer/core_2026_profiles.json', 'LICENSE']:
    if (base / rel).read_bytes() != Path(rel).read_bytes():
        raise SystemExit(f'Wrong bundled file: {rel}')
for part in ['static', 'images', 'fonts', 'templates', 'cardback']:
    for src in Path(part).rglob('*'):
        if src.is_file() and (base / src).read_bytes() != src.read_bytes():
            raise SystemExit(f'Mismatched asset: {src}')
print('Clean payload, frontend SHA256:', hashlib.sha256((base / 'static/index.html').read_bytes()).hexdigest())
