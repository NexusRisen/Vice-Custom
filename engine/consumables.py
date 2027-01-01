# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Lucia's and Jason's pocket consumables (Vice Custom feature module, shown on Guns, ammo & items).

WHERE THEY ARE (inventory section d3f59a5e, Lucia's inventory 0 and Jason's inventory 1)
  A consumable a character carries is one main-list row at slotid_pocket under the character's own `character` row
  (list 5, slotid_character_0 or _1): ItemIds the item, Quantities how many, EquippedFlags false. Buying more raises that
  row's quantity in place (the game keeps its GUID), and a consumable that is used up has no row. No game-written save
  has two rows of one consumable for a character, or a row holding 0. The same pocket slot holds collectible cards and
  other items, which this never touches.

PROVEN POCKET CONSUMABLES (CONSUMABLES below, official GTA VI in-game names from catalog_sp / items.tsv)
  * Zombix (consumable_pocket_pills_001, 0x2d06662e): pouch holds 5 (health pills)
  * Adrenaline (consumable_pocket_bullshark_001, 0x11b52f05): pouch holds 3 (orange vial)
  * Cigarettes (consumable_pocket_cigarettes_001, 0x3c9c3511): pouch holds 40
  * Macizo Cigar (consumable_pocket_cigars_001, 0x2c9435b6): pouch holds 3
  * Driip Vape (consumable_pocket_vape_001, 0xdbeca8c0): pouch holds 3
  * Coke Baggie (0x86c4f67d): pouch holds 5
  * Joint (consumable_pocket_weed_420, 0xa1de5a95): pouch holds 3
  * Vitality Manifestick (consumable_pocket_manifestick_001, 0x06210773): pouch holds 10
  * Pure Manifestick (consumable_pocket_manifestick_002, 0x38586be1): pouch holds 10

EXPERIMENTAL POCKET CONSUMABLES (EXPERIMENTAL below; never included in 'all')
  * Trauma Kit (consumable_pocket_trauma_kit_001, 0x5d2bdb2e): max 10
  * First Aid Kit (consumable_pocket_first_aid_kit_001, 0xd2801c3f): max 10
  * Energy Bar (consumable_pocket_health_bar_001, 0x71368dcf): max 10
  * Veterinary Pills (consumable_pocket_vet_pills_001, 0xa6d437af): max 2
  * Pet Snacks x10 (consumable_pocket_petsnack_001, 0x98c9086d): max 10

WHAT IT CHANGES (the inventory section only: no stat, no money, no other row)
  choice accepts per character ('lucia', 'jason'):
  * 'all': raises or adds every proven consumable in CONSUMABLES to its pouch limit (never experimental; rows already
    at or above the limit are left as they are).
  * [hex_id, ...]: raises or adds those specific consumables (proven or experimental) to their pouch limit.
  * {hex_id: qty, ...}: sets exact quantities 0..max (0 removes an existing leaf pocket row cleanly via items._drop_edit;
    1..max updates Quantities in place or appends a new pocket row when missing).
