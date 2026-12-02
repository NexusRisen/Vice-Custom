# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Add vehicles to garages and give garages and properties, written the way the game writes them (Save Garage feature
module, engine only). Data: garagedata.py (generated). Thanks to slaysohard on Discord for the mega save and the 100%
save, which much of the catalogue comes from.

WHAT IT CHANGES (Lucia's inventory 0 in section d3f59a5e holds every vehicle and property of both characters)
  Giving a property (properties.give):
  * the main list: the property item at slotid_property under property_storage (impound lots: property_storage_impound),
    each of its garage containers under it (slotid_garage_container, or slotid_garage_container_ambient for a story
    safehouse's parking) and each container's garage_0N at slotid_garage, Quantity 1, not equipped, with consecutive
    GUIDs at the offsets every save that has the property shows (property g, container g+1, garage g+2, a second
    container g+3 and its garage g+4, ...);
  * Items: (row << 4) | 1 for each row; ParentGuids: the property and each container (a garage only once a car is in it);
  * the unlock lists (6df5d2cf / 7f587594): the property's state set to the one the game gives it while owned (15; the
    stockyard 14, the GTA+ garage 6); story safehouses and the Vintage Vice City garage are not listed there;
  * stats: propertiesowned + 1 for a garage, an edition garage or an unavailable garage (the game leaves impound lots,
    story safehouses and 398a64a7 out of that count, in every game-written save);
  * the checking ledger: for a garage Vice City Real Estate sells, the entry the game writes for a purchase (BusinessLabel
    bde010d8 "Vice City Real Estate", owner Lucia, the label's fixed 64-bit value, the next EntryId, the running balance)
    with the amount 0, since nothing is paid; the oldest entry goes when the list holds 100, as the game keeps it. The
    game writes none for the garages the story gives (82398b06, 72254fb4, the stockyard) or for edition garages.
  Adding a car to a garage spot (add):
  * the vehicles list (list 2, 19 columns): one row under the garage_0N row, at slotid_vehicle_<k>: ItemIds
    vehiclespec_<model>_base_spec_item, Quantities 1, not equipped, impound lot 0, ParkingSpots = SlotIds,
    SerialNumbers the stock configuration hash (when unused in the save) or a fresh value no row or tracked vehicle has,
    SaveKeys the record id (0 without a record), VehicleBitSets 48 with a record (0x30, parked and registered) or 0
    without one, Owners 0, Properties the property, RepairCosts 0, OriginalPresets the build's preset or 0,
    $0x953769aa true, LastRadioStations 0; Items (row << 4) | 2; signed and unsigned columns as the game writes them;
  * its child rows under it (main list): registration (item 0x1b0f3a0e at slotid_registration, equipped) for motorised
    road vehicles so the car spawns registered instead of red/WANTED; the five base wear rows (bodywork, engine,
    interior, wheels, tires at slotid_vmod_<model>_base_wear_<kind>, not equipped) for four-wheeled civilian road
    vehicles; and its trunk (vehicle_trunk_storage_<n> at slotid_trunk, not equipped) when every game-written row of
    the model has that size (garagedata.MODELS trunk);
  * the record (Vehicles section 7e56d644): a complete garage-form vehicle record built from garagestock.STOCK (native
    stock part lists from the SaveRift catalog, or shared community builds) or a donor record of the same model from
    garagedata.DONORS, written as {id, version 1, crc = zlib CRC-32 of the bytes, bytes}, with the plate the add names
    ("plate") or else Save Garage's own, "SAV  GAR" (see PLATES below), or none: SaveKey 0 when no build exists or
    none is asked for;
  * stats: ownednow.<model>_base_spec true (every owned model reads true in game-written saves; nothing is bought, so
    the purchase counters stay); the compendium lists the model when it doesn't yet (vehicles_compendium.py, with its
    page counters), and the 100% figure is worked out again.
  Adding an edition car (add with "edition": true; the GTA+ Elegy, the Ultimate Edition Dominator Buggy, the Vintage
  Vice City '55 Stanier): the row in vehicle_storage_exclusive at the car's own slot, ParkingSpots slotid_vehicle_0 and
  Properties its edition garage, its fixed serial, with its kit (slotid_vmod_<model>_base_kits), registration and trunk
  under it (GUIDs g+1, g+2, g+3, all equipped). Without a record it is the car before delivery (SaveKey 0,
  VehicleBitSets 0), exactly as the game writes it; with the donor record it is the delivered car (the game's bits
  and preset), and its edition garage is given with it when the save lacks it, as the game delivers them together.
  Changing a parked car's plate (plates; built on NexusRisen's pull request #38 and HelloMoon-1's pull request #41,
  written for this module): the 8 bytes of the record's plate TLV (tag 7) and the record's CRC-32, nothing else. Every
  one of the 839 records of the owner's game-written saves has exactly one plate TLV of 8 bytes. Only a car parked in
  a garage spot whose record is in the garage form (the plate TLV alone) is changed: that record holds the car's plate
  and keeps it from save to save (Chavos XS, '72 Tulip, Comet S2 through A1-A6). A street record (tags 2-9) swaps
  between the plate and the placeholder "BOB  RU" from one save to the next (the Baller ST-D, A2-A6), and a car the game
  parked while its street record held the placeholder keeps the placeholder in the garage form (the '80 Impaler,
  A5-A6): the save holds no plate for those, so they are left alone. Edition cars, impounded cars and the story cars of
  a safehouse's parking are left alone too. The plate goes in as the game lays its plates out (PLATES below).
  Removing a car (remove) is the exact inverse of adding one: only that car's own rows go -- its vehicle row and, under
  it, the parts the game (or an add) put there, its whole subtree -- together with its vehicle record. The main and
  vehicle lists lose exactly those rows; the Items array and ParentGuids are re-numbered and a ParentGuids entry no row
  points to any more is dropped (the garage the car stood in, once it is empty, the car's own row once its trunk is
  gone); every value that stays keeps the exact bytes the game wrote. Nothing else -- no stat, no compendium entry, no
  unlock, no ledger line -- is touched: the model stays "owned" and the 100% count unchanged even when its last car
  goes, so removing a car never lowers completion, and adding a car then removing it returns the inventory and the
  records to the original bytes (the stats and compendium the add touched stay as it left them). A car named by a
  record id it doesn't have, or a spot that holds no car, is a clean no-op.
  Replacing a car (replace) takes it out and adds a chosen model in the freed spot: the removal above, then the ordinary
  add path (the model's own record, trunk, plate, the spot now free, every add check), so one car leaves and one car of
  the model asked arrives in its place.

PLATES (how the game lays one out, and what a plate written here may be)
  The game draws each of a plate's 8 positions in its own place, and the state emblem in the middle of a Leonida plate
  covers positions 4 and 5. On the PS5 (30 Nov 2026), 1.37.0's left-aligned "NZTEST1 " read NZT, the emblem over E and
  S, then T1 and a blank 8th position. The game's own plates leave those two positions blank: of the 47 record/plate
  pairs in the owner's game-written saves, 40 are 3 characters, 2 blanks, 3 characters, every registration
  ("EN4  76T", "AR2  28X") and the game's vanity-style plates ("ZR0  FKS", "MTW  VC8", "TH3  0VH") among them, and the
  other 7 are story and special plates ("J26 4B7 ", "ODQ 2250", the GTA+ Elegy's "VBFIGHTR", an all-digit one). The
  two third-party saves add 18 more in that layout; the rest of theirs are the '70 Ganado's "J26 4B7 " and editors'
  plates with characters under the emblem ("VIC MOD", "BYEBYE", "RHINO 01").
  A half shorter than 3 starts at the half's first position and ends in spaces. The one short half the game writes,
  its placeholder's "RU", stands in positions 6 and 7 with position 8 blank ("BOB  RU " in the garage form, a NUL there
  in the street form), and no plate the game wrote has a blank in position 1 or 6, the first of either half. So
  "AB CDE" is written "AB   CDE", "ABC DE" "ABC  DE " and "ABC" "ABC     ". A plate's characters are A-Z and 0-9: the
  game's plates use all 36 and nothing else.
  A plate written here (plate_halves): the left and the right half with spaces between them ("NZT EST", or "NZT  EST"
  as read() shows it), or up to 6 characters without a space, split after the third ("NZTEST"); 1 to 3 characters
  left of the emblem and up to 3 right of it. A car the Garage adds with a record gets DONOR_PLATE "SAV  GAR" (Save
  Garage) unless the add names a plate: garagedata.py's donor records hold "SGARAGE " as a template, and a plate is
  always written over it.

CHOOSING A SPOT
  A garage_0N has N spots (slotid_vehicle_0 .. N-1). A spot is taken when a vehicle row under that garage uses it, or
  a vehicle row outside the garages (an edition car) names the property and that spot. Without "spot" the first free
  spot of the properties the save owns (or gets in the same edit) is used: garages before story safehouses before
  edition garages, a garage_02 from spot 1 (where the game parks), the rest from spot 0. A safehouse's ambient
  parking (story cars parked by the game) and impound lots are never chosen without "experimental".

CHECKED BEFORE AND AFTER (refused with FeatureError, nothing written)
  garage_layout: the inventory isn't shaped as the game writes it (InventoryId, list columns and their order, equal
    column lengths, one property_storage / property_storage_impound / vehicle_storage_exclusive), or an owned property's
    rows don't match its known layout. inventory_damaged: a Guid used twice, Items not listing each row once, a parent
    index that dangles, a ParentGuids entry without a child (a long Items array is large, not damaged). item_limit:
    Items would pass money.ITEM_MAX as guns.py and items.py keep it (4,422), or, with a money.py that has no ITEM_MAX,
    4,095 less the 300 kept free. vehicle_limit: more than 40 vehicles (the phone lists 40). no_free_spot, spot_taken, bad_spot,
    not_owned: the spot asked for. experimental_only: a story safehouse, story property, impound lot, unavailable
    garage or ambient spot without "experimental": true. unknown_model, unknown_property, no_edition_car, no_donor,
    bad_request. model_not_garageable: a per-car add of a non-edition "garage_unseen" model (aircraft, boat, train,
    military, emergency, industrial, off-road -- the game gives no story-mode way to own one, so it can't build the
    car's component subtree and the car spawns with no tyres and unregistered) without "experimental": true; the curated
    SPECIAL_VEHICLES keep their own opt-in path. not_supported_yet: upgrades (engine, transmission, turbo, nitrous ...) and trunk sizes other than the
    model's own. Plates (PLATES above): plate_characters, a character other than A-Z, 0-9 and the spaces between the
    halves (lower case too); plate_too_long, more than 3 characters on a side of the emblem (or more than 6 without a
    space); bad_plate, any other plate that doesn't fit the layout: not a string, nothing left of the emblem, a space at
    the start or the end, a third group, or the game's placeholder "BOB  RU".
    read_only: a plate edit of a car whose plate the save doesn't hold as above. stale_item: a plate edit whose car or
    old plate isn't in this save. guid_overflow: no room for new GUIDs under the save's own prefix. autosave_too_big:
    with "autosave": true, the result would pass savedit.AUTOSAVE_MAX (2,080,000 bytes), the limit app.py holds every
    Autosave edit to by its slot. verify_failed: the result isn't the old save plus exactly the planned rows and values,
    or, for a removal, the old save less exactly the removed car's rows and record. record_shared: a car named for
    removal whose record another vehicle row uses too (the simple case add makes is one car, one record).
    remove_unsupported: a car whose parts reach outside the main and vehicle lists (a part in the weapon, wardrobe or
    character list), which no game-written save has -- removed rather than risk touching those, nothing is written.
    bad_spot (replace): the named car isn't standing in a garage spot, so there is no freed spot to fill.

NOT SUPPORTED YET (not_supported_yet)
  Engine stages and other upgrades: turbo, transmission and nitrous have the same item id and record word across every
  vehicle class in the game-written saves and garagedata.DONORS (see UPGRADES below), so parked cars can take those three
  as experimental. Engine hashes differ between car models and bikes (and lower stages / brakes / suspension / KERS aren't
  mapped yet), so those stay not_supported_yet until one-purchase-at-a-time PS5 saves map them. Trunk sizes: each model's
  is fixed (2, 4 or 6) and the game sells no other, so only the size every game-written row of the model has is written.

RISK: experimental. On a PS5 after title update 930.087.001 (30 Nov 2026) a car added with a donor record (a Rhino
Tank) was there and the game delivered it when asked. On a second PS5 test the same day a parked car's changed plate
showed in the game ("AB CDE" on a Chavos XS, a short left half), but the plate written for an added car did not: called
with the phone, the added Banshee came with a plate of the game's own, not "HGM  TST".

WHY AN ADDED CAR'S PLATE DOESN'T SHOW YET, AND WHY THE SAVE ALONE CAN'T FIX IT. A plate lives in exactly one place: the
tag-7 TLV of the car's record (Vehicles section 7e56d644). The owner's saves and the two third-party saves were read in
full and no plate text appears anywhere else -- not in the vehicle row (its 19 columns are all ints), not in
ScriptVehicleTracking (39f9d084, which keys only the active/last-driven personal car by SerialNumber and holds its
trunk, impound state and repair cost -- never a plate, never a garage car), not in a personalisation or CRC block. So
the Garage already writes the plate into the one structure that holds it, and there is nothing else to write it into.
The parked-car edit works because the game had itself spawned that car and owns its record; an added car's record is a
donor the game has never materialised, and on the first phone summon the game gives the car a fresh plate of its own,
overwriting the donor's tag-7. That is a runtime behaviour of the game, not a gap in the save, so the plate stays "not
working yet". The working path is the tested one: add the car, call it out and park it in a garage so the game writes
its own record and plate, then change that plate with the parked-car plate edit (PS5-confirmed). Still to test: whether
the game spawns a car without a record (it makes one for an undelivered edition car), keeps a donor record after it
saves, shows a given garage on the map, and what a story safehouse out of order does.
"""
import copy
import json
import re
import struct
import zlib
from collections import Counter

import featurelib as fl
import garagedata as gd
import garagestock as gs
import money
import savedit

FEATURE = 'garage'
J = money.joaat
M32, M64 = 0xffffffff, (1 << 64) - 1
SEC_INV, SEC_VEH, SEC_TRACK, SEC_LEDGER = money.SEC_INV, 0x7e56d644, 0x39f9d084, money.SEC_LEDGER
SCRIPT = '$0x24d043f2'                                   # the script save blocks' wrapper (ledger, vehicle tracking)
K_INVS, K_INV_ID = '$0x789bdd41', '$0x3e226822'
LUCIA = 0xc0000002
LISTS = (money.K_MAIN,) + money.K_SUBLISTS               # list numbers 1 to 5: main, vehicles, weapons, wardrobe, character
K_VEH = money.K_SUBLISTS[0]
G, P, I, S, Q, F = money.K_GUID, money.K_PARENT, money.K_ITEM, money.K_SLOT, money.K_QTY, money.K_FLAG
MAIN_COLUMNS = (G, P, I, S, Q, F)
(V_IMPOUND, V_PARK, V_SERIAL, V_B3, V_A5, V_KEY, V_BITS, V_OWNER, V_PROP, V_REPAIR, V_PRESET, V_X95, V_RADIO) = (
    '$0x3ac987de', '$0xc63eb2eb', '$0x851442d9', '$0xb3d46c50', '$0xa5a2cfed', '$0xd65b1f97', '$0x28ce0fff', '$0xfb1eff6a',
    '$0xb4ca9f4d', '$0xa0481ea1', '$0xcba9e511', '$0x953769aa', '$0x6a775761')
VEH_COLUMNS = MAIN_COLUMNS + (V_IMPOUND, V_PARK, V_SERIAL, V_B3, V_A5, V_KEY, V_BITS, V_OWNER, V_PROP, V_REPAIR, V_PRESET,
                              V_X95, V_RADIO)
BOOL_COLUMNS = {F, V_X95}
# columns the game writes as signed 32-bit values (every save checked); ItemIds and SlotIds are written unsigned
SIGNED = {V_IMPOUND, V_PARK, V_SERIAL, V_KEY, V_OWNER, V_PROP, V_PRESET, V_RADIO}
K_RECORDS, K_REC_ID, K_REC_VER, K_REC_CRC, K_REC_BYTES = '$0x74b31be3', '$0x1b60404d', '$0x68c27e33', '$0x5405a4f4', '$0x08ccb621'
K_UNLOCK_IDS, K_UNLOCK_STATES = fl.key('UnlockItemHashArray'), fl.key('UnlockItemPackedDataArray')
K_LEDGER_LISTS = ('$0x92a8e532', money.LEDGER_CHECKING, money.LEDGER_SAVINGS)
REAL_ESTATE, REAL_ESTATE_X706 = 0xbde010d8, 6980245290434382473   # the label's fixed value in every save (42 labels checked)
LEDGER_CAP = 100

PROPERTY_STORAGE, IMPOUND_STORAGE, EXCLUSIVE = J('property_storage'), J('property_storage_impound'), J('vehicle_storage_exclusive')
S_PROPERTY, S_AMBIENT, S_GARAGE = J('slotid_property'), J('slotid_garage_container_ambient'), J('slotid_garage')
S_TRUNK, S_REGISTRATION = J('slotid_trunk'), J('slotid_registration')
GARAGES = {J('garage_01'): 1, J('garage_02'): 2, J('garage_03'): 3}             # garage_0N has N spots
SPOT = [J('slotid_vehicle_%d' % k) for k in range(3)]
SPOT_INDEX = {h: k for k, h in enumerate(SPOT)}
SPOT_ORDER = {(1, False): (0,), (2, False): (1, 0), (3, False): (0, 1, 2), (1, True): (0,), (2, True): (0, 1), (3, True): (0, 1, 2)}
TRUNK_ITEM = {n: J('vehicle_trunk_storage_%d' % n) for n in (2, 4, 6)}
PARKED_BITS = 32                                         # VehicleBitSets of a parked car with a record (33 of 60 game rows)
REGISTERED_BITS = 48                                     # VehicleBitSets (32 | 16) of a newly added parked car with a record
REGISTRATION_ITEM = 0x1b0f3a0e                           # item held in slotid_registration (eq=True) on owned road vehicles
WEAR_ROWS = (                                            # base wear items held under four-wheeled owned road vehicles (eq=False)
    ('bodywork', 0x7521f812),
    ('engine', 0xf976a238),
    ('interior', 0xd43ad209),
    ('wheels', 0x9b13bceb),
    ('tires', 0x7e417c7c),
)
NO_REG_CLASSES = frozenset({'Aircraft', 'Watercraft', 'Trains', 'Trailers'})
WEAR_CLASSES = frozenset({'Coupes', 'Muscle Cars', 'Pickups', 'SUVs', 'Sedans', 'Sports', 'Supercars', 'Vans', 'Off-Road Vehicles'})
OMITTED_PARTS = frozenset({0x41c9fac3, 0xbcd8a25f})      # non-spawnable marker hashes excluded from built stock records
DEFAULT_FOOTER = 2                                       # fallback terminator footer when a save has no existing vehicle record
MAX_VEHICLES = 40
# The Items budget, as guns.py and items.py keep it: up to money.ITEM_MAX (the most the game is known to have written for
# one character) where money.py has it, else money.py's ITEM_LIMIT less the ITEM_RESERVE always left free. Past
# ITEM_LIMIT an inventory is over the usual size, not damaged.
ITEM_LIMIT, ITEM_RESERVE = money.ITEM_LIMIT, money.ITEM_RESERVE
ITEM_MAX = getattr(money, 'ITEM_MAX', None)
ITEM_BUDGET = ITEM_MAX if isinstance(ITEM_MAX, int) else ITEM_LIMIT - ITEM_RESERVE
GUID_GAP = 1000                                          # new GUIDs start this far above the save's highest
EXPERIMENTAL_KINDS = ('safehouse', 'story', 'impound', 'unavailable')
# Experimental: special vehicles the game gives no story-mode way to own (military, emergency, service), offered as an
# opt-in set of their own and added like any other car (its own ItemId and a donor record). Only models that a save
# holds a record for are listed, so the game can be asked to deliver one as it delivered the Rhino Tank (the one
# PS5-tested case, issue #45); the Pumper and the '99 Stockade take the same record route but no PS5 has shown them yet.
# Kept out of the normal car list (the UI shows them in a section of their own). read() drops any that lose their donor.
SPECIAL_VEHICLES = (0x2ea68690, 0x65bca221, 0x6827cf72)   # rhino (Rhino Tank), firetruk2 (Pumper), stockade ('99 Stockade)
SPECIAL_PS5_TESTED = frozenset({0x2ea68690})              # only the Rhino Tank has been delivered on a PS5
UPGRADE_KEYS = {'upgrades', 'upgrade', 'engine', 'transmission', 'turbo', 'nitrous', 'boost', 'brakes', 'suspension',
                'armour', 'armor', 'stage', 'mods', 'kers'}
UPGRADE_KEYS_TOP = UPGRADE_KEYS - {'upgrades'}
# Upgrades whose inventory item and record word are identical across every vehicle class (cars, SUVs, pickups, coupes,
# sports, supercars, bikes) in the game-written saves and garagedata.DONORS. Not tested on a PS5 yet.
UPGRADES = {
    'turbo': {'label': 'Turbo', 'slot': 'induction', 'item': 0xd543d54b, 'word': 0x03b0dbd7},
    'transmission': {'label': 'Transmission', 'slot': 'transmission', 'item': 0xd82793df, 'word': 0x20d4dd0a},
    'nitrous': {'label': 'Nitrous', 'slot': 'boost', 'item': J('vehiclemod_nitrous_boost_basic'),
                'word': J('nitrous_boost_basic')},
}
UPGRADE_ORDER = ('turbo', 'transmission', 'nitrous')
_HEX = re.compile(r'(?:0x)?([0-9a-fA-F]{8})')
_SPOT = re.compile(r'(?:0x)?([0-9a-fA-F]{8})(?::(ambient))?(?::([0-9]))?')

MODELS = {m[1]: dict(zip(('name', 'hash', 'item', 'label', 'class', 'gameClass', 'tag', 'seen', 'trunk', 'edition', 'reason'), m))
          for m in gd.MODELS}
EDITIONS = {J(name): dict(e, model=name) for name, e in gd.EDITION_CARS.items()}
PROPERTIES = {p[0]: dict(zip(('id', 'kind', 'name', 'label', 'storage', 'containers', 'layout', 'section', 'state', 'counted',
                              'sold', 'storyGiven'), p)) for p in gd.PROPERTIES}
UPGRADES_NOTE = ('Turbo, transmission and nitrous work on parked garage cars — confirmed on a PS5. Engine stages and '
                 'other upgrades vary by vehicle or aren\'t mapped yet.')
# a record's plate: its tag-7 TLV, 8 bytes laid out as the game lays its plates out (PLATES in the module notes): a half
# of up to PLATE_HALF characters, the PLATE_GAP positions the state emblem covers, the other half; a half shorter than 3
# padded with spaces at its end. The characters the game's plates use; its placeholder plate, which it ends with a NUL
# or a space; and the plate a car the Garage adds gets unless the add names one (Save Garage's)
PLATE_TAG, PLATE_LEN, PLATE_HALF = 7, 8, 3
PLATE_GAP = PLATE_LEN - 2 * PLATE_HALF
PLATE_CHARS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'
PLACEHOLDER = b'BOB  RU'
DONOR_PLATE = 'SAV  GAR'
_PLATE_BYTES = re.compile(rb'[A-Z0-9 ]{8}')
_PLATE_TEXT = re.compile(r'([A-Z0-9]+)(?: +([A-Z0-9]+))?')    # a group, then maybe spaces and a second one


def autosave_max():
    """The most bytes an edited Autosave (memory.dat) may have: GarlicSaves may re-pack the Autosave uncompressed into
    its 2 MiB slot (research_scratch/megasave/notes/inventory.md 9.4). savedit.AUTOSAVE_MAX, the figure app.py checks
    every Autosave edit against (autosave_too_big), where savedit.py has it; else 2,080,000, the same figure."""
    for mod in (savedit, money):
        v = getattr(mod, 'AUTOSAVE_MAX', None)
        if isinstance(v, int) and not isinstance(v, bool):
            return v
    return 2080000


AUTOSAVE_MAX = autosave_max()


def _s32(v):
    v &= M32
    return v - (1 << 32) if v & 0x80000000 else v


def _s64(v):
    v &= M64
    return v - (1 << 64) if v & (1 << 63) else v


def _tok(v):
    return b'true' if v is True else b'false' if v is False else b'%d' % v


def _column(x, bools):
    if bools:
        if not isinstance(x, list) or not all(isinstance(v, bool) for v in x):
            raise fl.FeatureError('garage_layout')
        return x
    if not isinstance(x, dict) or set(x) - {'$content', '$data'} or not isinstance(x.get('$data', []), list):
        raise fl.FeatureError('garage_layout')
    vals = x.get('$data', [])
    if not all(isinstance(v, int) and not isinstance(v, bool) for v in vals):
        raise fl.FeatureError('garage_layout')
    return vals


def model_label(mh):
    m = MODELS.get(mh)
    return (m['label'] or m['name'] or fl.hexid(mh)) if m else fl.hexid(mh)


def property_label(pid):
    p = PROPERTIES.get(pid)
    if p and p['label']:
        return p['label']
    try:
        import itemnames
        lab = itemnames.ITEM_LABELS.get(pid)
        if lab:
            return lab
    except Exception:
        pass
    if p and p['name']:
        return p['name']
    return ('Garage ' if p and p['kind'] in ('garage', 'unavailable') else 'Property ') + fl.hexid(pid)


# ---------------------------------------------------------------- reading and checking the save
def _rows(inv):
    """Every row of the five lists of one inventory, after checking their columns (types and equal lengths)."""
    rows = []
    for li, L in enumerate(LISTS, 1):
        obj = inv.get(L)
        if not isinstance(obj, dict) or any(k not in obj for k in MAIN_COLUMNS):
            raise fl.FeatureError('garage_layout')
        cols = {}
        for k, x in obj.items():
            if k in MAIN_COLUMNS or li in (1, 2):
                cols[k] = _column(x, k in BOOL_COLUMNS)
            elif isinstance(x, list):
                cols[k] = x
            elif isinstance(x, dict) and isinstance(x.get('$data', []), list):
                cols[k] = x.get('$data', [])
            else:
                raise fl.FeatureError('garage_layout')
        n = len(cols[G])
        if any(len(c) != n for c in cols.values()):
            raise fl.FeatureError('garage_layout')
        for i in range(n):
            r = {'list': li, 'pos': i, 'guid': cols[G][i], 'parent': cols[P][i], 'item': cols[I][i] & M32, 'slot': cols[S][i] & M32}
            if li == 2:
                r['cols'] = {k: cols[k][i] for k in VEH_COLUMNS}
            else:
                r['qty'], r['eq'] = cols[Q][i], cols[F][i]
            rows.append(r)
    return rows


def _view(t):
    """Everything the edit needs from Lucia's inventory, after checking it the way the game keeps it. Raises
    FeatureError (garage_layout, inventory_damaged)."""
    try:
        p = fl.payload(t, SEC_INV)
        invs = p[K_INVS]
    except (KeyError, ValueError, TypeError):
        raise fl.FeatureError('garage_layout')
    if not isinstance(invs, list) or not invs or not isinstance(invs[0], dict):
        raise fl.FeatureError('garage_layout')
    inv = invs[0]
    if any(k not in inv for k in (K_INV_ID,) + LISTS + (money.K_ITEMS, money.K_PARENTS)):
        raise fl.FeatureError('garage_layout')
    if not isinstance(inv[K_INV_ID], int) or inv[K_INV_ID] & M32 != LUCIA:
        raise fl.FeatureError('garage_layout')
    if tuple(inv[money.K_MAIN]) != MAIN_COLUMNS or tuple(inv[K_VEH]) != VEH_COLUMNS:
        raise fl.FeatureError('garage_layout')
    rows = _rows(inv)
    items = _column(inv[money.K_ITEMS], False)
    parents = _column(inv[money.K_PARENTS], False)
    if not items or not parents or not any(r['list'] == 1 for r in rows):
        raise fl.FeatureError('garage_layout')       # money.py's in-place appends need these arrays non-empty
    guids = [r['guid'] for r in rows]
    if len(set(guids)) != len(guids) or len(set(parents)) != len(parents):
        raise fl.FeatureError('inventory_damaged')
    if Counter(items) != Counter((r['pos'] << 4) | r['list'] for r in rows):    # a long Items array is large, not damaged
        raise fl.FeatureError('inventory_damaged')
    known = set(guids)
    used = Counter()
    for r in rows:
        if not 0 <= r['parent'] < len(parents) or parents[r['parent']] not in known:
            raise fl.FeatureError('inventory_damaged')
        used[r['parent']] += 1
        r['parent_guid'] = parents[r['parent']]
    if len(used) != len(parents):
        raise fl.FeatureError('inventory_damaged')    # a ParentGuids entry with nothing under it
    by_guid = {r['guid']: r for r in rows}
    kids = {}
    for r in rows:
        kids.setdefault(r['parent_guid'], []).append(r)

    def one(item):
        x = [r for r in rows if r['list'] == 1 and r['item'] == item]
        if len(x) != 1:
            raise fl.FeatureError('garage_layout')
        return x[0]
    storage, impound, exclusive = one(PROPERTY_STORAGE), one(IMPOUND_STORAGE), one(EXCLUSIVE)
    owned = {}
    for r in rows:
        if r['list'] != 1 or r['slot'] != S_PROPERTY or r['parent_guid'] not in (storage['guid'], impound['guid']):
            continue
        conts = []
        for c in sorted(kids.get(r['guid'], []), key=lambda x: x['guid']):
            gars = [g for g in kids.get(c['guid'], []) if g['list'] == 1]
            conts.append({'row': c, 'garage': gars[0] if len(gars) == 1 else None, 'n_garages': len(gars)})
        known_p = PROPERTIES.get(r['item'])
        shape_ok = known_p is not None and [(c['row']['item'], c['row']['slot'], c['garage']['item'] if c['garage'] else None)
                                            for c in conts] == [(a, b, g) for a, b, _, g, _ in known_p['containers']] \
            and all(c['n_garages'] == (1 if k[3] is not None else 0) for c, k in zip(conts, known_p['containers']))
        owned[r['item']] = {'row': r, 'containers': conts, 'shape_ok': shape_ok}
    vehicles = [r for r in rows if r['list'] == 2]
    return {'inv': inv, 'invs': invs, 'payload': p, 'rows': rows, 'items': items, 'parents': parents, 'by_guid': by_guid,
            'kids': kids, 'storage': storage, 'impound': impound, 'exclusive': exclusive, 'owned': owned, 'vehicles': vehicles,
            'own_hi': (storage['guid'] & M64) >> 32}


def _all_ints(x, out):
    if isinstance(x, bool):
        return
    if isinstance(x, int):
        out.add(x & M32)
    elif isinstance(x, dict):
        for v in x.values():
            _all_ints(v, out)
    elif isinstance(x, list):
        for v in x:
            _all_ints(v, out)


def _context(s, v):
    """What else the edit reads: every GUID, serial and record id in use, the vehicle records, the unlock states of the
    properties, the stats and the ledger."""
    used_guids = set()
    serials, keys = set(), set()
    for inv in v['invs']:
        if not isinstance(inv, dict):
            continue
        for L in LISTS:
            obj = inv.get(L) or {}
            used_guids |= {x & M64 for x in (obj.get(G) or {}).get('$data', []) if isinstance(x, int)}
            if L == K_VEH:
                serials |= {x & M32 for x in (obj.get(V_SERIAL) or {}).get('$data', []) if isinstance(x, int)}
                keys |= {x & M32 for x in (obj.get(V_KEY) or {}).get('$data', []) if isinstance(x, int)}
        used_guids |= {x & M64 for x in (inv.get(money.K_PARENTS) or {}).get('$data', []) if isinstance(x, int)}
    try:
        recs = fl.payload(s.text(SEC_VEH), SEC_VEH)[K_RECORDS]
        if not isinstance(recs, list):
            raise ValueError
        rec_ids = {r[K_REC_ID] & M32 for r in recs}
    except (KeyError, ValueError, TypeError, money.SaveError):
        raise fl.FeatureError('garage_layout')
    tracked = set()
    try:
        _all_ints(json.loads(s.text(SEC_TRACK)), tracked)
    except money.SaveError:
        pass
    unlock = {}
    for n, (e, t) in enumerate(zip(s.ents, s.secs)):
        if K_UNLOCK_IDS.encode() not in t:
            continue
        try:
            pl = json.loads(t)[fl.CODE][fl.key(e[0])]
            ids = [x & M32 for x in pl[K_UNLOCK_IDS].get('$data', [])]
            st = pl[K_UNLOCK_STATES].get('$data', [])
        except (KeyError, ValueError, TypeError, AttributeError):
            continue
        if len(ids) != len(st):
            continue
        for i, x in enumerate(ids):
            if x in PROPERTIES:
                unlock.setdefault(x, []).append((n, e[0], i, st[i]))
    return {'guids': used_guids, 'serials': serials, 'keys': keys, 'records': rec_ids, 'tracked': tracked, 'unlock': unlock}


def _spot_id(pid, ambient, k):
    return '%s:%s%d' % (fl.hexid(pid), 'ambient:' if ambient else '', k)


def _garages(v, planned=()):
    """Every garage the save owns (or will own after the planned gives): [{pid, kind, ambient, capacity, row: the
    garage_0N row, or None for a planned one, item}], in the save's order, planned ones last. Impound lots and properties
    whose rows don't match their layout are left out."""
    out = []
    for pid, o in v['owned'].items():
        p = PROPERTIES.get(pid)
        if p is None or not o['shape_ok'] or p['kind'] == 'impound':
            continue
        for c in o['containers']:
            g = c['garage']
            if g is None or g['item'] not in GARAGES:
                continue
            out.append({'pid': pid, 'kind': p['kind'], 'ambient': c['row']['slot'] == S_AMBIENT, 'capacity': GARAGES[g['item']],
                        'row': g, 'item': g['item']})
    for pid in planned:
        p = PROPERTIES[pid]
        if p['kind'] == 'impound':
            continue
        for cont, cslot, coff, gitem, goff in p['containers']:
            if gitem in GARAGES:
                out.append({'pid': pid, 'kind': p['kind'], 'ambient': cslot == S_AMBIENT, 'capacity': GARAGES[gitem],
                            'row': None, 'item': gitem, 'goff': goff})
    return out


def _taken(v):
    """{(property, ambient, spot)} taken now: a vehicle under that garage on that spot, or a vehicle outside the garages
    (an edition car) naming the property and spot, which counts for each garage of the property."""
    taken = set()
    for r in v['vehicles']:
        par = v['by_guid'].get(r['parent_guid'])
        c = r['cols']
        if par is not None and par['slot'] == S_GARAGE:
            cont = v['by_guid'].get(par['parent_guid'])
            prop = v['by_guid'].get(cont['parent_guid']) if cont else None
            if prop is not None and r['slot'] in SPOT_INDEX:
                taken.add((prop['item'], cont['slot'] == S_AMBIENT, SPOT_INDEX[r['slot']]))
        elif c[V_PROP] and (c[V_PARK] & M32) in SPOT_INDEX:
            k = SPOT_INDEX[c[V_PARK] & M32]
            taken.add((c[V_PROP] & M32, False, k))
            taken.add((c[V_PROP] & M32, True, k))
    return taken


# ---------------------------------------------------------------- plates
def record_tlvs(raw):
    """[(tag, offset of its data, length, flag)] of a vehicle record in the layout every game-written record has (839 of
    839): u32 length = the record's size, then 0, 10 and 1; the u16 word count at 38 and the words from 42; then TLVs
    {u32 tag 1-9, u32 length, u32 flag, data} up to the end marker {0xffffffff, u32, u32 0}, which ends the record
    exactly. None for anything else."""
    if len(raw) < 54 or struct.unpack_from('<IIII', raw) != (len(raw), 0, 10, 1):
        return None
    pos = 42 + 4 * struct.unpack_from('<H', raw, 38)[0]
    out = []
    while pos + 12 <= len(raw):
        tag, n, flag = struct.unpack_from('<III', raw, pos)
        if tag == M32:
            return out if pos + 12 == len(raw) and flag == 0 else None
        if not 1 <= tag <= 9 or pos + 12 + n > len(raw) - 12:
            return None
        out.append((tag, pos + 12, n, flag))
        pos += 12 + n
    return None


def record_plate(raw):
    """(form, offset, the 8 bytes) of a record's plate: form 'garage' when the plate TLV is the record's only TLV (the form
    the game writes for a parked car), 'street' when there are others (tags 2-9); None when the record isn't in the known
    layout or hasn't exactly one 8-byte plate TLV with flag 0."""
    tlvs = record_tlvs(raw)
    if tlvs is None:
        return None
    plate = [x for x in tlvs if x[0] == PLATE_TAG]
    if len(plate) != 1 or plate[0][2] != PLATE_LEN or plate[0][3] != 0:
        return None
    off = plate[0][1]
    return ('garage' if len(tlvs) == 1 else 'street'), off, raw[off:off + PLATE_LEN]


def record_words(raw):
    """The u32 mod words in the record's tag-1 TLV (at offset 26: tag 1, len 4*wc+4, flag 0, u32 wc, words), or None."""
    if record_tlvs(raw) is None:
        return None
    tag, n, flag, wc = struct.unpack_from('<IIII', raw, 26)
    if tag != 1 or flag != 0 or n != 4 * wc + 4 or 42 + 4 * wc > len(raw) - 12:
        return None
    return struct.unpack_from('<%dI' % wc, raw, 42)


def record_add_words(raw, add_words):
    """Append missing u32 words to a record's tag-1 word list and update total length, TLV-1 length, word count and CRC."""
    words = record_words(raw)
    plate0 = record_plate(raw)
    if words is None or plate0 is None:
        raise fl.FeatureError('verify_failed')
    have = set(words)
    extra = [w & M32 for w in add_words if (w & M32) not in have]
    if not extra:
        return raw, zlib.crc32(raw) & M32
    wc = len(words)
    wc2 = wc + len(extra)
    if wc2 > 0xffff:
        raise fl.FeatureError('verify_failed')
    cut = 42 + 4 * wc
    out = bytearray(raw[:cut]) + struct.pack('<%dI' % len(extra), *extra) + raw[cut:]
    struct.pack_into('<I', out, 0, len(out))
    struct.pack_into('<I', out, 30, 4 * wc2 + 4)
    struct.pack_into('<I', out, 38, wc2)
    res = bytes(out)
    p2, w2 = record_plate(res), record_words(res)
    if p2 is None or w2 != words + tuple(extra) or (p2[0], p2[2]) != (plate0[0], plate0[2]) or p2[1] != plate0[1] + 4 * len(extra):
        raise fl.FeatureError('verify_failed')
    return res, zlib.crc32(res) & M32


def plate_text(b8):
    """A plate's 8 bytes as the game shows them (the padding off), or None for the placeholder and for bytes no plate has."""
    if b8.rstrip(b' \0') == PLACEHOLDER or not _PLATE_BYTES.fullmatch(b8):
        return None
    return b8.decode('ascii').rstrip(' ') or None


def plate_halves(text):
    """(left, right): the halves of a plate the player wrote, either side of the state emblem. The halves are separated
    by spaces ("NZT EST", or "NZT  EST" and "AB   CDE" as read() shows a plate), or, without a space, the first 3 of up
    to 6 characters go left of the emblem and the rest right of it ("NZTEST"). Refused: plate_characters (anything but
    A-Z, 0-9 and the spaces between the halves), plate_too_long (more than 3 characters on a side), bad_plate (not a
    string, nothing left of the emblem, a space at the start or the end, a third group)."""
    if not isinstance(text, str):
        raise fl.FeatureError('bad_plate')
    if any(c not in PLATE_CHARS and c != ' ' for c in text):
        raise fl.FeatureError('plate_characters')
    m = _PLATE_TEXT.fullmatch(text)
    if not m:
        raise fl.FeatureError('bad_plate')            # empty, a space at the start or the end, or a third group
    left, right = m.group(1), m.group(2)
    if right is None:                                 # no space: fill the RIGHT half (GTA VI drops a plate whose
        if len(left) > 2 * PLATE_HALF:                # last position is blank, reverting to the car's registered plate),
            raise fl.FeatureError('plate_too_long')   # so the last up-to-3 characters go right of the emblem, not left
        s = left
        left, right = s[:-PLATE_HALF], s[-PLATE_HALF:]
    if len(left) > PLATE_HALF or len(right) > PLATE_HALF:
        raise fl.FeatureError('plate_too_long')
    if len(right) < PLATE_HALF or not left:           # the right half must be a full 3 (last byte non-blank) or the game
        raise fl.FeatureError('plate_right_short')     # reads it as "no plate" and keeps the registered one
    return left, right


def plate_layout(left, right):
    """The 8 bytes of two halves as the game lays them out: each from its first position, padded with spaces at its end,
    the two positions under the emblem blank ("AB", "CDE" -> "AB   CDE")."""
    return (left.ljust(PLATE_HALF) + ' ' * PLATE_GAP + right.ljust(PLATE_HALF)).encode('ascii')


def plate_bytes(text):
    """The 8 bytes of a plate the player wrote, in the game's layout (plate_halves; bad_plate for the placeholder)."""
    b8 = plate_layout(*plate_halves(text))
    if b8.rstrip(b' \0') == PLACEHOLDER:
        raise fl.FeatureError('bad_plate')
    return b8


DONOR_BYTES = plate_bytes(DONOR_PLATE)


def _record_raw(rec):
    """A record's bytes when it is {id, version 1, crc, bytes} as the game writes it, with a right CRC-32; else None."""
    if not isinstance(rec, dict) or set(rec) != {K_REC_ID, K_REC_VER, K_REC_CRC, K_REC_BYTES} or rec[K_REC_VER] != 1:
        return None
    if not all(isinstance(rec[k], int) and not isinstance(rec[k], bool) for k in (K_REC_ID, K_REC_CRC)):
        return None
    x = rec[K_REC_BYTES]
    if not isinstance(x, dict) or x.get('$content') != 'char_array' or not isinstance(x.get('$data'), list) or \
            not all(isinstance(c, int) and not isinstance(c, bool) and 0 <= c <= 255 for c in x['$data']):
        return None
    raw = bytes(x['$data'])
    return raw if zlib.crc32(raw) & M32 == rec[K_REC_CRC] & M32 else None


def _plates(v, recs):
    """{row GUID: {key, index, plate, why, offset, old}} for every vehicle of inventory 0: the plate the save holds for
    a car parked in a garage spot (plate: its text, or None), and why it can't be changed (why: None when it can). why:
    no_record (SaveKey 0), not_parked (a personal, edition or impounded car, or a story car in a safehouse's parking),
    shared (its SaveKey is on another row too, or on no record or two), layout (the record isn't as the game writes one,
    or is another model's), street_record (the record holds more than the plate: the save swaps such a plate for the
    placeholder from one save to the next) or no_plate (the record holds the placeholder)."""
    by_id = {}
    for i, rec in enumerate(recs):
        if isinstance(rec, dict) and isinstance(rec.get(K_REC_ID), int):
            by_id.setdefault(rec[K_REC_ID] & M32, []).append(i)
    refs = Counter()
    for inv in v['invs']:
        obj = (inv.get(K_VEH) or {}) if isinstance(inv, dict) else {}
        refs.update(x & M32 for x in (obj.get(V_KEY) or {}).get('$data', []) if isinstance(x, int) and x & M32)
    out = {}
    for r in v['vehicles']:
        key = r['cols'][V_KEY] & M32
        car = {'key': fl.hexid(key) if key else None, 'index': None, 'plate': None, 'why': None, 'offset': None, 'old': None, 'reverts': False}
        out[r['guid']] = car
        par = v['by_guid'].get(r['parent_guid'])
        cont = v['by_guid'].get(par['parent_guid']) if par is not None and par['slot'] == S_GARAGE else None
        prop = v['by_guid'].get(cont['parent_guid']) if cont is not None else None
        if not key:
            car['why'] = 'no_record'
            continue
        if prop is None or cont['slot'] == S_AMBIENT or r['slot'] not in SPOT_INDEX or \
                PROPERTIES.get(prop['item'], {}).get('kind') == 'impound':
            car['why'] = 'not_parked'
            continue
        if refs[key] != 1 or len(by_id.get(key, [])) != 1:
            car['why'] = 'shared'
            continue
        car['index'] = i = by_id[key][0]
        raw = _record_raw(recs[i])
        m = next((m for m in MODELS.values() if m['item'] == r['item']), None)
        p = record_plate(raw) if raw is not None else None
        if p is None or m is None or not m['name'] or struct.unpack_from('<I', raw, 16)[0] != J(m['name'] + '_base_spec'):
            car['why'] = 'layout'
            continue
        form, car['offset'], car['old'] = p
        car['plate'] = plate_text(car['old'])
        car['why'] = 'street_record' if form != 'garage' else 'no_plate' if car['plate'] is None else None
        # a plate the editor can change but whose last position is blank: the game reads that as "no plate" and keeps the
        # car's registered plate (plate_halves refuses to write one now, but an older version or another editor could)
        car['reverts'] = car['why'] is None and car['old'][PLATE_LEN - 1:PLATE_LEN] in (b' ', b'\x00')
    return out


def _write_plates(t, recs, plan):
    """The Vehicles section with each planned record's 8 plate bytes and its CRC-32 changed in place: the other values,
    records and bytes as they were. A CRC the save writes signed stays signed (every game-written one is unsigned)."""
    a, _ = fl.walk(t, fl.CODE, fl.key(SEC_VEH), K_RECORDS)
    els = fl.elements(t, a)
    if len(els) != len(recs):
        raise fl.FeatureError('verify_failed')
    edits = []
    for p in plan:
        ea, _ = els[p['index']]
        mem = {k: (s, e) for k, s, e in fl.members(t, ea)}
        old = recs[p['index']]
        raw = bytearray(old[K_REC_BYTES]['$data'])
        if bytes(raw[p['offset']:p['offset'] + PLATE_LEN]) != p['old']:
            raise fl.FeatureError('verify_failed')
        raw[p['offset']:p['offset'] + PLATE_LEN] = p['new']
        crc = zlib.crc32(bytes(raw)) & M32
        span, toks = fl.typed_values(t, mem[K_REC_BYTES][0])
        if span is None or [int(x) for x in toks] != list(old[K_REC_BYTES]['$data']):
            raise fl.FeatureError('verify_failed')
        toks = list(toks)
        for k in range(PLATE_LEN):
            toks[p['offset'] + k] = b'%d' % raw[p['offset'] + k]
        edits.append((span, b','.join(toks)))
        cs, ce = mem[K_REC_CRC]
        if int(t[cs:ce]) != old[K_REC_CRC]:
            raise fl.FeatureError('verify_failed')
        edits.append(((cs, ce), b'%d' % (_s32(crc) if old[K_REC_CRC] < 0 else crc)))
        p['crc'] = crc
        p['raw'] = bytes(raw)
    for (s, e), new in sorted(edits, key=lambda x: -x[0][0]):        # from the end, so the earlier spans stay valid
        t = t[:s] + new + t[e:]
    return t


def _upgrades(v, recs, cars):
    """Per-vehicle upgrade state for parked cars with a garage-form record and valid tag-1 word stream."""
    kids_by = {}
    for r in v['rows']:
        kids_by.setdefault(r['parent_guid'], []).append(r)
    by_item = {m['item']: m for m in MODELS.values()}
    out = {}
    for r in v['vehicles']:
        car = cars.get(r['guid']) or {'key': None, 'index': None, 'why': 'layout'}
        why = None if car['why'] in (None, 'no_plate') else car['why']
        m = by_item.get(r['item'])
        entry = {'key': car['key'], 'index': car['index'], 'model': m['name'] if m else None,
                 'why': why, 'installed': [], 'canAdd': [], 'blocked': [], 'slots': {}}
        out[r['guid']] = entry
        if why is not None:
            continue
        raw = _record_raw(recs[car['index']])
        words = record_words(raw) if raw is not None else None
        if words is None or m is None or not m['name']:
            entry['why'] = 'layout'
            continue
        wset = set(words)
        kids = kids_by.get(r['guid'], ())
        for uid in UPGRADE_ORDER:
            u = UPGRADES[uid]
            slot_h = J('slotid_vmod_%s_base_%s' % (m['name'], u['slot']))
            items = [c['item'] for c in kids if c['slot'] == slot_h]
            has_item = u['item'] in items
            other = any(it != u['item'] for it in items)
            has_word = u['word'] in wset
            entry['slots'][uid] = (slot_h, has_item, has_word)
            if other:
                entry['blocked'].append(uid)
            elif has_word:
                entry['installed'].append(uid)
            else:
                entry['canAdd'].append(uid)
    return out


def _write_record_edits(t, recs, plates, upgrades):
    """Apply plate changes and/or upgrade word appends in place to existing records in the Vehicles section."""
    a, _ = fl.walk(t, fl.CODE, fl.key(SEC_VEH), K_RECORDS)
    els = fl.elements(t, a)
    if len(els) != len(recs):
        raise fl.FeatureError('verify_failed')
    by_idx = {}
    for p in plates:
        by_idx.setdefault(p['index'], {})['plate'] = p
    for u in upgrades:
        if u['words']:
            by_idx.setdefault(u['index'], {})['upgrade'] = u
    edits, results = [], {}
    for idx, todo in by_idx.items():
        ea, _ = els[idx]
        mem = {k: (s, e) for k, s, e in fl.members(t, ea)}
        old = recs[idx]
        raw = bytearray(old[K_REC_BYTES]['$data'])
        p = todo.get('plate')
        if p is not None:
            if bytes(raw[p['offset']:p['offset'] + PLATE_LEN]) != p['old']:
                raise fl.FeatureError('verify_failed')
            raw[p['offset']:p['offset'] + PLATE_LEN] = p['new']
        raw_bytes = bytes(raw)
        u = todo.get('upgrade')
        if u is not None:
            raw_bytes, crc = record_add_words(raw_bytes, u['words'])
        else:
            crc = zlib.crc32(raw_bytes) & M32
        span, toks = fl.typed_values(t, mem[K_REC_BYTES][0])
        if span is None or [int(x) for x in toks] != list(old[K_REC_BYTES]['$data']):
            raise fl.FeatureError('verify_failed')
        edits.append((span, b','.join(b'%d' % x for x in raw_bytes)))
        cs, ce = mem[K_REC_CRC]
        if int(t[cs:ce]) != old[K_REC_CRC]:
            raise fl.FeatureError('verify_failed')
        edits.append(((cs, ce), b'%d' % (_s32(crc) if old[K_REC_CRC] < 0 else crc)))
        results[idx] = (raw_bytes, crc)
        if p is not None:
            p['raw'], p['crc'] = raw_bytes, crc
        if u is not None:
            u['raw'], u['crc'] = raw_bytes, crc
    for (s, e), new in sorted(edits, key=lambda x: -x[0][0]):
        t = t[:s] + new + t[e:]
    return t, results


# ---------------------------------------------------------------- the request
def _hexid(x, code):
    if isinstance(x, int) and not isinstance(x, bool) and 0 <= x <= M32:
        return x
    m = _HEX.fullmatch(x) if isinstance(x, str) else None
    if not m:
        raise fl.FeatureError(code)
    return int(m.group(1), 16)


def _remove_ident(x):
    """How a 'remove'/'replace' names the car to take out: a record id (its SaveKey, 8 hex or an int), or a spot id a
    colon marks ("<property>:<spot>" or "<property>:ambient:<spot>", the id read() gives each spot, for a car that has
    no record). Returns ('key', record id) or ('spot', (property, ambient, index)); bad_request for anything else."""
    if isinstance(x, str) and ':' in x:
        m = _SPOT.fullmatch(x)
        if not m or m.group(3) is None:                 # a spot id names its index
            raise fl.FeatureError('bad_request')
        return 'spot', (int(m.group(1), 16), bool(m.group(2)), int(m.group(3)))
    key = _hexid(x, 'bad_request')
    if not key:                                         # SaveKey 0 is "no record": name such a car by its spot
        raise fl.FeatureError('bad_request')
    return 'key', key


def _target_id(kind, val):
    """A canonical string for a remove/replace target, so the same car named twice is one target."""
    return _spot_id(*val) if kind == 'spot' else fl.hexid(val)


def _choice(choice):
    if not isinstance(choice, dict):
        raise fl.FeatureError('bad_request')
    if set(choice) & UPGRADE_KEYS_TOP:
        raise fl.FeatureError('not_supported_yet')
    if set(choice) - {'add', 'properties', 'plates', 'upgrades', 'remove', 'replace', 'experimental', 'autosave'}:
        raise fl.FeatureError('bad_request')
    plates = choice.get('plates')
    plates = [] if plates is None else plates
    if not isinstance(plates, list):
        raise fl.FeatureError('bad_request')
    edits = []
    for x in plates:
        if not isinstance(x, dict) or set(x) != {'key', 'from', 'to'} or not isinstance(x['from'], str):
            raise fl.FeatureError('bad_request')
        key = _hexid(x['key'], 'bad_request')
        if not key or any(e['key'] == key for e in edits):
            raise fl.FeatureError('bad_request')
        new = plate_bytes(x['to'])
        edits.append({'key': key, 'from': x['from'], 'to': plate_text(new), 'new': new})   # to: the plate as read() will show it
    up_raw = choice.get('upgrades')
    up_raw = [] if up_raw is None else up_raw
    if not isinstance(up_raw, list):
        raise fl.FeatureError('bad_request')
    upgrades = []
    for x in up_raw:
        if not isinstance(x, dict) or set(x) != {'key', 'add'} or not isinstance(x['add'], list) or not x['add']:
            raise fl.FeatureError('bad_request')
        key = _hexid(x['key'], 'bad_request')
        if not key or any(u['key'] == key for u in upgrades):
            raise fl.FeatureError('bad_request')
        want = []
        for name in x['add']:
            if not isinstance(name, str):
                raise fl.FeatureError('bad_request')
            low = name.lower()
            if low in UPGRADES:
                if low not in want:
                    want.append(low)
            elif low in UPGRADE_KEYS:
                raise fl.FeatureError('not_supported_yet')
            else:
                raise fl.FeatureError('bad_request')
        upgrades.append({'key': key, 'add': want})
    exp = choice.get('experimental', False)
    autosave = choice.get('autosave')
    if not isinstance(exp, bool) or not (autosave is None or isinstance(autosave, bool)):
        raise fl.FeatureError('bad_request')
    adds = choice.get('add')
    props = choice.get('properties')
    adds = [] if adds is None else adds
    props = {} if props is None else props
    if not isinstance(adds, list) or not isinstance(props, dict) or set(props) - {'give', 'ledger'}:
        raise fl.FeatureError('bad_request')
    give = props.get('give')
    give = [] if give is None else give
    ledger = props.get('ledger', True)
    if not isinstance(give, list) or not isinstance(ledger, bool):
        raise fl.FeatureError('bad_request')
    gives = []
    for x in give:
        pid = _hexid(x, 'bad_request')
        if pid not in PROPERTIES:
            raise fl.FeatureError('unknown_property')
        if PROPERTIES[pid]['kind'] in EXPERIMENTAL_KINDS and not exp:
            raise fl.FeatureError('experimental_only')
        if pid not in gives:
            gives.append(pid)
    out = []
    for a in adds:
        if not isinstance(a, dict):
            raise fl.FeatureError('bad_request')
        if set(a) & UPGRADE_KEYS:
            raise fl.FeatureError('not_supported_yet')
        if 'model' not in a or set(a) - {'model', 'spot', 'record', 'edition', 'trunk', 'plate'}:
            raise fl.FeatureError('bad_request')
        mh = _hexid(a['model'], 'bad_request')
        if mh not in MODELS:
            raise fl.FeatureError('unknown_model')
        edition = a.get('edition', False)
        record = a.get('record', 'auto')
        spot = a.get('spot')
        trunk = a.get('trunk')
        plate = plate_bytes(a['plate']) if a.get('plate') is not None else None
        if not isinstance(edition, bool) or record not in ('auto', 'donor', 'none') or not (spot is None or isinstance(spot, str)):
            raise fl.FeatureError('bad_request')
        if trunk is not None and (isinstance(trunk, bool) or not isinstance(trunk, int)):
            raise fl.FeatureError('bad_request')
        if edition:
            if mh not in EDITIONS:
                raise fl.FeatureError('no_edition_car')
            if spot is not None:
                raise fl.FeatureError('bad_spot')     # an edition car takes spot 0 of its own garage, as the game parks it
            own = EDITIONS[mh]['trunk']
        else:
            own = MODELS[mh]['trunk'] or None
        if trunk is not None and trunk != own:
            raise fl.FeatureError('not_supported_yet')  # a trunk size the game never gave the model
        if not edition and MODELS[mh]['tag'] == 'garage_unseen' and mh not in SPECIAL_VEHICLES and not exp:
            raise fl.FeatureError('model_not_garageable')   # aircraft/boat/train/military/emergency/...: no story-mode way to
            # own one, so the game can't build its subtree -- it spawns incomplete (no tyres) and unregistered, and some crash
            # save-load. Allowed only with experimental: true (as fill_plan gates the same models behind unseen=True). The
            # curated SPECIAL_VEHICLES keep their own opt-in path (the Rhino was PS5-confirmed), as do edition cars.
        if spot is not None:
            m = _SPOT.fullmatch(spot)
            if not m:
                raise fl.FeatureError('bad_spot')
            spot = (int(m.group(1), 16), bool(m.group(2)), None if m.group(3) is None else int(m.group(3)))
            if spot[1] and not exp:
                raise fl.FeatureError('experimental_only')
        out.append({'model': mh, 'edition': edition, 'record': record, 'spot': spot, 'plate': plate})
    # remove: cars to take out of the save (a record id or a spot id each). replace: a car to take out and a model to
    # put in the freed spot (the add path fills it). A car named more than once, by remove or replace, is one target.
    remove_raw = choice.get('remove')
    remove_raw = [] if remove_raw is None else remove_raw
    replace_raw = choice.get('replace')
    replace_raw = [] if replace_raw is None else replace_raw
    if not isinstance(remove_raw, list) or not isinstance(replace_raw, list):
        raise fl.FeatureError('bad_request')
    remove, replace, tids = [], [], set()
    for x in remove_raw:
        kind, val = _remove_ident(x)
        tid = _target_id(kind, val)
        if tid in tids:
            continue
        tids.add(tid)
        remove.append({'tid': tid, 'kind': kind, 'val': val})
    for x in replace_raw:
        if not isinstance(x, dict) or 'key' not in x or 'model' not in x or set(x) - {'key', 'model', 'record', 'plate'}:
            raise fl.FeatureError('bad_request')
        kind, val = _remove_ident(x['key'])
        tid = _target_id(kind, val)
        if tid in tids:
            raise fl.FeatureError('bad_request')          # the same car removed and replaced, or replaced twice
        tids.add(tid)
        mh = _hexid(x['model'], 'bad_request')
        if mh not in MODELS:
            raise fl.FeatureError('unknown_model')
        rec = x.get('record', 'auto')
        if rec not in ('auto', 'donor', 'none'):
            raise fl.FeatureError('bad_request')
        plate = plate_bytes(x['plate']) if x.get('plate') is not None else None
        replace.append({'tid': tid, 'target': {'kind': kind, 'val': val}, 'model': mh, 'record': rec, 'plate': plate})
    return {'add': out, 'give': gives, 'ledger': ledger, 'experimental': exp, 'autosave': autosave, 'plates': edits,
            'upgrades': upgrades, 'remove': remove, 'replace': replace}


# ---------------------------------------------------------------- planning
class _Guids:
    """New GUIDs under the save's own prefix (the high 32 bits every game-made row of a playthrough shares), from
    GUID_GAP above the highest low part in use (the game's 32-bit counter can wrap without touching the prefix, so a
    block that would pass 2^32 goes into the first gap that fits instead), never one in use in any inventory."""

    def __init__(self, used, hi):
        self.hi = hi
        self.lows = sorted({g & M32 for g in used if g >> 32 == hi})
        self.taken = set(self.lows)
        self.next = (self.lows[-1] if self.lows else 0) + GUID_GAP

    def block(self, n):
        lo = self.next
        if lo + n - 1 > M32 or any(x in self.taken for x in range(lo, lo + n)):
            lo = None
            edges = [-1] + sorted(self.taken) + [M32 + 1]      # every value in use, the blocks given out so far too
            for a, b in zip(edges, edges[1:]):
                if b - a - 1 >= n + 2 * GUID_GAP:
                    lo = a + 1 + GUID_GAP
                    break
            if lo is None:
                raise fl.FeatureError('guid_overflow')
        for x in range(lo, lo + n):
            self.taken.add(x)
        self.next = lo + n
        return [_s64((self.hi << 32) | x) for x in range(lo, lo + n)]


def _fresh32(seed, taken):
    """A new nonzero 32-bit value (a serial or a record id) that nothing in the save uses; derived from seed, so the
    same edit of the same save always writes the same value."""
    k = 0
    while True:
        x = J('%s:%d' % (seed, k))
        if x not in taken and x not in (0, M32):
            taken.add(x)
            return x
        k += 1


def _vehicle_child_rows(mh):
    """Child rows (item, slot, eq) a newly added non-edition garage vehicle carries under its vehicle row:
    registration (item 0x1b0f3a0e at slotid_registration, eq=True) for motorised road vehicles so the car
    spawns registered instead of red/WANTED; the five base wear rows (eq=False) for four-wheeled civilian
    road vehicles whose model name is known; and the model's own trunk row (eq=False) when garagedata.MODELS
    records one. Bicycles, aircraft, watercraft, trains and trailers carry no registration or wear rows."""
    m = MODELS[mh]
    rows = []
    if m['class'] not in NO_REG_CLASSES and m['gameClass'] != 'VC_CYCLE':
        rows.append((REGISTRATION_ITEM, S_REGISTRATION, True))
        if m['class'] in WEAR_CLASSES and m['name']:
            for kind, item in WEAR_ROWS:
                rows.append((item, J('slotid_vmod_%s_base_wear_%s' % (m['name'], kind)), False))
    trunk = m['trunk'] or None
    if trunk:
        rows.append((TRUNK_ITEM[trunk], S_TRUNK, False))
    return rows


def _donor(mh, edition):
    """The record source of a model (or of its edition car): a garagedata donor or a garagestock stock build, or None.
    Edition cars and curated SPECIAL_VEHICLES keep their garagedata donor (the PS5-confirmed Rhino route). For normal
    models, prefer a clean native stock build (garagestock.STOCK, source='native'), then a clean un-upgraded
    garagedata donor, then a shared community build, then an upgraded garagedata donor."""
    if edition:
        return EDITIONS[mh]['donor']
    if mh in SPECIAL_VEHICLES:
        return gd.DONORS.get(mh)
    stock = gs.STOCK.get(mh)
    donor = gd.DONORS.get(mh)
    if stock is not None and stock['source'] == 'native':
        return stock
    if donor is not None and not donor['upgrades']:
        return donor
    if stock is not None:
        return stock
    return donor


def _record_mode(a):
    """'donor' or 'none' for one add. An explicit 'donor' or 'none' is honoured as asked. For 'auto': an edition car
    gets none (the car before delivery, which the game delivers itself); a garage_seen civilian model gets 'donor'
    whenever a complete stock build (garagestock.STOCK) or donor record (garagedata.DONORS) exists so the game spawns
    it with all parts (wheels, tyres, doors, bodywork) instead of a stripped shell, falling back to 'none' only for
    the few models without a build (like the Jugular); garage_unseen and SPECIAL models get 'donor' when a native
    stock build or clean (un-upgraded) donor record exists (keeping the Rhino Tank's PS5-confirmed route)."""
    d = _donor(a['model'], a['edition'])
    if a['record'] == 'donor':
        if d is None:
            raise fl.FeatureError('no_donor')
        return 'donor'
    if a['record'] == 'none':
        return 'none'
    if a['edition']:
        return 'none'
    if MODELS[a['model']]['tag'] == 'garage_seen':
        return 'donor' if d is not None else 'none'
    return 'donor' if d is not None and (d.get('source') == 'native' or not d['upgrades']) else 'none'


def _plan(req, v, ctx):
    owned = v['owned']
    gives = [pid for pid in req['give'] if pid not in owned]
    adds = []
    # edition cars first: one each, at spot 0 of their own garage
    have_slots = {r['slot'] for r in v['vehicles'] if v['by_guid'].get(r['parent_guid']) is v['exclusive']}
    taken = _taken(v)
    extra_gives = []
    for a in req['add']:
        if not a['edition']:
            continue
        e = EDITIONS[a['model']]
        if e['slot'] in have_slots:
            continue                                    # the save has this edition car already
        mode = _record_mode(a)
        if a['plate'] is not None and mode != 'donor':
            raise fl.FeatureError('bad_request')        # a plate goes in a record: a car without one has none
        gpid = e['garage']
        if (gpid, False, 0) in taken or (gpid, True, 0) in taken:
            raise fl.FeatureError('spot_taken')         # the game parks an edition car at spot 0 of its garage
        if mode == 'donor' and gpid not in owned and gpid not in gives and gpid not in extra_gives:
            extra_gives.append(gpid)                    # delivered with its garage, as the game delivers them
        have_slots.add(e['slot'])
        taken |= {(gpid, False, 0), (gpid, True, 0)}
        adds.append(dict(a, mode=mode, kind='edition'))
    gives += extra_gives
    garages = _garages(v, gives)
    for a in req['add']:
        if a['edition']:
            continue
        mode = _record_mode(a)
        if a['plate'] is not None and mode != 'donor':
            raise fl.FeatureError('bad_request')        # a plate goes in a record: a car without one has none
        spot = a['spot']
        if spot is None:
            if any(r['item'] == MODELS[a['model']]['item'] for r in v['vehicles']):
                continue                                # owned already: applying the edit again changes nothing
            pick = None
            prio = {'garage': 0, 'unavailable': 0, 'safehouse': 1, 'story': 1, 'edition': 2}
            for g in sorted(garages, key=lambda g: (g['ambient'], prio.get(g['kind'], 3))):
                if g['ambient'] and not req['experimental']:
                    continue
                for k in SPOT_ORDER[(g['capacity'], g['ambient'])]:
                    if (g['pid'], g['ambient'], k) not in taken:
                        pick = (g, k)
                        break
                if pick:
                    break
            if pick is None:
                raise fl.FeatureError('no_free_spot')
        else:
            pid, ambient, k = spot
            if pid not in PROPERTIES:
                raise fl.FeatureError('bad_spot')
            if PROPERTIES[pid]['kind'] == 'impound':
                raise fl.FeatureError('bad_spot')       # impound lots hold impounded cars, never parked ones
            if pid not in owned and pid not in gives:
                raise fl.FeatureError('not_owned')
            if pid in owned and not owned[pid]['shape_ok']:
                raise fl.FeatureError('garage_layout')
            gs = [g for g in garages if g['pid'] == pid and g['ambient'] == ambient]
            if not gs:
                raise fl.FeatureError('bad_spot')
            g = gs[0]
            if k is None:
                if g['row'] is not None and any(r['parent_guid'] == g['row']['guid'] and r['item'] == MODELS[a['model']]['item']
                                                for r in v['vehicles']):
                    continue                            # that garage holds the model already: applying again changes nothing
                k = next((x for x in SPOT_ORDER[(g['capacity'], ambient)] if (pid, ambient, x) not in taken), None)
                if k is None:
                    raise fl.FeatureError('spot_taken')
            if k >= g['capacity']:
                raise fl.FeatureError('bad_spot')
            if (pid, ambient, k) in taken:
                here = [r for r in v['vehicles'] if g['row'] is not None and r['parent_guid'] == g['row']['guid'] and r['slot'] == SPOT[k]]
                if here and here[0]['item'] == MODELS[a['model']]['item']:
                    continue                            # that very car is there: applying the edit again changes nothing
                raise fl.FeatureError('spot_taken')
            pick = (g, k)
        g, k = pick
        taken.add((g['pid'], g['ambient'], k))
        adds.append(dict(a, mode=mode, kind='garage', garage=g, k=k))
    return gives, adds


def _plan_plates(req, s, v):
    """The plate edits to make: each names a car by its record id (key), the plate read() showed (from) and the new one
    (to, laid out by plate_bytes). A car whose record holds the new plate's 8 bytes already is skipped, so applying the
    edit again changes nothing; a key no car of the save has, or another plate than `from`, is stale_item; a car whose
    plate the save doesn't hold, read_only."""
    if not req['plates']:
        return []
    try:
        recs = fl.payload(s.text(SEC_VEH), SEC_VEH)[K_RECORDS]
        if not isinstance(recs, list):
            raise ValueError
    except (KeyError, ValueError, TypeError, money.SaveError):
        raise fl.FeatureError('garage_layout')
    cars = _plates(v, recs)
    plan = []
    for e in req['plates']:
        hits = [(g, c) for g, c in cars.items() if c['key'] == fl.hexid(e['key'])]
        if not hits:
            raise fl.FeatureError('stale_item')
        g, car = hits[0]
        if len(hits) != 1 or car['why']:
            raise fl.FeatureError('read_only')
        if car['old'] == e['new']:
            continue                                    # that plate already: applying again changes nothing
        if car['plate'] != e['from']:
            raise fl.FeatureError('stale_item')
        r = v['by_guid'][g]
        cont = v['by_guid'][v['by_guid'][r['parent_guid']]['parent_guid']]
        plan.append({'guid': g, 'key': e['key'], 'index': car['index'], 'offset': car['offset'], 'old': car['old'],
                     'new': e['new'], 'from': car['plate'], 'to': e['to'], 'property': v['by_guid'][cont['parent_guid']]['item'],
                     'spot': SPOT_INDEX[r['slot']]})
    return plan


def _plan_upgrades(req, s, v):
    """Plan parked-car upgrade edits. Upgrades already in the record are skipped so re-applying is a no-op;
    a slot holding another mod is refused with slot_in_use."""
    if not req['upgrades']:
        return []
    try:
        recs = fl.payload(s.text(SEC_VEH), SEC_VEH)[K_RECORDS]
        if not isinstance(recs, list):
            raise ValueError
    except (KeyError, ValueError, TypeError, money.SaveError):
        raise fl.FeatureError('garage_layout')
    cars = _plates(v, recs)
    ups = _upgrades(v, recs, cars)
    plan = []
    for e in req['upgrades']:
        hk = fl.hexid(e['key'])
        hits = [(g, u) for g, u in ups.items() if u['key'] == hk]
        if not hits:
            raise fl.FeatureError('stale_item')
        g, up = hits[0]
        if len(hits) != 1 or up['why']:
            raise fl.FeatureError('read_only')
        add, rows_spec, words = [], [], []
        for uid in e['add']:
            if uid in up['blocked']:
                raise fl.FeatureError('slot_in_use')
            if uid in up['installed']:
                continue
            slot_h, has_item, has_word = up['slots'][uid]
            spec = UPGRADES[uid]
            add.append(uid)
            if not has_item:
                rows_spec.append((spec['item'], slot_h))
            if not has_word:
                words.append(spec['word'])
        if not add:
            continue
        r = v['by_guid'][g]
        cont = v['by_guid'][v['by_guid'][r['parent_guid']]['parent_guid']]
        plan.append({'guid': g, 'key': e['key'], 'index': up['index'], 'model': up['model'],
                     'property': v['by_guid'][cont['parent_guid']]['item'], 'spot': SPOT_INDEX[r['slot']],
                     'add': add, 'rows_spec': rows_spec, 'words': words})
    return plan


# ---------------------------------------------------------------- building the rows
def _main_row(guid, parent_guid, item, slot, qty=1, eq=False):
    return {'list': 1, 'guid': guid, 'parent_guid': parent_guid, G: guid, I: item & M32, S: slot & M32, Q: qty, F: eq}


def _vehicle_row(guid, parent_guid, item, slot, park, serial, key, bits, prop, preset):
    return {'list': 2, 'guid': guid, 'parent_guid': parent_guid, G: guid, I: item & M32, S: slot & M32, Q: 1, F: False,
            V_IMPOUND: 0, V_PARK: _s32(park), V_SERIAL: _s32(serial), V_B3: 0, V_A5: 0, V_KEY: _s32(key), V_BITS: bits,
            V_OWNER: 0, V_PROP: _s32(prop), V_REPAIR: 0, V_PRESET: _s32(preset), V_X95: True, V_RADIO: 0}


def _build(v, ctx, gives, adds, upgrades=()):
    """The new rows (in writing order), records and the plan per object, with GUIDs, serials and record ids."""
    guids = _Guids(ctx['guids'], v['own_hi'])
    serial_taken = set(ctx['serials']) | set(ctx['tracked']) | {e['serial'] for e in EDITIONS.values()} | \
        {e['kit'] for e in EDITIONS.values()}
    key_taken = set(ctx['records']) | set(ctx['keys']) | set(ctx['tracked'])
    rows, records, objects = [], [], []
    garage_guid = {}                                    # (pid, ambient) -> the garage GUID of a planned property
    for pid in gives:
        p = PROPERTIES[pid]
        size = 1 + max([c[2] for c in p['containers']] + [c[4] for c in p['containers'] if c[4] is not None] + [0])
        block = guids.block(size)
        parent = v['storage'] if p['storage'] == PROPERTY_STORAGE else v['impound']
        first = len(rows)
        rows.append(_main_row(block[0], parent['guid'], pid, S_PROPERTY))
        for cont, cslot, coff, gitem, goff in p['containers']:
            rows.append(_main_row(block[coff], block[0], cont, cslot))
            if gitem is not None:
                rows.append(_main_row(block[goff], block[coff], gitem, S_GARAGE))
                garage_guid[(pid, cslot == S_AMBIENT)] = block[goff]
        objects.append({'what': 'property', 'pid': pid, 'rows': rows[first:]})
    for a in adds:
        mh = a['model']
        first = len(rows)
        if a['kind'] == 'edition':
            e = EDITIONS[mh]
            block = guids.block(4)
            key = 0
            if a['mode'] == 'donor':
                key = _fresh32('sgarage/record/%08x/%d' % (mh, block[0] & M32), key_taken)
                d = e['donor']
                records.append((key, d, a['plate']))
            rows.append(_vehicle_row(block[0], v['exclusive']['guid'], MODELS[mh]['item'], e['slot'], SPOT[0], e['serial'], key,
                                     e['delivered_bits'] if key else 0, e['garage'], e['delivered_preset'] if key else 0))
            rows.append(_main_row(block[1], block[0], e['kit'], J('slotid_vmod_%s_base_kits' % e['model']), eq=True))
            rows.append(_main_row(block[2], block[0], e['registration'], S_REGISTRATION, eq=True))
            rows.append(_main_row(block[3], block[0], TRUNK_ITEM[e['trunk']], S_TRUNK, eq=True))
            objects.append({'what': 'edition_car', 'add': a, 'rows': rows[first:], 'key': key})
            continue
        g, k = a['garage'], a['k']
        child_specs = _vehicle_child_rows(mh)
        block = guids.block(1 + len(child_specs))
        gguid = g['row']['guid'] if g['row'] is not None else garage_guid[(g['pid'], g['ambient'])]
        rec_src = _donor(mh, False) if a['mode'] == 'donor' else None
        config = rec_src.get('config', 0) if rec_src else 0
        if config and config not in serial_taken and config != M32:
            serial_taken.add(config)
            serial = config
        else:
            serial = _fresh32('sgarage/serial/%08x/%d' % (mh, block[0] & M32), serial_taken)
        preset = rec_src.get('preset', 0) if rec_src else 0
        key = 0
        if a['mode'] == 'donor':
            key = _fresh32('sgarage/record/%08x/%d' % (mh, block[0] & M32), key_taken)
            records.append((key, rec_src, a['plate']))
        rows.append(_vehicle_row(block[0], gguid, MODELS[mh]['item'], SPOT[k], SPOT[k], serial, key,
                                 REGISTERED_BITS if key else 0, g['pid'], preset))
        for idx, (item, slot_h, eq) in enumerate(child_specs, 1):
            rows.append(_main_row(block[idx], block[0], item, slot_h, eq=eq))
        objects.append({'what': 'vehicle', 'add': a, 'rows': rows[first:], 'key': key, 'spot': _spot_id(g['pid'], g['ambient'], k)})
    for u in upgrades:
        if not u['rows_spec']:
            continue
        block = guids.block(len(u['rows_spec']))
        for i, (item, slot_h) in enumerate(u['rows_spec']):
            rows.append(_main_row(block[i], u['guid'], item, slot_h))
    return rows, records, objects


# ---------------------------------------------------------------- writing in place
def _write_inventory(t, v, rows):
    """Append the rows to Lucia's main and vehicles lists, their Items entries and the new ParentGuids, in place.
    Returns (text, the new ParentGuids, the new Items entries, the new main-list rows, the new vehicle rows), each row
    with its parent index set."""
    parents = list(v['parents'])
    index = {g: i for i, g in enumerate(parents)}
    new_parents, items = [], []
    n_main = sum(1 for r in v['rows'] if r['list'] == 1)
    n_veh = sum(1 for r in v['rows'] if r['list'] == 2)
    main, veh = [], []
    for r in rows:
        pg = r['parent_guid']
        if pg not in index:
            index[pg] = len(parents)
            parents.append(pg)
            new_parents.append(pg)
        r[P] = index[pg]
        if r['list'] == 1:
            items.append(((n_main + len(main)) << 4) | 1)
            main.append(r)
        else:
            items.append(((n_veh + len(veh)) << 4) | 2)
            veh.append(r)
    # each append finds its own array again in the current text (money.py's way), so the order doesn't matter
    if new_parents:
        t = money._append(t, 0, money.K_PARENTS, b','.join(b'%d' % g for g in new_parents))
    t = money._append(t, 0, money.K_ITEMS, b','.join(b'%d' % x for x in items))
    if veh:
        k = b'"%s":' % K_VEH.encode()
        vs = t.index(k, money._main(t, 0)) + len(k)
        mem = fl.members(t, vs)
        if tuple(x[0] for x in mem) != VEH_COLUMNS:
            raise fl.FeatureError('garage_layout')
        for key, a, z in reversed(mem):
            toks = [_tok(r[key]) for r in veh]
            if t[a] == ord('['):                        # a bare true/false list
                t = t[:z - 1] + (b',' if z - a > 2 else b'') + b','.join(toks) + t[z - 1:]
            else:
                t = fl.typed_append(t, a, toks)
    if main:
        for key in reversed(MAIN_COLUMNS):
            t = money._append(t, 0, key, b','.join(_tok(r[key]) for r in main))
    return t, new_parents, items, main, veh


def _record_footer(recs):
    """Borrow the terminator footer word from an existing valid vehicle record in the save,
    matching the format verified on PS5; fall back to DEFAULT_FOOTER when no record exists."""
    for rec in reversed(recs):
        raw = _record_raw(rec)
        if raw is not None and record_tlvs(raw) is not None:
            return struct.unpack_from('<I', raw, len(raw) - 8)[0]
    return DEFAULT_FOOTER


def _stock_record_raw(d, plate=None, footer=DEFAULT_FOOTER):
    """Build a garage-form packed vehicle record (header + tag-1 parts + tag-7 plate + terminator)
    from a garagestock.STOCK entry and return (bytes, CRC-32)."""
    plate = DONOR_BYTES if plate is None else plate
    if not isinstance(plate, bytes) or len(plate) != PLATE_LEN:
        raise fl.FeatureError('verify_failed')
    parts_bytes = bytes.fromhex(d['parts_hex'])
    if not parts_bytes or len(parts_bytes) % 4 != 0:
        raise fl.FeatureError('verify_failed')
    wc = len(parts_bytes) // 4
    if wc > 0xffff:
        raise fl.FeatureError('verify_failed')
    parts_len = 4 * wc + 4
    total = 42 + len(parts_bytes) + 12 + PLATE_LEN + 12
    out = bytearray(total)
    struct.pack_into('<IIIIII', out, 0, total, 0, 10, 1, d['spec'] & M32, d['model'] & M32)
    struct.pack_into('<H', out, 24, 0)
    struct.pack_into('<IIII', out, 26, 1, parts_len, 0, wc)
    out[42:42 + len(parts_bytes)] = parts_bytes
    p_at = 42 + len(parts_bytes)
    struct.pack_into('<III', out, p_at, PLATE_TAG, PLATE_LEN, 0)
    out[p_at + 12:p_at + 12 + PLATE_LEN] = plate
    struct.pack_into('<III', out, p_at + 12 + PLATE_LEN, M32, footer & M32, 0)
    raw = bytes(out)
    p = record_plate(raw)
    if p is None or p[0] != 'garage' or p[2] != plate or len(record_words(raw) or ()) != wc:
        raise fl.FeatureError('verify_failed')
    return raw, zlib.crc32(raw) & M32


def _donor_raw(d, plate=None):
    """(bytes, CRC-32) of a donor record as it is written: the 8 plate bytes given, or Save Garage's DONOR_BYTES, in its
    plate TLV in place of the template's SGARAGE (every donor is in the garage form, the plate TLV alone), with the CRC
    worked out again."""
    raw = bytes.fromhex(d['hex'])
    if zlib.crc32(raw) & M32 != d['crc'] or struct.unpack_from('<I', raw, 0)[0] != len(raw):
        raise fl.FeatureError('verify_failed')
    plate = DONOR_BYTES if plate is None else plate
    p = record_plate(raw)
    if p is None or p[0] != 'garage' or not isinstance(plate, bytes) or len(plate) != PLATE_LEN:
        raise fl.FeatureError('verify_failed')
    raw = raw[:p[1]] + plate + raw[p[1] + PLATE_LEN:]
    return raw, zlib.crc32(raw) & M32


def _record_raw_bytes(d, plate=None, footer=DEFAULT_FOOTER):
    """(bytes, CRC-32) for either a garagestock stock build or a pre-packed garagedata donor record."""
    if d.get('kind') == 'stock':
        return _stock_record_raw(d, plate, footer)
    return _donor_raw(d, plate)


def _write_records(t, records, footer=DEFAULT_FOOTER):
    a, z = fl.walk(t, fl.CODE, fl.key(SEC_VEH), K_RECORDS)
    toks = []
    for key, d, plate in records:
        raw, crc = _record_raw_bytes(d, plate, footer)
        toks.append(b'{"%s":%d,"%s":1,"%s":%d,"%s":{"$content":"char_array","$data":[%s]}}' % (
            K_REC_ID.encode(), key, K_REC_VER.encode(), K_REC_CRC.encode(), crc, K_REC_BYTES.encode(),
            b','.join(b'%d' % x for x in raw)))
    return t[:z - 1] + (b',' if z - a > 2 else b'') + b','.join(toks) + t[z - 1:]


def _write_unlock(s, changes):
    """changes: {section index: [(position, old, new)]} -> the states spliced into each section's list."""
    for n, edits in changes.items():
        t = s.secs[n]
        mem = {k: a for k, a, _ in fl.members(t, fl.walk(t, fl.CODE, fl.key(s.ents[n][0]))[0])}
        span, toks = fl.typed_values(t, mem[K_UNLOCK_STATES])
        if span is None:
            raise fl.FeatureError('verify_failed')
        toks = list(toks)
        for pos, old, new in edits:
            if toks[pos] != b'%d' % old:
                raise fl.FeatureError('verify_failed')
            toks[pos] = b'%d' % new
        s.secs[n] = t[:span[0]] + b','.join(toks) + t[span[1]:]


def _ledger(t):
    return json.loads(t)[SCRIPT][fl.key(SEC_LEDGER)]['$0x45a134ec']


def _write_ledger(t, entries, drop):
    a, z = fl.walk(t, SCRIPT, fl.key(SEC_LEDGER), '$0x45a134ec', money.LEDGER_CHECKING)
    els = fl.elements(t, a)
    keep = [t[x:y] for x, y in els[drop:]]
    return t[:a + 1] + b','.join(keep + entries) + t[z - 1:]


def _ledger_entry(entry_id, balance):
    return (b'{"$0x9d8e7980":%d,"$0x6d0bd92f":%d,"$0xf0e40798":{"$data":"0x00000000"},"$0x37f7ebed":{"$data":"0x00000000"},'
            b'"$0xd876c338":{"$data":"0x%08x"},"$0xcfcdc72c":0,"$0x706a1287":%d,"$0xa662d8be":0,"$0x818f6f6d":%d}' % (
                entry_id, LUCIA, REAL_ESTATE, REAL_ESTATE_X706, balance))


# ---------------------------------------------------------------- checking the result
def _expected_inventory(v, main, veh, new_parents, items):
    exp = copy.deepcopy(v['inv'])

    def push(obj, key, vals):
        if not vals:
            return
        x = obj[key]
        if isinstance(x, list):
            x.extend(vals)
        else:
            x.setdefault('$data', []).extend(vals)
    for key in MAIN_COLUMNS:
        push(exp[money.K_MAIN], key, [r[key] for r in main])
    for key in VEH_COLUMNS:
        push(exp[K_VEH], key, [r[key] for r in veh])
    push(exp, money.K_ITEMS, items)
    push(exp, money.K_PARENTS, new_parents)
    return exp


def _verify_inventory(t_new, v, exp):
    p2 = fl.payload(t_new, SEC_INV)
    invs2 = p2.get(K_INVS)
    if not isinstance(invs2, list) or len(invs2) != len(v['invs']) or invs2[0] != exp or invs2[1:] != v['invs'][1:]:
        raise fl.FeatureError('verify_failed')
    if {k: x for k, x in p2.items() if k != K_INVS} != {k: x for k, x in v['payload'].items() if k != K_INVS}:
        raise fl.FeatureError('verify_failed')
    _view(t_new)                                        # every rule the game keeps still holds


# ---------------------------------------------------------------- removing a vehicle (the exact inverse of add)
def _locate_vehicle(v, r, main_garage):
    """(where, spot) of one vehicle row. where: 'garage' | 'exclusive' | 'impound' | 'storage'. spot: (property,
    ambient, index) when the car stands in a spot, the same spot read() shows for it, else None."""
    par = v['by_guid'].get(r['parent_guid'])
    c = r['cols']
    if par is not None and par['slot'] == S_GARAGE:
        cont = v['by_guid'].get(par['parent_guid'])
        prop = v['by_guid'].get(cont['parent_guid']) if cont else None
        if prop is not None and PROPERTIES.get(prop['item'], {}).get('kind') == 'impound':
            return 'impound', None
        if prop is not None and r['slot'] in SPOT_INDEX:
            return 'garage', (prop['item'], cont['slot'] == S_AMBIENT, SPOT_INDEX[r['slot']])
        return 'garage', None
    if par is v['exclusive']:
        if c[V_PROP] and (c[V_PARK] & M32) in SPOT_INDEX:
            pid = c[V_PROP] & M32
            return 'exclusive', (pid, (pid, False) not in main_garage and (pid, True) in main_garage, SPOT_INDEX[c[V_PARK] & M32])
        return 'exclusive', None
    return ('impound' if c[V_IMPOUND] else 'storage'), None


def _subtree(v, guid):
    """The vehicle row at `guid` and all its parts (every descendant), by walking the inventory's parent links. These
    are the rows add would have written for the car (the vehicle row and, under it, its trunk, kit, registration and
    mod rows), the rows remove takes out."""
    rows, seen, stack = [v['by_guid'][guid]], {guid}, [guid]
    while stack:
        g = stack.pop()
        for c in v['kids'].get(g, ()):
            if c['guid'] not in seen:
                seen.add(c['guid'])
                rows.append(c)
                stack.append(c['guid'])
    return rows


def _col_span(t, cvs, cve):
    """(inner data span, [token bytes], is a bare true/false list) of one inventory column's value at t[cvs:cve],
    whether a typed array object {"$content":..,"$data":[..]} or a bare [true,false,..] list."""
    if t[cvs] == ord('['):                              # a bare true/false list (the equipped flags)
        inner = t[cvs + 1:cve - 1]
        return (cvs + 1, cve - 1), (inner.split(b',') if inner else []), True
    span, toks = fl.typed_values(t, cvs)
    if span is None:                                    # a typed array with no $data: only an empty column, which a dropped row can't be in
        raise fl.FeatureError('verify_failed')
    return span, list(toks), False


def _remove_layout(v, removed):
    """The bookkeeping both the splice and the expected post-state use, worked out once from the rows to drop: per list
    the dropped positions and the kept rows in order, the ParentGuids kept (old order) with their new indices, and the
    new Items array (each entry's position re-numbered, the dropped rows' entries gone, the order kept)."""
    drop_pos = {}
    for r in removed:
        drop_pos.setdefault(r['list'], set()).add(r['pos'])
    kept_rows = {li: [r for r in v['rows'] if r['list'] == li and r['pos'] not in drop_pos.get(li, ())]
                 for li in range(1, len(LISTS) + 1)}

    def new_pos(li, p):
        return p - sum(1 for x in drop_pos.get(li, ()) if x < p)

    kept_guids = {r['parent_guid'] for rows in kept_rows.values() for r in rows}
    new_parents = [g for g in v['parents'] if g in kept_guids]
    new_parent_index = {g: i for i, g in enumerate(new_parents)}
    new_items = [(new_pos(it & 0xf, it >> 4) << 4) | (it & 0xf) for it in v['items'] if (it >> 4) not in drop_pos.get(it & 0xf, ())]
    return {'drop_pos': drop_pos, 'kept_rows': kept_rows, 'new_parents': new_parents,
            'new_parent_index': new_parent_index, 'new_items': new_items}


def _col_set(obj, key, newlist):
    """Put a new value list into one column of a parsed inventory list (a bare list, or a typed array's $data)."""
    x = obj[key]
    if isinstance(x, list):
        obj[key] = newlist
    else:
        x['$data'] = newlist


def _p_changed(v, lay, li):
    return any(lay['new_parent_index'][r['parent_guid']] != r['parent'] for r in lay['kept_rows'][li])


def _expected_after_remove(v, lay):
    """The parsed Lucia inventory the splice must produce: the kept rows only, ParentGuids compacted and the parent
    indices and Items re-numbered to match. Built from the parsed values (the splice is built from the text), so the
    two are independent and _verify_inventory refuses unless they agree."""
    exp = copy.deepcopy(v['inv'])
    for li, L in enumerate(LISTS, 1):
        dropped, kept = lay['drop_pos'].get(li), lay['kept_rows'][li]
        if not dropped and not _p_changed(v, lay, li):
            continue
        obj = exp[L]
        for key in list(obj):
            cur = obj[key]
            vals = cur if isinstance(cur, list) else cur['$data']
            if key == P:
                _col_set(obj, key, [lay['new_parent_index'][r['parent_guid']] for r in kept])
            elif dropped:
                _col_set(obj, key, [vals[r['pos']] for r in kept])
    _col_set(exp, money.K_ITEMS, lay['new_items'])
    _col_set(exp, money.K_PARENTS, lay['new_parents'])
    return exp


def _remove_inventory(t, v, lay):
    """Lucia's inventory with the dropped rows spliced out of her main and vehicle lists, their Items entries and the
    freed ParentGuids gone, and the parent indices and Items re-numbered: every kept value stays the exact bytes the
    game wrote (the dropped tokens are removed, the rest joined again), so other bytes are untouched."""
    a_invs, _ = fl.walk(t, fl.CODE, fl.key(SEC_INV), K_INVS)
    inv0 = fl.elements(t, a_invs)[0][0]
    mem = {k: (vs, ve) for k, vs, ve in fl.members(t, inv0)}
    edits = []
    for li, L in enumerate(LISTS, 1):
        dropped, kept = lay['drop_pos'].get(li), lay['kept_rows'][li]
        if not dropped and not _p_changed(v, lay, li):
            continue
        for key, cvs, cve in fl.members(t, mem[L][0]):
            (s0, s1), toks, _bare = _col_span(t, cvs, cve)
            if key == P:
                newtoks = [b'%d' % lay['new_parent_index'][r['parent_guid']] for r in kept]
            elif dropped:
                newtoks = [toks[r['pos']] for r in kept]
            else:
                continue                                # only the parent index moved on this list
            edits.append((s0, s1, b','.join(newtoks)))
    (is0, is1), _it, _b = _col_span(t, *mem[money.K_ITEMS])
    edits.append((is0, is1, b','.join(b'%d' % x for x in lay['new_items'])))
    (ps0, ps1), ptoks, _b = _col_span(t, *mem[money.K_PARENTS])
    keep = set(lay['new_parents'])
    edits.append((ps0, ps1, b','.join(tok for g, tok in zip(v['parents'], ptoks) if g in keep)))
    for s0, s1, new in sorted(edits, key=lambda e: -e[0]):   # from the end, so earlier spans stay valid
        t = t[:s0] + new + t[s1:]
    return t


def _remove_records(t, recs, drop):
    """The Vehicles section with the records at the indices in `drop` spliced out: the kept records stay the exact
    bytes they were (the array rebuilt from their slices), nothing else touched."""
    a, z = fl.walk(t, fl.CODE, fl.key(SEC_VEH), K_RECORDS)
    els = fl.elements(t, a)
    if len(els) != len(recs):
        raise fl.FeatureError('verify_failed')
    kept = [t[s:e] for i, (s, e) in enumerate(els) if i not in drop]
    return t[:a + 1] + b','.join(kept) + t[z - 1:]


def _apply_removes(b, req):
    """Take out every car named by req['remove'] and the car each req['replace'] names, in one inventory and one
    Vehicles-section write. Returns (new bytes, log, freed) where freed[target id] is ('ok', spot) for a car taken out
    of a garage spot, ('ok', None) for one taken from elsewhere, or ('absent', None) when no car matched (a clean
    no-op, so removing a car that isn't there changes nothing). Refuses (nothing written) with record_shared (the
    record is used by more than this car), remove_unsupported (a part outside the main and vehicle lists, which no
    game-written save has) or bad_spot (a replace whose car isn't standing in a garage spot)."""
    s = fl.Save(b)
    t = s.text(SEC_INV)
    v = _view(t)
    main_garage = {(g['pid'], g['ambient']) for g in _garages(v)}
    try:
        recs = fl.payload(s.text(SEC_VEH), SEC_VEH)[K_RECORDS]
        if not isinstance(recs, list):
            raise ValueError
    except (KeyError, ValueError, TypeError, money.SaveError):
        raise fl.FeatureError('garage_layout')
    refs = Counter()                                    # how many vehicle rows (any inventory) use each SaveKey
    for inv in v['invs']:
        obj = (inv.get(K_VEH) or {}) if isinstance(inv, dict) else {}
        refs.update(x & M32 for x in (obj.get(V_KEY) or {}).get('$data', []) if isinstance(x, int) and x & M32)
    rec_by_id = {}
    for i, rec in enumerate(recs):
        if isinstance(rec, dict) and isinstance(rec.get(K_REC_ID), int):
            rec_by_id.setdefault(rec[K_REC_ID] & M32, []).append(i)
    descs = [dict(d, need_spot=False) for d in req['remove']] + \
            [dict(rep['target'], tid=rep['tid'], need_spot=True) for rep in req['replace']]
    freed, chosen, picked = {}, [], set()
    for d in descs:
        row = None
        for r in v['vehicles']:
            if d['kind'] == 'key':
                if (r['cols'][V_KEY] & M32) == d['val']:
                    row = r
                    break
            elif _locate_vehicle(v, r, main_garage)[1] == d['val']:
                row = r
                break
        if row is None:
            freed[d['tid']] = ('absent', None)
            continue
        where, spot = _locate_vehicle(v, row, main_garage)
        if d['need_spot'] and (where != 'garage' or spot is None):
            raise fl.FeatureError('bad_spot')           # replace puts a car in a garage spot: its car must stand in one
        freed[d['tid']] = ('ok', spot)
        if row['guid'] not in picked:
            picked.add(row['guid'])
            chosen.append((row, spot, where))
    if not chosen:
        return b, [], freed
    removed, drop_recs, log, seen = [], set(), [], set()
    for row, spot, where in chosen:
        for r in _subtree(v, row['guid']):
            if r['list'] not in (1, 2):
                raise fl.FeatureError('remove_unsupported')
            if id(r) not in seen:
                seen.add(id(r))
                removed.append(r)
        key = row['cols'][V_KEY] & M32
        if key:
            if refs[key] != 1 or len(rec_by_id.get(key, [])) != 1:
                raise fl.FeatureError('record_shared')
            drop_recs.add(rec_by_id[key][0])
        mh = next((m['hash'] for m in MODELS.values() if m['item'] == row['item']), None)
        log.append({'what': 'garage', 'step': 'remove', 'model': fl.hexid(mh) if mh is not None else None,
                    'key': fl.hexid(key) if key else None, 'record': bool(key),
                    'label': 'Vehicle removed: %s%s' % (model_label(mh) if mh is not None else fl.hexid(row['item']),
                             ' (%s, spot %d)' % (property_label(spot[0]), spot[2] + 1) if spot else ''),
                    'from': 'parked' if spot else where, 'to': 'removed',
                    'spot': _spot_id(*spot) if spot else None, 'rows': len(_subtree(v, row['guid']))})
    lay = _remove_layout(v, removed)
    t2 = _remove_inventory(t, v, lay)
    _verify_inventory(t2, v, _expected_after_remove(v, lay))
    s.set_text(SEC_INV, t2)
    if drop_recs:
        vt = s.text(SEC_VEH)
        whole = fl.payload(vt, SEC_VEH)
        old = whole[K_RECORDS]
        vt2 = _remove_records(vt, old, drop_recs)
        whole2 = fl.payload(vt2, SEC_VEH)
        if whole2[K_RECORDS] != [r for i, r in enumerate(old) if i not in drop_recs] or \
                {k: x for k, x in whole2.items() if k != K_RECORDS} != {k: x for k, x in whole.items() if k != K_RECORDS}:
            raise fl.FeatureError('verify_failed')
        s.set_text(SEC_VEH, vt2)
    return s.build(), log, freed


def _replace_add(rep, spot, experimental):
    """The add the chosen replacement model becomes, in the freed spot, in the internal shape _plan takes."""
    if spot[1] and not experimental:
        raise fl.FeatureError('experimental_only')      # a safehouse parking spot stays experimental
    return {'model': rep['model'], 'edition': False, 'record': rep['record'], 'spot': spot, 'plate': rep['plate']}


# ---------------------------------------------------------------- apply
def apply(b, choice):
    """choice: {'add': [{'model': hash, 'spot': id (optional), 'record': 'auto' | 'donor' | 'none', 'edition': bool,
    'trunk': n (optional), 'plate': text (optional, with a record)}], 'properties': {'give': [property ids], 'ledger':
    bool}, 'plates': [{'key': record id, 'from': the plate read() gave, 'to': text}], 'upgrades': [{'key': record id,
    'add': ['turbo' | 'transmission' | 'nitrous']}], 'remove': [car ...], 'replace': [{'key': car, 'model': hash,
    'record': 'auto' | 'donor' | 'none' (optional), 'plate': text (optional)}], 'experimental': bool,
    'autosave': bool (optional)} -> (new bytes, log).

    remove and replace name a car by its record id (SaveKey, 8 hex or an int) or, for a car that has no record, by its
    spot id (the "<property>:<spot>" read() gives, a colon in it). remove takes the car out; replace takes it out and
    adds the chosen model in the freed spot (the ordinary add path fills it, so the model's own record, trunk, plate and
    all the add checks apply). remove and replace run first, so an added or replaced car can reuse the freed GUIDs,
    serials and record ids, and the freed spot.

    Removing a car is the exact inverse of adding one: only that car's own rows go -- its vehicle row and, under it, its
    trunk, kit, registration and mod rows (its whole subtree) -- and its vehicle record, nothing else. The inventory's
    Items array and ParentGuids are re-numbered, a ParentGuids entry no row points to any more is dropped, and every
    kept value stays the exact bytes the game wrote. No stat, compendium, unlock or ledger value is touched, so a model
    stays "owned" and the 100% count unchanged even when its last car goes (removing a car never lowers completion):
    add-then-remove returns the inventory and the records to the original bytes, the rest as the add left it. Removing a
    car that isn't in the save is a clean no-op. The result is re-parsed and re-checked against an expected post-state
    (both the inventory section and the vehicle-record section) and refused (FeatureError, nothing written) if it is
    off: verify_failed, or record_shared (its record is used by another car too), remove_unsupported (a part outside the
    main and vehicle lists, which no game-written save has) or bad_spot (a replace whose car isn't in a garage spot).

    A plate's text is laid out as the game lays plates out (PLATES). Properties the save owns, edition cars it has, cars
    named without a spot whose model it has, spots already holding that model, plates a car has already and upgrades it
    has already are skipped, so applying the result again changes nothing."""
    req = _choice(choice)
    log = []
    if req['remove'] or req['replace']:
        b, log, freed = _apply_removes(b, req)
        for rep in req['replace']:
            status, spot = freed.get(rep['tid'], ('absent', None))
            if status == 'ok':                          # the car was there and in a garage spot; fill the freed spot
                req['add'].append(_replace_add(rep, spot, req['experimental']))
    if not req['add'] and not req['give'] and not req['plates'] and not req['upgrades']:
        return b, log
    s = fl.Save(b)
    t = s.text(SEC_INV)
    v = _view(t)
    ctx = _context(s, v)
    gives, adds = _plan(req, v, ctx)
    plates = _plan_plates(req, s, v)
    upgrades = _plan_upgrades(req, s, v)
    if not gives and not adds and not plates and not upgrades:
        return b, log
    rows, records, objects = _build(v, ctx, gives, adds, upgrades)
    if len(v['items']) + len(rows) > ITEM_BUDGET and rows:
        raise fl.FeatureError('item_limit')
    if len(v['vehicles']) + sum(1 for r in rows if r['list'] == 2) > MAX_VEHICLES and rows:
        raise fl.FeatureError('vehicle_limit')
    # inventory
    if rows:
        t2, new_parents, items, main, veh = _write_inventory(t, v, rows)
        _verify_inventory(t2, v, _expected_inventory(v, main, veh, new_parents, items))
        s.set_text(SEC_INV, t2)
    # vehicle records: plate and upgrade edits in place, then new donor records
    if records or plates or upgrades:
        vt = s.text(SEC_VEH)
        whole = fl.payload(vt, SEC_VEH)
        old = whole[K_RECORDS]
        footer = _record_footer(old)
        vt2, edited = _write_record_edits(vt, old, plates, upgrades) if (plates or upgrades) else (vt, {})
        vt2 = _write_records(vt2, records, footer=footer) if records else vt2
        whole2 = fl.payload(vt2, SEC_VEH)
        new = whole2[K_RECORDS]
        expect = list(old)
        for idx, (raw_bytes, crc) in edited.items():
            expect[idx] = dict(old[idx], **{K_REC_CRC: _s32(crc) if old[idx][K_REC_CRC] < 0 else crc,
                                            K_REC_BYTES: {'$content': 'char_array', '$data': list(raw_bytes)}})
        want = []
        for key, d, plate in records:
            raw, crc = _record_raw_bytes(d, plate, footer=footer)
            want.append({K_REC_ID: key, K_REC_VER: 1, K_REC_CRC: crc, K_REC_BYTES: {'$content': 'char_array', '$data': list(raw)}})
        changed = [new[idx] for idx in edited] + new[len(old):]
        if new != expect + want or {k: x for k, x in whole2.items() if k != K_RECORDS} != {k: x for k, x in whole.items() if k != K_RECORDS} \
                or any(zlib.crc32(bytes(r[K_REC_BYTES]['$data'])) & M32 != r[K_REC_CRC] & M32 for r in changed) \
                or any(record_plate(bytes(new[p['index']][K_REC_BYTES]['$data']))[2] != p['new'] for p in plates) \
                or any(not set(u['words']).issubset(record_words(bytes(new[u['index']][K_REC_BYTES]['$data'])) or ()) for u in upgrades):
            raise fl.FeatureError('verify_failed')
        s.set_text(SEC_VEH, vt2)
        for p in plates:
            r = v['by_guid'][p['guid']]
            mh = next((m['hash'] for m in MODELS.values() if m['item'] == r['item']), None)
            log.append({'what': 'garage', 'step': 'plate', 'model': fl.hexid(mh) if mh is not None else None, 'key': fl.hexid(p['key']),
                        'label': 'Plate: %s (%s, spot %d)' % (model_label(mh) if mh is not None else fl.hexid(r['item']),
                                                              property_label(p['property']), p['spot'] + 1),
                        'from': p['from'], 'to': p['to']})
        for u in upgrades:
            r = v['by_guid'][u['guid']]
            mh = next((m['hash'] for m in MODELS.values() if m['item'] == r['item']), None)
            log.append({'what': 'garage', 'step': 'upgrade', 'model': fl.hexid(mh) if mh is not None else None, 'key': fl.hexid(u['key']),
                        'label': 'Upgrades: %s (%s, spot %d)' % (model_label(mh) if mh is not None else fl.hexid(r['item']),
                                                                 property_label(u['property']), u['spot'] + 1),
                        'from': '', 'to': ', '.join(UPGRADES[k]['label'] for k in u['add']),
                        'upgrades': list(u['add']), 'experimental': True})
    # unlock lists, stats, ledger for the properties
    changes = {}
    prop_log = {}
    for pid in gives:
        p = PROPERTIES[pid]
        entry = {'what': 'garage', 'step': 'property', 'property': fl.hexid(pid), 'kind': p['kind'],
                 'label': 'Property given: ' + property_label(pid), 'from': '', 'to': 'owned',
                 'experimental': p['kind'] in EXPERIMENTAL_KINDS, 'counted': p['counted'], 'catalog': None, 'ledger': None,
                 'rows': len(next(o for o in objects if o['what'] == 'property' and o['pid'] == pid)['rows'])}
        hits = ctx['unlock'].get(pid) or []
        if p['state'] is not None and len(hits) == 1:
            n, sec, pos, old = hits[0]
            if old != p['state']:
                changes.setdefault(n, []).append((pos, old, p['state']))
                entry['catalog'] = {'section': fl.hexid(sec), 'from': old, 'to': p['state']}
        prop_log[pid] = entry
    if changes:
        before = {n: json.loads(s.secs[n]) for n in changes}
        _write_unlock(s, changes)
        for n, edits in changes.items():
            doc = before[n]
            data = doc[fl.CODE][fl.key(s.ents[n][0])][K_UNLOCK_STATES]['$data']
            for pos, old, new in edits:
                data[pos] = new
            if json.loads(s.secs[n]) != doc:
                raise fl.FeatureError('verify_failed')
    st = fl.Stats(s.text(fl.STATS))
    counted = sum(1 for pid in gives if PROPERTIES[pid]['counted'])
    if counted:
        old = st.value('propertiesowned')
        if old is not None:
            st.set('propertiesowned', 0, old + counted, 'Properties owned')
    for o in objects:
        if o['what'] in ('vehicle', 'edition_car'):
            name = MODELS[o['add']['model']]['name']
            row = st.row('ownednow', name + '_base_spec') if name else None
            if row is not None and row['type'] == 'bool' and row['value'] is False:
                st.set('ownednow', name + '_base_spec', True, '%s owned now' % model_label(o['add']['model']))
    sold = [pid for pid in gives if PROPERTIES[pid]['sold']] if req['ledger'] else []
    if sold:
        lt = s.text(SEC_LEDGER)
        book = _ledger(lt)
        checking = book[money.LEDGER_CHECKING]
        real = [e for e in checking if e.get(money.K_OWNER) in (LUCIA, LUCIA + 1)]
        if real:
            last = max(real, key=lambda e: e[money.K_ENTRY])
            next_id = max(e[money.K_ENTRY] for L in K_LEDGER_LISTS for e in book.get(L, []) if isinstance(e, dict)) + 1
            entries = [_ledger_entry(next_id + i, last[money.K_BALANCE]) for i in range(len(sold))]
            drop = max(0, len(checking) + len(entries) - LEDGER_CAP)
            lt2 = _write_ledger(lt, entries, drop)
            book2 = _ledger(lt2)
            want = checking[drop:] + [json.loads(x) for x in entries]
            if book2[money.LEDGER_CHECKING] != want or {k: x for k, x in book2.items() if k != money.LEDGER_CHECKING} != \
                    {k: x for k, x in book.items() if k != money.LEDGER_CHECKING}:
                raise fl.FeatureError('verify_failed')
            s.set_text(SEC_LEDGER, lt2)
            for i, pid in enumerate(sold):
                prop_log[pid]['ledger'] = {'entry': next_id + i, 'amount': 0, 'balance': last[money.K_BALANCE],
                                           'dropped': checking[i][money.K_ENTRY] if i < drop else None}
        else:
            for pid in sold:
                prop_log[pid]['ledger'] = 'skipped: the ledger has no entry yet'
    for pid in gives:
        log.append(prop_log[pid])
    for o in objects:
        a = o.get('add')
        if not a:
            continue
        mh = a['model']
        m = MODELS[mh]
        d = _donor(mh, a['edition']) if a['mode'] == 'donor' else None
        rec = {'source': d['source'], 'words': d['words'], 'bytes': d['bytes'], 'upgrades': list(d['upgrades']), 'note': d['note']} if d else None
        plate = plate_text(a['plate'] or DONOR_BYTES) if d else None
        if o['what'] == 'edition_car':
            e = EDITIONS[mh]
            log.append({'what': 'garage', 'step': 'edition_car', 'model': fl.hexid(mh), 'name': m['name'], 'tag': 'edition', 'edition': e['edition'],
                        'label': 'Edition car added: %s (%s)' % (model_label(mh), e['edition']), 'from': '',
                        'to': 'delivered' if o['key'] else 'waiting for delivery', 'garage': fl.hexid(e['garage']),
                        'record': a['mode'], 'donor': rec, 'plate': plate, 'trunk': e['trunk'], 'rows': len(o['rows'])})
        else:
            g = a['garage']
            log.append({'what': 'garage', 'step': 'vehicle', 'model': fl.hexid(mh), 'name': m['name'], 'tag': m['tag'],
                        'label': 'Vehicle added: %s (%s%s, spot %d of %d)' % (
                            model_label(mh), property_label(g['pid']), ', parking' if g['ambient'] else '', a['k'] + 1, g['capacity']),
                        'from': '', 'to': 'added', 'spot': o['spot'], 'property': fl.hexid(g['pid']), 'record': a['mode'],
                        'donor': rec, 'plate': plate, 'trunk': m['trunk'] or None, 'rows': len(o['rows']),
                        'experimental': g['ambient'] or PROPERTIES[g['pid']]['kind'] in EXPERIMENTAL_KINDS})
    txt, slog = st.apply()
    if slog:
        s.set_text(fl.STATS, txt)
    log += slog
    out = s.build()
    # the compendium: every owned model is discovered in game-written saves; add the ones it lacks, with their counters
    if any(o.get('add') for o in objects):
        import vehicles_compendium as vc
        listed = vc._listed(fl.Save(out).text(vc.SEC))
        names = []
        for o in objects:
            if o.get('add'):
                n = MODELS[o['add']['model']]['name']
                if n in vc.PAGE_OF and n not in vc.NOT_OFFERED and vc.key_of(n) not in listed and n not in names:
                    names.append(n)
        if names:
            import checklist
            out, clog = vc.apply(out, {'count': 'all', 'models': names})
            if not any(x.get('what') == 'compendium_vehicles' and x.get('added') == len(names) for x in clog):
                raise fl.FeatureError('verify_failed')
            log += [dict(x, what='completion', step=x.get('what')) if x.get('what') == 'compendium_vehicles' else x for x in clog]
            out, klog = checklist.apply(out, {'overall': 'recompute'})
            log += [dict(x, what='completion', step=x.get('what'), label='100% completion') for x in klog]
    if req['autosave'] and len(out) > AUTOSAVE_MAX:     # app.py checks every Autosave edit by its slot; a caller that has no
        raise fl.FeatureError('autosave_too_big')       # slot says "autosave": true to get the same check here
    return out, log


# ---------------------------------------------------------------- read
def read(b):
    """What the Garage part can do with a save: its vehicles, its garages and their spots, every property with its
    kind and whether the save owns it, the catalogue with each model's tag and donor, the edition cars, the budgets."""
    s = fl.Save(b)
    out = {'feature': FEATURE, 'problem': None, 'risk': 'experimental', 'size': len(b), 'autosaveMax': AUTOSAVE_MAX,
           'itemLimit': ITEM_LIMIT, 'itemReserve': ITEM_RESERVE, 'itemMax': ITEM_BUDGET, 'maxVehicles': MAX_VEHICLES,
           'upgrades': {'supported': list(UPGRADE_ORDER),
                        'items': [{'id': k, 'label': UPGRADES[k]['label']} for k in UPGRADE_ORDER],
                        'experimental': True, 'tested': True, 'why': UPGRADES_NOTE},
           'trunks': {'supported': 'the model\'s own size only', 'why': 'No game-written row gives a model another trunk size.'},
           'plates': {'length': PLATE_LEN, 'half': PLATE_HALF, 'gap': PLATE_GAP, 'chars': PLATE_CHARS, 'donor': plate_text(DONOR_BYTES)}}
    try:
        v = _view(s.text(SEC_INV))
        ctx = _context(s, v)
    except fl.FeatureError as e:
        out['problem'] = str(e)
        v = ctx = None
    owned_models = set()
    if v is not None:
        taken = _taken(v)
        out['items'] = len(v['items'])
        out['itemsFree'] = max(0, ITEM_BUDGET - len(v['items']))
        vehicles = []
        main_garage = {(g['pid'], g['ambient']) for g in _garages(v)}
        try:
            recs = fl.payload(s.text(SEC_VEH), SEC_VEH)[K_RECORDS]
            recs_list = recs if isinstance(recs, list) else []
            cars = _plates(v, recs_list)
            ups = _upgrades(v, recs_list, cars)
        except (KeyError, ValueError, TypeError, money.SaveError):
            cars, ups = {}, {}
        for r in v['vehicles']:
            par = v['by_guid'].get(r['parent_guid'])
            mh = next((m['hash'] for m in MODELS.values() if m['item'] == r['item']), None)
            owned_models.add(mh)
            where = 'garage' if par is not None and par['slot'] == S_GARAGE else \
                'exclusive' if par is v['exclusive'] else 'impound' if r['cols'][V_IMPOUND] else 'storage'
            # the spot it stands in: a garage car's own garage_0N (an impound lot's is no spot), an edition car's property
            # and spot (the garage's, else the parking's: the car takes that spot in both, see _taken)
            spot_id = None
            if where == 'garage':
                cont = v['by_guid'].get(par['parent_guid'])
                prop = v['by_guid'].get(cont['parent_guid']) if cont else None
                if prop is not None and PROPERTIES.get(prop['item'], {}).get('kind') == 'impound':
                    where = 'impound'                   # a car the police took, in an impound lot's garage
                elif prop is not None and r['slot'] in SPOT_INDEX:
                    spot_id = _spot_id(prop['item'], cont['slot'] == S_AMBIENT, SPOT_INDEX[r['slot']])
            elif r['cols'][V_PROP] and (r['cols'][V_PARK] & M32) in SPOT_INDEX:
                pid = r['cols'][V_PROP] & M32
                spot_id = _spot_id(pid, (pid, False) not in main_garage and (pid, True) in main_garage, SPOT_INDEX[r['cols'][V_PARK] & M32])
            up = ups.get(r['guid'])
            vehicles.append({'model': fl.hexid(mh) if mh is not None else None, 'item': fl.hexid(r['item']),
                             'label': model_label(mh) if mh is not None else fl.hexid(r['item']), 'where': where,
                             'property': fl.hexid(r['cols'][V_PROP]) if r['cols'][V_PROP] else None,
                             'spot': SPOT_INDEX.get(r['cols'][V_PARK] & M32), 'spotId': spot_id, 'record': bool(r['cols'][V_KEY]),
                             'key': (cars.get(r['guid']) or {}).get('key'), 'plate': (cars.get(r['guid']) or {}).get('plate'),
                             'plateEdit': bool(cars.get(r['guid'])) and not cars[r['guid']]['why'],
                             'plateWhy': (cars.get(r['guid']) or {'why': 'layout'})['why'],
                             'plateReverts': (cars.get(r['guid']) or {}).get('reverts', False),
                             'upgradeEdit': bool(up) and not up['why'],
                             'upgradeWhy': (up or {'why': 'layout'})['why'],
                             'upgrades': {'installed': up['installed'], 'canAdd': up['canAdd'], 'blocked': up['blocked']} if up and not up['why'] else None})
        out['vehicles'] = vehicles
        spots = []
        for g in _garages(v):
            for k in range(g['capacity']):
                spots.append({'id': _spot_id(g['pid'], g['ambient'], k), 'property': fl.hexid(g['pid']), 'label': property_label(g['pid']),
                              'garage': 'garage_0%d' % g['capacity'], 'ambient': g['ambient'], 'index': k,
                              'free': (g['pid'], g['ambient'], k) not in taken,
                              'experimental': g['ambient']})
        out['spots'] = spots
        out['freeSpots'] = sum(1 for x in spots if x['free'] and not x['experimental'])
        st = fl.Stats(s.text(fl.STATS))
        po = st.value('propertiesowned')
        rule = sum(1 for pid in v['owned'] if pid in PROPERTIES and PROPERTIES[pid]['counted'])
        out['propertiesOwned'] = {'value': po, 'rule': rule, 'consistent': po == rule}
    props = []
    for pid, p in PROPERTIES.items():
        o = v['owned'].get(pid) if v else None
        st_ = (ctx['unlock'].get(pid) or [None])[0] if ctx else None
        props.append({'id': fl.hexid(pid), 'kind': p['kind'], 'label': property_label(pid), 'name': p['name'],
                      'owned': o is not None, 'layoutOk': o['shape_ok'] if o else None,
                      'experimental': p['kind'] in EXPERIMENTAL_KINDS, 'layout': p['layout'],
                      'garages': [{'garage': 'garage_0%d' % GARAGES[c[3]], 'ambient': c[1] == S_AMBIENT}
                                  for c in p['containers'] if c[3] in GARAGES],
                      'catalog': st_[3] if st_ else None, 'counted': p['counted'], 'sold': p['sold'],
                      'storyGiven': p['storyGiven']})
    out['properties'] = props
    cat = []
    for mh, m in MODELS.items():
        d = _donor(mh, False)
        child_rows = _vehicle_child_rows(mh)
        cat.append({'model': fl.hexid(mh), 'name': m['name'], 'label': m['label'], 'class': m['class'], 'tag': m['tag'],
                    'seen': m['seen'], 'trunk': m['trunk'], 'edition': m['edition'] or None, 'reason': m['reason'],
                    'owned': mh in owned_models, 'special': mh in SPECIAL_VEHICLES and mh in gd.DONORS,
                    'childRows': len(child_rows),
                    'registered': any(slot == S_REGISTRATION for _, slot, _ in child_rows),
                    'donor': {'source': d['source'], 'words': d['words'], 'bytes': d['bytes'], 'upgrades': list(d['upgrades']),
                              'note': d['note']} if d else None,
                    'editionCar': EDITIONS[mh]['edition'] if mh in EDITIONS else None})
    out['catalogue'] = cat
    # the Experimental special-vehicle set, in a fixed curated order: only the ones that still have a donor record, each
    # flagged with whether a PS5 has shown it. The UI offers these on their own, never mixed into the normal car list.
    out['special'] = [{'model': fl.hexid(mh), 'tested': mh in SPECIAL_PS5_TESTED}
                      for mh in SPECIAL_VEHICLES if mh in gd.DONORS]
    eds = []
    for mh, e in EDITIONS.items():
        have = v is not None and any(r['slot'] == e['slot'] and v['by_guid'].get(r['parent_guid']) is v['exclusive'] for r in v['vehicles'])
        eds.append({'model': fl.hexid(mh), 'name': e['model'], 'label': model_label(mh), 'edition': e['edition'],
                    'garage': fl.hexid(e['garage']), 'garageLabel': property_label(e['garage']), 'owned': have,
                    'donor': bool(e['donor'])})
    out['editionCars'] = eds
    out['tags'] = dict(Counter(m['tag'] for m in MODELS.values()))
    return out


def fill_plan(b, models=None, unseen=False):
    """The "own every vehicle" request the game can hold: {'add': [{'model': hex}, ...], 'left': n, 'skipped': [...]} for
    apply(), listing the catalogue's models the save doesn't own, up to the free garage spots (the first free spot of
    each is picked by apply) and the phone's 40-vehicle limit. Models with a donor record come first (they are the cars
    the game can deliver), then the garage_seen models without one (added without a record, as a car never spawned), and
    with unseen=True the rest that no game-written garage shows. Edition cars, special vehicles and cars the save already
    owns are left out; models limits it to those hashes. Nothing is written: read the plan, then call apply() with it."""
    r = read(b)
    if r.get('problem'):
        raise fl.FeatureError(r['problem'])
    want = None if models is None else {_hexid(x, 'bad_request') for x in models}
    owned = {c['model'] for c in r['catalogue'] if c['owned']}
    room = min(r['freeSpots'], MAX_VEHICLES - len(r['vehicles']))
    ranked = []
    for c in r['catalogue']:
        mh = int(c['model'], 16)
        if c['owned'] or c['special'] or c['tag'] == 'edition' or (want is not None and mh not in want):
            continue
        if c['tag'] == 'garage_unseen' and not unseen:
            continue
        ranked.append((0 if c['donor'] and (c['donor']['source'] == 'native' or not c['donor']['upgrades']) else 1 if c['donor'] else 2, c['label'], c['model']))
    ranked.sort()
    picks = ranked[:max(0, room)]
    return {'add': [{'model': m} for _, _, m in picks], 'left': len(ranked) - len(picks), 'room': max(0, room),
            'withRecord': sum(1 for k, _, _ in picks if k < 2), 'owned': len(owned)}
