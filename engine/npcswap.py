# Vice Custom - Copyright (C) 2026 NexusRisen - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""NPC / Player Model Swap (Vice Custom feature module, experimental; PS5 & Xbox Series X|S story saves).

WHERE THE GAME KEEPS THE ACTIVE PLAYER PED MODEL (verified across 82 real GTA VI saves & gta6-hash-database-1.0.0)
  1. PlayerPed section 0xe528fe31 (CodeSaveBlock $0x7a47cb05):
       $0x4e97df33: unsigned 32-bit decimal ped model hash (joaat of the ped archetype name).
       Vanilla saves hold joaat('player_lucia') = 0xd058819f (3495461279) or
       joaat('player_jason') = 0x072b3ff4 (120274932).
  2. ScriptInitialSpawn section 0xec2a7ce9 (ScriptSaveBlock $0x24d043f2):
       $0x45a134ec / InitialSpawnSaveData ($0xdee94c27) / LastPlayerCharacter ($0x72f469e2):
       signed 32-bit decimal integer of the same model hash (-799506017 for Lucia, 120274932 for Jason).

WHAT IT CHANGES (strictly in-place via jsonedit; every other field & byte stays untouched)
  * {'model': <name | 8-hex | int | 'lucia' | 'jason'>, 'syncSpawn': True | False, 'keepCharacter': 'lucia' | 'jason'}:
      - Writes the target model's unsigned 32-bit hash to PlayerPed.$0x4e97df33.
      - When syncSpawn is True (the default, and always forced when targeting player_lucia or player_jason):
        also writes the signed 32-bit hash to ScriptInitialSpawn.InitialSpawnSaveData.LastPlayerCharacter ($0x72f469e2),
        keeping both sections matched as the game writes them.
      - When syncSpawn is False ('PlayerPed only' mode): leaves LastPlayerCharacter untouched (or sets it to
        keepCharacter 'lucia' / 'jason' if given) so story scripts keep the protagonist's tracker while PlayerPed loads
        the swapped model.
  * {'restore': 'lucia' | 'jason'}:
      - Restores BOTH PlayerPed.$0x4e97df33 and ScriptInitialSpawn.LastPlayerCharacter back to vanilla Lucia
        (0xd058819f) or Jason (0x072b3ff4).
  * PlayerAppearance (0x9653b39d), PersChars (0x56e4cf96), Inventory (0xd3f59a5e), and all outfits/hair/stats are NEVER
    modified, so restoring back to Lucia or Jason recovers their full wardrobe and appearance intact.

REFUSED (FeatureError, nothing written):
  bad_request, bad_model, not_offered, npcswap_no_player, layout_changed, verify_failed.

RISK: experimental (not yet tested on retail PS5/Xbox hardware). Swapping to non-protagonist or non-human models
  (animals, creatures, cutscene peds) may glitch animations, cameras, cutscenes, or fail to load on some story states;
  always keep a backup save and use Restore to Lucia / Jason to revert cleanly.
