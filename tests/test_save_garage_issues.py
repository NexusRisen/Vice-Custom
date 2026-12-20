"""Tests for fixes derived from upstream Save Garage issues (#645, #550, #661, #637)."""

import json
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / 'engine') not in sys.path:
    sys.path.insert(0, str(ROOT / 'engine'))

import charlooks
import encsave
import featurelib as fl
import houserepairs
import outfits
import xboxsave


class _FakeSave:
    """Minimal featurelib.Save double for unit-testing section readers/writers without a real JSAV."""

    def __init__(self, sections):
        self.sections = {k: bytes(v) for k, v in sections.items()}

    def text(self, sec):
        return self.sections[sec]

    def set_text(self, sec, data):
        self.sections[sec] = bytes(data)

    def build(self):
        return dict(self.sections)


def _patch_save(orig_cls, fake):
    class _StubSave:
        def __init__(self, b):
            self._f = b if isinstance(b, _FakeSave) else fake

        @property
        def sections(self):
            return self._f.sections

        def text(self, sec):
            return self._f.text(sec)

        def set_text(self, sec, data):
            self._f.set_text(sec, data)

        def build(self):
            return self._f.build()

    return _StubSave


def _make_asav(title, slot, autosave, list_param, percent, index, saved_time=1700000000):
    b = bytearray(xboxsave.HDR)
    b[0:4] = b'ASAV'
    struct.pack_into('<I', b, 20, xboxsave.HDR)  # header size field at offset 0x14
    struct.pack_into('<Q', b, xboxsave.OFF_TIME, saved_time)
    enc_title = title.encode('utf-16-le')[:xboxsave.OFF_SLOT - xboxsave.OFF_TITLE - 2]
    b[xboxsave.OFF_TITLE:xboxsave.OFF_SLOT] = enc_title.ljust(xboxsave.OFF_SLOT - xboxsave.OFF_TITLE, b'\0')
    enc_slot = slot.encode('ascii')[:xboxsave.OFF_AUTOSAVE - xboxsave.OFF_SLOT - 1]
    b[xboxsave.OFF_SLOT:xboxsave.OFF_AUTOSAVE] = enc_slot.ljust(xboxsave.OFF_AUTOSAVE - xboxsave.OFF_SLOT, b'\0')
    struct.pack_into('<I', b, xboxsave.OFF_AUTOSAVE, autosave)
    struct.pack_into('<I', b, xboxsave.OFF_LIST, list_param)
    struct.pack_into('<f', b, xboxsave.OFF_PERCENT, percent)
    struct.pack_into('<I', b, xboxsave.OFF_INDEX, index)
    struct.pack_into('<I', b, xboxsave.OFF_CHECKSUM, xboxsave.header_checksum(bytes(b)))
    return bytes(b)


def _make_sfo(subtitle='Old Mission', list_param=12, account=b'\x01\x02\x03\x04\x05\x06\x07\x08'):
    """Build a minimal valid param.sfo with ACCOUNT_ID, SAVEDATA_LIST_PARAM, and SUBTITLE."""
    sub_max = 64
    sub_bytes = subtitle.encode('utf-8') + b'\0'
    entries = [
        ('ACCOUNT_ID', 0x0404, 8, 8, account),
        ('SAVEDATA_LIST_PARAM', 0x0404, 4, 4, struct.pack('<I', list_param)),
        ('SUBTITLE', 0x0204, len(sub_bytes), sub_max, sub_bytes.ljust(sub_max, b'\0')),
    ]
    key_table = bytearray()
    key_offsets = []
    for k, *_ in entries:
        key_offsets.append(len(key_table))
        key_table += k.encode('ascii') + b'\0'
    while len(key_table) % 4:
        key_table += b'\0'
    header_size = 20 + 16 * len(entries)
    key_start = header_size
    data_start = key_start + len(key_table)
    index = bytearray()
    data = bytearray()
    for ko, (_k, fmt, ln, mx, raw) in zip(key_offsets, entries):
        index += struct.pack('<HHIII', ko, fmt, ln, mx, len(data))
        data += raw
    hdr = struct.pack('<4sIIII', b'\0PSF', 0x00000101, key_start, data_start, len(entries))
    return bytes(hdr + index + key_table + data)


