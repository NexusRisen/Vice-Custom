# Vice Custom - Unit tests for engine/magstyles.py (GNU GPL v3; see LICENSE).
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'engine'))
import featurelib as fl
import magstyles
import savedit
import weaponunlocks


def _make_save(sec1_pairs, sec2_pairs=None, extra_sec=b'{"unchanged":123}'):
    """Build a minimal valid JSAV save containing unlock-list sections 6df5d2cf and 7f587594."""
    def _sec_bytes(sec_id, pairs):
        ids = [k if k < 0x80000000 else k - 0x100000000 for k, _ in pairs]
        sts = [st for _, st in pairs]
        doc = {
            fl.CODE: {
                fl.key(sec_id): {
                    weaponunlocks.K_IDS: {'$content': 'int_array', '$data': ids},
                    weaponunlocks.K_STATES: {'$content': 'char_array', '$data': sts},
                    '$0x56585b94': {'$content': 'int', '$data': 0 if sec_id == 0x6df5d2cf else 1},
                }
            }
        }
        return json.dumps(doc, separators=(',', ':')).encode('utf-8')

    import struct
    import money
    secs = [
        (0x11111111, extra_sec),
        (0x6df5d2cf, _sec_bytes(0x6df5d2cf, sec1_pairs)),
    ]
    if sec2_pairs is not None:
        secs.append((0x7f587594, _sec_bytes(0x7f587594, sec2_pairs)))

    head = b'JSAV' + struct.pack('<III', 1, len(secs), 0) + (b'\x00' * (20 * len(secs)))
    ents = [[sec_id, 0, 0, 0, 0] for sec_id, _ in secs]
    raws = [raw for _, raw in secs]
    gaps = [b''] * max(0, len(secs) - 1)
    return money._rebuild(head, ents, raws, gaps, b'', 0)


def _sample_save(initial_state=2):
    all_ints = [magstyles.BY_ID[hx]['int'] for hx in magstyles.ALL_IDS]
    half = len(all_ints) // 2
    s1 = [(0xdeadbeef, 15)] + [(k, initial_state) for k in all_ints[:half]]
    s2 = [(0xcafebabe, 0)] + [(k, initial_state) for k in all_ints[half:]]
    return _make_save(s1, s2)


class TestMagStyles(unittest.TestCase):
    def test_catalog_counts_and_uniqueness(self):
        self.assertEqual(len(magstyles.ALL_IDS), 28)
        self.assertEqual(len(magstyles.BY_ID), 28)
        self.assertEqual(len(magstyles.BY_INT), 28)
        counts = {g['key']: len(g['items']) for g in magstyles.GROUPS}
        self.assertEqual(counts, {
            'jason_beards': 6,
            'jason_hair': 7,
            'lucia_hair': 7,
            'lucia_makeup': 8,
        })

    def test_read_states(self):
        b = _sample_save(2)
        r = magstyles.read(b)
        self.assertIsNone(r['problem'])
        self.assertEqual(r['total'], 28)
        self.assertEqual(r['unlocked'], 0)
        self.assertEqual(r['locked'], 28)

        b0 = _sample_save(0)
        r0 = magstyles.read(b0)
        self.assertEqual(r0['unlocked'], 0)
        self.assertEqual(r0['locked'], 28)

        b14 = _sample_save(14)
        r14 = magstyles.read(b14)
        self.assertEqual(r14['unlocked'], 28)
        self.assertEqual(r14['locked'], 0)

    def test_apply_all_and_idempotent(self):
        b = _sample_save(2)
        out, log = magstyles.apply(b, {'all': True})
        self.assertEqual(len(log), 4)
        r = magstyles.read(out)
        self.assertEqual(r['unlocked'], 28)
        self.assertEqual(r['locked'], 0)
        # Unrelated items untouched
        s0, s1 = fl.Save(b), fl.Save(out)
        self.assertEqual(s0.secs[0], s1.secs[0])
        found1, _ = weaponunlocks._lists(s1)
        self.assertEqual(found1[0xdeadbeef][2], 15)
        self.assertEqual(found1[0xcafebabe][2], 0)
        # Idempotent
        out2, log2 = magstyles.apply(out, {'all': True})
        self.assertEqual(out2, out)
        self.assertEqual(log2, [])

    def test_apply_group_and_ids_and_savedit(self):
        b = _sample_save(2)
        out, log = savedit.apply(b, {'magazineStyles': {'groups': ['jason_beards']}})
        self.assertEqual(len(log), 1)
        self.assertEqual(log[0]['to'], 6)
        r = magstyles.read(out)
        self.assertEqual(r['unlocked'], 6)
        self.assertEqual(r['locked'], 22)
        by_key = {g['key']: g for g in r['groups']}
        self.assertEqual(by_key['jason_beards']['unlocked'], 6)
        self.assertEqual(by_key['jason_hair']['unlocked'], 0)

        # Unlock one Lucia hairstyle by ID
        out2, log2 = magstyles.apply(out, {'ids': ['61adddbe']})
        self.assertEqual(len(log2), 1)
        self.assertEqual(log2[0]['names'], ['Rose High Twin Buns'])
        self.assertEqual(magstyles.read(out2)['unlocked'], 7)

    def test_unlock_for_barber_helper(self):
        b = _sample_save(2)
        out, log = magstyles.unlock_for_barber(b, ['30d31103', 'ffffffff'])
        self.assertEqual(len(log), 1)
        self.assertEqual(magstyles.read(out)['unlocked'], 1)
        # Non-magazine ID is a no-op
        out2, log2 = magstyles.unlock_for_barber(b, ['4c4ecae2'])
        self.assertEqual(out2, b)
        self.assertEqual(log2, [])

    def test_refuses_bad_requests(self):
        b = _sample_save(2)
        with self.assertRaises(fl.FeatureError):
            magstyles.apply(b, {})
        with self.assertRaises(fl.FeatureError):
            magstyles.apply(b, {'ids': ['00000000']})
        with self.assertRaises(fl.FeatureError):
            magstyles.apply(b, {'groups': ['nope']})
        with self.assertRaises(fl.FeatureError):
            magstyles.apply(b, {'badkey': True})


if __name__ == '__main__':
    unittest.main()