"""
import json
import re

import featurelib as fl
import jsonedit as je
import money
import npcswapdata as D

FEATURE = 'npcswap'
PED, SPAWN = 0xe528fe31, 0xec2a7ce9
SCRIPT = '$0x24d043f2'
K_MODEL, K_POS = '$0x4e97df33', '$0x0c928991'
K_SPAWN_DATA, K_LAST_CHAR = '$0xdee94c27', '$0x72f469e2'
AXES = ('$x', '$y', '$z')

LUCIA_HASH = fl.joaat('player_lucia')                           # 0xd058819f (u32 3495461279, i32 -799506017)
JASON_HASH = fl.joaat('player_jason')                           # 0x072b3ff4 (u32 120274932, i32 120274932)
PROTAGONISTS = {LUCIA_HASH: 'lucia', JASON_HASH: 'jason'}
PROTAGONIST_HASH = {'lucia': LUCIA_HASH, 'jason': JASON_HASH}
PROTAGONIST_NAME = {'lucia': 'Lucia', 'jason': 'Jason'}

_INT_TOK = re.compile(rb'^-?[0-9]+$')
_HEX_RE = re.compile(r'^(?:0x)?([0-9a-fA-F]{8})$')
_NAME_RE = re.compile(r'^[A-Za-z][A-Za-z0-9_]{1,79}$')
_BLOCKED_NAMES = frozenset({'cs_null', 'cs_kat_baby', 'cs_kats_kid', 'cs_baby', 'cs_kid', 'cs_child'})
_BLOCKED_HASHES = frozenset(fl.joaat(n) for n in _BLOCKED_NAMES)


def signed32(u):
    u &= fl.M32
    return u - 0x100000000 if u >= 0x80000000 else u


def unsigned32(v):
    return int(v) & fl.M32


def _ped_path():
    return [fl.CODE, fl.key(PED)]


def _spawn_path():
    return [SCRIPT, fl.key(SPAWN), '$0x45a134ec', K_SPAWN_DATA]


def _row_dict(r):
    h = int(r[0], 16)
    return {
        'id': r[0],
        'hash': h,
        'signed': signed32(h),
        'name': r[1],
        'label': r[2],
        'category': r[3],
        'body': r[4],
        'glb': r[5],
        'thumb': r[6],
        'size': r[7],
        'featured': bool(r[8]),
        'known': True,
    }


def lookup_hash(h):
    """Catalog dict for a 32-bit model hash, or None if not in the curated GTA VI ped catalog."""
    r = D.BY_HASH.get(unsigned32(h))
    return _row_dict(r) if r else None


def catalog():
    """Full verified GTA VI ped catalog for the UI picker."""
    return {
        'categories': [{'id': k, 'label': v} for k, v in D.CATEGORIES],
        'count': len(D.PEDS),
        'peds': [_row_dict(r) for r in D.PEDS],
    }


def resolve(spec):
    """Resolve a target ped model from 'lucia'/'jason', 8-hex hash, 32-bit int, or model name -> normalized dict.
    Raises FeatureError bad_model or not_offered."""
    if isinstance(spec, bool) or spec is None:
        raise fl.FeatureError('bad_model')

    if isinstance(spec, int):
        if spec == 0 or not -(1 << 31) <= spec <= fl.M32:
            raise fl.FeatureError('bad_model')
        u = unsigned32(spec)
        if u in _BLOCKED_HASHES:
            raise fl.FeatureError('not_offered')
        known = lookup_hash(u)
        if known:
            return known
        hx = '%08x' % u
        return {'id': hx, 'hash': u, 'signed': signed32(u), 'name': '', 'label': 'Custom ped 0x' + hx.upper(),
                'category': 'custom', 'body': '', 'glb': '', 'thumb': '', 'size': 0, 'featured': False, 'known': False}

    if not isinstance(spec, str):
        raise fl.FeatureError('bad_model')
    raw = spec.strip()
    if not raw:
        raise fl.FeatureError('bad_model')
    low = raw.lower()

    if low in PROTAGONIST_HASH:
        return lookup_hash(PROTAGONIST_HASH[low])

    if low in _BLOCKED_NAMES or any(w in low for w in ('_baby', '_kid', '_child', '_mk1_', '_fk1_')):
        raise fl.FeatureError('not_offered')

    # Exact model name in curated catalog first (handles names that happen to be 8 hex chars too)
    row = D.BY_NAME.get(low)
    if row:
        return _row_dict(row)

    # 8-hex hash ('d7c0cdff' or '0xd7c0cdff')
    mh = _HEX_RE.fullmatch(raw)
    if mh:
        u = int(mh.group(1), 16)
        if u == 0:
            raise fl.FeatureError('bad_model')
        if u in _BLOCKED_HASHES:
            raise fl.FeatureError('not_offered')
        known = lookup_hash(u)
        if known:
            return known
        hx = '%08x' % u
        return {'id': hx, 'hash': u, 'signed': signed32(u), 'name': '', 'label': 'Custom ped 0x' + hx.upper(),
                'category': 'custom', 'body': '', 'glb': '', 'thumb': '', 'size': 0, 'featured': False, 'known': False}

    # Arbitrary ped archetype name -> lowercase joaat
    if _NAME_RE.fullmatch(raw):
        u = fl.joaat(low)
        if u == 0 or u in _BLOCKED_HASHES:
            raise fl.FeatureError('not_offered')
        known = lookup_hash(u)
        if known:
            return known
        hx = '%08x' % u
        return {'id': hx, 'hash': u, 'signed': signed32(u), 'name': low, 'label': low,
                'category': 'custom', 'body': '', 'glb': '', 'thumb': '', 'size': 0, 'featured': False, 'known': False}

    raise fl.FeatureError('bad_model')


def _has_section(s, sec_hash):
    return any(e[0] == sec_hash for e in s.ents)


def _pos_zero(ped_txt):
    try:
        vals = [float(je.get(ped_txt, _ped_path() + [K_POS, a])) for a in AXES]
    except (je.PathError, ValueError):
        return False
    return not any(vals)


def _state(s):
    """Read PlayerPed and ScriptInitialSpawn model hashes and validate layout; raises FeatureError."""
    if not _has_section(s, PED):
        raise fl.FeatureError('layout_changed')
    ped_txt = s.text(PED)
    try:
        ped_tok = je.get(ped_txt, _ped_path() + [K_MODEL])
    except je.PathError as e:
        raise fl.FeatureError('layout_changed') from e
    if not _INT_TOK.fullmatch(ped_tok):
        raise fl.FeatureError('layout_changed')
    ped_raw = int(ped_tok)
    ped_u32 = unsigned32(ped_raw)
    if ped_u32 == 0 and _pos_zero(ped_txt):
        raise fl.FeatureError('npcswap_no_player')
    if ped_u32 == 0:
        raise fl.FeatureError('npcswap_no_player')

    has_spawn = _has_section(s, SPAWN)
    spawn_u32 = None
    spawn_raw = None
    if has_spawn:
        spawn_txt = s.text(SPAWN)
        try:
            sp_tok = je.get(spawn_txt, _spawn_path() + [K_LAST_CHAR])
        except je.PathError as e:
            raise fl.FeatureError('layout_changed') from e
        if not _INT_TOK.fullmatch(sp_tok):
            raise fl.FeatureError('layout_changed')
        spawn_raw = int(sp_tok)
        spawn_u32 = unsigned32(spawn_raw)

    return {
        'ped_u32': ped_u32,
        'ped_raw': ped_raw,
        'has_spawn': has_spawn,
        'spawn_u32': spawn_u32,
        'spawn_raw': spawn_raw,
    }


def read(b):
    """Inspect a save's current PlayerPed and ScriptInitialSpawn model hashes. Never raises on unreadable saves."""
    try:
        st = _state(fl.Save(b))
    except (fl.FeatureError, money.SaveError, KeyError, ValueError, TypeError) as e:
        return {'problem': str(e) if isinstance(e, fl.FeatureError) else 'layout_changed'}

    ped_u32 = st['ped_u32']
    sp_u32 = st['spawn_u32']
    ped_hex = '%08x' % ped_u32
    sp_hex = ('%08x' % sp_u32) if sp_u32 is not None else None
    synced = (sp_u32 == ped_u32) if sp_u32 is not None else True
    ped_prot = PROTAGONISTS.get(ped_u32)
    sp_prot = PROTAGONISTS.get(sp_u32) if sp_u32 is not None else ped_prot
    is_vanilla = (ped_prot is not None) and (sp_u32 is None or sp_u32 == ped_u32)
    protagonist = sp_prot or ped_prot

    return {
        'problem': None,
        'pedHash': ped_hex,
        'pedUnsigned': ped_u32,
        'pedInfo': lookup_hash(ped_u32),
        'spawnHash': sp_hex,
        'spawnSigned': st['spawn_raw'],
        'spawnInfo': lookup_hash(sp_u32) if sp_u32 is not None else None,
        'hasSpawn': st['has_spawn'],
        'synced': synced,
        'isVanilla': is_vanilla,
        'swapped': not is_vanilla,
        'protagonist': protagonist,
    }


