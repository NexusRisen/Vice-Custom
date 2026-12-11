# Vice Custom - Tests for Wheel Spacing, Stance, Suspension Kits, Fuel & Showroom Studio UI
"""Verifies Tag-1 cmn_statmod_* wheel spacing / width / camber / size / suspension height reading and writing,
Tag-5 float32 fuel reading and writing, exact proven game bounds, error refusals, and Showroom UI contracts."""
import os
import re
import struct
import sys
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))

import garage
import money

fl = garage.fl


def _build_record(words, fuel_float=None, plate=b'FZ6  15U'):
    """Build a valid GTA VI binary vehicle record matching garage.record_tlvs / record_words / record_plate."""
    wc = len(words)
    head = bytearray(26)
    # bytes 0..16: (total_len, 0, 10, 1); bytes 16..26: padding/header
    struct.pack_into('<IIII', head, 0, 0, 0, 10, 1)
    # Tag 1 at offset 26: (tag=1, len=4*wc+4, flag=0, wc) + wc*u32 words
    t1 = struct.pack('<IIII', 1, 4 * wc + 4, 0, wc) + b''.join(struct.pack('<I', w & 0xffffffff) for w in words)
    body = bytearray(head) + t1
    if fuel_float is not None:
        t5_data = struct.pack('<4f', float(fuel_float), 1.0, 0.0, 0.0)
        body += struct.pack('<III', 5, len(t5_data), 0) + t5_data
    if plate is not None:
        body += struct.pack('<III', 7, len(plate), 0) + plate
    # End marker: {0xffffffff, 0, 0}
    body += struct.pack('<III', 0xffffffff, 0, 0)
    struct.pack_into('<I', body, 0, len(body))
    return bytes(body)


class StanceAndFuelUnit(unittest.TestCase):
    def test_stance_specs_proven_bounds_and_joaat(self):
        by = garage.STANCE_BY_KEY
        # Proven game bounds from community hash DB + game stock/variant vehicle data + real PS5 saves
        self.assertEqual((by['spacing_all']['seenMin'], by['spacing_all']['seenMax']), (-2, 10))
        self.assertEqual((by['spacing_front']['seenMin'], by['spacing_front']['seenMax']), (-4, 4))
        self.assertEqual((by['spacing_rear']['seenMin'], by['spacing_rear']['seenMax']), (-5, 12))
        self.assertEqual((by['suspension_all']['seenMin'], by['suspension_all']['seenMax']), (-10, 20))
        self.assertEqual((by['suspension_front']['seenMin'], by['suspension_front']['seenMax']), (-10, 14))
        self.assertEqual((by['suspension_rear']['seenMin'], by['suspension_rear']['seenMax']), (-6, 14))
        # Exact known JOAAT hashes seen across real PS5 saves
        self.assertEqual(garage.stance_word('spacing_all', 10), 0x4e3e1521)
        self.assertEqual(garage.stance_word('spacing_all', 5), 0x01a0029e)
        self.assertEqual(garage.stance_word('spacing_all', 2), 0x1c80385e)
        self.assertEqual(garage.stance_word('spacing_all', -1), 0x0dbdfd90)
        self.assertIsNone(garage.stance_word('spacing_all', 0))
        for sp in garage.STANCE_SPECS:
            for val in (sp['min'], -1, 1, sp['max']):
                name = garage.stance_word_name(sp['key'], val)
                self.assertEqual(garage.stance_word(sp['key'], val), money.joaat(name))

    def test_read_and_write_stance_and_fuel_on_synthetic_records(self):
        # Parked record (no Tag 5) with existing spacing_all=+2 and suspension_all=-4
        w0 = [0x11223344, garage.stance_word('spacing_all', 2), garage.stance_word('suspension_all', -4), 0x55667788]
        raw_parked = _build_record(w0, fuel_float=None)
        st_p = garage._read_stance(raw_parked)
        self.assertEqual(st_p['spacing_all'], 2)
        self.assertEqual(st_p['suspension_all'], -4)
        self.assertEqual(st_p['spacing_rear'], 0)
        rf_p = garage._read_fuel(raw_parked)
        self.assertFalse(rf_p['editable'])
        self.assertEqual(rf_p['pct'], 100)

        # Street record (with Tag 5 fuel = 0.72)
        raw_street = _build_record([0x11223344], fuel_float=0.72)
        rf_s = garage._read_fuel(raw_street)
        self.assertTrue(rf_s['editable'])
        self.assertEqual(rf_s['pct'], 72)

        # Update stance via record_set_words and fuel via Tag-5 offset
        new_words = [0x11223344, garage.stance_word('spacing_all', 10), garage.stance_word('spacing_rear', 12), 0x55667788]
        new_p, crc_p = garage.record_set_words(raw_parked, new_words)
        self.assertEqual(crc_p, zlib.crc32(new_p) & 0xffffffff)
        st_p2 = garage._read_stance(new_p)
        self.assertEqual(st_p2['spacing_all'], 10)
        self.assertEqual(st_p2['spacing_rear'], 12)
        self.assertEqual(st_p2['suspension_all'], 0)

        # Direct Tag-5 fuel edit round-trip
        buf = bytearray(raw_street)
        struct.pack_into('<f', buf, rf_s['offset'], 0.98)
        self.assertEqual(garage._read_fuel(bytes(buf))['pct'], 98)

    def test_choice_validation_refusals(self):
        # Stance without experimental -> experimental_only
        with self.assertRaises(fl.FeatureError) as cm:
            garage._choice({'stance': [{'key': '12345678', 'set': {'spacing_all': 5}}]})
        self.assertEqual(cm.exception.args[0], 'experimental_only')

        # Stance with experimental=True -> accepted
        ch = garage._choice({'experimental': True, 'stance': [{'key': '12345678', 'set': {'spacing_all': 10, 'spacing_rear': -5}}]})
        self.assertEqual(ch['stance'], [{'key': 0x12345678, 'set': {'spacing_all': 10, 'spacing_rear': -5}}])

        # Stance out of bounds -> bad_request
        with self.assertRaises(fl.FeatureError) as cm:
            garage._choice({'experimental': True, 'stance': [{'key': '12345678', 'set': {'spacing_all': 99}}]})
        self.assertEqual(cm.exception.args[0], 'bad_request')

        # Unknown stance axis -> bad_request
        with self.assertRaises(fl.FeatureError) as cm:
            garage._choice({'experimental': True, 'stance': [{'key': '12345678', 'set': {'unknown_axis': 2}}]})
        self.assertEqual(cm.exception.args[0], 'bad_request')

        # Fuel works without experimental=True
        ch_f = garage._choice({'fuel': [{'key': '12345678', 'pct': 98}]})
        self.assertEqual(ch_f['fuel'], [{'key': 0x12345678, 'pct': 98}])

        # Fuel out of 0..100 -> bad_request
        with self.assertRaises(fl.FeatureError) as cm:
            garage._choice({'fuel': [{'key': '12345678', 'pct': 105}]})
        self.assertEqual(cm.exception.args[0], 'bad_request')