class TestTrunkOutfitAssignments(unittest.TestCase):
    def _build_section(self):
        # Lucia has 2 occupied slots (-1307917074, 1051713082), Jason has 1 occupied slot (42)
        obj = {
            fl.CODE: {
                '$0xe20d2759': {
                    '$0x45a134ec': {
                        '$0x49c1a68a': [
                            {'$0x3e226822': 0xd058819f, '$0x91e5dfe8': 1, '$0x063fa3f2': -1307917074},
                            {'$0x3e226822': 0xd058819f, '$0x91e5dfe8': 1, '$0x063fa3f2': 0},
                            {'$0x3e226822': 0xd058819f, '$0x91e5dfe8': 1, '$0x063fa3f2': 1051713082},
                            {'$0x3e226822': 0x072b3ff4, '$0x91e5dfe8': 1, '$0x063fa3f2': {'$data': '0x0000002a'}},
                        ]
                    }
                }
            }
        }
        return json.dumps(obj, separators=(',', ':')).encode('ascii')

    def test_read_and_clear_per_character(self):
        fake = _FakeSave({outfits.TRUNK_SEC: self._build_section()})
        orig = fl.Save
        fl.Save = _patch_save(orig, fake)
        try:
            info = outfits.trunk_assignments(fake)
            self.assertTrue(info['supported'])
            self.assertEqual(info['total'], 4)
            self.assertEqual(info['occupied'], 3)
            self.assertEqual(info['byCharacter']['lucia']['occupied'], 2)
            self.assertEqual(info['byCharacter']['jason']['occupied'], 1)

            res, log = outfits.clear_trunk_assignments(fake, who='lucia')
            self.assertEqual(len(log), 1)
            self.assertEqual(log[0]['from'], 2)
            self.assertEqual(log[0]['to'], 0)
            after = outfits.trunk_assignments(_FakeSave(res))
            self.assertEqual(after['byCharacter']['lucia']['occupied'], 0)
            self.assertEqual(after['byCharacter']['jason']['occupied'], 1)

            # Clear remaining occupied (Jason)
            res2, log2 = outfits.clear_trunk_assignments(_FakeSave(res))
            self.assertEqual(log2[0]['from'], 1)
            after2 = outfits.trunk_assignments(_FakeSave(res2))
            self.assertEqual(after2['occupied'], 0)
        finally:
            fl.Save = orig


class TestCarrySlotHeaderMeta(unittest.TestCase):
    def test_carry_autosave_into_manual_slot(self):
        dst = _make_asav('Old Mission', 'SARC0005', 0, 10, 22.5, 5, saved_time=1700000000)
        src = _make_asav('(Autosave) Breakfast Run', 'SARC0015', 65536, 99, 64.25, 15, saved_time=1700005000)
        out, meta = encsave.carry_header_meta(dst, src, now=1700010000)
        parsed = xboxsave.parse_header(out)
        self.assertTrue(parsed.checksum_ok)
        self.assertEqual(parsed.title, 'Breakfast Run')
        self.assertEqual(parsed.slot, 'SARC0005')
        self.assertEqual(parsed.autosave, 0)
        self.assertEqual(parsed.index, 5)
        self.assertAlmostEqual(parsed.percent, 64.25, places=4)
        self.assertEqual(meta['listParam'], 99)
        self.assertEqual(parsed.time, 1700010000)

    def test_with_sfo_meta_preserves_account(self):
        acct = b'\xaa\xbb\xcc\xdd\x11\x22\x33\x44'
        sfo = _make_sfo('Old Mission', 10, account=acct)
        updated = encsave.with_sfo_meta(sfo, title='Breakfast Run', list_param=99)
        self.assertEqual(len(updated), len(sfo))
        self.assertEqual(encsave.account_of(updated), acct.hex())
        entries = {k: (fmt, ln, at) for k, fmt, ln, at in encsave._sfo_entries(updated)}
        _, ln, at = entries['SUBTITLE']
        self.assertEqual(updated[at:at + ln].rstrip(b'\0').decode('utf-8'), 'Breakfast Run')
        _, ln, at = entries['SAVEDATA_LIST_PARAM']
        self.assertEqual(struct.unpack_from('<I', updated, at)[0], 99)


