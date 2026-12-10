# Vice Custom - Magazine Special Beards, Hairstyles & Makeup Unlocks (GNU GPL v3; see LICENSE).
"""Unlock magazine-exclusive beards, hairstyles and makeup in the save's unlock lists (sections 6df5d2cf / 7f587594,
UnlockItemHashArray / UnlockItemPackedDataArray).

HOW IT WORKS
  In GTA VI, 28 special barber and salon cosmetics are locked until the player scans hidden fashion/beauty magazines
  across Leonida with the WAiNK app:
    * Jason's Magazine Beards (6): Mutton Chops, Lumberjack, Square Goatee, Hipster Mustache, Van Dyke, and
      Cowboy Horseshoe Mustache (ca300f9a, slot 1eeeb258, unnamed in the English text table).
    * Jason's Magazine Hairstyles (7): Platinum Undercut Mullet, Rose Buzz Cut, Red Braided Cornrows Top Knot,
      Green & Red Shards Buzz Cut, Blonde-Brown Side Part Curtains, Rainbow Leopard Buzz Cut, Light Blonde Wavy Spikes.
    * Lucia's Magazine Hairstyles (7): High Bun & MyMy Clip, Floral Bun & Wavy Framing, Rose High Twin Buns,
      Black Ear Web Buzz Cut, Pixie Cut, Spiky Bun & Framing, Lilac-Brown 90s Beachy Waves.
    * Lucia's Magazine Makeup (8): Orange-Purple Neon Cat Eye, Diamond Adorned Pink Cat Eye, Gothic Garnet, Pop Star,
      Tiger Eyes, Sunset Blush, Smoky Blue, 80s Pop Shimmer.

  Across 39 real game-written PS5 saves, every one of these 28 IDs sits in the unlock lists (6df5d2cf / 7f587594) at
  state 0 (early Prologue) or state 2 (locked / awaiting magazine scan), while every regular barber hairstyle and
  Designer Stubble (b0af6339) sits at state 14 or 15 (unlocked and buyable at in-game barbers and salons).

  Raising an entry's state with `state | 15` (0 or 2 -> 15, preserving any higher bits, using the same surgical token
  replacement and byte-for-byte verification as weaponunlocks.py) unlocks those styles for purchase/use at in-game
  Hair & Beauty salons and barbers, including the 6 magazine beards whose worn PlayerAppearance kit hashes are not
  mapped for direct save equipping yet.

RISK: experimental (uses the PS5-confirmed 0/2 -> 15 unlock-list state write from weaponunlocks.py, not yet PS5-tested
specifically on magazine styles). Keep a backup of your save.
"""
from collections import defaultdict
import json
import re

import challenges
import featurelib as fl
import money
import weaponunlocks

FEATURE = 'magazineStyles'
K_STATES = weaponunlocks.K_STATES
UNLOCKED_MASK = 14              # bits 2|4|8: states 14 and 15 (and 30/31) are unlocked at shops
UNLOCKED_VALUE = 15             # matches unlocked barber hairstyles, Designer Stubble, and weaponunlocks.OWNED
_HEX8 = re.compile(r'^(?:0x)?([0-9a-fA-F]{8})$')

GROUPS = (
    {
        'key': 'jason_beards',
        'who': 'jason',
        'kind': 'beard',
        'label': "Jason's Magazine Beards",
        'shop': 'barber',
        'items': (
            ('4f7220bc', 'Mutton Chops'),
            ('699ad875', 'Lumberjack'),
            ('7da27d1c', 'Square Goatee'),
            ('8bf319bd', 'Hipster Mustache'),
            ('9c1fba16', 'Van Dyke'),
            ('ca300f9a', 'Cowboy Horseshoe Mustache'),
        ),
    },
    {
        'key': 'jason_hair',
        'who': 'jason',
        'kind': 'style',
        'label': "Jason's Magazine Hairstyles",
        'shop': 'barber',
        'items': (
            ('30d31103', 'Platinum Undercut Mullet'),
            ('317da28b', 'Rose Buzz Cut'),
            ('55ea8b7b', 'Red Braided Cornrows Top Knot'),
            ('5ff9f58b', 'Green & Red Shards Buzz Cut'),
            ('684bd597', 'Blonde-Brown Side Part Curtains'),
            ('6a8a0aab', 'Rainbow Leopard Buzz Cut'),
            ('8b49eecc', 'Light Blonde Wavy Spikes'),
        ),
    },
    {
        'key': 'lucia_hair',
        'who': 'lucia',
        'kind': 'style',
        'label': "Lucia's Magazine Hairstyles",
        'shop': 'salon',
        'items': (
            ('254bc70b', 'High Bun & MyMy Clip'),
            ('27cb6724', 'Floral Bun & Wavy Framing'),
            ('61adddbe', 'Rose High Twin Buns'),
            ('69d7cbbd', 'Black Ear Web Buzz Cut'),
            ('acbf2958', 'Pixie Cut'),
            ('bd5de29f', 'Spiky Bun & Framing'),
            ('cdb118a2', 'Lilac-Brown 90s Beachy Waves'),
        ),
    },
    {
        'key': 'lucia_makeup',
        'who': 'lucia',
        'kind': 'makeup',
        'label': "Lucia's Magazine Makeup",
        'shop': 'salon',
        'items': (
            ('034eba97', 'Orange-Purple Neon Cat Eye'),
            ('23a9fb35', 'Diamond Adorned Pink Cat Eye'),
            ('6b2b262a', 'Gothic Garnet'),
            ('6b9e2714', 'Pop Star'),
            ('7da64b20', 'Tiger Eyes'),
            ('a0e11195', 'Sunset Blush'),
            ('c45dd88e', 'Smoky Blue'),
            ('d7286217', '80s Pop Shimmer'),
        ),
    },
)

