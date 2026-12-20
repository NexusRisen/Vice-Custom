# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""3D models (Vice Custom feature module; GET /api/models3d). READ ONLY as far as saves go: nothing here reads or writes
a save, and nothing here fetches anything.

ONE SOURCE: Vice Custom's 3D models, exported from the game's files (the web3d export, manifest format
"save-garage-web3d/1": characters, garments, whole story looks, vehicles), hosted as static files with a manifest.json at
https://vicecustom.net/assets3d/ (DEFAULT_ASSETS). The Wardrobe's 3D outfit editor, View in 3D and the Garage's 3D
editor all read them. The page reads those files itself (CORS *), so the page's Content-Security-Policy (page_csp) lets
it connect to that one origin and no other. Nothing about the player or the save goes with a request.

There is no setting in the page. For testing, config.json "models3d" {"assetsBase": "<URL>/"} points at another copy
(an https:// address, or http:// on this computer, such as tools/serve_assets3d.py), and "" turns 3D off.

check_glb is the rule the page's viewer (ui/viewer3d.js checkGlb) applies to every file before it parses it, kept here
for the tests and tools: a glTF 2.0 binary whose buffers and images are all inside the file (no URI, so nothing else is
loaded from anywhere), with no extension that needs a decoder (Draco, meshopt, Basis), except EXT_meshopt_compression,
which the web3d assets use: the page bundles meshoptimizer's plain-JavaScript reference decoder
(ui/vendor/meshoptimizer, MIT; no WebAssembly, so the CSP needs no 'wasm-unsafe-eval').
"""
import json
import re
import struct
import subprocess
import threading
from urllib.parse import urlsplit

import garmentdata
import garmentfamilies
import models3ddata as D
import npcswapdata
import outfitdata
import updater

FEATURE = 'models3d'
SETTING = 'models3d'                            # its entry in config.json: {"assetsBase": str, "six": bool}
DEFAULT_ASSETS = 'https://vicecustom.net/assets3d/'
SIX_ORIGIN = 'https://six.mics.dev'
SIX_BASE = SIX_ORIGIN + '/explorer/assets/'
FILE = re.compile(
    r'^(?:glb/(?:clothing|characters|vehicles|airsea)_[0-9a-z_]{1,140}'
    r'|rims/rim_[0-9a-z_]{1,80}'
    r'|tuning/[0-9a-z_]{2,140}'
    r'|garages/[0-9a-z_]{2,80}'
    r'|customizer/(?:lucia|jason)/[0-9a-z_-]{2,140}'
    r'|closet_game/(?:lucia|jason)/[0-9a-f]{8,24}'
    r'|shopbd/closet'
    r'|peds/[0-9a-z_-]{2,140}'
    r'|street_peds/[0-9a-f]{8}_[0-9]{1,3})'
    r'\.glb(?:\?v=[a-z0-9_-]{1,12})?$'
)
META_FILE = re.compile(
    r'^(?:garages/[0-9a-z_]{2,80}\.lights|stock/(?:vehicles|airsea)_[0-9a-z_]{1,140})'
    r'\.json(?:\?v=[a-z0-9]{1,8})?$'
)
STEM_RE = re.compile(r'(?:^|_)([a-z0-9]+_[fm][rb]1_\d{3})(?:_|$)')
STEM_TYPE_RE = re.compile(r'^([a-z0-9]+)_([fm])[rb]1_\d{3}$')
_DHASH_KEY_RE = re.compile(r'^[LJ]:d([0-9a-f]{8})')
_GARMENT_TYPE_ALIASES = {
    'basebottomsports': 'basebottomssports',
    'shortshotpants': 'shortscasual',
    'dresstunic': 'dresssun',
    'piercinginvbrowltbar': 'piercinginvearlobesstud',
    'piercinginvbrowrtbar': 'piercinginvearlobesstud',
    'piercinginvbrowlthoop': 'piercinginvearlobeshoop',
    'piercinginvbrowrthoop': 'piercinginvearlobeshoop',
}
_TITLE_TYPE_RULES = (
    (re.compile(r'\bcropped\s+tank\b|\bcrop\s+tank\b'), 'tanktopcropped'),
    (re.compile(r'\btank\b|\bcami\b|\bcamisole\b|\bsinglet\b'), 'tanktopcasual'),
    (re.compile(r'\bcrop\s+top\b'), 'tshirtcrop'),
    (re.compile(r'\bbustier\b'), 'bodicebustier'),
    (re.compile(r'\bracerback\b'), 'basetopssports'),
    (re.compile(r'\bjersey\b|\bmotocross\s+top\b'), 'tshirtsports'),
    (re.compile(r'\bpolice\s+shirt\b'), 'shirtuniform'),
    (re.compile(r'\bhawaiian\s+shirt\b'), 'shirtcasual'),
    (re.compile(r'\bblouse\b'), 'shirtblouse'),
    (re.compile(r'\bsweatshirt\b'), 'sweatshirtcrewneck'),
    (re.compile(r'\btrucker\s+jacket\b'), 'jacketdenim'),
    (re.compile(r'\bzipped\s+jacket\b|\btrack\s+jacket\b|\bswingers\s+jacket\b|\bmanatees\s+jacket\b|\bflamingos\s+jacket\b'), 'jackettrack'),
    (re.compile(r'\bpounders\s+jacket\b|\bbaseball\s+jacket\b'), 'jacketbaseball'),
    (re.compile(r'\bbiker\s+jacket\b'), 'jacketbiker'),
    (re.compile(r'\bblazer\b'), 'jacketblazer'),
    (re.compile(r'\bjacket\b'), 'jacketbomber'),
    (re.compile(r'\bswim\s+shorts\b'), 'shortsswim'),
    (re.compile(r'\bbike\s+shorts\b|\bcycle\s+shorts\b'), 'basebottomssports'),
    (re.compile(r'\btrack\s+shorts\b'), 'shortstrack'),
    (re.compile(r'\bshorts\b'), 'shortscasual'),
    (re.compile(r'\bleggings\b'), 'pantsleggings'),
    (re.compile(r'\bjeans\b'), 'pantsjeans'),
    (re.compile(r'\bcargos?\b|\butility\s+pants\b'), 'pantscargo'),
    (re.compile(r'\bjoggers\b|\bmotocross\s+trousers\b'), 'pantssports'),
    (re.compile(r'\bchelsea\s+boots\b'), 'bootschelsea'),
    (re.compile(r'\bankle\s+boots\b'), 'bootsankle'),
    (re.compile(r'\bboots\b'), 'bootscasual'),
    (re.compile(r'\bstilettos\b|\bheels\b'), 'shoescourts'),
    (re.compile(r'\bslip-?ons\b'), 'shoescanvas'),
    (re.compile(r'\bsneakers\b|\brunners\b|\btennis\s+shoes\b'), 'shoessneakers'),
    (re.compile(r'\bski\s+mask\b'), 'wrapbalaclava'),
    (re.compile(r'\bgoggles\b'), 'gogglessports'),
    (re.compile(r'\baviators\b'), 'shadesaviators'),
    (re.compile(r'\bshades\b'), 'shadeswrap'),
    (re.compile(r'\bcap\b'), 'hatcapcasual'),
    (re.compile(r'\bchoker\b'), 'necklacechoker'),
    (re.compile(r'\bwatch\b|\bargonaut\b'), 'watchcasual'),
    (re.compile(r'\bhoop\s+earrings\b|\bearrings\b'), 'piercinginvearlobeshoop'),
    (re.compile(r'\bwaist\s+bag\b'), 'beltattachmentfannypack'),
    (re.compile(r'\bcape\b'), 'capehero'),
)
_EXTRA_HASH_TYPES = {
    'bdfb6b05': ('capehero', 'm'),
    '83cab552': ('gogglessports', 'f'),
    '9845448e': ('gogglessports', 'm'),
    '18b2f3a2': ('tshirtsports', 'f'),
    '7e7b7381': ('pantssports', 'f'),
    'a1f3e038': ('shirtuniform', 'f'),
    'bb95c020': ('beltattachmentfannypack', 'm'),
}


def _char_base_files():
    out = []
    for ch in D.CHAR_BASE.values():
        for entry in ch.get('base') or ():
            out.append(entry[0])
        for k in ('hair', 'beard'):
            if ch.get(k):
                out.append(ch[k][0])
        for entry in (ch.get('modesty') or {}).values():
            out.append(entry[0])
    return out


SIX_FILES = frozenset(
    [v[0] for v in D.VEHICLES.values()]
    + [v[0] for v in D.GARMENT_STEMS.values()]
    + [v[0] for v in D.GARMENT_DHASHES.values()]
    + _char_base_files()
    + [r[5] for r in npcswapdata.PEDS if r[5]]
    + list(D.RIMS)
    + [f'tuning/{v[0]}.glb?v=1' for v in D.TUNING_PARTS.values()]
    + [g['file'] for g in D.GARAGES]
)
SIX_META_FILES = frozenset(
    [g['lights'] for g in D.GARAGES]
    + [f'stock/{s}.json?v=2' for s in D.STOCK_STEMS]
)
MAX_BYTES = 48 << 20
MAX_META_BYTES = 2 << 20
TIMEOUT = 90
USER_AGENT = 'ViceCustom (+https://github.com/NexusRisen/Vice-Custom)'
_INFLIGHT = threading.BoundedSemaphore(6)
_GARMENT_MAP = None
ASSETS_BASE = re.compile(r'^(?:https://[a-z0-9.-]{1,253}(?::[0-9]{1,5})?|http://(?:127\.0\.0\.1|localhost):[0-9]{2,5})'
                         r'/(?:[A-Za-z0-9._~-]+/){0,8}$')

# extensions a model may use: three.js's GLTFLoader reads these without a decoder
OK_EXTENSIONS = frozenset({
    'EXT_texture_webp', 'KHR_mesh_quantization', 'KHR_texture_transform', 'KHR_materials_emissive_strength',
    'KHR_materials_specular', 'KHR_materials_ior', 'KHR_materials_unlit', 'KHR_materials_clearcoat',
    'KHR_materials_sheen', 'KHR_materials_transmission', 'KHR_materials_volume', 'KHR_materials_iridescence',
    'KHR_materials_anisotropy', 'KHR_materials_dispersion', 'KHR_materials_diffuse_transmission',
    'KHR_materials_variants'})
NEEDS_DECODER = frozenset({'KHR_draco_mesh_compression', 'EXT_meshopt_compression', 'KHR_meshopt_compression',
                           'KHR_texture_basisu', 'EXT_texture_avif'})
DECODED = frozenset({'EXT_meshopt_compression'})   # the one decoder the page bundles


class Bad(ValueError):
    """A model file Vice Custom doesn't show."""


class Refused(Exception):
    """On-demand six.mics.dev fetch refused: models3d_off, models3d_unknown, models3d_offline, models3d_too_large, models3d_bad."""

    def __init__(self, code, detail=''):
        super().__init__(detail or code)
        self.code = code


def settings(cfg):
    """{"assetsBase": the assets address, "six": bool}: DEFAULT_ASSETS unless config.json names another valid one
    ("" turns static assets off); six (GTA VI Explorer on-demand GLB proxy, used with permission from Mic Scripts)
    is True unless config.json sets {"models3d": {"six": false}}."""
    m = cfg.get(SETTING) if isinstance(cfg, dict) else None
    m = m if isinstance(m, dict) else {}
    base = m.get('assetsBase', DEFAULT_ASSETS)
    return {
        'assetsBase': base if isinstance(base, str) and ASSETS_BASE.match(base) else '',
        'six': m.get('six', True) is not False,
    }


def clean_base(value):
    """An assets address as typed: '' (off) or an https:// address (http:// only for this computer, for testing) ending
    in '/', with no query, fragment or user name. ValueError otherwise."""
    if value is None or value == '':
        return ''
    if not isinstance(value, str) or len(value) > 300:
        raise ValueError('assetsBase must be an address')
    v = value.strip()
    if not v.endswith('/'):
        v += '/'
    if not ASSETS_BASE.match(v):
        raise ValueError('assetsBase must be an https:// address ending in a folder, with no query')
    return v


def origin_of(base):
    """'https://host[:port]' of a valid assets address, for the page's Content-Security-Policy; '' when off."""
    if not base or not ASSETS_BASE.match(base):
        return ''
    u = urlsplit(base)
    return '%s://%s' % (u.scheme, u.netloc)


def _type_fallback(gtype, gen):
    """Return [file, size, 1] for the best representative 3D model of a garment type & gender, or None."""
    if not gtype:
        return None
    gt = _GARMENT_TYPE_ALIASES.get(gtype.lower(), gtype.lower())
    opp = 'm' if gen == 'f' else 'f'
    st = D.GARMENT_TYPE_FALLBACKS.get(f'{gt}:{gen}') or D.GARMENT_TYPE_FALLBACKS.get(f'{gt}:{opp}')
    if st and st in D.GARMENT_STEMS:
        hit = D.GARMENT_STEMS[st]
        return [hit[0], hit[1], 1]
    return None


def _title_type(title):
    if not title:
        return None
    s = str(title).lower()
    for rx, gt in _TITLE_TYPE_RULES:
        if rx.search(s):
            return gt
    return None


def six_garment_map():
    """Map 8-hex garment item hashes -> [file under SIX_BASE, byte_size] (exact) or [file, byte_size, 1] (similar stand-in)
    using garmentfamilies, garmentdata, outfitdata, exact drawable hashes, title cross-references, and garment-type fallbacks."""
    global _GARMENT_MAP
    if _GARMENT_MAP is not None:
        return _GARMENT_MAP
    out = {}
    stems = D.GARMENT_STEMS
    dhashes = D.GARMENT_DHASHES

    # Build title-hash & title -> stemmed-family indices for cross-referencing stemless families
    by_thash = {}
    by_title = {}
    for row in garmentfamilies.FAMILIES.values():
        stem_raw = (row[1] or '').lower()
        if not stem_raw:
            continue
        mm = STEM_RE.search(stem_raw)
        stem = mm.group(1) if mm else stem_raw
        gen = 'f' if row[0] == 'lucia' else 'm'
        if row[3] and (row[3], gen) not in by_thash:
            by_thash[(row[3], gen)] = stem
        if row[4]:
            tl = str(row[4]).lower()
            if (tl, gen) not in by_title:
                by_title[(tl, gen)] = stem

    def _put_row(row, hit):
        if not hit:
            return
        for hx in (row[6] or ()):
            h = str(hx).lower()
            if h not in out:
                out[h] = hit

    # Pass 1: exact drawable hash (story/character pieces) and exact stem matches
    for fk, row in garmentfamilies.FAMILIES.items():
        stem_raw = (row[1] or '').lower()
        if stem_raw:
            mm = STEM_RE.search(stem_raw)
            stem = mm.group(1) if mm else stem_raw
            hit = stems.get(stem)
            if hit:
                _put_row(row, hit)
        else:
            md = _DHASH_KEY_RE.match(fk)
            if md and md.group(1) in dhashes:
                _put_row(row, dhashes[md.group(1)])

    for hx, info in garmentdata.FOUND.items():
        h = str(hx).lower()
        if h in out or not isinstance(info, (list, tuple)) or not info:
            continue
        mm = STEM_RE.search(str(info[0]).lower())
        if mm and mm.group(1) in stems:
            out[h] = stems[mm.group(1)]

    for hx, nm in outfitdata.NAMES.items():
        h = str(hx).lower()
        if h in out:
            continue
        mm = STEM_RE.search(str(nm).lower())
        if mm and mm.group(1) in stems:
            out[h] = stems[mm.group(1)]

    # Pass 2: stand-in fallbacks (same-type stem, title-hash cross-ref, explicit type row[2], English title keywords)
    for fk, row in garmentfamilies.FAMILIES.items():
        hxs = [str(hx).lower() for hx in (row[6] or ())]
        if not hxs or all(h in out for h in hxs):
            continue
        gen = 'f' if row[0] == 'lucia' else 'm'
        opp = 'm' if gen == 'f' else 'f'
        hit = None
        stem_raw = (row[1] or '').lower()
        if stem_raw:
            mm = STEM_RE.search(stem_raw)
            stem = mm.group(1) if mm else stem_raw
            mt = STEM_TYPE_RE.match(stem)
            if mt:
                hit = _type_fallback(mt.group(1), mt.group(2))
        if not hit and row[2]:
            hit = _type_fallback(row[2], gen)
        if not hit and row[3] and (row[3], gen) in by_thash:
            ref = by_thash[(row[3], gen)]
            if ref in stems:
                h0 = stems[ref]
                hit = [h0[0], h0[1], 1]
            else:
                mt = STEM_TYPE_RE.match(ref)
                if mt:
                    hit = _type_fallback(mt.group(1), gen)
        if not hit and row[4]:
            tl = str(row[4]).lower()
            ref = by_title.get((tl, gen)) or by_title.get((tl, opp))
            if ref:
                mt = STEM_TYPE_RE.match(ref)
                if (tl, gen) in by_title and ref in stems:
                    h0 = stems[ref]
                    hit = [h0[0], h0[1], 1]
                elif mt:
                    hit = _type_fallback(mt.group(1), gen)
            if not hit:
                hit = _type_fallback(_title_type(row[4]), gen)
        if hit:
            _put_row(row, hit)

    for hx, info in garmentdata.FOUND.items():
        h = str(hx).lower()
        if h in out or not isinstance(info, (list, tuple)) or not info:
            continue
        mm = STEM_RE.search(str(info[0]).lower())
        if mm:
            mt = STEM_TYPE_RE.match(mm.group(1))
            if mt:
                fb = _type_fallback(mt.group(1), mt.group(2))
                if fb:
                    out[h] = fb

    for hx, nm in outfitdata.NAMES.items():
        h = str(hx).lower()
        if h in out:
            continue
        mm = STEM_RE.search(str(nm).lower())
        if mm:
            mt = STEM_TYPE_RE.match(mm.group(1))
            if mt:
                fb = _type_fallback(mt.group(1), mt.group(2))
                if fb:
                    out[h] = fb

    for hx, (gt, gen) in _EXTRA_HASH_TYPES.items():
        if hx not in out:
            fb = _type_fallback(gt, gen)
            if fb:
                out[hx] = fb

    _GARMENT_MAP = out
    return out


def six_url(f):
    """Return the exact HTTPS URL for an allowlisted GTA VI Explorer model file, or raise Refused."""
    if not isinstance(f, str) or f not in SIX_FILES or not FILE.match(f):
        raise Refused('models3d_unknown')
    return SIX_BASE + f


def _curl_get(url, proxy=''):
    """GET one allowlisted file from six.mics.dev via curl (HTTPS only, no redirects, no cookies/Referer)."""
    if not url.startswith(SIX_BASE):
        raise Refused('models3d_unknown')
    cmd = [updater.curl_path(), '-q', '-sS', '-f', '--proto', '=https', '--max-redirs', '0',
           '--connect-timeout', '10', '-m', str(TIMEOUT), '--max-filesize', str(MAX_BYTES),
           '-A', USER_AGENT, '-H', 'Accept: model/gltf-binary, application/octet-stream']
    if proxy:
        cmd += ['-x', proxy]
    cmd.append(url)
    try:
        p = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=TIMEOUT + 15, creationflags=updater.NOWIN)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Refused('models3d_offline', str(e)[:160])
    if p.returncode == 63 or len(p.stdout) > MAX_BYTES:
        raise Refused('models3d_too_large')
    if p.returncode == 22:
        raise Refused('models3d_unknown', p.stderr.decode('utf-8', 'replace')[:160])
    if p.returncode != 0:
        raise Refused('models3d_offline', 'curl exit %d' % p.returncode)
    return p.stdout


