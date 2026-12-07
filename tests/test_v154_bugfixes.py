"""Regression tests for v1.54.0 bug fixes:
- Windows Firewall netsh script CRLF handling (winfirewall.py)
- Police spec combined with plate/upgrade edits in the same request (garage.py)
- Copy to other saves preserving experimental and ScooterBrothers calls (copyedits.py)
- Garage draft tidying when a car is removed/replaced by spot or shared car (ui/app.js)
- Data channel listener clean shutdown when closed (vendor/poc/dt_source.py)
"""
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(ROOT / 'vendor'))

import copyedits
import featurelib as fl
import garage
import money
import winfirewall as W
from poc import dt_source

UI = ROOT / 'ui' / 'app.js'
J = money.joaat
BISON = J('bison1800')
BUZZARD = J('buzzard')
BANSHEE = J('banshee')


class WinFirewallNewlines(unittest.TestCase):
    def test_allow_writes_single_crlf_without_double_cr(self):
        written = {}

        def fake_run(cmd, **kw):
            script = cmd[-1]
            if 'Start-Process' in script and "'netsh.exe'" in script:
                import re
                path = re.search(r"'-f', '\"(.+?)\"'", script)[1]
                written['bytes'] = Path(path).read_bytes()
                return subprocess.CompletedProcess(cmd, 0, '', '')
            return subprocess.CompletedProcess(cmd, 0, '{}', '')

        with tempfile.TemporaryDirectory() as td:
            W.allow(td, r'C:\Save Garage\app\python\python.exe', run=fake_run, public=True, private=True)
        raw = written.get('bytes', b'')
        self.assertIn(b'localport=1004-1005\r\n', raw)
        self.assertIn(b'localport=1006\r\n', raw)
        self.assertNotIn(b'\r\r\n', raw)


class CopyEditsGarageExperimental(unittest.TestCase):
    def _fake_dst(self, owned_models=()):
        return {
            'problem': None,
            'properties': [],
            'catalogue': [{'model': '%08x' % m, 'owned': m in owned_models} for m in garage.MODELS],
            'editionCars': [],
        }

    def test_scooterbrothers_and_armed_keep_experimental_and_ignore_have_models(self):
        choice = {
            'add': [{'model': fl.hexid(BUZZARD), 'slotModel': fl.hexid(BANSHEE), 'armed': True, 'spot': '00000040:0'}],
            'experimental': True,
        }
        with patch.object(garage, 'read', return_value=self._fake_dst(owned_models=(BUZZARD,))):
            out = copyedits._garage(b'', choice, [])
        self.assertTrue(out.get('experimental'))
        self.assertEqual(len(out.get('add') or []), 1)
        self.assertEqual(out['add'][0]['slotModel'], fl.hexid(BANSHEE))
        self.assertTrue(out['add'][0]['armed'])
        self.assertNotIn('spot', out['add'][0])

    def test_record_none_keeps_experimental(self):
        choice = {'add': [{'model': fl.hexid(BISON), 'record': 'none'}], 'experimental': True}
        with patch.object(garage, 'read', return_value=self._fake_dst()):
            out = copyedits._garage(b'', choice, [])
        self.assertTrue(out.get('experimental'))
        self.assertEqual(len(out.get('add') or []), 1)

    def test_unseen_native_donor_keeps_experimental(self):
        unseen = next(
            mh for mh, m in garage.MODELS.items()
            if mh not in garage.HELD_BACK and m['tag'] == 'garage_unseen'
            and mh not in garage.SPECIAL_VEHICLES
            and (garage._donor(mh, False) or {}).get('source') not in (None, 'gamedata')
        )
        choice = {'add': [{'model': fl.hexid(unseen)}], 'experimental': True}
        with patch.object(garage, 'read', return_value=self._fake_dst()):
            out = copyedits._garage(b'', choice, [])
        self.assertTrue(out.get('experimental'))
        self.assertEqual(len(out.get('add') or []), 1)

    def test_ordinary_garage_seen_car_does_not_force_experimental(self):
        choice = {'add': [{'model': fl.hexid(BISON)}], 'experimental': True}
        with patch.object(garage, 'read', return_value=self._fake_dst()):
            out = copyedits._garage(b'', choice, [])
        self.assertNotIn('experimental', out)
        self.assertEqual(len(out.get('add') or []), 1)


class GarageSpecsOrdering(unittest.TestCase):
    def test_specs_split_order_off_before_mods_and_on_after_plates(self):
        # Verify _apply runs specs_off before mods/sirens/plates/upgrades and specs_on last.
        calls = []
        base = b'fake-save'
        req = {
            'remove': [], 'replace': [], 'untrack': [], 'mods': [{'key': 1}], 'sirens': [{'key': 1}],
            'specs': [{'key': 1, 'police': False}, {'key': 2, 'police': True}],
            'add': [], 'give': [], 'plates': [], 'upgrades': [], 'untag': [], 'owners': [], 'moves': [],
            'experimental': True, 'autosave': False, 'ledger': True, 'tracker': False,
        }

        def rec(name):
            def fn(b, r):
                calls.append((name, [(x['key'], x['police']) for x in r.get('specs', ())] if name == 'specs' else None))
                return b, []
            return fn

        with patch.object(garage, '_apply_specs', side_effect=rec('specs')), \
             patch.object(garage, '_apply_mods', side_effect=rec('mods')), \
             patch.object(garage, '_apply_sirens', side_effect=rec('sirens')):
            garage._apply(base, req)
        self.assertEqual(calls, [
            ('specs', [(1, False)]),
            ('mods', None),
            ('sirens', None),
            ('specs', [(2, True)]),
        ])