GROUP_BY_KEY = {g['key']: g for g in GROUPS}
BY_ID = {}
BY_INT = {}
for _g in GROUPS:
    for _hx, _name in _g['items']:
        _entry = {
            'id': _hx,
            'int': int(_hx, 16),
            'name': _name,
            'who': _g['who'],
            'kind': _g['kind'],
            'group': _g['key'],
            'shop': _g['shop'],
        }
        BY_ID[_hx] = _entry
        BY_INT[_entry['int']] = _entry

ALL_IDS = tuple(BY_ID.keys())


def is_unlocked(state):
    """True when an unlock-list byte represents an unlocked shop style (14, 15, 30, 31, etc.)."""
    return state is not None and (state & UNLOCKED_MASK) == UNLOCKED_MASK


def read(b):
    """Inspect all 28 magazine styles against the save's unlock lists. Read only."""
    empty_groups = []
    for g in GROUPS:
        empty_groups.append({
            'key': g['key'],
            'who': g['who'],
            'kind': g['kind'],
            'label': g['label'],
            'shop': g['shop'],
            'total': len(g['items']),
            'unlocked': 0,
            'items': [{
                'id': hx, 'name': nm, 'who': g['who'], 'kind': g['kind'], 'group': g['key'],
                'present': False, 'state': None, 'unlocked': False,
            } for hx, nm in g['items']],
        })
    try:
        s = fl.Save(b)
        found, _ = weaponunlocks._lists(s)
    except fl.FeatureError as e:
        return {
            'feature': FEATURE, 'risk': 'experimental',
            'total': len(BY_ID), 'unlocked': 0, 'locked': len(BY_ID),
            'groups': empty_groups, 'problem': str(e),
        }
    except (money.SaveError, ValueError, KeyError, TypeError, IndexError):
        return {
            'feature': FEATURE, 'risk': 'experimental',
            'total': len(BY_ID), 'unlocked': 0, 'locked': len(BY_ID),
            'groups': empty_groups, 'problem': 'unlock_layout',
        }

    groups_out = []
    total_unlocked = 0
    total_locked = 0
    for g in GROUPS:
        items_out = []
        g_unlocked = 0
        for hx, nm in g['items']:
            u = found.get(int(hx, 16))
            present = u is not None
            st = u[2] if present else None
            unl = is_unlocked(st)
            if unl:
                g_unlocked += 1
                total_unlocked += 1
            elif present:
                total_locked += 1
            items_out.append({
                'id': hx, 'name': nm, 'who': g['who'], 'kind': g['kind'], 'group': g['key'],
                'present': present, 'state': st, 'unlocked': unl,
            })
        groups_out.append({
            'key': g['key'], 'who': g['who'], 'kind': g['kind'], 'label': g['label'], 'shop': g['shop'],
            'total': len(items_out), 'unlocked': g_unlocked, 'items': items_out,
        })
    return {
        'feature': FEATURE, 'risk': 'experimental',
        'total': len(BY_ID), 'unlocked': total_unlocked, 'locked': total_locked,
        'groups': groups_out, 'problem': None,
    }


