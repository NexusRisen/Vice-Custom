# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Experimental "Car trunk outfits & loadout": inspect and clear stowed outfits, hats, eyewear and masks stored in
Lucia's and Jason's vehicle trunk / wheel slots (Save Garage feature module, shown under Wardrobe and gear -> Saved
outfits).

WHERE THEY LIVE (ScriptSaveBlock $0x24d043f2 / ScriptOutfits $0xe20d2759 / $0x45a134ec / $0x49c1a68a)
  $0x49c1a68a holds fixed-count rows for each character's stowed loadout categories:
    {"$0x3e226822":<InventoryId>,"$0x91e5dfe8":<ItemCategory>,"$0x063fa3f2":<Item>}
  InventoryId is unsigned 32-bit (3221225474 = 0xc0000002 Lucia, 3221225475 = 0xc0000003 Jason); ItemCategory and Item
  are signed 32-bit integers (0 = empty slot). Four user-facing categories are shown and editable here:
    * 0x857a36bb (-2055588165): Trunk outfits (5 slots per character, e.g. Saved Outfit 1-10, Workout Wear)
    * 0x851ebbd3 (-2061583405): Hats (3 slots per character, ci_category_wardrobe_hat)
    * 0x3d13303b ( 1024667707): Eyewear (3 slots per character, ci_category_wardrobe_eyewear)
    * 0x04d4c7f4 (   81053684): Masks (3 slots per character, ci_category_wardrobe_mask)
  Other categories in $0x49c1a68a (such as world-pickup headwear 0x7f201a24 / 0x8a5f032a) and $0x3614fa8b (last worn
  per category) are never touched.

WHAT IT CHANGES (the ScriptOutfits section 0xe20d2759 only)
  Clears selected stowed items by compacting the remaining non-zero items forward within that character and category's
  existing rows and setting trailing rows' $0x063fa3f2 value to 0. Rows are never inserted or removed, keeping the
  exact row count and order the game wrote. Only changed $0x063fa3f2 integer tokens are spliced into the original JSON
  text; every byte outside $0x49c1a68a and every other section of the save stay byte-for-byte unchanged.

