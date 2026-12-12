# Vice Custom - Copyright (C) 2026 NexusRisen - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Generate ui/art/explorer_thumbs.js from GTA VI Explorer's public catalog JSONs
(https://six.mics.dev, by Mic Scripts — used with permission).

Preserves existing rim and vehicle thumbnail maps while rebuilding garment `stems`,
`types` fallbacks, and stemless `kits` from clothes.json, characters.json, and
customizer.json so ~98.7% of Vice Custom's wardrobe & accessory catalogue renders
with crisp WebP thumbnails.

Usage:
    python tools/gen_explorer_thumbs.py [--check]
"""
import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import garmentdata  # noqa: E402
import garmentfamilies  # noqa: E402
import garments  # noqa: E402
import models3d  # noqa: E402
import outfitdata  # noqa: E402

OUT = ROOT / 'ui' / 'art' / 'explorer_thumbs.js'
USER_AGENT = 'ViceCustom (+https://github.com/NexusRisen/Vice-Custom)'
CLOTHES_URL = 'https://six.mics.dev/explorer/data/clothes.json'
CHARACTERS_URL = 'https://six.mics.dev/explorer/data/characters.json'
CUSTOMIZER_URL = 'https://six.mics.dev/explorer/assets/customizer/customizer.json'

STEM_RE = re.compile(r'(?:^|_)([a-z0-9]+_[fm][rb]1_\d{3})(?:_|$)')
STEM_TYPE_RE = re.compile(r'^([a-z0-9]+)_([fm])[rb]1_\d{3}$')
DHASH_KEY_RE = re.compile(r'^[LJ]:d([0-9a-f]{8})')

PRE_ENC = (
    ('assets/thumbs_hq/', 'H:'),
    ('assets/thumbs/', 'T:'),
    ('assets/thumbs_all/', 'A:'),
    ('assets/customizer/', 'C:'),
)


def _fetch_json(url):
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode('utf-8'))


def _encode_thumb(path):
    if not isinstance(path, str) or not path:
        return ''
    p = path.lstrip('/')
    for prefix, code in PRE_ENC:
        if p.startswith(prefix):
            return code + p[len(prefix):]
    return p


def _load_existing_rims_vehicles():
    text = OUT.read_text('utf-8')
    m = re.search(r'const DATA = (\{.*?\});', text, re.S)
    if not m:
        raise RuntimeError(f'Could not parse existing DATA from {OUT}')
    old = json.loads(m.group(1))
    return old.get('rims', {}), old.get('vehicles', {}), old.get('kits', {})


def build(clo_models, char_models, cust_data):
    rims, vehicles, old_kits = _load_existing_rims_vehicles()

    stems = {}
    stem_rank = {}
    by_glb = {}
    by_dhash = {}

    def _put_stem(nm, enc, base_prio):
        mm = STEM_RE.search(nm)
        if not mm or not enc:
            return
        st = mm.group(1)
        is_full = '_full' in nm
        is_hq = enc.startswith('H:')
        is_player = nm.startswith(('player_story000_', st))
        rank = (1 if is_full else 0, 1 if is_hq else 0, base_prio, 1 if is_player else 0)
        if st not in stems or rank > stem_rank[st]:
            stems[st] = enc
            stem_rank[st] = rank

    for base_prio, models in ((3, clo_models), (2, char_models)):
        for m in models or ():
            if not isinstance(m, dict):
                continue
            enc = _encode_thumb(m.get('thumb') or '')
            if not enc:
                continue
            nm = (m.get('name') or '').strip().lower()
            glb = (m.get('glb') or '')
            if glb.startswith('assets/'):
                rel = glb[len('assets/'):]
                by_glb.setdefault(rel, enc)
            hx = (m.get('hashHex') or '').strip().lower()
            if hx.startswith('0x'):
                by_dhash.setdefault(hx[2:].zfill(8), enc)
            md = re.search(r'/(?:clothing|characters)_([0-9a-f]{8})_', glb)
            if md:
                by_dhash.setdefault(md.group(1), enc)
            _put_stem(nm, enc, base_prio)

    cchars = (cust_data.get('characters') if isinstance(cust_data, dict) else None) or {}
    for ch, cdata in cchars.items():
        if not isinstance(cdata, dict):
            continue
        for sl in (cdata.get('slots') or ()):
            for pc in (sl.get('pieces') or ()):
                if not isinstance(pc, dict):
                    continue
                th = str(pc.get('thumb') or '').lstrip('/')
                if not th:
                    continue
                enc = 'C:' + th
                rf = 'customizer/' + str(pc.get('file') or '').lstrip('/')
                by_glb.setdefault(rf, enc)
                nm = str(pc.get('drawable') or pc.get('id') or '').strip().lower()
                _put_stem(nm, enc, 1)

    # Best representative thumbnail per "<type>:<f|m>"
    types = {}
    type_rank = {}
    for st in sorted(stems):
        mt = STEM_TYPE_RE.match(st)
        if not mt:
            continue
        key = f'{mt.group(1)}:{mt.group(2)}'
        rk = stem_rank.get(st, (0, 0, 0, 0))
        if key not in types or rk > type_rank[key]:
            types[key] = stems[st]
            type_rank[key] = rk

    # Per-item kit overrides ONLY where famKey stem + type lookup wouldn't already resolve the item cleanly
    # (exact d<8hex> story items, stemless families like "247 Big Chug Tank", and items absent from garmentfamilies).
    kits = {}
    # Seed curated kits from previous file (e.g. demon nails, story kits) when still valid
    for hx, enc in old_kits.items():
        kits[str(hx).lower()] = enc

    # Exact drawable-hash story items override any generic stand-in
    fam_by_id = {}
    for fk, row in garmentfamilies.FAMILIES.items():
        md = DHASH_KEY_RE.match(fk) if row[1] is None else None
        for hx in (row[6] or ()):
            h = str(hx).lower()
            fam_by_id[h] = (fk, row)
            if md and md.group(1) in by_dhash:
                kits[h] = by_dhash[md.group(1)]

    # For every item mapped by models3d.six_garment_map(), ensure VCExplorerArt.garment(id, famKey, who) resolves!
    gmap = models3d.six_garment_map()
    for hx, entry in gmap.items():
        h = str(hx).lower()
        if h in kits:
            continue
        # Check if famKey already resolves via DATA.stems or DATA.types
        fk_row = fam_by_id.get(h)
        fam_ok = False
        if fk_row and fk_row[1][1]:
            st_raw = fk_row[1][1].lower()
            mm = STEM_RE.search(st_raw)
            st = mm.group(1) if mm else st_raw
            if st in stems:
                fam_ok = True
            else:
                mt = STEM_TYPE_RE.match(st)
                if mt:
                    gt = models3d._GARMENT_TYPE_ALIASES.get(mt.group(1), mt.group(1))
                    opp = 'm' if mt.group(2) == 'f' else 'f'
                    if f'{gt}:{mt.group(2)}' in types or f'{gt}:{opp}' in types:
                        fam_ok = True
        if fam_ok:
            continue
        # Resolve thumbnail from the mapped GLB file or its stem/type
        glb_rel = entry[0]
        enc = by_glb.get(glb_rel)
        if not enc:
            mm = STEM_RE.search(glb_rel.lower())
            if mm and mm.group(1) in stems:
                enc = stems[mm.group(1)]
            elif mm:
                mt = STEM_TYPE_RE.match(mm.group(1))
                if mt:
                    opp = 'm' if mt.group(2) == 'f' else 'f'
                    enc = types.get(f'{mt.group(1)}:{mt.group(2)}') or types.get(f'{mt.group(1)}:{opp}')
        if enc:
            kits[h] = enc

    # Also ensure any garmentdata.FOUND / outfitdata.NAMES stemless entry with a stem gets covered
    for src_map in (garmentdata.FOUND, outfitdata.NAMES):
        for hx, val in src_map.items():
            h = str(hx).lower()
            if h in kits or h in fam_by_id and fam_by_id[h][1][1]:
                continue
            raw = val[0] if isinstance(val, (list, tuple)) and val else val
            mm = STEM_RE.search(str(raw).lower())
            if mm and mm.group(1) in stems:
                kits[h] = stems[mm.group(1)]

    return {
        'base': 'https://six.mics.dev/explorer/',
        'rims': rims,
        'stems': dict(sorted(stems.items())),
        'types': dict(sorted(types.items())),
        'kits': dict(sorted(kits.items())),
        'vehicles': vehicles,
    }


def render(data):
    payload = json.dumps(data, separators=(',', ':'), ensure_ascii=True)
    return (
        '// Vice Custom - GTA VI Explorer (six.mics.dev by Mic Scripts) Visual Thumbnail Fallback Index\n'
        '// Generated by tools/gen_explorer_thumbs.py.\n'
        '// Provides WebP preview renders for Mod Shop rims, 2,100+ garment stems (+ type & stemless fallbacks),\n'
        '// and vehicles when local/3D thumbnails are unavailable. Images load lazily with graceful offline fallback.\n'
        'window.VCExplorerArt = (() => {\n'
        f'  const DATA = {payload};\n'
        '  const PRE = {H: "assets/thumbs_hq/", T: "assets/thumbs/", A: "assets/thumbs_all/", C: "assets/customizer/"};\n'
        '  const ALIAS = {basebottomsports: "basebottomssports", shortshotpants: "shortscasual", dresstunic: "dresssun",\n'
        '    piercinginvbrowltbar: "piercinginvearlobesstud", piercinginvbrowrtbar: "piercinginvearlobesstud",\n'
        '    piercinginvbrowlthoop: "piercinginvearlobeshoop", piercinginvbrowrthoop: "piercinginvearlobeshoop"};\n'
        '  const STEM_RE = /(?:^|_)([a-z0-9]+_[fm][rb]1_\\d{3})(?:_|$)/;\n'
        '  const TYPE_RE = /^([a-z0-9]+)_([fm])[rb]1_\\d{3}$/;\n'
        '  const expand = v => {\n'
        '    if (!v) return "";\n'
        '    const p = v.length > 2 && v[1] === ":" && PRE[v[0]] ? PRE[v[0]] + v.slice(2) : v;\n'
        '    return DATA.base + p;\n'
        '  };\n'
        '  return {\n'
        '    source: "https://six.mics.dev",\n'
        '    rim: hash => {\n'
        '      const r = DATA.rims[String(hash || "").toLowerCase()];\n'
        '      return r ? DATA.base + "assets/wheels/thumbs/" + r + ".webp" : "";\n'
        '    },\n'
        '    rimName: hash => DATA.rims[String(hash || "").toLowerCase()] || "",\n'
        '    garment: (id, famKey, who) => {\n'
        '      const k = String(id || "").toLowerCase();\n'
        '      if (DATA.kits[k]) return expand(DATA.kits[k]);\n'
        '      if (famKey) {\n'
        '        const parts = String(famKey).split(":");\n'
        '        const raw = (parts[1] || parts[0] || "").toLowerCase();\n'
        '        const m = STEM_RE.exec(raw);\n'
        '        const st = m ? m[1] : raw;\n'
        '        if (DATA.stems[st]) return expand(DATA.stems[st]);\n'
        '        const tm = TYPE_RE.exec(st);\n'
        '        if (tm) {\n'
        '          const gt = ALIAS[tm[1]] || tm[1], g = tm[2], opp = g === "f" ? "m" : "f";\n'
        '          const hit = DATA.types[gt + ":" + g] || DATA.types[gt + ":" + opp];\n'
        '          if (hit) return expand(hit);\n'
        '        } else if (raw) {\n'
        '          const gt = ALIAS[raw] || raw, g = who === "jason" ? "m" : "f", opp = g === "f" ? "m" : "f";\n'
        '          const hit = DATA.types[gt + ":" + g] || DATA.types[gt + ":" + opp];\n'
        '          if (hit) return expand(hit);\n'
        '        }\n'
        '      }\n'
        '      return "";\n'
        '    },\n'
        '    vehicle: model => expand(DATA.vehicles[String(model || "").toLowerCase()] || ""),\n'
        '    counts: {rims: Object.keys(DATA.rims).length, stems: Object.keys(DATA.stems).length, types: Object.keys(DATA.types).length, kits: Object.keys(DATA.kits).length, vehicles: Object.keys(DATA.vehicles).length},\n'
        '  };\n'
        '})();\n'
    )


def main(argv=None):
    ap = argparse.ArgumentParser(description='Generate ui/art/explorer_thumbs.js from six.mics.dev catalog JSONs.')
    ap.add_argument('--check', action='store_true', help='Compare generated output with ui/art/explorer_thumbs.js')
    args = ap.parse_args(argv)

    clo = _fetch_json(CLOTHES_URL).get('models') or []
    chr_m = _fetch_json(CHARACTERS_URL).get('models') or []
    cst = _fetch_json(CUSTOMIZER_URL)
    data = build(clo, chr_m, cst)
    text = render(data)

    if args.check:
        cur = OUT.read_text('utf-8') if OUT.is_file() else ''
        if cur != text:
            print('ui/art/explorer_thumbs.js is out of date; re-run tools/gen_explorer_thumbs.py', file=sys.stderr)
            return 1
        print(f'OK: {len(data["stems"])} stems, {len(data["types"])} types, {len(data["kits"])} kits, {len(data["rims"])} rims, {len(data["vehicles"])} vehicles.')
        return 0

    OUT.write_text(text, 'utf-8')
    print(f'Wrote {OUT} ({len(text):,} bytes): {len(data["stems"])} stems, {len(data["types"])} types, {len(data["kits"])} kits, {len(data["rims"])} rims, {len(data["vehicles"])} vehicles.')

    # Audit coverage across garments.build()
    b = garments.build()
    fam_by_id = {}
    for fk, row in garmentfamilies.FAMILIES.items():
        for hx in (row[6] or ()):
            fam_by_id[str(hx).lower()] = fk
    hits = 0
    for it in b['garments']:
        hx = str(it['id']).lower()
        fk = fam_by_id.get(hx, '')
        found = hx in data['kits']
        if not found and fk:
            parts = fk.split(':')
            raw = (parts[1] if len(parts) > 1 else parts[0]).lower()
            m = STEM_RE.search(raw)
            st = m.group(1) if m else raw
            if st in data['stems']:
                found = True
            else:
                tm = STEM_TYPE_RE.match(st)
                if tm:
                    gt = models3d._GARMENT_TYPE_ALIASES.get(tm.group(1), tm.group(1))
                    opp = 'm' if tm.group(2) == 'f' else 'f'
                    found = (f'{gt}:{tm.group(2)}' in data['types']) or (f'{gt}:{opp}' in data['types'])
        if found:
            hits += 1
    total = len(b['garments'])
    print(f'Wardrobe thumbnail coverage: {hits}/{total} ({hits*100/total:.2f}%)')
    print(f'247 Big Chug Tank (edb94a31): {data["kits"].get("edb94a31")}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
