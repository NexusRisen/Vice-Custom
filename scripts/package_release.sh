#!/bin/bash
# Builds Vice Custom release packages on Linux or macOS:
#   ViceCustom-<version>-macos.zip         universal Apple Silicon + Intel double-click launcher (auto-updates)
#   ViceCustom-<version>-linux-x64.tar.gz  self-contained Linux x64 PyInstaller bundle (when run on Linux)
#   ViceCustom-<version>-macos-<arch>.dmg  native macOS .app DMG (when run on macOS)
# For Windows builds (ViceCustom-<version>-Setup.exe + windows-x64.zip), run:
#   python scripts/package_vicecustom_windows.py
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
OUT="${OUT:-$ROOT/build_out/release}"
mkdir -p "$OUT"

echo "== Vice Custom cross-platform packager (OUT=$OUT)"
python3 scripts/package_vicecustom_macos.py "$OUT"

case "$(uname -s)" in
  Linux*)
    OUT="$OUT" ./scripts/build_linux.sh
    ;;
  Darwin*)
    OUT="$OUT" ./scripts/build_macos.sh
    ;;
  *)
    echo "Run scripts/package_vicecustom_windows.py on Windows for Setup.exe and windows-x64.zip."
    ;;
esac

(cd "$OUT" && shasum -a 256 ViceCustom-* 2>/dev/null || sha256sum ViceCustom-*) > "$OUT/SHA256SUMS.txt"
ls -la "$OUT"
cat "$OUT/SHA256SUMS.txt"