def six_file(cfg, f, proxy='', get=None, cache_root=None):
    """Fetch one allowlisted GTA VI Explorer .glb on demand, validate with check_glb, and return bytes.
    When cache_root is set, validated files are stored on disk so repeat views open immediately and work offline."""
    if not settings(cfg)['six']:
        raise Refused('models3d_off')
    url = six_url(f)

    def produce():
        if not _INFLIGHT.acquire(timeout=60):
            raise Refused('models3d_offline', 'busy')
        try:
            data = (get or _curl_get)(url, proxy)
        finally:
            _INFLIGHT.release()
        if len(data) > MAX_BYTES:
            raise Refused('models3d_too_large')
        try:
            check_glb(data, meshopt=f.startswith(('rims/', 'tuning/', 'garages/', 'customizer/', 'closet_game/', 'shopbd/', 'peds/', 'street_peds/')))
        except Bad as e:
            raise Refused('models3d_bad', str(e)) from None
        return data

    if cache_root is not None:
        import assetcache
        return assetcache.cached_bytes(cache_root / 'six', f, produce, refresh_json=False)
    return produce()


def six_meta_url(f):
    """Return the exact HTTPS URL for an allowlisted GTA VI Explorer JSON metadata file (lights/stock)."""
    if not isinstance(f, str) or f not in SIX_META_FILES or not META_FILE.match(f):
        raise Refused('models3d_unknown')
    return SIX_BASE + f


