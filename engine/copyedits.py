# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Copy the edits made on one save to other saves (GitHub issue #27).

An edit names a place in its own save: a money row, an ammo row, a stat's row and table indices. The same thing sits
somewhere else in another save, so each edit is matched by what it is, not where it was:

  * money: the same account or wallet (bank, BuckMe pending, Family Savings, bed stash, a character's cash), set to the same amount, at
    most what that save allows. The bank's extra stacks and the BuckMe limit fix go along only where that save has them.
  * ammo: the same ammo type for the same character, at most its full load in that save. A type the character doesn't
    carry there is left out.
  * missingAmmo (the Ammo tab): ordinary ammo types that save's characters don't carry yet; types already carried there
    are dropped, and a character whose inventory that save can't change is left out with the reason.
  * stats: the same stat (its base, qualifier and owner hashes), set to the same value.
  * World and Completion choices ("12:00", "full", "all", a level) and guns the other save can still take (by id) are
    copied as they are; a part that save can't take is left out.
  * items (the Wardrobe and gear section): the entries that save can still take; what its character has already is
    dropped, and an entry it refuses (a part for a gun it hasn't got, say) is left out with the reason.
  * consumables (the Ammo tab): the consumables that save's characters have fewer of than the most; the ones they carry
    in full there are dropped, and a character whose inventory that save can't change is left out with the reason.
  * outfits (the Wardrobe's Saved outfits): as many outfits as that save has empty outfit slots, placed as outfits.py
    places them (never a slot the player chose: places and clears are one save's own); one it has already is dropped,
    one left without an empty slot there is left out (slot_in_use), and all of them when that save can't take any.
  * garage (the Garage section): the cars, edition cars and properties, never a spot: a spot belongs to one save's
    garages, so each car goes to the first free spot of the other save's garages (garage.py picks it). A property or an
    edition car that save has, and a car whose model it has, are dropped, as garage.py would skip them. Experimental
    stays on only for a property that needs it (a safehouse's parking spot isn't copied). Plate changes (plates) name
    one save's own cars by their record ids, so they aren't copied; a car added with a plate of its own keeps it.
  * Save data browser edits (raw) are not copied: they name one save's own structure.

Before returning, each save's edits are applied to a copy of it (savedit.apply, nothing written), and for the Autosave
the result must stay within savedit.AUTOSAVE_MAX (autosave_too_big). If that fails, every part is tried on its own and the
parts that fail are left out, each with the reason.
"""
import copy
from collections import Counter

import money
import savedit

PARTS = ('money', 'ammo', 'stats', 'world', 'completion', 'guns', 'items', 'removeItems', 'removeClothing',
         'fixVariants', 'fixInventory', 'consumables', 'missingAmmo', 'outfits', 'storyHair', 'barber',
         'magazineStyles', 'tattoos', 'garage')


def _stat_index(b):
    groups, tables = savedit.stat_rows(savedit.section(b, money.SEC_STAT))
    where = {}
    for g, G in groups.items():
        for r in range(len(G['value'])):
            key = (g, tables['base'][G['base'][r]], tables['qual'][G['qual'][r]], tables['owner'][G['owner'][r]])
            where[key] = r
    return groups, tables, where


def _label(ch, fallback):
    return (ch.get('label') if isinstance(ch, dict) else None) or fallback


def _money(src, dst, changes, skipped):
    if not changes:
        return []
    s_items, d_items = money.scan(src)['items'], money.scan(dst)['items']
    out = []
    for ch in changes or []:
        it = next((x for x in s_items if x['inv'] == ch.get('inv') and x['idx'] == ch.get('idx')), None)
        if not it or it['kind'] == 'other':
            skipped.append({'part': 'money', 'label': _label(ch, 'Money'), 'why': 'not_found'})
            continue
        dt = next((x for x in d_items if x['kind'] == it['kind'] and x['inv'] == it['inv']), None)
        if not dt:
            skipped.append({'part': 'money', 'label': _label(ch, 'Money'), 'why': 'not_in_save'})
            continue
        nc = {'inv': dt['inv'], 'idx': dt['idx'], 'value': dt['value'], 'newValue': int(round(ch['newValue'])),
              'label': _label(ch, '')}
        if ch.get('stacks') and dt.get('maxStacks', 0) > dt.get('max', 0):
            nc['stacks'] = True
        if ch.get('repair') and dt.get('foreignBoxes'):
            nc['repair'] = True
        if ch.get('from') in money.PENDING_SENDERS and dt['kind'] == 'pending':
            nc['from'] = ch['from']
        lim = dt.get('maxStacks') if nc.get('stacks') else dt.get('max')
        if lim is not None:
            nc['newValue'] = min(nc['newValue'], lim)
        relabel = nc.get('from') is not None and nc['from'] != (dt.get('sender') or 'anonymous')
        if nc['newValue'] == dt['value'] and not nc.get('repair') and not dt.get('stuck') and not relabel:
            continue                                            # that save already has this amount
        out.append(nc)
    return out


def _ammo(src, dst, changes, skipped):
    if not changes:
        return []
    s_rows = savedit.ammo(savedit.section(src, money.SEC_INV))
    d_rows = savedit.ammo(savedit.section(dst, money.SEC_INV))
    out = []
    for ch in changes or []:
        a = next((x for x in s_rows if x['inv'] == ch.get('inv') and x['idx'] == ch.get('idx')), None)
        d = a and next((x for x in d_rows if x['inv'] == a['inv'] and x['type'] == a['type']), None)
        if not d:
            skipped.append({'part': 'ammo', 'label': _label(ch, 'Ammo'), 'why': 'not_carried'})
            continue
        nv = min(int(round(ch['newValue'])), d['max'])
        if nv == d['value']:
            continue
        out.append({'inv': d['inv'], 'idx': d['idx'], 'value': d['value'], 'newValue': nv, 'label': _label(ch, d['label'])})
    return out


def _stats(src, dst, changes, skipped):
    if not changes:
        return []
    sg, st, _ = _stat_index(src)
    dg, dt, dw = _stat_index(dst)
    prot = savedit.money_bases(dt['base'])          # the money stats are found by name, as money.py finds them
    out = []
    for ch in changes:
        g, r = ch.get('group'), int(ch.get('row', -1))
        G = sg.get(g)
        if not G or not 0 <= r < len(G['value']):
            skipped.append({'part': 'stats', 'label': _label(ch, 'Stat'), 'why': 'not_found'})
            continue
        key = (g, st['base'][G['base'][r]], st['qual'][G['qual'][r]], st['owner'][G['owner'][r]])
        dr = dw.get(key)
        if dr is None:
            skipped.append({'part': 'stats', 'label': _label(ch, 'Stat'), 'why': 'not_in_save'})
            continue
        D = dg[g]
        if savedit.is_protected(g, D['base'][dr], prot):
            continue
        if savedit._same(D['type'], D['value'][dr], savedit.coerce(D['type'], ch['newValue'])):
            continue
        out.append({'group': g, 'row': dr, 'base': D['base'][dr], 'qual': D['qual'][dr], 'owner': D['owner'][dr],
                    'value': D['value'][dr], 'newValue': ch['newValue'], 'label': _label(ch, '')})
    return out


# guns.py's extra keys that hold for every gun a character has, with their names in skipped
GUN_SWITCHES = {'variants': 'Every finish', 'mods': 'Every extra part', 'discover': 'Weapons discovered',
                'named': 'Finishes not seen yet', 'complete': 'Every gun, finish and part'}


def _guns(dst, choice, skipped):
    if not choice or not isinstance(choice, dict):
        return {}
    import guns
    rd = guns.read(dst)
    chars = {c['key']: c for c in (rd.get('characters') or [])}
    out = {}
    seen = {'lucia': set(), 'jason': set()}

    def filter_bucket(src_map, field, label_fmt, why):
        res = {}
        for who in ('lucia', 'jason'):
            want = (src_map or {}).get(who)
            if not want:
                continue
            c = chars.get(who) or {}
            avail = [g['id'] for g in c.get(field) or [] if g['id'] not in seen[who]]
            avail_set = set(avail)
            if want == 'all':
                if avail:
                    res[who] = avail
                    seen[who].update(avail)
                continue
            ids = want if isinstance(want, list) else []
            keep = []
            for i in ids:
                if i in avail_set and i not in seen[who]:
                    keep.append(i)
                    seen[who].add(i)
            dropped = len([i for i in ids if i not in seen[who]])
            if dropped:
                skipped.append({'part': 'guns', 'label': label_fmt % who.capitalize(), 'why': why, 'count': dropped})
            if keep:
                res[who] = keep
        return res

    # Copy first (preserves the other character's customized gun), then verified, then experimental recipes.
    copied = filter_bucket(choice.get('copy'), 'copyable', 'Copied guns (%s)', 'not_in_save')
    verified = filter_bucket(choice, 'offered', 'Guns (%s)', 'not_offered')
    exp = filter_bucket(choice.get('experimental'), 'experimental', 'Experimental guns (%s)', 'not_offered')
    legend = filter_bucket(choice.get('legendary'), 'legendary', 'Legendary weapons (%s)', 'not_offered')
    out.update(verified)
    if legend:
        out['legendary'] = legend
    if exp:
        out['experimental'] = exp
    if copied:
        out['copy'] = copied
    rem = {}
    for who in ('lucia', 'jason'):
        want = (choice.get('remove') or {}).get(who)
        if not isinstance(want, list) or not want:
            continue
        c = chars.get(who) or {}
        avail = {w['id'] for w in (c.get('held') or []) if w.get('removable')}
        keep = [i for i in want if i in avail]
        dropped = len(want) - len(keep)
        if dropped:
            skipped.append({'part': 'guns', 'label': 'Removed weapons (%s)' % who.capitalize(), 'why': 'not_in_save', 'count': dropped})
        if keep:
            rem[who] = keep
    if rem:
        out['remove'] = rem
    so = choice.get('standout')                     # 1.53.1: standout weapons, for both characters: the ones ready there
    if so:
        ready = [w['id'] for w in ((rd.get('standout') or {}).get('weapons') or []) if w.get('state') == 'ready']
        keep = ready if so == 'all' else [i for i in so if i in ready] if isinstance(so, list) else []
        dropped = 0 if so == 'all' else len(so) - len(keep) if isinstance(so, list) else 0
        if dropped:
            skipped.append({'part': 'guns', 'label': 'Standout weapons', 'why': 'not_offered', 'count': dropped})
        if keep:
            out['standout'] = keep
    for k in GUN_SWITCHES:
        if choice.get(k):
            out[k] = copy.deepcopy(choice[k])
    return out


def _items(dst, choice, skipped):
    """The entries of an items choice that save can still take."""
    if not choice:
        return {}
    import items
    try:
        entries, res = items.classify(dst, choice)
    except money.SaveError as e:
        skipped.append({'part': 'items', 'label': 'Items', 'why': str(e) or 'refused'})
        return {}
    keep = [{'owner': w, 'item': '%08x' % i, **({'gun': '%08x' % g} if g is not None else {})}
            for (w, i, g), r in zip(entries, res) if r == 'add']
    for why, n in sorted(Counter(r for r in res if r not in ('add', 'has')).items()):
        skipped.append({'part': 'items', 'label': 'Items', 'why': why, 'count': n})
    return {'add': keep} if keep else {}


def _consumables(dst, choice, skipped):
    """A consumables choice as that save can take it: per character, the consumables it has fewer of than the most there
    ('all' as those ids); the ones it carries in full are dropped, as consumables.py would leave them."""
    if not choice:
        return {}
    import consumables
    if not isinstance(choice, dict):
        skipped.append({'part': 'consumables', 'label': 'Consumables', 'why': 'bad_request'})
        return {}
    out = {}
    for c in consumables.read(dst)['characters']:
        want = choice.get(c['key'])
        if not want:
            continue
        if c['problem']:
            skipped.append({'part': 'consumables', 'label': 'Consumables (%s)' % c['name'], 'why': c['problem']})
            continue
        ids = None if want == 'all' else {str(x).lower().replace('0x', '') for x in want} if isinstance(want, list) else set()
        keep = [x['id'] for x in c['consumables'] if x['state'] in ('add', 'raise') and (ids is None or x['id'] in ids)]
        if keep:
            out[c['key']] = keep
    return out


def _missing_ammo(dst, choice, skipped):
    """A missingAmmo choice as that save can take it: per character, the ordinary ammo types it doesn't carry yet
    ('all' as those ids); types already carried there are dropped, as ammo.py would leave them."""
    if not choice:
        return {}
    import ammo as ammo_add
    if not isinstance(choice, dict):
        skipped.append({'part': 'missingAmmo', 'label': 'Missing ammo', 'why': 'bad_request'})
        return {}
    out = {}
    for c in ammo_add.read(dst)['characters']:
        want = choice.get(c['key'])
        if not want:
            continue
        if c['problem']:
            skipped.append({'part': 'missingAmmo', 'label': 'Missing ammo (%s)' % c['name'], 'why': c['problem']})
            continue
        ids = None if want == 'all' else {str(x).lower().replace('0x', '') for x in want} if isinstance(want, list) else set()
        keep = [x['id'] for x in c['missing'] if ids is None or x['id'] in ids]
        if keep:
            out[c['key']] = keep
    return out


def _outfits(dst, choice, skipped):
    """An outfits choice as that save can take it: per character, the outfits that find an empty outfit slot there ('all'
    as those ids); one it has already is dropped, one left without a slot is left out with the reason."""
    if not choice:
        return {}
    import outfits
    try:
        entries, res = outfits.classify(dst, choice)
    except money.SaveError as e:
        skipped.append({'part': 'outfits', 'label': 'Saved outfits', 'why': str(e) or 'refused'})
        return {}
    out = {}
    for (who, oid), r in zip(entries, res):
        if r == 'add':
            out.setdefault(who, []).append(oid)
    for (who, why), n in sorted(Counter((w, r) for (w, _), r in zip(entries, res) if r not in ('add', 'has')).items()):
        skipped.append({'part': 'outfits', 'label': 'Saved outfits (%s)' % who.capitalize(), 'why': why, 'count': n})
    return out


def _garage(dst, choice, skipped):
    """A garage choice as that save can take it: every add without its spot (spots are one save's own), and without
    what that save has already (a property, an edition car, a car of a model it has, which garage.py would skip)."""
    if not choice:
        return {}
    import garage
    if not isinstance(choice, dict):
        skipped.append({'part': 'garage', 'label': 'Garage', 'why': 'bad_request'})
        return {}
    r = garage.read(dst)
    if r['problem']:
        skipped.append({'part': 'garage', 'label': 'Garage', 'why': r['problem']})
        return {}
    have_props = {p['id'] for p in r['properties'] if p['owned']}
    exp_props = {p['id'] for p in r['properties'] if p['experimental']}
    have_models = {c['model'] for c in r['catalogue'] if c['owned']}
    have_editions = {e['model'] for e in r['editionCars'] if e['owned']}
    exp_editions = {e['model'] for e in r['editionCars'] if e['experimental']}
    hexid = lambda x: ('%08x' % x) if isinstance(x, int) else str(x).lower().replace('0x', '')
    give = []
    for x in ((choice.get('properties') or {}).get('give') or []):
        pid = hexid(x)
        if pid not in have_props and pid not in give:
            give.append(pid)
    adds = []
    for a in choice.get('add') or []:
        if not isinstance(a, dict) or 'model' not in a:
            continue
        if 'standout' in a:
            skipped.append({'part': 'garage', 'label': 'Standout vehicles', 'why': 'standout_needs_spot'})
            continue
        a = {k: v for k, v in a.items() if k != 'spot'}
        m = hexid(a['model'])
        if not a.get('slotModel') and m in (have_editions if a.get('edition') else have_models):
            continue                                            # that save has it: garage.py would skip it (as items do)
        adds.append(a)
    out = {}
    if adds:
        out['add'] = adds
    if give:
        out['properties'] = dict(choice.get('properties') or {}, give=give)
    # the tracker removal (garage.py TRACKER REMOVAL) goes to a save it can still be written to: not one with Randy's
    # mission done, the values in already, or no showroom contact yet. The red-tag repair (untag) and the tracker
    # removal of one car (untrack) and the mods of a parked car (mods) name one save's own cars by record id, so like
    # plates they are not copied, nor are moves (MOVING CARS: one save's cars and spots). A police
    # look needs no experimental since 1.48.0 (PS5-tested)
    if choice.get('tracker') is True:
        if (r.get('tracker') or {}).get('state') == 'available':
            out['tracker'] = True
        else:
            skipped.append({'part': 'garage', 'label': 'Tracker removal', 'why': 'tracker_' + str((r.get('tracker') or {}).get('state'))})
    if out and any(p in exp_props for p in give):
        out['experimental'] = True
    # Keep the opt-in for experimental edition cars and added-car customizations that survive the copy.
    if choice.get('experimental') is True and any(
            (a.get('edition') and hexid(a['model']) in exp_editions)
            or a.get('mods') or a.get('siren') or 'bulletproof' in a for a in adds):
        out['experimental'] = True
    # 1.54.0 (GAME VARIANTS, POLICE SPEC): a car with only a game data record, a police look new in 1.54.0 and the police
    # spec of a model no PS5 has shown it on keep the opt-in they were made with
    if choice.get('experimental') is True and any(_garage_exp_add(garage, a) for a in adds):
        out['experimental'] = True
    return out


def _garage_exp_add(garage, a):
    """True for an add only garage.py's experimental lets in (ScooterBrothers calls, no-record adds, unseen models,
    game data builds, new police looks, police specs)."""
    if a.get('slotModel') or a.get('armed') or a.get('record') == 'none':
        return True
    try:
        mh = int(str(a['model']).lower().replace('0x', ''), 16)
        var = int(str(a['variant']).lower().replace('0x', ''), 16) if a.get('variant') else None
    except (TypeError, ValueError):
        return False
    if a.get('policeSpec') and mh not in garage.POLICE_SPEC_PS5:
        return True
    if var is not None and garage.gpv.BY_KEY.get(var, {}).get('experimental'):
        return True
    if not a.get('edition') and not a.get('police') and not a.get('policeSpec') \
            and garage.MODELS.get(mh, {}).get('tag') == 'garage_unseen' and mh not in garage.SPECIAL_VEHICLES:
        return True
    return not a.get('police') and not a.get('edition') and (garage._donor(mh, False) or {}).get('source') == 'gamedata'


def _fix_inventory(dst, choice, skipped):
    """Only characters whose inventory in dst is actually repairable."""
    if not choice:
        return {}
    if not isinstance(choice, dict) or not isinstance(choice.get('characters'), list):
        skipped.append({'part': 'fixInventory', 'label': 'Inventory repair', 'why': 'bad_request'})
        return {}
    import invrepair
    try:
        rd = invrepair.read(dst)
    except Exception:
        skipped.append({'part': 'fixInventory', 'label': 'Inventory repair', 'why': 'items_layout'})
        return {}
    by_who = {c['key']: c for c in (rd.get('characters') or [])}
    keep = []
    for who in choice['characters']:
        c = by_who.get(who)
        if not c:
            continue
        if c.get('state') == 'repairable':
            keep.append(who)
        elif c.get('state') != 'ok':
            skipped.append({'part': 'fixInventory', 'label': 'Inventory repair (%s)' % who.capitalize(), 'why': c.get('state') or 'refused'})
    return {'characters': keep} if keep else {}


def _remove_items(dst, choice, skipped):
    """Shop cosmetics removal matched to what dst actually holds."""
    if not choice:
        return {}
    if not isinstance(choice, dict) or not isinstance(choice.get('remove'), list):
        skipped.append({'part': 'removeItems', 'label': 'Remove shop cosmetics', 'why': 'bad_request'})
        return {}
    import items
    st = items.removable_status(dst)
    keep = []
    seen = set()
    for e in choice['remove']:
        if not isinstance(e, dict):
            continue
        who = e.get('owner')
        item = str(e.get('item') or '').lower().replace('0x', '')
        info = st.get(who) or {}
        if 'problem' in info:
            skipped.append({'part': 'removeItems', 'label': 'Remove shop cosmetics (%s)' % str(who).capitalize(), 'why': info['problem']})
            continue
        if item in (info.get('items') or []) and (who, item) not in seen:
            seen.add((who, item))
            keep.append({'owner': who, 'item': item})
    return {'remove': keep} if keep else {}


def _remove_clothing(dst, choice, skipped):
    """Owned garment removals matched to garments dst currently offers to remove."""
    if not choice:
        return {}
    if not isinstance(choice, dict):
        skipped.append({'part': 'removeClothing', 'label': 'Remove clothing', 'why': 'bad_request'})
        return {}
    import removeclothes
    st = removeclothes.status(dst)
    out = {}
    all_who = []
    for who in choice.get('all') or []:
        info = st.get(who) or {}
        if 'problem' in info:
            skipped.append({'part': 'removeClothing', 'label': 'Remove clothing (%s)' % str(who).capitalize(), 'why': info['problem']})
        elif info.get('items'):
            all_who.append(who)
    if all_who:
        out['all'] = all_who
    keep = []
    seen = set()
    for e in choice.get('remove') or []:
        if not isinstance(e, dict):
            continue
        who = e.get('owner')
        if who in all_who:
            continue
        item = str(e.get('item') or '').lower().replace('0x', '')
        info = st.get(who) or {}
        if 'problem' in info:
            skipped.append({'part': 'removeClothing', 'label': 'Remove clothing (%s)' % str(who).capitalize(), 'why': info['problem']})
            continue
        if item in (info.get('items') or []) and (who, item) not in seen:
            seen.add((who, item))
            keep.append({'owner': who, 'item': item})
    if keep:
        out['remove'] = keep
    return out


def _try(dst, edits, limit=None):
    """None when savedit.apply takes these edits on that save (and the result stays within `limit` bytes), else the
    refusal's code."""
    try:
        out, _ = savedit.apply(dst, edits)
        if limit is not None and len(out) > limit:
            return 'autosave_too_big'
        return None
    except money.SaveError as e:
        return str(e) or 'refused'
    except Exception as e:                                   # anything else: the part is left out, never the save broken
        return type(e).__name__


def translate(src, dst, edits, limit=None):
    """edits as /api/patch takes them, made on the save `src` (bytes) -> (the same edits for the save `dst`, skipped).
    skipped: [{part, label, why}] for each edit or part left out. limit: the most bytes the result may have (the Autosave's
    savedit.AUTOSAVE_MAX), or None."""
    skipped = []
    out = {'money': _money(src, dst, edits.get('money'), skipped),
           'ammo': _ammo(src, dst, edits.get('ammo'), skipped),
           'stats': _stats(src, dst, edits.get('stats'), skipped)}
    if edits.get('world'):
        out['world'] = copy.deepcopy(edits['world'])
    if edits.get('completion'):
        out['completion'] = copy.deepcopy(edits['completion'])
    fi = _fix_inventory(dst, edits.get('fixInventory'), skipped)
    if fi:
        out['fixInventory'] = fi
    g = _guns(dst, edits.get('guns'), skipped)
    if g:
        out['guns'] = g
    it = _items(dst, edits.get('items'), skipped)
    if it:
        out['items'] = it
    ri = _remove_items(dst, edits.get('removeItems'), skipped)
    if ri:
        out['removeItems'] = ri
    rc = _remove_clothing(dst, edits.get('removeClothing'), skipped)
    if rc:
        out['removeClothing'] = rc
    if edits.get('fixVariants') is True:
        out['fixVariants'] = True
    co = _consumables(dst, edits.get('consumables'), skipped)
    if co:
        out['consumables'] = co
    ma = _missing_ammo(dst, edits.get('missingAmmo'), skipped)
    if ma:
        out['missingAmmo'] = ma
    of = _outfits(dst, edits.get('outfits'), skipped)
    if of:
        out['outfits'] = of
    for key in ('storyHair', 'barber', 'magazineStyles', 'tattoos'):
        if edits.get(key):
            out[key] = copy.deepcopy(edits[key])
    ga = _garage(dst, edits.get('garage'), skipped)
    if ga:
        out['garage'] = ga
    if edits.get('outfitEditor'):
        skipped.append({'part': 'outfitEditor', 'label': 'Outfit editor', 'why': 'save_specific'})
    if edits.get('equip'):
        skipped.append({'part': 'equip', 'label': 'Equip item by hash', 'why': 'save_specific'})
    for c in edits.get('raw') or []:
        skipped.append({'part': 'raw', 'label': _label(c, 'Save data'), 'why': 'raw'})
    if _try(dst, out, limit) is None:
        return out, skipped
    # the gun switches can add hundreds of rows: they go back in last, one by one, where there's room
    switches = {k: out['guns'].pop(k) for k in GUN_SWITCHES if k in out.get('guns', {})}
    if switches and not out['guns']:
        del out['guns']
    # something doesn't fit that save: try each part on its own and leave out the ones it refuses
    single_parts = ('fixInventory', 'guns', 'items', 'removeItems', 'removeClothing', 'fixVariants',
                    'consumables', 'missingAmmo', 'outfits', 'storyHair', 'barber', 'magazineStyles', 'tattoos', 'garage')
    pieces = [('money', i) for i in range(len(out['money']))] + [('ammo', i) for i in range(len(out['ammo']))]
    pieces += [('stats', None)] if out['stats'] else []
    pieces += [('world', k) for k in (out.get('world') or {}) if k != 'relationshipRaiseCap']
    pieces += [('completion', k) for k in (out.get('completion') or {})]
    pieces += [(p, None) for p in single_parts if out.get(p)]
    bad = []
    for part, k in pieces:
        if part in ('money', 'ammo'):
            one = {part: [out[part][k]]}
        elif part == 'world' and k == 'relationship' and out['world'].get('relationshipRaiseCap'):
            one = {'world': {'relationship': out['world']['relationship'], 'relationshipRaiseCap': True}}
        elif part in ('world', 'completion'):
            one = {part: {k: out[part][k]}}
        else:
            one = {part: out[part]}
        why = _try(dst, one, limit)
        if why:
            bad.append((part, k, why))
    for part, k, why in sorted(bad, key=lambda x: (x[0], -(x[1] if isinstance(x[1], int) else 0))):
        if part in ('money', 'ammo'):
            ch = out[part].pop(k)
            skipped.append({'part': part, 'label': _label(ch, part.capitalize()), 'why': why})
        elif part in ('world', 'completion'):
            out[part].pop(k, None)
            if part == 'world' and k == 'relationship':
                out[part].pop('relationshipRaiseCap', None)
            skipped.append({'part': part, 'label': k, 'why': why})
        else:
            out.pop(part, None) if part in single_parts else out.__setitem__(part, [])
            skipped.append({'part': part, 'label': part, 'why': why})
    for part in ('world', 'completion'):
        if part in out and not out[part]:
            out.pop(part)
    if _try(dst, out, limit) is not None:
        raise money.SaveError('copy_failed')
    for k, v in switches.items():
        more = {**out, 'guns': {**out.get('guns', {}), k: v}}
        why = _try(dst, more, limit)
        if why is None:
            out = more
        else:
            skipped.append({'part': 'guns', 'label': GUN_SWITCHES[k], 'why': why})
    return out, skipped


def count(edits):
    """How many changes an edits dict holds, counted the way the page counts them."""
    n = len(edits.get('money') or []) + len(edits.get('ammo') or []) + len(edits.get('stats') or [])
    for k, v in (edits.get('world') or {}).items():
        if k == 'relationshipRaiseCap':
            continue
        elif k == 'charstate' and isinstance(v, dict):
            n += sum(len(sub) if isinstance(sub, dict) else 1 for sub in v.values() if sub)
        elif k == 'worldstate' and isinstance(v, dict):
            n += sum(1 for val in v.values() if val)
        elif k == 'phone' and isinstance(v, dict):
            n += sum(len(sub) for sub in (v.get('jason'), v.get('lucia')) if isinstance(sub, dict))
            n += sum(1 for bk in ('unlockApps', 'unlockGallery', 'unlockMods') if v.get(bk))
        elif k == 'radio' and isinstance(v, dict):
            n += (1 if v.get('unlock') else 0) + (1 if v.get('stations') else 0)
        else:
            n += sum(len(c or {}) for c in v.values()) if k in ('levels', 'growth') and isinstance(v, dict) else \
                len(v or {}) if k in ('lucia', 'jason') and isinstance(v, dict) else 1
    n += len(edits.get('completion') or {})
    g = edits.get('guns') or {}
    n += sum(len(g.get(w) or []) for w in ('lucia', 'jason') if isinstance(g.get(w), list))
    for sub in ('experimental', 'copy', 'legendary', 'remove'):
        n += sum(len(v) for v in (g.get(sub) or {}).values() if isinstance(v, list))
    n += len(g.get('standout')) if isinstance(g.get('standout'), list) else 0
    n += sum(bool(g.get(k)) for k in ('variants', 'mods', 'discover'))   # as the page's armoryCount: named isn't counted
    n += len((edits.get('items') or {}).get('add') or [])
    n += len((edits.get('removeItems') or {}).get('remove') or [])
    rc = edits.get('removeClothing') or {}
    n += len(rc.get('all') or []) + len(rc.get('remove') or [])
    n += 1 if edits.get('fixVariants') is True else 0
    n += len((edits.get('fixInventory') or {}).get('characters') or [])
    n += sum(len(v) for v in (edits.get('consumables') or {}).values() if isinstance(v, (list, dict)))
    n += sum(len(v) for v in (edits.get('missingAmmo') or {}).values() if isinstance(v, list))
    n += sum(len(v) if isinstance(v, list) else                                                         # [ids] | 'all', or
             (len(v.get('add')) if isinstance(v.get('add'), list) else 0) + len(v.get('clear') or [])   # {'add': [ids] | 'all', 'clear': [...]}
             for v in (edits.get('outfits') or {}).values() if isinstance(v, (list, dict)))
    sh = edits.get('storyHair') or {}
    n += sum(1 for v in sh.values() if isinstance(v, dict) and v)
    bb = edits.get('barber') or {}
    n += sum(len(v) for v in bb.values() if isinstance(v, dict))
    ms = edits.get('magazineStyles')
    if ms is True:
        n += 1
    elif isinstance(ms, dict):
        n += len(ms.get('unlock') or []) if isinstance(ms.get('unlock'), list) else (1 if ms.get('unlock') else 0)
    tt = edits.get('tattoos') or {}
    n += len(tt.get('add') or []) + len(tt.get('remove') or [])
    ga = edits.get('garage') or {}
    n += len(ga.get('add') or []) + len((ga.get('properties') or {}).get('give') or []) + len(ga.get('plates') or []) + (ga.get('tracker') is True)
    n += sum(len(u.get('add') or []) for u in (ga.get('upgrades') or []) if isinstance(u, dict))
    n += sum(len(m.get('set') or {}) for m in (ga.get('mods') or []) if isinstance(m, dict))
    n += len(ga.get('sirens') or []) + len(ga.get('policeKit') or []) + len(ga.get('owners') or []) + len(ga.get('moves') or []) + len(ga.get('specs') or []) + len(ga.get('drives') or []) + len(ga.get('stance') or []) + len(ga.get('fuel') or []) + len(ga.get('trunks') or [])
    nw = edits.get('npcWear') or {}
    n += sum(len(nw[w].get('kits') or []) for w in ('lucia', 'jason') if isinstance(nw.get(w), dict))
    ec = edits.get('eyeColour') or {}
    n += sum(1 for w in ('lucia', 'jason') if isinstance(ec.get(w), dict) and ec[w].get('kit'))
    return n
