# Vice Custom - Studio Streaming & Render Cache Engine (GNU GPL v3; see LICENSE).
"""Streams Vice Custom Studio scenes (Mod Shop Garages & Boutique Stores) from
https://vicecustom.net/studio/ with transparent local disk caching and automatic fallback
to local repo studio scenes during offline use or pre-deployment local previews.

Also provides a strict, allowlisted same-origin disk-cached proxy for transparent RGBA
vehicle/turntable/clothing renders (six.mics.dev/img/renders/) and vehicle stats metadata
so HTML5 Canvas Studio stages can composite custom paint, underglow, license plates, and
boutique outfit boards and export crisp WebP Showcase snapshots with zero CORS canvas taint.
"""
import json
import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_STUDIO = 'https://vicecustom.net/studio/'
SIX_RENDERS = 'https://six.mics.dev/img/renders/'
SIX_VEHICLES_JSON = 'https://six.mics.dev/data/vehicles.json'
NOWIN = 0x08000000 if os.name == 'nt' else 0
USER_AGENT = 'ViceCustom-Studio/1.1 (+https://vicecustom.net)'

STUDIO_BASE_RE = re.compile(
    r'^(?:https://[a-z0-9.-]{1,253}(?::[0-9]{1,5})?|http://(?:127\.0\.0\.1|localhost):[0-9]{2,5})'
    r'/(?:[A-Za-z0-9._~-]+/){0,8}$'
)
SCENE_REL_RE = re.compile(r'^scenes/(?:thumbs/)?[a-z0-9_-]{2,64}\.(?:webp|png|jpg)$')
RENDER_REL_RE = re.compile(r'^(?:vehicles|clothes)/[A-Za-z0-9._-]{1,180}\.webp$')

MANIFEST_TTL = 6 * 3600       # re-check vicecustom.net/studio/manifest.json every 6h
VEHICLE_META_TTL = 24 * 3600  # re-check vehicle stats & spin map every 24h
MAX_SCENE_BYTES = 4 << 20
MAX_RENDER_BYTES = 8 << 20
MAX_JSON_BYTES = 6 << 20

ROOT = Path(__file__).resolve().parent.parent
LOCAL_STUDIO_DIR = ROOT / 'website' / 'studio'

BUILTIN_MANIFEST = {
    'format': 'vice-custom-studio/1',
    'version': 2,
    'baseUrl': DEFAULT_STUDIO,
    'garages': [
        {
            'id': 'garage_vice_neon',
            'name': 'Vice Neon Mod Shop',
            'tagline': 'Midnight Miami custom bay with neon softbox lighting',
            'file': 'scenes/garage_vice_neon.webp',
            'thumb': 'scenes/thumbs/garage_vice_neon.webp',
            'default': True,
            'lighting': {
                'theme': 'dark', 'accent': '#ff2f92', 'accent2': '#00e5ff',
                'floorY': 0.94, 'carScale': 0.88, 'shadowAlpha': 0.84,
                'reflectionAlpha': 0.0, 'ambientTint': 'rgba(18, 12, 34, 0.14)',
            },
        },
    ],
    'boutiques': [
        {
            'id': 'boutique_luxury',
            'name': 'Vice Luxury Boutique',
            'tagline': 'Ocean Drive travertine & champagne-gold designer house',
            'file': 'scenes/boutique_luxury.webp',
            'thumb': 'scenes/thumbs/boutique_luxury.webp',
            'default': True,
            'lighting': {
                'theme': 'warm', 'accent': '#e8c488', 'accent2': '#ff87b2',
                'floorY': 0.80, 'shadowAlpha': 0.45,
                'ambientTint': 'rgba(255, 236, 206, 0.08)',
            },
        },
    ],
}


def studio_base(cfg=None):
    if isinstance(cfg, dict):
        st = cfg.get('studio')
        if isinstance(st, dict):
            b = st.get('base')
            if isinstance(b, str) and STUDIO_BASE_RE.match(b):
                return b
    return DEFAULT_STUDIO


def _http_get(url, max_bytes=MAX_SCENE_BYTES, timeout=15, proxy=''):
    """Fetch raw bytes using system curl (for clean TLS on Windows/macOS/Linux) with urllib fallback."""
    curl = shutil.which('curl.exe' if os.name == 'nt' else 'curl')
    if curl:
        cmd = [
            curl, '-sSLf', '--max-time', str(int(timeout)),
            '--max-filesize', str(int(max_bytes)),
            '-A', USER_AGENT,
        ]
        if proxy:
            cmd += ['-x', str(proxy)]
        cmd.append(url)
        try:
            proc = subprocess.run(cmd, capture_output=True, timeout=timeout + 5, creationflags=NOWIN)
            if proc.returncode == 0 and proc.stdout and len(proc.stdout) <= max_bytes:
                return proc.stdout
            return None
        except (subprocess.TimeoutExpired, OSError):
            pass

    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read(max_bytes + 1)
            return data if len(data) <= max_bytes else None
    except Exception:
        return None