def _verify(before_ped, after_ped, want_ped_u32, before_spawn, after_spawn, want_spawn_i32):
    """Confirm ONLY the target model hash field(s) changed and every other JSON value stayed identical."""
    try:
        p0, p1 = json.loads(before_ped), json.loads(after_ped)
    except ValueError as e:
        raise fl.FeatureError('verify_failed') from e
    if p1.get(fl.CODE, {}).get(fl.key(PED), {}).get(K_MODEL) != want_ped_u32:
        raise fl.FeatureError('verify_failed')
    p0[fl.CODE][fl.key(PED)][K_MODEL] = want_ped_u32
    if p0 != p1:
        raise fl.FeatureError('verify_failed')

    if before_spawn is not None and after_spawn is not None and want_spawn_i32 is not None:
        try:
            s0, s1 = json.loads(before_spawn), json.loads(after_spawn)
        except ValueError as e:
            raise fl.FeatureError('verify_failed') from e
        sd1 = s1.get(SCRIPT, {}).get(fl.key(SPAWN), {}).get('$0x45a134ec', {}).get(K_SPAWN_DATA, {})
        if sd1.get(K_LAST_CHAR) != want_spawn_i32:
            raise fl.FeatureError('verify_failed')
        s0[SCRIPT][fl.key(SPAWN)]['$0x45a134ec'][K_SPAWN_DATA][K_LAST_CHAR] = want_spawn_i32
        if s0 != s1:
            raise fl.FeatureError('verify_failed')


