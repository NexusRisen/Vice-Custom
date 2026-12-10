# Vice Custom - Unit tests for Streamer Mode backend config & UI logic (GNU GPL v3; see LICENSE).
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import app


class TestStreamerModeBackend(unittest.TestCase):
    def setUp(self):
        self._orig_data = app.DATA
        self._orig_cfg = dict(app.CFG)
        self._tmp = tempfile.TemporaryDirectory()
        app.DATA = Path(self._tmp.name)
        app.CFG.clear()

    def tearDown(self):
        app.DATA = self._orig_data
        app.CFG.clear()
        app.CFG.update(self._orig_cfg)
        self._tmp.cleanup()

    def test_defaults_and_toggle_persistence(self):
        self.assertEqual(app.streamer_state(), {'on': False, 'blurNude': True, 'blurIp': True})
        res = app.set_streamer_mode({'on': True})
        self.assertEqual(res, {'on': True, 'blurNude': True, 'blurIp': True})
        raw = json.loads((app.DATA / 'config.json').read_text(encoding='utf-8'))
        self.assertEqual(raw['streamerMode'], {'on': True, 'blurNude': True, 'blurIp': True})

        res2 = app.set_streamer_mode({'blurNude': False})
        self.assertEqual(res2, {'on': True, 'blurNude': False, 'blurIp': True})

        res3 = app.set_streamer_mode({'on': False, 'blurIp': False})
        self.assertEqual(res3, {'on': False, 'blurNude': False, 'blurIp': False})

    def test_public_state_exposes_streamer_mode(self):
        app.set_streamer_mode({'on': True})
        st = app.public_state()
        self.assertEqual(st['streamerMode'], {'on': True, 'blurNude': True, 'blurIp': True})

    def test_validation(self):
        with self.assertRaises(ValueError):
            app.set_streamer_mode({})
        with self.assertRaises(ValueError):
            app.set_streamer_mode({'on': 'yes'})
        with self.assertRaises(ValueError):
            app.set_streamer_mode({'blurIp': 1})

    def test_frontend_streamer_js_redaction_and_nude_detector(self):
        js = (ROOT / 'ui' / 'streamer.js').read_text(encoding='utf-8')
        harness = r"""
        const store = new Map();
        global.localStorage = { getItem: k => store.get(k) ?? null, setItem: (k, v) => store.set(k, String(v)) };
        global.CustomEvent = class CustomEvent { constructor(t, o) { this.type = t; this.detail = o?.detail; } };
        global.window = { dispatchEvent() {} };
        global.document = {
          body: { classList: { toggle() {} } },
          getElementById: () => null,
          querySelectorAll: () => [],
          addEventListener() {}
        };
        """ + js + r"""
        const S = global.window.VCStreamer;
        S.bind({ getSecrets: () => ['PS5-DevRoom', 'MyGamertag99', '2533274812345678'] });

        // Off by default: no redaction
        const sample = 'Host 192.168.1.44 fe80::1234:abcd MAC aa:bb:cc:dd:ee:ff C:\\Users\\devry\\AppData\\Local\\ViceCustom\\consoles\\BC3329615724 account_id=0123456789abcdef PS5-DevRoom MyGamertag99 2533274812345678 127.0.0.1';
        if (S.redact(sample) !== sample) throw new Error('Should not redact while off');

        // Turn on
        S.save({ on: true, blurNude: true, blurIp: true });
        const red = S.redact(sample);
        for (const leak of ['192.168.1.44', 'fe80::1234:abcd', 'aa:bb:cc:dd:ee:ff', 'devry', 'BC3329615724', '0123456789abcdef', 'PS5-DevRoom', 'MyGamertag99', '2533274812345678']) {
          if (red.includes(leak)) throw new Error('Leaked sensitive value: ' + leak + ' in ' + red);
        }
        if (!red.includes('127.0.0.1')) throw new Error('Loopback 127.0.0.1 should remain visible');

        // Nude detection tests
        const metaMap = {
          shirt1: { cat: 'tops', name: 'White T-Shirt' },
          jeans1: { cat: 'bottoms', name: 'Blue Jeans' },
          bikini1: { cat: 'underwear', name: 'Neon Bikini Top' },
          dress1: { cat: 'tops', name: 'Red Evening Dress' },
          shoes1: { cat: 'shoes', name: 'White Sneakers' },
        };
        const getMeta = id => metaMap[id] || null;
        if (!S.isOutfitNude('lucia', [], '', getMeta, {})) throw new Error('Empty outfit must be blurred');
        if (!S.isOutfitNude('lucia', ['shirt1'], '', getMeta, {})) throw new Error('Missing bottoms must be blurred');
        if (!S.isOutfitNude('lucia', ['jeans1'], '', getMeta, {})) throw new Error('Missing top must be blurred');
        if (!S.isOutfitNude('lucia', ['bikini1', 'jeans1'], '', getMeta, {})) throw new Error('Underwear top must be blurred');
        if (!S.isOutfitNude('lucia', ['shirt1', 'jeans1'], '', getMeta, { loading: true })) throw new Error('Loading bare base must be blurred');
        if (!S.isOutfitNude('lucia', ['shoes1'], '', getMeta, { wearSingle: true })) throw new Error('Single shoes on bare body must be blurred');
        if (S.isOutfitNude('lucia', ['shirt1', 'jeans1'], '', getMeta, {})) throw new Error('Clothed outfit should NOT be blurred');
        if (S.isOutfitNude('lucia', ['dress1'], '', getMeta, {})) throw new Error('Full dress should NOT be blurred');
        if (S.isOutfitNude('lucia', ['dress1'], '', getMeta, { wearSingle: true })) throw new Error('Full dress single preview should NOT be blurred');
        console.log('NODE_STREAMER_OK');
        """
        cp = subprocess.run(['node', '-e', harness], capture_output=True, text=True, check=False)
        self.assertEqual(cp.returncode, 0, msg=cp.stderr + cp.stdout)
        self.assertIn('NODE_STREAMER_OK', cp.stdout)


if __name__ == '__main__':
    unittest.main()
