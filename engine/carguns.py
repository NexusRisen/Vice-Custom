# Vice Custom - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Guns on any vehicle (experimental): mount armed vehicle turrets, rocket pods, or nose/machine guns onto any
parked road vehicle (car, truck, SUV, motorcycle, or bicycle) by writing the gun's single part word into the
vehicle's 0x7e56d644 record word list.

Each armed vehicle weapon in GTA VI is a single 32-bit part hash in the vehicle record (no inventory row or
ammo entry exists in a save). Aircraft (planes, helicopters) and boats are refused because foreign parts on
aircraft prevent delivery and Scooter Bros does not deliver boats.

EDIT SHAPE (savedit 'carGuns'):
  {'experimental': True, 'vehicles': [{'key': '<8-hex record key>', 'guns': ['ridgway', ...]}]}
  where 'guns' is the desired set of gun keys (empty list removes all mounted foreign guns).
"""
import re

import featurelib as fl
import garage
import garagedata as gd
import money

FEATURE = 'carguns'
HEX8 = re.compile(r'^[0-9a-fA-F]{8}$')

# key: (part_word, slot_tag, donor_model, label, kind)
GUNS = {
    'ridgway':      (0x341de5d4, 'turret',   'ridgway',    'Ridgway Roof Turret',      'Roof turret'),
    'patriot3':     (0x2534d3db, 'turret',   'patriot3',   'Patriot Roof Gun',         'Roof turret'),
    'brigade':      (0x4dabe7f6, 'turret',   'brigade',    'Brigade Roof Turret',      'Roof turret'),
    'apc':          (0x07b616d2, 'turret',   'apc',        'APC Cannon Turret',        'Heavy turret'),
    'apc_remote':   (0x7d49571e, '9a9019bc', 'apc',        'APC Remote Minigun & Missiles', 'Remote turret'),
    'rhino':        (0xc94ce5e2, 'turret',   'rhino',      'Rhino Machine Gun',        'Machine gun'),
    'buzzard':      (0xd0675fd2, '9a9019bc', 'buzzard',    'Buzzard Rocket Pods',      'Rocket pods'),
    'valkyrie':     (0xf41b5611, 'ae14c0c5', 'valkyrie',   'Valkyrie Minigun',         'Minigun'),
    'valkyrie_f':   (0x42def39b, '9a9019bc', 'valkyrie',   'Valkyrie Nose Gun',        'Nose cannon'),
    'seasparrow':   (0x9cb0e25f, 'ae14c0c5', 'seasparrow', 'Sea Sparrow Machine Gun',  'Machine gun'),
    'seasparrow_r': (0xc2b52987, 'c057654a', 'seasparrow', 'Sea Sparrow Rockets',      'Rocket pods'),
}
WORD_TO_KEY = {v[0]: k for k, v in GUNS.items()}
ALL_WORDS = frozenset(WORD_TO_KEY)
BLOCKED_CLASSES = frozenset({'Planes', 'Helicopters', 'Boats'})


def catalog():
    """Static list of all 11 mountable vehicle weapons."""
    return [
        {
            'key': k,
            'word': f'{w:08x}',
            'slot': slot,
            'donor': donor,
            'label': label,
            'kind': kind,
        }
        for k, (w, slot, donor, label, kind) in GUNS.items()
    ]


def _vehicle_class(model_hash):
    info = garage.MODELS.get(model_hash)
    if not info:
        return ''
    return str(info.get('class') or '')


def read(b):
    """Read all parked vehicles in the save and which guns they currently carry."""
    s = fl.Save(b)
    if not any(e[0] == garage.SEC_VEH for e in s.ents):
        return {'feature': FEATURE, 'risk': 'experimental', 'catalog': catalog(), 'vehicles': []}
    try:
        recs = fl.payload(s.text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS]
        if not isinstance(recs, list):
            raise ValueError
    except (KeyError, ValueError, TypeError, money.SaveError):
        return {'feature': FEATURE, 'risk': 'experimental', 'catalog': catalog(), 'vehicles': [], 'problem': 'garage_layout'}

    out = []
    for idx, rec in enumerate(recs):
        try:
            key_int = rec.get(garage.K_REC_ID)
            if not isinstance(key_int, int):
                continue
            key_hex = fl.hexid(key_int)
            raw = garage._record_raw(rec)
            if not raw:
                continue
            mh = garage._record_model(raw) or 0
            words = [w & 0xffffffff for w in (garage.record_words(raw) or ())]
            cls = _vehicle_class(mh)
            allowed = cls not in BLOCKED_CLASSES
            held = [WORD_TO_KEY[w] for w in words if w in WORD_TO_KEY]
            out.append({
                'index': idx,
                'key': key_hex,
                'model': fl.hexid(mh),
                'label': garage.model_label(mh),
                'cls': cls,
                'allowed': allowed,
                'held': held,
            })
        except Exception:
            continue
    return {
        'feature': FEATURE,
        'risk': 'experimental',
        'catalog': catalog(),
        'vehicles': out,
    }


def apply(b, choice):
    """Mount or remove vehicle gun part words on parked road vehicles."""
    if not isinstance(choice, dict) or set(choice) - {'experimental', 'vehicles'}:
        raise fl.FeatureError('bad_request')
    vehs = choice.get('vehicles')
    if not isinstance(vehs, list):
        raise fl.FeatureError('bad_request')
    if not vehs:
        return b, []
    if choice.get('experimental') is not True:
        raise fl.FeatureError('experimental_off')

    plan_by_key = {}
    for entry in vehs:
        if not isinstance(entry, dict) or set(entry) != {'key', 'guns'}:
            raise fl.FeatureError('bad_request')
        key = str(entry['key']).lower().removeprefix('0x')
        if not HEX8.match(key) or not isinstance(entry['guns'], list):
            raise fl.FeatureError('bad_request')
        want = []
        for g in entry['guns']:
            if not isinstance(g, str) or g not in GUNS:
                raise fl.FeatureError('bad_request')
            if g not in want:
                want.append(g)
        plan_by_key[key] = want

    s = fl.Save(b)
    vt = s.text(garage.SEC_VEH)
    try:
        whole = fl.payload(vt, garage.SEC_VEH)
        old = whole[garage.K_RECORDS]
        if not isinstance(old, list):
            raise ValueError
    except (KeyError, ValueError, TypeError, money.SaveError):
        raise fl.FeatureError('garage_layout')

    sets = []
    log = []
    expected = {}
    for idx, rec in enumerate(old):
        key_int = rec.get(garage.K_REC_ID)
        if not isinstance(key_int, int):
            continue
        key_hex = fl.hexid(key_int)
        if key_hex not in plan_by_key:
            continue
        raw = garage._record_raw(rec)
        if not raw:
            raise fl.FeatureError('garage_layout')
        mh = garage._record_model(raw) or 0
        cls = _vehicle_class(mh)
        if cls in BLOCKED_CLASSES and plan_by_key[key_hex]:
            raise fl.FeatureError('not_allowed')
        old_words = [w & 0xffffffff for w in (garage.record_words(raw) or ())]
        old_guns = [WORD_TO_KEY[w] for w in old_words if w in WORD_TO_KEY]
        want_guns = plan_by_key[key_hex]
        if old_guns == want_guns:
            continue
        kept = [w for w in old_words if w not in ALL_WORDS]
        new_words = kept + [GUNS[g][0] for g in want_guns]
        sets.append({'index': idx, 'words': new_words})
        expected[key_hex] = want_guns
        log.append({
            'what': 'garage',
            'step': 'carguns',
            'experimental': True,
            'label': f'Vehicle guns ({garage.model_label(mh)})',
            'from': ', '.join(GUNS[g][3] for g in old_guns) or 'none',
            'to': ', '.join(GUNS[g][3] for g in want_guns) or 'none',
        })

    if not sets:
        return b, []

    vt2, _ = garage._write_record_edits(vt, old, [], [], sets=sets)
    s.set_text(garage.SEC_VEH, vt2)
    out = s.build()

    # Read-back verification
    after = read(out)
    by_key = {v['key']: v['held'] for v in after.get('vehicles', [])}
    for k, exp_guns in expected.items():
        if by_key.get(k) != exp_guns:
            raise fl.FeatureError('verify_failed')
    return out, log