def _read_fresh(path, ttl):
    try:
        st = path.stat()
        if st.st_size > 0 and (ttl <= 0 or (time.time() - st.st_mtime) < ttl):
            return path.read_bytes()
    except OSError:
        pass
    return None


def _write_atomic(path, data):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + '.tmp')
        tmp.write_bytes(data)
        tmp.replace(path)
    except OSError:
        pass


def _decorate_manifest(raw, source, base):
    """Ensure every scene entry carries safe local /api/studio/scene/... URLs."""
    ver = int(raw.get('version') or 1)
    qs = f'?v={ver}' if ver > 1 else ''

    def clean_list(items):
        out = []
        for it in (items or []):
            if not isinstance(it, dict):
                continue
            sid = str(it.get('id') or '').strip()
            rel = str(it.get('file') or '').split('?', 1)[0].strip().lstrip('/')
            th = str(it.get('thumb') or '').split('?', 1)[0].strip().lstrip('/')
            if not sid or not SCENE_REL_RE.fullmatch(rel):
                continue
            th_rel = th if SCENE_REL_RE.fullmatch(th) else rel
            entry = {
                'id': sid,
                'name': str(it.get('name') or sid)[:64],
                'tagline': str(it.get('tagline') or '')[:140],
                'file': rel,
                'thumb': th_rel,
                'url': '/api/studio/scene/' + rel + qs,
                'thumbUrl': '/api/studio/scene/' + th_rel + qs,
                'default': bool(it.get('default')),
                'lighting': it.get('lighting') if isinstance(it.get('lighting'), dict) else {},
            }
            out.append(entry)
        return out

    return {
        'ok': True,
        'format': 'vice-custom-studio/1',
        'version': ver,
        'source': source,
        'baseUrl': base,
        'garages': clean_list(raw.get('garages')),
        'boutiques': clean_list(raw.get('boutiques')),
    }


def _valid_manifest_dict(obj):
    return (
        isinstance(obj, dict)
        and obj.get('format') == 'vice-custom-studio/1'
        and isinstance(obj.get('garages'), list)
        and isinstance(obj.get('boutiques'), list)
        and (len(obj['garages']) > 0 or len(obj['boutiques']) > 0)
    )


def manifest(cfg, cache_root=None, proxy='', force=False):
    """Return Vice Custom Studio manifest: remote vicecustom.net/studio -> disk cache -> local website/studio -> builtin."""
    base = studio_base(cfg)
    cache_file = (Path(cache_root) / 'manifest.json') if cache_root else None

    # 1. Fresh disk cache of remote manifest
    if cache_file and not force:
        cached_raw = _read_fresh(cache_file, MANIFEST_TTL)
        if cached_raw:
            try:
                obj = json.loads(cached_raw.decode('utf-8'))
                if _valid_manifest_dict(obj):
                    return _decorate_manifest(obj, 'cached', base)
            except Exception:
                pass

    # 2. Try streaming remote vicecustom.net/studio/manifest.json
    remote_raw = _http_get(base + 'manifest.json', max_bytes=256 * 1024, timeout=8, proxy=proxy)
    if remote_raw:
        try:
            obj = json.loads(remote_raw.decode('utf-8'))
            if _valid_manifest_dict(obj):
                if cache_file:
                    _write_atomic(cache_file, remote_raw)
                return _decorate_manifest(obj, 'remote', base)
        except Exception:
            pass

    # 3. Seamless local website/studio/ fallback (pre-release dev & offline)
    local_mf = LOCAL_STUDIO_DIR / 'manifest.json'
    if local_mf.is_file():
        try:
            obj = json.loads(local_mf.read_text(encoding='utf-8'))
            if _valid_manifest_dict(obj):
                return _decorate_manifest(obj, 'local', base)
        except Exception:
            pass

    # 4. Stale disk cache if offline
    if cache_file and cache_file.is_file():
        try:
            obj = json.loads(cache_file.read_text(encoding='utf-8'))
            if _valid_manifest_dict(obj):
                return _decorate_manifest(obj, 'cached-offline', base)
        except Exception:
            pass

    return _decorate_manifest(BUILTIN_MANIFEST, 'builtin', base)


