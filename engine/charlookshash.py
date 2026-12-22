# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Custom hash (Save Garage 1.62.0, anyhash-162, experimental; the owner: "please also add the option to put any hash on
a model aswell to use in-game and make sure they know it may not work etc"). Part of Character looks (charlooks.py),
offered in NPC swap behind Experimental options.

WHAT IT IS
  Players trade raw kit hashes on Discord (heads, hair, face and body kits, NPC pieces) and do things like "keep your
  NPC on Kodak but change the value underneath to Kodak's face". Every look part a preset writes only takes the kits
  that preset brings. A custom hash puts ONE kit the player types on one part of Lucia's or Jason's look, the way a
  preset's kit of that part is written:
    head        the head kit (role 'head'), in place of the head the look records hold
    hair        the hairstyle (charlooks.is_style_kit: the barber's, the story's, an NPC's), in place of the one there
    haircolour  the hair colour the Barber counts as one (barber._kind 'colour'), in place of the one there
    brows       the brows (Lucia's 'brows'; Jason's 'brows' kits that aren't one of his beards)
    beard       Jason only: his beard (barber._kind 'beard')
    overlay     a skin overlay or make-up decal, put in beside the ones there (a look has many)
    skin        the complexion (skin tone, role 'complexion'), in place of the one there
    tattoo      a tattoo or body decal, put in beside the ones there
    piece       a garment in the outfit the character wears (charlooks.WORN 9d26590d), in place of the player's
                catalogue piece on a slot (SLOTS), as Kodak's chain takes the place of Jason's necklace
  A look part (all but 'piece') goes into every look record of the character that holds a head (charlooks.records(),
  the saved-outfit slots never), at the place of the kit it replaces (beside the part's last kit for 'overlay' and
  'tattoo'; after the last kit of its group when the record holds none of that part; a record holding no kit of the
  group isn't given one, as for a preset). A part the game draws from the worn record (head, hair, brows and beard
  for Jason, overlay, tattoo: charlooks.worn_roles) also goes into the worn record, in place of what it replaces
  there, with its render-cache entry when the repo has one built from the game's data (charlooks.ALL_CACHE:
  charlookscache's built entries and the working saves' own) and both outfit pointers on the worn record, exactly as
  a preset's drawn piece. A hash without an entry is worn without one: the log and the page say it was written
  without the game's drawing data (as mmchar's hairstyles are, and the game wrote one for itself on a save on hand).
  The skin tone and the hair colour stay in the look records only, as every preset writes them, and so does a kit of
  the player's own (no preset and no game-written save wears one there): in the worn record it only takes out what
  it replaces. Nothing else is written: not the barber's hairstyle row (so a barber row the save holds stays, and
  the game may draw its style over a custom hairstyle: a look's Hair part takes the row out), not a saved outfit,
  not the inventory.

WHAT THE REPO KNOWS ABOUT A HASH (known())
  The player's own kits (charlooksdata.OWN), every preset's look kits (charlooks.ROLES, the generated looks among
  them) and outfit kits, the Barber's kinds (barber._kind), the item catalogue (items.ITEMS: hair, make-up, tattoos,
  clothes, piercings), the body-shape table, and the garments the wardrobe research found (garmentdata.FOUND). A hash
  known as another part (an eyes kit typed as a head, a T-shirt as a tattoo) is refused (hash_wrong_part, with what it
  is), and so is one known only for the other body (hash_other_body: an fr1 head on Jason). A hash the repo doesn't
  know is written only with 'anyway' (hash_unknown otherwise): the page's "Write it anyway" box, under Experimental.
  Names (name_of()) come from the same places and the hash database names already in the repo (hashnames).

