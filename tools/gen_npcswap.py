#!/usr/bin/env python3
# Vice Custom - Copyright (C) 2026 NexusRisen - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Generate engine/npcswapdata.py from gta6-hash-database-1.0.0 and GTA VI Explorer (six.mics.dev, used with permission).

Usage:
    python tools/gen_npcswap.py
    python tools/gen_npcswap.py --hash-db "C:\\Users\\devry\\OneDrive\\Desktop\\gta6-hash-database-1.0.0"
    python tools/gen_npcswap.py --check

Only genuine GTA VI ped archetypes are included:
  * Protagonists (player_lucia, player_jason, player_story000_00, player_story000_01, cs_lucia, cs_jason)
  * Story cast (cs_*, u_*) verified in gta6-hash-database-1.0.0 (ahmed605) or six.mics.dev Complete characters
  * Special creatures (sc_*) from six.mics.dev Complete characters
  * Street, gang, law & mission NPCs verified in gta6-hash-database-1.0.0 (ahmed605) cross-matched with six.mics.dev
  * Wildlife & animals (cr*) verified in gta6-hash-database-1.0.0 (ahmed605) & six.mics.dev Complete animals

Legacy GTA V-only strings (tarekmania-only), drawables/meshes (*_full, *_head_*), audio/props, null, and child/baby
peds are strictly excluded.
"""
import argparse
import glob
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'engine' / 'npcswapdata.py'
DEFAULT_HASH_DB = Path(r'C:\Users\devry\OneDrive\Desktop\gta6-hash-database-1.0.0')
CHARACTERS_URL = 'https://six.mics.dev/explorer/data/characters.json'
USER_AGENT = 'ViceCustom (+https://github.com/NexusRisen/Vice-Custom)'

SKIP_SUBSTRINGS = (
    '_head_', '_hair', '_beard', '_brows', '_lashes', '_lod', '_eyes', '_teeth', '_nm', '_diff',
    '_alt', '_main', '_base', '_top', '_bottom', '_filler', '_details', '_mr1_', '_fr1_', '_mb1_',
    '_fb1_', '_mo1_', '_fo1_', '_mk1_', '_fk1_', '_dmg_', '.awc', '.y', '.rpf', 'garment_', '_anim',
    '_clip', '_cut', '_audio', '_sfx', '_vfx', '_ptfx', '_tex', '_skel', '_cloth', '_bound',
    '_col', '_phys', '_mcs', '_rsc', '_seq', '_scene', '_dlg', '_speech', '_vo_', '_fur_', '_body_', '_eye_',
    '_feather_', '_tongue_', '_tail', '_gill_', '_costume_', '_harness_', '_cape_', '_rope', '_ears',
    '_neck', '_sight_', '_bumper_', '_mudguard_', '_sign_', '_bonfire_', '_fire_', '_branch_', '_prop_',
    '_int_', '_ext_', '_slod', '_children', '_siren_', '_mount_', '_pack', '_bag', '_shirt', '_pants',
    '_shoes', '_jacket', '_skirt', '_dress', '_hat', '_shades', '_ring', '_belt', '_vest', '_glove',
    '_boot', '_mask', '_helmet', '_badge', '_holster', '_piercing', '_wing', '_beak', '_claw', '_fin',
    '_horn', '_antler', '_mane', '_hoof', '_paw', '_shell', '_scale', '_saddle', '_collar', '_leash',
    '_corpse', '_roadkill', '_carcass', '_dead', '_skeleton', '_skull', '_meat', '_blood', '_wound',
    'cs_ex', 'cs_intro', 'cs_outro', 'cs_test', 'cs_prop', 'cs_veh', 'cs_wep',
)
# Token-bounded exclusions so names like cs_hitman, cs_cameron, cs_camila_fuentes, cs_mia_caminos,
# cs_lorena_caminos, cs_chester, cs_chester_fuller, cs_cullen, cs_mam_matthews, cs_mattia, cs_watchdealer
# are never falsely dropped while *_cam, *_full, *_hi, *_mat, *_watch asset meshes stay excluded.
SKIP_TOKEN_RE = re.compile(
    r'(?:_(?:cam|camera|chest|full|cull|hi|mat|material|watch)(?:_|\d|$)|^cs_cam(?:_|\d|$))'
)

EXCLUDED_EXACT = frozenset({
    'cs_null', 'contact', 'cs_kat_baby', 'cs_kats_kid', 'cs_baby', 'cs_kid', 'cs_child',
})
EXCLUDED_WORDS = ('_baby', '_kid', '_child', 'child', 'toddler', 'infant')

STREET_PREFIXES = (
    'aft_', 'ag_', 'ci_', 'cmp_', 'com_', 'csc_', 'css_', 'cti_', 'ex_', 'fro_', 'ft_', 'ho_', 'ie_',
    're_', 'le_', 'em_', 'gn_',
)

# Featured popular story / special / wildlife characters shown first in the picker
FEATURED_ORDER = (
    'player_lucia', 'player_jason', 'player_story000_00', 'player_story000_01',
    'cs_vicki', 'cs_mandy', 'cs_valentina', 'cs_cal', 'cs_raul', 'cs_brian_heder',
    'cs_boobie_ike', 'cs_drequan', 'cs_nastydimez_baelux', 'cs_nastydimez_roxyrashad',
    'cs_andy', 'cs_nicole', 'cs_wyman', 'cs_kent_paul', 'cs_cesar_navarro', 'cs_petra_navarro',
    'cs_danny', 'cs_iris', 'cs_evelyn', 'cs_shanese', 'cs_nate_bozer', 'cs_hitman', 'cs_ghost', 'cs_ricky_diaz',
    'cs_lori_heder', 'cs_donnie', 'cs_kordell_grant', 'cs_pete_galecki', 'cs_hammerlady',
    'cs_firewitch', 'cs_merman', 'cs_dj_tipdollaz',
    'sc_alien', 'sc_boss_demon', 'sc_exploder_demon', 'sc_fast_demon', 'sc_slow_demon',
    'crr_alligator_american_m_00', 'crr_alligator_twohead_m_00', 'crr_alligator_legendary_m_00',
    'crm_dog_bulldogfrench_m_00', 'crm_dog_shepherdgerman_m_00', 'crm_panther_florida_m_00',
    'crm_bear_polar_f_00', 'crf_shark_tiger_m_00', 'crm_dolphin_bottlenosecommon_m_00',
    'crb_flamingo_american_m_00', 'crb_eagle_bald_m_00',
)

CUSTOM_LABELS = {
    'player_lucia': 'Lucia (Player Default)',
    'player_jason': 'Jason (Player Default)',
    'player_story000_00': 'Lucia (Story Ped Archetype)',
    'player_story000_01': 'Jason (Story Ped Archetype)',
    'cs_lucia': 'Lucia (Cutscene Ped)',
    'cs_jason': 'Jason (Cutscene Ped)',
    'cs_drequan': "Dre'Quan",
    'cs_hitman': 'Niko Bellic (Hitman)',
    'cs_nate_bozer': 'Nate Bozer',
    'cs_watchdealer': 'Watch Dealer',
    'cs_nastydimez_baelux': 'Bae-Luxe (Real Dimez)',
    'cs_nastydimez_roxyrashad': 'Roxy Rashad (Real Dimez)',
    'cs_rafanavarro': 'Rafa Navarro',
    'cs_hammerlady': 'Hammer Lady',
    'cs_firewitch': 'Fire Witch',
    'cs_theimmigrator': 'The Immigrator',
    'cs_runthagauntlet': 'Run Tha Gauntlet',
    'cs_hotelwoman': 'Hotel Woman',
    'cs_facetat': 'Face Tat',
    'cs_cryptonut': 'Crypto Nut',
    'cs_dj_tipdollaz': 'DJ Tipdollaz',
    'cs_dj_pretzel': 'DJ Pretzel',
    'cs_dj_sj_manager': 'DJ SJ Manager',
    'cs_tal_dj_bd': 'DJ BD',
    'cs_tal_dj_sj': 'DJ SJ',
    'cs_dr_bill': 'Dr. Bill',
    'cs_dr_merle': 'Dr. Merle',
    'cs_dr_ray_dangelo': 'Dr. Ray D-Angelo',
    'cs_pisswasser_nein': 'Pißwasser Nein',
    'cs_vypertec': 'VyperTec',
    'cs_bj': 'BJ',
    'cs_kd': 'KD',
    'cs_dwnply': 'Dwnply',
    'sc_alien': 'Alien',
    'sc_boss_demon': 'Boss Demon',
    'sc_exploder_demon': 'Exploder Demon',
    'sc_fast_demon': 'Fast Demon',
    'sc_slow_demon': 'Slow Demon',
    'u_f_o_prolo_stefanie': 'Stefanie (Prologue)',
    'u_m_m_tower_able_00': 'Able (Tower)',
    'u_m_m_tower_raymond': 'Raymond (Tower)',
    'ie_polcc_m_00': 'Police Officer (Event)',
}

STREET_GROUP_LABELS = {
    'ie': 'Random Event',
    'cmp': 'Camp / Compound',
    'com': 'Encounter',
    'csc': 'Cutscene / Mission',
    'css': 'Story Scene',
    'ag': 'Agency / Security',
    'aft': 'Aftermath',
    'ho': 'Hangout / Activity',
    'fro': 'Front / Business',
    'cti': 'Crime / Event',
    'ex': 'Mission Extra',
    'ft': 'Side Task',
    'ci': 'City Ambient',
}

ANIMAL_GROUP = {
    'cra': 'Amphibian',
    'crb': 'Bird',
    'crc': 'Crustacean',
    'crf': 'Fish / Marine',
    'cri': 'Insect / Arachnid',
    'crm': 'Mammal',
    'crr': 'Reptile',
}

# Allowlisted six.mics.dev character/ped asset path patterns
SAFE_ASSET_RE = re.compile(
    r'^(?:peds|street_peds|glb|thumbs_hq)/[A-Za-z0-9_.-]+\.(?:glb|webp)(?:\?v=[A-Za-z0-9_-]{1,12})?$'
)


def joaat(s: str) -> int:
    h = 0
    for c in s.lower().encode('utf-8'):
        h = (h + c) & 0xFFFFFFFF
        h = (h + (h << 10)) & 0xFFFFFFFF
        h ^= (h >> 6)
    h = (h + (h << 3)) & 0xFFFFFFFF
    h ^= (h >> 11)
    h = (h + (h << 15)) & 0xFFFFFFFF
    return h


def _clean_asset(path: str) -> str:
    if not path or not isinstance(path, str):
        return ''
    p = path.strip()
    if p.startswith('assets/'):
        p = p[7:]
    if not SAFE_ASSET_RE.match(p):
        return ''
    return p


def _fetch_characters(url: str):
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode('utf-8'))


def _is_excluded(name: str, pretty: str = '') -> bool:
    low = name.lower()
    if low in EXCLUDED_EXACT:
        return True
    pl = (pretty or '').lower()
    if any(w in low for w in ('_baby', '_kid', '_child', '_mk1_', '_fk1_')):
        return True
    if any(w in pl for w in ('child', 'kid', 'baby', 'toddler')):
        return True
    return False


def _human_story_label(name: str) -> str:
    if name in CUSTOM_LABELS:
        return CUSTOM_LABELS[name]
    s = name
    if s.startswith('cs_'):
        s = s[3:]
    elif re.match(r'^u_[mf]_[a-z]_', s):
        s = s[6:]
    parts = [p for p in s.split('_') if p]
    words = []
    for p in parts:
        if p == 'dj':
            words.append('DJ')
        elif p == 'dr':
            words.append('Dr.')
        elif p == 'billysgang':
            words.append("(Billy's Gang)")
        elif p in ('sj', 'bd', 'kb', 'sk', 'sr', 'bu', 'vip'):
            words.append(p.upper())
        elif len(p) == 2 and p.isalpha() and p not in ('al', 'bo', 'ed', 'jo', 'ty'):
            words.append(p.upper())
        else:
            words.append(p.capitalize())
    return ' '.join(words)


def _human_animal_label(name: str, pretty: str = '') -> str:
    if name in CUSTOM_LABELS:
        return CUSTOM_LABELS[name]
    if pretty:
        return pretty
    m = re.match(r'^(cr[a-z])_([a-z0-9]+)_([a-z0-9_]+)_([mf])_(\d\d)$', name)
    if not m:
        return name.replace('_', ' ').title()
    _, kind, sub, sex, num = m.groups()
    sx = 'male' if sex == 'm' else 'female'
    var = f', var {int(num)}' if int(num) > 0 else ''
    return f'{kind.capitalize()} {sub.replace("_", " ").title()} ({sx}{var})'


def _human_street_label(name: str, pretty: str = '') -> str:
    if name in CUSTOM_LABELS:
        return CUSTOM_LABELS[name]
    parts = name.split('_')
    pref = parts[0]
    grp = STREET_GROUP_LABELS.get(pref, 'Street NPC')
    sex = ''
    num = ''
    core = parts[1:]
    if len(core) >= 2 and core[-2] in ('m', 'f') and core[-1].isdigit():
        sex = 'Male' if core[-2] == 'm' else 'Female'
        num = f' #{int(core[-1]) + 1}' if int(core[-1]) > 0 else ''
        core = core[:-2]
    tag = ' '.join(c.upper() if len(c) <= 3 else c.capitalize() for c in core if c)
    if pretty and '·' in pretty:
        extra = pretty.split('·', 1)[1].strip()
        return f'{grp}: {tag} ({extra}){num}' if tag else f'{grp} ({extra}){num}'
    desc = f'{grp}: {tag}' if tag else grp
    if sex:
        desc += f' ({sex}{num})'
    return desc


def build(hash_db: Path, chars_models: list):
    # Index six.mics.dev characters.json
    six_complete = {}
    six_heads = {}
    six_street = {}

    for m in chars_models:
        if not isinstance(m, dict):
            continue
        cat = m.get('category') or ''
        sub = m.get('sub') or ''
        nm = (m.get('name') or '').strip().lower()
        hx = (m.get('hashHex') or '').strip().lower().replace('0x', '')
        glb = _clean_asset(m.get('glb') or '')
        thumb = _clean_asset(m.get('thumb') or '')
        pretty = (m.get('prettyName') or '').strip()
        size = int(m.get('glbSize') or 0)
        if cat in ('Complete characters', 'Complete animals') and nm:
            six_complete[nm] = {
                'hash': f'{joaat(nm):08x}', 'glb': glb, 'thumb': thumb,
                'pretty': pretty, 'cat': cat, 'sub': sub, 'size': size,
            }
        elif sub == 'Heads' and nm:
            mm = re.match(r'^([a-z0-9_]+?)_head_([mf][a-z][0-9])_', nm)
            if mm:
                base, body = mm.group(1), mm.group(2)
                if base not in six_heads or ('_000_' in nm and '_000_' not in six_heads[base]['head_name']):
                    six_heads[base] = {
                        'body': body, 'glb': glb, 'thumb': thumb, 'head_name': nm, 'size': size,
                    }
        elif sub == 'Street people' and len(hx) == 8:
            if hx not in six_street:
                six_street[hx] = {'glb': glb, 'thumb': thumb, 'pretty': pretty, 'size': size}

    entries = {}  # hash_8hex -> dict

    def _put(name: str, cat: str, label: str, body: str = '', glb: str = '', thumb: str = '',
             size: int = 0, src: str = 'hashdb'):
        low = name.strip().lower()
        hx = f'{joaat(low):08x}'
        if _is_excluded(low, label):
            return
        cur = entries.get(hx)
        if cur:
            # Upgrade art/body/name if missing
            if not cur['n'] and low:
                cur['n'] = low
                if label and cur['l'].startswith('Street Ped'):
                    cur['l'] = label
            if not cur['g'] and glb:
                cur['g'], cur['sz'] = glb, size
            if not cur['t'] and thumb:
                cur['t'] = thumb
            if not cur['b'] and body:
                cur['b'] = body
            return
        entries[hx] = {
            'h': hx,
            'n': low,
            'l': label,
            'c': cat,
            'b': body,
            'g': glb,
            't': thumb,
            'sz': size,
            's': src,
        }

    # 1. Core Protagonists (always present; player_lucia & player_jason are the save's own protagonist hashes)
    _put('player_lucia', 'protagonist', CUSTOM_LABELS['player_lucia'], 'fr1',
         six_complete.get('player_story000_00', {}).get('glb', ''),
         six_complete.get('player_story000_00', {}).get('thumb', ''),
         six_complete.get('player_story000_00', {}).get('size', 0), 'save')
    _put('player_jason', 'protagonist', CUSTOM_LABELS['player_jason'], 'mr1',
         six_complete.get('cs_jason', {}).get('glb', ''),
         six_complete.get('cs_jason', {}).get('thumb', ''),
         six_complete.get('cs_jason', {}).get('size', 0), 'save')
    _put('player_story000_00', 'protagonist', CUSTOM_LABELS['player_story000_00'], 'fr1',
         six_complete.get('player_story000_00', {}).get('glb', ''),
         six_complete.get('player_story000_00', {}).get('thumb', ''),
         six_complete.get('player_story000_00', {}).get('size', 0), 'hashdb')
    _put('player_story000_01', 'protagonist', CUSTOM_LABELS['player_story000_01'], 'mr1',
         six_complete.get('cs_jason', {}).get('glb', ''),
         six_complete.get('cs_jason', {}).get('thumb', ''),
         six_complete.get('cs_jason', {}).get('size', 0), 'hashdb')

    def _head_for(nm: str):
        if nm in six_heads:
            return six_heads[nm]
        parts = nm.split('_')
        if len(parts) >= 3:
            pref = '_'.join(parts[:2])
            if pref in six_heads:
                return six_heads[pref]
        return None

    def _art_for_story(nm: str, hx: str):
        hd = _head_for(nm)
        h_body = hd['body'] if hd else ''
        if nm in six_complete:
            c = six_complete[nm]
            return h_body, c['glb'], c['thumb'], c['size'], c['pretty']
        if hx in six_street:
            s = six_street[hx]
            body = h_body
            if not body:
                pl = s['pretty'].lower()
                if 'woman' in pl:
                    body = 'fr1'
                elif 'man' in pl:
                    body = 'mr1'
            return body, s['glb'], s['thumb'], s['size'], ''
        if hd:
            return hd['body'], hd['glb'], hd['thumb'], hd['size'], ''
        return '', '', '', 0, ''

    # 2. Scan gta6-hash-database-1.0.0 community TSVs (strictly ahmed605 / save-garage — zero GTA V legacy strings)
    comm_dir = hash_db / 'data' / 'community'
    for fn in sorted(glob.glob(str(comm_dir / 'hashes_*.tsv'))):
        with open(fn, 'r', encoding='utf-8') as f:
            next(f, None)
            for line in f:
                parts = line.rstrip('\n').split('\t')
                if len(parts) < 3:
                    continue
                hx, nm, src = parts[0].strip().lower(), parts[1].strip(), parts[2].strip()
                if 'ahmed605' not in src and 'save-garage' not in src:
                    continue
                low = nm.lower()
                if _is_excluded(low):
                    continue
                if f'{joaat(low):08x}' != hx:
                    continue

                # Exact street ped hash match in six.mics.dev
                if hx in six_street and not low.startswith('cs_') and re.match(r'^[a-z0-9_]+$', low):
                    sinfo = six_street[hx]
                    if _is_excluded(low, sinfo['pretty']):
                        continue
                    pl = sinfo['pretty'].lower()
                    body = 'fr1' if 'woman' in pl else 'mr1' if 'man' in pl else ''
                    _put(low, 'street', _human_street_label(low, sinfo['pretty']), body,
                         sinfo['glb'], sinfo['thumb'], sinfo['size'], 'hashdb+six')
                    continue

                if any(x in low for x in SKIP_SUBSTRINGS) or SKIP_TOKEN_RE.search(low):
                    continue

                # Story cast cs_*
                if re.match(r'^cs_[a-z][a-z0-9_]{1,40}$', low):
                    body, glb, thumb, sz, pretty = _art_for_story(low, hx)
                    lbl = CUSTOM_LABELS.get(low) or pretty or _human_story_label(low)
                    cat = 'protagonist' if low in ('cs_lucia', 'cs_jason') else 'story'
                    _put(low, cat, lbl, body, glb, thumb, sz, 'hashdb+six' if glb else 'hashdb')
                # Unique story peds u_m_* / u_f_*
                elif re.match(r'^u_[mf]_[a-z]_[a-z0-9_]+$', low):
                    art_body, glb, thumb, sz, _ = _art_for_story(low, hx)
                    body = art_body or ('fr1' if low.startswith('u_f_') else 'mr1')
                    _put(low, 'story', _human_story_label(low), body, glb, thumb, sz, 'hashdb+six' if glb else 'hashdb')
                # Wildlife & animals cr*_[mf]_NN
                elif re.match(r'^cr[a-z]_[a-z0-9_]+_[mf]_\d\d$', low):
                    c = six_complete.get(low) or {}
                    grp = ANIMAL_GROUP.get(low[:3], 'animal')
                    _put(low, 'animal', _human_animal_label(low, c.get('pretty', '')), grp,
                         c.get('glb', ''), c.get('thumb', ''), c.get('size', 0),
                         'hashdb+six' if c else 'hashdb')
                # Street / mission / event peds with known prefix
                elif low.startswith(STREET_PREFIXES) and re.match(r'^[a-z0-9_]+_[mf]_\d\d$', low):
                    body = 'fr1' if re.search(r'_f_\d\d$', low) else 'mr1'
                    _put(low, 'street', _human_street_label(low), body, '', '', 0, 'hashdb')

    # 3. Add any Complete characters / creatures / animals from six.mics.dev not yet in ahmed605
    for nm, c in sorted(six_complete.items()):
        if _is_excluded(nm, c['pretty']):
            continue
        hx = c['hash']
        if hx in entries:
            continue
        if nm.startswith('sc_'):
            _put(nm, 'creature', CUSTOM_LABELS.get(nm) or c['pretty'] or nm, 'creature',
                 c['glb'], c['thumb'], c['size'], 'six')
        elif nm.startswith('cs_'):
            body = six_heads.get(nm, {}).get('body', '')
            cat = 'protagonist' if nm in ('cs_lucia', 'cs_jason') else 'story'
            _put(nm, cat, CUSTOM_LABELS.get(nm) or c['pretty'] or _human_story_label(nm), body,
                 c['glb'], c['thumb'], c['size'], 'six')
        elif re.match(r'^cr[a-z]_', nm):
            grp = ANIMAL_GROUP.get(nm[:3], 'animal')
            _put(nm, 'animal', _human_animal_label(nm, c['pretty']), grp,
                 c['glb'], c['thumb'], c['size'], 'six')

    # 3.5. Cross-index working PlayerAppearance looks (engine/charlooks.py) so every named & hex ped model
    # used by NPC Swap carries its real model name, clean label, and six.mics.dev portrait/3D GLB.
    eng_dir = str(ROOT / 'engine')
    if eng_dir not in sys.path:
        sys.path.insert(0, eng_dir)
    try:
        import charlooks as CL
        cl_presets = list(CL.PRESETS.items())
    except Exception:
        cl_presets = []
    for (who, pid), p in cl_presets:
        if pid == 'own' or p.get('src') == 'story':
            continue
        model = (p.get('model') or '').strip().lower()
        if not model:
            continue
        fit = 'fr1' if who == 'lucia' else 'mr1'
        pname = (p.get('name') or '').strip()
        if re.fullmatch(r'0x[0-9a-f]{8}', model):
            hx = model[2:]
            if hx == '00000000' or _is_excluded('', pname):
                continue
            s = six_street.get(hx)
            if not s or _is_excluded('', s.get('pretty') or ''):
                continue
            if hx in entries:
                cur = entries[hx]
                if not cur['g'] and s['glb']:
                    cur['g'], cur['sz'] = s['glb'], s['size']
                if not cur['t'] and s['thumb']:
                    cur['t'] = s['thumb']
                if not cur['b']:
                    cur['b'] = fit
                if not cur['n'] and pname and cur['l'].startswith('Street Ped'):
                    cur['l'] = f'{pname} · 0x{hx.upper()}'
            else:
                entries[hx] = {
                    'h': hx,
                    'n': '',
                    'l': f'{pname} · 0x{hx.upper()}' if pname else f'Street Ped · 0x{hx.upper()}',
                    'c': 'street',
                    'b': fit,
                    'g': s['glb'],
                    't': s['thumb'],
                    'sz': s['size'],
                    's': 'charlooks+six',
                }
        elif re.match(r'^[a-z][a-z0-9_]{1,79}$', model):
            if _is_excluded(model, pname):
                continue
            hx = f'{joaat(model):08x}'
            art_body, glb, thumb, sz, pretty = _art_for_story(model, hx)
            body = art_body or fit
            cat = 'protagonist' if model in ('player_lucia', 'player_jason', 'player_story000_00', 'player_story000_01', 'cs_lucia', 'cs_jason') else (
                'story' if (model.startswith(('cs_', 'u_')) or p.get('kind') == 'cast') else 'street'
            )
            lbl = CUSTOM_LABELS.get(model) or pname or pretty or (
                _human_story_label(model) if cat == 'story' else _human_street_label(model)
            )
            _put(model, cat, lbl, body, glb, thumb, sz, 'charlooks+six' if glb else 'charlooks')

    # 4. Add remaining adult Street people from six.mics.dev (hash-only GTA VI street peds with portraits & 3D models)
    for hx, s in sorted(six_street.items()):
        if hx in entries or not re.fullmatch(r'[0-9a-f]{8}', hx) or hx == '00000000':
            continue
        pretty = s.get('pretty') or ''
        if _is_excluded('', pretty):
            continue
        pl = pretty.lower()
        body = 'fr1' if 'woman' in pl else 'mr1' if 'man' in pl else ''
        tags = [t.strip() for t in pretty.split('·')[1:] if t.strip()] if '·' in pretty else []
        lbl = f'Street Ped ({", ".join(t.title() for t in tags)})' if tags else 'Street Ped'
        entries[hx] = {
            'h': hx,
            'n': '',
            'l': f'{lbl} · 0x{hx.upper()}',
            'c': 'street',
            'b': body,
            'g': s['glb'],
            't': s['thumb'],
            'sz': s['size'],
            's': 'six',
        }

    # Sort deterministically: featured order first, then named before hash-only, then label
    cat_rank = {'protagonist': 0, 'story': 1, 'creature': 2, 'street': 3, 'animal': 4}
    feat_rank = {n: i for i, n in enumerate(FEATURED_ORDER)}

    rows = []
    for e in sorted(entries.values(), key=lambda x: (
        cat_rank.get(x['c'], 9),
        feat_rank.get(x['n'], 99999) if x['n'] else 99999,
        0 if x['n'] else 1,
        x['l'].lower(),
        x['h'],
    )):
        # Compact tuple: (hash_8hex, model_name, label, category, body_or_group, glb_rel, thumb_rel, glb_size, featured_bool)
        rows.append((
            e['h'], e['n'], e['l'], e['c'], e['b'], e['g'], e['t'], e['sz'], bool(e['n'] and e['n'] in feat_rank),
        ))
    return rows


def render(rows):
    counts = {}
    for r in rows:
        counts[r[3]] = counts.get(r[3], 0) + 1
    lines = [
        '# Vice Custom - Copyright (C) 2026 NexusRisen - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.',
        '"""Verified GTA VI ped archetype catalog for NPC Swap (engine/npcswap.py).',
        '',
        'Generated by tools/gen_npcswap.py from gta6-hash-database-1.0.0 (MIT) and GTA VI Explorer',
        '(https://six.mics.dev, by Mic Scripts — used with permission).',
        '',
        'Each row in PEDS is:',
        '  (hash_8hex, model_name, label, category, body_or_group, glb_rel, thumb_rel, glb_size, featured)',
        f'Counts: {json.dumps(counts, sort_keys=True)} (total {len(rows)}).',
        '"""',
        '',
        'CATEGORIES = (',
        "    ('protagonist', 'Protagonists'),",
        "    ('story', 'Story Cast'),",
        "    ('creature', 'Creatures & Special'),",
        "    ('street', 'Street & Mission NPCs'),",
        "    ('animal', 'Wildlife & Animals'),",
        ')',
        '',
        'PEDS = (',
    ]
    for r in rows:
        lines.append('    ' + repr(r) + ',')
    lines.append(')')
    lines.append('')
    lines.append('BY_HASH = {int(r[0], 16): r for r in PEDS}')
    lines.append('BY_NAME = {r[1]: r for r in PEDS if r[1]}')
    lines.append('')
    return '\n'.join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description='Generate engine/npcswapdata.py from gta6-hash-database and six.mics.dev')
    ap.add_argument('--hash-db', type=Path, default=DEFAULT_HASH_DB, help='Path to gta6-hash-database-1.0.0')
    ap.add_argument('--chars-json', type=Path, default=None, help='Optional local characters.json file')
    ap.add_argument('--check', action='store_true', help='Verify engine/npcswapdata.py is up to date')
    args = ap.parse_args(argv)

    if not (args.hash_db / 'data' / 'community').is_dir():
        print(f'Hash database directory not found: {args.hash_db}', file=sys.stderr)
        return 2

    if args.chars_json:
        chars = json.loads(args.chars_json.read_text('utf-8'))['models']
    else:
        chars = _fetch_characters(CHARACTERS_URL)['models']

    rows = build(args.hash_db, chars)
    text = render(rows)

    if args.check:
        cur = OUT.read_text('utf-8') if OUT.is_file() else ''
        if cur != text:
            print('engine/npcswapdata.py is out of date; re-run tools/gen_npcswap.py', file=sys.stderr)
            return 1
        print(f'OK: {len(rows)} GTA VI ped models verified.')
        return 0

    OUT.write_text(text, 'utf-8')
    cats = {}
    with_art = 0
    for r in rows:
        cats[r[3]] = cats.get(r[3], 0) + 1
        if r[5] or r[6]:
            with_art += 1
    print(f'Wrote {OUT} ({len(text):,} bytes): {len(rows)} GTA VI ped models ({with_art} with six.mics.dev art), categories={cats}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
