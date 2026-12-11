# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Unit and round-trip tests for the Garage Trunk Editor (capacity, stash bags, safety guards, and native trunks)."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import test_garage_upgrades as tu
import featurelib as fl
import garage
import garagetrunks as gtr


class TrunkCatalogTests(unittest.TestCase):
    def test_catalog_limits_and_verified_fence_values(self):
        self.assertEqual(garage.TRUNK_QTY_MAX, 99)
        self.assertEqual(garage.TRUNK_CATALOG['qtyMax'], 99)
        self.assertEqual(garage.TRUNK_CATALOG['sizes'], [0, 2, 4, 6, 10])

        by_comm = {c['id']: c for c in garage.TRUNK_CATALOG['commodities']}
        t5 = by_comm['faef2a6a']
        coke = by_comm['e60d02f5']
        self.assertEqual(t5['label'], 'Marked Bills T5')
        self.assertEqual(t5['unitValue'], 180)
        self.assertEqual(t5['unitValue'] * garage.TRUNK_QTY_MAX, 17820)
        self.assertEqual(coke['label'], 'Cocaine')
        self.assertEqual(coke['unitValue'], 1200)
        self.assertEqual(coke['unitValue'] * garage.TRUNK_QTY_MAX, 118800)
        # Newly cataloged real game-save commodities
        for hid in ('c4068de5', '1447376b', '849efa14', 'c7e59bac', '8f07f1c7'):
            self.assertIn(hid, by_comm)

        by_preset = {p['id']: p for p in garage.TRUNK_CATALOG['presets']}
        self.assertIn('marked_t5_99', by_preset)
        self.assertIn('cocaine_99', by_preset)
        self.assertEqual(by_preset['marked_t5_99']['contents'][0]['qty'], 99)
        self.assertEqual(by_preset['cocaine_99']['contents'][0]['qty'], 99)

    def test_trunk_items_stash_bags_first_and_max_qty(self):
        items = garage._trunk_items()
        self.assertGreater(len(items), 0)
        self.assertEqual(items[0]['group'], 'Stash Bags')
        groups = {x['group'] for x in items}
        self.assertTrue({'Stash Bags', 'Commodities', 'Weapons', 'Consumables'}.issubset(groups))
        for item in items:
            self.assertRegex(item['id'], r'^[0-9a-f]{8}$')
            if item['group'] in ('Stash Bags', 'Weapons'):
                self.assertEqual(item['maxQty'], 1)
            self.assertEqual(item['experimental'], item['group'] != 'Stash Bags')

    def test_native_trunk_sizes(self):
        self.assertEqual(gtr.size('thrax'), 2)
        self.assertEqual(gtr.size('ganado'), 4)
        self.assertEqual(gtr.size('toros'), 6)
        self.assertEqual(gtr.size('burrito'), 10)
        self.assertIsNone(gtr.size('sfb1000'))
        self.assertEqual(garage.MODELS[garage.J('thrax')]['trunk'], 2)
        self.assertEqual(garage.MODELS[garage.J('burrito')]['trunk'], 10)
        self.assertIsNone(garage.MODELS[garage.J('sfb1000')]['trunk'])


