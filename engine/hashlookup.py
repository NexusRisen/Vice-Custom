# Vice Custom - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Offline Hash & Dictionary Lookup (works before loading any save):
Search or translate any 0x hash, joaat name, item, garment, vehicle, weapon, NPC piece, or vehicle gun
across Vice Custom's built-in databases."""
import re

import carguns
import featurelib as fl
import garage
import garmentnames
import hashnames
import itemnames
import npcpiecedata
import outfitdata

HEX8 = re.compile(r'^(?:0x)?([0-9a-fA-F]{8})$')


def _index():
    """Build a unified searchable dictionary once per process."""
    rows = []
    seen = set()

    def add(hx, name, category, extra=''):
        hx = hx.lower()
        key = (hx, category)
        if key in seen or not name:
            return
        seen.add(key)
        rows.append({
            'hash': '0x' + hx,
            'hex': hx,
            'name': str(name),
            'category': category,
            'extra': str(extra) if extra else '',
            '_q': f'{hx} 0x{hx} {name} {category} {extra}'.lower(),
        })

    for k, v in getattr(itemnames, 'ITEM_LABELS', {}).items():
        add(f'{k & 0xffffffff:08x}', v, 'Item')
    for k, v in getattr(itemnames, 'VEHICLE_MODELS', {}).items():
        add(f'{k & 0xffffffff:08x}', v, 'Vehicle')
    for h, info in getattr(garmentnames, 'GARMENTS', getattr(garmentnames, 'NAMES', {})).items():
        lbl = info[0] if isinstance(info, (list, tuple)) else info
        add(str(h), lbl, 'Garment')
    for h, nm in getattr(outfitdata, 'NAMES', {}).items():
        add(str(h), nm, 'Outfit Piece')
    for h, info in getattr(npcpiecedata, 'PIECES', {}).items():
        if isinstance(info, (list, tuple)) and info:
            add(str(h), info[0], 'NPC Piece', info[1] if len(info) > 1 else '')
    for mh, info in garage.MODELS.items():
        add(f'{mh & 0xffffffff:08x}', info.get('label') or info.get('name') or '', 'Vehicle', info.get('class') or '')
    for g in carguns.catalog():
        add(g['word'], g['label'], 'Vehicle Gun', f"{g['donor']} · {g['kind']}")
    return rows


_CACHE = None


def _rows():
    global _CACHE
    if _CACHE is None:
        _CACHE = _index()
    return _CACHE


def search(query, category='all', limit=80):
    """Search by 0x hash, joaat string, or keyword (works with no save loaded)."""
    q = (query or '').strip()
    cat = (category or 'all').strip().lower()
    limit = max(1, min(int(limit or 80), 250))
    rows = _rows()

    out = []
    computed = None
    if q:
        m = HEX8.match(q)
        if m:
            hx = m.group(1).lower()
            hi = int(hx, 16)
            # Direct hashnames lookup first
            hn = hashnames.lookup(hi)
            if isinstance(hn, dict) and hn.get('text'):
                out.append({
                    'hash': '0x' + hx,
                    'hex': hx,
                    'name': hn['text'],
                    'category': hn.get('kind') or 'Hash DB',
                    'extra': 'exact match',
                })
            for r in rows:
                if r['hex'] == hx and (cat == 'all' or r['category'].lower() == cat):
                    if not any(x['hex'] == r['hex'] and x['category'] == r['category'] for x in out):
                        out.append({k: r[k] for k in ('hash', 'hex', 'name', 'category', 'extra')})
        else:
            # Also compute joaat hash of the typed string!
            jh = fl.joaat(q)
            computed = {'input': q, 'hash': f'0x{jh:08x}'}
            ql = q.lower()
            tokens = [t for t in ql.split() if t]
            for r in rows:
                if cat != 'all' and r['category'].lower() != cat:
                    continue
                if all(t in r['_q'] for t in tokens):
                    out.append({k: r[k] for k in ('hash', 'hex', 'name', 'category', 'extra')})
                    if len(out) >= limit:
                        break
    else:
        for r in rows:
            if cat != 'all' and r['category'].lower() != cat:
                continue
            out.append({k: r[k] for k in ('hash', 'hex', 'name', 'category', 'extra')})
            if len(out) >= limit:
                break

    return {
        'query': q,
        'category': category,
        'totalIndexed': len(rows),
        'computedJoaat': computed,
        'results': out[:limit],
    }
