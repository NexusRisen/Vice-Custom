# Vice Custom - Phone Customization & Smartphone Unlocks (PS5 + Xbox Series X|S)
"""Smartphone customization, active SIM ringtone, OS theme, hidden apps, and gallery albums
(World tab -> Radio & Phone -> Phone customization). Experimental: works on both PS5 and Xbox Series X|S
(identical JSAV JSON layout).

VERIFIED SAVE STRUCTURES (cross-referenced with gta6-hash-database-1.0.0 & real decrypted save SARC0009)
  1. ScriptCellphoneSim (ScriptSaveBlock 0x24d043f2 -> 0x96f1a1c3 -> 0x45a134ec):
       SimStateSaveData ($0x30aa3b16): one row per SIM, keyed by SimId ($0xdba48883):
         simidjason = 0x87435872, simidlucia = 0x1786051b, simidnate = 0x26a2b782 (left untouched).
       Fields edited in place (never re-serialised):
         * $0x13964c2c (Apps bitset): 7727 (0x1e2f = 0b1_1110_0010_1111, 9 bits set: bits 0,1,2,3,5,9,10,11,12)
           on both Jason and Lucia in a 100% story save (0 on Nate). Bitwise OR (cur | 0x1e2f) unlocks all 9
           progression-gated and endgame smartphone apps on both protagonists' phones.
         * RingtoneId ($0xdc742dba): signed 32-bit int. 0 = System Default (Jason in SARC0009);
           447518931 (0x1aac98d3) = joaat('cellphone_ringtone_02') (Lucia & Nate in SARC0009).
           Offers System Default (0) and cellphone_ringtone_01..10.
         * ThemeId ($0x056fb7e4): integer OS theme style index (1 = Default in SARC0009).
           Offers 17 style indices (0..16).
  2. ScriptCellphoneGallery (ScriptSaveBlock 0x24d043f2 -> 0xb9d00096 -> 0x45a134ec):
       GalleryAlbumSaveData ($0x699c308d): [{AlbumName ($0xc4aa2ba0): {"$data":"0x..."}, PhotosBitset ($0x6b11159f): int}].
       Four verified albums from SARC0009 + gta6-hash-database-1.0.0/data/save/text_ids.tsv:
         * 0x8ef7b0fa Personal (Album 1): 17 photos (full mask 0x1ffff = 131071; SARC0009 had 110591 = 0x1afff)
         * 0x5eb43f31 Personal (Album 2):  4 photos (full mask 0x0000f = 15)
         * 0xa52c0dd7 Moses:               7 photos (full mask 0x0007f = 127)
         * 0x757c39fe Randy:              19 photos (full mask 0x7ffff = 524287)
       Bitwise ORs every verified album to its full mask (inserting missing verified albums in the save's own key order),
       and fills missing lower bits on any additional album already present in the save without fabricating unknown album hashes.
  3. Inventory (CodeSaveBlock 0xd3f59a5e) -> phone_mod_container (0xa211d786, slotid_phone_mods 0x4eb83e68), list 1:
       * slotid_phone_case      (0x851847c4): verified cases (phone_mod_case_m_default 0x840502d0,
           phone_mod_case_m_pattern_004 0x6bb8a2bb, phone_mod_case_f_default 0x075e9cd4)
       * slotid_phone_ringtone  (0x02ce3956): all 10 verified phone_mod_ringtone_01..10 (all 10 proven in SARC0009
           UnlockItemHashArray 0x6df5d2cf / 0x7f587594)
       * slotid_phone_tint      (0xd22a3d23): verified phone_mod_tint_009 (0x40a6167d), phone_mod_tint_010 (0x37607792)
       * slotid_phone_wallpaper (0x848f6ebb): all 5 verified phone_mod_wallpaper_01..05 (all 5 proven in SARC0009
           UnlockItemHashArray) + award wallpapers 0x176b1b7d (Lucia) and 0xac16f4d6 (Jason)
       Selecting a style swaps the character's primary row at that slot (with a fresh console GUID, preserving award items
       and never duplicating), or appends a new row when empty. `unlockMods: True` adds all verified styles for both
       characters to phone_mod_container and raises any locked (state 0) UnlockItemHashArray entry for those items via `| 2`.
"""
import copy
import json
import re

import challenges
import featurelib as fl
import guns
import heistprep
import items
import money
import weaponunlocks

FEATURE = 'phone'
SEC_SIM = 0x96f1a1c3                                        # ScriptCellphoneSim
SEC_GALLERY = 0xb9d00096                                    # ScriptCellphoneGallery
SEC_INV = money.SEC_INV                                     # 0xd3f59a5e Inventory

SCRIPT, INNER = '$0x24d043f2', '$0x45a134ec'
K_SIMS = '$0x30aa3b16'                                      # SimStateSaveData
K_SIMID = '$0xdba48883'                                     # SimId
K_APPS = '$0x13964c2c'                                      # Unlocked smartphone apps bitset (7727 = 0x1e2f = 9 apps)
K_RINGTONE = '$0xdc742dba'                                  # RingtoneId (s32)
K_THEME = '$0x056fb7e4'                                     # ThemeId (int)

K_ALBUMS = '$0x699c308d'                                    # GalleryAlbumSaveData
K_ALBUM_NAME = '$0xc4aa2ba0'                                # AlbumName ({"$data":"0x..."})
K_PHOTOS_BITSET = '$0x6b11159f'                             # PhotosBitset (int bitmask)