class TrunkRequestValidationTests(unittest.TestCase):
    def _parse(self, trunks, exp=False):
        return garage._choice({'trunks': trunks, 'experimental': exp})

    def test_valid_trunk_plan_parses(self):
        req = self._parse([
            {
                'guid': '0000000000001234',
                'size': 10,
                'slots': [
                    {
                        'slotIndex': 0,
                        'item': '0f8b3aa4',
                        'qty': 1,
                        'contents': [{'item': 'faef2a6a', 'qty': 99}],
                    },
                    {
                        'slotIndex': 1,
                        'item': '8c703474',
                        'qty': 1,
                        'contents': [{'item': 'e60d02f5', 'qty': 50}],
                    },
                ],
            }
        ])
        self.assertEqual(len(req['trunks']), 1)
        tr = req['trunks'][0]
        self.assertEqual(tr['guid'], 0x1234)
        self.assertEqual(tr['size'], 10)
        self.assertEqual(len(tr['slots']), 2)
        self.assertEqual(tr['slots'][0]['contents'][0]['qty'], 99)

    def test_valid_trunk_remove_size_zero(self):
        req = self._parse([{'guid': '0000000000001234', 'size': 0, 'slots': []}])
        self.assertEqual(req['trunks'][0]['size'], 0)
        self.assertEqual(req['trunks'][0]['slots'], [])

    def test_size_zero_with_slots_rejected(self):
        with self.assertRaises(fl.FeatureError) as ctx:
            self._parse([{'guid': '0000000000001234', 'size': 0, 'slots': [{'slotIndex': 0, 'item': '8c703474', 'qty': 1}]}])
        self.assertEqual(ctx.exception.args[0], 'bad_request')

    def test_stash_bag_qty_over_one_rejected(self):
        for bag in garage.TRUNK_BAGS:
            with self.subTest(bag=bag['id']):
                for exp in (False, True):
                    with self.assertRaises(fl.FeatureError) as ctx:
                        self._parse([{
                            'guid': '0000000000001234',
                            'size': 6,
                            'slots': [{'slotIndex': 0, 'item': bag['id'], 'qty': 10, 'contents': []}],
                        }], exp=exp)
                    self.assertEqual(ctx.exception.args[0], 'bad_request')

    def test_weapon_qty_over_one_rejected(self):
        wep = next(x['id'] for x in garage._trunk_items() if x['group'] == 'Weapons')
        with self.assertRaises(fl.FeatureError) as ctx:
            self._parse([{
                'guid': '0000000000001234',
                'size': 6,
                'slots': [{'slotIndex': 0, 'item': wep, 'qty': 2, 'contents': []}],
            }], exp=True)
        self.assertEqual(ctx.exception.args[0], 'bad_request')

    def test_out_of_bounds_slot_index_for_size_rejected(self):
        with self.assertRaises(fl.FeatureError) as ctx:
            self._parse([{
                'guid': '0000000000001234',
                'size': 4,
                'slots': [{'slotIndex': 4, 'item': '8c703474', 'qty': 1, 'contents': []}],
            }])
        self.assertEqual(ctx.exception.args[0], 'bad_request')

    def test_duplicate_commodity_in_same_bag_rejected(self):
        with self.assertRaises(fl.FeatureError) as ctx:
            self._parse([{
                'guid': '0000000000001234',
                'size': 6,
                'slots': [{
                    'slotIndex': 0,
                    'item': '8c703474',
                    'qty': 1,
                    'contents': [
                        {'item': 'e60d02f5', 'qty': 50},
                        {'item': 'e60d02f5', 'qty': 49},
                    ],
                }],
            }])
        self.assertEqual(ctx.exception.args[0], 'bad_request')

    def test_non_bag_item_requires_experimental(self):
        wep = next(x['id'] for x in garage._trunk_items() if x['group'] == 'Weapons')
        for item in (wep, 'e60d02f5', '12345678'):
            with self.subTest(item=item):
                with self.assertRaises(fl.FeatureError) as ctx:
                    self._parse([{
                        'guid': '0000000000001234',
                        'size': 6,
                        'slots': [{'slotIndex': 0, 'item': item, 'qty': 1, 'contents': []}],
                    }], exp=False)
                self.assertEqual(ctx.exception.args[0], 'experimental_only')
                req = self._parse([{
                    'guid': '0000000000001234',
                    'size': 6,
                    'slots': [{'slotIndex': 0, 'item': item, 'qty': 1, 'contents': []}],
                }], exp=True)
                self.assertEqual(req['trunks'][0]['slots'][0]['item'], int(item, 16))

    def test_invalid_qty_over_max_rejected(self):
        with self.assertRaises(fl.FeatureError) as ctx:
            self._parse([
                {
                    'guid': '0000000000001234',
                    'size': 6,
                    'slots': [{
                        'slotIndex': 0,
                        'item': '0f8b3aa4',
                        'qty': 1,
                        'contents': [{'item': 'faef2a6a', 'qty': 100}],
                    }],
                }
            ])
        self.assertEqual(ctx.exception.args[0], 'bad_request')

    def test_invalid_slot_qty_rejected(self):
        with self.assertRaises(fl.FeatureError) as ctx:
            self._parse([
                {
                    'guid': '0000000000001234',
                    'size': 6,
                    'slots': [{'slotIndex': 0, 'item': '8c703474', 'qty': 0, 'contents': []}],
                }
            ])
        self.assertEqual(ctx.exception.args[0], 'bad_request')

    def test_invalid_size_rejected(self):
        with self.assertRaises(fl.FeatureError) as ctx:
            self._parse([{'guid': '0000000000001234', 'size': 8, 'slots': []}])
        self.assertEqual(ctx.exception.args[0], 'bad_request')

    def test_invalid_guid_rejected(self):
        with self.assertRaises(fl.FeatureError) as ctx:
            self._parse([{'guid': 'not-a-guid', 'size': 6, 'slots': []}])
        self.assertEqual(ctx.exception.args[0], 'bad_request')

    def test_invalid_slot_index_rejected(self):
        with self.assertRaises(fl.FeatureError) as ctx:
            self._parse([
                {
                    'guid': '0000000000001234',
                    'size': 2,
                    'slots': [{'slotIndex': 10, 'item': '8c703474', 'qty': 1, 'contents': []}],
                }
            ])
        self.assertEqual(ctx.exception.args[0], 'bad_request')