class RealSaveRoundTrip(unittest.TestCase):
    SAVE = Path(os.environ.get('LOCALAPPDATA', '')) / 'ViceCustom' / 'consoles' / 'BC3329615724' / 'sessions' / '20261209-000946' / 'dec' / 'sdimg_SAVEDATASARC0009' / 'SARC0009'

    @unittest.skipUnless(SAVE.is_file(), 'Local PS5 test save not available')
    def test_real_save_stance_and_fuel_in_memory(self):
        raw = self.SAVE.read_bytes()
        info = garage.read(raw)
        self.assertIn('stanceSpec', info)
        self.assertEqual(len(info['stanceSpec']), 15)
        parked = next((v for v in info['vehicles'] if v.get('stanceEdit') and not v.get('fuelEdit')), None)
        street = next((v for v in info['vehicles'] if v.get('stanceEdit') and v.get('fuelEdit')), None)
        self.assertIsNotNone(parked)
        self.assertIsNotNone(street)

        # Apply stance + fuel to in-memory save bytes (never touches disk)
        choice = {
            'experimental': True,
            'stance': [
                {'key': parked['key'], 'set': {'spacing_all': 10, 'spacing_rear': 12, 'suspension_all': -8}},
                {'key': street['key'], 'set': {'spacing_all': 5, 'spacing_front': 2, 'camber_rear': -2}},
            ],
            'fuel': [{'key': street['key'], 'pct': 98}],
        }
        out_bytes, log = garage.apply(raw, choice)
        self.assertTrue(any('stance' in str(entry).lower() for entry in log))
        self.assertTrue(any('fuel' in str(entry).lower() for entry in log))

        info2 = garage.read(out_bytes)
        p2 = next(v for v in info2['vehicles'] if v['key'] == parked['key'])
        st2 = next(v for v in info2['vehicles'] if v['key'] == street['key'])
        self.assertEqual(p2['stance']['spacing_all'], 10)
        self.assertEqual(p2['stance']['spacing_rear'], 12)
        self.assertEqual(p2['stance']['suspension_all'], -8)
        self.assertEqual(st2['stance']['spacing_all'], 5)
        self.assertEqual(st2['stance']['spacing_front'], 2)
        self.assertEqual(st2['stance']['camber_rear'], -2)
        self.assertEqual(st2['fuel'], 98)

        # Idempotent re-apply produces no duplicate words
        out_bytes2, log2 = garage.apply(out_bytes, choice)
        self.assertEqual(out_bytes2, out_bytes)
        self.assertEqual(log2, [])

        # Reset back to stock (0) removes words cleanly
        out_reset, _ = garage.apply(out_bytes, {'experimental': True, 'stance': [{'key': parked['key'], 'set': {'spacing_all': 0, 'spacing_rear': 0, 'suspension_all': 0}}]})
        p3 = next(v for v in garage.read(out_reset)['vehicles'] if v['key'] == parked['key'])
        self.assertEqual(p3['stance']['spacing_all'], 0)
        self.assertEqual(p3['stance']['spacing_rear'], 0)
        self.assertEqual(p3['stance']['suspension_all'], 0)

        # Street-record garage car (e.g. Thrax) supports Hood (bonnet), Exhaust flames (exhaust_vfx), Plate frame (plate_base), Plate design (plate_front_rear), and Plate text!
        self.assertTrue(street.get('modEdit'), f"Expected street-record garage car {street['label']} to have modEdit=True")
        self.assertTrue(street.get('plateEdit'), f"Expected street-record garage car {street['label']} to have plateEdit=True")
        m_slots = {sl['slot']: sl for sl in info['mods']['models'][street['model']]}
        mod_set = {}
        for sname in ('bonnet', 'exhaust_vfx', 'plate_base', 'plate_front_rear'):
            if sname in m_slots and m_slots[sname]['options']:
                mod_set[sname] = m_slots[sname]['options'][0]
        self.assertIn('exhaust_vfx', mod_set)
        self.assertIn('plate_base', mod_set)
        self.assertIn('plate_front_rear', mod_set)
        out_m, _ = garage.apply(raw, {
            'experimental': True,
            'mods': [{'key': street['key'], 'set': mod_set}],
            'plates': [{'key': street['key'], 'from': street.get('plate') or '', 'to': 'VIC  999'}],
        })
        st_after = next(v for v in garage.read(out_m)['vehicles'] if v['key'] == street['key'])
        self.assertEqual(st_after['plate'], 'VIC  999')
        for sname, ph in mod_set.items():
            self.assertEqual(st_after['mods']['slots'][sname]['part'], ph)