THE WAY BACK
  The page keeps the own look's copy before the first custom hash is written (as for a look), and the hashes written
  (this browser). "Put back" sends them with the copy ('hashes' with the restore): an exact restore then ignores those
  kits when it checks the copy still matches the save (they aren't in the copy and may be kits the repo doesn't know,
  which charlooks.kept() would otherwise count as the player's own), takes them out of the worn record when the copy
  holds none, and writes the copy byte for byte. "Put back the look the game gives" and "Put it back anyway" take
  them out with 'hashes' too, and a later custom hash of the same part replaces an earlier one the repo doesn't know.
  Without the page's list (another browser), a hash the repo doesn't know stays where it is: Character glitches'
  "Take a kit off" (mmchar 'drop') takes it out of every record.

PLAYING AS ANOTHER SKELETON
  Not through the look records: they hold kits drawn on the player's own skeleton (fr1 or mr1). The only model number
  in a save is PlayerPed's (mmchar.py MODEL SWAP, experimental, untested: no working save changes it). Not done here.

STATES (Kerosene Plus, local change): a kit the game draws in several versions (the body piercings 809a989f: 21) has
  them as the states of its render-cache entry ($0xebacf18c, each $0x3eaddcd7). check() lists them ('states'), and a
  custom hash may name one ('state'); it is written as (kit, state) in place of (kit, base). Only a state the kit's own
  entry lists is taken (bad_request otherwise), so no state the game doesn't have is written.

EDIT {'experimental': True, who: {'custom': [{'part', 'hash', 'slot' (piece only), 'anyway' (unknown only), 'state'}],
      'hashes': [[hex, part] | [hex, 'piece', slot]]}}
  At most MAX entries, one per part ('overlay' and 'tattoo' as many as wanted, 'piece' one per slot). With a preset
  or body sliders in the same pick it is written after them (charlooks.apply runs it as a second pass).
REFUSED (FeatureError): bad_request, hash_bad (not a 32-bit hash, or 0), hash_wrong_part, hash_other_body,
  hash_unknown, hash_no_face (the write would leave a record with no head or eyes the repo knows: "Put back" needs
  one), looks_layout, no_look, verify_failed (charlooks.apply's read-back)."""
import json
import re

import barber as BB
import charlooks as L
import charlooksdata as C
import featurelib as fl
import garmentdata
import items
import storyhair as SH

M32 = 0xffffffff
MAX = 32                                                   # custom hashes in one edit per character
PARTS = ('head', 'hair', 'haircolour', 'brows', 'beard', 'overlay', 'skin', 'tattoo', 'piece')
LOOK_PARTS = tuple(p for p in PARTS if p != 'piece')
ADD_PARTS = frozenset({'overlay', 'tattoo'})              # put in beside the part's kits, never in place of one
PART_GROUP = {'head': 'face', 'hair': 'hair', 'haircolour': 'hair', 'brows': 'face', 'beard': 'face', 'overlay': 'face',
              'skin': 'face', 'tattoo': 'body'}
WHO_PARTS = {'lucia': tuple(p for p in PARTS if p != 'beard'), 'jason': PARTS}
# the outfit slots a 'piece' can take (items.ITEMS 's' of the catalogue's clothes): {slot: the page's name}
SLOTS = {'025dd593': 'Top', 'f3c4b861': 'Shirt', '022bd537': 'Jacket', '106d71ba': 'Sweater or hoodie',
         '7b3af719': 'Trousers, shorts or skirt', '85fc2386': 'Shoes', '74b680fb': 'Socks', 'a037e99f': 'Hat',
         '31ef8d0c': 'Mask', '671df70d': 'Glasses', '01add2ee': 'Watch', '0c065c44': 'Bracelet', 'a94cdcc3': 'Necklace',
         '5f8d7725': 'Earrings', '3edc3c10': 'Bra or bikini top', '75eb6957': 'Underwear', '2d09b655': 'Swimsuit',
         'f5da1b9e': 'Bag'}
ROLE_PART = {'head': 'head', 'hair': 'hair', 'haircolour': 'haircolour', 'brows': 'brows', 'overlay': 'overlay',
             'decal': 'overlay', 'complexion': 'skin', 'tattoo': 'tattoo', 'bodydecal': 'tattoo'}
HEX8 = re.compile(r'^[0-9a-f]{8}$')
NAME = re.compile(r'^[a-z0-9_][a-z0-9_.\-/]{0,95}$')


def parse(text):
    """(hash, how) for what the player typed: '0xABCDEF12' or 'abcdef12' (hex; 1 to 8 digits after 0x, exactly 8
    without: kit ids are written that way), a whole number (decimal, -2^31 to 2^32-1: a signed one is its 32-bit
    value), or a name the game hashes (joaat of it in lower case, 'name'). None when it is none of these, or 0."""
    if not isinstance(text, str):
        return None
    t = text.strip()
    if not t or len(t) > 96:
        return None
    lo = t.lower()
    m = re.fullmatch(r'0x([0-9a-f]{1,8})', lo)
    if m:
        h, how = int(m.group(1), 16), 'hex'
    elif lo.startswith('0x'):                      # 0x and not up to 8 hex digits: a typo, never a name
        return None
    elif HEX8.match(lo):
        h, how = int(lo, 16), 'hex'
    elif re.fullmatch(r'-?\d{1,10}', lo):
        v = int(lo)
        if not -(1 << 31) <= v <= M32:
            return None
        h, how = v & M32, 'decimal'
    elif NAME.match(lo):
        h, how = fl.joaat(lo), 'name'
    else:
        return None
    return (h, how) if h else None


def _who_codes(e):
    return {w for w, c in items.WHO_CODE.items() if c in (e.get('c') or '')}


_INDEX = None


def _index():
    """kit -> {'roles': {role}, 'who': {who}, 'name': the first look's name, 'role': its role there} for every preset's
    look kits, and kit -> the same with role 'piece' for every preset's outfit kits (a hand-made look's first)."""
    global _INDEX
    if _INDEX is None:
        d = {}
        looks = sorted(L.PRESETS.values(), key=lambda p: (bool(p.get('gen')), p.get('kind') == 'people'))
        for p in looks:
            if p.get('id') == 'own':
                continue
            for g in L.GROUPS + ('outfit',):
                for k, _ in p.get(g) or []:
                    role = 'piece' if g == 'outfit' else (L.ROLES.get(k) or C.OWN[p['who']].get(k))
                    e = d.setdefault(k, {'roles': set(), 'who': set(), 'name': p.get('name'), 'role': role})
                    if role:
                        e['roles'].add(role)
                    e['who'].add(p['who'])
        _INDEX = d
    return _INDEX


def known(who, kit):
    """What the repo knows of a kit (8 hex digits) for this character: {'parts': the PARTS it fits, 'what': what it
    is (a PARTS name or 'eyes', 'lashes', 'beardColour', 'hands', 'feet', 'body', 'teeth', 'item'), 'body': the
    characters whose body it is for (empty: either)}, or None when the repo doesn't know it."""
    if not HEX8.match(kit or ''):
        return None
    h = int(kit, 16)
    parts, what, body = set(), None, set()
    roles = set()
    for w in L.WHO:
        r = C.OWN[w].get(kit)
        if r:
            roles.add(r)
            body.add(w)
    ix = _index().get(kit)
    if ix:
        roles |= ix['roles'] - {'piece'}
        body |= ix['who']
        if 'piece' in ix['roles']:
            parts.add('piece')
    r = L.ROLES.get(kit)
    if r:
        roles.add(r)
    if kit in L.SHAPE_LAYER:
        roles.add('shape')
    bk = {w: BB._kind(w, h) for w in L.WHO}
    if any(bk.values()):
        for w, k in bk.items():
            if k in ('style',):
                roles.add('hair')
            elif k in ('colour', 'otherColour'):
                roles.add('haircolour')
            elif k == 'beard':
                roles.add('beard')
            elif k in ('beardColour', 'shade'):
                roles.add('beardColour')
            elif k == 'brows':
                roles.add('brows')
            elif k == 'lashes':
                roles.add('lashes')
    e = items.ITEMS.get(h)
    if e:
        body |= _who_codes(e)
        k = e.get('k')
        if k == 'tattoo':
            roles.add('tattoo')
        elif k == 'makeup':
            roles.add('overlay')
        elif k in ('clothing', 'piercing') and e.get('l') in (1, 4) and not (k == 'piercing' and e.get('l') == 1):
            parts.add('piece')
        elif k == 'piercing':                  # a shop face piercing: a look-record kit of its own kind
            what = 'item'
        elif k == 'hair' and not roles:
            roles.add('hair')
        elif not roles and 'piece' not in parts:
            what = 'item'
    if kit in garmentdata.FOUND or kit in L.PIECE_KITS:
        parts.add('piece')
        n = (garmentdata.FOUND.get(kit) or [''])[0] or ''
        if '_fr1_' in n:
            body.add('lucia')
        elif '_mr1_' in n:
            body.add('jason')
    if SH.is_style(h):
        roles.add('hair')
    for r in roles:
        if r == 'brows':
            if bk.get('jason') == 'beard' or h in BB.BEARD_KITS:
                parts.add('beard')                 # one of the Barber's beards
            elif kit in C.OWN['jason'] or 'jason' not in body or 'lucia' in body:
                parts.add('brows')                 # Jason's own brow, or a woman's brows
            else:
                parts |= {'brows', 'beard'}        # a man's 'brows' kit of another character: brows or facial hair
        elif r == 'beard':
            parts.add('beard')
        elif r in ROLE_PART:
            parts.add(ROLE_PART[r])
    if not parts and not roles and what is None:
        return None
    if not what:
        order = ('head', 'eyes', 'hair', 'haircolour', 'brows', 'beard', 'beardColour', 'lashes', 'overlay', 'decal',
                 'complexion', 'tattoo', 'bodydecal', 'hands', 'feet', 'build', 'shape', 'skinset', 'teeth', 'eyecaps')
        r = next((x for x in order if x in roles), None)
        words = {'decal': 'overlay', 'complexion': 'skin', 'bodydecal': 'tattoo', 'build': 'body', 'shape': 'body',
                 'skinset': 'body', 'eyecaps': 'teeth'}
        what = words.get(r, r) if r else ('piece' if 'piece' in parts else 'item')
        if what == 'brows' and parts == {'beard'}:
            what = 'beard'
    if who == 'lucia':
        parts.discard('beard')
    return {'parts': sorted(parts), 'what': what, 'body': sorted(body)}


def name_of(who, kit):
    """A readable name for a kit, or None: the game's and the catalogue's names (mmchar.name), a look's own kit ("Mandy:
    head"), the player's own kit, a garment the research named, or the hash database's name. Display only."""
    if not HEX8.match(kit or ''):
        return None
    h = int(kit, 16)
    try:
        import mmchar
        n = mmchar.name(h)
    except Exception:
        n = None
    if n:
        return n
    try:
        n = BB.name(kit)
    except Exception:
        n = None
    if n:
        return n
    for w in L.WHO:
        r = C.OWN[w].get(kit)
        if r:
            return '%s: %s' % ('Lucia' if w == 'lucia' else 'Jason', r)
    ix = _index().get(kit)
    if ix and ix.get('name'):
        return '%s: %s' % (ix['name'], ix.get('role') or 'piece')
    g = garmentdata.FOUND.get(kit)
    if g and g[0]:
        return g[0]
    try:
        import hashnames
        x = hashnames.lookup(h)
    except Exception:
        x = None
    return x['text'] if x else None


def verdict(who, part, kit):
    """'ok' (the repo knows it as this part, for this body), 'wrong_part', 'other_body' or 'unknown'; and known()."""
    k = known(who, kit)
    if k is None:
        return 'unknown', None
    if part not in k['parts']:
        return 'wrong_part', k
    other = 'jason' if who == 'lucia' else 'lucia'
    if k['body'] == [other]:
        return 'other_body', k
    return 'ok', k


def worn_parts(who):
    """The parts that also go into the worn record (charlooks.worn_roles)."""
    return ('head', 'hair', 'overlay', 'tattoo', 'piece') + (('brows', 'beard') if who == 'jason' else ())


def piece_slot(kit, slot):
    """The outfit slot a piece takes: a catalogue garment's own, else the one picked (SLOTS), else None (beside)."""
    e = items.ITEMS.get(int(kit, 16)) if HEX8.match(kit or '') else None
    if e and e.get('l') == 4 and e.get('s'):
        return e['s']
    return slot if slot in SLOTS else None


def states_of(kit):
    """The states a kit's render-cache entry lists (8 hex digits each, base first as the game writes them), or []."""
    e = L.ALL_CACHE.get(kit)
    if e is None:
        return []
    try:
        j = json.loads(e.decode() if isinstance(e, (bytes, bytearray)) else e)
        out = []
        for st in j.get('$0xebacf18c') or []:
            v = (st.get('$0x3eaddcd7') or {}).get('$data', '')
            v = v[2:].lower() if isinstance(v, str) and v.lower().startswith('0x') else ''
            if HEX8.match(v) and v not in out:
                out.append(v)
        return out
    except (ValueError, AttributeError, TypeError):
        return []


# Boyley1996 (local change): where a kit goes, from the category its drawing data names ($0xb53667be), with the
# category names Kerosene Plus uses (its wardrobe and slot names). where_of(kit) -> {'category', 'label', 'part',
# 'slot'} or None: the Custom hash Part (and, for a piece, the Slot) that kit belongs in, or part None where no part
# of Custom hash takes it (a body shape).
WHERE_NAMES = {"041e206d": "proxybeltbuckles", "05028601": "altbras", "05dcc7a8": "proxybasetops", "0818a780": "althoodies", "0f334493": "altpiercings", "0f8c1911": "altsocks", "119f1244": "helmets", "121d2b2b": "proxybasebottoms", "123aa1ab": "proxyeyecaps", "12805080": "proxyarmorarm", "12e116b2": "altswimsuit", "156c4292": "altlingerie", "198c9a6e": "altbagstraps", "1b2ae76c": "piercings", "1b3e549c": "shirts", "1b59d99e": "althaircaps", "1c1dd8ce": "proxyshades", "1c25fcff": "proxybackpacks", "1d36a415": "proxytshirts", "1d4c528a": "pants", "1d59e7c9": "proxyaprons", "1d79b81c": "althats", "1ed4d745": "parachutes", "1fa32872": "swimsuit", "20aafa4d": "altfullbody", "23858dce": "armorarm", "2393dfc8": "altboots", "2406af37": "altbandanas", "2530336d": "alttshirts", "25ede02a": "proxywings", "284f1925": "necklaces", "29972bf5": "proxyheadphones", "2b7f9bc8": "skintone", "2bba24d3": "beltbuckles", "2bef17a5": "altholstersshoulder", "2caa4535": "altsweatshirts", "2f8556cd": "proxyfingernails", "332e92d8": "proxysweatshirts", "357638ea": "proxynecklaces", "3599a872": "proxygoggles", "35bc0933": "altbadges", "35c97fe3": "altaprons", "3620668e": "proxypins", "36f78b53": "bagstraps", "378ad10c": "heads", "38b84c7d": "hairstrands", "398a31b5": "proxywraps", "3abfc3ee": "proxybadges", "3c31d8bf": "proxyhairstrands", "3e3e663e": "altundies", "3e433b5f": "proxylights", "3efbf17a": "proxyholstersshoulder", "3f50f104": "tanktops", "3f7f3587": "badges", "423d8367": "proxyholstersleg", "424f80a0": "makeupeyeliner", "44d2709f": "beard", "46b0d46f": "altwings", "4835f342": "proxypiercings", "485ee834": "vests", "49c12ce0": "altshorts", "4b894c48": "altbodylowers", "507c807d": "proxysuspenders", "515c25f5": "althairaccessories", "52b16a2e": "altvests", "5374a87e": "patches", "53a7715f": "proxyeyes", "53d302d9": "proxyjackets", "5519b61a": "proxybandanas", "589ad0ae": "proxyhaircaps", "58fed40c": "proxygilets", "596dbab8": "costume", "5b72184a": "proxywatches", "5ca211d2": "altteeth", "5e03c64b": "proxyfullbody", "5fa93914": "proxyhandbags", "5fc29285": "neckwear", "6034e61e": "proxysocks", "61326bc9": "proxyheads", "67c09ec8": "proxyarmortorso", "690ffee0": "sweatshirts", "69be105f": "altgilets", "6a3525f3": "proxydufflebags", "6aa98185": "proxyhelmets", "6d7004fe": "altlights", "6ede472e": "altbasebottoms", "70d4be6a": "hoodies", "71c2ec23": "altbeltbuckles", "71d870ad": "proxybodyuppers", "7505ef42": "masks", "75060bed": "altparachutes", "768bc00a": "undies", "76f0e272": "aprons", "777ec6ef": "boots", "7939aa29": "rings", "7a4cdfc3": "goggles", "7b420f92": "socks", "7b434c9a": "proxyrings", "7c3689dc": "althair", "7c3c43e7": "proxyhoodies", "7c50ad43": "brows", "7fe84e9e": "watches", "804bc50d": "altrings", "81332d8c": "altsuspenders", "813b3d06": "proxyholstersarm", "83258230": "hairaccessories", "83a664e7": "lashes", "83bc550a": "haircolor", "85dc8364": "proxybeard", "864b03ae": "hair", "874e227f": "altbackpacks", "877a2cf7": "suspenders", "87bbf6b1": "alteyes", "8947a41c": "proxygloves", "8be5b104": "proxylingerie", "8cbffd53": "makeupeyeshadow", "8d150d40": "handbags", "8e88bcde": "armorleg", "917311a8": "shorts", "95c392b3": "altholstersarm", "96edae5c": "teeth", "98647411": "proxydress", "9899d996": "proxyparachutes", "98c1c4ce": "altpatches", "9925c067": "hats", "995b4f19": "proxyvests", "9b20585a": "altdufflebags", "9bd332fb": "holstersshoulder", "9debfcc2": "proxycoats", "9f7ce58f": "makeuplipstick", "9fa9b61d": "alteyelashes", "a0d27180": "backpacks", "a0e3ab7f": "skirts", "a478703e": "lights", "a684df51": "proxybodylowers", "a997270c": "bras", "abdef141": "proxyboots", "ac641c9a": "gilets", "ac82ad6b": "fullbody", "ad29236e": "altmasks", "ad664d61": "altjackets", "ae0cadf3": "proxypatches", "aed56539": "proxypants", "b094e700": "altbasetops", "b26e035d": "lingerie", "b57e3aa1": "dufflebags", "b699a081": "althandbags", "b6aa477f": "proxyslings", "b7174333": "tshirts", "b7f3eca1": "fingernails", "b82d0dba": "jackets", "b84db493": "altbeard", "b8f8d0ae": "bandanas", "bb5a1e47": "lashescolor", "bb96160d": "proxybagstraps", "bc5d1108": "browscolor", "bc87a0f7": "slings", "bcc9a791": "headphones", "bd36ae49": "altgoggles", "be054c73": "altshades", "bf41715d": "altgloves", "bf718b3a": "wraps", "c18815d6": "proxytanktops", "c348277e": "proxyteeth", "c43cd230": "altheads", "c4f25eb5": "proxyshirts", "c694e875": "altshoes", "c721c2ab": "altheadphones", "c78a7e1b": "proxyundies", "c9789984": "altnecklaces", "c97c0c01": "altfingernails", "c9a23663": "altpants", "cdc8e407": "alttanktops", "cdd4aeb5": "haircaps", "cdecc238": "althairstrands", "cfdff07d": "altbodyuppers", "d06bd5b2": "proxymasks", "d0c4e8d3": "altshirts", "d252b18f": "proxyhairaccessories", "d2f55047": "altwraps", "d49a5421": "shades", "d61925ee": "altarmortorso", "d7c6badd": "shoes", "d8814344": "proxyarmorleg", "dab87ace": "altskirts", "dbf778a1": "proxyswimsuit", "dcee8c18": "proxyhair", "dd786bf7": "proxyeyelashes", "de72533b": "eyelashes", "df42ddf8": "altarmorarm", "e067789f": "dress", "e06d30ce": "coats", "e193801e": "holstersleg", "e42fa6f7": "bracelets", "e55253e8": "proxyneckwear", "ea24b45e": "eyes", "eabe0032": "gloves", "eca1a362": "holstersarm", "ece2d351": "altcoats", "ee602204": "alteyecaps", "ef9f3dc2": "wings", "f31023b4": "altarmorleg", "f463f569": "altpins", "f5d208e9": "proxyshorts", "f6c29cf8": "altholstersleg", "f6d4976d": "cycling", "f6da9db6": "altdress", "f833735a": "pins", "f861e7ca": "proxyshoes", "f87ba513": "eyecaps", "f8b760f6": "proxybras", "f8bb65be": "armortorso", "f8f6ea7d": "altslings", "f9c3eb12": "proxyhats", "fa35111f": "altwatches", "fc12c26e": "althelmets", "fc364cf7": "proxyskirts", "fe75e818": "altneckwear"}
WHERE_LABELS = {"0458b227": "Nipple Areola", "089b9d09": "Tattoo, Right Arm Sleeve", "0d1f1b4d": "Tattoo, Back", "0d9b4bc4": "Tattoo, Middle of Back", "12926679": "Tattoo, Front of Neck", "16af092e": "Tattoo, Chest (left)", "18c93acd": "Tattoo, Backs of Legs", "1b2ae76c": "Face Piercings", "1bf7abf8": "Hip Fat", "1f4b44fb": "Breast Size", "25c3fbe2": "Tattoo, Lower Back", "28286d14": "Tattoo, Chest (centre)", "2e3ff261": "Tattoo, Left Arm", "302a6ad5": "Tattoo, Right Ribs", "399a9c28": "Tattoo, Lower Belly #2", "509345d4": "Tattoo, Back of Right Calf", "560bfb65": "Nipple Orifices \"Tip\"", "5cd3731a": "Thigh Weight", "5cfb929b": "Tattoo, Lower Belly", "66dfdb06": "Tattoo, Left Thigh", "68a2bd50": "Tattoo, Chest (right)", "69057228": "Tattoo, Left Wrist / Forearm", "69dabb8b": "Tattoo, Chest (across breasts)", "6dd0c267": "Hip Related", "75eb5122": "Tattoo, Right Leg", "766ef65a": "Tattoo, Back & Backs of Arms", "767601ee": "Butt Related", "7bea1930": "Breast Lift", "7fea21f5": "Tattoo, Right Wrist / Forearm", "800930d2": "Body Piercings", "980c20e1": "Tattoo, Back of Neck", "9ab1c4de": "Tattoo, Left Upper Arm", "9f28e232": "Tattoo, Bum Cheek", "a87a2e0f": "Tattoo, Left Ribs", "b0ea2a38": "Tattoo, Right Thigh", "d37f7931": "Tattoo, Under Breasts", "d45cc3ce": "Makeup", "e52a2d00": "Breast Related", "ed13b364": "Tattoo, Right Thigh (front)", "f3a56b84": "Tattoo, Right Upper Arm", "fc5db08d": "Hip Height?"}
_WHERE_SLOT = {'undies': '75eb6957', 'lingerie': '75eb6957', 'bras': '3edc3c10', 'swimsuit': '2d09b655',
               'shirts': 'f3c4b861', 'tshirts': '025dd593', 'tanktops': '025dd593', 'basetops': '025dd593',
               'sweatshirts': '106d71ba', 'hoodies': '106d71ba', 'jackets': '022bd537', 'coats': '022bd537',
               'vests': '022bd537', 'gilets': '022bd537', 'pants': '7b3af719', 'shorts': '7b3af719',
               'skirts': '7b3af719', 'basebottoms': '7b3af719', 'shoes': '85fc2386', 'boots': '85fc2386',
               'socks': '74b680fb', 'hats': 'a037e99f', 'helmets': 'a037e99f', 'masks': '31ef8d0c',
               'shades': '671df70d', 'goggles': '671df70d', 'watches': '01add2ee', 'bracelets': '0c065c44',
               'necklaces': 'a94cdcc3', 'backpacks': 'f5da1b9e', 'handbags': 'f5da1b9e', 'dufflebags': 'f5da1b9e'}
_WHERE_PART = {'heads': 'head', 'hair': 'hair', 'haircolor': 'haircolour', 'brows': 'brows', 'beard': 'beard',
               'skintone': 'skin', 'makeuplipstick': 'overlay', 'makeupeyeshadow': 'overlay',
               'makeupeyeliner': 'overlay'}
_NOT_CUSTOM = ('eyes', 'teeth', 'eyelashes', 'eyecaps', 'fingernails', 'hairstrands', 'browscolor', 'lashes',
               'lashescolor', 'bodyuppers', 'bodylowers')


def where_of(kit):
    e = L.ALL_CACHE.get(kit)
    if e is None:
        return None
    try:
        j = json.loads(e.decode() if isinstance(e, (bytes, bytearray)) else e)
        v = (j.get('$0xb53667be') or {}).get('$data', '')
    except (ValueError, AttributeError, TypeError):
        return None
    cat = v[2:].lower() if isinstance(v, str) and v.lower().startswith('0x') else ''
    if not HEX8.match(cat):
        return None
    label, raw = WHERE_LABELS.get(cat), WHERE_NAMES.get(cat)
    part = slot = None
    if label:
        if label.startswith('Tattoo') or label == 'Makeup':
            part = 'overlay'
        elif label.endswith('Piercings'):
            part = 'piece'
    elif raw:
        base = raw[5:] if raw.startswith('proxy') else raw[3:] if raw.startswith('alt') else raw
        label = base
        if base in _WHERE_SLOT:
            part, slot = 'piece', _WHERE_SLOT[base]
        elif base in _WHERE_PART:
            part = _WHERE_PART[base]
        elif base not in _NOT_CUSTOM:
            part = 'piece'
    return {'category': cat, 'label': label, 'part': part, 'slot': slot}


_TOKENS = re.compile(r'(?<![0-9a-z])(?:0x)?([0-9a-f]{8})(?![0-9a-z])')


def from_line(text):
    """Boyley1996 (local change): (kit, state or None) from a pasted line with two or more 8-digit hashes: a row of
    the hash sheet (type, name, category, item, pack), Kerosene's "Add Piece by Hash" ("809A989F 4B2B0CC9") or a
    saved-NPC "=KIT:STATE". The kit is the first hash with drawing data (a category has none); the state the first
    hash after it that is one of that kit's states. None when the line has fewer than two hashes or no kit."""
    if not isinstance(text, str) or len(text) > 300:
        return None
    toks = _TOKENS.findall(text.lower())
    if len(toks) < 2:
        return None
    for i, t in enumerate(toks):
        if t != '00000000' and t in L.ALL_CACHE:
            sts = states_of(t)
            st = next((x for x in toks[i + 1:] if x in sts), None)
            return t, st
    return None


def check(who, part, text, slot=None):
    """What the page shows for a typed hash before it is added (GET /api/charlooks/hash): {'hash': 8 hex digits, 'how',
    'name' or None, 'verdict', 'what', 'parts', 'body', 'cache': the repo has its render-cache entry, 'worn': it goes
    into the outfit the character wears too, 'slot': the slot a piece takes}, or {'verdict': 'bad'}."""
    if who not in L.WHO or part not in WHO_PARTS[who]:
        raise fl.FeatureError('bad_request')
    line = from_line(text)
    got = (int(line[0], 16), 'line') if line else parse(text)
    if not got:
        return {'verdict': 'bad'}
    kit, how = '%08x' % got[0], got[1]
    v, k = verdict(who, part, kit)
    out = {'hash': kit, 'how': how, 'name': name_of(who, kit), 'verdict': v, 'what': (k or {}).get('what'),
           'parts': (k or {}).get('parts', []), 'body': (k or {}).get('body', []), 'cache': kit in L.ALL_CACHE,
           'worn': part in worn_parts(who), 'states': states_of(kit), 'where': where_of(kit), 'lineState': line[1] if line else None}
    if part == 'piece':
        out['slot'] = piece_slot(kit, slot if isinstance(slot, str) else None)
    return out


def _hashes(who, xs):
    """The page's earlier custom hashes ([[hex, part]] or [[hex, 'piece', slot]]) as {kit: (part, slot)}."""
    if xs is None:
        return {}
    if not isinstance(xs, list) or len(xs) > 64:
        raise fl.FeatureError('bad_request', who)
    out = {}
    for x in xs:
        if (not isinstance(x, list) or len(x) not in (2, 3) or not all(isinstance(y, str) for y in x)
                or not HEX8.match(x[0]) or x[1] not in PARTS or (len(x) == 3 and (x[1] != 'piece' or not HEX8.match(x[2])))
                or x[0] == '00000000'):
            raise fl.FeatureError('bad_request', who)
        out[x[0]] = (x[1], x[2] if len(x) == 3 else None)
    return out


def entries(who, xs):
    """A request's 'custom' list, checked: [{'part', 'kit', 'slot', 'anyway', 'known'}]. Refused as the module says."""
    if not isinstance(xs, list) or not xs or len(xs) > MAX:
        raise fl.FeatureError('bad_request', who)
    out, once = [], set()
    for x in xs:
        if not isinstance(x, dict) or set(x) - {'part', 'hash', 'slot', 'anyway', 'state', 'stripSlots'} or x.get('part') not in WHO_PARTS[who]:
            raise fl.FeatureError('bad_request', who)
        if 'anyway' in x and not isinstance(x['anyway'], bool):
            raise fl.FeatureError('bad_request', who)
        if 'slot' in x and (x['part'] != 'piece' or not isinstance(x['slot'], str) or x['slot'] not in SLOTS):
            raise fl.FeatureError('bad_request', who)
        strip_slots = None
        if 'stripSlots' in x:
            raw_ss = x['stripSlots']
            if x['part'] != 'piece' or not isinstance(raw_ss, list) or not all(isinstance(s, str) and s in SLOTS for s in raw_ss):
                raise fl.FeatureError('bad_request', who)
            strip_slots = tuple(dict.fromkeys(raw_ss))
        got = parse(x.get('hash'))
        if not got:
            raise fl.FeatureError('hash_bad', str(x.get('hash'))[:40])
        part, kit = x['part'], '%08x' % got[0]
        v, k = verdict(who, part, kit)
        if v == 'wrong_part':
            raise fl.FeatureError('hash_wrong_part', '%s:%s' % (kit, k['what']))
        if v == 'other_body':
            raise fl.FeatureError('hash_other_body', kit)
        if v == 'unknown' and x.get('anyway') is not True:
            raise fl.FeatureError('hash_unknown', kit)
        slot = piece_slot(kit, x.get('slot')) if part == 'piece' else None
        state = x.get('state')
        if state is not None:
            if not isinstance(state, str) or not HEX8.match(state) or state not in states_of(kit):
                raise fl.FeatureError('bad_request', who)
            if state == L.BASE:
                state = None
        key = kit if part in ADD_PARTS or (part == 'piece' and slot is None) else (part, slot)
        if key in once or kit in {e['kit'] for e in out}:
            raise fl.FeatureError('bad_request', who)
        once.add(key)
        out.append({'part': part, 'kit': kit, 'slot': slot, 'anyway': v == 'unknown', 'known': v == 'ok', 'state': state,
                    **({'stripSlots': strip_slots} if strip_slots else {})})
    return out


def fits(who, kit, part, hashes):
    """Whether a kit a record holds is the character's `part` (what a custom hash of that part replaces)."""
    if kit in hashes:
        return hashes[kit][0] == part
    r = L._role(who, kit)
    if part == 'head':
        return r == 'head'
    if part == 'hair':
        return L.is_style_kit(who, kit)
    if part == 'haircolour':
        return L._bkind(who, kit) == 'colour'
    if part == 'skin':
        return r == 'complexion'
    if part == 'beard':
        return who == 'jason' and L._bkind(who, kit) == 'beard'
    if part == 'brows':
        if who == 'jason':
            return r == 'brows' and L._bkind(who, kit) != 'beard' and int(kit, 16) not in BB.BEARD_KITS
        return r == 'brows' or L._bkind(who, kit) == 'brows'
    if part == 'overlay':
        return r in ('overlay', 'decal')
    if part == 'tattoo':
        return r in ('tattoo', 'bodydecal')
    return False


def _group(who, kit, hashes):
    if kit in hashes and hashes[kit][0] in PART_GROUP:
        return PART_GROUP[hashes[kit][0]]
    return L.group_of(who, kit)


def _restate(kits, kit, e):
    """Boyley1996 (local change): a kit already in the record keeps its place, and takes the picked state when one
    is picked (a body piercing she already wears, put on in another version); with none picked it is left as it is."""
    st = e.get('state')
    return [(k, st) if k == kit and st else (k, v) for k, v in kits] if st else kits


def _put(who, kits, e, hashes, worn=False):
    """The kits with one custom entry put in (look record, or worn record with worn=True). A kit of the player's own
    isn't worn (as no preset wears one, and no game-written save does): in the worn record it only takes out what it
    replaces."""
    part, kit = e['part'], e['kit']
    have = [k for k, _ in kits]
    mine = worn and kit in C.OWN[who]
    if part in ADD_PARTS:
        if kit in have or mine:
            return _restate(kits, kit, e)
        mine = [i for i, (k, _) in enumerate(kits) if fits(who, k, part, hashes)]
        if not mine and not worn:
            mine = [i for i, (k, _) in enumerate(kits) if _group(who, k, hashes) == PART_GROUP[part]]
            if not mine:
                return kits                        # a record with nothing of the group gets none (as a preset)
        at = mine[-1] + 1 if mine else len(kits)
        return kits[:at] + [(kit, e.get('state') or L.BASE)] + kits[at:]
    if part == 'piece':
        code = items.WHO_CODE[who]
        strip = set(e.get('stripSlots') or ())
        if e['slot']:
            strip.add(e['slot'])

        def taken(k):
            if k == kit or not strip:
                return False
            if k in hashes and hashes[k][0] == 'piece':
                return hashes[k][1] in strip
            x = items.ITEMS.get(int(k, 16)) if HEX8.match(k or '') else None
            if x and x.get('s') in strip and code in (x.get('c') or ''):
                return True
            if k in L.ALL_CACHE:
                w = where_of(k)
                if w and w.get('part') == 'piece':
                    if w.get('slot') in strip:
                        return True
                    if '2d09b655' in strip and w.get('label') in ('dress', 'fullbody', 'costume'):
                        return True
            return False
        gone = [i for i, (k, _) in enumerate(kits) if taken(k)]
    else:
        gone = [i for i, (k, _) in enumerate(kits) if k != kit and fits(who, k, part, hashes)]
    rest = [x for i, x in enumerate(kits) if i not in gone]
    if kit in have or mine:
        return _restate(rest, kit, e)
    if gone:
        at = gone[0]
    elif worn:
        at = len(kits)
    else:
        grp = [i for i, (k, _) in enumerate(kits) if _group(who, k, hashes) == PART_GROUP[part]]
        if not grp:
            return kits
        at = grp[-1] + 1
    at -= sum(1 for i in gone if i < at)
    return rest[:at] + [(kit, e.get('state') or L.BASE)] + rest[at:]


def record(who, kits, custom, hashes):
    """A look record's kits with the custom look parts put in, in the request's order."""
    out = list(kits)
    for e in custom:
        if e['part'] != 'piece':
            out = _put(who, out, e, hashes)
    return out


def worn(who, kits, custom, hashes):
    """The worn record's kits with the custom parts that are drawn from it put in."""
    out = list(kits)
    for e in custom:
        if e['part'] in worn_parts(who):
            out = _put(who, out, e, hashes, worn=True)
    return out


def face_ok(who, kits, custom):
    """A record still holds a head or eyes kit the repo knows (records() and "Put back" find a look by it)."""
    return any(L.is_head(who, k) for k, _ in kits)


# ---- Browsable 44k+ Draw-Cache Catalog (Boyley1996 drawing data + npcpiecedata + garment names) ----
_CAT_RE = re.compile(r'"\$0xb53667be"\s*:\s*\{\s*"\$data"\s*:\s*"0x([0-9a-fA-F]{8})"')
_STATE_RE = re.compile(r'"\$0x3eaddcd7"\s*:\s*\{\s*"\$data"\s*:\s*"0x([0-9a-fA-F]{8})"')
_CATALOG_CACHE = None

CATALOG_BUCKETS = (
    ('all', 'All Cached'),
    ('bras', 'Bras'),
    ('undies', 'Underwear & Lingerie'),
    ('swimsuit', 'Swimwear'),
    ('tops', 'Tops & Jackets'),
    ('bottoms', 'Pants, Shorts & Skirts'),
    ('full', 'Dresses & Full Body'),
    ('shoes', 'Shoes & Socks'),
    ('piercings', 'Piercings'),
    ('tattoos', 'Tattoos & Makeup'),
    ('hair', 'Hair, Brows & Beard'),
    ('acc', 'Accessories'),
    ('other', 'Other / Unnamed'),
)

_BUCKET_MAP = {
    'bras': 'bras',
    'undies': 'undies', 'lingerie': 'undies',
    'swimsuit': 'swimsuit',
    'shirts': 'tops', 'tshirts': 'tops', 'tanktops': 'tops', 'basetops': 'tops',
    'sweatshirts': 'tops', 'hoodies': 'tops', 'jackets': 'tops', 'coats': 'tops', 'vests': 'tops', 'gilets': 'tops',
    'pants': 'bottoms', 'shorts': 'bottoms', 'skirts': 'bottoms', 'basebottoms': 'bottoms',
    'dress': 'full', 'fullbody': 'full', 'costume': 'full',
    'shoes': 'shoes', 'boots': 'shoes', 'socks': 'shoes',
    'piercings': 'piercings',
    'makeuplipstick': 'tattoos', 'makeupeyeshadow': 'tattoos', 'makeupeyeliner': 'tattoos',
    'hair': 'hair', 'haircolor': 'hair', 'brows': 'hair', 'beard': 'hair', 'hairaccessories': 'hair', 'haircaps': 'hair',
}


def _bucket_for(label, raw_name):
    if label:
        if label.startswith('Tattoo') or label == 'Makeup':
            return 'tattoos'
        if label.endswith('Piercings'):
            return 'piercings'
    if raw_name:
        base = raw_name[5:] if raw_name.startswith('proxy') else raw_name[3:] if raw_name.startswith('alt') else raw_name
        if base in _BUCKET_MAP:
            return _BUCKET_MAP[base]
        if base not in _NOT_CUSTOM and base != 'heads' and base != 'skintone':
            return 'acc'
    return 'other'


def _build_catalog():
    global _CATALOG_CACHE
    if _CATALOG_CACHE is not None:
        return _CATALOG_CACHE
    try:
        import npcpiecedata as ND
        npc_pieces = ND.PIECES
        npc_people = ND.PEOPLE
    except Exception:
        npc_pieces, npc_people = {}, ()

    rows = []
    for kit, raw in L.ALL_CACHE.items():
        s = raw.decode('ascii', 'ignore') if isinstance(raw, (bytes, bytearray)) else str(raw)
        mc = _CAT_RE.search(s)
        cat = mc.group(1).lower() if mc else ''
        sts = _STATE_RE.findall(s)
        sc = len(set(x.lower() for x in sts)) if sts else 1

        wlabel = WHERE_LABELS.get(cat)
        wraw = WHERE_NAMES.get(cat)
        part = slot = None
        if wlabel:
            if wlabel.startswith('Tattoo') or wlabel == 'Makeup':
                part = 'overlay'
            elif wlabel.endswith('Piercings'):
                part = 'piece'
            lbl = wlabel
        elif wraw:
            base = wraw[5:] if wraw.startswith('proxy') else wraw[3:] if wraw.startswith('alt') else wraw
            lbl = base.capitalize()
            if base in _WHERE_SLOT:
                part, slot = 'piece', _WHERE_SLOT[base]
            elif base in _WHERE_PART:
                part = _WHERE_PART[base]
            elif base not in _NOT_CUSTOM:
                part = 'piece'
        else:
            lbl = 'Unnamed'
            part = 'piece'

        bucket = _bucket_for(wlabel, wraw)

        # Resolve human name, model, body fit, and NPC wearers
        np = npc_pieces.get(kit)
        model = np[0] if np else ''
        by = tuple(
            (npc_people[i][0] if isinstance(npc_people[i], (tuple, list)) else str(npc_people[i]))
            for i in (np[2][:4] if np else ()) if 0 <= i < len(npc_people)
        )
        body = ''
        if '_fr1_' in model:
            body = 'lucia'
        elif '_mr1_' in model:
            body = 'jason'

        nm = None
        kint = int(kit, 16)
        it = items.ITEMS.get(kint)
        if it:
            nm = it.get('n') or None
            cc = it.get('c') or ''
            if not body and cc == 'F':
                body = 'lucia'
            elif not body and cc == 'M':
                body = 'jason'
        if not nm and model:
            nm = model.replace('_fr1_', ' ').replace('_mr1_', ' ').replace('_', ' ').strip().title()

        if kit == '809a989f':
            nm = 'Body Piercings (21 Variants)'
        elif kit == '662d9bf7' and not nm:
            nm = 'Mandy’s Leopard Bra'
        elif kit == '191c995c' and not nm:
            nm = 'G-String Underwear'
        elif kit == '9690a6d0' and not nm:
            nm = 'Fluffy Slippers'
        elif kit == '8b79f04a' and not nm:
            nm = 'Large Peony Tattoo'

        # Priority rank: named NPC/item pieces first, then multi-version, then rest
        rank = (0 if (nm and by) else 1 if nm else 2 if sc > 1 else 3, nm or kit)
        hay = ' '.join(x for x in (kit, nm or '', model, lbl, ' '.join(by)) if x).lower()
        rows.append({
            'hash': kit,
            'name': nm or '',
            'model': model,
            'label': lbl,
            'bucket': bucket,
            'part': part or 'piece',
            'slot': slot or '',
            'body': body,
            'by': list(by),
            'statesCount': sc,
            '_rank': rank,
            '_hay': hay,
        })
    rows.sort(key=lambda r: r['_rank'])
    _CATALOG_CACHE = rows
    return _CATALOG_CACHE


def catalog_query(who='lucia', cat='all', q='', named=False, multi=False, offset=0, limit=60):
    """Query the 44,335+ draw-cached catalog for Lucia or Jason with category, search, and pagination."""
    if who not in L.WHO:
        raise fl.FeatureError('bad_request')
    rows = _build_catalog()
    other = 'jason' if who == 'lucia' else 'lucia'
    terms = [t.lstrip('0x') if t.startswith('0x') and len(t) > 4 else t for t in str(q or '').strip().lower().split() if t]
    cat = str(cat or 'all').strip().lower()
    offset = max(0, int(offset or 0))
    limit = max(1, min(120, int(limit or 60)))

    counts = {k: 0 for k, _ in CATALOG_BUCKETS}
    matched = []
    total_all = 0
    for r in rows:
        if r['body'] == other:
            continue
        if who == 'lucia' and r['part'] == 'beard':
            continue
        if named and not r['name']:
            continue
        if multi and r['statesCount'] < 2:
            continue
        if terms and not all(t in r['_hay'] for t in terms):
            continue
        total_all += 1
        counts['all'] += 1
        b = r['bucket']
        counts[b] = counts.get(b, 0) + 1
        if cat == 'all' or b == cat:
            matched.append(r)

    page = [{k: v for k, v in r.items() if not k.startswith('_')} for r in matched[offset:offset + limit]]
    return {
        'who': who,
        'total': len(matched),
        'totalAll': total_all,
        'offset': offset,
        'limit': limit,
        'buckets': [[k, lbl, counts.get(k, 0)] for k, lbl in CATALOG_BUCKETS],
        'items': page,
    }