class TrunkViewTests(unittest.TestCase):
    def test_trunk_view_reads_empty_and_populated_trunks(self):
        veh_row = {'guid': 10, 'slot': 0}
        empty_view = {'kids': {10: []}}
        self.assertEqual(
            garage._trunk_view(empty_view, veh_row),
            {'size': 0, 'item': None, 'guid': None, 'equipped': False, 'slots': [], 'value': 0},
        )

        bag_item = 0x0f8b3aa4
        bill_item = 0xfaef2a6a
        coke_item = 0xe60d02f5
        view = {
            'kids': {
                10: [{'guid': 20, 'slot': garage.S_TRUNK, 'item': garage.TRUNK_SIZES[10], 'qty': 1, 'eq': False}],
                20: [{'guid': 30, 'slot': garage.TRUNK_SLOTS[0], 'item': bag_item, 'qty': 1, 'eq': False}],
                30: [
                    {'guid': 40, 'slot': garage.S_STASH_CONTENT, 'item': bill_item, 'qty': 99, 'eq': False},
                    {'guid': 41, 'slot': garage.S_STASH_CONTENT, 'item': coke_item, 'qty': 1, 'eq': False},
                ],
            }
        }
        res = garage._trunk_view(view, veh_row)
        self.assertEqual(res['size'], 10)
        self.assertEqual(res['value'], 17820 + 1200)
        self.assertEqual(len(res['slots']), 1)
        self.assertEqual(res['slots'][0]['slotIndex'], 0)
        self.assertEqual(len(res['slots'][0]['contents']), 2)