def scene_bytes(cfg, rel_path, cache_root=None, proxy='', version=None):
    """Return (bytes, content_type) for an allowlisted studio scene file, or (None, None)."""
    rel = str(rel_path or '').split('?', 1)[0].strip().lstrip('/')
    if not SCENE_REL_RE.fullmatch(rel):
        return None, None
    ctype = 'image/webp' if rel.endswith('.webp') else ('image/png' if rel.endswith('.png') else 'image/jpeg')

    try:
        ver = int(version) if version not in (None, '') else 1
    except (TypeError, ValueError):
        ver = 1
    if ver < 1 or ver > 9999:
        ver = 1

    cache_file = (Path(cache_root) / (f'v{ver}' if ver > 1 else '') / rel) if cache_root else None
    if cache_file and cache_file.is_file() and cache_file.stat().st_size > 0:
        try:
            return cache_file.read_bytes(), ctype
        except OSError:
            pass

    # Try streaming from vicecustom.net/studio/
    base = studio_base(cfg)
    remote_url = base + rel + (f'?v={ver}' if ver > 1 else '')
    remote = _http_get(remote_url, max_bytes=MAX_SCENE_BYTES, timeout=12, proxy=proxy)
    if remote and len(remote) > 128:
        if cache_file:
            _write_atomic(cache_file, remote)
        return remote, ctype

    # Seamless fallback to local website/studio/scenes/
    local_file = (LOCAL_STUDIO_DIR / rel).resolve()
    try:
        if local_file.is_relative_to(LOCAL_STUDIO_DIR.resolve()) and local_file.is_file():
            return local_file.read_bytes(), ctype
    except OSError:
        pass

    return None, None


def render_image_bytes(rel_path, cache_root=None, proxy=''):
    """Same-origin disk-cached proxy for six.mics.dev/img/renders/<vehicles|clothes>/*.webp.
    Prevents HTML5 Canvas CORS taint when compositing custom paint/underglow/outfit snapshots."""
    rel = str(rel_path or '').strip().lstrip('/')
    if not RENDER_REL_RE.fullmatch(rel):
        return None, None
    cache_file = (Path(cache_root) / 'renders' / rel) if cache_root else None
    if cache_file and cache_file.is_file() and cache_file.stat().st_size > 64:
        try:
            return cache_file.read_bytes(), 'image/webp'
        except OSError:
            pass

    data = _http_get(SIX_RENDERS + rel, max_bytes=MAX_RENDER_BYTES, timeout=18, proxy=proxy)
    if data and len(data) > 64 and data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        if cache_file:
            _write_atomic(cache_file, data)
        return data, 'image/webp'
    return None, None


def vehicle_catalog(cache_root=None, proxy=''):
    """Compact cached vehicle render + 360-spin + GTA VI performance stats index keyed by model name & 8-hex hash."""
    cache_file = (Path(cache_root) / 'vehicles_meta.json') if cache_root else None
    if cache_file:
        cached_raw = _read_fresh(cache_file, VEHICLE_META_TTL)
        if cached_raw:
            try:
                obj = json.loads(cached_raw.decode('utf-8'))
                if isinstance(obj, dict) and isinstance(obj.get('byHash'), dict):
                    return obj
            except Exception:
                pass

    raw = _http_get(SIX_VEHICLES_JSON, max_bytes=MAX_JSON_BYTES, timeout=18, proxy=proxy)
    if raw:
        try:
            doc = json.loads(raw.decode('utf-8'))
            models = doc.get('models') if isinstance(doc, dict) else []
            by_name = {}
            by_hash = {}
            for m in models:
                if not isinstance(m, dict):
                    continue
                nm = str(m.get('name') or '').strip().lower()
                hx = str(m.get('hashHex') or '').strip().lower().removeprefix('0x')
                img = str(m.get('img') or '').strip()
                if not nm and not hx:
                    continue
                st = m.get('stats') if isinstance(m.get('stats'), dict) else {}
                rec = {
                    'name': nm,
                    'displayName': str(m.get('displayName') or nm),
                    'sub': str(m.get('sub') or ''),
                    'img': img,
                    'spin': bool(m.get('spin')) and bool(img),
                    'desc': str(m.get('description') or '')[:220],
                    'stats': {
                        k: st[k] for k in ('speed', 'accel', 'brakes', 'handling', 'overall', 'quarterTime', 'latG')
                        if k in st and isinstance(st[k], (int, float))
                    },
                }
                if nm:
                    by_name[nm] = rec
                if len(hx) == 8:
                    by_hash[hx] = rec
            out = {'ok': True, 'count': len(by_name), 'spinCount': sum(1 for r in by_name.values() if r['spin']), 'byName': by_name, 'byHash': by_hash}
            if cache_file:
                _write_atomic(cache_file, json.dumps(out, separators=(',', ':')).encode('utf-8'))
            return out
        except Exception:
            pass

    if cache_file and cache_file.is_file():
        try:
            return json.loads(cache_file.read_text(encoding='utf-8'))
        except Exception:
            pass

    return {'ok': False, 'count': 0, 'spinCount': 0, 'byName': {}, 'byHash': {}}