"""
import featurelib as fl
import guns
import itemnames
import items
import money

FEATURE = 'consumables'
SEC = money.SEC_INV
J = money.joaat
M32 = fl.M32
Q = money.K_QTY
POCKET = J('slotid_pocket')
CHARACTERS, NTH, NAME = guns.CHARACTERS, guns.NTH, guns.NAME
ITEM_LIMIT, ITEM_MAX = money.ITEM_LIMIT, money.ITEM_MAX

# (key, hash, pouch max) using official GTA VI in-game names and catalog_sp pouch limits
CONSUMABLES = (
    ('zombix', J('consumable_pocket_pills_001'), 5),
    ('adrenaline', J('consumable_pocket_bullshark_001'), 3),
    ('cigarettes', J('consumable_pocket_cigarettes_001'), 40),
    ('cigar', J('consumable_pocket_cigars_001'), 3),
    ('vape', J('consumable_pocket_vape_001'), 3),
    ('coke', 0x86c4f67d, 5),
    ('joint', J('consumable_pocket_weed_420'), 3),
    ('manifestick', J('consumable_pocket_manifestick_001'), 10),
    ('manifestick_pure', J('consumable_pocket_manifestick_002'), 10),
)

# Pocket items in catalog_sp never seen in game-only saves (plus Ammo Pack, Explosives Pack & Parachute from PR #1036); never included in 'all'
EXPERIMENTAL = (
    ('trauma_kit', J('consumable_pocket_trauma_kit_001'), 10),
    ('first_aid_kit', J('consumable_pocket_first_aid_kit_001'), 10),
    ('energy_bar', J('consumable_pocket_health_bar_001'), 10),
    ('vet_pills', J('consumable_pocket_vet_pills_001'), 2),
    ('pet_snacks', J('consumable_pocket_petsnack_001'), 10),
    ('ammo_pack', J('consumable_pocket_ammo_bag_001'), 3),
    ('explosives_pack', J('consumable_pocket_explosives_bag_001'), 3),
    ('parachute', J('tool_parachute_backpack'), 1),
)
SLOT = {J('tool_parachute_backpack'): J('slotid_tool')}

ALL_CONSUMABLES = CONSUMABLES + EXPERIMENTAL
ORDER = [h for _, h, _ in CONSUMABLES]
ALL_ORDER = [h for _, h, _ in ALL_CONSUMABLES]
MOST = {h: most for _, h, most in ALL_CONSUMABLES}
PROVEN_IDS = frozenset(ORDER)
EXPERIMENTAL_IDS = frozenset(h for _, h, _ in EXPERIMENTAL)

RAW_NAME = {
    J('consumable_pocket_pills_001'): 'consumable_pocket_pills_001',
    J('consumable_pocket_bullshark_001'): 'consumable_pocket_bullshark_001',
    J('consumable_pocket_cigarettes_001'): 'consumable_pocket_cigarettes_001',
    J('consumable_pocket_cigars_001'): 'consumable_pocket_cigars_001',
    J('consumable_pocket_vape_001'): 'consumable_pocket_vape_001',
    0x86c4f67d: '0x86c4f67d',
    J('consumable_pocket_weed_420'): 'consumable_pocket_weed_420',
    J('consumable_pocket_manifestick_001'): 'consumable_pocket_manifestick_001',
    J('consumable_pocket_manifestick_002'): 'consumable_pocket_manifestick_002',
    J('consumable_pocket_trauma_kit_001'): 'consumable_pocket_trauma_kit_001',
    J('consumable_pocket_first_aid_kit_001'): 'consumable_pocket_first_aid_kit_001',
    J('consumable_pocket_health_bar_001'): 'consumable_pocket_health_bar_001',
    J('consumable_pocket_vet_pills_001'): 'consumable_pocket_vet_pills_001',
    J('consumable_pocket_petsnack_001'): 'consumable_pocket_petsnack_001',
    J('consumable_pocket_ammo_bag_001'): 'consumable_pocket_ammo_bag_001',
    J('consumable_pocket_explosives_bag_001'): 'consumable_pocket_explosives_bag_001',
    J('tool_parachute_backpack'): 'tool_parachute_backpack',
}

# Official GTA VI in-game display names
LABEL = {
    J('consumable_pocket_pills_001'): itemnames.ITEM_LABELS.get(J('consumable_pocket_pills_001'), 'Zombix'),
    J('consumable_pocket_bullshark_001'): itemnames.ITEM_LABELS.get(J('consumable_pocket_bullshark_001'), 'Adrenaline'),
    J('consumable_pocket_cigarettes_001'): itemnames.ITEM_LABELS.get(J('consumable_pocket_cigarettes_001'), 'Cigarettes'),
    J('consumable_pocket_cigars_001'): itemnames.ITEM_LABELS.get(J('consumable_pocket_cigars_001'), 'Macizo Cigar'),
    J('consumable_pocket_vape_001'): itemnames.ITEM_LABELS.get(J('consumable_pocket_vape_001'), 'Driip Vape'),
    0x86c4f67d: 'Coke Baggie',
    J('consumable_pocket_weed_420'): itemnames.ITEM_LABELS.get(J('consumable_pocket_weed_420'), 'Joint'),
    J('consumable_pocket_manifestick_001'): itemnames.ITEM_LABELS.get(J('consumable_pocket_manifestick_001'), 'Vitality Manifestick'),
    J('consumable_pocket_manifestick_002'): itemnames.ITEM_LABELS.get(J('consumable_pocket_manifestick_002'), 'Pure Manifestick'),
    J('consumable_pocket_trauma_kit_001'): 'Trauma Kit',
    J('consumable_pocket_first_aid_kit_001'): 'First Aid Kit',
    J('consumable_pocket_health_bar_001'): 'Energy Bar',
    J('consumable_pocket_vet_pills_001'): 'Veterinary Pills',
    J('consumable_pocket_petsnack_001'): 'Pet Snacks x10',
    J('consumable_pocket_ammo_bag_001'): itemnames.ITEM_LABELS.get(J('consumable_pocket_ammo_bag_001'), 'Ammo Pack'),
    J('consumable_pocket_explosives_bag_001'): itemnames.ITEM_LABELS.get(J('consumable_pocket_explosives_bag_001'), 'Explosives Pack'),
    J('tool_parachute_backpack'): itemnames.ITEM_LABELS.get(J('tool_parachute_backpack'), 'Parachute'),
}

# Short helper subtitles where colloquial names differ from the in-game brand name
HINT = {
    J('consumable_pocket_pills_001'): 'Health pills',
    J('consumable_pocket_bullshark_001'): 'Orange vial',
    J('consumable_pocket_manifestick_001'): 'Health booster',
    J('consumable_pocket_manifestick_002'): 'Focus booster',
}


class _State:
    """One character's inventory, checked with guns._view's rules, and the pocket rows of its consumables."""

    def __init__(self, inv, who):
        try:
            self.view = guns._view(inv, who)
        except fl.FeatureError as e:
            raise fl.FeatureError('consumables_layout' if str(e) == 'guns_layout' else str(e)) from e
        qty = guns._column(inv[money.K_MAIN][Q], False)
        self.rows = {}                                           # item -> {'pos', 'guid', 'qty'}
        for r in self.view['rows']:
            if r['item'] not in MOST or r['slot'] != SLOT.get(r['item'], POCKET):
                continue                                         # other items, and a consumable kept elsewhere (the safehouse)
            if r['list'] != 1 or r['parent_guid'] != self.view['root'] or r['item'] in self.rows or qty[r['pos']] < 1:
                raise fl.FeatureError('consumables_layout')
            self.rows[r['item']] = {'pos': r['pos'], 'guid': r['guid'], 'qty': qty[r['pos']]}

    def value(self, h):
        row = self.rows.get(h)
        return row['qty'] if row else 0


# ---------------------------------------------------------------- read
def _entry(st, key, h, most, exp=False):
    v = st.value(h)
    state = 'add' if h not in st.rows else 'raise' if v < most else 'full' if v == most else 'over'
    out = {'id': fl.hexid(h), 'key': key, 'name': RAW_NAME.get(h, fl.hexid(h)), 'label': LABEL[h],
           'value': v, 'max': most, 'state': state, 'experimental': exp}
    if h in HINT:
        out['hint'] = HINT[h]
    return out


def read(b):
    """Each character's consumables for the page (GET /api/slot's 'consumables'): how many it carries ('value', 0 without
    a row), the pouch limit ('max'), what Max does ('state': 'add', 'raise', 'full', 'over'), and experimental items."""
    t = fl.Save(b).text(SEC)
    try:
        _, invs = guns._inventories(t)
    except (fl.FeatureError, ValueError, KeyError, TypeError):
        invs = None
    chars = []
    for who, name, nth in CHARACTERS:
        c = {'key': who, 'name': name, 'problem': None, 'items': None, 'itemsFree': None,
             'consumables': [], 'experimental': []}
        try:
            if invs is None:
                raise fl.FeatureError('consumables_layout')
            st = _State(invs[nth], who)
        except fl.FeatureError as e:
            c['problem'] = str(e)
            chars.append(c)
            continue
        c['items'] = len(st.view['items'])
        c['itemsFree'] = max(0, ITEM_MAX - c['items'])
        for key, h, most in CONSUMABLES:
            c['consumables'].append(_entry(st, key, h, most, exp=False))
        for key, h, most in EXPERIMENTAL:
            c['experimental'].append(_entry(st, key, h, most, exp=True))
        chars.append(c)
    return {'feature': FEATURE, 'characters': chars, 'itemLimit': ITEM_LIMIT, 'itemMax': ITEM_MAX, 'risk': 'experimental'}


# ---------------------------------------------------------------- apply
def _choice(choice):
    """{who: [(h, target_qty, mode)]} where mode is 'max' (only raise/add up to target) or 'set' (exact 0..max).
    Accepts {'lucia': 'all' | [hex_ids] | {hex_id: int_qty}, 'jason': ...}."""
    if not isinstance(choice, dict) or set(choice) - set(NTH):
        raise fl.FeatureError('bad_request')
    out = {}
    for who in NTH:
        want = choice.get(who)
        if want is None:
            continue
        if want == 'all':
            out[who] = [(h, MOST[h], 'max') for h in ORDER]
            continue
        if isinstance(want, list):
            ids = {items._hex(x) for x in want}
            if ids - set(MOST):
                raise fl.FeatureError('not_offered')
            out[who] = [(h, MOST[h], 'max') for h in ALL_ORDER if h in ids]
            continue
        if isinstance(want, dict):
            parsed = {}
            for raw_id, qty in want.items():
                h = items._hex(raw_id)
                if h not in MOST:
                    raise fl.FeatureError('not_offered')
                if not isinstance(qty, int) or isinstance(qty, bool) or qty < 0 or qty > MOST[h]:
                    raise fl.FeatureError('bad_request')
                parsed[h] = qty
            out[who] = [(h, parsed[h], 'set') for h in ALL_ORDER if h in parsed]
            continue
        raise fl.FeatureError('bad_request')
    return out


class _NewRows:
    """The rows a character gets, in the form items._layout takes: one pocket row per consumable added."""

    def __init__(self, st, add):
        self.rows = [{'list': 1, 'item': h, 'slot': SLOT.get(h, POCKET), 'parent': ('old', st.view['root']), 'qty': q, 'eq': False,
                      'extra': {}} for h, q in add]


def _guids(invs):
    """Next console GUID, matching items.apply."""
    high, used, low = items._console(invs)
    at = [low]

    def next_guid():
        while True:
            at[0] += 1
            if at[0] > M32:
                raise fl.FeatureError('guid_overflow')
            u = (high << 32) | at[0]
            if u not in used:
                used.add(u)
                return items._signed(u)
    return next_guid


def _set_quantities(t, nth, changes):
    """Set Quantities of the nth inventory's main list in place: changes {row: (old, new)}, each old value checked."""
    s0, _ = fl.walk(t, fl.CODE, fl.key(SEC), guns.K_INVS)
    a, _ = fl.elements(t, s0)[nth]
    ms, _ = fl.member(t, a, money.K_MAIN)
    qs, _ = fl.member(t, ms, Q)
    span, toks = fl.typed_values(t, qs)
    if span is None:
        raise fl.FeatureError('consumables_layout')
    for pos, (old, new) in changes.items():
        if not 0 <= pos < len(toks) or toks[pos] != b'%d' % old:
            raise fl.FeatureError('verify_failed')
        toks[pos] = b'%d' % new
    return t[:span[0]] + b','.join(toks) + t[span[1]:]


