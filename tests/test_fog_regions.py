"""Tests for the 30 Leonida Map Regions unlocks in engine/fog.py."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / 'engine'))

import featurelib as fl
import fog
import fogdata
import test_fog_leave as tfl


class MapRegions(unittest.TestCase):
    def test_30_featured_regions(self):
        self.assertEqual(len(fog.FEATURED_REGIONS), 30)
        names = [lbl for _, lbl in fog.FEATURED_REGIONS]
        for expected in (
            'Abismo Key', 'Ambrosia', 'Belville', 'Bobcat Key', 'Buckskin Swamp', 'Capri',
            'Corsair Key', 'Draper Island', 'Emerald Springs', 'Frogswater', 'Gellhorn',
            'Hamlet', 'Kalaga', 'Manifest Canyon', 'Moreau', 'North Kelly County',
            'North Leonard County', 'North Mariana County', 'Permit Keys', 'Port Gellhorn',
            'Riquezas Keys', 'South Vice-Dale County', 'South West Lummox County', 'Southwind',
            'Vice Beach', 'Vice City', 'Vice City International Airport', 'Waning Sands',
            'Watson Bay', 'West Vice-Dale County',
        ):
            self.assertIn(expected, names)
        for key, _ in fog.FEATURED_REGIONS:
            self.assertIn(key, fog.PLACE)
            self.assertGreater(len(fog.REGION_CELLS[key]), 0)

    def test_single_and_multi_region_unlock(self):
        b = tfl.start()
        out, log = fog.apply(b, {'regions': ['abismokey', 'vicecity']})
        ids = tfl.listed(out)
        vis = tfl.visited(out)
        self.assertIn(fog.REGION_ID['abismokey'], ids)
        self.assertIn(fog.REGION_ID['vicecity'], ids)
        self.assertTrue(fog.REGION_CELLS['abismokey'] <= ids)
        self.assertTrue(fog.REGION_CELLS['vicecity'] <= ids)
        self.assertTrue(vis['abismokey'])
        self.assertTrue(vis['vicecity'])
        # Unselected regions stay unvisited!
        self.assertFalse(vis['hamlet'])
        self.assertFalse(vis['southwind'])
        self.assertLess(len(ids), 889)

        # Read-back reports them done
        r = fog.read(out)
        by = {x['key']: x for x in r['featuredRegions']}
        self.assertTrue(by['abismokey']['done'])
        self.assertTrue(by['vicecity']['done'])
        self.assertFalse(by['southwind']['done'])

        # Idempotent
        self.assertEqual(fog.apply(out, {'regions': ['abismokey', 'vicecity']}), (out, []))

    def test_all_52_regions_reveals_entire_map(self):
        b = tfl.start()
        out, _ = fog.apply(b, {'regions': list(fog.PLACE.keys())})
        self.assertEqual(len(tfl.listed(out)), 889)
        self.assertTrue(all(tfl.visited(out).values()))

    def test_refusals(self):
        b = tfl.start()
        for bad in ({'regions': []}, {'regions': ['notaregion']}, {'regions': 'vicecity'}, {'regions': ['vicecity'], 'x': 1}):
            with self.assertRaises(fl.FeatureError) as e:
                fog.apply(b, bad)
            self.assertEqual(str(e.exception), 'bad_request', bad)


if __name__ == '__main__':
    unittest.main()
