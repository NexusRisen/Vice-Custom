# Save Garage / Vice Custom - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Character hygiene, wetness, scars/decals, death/revive records, cheat-taint scrub, and death/arrest stat wipe
(World tab feature module, experimental).

All section, key, and stat hashes come from the GTA VI hash database (data/save/sections.tsv, json_keys.tsv,
stat_bases.tsv, stat_screen_labels.tsv):

HYGIENE, WETNESS & HAIR MESSINESS (PlayerAppearance 0x9653b39d -> PlayerSavedOutfits $0x32fe6867 -> RPGData $0x86a96822)
  Per character ($key 0x072b3ff4 player_jason, 0xd058819f player_lucia):
    * $0x00621e80 Dirtiness (confirmed): mud & grime buildup (0 to 3,000)
    * $0x7f35453e DirtinessSkin (confirmed): skin mud & blood grime (0 to 3,000)
    * $0x0a320cad SweatScale (likely): sweat & wetness scale (0% to 100%)
    * $0x2fd8f0da WetnessWhole (confirmed): clothes / whole-body wetness
    * $0xc769678b WetnessRain (confirmed): rain wetness
    * $0xb7389809 WetnessHair (confirmed): hair wetness
    * $0x1fb56dd2 HairMessiness (exact-case joaat match on json_keys.tsv): hair messiness
  Each existing token's numeric format (float32 six decimals vs integer) is preserved in place.

BULLET SCARS, BLOOD DECALS & DEATH/REVIVE RECORDS
  * PlayerAppearance (0x9653b39d) -> PlayerSavedOutfits ($0x32fe6867) -> Jason & Lucia -> $0x80f2b967 ProjDecalDataList
    (confirmed): cleared to [].
  * PersChars (0x56e4cf96), when present, on Jason's and Lucia's entries only (never story NPCs):
    $0xcb9a5ac1 PackedDecalArray (confirmed), $0x24447d1b DeathInfos (likely), $0x11aa129d ReviveInfos (confirmed),
    and $0x80f2b967 ProjDecalDataList if present -> cleared to [].

CHEAT-TAINT SCRUB
  * Stats (0x0635cbd9): every row with base timescheated (0x86c74bd6) zeroed across all qualifiers and owners.
  * CodeSaveBlock sections (SimpleVariables 0x765fb4e3, Persistence 0x5399d3f4, PlayerCharacter 0x22a87829,
    PlayerPed 0xe528fe31): $0xa3808255 moneyCheated (confirmed) zeroed/cleared in place where present.

WIPE DEATHS, SUICIDES & BUSTED ARREST STATS
  * Stats (0x0635cbd9): every row with base deaths (0xc17af4b3), suicides (0xd358a521), busted (0x91f9a755), or
    diedinmission (0x257db572) zeroed across all qualifiers and owners. (deaths and busted are PS5-tested in savedit.)