class TrunkApplySafetyTests(unittest.TestCase):
    def _save(self):
        return tu._make_garage_save([
            {'model': 'toros', 'spot': 0, 'key': 0x1001, 'kids': [(garage.S_TRUNK, garage.TRUNK_ITEM[6])]},
            {'model': 'thrax', 'spot': 1, 'key': 0x1002},
            {'model': 'sfb1000', 'spot': 2, 'key': 0x1003},
        ])

    def _by_key(self, b):
        return {v['key']: v for v in garage.read(b)['vehicles']}

    def test_resize_and_pack_10_bags_round_trip_and_unique_guids(self):
        b = self._save()
        cars = self._by_key(b)
        toros = cars['00001001']
        thrax = cars['00001002']
        slots10 = [{'slotIndex': i, 'item': '8c703474', 'qty': 1, 'contents': [{'item': 'e60d02f5', 'qty': 99}]} for i in range(10)]

        out, log = garage.apply(b, {'trunks': [
            {'guid': toros['guid'], 'size': 10, 'slots': slots10},
            {'guid': thrax['guid'], 'size': 10, 'slots': slots10},
        ]})
        self.assertEqual(len(log), 4)
        v2 = garage._view(fl.Save(out).text(garage.SEC_INV))
        self.assertEqual(len(set(r['guid'] for r in v2['rows'])), len(v2['rows']))
        after = self._by_key(out)
        self.assertEqual(after['00001001']['trunk']['size'], 10)
        self.assertEqual(len(after['00001001']['trunk']['slots']), 10)
        self.assertEqual(after['00001001']['trunk']['value'], 1188000)
        self.assertEqual(after['00001002']['trunk']['size'], 10)
        self.assertEqual(len(after['00001002']['trunk']['slots']), 10)
        self.assertEqual(after['00001002']['trunk']['value'], 1188000)

    def test_oob_slots_against_existing_trunk_size_rejected(self):
        b = self._save()
        toros = self._by_key(b)['00001001']  # native 6-slot trunk
        slots10 = [{'slotIndex': i, 'item': '8c703474', 'qty': 1, 'contents': [{'item': 'e60d02f5', 'qty': 99}]} for i in range(10)]
        with self.assertRaises(fl.FeatureError) as ctx:
            garage.apply(b, {'trunks': [{'guid': toros['guid'], 'slots': slots10}]})
        self.assertEqual(ctx.exception.args[0], 'bad_request')

    def test_shrinking_trunk_with_existing_oob_bags_rejected(self):
        b = self._save()
        toros = self._by_key(b)['00001001']
        slots6 = [{'slotIndex': i, 'item': '8c703474', 'qty': 1, 'contents': [{'item': 'e60d02f5', 'qty': 10}]} for i in range(6)]
        b2, _ = garage.apply(b, {'trunks': [{'guid': toros['guid'], 'size': 6, 'slots': slots6}]})
        with self.assertRaises(fl.FeatureError) as ctx:
            garage.apply(b2, {'trunks': [{'guid': toros['guid'], 'size': 2}]})
        self.assertEqual(ctx.exception.args[0], 'bad_request')

    def test_no_trunk_motorcycle_requires_experimental(self):
        b = self._save()
        bike = self._by_key(b)['00001003']  # SFB 1000 motorcycle
        self.assertIsNone(bike['nativeTrunk'])
        slots2 = [{'slotIndex': 0, 'item': '8c703474', 'qty': 1, 'contents': [{'item': 'e60d02f5', 'qty': 10}]}]
        with self.assertRaises(fl.FeatureError) as ctx:
            garage.apply(b, {'trunks': [{'guid': bike['guid'], 'size': 10, 'slots': slots2}]})
        self.assertEqual(ctx.exception.args[0], 'experimental_only')
        out, _ = garage.apply(b, {'experimental': True, 'trunks': [{'guid': bike['guid'], 'size': 2, 'slots': slots2}]})
        self.assertEqual(self._by_key(out)['00001003']['trunk']['size'], 2)

    def test_unknown_guid_raises_stale_item(self):
        b = self._save()
        with self.assertRaises(fl.FeatureError) as ctx:
            garage.apply(b, {'trunks': [{'guid': '00000000deadbeef', 'size': 4, 'slots': []}]})
        self.assertEqual(ctx.exception.args[0], 'stale_item')

    def test_removed_car_trunk_edit_skipped_cleanly(self):
        b = self._save()
        toros = self._by_key(b)['00001001']
        out, log = garage.apply(b, {
            'remove': ['00001001'],
            'trunks': [{'guid': toros['guid'], 'size': 10, 'slots': []}],
        })
        self.assertTrue(any(e.get('step') == 'trunk' and e.get('skipped') == 'removed' for e in log))
        self.assertNotIn('00001001', self._by_key(out))


if __name__ == '__main__':
    unittest.main()
