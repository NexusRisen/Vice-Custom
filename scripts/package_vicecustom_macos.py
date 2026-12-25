"""Build Vice Custom macOS Universal release package (Apple Silicon + Intel) on any OS.

Produces:
  build_out/release/ViceCustom-<version>-macos.zip

Matches engine/updater.py's exact macOS flavour contract:
  - Top folder: ViceCustom/
  - Launcher:   ViceCustom/Start Vice Custom.command (LF line endings, 0755 Unix mode)
  - Marker:     ViceCustom/app/build.json (flavour='macos', runtime=sha256(requirements.txt))
  - Auto-updates cleanly via Ed25519-signed SHA256SUMS.txt + SHA256SUMS.txt.sig.
"""
from pathlib import Path
import hashlib
import json
import os
import re
import shutil
import stat
import sys
import zipfile

ROOT = Path(__file__).resolve().parent.parent
APP_FILES = ('engine', 'vendor', 'ui', 'docs', 'LICENSE', 'NOTICE', 'CREDITS.md', 'README.md', 'requirements.txt')

MAC_COMMAND = """#!/bin/bash
# Starts Vice Custom on macOS (Apple Silicon & Intel).
# First run sets up a private Python virtual environment in ~/Library/Application Support/ViceCustom/venv.
set -u
cd "$(dirname "$0")/app" || exit 1

# If an in-app update was interrupted mid-swap, restore engine/ from backup so bootstrap can finish cleanly.
[ -f engine/main.py ] || { [ -f ../.update/backup/app/engine/main.py ] && mv ../.update/backup/app/engine engine; }

SUPPORT="$HOME/Library/Application Support/ViceCustom"
VENV="$SUPPORT/venv"
export PATH="/opt/homebrew/bin:/usr/local/bin:/Library/Frameworks/Python.framework/Versions/Current/bin:$PATH"

PY=""
for c in python3.14 python3.13 python3.12 python3.11 python3.10 python3.9 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' 2>/dev/null; then
    PY="$(command -v "$c")"
    break
  fi
done

if [ -z "$PY" ]; then
  echo "Vice Custom needs Python 3.9 or newer."
  echo "Download it from https://www.python.org/downloads/macos/ (or run: brew install python), then open Start Vice Custom.command again."
  if command -v osascript >/dev/null 2>&1; then
    osascript -e 'display dialog "Vice Custom needs Python 3.9 or newer.\\n\\nClick Download Python to open python.org, install it, and double-click Start Vice Custom.command again." with title "Vice Custom" buttons {"Close", "Download Python"} default button "Download Python"' 2>/dev/null | grep -q "Download Python" && open "https://www.python.org/downloads/macos/"
  fi
  read -n 1 -s -r -p "Press any key to close."
  exit 1
fi

mkdir -p "$SUPPORT"
FRESH=""
if [ ! -x "$VENV/bin/python" ]; then
  echo "Setting up Vice Custom for the first time (using $PY). This takes about a minute..."
  if ! "$PY" -m venv "$VENV"; then
    echo "Setup failed. Make sure Python is installed cleanly and try again."
    rm -rf "$VENV"
    read -n 1 -s -r -p "Press any key to close."
    exit 1
  fi
  FRESH=1
fi

if ! "$VENV/bin/python" -c 'import psutil, cryptography' 2>/dev/null; then
  [ -n "$FRESH" ] || echo "Installing updated Vice Custom packages. This takes a moment..."
  if ! "$VENV/bin/python" -m pip install -q --upgrade pip 2>/dev/null; then
    true
  fi
  if ! "$VENV/bin/python" -m pip install -q -r requirements.txt; then
    if [ -n "$FRESH" ] || ! "$VENV/bin/python" -c 'import cryptography' 2>/dev/null; then
      echo "Setup failed. Check your internet connection and try again."
      rm -rf "$VENV"
      read -n 1 -s -r -p "Press any key to close."
      exit 1
    fi
    echo "Vice Custom could not install psutil right now (check your internet connection). Starting anyway..."
  fi
fi

echo "Vice Custom is running. Your browser will open in a moment."
echo "Keep this window open while editing saves, or click Quit inside Vice Custom to stop."
VICECUSTOM_DESKTOP=1 SAVEGARAGE_DESKTOP=1 exec "$VENV/bin/python" engine/main.py --open "$@"
"""


def app_version() -> str:
    m = re.search(r"^VERSION = '([^']+)'", (ROOT / 'engine' / 'app.py').read_text(encoding='utf-8'), re.M)
    assert m, 'VERSION not found in engine/app.py'
    return m.group(1)


