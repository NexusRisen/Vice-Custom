"""Lazy lookup index for uncatalogued wearable garment kit IDs and verified wardrobe state names."""
import base64
import json
import re
import zlib

import kitindexdata as _D

_CACHE = None
_BY_MODEL = None

_FIT_RE = re.compile(r'_(fr1|mr1|fb1|mb1|fo1|mo1|fi1|mi1|fa1|ma1)_', re.I)
_SLOT_CAT = {
    'Tops & Jackets': 'tops',
    'T-shirts & Undershirts': 'tops',
    'Pants, Shorts & Skirts': 'bottoms',
    'Dresses & Full Body': 'full',
    'Shoes': 'shoes',
    'Hats & Helmets': 'hats',
    'Masks': 'hats',
    'Glasses': 'glasses',
    'Underwear': 'under',
    'Bags & Holsters': 'other',
    'Body Armor': 'tops',
    'Gloves & Nails': 'other',
    'Watches & Jewellery': 'other',
    'Badges & Belts': 'other',
    'Chains & Ties': 'other',
    'Piercings': 'other',
    'Body Parts & Other': 'other',
}
_SLOT_GROUP = {
    'Tops & Jackets': 'tops',
    'T-shirts & Undershirts': 'tops',
    'Body Armor': 'tops',
    'Pants, Shorts & Skirts': 'bottoms',
    'Dresses & Full Body': 'full',
    'Shoes': 'feet',
    'Hats & Helmets': 'head',
    'Masks': 'head',
    'Glasses': 'head',
    'Underwear': 'under',
}


def _load():
    global _CACHE
    if _CACHE is None:
        _CACHE = json.loads(zlib.decompress(base64.b85decode(_D.DATA)))
    return _CACHE


def states():
    """{hex8: state_name}: verified joaat-checked wardrobe state names."""
    return _load()['states']


def state_words():
    """Tuple of verified wardrobe state words."""
    return tuple(sorted(set(states().values())))


def _model_stem(drawable):
    parts = drawable.split('_')
    for i, p in enumerate(parts):
        if p.lower() in ('fr1', 'mr1', 'fb1', 'mb1', 'fo1', 'mo1', 'fi1', 'mi1', 'fa1', 'ma1') and i + 1 < len(parts):
            return '_'.join(parts[:i + 2])
    return drawable


def info(kit):
    """Metadata dict for an 8-hex wearable kit ID, or None if not in the index."""
    x = str(kit or '').lower().removeprefix('0x').zfill(8)
    d = _load()
    row = d['kits'].get(x)
    if not row:
        return None
    mi, ktype, colour, rgb, who_code = row
    drawable, pretty, slot = d['models'][mi]
    m = _FIT_RE.search(drawable)
    fit = m.group(1).lower() if m else None
    who = []
    if 'L' in who_code or fit == 'fr1':
        who.append('lucia')
    if 'J' in who_code or fit == 'mr1':
        who.append('jason')
    other_body = bool(fit and fit not in ('fr1', 'mr1') and not who)
    name = f'{pretty} ({colour})' if colour else pretty
    stem = _model_stem(drawable)
    return {
        'id': x,
        'name': name,
        'pretty': pretty,
        'model': stem,
        'drawable': drawable,
        'slot': slot,
        'cat': _SLOT_CAT.get(slot, 'other'),
        'group': _SLOT_GROUP.get(slot, 'other'),
        'type': ktype,
        'colour': colour or None,
        'rgb': ('#' + rgb) if rgb else None,
        'fit': fit,
        'who': who,
        'otherBody': other_body,
    }


def by_model(name):
    """Return [hex8, ...] of wearable kit IDs for a drawable name or model stem (colourways first)."""
    global _BY_MODEL
    if _BY_MODEL is None:
        d = _load()
        idx = {}
        for kid, row in d['kits'].items():
            drawable = d['models'][row[0]][0].lower()
            stem = _model_stem(drawable).lower()
            prio = 0 if row[1] == 'c' else (1 if row[1] == 'k' else 2)
            idx.setdefault(drawable, []).append((prio, kid))
            if stem != drawable:
                idx.setdefault(stem, []).append((prio, kid))
        _BY_MODEL = {k: [kid for _, kid in sorted(v)] for k, v in idx.items()}
    key = str(name or '').strip().lower()
    return list(_BY_MODEL.get(key, ()))
