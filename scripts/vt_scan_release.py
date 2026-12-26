"""Upload release binaries to VirusTotal v3 API so every SHA-256 link on vicecustom.net and GitHub is live.

Usage:
  python scripts/vt_scan_release.py <release_folder>

Reads the VirusTotal API key from:
  1. VT_API_KEY environment variable, or
  2. ~/.config/vicecustom-release/vt.key

Supports files up to 650 MB via /api/v3/files/upload_url and skips files already indexed by SHA-256.
Respects the free VirusTotal API rate limit (4 req/min).
"""
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

KEY_FILE = Path.home() / '.config' / 'vicecustom-release' / 'vt.key'
SKIP_NAMES = {'SHA256SUMS.txt', 'SHA256SUMS.txt.sig'}
LARGE_THRESHOLD = 31 * 1024 * 1024  # 31 MB (VT direct upload limit is 32 MB)


def load_api_key() -> str:
    env = os.environ.get('VT_API_KEY', '').strip()
    if env:
        return env
    if KEY_FILE.is_file():
        return KEY_FILE.read_text(encoding='ascii').strip()
    raise SystemExit(f'Missing VT_API_KEY env var or {KEY_FILE}')


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def vt_get_json(url: str, api_key: str) -> tuple[int, dict]:
    req = urllib.request.Request(url, headers={'x-apikey': api_key, 'Accept': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        body = e.read().decode('utf-8', 'ignore')
        try:
            return e.code, json.loads(body)
        except Exception:
            return e.code, {'raw': body}


def vt_upload_file(path: Path, api_key: str) -> str:
    size = path.stat().st_size
    if size >= LARGE_THRESHOLD:
        code, data = vt_get_json('https://www.virustotal.com/api/v3/files/upload_url', api_key)
        if code != 200 or 'data' not in data:
            raise RuntimeError(f'Failed to get upload_url ({code}): {data}')
        upload_url = data['data']
    else:
        upload_url = 'https://www.virustotal.com/api/v3/files'

    boundary = '----ViceCustomVT' + uuid.uuid4().hex
    head = (
        f'--{boundary}\r\n'
        f'Content-Disposition: form-data; name="file"; filename="{path.name}"\r\n'
        f'Content-Type: application/octet-stream\r\n\r\n'
    ).encode('utf-8')
    tail = f'\r\n--{boundary}--\r\n'.encode('utf-8')
    payload = head + path.read_bytes() + tail

    req = urllib.request.Request(
        upload_url,
        data=payload,
        method='POST',
        headers={
            'x-apikey': api_key,
            'Content-Type': f'multipart/form-data; boundary={boundary}',
            'Content-Length': str(len(payload)),
        },
    )
    with urllib.request.urlopen(req, timeout=300) as r:
        resp = json.loads(r.read().decode('utf-8'))
        return str((resp.get('data') or {}).get('id', ''))


def main() -> int:
    if len(sys.argv) != 2:
        print('Usage: python scripts/vt_scan_release.py <release_folder>', file=sys.stderr)
        return 2
    folder = Path(sys.argv[1])
    if not folder.is_dir():
        print(f'Folder not found: {folder}', file=sys.stderr)
        return 2
    api_key = load_api_key()
    files = sorted(p for p in folder.iterdir() if p.is_file() and p.name not in SKIP_NAMES)
    if not files:
        print('No release binaries found in folder.', file=sys.stderr)
        return 1

    req_count = 0
    for idx, f in enumerate(files):
        digest = sha256_file(f)
        vt_url = f'https://www.virustotal.com/gui/file/{digest}'
        size_mb = f.stat().st_size / (1024 * 1024)
        print(f'[{idx + 1}/{len(files)}] {f.name} ({size_mb:.1f} MB) sha256={digest[:16]}...')

        if req_count > 0:
            time.sleep(16)  # free API: 4 requests/min
        code, info = vt_get_json(f'https://www.virustotal.com/api/v3/files/{digest}', api_key)
        req_count += 1
        if code == 200:
            stats = ((info.get('data') or {}).get('attributes') or {}).get('last_analysis_stats') or {}
            print(f'  Already indexed on VirusTotal! stats={stats} -> {vt_url}')
            continue

        time.sleep(16)
        analysis_id = vt_upload_file(f, api_key)
        req_count += 2 if f.stat().st_size >= LARGE_THRESHOLD else 1
        print(f'  Uploaded! analysis_id={analysis_id[:24]}... -> {vt_url}')

    print('All binaries submitted/verified on VirusTotal.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