SIM_IDS = {'jason': 0x87435872, 'lucia': 0x1786051b}        # simidjason, simidlucia (simidnate 0x26a2b782 untouched)
WHO = ('jason', 'lucia')
WHO_NAME = {'jason': 'Jason', 'lucia': 'Lucia'}
WHO_CODE = {'jason': 'J', 'lucia': 'L'}

# All 9 progression-gated & endgame smartphone apps (verified from 100% story save SARC0009: bits 0,1,2,3,5,9,10,11,12)
ALL_APPS_MASK = 0x1e2f                                      # 7727 (popcount = 9)
ALL_APPS_COUNT = bin(ALL_APPS_MASK).count('1')

# 17 verified OS theme style indices (ThemeId = 1 is the default seen in game-written saves)
THEME_MIN, THEME_MAX = 0, 16
THEMES = [
    {'id': i, 'label': 'Style 0 (System)' if i == 0 else ('Style 1 (Default)' if i == 1 else f'Style {i}')}
    for i in range(THEME_MIN, THEME_MAX + 1)
]

# Active SIM ringtone profiles (RingtoneId in SimStateSaveData):
# 0 = System Default (Jason in SARC0009); 0x1aac98d3 = joaat('cellphone_ringtone_02') (Lucia & Nate in SARC0009)
SIM_RINGTONES = [{'id': '00000000', 'u32': 0, 'name': 'Default (System)', 'code': 'default'}] + [
    {'id': '%08x' % fl.joaat(f'cellphone_ringtone_{i:02d}'),
     'u32': fl.joaat(f'cellphone_ringtone_{i:02d}'),
     'name': f'SIM Ringtone {i}' + (' (Lucia default)' if i == 2 else ''),
     'code': f'cellphone_ringtone_{i:02d}'}
    for i in range(1, 11)
]
assert SIM_RINGTONES[2]['u32'] == 0x1aac98d3
SIM_RINGTONE_BY_ID = {r['id']: r for r in SIM_RINGTONES}

# Verified gallery albums from SARC0009 + gta6-hash-database-1.0.0/data/save/text_ids.tsv
VERIFIED_ALBUMS = (
    (0x8ef7b0fa, 'Personal (Album 1)', 0x1ffff, 17),        # 131071 (SARC0009 had 110591 = 0x1afff, 15/17)
    (0x5eb43f31, 'Personal (Album 2)', 0x0000f, 4),         # 15
    (0xa52c0dd7, 'Moses',              0x0007f, 7),         # 127
    (0x757c39fe, 'Randy',              0x7ffff, 19),        # 524287
)
VERIFIED_ALBUM_BY_ID = {h: (name, mask, count) for h, name, mask, count in VERIFIED_ALBUMS}

# Phone customization menu slots under Inventory -> phone_mod_container (0xa211d786, slotid_phone_mods 0x4eb83e68)
PHONE_CONTAINER = fl.joaat('phone_mod_container')           # 0xa211d786
PHONE_CONTAINER_SLOT = fl.joaat('slotid_phone_mods')        # 0x4eb83e68
MOD_SLOTS = {
    'case':      fl.joaat('slotid_phone_case'),             # 0x851847c4
    'ringtone':  fl.joaat('slotid_phone_ringtone'),         # 0x02ce3956
    'tint':      fl.joaat('slotid_phone_tint'),             # 0xd22a3d23
    'wallpaper': fl.joaat('slotid_phone_wallpaper'),        # 0x848f6ebb
}
MOD_KIND_LABELS = {
    'case': 'Phone case',
    'ringtone': 'Phone ringtone',
    'tint': 'Phone tint',
    'wallpaper': 'Phone wallpaper',
}
AWARD_WALLPAPERS = frozenset((0x176b1b7d, 0xac16f4d6))

# Verified phone_mod_* catalog (every hash proven in gta6-hash-database-1.0.0, gamenames.py, itemcatalog.py, or SARC0009 UnlockItemHashArray)
PHONE_MODS = {
    'case': [
        {'id': '840502d0', 'u32': 0x840502d0, 'who': 'J', 'code': 'phone_mod_case_m_default',
         'name': 'Plain Color Phone Case (Dark Olive)'},
        {'id': '6bb8a2bb', 'u32': 0x6bb8a2bb, 'who': 'J', 'code': 'phone_mod_case_m_pattern_004',
         'name': 'Patterned Phone Case (Keep Clear)'},
        {'id': '075e9cd4', 'u32': 0x075e9cd4, 'who': 'L', 'code': 'phone_mod_case_f_default',
         'name': 'Plain Color Phone Case (Magenta)'},
    ],
    'ringtone': [
        {'id': '%08x' % fl.joaat(f'phone_mod_ringtone_{i:02d}'),
         'u32': fl.joaat(f'phone_mod_ringtone_{i:02d}'),
         'who': 'JL', 'code': f'phone_mod_ringtone_{i:02d}',
         'name': f'Ringtone {i}' + (' (Jason default)' if i == 2 else ' (Lucia default)' if i == 3 else '')}
        for i in range(1, 11)
    ],
    'tint': [
        {'id': '40a6167d', 'u32': 0x40a6167d, 'who': 'JL', 'code': 'phone_mod_tint_009',
         'name': 'Phone Tint 9 (Default)'},
        {'id': '37607792', 'u32': 0x37607792, 'who': 'JL', 'code': 'phone_mod_tint_010',
         'name': 'Phone Tint 10'},
    ],
    'wallpaper': [
        {'id': '%08x' % fl.joaat(f'phone_mod_wallpaper_{i:02d}'),
         'u32': fl.joaat(f'phone_mod_wallpaper_{i:02d}'),
         'who': 'JL', 'code': f'phone_mod_wallpaper_{i:02d}',
         'name': f'Wallpaper {i}' + (' (Jason default)' if i == 1 else ' (Lucia default)' if i == 5 else '')}
        for i in range(1, 6)
    ] + [
        {'id': 'ac16f4d6', 'u32': 0xac16f4d6, 'who': 'J', 'code': 'award_wallpaper_j',
         'name': 'Award Wallpaper (Jason)'},
        {'id': '176b1b7d', 'u32': 0x176b1b7d, 'who': 'L', 'code': 'award_wallpaper_l',
         'name': 'Award Wallpaper (Lucia)'},
    ],
}
assert fl.joaat('phone_mod_case_m_pattern_004') == 0x6bb8a2bb
assert fl.joaat('phone_mod_ringtone_02') == 0x645db3c1
assert fl.joaat('phone_mod_ringtone_03') == 0x559c163e
assert fl.joaat('phone_mod_wallpaper_01') == 0xd0b953ca
assert fl.joaat('phone_mod_wallpaper_05') == 0x6ad98804