def _norm_choice(choice):
    """Normalize choice -> ordered list of int item IDs to unlock, or raise FeatureError."""
    if choice is True:
        return [BY_ID[hx]['int'] for hx in ALL_IDS]
    if not isinstance(choice, dict):
        raise fl.FeatureError('bad_request')
    allowed = {'all', 'groups', 'ids', 'who'}
    if not choice or (set(choice) - allowed):
        raise fl.FeatureError('bad_request')
    picked = []
    seen = set()

    def add_id(hx):
        e = BY_ID[hx]
        if e['int'] not in seen:
            seen.add(e['int'])
            picked.append(e['int'])

    if choice.get('all') is True:
        for hx in ALL_IDS:
            add_id(hx)
    elif 'all' in choice and choice['all'] is not False:
        raise fl.FeatureError('bad_request')

    if 'who' in choice:
        who_list = [choice['who']] if isinstance(choice['who'], str) else choice['who']
        if not isinstance(who_list, list) or any(w not in ('lucia', 'jason') for w in who_list):
            raise fl.FeatureError('bad_request')
        for g in GROUPS:
            if g['who'] in who_list:
                for hx, _ in g['items']:
                    add_id(hx)

    if 'groups' in choice:
        grps = choice['groups']
        if not isinstance(grps, list):
            raise fl.FeatureError('bad_request')
        for gk in grps:
            if not isinstance(gk, str) or gk not in GROUP_BY_KEY:
                raise fl.FeatureError('not_offered', 'Unknown magazine style group: %s' % gk)
            for hx, _ in GROUP_BY_KEY[gk]['items']:
                add_id(hx)

    if 'ids' in choice:
        ids = choice['ids']
        if not isinstance(ids, list):
            raise fl.FeatureError('bad_request')
        for raw in ids:
            if not isinstance(raw, str):
                raise fl.FeatureError('bad_request')
            m = _HEX8.fullmatch(raw.strip())
            if not m:
                raise fl.FeatureError('bad_request')
            hx = m.group(1).lower()
            if hx not in BY_ID:
                raise fl.FeatureError('not_offered', 'Style %s is not a known magazine style' % hx)
            add_id(hx)

    return picked


def apply(b, choice):
    """Unlock the selected magazine beards, hairstyles and makeup in the save's unlock lists -> (new bytes, log)."""
    want = _norm_choice(choice)
    if not want:
        return b, []
    s = fl.Save(b)
    found, lists = weaponunlocks._lists(s)
    todo = {}
    unlisted = []
    for k in want:
        if k not in found:
            unlisted.append(k)
            continue
        n, pos, old = found[k]
        if is_unlocked(old):
            continue
        new = old | UNLOCKED_VALUE
        if new != old:
            todo[k] = (n, pos, old, new)
    if not todo:
        return b, []

    per = defaultdict(list)
    for k, (n, pos, old, new) in todo.items():
        per[n].append((pos, old, new))

    expect = {}
    for n, edits in per.items():
        txt = s.secs[n]
        span, toks = lists[n]
        if span is None:
            raise fl.FeatureError('verify_failed')
        toks = list(toks)
        doc = json.loads(txt)
        data = doc[fl.CODE][fl.key(s.ents[n][0])][K_STATES]['$data']
        for pos, old, new in edits:
            if toks[pos] != b'%d' % old or data[pos] != old:
                raise fl.FeatureError('verify_failed')
            toks[pos], data[pos] = b'%d' % new, new
        s.secs[n] = txt[:span[0]] + b','.join(toks) + txt[span[1]:]
        expect[n] = doc

    out = s.build()
    challenges._verify(b, out, expect)
    s2 = fl.Save(out)
    found2, _ = weaponunlocks._lists(s2)
    if any(found2.get(k, (None, None, None))[2] != new for k, (_, _, _, new) in todo.items()):
        raise fl.FeatureError('verify_failed')

    by_group = defaultdict(list)
    for k in todo:
        by_group[BY_INT[k]['group']].append(k)

    log = []
    for g in GROUPS:
        part = by_group.get(g['key'])
        if not part:
            continue
        log.append({
            'what': FEATURE,
            'feature': FEATURE,
            'group': g['key'],
            'character': g['who'],
            'label': '%s unlocked' % g['label'],
            'from': '',
            'to': len(part),
            'ids': [fl.hexid(k) for k in part],
            'names': [BY_INT[k]['name'] for k in part],
            'states': {fl.hexid(k): list(todo[k][2:]) for k in part},
            'experimental': True,
        })
    if log:
        log[0]['unlisted'] = [fl.hexid(k) for k in unlisted]
        log[0]['bytes'] = len(out) - len(b)
    return out, log


def unlock_for_barber(b, item_ids):
    """Best-effort companion call for barber.apply: if a character equips any magazine style, also unlock it in the
    save's unlock lists so barbers/salons keep it unlocked. Safe no-op if none of item_ids are magazine styles or if
    the save's unlock list isn't in standard layout."""
    ids = []
    for raw in item_ids:
        hx = raw.lower() if isinstance(raw, str) else '%08x' % raw
        if hx in BY_ID and hx not in ids:
            ids.append(hx)
    if not ids:
        return b, []
    try:
        return apply(b, {'ids': ids})
    except fl.FeatureError as e:
        if str(e) == 'unlock_layout':
            return b, []
        raise