def copy_clean_tree(src: Path, dst: Path) -> None:
    if src.is_dir():
        shutil.copytree(src, dst, ignore=shutil.ignore_patterns('__pycache__', '*.pyc', '.DS_Store', 'relay.token', 'mm-hq'))
    else:
        shutil.copy2(src, dst)


def build_macos_zip(out_dir: Path) -> Path:
    version = app_version()
    stage = ROOT / 'build_out' / 'stage_macos'
    if stage.exists():
        shutil.rmtree(stage)
    out_dir.mkdir(parents=True, exist_ok=True)

    top_dir = stage / 'ViceCustom'
    app_dir = top_dir / 'app'
    app_dir.mkdir(parents=True, exist_ok=True)

    for name in APP_FILES:
        copy_clean_tree(ROOT / name, app_dir / name)
    if (ROOT / 'assets' / 'ps5').is_dir():
        copy_clean_tree(ROOT / 'assets' / 'ps5', app_dir / 'assets' / 'ps5')
    assert not (app_dir / 'relay.token').exists()
    assert not (app_dir / 'data').exists()

    # Optional official-release Vice Custom relay HMAC signing token (from CI secret VC_RELAY_TOKEN; NEVER the GarlicSaves key)
    relay_tok = os.environ.get('VC_RELAY_TOKEN', '').strip().lower()
    bundled_files = list(APP_FILES)
    if (app_dir / 'assets' / 'ps5').is_dir():
        bundled_files.append('assets')
    if re.fullmatch(r'[0-9a-f]{64}', relay_tok):
        (app_dir / 'relay.token').write_bytes((relay_tok + '\n').encode('ascii'))
        bundled_files.append('relay.token')
        print('Bundled Vice Custom relay HMAC token (relay.token)')

    launcher = top_dir / 'Start Vice Custom.command'
    launcher.write_bytes(MAC_COMMAND.replace('\r\n', '\n').encode('utf-8'))

    readme_txt = (
        f'Vice Custom {version} for macOS (Apple Silicon & Intel)\n\n'
        '1. Double-click "Start Vice Custom.command".\n'
        '   If macOS says the developer cannot be verified, right-click (or Control-click) "Start Vice Custom.command",\n'
        '   choose Open, and click Open again. You only need to do this once.\n'
        '2. First launch sets up a private Python environment (needs Python 3.9+ and internet access).\n'
        '3. When macOS asks to allow finding devices on your local network, click Allow so your PS5 can connect.\n'
        '4. Your browser opens Vice Custom automatically. Keep the Terminal window open while editing.\n\n'
        'Saves, pairings, and backups are kept in:\n'
        '  ~/Library/Application Support/ViceCustom\n'
        '(existing Save Garage pairings and backups are copied automatically on first launch).\n\n'
        'Dated save copies are mirrored to:\n'
        '  ~/Downloads/Vice Custom Saves\n\n'
        'Support (Discord only): https://discord.gg/vicecustom\n'
        'Website & Web Editor:   https://vicecustom.net\n'
        'Source & releases:      https://github.com/NexusRisen/Vice-Custom\n'
        'Based on Save Garage by NotHGM (https://github.com/NotHGM/save-garage) - GNU GPL v3 + NOTICE.\n'
    )
    (top_dir / 'README.txt').write_bytes(readme_txt.replace('\r\n', '\n').encode('utf-8'))

    req_hash = hashlib.sha256((app_dir / 'requirements.txt').read_bytes()).hexdigest()
    build_meta = {
        'flavour': 'macos',
        'version': version,
        'runtime': req_hash,
        'files': bundled_files,
        'top': ['Start Vice Custom.command', 'README.txt'],
    }
    (app_dir / 'build.json').write_bytes((json.dumps(build_meta, indent=1) + '\n').encode('utf-8'))

    zip_name = f'ViceCustom-{version}-macos.zip'
    zip_path = out_dir / zip_name
    with zipfile.ZipFile(zip_path, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(top_dir.rglob('*')):
            if p.is_dir():
                continue
            rel = p.relative_to(stage).as_posix()
            zi = zipfile.ZipInfo(rel)
            zi.create_system = 3  # Unix permissions preserved on macOS
            zi.compress_type = zipfile.ZIP_DEFLATED
            is_exec = rel.endswith('.command') or rel.endswith('.sh')
            mode = (stat.S_IFREG | (0o755 if is_exec else 0o644))
            zi.external_attr = mode << 16
            z.writestr(zi, p.read_bytes())

    sha = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    print(f'Packaged {zip_path.name}: {zip_path.stat().st_size:,} bytes (SHA-256 {sha[:16]}...)')
    shutil.rmtree(stage, ignore_errors=True)
    return zip_path


if __name__ == '__main__':
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'build_out' / 'release'
    build_macos_zip(out)
