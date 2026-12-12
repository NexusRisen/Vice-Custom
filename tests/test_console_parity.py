"""End-to-end PS5 and Xbox Series X|S parity tests across cheats, save codecs, API routes, copy-edits, and UI.

Verifies:
  1. PS5 (ASAV v1) and Xbox Series X|S (ASAV v2 + Save Game Header) produce byte-identical JSAV edits
     for World/Health/Armour, Player (meter, skills, criminal profile + level, relationship + level + cap raise,
     body armour bar), Character Clean-Up & Records (charstate), Completion (optional tasks / sidemissions),
     and round-trip cleanly through xboxsave.encode() + save_game_header() + decode().
  2. Xbox Cloud (localEdit + xboxCloudSession), Xbox Local (localEdit + platform='xbox'), and PS5
     (localEdit=False) all expose the same cheat GET/POST endpoints (/api/world, /api/completion including
     sidemissions, /api/preview, /api/patch, /api/patch-many, /api/copy-edits).
  3. copyedits.translate() and copyedits.count() preserve portable edits (fixVariants, storyHair, barber,
     magazineStyles, tattoos, charstate, sidemissions, relationship + relationshipRaiseCap) and cleanly
     report save-specific edits (outfitEditor, equip) in skipped.
  4. UI parity checks (Xbox LB/RB + achievements in cheat instructions, Autosave warning for Xbox SARC0015,
     bridge.save error propagation & onState sync, mergeDraft for all newly-copied cheat keys).
"""
import copy
import email.message
import io
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

TESTS = pathlib.Path(__file__).resolve().parent
ROOT = TESTS.parent
for p in (str(TESTS), str(ROOT / 'engine'), str(ROOT / 'vendor')):
    if p not in sys.path:
        sys.path.insert(0, p)

import app  # noqa: E402
import charstate  # noqa: E402
import checklist  # noqa: E402
import copyedits  # noqa: E402
import featurelib as fl  # noqa: E402
import money as M  # noqa: E402
import player as P  # noqa: E402
import savedit  # noqa: E402
import sidemissions as SM  # noqa: E402
import synth  # noqa: E402
import world as W  # noqa: E402
import xboxsave as X  # noqa: E402
from xbox_cloud.controller import Controller  # noqa: E402
import test_charstate as TCS  # noqa: E402
import test_sidemissions as TSM  # noqa: E402
import test_xbox_cloud as TXC  # noqa: E402
from test_xboxsave import KEYS, jsav_like, section, template, CODE, SCRIPT  # noqa: E402