RISK: experimental. Editing $0x49c1a68a in ScriptOutfits (0xe20d2759) is confirmed to load and persist on PS5
(docs/outfit-notes.md), while clearing uncatalogued / ghost trunk slots has not yet been tested across all chapters.
"""
import json
import re

import equip
import featurelib as fl
import hashnames
import itemnames
import items
import money
import outfits

FEATURE = 'trunkOutfits'
SEC = 0xe20d2759                                       # ScriptOutfits
SCRIPT, INNER = '$0x24d043f2', '$0x45a134ec'           # ScriptSaveBlock wrapper, its payload
K_LIST = '$0x49c1a68a'                                 # stowed trunk / wheel loadout rows
K_INV = '$0x3e226822'                                  # InventoryId (u32)
K_CAT = '$0x91e5dfe8'                                  # ItemCategory (s32)
K_ITEM = '$0x063fa3f2'                                 # Item hash (s32; 0 = empty)
ROW_KEYS = frozenset((K_INV, K_CAT, K_ITEM))

WHO = ('lucia', 'jason')
NAME = {'lucia': 'Lucia', 'jason': 'Jason'}
INV_ID = {'lucia': 0xc0000002, 'jason': 0xc0000003}
WHO_BY_INV = {v: k for k, v in INV_ID.items()}

CATEGORIES = (
    ('outfits', 0x857a36bb, 'Trunk outfits', 5),
    ('hats', 0x851ebbd3, 'Hats', 3),
    ('eyewear', 0x3d13303b, 'Eyewear', 3),
    ('masks', 0x04d4c7f4, 'Masks', 3),
)
CAT_BY_KEY = {k: (h, label, cap) for k, h, label, cap in CATEGORIES}
CAT_BY_HASH = {h: (k, label, cap) for k, h, label, cap in CATEGORIES}

SAVED_OUTFIT_ITEMS = {fl.joaat('character_player_outfit_saved_%03d' % i): i for i in range(1, 11)}
OUTFIT_LABELS = {
    **{h: 'Saved Outfit %d' % i for h, i in SAVED_OUTFIT_ITEMS.items()},
    fl.joaat('character_player_outfit_workout'): 'Workout Wear',
    fl.joaat('character_player_outfit_swimwear'): 'Swimwear',
    fl.joaat('character_player_outfit_sleepwear_01'): 'Underwear',
    fl.joaat('character_player_outfit_sleepwear_02'): 'Nightwear',
}

_HEX = re.compile(r'^(?:0x)?([0-9a-fA-F]{1,8})$')


def _int_tok(t, vs, ve):
    tok = t[vs:ve]
    if not tok or not tok.lstrip(b'-').isdigit():
        raise fl.FeatureError('trunk_outfits_layout')
    return int(tok), tok


def _parse_item_hash(x):
    if isinstance(x, bool) or not isinstance(x, str):
        raise fl.FeatureError('bad_request')
    m = _HEX.match(x.strip())
    if not m:
        raise fl.FeatureError('bad_request')
    val = int(m.group(1), 16) & fl.M32
    if val == 0:
        raise fl.FeatureError('bad_request')
    return val


def _label_of(h):
    """(display label, known bool) for a 32-bit unsigned item hash."""
    if h in OUTFIT_LABELS:
        return OUTFIT_LABELS[h], True
    lbl = itemnames.ITEM_LABELS.get(h)
    if lbl:
        return lbl, True
    cat_entry = items.ITEMS.get(h)
    if cat_entry and cat_entry.get('t'):
        return cat_entry['t'], True
    hit = hashnames._table().get(h)
    if hit:
        _, t_lbl, t_name = hit
        if t_lbl:
            return t_lbl, True
        if t_name:
            return t_name, True
    if cat_entry and cat_entry.get('n'):
        return cat_entry['n'], True
    return 'Unknown item (0x%08X)' % h, False


def _parse_rows(t):
    """(arr_start, arr_end, rows) from ScriptOutfits section bytes.
    Each row is a dict: {'idx', 'who', 'inv', 'cat', 'catKey', 'item', 'itemTok', 'itemSpan'}."""
    arr_s, arr_e = fl.walk(t, SCRIPT, fl.key(SEC), INNER, K_LIST)
    if t[arr_s:arr_s + 1] != b'[':
        raise fl.FeatureError('trunk_outfits_layout')
    rows = []
    for idx, (es, _ee) in enumerate(fl.elements(t, arr_s)):
        m = fl.members(t, es)
        if frozenset(k for k, _, _ in m) != ROW_KEYS:
            raise fl.FeatureError('trunk_outfits_layout')
        spans = {k: (vs, ve) for k, vs, ve in m}
        inv_raw, _ = _int_tok(t, *spans[K_INV])
        cat_raw, _ = _int_tok(t, *spans[K_CAT])
        item_raw, item_tok = _int_tok(t, *spans[K_ITEM])
        inv_u = inv_raw & fl.M32
        cat_u = cat_raw & fl.M32
        item_u = item_raw & fl.M32
        cat_info = CAT_BY_HASH.get(cat_u)
        rows.append({
            'idx': idx,
            'inv': inv_u,
            'who': WHO_BY_INV.get(inv_u),
            'cat': cat_u,
            'catKey': cat_info[0] if cat_info else None,
            'item': item_u,
            'itemTok': item_tok,
            'itemSpan': spans[K_ITEM],
        })
    return arr_s, arr_e, rows


def _owned_wardrobes(s):
    """Best-effort {who: set(u32 item hashes in wardrobe list 4)}, or None if SEC_INV cannot be read."""
    try:
        ward = equip._wardrobes(s.text(money.SEC_INV))
        return {w: {i for i, _, _ in rows} for w, (_, rows) in ward.items()}
    except Exception:
        return None


def _saved_outfit_counts(b, saved_outfits=None):
    """Best-effort {who: int count of non-empty saved outfits in PlayerAppearance}, or None."""
    try:
        info = saved_outfits if isinstance(saved_outfits, dict) else outfits.read(b)
        out = {}
        for c in info.get('characters') or []:
            if not c.get('problem') and c.get('inUse') is not None:
                out[c['key']] = int(c['inUse'])
        return out
    except Exception:
        return None


def read(b, saved_outfits=None):
    """Read stowed trunk outfits and loadout items per character for GET /api/items ('trunkOutfits')."""
    s = fl.Save(b)
    try:
        t = s.text(SEC)
        _, _, rows = _parse_rows(t)
    except (fl.money.SaveError, fl.FeatureError, ValueError, KeyError, IndexError):
        return {'feature': FEATURE, 'problem': 'trunk_outfits_layout', 'characters': [], 'risk': 'experimental'}

    wardrobes = _owned_wardrobes(s)
    saved_counts = _saved_outfit_counts(b, saved_outfits=saved_outfits)

    grouped = {(w, k): [] for w in WHO for k, _, _, _ in CATEGORIES}
    for r in rows:
        if r['who'] and r['catKey']:
            grouped[(r['who'], r['catKey'])].append(r)

    chars = []
    for who in WHO:
        owned = wardrobes.get(who) if wardrobes is not None else None
        saved_n = saved_counts.get(who) if saved_counts is not None else None
        cats_out = []
        total_used = 0
        ghost_count = 0
        for cat_key, cat_hash, cat_label, _default_cap in CATEGORIES:
            cat_rows = grouped[(who, cat_key)]
            slots_out = []
            used = 0
            for slot_idx, r in enumerate(cat_rows):
                item_u = r['item']
                if item_u == 0:
                    slots_out.append({
                        'index': slot_idx,
                        'item': None,
                        'label': None,
                        'known': False,
                        'inWardrobe': None,
                        'ghost': False,
                        'ghostReason': None,
                    })
                    continue
                used += 1
                total_used += 1
                label, known = _label_of(item_u)
                in_ward = (item_u in owned) if owned is not None else None
                ghost = False
                ghost_reason = None
                if item_u in SAVED_OUTFIT_ITEMS:
                    if saved_n == 0:
                        ghost = True
                        ghost_reason = 'saved_outfit_empty'
                    elif in_ward is False:
                        ghost = True
                        ghost_reason = 'not_in_wardrobe'
                elif in_ward is False:
                    ghost = True
                    ghost_reason = 'not_in_wardrobe'
                if ghost:
                    ghost_count += 1
                slots_out.append({
                    'index': slot_idx,
                    'item': fl.hexid(item_u),
                    'label': label,
                    'known': known,
                    'inWardrobe': in_ward,
                    'ghost': ghost,
                    'ghostReason': ghost_reason,
                })
            cats_out.append({
                'key': cat_key,
                'hash': fl.hexid(cat_hash),
                'label': cat_label,
                'capacity': len(cat_rows),
                'used': used,
                'slots': slots_out,
            })
        chars.append({
            'key': who,
            'name': NAME[who],
            'used': total_used,
            'ghostCount': ghost_count,
            'savedOutfitCount': saved_n,
            'categories': cats_out,
        })
    return {'feature': FEATURE, 'problem': None, 'characters': chars, 'risk': 'experimental'}


def _norm_choice(choice):
    """Validate and normalize choice -> {who: {cat_key: 'all' | set(u32 hashes)}}."""
    if choice is None or choice == {}:
        return {}
    if not isinstance(choice, dict):
        raise fl.FeatureError('bad_request')
    out = {}
    for who, cats in choice.items():
        if who not in INV_ID:
            raise fl.FeatureError('bad_request')
        if not cats:
            continue
        if not isinstance(cats, dict):
            raise fl.FeatureError('bad_request')
        by_cat = {}
        for cat_key, val in cats.items():
            if cat_key not in CAT_BY_KEY:
                raise fl.FeatureError('bad_request')
            if not val:
                continue
            if val == 'all':
                by_cat[cat_key] = 'all'
            elif isinstance(val, list):
                hashes = set()
                for x in val:
                    hashes.add(_parse_item_hash(x))
                if hashes:
                    by_cat[cat_key] = hashes
            else:
                raise fl.FeatureError('bad_request')
        if by_cat:
            out[who] = by_cat
    return out


def apply(b, choice):
    """choice: {who: {cat_key: 'all' | [hex item hashes]}}.
    Clears matching stowed items from ScriptOutfits ($0x49c1a68a), compacting remaining non-zero items forward in each
    touched (character, category) block and zeroing trailing slots. Idempotent: already-absent items are skipped.
    -> (new bytes, log)."""
    wanted = _norm_choice(choice)
    if not wanted:
        return b, []

    s = fl.Save(b)
    try:
        before = s.text(SEC)
        arr_s, arr_e, rows = _parse_rows(before)
    except (fl.money.SaveError, fl.FeatureError, ValueError, KeyError, IndexError) as e:
        if isinstance(e, fl.FeatureError):
            raise
        raise fl.FeatureError('trunk_outfits_layout') from e

    grouped = {}
    for r in rows:
        if r['who'] and r['catKey']:
            grouped.setdefault((r['who'], r['catKey']), []).append(r)

    splices = []
    expected_items = [r['item'] for r in rows]
    log = []

    for who in WHO:
        cats = wanted.get(who)
        if not cats:
            continue
        for cat_key, _cat_hash, cat_label, _cap in CATEGORIES:
            spec = cats.get(cat_key)
            if not spec:
                continue
            cat_rows = grouped.get((who, cat_key), [])
            if not cat_rows:
                continue
            removed_hashes = []
            kept = []
            for r in cat_rows:
                item_u = r['item']
                if item_u == 0:
                    continue
                if spec == 'all' or item_u in spec:
                    removed_hashes.append(item_u)
                else:
                    kept.append((item_u, r['itemTok']))
            if not removed_hashes:
                continue
            padded = kept + [(0, b'0')] * (len(cat_rows) - len(kept))
            for r, (new_u, new_tok) in zip(cat_rows, padded):
                expected_items[r['idx']] = new_u
                if r['itemTok'] != new_tok:
                    splices.append((r['itemSpan'][0], r['itemSpan'][1], new_tok))
            for h in removed_hashes:
                lbl, known = _label_of(h)
                log.append({
                    'what': FEATURE,
                    'label': '%s cleared (%s): %s' % (cat_label, NAME[who], lbl),
                    'from': ('%s (0x%08X)' % (lbl, h)) if known else lbl,
                    'to': 'cleared',
                    'character': who,
                    'category': cat_key,
                    'item': fl.hexid(h),
                    'experimental': True,
                })

    if not splices:
        return b, []

    t = before
    for start, end, repl in sorted(splices, key=lambda x: x[0], reverse=True):
        t = fl.splice(t, start, end, repl)

    # Read-back verification: every byte outside $0x49c1a68a is untouched, every row keeps its inv/cat, and item hashes
    # match the exact compacted plan.
    arr_s2, arr_e2, rows2 = _parse_rows(t)
    if before[:arr_s] != t[:arr_s2] or before[arr_e:] != t[arr_e2:]:
        raise fl.FeatureError('verify_failed')
    if len(rows2) != len(rows):
        raise fl.FeatureError('verify_failed')
    for r0, r1, exp_item in zip(rows, rows2, expected_items):
        if r0['inv'] != r1['inv'] or r0['cat'] != r1['cat'] or r1['item'] != exp_item:
            raise fl.FeatureError('verify_failed')

    d0, d1 = json.loads(before), json.loads(t)
    p0 = d0[SCRIPT][fl.key(SEC)][INNER]
    p1 = d1[SCRIPT][fl.key(SEC)][INNER]
    p0.pop(K_LIST)
    p1.pop(K_LIST)
    if d0 != d1:
        raise fl.FeatureError('verify_failed')

    s.set_text(SEC, t)
    out = s.build()

    # Every other section in the save container must be byte-for-byte identical.
    orig = fl.Save(b)
    rebuilt = fl.Save(out)
    if len(rebuilt.secs) != len(orig.secs) or [e[0] for e in rebuilt.ents] != [e[0] for e in orig.ents]:
        raise fl.FeatureError('verify_failed')
    sec_idx = orig.index(SEC)
    for i, (x, y) in enumerate(zip(orig.secs, rebuilt.secs)):
        if i == sec_idx:
            if y != t:
                raise fl.FeatureError('verify_failed')
        elif x != y:
            raise fl.FeatureError('verify_failed')

    return out, log
