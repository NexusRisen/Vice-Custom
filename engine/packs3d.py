# Vice Custom - 3D & Studio Add-On Packs Streaming + Local Pack Engine (GNU GPL v3; see LICENSE).
"""Streams official Vice Custom Add-On Packs (Police lightbars, pushbars, spotlights,
ALPR antennas, lighting presets, character studio pedestals & lighting rigs) from
https://vicecustom.net/assets3d/packs/ with transparent disk caching, automatic fallback
to local website/assets3d/packs/, and optional user-dropped local custom packs in
<DATA>/custom-packs/.

Security:
  - Every served .glb file (remote, fallback, or user-dropped custom pack) is strictly
    validated by models3d.check_glb() before bytes are ever handed to the UI.
  - Strict allowlisted relative path regex blocks path traversal and non-GLB/JSON files.
"""
import json
import os
import re
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

import models3d

DEFAULT_PACKS_BASE = 'https://vicecustom.net/assets3d/packs/'
NOWIN = 0x08000000 if os.name == 'nt' else 0
USER_AGENT = 'ViceCustom-Packs/1.1 (+https://vicecustom.net)'

PACKS_BASE_RE = re.compile(
    r'^(?:https://[a-z0-9.-]{1,253}(?::[0-9]{1,5})?|http://(?:127\.0\.0\.1|localhost):[0-9]{2,5})'
    r'/(?:[A-Za-z0-9._~-]+/){0,8}$'
)
PACK_FILE_RE = re.compile(r'^glb/[a-z0-9_-]{2,80}\.glb$')
CUSTOM_FILE_RE = re.compile(r'^custom/[a-z0-9_-]{2,80}\.glb$')

MANIFEST_TTL = 6 * 3600
MAX_GLB_BYTES = 16 << 20
MAX_MANIFEST_BYTES = 512 * 1024

ROOT = Path(__file__).resolve().parent.parent
LOCAL_PACKS_DIR = ROOT / 'website' / 'assets3d' / 'packs'

BUILTIN_MANIFEST = {
    'format': 'vice-custom-packs/1',
    'version': 2,
    'baseUrl': DEFAULT_PACKS_BASE,
    'packs': [
        {
            'id': 'police_emergency',
            'name': 'Police & Emergency Pack',
            'category': 'vehicle',
            'tagline': 'LED roof lightbars, PIT pushbars, spotlights, antennas & wig-wag strobes',
            'supports': ['3d', 'studio2d'],
            'autoDetect': ['police', 'pol', 'sheriff', 'trooper', 'interceptor', 'cruiser', 'fbi', 'fib', 'riot', 'ambulance', 'firetruk', 'lifeguard', 'pranger'],
            'items': [
                {'id': 'valor_vbar', 'slot': 'lightbar', 'name': 'Valor V-Bar LED', 'file': 'glb/police_lightbar_valor.glb', 'anchor': 'roof'},
                {'id': 'slim_led', 'slot': 'lightbar', 'name': 'Slim Legacy LED', 'file': 'glb/police_lightbar_slim.glb', 'anchor': 'roof'},
                {'id': 'classic_beacon', 'slot': 'lightbar', 'name': 'Classic Vice Aero', 'file': 'glb/police_lightbar_classic.glb', 'anchor': 'roof'},
                {'id': 'visor_undercover', 'slot': 'lightbar', 'name': 'Undercover Visor & Grille', 'file': '', 'anchor': 'visor'},
                {'id': 'pushbar', 'slot': 'front_guard', 'name': 'PIT Pushbar + Grille LEDs', 'file': 'glb/police_pushbar.glb', 'anchor': 'front_bumper'},
                {'id': 'spotlights', 'slot': 'pillars', 'name': 'A-Pillar Spotlights', 'file': 'glb/police_spotlight.glb', 'anchor': 'a_pillar'},
                {'id': 'antennas', 'slot': 'roof_rear', 'name': 'Comms Antennas & ALPR', 'file': 'glb/police_antennas.glb', 'anchor': 'roof_rear'},
            ],
        },
        {
            'id': 'vehicle_lighting',
            'name': 'Vehicle Lighting & VFX Pack',
            'category': 'vehicle',
            'tagline': 'Xenon/Neon headlights, 3D & 2D neon underglow, and exhaust flame previews',
            'supports': ['3d', 'studio2d'],
        },
        {
            'id': 'character_studio',
            'name': 'Character & Boutique Studio Pack',
            'category': 'character',
            'tagline': 'Illuminated 3D pedestal, boutique lighting rigs & streamed backdrops',
            'supports': ['3d', 'studio2d'],
            'items': [
                {'id': 'studio_pedestal', 'slot': 'floor', 'name': 'Neon Turntable Pedestal', 'file': 'glb/studio_pedestal.glb', 'anchor': 'floor'},
            ],
        },
    ],
}