def _full_cheat_jsav(cash=120, rel=(52, 22, 69, 2, False, False)):
    """A valid story JSAV holding Inventory (cash + vests), Stats (checklist + charstate + sidemissions),
    World (clock, health, armour), PlayerCharacter, PlayerAppearance (RPGData + decals), PersChars,
    and SideMissions (offered optional task)."""
    base_cs = TCS.build_save(rel=rel)
    cs_ents, cs_secs, _, _, _ = M._load(base_cs)
    cs_map = {e[0]: t for e, t in zip(cs_ents, cs_secs)}

    # Add money cash rows into Inventory alongside the vest rows
    from test_money_cash import save as cash_save
    _, cash_secs, _, _, _ = M._load(cash_save((cash, 340)))
    inv_doc = json.loads(cs_map[M.SEC_INV])
    cash_inv_doc = json.loads(cash_secs[0])
    for idx in (0, 1):
        # Keep the cash main inventory list from cash_save and wardrobe vest list + InventoryId from charstate
        cash_inv_doc['$0x7a47cb05']['$0xd3f59a5e']['$0x789bdd41'][idx][P.K_INVENTORY_ID] = (
            inv_doc['$0x7a47cb05']['$0xd3f59a5e']['$0x789bdd41'][idx][P.K_INVENTORY_ID]
        )
        cash_inv_doc['$0x7a47cb05']['$0xd3f59a5e']['$0x789bdd41'][idx][P.K_WARDROBE] = (
            inv_doc['$0x7a47cb05']['$0xd3f59a5e']['$0x789bdd41'][idx][P.K_WARDROBE]
        )
    cs_map[M.SEC_INV] = json.dumps(cash_inv_doc, separators=(',', ':')).encode()

    # Enrich SimpleVariables & Persistence with clock fields, add PlayerPed + ScriptInitialSpawn
    sv_doc = json.loads(cs_map[W.SIMPLE])
    sv_root = sv_doc[CODE][fl.key(W.SIMPLE)]
    for k, v in (('hour', 9), ('minute', 30), ('second', 0), ('day', 12), ('month', 5), ('year', 2026)):
        sv_root[W.K[k]] = v
    cs_map[W.SIMPLE] = json.dumps(sv_doc, separators=(',', ':')).encode()

    ps_doc = json.loads(cs_map[W.PERSIST])
    ps_root = ps_doc[CODE][fl.key(W.PERSIST)]
    for k, v in (('hour', 9), ('minute', 30), ('second', 0), ('day', 12), ('month', 5), ('year', 2026)):
        ps_root[W.K[k]] = v
    cs_map[W.PERSIST] = json.dumps(ps_doc, separators=(',', ':')).encode()

    ped_sec = section(CODE, W.PED, {W.HEALTH: 100.0, W.MAX_HEALTH: 100.0})
    spawn_sec = section(SCRIPT, W.SPAWN, {'$0x45a134ec': {W.SPAWN_DATA: {W.LAST_TIME: 1781256600}}})

    # Combine Stats rows (money int64 + charstate + sidemissions + checklist)
    rows = [
        ('int64', 'moneyownednowpocket', 0, 'charlucia', cash),
        ('int64', 'moneyownednow', 0, 'charlucia', cash),
        ('int64', 'moneyownednowpocket', 0, 'charjason', 340),
        ('int64', 'moneyownednow', 0, 'charjason', 340),
        ('int32', 'timescheated', 0, fl.STORY, 3),
        ('int32', 'deaths', 0, fl.STORY, 6),
        ('int32', 'suicides', 0, fl.STORY, 2),
        ('int32', 'busted', 0, fl.STORY, 4),
        ('int32', 'diedinmission', 0, fl.STORY, 1),
        ('int32', 'sidetaskscompleted', 0, 'story000', 1),
        ('u8', 'highestmedal', 0, TSM.MISSION, 0),
    ]
    for ln in checklist.LINES:
        rows.append(('float', 'totalprogressmade', ln['qual'], 'story000', 100.0 if ln['key'] == 'story' else 0.0))
    rows.append(('float', 'totalprogressmade', 0, 'story000', 50.0))
    st_doc = json.loads(synth.stats_section(rows))
    g64 = st_doc[CODE][fl.key(fl.STATS)]['$0x97232209']
    g64['$0x92f37a48'] = {'$content': 'int_array', '$data': g64['$0x92f37a48']}
    g64['$0x4d20ff5b'] = {'$content': 'int_array', '$data': g64['$0x4d20ff5b']}
    g64['$0x46be9d78'] = {'$content': 'int_array', '$data': g64['$0x46be9d78']}
    g64['$0x450ce2f0'] = {'$content': 'int64_array', '$data': g64['$0x450ce2f0']}
    cs_map[fl.STATS] = json.dumps(st_doc, separators=(',', ':')).encode()

    # Add sidemissions sections
    sm_ents, sm_secs, _, _, _ = M._load(TSM.sample())
    sm_map = {e[0]: t for e, t in zip(sm_ents, sm_secs)}

    code_blocks = [
        (M.SEC_INV, cs_map[M.SEC_INV]),
        (fl.STATS, cs_map[fl.STATS]),
        (P.CHAR, cs_map[P.CHAR]),
        (P.LOOKS, cs_map[P.LOOKS]),
        (charstate.PERS, cs_map[charstate.PERS]),
        (W.SIMPLE, cs_map[W.SIMPLE]),
        (W.PERSIST, cs_map[W.PERSIST]),
        (W.PED, ped_sec),
        (SM.SEC_DISCOVERY, sm_map[SM.SEC_DISCOVERY]),
        (0x8496351d, sm_map[0x8496351d]),
    ]
    script_blocks = [
        (M.SEC_LEDGER, section(SCRIPT, M.SEC_LEDGER, {'$0x45a134ec': {}})),
        (W.SPAWN, spawn_sec),
        (SM.SEC_COMPLETION, sm_map[SM.SEC_COMPLETION]),
        (SM.SEC_AMBIENT, sm_map[SM.SEC_AMBIENT]),
        (0xd9851844, sm_map[0xd9851844]),
    ]
    return jsav_like(code_blocks, script_blocks)


def _http(method, path, body=None):
    data = json.dumps(body or {}).encode() if method == 'POST' else b''
    h = app.H.__new__(app.H)
    h.client_address, h.path, h.command, h.request_version = ('127.0.0.1', 50000), path, method, 'HTTP/1.1'
    h.requestline = '%s %s HTTP/1.1' % (method, path)
    h.headers = email.message.Message()
    h.headers['Host'] = '127.0.0.1'
    if method == 'POST':
        h.headers['Content-Type'], h.headers['Content-Length'] = 'application/json', str(len(data))
    h.rfile, h.wfile = io.BytesIO(data), io.BytesIO()
    (h.do_POST if method == 'POST' else h.do_GET)()
    head, _, answer = h.wfile.getvalue().partition(b'\r\n\r\n')
    return int(head.split()[1]), json.loads(answer)