class ShowroomUIContract(unittest.TestCase):
    def test_icons_and_studio_markers_and_css(self):
        app = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        html = (ROOT / 'ui' / 'index.html').read_text('utf-8')
        css = (ROOT / 'ui' / 'vice-theme.css').read_text('utf-8')
        gar = (ROOT / 'engine' / 'garage.py').read_text('utf-8')

        # All showroom icons exist in index.html sprite
        symbols = set(re.findall(r'id="i-([a-z0-9-]+)"', html))
        for needed in ('moon', 'fuel', 'wheel', 'headlight', 'seat', 'plate', 'chevron-left', 'chevron-right', 'spray', 'focus', 'sliders', 'trunk', 'car'):
            self.assertIn(needed, symbols, f'Missing SVG icon symbol #i-{needed} in ui/index.html')

        # Key Showroom Studio & Garage Hub markers exist in app.js + CSS
        for marker in ('vc-studio-rail', 'vc-fuel-slider', 'data-ge-stance', 'vc-plate--', 'vc-ghub-hero', 'vc-paint-grid', 'ge-open-trunk', 'Inspect cargo'):
            self.assertIn(marker, app)
        for sel in ('.vc-studio-shell', '.vc-plate--hero', '.vc-ghub-hero', '.vc-fuel-slider', '.vc-paint-grid', '.vc-stance-item'):
            self.assertIn(sel, css)

        # Balanced braces in vice-theme.css
        self.assertEqual(css.count('{'), css.count('}'))

        # Zero em-dashes in our added/edited sections
        self.assertNotIn('\u2014', html, 'Found em-dash in ui/index.html')
        self.assertNotIn('\u2014', css[css.index('v1.1.25:'):], 'Found em-dash in v1.1.25 CSS')
        self.assertNotIn('\u2014', gar[gar.index('STANCE_SPECS = ('):gar.index('STANCE_SPECS = (') + 9000], 'Found em-dash in stance/fuel engine code')
        studio_idx = app.index('const GE_RAIL = [')
        self.assertNotIn('\u2014', app[studio_idx:studio_idx + 28000], 'Found em-dash in Showroom Studio JS')


if __name__ == '__main__':
    unittest.main()
