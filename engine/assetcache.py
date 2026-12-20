# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""3D models kept on this computer (GET /assets3d-local/<file> and on-disk six.mics.dev cache).
Off unless config.json says "models3d": {"cache": true}. READ ONLY as far as saves go: nothing here reads or writes
a save.

With it on, 3D model files fetched by Vice Custom are stored in the local data folder (DATA/assets3d-cache) on first
request (never a bulk download) and served directly from disk on repeat views so 3D views open faster and keep working
without the network. JSON lists/metadata refresh automatically after 7 days so new models appear. Nothing is uploaded
or shared, and deleting the folder empties the cache.
"""
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

PREFIX = '/assets3d-local/'
TIMEOUT = 120
REFRESH_LISTS = 7 * 86400          # .json lists/metadata are fetched again after a week
MAX_BYTES = 128 * 1024 * 1024      # size cap so a bad answer can't fill the disk
TYPES = {'.glb': 'model/gltf-binary', '.json': 'application/json', '.webp': 'image/webp', '.png': 'image/png',
         '.jpg': 'image/jpeg', '.bin': 'application/octet-stream', '.ktx2': 'image/ktx2'}
# plain names in at most 10 folders, no '..', no hidden files, known file type
SAFE = re.compile(r'^(?:[A-Za-z0-9_][A-Za-z0-9._~-]{0,120}/){0,10}[A-Za-z0-9_][A-Za-z0-9._~-]{0,160}$')
NOWIN = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
_LOCKS, _LOCKS_LOCK = {}, threading.Lock()


def enabled(cfg):
    """Whether config.json turns the cache on ("models3d": {"cache": true}); off by default."""
    m = cfg.get('models3d') if isinstance(cfg, dict) else None
    return isinstance(m, dict) and m.get('cache') is True


def safe_rel(rel):
    """The cache-relative path if it is one this cache serves, else None."""
    if not isinstance(rel, str) or not SAFE.match(rel) or '..' in rel.split('/'):
        return None
    return rel if Path(rel).suffix.lower() in TYPES else None


def _lock(rel):
    with _LOCKS_LOCK:
        return _LOCKS.setdefault(rel, threading.Lock())


def _curl():
    if os.name == 'nt':
        return os.path.join(os.environ.get('SystemRoot') or r'C:\Windows', 'System32', 'curl.exe')
    return shutil.which('curl') or 'curl'


def fetch(url, dest, curl=None, proxy=''):
    """Download url into dest (through a .part file). True when a whole file came back with HTTP 200."""
    import garlic
    curl = curl or _curl()
    part = dest.with_name(dest.name + '.part')
    # Pin scheme to HTTPS for both the initial request and any redirect so a 3xx can never bounce to HTTP/LAN/loopback.
    cmd = [curl, '-q', '-sS', '-f', '-L', '--max-redirs', '2', '--proto', '=https', '--proto-redir', '=https',
           '-m', str(TIMEOUT), '--connect-timeout', '15', '--max-filesize', str(MAX_BYTES)]
    if proxy:
        cmd += ['-x', proxy]
    cmd += ['-o', str(part), url]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=TIMEOUT + 10, creationflags=NOWIN, env=garlic.curl_env())
    except (subprocess.SubprocessError, OSError):
        r = None
    if r is None or r.returncode != 0 or not part.is_file() or part.stat().st_size == 0:
        part.unlink(missing_ok=True)
        return False
    os.replace(part, dest)
    return True


def get(root, rel, upstream, fetcher=None, proxy=''):
    """(bytes, content type) of an assets file, from the cache or fetched into it from upstream (must be https://);
    None when it can't be had."""
    if not isinstance(upstream, str) or not upstream.startswith('https://'):
        return None
    fetcher = fetcher or (lambda u, d: fetch(u, d, proxy=proxy))
    rel = safe_rel(rel)
    if rel is None:
        return None
    root = Path(root)
    dest = (root / rel).resolve()
    if root.resolve() not in dest.parents:
        return None
    with _lock(rel):
        if not dest.is_file():
            dest.parent.mkdir(parents=True, exist_ok=True)
            if not fetcher(upstream + rel, dest):
                return None
        elif dest.suffix.lower() == '.json' and time.time() - dest.stat().st_mtime > REFRESH_LISTS:
            fetcher(upstream + rel, dest)            # lists may grow: try a fresh copy, keep old one on failure
    try:
        return dest.read_bytes(), TYPES[dest.suffix.lower()]
    except OSError:
        return None


def cached_bytes(root, rel, producer, refresh_json=True):
    """Serve validated bytes from disk cache under root/rel, or call producer() -> bytes and atomically store them."""
    clean = rel.split('?', 1)[0]
    clean = safe_rel(clean)
    if clean is None:
        return producer()
    root = Path(root)
    dest = (root / clean).resolve()
    if root.resolve() not in dest.parents:
        return producer()
    with _lock('six:' + clean):
        if dest.is_file():
            stale = refresh_json and dest.suffix.lower() == '.json' and time.time() - dest.stat().st_mtime > REFRESH_LISTS
            if not stale:
                try:
                    return dest.read_bytes()
                except OSError:
                    pass
            try:
                data = producer()
                _atomic_write(dest, data)
                return data
            except Exception:
                try:
                    return dest.read_bytes()
                except OSError:
                    raise
        data = producer()
        _atomic_write(dest, data)
        return data


def _atomic_write(dest, data):
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        part = dest.with_name(dest.name + '.part')
        part.write_bytes(data)
        os.replace(part, dest)
    except OSError:
        try:
            dest.with_name(dest.name + '.part').unlink(missing_ok=True)
        except OSError:
            pass