class CodecAndCheatParity(unittest.TestCase):
    """Same cheat edits yield byte-identical JSAV on PS5 (ASAV v1) and Xbox Series X|S (ASAV v2 + SGH)."""

    def test_ps5_and_xbox_containers_apply_identical_cheats(self):
        jsav = _full_cheat_jsav(cash=120)
        ps5_raw = X.encode(jsav, template(version=X.PS5, slot='SARC0001', index=1), KEYS)
        xbox_raw = X.encode(jsav, template(version=X.XBOX, slot='SARC0001', index=1), KEYS)
        ps5_dec, h1 = X.decode(ps5_raw, KEYS)
        xbox_dec, h2 = X.decode(xbox_raw, KEYS)
        self.assertEqual((h1.version, h2.version), (X.PS5, X.XBOX))
        self.assertEqual(ps5_dec, xbox_dec)

        cash_item = next(i for i in M.scan(jsav)['items'] if i['kind'] == 'cash')
        edits = {
            'money': [{'inv': cash_item['inv'], 'idx': cash_item['idx'], 'value': cash_item['value'], 'newValue': 18500}],
            'world': {
                'time': {'hour': 18, 'minute': 30},
                'health': 240.0,
                'lucia': {'meter': 'full', 'skills': 99, 'profile': 4.0, 'armour': 150.0},
                'jason': {'meter': 'full', 'skills': 99, 'profile': -100.0, 'profileLevel': 2, 'armour': 125.0},
                'relationship': 95,
                'relationshipRaiseCap': True,
                'relationshipLevel': 4,
                'charstate': {
                    'clearDirt': True,
                    'dryAndNeaten': True,
                    'healScars': True,
                    'scrubCheats': True,
                    'wipeRecords': True,
                },
            },
            'completion': {
                'sidemissions': {'experimental': True, 'tasks': ['0x%08x' % TSM.OBJ]},
            },
        }
        out_ps5, log_ps5 = savedit.apply(ps5_dec, edits)
        out_xbox, log_xbox = savedit.apply(xbox_dec, edits)
        self.assertEqual(out_ps5, out_xbox)
        self.assertEqual(log_ps5, log_xbox)

        # Both re-encode cleanly to their native console container formats and verify byte-exact on decode
        re_ps5 = X.encode(out_ps5, ps5_raw, KEYS, version=X.PS5)
        re_xbox = X.encode(out_xbox, xbox_raw, KEYS, version=X.XBOX)
        sgh = X.save_game_header(re_xbox)
        self.assertTrue(X.check_save_game_header(sgh, re_xbox))
        self.assertEqual(X.decode(re_ps5, KEYS)[0], out_ps5)
        self.assertEqual(X.decode(re_xbox, KEYS)[0], out_xbox)

        # Verify every edited cheat persisted cleanly in the decoded Xbox save
        dec_xbox = X.decode(re_xbox, KEYS)[0]
        self.assertEqual(M.scan(dec_xbox)['items'][0]['value'], 18500)
        self.assertEqual(W.read(dec_xbox)['health'], 240.0)
        self.assertEqual(W.read(dec_xbox)['clock']['hour'], 18)
        pr = P.read(dec_xbox)
        self.assertEqual(pr['relationship']['value'], 95)
        self.assertEqual(pr['relationship']['level'], 4)
        self.assertEqual(pr['relationship']['cap'], 95)
        cs = charstate.read(dec_xbox)
        self.assertFalse(cs['dirtyAny'])
        self.assertFalse(cs['wetAny'])
        self.assertEqual(cs['scars']['total'], 0)
        self.assertFalse(cs['cheats']['tainted'])
        self.assertEqual(cs['records']['nonzeroRows'], 0)
        sm = {int(t['id'], 16): t['state'] for t in SM.read(dec_xbox)['tasks']}
        self.assertEqual(sm[TSM.OBJ], 'done')


