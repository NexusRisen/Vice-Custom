# Vice Custom - Copyright (C) 2026 NexusRisen - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Generate engine/models3ddata.py from GTA VI Explorer's public catalog JSONs (https://six.mics.dev,
by Mic Scripts — used with permission for Vice Custom's on-demand View in 3D).

Usage:
    python tools/gen_models3d_six.py [--from-dir <folder>] [--check]

Without --from-dir, fetches:
    https://six.mics.dev/explorer/data/vehicles.json
    https://six.mics.dev/explorer/data/clothes.json
    https://six.mics.dev/explorer/data/wheels.json
    https://six.mics.dev/explorer/data/tuning.json
    https://six.mics.dev/explorer/data/stock.json

Only allowlisted .glb/.json paths under https://six.mics.dev/explorer/assets/, placement metadata,
and byte sizes are written to engine/models3ddata.py — no model files or textures are bundled in git.
"""
import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import garagedata  # noqa: E402
import garagemods  # noqa: E402
import garmentfamilies  # noqa: E402
import money  # noqa: E402

OUT = ROOT / 'engine' / 'models3ddata.py'
USER_AGENT = 'ViceCustom (+https://github.com/NexusRisen/Vice-Custom)'
VEHICLES_URL = 'https://six.mics.dev/explorer/data/vehicles.json'
CLOTHES_URL = 'https://six.mics.dev/explorer/data/clothes.json'
CHARACTERS_URL = 'https://six.mics.dev/explorer/data/characters.json'
CUSTOMIZER_URL = 'https://six.mics.dev/explorer/assets/customizer/customizer.json'
WHEELS_URL = 'https://six.mics.dev/explorer/data/wheels.json'
TUNING_URL = 'https://six.mics.dev/explorer/data/tuning.json'
STOCK_URL = 'https://six.mics.dev/explorer/data/stock.json'

FILE_RE = re.compile(
    r'^(?:glb/(?:clothing|characters|vehicles|airsea)_[0-9a-z_]{1,140}'
    r'|customizer/(?:lucia|jason)/[0-9a-z_-]{2,140}'
    r'|closet_game/(?:lucia|jason)/[0-9a-f]{8,24}'
    r'|shopbd/closet)'
    r'\.glb(?:\?v=[a-z0-9]{1,8})?$'
)
RIM_RE = re.compile(r'^rim_[0-9a-z_]{1,80}$')
PART_RE = re.compile(r'^[0-9a-z_]{2,140}$')
STOCK_RE = re.compile(r'^(?:vehicles|airsea)_[0-9a-z_]{1,140}$')
RIM_VERSION = '1'
TUNE_VERSION = '1'
STOCK_VERSION = '2'
STEM_RE = re.compile(r'(?:^|_)([a-z0-9]+_[fm][rb]1_\d{3})(?:_|$)')
STEM_TYPE_RE = re.compile(r'^([a-z0-9]+)_([fm])[rb]1_\d{3}$')
MAX_SIZE = 48 << 20

# Lucia & Jason 3D base body, eyes, hair, and modesty meshes hosted on six.mics.dev (used with permission from Mic Scripts)
CHAR_BASE = {
    'lucia': {
        'base': [
            ['customizer/lucia/head.glb', 99168],
            ['customizer/lucia/eyes.glb', 341108],
            ['customizer/lucia/body_hand.glb', 100548],
            ['customizer/lucia/body_feet.glb', 53112],
        ],
        'hair': ['closet_game/lucia/1e4e62e1b228.glb', 5436100],
        'hairColor': '#241812',
        'modesty': {
            'top': ['customizer/lucia/brasports_fr1_010_regular_ws00_full-2c2c2c.glb', 26624],
            'bottom': ['customizer/lucia/undiesbriefs_fr1_000_compression_lw_full-212121.glb', 23552],
        },
    },
    'jason': {
        'base': [
            ['customizer/jason/head.glb', 145448],
            ['customizer/jason/eyes.glb', 344644],
            ['customizer/jason/body_hand.glb', 79156],
            ['customizer/jason/body_feet.glb', 23052],
        ],
        'hair': ['closet_game/jason/a647c1092a43.glb', 3394368],
        'hairColor': '#4e3b2b',
        'beard': ['closet_game/jason/8942c37201ff.glb', 852992],
        'modesty': {
            'bottom': ['customizer/jason/undiesboxers_mr1_002_loose_lw_full-61789a.glb', 53248],
        },
    },
}

# GTA VI 3D garage interiors hosted on six.mics.dev/explorer/assets/garages/ (used with permission from Mic Scripts)
GARAGES = (
    {
        'id': 'race', 'label': 'Race Garage', 'file': 'garages/tw4_racegarage.glb?v=1',
        'lights': 'garages/tw4_racegarage.lights.json?v=1', 'size': 28249000, 'at': [0.99, 0.0, 0.05], 'rot': 3.141593,
    },
    {
        'id': 'euroform', 'label': 'Euroform Showroom', 'file': 'garages/ss25_euroform.glb?v=1',
        'lights': 'garages/ss25_euroform.lights.json?v=1', 'size': 17156540, 'at': [4.8, 0.0, 12.8], 'rot': 0.0,
    },
    {
        'id': 'sky', 'label': 'Sky Garage', 'file': 'garages/bk04_skygarage.glb?v=1',
        'lights': 'garages/bk04_skygarage.lights.json?v=1', 'size': 21716000, 'at': [3.56, 0.0, 13.68], 'rot': 3.141593,
    },
    {
        'id': 'paint', 'label': 'Paint Shop', 'file': 'garages/ky24_paintshop.glb?v=1',
        'lights': 'garages/ky24_paintshop.lights.json?v=1', 'size': 31467000, 'at': [-1.0, 0.0, 5.6], 'rot': 3.141593,
    },
    {
        'id': 'hangar', 'label': 'Mod Hangar', 'file': 'garages/mod2b_hangar.glb?v=1',
        'lights': 'garages/mod2b_hangar.lights.json?v=1', 'size': 39909000, 'at': [0.5, 0.0, 3.0], 'rot': 3.141593,
    },
)


def _fetch_json(url):
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode('utf-8'))


def _clean_file(m):
    g = m.get('glb')
    if not isinstance(g, str) or not g.startswith('assets/'):
        return None
    rel = g[len('assets/'):]
    return rel if FILE_RE.match(rel) else None


def _clean_size(m):
    s = m.get('glbSize')
    return s if isinstance(s, int) and 0 < s <= MAX_SIZE else 0


def build(veh_models, clo_models, wheels_data=None, tuning_data=None, stock_data=None, char_models=None, cust_data=None):
    vehicles = {}
    by_name = {}
    id_to_hex = {}
    for m in veh_models:
        if not isinstance(m, dict):
            continue
        f = _clean_file(m)
        if not f or not f.startswith(('glb/vehicles_', 'glb/airsea_')):
            continue
        s = _clean_size(m)
        try:
            hx = '%08x' % int(m['hashHex'], 16)
        except (KeyError, TypeError, ValueError):
            continue
        vehicles[hx] = [f, s]
        mid = (m.get('id') or '').strip()
        if mid:
            id_to_hex[mid] = hx
        nm = (m.get('name') or '').strip().lower()
        if nm:
            by_name[nm] = [f, s]

    # Also ensure any garagedata.MODELS entry matching by internal name gets mapped under its model hash
    name_to_hex = {}
    for m in veh_models:
        if isinstance(m, dict) and m.get('id') in id_to_hex:
            nm = (m.get('name') or '').strip().lower()
            if nm:
                name_to_hex[nm] = id_to_hex[m['id']]
    extra_hex_alias = {}
    for row in garagedata.MODELS:
        nm, h = (row[0] or '').strip().lower(), row[1]
        hx = '%08x' % h
        if hx not in vehicles and nm and nm in by_name:
            vehicles[hx] = by_name[nm]
            if nm in name_to_hex:
                extra_hex_alias[hx] = name_to_hex[nm]

    # Garment stems across clothes.json, characters.json, and customizer.json (unanchored STEM_RE catches
    # player_story000_*, cs_*_*, s01_*, and customizer pieces). Prefer *_full over *_cull_* and glb/ over customizer/.
    garment_stems = {}
    stem_rank = {}

    def _put_stem(nm, f, sz, base_prio):
        mm = STEM_RE.search(nm)
        if not mm or not f:
            return
        stem = mm.group(1)
        is_full = '_full' in nm
        is_player = nm.startswith(('player_story000_', stem))
        rank = (1 if is_full else 0, base_prio, 1 if is_player else 0)
        if stem not in garment_stems or rank > stem_rank[stem]:
            garment_stems[stem] = [f, sz]
            stem_rank[stem] = rank

    for m in clo_models:
        if isinstance(m, dict):
            _put_stem((m.get('name') or '').strip().lower(), _clean_file(m), _clean_size(m), 3)

    for m in (char_models or ()):
        if isinstance(m, dict):
            _put_stem((m.get('name') or '').strip().lower(), _clean_file(m), _clean_size(m), 2)

    cchars = (cust_data.get('characters') if isinstance(cust_data, dict) else None) or {}
    for ch, cdata in cchars.items():
        if not isinstance(cdata, dict):
            continue
        for sl in (cdata.get('slots') or ()):
            for pc in (sl.get('pieces') or ()):
                if not isinstance(pc, dict):
                    continue
                rf = 'customizer/' + str(pc.get('file') or '').lstrip('/')
                if not FILE_RE.match(rf):
                    continue
                sz = pc.get('bytes') if isinstance(pc.get('bytes'), int) and 0 < pc['bytes'] <= MAX_SIZE else 0
                nm = str(pc.get('drawable') or pc.get('id') or '').strip().lower()
                _put_stem(nm, rf, sz, 1)

    # Exact drawable-hash matches for stemless story families (keys like "L:da1fd6211:..." in garmentfamilies)
    wanted_dhashes = set()
    for fk, row in garmentfamilies.FAMILIES.items():
        if row[1] is None:
            md = re.match(r'^[LJ]:d([0-9a-f]{8})', fk)
            if md:
                wanted_dhashes.add(md.group(1))
    garment_dhashes = {}
    for m in list(clo_models) + list(char_models or ()):
        if not isinstance(m, dict):
            continue
        f = _clean_file(m)
        if not f:
            continue
        sz = _clean_size(m)
        cands = []
        hx = (m.get('hashHex') or '').strip().lower()
        if hx.startswith('0x'):
            cands.append(hx[2:].zfill(8))
        mf = re.search(r'/(?:clothing|characters)_([0-9a-f]{8})_', f)
        if mf:
            cands.append(mf.group(1))
        for dh in cands:
            if dh in wanted_dhashes and dh not in garment_dhashes:
                garment_dhashes[dh] = [f, sz]

    # Best representative stem per (garment_type, gender) for stand-in 3D previews when a specific style index is absent
    garment_type_fallbacks = {}
    for stem in sorted(garment_stems):
        mt = STEM_TYPE_RE.match(stem)
        if not mt:
            continue
        key = f'{mt.group(1)}:{mt.group(2)}'
        rk = stem_rank.get(stem, (0, 0, 0))
        prev = garment_type_fallbacks.get(key)
        if not prev or rk > stem_rank.get(prev, (0, 0, 0)):
            garment_type_fallbacks[key] = stem

    # Wheel hub placement + allowlisted rim GLBs (assets/rims/<rim>.glb?v=1)
    wheels = {}
    rim_names = set()
    wdict = wheels_data if isinstance(wheels_data, dict) else {}
    for fam in wdict.get('fams') or ():
        if isinstance(fam, (list, tuple)) and len(fam) >= 2 and isinstance(fam[1], list):
            for r in fam[1]:
                if isinstance(r, str) and RIM_RE.match(r):
                    rim_names.add(r)
                    if re.search(r'_f_\d', r):
                        rr = r.replace('_f_', '_r_')
                        if RIM_RE.match(rr):
                            rim_names.add(rr)
    for vid, entry in (wdict.get('cars') or {}).items():
        hx = id_to_hex.get(vid)
        if not hx or hx not in vehicles or not isinstance(entry, dict):
            continue
        pts = entry.get('p')
        rim = entry.get('rim', '')
        s = entry.get('s')
        sr = entry.get('sr', s)
        if not (isinstance(pts, list) and pts and isinstance(rim, str) and RIM_RE.match(rim)):
            continue
        if not (isinstance(s, (int, float)) and s > 0 and isinstance(sr, (int, float)) and sr > 0):
            continue
        clean_pts = []
        for p in pts[:12]:
            if isinstance(p, list) and len(p) >= 4 and all(isinstance(v, (int, float)) for v in p[:4]):
                clean_pts.append([round(float(p[0]), 4), round(float(p[1]), 4), round(float(p[2]), 4), 1 if p[3] else 0])
        if not clean_pts:
            continue
        row = {'p': clean_pts, 's': round(float(s), 4), 'sr': round(float(sr), 4), 'rim': rim}
        wx = entry.get('wx')
        tk = entry.get('tk')
        if isinstance(wx, (int, float)) and 0.1 <= wx <= 3.0 and wx != 1:
            row['wx'] = round(float(wx), 4)
        if isinstance(tk, (int, float)) and 1.01 <= tk <= 2.5 and tk != 1.25:
            row['tk'] = round(float(tk), 4)
        wheels[hx] = row
        rim_names.add(rim)
        if re.search(r'_f_\d', rim):
            rr = rim.replace('_f_', '_r_')
            if RIM_RE.match(rr):
                rim_names.add(rr)
    for alias_hx, src_hx in extra_hex_alias.items():
        if src_hx in wheels and alias_hx not in wheels:
            wheels[alias_hx] = wheels[src_hx]

    rims = sorted(f'rims/{r}.glb?v={RIM_VERSION}' for r in rim_names)

    # Exact joaat(rim_name) -> rim_name map for all Vice Custom save-editor rims
    gm_rim_words = set(garagemods.words('|rims:car')) | set(garagemods.words('|rims:bike'))
    rim_hashes = {}
    for r in sorted(rim_names):
        h = money.joaat(r)
        if h in gm_rim_words:
            rim_hashes['%08x' % h] = r

    # Exact part_hash_8hex -> [part_name] or [part_name, [x,y,z,qx,qy,qz,qw]] for all garagemods-matched tuning parts
    gm_all_words = set()
    for slots_map in garagemods.MODS.values():
        for opts, stw, _ in slots_map.values():
            for w in garagemods.words(opts):
                gm_all_words.add(w)
            for w in garagemods.words(stw):
                gm_all_words.add(w)

    tuning_parts = {}
    tdict = tuning_data if isinstance(tuning_data, dict) else {}
    for vid, entry in tdict.items():
        if not isinstance(entry, dict):
            continue
        at_map = entry.get('at') if isinstance(entry.get('at'), dict) else {}
        for sl in entry.get('slots') or ():
            if not isinstance(sl, dict):
                continue
            for p in sl.get('parts') or ():
                if not (isinstance(p, list) and p and isinstance(p[0], str)):
                    continue
                pn = p[0].strip().lower()
                if not PART_RE.match(pn):
                    continue
                stem = re.sub(r'_hi$', '', pn)
                h = money.joaat(stem)
                if h not in gm_all_words:
                    h2 = money.joaat(pn)
                    if h2 in gm_all_words:
                        h = h2
                    else:
                        continue
                hx = '%08x' % h
                if hx in tuning_parts:
                    continue
                a = at_map.get(p[0]) or at_map.get(pn)
                if isinstance(a, list) and len(a) >= 7 and all(isinstance(v, (int, float)) for v in a[:7]):
                    tuning_parts[hx] = [pn, [round(float(v), 4) for v in a[:7]]]
                else:
                    tuning_parts[hx] = [pn]

    # Stock-triangle hiding stems for allowlisted cars (stock/<stem>.json?v=2)
    veh_stems = {
        v[0].split('?', 1)[0].rsplit('/', 1)[-1][:-4]
        for v in vehicles.values()
        if v[0].split('?', 1)[0].endswith('.glb')
    }
    sdict = stock_data if isinstance(stock_data, dict) else {}
    stock_stems = sorted(
        k for k in sdict
        if isinstance(k, str) and STOCK_RE.match(k) and k in veh_stems
    )

    return vehicles, garment_stems, garment_type_fallbacks, garment_dhashes, wheels, rims, rim_hashes, tuning_parts, stock_stems


def render(vehicles, garment_stems, garment_type_fallbacks, garment_dhashes, wheels, rims, rim_hashes, tuning_parts, stock_stems):
    v_items = ',\n    '.join(f'{json.dumps(k)}: {json.dumps(v)}' for k, v in sorted(vehicles.items()))
    g_items = ',\n    '.join(f'{json.dumps(k)}: {json.dumps(v)}' for k, v in sorted(garment_stems.items()))
    gt_items = ',\n    '.join(f'{json.dumps(k)}: {json.dumps(v)}' for k, v in sorted(garment_type_fallbacks.items()))
    gd_items = ',\n    '.join(f'{json.dumps(k)}: {json.dumps(v)}' for k, v in sorted(garment_dhashes.items()))
    w_items = ',\n    '.join(f'{json.dumps(k)}: {json.dumps(v, separators=(",", ":"))}' for k, v in sorted(wheels.items()))
    r_items = ',\n    '.join(json.dumps(r) for r in rims)
    rh_items = ',\n    '.join(f'{json.dumps(k)}: {json.dumps(v)}' for k, v in sorted(rim_hashes.items()))
    tp_items = ',\n    '.join(f'{json.dumps(k)}: {json.dumps(v, separators=(",", ":"))}' for k, v in sorted(tuning_parts.items()))
    st_items = ',\n    '.join(json.dumps(s) for s in stock_stems)
    gar_items = ',\n    '.join(json.dumps(g, separators=(',', ':')) for g in GARAGES)
    cb_items = ',\n    '.join(f'{json.dumps(k)}: {json.dumps(v, separators=(",", ":"))}' for k, v in CHAR_BASE.items())
    return (
        '# Vice Custom - Copyright (C) 2026 NexusRisen - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.\n'
        '"""Allowlisted GTA VI Explorer (https://six.mics.dev, by Mic Scripts — used with permission) 3D model\n'
        'paths, wheel hub placements, tuning parts, garages, character bases, and sizes for on-demand View in 3D.\n'
        'Generated by tools/gen_models3d_six.py.\n\n'
        'VEHICLES: model_hash_8hex -> [path under https://six.mics.dev/explorer/assets/, byte_size]\n'
        'GARMENT_STEMS: garment_stem (e.g. "tshirtcrewneck_mr1_022") -> [path, byte_size]\n'
        'GARMENT_TYPE_FALLBACKS: "<type>:<f|m>" -> best representative stem in GARMENT_STEMS\n'
        'CHAR_BASE: lucia/jason 3D base body, eyes, hair, and modesty GLBs for the Outfit Editor\n'
        'WHEELS: model_hash_8hex -> {"p": [[x,y,z,front], ...], "s": radius, "sr": rear_radius, "rim": rim_name, ...}\n'
        'RIMS: allowlisted rim GLB paths under https://six.mics.dev/explorer/assets/rims/\n'
        'RIM_HASHES: part_hash_8hex -> rim_name (exact joaat match to Vice Custom mod-shop rim options)\n'
        'TUNING_PARTS: part_hash_8hex -> [part_name] or [part_name, [x,y,z,qx,qy,qz,qw]] (tuning/<part>.glb?v=1)\n'
        'STOCK_STEMS: vehicle GLB stems with allowlisted stock-part hiding masks (stock/<stem>.json?v=2)\n'
        'GARAGES: allowlisted 3D GTA VI garage interiors (garages/<f>.glb?v=1 + .lights.json?v=1)\n'
        'Only allowlisted filenames, placement metadata, and byte sizes are stored here; no model files are bundled in git.\n'
        '"""\n\n'
        f'VEHICLES = {{\n    {v_items},\n}}\n\n'
        f'GARMENT_STEMS = {{\n    {g_items},\n}}\n\n'
        f'GARMENT_TYPE_FALLBACKS = {{\n    {gt_items},\n}}\n\n'
        f'GARMENT_DHASHES = {{\n    {gd_items},\n}}\n\n'
        f'CHAR_BASE = {{\n    {cb_items},\n}}\n\n'
        f'WHEELS = {{\n    {w_items},\n}}\n\n'
        f'RIMS = (\n    {r_items},\n)\n\n'
        f'RIM_HASHES = {{\n    {rh_items},\n}}\n\n'
        f'TUNING_PARTS = {{\n    {tp_items},\n}}\n\n'
        f'STOCK_STEMS = (\n    {st_items},\n)\n\n'
        f'GARAGES = (\n    {gar_items},\n)\n'
    )


