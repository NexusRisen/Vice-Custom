"""Style magazines, tattoo magazines and playlist posters marked as scanned, set by set.

What the game writes was read from one Xbox player's own scans, each matched by its time (22 and 23 Dec 2026,
the magazines issue): the magazine's entry in UniqueCollectibles goes (0, 0) -> (scan time, 5), its shop items go
0 -> 15 in the unlock lists, and totalprogressmade.styles goes up by 1 of 70. numcollected.collectibles doesn't move. A
poster gets the same entry; totalprogressmade 69ed6abb is 100 once both playlists are finished, and 50 with only The Vault
finished in another player's save (NotHGM, GitHub #780), so each finished playlist counts 50. One scan at The Vault writes
its three keys.
Each tattoo magazine is picked on its own. Where several were scanned between two saves, the saves give their tattoos for
the group only, and tattoonames_extra's names with the guides' places say which is whose. Which look each single hair,
beard and make-up magazine gives isn't known, only what they give together, so those are written whole. The beards
699ad875, 8bf319bd and 9c1fba16 rest on the count (6 locked beards, 6 magazines), as do most hair and make-up items
(magstyleunlocks). The tattoos of tattoo009 and tattoo016 were found by
buying each one as both characters and comparing the saves.
The shop items are unlocked for sale, not given. Tried on one Xbox (23 Dec 2026): after this edit the shops showed all 28
hair, beard and make-up looks, and the player bought new ones. The tattoos and the playlists haven't been tried on a
console after the edit: experimental. apply: {'experimental': True, 'sets': [ids]}."""
import checklist
import collectibles2 as C
import featurelib as fl
import magstyleunlocks as MU
import weaponunlocks as W

FEATURE = 'stylescans'
PLAYLISTS = 0x69ed6abb                           # totalprogressmade: UNIQUE PLAYLISTS


def _mags(group, *ns):
    return tuple(C.MAGSTYLES['%s%03d' % (group, n)] for n in ns)