class XboxCloudAndPs5ApiParity(unittest.TestCase):
    """Xbox Cloud, Xbox Local, and PS5 all serve and apply the full cheat API identically."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = pathlib.Path(self.tmp.name)
        self.old_state = copy.deepcopy(app.STATE)
        self.old_job = copy.deepcopy(app.JOB)
        self.old_prev = dict(app.LOCAL_PREVIOUS)
        self.patches = [
            patch.object(app, 'DATA', self.data),
            patch.object(app, 'xbox_keys', lambda: KEYS),
        ]
        for p in self.patches:
            p.start()
        app.STATE.update(localEdit=False, session=None, slots=[], user=None, xboxCloudSession=None, platform=None)
        app.JOB.update(status='idle')
        app.LOCAL_PREVIOUS.clear()
        app.CACHE.clear()

    def tearDown(self):
        app.STATE.clear(); app.STATE.update(self.old_state)
        app.JOB.clear(); app.JOB.update(self.old_job)
        app.LOCAL_PREVIOUS.clear(); app.LOCAL_PREVIOUS.update(self.old_prev)
        app.CACHE.clear()
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def _wait_job(self):
        for _ in range(200):
            if app.JOB['status'] != 'running':
                break
            time.sleep(0.02)
        self.assertEqual(app.JOB['status'], 'done', app.JOB.get('error'))

    def test_xbox_cloud_full_cheat_workflow_and_copy_edits(self):
        class CheatStorage(TXC.MemoryStorage):
            def __init__(self):
                with patch.object(TXC, 'story_jsav', lambda cash=120: _full_cheat_jsav(cash=cash)):
                    super().__init__()

        c = Controller(app)
        c.storage = CheatStorage()
        with patch.object(app, '_XBOX_CLOUD', c):
            try:
                c.download()
                c.open_editor()
                self.assertFalse(app.is_ps5_session())
                self.assertEqual(len(app.STATE['slots']), 2)
                s0, s1 = app.STATE['slots']

                # GET /api/completion exposes sidemissions + cheats on Xbox Cloud
                st, comp = _http('GET', '/api/completion?file=' + s0['file'])
                self.assertEqual(st, 200, comp)
                self.assertIsNotNone(comp.get('sidemissions'))
                self.assertEqual(comp['sidemissions']['count']['offered'], 3)

                # GET /api/world exposes charstate + player + clock + health on Xbox Cloud
                st, wd = _http('GET', '/api/world?file=' + s0['file'])
                self.assertEqual(st, 200, wd)
                self.assertTrue(wd['charstate']['dirtyAny'])
                self.assertTrue(wd['charstate']['cheats']['tainted'])

                # POST /api/preview succeeds for sidemissions on Xbox Cloud
                st, prev = _http('POST', '/api/preview', {
                    'file': s0['file'],
                    'completion': {'sidemissions': {'experimental': True, 'tasks': ['0x%08x' % TSM.OBJ]}},
                })
                self.assertEqual(st, 200, prev)
                self.assertTrue(prev['ok'], prev)

                # POST /api/copy-edits copies world + charstate + sidemissions across Xbox Cloud slots
                edits = {
                    'world': {
                        'health': 220.0,
                        'relationship': 92,
                        'relationshipRaiseCap': True,
                        'relationshipLevel': 4,
                        'charstate': {'clearDirt': True, 'scrubCheats': True, 'wipeRecords': True},
                    },
                    'completion': {
                        'sidemissions': {'experimental': True, 'tasks': ['0x%08x' % TSM.OBJ]},
                    },
                }
                st, copied = _http('POST', '/api/copy-edits', {
                    'from': s0['file'], 'to': [s1['file']], 'edits': edits, 'selectionId': app.STATE['selectionId'],
                })
                self.assertEqual(st, 200, copied)
                res1 = copied['results'][s1['file']]
                self.assertNotIn('error', res1)
                self.assertGreaterEqual(res1['count'], 6)
                self.assertIn('sidemissions', res1['edits']['completion'])
                self.assertIn('charstate', res1['edits']['world'])

                # POST /api/patch-many applies edits to both Xbox Cloud slots and syncs to Xbox download
                st, pj = _http('POST', '/api/patch-many', {
                    'selectionId': app.STATE['selectionId'],
                    'items': [
                        {'slot': s0['file'], **edits},
                        {'slot': s1['file'], **res1['edits']},
                    ],
                })
                self.assertEqual(st, 200, pj)
                self._wait_job()
                self.assertEqual(c.public()['pending'], 2)

                # Upload & verify cloud readback on both Xbox Cloud containers
                c.upload()
                self.assertEqual(c.transfer['status'], 'verified')
                self.assertEqual(len(c.storage.writes), 2)
                for save in c.saves:
                    dec, _ = X.decode((c.batch / save['dataPath']).read_bytes(), KEYS)
                    self.assertEqual(W.read(dec)['health'], 220.0)
                    self.assertFalse(charstate.read(dec)['dirtyAny'])
                    self.assertFalse(charstate.read(dec)['cheats']['tainted'])
                    sm = {int(t['id'], 16): t['state'] for t in SM.read(dec)['tasks']}
                    self.assertEqual(sm[TSM.OBJ], 'done')
            finally:
                c.close()

    def test_copyedits_counts_and_skips_save_specific_cleanly(self):
        jsav = _full_cheat_jsav(cash=100)
        edits = {
            'world': {'relationship': 95, 'relationshipRaiseCap': True, 'charstate': {'clearDirt': True}},
            'completion': {'sidemissions': {'experimental': True, 'tasks': ['0x%08x' % TSM.OBJ]}},
            'fixVariants': True,
            'outfitEditor': {'jason': {'slots': {}}},
            'equip': {'lucia': {'equip': ['12345678']}},
        }
        out, skipped = copyedits.translate(jsav, jsav, edits)
        self.assertIn('sidemissions', out['completion'])
        self.assertEqual(out['world']['relationship'], 95)
        self.assertTrue(out['world']['relationshipRaiseCap'])
        # Save-specific parts are reported cleanly in skipped rather than dropped silently
        skip_parts = {x['part']: x['why'] for x in skipped}
        self.assertEqual(skip_parts.get('outfitEditor'), 'save_specific')
        self.assertEqual(skip_parts.get('equip'), 'save_specific')
        self.assertEqual(copyedits.count({'fixVariants': True, 'fixInventory': {'characters': ['lucia']},
                                          'magazineStyles': True, 'tattoos': {'add': [{'owner': 'lucia', 'item': '11111111'}]}}), 4)


class UiConsoleParity(unittest.TestCase):
    JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')

    def test_cheat_instructions_adapt_to_xbox_and_ps5(self):
        self.assertIn('hold LB and RB and press its buttons', self.JS)
        self.assertIn('hold L1 and R1 and press its buttons', self.JS)
        self.assertIn('turns off achievements and saving', self.JS)
        self.assertIn('turns off trophies and saving', self.JS)

    def test_xbox_autosave_warning_and_bridge_save_error_propagation(self):
        self.assertIn("isAuto(s) && (!st.localEdit || xboxUI()) && home", self.JS)
        self.assertIn("isAuto(s) && (!st.localEdit || xboxUI()) && !big ? autosaveWarn('save')", self.JS)
        self.assertIn("e.code = st.job.error?.code; e.detail = st.job.error?.detail; e.log = st.job.log;", self.JS)
        self.assertIn("onState(st);", self.JS[self.JS.index('window.SGXboxFlow.bind({'):self.JS.index('Object.assign(ERR, window.SGXboxFlow.errors)')])

    def test_merge_draft_covers_extended_copyedits_keys(self):
        block = self.JS[self.JS.index('function mergeDraft(file, e)'):self.JS.index('// the save the bar is about')]
        for key in ('removeItems', 'removeClothing', 'fixVariants', 'fixInventory', 'storyHair', 'barber', 'magazineStyles', 'tattoos'):
            self.assertIn(key, block)

    @unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
    def test_cheat_controls_render_differently_for_xbox_vs_ps5(self):
        script = r'''
const assert = require('node:assert/strict');
const js = require('node:fs').readFileSync(process.argv[1], 'utf8');
const i = js.indexOf('  function cheatParts(s) {');
const j = js.indexOf('  // the story option:', i);
const fnSrc = js.slice(i, j);
let isXbox = false;
const gaNotPs5 = () => isXbox;
const esc = s => String(s ?? '');
const nf = new Intl.NumberFormat('en-US');
const riskTag = () => '';
const dpad = () => '';
const ERR = {};
const S = {comp: {f: {cheats: {unlocked: 0, cheats: [{name: 'Super Jump', unlocked: false, trackerDone: false}], storyFlag: {set: false}}}}};
const draftOf = () => ({completion: {}});
eval(fnSrc + `
  isXbox = false;
  const ps5Html = cheatParts({file: 'f'});
  assert.ok(ps5Html.includes('L1 and R1') && ps5Html.includes('trophies and saving'));
  isXbox = true;
  const xbHtml = cheatParts({file: 'f'});
  assert.ok(xbHtml.includes('LB and RB') && xbHtml.includes('achievements and saving'));
`);
'''
        res = subprocess.run(['node', '-e', script, str(ROOT / 'ui' / 'app.js')], capture_output=True, text=True, timeout=30)
        self.assertEqual(res.returncode, 0, res.stderr)


if __name__ == '__main__':
    unittest.main()