def main(argv=None):
    ap = argparse.ArgumentParser(description='Generate engine/models3ddata.py from six.mics.dev catalog JSONs.')
    ap.add_argument('--from-dir', help='Read catalog JSONs from a local folder instead of HTTPS')
    ap.add_argument('--check', action='store_true', help='Compare generated output with engine/models3ddata.py and exit 1 if different')
    args = ap.parse_args(argv)

    if args.from_dir:
        d = Path(args.from_dir)
        veh = json.loads((d / 'vehicles.json').read_text('utf-8'))['models']
        clo = json.loads((d / 'clothes.json').read_text('utf-8'))['models']
        chr_m = json.loads((d / 'characters.json').read_text('utf-8'))['models'] if (d / 'characters.json').is_file() else []
        cst = json.loads((d / 'customizer.json').read_text('utf-8')) if (d / 'customizer.json').is_file() else {}
        whl = json.loads((d / 'wheels.json').read_text('utf-8')) if (d / 'wheels.json').is_file() else {}
        tun = json.loads((d / 'tuning.json').read_text('utf-8')) if (d / 'tuning.json').is_file() else {}
        stk = json.loads((d / 'stock.json').read_text('utf-8')) if (d / 'stock.json').is_file() else {}
    else:
        veh = _fetch_json(VEHICLES_URL)['models']
        clo = _fetch_json(CLOTHES_URL)['models']
        chr_m = _fetch_json(CHARACTERS_URL)['models']
        cst = _fetch_json(CUSTOMIZER_URL)
        whl = _fetch_json(WHEELS_URL)
        tun = _fetch_json(TUNING_URL)
        stk = _fetch_json(STOCK_URL)

    vehicles, garment_stems, garment_type_fallbacks, garment_dhashes, wheels, rims, rim_hashes, tuning_parts, stock_stems = build(
        veh, clo, whl, tun, stk, chr_m, cst
    )
    text = render(vehicles, garment_stems, garment_type_fallbacks, garment_dhashes, wheels, rims, rim_hashes, tuning_parts, stock_stems)
    if args.check:
        cur = OUT.read_text('utf-8') if OUT.is_file() else ''
        if cur != text:
            print('engine/models3ddata.py is out of date; re-run tools/gen_models3d_six.py', file=sys.stderr)
            return 1
        print(f'OK: {len(vehicles)} vehicles, {len(garment_stems)} garments ({len(garment_type_fallbacks)} type fallbacks), {len(wheels)} wheels, {len(rims)} rims ({len(rim_hashes)} mapped), {len(tuning_parts)} tuning parts, {len(stock_stems)} stock masks, {len(GARAGES)} garages.')
        return 0

    OUT.write_text(text, 'utf-8')
    print(f'Wrote {OUT} ({len(text):,} bytes): {len(vehicles)} vehicles, {len(garment_stems)} garments ({len(garment_type_fallbacks)} type fallbacks), {len(wheels)} wheels, {len(rims)} rims ({len(rim_hashes)} mapped), {len(tuning_parts)} tuning parts, {len(stock_stems)} stock masks, {len(GARAGES)} garages.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
