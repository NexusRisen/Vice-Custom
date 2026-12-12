# Save Garage / Vice Custom - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""World state resets, heat scrubs, cooldown resets, arcade cabinet unlocks, and in-save podcast unlocks
(World tab feature module, experimental). Works identically on PlayStation (PS5) and Xbox Series X|S saves.

All section, JSON key, unlock, and stat hashes come from the GTA VI hash database
(data/save/sections.tsv, json_keys.tsv, stat_bases.tsv, stat_qualifiers.tsv) and verified engine modules:

  * clearNewBadges           (0x148e710f -> $0x3d41a182 UnlocksMarkedNew): dismisses pending "New!" badges.
  * clearGangEscalation      (Enterprises 0xdee848ca -> GangsData $0x3ee0477d, Factions 0xfdc1a7e8):
                             resets EscalationSource ($0xac9c1132), EscalationTargets ($0xb3d8cbee),
                             EscalationTimestamp ($0xd483411d) while keeping Id/FactionID/IsKnown intact.
  * clearRobberyHeat         (Robbery 0x3a4cbf5d): clears LocationRecords ($0xc97144d3), AlarmTriggerData
                             ($0x0a98b653), Robbers ($0xa3ae1222), and zeroes EntityHeat ($0x4d9f5eb0) while
                             preserving KeyCodes ($0x68a2234a) and Discovery completion flags.
  * resetKeyCodes            (Robbery 0x3a4cbf5d -> KeyCodes $0x68a2234a): zeroes Revision ($0xb98e9102)
                             and clears/zeroes Revisions ($0xb220f630).
  * scrubPoliceHeat          (ScriptLaw 0x138c815f): clears HeatRequestSaveData ($0xd24a83ea).
  * resetFenceCooldowns      (ScriptFence 0xdd2f5bec): clears FenceVehicleSaveDataEntry ($0xc25cfb09) and
                             FenceSoldVehicleSaveDataEntry ($0x46223446), and zeroes cooldown timestamps inside
                             FenceSaveDataEntry ($0x11e36f92) while preserving FenceKey ($0xf68bba48) & SavedFlags
                             ($0xab0f3296).
  * resetEnterpriseSafes     (Enterprises 0xdee848ca -> Data): zeroes LootedMask ($0xc846ab4d) and resets
                             SafeData ($0xd05327ee) while preserving enterprise progression Status/Tasks.
  * resetEnterpriseTimers    (Enterprises 0xdee848ca -> Data): zeroes AttackedTimestamp ($0xa515c4cc),
                             RobbedTimestamp ($0xe3dfd9a4), CooldownTimestamp ($0x975bce26),
                             RecoveryTimestamp ($0x61616409), RecoveryType ($0xb66a6d72),
                             RestockTimestamp ($0x7145cc56).
  * resetMediaClips          (InGameMedia 0xf3b0a9d2 -> ExhaustData $0x67035813; ScriptMediaDisplay 0xf7b54200
                             -> MediaDisplaySaveData $0xf717d168; ScriptSocialMedia 0x557e6aef ->
                             SocialMediaAmbientSaveData $0x009680f7 only; RadioStations 0x9eb34864 ->
                             DjSpeechHistory $0xb04c93ed).
  * resetWorldEventCooldowns (0x749dffa7): clears CooldownGroups ($0xc7328abf), FamilyCooldowns ($0x4eaa5ba8),
                             InstanceCooldowns ($0x949693be), SceneCooldownData ($0x3614fa8b).
  * reviveAmbientEvents      (0x749dffa7 -> FamilyEngagement $0x4355c489): zeroes ExhaustCounts ($0x144f6d73),
                             AttractCounts ($0x781a1d67), EngageCounts ($0xda3b659a) in place without breaking
                             parallel FamilyNames ($0x126c38b0); plus ScriptAmbientInteraction (0xa59a2a6d)
                             clears ExhaustAmbientInteractionSaveData ($0x7019b244) & ExhaustedActionSaveData
                             ($0x4ffaec8e).
  * unlockArcadeCabinets     (Unlock lists 6df5d2cf/7f587594 -> 4 arcade unlocks state |= 2; ScriptArcadeGames
                             0x8f773abc -> unlocks cabinets/levels, completes Level1/2/3Stats, raises HighScore
                             $0x5de5557a to champion 99,999; Stats 0x0635cbd9 -> stagecompleted true &
                             stagescompleted >= 3).
  * unlockPodcasts           (ScriptPodcastEpisode 0x658093ff -> PodcastEpisodeSaveData $0x9a9d09df): unlocks any
                             locked episode entries (IsUnlocked $0x232757ed / Unlocked $0xfc48fc80 false -> true)
                             present in the save.