class TestHouseRepairsReader(unittest.TestCase):
    def test_read_repairs_bag_and_snake(self):
        sec_repairs = json.dumps({
            fl.CODE: {
                '$0xbb410330': {
                    '$0x45a134ec': {
                        '$0x17c865dc': [
                            {'$0x4fadc447': '0x61b2e512', '$0x6b5e08c1': True},
                            {'$0x4fadc447': '0xe763b972', '$0x6b5e08c1': False},
                            {'$0x4fadc447': '0x1b57da67', '$0x6b5e08c1': True},
                            {'$0x4fadc447': '0x916b2443', '$0x6b5e08c1': False},
                            {'$0x4fadc447': '0xf2d17858', '$0x6b5e08c1': False},
                        ]
                    }
                }
            }
        }, separators=(',', ':')).encode('ascii')
        sec_inter = json.dumps({
            fl.CODE: {
                '$0xd7bab5ff': {
                    '$0x45a134ec': {
                        '$0x047f70c2': ['0x5d7be327'],
                        '$0xa432f0fd': [
                            {'$0xe30a73b2': '0xbaebdc60', '$0x5f11b9dd': True, '$0xbed4d535': 2867953},
                        ],
                    }
                }
            }
        }, separators=(',', ':')).encode('ascii')
        sec_persist = b'{"$0x0924889d":[{"$key":"0x1067fb72","$val":123068}]}'

        fake = _FakeSave({
            houserepairs.SEC_REPAIRS: sec_repairs,
            houserepairs.SEC_INTERACTION: sec_inter,
            houserepairs.SEC_PERSISTENT: sec_persist,
        })
        orig = fl.Save
        fl.Save = _patch_save(orig, fake)
        try:
            res = houserepairs.read(fake)
            self.assertTrue(res['supported'])
            self.assertEqual(res['completed'], 2)
            self.assertEqual(res['total'], 5)
            self.assertFalse(res['allDone'])
            self.assertEqual(res['repairs'][0]['label'], 'Fix the railing')
            self.assertTrue(res['repairs'][0]['completed'])
            self.assertTrue(res['punchingBag']['installed'])
            self.assertEqual(res['punchingBag']['lastJobTimeSec'], 123068)
            self.assertTrue(res['snake']['isBlocked'])
            self.assertEqual(res['snake']['timeLeftMs'], 2867953)
        finally:
            fl.Save = orig


class TestCharlooksBodyCacheKeep(unittest.TestCase):
    def test_hands_feet_cache_preserved_when_body_omitted(self):
        # Verify the hands/feet kits used by Mandy/Bailey are classified properly for our keep rule.
        for kit in ('806b7d17', '2d338191'):
            if kit in charlooks.ALL_CACHE:
                self.assertIn(charlooks.ROLES.get(kit), ('hands', 'feet'))
        # And verify cache_for keeps them when passed in worn/looked.
        base_entries = [charlooks.EMPTY_ENTRY] * charlooks.CACHE_N
        k_hands = '806b7d17'
        k_feet = '2d338191'
        if k_hands in charlooks.ALL_CACHE and k_feet in charlooks.ALL_CACHE:
            got = charlooks.cache_for(base_entries, [(k_hands, charlooks.BASE), (k_feet, charlooks.BASE)], 'lucia')
            ids = {charlooks._kitid(e) for e in got}
            self.assertIn(k_hands, ids)
            self.assertIn(k_feet, ids)

    def test_custom_skin_drops_lucia_tanned_torso(self):
        p = charlooks.PRESETS[('lucia', 'mandy')]
        for sk in ('pale', 'cau', 'asi', 'lat'):
            p2 = charlooks.custom_skin(p, sk)
            self.assertIn('c4a50ff5', charlooks.dropped_keep('lucia', p2))
        p_own = charlooks.custom_skin(p, 'own')
        self.assertNotIn('c4a50ff5', charlooks.dropped_keep('lucia', p_own))


class TestEnsureDataDir(unittest.TestCase):
    def test_recovers_when_file_blocks_data_dir(self):
        import tempfile
        import app as vc_app
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / 'ViceCustom'
            p.write_text('stale file', encoding='utf-8')
            vc_app._ensure_data_dir(p)
            self.assertTrue(p.is_dir())
            # Calling again on existing dir is a clean no-op
            vc_app._ensure_data_dir(p)
            self.assertTrue(p.is_dir())


if __name__ == '__main__':
    unittest.main()
