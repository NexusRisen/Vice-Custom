# Vice Custom - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
# Built on Save Garage by NotHGM (https://github.com/NotHGM/save-garage) and
# LeonidaLabsSE wardrobe data/assets by Boyley1996 (https://github.com/Boyley1996/LeonidaLabsSE).
"""Vice Custom Clothing & Looks catalog facade (Phase 2).

Read-only catalog & live-wearing inspector backed by:
  - engine/npcclothes.py + engine/npcclothes.json (NPC clothes in every colour state)
  - engine/npcoutfits.py (NPC outfit kits & bare-slot helpers)
  - engine/llnude.py (bare-body kit hashes so stripping clothes never removes skin/head/eyes)
  - engine/vcwardrobe_data/*.json (NPC tattoos, eyes, hair colours, skin tones, body skins)
  - https://vicecustom.net/assets/wardrobe (hosted 3D meshes, previews, eye textures & makeup sets)

All endpoints are strictly isolated under /api/wardrobe/vc-* so existing Vice Custom
Wardrobe, NPC Swap, and Outfit Editor flows remain untouched.
"""
import functools
import json
import os

import llnude
import npcclothes

CDN_BASE = 'https://vicecustom.net/assets/wardrobe'
_DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'vcwardrobe_data')

_JSON_FILES = {
    'npcTattoos': 'vcse-npctattoos.json',
    'eyes': 'lleyes.json',
    'eyeHeads': 'lleyeheads.json',
    'hairColours': 'llhaircolours.json',
    'skinTones': 'lltones.json',
    'bodySkins': 'll-bodyskins.json',
    'handsFeet': 'll-handsfeet.json',
    'toneAges': 'll-tone-ages.json',
    'skinCats': 'llskincats.json',
    'skinNames': 'llskinnames.json',
}


@functools.lru_cache(maxsize=None)
def _load_json(filename):
    path = os.path.join(_DATA_DIR, filename)
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return None


def _count_of(val):
    if isinstance(val, list):
        return len(val)
    if isinstance(val, dict):
        return len(val)
    return 0


@functools.lru_cache(maxsize=1)
def catalog_summary():
    """Lightweight summary + CDN endpoints for the UI."""
    sections = {}
    for key, fname in _JSON_FILES.items():
        data = _load_json(fname)
        sections[key] = {'available': data is not None, 'count': _count_of(data)}
    return {
        'cdn': CDN_BASE,
        'manifestUrl': CDN_BASE + '/manifest.json',
        'npcClothes': npcclothes.counts(),
        'nudeKits': len(llnude.KITS),
        'sections': sections,
        'credit': 'Built on Save Garage by NotHGM and LeonidaLabsSE assets by Boyley1996 (GPL v3)',
    }


def section_data(name):
    """Return one full static wardrobe JSON section by key (e.g. 'npcTattoos', 'eyes', 'hairColours', 'skinTones')."""
    fname = _JSON_FILES.get(name)
    if not fname:
        return None
    return _load_json(fname)


def clothes(body=None, slot=None, q=None, offset=0, limit=200):
    """Searchable NPC clothes catalog with all colour states."""
    entries = npcclothes.all_entries()
    if body in ('female', 'male', 'both'):
        entries = [e for e in entries if e.get('body') in (body, 'both')]
    if slot and slot in npcclothes.SLOTS:
        entries = [e for e in entries if e.get('slot') == slot]
    if q:
        words = [w for w in str(q).lower().strip().split() if w]
        if words:
            def _match(e):
                hay = f"{e.get('name') or ''} {e.get('hash') or ''} {e.get('state') or ''} {e.get('slot') or ''} {e.get('source') or ''}".lower()
                return all(w in hay for w in words)
            entries = [e for e in entries if _match(e)]
    total = len(entries)
    start = max(0, int(offset or 0))
    end = start + max(1, min(500, int(limit or 200)))
    return {
        'total': total,
        'offset': start,
        'slots': list(npcclothes.SLOTS),
        'entries': entries[start:end],
    }


def wearing(save_bytes):
    """Inspect what Lucia and Jason are currently wearing in the save, classifying bare-body kits via llnude.KITS."""
    import charlooks
    import garmentnames
    import outfiteditor
    import tattoos

    out = {'cdn': CDN_BASE, 'characters': {}}
    cl = charlooks.read(save_bytes)
    try:
        oe = outfiteditor.read(save_bytes)
        oe_by_who = {c.get('key'): c for c in (oe.get('characters') or []) if isinstance(c, dict)}
    except Exception:
        oe_by_who = {}
    tats = tattoos.read(save_bytes)
    ta_chars = tats.get('characters') or {}
    if isinstance(ta_chars, list):
        tat_by_who = {c.get('key'): c for c in ta_chars if isinstance(c, dict)}
    else:
        tat_by_who = ta_chars
    gn_map = getattr(garmentnames, 'NAMES', None) or getattr(garmentnames, 'GARMENT_NAMES', {})

    def _collect(entries, dest, seen):
        for entry in (entries or []):
            if isinstance(entry, (list, tuple)) and entry:
                h = str(entry[0]).lower()
                st = str(entry[1]).lower() if len(entry) > 1 else npcclothes.BASE_STATE
            elif isinstance(entry, dict):
                h = str(entry.get('id') or entry.get('hash') or '').lower()
                st = str(entry.get('state') or npcclothes.BASE_STATE).lower()
            elif isinstance(entry, str) and entry:
                h = entry.lower()
                st = npcclothes.BASE_STATE
            else:
                continue
            if not h or (h, st) in seen:
                continue
            seen.add((h, st))
            dest.append((h, st))

    for who in ('lucia', 'jason'):
        c = (cl.get('characters') or {}).get(who) or {}
        own = c.get('own') or {}
        recs = own.get('records') or {}
        # Prefer the active worn record + body record (deduped by hash+state), plus outfiteditor current kits/lookPieces (covers NPC swaps like Mandy)
        active_rec = (own.get('worn') or {}).get('active')
        ordered_keys = []
        if active_rec and active_rec in recs:
            ordered_keys.append(active_rec)
        for rk in recs:
            if rk not in ordered_keys:
                ordered_keys.append(rk)
        kits_raw = []
        seen = set()
        for rk in ordered_keys:
            _collect(recs.get(rk), kits_raw, seen)
        oe_cur = (oe_by_who.get(who) or {}).get('current') or {}
        _collect(oe_cur.get('kits'), kits_raw, seen)
        _collect(oe_cur.get('lookPieces'), kits_raw, seen)

        worn, body_kits = [], []
        for h, st in kits_raw:
            is_body = h in llnude.KITS
            npc_hit = npcclothes.lookup(h, st) or (npcclothes.lookup(h)[:1] or [None])[0]
            gn = gn_map.get(h)
            name = (gn[0] if isinstance(gn, (list, tuple)) and gn else gn) or (npc_hit.get('name') if npc_hit else None)
            item = {'hash': h, 'state': st, 'name': name, 'slot': npc_hit.get('slot') if npc_hit else None, 'bodyKit': is_body}
            if is_body:
                body_kits.append(item)
            else:
                worn.append(item)
        tc = tat_by_who.get(who) or {}
        tat_list = tc.get('tattoos') or tc.get('owned') or tc.get('items') or []
        out['characters'][who] = {
            'now': c.get('now') or 'own',
            'worn': worn,
            'bodyKits': body_kits,
            'tattoos': [t for t in tat_list if isinstance(t, dict) and (t.get('owned') or t.get('applied') or t.get('on'))],
        }
    return out