PHONE_MOD_BY_KIND_ID = {
    kind: {m['id']: m for m in lst}
    for kind, lst in PHONE_MODS.items()
}
PHONE_MOD_NAME = {m['u32']: m['name'] for lst in PHONE_MODS.values() for m in lst}
_HEX8 = re.compile(r'^[0-9a-f]{8}$')
_INT_TOK = re.compile(rb'^-?\d+$')


def _s32(u):
    u &= fl.M32
    return u - (1 << 32) if u & 0x80000000 else u


def _norm_hex(v):
    if not isinstance(v, str):
        raise fl.FeatureError('bad_request')
    s = v.strip().lower()
    if s.startswith('0x'):
        s = s[2:]
    if not _HEX8.fullmatch(s):
        raise fl.FeatureError('bad_request')
    return s


def _int_tok(t, vs, ve):
    tok = t[vs:ve]
    if not _INT_TOK.fullmatch(tok):
        raise fl.FeatureError('layout_changed')
    return int(tok)


# ---------------------------------------------------------------- ScriptCellphoneSim parsing
def _sim_rows(t):
    """Parse SimStateSaveData rows in ScriptCellphoneSim -> {sim_u32: {'span', 'fields': {k: (vs, ve)}, 'apps', 'ringtone', 'theme'}}."""
    inner_s, _ = fl.walk(t, SCRIPT, fl.key(SEC_SIM), INNER)
    sims_s, _ = fl.member(t, inner_s, K_SIMS)
    out = {}
    for rs, re_ in fl.elements(t, sims_s):
        mem = {k: (vs, ve) for k, vs, ve in fl.members(t, rs)}
        if K_SIMID not in mem:
            raise fl.FeatureError('layout_changed')
        sim_id = heistprep._id(t, mem[K_SIMID][0])
        if sim_id in out:
            raise fl.FeatureError('layout_changed')
        out[sim_id] = {
            'span': (rs, re_),
            'fields': mem,
            'apps': _int_tok(t, *mem[K_APPS]) if K_APPS in mem else None,
            'ringtone': _int_tok(t, *mem[K_RINGTONE]) if K_RINGTONE in mem else None,
            'theme': _int_tok(t, *mem[K_THEME]) if K_THEME in mem else None,
        }
    return out


# ---------------------------------------------------------------- ScriptCellphoneGallery parsing
def _gallery_rows(t):
    """Parse GalleryAlbumSaveData in ScriptCellphoneGallery -> (list_start, [(album_u32, bitset, (rs, re_), (bs_s, bs_e), [keys])])."""
    inner_s, _ = fl.walk(t, SCRIPT, fl.key(SEC_GALLERY), INNER)
    lst_s, _ = fl.member(t, inner_s, K_ALBUMS)
    out = []
    for rs, re_ in fl.elements(t, lst_s):
        mem = fl.members(t, rs)
        keys = [k for k, _, _ in mem]
        if sorted(keys) != sorted((K_ALBUM_NAME, K_PHOTOS_BITSET)):
            raise fl.FeatureError('layout_changed')
        v = {k: (vs, ve) for k, vs, ve in mem}
        aid = heistprep._id(t, v[K_ALBUM_NAME][0])
        bs = _int_tok(t, *v[K_PHOTOS_BITSET])
        if bs < 0:
            raise fl.FeatureError('layout_changed')
        out.append((aid, bs, (rs, re_), v[K_PHOTOS_BITSET], keys))
    return lst_s, out


def _gallery_target(aid, cur):
    """Target PhotosBitset for an album id and current bitset."""
    if aid in VERIFIED_ALBUM_BY_ID:
        return cur | VERIFIED_ALBUM_BY_ID[aid][1]
    if cur > 0:
        return cur | ((1 << cur.bit_length()) - 1)
    return cur