def six_meta(cfg, f, proxy='', get=None, cache_root=None):
    """Fetch one allowlisted GTA VI Explorer JSON metadata file on demand, validate JSON, and return bytes.
    When cache_root is set, validated metadata is cached on disk and refreshed weekly."""
    if not settings(cfg)['six']:
        raise Refused('models3d_off')
    url = six_meta_url(f)

    def produce():
        if not _INFLIGHT.acquire(timeout=60):
            raise Refused('models3d_offline', 'busy')
        try:
            data = (get or _curl_get)(url, proxy)
        finally:
            _INFLIGHT.release()
        if len(data) > MAX_META_BYTES:
            raise Refused('models3d_too_large')
        try:
            parsed = json.loads(data.decode('utf-8'))
        except (UnicodeDecodeError, ValueError):
            raise Refused('models3d_bad', 'invalid json') from None
        if not isinstance(parsed, dict):
            raise Refused('models3d_bad', 'expected json object')
        return data

    if cache_root is not None:
        import assetcache
        return assetcache.cached_bytes(cache_root / 'six', f, produce, refresh_json=True)
    return produce()


LOCAL_BASE = re.compile(r'^http://[A-Za-z0-9.-]{1,253}(?::[0-9]{2,5})?/assets3d-local/$')


def index(cfg, local_base=None):
    """GET /api/models3d: Vice Custom static 3D assets base + allowlisted GTA VI Explorer (six.mics.dev) models."""
    s = settings(cfg)
    assets = {'base': s['assetsBase'], 'default': DEFAULT_ASSETS}
    if local_base and s['assetsBase'].startswith('https://') and LOCAL_BASE.match(local_base):
        assets['base'] = local_base
        assets['cache'] = True
    return {
        'feature': FEATURE,
        'assets': assets,
        'six': {
            'on': s['six'],
            'origin': SIX_ORIGIN,
            'vehicles': D.VEHICLES if s['six'] else {},
            'wheels': D.WHEELS if s['six'] else {},
            'rims': D.RIM_HASHES if s['six'] else {},
            'parts': D.TUNING_PARTS if s['six'] else {},
            'stock': list(D.STOCK_STEMS) if s['six'] else [],
            'garages': list(D.GARAGES) if s['six'] else [],
            'chars': D.CHAR_BASE if s['six'] else {},
            'garments': six_garment_map() if s['six'] else {},
            'peds': {r[0]: [r[5], r[7]] for r in npcswapdata.PEDS if r[5]} if s['six'] else {},
        },
        'source': 'Vice Custom 3D assets (vicecustom.net) and GTA VI Explorer (six.mics.dev by Mic Scripts, used with permission)',
    }


