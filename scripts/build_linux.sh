#!/bin/bash
# Builds Vice Custom for Linux x64 (compatible with openSUSE Leap & Tumbleweed, Fedora, Ubuntu, Debian, Mint, Arch, SteamOS).
# Build inside python:3.12-bullseye (glibc 2.31) for wide distro compatibility (openSUSE Leap 15.x+, Tumbleweed, Ubuntu 20.04+, etc.).
# Output: build_out/release/ViceCustom-<version>-linux-x64.tar.gz (or OUT=<dir>).
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
PY="${PYTHON:-python3}"
VENV="${VENV:-$ROOT/.venv}"
WORK="${WORK:-$ROOT/build_out/work_linux}"
DIST_PARENT="${DIST_PARENT:-$ROOT/build_out/dist_linux}"
VERSION=$("$PY" -c "import re; print(re.search(r\"VERSION = '([^']+)'\", open('engine/app.py', encoding='utf-8').read()).group(1))")
OUT="${OUT:-$ROOT/build_out/release}"
mkdir -p "$OUT" "$WORK" "$DIST_PARENT"

[ -x "$VENV/bin/python" ] || "$PY" -m venv "$VENV"
"$VENV/bin/pip" install -q --upgrade pip
"$VENV/bin/pip" install -q -r requirements.txt pyinstaller

# Auto-discover all Python modules in engine/ and vendor/poc/ so PyInstaller never misses any runtime import.
HIDDEN_ARGS=()
while IFS= read -r mod; do
  [ -n "$mod" ] && HIDDEN_ARGS+=(--hidden-import "$mod")