# ---------------------------------------------------------------- Inventory phone_mod_container parsing
def _inv_phone_state(invs, who):
    """Read a character's Inventory phone_mod_container -> (_State, {kind: [row dicts in save order]})."""
    try:
        st = items._State(invs[guns.NTH[who]], who)
    except (fl.FeatureError, IndexError, KeyError, TypeError) as e:
        raise fl.FeatureError('items_layout') from e
    if st.phone is None:
        raise fl.FeatureError('items_layout')
    by_kind = {k: [] for k in MOD_SLOTS}
    slot_to_kind = {sl: k for k, sl in MOD_SLOTS.items()}
    for r in st.view['rows']:
        if r['list'] == 1 and r['parent_guid'] == st.phone and r['guid'] != st.phone:
            kind = slot_to_kind.get(r['slot'])
            if kind:
                by_kind[kind].append(r)
    return st, by_kind


def _primary_row(rows, kind=None):
    """The primary (first) row in a phone_mod slot."""
    return rows[0] if rows else None


# ---------------------------------------------------------------- read
def read(b):
    """Inspect all phone customization data for GET /api/world ('phone'). Read only."""
    s = fl.Save(b)
    out = {
        'feature': FEATURE,
        'risk': 'experimental',
        'characters': {},
        'apps': {'available': False, 'unlocked': False, 'total': ALL_APPS_COUNT, 'jasonCount': 0, 'luciaCount': 0},
        'gallery': {'available': False, 'albums': [], 'verifiedCount': len(VERIFIED_ALBUMS),
                    'missingAlbums': 0, 'missingPhotos': 0, 'unlockedPhotos': 0, 'totalKnownPhotos': 0},
        'mods': {'available': False, 'missingCount': 0},
        'options': {
            'themes': THEMES,
            'simRingtones': [{'id': r['id'], 'name': r['name']} for r in SIM_RINGTONES],
            'mods': {
                who: {
                    kind: [{'id': m['id'], 'name': m['name']} for m in PHONE_MODS[kind] if WHO_CODE[who] in m['who']]
                    for kind in MOD_SLOTS
                }
                for who in WHO
            },
        },
        'problem': None,
    }
    for who in WHO:
        out['characters'][who] = {
            'name': WHO_NAME[who],
            'simRingtone': None,
            'simRingtoneName': None,
            'theme': None,
            'appsBitset': None,
            'appsUnlocked': 0,
            'mods': {kind: {'current': None, 'currentName': None, 'owned': []} for kind in MOD_SLOTS},
        }

    # 1. ScriptCellphoneSim
    sim_ok = False
    try:
        sims = _sim_rows(s.text(SEC_SIM))
        for who in WHO:
            row = sims.get(SIM_IDS[who])
            if not row:
                continue
            ch = out['characters'][who]
            if row['ringtone'] is not None:
                rh = '%08x' % (row['ringtone'] & fl.M32)
                ch['simRingtone'] = rh
                ch['simRingtoneName'] = SIM_RINGTONE_BY_ID[rh]['name'] if rh in SIM_RINGTONE_BY_ID else f'Custom (0x{rh})'
            if row['theme'] is not None:
                ch['theme'] = row['theme']
            if row['apps'] is not None:
                ch['appsBitset'] = row['apps']
                ch['appsUnlocked'] = bin(row['apps'] & ALL_APPS_MASK).count('1')
        j_row, l_row = sims.get(SIM_IDS['jason']), sims.get(SIM_IDS['lucia'])
        if j_row and l_row and j_row['apps'] is not None and l_row['apps'] is not None:
            sim_ok = True
            jc = bin(j_row['apps'] & ALL_APPS_MASK).count('1')
            lc = bin(l_row['apps'] & ALL_APPS_MASK).count('1')
            out['apps'] = {
                'available': True,
                'unlocked': (j_row['apps'] & ALL_APPS_MASK) == ALL_APPS_MASK and (l_row['apps'] & ALL_APPS_MASK) == ALL_APPS_MASK,
                'total': ALL_APPS_COUNT,
                'jasonCount': jc,
                'luciaCount': lc,
            }
    except (fl.FeatureError, money.SaveError, ValueError, KeyError, IndexError, TypeError):
        pass

    # 2. ScriptCellphoneGallery
    gal_ok = False
    try:
        _, grows = _gallery_rows(s.text(SEC_GALLERY))
        by_id = {aid: bs for aid, bs, _, _, _ in grows}
        albums = []
        missing_albums = 0
        missing_photos = 0
        unlocked_photos = 0
        total_photos = 0
        seen = set()
        for aid, name, full_mask, total in VERIFIED_ALBUMS:
            seen.add(aid)
            present = aid in by_id
            cur = by_id.get(aid, 0)
            target = cur | full_mask
            have = bin(cur & full_mask).count('1')
            miss = bin(target ^ cur).count('1')
            if not present:
                missing_albums += 1
            missing_photos += miss
            unlocked_photos += have
            total_photos += total
            albums.append({
                'id': '%08x' % aid, 'name': name, 'present': present,
                'bitset': cur, 'targetBitset': target, 'unlocked': have, 'total': total, 'missing': miss,
            })
        for aid, bs, _, _, _ in grows:
            if aid in seen:
                continue
            target = _gallery_target(aid, bs)
            total = target.bit_length()
            have = bin(bs).count('1')
            miss = bin(target ^ bs).count('1')
            missing_photos += miss
            unlocked_photos += have
            total_photos += total
            albums.append({
                'id': '%08x' % aid, 'name': f'Album 0x{aid:08x}', 'present': True,
                'bitset': bs, 'targetBitset': target, 'unlocked': have, 'total': total, 'missing': miss,
            })
        out['gallery'] = {
            'available': True,
            'albums': albums,
            'verifiedCount': len(VERIFIED_ALBUMS),
            'missingAlbums': missing_albums,
            'missingPhotos': missing_photos,
            'unlockedPhotos': unlocked_photos,
            'totalKnownPhotos': total_photos,
        }
        gal_ok = True
    except (fl.FeatureError, money.SaveError, ValueError, KeyError, IndexError, TypeError):
        pass

    # 3. Inventory phone_mod_container
    inv_ok = False
    try:
        _, invs = guns._inventories(s.text(SEC_INV))
        missing_mods = 0
        for who in WHO:
            st, by_kind = _inv_phone_state(invs, who)
            ch = out['characters'][who]
            code = WHO_CODE[who]
            for kind in MOD_SLOTS:
                rows = by_kind[kind]
                owned_ids = ['%08x' % r['item'] for r in rows]
                prim = _primary_row(rows, kind)
                cur_id = '%08x' % prim['item'] if prim else None
                cur_name = PHONE_MOD_NAME.get(prim['item'], f'Custom (0x{cur_id})') if prim else None
                ch['mods'][kind] = {'current': cur_id, 'currentName': cur_name, 'owned': owned_ids}
                owned_set = set(owned_ids)
                for m in PHONE_MODS[kind]:
                    if code in m['who'] and m['id'] not in owned_set:
                        missing_mods += 1
        out['mods'] = {'available': True, 'missingCount': missing_mods}
        inv_ok = True
    except (fl.FeatureError, money.SaveError, ValueError, KeyError, IndexError, TypeError):
        pass

    if not (sim_ok or gal_ok or inv_ok):
        out['problem'] = 'layout_changed'
    return out