def packs_base(cfg=None):
    if isinstance(cfg, dict):
        for key in ('assets3d', 'studio'):
            sub = cfg.get(key)
            if isinstance(sub, dict):
                b = sub.get('packsBase')
                if isinstance(b, str) and PACKS_BASE_RE.match(b):
                    return b
    return DEFAULT_PACKS_BASE


def _http_get(url, max_bytes=MAX_GLB_BYTES, timeout=15, proxy=''):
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


def _valid_manifest(obj):
    return (
        isinstance(obj, dict)
        and obj.get('format') == 'vice-custom-packs/1'
        and isinstance(obj.get('packs'), list)
        and len(obj['packs']) > 0
    )


def _scan_custom_packs(custom_dir):
    """Discover optional user-dropped .glb add-on props inside <DATA>/custom-packs/."""
    out = []
    if not custom_dir:
        return out
    cdir = Path(custom_dir)
    if not cdir.is_dir():
        return out
    meta_map = {}
    meta_file = cdir / 'pack.json'
    if meta_file.is_file():
        try:
            raw_m = json.loads(meta_file.read_text(encoding='utf-8'))
            if isinstance(raw_m, dict) and isinstance(raw_m.get('items'), list):
                for it in raw_m['items']:
                    if isinstance(it, dict) and isinstance(it.get('file'), str):
                        meta_map[it['file'].lower()] = it
        except Exception:
            pass

    for p in sorted(cdir.glob('*.glb')):
        slug = re.sub(r'[^a-z0-9_-]+', '_', p.stem.lower()).strip('_')
        if not slug or len(slug) < 2 or len(slug) > 80:
            continue
        if p.name.lower() != f'{slug}.glb':
            continue
        try:
            sz = p.stat().st_size
            if sz < 28 or sz > MAX_GLB_BYTES:
                continue
        except OSError:
            continue
        m = meta_map.get(p.name.lower()) or {}
        anchor = str(m.get('anchor') or 'roof')
        if anchor not in ('roof', 'front_bumper', 'rear_bumper', 'roof_rear', 'floor', 'a_pillar'):
            anchor = 'roof'
        category = str(m.get('category') or 'vehicle')
        if category not in ('vehicle', 'character'):
            category = 'vehicle'
        rel = f'custom/{slug}.glb'
        out.append({
            'id': f'custom_{slug}',
            'name': str(m.get('name') or slug.replace('_', ' ').title())[:60],
            'category': category,
            'anchor': anchor,
            'file': rel,
            'url': '/api/assets3d/packs/file/' + rel,
            'bytes': sz,
            'scale': float(m.get('scale') or 1.0),
        })
    return out


def _decorate_manifest(raw, source, base, custom_dir=None):
    ver = int(raw.get('version') or 1)
    qs = f'?v={ver}' if ver > 1 else ''
    clean_packs = []
    for pk in (raw.get('packs') or []):
        if not isinstance(pk, dict):
            continue
        pid = str(pk.get('id') or '').strip()
        if not pid:
            continue
        entry = {
            'id': pid[:48],
            'name': str(pk.get('name') or pid)[:72],
            'category': str(pk.get('category') or 'vehicle')[:24],
            'tagline': str(pk.get('tagline') or '')[:160],
            'supports': [s for s in (pk.get('supports') or ['3d', 'studio2d']) if s in ('3d', 'studio2d')],
        }
        if isinstance(pk.get('autoDetect'), list):
            entry['autoDetect'] = [str(x)[:32].lower() for x in pk['autoDetect'][:40]]
        if isinstance(pk.get('patterns'), list):
            entry['patterns'] = pk['patterns'][:12]
        if isinstance(pk.get('headlights'), list):
            entry['headlights'] = pk['headlights'][:12]
        if isinstance(pk.get('flames'), list):
            entry['flames'] = pk['flames'][:12]
        if isinstance(pk.get('rigs'), list):
            entry['rigs'] = pk['rigs'][:12]
        if isinstance(pk.get('items'), list):
            items = []
            for it in pk['items']:
                if not isinstance(it, dict):
                    continue
                iid = str(it.get('id') or '').strip()
                rel = str(it.get('file') or '').split('?', 1)[0].strip().lstrip('/')
                if not iid:
                    continue
                valid_file = rel if (rel and PACK_FILE_RE.fullmatch(rel)) else ''
                items.append({
                    'id': iid[:48],
                    'slot': str(it.get('slot') or 'prop')[:32],
                    'name': str(it.get('name') or iid)[:64],
                    'anchor': str(it.get('anchor') or 'roof')[:32],
                    'file': valid_file,
                    'url': ('/api/assets3d/packs/file/' + valid_file + qs) if valid_file else '',
                    'bytes': int(it.get('bytes') or 0),
                })
            entry['items'] = items
        clean_packs.append(entry)

    return {
        'ok': True,
        'format': 'vice-custom-packs/1',
        'version': ver,
        'source': source,
        'baseUrl': base,
        'packs': clean_packs,
        'customItems': _scan_custom_packs(custom_dir),
    }


