"""Jason's Poncho & Backpacks quick selector (experimental).

Lets a player attach Jason's Poncho (Hood Down / Hood Up) and/or any Backpack / Bag Straps kit
directly to Jason's currently worn outfit, to ANY existing Saved Outfit (keeping every piece
already on that outfit), or to both — while automatically injecting the genuine render-cache
entries ($0xcabbe057) from charlooks.ALL_CACHE / ponchobagdata.ENTRIES.
"""
import json

import charlooks as L
import featurelib as fl
import outfiteditor
import player as P

FEATURE = 'ponchobag'
WHO = 'jason'
BASE = '44e21c90'
PONCHO_KIT = 'bb7ef593'
PONCHO_STATES = {
    'hood_down': '9ed83011',
    'hood_up': 'a03cdd16',
    'base': BASE,
}
PONCHO_BY_STATE = {v: k for k, v in PONCHO_STATES.items()}

BACKPACKS = [
    {'id': '7fc9b400', 'label': 'Backpack (Saved Pack)', 'group': 'Saved & Story', 'state': BASE},
    {'id': 'b8574b4c', 'label': 'Bag Straps (Saved Pack)', 'group': 'Saved & Story', 'state': BASE},
    {'id': 'd28a15ab', 'label': 'Air Tank Backpack (Default)', 'group': 'Air Tank', 'state': BASE},
    {'id': '4dae84cd', 'label': 'Air Tank Backpack (Black)', 'group': 'Air Tank', 'state': BASE},
    {'id': '846ee34e', 'label': 'Air Tank Backpack (Green)', 'group': 'Air Tank', 'state': BASE},
    {'id': '0d04898d', 'label': 'Air Tank Backpack (Model 2)', 'group': 'Air Tank', 'state': BASE},
    {'id': '23a7d962', 'label': 'Hidden Backpack 1', 'group': 'Hidden Backpacks', 'state': BASE},
    {'id': '3202c3e8', 'label': 'Hidden Backpack 2', 'group': 'Hidden Backpacks', 'state': BASE},
    {'id': '3f06a5af', 'label': 'Hidden Backpack 3', 'group': 'Hidden Backpacks', 'state': BASE},
    {'id': '5463bb35', 'label': 'Hidden Backpack 4', 'group': 'Hidden Backpacks', 'state': BASE},
    {'id': '54e36b26', 'label': 'Hidden Backpack 5', 'group': 'Hidden Backpacks', 'state': BASE},
    {'id': 'a31df94a', 'label': 'Hidden Backpack 6', 'group': 'Hidden Backpacks', 'state': BASE},
    {'id': '7bfefc6d', 'label': 'Bag Straps 1', 'group': 'Bag Straps', 'state': BASE},
    {'id': 'bb535be5', 'label': 'Bag Straps 2', 'group': 'Bag Straps', 'state': BASE},
]
BACKPACK_IDS = frozenset(x['id'] for x in BACKPACKS)
BACKPACK_BY_ID = {x['id']: x for x in BACKPACKS}


def _find_poncho(kits):
    for k, s in kits:
        if k == PONCHO_KIT:
            return PONCHO_BY_STATE.get(s, 'hood_down')
    return None


def _find_backpack(kits):
    for k, _ in kits:
        if k in BACKPACK_IDS:
            return k
    return None


def read(b):
    """Inspect Jason's worn poncho/backpack and list all Saved Outfits that can receive them."""
    s = fl.Save(b)
    worn_poncho = None
    worn_bp = None
    on = False
    try:
        st = L.worn_state(s.text(L.LOOKS), WHO)
        if st.get('kits') and st['kits'][1] is not None and st.get('cache') and st['cache'][1]:
            on = True
            worn_poncho = _find_poncho(st['kits'][1])
            worn_bp = _find_backpack(st['kits'][1])
    except Exception:
        pass

    slots = []
    try:
        oe = outfiteditor.read(b)
        j = next((c for c in oe.get('characters', []) if c.get('key') == WHO), None)
        for sl in (j or {}).get('slots') or []:
            kits = [(k['id'], k['state']) for k in (sl.get('kits') or [])]
            slots.append({
                'slot': sl['slot'],
                'name': sl.get('name') or sl.get('labelName') or ('Outfit ' + sl['slot'][:4].upper()),
                'label': sl.get('label') or '00000000',
                'flag': sl.get('flag') or 0,
                'count': len(kits),
                'poncho': _find_poncho(kits),
                'backpack': _find_backpack(kits),
            })
    except Exception:
        pass

    return {
        'on': on,
        'wornPoncho': worn_poncho,
        'wornBackpack': worn_bp,
        'slots': slots,
        'catalog': BACKPACKS,
    }