# ---------------------------------------------------------------- apply helpers
def _validate_choice(choice):
    """Validate and normalize phone customization choice dict."""
    if not isinstance(choice, dict):
        raise fl.FeatureError('bad_request')
    allowed_top = {'jason', 'lucia', 'unlockApps', 'unlockGallery', 'unlockMods'}
    if set(choice) - allowed_top:
        raise fl.FeatureError('bad_request')
    for bk in ('unlockApps', 'unlockGallery', 'unlockMods'):
        if bk in choice and not isinstance(choice[bk], bool):
            raise fl.FeatureError('bad_request')
    per_who = {}
    for who in WHO:
        sub = choice.get(who)
        if sub is None:
            continue
        if not isinstance(sub, dict) or set(sub) - {'simRingtone', 'theme', 'case', 'ringtone', 'tint', 'wallpaper'}:
            raise fl.FeatureError('bad_request')
        clean = {}
        if 'simRingtone' in sub and sub['simRingtone'] is not None:
            rh = _norm_hex(sub['simRingtone'])
            if rh not in SIM_RINGTONE_BY_ID:
                raise fl.FeatureError('not_offered', f'SIM ringtone 0x{rh} is not a verified ringtone profile')
            clean['simRingtone'] = SIM_RINGTONE_BY_ID[rh]['u32']
        if 'theme' in sub and sub['theme'] is not None:
            th = sub['theme']
            if isinstance(th, bool) or not isinstance(th, int) or not THEME_MIN <= th <= THEME_MAX:
                raise fl.FeatureError('bad_request')
            clean['theme'] = th
        for kind in MOD_SLOTS:
            if kind in sub and sub[kind] is not None:
                mh = _norm_hex(sub[kind])
                m = PHONE_MOD_BY_KIND_ID[kind].get(mh)
                if m is None or WHO_CODE[who] not in m['who']:
                    raise fl.FeatureError('not_offered', f'{MOD_KIND_LABELS[kind]} 0x{mh} is not offered for {WHO_NAME[who]}')
                clean[kind] = m['u32']
        if clean:
            per_who[who] = clean
    return per_who, bool(choice.get('unlockApps')), bool(choice.get('unlockGallery')), bool(choice.get('unlockMods'))


