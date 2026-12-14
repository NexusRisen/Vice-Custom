#!/usr/bin/env python3
# Vice Custom - Copyright (C) 2026 NexusRisen - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Generate engine/charlookseth.py: head-kit ethnicity map for all swappable NPC looks
(ambient 'people' + story 'cast'/confirmed/community looks), paired with verified distinct
hands+feet body-skin kits already in engine/charlookscache.py / engine/charlooksworn.py.

Fixes the neck/body skin mismatch on ambient NPC swaps (e.g. Black Strip Club Dancer head
on Lucia's light-skinned Latina body) and gives every Body Skin Tone option a genuinely
distinct GTA VI Albedo texture without modifying upstream engine/charlooksnpc.py.

Usage:
    python tools/gen_charlookseth.py [--hash-db <path>] [--check]
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'engine'))
import charlooks  # noqa: E402
import charlookscache  # noqa: E402

OUT = ROOT / 'engine' / 'charlookseth.py'
DEFAULT_HASH_DB = Path(r'C:\Users\devry\OneDrive\Desktop\gta6-hash-database-1.0.0')
ETH_RE = re.compile(r'_(afr|cau|lat|asi|nat|mea|sas)_')
TAG_ETH = {
    '0xbcd99747': 'cau',
    '0xe9f4717c': 'cau',
    '0x9311440f': 'lat',
    '0xc68aaaa9': 'asi',
    '0xa15ae0a2': 'afr',
    '0x727202d1': 'afr',
}

# Verified (hands_kit, feet_kit) pairs per (protagonist, tone) — every primary tone
# (pale, cau, asi, lat, mea, afr, dark) uses a 100% distinct GTA VI Albedo texture ordered light -> dark,
# present in charlooks.ALL_CACHE (PS5/Xbox-proven CW_CACHE where available) & charlooks.ROLES.
# Tag 0xe9f4717c (Vicki/Belinda 0e906361/322b75c7 on Lucia, Levi e4bfafef/7e445d8c on Jason) is GTA VI's
# palest Very Fair / Pale Caucasian skin; Mandy 806b7d17/2d338191 (tag 0xbcd99747) is warmer Fair / Light.
# 'tan' maps to the real deeper bronze/tan texture (48f70771/e1b598c9 on Lucia, 480e73df/96956faa on Jason)
# for backwards compatibility with any saved drafts.
PEOPLE_SKIN = {
    ('lucia', 'pale'): ('0e906361', '322b75c7'),  # Very Fair / Pale (Vicki / Belinda — PS5/Xbox proven, palest)
    ('lucia', 'cau'):  ('806b7d17', '2d338191'),  # Fair / Light (Mandy / Valentina — PS5/Xbox proven)
    ('lucia', 'asi'):  ('4a597a36', 'ab917c53'),  # Light Warm / East Asian (Nicole — PS5 confirmed)
    ('lucia', 'lat'):  ('499da9b2', '09a9d095'),  # Warm Tan / Latina (Lorena / Mia Caminos)
    ('lucia', 'nat'):  ('499da9b2', '09a9d095'),  # Latina / Native female skin
    ('lucia', 'mea'):  ('48f70771', 'e1b598c9'),  # Deep Tan / Bronze (Guillerma / Ines — distinct deeper tan)
    ('lucia', 'sas'):  ('48f70771', 'e1b598c9'),  # South Asian / Bronze female skin
    ('lucia', 'tan'):  ('48f70771', 'e1b598c9'),  # Alias -> Deep Tan / Bronze
    ('lucia', 'afr'):  ('d16402d4', '19c25032'),  # Deep / Black (Sexyy Red — PS5/Xbox proven)
    ('lucia', 'dark'): ('45270712', '02506232'),  # Very Deep / Dark (Yolanda — deepest female skin)
    ('jason', 'pale'): ('e4bfafef', '7e445d8c'),  # Very Fair / Pale (Levi — palest male skin)
    ('jason', 'cau'):  ('8c352341', '6326fdcb'),  # Fair / Light (Niko Bellic — PS5 confirmed)
    ('jason', 'asi'):  ('504d0d6a', '2c4eaa09'),  # Light Warm / East Asian (Kevin Kueh)
    ('jason', 'lat'):  ('bd301170', '566682c8'),  # Warm Tan / Latino (Billy / Castro / Benicio)
    ('jason', 'nat'):  ('bd301170', '566682c8'),  # Latino / Native male skin
    ('jason', 'mea'):  ('480e73df', '96956faa'),  # Deep Tan / Bronze (Omar Dawoud / Cesar Navarro)
    ('jason', 'sas'):  ('480e73df', '96956faa'),  # South Asian / Bronze male skin
    ('jason', 'tan'):  ('480e73df', '96956faa'),  # Alias -> Deep Tan / Bronze
    ('jason', 'afr'):  ('18cf22e3', '316cc30d'),  # Deep / Black (Dre'Quan — PS5 confirmed)
    ('jason', 'dark'): ('41d08dc6', '6834c5ba'),  # Very Deep / Dark (Dealer Goon Milton — deepest male skin)
}
DISTINCT_TONES = ('pale', 'cau', 'asi', 'lat', 'mea', 'afr', 'dark')


def _load_hash_names(hash_db: Path):
    h2n = {}
    for fn in sorted(hash_db.rglob('*.tsv')):
        with open(fn, encoding='utf-8', errors='replace') as f:
            for line in f:
                p = line.rstrip('\n').split('\t')
                if len(p) >= 2 and len(p[0]) == 8:
                    h2n.setdefault(p[0].lower(), p[1])
    return h2n


def _albedo_of(kit):
    obj = json.loads(charlooks.ALL_CACHE[kit])
    return obj['$0xebacf18c'][0]['$0xe7cb9e1b']['$0xead733fc']['$data']


