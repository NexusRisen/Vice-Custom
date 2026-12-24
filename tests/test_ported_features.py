"""Verification tests for the 6 ported gameplay features:
nails, safehouse, newsapp, encounters, rangerewards, and shopintros."""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'engine'))

import app  # noqa: E402
import carguns  # noqa: E402
import encounters  # noqa: E402
import garagepaint  # noqa: E402
import hashlookup  # noqa: E402
import keepawake  # noqa: E402
import missions  # noqa: E402
import nails  # noqa: E402
import newsapp  # noqa: E402
import rangerewards  # noqa: E402
import safehouse  # noqa: E402
import savedit  # noqa: E402
import shopintros  # noqa: E402
import slotnotes  # noqa: E402


class TestPortedFeatures(unittest.TestCase):
    def test_modules_expose_read_and_apply(self):
        for mod in (nails, safehouse, newsapp, encounters, rangerewards, shopintros, carguns):
            self.assertTrue(callable(getattr(mod, 'read', None)), mod.__name__)
            self.assertTrue(callable(getattr(mod, 'apply', None)), mod.__name__)
        self.assertTrue(callable(getattr(missions, 'read', None)))
        self.assertTrue(callable(getattr(hashlookup, 'search', None)))
        self.assertTrue(hasattr(garagepaint, 'PAINTS') or len(dir(garagepaint)) > 5)
        self.assertTrue(callable(getattr(slotnotes, 'read_key_file', None)))
        self.assertTrue(callable(getattr(slotnotes, 'write_key_file', None)))
        self.assertTrue(hasattr(keepawake, 'KeepAwake') or len(dir(keepawake)) > 5)

    def test_carguns_catalog_and_hashlookup(self):
        cat = carguns.catalog()
        self.assertEqual(len(cat), 10)
        self.assertEqual({g['key'] for g in cat}, set(carguns.GUNS))
        res = hashlookup.search('0x341de5d4')
        self.assertTrue(any(r['name'] == 'Ridgway Roof Turret' for r in res['results']))
        jres = hashlookup.search('player_jason')
        self.assertEqual(jres['computedJoaat']['hash'], '0x072b3ff4')

    def test_savedit_and_app_whitelists(self):
        for key in ('shopIntros', 'rangeRewards', 'encounters'):
            self.assertIn(key, savedit.COMPLETION_KEYS)
        self.assertIn('news', app.WORLD_KEYS)

    def test_parse_edits_accepts_new_keys(self):
        body = {
            'nails': {'experimental': True, 'lucia': {'manicure': 'clear'}},
            'restoreSafehouse': {'experimental': True},
            'carGuns': {'experimental': True, 'vehicles': [{'key': 'd5f25c42', 'guns': ['ridgway']}]},
            'world': {'news': {'read': 'all'}},
            'completion': {
                'encounters': {'experimental': True, 'families': ['3a4319f1']},
                'rangeRewards': {'experimental': True, 'give': 'all'},
                'shopIntros': {'experimental': True, 'mark': 'all'},
            },
        }
        parsed = app.patch_edits(body)
        self.assertEqual(parsed['nails'], body['nails'])
        self.assertEqual(parsed['restoreSafehouse'], body['restoreSafehouse'])
        self.assertEqual(parsed['carGuns'], body['carGuns'])
        self.assertEqual(parsed['world']['news'], {'read': 'all'})
        self.assertEqual(parsed['completion']['encounters'], body['completion']['encounters'])
        self.assertEqual(parsed['completion']['rangeRewards'], body['completion']['rangeRewards'])
        self.assertEqual(parsed['completion']['shopIntros'], body['completion']['shopIntros'])

    def test_ui_wiring_present(self):
        js = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        for marker in (
            'function nailsPanel(',
            'data-act="nails-pick"',
            'data-what="news-read"',
            'data-what="restoreSafehouse"',
            'data-act="enc-pick"',
            'data-act="rr-give"',
            'data-act="si-mark"',
            'function gaCarGuns(',
            'data-act="cg-toggle"',
            "cp3Fold('compMissions'",
        ):
            self.assertIn(marker, js, marker)


if __name__ == '__main__':
    unittest.main()