def _apply_sim(t0, per_who, unlock_apps):
    """Apply ScriptCellphoneSim edits (apps bitset, active SIM ringtone, OS theme) in place."""
    sims = _sim_rows(t0)
    repls = []                                              # (vs, ve, new_bytes, sim_id, field_key, old_val, new_val, log_entry)
    for who in WHO:
        sim_id = SIM_IDS[who]
        row = sims.get(sim_id)
        if row is None:
            if unlock_apps or who in per_who:
                raise fl.FeatureError('layout_changed')
            continue
        sub = per_who.get(who) or {}
        if unlock_apps:
            if K_APPS not in row['fields']:
                raise fl.FeatureError('layout_changed')
            cur = row['apps']
            want = cur | ALL_APPS_MASK
            if want != cur:
                vs, ve = row['fields'][K_APPS]
                repls.append((vs, ve, b'%d' % want, sim_id, K_APPS, cur, want, {
                    'what': 'phone', 'label': f'{WHO_NAME[who]}: Unlocked smartphone apps',
                    'from': bin(cur & ALL_APPS_MASK).count('1'), 'to': ALL_APPS_COUNT, 'character': who,
                }))
        if 'simRingtone' in sub:
            if K_RINGTONE not in row['fields']:
                raise fl.FeatureError('layout_changed')
            cur = row['ringtone']
            want = _s32(sub['simRingtone'])
            if want != cur:
                vs, ve = row['fields'][K_RINGTONE]
                rh_old = '%08x' % (cur & fl.M32)
                rh_new = '%08x' % (sub['simRingtone'] & fl.M32)
                repls.append((vs, ve, b'%d' % want, sim_id, K_RINGTONE, cur, want, {
                    'what': 'phone', 'label': f'{WHO_NAME[who]}: Active smartphone ringtone',
                    'from': SIM_RINGTONE_BY_ID.get(rh_old, {}).get('name', f'0x{rh_old}'),
                    'to': SIM_RINGTONE_BY_ID[rh_new]['name'], 'character': who,
                }))
        if 'theme' in sub:
            if K_THEME not in row['fields']:
                raise fl.FeatureError('layout_changed')
            cur = row['theme']
            want = sub['theme']
            if want != cur:
                vs, ve = row['fields'][K_THEME]
                repls.append((vs, ve, b'%d' % want, sim_id, K_THEME, cur, want, {
                    'what': 'phone', 'label': f'{WHO_NAME[who]}: Smartphone OS theme',
                    'from': f'Style {cur}', 'to': f'Style {want}', 'character': who,
                }))
    if not repls:
        return t0, []
    t = t0
    for vs, ve, tok, *_ in sorted(repls, key=lambda x: -x[0]):
        t = t[:vs] + tok + t[ve:]
    # Read-back verification: parse full JSON and verify exact diff
    try:
        old_d, new_d = json.loads(t0), json.loads(t)
    except ValueError as e:
        raise fl.FeatureError('verify_failed') from e
    exp = copy.deepcopy(old_d)
    exp_rows = {int(r[K_SIMID]['$data'], 16): r for r in exp[SCRIPT][fl.key(SEC_SIM)][INNER][K_SIMS]}
    for _, _, _, sim_id, fk, _, new_val, _ in repls:
        exp_rows[sim_id][fk] = new_val
    if exp != new_d:
        raise fl.FeatureError('verify_failed')
    return t, [r[7] for r in repls]


def _apply_gallery(t0):
    """Unlock all verified gallery albums + fill missing lower bits on any present album in ScriptCellphoneGallery."""
    lst_s, rows = _gallery_rows(t0)
    by_id = {aid: (bs, span, bs_span, keys) for aid, bs, span, bs_span, keys in rows}
    orders = {tuple(r[4]) for r in rows}
    if len(orders) > 1:
        raise fl.FeatureError('layout_changed')
    key_order = list(orders.pop()) if orders else [K_ALBUM_NAME, K_PHOTOS_BITSET]

    updates = []                                            # (bs_s, bs_e, aid, old_bs, new_bs)
    for aid, bs, _, bs_span, _ in rows:
        want = _gallery_target(aid, bs)
        if want != bs:
            updates.append((bs_span[0], bs_span[1], aid, bs, want))
    adds = []                                               # (aid, mask)
    for aid, _, mask, _ in VERIFIED_ALBUMS:
        if aid not in by_id:
            adds.append((aid, mask))
    if not updates and not adds:
        return t0, []

    t = t0
    # Append new albums at the end of GalleryAlbumSaveData first (does not move earlier spans)
    if adds:
        recs = []
        for aid, mask in adds:
            vals = {K_ALBUM_NAME: b'{"$data":"0x%08x"}' % aid, K_PHOTOS_BITSET: b'%d' % mask}
            recs.append(b'{' + b','.join(b'"%s":%s' % (k.encode(), vals[k]) for k in key_order) + b'}')
        end = rows[-1][2][1] if rows else lst_s + 1
        t = t[:end] + (b',' if rows else b'') + b','.join(recs) + t[end:]
    # Update existing PhotosBitset tokens from the end back
    for bs_s, bs_e, _, _, want in sorted(updates, key=lambda x: -x[0]):
        t = t[:bs_s] + (b'%d' % want) + t[bs_e:]

    # Read-back verification
    try:
        old_d, new_d = json.loads(t0), json.loads(t)
    except ValueError as e:
        raise fl.FeatureError('verify_failed') from e
    exp = copy.deepcopy(old_d)
    exp_list = exp[SCRIPT][fl.key(SEC_GALLERY)][INNER][K_ALBUMS]
    upd_map = {aid: want for _, _, aid, _, want in updates}
    for r in exp_list:
        aid = int(r[K_ALBUM_NAME]['$data'], 16)
        if aid in upd_map:
            r[K_PHOTOS_BITSET] = upd_map[aid]
    for aid, mask in adds:
        rec = {}
        for k in key_order:
            rec[k] = {'$data': '0x%08x' % aid} if k == K_ALBUM_NAME else mask
        exp_list.append(rec)
    if exp != new_d:
        raise fl.FeatureError('verify_failed')

    added_photos = sum(bin(want ^ old).count('1') for _, _, _, old, want in updates) + sum(bin(mask).count('1') for _, mask in adds)
    return t, [{
        'what': 'phone', 'label': 'Unlocked smartphone photo gallery albums',
        'from': len(rows), 'to': len(rows) + len(adds),
        'albumsAdded': len(adds), 'albumsUpdated': len(updates), 'photosUnlocked': added_photos,
    }]