REFUSED (FeatureError, nothing written): bad_request, bad_value, out_of_range, layout_changed, verify_failed.
"""
import json
import math
import re

import featurelib as fl
import money

FEATURE = 'charstate'
LOOKS = 0x9653b39d                       # PlayerAppearance
PERS = 0x56e4cf96                        # PersChars
CHEAT_SECS = (0x765fb4e3, 0x5399d3f4, 0x22a87829, 0xe528fe31)  # SimpleVariables, Persistence, PlayerCharacter, PlayerPed

K_PLAYERS = '$0x32fe6867'                # PlayerSavedOutfits
K_RPG = '$0x86a96822'                    # RPGData
K_PROJ_DECALS = '$0x80f2b967'            # ProjDecalDataList
K_PACKED_DECALS = '$0xcb9a5ac1'          # PackedDecalArray
K_DEATH_INFOS = '$0x24447d1b'            # DeathInfos
K_REVIVE_INFOS = '$0x11aa129d'           # ReviveInfos
K_MONEY_CHEATED = '$0xa3808255'          # moneyCheated

# RPGData hygiene & wetness keys
K_DIRT = '$0x00621e80'                   # Dirtiness (0..3000)
K_DIRT_SKIN = '$0x7f35453e'              # DirtinessSkin (0..3000)
K_SWEAT = '$0x0a320cad'                  # SweatScale (0..100%)
K_WET_WHOLE = '$0x2fd8f0da'              # WetnessWhole
K_WET_RAIN = '$0xc769678b'               # WetnessRain
K_WET_HAIR = '$0xb7389809'               # WetnessHair
K_HAIR_MESS = '$0x1fb56dd2'              # HairMessiness

DIRT_KEYS = (K_DIRT, K_DIRT_SKIN, K_SWEAT)
WET_KEYS = (K_WET_WHOLE, K_WET_RAIN, K_WET_HAIR, K_HAIR_MESS)
PERS_CLEAR_KEYS = (K_PACKED_DECALS, K_DEATH_INFOS, K_REVIVE_INFOS, K_PROJ_DECALS)

DIRT_MAX = 3000.0
SWEAT_MAX = 100.0

# Stat base hashes
STAT_TIMES_CHEATED = fl.h('timescheated')           # 0x86c74bd6
RECORD_STAT_BASES = (
    ('deaths', fl.h('deaths')),                     # 0xc17af4b3
    ('suicides', fl.h('suicides')),                 # 0xd358a521
    ('busted', fl.h('busted')),                     # 0x91f9a755
    ('diedinmission', fl.h('diedinmission')),       # 0x257db572
)
RECORD_BASE_SET = frozenset(h for _, h in RECORD_STAT_BASES)
RECORD_BASE_NAME = {h: n for n, h in RECORD_STAT_BASES}

CHARACTERS = (('lucia', 'Lucia'), ('jason', 'Jason'))
NAME = dict(CHARACTERS)
OUTFIT_KEY = {'lucia': fl.joaat('player_lucia'), 'jason': fl.joaat('player_jason')}

# Player identifiers inside PersChars (never match story NPCs)
PLAYER_PERS_HASHES = frozenset(fl.joaat(n) for n in (
    'player_lucia', 'player_jason', 'lucia', 'jason', 'charlucia', 'charjason',
    'player_story000_00', 'player_story000_01',
))
PERS_NAME_KEYS = ('$key', '$0xbdd63bb7', '$0xd8469403', '$0xacec22be', '$0x6930c493')  # $key, persCharName, PersCharName, Name, CharacterHash

TOP_KEYS = ('clearDirt', 'dryAndNeaten', 'healScars', 'scrubCheats', 'wipeRecords', 'lucia', 'jason')
CHAR_KEYS = ('dirtiness', 'dirtinessSkin', 'sweatScale')
CHAR_FIELD_KEY = {'dirtiness': K_DIRT, 'dirtinessSkin': K_DIRT_SKIN, 'sweatScale': K_SWEAT}

_INT = re.compile(rb'-?(?:0|[1-9][0-9]*)')
_FLOAT = re.compile(rb'-?[0-9]+\.[0-9]+')
_HASH = re.compile(rb'"0x([0-9a-fA-F]{8})"')


def _spans(t, s):
    m = fl.members(t, s)
    d = {k: (vs, ve) for k, vs, ve in m}
    if len(d) != len(m):
        raise fl.FeatureError('layout_changed')
    return d


def _hash_of(t, span):
    vs, ve = span
    if t[vs] == ord('{'):
        m = _spans(t, vs)
        if set(m) != {'$data'}:
            return None
        vs, ve = m['$data']
    g = _HASH.fullmatch(t[vs:ve])
    if g:
        return int(g.group(1), 16)
    if _INT.fullmatch(t[vs:ve]):
        return int(t[vs:ve]) & fl.M32
    return None


def _is_player_pers_id(t, span):
    h = _hash_of(t, span)
    if h is not None and h in PLAYER_PERS_HASHES:
        return True
    vs, ve = span
    if t[vs] == ord('"') and t[ve - 1] == ord('"'):
        raw = t[vs + 1:ve - 1].decode('utf-8', 'ignore').lower()
        if raw in ('lucia', 'jason', 'player_lucia', 'player_jason', 'player_story000_00', 'player_story000_01'):
            return True
    return False


def _parse_num_tok(tok):
    if _FLOAT.fullmatch(tok):
        return 'float', float(tok)
    if _INT.fullmatch(tok):
        return 'int', int(tok)
    return None, None


def _fmt_like(kind, val):
    if kind == 'float':
        v = fl.f32(float(val))
        return b'%.6f' % (v if v else 0.0)
    return b'%d' % int(round(val))


def _zero_tok(tok):
    if tok in (b'true', b'false'):
        return b'false', tok == b'true'
    kind, val = _parse_num_tok(tok)
    if kind is None:
        return None, False
    return _fmt_like(kind, 0), val != 0


def _looks_entries(t):
    """{who: spans_of_entry} from PlayerAppearance (0x9653b39d)."""
    s, _ = fl.walk(t, fl.CODE, fl.key(LOOKS), K_PLAYERS)
    if t[s] != ord('['):
        raise fl.FeatureError('layout_changed')
    who_of = {h: who for who, h in OUTFIT_KEY.items()}
    out = {}
    for es, _ in fl.elements(t, s):
        if t[es] != ord('{'):
            raise fl.FeatureError('layout_changed')
        m = _spans(t, es)
        who = who_of.get(_hash_of(t, m['$key'])) if '$key' in m else None
        if who is None:
            continue
        if who in out:
            raise fl.FeatureError('layout_changed')
        out[who] = m
    return out


def _rpg_fields(t, entry_map):
    """{key: (span, kind, val, raw_tok)} for numeric hygiene/wetness fields in RPGData ($0x86a96822)."""
    if K_RPG not in entry_map or t[entry_map[K_RPG][0]] != ord('{'):
        return {}
    rpg = _spans(t, entry_map[K_RPG][0])
    out = {}
    for k in DIRT_KEYS + WET_KEYS:
        if k not in rpg:
            continue
        tok = t[slice(*rpg[k])]
        kind, val = _parse_num_tok(tok)
        if kind is not None:
            out[k] = (rpg[k], kind, val, tok)
    return out


def _sweat_unit(kind, val):
    """Normalized 0..1 float scale when stored as float <= 1.0, else 0..100 scale."""
    return 1.0 if kind == 'float' and 0.0 <= val <= 1.0 else 100.0


def _sweat_to_pct(kind, val):
    return round(val * 100.0, 2) if _sweat_unit(kind, val) == 1.0 else round(float(val), 2)


def _pct_to_sweat(kind, old_val, pct):
    return (pct / 100.0) if _sweat_unit(kind, old_val) == 1.0 else pct


def _count_array(t, span):
    if t[span[0]] != ord('['):
        return None
    return len(fl.elements(t, span[0]))


def _find_pers_player_edits(t):
    """Walk PersChars JSON to find clearable player-owned array edits for Jason and Lucia only.

    Supports both:
      1. Real GTA VI PS5/Xbox flat top-level arrays under PersChars ($0xcb9a5ac1 PackedDecalArray,
         $0x11aa129d ReviveInfos, $0x24447d1b DeathInfos, $0x80f2b967 ProjDecalDataList) where each
         record carries $0xbdd63bb7 (persCharName) or another owner hash: only Jason/Lucia records
         are removed, keeping story NPC records byte-for-byte intact.
      2. Nested per-character objects keyed by Jason/Lucia whose arrays are cleared wholesale while
         story NPC objects are left untouched.

    Returns [(key, span, player_count, replacement_bytes)].
    """
    found = []

    def _elem_is_player(es):
        if t[es] != ord('{'):
            return False
        for ek, evs, eve in fl.members(t, es):
            if ek in PERS_NAME_KEYS and _is_player_pers_id(t, (evs, eve)):
                return True
        return False

    def walk_node(start, in_player):
        c = t[start]
        if c == ord('{'):
            members = fl.members(t, start)
            has_owner_key = any(k in PERS_NAME_KEYS for k, _, _ in members)
            is_player = in_player or any(k in PERS_NAME_KEYS and _is_player_pers_id(t, (vs, ve)) for k, vs, ve in members)
            if has_owner_key and not is_player:
                return
            for k, vs, ve in members:
                if k in PERS_CLEAR_KEYS and t[vs] == ord('['):
                    elems = fl.elements(t, vs)
                    if is_player:
                        found.append((k, (vs, ve), len(elems), b'[]'))
                    else:
                        kept = []
                        player_cnt = 0
                        for es, ee in elems:
                            if _elem_is_player(es):
                                player_cnt += 1
                            else:
                                kept.append(t[es:ee])
                        found.append((k, (vs, ve), player_cnt, b'[' + b','.join(kept) + b']'))
                elif t[vs] in (ord('{'), ord('[')):
                    walk_node(vs, is_player)
        elif c == ord('['):
            for es, _ in fl.elements(t, start):
                if t[es] in (ord('{'), ord('[')):
                    walk_node(es, in_player)

    root_s, _ = fl.walk(t, fl.CODE, fl.key(PERS))
    walk_node(root_s, False)
    return found


def _find_key_spans(t, sec_hash, target_key):
    """Find every primitive occurrence of target_key inside a CodeSaveBlock section."""
    found = []

    def walk_node(start):
        c = t[start]
        if c == ord('{'):
            for k, vs, ve in fl.members(t, start):
                if k == target_key and t[vs] not in (ord('{'), ord('[')):
                    found.append(((vs, ve), t[vs:ve]))
                elif t[vs] in (ord('{'), ord('[')):
                    walk_node(vs)
        elif c == ord('['):
            for es, _ in fl.elements(t, start):
                if t[es] in (ord('{'), ord('[')):
                    walk_node(es)

    root_s, _ = fl.walk(t, fl.CODE, fl.key(sec_hash))
    walk_node(root_s)
    return found


def _has_section(s, h):
    return any(e[0] == h for e in s.ents)


def _read_stats(s):
    if not _has_section(s, fl.STATS):
        return None
    try:
        return fl.Stats(s.text(fl.STATS))
    except (fl.FeatureError, money.SaveError, KeyError, ValueError, TypeError):
        return None


def _nonzero_stat_rows(st, base_set):
    """List of (base_hash, qual_hash, owner_hash, value) for rows with base in base_set and value != 0."""
    out = []
    if st is None:
        return out
    for (bh, qh, oh), (g, r) in st.where.items():
        if bh not in base_set:
            continue
        G = st.groups[g]
        v = G['value'][r]
        if G['type'] == 'bool':
            if v:
                out.append((bh, qh, oh, v))
        elif isinstance(v, (int, float)) and v != 0:
            out.append((bh, qh, oh, v))
    return out


# ---------------------------------------------------------------- read
def read(b):
    """Summary of character hygiene, wetness, scars/decals, cheat-taint, and death/arrest stats for GET /api/world."""
    s = fl.Save(b)
    chars = []
    proj_decals = 0
    has_looks = False
    has_rpg = False
    if _has_section(s, LOOKS):
        try:
            lt = s.text(LOOKS)
            entries = _looks_entries(lt)
            has_looks = bool(entries)
            for who, name in CHARACTERS:
                em = entries.get(who)
                if not em:
                    continue
                rpg = _rpg_fields(lt, em)
                if rpg:
                    has_rpg = True
                dec_cnt = _count_array(lt, em[K_PROJ_DECALS]) if K_PROJ_DECALS in em else None
                if dec_cnt:
                    proj_decals += dec_cnt
                sw = rpg.get(K_SWEAT)
                chars.append({
                    'key': who,
                    'name': name,
                    'dirtiness': round(float(rpg[K_DIRT][2]), 2) if K_DIRT in rpg else None,
                    'dirtinessSkin': round(float(rpg[K_DIRT_SKIN][2]), 2) if K_DIRT_SKIN in rpg else None,
                    'sweatScale': _sweat_to_pct(sw[1], sw[2]) if sw else None,
                    'kinds': {
                        'dirtiness': rpg[K_DIRT][1] if K_DIRT in rpg else None,
                        'dirtinessSkin': rpg[K_DIRT_SKIN][1] if K_DIRT_SKIN in rpg else None,
                        'sweatScale': sw[1] if sw else None,
                    },
                    'wetnessWhole': round(float(rpg[K_WET_WHOLE][2]), 4) if K_WET_WHOLE in rpg else None,
                    'wetnessRain': round(float(rpg[K_WET_RAIN][2]), 4) if K_WET_RAIN in rpg else None,
                    'wetnessHair': round(float(rpg[K_WET_HAIR][2]), 4) if K_WET_HAIR in rpg else None,
                    'hairMessiness': round(float(rpg[K_HAIR_MESS][2]), 4) if K_HAIR_MESS in rpg else None,
                    'projDecals': dec_cnt or 0,
                })
        except (fl.FeatureError, money.SaveError, KeyError, ValueError, TypeError):
            chars = []

    pers_decals = pers_deaths = pers_revives = 0
    has_pers = False
    if _has_section(s, PERS):
        try:
            arrs = _find_pers_player_edits(s.text(PERS))
            has_pers = bool(arrs)
            for k, _, cnt, _ in arrs:
                if k in (K_PACKED_DECALS, K_PROJ_DECALS):
                    pers_decals += cnt
                elif k == K_DEATH_INFOS:
                    pers_deaths += cnt
                elif k == K_REVIVE_INFOS:
                    pers_revives += cnt
        except (fl.FeatureError, money.SaveError, KeyError, ValueError, TypeError):
            pass

    st = _read_stats(s)
    cheat_stat_rows = _nonzero_stat_rows(st, {STAT_TIMES_CHEATED})
    times_cheated = max((int(v) for _, _, _, v in cheat_stat_rows if isinstance(v, (int, float))), default=0)

    money_cheated_found = 0
    money_cheated_set = 0
    for sec in CHEAT_SECS:
        if not _has_section(s, sec):
            continue
        try:
            for _, tok in _find_key_spans(s.text(sec), sec, K_MONEY_CHEATED):
                money_cheated_found += 1
                _, dirty = _zero_tok(tok)
                if dirty:
                    money_cheated_set += 1
        except (fl.FeatureError, money.SaveError, KeyError, ValueError, TypeError):
            pass

    rec_rows = _nonzero_stat_rows(st, RECORD_BASE_SET)
    rec_totals = {n: 0 for n, _ in RECORD_STAT_BASES}
    if st is not None:
        for name, bh in RECORD_STAT_BASES:
            v = st.value(bh, 0, fl.STORY)
            if isinstance(v, (int, float)):
                rec_totals[name] = int(v)
            else:
                rec_totals[name] = sum(int(val) for b2, q2, _, val in rec_rows if b2 == bh and q2 == 0 and isinstance(val, (int, float)))

    dirty_any = any(
        (c['dirtiness'] or 0) > 0 or (c['dirtinessSkin'] or 0) > 0 or (c['sweatScale'] or 0) > 0
        for c in chars
    )
    wet_any = any(
        (c['wetnessWhole'] or 0) > 0 or (c['wetnessRain'] or 0) > 0
        or (c['wetnessHair'] or 0) > 0 or (c['hairMessiness'] or 0) > 0
        for c in chars
    )
    scars_total = proj_decals + pers_decals + pers_deaths + pers_revives
    cheats_dirty = len(cheat_stat_rows) + money_cheated_set

    return {
        'feature': FEATURE,
        'characters': chars,
        'hasLooks': has_looks,
        'hasRpg': has_rpg,
        'hasPers': has_pers,
        'dirtMax': int(DIRT_MAX),
        'sweatMax': int(SWEAT_MAX),
        'dirtyAny': dirty_any,
        'wetAny': wet_any,
        'scars': {
            'projDecals': proj_decals,
            'persDecals': pers_decals,
            'deaths': pers_deaths,
            'revives': pers_revives,
            'total': scars_total,
        },
        'cheats': {
            'timesCheated': times_cheated,
            'statRows': len(cheat_stat_rows),
            'moneyCheatedFlags': money_cheated_set,
            'moneyCheatedFound': money_cheated_found,
            'tainted': cheats_dirty > 0,
        },
        'records': {
            **rec_totals,
            'nonzeroRows': len(rec_rows),
            'hasStats': st is not None,
        },
        'risk': {
            'hygiene': 'experimental',
            'wetness': 'experimental',
            'scars': 'experimental',
            'cheats': 'experimental',
            'records': 'tested',
        },
    }


# ---------------------------------------------------------------- apply
def _num(v, lo, hi):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise fl.FeatureError('bad_value')
    f = float(v)
    if not lo <= f <= hi:
        raise fl.FeatureError('out_of_range')
    return f


def _checked(choice):
    if not isinstance(choice, dict) or any(k not in TOP_KEYS for k in choice):
        raise fl.FeatureError('bad_request')
    out = {}
    for flag in ('clearDirt', 'dryAndNeaten', 'healScars', 'scrubCheats', 'wipeRecords'):
        if choice.get(flag) is not None:
            if choice[flag] is not True:
                raise fl.FeatureError('bad_request')
            out[flag] = True
    for who, _ in CHARACTERS:
        if choice.get(who) is None:
            continue
        c = choice[who]
        if not isinstance(c, dict) or any(k not in CHAR_KEYS for k in c):
            raise fl.FeatureError('bad_request')
        co = {}
        for k in ('dirtiness', 'dirtinessSkin'):
            if c.get(k) is not None:
                co[k] = _num(c[k], 0.0, DIRT_MAX)
        if c.get('sweatScale') is not None:
            co['sweatScale'] = _num(c['sweatScale'], 0.0, SWEAT_MAX)
        if co:
            out[who] = co
    if out.get('clearDirt') and any(out.get(who) for who, _ in CHARACTERS):
        raise fl.FeatureError('bad_request')
    return out


def _apply_swaps(txt, swaps):
    """Apply [(span, old_tok, new_tok)] from end to start, verifying every old token and valid JSON."""
    if not swaps:
        return txt
    out = txt
    for (vs, ve), old, new in sorted(swaps, key=lambda x: -x[0][0]):
        if out[vs:ve] != old:
            raise fl.FeatureError('verify_failed')
        out = out[:vs] + new + out[ve:]
    try:
        json.loads(out)
    except ValueError as e:
        raise fl.FeatureError('verify_failed') from e
    return out


def apply(b, choice):
    """Apply character hygiene, wetness, scar/decal/death healing, cheat-taint scrub, and death/arrest stat wipe."""
    want = _checked(choice)
    if not want:
        return b, []
    s = fl.Save(b)
    log = []

    # 1. PlayerAppearance (0x9653b39d): hygiene, wetness/hair messiness, and ProjDecalDataList
    expected_hygiene = {}
    need_looks = bool(
        want.get('clearDirt') or want.get('dryAndNeaten') or want.get('healScars')
        or want.get('lucia') or want.get('jason')
    )
    if need_looks and _has_section(s, LOOKS):
        lt = s.text(LOOKS)
        entries = _looks_entries(lt)
        swaps = []
        cleared_dirt = 0
        cleared_wet = 0
        cleared_proj = 0
        for who, name in CHARACTERS:
            em = entries.get(who)
            if not em:
                continue
            rpg = _rpg_fields(lt, em)
            if want.get('clearDirt'):
                for k in DIRT_KEYS:
                    if k not in rpg:
                        continue
                    span, kind, val, tok = rpg[k]
                    if val != 0:
                        swaps.append((span, tok, _fmt_like(kind, 0)))
                        cleared_dirt += 1
            elif want.get(who):
                cw = want[who]
                for field, k in CHAR_FIELD_KEY.items():
                    if field not in cw:
                        continue
                    if k not in rpg:
                        raise fl.FeatureError('layout_changed')
                    span, kind, val, tok = rpg[k]
                    if field == 'sweatScale':
                        target = _pct_to_sweat(kind, val, cw[field])
                        old_disp = _sweat_to_pct(kind, val)
                        new_disp = float(int(round(target))) if kind == 'int' else round(float(cw[field]), 2)
                        lbl = 'Sweat & wetness (%s)' % name
                    elif field == 'dirtiness':
                        target = float(int(round(cw[field]))) if kind == 'int' else cw[field]
                        old_disp, new_disp = round(float(val), 2), round(float(target), 2)
                        lbl = 'Mud & grime (%s)' % name
                    else:
                        target = float(int(round(cw[field]))) if kind == 'int' else cw[field]
                        old_disp, new_disp = round(float(val), 2), round(float(target), 2)
                        lbl = 'Skin grime (%s)' % name
                    expected_hygiene[(who, field)] = new_disp
                    new_tok = _fmt_like(kind, target)
                    if new_tok != tok:
                        swaps.append((span, tok, new_tok))
                        log.append({'what': 'world', 'label': lbl, 'from': old_disp, 'to': new_disp})
            if want.get('dryAndNeaten'):
                for k in WET_KEYS:
                    if k not in rpg:
                        continue
                    span, kind, val, tok = rpg[k]
                    if val != 0:
                        swaps.append((span, tok, _fmt_like(kind, 0)))
                        cleared_wet += 1
            if want.get('healScars') and K_PROJ_DECALS in em:
                cnt = _count_array(lt, em[K_PROJ_DECALS])
                if cnt:
                    span = em[K_PROJ_DECALS]
                    swaps.append((span, lt[span[0]:span[1]], b'[]'))
                    cleared_proj += cnt
        if swaps:
            s.set_text(LOOKS, _apply_swaps(lt, swaps))
        if cleared_dirt:
            log.append({'what': 'world', 'label': 'Character dirt & sweat cleared', 'from': cleared_dirt, 'to': 0})
        if cleared_wet:
            log.append({'what': 'world', 'label': 'Clothes dried & hair neatened', 'from': cleared_wet, 'to': 0})
        if cleared_proj:
            log.append({'what': 'world', 'label': 'Projectile wound decals cleared', 'from': cleared_proj, 'to': 0})
    elif want.get('lucia') or want.get('jason'):
        raise fl.FeatureError('layout_changed')

    # 2. PersChars (0x56e4cf96): PackedDecalArray, DeathInfos, ReviveInfos on Jason & Lucia only
    if want.get('healScars') and _has_section(s, PERS):
        pt = s.text(PERS)
        arrs = _find_pers_player_edits(pt)
        swaps = []
        cleared_records = 0
        for _, span, cnt, repl in arrs:
            if cnt:
                swaps.append((span, pt[span[0]:span[1]], repl))
                cleared_records += cnt
        if swaps:
            s.set_text(PERS, _apply_swaps(pt, swaps))
            log.append({'what': 'world', 'label': 'Blood decals, death & revive records cleared', 'from': cleared_records, 'to': 0})

    # 3. Cheat-taint flags in CodeSaveBlock sections (moneyCheated $0xa3808255)
    if want.get('scrubCheats'):
        cleared_flags = 0
        for sec in CHEAT_SECS:
            if not _has_section(s, sec):
                continue
            txt = s.text(sec)
            swaps = []
            for span, tok in _find_key_spans(txt, sec, K_MONEY_CHEATED):
                zero, dirty = _zero_tok(tok)
                if dirty and zero is not None:
                    swaps.append((span, tok, zero))
                    cleared_flags += 1
            if swaps:
                s.set_text(sec, _apply_swaps(txt, swaps))
        if cleared_flags:
            log.append({'what': 'world', 'label': 'Cheat-taint flags scrubbed', 'from': cleared_flags, 'to': 0})

    # 4. Stats (0x0635cbd9): timescheated (scrubCheats) and deaths/suicides/busted/diedinmission (wipeRecords)
    if (want.get('scrubCheats') or want.get('wipeRecords')) and _has_section(s, fl.STATS):
        st = fl.Stats(s.text(fl.STATS))
        cheat_zeroed = 0
        rec_zeroed = 0
        if want.get('scrubCheats'):
            for bh, qh, oh, _ in _nonzero_stat_rows(st, {STAT_TIMES_CHEATED}):
                if st.set(bh, qh, 0, 'Times cheated', owner=oh):
                    cheat_zeroed += 1
        if want.get('wipeRecords'):
            for bh, qh, oh, _ in _nonzero_stat_rows(st, RECORD_BASE_SET):
                if st.set(bh, qh, 0, RECORD_BASE_NAME.get(bh, 'Record stat'), owner=oh):
                    rec_zeroed += 1
        if st.changes:
            new_stats, _ = st.apply()
            s.set_text(fl.STATS, new_stats)
            if cheat_zeroed:
                log.append({'what': 'world', 'label': 'Cheat-usage stat counters scrubbed', 'from': cheat_zeroed, 'to': 0})
            if rec_zeroed:
                log.append({'what': 'world', 'label': 'Deaths, suicides & busted stats wiped', 'from': rec_zeroed, 'to': 0})

    if not log:
        return b, []
    out = s.build()
    # Read-back verification
    after = read(out)
    if expected_hygiene:
        after_by_key = {c['key']: c for c in after['characters']}
        for (who, field), exp_val in expected_hygiene.items():
            got = after_by_key.get(who, {}).get(field)
            if got is None or abs(float(got) - float(exp_val)) > 0.05:
                raise fl.FeatureError('verify_failed')
    if want.get('clearDirt') and after['dirtyAny']:
        raise fl.FeatureError('verify_failed')
    if want.get('dryAndNeaten') and after['wetAny']:
        raise fl.FeatureError('verify_failed')
    if want.get('healScars') and after['scars']['total'] != 0:
        raise fl.FeatureError('verify_failed')
    if want.get('scrubCheats') and after['cheats']['tainted']:
        raise fl.FeatureError('verify_failed')
    if want.get('wipeRecords') and after['records']['nonzeroRows'] != 0:
        raise fl.FeatureError('verify_failed')
    return out, log