def check_glb(data, meshopt=True):
    """Whether bytes are a self-contained glTF 2.0 binary the page may show (meshopt: a web3d assets file, whose
    EXT_meshopt_compression the page decodes); Bad if not."""
    def bad(why):
        raise Bad(why)
    if len(data) < 28 or data[:4] != b'glTF':
        bad('not a glTF binary')
    version, length = struct.unpack_from('<II', data, 4)
    if version != 2 or length != len(data):
        bad('glTF version or length')
    clen, ctype = struct.unpack_from('<II', data, 12)
    if ctype != 0x4E4F534A or 20 + clen > len(data):
        bad('no JSON chunk')
    try:
        j = json.loads(data[20:20 + clen].decode('utf-8'))
    except (UnicodeDecodeError, ValueError):
        bad('JSON chunk')
    if not isinstance(j, dict) or not str((j.get('asset') or {}).get('version', '')).startswith('2.'):
        bad('asset version')
    ok = DECODED if meshopt else frozenset()
    used = set(j.get('extensionsUsed') or []) | set(j.get('extensionsRequired') or [])
    if (used & NEEDS_DECODER) - ok:
        bad('needs a decoder: %s' % ', '.join(sorted((used & NEEDS_DECODER) - ok)))
    if set(j.get('extensionsRequired') or []) - OK_EXTENSIONS - ok:
        bad('required extension')
    for kind in ('buffers', 'images'):
        for x in j.get(kind) or []:
            if not isinstance(x, dict) or 'uri' in x:
                bad('%s with a URI' % kind)
    for x in j.get('images') or []:
        if 'bufferView' not in x:
            bad('image outside the file')
    return True