def build(hash_db: Path):
    for (who, eth), (ha, fe) in sorted(PEOPLE_SKIN.items()):
        if ha not in charlooks.ALL_CACHE or charlooks.ROLES.get(ha) != 'hands':
            raise RuntimeError(f'Invalid hands kit {ha} for {(who, eth)}')
        if fe not in charlooks.ALL_CACHE or charlooks.ROLES.get(fe) != 'feet':
            raise RuntimeError(f'Invalid feet kit {fe} for {(who, eth)}')
    for who in ('lucia', 'jason'):
        seen_h, seen_f = set(), set()
        for tone in DISTINCT_TONES:
            ha, fe = PEOPLE_SKIN[(who, tone)]
            ah, af = _albedo_of(ha), _albedo_of(fe)
            if ah in seen_h or af in seen_f:
                raise RuntimeError(f'Duplicate albedo texture for {(who, tone)}: {ha}/{fe}')
            seen_h.add(ah)
            seen_f.add(af)

    gen_entries = charlookscache.entries()
    h2n = _load_hash_names(hash_db)
    by_eth = {}
    unresolved_people = []

    for (who, pid), p in sorted(charlooks.PRESETS.items()):
        if pid == 'own' or p.get('src') == 'story':
            continue
        hks = [k for k, _ in p.get('face') or () if charlooks.ROLES.get(k) == 'head']
        hit = None
        for hk in hks:
            raw = charlooks.ALL_CACHE.get(hk)
            txt = raw.decode() if raw else gen_entries.get(hk, '')
            for m in re.finditer(r'0x([0-9a-fA-F]{8})', txt):
                nm = h2n.get(m.group(1).lower(), '')
                mm = ETH_RE.search(nm.lower())
                if mm and 'head' in nm.lower():
                    hit = (hk, mm.group(1))
                    break
            if hit:
                break
        if not hit and hks and p.get('kind') != 'people':
            for bk, _ in p.get('body') or ():
                if charlooks.ROLES.get(bk) == 'hands' and bk in charlooks.ALL_CACHE:
                    obj = json.loads(charlooks.ALL_CACHE[bk])
                    tags = {t.get('$key'): t.get('$0x063fa3f2', {}).get('$data') for t in obj.get('$0x12f85293', [])}
                    et = TAG_ETH.get(tags.get('0x0e56e910'))
                    if et:
                        hit = (hks[0], et)
                        break
        if hit:
            by_eth.setdefault(hit[1], set()).add(hit[0])
        elif p.get('kind') == 'people':
            unresolved_people.append((pid, who, hks))

    if unresolved_people:
        raise RuntimeError(f'Unresolved people heads: {unresolved_people[:5]}')
    return {eth: sorted(ks) for eth, ks in sorted(by_eth.items())}


def render(by_eth):
    total = sum(len(v) for v in by_eth.values())
    lines = [
        '# Vice Custom - Copyright (C) 2026 NexusRisen - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.',
        '"""Ethnicity-matched verified body-skin kits (hands + feet) for NPC Swap looks.',
        '',
        'Generated by tools/gen_charlookseth.py from engine/charlookscache.py, engine/charlooksworn.py,',
        'and gta6-hash-database-1.0.0. Every primary tone (pale, cau, asi, lat, mea, afr, dark) uses a',
        'distinct GTA VI Albedo texture and is verified in engine/charlookscache.py / engine/charlooksworn.py.',
        '"""',
        '',
        'PEOPLE_SKIN = {',
    ]
    for (who, eth), pair in sorted(PEOPLE_SKIN.items()):
        lines.append(f'    ({who!r}, {eth!r}): {pair!r},')
    lines.append('}')
    lines.append('')
    lines.append(f'# Compact space-separated head-kit hashes per ethnicity code ({total} ambient + cast NPC heads)')
    lines.append('_ETH_HEADS = {')
    for eth, ks in sorted(by_eth.items()):
        lines.append(f'    {eth!r}: (')
        for i in range(0, len(ks), 12):
            chunk = ' '.join(ks[i:i + 12])
            sep = ' ' if i + 12 < len(ks) else ''
            lines.append(f'        {chunk + sep!r}')
        lines.append('    ),')
    lines.append('}')
    lines.append('')
    lines.append('HEAD_ETH = {k: eth for eth, s in _ETH_HEADS.items() for k in s.split()}')
    lines.append('')
    lines.append('')
    lines.append('def skin_for_face(who, face_kits):')
    lines.append('    """Return (hands_kit, feet_kit) matching the face\'s head ethnicity, or None."""')
    lines.append('    for k, _ in face_kits or ():')
    lines.append('        eth = HEAD_ETH.get(k)')
    lines.append('        if eth:')
    lines.append('            return PEOPLE_SKIN.get((who, eth))')
    lines.append('    return None')
    lines.append('')
    return '\n'.join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description='Generate engine/charlookseth.py')
    ap.add_argument('--hash-db', type=Path, default=DEFAULT_HASH_DB)
    ap.add_argument('--check', action='store_true')
    args = ap.parse_args(argv)
    by_eth = build(args.hash_db)
    text = render(by_eth)
    if args.check:
        cur = OUT.read_text('utf-8') if OUT.is_file() else ''
        if cur != text:
            print('engine/charlookseth.py is out of date; re-run tools/gen_charlookseth.py', file=sys.stderr)
            return 1
        print(f'OK: {sum(len(v) for v in by_eth.values())} ambient NPC head ethnicities verified.')
        return 0
    OUT.write_text(text, 'utf-8')
    print(f'Wrote {OUT} ({len(text):,} bytes): {sum(len(v) for v in by_eth.values())} ambient NPC heads mapped across {len(by_eth)} ethnicities.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
