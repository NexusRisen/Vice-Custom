# Save Garage / Vice Custom - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Yasmani's jewelry jobs stuck after losing the Buffalo Skull Chain ('yasmaniChain'), shown by storyfixes.py
in the Completion tab. Experimental (GitHub #910, Saintrickyy, PS5).

WHAT IT IS FOR (GitHub #910)
  If the Buffalo Skull Chain is lost before it is sold to Yasmani, the jewelry job stays open forever and Raul
  never calls Lucia in Chapter 4 (the existing raulCall fix reports 'no_sign' because 0x377f9929 is absent).

WHAT IT WRITES (PS5-verified by Saintrickyy)
  1. ScriptAmbientObjective (0x86572177): sets 0x65a2b791 (sell Buffalo Skull Chain) and 0xced3fece (Yasmani's
     job list) to State 3 / Flags 1089, and removes both from the active list ($0x94a3467d).
  2. Discovery (0x940e954d): sets 0xced3fece FlagState 256 -> 448, and removes 0xced3fece from Discovered
     ($0x78807d00) and DiscoveryOrder ($0x84a65919).
  3. ContentTags (0x8496351d): appends tag 0x9bdfcf6a with both values 0.
"""
import json

import featurelib as fl
import moseslist as ML
import moseslost as MO
import safehouse as SH
import socialposts as SP

KEY = 'yasmaniChain'
NAME = 'Yasmani’s jewelry jobs stuck (lost Buffalo Skull Chain)'

OBJ_CHAIN = 0x65a2b791
OBJ_LIST = 0xced3fece
OBJ_RING = 0xd0cc1095
OBJ_NECKLACE = 0x190fe06e
TAG_DONE = 0x9bdfcf6a

DONE_FLAGS, DONE_STATE = 1089, 3
SF_STUCK, SF_DONE = 256, 448


def _look(s):
    """(state, details) or None when the save cannot be read for this fix."""
    try:
        ao = MO._payload(json.loads(s.text(ML.SEC)), ML.SEC)
        disc = MO._payload(json.loads(s.text(MO.SEC_DISC)), MO.SEC_DISC)
        tags = SH._tag_list(s.text(SP.SEC_TAGS), (TAG_DONE,))[2]
    except (fl.money.SaveError, fl.FeatureError, ValueError, KeyError, IndexError, TypeError):
        return None
    if not isinstance(ao.get(ML.K_ALL), list) or not isinstance(ao.get(ML.K_ACTIVE), list):
        return None
    by_id = {}
    for e in ao[ML.K_ALL]:
        if isinstance(e, dict) and ML.K_ID in e:
            by_id[ML._id(e[ML.K_ID])] = (e.get(ML.K_FLAGS), e.get(ML.K_STATE))
    active = {ML._id(e[ML.K_ID]) for e in ao[ML.K_ACTIVE] if isinstance(e, dict) and ML.K_ID in e}

    if TAG_DONE in tags:
        return 'done'
    if OBJ_LIST not in by_id or OBJ_CHAIN not in by_id:
        return 'not_reached'
    chain_st = by_id[OBJ_CHAIN]
    list_st = by_id[OBJ_LIST]
    ring_st = by_id.get(OBJ_RING)
    neck_st = by_id.get(OBJ_NECKLACE)

    if chain_st == (DONE_FLAGS, DONE_STATE) and list_st == (DONE_FLAGS, DONE_STATE):
        return 'done'

    ring_done = ring_st is not None and ring_st[1] == DONE_STATE and isinstance(ring_st[0], int) and (ring_st[0] & 0x441) == 0x441
    neck_done = neck_st is not None and neck_st[1] == DONE_STATE and isinstance(neck_st[0], int) and (neck_st[0] & 0x441) == 0x441
    if not (chain_st == (0, 2) and list_st == (1024, 2) and OBJ_CHAIN in active and OBJ_LIST in active and ring_done and neck_done):
        return 'not_stuck'

    flag_rows = disc.get(MO.K_FLAGSTATE)
    if not isinstance(flag_rows, list):
        return None
    list_flags = [e.get(MO.K_SF) for e in flag_rows if isinstance(e, dict) and ML._id(e.get(MO.K_LOC)) == OBJ_LIST]
    if list_flags != [SF_STUCK]:
        return 'not_stuck'
    return 'stuck'


def read_fix(s):
    """This entry of storyfixes.read(), or None when the save can't be read for it."""
    state = _look(s)
    if state is None:
        return None
    return {'key': KEY, 'name': NAME, 'state': state, 'canFix': state == 'stuck', 'status': 'reported'}


def _drop_list_items(t, arr_span, pred):
    els = fl.elements(t, arr_span[0])
    kept = [t[a:b] for a, b in els if not pred(t[a:b])]
    return fl.splice(t, arr_span[0], arr_span[1], b'[' + b','.join(kept) + b']')


def apply(b):
    """-> (new bytes, log entry). Refused when the save isn't in the exact stuck state."""
    s = fl.Save(b)
    state = _look(s)
    if state is None:
        raise fl.FeatureError('fix_layout', KEY)
    if state != 'stuck':
        raise fl.FeatureError('fix_not_stuck', KEY)

    # 1. ScriptAmbientObjective: set OBJ_CHAIN and OBJ_LIST to State 3, Flags 1089, and remove both from active
    ao_before = s.text(ML.SEC)
    ao_t = ao_before
    for target in (OBJ_CHAIN, OBJ_LIST):
        idx, _ = MO._find(ao_t, MO._array(ao_t, ML.SEC, ML.K_ALL), ML.K_ID, target)
        for k, val in ((ML.K_FLAGS, DONE_FLAGS), (ML.K_STATE, DONE_STATE)):
            ao_t = MO._set(ao_t, fl.elements(ao_t, MO._array(ao_t, ML.SEC, ML.K_ALL))[idx][0], k, val)
    act_span = MO._array(ao_t, ML.SEC, ML.K_ACTIVE)
    ao_t = _drop_list_items(ao_t, act_span, lambda raw: ML._id(json.loads(raw).get(ML.K_ID)) in (OBJ_CHAIN, OBJ_LIST))

    # 2. Discovery: OBJ_LIST FlagState 256 -> 448, remove from Discovered and DiscoveryOrder
    d_before = s.text(MO.SEC_DISC)
    d_t = d_before
    idx, _ = MO._find(d_t, MO._array(d_t, MO.SEC_DISC, MO.K_FLAGSTATE), MO.K_LOC, OBJ_LIST)
    d_t = MO._set(d_t, fl.elements(d_t, MO._array(d_t, MO.SEC_DISC, MO.K_FLAGSTATE))[idx][0], MO.K_SF, SF_DONE)
    for k in (MO.K_DISCOVERED, MO.K_ORDER):
        sp = MO._array(d_t, MO.SEC_DISC, k)
        d_t = _drop_list_items(d_t, sp, lambda raw: ML._id(json.loads(raw)) == OBJ_LIST)

    # 3. ContentTags: append TAG_DONE with 0, 0
    tags_before = s.text(SP.SEC_TAGS)
    tags_t = SH._tags_text(tags_before, {'tagsOut': [], 'tagsIn': [TAG_DONE]})

    s.set_text(ML.SEC, ao_t)
    s.set_text(MO.SEC_DISC, d_t)
    s.set_text(SP.SEC_TAGS, tags_t)
    out = s.build()

    # Read-back verification
    s2 = fl.Save(out)
    orig = fl.Save(b)
    if len(s2.secs) != len(orig.secs):
        raise fl.FeatureError('verify_failed', KEY)
    changed_idx = {orig.index(ML.SEC), orig.index(MO.SEC_DISC), orig.index(SP.SEC_TAGS)}
    for i, (x, y) in enumerate(zip(orig.secs, s2.secs)):
        if i not in changed_idx and x != y:
            raise fl.FeatureError('verify_failed', KEY)
    if _look(s2) != 'done':
        raise fl.FeatureError('verify_failed', KEY)
    return out, [{'what': 'story_fix', 'fix': KEY, 'label': 'Story fix: ' + NAME, 'from': 'stuck', 'to': 'done', 'experimental': True}]