# id -> kind, label, keys, shop items (a tattoo magazine: the design, its place, then Jason's tattoo and Lucia's)
SETS = {
    'hairjason': {'kind': 'style', 'label': 'Jason’s hairstyles', 'keys': _mags('hairstylemale', *range(1, 8)), 'items': MU.GROUP_ITEMS['hairstylemale'][1]},
    'beards': {'kind': 'style', 'label': 'Jason’s beards',
               'keys': (0x5e1fabd5, 0x4e590c48, 0xf288d4ad, 0xddc7ab2b, 0xe219f40f, 0xadbf8b5b),
               'items': (0x4f7220bc, 0x7da27d1c, 0xca300f9a, 0x699ad875, 0x8bf319bd, 0x9c1fba16)},
    'hairlucia': {'kind': 'style', 'label': 'Lucia’s hairstyles', 'keys': _mags('hairstylefemale', *range(1, 8)), 'items': MU.GROUP_ITEMS['hairstylefemale'][1]},
    'makeup': {'kind': 'style', 'label': 'Lucia’s make-up looks', 'keys': _mags('makeup', *range(1, 9)), 'items': MU.GROUP_ITEMS['makeup'][1]},
    'tattoo001': {'kind': 'tattoo', 'label': 'Circles of Hell Skull (Port Gellhorn)', 'keys': _mags('tattoo', 1), 'items': (0x914a067e, 0xb15da55d)},
    'tattoo002': {'kind': 'tattoo', 'label': 'The Tower Tarot & The High Priestess Tarot', 'keys': _mags('tattoo', 2), 'items': (0xd443bae2, 0x44ad5a70)},
    'tattoo003': {'kind': 'tattoo', 'label': 'Vice City Monster Sculpture (Washington Beach)', 'keys': _mags('tattoo', 3), 'items': (0xa57bcf66, 0x64e9ce3f)},
    'tattoo004': {'kind': 'tattoo', 'label': 'Zombie Deer (Grayson)', 'keys': _mags('tattoo', 4), 'items': (0x7c3bcebb, 0x8b696d16)},
    'tattoo005': {'kind': 'tattoo', 'label': 'The Bridge to Enlightenment (Kelly River)', 'keys': _mags('tattoo', 5), 'items': (0xd4444e29, 0xde8a62b5)},
    'tattoo006': {'kind': 'tattoo', 'label': 'Graffiti Point (Mount Kalaga National Park)', 'keys': _mags('tattoo', 6), 'items': (0xfe87a162, 0xc0e7ad57)},
    'tattoo007': {'kind': 'tattoo', 'label': 'Humanatee & Seductive Mermaid', 'keys': _mags('tattoo', 7), 'items': (0x10dd7bdb, 0x555b89ff)},
    'tattoo008': {'kind': 'tattoo', 'label': 'Home Street Home (Gellhorn)', 'keys': _mags('tattoo', 8), 'items': (0x83faae71, 0xd74b5511)},
    'tattoo009': {'kind': 'tattoo', 'label': 'Glide or Die Hovercraft (Sandbars)', 'keys': _mags('tattoo', 9), 'items': (0xf4fb41e2, 0x3ec75579)},
    'tattoo010': {'kind': 'tattoo', 'label': 'Backyard Wrestler Belt & Luchadora', 'keys': _mags('tattoo', 10), 'items': (0x4f94b655, 0x9c3008dc)},
    'tattoo011': {'kind': 'tattoo', 'label': 'Men From Mars & Women From Venus', 'keys': _mags('tattoo', 11), 'items': (0x9c22c26c, 0x3d0f4686)},
    'tattoo012': {'kind': 'tattoo', 'label': 'The Freedom Raft (Permit Keys)', 'keys': _mags('tattoo', 12), 'items': (0xc2c3ba76, 0xb43b1d65)},
    'tattoo013': {'kind': 'tattoo', 'label': 'Fairyland Forest Gnome (South West Lummox)', 'keys': _mags('tattoo', 13), 'items': (0x0de8325e, 0xd60e4b04)},
    'tattoo014': {'kind': 'tattoo', 'label': 'Even Death Can’t Part Us & One Life, One Love', 'keys': _mags('tattoo', 14), 'items': (0xdcc5a958, 0xcf4cfa33)},
    'tattoo015': {'kind': 'tattoo', 'label': 'Tee’d Off Dino (Frogswater)', 'keys': _mags('tattoo', 15), 'items': (0xf95b8c2f, 0xbf2b17c7)},
    'tattoo016': {'kind': 'tattoo', 'label': 'Beached Cargo (Okchiloha Bay)', 'keys': _mags('tattoo', 16), 'items': (0x2b721dd4, 0x97aff64e)},
    'tattoo017': {'kind': 'tattoo', 'label': 'Wandering Cowboy & Wandering Cowgirl', 'keys': _mags('tattoo', 17), 'items': (0x8da6a7f3, 0x7f7d4848)},
    'playlist_sniper': {'kind': 'playlist', 'label': 'The Sniper of La Perle', 'keys': (0x6b0a8203, 0x7d35264c, 0x6b7782d1, 0xe04d6c7b), 'items': ()},
    'playlist_vault': {'kind': 'playlist', 'label': 'The Vault', 'keys': (0x03b2ce68, 0x0e91e426, 0x9d1f8143), 'items': ()},
}
LISTS = [i for i, x in SETS.items() if x['kind'] == 'playlist']


def _state(tabs, unlocks, st, x):
    """(available, scanned, items unlocked) of a set. Not available: an entry the save lacks or holds in another state."""
    es = [C._entry(tabs, 'U', ps[0]) if ps else None for ps in (tabs['U']['pos'].get(k & C.M32) for k in x['keys'])]
    ok = all(e is not None and (e[1] in (C.DONE, C.RETURNED) or not any(e)) for e in es) and all(k in unlocks for k in x['items'])
    line = st.value(C.TP, PLAYLISTS if x['kind'] == 'playlist' else 'styles')
    return ok and line is not None, sum(1 for e in es if e and e[1] in (C.DONE, C.RETURNED)), \
        sum(1 for k in x['items'] if k in unlocks and unlocks[k][2] & MU.UNLOCKED_BIT)