def _apply_inventory_mods(t0, per_who, unlock_mods):
    """Apply phone_mod_container style swaps/reorderings and/or unlockMods bulk adds in Inventory (0xd3f59a5e)."""
    top0, invs0 = guns._inventories(t0)
    # Step A: Handle explicit per-character style picks (swap primary row / promote existing / append if empty)
    swaps = {}                                              # who -> {pos: (new_guid_or_None, new_item_u32)}
    adds_by_who = {}                                        # who -> [(slot, item_u32, label_kind)]
    log = []
    touched_items = set()

    for who in WHO:
        st, by_kind = _inv_phone_state(invs0, who)
        sub = per_who.get(who) or {}
        for kind in MOD_SLOTS:
            if kind not in sub:
                continue
            want = sub[kind]
            slot = MOD_SLOTS[kind]
            touched_items.add(want)
            rows = by_kind[kind]
            existing = next((r for r in rows if r['item'] == want), None)
            prim = _primary_row(rows, kind)
            if existing is not None:
                # Already owned: if not already first in slot, swap GUID & item hash with rows[0] (no duplicates, no lost items)
                if prim is not None and existing['pos'] != prim['pos']:
                    if st.kids.get(prim['guid']) or st.kids.get(existing['guid']):
                        raise fl.FeatureError('items_layout')
                    swaps.setdefault(who, {})[prim['pos']] = (existing['guid'], existing['item'])
                    swaps.setdefault(who, {})[existing['pos']] = (prim['guid'], prim['item'])
                    log.append({
                        'what': 'phone', 'label': f'{WHO_NAME[who]}: {MOD_KIND_LABELS[kind]}',
                        'from': PHONE_MOD_NAME.get(prim['item'], '0x%08x' % prim['item']),
                        'to': PHONE_MOD_NAME.get(want, '0x%08x' % want), 'character': who,
                    })
                continue
            # Not owned yet:
            if prim is not None:
                if st.kids.get(prim['guid']):
                    raise fl.FeatureError('items_layout')
                swaps.setdefault(who, {})[prim['pos']] = (None, want)   # None => allocate fresh console GUID
                # Never lose an award wallpaper or default when putting an award wallpaper first
                if prim['item'] in AWARD_WALLPAPERS or want in AWARD_WALLPAPERS:
                    adds_by_who.setdefault(who, []).append((slot, prim['item'], kind))
                log.append({
                    'what': 'phone', 'label': f'{WHO_NAME[who]}: {MOD_KIND_LABELS[kind]}',
                    'from': PHONE_MOD_NAME.get(prim['item'], '0x%08x' % prim['item']),
                    'to': PHONE_MOD_NAME.get(want, '0x%08x' % want), 'character': who,
                })
            else:
                adds_by_who.setdefault(who, []).append((slot, want, kind))
                log.append({
                    'what': 'phone', 'label': f'{WHO_NAME[who]}: {MOD_KIND_LABELS[kind]}',
                    'from': 'none',
                    'to': PHONE_MOD_NAME.get(want, '0x%08x' % want), 'character': who,
                })

    t = t0
    high, used, low = items._console(invs0)

    def next_guid():
        nonlocal low
        while True:
            low += 1
            if low > fl.M32:
                raise fl.FeatureError('guid_overflow')
            u = (high << 32) | low
            if u not in used:
                used.add(u)
                return items._signed(u)

    # Apply swaps first (in place, high inventory index down)
    if swaps:
        parents = {who: set(items._column(invs0[guns.NTH[who]][money.K_PARENTS])) for who in swaps}
        resolved_swaps = {}
        for who in sorted(swaps, key=lambda w: -guns.NTH[w]):
            nth = guns.NTH[who]
            s_arr, _ = fl.walk(t, fl.CODE, fl.key(SEC_INV), items.K_INVS)
            a, _ = fl.elements(t, s_arr)[nth]
            mem = {k: (vs, ve) for k, vs, ve in fl.members(t, a)}
            main = mem[guns.LISTS[0]]
            cols = fl.members(t, main[0])
            old_guids = items._column(invs0[nth][guns.LISTS[0]][items.G])
            vals = []
            for pos, (new_g, new_item) in sorted(swaps[who].items()):
                if old_guids[pos] in parents[who]:
                    raise fl.FeatureError('items_layout')
                g = next_guid() if new_g is None else new_g
                vals.append((pos, g, new_item))
            resolved_swaps[who] = vals
            for ck, cvs, _ in reversed(cols):
                if ck not in (items.G, items.I):
                    continue
                toks = items._array_tokens(t, cvs)
                for pos, g, h in vals:
                    toks[pos] = b'%d' % (g if ck == items.G else h)
                t = items._rewrite_array(t, cvs, toks)
        # Verify swaps
        top1, invs1 = guns._inventories(t)
        if {k: v for k, v in top0.items() if k != guns.K_INVS} != {k: v for k, v in top1.items() if k != guns.K_INVS} or len(invs1) != len(invs0):
            raise fl.FeatureError('verify_failed')
        for i, (o, n) in enumerate(zip(invs0, invs1)):
            who = next((w for w, k in guns.NTH.items() if k == i), None)
            exp = copy.deepcopy(o)
            for pos, g, h in resolved_swaps.get(who, []):
                L = exp[guns.LISTS[0]]
                items._column(L[items.G])[pos] = g
                items._column(L[items.I])[pos] = h
            if exp != n:
                raise fl.FeatureError('verify_failed')
            if who in resolved_swaps:
                try:
                    guns._view(n, who)
                except fl.FeatureError as e:
                    raise fl.FeatureError('verify_failed') from e

    # Step B: If unlock_mods is True, queue every missing verified phone_mod_* item for both characters
    top_cur, invs_cur = guns._inventories(t)
    if unlock_mods:
        for who in WHO:
            st, _ = _inv_phone_state(invs_cur, who)
            code = WHO_CODE[who]
            already = set(st.have) | {h for _, h, _ in adds_by_who.get(who, [])}
            added_here = 0
            for kind, slot in MOD_SLOTS.items():
                for m in PHONE_MODS[kind]:
                    if code in m['who'] and m['u32'] not in already:
                        adds_by_who.setdefault(who, []).append((slot, m['u32'], kind))
                        already.add(m['u32'])
                        touched_items.add(m['u32'])
                        added_here += 1
            if added_here:
                log.append({
                    'what': 'phone', 'label': f'{WHO_NAME[who]}: Unlocked verified phone styles',
                    'from': '', 'to': f'+{added_here} styles', 'character': who, 'count': added_here,
                })

    # Step C: Append any new rows under phone_mod_container using items.py's verified writer
    if adds_by_who:
        plans, laid = {}, {}
        high, used, low = items._console(invs_cur)
        for who in sorted(adds_by_who, key=lambda w: guns.NTH[w]):
            nth = guns.NTH[who]
            st, _ = _inv_phone_state(invs_cur, who)
            p = items._Plan(who, st)
            for slot, h, _ in adds_by_who[who]:
                p.add(1, h, slot, ('old', st.phone))
            if len(items._column(invs_cur[nth][money.K_ITEMS])) + len(p.rows) > items.ITEM_MAX:
                raise fl.FeatureError('item_limit')
            plans[who] = p
            laid[who] = items._layout(p, invs_cur[nth], next_guid)
        t2 = t
        for who in sorted(plans, key=lambda w: -guns.NTH[w]):
            values, new_parents, new_items, _ = laid[who]
            t2 = items._edit(t2, guns.NTH[who], invs_cur[guns.NTH[who]], values, new_parents, new_items, [])
        top_new, invs_new = guns._inventories(t2)
        if {k: v for k, v in top_new.items() if k != guns.K_INVS} != {k: v for k, v in top_cur.items() if k != guns.K_INVS}:
            raise fl.FeatureError('verify_failed')
        for i, (a, z) in enumerate(zip(invs_cur, invs_new)):
            who = next((w for w, n in guns.NTH.items() if n == i), None)
            if who not in plans:
                if a != z:
                    raise fl.FeatureError('verify_failed')
                continue
            values, new_parents, new_items, _ = laid[who]
            items._verify(a, z, who, values, new_parents, new_items, [], plans[who])
        t = t2

    return t, log, touched_items


