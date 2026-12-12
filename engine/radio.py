# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Radio track unlocks (Save Garage feature module, the World tab; board card gta-main-55): turn on the story-gated
radio tracks a save already lists as locked. Experimental, not tested on a PS5.

WHERE IT LIVES (ScriptSaveBlock 24d043f2 / ScriptRadioFlow 1ed95b5e / 45a134ec)
  UnlockedRadioTrackListSaveData bc15b440: [{StationId 3a1b32bb, TrackId 30712217 (both {"$data":"0x%08x"}),
  Unlocked fc48fc80 (true / false)}]. 9 rows early in the story, up to 128 late on. Most tracks are listed under two
  stations. UnlockedRadioStationSaveData 9628c93b (The Vault Radio, late in the story) is never written here.
  Ordinary songs have no row: their playlists live in the audio data, so only these story-gated tracks can be turned
  on, and only the ones the save lists.

WHAT THE GAME DOES (the owner's playthrough, backups 20261124 SARC0000 -> SARC0005, game-written)
  Rows are only ever appended; earlier rows keep their place. Unlocked changes in place both ways: c2faf71c/d3413af0
  went from false to true (SARC0004 -> SARC0005), and VCRR's talk episodes (station a7e557a1; their TrackIds are
  joaat('rad_talk_eaf_NNN')) go from true back to false after they air. Across 152 saves, VCRR holds 1,328 of the
  1,474 rows at false; the other stations hold a few each (Flash FM, Vice City FM, V-Rock and others).

WHAT IT WRITES ('unlock': 'music' or 'all')
  'music': every row at false whose station isn't VCRR gets true, in place; 'all': VCRR's talk episodes too (the game
  locks them again after they air, so they may simply be locked again). Only the word false of those rows changes to
  true; the rows, their order and every other byte of the section stay as they are. The read-back checks that the list
  is the old one with exactly those rows changed, and that every other section is unchanged. A second run changes
  nothing.