done < <("$VENV/bin/python" - <<'PY'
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

RELAY_ARGS=()
RELAY_TMP=""
if [ -n "${VC_RELAY_TOKEN:-}" ] && printf '%s' "$VC_RELAY_TOKEN" | grep -Eq '^[0-9a-fA-F]{64}$'; then
  RELAY_TMP="$WORK/relay.token"
  printf '%s\n' "$(printf '%s' "$VC_RELAY_TOKEN" | tr 'A-F' 'a-f')" > "$RELAY_TMP"
  RELAY_ARGS=(--add-data "$RELAY_TMP:.")
  echo "Bundling Vice Custom relay HMAC token (relay.token)"
fi

"$VENV/bin/python" -m PyInstaller "$ROOT/engine/main.py" \
  --name ViceCustom --onedir --noconfirm --clean \
  --distpath "$DIST_PARENT" --workpath "$WORK" --specpath "$WORK" \
  --paths "$ROOT/engine" --paths "$ROOT/engine/workers" --paths "$ROOT/vendor" \
  --add-data "$ROOT/vendor:vendor" \
  --add-data "$ROOT/ui:ui" \
  --add-data "$ROOT/assets/ps5:assets/ps5" \
  --add-data "$ROOT/docs:docs" \
  --add-data "$ROOT/engine/workers:engine/workers" \
  --add-data "$ROOT/engine/bodysliders.json:engine" \
  --add-data "$ROOT/LICENSE:." \
  --add-data "$ROOT/NOTICE:." \
  --add-data "$ROOT/CREDITS.md:." \
  --add-data "$ROOT/README.md:." \
  "${RELAY_ARGS[@]}" \
  "${HIDDEN_ARGS[@]}" \
  --collect-all cryptography --collect-all psutil

[ -n "$RELAY_TMP" ] && rm -f "$RELAY_TMP" || true

DIST="$DIST_PARENT/ViceCustom"
cp "$ROOT/assets/icon-512.png" "$DIST/vicecustom.png"

# Dereference any symlinks inside _internal/ into real files so engine/updater.py accepts the tar.gz safely.
"$VENV/bin/python" - "$DIST" <<'PY'
import shutil, sys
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

cat > "$DIST/setup-ps5-ports.sh" <<'SH'
#!/bin/bash
# Opens PS5 Data Transfer ports (TCP 1004-1005, UDP 1006) on openSUSE (firewalld), Fedora, Ubuntu/Debian (ufw), Arch, and SteamOS.
# Usage:
#   ./setup-ps5-ports.sh              (temporary until reboot)
#   ./setup-ps5-ports.sh --permanent  (keep firewalld rules across reboots)
#   ./setup-ps5-ports.sh --reset      (restore unprivileged port start back to 1024)
set -euo pipefail

SYSCTL="$(command -v sysctl || ([ -x /usr/sbin/sysctl ] && echo /usr/sbin/sysctl) || ([ -x /sbin/sysctl ] && echo /sbin/sysctl) || echo sysctl)"

if [ "${1:-}" = "--reset" ]; then
  echo "Restoring net.ipv4.ip_unprivileged_port_start=1024 ..."
  sudo "$SYSCTL" -w net.ipv4.ip_unprivileged_port_start=1024
  exit 0
fi

echo "Allowing unprivileged ports starting at 1004 for PS5 Data Transfer..."
sudo "$SYSCTL" -w net.ipv4.ip_unprivileged_port_start=1004

if command -v firewall-cmd >/dev/null 2>&1 && sudo firewall-cmd --state >/dev/null 2>&1; then
  echo "Detected firewalld (openSUSE / Fedora / RHEL). Allowing TCP 1004-1005 & UDP 1006..."
  sudo firewall-cmd --add-port=1004-1005/tcp --add-port=1006/udp
  if [ "${1:-}" = "--permanent" ]; then
    sudo firewall-cmd --permanent --add-port=1004-1005/tcp --add-port=1006/udp
    sudo firewall-cmd --reload
  fi
  echo "Done! firewalld ports are open."
elif command -v ufw >/dev/null 2>&1 && sudo ufw status 2>/dev/null | grep -qi "Status: active"; then
  echo "Detected active ufw (Ubuntu / Debian / Mint). Allowing TCP 1004-1005 & UDP 1006..."
  sudo ufw allow 1004:1005/tcp
  sudo ufw allow 1006/udp
  echo "Done! ufw ports are open."
else
  echo "No active firewalld or ufw firewall detected. Ports 1004-1006 are ready for Vice Custom!"
fi
SH
chmod +x "$DIST/setup-ps5-ports.sh"

cat > "$DIST/install-desktop.sh" <<'SH'
#!/bin/bash
# Adds Vice Custom to your Linux desktop application menu (openSUSE KDE/GNOME, Fedora, Ubuntu, Mint, Arch, SteamOS).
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
Comment=GTA VI / GTA 6 Story Save Editor for PS5, Xbox & PC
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
echo "For PS5 Wi-Fi transfers on Linux (openSUSE, Fedora, Ubuntu, Arch, SteamOS), run:"
echo "  \"$DIR/setup-ps5-ports.sh\""
SH
chmod +x "$DIST/install-desktop.sh"

cat > "$DIST/README.txt" <<TXT
Vice Custom $VERSION for Linux x64 (openSUSE Leap & Tumbleweed, Fedora, Ubuntu, Debian, Mint, Arch, Steam Deck)

Quick Start:
  ./ViceCustom --open

Optional desktop menu icon (KDE Plasma, GNOME, XFCE, SteamOS Desktop Mode):
  ./install-desktop.sh

PS5 Wi-Fi Data Transfer Setup (ports 1004-1006):
  Run the included helper script (auto-detects firewalld on openSUSE/Fedora and ufw on Ubuntu/Debian):
    ./setup-ps5-ports.sh

  Or run manually:
    # All Linux distros (allow ports 1004-1006 without running as root):
    sudo sysctl -w net.ipv4.ip_unprivileged_port_start=1004

    # openSUSE (Leap & Tumbleweed) / Fedora / RHEL (firewalld):
    sudo firewall-cmd --add-port=1004-1005/tcp --add-port=1006/udp

    # Ubuntu / Debian / Linux Mint (ufw):
    sudo ufw allow 1004:1005/tcp && sudo ufw allow 1006/udp

  Reset unprivileged ports when finished:
    ./setup-ps5-ports.sh --reset

Requirements:
  - curl must be installed (preinstalled on openSUSE, Fedora, Ubuntu, and SteamOS).
  - glibc 2.31+ (works on openSUSE Leap 15.4+, openSUSE Tumbleweed, Ubuntu 20.04+, Debian 11+, Fedora, Arch, SteamOS).

Saves, pairings, and backups are kept in:
  ~/.local/share/ViceCustom
Dated save copies are mirrored to:
  ~/Downloads/Vice Custom Saves (or your localized XDG Downloads folder)

Support (Discord only): https://discord.gg/vicecustom
Website & Web Editor:   https://vicecustom.net
Source & releases:      https://github.com/NexusRisen/Vice-Custom
Based on Save Garage by NotHGM (https://github.com/NotHGM/save-garage) - GNU GPL v3 + NOTICE.
TXT

# Write build.json matching engine/updater.py's Linux layout contract
VERSION="$VERSION" "$VENV/bin/python" - "$DIST/build.json" <<'PY'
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
tar -C "$DIST_PARENT" -czf "$ARCHIVE" ViceCustom
chmod a+r "$ARCHIVE"
echo "Built $ARCHIVE ($(stat -c%s "$ARCHIVE" 2>/dev/null || wc -c < "$ARCHIVE") bytes)"
