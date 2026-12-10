#!/bin/bash
# Builds Vice Custom for Linux x64 (self-contained PyInstaller folder + auto-updating tar.gz).
# Output: build_out/release/ViceCustom-<version>-linux-x64.tar.gz (or OUT=<dir>).
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
PY="${PYTHON:-python3}"
VERSION=$("$PY" -c "import re; print(re.search(r\"VERSION = '([^']+)'\", open('engine/app.py', encoding='utf-8').read()).group(1))")
OUT="${OUT:-$ROOT/build_out/release}"
mkdir -p "$OUT"

[ -x .venv/bin/python ] || "$PY" -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt pyinstaller

# Auto-discover all Python modules in engine/ and vendor/poc/ so PyInstaller never misses any runtime import.
HIDDEN_ARGS=()
while IFS= read -r mod; do
  [ -n "$mod" ] && HIDDEN_ARGS+=(--hidden-import "$mod")
done < <(.venv/bin/python - <<'PY'
from pathlib import Path

mods = set([
    'sqlite3', 'ipaddress', 'select', 'uuid', 'hashlib', 'tempfile',
    'argparse', 'contextlib', 'stat', 'zipfile', 'tarfile', 'secrets',
    'runpy', 'urllib.parse', 'urllib.request', 'webbrowser', 'fcntl',
    'mimetypes', 'queue', 'filecmp', 'struct', 'math', 'atexit',
])
root = Path('.')
for p in (root / 'engine').glob('*.py'):
    if p.name != '__init__.py':
        mods.add(p.stem)
for p in (root / 'engine' / 'workers').glob('*.py'):
    if p.name != '__init__.py':
        mods.add(p.stem)
for p in (root / 'vendor' / 'poc').glob('*.py'):
    if p.name != '__init__.py':
        mods.add('poc.' + p.stem)
for m in sorted(mods):
    print(m)
PY
)

.venv/bin/python -m PyInstaller "$ROOT/engine/main.py" \
  --name ViceCustom --onedir --noconfirm --clean \
  --distpath build_out/dist --workpath build_out/work --specpath build_out \
  --paths "$ROOT/engine" --paths "$ROOT/engine/workers" --paths "$ROOT/vendor" \
  --add-data "$ROOT/vendor:vendor" \
  --add-data "$ROOT/ui:ui" \
  --add-data "$ROOT/docs:docs" \
  --add-data "$ROOT/engine/workers:engine/workers" \
  --add-data "$ROOT/LICENSE:." \
  --add-data "$ROOT/NOTICE:." \
  --add-data "$ROOT/CREDITS.md:." \
  --add-data "$ROOT/README.md:." \
  "${HIDDEN_ARGS[@]}" \
  --collect-all cryptography --collect-all psutil

DIST="$ROOT/build_out/dist/ViceCustom"
cp "$ROOT/assets/icon-512.png" "$DIST/vicecustom.png"

# Dereference any symlinks inside _internal/ into real files so engine/updater.py accepts the tar.gz safely.
.venv/bin/python - "$DIST" <<'PY'
import os, shutil, sys
from pathlib import Path

dist = Path(sys.argv[1])
count = 0
for p in list(dist.rglob('*')):
    if p.is_symlink():
        target = p.resolve()
        if target.is_file():
            p.unlink()
            shutil.copy2(target, p)
            count += 1
        elif target.is_dir():
            p.unlink()
            shutil.copytree(target, p)
            count += 1
print(f'Dereferenced {count} symlinks inside {dist}')
PY

cat > "$DIST/install-desktop.sh" <<'SH'
#!/bin/bash
# Adds Vice Custom to your Linux desktop application menu (GNOME, KDE, SteamOS Desktop, XFCE, etc.).
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
APP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ICON_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/512x512/apps"
mkdir -p "$APP_DIR" "$ICON_DIR"
cp "$DIR/vicecustom.png" "$ICON_DIR/vicecustom.png"
cat > "$APP_DIR/vicecustom.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Vice Custom
Comment=GTA VI Story Save Editor for PS5, Xbox & PC
Exec="$DIR/ViceCustom" --open
Icon=vicecustom
Terminal=false
Categories=Utility;Game;
StartupNotify=true
EOF
chmod +x "$APP_DIR/vicecustom.desktop"
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$APP_DIR" 2>/dev/null || true
echo "Installed Vice Custom launcher to $APP_DIR/vicecustom.desktop"
echo ""
echo "Tip for PS5 Wi-Fi transfers on Linux (ports 1004-1006):"
echo "  sudo sysctl -w net.ipv4.ip_unprivileged_port_start=1004"
echo "  sudo ufw allow 1004:1005/tcp && sudo ufw allow 1006/udp"
SH
chmod +x "$DIST/install-desktop.sh"

cat > "$DIST/README.txt" <<TXT
Vice Custom $VERSION for Linux (x64 / Steam Deck)

Quick Start:
  ./ViceCustom --open

Optional desktop menu icon (GNOME / KDE / SteamOS Desktop Mode):
  ./install-desktop.sh

Requirements:
  - curl must be installed (preinstalled on most Linux distros and SteamOS).
  - For PS5 Wi-Fi Data Transfer (ports 1004-1006 are privileged on Linux):
      sudo sysctl -w net.ipv4.ip_unprivileged_port_start=1004
      sudo ufw allow 1004:1005/tcp
      sudo ufw allow 1006/udp
    (You can reset unprivileged ports afterwards with ...=1024.)

Saves, pairings, and backups are kept in:
  ~/.local/share/ViceCustom
Dated save copies are mirrored to:
  ~/Downloads/Vice Custom Saves

Support (Discord only): https://discord.gg/vicecustom
Website & Web Editor:   https://vicecustom.net
Source & releases:      https://github.com/NexusRisen/Vice-Custom
Based on Save Garage by NotHGM (https://github.com/NotHGM/save-garage) - GNU GPL v3 + NOTICE.
TXT

# Write build.json matching engine/updater.py's Linux layout contract
VERSION="$VERSION" .venv/bin/python - "$DIST/build.json" <<'PY'
import json, os, sys
from pathlib import Path

out = Path(sys.argv[1])
files = sorted(set(os.listdir(out.parent)) | {'build.json'})
meta = {'flavour': 'linux', 'version': os.environ['VERSION'], 'files': files}
out.write_text(json.dumps(meta, indent=1) + '\n', encoding='utf-8')
print('Wrote', out, meta)
PY

ARCHIVE="$OUT/ViceCustom-$VERSION-linux-x64.tar.gz"
rm -f "$ARCHIVE"
tar -C "$ROOT/build_out/dist" -czf "$ARCHIVE" ViceCustom
echo "Built $ARCHIVE ($(stat -c%s "$ARCHIVE" 2>/dev/null || wc -c < "$ARCHIVE") bytes)"