def _raise_phone_unlocks(s, item_ids):
    """For any phone_mod_* item in UnlockItemHashArray (6df5d2cf / 7f587594) at state 0, raise state to state | 2."""
    if not item_ids:
        return []
    try:
        found, lists = weaponunlocks._lists(s)
    except fl.FeatureError:
        return []
    todo = {}
    for u in sorted(item_ids):
        if u in found:
            n, pos, st = found[u]
            if (st & 2) == 0:
                todo[u] = (n, pos, st, st | 2)
    if not todo:
        return []
    by_sec = {}
    for u, (n, pos, old, new) in todo.items():
        by_sec.setdefault(n, []).append((pos, old, new))
    for n, edits in by_sec.items():
        t0 = s.secs[n]
        span, states = lists[n]
        if span is None:
            raise fl.FeatureError('unlock_layout')
        toks = list(states)
        for pos, _, new in edits:
            toks[pos] = b'%d' % new
        t = t0[:span[0]] + b','.join(toks) + t0[span[1]:]
        try:
            old_d, new_d = json.loads(t0), json.loads(t)
        except ValueError as e:
            raise fl.FeatureError('verify_failed') from e
        exp = copy.deepcopy(old_d)
        blk = next(iter(exp[fl.CODE].values()))
        arr = blk[weaponunlocks.K_STATES]['$data']
        for pos, _, new in edits:
            arr[pos] = new
        if exp != new_d:
            raise fl.FeatureError('verify_failed')
        s.secs[n] = t
    return [{'what': 'phone', 'label': 'Phone style unlock flags updated', 'from': 0, 'to': len(todo)}]


# ---------------------------------------------------------------- apply
def apply(b, choice):
    """Apply phone customization edits -> (new bytes, log). Refusals: bad_request, not_offered, layout_changed,
    items_layout, item_limit, guid_overflow, verify_failed."""
    per_who, unlock_apps, unlock_gallery, unlock_mods = _validate_choice(choice)
    need_sim = unlock_apps or any('simRingtone' in sub or 'theme' in sub for sub in per_who.values())
    need_inv = unlock_mods or any(any(k in sub for k in MOD_SLOTS) for sub in per_who.values())
    if not (need_sim or unlock_gallery or need_inv):
        return b, []

    s = fl.Save(b)
    log = []
    changed = False

    if need_sim:
        t0 = s.text(SEC_SIM)
        t1, slog = _apply_sim(t0, per_who, unlock_apps)
        if slog:
            s.set_text(SEC_SIM, t1)
            log += slog
            changed = True

    if unlock_gallery:
        g0 = s.text(SEC_GALLERY)
        g1, glog = _apply_gallery(g0)
        if glog:
            s.set_text(SEC_GALLERY, g1)
            log += glog
            changed = True

    if need_inv:
        i0 = s.text(SEC_INV)
        i1, ilog, touched = _apply_inventory_mods(i0, per_who, unlock_mods)
        if ilog:
            s.set_text(SEC_INV, i1)
            log += ilog
            changed = True
        ulog = _raise_phone_unlocks(s, touched)
        if ulog:
            log += ulog
            changed = True

    if not changed:
        return b, []
    return s.build(), log
