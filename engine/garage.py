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
    game writes none for the garages the story gives (82398b06, 72254fb4, the stockyard, Vanessa's Del Rio Boulevard
    Garage 03a8c82a and the 1010 quest's Southside Storage 6a1e2fa5) or for edition garages.
  Adding a car to a garage spot (add):
  * the vehicles list (list 2, 19 columns): one row under the garage_0N row, at slotid_vehicle_<k>: ItemIds
    vehiclespec_<model>_base_spec_item, Quantities 1, not equipped, impound lot 0, ParkingSpots = SlotIds,
    SerialNumbers a fresh value no row or tracked vehicle has (never a configuration hash, which no game-written row
    uses), SaveKeys the record id (0 without a record), VehicleBitSets 32 with a record (PARKED_BITS, what the game
    writes for its own parked cars; RED TAG below) or 0 without one, Owners 0, Properties the property, RepairCosts 0,
    OriginalPresets the build's preset or 0, $0x953769aa true, LastRadioStations 0; Items (row << 4) | 2; signed and
    unsigned columns as the game writes them;
  * its child rows under it (main list): the five base wear rows (bodywork, engine, interior, wheels, tires at
    slotid_vmod_<model>_base_wear_<kind>, not equipped) for four-wheeled civilian road vehicles, and its trunk
    (vehicle_trunk_storage_<n> at slotid_trunk, not equipped) when every game-written row of the model has that size
    (garagedata.MODELS trunk); a police look of the Tempesta gets the rows of a game-made Tempesta instead (POLICE
    LOOK below), less its tracker row. No registration row: the game writes one only under edition cars (RED TAG below);
    no tracker row (TRACKERS below);
  * the record (Vehicles section 7e56d644): a complete garage-form vehicle record built from garagestock.STOCK (native
    stock part lists from the SaveRift catalog, or shared community builds), a police look (garagepolice) or a donor
    record of the same model from garagedata.DONORS, without any tracker word (TRACKERS below), written as {id,
    version 1, crc = zlib CRC-32 of the bytes, bytes}, with the plate the add names ("plate") or else Save Garage's own, "SAV  GAR" (see PLATES below), or none:
    SaveKey 0 when no build exists or none is asked for. A record built here carries a number in its bytes 24-25
    (_record_number), as every record the game wrote does; a donor record keeps the game's;
  * stats: ownednow.<model>_base_spec true (every owned model reads true in game-written saves; nothing is bought, so
    the purchase counters stay); the compendium lists the model when it doesn't yet (vehicles_compendium.py, with its
    page counters), and the 100% figure is worked out again.
  Adding an edition car (add with "edition": true; the GTA+ Elegy, the Ultimate Edition Dominator Buggy, the Vintage
  Vice City '55 Stanier): the row in vehicle_storage_exclusive at the car's own slot, ParkingSpots slotid_vehicle_0 and
  Properties its edition garage, its fixed serial, with its kit (slotid_vmod_<model>_base_kits), registration and trunk
  under it (GUIDs g+1, g+2, g+3, all equipped). Without a record it is the car before delivery (SaveKey 0,
  VehicleBitSets 0), exactly as the game writes it; with the donor record it is the delivered car (the game's bits
  and preset), and its edition garage is given with it when the save lacks it, as the game delivers them together.
  The GTA+ Elegy is added only with "experimental": true (edition_not_delivered; GTA+ ELEGY below says why).
  Changing a parked car's plate (plates; built on NexusRisen's pull request #38 and HelloMoon-1's pull request #41,
  written for this module): the 8 bytes of the record's plate TLV (tag 7) and the record's CRC-32, nothing else. Every
  one of the 839 records of the owner's game-written saves has exactly one plate TLV of 8 bytes. Only a car parked in
  a garage spot whose record is in the garage form (the plate TLV alone) is changed: that record holds the car's plate
  and keeps it from save to save (Chavos XS, '72 Tulip, Comet S2 through A1-A6). A street record (tags 2-9) swaps
  between the plate and the placeholder "BOB  RU" from one save to the next (the Baller ST-D, A2-A6), and a car the game
  parked while its street record held the placeholder keeps the placeholder in the garage form (the '80 Impaler,
  A5-A6): the save holds no plate for those. Since 1.51.0 (NeoK182: most cars showed no plate, and Customize didn't
  open a plate editor on the ones that did) both can be given a plate too, the same 8 bytes and CRC-32 written the same
  way, but not tested on a PS5 yet (read() says plateTested false): the game may pick its own plate for a placeholder
  car, and may swap a street record's plate for the placeholder again when it next saves. read() gives every car the
  plate its record holds (plate), whether it can be changed or not, and plateState: 'set', 'placeholder' or 'none' (no
  record yet: the game gives the car a plate when it first comes out). Edition cars, impounded cars, personal cars and
  the story cars of a safehouse's parking are left alone. The plate goes in as the game lays its plates out (PLATES).
  Removing a car (remove) is the exact inverse of adding one: only that car's own rows go -- its vehicle row and, under
  it, the parts the game (or an add) put there, its whole subtree -- together with its vehicle record. The main and
  vehicle lists lose exactly those rows; the Items array and ParentGuids are re-numbered and a ParentGuids entry no row
  points to any more is dropped (the garage the car stood in, once it is empty, the car's own row once its trunk is
  gone); every value that stays keeps the exact bytes the game wrote. Nothing else -- no stat, no compendium entry, no
  unlock, no ledger line -- is touched: the model stays "owned" and the 100% count unchanged even when its last car
  goes, so removing a car never lowers completion, and adding a car then removing it returns the inventory and the
  records to the original bytes (the stats and compendium the add touched stay as it left them). A car named by a
  record id it doesn't have, or a spot that holds no car, is a clean no-op.
  Removing a car outside the garages (pull request #86, NexusRisen): a phone-list car (under vehicle_storage_pool), a
  personal car, an impounded car or an edition car is named by its row GUID ("guid:<16 hex>"), as it has no spot and
  may have no record (SaveKey 0, or a SaveKey whose record is gone: nothing to drop then). The rows go as above; and
  where ScriptVehicleTracking (39f9d084) names the car's SerialNumber (the car a character drives or last drove), those
  entries go the way the game empties them (the K_TRACK_* constants say what each list is): out of the personal-vehicle,
  impound and world-position lists, -1 in the last-driven list, all zero in the one-entry lists. Tested on a PS5 by
  NexusRisen for phone-list and modded cars; the tracking forms are what 167 decrypted saves show, not PS5-tested yet.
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
    Items would pass money.ITEM_MAX as guns.py and items.py keep it (5,328), or, with a money.py that has no ITEM_MAX,
    4,095 less the 300 kept free. vehicle_limit: more than 40 vehicles (the phone lists 40; every vehicle row counts,
    impounded, stored and undelivered edition cars too, so it can refuse with spots free: the page says so up front since
    1.51.0, woodstret). parking_only: no free garage spot, only a story safehouse's parking, which needs experimental. no_free_spot, spot_taken, bad_spot,
    not_owned: the spot asked for. experimental_only: a story safehouse, story property, impound lot, unavailable
    garage or ambient spot without "experimental": true. unknown_model, unknown_property, no_edition_car, no_donor,
    bad_request. model_not_garageable: a per-car add of a non-edition "garage_unseen" model (aircraft, boat, train,
    military, emergency, industrial, off-road -- the game gives no story-mode way to own one, so it can't build the
    car's component subtree and the car spawns with no tyres and unregistered) without "experimental": true; the curated
    SPECIAL_VEHICLES keep their own opt-in path; a replacement model takes the same check. model_held_back: a model
    Save Garage no longer adds even with "experimental": true (HELD BACK below: the CR5013). no_parts_record: a non-edition car that would go in without a record
    (SaveKey 0: a model no save or stock build has a record for, like the Jugular, or an explicit "record": "none")
    without "experimental": true (CARS WITHOUT A RECORD below). edition_not_delivered: the GTA+ Elegy without
    "experimental": true (GTA+ ELEGY below). no_police_build: "police": true on a model with no police look (POLICE
    LOOK below). no_police_variant: a "variant" that isn't one of that model's police variants (POLICE VARIANTS below;
    since 1.51.0 a police look or variant needs no "experimental", nor does its model when it is garage_unseen).
    unknown_standout: a "standout" preset the catalogue doesn't have for that model; invalid_standout: a recipe that
    fails its checks; a standout without "experimental": true is experimental_only, and one without an indoor spot of
    an owned standard garage bad_spot (STANDOUT VEHICLES below). tracker_too_early, tracker_layout ("tracker": true, TRACKER REMOVAL below). untag (RED TAG below): stale_item, a record id no
    car has; read_only, a car with the tag that isn't one an editor added (or isn't parked, or is an edition car).
    untrack (REMOVE TRACKER below): stale_item, record_shared, read_only. mods (MODS below): mod_unknown_slot,
    mod_slot_twice, mod_unknown_part, mod_wrong_slot, mod_tracker, mod_no_stock, mod_slot_locked, mod_no_record.
    not_supported_yet: upgrades (engine, transmission, turbo, nitrous ...) and trunk sizes other than the model's own. Plates (PLATES above): plate_characters, a character other than A-Z, 0-9 and the spaces between the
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
    vehicle_active: a car named for removal is a character's only personal vehicle in ScriptVehicleTracking, or the
    only car with a world position there (no game-written save has either list empty): switch cars in the game first.

NOT SUPPORTED YET (not_supported_yet)
  Engine stages and other upgrades: turbo, transmission and nitrous have the same item id and record word across every
  vehicle class in the game-written saves and garagedata.DONORS (see UPGRADES below), so parked cars can take those three
  as experimental. Engine hashes differ between car models and bikes (and lower stages / brakes / suspension / KERS aren't
  mapped yet), so those stay not_supported_yet until one-purchase-at-a-time PS5 saves map them. Trunk sizes: each model's
  is fixed (2, 4 or 6) and the game sells no other, so only the size every game-written row of the model has is written.

CARS WITHOUT A RECORD (no_parts_record; 3 Dec 2026, the Discord "Jugular gifted" report)
  A car added with no record (SaveKey 0, VehicleBitSets 0) spawns on its brake discs with no wheels or tyres and sinks
  once it moves. Proven three ways: (1) the Jugular has no record anywhere -- no donor in any save (59 distinct
  decrypted saves read, owner, community, mega, 100%, Leonida), no SaveRift native or Neon Tide shared build -- so
  every Save Garage version since 1.37.0 has added it on this path, and nassct's screenshots of it (1 and 2 Dec 2026,
  before and after 1.40.2) show it without wheels each time; (2) 1.40.2 sent every garage_seen car down this path and
  the 1.41.1 PS5 test (NexusRisen, pull request #74) saw added cars without wheels, which 1.42.2's stock records fixed
  for the models that have one; (3) the game itself never writes it: across the owner's 15 game-only saves (A0-A6, B7)
  every owned non-edition car carries a record, and SaveKey 0 is only ever an edition car waiting for delivery.
  1.40.2's premise that the Jugular came out complete this way was a misreading: its first screenshot (1 Dec, 16:05)
  already shows it on its discs. So a car that would go in without a record is refused unless "experimental": true.
  The 13 garage_seen models with no build (Asterope GZ, Street Blazer, FAN-E, '85 Emperor, '78 Journey, Jugular,
  Sojourn, Nimbe, Ragno, '86 Rancher, '70 Reclaimer, '82 Ruiner, Transient) are flagged noRecord by read(). The Esskey
  left that list in 1.51.0: its build is the "Thicc Esskey" standout someasshole (the TwistIt handoff) confirmed on a
  PS5, which is the game's own Esskey configuration 5 part for part (tools/gen_garagestock_ps5.py).
  What would make one addable: a game-written save (not one an editor touched) with that model bought or delivered and
  PARKED in a garage spot, so its record is in the Vehicles section; gen_garagedata.py then takes it as a donor.
  The red "tagged" mark is a separate problem: RED TAG below.

RED TAG (Discord "Jugular gifted", 1 and 3 Dec 2026: "can't customize because of the tag"; 1.44.2)
  Reports: a car Save Garage added shows a red tag and can't be customised. Neon Tide's players report the same of the
  cars it adds ("cannot be modded or used at a gas station"). The game-written data was read again, column by column:
  the owner's 15 game-only saves (A0-A6, B7; 107 vehicle rows, 69 of them non-edition, 140 records), the owner's later
  game-written downloads (Leonida JB PS5 saves, 2 Dec; the SARC0006 garage slot the game re-saved after 1.38-1.41
  adds), with the stats (lifetimemoneyspent/numpurchased vehicleregistration, stolen.<model>, numpurchased.<model>,
  spendvehiclemods.<model>, nummods.<model>) and the checking ledger. Third-party saves only as weak support.
  PROVEN from game-written data:
  * Registering a car in the game writes no registration row. The owner registered two stolen cars (stats and ledger
    agree): the '80 Impaler between A3 and A4 (stolen.impaler6 1 -> 2, numpurchased.impaler6 0 -> 1, VEHICLE
    REGISTRATION COSTS 0 -> 1,050, a -1,050 checking entry) and the Allander between A5 and A6a (2,650). Neither got a
    row at slotid_registration; that row (item 0x1b0f3a0e) is under the three edition cars only, 38 of 38, and under
    0 of the 69 other vehicle rows. So the registration row 1.42.2 to 1.44.1 added "so the car spawns registered
    instead of red/WANTED" is not how the game registers a car, and Neon Tide found on a PS5 that the game keeps such
    rows but a gas station still won't serve the car (VEHICLE_BASICS, 0.5.17). No longer written (ADD_REGISTRATION_ROW).
  * VehicleBitSets 0x10 (TAG_BIT) is on 2 cars of the owner's, never on a bought, registered or story car: the Comet S2
    and the Baller ST-D, which the game gave Lucia and Jason together between A1 and A2 (GUIDs written together,
    0x402c01da and 0x402c020e; acquired stat 2395b4b5 set, stolen 0, numpurchased 0). Every other owned car parked in
    a garage carries 0x20 without 0x10: 32 (18 rows), or 32 with the transient 0x400/0x800/0x1000 bits a car out or at
    a shop has (two cars the game parked without owning them carry 0x2000 alone). 1.42.2 to 1.44.1 wrote 48 (0x30)
    for every added car with a record: the value SaveRift's generator and Neon Tide write, never the game's for a car
    it bought, registered or gave in the story.
  * No game-written vehicle row uses a configuration hash as its serial (0 of 69), and every record the game wrote has
    a nonzero number in its bytes 24-25 (140 of 140). 1.42.2 to 1.44.1 used the stock build's configuration as the
    serial and wrote 0 there.
  * ScriptVehicleTracking (39f9d084) holds no stolen or wanted state for a garage car: it keys only the cars out on the
    street by serial (position, repair cost, two flags that don't follow 0x10). No other per-vehicle field differs.
  INFERRED, not proven (needs a PS5): that 0x10 IS the red tag. For it: the Comet S2 kept 0x10 in every later save (to
    the 2 Dec downloads) and never had a single mod bought (spendvehiclemods.comet7 and nummods.comet7 stay 0) although
    from A4 on it has the value of the column Neon Tide calls ModShops ($0x3ac987de, V_IMPOUND here) that the modded
    Allander has; the Baller ST-D lost 0x10 between A3 and A4 and only then had its first mod bought ($90, A5); cars
    without it took mods (the Allander, $400). Against it: 1.38 to 1.41 wrote 32 and
    some red tags were reported then too (those versions also added cars without any record; the game re-saved such
    cars unchanged at 0 or 32 and never set 0x10 on them), and in the third-party 100% save cars with 0x10 had mods
    bought (when is not known). So 0x10 explains the tag on cars added by 1.42.2 to 1.44.1 at best, not every report.
  WHAT 1.44.2 DOES: new adds are written the game's way: VehicleBitSets 32, a fresh serial, a numbered record, no
    registration row. A repair ("untag") clears 0x10 on cars an editor added (a registration row under a non-edition
    car, or a record numbered 0: shapes no game-written car has, _untag_state), one number each, nothing else; a car
    the game itself marked (the Comet S2) is left alone. Experimental and not tested on a PS5. The test that settles
    it: clear the tag on one added car only, load the save, and see whether the mark goes and a mod shop takes it.

POLICE LOOK (add with "police": true; Neon Tide's method, GPL-3.0-or-later; garagepolice.py has the details)
  The patrol car's parts (light bar where it has one, markings, police parts) under the model's NORMAL spec, item and
  configuration, parked in a garage spot as any added car: offered for the Tempesta and the '19 Buffalo, the two
  models Neon Tide read a patrol car's part list for. Neon Tide tried this on a PS5: delivered, takes fuel, can be
  modded. Its other way, the police build (the record naming <model>_police_spec), was delivered and driven but takes
  no fuel and no mods, and its row item is a guess for most models, so it isn't offered. Tested by Save Garage on the
  owner's PS5 for both models (1.48.0): each arrives with the police look and can be fuelled (and was reported modded;
  a player's PS5 found a tracker on the '19 Buffalo: THE TRACKER below), so it no longer needs "experimental": true.
  A model without a police list is no_police_build. The game's own police models
  (Police Buffalo 48434af0, Police Lowline, Police Montagne, ...) have no record any save holds (noRecord), so they
  stay behind "experimental" as any car without one.

  The "Police Tempesta" and "Police '19 Buffalo" rows of the page (1.48.0) send exactly the add the PS5 test made
  ({"model", "spot", "record": "donor", "police": true}; 1.45/1.46 sent "experimental": true with it, which changes
  nothing written for a car in a garage spot): applied to the save the owner's 1.45.0 PS5 test was built from, the
  1.49.0 engine writes that test's police Tempesta and '19 Buffalo byte for byte, whole save included. Picked as
  the replacement for a parked car, 1.48.0 dropped the look and wrote the plain '19 Buffalo (Neon Tide's shared
  community build, not PS5-tested); a replacement takes "police": true too since 1.49.0.

  THE TRACKER (Discord, mr.moony_, 1.48.0/1.49.0: "the police buffalo says it has a tracker but its registered so i cant
  go into any workshop"; he did Randy's "¡Dale Mamba!" long before). 1.50.0's first answer, that a mod shop won't
  customise a police car at all, was a guess and is withdrawn. What the data shows: the '19 Buffalo's patrol list holds
  the integrated tracker word (0x3a402c7e), which every police '19 Buffalo Save Garage wrote up to 1.49.0 carried, and
  the police Tempesta got the advanced tracker row a game-made Tempesta has (its advanced word was always left out).
  So both carried a tracker of the kind a mod shop refuses (TRACKERS below); his report says the Mamba unlock didn't
  lift it on the Buffalo. Since 1.50.0 neither is written, and "untrack" takes it out of a police look already in a
  save (REMOVE TRACKER). Tested on the owner's PS5 (5 Dec 2026, the 1.50.0 build): a police '19 Buffalo added on a save
  before Randy's Mamba mission went into a mod shop with no tracker message, and so did the police '19 Buffalo and
  Tempesta of an end-of-story save once "untrack" took their trackers out. The owner's 1.45.0 PS5 test reported both
  cars modded; which mod shop or mod was tried isn't recorded.

POLICE VARIANTS (add with "police": true and "variant": "<key>"; 1.50.0. Since 1.51.0, the owner's decision, no longer
  only with "experimental": true: every police and emergency look in the Police & emergency section is added with
  Experimental off, its model's garage_unseen gate (model_not_garageable) lifted for a police add. The cards keep
  saying which a PS5 has shown, the trackers rule and every other check stay)
  The game's own police standouts, its "Law & Order" set (PROG_VEHICLES_UNIQUE_LAW), as police looks, from research
  data by someasshole (the TwistIt handoff), generated by tools/gen_policevariants.py into garagepolicevariants.py:
  the Enforcer Coquette (the Coquette D10, "the C8"), the Valiant Tempesta and the Alpha Bison (Bison 1800). The other
  two of the set, the Lacewing Maverick and the Cold Case L35P, are a helicopter and a boat, which no garage holds.
  A variant is named by its preset hash (joaat of the preset name; the generator checks it, the model, the police spec
  and the name in the game's own text), the value the game writes in a standout's row (V_PRESET).
  WHAT THE GAME WRITES FOR A STANDOUT (46 game-written saves on the development machine, 56 rows of 21 standouts): the
  row names the model's own item, a serial of its own and the preset in V_PRESET; the record names the recipe's
  variation as its spec and lists the recipe's parts, less what the player changed since (Vanessa's Growler, unchanged:
  the same 140 parts in the same order; the SaveRift native build of the Lacewing Maverick in garagestock is the
  recipe's 70 parts in its order). 261 of the 265 recipes with a known model use <model>_base_spec; the four police
  ones use <model>_police_spec.
  WHAT SAVE GARAGE WRITES: the police look's way (POLICE LOOK above), the one PS5-tested here: the model's NORMAL spec,
  item and class, the variant's parts, a fresh serial and record number, VehicleBitSets 32 and V_PRESET 0. Not the
  police spec, which Neon Tide's PS5 test says takes no fuel and no mods; and not the preset, as the game pairs that with
  the police spec and no save holds the preset over a base spec. The rows under it are the model's usual ones (the
  Tempesta's game-made rows, as for the Police Tempesta), less any tracker row. NO TRACKER: the marker 0x41c9fac3 and the
  tracker words are left out (the Enforcer Coquette's recipe has advanced_tracker 0xbcd8a25f, the Alpha Bison's
  integrated_tracker 0x3a402c7e; a mod shop refused cars with either on a PS5, per someasshole), and no
  vehiclemod_*_tracker row is written under a variant.
  EVIDENCE PER CAR: the Enforcer Coquette was tested on a PS5 by someasshole (one of ten standouts confirmed in the game,
  built TwistIt's way: the standout's record under a borrowed inventory id with a nickname). Save Garage's own form of
  the Enforcer Coquette and the Valiant Tempesta was tested on the owner's PS5 (5 Dec 2026): delivered and working
  ('ps5': 'savegarage'). The Alpha Bison is not tested on a PS5. The Valiant Tempesta shares 122 of its 126 parts
  with the patrol Tempesta a game-written save holds on the street (research_scratch/leonida: tempesta_police_spec, the
  Police Tempesta's 127 parts in its order with no tracker); its four own parts are its markings. Every police list
  of these has one roof light bar part (cmn_siren_roofbar1_01 on the Coquette and both Tempestas, cmn_siren_roofbar1_02
  on the patrol '19 Buffalo, cmn_siren_roofbar1_02_tinted_rb on the Alpha Bison): none is a slicktop.
  THE GAME'S POLICE AND EMERGENCY CONFIGURATIONS (1.50.0, from the game's own vehicle data; tools/gen_policevariants.py
  has the method): a police car on the street is a configuration (carvariation) of the civilian model whose light
  patterns are the siren ones. The three standouts are configurations too (Valiant Tempesta = Tempesta 3, Enforcer
  Coquette = Coquette D10 1, Alpha Bison = Bison 1800 31, part for part). 21 more of them are offered the same way,
  keyed by Save Garage's own id (joaat "<model>_emergency_config_<n>"), labelled with the game's name and configuration
  number: the Tempesta 22, the Bison 1800 18 and 21, the Stanier G2 6, 16, 17 and 18, the '19 Buffalo 3, 7 and 8, the
  Coquette D10 12, the Gauntlet Hellfire 14 and 15, the Landstalker XL 4, the '07 Buffalo 3, the '99 Stockade 10, the
  Ambulance 4 and the Pumper 0. SLICKTOPS (no roof light bar part; police cars only): the Tempesta 22 (it keeps the
  bare roof mount), the Bison 1800 21, the '19 Buffalo 7, the Gauntlet Hellfire 14 and the '07 Buffalo 3. Their parts
  are the configuration's in its order (named parts as joaat(<name>); the native stock builds in garagestock are a
  configuration's list less the marker, which the generator checks), less the marker and any tracker word (nine of
  them list one), and they get the model's usual rows less any tracker row, as the standouts do. Only models with a
  record under their base spec are offered (the Lowline, Granger, Police Riot, Blast, the second Ambulance and the
  boats aren't). Only the '19 Buffalo slicktop (configuration 7) is tested on a PS5 (the owner's, 5 Dec 2026: added
  by Save Garage, delivered and working), and none is one of the PS5-tested Police Tempesta or Police '19 Buffalo
  (those are a patrol car's list from a save, not a configuration).
  read() names a car a variant (policeVariant, its key) when its record names the model and holds 80% of the
  variant's own parts (the ones neither the civilian build nor the plain police look of the model has; of two that
  qualify, the one with more of them there), and marks it policeLook. A
  variant goes through TRACKERS and REMOVE TRACKER below like any added car: never written with a tracker, and a
  parked one that has one (another editor's, or the game's own on first build) can be cleared with "untrack".
  WHERE THE STANDOUT PICKER MEETS THIS (STANDOUT VEHICLES below): a police standout is offered here only. The
  picker's catalogue has no preset of garagepolicevariants.BY_PRESET or BY_KEY (its generator leaves the Valiant
  Tempesta out, and _standout_build refuses one), and tests/test_garage_police_variants.py checks that no preset is
  offered twice (standout.BY_PRESET among the tables).

STANDOUT VEHICLES (add with "standout": "<preset>", only with "experimental": true; pull request #92 by DKSus17, 1.51.0)
  The game's standout looks of ordinary cars, 54 of them, from DKSus17's research: standoutdata.py, generated by
  scripts/gen_standoutdata.py, keyed by (model, preset hash), with hashes only: the spec (joaat(<model>_base_spec)),
  the spec item, the preset the row keeps (V_PRESET: the preset, or 0), the parts in their order, the child rows
  (item, slot, equipped) and where each recipe came from (a story-mode collection, a Mall Rats donor save by drip.zk,
  SaveRift's native catalogue or XenoKing's car library), bound together by a CRC-32 the generator writes.
  _standout_build checks a recipe in full (the model's item and normal spec, every part and row a 32-bit hash, no
  slot twice, no reserved slot, a registration or trunk row only as the game writes one, the checksum) when _choice
  takes the add, so a bad recipe stops the request before anything is written (invalid_standout). It is written as
  a built record (_stock_record_raw: Save Garage's header, plate and footer, a fresh record number) with the recipe's
  rows under it, into a spot named explicitly ("<property>:<n>") of a standard garage the save already owns (bad_spot
  otherwise: no parking, no property given in the same edit, no first free spot). The same model with the same
  preset, spec and parts in the spot already makes the add a no-op; another car there is spot_taken.
  NO TRACKER (TRACKERS below): the generator takes the tracker words, the marker and any tracker row out of every
  recipe, as for every car Save Garage adds, _standout_build refuses a recipe that still has one, and _build and
  _record_raw_bytes keep their own checks. No police standout (above).
  PS5 (DKSus17's, firmware 14.40, reported on the pull request): all 55 of his variants (these 54 and the Valiant
  Tempesta) loaded, worked and stayed after a save and reload, added by his branch on the 1.44.0 and 1.45.0 writers
  (4 Dec 2026), with their trackers then. This form (1.51.0: without trackers) is tested offline only. He saw the
  Firebug Dominator grey with a closed hood (its reference is red, supercharged) and an orange tracker light on the
  Rocket Slamvan, whose recipe has no tracker part; both stay as they are.

HELD BACK (model_held_back; HELD_BACK)
  Models Save Garage no longer adds, with experimental or without, because a PS5 showed them breaking the game: the
  CR5013 (crane, Industrial, garage_unseen, so only ever added with experimental), which crashed the game when
  called (Discord, 1.48.0). Its record is the SaveRift native build of its own model (crane_base_spec, 55 parts, no
  child rows, no trunk) and none of the 88 saves on the development machine holds a CR5013, so nothing in the data
  shows the fault: the game itself never parks one. The other Industrial machines added from the same kind of build
  (Bulldozer, B3000 Excavator, Furrow TC 2350, '99 Fieldmaster) are untested and stay behind experimental. read()
  leaves held-back models out of the catalogue and marks a car of one already in the save (heldBack), which the
  Garage can remove.

TRACKER REMOVAL ("tracker": true; garagetracker.py has the details; experimental, PS5-tested 4 Dec 2026)
  The values Randy's optional mission "¡Dale Mamba!" (task e3d0f7e5) writes when it unlocks the removal of advanced
  trackers, so a mod shop customises a car with one (a car Save Garage added among them) before that mission: two
  unlock states, a bit of Randy's showroom contact and two content bools. Skipped when the save has the mission done;
  tracker_too_early before the showroom contact exists. Whether Randy offers the mission afterwards isn't known yet.
  read() gives its state under "tracker".

TRACKERS (1.50.0; someasshole's findings, tested on a PS5 by someasshole, checked here against our own data)
  What a tracker is in a save: a word in the record's parts, advanced_tracker (0xbcd8a25f; at a mod shop "won't service
  stolen vehicles with advanced trackers") or integrated_tracker (0x3a402c7e, the "standard tracker"), and on some cars
  one row under the car, vehiclemod_advanced_tracker (0x2650b00f) or vehiclemod_integrated_tracker (0x24532939) at
  slotid_vmod_<model>_base_tracker (each name joaat-verified). Tested on a PS5 by someasshole: taking out the word and
  the row made a mod shop accept the car, twice (a Schutzen, 2 Dec 2026, with other values changed in the same edit; a
  Schafter V12, 3 Dec, on the record the game wrote once the car had been ordered); swapping advanced for integrated
  only changed the refusal to "standard tracker". Also by someasshole: a short record (the garage form Save Garage
  writes) can get the game's own integrated tracker when the game first builds the car (a Schafter, 3 Dec), and a
  complete game-built record without a tracker came without one (4 Dec).
  What Save Garage wrote up to 1.49.0: 12 of the 56 garagedata donor records carry a tracker word (advanced: Tempesta,
  '64 Mamba GT, Vitello, '96 Infernus, Toros, Banshee, Zorrusso, Paragon; integrated: Baller, Contender, Bison 3800,
  Lowline), and 26 of the 237 garagestock builds the integrated one (the V-STR, Cavalcade XL, Landstalker XL and '50
  Hermes among them): 33 models in all went in with a tracker word. The police '19 Buffalo's patrol list holds the
  integrated word; the police Tempesta's list holds the advanced one, which OMITTED_PARTS always left out, but the
  Tempesta's game-made rows (garagepolice.mod_rows) include the advanced tracker row. That fits the reports: #95's
  Toros, Paragon, '96 Infernus and '50 Hermes, the Police '19 Buffalo (THE TRACKER above) and the V-STR "came with a
  tracker after being added". #95's Vigero ZX was written without one, which the game's own tracker on first build
  may explain.
  Our saves (36 decrypted, read again for 1.50.0): the tracker words are on cars Save Garage added that the game then
  saved (the owner's 1 and 2 Dec 2026 downloads, where those donors come from, and the 1.45.0 PS5 test's cars), with
  no tracker row under any of them, and on none of the owner's own bought or story cars (A0-A6, B7). In the 100% save
  (a player's, weak support) a Baller carries the integrated word and a Toros the advanced row with no word. No save holds the same build with and without a tracker, so that a car without one differs by
  exactly the word and the row rests on someasshole's PS5 tests, not on a pair of our saves.
  Since 1.50.0 (WRITE_TRACKERS off) an add or a replacement writes no tracker word (OMITTED_PARTS for a built record,
  _tracker_free for a donor; _record_raw_bytes refuses one) and no tracker row; the row's GUID is left unused, so the car
  is what 1.49.0 wrote less exactly its tracker (the 1.45.0 PS5 test's police cars with "untrack" applied are, section
  for section, what 1.50.0 writes). The police variants (POLICE VARIANTS above) are new in 1.50.0 and never carry one:
  their parts lose the tracker words (VARIANT_OMITTED: the Enforcer Coquette's advanced one, the Alpha Bison's
  integrated one) and no tracker row goes under them (the Valiant Tempesta's Tempesta rows lose theirs). Tested on the
  owner's PS5 (5 Dec 2026, the 1.50.0 build): a Toros, a V-STR and a Police '19 Buffalo added to a save from before
  Randy's Mamba mission (tracker removal not unlocked) each went into a mod shop with no tracker message. TRACKER
  REMOVAL above stays as it was.

REMOVE TRACKER ("untrack": [record id ...]; experimental, tested on the owner's PS5 on 5 Dec 2026)
  For a car already in a save: one an earlier version or another editor added, or one the game built with its own
  tracker (order it once and save, as someasshole did with the V12). Takes the tracker words out of the car's record
  (record_drop_words: the word list shortened, the lengths and the CRC worked out again, every other byte and TLV as
  it was) and its tracker row out from under it (spliced out as remove takes rows out), nothing else; the inventory and
  the records are checked against what they must be and read back (_apply_untrack). Only a car standing in a garage
  spot with a record of its own, as plates have it: read() gives each vehicle trackerKind ('advanced', 'integrated' or
  None), trackerEdit and trackerWhy (not_parked, no_record, shared or layout, _car_trackers). Refused: stale_item (no
  car has that record id), record_shared (two rows have it), read_only (a car whose tracker it doesn't take out). A
  car without a tracker is skipped, so applying the edit again changes nothing.
  PS5 test (5 Dec 2026): a Toros 1.49.0 added with its tracker, which a mod shop refused on 4 Dec before Randy's Mamba
  mission, went into a mod shop after "untrack"; so did the police '19 Buffalo and police Tempesta of an end-of-story
  save.

MODS ("mods": [{"key": record id, "set": {slot: part | null}}], and "mods": {slot: part | null} on an add; 1.51.0)
  EXPERIMENTAL, NOT TESTED ON A PS5: only with "experimental": true (experimental_only), and every page string says so.
  Changes the visible parts of a car parked in a garage spot (its record in the garage form, as plates have it) or of a
  car Add a car builds (a record is needed: mod_no_record): front and rear bumper, splitter, skirts, spoiler, diffuser,
  hood, intakes, exhaust, grille, bull bar, skid plate, snorkel, wings, mirrors, roof, roof rack and accessories, roof
  lights, aerials, towing, truck bed, rims and livery (garagemods.SLOTS; generated by tools/gen_garagemods.py from the
  game's vehicle data, its livery data and its item catalogue). Not the body shell, chassis, engine, brakes, interior,
  tyres, paint or the tracker.
  WHAT THE GAME WRITES WHEN A MOD IS BOUGHT (the owner's game-written saves, and 71 distinct decrypted saves read again
  for 1.51.0, editors' saves set apart):
  * the part goes in the car's record as one u32 word, joaat(<part name>) (vehicles.json's part hash). Between B7a and
    B7b (playthrough B, game only) the '70 Ganado (serial 1132238284) had 25 mods bought (nummods.ganado 2 -> 27,
    spendvehiclemods.ganado 100 -> 9,399): its front bumper ganado_bumf_01 (28e9a81b), rear bumper ganado_bumr_01
    (c0b35cbf), splitter ganado_splitter_01 (a6c5199d), hood fcd0f37d, exhaust d888195c, intakes 3f3539c7 and roof rack
    0723ab1a went into slots that held no word before (the stock state: the body's own part), and its rims rim_muscle_005
    (73c57f61) were replaced by 12f6d8ce;
  * a mod slot holds at most one word: of 183 distinct game-written records, no slot of the model's data holds two;
  * a row under the car for each bought part: the shop's item at slotid_vmod_<model>_base_<slot>, Quantity 1, not
    equipped. The item is the catalogue's for that part word (catalog_sp, table 0622eda3: item, part word, category,
    the slots it may be held in), and joaat('vehiclemod_' + part name) wherever the name is known (vehiclemod_
    ganado_bumf_01 = fbcf55c8, vehiclemod_impaler6_bumf_01 = 64b218ac, vehiclemod_rim_uni_10_suv_013 = ede91087, ...,
    the same rule as UPGRADES' nitrous and the tracker items). The Ganado got 39 such rows in B7b, each with the part's
    word in its record. Across the saves, every row of an editor slot under a game-made car names the word its record
    holds in that slot (411 of 411; the 11 that don't are cars an editor wrote: the 1.45.0 test's police Tempesta rows
    and one Toros);
  * when a slot's part changes, the old word and the old row go and the new word and a NEW row (a fresh GUID) come:
    91 of 91 row changes between saves of the same car (the same GUID), old word gone and new word there in every one;
  * the stats spendvehiclemods.<model> and nummods.<model> rise (the Baller ST-D's $90 respray, A4 -> A5; the
    Ganado above). Nothing is paid here, so they stay, as an add leaves the purchase counters;
  * a part in a slot without a row is what a configuration's part is (446 slot words in game-made records have none):
    a part the catalogue has no item for (most police liveries, such as the '19 Buffalo's 888559ca) is written as a
    word alone.
  WHAT SAVE GARAGE WRITES: per slot asked, the record's word swapped in place, added at the end (an empty slot) or taken
  out (null: the stock, only on a slot that some configuration of the model leaves empty, else mod_no_stock); the row
  of the slot taken out and a new one written for a part with an item (_mod_changes). Every other word, byte and row
  as it was; the CRC worked out again (record_set_words); the inventory and the records checked and read back
  (_apply_mods). A slot already as asked is skipped, so applying again changes nothing. Never a tracker word or a
  tracker row (mod_tracker; TRACKERS). On an add the build's words get the same change and the rows go under the car
  with its other rows (_mods_for_build).
  NOT KNOWN (why this is experimental): whether the game takes a part it didn't fit itself; other words the game may
  write with a part (the Ganado's 25 purchases changed about 90 words at once, paint and wheel words among them, so a
  one-part purchase was never isolated); whether a rim of another size needs its wheel-size row too.
  REFUSED: experimental_only, mod_unknown_slot (not an editor slot), mod_slot_twice (a slot named twice, by suffix or
  hash), mod_unknown_part (not a part of that slot of the model), mod_wrong_slot (the model has no such slot, or the
  part belongs to another), mod_tracker, mod_no_stock, mod_slot_locked (the save holds the slot twice), mod_no_record;
  for a parked car stale_item, record_shared and read_only as untrack has them.
  read(): per vehicle modEdit, modWhy and mods ({words, slots: {slot: {part, item, locked}}}); "mods": the editor's
  slots, the slots and options of the save's own models and the models Add a car offers (addModels); mod_catalogue
  (app.py /api/garage/mods) gives any model's.

GTA+ ELEGY (edition_not_delivered; GitHub issue #85, 2 Dec 2026, 1.43.7)
  An Elegy added to the GTA+ (Caledonia Boulevard / Crosstown) garage showed on the map as parked there, but the
  garage was empty and its one spot stayed taken. What the game-written saves prove: (1) the game writes this car in
  one of two states only: waiting for delivery (SaveKey 0, parked at a5e222d4 spot 0, and the garage NOT owned: 8
  files, all of the owner's playthrough B) or delivered (its record, bits 32, preset elegy_pv_preset1, the garage
  owned with unlock state 6, AND the delivery task 8c9379f4 "Collect your Venturas BLVD Elegy" (ft_gta_plus_garage)
  done in ScriptGameCompletion and Discovery: every one of the 41 files with it delivered, from 3 separate
  playthroughs); (2) the record the game builds for it names model 0x88093e1b, a GTA+ variant that is not one of the
  game's 334 vehicle models, unlike the other two edition cars, whose records name their own model; (3) no save holds
  the delivered Elegy at a5e222d4 (it is always where the player last parked it), while ordinary cars park in that
  garage fine (a Comet S2, a Vitello, a Thrax, all game-written). Save Garage writes neither the delivery task nor, of
  course, the GTA+ membership, so what it writes (the garage owned plus the Elegy at its spot 0, delivered or waiting)
  is a state no game-written save has. Inferred, not proven: the game only spawns the GTA+ variant through its own
  delivery for a GTA+ account, so the row reserves the spot and shows a map blip but no car appears. Kept behind
  "experimental": true until a PS5 shows otherwise; a car added this way is taken out by removing it by its spot
  ("a5e222d4:0"), which frees the spot. Writing the delivery task is not offered (paid content).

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
import gamenames
import garagedata as gd
import garagemods as gmods
import garagepolice as gp
import garagepolicevariants as gpv
import garagetracker as gt
import garagestock as gs
import money
import savedit
import standout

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
VEHICLE_STORAGE_PERSONAL, VEHICLE_STORAGE_POOL = J('vehicle_storage_personal'), 0xd74179c5
OWNER_JASON, OWNER_LUCIA = J('player_jason'), J('player_lucia')
OWNER_MAP = {'jason': OWNER_JASON, 'lucia': OWNER_LUCIA}
OWNER_LABEL = {0: 'Shared', OWNER_JASON: 'Jason', OWNER_LUCIA: 'Lucia'}
# ScriptVehicleTracking (39f9d084): $0x45a134ec wraps five lists that name a vehicle by its SerialNumber ($0xfc9de891).
# How the game itself empties each one (167 decrypted saves read, 3 Dec 2026; pull request #86): DROP lists lose the
# entry (0e889caa, the personal vehicles, holds 1 or 2 and never a 0 serial; e2508dec, the world positions, 1 to 5),
# 464def97 (1 to 3) drops it too unless it is the only one, which the game writes all zero; LAST_DRIVEN (7babc747, one
# per character, always 2) names no car with -1; ZEROED (dc7073fc, always 1) is all zero when it names none.
K_TRACK_WRAP, K_TRACK_SERIAL = '$0x45a134ec', '$0xfc9de891'
K_TRACK_PERSONAL, K_TRACK_IMPOUND, K_TRACK_ONE, K_TRACK_LAST, K_TRACK_WORLD = (
    '$0x0e889caa', '$0x464def97', '$0xdc7073fc', '$0x7babc747', '$0xe2508dec')
S_PROPERTY, S_AMBIENT, S_GARAGE = J('slotid_property'), J('slotid_garage_container_ambient'), J('slotid_garage')
S_TRUNK, S_REGISTRATION = J('slotid_trunk'), J('slotid_registration')
GARAGES = {J('garage_01'): 1, J('garage_02'): 2, J('garage_03'): 3}             # garage_0N has N spots
SPOT = [J('slotid_vehicle_%d' % k) for k in range(3)]
SPOT_INDEX = {h: k for k, h in enumerate(SPOT)}
SPOT_ORDER = {(1, False): (0,), (2, False): (1, 0), (3, False): (0, 1, 2), (1, True): (0,), (2, True): (0, 1), (3, True): (0, 1, 2)}
TRUNK_ITEM = {n: J('vehicle_trunk_storage_%d' % n) for n in (2, 4, 6)}
# VehicleBitSets (RED TAG in the module notes). PARKED_BITS: what the game writes for an owned car parked in a garage spot
# (every registered, bought or story car of the owner's game-only saves), and what an added car with a record gets.
# REGISTERED_BITS: what 1.42.2 to 1.44.1 wrote instead (32 | 16, the value Neon Tide and SaveRift's generator write); kept
# only to recognise those cars. TAG_BIT (0x10): set by the game on just two owned cars of the owner's saves, never
# bought or registered, the one that kept it never modded; the likeliest save-side form of the red tag (INFERRED).
PARKED_BITS = 32
REGISTERED_BITS = 48
TAG_BIT = 0x10
REGISTRATION_ITEM = 0x1b0f3a0e                           # item held in slotid_registration (eq=True) under the 3 edition cars
# 1.42.2 to 1.44.1 put a registration row under every added road vehicle. The game writes one only under the three edition
# cars (38 of 38 such rows in the owner's game-only saves, 0 of the other 69 vehicle rows), and registering a car in the
# game (paying VEHICLE REGISTRATION COSTS for a stolen one) writes none (RED TAG). Off: an added car gets the rows a
# game-made car of its kind has. Kept as a switch, with the code, in case a PS5 test shows otherwise.
ADD_REGISTRATION_ROW = False
WEAR_ROWS = (                                            # base wear items held under four-wheeled owned road vehicles (eq=False)
    ('bodywork', 0x7521f812),
    ('engine', 0xf976a238),
    ('interior', 0xd43ad209),
    ('wheels', 0x9b13bceb),
    ('tires', 0x7e417c7c),
)
NO_REG_CLASSES = frozenset({'Aircraft', 'Watercraft', 'Trains', 'Trailers'})
WEAR_CLASSES = frozenset({'Coupes', 'Muscle Cars', 'Pickups', 'SUVs', 'Sedans', 'Sports', 'Supercars', 'Vans', 'Off-Road Vehicles'})
# TRACKERS (module notes): a car's tracker is a word in its record's parts and, on some cars, one row under the car
# (vehiclemod_<kind>_tracker at slotid_vmod_<model>_base_tracker). Names joaat-verified (tests/test_garage_trackers.py).
ADVANCED_TRACKER, INTEGRATED_TRACKER = 0xbcd8a25f, 0x3a402c7e          # advanced_tracker, integrated_tracker
TRACKER_WORDS = {ADVANCED_TRACKER: 'advanced', INTEGRATED_TRACKER: 'integrated'}
TRACKER_ITEMS = {0x2650b00f: 'advanced', 0x24532939: 'integrated'}     # vehiclemod_advanced_tracker, vehiclemod_integrated_tracker
# 1.50.0: a car Save Garage adds or puts in as a replacement gets neither (TRACKERS). Kept as a switch, as
# ADD_REGISTRATION_ROW is, in case a PS5 test shows otherwise; the tests turn it on to compare with what 1.49.0 wrote.
WRITE_TRACKERS = False
# parts no record Save Garage builds carries: the non-spawnable marker, and the tracker words (TRACKERS)
OMITTED_PARTS = frozenset({0x41c9fac3}) | frozenset(TRACKER_WORDS)
# a police variant (POLICE VARIANTS) carries no tracker either: the tracker words, and the vehiclemod items in case a
# part list ever names them (TRACKERS)
VARIANT_OMITTED = OMITTED_PARTS | frozenset(TRACKER_ITEMS)
DEFAULT_FOOTER = 2                                       # fallback terminator footer when a save has no existing vehicle record
MAX_VEHICLES = 40
# The Items budget, as guns.py and items.py keep it: up to money.ITEM_MAX (5,328; see money.py for what it rests on)
# where money.py has it, else money.py's ITEM_LIMIT less the ITEM_RESERVE always left free. Past ITEM_LIMIT an
# inventory is over the usual size, not damaged.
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
SPECIAL_VEHICLES = (0x2ea68690, 0x65bca221, 0x6827cf72,   # rhino (Rhino Tank), firetruk2 (Pumper), stockade ('99 Stockade)
                    # big ground vehicles seen parked in a garage in a donor save; each has a native garagestock build, so it
                    # adds like the Rhino. PS5-confirmed: show in the ScooterBrothers app and are callable from it. Too large to
                    # drive out of a garage, so they must be retrieved via the app, not spawned in the garage.
                    0x5a9ec131, 0x49863e9c)              # Brigade, '20 Marshall
# Aircraft (LAZER b39b0ae6, Buzzard 2f03547b, Cargobob fcfcb68b, Police Maverick 1517d4d9) were tried too and DO NOT work from a
# car garage: the jet spawns inside the garage with no airspace and clips/glitches, and they never list in ScooterBrothers.
# They need an aircraft storage spot (airstrip/hangar/helipad) we don't place into yet, so they stay out until that exists.
SPECIAL_PS5_TESTED = frozenset({0x2ea68690, 0x5a9ec131, 0x49863e9c})   # Rhino Tank, Brigade, '20 Marshall — PS5-confirmed
# Models Save Garage no longer adds at all, not even with experimental (model_held_back; HELD BACK in the module notes),
# with the reason. read() leaves them out of the catalogue and flags a car of one already in the save (heldBack).
HELD_BACK = {
    # crane (CR5013, Industrial, garage_unseen): Discord, 1.48.0 (ongaudi): an added one crashed the game when first called,
    # came out once on the next call, then crashed every time after a restart. Its record is the SaveRift native stock
    # build of its own model (crane_base_spec, 55 parts, no child rows), no game-written save on this machine holds one
    # to compare, so no fault in the data shows; the game itself never parks one.
    J('crane'): 'crashed the game when called on a PS5 (1.48.0)',
}
# Edition cars added only with "experimental": true (edition_not_delivered). The GTA+ Elegy: on a PS5 one added to the
# GTA+ garage showed on the map but never in the garage, and its spot stayed taken (issue #85, GTA+ ELEGY in the module
# notes). Its record names the GTA+ variant model 0x88093e1b, which the game delivers itself (delivery task 8c9379f4).
# The Ultimate Edition Dominator Buggy and the Vintage Vice City '55 Stanier are left as they were: no report either
# way yet, and their records name their own catalogue models.
EDITION_EXPERIMENTAL = frozenset({J('elegy')})
# Edition cars whose edition garage is a one-spot garage for that car alone: the Ultimate Edition Dominator Buggy
# (Paradise Garage) and the Vintage Vice City '55 Stanier (Port Gellhorn Station Garage). Removing one drops its garage
# too, which holds nothing else, so it frees nothing useful (1.48.0); the page asks before it removes one.
EDITION_GARAGE_ONLY = frozenset({J('dominatorbuggy'), J('stanier55')})
UPGRADE_KEYS = {'upgrades', 'upgrade', 'engine', 'transmission', 'turbo', 'nitrous', 'boost', 'brakes', 'suspension',
                'armour', 'armor', 'stage', 'mods', 'kers'}
UPGRADE_KEYS_TOP = UPGRADE_KEYS - {'upgrades', 'mods'}             # 'mods': the mod editor (MODS)
UPGRADE_KEYS_ADD = UPGRADE_KEYS - {'mods'}
# Upgrades whose inventory item and record word are identical across every vehicle class (cars, SUVs, pickups, coupes,
# sports, supercars, bikes) in the game-written saves and garagedata.DONORS. Confirmed on a PS5.
UPGRADES = {
    'turbo': {'label': 'Turbo', 'slot': 'induction', 'category': 'Performance',
              'detail': 'Forced induction for stronger acceleration',
              'item': 0xd543d54b, 'word': 0x03b0dbd7},
    'transmission': {'label': 'Transmission', 'slot': 'transmission', 'category': 'Performance',
                     'detail': 'Upgraded gearbox for quicker shifts',
                     'item': 0xd82793df, 'word': 0x20d4dd0a},
    'nitrous': {'label': 'Nitrous', 'slot': 'boost', 'category': 'Performance',
                'detail': 'Nitrous oxide boost system',
                'item': J('vehiclemod_nitrous_boost_basic'),
                'word': J('nitrous_boost_basic')},
}
UPGRADE_ORDER = ('turbo', 'transmission', 'nitrous')
# Known GTA VI mod-shop slot suffixes (slotid_vmod_<model>_base_<slot>) surfaced read-only in the Customize panel
# when a parked car already holds a child row for them in inventory 0. Excludes trunk, registration, and UPGRADES.
INSTALLED_PART_SLOTS = (
    ('engine', 'Engine'),
    ('brakediscs', 'Brake discs'),
    ('exhaust', 'Exhaust'),
    ('intakes', 'Intakes'),
    ('body_kit', 'Body kit'),
    ('bumper_f', 'Front bumper'),
    ('bumper_r', 'Rear bumper'),
    ('bonnet', 'Hood'),
    ('bonnet_catches', 'Hood catches'),
    ('splitter', 'Splitter'),
    ('spoiler', 'Spoiler'),
    ('roof', 'Roof'),
    ('roof_attachments', 'Roof rack'),
    ('aerials', 'Aerial'),
    ('truckbed_accessories', 'Truck bed'),
    ('livery', 'Livery'),
    ('manufacturer_window_tints', 'Window tint'),
    ('light_tint_front', 'Headlight tint'),
    ('rims', 'Rims'),
    ('wheel_rim_size', 'Wheel size'),
    ('tyre_presets', 'Tyres'),
    ('tyres_sidewall_sticker', 'Tyre lettering'),
    ('seats', 'Seats'),
    ('steering', 'Steering wheel'),
    ('interior_shifter_head', 'Shifter'),
    ('plaques', 'Interior plaque'),
    ('paynspray_paint', 'Custom paint'),
    ('manufacturer_paint', 'Factory paint'),
)
_HEX = re.compile(r'(?:0x)?([0-9a-fA-F]{8})')
_SPOT = re.compile(r'(?:0x)?([0-9a-fA-F]{8})(?::(ambient))?(?::([0-9]))?')
_GUID = re.compile(r'guid:(?:0x)?([0-9a-fA-F]{16})')

MODELS = {m[1]: dict(zip(('name', 'hash', 'item', 'label', 'class', 'gameClass', 'tag', 'seen', 'trunk', 'edition', 'reason'), m))
          for m in gd.MODELS}
for _m in MODELS.values():                    # a label that is only the model name: the game's own name (gamenames.py, display)
    if (not _m['label'] or _m['label'] == _m['name']) and gamenames.vehicle(_m['hash']):
        _m['label'] = gamenames.vehicle(_m['hash'])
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
# the cars whose plate can be changed (_plates' why): parked in a garage spot with the plate in a garage-form record
# (None, PS5-tested), or (1.51.0, not tested on a PS5 yet) with the placeholder there (no_plate) or in a street-form
# record (street_record, whose plate the game may swap for the placeholder again when it next saves)
PLATE_EDIT = (None, 'no_plate', 'street_record')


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


def _tracked_serials(doc):
    """Non-zero SerialNumber values (u32) referenced in ScriptVehicleTracking (0x39f9d084)."""
    out = set()

    def walk(x):
        if isinstance(x, dict):
            sv = x.get(K_TRACK_SERIAL)
            if isinstance(sv, int) and not isinstance(sv, bool) and (sv & M32):
                out.add(sv & M32)
            for val in x.values():
                walk(val)
        elif isinstance(x, list):
            for val in x:
                walk(val)

    walk(doc)
    return out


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
        rec_by_id = {r[K_REC_ID] & M32: r for r in recs}
    except (KeyError, ValueError, TypeError, money.SaveError):
        raise fl.FeatureError('garage_layout')
    tracked, tracked_serials = set(), set()
    try:
        tdoc = json.loads(s.text(SEC_TRACK))
        _all_ints(tdoc, tracked)
        tracked_serials = _tracked_serials(tdoc)
    except (money.SaveError, ValueError, TypeError):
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
    return {'guids': used_guids, 'serials': serials, 'keys': keys, 'records': rec_by_id,
            'tracked': tracked, 'tracked_serials': tracked_serials, 'unlock': unlock}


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


def record_drop_words(raw, drop):
    """The record without the u32 words in `drop` in its tag-1 word list (the inverse of record_add_words), with the
    record length, the TLV-1 length, the word count and the CRC-32 worked out again: every other byte as it was, the
    TLVs after the words (the plate, and the street form's tags 2-9) moved up unchanged. (raw, crc) as it was when
    no such word is there. verify_failed for a record not in the known layout or a result that doesn't read back so."""
    words, tlvs = record_words(raw), record_tlvs(raw)
    if words is None or tlvs is None:
        raise fl.FeatureError('verify_failed')
    keep = [w for w in words if w not in drop]
    if len(keep) == len(words):
        return raw, zlib.crc32(raw) & M32
    cut = 4 * (len(words) - len(keep))
    out = bytearray(raw[:42]) + struct.pack('<%dI' % len(keep), *keep) + raw[42 + 4 * len(words):]
    struct.pack_into('<I', out, 0, len(out))
    struct.pack_into('<I', out, 30, 4 * len(keep) + 4)
    struct.pack_into('<I', out, 38, len(keep))
    res = bytes(out)
    t2 = record_tlvs(res)
    if record_words(res) != tuple(keep) or res[4:26] != raw[4:26] or t2 is None or len(t2) != len(tlvs) or \
            any((a[0], a[2], a[3], raw[a[1]:a[1] + a[2]]) != (b[0], b[2], b[3], res[b[1]:b[1] + b[2]]) or b[1] != a[1] - cut
                for a, b in zip(tlvs, t2)) or res[-12:] != raw[-12:]:
        raise fl.FeatureError('verify_failed')
    return res, zlib.crc32(res) & M32


def record_set_words(raw, words):
    """The record with its tag-1 word list replaced by `words` (MODS: a slot's word swapped in place, one added at the
    end, or one taken out), the record length, the TLV-1 length, the word count and the CRC-32 worked out again: every
    other byte as it was, the TLVs after the words (the plate, and the street form's tags 2-9) moved unchanged. (raw,
    crc) as it was when the list is the same. verify_failed for a record not in the known layout or a result that
    doesn't read back so."""
    old, tlvs = record_words(raw), record_tlvs(raw)
    words = tuple(w & M32 for w in words)
    if old is None or tlvs is None or len(words) > 0xffff:
        raise fl.FeatureError('verify_failed')
    if words == old:
        return raw, zlib.crc32(raw) & M32
    shift = 4 * (len(words) - len(old))
    out = bytearray(raw[:42]) + struct.pack('<%dI' % len(words), *words) + raw[42 + 4 * len(old):]
    struct.pack_into('<I', out, 0, len(out))
    struct.pack_into('<I', out, 30, 4 * len(words) + 4)
    struct.pack_into('<I', out, 38, len(words))
    res = bytes(out)
    t2 = record_tlvs(res)
    if record_words(res) != words or res[4:26] != raw[4:26] or t2 is None or len(t2) != len(tlvs) or \
            any((a[0], a[2], a[3], raw[a[1]:a[1] + a[2]]) != (b[0], b[2], b[3], res[b[1]:b[1] + b[2]]) or b[1] != a[1] + shift
                for a, b in zip(tlvs, t2)) or res[-12:] != raw[-12:]:
        raise fl.FeatureError('verify_failed')
    return res, zlib.crc32(res) & M32


def plate_text(b8):
    """A plate's 8 bytes as the game shows them (the padding off), or None for the placeholder and for bytes no plate has.
    Trailing NULs are padding, as the placeholder's is ("BOB  RU\\0")."""
    if b8.rstrip(b' \0') == PLACEHOLDER:
        return None
    b8 = b8.rstrip(b'\0').ljust(PLATE_LEN)
    if not _PLATE_BYTES.fullmatch(b8):
        return None
    return b8.decode('ascii').rstrip(' ') or None


def plate_state(b8):
    """'set' for a plate the record holds, 'placeholder' for the game's "BOB  RU" (it holds none: the game picks one when
    the car comes out), None for bytes no plate has."""
    if b8 is None:
        return None
    return 'placeholder' if b8.rstrip(b' \0') == PLACEHOLDER else 'set' if plate_text(b8) else None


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


def _record_model(raw):
    """The u32 model hash at offset 20 of a valid vehicle record, or None."""
    if raw is None or len(raw) < 24 or struct.unpack_from('<IIII', raw) != (len(raw), 0, 10, 1):
        return None
    return struct.unpack_from('<I', raw, 20)[0]


def _display_model(row, recs, rec_by_id):
    """(display model hash or None, is_modded, slot_model_label or None). When a modded vehicle stores a different
    catalogue model inside its 0x7e56d644 record than its inventory spec item (e.g. an aircraft in a civilian car
    slot), report the real record model and flag modded=True."""
    mh_inv = next((m['hash'] for m in MODELS.values() if m['item'] == row['item']), None)
    key = row['cols'][V_KEY] & M32
    mh_rec = None
    if key:
        hits = rec_by_id.get(key, [])
        if len(hits) == 1:
            mh_rec = _record_model(_record_raw(recs[hits[0]]))
    if mh_rec in MODELS and mh_rec != mh_inv:
        return mh_rec, True, (model_label(mh_inv) if mh_inv is not None else None)
    return mh_inv, False, None


def _plates(v, recs):
    """{row GUID: {key, index, plate, why, offset, old}} for every vehicle of inventory 0: the plate the save holds for
    a car parked in a garage spot (plate: its text, or None), and why it can't be changed (why: None when it can). why:
    no_record (SaveKey 0), not_parked (a personal, edition or impounded car, or a story car in a safehouse's parking),
    shared (its SaveKey is on another row too, or on no record or two), layout (the record isn't as the game writes one,
    or is another model's), street_record (the record holds more than the plate: the save swaps such a plate for the
    placeholder from one save to the next) or no_plate (the record holds the placeholder). state: 'set', 'placeholder'
    (plate_state) or 'none' (no record, or one that can't be read: the game gives the car a plate when it first comes
    out). plate is read for every car whose record can be read, editable or not, so the page shows each car's plate.
    A plate can be changed (PLATE_EDIT) when why is None (PS5-tested) or no_plate or street_record (1.51.0, not tested
    on a PS5 yet: tested False)."""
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
        car = {'key': fl.hexid(key) if key else None, 'index': None, 'plate': None, 'why': None, 'offset': None, 'old': None,
               'reverts': False, 'state': 'none', 'tested': True}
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
            # Read-only display plate for cars outside a garage (e.g. phone/personal cars), without enabling edits
            if refs[key] == 1 and len(by_id.get(key, [])) == 1:
                raw = _record_raw(recs[by_id[key][0]])
                p = record_plate(raw) if raw is not None else None
                if p is not None:
                    car['plate'], car['state'] = plate_text(p[2]), plate_state(p[2]) or 'none'
            continue
        if len(by_id.get(key, [])) == 1:          # shown even when it can't be changed (a shared key, another layout)
            p = record_plate(_record_raw(recs[by_id[key][0]]) or b'')
            if p is not None:
                car['plate'], car['state'] = plate_text(p[2]), plate_state(p[2]) or 'none'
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
        car['tested'] = car['why'] is None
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


def _installed_parts(model_name, kids):
    """Plain-English labels of other mod-shop slots already populated under a vehicle row (read-only)."""
    if not model_name or not kids:
        return []
    slots = {c['slot'] for c in kids}
    return [label for suffix, label in INSTALLED_PART_SLOTS
            if J('slotid_vmod_%s_base_%s' % (model_name, suffix)) in slots]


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


# ---------------------------------------------------------------- mods (MODS in the module notes; EXPERIMENTAL)
MODS_NOTE = ('Experimental, not tested on a PS5: changes the visible parts of a parked car (or of a car you add) the '
             'way the game writes a mod-shop purchase (the part in the car\'s record, the shop\'s item under the car). '
             'Back up your save first.')


def _mod_set(raw):
    """[(slot suffix, part word or None)] of a "set" (MODS): {slot: part} or [[slot, part], ...]; a slot by its suffix
    ("bumper_f") or its hash ("e7a4b1f5"), a part as 8 hex digits (or an int), None (null) for the model's stock.
    mod_unknown_slot: not a slot the editor offers; mod_slot_twice: a slot named twice; mod_unknown_part: a part that
    isn't a 32-bit hash; bad_request: nothing set, or another shape."""
    if isinstance(raw, dict):
        pairs = list(raw.items())
    elif isinstance(raw, list) and all(isinstance(x, list) and len(x) == 2 for x in raw):
        pairs = [tuple(x) for x in raw]
    else:
        raise fl.FeatureError('bad_request')
    if not pairs:
        raise fl.FeatureError('bad_request')
    by_hash = {fl.hexid(J(sl)): sl for sl in gmods.LABELS}
    out, seen = [], set()
    for slot, part in pairs:
        if not isinstance(slot, str):
            raise fl.FeatureError('mod_unknown_slot')
        low = slot.lower()
        low = low[2:] if low.startswith('0x') else low
        name = low if low in gmods.LABELS else by_hash.get(low)
        if name is None:
            raise fl.FeatureError('mod_unknown_slot')
        if name in seen:
            raise fl.FeatureError('mod_slot_twice')
        seen.add(name)
        out.append((name, None if part is None else _hexid(part, 'mod_unknown_part')))
    return out


def _check_mods(mh, pairs):
    """Refuse a set that the model can't take (MODS): mod_wrong_slot (the model has no such slot, or the part is one of
    its parts of another slot), mod_tracker (a tracker word or the marker, never written: TRACKERS), mod_unknown_part
    (not a part of that slot of the model), mod_no_stock (null on a slot every configuration of the model fills).
    Returns {slot: (word or None, item or 0)}."""
    sl = gmods.slots(mh)
    out = {}
    for slot, part in pairs:
        if slot not in sl:
            raise fl.FeatureError('mod_wrong_slot')
        if part is None:
            if not sl[slot]['nullable']:
                raise fl.FeatureError('mod_no_stock')
            out[slot] = (None, 0)
            continue
        if part in TRACKER_WORDS or part in TRACKER_ITEMS or part in OMITTED_PARTS:
            raise fl.FeatureError('mod_tracker')
        if part not in sl[slot]['options']:
            if any(part in d['options'] for d in sl.values()) or gmods.LOOSE_SLOT.get(part, slot) != slot:
                raise fl.FeatureError('mod_wrong_slot')
            raise fl.FeatureError('mod_unknown_part')
        item = gmods.ITEM.get(part, 0)
        assert part not in TRACKER_WORDS and item not in TRACKER_ITEMS
        out[slot] = (part, item)
    return out


def _slot_words(mh, words):
    """{slot: [the record's words in that slot]} for a model's mod slots (its options, or a shared shop part of the
    slot: gmods.LOOSE)."""
    out = {}
    for slot, d in gmods.slots(mh).items():
        opts = set(d['options'])
        out[slot] = [w for w in words if w in opts or gmods.LOOSE_SLOT.get(w) == slot]
    return out


def _car_mods(v, recs, cars=None):
    """{vehicle row GUID: state} of every vehicle's mods (MODS). state: key, index (the record's), model (hash or None),
    why (None when the mods can be changed, else not_parked, no_record, shared, street_record or layout as plates have
    it, or no_slots: a model the editor has no slots for), words (the record's words, or None) and slots: {slot:
    {'word': the slot's word or None (stock), 'words', 'rows': the rows under the car at slotid_vmod_<model>_base_<slot>,
    'slot': that slot id, 'locked': the slot holds two words or two rows, or a row with rows under it}}."""
    cars = _plates(v, recs) if cars is None else cars
    by_item = {m['item']: m for m in MODELS.values()}
    out = {}
    for r in v['vehicles']:
        car = cars.get(r['guid']) or {'key': None, 'index': None, 'why': 'layout'}
        m = by_item.get(r['item'])
        why = None if car['why'] in (None, 'no_plate') else car['why']
        st = {'key': car['key'], 'index': car['index'], 'model': m['hash'] if m else None, 'why': why, 'words': None,
              'slots': {}}
        out[r['guid']] = st
        if why is not None:
            continue
        raw = _record_raw(recs[car['index']])
        words = record_words(raw) if raw is not None else None
        if words is None or m is None or not m['name'] or _record_model(raw) != m['hash']:
            st['why'] = 'layout'
            continue
        if not gmods.slots(m['hash']):
            st['why'] = 'no_slots'
            continue
        st['words'] = list(words)
        kids = v['kids'].get(r['guid'], ())
        for slot, ws in _slot_words(m['hash'], words).items():
            sh = J('slotid_vmod_%s_base_%s' % (m['name'], slot))
            rows = [k for k in kids if k['slot'] == sh]
            locked = len(ws) > 1 or len(rows) > 1 or any(k['list'] != 1 or v['kids'].get(k['guid']) for k in rows)
            st['slots'][slot] = {'word': ws[0] if len(ws) == 1 else None, 'words': ws, 'rows': rows, 'slot': sh,
                                 'locked': locked}
    return out


def _mod_changes(st, want):
    """What setting `want` ({slot: (word or None, item or 0)}, _check_mods) on a car of state st (_car_mods) changes:
    (the record's new word list, rows to take out, rows to add as (item, slot id), [(slot, old word, new word)]). A
    slot's word is swapped in place, added at the end when the slot was empty, or taken out for the stock; the row the
    game keeps for a bought mod goes with it (a new row for a new item, as the game writes one; none for the stock or a
    part the shop has no item for). Nothing for a slot that is as asked already, so applying again changes nothing.
    mod_slot_locked: a slot the save holds twice."""
    words = list(st['words'])
    remove, add, changes = [], [], []
    for slot, (new, item) in want.items():
        ss = st['slots'][slot]
        if ss['locked']:
            raise fl.FeatureError('mod_slot_locked')
        old = ss['word']
        want_item = item if new is not None else 0
        have = ss['rows'][0] if ss['rows'] else None
        rows_ok = (have is None and not want_item) or (have is not None and have['item'] == want_item)
        if old == new and rows_ok:
            continue
        if old != new:
            if old is None:
                words.append(new)
            elif new is None:
                words.remove(old)
            else:
                words[words.index(old)] = new
        if not rows_ok:
            if have is not None:
                remove.append(have)
            if want_item:
                add.append((want_item, ss['slot']))
        changes.append((slot, old, new))
    if set(words) & set(TRACKER_WORDS) - set(st['words']) or any(i in TRACKER_ITEMS for i, _ in add):
        raise fl.FeatureError('verify_failed')          # TRACKERS: a mod edit never adds a tracker
    return words, remove, add, changes


def _plan_mods(req, v, state):
    """The parked cars whose mods to change: [{guid, row, state, words, remove, add, changes}]. Each is named by record
    id: stale_item (no car has it), record_shared (two rows have it), read_only (a car whose mods the editor can't
    change: state why); then _check_mods and _mod_changes. A car already as asked is skipped."""
    plan = []
    for e in req['mods']:
        hits = [r for r in v['vehicles'] if r['cols'][V_KEY] & M32 == e['key']]
        if not hits:
            raise fl.FeatureError('stale_item')
        if len(hits) != 1:
            raise fl.FeatureError('record_shared')
        r = hits[0]
        st = state[r['guid']]
        if st['why'] is not None:
            raise fl.FeatureError('read_only')
        want = _check_mods(st['model'], e['set'])
        words, remove, add, changes = _mod_changes(st, want)
        if changes:
            plan.append({'guid': r['guid'], 'row': r, 'state': st, 'words': words, 'remove': remove, 'add': add,
                         'changes': changes, 'want': want})
    return plan


def _apply_mods(b, req):
    """Change the mods of each parked car req['mods'] names (MODS in the module notes; EXPERIMENTAL): the rows of the
    changed slots taken out (spliced out as remove takes rows out), the new rows added under the car (fresh GUIDs, as
    the game writes a new row for a new item), and the record's word list set (record_set_words, the CRC worked out
    again, every other byte as it was). The inventory and the Vehicles section are each checked against what they must
    be, and the result is read back: each slot holds what was asked and the car's other rows and words are as they
    were. Returns (new bytes, log)."""
    s = fl.Save(b)
    t = s.text(SEC_INV)
    v = _view(t)
    try:
        recs = fl.payload(s.text(SEC_VEH), SEC_VEH)[K_RECORDS]
        if not isinstance(recs, list):
            raise ValueError
    except (KeyError, ValueError, TypeError, money.SaveError):
        raise fl.FeatureError('garage_layout')
    plan = _plan_mods(req, v, _car_mods(v, recs))
    if not plan:
        return b, []
    v0 = v
    removed = [k for p in plan for k in p['remove']]
    if removed:
        lay = _remove_layout(v, removed)
        t2 = _remove_inventory(t, v, lay)
        _verify_inventory(t2, v, _expected_after_remove(v, lay))
        s.set_text(SEC_INV, t2)
        t, v = t2, _view(t2)
    new_rows = [(p['guid'], item, slot) for p in plan for item, slot in p['add']]
    if new_rows:
        if len(v['items']) + len(new_rows) > ITEM_BUDGET:
            raise fl.FeatureError('item_limit')
        guids = _Guids(_context(s, v)['guids'], v['own_hi'])
        block = guids.block(len(new_rows))
        rows = [_main_row(g, pg, item, slot) for g, (pg, item, slot) in zip(block, new_rows)]
        t2, new_parents, items, main, veh = _write_inventory(t, v, rows)
        _verify_inventory(t2, v, _expected_inventory(v, main, veh, new_parents, items))
        s.set_text(SEC_INV, t2)
    vt = s.text(SEC_VEH)
    whole = fl.payload(vt, SEC_VEH)
    old = whole[K_RECORDS]
    sets = [{'index': p['state']['index'], 'words': p['words']} for p in plan if p['words'] != p['state']['words']]
    if sets:
        vt2, edited = _write_record_edits(vt, old, [], [], sets=sets)
        whole2 = fl.payload(vt2, SEC_VEH)
        expect = list(old)
        for idx, (raw_bytes, crc) in edited.items():
            expect[idx] = dict(old[idx], **{K_REC_CRC: _s32(crc) if old[idx][K_REC_CRC] < 0 else crc,
                                            K_REC_BYTES: {'$content': 'char_array', '$data': list(raw_bytes)}})
        if whole2[K_RECORDS] != expect or set(edited) != {x['index'] for x in sets} or \
                {k: x for k, x in whole2.items() if k != K_RECORDS} != {k: x for k, x in whole.items() if k != K_RECORDS}:
            raise fl.FeatureError('verify_failed')
        s.set_text(SEC_VEH, vt2)
    out = s.build()
    # read back: each car where it stood, every slot as asked, its other rows and words as they were, no tracker added
    s2 = fl.Save(out)
    v2 = _view(s2.text(SEC_INV))
    recs2 = fl.payload(s2.text(SEC_VEH), SEC_VEH)[K_RECORDS]
    after = _car_mods(v2, recs2)
    for p in plan:
        r, st = p['row'], p['state']
        r2, st2 = v2['by_guid'].get(r['guid']), after.get(r['guid'])
        gone = {k['guid'] for k in p['remove']}
        changed_slots = {x[0] for x in p['changes']}
        if r2 is None or st2 is None or st2['why'] is not None or list(st2['words']) != list(p['words']) or \
                {k: x for k, x in r2['cols'].items() if k != P} != {k: x for k, x in r['cols'].items() if k != P} or \
                r2['parent_guid'] != r['parent_guid']:
            raise fl.FeatureError('verify_failed')
        before_rows = sorted((k['guid'], k['item'], k['slot']) for k in v0['kids'].get(r['guid'], ()) if k['guid'] not in gone)
        after_rows = sorted((k['guid'], k['item'], k['slot']) for k in v2['kids'].get(r['guid'], ()))
        added = [x for x in after_rows if x not in before_rows]
        if sorted((i, sl) for _, i, sl in added) != sorted(p['add']) or [x for x in after_rows if x not in added] != before_rows \
                or any(i in TRACKER_ITEMS for _, i, _ in added):
            raise fl.FeatureError('verify_failed')
        for slot, (word, item) in p['want'].items():
            ss = st2['slots'][slot]
            if ss['word'] != word or (slot in changed_slots and
                                      [k['item'] for k in ss['rows']] != ([item] if word is not None and item else [])):
                raise fl.FeatureError('verify_failed')
        if set(st2['words']) & set(TRACKER_WORDS) - set(st['words']):
            raise fl.FeatureError('verify_failed')
    log = []
    for p in plan:
        r = p['row']
        cont = v0['by_guid'][v0['by_guid'][r['parent_guid']]['parent_guid']]
        mh = p['state']['model']
        log.append({'what': 'garage', 'step': 'mods', 'model': fl.hexid(mh), 'key': p['state']['key'],
                    'label': 'Mods (experimental): %s (%s, spot %d)' % (
                        model_label(mh), property_label(v0['by_guid'][cont['parent_guid']]['item']), SPOT_INDEX[r['slot']] + 1),
                    'from': ', '.join('%s %s' % (gmods.LABELS[sl], fl.hexid(o) if o is not None else 'stock') for sl, o, _ in p['changes']),
                    'to': ', '.join('%s %s' % (gmods.LABELS[sl], fl.hexid(n) if n is not None else 'stock') for sl, _, n in p['changes']),
                    'mods': {sl: fl.hexid(n) if n is not None else None for sl, _, n in p['changes']},
                    'rows': {'added': len(p['add']), 'removed': len(p['remove'])}, 'experimental': True, 'tested': False})
    return out, log


def _mods_view(st):
    """read()'s view of a car's mods (_car_mods state): {'words': the record's words less tracker words, 'slots': {slot:
    {'part': hex or None (stock), 'item': the row's item hex or None, 'locked': bool}}}; None when they can't be
    changed."""
    if not st or st['why'] is not None:
        return None
    return {'words': [fl.hexid(w) for w in st['words'] if w not in TRACKER_WORDS],
            'slots': {sl: {'part': fl.hexid(ss['word']) if ss['word'] is not None else None,
                           'item': fl.hexid(ss['rows'][0]['item']) if len(ss['rows']) == 1 else None,
                           'locked': ss['locked']} for sl, ss in st['slots'].items()}}


def _mod_catalogue(mh):
    """read()'s mod slots of a model (MODS): [{slot, hash, label, stock, options, nullable}] in the editor's order,
    parts as 8 hex digits."""
    return [{'slot': sl, 'hash': fl.hexid(J(sl)), 'label': gmods.LABELS[sl], 'stock': [fl.hexid(w) for w in d['stock']],
             'options': [fl.hexid(w) for w in d['options']], 'nullable': d['nullable']}
            for sl, d in gmods.slots(mh).items()]


def mod_catalogue(models):
    """The mod editor's catalogue (MODS; EXPERIMENTAL) for some models (hashes or hex): {experimental, tested, note,
    slots: [{slot, hash, label}] (every editor slot, in order), models: {model hex: _mod_catalogue}}; a model without mod
    slots or not known is left out."""
    out = {}
    for x in models:
        try:
            mh = _hexid(x, 'bad_request')
        except fl.FeatureError:
            continue
        if gmods.slots(mh):
            out[fl.hexid(mh)] = _mod_catalogue(mh)
    return {'experimental': True, 'tested': False, 'note': MODS_NOTE,
            'slots': [{'slot': sl, 'hash': fl.hexid(J(sl)), 'label': lab} for sl, lab in gmods.SLOTS], 'models': out}


def _build_words(d):
    """The part words of a build: a garagestock entry (or a police look) or a donor record."""
    if d.get('kind') == 'stock':
        b = bytes.fromhex(d['parts_hex'])
        return list(struct.unpack('<%dI' % (len(b) // 4), b))
    return list(record_words(bytes.fromhex(d['hex'])) or ())


def _mods_for_build(mh, d, pairs):
    """A build (a garagestock entry, a police look or a donor record) with the mods of an add set (MODS): the slot's
    word swapped, added or taken out as for a parked car, and the rows (item, slot id, False) the game keeps for the
    bought parts. (d itself, []) without mods. mod_slot_locked: the build holds a slot twice."""
    if not pairs:
        return d, []
    want = _check_mods(mh, pairs)
    name = MODELS[mh]['name']
    words = _build_words(d)
    st = {'words': words, 'slots': {}}
    for slot, ws in _slot_words(mh, words).items():
        st['slots'][slot] = {'word': ws[0] if len(ws) == 1 else None, 'words': ws, 'rows': [],
                             'slot': J('slotid_vmod_%s_base_%s' % (name, slot)), 'locked': len(ws) > 1}
    new, _remove, add, _changes = _mod_changes(st, want)
    if set(new) & set(TRACKER_WORDS):
        raise fl.FeatureError('verify_failed')          # TRACKERS: never written
    if d.get('kind') == 'stock':
        d2 = dict(d, parts_hex=struct.pack('<%dI' % len(new), *new).hex(), words=len(new),
                  bytes=d['bytes'] + 4 * (len(new) - len(words)))
    else:
        raw, crc = record_set_words(bytes.fromhex(d['hex']), new)
        d2 = dict(d, hex=raw.hex(), crc=crc, words=len(new), bytes=len(raw))
    return d2, [(item, slot, False) for item, slot in add]


def _owner_val(raw):
    """Parse a vehicle character owner ('jason', 'lucia', None/'' -> shared 0)."""
    if raw is None or raw == '':
        return 0
    if isinstance(raw, str) and raw.lower() in OWNER_MAP:
        return OWNER_MAP[raw.lower()]
    raise fl.FeatureError('bad_request')


def _parts_list(raw):
    """Parse a custom 3D configuration parts list (1..600 32-bit hashes); strips marker & tracker words."""
    if not isinstance(raw, list) or not 0 < len(raw) <= 600:
        raise fl.FeatureError('bad_request')
    out, seen = [], set()
    for x in raw:
        w = _hexid(x, 'bad_request')
        if not w or w in seen:
            continue
        seen.add(w)
        if w not in VARIANT_OMITTED:
            out.append(w)
    if not out:
        raise fl.FeatureError('bad_request')
    return tuple(out)


def _custom_parts_build(mh, parts):
    """Build a trackerless garage-form record on the model's normal base spec from a 3D configuration's part list."""
    m = MODELS.get(mh)
    if not m or not m['name'] or not parts:
        raise fl.FeatureError('bad_request')
    words = [p for p in parts if p not in VARIANT_OMITTED]
    if not words:
        raise fl.FeatureError('bad_request')
    return {'kind': 'stock', 'model': mh, 'spec': J(m['name'] + '_base_spec'), 'config': 0, 'preset': 0,
            'source': 'config_parts', 'words': len(words), 'bytes': 42 + 4 * len(words) + 12 + PLATE_LEN + 12,
            'upgrades': (), 'note': 'game configuration parts on the normal car',
            'parts_hex': struct.pack('<%dI' % len(words), *words).hex()}


def _plan_owners(req, v):
    """The cars whose V_OWNER (character registration: Jason, Lucia, or Shared 0) to update: [(row, old, new)]."""
    if not req['owners']:
        return []
    plan = []
    for e in req['owners']:
        if e['kind'] == 'guid':
            r = v['by_guid'].get(e['val'])
            if r is None or r['list'] != 2:
                raise fl.FeatureError('stale_item')
        else:
            hits = [x for x in v['vehicles'] if x['cols'][V_KEY] & M32 == e['val']]
            if not hits:
                raise fl.FeatureError('stale_item')
            if len(hits) != 1:
                raise fl.FeatureError('record_shared')
            r = hits[0]
        old = r['cols'][V_OWNER]
        new = _s32(e['owner'])
        if old != new:
            plan.append((r, old, new))
    return plan


def _write_owners(t, v, plan):
    """Update V_OWNER in place for each planned vehicle row, verifying every other row and column is unchanged."""
    k = b'"%s":' % K_VEH.encode()
    for r, old, new in plan:
        vs = t.index(k, money._main(t, 0)) + len(k)
        cols = {kk: a for kk, a, _z in fl.members(t, vs)}
        if tuple(cols) != VEH_COLUMNS:
            raise fl.FeatureError('garage_layout')
        t = fl.typed_set(t, cols[V_OWNER], r['pos'], _tok(old), _tok(new))
    v2 = _view(t)
    want = {r['guid']: new for r, _old, new in plan}
    if len(v2['rows']) != len(v['rows']):
        raise fl.FeatureError('verify_failed')
    for a, b in zip(v['rows'], v2['rows']):
        if a['list'] != b['list'] or a['guid'] != b['guid'] or a['parent_guid'] != b['parent_guid'] or a['item'] != b['item'] \
                or a['slot'] != b['slot']:
            raise fl.FeatureError('verify_failed')
        if a['list'] == 2:
            exp = dict(a['cols'], **({V_OWNER: want[a['guid']]} if a['guid'] in want else {}))
            if b['cols'] != exp:
                raise fl.FeatureError('verify_failed')
        elif (a['qty'], a['eq']) != (b['qty'], b['eq']):
            raise fl.FeatureError('verify_failed')
    if v2['items'] != v['items'] or v2['parents'] != v['parents']:
        raise fl.FeatureError('verify_failed')
    return t, v2


def _siren_spec(raw):
    """Parse a siren/light-bar customization dict: {'bar'?: 8-hex | None, 'markers'?: bool}."""
    if not isinstance(raw, dict) or not raw or set(raw) - {'bar', 'markers'}:
        raise fl.FeatureError('bad_request')
    out = {}
    if 'bar' in raw:
        b = raw['bar']
        if b is None or b == '':
            out['bar'] = None
        else:
            bh = _hexid(b, 'bad_request')
            if bh not in gp.ROOF_BAR_BY_HASH:
                raise fl.FeatureError('unknown_siren_bar')
            out['bar'] = bh
    if 'markers' in raw:
        if not isinstance(raw['markers'], bool):
            raise fl.FeatureError('bad_request')
        out['markers'] = raw['markers']
    return out


def _siren_words(words, spec):
    """Apply a siren/light-bar spec ({'bar'?, 'markers'?}) to a record's part-word list, preserving order and never
    writing a tracker word."""
    new = list(words)
    if 'bar' in spec:
        idx = next((i for i, w in enumerate(new) if w in gp.ROOF_BAR_BY_HASH), None)
        new = [w for w in new if w not in gp.ROOF_BAR_BY_HASH]
        if spec['bar'] is not None:
            if idx is not None and idx <= len(new):
                new.insert(idx, spec['bar'])
            else:
                new.append(spec['bar'])
    if 'markers' in spec:
        if spec['markers']:
            for pm in gp.POLICE_MARKERS:
                if pm not in new:
                    new.append(pm)
        else:
            new = [w for w in new if w not in gp.POLICE_MARKERS]
    if set(new) & set(TRACKER_WORDS) - set(words):
        raise fl.FeatureError('verify_failed')
    return new


def _siren_for_build(d, spec):
    """Apply a siren/light-bar spec to an added car's build record (stock/police build or donor record)."""
    if not spec:
        return d
    words = _build_words(d)
    new = _siren_words(words, spec)
    if new == words:
        return d
    if set(new) & set(TRACKER_WORDS):
        raise fl.FeatureError('verify_failed')
    if d.get('kind') == 'stock':
        return dict(d, parts_hex=struct.pack('<%dI' % len(new), *new).hex(), words=len(new),
                    bytes=d['bytes'] + 4 * (len(new) - len(words)))
    raw, crc = record_set_words(bytes.fromhex(d['hex']), new)
    return dict(d, hex=raw.hex(), crc=crc, words=len(new), bytes=len(raw))


def _car_sirens(v, recs, cars=None):
    """{vehicle row GUID: state} for editing roof light bars and police markers on parked cars (EXPERIMENTAL)."""
    cars = _plates(v, recs) if cars is None else cars
    by_item = {m['item']: m for m in MODELS.values()}
    out = {}
    for r in v['vehicles']:
        car = cars.get(r['guid']) or {'key': None, 'index': None, 'why': 'layout'}
        m = by_item.get(r['item'])
        why = None if car['why'] in (None, 'no_plate') else car['why']
        st = {'key': car['key'], 'index': car['index'], 'model': m['hash'] if m else None, 'why': why, 'words': None,
              'bar': None, 'markers': False, 'police_model': bool(m and m['hash'] in gp.POLICE_MODEL_HASHES)}
        out[r['guid']] = st
        if why is not None:
            continue
        raw = _record_raw(recs[car['index']])
        words = record_words(raw) if raw is not None else None
        if words is None:
            st['why'] = 'layout'
            continue
        st['words'] = list(words)
        st['bar'] = next((w for w in words if w in gp.ROOF_BAR_BY_HASH), None)
        st['markers'] = set(gp.POLICE_MARKERS) <= set(words)
    return out


def _siren_view(st):
    """read()'s view of a parked car's roof light bar and police markers, or None when not editable."""
    if not st or st['why'] is not None:
        return None
    bar = st['bar']
    return {'bar': fl.hexid(bar) if bar is not None else None,
            'barName': gp.ROOF_BAR_BY_HASH[bar][0] if bar is not None else None,
            'barLabel': gp.ROOF_BAR_BY_HASH[bar][1] if bar is not None else None,
            'markers': st['markers'], 'policeModel': st['police_model']}


def _apply_sirens(b, req):
    """Apply roof light bar and police marker edits on parked cars in place (EXPERIMENTAL)."""
    s = fl.Save(b)
    v = _view(s.text(SEC_INV))
    vt = s.text(SEC_VEH)
    try:
        whole = fl.payload(vt, SEC_VEH)
        old = whole[K_RECORDS]
        if not isinstance(old, list):
            raise ValueError
    except (KeyError, ValueError, TypeError, money.SaveError):
        raise fl.FeatureError('garage_layout')
    state = _car_sirens(v, old)
    plan = []
    for e in req['sirens']:
        hits = [r for r in v['vehicles'] if r['cols'][V_KEY] & M32 == e['key']]
        if not hits:
            raise fl.FeatureError('stale_item')
        if len(hits) != 1:
            raise fl.FeatureError('record_shared')
        r = hits[0]
        st = state[r['guid']]
        if st['why'] is not None:
            raise fl.FeatureError('read_only')
        new_words = _siren_words(st['words'], e['spec'])
        if new_words != st['words']:
            plan.append({'guid': r['guid'], 'row': r, 'state': st, 'words': new_words, 'spec': e['spec']})
    if not plan:
        return b, []
    sets = [{'index': p['state']['index'], 'words': p['words']} for p in plan]
    vt2, edited = _write_record_edits(vt, old, [], [], sets=sets)
    whole2 = fl.payload(vt2, SEC_VEH)
    expect = list(old)
    for idx, (raw_bytes, crc) in edited.items():
        expect[idx] = dict(old[idx], **{K_REC_CRC: _s32(crc) if old[idx][K_REC_CRC] < 0 else crc,
                                        K_REC_BYTES: {'$content': 'char_array', '$data': list(raw_bytes)}})
    if whole2[K_RECORDS] != expect or set(edited) != {x['index'] for x in sets} or \
            {k: x for k, x in whole2.items() if k != K_RECORDS} != {k: x for k, x in whole.items() if k != K_RECORDS}:
        raise fl.FeatureError('verify_failed')
    s.set_text(SEC_VEH, vt2)
    out = s.build()
    s2 = fl.Save(out)
    v2 = _view(s2.text(SEC_INV))
    recs2 = fl.payload(s2.text(SEC_VEH), SEC_VEH)[K_RECORDS]
    after = _car_sirens(v2, recs2)
    for p in plan:
        st2 = after.get(p['guid'])
        if st2 is None or st2['why'] is not None or list(st2['words']) != list(p['words']):
            raise fl.FeatureError('verify_failed')
    log = []
    for p in plan:
        r, st = p['row'], p['state']
        cont = v['by_guid'][v['by_guid'][r['parent_guid']]['parent_guid']]
        mh = st['model']
        old_bar = gp.ROOF_BAR_BY_HASH[st['bar']][1] if st['bar'] in gp.ROOF_BAR_BY_HASH else 'None'
        new_bar_h = next((w for w in p['words'] if w in gp.ROOF_BAR_BY_HASH), None)
        new_bar = gp.ROOF_BAR_BY_HASH[new_bar_h][1] if new_bar_h in gp.ROOF_BAR_BY_HASH else 'None'
        log.append({'what': 'garage', 'step': 'sirens', 'model': fl.hexid(mh) if mh is not None else None,
                    'key': st['key'], 'experimental': True, 'tested': False,
                    'label': 'Lights & siren (experimental): %s (%s, spot %d)' % (
                        model_label(mh) if mh is not None else st['key'],
                        property_label(v['by_guid'][cont['parent_guid']]['item']), SPOT_INDEX[r['slot']] + 1),
                    'from': old_bar, 'to': new_bar})
    return out, log


def _write_record_edits(t, recs, plates, upgrades, drops=(), sets=()):
    """Apply plate changes, upgrade word appends, tracker word removals (drops: {'index', 'words'}, REMOVE TRACKER)
    and/or whole word lists (sets: {'index', 'words'}, MODS) in place to existing records in the Vehicles section."""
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
    for d in drops:
        by_idx.setdefault(d['index'], {})['drop'] = d
    for d in sets:
        by_idx.setdefault(d['index'], {})['set'] = d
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
        dr = todo.get('drop')
        if dr is not None:
            raw_bytes, crc = record_drop_words(raw_bytes, set(dr['words']))
        se = todo.get('set')
        if se is not None:
            raw_bytes, crc = record_set_words(raw_bytes, se['words'])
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
    """How a 'remove'/'replace' names the car to take out: a record id (its SaveKey, 8 hex or an int), a spot id a
    colon marks ("<property>:<spot>" or "<property>:ambient:<spot>", the id read() gives each spot, for a parked car
    that has no record), or a row GUID ("guid:<16 hex>", for any vehicle including phone/storage cars that have neither
    a garage spot nor a record). Returns ('key', record id), ('spot', (property, ambient, index)), or ('guid', u64);
    bad_request for anything else."""
    if isinstance(x, str):
        mg = _GUID.fullmatch(x)
        if mg:
            val = int(mg.group(1), 16)
            if not val:
                raise fl.FeatureError('bad_request')
            return 'guid', val
        if ':' in x:
            m = _SPOT.fullmatch(x)
            if not m or m.group(3) is None:                 # a spot id names its index
                raise fl.FeatureError('bad_request')
            return 'spot', (int(m.group(1), 16), bool(m.group(2)), int(m.group(3)))
    key = _hexid(x, 'bad_request')
    if not key:                                         # SaveKey 0 is "no record": name such a car by its spot or guid
        raise fl.FeatureError('bad_request')
    return 'key', key


def _target_id(kind, val):
    """A canonical string for a remove/replace target, so the same car named twice is one target."""
    if kind == 'spot':
        return _spot_id(*val)
    if kind == 'guid':
        return 'guid:%016x' % (val & M64)
    return fl.hexid(val)


def _choice(choice):
    if not isinstance(choice, dict):
        raise fl.FeatureError('bad_request')
    if set(choice) & UPGRADE_KEYS_TOP:
        raise fl.FeatureError('not_supported_yet')
    if set(choice) - {'add', 'properties', 'plates', 'upgrades', 'remove', 'replace', 'untag', 'untrack', 'tracker', 'experimental',
                      'autosave', 'mods', 'sirens', 'owners'}:
        raise fl.FeatureError('bad_request')
    # untrack: the record ids of parked cars whose tracker to take out (REMOVE TRACKER, _plan_untrack)
    untrack_raw = choice.get('untrack')
    untrack_raw = [] if untrack_raw is None else untrack_raw
    if not isinstance(untrack_raw, list):
        raise fl.FeatureError('bad_request')
    untrack = []
    for x in untrack_raw:
        key = _hexid(x, 'bad_request')
        if not key:
            raise fl.FeatureError('bad_request')
        if key not in untrack:
            untrack.append(key)
    tracker = choice.get('tracker', False)          # TRACKER REMOVAL: the values "¡Dale Mamba!" writes (garagetracker.py)
    if not isinstance(tracker, bool):
        raise fl.FeatureError('bad_request')
    # untag: "all", or the record ids of cars added by an editor whose VehicleBitSets carry TAG_BIT (_plan_untag)
    untag_raw = choice.get('untag')
    if untag_raw is None:
        untag = []
    elif untag_raw == 'all':
        untag = 'all'
    elif isinstance(untag_raw, list):
        untag = []
        for x in untag_raw:
            key = _hexid(x, 'bad_request')
            if not key:
                raise fl.FeatureError('bad_request')
            if key not in untag:
                untag.append(key)
    else:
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
    # mods: the visible mods of parked cars (MODS in the module notes), EXPERIMENTAL only
    mods_raw = choice.get('mods')
    mods_raw = [] if mods_raw is None else mods_raw
    if not isinstance(mods_raw, list):
        raise fl.FeatureError('bad_request')
    mods = []
    for x in mods_raw:
        if not isinstance(x, dict) or set(x) != {'key', 'set'}:
            raise fl.FeatureError('bad_request')
        key = _hexid(x['key'], 'bad_request')
        if not key or any(e['key'] == key for e in mods):
            raise fl.FeatureError('bad_request')
        mods.append({'key': key, 'set': _mod_set(x['set'])})
    if mods and not exp:
        raise fl.FeatureError('experimental_only')
    # sirens: roof light bar and police marker edits on parked cars (EXPERIMENTAL)
    sirens_raw = choice.get('sirens')
    sirens_raw = [] if sirens_raw is None else sirens_raw
    if not isinstance(sirens_raw, list):
        raise fl.FeatureError('bad_request')
    sirens = []
    for x in sirens_raw:
        if not isinstance(x, dict) or 'key' not in x or set(x) - {'key', 'bar', 'markers'}:
            raise fl.FeatureError('bad_request')
        key = _hexid(x['key'], 'bad_request')
        if not key or any(e['key'] == key for e in sirens):
            raise fl.FeatureError('bad_request')
        sirens.append({'key': key, 'spec': _siren_spec({k: v for k, v in x.items() if k != 'key'})})
    if sirens and not exp:
        raise fl.FeatureError('experimental_only')
    # owners: register parked/owned cars to Jason, Lucia, or Shared (V_OWNER)
    owners_raw = choice.get('owners')
    owners_raw = [] if owners_raw is None else owners_raw
    if not isinstance(owners_raw, list):
        raise fl.FeatureError('bad_request')
    owners, owner_seen = [], set()
    for x in owners_raw:
        if not isinstance(x, dict) or set(x) != {'key', 'owner'}:
            raise fl.FeatureError('bad_request')
        raw_k = x['key']
        if isinstance(raw_k, str) and _GUID.fullmatch(raw_k):
            kind, val = 'guid', int(_GUID.fullmatch(raw_k).group(1), 16)
            if not val:
                raise fl.FeatureError('bad_request')
            tid = 'guid:%016x' % (val & M64)
        else:
            kind, val = 'key', _hexid(raw_k, 'bad_request')
            if not val:
                raise fl.FeatureError('bad_request')
            tid = fl.hexid(val)
        if tid in owner_seen:
            raise fl.FeatureError('bad_request')
        owner_seen.add(tid)
        owners.append({'kind': kind, 'val': val, 'owner': _owner_val(x['owner'])})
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
        if set(a) & UPGRADE_KEYS_ADD:
            raise fl.FeatureError('not_supported_yet')
        if 'model' not in a or set(a) - {'model', 'spot', 'record', 'edition', 'trunk', 'plate', 'police', 'variant', 'standout', 'mods', 'siren', 'parts', 'owner'}:
            raise fl.FeatureError('bad_request')
        mh = _hexid(a['model'], 'bad_request')
        if mh not in MODELS:
            raise fl.FeatureError('unknown_model')
        if mh in HELD_BACK:
            raise fl.FeatureError('model_held_back')    # crashed the game on a PS5 (HELD BACK), even with experimental
        edition = a.get('edition', False)
        record = a.get('record', 'auto')
        spot = a.get('spot')
        trunk = a.get('trunk')
        plate = plate_bytes(a['plate']) if a.get('plate') is not None else None
        if not isinstance(edition, bool) or record not in ('auto', 'donor', 'none') or not (spot is None or isinstance(spot, str)):
            raise fl.FeatureError('bad_request')
        if trunk is not None and (isinstance(trunk, bool) or not isinstance(trunk, int)):
            raise fl.FeatureError('bad_request')
        police = a.get('police', False)
        if not isinstance(police, bool):
            raise fl.FeatureError('bad_request')
        aparts = _parts_list(a['parts']) if a.get('parts') is not None else None
        if aparts is not None:
            if not exp:
                raise fl.FeatureError('experimental_only')
            if edition or record == 'none' or 'standout' in a or 'variant' in a or not MODELS[mh]['name']:
                raise fl.FeatureError('bad_request')
        aowner = _owner_val(a.get('owner'))
        variant = _variant_of(a, mh, police, exp)
        if police:
            # the police look (POLICE LOOK in the module notes): a patrol car's parts on the normal car, Neon Tide's
            # method; only for a model with a police list and a known normal spec, with its record (PS5-tested, 1.48.0)
            if edition or record == 'none':
                raise fl.FeatureError('bad_request')
            if variant is None and aparts is None and _police_build(mh) is None:
                raise fl.FeatureError('no_police_build')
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
        if not edition and MODELS[mh]['tag'] == 'garage_unseen' and mh not in SPECIAL_VEHICLES and not exp and not police:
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
        amods = _mod_set(a['mods']) if a.get('mods') is not None else []
        if amods:
            # the mods of an added car (MODS): EXPERIMENTAL, and only on a car that gets a record (the words go in it)
            if not exp:
                raise fl.FeatureError('experimental_only')
            if edition or record == 'none' or 'standout' in a:
                raise fl.FeatureError('bad_request')
            _check_mods(mh, amods)
        asiren = _siren_spec(a['siren']) if a.get('siren') is not None else None
        if asiren:
            if not exp:
                raise fl.FeatureError('experimental_only')
            if edition or record == 'none' or 'standout' in a:
                raise fl.FeatureError('bad_request')
        pick = {'model': mh, 'edition': edition, 'record': record, 'spot': spot, 'plate': plate, 'police': police,
                'variant': variant, 'mods': amods, 'siren': asiren, 'parts': aparts, 'owner': aowner}
        if 'standout' in a:
            # a Standout Vehicle (STANDOUT VEHICLES in the module notes): its generated recipe, checked here, before
            # anything in the request is written
            if not exp:
                raise fl.FeatureError('experimental_only')
            if edition or police or variant is not None or record == 'none' or trunk is not None:
                raise fl.FeatureError('bad_request')
            if spot is None or spot[1] or spot[2] is None:
                raise fl.FeatureError('bad_spot')
            preset = _hexid(a['standout'], 'bad_request')
            recipe = standout.RECIPES.get((mh, preset))
            if recipe is None:
                raise fl.FeatureError('unknown_standout')
            pick.update(standout=_standout_build(mh, preset, recipe), record='donor')
            if plate is None and (mh, preset) in standout.PLATES:
                pick['plate'] = plate_bytes(standout.PLATES[mh, preset])
        out.append(pick)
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
        if not isinstance(x, dict) or 'key' not in x or 'model' not in x or set(x) - {'key', 'model', 'record', 'plate', 'police', 'variant'}:
            raise fl.FeatureError('bad_request')
        kind, val = _remove_ident(x['key'])
        tid = _target_id(kind, val)
        if tid in tids:
            raise fl.FeatureError('bad_request')          # the same car removed and replaced, or replaced twice
        tids.add(tid)
        mh = _hexid(x['model'], 'bad_request')
        if mh not in MODELS:
            raise fl.FeatureError('unknown_model')
        if mh in HELD_BACK:
            raise fl.FeatureError('model_held_back')
        rec = x.get('record', 'auto')
        police = x.get('police', False)
        if rec not in ('auto', 'donor', 'none') or not isinstance(police, bool) or (police and rec == 'none'):
            raise fl.FeatureError('bad_request')
        # the replacement goes through the add path, with the add's checks: the police look (the "Police '19 Buffalo"
        # and "Police Tempesta" rows, 1.49.0: 1.48.0 dropped the look here and wrote the plain car) and the models only
        # experimental adds
        variant = _variant_of(x, mh, police, exp)
        if police and variant is None and _police_build(mh) is None:
            raise fl.FeatureError('no_police_build')
        if MODELS[mh]['tag'] == 'garage_unseen' and mh not in SPECIAL_VEHICLES and not exp and not police:
            raise fl.FeatureError('model_not_garageable')
        plate = plate_bytes(x['plate']) if x.get('plate') is not None else None
        replace.append({'tid': tid, 'target': {'kind': kind, 'val': val}, 'model': mh, 'record': rec, 'plate': plate,
                        'police': police, 'variant': variant})
    return {'add': out, 'give': gives, 'ledger': ledger, 'experimental': exp, 'autosave': autosave, 'plates': edits,
            'upgrades': upgrades, 'remove': remove, 'replace': replace, 'untag': untag, 'untrack': untrack, 'tracker': tracker,
            'mods': mods, 'sirens': sirens, 'owners': owners}


def _variant_of(a, mh, police, exp):
    """The police variant an add or replacement asks for (POLICE VARIANTS in the module notes), as its key, or
    None. It goes with "police": true, names one of that model's variants, and needs "experimental": true."""
    if 'variant' not in a:
        return None
    vh = _hexid(a['variant'], 'bad_request')
    if not vh or police is not True:
        raise fl.FeatureError('bad_request')
    if _police_build(mh, vh) is None:
        raise fl.FeatureError('no_police_variant')
    # 1.51.0, the owner's decision: every police and emergency look is added without "experimental" (the cards still
    # say which a PS5 has shown); exp stays in the signature for the callers
    return vh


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


def _vehicle_child_rows(mh, police=False, variant=None):
    """Child rows (item, slot, eq) a newly added non-edition garage vehicle carries under its vehicle row.

    A police look (police=True) of a model whose game-made rows are known (garagepolice.mod_rows: the Tempesta's, as Neon
    Tide read them from a Tempesta the game made) gets exactly those, trunk included. Any other car gets: the five base
    wear rows (eq=False) for four-wheeled civilian road vehicles whose model name is known (the game writes them under
    some of its own cars, the Comet S2 and the '70 Ganado among them), and the model's own trunk row (eq=False) when
    garagedata.MODELS records one. Bicycles, aircraft, watercraft, trains and trailers carry no wear rows.

    No registration row (ADD_REGISTRATION_ROW is off): the game writes one only under the three edition cars, and its own
    registration of a car adds none (RED TAG in the module notes). 1.42.2 to 1.44.1 wrote one (item 0x1b0f3a0e at
    slotid_registration, eq=True) under every motorised road vehicle on the untested belief that it stops the red tag.

    These are the rows a game-made car has: the Tempesta's include its tracker row (vehiclemod_advanced_tracker), which
    _build leaves out (TRACKERS in the module notes); _written_child_rows gives the rows actually written.

    A police variant (POLICE VARIANTS) gets the same rows as the model's police look, or as the plain car where it has
    none, less any tracker row (a vehiclemod_*_tracker item, or the model's slotid_vmod_<model>_base_tracker)."""
    if variant is not None:
        tslot = J('slotid_vmod_%s_base_tracker' % MODELS[mh]['name'])
        return [r for r in _vehicle_child_rows(mh, True) if r[0] not in gpv.TRACKER_ITEMS and r[1] != tslot]
    if police and gp.mod_rows(mh):
        return list(gp.mod_rows(mh))
    m = MODELS[mh]
    rows = []
    if m['class'] not in NO_REG_CLASSES and m['gameClass'] != 'VC_CYCLE':
        if ADD_REGISTRATION_ROW:
            rows.append((REGISTRATION_ITEM, S_REGISTRATION, True))
        if m['class'] in WEAR_CLASSES and m['name']:
            for kind, item in WEAR_ROWS:
                rows.append((item, J('slotid_vmod_%s_base_wear_%s' % (m['name'], kind)), False))
    trunk = m['trunk'] or None
    if trunk:
        rows.append((TRUNK_ITEM[trunk], S_TRUNK, False))
    return rows


def _written_child_rows(mh, police=False, variant=None):
    """The child rows _build writes under an added car: _vehicle_child_rows less any tracker row (TRACKERS)."""
    return [r for r in _vehicle_child_rows(mh, police, variant) if WRITE_TRACKERS or r[0] not in TRACKER_ITEMS]


def _donor(mh, edition):
    """The record source of a model (or of its edition car): a garagedata donor or a garagestock stock build, or None.
    Edition cars and curated SPECIAL_VEHICLES keep their garagedata donor (the PS5-confirmed Rhino route). For normal
    models, prefer a clean native stock build (garagestock.STOCK, source='native'), then a clean un-upgraded
    garagedata donor, then a shared community build, then an upgraded garagedata donor. Without its tracker words
    (_tracker_free; TRACKERS in the module notes)."""
    return _tracker_free(_donor_source(mh, edition))


def _donor_source(mh, edition):
    """_donor() before the tracker words are taken out: the garagedata or garagestock entry as it is."""
    if edition:
        return EDITIONS[mh]['donor']
    if mh in SPECIAL_VEHICLES:
        return gd.DONORS.get(mh) or gs.STOCK.get(mh)   # a curated donor (the Rhino route), else a native stock build
    stock = gs.STOCK.get(mh)
    donor = gd.DONORS.get(mh)
    if stock is not None and stock['source'] == 'native':
        return stock
    if donor is not None and not donor['upgrades']:
        return donor
    if stock is not None:
        return stock
    return donor


_TRACKER_FREE = {}


def _tracker_free(d):
    """A build as Save Garage writes it (TRACKERS in the module notes): a garagestock entry or a garagedata donor record
    without the tracker words, every other part, byte and field as it was, its 'words' and 'bytes' (and a donor's CRC)
    worked out again. The entry itself when it has none (most), or with WRITE_TRACKERS on. Static entries only, so the
    result is kept per entry."""
    if d is None or WRITE_TRACKERS:
        return d
    hit = _TRACKER_FREE.get(id(d))
    if hit is not None and hit[0] is d:
        return hit[1]
    if d.get('kind') == 'stock':
        b = bytes.fromhex(d['parts_hex'])
        words = struct.unpack('<%dI' % (len(b) // 4), b)
        keep = [w for w in words if w not in TRACKER_WORDS]
        out = d if len(keep) == len(words) else dict(d, parts_hex=struct.pack('<%dI' % len(keep), *keep).hex(),
                                                      words=len(keep), bytes=d['bytes'] - 4 * (len(words) - len(keep)))
    else:
        raw = bytes.fromhex(d['hex'])
        new, crc = record_drop_words(raw, TRACKER_WORDS)
        out = d if new == raw else dict(d, hex=new.hex(), crc=crc, words=len(record_words(new)), bytes=len(new))
    _TRACKER_FREE[id(d)] = (d, out)
    return out


def _police_build(mh, variant=None):
    """The police look of a model as a build _stock_record_raw takes (POLICE LOOK in the module notes): the model's NORMAL
    spec (its stock build's or donor record's, which is joaat(<model>_base_spec) for both models offered) and the patrol
    car's part list from garagepolice (Neon Tide's), less the parts no record Save Garage builds carries (OMITTED_PARTS).
    None for a model without a police list or without a known normal spec. 'config' 0: the car gets a serial of its own.
    With a variant (a key of garagepolicevariants, POLICE VARIANTS): that police standout's or configuration's parts instead, less
    the tracker words too (VARIANT_OMITTED), and still the normal spec and preset 0; None when it isn't the model's."""
    v = gpv.BY_KEY.get(variant) if variant is not None else None
    if variant is not None and (v is None or v['model'] != mh):
        return None
    parts = v['parts'] if v else gp.police_parts(mh)
    m = MODELS.get(mh)
    if not parts or not m or not m['name']:
        return None
    src = gs.STOCK.get(mh) or gd.DONORS.get(mh)
    spec = J(m['name'] + '_base_spec')
    pol_spec = J(m['name'] + '_police_spec')
    if src is None or src['spec'] & M32 not in (spec, pol_spec):
        return None
    if src['spec'] & M32 == pol_spec and m['item'] != J('vehiclespec_%s_base_spec_item' % m['name']):
        return None
    # with WRITE_TRACKERS on, what 1.49.0 left out of a police look: the marker and the advanced tracker, not the integrated
    # one; a variant (new in 1.50.0) never carries one
    words = [p for p in parts if p not in (VARIANT_OMITTED if v else {0x41c9fac3, ADVANCED_TRACKER} if WRITE_TRACKERS else OMITTED_PARTS)]
    return {'kind': 'stock', 'model': mh, 'spec': spec, 'config': 0, 'preset': 0, 'source': 'police_variant' if v else 'police',
            'words': len(words), 'bytes': 42 + 4 * len(words) + 12 + PLATE_LEN + 12, 'upgrades': (),
            'note': ('police look: the game\'s %s on the normal car (%s)' % (
                v['label'], 'someasshole\'s data' if v['preset'] is not None else 'the game\'s vehicle data')) if v else
            ('emergency look: native stock build on the normal car' if mh in gp.EMERGENCY_KINDS else
             'police look: a patrol car\'s parts on the normal car (%s)' % (
                 'street donor' if src['spec'] & M32 == pol_spec else 'Neon Tide')),
            'parts_hex': struct.pack('<%dI' % len(words), *words).hex()}


def _police_variant(row, recs, rec_by_id):
    """The police variant a vehicle row's record is (POLICE VARIANTS: 80% of the variant's own parts, under the model's
    own item), or None."""
    key = row['cols'][V_KEY] & M32
    hits = rec_by_id.get(key, []) if key else []
    if len(hits) != 1:
        return None
    raw = _record_raw(recs[hits[0]])
    mh = _record_model(raw)
    if mh is None or not gpv.of_model(mh) or MODELS.get(mh, {}).get('item') != row['item']:
        return None
    return gpv.named(mh, record_words(raw) or ())


def police_models():
    """The models the Garage adds with a police look: those _police_build can build, in catalogue order."""
    return [mh for mh in MODELS if _police_build(mh) is not None]


# POLICE AND EMERGENCY SECTION (1.51.0): the page's "Police & emergency" tab lists every look above, the two police looks
# ("Police Tempesta", "Police '19 Buffalo") and every police variant, as cards in groups. The adds are exactly the ones
# the rows of Add a car sent (police: true, record donor, and the variant key with experimental: true): nothing here
# changes what is written or refused. Groups: fire_ems (kind ambulance or fire), slicktop (a police car with no roof
# light bar part), sheriff_highway (a police look the game's data names for a sheriff's or highway patrol department:
# none does yet, the game's vehicle data names no department, so it is empty until one is known), police (the rest of
# the police cars) and other (any other kind).
POLICE_GROUPS = ('police', 'sheriff_highway', 'slicktop', 'fire_ems', 'other')
SHERIFF_HIGHWAY = frozenset()          # variant keys known to be a sheriff's or highway patrol look (none yet)
# the two police looks plus Brigade (identical 118-part native build to SPECIAL_PS5_TESTED), tested on the owner's PS5:
# 1.48.0, both arrive with the look and can be fuelled; 5 Dec 2026 (1.50.0), a trackerless Police '19 Buffalo delivered
# and went into a mod shop, and Remove tracker on a police Tempesta worked
POLICE_LOOK_PS5 = frozenset({0x1044926f, 0x36f2d2cf, 0x5a9ec131})


def _police_group(kind, slicktop, key=None):
    if kind in ('ambulance', 'fire'):
        return 'fire_ems'
    if kind != 'police':
        return 'other'
    if slicktop:
        return 'slicktop'
    return 'sheriff_highway' if key in SHERIFF_HIGHWAY else 'police'


def _closest_config(mh):
    """The game configuration a police look (Neon Tide's patrol list) matches best, by the share of parts it has with
    each police variant of the model (each is one of the game's configurations): (config, share) or (None, 0)."""
    have = set(gp.police_parts(mh) or ())
    best = (None, 0.0)
    for v in gpv.of_model(mh):
        p = set(v['parts'])
        share = len(have & p) / max(1, len(have | p))
        if share > best[1]:
            best = (v['config'], round(share, 3))
    return best


def police_looks():
    """The cards of the Police & emergency section: every look the Garage adds with "police": true, in groups (POLICE
    AND EMERGENCY SECTION in the module notes). Each card: id (the model for a police look, the variant key for a
    variant), model, variant (None for a police look), label, model label and name, config (the game's configuration
    number; for a police look the closest one, configExact False), kind, group, slicktop, roofBar (the roof light bar
    parts), tested (on a PS5), experimental (False for every look since 1.51.0, the owner's decision) and standout."""
    out = []
    bars = {gp._joaat(n): n for v in gpv.VARIANTS for n in v['roof_bar']}
    for mh in police_models():
        kind = gp.EMERGENCY_KINDS.get(mh, 'police')
        cfg, share = _closest_config(mh)
        roof = [bars[p] for p in gp.police_parts(mh) if p in bars]
        slick = kind == 'police' and not roof
        out.append({'id': fl.hexid(mh), 'model': fl.hexid(mh), 'variant': None,
                    'label': model_label(mh) if kind != 'police' else 'Police %s' % model_label(mh),
                    'modelLabel': model_label(mh), 'modelName': MODELS[mh]['name'], 'config': cfg, 'configExact': False,
                    'configShare': share, 'kind': kind, 'group': _police_group(kind, slick),
                    'slicktop': slick, 'roofBar': roof, 'tested': mh in POLICE_LOOK_PS5, 'experimental': False, 'standout': False})
    for v in gpv.VARIANTS:
        mh = v['model']
        if mh in HELD_BACK or _police_build(mh, v['key']) is None:
            continue
        out.append({'id': fl.hexid(v['key']), 'model': fl.hexid(mh), 'variant': fl.hexid(v['key']), 'label': v['label'],
                    'modelLabel': model_label(mh), 'modelName': v['model_name'], 'config': v['config'], 'configExact': True,
                    'configShare': 1.0, 'kind': v['kind'], 'group': _police_group(v['kind'], v['slicktop'], v['key']),
                    'slicktop': v['slicktop'], 'roofBar': list(v['roof_bar']), 'tested': v['ps5'] is not None,
                    'experimental': False, 'standout': v['preset'] is not None})
    return out


def _is_police_look(row, recs, rec_by_id):
    """True when a vehicle row's record is a police look (POLICE LOOK in the module notes): it names a model with a
    police list here, under that model's own spec item, and its parts hold every one of gp.POLICE_MARKERS, which no
    civilian build has. That is the car the "Police Tempesta" and "Police '19 Buffalo" rows add, in the garage form
    Save Garage writes or the street form the game writes once the car was driven (both read on the owner's saves)."""
    key = row['cols'][V_KEY] & M32
    hits = rec_by_id.get(key, []) if key else []
    if len(hits) != 1:
        return False
    raw = _record_raw(recs[hits[0]])
    mh = _record_model(raw)
    if mh is None or not gp.police_parts(mh) or MODELS.get(mh, {}).get('item') != row['item']:
        return False
    if mh in gp.EMERGENCY_KINDS:
        return True
    words = set(record_words(raw) or ())
    return all(p in words for p in gp.POLICE_MARKERS)


def _record_mode(a):
    """'donor' or 'none' for one add. An explicit 'donor' or 'none' is honoured as asked. For 'auto': an edition car
    gets none (the car before delivery, which the game delivers itself); a garage_seen civilian model gets 'donor'
    whenever a complete stock build (garagestock.STOCK) or donor record (garagedata.DONORS) exists so the game spawns
    it with all parts (wheels, tyres, doors, bodywork) instead of a stripped shell, falling back to 'none' only for
    the few models without a build (like the Jugular); garage_unseen and SPECIAL models get 'donor' when a native
    stock build or clean (un-upgraded) donor record exists (keeping the Rhino Tank's PS5-confirmed route). A
    non-edition 'none' is only written with experimental (no_parts_record, checked in _plan): see CARS WITHOUT A RECORD
    in the module notes."""
    if a.get('police') or a.get('standout') or a.get('parts'):
        return 'donor'                                  # a variant or custom config supplies its own record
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
        if a['model'] in EDITION_EXPERIMENTAL and not req['experimental']:
            # the GTA+ Elegy: the game delivers it itself (task 8c9379f4) and an added one stayed invisible in its
            # garage on a PS5, holding the spot (issue #85; GTA+ ELEGY in the module notes), so only on request
            raise fl.FeatureError('edition_not_delivered')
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
                # free spots left only in a story safehouse's parking, which takes a car only with experimental: say so
                # rather than "no free spot" (woodstret, 1.51.0: the page showed those spots as Free)
                if any((g['pid'], True, k) not in taken for g in garages if g['ambient']
                       for k in SPOT_ORDER[(g['capacity'], True)]):
                    raise fl.FeatureError('parking_only')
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
            if a.get('standout') and (g['kind'] != 'garage' or g['row'] is None):
                raise fl.FeatureError('bad_spot')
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
                    so = a.get('standout')
                    if so is None:
                        continue                        # the ordinary add treats the model as the identity
                    # a Standout Vehicle is the same one only with the same preset, spec and parts in their order
                    cols = here[0]['cols']
                    entry = ctx['records'].get(cols[V_KEY] & M32)
                    raw = _record_raw(entry) if entry else None
                    if (cols[V_PRESET] & M32 == so['preset'] and raw
                            and tuple(record_words(raw) or ()) == tuple(so['parts'])
                            and struct.unpack_from('<II', raw, 16) == (so['spec'], so['model'])):
                        continue
                raise fl.FeatureError('spot_taken')
            pick = (g, k)
        if mode == 'none' and not req['experimental']:
            # no record (SaveKey 0): a shape the game never writes for an owned car, which spawns on its brake discs with
            # no wheels (the Jugular, 1.40.2-1.43.7; CARS WITHOUT A RECORD in the module notes), so only on request. Checked
            # after the no-op cases above, so applying an experimental edit again without the flag still changes nothing.
            raise fl.FeatureError('no_parts_record')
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
        if len(hits) != 1 or car['why'] not in PLATE_EDIT:
            raise fl.FeatureError('read_only')
        if car['old'] == e['new']:
            continue                                    # that plate already: applying again changes nothing
        if (car['plate'] or '') != e['from']:           # the placeholder: read() shows no plate, so from is ''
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


def _record_numbers(s):
    """{record id: the number in its bytes 24-25} of every vehicle record of the save that is in the known layout."""
    try:
        recs = fl.payload(s.text(SEC_VEH), SEC_VEH)[K_RECORDS]
    except (KeyError, ValueError, TypeError, money.SaveError):
        return {}
    out = {}
    for rec in recs if isinstance(recs, list) else ():
        raw = _record_raw(rec)
        if raw is not None and record_tlvs(raw) is not None:
            out[rec[K_REC_ID] & M32] = struct.unpack_from('<H', raw, 24)[0]
    return out


def _untag_state(v, nums):
    """{vehicle row GUID: None (its tag can be cleared) or why not} for every vehicle row that carries TAG_BIT.

    Only a car an editor added is offered (RED TAG in the module notes): a non-edition car (not in
    vehicle_storage_exclusive) with a record, parked in a garage spot, that carries either a registration row under it
    (which the game writes only under the three edition cars, so 1.42.2 to 1.44.1 or Neon Tide wrote it) or a record whose
    bytes 24-25 are 0 (every record the game wrote has a number there; Save Garage's stock records before 1.44.2 and
    Neon Tide's did not). A car the game itself marked (the owner's Comet S2) is left alone: 'game'. Others: 'edition',
    'no_record', 'not_parked'."""
    out = {}
    for r in v['vehicles']:
        if not r['cols'][V_BITS] & TAG_BIT:
            continue
        par = v['by_guid'].get(r['parent_guid'])
        key = r['cols'][V_KEY] & M32
        kids = v['kids'].get(r['guid'], [])
        if par is v['exclusive']:
            out[r['guid']] = 'edition'
        elif not key:
            out[r['guid']] = 'no_record'
        elif par is None or par['slot'] != S_GARAGE or r['slot'] not in SPOT_INDEX:
            out[r['guid']] = 'not_parked'
        elif any(k['slot'] == S_REGISTRATION for k in kids) or nums.get(key) == 0:
            out[r['guid']] = None
        else:
            out[r['guid']] = 'game'
    return out


def _plan_untag(req, s, v):
    """The cars whose TAG_BIT to clear: [(row, old bits, new bits)]. "all" takes every car _untag_state offers; a list
    names cars by record id, each of which must be one of them (stale_item: no car has that record id; read_only: the
    car has the bit but isn't one Save Garage may clear). A named car without the bit is skipped, so applying the edit
    again changes nothing."""
    if not req['untag']:
        return []
    state = _untag_state(v, _record_numbers(s))
    if req['untag'] == 'all':
        rows = [r for r in v['vehicles'] if state.get(r['guid'], 'x') is None]
    else:
        rows = []
        for key in req['untag']:
            hits = [r for r in v['vehicles'] if r['cols'][V_KEY] & M32 == key]
            if not hits:
                raise fl.FeatureError('stale_item')
            if len(hits) != 1:
                raise fl.FeatureError('record_shared')
            r = hits[0]
            if r['guid'] not in state:
                continue                                # no tag bit: nothing to clear (applying again is a no-op)
            if state[r['guid']] is not None:
                raise fl.FeatureError('read_only')
            if r not in rows:
                rows.append(r)
    return [(r, r['cols'][V_BITS], r['cols'][V_BITS] & ~TAG_BIT) for r in rows]


def _write_untag(t, v, plan):
    """Clear TAG_BIT in the VehicleBitSets cell of each planned car, in place (one number each, nothing else), and check
    that the inventory reads back as before with exactly those cells changed."""
    k = b'"%s":' % K_VEH.encode()
    for r, old, new in plan:
        vs = t.index(k, money._main(t, 0)) + len(k)
        cols = {kk: a for kk, a, _z in fl.members(t, vs)}
        if tuple(cols) != VEH_COLUMNS:
            raise fl.FeatureError('garage_layout')
        t = fl.typed_set(t, cols[V_BITS], r['pos'], _tok(old), _tok(new))
    v2 = _view(t)
    want = {r['guid']: new for r, _old, new in plan}
    if len(v2['rows']) != len(v['rows']):
        raise fl.FeatureError('verify_failed')
    for a, b in zip(v['rows'], v2['rows']):
        if a['list'] != b['list'] or a['guid'] != b['guid'] or a['parent_guid'] != b['parent_guid'] or a['item'] != b['item'] \
                or a['slot'] != b['slot']:
            raise fl.FeatureError('verify_failed')
        if a['list'] == 2:
            exp = dict(a['cols'], **({V_BITS: want[a['guid']]} if a['guid'] in want else {}))
            if b['cols'] != exp:
                raise fl.FeatureError('verify_failed')
        elif (a['qty'], a['eq']) != (b['qty'], b['eq']):
            raise fl.FeatureError('verify_failed')
    if v2['items'] != v['items'] or v2['parents'] != v['parents']:
        raise fl.FeatureError('verify_failed')
    return t, v2


# ---------------------------------------------------------------- removing a tracker (REMOVE TRACKER)
def _car_trackers(v, recs):
    """{vehicle row GUID: state} for every vehicle of inventory 0 with a tracker (TRACKERS in the module notes): a
    tracker word in its record's parts (TRACKER_WORDS) or a tracker row under it (TRACKER_ITEMS). state: key (record
    id, or None), index (the record's index, or None), kind ('advanced' when either part is the advanced tracker, else
    'integrated'), words (the tracker words), rows (the tracker rows) and why: None when "untrack" can take it out,
    else not_parked (not standing in a garage spot: a personal, edition or impounded car, or a story car in a
    safehouse's parking, as plates have it), no_record (SaveKey 0), shared (its SaveKey is on another row too, or on no
    record or two) or layout (the record isn't as the game writes one or names another model, or a tracker row isn't a
    lone row at the model's slotid_vmod_<model>_base_tracker, or there are two)."""
    by_id = {}
    for i, rec in enumerate(recs):
        if isinstance(rec, dict) and isinstance(rec.get(K_REC_ID), int):
            by_id.setdefault(rec[K_REC_ID] & M32, []).append(i)
    refs = Counter()
    for inv in v['invs']:
        obj = (inv.get(K_VEH) or {}) if isinstance(inv, dict) else {}
        refs.update(x & M32 for x in (obj.get(V_KEY) or {}).get('$data', []) if isinstance(x, int) and x & M32)
    by_item = {m['item']: m for m in MODELS.values()}
    out = {}
    for r in v['vehicles']:
        key = r['cols'][V_KEY] & M32
        hits = by_id.get(key, []) if key else []
        raw = _record_raw(recs[hits[0]]) if len(hits) == 1 else None
        words = record_words(raw) if raw is not None else None
        tw = [w for w in words or () if w in TRACKER_WORDS]
        trows = [k for k in v['kids'].get(r['guid'], ()) if k['item'] in TRACKER_ITEMS]
        if not tw and not trows:
            continue
        kinds = {TRACKER_WORDS[w] for w in tw} | {TRACKER_ITEMS[k['item']] for k in trows}
        m = by_item.get(r['item'])
        par = v['by_guid'].get(r['parent_guid'])
        cont = v['by_guid'].get(par['parent_guid']) if par is not None and par['slot'] == S_GARAGE else None
        prop = v['by_guid'].get(cont['parent_guid']) if cont is not None else None
        if prop is None or cont['slot'] == S_AMBIENT or r['slot'] not in SPOT_INDEX or \
                PROPERTIES.get(prop['item'], {}).get('kind') == 'impound':
            why = 'not_parked'
        elif not key:
            why = 'no_record'
        elif refs[key] != 1 or len(hits) != 1:
            why = 'shared'
        elif words is None or m is None or not m['name'] or _record_model(raw) != m['hash'] or len(trows) > 1 or \
                any(k['list'] != 1 or k['slot'] != J('slotid_vmod_%s_base_tracker' % m['name']) or v['kids'].get(k['guid'])
                    for k in trows):
            why = 'layout'
        else:
            why = None
        out[r['guid']] = {'key': fl.hexid(key) if key else None, 'index': hits[0] if len(hits) == 1 else None,
                          'kind': 'advanced' if 'advanced' in kinds else 'integrated', 'words': tw, 'rows': trows, 'why': why}
    return out


def _plan_untrack(req, v, state):
    """The cars whose tracker to take out: [(row, state)]. Each is named by record id (stale_item: no car has it;
    record_shared: two rows have it; read_only: the car has a tracker that "untrack" doesn't take out, _car_trackers'
    why). A named car without a tracker is skipped, so applying the edit again changes nothing."""
    plan = []
    for key in req['untrack']:
        hits = [r for r in v['vehicles'] if r['cols'][V_KEY] & M32 == key]
        if not hits:
            raise fl.FeatureError('stale_item')
        if len(hits) != 1:
            raise fl.FeatureError('record_shared')
        st = state.get(hits[0]['guid'])
        if st is None:
            continue                                    # no tracker: nothing to take out (applying again is a no-op)
        if st['why'] is not None:
            raise fl.FeatureError('read_only')
        plan.append((hits[0], st))
    return plan


def _apply_untrack(b, req):
    """Take the tracker out of each car req['untrack'] names (REMOVE TRACKER in the module notes): its tracker row
    (spliced out of the main list as remove takes rows out, the Items and ParentGuids re-numbered) and the tracker word
    of its record (record_drop_words, the CRC worked out again), nothing else. The inventory and the Vehicles section
    are each checked against what they must be, and the result is read back: the cars stand where they stood with the
    same rows and the same parts, less exactly the tracker. Returns (new bytes, log)."""
    s = fl.Save(b)
    t = s.text(SEC_INV)
    v = _view(t)
    try:
        recs = fl.payload(s.text(SEC_VEH), SEC_VEH)[K_RECORDS]
        if not isinstance(recs, list):
            raise ValueError
    except (KeyError, ValueError, TypeError, money.SaveError):
        raise fl.FeatureError('garage_layout')
    plan = _plan_untrack(req, v, _car_trackers(v, recs))
    if not plan:
        return b, []
    removed = [k for _r, st in plan for k in st['rows']]
    if removed:
        lay = _remove_layout(v, removed)
        t2 = _remove_inventory(t, v, lay)
        _verify_inventory(t2, v, _expected_after_remove(v, lay))
        s.set_text(SEC_INV, t2)
    drops = [{'index': st['index'], 'words': st['words']} for _r, st in plan if st['words']]
    want_words = {}
    if drops:
        vt = s.text(SEC_VEH)
        whole = fl.payload(vt, SEC_VEH)
        old = whole[K_RECORDS]
        vt2, edited = _write_record_edits(vt, old, [], [], drops)
        whole2 = fl.payload(vt2, SEC_VEH)
        expect = list(old)
        for idx, (raw_bytes, crc) in edited.items():
            expect[idx] = dict(old[idx], **{K_REC_CRC: _s32(crc) if old[idx][K_REC_CRC] < 0 else crc,
                                            K_REC_BYTES: {'$content': 'char_array', '$data': list(raw_bytes)}})
        if whole2[K_RECORDS] != expect or set(edited) != {d['index'] for d in drops} or \
                {k: x for k, x in whole2.items() if k != K_RECORDS} != {k: x for k, x in whole.items() if k != K_RECORDS}:
            raise fl.FeatureError('verify_failed')
        s.set_text(SEC_VEH, vt2)
        for d in drops:
            want_words[d['index']] = [w for w in record_words(_record_raw(old[d['index']])) if w not in TRACKER_WORDS]
    out = s.build()
    # read back: each car where it stood, with its record and every other row and part, and no tracker left
    s2 = fl.Save(out)
    v2 = _view(s2.text(SEC_INV))
    recs2 = fl.payload(s2.text(SEC_VEH), SEC_VEH)[K_RECORDS]
    left = _car_trackers(v2, recs2)
    for r, st in plan:
        r2 = v2['by_guid'].get(r['guid'])
        gone = {k['guid'] for k in st['rows']}
        if r2 is None or {k: x for k, x in r2['cols'].items() if k != P} != {k: x for k, x in r['cols'].items() if k != P} or \
                r2['parent_guid'] != r['parent_guid'] or r['guid'] in left or \
                sorted((k['guid'], k['item'], k['slot']) for k in v2['kids'].get(r['guid'], ())) != \
                sorted((k['guid'], k['item'], k['slot']) for k in v['kids'].get(r['guid'], ()) if k['guid'] not in gone):
            raise fl.FeatureError('verify_failed')
        if st['index'] is not None and st['index'] in want_words:
            raw2 = _record_raw(recs2[st['index']])
            if raw2 is None or list(record_words(raw2)) != want_words[st['index']]:
                raise fl.FeatureError('verify_failed')
    log = []
    for r, st in plan:
        par = v['by_guid'][r['parent_guid']]
        cont = v['by_guid'][par['parent_guid']]
        mh = next((m['hash'] for m in MODELS.values() if m['item'] == r['item']), None)
        log.append({'what': 'garage', 'step': 'untrack', 'model': fl.hexid(mh) if mh is not None else None, 'key': st['key'],
                    'label': 'Tracker removed: %s (%s, spot %d)' % (model_label(mh) if mh is not None else fl.hexid(r['item']),
                                                                    property_label(v['by_guid'][cont['parent_guid']]['item']),
                                                                    SPOT_INDEX[r['slot']] + 1),
                    'from': st['kind'] + ' tracker', 'to': 'removed', 'words': len(st['words']), 'rows': len(st['rows']),
                    'experimental': True})
    return out, log


# ---------------------------------------------------------------- building the rows
def _main_row(guid, parent_guid, item, slot, qty=1, eq=False):
    return {'list': 1, 'guid': guid, 'parent_guid': parent_guid, G: guid, I: item & M32, S: slot & M32, Q: qty, F: eq}


def _vehicle_row(guid, parent_guid, item, slot, park, serial, key, bits, prop, preset, owner=0):
    return {'list': 2, 'guid': guid, 'parent_guid': parent_guid, G: guid, I: item & M32, S: slot & M32, Q: 1, F: False,
            V_IMPOUND: 0, V_PARK: _s32(park), V_SERIAL: _s32(serial), V_B3: 0, V_A5: 0, V_KEY: _s32(key), V_BITS: bits,
            V_OWNER: _s32(owner), V_PROP: _s32(prop), V_REPAIR: 0, V_PRESET: _s32(preset), V_X95: True, V_RADIO: 0}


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
                d = _donor(mh, True)
                records.append((key, d, a['plate']))
            rows.append(_vehicle_row(block[0], v['exclusive']['guid'], MODELS[mh]['item'], e['slot'], SPOT[0], e['serial'], key,
                                     e['delivered_bits'] if key else 0, e['garage'], e['delivered_preset'] if key else 0))
            rows.append(_main_row(block[1], block[0], e['kit'], J('slotid_vmod_%s_base_kits' % e['model']), eq=True))
            rows.append(_main_row(block[2], block[0], e['registration'], S_REGISTRATION, eq=True))
            rows.append(_main_row(block[3], block[0], TRUNK_ITEM[e['trunk']], S_TRUNK, eq=True))
            objects.append({'what': 'edition_car', 'add': a, 'rows': rows[first:], 'key': key})
            continue
        g, k = a['garage'], a['k']
        so = a.get('standout')                          # a Standout Vehicle's checked build (_standout_build), or None
        police = bool(a.get('police'))
        variant = a.get('variant')
        child_specs = list(so['children']) if so else _vehicle_child_rows(mh, police, variant)
        rec_src = (so or (_custom_parts_build(mh, a['parts']) if a.get('parts') else _police_build(mh, variant) if police else _donor(mh, False))) if a['mode'] == 'donor' else None
        mod_rows = []
        if a.get('mods'):                               # MODS on an added car (EXPERIMENTAL): its build's words and rows
            if rec_src is None:
                raise fl.FeatureError('mod_no_record')
            rec_src, mod_rows = _mods_for_build(mh, rec_src, a['mods'])
        if a.get('siren'):                              # roof light bar & police markers on an added car (EXPERIMENTAL)
            if rec_src is None:
                raise fl.FeatureError('mod_no_record')
            rec_src = _siren_for_build(rec_src, a['siren'])
        block = guids.block(1 + len(child_specs) + len(mod_rows))
        gguid = g['row']['guid'] if g['row'] is not None else garage_guid[(g['pid'], g['ambient'])]
        # a serial of its own, never the build's configuration hash: no row of the owner's game-written saves has a
        # configuration hash as its serial (1.42.2 to 1.44.1 used the stock build's when free; RED TAG in the notes)
        serial = _fresh32('sgarage/serial/%08x/%d' % (mh, block[0] & M32), serial_taken)
        preset = rec_src.get('preset', 0) if rec_src else 0
        key = 0
        if a['mode'] == 'donor':
            key = _fresh32('sgarage/record/%08x/%d' % (mh, block[0] & M32), key_taken)
            records.append((key, rec_src, a['plate']))
        rows.append(_vehicle_row(block[0], gguid, MODELS[mh]['item'], SPOT[k], SPOT[k], serial, key,
                                 PARKED_BITS if key else 0, g['pid'], preset, owner=a.get('owner', 0)))
        for idx, (item, slot_h, eq) in enumerate(child_specs, 1):
            if item in TRACKER_ITEMS and not WRITE_TRACKERS:
                continue                                # TRACKERS: never written; its GUID stays unused, so the car's
                # other rows keep the GUIDs 1.49.0 gave them, and the car is the 1.49.0 car less exactly its tracker
            rows.append(_main_row(block[idx], block[0], item, slot_h, eq=eq))
        for idx, (item, slot_h, eq) in enumerate(mod_rows, 1 + len(child_specs)):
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


def _record_number(key):
    """The 16-bit number a record Save Garage builds carries in its bytes 24-25: the two halves of its record id XORed
    together (never 0). Every record of the owner's game-written saves has a nonzero number there (meaning unknown), and
    1.42.2 to 1.44.1 wrote 0 in every record they built; Neon Tide 0.5.18 sets it the same way for the Tempestas it says
    can be tuned. Aligning with the game, not a proven cure (RED TAG in the module notes)."""
    return (((key >> 16) ^ key) & 0xffff) or 1


def _stock_record_raw(d, plate=None, footer=DEFAULT_FOOTER, key=None):
    """Build a garage-form packed vehicle record (header + tag-1 parts + tag-7 plate + terminator)
    from a stock, police look or Standout build and return (bytes, CRC-32). With the record id
    (key) the header's bytes 24-25 get _record_number(key), as the game's own records have a number there; without one
    (a check of the build alone) they stay 0."""
    plate = DONOR_BYTES if plate is None else plate
    if not isinstance(plate, bytes) or len(plate) != PLATE_LEN:
        raise fl.FeatureError('verify_failed')
    parts = d.get('parts')
    parts_bytes = struct.pack('<%dI' % len(parts), *parts) if parts is not None else bytes.fromhex(d['parts_hex'])
    if not parts_bytes or len(parts_bytes) % 4 != 0:
        raise fl.FeatureError('verify_failed')
    wc = len(parts_bytes) // 4
    if wc > 0xffff:
        raise fl.FeatureError('verify_failed')
    parts_len = 4 * wc + 4
    total = 42 + len(parts_bytes) + 12 + PLATE_LEN + 12
    out = bytearray(total)
    struct.pack_into('<IIIIII', out, 0, total, 0, 10, 1, d['spec'] & M32, d['model'] & M32)
    struct.pack_into('<H', out, 24, _record_number(key & M32) if key else 0)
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


def _record_raw_bytes(d, plate=None, footer=DEFAULT_FOOTER, key=None):
    """(bytes, CRC-32) for either a garagestock stock build (or a police look) or a pre-packed garagedata donor record.
    A donor record keeps the number the game gave it; a built one gets the record id's (_record_number)."""
    raw, crc = _stock_record_raw(d, plate, footer, key) if d.get('kind') == 'stock' else _donor_raw(d, plate)
    if not WRITE_TRACKERS and set(record_words(raw) or ()) & set(TRACKER_WORDS):
        raise fl.FeatureError('verify_failed')          # TRACKERS: no record Save Garage writes carries a tracker word
    return raw, crc


def _standout_build(mh, preset, recipe):
    """A Standout Vehicle's generated recipe (standoutdata.RECIPES) as a build _stock_record_raw takes, after checking
    every field of it (STANDOUT VEHICLES in the module notes); invalid_standout when anything is off. A police standout
    (a preset of garagepolicevariants.BY_PRESET) is refused here: it belongs to the Police & emergency section."""
    def hash32(x):
        return type(x) is int and 0 < x < M32

    if not isinstance(recipe, dict) or set(recipe) != {
            'name', 'source', 'item', 'spec', 'saved_preset', 'parts', 'children', 'checksum'}:
        raise fl.FeatureError('invalid_standout')
    m = MODELS.get(mh)
    if (not hash32(mh) or not hash32(preset) or not m or not m['name'] or preset in gpv.BY_PRESET or preset in gpv.BY_KEY
            or mh in HELD_BACK
            or not hash32(recipe['item']) or recipe['item'] != m['item']
            or not hash32(recipe['spec']) or recipe['spec'] != J(m['name'] + '_base_spec')
            or type(recipe['saved_preset']) is not int or recipe['saved_preset'] not in (0, preset)
            or any(not isinstance(recipe[k], str) or not recipe[k].strip() for k in ('name', 'source'))):
        raise fl.FeatureError('invalid_standout')
    parts, children = recipe['parts'], recipe['children']
    # TRACKERS: no tracker word, no non-spawnable marker (OMITTED_PARTS), as for every car Save Garage adds
    if (not isinstance(parts, tuple) or not 0 < len(parts) <= 0xffff
            or any(not hash32(word) or word in OMITTED_PARTS or word in standout.TRACKER_PARTS for word in parts)
            or not isinstance(children, tuple) or len(children) > ITEM_BUDGET):
        raise fl.FeatureError('invalid_standout')
    slots = {S_PROPERTY, S_AMBIENT, S_GARAGE, *SPOT, standout.tracker_slot(m['name'])}
    for child in children:
        if not isinstance(child, tuple) or len(child) != 3:
            raise fl.FeatureError('invalid_standout')
        item, slot, eq = child
        # TRACKERS: no vehiclemod_*_tracker row and nothing at the model's tracker slot
        if (not hash32(item) or not hash32(slot) or type(eq) is not bool or slot in slots
                or item in TRACKER_ITEMS or item in standout.TRACKER_ITEMS
                or (slot == S_REGISTRATION and (item != REGISTRATION_ITEM or not eq))
                or (slot == S_TRUNK and (item not in TRUNK_ITEM.values() or eq))):
            raise fl.FeatureError('invalid_standout')
        slots.add(slot)
    if type(recipe['checksum']) is not int or recipe['checksum'] != standout.checksum(mh, preset, recipe):
        raise fl.FeatureError('invalid_standout')
    return {'kind': 'stock', 'key': preset, 'model': mh, 'preset': recipe['saved_preset'], 'spec': recipe['spec'],
            'config': 0, 'parts': parts, 'children': children, 'name': recipe['name'], 'source': recipe['source'],
            'words': len(parts), 'bytes': 42 + 4 * len(parts) + 12 + PLATE_LEN + 12,
            'upgrades': [k for k, u in UPGRADES.items() if u['word'] in parts], 'note': 'Standout Vehicle: %s' % recipe['name']}


def _write_records(t, records, footer=DEFAULT_FOOTER):
    a, z = fl.walk(t, fl.CODE, fl.key(SEC_VEH), K_RECORDS)
    toks = []
    for key, d, plate in records:
        raw, crc = _record_raw_bytes(d, plate, footer, key)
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


def _zeroed(t, s0, s1):
    """The element t[s0:s1] (one object of a tracking list) with every value as the game writes it in an entry that
    names no vehicle: integers 0, booleans false, a 64-bit {"$data": "0x..."} all zeros. Anything else (a nested list,
    text) is not a shape a game-written empty entry has: verify_failed."""
    out, last = [], s0
    for _k, vs, ve in fl.members(t, s0):
        raw = t[vs:ve]
        if re.fullmatch(rb'-?[0-9]+', raw):
            new = b'0'
        elif raw in (b'true', b'false'):
            new = b'false'
        elif re.fullmatch(rb'\{"\$data":"0x[0-9a-fA-F]{16}"\}', raw):
            new = b'{"$data":"0x0000000000000000"}'
        else:
            raise fl.FeatureError('verify_failed')
        out += [t[last:vs], new]
        last = ve
    return b''.join(out + [t[last:s1]])


def _clean_tracking(t, drop_serials):
    """ScriptVehicleTracking (39f9d084) without the removed cars' serials (pull request #86, NexusRisen; rewritten on
    merge to the forms the game writes, K_TRACK_* above): a car named in the personal-vehicle, impound or world-position
    lists loses its entry there (the impound list's only entry becomes the game's all-zero one), a character's last
    driven car becomes -1, and the one-entry list dc7073fc becomes all zero. Returns (new bytes, changed). Refused with
    vehicle_active, nothing written, when the car is the only personal vehicle or its removal would leave the world
    positions empty: no game-written save has either list empty, so the player switches cars in the game first.
    verify_failed when the section isn't shaped as above or the result isn't the old section less exactly those."""
    if not drop_serials:
        return t, False
    try:
        doc = json.loads(t)
        wrap = doc[SCRIPT][fl.key(SEC_TRACK)][K_TRACK_WRAP]
    except (KeyError, ValueError, TypeError):
        return t, False
    if not isinstance(wrap, dict):
        return t, False
    sec_k = fl.key(SEC_TRACK)
    exp = copy.deepcopy(doc)
    exp_wrap = exp[SCRIPT][sec_k][K_TRACK_WRAP]

    def hit(x):
        sv = x.get(K_TRACK_SERIAL) if isinstance(x, dict) else None
        return isinstance(sv, int) and not isinstance(sv, bool) and (sv & M32) in drop_serials

    edits = []
    for lk in (K_TRACK_PERSONAL, K_TRACK_IMPOUND, K_TRACK_ONE, K_TRACK_LAST, K_TRACK_WORLD):
        arr = wrap.get(lk)
        if not isinstance(arr, list):
            continue
        idx = [i for i, x in enumerate(arr) if hit(x)]
        if not idx:
            continue
        a, z = fl.walk(t, SCRIPT, sec_k, K_TRACK_WRAP, lk)
        els = fl.elements(t, a)
        if len(els) != len(arr):
            raise fl.FeatureError('verify_failed')
        if lk == K_TRACK_LAST:                          # one entry per character: -1 names no car
            for i in idx:
                mem = {k: (vs, ve) for k, vs, ve in fl.members(t, els[i][0])}
                if K_TRACK_SERIAL not in mem:
                    raise fl.FeatureError('verify_failed')
                edits.append((*mem[K_TRACK_SERIAL], b'-1'))
                exp_wrap[lk][i][K_TRACK_SERIAL] = -1
        elif lk == K_TRACK_ONE or (lk == K_TRACK_IMPOUND and len(idx) == len(arr)):
            if len(arr) != 1:                           # dc7073fc is always one entry; an impound list emptied of more
                raise fl.FeatureError('verify_failed' if lk == K_TRACK_ONE else 'vehicle_active')   # than one: unseen
            new = _zeroed(t, *els[0])
            edits.append((*els[0], new))
            exp_wrap[lk][0] = json.loads(new)
        else:                                           # the personal vehicles, the impound list, the world positions
            if len(idx) == len(arr):
                raise fl.FeatureError('vehicle_active')
            kept = [t[s0:s1] for i, (s0, s1) in enumerate(els) if i not in idx]
            edits.append((a + 1, z - 1, b','.join(kept)))
            exp_wrap[lk] = [x for i, x in enumerate(arr) if i not in idx]
    if not edits:
        return t, False
    for s0, s1, new in sorted(edits, key=lambda x: -x[0]):
        t = t[:s0] + new + t[s1:]
    if json.loads(t) != exp:
        raise fl.FeatureError('verify_failed')
    return t, True


def _apply_removes(b, req):
    """Take out every car named by req['remove'] and the car each req['replace'] names, in one inventory and one
    Vehicles-section write. Returns (new bytes, log, freed) where freed[target id] is ('ok', spot) for a car taken out
    of a garage spot, ('ok', None) for one taken from elsewhere, or ('absent', None) when no car matched (a clean
    no-op, so removing a car that isn't there changes nothing). Refuses (nothing written) with record_shared (the
    record is used by more than this car), remove_unsupported (a part outside the main and vehicle lists, which no
    game-written save has), bad_spot (a replace whose car isn't standing in a garage spot), bad_request (one car named
    by remove and by replace under different names) or vehicle_active (_clean_tracking)."""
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
    freed, chosen, picked, remove_guids, replace_guids = {}, [], set(), set(), set()
    for d in descs:
        row = None
        for r in v['vehicles']:
            if d['kind'] == 'key':
                if (r['cols'][V_KEY] & M32) == d['val']:
                    row = r
                    break
            elif d['kind'] == 'guid':
                if (r['guid'] & M64) == d['val']:
                    row = r
                    break
            elif _locate_vehicle(v, r, main_garage)[1] == d['val']:
                row = r
                break
        if row is None:
            freed[d['tid']] = ('absent', None)
            continue
        where, spot = _locate_vehicle(v, row, main_garage)
        if d['need_spot']:
            if where != 'garage' or spot is None:
                raise fl.FeatureError('bad_spot')       # replace puts a car in a garage spot: its car must stand in one
            if row['guid'] in remove_guids or row['guid'] in replace_guids:
                raise fl.FeatureError('bad_request')    # same car named by different idents for remove and replace
            replace_guids.add(row['guid'])
        else:
            remove_guids.add(row['guid'])
        freed[d['tid']] = ('ok', spot)
        if row['guid'] not in picked:
            picked.add(row['guid'])
            chosen.append((row, spot, where))
    if not chosen:
        return b, [], freed
    removed, drop_recs, log, seen, removed_serials = [], set(), [], set(), set()
    for row, spot, where in chosen:
        for r in _subtree(v, row['guid']):
            if r['list'] not in (1, 2):
                raise fl.FeatureError('remove_unsupported')
            if id(r) not in seen:
                seen.add(id(r))
                removed.append(r)
        key = row['cols'][V_KEY] & M32
        ser = row['cols'][V_SERIAL] & M32
        if ser:
            removed_serials.add(ser)
        hits = rec_by_id.get(key, []) if key else []
        if key:
            if refs[key] != 1 or len(hits) > 1:
                raise fl.FeatureError('record_shared')
            if hits:
                drop_recs.add(hits[0])
        mh, _, _ = _display_model(row, recs, rec_by_id)
        par = v['by_guid'].get(row['parent_guid'])
        loc = ('%s, spot %d' % (property_label(spot[0]), spot[2] + 1)) if spot else \
              'phone list' if where == 'storage' and par is not None and par['item'] == VEHICLE_STORAGE_POOL else \
              'personal vehicle' if where == 'storage' else \
              'impounded' if where == 'impound' else \
              'edition car' if where == 'exclusive' else where
        log.append({'what': 'garage', 'step': 'remove', 'model': fl.hexid(mh) if mh is not None else None,
                    'guid': '%016x' % (row['guid'] & M64),
                    'key': fl.hexid(key) if key else None, 'record': bool(hits),
                    'label': 'Vehicle removed: %s (%s)' % (model_label(mh) if mh is not None else fl.hexid(row['item']), loc),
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
    kept_serials = {r['cols'][V_SERIAL] & M32 for r in lay['kept_rows'][2] if r['cols'][V_SERIAL] & M32}
    drop_serials = removed_serials - kept_serials
    if drop_serials:
        try:
            tt = s.text(SEC_TRACK)
        except money.SaveError:
            tt = None
        if tt is not None:
            tt2, changed = _clean_tracking(tt, drop_serials)
            if changed:
                s.set_text(SEC_TRACK, tt2)
    return s.build(), log, freed


def _replace_add(rep, spot, experimental):
    """The add the chosen replacement model becomes, in the freed spot, in the internal shape _plan takes."""
    if spot[1] and not experimental:
        raise fl.FeatureError('experimental_only')      # a safehouse parking spot stays experimental
    return {'model': rep['model'], 'edition': False, 'record': rep['record'], 'spot': spot, 'plate': rep['plate'],
            'police': rep.get('police', False), 'variant': rep.get('variant')}


# ---------------------------------------------------------------- apply
def apply(b, choice):
    """choice: {'add': [{'model': hash, 'spot': id (optional), 'record': 'auto' | 'donor' | 'none', 'edition': bool,
    'trunk': n (optional), 'plate': text (optional, with a record), 'police': bool (optional, the police look),
    'variant': a police variant's key (optional, with 'police': true and 'experimental': true: POLICE VARIANTS)}],
    'tracker': bool (optional, TRACKER REMOVAL), 'untag': 'all' | [record id ...] (optional, RED TAG), 'untrack': [record id
    ...] (optional, REMOVE TRACKER: runs after remove and replace, before the rest), 'properties': {'give': [property ids], 'ledger':
    bool}, 'plates': [{'key': record id, 'from': the plate read() gave, 'to': text}], 'upgrades': [{'key': record id,
    'add': ['turbo' | 'transmission' | 'nitrous']}], 'mods': [{'key': record id, 'set': {slot: part hex | None}}]
    (optional, experimental only: MODS; an add takes 'mods': {slot: part hex | None} too), 'remove': [car ...], 'replace': [{'key': car, 'model': hash,
    'record': 'auto' | 'donor' | 'none' (optional), 'plate': text (optional), 'police': bool (optional, the police
    look), 'variant': a police variant's key (optional, as for an add)}], 'experimental': bool,
    'autosave': bool (optional)} -> (new bytes, log).

    remove and replace name a car by its record id (SaveKey, 8 hex or an int), by its spot id (the "<property>:<spot>"
    read() gives, a colon in it), or by its row GUID ("guid:<16 hex>", for any vehicle including phone/storage cars
    that have neither a garage spot nor a record). remove takes the car out; replace takes it out and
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
    main and vehicle lists, which no game-written save has), bad_spot (a replace whose car isn't in a garage spot) or
    vehicle_active (the only personal vehicle the game tracks).

    A plate's text is laid out as the game lays plates out (PLATES). Properties the save owns, edition cars it has, cars
    named without a spot whose model it has, spots already holding that model, plates a car has already and upgrades it
    has already are skipped, so applying the result again changes nothing. The tracker removal ("tracker": true) goes
    last and is skipped the same way (garagetracker.apply).

    An add with 'standout' names a preset for that model and requires Experimental and an explicit indoor spot in an
    already-owned standard garage.
    Adding it again skips an occupied spot only when the existing vehicle has the same model, preset, spec and parts."""
    req = _choice(choice)
    out, log = _apply(b, req)
    if req['tracker']:
        out, tlog = gt.apply(out)
        log += tlog
        if req['autosave'] and len(out) > AUTOSAVE_MAX:
            raise fl.FeatureError('autosave_too_big')
    return out, log


def _apply(b, req):
    """apply() less the tracker removal, on the checked request."""
    log = []
    if req['remove'] or req['replace']:
        b, log, freed = _apply_removes(b, req)
        for rep in req['replace']:
            status, spot = freed.get(rep['tid'], ('absent', None))
            if status == 'ok':                          # the car was there and in a garage spot; fill the freed spot
                req['add'].append(_replace_add(rep, spot, req['experimental']))
    if req['untrack']:                                  # trackers out of parked cars (REMOVE TRACKER), in place
        b, ulog = _apply_untrack(b, req)
        log += ulog
    if req['mods']:                                     # the mods of parked cars (MODS; EXPERIMENTAL), in place
        b, mlog = _apply_mods(b, req)
        log += mlog
    if req['sirens']:                                   # roof light bar & police markers on parked cars (EXPERIMENTAL)
        b, slog = _apply_sirens(b, req)
        log += slog
    if not req['add'] and not req['give'] and not req['plates'] and not req['upgrades'] and not req['untag'] and not req['owners']:
        return b, log
    s = fl.Save(b)
    t = s.text(SEC_INV)
    v = _view(t)
    # the red tag of cars an editor added: one bit of their VehicleBitSets, cleared first, in place (RED TAG)
    untag = _plan_untag(req, s, v)
    if untag:
        t, v = _write_untag(t, v, untag)
        s.set_text(SEC_INV, t)
        for r, old, new in untag:
            par = v['by_guid'][r['parent_guid']]
            cont = v['by_guid'][par['parent_guid']]
            mh = next((m['hash'] for m in MODELS.values() if m['item'] == r['item']), None)
            log.append({'what': 'garage', 'step': 'untag', 'model': fl.hexid(mh) if mh is not None else None,
                        'key': fl.hexid(r['cols'][V_KEY]), 'from': old, 'to': new, 'experimental': True,
                        'label': 'Red tag cleared: %s (%s, spot %d)' % (model_label(mh) if mh is not None else fl.hexid(r['item']),
                                                                       property_label(v['by_guid'][cont['parent_guid']]['item']),
                                                                       SPOT_INDEX[r['slot']] + 1)})
    owners_plan = _plan_owners(req, v)
    if owners_plan:
        t, v = _write_owners(t, v, owners_plan)
        s.set_text(SEC_INV, t)
        for r, old, new in owners_plan:
            mh = next((m['hash'] for m in MODELS.values() if m['item'] == r['item']), None)
            log.append({'what': 'garage', 'step': 'owner', 'model': fl.hexid(mh) if mh is not None else None,
                        'key': fl.hexid(r['cols'][V_KEY]) if r['cols'][V_KEY] else 'guid:%016x' % (r['guid'] & M64),
                        'from': OWNER_LABEL.get(old & M32, fl.hexid(old)), 'to': OWNER_LABEL.get(new & M32, fl.hexid(new)),
                        'label': 'Registered character: %s' % (model_label(mh) if mh is not None else fl.hexid(r['item']))})
    ctx = _context(s, v)
    gives, adds = _plan(req, v, ctx)
    plates = _plan_plates(req, s, v)
    upgrades = _plan_upgrades(req, s, v)
    if not gives and not adds and not plates and not upgrades:
        return (s.build() if (untag or owners_plan) else b), log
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
            raw, crc = _record_raw_bytes(d, plate, footer=footer, key=key)
            want.append({K_REC_ID: key, K_REC_VER: 1, K_REC_CRC: crc, K_REC_BYTES: {'$content': 'char_array', '$data': list(raw)}})
        changed = [new[idx] for idx in edited] + new[len(old):]
        if new != expect + want or {k: x for k, x in whole2.items() if k != K_RECORDS} != {k: x for k, x in whole.items() if k != K_RECORDS} \
                or any(zlib.crc32(bytes(r[K_REC_BYTES]['$data'])) & M32 != r[K_REC_CRC] & M32 for r in changed) \
                or any(record_plate(bytes(new[p['index']][K_REC_BYTES]['$data']))[2] != p['new'] for p in plates) \
                or any(not set(u['words']).issubset(record_words(bytes(new[u['index']][K_REC_BYTES]['$data'])) or ()) for u in upgrades):
            raise fl.FeatureError('verify_failed')
        # an added car's mods (MODS): each slot asked holds exactly the part asked (or none for the stock), no tracker
        by_key = {r[K_REC_ID] & M32: r for r in new[len(old):]}
        for o in objects:
            a = o.get('add')
            if not a or not a.get('mods') or not o['key']:
                continue
            got = record_words(bytes(by_key[o['key']][K_REC_BYTES]['$data'])) or ()
            sw = _slot_words(a['model'], got)
            want = _check_mods(a['model'], a['mods'])
            if any(sw[sl] != ([w] if w is not None else []) for sl, (w, _i) in want.items()) or set(got) & set(TRACKER_WORDS):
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
        so = a.get('standout')
        d = (so or (_police_build(mh, a.get('variant')) if a.get('police') else _donor(mh, a['edition']))) if a['mode'] == 'donor' else None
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
                        'label': 'Vehicle added: %s%s (%s%s, spot %d of %d)' % (
                            so['name'] if so else model_label(mh),
                            (' (%s, police look)' % gpv.BY_KEY[a['variant']]['label']) if a.get('variant')
                            else ' (police look)' if a.get('police') else '', property_label(g['pid']),
                            ', parking' if g['ambient'] else '', a['k'] + 1, g['capacity']),
                        'from': '', 'to': 'added', 'spot': o['spot'], 'property': fl.hexid(g['pid']), 'record': a['mode'],
                        'donor': rec, 'plate': plate, 'trunk': m['trunk'] or None, 'rows': len(o['rows']),
                        'police': bool(a.get('police')),
                        'variant': fl.hexid(a['variant']) if a.get('variant') else None,
                        'mods': {sl: fl.hexid(w) if w is not None else None for sl, w in a['mods']} if a.get('mods') else None,
                        'standout': fl.hexid(so['key']) if so else None,
                        'experimental': bool(so) or g['ambient'] or PROPERTIES[g['pid']]['kind'] in EXPERIMENTAL_KINDS})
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
                        'items': [{'id': k, 'label': UPGRADES[k]['label'], 'category': UPGRADES[k]['category'],
                                   'detail': UPGRADES[k]['detail']} for k in UPGRADE_ORDER],
                        'experimental': True, 'tested': True, 'why': UPGRADES_NOTE},
           'trunks': {'supported': 'the model\'s own size only', 'why': 'No game-written row gives a model another trunk size.'},
           'plates': {'length': PLATE_LEN, 'half': PLATE_HALF, 'gap': PLATE_GAP, 'chars': PLATE_CHARS, 'donor': plate_text(DONOR_BYTES)}}
    out['standouts'] = []
    for (mh, preset), recipe in standout.RECIPES.items():
        try:
            row = _standout_build(mh, preset, recipe)
        except fl.FeatureError:
            continue
        out['standouts'].append({'model': fl.hexid(mh), 'preset': fl.hexid(preset), 'name': row['name'],
                                 'bytes': row['bytes'], 'children': len(row['children']),
                                 'registered': bool(row['children'] and row['children'][0][1] == S_REGISTRATION),
                                 'plate': standout.PLATES.get((mh, preset)), 'image': standout.picture(mh, preset)})
    try:
        v = _view(s.text(SEC_INV))
        ctx = _context(s, v)
    except fl.FeatureError as e:
        out['problem'] = str(e)
        v = ctx = None
    owned_models = set()
    mod_models = set()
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
            trackers = _car_trackers(v, recs_list)
            car_mods = _car_mods(v, recs_list, cars)
            car_sirens = _car_sirens(v, recs_list, cars)
        except (KeyError, ValueError, TypeError, money.SaveError):
            recs_list, cars, ups, trackers, car_mods, car_sirens = [], {}, {}, {}, {}, {}
        rec_by_id = {}
        for i, rec in enumerate(recs_list):
            if isinstance(rec, dict) and isinstance(rec.get(K_REC_ID), int):
                rec_by_id.setdefault(rec[K_REC_ID] & M32, []).append(i)
        tags = _untag_state(v, _record_numbers(s))
        for r in v['vehicles']:
            par = v['by_guid'].get(r['parent_guid'])
            mh_inv = next((m['hash'] for m in MODELS.values() if m['item'] == r['item']), None)
            owned_models.add(mh_inv)
            mh, modded, slot_model = _display_model(r, recs_list, rec_by_id)
            # a police car the game parked under its police spec item (0x4e72e665 is the Gauntlet Hellfire's): named
            # after its model, "(police)"; its model stays unknown to the rest (it is not that model's own item)
            police_of = J(gp.POLICE_ITEMS[r['item']]) if mh_inv is None and r['item'] in gp.POLICE_ITEMS else None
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
            storage = None
            if where == 'storage':
                pitem = par['item'] if par is not None else None
                storage = 'personal' if pitem == VEHICLE_STORAGE_PERSONAL else 'pool' if pitem == VEHICLE_STORAGE_POOL else 'other'
            serial = r['cols'][V_SERIAL] & M32
            tracked = bool(serial and serial in ctx['tracked_serials'])
            ow = r['cols'][V_OWNER] & M32
            owner = 'jason' if ow == OWNER_JASON else 'lucia' if ow == OWNER_LUCIA else None
            up = ups.get(r['guid'])
            m_info = MODELS.get(mh_inv) if mh_inv is not None else None
            installed_parts = _installed_parts(m_info['name'] if m_info else None, v['kids'].get(r['guid'], ()))
            label = (model_label(police_of) if police_of in MODELS else gp.POLICE_ITEMS[r['item']]) + ' (police)' \
                if police_of is not None else model_label(mh) if mh is not None else fl.hexid(r['item'])
            pvar = _police_variant(r, recs_list, rec_by_id)
            vehicles.append({'model': fl.hexid(mh) if mh is not None else None, 'item': fl.hexid(r['item']),
                             'label': label, 'where': where,
                             'storage': storage, 'guid': '%016x' % (r['guid'] & M64), 'tracked': tracked,
                             'modded': modded, 'slotModel': slot_model, 'owner': owner,
                             'policeOf': fl.hexid(police_of) if police_of is not None else None,
                             # a police look (Police Tempesta, Police '19 Buffalo, or a police variant; POLICE LOOK)
                             'policeLook': pvar is not None or _is_police_look(r, recs_list, rec_by_id),
                             # a police variant (POLICE VARIANTS): its key and its name
                             'policeVariant': fl.hexid(pvar['key']) if pvar else None,
                             'policeVariantLabel': pvar['label'] if pvar else None,
                             # its tracker (TRACKERS): 'advanced', 'integrated' or None, and whether "untrack" can take it
                             # out (a parked car) or why not (REMOVE TRACKER)
                             'trackerKind': (trackers.get(r['guid']) or {}).get('kind'),
                             'trackerEdit': r['guid'] in trackers and trackers[r['guid']]['why'] is None,
                             'trackerWhy': trackers[r['guid']]['why'] if r['guid'] in trackers else None,
                             # a model Save Garage no longer adds (HELD BACK): the page says so on the car, with Remove
                             'heldBack': HELD_BACK.get(mh_inv),
                             # the red tag (RED TAG in the module notes): TAG_BIT in its VehicleBitSets, and whether Save
                             # Garage may clear it (a car an editor added) or why not
                             'tagged': r['guid'] in tags, 'untagEdit': tags.get(r['guid'], 'x') is None,
                             'untagWhy': tags.get(r['guid']) if r['guid'] in tags else None,
                             'property': fl.hexid(r['cols'][V_PROP]) if r['cols'][V_PROP] else None,
                             'spot': SPOT_INDEX.get(r['cols'][V_PARK] & M32), 'spotId': spot_id, 'record': bool(r['cols'][V_KEY]),
                             'key': (cars.get(r['guid']) or {}).get('key'), 'plate': (cars.get(r['guid']) or {}).get('plate'),
                             'plateEdit': bool(cars.get(r['guid'])) and cars[r['guid']]['why'] in PLATE_EDIT,
                             'plateWhy': (cars.get(r['guid']) or {'why': 'layout'})['why'],
                             # 'set', 'placeholder' (the game's BOB  RU: it picks a plate when the car comes out) or 'none'
                             'plateState': (cars.get(r['guid']) or {}).get('state', 'none'),
                             # a plate change PS5-tested for this kind of record (a garage-form record with a plate)
                             'plateTested': (cars.get(r['guid']) or {}).get('tested', True),
                             'plateReverts': (cars.get(r['guid']) or {}).get('reverts', False),
                             'upgradeEdit': bool(up) and not up['why'],
                             'upgradeWhy': (up or {'why': 'layout'})['why'],
                             'upgrades': {'installed': up['installed'], 'canAdd': up['canAdd'], 'blocked': up['blocked']} if up and not up['why'] else None,
                             'installedParts': installed_parts,
                             # its visible mods (MODS; EXPERIMENTAL): whether the mod editor can change them, why not
                             # (not_parked, no_record, shared, street_record, layout or no_slots) and, when it can, the
                             # record's words (less tracker words) and per slot the part fitted (None: the stock) and the
                             # shop item under the car for it
                             'modEdit': r['guid'] in car_mods and car_mods[r['guid']]['why'] is None,
                             'modWhy': (car_mods.get(r['guid']) or {'why': 'layout'})['why'],
                             'mods': _mods_view(car_mods.get(r['guid'])),
                             'sirenEdit': r['guid'] in car_sirens and car_sirens[r['guid']]['why'] is None,
                             'sirenWhy': (car_sirens.get(r['guid']) or {'why': 'layout'})['why'],
                             'siren': _siren_view(car_sirens.get(r['guid']))})
            if mh is not None:
                mod_models.add(mh)
        out['vehicles'] = vehicles
        out['untag'] = {'count': sum(1 for x in tags.values() if x is None), 'experimental': True, 'tested': False}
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
    police = set(police_models())
    for mh, m in MODELS.items():
        if mh in HELD_BACK:
            continue                                    # not offered at all (HELD BACK)
        d = _donor(mh, False)
        child_rows = _vehicle_child_rows(mh)
        cat.append({'model': fl.hexid(mh), 'name': m['name'], 'label': m['label'], 'class': m['class'], 'tag': m['tag'],
                    'seen': m['seen'], 'trunk': m['trunk'], 'edition': m['edition'] or None, 'reason': m['reason'],
                    'owned': mh in owned_models, 'special': mh in SPECIAL_VEHICLES and d is not None,
                    # added on its own (record 'auto') it would go in without a record: refused unless experimental
                    # (no_parts_record), as it spawns without wheels (CARS WITHOUT A RECORD in the module notes)
                    'noRecord': _record_mode({'model': mh, 'edition': False, 'record': 'auto'}) == 'none',
                    'childRows': len(child_rows),
                    # the police look (POLICE LOOK in the module notes): added with "police": true;
                    # the rows and record bytes it writes, for the page's estimate
                    'policeLook': mh in police,
                    'policeRows': len(_written_child_rows(mh, True)) if mh in police else None,
                    'policeBytes': _police_build(mh)['bytes'] if mh in police else None,
                    # the police variants of the model (POLICE VARIANTS), added without experimental since 1.51.0
                    'policeVariants': [{'id': fl.hexid(x['key']), 'label': x['label'], 'ps5': x['ps5'],
                                        'experimental': False, 'rows': len(_written_child_rows(mh, True, x['key'])),
                                        'bytes': _police_build(mh, x['key'])['bytes'],
                                        'stripped': [n for n, _ in x['stripped'] if n != 'marker'],
                                        'roofBar': list(x['roof_bar']), 'slicktop': x['slicktop'], 'kind': x['kind'],
                                        'config': x['config'], 'standout': x['preset'] is not None}
                                       for x in gpv.of_model(mh) if _police_build(mh, x['key']) is not None],
                    'registered': any(slot == S_REGISTRATION for _, slot, _ in child_rows),
                    'donor': {'source': d['source'], 'words': d['words'], 'bytes': d['bytes'], 'upgrades': list(d['upgrades']),
                              'note': d['note']} if d else None,
                    'editionCar': EDITIONS[mh]['edition'] if mh in EDITIONS else None})
    out['catalogue'] = cat
    # the mod editor's slots and options (MODS; EXPERIMENTAL): for the models of the save's cars, and which models Add a
    # car can add with a record
    # car can add with a record (addModels; their slots come from mod_catalogue, the /api/garage/mods route, to keep
    # this payload small)
    out['mods'] = dict(mod_catalogue(sorted(mod_models)),
                       addModels=[c['model'] for c in cat if not c['noRecord'] and not c['edition'] and gmods.slots(int(c['model'], 16))])
    out['sirens'] = {'experimental': True, 'tested': False,
                     'options': [{'hash': fl.hexid(h), 'name': name, 'label': label} for h, name, label in gp.ROOF_BARS],
                     'markers': [fl.hexid(h) for h in gp.POLICE_MARKERS]}
    out['policeLooks'] = police_looks()                  # the Police & emergency section (POLICE AND EMERGENCY SECTION)
    # the Experimental special-vehicle set, in a fixed curated order: only the ones that still have a donor record, each
    # flagged with whether a PS5 has shown it. The UI offers these on their own, never mixed into the normal car list.
    out['special'] = [{'model': fl.hexid(mh), 'tested': mh in SPECIAL_PS5_TESTED}
                      for mh in SPECIAL_VEHICLES if _donor(mh, False) is not None]
    eds = []
    for mh, e in EDITIONS.items():
        have = v is not None and any(r['slot'] == e['slot'] and v['by_guid'].get(r['parent_guid']) is v['exclusive'] for r in v['vehicles'])
        eds.append({'model': fl.hexid(mh), 'name': e['model'], 'label': model_label(mh), 'edition': e['edition'],
                    'garage': fl.hexid(e['garage']), 'garageLabel': property_label(e['garage']), 'owned': have,
                    'donor': bool(e['donor']),
                    # added only with experimental (edition_not_delivered): the GTA+ Elegy, issue #85
                    'experimental': mh in EDITION_EXPERIMENTAL,
                    # its edition garage holds only this car (EDITION_GARAGE_ONLY): the page warns before removing it
                    'garageOnly': mh in EDITION_GARAGE_ONLY})
    out['editionCars'] = eds
    out['tags'] = dict(Counter(m['tag'] for m in MODELS.values()))
    out['tracker'] = gt.read(b)                          # TRACKER REMOVAL: 'available', 'unlocked', 'done', 'too_early' or 'layout'
    return out


def fill_plan(b, models=None, unseen=False):
    """The "own every vehicle" request the game can hold: {'add': [{'model': hex}, ...], 'left': n, 'skipped': [...]} for
    apply(), listing the catalogue's models the save doesn't own, up to the free garage spots (the first free spot of
    each is picked by apply) and the phone's 40-vehicle limit. Models with a donor record come first (they are the cars
    the game can deliver), then the ones with an upgraded donor; with unseen=True also the models that would go in
    without a record (they spawn without wheels, so apply() takes them only with experimental: no_parts_record) and the
    rest that no game-written garage shows. Edition cars, special vehicles and cars the save already owns are left out;
    models limits it to those hashes. Nothing is written: read the plan, then call apply() with it."""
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
        if (c['tag'] == 'garage_unseen' or c['noRecord']) and not unseen:
            continue                                    # experimental only: never in a game garage, or no record to add
        ranked.append((0 if c['donor'] and (c['donor']['source'] == 'native' or not c['donor']['upgrades']) else 1 if c['donor'] else 2, c['label'], c['model']))
    ranked.sort()
    picks = ranked[:max(0, room)]
    return {'add': [{'model': m} for _, _, m in picks], 'left': len(ranked) - len(picks), 'room': max(0, room),
            'withRecord': sum(1 for k, _, _ in picks if k < 2), 'owned': len(owned)}