IMPORTMAP = re.compile(rb'<script type="importmap">(.*?)</script>', re.S)


def page_csp(html, cfg):
    """The page's one Content-Security-Policy (app.py sends it with every .html; the 3D views and the Teleport tab's map
    all live under it). Scripts: the page's own files, three.js under ui/vendor/three and the meshopt decoder, and the
    page's import map by its hash; no other inline script, no eval, no WebAssembly. Connections: this server and blob:
    (the viewer reads a model's own pictures as blobs), plus the Vice Custom assets origin while 3D is on. Styles allow
    inline style attributes (the page sets a few); pictures may be data: or blob: URLs, or the assets origin's (the 3D
    editor's garment pictures). No workers, plugins, frames or other base."""
    import base64
    import hashlib
    hashes = ["'sha256-%s'" % base64.b64encode(hashlib.sha256(m.group(1)).digest()).decode()
              for m in IMPORTMAP.finditer(html)]
    connect, img = ["'self'", 'blob:'], ["'self'", 'data:', 'blob:', 'https://vicecustom.net', 'https://six.mics.dev']
    o = origin_of(settings(cfg)['assetsBase'])
    if o:
        connect.append(o)
        if o not in img:
            img.append(o)                       # the catalogue's garment pictures, hosted with the models
    return '; '.join([
        "default-src 'self'", 'script-src ' + ' '.join(["'self'"] + hashes),
        "style-src 'self' 'unsafe-inline'", 'img-src ' + ' '.join(img), "font-src 'self'",
        'connect-src ' + ' '.join(connect), "media-src 'self'", "worker-src 'none'", "object-src 'none'", "base-uri 'none'",
        "form-action 'self'", "frame-ancestors 'none'"])
