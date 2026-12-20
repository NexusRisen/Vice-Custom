"""consumables: official GTA VI pocket consumables (Zombix, Adrenaline, Cigarettes, Macizo Cigar, Driip Vape,
Coke Baggie, Joint, Vitality Manifestick, Pure Manifestick + 5 experimental items), maxing and custom 0..max edits."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth
import consumables as C
import featurelib as fl
import guns
import money as M
import savedit

J = M.joaat
ZOMBIX = J('consumable_pocket_pills_001')
ADRENALINE = J('consumable_pocket_bullshark_001')
CIGARETTES = J('consumable_pocket_cigarettes_001')
CIGAR = J('consumable_pocket_cigars_001')
VAPE = J('consumable_pocket_vape_001')
COKE = 0x86c4f67d
JOINT = J('consumable_pocket_weed_420')
TRAUMA = J('consumable_pocket_trauma_kit_001')
CARD = 0x137c39e6                                                  # Wyman Tow Service Card (non-consumable pocket item)
HIGH = 0x5eed0001
SP = (HIGH << 32) | 1


def col(kind, vals):
    return {'$content': kind, '$data': vals} if vals else {'$content': kind}


def inventory(who, pocket, extra=()):
    n = 0 if who == 'lucia' else 1
    root = (HIGH << 32) | (10 + n)
    base = 100 + 50 * n
    parents = [SP, root]
    main = [(SP, 0, J('sp_player'), J('slotid_none'), 1), ((HIGH << 32) | base, 1, J('weapon_container'), J('slotid_weapon_container'), 1),
            ((HIGH << 32) | (base + 1), 1, J('ammo_pistol'), J('slotid_ammo'), 40)]
    for k, (item, qty) in enumerate(pocket.items()):
        main.append(((HIGH << 32) | (base + 2 + k), 1, item, J('slotid_pocket'), qty))
    for k, (item, slot, qty, under) in enumerate(extra):
        main.append(((HIGH << 32) | (base + 20 + k), 0 if under == 'sp' else 1, item, slot, qty))
    chars = [(root, 0, J('character'), J('slotid_character_%d' % n), 1)]

    def lst(rows, cols):
        g = [r[0] - (1 << 64) if r[0] >= 1 << 63 else r[0] for r in rows]
        out = {M.K_GUID: col('int64_array', g), M.K_PARENT: col('int_array', [r[1] for r in rows]),
               M.K_ITEM: col('int_array', [r[2] for r in rows]), M.K_SLOT: col('int_array', [r[3] for r in rows]),
               M.K_QTY: col('int64_array', [r[4] for r in rows]), M.K_FLAG: [False] * len(rows)}
        for k in cols:
            out[k] = col('int_array', []) if k not in guns.BOOL_COLUMNS else []
        return out
    weapons = lst([], guns.WEAPON_COLUMNS[6:])
    inv = {guns.K_INV_ID: guns.INVENTORY_ID[who] - (1 << 32), M.K_MAIN: lst(main, ()), M.K_SUBLISTS[0]: lst([], ()),
           M.K_SUBLISTS[1]: weapons, M.K_SUBLISTS[2]: lst([], ('$0x9dac6294',)), M.K_SUBLISTS[3]: lst(chars, ()),
           M.K_ITEMS: col('int_array', [(k << 4) | 1 for k in range(len(main))] + [5]),
           M.K_PARENTS: col('int64_array', [p - (1 << 64) if p >= 1 << 63 else p for p in parents]), guns.K_HISTORY: []}
    return inv


def save(lucia, jason, lucia_extra=(), jason_extra=()):
    invs = [inventory('lucia', lucia, lucia_extra), inventory('jason', jason, jason_extra)]
    inv_txt = synth.code_section(M.SEC_INV, {guns.K_INVS: invs, '$0x3521b964': 1})
    return synth.container([(M.SEC_INV, inv_txt), (M.SEC_STAT, synth.stats_section([('int32', 'numused', 'adrenaline', 'story000', 4)]))])


def state(b):
    return {c['key']: {x['key']: (x['value'], x['state']) for x in c['consumables']} for c in C.read(b)['characters']}


def main_rows(b, n):
    inv = fl.payload(fl.Save(b).text(M.SEC_INV), M.SEC_INV)[guns.K_INVS][n]
    m = inv[M.K_MAIN]
    data = lambda k: m[k] if isinstance(m[k], list) else m[k].get('$data', [])
    return list(zip(*(data(k) for k in guns.MAIN_COLUMNS))), inv


class Read(unittest.TestCase):
    def test_states_and_ingame_names(self):
        b = save({ZOMBIX: 2, CIGARETTES: 40, CIGAR: 9, COKE: 1}, {ADRENALINE: 3})
        r = C.read(b)
        self.assertEqual([x['max'] for x in r['characters'][0]['consumables']], [5, 3, 40, 3, 3, 5, 3, 10, 10])
        self.assertEqual([x['label'] for x in r['characters'][0]['consumables']],
                         ['Zombix', 'Adrenaline', 'Cigarettes', 'Macizo Cigar', 'Driip Vape', 'Coke Baggie',
                          'Joint', 'Vitality Manifestick', 'Pure Manifestick'])
        self.assertEqual([x['label'] for x in r['characters'][0]['experimental']],
                         ['Trauma Kit', 'First Aid Kit', 'Energy Bar', 'Veterinary Pills', 'Pet Snacks x10'])
        st = state(b)
        self.assertEqual(st['lucia']['zombix'], (2, 'raise'))
        self.assertEqual(st['lucia']['coke'], (1, 'raise'))
        self.assertEqual(st['lucia']['cigar'], (9, 'over'))
        self.assertEqual(st['jason']['adrenaline'], (3, 'full'))
        self.assertEqual(r['characters'][0]['items'], 8)
        self.assertEqual(r['itemMax'], 5328)


class Apply(unittest.TestCase):
    def setUp(self):
        self.b = save({ZOMBIX: 2, CARD: 1}, {ADRENALINE: 1, CIGARETTES: 40})

    def test_all_proven_only(self):
        out, log = savedit.apply(self.b, {'consumables': {'lucia': 'all', 'jason': 'all'}})
        most = {key: m for key, _, m in C.CONSUMABLES}
        self.assertEqual(state(out), {w: {k: (m, 'full') for k, m in most.items()} for w in ('lucia', 'jason')})
        # Experimental items are never included in 'all'
        r = C.read(out)
        for ch in r['characters']:
            self.assertTrue(all(x['value'] == 0 for x in ch['experimental']))
        again, log2 = savedit.apply(out, {'consumables': {'lucia': 'all', 'jason': 'all'}})
        self.assertEqual((again, log2), (out, []))
        self.assertEqual(savedit.apply(self.b, {'consumables': {'lucia': 'all', 'jason': 'all'}})[0], out)

    def test_custom_quantities_including_zero_drop_and_experimental(self):
        out, log = C.apply(self.b, {'lucia': {fl.hexid(ZOMBIX): 0, fl.hexid(COKE): 4, fl.hexid(TRAUMA): 7},
                                    'jason': {fl.hexid(CIGARETTES): 12, fl.hexid(JOINT): 2}})
        st = state(out)
        self.assertEqual(st['lucia']['zombix'], (0, 'add'))
        self.assertEqual(st['lucia']['coke'], (4, 'raise'))
        self.assertEqual(st['jason']['cigarettes'], (12, 'raise'))
        self.assertEqual(st['jason']['joint'], (2, 'raise'))
        exp_lucia = {x['key']: x['value'] for x in C.read(out)['characters'][0]['experimental']}
        self.assertEqual(exp_lucia['trauma_kit'], 7)
        # Re-applying the same custom map is a no-op
        self.assertEqual(C.apply(out, {'lucia': {fl.hexid(ZOMBIX): 0, fl.hexid(COKE): 4, fl.hexid(TRAUMA): 7}}), (out, []))

    def test_rows(self):
        out, _ = C.apply(self.b, {'lucia': [fl.hexid(ZOMBIX), fl.hexid(CIGARETTES)]})
        old, oinv = main_rows(self.b, 0)
        new, ninv = main_rows(out, 0)
        self.assertEqual(len(new), len(old) + 1)
        for o, n in zip(old, new):
            self.assertEqual(n, o[:4] + (5,) + o[5:] if o[2] == ZOMBIX else o)
        g, p, item, slot, qty, eq = new[-1]
        parents = ninv[M.K_PARENTS]['$data']
        self.assertEqual((item, slot, qty, eq), (CIGARETTES, J('slotid_pocket'), 40, False))
        self.assertEqual(parents[p] & ((1 << 64) - 1), (HIGH << 32) | 10)
        self.assertEqual((g & ((1 << 64) - 1)) >> 32, HIGH)
        self.assertEqual(ninv[M.K_ITEMS]['$data'], oinv[M.K_ITEMS]['$data'] + [(len(old) << 4) | 1])
        self.assertEqual(ninv[M.K_PARENTS], oinv[M.K_PARENTS])
        self.assertEqual(main_rows(out, 1), main_rows(self.b, 1))
        s0, s1 = synth.sections(self.b), synth.sections(out)
        self.assertEqual(s0[M.SEC_STAT], s1[M.SEC_STAT])
        self.assertEqual(state(out)['lucia']['adrenaline'], (0, 'add'))

    def test_nothing_to_do(self):
        b = save({ADRENALINE: 3, ZOMBIX: 7}, {})
        self.assertEqual(C.apply(b, {'lucia': [fl.hexid(ADRENALINE), fl.hexid(ZOMBIX)]}), (b, []))
        self.assertEqual(C.apply(b, {'lucia': [], 'jason': []}), (b, []))

    def test_refusals(self):
        def code(fn):
            with self.assertRaises(fl.FeatureError) as e:
                fn()
            return str(e.exception)
        b = self.b
        self.assertEqual(code(lambda: C.apply(b, {'lucia': [fl.hexid(CARD)]})), 'not_offered')
        self.assertEqual(code(lambda: C.apply(b, {'lucia': {fl.hexid(CARD): 1}})), 'not_offered')
        for bad in ({'lucia': 'some'}, {'lucia': ['xyz']}, {'franklin': 'all'}, ['lucia'], {'lucia': [11]},
                    {'lucia': {fl.hexid(ZOMBIX): -1}}, {'lucia': {fl.hexid(ZOMBIX): 6}}, {'lucia': {fl.hexid(ZOMBIX): True}}):
            self.assertEqual(code(lambda: C.apply(b, bad)), 'bad_request', bad)
        two = save({ZOMBIX: 2}, {}, lucia_extra=[(ZOMBIX, J('slotid_pocket'), 1, 'root')])
        self.assertEqual(code(lambda: C.apply(two, {'lucia': 'all'})), 'consumables_layout')
        self.assertEqual(C.read(two)['characters'][0]['problem'], 'consumables_layout')
        other = save({}, {}, lucia_extra=[(ZOMBIX, J('slotid_pocket'), 1, 'sp')])
        self.assertEqual(code(lambda: C.apply(other, {'lucia': 'all'})), 'consumables_layout')
        zero = save({ZOMBIX: 0}, {})
        self.assertEqual(code(lambda: C.apply(zero, {'lucia': 'all'})), 'consumables_layout')
        kept = save({}, {}, lucia_extra=[(ZOMBIX, J('slotid_safehouse_storage'), 4, 'sp')])
        self.assertEqual(state(kept)['lucia']['zombix'], (0, 'add'))
        saved = C.ITEM_MAX
        try:
            C.ITEM_MAX = C.read(b)['characters'][0]['items']
            self.assertEqual(code(lambda: C.apply(b, {'lucia': [fl.hexid(ADRENALINE)]})), 'item_limit')
            self.assertEqual(C.apply(b, {'lucia': [fl.hexid(ZOMBIX)]})[1][0]['to'], 5)
        finally:
            C.ITEM_MAX = saved
        s = fl.Save(b)
        t = s.text(M.SEC_INV)
        i = t.index(b'"$data":[1,', t.index(b'"%s":' % M.K_ITEMS.encode()))
        s.set_text(M.SEC_INV, t[:i] + b'"$data":[513,' + t[i + len(b'"$data":[1,'):])
        self.assertEqual(code(lambda: C.apply(s.build(), {'lucia': 'all'})), 'inventory_damaged')
        with self.assertRaises(savedit.SaveError):
            savedit.apply(b, {'consumables': {'lucia': [fl.hexid(CARD)]}})


if __name__ == '__main__':
    unittest.main()
