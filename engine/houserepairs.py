"""Read-only status reader for Jason's house repairs at Key Lento (Save Garage #637).

Reads:
- Section 0xbb410330 ($0x24d043f2 -> $0xbb410330 -> $0x45a134ec -> $0x17c865dc[]):
    The five repairs in fixed order:
      0x61b2e512  Fix the railing
      0xe763b972  Fix the leaky roof
      0x1b57da67  Fix the steps
      0x916b2443  Fix the wall
      0xf2d17858  Paint the wall
    Completing the last repair writes type-2 completion record 0x449725be.
- Punching bag (optional upgrade):
    ScriptEntityInteraction (0xd7bab5ff) list $0x047f70c2 contains 0x5d7be327.
    ScriptContentPersistent (0xc5c89169) GlobalPersistentIntData $0x0924889d key 0x1067fb72 holds the in-game
    timestamp (seconds from day 1 00:00) of the latest house job.
- Dolores the snake cooldown:
    ScriptEntityInteraction (0xd7bab5ff) LocoResourceContext $0xa432f0fd entry with Id 0xbaebdc60:
    IsBlocked ($0x5f11b9dd) and TimeLeft ($0xbed4d535, milliseconds of play time).

This module is strictly read-only and never modifies save bytes.
"""

import re
import featurelib as fl

SEC_REPAIRS = 0xbb410330
SEC_INTERACTION = 0xd7bab5ff
SEC_PERSISTENT = 0xc5c89169
TASK_ID = '449725be'

REPAIRS_PATH = (fl.CODE, fl.key(SEC_REPAIRS), '$0x45a134ec', '$0x17c865dc')
K_LABEL = '$0x4fadc447'
K_DONE = '$0x6b5e08c1'

BAG_HASH = 0x5d7be327
BAG_TIME_KEY = 0x1067fb72
SNAKE_ID = 0xbaebdc60

REPAIR_LABELS = {
    0x61b2e512: 'Fix the railing',
    0xe763b972: 'Fix the leaky roof',
    0x1b57da67: 'Fix the steps',
    0x916b2443: 'Fix the wall',
    0xf2d17858: 'Paint the wall',
}

_HEX_RE = re.compile(rb'0x([0-9a-fA-F]+)')


def _hex_int(raw):
    m = _HEX_RE.search(raw)
    return int(m.group(1), 16) if m else None


def _bool_val(raw):
    s = raw.strip()
    if s == b'true':
        return True
    if s == b'false':
        return False
    return None


def _int_val(raw):
    s = raw.strip()
    if re.fullmatch(rb'-?\d+', s):
        return int(s)
    return _hex_int(s)


def _sec_text(s, h):
    try:
        return s.text(h)
    except (fl.money.SaveError, KeyError):
        return None


def _read_repairs(s):
    t = _sec_text(s, SEC_REPAIRS)
    if t is None:
        return None
    try:
        arr_start, _ = fl.walk(t, *REPAIRS_PATH)
        elems = fl.elements(t, arr_start)
    except (fl.FeatureError, ValueError, IndexError, KeyError, TypeError):
        return None
    items = []
    for ra, _ in elems:
        try:
            fields = {k: t[va:vz] for k, va, vz in fl.members(t, ra)}
        except (fl.FeatureError, ValueError, IndexError, TypeError):
            return None
        lbl = _hex_int(fields.get(K_LABEL, b''))
        done = _bool_val(fields.get(K_DONE, b''))
        if lbl is None or done is None:
            continue
        items.append({
            'id': '%08x' % lbl,
            'label': REPAIR_LABELS.get(lbl, 'Repair 0x%08x' % lbl),
            'completed': done,
        })
    return items


def _read_punching_bag(s):
    installed = None
    last_job_time = None
    t = _sec_text(s, SEC_INTERACTION)
    if t is not None:
        needle = b'0x%08x' % BAG_HASH
        installed = needle in t.lower()
    t = _sec_text(s, SEC_PERSISTENT)
    if t is not None:
        key_bytes = b'0x%08x' % BAG_TIME_KEY
        idx = t.lower().find(key_bytes)
        if idx != -1:
            # Look forward within the same small record for a numeric value
            snippet = t[idx:idx + 120]
            m = re.search(rb'\$[a-zA-Z0-9_]+\"\s*:\s*(-?\d+)', snippet)
            if m:
                last_job_time = int(m.group(1))
    return {'installed': installed, 'lastJobTimeSec': last_job_time}


def _read_snake(s):
    t = _sec_text(s, SEC_INTERACTION)
    if t is None:
        return None
    try:
        arr_start, _ = fl.walk(t, fl.CODE, fl.key(SEC_INTERACTION), '$0x45a134ec', '$0xa432f0fd')
        elems = fl.elements(t, arr_start)
    except (fl.FeatureError, ValueError, IndexError, KeyError, TypeError):
        return None
    for ra, _ in elems:
        try:
            fields = {k: t[va:vz] for k, va, vz in fl.members(t, ra)}
        except (fl.FeatureError, ValueError, IndexError, TypeError):
            continue
        entry_id = _hex_int(fields.get('$0xe30a73b2', b''))
        if entry_id != SNAKE_ID:
            continue
        blocked = _bool_val(fields.get('$0x5f11b9dd', b''))
        time_left = _int_val(fields.get('$0xbed4d535', b''))
        return {
            'id': '%08x' % SNAKE_ID,
            'name': 'Dolores (snake)',
            'isBlocked': bool(blocked),
            'timeLeftMs': time_left if time_left is not None else 0,
        }
    return None


def read(b):
    """Return read-only status dict for Jason's Key Lento house repairs, punching bag, and Dolores the snake."""
    s = fl.Save(b)
    repairs = _read_repairs(s)
    if repairs is None:
        return {
            'supported': False,
            'taskId': TASK_ID,
            'completed': 0,
            'total': len(REPAIR_LABELS),
            'allDone': False,
            'repairs': [],
            'punchingBag': _read_punching_bag(s),
            'snake': _read_snake(s),
        }
    done = sum(1 for r in repairs if r['completed'])
    return {
        'supported': True,
        'taskId': TASK_ID,
        'completed': done,
        'total': len(repairs),
        'allDone': len(repairs) > 0 and done == len(repairs),
        'repairs': repairs,
        'punchingBag': _read_punching_bag(s),
        'snake': _read_snake(s),
    }