def manifest(cfg, cache_root=None, custom_dir=None, proxy='', force=False):
    """Return Vice Custom Add-On Packs manifest: remote vicecustom.net/assets3d/packs -> cache -> local -> builtin."""
    base = packs_base(cfg)
    cache_file = (Path(cache_root) / 'manifest.json') if cache_root else None

    if cache_file and not force:
        cached_raw = _read_fresh(cache_file, MANIFEST_TTL)
        if cached_raw:
            try:
                obj = json.loads(cached_raw.decode('utf-8'))
                if _valid_manifest(obj):
                    return _decorate_manifest(obj, 'cached', base, custom_dir=custom_dir)
            except Exception:
                pass

    remote_raw = _http_get(base + 'manifest.json?v=2', max_bytes=MAX_MANIFEST_BYTES, timeout=8, proxy=proxy)
    if remote_raw:
        try:
            obj = json.loads(remote_raw.decode('utf-8'))
            if _valid_manifest(obj):
                if cache_file:
                    _write_atomic(cache_file, remote_raw)
                return _decorate_manifest(obj, 'remote', base, custom_dir=custom_dir)
        except Exception:
            pass

    local_mf = LOCAL_PACKS_DIR / 'manifest.json'
    if local_mf.is_file():
        try:
            obj = json.loads(local_mf.read_text(encoding='utf-8'))
            if _valid_manifest(obj):
                return _decorate_manifest(obj, 'local', base, custom_dir=custom_dir)
        except Exception:
            pass

    if cache_file and cache_file.is_file():
        try:
            obj = json.loads(cache_file.read_text(encoding='utf-8'))
            if _valid_manifest(obj):
                return _decorate_manifest(obj, 'cached-offline', base, custom_dir=custom_dir)
        except Exception:
            pass

    return _decorate_manifest(BUILTIN_MANIFEST, 'builtin', base, custom_dir=custom_dir)


def _is_valid_glb(data):
    try:
        return bool(models3d.check_glb(data))
    except Exception:
        return False


def pack_file_bytes(cfg, rel_path, cache_root=None, custom_dir=None, proxy='', version=None):
    """Return (bytes, 'model/gltf-binary') for an allowlisted & check_glb-verified pack asset, or (None, None)."""
    rel = str(rel_path or '').split('?', 1)[0].strip().lstrip('/')

    # 1. Optional user-dropped local custom pack GLB (<DATA>/custom-packs/<slug>.glb)
    if CUSTOM_FILE_RE.fullmatch(rel):
        if not custom_dir:
            return None, None
        fname = rel[len('custom/'):]
        target = (Path(custom_dir) / fname).resolve()
        try:
            if not target.is_relative_to(Path(custom_dir).resolve()) or not target.is_file():
                return None, None
            raw = target.read_bytes()
        except OSError:
            return None, None
        if len(raw) > MAX_GLB_BYTES:
            return None, None
        return (raw, 'model/gltf-binary') if _is_valid_glb(raw) else (None, None)

    # 2. Official Vice Custom Add-On Pack GLB (glb/<name>.glb)
    if not PACK_FILE_RE.fullmatch(rel):
        return None, None

    try:
        ver = int(version) if version not in (None, '') else 2
    except (TypeError, ValueError):
        ver = 2
    if ver < 1 or ver > 9999:
        ver = 2

    cache_file = (Path(cache_root) / (f'v{ver}' if ver > 1 else '') / rel) if cache_root else None
    if cache_file and cache_file.is_file() and cache_file.stat().st_size > 28:
        try:
            raw = cache_file.read_bytes()
            if _is_valid_glb(raw):
                return raw, 'model/gltf-binary'
        except OSError:
            pass

    base = packs_base(cfg)
    remote_url = base + rel + (f'?v={ver}' if ver > 1 else '')
    remote = _http_get(remote_url, max_bytes=MAX_GLB_BYTES, timeout=15, proxy=proxy)
    if remote and len(remote) > 28 and _is_valid_glb(remote):
        if cache_file:
            _write_atomic(cache_file, remote)
        return remote, 'model/gltf-binary'

    local_file = (LOCAL_PACKS_DIR / rel).resolve()
    try:
        if local_file.is_relative_to(LOCAL_PACKS_DIR.resolve()) and local_file.is_file():
            raw = local_file.read_bytes()
            if _is_valid_glb(raw):
                return raw, 'model/gltf-binary'
    except OSError:
        pass

    return None, None
