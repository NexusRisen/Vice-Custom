"""Verification tests for the 6 ported gameplay features:
nails, safehouse, newsapp, encounters, rangerewards, and shopintros."""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'engine'))

import app  # noqa: E402
import encounters  # noqa: E402
import nails  # noqa: E402
import newsapp  # noqa: E402
import rangerewards  # noqa: E402
import safehouse  # noqa: E402
import savedit  # noqa: E402
import shopintros  # noqa: E402


class TestPortedFeatures(unittest.TestCase):
    def test_modules_expose_read_and_apply(self):
        for mod in (nails, safehouse, newsapp, encounters, rangerewards, shopintros):
            self.assertTrue(callable(getattr(mod, 'read', None)), mod.__name__)
            self.assertTrue(callable(getattr(mod, 'apply', None)), mod.__name__)

    def test_savedit_and_app_whitelists(self):
        for key in ('shopIntros', 'rangeRewards', 'encounters'):
            self.assertIn(key, savedit.COMPLETION_KEYS)
        self.assertIn('news', app.WORLD_KEYS)

    def test_parse_edits_accepts_new_keys(self):
        body = {
            'nails': {'experimental': True, 'lucia': {'manicure': 'clear'}},
            'restoreSafehouse': {'experimental': True},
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
        ):
            self.assertIn(marker, js, marker)


if __name__ == '__main__':
    unittest.main()
