# Vice Custom - Copyright (C) 2026 NexusRisen - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Generate ui/art/explorer_thumbs.js (and optionally website Showcase JSONs) from
GTA VI Explorer's live public catalog JSONs (https://six.mics.dev, by Mic Scripts —
used with permission).

Uses the live /data/clothes.json, /data/clothes_items.json, /data/clothes_groups.json,
and /data/vehicles.json endpoints whose renders are served at:
  https://six.mics.dev/img/renders/clothes/<img_name>_t.webp
  https://six.mics.dev/img/renders/vehicles/<img_name>_t.webp

Usage:
    python tools/gen_explorer_thumbs.py [--check] [--website]
"""
import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import garmentdata  # noqa: E402
import garmentfamilies  # noqa: E402
import garments  # noqa: E402
import items as items_mod  # noqa: E402
import models3d  # noqa: E402
import npcpiecedata  # noqa: E402
import npcwear  # noqa: E402
import outfitdata  # noqa: E402

OUT = ROOT / 'ui' / 'art' / 'explorer_thumbs.js'
WEB_GARMENTS = ROOT / 'website' / 'includes' / 'explorer_garments.json'
WEB_VEHICLES = ROOT / 'website' / 'includes' / 'explorer_vehicles.json'

USER_AGENT = 'ViceCustom (+https://github.com/NexusRisen/Vice-Custom)'
CLOTHES_URL = 'https://six.mics.dev/data/clothes.json'
CLOTHES_ITEMS_URL = 'https://six.mics.dev/data/clothes_items.json'
CLOTHES_GROUPS_URL = 'https://six.mics.dev/data/clothes_groups.json'
VEHICLES_URL = 'https://six.mics.dev/data/vehicles.json'

STEM_RE = re.compile(r'(?:^|_)([a-z0-9]+_[fm][rb]1_\d{3})(?:_|$)')
STEM_TYPE_RE = re.compile(r'^([a-z0-9]+)_([fm])[rb]1_\d{3}$')
DHASH_KEY_RE = re.compile(r'^[LJ]:d([0-9a-f]{8})')

# Garment type aliases bridging older/variant stem prefixes to live types in clothes.json
TYPE_ALIASES = {
    'basebottomsports': 'basebottomssports',
    'shortscasual': 'shortschinos',
    'shortshotpants': 'shortsjeans',
    'dresstunic': 'dresssun',
    'dressplaysuit': 'dressjumpsuit',
    'apronwaist': 'apronbib',
    'bootskneehigh': 'bootslong',
    'bootsriding': 'bootslong',
    'neckwearbowtie': 'neckweartie',
    'bodypiercingsmulti': 'piercinginvearlobesstud',
    'earrings': 'piercinginvearlobeshoop',
    'piercinginvbrowltbar': 'piercinginvearlobesstud',
    'piercinginvbrowrtbar': 'piercinginvearlobesstud',
    'piercinginvbrowlthoop': 'piercinginvearlobeshoop',
    'piercinginvbrowrthoop': 'piercinginvearlobeshoop',
    'hairaccessoriescuff': 'hairaccsclip',
    'fittedheadlamp': 'hatcapcasual',
    'shirtuniform': 'shirtduty',
}

# Title / label keyword -> live garment type in clothes.json (ordered most-specific first)
TITLE_TYPE_RULES = (
    (re.compile(r'\bbathrobe\b|\brobe\b'), 'jacketrobe'),
    (re.compile(r'\bhospital\s+gown\b'), 'dresshospital'),
    (re.compile(r'\bjumpsuit\b|\boveralls?\b|\bboiler\s+suit\b'), 'dressjumpsuit'),
    (re.compile(r'\bsoldier\b|\bmilitary\b'), 'armortorsomilitary'),
    (re.compile(r'\bfootball\b'), 'armorlegfootball'),
    (re.compile(r'\bpolice\b|\bofficer\b|\bsheriff\b'), 'shirtduty'),
    (re.compile(r'\bwaitress\b|\bapron\b'), 'apronbib'),
    (re.compile(r'\bcropped\s+tank\b|\bcrop\s+tank\b'), 'tanktopcropped'),
    (re.compile(r'\btank\b|\bcami\b|\bcamisole\b|\bsinglet\b'), 'tanktopcasual'),
    (re.compile(r'\bcrop\s+top\b'), 'tshirtcrop'),
    (re.compile(r'\bbustier\b'), 'bodicebustier'),
    (re.compile(r'\bcorset\b'), 'bodicecorset'),
    (re.compile(r'\bracerback\b'), 'basetopssports'),
    (re.compile(r'\bjersey\b|\bmotocross\s+top\b'), 'tshirtsports'),
    (re.compile(r'\bt-?shirt\b|\btee\b'), 'tshirtcrewneck'),
    (re.compile(r'\bpolo\b'), 'tshirtpolo'),
    (re.compile(r'\bhawaiian\s+shirt\b|\bshirt\b'), 'shirtcasual'),
    (re.compile(r'\bblouse\b'), 'shirtblouse'),
    (re.compile(r'\bhoodie\b'), 'hoodiepullover'),
    (re.compile(r'\bsweatshirt\b|\bsweater\b|\bcrewneck\b'), 'sweatshirtcrewneck'),
    (re.compile(r'\btrucker\s+jacket\b|\bdenim\s+jacket\b'), 'jacketdenim'),
    (re.compile(r'\bzipped\s+jacket\b|\btrack\s+jacket\b|\bswingers\s+jacket\b|\bmanatees\s+jacket\b|\bflamingos\s+jacket\b'), 'jackettrack'),
    (re.compile(r'\bpounders\s+jacket\b|\bbaseball\s+jacket\b|\bvarsity\s+jacket\b'), 'jacketbaseball'),
    (re.compile(r'\bbiker\s+jacket\b|\bleather\s+jacket\b'), 'jacketbiker'),
    (re.compile(r'\bblazer\b|\bsuit\s+jacket\b'), 'jacketblazer'),
    (re.compile(r'\bjacket\b|\bcoat\b|\bvest\b'), 'jacketbomber'),
    (re.compile(r'\bswim\s+shorts\b|\bboard\s+shorts\b'), 'shortsswim'),
    (re.compile(r'\bbike\s+shorts\b|\bcycle\s+shorts\b'), 'basebottomssports'),
    (re.compile(r'\btrack\s+shorts\b'), 'shortstrack'),
    (re.compile(r'\bhot\s+pants\b|\bdenim\s+shorts\b'), 'shortsjeans'),
    (re.compile(r'\bchino\s+shorts\b|\bshorts\b'), 'shortschinos'),
    (re.compile(r'\bleggings\b|\btights\b|\bfishnets?\b'), 'pantsleggings'),
    (re.compile(r'\bjeans\b'), 'pantsjeans'),
    (re.compile(r'\bcargos?\b|\butility\s+pants\b'), 'pantscargo'),
    (re.compile(r'\bjoggers\b|\btrack\s+pants\b|\bsweatpants\b|\bmotocross\s+trousers\b'), 'pantstrack'),
    (re.compile(r'\bchinos?\b|\btrousers\b|\bslacks\b|\bpants\b'), 'pantschinos'),
    (re.compile(r'\bskirt\b'), 'skirtmini'),
    (re.compile(r'\bdress\b|\bgown\b'), 'dresssun'),
    (re.compile(r'\bbikini\b'), 'brabikini'),
    (re.compile(r'\bswimsuit\b'), 'swimsuitsport'),
    (re.compile(r'\bbra\b'), 'brasports'),
    (re.compile(r'\bboxers?\b|\bbriefs?\b|\bthong\b|\bpanties\b|\bunderwear\b'), 'undiesbriefs'),
    (re.compile(r'\bchelsea\s+boots\b'), 'bootschelsea'),
    (re.compile(r'\bankle\s+boots\b'), 'bootsankle'),
    (re.compile(r'\bknee-?high\s+boots\b|\bthigh-?high\s+boots\b'), 'bootslong'),
    (re.compile(r'\bboots\b'), 'bootscasual'),
    (re.compile(r'\bstilettos\b|\bheels\b|\bpumps\b'), 'shoescourts'),
    (re.compile(r'\bslip-?ons\b|\bcanvas\b|\bloafers?\b'), 'shoescanvas'),
    (re.compile(r'\bsandals?\b|\bslides?\b|\bflip-?flops?\b'), 'shoessandals'),
    (re.compile(r'\bsneakers\b|\brunners\b|\btennis\s+shoes\b|\btrainers\b'), 'shoessneakers'),
    (re.compile(r'\bski\s+mask\b|\bbalaclava\b'), 'wrapbalaclava'),
    (re.compile(r'\bmask\b'), 'masksnovelty'),
    (re.compile(r'\bgoggles\b'), 'gogglessports'),
    (re.compile(r'\baviators\b'), 'shadesaviators'),
    (re.compile(r'\bshades\b|\bsunglasses\b|\bglasses\b'), 'shadeswrap'),
    (re.compile(r'\bbeanie\b'), 'hatbeanie'),
    (re.compile(r'\bhelmet\b'), 'helmetmotorcycle'),
    (re.compile(r'\bcap\b|\bhat\b'), 'hatcapcasual'),
    (re.compile(r'\bchoker\b'), 'necklacechoker'),
    (re.compile(r'\bchain\b|\bnecklace\b|\bpendant\b'), 'necklacechain'),
    (re.compile(r'\bwatch\b|\bargonaut\b'), 'watchcasual'),
    (re.compile(r'\bbracelet\b|\bbangle\b'), 'braceletchain'),
    (re.compile(r'\banklet\b'), 'ankletschain'),
    (re.compile(r'\bring\b'), 'ringssignet'),
    (re.compile(r'\bhoop\s+earrings\b|\bearrings\b'), 'piercinginvearlobeshoop'),
    (re.compile(r'\bpiercing\b|\bstud\b'), 'piercinginvearlobesstud'),
    (re.compile(r'\bwaist\s+bag\b|\bfanny\s+pack\b'), 'beltattachmentfannypack'),
    (re.compile(r'\bbackpack\b|\bbag\b|\bduffel\b|\bduffle\b'), 'bagduffle'),
    (re.compile(r'\bgloves?\b'), 'glovescasual'),
    (re.compile(r'\btoenails?\b'), 'toenailsnatural'),
    (re.compile(r'\bfingernails?\b|\bnails?\b'), 'fingernailsbeauty'),
    (re.compile(r'\bcape\b'), 'capehero'),
    (re.compile(r'\btie\b|\bbowtie\b'), 'neckweartie'),
    (re.compile(r'\bbelt\b'), 'beltbucklesplate'),
    (re.compile(r'\bbadge\b'), 'badgepoliceofficer'),
    (re.compile(r'\bheadphones?\b'), 'headphonesover'),
    (re.compile(r'\bsocks?\b'), 'socksathletic'),
)

# Representative type fallback per Wardrobe category when no stem/kit/title rule hits
CAT_FALLBACK_TYPE = {
    'tops': 'tshirtcrewneck',
    'bottoms': 'pantschinos',
    'shoes': 'shoessneakers',
    'hats': 'hatcapcasual',
    'glasses': 'shadeswrap',
    'jewellery': 'necklacechain',
    'underwear': 'undiesbriefs',
    'bags': 'glovescasual',
    'piercings': 'piercinginvearlobesstud',
    'other': 'jacketbomber',
    'costume': 'dressjumpsuit',
    'full': 'dressjumpsuit',
    'feet': 'shoessneakers',
}


def _fetch_json(url):
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode('utf-8'))


def _load_existing_rims():
    if not OUT.is_file():
        return {}
    text = OUT.read_text('utf-8')
    m = re.search(r'const DATA = (\{.*?\});', text, re.S)
    if not m:
        return {}
    old = json.loads(m.group(1))
    return old.get('rims', {})


def _title_type(title):
    if not title:
        return None
    s = str(title).lower()
    for rx, gt in TITLE_TYPE_RULES:
        if rx.search(s):
            return gt
    return None


def _build_lookups(clo_data, ci_data, cg_data):
    """Build live six.mics.dev clothes render indices (all backed by /img/renders/clothes/<img_name>_t.webp)."""
    models = clo_data.get('models') or []
    model_to_img = {}
    dhash_to_img = {}
    stem_to_img = {}
    stem_rank = {}

    def _put_stem(nm, im, prio):
        mm = STEM_RE.search(nm)
        if not mm or not im:
            return
        st = mm.group(1)
        is_full = '_full' in nm
        is_ws00 = '_ws00_' in nm or nm.endswith('_ws00_full')
        is_plain = nm.startswith(st)
        rank = (1 if is_full else 0, 1 if is_ws00 else 0, prio, 1 if is_plain else 0)
        if st not in stem_to_img or rank > stem_rank[st]:
            stem_to_img[st] = im
            stem_rank[st] = rank

    for m in models:
        if not isinstance(m, dict):
            continue
        im = (m.get('img') or '').strip()
        if not im:
            continue
        nm = (m.get('name') or '').strip().lower()
        if nm:
            model_to_img[nm] = im
            _put_stem(nm, im, 3)
        hx = (m.get('hashHex') or '').strip().lower()
        if hx.startswith('0x'):
            dhash_to_img.setdefault(hx[2:].zfill(8), im)

    # Map variant/group members from clothes_groups.json to their main model's render
    for main_nm, members in (cg_data.get('g') or {}).items():
        im = model_to_img.get(main_nm.lower())
        if not im:
            continue
        for row in members or ():
            sub_nm = (row[0] if isinstance(row, list) and row else str(row)).strip().lower()
            if not sub_nm:
                continue
            model_to_img.setdefault(sub_nm, im)
            _put_stem(sub_nm, im, 2)

    # Direct in-game 8-hex kit ID -> render from clothes_items.json (27,980+ kits!)
    kit_to_img = {}
    for main_nm, rows in (ci_data.get('m') or {}).items():
        mn = main_nm.strip().lower()
        im = model_to_img.get(mn)
        if not im:
            mm = STEM_RE.search(mn)
            if mm and mm.group(1) in stem_to_img:
                im = stem_to_img[mm.group(1)]
        if not im:
            continue
        for row in rows or ():
            if isinstance(row, list) and row:
                kit_to_img[str(row[0]).strip().lower()] = im

    # Best representative render per "<type>:<f|m>"
    type_to_img = {}
    type_rank = {}
    for st in sorted(stem_to_img):
        tm = STEM_TYPE_RE.match(st)
        if not tm:
            continue
        key = f'{tm.group(1)}:{tm.group(2)}'
        rk = stem_rank.get(st, (0, 0, 0, 0))
        if key not in type_to_img or rk > type_rank[key]:
            type_to_img[key] = stem_to_img[st]
            type_rank[key] = rk

    return model_to_img, dhash_to_img, stem_to_img, kit_to_img, type_to_img


def _lookup_type(type_to_img, gtype, gen):
    if not gtype:
        return ''
    gt = TYPE_ALIASES.get(gtype.lower(), gtype.lower())
    opp = 'm' if gen == 'f' else 'f'
    return type_to_img.get(f'{gt}:{gen}') or type_to_img.get(f'{gt}:{opp}') or ''


def build_app_data(clo_data, ci_data, cg_data, veh_data):
    rims = _load_existing_rims()
    _, dhash_to_img, stem_to_img, kit_to_img, type_to_img = _build_lookups(clo_data, ci_data, cg_data)

    # Build deduplicated render table -> integer index
    img_list = []
    img_idx = {}

    def idx_of(im):
        if not im:
            return None
        i = img_idx.get(im)
        if i is None:
            i = len(img_list)
            img_idx[im] = i
            img_list.append(im)
        return i

    # Pre-index stems, types, and category fallbacks
    stems_out = {st: idx_of(im) for st, im in sorted(stem_to_img.items())}
    types_out = {k: idx_of(im) for k, im in sorted(type_to_img.items())}
    cats_out = {}
    for cat, gtype in sorted(CAT_FALLBACK_TYPE.items()):
        for gen in ('f', 'm'):
            im = _lookup_type(type_to_img, gtype, gen)
            if im:
                cats_out[f'{cat}:{gen}'] = idx_of(im)

    # Build family index for knowing what famKey already resolves to on the client
    fam_by_id = {}
    by_thash = {}
    by_title = {}
    for fk, row in garmentfamilies.FAMILIES.items():
        gen = 'f' if row[0] == 'lucia' else 'm'
        stem_raw = (row[1] or '').lower()
        if stem_raw:
            mm = STEM_RE.search(stem_raw)
            st = mm.group(1) if mm else stem_raw
            if row[3] and (row[3], gen) not in by_thash:
                by_thash[(row[3], gen)] = st
            if row[4] and (str(row[4]).lower(), gen) not in by_title:
                by_title[(str(row[4]).lower(), gen)] = st
        for hx in (row[6] or ()):
            fam_by_id[str(hx).lower()] = (fk, row)

    def client_fam_img(fk, who):
        """What VCExplorerArt.garment(id, famKey, who) would resolve WITHOUT DATA.kits[id]."""
        if not fk:
            return ''
        parts = str(fk).split(':')
        raw = (parts[1] if len(parts) > 1 else parts[0]).lower()
        mm = STEM_RE.search(raw)
        st = mm.group(1) if mm else raw
        if st in stem_to_img:
            return stem_to_img[st]
        tm = STEM_TYPE_RE.match(st)
        if tm:
            return _lookup_type(type_to_img, tm.group(1), tm.group(2))
        if raw:
            gen = 'm' if who == 'jason' else 'f'
            return _lookup_type(type_to_img, raw, gen)
        return ''

    def best_img_for(hx, fk='', row=None, who='lucia', label='', cat='', npc_stem=''):
        h = hx.lower()
        # 1. Exact kit ID from six.mics.dev/data/clothes_items.json
        if h in kit_to_img:
            return kit_to_img[h]
        # 2. Exact drawable hash (L:d<8hex> / J:d<8hex>)
        if fk:
            md = DHASH_KEY_RE.match(fk)
            if md and md.group(1) in dhash_to_img:
                return dhash_to_img[md.group(1)]
        gen = 'm' if who == 'jason' else 'f'
        opp = 'm' if gen == 'f' else 'f'
        # 3. Stem from family, npc_stem, garmentdata.FOUND, or outfitdata.NAMES
        cands = []
        if row and row[1]:
            cands.append(str(row[1]))
        if npc_stem:
            cands.append(str(npc_stem))
        if h in garmentdata.FOUND and isinstance(garmentdata.FOUND[h], (list, tuple)) and garmentdata.FOUND[h]:
            cands.append(str(garmentdata.FOUND[h][0]))
        if h in outfitdata.NAMES:
            cands.append(str(outfitdata.NAMES[h]))
        for raw in cands:
            r = raw.lower()
            mm = STEM_RE.search(r)
            st = mm.group(1) if mm else r
            if st in stem_to_img:
                return stem_to_img[st]
            tm = STEM_TYPE_RE.match(st)
            if tm:
                hit = _lookup_type(type_to_img, tm.group(1), tm.group(2))
                if hit:
                    return hit
        # 4. Cross-reference by title hash or exact title in garmentfamilies
        if row:
            if row[2]:
                hit = _lookup_type(type_to_img, row[2], gen)
                if hit:
                    return hit
            if row[3] and (row[3], gen) in by_thash:
                ref = by_thash[(row[3], gen)]
                if ref in stem_to_img:
                    return stem_to_img[ref]
                tm = STEM_TYPE_RE.match(ref)
                if tm:
                    hit = _lookup_type(type_to_img, tm.group(1), gen)
                    if hit:
                        return hit
            if row[4]:
                tl = str(row[4]).lower()
                ref = by_title.get((tl, gen)) or by_title.get((tl, opp))
                if ref:
                    if (tl, gen) in by_title and ref in stem_to_img:
                        return stem_to_img[ref]
                    tm = STEM_TYPE_RE.match(ref)
                    if tm:
                        hit = _lookup_type(type_to_img, tm.group(1), gen)
                        if hit:
                            return hit
        # 5. Title keywords on row[4] or readable label (Skip pure hair/no-mesh entries)
        for text in (row[4] if row else '', label):
            if not text:
                continue
            low = str(text).lower()
            if 'no mesh' in low or low.startswith('hair:'):
                continue
            gt = _title_type(text)
            if gt:
                hit = _lookup_type(type_to_img, gt, gen)
                if hit:
                    return hit
        # 6. Category fallback for actual clothing categories (not hair/tattoos/grillz)
        if cat in CAT_FALLBACK_TYPE:
            low = str(label or '').lower()
            if 'no mesh' not in low and not low.startswith('hair:'):
                return _lookup_type(type_to_img, CAT_FALLBACK_TYPE[cat], gen)
        return ''

    kits_out = {}

    def consider(hx, fk='', row=None, who='lucia', label='', cat='', npc_stem='', force_exact=False):
        h = str(hx).lower()
        im = best_img_for(h, fk=fk, row=row, who=who, label=label, cat=cat, npc_stem=npc_stem)
        if not im:
            return
        # Skip storing in DATA.kits only if client famKey resolution already yields the exact same render!
        if not force_exact and fk and client_fam_img(fk, who) == im:
            return
        kits_out[h] = idx_of(im)

    # A. Curated npcwear pieces (11/11 exact renders!)
    for h, info in npcwear.PIECES.items():
        fk, row = fam_by_id.get(h, ('', None))
        npc_st = npcpiecedata.PIECES.get(h, ('',))[0]
        consider(h, fk=fk, row=row, who=info['who'], label=info['label'], npc_stem=npc_st, force_exact=True)

    # B. Every garment in garments.build() (5,364 wardrobe & costume garments)
    gb = garments.build()
    for g in gb.get('garments') or ():
        h = str(g['id']).lower()
        fk, row = fam_by_id.get(h, ('', None))
        who = row[0] if row else 'lucia'
        consider(h, fk=fk, row=row, who=who, label=g.get('readable') or g.get('label') or '', cat=g.get('cat') or '')

    # C. Every item in garmentfamilies.FAMILIES (5,645 items)
    for fk, row in garmentfamilies.FAMILIES.items():
        who = row[0]
        for hx in (row[6] or ()):
            h = str(hx).lower()
            if h in kits_out:
                continue
            consider(h, fk=fk, row=row, who=who, label=row[4] or '')

    # D. Every clothing/salon item in items.catalog()
    cat_data = items_mod.catalog()
    labels_map = cat_data.get('labels') or {}
    for it in cat_data.get('items') or ():
        c = it.get('cat') or ''
        if c not in ('bags', 'bottoms', 'glasses', 'hats', 'jewellery', 'other', 'piercings', 'shoes', 'tops', 'underwear', 'cosmetics'):
            continue
        h = str(it['id']).lower()
        if h in kits_out:
            continue
        fk, row = fam_by_id.get(h, ('', None))
        who = 'jason' if it.get('c') == 'J' else 'lucia'
        lbl = (labels_map.get(h) or [''])[0] if isinstance(labels_map.get(h), list) else ''
        # For cosmetics, only attach renders when exact kit/stem/nails matches (don't put generic t-shirt on lipstick!)
        use_cat = '' if c == 'cosmetics' else c
        consider(h, fk=fk, row=row, who=who, label=lbl or it.get('name') or '', cat=use_cat)

    # E. Every NPC piece in npcpiecedata.PIECES (5,434 items — Worn by other characters / Outfit Editor try-on!)
    for h, entry in npcpiecedata.PIECES.items():
        if h in kits_out:
            continue
        stem = entry[0] if entry else ''
        ncat = entry[1] if len(entry) > 1 else ''
        who = 'jason' if ('_mr1_' in stem or '_mb1_' in stem) else 'lucia'
        fk, row = fam_by_id.get(h, ('', None))
        # Skip non-garment body hair / hidden poly meshes
        if any(tok in stem for tok in ('hiddenpoly', 'armpithair', 'leghair', 'bodyhair', 'beardfull', 'browsflat', 'teethaccsgrills')):
            continue
        consider(h, fk=fk, row=row, who=who, cat=ncat, npc_stem=stem)

    # F. Live vehicles map from six.mics.dev/data/vehicles.json
    vehicles_out = {}
    for v in (veh_data.get('models') or ()):
        if not isinstance(v, dict) or not v.get('img'):
            continue
        im = str(v['img']).strip()
        nm = str(v.get('name') or '').strip().lower()
        if nm:
            vehicles_out[nm] = im
        alias = str(v.get('alias') or '').strip().lower()
        if alias:
            vehicles_out.setdefault(alias, im)
            if alias.endswith('_mid'):
                vehicles_out.setdefault(alias[:-4], im)

    return {
        'base': 'https://six.mics.dev/img/renders/',
        'imgs': img_list,
        'rims': rims,
        'stems': stems_out,
        'types': types_out,
        'cats': cats_out,
        'kits': dict(sorted(kits_out.items())),
        'vehicles': dict(sorted(vehicles_out.items())),
    }


def render_app_js(data):
    payload = json.dumps(data, separators=(',', ':'), ensure_ascii=True)
    return (
        '// Vice Custom - GTA VI Explorer (six.mics.dev by Mic Scripts) Visual Thumbnail Index\n'
        '// Generated by tools/gen_explorer_thumbs.py from live /data/clothes*.json and /data/vehicles.json.\n'
        '// Renders served from https://six.mics.dev/img/renders/clothes/*_t.webp and vehicles/*_t.webp.\n'
        'window.VCExplorerArt = (() => {\n'
        f'  const DATA = {payload};\n'
        '  const ALIAS = {\n'
        '    basebottomsports: "basebottomssports", shortscasual: "shortschinos", shortshotpants: "shortsjeans",\n'
        '    dresstunic: "dresssun", dressplaysuit: "dressjumpsuit", apronwaist: "apronbib",\n'
        '    bootskneehigh: "bootslong", bootsriding: "bootslong", neckwearbowtie: "neckweartie",\n'
        '    bodypiercingsmulti: "piercinginvearlobesstud", earrings: "piercinginvearlobeshoop",\n'
        '    piercinginvbrowltbar: "piercinginvearlobesstud", piercinginvbrowrtbar: "piercinginvearlobesstud",\n'
        '    piercinginvbrowlthoop: "piercinginvearlobeshoop", piercinginvbrowrthoop: "piercinginvearlobeshoop",\n'
        '    hairaccessoriescuff: "hairaccsclip", fittedheadlamp: "hatcapcasual", shirtuniform: "shirtduty"\n'
        '  };\n'
        '  const STEM_RE = /(?:^|_)([a-z0-9]+_[fm][rb]1_\\d{3})(?:_|$)/;\n'
        '  const TYPE_RE = /^([a-z0-9]+)_([fm])[rb]1_\\d{3}$/;\n'
        '  const clothUrl = idx => {\n'
        '    if (typeof idx !== "number") return "";\n'
        '    const name = DATA.imgs[idx];\n'
        '    return name ? DATA.base + "clothes/" + encodeURIComponent(name) + "_t.webp" : "";\n'
        '  };\n'
        '  return {\n'
        '    source: "https://six.mics.dev",\n'
        '    rim: hash => "",\n'
        '    rimName: hash => DATA.rims[String(hash || "").toLowerCase()] || "",\n'
        '    garment: (id, famKey, who, cat) => {\n'
        '      const k = String(id || "").toLowerCase();\n'
        '      if (Object.prototype.hasOwnProperty.call(DATA.kits, k)) return clothUrl(DATA.kits[k]);\n'
        '      if (famKey) {\n'
        '        const parts = String(famKey).split(":");\n'
        '        const raw = (parts[1] || parts[0] || "").toLowerCase();\n'
        '        const m = STEM_RE.exec(raw);\n'
        '        const st = m ? m[1] : raw;\n'
        '        if (Object.prototype.hasOwnProperty.call(DATA.stems, st)) return clothUrl(DATA.stems[st]);\n'
        '        const tm = TYPE_RE.exec(st);\n'
        '        if (tm) {\n'
        '          const gt = ALIAS[tm[1]] || tm[1], g = tm[2], opp = g === "f" ? "m" : "f";\n'
        '          const hit = DATA.types[gt + ":" + g] ?? DATA.types[gt + ":" + opp];\n'
        '          if (typeof hit === "number") return clothUrl(hit);\n'
        '        } else if (raw) {\n'
        '          const gt = ALIAS[raw] || raw, g = who === "jason" ? "m" : "f", opp = g === "f" ? "m" : "f";\n'
        '          const hit = DATA.types[gt + ":" + g] ?? DATA.types[gt + ":" + opp];\n'
        '          if (typeof hit === "number") return clothUrl(hit);\n'
        '        }\n'
        '      }\n'
        '      if (cat && DATA.cats) {\n'
        '        const g = who === "jason" ? "m" : "f", opp = g === "f" ? "m" : "f";\n'
        '        const hit = DATA.cats[cat + ":" + g] ?? DATA.cats[cat + ":" + opp];\n'
        '        if (typeof hit === "number") return clothUrl(hit);\n'
        '      }\n'
        '      return "";\n'
        '    },\n'
        '    vehicle: model => {\n'
        '      const im = DATA.vehicles[String(model || "").toLowerCase()];\n'
        '      return im ? DATA.base + "vehicles/" + encodeURIComponent(im) + "_t.webp" : "";\n'
        '    },\n'
        '    counts: {imgs: DATA.imgs.length, rims: Object.keys(DATA.rims).length, stems: Object.keys(DATA.stems).length, types: Object.keys(DATA.types).length, kits: Object.keys(DATA.kits).length, vehicles: Object.keys(DATA.vehicles).length},\n'
        '  };\n'
        '})();\n'
    )


def update_website_jsons(clo_data, ci_data, cg_data, veh_data):
    """Rebuild website/includes/explorer_garments.json & update dead URLs in explorer_vehicles.json."""
    model_to_img, _, stem_to_img, kit_to_img, _ = _build_lookups(clo_data, ci_data, cg_data)

    # 1. Rebuild website/includes/explorer_garments.json using live R: -> img/renders/clothes/ paths
    model_meta = {}
    for m in (clo_data.get('models') or ()):
        if not isinstance(m, dict):
            continue
        nm = (m.get('name') or '').strip().lower()
        if nm:
            model_meta[nm] = (str(m.get('prettyName') or nm), str(m.get('sub') or ''))

    paths = []
    path_idx = {}
    models_arr = []
    model_idx = {}
    kits_map = {}
    kmeta_map = {}

    def get_pidx(im):
        key = 'R:' + im + '_t.webp'
        i = path_idx.get(key)
        if i is None:
            i = len(paths)
            path_idx[key] = i
            paths.append(key)
        return i

    def get_midx(pretty, slot):
        key = (pretty, slot)
        i = model_idx.get(key)
        if i is None:
            i = len(models_arr)
            model_idx[key] = i
            models_arr.append([pretty, slot])
        return i

    for main_nm, rows in (ci_data.get('m') or {}).items():
        mn = main_nm.strip().lower()
        im = model_to_img.get(mn)
        if not im:
            mm = STEM_RE.search(mn)
            if mm and mm.group(1) in stem_to_img:
                im = stem_to_img[mm.group(1)]
        pretty, slot = model_meta.get(mn, ('', ''))
        midx = get_midx(pretty, slot) if (pretty or slot) else -1
        pidx = get_pidx(im) if im else None
        for row in rows or ():
            if not isinstance(row, list) or not row:
                continue
            kh = str(row[0]).strip().lower()
            if pidx is not None:
                kits_map[kh] = pidx
            if midx >= 0:
                col_tag = str(row[2] or '') if len(row) > 2 else ''
                rgb1 = str(row[3] or '') if len(row) > 3 else ''
                rgb2 = str(row[4] or '') if len(row) > 4 else ''
                kmeta_map[kh] = [midx, col_tag, rgb1, rgb2]

    web_garments = {
        'base': 'https://six.mics.dev/',
        'pre': {'R': 'img/renders/clothes/', 'V': 'img/renders/vehicles/'},
        'paths': paths,
        'kits': dict(sorted(kits_map.items())),
        'models': models_arr,
        'kmeta': dict(sorted(kmeta_map.items())),
    }
    WEB_GARMENTS.write_text(json.dumps(web_garments, separators=(',', ':'), ensure_ascii=True), encoding='utf-8')
    print(f'Wrote {WEB_GARMENTS} ({WEB_GARMENTS.stat().st_size:,} bytes): {len(paths)} live paths, {len(kits_map)} kits.')

    # 2. Update website/includes/explorer_vehicles.json (fix dead H:/T: sample_clothes & non-local v_name entries!)
    if WEB_VEHICLES.is_file():
        vd = json.loads(WEB_VEHICLES.read_text('utf-8'))
        vd['base'] = 'https://six.mics.dev/'
        vd['pre'] = {'R': 'img/renders/clothes/', 'V': 'img/renders/vehicles/'}

        # Pick live sample clothes for Lucia & Jason that definitely exist in clothes.json
        def pick_live(prefixes):
            out = []
            for pfx in prefixes:
                hit = next((im for st, im in sorted(stem_to_img.items()) if st.startswith(pfx)), None)
                if hit:
                    out.append('R:' + hit + '_t.webp')
            return out

        lucia_samples = pick_live(['jacketbiker_fr1_', 'hoodiezip_fr1_', 'dresssun_fr1_', 'shoessneakers_fr1_'])
        jason_samples = pick_live(['hoodiepullover_mr1_', 'jacketbomber_mr1_', 'pantsjeans_mr1_', 'shoessneakers_mr1_'])
        if lucia_samples and 'lucia' in vd.get('chars', {}):
            vd['chars']['lucia']['sample_clothes'] = lucia_samples
        if jason_samples and 'jason' in vd.get('chars', {}):
            vd['chars']['jason']['sample_clothes'] = jason_samples

        # Update any dead H:... entries in v_name to live V:<img_name>_t.webp where vehicles.json has them
        veh_img = {}
        for v in (veh_data.get('models') or ()):
            if isinstance(v, dict) and v.get('img'):
                im = str(v['img']).strip()
                nm = str(v.get('name') or '').strip().lower()
                if nm:
                    veh_img[nm] = im
                al = str(v.get('alias') or '').strip().lower()
                if al:
                    veh_img.setdefault(al, im)
                    if al.endswith('_mid'):
                        veh_img.setdefault(al[:-4], im)

        fixed_v = 0
        dropped_v = 0
        new_vname = {}
        for k, val in (vd.get('v_name') or {}).items():
            if isinstance(val, str) and val.startswith('/'):
                new_vname[k] = val
            elif k in veh_img:
                new_vname[k] = 'V:' + veh_img[k] + '_t.webp'
                fixed_v += 1
            else:
                # Fallback to local asset if present, else omit broken H: link
                local = ROOT / 'website' / 'assets' / 'art' / 'vehicles' / f'{k}-320.webp'
                if local.is_file():
                    new_vname[k] = f'/assets/art/vehicles/{k}-320.webp'
                    fixed_v += 1
                else:
                    dropped_v += 1
        # Add any new vehicles from vehicles.json not yet in v_name
        for k, im in veh_img.items():
            new_vname.setdefault(k, 'V:' + im + '_t.webp')
        vd['v_name'] = dict(sorted(new_vname.items()))
        WEB_VEHICLES.write_text(json.dumps(vd, separators=(',', ':'), ensure_ascii=True), encoding='utf-8')
        print(f'Updated {WEB_VEHICLES}: fixed {fixed_v} vehicle paths, dropped {dropped_v} dead H: paths, total v_name={len(vd["v_name"])}.')


def main(argv=None):
    ap = argparse.ArgumentParser(description='Generate ui/art/explorer_thumbs.js from live six.mics.dev /data/ JSONs.')
    ap.add_argument('--check', action='store_true', help='Compare generated output with ui/art/explorer_thumbs.js')
    ap.add_argument('--website', action='store_true', help='Also rebuild website Showcase explorer JSONs')
    args = ap.parse_args(argv)

    clo = _fetch_json(CLOTHES_URL)
    ci = _fetch_json(CLOTHES_ITEMS_URL)
    cg = _fetch_json(CLOTHES_GROUPS_URL)
    veh = _fetch_json(VEHICLES_URL)
    data = build_app_data(clo, ci, cg, veh)
    text = render_app_js(data)

    if args.check:
        cur = OUT.read_text('utf-8') if OUT.is_file() else ''
        if cur != text:
            print('ui/art/explorer_thumbs.js is out of date; re-run tools/gen_explorer_thumbs.py', file=sys.stderr)
            return 1
        print(f'OK: {len(data["imgs"])} renders, {len(data["stems"])} stems, {len(data["types"])} types, {len(data["kits"])} kits, {len(data["vehicles"])} vehicles.')
        return 0

    OUT.write_text(text, 'utf-8')
    print(f'Wrote {OUT} ({len(text):,} bytes): {len(data["imgs"])} renders, {len(data["stems"])} stems, {len(data["types"])} types, {len(data["kits"])} kits, {len(data["vehicles"])} vehicles.')

    if args.website:
        update_website_jsons(clo, ci, cg, veh)

    return 0


if __name__ == '__main__':
    sys.exit(main())