def _norm(edit):
    if not isinstance(edit, dict):
        raise fl.FeatureError('bad_request')
    if not edit.get('experimental'):
        raise fl.FeatureError('experimental_required', FEATURE)
    poncho = edit.get('poncho')
    if poncho is not None and poncho != 'remove' and poncho not in PONCHO_STATES:
        raise fl.FeatureError('bad_request', 'poncho')
    bp = edit.get('backpack')
    if bp is not None and bp != 'remove' and bp not in BACKPACK_IDS:
        raise fl.FeatureError('bad_request', 'backpack')
    if poncho is None and bp is None:
        return None
    target = edit.get('target') or 'worn'
    if target not in ('worn', 'slot', 'both'):
        raise fl.FeatureError('bad_request', 'target')
    raw_slots = edit.get('slots')
    if raw_slots is None and edit.get('slot'):
        raw_slots = [edit.get('slot')]
    slots = []
    if target in ('slot', 'both'):
        if not isinstance(raw_slots, list) or not raw_slots:
            raise fl.FeatureError('bad_request', 'slot')
        for sk in raw_slots:
            if not isinstance(sk, str) or len(sk) != 8:
                raise fl.FeatureError('bad_request', 'slot')
            sk_l = sk.lower()
            if sk_l not in slots:
                slots.append(sk_l)
    return poncho, bp, target, slots


def _patch_kits(kits, poncho, bp):
    out = [(k, s) for k, s in kits
           if not (poncho is not None and k == PONCHO_KIT)
           and not (bp is not None and k in BACKPACK_IDS)]
    if poncho and poncho != 'remove':
        out.append((PONCHO_KIT, PONCHO_STATES[poncho]))
    if bp and bp != 'remove':
        out.append((bp, BACKPACK_BY_ID[bp]['state']))
    return out


def _inject_cache(oldc, kit_ids):
    out = list(oldc)
    ids = [L._kitid(e) for e in out]
    for h in kit_ids:
        if h in ids or h not in L.ALL_CACHE:
            continue
        entry = L.ALL_CACHE[h]
        hole = next((i for i in range(L.CACHE_A, min(len(out), L.CACHE_A + L.CACHE_B)) if out[i] == L.EMPTY_ENTRY), None)
        if hole is None:
            out.append(entry)
        else:
            out[hole] = entry
        ids.append(h)
    return out


def apply(b, edit):
    """Attach or remove Jason's Poncho and/or Backpack on his worn outfit and/or one or more Saved Outfits."""
    parsed = _norm(edit)
    if parsed is None:
        return b, []
    poncho, bp, target, slots = parsed
    log = []
    cur_b = b

    if target in ('slot', 'both') and slots:
        oe = outfiteditor.read(cur_b)
        j = next((c for c in oe.get('characters', []) if c.get('key') == WHO), None)
        by_slot = {x['slot']: x for x in (j or {}).get('slots') or []}
        slot_edits = {}
        for sk in slots:
            sl = by_slot.get(sk)
            if sl is None:
                raise fl.FeatureError('bad_request', 'slot')
            old_kits = [(k['id'], k['state']) for k in (sl.get('kits') or [])]
            new_kits = _patch_kits(old_kits, poncho, bp)
            if new_kits != old_kits:
                slot_edits[sk] = {
                    'kits': [[k, s] for k, s in new_kits],
                    'label': sl.get('label') or '00000000',
                    'flag': sl.get('flag') or 0,
                    'allowUnwritten': True,
                }
        if slot_edits:
            cur_b, olog = outfiteditor.apply(cur_b, {WHO: {'slots': slot_edits, 'acknowledgeUnverified': True}})
            log += olog

    if target in ('worn', 'both'):
        s = fl.Save(cur_b)
        t0 = s.text(L.LOOKS)
        st = L.worn_state(t0, WHO)
        if not st.get('kits') or st['kits'][1] is None or not st.get('cache') or not st['cache'][1]:
            raise fl.FeatureError('looks_layout', '%08x' % L.WORN)
        old_kits = st['kits'][1]
        new_kits = _patch_kits(old_kits, poncho, bp)
        want_cache = [k for k in (PONCHO_KIT if poncho and poncho != 'remove' else None,
                                  bp if bp and bp != 'remove' else None) if k]
        oldc = st['cache'][1]
        newc = _inject_cache(oldc, want_cache)
        t = t0
        cuts = [
            (st['kits'][0], L._text(new_kits), new_kits != old_kits),
            (st['cache'][0], b'[' + b','.join(newc) + b']', newc != oldc),
        ]
        for (x, y), text, differs in sorted(cuts, key=lambda c: -c[0][0]):
            if differs:
                t = t[:x] + text + t[y:]
        if t != t0:
            try:
                json.loads(t)
            except ValueError as e:
                raise fl.FeatureError('verify_failed') from e
            s.set_text(L.LOOKS, t)
            cur_b = s.build()
            parts = []
            if poncho == 'remove':
                parts.append('Poncho removed')
            elif poncho:
                parts.append('Poncho (%s)' % poncho.replace('_', ' ').title())
            if bp == 'remove':
                parts.append('Backpack removed')
            elif bp:
                parts.append(BACKPACK_BY_ID[bp]['label'])
            log.append({
                'what': FEATURE,
                'character': WHO,
                'label': 'Jason worn outfit: %s' % ', '.join(parts),
            })

    return cur_b, log
