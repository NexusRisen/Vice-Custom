#!/bin/bash
# Builds Vice Custom.app and ViceCustom-<version>-macos-<arch>.dmg on a Mac (Apple Silicon or Intel).
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
PY="${PYTHON:-python3}"
VERSION=$("$PY" -c "import re; print(re.search(r\"VERSION = '([^']+)'\", open('engine/app.py', encoding='utf-8').read()).group(1))")
ARCH="$(uname -m)"
[ "$ARCH" = "arm64" ] || ARCH="x64"
OUT="${OUT:-$ROOT/build_out/release}"
mkdir -p "$OUT"

[ -x .venv/bin/python ] || "$PY" -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt pyinstaller

# Auto-discover all Python modules in engine/ and vendor/poc/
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

RELAY_ARGS=()
RELAY_TMP=""
if [ -n "${VC_RELAY_TOKEN:-}" ] && printf '%s' "$VC_RELAY_TOKEN" | grep -Eq '^[0-9a-fA-F]{64}$'; then
  mkdir -p build_out/work
  RELAY_TMP="$ROOT/build_out/work/relay.token"
  printf '%s\n' "$(printf '%s' "$VC_RELAY_TOKEN" | tr 'A-F' 'a-f')" > "$RELAY_TMP"
  RELAY_ARGS=(--add-data "$RELAY_TMP:.")
  echo "Bundling Vice Custom relay HMAC token (relay.token)"
fi

.venv/bin/python -m PyInstaller "$ROOT/engine/main.py" \
  --name "Vice Custom" --windowed --onedir --noconfirm --clean \
  --icon "$ROOT/assets/icon.icns" \
  --osx-bundle-identifier net.vicecustom.app \
  --distpath build_out/dist --workpath build_out/work --specpath build_out \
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

APP="$ROOT/build_out/dist/Vice Custom.app"
MACOS_DIR="$APP/Contents/MacOS"
mv "$MACOS_DIR/Vice Custom" "$MACOS_DIR/vice-custom-engine"
chmod +x "$MACOS_DIR/vice-custom-engine"

# Compile native Cocoa + WKWebView macOS desktop shell as the main app binary
echo "Compiling native macOS WKWebView launcher (launcher/ViceCustomMac.swift)..."
swiftc -O "$ROOT/launcher/ViceCustomMac.swift" \
  -o "$MACOS_DIR/Vice Custom" \
  -framework Cocoa -framework WebKit -framework Security
chmod +x "$MACOS_DIR/Vice Custom"

PLIST="$APP/Contents/Info.plist"
plutil -replace CFBundleShortVersionString -string "$VERSION" "$PLIST"
plutil -replace CFBundleVersion -string "$VERSION" "$PLIST"
plutil -replace NSHighResolutionCapable -bool true "$PLIST"
plutil -replace LSUIElement -bool false "$PLIST"
plutil -replace NSLocalNetworkUsageDescription -string "Vice Custom finds your PS5 and transfers your GTA VI story save over your home network." "$PLIST"
plutil -replace NSAppTransportSecurity -json '{"NSAllowsLocalNetworking": true}' "$PLIST"

codesign --force --deep --sign - "$APP"

# Stage drag-to-Applications DMG
DMG_STAGE="$ROOT/build_out/dmg_stage"
rm -rf "$DMG_STAGE"
mkdir -p "$DMG_STAGE"
cp -R "$APP" "$DMG_STAGE/"
ln -s /Applications "$DMG_STAGE/Applications"
cat > "$DMG_STAGE/README.txt" <<TXT
Vice Custom $VERSION for macOS ($ARCH)

1. Drag "Vice Custom.app" into Applications.
2. Open Vice Custom from Applications — it launches directly in its own native macOS desktop window.
   If macOS says the developer cannot be verified, right-click Vice Custom.app, click Open, then click Open again.
   (Or run once in Terminal: xattr -dr com.apple.quarantine "/Applications/Vice Custom.app")
3. Allow Local Network access when macOS prompts so your PS5 can connect.
4. Tip: You can also use View -> Open in Default Browser (Cmd+B) at any time if you prefer your browser.

Note: For automatic in-app updates, you can also use ViceCustom-$VERSION-macos.zip (universal Apple Silicon + Intel).
Support (Discord only): https://discord.gg/vicecustom
Website: https://vicecustom.net
TXT

DMG="$OUT/ViceCustom-$VERSION-macos-$ARCH.dmg"
rm -f "$DMG"
hdiutil create -volname "Vice Custom $VERSION" -srcfolder "$DMG_STAGE" -ov -format UDZO "$DMG"
rm -rf "$DMG_STAGE"
echo "Built $DMG ($(stat -f%z "$DMG" 2>/dev/null || wc -c < "$DMG") bytes)"
