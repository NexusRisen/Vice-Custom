# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Time of day, health and armour.

Time of day lives in three places that the game always keeps equal: the clock in SimpleVariables, a copy of the clock
in Persistence, and ScriptInitialSpawn's LastTimeOfDay (the in-game clock as seconds since 1970). Only the hour, minute
and second change here; the date stays as it is, because moving it would leave the game's timers (cooldowns, expiries)
in the wrong place.

Health is PlayerPed's fHealth for the character the save was made as. The game writes values up to 250 while
fMaxHealth stays 100 (overpowered health), so edits stay within 1..250. Armour is fArmour on each armour part of both
characters' saved outfits, up to that part's fMaxArmour.
"""
import calendar
import json

import jsonedit as je
import money

CODE, SCRIPT = '$0x7a47cb05', '$0x24d043f2'
SIMPLE, PERSIST, SPAWN, PED, LOOKS = 0x765fb4e3, 0x5399d3f4, 0xec2a7ce9, 0xe528fe31, 0x9653b39d
K = {'hour': '$0xc8893d05', 'minute': '$0xfb8c5018', 'second': '$0xae65d6cb', 'day': '$0xdbcb068b', 'month': '$0xbb64a995',
     'year': '$0x9ebbbabf'}
WEATHER_CYCLE, WEATHER_SEASON = '$0x48981adb', '$0xd0186cd3'
SPAWN_DATA, LAST_TIME = '$0xdee94c27', '$0x98775f68'
HEALTH, MAX_HEALTH = '$0x0834e1d0', '$0x4802abf7'
OUTFITS, ARMOUR_PARTS, ARMOUR, MAX_ARMOUR = '$0x32fe6867', '$0x5e8a4ee1', '$0x45b925e3', '$0x9f8e2fa0'
HEALTH_MAX = 250.0


class WorldError(Exception):
    pass


def _code(h):
    return [CODE, '$0x%08x' % h]


def _spawn():
    return [SCRIPT, '$0x%08x' % SPAWN, '$0x45a134ec', SPAWN_DATA]


def _num(raw):
    return float(raw) if b'.' in raw else int(raw)


def _opt_raw(sec_txt, path):
    try:
        raw = je.get(sec_txt, path)
    except je.PathError:
        return None
    if raw.startswith(b'"') and raw.endswith(b'"'):
        return raw[1:-1].decode('utf-8', 'replace')
    try:
        return _num(raw)
    except ValueError:
        return raw.decode('utf-8', 'replace')


def read(b):
    ents, secs, gaps, head, tail = money._load(b)
    sec = lambda h: secs[money._sec(ents, h)]
    simple = sec(SIMPLE)
    clock = {k: _num(je.get(simple, _code(SIMPLE) + [v])) for k, v in K.items()}
    clock['month'] += 1                                    # the save counts months from 0
    if 1 <= clock['month'] <= 12 and clock['year'] >= 1:
        clock['maxDay'] = calendar.monthrange(clock['year'], clock['month'])[1]
    weather = {}
    wc = _opt_raw(simple, _code(SIMPLE) + [WEATHER_CYCLE])
    ws = _opt_raw(simple, _code(SIMPLE) + [WEATHER_SEASON])
    if wc is not None:
        weather['cycle'] = wc
    if ws is not None:
        weather['season'] = ws
    ped = sec(PED)
    health = _num(je.get(ped, _code(PED) + [HEALTH]))
    looks_obj = json.loads(sec(LOOKS))[CODE]['$0x%08x' % LOOKS][OUTFITS]
    _it = lambda o: enumerate(o) if isinstance(o, list) else (o.items() if isinstance(o, dict) else ())
    parts = []
    for c, entry in _it(looks_obj):
        if isinstance(entry, dict):
            for p, raw in _it(entry.get(ARMOUR_PARTS)):
                if isinstance(raw, dict) and ARMOUR in raw and MAX_ARMOUR in raw:
                    parts.append({'character': c, 'part': p, 'armour': raw[ARMOUR], 'max': raw[MAX_ARMOUR]})
    return {'clock': clock, 'weather': weather or None, 'health': health, 'healthMax': HEALTH_MAX,
            'armour': sum(x['armour'] for x in parts), 'armourMax': sum(x['max'] for x in parts)}


def _int_field(obj, key, default):
    if key not in obj or obj[key] is None:
        return default
    v = obj[key]
    if isinstance(v, bool) or not isinstance(v, (int, float)) or (isinstance(v, float) and not v.is_integer()):
        raise WorldError('bad_time')
    return int(v)


def apply(b, edit):
    """edit: {'time': {'hour', 'minute', 'second', 'month', 'day'}, 'health': value, 'armour': 'full'}; any key may be missing.
    Month is 1..12 (stored 0-indexed as 0..11 in the save), day is validated for the chosen month and year."""
    ents, secs, gaps, head, tail = money._load(b)
    log = []
    i_simple, i_persist, i_spawn = money._sec(ents, SIMPLE), money._sec(ents, PERSIST), money._sec(ents, SPAWN)
    if edit.get('time') is not None:
        te = edit['time']
        if not isinstance(te, dict) or not (set(te) & {'hour', 'minute', 'second', 'month', 'day'}):
            raise WorldError('bad_time')
        if set(te) - {'hour', 'minute', 'second', 'month', 'day'}:
            raise WorldError('bad_time')
        now = {k: _num(je.get(secs[i_simple], _code(SIMPLE) + [v])) for k, v in K.items()}
        cur_month = now['month'] + 1
        h = _int_field(te, 'hour', now['hour'])
        m = _int_field(te, 'minute', now['minute'])
        # Preserve original behavior: when only hour/minute are passed (no second/month/day), second defaults to 0.
        default_s = 0 if ('hour' in te or 'minute' in te) and 'second' not in te and 'month' not in te and 'day' not in te else now['second']
        s = _int_field(te, 'second', default_s)
        mo = _int_field(te, 'month', cur_month)
        if not (0 <= h <= 23 and 0 <= m <= 59 and 0 <= s <= 59 and 1 <= mo <= 12):
            raise WorldError('bad_time')
        max_day = calendar.monthrange(now['year'], mo)[1]
        d = _int_field(te, 'day', min(now['day'], max_day))
        if not 1 <= d <= max_day:
            raise WorldError('bad_time')
        for i, h_sec in ((i_simple, SIMPLE), (i_persist, PERSIST)):
            t = secs[i]
            for k, v in (('hour', h), ('minute', m), ('second', s), ('day', d), ('month', mo - 1)):
                t = je.put(t, _code(h_sec) + [K[k]], je.fmt_int(v))
            secs[i] = t
        epoch = calendar.timegm((now['year'], mo, d, h, m, s))
        secs[i_spawn] = je.put(secs[i_spawn], _spawn() + [LAST_TIME], je.fmt_int(epoch))
        date_changed = (mo != cur_month or d != now['day'])
        sec_changed = (s != now['second'] and ('second' in te))
        if date_changed:
            log.append({'what': 'world', 'label': 'Date & time',
                        'from': '%04d-%02d-%02d %02d:%02d:%02d' % (now['year'], cur_month, now['day'], now['hour'], now['minute'], now['second']),
                        'to': '%04d-%02d-%02d %02d:%02d:%02d' % (now['year'], mo, d, h, m, s)})
        elif sec_changed:
            log.append({'what': 'world', 'label': 'Time of day',
                        'from': '%02d:%02d:%02d' % (now['hour'], now['minute'], now['second']),
                        'to': '%02d:%02d:%02d' % (h, m, s)})
        else:
            log.append({'what': 'world', 'label': 'Time of day',
                        'from': '%02d:%02d' % (now['hour'], now['minute']),
                        'to': '%02d:%02d' % (h, m)})
    if edit.get('health') is not None:
        v = float(edit['health'])
        if not 1 <= v <= HEALTH_MAX:
            raise WorldError('out_of_range')
        i = money._sec(ents, PED)
        old = _num(je.get(secs[i], _code(PED) + [HEALTH]))
        secs[i] = je.put(secs[i], _code(PED) + [HEALTH], je.fmt_float(v))
        log.append({'what': 'world', 'label': 'Health', 'from': old, 'to': v})
    if edit.get('armour') == 'full':
        i = money._sec(ents, LOOKS)
        t = secs[i]
        before = after = 0.0
        for c, _ in je.members(t, _code(LOOKS) + [OUTFITS]):
            for p, _ in je.members(t, _code(LOOKS) + [OUTFITS, c, ARMOUR_PARTS]):
                base = _code(LOOKS) + [OUTFITS, c, ARMOUR_PARTS, p]
                cur, mx = _num(je.get(t, base + [ARMOUR])), _num(je.get(t, base + [MAX_ARMOUR]))
                before += cur; after += max(cur, mx)
                if mx > cur:
                    t = je.put(t, base + [ARMOUR], je.fmt_float(mx))
        secs[i] = t
        log.append({'what': 'world', 'label': 'Armour', 'from': before, 'to': after})
    if not log:
        return b, log
    return money._rebuild(head, ents, secs, gaps, tail, len(b)), log