def _lists_percent(tabs, unlocks, st, also=()):
    """What 69ed6abb holds with the playlists the save has finished, and those in also: 50 for each."""
    return 50.0 * sum(1 for i in LISTS if i in also or _state(tabs, unlocks, st, SETS[i])[1] == len(SETS[i]['keys']))


def _done(st, x, scanned, unlocked, percent):
    return scanned == len(x['keys']) and unlocked == len(x['items']) and (x['kind'] != 'playlist' or st.value(C.TP, PLAYLISTS) == percent)


def read(b):
    s = fl.Save(b)
    st = fl.Stats(s.text(fl.STATS))
    tabs = C._tables(s.text(C.SEC))
    try:
        unlocks = W._lists(s)[0]
    except (fl.money.SaveError, KeyError, TypeError, ValueError):
        unlocks = {}
    out, percent = [], _lists_percent(tabs, unlocks, st)
    for i, x in SETS.items():
        ok, n, u = _state(tabs, unlocks, st, x)
        out.append({'id': i, 'kind': x['kind'], 'label': x['label'], 'available': ok, 'done': ok and _done(st, x, n, u, percent),
                    'scanned': n, 'of': len(x['keys']), 'unlocked': u, 'items': len(x['items'])})
    return {'feature': FEATURE, 'sets': out}


def apply(b, choice):
    ids = choice.get('sets') if isinstance(choice, dict) else None
    if not isinstance(ids, list) or not ids or set(choice) - {'sets', 'experimental'} or any(not isinstance(i, str) or i not in SETS for i in ids):
        raise fl.FeatureError('bad_request')
    if choice.get('experimental') is not True:
        raise fl.FeatureError('unverified')
    s = fl.Save(b)
    st = fl.Stats(s.text(fl.STATS))
    t = s.text(C.SEC)
    tabs, unlocks, now = C._tables(t), W._lists(s)[0], C._save_time(s)
    edits, log, styles, todo = {}, [], 0, []
    percent = _lists_percent(tabs, unlocks, st, ids)
    for i in dict.fromkeys(ids):
        x = SETS[i]
        ok, n, u = _state(tabs, unlocks, st, x)
        if not ok:
            raise fl.FeatureError('not_offered')
        if _done(st, x, n, u, percent):
            continue
        new = C._mark(tabs, 'U', [(fl.hexid(k), k) for k in x['keys']], {C.K_TIME: now, C.K_FLAGS: C.DONE}, edits, log, i)
        styles += new if x['kind'] != 'playlist' else 0
        todo.append(i)
        log.append({'what': 'style_scans', 'set': i, 'label': x['label'], 'value': '%d of %d scanned' % (n, len(x['keys'])),
                    'newValue': '%d of %d scanned' % (n + new, len(x['keys']))})
    if not todo:
        return b, []
    if edits:
        s.set_text(C.SEC, C._write(t, tabs, edits))
    if styles:
        ln = C._line(st, 'styles')
        if ln['value'] is None or not st.set(C.TP, 'styles', fl.pct32(min(ln['of'], ln['value'] + styles), ln['of']), C.LINE_LABELS['styles']):
            raise fl.FeatureError('layout_changed')
    if set(LISTS) & set(todo) and not st.set(C.TP, PLAYLISTS, percent, 'Unique playlists, part of 100% completion'):
        raise fl.FeatureError('layout_changed')
    if checklist.refresh_overall(st) is None:
        raise fl.FeatureError('layout_changed')
    tx, slog = st.apply()
    s.set_text(fl.STATS, tx)
    out, ulog = MU.unlock(s.build(), todo, {i: (None, SETS[i]['items']) for i in todo})
    now_read = {x['id']: x for x in read(out)['sets']}
    if any(not now_read[i]['done'] for i in ids):
        raise fl.FeatureError('verify_failed')
    return out, [dict(x, experimental=True) for x in log + slog + ulog]