REFUSED (FeatureError, nothing written): bad_request, layout_changed, verify_failed.
"""
import json
import re
from collections import defaultdict

import challenges
import featurelib as fl
import money
import weaponunlocks

FEATURE = 'worldstate'
SCRIPT, INNER = '$0x24d043f2', '$0x45a134ec'

# Verified section hashes (data/save/sections.tsv)
SEC_NEW_BADGES = 0x148e710f               # CodeSaveBlock: only key UnlocksMarkedNew ($0x3d41a182)
SEC_ENTERPRISES = 0xdee848ca              # CodeSaveBlock: Enterprises
SEC_FACTIONS = 0xfdc1a7e8                 # CodeSaveBlock: Factions
SEC_ROBBERY = 0x3a4cbf5d                  # CodeSaveBlock: Robbery
SEC_INGAME_MEDIA = 0xf3b0a9d2             # CodeSaveBlock: InGameMedia
SEC_RADIO_STATIONS = 0x9eb34864           # CodeSaveBlock: RadioStations
SEC_WORLD_EVENTS = 0x749dffa7             # CodeSaveBlock: CooldownGroups / FamilyCooldowns / FamilyEngagement
SEC_SCRIPT_LAW = 0x138c815f               # ScriptSaveBlock: ScriptLaw
SEC_SCRIPT_FENCE = 0xdd2f5bec             # ScriptSaveBlock: ScriptFence
SEC_SCRIPT_MEDIA_DISP = 0xf7b54200        # ScriptSaveBlock: ScriptMediaDisplay
SEC_SCRIPT_SOCIAL = 0x557e6aef            # ScriptSaveBlock: ScriptSocialMedia
SEC_SCRIPT_AMBIENT_INT = 0xa59a2a6d       # ScriptSaveBlock: ScriptAmbientInteraction
SEC_SCRIPT_ARCADE = 0x8f773abc            # ScriptSaveBlock: ScriptArcadeGames
SEC_SCRIPT_PODCAST = 0x658093ff           # ScriptSaveBlock: ScriptPodcastEpisode

# Verified JSON keys (data/save/json_keys.tsv)
K_UNLOCKS_NEW = '$0x3d41a182'             # UnlocksMarkedNew
K_DATA = fl.key('Data')                   # Enterprises Data[]
K_GANGS_DATA = '$0x3ee0477d'              # GangsData[]
K_ESC_SOURCE = '$0xac9c1132'              # EscalationSource
K_ESC_TARGETS = '$0xb3d8cbee'             # EscalationTargets
K_ESC_TIME = '$0xd483411d'                # EscalationTimestamp
ESCALATION_KEYS = (K_ESC_SOURCE, K_ESC_TARGETS, K_ESC_TIME)

K_LOOTED_MASK = '$0xc846ab4d'             # LootedMask
K_SAFE_DATA = '$0xd05327ee'               # SafeData
K_ENT_TIMERS = (
    '$0xa515c4cc',                        # AttackedTimestamp
    '$0xe3dfd9a4',                        # RobbedTimestamp
    '$0x975bce26',                        # CooldownTimestamp
    '$0x61616409',                        # RecoveryTimestamp
    '$0xb66a6d72',                        # RecoveryType
    '$0x7145cc56',                        # RestockTimestamp
)

K_ROB_HISTORY = '$0xb4475960'             # History
K_ROB_LOCATIONS = '$0xc97144d3'           # LocationRecords
K_ROB_ALARMS = '$0x0a98b653'              # AlarmTriggerData
K_ROB_HEAT = '$0x4d9f5eb0'                # EntityHeat
K_ROB_ROBBERS = '$0xa3ae1222'             # Robbers
K_ROB_KEYCODES = '$0x68a2234a'            # KeyCodes
K_REVISION = '$0xb98e9102'                # Revision
K_REVISIONS = '$0xb220f630'               # Revisions

K_HEAT_REQUESTS = '$0xd24a83ea'           # HeatRequestSaveData (ScriptLaw)

K_FENCE_ENTRY = '$0x11e36f92'             # FenceSaveDataEntry
K_FENCE_VEH = '$0xc25cfb09'               # FenceVehicleSaveDataEntry
K_FENCE_SOLD_VEH = '$0x46223446'          # FenceSoldVehicleSaveDataEntry
K_FENCE_PRESERVE = frozenset(('$0xf68bba48', '$0xab0f3296'))  # FenceKey, SavedFlags
K_FENCE_TIMER_KEYS = frozenset((
    '$0x52f97399',                        # Timestamp
    '$0x1831000b',                        # TimestampInSeconds
    '$0x975bce26',                        # CooldownTimestamp
    '$0x7145cc56',                        # RestockTimestamp
    '$0xc4376d2a',                        # DurationSeconds
    '$0xe93eb781',                        # ElapsedSeconds
    '$0xea54ae2c',                        # DurationInDays
))

K_EXHAUST_DATA = '$0x67035813'            # ExhaustData (InGameMedia)
K_EXHAUST_TS = '$0xb6929ed2'              # ExhaustTimestamp
K_MEDIA_DISP = '$0xf717d168'              # MediaDisplaySaveData
K_SOCIAL_AMBIENT = '$0x009680f7'          # SocialMediaAmbientSaveData
K_DJ_HISTORY = '$0xb04c93ed'              # DjSpeechHistory

K_COOLDOWN_KEYS = (
    '$0xc7328abf',                        # CooldownGroups
    '$0x4eaa5ba8',                        # FamilyCooldowns
    '$0x949693be',                        # InstanceCooldowns
    '$0x3614fa8b',                        # SceneCooldownData
)
K_FAM_ENGAGEMENT = '$0x4355c489'          # FamilyEngagement
K_ENGAGE_ZERO_KEYS = (
    '$0x144f6d73',                        # ExhaustCounts
    '$0x781a1d67',                        # AttractCounts
    '$0xda3b659a',                        # EngageCounts
)
K_AMB_EXHAUST = '$0x7019b244'             # ExhaustAmbientInteractionSaveData
K_AMB_EXHAUST_ACT = '$0x4ffaec8e'         # ExhaustedActionSaveData

# Arcade unlocks (verified in activities2.py & gta6-hash-database)
ARCADE_UNLOCK_IDS = (
    0x016d229f,                           # unlock_arcade_bang_for_your_buck_unlocked
    0x2e3041c2,                           # unlock_arcade_survivor_unlocked
    0xcc1652c7,                           # unlock_arcade_tenebrae_unlocked
    0xee48ebc0,                           # unlock_arcade_time_jackers_rewind_unlocked
)
ARCADE_HIGH_SCORE = 99999
K_IS_UNLOCKED = '$0x232757ed'             # IsUnlocked
K_UNLOCKED = '$0xfc48fc80'                # Unlocked
K_COMPLETED = '$0x6b5e08c1'               # Completed
K_LEVEL_COMPLETED = '$0xff72c0fd'         # LevelCompleted
K_HIGH_SCORE = '$0x5de5557a'              # HighScore
K_SCORE = '$0x18ad8439'                   # Score
ARCADE_BOOL_KEYS = frozenset((K_IS_UNLOCKED, K_UNLOCKED, K_COMPLETED, K_LEVEL_COMPLETED))
ARCADE_SCORE_KEYS = frozenset((K_HIGH_SCORE, K_SCORE))
STAT_STAGE_COMPLETED = fl.h('stagecompleted')       # 0x5f3b331d
STAT_STAGES_COMPLETED = fl.h('stagescompleted')     # 0x0ecb9857

K_PODCAST_DATA = '$0x9a9d09df'            # PodcastEpisodeSaveData
PODCAST_UNLOCK_KEYS = frozenset((K_IS_UNLOCKED, K_UNLOCKED))

ACTIONS = (
    'clearNewBadges',
    'clearGangEscalation',
    'clearRobberyHeat',
    'resetKeyCodes',
    'scrubPoliceHeat',
    'resetFenceCooldowns',
    'resetEnterpriseSafes',
    'resetEnterpriseTimers',
    'resetMediaClips',
    'resetWorldEventCooldowns',
    'reviveAmbientEvents',
    'unlockArcadeCabinets',
    'unlockPodcasts',
)
ACTION_LABELS = {
    'clearNewBadges': 'Dismiss "New!" unlock badges',
    'clearGangEscalation': 'Clear rival gang retaliation & escalation heat',
    'clearRobberyHeat': 'Clear store robbery heat & alarm history',
    'resetKeyCodes': 'Reset rotated safe & keypad code revisions',
    'scrubPoliceHeat': 'Scrub police precinct BOLO & jurisdiction heat',
    'resetFenceCooldowns': 'Reset black-market fence & chop-shop cooldowns',
    'resetEnterpriseSafes': 'Reset Criminal Enterprise looted safes',
    'resetEnterpriseTimers': 'Reset Criminal Enterprise timers & raid cooldowns',
    'resetMediaClips': 'Reset exhausted TV, social media & broadcast clips',
    'resetWorldEventCooldowns': 'Reset random world event cooldowns',
    'reviveAmbientEvents': 'Revive exhausted ambient world events',
    'unlockArcadeCabinets': 'Unlock retro arcade cabinets, stages & high scores',
    'unlockPodcasts': 'Unlock locked podcast episodes in save',
}

_INT = re.compile(rb'-?(?:0|[1-9][0-9]*)')
_FLOAT = re.compile(rb'-?[0-9]+\.[0-9]+')
_HASH = re.compile(rb'"0x([0-9a-fA-F]{8})"')


def _has_section(s, h):
    return any(e[0] == h for e in s.ents)


def _spans(t, s):
    m = fl.members(t, s)
    return {k: (vs, ve) for k, vs, ve in m}


def _sec_root(t, sec_hash, is_script=False):
    """(start, end) of section payload object, or None if missing."""
    try:
        if is_script:
            return fl.walk(t, SCRIPT, fl.key(sec_hash), INNER)
        return fl.walk(t, fl.CODE, fl.key(sec_hash))
    except (fl.FeatureError, IndexError, KeyError):
        return None


def _is_typed_array(t, start):
    """If t[start] is {"$content":..., ...}, return (content_token_bytes, has_data, count), else None."""
    if t[start] != ord('{'):
        return None
    m = _spans(t, start)
    if '$content' not in m or not set(m) <= {'$content', '$data'}:
        return None
    ctok = t[slice(*m['$content'])]
    if '$data' not in m:
        return ctok, False, 0
    ds, de = m['$data']
    if t[ds] != ord('['):
        return None
    inner = t[ds + 1:de - 1].strip()
    if not inner:
        return ctok, True, 0
    return ctok, True, len(fl.elements(t, ds))


def _clear_value_edit(t, vs, ve):
    """Build a non-destructive clear/zero replacement for t[vs:ve]. Returns (edit_tuple_or_None, count_cleared)."""
    c = t[vs]
    if c == ord('['):
        n = len(fl.elements(t, vs))
        return ((vs, ve, b'[]'), n) if n > 0 else (None, 0)
    if c == ord('{'):
        ta = _is_typed_array(t, vs)
        if ta is not None:
            ctok, has_data, n = ta
            if n > 0:
                return (vs, ve, b'{"$content":' + ctok + b'}'), n
            return None, 0
        m = _spans(t, vs)
        if set(m) == {'$data'}:
            g = _HASH.fullmatch(t[slice(*m['$data'])])
            if g and int(g.group(1), 16) != 0:
                return (m['$data'][0], m['$data'][1], b'"0x00000000"'), 1
        return None, 0
    tok = t[vs:ve]
    if tok == b'true':
        return (vs, ve, b'false'), 1
    if _FLOAT.fullmatch(tok):
        if float(tok) != 0.0:
            return (vs, ve, b'0.000000'), 1
        return None, 0
    if _INT.fullmatch(tok):
        if int(tok) != 0:
            return (vs, ve, b'0'), 1
        return None, 0
    return None, 0


def _zero_array_elements_in_place(t, vs, ve):
    """Zero every nonzero numeric element of a plain list or typed array WITHOUT changing array length.
    Returns ([(s, e, rep), ...], count_zeroed)."""
    edits, count = [], 0
    c = t[vs]
    arr_start = None
    if c == ord('['):
        arr_start = vs
    elif c == ord('{'):
        ta = _is_typed_array(t, vs)
        if ta is not None and ta[1] and ta[2] > 0:
            arr_start = _spans(t, vs)['$data'][0]
    if arr_start is None:
        return edits, 0
    for es, ee in fl.elements(t, arr_start):
        tok = t[es:ee]
        if _FLOAT.fullmatch(tok) and float(tok) != 0.0:
            edits.append((es, ee, b'0.000000'))
            count += 1
        elif _INT.fullmatch(tok) and int(tok) != 0:
            edits.append((es, ee, b'0'))
            count += 1
    return edits, count


def _clear_container_deep(t, vs, ve):
    """Clear a list, typed array, scalar, or parallel-column object (clearing all child lists/typed arrays & scalars)."""
    ed, n = _clear_value_edit(t, vs, ve)
    if ed is not None or t[vs] != ord('{') or _is_typed_array(t, vs) is not None:
        return ([ed] if ed else []), n
    edits, total = [], 0
    for _, cvs, cve in fl.members(t, vs):
        sub_e, sub_n = _clear_container_deep(t, cvs, cve)
        edits += sub_e
        total += sub_n
    return edits, total


def _apply_edits(t, edits):
    """Apply non-overlapping byte edits (start, end, rep) in reverse order."""
    if not edits:
        return t
    # Drop any edit strictly contained inside a wider edit
    ordered = sorted(edits, key=lambda x: (x[0], -x[1]))
    kept = []
    for s, e, rep in ordered:
        if kept and s >= kept[-1][0] and e <= kept[-1][1]:
            continue
        if kept and s < kept[-1][1]:
            raise fl.FeatureError('layout_changed')
        kept.append((s, e, rep))
    out = t
    for s, e, rep in reversed(kept):
        out = out[:s] + rep + out[e:]
    return out


# ---------------------------------------------------------------- per-action planners
# Each planner returns (section_edits_dict, stat_changes_count, unlock_ids_list, active_items_count)
# where section_edits_dict is {sec_hash: [(s, e, rep), ...]}.

def _plan_new_badges(s):
    if not _has_section(s, SEC_NEW_BADGES):
        return {}, 0
    t = s.text(SEC_NEW_BADGES)
    root = _sec_root(t, SEC_NEW_BADGES, False)
    if root is None:
        return {}, 0
    m = _spans(t, root[0])
    if K_UNLOCKS_NEW not in m:
        return {}, 0
    ed, n = _clear_value_edit(t, *m[K_UNLOCKS_NEW])
    return ({SEC_NEW_BADGES: [ed]} if ed else {}), n


def _collect_key_clears(t, start, target_keys, skip_keys=frozenset(), deep=False):
    """Walk object/array subtree at start and build clear edits for matching keys."""
    edits, count = [], 0

    def walk(pos):
        nonlocal count
        c = t[pos]
        if c == ord('{'):
            if _is_typed_array(t, pos) is not None:
                return
            for k, vs, ve in fl.members(t, pos):
                if k in skip_keys:
                    continue
                if k in target_keys:
                    if deep:
                        se, sn = _clear_container_deep(t, vs, ve)
                        edits.extend(se)
                        count += sn
                    else:
                        ed, sn = _clear_value_edit(t, vs, ve)
                        if ed:
                            edits.append(ed)
                            count += sn
                        elif t[vs] == ord('{') and _is_typed_array(t, vs) is None:
                            # e.g. SafeData dict: clear its non-zero fields without breaking dict keys
                            se, sn = _clear_container_deep(t, vs, ve)
                            edits.extend(se)
                            count += sn
                elif t[vs] in (ord('{'), ord('[')):
                    walk(vs)
        elif c == ord('['):
            for es, _ in fl.elements(t, pos):
                if t[es] in (ord('{'), ord('[')):
                    walk(es)

    walk(start)
    return edits, count


def _plan_gang_escalation(s):
    sec_edits, total = {}, 0
    if _has_section(s, SEC_ENTERPRISES):
        t = s.text(SEC_ENTERPRISES)
        root = _sec_root(t, SEC_ENTERPRISES, False)
        if root is not None:
            m = _spans(t, root[0])
            if K_GANGS_DATA in m:
                ed, n = _collect_key_clears(t, m[K_GANGS_DATA][0], ESCALATION_KEYS)
                if ed:
                    sec_edits[SEC_ENTERPRISES] = ed
                    total += n
    if _has_section(s, SEC_FACTIONS):
        t = s.text(SEC_FACTIONS)
        root = _sec_root(t, SEC_FACTIONS, False)
        if root is not None:
            ed, n = _collect_key_clears(t, root[0], ESCALATION_KEYS)
            if ed:
                sec_edits[SEC_FACTIONS] = ed
                total += n
    return sec_edits, total


def _plan_robbery_heat(s):
    if not _has_section(s, SEC_ROBBERY):
        return {}, 0
    t = s.text(SEC_ROBBERY)
    root = _sec_root(t, SEC_ROBBERY, False)
    if root is None:
        return {}, 0
    target = frozenset((K_ROB_LOCATIONS, K_ROB_ALARMS, K_ROB_HEAT, K_ROB_ROBBERS))
    ed, n = _collect_key_clears(t, root[0], target, skip_keys=frozenset((K_ROB_KEYCODES,)))
    return ({SEC_ROBBERY: ed} if ed else {}), n


def _plan_key_codes(s):
    if not _has_section(s, SEC_ROBBERY):
        return {}, 0
    t = s.text(SEC_ROBBERY)
    root = _sec_root(t, SEC_ROBBERY, False)
    if root is None:
        return {}, 0
    m = _spans(t, root[0])
    if K_ROB_KEYCODES not in m:
        return {}, 0
    ed, n = _collect_key_clears(t, m[K_ROB_KEYCODES][0], frozenset((K_REVISION, K_REVISIONS)), deep=True)
    return ({SEC_ROBBERY: ed} if ed else {}), n


def _plan_police_heat(s):
    if not _has_section(s, SEC_SCRIPT_LAW):
        return {}, 0
    t = s.text(SEC_SCRIPT_LAW)
    root = _sec_root(t, SEC_SCRIPT_LAW, True)
    if root is None:
        return {}, 0
    ed, n = _collect_key_clears(t, root[0], frozenset((K_HEAT_REQUESTS,)))
    return ({SEC_SCRIPT_LAW: ed} if ed else {}), n


def _plan_fence_cooldowns(s):
    if not _has_section(s, SEC_SCRIPT_FENCE):
        return {}, 0
    t = s.text(SEC_SCRIPT_FENCE)
    root = _sec_root(t, SEC_SCRIPT_FENCE, True)
    if root is None:
        return {}, 0
    m = _spans(t, root[0])
    edits, total = [], 0
    for k in (K_FENCE_VEH, K_FENCE_SOLD_VEH):
        if k in m:
            ed, n = _clear_value_edit(t, *m[k])
            if ed:
                edits.append(ed)
                total += n
    if K_FENCE_ENTRY in m:
        ed, n = _collect_key_clears(t, m[K_FENCE_ENTRY][0], K_FENCE_TIMER_KEYS, skip_keys=K_FENCE_PRESERVE)
        edits.extend(ed)
        total += n
    return ({SEC_SCRIPT_FENCE: edits} if edits else {}), total


def _plan_enterprise_safes(s):
    if not _has_section(s, SEC_ENTERPRISES):
        return {}, 0
    t = s.text(SEC_ENTERPRISES)
    root = _sec_root(t, SEC_ENTERPRISES, False)
    if root is None:
        return {}, 0
    m = _spans(t, root[0])
    if K_DATA not in m:
        return {}, 0
    ed, n = _collect_key_clears(t, m[K_DATA][0], frozenset((K_LOOTED_MASK, K_SAFE_DATA)), deep=True)
    return ({SEC_ENTERPRISES: ed} if ed else {}), n


def _plan_enterprise_timers(s):
    if not _has_section(s, SEC_ENTERPRISES):
        return {}, 0
    t = s.text(SEC_ENTERPRISES)
    root = _sec_root(t, SEC_ENTERPRISES, False)
    if root is None:
        return {}, 0
    m = _spans(t, root[0])
    if K_DATA not in m:
        return {}, 0
    ed, n = _collect_key_clears(t, m[K_DATA][0], frozenset(K_ENT_TIMERS))
    return ({SEC_ENTERPRISES: ed} if ed else {}), n


def _plan_media_clips(s):
    sec_edits, total = {}, 0
    if _has_section(s, SEC_INGAME_MEDIA):
        t = s.text(SEC_INGAME_MEDIA)
        root = _sec_root(t, SEC_INGAME_MEDIA, False)
        if root is not None:
            ed, n = _collect_key_clears(t, root[0], frozenset((K_EXHAUST_DATA,)))
            if ed:
                sec_edits[SEC_INGAME_MEDIA] = ed
                total += n
    if _has_section(s, SEC_SCRIPT_MEDIA_DISP):
        t = s.text(SEC_SCRIPT_MEDIA_DISP)
        root = _sec_root(t, SEC_SCRIPT_MEDIA_DISP, True)
        if root is not None:
            ed, n = _collect_key_clears(t, root[0], frozenset((K_MEDIA_DISP,)), deep=True)
            if ed:
                sec_edits[SEC_SCRIPT_MEDIA_DISP] = ed
                total += n
    if _has_section(s, SEC_SCRIPT_SOCIAL):
        t = s.text(SEC_SCRIPT_SOCIAL)
        root = _sec_root(t, SEC_SCRIPT_SOCIAL, True)
        if root is not None:
            m = _spans(t, root[0])
            if K_SOCIAL_AMBIENT in m:
                se, n = _clear_container_deep(t, *m[K_SOCIAL_AMBIENT])
                if se:
                    sec_edits[SEC_SCRIPT_SOCIAL] = se
                    total += n
    if _has_section(s, SEC_RADIO_STATIONS):
        t = s.text(SEC_RADIO_STATIONS)
        root = _sec_root(t, SEC_RADIO_STATIONS, False)
        if root is not None:
            ed, n = _collect_key_clears(t, root[0], frozenset((K_DJ_HISTORY,)))
            if ed:
                sec_edits[SEC_RADIO_STATIONS] = ed
                total += n
    return sec_edits, total


def _plan_world_event_cooldowns(s):
    if not _has_section(s, SEC_WORLD_EVENTS):
        return {}, 0
    t = s.text(SEC_WORLD_EVENTS)
    root = _sec_root(t, SEC_WORLD_EVENTS, False)
    if root is None:
        return {}, 0
    ed, n = _collect_key_clears(t, root[0], frozenset(K_COOLDOWN_KEYS), deep=True)
    return ({SEC_WORLD_EVENTS: ed} if ed else {}), n


def _plan_revive_ambient(s):
    sec_edits, total = {}, 0
    if _has_section(s, SEC_WORLD_EVENTS):
        t = s.text(SEC_WORLD_EVENTS)
        root = _sec_root(t, SEC_WORLD_EVENTS, False)
        if root is not None:
            m = _spans(t, root[0])
            if K_FAM_ENGAGEMENT in m and t[m[K_FAM_ENGAGEMENT][0]] == ord('{'):
                fm = _spans(t, m[K_FAM_ENGAGEMENT][0])
                edits = []
                for k in K_ENGAGE_ZERO_KEYS:
                    if k in fm:
                        se, n = _zero_array_elements_in_place(t, *fm[k])
                        edits.extend(se)
                        total += n
                if edits:
                    sec_edits[SEC_WORLD_EVENTS] = edits
    if _has_section(s, SEC_SCRIPT_AMBIENT_INT):
        t = s.text(SEC_SCRIPT_AMBIENT_INT)
        root = _sec_root(t, SEC_SCRIPT_AMBIENT_INT, True)
        if root is not None:
            ed, n = _collect_key_clears(t, root[0], frozenset((K_AMB_EXHAUST, K_AMB_EXHAUST_ACT)))
            if ed:
                sec_edits[SEC_SCRIPT_AMBIENT_INT] = ed
                total += n
    return sec_edits, total


def _plan_arcade_cabinets(s):
    """Returns (sec_edits, unlock_ids_to_raise, stat_rows_to_update, total_pending)."""
    sec_edits, unlock_todo, stat_todo, total = {}, [], [], 0
    # 1. Unlock lists (4 verified arcade games)
    try:
        found, _ = weaponunlocks._lists(s)
        for uid in ARCADE_UNLOCK_IDS:
            if uid in found and not (found[uid][2] & 2):
                unlock_todo.append(uid)
                total += 1
    except fl.FeatureError:
        pass
    # 2. ScriptArcadeGames (0x8f773abc) cabinet entries & Level1/2/3Stats
    if _has_section(s, SEC_SCRIPT_ARCADE):
        t = s.text(SEC_SCRIPT_ARCADE)
        root = _sec_root(t, SEC_SCRIPT_ARCADE, True)
        if root is not None:
            edits = []

            def walk(pos):
                nonlocal total
                c = t[pos]
                if c == ord('{'):
                    if _is_typed_array(t, pos) is not None:
                        return
                    for k, vs, ve in fl.members(t, pos):
                        if k in ARCADE_BOOL_KEYS and t[vs:ve] == b'false':
                            edits.append((vs, ve, b'true'))
                            total += 1
                        elif k in ARCADE_SCORE_KEYS and _INT.fullmatch(t[vs:ve]) and int(t[vs:ve]) < ARCADE_HIGH_SCORE:
                            edits.append((vs, ve, b'%d' % ARCADE_HIGH_SCORE))
                            total += 1
                        elif t[vs] in (ord('{'), ord('[')):
                            walk(vs)
                elif c == ord('['):
                    for es, _ in fl.elements(t, pos):
                        if t[es] in (ord('{'), ord('[')):
                            walk(es)

            walk(root[0])
            if edits:
                sec_edits[SEC_SCRIPT_ARCADE] = edits
    # 3. Stats (0x0635cbd9): stagecompleted & stagescompleted
    if _has_section(s, fl.STATS):
        try:
            st = fl.Stats(s.text(fl.STATS))
            for (bh, qh, oh), (g, r) in st.where.items():
                G = st.groups[g]
                val = G['value'][r]
                if bh == STAT_STAGE_COMPLETED and G['type'] == 'bool' and not val:
                    stat_todo.append((bh, qh, oh, True, 'Arcade stage completed'))
                    total += 1
                elif bh == STAT_STAGES_COMPLETED and G['type'] != 'bool' and val < 3:
                    stat_todo.append((bh, qh, oh, 3, 'Arcade stages completed'))
                    total += 1
        except (fl.FeatureError, money.SaveError, KeyError, ValueError, TypeError):
            pass
    return sec_edits, unlock_todo, stat_todo, total


def _plan_podcasts(s):
    if not _has_section(s, SEC_SCRIPT_PODCAST):
        return {}, 0
    t = s.text(SEC_SCRIPT_PODCAST)
    root = _sec_root(t, SEC_SCRIPT_PODCAST, True)
    if root is None:
        return {}, 0
    m = _spans(t, root[0])
    start = m[K_PODCAST_DATA][0] if K_PODCAST_DATA in m else root[0]
    edits, count = [], 0

    def walk(pos):
        nonlocal count
        c = t[pos]
        if c == ord('{'):
            if _is_typed_array(t, pos) is not None:
                return
            for k, vs, ve in fl.members(t, pos):
                if k in PODCAST_UNLOCK_KEYS and t[vs:ve] == b'false':
                    edits.append((vs, ve, b'true'))
                    count += 1
                elif t[vs] in (ord('{'), ord('[')):
                    walk(vs)
        elif c == ord('['):
            for es, _ in fl.elements(t, pos):
                if t[es] in (ord('{'), ord('[')):
                    walk(es)

    walk(start)
    return ({SEC_SCRIPT_PODCAST: edits} if edits else {}), count


_SIMPLE_PLANNERS = {
    'clearNewBadges': _plan_new_badges,
    'clearGangEscalation': _plan_gang_escalation,
    'clearRobberyHeat': _plan_robbery_heat,
    'resetKeyCodes': _plan_key_codes,
    'scrubPoliceHeat': _plan_police_heat,
    'resetFenceCooldowns': _plan_fence_cooldowns,
    'resetEnterpriseSafes': _plan_enterprise_safes,
    'resetEnterpriseTimers': _plan_enterprise_timers,
    'resetMediaClips': _plan_media_clips,
    'resetWorldEventCooldowns': _plan_world_event_cooldowns,
    'reviveAmbientEvents': _plan_revive_ambient,
    'unlockPodcasts': _plan_podcasts,
}


# ---------------------------------------------------------------- read
def read(b):
    """Summary of world-state resets, heat, cooldowns, arcade & in-save podcast unlocks (GET /api/world's 'worldstate')."""
    s = fl.Save(b)
    items = {}
    section_presence = {
        'clearNewBadges': _has_section(s, SEC_NEW_BADGES),
        'clearGangEscalation': _has_section(s, SEC_ENTERPRISES) or _has_section(s, SEC_FACTIONS),
        'clearRobberyHeat': _has_section(s, SEC_ROBBERY),
        'resetKeyCodes': _has_section(s, SEC_ROBBERY),
        'scrubPoliceHeat': _has_section(s, SEC_SCRIPT_LAW),
        'resetFenceCooldowns': _has_section(s, SEC_SCRIPT_FENCE),
        'resetEnterpriseSafes': _has_section(s, SEC_ENTERPRISES),
        'resetEnterpriseTimers': _has_section(s, SEC_ENTERPRISES),
        'resetMediaClips': any(_has_section(s, h) for h in (SEC_INGAME_MEDIA, SEC_SCRIPT_MEDIA_DISP, SEC_SCRIPT_SOCIAL, SEC_RADIO_STATIONS)),
        'resetWorldEventCooldowns': _has_section(s, SEC_WORLD_EVENTS),
        'reviveAmbientEvents': _has_section(s, SEC_WORLD_EVENTS) or _has_section(s, SEC_SCRIPT_AMBIENT_INT),
        'unlockArcadeCabinets': _has_section(s, SEC_SCRIPT_ARCADE) or _has_section(s, fl.STATS) or any(_has_section(s, h) for h in (0x6df5d2cf, 0x7f587594)),
        'unlockPodcasts': _has_section(s, SEC_SCRIPT_PODCAST),
    }
    for key in ACTIONS:
        try:
            if key == 'unlockArcadeCabinets':
                _, _, _, pending = _plan_arcade_cabinets(s)
            else:
                _, pending = _SIMPLE_PLANNERS[key](s)
        except (fl.FeatureError, KeyError, ValueError, TypeError, IndexError):
            pending = 0
        items[key] = {'available': bool(section_presence[key]), 'pending': pending, 'label': ACTION_LABELS[key]}
    return {'feature': FEATURE, 'risk': 'experimental', 'actions': items, 'problem': None}


# ---------------------------------------------------------------- apply
def apply(b, choice):
    """choice: {action_key: True, ...} -> (new bytes, log).
    Refusals: bad_request, layout_changed, verify_failed."""
    if not isinstance(choice, dict):
        raise fl.FeatureError('bad_request')
    bad = set(choice) - set(ACTIONS)
    if bad:
        raise fl.FeatureError('bad_request', 'unknown key: ' + sorted(bad)[0])
    picked = []
    for k, v in choice.items():
        if v is None or v is False:
            continue
        if v is not True:
            raise fl.FeatureError('bad_request', k)
        picked.append(k)
    if not picked:
        return b, []

    s = fl.Save(b)
    per_sec = defaultdict(list)
    unlock_todo = []
    stat_todo = []
    log = []

    for k in picked:
        if k == 'unlockArcadeCabinets':
            se, ut, st_rows, pending = _plan_arcade_cabinets(s)
            if not pending:
                continue
            for sh, eds in se.items():
                per_sec[sh].extend(eds)
            unlock_todo.extend(ut)
            stat_todo.extend(st_rows)
            log.append({'what': 'worldstate', 'action': k, 'label': ACTION_LABELS[k], 'from': pending, 'to': 0})
        else:
            se, pending = _SIMPLE_PLANNERS[k](s)
            if not pending or not se:
                continue
            for sh, eds in se.items():
                per_sec[sh].extend(eds)
            log.append({'what': 'worldstate', 'action': k, 'label': ACTION_LABELS[k], 'from': pending, 'to': 0})

    if not log:
        return b, []

    # 1. Apply in-place JSON text splices per modified section
    for sh, eds in per_sec.items():
        before = s.text(sh)
        after = _apply_edits(before, eds)
        try:
            json.loads(after)
        except ValueError as e:
            raise fl.FeatureError('verify_failed') from e
        s.set_text(sh, after)

    # 2. Apply unlock-list bit updates (arcade unlocks)
    if unlock_todo:
        found, lists = weaponunlocks._lists(s)
        per_list = defaultdict(list)
        for uid in sorted(set(unlock_todo)):
            n, pos, old = found[uid]
            new = old | 2
            if new != old:
                per_list[n].append((pos, old, new))
        for n, eds in per_list.items():
            txt = s.secs[n]
            span, toks = lists[n]
            if span is None:
                raise fl.FeatureError('verify_failed')
            toks = list(toks)
            for pos, old, new in eds:
                if toks[pos] != b'%d' % old:
                    raise fl.FeatureError('verify_failed')
                toks[pos] = b'%d' % new
            new_txt = txt[:span[0]] + b','.join(toks) + txt[span[1]:]
            json.loads(new_txt)
            s.secs[n] = new_txt

    # 3. Apply stats updates (arcade stagecompleted / stagescompleted)
    if stat_todo:
        st = fl.Stats(s.text(fl.STATS))
        for bh, qh, oh, val, label in stat_todo:
            st.set(bh, qh, val, label, owner=oh)
        txt, _ = st.apply()
        s.set_text(fl.STATS, txt)

    out = s.build()
    # Read-back verification: every picked action must now have 0 pending items (idempotent!)
    after_rd = read(out)['actions']
    for k in picked:
        if after_rd[k]['pending'] != 0:
            raise fl.FeatureError('verify_failed', k)
    return out, log