def apply(b, choice):
    """Apply an NPC / player model swap or restore to Lucia/Jason -> (new_bytes, log)."""
    if not isinstance(choice, dict) or not choice:
        raise fl.FeatureError('bad_request')
    allowed = {'model', 'syncSpawn', 'keepCharacter', 'restore'}
    if set(choice) - allowed:
        raise fl.FeatureError('bad_request')

    if 'restore' in choice:
        if 'model' in choice or choice['restore'] not in PROTAGONIST_HASH:
            raise fl.FeatureError('bad_request')
        target = resolve(choice['restore'])
        sync_spawn = True
        keep_char = None
    else:
        if 'model' not in choice:
            raise fl.FeatureError('bad_request')
        target = resolve(choice['model'])
        sync_spawn = choice.get('syncSpawn', True)
        if not isinstance(sync_spawn, bool):
            raise fl.FeatureError('bad_request')
        keep_char = choice.get('keepCharacter')
        if keep_char is not None and keep_char not in PROTAGONIST_HASH:
            raise fl.FeatureError('bad_request')
        # Restoring/switching to vanilla Lucia or Jason always keeps PlayerPed and ScriptInitialSpawn in sync
        if target['hash'] in PROTAGONISTS:
            sync_spawn = True

    s = fl.Save(b)
    st = _state(s)

    want_ped_u32 = target['hash']
    want_spawn_i32 = None
    if st['has_spawn']:
        if sync_spawn:
            want_spawn_i32 = signed32(target['hash'])
        elif keep_char is not None:
            want_spawn_i32 = signed32(PROTAGONIST_HASH[keep_char])
        else:
            want_spawn_i32 = st['spawn_raw']

    ped_changed = (st['ped_raw'] != want_ped_u32)
    spawn_changed = st['has_spawn'] and (st['spawn_raw'] != want_spawn_i32)
    if not ped_changed and not spawn_changed:
        return b, []

    old_ped_txt = s.text(PED)
    new_ped_txt = je.put(old_ped_txt, _ped_path() + [K_MODEL], str(want_ped_u32).encode('ascii')) if ped_changed else old_ped_txt

    old_spawn_txt = s.text(SPAWN) if st['has_spawn'] else None
    new_spawn_txt = (
        je.put(old_spawn_txt, _spawn_path() + [K_LAST_CHAR], str(want_spawn_i32).encode('ascii'))
        if spawn_changed else old_spawn_txt
    )

    _verify(old_ped_txt, new_ped_txt, want_ped_u32, old_spawn_txt, new_spawn_txt, want_spawn_i32)

    if ped_changed:
        s.set_text(PED, new_ped_txt)
    if spawn_changed:
        s.set_text(SPAWN, new_spawn_txt)
    out = s.build()

    # Final read-back check on built container
    check = read(out)
    if check.get('problem') or check['pedUnsigned'] != want_ped_u32:
        raise fl.FeatureError('verify_failed')
    if st['has_spawn'] and check['spawnSigned'] != want_spawn_i32:
        raise fl.FeatureError('verify_failed')

    old_info = lookup_hash(st['ped_u32'])
    old_label = old_info['label'] if old_info else ('0x%08X' % st['ped_u32'])
    new_label = target['label']
    mode_tag = 'restore' if 'restore' in choice else ('synced' if sync_spawn else 'ped_only')
    log = [{
        'what': FEATURE,
        'label': 'Player model swap' if mode_tag != 'restore' else 'Player model restored',
        'from': old_label,
        'to': new_label,
        'fromHash': '%08x' % st['ped_u32'],
        'toHash': target['id'],
        'modelName': target['name'],
        'syncSpawn': bool(sync_spawn),
        'bytes': len(out) - len(b),
    }]
    return out, log