RISK: experimental, not tested on a PS5. The write is the game's own (a row flipped in place); the game's radio script
may lock a track again on load, and a story-gated track may play before its story moment.
"""
import json

import featurelib as fl
import heistprep

FEATURE = 'radio'
SEC = 0x1ed95b5e                                   # ScriptRadioFlow
SCRIPT, INNER = '$0x24d043f2', '$0x45a134ec'
K_TRACKS = '$0xbc15b440'                           # UnlockedRadioTrackListSaveData
K_STATIONS = '$0x9628c93b'                         # UnlockedRadioStationSaveData (The Vault Radio etc.)
K_STATION, K_TRACK, K_ON = '$0x3a1b32bb', '$0x30712217', '$0xfc48fc80'
VCRR = 0xa7e557a1
THE_VAULT = 0x914c61b6                             # joaat('radio_the_vault'), confirmed in radio/song_names.tsv & text_ids.tsv
# station names from the game text (RADIO_*) and the hash database's station keys
STATIONS = {0x48548c26: 'Media Player', 0x89290e4e: 'Flash FM', 0xa7e557a1: 'VCRR', 0xc93a6878: 'V-Rock',
            0xf7aa5da0: 'Vice City FM', 0xbd4f1e73: 'Honey FM', 0xa9a65866: 'Cocoteo FM', 0x5869fb39: 'The Chamber 106.6',
            0xcbecb4f9: 'Stockyard FM', 0xef31c3e4: 'Kaleidoscope FM', 0xf3992334: 'AfroBank FM', 0xbd3ee99f: 'Gloriana Blues Radio',
            0x6c585bec: 'Emotion 98.3', 0x52d5c2c4: 'Symphony FM', 0x1e46dd6f: 'Radio La Ola', 0xf2082835: 'Back Country Radio',
            0xcbc02b72: 'Dirty South Classics', 0x914c61b6: 'The Vault Radio'}


def _rows(t):
    """(list start, [(station, track, unlocked, (value start, value end) of Unlocked)])."""
    inner_s, _ = fl.walk(t, SCRIPT, fl.key(SEC), INNER)
    lst, _ = fl.member(t, inner_s, K_TRACKS)
    out = []
    for s, e in fl.elements(t, lst):
        m = fl.members(t, s)
        if sorted(k for k, _, _ in m) != sorted((K_STATION, K_TRACK, K_ON)):
            raise fl.FeatureError('layout_changed')
        v = {}
        for k, vs, ve in m:
            if k == K_ON:
                tok = t[vs:ve]
                if tok not in (b'true', b'false'):
                    raise fl.FeatureError('layout_changed')
                v[k] = (tok == b'true', (vs, ve))
            else:
                v[k] = heistprep._id(t, vs)
        out.append((v[K_STATION], v[K_TRACK], v[K_ON][0], v[K_ON][1]))
    return lst, out


def _station_rows(t):
    """(list_span or None, [(station_id, unlocked_or_True, (vs, ve)_or_None)], has_bool_field)."""
    inner_s, _ = fl.walk(t, SCRIPT, fl.key(SEC), INNER)
    mem = {k: (vs, ve) for k, vs, ve in fl.members(t, inner_s)}
    if K_STATIONS not in mem:
        return None, [], False
    ls, le = mem[K_STATIONS]
    if t[ls] != ord('['):
        raise fl.FeatureError('layout_changed')
    out, has_bool = [], False
    for s, _ in fl.elements(t, ls):
        m = {k: (vs, ve) for k, vs, ve in fl.members(t, s)}
        if K_STATION not in m or not set(m) <= {K_STATION, K_ON}:
            raise fl.FeatureError('layout_changed')
        sid = heistprep._id(t, m[K_STATION][0])
        if K_ON in m:
            has_bool = True
            vs, ve = m[K_ON]
            tok = t[vs:ve]
            if tok not in (b'true', b'false'):
                raise fl.FeatureError('layout_changed')
            out.append((sid, tok == b'true', (vs, ve)))
        else:
            out.append((sid, True, None))
    return (ls, le), out, has_bool


def read(b):
    """The radio track rows and hidden/endgame station unlocks of this save (GET /api/world's 'radio')."""
    try:
        txt = fl.Save(b).text(SEC)
        _, rows = _rows(txt)
        st_span, st_rows, _ = _station_rows(txt)
    except (fl.money.SaveError, ValueError, KeyError, IndexError):
        return {'feature': FEATURE, 'stations': [], 'problem': 'layout_changed', 'risk': 'experimental'}
    by = {}
    for st, _, on, _ in rows:
        x = by.setdefault(st, {'id': fl.hexid(st), 'name': STATIONS.get(st), 'rows': 0, 'locked': 0, 'talk': st == VCRR})
        x['rows'] += 1
        x['locked'] += not on
    stations = sorted(by.values(), key=lambda x: (x['talk'], x['name'] is None, x['name'] or '', x['id']))
    music = sum(x['locked'] for x in stations if not x['talk'])
    talk = sum(x['locked'] for x in stations if x['talk'])
    vault_unlocked = any(sid == THE_VAULT and on for sid, on, _ in st_rows)
    locked_stations = sum(1 for _, on, _ in st_rows if not on) + (0 if any(sid == THE_VAULT for sid, _, _ in st_rows) else (1 if st_span is not None else 0))
    return {'feature': FEATURE, 'stations': stations, 'rows': len(rows), 'lockedMusic': music, 'lockedTalk': talk,
            'hasStationList': st_span is not None, 'vaultUnlocked': vault_unlocked, 'lockedStations': locked_stations,
            'unlockedStations': [{'id': fl.hexid(sid), 'name': STATIONS.get(sid), 'unlocked': on} for sid, on, _ in st_rows],
            'risk': 'experimental'}


def apply(b, choice):
    """choice: {'unlock': 'music' | 'all' | None, 'stations': True | False} -> (new bytes, log).
    'unlock' turns on story-gated radio tracks in UnlockedRadioTrackListSaveData ($0xbc15b440);
    'stations' unlocks The Vault Radio (0x914c61b6) and any locked station entries in UnlockedRadioStationSaveData ($0x9628c93b).
    Refusals: bad_request, layout_changed, verify_failed."""
    if not isinstance(choice, dict) or set(choice) - {'unlock', 'stations'} \
            or choice.get('unlock') not in ('music', 'all', None) \
            or choice.get('stations') not in (True, False, None):
        raise fl.FeatureError('bad_request')
    want_tracks = choice.get('unlock')
    want_stations = bool(choice.get('stations'))
    if not want_tracks and not want_stations:
        return b, []
    s = fl.Save(b)
    before = s.text(SEC)
    t = before
    log = []

    if want_tracks:
        talk = want_tracks == 'all'
        _, rows = _rows(t)
        pick = [i for i, (st, _, on, _) in enumerate(rows) if not on and (talk or st != VCRR)]
        if pick:
            for i in reversed(pick):               # from the end, so the earlier spans hold
                vs, ve = rows[i][3]
                t = t[:vs] + b'true' + t[ve:]
            _, rows2 = _rows(t)
            want = [(st, tr, on or i in set(pick)) for i, (st, tr, on, _) in enumerate(rows)]
            if [(st, tr, on) for st, tr, on, _ in rows2] != want:
                raise fl.FeatureError('verify_failed')
            n_talk = sum(1 for i in pick if rows[i][0] == VCRR)
            log.append({'what': 'radio', 'label': 'Locked radio tracks', 'from': len([r for r in rows if not r[2]]),
                        'to': len([r for r in rows2 if not r[2]]), 'unlocked': len(pick) - n_talk, 'talk': n_talk})

    if want_stations:
        st_span, st_rows, has_bool = _station_rows(t)
        if st_span is not None:
            ls, le = st_span
            flips = [span for _, on, span in st_rows if not on and span is not None]
            add_vault = not any(sid == THE_VAULT for sid, _, _ in st_rows)
            if flips or add_vault:
                # Apply flips first (from end), then append The Vault Radio before closing ']'
                edits = [(vs, ve, b'true') for vs, ve in flips]
                if add_vault:
                    entry = ('{"%s":{"$data":"0x%08x"},"%s":true}' % (K_STATION, THE_VAULT, K_ON)).encode() if has_bool \
                        else ('{"%s":{"$data":"0x%08x"}}' % (K_STATION, THE_VAULT)).encode()
                    prefix = b',' if st_rows else b''
                    edits.append((le - 1, le - 1, prefix + entry))
                for vs, ve, rep in sorted(edits, key=lambda x: -x[0]):
                    t = t[:vs] + rep + t[ve:]
                _, st_rows2, _ = _station_rows(t)
                if not any(sid == THE_VAULT and on for sid, on, _ in st_rows2) or any(not on for _, on, _ in st_rows2):
                    raise fl.FeatureError('verify_failed')
                log.append({'what': 'radio_stations', 'label': 'Hidden & endgame radio stations',
                            'from': sum(1 for _, on, _ in st_rows if on),
                            'to': sum(1 for _, on, _ in st_rows2 if on),
                            'addedVault': add_vault, 'unlockedExisting': len(flips)})

    if not log:
        return b, []
    # Structural check: parse both before & after and ensure only K_TRACKS / K_STATIONS changed
    d0, d1 = json.loads(before), json.loads(t)
    in0, in1 = d0[SCRIPT][fl.key(SEC)][INNER], d1[SCRIPT][fl.key(SEC)][INNER]
    if want_tracks:
        for r in in0[K_TRACKS]:
            r[K_ON] = None
        for r in in1[K_TRACKS]:
            r[K_ON] = None
    if want_stations and K_STATIONS in in0:
        in0[K_STATIONS] = None
        in1[K_STATIONS] = None
    if d0 != d1:
        raise fl.FeatureError('verify_failed')
    s.set_text(SEC, t)
    out = s.build()
    heistprep._others_unchanged(b, out, SEC, t)
    return out, log
