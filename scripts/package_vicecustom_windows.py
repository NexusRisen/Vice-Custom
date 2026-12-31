# Vice Custom - Copyright (C) 2026 NexusRisen - Based on Save Garage by NotHGM (GPL-3.0 + NOTICE)
"""Builds and Ed25519-signs the Windows release of Vice Custom:
  build_out/release/ViceCustom-<version>-windows-x64.zip   (portable native desktop app + auto-updater asset)
  build_out/release/ViceCustom-<version>-Setup.exe         (standard Inno Setup 6 Windows installer + uninstaller)
  build_out/release/SHA256SUMS.txt
  build_out/release/SHA256SUMS.txt.sig

Zero .bat files, zero browser popup, and zero custom .NET dropper heuristics:
- Bundles Microsoft.Web.WebView2 .NET 4.x + x64 native loader cleanly inside app/webview2/.
- Compiles launcher/ViceCustom.cs with an explicit asInvoker Windows 10/11 manifest into ViceCustom.exe.
- Bundles clean embeddable Python runtime + app files (no data/, no relay.token, no __pycache__).
- Writes app/build.json for engine/updater.py.
- Packages ViceCustom-<version>-windows-x64.zip.
- Compiles launcher/ViceCustom.iss via Inno Setup 6 (ISCC.exe) into ViceCustom-<version>-Setup.exe
  with SolidCompression=no so AV scanners can inspect every individual file cleanly.
- Writes SHA256SUMS.txt for all release artifacts and Ed25519-signs SHA256SUMS.txt.sig with
  ~/.config/vicecustom-release/ed25519.key.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP_FILES = ('engine', 'vendor', 'ui', 'docs', 'LICENSE', 'NOTICE', 'CREDITS.md', 'README.md', 'requirements.txt')
CSC = Path(r'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe')
WV2_VER = '1.0.2903.40'
PYWIN_VER = os.environ.get('PYWIN', '3.12.10')


def app_version():
    m = re.search(r"^VERSION = '([^']+)'", (ROOT / 'engine' / 'app.py').read_text('utf-8'), re.M)
    assert m, 'VERSION not found in engine/app.py'
    return m.group(1)


def _build_fresh_embeddable_python(dest: Path) -> Path:
    """Download official python.org Windows x64 embeddable runtime and prebuilt cryptography/psutil wheels."""
    cache = ROOT / 'build_out' / 'cache'
    cache.mkdir(parents=True, exist_ok=True)
    embed_zip = cache / f'python-{PYWIN_VER}-embed-amd64.zip'
    if not embed_zip.is_file():
        url = f'https://www.python.org/ftp/python/{PYWIN_VER}/python-{PYWIN_VER}-embed-amd64.zip'
        print(f'Downloading {url} ...')
        urllib.request.urlretrieve(url, embed_zip)

    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(embed_zip) as z:
        z.extractall(dest)

    pths = list(dest.glob('python3*._pth'))
    assert pths, f'No ._pth file found in {dest}'
    pth = pths[0]
    pth_txt = pth.read_text('utf-8')
    if 'Lib\\site-packages' not in pth_txt:
        pth.write_text(pth_txt.rstrip() + '\r\nLib\\site-packages\r\nimport site\r\n', encoding='utf-8', newline='')

    pytag = ''.join(PYWIN_VER.split('.')[:2])
    wheels_dir = cache / f'wheels-win-{PYWIN_VER}'
    wheels_dir.mkdir(parents=True, exist_ok=True)
    if not list(wheels_dir.glob('*.whl')):
        cmd = [
            sys.executable, '-m', 'pip', 'download', '-q',
            '--only-binary=:all:', '--platform', 'win_amd64',
            '--implementation', 'cp', '--python-version', pytag,
            '-r', str(ROOT / 'requirements.txt'), '-d', str(wheels_dir),
        ]
        r = subprocess.run(cmd, capture_output=True, text=True)
        assert r.returncode == 0, f'pip download failed:\n{r.stdout}\n{r.stderr}'

    site_pkgs = dest / 'Lib' / 'site-packages'
    site_pkgs.mkdir(parents=True, exist_ok=True)
    for whl in sorted(wheels_dir.glob('*.whl')):
        with zipfile.ZipFile(whl) as z:
            z.extractall(site_pkgs)

    assert (dest / 'python.exe').is_file() and (site_pkgs / 'cryptography').is_dir() and (site_pkgs / 'psutil').is_dir()
    print(f'Prepared fresh embeddable Python {PYWIN_VER} runtime at {dest}')
    return dest


def find_python_runtime(fresh: bool = False):
    """Find a clean bundled embeddable Python runtime, or download official python.org embeddable + wheels."""
    cached_embed = ROOT / 'build_out' / 'cache' / f'python-embed-{PYWIN_VER}'
    if not fresh:
        candidates = [
            cached_embed,
            ROOT / 'build_out' / 'cache' / 'python-embed',
            Path(os.environ.get('LOCALAPPDATA', '')) / 'Programs' / 'Save Garage' / 'app' / 'python',
            Path(os.environ.get('LOCALAPPDATA', '')) / 'Programs' / 'Vice Custom' / 'app' / 'python',
            Path(os.environ.get('USERPROFILE', '')) / 'OneDrive' / 'Desktop' / 'SaveGarage' / 'app' / 'python',
        ]
        for c in candidates:
            if (c / 'python.exe').is_file() and (c / 'Lib' / 'site-packages' / 'cryptography').is_dir():
                return c
    return _build_fresh_embeddable_python(cached_embed)


def find_webview2_dlls():
    """Locate (or restore via dotnet) the 3 signed Microsoft.Web.WebView2 .NET 4.x x64 DLLs."""
    pkg_root = ROOT / 'build_out' / 'cache' / 'wv2_pkg' / 'pkgs' / 'microsoft.web.webview2' / WV2_VER
    core = pkg_root / 'lib' / 'net462' / 'Microsoft.Web.WebView2.Core.dll'
    winf = pkg_root / 'lib' / 'net462' / 'Microsoft.Web.WebView2.WinForms.dll'
    loader = pkg_root / 'runtimes' / 'win-x64' / 'native' / 'WebView2Loader.dll'
    if not (core.is_file() and winf.is_file() and loader.is_file()):
        cache = ROOT / 'build_out' / 'cache' / 'wv2_pkg'
        cache.mkdir(parents=True, exist_ok=True)
        csproj = cache / 'fetch.csproj'
        csproj.write_text(
            '<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>net472</TargetFramework>'
            '<EnableDefaultItems>false</EnableDefaultItems></PropertyGroup><ItemGroup>'
            f'<PackageReference Include="Microsoft.Web.WebView2" Version="{WV2_VER}" />'
            '</ItemGroup></Project>\n',
            encoding='utf-8',
        )
        r = subprocess.run(['dotnet', 'restore', str(csproj), '--packages', str(cache / 'pkgs')],
                           capture_output=True, text=True)
        assert r.returncode == 0, f'dotnet restore WebView2 failed:\n{r.stdout}\n{r.stderr}'
    assert core.is_file() and winf.is_file() and loader.is_file(), (core, winf, loader)
    return core, winf, loader


def _compile_cs(src: Path, out_exe: Path, version: str, refs: list[str], resources: list[str], manifest: Path | None = None):
    assert CSC.is_file(), f'Missing C# compiler at {CSC}'
    ico = ROOT / 'assets' / 'icon.ico'
    assert src.is_file() and ico.is_file(), (src, ico)
    out_exe.parent.mkdir(parents=True, exist_ok=True)
    tmp_src = out_exe.parent / f'_{src.stem}_build.cs'
    tmp_mf = None
    txt = src.read_text('utf-8')
    v4 = version + '.0' if version.count('.') == 2 else version
    txt = re.sub(r'AssemblyVersion\("[^"]+"\)', f'AssemblyVersion("{v4}")', txt)
    txt = re.sub(r'AssemblyFileVersion\("[^"]+"\)', f'AssemblyFileVersion("{v4}")', txt)
    tmp_src.write_text(txt, encoding='utf-8')
    try:
        cmd = [
            str(CSC), '/nologo', '/target:winexe', '/optimize+', '/platform:x64',
            f'/win32icon:{ico}', f'/out:{out_exe}',
        ]
        if manifest and manifest.is_file():
            tmp_mf = out_exe.parent / f'_{src.stem}_build.manifest'
            mf_txt = re.sub(r'assemblyIdentity version="[^"]+"', f'assemblyIdentity version="{v4}"', manifest.read_text('utf-8'))
            tmp_mf.write_text(mf_txt, encoding='utf-8')
            cmd.append(f'/win32manifest:{tmp_mf}')
        cmd.extend(f'/r:{r}' for r in refs)
        cmd.extend(f'/resource:{res}' for res in resources)
        cmd.append(str(tmp_src))
        r = subprocess.run(cmd, capture_output=True, text=True)
        assert r.returncode == 0, f'csc failed for {src.name}:\n{r.stdout}\n{r.stderr}'
    finally:
        tmp_src.unlink(missing_ok=True)
        if tmp_mf is not None:
            tmp_mf.unlink(missing_ok=True)
    print(f'Compiled {out_exe.name}: {out_exe.stat().st_size:,} bytes')


def compile_launcher(out_exe: Path, version: str, wv2_core: Path, wv2_winf: Path):
    icon_png = ROOT / 'assets' / 'icon-128.png'
    manifest = ROOT / 'launcher' / 'ViceCustom.manifest'
    assert icon_png.is_file() and manifest.is_file(), (icon_png, manifest)
    _compile_cs(
        ROOT / 'launcher' / 'ViceCustom.cs',
        out_exe,
        version,
        refs=[
            'System.Windows.Forms.dll',
            'System.Drawing.dll',
            str(wv2_core),
            str(wv2_winf),
        ],
        resources=[f'{icon_png},vc-icon.png'],
        manifest=manifest,
    )


def find_iscc() -> Path:
    """Locate Inno Setup 6 command-line compiler (ISCC.exe)."""
    candidates = [
        os.environ.get('INNO_ISCC', ''),
        shutil.which('ISCC') or '',
        shutil.which('iscc') or '',
        r'C:\Program Files (x86)\Inno Setup 6\ISCC.exe',
        r'C:\Program Files\Inno Setup 6\ISCC.exe',
        str(Path(os.environ.get('LOCALAPPDATA', '')) / 'Programs' / 'Inno Setup 6' / 'ISCC.exe'),
    ]
    for c in candidates:
        if c and Path(c).is_file():
            return Path(c)
    raise FileNotFoundError(
        'Inno Setup 6 (ISCC.exe) was not found. Install Inno Setup 6 or set INNO_ISCC.'
    )


def build_inno_installer(source_dir: Path, out_dir: Path, version: str) -> Path:
    """Build a clean, standard Inno Setup 6 Windows installer (no custom .NET dropper heuristics)."""
    iscc = find_iscc()
    iss = ROOT / 'launcher' / 'ViceCustom.iss'
    assert iss.is_file() and source_dir.is_dir(), (iss, source_dir)
    cmd = [
        str(iscc),
        '/Qp',
        f'/DAppVersion={version}',
        f'/DSourceDir={source_dir}',
        f'/DOutputDir={out_dir}',
        f'/DRepoRoot={ROOT}',
        str(iss),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    assert r.returncode == 0, f'ISCC failed:\n{r.stdout}\n{r.stderr}'
    setup_path = out_dir / f'ViceCustom-{version}-Setup.exe'
    assert setup_path.is_file() and setup_path.read_bytes()[:2] == b'MZ', f'Missing Inno Setup output: {setup_path}'
    print(f'Compiled Inno Setup installer {setup_path.name}: {setup_path.stat().st_size:,} bytes')
    return setup_path


def runtime_sha256(rt_dir: Path):
    lines = []
    for d, dirs, fs in os.walk(rt_dir):
        dirs.sort()
        for n in sorted(fs):
            p = Path(d) / n
            h = hashlib.sha256(p.read_bytes()).hexdigest()
            lines.append((p.relative_to(rt_dir).as_posix(), h))
    return hashlib.sha256(''.join(f'{h}  {p}\n' for p, h in sorted(lines)).encode()).hexdigest()


def copy_clean_tree(src: Path, dst: Path):
    if src.is_dir():
        shutil.copytree(src, dst, ignore=shutil.ignore_patterns('__pycache__', '*.pyc', '.DS_Store', 'relay.token', 'mm-hq'))
    else:
        shutil.copy2(src, dst)


def build_release(out_dir: Path, sign: bool = True, fresh_runtime: bool = False):
    version = app_version()
    stage = ROOT / 'build_out' / 'stage_vc'
    if stage.exists():
        shutil.rmtree(stage)
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    top_dir = stage / 'ViceCustom'
    app_dir = top_dir / 'app'
    app_dir.mkdir(parents=True, exist_ok=True)

    # 1. Copy clean app files (no __pycache__, no local relay.token, no data/)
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
        (app_dir / 'relay.token').write_text(relay_tok + '\n', encoding='ascii', newline='\n')
        bundled_files.append('relay.token')
        print('Bundled Vice Custom relay HMAC token (relay.token)')

    # 2. Bundle signed Microsoft WebView2 runtime DLLs cleanly into app/webview2/
    wv2_core, wv2_winf, wv2_loader = find_webview2_dlls()
    wv2_dir = app_dir / 'webview2'
    wv2_dir.mkdir(parents=True, exist_ok=True)
    for dll in (wv2_core, wv2_winf, wv2_loader):
        shutil.copy2(dll, wv2_dir / dll.name)
    print(f'Bundled Microsoft.Web.WebView2 {WV2_VER} into app/webview2/')

    # 3. Copy embeddable Python runtime
    py_src = find_python_runtime(fresh=fresh_runtime)
    shutil.copytree(py_src, app_dir / 'python', ignore=shutil.ignore_patterns('*.tmp'))
    print(f'Bundled Python runtime from {py_src}')

    # 4. Compile native ViceCustom.exe desktop app (animated GTA VI splash + embedded WebView2 window!)
    exe_path = top_dir / 'ViceCustom.exe'
    compile_launcher(exe_path, version, wv2_core, wv2_winf)

    # 5. Write clean Windows README.txt
    readme_txt = (
        f'Vice Custom {version} for Windows 10 and 11 (Native Desktop App)\r\n\r\n'
        '1. Double-click "ViceCustom.exe". If Windows SmartScreen appears, click More info, then Run anyway.\r\n'
        '2. When Windows Firewall asks about Python, allow it on private networks so your PS5 can reach this PC.\r\n'
        '3. Vice Custom shows its animated Leonida splash screen and opens directly in its own native desktop window\r\n'
        '   (pass --browser if you ever prefer opening it in a web browser).\r\n\r\n'
        'Saves, sign-in and backups are kept in %LOCALAPPDATA%\\ViceCustom\r\n'
        '(existing Save Garage saves and pairing are copied automatically on first start).\r\n\r\n'
        'Support (Discord only): https://discord.gg/vicecustom\r\n'
        'Source & releases: https://github.com/NexusRisen/Vice-Custom\r\n'
        'Based on Save Garage by NotHGM (https://github.com/NotHGM/save-garage) - GNU GPL v3 + NOTICE.\r\n'
    )
    (top_dir / 'README.txt').write_text(readme_txt, encoding='utf-8')

    # 6. Write app/build.json matching engine/updater.py's exact schema
    # Note: app/webview2/ is bundled like app/python/ (static shell DLLs locked by ViceCustom.exe while running),
    # so it stays outside build_meta['files'] to allow clean live in-app updates without PermissionError.
    rt_hash = runtime_sha256(app_dir / 'python')
    build_meta = {
        'flavour': 'windows',
        'version': version,
        'runtime': rt_hash,
        'files': bundled_files,
        'top': ['ViceCustom.exe', 'README.txt'],
    }
    (app_dir / 'build.json').write_text(json.dumps(build_meta, indent=1) + '\n', encoding='utf-8', newline='\n')

    # 7. Package ViceCustom-<version>-windows-x64.zip (portable + auto-updater payload)
    zip_name = f'ViceCustom-{version}-windows-x64.zip'
    zip_path = out_dir / zip_name
    with zipfile.ZipFile(zip_path, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for p in sorted(top_dir.rglob('*')):
            if p.is_dir():
                continue
            rel = p.relative_to(stage).as_posix()
            z.write(p, arcname=rel)
    zip_sha = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    print(f'Packaged {zip_path.name}: {zip_path.stat().st_size:,} bytes (SHA-256 {zip_sha[:16]}...)')

    # 8. Compile standard Inno Setup 6 Windows Installer (ViceCustom-<version>-Setup.exe)
    setup_name = f'ViceCustom-{version}-Setup.exe'
    setup_path = build_inno_installer(top_dir, out_dir, version)
    setup_sha = hashlib.sha256(setup_path.read_bytes()).hexdigest()
    print(f'Packaged {setup_path.name}: {setup_path.stat().st_size:,} bytes (SHA-256 {setup_sha[:16]}...)')

    # 8b. Wrap Setup.exe inside ViceCustom-<version>-Installer.zip so browsers don't block direct .exe downloads
    inst_zip_name = f'ViceCustom-{version}-Installer.zip'
    inst_zip_path = out_dir / inst_zip_name
    with zipfile.ZipFile(inst_zip_path, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        z.write(setup_path, arcname=setup_name)
    inst_zip_sha = hashlib.sha256(inst_zip_path.read_bytes()).hexdigest()
    print(f'Packaged {inst_zip_path.name}: {inst_zip_path.stat().st_size:,} bytes (SHA-256 {inst_zip_sha[:16]}...)')

    # 9. Include any cross-platform macOS / Linux release artifacts (from build_out/cross_artifacts or local macOS packager)
    entries = [
        (inst_zip_sha, inst_zip_name),
        (setup_sha, setup_name),
        (zip_sha, zip_name),
    ]
    cross_dir = ROOT / 'build_out' / 'cross_artifacts'
    if cross_dir.is_dir():
        for extra in sorted(cross_dir.glob(f'ViceCustom-{version}-*')):
            if not extra.is_file() or extra.name in (setup_name, zip_name):
                continue
            dst = out_dir / extra.name
            shutil.copy2(extra, dst)
            esh = hashlib.sha256(dst.read_bytes()).hexdigest()
            entries.append((esh, dst.name))
            print(f'Included cross-platform artifact {dst.name}: {dst.stat().st_size:,} bytes (SHA-256 {esh[:16]}...)')

    # 10. Write unified SHA256SUMS.txt covering all release artifacts and Ed25519-sign
    sums = ''.join(f'{h}  {n}\n' for h, n in entries)
    (out_dir / 'SHA256SUMS.txt').write_text(sums, encoding='utf-8', newline='\n')

    if sign:
        r = subprocess.run([sys.executable, str(ROOT / 'scripts' / 'sign_release.py'), 'sign', str(out_dir)],
                           capture_output=True, text=True)
        assert r.returncode == 0, f'sign_release failed:\n{r.stdout}\n{r.stderr}'
        print(r.stdout.strip())
    return top_dir, zip_path, setup_path


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Build Vice Custom Windows Setup.exe + portable ZIP.')
    ap.add_argument('out_dir', nargs='?', default=str(ROOT / 'build_out' / 'release'))
    ap.add_argument('--no-sign', action='store_true', help='Skip local Ed25519 signing (for CI builds)')
    ap.add_argument('--fresh-runtime', action='store_true', help='Download fresh official python.org embeddable runtime')
    ns = ap.parse_args()
    build_release(Path(ns.out_dir), sign=not ns.no_sign, fresh_runtime=ns.fresh_runtime)