TIDY_SCRIPT = r"""
const assert = require('node:assert/strict');
const js = require('node:fs').readFileSync(process.argv[1], 'utf8');
const take = (a, b) => js.slice(js.indexOf(a), js.indexOf(b));
const spotA = '00000040:0', spotB = '00000040:1', spotC = '00000040:2';
const vehicles = [
  {key: '00000001', spotId: spotA, model: '17b17bf8', plateEdit: true, upgradeEdit: true, modEdit: true, sirenEdit: true, ownerEdit: true, specEdit: true, policeSpec: false, untagEdit: true, trackerEdit: true},
  {key: '00000002', spotId: spotB, model: '17b17bf8', plateEdit: true, upgradeEdit: true, modEdit: true, sirenEdit: true, ownerEdit: true, specEdit: true, policeSpec: false, untagEdit: true, trackerEdit: true},
  {key: '00000003', spotId: spotC, model: '17b17bf8', plateEdit: true, upgradeEdit: true, modEdit: true, sirenEdit: true, ownerEdit: true, specEdit: true, policeSpec: false, untagEdit: true, trackerEdit: true},
];
const S = {drafts: {}, garage: {save: {vehicles, spots: [{id: spotA}, {id: spotB}, {id: spotC}]}}};
const draftOf = file => S.drafts[file];
const gaPlan = () => ({bad: []});
const gaNeedsExp = () => false;
const gaCarAt = () => ({label: 'Bison 1800'});
const gaLooseCar = () => ({label: 'Bison 1800', from: 'phone list'});
const gaIndex = () => ({byId: new Map()});
const gaVariant = () => null;
const gaSirenOk = x => (x && (x.bar !== undefined || x.livery || x.lights || x.sound) ? x : null);
const wdKey = () => '';
eval(take('  function seedDraft(s)', '  const draftList') +
     take('  const gaDraft =', '  // a plate as read()') +
     take('  function gaTidy(file)', '  const gaTagChip') +
     take('  function gaLooseId(v)', '  // the Dominator Buggy') + `
  S.drafts.save = {garage: {
    add: {}, give: {},
    plates: {
      '00000001': {key: '00000001', from: 'AAA 111', to: 'BBB 222'},
      '00000002': {key: '00000002', from: 'AAA 111', to: 'CCC 333'},
      '00000003': {key: '00000003', from: 'AAA 111', to: 'DDD 444'},
    },
    upgrades: {'00000001': ['turbo'], '00000002': ['turbo'], '00000003': ['turbo']},
    mods: {'00000001': {spoiler: '11111111'}, '00000002': {spoiler: '11111111'}, '00000003': {spoiler: '11111111'}},
    sirens: {'00000001': {bar: null}, '00000002': {bar: null}, '00000003': {bar: null}},
    owners: {'00000001': 'jason', '00000002': 'jason', '00000003': 'jason'},
    specs: {'00000001': true, '00000002': true, '00000003': true},
    untag: {'00000001': true, '00000002': true, '00000003': true},
    untrack: {'00000001': true, '00000002': true, '00000003': true},
    // spotA removed by spotId, spotB replaced by a shared car, spotC untouched
    remove: {[spotA]: {ident: spotA}},
    replace: {},
    shared: {'1': {uid: '1', car: {model: '17b17bf8'}, replace: spotB}},
    moves: [], exp: true, seq: 1
  }};
  gaTidy('save');
  const g = S.drafts.save.garage;
  for (const field of ['plates', 'upgrades', 'mods', 'sirens', 'owners', 'specs', 'untag', 'untrack']) {
    assert.deepEqual(Object.keys(g[field]), ['00000003'], field + ' kept stale edit for removed/shared-replaced car');
  }
`);
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class GarageTidyGoingIds(unittest.TestCase):
    def test_gaTidy_drops_per_car_edits_on_spot_remove_and_shared_replace(self):
        result = subprocess.run(['node', '-e', TIDY_SCRIPT, str(UI)], capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)


class DataServerShutdown(unittest.TestCase):
    def test_closed_listener_exits_cleanly_without_exception(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.bind(('127.0.0.1', 0))
        s.listen(1)
        errors = []

        def run():
            try:
                dt_source.data_server(s, '127.0.0.1', 0)
            except BaseException as e:
                errors.append(e)

        t = threading.Thread(target=run, daemon=True)
        t.start()
        s.close()
        t.join(timeout=2.0)
        self.assertFalse(t.is_alive())
        self.assertEqual(errors, [])


if __name__ == '__main__':
    unittest.main()