def _only_quantities(old_inv, new_inv, changes):
    """The inventory after the quantities are set: the old one with exactly those Quantities changed."""
    if list(new_inv) != list(old_inv) or any(new_inv[k] != old_inv[k] for k in old_inv if k != money.K_MAIN):
        raise fl.FeatureError('verify_failed')
    om, nm = old_inv[money.K_MAIN], new_inv[money.K_MAIN]
    if list(nm) != list(om) or any(nm[k] != om[k] for k in om if k != Q) or nm[Q].get('$content') != om[Q].get('$content'):
        raise fl.FeatureError('verify_failed')
    ov, nv = guns._column(om[Q], False), guns._column(nm[Q], False)
    if len(nv) != len(ov) or any(nv[i] != (changes[i][1] if i in changes else ov[i]) for i in range(len(ov))):
        raise fl.FeatureError('verify_failed')


def apply(b, choice):
    """choice: {'lucia': 'all' | [hex_ids] | {hex_id: 0..max}, 'jason': ...} -> (new bytes, log)."""
    want = _choice(choice)
    if not any(want.values()):
        return b, []
    s = fl.Save(b)
    t = s.text(SEC)
    top, invs = guns._inventories(t)
    plans = {}
    for who, wanted in want.items():
        st = _State(invs[NTH[who]], who)
        change_, add_, drop_ = {}, [], []                        # change_: pos -> (old, new), add_: [(h, q)], drop_: [h]
        expect = {}                                              # h -> final qty expected
        for h, target, mode in wanted:
            cur = st.value(h)
            if mode == 'max':
                if h not in st.rows:
                    add_.append((h, target))
                    expect[h] = target
                elif cur < target:
                    change_[st.rows[h]['pos']] = (cur, target)
                    expect[h] = target
                else:
                    expect[h] = cur
            else:
                if target == 0:
                    if h in st.rows:
                        guid = st.rows[h]['guid']
                        if any(r['parent_guid'] == guid for r in st.view['rows']):
                            raise fl.FeatureError('consumables_layout')
                        drop_.append(h)
                    expect[h] = 0
                elif h not in st.rows:
                    add_.append((h, target))
                    expect[h] = target
                elif cur != target:
                    change_[st.rows[h]['pos']] = (cur, target)
                    expect[h] = target
                else:
                    expect[h] = cur
        if change_ or add_ or drop_:
            if not money.bypass_active() and len(st.view['items']) - len(drop_) + len(add_) > ITEM_MAX:
                raise fl.FeatureError('item_limit')
            plans[who] = (st, change_, add_, drop_, expect)
    if not plans:
        return b, []

    # 1. update Quantities in place for existing rows that stay
    t1 = t
    for who, (_, change_, _, _, _) in plans.items():
        if change_:
            t1 = _set_quantities(t1, NTH[who], change_)
    top1, invs1 = guns._inventories(t1)
    if len(invs1) != len(invs) or {k: v for k, v in top1.items() if k != guns.K_INVS} != {k: v for k, v in top.items() if k != guns.K_INVS}:
        raise fl.FeatureError('verify_failed')
    for i, (a, z) in enumerate(zip(invs, invs1)):
        who = next((w for w in plans if NTH[w] == i), None)
        if who is None:
            if a != z:
                raise fl.FeatureError('verify_failed')
        else:
            _only_quantities(a, z, plans[who][1])

    # 2. drop rows set to 0 via items._drop_edit (Jason first so Lucia offsets stay intact)
    t_mid = t1
    dropped = {}
    for who in sorted(plans, key=lambda w: -NTH[w]):
        st, _, _, drop_, _ = plans[who]
        if not drop_:
            continue
        nth = NTH[who]
        drop_pos = {st.rows[h]['pos'] for h in drop_}
        drop_guids = {st.rows[h]['guid'] for h in drop_}
        rem_parents = {r['parent'] for r in st.view['rows'] if r['guid'] not in drop_guids}
        parent_drop = {idx for idx in range(len(st.view['parents'])) if idx not in rem_parents}
        drop_spec = {1: drop_pos}
        t_mid = items._drop_edit(t_mid, nth, invs1[nth], drop_spec, parent_drop)
        dropped[who] = (drop_spec, parent_drop)
    top_mid, invs_mid = guns._inventories(t_mid)
    if len(invs_mid) != len(invs) or {k: v for k, v in top_mid.items() if k != guns.K_INVS} != {k: v for k, v in top.items() if k != guns.K_INVS}:
        raise fl.FeatureError('verify_failed')
    for i, (a, z) in enumerate(zip(invs1, invs_mid)):
        who = next((w for w in plans if NTH[w] == i), None)
        if who in dropped:
            drop_spec, parent_drop = dropped[who]
            exp = items._expected_after_drop(a, drop_spec, parent_drop)
            if z != exp or list(z) != list(exp):
                raise fl.FeatureError('verify_failed')
        elif a != z:
            raise fl.FeatureError('verify_failed')

    # 3. append new rows column by column (Lucia's GUIDs first, then Jason's)
    laid, t2 = {}, t_mid
    try:
        next_guid = _guids(invs_mid)
        for who in sorted(plans, key=lambda w: NTH[w]):
            _, _, add_, _, _ = plans[who]
            if add_:
                st_now = _State(invs_mid[NTH[who]], who)
                laid[who] = items._layout(_NewRows(st_now, add_), invs_mid[NTH[who]], next_guid)
        for who in sorted(laid, key=lambda w: -NTH[w]):
            values, new_parents, new_items, _ = laid[who]
            t2 = items._edit(t2, NTH[who], invs_mid[NTH[who]], values, new_parents, new_items, [])
    except fl.FeatureError as e:
        raise fl.FeatureError('consumables_layout' if str(e) == 'items_layout' else str(e)) from e

    # 4. verify every inventory and log every changed consumable
    top2, invs2 = guns._inventories(t2)
    if len(invs2) != len(invs) or {k: v for k, v in top2.items() if k != guns.K_INVS} != {k: v for k, v in top.items() if k != guns.K_INVS}:
        raise fl.FeatureError('verify_failed')
    log = []
    for i, (a, z) in enumerate(zip(invs_mid, invs2)):
        who = next((w for w in plans if NTH[w] == i), None)
        if who is None:
            if a != z or invs[i] != z:
                raise fl.FeatureError('verify_failed')
            continue
        st, _, add_, drop_, expect = plans[who]
        if who in laid:
            values, new_parents, new_items, _ = laid[who]
            items._verify(a, z, who, values, new_parents, new_items, [], None)
        elif a != z:
            raise fl.FeatureError('verify_failed')
        after = _State(z, who)
        for h, want_q in expect.items():
            if after.value(h) != want_q:
                raise fl.FeatureError('verify_failed')
        add_set = {h for h, _ in add_}
        drop_set = set(drop_)
        n_before = len(st.view['items'])
        n_after = len(after.view['items'])
        for h, _, _ in want[who]:
            before_q, after_q = st.value(h), after.value(h)
            if before_q != after_q:
                log.append({'what': 'consumables', 'label': '%s (%s)' % (LABEL[h], NAME[who]), 'from': before_q,
                            'to': after_q, 'character': who, 'item': fl.hexid(h), 'added': h in add_set,
                            'removed': h in drop_set, 'items': [n_before, n_after]})
    s.set_text(SEC, t2)
    return s.build(), log
