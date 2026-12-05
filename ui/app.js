// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
'use strict';
// Save Garage: redesigned UI for the local save editor service (same /api as the original UI, plus /api/slot and /api/stats).
(() => {
  const $ = (sel, el = document) => el.querySelector(sel);
  const $$ = (sel, el = document) => [...el.querySelectorAll(sel)];
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const T = s => window.SGI18N?.tr(s) ?? s;          // text shown outside the page (dialogs) in the chosen language
  // the version this page's files are from: engine/app.py serves this script as app.js?v=<its version>. Read here, while
  // the script runs (document.currentScript is null later); null from an engine that doesn't add it. See onState.
  const PAGE_VERSION = (() => { try { return new URL(document.currentScript.src).searchParams.get('v') || null; } catch { return null; } })();
  const nf = new Intl.NumberFormat('en-US');
  // the most Items entries the game itself is known to have written for one character (pull request #89: a PS5 save
  // with 4,850 after in-game weapon purchases); itemMax (5,328) is what a contributor's PS5 loaded
  const ITEM_SEEN = 4850;
  const nf2 = new Intl.NumberFormat('en-US', {maximumFractionDigits: 2});
  const main = $('#main'), routeEl = $('#route'), statusEl = $('#status'), pendingEl = $('#pending'), toastEl = $('#toast');
  // an icon from the sprite in index.html (Lucide, plus the gun, ammo and road signs drawn for Save Garage); flip: mirrored right to left
  const ic = (id, flip) => `<svg class="icon${flip ? ' icon--flip' : ''}" aria-hidden="true"><use href="#i-${id}"/></svg>`;
  // the design system's motion switch: 0 under reduced motion (tokens.css)
  const motionOK = () => getComputedStyle(document.documentElement).getPropertyValue('--sg-motion').trim() !== '0';
  // a neon tube lighting up: the glow layer stutters once (sg-ignite), on a state change only
  const ignite = el => { if (!el || !motionOK()) return; el.classList.remove('is-igniting'); void el.getBoundingClientRect(); el.classList.add('is-igniting');
    el.addEventListener('animationend', () => el.classList.remove('is-igniting'), {once: true}); };

  const STEPS = [['connect', 'Connect'], ['signin', 'Sign in'], ['pair', 'Pair'], ['download', 'Download'], ['edit', 'Edit'], ['send', 'Send back']];
  // the masthead's art goes from day to night through the steps: [file, crop, a daytime shot dimmed behind the night UI]
  const MAST_ART = {connect: ['place-leonida-keys-1600.webp', '50% 60%', 1], signin: ['place-mount-kalaga-1600.webp', '50% 50%', 1],
    pair: ['texture-sunset-palms-1600.webp', '50% 50%'], download: ['extra-vice-city-sign-1600.webp', '40% 70%'],
    edit: ['texture-night-city-1600.webp', '50% 62%'], send: ['place-port-gellhorn-1600.webp', '30% 40%']};
  // the Edit step's sections, as round buttons: [tab, name, icon]; Overview shows Lucia, Jason and the bank
  const SECTIONS = [['overview', 'Overview', 'gauge'], ['money', 'Money', 'cash'], ['ammo', 'Ammo', 'ammo'], ['consumables', 'Consumables', 'health'], ['wardrobe', 'Wardrobe and gear', 'shirt'], ['garage', 'Garage', 'car'], ['stats', 'Stats', 'stats'],
    ['completion', 'Completion', 'checklist'], ['world', 'World', 'world'], ['teleport', 'Teleport', 'pin'], ['all', 'All stats', 'search'], ['data', 'Save data', 'data'], ['trophies', 'Trophies', 'trophy']];
  // weapon and vehicle pictures (art/pictures.js, from the art manifests; credited in the Credits view and art/CREDITS.md)
  const ART = window.SG_ART || {weapons: {}, vehicles: {}, credits: {weapons: [], vehicles: []}};
  const WEAPON_BY_NAME = Object.fromEntries(Object.values(ART.weapons).map(w => [w[0].toLowerCase(), w]));
  const weaponArt = (spec, label) => ART.weapons[spec] || WEAPON_BY_NAME[String(label || '').toLowerCase()];
  // a weapon's picture, by its weaponspec or else by the name the page shows; without one, a matching class icon
  const weaponIcon = spec => /^weaponspec_melee_/.test(spec || '') ? 'knife' : /^weaponspec_thrown_/.test(spec || '') ? 'grenade' : 'gun';
  const weaponPic = (spec, label) => {
    const w = weaponArt(spec, label);
    return w ? `<img src="art/weapons/${esc(w[1])}" width="${w[2]}" height="${w[3]}" alt="" loading="lazy" decoding="async">` : ic(weaponIcon(spec));
  };
  const OWNER = {0: 'Total', 1: 'Lucia', 2: 'Jason'};
  const MONEY_GROUP = '$0x97232209';
  const PS5_TRANSFER = 'Settings, then System, then System Software, then Data Transfer';
  const PS5_DELETE = 'Settings, then Saved Data and Game/App Settings, then Saved Data (PS5), then Upload or Delete from Console Storage, then Delete';
  // Send back: the PS5 receives, so Data Transfer asks for the power button on the other console, the one sending. That
  // is Save Garage, which does that step by itself. People pressed their PS5's own button, which puts it in rest mode
  // and ends the transfer. Only a download, where the PS5 sends, needs its button (job.needPower). Shown on the Send
  // back step, in the job box while it waits for Data Transfer, in the stall checklist and in Help ('send', 'no-power').
  const NO_POWER = 'Don’t press your PS5’s power button.';
  const NO_POWER_WHY = 'When the PS5 asks you to press the power button on the other PS5, that’s Save Garage, and it does this by itself. Pressing your PS5’s power button puts it in rest mode and stops the transfer.';
  // turning IPv6 on for the network adapter, by the computer's system (sys.platform): the send-back's IPv6 hint and Help
  const IPV6_HOW = {
    win32: 'Press Win + R, open ncpa.cpl, open the adapter properties and check Internet Protocol Version 6 (TCP/IPv6).',
    darwin: 'Open System Settings → Network → your connection → Details → TCP/IP. Set Configure IPv6 to Automatically or Link-local only.',
    linux: 'Open the settings for this network connection and enable automatic or link-local IPv6.'};
  const CATS = [
    ['progress', 'Progress', 'Percentages and counters from the stats screen.'],
    ['skills', 'Skills', 'Overpowers and buffs for health, stamina and focus, plus workouts and meditations. The total updates itself to Lucia plus Jason.'],
    ['time', 'Time and distance', 'Time played and how you got around. Times are in hours.'],
    ['earnings', 'Money earned', 'Records of money you earned. Changing these does not add money. Use the Money tab for that.'],
    ['wanted', 'Wanted levels', 'How often and how long the police were after you. Times are in hours.'],
    ['records', 'Records', 'Combat, vehicle and other counters.'],
    ['trophies', 'Trophy counters', 'Counters behind some of the trophies. A PS5 keeps edited values, even above the game\u2019s own totals. Raising one may make the game award the trophy the next time the counter goes up, and trophy sites such as PSNProfiles may flag that. The things a counter counts are not changed, so the numbers can stop matching.'],
    ['gadgets', 'Gadgets', 'Flags for gadgets you picked up.']];
  const TYPE_MAX = {int32: 2147483647, u32: 4294967295, int64: 9007199254740991, int16: 32767, u8: 127, float: 1e12};
  const STAGE = {
    pair_waiting_console: 'Waiting for the PS5', pair_reading: 'Reading the pairing request', paired: 'Paired',
    connecting: 'Connecting to your PS5', key_retry: 'The key service was slow, trying again', need_power: 'Press the PS5 power button', reading_list: 'Reading the save list',
    key_rate_wait: 'GarlicSaves is getting too many requests right now, so it is briefly limiting them.',
    choose_account: 'Choose the PS5 account', downloading: 'Downloading your save', decrypting: 'Decrypting your save', ready: 'Your save is ready to edit',
    patching: 'Applying your edits', encrypting: 'Encrypting the edited save', importing: 'Getting the save ready to send',
    local_saved: 'Edits saved on this computer', recover_check: 'Checking your file and this download’s backup',
    ready_to_upload: 'Edits saved and ready to send', preparing: 'Preparing the transfer',
    resigning: 'Signing the saves for the other account', resign_check: 'Checking the copy for the other account', waiting_receipts: 'Waiting for the remaining files', waiting_console: 'Waiting for Data Transfer on the PS5',
    console_connected: 'PS5 connected. Keep this page open.', transferring: 'Sending your save', uploaded: 'Your save is back on the PS5', starting: 'Starting',
    // an encrypted PS5 save (jailbroken PS5 or no Data Transfer): opening it, and encrypting it again
    enc_decrypting: 'Decrypting your save', enc_checking: 'Checking the save', enc_opened: 'Your save is ready to edit',
    enc_preparing: 'Preparing the save', enc_exported: 'Your encrypted save is ready to download'};
  // GarlicSaves limits the jobs it takes from each sign-in's key: in a download's key requests (key_rate_limited) or in
  // decrypting and encrypting a save (garlic_rate_limited)
  const RATE_LIMITED = 'GarlicSaves is getting too many requests right now, so it is briefly limiting them. Wait a minute and try again. Nothing is wrong with your PS5 or Save Garage.';
  // saves from other platforms (engine/platforms.py and xboxsave.py): the refusals that say the same thing to a player
  const PLAT_DAMAGED = 'This save is damaged, or it wasn’t written by the game, so Save Garage won’t open it.';
  const PLAT_NONE = 'Save Garage found no GTA VI story save in it. Choose a save file, the folder of a save, a zip of saves, or the folder a cloud save download made.';
  const PLAT_BIG = 'That’s too big. Save Garage opens files, folders and zips of up to 64 MB.';
  const PLAT_GONE = 'That file isn’t on this computer any more. Choose it again.';
  const PLAT_FORMAT = 'This save is in another platform’s format than the files around it, so Save Garage leaves it alone.';
  // a model Save Garage no longer adds (garage.py HELD BACK, 1.49.0): the CR5013 crashed the game when called on a PS5
  const GA_HELD_ADD = 'Save Garage no longer adds that vehicle: on a PS5 it crashed the game when it was called.';
  const GA_HELD = 'Save Garage no longer adds this vehicle: on a PS5 it crashed the game when it was called. If the game crashes when you call it, remove it here.';
  const ERR = {
    garlic_unreachable: 'The decryption service (garlicsaves.com) can’t be reached. Check your internet connection, then try again.',
    cancelled: 'You cancelled this task.',
    not_paired: 'This PS5 isn’t paired yet. Pair it first.',
    power_timeout: 'The power-button wait timed out. Go back to the PS5 home screen and try again.',
    key_timeout: 'GarlicSaves’ key service didn’t answer in time. Its worker consoles are busy, so wait a minute and try again. Nothing is wrong with your PS5 or Save Garage.',
    key_rate_limited: RATE_LIMITED,
    // GarlicSaves turned down the key of this computer's sign-in (HTTP 401, or 403 from its API): the job box offers Sign in again
    key_disabled: 'GarlicSaves refused your sign-in for key requests. It may have been turned off, or it may have expired. Sign in again, then try once more.',
    garlic_rate_limited: RATE_LIMITED,
    garlic_key_disabled: 'GarlicSaves refused your sign-in for decrypting and encrypting saves. It may have been turned off, or it may have expired. Sign in again, then try once more.',
    // GarlicSaves (or Cloudflare in front of it) answered a decrypt, encrypt or re-sign with an HTTP 5xx
    garlic_unavailable: 'GarlicSaves’ servers are down or overloaded right now. Nothing is wrong with your PS5 or Save Garage. Wait a few minutes, then try again.',
    not_signed_in: 'Sign in to GarlicSaves first. Save Garage needs your sign-in to pair, download, save edits and send saves back.',
    console_timeout: 'The PS5 didn’t answer. Go back to the PS5 home screen, make sure no other tool is using Data Transfer, and try again.',
    console_rejected: 'The PS5 refused the request. Sign in with the account you paired with, or pair again.',
    no_gta_save: 'No GTA VI save was found on the PS5. Save once in the game, then try again.',
    no_story_slot: 'No story save was found. Save once in story mode, then try again.',
    no_pending_download: 'No downloaded save is waiting to be decrypted. Click Download save to copy your saves from the PS5.',
    // sending to another account on the PS5: GarlicSaves' resign failed, or the copy didn't check out (nothing was sent)
    resign_failed: 'GarlicSaves couldn’t sign the saves for the other account, so nothing was sent. Try again in a minute.',
    // GarlicSaves kept sending back a damaged copy of every story save in the download (issue #11)
    decrypt_bad: 'None of the saves in this download could be read, even after asking GarlicSaves to decrypt them again. The saves on your PS5 are fine. Wait a few minutes, then download again.',
    decrypt_failed: 'GarlicSaves couldn’t decrypt any of the saves in this download. The saves on your PS5 are fine. Wait a few minutes, then download again.',
    pair_failed: 'Pairing failed or timed out. Start pairing again.',
    save_layout_changed: 'The save layout is different from what this editor knows. Download again. If it still fails, the editor needs an update.',
    save_verify_failed: 'A value in the save didn’t match what was expected. Download again and redo the edit.',
    save_stale_item: 'Some values changed since this page loaded them. Reload the page and redo the edit.',
    save_protected_stat: 'That stat is kept in sync by the Money tab and can’t be edited directly.',
    save_bad_value: 'One of the new values isn’t valid for its field.',
    save_out_of_range: 'One of the new values is outside the allowed range.',
    save_bad_time: 'The time of day needs an hour from 0 to 23 and a minute from 0 to 59.',
    save_fog_version: 'This save’s map data has a version Save Garage doesn’t know yet, so the map is left alone.',
    save_fog_entry: 'An entry in this save’s map data doesn’t look the way Save Garage expects, so the map is left alone.',
    save_fog_repeat: 'This save’s map data lists a region twice, so the map is left alone.',
    save_fog_leave_visited: 'The region to leave is visited already in this save, so it can’t be left for the game. Pick another one.',
    save_fog_leave_revealed: 'The region to leave is already revealed on this save’s map, and a revealed region can’t be covered again. Pick one that isn’t revealed yet.',
    save_teleport_no_player: 'This save has no player position yet, so where the player loads in can’t be changed.',
    save_teleport_character: 'The player in this save isn’t the character the save was made as, so the position is left alone.',
    save_teleport_water: 'That point is water, with no walkable ground, so the position is left alone.',
    save_teleport_no_ground: 'There is no walkable ground at that point, so the position is left alone.',
    save_teleport_below_ground: 'The height asked for is under the walkable ground there, so the position is left alone.',
    save_attributes_layout: 'This character’s attributes don’t have the 37 values Save Garage expects, so they are left alone.',
    save_relationship_locked: 'The game has locked the relationship at this point in the story, so it can’t be changed.',
    save_relationship_disabled: 'The game has switched the relationship off at this point in the story, so it can’t be changed.',
    save_no_vest: 'This character wears no armour and has no vest in the wardrobe to put on.',
    save_armour_layout: 'This character’s body armour doesn’t look the way Save Garage expects, so it is left as it is.',
    save_guns_layout: 'This character’s inventory doesn’t look the way Save Garage expects, so no guns are added.',
    save_inventory_damaged: 'This character’s inventory already breaks a rule the game keeps, such as an item listed twice, so it is left alone to keep it safe.',
    save_not_repairable: 'This character’s inventory breaks a rule that can’t be repaired safely, so it is left as it is.',
    save_inventory_ok: 'This character’s inventory already keeps the game’s rules, so there is nothing to fix.',
    save_item_limit: 'There isn’t room in the inventory for all of these. Save Garage fills a character’s inventory up to 5,328 slots, the most a save has been tested with on a PS5. Pick fewer.',
    save_not_offered: 'That item can’t be added to this character. Reload the page and try again.',
    save_items_layout: 'This character’s inventory doesn’t look the way Save Garage expects, so no items are added.',
    save_consumables_layout: 'This character’s inventory doesn’t look the way Save Garage expects, so its consumables are left as they are.',
    save_ammo_layout: 'This character’s inventory doesn’t look the way Save Garage expects, so missing ammo is left as it is.',
    save_outfits_layout: 'The saved outfits in this save don’t look the way Save Garage expects, so none are added.',
    save_unverified_slot: 'This item’s slot is unverified, so it wasn’t equipped. Tick “I understand this slot is unverified” under Equip item by hash.',
    save_not_owned: 'The character doesn’t have this item, so it wasn’t equipped.', save_no_wardrobe_row: 'The item has no wardrobe row at its own slot, so it wasn’t equipped.',
    save_unknown_item: 'Save Garage doesn’t know this item, so it wasn’t equipped.', save_not_compatible: 'This item isn’t for this character.',
    save_bad_hash: 'That item hash isn’t valid.', save_unknown_state: 'How a garment is worn isn’t known, so nothing was written. For an edited outfit, tick “Write unverified …” in the Outfit editor, or remove it.', save_equip_layout: 'The wardrobe or the worn outfit in this save doesn’t look the way Save Garage expects, so nothing was equipped.',
    save_kept_elsewhere: 'The game keeps what is worn at that item’s slot outside the outfit in this save (as for hats and glasses), so it wasn’t equipped.',
    save_same_slot: 'Two items for the same slot were staged under Equip item by hash; only one can be worn.',
    // Story hairstyles (storyhair.py)
    save_no_hair: 'No hairstyle of Lucia’s was found in this save, so her hair is left as it is.',
    save_hair_layout: 'Lucia’s hair in this save doesn’t look the way Save Garage expects, so it is left as it is.',
    // the Outfit editor (outfiteditor.py): the editor's own check shows these per slot before saving
    save_unverified_garment: 'An edited outfit holds a garment the game hasn’t written for this character. Remove it in the Outfit editor.',
    save_unknown_label: 'An edited outfit has a name the game doesn’t use for it. Pick another name in the Outfit editor, or tick “Write unverified …”.',
    save_unverified_flag: 'An edited outfit’s flag has a value no game-written record shows. Set it back in the Outfit editor.',
    save_bad_label: 'An edited outfit has a name the game has no text for. Pick another name in the Outfit editor.',
    save_bad_state: 'How a garment is worn (StateName) is a value the game never writes, so nothing was written.',
    save_hides_outfit: 'A garment in the edit made the game hide a whole outfit on a PS5, so nothing was written. Remove it.',
    save_slot_clash: 'An edited outfit has two garments for the same part of the body, which hides it in the game. Keep one of them.',
    save_unnamed_outfit: 'An edited outfit with garments has no name. Pick a name in the Outfit editor.',
    save_too_many_kits: 'An edited outfit has too many garments.',
    save_slot_worn: 'That outfit slot is the one the character is wearing, so the Outfit editor won’t change it.',
    save_outfit_slot_twice: 'The same outfit slot is set in the Outfit editor and cleared under Saved outfits. Keep one of the two.',
    save_gun_not_owned: 'A part or kit is for a gun this character doesn’t have. Pick the gun under Weapons too.',
    save_no_base_kit: 'A part is for a gun with no standard kit to fit it on. Pick the gun’s standard kit too.',
    save_guid_overflow: 'This save has no room left for new item IDs, so nothing is added.',
    // the Garage (garage.py): the page keeps to both, so these come only from a save that changed in between
    save_vehicle_limit: 'More than the 40 vehicles the phone lists. Pick fewer cars.',
    save_garage_layout: 'This save’s garages and vehicles don’t look the way Save Garage expects, so the Garage is left as it is.',
    save_no_free_spot: 'No free spot. Give a garage under Garages and properties first.',
    save_model_not_garageable: 'That vehicle isn’t one the game keeps in a garage — an aircraft, boat, train, or a military, emergency or service vehicle. The game has no story-mode way to own one, so a car added from it has no wheels and can stop the save loading. Turn on Experimental to add it anyway, then load the game to check.',
    save_no_parts_record: 'No game save has a parts record for that car yet, so it would arrive without wheels. Turn on Experimental to add it anyway.',
    save_edition_not_delivered: 'The game delivers the GTA+ Elegy itself. One added here showed on the map but not in its garage. Turn on Experimental to add it anyway.',
    save_model_held_back: GA_HELD_ADD,
    save_no_police_build: 'Save Garage has no police parts list for that car. Only the Tempesta and the ’19 Buffalo can have the police look.',
    save_no_police_variant: 'That police car isn’t one Save Garage can add for this model.',
    save_tracker_too_early: 'Not available yet: this save is from before Randy’s showroom contact.',
    save_ps5_only: 'PS5-only feature (JSAV / ASAV v1). Xbox, VIctory, and Whiplash saves are ignored.',
    save_story_hash_protected: 'A story-only mission hash was protected and left untouched.',
    save_tracker_layout: 'This save’s unlock lists don’t look the way Save Garage expects, so this is left alone.',
    save_record_shared: 'That car shares its record with another vehicle, so Save Garage won’t remove it. Reload the page and try again.',
    save_vehicle_active: 'That car is the one the game has a character driving, and the only one it tracks, so Save Garage leaves it. Switch to another car in the game and save, then try again.',
    save_remove_unsupported: 'That car has parts Save Garage doesn’t recognise, so it won’t remove it rather than risk the save. Reload the page and try again.',
    save_bad_spot: 'That spot isn’t one a car can go in. Reload the page and try again.',
    save_bad_plate: 'A plate needs 1 to 3 letters or numbers left of the state emblem, and takes up to 3 right of it.',
    save_plate_too_long: 'A plate takes up to 3 letters or numbers on each side of the state emblem.',
    save_plate_characters: 'A plate takes only the letters A to Z and the numbers 0 to 9.',
    save_plate_right_short: 'To stay on the car in game, a plate needs 3 letters or numbers on the right of the state emblem (the left side can be shorter). For example “AB CDE”, not “ABC DE”.',
    // the Autosave goes back into a fixed 2 MiB file: an edit that makes it bigger than this is refused (app.py)
    save_autosave_too_big: 'The Autosave would get too big to send back: at most 2,080,000 bytes fit. Make these edits on a manual save instead, or add fewer items.',
    save_cheats_layout: 'This save’s cheat lists don’t look the way Save Garage expects, so they are left alone.',
    save_unlock_layout: 'This save’s unlock lists don’t look the way Save Garage expects, so the weapon variants are left as they are.',
    save_read_only: 'That part of the save is read-only.',
    save_not_editable: 'Only numbers and true/false values can be changed.',
    save_bad_request: 'The edit didn’t match this save. Reload the page and try again.',
    // Missed events (socialposts.py): No Paws Clause's re-offer, on a save that doesn't read missed or isn't laid out as expected
    save_event_not_missed: 'This save doesn’t show this event as missed, so it is left as it is.',
    save_event_layout: 'This part of the save doesn’t look the way Save Garage expects, so this event is left as it is.',
    // Story fixes (storyfixes.py): the save isn't in the state the fix repairs, or the fix isn't one Save Garage knows
    save_fix_not_applicable: 'This save isn’t stuck the way this fix repairs, so it is left as it is.',
    save_unknown_fix: 'Save Garage doesn’t know this story fix. Reload the page and try again.',
    no_change: 'Nothing changed. Edit a value first.',
    port_in_use: 'Ports 1004 to 1006 are already in use. Close any other save-transfer tool or another copy of Save Garage.',
    upload_incomplete: 'Only part of the save reached the PS5. Your backup is safe, so send it again.',
    // a file from this computer, or putting it into a save of a download (pull request #34)
    invalid_recovery_file: 'That file isn’t a decrypted GTA VI story save Save Garage can open. Choose memory.dat or a SARC file, such as SARC0001, of up to 32 MB.',
    incomplete_backup: 'The backup on this computer doesn’t match what was downloaded. Keep the saves on your PS5 and download them again.',
    recovery_import_failed: 'Your file couldn’t be checked once it was in the save, so nothing changed. Try again.',
    recovery_interrupted: 'Putting your file into the save was stopped, so nothing changed.',
    bad_slot: 'That save isn’t there any more. Reload the page, then choose again.',
    delete_failed: 'Could not delete that item right now. Close anything using it and try again.',
    selection_changed: 'What’s open here changed, in another tab or after a restart. Reload the page, then try again.',
    // an encrypted PS5 save (jailbroken PS5 or no Data Transfer; engine/encsave.py)
    enc_not_image: 'That isn’t an encrypted PS5 save as it comes off the PS5. Choose a file such as sdimg_SAVEDATASARC0001 or sdimg_sce_sdmemory, the folder it is in, or a zip of that folder.',
    enc_bad_name: 'Keep the file’s name as it was on the PS5, such as sdimg_SAVEDATASARC0001 or sdimg_sce_sdmemory, so Save Garage knows which save it is.',
    enc_decrypted: 'That save is decrypted already. Open it with Open a save file instead.',
    enc_none: 'Save Garage found no GTA VI story save in it. Choose sdimg_SAVEDATASARC0001 to sdimg_SAVEDATASARC0014 or sdimg_sce_sdmemory, or the folder they are in.',
    enc_too_big: 'That’s too big. Save Garage opens one encrypted save, or a zip of the save folder of up to 192 MB.',
    enc_two_copies: 'That zip holds two copies of the same save. Zip only one save folder.',
    enc_no_upload: 'That file isn’t on this computer any more. Choose it again.',
    enc_decrypt_bad: 'GarlicSaves couldn’t give back a readable copy of this save, even after asking again. The save on your PS5 is fine. Wait a few minutes, then try again.',
    enc_decrypt_failed: 'GarlicSaves couldn’t decrypt this save. The save on your PS5 is fine. Wait a few minutes, then try again.',
    enc_no_keystone: 'The decrypted copy has no keystone file. A PS5 deletes a save that comes back without it, so Save Garage won’t use this copy. Try again later.',
    enc_no_sfo: 'The decrypted copy has no param.sfo, so Save Garage can’t encrypt it again for your PS5. Try again later.',
    enc_no_template: 'The decrypted copy has no chives.dat, so Save Garage can’t encrypt it again for your PS5. Try again later.',
    enc_no_layout: 'The decrypted copy has no chives.json, so Save Garage can’t encrypt it again for your PS5. Try again later.',
    enc_bad_template: 'The save’s own container can’t be read, so Save Garage won’t write it back.',
    enc_bad_sfo: 'The save’s param.sfo can’t be read, so Save Garage can’t tell which PS5 user it belongs to.',
    enc_no_account: 'The save’s param.sfo has no account ID, so Save Garage can’t tell which PS5 user to encrypt it for.',
    enc_bad_account: 'An account ID is 16 hex digits, 0 to 9 and A to F, in the order param.sfo keeps them.',
    enc_bad_checksum: 'The save’s header doesn’t add up, so Save Garage won’t write it back.',
    enc_size_changed: 'The encrypted save came back a different size from the one you opened, so it wasn’t kept. Try again.',
    // the image's allocation (engine/encsave.py check_allocation; CE-100028-1, found by someasshole)
    enc_bad_layout: 'The decrypted copy describes its image in a way that doesn’t add up, so Save Garage won’t encrypt it. The save on your PS5 is unchanged. Try again later.',
    enc_bad_result: 'The encrypted save that came back isn’t a whole PS5 save image, so it wasn’t kept. Try again.',
    enc_not_open: 'No encrypted save is open. Open one first.',
    enc_no_export: 'There’s no encrypted file to download yet. Encrypt the save first.',
    upload_failed: 'Sending failed. Check the PS5 and the network, then try again.',
    download_failed: 'The download failed. Go back to the PS5 home screen and try again.',
    // saves from other platforms, and the key file the Xbox format needs (docs/API.md, "Saves from other platforms")
    platform_no_saves: PLAT_NONE, xbox_not_a_save: PLAT_NONE, platform_too_big: PLAT_BIG, xbox_too_big: PLAT_BIG, xbox_bad_upload: PLAT_BIG,
    xbox_bad_header: PLAT_DAMAGED, xbox_bad_checksum: PLAT_DAMAGED, xbox_truncated: PLAT_DAMAGED, xbox_bad_tag: PLAT_DAMAGED,
    xbox_bad_padding: PLAT_DAMAGED, xbox_bad_lz4: PLAT_DAMAGED, xbox_bad_header_blob: PLAT_DAMAGED, xbox_size_mismatch: PLAT_DAMAGED, xbox_not_jsav: PLAT_DAMAGED,
    xbox_bad_jsav: PLAT_DAMAGED, xbox_container_mismatch: PLAT_DAMAGED, platform_bad_manifest: PLAT_DAMAGED,
    platform_missing_blob: PLAT_DAMAGED, platform_slot_mismatch: PLAT_DAMAGED, platform_header_mismatch: PLAT_DAMAGED,
    platform_no_such_save: PLAT_GONE, platform_no_upload: PLAT_GONE, platform_no_export: PLAT_GONE, xbox_no_import: PLAT_GONE,
    platform_not_xbox: PLAT_FORMAT, platform_not_ps5: PLAT_FORMAT,
    xbox_unknown_version: 'This save is in a form Save Garage doesn’t know yet.', xbox_unknown_flags: 'This save is in a form Save Garage doesn’t know yet.',
    xbox_not_story: 'This is the game’s profile or settings, not a story save.',
    xbox_header_blob_only: 'This is the Save Game Header. Choose the Save Game Data file next to it, or the folder that holds both.',
    platform_bad_zip: 'Save Garage won’t open this zip: it holds a link, an encrypted file or a name that could leave its folder.',
    platform_jsav_name: 'The name of this decrypted save doesn’t say which save it is. Rename it memory.dat or a SARC name, such as SARC0001, then open it again.',
    platform_json_only: 'This is save data as text. Open the decrypted save file instead.',
    platform_not_a_profile: 'That holds no saves of VIctory or Whiplash. Choose the zip that F1, then EXPORT SAVE makes, or the game’s 7952987A folder or a zip of it.',
    platform_need_profile: 'VIctory’s import replaces all your saves, so it needs the zip of them. Choose your zip, or choose This save only.',
    platform_bad_slot: 'Choose the slot of a story save.',
    xbox_keys_missing: 'This needs the key file. Set it up first.',
    xbox_keys_unknown: 'That file doesn’t hold the values Save Garage checks for, so it wasn’t kept. Choose gta6_save_tool.py from alfizari’s GTA-6-Save-decrypt.',
    xbox_keys_download: 'The key file couldn’t be downloaded from GitHub. Check your internet connection, then try again, or load the file yourself.',
    xbox_verify_failed: 'The file Save Garage wrote didn’t give your save back when it was read again, so it wasn’t kept. Try again.',
    // the PS5 asked for IPv6 data, psutil couldn't be loaded and Windows' own adapter list couldn't be read (PR #18)
    adapter_query_failed: 'Windows couldn’t list this computer’s network adapters. Unzip the whole Save Garage download into a new folder and start it from there.',
    tool_failed: 'Save processing failed. Open the details below.',
    internal: 'Something went wrong. Open the details below.',
    busy: 'Another task is running. Wait for it to finish.',
    bad_request: 'That choice is no longer available. Start the download again.',
    no_console: 'No PS5 selected. Connect first.',
    no_session: 'No save downloaded yet.',
    nothing_to_upload: 'There are no saved edits to send.',
    console_not_found: 'No PS5 answered at that address. Check the IP address and that the PS5 is on.',
    no_update: 'There’s no update ready to install.',
    not_installable: 'This copy of Save Garage can’t install updates itself. Download the new version from the release page.',
    request_failed: 'Save Garage didn’t answer. Check that it is still running.'};
  // why an update was refused or rolled back (state.update.error), after "Update failed:"
  const UPD_WHY = {
    network: 'the download didn’t finish', unsigned: 'the release isn’t signed', bad_signature: 'the release signature isn’t valid',
    bad_version: 'the release files carry the wrong version', no_asset: 'the release has no download for this computer',
    bad_checksum: 'the download doesn’t match its signed checksum', too_large: 'the download is larger than allowed',
    bad_archive: 'the download holds unsafe files', bad_package: 'the download isn’t a Save Garage build for this computer',
    disk: 'the update couldn’t be saved on this computer', install_failed: 'the new version couldn’t be put in place',
    start_failed: 'the new version didn’t start', internal: 'something went wrong'};
  const RELEASES = 'https://github.com/NotHGM/save-garage/releases';
  // why a GarlicSaves sign-in stopped (state.garlic.signin.error; {0} is the HTTP status of GarlicSaves' answer)
  const SIGNIN_ERR = {
    unreachable: ERR.garlic_unreachable, rate_limited: RATE_LIMITED,
    expired: 'The code expired before the sign-in was approved. Start again for a new code.',
    refused: 'GarlicSaves refused the sign-in. If you didn’t mean to turn it down, start again.',
    unavailable: 'GarlicSaves couldn’t handle the sign-in just now (HTTP {0}). Try again in a few minutes.',
    bad_answer: 'GarlicSaves sent an answer Save Garage doesn’t understand (HTTP {0}). Try again later. If it keeps happening, Save Garage may need an update.',
    bad_link: 'GarlicSaves sent a sign-in link that isn’t a web address, so Save Garage won’t open it. Try again later. If it keeps happening, Save Garage may need an update.',
    not_saved: 'Save Garage couldn’t save the sign-in in its data folder. Check that the folder can be written to, then sign in again.',
    internal: 'Something went wrong while signing in. Try again.'};
  const signinError = s => (SIGNIN_ERR[s.error] || SIGNIN_ERR.internal).replace('{0}', Number.isInteger(s.http) ? s.http : '?');
  // the step to come back to after signing in, for a job that needs the sign-in
  const SIGNIN_BACK = {pair: 'pair', download: 'download', 'retry-decrypt': 'download', patch: 'edit', upload: 'send', restore: 'send',
    'enc-export': 'edit'};
  // a sign-in link GarlicSaves gave (the server only passes on http and https addresses; checked again here)
  const webLink = v => typeof v === 'string' && /^https?:\/\/[!-~]+$/i.test(v) ? v : null;

  const IPV4_KEY = 'save-garage-ipv4-send';     // IPv4 send-back (issue #48), on or off, kept across starts
  const GLOBAL_IPV6_KEY = 'save-garage-global-ipv6';   // global IPv6 send-back (issue #56), on or off, kept across starts
  const S = {
    state: null, failures: 0, offline: false, manualView: null, consoles: null, searching: false, mainKey: '',
    slot: null, tab: 'overview', detail: {}, stats: {}, comp: {}, trophies: {}, world: {}, sd: {}, stuntSel: {}, stuntKeys: {}, drafts: {}, sig: '', deleted: false, reviewOpen: false,
    preview: {}, compExp: {}, keep: {}, items: {}, catalog: null, garments: null, outfitArt: null,
    sm: {giver: '', chapter: '', protagonist: '', trophy: '', timeSensitive: false, q: ''},
    wd: {who: 'lucia', sub: 'clothing', cat: 'tops', gearCat: 'weapons', q: '', gun: null, partKind: '', game: false, story: false, watch: false, view: 'grid', ofQ: '', ofFilter: 'all', ofOpen: {}, limit: 120},
    garage: {}, ga: {q: '', cls: '', seen: false, view: 'grid', limit: 60, exp: false, target: null, replaceFor: null, open: {},
                     sub: 'mine', mineQ: '', garageKey: '', looseFilter: '', propFilter: 'all'},
    find: {q: '', varies: true, named: false, game: false, limit: 150}, lastJob: '', localError: null,
    restarting: null, updAuto: null, signinFor: null, lastSignin: null, copyOpen: false, copyBusy: false, copyTo: {}, sideFrom: null, stall: null,
    ipv4: (() => { try { return localStorage.getItem(IPV4_KEY) === '1'; } catch { return false; } })(),
    globalIpv6: (() => { try { return localStorage.getItem(GLOBAL_IPV6_KEY) === '1'; } catch { return false; } })(),
    overwrite: false,
    reuse: false, pick: null,
    found: null, plat: {}, keysBusy: null, keysError: null, journeyFrom: null};   // saves from other platforms: what a file holds, where a save goes, the key file, a save on its way to a PS5

  // ------------------------------------------------------------ api
  async function api(path, body) {
    const post = body !== undefined;
    const binary = body instanceof Blob;
    const r = await fetch(path, post
      ? {method: 'POST', headers: {'Content-Type': binary ? 'application/octet-stream' : 'application/json'}, body: binary ? body : JSON.stringify(body), signal: AbortSignal.timeout(90000)}
      : {cache: 'no-store', signal: AbortSignal.timeout(30000)});
    let data = null;
    try { data = await r.json(); } catch { /* empty body */ }
    if (!r.ok) {
      const e = new Error((data && data.error) || 'request_failed');
      e.code = (data && data.error) || 'request_failed';
      e.detail = data && data.detail;
      throw e;
    }
    return data;
  }

  async function act(path, body, after) {
    S.localError = null;
    try {
      const out = await api(path, body ?? {});
      if (after) after(out);
    } catch (e) {
      S.localError = {code: e.code || 'request_failed', detail: e.detail || ''};
      renderJob();
    }
  }

  // kind: ok, info or error (an error message from ERR when not given)
  function toast(msg, kind) {
    const k = kind || (Object.values(ERR).includes(msg) ? 'error' : 'info');
    toastEl.className = 'toast ' + k + ' show';
    toastEl.innerHTML = `${ic({ok: 'check-circle', error: 'danger'}[k] || 'info')}<span>${esc(msg)}</span>`;
    clearTimeout(toast.t);
    toast.t = setTimeout(() => toastEl.classList.remove('show'), 4200);
  }

  // ------------------------------------------------------------ state
  const slotsSig = st => (st.slots || []).map(s => s.file + ':' + s.revision).join('|') + '|' + st.entryId + '|' + (st.draftSession || '');
  const slotOf = file => (S.state?.slots || []).find(s => s.file === file);
  const running = () => S.state?.job?.status === 'running';
  const label = s => s.file === 'sdimg_sce_sdmemory' || (s.xboxContainer && s.inner === 'SARC0015') ? 'Autosave' : 'Manual save';
  const missionName = s => String(s.subtitle || s.file).replace(/^\(Autosave\)\s*/, '');
  // a slot left out of the download because it couldn't be read (state.skipped): its title, else its file's number
  const skippedName = s => s.subtitle ? missionName(s) : s.file.replace(/^sdimg_(SAVEDATA)?/, '');
  // the steps: a Save Garage from before 1.30.0 has no GarlicSaves sign-in (no state.garlic), so no Sign in step either
  const stepsOf = st => xboxUI() ? window.SGXboxFlow.steps : st?.garlic ? STEPS : STEPS.filter(([id]) => id !== 'signin');
  const stepNo = (id, st) => stepsOf(st).findIndex(([x]) => x === id) + 1;
  // pairing, downloads, saving edits and sending go through GarlicSaves: without a sign-in the page asks for one first
  const mustSignIn = st => !!(!st?.localEdit && st?.garlic && !st.garlic.signedIn);

  // views outside the steps, opened from the masthead, the footer or a Help link; the steps stay as they are under them
  const SIDE = ['credits', 'help', 'usage'];
  // the screen to show: Credits or Help when one was opened, else the step the flow is at
  // the experimental Xbox cloud transfer (pull request #120, ui/xbox-download.js): only on Windows, once chosen there;
  // everywhere else this is false and the steps below are the PS5's, as before
  const xboxUI = () => window.SGPlatformChoice?.getPlatform() === 'xbox';
  const viewFor = st => SIDE.includes(S.manualView) ? S.manualView : flowView(st);
  function flowView(st) {
    if (xboxUI()) return window.SGXboxFlow.getStep();
    if (st.xboxCloudSession && S.manualView === 'connect') return 'connect';
    if (st.localEdit) return 'edit';
    const job = st.job || {};
    if (job.status === 'running') return {pair: 'pair', download: 'download', patch: 'edit', restore: 'send', upload: 'send'}[job.kind] || 'edit';
    const ok = id => available(id, st), mv = SIDE.includes(S.manualView) ? S.sideFrom : S.manualView;   // under Credits or Help: the step it was opened from
    if (mv && ok(mv)) return mv;
    if (!st.console) return 'connect';
    if (mustSignIn(st)) return 'signin';
    if (!st.paired) return 'pair';
    if (!st.hasSession) return 'download';
    if (job.kind === 'upload' && job.stage === 'uploaded') return 'send';
    return 'edit';
  }

  function available(id, st) {
    if (st.localEdit) return id === 'edit';
    return {connect: true, signin: !!st.garlic, pair: !!st.console, download: !!(st.console && st.paired), edit: !!st.hasSession, send: !!st.hasSession}[id];
  }

  // ---- a new version under an open page (issue #84). "Restart now" installs an update while this page stays open, and
  // the page used to carry on as it was: the old app.js, i18n.js and stylesheets against the new engine, so the new
  // version's data showed in the old layout (1.43.7's own Consumables tab never appeared; its picks still counted on
  // Ammo) until Save Garage was closed and opened again. The ?v= on the script and style URLs (engine/app.py) only
  // helps once the page loads again. So when /api/state reports another version than this page is from, the page
  // reloads itself, once per version, and carries over in sessionStorage what the reload would otherwise lose: the edits
  // that weren't saved, the open save and tab, and the PS5 to pick again (as Restart now does without a reload).
  const CARRY_KEY = 'save-garage-reload';       // {sig, drafts, slot, tab, host}, read back by takeCarry at start
  let pageVersion = PAGE_VERSION, reloading = false;
  // reload for st.version; false (stay on this page) when it already reloaded for that version, so a page that still
  // comes back old never loops, or when this browser keeps nothing in sessionStorage, so no edit is lost
  function reloadForVersion(st) {
    try {
      if (sessionStorage.getItem(CARRY_KEY + '-for') === st.version) return false;
      const keep = S.restartDrafts || {sig: S.sig, drafts: S.drafts, slot: S.slot};      // Restart now kept them already
      sessionStorage.setItem(CARRY_KEY, JSON.stringify({sig: keep.sig, drafts: keep.drafts, slot: keep.slot, tab: S.tab,
        host: S.restarting?.host || null}));
      sessionStorage.setItem(CARRY_KEY + '-for', st.version);
    } catch { return false; }                    // private mode, or no room for the drafts
    reloading = true;                            // the edits are carried over, so beforeunload doesn't ask
    location.reload();
    return true;
  }
  // after reloadForVersion: what the page before the reload had. The drafts come back through restartDrafts (only onto
  // the same download, see onState) and the PS5 through restarting, as after Restart now.
  function takeCarry() {
    let c = null;
    try { c = JSON.parse(sessionStorage.getItem(CARRY_KEY) || 'null'); sessionStorage.removeItem(CARRY_KEY); } catch { return; }
    if (!c || typeof c !== 'object') return;
    if (c.drafts && typeof c.drafts === 'object') S.restartDrafts = {sig: c.sig, drafts: c.drafts, slot: c.slot};
    if (SECTIONS.some(([id]) => id === c.tab)) S.tab = c.tab;
    if (typeof c.host === 'string' && c.host) S.restarting = {from: null, host: c.host, down: true, at: Date.now()};
  }

  function onState(st) {
    pageVersion ||= st.version;                  // an engine that doesn't version the URLs: the first version this page saw
    if (st.version && st.version !== pageVersion && !st.update?.restarting && reloadForVersion(st)) return;
    if (S.restarting && (S.restarting.down || st.version !== S.restarting.from) && !st.update?.restarting) {
      const host = S.restarting.host;           // Save Garage is back after Restart now: check the service, pick the PS5 again
      S.restarting = null;
      api('/api/network', {}).catch(() => {});
      if (host && !st.console) {
        api('/api/console', {host}).then(next => { S.manualView = null; onState(next); }).catch(() => onState(st));
        return;
      }
    }
    const prevJob = S.lastJob;
    const job = st.job || {};
    const jobKey = job.id + ':' + job.status;
    const sig = slotsSig(st);
    if (prevJob && prevJob !== jobKey && job.kind === 'recover' && job.status === 'done') {
      S.journeyFrom = otherPlatform(returnFrom) ? returnFrom : null;      // a save from another platform: its last step is Send back
      returnFile = null; returnTarget = null; returnFrom = null;
    }
    if (sig !== S.sig) {                         // new download: forget per-save data
      S.copyOpen = false; S.copyTo = {}; S.deleted = false;
      const recovered = st.recoveredFrom && st.recoveredFrom === S.state?.draftSession;   // a recovery made from what was open
      const keepDrafts = recovered ? Object.fromEntries(Object.entries(S.drafts).filter(([file]) => file !== st.recoveredSlot)) : {};
      S.sig = sig; S.detail = {}; S.stats = {}; S.comp = {}; S.trophies = {}; S.world = {}; S.sd = {}; S.stuntSel = {}; S.stuntKeys = {}; S.drafts = keepDrafts; S.items = {}; S.garage = {}; S.preview = {};
      eqForget(); oeForget();                  // Equip by hash and Outfit editor caches: an old save's slots must never seed a new one
      const slots = sortedSlots(st);
      S.slot = recovered && slots.some(x => x.file === st.recoveredSlot) ? st.recoveredSlot : slots.length ? slots[0].file : null;
    }
    if (S.restartDrafts && st.hasSession && !st.update?.restarting && !S.restarting) {
      if (S.restartDrafts.sig === sig) {
        S.drafts = S.restartDrafts.drafts;
        S.slot = S.restartDrafts.slot;
      }
      S.restartDrafts = null;
    }
    if (returnFile && !st.localEdit && sig !== S.returnSession) {
      S.returnSession = sig;
      returnTarget = st.slots?.find(x => x.inner === returnFile.name)?.file || null;
      if (returnTarget) S.slot = returnTarget;
    }
    S.state = st;
    window.SGPlatformChoice.setSupported(st.xboxCloud?.supported === true);
    window.SGXboxFlow.update(st);
    if (supportDlg?.dataset.mode === 'ask' && job.status === 'running') supportClose();   // never during a job
    if (prevJob && prevJob !== jobKey && job.status === 'done') jobDone(job);
    if (prevJob && prevJob !== jobKey && job.status === 'error') { S.localError = null; pendingReturnAfterSave = false; }
    const downloadFailed = !!(prevJob && prevJob !== jobKey && job.kind === 'download' && job.status === 'error');
    S.lastJob = jobKey;
    const signin = st.garlic?.signin?.status;
    if (S.lastSignin && S.lastSignin !== 'done' && signin === 'done') signedIn();
    S.lastSignin = signin || null;
    trackStall(job);
    // edits being saved make any export made before them out of date: its download goes (the destination picked stays).
    // Cleared while the save runs, not when it ends, so an export made after it is never cleared.
    if ((job.kind === 'patch' || job.kind === 'restore') && job.status === 'running') for (const P of Object.values(S.plat || {})) { P.result = null; P.error = null; }
    for (const s of st.slots || []) seedDraft(s);
    renderStatus();
    renderFoot();
    renderRoute();
    renderMain();
    if (downloadFailed) showPendingDecrypt(main.querySelector('[data-pending-decrypt]'));
    for (const btn of $$('[data-act="retry-decrypt"]')) btn.disabled = running();
    renderSigninLeft();
    renderJob();
    renderPending();
  }

  // a sign-in just went through: say so, then go back to what needed it (or on to the next step)
  function signedIn() {
    passed('Signed in', 'GarlicSaves approved Save Garage on this computer.');
    S.manualView = S.signinFor || null;
    S.signinFor = null; S.localError = null; S.mainKey = '';
    if (returnFile) setTimeout(() => autoPackReturn(S.state), 0);
  }

  // show the sign-in step; back: the step that needed the sign-in, to return to once signed in; start: begin at once
  function goSignIn(back, start) {
    S.localError = null; S.signinFor = back || S.signinFor || null; S.manualView = 'signin'; S.mainKey = '';
    renderRoute(); renderMain(); renderSigninLeft(); renderJob(); renderPending(); main.focus();
    if (start) {
      act('/api/signin', {}, g => { if (S.state) S.state.garlic = g; S.mainKey = ''; renderStatus(); renderMain(); renderSigninLeft(); });
    }
  }

  function jobDone(job) {
    const s = slotOf(S.slot);
    const msg = {pair: 'PS5 paired. Next: download your save.', download: 'Save downloaded. Pick what to change.',
                 patch: 'Edits saved. Send the save back when you’re done.',
                 restore: job.slotFile ? 'This save’s original is back in place. Send the save back to the PS5 to undo its edits.'
                   : 'Originals are back in place. Send them to the PS5 to undo your edits.', upload: 'Save sent to the PS5.'}[job.kind];
    // the drafts of the saves put back go once more: a poll while the job ran seeded them from the edits saved until then
    if (job.kind === 'restore') dropDrafts(job.slotFile ? [job.slotFile] : (S.state?.slots || []).map(x => x.file));
    if (job.kind === 'enc-open') {               // an encrypted save decrypted and open: on to editing it
      passed('Save decrypted', 'Edit it, then encrypt it again for your PS5');
      S.manualView = 'edit'; S.mainKey = '';
    } else if (job.kind === 'enc-export') {
      passed('Save encrypted', 'Download it, then copy it back over the original');
      S.mainKey = '';
    } else if (job.kind === 'patch' && S.state?.localEdit) {
      if (pendingReturnAfterSave) { pendingReturnAfterSave = false; setTimeout(() => localFileAction('local-return'), 0); }
      else passed('Edits saved', 'Edits saved on this computer');
    } else if (job.kind === 'recover') {
      S.manualView = 'send'; S.mainKey = '';
      api('/api/state?verifyBackup=1').then(st => { if (S.manualView === 'send') onState(st); }).catch(() => {});
      passed('Ready to send to your PS5', 'Your edited save is packed and ready to send back');
    } else if (job.kind === 'patch') passed('Edits saved', 'Ready to send back to your PS5');
    else if (job.kind === 'upload') passed('Save delivered', 'Load it in GTA VI to check your changes');
    else if (msg) toast(msg);
    if (job.kind === 'download') S.reuse = false;
    if (job.kind === 'pair' || job.kind === 'download') {   // on to the next step; under Help or Credits, once that is closed
      if (SIDE.includes(S.manualView)) S.sideFrom = null; else S.manualView = null;
      if (returnFile) setTimeout(() => autoPackReturn(S.state), 0);
    }
    if (job.kind === 'upload') { S.deleted = false; S.journeyFrom = null; supportSoon(); }
  }

  // an upload that sits at "PS5 connected" and doesn't move on: since when, by this page's clock (from the first poll
  // that saw it), so renderStall can show the network checklist after about a minute (issue #31)
  function trackStall(job) {
    if (job.kind !== 'upload' || job.status !== 'running' || job.stage !== 'console_connected') S.stall = null;
    else if (S.stall?.id !== job.id) S.stall = {id: job.id, since: Date.now()};
  }

  async function poll() {
    try {
      const st = await api('/api/state');
      S.failures = 0; S.offline = false;
      onState(st);
    } catch {
      if (S.restarting) {
        S.restarting.down = true;
        if (Date.now() - S.restarting.at > 180000) S.restarting = null;
      }
      if (++S.failures >= 3) { S.offline = true; renderStatus(); }
    } finally {
      setTimeout(poll, 1000);
    }
  }

  // ------------------------------------------------------------ header and route
  function renderFoot() {
    const st = S.state || {};
    const connection = xboxUI() ? 'Runs on your own computer. Xbox saves are transferred through your Microsoft account’s cloud storage.' : 'Runs on your own computer. Your PS5 talks to it over your home network.';
    const note = $('#connection-note');
    if (note && note.dataset.source !== connection) { note.textContent = connection; note.dataset.source = connection; }
    $('#version').textContent = st.version ? 'Version ' + st.version : '';
    $('#quit').hidden = !st.canQuit;
    renderUpdate();
  }

  // the update row of the footer: what the updater is doing (state.update, see docs/API.md) and its controls; the
  // masthead's version pill; and the update prompt (openUpdate), which this opens by itself for a new version
  function renderUpdate() {
    const box = $('#update'), u = S.state?.update;
    renderUpdatePill(u);
    if (!u) { box.hidden = true; return; }       // a Save Garage from before 1.30.0, or the savegarage.dev demo
    updFollow(u);
    updRender();
    updMaybePrompt(u);
    const link = typeof u.notes === 'string' && u.notes.startsWith(RELEASES + '/') ? u.notes : RELEASES;
    const pct = u.status === 'downloading' && u.total > 0 && u.progress >= 0 ? Math.min(100, Math.floor(100 * u.progress / u.total)) : null;
    const [dot, text] = S.restarting || u.restarting ? ['wait', 'Restarting Save Garage…']
      : u.status === 'checking' ? ['wait', 'Checking for updates…']
      : u.status === 'downloading' ? ['wait', `Downloading Save Garage ${u.latest}`]
      : u.status === 'ready' ? ['ok', `${u.latest} will install next time you start Save Garage.`]
      : u.status === 'failed' ? ['bad', `Update failed: ${UPD_WHY[u.error] || UPD_WHY.internal}, Save Garage stays on ${u.current}.`]
      : u.status === 'available' && u.skip === u.latest ? ['', `${u.latest} is skipped.`]
      : u.status === 'available' ? ['wait', `A new version is out: ${u.latest}.`]
      : u.status === 'check_failed' ? ['bad', 'Couldn’t reach GitHub to check for updates.']
      : u.installed ? ['ok', `Save Garage was updated to ${u.installed}.`]
      : u.status === 'current' ? ['ok', 'Up to date'] : ['', ''];
    const status = text ? `<span class="dot ${dot}"></span><span>${esc(text)}</span>${pct != null ? `<span class="pct" data-no-i18n>${pct}%</span>` : ''}` : '';
    const auto = S.updAuto ?? u.auto, busy = running(), restarting = !!(S.restarting || u.restarting);
    const actions = [
      u.status === 'ready' && !restarting ? `<button class="btn small primary" type="button" data-act="update-restart" ${u.canRestart && !busy ? '' : 'disabled'}${busy ? ` title="${esc(ERR.busy)}"` : ''}>Restart now</button>` : '',
      u.action === 'install' && !restarting ? `<button class="btn small primary" type="button" data-act="update-open">Update to ${esc(u.latest)}</button>` : '',
      u.action === 'download' ? `<a class="link" href="${esc(link)}" target="_blank" rel="noopener noreferrer">Download it</a>`
        : `<a class="link" href="${esc(link)}" target="_blank" rel="noopener noreferrer">Release notes</a>`,
      updIsNew(u) ? `<button class="link" type="button" data-act="update-open">What’s new</button>` : '',
      `<button class="link" type="button" data-act="update-check" ${['checking', 'downloading'].includes(u.status) || restarting ? 'disabled' : ''}>Check for updates</button>`,
      `<label class="toggle"><input type="checkbox" role="switch" data-act="update-auto" ${auto ? 'checked' : ''}><span class="track" aria-hidden="true"></span> Update automatically</label>`].join('');
    const sEl = $('#update-status'), aEl = $('#update-actions');
    if (sEl.dataset.html !== status) { sEl.innerHTML = status; sEl.dataset.html = status; }
    if (aEl.dataset.html !== actions) { aEl.innerHTML = actions; aEl.dataset.html = actions; }
    box.hidden = false;
  }
  // the masthead's version pill: the version this is, lit with "Update available" while a newer one waits (not one
  // that was skipped); it opens the update prompt
  function renderUpdatePill(u) {
    const pill = $('#update-pill');
    if (!pill) return;
    if (!u || window.SG_DEMO) { pill.hidden = true; return; }
    const isNew = updIsNew(u) && u.latest !== u.skip && !(S.restarting || u.restarting);
    const label = isNew ? 'Update available' : `v${u.current}`;
    const aria = isNew ? `Update available: Save Garage ${u.latest}` : `Save Garage ${u.current}. Check for updates`;
    const html = `${ic('refresh')}<span class="mast-pill-label"${isNew ? '' : ' data-no-i18n'}>${esc(label)}</span>${isNew ? '<span class="upd-dot" aria-hidden="true"></span>' : ''}`;
    if (pill.dataset.html !== html) { pill.innerHTML = html; pill.dataset.html = html; }
    pill.classList.toggle('is-new', isNew);
    pill.setAttribute('aria-label', aria);
    pill.title = aria;
    pill.hidden = false;
  }

  function passed(big, small) {
    const el = $('#passed');
    el.innerHTML = `<div class="band"><div class="big">${esc(big)}</div><div class="line" aria-hidden="true"></div><div class="small">${esc(small)}</div></div>`;
    el.hidden = false;
    clearTimeout(passed.t);
    passed.t = setTimeout(() => { el.hidden = true; }, 2600);
  }

  function renderStatus() {
    if (xboxUI()) { window.SGXboxFlow.renderStatus(statusEl); return; }
    const st = S.state || {};
    const c = st.console;
    const net = st.network;
    const g = st.garlic;
    const sign = !g ? null : !g.signedIn ? ['wait', 'Not signed in to GarlicSaves'] : g.refused ? ['bad', 'GarlicSaves sign-in refused'] : ['ok', 'Signed in to GarlicSaves'];
    const html = st.localEdit ? [S.offline && !S.restarting ? '<span class="pill"><span class="dot bad"></span><b>Editor service not answering</b></span>' : '',
      '<span class="pill"><span class="dot ok"></span>Editing a file on this computer</span>'].join('') : [
      S.offline && !S.restarting ? '<span class="pill"><span class="dot bad"></span><b>Editor service not answering</b></span>' : '',
      c ? `<span class="pill"><span class="dot ${st.paired ? 'ok' : 'wait'}"></span><b>${esc(c.name)}</b>${st.paired ? 'paired' : 'not paired'}</span>` : '<span class="pill"><span class="dot"></span>No PS5 selected</span>',
      `<span class="pill"><span class="dot ${net ? (net.ok ? 'ok' : 'bad') : 'wait'}"></span>${net ? (net.ok ? 'Decryption service online' : 'Decryption service offline') : 'Checking the decryption service'}</span>`,
      sign ? `<span class="pill"><span class="dot ${sign[0]}"></span>${sign[1]}</span>` : ''
    ].join('');
    if (statusEl.dataset.html !== html) { statusEl.innerHTML = html; statusEl.dataset.html = html; }   // a live region: only real changes
  }

  // the steps on the masthead's horizon; while Credits or Help is open, the step the flow is at stays current
  function renderRoute() {
    const st = S.state;
    if (!st) return;
    $('#help-pill').setAttribute('aria-current', viewFor(st) === 'help' ? 'page' : 'false');
    const view = flowView(st);
    const steps = stepsOf(st);
    if (xboxUI()) { window.SGXboxFlow.renderRoute(routeEl); placeSun(); mastArt(view); return; }
    const idx = steps.findIndex(x => x[0] === view);
    const html = steps.map(([id, name], i) => {
      const done = st.localEdit ? false            // a file open on its own went through none of the steps
        : id === 'signin' ? !!(st.garlic?.signedIn && !st.garlic.refused)
        : i < idx || (id === 'pair' && st.paired) || (id === 'connect' && st.console) || (id === 'download' && st.hasSession);
      return `<li><button class="step ${id === view ? 'current' : done ? 'done' : ''}" data-act="go" data-view="${id}" ${available(id, st) && !running() ? '' : 'disabled'} aria-current="${id === view ? 'step' : 'false'}"><span class="n">${i + 1}</span>${name}</button></li>`;
    }).join('');
    const ol = routeEl.querySelector('ol');
    if (ol.dataset.html !== html) {             // only real changes: a step button keeps its focus between polls
      ol.innerHTML = html; ol.dataset.html = html; ol.style.setProperty('--count', steps.length);
      for (const li of ol.children) sunWatch.observe(li);
    }
    placeSun();
    mastArt(view);
  }

  // the sun sits on the horizon under the current step, and the horizon is lit up to it
  function placeSun() {
    const cur = routeEl.querySelector('.step.current'), r = routeEl.getBoundingClientRect();
    if (!cur || !r.width) { routeEl.classList.remove('is-ready'); return; }
    const c = cur.getBoundingClientRect(), rtl = document.documentElement.dir === 'rtl';
    const x = rtl ? r.right - (c.left + c.width / 2) : c.left + c.width / 2 - r.left;
    routeEl.style.setProperty('--sun', x.toFixed(1) + 'px');
    routeEl.style.setProperty('--lit', (x / r.width).toFixed(4));
    if (!routeEl.classList.contains('is-ready')) requestAnimationFrame(() => requestAnimationFrame(() => routeEl.classList.add('is-ready')));
  }
  const sunWatch = new ResizeObserver(() => placeSun());
  sunWatch.observe(routeEl);

  // the step's art in the masthead: the next shot fades in over the last one once it has loaded
  function mastArt(step) {
    const a = MAST_ART[step] || MAST_ART.edit, imgs = $$('.mast-img'), on = imgs.find(i => i.classList.contains('is-on'));
    if (on && on.dataset.step === step) { for (const i of imgs) if (i !== on) i.dataset.step = ''; return; }   // a shot still loading is dropped
    const next = imgs.find(i => i !== on) || imgs[0];
    next.dataset.step = step;
    next.classList.toggle('is-day', !!a[2]);
    next.style.objectPosition = a[1];
    const show = () => { if (next.dataset.step !== step) return; next.classList.add('is-on'); if (on && on !== next) on.classList.remove('is-on'); };
    if (next.getAttribute('src') === 'art/' + a[0]) { show(); return; }
    next.src = 'art/' + a[0];
    (next.decode ? next.decode() : Promise.resolve()).then(show, show);
  }

  // ------------------------------------------------------------ main views
  function renderMain() {
    const st = S.state;
    const view = viewFor(st);
    if (xboxUI() && !SIDE.includes(view) && (view !== 'edit' || !st.xboxCloud?.editorActive)) {
      S.shownView = 'xbox-' + view; S.mainKey = '';
      window.SGXboxFlow.renderInto(main);
      return;
    }
    const job = st.job || {};
    const s = slotOf(S.slot);
    const key = view === 'help' ? 'help' : [view, view === 'credits' ? flowView(st) : '', st.console?.host, st.paired, st.pairingStatus, st.rememberPairing, st.hasSession, S.sig, st.readyToUpload,   // Help never changes, so its open answers stay open
      view === 'edit' ? [S.slot, S.tab, job.kind === 'recover' && job.status === 'done', st.reuseSummary?.localGroup && st.reuseSummary.sourceDate, S.detail[S.slot] ? 1 : 0, S.stats[S.slot] ? 1 : 0, S.items[S.slot] ? 1 : 0, S.catalog ? 1 : 0, S.garage[S.slot] ? 1 : 0, s?.modified, JSON.stringify(s?.applied || null)].join(',') : '',
      view === 'connect' ? [S.searching, JSON.stringify(S.consoles)].join(',') : '',
      view === 'send' ? [st.backupReady, job.kind === 'upload' && job.stage === 'uploaded', (st.slots || []).map(x => x.modified).join(''),
        (st.users || []).map(u => u.id).join(' '), S.sendTo || ''].join(',') : '',
      ['signin', 'pair', 'download'].includes(view) ? signinKey(st) : ''].join('|');
    if (key === S.mainKey) return;
    const codeShown = !!main.querySelector('[data-signin-code]');
    const newView = view !== S.shownView;
    const had = main.contains(document.activeElement) && document.activeElement !== main ? focusKey(document.activeElement) : null;
    S.mainKey = key; S.shownView = view;
    const scroll = window.scrollY;
    main.innerHTML = (xboxUI() && view === 'edit' ? window.SGXboxFlow.editorNav() : '') + ({connect: viewConnect, signin: viewSignin, pair: viewPair, download: viewDownload, edit: viewEdit, send: viewSend, credits: viewCredits, help: viewHelp, usage: viewUsage})[view]();
    if (xboxUI() && view === 'edit') main.insertAdjacentHTML('beforeend', window.SGXboxFlow.editorSend());
    const recent = main.querySelector('[data-local-recent]');
    if (recent && !recent.closest('details:not([open])')) showRecent(recent);
    const pendingDec = main.querySelector('[data-pending-decrypt]');
    if (pendingDec) showPendingDecrypt(pendingDec);
    if (newView && motionOK()) { main.classList.remove('is-entering'); void main.offsetWidth; main.classList.add('is-entering'); }   // a new screen rises in
    if (view === 'edit' && S.tab === 'teleport' && main.querySelector('[data-tpm-host]')) tpMount();   // the 3D map, moved into this drawing
    if (view === 'edit') {                       // the save chosen stays in view in its row, which scrolls sideways on phones
      afterEdit(); main.querySelector('.saves .save[aria-pressed="true"]')?.scrollIntoView({block: 'nearest', inline: 'nearest'}); window.scrollTo(0, scroll);
    }
    if (S.refocus) { main.querySelector('.round[aria-selected="true"]')?.focus({preventScroll: true}); S.refocus = false; }   // keyboard: stay on the section buttons
    else if (had && !newView) { try { main.querySelector(had)?.focus({preventScroll: true}); } catch { /* not a selector */ } }
    const to = S.scrollTo && document.getElementById(S.scrollTo);   // a character card's Edit: their part of World
    if (to) { S.scrollTo = null; to.scrollIntoView({block: 'start', behavior: motionOK() ? 'smooth' : 'auto'}); }
    if (!codeShown && main.querySelector('[data-signin-code]')) main.querySelector('[data-signin-open]')?.focus();   // the code came: next, open GarlicSaves
  }

  window.SGPlatformChoice.setRefresh(() => {      // "Choose your console" opens the choice on Connect; PS5 goes on where it was
    S.manualView = window.SGPlatformChoice.needsChoice() ? 'connect' : null; S.mainKey = ''; S.shownView = null;
    renderStatus(); renderRoute(); renderMain(); renderPending();
  });
  window.SGXboxFlow.bind({
    refresh: () => { S.manualView = null; S.mainKey = ''; renderStatus(); renderRoute(); renderMain(); renderPending(); },
    request: api,
    save: async () => {
      if (running()) throw new Error(T('Wait for the current operation to finish.'));
      const items = dirtySlots(S.state).map(s => ({slot: s.file, ...draftList(draftOf(s.file))}));
      if (!items.length) return;
      await api('/api/patch-many', {selectionId: S.state.selectionId, items});
      while (true) {
        await new Promise(r => setTimeout(r, 250));
        const st = await api('/api/state');
        if (st.job.status === 'running') continue;
        if (st.job.status !== 'done') throw new Error(T(ERR[st.job.error?.code] || ERR.internal));
        return;
      }
    }
  });
  Object.assign(ERR, window.SGXboxFlow.errors);

  // a selector that finds the same control again after a re-render: its id, or its action and the data it acts on
  function focusKey(el) {
    if (el.id && !/^f[a-z0-9]{7}$/.test(el.id)) return '#' + CSS.escape(el.id);
    const keys = ['act', 'tab', 'view', 'what', 'who', 'file', 'key', 'world', 'edit', 'feature', 'value', 'line', 'group', 'gun', 'id', 'cat', 'wdItem', 'wdGun'];
    const attrs = keys.filter(k => el.dataset[k] != null).map(k => `[data-${k.replace(/[A-Z]/g, c => '-' + c.toLowerCase())}="${CSS.escape(el.dataset[k])}"]`);
    return attrs.length ? el.tagName.toLowerCase() + attrs.join('') : null;
  }

  // what the sign-in step (and the callouts on Pair and Download) show; the countdown is renderSigninLeft's
  const signinKey = st => {
    const g = st.garlic || {}, s = g.signin || {};
    return [g.signedIn, g.username, g.stored, g.devKey, g.refused, s.status, s.code, s.link, s.error, s.http, S.signinFor, st.console?.host, st.paired, st.hasSession,
      st.backupService?.available, st.backupService?.on].join(',');
  };

  const jobBox = kinds => `<div data-job="${kinds}"></div>`;

  // an empty state: an unlit porthole with its icon, one sentence, at most one action
  const empty = (text, icon, action = '') => `<div class="empty"><span class="porthole">${ic(icon)}</span><p>${esc(text)}</p>${action}</div>`;

  // ---- saves on this computer (pull request #34). Every download stays on this computer, so it can be opened again: with a
  // PS5 chosen, its downloads and the copies recovered into them (/api/local-history), to edit and send as usual; before one
  // is chosen, every download here (/api/offline-backups), whose saves open as files, edited without the PS5 or
  // GarlicSaves. Saves edited that way (/api/local-library), and decrypted files or folders from disk, open the same way. An
  // edited file goes back to a PS5 in a save of one of its downloads (/api/recover-slot). The server serves all of this to
  // this computer only, so the page offers it only here.
  const onThisComputer = () => ['localhost', '127.0.0.1', '[::1]'].includes(location.hostname);
  const saveFilename = name => /^(SARC[0-9]{4}|memory\.dat)$/.test(name);
  // a decrypted file's save, numbered as the game numbers them: SARC0000 is Manual save 1
  const slotLabel = name => name === 'memory.dat' ? 'Autosave' : `Manual save ${Number(name.slice(4)) + 1}`;
  let returnFile = null;                     // an edited file on its way to a PS5 (Send to PS5), as a File
  let returnTarget = null;                   // the save of the open download it replaces
  let returnFrom = null;                     // the platform that file came from (state.platform.source), for the steps
  let pendingReturnAfterSave = false;        // auto-continue into Send to PS5 once local edits finish saving

  // what the picker's last action came to, in the page rather than only in a toast: an error, or what to do next
  const pickNote = () => S.pick ? `<div class="callout ${S.pick.error ? 'danger' : 'info'}"${S.pick.error ? ' role="alert"' : ''}>${esc(S.pick.text)}</div>` : '';
  function pickSay(text, error) {
    S.pick = text ? {text, error: !!error} : null;
    for (const el of $$('[data-pick-msg]')) el.innerHTML = pickNote();
  }
  const pickError = e => pickSay(ERR[e.code] || ERR.internal, true);

  // the picker: the downloads on this computer (showRecent fills them in), then a decrypted file or folder from disk
  function openLocal() {
    if (!onThisComputer()) return '';
    platLoad();
    const st = S.state, busy = running() ? 'disabled' : '';
    return `<section class="panel local-picker" aria-labelledby="lp-h">
        <div class="lp-head"><h2 class="h3" id="lp-h">Open a save on this computer</h2>
          <p class="detail">${st.console ? 'Your downloads from this PS5 stay on this computer, so you can open one again.'
            : 'Your downloads stay on this computer. Open a save from one, or a decrypted save file, to edit it without the PS5.'}</p></div>
        ${returnFile ? '' : `<div class="file-pick send-have">
          <span class="porthole" aria-hidden="true">${ic('send')}</span>
          <div class="fp-text"><strong>Already have a save for your PS5?</strong>
            <p class="note">Put a save you already have — one you edited, or got from somewhere — straight onto your PS5, in place of one of your saves. You don’t have to edit it first.</p>
            ${journey('open', 'ps5', true)}</div>
          <div class="row fp-acts"><label class="btn small primary file-btn">${ic('upload')}<span>Choose your save file</span><input type="file" data-send-open ${busy}></label></div></div>`}
        <div class="local-recent" data-local-recent><p class="loading" role="status">Reading the saves on this computer…</p></div>
        <div class="file-pick"><span class="porthole" aria-hidden="true">${ic('pc')}</span>
          <div class="fp-text"><strong>Open a save file</strong>
            <p class="note">A decrypted PS5 save, such as memory.dat or SARC0001, or a save from an Xbox, VIctory or Whiplash: a file, a folder or a zip, of up to ${nf.format(Math.round(platMax() / 1048576))} MB.</p></div>
          <div class="row fp-acts"><label class="btn small file-btn">${ic('upload')}<span>Choose a file</span><input type="file" data-local-open ${busy}></label>
            <label class="btn small file-btn">${ic('upload')}<span>Choose a folder</span><input type="file" webkitdirectory data-local-folder ${busy}></label></div>
          <p class="vh" role="status" data-plat-live></p></div>
        <div class="fp-found" data-found>${foundBox()}</div>
        ${encPick(busy)}
        <div data-pick-msg>${pickNote()}</div>
        ${platGuides()}
      </section>`;
  }
  // an edited file waiting for a download of its PS5 to go back in (Send to PS5, with no download open)
  const returnNote = () => `<div class="callout info return-note"><span><span>${slotLabel(returnFile.name)}</span>: <span>${S.state?.console ? 'Your save is ready to send to your PS5. Download from it below, or open an earlier download, then choose the save your file replaces.' : 'Your save is ready to send to your PS5. Find your PS5 below: a recent download from it that wasn’t sent back opens by itself.'}</span></span>
      <button class="link" type="button" data-act="return-cancel">Cancel</button></div>${journey('pick', otherPlatform(returnFrom) ? returnFrom : 'ps5', true)}`;

  // the picker's list: the latest download, then earlier ones, the copies recovered into them and the saves edited on this
  // computer, each a card with its date in the page's language
  async function showRecent(box) {
    if (!box || box.dataset.busy) return;
    const st = S.state;
    box.dataset.busy = '1';
    try {
      const [history, library] = await Promise.all([api(st.console ? '/api/local-history' : '/api/offline-backups'), api('/api/local-library')]);
      if (!box.isConnected) return;
      box.innerHTML = recentList(st, history, library.files || []);
      box.dataset.filled = '1';
    } catch (e) {
      if (box.isConnected) box.innerHTML = `<div class="callout danger" role="alert">${esc(ERR[e.code] || ERR.internal)}</div>`;
    } finally { delete box.dataset.busy; }
  }
  function recentList(st, history, files) {
    const downloads = history.sessions || history.backups || [], sent = new Set(history.sent || []), latest = downloads[0];
    const latestDate = latest ? latest.split('/').pop() : null;
    const consoles = new Set(downloads.map(id => id.includes('/') ? id.split('/')[0] : ''));
    const open = !st.localEdit && !st.recoveredSlot ? st.snapshot?.date : null;       // the download open now
    const openRec = !st.localEdit ? st.snapshot?.recovery || null : null;            // the recovered copy open now
    const n = k => ` <span class="n" data-no-i18n>${nf.format(k)}</span>`;
    const card = ({act, id, icon, title = '', date, tags = [], sub = '', data = '', now = false, openDel = false, slots = false, delKind, delLabel}) => `<li>
        <div class="dl-row"><button class="dl-card" type="button" data-act="${act}" data-id="${esc(id)}"${data}${now ? ' disabled' : ''}>
          <span class="porthole" aria-hidden="true">${ic(icon)}</span>
          <span class="dl-text">${title ? `<span class="dl-title">${title}</span>` : ''}${when(date)}${sub}${tags.length ? `<span class="dl-tags">${tags.join('')}</span>` : ''}</span>
          ${now ? '' : ic('chevron-right', 1)}</button>
          <button class="dl-del" type="button" data-act="local-delete" data-kind="${delKind}" data-id="${esc(id)}" data-open="${now || openDel ? '1' : ''}" data-label="${esc(delLabel)}" title="Delete from this computer" aria-label="${esc(`${T('Delete from this computer')}: ${delLabel}`)}" ${running() ? 'disabled' : ''}>${ic('trash')}</button></div>${slots ? `<div class="dl-slots" data-backup-slots="${esc(id)}" aria-live="polite"></div>` : ''}</li>`;
    const tags = (date, id, now) => [now && '<span class="dl-tag now">Open now</span>', sent.has(date) && '<span class="dl-tag sent">Sent to the PS5</span>',
      consoles.size > 1 && id.includes('/') && `<span class="dl-tag" data-no-i18n>PS5 · ${esc(id.split('/')[0].slice(-4))}</span>`].filter(Boolean);
    const download = (id, i) => {
      const date = id.split('/').pop(), now = date === open && !id.includes('/');
      const openDel = !st.localEdit && !id.includes('/') && st.snapshot?.date === date;
      return card({act: 'choose-backup', id, icon: 'download', title: i ? '' : 'Latest download', date, tags: tags(date, id, now), now, openDel, slots: !st.console,
        delKind: 'download', delLabel: `${T(i ? 'Download' : 'Latest download')}, ${dateOf(date)}`,
        data: ` data-latest="${!i}" data-sent="${sent.has(date)}"`});
    };
    const recovered = r => {
      const now = !!openRec && r.id === openRec;
      return card({act: 'choose-backup', id: r.id, icon: 'restore', title: 'Recovered copy', date: '@' + r.created, tags: tags(r.date, r.id, now), now, slots: !st.console,
        delKind: 'recovery', delLabel: `${T('Recovered copy')}, ${dateOf('@' + r.created)}`,
        sub: `<span class="dl-sub">Download date: ${when(r.date)}</span>`, data: ` data-latest="${r.date === latestDate}" data-sent="${sent.has(r.date)}"`});
    };
    const edited = f => card({act: 'saved-edit', id: f.id, icon: 'pc', title: slotLabel(f.name), date: '@' + f.modified,
      delKind: 'edited', delLabel: `${T(slotLabel(f.name))}, ${dateOf('@' + f.modified)}`,
      tags: otherPlatform(f.platform) ? [platTag(f.platform)] : []});
    const more = (key, summary, list, open) => `<details class="dl-more" data-keep="${key}" ${S.keep[key] ?? open ? 'open' : ''}><summary>${summary}${n(list.length)}</summary>
        <ul class="dl-list">${list.join('')}</ul></details>`;
    const recs = history.recoveries || [];
    return [latest ? `<ul class="dl-list">${download(latest, 0)}</ul>` : '<p class="note">No downloads on this computer yet.</p>',
      downloads.length > 1 ? more('dlEarlier', 'Earlier downloads', downloads.slice(1).map((id, i) => download(id, i + 1)), false) : '',
      recs.length ? more('dlRecovered', 'Recovered copies', recs.map(recovered), false) : '',
      files.length ? more('dlEdited', 'Saves edited on this computer', files.map(edited), !downloads.length) : ''].join('');
  }

  // permanently delete a download, recovered copy or saved local edit from this computer
  async function deleteLocalItem(b) {
    if (running()) return;
    const kind = b.dataset.kind, id = b.dataset.id, isOpen = b.dataset.open === '1', name = b.dataset.label || '';
    const msg = kind === 'download'
      ? (isOpen
        ? 'Delete this download from this computer? It is open right now, so Save Garage will close it. Its original backup and any recovered copies inside it will be permanently removed.'
        : 'Delete this download from this computer? Its original backup and any recovered copies inside it will be permanently removed.')
      : kind === 'recovery'
        ? (isOpen
          ? 'Delete this recovered copy from this computer? It is open right now, so Save Garage will close it. This cannot be undone.'
          : 'Delete this recovered copy from this computer? This cannot be undone.')
        : 'Delete this saved edit from this computer? This cannot be undone.';
    if (!confirm(T(msg) + (name ? '\n' + name : ''))) return;
    pickSay(null);
    b.disabled = true;
    try {
      const hadSession = !!S.state?.hasSession;
      const res = await api('/api/local-delete', {kind, id});
      if (res?.state) {
        if (hadSession && !res.state.hasSession) { S.manualView = null; S.mainKey = ''; }
        onState(res.state);
      }
      for (const box of $$('[data-local-recent]')) { delete box.dataset.filled; showRecent(box); }
      toast('Removed from this computer.', 'ok');
    } catch (e) {
      b.disabled = false;
      pickError(e);
    }
  }

  // open a save of an earlier download, a save edited on this computer or a decrypted file, in place of what is open
  async function openLocalSave(path, body) {
    if (running()) return;
    if (dirtySlots(S.state).length && !confirm(T('Open another save? Edits you haven’t saved here are lost.'))) return;
    pickSay(null);
    try {
      const st = await api(path, body);
      returnFile = null; returnTarget = null; returnFrom = null; S.found = null;
      S.manualView = 'edit'; S.mainKey = '';
      onState(st);
      main.focus({preventScroll: true});
    } catch (e) { pickError(e); }
  }
  // ---- saves from other platforms (engine/platforms.py; docs/API.md, "Saves from other platforms"). EXPERIMENTAL: none
  // of it is tested on an Xbox, VIctory or Whiplash yet, nor a save from one of them on a PS5. Open a save file takes a
  // decrypted PS5 save and what a player has from the others: an Xbox save or the folder a cloud save download made, a
  // VIctory save or the zip F1 > EXPORT SAVE makes, a Whiplash save or a backup of its 7952987A folder. A folder goes up
  // as one zip made here. /api/platform/inspect says what it holds and where it is from, /api/platform/open opens one
  // save in the editor as a file on this computer, and /api/platform/export and /download write it for its own platform
  // or another. The Xbox format needs the key file (/api/xbox/keys), which Save Garage never ships: the player downloads
  // it, only when they ask, or loads their own copy. A save goes to a PS5 through a save of a download (pull request
  // #34's recovery); a save of the PS5 download goes to the other platforms the same way as a file. An Xbox save comes
  // from the player's own cloud storage, downloaded with a read-only tool Save Garage links to and never runs. Xbox cloud
  // storage refuses uploads from other apps, so the only way back onto an Xbox is the experimental Xbox cloud transfer
  // (pull request #120), which works only where SGPlatformChoice.isSupported(): Windows, on the PC itself.
  const PLAT = {ps5: 'PS5', xbox: 'Xbox Series', victory: 'VIctory', whiplash: 'Whiplash'};
  const XBOX_FORMAT = ['xbox', 'victory', 'whiplash'];
  const XBOX_TOOL = 'https://github.com/ardax12/xbox-cloud-save-downloader';
  const KEYS_REPO = 'https://github.com/alfizari/GTA-6-Save-decrypt';
  const STORY_SLOTS = [...Array.from({length: 15}, (_, i) => 'SARC' + String(i).padStart(4, '0')), 'SARC0015'];
  const otherPlatform = p => !!p && p !== 'ps5';
  // a platform's name as a tag the translation leaves alone: a console, or a computer for the PC builds
  const platTag = p => `<span class="plat-tag" data-no-i18n>${ic(p === 'victory' || p === 'whiplash' ? 'pc' : 'console')}${esc(PLAT[p] || p)}</span>`;
  // a story slot as the game numbers it: SARC0015 is the Autosave on every platform
  const slotText = slot => slot === 'SARC0015' ? 'Autosave' : /^SARC[0-9]{4}$/.test(slot || '') ? slotLabel(slot) : '';
  // what went wrong, in the page's words; a slot gone from the open download reads as what's open having changed
  const platErr = code => ERR[code] || (code === 'no_slot' ? ERR.selection_changed : 'Something went wrong. Try again.');
  function kindText(kind, platform) {
    return {jsav: 'A decrypted PS5 save', slayer: 'A PS5 save container', 'xbox-zip': 'Xbox save files', backup: 'A backup of the game’s 7952987A folder',
      'ps5-zip': 'A PS5 save folder', download: 'A save of a download from your PS5',
      profile: platform === 'whiplash' ? 'A zip of Whiplash saves' : 'A zip of VIctory saves',
      asav: platform === 'ps5' ? 'A PS5 save container' : platform === 'xbox' ? 'An Xbox save file' : 'A save file of a slot folder'}[kind] || 'Save files';
  }
  // the way back onto an Xbox, as it is for this page: on Windows (on the PC itself) the experimental Xbox cloud transfer,
  // elsewhere only a pointer to it
  const XBOX_BACK_HERE = 'To send an edited save back to your Xbox, use the experimental Xbox cloud transfer on this PC: on the Connect step, click Choose your console, then Xbox Series X|S.';
  const XBOX_BACK_ELSEWHERE = 'Saves can go back onto an Xbox console only with the experimental Xbox cloud transfer, which works only in Save Garage on Windows, on the PC itself. Xbox cloud storage refuses uploads from other apps.';
  const xboxBackHere = () => window.SGPlatformChoice?.isSupported() === true;
  const xboxBack = () => xboxBackHere()
    ? 'These files can’t go onto an Xbox console by themselves, because Xbox cloud storage refuses uploads from other apps. ' + XBOX_BACK_HERE
    : XBOX_BACK_ELSEWHERE;
  const xboxOneWay = () => xboxBackHere()
    ? 'From an Xbox to a PS5 is one way here, because Xbox cloud storage refuses uploads from other apps. ' + XBOX_BACK_HERE
    : XBOX_BACK_ELSEWHERE + ' So here, from an Xbox to a PS5 is one way.';

  // what /api/platform/status says: whether the key file is set up, and how big an upload may be
  let platStatus = null, platAsked = false;
  function platLoad(again) {
    if ((platAsked && !again) || !onThisComputer()) return;
    platAsked = true;
    api('/api/platform/status').then(s => { platStatus = s; platRedraw(); }).catch(() => { platAsked = false; });
  }
  const keysReady = () => !!platStatus?.keys;
  const platMax = () => platStatus?.maxUpload || 64 * 1024 * 1024;
  // the parts that change with these, drawn again where they are, without a full redraw; the focus stays where it was
  function swap(el, html) {
    if (el.dataset.html === html) return;
    const had = el.contains(document.activeElement) ? focusKey(document.activeElement) : null;
    el.innerHTML = html; el.dataset.html = html;
    if (had) { try { el.querySelector(had)?.focus({preventScroll: true}); } catch { /* not a selector */ } }
  }
  function platRedraw() {
    for (const el of $$('[data-found]')) swap(el, foundBox());
    for (const el of $$('[data-keys]')) swap(el, keysBody());
    for (const el of $$('[data-keys-pill]')) swap(el, keysPill());
    for (const el of $$('[data-plat-out]')) swap(el, destBody(el.dataset.platOut));
  }
  // a short line for screen readers while a file is read or a save opens (the box itself is drawn again around it)
  function platSay(text) { for (const el of $$('[data-plat-live]')) el.textContent = text ? T(text) : ''; }
  // after a step: the part that came of it gets the focus, so it is read out and the keyboard carries on from there
  function platFocus(sel) { requestAnimationFrame(() => $(sel)?.focus({preventScroll: false})); }

  // what a file holds: its platform, what it is, and its saves to choose from; where it is from when the file can't say
  function foundBox() {
    const f = S.found;
    if (!f) return '';
    if (f.busy) return `<p class="loading">${f.busy === 'open' ? 'Opening the save…' : 'Reading the file…'}</p>`;
    const saves = f.saves || [], ok = saves.filter(x => x.supported), from = f.from || f.platform || 'ps5';
    if (f.error && !saves.length) return `<div class="callout danger" role="alert" tabindex="-1">${esc(platErr(f.error))}</div>`;
    const locked = ok.some(x => x.encrypted) && !keysReady();
    const froms = XBOX_FORMAT.filter(p => (f.platforms || []).includes(p));
    const chip = x => `<button class="save" type="button" id="pf-save-${x.id}" data-act="${S.sendIntent ? 'plat-send' : 'plat-open'}" data-save="${x.id}" ${locked || running() ? 'disabled' : ''}>
        <span class="k">${slotText(x.slot) || `<span data-no-i18n>${esc(x.name || '')}</span>`}</span><span class="t" data-no-i18n>${esc(x.title ? missionName({subtitle: x.title}) : x.path || x.name || x.slot || '')}</span>
        ${x.percent != null ? `<span class="pct" data-no-i18n>${esc(nf2.format(x.percent))}%</span>` : ''}</button>`;
    const why = saves.filter(x => !x.supported);
    return `<div class="found" tabindex="-1" aria-labelledby="found-h">
        <div class="found-head" id="found-h">${platTag(from)}<span class="found-kind">${kindText(f.kind, from)}</span>${otherPlatform(from) || froms.length ? riskTag('platform') : ''}</div>
        ${f.fileName ? `<p class="found-file"><span class="fn" data-no-i18n>${esc(f.fileName)}</span></p>` : ''}
        ${froms.length > 1 && ok.length ? `<fieldset class="plat-from"><legend>Where is it from?</legend>
          <div class="plat-picks">${froms.map(p => `<label class="plat-pick"><input type="radio" name="plat-from" id="pf-from-${p}" value="${p}" data-plat-from ${p === from ? 'checked' : ''}>${platTag(p)}</label>`).join('')}</div>
          <p class="note">The file alone can’t tell. You can still send the edited save to any platform.</p></fieldset>` : ''}
        ${locked ? `<div class="callout">These saves are encrypted by the game. Set up the key file to open them.</div><div class="keys-in" data-keys>${keysBody()}</div>` : ''}
        ${ok.length ? `<div class="found-saves"><p class="note">${S.sendIntent ? 'Choose the save to send to your PS5.' : 'Choose the save to edit.'}</p><div class="saves wrap">${ok.map(chip).join('')}</div></div>` : ''}
        ${why.length ? `<ul class="found-why">${why.map(x => `<li><b>${slotText(x.slot) || `<span data-no-i18n>${esc(x.path || x.name || '')}</span>`}</b> <span>${esc(platErr(x.why || 'xbox_not_a_save'))}</span></li>`).join('')}</ul>` : ''}
      </div>`;
  }

  // a file chosen, or a folder made into one zip: what it holds, then a save with nothing to choose opens at once
  async function openAnyFile(blob, name) {
    if (running()) return;
    pickSay(null);
    // an encrypted image as it came off the PS5 (sdimg_...): the encrypted save's own way in, which decrypts it first
    if (ENC_IMAGE.test(String(name || '').split('/').pop())) { S.sendIntent = false; encFile(blob, name); return; }
    if (!blob || !blob.size || blob.size > platMax()) { S.found = {error: blob?.size ? 'platform_too_big' : 'platform_no_saves'}; platRedraw(); platFocus('[data-found] [role="alert"]'); return; }
    S.found = {busy: 'read'}; platRedraw(); platSay('Reading the file…');
    try {
      const info = await api('/api/platform/inspect?' + new URLSearchParams({name}), blob);
      const ok = (info.saves || []).filter(x => x.supported);
      S.found = Object.assign(info, {from: info.platform});
      if (!info.supported) info.error = info.why || 'platform_no_saves';
      else if (ok.some(x => x.encrypted) && !keysReady()) platLoad(true);
      else if (ok.length === 1 && XBOX_FORMAT.filter(p => (info.platforms || []).includes(p)).length < 2) { platSay(''); (S.sendIntent ? platOpenForSend : platOpen)(ok[0].id); return; }
    } catch (e) { S.found = {error: e.code || 'request_failed'}; }
    platSay(''); platRedraw();
    platFocus(S.found?.saves?.length ? '[data-found] .found' : '[data-found] [role="alert"]');
  }
  // a folder: only the files a save is made of go up (a slot's blobs and manifest, everything of a saves or storage
  // folder, PS5 save files, an Xbox download's blobs and wgs files), with names a zip can hold on every system
  const FOLDER_FILE = /^(SARC[0-9]{4}|memory\.dat|chives\.dat|param\.sfo|[0-9]{1,4}|manifest|Save Game Data|Save Game Header|containers\.index|container\.[0-9]+|[0-9A-F]{32})$/i;
  const zipPart = p => { let s = p.replace(/[\u0000-\u001f\\:<>"|?*]/g, '_').replace(/[ .]+$/, m => '_'.repeat(m.length)); if (/^(CON|PRN|AUX|NUL|COM[0-9¹²³]|LPT[0-9¹²³])(\.|$)/i.test(s)) s = '_' + s; return s || '_'; };
  // the files of a chosen folder as one zip: {zip, name} (the folder's name), or {error}
  async function folderZip(files) {
    const keep = [], seen = new Set();
    for (const f of files) {
      const parts = (f.webkitRelativePath || f.name).split('/').filter(Boolean);
      if (!FOLDER_FILE.test(f.name) && !parts.slice(0, -1).some(p => /^(saves|storage)$/i.test(p) || /~[0-9a-f]{16}$/i.test(p))) continue;
      const path = parts.map(zipPart).join('/');
      if (seen.has(path.toLowerCase())) continue;
      seen.add(path.toLowerCase()); keep.push({path, file: f});
    }
    const name = (files[0]?.webkitRelativePath || '').split('/')[0] || 'folder';
    if (!keep.length) return {error: 'platform_no_saves'};
    if (keep.reduce((n, x) => n + x.file.size, 0) > platMax()) return {error: 'platform_too_big'};
    try { return {zip: await zipStored(keep), name}; } catch { return {error: 'platform_no_saves'}; }
  }
  async function folderUpload(files) {
    if (running()) return;
    pickSay(null);
    S.found = {busy: 'read'}; platRedraw(); platSay('Reading the file…');
    const got = await folderZip(files);
    if (got.error) { S.found = {error: got.error}; platSay(''); platRedraw(); platFocus('[data-found] [role="alert"]'); return; }
    openAnyFile(got.zip, got.name);
  }
  let CRC = null;
  function crc32(u8) {
    if (!CRC) { CRC = new Uint32Array(256); for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; CRC[n] = c >>> 0; } }
    let c = 0xffffffff;
    for (let i = 0; i < u8.length; i++) c = CRC[(c ^ u8[i]) & 0xff] ^ (c >>> 8);
    return (c ^ 0xffffffff) >>> 0;
  }
  // a zip of the files as they are (stored, not packed: the saves are packed already), its names in UTF-8, dated 1980
  async function zipStored(items) {
    const enc = new TextEncoder(), parts = [], central = [];
    let off = 0;
    for (const {path, file} of items) {
      const name = enc.encode(path), data = new Uint8Array(await file.arrayBuffer()), crc = crc32(data);
      const h = new DataView(new ArrayBuffer(30));
      h.setUint32(0, 0x04034b50, true); h.setUint16(4, 20, true); h.setUint16(6, 0x800, true); h.setUint16(12, 0x21, true);
      h.setUint32(14, crc, true); h.setUint32(18, data.length, true); h.setUint32(22, data.length, true); h.setUint16(26, name.length, true);
      const c = new DataView(new ArrayBuffer(46));
      c.setUint32(0, 0x02014b50, true); c.setUint16(4, 20, true); c.setUint16(6, 20, true); c.setUint16(8, 0x800, true); c.setUint16(14, 0x21, true);
      c.setUint32(16, crc, true); c.setUint32(20, data.length, true); c.setUint32(24, data.length, true); c.setUint16(28, name.length, true); c.setUint32(42, off, true);
      parts.push(h, name, data); central.push(c, name);
      off += 30 + name.length + data.length;
    }
    const size = central.reduce((n, x) => n + x.byteLength, 0), end = new DataView(new ArrayBuffer(22));
    end.setUint32(0, 0x06054b50, true); end.setUint16(8, items.length, true); end.setUint16(10, items.length, true); end.setUint32(12, size, true); end.setUint32(16, off, true);
    return new Blob([...parts, ...central, end], {type: 'application/zip'});
  }

  async function platOpen(save) {
    const f = S.found;
    if (!f?.id || running()) return;
    if (dirtySlots(S.state).length && !confirm(T('Open another save? Edits you haven’t saved here are lost.'))) return;
    S.found = Object.assign({}, f, {busy: 'open'}); platRedraw(); platSay('Opening the save…');
    try {
      const body = {id: f.id, save};
      if (XBOX_FORMAT.filter(p => (f.platforms || []).includes(p)).length > 1 && f.from) body.platform = f.from;
      const st = await api('/api/platform/open', body);
      S.found = null; returnFile = null; returnTarget = null; returnFrom = null; platSay('');
      S.manualView = 'edit'; S.mainKey = '';
      onState(st);
      main.focus({preventScroll: true});
    } catch (e) {
      S.found = Object.assign({}, f, {busy: null}); platSay('');
      if (e.code === 'xbox_keys_missing') platLoad(true);
      pickSay(platErr(e.code), true);
      platRedraw();
    }
  }

  // "Send a save I already have": open the chosen save on this computer, then turn it straight into the file waiting to go
  // to the PS5 (the same as opening it and choosing Prepare to send), so the next thing the player sees is the step guide
  // to connect their PS5 and choose the save it replaces. No editing step in between.
  async function platOpenForSend(save) {
    await platOpen(save);                                  // opens the file into the Edit step (catches its own errors)
    S.sendIntent = false;
    if (S.manualView !== 'edit' || !S.state?.platform) return;   // the open didn't take: leave the player on the picker
    await localFileAction('local-return');                 // -> returnFile is set, the local edit closes, returnNote shows
  }

  // the key file: what it is and where it comes from, then the two ways to give it (download it, or load a copy)
  const keysPill = () => keysReady() ? '<span class="pill"><span class="dot ok"></span>Key file ready</span>' : '';
  function keysBody() {
    const s = platStatus, busy = S.keysBusy;
    if (!s) return '<p class="loading">Reading…</p>';
    const err = S.keysError ? `<div class="callout danger" role="alert" tabindex="-1">${esc(platErr(S.keysError))}</div>` : '';
    if (s.keys) {
      return `<div class="keys-ready" tabindex="-1"><span class="pill"><span class="dot ok"></span>Key file ready</span>
          <button class="btn quiet small" type="button" data-act="keys-forget" ${busy || running() ? 'disabled' : ''}>Forget the key file</button></div>${err}`;
    }
    return `<div class="keys-body">
        <p>Saves from an Xbox, VIctory or Whiplash are encrypted by the game. To open them, and to write saves for those platforms, Save Garage needs the values that unlock them. It doesn’t include them.</p>
        <p>Save Garage reads them from gta6_save_tool.py, a file that alfizari publishes on GitHub, and checks them against a fingerprint it knows. Nothing in the file is run, and only the values are kept.</p>
        <p class="note"><a href="${KEYS_REPO}" target="_blank" rel="noopener noreferrer" data-no-i18n>alfizari/GTA-6-Save-decrypt${ic('external', 1)}</a></p>
        <div class="row"><button class="btn primary small" type="button" data-act="keys-fetch" ${busy ? 'disabled' : ''}${busy === 'fetch' ? ' aria-busy="true"' : ''}>${ic(busy === 'fetch' ? 'spinner' : 'download')}${busy === 'fetch' ? 'Downloading…' : 'Download the key file'}</button>
          <label class="btn small file-btn">${ic('upload')}<span>Load the file myself</span><input type="file" data-keys-file ${busy ? 'disabled' : ''}></label></div>
        <p class="note">Download the key file gets that one file from GitHub, at the version Save Garage checks for. Nothing about you or your saves is sent, and nothing is downloaded until you click it.</p>
        ${err}</div>`;
  }
  async function keysAction(how, file) {
    S.keysBusy = how; S.keysError = null; platRedraw();
    try {
      platStatus = await api('/api/xbox/keys', how === 'file' ? file : how === 'fetch' ? {fetch: true} : {forget: true});
    } catch (e) { S.keysError = e.code || 'request_failed'; }
    S.keysBusy = null; platRedraw();
    // what comes next gets the focus: the first save to open, else the key file's line, or what went wrong
    const next = S.keysError ? '[data-keys] [role="alert"]' : keysReady() && $('[data-found] .save:not(:disabled)') ? '[data-found] .save:not(:disabled)'
      : keysReady() ? '[data-keys] .keys-ready' : '[data-keys] [data-act="keys-fetch"]';
    platFocus(next);
  }

  // the way from another platform to a PS5, as steps: done, the one to do now (at), then the rest (compact: titles only,
  // where the panel around says what to do). Only an Xbox save has to be downloaded first, from the player's own cloud
  // storage, with a tool Save Garage links to and never runs
  function journey(at, from, compact) {
    const xbox = from === 'xbox';
    const steps = [
      xbox && ['get', 'Download your Xbox cloud save', ['On the Xbox, play GTA VI, then go back to the Home screen so your save goes to the cloud.',
        'Then download it on a computer with a read-only tool, such as the one below. You sign in on Microsoft’s own page, and Save Garage never sees your Microsoft account.'],
        `<a href="${XBOX_TOOL}" target="_blank" rel="noopener noreferrer" data-no-i18n>ardax12/xbox-cloud-save-downloader${ic('external', 1)}</a>`],
      ['open', 'Open the save here', [xbox ? 'Choose a folder, then the folder the tool made for GTA VI, and choose the save. Edit it if you like, and save your edits.'
        : 'Choose its file, folder or zip, and choose the save. Edit it if you like, and save your edits.']],
      ['pick', 'Choose the PS5 save it replaces', ['Connect to your PS5 and download from it, then choose the save your file replaces. It keeps that save’s mission title on the PS5.']],
      ['send', 'Send the download back to the PS5', ['Send it as usual. If the game doesn’t load the save, click Put the originals back on the Send back step to undo it.']]].filter(Boolean);
    const now = steps.findIndex(x => x[0] === at);
    return `<ol class="how journey${compact ? ' compact' : ''}">${steps.map(([, title, lines, extra], i) => `<li class="${i < now ? 'done' : i === now ? 'now' : ''}"${i === now ? ' aria-current="step"' : ''}>
        <strong>${title}</strong>${lines.map(l => `<span class="path">${l}</span>`).join('')}${extra ? `<span class="path">${extra}</span>` : ''}</li>`).join('')}</ol>`;
  }
  // under the file picker: the way from an Xbox to a PS5, and the key file
  const platGuides = () => `<div class="plat-guides">
      <details class="plat-more" data-keep="xboxGuide" ${S.keep.xboxGuide ? 'open' : ''}><summary><span class="pm-text"><span>From an Xbox to a PS5</span>${riskTag('platform')}</span></summary>
        <div class="plat-more-body">${journey('get', 'xbox')}<p class="note">${xboxOneWay()}</p></div></details>
      <details class="plat-more" data-keep="keys" ${S.keep.keys ? 'open' : ''}><summary><span class="pm-text"><span>The key file for Xbox, VIctory and Whiplash saves</span><span data-keys-pill>${keysPill()}</span></span></summary>
        <div class="plat-more-body" data-keys>${keysBody()}</div></details></div>`;

  // where an edited save goes (where: local, the file open on its own; download, a save of the PS5 download): the
  // platform, then how, its slot and its one action, with the steps on the other side
  function platState(where) {
    const st = S.state, sel = where === 'local' ? st.selectionId : S.slot + '|' + S.sig;
    let P = S.plat[where];
    if (!P || P.sel !== sel) P = S.plat[where] = {sel, dest: where === 'local' ? st.platform?.source || 'ps5' : null, how: null, bases: {}, slot: null, busy: null, error: null, result: null};
    // a saved edit since the last export: its download is out of date, so it goes (the destination picked stays).
    // The save's applied edits change with every save, a file on this computer's too; the slot list's signature doesn't.
    const mark = S.sig + '|' + JSON.stringify(slotOf(S.slot)?.applied || null);
    if (P.mark !== mark) { P.mark = mark; P.result = null; P.error = null; }
    return P;
  }
  const platSlot = (P, s, p) => P.slot || p?.slot || (s.inner === 'memory.dat' ? 'SARC0015' : s.inner);
  // the player's saves a save goes back into, for the platform it goes to: the zip or folder chosen for it, else the one
  // the save came in when it goes back where it came from
  const platBase = (P, p) => P.bases[P.dest] || (p?.base && p.source === P.dest ? {source: true, fileName: p.fileName, saves: p.base.saves} : null);
  const destPick = (where, d, cur) => `<label class="plat-pick"><input type="radio" name="plat-dest-${where}" id="pd-${where}-${d}" value="${d}" data-plat-dest="${where}" ${d === cur ? 'checked' : ''}>${platTag(d)}</label>`;
  const BY_HAND = 'You copy it into the game’s data folder yourself, with the game closed.';
  const HOWS = {victory: [['profile', 'With your other saves', 'Your other saves and your VIctory profile stay as they are.'],
                          ['alone', 'This save only', 'VIctory replaces all your saves with it.'],
                          ['folder', 'Only its slot folder', BY_HAND]],
                whiplash: [['backup', 'Your backup, with this save in it', 'Everything else in the backup stays as it is.'],
                           ['folder', 'Only its slot folder', BY_HAND]]};
  const platHow = P => (HOWS[P.dest] || []).some(([k]) => k === P.how) ? P.how : (HOWS[P.dest] || [[null]])[0][0];
  const platTarget = dest => dest === 'ps5' ? 'ps5-container' : dest;      // what /api/platform/export calls it
  function destBody(where) {
    const st = S.state, s = slotOf(S.slot);
    if (!st || !s) return '';
    platLoad();                                       // the page may open here, with a file open already: no picker asked yet
    const P = platState(where), local = where === 'local', p = local ? st.platform : null, src = local ? p?.source || 'ps5' : 'ps5', dest = P.dest;
    if (!dest) return '<p class="note">Choose where you’ll play it.</p>';
    const how = dest === 'ps5' ? 'container' : dest === 'xbox' ? 'blobs' : platHow(P), withBase = how === 'profile' || how === 'backup';
    const base = platBase(P, p);
    const slot = platSlot(P, s, p);
    const titles = Object.fromEntries((base?.saves || []).filter(x => x.slot).map(x => [x.slot, x.title || '']));
    const busy = !!P.busy, off = busy || running() ? 'disabled' : '';
    const slotPick = `<label class="plat-slot"><span>Save slot</span><select id="ps-${where}" data-plat-slot="${where}" ${off}>${STORY_SLOTS.map(x => `<option value="${x}" ${x === slot ? 'selected' : ''}>${esc(T(slotText(x)) + (x in titles ? ' · ' + (missionName({subtitle: titles[x]}) || x) : ''))}</option>`).join('')}</select></label>`;
    const unsaved = dirty(s) ? '<p class="note">Save your edits first: the download takes the save as it was last saved.</p>' : '';
    const keys = keysReady() ? '' : `<div class="keys-in"><p class="keys-why">Writing a save for this platform needs the key file.</p><div data-keys>${keysBody()}</div></div>`;
    const ready = keysReady() && !(withBase && !base);
    const go = label => `<button class="btn${ready && !dirty(s) && dest !== 'ps5' ? ' primary' : ''}" type="button" data-act="plat-export" data-where="${where}" ${off || !ready ? 'disabled' : ''}${busy ? ' aria-busy="true"' : ''}>${ic(P.busy === 'export' ? 'spinner' : 'download')}${P.busy === 'export' ? 'Writing the save…' : label}</button>`;
    const err = P.error ? `<div class="callout danger" role="alert" tabindex="-1">${esc(platErr(P.error))}</div>` : '';
    const done = P.result && P.result.target === platTarget(dest) && P.result.mode === how ? platDone(P.result) : '';
    if (dest === 'ps5') {
      // Data Transfer first; then the file as a jailbroken PS5 keeps it, for Garlic Manager (target ps5-container). The
      // decrypted file of Export the file is not what the game reads there, so the page says so.
      const image = slot === 'SARC0015' ? 'sdimg_sce_sdmemory' : 'sdimg_SAVEDATA' + slot, inner = slot === 'SARC0015' ? 'memory.dat' : slot;
      return `${otherPlatform(src) ? `<p class="plat-risk">${riskTag('caution')}<span>An Xbox Autosave has been loaded on a jailbroken PS5 through Garlic Manager. Sending one with Data Transfer hasn’t been tested yet.</span></p>${journey('pick', src)}`
          : '<p class="detail">Send your edited save straight to your PS5 (any unsaved edits are saved first), or export the file.</p>'}
        <div class="row"><button class="btn primary" type="button" data-act="local-return">${ic('send', 1)}Send to PS5</button>
          <button class="btn" type="button" data-act="local-export">${ic('download')}Export the file</button></div>
        <details class="other-save" data-keep="ps5Garlic" ${S.keep.ps5Garlic ? 'open' : ''}><summary>${ic('chevron-down')}Jailbroken PS5 with Garlic Manager</summary>
          <p class="detail">This download is the save file as the PS5 keeps it. Export the file gives a decrypted file, which the game doesn’t load when you put it in with Garlic Manager.</p>
          ${slotPick}<ol class="how plat-steps"><li><strong>Close GTA VI, and keep a copy of the PS5 save you’re replacing.</strong></li>
            <li><strong>In Garlic Manager, open this save. It must be on the PS5 already.</strong><span class="path" data-no-i18n>${esc(image)}</span></li>
            <li><strong>Replace the file in it with your download, under exactly this name, then unmount the save.</strong><span class="path" data-no-i18n>${esc(inner)}</span></li>
            <li><strong>Start the game and load the save. It gets the current time, so it counts as the newest.</strong></li></ol>
          ${unsaved}${keys}<div class="row">${go('Download for Garlic Manager')}</div>${err}${done}</details>`;
    }
    if (dest === 'xbox') {
      return `<div class="callout"><div>${xboxBack()}</div><div>This download is the Save Game Data and Save Game Header files an Xbox keeps for a save, for PC builds that read them.</div></div>
        ${slotPick}${unsaved}${keys}<div class="row">${go('Download the Xbox files')}</div>${err}${done}`;
    }
    const hows = `<fieldset class="plat-how"><legend>What to download</legend>${HOWS[dest].map(([k, title, help]) => `
        <label class="opt-row"><input type="radio" name="plat-how-${where}" id="ph-${where}-${k}" value="${k}" data-plat-how="${where}" ${k === how ? 'checked' : ''} ${off}><span class="opt-text"><span>${title}</span><small>${help}</small></span></label>`).join('')}</fieldset>`;
    const basePick = withBase ? `<div class="plat-base">${base ? `<p class="plat-base-file" tabindex="-1"><span>Your saves:</span> <span class="fn" data-no-i18n>${esc(base.fileName)}</span></p>`
        : `<div class="callout">${dest === 'victory' ? 'Choose the zip of your saves first: in VIctory, press F1, then EXPORT SAVE, and choose the zip it puts in the Saves folder.'
          : 'Choose your backup first: the game’s 7952987A folder, or a zip of it.'}</div>`}
        ${P.busy === 'base' || P.busy === 'folder' ? '<p class="loading">Reading the file…</p>' : ''}
        <div class="row"><label class="btn small file-btn">${ic('upload')}<span>Choose your zip</span><input type="file" accept=".zip,application/zip" data-plat-base="${where}" ${off}></label>
          <label class="btn small file-btn">${ic('upload')}<span>Choose the folder</span><input type="file" webkitdirectory data-plat-base-folder="${where}" ${off}></label></div></div>` : '';
    const steps = how === 'folder' ? ['Download this save’s folder, and close the game.',
        'Copy the 7952987A folder from the zip into the game’s data folder, the one that holds 7952987A, and let it merge with the folders there.',
        'Start the game. It reads the newest version of the save.']
      : dest === 'victory' ? ['Download the import zip, and put it in VIctory’s Saves folder, where F1, then EXPORT SAVE puts its zips.', 'In the game, press F1, then IMPORT SAVE, and choose the zip.',
        'Start the game again. VIctory zips your saves into the Saves folder first, then puts the import in their place.']
      : ['Download the backup, and close the game.', 'In the game’s data folder, rename the 7952987A folder, to 7952987A-before for example, so you keep it.',
        'Put the 7952987A folder from the zip in its place, then start the game.'];
    return `${hows}${basePick}
      ${how === 'alone' ? '<div class="callout">VIctory’s import replaces all your saves with what the zip holds. Use this only if you have no other saves on VIctory.</div>' : ''}
      ${slotPick}<ol class="how plat-steps">${steps.map(x => `<li><strong>${x}</strong></li>`).join('')}</ol>
      ${dest === 'whiplash' ? '<p class="note">Whiplash has no published way to import a save, so these are the steps by hand. A Whiplash build with F1, then IMPORT SAVE, takes the VIctory zip instead: choose VIctory above.</p>' : ''}
      ${unsaved}${keys}<div class="row">${go(how === 'folder' ? 'Download the folder' : dest === 'victory' ? 'Download the import zip' : 'Download the backup')}</div>${err}${done}`;
  }
  // what a download holds, with a link to get it again (a browser may hold back a download a page starts by itself)
  function platDone(r) {
    const s = r.summary || {}, n = (s.others || []).length;
    const keeps = r.target === 'victory' && r.mode === 'profile' ? (n === 1 ? 'It keeps your other save and your VIctory profile as they were.' : n ? `It keeps your other ${nf.format(n)} saves and your VIctory profile as they were.` : '')
      : r.mode === 'alone' ? 'It holds this save only.' : r.mode === 'backup' ? 'Everything else in the backup stays as it is.' : r.mode === 'folder' ? 'It holds this save’s folder only.' : '';
    const url = '/api/platform/download?' + new URLSearchParams({id: r.id});
    return `<div class="callout info plat-done" role="status" tabindex="-1"><div><span>Your download:</span> <span class="fn" data-no-i18n>${esc(r.name)}</span></div>
        ${keeps ? `<div>${keeps}</div>` : ''}${s.unchanged && r.target !== 'ps5-container' ? '<div>The save is as the game wrote it, byte for byte.</div>' : ''}
        <div><a class="link" href="${esc(url)}" download="${esc(r.name)}">Download it again</a></div></div>`;
  }
  async function platExport(where) {
    const st = S.state, s = slotOf(S.slot);
    if (!s || running()) return;
    const P = platState(where), local = where === 'local', p = local ? st.platform : null;
    if (P.busy || !P.dest) return;
    if (dirty(s) && !confirm(T('Edits you haven’t saved yet are left out. Go on?'))) return;
    const body = {target: platTarget(P.dest), slot: platSlot(P, s, p)};
    if (local) body.selectionId = st.selectionId; else body.file = s.file;
    if (HOWS[P.dest]) { const base = platBase(P, p); body.mode = platHow(P); body.base = base ? base.id || 'source' : 'none'; }
    P.busy = 'export'; P.error = null; P.result = null; platRedraw();
    try {
      const out = await api('/api/platform/export', body);
      P.result = out;
      const link = document.createElement('a');
      link.href = '/api/platform/download?' + new URLSearchParams({id: out.id}); link.download = out.name;
      document.body.appendChild(link); link.click(); link.remove();
    } catch (e) { P.error = e.code || 'request_failed'; if (e.code === 'xbox_keys_missing') platLoad(true); }
    P.busy = null; platRedraw();
    platFocus(`[data-plat-out="${where}"] ${P.error ? '[role="alert"]' : '.plat-done'}`);
  }
  // the zip (or folder) of the player's saves or backup a save goes back into, chosen at export time
  async function platBaseFile(where, file, name) {
    const P = platState(where), dest = P.dest;
    if (!file || (P.busy && P.busy !== 'folder')) return;
    P.error = null; P.busy = 'base'; platRedraw();
    try {
      const info = await api('/api/platform/inspect?' + new URLSearchParams({name: name || file.name}), file);
      if (!['profile', 'backup'].includes(info.kind)) P.error = 'platform_not_a_profile';
      else P.bases[dest] = {id: info.id, fileName: info.fileName, saves: info.saves};
    } catch (e) { P.error = e.code || 'request_failed'; }
    P.busy = null; platRedraw();
    platFocus(`[data-plat-out="${where}"] ${P.error ? '[role="alert"]' : '.plat-base-file'}`);
  }
  async function platBaseFolder(where, files) {
    const P = platState(where);
    if (P.busy) return;
    P.error = null; P.busy = 'folder'; platRedraw();
    const got = await folderZip(files);
    if (got.error) { P.busy = null; P.error = got.error; platRedraw(); platFocus(`[data-plat-out="${where}"] [role="alert"]`); return; }
    platBaseFile(where, got.zip, got.name);
  }
  // a save of the PS5 download, to play on an Xbox, VIctory or Whiplash
  const downloadOut = () => `<details class="other-save plat-from-ps5" data-keep="platOut" ${S.keep.platOut ? 'open' : ''}><summary>${ic('chevron-down')}Use this save on an Xbox, VIctory or Whiplash</summary>
      <section class="panel local-file plat-panel" aria-labelledby="po-h"><div class="lf-head"><h2 class="h3" id="po-h">Use this save on another platform</h2>${riskTag('platform')}</div>
        <p class="detail">Save Garage writes this save for another platform, as it is saved here. Your PS5 and this download stay as they are.</p>
        <fieldset class="plat-dest"><legend>Where you’ll play it</legend><div class="plat-picks">${XBOX_FORMAT.map(d => destPick('download', d, platState('download').dest)).join('')}</div></fieldset>
        <div class="plat-out" data-plat-out="download">${destBody('download')}</div></section></details>`;
  // the select options are translated as they are drawn (the page's translation leaves options alone): drawn again
  // when the language changes
  new MutationObserver(() => { if (S.state) for (const el of $$('[data-plat-out]')) { el.dataset.html = ''; swap(el, destBody(el.dataset.platOut)); } })
    .observe(document.documentElement, {attributes: true, attributeFilter: ['lang']});

  // the file from this computer into the save chosen in the open download (pull request #34)
  function recoverIntoSlot(file, slot, selectionId) {
    if (!slot || !saveFilename(file.name)) return;
    const cross = (file.name === 'memory.dat') !== (slot.inner === 'memory.dat');
    const pair = `\n${T(slotLabel(file.name))} (${file.name}) → ${T(slotLabel(slot.inner))}: ${missionName(slot)}`;
    if (!confirm(T('Replace this save’s story progress with your file? It keeps its own mission title on the PS5.') + pair)) return;
    if (cross && !confirm(T('This moves progress between the Autosave and a manual save. Continue in the game loads the Autosave. Go on?') + pair)) return;
    const query = new URLSearchParams({file: slot.file, source: file.name, selectionId});
    if (cross) query.set('confirmTypeChange', '1');
    act('/api/recover-slot?' + query, file, () => api('/api/state').then(onState).catch(() => {}));
  }

  // an earlier download, or one sent back already, opened again: what sending it does, with its date (pull request #34)
  const snapshotWhy = sn => [sn?.older && 'A newer download exists.', sn?.sent && 'This download was sent to the PS5 before.'].filter(Boolean).join(' ');
  function snapshotNote(st) {
    const why = snapshotWhy(st.snapshot);
    return why ? `<div class="callout snapshot"><strong>${why}</strong> Sending it replaces every GTA VI save on the PS5 with the versions from that download. Download date: ${when(st.snapshot.date)}</div>` : '';
  }

  // if an edited file is waiting for the PS5 and this download has the exact matching save slot, pack it at once so
  // the player goes straight to Send back (another platform, a different slot, or not signed in/paired stops to choose)
  function autoPackReturn(st) {
    if (!returnFile || !st?.hasSession || !st.paired || mustSignIn(st) || running() || otherPlatform(returnFrom)) return false;
    const exact = (st.slots || []).find(x => x.inner === returnFile.name);
    if (!exact) return false;
    recoverIntoSlot(returnFile, exact, st.selectionId);
    return true;
  }
  // a decrypted file open on its own (localEdit): export it, send it to a PS5 in a save of one of its downloads, or close it
  async function localFileAction(action) {
    const st = S.state, current = slotOf(S.slot);
    if (running() || !current) return;
    if (action === 'local-return' && dirty(current)) {
      if (saveCurrentSlot()) { pendingReturnAfterSave = true; return; }
      return;
    }
    if (dirty(current) && !confirm(T(action === 'local-close' ? 'Close the file? Edits you haven’t saved here are lost.' : 'Edits you haven’t saved yet are left out. Go on?'))) return;
    pendingReturnAfterSave = false;
    pickSay(null);
    try {
      const response = await fetch('/api/local-file?' + new URLSearchParams({selectionId: st.selectionId}), {cache: 'no-store'});
      if (!response.ok) { let code; try { code = (await response.json()).error; } catch { /* no body */ } throw Object.assign(new Error(code), {code: code || 'request_failed'}); }
      const file = new File([await response.blob()], current.inner, {type: 'application/octet-stream'});
      if (action === 'local-export') {
        const link = document.createElement('a');
        link.href = URL.createObjectURL(file); link.download = file.name; link.click();
        setTimeout(() => URL.revokeObjectURL(link.href), 30000);
        return;
      }
      // the file waits from now: a poll that comes back before the close's own answer finds it already
      returnFile = action === 'local-return' ? file : null;
      returnFrom = action === 'local-return' ? st.platform?.source || null : null;
      S.returnSession = null; returnTarget = null;
      let next;
      try { next = await api('/api/local-close', {selectionId: st.selectionId}); } catch (e) { returnFile = null; throw e; }
      if (action === 'local-return' && !next.console) {
        toast('Looking for your PS5…');
        try {
          const re = await api('/api/console/last', {});
          if (re?.found && re.state) next = re.state;
        } catch { /* fall back to Find your PS5 */ }
      }
      S.manualView = next.hasSession && next.paired && !mustSignIn(next) ? 'edit' : null; S.mainKey = '';
      onState(next);
      if (action === 'local-return') {
        window.scrollTo({top: 0});
        autoPackReturn(next);
      }
    } catch (e) { pickError(e); }
  }
  // the Edit step for a file open on its own: what it is and what can be done with it
  // (with saves from other platforms: where it is from, then where it goes, PS5 first, each with its steps)
  const localPanel = s => {
    const p = S.state.platform, src = p?.source || 'ps5', at = p && p.kind !== 'download' && p.kind !== 'jsav';
    return `<section class="panel local-file" aria-labelledby="lf-h">
      <div class="lf-head"><h2 class="h3" id="lf-h">A save file on this computer</h2>${platTag(src)}${otherPlatform(src) ? riskTag('platform') : ''}</div>
      ${at ? `<p class="detail lf-from"><span>${kindText(p.kind, src)}</span>${p.fileName ? ` <span class="fn" data-no-i18n>${esc(p.fileName)}</span>` : ''}</p>` : ''}
      <p class="detail">${otherPlatform(src) ? 'You’re editing a copy on this computer. Save your edits, then choose where you’ll play it.' : 'You’re editing a decrypted copy, without the PS5.'}</p>
      ${S.state.encrypted ? `${encPanel(s)}<details class="other-save" data-keep="encOther" ${S.keep.encOther ? 'open' : ''}><summary>${ic('chevron-down')}Other ways to use this save</summary>` : ''}
      <fieldset class="plat-dest"><legend>Where you’ll play it</legend><div class="plat-picks">${['ps5', ...XBOX_FORMAT].map(d => destPick('local', d, platState('local').dest)).join('')}</div></fieldset>
      <div class="plat-out" data-plat-out="local">${destBody('local')}</div>${S.state.encrypted ? '</details>' : ''}
      <div class="row"><button class="btn quiet" data-act="local-close">Close the file</button></div>
      <div data-pick-msg>${pickNote()}</div></section>`;
  };

  // ---- encrypted PS5 saves (engine/encsave.py; docs/API.md, "Encrypted PS5 saves"). EXPERIMENTAL. For a PS5 that can't
  // pair or use Data Transfer, a jailbroken one above all: the player copies a save image off the PS5 over FTP and
  // chooses it here (the file, its folder or a zip). /api/local-enc/inspect keeps it and says which saves it holds;
  // /api/local-enc/open decrypts one with the GarlicSaves sign-in (or the local worker) and opens it as a file on this
  // computer, the enc-open job; /api/local-enc/export encrypts the saved edits again for the account in its param.sfo,
  // the enc-export job, and /api/local-enc/download gives the image, under its own name, to copy back over the original
  // with the game closed. Nothing goes to the PS5 from here.
  const ENC_IMAGE = /^sdimg_(SAVEDATASARC[0-9]{4}|sce_sdmemory)$/;
  const ENC_MAX = 192 * 1048576;                      // encsave.MAX_UPLOAD: a zip of a whole title folder
  const encName = n => n === 'sdimg_sce_sdmemory' ? 'Autosave' : slotLabel(n.replace('sdimg_SAVEDATA', ''));
  // what the picker holds: busy ('read' or 'open'), an error code, the saves to choose from (a zip's: id; a folder's:
  // files, not sent yet), and on the Edit step the account typed for the save open now (sel)
  const encState = () => S.enc || (S.enc = {busy: null, error: null, saves: null, id: null, files: null, account: null, sel: null});
  function encPick(busy) {
    const st = S.state;
    return `<div class="file-pick enc-pick"><span class="porthole" aria-hidden="true">${ic('lock')}</span>
        <div class="fp-text"><strong>Jailbroken PS5 or no Data Transfer? Open an encrypted save</strong>
          <p>${riskTag('experimental')}</p>
          <p class="note">For a PS5 that can’t pair or use Data Transfer. Save Garage decrypts the save with your GarlicSaves sign-in, and encrypts it again for the same PS5 user when you’re done.</p>
          <ol class="how plat-steps enc-steps">
            <li><strong>With FTP, copy the save off the PS5. It is in this folder:</strong><span class="path" data-no-i18n>/user/home/&lt;user&gt;/savedata_prospero/&lt;TITLE&gt;/</span></li>
            <li><strong>Choose it here, then edit it.</strong></li>
            <li><strong>Download the encrypted file.</strong></li>
            <li><strong>Close the game, then copy the file back over the original with FTP, under the same name.</strong></li>
            <li><strong>Load it from Load Game, or with Continue for the Autosave.</strong></li></ol>
          <p class="note"><span>Manual saves:</span> <span class="fn" data-no-i18n>sdimg_SAVEDATASARC0000 … sdimg_SAVEDATASARC0014</span></p>
          <p class="note"><span>Autosave:</span> <span class="fn" data-no-i18n>sdimg_sce_sdmemory</span></p>
          ${st.encryptedCrypto ? '' : `<div class="callout signin-first"><span>Decrypting and encrypting the save needs your GarlicSaves sign-in. Nothing is sent to your PS5.</span><button class="btn small primary" type="button" data-act="signin" data-back="">${ic('sign-in', 1)}Sign in to GarlicSaves</button></div>`}</div>
        <div class="row fp-acts"><label class="btn small file-btn">${ic('upload')}<span>Choose the encrypted file</span><input type="file" data-enc-open ${busy}></label>
          <label class="btn small file-btn">${ic('upload')}<span>Choose the save folder</span><input type="file" webkitdirectory data-enc-folder ${busy}></label></div>
        <div class="fp-slots" data-enc-box>${encBox()}</div>
        <div class="fp-slots">${jobBox('enc-open')}</div></div>`;
  }
  function encBox() {
    const E = encState(), off = running() || E.busy ? 'disabled' : '';
    if (E.busy) return `<p class="loading" role="status">${E.busy === 'open' ? 'Starting the decryption…' : 'Reading the file…'}</p>`;
    const err = E.error ? `<div class="callout danger" role="alert" tabindex="-1">${esc(ERR[E.error] || ERR.internal)}</div>${signinFix(E.error, '')}` : '';
    const pick = E.saves && E.saves.length > 1 ? `<p class="note">Choose the save to open.</p><div class="row">${E.saves.map(x => `<button class="btn small" type="button" data-act="enc-pick" data-name="${esc(x.name)}" ${off}>${esc(T(encName(x.name)))}</button>`).join('')}</div>` : '';
    return err + pick;
  }
  function encRedraw() { for (const el of $$('[data-enc-box]')) swap(el, encBox()); }
  // one file: it goes up and, when it is one save, starts decrypting; a zip may hold several to choose from
  async function encFile(blob, name) {
    if (running()) return;
    if (dirtySlots(S.state).length && !confirm(T('Open another save? Edits you haven’t saved here are lost.'))) return;
    const E = encState();
    Object.assign(E, {error: null, saves: null, id: null, files: null});
    if (!S.state.encryptedCrypto) E.error = 'not_signed_in';
    else if (!blob || !blob.size || blob.size > ENC_MAX) E.error = blob?.size ? 'enc_too_big' : 'enc_none';
    if (E.error) { encRedraw(); platFocus('[data-enc-box] [role="alert"]'); return; }
    E.busy = 'read'; encRedraw();
    try {
      const info = await api('/api/local-enc/inspect?' + new URLSearchParams({name}), blob);
      E.id = info.id; E.saves = info.saves || [];
      if (E.saves.length === 1) { E.busy = null; return encOpen(E.saves[0].name); }
    } catch (e) { E.error = e.code || 'request_failed'; }
    E.busy = null; encRedraw();
    platFocus(E.error ? '[data-enc-box] [role="alert"]' : '[data-enc-box] [data-act="enc-pick"]');
  }
  // a folder (the title folder, or the whole savedata_prospero): only its story save images, chosen here before one goes up
  function encFolder(files) {
    const E = encState(), found = {};
    Object.assign(E, {error: null, saves: null, id: null, files: null});
    for (const f of files) if (ENC_IMAGE.test(f.name) && !found[f.name]) found[f.name] = f;
    const names = Object.keys(found).sort((a, b) => (a === 'sdimg_sce_sdmemory') - (b === 'sdimg_sce_sdmemory') || (a < b ? -1 : a > b ? 1 : 0));
    if (names.length === 1) return encFile(found[names[0]], names[0]);
    if (!names.length) E.error = 'enc_none'; else { E.files = found; E.saves = names.map(name => ({name})); }
    encRedraw();
    platFocus(E.error ? '[data-enc-box] [role="alert"]' : '[data-enc-box] [data-act="enc-pick"]');
  }
  async function encOpen(name) {
    const E = encState();
    if (E.files) { const f = E.files[name]; E.files = null; if (f) encFile(f, name); return; }
    if (!E.id || running()) return;
    E.busy = 'open'; E.error = null; encRedraw();
    try { await api('/api/local-enc/open', {id: E.id, name}); E.saves = null; } catch (e) { E.error = e.code || 'request_failed'; }
    E.busy = null; encRedraw();
  }
  // an image that isn't the size its param.sfo declares, in a way Save Garage doesn't repair (engine/encsave.py
  // check_allocation_result; CE-100028-1, found by someasshole): sent anyway, with this warning
  const CLOUD_RISK = 'This save’s image isn’t the size its param.sfo declares. It loads on the PS5, but a PS Plus cloud copy of it may fail to download (CE-100028-1). Keep the original save as your backup.';
  // the Edit step of a save opened from an encrypted image: the account it is encrypted for, and its export
  function encPanel(s) {
    const st = S.state, e = st.encrypted, E = encState(), x = e.export;
    if (E.sel !== st.selectionId) { E.sel = st.selectionId; E.account = null; }
    const acct = E.account ?? e.account ?? '', ok = /^[0-9a-fA-F]{16}$/.test(acct.trim()), busy = running();
    return `<div class="enc-out">
      <div class="lf-head"><h3>Back to your PS5, encrypted</h3>${riskTag('experimental')}</div>
      <p class="detail">Save your edits, then encrypt the save again. It comes out as a file with the same name and size as the one you opened, to copy back over the original.</p>
      <label class="plat-slot enc-acct"><span>PS5 account ID</span>
        <input class="ip" id="enc-acct" type="text" maxlength="16" spellcheck="false" autocomplete="off" autocapitalize="off" value="${esc(acct)}" data-enc-account ${busy ? 'disabled' : ''}></label>
      <p class="note">${e.account === '0000000000000000' ? 'From the save’s param.sfo. All zeros is a PS5 user that was never signed in to PSN, which is usual on a jailbroken PS5, and right for it.' : 'From the save’s param.sfo.'} Change it only to sign the save for another PS5 user: 16 hex digits, in the order param.sfo keeps them.</p>
      <p class="note" data-enc-bad ${ok ? 'hidden' : ''}>An account ID is 16 hex digits, 0 to 9 and A to F.</p>
      ${dirty(s) ? '<p class="note">Save your edits first: the encrypted file takes the save as it was last saved.</p>' : ''}
      ${st.encryptedCrypto ? '' : `<div class="callout signin-first"><span>${esc(ERR.not_signed_in)}</span><button class="btn small primary" type="button" data-act="signin" data-back="edit">${ic('sign-in', 1)}Sign in to GarlicSaves</button></div>`}
      <div class="row"><button class="btn${dirty(s) || x?.upToDate ? '' : ' primary'}" type="button" data-act="enc-export" ${busy || !ok || !st.encryptedCrypto ? 'disabled' : ''}>${ic('lock')}Encrypt the save</button></div>
      ${jobBox('enc-export')}
      ${x ? encDone(x, st) : ''}</div>`;
  }
  const encDone = (x, st) => `<div class="callout${x.upToDate ? ' info' : ''} enc-done">
      ${x.upToDate ? '' : '<p><strong>Your saved edits changed since this file was made. Encrypt the save again.</strong></p>'}
      <p><span>Encrypted for this PS5 account ID:</span> <span class="fn" data-no-i18n>${esc(x.account)}</span></p>
      ${x.cloudRisk ? `<p class="note cloud-risk">${esc(CLOUD_RISK)}</p>` : ''}
      <div class="row"><a class="btn${x.upToDate ? ' primary' : ''}" href="/api/local-enc/download?${new URLSearchParams({selectionId: st.selectionId})}" download="${esc(x.name)}">${ic('download')}Download the encrypted file</a></div>
      <ol class="how plat-steps enc-steps"><li><strong>Close GTA VI on the PS5.</strong></li>
        <li><strong>With FTP, copy the file into the save’s folder on the PS5, over the original with the same name:</strong><span class="path" data-no-i18n>${esc(x.name)}</span></li>
        <li><strong>Start the game and load the save from Load Game, or with Continue for the Autosave.</strong></li></ol>
      <p class="note">Keep a copy of the original file until the game has loaded the edited save.</p></div>`;
  function encExport() {
    const st = S.state, s = slotOf(S.slot), E = encState();
    if (running() || !st.encrypted || !s) return;
    if (dirty(s) && !confirm(T('Edits you haven’t saved yet are left out. Go on?'))) return;
    const acct = (E.account ?? st.encrypted.account ?? '').trim();
    act('/api/local-enc/export', {selectionId: st.selectionId, account: acct.toLowerCase() === st.encrypted.account ? null : acct});
  }
  // the open download's Edit step while an edited file waits to go into one of its saves
  function returnPanel(s) {
    const target = slotOf(returnTarget), cross = !!target && (returnFile.name === 'memory.dat') !== (target.inner === 'memory.dat');
    const first = !editCount(draftOf(s.file), s.file) && !s.modified;      // else the bar's Save or Go to send back is the one
    const from = otherPlatform(returnFrom) ? returnFrom : null;
    return `<section class="panel return-file" aria-labelledby="rf-h"><div class="lf-head"><h2 class="h3" id="rf-h">Send your edited file to the PS5</h2>${from ? `${platTag(from)}${riskTag('caution')}` : ''}</div>
      <p class="detail">Choose the save it replaces above. Your file takes that save’s place and keeps its mission title on the PS5. The other saves of this download go back as they are.</p>
      ${from ? `<p class="detail">Sending a save from an Xbox, VIctory or Whiplash with Data Transfer hasn’t been tested yet.</p>${journey('pick', from, true)}` : ''}
      <dl class="from-to"><div><dt>Your file</dt><dd><span>${slotLabel(returnFile.name)}</span> <span data-no-i18n>(${esc(returnFile.name)})</span></dd></div>
        <div><dt>Replaces</dt><dd>${target ? `<span>${slotLabel(target.inner)}</span>: <span data-no-i18n>${esc(missionName(target))}</span>` : '<span>Choose a save above.</span>'}</dd></div></dl>
      ${cross ? '<div class="callout">This moves progress between the Autosave and a manual save. Continue in the game loads the Autosave.</div>' : ''}
      <div class="row"><button class="btn${first ? ' primary' : ''}" data-act="attach-local" ${!target || running() ? 'disabled' : ''}>${ic('send', 1)}Use your file in this save</button>
        <button class="btn quiet" data-act="return-cancel">Cancel</button></div>
      ${jobBox('recover')}</section>`;
  }

  function viewConnect() {
    if (window.SGPlatformChoice.needsChoice()) return window.SGPlatformChoice.platformChoiceHTML();
    return (window.SGPlatformChoice.isSupported() ? '<div class="sgpm-return-row"><button class="btn quiet sgpm-return" type="button" data-sgpm-choice="reset">Choose your console</button></div>' : '') + viewPSConnect();
  }

  function viewPSConnect() {
    const list = S.consoles, found = !!list?.length;
    return `
      <section class="title-card"><span class="chip">Step 1</span><h1>Find your PS5</h1>
        <p>Turn the PS5 on and leave it on the home screen. It has to be on the same home network as this computer.</p></section>
      <div class="stack">
        ${returnFile ? returnNote() : ''}
        <div class="find">
          <button class="btn ${found ? '' : 'primary'}" data-act="discover" ${S.searching ? 'disabled aria-busy="true"' : ''}>${ic(S.searching ? 'spinner' : 'search')}${S.searching ? 'Searching…' : 'Find my PS5'}</button>
          <form data-form="ip"><label class="note" for="ip">Or type its IP address</label>
            <input id="ip" class="ip" inputmode="decimal" autocomplete="off" placeholder="192.168.1.50">
            <button class="btn" type="submit">Use this address</button></form>
        </div>
        ${list ? (list.length ? `<div class="fields">${list.map(c => `
          <div class="field"><div class="name">${esc(c.name)}<span class="help">${esc(c.host)}, system software ${esc(fw(c.firmware))}</span></div>
          <div class="inputs"><button class="btn primary small" data-act="pick" data-host="${esc(c.host)}">${ic('console')}Use this PS5</button></div></div>`).join('')}</div>`
          : empty('No PS5 answered. Check it is on and on the same network, or type its IP address.', 'console')) : ''}
        ${jobBox('connect')}
        ${returnFile ? '' : openLocal()}
      </div>
      <section class="caps" aria-labelledby="caps-h"><h2 id="caps-h">What you can change</h2>
        <p class="note">Story mode only. Every edit is made on a copy, checked against the value it replaces, and can be put back.</p>
        <dl>${CAPS.map(([name, what, risk, icon]) => `<div><dt><span class="porthole" aria-hidden="true">${ic(icon)}</span>${name}</dt><dd>${what}</dd><dd class="r">${riskTag(risk)}</dd></div>`).join('')}</dl>
      </section>`;
  }

  const CAPS = [
    ['Money', 'Bank account and Family Savings, up to what the game can hold.', 'tested', 'cash'],
    ['Ammo', 'Refill or set the ammo for every weapon Lucia and Jason carry, and add guns they don’t have yet.', 'tested', 'ammo'],
    ['Stats', 'Fitness, overpowers and buffs, time played, distances, earnings, wanted levels and trophy counters, with the game’s own labels.', 'tested', 'stats'],
    ['Completion', 'Complete lines of the 100% checklist: robberies, fencing, collectibles, races and activities, stunts, challenges, hoops and the compendium. The new percentage shows before you save.', 'tested', 'checklist'],
    ['World', 'Time of day, health, armour and the map, plus Lucia’s and Jason’s skills, special meter, criminal profile and relationship. Partly tested on PS5.', 'caution', 'world'],
    ['Teleport', 'Place a marker on a 3D map of Leonida, and the save loads in there. Experimental: it doesn’t fully work yet.', 'caution', 'pin'],
    ['All stats and Save data', 'Every one of the save’s values, with names or descriptions for almost all of them. For experts.', 'danger', 'data']];

  const fw = f => /^[0-9a-f]{8}$/i.test(f || '') ? `${Number(f.slice(0, 2))}.${f.slice(2, 4)}` : (f || 'unknown');

  // the page's language for dates, in this computer's own variant of it when the browser has one (en-GB, en-NZ, de-CH):
  // 30 Nov 2026 rather than Nov 30, 2026 on an English page in Britain. A language the page names with its region
  // (pt-BR, zh-CN) stays as it is.
  function dateLang() {
    const page = document.documentElement.lang || 'en';
    if (page.includes('-')) return page;
    return [...(navigator.languages || []), navigator.language].find(l => typeof l === 'string' && l.toLowerCase().startsWith(page + '-')) || page;
  }
  const ymdhm = d => { const p = n => String(n).padStart(2, '0'); return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`; };

  // a download's date, from its folder name ("20261128-120000", this computer's time), or a Unix time ("@1795651200": when
  // a recovery was made or a file was edited on this computer), in the page's language as monthName does it; when(): the
  // same in a span the translator leaves alone, formatted again when the language changes
  function dateOf(id) {
    const v = String(id || ''), m = /^(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})$/.exec(v.split('/').pop());
    const d = v.startsWith('@') ? new Date(1000 * Number(v.slice(1))) : m ? new Date(+m[1], m[2] - 1, +m[3], +m[4], +m[5], +m[6]) : null;
    if (!d || isNaN(d)) return '';
    try { return new Intl.DateTimeFormat(dateLang(), {dateStyle: 'long', timeStyle: 'short'}).format(d); }
    catch { return ymdhm(d); }
  }
  const when = id => `<span class="when" data-no-i18n data-when="${esc(id)}">${esc(dateOf(id))}</span>`;
  new MutationObserver(() => { for (const el of $$('[data-when]')) el.textContent = dateOf(el.dataset.when); })
    .observe(document.documentElement, {attributes: true, attributeFilter: ['lang']});

  // when the PS5 last wrote a save (its savedAt: ISO 8601 in UTC, docs/API.md), as "30 Nov 2026, 14:32" in the page's
  // language and this computer's time zone; '' when it isn't known
  function savedOf(iso) {
    const d = new Date(typeof iso === 'string' ? iso : NaN);
    if (isNaN(d)) return '';
    try { return new Intl.DateTimeFormat(dateLang(), {dateStyle: 'medium', timeStyle: 'short'}).format(d); }
    catch { return ymdhm(d); }
  }
  // the newest savedAt of a list of saves, when two or more of them have one: the save with it is tagged Newest
  const newestOf = list => { const t = list.map(x => x?.savedAt).filter(v => savedOf(v)); return t.length > 1 ? t.reduce((a, b) => (b > a ? b : a)) : null; };
  // "Saved 30 Nov 2026, 14:32" under a save's mission title, and Newest on the newest save of the list (newest: that
  // time). Drawn in the page's language (so it works in lists the translation leaves alone too) and drawn again when the
  // language changes. Nothing when the time isn't known.
  const savedBody = (iso, isNewest) => `<span class="sv">${esc(T('Saved'))} <time class="when" datetime="${esc(iso)}">${esc(savedOf(iso))}</time></span>`
    + (isNewest ? `<span class="newest">${esc(T('Newest'))}</span>` : '');
  const saved = (iso, newest) => savedOf(iso) ? `<span class="saved" data-no-i18n data-saved="${esc(iso)}"${iso === newest ? ' data-newest' : ''}>${savedBody(iso, iso === newest)}</span>` : '';
  new MutationObserver(() => { for (const el of $$('[data-saved]')) el.innerHTML = savedBody(el.dataset.saved, el.hasAttribute('data-newest')); })
    .observe(document.documentElement, {attributes: true, attributeFilter: ['lang']});

  // Save Garage's backup service (state.backupService): official builds only. When GarlicSaves can't decrypt, encrypt
  // or re-sign a save, or the job has waited 3 minutes in its queue, savegarage.dev's relay does it on the maintainer's
  // console. On by default; saved in config.json.
  function backupToggle(st) {
    const b = st.backupService;
    if (!b?.available) return '';
    return `<div class="opt"><label class="toggle small"><input type="checkbox" role="switch" data-act="backup-service" aria-describedby="backup-service-help" ${b.on ? 'checked' : ''}><span class="track" aria-hidden="true"></span> Use Save Garage’s backup service if GarlicSaves is down or slow</label>
        <p class="note" id="backup-service-help">When GarlicSaves can’t decrypt, encrypt or re-sign a save, or the job has waited 3 minutes in its queue, Save Garage’s own service at savegarage.dev does it instead. The save and its PSN account ID go there over HTTPS, are processed in memory and aren’t stored.</p></div>`;
  }

  // ---- signing in to GarlicSaves (state.garlic): the code to enter on GarlicSaves, the wait, the result
  function viewSignin() {
    const st = S.state, g = st.garlic || {}, s = g.signin || {};
    const chip = `<span class="chip">Step ${stepNo('signin', st)}</span>`;
    const busy = s.status === 'starting' || s.status === 'waiting';
    const err = s.status === 'error' ? `<div class="callout danger" role="alert">${esc(signinError(s))}</div>` : '';
    if (g.signedIn && !busy) {
      return `
      <section class="title-card">${chip}<h1>Signed in to GarlicSaves</h1>
        ${g.username ? `<p>GarlicSaves account: <strong data-no-i18n>${esc(g.username)}</strong></p>` : ''}
        <p>Save Garage needs your sign-in to pair, download, save edits and send saves back.</p></section>
      <div class="stack">
        ${g.refused ? '<div class="callout danger" role="alert">GarlicSaves refused this sign-in. It may have been turned off, or it may have expired. Sign in again to go on.</div>' : ''}
        ${err}
        <div class="row">${g.refused ? `<button class="btn primary" data-act="signin">${ic('sign-in', 1)}Sign in again</button>` : `<button class="btn primary" data-act="signin-done">Continue${ic('arrow-right', 1)}</button>`}
          ${g.stored ? `<button class="btn" data-act="signout" ${running() ? 'disabled' : ''}>Sign out</button>` : ''}</div>
        ${g.stored ? '<p class="note">Signing out only forgets the key on this computer.</p>' : ''}
        ${backupToggle(st)}
        ${jobBox('signin')}
      </div>`;
    }
    const link = webLink(s.link);
    const waiting = s.status === 'waiting' && s.code ? `
        <div class="panel signin-code" data-signin-code>
          <div class="lbl">Enter this code on GarlicSaves</div>
          <div class="code" data-no-i18n>${esc(s.code)}</div>
          ${link ? `<a class="btn primary" data-signin-open href="${esc(link)}" target="_blank" rel="noopener noreferrer">Open GarlicSaves${ic('external', 1)}</a>
          <p class="note">To use another device, open this address there: <span class="addr" data-no-i18n>${esc(link)}</span></p>` : ''}
        </div>` : '';
    return `
      <section class="title-card">${chip}<h1>Sign in to GarlicSaves</h1>
        <p>Save Garage decrypts and encrypts saves through GarlicSaves, which now asks each app that uses it to sign in with your own GarlicSaves account. You do this once on this computer.</p></section>
      <div class="stack">
        ${S.signinFor && !busy ? `<div class="callout">${esc(ERR.not_signed_in)}</div>` : ''}
        ${err}
        ${busy ? `${waiting}
        <div class="job" role="status"><div class="stage">${s.status === 'waiting' ? 'Waiting for you to approve the sign-in on GarlicSaves' : 'Asking GarlicSaves for a sign-in code…'}</div>
          ${s.status === 'waiting' ? '<div class="detail" data-signin-left></div>' : ''}
          <div class="bar"><span></span></div>
          <div class="row"><button class="link" data-act="signin-cancel">Cancel</button></div></div>` : `
        <ol class="how">
          <li><strong>Click Sign in to GarlicSaves below.</strong><span class="path">Save Garage asks GarlicSaves for a code.</span></li>
          <li><strong>Open the GarlicSaves page, sign in and enter the code.</strong><span class="path">You can open it on this computer or on your phone.</span></li>
          <li><strong>Come back here.</strong><span class="path">Save Garage carries on by itself once you have approved the sign-in.</span></li>
        </ol>
        <div class="row"><button class="btn primary" data-act="signin">${ic('sign-in', 1)}Sign in to GarlicSaves</button></div>`}
        <p class="note">GarlicSaves gives Save Garage on this computer a key of its own. Save Garage keeps it in its data folder, readable only by you, and sends it only to GarlicSaves. It never appears on this page.</p>
        ${jobBox('signin')}
      </div>`;
  }

  // the minutes left to enter the code, updated in place (the page polls every second)
  function renderSigninLeft() {
    const el = $('[data-signin-left]'), s = S.state?.garlic?.signin;
    if (!el || !s) return;
    const t = s.expiresIn != null ? `The code expires in ${Math.max(1, Math.ceil(s.expiresIn / 60))} min.` : '';
    if (el.dataset.en !== t) { el.textContent = t; el.dataset.en = t; }
  }

  // on a step whose task goes through GarlicSaves, while not signed in: why, and the way to sign in
  const signinFirst = back => mustSignIn(S.state)
    ? `<div class="callout signin-first"><span>${esc(ERR.not_signed_in)}</span><button class="btn small primary" data-act="signin" data-back="${back}">${ic('sign-in', 1)}Sign in to GarlicSaves</button></div>` : '';

  function viewPair() {
    const st = S.state, prev = st.pairingStatus === 'previous', keep = st.rememberPairing !== false;
    return `
      <section class="title-card"><span class="chip">Step ${stepNo('pair', st)}</span><h1>Pair your PS5</h1>
        <p>${keep ? 'You only do this once for each PS5.' : 'Pairing is kept for this session only.'} Pairing waits up to 5 minutes for you.</p></section>
      <div class="stack">
        ${returnFile && (!S.state.hasSession || !S.state.paired) ? returnNote() : ''}
        ${signinFirst('pair')}
        ${prev ? '<div class="callout">This PS5 was paired on an earlier system software version. Pair it again for the new version.</div>' : ''}
        <ol class="how">
          <li><strong>Click Start pairing below.</strong></li>
          <li><strong>On the PS5, open Data Transfer.</strong><span class="path">${PS5_TRANSFER}.</span></li>
          <li><strong>Pick “Save Garage Pairing” from the list.</strong><span class="path">The PS5 then says it can’t transfer data. That’s expected: the pairing has already happened.</span></li>
        </ol>
        <div class="row">
          <button class="btn primary" data-act="pair" ${running() ? 'disabled' : ''}>${ic('pair')}Start pairing</button>
          ${st.paired ? `<button class="btn quiet" data-act="pair-forget" ${running() ? 'disabled' : ''}>Forget pairing</button>` : ''}
        </div>
        <div class="opt"><label class="toggle small"><input type="checkbox" role="switch" data-pair-remember aria-describedby="pair-remember-help" ${keep ? 'checked' : ''} ${running() ? 'disabled' : ''}><span class="track" aria-hidden="true"></span> Remember pairing across restarts</label>
          <p class="help" id="pair-remember-help">When off, pairing is kept only until Save Garage closes.</p></div>
        ${jobBox('pair')}
      </div>`;
  }

  // a recent download for this PS5 that still needs decryption (asked for on the Download step, never in /api/state)
  async function showPendingDecrypt(box) {
    if (!box || box.dataset.busy) return;
    box.dataset.busy = '1';
    try {
      const res = await api('/api/pending-decrypt');
      if (!box.isConnected) return;
      const p = res?.pending;
      box.innerHTML = p ? `<div class="callout info"><div><strong>Downloaded save waiting to be decrypted</strong>
          <div>The download from ${when(p.date)} (${p.slotCount === 1 ? '1 story save' : `${nf.format(p.slotCount)} story saves`}${p.user ? ` for ${esc(p.user)}` : ''}) is already on this computer. Retry decrypting it here without connecting to the PS5 again.</div>
          <div class="row"><button class="btn primary" type="button" data-act="retry-decrypt" ${running() ? 'disabled' : ''}>${ic('refresh')}Retry decrypting</button></div></div></div>` : '';
    } catch {
      if (box.isConnected) box.innerHTML = '';
    } finally { delete box.dataset.busy; }
  }

  function viewDownload() {
    const again = S.state.hasSession;
    return `
      <section class="title-card"><span class="chip">Step ${stepNo('download', S.state)}</span><h1>Download your save</h1>
        <p>The PS5 restarts into transfer mode during the download and restarts again when it’s done.</p></section>
      <div class="stack">
        ${returnFile && (!S.state.hasSession || !S.state.paired) ? returnNote() : ''}
        ${signinFirst('download')}
        <div data-pending-decrypt></div>
        ${again ? '<div class="callout">You already have a save downloaded. Downloading again replaces it here, and edits you haven’t sent are lost.</div>' : ''}
        <ol class="how">
          <li><strong>In GTA VI, save your game, then go back to the PS5 home screen.</strong></li>
          <li><strong>Click Download save.</strong></li>
          <li><strong>When this page asks, hold the PS5 power button for about one second, then let go. It beeps after you let go.</strong></li>
        </ol>
        <div class="row"><button class="btn primary" data-act="download" ${running() ? 'disabled' : ''}>${ic('download')}Download save</button></div>
        <div class="opt"><label class="toggle small"><input type="checkbox" role="switch" data-reuse-download aria-describedby="reuse-help" ${S.reuse ? 'checked' : ''} ${running() ? 'disabled' : ''}><span class="track" aria-hidden="true"></span> Use an earlier download again if the saves on the PS5 look unchanged</label>
          <p class="help" id="reuse-help">This skips copying the saves from the PS5. It goes only by the dates and sizes the PS5 reports, so it can’t see saves sent to the PS5 from another computer, another data folder or an older Save Garage. If you sent saves that way, leave this off: it would give you the older copy.</p></div>
        ${jobBox('download')}
        ${openLocal()}
      </div>`;
  }

  // the save's 100% figure, from the Completion tab's checklist when it's loaded, else from the stats
  function overallOf(s) {
    const c = S.comp[s.file]?.checklist?.overall;
    if (c) return c.stored ?? c.computed;
    const f = (S.detail[s.file]?.featured || []).find(x => x.id === 'overall_pct');
    const v = f?.entries?.[0]?.value;
    return typeof v === 'number' ? v : null;
  }

  // the figure after the edits picked so far, once the app has worked it out
  function afterOf(s) {
    const P = S.preview[s.file], d = S.drafts[s.file];
    if (!P?.data?.ok || P.busy || !d || (!Object.keys(checklistPicks(d.completion)).length && !Object.keys(d.stats || {}).length && !gunCount(d.guns) && !wdCount(d.items) && !gaCount(d.garage))) return null;
    return P.data.overall.computed;
  }

  function sortedSlots(st) {
    return [...(st.slots || [])].sort((a, b) => (b.file === 'sdimg_sce_sdmemory') - (a.file === 'sdimg_sce_sdmemory') || b.file.localeCompare(a.file));
  }

  function moneySummary(s) {
    const get = k => (s.items || []).filter(x => x.kind === k).reduce((a, x) => a + x.value, 0);
    const parts = [['bank', 'Bank'], ['savings', 'Family Savings'], ['cash', 'Cash']].filter(([k]) => (s.items || []).some(x => x.kind === k))
      .map(([k, n]) => `${n} <span class="cash">$${nf.format(get(k))}</span>`);
    return parts.join(', ');
  }

  function viewEdit() {
    const st = S.state;
    const s = slotOf(S.slot);
    if (!s) return empty('No story saves were found in this download.', 'save');
    const sel = SECTIONS.some(([id]) => id === S.tab) ? S.tab : 'overview';
    const newest = newestOf(st.slots || []);
    return `
      <section class="title-card"><span class="chip">${label(s)}</span><h1 data-no-i18n>${esc(missionName(s))}</h1>
        ${st.user?.name ? `<p>PS5 account: <strong>${esc(st.user.name)}</strong></p>` : ''}
        <p>${moneySummary(s) || 'No money balances in this save'}.${overallOf(s) != null ? ` 100% completion: <strong>${nf2.format(overallOf(s))}%</strong>${afterOf(s) != null ? `, <strong class="gold">${nf2.format(afterOf(s))}%</strong> after your edits` : ''}.` : ''}${s.file === 'sdimg_sce_sdmemory' ? ' Continue in the game loads this save.' : ''}${s.modified && !st.localEdit ? ' This save has edits waiting to be sent.' : ''}</p></section>
      <div class="saves" role="group" aria-label="Choose a save">${sortedSlots(st).map(x => `
        <button class="save" data-act="slot" data-file="${esc(x.file)}" aria-pressed="${x.file === s.file}">
          <span class="k">${label(x)}</span><span class="t" data-no-i18n>${esc(missionName(x))}</span>${x.xboxContainer && x.percent != null ? `<span>${nf2.format(x.percent)}%</span>` : ''}${saved(x.savedAt, newest)}${x.modified ? '<span class="m">Edited</span>' : ''}</button>`).join('')}</div>
      ${st.reuseSummary?.localGroup ? `<div class="callout info reused">Save Garage used an earlier download again instead of copying the saves from the PS5.${st.reuseSummary.sourceDate ? ` Download date: ${when(st.reuseSummary.sourceDate)}` : ''}</div>` : ''}
      ${snapshotNote(st)}
      ${st.localEdit ? (xboxUI() ? window.SGXboxFlow.localPanel() : localPanel(s)) : `
      ${returnFile ? returnPanel(s) : ''}
      ${s.recovered && !returnFile ? `<div class="callout info recovered">This save holds your file from this computer now, and it goes to the PS5 with the rest of this download. It keeps its own mission title on the PS5.</div>${S.journeyFrom && st.recoveredSlot === s.file ? `<div class="plat-journey">${journey('send', S.journeyFrom, true)}</div>` : ''}` : ''}
      ${onThisComputer() ? `<details class="other-save" data-keep="otherSave" ${S.keep.otherSave ? 'open' : ''}><summary>${ic('chevron-down')}Open another save</summary>${openLocal()}</details>${downloadOut()}` : ''}`}
      ${(st.skipped || []).length ? `<div class="callout skipped"><div>Save Garage couldn’t read these saves, so they can’t be edited this time. They stay on the PS5 as they are, and you can edit the other saves as usual. Downloading again later may help.<ul class="skipped-list">${st.skipped.map(x => `
        <li><span>${label(x)}</span>: <span data-no-i18n>${esc(skippedName(x))}</span>${saved(x.savedAt)}${x.why === 'decrypt' ? ' <span class="note">This save couldn’t be decrypted, the others are fine.</span>' : ''}</li>`).join('')}</ul></div></div>` : ''}
      <div class="sections" role="tablist" aria-label="What to edit">${SECTIONS.map(([id, name, icon]) => `
        <button class="round" role="tab" id="tab-${id}" aria-selected="${sel === id}" aria-controls="panel" tabindex="${sel === id ? 0 : -1}" data-act="tab" data-tab="${id}"><span class="disc">${ic(icon)}<span class="tag" data-count="${id}"></span></span><span class="lbl">${name}</span></button>`).join('')}</div>
      <section role="tabpanel" id="panel" aria-labelledby="tab-${sel}">${panel(s)}</section>`;
  }

  // reading part of the save: what is happening, then the shape of what is coming
  const loading = text => `<div class="loading" role="status">${esc(text)}</div><div class="skel" aria-hidden="true"><i></i><i></i><i></i></div>`;
  const failed = code => `<div class="callout danger">${esc(ERR[code] || ERR.internal)} <button class="btn small" data-act="reload">${ic('refresh')}Try again</button></div>`;

  function panel(s) {
    if (!SECTIONS.some(([id]) => id === S.tab) || S.tab === 'overview') return panelOverview(s);
    if (S.tab === 'trophies') return S.trophies[s.file]?.failed ? failed(S.trophies[s.file].failed) : S.trophies[s.file] ? panelTrophies(s) : loading('Reading this save…');
    if (S.tab === 'money') return panelMoney(s);
    if (S.tab === 'wardrobe') return S.catalog?.failed ? failed(S.catalog.failed) : S.items[s.file]?.failed ? failed(S.items[s.file].failed) : panelWardrobe(s);
    if (S.tab === 'garage') return S.garage[s.file]?.failed ? failed(S.garage[s.file].failed) : S.garage[s.file] ? panelGarage(s) : loading('Reading this save…');
    if (S.tab === 'teleport') return S.world[s.file]?.failed ? failed(S.world[s.file].failed) : S.world[s.file] ? panelTeleport(s) : loading('Reading this save…');
    const d = S.detail[s.file];
    if (!d) return loading('Reading this save…');
    if (d.failed) return failed(d.failed);
    if (S.tab === 'all' && S.stats[s.file]?.failed) return failed(S.stats[s.file].failed);
    if (S.tab === 'ammo') return panelAmmo(s, d);
    if (S.tab === 'consumables') return panelConsumables(s, d);
    if (S.tab === 'stats') return panelStats(s, d);
    if (S.tab === 'data') return S.sd[s.file]?.failed ? failed(S.sd[s.file].failed) : S.sd[s.file] ? panelData(s) : loading('Reading this save…');
    if (S.tab === 'world') return S.world[s.file]?.failed ? failed(S.world[s.file].failed) : S.world[s.file] ? panelWorld(s) : loading('Reading this save…');
    if (S.tab === 'completion') return S.comp[s.file]?.failed ? failed(S.comp[s.file].failed) : S.comp[s.file] ? panelCompletion(s) : loading('Reading this save…');
    if (S.tab === 'all') return S.stats[s.file] ? panelAll(s) : loading('Loading every stat in this save…');
    return '';
  }

  // ---- the overview: Lucia and Jason with their levels and cash, and the bank. Reads World for the levels without
  // holding up the page: the rings wait unlit until it arrives
  const LEVEL_ICON = {muscle: 'strength', cardio: 'cardio', focus: 'focus'};
  // the ring's tube segments, one per level: arcs of radius 30 on a 72-unit dial, a gap between each, from the top
  function arcs(n) {
    const slot = 360 / n, gap = n > 4 ? 14 : 16, pt = a => { const r = a * Math.PI / 180; return `${(36 + 30 * Math.sin(r)).toFixed(2)} ${(36 - 30 * Math.cos(r)).toFixed(2)}`; };
    return Array.from({length: n}, (_, i) => `M${pt(i * slot + gap / 2)}A30 30 0 0 1 ${pt((i + 1) * slot - gap / 2)}`);
  }
  const dial = (level, n) => `<svg viewBox="0 0 72 72">${arcs(n).map((d, i) => `<path class="ring-seg${i < level ? ' is-lit' : ''}" d="${d}"/><path class="ring-core${i < level ? ' is-lit' : ''}" d="${d}"/>`).join('')}</svg>`
    + `<span class="ring-val fig">${level ? level : '–'}<small>/${n}</small></span>`;
  // a skill ring: label and icon, the level of max (0: not known yet), was: the level before an edit
  function ring({label, icon, level, max, was = null, labelFor = '', changed = false}) {
    const edited = changed || (was != null && was !== level);
    const lbl = labelFor ? `<label class="ring-lbl" for="${labelFor}">${ic(icon)}${label}</label>`
      : `<span class="ring-lbl">${ic(icon)}${label}${level ? `<span class="vh"> ${level}/${max}</span>` : ''}</span>`;
    return `<div class="ring${edited ? ' is-changed' : ''}${level ? '' : ' is-pending'}" data-level="${level || 0}">
      <div class="ring-dial" aria-hidden="true">${dial(level, max)}</div>${lbl}${labelFor ? '' : `<span class="ring-was">${was != null && was !== level ? `was ${was}` : ''}</span>`}</div>`;
  }

  function panelOverview(s) {
    const W = S.world[s.file], d = draftOf(s.file), dw = d.world || {}, items = s.items || [];
    const L = W && !W.failed ? W.levels : null;
    const shown = x => { const dr = x && d.money[`${x.inv}:${x.idx}`]; return dr ? dr.newValue : x?.value; };
    const why = !W ? '' : W.failed ? ERR[W.failed] || ERR.internal : !L ? 'This part of the save can’t be read yet.' : L.problem ? ERR['save_' + L.problem] || ERR.save_layout_changed : '';
    const card = (key, inv, name) => {
      const c = L && !L.problem ? L.characters?.find(x => x.key === key) : null, lv = dw.levels?.[key] || {};
      const rings = LEVELS.map(a => {
        const x = c?.levels?.[a], n = x ? Math.max(x.max, x.value) + 1 : (a === 'muscle' ? 5 : 4);
        if (!x) return ring({label: LEVEL_LABEL[a], icon: LEVEL_ICON[a], level: 0, max: n});
        const now = x.value + 1;
        return ring({label: LEVEL_LABEL[a], icon: LEVEL_ICON[a], level: lv[a] != null ? lv[a] + 1 : now, max: n, was: lv[a] != null ? now : null});
      }).join('');
      const cash = items.find(x => x.kind === 'cash' && x.inv === inv), v = shown(cash);
      return `<article class="char" style="--tube: var(--sg-tube-${key})" aria-labelledby="ov-${key}">
        <div class="char-art"><img src="art/${key}-portrait-1200.webp" alt="" width="900" height="1200" decoding="async"><div class="char-name"><h2 id="ov-${key}">${name}</h2><i class="dot" aria-hidden="true"></i></div></div>
        <div class="char-rings">${rings}</div>${why ? `<p class="char-msg">${esc(why)}</p>` : '<div></div>'}
        <footer class="char-foot"><div class="char-stat"><span class="lbl">Cash</span><span class="${cash ? 'cash' : 'none'} fig">${cash ? '$' + nf.format(v) : '–'}</span>${cash && v !== cash.value ? `<span class="was">was $${nf.format(cash.value)}</span>` : ''}</div>
          <button class="btn small quiet go" id="ov-${key}-go" aria-labelledby="ov-${key}-go ov-${key}" data-act="tab" data-tab="world" data-who="${key}">Edit${ic('chevron-right', 1)}</button></footer>
      </article>`;
    };
    const bank = items.find(x => x.kind === 'bank'), sav = items.find(x => x.kind === 'savings');
    const bv = shown(bank), changed = bank && bv !== bank.value;
    const bankCard = `<article class="bank${bank || sav ? '' : ' is-empty'}" aria-labelledby="ov-bank">
        <div class="bank-stack">${bankFace(bank, sav, shown, 'ov-bank')}</div>
        <p class="bank-note">${bank ? (bank.empty ? esc(`Empty account (experimental). Up to $${nf.format(bank.max)}: what the bank’s own money boxes hold at this point in the story.`) : esc(`Up to $${nf.format(bank.max)}: what the bank’s own money boxes hold at this point in the story.`)) : esc('Balances of 0 aren’t stored in the save, so they don’t show here.')}</p>
        <footer class="bank-foot"><span class="was">${changed ? `was $${nf.format(bank.value)}` : ''}</span>
          <button class="btn small quiet go" id="ov-bank-go" aria-labelledby="ov-bank-go ov-bank" data-act="tab" data-tab="money">Edit${ic('chevron-right', 1)}</button></footer>
      </article>`;
    return `<div class="overview">${card('lucia', 0, 'Lucia')}${card('jason', 1, 'Jason')}${bankCard}</div>
      ${!W ? '<p class="vh" role="status">Reading this save…</p>' : ''}`;
  }

  // BuckMe's card face, with Family Savings tucked behind it. The amounts are the ones the save will have; data-face
  // marks them so the Money section can update them as you type
  function bankFace(bank, sav, shown, id) {
    return `<div class="bank-face" data-sheen><div class="bank-brand"><b data-no-i18n>BuckMe</b><span class="bank-chip" aria-hidden="true"></span></div>
        <div class="bank-bal"><span class="lbl"${id ? ` id="${id}"` : ''}>Bank account</span><span class="fig"${bank ? ` data-face="${bank.inv}:${bank.idx}"` : ''}>${bank ? '$' + nf.format(shown(bank)) : '–'}</span></div></div>
      ${sav ? `<div class="bank-tuck"><span>Family Savings</span><span class="fig" data-face="${sav.inv}:${sav.idx}">$${nf.format(shown(sav))}</span></div>` : ''}`;
  }

  const riskTag = r => ({tested: `<span class="risk tested">${sign('tested')}Tested on PS5</span>`, caution: `<span class="risk caution">${sign('caution')}Not tested yet</span>`,
                         danger: `<span class="risk danger">${sign('danger')}Can break your save</span>`, untested: `<span class="risk caution">${sign('caution')}Not tested on a PS5 yet</span>`,
                         experimental: `<span class="risk caution">${sign('caution')}Experimental, not tested on a PS5 yet</span>`,
                         fogLeave: `<span class="risk caution">${sign('caution')}Trophy tested on a PS5, the fog fix not yet</span>`,   // fog.py leave one region (1.50.0)
                         reported: `<span class="risk caution">${sign('caution')}Experimental: reported working on PS5 by players</span>`,
                         tpOnce: `<span class="risk caution">${sign('caution')}Experimental, doesn’t fully work yet</span>`,   // Teleport (teleport.py PS5 TEST, ROAD DECKS)
                         platform: `<span class="risk caution">${sign('caution')}Experimental, not tested yet</span>`,   // saves from other platforms
                         stacks: `<span class="risk caution">${sign('caution')}May not be spendable</span>`})[r] || '';
  // a road sign: tested (green square), caution (yellow diamond), danger (red octagon)
  function sign(kind) { return `<svg aria-hidden="true"><use href="#i-sign-${kind}"/></svg>`; }

  // ---- drafts: what the user wants each save to look like, always relative to the original save
  function seedDraft(s) {
    if (S.drafts[s.file]) return;
    const d = {money: {}, ammo: {}, stats: {}, world: {}, raw: {}, completion: {}, guns: {}, items: {}, removeItems: {}, consumables: {}, missingAmmo: {}, outfits: {}, equip: {}, outfitEditor: {}, stacksOn: {}, repairOn: {}};
    const a = s.applied || {};
    if (a.outfitEditor) d.outfitEditor = JSON.parse(JSON.stringify(a.outfitEditor));
    for (const [who, v] of Object.entries(a.equip || {})) if (v && typeof v === 'object') d.equip[who] = JSON.parse(JSON.stringify(v));
    for (const p of a.items?.add || []) d.items[wdKey(p.owner, p.item, p.gun)] = p;
    for (const p of a.removeItems?.remove || []) d.removeItems[`${p.owner}:${p.item}`] = p;
    if (a.fixVariants === true) d.fixVariants = true;              // saved with the weapon variants made equippable
    if (Array.isArray(a.fixInventory?.characters)) d.fixInventory = [...a.fixInventory.characters];   // saved with an inventory repaired
    if (a.storyHair && typeof a.storyHair === 'object') d.storyHair = JSON.parse(JSON.stringify(a.storyHair));   // saved with a story hairstyle
    if (a.garage) gaMerge(d, a.garage);
    if (a.world) d.world = JSON.parse(JSON.stringify(a.world));
    if (a.completion) d.completion = JSON.parse(JSON.stringify(a.completion));
    if (a.guns) d.guns = JSON.parse(JSON.stringify(a.guns));
    for (const [who, ids] of Object.entries(a.consumables || {})) if (Array.isArray(ids) && ids.length) d.consumables[who] = [...ids];
    for (const [who, ids] of Object.entries(a.missingAmmo || {})) if (Array.isArray(ids) && ids.length) d.missingAmmo[who] = [...ids];
    for (const [who, v] of Object.entries(a.outfits || {})) { const w = ofWho(v); if (w.add.length || w.clear.length) d.outfits[who] = ofShape(w); }
    for (const c of a.raw || []) d.raw[rawKey(c.section, c.path)] = c;
    for (const c of a.money || []) {
      d.money[`${c.inv}:${c.idx}`] = c;
      if (c.stacks) d.stacksOn[`${c.inv}:${c.idx}`] = true;       // saved with the bank's extra stacks: the box stays ticked
      if (c.repair) d.repairOn[`${c.inv}:${c.idx}`] = true;       // saved with the BuckMe limit fix (issue #19)
    }
    for (const c of a.ammo || []) d.ammo[`${c.inv}:${c.idx}`] = c;
    for (const c of a.stats || []) d.stats[`${c.group}:${c.row}`] = c;
    S.drafts[s.file] = d;
  }

  // a save's drafts and its picks on the Completion tab, gone: the next state seeds the draft again from what is saved
  function dropDrafts(files) {
    for (const f of files) { delete S.drafts[f]; delete S.stuntSel[f]; delete S.stuntKeys[f]; delete S.preview[f]; }
  }

  const rawKey = (sec, path) => sec + ':' + JSON.stringify(path);
  const draftOf = file => S.drafts[file] || (S.drafts[file] = {money: {}, ammo: {}, stats: {}, world: {}, raw: {}, completion: {}, guns: {}, items: {}, removeItems: {}, consumables: {}, missingAmmo: {}, outfits: {}, equip: {}, outfitEditor: {}, stacksOn: {}, repairOn: {}});
  // the bank's experimental extra stacks, ticked for this bank field ("inv:idx"); its changes then carry stacks: true
  const stacksOn = (file, key) => !!draftOf(file).stacksOn?.[key];
  // the BuckMe limit fix for this bank field: its change carries repair: true, and stays a change at the same amount
  const repairOn = (file, key) => !!draftOf(file).repairOn?.[key];
  // Saved outfits (outfits.py) draft: d.outfits[who] is [outfit ids] to add, or {add: [ids], clear: [slot hexes], place:
  // {id: slot hex}} once a slot is cleared or replaced (place: the slot a replacing outfit goes into); the engine takes
  // either shape. These read and write it either way.
  const ofWho = v => Array.isArray(v) ? {add: v, clear: [], place: {}}
    : (v && typeof v === 'object') ? {add: v.add || [], clear: v.clear || [], place: v.place || {}} : {add: [], clear: [], place: {}};
  const ofShape = x => x.clear.length || Object.keys(x.place || {}).length
    ? {add: [...x.add], clear: [...x.clear], ...(Object.keys(x.place || {}).length ? {place: {...x.place}} : {})} : [...x.add];
  const ofPicks = (file, who) => ofWho(draftOf(file).outfits?.[who]).add;             // the outfit ids to add for a character
  const ofClears = (file, who) => ofWho(draftOf(file).outfits?.[who]).clear;          // the outfit slots (hex) to empty
  const ofPlaces = (file, who) => ofWho(draftOf(file).outfits?.[who]).place;          // {outfit id: the slot (hex) it replaces}
  const ofCount = o => Object.values(o || {}).reduce((n, v) => { const w = ofWho(v); return n + w.add.length + w.clear.length; }, 0);
  const ofEdit = o => { const out = {}; for (const w of ['lucia', 'jason']) { const x = ofWho(o?.[w]); if (x.add.length || x.clear.length) out[w] = ofShape(x); } return out; };
  const ofKey = o => stable(Object.fromEntries(['lucia', 'jason'].map(w => { const x = ofWho(o?.[w]);
    return [w, {add: [...x.add].sort(), clear: [...x.clear].sort(), place: Object.entries(x.place).sort()}]; }).filter(([, v]) => v.add.length || v.clear.length)));
  // Equip item by hash (equip.py) draft: d.equip[who] = {equip: [hash], unequip: [hash], addIfMissing, acknowledgeUnverified}
  const eqCount = e => Object.values(e || {}).reduce((n, v) => n + (v?.equip?.length || 0) + (v?.unequip?.length || 0), 0);
  // Custom Outfit Editor (outfiteditor.py) draft: d.outfitEditor[who] = {slots: {slotHex: target | null}, acknowledgeUnverified}
  const oeCount = e => Object.values(e || {}).reduce((n, v) => n + Object.keys(v?.slots || {}).length, 0);
  const oeEdit = e => Object.fromEntries(Object.entries(e || {}).filter(([, v]) => Object.keys(v?.slots || {}).length)
    .map(([w, v]) => [w, {slots: JSON.parse(JSON.stringify(v.slots)), ...(v.acknowledgeUnverified ? {acknowledgeUnverified: true} : {})}]));
  const eqEdit = e => Object.fromEntries(Object.entries(e || {}).filter(([, v]) => (v?.equip?.length || 0) + (v?.unequip?.length || 0)));
  // write a character's outfit draft from an add list, a clear list and the places, in the engine shape (a plain array
  // when there are no clears or places); a place only for an outfit being added
  const ofSetDraft = (file, who, add, clear, place = {}) => { const d = draftOf(file); d.outfits ||= {}; const a = [...new Set(add)], c = [...new Set(clear)];
    const p = Object.fromEntries(Object.entries(place).filter(([id, sl]) => a.includes(id) && c.includes(sl)));
    if (!a.length && !c.length) delete d.outfits[who]; else d.outfits[who] = ofShape({add: a, clear: c, place: p}); };
  const draftList = d => ({money: Object.values(d.money), ammo: Object.values(d.ammo), stats: Object.values(d.stats), world: {...(d.world || {})},
                           raw: Object.values(d.raw || {}), completion: JSON.parse(JSON.stringify(d.completion || {})), guns: JSON.parse(JSON.stringify(d.guns || {})),
                           ...(wdCount(d.items) ? {items: {add: Object.values(d.items)}} : {}), ...(rmCount(d.removeItems) ? {removeItems: {remove: Object.values(d.removeItems)}} : {}),
                           ...(d.fixVariants ? {fixVariants: true} : {}),
                           ...(fiCount(d.fixInventory) ? {fixInventory: {characters: [...d.fixInventory]}} : {}),
                           ...(shCount(d.storyHair) ? {storyHair: shEdit(d.storyHair)} : {}),
                           ...(gaCount(d.garage) ? {garage: gaEdit(d.garage)} : {}),
                           ...(consCount(d.consumables) ? {consumables: JSON.parse(JSON.stringify(d.consumables))} : {}),
                           ...(consCount(d.missingAmmo) ? {missingAmmo: JSON.parse(JSON.stringify(d.missingAmmo))} : {}),
                           ...(ofCount(d.outfits) ? {outfits: ofEdit(d.outfits)} : {}),
                           ...(eqCount(d.equip) ? {equip: JSON.parse(JSON.stringify(d.equip))} : {}),
                           ...(oeCount(d.outfitEditor) ? {outfitEditor: oeEdit(d.outfitEditor)} : {})});
  // the Completion parts the 100% checklist counts, one change each
  const COMP_PARTS = ['compendium', 'discovery', 'challenges', 'gyms', 'activities', 'robberies', 'fencing', 'activities2', 'hoops', 'vehicles', 'collectibles', 'tasks', 'gangs', 'sidemissions'];
  const partCount = c => COMP_PARTS.filter(k => c && c[k]).length;
  // the cheats pick (challenges.apply_cheats): {cheats: 'all' | [ids], story_flag: true}, or the older {trackers}, as
  // [unlocks cheats, sets the story flag]. On a save whose cheats are read, what it has already isn't a change (a pick
  // copied from another save can hold that)
  function cheatPick(p, C) {
    if (!p) return [false, false];
    if (p.trackers) return [true, false];
    const known = !!(C && !C.problem && C.cheats?.length), all = known && C.cheats.every(c => c.unlocked && c.trackerDone);
    return [p.cheats === 'all' ? !all : (p.cheats || []).length > 0, !!p.story_flag && !(known && C.storyFlag?.set)];
  }
  // the Missed events picks (socialposts.py): one change per event turned on
  const meCount = c => Object.values(c?.missedEvents || {}).filter(Boolean).length;
  // the Story fixes picks (storyfixes.py): one change per fix turned on
  const sfCount = c => Object.values(c?.storyFixes || {}).filter(Boolean).length;
  // Completion picks as changes: one per part, the cheats up to two (unlocking them, using them before the ending), and
  // each missed event re-offered
  const compCount = (c, file) => partCount(c) + meCount(c) + sfCount(c) + (c?.awards ? 1 : 0) + cheatPick(c?.cheats, S.comp[file]?.cheats).filter(Boolean).length;
  // what the checklist preview works with: the cheats, the missed events and the story fixes change no 100% line, so they're left out of it
  const checklistPicks = c => Object.fromEntries(Object.entries(c || {}).filter(([k]) => k !== 'cheats' && k !== 'missedEvents' && k !== 'storyFixes' && k !== 'awards'));
  // World edits: each key is one change, except a character's object ({meter, skills, profile, vest}), where each counts,
  // and the levels and capacities ({lucia: {muscle, cardio, focus}, jason: {...}}), where each value counts
  const worldCount = w => Object.entries(w || {}).reduce((n, [k, v]) => n + (k === 'lucia' || k === 'jason' ? Object.keys(v || {}).length
    : k === 'levels' || k === 'growth' ? Object.values(v || {}).reduce((m, c) => m + Object.keys(c || {}).length, 0) : 1), 0);
  // guns to add or copy: {lucia?: [ids], jason?: [ids], experimental?: {lucia?: [...], jason?: [...]}, copy?: {lucia?: [...], jason?: [...]}}
  const gunPicksOf = (g, who) => [...(Array.isArray(g?.[who]) ? g[who] : []),
    ...(Array.isArray(g?.experimental?.[who]) ? g.experimental[who] : []),
    ...(Array.isArray(g?.copy?.[who]) ? g.copy[who] : [])];
  // the armory switches (finishes, extra parts, discovery) are not picks of guns: variants/mods = {lucia: 'all', jason: 'all'}, discover and named = true
  const ARMORY = ['variants', 'mods', 'discover', 'named'];
  const armoryOn = (g, k) => k === 'variants' || k === 'mods' ? Object.keys(g?.[k] || {}).length > 0 : g?.[k] === true;
  const armoryCount = g => ARMORY.filter(k => k !== 'named' && armoryOn(g, k)).length;
  const gunCount = g => ['lucia', 'jason'].reduce((n, w) => n + gunPicksOf(g, w).length, 0) + armoryCount(g);
  const editCount = (d, file) => Object.keys(d.money).length + Object.keys(d.ammo).length + Object.keys(d.stats).length + worldCount(d.world)
                         + Object.keys(d.raw || {}).length + compCount(d.completion, file) + gunCount(d.guns) + wdCount(d.items) + rmCount(d.removeItems) + (d.fixVariants ? 1 : 0) + gaCount(d.garage)
                         + shCount(d.storyHair) + fiCount(d.fixInventory)
                         + consCount(d.consumables) + consCount(d.missingAmmo) + ofCount(d.outfits) + eqCount(d.equip) + oeCount(d.outfitEditor);
  const stable = v => v && typeof v === 'object' && !Array.isArray(v) ? `{${Object.keys(v).sort().map(k => JSON.stringify(k) + ':' + stable(v[k])).join(',')}}` : JSON.stringify(v);
  const worldKey = w => stable(w || {});
  const mapListKey = m => Object.fromEntries(Object.entries(m || {}).filter(([, v]) => Array.isArray(v) && v.length).map(([k, v]) => [k, [...v].sort()]));
  const gunsKey = g => {
    const out = {};
    for (const w of ['lucia', 'jason']) if (Array.isArray(g?.[w]) && g[w].length) out[w] = [...g[w]].sort();
    for (const k of ['experimental', 'copy']) { const sub = mapListKey(g?.[k]); if (Object.keys(sub).length) out[k] = sub; }
    for (const k of ARMORY) if (armoryOn(g, k)) out[k] = g[k];
    return stable(out);
  };
  const itemsKey = it => (it?.add || []).map(p => wdKey(p.owner, p.item, p.gun)).sort().join(',');
  // the shop cosmetics staged for removal ({remove: [{owner, item}]}): part of what a save's edits are, so staging them
  // alone makes the save dirty and shows Save edits (they were left out here, and the bar said "Edits saved" instead)
  const rmKey = r => (r?.remove || []).map(p => `${p.owner}:${p.item}`).sort().join(',');
  const norm = e => JSON.stringify(['money', 'ammo', 'stats'].map(k => (e?.[k] || []).map(c => [c.inv, c.idx, c.group, c.row, c.newValue]).sort())) + worldKey(e?.world)
    + JSON.stringify((e?.raw || []).map(c => [rawKey(c.section, c.path), c.newValue]).sort()) + worldKey(e?.completion) + gunsKey(e?.guns) + '|' + itemsKey(e?.items) + '|' + rmKey(e?.removeItems) + '|' + gaSig(e?.garage)
    + '|' + stable(shEdit(e?.storyHair))
    + '|' + gunsKey(e?.consumables) + '|' + gunsKey(e?.missingAmmo) + '|' + ofKey(e?.outfits) + '|' + stable(eqEdit(e?.equip)) + '|' + stable(oeEdit(e?.outfitEditor)) + '|' + (e?.fixVariants === true ? 'v' : '') + '|' + [...(e?.fixInventory?.characters || [])].sort().join(',');          // consumables' and missing ammo's picks have the guns' shape {who: [ids]}; outfits add {who: {add, clear}}
  const dirty = s => norm(draftList(draftOf(s.file))) !== norm(s.applied);

  // a numeric input cell. kind: money|ammo|stat; init = value shown in the field
  function cell(o) {
    const {kind, key, label, value, display, unit, type, step, max, attrs = '', wide, narrow, money, extra = ''} = o;
    const wasText = ['money', 'count'].includes(unit) && Number.isInteger(value) ? nf.format(value) : display;
    const dr = draftOf(S.slot)[kind === 'stat' ? 'stats' : kind][key];
    const shown = dr ? toDisplay(dr.newValue, unit) : display;
    const changed = dr && true;
    if (type === 'bool') {
      const on = dr ? !!dr.newValue : !!value;
      return `<div class="cell ${changed ? 'changed' : ''}"><span class="lbl">${esc(label)}</span>
        <label class="toggle"><input type="checkbox" data-edit="${kind}" data-key="${esc(key)}" data-unit="flag" data-type="bool" data-orig="${value ? 1 : 0}" ${attrs} ${on ? 'checked' : ''}><span class="track" aria-hidden="true"></span> ${on ? 'Yes' : 'No'}</label>
        <span class="was">${changed ? 'was ' + (value ? 'yes' : 'no') : ''}</span></div>`;
    }
    const id = 'f' + Math.random().toString(36).slice(2, 9);
    return `<div class="cell ${wide ? 'wide' : ''} ${narrow ? 'narrow' : ''} ${money ? 'money' : ''} ${changed ? 'changed' : ''}"><label for="${id}">${esc(label)}</label>
      <span class="with-unit"><input id="${id}" type="number" min="${o.min ?? 0}" ${max != null ? `max="${max}"` : ''} step="${step || 1}" value="${esc(shown)}"
        data-edit="${kind}" data-key="${esc(key)}" data-unit="${unit}" data-type="${type}" data-init="${esc(display)}" data-was="${esc(wasText)}" data-orig="${esc(JSON.stringify(value))}" ${attrs}>
        ${extra}</span>
      <span class="was">${changed ? 'was ' + esc(wasText) : ''}</span></div>`;
  }

  function toDisplay(raw, unit) {
    if (unit === 'ms') return (raw / 3600000).toFixed(2);
    if (unit === 'distance') return (raw / 1000).toFixed(2);
    if (unit === 'percent') return Number(raw).toFixed(2);
    if (unit === 'raw-float') return String(Number(raw));
    return String(raw);
  }

  function fromDisplay(str, unit, type) {
    const v = Number(str);
    if (str === '' || !Number.isFinite(v)) return null;
    if (unit === 'ms') return Math.round(v * 3600000);
    if (unit === 'distance') return v * 1000;
    if (type === 'float') return v;
    return Number.isInteger(v) ? v : null;
  }

  // ---- money
  // The bank goes up to what its own money boxes hold (max), which shops spend from. Past them it can take extra $85,000
  // stacks (maxStacks), but only when the user ticks the experimental option: a player couldn't spend them (issue #8),
  // and with thousands of them the game nearly froze whenever it paid (issue #21), so at most stackCap count.
  // BuckMe's tier, from the highest of the bank's own boxes the save has (money.scan's tier); the game calls the top one,
  // money.py's 'black', Premium (BuckMe's card on a PS5)
  const TIER = {standard: 'BuckMe tier: Standard', silver: 'BuckMe tier: Silver', gold: 'BuckMe tier: Gold', black: 'BuckMe tier: Premium'};
  function panelMoney(s) {
    const items = (s.items || []).filter(x => x.kind !== 'other');
    const name = x => ({bank: 'Bank account', pending: 'BuckMe pending', savings: 'Family Savings', stash: 'Bed stash', cash: 'Cash, ' + (x.inv === 0 ? 'Lucia' : 'Jason')})[x.kind];
    // a bank already past its own boxes (versions 1.26 to 1.30 put the rest in extra stacks); stuck money has its own fix
    const over = x => x.kind === 'bank' && !(x.stuck > 0) && x.value > x.max;
    // Family Savings boxes an older version put under the bank raise BuckMe's limit even when empty (issue #19)
    const extra = x => x.kind === 'bank' && x.foreignBoxes > 0;
    const fixNote = x => !extra(x) ? '' : x.stuck > 0 ? ' It also takes those boxes out of the bank, so BuckMe’s limit is the game’s own again.'
      : ` BuckMe shows a limit $${nf.format(x.extraLimit)} higher than the game gives you, because an older version of Save Garage put Family Savings boxes under the bank. Fixing it takes those boxes out of the bank, so the limit is the game’s own again.`;
    const help = x => ({bank: x.stuck > 0
                          ? `BuckMe shows $${nf.format(x.value)}, but $${nf.format(x.stuck)} of it sits in Family Savings boxes that an older version of Save Garage put under the bank, and the game can’t spend it. Moving it puts as much as fits, up to $${nf.format(x.max)}, in the bank’s own money boxes.`
                          : over(x)
                          ? `$${nf.format(x.value - x.max)} of the $${nf.format(x.value)} in the bank sits in extra stacks the game may not let you spend. Setting the bank to $${nf.format(x.max)} or less keeps everything spendable.`
                            + ((x.stacks || 0) + (x.extraRows || 0) > (x.stackCap ?? 100) ? ' This many stacks can make the game nearly freeze when it pays.' : '')
                          : x.empty
                          ? `Your bank account is empty ($0). Adding money to an empty account creates new money entries in the save and hasn’t been tested on a PS5 yet. Up to $${nf.format(x.max)}: what the bank’s own money boxes hold at this point in the story.`
                          : `Up to $${nf.format(x.max)}: what the bank’s own money boxes hold at this point in the story. Shops can spend all of it. The limit grows as the story goes on.`,
                        savings: `Up to $${nf.format(x.max)}.`,
                        pending: `Queued BuckMe deposits (up to $${nf.format(x.max)}), stored in one inventory slot and split into $${nf.format(x.chunkSize || 0)} ledger chunks so each clears automatically as checking space opens up. Not tested on a PS5 yet.`,
                        stash: `Cash hidden in your safehouse stash, up to $${nf.format(x.max)} across ${nf.format(x.boxes || 10)} stash spots. Not tested on a PS5 yet.`,
                        cash: `Up to $${nf.format(x.max)}, the size of the wallet.`})[x.kind];
    const stacksOpt = (x, key, on) => `<div class="stacks-opt">
        <div class="row"><label class="toggle small"><input type="checkbox" role="switch" data-stacks="${key}" data-max="${x.max}" data-max-stacks="${x.maxStacks}" ${on ? 'checked' : ''}><span class="track" aria-hidden="true"></span> Allow more than $${nf.format(x.max)} (experimental)</label>${riskTag('stacks')}</div>
        <span class="help">Up to $${nf.format(x.maxStacks)}. Amounts above $${nf.format(x.max)} go into extra stacks the game may not let you spend: a player couldn’t make a phone payment with them. Save Garage adds at most ${nf.format(x.stackCap ?? 100)} stacks: with thousands of them, the game nearly froze whenever it paid. Use it only if you’re fine with that.</span></div>`;
    const d = draftOf(s.file), shown = x => { const dr = x && d.money[`${x.inv}:${x.idx}`]; return dr ? dr.newValue : x?.value; };
    const bank = items.find(x => x.kind === 'bank'), sav = items.find(x => x.kind === 'savings');
    const who = x => x.kind !== 'cash' ? '' : `<img class="av" src="art/${x.inv === 0 ? 'lucia' : 'jason'}-avatar-256.webp" alt="" width="256" height="256" decoding="async">`;
    const rows = items.map(x => {
        const key = `${x.inv}:${x.idx}`, exp = x.kind === 'bank' && x.maxStacks > x.max, on = exp && stacksOn(s.file, key), lim = on ? x.maxStacks : x.max;
        return `
        <div class="field${x.kind === 'cash' ? ' cashfield' : ''}" style="--tube: var(--sg-tube-${x.inv === 0 ? 'lucia' : 'jason'})"><div class="name">${who(x)}${esc(name(x))}${x.kind === 'bank' && TIER[x.tier] ? `<span class="tier">${TIER[x.tier]}</span>` : ''}${x.experimental ? ` ${riskTag('experimental')}` : ''}<span class="help${over(x) || extra(x) ? ' warn' : ''}">${esc(help(x) + fixNote(x))}</span></div>
          <div class="inputs">${cell({kind: 'money', key, label: 'Amount in dollars', value: x.value, display: String(x.value), unit: 'money', type: 'int', max: lim, wide: true, money: true,
            attrs: `data-inv="${x.inv}" data-idx="${x.idx}" data-label="${esc(name(x))}"`, extra: `<button class="btn small quiet" data-act="fill" data-to="${lim}">Max</button>`
              + (x.stuck > 0 ? ` <button class="btn small primary" data-act="unstick" data-inv="${x.inv}" data-idx="${x.idx}" data-value="${x.value}" data-to="${Math.min(x.value, x.max)}">Make it spendable</button>` : '')
              + (over(x) ? ` <button class="btn small primary" data-act="unstack" data-to="${x.max}">Make it spendable</button>` : '')
              + (extra(x) && !(x.stuck > 0) ? (repairOn(s.file, key) ? ` <span class="note">Will be fixed. Save edits to apply it.</span> <button class="btn small" data-act="repair-undo" data-key="${key}">Undo</button>`
                : ` ${riskTag('untested')} <button class="btn small primary" data-act="repair" data-inv="${x.inv}" data-idx="${x.idx}" data-value="${x.value}" data-stacks="${x.value > x.max ? 1 : 0}">Fix the BuckMe limit</button>`) : '')})}
          ${exp ? stacksOpt(x, key, on) : ''}</div></div>`;
      }).join('');
    return `
      <div class="group"><div class="section-head"><h2>Money</h2>${riskTag('tested')}
        <p>Wallet cash and Family Savings balances of 0 aren’t stored in the save, so they don’t show here. Get a little money in the game, save, and download again to edit them. An empty bank account or bed stash can be filled below (experimental).</p></div>
      ${!items.length ? empty('This save has no money balances to edit.', 'cash')
        : bank || sav ? `<div class="money-top"><div class="bank-stack" aria-hidden="true">${bankFace(bank, sav, shown)}</div><div class="fields">${rows}</div></div>`
        : `<div class="fields">${rows}</div>`}</div>`;
  }

  // ticking the bank's extra stacks raises its field and Max to maxStacks, and its change asks for stacks; unticking
  // brings an amount typed above the boxes back down to them
  function onStacks(el) {
    const s = slotOf(S.slot);
    if (!s) return;
    const d = draftOf(s.file), key = el.dataset.stacks, field = el.closest('.field');
    d.stacksOn ??= {};
    if (el.checked) d.stacksOn[key] = true; else delete d.stacksOn[key];
    const input = field?.querySelector('input[data-edit="money"]'), fill = field?.querySelector('[data-act="fill"]');
    const lim = el.checked ? el.dataset.maxStacks : el.dataset.max;
    if (fill) fill.dataset.to = lim;
    if (!input) return;
    input.max = lim;
    const v = fromDisplay(input.value, 'money', 'int');
    if (!el.checked && input.value.trim() !== input.dataset.init && v != null && v > +el.dataset.max) input.value = el.dataset.max;
    onEdit(input);
  }

  // ---- ammo
  function panelAmmo(s, d) {
    const by = inv => d.ammo.filter(a => a.inv === inv);
    const block = (inv, who) => {
      const rows = by(inv);
      if (!rows.length) return '';
      const carried = (d.weapons || []).filter(w => w.inv === inv), unnamed = carried.filter(w => !w.label).length;
      const guns = carried.filter(w => w.label).map(w => gunTile(w)).join('')
        + (unnamed ? `<li class="kind more">${unnamed} more not identified yet</li>` : '');
      return `<div class="group"><div class="section-head"><h3>${person(inv ? 'jason' : 'lucia', who)}</h3><div class="head-actions"><button class="btn small" data-act="fillall" data-scope="ammo-${inv}">Refill all</button></div></div>
        ${guns ? `<p class="note">Weapons carried</p><ul class="weapons">${guns}</ul>` : ''}
        <div class="fields">${rows.map(a => {
          const help = a.full ? `A full load is ${nf.format(a.full)}.` : `Can go up to ${nf.format(a.max)}. The game’s full load for this isn’t known yet.`;
          return `<div class="field"><div class="name">${esc(a.label)}<span class="help">${help}</span></div>
            <div class="inputs" data-scope="ammo-${inv}">${cell({kind: 'ammo', key: `${a.inv}:${a.idx}`, label: a.type.startsWith('thrown') ? 'How many' : 'Rounds', value: a.value, display: String(a.value), unit: 'count', type: 'int', min: 1, max: a.max,
              attrs: `data-inv="${a.inv}" data-idx="${a.idx}" data-label="${esc(a.label + ', ' + who)}" data-full="${a.full || ''}" data-max="${a.max}"`,
              extra: a.full ? `<button class="btn small quiet" data-act="fill" data-to="${a.full}">Full</button>` : `<button class="btn small quiet" data-act="fill" data-to="${a.max}">Max</button>`})}</div></div>`;
        }).join('')}</div></div>`;
    };
    return `<div class="section-head"><h2>Ammo</h2>${riskTag('tested')}
        <p>Carried ammo is listed below. Tested on a PS5: the game keeps up to a full load and cuts larger amounts back to it. Missing ordinary ammo types can also be added below (experimental).</p></div>
      ${d.ammo.length ? block(0, 'Lucia') + block(1, 'Jason') : empty('Neither character is carrying ammo in this save.', 'ammo')}
      ${missingAmmoSection(s, d)}
      ${gunsSection(s, d)}`;
  }

  // Consumables on their own tab (issue #84, asked for by Cy9oz): the pocket boosters Lucia and Jason carry. The section
  // carries its own heading and help, so the tab is just that section.
  function panelConsumables(s, d) {
    return consumablesSection(s, d);
  }

  // ---- missing ordinary ammo (ammo.py, experimental): add standard ammo types a character doesn't carry yet, at a full load
  const missingAmmoRows = (file, who) => {
    const c = S.detail[file]?.missingAmmo?.characters?.find(x => x.key === who);
    if (!c || c.problem) return 0;
    const ids = new Set(draftOf(file).missingAmmo?.[who] || []);
    return c.missing.filter(x => ids.has(x.id)).length;
  };
  function missingAmmoSection(s, d) {
    const M = d.missingAmmo, picks = draftOf(s.file).missingAmmo || {};
    const open = (M?.characters || []).filter(c => !c.problem).flatMap(c => c.missing.map(x => [c.key, x.id]));
    const left = open.filter(([who, id]) => !(picks[who] || []).includes(id)).length;
    const head = `<div class="group consumables" id="missing-ammo"><div class="section-head"><h2>Missing ammo</h2>${riskTag('experimental')}
        <p>Adds ordinary ammo types a character isn’t carrying yet, at a full load. Each type takes one inventory slot, up to ${nf.format(M?.itemMax ?? 5328)} in all. Grenades, sticky bombs and special launchers aren’t listed here.</p></div>`;
    if (!M) return head + '<div class="callout">This part of the save can’t be read yet.</div></div>';
    const acts = `<div class="row cons-acts"><button class="btn small" data-act="mammo-all" ${left ? '' : 'disabled'}>Add all missing</button>
        <button class="btn small quiet" data-act="mammo-none" ${consCount(picks) ? '' : 'disabled'}>Clear</button></div>`;
    const rows = M.characters.map(c => {
      const who = `<span id="mammo-who-${c.key}">${person(c.key, c.name)}</span>`;
      if (c.problem) return `<div class="field consfield"><div class="name">${who}<span class="help">${esc(ERR['save_' + c.problem] || ERR.save_layout_changed)}</span></div><div class="inputs"></div></div>`;
      if (!c.missing.length) return `<div class="field consfield"><div class="name">${who}<span class="help">Carries every standard ammo type already.</span></div><div class="inputs"></div></div>`;
      const mine = new Set(picks[c.key] || []), room = (c.itemsFree ?? 0) - missingAmmoRows(s.file, c.key) - consRows(s.file, c.key);
      const cards = c.missing.map(x => {
        const on = mine.has(x.id), id = `mammo-${c.key}-${x.id}`;
        const btn = (act, text, cls, off) => `<button class="btn small${cls}" id="${id}-b" data-act="${act}" data-who="${c.key}" data-id="${x.id}" aria-labelledby="${id}-b ${id}-n mammo-who-${c.key}" ${off ? 'disabled' : ''}>${text}</button>`;
        const ctl = on ? btn('mammo-undo', 'Undo', ' quiet') : btn('mammo-add', 'Add', '', room < 1);
        return `<li class="${on ? 'on' : ''}"><span class="nm" id="${id}-n">${esc(x.label)}</span>
          <span class="n">${nf.format(on ? x.full : 0)} of ${nf.format(x.full)}</span><span class="was">${on ? 'was 0' : ''}</span>${ctl}</li>`;
      }).join('');
      return `<div class="field consfield"><div class="name">${who}<span class="help">${c.missing.length === 1 ? '1 standard ammo type not carried yet.' : `${nf.format(c.missing.length)} standard ammo types not carried yet.`}</span></div><div class="inputs"><ul class="cons" aria-labelledby="mammo-who-${c.key}">${cards}</ul></div></div>`;
    }).join('');
    return head + acts + `<div class="fields">${rows}</div></div>`;
  }
  function onMissingAmmo(a, b) {
    const s = slotOf(S.slot), d = draftOf(s.file), M = S.detail[s.file]?.missingAmmo;
    d.missingAmmo ||= {};
    if (a === 'mammo-all') {
      for (const c of M?.characters || []) {
        if (c.problem) continue;
        let room = Math.max(0, (c.itemsFree ?? 0) - consRows(s.file, c.key));
        const ids = c.missing.filter(() => room-- > 0).map(x => x.id);
        if (ids.length) d.missingAmmo[c.key] = ids; else delete d.missingAmmo[c.key];
      }
    } else if (a === 'mammo-none') d.missingAmmo = {};
    else {
      const who = b.dataset.who, cur = new Set(d.missingAmmo[who] || []);
      if (a === 'mammo-add') cur.add(b.dataset.id); else cur.delete(b.dataset.id);
      if (cur.size) d.missingAmmo[who] = [...cur]; else delete d.missingAmmo[who];
    }
    S.mainKey = ''; renderMain(); renderPending(); renderCounts();
    const next = a === 'mammo-add' || a === 'mammo-undo' ? $(`#mammo-${b.dataset.who}-${b.dataset.id}-b`)
      : $(`[data-act="${a === 'mammo-all' ? 'mammo-none' : 'mammo-all'}"]:not(:disabled)`) || $(`[data-act="${a}"]`);
    next?.focus({preventScroll: true});
  }

  // ---- consumables (issue #44): Adrenaline, Zombix, Cigarettes and the Macizo Cigar, each to the most a character carries
  // (consumables.py). Picks are {lucia: [ids], jason: [ids]}, each id one change; the names are the game's, never translated
  const consCount = c => Object.values(c || {}).reduce((n, v) => n + (Array.isArray(v) ? v.length : 0), 0);
  const consOpen = x => x.state === 'add' || x.state === 'raise';           // what Max still changes: a row to add, or one to raise
  // a character's picks that add a row, and whether one more may: each takes an inventory slot, up to the free ones
  const consAdds = (c, ids) => c.consumables.filter(x => x.state === 'add' && ids.has(x.id)).length;
  // the rows a character's picks add (once the Ammo tab has read the save), for the size and slot figures of the
  // Wardrobe and Garage sections: about 60 bytes each in game-written saves; a row raised in place adds none
  const CONS_ROW_BYTES = 60;
  const consRows = (file, who) => {
    const c = S.detail[file]?.consumables?.characters?.find(x => x.key === who);
    return c && !c.problem ? consAdds(c, new Set(draftOf(file).consumables?.[who] || [])) : 0;
  };
  function consumablesSection(s, d) {
    const C = d.consumables, picks = draftOf(s.file).consumables || {};
    const open = (C?.characters || []).filter(c => !c.problem).flatMap(c => c.consumables.filter(consOpen).map(x => [c.key, x.id]));
    const left = open.filter(([who, id]) => !(picks[who] || []).includes(id)).length;
    const head = `<div class="group consumables" id="consumables"><div class="section-head"><h2>Consumables</h2>${riskTag('caution')}
        <p>Fills Lucia’s and Jason’s consumables to the most a character can carry. The save keeps no limit for them, so the most is the highest amount the game has been seen to save, on three different consoles.</p>
        <p>If a character has none of one, it is added, which takes one inventory slot. The Driip Vape, the Joint and the two Manifesticks are included alongside Adrenaline, Zombix, Cigarettes and the Macizo Cigar. The Coke Baggie isn’t offered yet (its item isn’t in the names). Tested on a PS5 for Lucia’s Adrenaline and Zombix; the rest take the same route but haven’t been checked yet.</p></div>`;
    if (!C) return head + '<div class="callout">This part of the save can’t be read yet.</div></div>';
    const acts = `<div class="row cons-acts"><button class="btn small" data-act="cons-all" ${left ? '' : 'disabled'}>Max all consumables</button>
        <button class="btn small quiet" data-act="cons-none" ${consCount(picks) ? '' : 'disabled'}>Clear</button></div>`;
    const rows = C.characters.map(c => {
      const who = `<span id="cons-who-${c.key}">${person(c.key, c.name)}</span>`;
      if (c.problem) return `<div class="field consfield"><div class="name">${who}<span class="help">${esc(ERR['save_' + c.problem] || ERR.save_layout_changed)}</span></div><div class="inputs"></div></div>`;
      const mine = new Set(picks[c.key] || []), room = (c.itemsFree ?? 0) - consAdds(c, mine) - missingAmmoRows(s.file, c.key);
      const cards = c.consumables.map(x => {
        const on = mine.has(x.id), id = `cons-${c.key}-${x.id}`;
        const btn = (act, text, cls, off) => `<button class="btn small${cls}" id="${id}-b" data-act="${act}" data-who="${c.key}" data-id="${x.id}" aria-labelledby="${id}-b ${id}-n cons-who-${c.key}" ${off ? 'disabled' : ''}>${text}</button>`;
        const ctl = on ? btn('cons-undo', 'Undo', ' quiet') : consOpen(x) ? btn('cons-max', 'Max', '', x.state === 'add' && room < 1) : '<span class="cons-done">Maxed out</span>';
        return `<li class="${on ? 'on' : ''}"><span class="nm" id="${id}-n" data-no-i18n>${esc(x.label)}</span>
          <span class="n">${nf.format(on ? x.max : x.value)} of ${nf.format(x.max)}</span><span class="was">${on ? `was ${nf.format(x.value)}` : ''}</span>${ctl}</li>`;
      }).join('');
      const help = c.consumables.some(consOpen) ? '' : '<span class="help">Carries the most of each already.</span>';
      return `<div class="field consfield"><div class="name">${who}${help}</div><div class="inputs"><ul class="cons" aria-labelledby="cons-who-${c.key}">${cards}</ul></div></div>`;
    }).join('');
    return head + acts + `<div class="fields">${rows}</div></div>`;
  }
  // Max on one consumable, its Undo, Max all consumables (every one both characters can take, adds as far as the free
  // inventory slots go) and Clear
  function onCons(a, b) {
    const s = slotOf(S.slot), d = draftOf(s.file), C = S.detail[s.file]?.consumables;
    d.consumables ||= {};
    if (a === 'cons-all') {
      for (const c of C?.characters || []) {
        if (c.problem) continue;
        let room = Math.max(0, (c.itemsFree ?? 0) - missingAmmoRows(s.file, c.key));
        const ids = c.consumables.filter(x => x.state === 'raise' || (x.state === 'add' && room-- > 0)).map(x => x.id);
        if (ids.length) d.consumables[c.key] = ids; else delete d.consumables[c.key];
      }
    } else if (a === 'cons-none') d.consumables = {};
    else {
      const who = b.dataset.who, cur = new Set(d.consumables[who] || []);
      if (a === 'cons-max') cur.add(b.dataset.id); else cur.delete(b.dataset.id);
      if (cur.size) d.consumables[who] = [...cur]; else delete d.consumables[who];
    }
    S.mainKey = ''; renderMain(); renderPending(); renderCounts();
    // the keyboard stays where it was: on the consumable's button (Undo after Max, Max after Undo), or on the other action
    const next = a === 'cons-max' || a === 'cons-undo' ? $(`#cons-${b.dataset.who}-${b.dataset.id}-b`)
      : $(`[data-act="${a === 'cons-all' ? 'cons-none' : 'cons-all'}"]:not(:disabled)`) || $(`[data-act="${a}"]`);
    next?.focus({preventScroll: true});
  }

  // ---- guns: add the guns a character doesn't have yet (guns.py), copy a gun between characters, and experimental recipes
  // a gun as a tile: its picture (or class icon), its name and its kind; the names are the game's, never translated
  const gunTile = g => {
    const w = weaponArt(g.name, g.label);
    const pic = w
      ? `<button type="button" class="pic pic-btn" data-act="art-preview" data-kind="weapon" data-src="art/weapons/${esc(w[1])}" data-title="${esc(g.label)}" data-sub="${esc(g.kind || '')}" aria-label="${esc(T(`Preview ${g.label}`))}">${weaponPic(g.name, g.label)}</button>`
      : `<span class="pic is-fallback">${weaponPic(g.name, g.label)}</span>`;
    return `<li>${pic}<span class="nm">${esc(g.label)}</span>${g.kind ? `<span class="kind">${esc(g.kind)}</span>` : ''}</li>`;
  };
  const gunItem = (who, g, on, mode = 'verified') => {
    const w = weaponArt(g.name, g.label);
    const zoom = w ? `<button type="button" class="pic-zoom" data-act="art-preview" data-kind="weapon" data-src="art/weapons/${esc(w[1])}" data-title="${esc(g.label)}" data-sub="${esc(g.kind || '')}" title="Preview" aria-label="${esc(T(`Preview ${g.label}`))}">${ic('zoom')}</button>` : '';
    return `<li class="${on ? 'on' : ''}">${zoom}<label><input type="checkbox" data-gun="${who}" data-gun-mode="${mode}" data-id="${esc(g.id)}" ${on ? 'checked' : ''}>
    <span class="pic${w ? '' : ' is-fallback'}">${weaponPic(g.name, g.label)}</span><span class="nm">${esc(g.label)}</span><span class="kind">${esc([g.kind, g.ammo ? `×${nf.format(g.ammo)}` : '', mode === 'copy' && g.parts ? `${nf.format(g.parts)} ${g.parts === 1 ? 'part' : 'parts'}` : ''].filter(Boolean).join(' '))}</span></label></li>`;
  };
  // Lucia or Jason in a heading: their round avatar, then the name
  const person = (key, name) => `<span class="who" style="--tube: var(--sg-tube-${key})"><img src="art/${key}-avatar-256.webp" alt="" width="256" height="256" decoding="async">${esc(name)}</span>`;
  const gunModeList = (picks, mode, who) => mode === 'verified' ? (picks?.[who] || []) : (picks?.[mode]?.[who] || []);
  const gunTotalSlots = (c, picks) => {
    const v = new Set(gunModeList(picks, 'verified', c.key)), ex = new Set(gunModeList(picks, 'experimental', c.key)), cp = new Set(gunModeList(picks, 'copy', c.key));
    return (c.offered || []).filter(g => v.has(g.id)).reduce((a, g) => a + g.rows, 0)
      + (c.experimental || []).filter(g => ex.has(g.id)).reduce((a, g) => a + g.rows, 0)
      + (c.copyable || []).filter(g => cp.has(g.id)).reduce((a, g) => a + g.rows, 0);
  };
  const gunSum = (c, picks, mode = 'verified') => {
    const picked = new Set(gunModeList(picks, mode, c.key));
    const list = mode === 'verified' ? (c.offered || []) : mode === 'experimental' ? (c.experimental || []) : (c.copyable || []);
    const slots = list.filter(g => picked.has(g.id)).reduce((a, g) => a + g.rows, 0);
    const total = gunTotalSlots(c, picks);
    return picked.size ? `${picked.size} picked, using ${nf.format(slots)} of the ${nf.format(c.itemsFree)} free inventory slots${total > slots ? ` (${nf.format(total)} in all)` : ''}.` : 'None picked yet.';
  };
  function gunsSection(s, d) {
    const G = d.guns, picks = draftOf(s.file).guns || {};
    const known = (G?.characters || []).flatMap(c => [...c.offered, ...c.owned, ...(c.experimental || []), ...(c.experimentalOwned || [])]);
    const amount = kind => known.find(g => g.name === `weaponspec_thrown_${kind}_default`)?.ammo;
    const amounts = [amount('grenade'), amount('bomb')].filter(x => x != null);
    const head = `<div class="group guns"><div class="section-head"><h2>Guns</h2>${riskTag('tested')}
        <p>Adds guns a character doesn’t have yet, each with the kit and default parts the game gives a gun you buy. Tested on a PS5: they show up in the loadout, as guns you buy do. Only guns whose parts Save Garage has seen the game write are offered, and nothing a character already has is changed. Each gun takes a few inventory slots, up to ${nf.format(G?.itemMax ?? 5328)} in all.</p>
        <p>Guns come without ammo: buy some in the game, or pick some up, and refill it here next time.${amounts.length === 2 ? ` Grenades and sticky bombs come with ${nf.format(amounts[0])} and ${nf.format(amounts[1])}, as many as the game gave when they were bought.` : ''} A gun the compendium doesn’t list yet is added to it too, as the game does, which can raise STANDARD ISSUE WEAPONS and the 100% figure.</p></div>`;
    if (!G) return head + '<div class="callout">This part of the save can’t be read yet.</div></div>';
    const rows = G.characters.map(c => {
      const picked = new Set(gunModeList(picks, 'verified', c.key));
      let help, ctl = '';
      if (c.problem) help = esc(ERR['save_' + c.problem] || ERR.save_layout_changed);
      else if (!c.offered.length) help = c.owned.length ? `Already has all ${nf.format(c.owned.length)} guns Save Garage can add.` : 'No guns can be added to this character.';
      else {
        help = `${c.offered.length === 1 ? '1 gun can be added.' : `${nf.format(c.offered.length)} guns can be added.`} <span data-gun-sum="verified:${c.key}">${gunSum(c, picks, 'verified')}</span>`;
        ctl = `<ul class="weapons guns">${c.offered.map(g => gunItem(c.key, g, picked.has(g.id), 'verified')).join('')}</ul>
          <div class="row"><button class="btn small" data-act="guns-all" data-gun-mode="verified" data-who="${c.key}" ${picked.size === c.offered.length ? 'disabled' : ''}>Pick all</button>
            <button class="btn small quiet" data-act="guns-none" data-gun-mode="verified" data-who="${c.key}" ${picked.size ? '' : 'disabled'}>Clear</button></div>`;
      }
      if (c.left?.length) help += ` ${c.left.length === 1 ? '1 is' : `${nf.format(c.left.length)} are`} left alone: the character has its ammo without the weapon, which no save has shown.`;
      if (c.items > (G.itemLimit ?? 4095)) help += ` ${esc(`More than the ${nf.format(G.itemLimit ?? 4095)} slots most saves stay under. The game itself has saved ${nf.format(ITEM_SEEN)} for one character, and a ${nf.format(G.itemMax ?? 5328)}-slot save loaded on a PS5 in a contributor’s test.`)}`;   // a long Items array: over the usual size, not damaged
      return `<div class="field gunfield"><div class="name">${person(c.key, c.name)}<span class="help">${help}</span></div><div class="inputs">${ctl}</div></div>`;
    }).join('');
    // Copy guns between Lucia and Jason (experimental)
    const anyCopy = G.characters.some(c => (c.copyable || []).length);
    const copyRows = G.characters.map(c => {
      const otherName = c.key === 'lucia' ? 'Jason' : 'Lucia';
      if (c.problem) return '';
      const list = c.copyable || [];
      if (!list.length) return `<div class="field gunfield"><div class="name">${person(c.key, c.name)}<span class="help">Already carries every gun ${otherName} has that can be copied.</span></div><div class="inputs"></div></div>`;
      const picked = new Set(gunModeList(picks, 'copy', c.key));
      const help = `${list.length === 1 ? `1 gun can be copied from ${otherName}.` : `${nf.format(list.length)} guns can be copied from ${otherName}.`} <span data-gun-sum="copy:${c.key}">${gunSum(c, picks, 'copy')}</span>`;
      const ctl = `<ul class="weapons guns">${list.map(g => gunItem(c.key, g, picked.has(g.id), 'copy')).join('')}</ul>
        <div class="row"><button class="btn small" data-act="guns-all" data-gun-mode="copy" data-who="${c.key}" ${picked.size === list.length ? 'disabled' : ''}>Pick all</button>
          <button class="btn small quiet" data-act="guns-none" data-gun-mode="copy" data-who="${c.key}" ${picked.size ? '' : 'disabled'}>Clear</button></div>`;
      return `<div class="field gunfield"><div class="name">${person(c.key, c.name)}<span class="help">${help}</span></div><div class="inputs">${ctl}</div></div>`;
    }).join('');
    const copySection = `<div class="group guns-copy"><div class="section-head"><h3>Copy guns between Lucia and Jason</h3>${riskTag('experimental')}
        <p>Copies a gun the other character carries, along with its kit and parts, to the character who doesn’t have it yet. The first character keeps theirs.</p></div>
        ${anyCopy ? `<div class="fields">${copyRows}</div>` : '<p class="note">Lucia and Jason carry the same guns in this save.</p>'}</div>`;
    // Experimental recipes (game-written default parts not tested on a PS5 yet, plus cross-character verified recipes)
    const expRows = G.characters.map(c => {
      if (c.problem) return '';
      const list = c.experimental || [];
      const picked = new Set(gunModeList(picks, 'experimental', c.key));
      let help, ctl = '';
      if (!list.length) help = 'Already carries every additional gun offered here.';
      else {
        help = `${list.length === 1 ? '1 additional gun can be added.' : `${nf.format(list.length)} additional guns can be added.`} <span data-gun-sum="experimental:${c.key}">${gunSum(c, picks, 'experimental')}</span>`;
        ctl = `<ul class="weapons guns">${list.map(g => gunItem(c.key, g, picked.has(g.id), 'experimental')).join('')}</ul>
          <div class="row"><button class="btn small" data-act="guns-all" data-gun-mode="experimental" data-who="${c.key}" ${picked.size === list.length ? 'disabled' : ''}>Pick all</button>
            <button class="btn small quiet" data-act="guns-none" data-gun-mode="experimental" data-who="${c.key}" ${picked.size ? '' : 'disabled'}>Clear</button></div>`;
      }
      if (c.experimentalLeft?.length) help += ` ${c.experimentalLeft.length === 1 ? '1 is' : `${nf.format(c.experimentalLeft.length)} are`} left alone: the character has its ammo without the weapon.`;
      return `<div class="field gunfield"><div class="name">${person(c.key, c.name)}<span class="help">${help}</span></div><div class="inputs">${ctl}</div></div>`;
    }).join('');
    const expPicked = ['lucia', 'jason'].reduce((n, w) => n + gunModeList(picks, 'experimental', w).length, 0);
    const expSection = `<details class="plat-more guns-exp" data-keep="expGuns" ${S.keep.expGuns || expPicked ? 'open' : ''}><summary><span class="pm-text"><span>More guns</span>${riskTag('experimental')}</span></summary>
        <div class="plat-more-body"><p class="note">Additional guns whose default parts come from game-written saves, plus verified guns not yet checked on the other character. Not tested on a PS5 yet.</p>
        <div class="fields">${expRows}</div></div></details>`;
    const armory = armorySection(G, picks);
    const offered = new Set(known.map(g => g.id));       // a gun one character can't be given but the other can isn't listed
    const no = [...new Map(Object.values(G.notOffered || {}).flat().filter(g => !offered.has(g.id)).map(g => [g.id, g])).values()];
    const left = no.length ? `<p class="note">Can’t be added by recipe yet, because no game save shows their default parts:</p>
      <ul class="weapons">${no.map(g => gunTile(g)).join('')}</ul>` : '';
    return head + `<div class="fields">${rows}</div>${copySection}${expSection}${armory}${left}</div>`;
  }

  // ---- the armory: every finish and extra part on the guns a character has, and every weapon and finish discovered
  // (guns.py: variants, mods, discover, named; "Everything" also picks every gun above)
  function armorySection(G, picks) {
    const ch = (G?.characters || []).filter(c => !c.problem);
    if (!ch.length) return '';
    const sum = k => ch.reduce((n, c) => n + (c.finishes?.[k] || 0), 0);
    const on = k => armoryOn(picks, k);
    const sw = (k, label, help) => `<div class="row"><label class="toggle small"><input type="checkbox" role="switch" data-arm="${k}" ${on(k) ? 'checked' : ''}><span class="track" aria-hidden="true"></span> ${esc(label)}</label><span class="help">${esc(help)}</span></div>`;
    const disc = G.discover;
    const body = `<p class="note">${esc(`The guns in the lists above are added first. Then, for every gun a character has: ${nf.format(sum('variants'))} finishes and ${nf.format(sum('mods'))} extra parts can be added now (each is one inventory slot, so check the free slots shown above).`)}</p>
      ${sw('variants', 'Every finish on the guns they have', 'Adds each finish (camo or kit) the reference saves show for that gun.')}
      ${sw('mods', 'Every extra part on the guns they have', 'Adds the parts, owned but not fitted, that the reference saves show for that gun.')}
      ${sw('discover', 'Mark every weapon and finish as discovered', disc ? `${nf.format(disc.missing)} not yet in the compendium. Guns the compendium never lists are left out.` : 'Adds them to the weapons compendium.')}
      ${sw('named', 'Also the finishes only named in the game’s text', disc ? `${nf.format(sum('named'))} finishes no save has shown yet. Riskier: they have never been seen in a save.` : 'No save has shown them yet.')}
      <p class="note">${esc('Marking them as discovered only ticks the weapons and finishes off in the compendium, which the Completion tab counts. It doesn’t give them to anyone: to own the finishes, turn on Every finish on the guns they have.')}</p>
      <div class="row"><button class="btn small" data-act="guns-complete">Everything: every gun, finish and part</button>
        <button class="btn small quiet" data-act="guns-complete-clear">Clear these</button></div>`;
    return `<details class="plat-more guns-exp" data-keep="armory" ${S.keep.armory || armoryCount(picks) ? 'open' : ''}><summary><span class="pm-text"><span>Finishes, extra parts and discovery</span>${riskTag('experimental')}</span></summary>
        <div class="plat-more-body">${body}</div></details>`;
  }
  function setArmory(d, k, on) {
    if (k === 'variants' || k === 'mods') {
      if (on) d.guns[k] = {lucia: 'all', jason: 'all'}; else delete d.guns[k];
    } else if (on) d.guns[k] = true; else delete d.guns[k];
  }
  function onArmory(el) {
    const s = slotOf(S.slot);
    if (!s) return;
    setArmory(draftOf(s.file), el.dataset.arm, el.checked);
    S.mainKey = ''; renderMain(); renderPending(); renderCounts();
  }

  function setGunPick(d, mode, who, ids) {
    if (mode === 'verified') {
      if (ids.length) d.guns[who] = ids; else delete d.guns[who];
    } else {
      d.guns[mode] ||= {};
      if (ids.length) d.guns[mode][who] = ids; else delete d.guns[mode][who];
      if (!Object.keys(d.guns[mode]).length) delete d.guns[mode];
    }
  }
  function onGun(el) {
    const s = slotOf(S.slot);
    if (!s) return;
    const d = draftOf(s.file), who = el.dataset.gun, mode = el.dataset.gunMode || 'verified', id = el.dataset.id;
    const cur = new Set(gunModeList(d.guns, mode, who));
    if (el.checked) {
      cur.add(id);
      // Avoid picking the same gun in two modes for the same character
      for (const other of ['verified', 'experimental', 'copy']) {
        if (other === mode) continue;
        const o = gunModeList(d.guns, other, who);
        if (o.includes(id)) {
          setGunPick(d, other, who, o.filter(x => x !== id));
          const oel = $(`input[data-gun="${who}"][data-gun-mode="${other}"][data-id="${CSS.escape(id)}"]`);
          if (oel) { oel.checked = false; oel.closest('li')?.classList.remove('on'); }
        }
      }
    } else cur.delete(id);
    setGunPick(d, mode, who, [...cur]);
    el.closest('li')?.classList.toggle('on', el.checked);
    const c = S.detail[s.file]?.guns?.characters?.find(x => x.key === who);
    if (c) {
      for (const m of ['verified', 'experimental', 'copy']) {
        const sum = $(`[data-gun-sum="${m}:${who}"]`);
        if (sum) sum.textContent = gunSum(c, d.guns, m);
        const list = m === 'verified' ? (c.offered || []) : m === 'experimental' ? (c.experimental || []) : (c.copyable || []);
        const sz = gunModeList(d.guns, m, who).length;
        const all = $(`[data-act="guns-all"][data-gun-mode="${m}"][data-who="${who}"]`), none = $(`[data-act="guns-none"][data-gun-mode="${m}"][data-who="${who}"]`);
        if (all) all.disabled = sz === list.length;
        if (none) none.disabled = !sz;
      }
    }
    renderPending(); renderCounts();
  }

  // ---- Wardrobe and gear: add items from the item catalogue (engine/items.py) to Lucia's or Jason's inventory. The
  // catalogue (GET /api/items/catalog) is read once; what each character has (GET /api/items) per save. Lists show a page
  // of rows at a time, so a category of 1,000 items never puts 1,000 rows on the page. Item names are the game's.
  const WD_CATS = [['tops', 'Tops', 1], ['bottoms', 'Bottoms', 1], ['shoes', 'Shoes', 1], ['hats', 'Hats and masks', 1], ['glasses', 'Glasses', 1],
    ['jewellery', 'Jewellery and watches', 1], ['underwear', 'Underwear and swimwear', 1], ['bags', 'Bags and gloves', 1], ['other', 'Other clothing', 1],
    ['cosmetics', 'Makeup, nails and grillz'], ['piercings', 'Piercings'], ['hair', 'Hair'], ['tattoos', 'Tattoos'], ['phone', 'Phone cases and mods'],
    ['weapons', 'Weapons'], ['gear', 'Weapon parts']];
  const WD_CAT_ICON = {tops: 'shirt', bottoms: 'pants', shoes: 'shoe', hats: 'hat', glasses: 'glasses', jewellery: 'gem', underwear: 'tag',
    bags: 'bag', other: 'hanger', cosmetics: 'sparkles', piercings: 'gem', hair: 'scissors', tattoos: 'palette', phone: 'phone', weapons: 'gun', gear: 'wrench'};
  const WD_STYLE_GROUPS = [
    ['Clothing', ['tops', 'bottoms', 'shoes', 'hats', 'glasses', 'jewellery', 'underwear', 'bags', 'other']],
    ['Salon & body', ['cosmetics', 'piercings', 'hair', 'tattoos'], true],
    ['Phone cases and mods', ['phone']],
  ];
  const WD_STYLE_SET = new Set(WD_STYLE_GROUPS.flatMap(([, ids]) => ids));
  const wdActiveCat = () => S.wd.sub === 'weapons' ? (S.wd.gearCat === 'gear' ? 'gear' : 'weapons') : (WD_STYLE_SET.has(S.wd.cat) ? S.wd.cat : 'tops');
  function wdItemIcon(e) {
    if (!e) return 'shirt';
    if (e.k === 'weapon') return weaponIcon(e.n);
    if (e.k === 'weapon_kit') return e.b ? 'gun' : 'sparkles';
    if (e.k === 'camo' || e.k === 'finish') return 'palette';
    if (e.k === 'attachment') return 'wrench';
    return WD_CAT_ICON[e.cat] || 'shirt';
  }
  function wdGarmentIcon(id, cat, slotName) {
    const e = WDX?.byId?.get(id);
    if (e) return wdItemIcon(e);
    if (cat && WD_CAT_ICON[cat]) return WD_CAT_ICON[cat];
    const s = String(slotName || '').toLowerCase();
    if (/shoe|boot|foot/.test(s)) return 'shoe';
    if (/hat|head|mask|helmet/.test(s)) return 'hat';
    if (/glass|eye/.test(s)) return 'glasses';
    if (/lower|pant|leg|skirt|short/.test(s)) return 'pants';
    if (/bag|glove|hand/.test(s)) return 'bag';
    if (/watch|neck|ring|wrist|ear|jewel/.test(s)) return 'gem';
    if (/hair/.test(s)) return 'scissors';
    return 'shirt';
  }
  // Other parts of this section plug in here, each a category of its own after Weapon parts, shown for the character picked
  // above: {id, name, count: (s, who) => number, picked: (s, who) => number, main: (s, who) => html}. The Outfit editor
  // follows Saved outfits, which links to it. Their edits travel in
  // their own draft key and edit kind, like items do: the Saved outfits (outfits.py) in d.outfits, {lucia: [ids], jason: [ids]}
  const WD_MORE = [{id: 'outfits', name: 'Saved outfits', count: (s, who) => ofOpen(s.file, who).length,
                    picked: (s, who) => ofPicks(s.file, who).length, main: (s, who) => ofMain(s, who)},
                   {id: 'outfit-editor', name: 'Outfit editor', count: () => null, picked: (s, who) => Object.keys(draftOf(s.file).outfitEditor?.[who]?.slots || {}).length,
                    main: (s, who) => oeMain(s, who)},
                   {id: 'equip', name: 'Equip item by hash', count: () => null, picked: (s, who) => (draftOf(s.file).equip?.[who]?.equip?.length || 0) + (draftOf(s.file).equip?.[who]?.unequip?.length || 0),
                    main: (s, who) => eqMain(s, who)}];
  const WD_TAG = {game: 'Game save', edited: 'Edited saves only', edition: 'Edition or bonus', story: 'Story item', watch: 'Luxury watch', gamedata: 'Game outfit data'};
  const WD_LEGEND = {game: 'Seen in a game-written save.', edited: 'Only seen in edited saves: the game may drop it.', edition: 'Edition or bonus item.',
    story: 'Story item: adding it before its mission may clash.',
    watch: 'Luxury watch: gang hideouts hand these out. Owning one first may stop a hideout’s watch counting as picked up.',
    gamedata: 'Worn in one of the game’s own outfits, but never seen as a wardrobe item in a save: the game may drop it. Not tested on a PS5.'};
  const WD_PAGE = 120, WD_PART = ['attachment', 'camo', 'finish'], WD_ORDER = {weapon: 0, weapon_kit: 1, attachment: 2, camo: 2, finish: 2};
  const WD_STRIP = /^(garment_s01_|weaponmod_[a-z]+_[a-z0-9]+_|weaponkit_[a-z]+_[a-z0-9]+_|weaponspec_|phone_mod_)/;
  let WDX = null;                                // the catalogue, indexed once it has come
  let GMX = null;                                // /api/garments (3D explorer links, outfit links, PS5 visual notes)
  const wdKey = (who, id, gun) => `${who}|${id}|${gun || ''}`;
  const whoName = who => who === 'jason' ? 'Jason' : 'Lucia';

  // Garments metadata (GET /api/garments: 3D model links on GTA VI Explorer, 3D outfit links, PS5 visual notes)
  // and local user-supplied outfit screenshots (GET /api/outfit-art: ui/art/outfits/ and <DATA>/outfit-art/).
  function gmIndex() {
    if (GMX || !S.garments || S.garments.failed) return GMX;
    const G = S.garments, byId = new Map(), outfits = new Map();
    for (const g of G.garments || []) byId.set(g.id, g);
    for (const o of G.outfits || []) outfits.set(o.id, o);
    const explorer = G.explorer || {item: 'https://six.mics.dev/clothes?item=', outfit: 'https://six.mics.dev/customize?who={who}&outfit={n}'};
    return (GMX = {byId, outfits, slots: G.slots || {}, states: G.states || {}, explorer});
  }
  async function gmLoad() {
    if (S.garments) return;
    S.garments = {loading: true};
    try {
      S.garments = await api('/api/garments');
      GMX = null;
      gmIndex();
      if (S.tab === 'wardrobe' && viewFor(S.state) === 'edit') { S.mainKey = ''; renderMain(); }
    } catch (e) { S.garments = {failed: e.code || 'request_failed'}; }
  }
  async function oaLoad(force = false) {
    if (S.outfitArt && !force) return S.outfitArt;
    try {
      const r = await api('/api/outfit-art');
      S.outfitArt = r && typeof r.items === 'object' ? r : {items: {}};
    } catch (e) { S.outfitArt = {items: {}, failed: e.code || 'request_failed'}; }
    if (S.tab === 'wardrobe' && viewFor(S.state) === 'edit') { S.mainKey = ''; renderMain(); }
    return S.outfitArt;
  }
  function gmItemLink(id) {
    const G = gmIndex(), g = G?.byId.get(id);
    if (!g) return null;
    if (g.link) return {url: G.explorer.item + encodeURIComponent(g.link), candidate: false};
    if (g.candidates?.length) return {url: G.explorer.item + encodeURIComponent(g.candidates[0]), candidate: true};
    return null;
  }
  function gmOutfitLink(id, who) {
    const G = gmIndex(), m = G?.outfits.get(id);
    if (!Array.isArray(m?.explorer)) return null;
    const [n, matched, total] = m.explorer;
    const w = who || m.who || 'lucia';
    return {url: G.explorer.outfit.replace('{who}', encodeURIComponent(w)).replace('{n}', encodeURIComponent(String(n))),
      exact: matched === total, matched, total};
  }
  const gmNote = id => gmIndex()?.byId.get(id)?.note || '';
  function gmLinkBtn(id, compact = true) {
    const v = m3dBtn('garment', id, {compact});
    if (v !== null) return v;
    const lk = gmItemLink(id);
    if (!lk) return '';
    const title = lk.candidate ? 'Possible 3D model on GTA VI Explorer' : 'View 3D model on GTA VI Explorer';
    const label = compact ? (lk.candidate ? '3D?' : '3D') : (lk.candidate ? 'Possible 3D model' : 'View 3D model');
    return `<a class="wd-3d-link${compact ? ' is-sm' : ''}${lk.candidate ? ' is-cand' : ''}" href="${esc(lk.url)}" target="_blank" rel="noopener noreferrer" title="${esc(T(title))}" aria-label="${esc(T(title))}"><span${compact ? ' data-no-i18n' : ''}>${esc(label)}</span>${ic('external', 1)}</a>`;
  }
  // ---- View in 3D (engine/models3d.py, ui/viewer3d.js). GET /api/models3d says which garments and vehicles GTA VI
  // Explorer (six.mics.dev) has a model of, and where the player's Save Garage assets are (off until set); their
  // manifest.json says what those hold. A row gets a 3D button when a model is known: it opens the viewer dialog,
  // which loads that one file when it opens (GTA VI Explorer's through this server, which fetches and checks it, as
  // the site allows no page to read its files; the assets straight from their origin, which the page's
  // Content-Security-Policy allows while it is set). With GTA VI Explorer off, its rows link to the site instead.
  let M3X = null, M3D_MOD = null;
  const M3D_FILE = /^(?!.*\.\.)[A-Za-z0-9_-][A-Za-z0-9_./-]{0,200}\.glb$/;
  const M3D_HEX = /^[0-9a-f]{8}$/;
  async function m3dLoad(force = false) {
    if (S.models3d && !force) return;
    S.models3d = {loading: true};
    try {
      const r = await api('/api/models3d');
      S.models3d = r && r.six ? r : {failed: 'request_failed'};
      if (S.models3d.assets?.base) S.models3d.manifest = await m3dManifest(S.models3d.assets.base);
    } catch (e) { S.models3d = {failed: e.code || 'request_failed'}; }
    M3X = null;
    if (S.manualView === 'help' || (['wardrobe', 'garage'].includes(S.tab) && viewFor(S.state) === 'edit')) { S.mainKey = ''; renderMain(); }
  }
  // the Save Garage assets' manifest.json, kept to entries whose files are under the assets address; null if unreadable
  async function m3dManifest(base) {
    try {
      const r = await fetch(new URL('manifest.json', base).href, {credentials: 'omit', referrerPolicy: 'no-referrer', mode: 'cors', cache: 'no-cache', signal: AbortSignal.timeout(15000)});
      if (!r.ok) return null;
      const j = await r.json(), out = {bases: {}, garments: {}, vehicles: {}};
      const src = x => {
        if (!x || typeof x.file !== 'string' || !M3D_FILE.test(x.file)) return null;
        const url = new URL(x.file, base).href;
        return url.startsWith(base) ? {url, size: Number.isFinite(x.size) && x.size > 0 ? x.size : 0} : null;
      };
      const rgb = t => (typeof t === 'string' && /^#[0-9a-fA-F]{6}$/.test(t)) ? t
        : Array.isArray(t) && t.length === 3 && t.every(n => Number.isInteger(n) && n >= 0 && n < 256) ? t : null;
      for (const w of ['lucia', 'jason']) { const b = src(j?.bases?.[w]); if (b) out.bases[w] = b; }
      for (const [k, x] of Object.entries(j?.garments || {})) {
        const f = src(x);
        if (f && M3D_HEX.test(k)) out.garments[k] = {src: f, slot: typeof x.slot === 'string' ? x.slot.slice(0, 40) : '', tint: rgb(x.tint)};
      }
      for (const [k, x] of Object.entries(j?.vehicles || {})) {
        const f = src(x);
        if (!f || !M3D_HEX.test(k)) continue;
        const configs = {};
        for (const [n, c] of Object.entries(x.configs || {}).slice(0, 40)) { const cf = src(c); if (cf) configs[String(n).slice(0, 40)] = cf; }
        out.vehicles[k] = {src: f, paint: (Array.isArray(x.paint) ? x.paint : []).filter(p => typeof p === 'string' && p).slice(0, 20).map(p => p.slice(0, 60)), configs};
      }
      return out;
    } catch { return null; }
  }
  // what a row can show: {src, from: 'assets' | 'six', candidate, link, ...}, {link, off} when GTA VI Explorer is off,
  // or null when no model is known (and undefined until /api/models3d has come)
  function m3dFor(kind, key) {
    const M = S.models3d;
    if (!M || M.loading || M.failed) return undefined;
    const A = M.manifest, six = M.six;
    if (kind === 'garment') {
      const a = A?.garments[key], g = gmIndex()?.byId.get(key);
      const d = g?.link || g?.candidates?.[0], f = d && six.garments[d];
      const link = d ? six.pageItem + encodeURIComponent(d) : null, candidate = !!d && !g.link;
      if (a) return {from: 'assets', src: a.src, tint: a.tint, slot: a.slot, link, candidate: false};
      if (!f) return link ? {link, candidate, off: true, none: true} : null;
      return six.on ? {from: 'six', src: {url: '/api/models3d/file?f=' + encodeURIComponent(f[0]), size: f[1]}, link, candidate} : {link, candidate, off: true};
    }
    if (kind === 'vehicle') {
      const a = A?.vehicles[key], f = six.vehicles[key];
      const link = f?.[2] ? six.origin + f[2] : null;
      if (a) return {from: 'assets', src: a.src, paint: a.paint, configs: a.configs, link};
      if (!f) return null;
      return six.on ? {from: 'six', src: {url: '/api/models3d/file?f=' + encodeURIComponent(f[0]), size: f[1]}, link} : (link ? {link, off: true} : null);
    }
    return null;
  }
  // a garment's name and slot, the text alternative of its model
  function m3dGarmentText(id) {
    const G = gmIndex(), g = G?.byId.get(id), it = WDX?.byId?.get?.(id);
    const title = g?.readable || it?.name || g?.label || id;
    const cat = g?.cat && WD_CATS.find(c => c[0] === g.cat)?.[1];
    const slot = String((g?.slot && G.slots[g.slot]) || '').replace(/^slotid_(?:wardrobe_)?/, '').replace(/_[0-9]+$/, '').replace(/_/g, ' ');
    return {title, sub: [cat && T(cat), slot && `${T('slot')}: ${slot}`].filter(Boolean).join(' · ')};
  }
  // the 3D button of a row: null when the page doesn't know yet (the caller keeps its own link), '' for none
  function m3dBtn(kind, key, {compact = true, title = '', sub = ''} = {}) {
    const r = m3dFor(kind, key);
    if (r === undefined) return null;
    if (!r) return '';
    if (r.src) {
      const t = kind === 'garment' ? m3dGarmentText(key) : {title, sub};
      const label = r.candidate ? (compact ? '3D?' : 'Possible 3D model') : (compact ? '3D' : 'View in 3D');
      const tip = r.candidate ? 'View a possible 3D model (it may not be this exact item)' : 'View in 3D';
      return `<button type="button" class="wd-3d-link${compact ? ' is-sm' : ''}${r.candidate ? ' is-cand' : ''}" data-act="m3d" data-kind="${kind}" data-key="${esc(key)}" data-title="${esc(t.title)}" data-sub="${esc(t.sub)}" title="${esc(T(tip))}" aria-label="${esc(`${T(tip)}: ${t.title}`)}" aria-haspopup="dialog"><span${compact ? ' data-no-i18n' : ''}>${esc(label)}</span></button>`;
    }
    if (!r.link || r.none && kind === 'garment') return kind === 'garment' ? null : '';
    const tip = r.candidate ? 'Possible 3D model on GTA VI Explorer' : 'View 3D model on GTA VI Explorer';
    return `<a class="wd-3d-link${compact ? ' is-sm' : ''}${r.candidate ? ' is-cand' : ''}" href="${esc(r.link)}" target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer" title="${esc(T(tip))}" aria-label="${esc(T(tip))}"><span${compact ? ' data-no-i18n' : ''}>${esc(compact ? (r.candidate ? '3D?' : '3D') : (r.candidate ? 'Possible 3D model' : 'View 3D model'))}</span>${ic('external', 1)}</a>`;
  }
  // a whole outfit on the character, from the Save Garage assets only (they have the bodies): null when they can't
  function m3dOutfitBtn(who, kits, title) {
    const A = S.models3d?.manifest;
    if (!A?.bases[who]) return '';
    const ids = (kits || []).map(k => (typeof k === 'string' ? k : k?.id)).filter(id => A.garments[id]);
    if (!ids.length) return '';
    return `<button type="button" class="btn small quiet" data-act="m3d" data-kind="outfit" data-who="${who}" data-key="${esc(ids.join(','))}" data-title="${esc(title || '')}" data-sub="${esc(whoName(who))}" aria-haspopup="dialog">View outfit in 3D</button>`;
  }
  const M3D_ERR = {
    off: 'Loading 3D models from GTA VI Explorer is off. Turn it on below, or open the model on the site.',
    none: 'No 3D model is known for this item.',
    offline: 'Couldn’t get the model. Check your internet connection and try again.',
    bad: 'The model file didn’t pass Save Garage’s checks, so it isn’t shown.',
    large: 'The model file is too large to show.',
    webgl: 'This browser can’t show 3D models (WebGL is off or not supported).',
    module: 'The 3D viewer couldn’t start in this browser.'};
  const M3D_MB = n => (n / 1048576).toFixed(n < 10485760 ? 1 : 0);
  let m3dDlg = null;
  function openM3d(info, from) {
    if (m3dDlg) m3dDlg.close();
    const kind = info.kind, who = info.who === 'jason' ? 'jason' : 'lucia';
    const r = kind === 'outfit' ? {from: 'assets', outfit: true} : m3dFor(kind, info.key) || {none: true};
    const name = info.title || info.key || '', sub = info.sub || '';
    const fromSix = r.from === 'six' || (!r.from && r.link);
    const host = (() => { try { return new URL(S.models3d?.assets?.base || '').host; } catch { return ''; } })();
    const d = m3dDlg = document.createElement('dialog');
    d.className = 'dialog lightbox m3d';
    d.setAttribute('aria-labelledby', 'm3d-title');
    d.setAttribute('aria-describedby', 'm3d-sub m3d-keys');
    const veh = r.from === 'assets' && kind === 'vehicle';
    const configs = veh ? Object.keys(r.configs || {}) : [];
    d.innerHTML = `<div class="dialog-box lightbox-box m3d-box">
      <div class="lightbox-head">
        <div class="lightbox-txt"><h2 id="m3d-title" data-no-i18n>${esc(name)}</h2><p class="lightbox-sub" id="m3d-sub" data-no-i18n>${esc(sub)}</p></div>
        <button type="button" class="btn small quiet" data-m3d="close">Close</button>
      </div>
      <div class="m3d-stage" tabindex="0" role="img" data-no-i18n aria-label="${esc(`${T('3D model')}: ${name}${sub ? ', ' + sub : ''}`)}">
        <div class="m3d-canvas"></div>
        <div class="m3d-status" aria-hidden="true"><span class="m3d-spin">${ic('spinner')}</span></div>
      </div>
      <p class="vh" id="m3d-keys">Arrow keys turn the model, plus and minus zoom, and Esc closes.</p>
      <p class="m3d-msg" role="status" aria-live="polite"></p>
      <div class="m3d-tools" role="group" aria-label="View controls">
        <button type="button" class="btn small quiet" data-m3d="left" disabled><span aria-hidden="true">⟲</span> Turn left</button>
        <button type="button" class="btn small quiet" data-m3d="right" disabled>Turn right <span aria-hidden="true">⟳</span></button>
        <button type="button" class="btn small quiet" data-m3d="in" disabled>${ic('plus')}Zoom in</button>
        <button type="button" class="btn small quiet" data-m3d="out" disabled>${ic('minus')}Zoom out</button>
        <button type="button" class="btn small quiet" data-m3d="reset" disabled>${ic('refresh')}Reset view</button>
      </div>
      ${veh && r.paint?.length ? `<div class="m3d-opts"><label class="m3d-opt">Paint colour <input type="color" value="#b01818" data-m3d-paint disabled></label>` : veh && configs.length ? '<div class="m3d-opts">' : ''}${veh && configs.length ? `<label class="m3d-opt">Configuration <select data-m3d-config disabled><option value="">Standard</option>${configs.map(c => `<option value="${esc(c)}" data-no-i18n>${esc(c)}</option>`).join('')}</select></label>` : ''}${veh && (r.paint?.length || configs.length) ? '</div>' : ''}
      ${r.candidate ? '<p class="note warn">Possible match: this model may not be the exact item.</p>' : ''}
      ${fromSix ? `<p class="note m3d-src">Model from GTA VI Explorer (six.mics.dev). When this opens, Save Garage asks that site for this one file. Its colours are the site’s pick and may not match yours.</p>`
        : r.from === 'assets' ? `<p class="note m3d-src">${esc(T('Model from Save Garage 3D assets'))} <span data-no-i18n>(${esc(host)})</span>.</p>` : ''}
      <div class="m3d-foot">
        ${r.link ? `<a class="link" href="${esc(r.link)}" target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer">${ic('external', 1)}Open on GTA VI Explorer</a>` : ''}
        ${fromSix ? `<label class="toggle small"><input type="checkbox" role="switch" data-act="m3d-six" ${S.models3d?.six?.on ? 'checked' : ''}><span class="track" aria-hidden="true"></span> Load 3D models from GTA VI Explorer (six.mics.dev)</label>` : ''}
      </div>
    </div>`;
    const stage = d.querySelector('.m3d-stage'), msg = d.querySelector('.m3d-msg'), spin = d.querySelector('.m3d-status');
    const ctl = new AbortController();
    let viewer = null;
    const say = (text, err) => { msg.textContent = text ? T(text) : ''; msg.classList.toggle('is-err', !!err); };
    const ready = on => { for (const b of $$('[data-m3d]:not([data-m3d="close"]), [data-m3d-paint], [data-m3d-config]', d)) b.disabled = !on; };
    const fail = code => {
      spin.hidden = true; ready(false);
      say(M3D_ERR[code] || M3D_ERR.offline, true);
      if (code === 'offline' && !d.querySelector('[data-m3d="retry"]')) {
        const b = document.createElement('button');
        b.type = 'button'; b.className = 'btn small'; b.dataset.m3d = 'retry'; b.textContent = T('Try again');
        d.querySelector('.m3d-foot').prepend(b);
      }
    };
    const progress = (got, total) => say(total ? `Loading the 3D model: ${M3D_MB(got)} of ${M3D_MB(total)} MB` : `Loading the 3D model: ${M3D_MB(got)} MB`);
    async function run() {
      d.querySelector('[data-m3d="retry"]')?.remove();
      if (!r.src && !r.outfit) return fail(r.off ? 'off' : 'none');
      spin.hidden = false;
      const size = r.outfit ? 0 : r.src.size;
      say(size ? `Loading the 3D model (about ${M3D_MB(size)} MB)…` : 'Loading the 3D model…');
      try {
        if (!M3D_MOD) M3D_MOD = import('./viewer3d.js' + (PAGE_VERSION ? '?v=' + encodeURIComponent(PAGE_VERSION) : '')).catch(e => { M3D_MOD = null; throw Object.assign(e, {code: 'module'}); });
        const mod = await M3D_MOD;
        if (!viewer) viewer = new mod.Viewer(d.querySelector('.m3d-canvas'), kind === 'vehicle' ? {view: [-0.62, 0.3, -1]} : {});
        const opts = {signal: ctl.signal, onProgress: r.from === 'assets' ? progress : null};
        if (r.outfit) {
          const A = S.models3d.manifest;
          await viewer.loadBase(A.bases[who], opts);
          for (const id of String(info.key).split(',')) {
            const g = A.garments[id];
            if (g) await viewer.setSlot(g.slot || id, g.src, {tint: g.tint, ...opts});
          }
        } else if (veh) await viewer.loadVehicle(r.src, {paint: r.paint, ...opts});
        else if (r.from === 'assets' && r.tint) { await viewer.setSlot('piece', r.src, {tint: r.tint, ...opts}); }
        else await viewer.show(r.src, opts);
        if (ctl.signal.aborted) return;
        spin.hidden = true; ready(true); say('');
      } catch (e) {
        if (ctl.signal.aborted || e?.name === 'AbortError') return;
        fail(e?.code && M3D_ERR[e.code] ? e.code : e?.code === 'module' ? 'module' : 'offline');
      }
    }
    const act = a => {
      if (!viewer || !viewer.renderer) return;
      if (a === 'left') viewer.rotate(-0.3); else if (a === 'right') viewer.rotate(0.3);
      else if (a === 'up') viewer.rotate(0, 0.2); else if (a === 'down') viewer.rotate(0, -0.2);
      else if (a === 'in') viewer.zoom(0.85); else if (a === 'out') viewer.zoom(1 / 0.85); else if (a === 'reset') viewer.reset();
    };
    d.addEventListener('click', e => {
      if (e.target === d) { d.close(); return; }
      const b = e.target.closest('[data-m3d]');
      if (!b || b.disabled) return;
      if (b.dataset.m3d === 'close') d.close();
      else if (b.dataset.m3d === 'retry') run();
      else act(b.dataset.m3d);
    });
    d.addEventListener('input', e => { if (e.target.matches('[data-m3d-paint]')) viewer?.setPaint(e.target.value); });
    d.addEventListener('change', async e => {
      if (!e.target.matches('[data-m3d-config]') || !viewer) return;
      const c = e.target.value, src = c ? r.configs[c] : r.src;
      e.target.disabled = true;
      try { await viewer.setConfig(src, {signal: ctl.signal}); say(''); } catch (err) { if (!ctl.signal.aborted) say(M3D_ERR[err?.code] || M3D_ERR.offline, true); }
      e.target.disabled = false;
    });
    d.addEventListener('keydown', e => {
      if (e.target.matches('input, select')) return;
      const k = {ArrowLeft: 'left', ArrowRight: 'right', ArrowUp: 'up', ArrowDown: 'down', '+': 'in', '=': 'in', '-': 'out', '_': 'out', Home: 'reset', '0': 'reset'}[e.key];
      if (k && !e.altKey && !e.ctrlKey && !e.metaKey) { e.preventDefault(); act(k); return; }
      if (e.key !== 'Tab') return;
      const stops = $$('button:not(:disabled), a[href], input:not(:disabled), select:not(:disabled), [tabindex="0"]', d).filter(x => x.offsetParent !== null || x === stage);
      if (!stops.length) return;
      const i = stops.indexOf(document.activeElement);
      if (e.shiftKey && i <= 0) { e.preventDefault(); stops[stops.length - 1].focus(); }
      else if (!e.shiftKey && i === stops.length - 1) { e.preventDefault(); stops[0].focus(); }
    });
    const back = from || (document.activeElement !== document.body ? document.activeElement : null);
    d.addEventListener('close', () => {
      ctl.abort();
      viewer?.dispose(); viewer = null;
      if (m3dDlg === d) m3dDlg = null;
      d.remove();
      if (back?.isConnected) back.focus({preventScroll: true});
    });
    document.body.append(d);
    d.showModal();
    stage.focus({preventScroll: true});
    run();
  }
  // the setting (config.json "models3d"): GTA VI Explorer on or off, and the Save Garage assets address
  async function m3dSettings(change) {
    const s = await api('/api/models3d/settings', change);
    if (S.models3d?.six) S.models3d.six.on = s.six;
    return s;
  }
  // Help, Privacy: the setting, with what it sends
  function m3dSettingsHtml() {
    const M = S.models3d, on = M?.six ? M.six.on : true, base = M?.assets?.base || '';
    return `<div class="opt"><label class="toggle small"><input type="checkbox" role="switch" data-act="m3d-six" aria-describedby="m3d-six-help" ${on ? 'checked' : ''}><span class="track" aria-hidden="true"></span> Load 3D models from GTA VI Explorer (six.mics.dev)</label>
        <p class="note" id="m3d-six-help">View in 3D shows models from GTA VI Explorer, a fan website about the game’s files. When you open one, Save Garage asks six.mics.dev for that one file, with nothing about you or your save, and your browser may keep it in its cache. Turned off, the 3D buttons link to the site instead.</p></div>
      <form class="m3d-assets" data-m3d-assets><label for="m3d-base">Save Garage 3D assets address</label>
        <div class="row"><input id="m3d-base" class="in" type="url" inputmode="url" autocomplete="off" spellcheck="false" placeholder="https://" value="${esc(base)}" aria-describedby="m3d-base-help">
        <button class="btn small" type="submit">Save</button></div>
        <p class="note" id="m3d-base-help">Leave it empty to keep this off. When set, the page loads 3D models from that address and nowhere else, and asks it for its manifest.json. A change takes effect when the page reloads.</p></form>`;
  }

  const outfitArtSlug = s => String(s || '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
  function outfitArtFor({id, who, slot, slotNum, title, variant} = {}) {
    const map = S.outfitArt?.items || {};
    const slug = outfitArtSlug(title), vSlug = outfitArtSlug(variant);
    const keys = [
      id && id.toLowerCase(),
      who && slot && `${who}-${slot.toLowerCase()}`,
      who && slot && `${who[0]}-${slot.toLowerCase()}`,
      who && slotNum && `${who}-slot-${slotNum}`,
      who && slug && vSlug && `${who}-${slug}-${vSlug}`,
      who && slug && `${who}-${slug}`,
    ].filter(Boolean);
    for (const k of keys) if (map[k]) return {src: map[k], key: k, removable: map[k].startsWith('/api/outfit-art/')};
    const art = id && ART.outfits?.[id];
    return art ? {src: `art/outfits/${art[1]}`, width: art[2], height: art[3], key: id, removable: false} : null;
  }
  async function oaUpload(key, file) {
    if (!key || !file) return;
    if (file.size > 16 * 1024 * 1024) { toast('That image is larger than 16 MB.', 'error'); return; }
    try {
      const r = await api('/api/outfit-art?key=' + encodeURIComponent(key), new Blob([await file.arrayBuffer()], {type: 'application/octet-stream'}));
      S.outfitArt = r && typeof r.items === 'object' ? r : {items: {}};
      wdRender(true);
      toast('Outfit photo saved.', 'ok');
    } catch (e) {
      toast(e.code === 'bad_image' ? 'Choose a PNG, JPG or WebP image.' : 'Couldn’t save that photo.', 'error');
    }
  }
  async function oaRemove(key) {
    if (!key) return;
    try {
      const r = await api('/api/outfit-art/remove', {key});
      S.outfitArt = r && typeof r.items === 'object' ? r : {items: {}};
      wdRender(true);
      toast('Outfit photo removed.', 'ok');
    } catch (e) {
      toast('Couldn’t remove that photo.', 'error');
    }
  }

  // Live interactive body-slot ("paper doll") outfit preview shared by Outfit editor and Saved outfits.
  const DOLL_ZONES = [
    ['head', 'Head', 'hat'],
    ['face', 'Face', 'glasses'],
    ['neck', 'Neck', 'gem'],
    ['torso', 'Torso', 'shirt'],
    ['hands', 'Hands', 'sparkles'],
    ['waist', 'Waist & gear', 'bag'],
    ['legs', 'Legs', 'pants'],
    ['feet', 'Feet', 'shoe'],
  ];
  function dollZoneOf(k) {
    const id = k.id, e = WDX?.byId?.get(id), g = gmIndex()?.byId.get(id);
    const slot = (k.slot || e?.s || g?.slot || '').toLowerCase();
    const slotName = (k.slotName || gmIndex()?.slots?.[slot] || '').toLowerCase();
    const cat = (k.cat || e?.cat || g?.cat || '').toLowerCase();
    const text = `${k.label || ''} ${k.name || ''} ${e?.name || ''} ${e?.n || ''} ${g?.label || ''} ${g?.name || ''} ${g?.type || ''}`.toLowerCase();
    if (slot === '1023711e' || /\b(?:fullbody|bodysuit|boilersuit|jumpsuit|wetsuit|hospital gown|dress)\b/.test(text)) return ['torso', 'legs'];
    if (slotName === 'slotid_wardrobe_headwear_02' || slot === '54c8d2be' || slot === '1078a25f') return ['head'];
    if (slotName === 'slotid_wardrobe_eyewear' || slotName === 'slotid_wardrobe_headwear_03' || slotName === 'slotid_wardrobe_piercing') return ['face'];
    if (slotName === 'slotid_wardrobe_necklace') return ['neck'];
    if (slotName.startsWith('slotid_wardrobe_upper_layer') || slotName === 'slotid_wardrobe_undergarments_upper' || slot === 'f3d6b88d') return ['torso'];
    if (slotName === 'slotid_wardrobe_gloves' || slotName.startsWith('slotid_wardrobe_wristwear') || slot === '259c49af') return ['hands'];
    if (slotName === 'slotid_wardrobe_lower_layer_02' || slotName === 'slotid_wardrobe_undergarments_lower' || slot === '69705384') return ['legs'];
    if (slotName.startsWith('slotid_wardrobe_footwear')) return ['feet'];
    if (/mask|goggle|glass|eyewear|visor|bandana|piercing|earring/.test(text)) return ['face'];
    if (/\b(?:hats?|caps?|helmets?|beanies?|headphones?|crown)\b/.test(text)) return ['head'];
    if (/neck|choker|scarf|collar|lanyard|pendant|chain|\bties?\b/.test(text)) return ['neck'];
    if (/glove|watch|bracelet|\brings?\b|wrist|bangle|sleeve|cuff|arm guard/.test(text)) return ['hands'];
    if (/belt|holster|bag|backpack|pouch|satchel|sling|waist|\bcape\b|air tank|scuba tank|harness/.test(text)) return ['waist'];
    if (/boot|shoe|sneaker|heel|sandal|sock|slipper|loafer|flipflop|flipper|footwear/.test(text)) return ['feet'];
    if (/pant|jean|short|skirt|trouser|tight|stocking|legging|brief|boxer|thong|g-?string|bottom|trunk|swim/.test(text)) return ['legs'];
    if (/shirt|top|jacket|coat|vest|hoodie|sweater|blazer|corset|bra|pastie|armour|armor|polo|blouse|cardigan|gilet|tank top/.test(text)) return ['torso'];
    if (cat === 'hats') return ['head'];
    if (cat === 'glasses' || cat === 'piercings') return ['face'];
    if (cat === 'jewellery') return ['neck'];
    if (cat === 'tops') return ['torso'];
    if (cat === 'bags') return ['waist'];
    if (cat === 'bottoms' || cat === 'underwear') return ['legs'];
    if (cat === 'shoes') return ['feet'];
    return ['other'];
  }
  function dollAnalyze(who, kits, extraProps = [], stateMap = null) {
    const G = gmIndex(), slotHits = new Map(), items = [];
    const lookupState = st => {
      if (!st || st === '44e21c90') return '';
      const w = stateMap?.[st] || G?.states?.[st];
      return w ? w.replace(/_/g, ' ') : '0x' + st.toUpperCase();
    };
    const pushItem = (raw, isProp) => {
      const id = raw.id, e = WDX?.byId?.get(id), g = G?.byId.get(id);
      const slot = (raw.slot || e?.s || g?.slot || '').toLowerCase() || null;
      const slotName = raw.slotName || (slot && G?.slots?.[slot]) || '';
      const p = gnParts(id, raw.labelParts);
      const label = raw.displayName || (p && p[4] !== 'kind' ? p[0] : null) || g?.label || (e && (e.t || e.n) ? e.name : null)
        || (p ? p[0] : null) || (raw.name && !/^garment_/.test(raw.name) ? raw.name : null) || 'Costume piece';
      const detail = p && p[4] !== 'kind' ? gnDetail(p) : '';
      const zones = dollZoneOf({id, cat: raw.cat || e?.cat || g?.cat, slot, slotName, name: raw.name || e?.n || g?.name, label});
      const hides = !!g?.hidesOutfit?.includes(who);                 // engine equip.HIDES, through /api/garments
      const item = {id, label, detail, slot, slotName, zones, fullBody: zones.length > 1, stateWord: isProp ? '' : lookupState(raw.state),
        isProp, hides, clash: false, link: gmItemLink(id), note: g?.note || '', anon: label === 'Costume piece'};
      items.push(item);
      if (!isProp && slot) (slotHits.get(slot) || (slotHits.set(slot, []), slotHits.get(slot))).push(item);
    };
    for (const k of kits || []) pushItem(k, false);
    for (const h of extraProps || []) pushItem(typeof h === 'string' ? {id: h} : h, true);
    let clashCount = 0;
    for (const group of slotHits.values()) if (group.length > 1) { clashCount++; for (const it of group) it.clash = true; }
    const hidesCount = items.filter(it => it.hides).length;
    const byZone = new Map(DOLL_ZONES.map(([z]) => [z, []]));
    byZone.set('other', []);
    for (const it of items) {
      const primary = it.zones[0] || 'other';
      (byZone.get(primary) || byZone.get('other')).push(it);
    }
    const zoneStatus = {};
    for (const [z] of DOLL_ZONES) {
      const covering = items.filter(it => it.zones.includes(z));
      zoneStatus[z] = {on: covering.length > 0, count: covering.length, clash: covering.some(it => it.clash), danger: covering.some(it => it.hides)};
    }
    return {items, byZone, zoneStatus, clashCount, hidesCount};
  }
  function wdDollSvg(who, zoneStatus) {
    const zc = z => {
      const st = zoneStatus[z] || {};
      return `opv-z opv-z--${z}${st.on ? ' is-on' : ''}${st.clash ? ' is-clash' : ''}${st.danger ? ' is-danger' : ''}`;
    };
    const lucia = who !== 'jason';
    const baseBody = lucia
      ? `<path class="opv-base" d="M90 28c11 0 18 8 18 19 0 8-4 14-9 17v7l19 8c6 3 10 9 12 18l11 54c1 5-2 10-7 11-4 1-9-2-10-7l-9-41-3 22 10 38c1 6 1 12 0 19l-7 79c-.5 6-5 10-10 10-5 0-9-4-10-9l-5-64-5 64c-1 5-5 9-10 9-5 0-9.5-4-10-10l-7-79c-1-7-1-13 0-19l10-38-3-22-9 41c-1 5-6 8-10 7-5-1-8-6-7-11l11-54c2-9 6-15 12-18l19-8v-7c-5-3-9-9-9-17 0-11 7-19 18-19Z"/>`
      : `<path class="opv-base" d="M90 26c12 0 19 8 19 20 0 8-4 14-9 18v7l24 8c7 3 12 9 14 19l11 57c1 5-2 10-7 11-5 1-10-2-11-7l-9-43-3 25 6 44-5 88c-.5 6-5 10-11 10-5 0-10-4-10.5-9.5L90 202l-8.5 71.5c-.5 5.5-5.5 9.5-10.5 9.5-6 0-10.5-4-11-10l-5-88 6-44-3-25-9 43c-1 5-6 8-11 7-5-1-8-6-7-11l11-57c2-10 7-16 14-19l24-8v-7c-5-4-9-10-9-18 0-12 7-20 19-20Z"/>`;
    const torsoPath = lucia
      ? 'M72 74l18 6 18-6 14 7c3 2 5 6 6 11l3 18-13 3-3 28H65l-3-28-13-3 3-18c1-5 3-9 6-11z'
      : 'M69 73l21 6 21-6 17 7c4 2 6 6 7 12l3 20-15 3-3 30H60l-3-30-15-3 3-20c1-6 3-10 7-12z';
    const waistPath = lucia ? 'M64 139h52v14H64z' : 'M60 142h60v14H60z';
    const legsPath = lucia
      ? 'M64 152h52l5 22-6 78c-.4 4-3.5 7-7.5 7s-7-3-7.5-7L90 185l-10 67c-.5 4-3.5 7-7.5 7s-7.1-3-7.5-7l-6-78z'
      : 'M60 155h60l4 24-5 75c-.4 4-3.8 7-8 7s-7.5-3-8-7l-13-68-13 68c-.5 4-3.8 7-8 7s-7.6-3-8-7l-5-75z';
    // a picture of what the layer list beside it (or the card's button label) says: hidden from screen readers
    return `<svg class="opv-doll is-${who}" viewBox="0 0 180 310" aria-hidden="true" focusable="false">
      <ellipse class="opv-pedestal" cx="90" cy="292" rx="52" ry="8"/>
      ${baseBody}
      <g class="${zc('legs')}" data-opv-z="legs"><path d="${legsPath}"/></g>
      <g class="${zc('torso')}" data-opv-z="torso"><path d="${torsoPath}"/></g>
      <g class="${zc('waist')}" data-opv-z="waist"><rect x="${lucia ? 63 : 59}" y="${lucia ? 139 : 142}" width="${lucia ? 54 : 62}" height="14" rx="5"/></g>
      <g class="${zc('hands')}" data-opv-z="hands"><rect x="${lucia ? 36 : 33}" y="142" width="17" height="22" rx="7"/><rect x="${lucia ? 127 : 130}" y="142" width="17" height="22" rx="7"/></g>
      <g class="${zc('feet')}" data-opv-z="feet"><rect x="${lucia ? 64 : 59}" y="264" width="21" height="22" rx="7"/><rect x="${lucia ? 95 : 100}" y="264" width="21" height="22" rx="7"/></g>
      <g class="${zc('neck')}" data-opv-z="neck"><path d="M77 67c4 8 22 8 26 0l3 8c-6 10-26 10-32 0z"/></g>
      <g class="${zc('face')}" data-opv-z="face"><rect x="74" y="40" width="32" height="14" rx="6"/></g>
      <g class="${zc('head')}" data-opv-z="head"><path d="M69 36c2-14 10-20 21-20s19 6 21 20H69z"/></g>
    </svg>`;
  }
  function outfitPreviewHtml({who, title, kits, extraProps = [], stateMap = null, art = null, photoKey = '', explorer = null, compact = false}) {
    const A = dollAnalyze(who, kits, extraProps, stateMap);
    const activeZones = DOLL_ZONES.filter(([z]) => (A.byZone.get(z) || []).length > 0);
    const otherPieces = A.byZone.get('other') || [];
    const openZones = DOLL_ZONES.filter(([z]) => !A.zoneStatus[z]?.on).map(([, name]) => name);
    const alerts = [
      A.clashCount ? `<span class="ga-flag warn">${ic('danger')}Slot clash</span>` : '',
      A.hidesCount ? `<span class="ga-flag warn">${ic('danger')}Hides outfit on PS5</span>` : '',
    ].filter(Boolean).join('');
    const explorerBtn = explorer
      ? `<a class="btn small quiet opv-3d-btn" href="${esc(explorer.url)}" target="_blank" rel="noopener noreferrer">${ic('external')}<span>3D outfit</span>${explorer.exact ? '' : `<span class="opv-part" data-no-i18n>(${explorer.matched}/${explorer.total})</span>`}</a>` : '';
    const photoBtns = photoKey ? `<div class="opv-photo-ctl">
      <label class="btn small quiet of-photo-pick">${ic('image')}<span>${art ? 'Change photo' : 'Set photo'}</span><input type="file" accept="image/webp,image/png,image/jpeg,.webp,.png,.jpg,.jpeg" data-of-photo="${esc(photoKey)}" class="vh"></label>
      ${art?.removable ? `<button type="button" class="btn small quiet" data-act="of-art-remove" data-key="${esc(art.key)}" title="Remove photo" aria-label="Remove photo">${ic('trash')}</button>` : ''}
    </div>` : '';
    const artThumb = art
      ? `<div class="opv-photo"><button type="button" class="opv-photo-btn pic-btn" data-act="art-preview" data-kind="outfit" data-src="${esc(art.src)}" data-title="${esc(title || whoName(who))}" aria-label="${esc(T(`Preview ${title || whoName(who)}`))}"><img src="${esc(art.src)}" alt="${esc(title || '')}" loading="lazy" decoding="async"></button><span class="wd-zoom-hint" aria-hidden="true">${ic('zoom')}</span></div>` : '';
    const renderPiece = it => `<li class="opv-piece${it.clash ? ' is-clash' : ''}${it.hides ? ' is-danger' : ''}">
        <div class="opv-piece-main">
          <span class="opv-piece-nm"${it.anon ? '' : ' data-no-i18n'}>${esc(it.label)}</span>
          ${it.detail ? `<span class="opv-piece-det">${esc(it.detail)}</span>` : ''}
          ${it.fullBody ? '<span class="ga-flag">Full body</span>' : ''}
          ${it.isProp ? '<span class="ga-flag">Head prop</span>' : ''}
          ${it.stateWord ? `<span class="ga-flag free" data-no-i18n>${esc(it.stateWord)}</span>` : ''}
          ${it.clash ? '<span class="ga-flag warn">Slot clash</span>' : ''}
          ${it.hides ? '<span class="ga-flag warn">Hides outfit on PS5</span>' : ''}
        </div>
        ${it.link ? gmLinkBtn(it.id, true) : ''}
        ${it.note ? `<p class="opv-piece-note">${esc(it.note)}</p>` : ''}</li>`;
    const zoneList = activeZones.map(([z, label, icon]) => {
      const list = A.byZone.get(z);
      const st = A.zoneStatus[z];
      return `<div class="opv-zgroup${st.clash ? ' is-clash' : ''}${st.danger ? ' is-danger' : ''}" data-opv-group="${z}">
        <div class="opv-zhead">${ic(icon)}<span>${esc(label)}</span><span class="opv-zcount" data-no-i18n>${nf.format(list.length)}</span></div>
        <ul class="opv-pieces">${list.map(renderPiece).join('')}</ul></div>`;
    }).join('');
    const otherBlock = otherPieces.length ? `<div class="opv-zgroup is-other">
        <div class="opv-zhead">${ic('hanger')}<span>Other costume pieces</span><span class="opv-zcount" data-no-i18n>${nf.format(otherPieces.length)}</span></div>
        <ul class="opv-pieces">${otherPieces.map(renderPiece).join('')}</ul></div>` : '';
    const body = A.items.length
      ? `<div class="opv-zlist">${zoneList}${otherBlock}</div>${openZones.length ? `<p class="opv-open"><span>Open slots:</span> ${openZones.map(z => `<span>${esc(z)}</span>`).join(', ')}</p>` : ''}`
      : '<p class="note opv-empty">Empty slot. Add garments below to preview layers.</p>';
    return `<div class="opv-studio${compact ? ' is-compact' : ''} is-${who}">
      <div class="opv-stage">${artThumb}<div class="opv-figure">${wdDollSvg(who, A.zoneStatus)}<div class="opv-zstrip" aria-hidden="true">${DOLL_ZONES.map(([z, lab]) => `<span class="opv-dot${A.zoneStatus[z]?.on ? ' is-on' : ''}${A.zoneStatus[z]?.clash ? ' is-clash' : ''}${A.zoneStatus[z]?.danger ? ' is-danger' : ''}" title="${esc(lab)}"></span>`).join('')}</div></div>${photoBtns}</div>
      <div class="opv-layers">
        <div class="opv-head"><div class="opv-head-l"><span class="opv-title">Body-slot preview</span>${alerts ? `<span class="ga-flags">${alerts}</span>` : ''}</div>${m3dOutfitBtn(who, kits, title)}${explorerBtn}</div>
        ${body}
      </div></div>`;
  }

  // an item's name: the game's text, else its readable name (gnParts), else its type and numbers (garments) or its id
  // without the prefix, else its hash
  function wdName(e, types) {
    if (e.t) return e.t;
    const p = gnParts(e.id);
    if (p) return p[0];
    const n = e.n || '', g = /^garment_s01_([a-z]+)_(?:fr1|mr1)_\d{3}_\d{3}$/.exec(n);
    if (g) return types[g[1]] || g[1];
    if (n) { const x = n.replace(WD_STRIP, '').replace(/_/g, ' '); return x.charAt(0).toUpperCase() + x.slice(1); }
    return '0x' + e.id.toUpperCase();
  }
  // Readable names (engine/garmentnames.py via the catalogue's 'labels', or the engine's labelParts): [words, style,
  // colour, variant, src]. DISPLAY ONLY: nothing the page sends depends on them. The words are shown as they are (type
  // words, shop and costume names, like the game's names, aren't translated), except a bare kind word ("Makeup"),
  // which is the page's own; the numbers read "Style 35, colour 24", a text the page translates.
  const gnParts = (id, parts) => parts || S.catalog?.labels?.[id] || null;
  function gnDetail(p) {
    if (!p) return '';
    const [, st, co, va] = p, out = [];
    if (st != null) out.push(`Style ${st}`);
    if (co != null) out.push(out.length ? `colour ${co}` : `Colour ${co}`);
    if (va != null) out.push(`variant ${va}`);
    return out.join(', ');
  }
  // the name as HTML: the words (kept as written, or translated when only the kind is known), then the numbers
  function gnName(id, parts, fallback) {
    const p = gnParts(id, parts);
    if (!p) return fallback ? `<span class="nm" data-no-i18n>${esc(fallback)}</span>` : '<span class="nm">Costume piece</span>';
    return `<span class="nm"${p[4] === 'kind' ? '' : ' data-no-i18n'}>${esc(p[0])}</span>`;
  }
  function wdIndex() {
    if (WDX || !S.catalog || S.catalog.failed) return WDX;
    const C = S.catalog, byId = new Map(), byCat = {}, fits = {};
    for (const e of C.items) {
      const p = e.t ? null : C.labels?.[e.id], g = /^garment_s01_([a-z]+)_/.exec(e.n || '');
      e.name = wdName(e, C.types);
      e.lp = p;                                       // the readable name's parts, for the numbers and the order
      e.anon = p ? p[4] === 'kind' : !e.t && !e.n;    // only its kind is known: listed after the named ones, with its hash
      e.sub = p ? (e.anon ? '0x' + e.id.toUpperCase() : gnDetail(p)) : e.t && e.n ? e.n : e.t ? '0x' + e.id.toUpperCase() : '';   // several Golf Clubs: the hash tells them apart
      e.text = `${e.name} ${e.sub} ${g ? C.types[g[1]] || '' : ''} ${e.n || ''} ${e.id} 0x${e.id}`.toLowerCase();
      byId.set(e.id, e);
      (byCat[e.cat] ||= []).push(e);
      for (const g2 of e.g || []) (fits[g2] ||= []).push(e);
    }
    const rank = e => e.k === 'weapon_kit' ? (e.b ? 0 : 1) : e.k === 'camo' ? 2 : e.k === 'finish' ? 3 : 4;
    const anon = e => e.anon ? 1 : 0;                // items known only by their kind go after the named ones
    const num = (e, i) => e.lp?.[i] ?? -1;            // style, colour and variant as numbers: 2 before 12
    for (const l of Object.values(byCat)) l.sort((a, b) => anon(a) - anon(b) || a.name.localeCompare(b.name) || num(a, 1) - num(b, 1) || num(a, 2) - num(b, 2)
      || num(a, 3) - num(b, 3) || a.sub.localeCompare(b.sub) || a.id.localeCompare(b.id));
    for (const l of Object.values(fits)) l.sort((a, b) => rank(a) - rank(b) || anon(a) - anon(b) || a.name.localeCompare(b.name) || a.id.localeCompare(b.id));
    return (WDX = {byId, byCat, fits, guns: C.guns, max: C.itemMax, limit: C.itemLimit});
  }
  // what a character has (GET /api/items), with sets for the lookups
  function wdChar(file, who) {
    const c = (S.items[file]?.characters || []).find(x => x.key === who);
    if (c && !c._have) c._have = new Set(c.have || []);
    return c;
  }
  const wdPicks = (file, who) => Object.values(draftOf(file).items || {}).filter(p => p.owner === who);
  // everything picked in the section for a character: its items and its saved outfits
  const wdPickCount = (file, who) => wdPicks(file, who).length + ofPicks(file, who).length;
  const wdCount = items => Object.keys(items || {}).length;
  const rmCount = r => Object.keys(r || {}).length;                 // shop cosmetics staged for removal (removeItems draft)
  const fiCount = f => (Array.isArray(f) ? f.length : 0);           // characters whose inventory is staged for repair (fixInventory draft)
  // guns that will be there after the edit: owned, picked here as weapons, or picked on the Ammo tab
  function wdGuns(file, who) {
    const c = wdChar(file, who), out = new Set(Object.keys(c?.guns || {}));
    for (const p of wdPicks(file, who)) if (WDX.byId.get(p.item)?.k === 'weapon') out.add(p.item);
    for (const id of gunPicksOf(draftOf(file).guns, who)) out.add(id);
    return out;
  }
  // gear one gun can still take: its parts, camos, finishes and editions; the base kit only while the gun lacks one
  function wdGear(file, who, gun) {
    const c = wdChar(file, who), have = c?.guns?.[gun], rec = WDX.guns[gun] || {};
    const factory = new Set((rec.p || []).map(p => p[0]));
    return (WDX.fits[gun] || []).filter(e => {
      if (!have) return !(e.b || factory.has(e.id));        // a gun being added comes with its kit and default parts
      if (e.k === 'weapon_kit') return e.b ? !have.base && !have.kits.includes(e.id) : !have.kits.includes(e.id);
      return !have.parts.includes(e.id) && !(!have.base && factory.has(e.id));
    });
  }
  // the items a category offers this character, without what it has already
  function wdOffered(file, who, cat, gun) {
    const c = wdChar(file, who), code = who === 'jason' ? 'J' : 'L';
    if (!c || c.problem) return [];
    if (cat === 'gear') return gun ? wdGear(file, who, gun) : [];
    if (cat === 'weapons') return (WDX.byCat.weapons || []).filter(e => !(e.id in (c.guns || {})) && !(c.ammoOnly || []).includes(e.id));
    return (WDX.byCat[cat] || []).filter(e => e.c.includes(code) && !c._have.has(e.id));
  }
  // a weapon variant: an edition, character or reward kit, not a gun's base kit. Most are only seen in edited saves, but
  // Save Garage adds them with the unlock state the game gives one you own, which Necrul tested on a PS5 (1.44.1)
  const wdVariant = e => e.k === 'weapon_kit' && !e.b;
  // what the list shows: the search, and with the filter on only items seen in a game-written save (and the variants)
  function wdFiltered(file, who, cat, gun) {
    const words = S.wd.q.toLowerCase().split(/\s+/).filter(Boolean);
    let list = wdOffered(file, who, cat, gun);
    if (cat === 'gear' && S.wd.partKind) list = list.filter(e => e.k === S.wd.partKind);
    if (S.wd.game) list = list.filter(e => e.tg[0] === 'game' || wdVariant(e));
    return words.length ? list.filter(e => words.every(w => e.text.includes(w))) : list;
  }

  // the rows and bytes the picks add, worked out as items.py lays them out (to within a few bytes a row)
  function wdEstimate(file, who) {
    const c = wdChar(file, who), R = S.items[file];
    const out = {rows: 0, bytes: 0, picks: 0};
    if (!c || c.problem || !R?.guidDigits) return out;
    const picks = wdPicks(file, who).map(p => ({p, e: WDX.byId.get(p.item)})).filter(x => x.e)
      .sort((a, b) => (WD_ORDER[a.e.k] ?? 3) - (WD_ORDER[b.e.k] ?? 3));
    const dg = id => String(parseInt(id, 16)).length, n = {...c.rows}, D = c.indexDigits || {};
    let parents = c.parents;
    const entry = li => String(((n[li]++) * 16) | li).length;
    const row = (li, item, slot, pd, eq = false, qty = 1) => { out.rows++; out.bytes += R.guidDigits + pd + dg(item) + dg(slot) + String(qty).length + (eq ? 4 : 5) + entry(li) + (li === 4 ? 9 : 7); };
    const parent = () => { out.bytes += R.guidDigits + 1; return String(parents++).length; };   // a new ParentGuids entry, and its index's digits
    const guns = {};
    for (const [w, h] of Object.entries(c.guns || {})) guns[w] = {base: h.base, parts: new Set(h.parts), kits: new Set(h.kits), old: true};
    for (const w of gunPicksOf(draftOf(file).guns, who)) {   // picked on the Ammo tab: guns.py adds or copies it with its kit and parts
      const g = WDX.guns[w];
      if (g && !guns[w]) guns[w] = {base: !!g.kit, parts: new Set(g.p.map(x => x[0])), kits: new Set(g.kit ? [g.kit] : [])};
    }
    for (const {e} of picks) {
      const g = WDX.guns[e.id];
      if (e.k === 'weapon') {
        if (guns[e.id]) continue;
        out.picks++; out.rows++;
        out.bytes += R.guidDigits + (D.container || 2) + dg(e.id) + dg(g.u ? '1d2757a5' : '7a78c04d') + 57 + entry(3);   // 14 columns, the Items entry
        const G = guns[e.id] = {base: false, parts: new Set(), kits: new Set()};
        if (g.kit) {
          const pk = parent();
          row(1, g.kit, g.ks, pk, true);
          G.base = true; G.kits.add(g.kit);
          if (g.p.length) { const pp = parent(); for (const [x, sl] of g.p) { row(1, x, sl, pp, true); G.parts.add(x); } }
        }
        if (g.ammo) row(1, g.ammo[0], 'b0117842', D.root || 1, false, g.ammo[1]);
        out.bytes += (g.u ? 0 : 23) + 13;                   // the history entry, the compendium entry
      }
    }
    for (const {p, e} of picks) {
      if (e.k === 'weapon') continue;
      out.picks++;
      if (e.k === 'weapon_kit' || WD_PART.includes(e.k)) {
        const G = guns[p.gun];
        if (!G) continue;
        const slot = e.gs?.[p.gun] || e.s, pd = String(c.parents).length;
        if (e.k === 'weapon_kit') {
          if (G.kits.has(e.id) || (e.b && G.base)) { out.picks--; continue; }
          row(1, e.id, slot, pd, false); G.kits.add(e.id);
          if (e.b) { G.base = true; const rec = WDX.guns[p.gun]; if (rec?.p?.length) { const pp = parent(); for (const [x, sl] of rec.p) { row(1, x, sl, pp, true); G.parts.add(x); } } }
          else out.bytes += 13;
        } else {
          if (G.parts.has(e.id)) { out.picks--; continue; }
          if (!G.base) continue;
          row(1, e.id, slot, pd); G.parts.add(e.id);
        }
        continue;
      }
      row(e.l, e.id, e.s, (e.cat === 'phone' ? D.phone : D.wardrobe) || 1);
    }
    return out;
  }
  const kb = n => nf.format(n > 0 ? Math.max(1, Math.round(n / 1000)) : 0);
  const mb = n => (n / 1e6).toFixed(2);              // 2,080,000 bytes is 2.08 MB

  function wdToolsCount(s, who) {
    const R = S.items[s.file], d = draftOf(s.file);
    let avail = 0, staged = 0;
    const rem = R?.removable?.[who];
    if (rem?.count) avail++;
    if (Object.values(d.removeItems || {}).some(x => x.owner === who)) staged++;
    const v = R?.variantStates;
    if (v && !v.problem && (v.count || v.garments)) avail++;
    if (d.fixVariants) staged++;
    const inv = R?.invRepair?.characters?.find(x => x.key === who);
    if (inv && inv.state === 'repairable') avail++;
    if ((d.fixInventory || []).includes(who)) staged++;
    if (shCount(d.storyHair)) staged += shCount(d.storyHair);
    staged += (d.equip?.[who]?.equip?.length || 0) + (d.equip?.[who]?.unequip?.length || 0);
    return {avail, staged};
  }
  function wdSubTabs(s, gunsHere, sub) {
    const W = S.wd, who = W.who, X = WDX, d = draftOf(s.file);
    const styleAvail = [...WD_STYLE_SET].reduce((a, cat) => a + wdOffered(s.file, who, cat).length, 0);
    const styleStaged = wdPicks(s.file, who).filter(p => WD_STYLE_SET.has(X.byId.get(p.item)?.cat)).length;
    const wepAvail = wdOffered(s.file, who, 'weapons').length + gunsHere.reduce((a, g) => a + wdGear(s.file, who, g).length, 0);
    const wepStaged = wdPicks(s.file, who).filter(p => { const c = X.byId.get(p.item)?.cat; return c === 'weapons' || c === 'gear'; }).length;
    const outfitAvail = ofOpen(s.file, who).length;
    const outfitStaged = ofPicks(s.file, who).length + ofClears(s.file, who).length;
    const oc = ofChar(s.file, who), edCount = oc && !oc.problem && oc.inUse != null ? `${nf.format(oc.inUse)}/${nf.format(ofData(s.file)?.slots || 11)}` : '';
    const edStaged = Object.keys(d.outfitEditor?.[who]?.slots || {}).length;
    const tools = wdToolsCount(s, who);
    const tabs = [
      ['clothing', 'Clothing & style', 'shirt', nf.format(styleAvail), styleStaged],
      ['weapons', 'Weapons & gear', 'gun', nf.format(wepAvail), wepStaged],
      ['outfits', 'Saved outfits', 'hanger', nf.format(outfitAvail), outfitStaged],
      ['editor', 'Outfit editor', 'sliders', edCount, edStaged],
      ['tools', 'Tools & hair', 'wrench', tools.avail ? nf.format(tools.avail) : '', tools.staged],
    ];
    return `<nav class="ga-tabs wd-tabs" role="tablist" aria-label="Wardrobe sections">${tabs.map(([id, label, icon, count, staged]) => `
      <button type="button" class="ga-tab wd-tab${sub === id ? ' is-on' : ''}" role="tab" id="wd-tab-${id}" aria-selected="${sub === id}" aria-controls="wd-stage" tabindex="${sub === id ? 0 : -1}" data-act="wd-sub" data-sub="${id}">
        ${ic(icon)}<span class="ga-tab-lbl">${esc(label)}</span>${count ? `<span class="ga-tab-n" data-no-i18n>${esc(count)}</span>` : ''}
        ${staged ? `<span class="ga-tab-dot" title="${esc(T(`${staged} picked`))}" data-no-i18n>${nf.format(staged)}</span>` : ''}</button>`).join('')}</nav>`;
  }
  // The switches that let Add everything and Unlock all clothing for both take items they leave out by default (wdBulkOK):
  // [S.wd key and data-wd- attribute, label, the warning shown while it is on]
  const WD_BULK = [['story', 'Include story items', () => `Only if you’ve finished the story. ${WD_LEGEND.story}`],
                   ['watch', 'Include luxury watches', () => `Only if you’ve looted the gang hideouts’ watches. ${WD_LEGEND.watch}`]];
  function wdBulkBar(s, who) {
    const W = S.wd;
    return `<div class="wd-bulk-card"><div class="wd-bulk-row">
        <div class="row"><button class="btn small primary" data-act="wd-clothing">${ic('plus')}Unlock all clothing for both</button>
          <button class="btn small" data-act="wd-everything" data-who="${who}">${ic('plus')}${who === 'jason' ? 'Add everything for Jason' : 'Add everything for Lucia'}</button>
          <button class="btn small quiet" data-act="wd-clear-all" data-who="${who}" ${wdPickCount(s.file, who) ? '' : 'disabled'}>Clear all categories</button></div>
        <div class="wd-bulk-switches">${WD_BULK.map(([k, label]) => `<label class="toggle"><input type="checkbox" role="switch" data-wd-${k} ${W[k] ? 'checked' : ''}><span class="track" aria-hidden="true"></span> ${label}</label>`).join('')}</div></div>
      <p class="note">Add everything picks every item in every category except hair, makeup and tattoos (the game’s shops manage those), plus every part for the guns the character has or gets. Unlock all clothing picks every garment for Lucia and for Jason, nothing else; Saved outfits has the outfits. Both leave out story items unless you include them. A mission can get stuck when you already own its outfit: after every garment was added in Chapter 4, the first Chapter 5 mission’s wardrobe step wouldn’t open.</p>
      ${WD_BULK.filter(([k]) => W[k]).map(([, , warn]) => `<div class="callout danger">${warn()}</div>`).join('')}</div>`;
  }
  function wdClothingStage(s, gunsHere) {
    const W = S.wd, who = W.who, X = WDX, catNow = wdActiveCat();
    const catLabel = id => (WD_CATS.find(c => c[0] === id) || [id, id])[1];
    const picked = cat => wdPicks(s.file, who).filter(p => X.byId.get(p.item)?.cat === cat).length;
    const cats = WD_STYLE_GROUPS.map(([groupName, ids, salon]) => {
      const items = ids.map(id => {
        const n = wdOffered(s.file, who, id).length, p = picked(id);
        return `<li><button class="wd-cat${salon ? ' is-salon' : ''}" data-act="wd-cat" data-cat="${id}" aria-pressed="${catNow === id}">
          <span class="wd-cat-l">${ic(WD_CAT_ICON[id] || 'shirt')}<span class="nm">${esc(catLabel(id))}</span></span>
          <span class="n fig">${p ? `<b>${nf.format(p)}</b> / ` : ''}${nf.format(n)}</span></button></li>`;
      }).join('');
      return `<li class="wd-group${salon ? ' is-salon' : ''}" aria-hidden="true">${esc(groupName)}</li>${items}`;
    }).join('');
    return wdBulkBar(s, who) + `<div class="wd-layout"><nav aria-label="Categories"><ul class="wd-cats">${cats}</ul></nav>
        <div class="wd-main" id="wd-main">${wdMain(s, gunsHere)}</div></div>
      <dl class="wd-legend">${Object.keys(WD_TAG).map(t => `<div><dt>${wdTag(t)}</dt><dd>${WD_LEGEND[t]}</dd></div>`).join('')}</dl>`;
  }
  function wdWeaponsStage(s, gunsHere) {
    const W = S.wd, who = W.who, X = WDX, mode = W.gearCat === 'gear' ? 'gear' : 'weapons';
    const wepN = wdOffered(s.file, who, 'weapons').length;
    const gearN = gunsHere.reduce((a, g) => a + wdGear(s.file, who, g).length, 0);
    const wepP = wdPicks(s.file, who).filter(p => X.byId.get(p.item)?.cat === 'weapons').length;
    const gearP = wdPicks(s.file, who).filter(p => X.byId.get(p.item)?.cat === 'gear').length;
    const switcher = `<div class="wd-mode-bar" role="group" aria-label="Categories">
      <button type="button" class="ga-pill${mode === 'weapons' ? ' is-on' : ''}" data-act="wd-gearcat" data-cat="weapons" aria-pressed="${mode === 'weapons'}">${ic('gun')}<span>Weapons</span><span class="n" data-no-i18n>${wepP ? `<b>${nf.format(wepP)}</b> / ` : ''}${nf.format(wepN)}</span></button>
      <button type="button" class="ga-pill${mode === 'gear' ? ' is-on' : ''}" data-act="wd-gearcat" data-cat="gear" aria-pressed="${mode === 'gear'}">${ic('wrench')}<span>Weapon parts</span><span class="n" data-no-i18n>${gearP ? `<b>${nf.format(gearP)}</b> / ` : ''}${nf.format(gearN)}</span></button></div>`;
    return `${switcher}<div class="wd-main" id="wd-main">${wdMain(s, gunsHere)}</div>
      <dl class="wd-legend">${Object.keys(WD_TAG).map(t => `<div><dt>${wdTag(t)}</dt><dd>${WD_LEGEND[t]}</dd></div>`).join('')}</dl>`;
  }
  function wdToolsStage(s, who) {
    const fixes = [wdRemoveShops(s, who), wdFixVariants(s), wdFixInventory(s, who)].filter(Boolean).join('');
    return `<div class="wd-tools-grid">
      <section class="group wd-tool-sec">${shBlock(s, true)}</section>
      <section class="group wd-tool-sec">${eqMain(s, who)}</section>
      ${fixes ? `<div class="wd-fixes-wrap">${fixes}</div>` : ''}</div>`;
  }
  function panelWardrobe(s) {
    const X = wdIndex(), R = S.items[s.file], W = S.wd;
    if (!X || !R) return loading('Reading this save…');
    const who = W.who, c = wdChar(s.file, who);
    const heroCard = k => {
      const ck = wdChar(s.file, k), n = wdPickCount(s.file, k);
      const slots = ck && !ck.problem ? (k === 'lucia' ? luciaSlots(s.file) : ck.items + wdEstimate(s.file, k).rows + consRows(s.file, 'jason') + missingAmmoRows(s.file, 'jason') + ofRows(s.file, 'jason')) : null;
      return `<button type="button" class="wd-who-card${who === k ? ' is-on' : ''} is-${k}" data-act="wd-who" data-who="${k}" aria-pressed="${who === k}">
        <img class="wd-who-bg" src="art/${k}-portrait-1200.webp" alt="" aria-hidden="true" decoding="async">
        <span class="wd-who-inner">
          <img class="wd-who-av" src="art/${k}-avatar-256.webp" alt="" width="48" height="48" decoding="async">
          <span class="wd-who-txt"><span class="wd-who-nm" data-no-i18n>${whoName(k)}</span>
            ${slots != null ? `<span class="wd-who-sub" data-no-i18n>${nf.format(slots)} / ${nf.format(X.max)}</span>` : ''}</span>
          ${n ? `<span class="m fig" data-no-i18n>${nf.format(n)}</span>` : ''}
        </span></button>`;
    };
    const head = `<div class="section-head"><h2>Wardrobe and gear</h2>${riskTag('caution')}
        <p>Adds clothing in every colour, piercings, phone mods, weapons, editions and weapon parts to Lucia’s or Jason’s inventory. It leaves out hair, makeup and tattoos, because the game’s own shops (barber, salon, tattoo parlour) manage those and filling them in breaks the shops — add those one at a time from their lists if you want them. Everything listed was seen in a save, most of it only in saves another tool had edited, so the game may drop some items. Nothing a character has already is added again, and nothing is worn or fitted: do that in the game. Tested on a PS5 for clothing: it shows in the wardrobe once the save loads. Not checked yet: the other items, and whether everything stays after the game saves and loads again.</p></div>
      <div class="wd-who wd-hero" role="group" aria-label="Whose inventory">${heroCard('lucia')}${heroCard('jason')}</div>`;
    if (!c || c.problem) return head + `<div class="callout danger">${esc(ERR['save_' + (c?.problem || 'items_layout')] || ERR.save_items_layout)}</div>` + wdFixInventory(s, who);
    const gunsHere = [...wdGuns(s.file, who)].filter(g => (X.fits[g] || []).length).sort((a, b) => (X.byId.get(a)?.name || a).localeCompare(X.byId.get(b)?.name || b));
    if (!gunsHere.includes(W.gun)) W.gun = gunsHere[0] || null;
    const sub = ['clothing', 'weapons', 'outfits', 'editor', 'tools'].includes(W.sub) ? W.sub : 'clothing';
    const stage = sub === 'weapons' ? wdWeaponsStage(s, gunsHere)
      : sub === 'outfits' ? `<div class="group wd-stage-card">${ofMain(s, who)}</div>`
      : sub === 'editor' ? `<div class="group wd-stage-card">${oeMain(s, who)}</div>`
      : sub === 'tools' ? wdToolsStage(s, who)
      : wdClothingStage(s, gunsHere);
    return head + `<div class="wd-sum" id="wd-sum" aria-live="polite">${wdSummary(s)}</div>`
      + wdSubTabs(s, gunsHere, sub)
      + `<div class="wd-stage" id="wd-stage" role="tabpanel" aria-labelledby="wd-tab-${sub}">${stage}</div>`;
  }

  // "Fix the inventory" (engine invrepair.py, staged as fixInventory, experimental): a character whose inventory breaks a
  // rule the game keeps, which closes Wardrobe and gear for them. Rows written twice exactly alike and Item list entries
  // listed twice are taken out, keeping the first; anything else is only named, as repairing it would mean guessing.
  const FI_PROBLEMS = [['duplicate_rows', 'Rows written twice, exactly alike: {0}.'], ['items_listed_twice', 'Item list entries listed twice: {0}.'],
                       ['guid_twice', 'Rows that differ but share one ID: {0}.'], ['parents_twice', 'IDs listed twice in the parent list: {0}.'],
                       ['items_missing', 'Rows the item list doesn’t list: {0}.'], ['items_unknown', 'Item list entries with no row: {0}.'],
                       ['parent_dangling', 'Rows whose parent is missing: {0}.'], ['parent_unused', 'Parent list entries with nothing under them: {0}.']];
  function wdFixInventory(s, who) {
    const R = S.items[s.file]?.invRepair?.characters?.find(x => x.key === who);
    if (!R || (R.state !== 'repairable' && R.state !== 'damaged')) return '';
    const d = draftOf(s.file), on = (d.fixInventory || []).includes(who);
    const list = FI_PROBLEMS.filter(([k]) => R.problems?.[k]).map(([k, t]) => `<li>${esc(t.replace('{0}', nf.format(R.problems[k])))}</li>`).join('');
    if (R.state === 'damaged') return `<div class="wd-foot wd-fixinv"><ul class="note">${list}</ul>
        <p class="note">These can’t be repaired safely, because each needs a guess about what the tool that wrote them meant. Restore a download from before that tool’s edit, if you have one.</p></div>`;
    return `<div class="wd-foot wd-fixinv"><ul class="note">${list}</ul><div class="row">
        <button class="btn${on ? ' quiet' : ''}" data-act="wd-fix-inventory" data-who="${who}" aria-pressed="${on}">${ic(on ? 'restore' : 'check')}${on ? 'Leave the inventory as it is' : 'Fix the inventory'}</button></div>
        <p class="note">This can be repaired safely: the first of each is kept and only the exact copies another tool wrote are taken out, nothing else. It is checked again after writing. The download stays in Earlier downloads, so restoring it undoes this. Once the fixed save is sent back and downloaded again, the rest of Wardrobe and gear opens for this character. ${riskTag('experimental')}</p></div>`;
  }
  // "Fix the hair, make-up and tattoo shops": when a save has been filled with the shop cosmetics (hair, make-up, nails,
  // grillz, tattoos) that break the barber, salon and tattoo parlour, offer to take them all back out (engine items.remove,
  // staged as a removeItems edit). Only shows for a character that has some. Buying them back is done in the game.
  const WD_REMOVE_LABELS = [['hair', 'hairstyles'], ['makeup', 'make-up'], ['nail_polish', 'nail polish'],
                            ['toenail_polish', 'toenail polish'], ['grillz', 'grillz'], ['tattoo', 'tattoos']];
  function wdRemoveShops(s, who) {
    const rem = S.items[s.file]?.removable?.[who];
    if (!rem || !rem.count) return '';
    const d = draftOf(s.file);
    const on = rem.items.every(i => d.removeItems[`${who}:${i}`]);
    const kinds = WD_REMOVE_LABELS.filter(([k]) => rem.byKind?.[k]).map(([k, label]) => `${nf.format(rem.byKind[k])} ${label}`).join(', ');
    return `<div class="wd-foot wd-fixshops"><div class="row">
        <button class="btn${on ? ' quiet' : ''}" data-act="wd-remove-shops" data-who="${who}">${ic(on ? 'restore' : 'refresh')}${on
          ? `Keep ${whoName(who)}’s hair, make-up and tattoos`
          : `Remove ${whoName(who)}’s hair, make-up and tattoos (${nf.format(rem.count)})`}</button></div>
        <p class="note">${whoName(who)} has ${esc(kinds)} in this save. A save filled with every hairstyle, make-up or tattoo (for example by “Add everything” in an older version) can stop the game’s barber, salon and tattoo shops working. This takes them all back out so the shops work again; buy the ones you want again in the game. ${riskTag('caution')}</p></div>`;
  }
  // "Make added weapon variants equippable": a weapon variant (an edition, character or reward kit) that Save Garage
  // 1.44.0 or earlier added shows under Progress > Weapons > Variants but the weapon locker won't equip it, because its
  // state in the save's unlock list stayed 0. This raises every owned variant to 15, the state the game gives one you
  // own (engine weaponunlocks.py, staged as fixVariants; PS5-confirmed by Necrul). Variants added now get it at once,
  // so this only shows for a save that has such variants. It covers both characters: the state is one per variant.
  // The same edit raises garments a character owns that are listed at state 0, which the wardrobe doesn't show (PR #100,
  // Flailes; the game writes 0 -> 15 when it hands one out), so it also shows for a save with only those.
  function wdFixVariants(s) {
    const v = S.items[s.file]?.variantStates, g = v?.garments || 0;     // garments: owned ones hidden at state 0 (PR #100)
    if (!v || v.problem || (!v.count && !g)) return '';
    const on = !!draftOf(s.file).fixVariants;
    const vNote = !v.count ? '' : `${esc(v.count === 1 ? 'One weapon variant in this save is in the inventory but still locked: it shows under Progress > Weapons > Variants, but the weapon locker won’t equip it.'
          : `${nf.format(v.count)} weapon variants in this save are in the inventory but still locked: they show under Progress > Weapons > Variants, but the weapon locker won’t equip them.`)}
        Older versions of Save Garage added variants this way. This gives each one the state the game gives a variant you own, for Lucia and Jason; variants added from now on get it straight away. Confirmed on a PS5 by Necrul. ${riskTag('tested')}`;
    const gNote = !g ? '' : `${esc(g === 1 ? 'One garment in this save is in the wardrobe list but at unlock state 0, which the game doesn’t show.'
          : `${nf.format(g)} garments in this save are in the wardrobe list but at unlock state 0, which the game doesn’t show.`)}
        This gives each one the state the game gives a garment it hands out, as any wardrobe edit now does. A contributor’s PS5 kept this for 138 garments; that they then show in the wardrobe isn’t confirmed yet.`;
    return `<div class="wd-foot wd-fixvariants"><div class="row">
        <button class="btn${on ? ' quiet' : ''}" data-act="wd-fix-variants" aria-pressed="${on}">${ic(on ? 'restore' : 'check')}${on
          ? (v.count ? 'Leave the weapon variants as they are' : 'Leave the garments as they are')
          : v.count ? `Make added weapon variants equippable (${nf.format(v.count)})` : `Show owned garments in the wardrobe (${nf.format(g)})`}</button></div>
        ${vNote ? `<p class="note">${vNote}</p>` : ''}${gNote ? `<p class="note">${gNote}</p>` : ''}</div>`;
  }
  // ---- Story hairstyles (Lucia) (engine/storyhair.py): one of Lucia's hairstyles from the story, which no barber sells,
  // given by swapping the hair kit in each of her looks in the save (her inventory and saved outfits stay as they are).
  // What she has now comes with GET /api/items (storyHair); the pick is d.storyHair = {lucia: {style: hex, colour:
  // 'story' | 'keep'}}, and no key while nothing is picked. Two styles are PS5-tested, the other seven not yet.
  const SH_COLOURS = [['story', 'Story dark colour'], ['keep', 'Keep her current colour']];
  function shCount(h) { return Object.values(h || {}).filter(v => v && v.style).length; }
  function shEdit(h) {
    return Object.fromEntries(Object.entries(h || {}).filter(([, v]) => v && v.style)
      .map(([w, v]) => [w, {style: v.style, colour: v.colour === 'keep' ? 'keep' : 'story'}]));
  }
  // a hair kit's name: a story style's, the server's (storyhair.name: hairdata.NAMES, the game's hair kits made
  // readable), the catalogue's (a barber style or colour), else its hash
  function shName(id, R) {
    if (!id) return '';
    const st = (R?.styles || []).find(x => x.id === id);
    if (st) return st.name;
    if (id === R?.storyColour) return 'Story dark';
    const c = (R?.characters || []).find(x => x.names?.[id]);
    return c?.names[id] || WDX?.byId.get(id)?.name || '0x' + id.toUpperCase();
  }
  // the review list's lines for the pick: the style, and the colour when it changes
  function shReview(h, file) {
    const R = S.items[file]?.storyHair;
    return Object.entries(shEdit(h)).flatMap(([w, v]) => {
      const c = R?.characters?.find(x => x.key === w);
      return [{label: `Story hairstyle (${whoName(w)})`, value: c ? shName(c.style, R) : '', newValue: shName(v.style, R) || v.style},
        ...(v.colour === 'story' && c?.colour !== R?.storyColour ? [{label: `Story hair colour (${whoName(w)})`, value: c ? shName(c.colour, R) : '', newValue: 'Story dark'}] : [])];
    });
  }
  function shBlock(s, standalone = false) {
    const R = S.items[s.file]?.storyHair, who = 'lucia';
    const head = `<div class="section-head"><h3>Story hairstyles (Lucia)</h3></div>`;
    const c = R?.characters?.find(x => x.key === who);
    const wrapCls = standalone ? 'wd-storyhair is-standalone' : 'wd-foot wd-storyhair';
    if (!c || c.problem) return `<div class="${wrapCls}">${head}<p class="note">${esc(ERR['save_' + (c?.problem || 'hair_layout')] || ERR.save_hair_layout)}</p></div>`;
    const pick = draftOf(s.file).storyHair?.[who], cur = pick?.style || '', col = pick?.colour === 'keep' ? 'keep' : 'story';
    const now = c.styles.length === 1 ? c.styles[0] : null;
    const row = (id, name, tag, sub) => `<li class="sh-card${cur === id ? ' on' : ''}"><label><input type="radio" name="sh-style" data-sh-style="${esc(id)}" ${cur === id ? 'checked' : ''}>
        <span class="wd-ic-badge sm is-hair" aria-hidden="true">${ic('scissors')}</span>
        <span class="txt"><span class="nm">${esc(name)}</span>${sub}</span>${tag ? `<span class="tags">${tag}</span>` : ''}</label></li>`;
    const opts = [row('', 'Keep her current hairstyle', '', `<span class="sub">${esc(shName(c.style, R))}</span>`),
      ...R.styles.map(x => row(x.id, x.name, riskTag(x.tested ? 'tested' : 'caution'), now === x.id ? '<span class="sub">She has this one now</span>' : ''))];
    const colours = SH_COLOURS.map(([k, label]) => `<label class="sh-colour-opt"><input type="radio" name="sh-colour" data-sh-colour="${k}" ${col === k ? 'checked' : ''} ${cur ? '' : 'disabled'}><span>${label}</span></label>`).join('');
    return `<div class="${wrapCls}">${head}
        <p class="note">Gives Lucia a hairstyle from the story, which the barber doesn’t sell. It is swapped in each of her looks in this save; her inventory and saved outfits stay as they are.</p>
        <p class="sh-now"><img class="sh-av" src="art/lucia-avatar-256.webp" alt="" width="24" height="24"><span>Her hairstyle now:</span> <b>${esc(shName(c.style, R))}</b></p>
        <ul class="sh-grid" aria-label="Story hairstyle">${opts.join('')}</ul>
        <fieldset class="sh-colour"><legend>Hair colour</legend>${colours}</fieldset>
        <p class="note">Changing hair at a salon later replaces it; you can put it back here.</p></div>`;
  }
  function onStoryHair(el) {
    const s = slotOf(S.slot);
    if (!s) return;
    const d = draftOf(s.file), cur = d.storyHair?.lucia;
    if (el.dataset.shStyle !== undefined) {
      if (el.dataset.shStyle) (d.storyHair ||= {}).lucia = {style: el.dataset.shStyle, colour: cur?.colour || 'story'};
      else if (d.storyHair) { delete d.storyHair.lucia; if (!shCount(d.storyHair)) delete d.storyHair; }
    } else if (cur) cur.colour = el.dataset.shColour === 'keep' ? 'keep' : 'story';
    const focus = el.dataset.shStyle !== undefined ? `[data-sh-style="${CSS.escape(el.dataset.shStyle)}"]` : `[data-sh-colour="${CSS.escape(el.dataset.shColour)}"]`;
    wdRender(true);
    $(focus)?.focus();
  }

  // ---- salon safety: the Hair, Makeup and Tattoos categories warn that several picks can stop the game's barber, salon
  // and tattoo shops working, and point to Story hairstyles and the Remove button. Hair picks are one per character per
  // edit (a new pick replaces the earlier one) unless S.wd.hairMulti, the override switch shown in the Hair category.
  const WD_SALON = new Set(['hair', 'cosmetics', 'tattoos']);
  function wdSalonWarn(cat, who) {
    if (!WD_SALON.has(cat)) return '';
    const multi = cat !== 'hair' ? '' : `<div>Only one hairstyle per character is picked in one edit: a new pick replaces the earlier one.</div>
        <label class="toggle small"><input type="checkbox" role="switch" data-wd-hairmulti ${S.wd.hairMulti ? 'checked' : ''}><span class="track" aria-hidden="true"></span> Let me pick more than one (the salon may stop working)</label>`;
    return `<div class="callout danger wd-salon"><div><strong>Picking more than one can stop the salon working.</strong></div>
        <div>A save with several hairstyles, make-up looks or tattoos added at once can stop the game’s barber, salon and tattoo shops working.</div>
        <div>For Lucia’s story hairstyles, use Story hairstyles (Lucia) under Tools &amp; hair.</div>
        <div>${who === 'jason' ? 'If a shop has stopped working, use “Remove Jason’s hair, make-up and tattoos” under Tools &amp; hair.' : 'If a shop has stopped working, use “Remove Lucia’s hair, make-up and tattoos” under Tools &amp; hair.'}</div>
        <div class="row"><button type="button" class="btn small quiet" data-act="wd-sub" data-sub="tools">${ic('wrench')}Tools &amp; hair</button></div>${multi}</div>`;
  }
  // the character's hair picks other than `keep` taken out (the one-per-edit limit); how many were
  function wdHairTrim(file, who, keep) {
    const d = draftOf(file);
    let n = 0;
    for (const [k, p] of Object.entries(d.items || {})) if (p.owner === who && p.item !== keep && WDX.byId.get(p.item)?.cat === 'hair') { delete d.items[k]; n++; }
    return n;
  }
  const wdTag = t => `<span class="wd-tag wd-tag--${t}">${WD_TAG[t]}</span>`;

  // live 4-tile capacity HUD: picked edits, inventory slots, outfit slots left, and save / Autosave size
  function wdSummary(s) {
    const who = S.wd.who, c = wdChar(s.file, who), X = WDX;
    if (!c || c.problem) return '';
    // the whole save's size and Lucia's slots count the Garage's picks too: they go in her inventory, and in the same file
    const e = wdEstimate(s.file, who), z = editSize(s.file), n = wdPickCount(s.file, who);
    const slots = who === 'lucia' ? luciaSlots(s.file) : c.items + e.rows + consRows(s.file, 'jason') + missingAmmoRows(s.file, 'jason') + ofRows(s.file, 'jason');
    const oc = ofChar(s.file, who), lim = ofLimit(s.file), projFree = oc && !oc.problem ? Math.max(0, Math.min(lim, ofLeft(s.file, who))) : null;
    const usedOutfits = projFree != null ? Math.max(0, lim - projFree) : null;
    const bar = (val, lim2, cls = '', soft = null) => {
      const pct = lim2 > 0 ? Math.min(100, Math.round(100 * val / lim2)) : 0;
      const tone = val > lim2 ? 'is-over' : (soft != null ? val > soft : pct >= 85) ? 'is-warn' : cls;
      return `<span class="ga-bar" aria-hidden="true"><span class="${tone}" style="width:${pct}%"></span></span>`;
    };
    const tiles = [
      `<span class="ga-stat${n ? ' is-active' : ''}"><span class="ga-stat-top"><span class="lbl">Picked</span><b class="fig" data-no-i18n>${nf.format(n)}</b></span>${bar(n ? 1 : 0, 1, 'is-gold')}<small>${z.add ? esc(`About ${kb(z.add)} KB more, ${mb(z.size)} MB in all`) : n ? esc(n === 1 ? '1 change not saved yet' : `${nf.format(n)} changes not saved yet`) : 'No changes yet'}</small></span>`,
      `<span class="ga-stat${slots > X.max ? ' is-over' : slots > X.limit ? ' is-active' : ''}"><span class="ga-stat-top"><span class="lbl">Inventory slots</span><b class="fig">${esc(`${nf.format(slots)} of ${nf.format(X.max)}`)}</b></span>${bar(slots, X.max, 'is-cool', X.limit)}<small>${esc(`${nf.format(Math.max(0, X.max - slots))} free`)}</small></span>`,
      projFree != null ? `<span class="ga-stat"><span class="ga-stat-top"><span class="lbl">Outfit slots left</span><b class="fig">${esc(`${nf.format(projFree)} of ${nf.format(lim)}`)}</b></span>${bar(usedOutfits, lim, 'is-cool')}<small>${esc(`${nf.format(usedOutfits)} of ${nf.format(lim)} used`)}</small></span>` : '',
      z.limit
        ? `<span class="ga-stat${z.size > z.limit ? ' is-over' : n ? ' is-active' : ''}"><span class="ga-stat-top"><span class="lbl">Size</span><b class="fig">${esc(`${mb(z.size)} / ${mb(z.limit)} MB`)}</b></span>${bar(z.size, z.limit)}<small>${z.add ? esc(`About ${kb(z.add)} KB more, ${mb(z.size)} MB in all`) : n ? esc(`${nf.format(n)} picked`) : esc(`The Autosave can hold at most ${mb(z.limit)} MB.`)}</small></span>`
        : `<span class="ga-stat"><span class="ga-stat-top"><span class="lbl">Size</span><b class="fig" data-no-i18n>${esc(`${mb(z.size)} MB`)}</b></span>${bar(z.add ? 1 : 0, 1, 'is-cool')}<small>${z.add ? esc(`About ${kb(z.add)} KB more, ${mb(z.size)} MB in all`) : 'No changes yet'}</small></span>`,
    ].filter(Boolean);
    const warn = [];
    if (z.limit && z.add && z.size > z.limit) warn.push(`<div class="callout danger">${esc(`The Autosave can hold at most ${mb(z.limit)} MB. That’s more than the Autosave can take. Pick fewer items, or add them to a manual save instead.`)}</div>${autosaveNote(s.file)}`);
    if (slots > X.max) warn.push(`<div class="callout danger">${esc(`More than Save Garage adds: at most ${nf.format(X.max)} slots. Pick fewer items.`)}</div>`);
    else if (slots > X.limit) warn.push(`<div class="callout">${esc(`More than the ${nf.format(X.limit)} slots most saves stay under. The game itself has saved ${nf.format(ITEM_SEEN)} for one character, and a ${nf.format(X.max)}-slot save loaded on a PS5 in a contributor’s test.`)}</div>`);
    return `<div class="wd-stats ga-hud">${tiles.join('')}</div>${warn.join('')}`;
  }

  // the category's tools and a page of its items (visual gun picker & part filters for Weapon parts; Grid/List for Weapons)
  function wdMain(s, gunsHere) {
    const W = S.wd, who = W.who, X = WDX, cat = wdActiveCat();
    gunsHere ||= [...wdGuns(s.file, who)].filter(g => (X.fits[g] || []).length).sort((a, b) => (X.byId.get(a)?.name || a).localeCompare(X.byId.get(b)?.name || b));
    if (cat === 'gear' && !gunsHere.length) return empty('This character has no guns yet. Pick some under Weapons first.', 'gun');
    if (cat === 'gear' && !gunsHere.includes(W.gun)) W.gun = gunsHere[0] || null;
    const list = wdFiltered(s.file, who, cat, W.gun), all = wdOffered(s.file, who, cat, W.gun);
    const key = e => wdKey(who, e.id, cat === 'gear' ? W.gun : e.k === 'weapon_kit' ? e.g?.[0] : '');
    const d = draftOf(s.file), c = wdChar(s.file, who);
    const owned = cat === 'gear' ? 0 : cat === 'weapons' ? Object.keys(c.guns || {}).filter(g => X.byId.has(g)).length
      : (X.byCat[cat] || []).filter(e => e.c.includes(who === 'jason' ? 'J' : 'L') && c._have.has(e.id)).length;
    const pickedHere = list.filter(e => d.items[key(e)]).length;

    let picker = '', partBar = '';
    if (cat === 'gear') {
      const gunCards = gunsHere.map(g => {
        const ge = X.byId.get(g), availN = wdGear(s.file, who, g).length;
        const pN = wdPicks(s.file, who).filter(x => x.gun === g).length;
        return `<button type="button" class="wd-gun-card${g === W.gun ? ' is-on' : ''}${pN ? ' has-picks' : ''}" data-act="wd-gun" data-gun="${esc(g)}" aria-pressed="${g === W.gun}">
          <span class="wd-gun-pic">${weaponPic(ge?.n, ge?.t || ge?.name)}</span>
          <span class="wd-gun-nm" data-no-i18n>${esc(ge?.name || g)}</span>
          <span class="wd-gun-n" data-no-i18n>${pN ? `<b>${nf.format(pN)}</b> / ` : ''}${nf.format(availN)}</span></button>`;
      }).join('');
      const selE = X.byId.get(W.gun), selArt = selE && weaponArt(selE.n, selE.t || selE.name);
      const selBanner = selE ? `<div class="wd-gun-banner">
        ${selArt ? `<button type="button" class="wd-gun-hero pic-btn" data-act="art-preview" data-kind="weapon" data-src="art/weapons/${esc(selArt[1])}" data-title="${esc(selE.name)}" aria-label="${esc(T(`Preview ${selE.name}`))}"><img src="art/weapons/${esc(selArt[1])}" width="${selArt[2]}" height="${selArt[3]}" alt="" decoding="async"></button>` : `<span class="wd-gun-hero is-fallback">${ic(weaponIcon(selE.n))}</span>`}
        <div class="wd-gun-banner-txt"><span class="nm" data-no-i18n>${esc(selE.name)}</span></div></div>` : '';
      picker = `<div class="wd-gun-picker"><div class="wd-gun-strip" role="group" aria-label="Select a gun">${gunCards}</div>${selBanner}</div>`;

      const pkCounts = {'': all.length, weapon_kit: 0, attachment: 0, camo: 0, finish: 0};
      for (const e of all) if (e.k in pkCounts) pkCounts[e.k]++;
      const pkDefs = [['', 'All'], ['weapon_kit', 'Weapon variants'], ['attachment', 'Attachments'], ['camo', 'Camos'], ['finish', 'Finishes']];
      const shownPk = pkDefs.filter(([k]) => k === '' || pkCounts[k] > 0);
      if (shownPk.length > 2) {
        const pk = W.partKind && pkCounts[W.partKind] ? W.partKind : '';
        partBar = `<div class="wd-part-pills" role="group" aria-label="Filter weapon parts">${shownPk.map(([k, lab]) => `
          <button type="button" class="ga-pill small${pk === k ? ' is-on' : ''}" data-act="wd-partkind" data-kind="${k}" aria-pressed="${pk === k}"><span>${lab}</span><span class="n" data-no-i18n>${nf.format(pkCounts[k])}</span></button>`).join('')}</div>`;
      }
    }

    const viewSwitch = cat === 'weapons' ? `<div class="ga-view" role="group" aria-label="View">
        <button type="button" class="ga-vbtn" data-act="wd-view" data-value="grid" aria-pressed="${W.view !== 'list'}">${ic('grid')}Grid</button>
        <button type="button" class="ga-vbtn" data-act="wd-view" data-value="list" aria-pressed="${W.view === 'list'}">${ic('list')}List</button></div>` : '';
    const tools = `${picker}${partBar}<div class="finder wd-tools"><span class="search">${ic('search')}<input type="search" placeholder="Search this category" aria-label="Search items" value="${esc(W.q)}" data-wd-q><kbd class="kbd" data-no-i18n aria-hidden="true">/</kbd></span>
      ${viewSwitch}
      <div class="row"><button class="btn small primary" data-act="wd-all" ${list.length && pickedHere < list.length && (cat !== 'hair' || W.hairMulti) ? '' : 'disabled'}>Add all in this category</button>
        <button class="btn small quiet" data-act="wd-none" ${pickedHere ? '' : 'disabled'}>Clear</button></div>
      <label class="toggle"><input type="checkbox" role="switch" data-wd-game ${W.game ? 'checked' : ''}><span class="track" aria-hidden="true"></span> Only items seen in a game-written save</label></div>
      ${cat === 'gear' && all.some(wdVariant) ? '<p class="note">Weapon variants are listed with this switch on too: they’re added already unlocked, so the weapon locker equips them (tested on a PS5 by Necrul).</p>' : ''}
      ${owned ? `<p class="note">${esc(`${nf.format(owned)} already in the inventory.`)}</p>` : ''}`;
    return wdSalonWarn(cat, who) + tools + `<div id="wd-items">${all.length ? wdList(s, list) : empty('Everything in this category is already in the inventory.', 'check')}</div>`;
  }
  // a page of the category's items that match the search (visual 2:1 studio card grid for Weapons, icon/art rows for clothing & parts)
  function wdList(s, list) {
    const W = S.wd, who = W.who, cat = wdActiveCat(), d = draftOf(s.file), ammoTab = new Set(gunPicksOf(d.guns, who));
    list ||= wdFiltered(s.file, who, cat, W.gun);
    if (!list.length) return `<div class="empty"><p>No items match. Clear the search.</p></div>`;
    const shown = list.slice(0, W.limit);
    const more = list.length > shown.length ? `<div class="more"><button class="btn small" data-act="wd-more">${esc(`Show more (${nf.format(list.length - shown.length)} left)`)}</button></div>` : '';
    const tagsOf = e => e.tg.map(t => t === 'story' && e.sn ? wdTag(t).replace('<span ', `<span title="${esc(e.sn)}" `) : wdTag(t)).join('');
    if (cat === 'weapons' && W.view !== 'list') {
      const cards = shown.map(e => {
        const on = !!d.items[wdKey(who, e.id, '')] || ammoTab.has(e.id), lock = ammoTab.has(e.id);
        const w = weaponArt(e.n, e.t);
        const media = w
          ? `<button type="button" class="wd-wcard-pic pic-btn" data-act="art-preview" data-kind="weapon" data-src="art/weapons/${esc(w[1])}" data-title="${esc(e.name)}" aria-label="${esc(T(`Preview ${e.name}`))}"><img src="art/weapons/${esc(w[1])}" width="${w[2]}" height="${w[3]}" alt="" loading="lazy" decoding="async"></button>`
          : `<span class="wd-wcard-pic is-fallback">${ic(wdItemIcon(e))}</span>`;
        return `<li class="wd-wcard${on ? ' on' : ''}${lock ? ' is-lock' : ''}">
          <div class="wd-wcard-media">${media}${w ? `<span class="wd-zoom-hint" aria-hidden="true">${ic('zoom')}</span>` : ''}</div>
          <label class="wd-wcard-body"><input type="checkbox" data-wd-item="${esc(e.id)}" data-wd-gun="" data-wd-kind="${esc(e.k)}" ${on ? 'checked' : ''} ${lock ? 'disabled' : ''}>
            <span class="txt"><span class="nm"${e.anon ? '' : ' data-no-i18n'}>${esc(e.name)}</span>
              ${e.sub ? `<span class="sub" data-no-i18n>${esc(e.sub)}</span>` : ''}${lock ? '<span class="sub">Picked on the Ammo tab</span>' : ''}</span>
            <span class="tags">${tagsOf(e)}</span></label></li>`;
      }).join('');
      return `<ul class="wd-wgrid">${cards}</ul>${more}`;
    }
    const anyArt = cat === 'weapons' || shown.some(e => e.k === 'weapon_kit' && weaponArt(e.n, e.t));
    const rows = shown.map(e => {
      const gun = cat === 'gear' ? W.gun : e.k === 'weapon_kit' ? e.g?.[0] : '';
      const on = !!d.items[wdKey(who, e.id, gun)] || (e.k === 'weapon' && ammoTab.has(e.id));
      const lock = e.k === 'weapon' && ammoTab.has(e.id);
      const name = e.k === 'weapon_kit' && e.b ? 'Standard kit, with its default parts' : e.name;
      const w = (e.k === 'weapon' || e.k === 'weapon_kit') ? weaponArt(e.n, e.t) : null;
      const thumb = w
        ? `<span class="pic"><img src="art/weapons/${esc(w[1])}" width="${w[2]}" height="${w[3]}" alt="" loading="lazy" decoding="async"></span>`
        : anyArt
          ? `<span class="pic is-ic"><span class="wd-ic-badge is-${esc(e.cat)}">${ic(wdItemIcon(e))}</span></span>`
          : `<span class="wd-ic-badge is-${esc(e.cat)}" aria-hidden="true">${ic(wdItemIcon(e))}</span>`;
      const zoom = w ? `<button type="button" class="pic-zoom wd-row-zoom" data-act="art-preview" data-kind="weapon" data-src="art/weapons/${esc(w[1])}" data-title="${esc(name)}" title="Preview" aria-label="${esc(T(`Preview ${name}`))}">${ic('zoom')}</button>` : '';
      const g3d = !w && (e.l === 4 || e.k === 'clothing' || e.k === 'piercing') ? gmLinkBtn(e.id, true) : '';
      const gNote = !w ? gmNote(e.id) : '';
      const inner = `<label><input type="checkbox" data-wd-item="${esc(e.id)}" data-wd-gun="${esc(gun || '')}" data-wd-kind="${esc(e.k)}" ${on ? 'checked' : ''} ${lock ? 'disabled' : ''}>
        ${thumb}<span class="txt"><span class="nm"${(e.k === 'weapon_kit' && e.b) || e.anon ? '' : ' data-no-i18n'}>${esc(name)}</span>${e.sub ? `<span class="sub"${e.lp && !e.anon ? '' : ' data-no-i18n'}>${esc(e.sub)}</span>` : ''}${gNote ? `<span class="sub wd-g-note">${esc(gNote)}</span>` : ''}${lock ? '<span class="sub">Picked on the Ammo tab</span>' : ''}</span>
        <span class="tags">${tagsOf(e)}</span></label>`;
      const action = zoom || g3d;
      return `<li class="${on ? 'on' : ''}${action ? ' has-zoom' : ''}">${action ? `<div class="wd-wrow">${inner}${action}</div>` : inner}</li>`;
    }).join('');
    return `<ul class="wd-list${anyArt ? ' with-pics' : ' with-icons'}">${rows}</ul>${more}`;
  }

  // a pick on or off; a part pulls in the gun's standard kit when the gun has none, and a gun taken out takes its parts along
  function wdSet(file, who, e, gun, on) {
    const d = draftOf(file), key = wdKey(who, e.id, gun);
    d.items ||= {};
    if (on) {
      d.items[key] = {owner: who, item: e.id, ...(gun ? {gun} : {})};
      const have = wdChar(file, who)?.guns?.[gun];
      if (WD_PART.includes(e.k) && have && !have.base) {
        const base = (WDX.fits[gun] || []).find(x => x.b);
        if (base) d.items[wdKey(who, base.id, gun)] = {owner: who, item: base.id, gun};
      }
      return;
    }
    delete d.items[key];
    const have = wdChar(file, who)?.guns;
    if (e.k === 'weapon' && !have?.[e.id]) for (const [k, p] of Object.entries(d.items)) if (p.owner === who && p.gun === e.id) delete d.items[k];
    if (e.k === 'weapon_kit' && e.b && have?.[gun] && !have[gun].base)
      for (const [k, p] of Object.entries(d.items)) if (p.owner === who && p.gun === gun && WD_PART.includes(WDX.byId.get(p.item)?.k)) delete d.items[k];
  }
  // what one category lists (one gun's gear), or every item of every category (gear for every gun the character has or gets)
  // Add everything skips the categories the game's own shops manage — hair (barber), makeup/nails/grillz (salon) and
  // tattoos (tattoo parlour). Dumping the whole catalogue of those into the save breaks those shops (you could no longer
  // change your hairstyle at a barber), so they stay out of the bulk button; add them one at a time if you want to.
  // Add everything and Unlock all clothing also leave out story items unless "Include story items" is on: a player who
  // added every garment in Chapter 4 found the first Chapter 5 mission stuck, its wardrobe step not opening while the
  // mission's outfits were already owned
  const WD_ADD_ALL_SKIP = new Set(['weapons', 'gear', 'hair', 'cosmetics', 'tattoos']);
  // The luxury watches (tag 'watch', issue #116) stay out too unless "Include luxury watches" is on: gang hideouts hand them
  // out, and a player who already owned every watch found a hideout's watch still not picked up in the save
  const wdBulkOK = e => (S.wd.story || !e.tg.includes('story')) && (S.wd.watch || !e.tg.includes('watch'));
  function wdAddAll(file, who, cat, gun) {
    if (cat === 'hair' && !S.wd.hairMulti) return;      // one hairstyle per character per edit (wdSalonWarn's switch)
    const add = (c, g, shown) => { for (const e of (shown ? wdFiltered : wdOffered)(file, who, c, g)) if (shown || wdBulkOK(e)) wdSet(file, who, e, c === 'gear' ? g : e.k === 'weapon_kit' ? e.g?.[0] : '', true); };
    if (cat !== 'all') { add(cat, gun, true); return; }
    add('weapons');
    for (const g of wdGuns(file, who)) add('gear', g);
    for (const [c] of WD_CATS) if (!WD_ADD_ALL_SKIP.has(c)) add(c);
  }
  // every garment the catalogue has for each character (the wardrobe list: clothing, accessories and the game's piercings; engine items.clothing_ids)
  // A garment is one inventory row, so the picks stop where the character's inventory would pass the slots most saves
  // stay under (WDX.limit, 4,095): on a nearly full save, for example a 100% save, everything that fits goes in, in
  // catalogue order (the long-known garments first, the ones confirmed later on a PS5 after them), and the toast says
  // how many were left out, instead of the whole edit being refused for going over the limit.
  function wdClothingSlots(file, who) {
    const c = wdChar(file, who);
    if (!c || c.problem) return null;
    return who === 'lucia' ? luciaSlots(file)
      : c.items + wdEstimate(file, who).rows + consRows(file, who) + missingAmmoRows(file, who) + ofRows(file, who);
  }
  function wdAddClothing(file) {
    let left = 0;
    for (const who of ['lucia', 'jason']) {
      const used = wdClothingSlots(file, who);   // null: the inventory's size isn't known, so no cap (as before)
      let room = used == null ? Infinity : Math.max(0, (WDX.limit ?? 4095) - used);
      const keys = new Set(wdPicks(file, who).map(p => p.item));
      for (const [c, , clothing] of WD_CATS)
        if (clothing || c === 'piercings') for (const e of wdOffered(file, who, c)) {
          if (e.l !== 4 || keys.has(e.id) || !wdBulkOK(e)) continue;
          if (room <= 0) { left++; continue; }
          wdSet(file, who, e, '', true); keys.add(e.id); room--;
        }
    }
    if (left) toast(`${nf.format(left)} garments didn’t fit: the inventory is nearly full, so Save Garage added as many as fit within ${nf.format(WDX.limit ?? 4095)} slots.`);
  }
  // re-render the section after a change of picks; a click on a single box only touches its row and the counts
  function wdRender(full) {
    const s = slotOf(S.slot);
    if (!s) return;
    if (full) { S.mainKey = ''; renderMain(); }
    else {
      const sum = $('#wd-sum');
      if (sum) sum.innerHTML = wdSummary(s);
      for (const b of $$('.wd-who .wd-who-card')) {
        const k = b.dataset.who, n = wdPickCount(s.file, k), inner = b.querySelector('.wd-who-inner'), m = inner?.querySelector('.m');
        if (n && !m && inner) inner.insertAdjacentHTML('beforeend', `<span class="m fig" data-no-i18n>${nf.format(n)}</span>`);
        else if (m) { if (n) m.textContent = nf.format(n); else m.remove(); }
        const sub = inner?.querySelector('.wd-who-sub'), ck = wdChar(s.file, k);
        if (sub && ck && !ck.problem && WDX) {
          const sl = k === 'lucia' ? luciaSlots(s.file) : ck.items + wdEstimate(s.file, k).rows + consRows(s.file, 'jason') + missingAmmoRows(s.file, 'jason') + ofRows(s.file, 'jason');
          sub.textContent = `${nf.format(sl)} / ${nf.format(WDX.max)}`;
        }
      }
      const tabsEl = $('.wd-tabs');
      if (tabsEl && WDX) {
        const who = S.wd.who, gunsHere = [...wdGuns(s.file, who)].filter(g => (WDX.fits[g] || []).length);
        const sub = ['clothing', 'weapons', 'outfits', 'editor', 'tools'].includes(S.wd.sub) ? S.wd.sub : 'clothing';
        tabsEl.outerHTML = wdSubTabs(s, gunsHere, sub);
      }
    }
    renderPending(); renderCounts();
  }
  // Add all and Clear act on what the list shows; Clear all categories on every pick of the character
  function wdButtons(s) {
    const W = S.wd, cat = wdActiveCat(), d = draftOf(s.file), list = wdFiltered(s.file, W.who, cat, W.gun);
    const k = list.filter(x => d.items[wdKey(W.who, x.id, cat === 'gear' ? W.gun : x.k === 'weapon_kit' ? x.g?.[0] : '')]).length;
    const all = $('[data-act="wd-all"]'), none = $('[data-act="wd-none"]'), clear = $('[data-act="wd-clear-all"]');
    if (all) all.disabled = !list.length || k >= list.length || (cat === 'hair' && !W.hairMulti);
    if (none) none.disabled = !k;
    if (clear) clear.disabled = !wdPickCount(s.file, W.who);
  }
  function onWardrobe(el) {
    const s = slotOf(S.slot), e = WDX?.byId.get(el.dataset.wdItem);
    if (!s || !e) return;
    if (e.cat === 'hair' && el.checked && !S.wd.hairMulti && wdHairTrim(s.file, S.wd.who, e.id)) {   // one hairstyle per character per edit
      wdSet(s.file, S.wd.who, e, '', true);
      toast('Only one hairstyle per character in one edit, so the new pick replaces the earlier one.');
      wdRender(true);
      return;
    }
    wdSet(s.file, S.wd.who, e, el.dataset.wdGun || '', el.checked);
    el.closest('li')?.classList.toggle('on', el.checked);
    const auto = WD_PART.includes(e.k) && el.checked && wdChar(s.file, S.wd.who)?.guns?.[el.dataset.wdGun] && !wdChar(s.file, S.wd.who).guns[el.dataset.wdGun].base;
    const unpick = !el.checked && e.k === 'weapon_kit' && e.b;
    const full = auto || unpick || e.k === 'weapon';   // a gun in or out changes what Weapon parts offers
    wdRender(full);
    if (full) return;
    for (const b of $$('.wd-cat')) {                // the picked counts beside the categories
      const cat = b.dataset.cat, n = b.querySelector('.n');
      if (!n) continue;
      const p = wdPicks(s.file, S.wd.who).filter(x => WDX.byId.get(x.item)?.cat === cat).length;
      const total = cat === 'gear' || WD_MORE.some(m => m.id === cat) ? null : wdOffered(s.file, S.wd.who, cat).length;
      if (total != null) n.innerHTML = `${p ? `<b>${nf.format(p)}</b> / ` : ''}${nf.format(total)}`;
    }
    for (const b of $$('.wd-gun-card')) {
      const g = b.dataset.gun, n = b.querySelector('.wd-gun-n');
      if (!g || !n) continue;
      const pN = wdPicks(s.file, S.wd.who).filter(x => x.gun === g).length;
      b.classList.toggle('has-picks', pN > 0);
      n.innerHTML = `${pN ? `<b>${nf.format(pN)}</b> / ` : ''}${nf.format(wdGear(s.file, S.wd.who, g).length)}`;
    }
    for (const b of $$('.wd-mode-bar [data-act="wd-gearcat"]')) {
      const cat = b.dataset.cat, n = b.querySelector('.n');
      if (!n) continue;
      const p = wdPicks(s.file, S.wd.who).filter(x => WDX.byId.get(x.item)?.cat === cat).length;
      const tot = cat === 'gear' ? [...wdGuns(s.file, S.wd.who)].reduce((a, g) => a + wdGear(s.file, S.wd.who, g).length, 0) : wdOffered(s.file, S.wd.who, 'weapons').length;
      n.innerHTML = `${p ? `<b>${nf.format(p)}</b> / ` : ''}${nf.format(tot)}`;
    }
    wdButtons(s);
  }

  // ---- Equip item by hash (engine/equip.py, experimental): look a hash up for the character picked above (GET /api/equip),
  // see what equipping it would change, and stage the equip or unequip in d.equip[who]. Only the armour vest's slot is
  // verified against game-written saves; any other slot needs the box ticked (the engine refuses it otherwise)
  const EQ = {r: {}, busy: false, q: '', slot: {}};        // per-save lookup result: EQ.r[file] = {who, hash, item, preview, refused, error}; EQ.slot[hash] = its slot
  function eqForget(file) { if (file) delete EQ.r[file]; else { EQ.r = {}; EQ.q = ''; } }
  const eqErr = {bad_hash: 'That isn’t a hash: use 1 to 8 hexadecimal digits, such as 0xD63D6549.', unknown_item: 'Save Garage doesn’t know this item, so it won’t write it. Manual, unknown hashes are never written.',
    not_compatible: 'This item isn’t for this character.', not_owned: 'The character doesn’t have this item. Tick “Add it to the wardrobe if missing”.',
    unverified_slot: 'No game-written save shows this kind of item worn, so writing it is unverified. Tick the box to try it anyway.',
    no_wardrobe_row: 'The item isn’t in the wardrobe list at its own slot (a locker copy can’t be worn), so there is nothing to equip.', no_vest: 'There is no armour vest in the wardrobe to wear.',
    unknown_state: 'Garments in this slot are worn in states other than the usual one, and this save doesn’t show which one this item uses, so it won’t be written.',
    kept_elsewhere: 'In this save the game keeps what is worn at this slot outside the outfit (as it does for hats and glasses), so Equip item by hash won’t write it. Use a saved outfit and an in-game wardrobe instead.',
    same_slot: 'Two items for the same slot are staged; only one can be worn.',
    hides_outfit: 'On a PS5 this item made the game hide a whole saved outfit, and didn’t show when put on this way, so Save Garage won’t put it on.',
    equip_layout: 'This save’s wardrobe or worn outfit isn’t laid out the way Save Garage expects, so nothing can be equipped.', verify_failed: 'The change did not read back as planned, so nothing was written.'};
  function eqMain(s, who) {
    const r = EQ.r[s.file], d = draftOf(s.file).equip?.[who] || {}, mine = r && r.who === who ? r : null, it = mine?.item;
    const staged = [...(d.equip || []).map(h => ['Equip', h]), ...(d.unequip || []).map(h => ['Unequip', h])];
    const status = {worn: 'Worn', owned: 'In the wardrobe, not worn', not_owned: 'Not in the wardrobe', half: 'Half worn (one mark only)'};
    const locked = (d.equip?.length || 0) + (d.unequip?.length || 0) > 0;      // the options are part of what was checked when staging
    const itNote = it ? gmNote(it.hash) : '', it3d = it ? gmLinkBtn(it.hash, false) : '';
    const card = !it ? '' : `<div class="callout ${it.known && it.compatible ? '' : 'danger'}"><div class="eq-card-top"><p><b data-no-i18n>${esc(it.known ? it.label || it.name : it.label || 'Unknown item')}</b> <span class="fig" data-no-i18n>0x${esc(it.hash.toUpperCase())}</span>${it.known && it.label && it.name && it.name !== it.label ? ` <span class="note" data-no-i18n>${esc(it.name)}</span>` : ''}</p>${it3d}</div>
      ${itNote ? `<p class="note wd-g-note">${esc(itNote)}</p>` : ''}
      ${it.known ? `<ul class="note">
        <li>Slot: <span data-no-i18n>${esc((it.slotName || it.slot).replace(/^slotid_wardrobe_/, '').replace(/_/g, ' '))}</span></li>
        ${it.state !== undefined ? `<li>How it’s worn (StateName): ${it.state ? `<span class="fig" data-no-i18n>0x${esc(it.state.toUpperCase())}</span>, ` : 'unknown, '}${esc(it.stateWhy || '')}</li>` : ''}
        <li>For: ${it.who.map(w => whoName(w)).join(', ') || 'nobody'}${it.compatible ? '' : ` (not ${whoName(who)})`}</li>
        <li>${esc(status[it.status] || it.status)}${it.keptElsewhere ? ' (the game keeps this slot outside the outfit in this save: it can’t be changed here)' : ''}</li>
        ${it.wornOutfit?.saved ? `<li>${esc(whoName(who))} is wearing one of the saved outfits, so equipping or unequipping changes that saved outfit too.</li>` : ''}
        ${it.tags.includes('edited') ? '<li>Only seen in edited saves, never in a game-written one.</li>' : ''}
        <li>${it.verified ? 'Verified: ' + esc(it.evidence) : 'Unverified: no game-written save shows this slot worn. The worn marks are copied from the vest’s.'}</li>
        ${it.conflicts.rows.length || it.conflicts.kits.length ? `<li>Equipping takes off ${nf.format(new Set([...it.conflicts.rows, ...it.conflicts.kits]).size)} other item(s) at the same slot.</li>` : ''}</ul>` : `<p class="note">Not in the item catalogue.</p>`}
      ${mine.refused ? `<p class="note">Can’t be applied yet: ${esc(eqErr[mine.refused] || mine.refused)}</p>` : mine.preview?.length ? `<p class="note">Preview: ${mine.preview.map(p => esc(p.label)).join('; ')}</p>` : ''}</div>`;
    const err = mine?.error ? `<div class="callout danger">${esc(eqErr[mine.error] || 'Couldn’t look this up (' + mine.error + ').')}</div>` : '';
    return `<div class="section-head of-head"><h3>Equip item by hash</h3>${riskTag('experimental')}
        <p>Equips or unequips one wardrobe item for ${whoName(who)} by its hash, for items the in-game wardrobe doesn’t list (gloves, bags and so on). It writes the two marks the game writes for a worn garment, and only the armour vest’s are checked against game-written saves. In a PS5 test, Jason’s sports gloves 0xD63D6549 didn’t show when put on this way; they also hide any saved outfit that holds them, so they are refused. In another, Jason wore the Senator mask when the save loaded, but it was gone after the game saved and loaded again. Nothing is written until you save the changes.</p>
        <p class="note">Masks and some face items come off when the game saves and loads again; add the outfit with the mask to a car trunk, or wear it from the wardrobe.</p></div>
      <form class="row" data-eq-form><label class="vh" for="eq-hash">Item hash</label>
        <input id="eq-hash" class="in" inputmode="text" autocomplete="off" autocorrect="off" autocapitalize="none" spellcheck="false" enterkeyhint="search" placeholder="0xD63D6549" value="${esc(mine?.hash || '')}" data-eq-hash>
        <button class="btn small primary" type="submit" data-act="eq-look" ${EQ.busy ? 'disabled' : ''}>Look up</button></form>
      ${eqSearch(who)}
      <div class="row"><label><input type="checkbox" data-eq-opt="addIfMissing" ${d.addIfMissing ? 'checked' : ''} ${locked ? 'disabled aria-describedby="eq-locked"' : ''}> Add it to the wardrobe if missing</label>
        <label><input type="checkbox" data-eq-opt="acknowledgeUnverified" ${d.acknowledgeUnverified ? 'checked' : ''} ${locked ? 'disabled aria-describedby="eq-locked"' : ''}> I understand this slot is unverified</label></div>
      ${locked ? '<p class="note" id="eq-locked">These options were part of the check when you staged; clear staged to change them.</p>' : ''}
      ${err}${card}
      <div class="row of-acts"><button class="btn small primary" data-act="eq-equip" ${it && it.known && it.compatible ? '' : 'disabled'}>Equip</button>
        <button class="btn small" data-act="eq-unequip" ${it && it.known && it.compatible ? '' : 'disabled'}>Unequip</button>
        <button class="btn small quiet" data-act="eq-none" ${staged.length ? '' : 'disabled'}>Clear staged</button></div>
      ${staged.length ? `<p class="note">Staged: ${staged.map(([k, h]) => `${k} <span class="fig" data-no-i18n>0x${esc(h.toUpperCase())}</span>`).join(', ')}</p>` : ''}`;
  }
  // the catalogue search: garments for this character by name, type, category, slot or hash; Use looks one up
  function eqSearch(who) {
    const code = who === 'jason' ? 'J' : 'L', q = EQ.q.trim().toLowerCase();
    const found = q.length < 2 || !WDX ? [] : [...WDX.byId.values()].filter(e => e.l === 4 && e.c.includes(code)
      && (e.id.includes(q.replace(/^0x/, '')) || e.text.includes(q) || e.cat.includes(q) || slotHint(e).includes(q))).slice(0, 20);
    return `<search class="row"><label class="vh" for="eq-q">Search the catalogue</label><input id="eq-q" type="search" class="in" data-eq-q placeholder="Search the catalogue (name, type or hash)" value="${esc(EQ.q)}" autocomplete="off" autocorrect="off" autocapitalize="none" spellcheck="false"></search>
      ${found.length ? `<ul class="oe-found">${found.map(e => `<li><div class="oe-kit-row"><span class="wd-ic-badge sm is-${esc(e.cat)}" aria-hidden="true">${ic(wdItemIcon(e))}</span><div class="oe-kit-txt">${gnName(e.id, e.lp, e.name)}<span class="sub">${e.lp && !e.anon ? `<span>${esc(gnDetail(e.lp))}</span>` : ''}${oeHash(e.id)}</span></div></div>
          <div class="oe-found-acts">${gmLinkBtn(e.id, true)}<button type="button" class="btn small" data-act="eq-pick" data-id="${e.id}">Use</button></div></li>`).join('')}</ul>`
        : q.length >= 2 ? '<p class="note">Nothing in the catalogue matches.</p>' : ''}`;
  }
  async function eqLookup(s, who, hash, mode) {
    const d = draftOf(s.file).equip?.[who] || {};
    const q = `file=${encodeURIComponent(s.file)}&who=${who}&hash=${encodeURIComponent(hash)}${mode ? `&mode=${mode}&add=${d.addIfMissing ? 1 : 0}&ack=${d.acknowledgeUnverified ? 1 : 0}` : ''}`;
    EQ.busy = true;
    try { const r = await api('/api/equip?' + q); EQ.r[s.file] = {who, hash, item: r.item, preview: r.preview, refused: r.refused}; if (r.item?.slot) EQ.slot[r.item.hash] = r.item.slot; }
    catch (e) { EQ.r[s.file] = {who, hash, error: e.code || 'request_failed'}; }
    EQ.busy = false; wdRender(true);
  }
  // Equip / Unequip stage the change only once the engine's preview says it can be applied (nothing refused is ever
  // staged). Each is checked alone, so staging an equip replaces one already staged at the same slot (the engine would
  // refuse the pair: same_slot), at most 8 a list (the engine's limit), and the options lock while anything is staged
  async function onEquip(a, b) {
    const s = slotOf(S.slot); if (!s) return;
    const who = S.wd.who, d = draftOf(s.file); d.equip ||= {};
    const input = $('[data-eq-hash]'), typed = input ? input.value.trim() : '';
    if (a === 'eq-look') { if (typed) eqLookup(s, who, typed); return; }
    if (a === 'eq-pick') { eqLookup(s, who, b.dataset.id); return; }
    if (a === 'eq-none') { delete d.equip[who]; wdRender(true); return; }
    const r = EQ.r[s.file];
    if ((a === 'eq-equip' || a === 'eq-unequip') && r?.item?.known) {
      const h = r.item.hash, mode = a === 'eq-equip' ? 'equip' : 'unequip';
      await eqLookup(s, who, h, mode);
      const after = EQ.r[s.file];
      if (after?.refused || after?.error || !after?.preview?.length) return;      // refused (or nothing to do): shown, not staged
      const cur = d.equip[who] ||= {equip: [], unequip: [], addIfMissing: false, acknowledgeUnverified: false, takeOffKept: false};
      cur.equip = cur.equip.filter(x => x !== h); cur.unequip = cur.unequip.filter(x => x !== h);
      if (mode === 'equip') {
        const before = cur.equip.length;
        cur.equip = cur.equip.filter(x => !EQ.slot[x] || EQ.slot[x] !== r.item.slot);
        if (cur.equip.length < before) toast('Replaced the item staged for the same slot.');
      }
      if (cur[mode].length >= 8) { toast('At most 8 items to ' + mode + ' at a time. Save these first.'); wdRender(true); return; }
      cur[mode].push(h);
      wdRender(true);
    }
  }
  // ---- Custom Outfit Editor (engine/outfiteditor.py, experimental): a character's 11 saved-outfit slots and the outfit it
  // has on (GET /api/outfit-editor). Each slot can be set to a list of garments, a name label and the flag; the draft
  // keeps, per slot, the whole record it should become (d.outfitEditor[who].slots[slot] = {kits, label, flag} | null for
  // empty), always relative to the original save. Checks (POST /api/outfit-editor/check) say what the engine would refuse
  // and what it would write; a slot with a problem that isn't acknowledged makes Save edits fail with that reason and
  // nothing written (the engine refuses the whole edit). Undo steps back through this part's draft changes
  const OE = {data: {}, sel: {}, q: '', check: {}, hist: {}, busy: false, imported: ''};
  function oeForget(file) {                      // a new download (or a reload): the slots it read are another save's
    if (file) { delete OE.data[file]; delete OE.sel[file]; delete OE.check[file]; delete OE.hist[file]; }
    else { OE.data = {}; OE.sel = {}; OE.check = {}; OE.hist = {}; OE.q = ''; }
  }
  const oeErr = {not_compatible: 'A garment in it is for the other character.', unverified_garment: 'It holds a garment the game hasn’t written for this character and that isn’t in the catalogue, so Save Garage won’t write it.',
    hides_outfit: 'It holds a garment that made the game hide a whole outfit on a PS5. Remove it.', slot_clash: 'Two of its garments are for the same part of the body, which hides the outfit in the game. Keep one of them.',
    bad_state: 'A garment’s StateName is a value the game never writes.', bad_label: 'The name is a value the game has no text for.',
    unknown_state: 'A garment’s StateName (how it’s worn) isn’t one the game has used for it.', unknown_label: 'The name isn’t one of the game’s outfit names this save or the bundled outfits use.',
    unverified_flag: 'The flag has a value no game-written record shows here. Set it back to 0.', unnamed_outfit: 'An outfit with garments needs a name.', too_many_kits: 'Too many garments for one outfit.',
    outfits_layout: 'The saved outfits in this save aren’t laid out the way Save Garage expects.', bad_export: 'That isn’t an outfit exported by Save Garage.', not_offered: 'That isn’t an outfit slot.',
    bad_hash: 'That isn’t a valid hash.', bad_request: 'The outfit isn’t valid (each garment once, hashes in hex, no flag without garments).',
    slot_worn: 'That slot is the outfit the character is wearing; it can’t be edited here.'};
  async function oeLoad(file, force) {
    if (OE.data[file] && !force) return;
    OE.data[file] = {loading: true};
    try { OE.data[file] = await api('/api/outfit-editor?file=' + encodeURIComponent(file)); } catch (e) { OE.data[file] = {failed: e.code || 'request_failed'}; }
    wdRender(true);
  }
  const oeChar = (file, who) => OE.data[file]?.characters?.find(c => c.key === who);
  const oeDraft = (file, who) => { const d = draftOf(file); d.outfitEditor ||= {}; return d.outfitEditor[who] ||= {slots: {}}; };
  const oeOrig = (c, slot) => { const x = c.slots.find(z => z.slot === slot); return x.empty ? null : {kits: x.kits.map(k => [k.id, k.state]), label: x.label, flag: x.flag}; };
  // what a slot will hold: the draft's target when there is one, else the save's record
  const oeNow = (file, who, c, slot) => { const d = draftOf(file).outfitEditor?.[who]?.slots || {}; return slot in d ? d[slot] : oeOrig(c, slot); };
  const oeSame = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  function oeSet(file, who, slot, target) {
    const c = oeChar(file, who), dr = oeDraft(file, who);
    (OE.hist[file] ||= []).push(JSON.stringify(draftOf(file).outfitEditor || {}));
    if (target && !target.kits.length) target = {...target, flag: 0};          // a record without garments never has the flag
    if (oeSame(target, oeOrig(c, slot))) delete dr.slots[slot]; else dr.slots[slot] = target;
    delete OE.check[file];
  }
  function oeKitInfo(c, id) {                     // a garment's name and slot, from the save's data or the catalogue
    for (const x of [c.current, ...c.slots]) { const k = x?.kits?.find(z => z.id === id); if (k) return k; }
    const e = WDX?.byId?.get(id);
    return e ? {id, name: wdName(e, S.catalog.types), slotName: null, cat: e.cat, catalog: 'mine'} : {id, name: null};
  }
  // a word for a slot the catalogue's names and categories don't give: the gloves (filed under "bags", unnamed) sit at
  // joaat('slotid_wardrobe_gloves'), so searching "gloves" finds them
  const slotHint = e => e.s === 'f5da1b9e' ? 'gloves' : '';
  // a garment's words for search: its readable name, the numbers, its internal name and its hash
  const oeText = (id, p, name) => `${p?.[0] || ''} ${gnDetail(p)} ${name || ''} ${id} 0x${id}`.toLowerCase();
  // the hash, small and copyable (the same text Help's commands copy with)
  const oeHash = id => `<button type="button" class="oe-hash fig" data-act="oe-copy" data-hash="0x${esc(id.toUpperCase())}" title="Copy the hash" data-no-i18n>0x${esc(id.toUpperCase())}</button>`;
  // where a garment goes ("lower layer 02"), from its wardrobe slot's name or its category
  const oeWhere = k => (k.slotName || '').replace(/^slotid_wardrobe_/, '').replace(/_/g, ' ');
  // how a garment is worn (StateName): the states seen on it first, then the others, which the check flags as unverified
  function oeStatePick(c, k) {
    const seen = c.shown?.[k.id] || [], all = c.states || [], word = h => (all.find(s => s.hash === h)?.name || '0x' + h.toUpperCase()).replace(/_/g, ' ');
    const opt = h => `<option value="${h}" data-no-i18n ${h === k.state ? 'selected' : ''}>${esc(word(h))}</option>`, rest = all.map(s => s.hash).filter(h => !seen.includes(h));
    if (!seen.includes(k.state) && !rest.includes(k.state)) rest.unshift(k.state);
    return `<label class="ga-sel oe-state"><span>How it’s worn</span><select data-oe="state" data-id="${k.id}">${seen.length ? `<optgroup label="Seen on this garment">${seen.map(opt).join('')}</optgroup>` : ''}
      <optgroup label="Not seen on it (unverified)">${rest.map(opt).join('')}</optgroup></select></label>`;
  }
  // how a read-only garment is worn: its state's word, flagged when no record shows it on this garment
  function oeStateShown(c, k) {
    const w = c.states?.find(s => s.hash === k.state)?.name;
    return `<span class="oe-worn"><span class="lbl">Worn</span> <span class="ga-flag" data-no-i18n>${esc(w ? w.replace(/_/g, ' ') : '0x' + k.state.toUpperCase())}</span></span>`;
  }
  // one garment row: readable name first, then the numbers, where it goes and its hash; how it is worn; Remove
  function oeRow(c, k, edit) {
    const p = gnParts(k.id, k.labelParts), detail = gnDetail(p), where = oeWhere(k);
    const unseen = edit && c.shown?.[k.id] && !c.shown[k.id].includes(k.state);
    const flags = [k.owned === false ? '<span class="ga-flag">Not in the wardrobe</span>' : '', unseen ? '<span class="ga-flag warn">Unverified way of wearing it</span>' : '',
      !p && !k.name ? '<span class="ga-flag">Unknown to Save Garage</span>' : ''].join('');
    const note = gmNote(k.id), link3d = gmLinkBtn(k.id, true);
    return `<li class="oe-kit">
        <div class="oe-kit-row"><span class="wd-ic-badge sm" aria-hidden="true">${ic(wdGarmentIcon(k.id, k.cat, k.slotName))}</span>
        <div class="oe-kit-txt">${gnName(k.id, k.labelParts, k.name && !/^garment_/.test(k.name) ? k.name : null)}
          <span class="sub">${detail ? `<span>${esc(detail)}</span>` : ''}${where ? `<span data-no-i18n>${esc(where)}</span>` : ''}${oeHash(k.id)}</span>
          ${note ? `<span class="sub wd-g-note">${esc(note)}</span>` : ''}
          ${flags ? `<span class="ga-flags">${flags}</span>` : ''}</div></div>
        <div class="oe-kit-ctl">${link3d}${edit ? oeStatePick(c, k) + `<button type="button" class="btn small quiet oe-rm" data-act="oe-remove" data-id="${k.id}">${ic('minus')}<span>Remove</span></button>` : oeStateShown(c, k)}</div></li>`;
  }
  const oeSlotLabel = (c, sl, file, who) => {
    const t = oeNow(file, who, c, sl.slot), lab = t ? (c.labels.find(l => l.hash === t.label)?.name || (t.label === '00000000' ? '' : '0x' + t.label.toUpperCase())) : '';
    return {t, name: t ? lab || 'Outfit' : null, edited: sl.slot in (draftOf(file).outfitEditor?.[who]?.slots || {})};
  };
  // the slot picker: the outfit worn now, then the 11 outfit slots, each with its name and how many garments it holds
  function oePicker(s, who, c, sel) {
    const chip = (val, num, name, n, edited, extra = '') => `<li><button type="button" class="oe-chip${edited ? ' is-edited' : ''}" data-act="oe-pick" data-slot="${val}" aria-pressed="${sel === val}">
        <span class="oe-chip-n">${num}</span><span class="oe-chip-nm"${name && name.n ? ' data-no-i18n' : ''}>${name ? esc(name.n || name.t) : 'Empty'}</span>
        <span class="oe-chip-m">${n == null ? '' : `<span>${esc(n === 1 ? '1 garment' : `${nf.format(n)} garments`)}</span>`}${edited ? '<span class="ga-flag new">Edited</span>' : ''}${extra}</span></button></li>`;
    const cur = chip('current', 'Worn now', {t: 'Read only'}, c.current?.kits?.length ?? 0, false);
    return `<div class="oe-pick"><h4 id="oe-pick-h">Outfit slot</h4><ul class="oe-chips" role="group" aria-labelledby="oe-pick-h">${cur}${c.slots.map((sl, i) => {
      const x = oeSlotLabel(c, sl, s.file, who);
      return chip(sl.slot, esc(`Slot ${i + 1}`), x.t ? (x.name === 'Outfit' ? {t: 'Outfit'} : {n: x.name}) : null, x.t ? x.t.kits.length : null, x.edited);
    }).join('')}</ul></div>`;
  }
  // garments this character may get, matching the search: catalogue wardrobe items and garments the game has written for
  // this character (its records, the bundled outfits), by readable name, type, internal name or hash
  function oeFind(c, who, kits, q) {
    const words = q.split(/\s+/).filter(Boolean), code = who === 'jason' ? 'J' : 'L', have = new Set(kits.map(k => k[0])), out = [], seen = new Set();
    if (!words.length || q.length < 2 || !WDX) return out;
    const ok = text => words.every(w => text.includes(w.replace(/^0x/, '')) || text.includes(w));
    for (const id of Object.keys(c.shown || {})) {                       // the game wrote these for this character: no catalogue needed
      if (have.has(id)) continue;
      const e = WDX.byId.get(id), p = gnParts(id);
      if (ok(oeText(id, p, e?.n) + (e ? ' ' + e.text : ''))) { out.push({id, p, n: e?.n, seen: true}); seen.add(id); }
    }
    for (const e of WDX.byId.values()) {
      if (e.l !== 4 || !e.c.includes(code) || have.has(e.id) || seen.has(e.id)) continue;
      if (ok(e.text + ' ' + e.cat + ' ' + slotHint(e))) out.push({id: e.id, p: e.lp || (e.t ? [e.t, null, null, null, 'game'] : null), n: e.n, cat: e.cat});
    }
    return out.sort((a, b) => (a.p?.[4] === 'kind') - (b.p?.[4] === 'kind') || (a.p?.[0] || '').localeCompare(b.p?.[0] || '') || (a.p?.[1] ?? -1) - (b.p?.[1] ?? -1) || (a.p?.[2] ?? -1) - (b.p?.[2] ?? -1) || (a.p?.[3] ?? -1) - (b.p?.[3] ?? -1));
  }
  function oeMain(s, who) {
    const head = `<div class="section-head of-head oe-head"><h3>Outfit editor</h3>${riskTag('experimental')}
        <p>Edit ${whoName(who)}’s 11 saved-outfit slots: garments, name and flag. Wear an edited outfit by choosing it at a wardrobe in the game. Only garments, names and flags the game itself has written (or the item catalogue holds) are written. A garment that hid an outfit on a PS5, or two garments for the same part of the body, are refused, because one bad piece hides the whole outfit in the game.</p>
        <p class="oe-ps5">Outfits written by the contributor’s first version showed in a PS5 wardrobe and could be worn; this version hasn’t been tested on a PS5 yet.</p></div>`;
    const D_ = OE.data[s.file];
    if (!D_) { oeLoad(s.file); return head + '<div class="callout">Reading the outfits…</div>'; }
    if (D_.loading) return head + '<div class="callout">Reading the outfits…</div>';
    if (D_.failed) return head + `<div class="callout danger">${esc(ERR[D_.failed] || 'Couldn’t read the outfits (' + D_.failed + ').')}</div>`;
    const c = oeChar(s.file, who);
    if (!c || c.problem) return head + `<div class="callout danger">${esc(ERR.save_outfits_layout)}${c?.problemDetail ? `<br><span class="note" data-no-i18n>${esc(c.problemDetail)}</span>` : ''}</div>`;
    const sel = (OE.sel[s.file] ||= {})[who] || 'current', dr = draftOf(s.file).outfitEditor?.[who] || {slots: {}};
    const stMap = Object.fromEntries((c.states || []).map(x => [x.hash, x.name]));
    let body = '';
    if (sel === 'current') {
      const cur = c.current, empties = c.slots.filter(sl => sl.listed !== false && !oeNow(s.file, who, c, sl.slot));
      // also-worn items: the ones equip.py can take off (cur.takeOff) get Take off, a staged one Keep on (pull request #114)
      const eqd = draftOf(s.file).equip?.[who], takeable = new Set(cur.takeOff || []);
      const takingOff = new Set(eqd?.takeOffKept ? (eqd.unequip || []).filter(h => cur.wornElsewhere.includes(h)) : []);
      const full = (eqd?.unequip?.length || 0) >= 8;                 // the engine's limit for one character's unequips
      const all = cur.wornElsewhere.map(h => ({id: h, state: null, labelParts: gnParts(h), owned: true}));
      const elsewhere = all.filter(k => !takingOff.has(k.id));       // still worn after the save (the copy's hat and glasses)
      const curPreview = outfitPreviewHtml({who, title: `What ${whoName(who)} has on`, kits: cur.kits || [], extraProps: cur.wornElsewhere || [], stateMap: stMap});
      const weRow = k => { const id = esc(k.id), off = takingOff.has(k.id);
        return `<li class="oe-kit"><div class="oe-kit-row"><span class="wd-ic-badge sm" aria-hidden="true">${ic(wdGarmentIcon(k.id))}</span><div class="oe-kit-txt"><span id="oe-we-${id}">${gnName(k.id, k.labelParts)}</span><span class="sub">${gnDetail(k.labelParts) ? `<span>${esc(gnDetail(k.labelParts))}</span>` : ''}${oeHash(k.id)}</span>
            ${off ? '<span class="ga-flags"><span class="ga-flag warn">Comes off when you save</span></span>' : ''}</div></div>
          <div class="oe-kit-ctl">${gmLinkBtn(k.id, true)}${off ? `<button type="button" class="btn small quiet" id="oe-keep-${id}" aria-labelledby="oe-keep-${id} oe-we-${id}" data-act="oe-keepon" data-id="${id}">Keep on</button>`
            : takeable.has(k.id) ? `<button type="button" class="btn small quiet" id="oe-off-${id}" aria-labelledby="oe-off-${id} oe-we-${id}" data-act="oe-takeoff" data-id="${id}" ${full ? 'disabled aria-describedby="oe-off-full"' : ''}>Take off</button>` : ''}</div></li>`; };
      body = `<div class="oe-panel"><div class="oe-panel-head"><h4>What ${whoName(who)} has on</h4><span class="ga-flag">Read only</span></div>
        <p class="note">This is the outfit record the game wears now. It isn’t changed here: change what is worn under Equip item by hash, or save it as a new outfit and edit that.</p>
        ${curPreview}
        ${cur.kits.length ? `<ul class="oe-kits">${cur.kits.map(k => oeRow(c, k, false)).join('')}</ul>`
          : empty(`${whoName(who)}’s worn outfit record lists no garments in this save. The game may keep what is worn elsewhere (hats and glasses are listed below when it does).`, 'shirt')}
        ${all.length ? `<h5 class="oe-sub">Also worn, kept outside the outfit by the game (hats, glasses)</h5>
          ${takeable.size ? `<p class="note">${riskTag('tested')} Take off clears the item’s worn mark in the wardrobe. On a PS5, Lucia’s glasses came off with it and stayed off after the game saved and loaded again. A hat isn’t tested yet.</p>` : ''}
          <ul class="oe-kits">${all.map(weRow).join('')}</ul>
          ${full && takeable.size > takingOff.size ? '<p class="note" id="oe-off-full">At most 8 items come off in one save. Save these first, then take off the rest.</p>' : ''}` : ''}
        <div class="row oe-acts"><button class="btn small primary" data-act="oe-from-current" ${empties.length && cur.kits.length ? '' : 'disabled aria-describedby="oe-from-why"'}>${ic('plus')}Save as a new outfit</button>
          ${elsewhere.length ? '<label class="toggle"><input type="checkbox" role="switch" data-oe="with-props" checked><span class="track" aria-hidden="true"></span> with the hat and glasses</label>' : ''}
          ${!cur.kits.length ? '<span class="note" id="oe-from-why">Nothing to copy: no garments are listed.</span>' : empties.length ? '<span class="note">Copies it into the first empty outfit slot, where you can change it.</span>' : '<span class="note" id="oe-from-why">No empty outfit slot. Empty one first.</span>'}</div></div>`;
    } else {
      const t = oeNow(s.file, who, c, sel), kits = t ? t.kits : [], q = OE.q.trim().toLowerCase(), i = c.slots.findIndex(x => x.slot === sel);
      const all = oeFind(c, who, kits, q), found = all.slice(0, 12), hashy = /^(0x)?[0-9a-f]{1,8}$/i.test(OE.q.trim());
      const labels = c.labels.map(l => `<option value="${l.hash}" ${t && t.label === l.hash ? 'selected' : ''}>${esc(l.name || '0x' + l.hash.toUpperCase())}</option>`).join('');
      const others = c.slots.filter(sl => sl.slot !== sel && !oeNow(s.file, who, c, sl.slot));
      const saves = (S.state?.slots || []).filter(x => x.file !== s.file);
      const edited = sel in dr.slots, x = oeSlotLabel(c, c.slots[i], s.file, who);
      const slotKits = kits.map(([id, st]) => ({...oeKitInfo(c, id), state: st}));
      const rows = slotKits.map(k => oeRow(c, k, true)).join('');
      const oc = ofChar(s.file, who), heldId = oc?.outfitSlots?.find(sl => sl.slot === sel)?.has || null;
      const heldOutfit = heldId ? oc?.outfits?.find(o => o.id === heldId) : null;
      const slotArt = outfitArtFor({id: !edited && heldId ? heldId : null, who, slot: sel, slotNum: i + 1, title: x.name, variant: !edited ? heldOutfit?.variant : null});
      const slotExplorer = !edited && heldId ? gmOutfitLink(heldId, who) : null;
      const slotPhotoKey = !edited && heldId ? heldId : `${who}-slot-${i + 1}`;
      const slotPreview = slotKits.length || slotArt ? outfitPreviewHtml({who, title: x.name || `Slot ${i + 1}`, kits: slotKits, stateMap: stMap, art: slotArt, photoKey: slotPhotoKey, explorer: slotExplorer}) : '';
      body = `<div class="oe-panel"><div class="oe-panel-head"><h4>${esc(`Slot ${i + 1}`)}${x.t ? `: <span${x.name === 'Outfit' ? '' : ' data-no-i18n'}>${esc(x.name)}</span>` : ''}</h4>${edited ? '<span class="ga-flag new">Edited</span>' : ''}${x.t ? '' : '<span class="ga-flag">Empty</span>'}</div>
        ${c.slots[i].listed === false ? '<p class="note">The game doesn’t list this slot at the wardrobe, so an outfit in it doesn’t show.</p>' : ''}
        ${slotPreview}
        <div class="oe-meta"><label class="ga-sel oe-name"><span>Name</span><select data-oe="label"><option value="00000000" ${!t || t.label === '00000000' ? 'selected' : ''}>(none: empty slot)</option>${labels}</select></label>
          <label class="ga-sel oe-flag"><span>Flag</span><input type="number" class="in" inputmode="numeric" min="0" max="999" step="1" data-oe="flag" value="${t?.flag || 0}" aria-describedby="oe-flag-help" ${t?.kits?.length ? '' : 'disabled'}></label>
          <p class="note" id="oe-flag-help">The flag’s meaning is unknown; only 0, or the value the game already wrote for this outfit, is written.</p></div>
        <h5 class="oe-sub">${kits.length ? esc(kits.length === 1 ? '1 garment' : `${nf.format(kits.length)} garments`) : 'Garments'}</h5>
        ${kits.length ? `<ul class="oe-kits">${rows}</ul>` : empty('No garments in this slot yet. Search below to add some, or pick “Worn now” and save what is worn as a new outfit.', 'shirt')}
        <div class="oe-add"><h5 class="oe-sub" id="oe-add-h">Add a garment</h5>
          <search class="finder"><span class="search">${ic('search')}<input id="oe-q" type="search" class="in" data-oe="q" aria-labelledby="oe-add-h" placeholder="Search by name, type or hash" value="${esc(OE.q)}" autocomplete="off" autocorrect="off" autocapitalize="none" spellcheck="false" enterkeyhint="search"></span>
            ${hashy ? `<button class="btn small" type="button" data-act="oe-add-hash">${ic('plus')}Add this hash</button>` : ''}</search>
          ${found.length ? `<ul class="oe-found" aria-label="Matching garments">${found.map(f => `<li><div class="oe-kit-row"><span class="wd-ic-badge sm" aria-hidden="true">${ic(wdGarmentIcon(f.id, f.cat))}</span><div class="oe-kit-txt">${gnName(f.id, f.p, f.n)}<span class="sub">${gnDetail(f.p) ? `<span>${esc(gnDetail(f.p))}</span>` : ''}${f.seen ? '<span>worn by this character in a record</span>' : ''}${oeHash(f.id)}</span></div></div>
              <div class="oe-found-acts">${gmLinkBtn(f.id, true)}<button type="button" class="btn small" data-act="oe-add" data-id="${f.id}">${ic('plus')}<span>Add</span></button></div></li>`).join('')}</ul>${all.length > found.length ? `<p class="note">${esc(`${nf.format(all.length - found.length)} more match. Add a word to narrow it, such as a style number.`)}</p>` : ''}`
            : q.length >= 2 ? `<p class="note">${hashy ? 'Nothing listed matches. Add this hash to try it: the check says whether the game has written it for this character.' : 'Nothing matches. Try another word, such as “jeans”, “boots” or “cap”.'}</p>` : '<p class="note">Type at least two letters. Garments from the item catalogue and garments the game has written for this character are found.</p>'}</div>
        <div class="oe-tools"><button class="btn small" data-act="oe-clear" ${t ? '' : 'disabled'}>Empty this slot</button>
          <button class="btn small quiet" data-act="oe-restore" ${edited ? '' : 'disabled'}>${ic('restore')}Restore the original</button>
          ${others.length ? `<label class="ga-sel"><span>Duplicate to</span><select data-oe="dup"><option value="">…</option>${others.map(sl => `<option value="${sl.slot}">${esc(`Slot ${c.slots.indexOf(sl) + 1}`)}</option>`).join('')}</select></label>` : ''}
          ${saves.length ? `<label class="ga-sel"><span>Copy to save</span><select data-oe="copy"><option value="">…</option>${saves.map(z => `<option value="${esc(z.file)}">${esc(z.subtitle || z.inner || z.file)}</option>`).join('')}</select></label>` : ''}
          <button class="btn small quiet" data-act="oe-export" ${t ? '' : 'disabled'}>Export JSON</button>
          <label class="btn small quiet file-btn">Import JSON<input type="file" accept="application/json,.json" data-oe="import" class="vh"></label></div></div>`;
    }
    const ch = OE.check[s.file];
    const checkOut = !ch ? '' : ch.refused ? `<div class="callout danger">${esc(oeErr[ch.refused] || ch.refused)}${ch.detail ? ` <span class="note" data-no-i18n>${esc(ch.detail)}</span>` : ''}</div>`
      : `<div class="callout${Object.values(ch.problems?.[who] || {}).some(ps => ps.length) ? '' : ' info'}">${Object.entries(ch.problems?.[who] || {}).map(([sl, ps]) => ps.length ? `<p>${esc(`Slot ${c.slots.findIndex(z => z.slot === sl) + 1}`)}: ${ps.map(p => esc(oeErr[p] || p)).join(' ')}</p>` : '').join('')}
         <p class="note">Preview: ${(ch.preview || []).map(p => esc(p.label)).join('; ') || 'nothing to change'}</p></div>`;
    const n = Object.keys(dr.slots).length, undo = (OE.hist[s.file] || []).length;
    const status = n ? `${nf.format(n)} slot(s) edited, saved with “Save edits”.` : 'No slot edited yet. Pick a slot above and change its garments or name; the changes are listed here.';
    return head + oePicker(s, who, c, sel) + body + `
      <div class="oe-bar${n ? ' is-on' : ''}"><p class="oe-status" aria-live="polite">${esc(status)}</p>
        <div class="row"><button class="btn small primary" data-act="oe-check" ${n ? '' : 'disabled aria-describedby="oe-why"'}>${ic('check')}Check the changes</button>
          <button class="btn small quiet" data-act="oe-undo" ${undo ? '' : 'disabled aria-describedby="oe-why"'}>${ic('restore')}Undo</button>
          ${n && !ch ? '<span class="note">Check before saving: it shows what the game would refuse.</span>' : ''}${!n ? '<span class="note" id="oe-why">Nothing to check or undo yet.</span>' : ''}</div>
        <label class="toggle oe-ack"><input type="checkbox" role="switch" data-oe="ack" ${dr.acknowledgeUnverified ? 'checked' : ''}><span class="track" aria-hidden="true"></span> Write unverified states or names too (a way of wearing or a game title not yet seen on this garment or outfit)</label></div>${checkOut}`;
  }
  async function oeAddHash(s, who, slot, hash) {
    const c = oeChar(s.file, who);
    let st = null;
    try { const r = await api(`/api/equip?file=${encodeURIComponent(s.file)}&who=${who}&hash=${encodeURIComponent(hash)}`); st = r.item?.state; hash = r.item?.hash || hash; }
    catch (e) { toast(oeErr[e.code] || eqErr[e.code] || 'Couldn’t look that hash up.'); return; }
    const id = hash.replace(/^0x/i, '').toLowerCase().padStart(8, '0');
    const known = oeKitInfo(c, id);
    const seen = [c.current, ...c.slots].flatMap(x => x?.kits || []).find(k => k.id === id);
    const state = seen?.state || c.shown?.[id]?.[0] || st || '44e21c90';            // unknown: BASE, which the check flags as unverified
    const t = oeNow(s.file, who, c, slot) || {kits: [], label: c.labels.find(l => l.name === 'Outfit')?.hash || 'cbe62f7c', flag: 0};
    if (t.kits.some(k => k[0] === id)) return;
    oeSet(s.file, who, slot, {...t, kits: [...t.kits, [id, state]]});
    if (!known.name && !st) toast('Unknown hash: Save Garage won’t write a garment the game hasn’t written for this character.');
    wdRender(true);
  }
  async function onOutfitEditor(a, b) {
    const s = slotOf(S.slot); if (!s) return;
    const who = S.wd.who, c = oeChar(s.file, who); if (!c) return;
    const sel = OE.sel[s.file]?.[who] || 'current';
    if (a === 'oe-pick') { (OE.sel[s.file] ||= {})[who] = b.dataset.slot; OE.q = ''; wdRender(true); $(`[data-act="oe-pick"][data-slot="${b.dataset.slot}"]`)?.focus(); return; }
    if (a === 'oe-copy') {                                     // a garment's hash to the clipboard, as Help's commands
      const text = b.dataset.hash, done = () => toast('Copied.', 'ok');
      const select = () => { const r = document.createRange(); r.selectNodeContents(b); const x = getSelection(); x.removeAllRanges(); x.addRange(r);
        try { if (document.execCommand('copy')) done(); } catch { /* left selected */ } };
      if (navigator.clipboard?.writeText) navigator.clipboard.writeText(text).then(done, select); else select();
      return;
    }
    if (a === 'oe-check') {
      const edit = oeEdit(draftOf(s.file).outfitEditor);
      try { OE.check[s.file] = await api('/api/outfit-editor/check', {file: s.file, edit}); } catch (e) { OE.check[s.file] = {refused: e.code || 'request_failed'}; }
      wdRender(true); return;
    }
    if (a === 'oe-undo') { const h = OE.hist[s.file]; if (h?.length) { draftOf(s.file).outfitEditor = JSON.parse(h.pop()); delete OE.check[s.file]; } wdRender(true); return; }
    if (a === 'oe-from-current') {
      const empty = c.slots.find(sl => sl.listed !== false && !oeNow(s.file, who, c, sl.slot)); if (!empty) return;
      const takingOff = new Set(draftOf(s.file).equip?.[who]?.unequip || []);
      const props = ($('[data-oe="with-props"]')?.checked ? c.current.wornElsewhere : []).filter(h => !takingOff.has(h));
      const kits = c.current.kits.map(k => [k.id, k.state]);
      for (const h of props) {                                 // the game's own saved outfits hold the worn hat or glasses too
        try { const r = await api(`/api/equip?file=${encodeURIComponent(s.file)}&who=${who}&hash=${h}`); kits.push([h, r.item?.state || '44e21c90']); } catch { kits.push([h, '44e21c90']); }
      }
      oeSet(s.file, who, empty.slot, {kits, label: 'cbe62f7c', flag: 0});
      OE.sel[s.file][who] = empty.slot; wdRender(true); return;
    }
    // Take off an item the game keeps outside the outfit (an unequip with takeOffKept, equip.py), staged only once the
    // engine's preview says it applies, as Equip item by hash does; Keep on takes it out of the draft again
    if (a === 'oe-takeoff' || a === 'oe-keepon') {
      const h = b.dataset.id, d = draftOf(s.file); d.equip ||= {};
      if (a === 'oe-keepon') {
        const eq = d.equip[who];
        if (eq) { eq.unequip = eq.unequip.filter(x => x !== h); eq.takeOffKept = eq.unequip.some(x => c.current.wornElsewhere.includes(x));
          if (!eq.equip.length && !eq.unequip.length) delete d.equip[who]; }
        wdRender(true); $(`#oe-off-${h}`)?.focus(); return;
      }
      const eq = d.equip[who] ||= {equip: [], unequip: [], addIfMissing: false, acknowledgeUnverified: false, takeOffKept: false};
      if (eq.unequip.includes(h) || eq.unequip.length >= 8) return;
      let r;
      try { r = await api(`/api/equip?file=${encodeURIComponent(s.file)}&who=${who}&hash=${encodeURIComponent(h)}&mode=unequip&kept=1&add=${eq.addIfMissing ? 1 : 0}&ack=${eq.acknowledgeUnverified ? 1 : 0}`); }
      catch (e) { if (!eq.equip.length && !eq.unequip.length) delete d.equip[who]; toast('Couldn’t look this up (' + (e.code || 'request_failed') + ').', 'error'); return; }
      if (r.refused || !r.preview?.length) { if (!eq.equip.length && !eq.unequip.length) delete d.equip[who]; toast(eqErr[r.refused] || 'Couldn’t look this up (' + (r.refused || 'nothing_to_do') + ').', 'error'); return; }
      const now = d.equip[who] ||= {equip: [], unequip: [], addIfMissing: false, acknowledgeUnverified: false, takeOffKept: false};   // the draft after the wait
      if (!now.unequip.includes(h) && now.unequip.length < 8) now.unequip.push(h);
      now.takeOffKept = true;
      wdRender(true); $(`#oe-keep-${h}`)?.focus(); return;
    }
    if (sel === 'current') return;
    const t = oeNow(s.file, who, c, sel);
    if (a === 'oe-remove') { const kits = t.kits.filter(k => k[0] !== b.dataset.id); oeSet(s.file, who, sel, {...t, kits}); }
    else if (a === 'oe-add') { await oeAddHash(s, who, sel, b.dataset.id); return; }
    else if (a === 'oe-add-hash') { const v = $('[data-oe="q"]')?.value.trim(); if (v) await oeAddHash(s, who, sel, v); return; }
    else if (a === 'oe-clear') oeSet(s.file, who, sel, null);
    else if (a === 'oe-restore') { (OE.hist[s.file] ||= []).push(JSON.stringify(draftOf(s.file).outfitEditor || {})); delete oeDraft(s.file, who).slots[sel]; delete OE.check[s.file]; }
    else if (a === 'oe-export') {
      try {
        const x = sel in (draftOf(s.file).outfitEditor?.[who]?.slots || {}) ? null : await api(`/api/outfit-editor/export?file=${encodeURIComponent(s.file)}&who=${who}&slot=${sel}`);
        const data = x || {format: 'save-garage-outfit', version: 1, character: who, slot: sel, label: t.label, labelName: c.labels.find(l => l.hash === t.label)?.name || null, flag: t.flag, kits: t.kits};
        const link = document.createElement('a'); link.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], {type: 'application/json'}));
        link.download = `outfit-${who}-${sel}.json`; link.click(); setTimeout(() => URL.revokeObjectURL(link.href), 5000);
      } catch (e) { toast(oeErr[e.code] || 'Couldn’t export it.'); }
      return;
    }
    wdRender(true);
  }
  async function onOutfitEditorChange(el) {
    const s = slotOf(S.slot); if (!s) return;
    const who = S.wd.who, c = oeChar(s.file, who), k = el.dataset.oe, sel = OE.sel[s.file]?.[who] || 'current';
    if (k === 'slot') { (OE.sel[s.file] ||= {})[who] = el.value; OE.q = ''; wdRender(true); return; }
    if (k === 'q') return;                                     // typed: handled on input (oeSearch)
    if (k === 'ack') { oeDraft(s.file, who).acknowledgeUnverified = el.checked; delete OE.check[s.file]; return; }
    if (k === 'with-props' || !c || sel === 'current') return;
    const t = oeNow(s.file, who, c, sel) || {kits: [], label: '00000000', flag: 0};
    if (k === 'label') oeSet(s.file, who, sel, el.value === '00000000' && !t.kits.length ? null : {...t, label: el.value});
    else if (k === 'flag') { const f = Number(el.value); if (Number.isInteger(f) && f >= 0 && f <= 999) oeSet(s.file, who, sel, {...t, flag: f}); else wdRender(true); }
    else if (k === 'state') {
      oeSet(s.file, who, sel, {...t, kits: t.kits.map(([g, st]) => [g, g === el.dataset.id ? el.value : st])});
      wdRender(true); $(`[data-oe="state"][data-id="${el.dataset.id}"]`)?.focus(); return;
    }
    else if (k === 'dup' && el.value) { oeSet(s.file, who, el.value, t ? JSON.parse(JSON.stringify(t)) : null); OE.sel[s.file][who] = el.value; }
    else if (k === 'copy' && el.value) {
      const d2 = draftOf(el.value); d2.outfitEditor ||= {}; (d2.outfitEditor[who] ||= {slots: {}}).slots[sel] = t ? JSON.parse(JSON.stringify(t)) : null;
      toast('Copied into the other save’s draft, same slot. Check it there before saving.'); renderPending?.();
    } else if (k === 'import' && el.files?.[0]) {
      try {
        const r = await api('/api/outfit-editor/import', {data: JSON.parse(await el.files[0].text())});
        if (r.refused) toast(oeErr[r.refused] || r.refused);
        else if (r.character !== who) toast(`That outfit is ${whoName(r.character)}’s.`);
        else { oeSet(s.file, who, sel, r.target); toast('Imported into this slot. Check the changes before saving.'); }
      } catch (e) { toast(oeErr.bad_export); }
    }
    wdRender(true);
  }
  // ---- Saved outfits (engine/outfits.py): ready-made saved outfits copied into Lucia's and Jason's outfit slots (the
  // outfits of two finished saves from other players, and 18 of Lucia's and seven of Jason's tested on a PS5), and
  // clearing or replacing a slot already in use. A part of Wardrobe and gear (WD_MORE); GET /api/items carries what each character can take and
  // each outfit slot's occupancy ('outfits'). There are more outfits than slots, so an outfit goes into an empty outfit
  // slot (the engine picks which: the first in the save's order) or replaces the outfit in a slot the player picks. The
  // game lists 10 saved outfits a character though the save has 11 slots, so no more than 10 are ever filled ('limit';
  // a character's 'free' is the room left under it, 'over' when a save already has 11). The draft is
  // d.outfits[who] = [ids] to add, or {add: [ids], clear: [slot hexes], place: {id: slot hex}} once a slot is cleared or
  // replaced (ofPicks, ofClears, ofPlaces and ofSetDraft read and write it). Outfit and garment names are the game's,
  // kept as they are; a variant (hood up, hood down) is the page's own words
  const OF_KIT_BYTES = 73, OF_ROW_BYTES = 70;         // an outfit's garment in its record ({KitName, StateName} and a comma); a wardrobe row
  // the page's words for an outfit that shares its game name with another (outfitdata 'variant'), shown after the name
  const OF_VARIANT = {hood_up: '(hood up)', hood_down: '(hood down)', hi_vis_vest: '(hi-vis vest)', flight_attendant: '(flight attendant)',
    yellow_hi_vis: '(yellow hi-vis)', cream_suit: '(cream suit)', bandana: '(bandana)', chapter_2_jacket: '(Chapter 2 jacket)',
    cap_vest_jeans: '(cap, vest, jeans)', blacked_out: '(blacked-out biker)', hospital_gown: '(hospital gown)',
    waitress: '(waitress)', bunny_pyjamas: '(bunny pyjamas)'};
  const OF_DISCORD = 'https://discord.gg/7EMQKtMX48';   // the Save Garage Discord (README), whose outfit showcase shows every outfit
  const ofLimit = file => ofData(file)?.limit || 10;   // the most saved outfits the game lists a character
  const ofData = file => { const R = S.items[file]; return R && !R.failed ? R.outfits || null : null; };
  const ofChar = (file, who) => ofData(file)?.characters?.find(c => c.key === who) || null;
  // a saved outfit picked in an older version that this one no longer offers (1.48.0 took out Lucia's Officer XXX) stays
  // in the edits a save was saved with: once the list is known it is dropped from the draft, so it neither counts nor
  // goes with the next save (the engine leaves one out too, with a note)
  function ofPrune(file) {
    const d = S.drafts[file];
    if (!d?.outfits) return;
    for (const who of ['lucia', 'jason']) {
      const c = ofChar(file, who), x = ofWho(d.outfits[who]);
      if (!c || c.problem || !c.outfits?.length || !Array.isArray(x.add)) continue;
      const known = new Set(c.outfits.map(o => o.id));
      if (x.add.every(i => known.has(i))) continue;
      ofSetDraft(file, who, x.add.filter(i => known.has(i)), x.clear, x.place);
    }
  }
  // an outfit's garments can be added (the inventory read, or it holds no catalogue garment)
  const ofItemsOk = (c, o) => !(c.itemsProblem && o.garments.some(g => g.catalog));
  // an offered outfit the save hasn't got whose garments can be added: it can go into an empty slot, or replace one
  const ofCan = (c, o) => o.state !== 'has' && o.state != null && ofItemsOk(c, o);
  const ofOpen = (file, who) => { const c = ofChar(file, who); return c && !c.problem ? c.outfits.filter(o => ofCan(c, o)) : []; };
  // the occupied outfit slots (the character's own outfits, or ones copied before), for the clear/replace controls
  const ofOccupied = (file, who) => { const c = ofChar(file, who); return c && !c.problem ? (c.outfitSlots || []).filter(sl => !sl.empty) : []; };
  // the picked outfits that replace a slot (their place is a slot being cleared), and the ones that go into an empty slot
  const ofPlaced = (file, who) => { const c = ofChar(file, who); if (!c || c.problem) return [];
    const picked = new Set(ofPicks(file, who)), clears = new Set(ofClears(file, who)), place = ofPlaces(file, who);
    return c.outfits.filter(o => picked.has(o.id) && place[o.id] && clears.has(place[o.id]) && ofCan(c, o)); };
  const ofAuto = (file, who) => { const c = ofChar(file, who); if (!c || c.problem) return [];
    const picked = new Set(ofPicks(file, who)), place = ofPlaces(file, who);
    return c.outfits.filter(o => picked.has(o.id) && !place[o.id] && ofCan(c, o)); };
  // the room there will be for outfits without a place, as the engine counts it: the game lists 10 a character, so the
  // slots in use after the clears and replaces (a replace keeps the count) leave 10 less that, never below 0 (an 11th
  // filled slot, from the game or an older edit, leaves none)
  const ofRoom = (file, who) => { const c = ofChar(file, who); if (!c || c.problem || c.free == null) return 0;
    const placed = new Set(Object.values(ofPlaces(file, who))), clears = ofClears(file, who);
    const replaced = clears.filter(sl => placed.has(sl)).length, after = c.inUse - clears.length + replaced;
    return Math.max(0, Math.min(ofLimit(file) - after, (c.empty ?? c.free) + clears.length - replaced)); };
  // the room left for more picks
  const ofLeft = (file, who) => Math.max(0, ofRoom(file, who) - ofAuto(file, who).length);
  // the picked outfits that will actually be written: the replaces, and as many of the others as there is room for (the
  // page keeps the picks within the room, ofTrim)
  const ofWritten = (file, who) => [...ofPlaced(file, who), ...ofAuto(file, who).slice(0, ofRoom(file, who))];
  // after a slot control or a box changes: drop the picks past the room, the last ones first
  function ofTrim(file, who) {
    const extra = ofAuto(file, who).length - ofRoom(file, who);
    if (extra <= 0) return;
    const drop = new Set(ofAuto(file, who).slice(-extra).map(o => o.id));
    ofSetDraft(file, who, ofPicks(file, who).filter(i => !drop.has(i)), ofClears(file, who), ofPlaces(file, who));
  }
  // the slot control's value: 'replace:<id>' when an outfit is placed in this slot, else 'remove' when it is cleared, else 'keep'
  const ofSlotChoice = (file, who, slot) => { const place = ofPlaces(file, who), adds = new Set(ofPicks(file, who));
    const rep = Object.keys(place).find(i => place[i] === slot && adds.has(i));
    return rep ? 'replace:' + rep : ofClears(file, who).includes(slot) ? 'remove' : 'keep'; };
  // the catalogue garments the picked outfits add to a character's wardrobe: the ones it lacks, each once, and not one the
  // Wardrobe adds already
  function ofAdds(file, who) {
    const c = ofChar(file, who), out = new Set();
    if (!c || c.problem) return out;
    const items = new Set(wdPicks(file, who).map(p => p.item));
    for (const o of ofWritten(file, who)) for (const g of o.garments) if (g.catalog && !g.owned && !items.has(g.id)) out.add(g.id);
    return out;
  }
  const ofRows = (file, who) => ofAdds(file, who).size;
  // what the picks add to the save: each written outfit's garments in its record, and the wardrobe rows of the garments it adds
  function ofBytes(file) {
    let n = 0;
    for (const who of ['lucia', 'jason']) {
      const c = ofChar(file, who);
      if (!c || c.problem) continue;
      for (const o of ofWritten(file, who)) n += OF_KIT_BYTES * o.garments.length - 1;
      n += OF_ROW_BYTES * ofRows(file, who);
    }
    return n;
  }
  // a garment's name: the catalogue's game text, else its readable name (gnParts: costume pieces have one too), else the
  // type of the name a hash search found; null (counted as a costume piece) when only its kind is known
  function ofGarmentName(g) {
    const e = WDX?.byId.get(g.id), p = e?.t ? null : gnParts(g.id);
    if (p) return p[4] === 'kind' ? null : p[0];
    if (e && (e.t || e.n)) return e.name;
    const m = /^garment_s01_([a-z]+)_(?:fr1|mr1)_\d{3}_\d{3}$/.exec(g.n || '');
    return m ? S.catalog?.types?.[m[1]] || ofData(S.slot)?.types?.[m[1]] || m[1] : null;
  }
  // an outfit as a card: its box, its name (the game's) or number, where it was found and whether it was tested on a PS5,
  // a short list of its garments (the catalogue's names; costume pieces no save holds as an item are counted), what PS5
  // testing showed about wearing it (outfitdata 'notes', translated) and what picking it does, or why it can't be.
  // replacing: this outfit replaces one in a slot chosen under Your outfit slots; room: there is room left for it under
  // the game's limit; lim: that limit (10)
  function ofCard(c, o, title, on, replacing, room, lim) {
    const can = ofCan(c, o), pickable = can && (on || room), names = [], adds = [];
    let pieces = 0;
    for (const g of o.garments) {
      const name = ofGarmentName(g), add = pickable && g.catalog && !g.owned;
      if (name) names.push(`<li${add ? ' class="add"' : ''}><span data-no-i18n>${esc(name)}</span></li>`); else pieces++;   // the name isolated, the item in the page's direction
      if (add) adds.push(g.id);
    }
    if (pieces) names.push(`<li class="of-pieces">${pieces === 1 ? '1 costume piece' : `${nf.format(pieces)} costume pieces`}</li>`);
    const note = o.state === 'has' ? 'Already in this save.'
      : !can ? 'Its wardrobe items can’t be added to this inventory.'
      : replacing ? 'Will replace one of your outfits.'
      : !pickable ? `No room left: the game shows ${nf.format(lim)} saved outfits. Empty or replace one under Your outfit slots.`
      : adds.length === 1 ? 'Adds 1 garment to the wardrobe.' : adds.length ? `Adds ${nf.format(adds.length)} garments to the wardrobe.` : '';
    const id = `of-${c.key}-${o.id}`, checked = (pickable && on) || o.state === 'has';
    const art = outfitArtFor({id: o.id, who: c.key, slot: o.slot, title, variant: o.variant});
    const explorer = gmOutfitLink(o.id, c.key);
    const isOpen = !!S.wd.ofOpen?.[o.id];
    const kitList = (o.garments || []).map(g => ({id: g.id, state: g.state, name: g.n, displayName: ofGarmentName(g)}));
    const miniA = art ? null : dollAnalyze(c.key, kitList);
    const miniZones = miniA ? DOLL_ZONES.filter(([z]) => miniA.zoneStatus[z]?.on).map(([, lab]) => lab) : [];
    const preview = art
      ? `<div class="of-card-media"><button type="button" class="of-card-pic pic-btn" data-act="art-preview" data-kind="outfit" data-src="${esc(art.src)}" data-title="${esc(title || `Outfit ${o.number}`)}" aria-label="${esc(T(`Preview ${title || `Outfit ${o.number}`}`))}"><img src="${esc(art.src)}"${art.width ? ` width="${art.width}" height="${art.height}"` : ''} alt="" loading="lazy" decoding="async"></button><span class="wd-zoom-hint" aria-hidden="true">${ic('zoom')}</span></div>`
      : `<div class="of-card-media is-doll is-${c.key}"><button type="button" class="of-card-stage" data-act="of-preview" data-id="${esc(o.id)}" tabindex="-1" aria-hidden="true">
          <span class="of-card-doll">${wdDollSvg(c.key, miniA.zoneStatus)}</span>
          <span class="of-card-zmeta"><span class="of-card-zcount">${esc(kitList.length === 1 ? '1 garment' : `${nf.format(kitList.length)} garments`)}</span>
            <span class="of-card-ztags">${(miniZones.length ? miniZones.slice(0, 4) : ['Costume']).map(z => `<span class="of-zchip">${esc(z)}</span>`).join('')}${miniZones.length > 4 ? `<span class="of-zchip" data-no-i18n>+${miniZones.length - 4}</span>` : ''}</span></span>
        </button></div>`;
    const drawer = isOpen ? `<div class="of-card-preview">${outfitPreviewHtml({
      who: c.key, title: title || `Outfit ${o.number}`, kits: kitList, art: null, photoKey: '', explorer, compact: true,
    })}</div>` : '';
    const acts = `<div class="of-card-acts">
      <button type="button" class="btn small quiet of-pv-btn${isOpen ? ' is-open' : ''}" data-act="of-preview" data-id="${esc(o.id)}" aria-expanded="${isOpen}">${ic('eye')}<span>${isOpen ? 'Hide preview' : 'Preview'}</span></button>
      <label class="btn small quiet of-photo-pick">${ic('image')}<span>${art ? 'Change photo' : 'Set photo'}</span><input type="file" accept="image/webp,image/png,image/jpeg,.webp,.png,.jpg,.jpeg" data-of-photo="${esc(o.id)}" class="vh"></label>
      ${art?.removable ? `<button type="button" class="btn small quiet of-photo-rm" data-act="of-art-remove" data-key="${esc(art.key)}" title="Remove photo" aria-label="Remove photo">${ic('trash')}</button>` : ''}
      ${explorer ? `<a class="wd-3d-link" href="${esc(explorer.url)}" target="_blank" rel="noopener noreferrer" title="${esc(T('View 3D model on GTA VI Explorer'))}"><span>3D outfit</span>${ic('external', 1)}</a>` : ''}
    </div>`;
    return `<li class="of-card${checked ? ' on' : ''}${pickable ? '' : ' off'}${o.tested ? ' is-tested' : ''}${isOpen ? ' is-preview' : ''}">${preview}<label><input type="checkbox" id="${id}" data-of="${c.key}" data-id="${esc(o.id)}" ${checked ? 'checked' : ''} ${pickable ? '' : 'disabled'}
          aria-describedby="${id}-g${note ? ` ${id}-note` : ''}">
        <span class="wd-ic-badge sm is-outfit" aria-hidden="true">${ic('hanger')}</span>
        <span class="txt">${title ? ofTitleHtml(o, title) : `<span class="nm">${esc(`Outfit ${o.number}`)}</span>`}
        ${o.src === 'leonida' ? '' : o.src === 'game' ? `<span class="wd-tag" title="${o.tested ? 'Built from the game’s own outfit data.' : 'Built from the game’s own outfit data. Not tested on a PS5 yet.'}">From the game’s outfit data</span>`
          : `<span class="wd-tag">${o.src === 'both' ? 'Found in 2 players’ saves' : 'Found in 1 player’s save'}</span>`}
        ${o.tested ? '<span class="wd-tag ga-tag--tested">Tested on PS5</span>' : ''}</span></label>
      <ul class="of-garments" id="${id}-g">${names.join('')}</ul>
      ${o.notes?.length ? `<ul class="of-tips">${o.notes.map(n => `<li>${esc(n)}</li>`).join('')}</ul>` : ''}${note ? `<p class="of-note" id="${id}-note">${note}</p>` : ''}${acts}${drawer}</li>`;
  }
  // an outfit's name as the page shows it: the game's name (numbered when two share it) and the variant in the page's words
  const ofTitleHtml = (o, title) => `<span class="nm"><span data-no-i18n>${esc(title)}</span>${o.variant && OF_VARIANT[o.variant] ? ` <span class="of-var">${OF_VARIANT[o.variant]}</span>` : ''}</span>`;
  // one occupied outfit slot's control: keep it, empty it, or replace it with any saved outfit this save hasn't got
  function ofSlotRow(c, file, sl, titleDisp, titleOf) {
    const who = c.key, choice = ofSlotChoice(file, who, sl.slot);
    const held = sl.has ? c.outfits.find(o => o.id === sl.has) : null;
    const label = held ? `Holds ${titleOf(held)}` : 'An outfit you saved in the game';
    const reps = sl.listed === false ? [] : c.outfits.filter(o => ofCan(c, o));     // nothing goes into the slot the game doesn't list
    const opts = [`<option value="keep"${choice === 'keep' ? ' selected' : ''}>Keep it</option>`,
                  `<option value="remove"${choice === 'remove' ? ' selected' : ''}>Remove (empty the slot)</option>`]
      .concat(reps.map(o => `<option value="replace:${esc(o.id)}"${choice === 'replace:' + o.id ? ' selected' : ''}>Replace with ${esc(titleDisp(o))}</option>`));
    return `<li class="of-slot${choice === 'keep' ? '' : ' on'}"><span class="of-slot-held">${label}${sl.listed === false ? ' <span class="note">The game doesn’t list this slot at the wardrobe, so an outfit in it doesn’t show.</span>' : ''}</span>
      <label class="of-slot-ctl"><span class="vh">What to do with this outfit slot</span>
        <select data-of-slot="${who}|${sl.slot}">${opts.join('')}</select></label></li>`;
  }
  // the part's page: the intro (with the car trunk tip and the Discord's outfit showcase), the room left under the game's
  // limit of 10 (and a warning when a save has 11 filled), the actions, the ready-made outfits' cards, then the occupied
  // slots' clear/replace controls (below the cards, so the outfits are what people see first)
  function ofMain(s, who) {
    const O = ofData(s.file), lim = ofLimit(s.file);
    const ps5 = w => O?.characters?.find(x => x.key === w)?.outfits.filter(o => o.src === 'leonida').length || 0;
    const head = `<div class="section-head of-head"><h3>Saved outfits</h3>${riskTag('tested')}
        <p>Copies ready-made saved outfits into Lucia’s and Jason’s outfit slots: the outfits of two finished saves from other players, and ${nf.format(ps5('lucia') || 18)} of Lucia’s and ${nf.format(ps5('jason') || 7)} of Jason’s that were tested on a PS5. Each outfit goes into an empty outfit slot, up to the ${nf.format(lim)} the game shows, and a slot you already use can be emptied or replaced with any of them below.</p>
        <p class="note">Add an outfit to a car trunk (Add to trunk) to keep props like goggles, tanks, masks and bandanas.</p>
        <p class="note"><a href="${OF_DISCORD}" target="_blank" rel="noopener noreferrer">See every outfit in the Discord’s outfit showcase.${ic('external', 1)}</a></p></div>`;
    if (!O) return head + '<div class="callout">This part of the save can’t be read yet.</div>';
    const c = O.characters.find(x => x.key === who);
    if (!c || c.problem) return head + `<div class="callout danger">${esc(ERR['save_' + (c?.problem || 'outfits_layout')] || ERR.save_outfits_layout)}</div>`;
    const picks = new Set(ofPicks(s.file, who)), open = c.outfits.filter(o => ofCan(c, o));
    const placed = new Set(ofPlaced(s.file, who).map(o => o.id)), room = ofLeft(s.file, who);
    const left = Math.min(room, open.filter(o => !picks.has(o.id)).length);
    const leftAll = ['lucia', 'jason'].reduce((n, w) => n + Math.min(ofLeft(s.file, w), ofOpen(s.file, w).filter(o => !ofPicks(s.file, w).includes(o.id)).length), 0);
    const projFree = Math.max(0, Math.min(lim, room));   // empty-slot adds lower it, pure clears raise it, replaces are net zero
    const key = o => o.name + '|' + (o.variant || '');
    const num = {}; for (const o of c.outfits) if (o.name) num[key(o)] = (num[key(o)] || 0) + 1;
    const seen = {}, titleGame = {};                     // two outfits with one name (Lucia's Jumpsuit, Jason's Police) are numbered
    for (const o of c.outfits) titleGame[o.id] = o.name ? o.name + (num[key(o)] > 1 ? ` (${seen[key(o)] = (seen[key(o)] || 0) + 1})` : '') : null;
    const titleDisp = o => (titleGame[o.id] || `Outfit ${o.number}`) + (o.variant && OF_VARIANT[o.variant] ? ' ' + OF_VARIANT[o.variant] : '');
    const titleOf = o => titleGame[o.id] ? ofTitleHtml(o, titleGame[o.id]) : `<span>${esc(`Outfit ${o.number}`)}</span>`;
    const ofFilteredList = () => {
      const f = ['all', 'tested', 'available', 'owned'].includes(S.wd.ofFilter) ? S.wd.ofFilter : 'all';
      const qWords = (S.wd.ofQ || '').trim().toLowerCase().split(/\s+/).filter(Boolean);
      return c.outfits.filter(o => {
        if (f === 'tested' && !o.tested) return false;
        if (f === 'available' && !ofCan(c, o)) return false;
        if (f === 'owned' && o.state !== 'has') return false;
        if (!qWords.length) return true;
        const txt = `${titleDisp(o)} ${(o.garments || []).map(g => ofGarmentName(g) || '').join(' ')}`.toLowerCase();
        return qWords.every(w => txt.includes(w));
      });
    };
    const shownOutfits = ofFilteredList();
    const cards = shownOutfits.map(o => ofCard(c, o, titleGame[o.id], picks.has(o.id), placed.has(o.id), room > 0, lim)).join('');
    const fCounts = {
      all: c.outfits.length,
      tested: c.outfits.filter(o => o.tested).length,
      available: open.length,
      owned: c.outfits.filter(o => o.state === 'has').length,
    };
    const ofF = ['all', 'tested', 'available', 'owned'].includes(S.wd.ofFilter) ? S.wd.ofFilter : 'all';
    const ofBar = `<div class="of-tools"><span class="search ga-mine-search">${ic('search')}<input type="search" id="of-q" placeholder="Search outfits" aria-label="Search outfits" value="${esc(S.wd.ofQ || '')}" data-of-q><kbd class="kbd" data-no-i18n aria-hidden="true">/</kbd></span>
      <div class="ga-loc-pills" role="group" aria-label="Filter outfits">
        ${[['all', 'All'], ['tested', 'Tested on PS5'], ['available', 'Available'], ['owned', 'In this save']].filter(([k]) => k === 'all' || fCounts[k] > 0).map(([k, lab]) => `
          <button type="button" class="ga-pill small${ofF === k ? ' is-on' : ''}" data-act="wd-offilter" data-filter="${k}" aria-pressed="${ofF === k}"><span>${lab}</span><span class="n" data-no-i18n>${nf.format(fCounts[k])}</span></button>`).join('')}</div></div>`;
    const occupied = ofOccupied(s.file, who);
    const slots = occupied.length ? `<div class="of-slots"><h4>Your outfit slots</h4>
        <p class="note">Each outfit slot this save already uses. Empty one to free it, or replace it with any of the saved outfits below.</p>
        <ul class="of-slot-list" aria-label="Your outfit slots">${occupied.map(sl => ofSlotRow(c, s.file, sl, titleDisp, titleOf)).join('')}</ul></div>` : '';
    const artCount = Object.keys(S.outfitArt?.items || {}).length + Object.keys(ART.outfits || {}).length;
    const artTip = `<details class="of-art-tip"><summary>${ic('image')}<span>Local outfit screenshots</span><span class="ga-flag" data-no-i18n>${nf.format(artCount)}</span></summary>
      <div class="of-art-tip-body">
        <p class="note">Set photo keeps a screenshot you pick on this computer, in Save Garage’s data folder. Nothing is uploaded.</p>
        <p class="note">You can also put your own PS5 screenshots (PNG, JPG or WebP) in its outfit-art folder, or in the app’s ui/art/outfits folder, named after the outfit, for example:</p>
        <p class="note of-art-names" data-no-i18n><code>l-9c0b9d3b.png</code> <code>lucia-diver.webp</code> <code>lucia-slot-1.jpg</code></p>
        <div class="row"><button type="button" class="btn small quiet" data-act="of-art-refresh">${ic('refresh')}Refresh screenshots</button></div>
      </div></details>`;
    const usedSlots = Math.max(0, lim - projFree), pct = lim > 0 ? Math.min(100, Math.round(100 * usedSlots / lim)) : 0;
    return head + artTip + `<div class="callout">Most of their garments are costume pieces that no save holds as an item. Those can’t be added to the wardrobe, so the outfits keep them as the two saves do. Garments that are wardrobe items are added first, if the character hasn’t got them.</div>
      ${c.itemsProblem ? `<p class="note">${esc(ERR['save_' + c.itemsProblem] || ERR.save_items_layout)}</p>` : ''}
      <div class="of-meter"><div class="of-meter-top"><span class="lbl">Outfit slots left</span><b class="wd-val">${esc(`${nf.format(projFree)} of ${nf.format(lim)}`)}</b></div>
        <span class="ga-bar" aria-hidden="true"><span class="${projFree === 0 ? 'is-warn' : 'is-cool'}" style="width:${pct}%"></span></span></div>
      <p class="note of-limit">The game shows ${nf.format(lim)} saved outfits per character (“${nf.format(lim)}/${nf.format(lim)} outfits created”), so Save Garage fills ${nf.format(lim)} of the ${nf.format(O.slots || 11)} outfit slots at most, starting from the first empty one.</p>
      ${c.over ? `<div class="callout of-over" role="status">All ${nf.format(c.inUse)} outfit slots are in use, but the game shows ${nf.format(lim)}, so one of these outfits may not show.</div>` : ''}
      ${c.leftovers ? `<p class="note of-leftovers">${c.leftovers === 1 ? 'One outfit slot holds a name but no garments: the game emptied it and doesn’t list it.'
        : esc(`${nf.format(c.leftovers)} outfit slots hold a name but no garments: the game emptied them and doesn’t list them.`)} Save Garage counts these as empty and may put an outfit there (not tested on a PS5 yet).</p>` : ''}
      <div class="row of-acts"><button class="btn small primary" data-act="of-these" data-who="${who}" ${left ? '' : 'disabled'}>Add these outfits</button>
        <button class="btn small" data-act="of-all" ${leftAll ? '' : 'disabled'}>Add all saved outfits</button>
        <button class="btn small quiet" data-act="of-none" data-who="${who}" ${picks.size || ofClears(s.file, who).length ? '' : 'disabled'}>Clear picks</button></div>
      <p class="note of-note-all">Add all saved outfits fills the empty outfit slots Lucia and Jason have, in the order listed, up to the ${nf.format(lim)} the game shows.</p>
      <div class="ga-up-bar of-to-editor"><span class="ga-up-bar-txt">${ic('sliders')}<span><b>Want your own outfit?</b> Build one from any garments, or change a saved one, in the Outfit editor.</span></span>
        <span class="ga-up-bar-acts"><button type="button" class="btn small" data-act="wd-sub" data-sub="editor">Open the Outfit editor${ic('chevron-right', 1)}</button></span></div>
      ${open.length || picks.size || occupied.length ? '' : empty('Nothing to add: each outfit is in this save already, or its slot holds another outfit.', 'check')}
      <div class="of-ready"><h4>Ready-made outfits</h4>
        <p class="note">“Found in 2 players’ saves” or “1 player’s save”: copied from saves other players shared. “Tested on PS5”: listed and worn in the game on a PS5.</p>
        ${ofBar}
        <div id="of-list-wrap">${cards ? `<ul class="of-list" aria-label="Saved outfits">${cards}</ul>` : '<p class="note">No outfits match.</p>'}</div></div>
      ${slots}`;
  }
  // Add these outfits (the character shown), Add all saved outfits (both characters) and Clear picks (the character shown).
  // Adding picks the outfits listed first, as many as there are empty slots, and keeps any clears/replaces already chosen;
  // Clear picks resets all of it for that character
  function onOutfits(a, b) {
    if (a === 'of-preview') {
      const id = b.dataset.id;
      if (!id) return;
      S.wd.ofOpen ||= {};
      S.wd.ofOpen[id] = !S.wd.ofOpen[id];
      wdRender(true);
      $(`.of-pv-btn[data-id="${CSS.escape(id)}"]`)?.focus({preventScroll: true});
      return;
    }
    if (a === 'of-art-refresh') {
      oaLoad(true).then(r => {
        const n = Object.keys(r?.items || {}).length;
        toast(n === 1 ? '1 local outfit screenshot found.' : n ? `${nf.format(n)} local outfit screenshots found.` : 'No local outfit screenshots found yet.', n ? 'ok' : '');
      });
      return;
    }
    if (a === 'of-art-remove') {
      oaRemove(b.dataset.key);
      return;
    }
    const s = slotOf(S.slot);
    if (!s || !ofData(s.file)) return;
    const pick = who => { const have = new Set(ofPicks(s.file, who)), more = ofOpen(s.file, who).filter(o => !have.has(o.id)).slice(0, ofLeft(s.file, who));
      ofSetDraft(s.file, who, [...have, ...more.map(o => o.id)], ofClears(s.file, who), ofPlaces(s.file, who)); };
    if (a === 'of-these') pick(b.dataset.who);
    else if (a === 'of-all') { pick('lucia'); pick('jason'); }
    else if (a === 'of-none') ofSetDraft(s.file, b.dataset.who, [], []);
    wdRender(true);
    const next = $(`[data-act="${a === 'of-none' ? 'of-these' : 'of-none'}"]:not(:disabled)`) || $(`[data-act="${a}"]:not(:disabled)`);
    next?.focus({preventScroll: true});
  }
  // one offered outfit's box: add it into an empty slot (the box is only enabled while one is left), or drop it. Dropping
  // an outfit that replaces a slot puts that slot back to Keep it.
  function onOutfitBox(el) {
    const s = slotOf(S.slot);
    if (!s) return;
    const who = el.dataset.of, id = el.dataset.id, cur = new Set(ofPicks(s.file, who)), clears = new Set(ofClears(s.file, who));
    const place = {...ofPlaces(s.file, who)};
    if (el.checked) cur.add(id);
    else { cur.delete(id); if (place[id]) { clears.delete(place[id]); delete place[id]; } }
    ofSetDraft(s.file, who, [...cur], [...clears], place);
    ofTrim(s.file, who);
    wdRender(true);
    document.getElementById(el.id)?.focus({preventScroll: true});
  }
  // one occupied slot's control (a select): keep it, remove (clear) it, or replace it with any outfit this save hasn't got.
  // An outfit replaces one slot at most: choosing it here takes it from another slot it was replacing (that one back to Keep it)
  function onOutfitSlot(el) {
    const s = slotOf(S.slot);
    if (!s) return;
    const [who, slot] = el.dataset.ofSlot.split('|'), v = el.value;
    const adds = new Set(ofPicks(s.file, who)), clears = new Set(ofClears(s.file, who)), place = {...ofPlaces(s.file, who)};
    for (const [i, sl] of Object.entries(place)) if (sl === slot) { adds.delete(i); delete place[i]; }   // what replaced this slot before
    clears.delete(slot);
    if (v === 'remove') clears.add(slot);
    else if (v.startsWith('replace:')) {
      const id = v.slice('replace:'.length);
      if (place[id]) clears.delete(place[id]);                                       // it was replacing another slot
      adds.add(id); clears.add(slot); place[id] = slot;
    }
    ofSetDraft(s.file, who, [...adds], [...clears], place);
    ofTrim(s.file, who);
    wdRender(true);
    $(`[data-of-slot="${who}|${slot}"]`)?.focus({preventScroll: true});
  }

  // ---- Garage: cars in free spots of the garages a save owns, the three edition cars, and garages and properties
  // (engine/garage.py). GET /api/garage gives the save's vehicles and spots, the 39 properties and the 334 models, read
  // once per save. The picks are the garage edit, {add: [{model, spot, record} | {model, edition: true, record}],
  // properties: {give: [ids]}, experimental}: a car gets a spot of its own here, the first free one in garage.py's order,
  // and the player can pick another. A copy to another save carries no spot (copyedits.py), so a copied car waits for
  // "the first free spot" there. The player can also pick the spot first ("Add a car here") and see where a model the
  // save has is parked, as pull request #41 by HelloMoon-1 does, and change a parked car's plate (plates, built on
  // NexusRisen's #38 and HelloMoon-1's #41). Model, garage and place names are the game's (data-no-i18n); the model list
  // shows a page at a time.
  const GA_PAGE = 60;
  const GA_TAG = {garage_seen: 'Seen in a game garage', garage_unseen: 'Never in a game garage', edition: 'Edition, GTA+ or pack'};
  const GA_LEGEND = {garage_seen: 'Its kind of vehicle is parked in garages the game wrote.', garage_unseen: 'Never seen in a garage the game wrote: it may not spawn.',
    edition: 'Edition, GTA+ or pack vehicle.', record: 'Comes with a complete stock or saved parts record so the car spawns with wheels, doors and bodywork.',
    norecord: 'No game save has a parts record for it yet, so it arrives without wheels. Only with Experimental on.',
    police: 'Can be added with a patrol car’s markings and light bar, as Neon Tide adds it. Pick the car, then choose the police look. Tested on a PS5: both cars arrive with the police look and can be fuelled. Save Garage adds them without a tracker, so a mod shop should customise them. Tested on a PS5: a mod shop took cars Save Garage added without a tracker, and cars it took the tracker out of (someasshole found what a tracker is).',
    variant: 'One of the game’s own police cars (its Law & Order set), from research by someasshole. Added the police look’s way, without the tracker the game gives it. Only with Experimental on.',
    config: 'One of the game’s own police or emergency car looks, read from the game’s vehicle data. Added the police look’s way, without a tracker. Only with Experimental on.',
    slicktop: 'A police car with no roof light bar.'};
  // the police variants (garage.py POLICE VARIANTS): the game's own police looks, each a catalogue row of its own with
  // Experimental on, said tested or not as a PS5 showed it (ps5 'savegarage': added by Save Garage and tested on the
  // owner's PS5, 5 Dec 2026: the Enforcer Coquette, the Valiant Tempesta and the '19 Buffalo slicktop, config 7)
  const gaVariant = (m, id) => (m?.policeVariants || []).find(v => v.id === id);
  const GA_VARIANT_PS5 = 'Tested on PS5';
  const GA_VARIANT_PS5_WHY = 'Added by Save Garage and tested on a PS5: delivered and working.';
  const GA_VARIANT_UNTESTED = 'Not tested on a PS5 yet';
  // a model the engine adds only with experimental (garage.py no_parts_record): it would go in without a record, which
  // spawns without wheels (the Jugular, Discord "Jugular gifted"); the curated special vehicles keep their own section
  const gaBare = m => !!m && !!m.noRecord && !m.special;
  // the catalogue's classes: the road classes seen in game garages first
  const GA_CLASSES = ['Sports', 'Supercars', 'Muscle Cars', 'Coupes', 'Sedans', 'SUVs', 'Pickups', 'Vans', 'Bikes', 'Off-Road Vehicles', 'Trucks', 'Utility',
    'Industrial', 'Transport Vehicles', 'Emergency', 'Military', 'Other land vehicles', 'Aircraft', 'Watercraft', 'Trains', 'Trailers', 'Unclassified'];
  // property kinds garage.py gives only with "experimental": true, and the words for every kind but a plain garage
  const GA_EXP = new Set(['safehouse', 'story', 'impound', 'unavailable']);
  const GA_KIND = {safehouse: 'Story safehouse', story: 'Story property', impound: 'Impound lot', unavailable: 'Never on sale', edition: 'Edition garage'};
  const GA_PRIO = {garage: 0, unavailable: 0, safehouse: 1, story: 1, edition: 2};   // garage.py fills garages in this order
  // a class's name on the page: the catalogue's Sports reads Sports cars (Sports alone is a challenge category, translated so)
  const gaClass = c => c === 'Sports' ? 'Sports cars' : c;
  // the picks: cars to add (add), properties to give (give), plate and upgrade edits on parked cars by record id
  const GA_UP_LABELS = {turbo: 'Turbo', transmission: 'Transmission', nitrous: 'Nitrous'};
  const GA_UP_DETAIL = {turbo: 'Forced induction for stronger acceleration', transmission: 'Upgraded gearbox for quicker shifts', nitrous: 'Nitrous oxide boost system'};
  const gaDraft = file => { const d = draftOf(file), g = d.garage || (d.garage = {add: {}, give: {}, plates: {}, upgrades: {}, remove: {}, replace: {}, untag: {}, untrack: {}, exp: false, seq: 0}); g.plates ||= {}; g.upgrades ||= {}; g.remove ||= {}; g.replace ||= {}; g.untag ||= {}; g.untrack ||= {}; return g; };
  const gaUpCount = u => Object.values(u || {}).reduce((n, list) => n + (Array.isArray(list) ? list.length : 0), 0);
  const gaCount = g => Object.keys(g?.add || {}).length + Object.keys(g?.give || {}).length + Object.keys(g?.plates || {}).length + gaUpCount(g?.upgrades) + Object.keys(g?.remove || {}).length + Object.keys(g?.replace || {}).length + Object.keys(g?.untag || {}).length + Object.keys(g?.untrack || {}).length + (g?.tracker ? 1 : 0);
  // a pick's key: its spot (one car a spot), its edition car, or a car copied without a spot; uid keeps a pick's place and
  // its controls' ids while its spot changes
  const gaKey = a => a.edition ? 'e:' + a.model : a.spot ? 's:' + a.spot : 'a:' + a.model + ':' + a.uid;
  const gaPut = (g, a) => { if (!a.uid) a.uid = ++g.seq; g.add[gaKey(a)] = a; return a; };
  // a garage edit (saved earlier, or copied from another save) into a draft's picks. A copy has no spots: its cars wait for
  // the first free spot, and copying the same edit again adds no more of them
  function gaMerge(d, e) {
    const g = d.garage || (d.garage = {add: {}, give: {}, plates: {}, upgrades: {}, remove: {}, replace: {}, untag: {}, untrack: {}, exp: false, seq: 0}), had = {}, got = {};
    g.plates ||= {}; g.upgrades ||= {}; g.remove ||= {}; g.replace ||= {}; g.untag ||= {}; g.untrack ||= {};
    // untag and untrack name cars by record id of this save, as remove does: not carried to another save
    // remove and replace name a car by its record id or a spot of this save: they are not carried to another save (a
    // copy or a restore drops them), the way a spot is, so a car of another save is never taken out by mistake
    for (const a of Object.values(g.add)) if (!a.edition && !a.spot) had[a.model] = (had[a.model] || 0) + 1;
    for (const a of e.add || []) {
      const m = String(a.model || '').toLowerCase();
      if (!/^[0-9a-f]{8}$/.test(m)) continue;
      if (!a.edition && !a.spot && (got[m] = (got[m] || 0) + 1) <= (had[m] || 0)) continue;
      const pl = a.record === 'donor' && typeof a.plate === 'string' && a.plate ? gaParsePlate(a.plate) : null;
      gaPut(g, {model: m, ...(a.edition ? {edition: true} : {}), ...(a.spot ? {spot: String(a.spot)} : {}), ...(a.record ? {record: a.record === 'donor' ? 'donor' : 'none'} : {}),
        ...(pl && !pl.error ? {plate: gaPlateText(pl.l, pl.r)} : {}), ...(a.police === true && !a.edition ? {police: true, record: 'donor'} : {}),
        ...(a.police === true && !a.edition && /^[0-9a-f]{8}$/.test(String(a.variant || '')) ? {variant: String(a.variant)} : {})});
    }
    for (const pid of e.properties?.give || []) g.give[String(pid).toLowerCase()] = true;
    for (const p of e.plates || []) {
      const pl = typeof p?.to === 'string' ? gaParsePlate(p.to) : null;
      if (/^[0-9a-f]{8}$/.test(String(p?.key)) && pl && !pl.error) g.plates[p.key] = {key: p.key, from: String(p.from ?? ''), to: gaPlateText(pl.l, pl.r)};
    }
    for (const u of e.upgrades || []) {
      const k = String(u?.key || '').toLowerCase();
      const ids = Array.isArray(u?.add) ? u.add.filter(x => x in GA_UP_LABELS) : [];
      if (/^[0-9a-f]{8}$/.test(k) && ids.length) g.upgrades[k] = [...new Set([...(g.upgrades[k] || []), ...ids])];
    }
    if (e.experimental) g.exp = true;
    if (e.tracker === true) g.tracker = true;           // the tracker removal: gaTidy drops it where the save can't take it
  }
  const gaCanAdd = (file, plan) => gaVehicles(file) < (S.garage[file].maxVehicles || 40) && !!(gaTarget(file, plan) || gaSpotFor(file, plan));
  // the garage edit as garage.py takes it: edition cars first, then cars with a spot, then cars without one (which take
  // the first spot left), so a car without a spot never takes one picked for another
  function gaEdit(g) {
    if (!gaCount(g)) return null;
    const rank = a => a.edition ? 0 : a.spot ? 1 : 2;
    const add = Object.values(g.add || {}).sort((a, b) => rank(a) - rank(b))
      .map(a => ({model: a.model, ...(a.edition ? {edition: true} : {}), ...(a.spot ? {spot: a.spot} : {}), ...(a.record ? {record: a.record} : {}),
                  ...(a.plate && a.record === 'donor' ? {plate: a.plate} : {}), ...(a.police ? {police: true} : {}), ...(a.police && a.variant ? {variant: a.variant} : {})}));
    const give = Object.keys(g.give || {}), plates = Object.values(g.plates || {}).map(p => ({key: p.key, from: p.from, to: p.to}));
    const upgrades = Object.entries(g.upgrades || {}).filter(([, a]) => Array.isArray(a) && a.length).map(([key, add]) => ({key, add}));
    const remove = Object.values(g.remove || {}).map(r => r.ident);
    const replace = Object.values(g.replace || {}).map(r => ({key: r.ident, model: r.model, ...(r.police ? {police: true} : {}), ...(r.police && r.variant ? {variant: r.variant} : {})}));
    const untag = Object.keys(g.untag || {}), untrack = Object.keys(g.untrack || {});
    return {...(add.length ? {add} : {}), ...(give.length ? {properties: {give}} : {}), ...(plates.length ? {plates} : {}),
            ...(upgrades.length ? {upgrades} : {}), ...(remove.length ? {remove} : {}), ...(replace.length ? {replace} : {}),
            ...(untag.length ? {untag} : {}), ...(untrack.length ? {untrack} : {}), ...(g.tracker ? {tracker: true} : {}), ...(g.exp ? {experimental: true} : {})};
  }
  // a plate as read() will show it, however it was written ("NZT EST", "NZTEST"), so the same plate is the same edit
  const gaPlateNorm = t => { if (!t) return ''; const p = gaParsePlate(t); return p.error ? String(t) : gaPlateText(p.l, p.r); };
  const gaSig = e => e ? JSON.stringify([(e.add || []).map(a => [a.model, a.spot || '', a.record || '', !!a.edition, gaPlateNorm(a.plate), !!a.police, a.variant || '']).sort(), [...(e.properties?.give || [])].sort(), !!e.experimental,
    (e.plates || []).map(p => [p.key, gaPlateNorm(p.to)]).sort(), (e.upgrades || []).map(u => [u.key, [...(u.add || [])].sort()]).sort(),
    [...(e.remove || [])].sort(), (e.replace || []).map(r => [r.key, r.model, !!r.police, r.variant || '']).sort(), [...(Array.isArray(e.untag) ? e.untag : [])].sort(), !!e.tracker, [...(e.untrack || [])].sort()]) : '';
  // the save's data, indexed once: the properties by id, the models by id with their search text, in list order
  function gaIndex(G) {
    if (G._ix) return G._ix;
    const props = new Map(G.properties.map(p => [p.id, p])), editionOf = {};
    for (const e of G.editionCars || []) editionOf[e.garage] = e.edition;
    const strip = t => String(t || '').replace(/^'\d+\s+/, '');
    const rank = {garage_seen: 0, edition: 1, garage_unseen: 2};
    const base = [...G.catalogue].map(m => ({...m, text: `${m.label} ${m.name} ${m.model} 0x${m.model} ${m.class}`.toLowerCase()}));
    // the police look as rows of their own (1.48.0, PS5-tested): "Police Tempesta" and "Police ’19 Buffalo", which a
    // search for police finds first, each adding the model with the look picked (garage.py POLICE LOOK)
    const police = base.filter(m => m.policeLook).map(m => ({...m, label: `Police ${m.label || m.name}`, policeRow: true,
      text: `police ${m.label} ${m.name} ${m.model} 0x${m.model} ${m.class}`.toLowerCase()}));
    // the police variants (garage.py POLICE VARIANTS): a row each, named as the game names it, found by a search for police
    const variants = base.flatMap(m => (m.policeVariants || []).map(v => ({...m, label: v.label, policeRow: true, variant: v.id, variantInfo: v,
      text: `police ${v.slicktop ? 'slicktop ' : ''}${v.kind && v.kind !== 'police' ? `emergency ${v.kind} ` : ''}${v.label} ${m.label} ${m.name} ${m.model} 0x${m.model} ${m.class}`.toLowerCase()})));
    const models = [...base, ...police, ...variants]
      .sort((a, b) => (rank[a.tag] ?? 3) - (rank[b.tag] ?? 3) || strip(a.label).localeCompare(strip(b.label)) || a.model.localeCompare(b.model));
    return (G._ix = {props, models, byId: new Map(base.map(m => [m.model, m])), editionOf});
  }
  // a property's name: the game's or Save Garage's where one is known, else null (the page then says Garage or Property)
  function gaPropName(p) {
    const lab = String(p?.label || '');
    if (!p || /^(Garage|Property) [0-9a-f]{8}$/.test(lab)) return null;
    if (/^property_impound_/.test(lab)) return lab.replace(/^property_impound_/, '').split('_').map(w => w.charAt(0).toUpperCase() + w.slice(1)).join(' ');
    if (/^property_/.test(lab)) return null;
    return p.kind === 'edition' ? lab.replace(/\s*\(.*$/, '') : lab;
  }
  const gaPropTitle = p => { const n = gaPropName(p); return n ? `<span class="nm" data-no-i18n>${esc(n)}</span>`
    : `<span class="nm"><span>${['garage', 'unavailable'].includes(p?.kind) ? 'Garage' : 'Property'}</span> <span class="id" data-no-i18n>${esc(p?.id || '')}</span></span>`; };
  // the same inside a line about a car (where it is parked, where the next one goes): not a heading's name
  const gaPropIn = p => gaPropTitle(p).replace('class="nm"', 'class="ga-pn"');
  // the same as one line of text for a select's options (no markup there; T() translates the word now)
  const gaPropText = p => gaPropName(p) || `${T(['garage', 'unavailable'].includes(p?.kind) ? 'Garage' : 'Property')} ${p?.id || ''}`;
  const gaExpOn = file => S.ga.exp || gaNeedsExp(file);
  function gaNeedsExp(file) {
    const G = S.garage[file], g = gaDraft(file);
    if (Object.values(g.add).some(a => /:ambient:/.test(a.spot || ''))) return true;
    if (!G || G.problem) return !!g.exp;
    const X = gaIndex(G);
    // a per-car add of an ungaragerable (garage_unseen) model needs the engine's experimental opt-in (model_not_garageable
    // without it); the curated special vehicles keep their own section and path, so they don't force it here
    if (Object.values(g.add).some(a => { const m = !a.edition && X.byId.get(a.model); return m && m.tag === 'garage_unseen' && !m.special; })) return true;
    // a car without a record (no_parts_record), picked or chosen as a replacement, and the GTA+ Elegy (edition_not_delivered)
    if (Object.values(g.add).some(a => !a.edition && gaBare(X.byId.get(a.model)))) return true;
    // a police variant, picked or as a replacement (garage.py POLICE VARIANTS: experimental_only without it)
    if ([...Object.values(g.add), ...Object.values(g.replace || {})].some(a => a.police && a.variant)) return true;
    if (Object.values(g.replace || {}).some(r => gaBare(X.byId.get(r.model)))) return true;
    // a replacement takes the add's checks (garage.py): an ungaragerable model needs the opt-in there too
    if (Object.values(g.replace || {}).some(r => { const m = X.byId.get(r.model); return m && m.tag === 'garage_unseen' && !m.special; })) return true;
    if (Object.values(g.add).some(a => a.edition && (G.editionCars || []).find(e => e.model === a.model)?.experimental)) return true;
    return Object.keys(g.give).some(pid => GA_EXP.has(X.props.get(pid)?.kind));
  }
  const gaCap = garage => Number(String(garage || '').slice(-1)) || 1;
  // garage_0N's spots in the order garage.py fills them: a garage_02 from spot 1, as the game parks
  const gaSpotOrder = x => x.cap === 2 && !x.ambient ? [1, 0] : [...Array(x.cap).keys()];

  // the garages after the picks: each garage (a property's garage_0N, or its parking) with its spots and what stands in
  // each one (a car of the save, a pick, or taken), in the order garage.py fills them; the properties given; and the picks
  // whose spot can't be had any more (bad)
  function gaPlan(file) {
    const G = S.garage[file], g = gaDraft(file), X = gaIndex(G), P = X.props;
    const garages = [], byKey = new Map(), spots = new Map();
    const garageOf = (pid, ambient, cap, planned) => {
      const k = pid + (ambient ? ':ambient' : '');
      if (!byKey.has(k)) { const x = {key: k, pid, ambient, cap, planned, prop: P.get(pid), kind: P.get(pid)?.kind || 'garage', spots: []}; byKey.set(k, x); garages.push(x); }
      return byKey.get(k);
    };
    const spotOf = (x, id, index, free) => { const o = {id, index, free, garage: x, car: null}; x.spots.push(o); spots.set(id, o); return o; };
    for (const sp of G.spots || []) spotOf(garageOf(sp.property, sp.ambient, gaCap(sp.garage), false), sp.id, sp.index, sp.free);
    // the properties given in this edit, then the edition garage a delivered edition car brings: last, as garage.py plans them
    const gives = Object.keys(g.give).filter(pid => P.get(pid) && !P.get(pid).owned), brought = new Set();
    const eds = Object.values(g.add).filter(a => a.edition);
    for (const a of eds) {
      const e = (G.editionCars || []).find(x => x.model === a.model);
      if (e && a.record === 'donor' && !P.get(e.garage)?.owned && !gives.includes(e.garage)) { gives.push(e.garage); brought.add(e.garage); }
    }
    for (const pid of gives) for (const gg of P.get(pid).garages || []) {
      const x = garageOf(pid, gg.ambient, gaCap(gg.garage), true);
      for (let k = 0; k < x.cap; k++) spotOf(x, `${pid}:${gg.ambient ? 'ambient:' : ''}${k}`, k, true);
    }
    for (const v of G.vehicles || []) { const o = v.spotId && spots.get(v.spotId); if (o && !o.car) o.car = {v}; }
    for (const o of spots.values()) if (!o.free && !o.car) o.car = {taken: true};    // an edition car holds that spot in both lists
    // an edition car takes spot 0 of its own garage, in both lists, as garage.py keeps it
    const edBlocked = {};
    for (const e of G.editionCars || []) {
      const here = [spots.get(`${e.garage}:0`), spots.get(`${e.garage}:ambient:0`)].filter(Boolean);
      edBlocked[e.model] = here.some(o => o.car);
      const a = g.add['e:' + e.model];
      if (a) here.forEach((o, i) => { if (!o.car) o.car = i ? {taken: true} : {pick: a, key: 'e:' + e.model}; });
    }
    const exp = gaExpOn(file), bad = [];
    for (const [key, a] of Object.entries(g.add)) {
      if (a.edition || !a.spot) continue;
      const o = spots.get(a.spot);
      if (o && !o.car && (!o.garage.ambient || exp) && o.garage.kind !== 'impound') o.car = {pick: a, key}; else bad.push(key);
    }
    const order = garages.map((x, i) => [x, i]).sort((a, b) => (a[0].ambient - b[0].ambient) || ((GA_PRIO[a[0].kind] ?? 3) - (GA_PRIO[b[0].kind] ?? 3)) || a[1] - b[1]).map(x => x[0]);
    const firstFree = withParking => { for (const x of order) { if (x.ambient && !withParking) continue; for (const k of gaSpotOrder(x)) { const o = x.spots.find(s => s.index === k); if (o && !o.car) return o; } } return null; };
    for (const [key, a] of Object.entries(g.add)) {
      if (a.edition || a.spot) continue;
      const o = firstFree(!!g.exp);
      if (o) o.car = {pick: a, key, auto: true}; else bad.push(key);
    }
    return {garages: order, spots, gives, brought, bad, firstFree, edBlocked, free: [...spots.values()].filter(o => !o.car && !o.garage.ambient).length};
  }
  // after any change: a car whose spot can't be had any more moves to the first free spot, or goes when there is none
  function gaTidy(file) {
    const g = gaDraft(file);
    // drop any remove/replace whose target no longer exists in the save (its data changed under the draft)
    const vehicles = S.garage[file]?.vehicles || [];
    const occupied = new Set(vehicles.map(v => v.spotId).filter(Boolean));
    const removable = new Set([...occupied, ...vehicles.map(v => gaLooseId(v)).filter(Boolean)]);
    for (const id of Object.keys(g.remove || {})) if (!removable.has(id)) delete g.remove[id];
    for (const spot of Object.keys(g.replace || {})) if (!occupied.has(spot)) delete g.replace[spot];
    // a red-tag repair only for a car read() still offers it on, and not on a car going out
    const going = new Set([...Object.values(g.remove || {}), ...Object.values(g.replace || {})].map(r => r.ident));
    for (const k of Object.keys(g.untag || {})) if (going.has(k) || !(S.garage[file]?.vehicles || []).some(v => v.key === k && v.untagEdit)) delete g.untag[k];
    // a tracker removal only for a car read() still offers it on, and not on a car going out
    for (const k of Object.keys(g.untrack || {})) if (going.has(k) || !(S.garage[file]?.vehicles || []).some(v => v.key === k && v.trackerEdit)) delete g.untrack[k];
    if (g.tracker && S.garage[file]?.tracker?.state !== 'available') delete g.tracker;   // the save has it, or can't take it yet
    for (let i = 0; i < 3; i++) {
      const plan = gaPlan(file);
      if (!plan.bad.length) break;
      for (const key of plan.bad) {
        const a = g.add[key];
        delete g.add[key];
        if (!a || !a.spot) continue;
        const o = gaPlan(file).firstFree(false);
        if (o) gaPut(g, {...a, spot: o.id});
      }
    }
    g.exp = gaNeedsExp(file);
  }
  const gaTagChip = t => `<span class="wd-tag ga-tag--${esc(t)}">${GA_TAG[t] || esc(t)}</span>`;
  // the record a model is added with: "Car record", or a warning that it has none (it arrives without wheels)
  const gaRecordChip = m => (gaAutoRecord(m) === 'donor' ? '<span class="wd-tag ga-tag--record">Car record</span>'
    : gaBare(m) ? `<span class="wd-tag ga-tag--exp" title="${esc(GA_LEGEND.norecord)}">No parts record</span>` : '')
    + (m?.variant ? `<span class="wd-tag ga-tag--police" title="${esc(m.variantInfo?.standout === false ? GA_LEGEND.config : GA_LEGEND.variant)}">Police look</span>${m.variantInfo?.slicktop
      ? `<span class="wd-tag ga-tag--police" title="${esc(GA_LEGEND.slicktop)}">Slicktop</span>` : ''}<span class="wd-tag ga-tag--exp">Experimental</span>${m.variantInfo?.ps5
      ? `<span class="wd-tag ga-tag--tested" title="${esc(GA_VARIANT_PS5_WHY)}">${GA_VARIANT_PS5}</span>` : `<span class="wd-tag">${GA_VARIANT_UNTESTED}</span>`}`
      : m?.policeRow ? `<span class="wd-tag ga-tag--police" title="${esc(GA_LEGEND.police)}">Police look</span>${GA_TESTED}` : '');
  // "Tested on PS5" on a catalogue row: the police look, and the special vehicles a PS5 has shown (1.48.0)
  const GA_TESTED = '<span class="wd-tag ga-tag--tested">Tested on PS5</span>';
  // a catalogue row's own key: a police row and its model's ordinary row are counted apart
  const gaRowKey = m => m.model + (m.policeRow ? ':police' : '') + (m.variant ? ':' + m.variant : '');
  const gaPickKey = a => a.model + (a.police ? ':police' : '') + (a.police && a.variant ? ':' + a.variant : '');
  // what a car gets without asking (garage.py's "auto"): a garage_seen civilian car takes its stock or donor record
  // whenever one is available so it spawns complete (wheels, doors and bodywork) and registered; any other car keeps
  // a native stock record or a clean donor record. Mirrors garage._record_mode so the picker sends what the engine resolves.
  const gaAutoRecord = m => !m || m.edition ? 'none'
    : m.tag === 'garage_seen' ? (m.donor ? 'donor' : 'none')
    : (m.donor && (m.donor.source === 'native' || !(m.donor.upgrades || []).length) ? 'donor' : 'none');
  // a model's picture, by its model name, or by its hash for the few models known only by their hash; without one, a class icon
  const GA_TRUCK_CLASSES = new Set(['Trucks', 'Pickups', 'Vans', 'Industrial', 'Utility', 'Trailers', 'Transport Vehicles']);
  const gaIcon = m => !m?.class ? 'car' : m.class === 'Bikes' ? 'bike' : m.class === 'Aircraft' ? 'plane' : m.class === 'Watercraft' ? 'boat' : GA_TRUCK_CLASSES.has(m.class) ? 'truck' : 'car';
  const gaArt = m => m && (ART.vehicles[m.name] || ART.vehicles[m.model]);
  const gaPic = (m, cls = 'pic') => {
    const x = gaArt(m);
    if (!x) return `<span class="${cls} is-fallback">${ic(gaIcon(m))}</span>`;
    const title = m.label || m.name || x[0], sub = m.class ? gaClass(m.class) : '';
    return `<button type="button" class="${cls} pic-btn" data-act="art-preview" data-kind="vehicle" data-src="art/vehicles/${esc(x[1])}" data-title="${esc(title)}" data-sub="${esc(sub)}" aria-label="${esc(T(`Preview ${title}`))}"><img src="art/vehicles/${esc(x[1])}" alt="" width="${x[2]}" height="${x[3]}" loading="lazy" decoding="async"></button>`;
  };
  // a vehicle's View in 3D button (GTA VI Explorer's model of the same model hash, or the Save Garage assets'), or ''
  const gaM3d = m => (m?.model ? m3dBtn('vehicle', m.model, {title: m.label || m.name || m.model, sub: m.class ? T(gaClass(m.class)) : ''}) : '') || '';
  const gaVehicles = (file, plan) => (S.garage[file].vehicles || []).length + Object.keys(gaDraft(file).add).length - Object.keys(gaDraft(file).remove || {}).length;

  function panelGarage(s) {
    const G = S.garage[s.file];
    const head = `<div class="section-head"><h2>Garage</h2>${riskTag('caution')}
        <p>Parks cars in free spots of the garages the save owns, adds edition cars, and gives garages and properties, each written the way the game writes it. Nothing is bought, and no money is spent.</p></div>`;
    if (G.problem) return head + `<div class="callout danger">${esc(ERR['save_' + G.problem] || ERR.save_layout_changed)}</div>`;
    const plan = gaPlan(s.file), sub = ['mine', 'add', 'special', 'props'].includes(S.ga.sub) ? S.ga.sub : 'mine';
    const body = sub === 'add' ? gaAddCar(s, plan)
      : sub === 'special' ? gaEditions(s, plan) + gaSpecials(s, plan, true)
      : sub === 'props' ? gaProperties(s)
      : gaGarages(s, plan) + gaTracker(s);
    return head + `<div class="ga-sum" id="ga-sum">${gaSummary(s, plan)}</div>` + gaSubTabs(s, plan, sub) + `<div class="ga-stage" id="ga-stage" role="tabpanel" aria-labelledby="ga-tab-${sub}">${body}</div>`;
  }

  // Segmented sub-navigation bar inside Garage: Your garages · Add a car · Edition & Special · Garages and properties
  function gaSubTabs(s, plan, sub) {
    const G = S.garage[s.file], X = gaIndex(G), g = gaDraft(s.file), expOn = gaExpOn(s.file);
    const totalCars = (G.vehicles || []).length;
    const visCatalog = X.models.filter(m => !m.special && (expOn || (m.tag !== 'garage_unseen' && !gaBare(m)))).length;
    const edSpecCount = (G.editionCars || []).length + (G.special || []).length;
    const normProps = (G.properties || []).filter(p => !GA_EXP.has(p.kind));
    const ownedProps = normProps.filter(p => p.owned || g.give[p.id]).length;
    const addPicks = Object.values(g.add).filter(a => !a.edition && !X.byId.get(a.model)?.special).length;
    const specPicks = Object.values(g.add).filter(a => a.edition || X.byId.get(a.model)?.special).length;
    const mineStaged = Object.keys(g.remove || {}).length + Object.keys(g.replace || {}).length
      + Object.keys(g.plates || {}).length + Object.values(g.upgrades || {}).reduce((a, x) => a + (x?.length || 0), 0)
      + Object.keys(g.untag || {}).length + Object.keys(g.untrack || {}).length + (g.tracker ? 1 : 0);
    const propStaged = Object.keys(g.give || {}).length;
    const addActive = !!(S.ga.replaceFor?.file === s.file || gaTarget(s.file, plan));
    const tabs = [
      ['mine', 'Your garages', 'car', nf.format(totalCars), mineStaged],
      ['add', 'Add a car', 'plus', nf.format(visCatalog), addPicks, addActive],
      ['special', 'Edition & Special', 'trophy', nf.format(edSpecCount), specPicks],
      ['props', 'Garages and properties', 'grid', `${nf.format(ownedProps)}/${nf.format(normProps.length)}`, propStaged],
    ];
    return `<nav class="ga-tabs" role="tablist" aria-label="Garage sections">${tabs.map(([id, label, icon, count, staged, pulse]) => `
      <button type="button" class="ga-tab${sub === id ? ' is-on' : ''}${pulse ? ' is-pulse' : ''}" role="tab" id="ga-tab-${id}" aria-selected="${sub === id}" aria-controls="ga-stage" tabindex="${sub === id ? 0 : -1}" data-act="ga-sub" data-sub="${id}">
        ${ic(icon)}<span class="ga-tab-lbl">${esc(label)}</span><span class="ga-tab-n" data-no-i18n>${esc(count)}</span>
        ${staged ? `<span class="ga-tab-dot" title="${esc(T(`${staged} picked`))}" data-no-i18n>${nf.format(staged)}</span>` : ''}</button>`).join('')}</nav>`;
  }

  // the tracker removal (garage.py TRACKER REMOVAL, garagetracker.py; 1.48.0): the values Randy's optional mission
  // "¡Dale Mamba!" writes, so a mod shop customises a car with an advanced tracker (a car Save Garage added among them)
  // before it. PS5-tested on a Chapter 3 save (4 Dec 2026); whether Randy offers the mission afterwards isn't known yet.
  // A switch while the save can take it; otherwise it says why not (read() gives the state)
  const GA_TRACKER_STATE = {unlocked: 'Already unlocked in this save.',
    done: 'Randy’s Mamba mission is done in this save, so the game has unlocked it already.',
    too_early: 'Not available yet: this save is from before Randy’s showroom contact.',
    layout: 'This save’s unlock lists don’t look the way Save Garage expects, so this is left alone.'};
  function gaTracker(s) {
    const G = S.garage[s.file], g = gaDraft(s.file), st = G.tracker?.state;
    if (!st) return '';
    const on = st === 'available' ? !!g.tracker : st === 'unlocked' || st === 'done';
    return `<div class="group ga-tracker${g.tracker ? ' is-on' : ''}"><div class="section-head"><h3>Tracker removal</h3>${riskTag('tested')}</div>
      <label class="toggle"><input type="checkbox" role="switch" id="ga-tracker" data-ga-tracker aria-describedby="ga-tracker-help" ${on ? 'checked' : ''} ${st === 'available' ? '' : 'disabled'}><span class="track" aria-hidden="true"></span> Unlock tracker removal</label>
      <p class="note" id="ga-tracker-help">Lets a mod shop customise cars with an advanced tracker before Randy’s Mamba mission. Experimental: Randy may not offer that mission afterwards.</p>
      ${GA_TRACKER_STATE[st] ? `<p class="note ga-tracker-state">${GA_TRACKER_STATE[st]}</p>` : ''}</div>`;
  }
  // a car's tracker (garage.py TRACKERS and REMOVE TRACKER; 1.50.0, Discord: mr.moony_'s Police '19 Buffalo, a V-STR):
  // a word in the car's record and, on some cars, one row under it, which a mod shop refuses. Save Garage adds cars
  // without one now, and "untrack" takes one out of a car parked in a garage (read()'s trackerKind, trackerEdit and
  // trackerWhy). someasshole tested taking both out on a PS5; Save Garage's own edits were tested on the owner's PS5 on
  // 5 Dec 2026: a Toros, a V-STR and a Police '19 Buffalo added before Randy's Mamba mission, and Remove tracker on a
  // 1.49.0 Toros a mod shop had refused and on the police '19 Buffalo and Tempesta, all taken by a mod shop with no
  // tracker message. Replaces 1.50.0's first note (a mod shop won't take police or emergency cars at all), a guess
  const GA_TRACKER_KIND = {advanced: 'This car has an advanced tracker, so a mod shop can refuse it.',
    integrated: 'This car has a standard tracker, so a mod shop can refuse it.'};
  const GA_TRACKER_ADDS = 'Save Garage adds it without a tracker, so a mod shop should customise it.';
  const GA_TRACKER_TESTED = 'Tested on a PS5: a mod shop took cars Save Garage added without a tracker, and cars it took the tracker out of (someasshole found what a tracker is).';
  const GA_TRACKER_WHY = {not_parked: 'Save Garage takes a tracker out only of a car parked in one of your garages.'};
  const GA_TRACKER_CANT = 'Save Garage can’t take this tracker out: the car’s record isn’t laid out the way it expects.';
  // the note on a car with a tracker: what it has, or that it comes out with this edit, and why not when it can't
  function gaTrackerNote(file, v) {
    if (!v?.trackerKind) return '';
    const on = !!(v.key && gaDraft(file).untrack[v.key]);
    const what = on ? 'The tracker comes out when you save.' : GA_TRACKER_KIND[v.trackerKind] || GA_TRACKER_KIND.advanced;
    const why = v.trackerEdit ? ` ${GA_TRACKER_TESTED}` : ` ${GA_TRACKER_WHY[v.trackerWhy] || GA_TRACKER_CANT}`;
    return `<p class="note${on ? '' : ' warn'} ga-car-meta ga-tracker-note">${what}${why}</p>`;
  }
  // the note on a police car picked to add, or to replace a car: it goes in without a tracker
  const gaAddNote = police => police ? `<p class="note ga-car-meta ga-tracker-note">${GA_TRACKER_ADDS} ${GA_TRACKER_TESTED}</p>` : '';


  // the cars, the bytes and inventory slots the picks add, as garage.py writes them (to within a few bytes a row)
  function gaEstimate(file) {
    const G = S.garage[file], g = gaDraft(file), out = {rows: 0, bytes: 0};
    if (!G || G.problem) return out;
    const X = gaIndex(G);
    const row = (vehicle, eq) => { out.rows++; out.bytes += vehicle ? 128 : 50 + (eq ? -1 : 0); out.bytes += 5; };   // a row's columns, its Items entry
    const record = bytes => { out.bytes += 100 + Math.round(3.57 * bytes); };       // {id, version, crc, bytes} as JSON
    const plan = gaPlan(file);
    for (const pid of plan.gives) {
      const p = X.props.get(pid), n = (p.garages || []).length;
      const rows = p.kind === 'impound' ? 6 : p.kind === 'story' ? 1 : 1 + 2 * n;
      for (let i = 0; i < rows; i++) row(false);
      out.bytes += 22 * (1 + (p.kind === 'impound' ? 3 : n));                       // the property and its containers in ParentGuids
      // a garage Vice City Real Estate sells gets a $0 entry in the bank's history, but the list keeps 100 and the oldest
      // goes, so it adds next to nothing once a save has a hundred
    }
    const firstIn = new Set();
    for (const a of Object.values(g.add)) {
      const m = X.byId.get(a.model);
      if (a.edition) {
        row(true); row(false, true); row(false, true); row(false, true); out.bytes += 22;
        if (a.record === 'donor') record(700);
        continue;
      }
      row(true);
      // a police look: the rows a game-made car of the model has (the Tempesta's 27) and a record of the patrol car's parts
      const pv = a.police && a.variant ? gaVariant(m, a.variant) : null;              // a police variant: its own rows and record
      const kids = pv ? pv.rows : a.police && m?.policeLook ? (m.policeRows ?? m.childRows) : typeof m?.childRows === 'number' ? m.childRows : (m?.trunk ? 1 : 0);
      for (let i = 0; i < kids; i++) row(false, i === 0 && !!m?.registered);
      if (kids) out.bytes += 22;                                                    // the car enters ParentGuids once it has child rows
      if (a.record === 'donor' && pv) record(pv.bytes || 700);
      else if (a.record === 'donor' && a.police && m?.policeLook) record(m.policeBytes || 700);
      else if (a.record === 'donor' && m?.donor) record(m.donor.bytes);
      const o = a.spot && plan.spots.get(a.spot), gk = o ? o.garage.key : null;
      if (gk && !firstIn.has(gk) && !o.garage.spots.some(x => x.car?.v)) { firstIn.add(gk); out.bytes += 22; }   // the garage's first car
    }
    for (const ids of Object.values(g.upgrades || {})) {
      for (let i = 0; i < (ids || []).length; i++) { row(false); out.bytes += 16; }   // one main row plus 4 bytes in the vehicle record
    }
    if (g.tracker) out.bytes += 112;                                                // the tracker removal: two content bools, no rows
    return out;
  }
  // the size limit is the Autosave's only (its fixed 2 MiB slot, savedit.AUTOSAVE_MAX): when the open save is the Autosave
  // and an edit passes it, a side note says manual saves have none, and offers Copy to other saves when there is a manual
  // save to copy to
  const AUTOSAVE = 'sdimg_sce_sdmemory';
  const tooBig = code => code === 'save_autosave_too_big' || code === 'autosave_too_big';
  function autosaveNote(file) {
    if (file !== AUTOSAVE) return '';
    const manual = (S.state?.slots || []).some(x => x.file !== AUTOSAVE);
    return `<div class="callout info autosave-tip">Manual saves don’t have this limit. In the game, make a manual save (pause menu, Game, Save), then open that save here and pick the same changes.${manual
      ? ` <button class="btn small" data-act="copy-open-manual">${ic('copy')}Copy these edits to a manual save</button>` : ''}</div>`;
  }
  // the whole save after the Wardrobe and Garage picks: what they add, the size, and the Autosave's limit
  function editSize(file) {
    const R = S.items[file], G = S.garage[file], s = slotOf(file);
    const wd = R && WDX && !R.failed ? ['lucia', 'jason'].reduce((a, w) => a + wdEstimate(file, w).bytes, 0) : 0;
    const add = wd + (G && !G.failed ? gaEstimate(file).bytes : 0) + CONS_ROW_BYTES * (consRows(file, 'lucia') + consRows(file, 'jason') + missingAmmoRows(file, 'lucia') + missingAmmoRows(file, 'jason')) + ofBytes(file);
    const base = R?.size || G?.size || s?.size || 0;
    return {add, size: base + add + (add ? 16 : 0), limit: R?.sizeLimit ?? G?.sizeLimit ?? s?.sizeLimit ?? null};
  }
  // Lucia's inventory slots after every pick: the Garage's rows and her Wardrobe rows go in the same inventory
  function luciaSlots(file) {
    const R = S.items[file], G = S.garage[file], c = R && !R.failed ? wdChar(file, 'lucia') : null;
    const base = c && !c.problem ? c.items : G && !G.failed && !G.problem ? G.items : null;
    if (base == null) return null;
    return base + (c && !c.problem && WDX ? wdEstimate(file, 'lucia').rows : 0) + (G && !G.failed && !G.problem ? gaEstimate(file).rows : 0) + consRows(file, 'lucia')
      + missingAmmoRows(file, 'lucia') + ofRows(file, 'lucia');
  }

  // live capacity HUD: vehicles, free spots, inventory slots, and size / picked edits with limits
  function gaSummary(s, plan) {
    const G = S.garage[s.file], g = gaDraft(s.file), n = gaCount(g), z = editSize(s.file), slots = luciaSlots(s.file);
    const cars = gaVehicles(s.file, plan), max = G.maxVehicles || 40, itemMax = G.itemMax || 5328;
    const adds = Object.keys(g.add || {}).length, rems = Object.keys(g.remove || {}).length;
    const totalSpots = [...plan.spots.values()].filter(o => !o.garage.ambient && o.garage.kind !== 'impound').length;
    const usedSpots = Math.max(0, totalSpots - plan.free);
    const bar = (val, lim, cls = '') => {
      const pct = lim > 0 ? Math.min(100, Math.round(100 * val / lim)) : 0;
      const tone = val > lim ? 'is-over' : pct >= 85 ? 'is-warn' : cls;
      return `<span class="ga-bar" aria-hidden="true"><span class="${tone}" style="width:${pct}%"></span></span>`;
    };
    const delta = [adds ? `+${nf.format(adds)}` : '', rems ? `−${nf.format(rems)}` : ''].filter(Boolean).join(' · ');
    const carsLeft = esc(`${nf.format(Math.max(0, max - cars))} free`);
    const carSub = delta ? `<span data-no-i18n>${esc(delta)}</span> · <span>${carsLeft}</span>` : carsLeft;
    const tiles = [
      `<span class="ga-stat${cars > max ? ' is-over' : ''}"><span class="ga-stat-top"><span class="lbl">Vehicles</span><b class="fig">${esc(`${nf.format(cars)} of ${nf.format(max)}`)}</b></span>${bar(cars, max)}<small>${carSub}</small></span>`,
      `<span class="ga-stat"><span class="ga-stat-top"><span class="lbl">Free spots</span><b class="fig" data-no-i18n>${nf.format(plan.free)}</b></span>${bar(usedSpots, totalSpots || 1, 'is-cool')}<small>${totalSpots ? esc(`${nf.format(usedSpots)} of ${nf.format(totalSpots)} used`) : 'No garages yet'}</small></span>`,
      slots != null ? `<span class="ga-stat${slots > itemMax ? ' is-over' : ''}"><span class="ga-stat-top"><span class="lbl">Inventory slots</span><b class="fig">${esc(`${nf.format(slots)} of ${nf.format(itemMax)}`)}</b></span>${bar(slots, itemMax, 'is-cool')}<small>${esc(`${nf.format(Math.max(0, itemMax - slots))} free`)}</small></span>` : '',
      z.limit
        ? `<span class="ga-stat${z.size > z.limit ? ' is-over' : n ? ' is-active' : ''}"><span class="ga-stat-top"><span class="lbl">Size</span><b class="fig">${esc(`${mb(z.size)} / ${mb(z.limit)} MB`)}</b></span>${bar(z.size, z.limit)}<small>${z.add ? esc(`About ${kb(z.add)} KB more, ${mb(z.size)} MB in all`) : n ? esc(`${nf.format(n)} picked`) : esc(`The Autosave can hold at most ${mb(z.limit)} MB.`)}</small></span>`
        : `<span class="ga-stat${n ? ' is-active' : ''}"><span class="ga-stat-top"><span class="lbl">Picked</span><b class="fig" data-no-i18n>${nf.format(n)}</b></span>${bar(n ? 1 : 0, 1, 'is-gold')}<small>${z.add ? esc(`About ${kb(z.add)} KB more, ${mb(z.size)} MB in all`) : n ? esc(n === 1 ? '1 change not saved yet' : `${nf.format(n)} changes not saved yet`) : 'No changes yet'}</small></span>`,
    ].filter(Boolean);
    const warn = [];
    if (z.limit && z.add && z.size > z.limit) warn.push(`<div class="callout danger">${esc(`The Autosave can hold at most ${mb(z.limit)} MB. That’s more than the Autosave can take. Pick fewer cars and garages, or add them to a manual save instead.`)}</div>${autosaveNote(s.file)}`);
    if (cars > max) warn.push(`<div class="callout danger">${esc(`More than the ${nf.format(max)} vehicles the phone lists. Pick fewer cars.`)}</div>`);
    if (slots != null && slots > itemMax) warn.push(`<div class="callout danger">${esc(`There isn’t room in the inventory for all of these. Save Garage fills a character’s inventory up to ${nf.format(itemMax)} slots, the most a save has been tested with on a PS5. Pick fewer.`)}</div>`);
    return `<div class="wd-stats ga-hud">${tiles.join('')}</div>${warn.join('')}`;
  }

  // the garages the save owns (and the ones given in this edit), each spot with what stands in it; then the cars that
  // aren't in a spot: personal cars, impounded ones and edition cars waiting for delivery
  // a spot's and a garage's element ids: the "parked here" links go to the spot, the spot's buttons name both
  const gaSid = id => 'ga-s-' + String(id).replace(/[^0-9a-z]/gi, '-');
  const gaGid = key => 'ga-g-' + String(key).replace(/[^0-9a-z]/gi, '-');
  // Parked-car customization summary strip: compact plate tag + installed/pending upgrade chips at a glance
  function gaCarMeta(file, v, open) {
    const G = S.garage[file], g = gaDraft(file), pills = [];
    const plateEdit = v.key && g.plates[v.key], shownPlate = plateEdit ? plateEdit.to : v.plate;
    if (shownPlate) {
      pills.push(`<span class="ga-mini-plate${plateEdit ? ' is-edited' : ''}"${v.key ? ` id="ga-mp-${esc(v.key)}"` : ''} data-no-i18n dir="ltr" title="${esc(T('License plate'))}">${esc(shownPlate)}</span>`);
    }
    if (v.upgradeEdit && v.key && v.upgrades) {
      const items = G?.upgrades?.items || [];
      const have = v.upgrades.installed || [], picked = g.upgrades[v.key] || [];
      if (items.length && have.length >= items.length) {
        pills.push(`<span class="ga-mod-chip is-done">${ic('check')}All upgrades</span>`);
      } else {
        for (const id of have) pills.push(`<span class="ga-mod-chip is-have">${ic('check')}${esc(GA_UP_LABELS[id] || id)}</span>`);
        for (const id of picked) pills.push(`<span class="ga-mod-chip is-new">+ ${esc(GA_UP_LABELS[id] || id)}</span>`);
        if (!have.length && !picked.length) pills.push('<span class="ga-mod-chip is-stock">Stock</span>');
      }
    }
    // a police variant (garage.py POLICE VARIANTS): the game's name for it, read from its parts
    if (v.policeVariantLabel) pills.push(`<span class="ga-mod-chip is-part" data-no-i18n>${esc(v.policeVariantLabel)}</span>`);
    const extra = (v.installedParts || []).length;
    if (extra && !open) pills.push(`<span class="ga-mod-chip is-part">${esc(extra === 1 ? '1 part' : `${extra} parts`)}</span>`);
    // the red tag (garage.py RED TAG): the bit the game sets on a car it hasn't registered to the player, which
    // Save Garage 1.42.2 to 1.44.1 wrote on every car it added; only an added car's can be cleared here
    // (1.46.0: no red tag chip. A PS5 test showed that bit doesn't cause the red tag: a car added the 1.44.1 way, with
    // it set, had no tag and took mods. Cars added by 1.42.2 and later aren't tagged; see GA_TAG_NOTE.)
    return pills.length ? `<div class="ga-car-meta">${pills.join('')}</div>` : '';
  }
  function gaCarStagedCount(file, v) {
    if (!v?.key) return 0;
    const g = gaDraft(file);
    return (g.plates[v.key] ? 1 : 0) + (g.upgrades[v.key] || []).length;
  }
  // Remove, Replace, and Customize controls for a car parked in a garage spot
  function gaCarActions(file, v, o, sid) {
    const g = gaDraft(file), ident = v.key || o.id, spot = esc(o.id);
    if (g.remove[o.id]) return `<div class="ga-car-acts"><span class="ga-flag warn">Removed</span><button class="btn small quiet" data-act="ga-rmcar" data-spot="${spot}" aria-describedby="${sid}-n">${ic('restore')}Keep this car</button></div>`;
    if (g.replace[o.id]) return `<div class="ga-car-acts"><button class="btn small quiet" data-act="ga-repl-undo" data-spot="${spot}" aria-describedby="${sid}-n">${ic('restore')}Keep this car</button></div>`;
    const replacing = S.ga.replaceFor && S.ga.replaceFor.file === file && S.ga.replaceFor.spot === o.id;
    const canReplace = v.where === 'garage';
    const canCustom = !!(v.plateEdit || v.upgradeEdit || (v.installedParts || []).length);
    const open = !!S.ga.open[`${file}:${o.id}`];
    const staged = gaCarStagedCount(file, v);
    const custBtn = canCustom
      ? `<button class="btn small quiet ga-cust-btn${open ? ' is-open' : ''}${staged ? ' has-edits' : ''}" data-act="ga-customize" data-spot="${spot}" aria-expanded="${open}" aria-controls="${sid}-mod" aria-describedby="${sid}-n">${ic('gauge')}Customize${staged ? `<span class="ga-cust-n">${staged}</span>` : ''}${ic('chevron-down')}</button>`
      : '';
    const untagBtn = false && v.untagEdit && v.key
      ? `<button class="btn small quiet ga-untag${g.untag[v.key] ? ' is-on' : ''}" data-act="ga-untag" data-key="${esc(v.key)}" aria-pressed="${!!g.untag[v.key]}" aria-describedby="${sid}-n">${ic('restore')}${g.untag[v.key] ? 'Keep the red tag' : 'Clear the red tag'}</button>`
      : '';
    // the tracker removal of this car (garage.py REMOVE TRACKER): only where read() offers it
    const trackBtn = v.trackerEdit && v.key
      ? `<button class="btn small quiet ga-untrack${g.untrack[v.key] ? ' is-on' : ''}" data-act="ga-untrack" data-key="${esc(v.key)}" aria-pressed="${!!g.untrack[v.key]}" aria-describedby="${sid}-n">${ic('restore')}${g.untrack[v.key] ? 'Keep the tracker' : 'Remove tracker'}</button>`
      : '';
    return `<div class="ga-car-acts">${custBtn}${untagBtn}${trackBtn}
      ${canReplace ? `<button class="btn small quiet ga-repl${replacing ? ' is-on' : ''}" data-act="ga-replace" data-spot="${spot}" data-ident="${esc(ident)}" aria-pressed="${!!replacing}" aria-describedby="${sid}-n">${ic('refresh')}${replacing ? 'Choosing…' : 'Replace'}</button>` : ''}
      <button class="btn small quiet ga-danger" data-act="ga-rmcar" data-spot="${spot}" data-ident="${esc(ident)}" aria-describedby="${sid}-n">Remove</button></div>`;
  }
  // Quick bulk toolbar for parked-car performance upgrades
  function gaUpgradeBar(file, plan) {
    const g = gaDraft(file);
    let eligible = 0, missing = 0, staged = 0;
    for (const o of plan.spots.values()) {
      const v = o.car?.v;
      if (!v || !v.upgradeEdit || !v.key || g.remove[o.id] || g.replace[o.id]) continue;
      const can = v.upgrades?.canAdd || [];
      if (!can.length) continue;
      eligible++;
      const cur = new Set(g.upgrades[v.key] || []);
      for (const id of can) { if (cur.has(id)) staged++; else missing++; }
    }
    if (!eligible) return '';
    return `<div class="ga-up-bar"><span class="ga-up-bar-txt">${ic('gauge')}<span><b>${esc(eligible === 1 ? '1 parked car' : `${nf.format(eligible)} parked cars`)}</b> can take Turbo, Transmission or Nitrous.</span></span>
      <span class="ga-up-bar-acts">${missing ? `<button type="button" class="btn small" data-act="ga-up-all">${ic('plus')}Upgrade all parked cars</button>` : ''}
      ${staged ? `<button type="button" class="btn small quiet" data-act="ga-up-clear">${ic('restore')}Undo upgrades</button>` : ''}</span></div>`;
  }
  // the red tag, after the 1.45.0 PS5 test (a car added the 1.44.1 way had no tag and took mods): what to do about an
  // old car that has one. The 1.45.0 bar and per-car button that cleared a save bit are gone: that bit isn't the cause.
  const GA_TAG_NOTE = 'Cars added by Save Garage 1.42.2 or later don’t get the red tag. If a car added by an older version has one and can’t be customised, remove it here and add it again.';
  const GA_TAG_HELP = {
    added: 'Earlier Save Garage versions and other editors set a flag on the cars they added that the game sets only on a car it hasn’t registered to you. It is the likeliest cause of the red tag that stops a car being customised.',
    game: 'The game itself set this flag. Save Garage leaves it alone.'};
  function gaTagBar(file, plan) {
    const G = S.garage[file], g = gaDraft(file);
    const cars = [...plan.spots.values()].map(o => o.car?.v).filter(v => v && v.untagEdit && v.key && !g.remove[v.spotId] && !g.replace[v.spotId]);
    if (!cars.length) return '';
    const staged = cars.filter(v => g.untag[v.key]).length;
    return `<div class="callout ga-tag-bar"><p><b>${esc(cars.length === 1 ? '1 added car has the red tag flag.' : `${nf.format(cars.length)} added cars have the red tag flag.`)}</b> ${riskTag('experimental')}</p>
      <p>${esc(GA_TAG_HELP.added)} ${esc('Clearing it changes only that flag. Not tested on a PS5 yet: clear it on one car, load the game and check the car at a mod shop before you clear the rest.')}</p>
      <span class="ga-up-bar-acts">${staged < cars.length ? `<button type="button" class="btn small" data-act="ga-untag-all">${ic('restore')}Clear the red tag on all</button>` : ''}
      ${staged ? `<button type="button" class="btn small quiet" data-act="ga-untag-none">Keep the red tags</button>` : ''}</span></div>`;
  }
  // one card a property (1.48.0): group a property's garage and its non-mirrored parking spots together
  function gaPropGroups(plan) {
    const mirror = (main, o) => !!(main && o.car?.taken && main.spots.some(m => m.index === o.index && (m.car?.v?.where === 'exclusive' || m.car?.pick?.edition)));
    const sorted = x => [...x.spots].sort((a, b) => a.index - b.index);
    const byProp = new Map();
    for (const x of plan.garages) { if (!byProp.has(x.pid)) byProp.set(x.pid, []); byProp.get(x.pid).push(x); }
    return [...byProp.entries()].map(([pid, xs]) => {
      const main = xs.find(x => !x.ambient) || null, parks = xs.filter(x => x.ambient), head = main || parks[0];
      const mainSpots = main ? sorted(main) : [];
      const parkLists = parks.map(x => [x, sorted(x).filter(o => !mirror(main, o))]).filter(([, spots]) => spots.length);
      const allSpots = [...mainSpots, ...parkLists.flatMap(([, spots]) => spots)];
      return {pid, xs, main, head, mainSpots, parkLists, allSpots, planned: xs.some(x => x.planned)};
    });
  }
  function gaGarages(s, plan) {
    const G = S.garage[s.file];
    const groups = gaPropGroups(plan);
    const placed = new Set([...plan.spots.values()].filter(o => o.car?.v).map(o => o.car.v));
    const loose = (G.vehicles || []).filter(v => !placed.has(v));
    const edLoose = Object.values(gaDraft(s.file).add).filter(a => a.edition && !plan.spots.has(`${(G.editionCars || []).find(e => e.model === a.model)?.garage}:0`));
    const looseCount = loose.length + edLoose.length;
    const gk = S.ga.garageKey && (S.ga.garageKey === '__loose' ? looseCount > 0 : groups.some(x => x.pid === S.ga.garageKey)) ? S.ga.garageKey : '';
    const locPills = [
      `<button type="button" class="ga-pill${!gk ? ' is-on' : ''}" data-act="ga-gfilter" data-key="" aria-pressed="${!gk}"><span>All</span><span class="n" data-no-i18n>${nf.format((G.vehicles || []).length)}</span></button>`,
      ...groups.map(grp => {
        const used = grp.allSpots.filter(o => o.car).length, tot = grp.allSpots.length;
        return `<button type="button" class="ga-pill${gk === grp.pid ? ' is-on' : ''}${grp.planned ? ' is-new' : ''}" data-act="ga-gfilter" data-key="${esc(grp.pid)}" aria-pressed="${gk === grp.pid}">${gaPropIn(grp.head.prop)}${!grp.main ? '<span> · </span><span>Parking</span>' : ''}<span class="n" data-no-i18n>${nf.format(used)}/${nf.format(tot)}</span></button>`;
      }),
      looseCount ? `<button type="button" class="ga-pill${gk === '__loose' ? ' is-on' : ''}" data-act="ga-gfilter" data-key="__loose" aria-pressed="${gk === '__loose'}"><span>Not in a garage</span><span class="n" data-no-i18n>${nf.format(looseCount)}</span></button>` : '',
    ].filter(Boolean).join('');
    return `<div class="group ga-own"><div class="section-head"><h3>Your garages</h3>${riskTag('tested')}
        <p id="ga-plate-help">Select Customize on a parked car to change its plate or install Turbo, Transmission, and Nitrous — confirmed on a PS5. Plates take up to 3 letters or numbers on each side of the state emblem (3 on the right). Engine stages and visual mods vary by vehicle and aren’t editable yet.</p></div>
      <p class="note">${esc(T(GA_TAG_NOTE))}</p>
      <div class="ga-mine-bar">
        <span class="search ga-mine-search">${ic('search')}<input type="search" id="ga-mine-q" placeholder="Search your vehicles, plates or garages" aria-label="Search your vehicles" value="${esc(S.ga.mineQ || '')}" data-ga-mine-q><kbd class="kbd" data-no-i18n aria-hidden="true">/</kbd></span>
        <div class="ga-loc-pills" role="group" aria-label="Filter by location">${locPills}</div>
      </div>
      <div id="ga-mine-body">${gaMineBody(s, plan)}</div>
    </div>`;
  }

  function gaMineBody(s, plan) {
    const G = S.garage[s.file], X = gaIndex(G), exp = gaExpOn(s.file), target = gaTarget(s.file, plan);
    const room = gaVehicles(s.file, plan) < (G.maxVehicles || 40);
    const carName = m => m ? `<span class="nm" data-no-i18n>${esc(m.label || m.name || m.model)}</span>` : '';
    const g = gaDraft(s.file);
    const qWords = (S.ga.mineQ || '').trim().toLowerCase().split(/\s+/).filter(Boolean);
    const matchesQ = txt => !qWords.length || qWords.every(w => txt.includes(w));
    const groups = gaPropGroups(plan);
    const placed = new Set([...plan.spots.values()].filter(o => o.car?.v).map(o => o.car.v));
    const loose = (G.vehicles || []).filter(v => !placed.has(v));
    const edLoose = Object.values(g.add).filter(a => a.edition && !plan.spots.has(`${(G.editionCars || []).find(e => e.model === a.model)?.garage}:0`));
    const looseCount = loose.length + edLoose.length;
    const gk = S.ga.garageKey && (S.ga.garageKey === '__loose' ? looseCount > 0 : groups.some(x => x.pid === S.ga.garageKey)) ? S.ga.garageKey : '';

    const spotCard = (x, o) => {
      const c = o.car, m = c?.v ? X.byId.get(c.v.model) || {label: c.v.label} : c?.pick ? X.byId.get(c.pick.model) : null, sid = gaSid(o.id), on = target === o.id;
      const rm = c?.v && g.remove[o.id], rep = c?.v && g.replace[o.id], repM = rep ? X.byId.get(rep.model) : null;
      const open = !!(c?.v && !rm && !rep && S.ga.open[`${s.file}:${o.id}`]);
      const dirtyCar = !!(c?.v && ((c.v.plateEdit && g.plates[c.v.key]) || (c.v.upgradeEdit && (g.upgrades[c.v.key] || []).length) || (c.v.untagEdit && g.untag[c.v.key]) || (c.v.trackerEdit && g.untrack[c.v.key])));
      if (!c) {
        if (qWords.length) return '';
        const canHere = (!x.ambient || exp) && x.kind !== 'impound';
        return `<li id="${sid}" tabindex="-1" class="ga-vcard is-free${on ? ' is-target' : ''}">
          <div class="ga-vcard-empty">
            <span class="ga-spot-badge" id="${sid}-n">${esc(`Spot ${o.index + 1}`)}</span>
            <span class="ga-empty-ic" aria-hidden="true">${ic('car')}</span>
            <span class="ga-free">${on ? 'Next car goes here' : 'Free'}</span>
            ${canHere ? `<button class="btn small ${on ? 'primary' : 'quiet'} ga-here" data-act="ga-here" data-spot="${esc(o.id)}" aria-pressed="${on}"
              aria-describedby="${sid}-n ${gaGid(x.key)}" ${room ? '' : 'disabled'}>${ic('plus')}Add a car here</button>` : ''}
          </div></li>`;
      }
      if (c.taken) {
        if (qWords.length) return '';
        return `<li id="${sid}" tabindex="-1" class="ga-vcard is-free is-taken-slot"><div class="ga-vcard-empty"><span class="ga-spot-badge" id="${sid}-n">${esc(`Spot ${o.index + 1}`)}</span><span class="ga-free">Taken</span></div></li>`;
      }
      const searchStr = `${m?.label || ''} ${m?.name || ''} ${c.v?.plate || ''} ${repM?.label || ''} ${gaPropText(x.prop)} spot ${o.index + 1}`.toLowerCase();
      if (!matchesQ(searchStr)) return '';
      const topRight = [
        c?.pick ? '<span class="ga-flag new">Will be added</span>' : '',
        rm ? '<span class="ga-flag warn">Will be removed</span>' : '',
        rep ? '<span class="ga-flag new">Will be replaced</span>' : '',
        c?.v && c.v.where === 'exclusive' && !c.v.record ? '<span class="ga-flag">Waiting for delivery</span>' : '',
        dirtyCar ? '<span class="ga-flag new">Will be changed</span>' : '',
        c?.v && c.v.modded ? `<span class="ga-flag is-modded"${c.v.slotModel ? ` title="${esc(`${T('Its inventory slot is for another model:')} ${c.v.slotModel}`)}"` : ''}>Modded</span>` : '',
      ].filter(Boolean).join('');
      // a car of a model Save Garage no longer adds (garage.py HELD BACK: the CR5013 crashed the game when called): say
      // so on the car, which Remove takes out
      const meta = (c?.v && !rm && !rep ? gaCarMeta(s.file, c.v, open) : '')
        + (c?.v?.heldBack && !rm && !rep ? `<p class="note warn ga-car-meta ga-held">${GA_HELD}</p>` : '')
        + (c?.v && !rm && !rep ? gaTrackerNote(s.file, c.v) : rep ? gaAddNote(rep.police) : c?.pick ? gaAddNote(c.pick.police) : '');
      const panel = open ? gaCustomizePanel(s.file, c.v, o, sid) : '';
      const cls = c.pick || rep || dirtyCar ? 'is-new' : rm ? 'is-removing' : 'is-taken';
      const subLine = m?.class ? `<span class="ga-vcard-sub">${esc(gaClass(m.class))}</span>` : '';
      return `<li id="${sid}" tabindex="-1" class="ga-vcard ${cls}${on ? ' is-target' : ''}${open ? ' is-open' : ''}">
        <div class="ga-vcard-top">
          <div class="ga-vcard-media">${gaPic(m, 'ga-vcard-pic')}
            <span class="ga-spot-badge" id="${sid}-n">${esc(`Spot ${o.index + 1}`)}</span>
            ${topRight ? `<div class="ga-vcard-badges">${topRight}</div>` : ''}</div>
          <div class="ga-vcard-body">
            <div class="ga-vcard-title">${carName(m)}${subLine}${gaM3d(m)}</div>
            ${rep ? `<div class="ga-repl-banner">${ic('arrow-right', true)}${carName(rep.police ? {label: rep.label} : repM || {label: rep.label || rep.model})}</div>` : ''}
            ${meta}
            ${c?.v ? gaCarActions(s.file, c.v, o, sid) : c?.pick ? `<div class="ga-car-acts"><button class="btn small quiet" data-act="ga-remove" data-key="${esc(c.key)}">${ic('restore')}Remove</button></div>` : ''}
          </div>
        </div>${panel}</li>`;
    };

    const capFlag = (x, spots) => { const freeN = spots.filter(o => !o.car).length, totalN = spots.length;
      return x.kind !== 'impound' && totalN ? `<span class="ga-flag${freeN ? ' free' : ''}">${freeN ? esc(`${nf.format(freeN)} / ${nf.format(totalN)} free`) : 'Full'}</span>` : ''; };
    const shownGroups = gk === '__loose' ? [] : groups.filter(grp => !gk || grp.pid === gk);
    const garageSections = shownGroups.map(grp => {
      const mainItems = grp.main ? grp.mainSpots.map(o => spotCard(grp.main, o)).filter(Boolean) : [];
      const parkBlocks = grp.parkLists.map(([x, spots]) => [x, spots, spots.map(o => spotCard(x, o)).filter(Boolean)]).filter(([, , items]) => items.length);
      if (qWords.length && !mainItems.length && !parkBlocks.length) return '';
      const totalN = grp.allSpots.length, usedN = grp.allSpots.filter(o => o.car).length;
      const pct = totalN ? Math.round(100 * usedN / totalN) : 0;
      const headFlags = grp.main ? capFlag(grp.main, grp.mainSpots) : capFlag(grp.head, grp.parkLists[0]?.[1] || []) + '<span class="ga-flag">Parking</span>';
      const body = mainItems.length ? `<ol class="ga-spot-grid">${mainItems.join('')}</ol>` : '';
      const parking = parkBlocks.map(([x, spots, items]) => grp.main
        ? `<div class="ga-park-head" id="${gaGid(x.key)}"><span class="ga-park-nm">Parking</span><span class="ga-flags">${capFlag(x, spots)}</span></div><ol class="ga-spot-grid">${items.join('')}</ol>`
        : `<ol class="ga-spot-grid">${items.join('')}</ol>`).join('');
      return `<section class="ga-gsec${grp.planned ? ' is-new' : ''}${grp.main ? '' : ' is-parking'}">
        <div class="ga-gsec-head" id="${gaGid(grp.head.key)}">
          <div class="ga-gsec-title">${gaPropTitle(grp.head.prop)}<span class="ga-flags">${headFlags}${grp.planned ? '<span class="ga-flag new">Will be given</span>' : ''}</span></div>
          ${totalN && grp.head.kind !== 'impound' ? `<span class="ga-gcap" aria-hidden="true"><span class="ga-bar"><span class="is-cool" style="width:${pct}%"></span></span><small>${nf.format(usedN)}/${nf.format(totalN)}</small></span>` : ''}
        </div>
        ${body}${parking}</section>`;
    }).filter(Boolean).join('');

    // Phone-list, personal, impounded & edition-waiting vehicles as visual 16:9 cards with #86 Remove controls and quick filters
    let looseSection = '';
    if ((!gk || gk === '__loose') && looseCount) {
      const lfCounts = {
        '': looseCount,
        pool: loose.filter(v => v.where === 'storage' && v.storage === 'pool').length,
        personal: loose.filter(v => v.where === 'storage' && v.storage !== 'pool').length,
        impound: loose.filter(v => v.where === 'impound').length,
        exclusive: loose.filter(v => v.where === 'exclusive').length + edLoose.length,
        jason: loose.filter(v => v.owner === 'jason').length,
        lucia: loose.filter(v => v.owner === 'lucia').length,
        modded: loose.filter(v => v.modded).length,
      };
      const lf = S.ga.looseFilter && lfCounts[S.ga.looseFilter] ? S.ga.looseFilter : '';
      const matchLf = v => !lf || (lf === 'pool' ? v.where === 'storage' && v.storage === 'pool'
        : lf === 'personal' ? v.where === 'storage' && v.storage !== 'pool'
        : lf === 'jason' || lf === 'lucia' ? v.owner === lf
        : lf === 'modded' ? !!v.modded
        : v.where === lf);
      const lfDefs = [
        ['', 'All', ''], ['pool', 'Phone list', ''], ['personal', 'Personal vehicle', ''],
        ['impound', 'Impounded', ''], ['exclusive', 'Edition car', ''],
        ['jason', 'Jason', ' is-jason'], ['lucia', 'Lucia', ' is-lucia'], ['modded', 'Modded', ' is-modded'],
      ];
      const shownDefs = lfDefs.filter(([k]) => k === '' || lfCounts[k] > 0);
      const lfBar = shownDefs.length > 2
        ? `<div class="ga-loose-filters" role="group" aria-label="Filter vehicles not in a garage">${shownDefs.map(([k, lab, cls]) => `
            <button type="button" class="ga-pill small${cls}${lf === k ? ' is-on' : ''}" data-act="ga-lfilter" data-filter="${k}" aria-pressed="${lf === k}"><span>${lab}</span><span class="n" data-no-i18n>${nf.format(lfCounts[k])}</span></button>`).join('')}</div>` : '';

      const looseCards = loose.map((v, idx) => {
        if (!matchLf(v)) return '';
        const m = X.byId.get(v.model) || {label: v.label};
        const searchStr = `${m.label || ''} ${m.name || ''} ${v.plate || ''} ${v.owner || ''} ${v.modded ? 'modded' : ''} ${gaLooseWhere(v)}`.toLowerCase();
        if (!matchesQ(searchStr)) return '';
        const rid = gaLooseId(v), rm = !!(rid && g.remove[rid]);
        const lid = 'ga-l-' + (rid ? String(rid).replace(/[^0-9a-z]/gi, '-') : idx);
        const ownerTag = v.owner === 'jason' ? '<span class="ga-flag is-jason">Jason</span>' : v.owner === 'lucia' ? '<span class="ga-flag is-lucia">Lucia</span>' : '';
        const modTag = v.modded ? `<span class="ga-flag is-modded"${v.slotModel ? ` title="${esc(`${T('Its inventory slot is for another model:')} ${v.slotModel}`)}"` : ''}>Modded</span>` : '';
        const plateTag = v.plate && !rm ? `<span class="ga-mini-plate" data-no-i18n dir="ltr" title="${esc(T('License plate'))}">${esc(v.plate)}</span>` : '';
        const activeTag = v.tracked ? `<span class="ga-flag is-active" title="${esc(T('Currently active or last driven in game'))}">Active car</span>` : '';
        const noRecTag = !v.record && v.where !== 'exclusive' ? `<span class="ga-flag" title="${esc(T('Without a parts record the game spawns the car without wheels.'))}">No parts record</span>` : '';
        const topRight = [rm ? '<span class="ga-flag warn">Will be removed</span>' : '', modTag, activeTag].filter(Boolean).join('');
        const metaChips = [ownerTag, plateTag, noRecTag].filter(Boolean).join('');
        const act = !rid ? ''
          : rm ? `<div class="ga-car-acts"><span class="ga-flag warn">Removed</span><button class="btn small quiet" data-act="ga-rmloose" data-rid="${esc(rid)}" aria-describedby="${lid}-n">${ic('restore')}Keep this car</button></div>`
          : `<div class="ga-car-acts"><button class="btn small quiet ga-danger" data-act="ga-rmloose" data-rid="${esc(rid)}" data-ident="${esc(rid)}" aria-describedby="${lid}-n">Remove</button></div>`;
        const warn = rm && v.tracked ? '<p class="ga-loose-warn">The game has a character driving this car. If you still use it, switch cars in the game first.</p>' : '';
        const subLine = m.class ? `<span class="ga-vcard-sub">${esc(gaClass(m.class))}</span>` : '';
        return `<li class="ga-vcard is-loose${rm ? ' is-removing' : ''}">
          <div class="ga-vcard-top">
            <div class="ga-vcard-media">${gaPic(X.byId.get(v.model), 'ga-vcard-pic')}
              <span class="ga-spot-badge">${gaLooseWhere(v)}</span>
              ${topRight ? `<div class="ga-vcard-badges">${topRight}</div>` : ''}</div>
            <div class="ga-vcard-body">
              <div class="ga-vcard-title"><span class="nm" id="${lid}-n" data-no-i18n>${esc(m.label || m.name || m.model)}</span>${subLine}${gaM3d(m)}</div>
              ${metaChips ? `<div class="ga-car-meta">${metaChips}</div>` : ''}${rm ? '' : gaTrackerNote(s.file, v)}
              ${warn}${act}
            </div>
          </div></li>`;
      }).filter(Boolean).join('')
        + ((!lf || lf === 'exclusive') ? edLoose.filter(a => matchesQ(`${X.byId.get(a.model)?.label || ''} edition waiting`.toLowerCase())).map(a => {
            const m = X.byId.get(a.model);
            return `<li class="ga-vcard is-loose is-new"><div class="ga-vcard-top"><div class="ga-vcard-media">${gaPic(m, 'ga-vcard-pic')}
              <span class="ga-spot-badge">Waiting for delivery</span><div class="ga-vcard-badges"><span class="ga-flag new">Will be added</span></div></div>
              <div class="ga-vcard-body"><div class="ga-vcard-title">${carName(m)}</div></div></div></li>`;
          }).join('') : '');

      if (looseCards || !qWords.length) {
        looseSection = `<section class="ga-gsec ga-loose-sec">
          <div class="ga-gsec-head">
            <div class="ga-gsec-title"><h4 class="nm">Not in a garage</h4><span class="ga-flags"><span class="ga-flag" data-no-i18n>${nf.format(looseCount)}</span></span></div>
            ${lfBar}
          </div>
          <p class="note ga-loose-note">Vehicles on your phone list, personal cars outside a garage, impounded cars, and edition cars waiting for delivery. Removing one frees its place among the 40 vehicles the phone lists, and leaves your completion as it is. Tested on a PS5 by NexusRisen for phone-list and modded cars; removing the car a character is driving is experimental.</p>
          ${looseCards ? `<ul class="ga-spot-grid">${looseCards}</ul>` : '<p class="note">No vehicles match this filter.</p>'}</section>`;
      }
    }

    const noGarageEmpty = !groups.length && gk !== '__loose'
      ? `<div class="empty">${ic('car')}<p>This save has no garage yet. Give one under Garages and properties.</p><div class="row"><button type="button" class="btn small primary" data-act="ga-sub" data-sub="props">${ic('plus')}Garages and properties</button></div></div>` : '';
    const nothingMatched = qWords.length && !garageSections && !looseSection
      ? '<div class="empty"><p>No vehicles match. Clear the search.</p></div>' : '';
    return `${gk !== '__loose' ? gaUpgradeBar(s.file, plan) : ''}${noGarageEmpty}${garageSections}${looseSection}${nothingMatched}`;
  }

  // the spot a car could move to: its own and every free one (a parking spot with Experimental on), by garage
  function gaSpotSelect(file, plan, key, a) {
    const exp = gaExpOn(file), opts = [`<option value="" ${a.spot ? '' : 'selected'}>${esc(T('First free spot'))}</option>`];
    for (const x of plan.garages) {
      if ((x.ambient && !exp) || x.kind === 'impound') continue;
      const ok = x.spots.filter(o => !o.car || o.car.key === key).sort((p, q) => p.index - q.index);
      if (!ok.length) continue;
      const label = gaPropText(x.prop) + (x.ambient ? ` · ${T('Parking')}` : '');   // the closed select shows the option alone: garage and spot
      opts.push(`<optgroup label="${esc(label)}">${ok.map(o => `<option value="${esc(o.id)}" ${a.spot === o.id ? 'selected' : ''}>${esc(`${label} · ${T(`Spot ${o.index + 1}`)}`)}</option>`).join('')}</optgroup>`);
    }
    return `<label class="ga-sel"><span>Spot</span><select id="ga-spot-${a.uid}" data-ga-spot="${esc(key)}">${opts.join('')}</select></label>`;
  }
  // plates as the game lays them out (garage.py's PLATES): a half of up to 3 letters or numbers either side of the state
  // emblem, which covers positions 4 and 5; a half shorter than 3 starts at its first position and ends in spaces, as the
  // game's own short half does (its placeholder BOB  RU). Built on NexusRisen's pull request #38 and HelloMoon-1's #41
  const GA_HALF = 3, GA_GAP = 2, GA_DONOR = 'SAV  GAR';                // garage.py's PLATE_HALF, PLATE_GAP and DONOR_PLATE
  const gaLay = (l, r) => l.padEnd(GA_HALF) + ' '.repeat(GA_GAP) + r.padEnd(GA_HALF);          // the plate's 8 positions
  const gaPlateText = (l, r) => gaLay(l, r).replace(/ +$/, '');                                  // the plate as read() shows it
  // what garage.py refuses two halves with (its codes), or null
  const gaPlateProblem = (l, r) => /[^A-Z0-9]/.test(l + r) ? 'plate_characters' : l.length > GA_HALF || r.length > GA_HALF ? 'plate_too_long'
    : !l || gaLay(l, r).trimEnd() === 'BOB  RU' ? 'bad_plate' : null;
  // a plate's halves as garage.py reads a plate written as text: split at the spaces, or after 3 without one
  function gaParsePlate(t) {
    t = String(t ?? '');
    if (/[^A-Z0-9 ]/.test(t)) return {l: '', r: '', error: 'plate_characters'};
    const m = /^([A-Z0-9]+)(?: +([A-Z0-9]+))?$/.exec(t);
    if (!m) return {l: '', r: '', error: 'bad_plate'};
    const [l, r] = m[2] !== undefined ? [m[1], m[2]] : m[1].length > 2 * GA_HALF ? [m[1], ''] : [m[1].slice(0, GA_HALF), m[1].slice(GA_HALF)];
    return {l, r, error: gaPlateProblem(l, r)};
  }
  // the halves of a plate read() gave, when it is in the game's layout (null for a story plate, or one another editor
  // wrote with characters under the emblem)
  function gaHalves(plate) {
    const p = String(plate || '').padEnd(8), l = p.slice(0, GA_HALF).trimEnd(), r = p.slice(GA_HALF + GA_GAP).trimEnd();
    return p.length === 8 && /^[A-Z0-9]+$/.test(l) && /^[A-Z0-9]*$/.test(r) && gaLay(l, r) === p ? {l, r} : null;
  }
  // the plate as the game lays it out: its 8 positions, the state emblem over the 4th and 5th (a character there is
  // under it, as 1.37.0's NZTEST1 was on the PS5)
  function gaPlatePic(p8) {
    const c = [...String(p8).padEnd(8).slice(0, 8)], cell = ch => `<span class="c">${ch === ' ' ? '' : esc(ch)}</span>`;
    return `${c.slice(0, 3).map(cell).join('')}<span class="em">${cell(c[3])}${cell(c[4])}<span class="seal" aria-hidden="true"></span></span>${c.slice(5).map(cell).join('')}`;
  }
  // a plate field: the two halves, the emblem between them, and the plate as the game will show it. A parked car's
  // (garage.py can change it where read() says plateEdit: a car in a garage spot whose record holds its plate) shows its
  // plate, its halves in the fields when the plate is in the game's layout; the change goes in the draft as {key, from,
  // to} by the car's record id. A car the Garage adds with a record gets Save Garage's SAV  GAR, or the plate written here
  function gaPlateField(o) {
    const {id, data, l, r, pic, describe, hold = ''} = o;
    const half = (side, value, label, ph) => `<label><span class="vh">${label}</span><input type="text" id="${id}-${side}" ${data} data-half="${side}" value="${esc(value)}"
        ${ph ? `placeholder="${ph}"` : ''} maxlength="${GA_HALF}" size="${GA_HALF}" autocomplete="off" autocapitalize="characters" spellcheck="false" data-no-i18n aria-describedby="${describe}"></label>`;
    return `<div class="ga-plate${o.pick ? ' ga-pplate' : ''}" role="group" aria-labelledby="${id}-lbl"><span class="ga-plate-lbl" id="${id}-lbl">Plate</span>
        <span class="ga-plate-row"><span class="ga-plate-in" dir="ltr">${half('l', l, 'Left of the state emblem', hold.slice(0, GA_HALF))}<span class="ga-plate-gap" aria-hidden="true"></span>${half('r', r, 'Right of the state emblem', hold.slice(GA_HALF + GA_GAP).trim())}</span>
        <span class="ga-plate-pv" id="${id}-pv" data-no-i18n dir="ltr" title="${esc(T(o.pick ? 'As written into the car record' : 'As the game shows it'))}">${gaPlatePic(pic)}</span></span></div>`;
  }
  const gaPlateErr = id => `<span class="ga-plate-err" id="${id}" role="status" hidden></span>`;
  function gaPlateCtl(file, v, sid) {
    if (!v.plateEdit || !v.key) return '';
    const p = gaDraft(file).plates[v.key], k = esc(v.key), h = p ? gaParsePlate(p.to) : gaHalves(v.plate) || {l: '', r: ''};
    // the stored plate is too short to stay (its last spot is blank): the game shows the car's registered plate instead,
    // so warn until the player sets one that sticks. Clears once they type a new plate.
    const warn = v.plateReverts && !p ? `<p class="note warn" id="ga-plate-revert-${k}">This plate is too short, so in game the car keeps its own registered plate instead. Put 3 characters on the right of the emblem (the left side can be shorter) to set one that stays, for example “AB CDE”.</p>` : '';
    return gaPlateField({id: `ga-plate-${k}`, data: `data-ga-plate="${k}"`, l: h.l, r: h.r, pic: p && !h.error ? gaLay(h.l, h.r) : v.plate || '',
      describe: `${sid}-n ga-plate-err-${k}${warn ? ` ga-plate-revert-${k}` : ''}`}) + gaPlateErr('ga-plate-err-' + k) + warn;
  }
  function gaUpgradeCtl(file, v, sid) {
    const G = S.garage[file], items = G?.upgrades?.items;
    if (!v.upgradeEdit || !v.key || !v.upgrades || !items?.length) return '';
    const k = esc(v.key), picked = new Set(gaDraft(file).upgrades[v.key] || []);
    const have = new Set(v.upgrades.installed || []), blocked = new Set(v.upgrades.blocked || []);
    const canAdd = v.upgrades.canAdd || [];
    const allPicked = canAdd.length > 0 && canAdd.every(id => picked.has(id));
    const headAct = canAdd.length
      ? (allPicked
          ? `<button type="button" class="btn small quiet" data-act="ga-up-car-clear" data-key="${k}">Clear</button>`
          : `<button type="button" class="btn small quiet" data-act="ga-up-car-all" data-key="${k}">${ic('plus')}Install all</button>`)
      : have.length >= items.length ? `<span class="ga-mod-done">${ic('check-circle')}Maxed</span>` : '';
    const tiles = items.map(it => {
      const isHave = have.has(it.id), isBlk = blocked.has(it.id), on = picked.has(it.id);
      const cls = isHave ? 'is-have' : isBlk ? 'is-blocked' : on ? 'is-on' : '';
      const state = isHave ? `${ic('check')}Installed` : isBlk ? 'Slot in use' : on ? 'Will add' : 'Add';
      const desc = it.detail || GA_UP_DETAIL[it.id] || '';
      const tip = isHave ? ' title="Already on this car"' : isBlk ? ' title="Already holds another part"' : '';
      return `<label class="ga-mod-tile ${cls}"${tip}>
        <input type="checkbox" id="ga-up-${k}-${esc(it.id)}" data-ga-up="${k}" data-ga-up-id="${esc(it.id)}" ${isHave || on ? 'checked' : ''} ${isHave || isBlk ? 'disabled' : ''}>
        <span class="ga-mod-tile-top"><span class="ga-mod-name">${esc(it.label)}</span><span class="ga-mod-st">${state}</span></span>
        ${desc ? `<span class="ga-mod-desc">${esc(desc)}</span>` : ''}</label>`;
    }).join('');
    return `<div class="ga-mod-sec"><div class="ga-mod-sec-head"><span class="ga-mod-sec-title" id="ga-up-${k}-lbl">Performance upgrades</span>${headAct}</div>
      <div class="ga-mod-grid" role="group" aria-labelledby="ga-up-${k}-lbl">${tiles}</div>
      <p class="ga-mod-note">Confirmed on a PS5. Engine stages, brakes, exhausts and visual parts aren’t editable yet.</p></div>`;
  }
  function gaCustomizePanel(file, v, o, sid) {
    const k = v.key ? esc(v.key) : '', g = gaDraft(file), secs = [];
    const upHtml = gaUpgradeCtl(file, v, sid);
    if (upHtml) secs.push(upHtml);
    if (v.plateEdit && v.key) {
      const edited = !!g.plates[v.key];
      secs.push(`<div class="ga-mod-sec"><div class="ga-mod-sec-head"><span class="ga-mod-sec-title">License plate</span>
        <button type="button" class="btn small quiet" id="ga-plate-reset-${k}" data-act="ga-plate-reset" data-key="${k}"${edited ? '' : ' hidden'}>${ic('restore')}Reset</button></div>
        ${gaPlateCtl(file, v, sid)}</div>`);
    }
    if ((v.installedParts || []).length) {
      const pills = v.installedParts.map(p => `<span class="ga-part-pill">${esc(p)}</span>`).join('');
      secs.push(`<div class="ga-mod-sec"><div class="ga-mod-sec-head"><span class="ga-mod-sec-title">Other installed parts</span><span class="ga-mod-ro">In save</span></div>
        <div class="ga-parts-list">${pills}</div></div>`);
    }
    return secs.length ? `<div class="ga-mod-panel" id="${sid}-mod">${secs.join('')}</div>` : '';
  }
  const gaPickPlate = (key, a) => {
    if (a.record !== 'donor') return '';
    const h = a.plate ? gaParsePlate(a.plate) : {l: '', r: ''};
    return gaPlateField({id: `ga-pplate-${a.uid}`, data: `data-ga-pick-plate="${esc(key)}"`, l: h.l, r: h.r, pic: a.plate && !h.error ? gaLay(h.l, h.r) : GA_DONOR,
      pick: true, hold: GA_DONOR, describe: `${key.startsWith('e:') ? 'ga-eplate-note' : 'ga-pplate-note'} ga-pplate-err-${a.uid}`});
  };
  // a plate for a car the Garage adds isn't working yet (PS5, 30 Nov 2026: a Banshee added with HGM  TST, called with the
  // phone, came with a plate of the game's own): said once above the plate fields; the field stays for a later fix
  const gaPickPlateNote = id => `<p class="note ga-pplate-note" id="${id}">A plate for a car you add isn’t working yet: when you first call the car with the phone, the game gives it a plate of its own. Once the car is parked in one of your garages you can set its plate like any car already there.</p>`;
  function gaRecordSelect(key, a, m) {
    if (!m?.donor) return `<span class="ga-sel ga-none"><span>Record</span><span class="ga-val">Without a car record</span></span>`;
    const up = m.donor.source !== 'native' && (m.donor.upgrades || []).length;
    return `<label class="ga-sel"><span>Record</span><select id="ga-rec-${a.uid}" data-ga-record="${esc(key)}">
      <option value="donor" ${a.record === 'donor' ? 'selected' : ''}>${esc(T(up ? 'With a car record that has upgrades' : 'With a car record'))}</option>
      <option value="none" ${a.record !== 'donor' ? 'selected' : ''}>${esc(T('Without a car record'))}</option></select></label>`;
  }

  // the police look (garage.py POLICE LOOK, Neon Tide's method): offered on a pick of a model that has one. PS5-tested
  // on both cars (1.48.0: they arrive with the police look and can be fuelled; since 1.50.0 without a tracker, TRACKERS), so not behind Experimental
  function gaLookSelect(file, key, a, m) {
    if (!m?.policeLook || a.variant) return '';           // a police variant's look is its own
    return `<label class="ga-sel"><span>Look</span><select id="ga-look-${a.uid}" data-ga-police="${esc(key)}">
      <option value="" ${a.police ? '' : 'selected'}>${esc(T('Standard'))}</option>
      <option value="police" ${a.police ? 'selected' : ''}>${esc(T('Police look'))}</option></select></label>`;
  }
  // Add a car: the cars picked so far with their spot and record, then the models by class with a search
  function gaAddCar(s, plan) {
    const G = S.garage[s.file], X = gaIndex(G), g = gaDraft(s.file), W = S.ga;
    const picks = Object.entries(g.add).filter(([, a]) => !a.edition).sort((p, q) => p[1].uid - q[1].uid);
    const pickList = picks.length ? `<h4 class="ga-sub" id="ga-picks-h">Cars to add</h4>${picks.some(([, a]) => a.record === 'donor') ? gaPickPlateNote('ga-pplate-note') : ''}<ul class="ga-picks" aria-labelledby="ga-picks-h">${picks.map(([key, a]) => {
      const m = X.byId.get(a.model);
      const pv = a.police && a.variant ? gaVariant(m, a.variant) : null;
      return `<li>${gaPic(m, 'ga-thumb')}<span class="ga-pick-nm"><span class="nm" data-no-i18n>${esc(pv ? pv.label : a.police && m ? `Police ${m.label || m.name}` : m?.label || a.model)}</span>${m ? `<span class="sub">${esc(gaClass(m.class))}</span>` : ''}</span>
        <span class="ga-pick-ctl">${gaSpotSelect(s.file, plan, key, a)}${gaLookSelect(s.file, key, a, m)}${a.police ? '' : gaRecordSelect(key, a, m)}${gaPickPlate(key, a)}
        <button class="btn small quiet" data-act="ga-remove" data-key="${esc(key)}">Remove</button></span>${a.record === 'donor' ? gaPlateErr('ga-pplate-err-' + a.uid) : ''}</li>`;
    }).join('')}</ul>${gaAddNote(picks.some(([, a]) => a.police))}` : '';
    const expOn = gaExpOn(s.file);
    // ungaragerable models (aircraft/boats/trains/military/emergency/...) stay out of the picker until Experimental is on:
    // the game has no story-mode way to own them, so a car added from one spawns incomplete and can stop the save loading
    const vis = m => !m.special && (expOn || (m.tag !== 'garage_unseen' && !m.variant));
    const browse = X.models.filter(vis);                             // special vehicles have their own section
    const counts = {'': browse.length};
    for (const m of browse) counts[m.class] = (counts[m.class] || 0) + 1;
    const unseenHeld = !expOn && X.models.some(m => !m.special && m.tag === 'garage_unseen');
    const picked = c => picks.filter(([, a]) => !c || X.byId.get(a.model)?.class === c).length;
    const cats = [['', 'All vehicles'], ...GA_CLASSES.filter(c => counts[c]).map(c => [c, gaClass(c)])].map(([c, name]) => { const p = picked(c);
      return `<li><button class="wd-cat" data-act="ga-cls" data-cat="${esc(c)}" aria-pressed="${W.cls === c}"><span class="nm">${esc(name)}</span><span class="n fig">${p ? `<b>${nf.format(p)}</b> / ` : ''}${nf.format(counts[c])}</span></button></li>`; }).join('');
    const room = gaVehicles(s.file, plan) < (G.maxVehicles || 40);
    const noSpot = !gaSpotFor(s.file, plan), tgt = gaTarget(s.file, plan), to = tgt && plan.spots.get(tgt);
    // replacing a parked car: the model picked next goes into that car's spot in its place (no free spot needed)
    const repFor = S.ga.replaceFor && S.ga.replaceFor.file === s.file ? S.ga.replaceFor : null;
    const repSpot = repFor && plan.spots.get(repFor.spot);
    const repGoes = repFor ? `<div class="callout info ga-target" id="ga-replace-bar"><span>Choosing a replacement for</span> <span class="nm" data-no-i18n>${esc(repFor.label || repFor.ident)}</span>${repSpot ? ` <span class="ga-where-to">${gaPropIn(repSpot.garage.prop)} · <span>${esc(`Spot ${repSpot.index + 1}`)}</span></span>` : ''}<button class="btn small quiet" data-act="ga-repl-cancel">Cancel</button></div>` : '';
    // the spot picked under Your garages, which the next car takes (pull request #41)
    const goes = !repFor && to ? `<div class="callout info ga-target" id="ga-target"><span>Next car goes to</span> <span class="ga-where-to">${gaPropIn(to.garage.prop)}${to.garage.ambient ? ' · <span>Parking</span>' : ''}
        · <span>${esc(`Spot ${to.index + 1}`)}</span></span><span class="ga-target-acts"><button class="btn small quiet" data-act="ga-sub" data-sub="mine">Your garages</button><button class="btn small quiet" data-act="ga-target-clear">First free spot</button></span></div>` : '';
    return `<div class="group ga-add"><div class="section-head"><h3>Add a car</h3>${riskTag('caution')}
        <p>Puts a car in a free spot, as the game parks one. Where a save holds a record of the model’s look and parts, the car comes with it. A car added with a record was tested on a PS5: the game delivered it when asked. Without one, the game has to make the record when the car first comes out, which a PS5 test still has to show.</p>
        <p>Turbo, transmission and nitrous work on parked cars under Your garages — confirmed on a PS5. Newly added cars and engine stages aren’t supported yet.</p></div>
      ${expOn
        ? `<div class="callout danger">${esc('With Experimental on, the picker also lists vehicles the game keeps no story-mode way to own — aircraft, boats, construction machines, military and emergency vehicles. A car added from one has no wheels until the game rebuilds it, which it can’t do for these, and adding one can make GTA VI refuse to load the save. Save Garage keeps a backup, but add one at a time and load the game to check before you rely on it.')}</div>`
        : unseenHeld ? `<div class="callout">${esc('Some vehicles aren’t shown — aircraft, boats, trains, military, emergency and other kinds never kept in a game garage. The game has no story-mode way to own them, so a car added from one spawns with no wheels and can stop the save loading. Turn on Experimental under Garages and properties to add one anyway.')}</div>` : ''}
      ${!repFor && noSpot && !to ? '<div class="callout ga-target"><span>No free spot. Give a garage under Garages and properties first.</span><button type="button" class="btn small primary" data-act="ga-sub" data-sub="props">Garages and properties</button></div>' : ''}
      ${repGoes}${goes}${pickList}
      <div class="wd-layout ga-layout"><nav aria-label="Classes"><ul class="wd-cats">${cats}</ul></nav>
        <div class="wd-main" id="ga-main">
          <div class="finder wd-tools"><span class="search">${ic('search')}<input type="search" id="ga-q" placeholder="Search vehicles" aria-label="Search vehicles" value="${esc(W.q)}" data-ga-q><kbd class="kbd" data-no-i18n aria-hidden="true">/</kbd></span>
            <div class="ga-view" role="group" aria-label="View">
              <button type="button" class="ga-vbtn" data-act="ga-view" data-value="grid" aria-pressed="${W.view !== 'list'}">${ic('grid')}Grid</button>
              <button type="button" class="ga-vbtn" data-act="ga-view" data-value="list" aria-pressed="${W.view === 'list'}">${ic('list')}List</button>
            </div>
            <label class="toggle"><input type="checkbox" role="switch" id="ga-seen" data-ga-seen ${W.seen ? 'checked' : ''}><span class="track" aria-hidden="true"></span> Only models seen in a game garage</label></div>
          <div id="ga-models">${gaModelList(s, plan, repFor ? true : room && !noSpot)}</div></div></div>
      <dl class="wd-legend">${['garage_seen', 'garage_unseen', 'edition'].map(t => `<div><dt>${gaTagChip(t)}</dt><dd>${GA_LEGEND[t]}</dd></div>`).join('')}
        <div><dt><span class="wd-tag ga-tag--record">Car record</span></dt><dd>${GA_LEGEND.record}</dd></div>
        ${gaExpOn(s.file) ? `<div><dt><span class="wd-tag ga-tag--exp">No parts record</span></dt><dd>${GA_LEGEND.norecord}</dd></div>` : ''}
        <div><dt><span class="wd-tag ga-tag--police">Police look</span></dt><dd>${GA_LEGEND.police}</dd></div>
        ${gaExpOn(s.file) ? `<div><dt><span class="wd-tag ga-tag--police">Police look</span><span class="wd-tag ga-tag--exp">Experimental</span></dt><dd><span>${GA_LEGEND.variant}</span> <span>${GA_LEGEND.config}</span></dd></div>
        <div><dt><span class="wd-tag ga-tag--police">Slicktop</span></dt><dd>${GA_LEGEND.slicktop}</dd></div>` : ''}</dl></div>`;
  }
  // the models the class, the filter and the search leave: the search reads the class in the page's language too, and
  // skips spaces and dashes, so 300h finds the 300-H (as pull request #41's search does)
  function gaFiltered(file) {
    const X = gaIndex(S.garage[file]), W = S.ga, words = W.q.toLowerCase().split(/\s+/).filter(Boolean), cls = {};
    const expOn = gaExpOn(file);
    const squash = t => t.replace(/[\s\u2010-\u2015-]+/g, '');
    const text = m => m.text + ' ' + (cls[m.class] ??= String(T(gaClass(m.class))).toLowerCase());
    const hits = X.models.filter(m => !m.special && (expOn || (m.tag !== 'garage_unseen' && !gaBare(m) && !m.variant)) && (!W.cls || m.class === W.cls) && (!W.seen || m.tag === 'garage_seen')
      && words.every(w => { const t = text(m); return t.includes(w) || squash(t).includes(squash(w)); }));
    // a search for police lists the police looks (the PS5-tested Police Tempesta and Police ’19 Buffalo) first; the
    // game's own police models have no record any save holds, so they show only with Experimental on, after them
    return words.some(w => 'police'.startsWith(w) && w.length >= 3) ? [...hits.filter(m => m.policeRow), ...hits.filter(m => !m.policeRow)] : hits;
  }
  // where the save's own car of a model is: a link to its spot under Your garages, else what kind of car it is
  // (the "parked here" link of pull request #41)
  function gaParked(file, plan, model) {
    const v = (S.garage[file].vehicles || []).filter(x => x.model === model);
    if (!v.length) return '';
    const o = v.map(x => x.spotId && plan.spots.get(x.spotId)).find(o => o?.car?.v);
    if (o) return `<button class="ga-where" data-act="ga-goto" data-spot="${esc(o.id)}">${ic('arrow-right', true)}${gaPropIn(o.garage.prop)}${o.garage.ambient ? ' · <span>Parking</span>' : ''} · <span>${esc(`Spot ${o.index + 1}`)}</span></button>`;
    return `<span class="wd-tag">${v[0].where === 'impound' ? 'Impounded' : v[0].where === 'exclusive' ? (v[0].record ? 'Edition car' : 'Waiting for delivery') : 'Personal vehicle'}</span>`;
  }
  // a page of the models the class and search leave, in a visual card grid or compact list, each with its tags and an Add button
  function gaModelList(s, plan, can) {
    const g = gaDraft(s.file), list = gaFiltered(s.file), W = S.ga;
    if (!list.length) return `<div class="empty"><p>No vehicles match. Clear the search.</p></div>`;
    const n = {};
    for (const a of Object.values(g.add)) if (!a.edition) n[gaPickKey(a)] = (n[gaPickKey(a)] || 0) + 1;
    const addBtn = m => `<button class="btn small" data-act="ga-add" data-id="${esc(m.model)}"${m.policeRow ? ' data-police="1"' : ''}${m.variant ? ` data-variant="${esc(m.variant)}"` : ''} ${can ? '' : 'disabled'}>${ic('plus')}Add</button>`;
    // an ungaragerable model's catalogue reason, as a tooltip: why the game keeps no story-mode way to own one
    const why = m => m.tag === 'garage_unseen' && m.reason ? ` title="${esc(m.reason)}"` : '';
    const shown = list.slice(0, W.limit);
    const meta = `<div class="ga-meta"><span class="ga-count">${esc(list.length === 1 ? '1 vehicle' : `${nf.format(list.length)} vehicles`)}${shown.length < list.length ? esc(` · showing ${nf.format(shown.length)}`) : ''}</span></div>`;
    const more = list.length > shown.length ? `<div class="more"><button class="btn small" data-act="ga-more">${esc(`Show more (${nf.format(list.length - shown.length)} left)`)}</button></div>` : '';
    if (W.view !== 'list') {
      const cards = shown.map(m => {
        const picked = n[gaRowKey(m)] || 0;
        const badges = [picked ? `<span class="wd-tag ga-tag--picked">${esc(`${nf.format(picked)} picked`)}</span>` : '',
          m.owned && !m.policeRow ? '<span class="wd-tag ga-tag--owned">In this save</span>' : ''].filter(Boolean).join('');
        const parked = m.owned && !m.policeRow ? gaParked(s.file, plan, m.model) : '';
        return `<li class="ga-card${picked ? ' on' : ''}"${why(m)}>
          <div class="ga-card-media">${gaPic(m, 'ga-card-pic')}${badges ? `<div class="ga-card-badges">${badges}</div>` : ''}</div>
          <div class="ga-card-body">
            <span class="nm" data-no-i18n>${esc(m.label || m.name || m.model)}</span>
            <span class="sub"><span>${esc(gaClass(m.class))}</span>${m.edition ? `<span data-no-i18n> · ${esc(m.edition)}</span>` : ''}</span>
            <div class="ga-card-tags">${gaTagChip(m.tag)}${gaRecordChip(m)}${parked}</div>
          </div>
          <div class="ga-card-foot">${gaM3d(m)}${addBtn(m)}</div>
        </li>`;
      }).join('');
      return `${meta}<ul class="ga-grid">${cards}</ul>${more}`;
    }
    const rows = shown.map(m => `<li class="${n[gaRowKey(m)] ? 'on' : ''}"${why(m)}><div class="ga-mrow">${gaPic(m)}
        <span class="txt"><span class="nm" data-no-i18n>${esc(m.label || m.name || m.model)}</span><span class="sub"><span>${esc(gaClass(m.class))}</span>${m.edition ? `<span data-no-i18n> · ${esc(m.edition)}</span>` : ''}</span></span>
        <span class="tags">${gaTagChip(m.tag)}${gaRecordChip(m)}${m.owned && !m.policeRow ? '<span class="wd-tag">In this save</span>' + gaParked(s.file, plan, m.model) : ''}${n[gaRowKey(m)] ? `<span class="wd-tag ga-tag--picked">${esc(`${nf.format(n[gaRowKey(m)])} picked`)}</span>` : ''}</span>
        ${gaM3d(m)}${addBtn(m)}</div></li>`).join('');
    return `${meta}<ul class="ga-list${shown.some(gaArt) ? ' with-pics' : ''}">${rows}</ul>${more}`;
  }

  // the GTA+ Elegy (garage.py EDITION_EXPERIMENTAL): the game delivers it itself, and one added here showed on the map but
  // never in its garage, its spot taken (issue #85), so it is offered only with Experimental on, with the reason
  const GA_ED_EXP = 'The game delivers this car itself. One added here showed on the map but not in its garage, and its spot stayed taken. Turn on Experimental to add it anyway.';
  const GA_ED_EXP_ON = 'May not appear in its garage. If it doesn’t, remove it from its spot under Your garages.';
  // the GTA+ Elegy, the Ultimate Edition Dominator Buggy and the Vintage Vice City '55 Stanier: waiting for delivery
  // (no record: the game delivers it) or delivered (the record, and its garage with it)
  function gaEditions(s, plan) {
    const G = S.garage[s.file], X = gaIndex(G), g = gaDraft(s.file), room = gaVehicles(s.file, plan) < (G.maxVehicles || 40);
    const cards = (G.editionCars || []).map(e => {
      const m = X.byId.get(e.model), a = g.add['e:' + e.model], mine = (G.vehicles || []).find(v => v.where === 'exclusive' && v.model === e.model);
      const garage = X.props.get(e.garage);
      let state;
      if (e.owned) state = `<span class="ga-flag">In this save</span>${mine && !mine.record ? '<span class="ga-flag">Waiting for delivery</span>' : ''}`;
      else if (a) state = `<span class="note">${a.record === 'donor' ? 'Will be added, delivered with its garage.' : 'Will be added, waiting for delivery.'} Save edits to apply it.</span>
        ${gaPickPlate('e:' + e.model, a)}<button class="btn small" data-act="ga-ed-undo" data-id="${esc(e.model)}">Undo</button>${a.record === 'donor' ? gaPlateErr('ga-pplate-err-' + a.uid) : ''}`;
      else if (plan.edBlocked[e.model]) state = '<span class="note">Its garage’s first spot is taken.</span>';
      else if (e.experimental && !gaExpOn(s.file)) state = `<span class="note">${GA_ED_EXP}</span>`;
      else state = `<button class="btn small" data-act="ga-ed" data-id="${esc(e.model)}" data-value="none" ${room ? '' : 'disabled'}>Add, waiting for delivery</button>
        <button class="btn small" data-act="ga-ed" data-id="${esc(e.model)}" data-value="donor" ${room && e.donor ? '' : 'disabled'}>Add, delivered</button>`;
      if (e.experimental && !e.owned && gaExpOn(s.file)) state = `${riskTag('experimental')}<span class="note">${GA_ED_EXP_ON}</span>${state}`;
      return `<li class="ga-ed${a ? ' is-new' : ''}">${gaPic(m)}<div class="ga-ed-txt"><span class="nm" data-no-i18n>${esc(e.label)}</span>
          <span class="sub"><span data-no-i18n>${esc(e.edition)}</span> · ${gaPropTitle(garage)}</span></div><div class="ga-ed-act">${state}</div></li>`;
    }).join('');
    return `<div class="group ga-eds"><div class="section-head"><h3>Edition cars</h3>${riskTag('caution')}
        <p>Each as the game writes it: waiting for delivery, so the game delivers it, or delivered, together with its garage.</p></div>
      ${(G.editionCars || []).some(e => !e.owned && g.add['e:' + e.model]?.record === 'donor') ? gaPickPlateNote('ga-eplate-note') : ''}<ul class="ga-ed-list">${cards}</ul></div>`;
  }

  // Experimental: special vehicles the game gives no way to own in the story (military, emergency, service). Offered on
  // their own — never in the normal car list — and added like any other car, with the donor record that lets the game
  // deliver one, as it delivered the Rhino Tank (issue #45). Collapsed by default, so it stays opt-in. Each card says
  // whether a PS5 has shown it (1.48.0), so the heading carries no tag of its own.
  function gaSpecials(s, plan, openByDefault = false) {
    const G = S.garage[s.file], X = gaIndex(G), g = gaDraft(s.file);
    const list = (G.special || []).map(x => ({tested: x.tested, m: X.byId.get(x.model)})).filter(x => x.m);
    if (!list.length) return '';
    const room = gaVehicles(s.file, plan) < (G.maxVehicles || 40), noSpot = !gaSpotFor(s.file, plan), can = room && !noSpot;
    const n = {};
    for (const a of Object.values(g.add)) if (!a.edition) n[a.model] = (n[a.model] || 0) + 1;
    const cards = list.map(({m, tested}) => {
      const picked = n[m.model] || 0;
      const state = m.owned ? `<span class="ga-flag">In this save</span>${gaParked(s.file, plan, m.model)}`
        : picked ? '<span class="ga-flag new">Will be added</span>'
        : `<button class="btn small" data-act="ga-add" data-id="${esc(m.model)}" ${can ? '' : 'disabled'}>${ic('plus')}Add</button>`;
      // each card says whether a PS5 has shown it (garage.py SPECIAL_PS5_TESTED: the Rhino Tank, Brigade and '20 Marshall)
      return `<li class="ga-ed${picked ? ' is-new' : ''}${tested ? ' is-tested' : ''}">${gaPic(m)}<div class="ga-ed-txt"><span class="nm" data-no-i18n>${esc(m.label || m.name || m.model)}</span>
          <span class="sub"><span>${esc(gaClass(m.class))}</span></span><span class="ga-ed-risk">${tested ? GA_TESTED : riskTag('untested')}</span></div>
        <div class="ga-ed-act">${state}</div></li>`;
    }).join('');
    const intro = `<p>Military, emergency and service vehicles the game gives no way to own in the story. Each is added like any car, with a record so the game can deliver it. The Rhino Tank, Brigade and ’20 Marshall have been confirmed on a PS5 — they show in your phone’s vehicle app (ScooterBrothers) and you call them from there. They’re too big to drive out of a garage, so always summon them with the app rather than fetching them from the garage. The rest take the same route but no PS5 has shown them yet.</p>`;
    const rest = `${noSpot ? '<div class="callout ga-target"><span>No free spot. Give a garage under Garages and properties first.</span><button type="button" class="btn small primary" data-act="ga-sub" data-sub="props">Garages and properties</button></div>' : ''}
        <ul class="ga-ed-list">${cards}</ul>`;
    if (openByDefault) {
      return `<div class="group ga-specials"><div class="section-head"><h3>Special vehicles</h3>${intro}</div>${rest}</div>`;
    }
    return `<details class="group ga-specials" data-keep="gaSpecials" ${S.keep.gaSpecials ? 'open' : ''}>
        <summary class="section-head ga-specials-head">${ic('chevron-down')}<span class="ga-specials-title"><h3>Special vehicles</h3></span></summary>${intro}${rest}</details>`;
  }

  // the garages and properties to give: the 17 garages and 3 edition garages; behind Experimental the story safehouses,
  // the property with no garage, the impound lots and the two garages never on sale
  function gaProperties(s) {
    const G = S.garage[s.file], X = gaIndex(G), g = gaDraft(s.file), exp = gaExpOn(s.file);
    const spotsText = p => {
      const main = (p.garages || []).filter(x => !x.ambient).reduce((a, x) => a + gaCap(x.garage), 0), park = (p.garages || []).filter(x => x.ambient).reduce((a, x) => a + gaCap(x.garage), 0);
      if (p.kind === 'impound') return '';
      if (!main && !park) return '<span>No garage</span>';
      return [main ? `<span>${main === 1 ? '1 spot' : `${main} spots`}</span>` : '', park ? `<span>${esc(`Parking for ${park}`)}</span>` : ''].filter(Boolean).join('<span aria-hidden="true"> · </span>');
    };
    const item = p => {
      const on = !!g.give[p.id], chips = [p.owned ? '<span class="wd-tag ga-tag--owned">Owned</span>' : on ? '<span class="wd-tag ga-tag--picked">Will be given</span>' : '',
        p.kind !== 'garage' ? `<span class="wd-tag${GA_EXP.has(p.kind) ? ' ga-tag--exp' : ''}">${GA_KIND[p.kind]}</span>` : '',
        X.editionOf[p.id] ? `<span class="wd-tag wd-tag--edition" data-no-i18n>${esc(X.editionOf[p.id])}</span>` : '',
        p.storyGiven ? '<span class="wd-tag">Given by the story</span>' : '', p.layout === 'mega' ? '<span class="wd-tag wd-tag--edited">Edited saves only</span>' : ''].filter(Boolean).join('');
      return `<li class="ga-prop-card${on ? ' on' : ''}${p.owned ? ' owned' : ''}"><label><input type="checkbox" id="ga-give-${esc(p.id)}" data-ga-give="${esc(p.id)}" ${p.owned || on ? 'checked' : ''} ${p.owned ? 'disabled' : ''}>
        <span class="txt">${gaPropTitle(p)}<span class="sub">${spotsText(p)}</span></span>${chips ? `<span class="tags">${chips}</span>` : ''}</label></li>`;
    };
    const normal = G.properties.filter(p => !GA_EXP.has(p.kind)), more = G.properties.filter(p => GA_EXP.has(p.kind));
    const rank = p => (p.kind === 'edition' ? 1 : 0);
    const pf = ['all', 'owned', 'available'].includes(S.ga.propFilter) ? S.ga.propFilter : 'all';
    const ownedN = normal.filter(p => p.owned || g.give[p.id]).length, availN = normal.length - ownedN;
    const shownNormal = [...normal].sort((a, b) => rank(a) - rank(b)).filter(p => pf === 'all' || (pf === 'owned' ? (p.owned || g.give[p.id]) : !(p.owned || g.give[p.id])));
    const pfBar = `<div class="ga-prop-filters" role="group" aria-label="Filter properties">
      ${[['all', 'All', normal.length], ['available', 'Available', availN], ['owned', 'Owned', ownedN]].map(([k, lab, cnt]) => `
        <button type="button" class="ga-pill small${pf === k ? ' is-on' : ''}" data-act="ga-pfilter" data-filter="${k}" aria-pressed="${pf === k}"><span>${lab}</span><span class="n" data-no-i18n>${nf.format(cnt)}</span></button>`).join('')}</div>`;
    return `<div class="group ga-props"><div class="section-head"><h3>Garages and properties</h3>${riskTag('caution')}
        <p>Gives a garage the way the game records one you own, with its spots empty. A garage Vice City Real Estate sells also gets a $0 purchase in the bank’s history, as buying it would add; nothing is paid.</p></div>
      ${pfBar}
      ${shownNormal.length ? `<ul class="ga-prop-grid">${shownNormal.map(item).join('')}</ul>` : '<p class="note">No properties match this filter.</p>'}
      <div class="ga-exp">
        <label class="toggle"><input type="checkbox" role="switch" id="ga-exp" data-ga-exp aria-describedby="ga-exp-help" ${exp ? 'checked' : ''}><span class="track" aria-hidden="true"></span> Experimental: story safehouses, impound lots and garages never on sale</label>
        <p class="note" id="ga-exp-help">These can break the story, so they stay hidden until this is on.</p>
        ${exp ? `<div class="callout danger">They can break the story. Missions decide which safehouse you have and when, and no game save has two at once. Every save has the impound lots already, and the game never puts the last two garages on sale. A story safehouse’s parking spots can take cars too while this is on.
          <div class="row"><label class="btn small danger" for="ga-exp">Turn experimental off</label></div></div>
          <div class="ga-exp-risk">${riskTag('experimental')}</div>
          <ul class="ga-prop-grid">${more.map(item).join('')}</ul>` : ''}
      </div></div>`;
  }

  // re-render the section after a change of picks, keeping the control in use where it was on the screen
  function gaRender() {
    const s = slotOf(S.slot);
    if (!s) return;
    const a = document.activeElement, key = a && main.contains(a) && a !== main ? focusKey(a) : null, y0 = key ? a.getBoundingClientRect().top : null;
    S.mainKey = ''; renderMain();
    if (key) { let b = null; try { b = main.querySelector(key); } catch { /* not a selector */ } if (b && y0 != null) window.scrollBy(0, b.getBoundingClientRect().top - y0); }
    renderPending(); renderCounts();
    // the summary is drawn anew, so a live region that stays on the page says what changed
    const live = $('#ga-live') || $('footer.foot').appendChild(Object.assign(document.createElement('p'), {id: 'ga-live', className: 'vh'}));   // in a landmark
    live.setAttribute('aria-live', 'polite');
    live.innerHTML = [...($('#ga-sum .wd-stats')?.children || [])].slice(0, 3).map(x => x.innerHTML).join(', ');   // translated as the page is
  }
  // a pick's spot or record, a property given or taken back, Experimental on or off, the game-garage filter
  function onGarage(el) {
    const s = slotOf(S.slot), G = s && S.garage[s.file];
    if (!G || G.failed || G.problem) return;
    const g = gaDraft(s.file), d = el.dataset;
    if (d.gaSeen !== undefined) {
      S.ga.seen = el.checked; S.ga.limit = GA_PAGE;
      const m = $('#ga-models'), plan = gaPlan(s.file); if (m) m.innerHTML = gaModelList(s, plan, gaCanAdd(s.file, plan));
      return;
    }
    if (d.gaSpot !== undefined) {
      const a = g.add[d.gaSpot];
      if (!a) return;
      delete g.add[d.gaSpot];
      if (el.value) a.spot = el.value; else delete a.spot;
      gaPut(g, a);
    } else if (d.gaRecord !== undefined) {
      const a = g.add[d.gaRecord];
      if (a) { a.record = el.value === 'donor' ? 'donor' : 'none'; if (a.record !== 'donor') delete a.plate; }   // a car without a record has no plate
    } else if (d.gaPolice !== undefined) {
      const a = g.add[d.gaPolice];
      if (a) { if (el.value === 'police') { a.police = true; a.record = 'donor'; } else delete a.police; }   // a police look is its record
    } else if (d.gaGive !== undefined) gaGive(s.file, d.gaGive, el.checked);
    else if (d.gaExp !== undefined) { if (el.checked) S.ga.exp = true; else gaExpOff(s.file); }
    else if (d.gaTracker !== undefined) { if (el.checked) g.tracker = true; else delete g.tracker; }   // garage.py TRACKER REMOVAL
    else if (d.gaUp !== undefined) {
      const k = d.gaUp, id = d.gaUpId, cur = new Set(g.upgrades[k] || []);
      if (el.checked) cur.add(id); else cur.delete(id);
      if (cur.size) g.upgrades[k] = [...cur]; else delete g.upgrades[k];
    }
    gaTidy(s.file); gaRender();
  }
  // Add: the spot picked under Your garages, else the first free spot in garage.py's order, with the record garage.py
  // would choose
  const gaSpotFor = (file, plan) => plan.firstFree(false) || (gaExpOn(file) ? plan.firstFree(true) : null);
  // the spot picked with "Add a car here", while it is still free and the page may fill it (a parking spot with
  // Experimental on), else none
  function gaTarget(file, plan) {
    const t = S.ga.target, o = t && t.file === file ? plan.spots.get(t.spot) : null;
    return o && !o.car && (!o.garage.ambient || gaExpOn(file)) && o.garage.kind !== 'impound' ? o.id : null;
  }
  function gaAdd(file, model, police = false, variant = '') {
    const G = S.garage[file], g = gaDraft(file), m = gaIndex(G).byId.get(model), plan = gaPlan(file), t = gaTarget(file, plan);
    const o = t ? plan.spots.get(t) : gaSpotFor(file, plan);
    if (!m || !o) return false;
    // a police row picks the police look, which is its record (garage.py POLICE LOOK); a police variant's row its variant
    const pv = police && variant ? gaVariant(m, variant) : null;
    gaPut(g, pv ? {model, spot: o.id, record: 'donor', police: true, variant: pv.id}
      : police && m.policeLook ? {model, spot: o.id, record: 'donor', police: true} : {model, spot: o.id, record: gaAutoRecord(m)});
    if (t) S.ga.target = null;                  // one car a spot: the car after it goes to the first free spot again
    gaTidy(file);
    return true;
  }
  // the model chosen while replacing a parked car: it goes into that car's spot in its place (the car is taken out and
  // this model added there by garage.py's replace). Replace and remove are one or the other on a spot.
  // A police row ("Police ’19 Buffalo") replaces with the police look, as it adds (1.48.0 dropped the look here and
  // wrote the plain car)
  function gaReplacePick(file, model, police = false, variant = '') {
    const rf = S.ga.replaceFor;
    if (!rf || rf.file !== file) return false;
    const m = gaIndex(S.garage[file]).byId.get(model);
    if (!m) return false;
    const pv = police && variant ? gaVariant(m, variant) : null;
    const g = gaDraft(file), pol = !!(pv || (police && m.policeLook));
    g.replace[rf.spot] = {spot: rf.spot, ident: rf.ident, model, label: pv ? pv.label : `${pol ? 'Police ' : ''}${m.label || m.name || model}`,
      ...(pol ? {police: true} : {}), ...(pv ? {variant: pv.id} : {})};
    delete g.remove[rf.spot];
    S.ga.replaceFor = null;
    gaTidy(file);
    return true;
  }
  // the car parked in a spot and its name (for the Remove/Replace labels), from the save's read() data
  function gaCarAt(file, spot) {
    const X = gaIndex(S.garage[file]), v = (S.garage[file].vehicles || []).find(x => x.spotId === spot);
    return {v, label: v ? (X.byId.get(v.model)?.label || v.label || v.model) : spot};
  }
  function gaLooseId(v) { return v?.guid ? `guid:${v.guid}` : (v?.key || ''); }
  // the Dominator Buggy and the '55 Stanier (garage.py EDITION_GARAGE_ONLY): their edition garage holds only that car and
  // goes with it, so removing one frees nothing useful. The page asks first (1.48.0)
  const GA_ONLY_CAR = 'This garage only holds this car; removing the car removes the garage too.';
  const gaOnlyCar = (file, v) => !!v && v.where === 'exclusive' && (S.garage[file]?.editionCars || []).some(e => e.model === v.model && e.garageOnly);
  function gaLooseWhere(v) { return v.where === 'impound' ? 'Impounded' : v.where === 'exclusive' ? (v.record ? 'Edition car' : 'Waiting for delivery') : v.storage === 'pool' ? 'Phone list' : 'Personal vehicle'; }
  function gaLooseCar(file, rid) {
    const X = gaIndex(S.garage[file]), v = (S.garage[file].vehicles || []).find(x => gaLooseId(x) === rid);
    const from = !v ? 'phone list' : v.where === 'impound' ? 'impounded' : v.where === 'exclusive' ? 'edition car' : v.storage === 'pool' ? 'phone list' : 'personal vehicle';
    return {v, label: v ? (X.byId.get(v.model)?.label || v.label || v.model) : rid, from};
  }
  // a plate typed into its halves: capitals, as the game writes them; a space, or the third character typed at the end
  // of the left half, goes on to the right half. Halves garage.py takes go in the draft at once (the save's own plate,
  // or nothing typed: no change for a parked car; nothing typed: Save Garage's SAV  GAR for a car added), and the plate
  // the game will show follows them; anything else shows why and waits. Leaving the plate (not for its other half) puts
  // the last good plate back. Nothing else on the page is drawn again, so the keyboard stays where it is
  const gaPlateHalves = el => { const box = el.closest('.ga-plate'); return box ? [box, ...box.querySelectorAll('input[data-half]')] : []; };
  function gaPlateInput(el, typing, composing, inputType = '') {
    const s = slotOf(S.slot), G = s && S.garage[s.file];
    if (!G || G.failed || G.problem) return;
    const [box, L, R] = gaPlateHalves(el);
    if (!box || !L || !R) return;
    let next = false;
    if (typing && !composing) {
      let v = el.value.toUpperCase();
      if (v.includes(' ')) { v = v.replace(/ /g, ''); next = el === L; }            // the space between the halves
      if (v !== el.value) { const p = Math.max(0, Math.min(el.selectionStart - (el.value.length - v.length), v.length)); el.value = v; el.setSelectionRange(p, p); }
      if (el === L && /^insert/.test(inputType) && /^[A-Z0-9]{3}$/.test(v) && el.selectionStart === GA_HALF) next = true;
    }
    const g = gaDraft(s.file), pick = el.dataset.gaPickPlate !== undefined, l = L.value.toUpperCase(), r = R.value.toUpperCase();
    const none = !l && !r, problem = none ? null : gaPlateProblem(l, r);
    L.setAttribute('aria-invalid', String(!!problem && (problem !== 'plate_characters' || /[^A-Z0-9]/.test(l))));
    R.setAttribute('aria-invalid', String(problem === 'plate_characters' && /[^A-Z0-9]/.test(r)));
    const err = document.getElementById(L.getAttribute('aria-describedby')?.split(' ').pop() || '');
    if (err) { const say = problem ? ERR['save_' + problem] : ''; if (err.textContent !== say) err.textContent = say; err.hidden = !problem || !typing; }
    let v = null, a = null;
    if (!pick) v = (G.vehicles || []).find(x => x.key === el.dataset.gaPlate);
    else a = g.add[el.dataset.gaPickPlate];
    if (!problem && v) {
      const t = gaPlateText(l, r);
      if (none || t === v.plate) delete g.plates[v.key]; else g.plates[v.key] = {key: v.key, from: v.plate, to: t};
    } else if (!problem && a) {
      if (none) delete a.plate; else a.plate = gaPlateText(l, r);
    }
    // the plate the game will show: the one typed, else the save's (a parked car) or Save Garage's (a car added)
    const pv = box.querySelector('.ga-plate-pv');
    if (pv) pv.innerHTML = gaPlatePic(none ? (v ? v.plate || '' : GA_DONOR) : gaLay(l, r));
    if (v) {                                    // Will be changed, mini plate badge, Reset button and Customize edit count
      const li = box.closest('li'), media = li?.querySelector('.ga-vcard-media');
      const dirtyCar = !!(g.plates[v.key] || (g.upgrades?.[v.key] || []).length || g.untag?.[v.key] || g.untrack?.[v.key]);
      let badges = media?.querySelector('.ga-vcard-badges');
      if (dirtyCar) {
        if (media && !badges) { badges = document.createElement('div'); badges.className = 'ga-vcard-badges'; media.appendChild(badges); }
        if (badges && !badges.querySelector('.ga-flag.new')) badges.insertAdjacentHTML('beforeend', '<span class="ga-flag new">Will be changed</span>');
      } else {
        badges?.querySelector('.ga-flag.new')?.remove();
        if (badges && !badges.children.length) badges.remove();
      }
      if (li) { li.classList.toggle('is-new', dirtyCar); li.classList.toggle('is-taken', !dirtyCar); }
      const mp = document.getElementById('ga-mp-' + v.key);
      if (mp) { const pe = g.plates[v.key]; mp.textContent = pe ? pe.to : (v.plate || ''); mp.classList.toggle('is-edited', !!pe); }
      const rst = document.getElementById('ga-plate-reset-' + v.key);
      if (rst) rst.hidden = !g.plates[v.key];
      const cust = li?.querySelector('.ga-cust-btn');
      if (cust) {
        const n = gaCarStagedCount(s.file, v);
        cust.classList.toggle('has-edits', n > 0);
        let badge = cust.querySelector('.ga-cust-n');
        if (n > 0) { if (!badge) { badge = document.createElement('span'); badge.className = 'ga-cust-n'; cust.insertBefore(badge, cust.lastElementChild); } badge.textContent = String(n); }
        else if (badge) badge.remove();
      }
    }
    if (next) { R.focus(); R.select(); }
    if (typing) { renderPending(); renderCounts(); }
  }
  // the plate left (the keyboard went somewhere else than its other half): the last good plate back in its halves
  function gaPlateLeave(el, to) {
    const s = slotOf(S.slot), G = s && S.garage[s.file];
    const [box, L, R] = gaPlateHalves(el);
    if (!G || !box || !L || !R || (to && box.contains(to))) return;
    const g = gaDraft(s.file), l = L.value.toUpperCase(), r = R.value.toUpperCase(), pick = el.dataset.gaPickPlate !== undefined;
    if (!l && !r ? pick : !gaPlateProblem(l, r)) return;      // nothing typed: a car added keeps Save Garage's plate
    let h = {l: '', r: ''};
    if (el.dataset.gaPickPlate === undefined) {
      const v = (G.vehicles || []).find(x => x.key === el.dataset.gaPlate), p = v && g.plates[v.key];
      h = p ? gaParsePlate(p.to) : gaHalves(v?.plate) || h;
    } else {
      const a = g.add[el.dataset.gaPickPlate];
      if (a?.plate) h = gaParsePlate(a.plate);
    }
    L.value = h.l; R.value = h.r;
    gaPlateInput(L, false);
  }
  // the keyboard between the halves: Backspace or the left arrow at the start of the right half goes back to the left
  // half's end, the right arrow at the end of the left half on to the right half's start
  function gaPlateKey(e) {
    const el = e.target, [box, L, R] = gaPlateHalves(el);
    if (!box || el.selectionStart !== el.selectionEnd) return;
    if (el === R && el.selectionStart === 0 && (e.key === 'Backspace' || e.key === 'ArrowLeft')) { e.preventDefault(); L.focus(); L.setSelectionRange(L.value.length, L.value.length); }
    else if (el === L && el.selectionStart === L.value.length && e.key === 'ArrowRight') { e.preventDefault(); R.focus(); R.setSelectionRange(0, 0); }
  }
  // a whole plate pasted into either half ("NZT EST", "NZTEST"): its halves, as garage.py reads a plate written as text
  function gaPlatePaste(e) {
    const el = e.target, [box, L, R] = gaPlateHalves(el), t = (e.clipboardData?.getData('text') || '').toUpperCase().trim();
    if (!box || !t || (!/ /.test(t) && t.length <= GA_HALF)) return;
    const h = gaParsePlate(t.replace(/\s+/g, ' '));
    if (h.error === 'plate_characters' || (!h.l && !h.r)) return;
    e.preventDefault();
    L.value = h.l.slice(0, GA_HALF); R.value = h.r.slice(0, GA_HALF);
    gaPlateInput(L, true);
    R.focus(); R.setSelectionRange(R.value.length, R.value.length);
  }
  // a property given or taken back: cars in the spots of one taken back move to a free spot, or go
  function gaGive(file, pid, on) {
    const g = gaDraft(file);
    if (on) g.give[pid] = true; else delete g.give[pid];
    gaTidy(file);
  }
  // Experimental off: its properties, the cars in parking spots, any ungaragerable (garage_unseen) picks, cars without a
  // record (picked or as a replacement) and the GTA+ Elegy go
  function gaExpOff(file) {
    const G = S.garage[file], g = gaDraft(file), X = gaIndex(G), P = X.props;
    for (const pid of Object.keys(g.give)) if (GA_EXP.has(P.get(pid)?.kind)) delete g.give[pid];
    for (const [k, a] of Object.entries(g.add)) {
      const m = !a.edition && X.byId.get(a.model);
      if (/:ambient:/.test(a.spot || '') || (m && m.tag === 'garage_unseen' && !m.special) || gaBare(m) || (a.police && a.variant)) delete g.add[k];
      else if (a.edition && (G.editionCars || []).find(e => e.model === a.model)?.experimental) delete g.add[k];
    }
    for (const [spot, r] of Object.entries(g.replace || {})) { const m = X.byId.get(r.model); if (gaBare(m) || (m && m.tag === 'garage_unseen' && !m.special) || (r.police && r.variant)) delete g.replace[spot]; }
    S.ga.exp = false;
    gaTidy(file);
  }
  // the review list's lines for the garage picks (in English, as the review keeps the game's names)
  function gaReview(file) {
    const G = S.garage[file], g = gaDraft(file), adds = Object.values(g.add), gives = Object.keys(g.give), ups = gaUpCount(g.upgrades);
    const rems = Object.values(g.remove || {}), reps = Object.values(g.replace || {});
    const tracker = g.tracker ? [{label: 'Tracker removal (before Randy’s Mamba mission)', value: 'locked', newValue: 'unlocked'}] : [];
    if (!G || G.failed || G.problem) return [...tracker, Object.keys(g.untag || {}).length && {label: 'Red tags cleared', value: '', newValue: Object.keys(g.untag).length}, Object.keys(g.untrack || {}).length && {label: 'Trackers removed', value: '', newValue: Object.keys(g.untrack).length}, adds.length && {label: 'Vehicles added', value: '', newValue: adds.length}, gives.length && {label: 'Properties given', value: '', newValue: gives.length}, ups && {label: 'Vehicle upgrades', value: '', newValue: ups}, rems.length && {label: 'Vehicles removed', value: '', newValue: rems.length}, reps.length && {label: 'Vehicles replaced', value: '', newValue: reps.length}].filter(Boolean);
    const X = gaIndex(G), name = id => X.byId.get(id)?.label || id, prop = id => gaPropName(X.props.get(id)) || id;
    const plate = a => a.record === 'donor' ? `, plate ${a.plate || GA_DONOR}` : '';
    const carAt = spot => gaCarAt(file, spot).label;
    return [...adds.map(a => {
      if (a.edition) { const e = (G.editionCars || []).find(x => x.model === a.model); return {label: `Edition car added: ${e?.label || name(a.model)} (${e?.edition || ''})`, value: '', newValue: (a.record === 'donor' ? 'delivered' : 'waiting for delivery') + plate(a)}; }
      const [pid, x, y] = (a.spot || '').split(':');
      const pv = a.police && a.variant ? gaVariant(X.byId.get(a.model), a.variant) : null;
      return {label: `Vehicle added: ${name(a.model)}${pv ? ` (${pv.label}, police look)` : a.police ? ' (police look)' : ''}${a.spot ? ` (${prop(pid)}${x === 'ambient' ? ', parking' : ''}, spot ${Number(y ?? x) + 1})` : ''}`, value: '', newValue: (a.spot ? 'added' : 'first free spot') + plate(a)};
    }), ...rems.map(r => ({label: `Vehicle removed: ${r.label || r.ident}`, value: r.from || 'parked', newValue: 'removed'})),
    ...reps.map(r => ({label: `Vehicle replaced: ${carAt(r.spot)}`, value: carAt(r.spot), newValue: `${name(r.model)}${r.police && r.variant ? ` (${gaVariant(X.byId.get(r.model), r.variant)?.label || r.variant}, police look)` : r.police ? ' (police look)' : ''}`})),
    ...gives.map(pid => ({label: `Property given: ${prop(pid)}`, value: '', newValue: 'owned'})),
    ...Object.values(g.plates || {}).map(p => { const v = (G.vehicles || []).find(x => x.key === p.key); return {label: `Plate: ${v ? name(v.model) : p.key}`, value: p.from, newValue: p.to}; }),
    ...Object.entries(g.upgrades || {}).filter(([, a]) => a?.length).map(([k, a]) => { const v = (G.vehicles || []).find(x => x.key === k); return {label: `Upgrades: ${v ? name(v.model) : k}`, value: '', newValue: a.map(id => GA_UP_LABELS[id] || id).join(', ')}; }),
    ...Object.keys(g.untag || {}).map(k => { const v = (G.vehicles || []).find(x => x.key === k); return {label: `Red tag: ${v ? name(v.model) : k}`, value: 'tagged', newValue: 'cleared'}; }),
    ...Object.keys(g.untrack || {}).map(k => { const v = (G.vehicles || []).find(x => x.key === k); return {label: `Tracker: ${v ? name(v.model) : k}`, value: v?.trackerKind === 'integrated' ? 'standard' : 'advanced', newValue: 'removed'}; }), ...tracker];
  }

  // what a value in All stats or Save data stands for: a game name (left as it is), or one of Save Garage's own words,
  // which are translated: "Kenton treasure" (hashnames.py names those keys by what they are)
  const OWN_MEANS = new Set(['Kenton treasure']);
  const meansTag = m => `<small class="${OWN_MEANS.has(m.text) ? 'means-own' : 'means'}">${esc(m.kind)}: ${esc(m.text)}</small>`;

  // ---- featured stats
  function panelStats(s, d) {
    const unitOf = f => ({percent: ['percent', 'float', 0.01, '%'], ms: ['ms', null, 0.01, 'hours'], distance: ['distance', 'float', 0.01, 'km'],
                          money: ['count', null, 1, '$'], count: ['count', null, 1, ''], level: ['count', null, 1, ''], flag: ['flag', 'bool', 1, '']})[f.unit] || ['count', null, 1, ''];
    const rows = f => {
      const [unit, forced, step, unitLabel] = unitOf(f);
      const allSame = list => list.every(x => x.risk === f.risk);
      const own = f.risk === 'danger' && f.category !== 'trophies' ? riskTag('danger') : f.risk === 'tested' && !allSame(d.featured.filter(x => x.category === f.category)) ? riskTag('tested') : '';
      const limit = maxText(f);
      return `<div class="field"><div class="name">${esc(f.label)} ${own}<span class="help">${esc(f.help)}${limit ? ' ' + esc(limit) : ''}</span></div>
        <div class="inputs" data-spec="${esc(f.id)}">${f.entries.filter(e => !(f.autoTotal && e.owner === 0)).map(e => {
          const type = forced || e.type;
          return cell({kind: 'stat', key: `${e.group}:${e.row}`, narrow: true, label: OWNER[e.owner] + (unitLabel ? `, ${unitLabel}` : ''),
            value: e.value, display: type === 'bool' ? '' : toDisplay(e.value, unit), unit, type: type === 'bool' ? 'bool' : (e.type === 'float' ? 'float' : 'int'),
            step: e.type === 'float' || unit === 'ms' ? step : 1, max: e.type === 'bool' || f.max == null ? null : maxShown(f),
            attrs: `data-group="${esc(e.group)}" data-row="${e.row}" data-base="${e.base}" data-qual="${e.qual}" data-owner="${e.owner}" data-label="${esc(f.label + ' (' + OWNER[e.owner] + ')')}"`});
        }).join('')}${f.autoTotal ? (() => { const t = f.entries.find(e => e.owner === 0); return `<div class="cell auto narrow"><span class="lbl" id="total-${esc(f.id)}">Total, updates itself</span>
          <span class="with-unit"><input type="number" disabled value="${esc(toDisplay(t.value, unit))}" data-total="${esc(f.id)}" data-orig="${t.value}" aria-labelledby="total-${esc(f.id)}"></span><span class="was"></span></div>`; })() : ''}
        </div></div>`;
    };
    const cats = CATS.map(([id, name, help]) => {
      const list = d.featured.filter(f => f.category === id);
      if (!list.length) return '';
      const worst = list.every(f => f.risk === 'danger') ? 'danger' : list.every(f => f.risk === 'tested') ? 'tested' : 'caution';
      return `<div class="group"><div class="section-head"><h2>${name}</h2>${riskTag(worst)}<p>${esc(help)}</p></div><div class="fields">${list.map(rows).join('')}</div></div>`;
    }).join('');
    return `<div class="callout" style="margin-bottom:24px">Almost every stat here has been tested on a PS5: the game showed the edited values on its stats screens, kept them when it saved, and went on counting from them. Labels follow the game’s own stats screens. The times, distances, story and styles percentages and two gadget flags haven’t been tried yet: change a few, send the save, and check it loads before changing more.</div>${boostBar(s.file)}${cats}`;
  }

  // Max all: every stat below that has a limit goes up to it (the game’s own total where it has one). It never lowers a
  // value, leaves the Progress percentages to the Completion tab, and leaves each game-wide total to update itself.
  function boostPlan(file) {
    const out = [];
    for (const f of S.detail[file]?.featured || []) {
      if (f.category === 'progress' || f.max == null) continue;
      for (const e of f.entries) {
        if (e.type === 'bool' || (e.owner === 0 && f.entries.some(x => x.owner !== 0)) || typeof e.value !== 'number') continue;
        out.push({f, e});
      }
    }
    return out;
  }
  function boostBar(file) {
    const plan = boostPlan(file), d = draftOf(file).stats;
    const raise = plan.filter(x => x.e.value < x.f.max && d[`${x.e.group}:${x.e.row}`]?.newValue !== x.f.max).length;
    const undo = plan.some(x => d[`${x.e.group}:${x.e.row}`]?.newValue === x.f.max && x.e.value < x.f.max);
    if (!plan.length) return '';
    return `<div class="row cons-acts" style="margin-bottom:24px"><button class="btn small" data-act="stats-max" ${raise ? '' : 'disabled'}>Max all stats</button>
      ${undo ? '<button class="btn small quiet" data-act="stats-max-undo">Undo</button>' : ''}
      <span class="help">Raises every stat below that has a limit up to it, in one step: ${raise ? `${nf.format(raise)} to raise` : 'all are already at their limit'}. A value above its limit stays as it is. Check the new values, then save the edits.</span></div>`;
  }

  // ---- all stats browser
  function statIndex(file) {
    const t = S.stats[file];
    if (t.index) return t.index;
    const n = t.names;
    const ql = n.qual_labels || {}, ol = n.owner_labels || {};
    const bn = i => n.base[i] || `#${i}`, qn = i => (i === 0 ? '' : (n.qual[i] || (ql[i] ? (ql[i] === ql[i].toUpperCase() ? ql[i].toLowerCase() : ql[i]) : `#${i}`))), on = i => ol[i] || n.owner[i] || `#${i}`;
    // keys whose real name is unknown but whose meaning was worked out from the saves: shown as a description, marked
    const bm = n.base_meanings || {}, mq = new Set((n.meaning || {}).qual || []), mo = new Set((n.meaning || {}).owner || []);
    const labels = t.labels || {}, means = t.means || {};
    const pretty = l => l ? (l.charAt(0) + l.slice(1).toLowerCase()).replace(/\b(lucia|jason)\b/g, w => w[0].toUpperCase() + w.slice(1)) : '';
    const prot = new Set((t.protected[MONEY_GROUP] || []).map(String));
    const rows = [];
    for (const g of t.groups) {
      const vary = new Set(g.varies);
      for (let r = 0; r < g.value.length; r++) {
        const b = g.base[r], q = g.qual[r], desc = !n.base[b] && bm[b];
        const name = desc ? bm[b] + (qn(q) ? ` (${qn(q)})` : '') : bn(b) + (qn(q) ? '.' + qn(q) : '');
        const meaning = !!desc || (!n.qual[q] && mq.has(q)) || mo.has(g.owner[r]);
        const game = pretty(labels[`${g.key}:${r}`]);
        rows.push({g: g.key, type: g.type, r, b: g.base[r], q: g.qual[r], o: g.owner[r], v: g.value[r], vary: vary.has(r),
          named: !!(n.base[b] || n.qual[q] || game || desc), meaning, game, name, means: means[`${g.key}:${r}`], owner: on(g.owner[r]), qlab: n.qual[g.qual[r]] ? ql[g.qual[r]] || '' : '',
          locked: g.key === MONEY_GROUP && prot.has(String(g.base[r])), text: (game + ' ' + name + ' ' + (ql[g.qual[r]] || '') + ' ' + on(g.owner[r]) + ' ' + (n.owner[g.owner[r]] || '') + ' ' + (means[`${g.key}:${r}`]?.text || '') + ` #${g.base[r]} #${g.qual[r]}`).toLowerCase()});
      }
    }
    rows.sort((a, b) => (!!b.game - !!a.game) || (b.named - a.named) || (a.game || a.name).localeCompare(b.game || b.name) || a.b - b.b || a.q - b.q || a.o - b.o);
    return (t.index = rows);
  }

  function filteredStats(file) {
    const f = S.find;
    const words = f.q.toLowerCase().split(/\s+/).filter(Boolean);
    return statIndex(file).filter(x => (!f.varies || x.vary) && (!f.named || x.named) && (!f.game || x.game) && words.every(w => x.text.includes(w)));
  }

  function panelAll(s) {
    const f = S.find;
    return `<div class="section-head"><h2>All stats</h2>${riskTag('danger')}
        <p>Every stat in this save, ${nf.format(statIndex(s.file).length)} in all. Stats the game shows on its stats screens use the game’s own wording; other names were matched by their hash and are very likely right. Where the real name is still unknown but the saves show what a stat holds, it gets a plain description in italics. The rest are shown as numbers.
        Stats the game uses usually change between your saves, so that filter is on by default. Change one thing at a time.</p></div>
      <div class="finder"><span class="search">${ic('search')}<input type="search" placeholder="Search, for example kills, time running, or #103" value="${esc(f.q)}" data-find="q" aria-label="Search stats"><kbd class="kbd" data-no-i18n aria-hidden="true">/</kbd></span>
        <label class="toggle"><input type="checkbox" role="switch" data-find="varies" ${f.varies ? 'checked' : ''}><span class="track" aria-hidden="true"></span> Only stats that change between my saves</label>
        <label class="toggle"><input type="checkbox" role="switch" data-find="named" ${f.named ? 'checked' : ''}><span class="track" aria-hidden="true"></span> Only named stats</label>
        <label class="toggle"><input type="checkbox" role="switch" data-find="game" ${f.game ? 'checked' : ''}><span class="track" aria-hidden="true"></span> Only stats the game shows</label></div>
      <div id="allrows">${allRows(s)}</div>`;
  }

  function allRows(s) {
    const list = filteredStats(s.file);
    const shown = list.slice(0, S.find.limit);
    if (!list.length) return '<div class="empty">No stats match. Clear the search or turn off a filter.</div>';
    return `<table class="raw"><thead><tr><th>Stat</th><th>Whose</th><th>Type</th><th>Value</th></tr></thead><tbody>${shown.map(x => {
      const dr = draftOf(s.file).stats[`${x.g}:${x.r}`];
      const lid = 'st-' + x.g.replace(/[^\w-]/g, '') + '-' + x.r;
      const attrs = `data-edit="stat" data-key="${esc(x.g)}:${x.r}" data-group="${esc(x.g)}" data-row="${x.r}" data-base="${x.b}" data-qual="${x.q}" data-owner="${x.o}" data-label="${esc(x.name + ' (' + x.owner + ')')}"`;
      let input;
      if (x.locked) input = `<span class="lock">${esc(fmtRaw(x.v, x.type))}, managed by the Money tab</span>`;
      else if (x.type === 'bool') input = `<label class="toggle"><input type="checkbox" ${attrs} data-type="bool" data-unit="flag" data-orig="${x.v ? 1 : 0}" ${(dr ? dr.newValue : x.v) ? 'checked' : ''}><span class="track" aria-hidden="true"></span> ${(dr ? dr.newValue : x.v) ? 'true' : 'false'}</label>`;
      else input = `<input type="number" ${attrs} data-type="${x.type === 'float' ? 'float' : 'int'}" data-unit="${x.type === 'float' ? 'raw-float' : 'count'}" min="0" max="${capOf(x)}" step="${x.type === 'float' ? 'any' : 1}"
        data-init="${esc(String(x.v))}" data-orig="${esc(JSON.stringify(x.v))}" value="${esc(String(dr ? dr.newValue : x.v))}" aria-labelledby="${lid}">`;
      return `<tr class="${dr ? 'changed' : ''}"><td class="key${x.meaning && !x.game ? ' described' : ''}"><span id="${lid}">${esc(x.game || x.name)}</span><small>${x.game ? esc(x.name) + ', ' : x.qlab ? esc(x.qlab) + ', ' : ''}${x.meaning && !x.game ? 'real name unknown, described from how it behaves in saves, ' : ''}#${x.b}${x.q ? ' / #' + x.q : ''}</small></td><td>${esc(x.owner)}</td><td>${esc(x.type)}${x.type === 'bool' ? '' : `<small>up to ${esc(compact.format(capOf(x)))}</small>`}</td><td>${input}${x.means ? meansTag(x.means) : ''}</td></tr>`;
    }).join('')}</tbody></table>${list.length > shown.length ? `<div class="more"><button class="btn small" data-act="more">Show more (${nf.format(list.length - shown.length)} left)</button></div>` : ''}`;
  }

  const fmtRaw = (v, t) => t === 'float' ? nf2.format(v) : nf.format(v);
  const compact = new Intl.NumberFormat('en', {notation: 'compact', maximumFractionDigits: 1});
  // All stats: a cap far below where a counter could overflow as the game keeps adding to it (the meaning of most of
  // these stats is unknown, so this guards against the worst breakage, not against every bad value)
  const SAFE_MAX = {int64: 999999999999, int32: 9999999, u32: 9999999, int16: 9999, u8: 99, float: 999999999};
  // a stat already holding more than the cap isn't a simple counter (often an id or a set of flags): keep the type's range
  const capOf = x => Math.abs(x.v) > (SAFE_MAX[x.type] ?? Infinity) ? TYPE_MAX[x.type] : (SAFE_MAX[x.type] ?? TYPE_MAX[x.type]);

  // featured stats: the reasonable max in the units the field shows, and in words
  const maxShown = f => f.unit === 'ms' ? Math.floor(f.max / 3600000) : f.unit === 'distance' ? Math.floor(f.max / 1000) : f.max;
  function maxText(f) {
    if (f.max == null) return '';
    const n = nf.format(maxShown(f));
    const shown = f.unit === 'percent' ? `${n}%` : f.unit === 'ms' ? `${n} hours` : f.unit === 'distance' ? `${n} km` : f.unit === 'money' ? `$${n}` : n;
    return `Max ${shown}${f.maxWhy ? ', ' + f.maxWhy : ''}.`;
  }

  // ---- trophies
  // ---- completion: the game's own 100% checklist, line by line, with what can be picked for each
  // how a checklist line is completed here: [kind, feature or key, line key]
  const LINE_PICK = {
    bankjobs: ['rob', 'robberies', 'bankjobs'], paydayloans: ['rob', 'robberies', 'paydayloans'], smashngrabs: ['rob', 'robberies', 'smashngrabs'],
    stickups: ['rob', 'robberies', 'stickups'], vaults: ['rob', 'robberies', 'vaults'], narcotics: ['rob', 'fencing', 'narcotics'],
    jewelry: ['rob', 'fencing', 'jewelry'], markedbills: ['rob', 'fencing', 'markedbills'], vehiclesfenced: ['rob', 'fencing', 'vehicles'],
    cardsets: ['coll', 'cards'], magazines: ['coll', 'magazines'], styles: ['coll', 'watches'],
    meditation: ['feat', 'activities'], hoops: ['feat', 'hoops'], vehicles: ['feat', 'vehicles'], challenges: ['feat', 'challenges'],
    animals: ['comp', 'animals'], weapons: ['comp', 'weapons'], stunts: ['stunts'],
    races: ['act', 'races'], racechallenges: ['act', 'racechallenges'], shootingranges: ['act', 'shootingranges'], videogames: ['act', 'videogames'],
    pool: ['act', 'pool'], minigolf: ['act', 'minigolf'], drones: ['act', 'drones'], bret: ['act', 'bret'],
    // experiments from the 100% saves: tables marked found as a bulk edit leaves them, counters set with no items behind them
    waink: ['coll', 'scantargets'], underwater: ['coll', 'scantargets'], kenton: ['coll', 'kenton'],
    flamingos_or_playlists_1: ['coll', 'flamingoplaylists'], flamingos_or_playlists_2: ['coll', 'flamingoplaylists'],
    optionaltasks: ['cnt', 'tasks'], gangs: ['cnt', 'gangs']};
  // why the other lines have to be played
  const LINE_WHY = {
    story: 'Play the missions.', optionaltasks: 'Play them. The game records a task only once it’s played.',
    gangs: 'Play them. A clear is written in three places and hands out its own weapons, vehicles and safes.'};
  const EXP_LINES = new Set(['bret', 'waink', 'underwater', 'kenton', 'flamingos_or_playlists_1', 'flamingos_or_playlists_2', 'optionaltasks', 'gangs']);                                         // lines only offered as experiments
  // seen in the game's stats (27 Nov) or on its 100% screen (30 Nov, title update 930.087.001) after a PS5 test
  const TESTED_LINES = new Set(['bankjobs', 'paydayloans', 'smashngrabs', 'stickups', 'vaults', 'narcotics', 'jewelry', 'markedbills', 'vehiclesfenced',
    'cardsets', 'magazines', 'meditation', 'styles', 'races', 'racechallenges', 'shootingranges', 'videogames', 'pool', 'minigolf', 'hoops', 'drones',
    'stunts', 'challenges', 'bret', 'vehicles', 'weapons', 'animals']);
  const EXP_COLL = ['bookswaps', 'magazinestyles', 'flamingos', 'scantargets', 'unidentified', 'kenton', 'extras'];   // collectibles only offered as experiments
  const EXP_PICK = EXP_COLL.concat(['flamingoplaylists']);                    // what a pick may name (flamingoplaylists = flamingos + the unnamed 112)
  const FEAT_ALL = {discovery: {categories: 'all'}, gyms: {gyms: 'all'}, activities: {spots: 'all', character: 'lucia'},
    hoops: {hoops: 'all', scored: true, county_counters: 'update'}, vehicles: {count: 'min'}, challenges: {categories: 'all'}};
  // the game's checklist lines are in capitals: shown in sentence case, keeping the names that have their own spelling
  const sentence = t => {
    const x = String(t || ''), letters = x.replace(/[^A-Za-z]/g, ''), caps = letters.replace(/[^A-Z]/g, '').length;
    if (!letters || caps / letters.length < .7) return x;
    return (x.charAt(0) + x.slice(1).toLowerCase()).replace(/\bwaink\b/i, 'WAiNK').replace(/\bbret's\b/i, 'Bret’s').replace(/\bkenton\b/i, 'Kenton');
  };

  function pickRob(file, feat, key, on) {
    const d = draftOf(file).completion, cur = new Set(d[feat]?.lines || []);
    if (on) cur.add(key); else cur.delete(key);
    if (cur.size) d[feat] = feat === 'robberies' ? {lines: [...cur], vaults: 'large'} : {lines: [...cur], character: 'lucia'}; else delete d[feat];
  }
  function pickColl(file, key, on) {
    const d = draftOf(file).completion, cur = new Set(d.collectibles?.categories || []);
    if (on) cur.add(key); else cur.delete(key);
    const exp = [...cur].filter(k => EXP_PICK.includes(k));
    if (cur.size) d.collectibles = {categories: [...cur], card_items: 'skip', watch_items: 'skip', ...(exp.length ? {experimental: exp} : {})};
    else delete d.collectibles;
  }
  // medals Save Garage 1.36 wrote: highestmedal 3 counted as gold, which the game reads as silver (activities2.py)
  const oldSilver = l => (l?.medals?.silver || 0) > 0 && l.counter > l.done;
  // a medal line that reads done with courses below gold: Raise to gold writes them as a completed save holds them, the
  // shooting ranges' verified write; on race challenges (inferred) only to put right what 1.36 wrote
  const canRaise = l => (l?.belowGold || 0) > 0 && l.counter >= l.of && (l.confidence === 'verified' || oldSilver(l));
  // the activities pick: 'full' for verified, tested and experimental lines (races and drones, tested on a PS5: the game's
  // own per-item records), raises and the separate VC pick, else the counter. 'full' on a line neither verified nor
  // tested, and Bret's decks, need unverified_ok
  // courses: the shooting-range courses picked one by one (issue #37), kept while the shooting ranges stay picked
  function actPick(lines, cur, courses) {
    const level = {};
    for (const k of cur) { const l = lines.find(x => x.key === k) || {}; level[k] = k === 'vc' || l.confidence === 'verified' || l.confidence === 'tested' || l.confidence === 'experimental' || canRaise(l) ? 'full' : 'counter'; }
    return {lines: [...cur], level, unverified_ok: cur.has('bret') || [...cur].some(k => level[k] === 'full' && !['verified', 'tested'].includes((lines.find(x => x.key === k) || {}).confidence)),
            ...(courses && cur.has('shootingranges') ? {courses} : {})};
  }
  // a line picked or taken back; picking the shooting ranges as a whole drops a course-by-course pick
  function pickAct(file, key, on) {
    const d = draftOf(file).completion, lines = S.comp[file].activities2?.lines || [], cur = new Set(d.activities2?.lines || []);
    if (on) cur.add(key); else cur.delete(key);
    if (cur.size) d.activities2 = actPick(lines, cur, key === 'shootingranges' ? null : d.activities2?.courses); else delete d.activities2;
  }
  // the shooting-range courses below gold that will get it: ids (null: every one, the whole line; []: none)
  function pickCourses(file, ids) {
    const d = draftOf(file).completion, lines = S.comp[file].activities2?.lines || [], cur = new Set(d.activities2?.lines || []);
    const below = ((lines.find(l => l.key === 'shootingranges') || {}).items || []).filter(x => (x.medal || 0) < 4).map(x => x.id);
    if (ids && !ids.length) cur.delete('shootingranges'); else cur.add('shootingranges');
    const some = ids && ids.length && ids.length < below.length ? below.filter(id => ids.includes(id)) : null;
    if (cur.size) d.activities2 = actPick(lines, cur, some); else delete d.activities2;
  }
  // the courses a pick gets gold on: all of them below gold, the ones picked, or none
  function srPicked(file) {
    const p = draftOf(file).completion.activities2, sr = (S.comp[file]?.activities2?.lines || []).find(l => l.key === 'shootingranges');
    if (!p?.lines?.includes('shootingranges') || !sr) return new Set();
    return new Set(p.courses || (sr.items || []).filter(x => (x.medal || 0) < 4).map(x => x.id));
  }
  function pickComp(file, group, on) {
    const d = draftOf(file).completion, g = new Set(d.compendium?.groups || []);
    if (on) g.add(group); else g.delete(group);
    if (g.size) d.compendium = {groups: [...g]}; else delete d.compendium;
  }
  // counter-only parts (optional tasks, gang operations): the counter and the percentage, no records (tasks.py, gangs.py)
  function pickCnt(file, part, on) {
    const d = draftOf(file).completion;
    if (on) d[part] = {counter_only: true}; else delete d[part];
  }
  function pickFeat(file, feat, on) {
    const d = draftOf(file).completion;
    if (on) d[feat] = JSON.parse(JSON.stringify(FEAT_ALL[feat])); else delete d[feat];
  }
  const openStunts = file => (S.comp[file].stunts?.groups || []).filter(g => g.done < g.count).map(g => g.id);

  function linePicked(file, key) {
    const d = draftOf(file).completion, p = LINE_PICK[key];
    if (!p) return false;
    if (p[0] === 'rob') return !!d[p[1]]?.lines?.includes(p[2]);
    if (p[0] === 'coll') return !!d.collectibles?.categories?.includes(p[1]);
    if (p[0] === 'act') return !!d.activities2?.lines?.includes(p[1]);
    if (p[0] === 'comp') return !!d.compendium?.groups?.includes(p[1]);
    if (p[0] === 'cnt') return !!d[p[1]];
    if (p[0] === 'feat') return p[1] === 'challenges' ? d.challenges?.categories === 'all' : !!d[p[1]];
    return (S.stuntSel[file] || new Set()).size > 0;
  }
  // a line whose part of the save couldn't be read can't be picked
  const lineReady = (file, key) => {
    const p = LINE_PICK[key], C = S.comp[file];
    if (!p) return false;
    const need = {rob: p[1], coll: 'collectibles', act: 'activities2', comp: 'compendium', stunts: 'stunts', cnt: p[1]}[p[0]] || p[1];
    return !!C[need];
  };

  function setLine(file, key, on) {
    const p = LINE_PICK[key];
    if (!p || !lineReady(file, key)) return;
    if (p[0] === 'rob') pickRob(file, p[1], p[2], on);
    else if (p[0] === 'coll') pickColl(file, p[1], on);
    else if (p[0] === 'act') pickAct(file, p[1], on);
    else if (p[0] === 'comp') pickComp(file, p[1], on);
    else if (p[0] === 'feat') pickFeat(file, p[1], on);
    else if (p[0] === 'cnt') pickCnt(file, p[1], on);
  }

  // every line that can be done, plus the extras that go with them (map discoveries, gyms, convenience stores);
  // experimental parts only when asked for
  async function pickEverything(file, withExp) {
    const C = S.comp[file], lines = C.checklist?.lines || [];
    for (const l of lines) {
      const p = LINE_PICK[l.key];
      if (!p || p[0] === 'stunts' || l.done || (l.percent ?? 0) >= 100 || (EXP_LINES.has(l.key) && !withExp)) continue;
      setLine(file, l.key, true);
    }
    if (C.discovery) pickFeat(file, 'discovery', true);
    if (C.gyms) pickFeat(file, 'gyms', true);
    if (C.robberies?.lines?.some(l => l.key === 'convenience' && !l.done)) pickRob(file, 'robberies', 'convenience', true);
    if (C.collectibles) for (const k of EXP_COLL) pickColl(file, k, !!withExp && (C.collectibles.categories || []).some(c => c.key === k && c.found < c.entries));
    if (withExp && C.activities2) pickAct(file, 'bret', true);
    const st = C.stunts ? openStunts(file) : [];
    if (st.length) await setStunts(file, st);
    else { S.mainKey = ''; renderMain(); renderPending(); renderCounts(); }
  }
  // Clear picks: the checklist's picks; the cheats pick has its own Undo
  async function clearPicks(file) {
    const d = draftOf(file), cheats = d.completion?.cheats, awards = d.completion?.awards;
    d.completion = {...(cheats ? {cheats} : {}), ...(awards ? {awards} : {})};
    await setStunts(file, []);
  }

  // the checklist as it would be after the picks so far, worked out by the app (nothing is written)
  function schedulePreview(file) {
    const P = S.preview[file] || (S.preview[file] = {});
    const d = draftOf(file);
    const body = {file, stats: Object.values(d.stats), completion: checklistPicks(d.completion), guns: d.guns || {}, items: wdCount(d.items) ? {add: Object.values(d.items)} : {},
                  garage: gaEdit(d.garage || {}) || {}};
    const sig = JSON.stringify(body);
    if (sig === P.want) return;
    P.want = sig;
    clearTimeout(P.t);
    if (!Object.keys(body.completion).length && !Object.keys(d.stats).length && !gunCount(d.guns) && !wdCount(d.items) && !gaCount(d.garage)) { P.data = null; P.sig = sig; P.busy = false; return; }
    P.busy = true;
    P.t = setTimeout(async () => {
      let data;
      try { data = await api('/api/preview', body); } catch (e) { data = {ok: false, failed: [], detail: e.code}; }
      if (P.want !== sig) return;                  // a newer pick is on its way
      P.data = data; P.sig = sig; P.busy = false;
      if (S.tab === 'completion' && S.slot === file) { S.mainKey = ''; renderMain(); }
    }, 500);
  }

  // The Completion page's warning when the edits so far would make saving fail (pull request #119, ongaudi). The preview
  // (completion_preview in engine/app.py) lists the parts that fail on their own: the Completion picks it is sent
  // (checklistPicks: savedit.COMPLETION_KEYS less cheats, missedEvents, storyFixes and awards) and guns, items, garage
  // and stats. Each is named as its tab or heading names it, in a span of its own so the page's translations take it.
  const PREVIEW_PART = {stats: 'Stats', guns: 'Guns', items: 'Wardrobe and gear', garage: 'Garage', compendium: 'Compendium',
    discovery: 'Map discoveries', challenges: 'Challenges', gyms: 'Gym memberships', activities: 'Meditation spots',
    robberies: 'Robberies', fencing: 'Fencing', activities2: 'Activities', hoops: 'Basketball hoops', vehicles: 'Vehicle compendium',
    collectibles: 'Collectibles', tasks: 'Optional tasks', gangs: 'Gang operations', sidemissions: 'PS5 Side Missions & 1st-Place Races', stuntDiscovery: 'Stunts'};
  const previewFailureLabel = part => PREVIEW_PART[part] || sentence(String(part).replace(/[_-]+/g, ' '));

  // the code of the first refusal: detail is its repr(), FeatureError('item_limit') or SaveError('verify_failed')
  // (any part can raise most codes: item_limit also comes from guns and the garage, not_offered from robberies)
  const previewFailureCode = detail => String(detail || '').match(/(?:FeatureError|SaveError)\(['"]([a-z_]+)['"]/)?.[1] || '';

  // the warning's HTML, or '' when there is nothing to say (the preview request itself failed)
  function previewFailureCallout(failed, detail, d) {
    const code = previewFailureCode(detail), why = code && ERR['save_' + code] || '';
    if (!failed.length && !why) return '';
    const parts = failed.length ? `<span>Saving would fail because of the edits in:</span> ${failed.map(p => `<span>${esc(previewFailureLabel(p))}</span>`).join(', ')}.`
      : '<span>Each of these edits works on its own, but saving them all together would fail.</span>';
    const n = code === 'item_limit' && failed.includes('items') ? wdCount(d.items) : 0;
    const picked = !n ? '' : n === 1 ? '1 item is picked under Wardrobe and gear.' : `${nf.format(n)} items are picked under Wardrobe and gear.`;
    return `<div class="callout danger">${parts}${picked ? ` <span>${esc(picked)}</span>` : ''}${why ? ` <span>${esc(why)}</span>` : ''} <span>Undo them, or reload the save.</span></div>`;
  }

  function compSummary(s) {
    const C = S.comp[s.file], ck = C.checklist, P = S.preview[s.file] || {}, d = draftOf(s.file);
    const now = ck?.overall ? (ck.overall.stored ?? ck.overall.computed) : null;
    const picks = partCount(d.completion) + ((S.stuntSel[s.file]?.size) ? 1 : 0);      // the cheats change no 100% line
    const ready = P.data?.ok && !P.busy;
    const after = picks && ready ? P.data.overall.computed : null;
    const pct = v => v == null ? '–' : `${nf2.format(v)}%`;
    const w = v => `${Math.max(0, Math.min(100, v || 0))}%`;
    const failed = P.data && !P.data.ok && !P.busy ? (P.data.failed || []) : [];
    const exp = !!S.compExp[s.file];
    return `<div class="comp-summary">
        <div class="nums">
          <div><span class="lbl">100% completion now</span><span class="big">${pct(now)}</span></div>
          <div class="after${picks ? '' : ' muted'}"><span class="lbl">After your picks</span><span class="big">${!picks ? '–' : P.busy ? '…' : pct(after)}</span>
            ${picks && P.busy ? '<span class="lbl">Working it out</span>' : ''}</div>
        </div>
        <div class="meter" role="img" aria-label="${now == null ? '' : `${nf2.format(now)}% now${after != null ? `, ${nf2.format(after)}% after your picks` : ''}`}">
          <span class="now" style="width:${w(now)}"></span>${after != null && after > now ? `<span class="gain" style="inset-inline-start:${w(now)};width:${w(after - now)}"></span>` : ''}</div>
        <div class="row">
          <button class="btn primary" data-act="pick-all">Pick everything that can be done</button>
          ${picks ? '<button class="btn" data-act="pick-none">Clear picks</button>' : ''}
          <label class="toggle small"><input type="checkbox" role="switch" data-act="pick-exp" ${exp ? 'checked' : ''}><span class="track" aria-hidden="true"></span> Include experiments (Bret’s decks, book swaps, magazine styles, cocaine flamingos)</label>
        </div>
        ${P.data && !P.data.ok && !P.busy ? previewFailureCallout(failed, P.data.detail, d) : ''}
        <p class="note">Experiments marked “Try it” are what the 100% saves show: collectible tables marked found in bulk (the underwater and WAiNK scan targets, the unnamed ones, Kenton’s sets) and counters set with no tasks or operations behind them (optional tasks, gang operations). They make the checklist read 100% but play nothing: no rewards, items or unlocks come with them.</p>
        <p class="note">Each pick marks things found and completed the way the game records them, sets the counters to match, and works the 100% figure out again. Prize money, rewards and trophies aren’t given.</p>
        <p class="note">Tested on a PS5 with every pick at once: the save loads and plays, and the game’s 100% screen shows every line as written. Gym memberships and map discoveries show in the game’s stats too. The game shows the 100% figure about one point higher than the one worked out here. Not checked yet: gold on each shooting-range course, the stunt icons and the Fleeca - Tequesta vault on the map, and the compendium’s own pages.</p>
      </div>`;
  }

  function lineRow(s, l, a) {
    const money = l.of != null && l.of >= 1000;
    const fmt = (v, of) => of == null ? (typeof v === 'number' ? nf2.format(v) + '%' : '') : money ? `$${nf.format(v)} of $${nf.format(of)}` : `${nf.format(v)} of ${nf.format(of)}`;
    const p = LINE_PICK[l.key], picked = linePicked(s.file, l.key), exp = EXP_LINES.has(l.key);
    const full = l.done || (l.percent ?? 0) >= 100;
    const raise = p?.[0] === 'act' && canRaise((S.comp[s.file].activities2?.lines || []).find(x => x.key === p[1]));
    // a done line the same pick would still change (an older version completed it; reapply.py): Apply again picks it
    const again = full && !raise && lineReady(s.file, l.key) && S.comp[s.file].again?.[l.key];
    let act;
    if (full && raise) act = `<button class="btn small pick${picked ? ' on' : ''}" data-act="line-pick" data-line="${esc(l.key)}" aria-pressed="${picked}">${picked ? 'Picked' : 'Raise to gold'}</button>`;
    else if (again && picked) act = `<button class="btn small pick on" data-act="line-pick" data-line="${esc(l.key)}" aria-pressed="true">Picked</button><small class="tested">Will be applied again.</small>`;
    else if (again) act = `<span class="done-mark">Done, can be updated</span> <button class="btn small" data-act="line-again" data-line="${esc(l.key)}">Apply again</button><small class="tested">This version of Save Garage writes more for this line.</small>`;
    else if (full) act = '<span class="done-mark">Done</span>';
    else if (!p) act = `<span class="why">${esc(LINE_WHY[l.key] || 'Not possible from the save yet.')}</span>`;
    else if (!lineReady(s.file, l.key)) act = '<span class="why">This part of the save can’t be read yet.</span>';
    else act = `<button class="btn small pick${picked ? ' on' : ''}" data-act="line-pick" data-line="${esc(l.key)}" aria-pressed="${picked}">${picked ? 'Picked' : exp ? 'Try it' : 'Complete'}</button>${exp ? '<small>Experiment</small>' : ''}${TESTED_LINES.has(l.key) ? '<small class="tested">Tested on PS5</small>' : ''}`;
    const moved = a && a.value !== l.value;
    const pctNow = Math.max(0, Math.min(100, l.percent ?? 0)), pctAfter = moved ? Math.max(0, Math.min(100, a.percent ?? 0)) : pctNow;
    return `<tr class="${picked ? 'picked' : ''}${full ? ' full' : ''}">
        <td class="key">${esc(sentence(l.label))}${l.grade === 'partial' ? '<small>Only part of this can be done here.</small>' : ''}
          <span class="mini" aria-hidden="true"><span style="width:${pctNow}%"></span>${pctAfter > pctNow ? `<span class="add" style="inset-inline-start:${pctNow}%;width:${pctAfter - pctNow}%"></span>` : ''}</span></td>
        <td class="num">${fmt(l.value, l.of)}${moved ? `<small class="after">${fmt(a.value, a.of)} after</small>` : ''}${itemsChip(l)}</td>
        <td class="num">${l.weight}%</td><td class="act">${act}</td></tr>`;
  }

  // whether the items behind a line (records, map flags, per-item rows) agree with it (checklist.py itemsAgree): shown on
  // lines with some progress, and always where they don't
  const itemsChip = l => l.itemsAgree === false ? '<small class="ia bad">Set without its items</small>'
    : !(l.value > 0 || (l.percent ?? 0) > 0) ? '' : l.itemsAgree === true ? '<small class="ia ok">Items agree</small>' : '<small class="ia">Can’t be checked</small>';
  function checklistSections(s) {
    const C = S.comp[s.file], ck = C.checklist, P = S.preview[s.file] || {};
    if (!ck?.lines) return '<div class="callout danger">This save’s 100% checklist can’t be read, so the lines below can’t be shown. The parts further down still work.</div>';
    const bad = (ck.items?.disagree || []).length;
    const set = !bad ? '' : `<div class="callout">${bad === 1 ? '1 line was set without the items behind it.' : `${nf.format(bad)} lines were set without the items behind them.`}</div>`;
    const after = P.data?.ok && !P.busy ? Object.fromEntries(P.data.lines.map(l => [l.key, l])) : {};
    const secs = [...new Set(ck.lines.map(l => l.section))];
    return set + secs.map(sec => {
      const lines = ck.lines.filter(l => l.section === sec);
      const done = lines.filter(l => l.done || (l.percent ?? 0) >= 100).length;
      return `<div class="group"><div class="section-head"><h3>${esc(sentence(sec).replace(' & ', ' and '))}</h3><span class="note">${done} of ${lines.length} lines done</span></div>
        <table class="raw ck"><thead><tr><th>Line</th><th class="num">In this save</th><th class="num">Worth</th><th><span class="vh">Complete</span></th></tr></thead>
          <tbody>${lines.map(l => lineRow(s, l, after[l.key])).join('')}</tbody></table></div>`;
    }).join('');
  }

  function stuntGroups(s) {
    const c = S.comp[s.file].stunts;
    if (!c) return '';
    const sel = S.stuntSel[s.file] || new Set();
    const row = g => {
      const marked = sel.has(g.id), all = g.done >= g.count;
      return `<div class="field"><div class="name">${esc(g.label)}<span class="help">${nf.format(g.done)} of ${nf.format(g.count)} done in this save${g.gameTotal !== g.count ? ` (the game has ${nf.format(g.gameTotal)})` : ''}.</span></div>
        <div class="inputs">${marked ? `<span class="note">Marked done. Save edits to apply it.</span> <button class="btn small" data-act="stunts-undo" data-group="${g.id}">Undo</button>`
          : `<button class="btn small" data-act="stunts" data-group="${g.id}" ${all ? 'disabled' : ''}>${all ? 'All done' : 'Mark all done'}</button>`}</div></div>`;
    };
    const left = c.groups.filter(g => g.done < g.count && !sel.has(g.id)).length;
    return `<div class="group"><div class="section-head"><h3>Stunts</h3>${left > 1 ? '<button class="btn small" data-act="stunts" data-group="all">Mark every stunt done</button>' : ''}
        <p>The 100% checklist needs any ${nf.format(c.for100)} of the game’s 397 stunts. Unique stunts done in this save: ${c.uniqueTotal == null ? 'unknown' : nf.format(c.uniqueTotal)}. Under-the-bridge flights and knife flights can’t be told apart in the save, so they’re marked together.</p></div>
        <div class="fields">${c.groups.map(row).join('')}</div></div>`;
  }

  // ---- missed events (engine/socialposts.py): the save's missable events and what it shows about each. A post event
  // that the save shows unopened or missed can be re-offered by marking its announcement post read; No Paws Clause
  // (experimental) by removing the records the game wrote when Chase was killed; the others are detected only.
  // GET /api/completion carries 'missedEvents'; picks go in draftOf(file).completion.missedEvents as {event key:
  // 'read' | 'delivered'} for a post event and {noPawsClause: true}, and change no 100% line.
  const ME_HELP = {collab1010: 'A Chapter 3 side task: photograph five murals, enter the code 1010 at the garage behind Slator Towing, and win a one-off ’95 Grotti Cheetah and its garage.',
                   noPawsClause: 'A night-time encounter from Chapter 3 on: give Chase, a man in a fox costume, a ride away from the police on Miramar Drive in Crosstown. You get the Furry DW-9 or cash, and the Furverts’ hideout.',
                   badDriver: 'A Chapter 4 task: find Felipe at the bar in Millport before Power Play.'};
  // events re-offered and then played to the end on a PS5 (issue #68: sk666 got the car and the garage)
  const ME_TESTED = {collab1010: 'Tested on a PS5 to the end: after the re-offer, sk666 finished the task and got the car and the garage.'};
  // the game's own name for an event, where the save keys it by its text hash
  const ME_NAME = {noPawsClause: '“No Paws Clause” is the game’s own name for this encounter (text hash 4e808b50).'};
  // an event re-offered by removing the records the game wrote when it was missed (status 'experimental'): what the
  // edit changes, and what may happen in the game
  const ME_EXP = {noPawsClause: ['Re-offering it removes the five flags the game wrote when the police killed Chase. Nothing else in the save changes: the news article and the furry account’s post stay.',
                                 'The encounter may come back at night on Miramar Drive in Crosstown. Whether it does, and whether the reward is given again, is unknown.']};
  const ME_AGAIN = {noPawsClause: 'Re-offered already in this save: the flags the game wrote when the police killed Chase are cleared.'};
  const ME_STATE = {not_reached: 'The post hasn’t appeared in this save yet, so there’s nothing to re-offer.',
                    opened: 'This post is already marked read in this save.',
                    done: 'Done in this save.', done_likely: 'Probably done in this save.', missed: 'Missed in this save.',
                    open: 'Not missed in this save: it can still turn up.', unknown: 'This save can’t tell yet.'};
  // what 'done' means for an event, where the save can say more than "done"
  const ME_DONE = {noPawsClause: 'Done in this save: Chase survived the encounter.'};
  const ME_POST_STATE = {missed: 'Missed: the post was never opened, and its chapter is over.',
                         unopened: 'The post is in the save but hasn’t been opened yet.'};
  const ME_MODE = {read: ['Mark the post read', 'Writes the value the forum method uses (recommended).'],
                   delivered: ['Deliver it to both characters', 'Writes the value the game itself uses for a delivered, read post.']};
  function meMode(ev, m, cur) {
    const id = `me-${ev.key}-${m}`;
    return `<label class="opt-row" for="${id}"><input type="radio" id="${id}" name="me-${esc(ev.key)}" data-act="me-mode" data-event="${esc(ev.key)}" data-mode="${m}" ${cur === m ? 'checked' : ''}>
        <span class="opt-text"><span>${esc(ME_MODE[m][0])}</span><small>${esc(ME_MODE[m][1])}</small></span></label>`;
  }
  function missedEvents(s) {
    const C = S.comp[s.file].missedEvents;
    if (!C) return '<p class="note">This part of the save can’t be read yet.</p>';
    if (C.problem) return `<div class="callout">${esc(ERR['save_' + C.problem] || ERR.save_layout_changed)}</div>`;
    const d = draftOf(s.file).completion.missedEvents || {};
    const card = ev => {
      const picked = !!d[ev.key], mode = d[ev.key] || C.default;
      const state = ev.state || (ev.kind === 'post' ? (ev.present ? (ev.alreadyOn ? 'opened' : 'unopened') : 'not_reached') : 'unknown');
      const can = ev.canReoffer ?? (ev.kind === 'post' && ev.present);
      let body;
      const post = ev.kind === 'post', exp = ev.status === 'experimental';
      if (can) body = `<span class="note">${esc((post && ME_POST_STATE[state]) || ME_STATE[state] || '')}</span>`
        + `<label class="toggle"><input type="checkbox" role="switch" data-act="me-pick" data-event="${esc(ev.key)}" data-kind="${post ? 'post' : 'record'}" ${picked ? 'checked' : ''}><span class="track" aria-hidden="true"></span> Re-offer this event</label>`
        + (ME_EXP[ev.key] || []).map(x => `<span class="note">${esc(x)}</span>`).join('')
        + (picked ? (post ? `<fieldset class="me-modes"><legend class="vh">Which value to write</legend>${meMode(ev, 'read', mode)}${meMode(ev, 'delivered', mode)}</fieldset>` : '')
          + `<span class="note">Will be re-offered. Save edits to apply it.</span>` : '');
      else body = `<span class="why">${esc((state === 'done' && ME_DONE[ev.key]) || ME_STATE[state] || ME_STATE.unknown)}</span>`
        + (!post && state === 'missed' ? `<span class="note">${esc(!exp ? 'Save Garage can’t bring this one back yet: the record that would re-arm it is still unknown.'
          : ev.alreadyOn ? ME_AGAIN[ev.key] || '' : ERR.save_event_layout)}</span>` : '');
      const tag = can ? ` ${riskTag(ev.status === 'tested' || ME_TESTED[ev.key] ? 'tested' : exp ? 'experimental' : 'untested')}` : '';
      return `<div class="field me-event" data-state="${esc(state)}"><div class="name"><span data-no-i18n>${esc(ev.name)}</span>${tag}<span class="help">${esc(ME_HELP[ev.key] || '')}</span>${ME_NAME[ev.key] ? `<span class="help">${esc(ME_NAME[ev.key])}</span>` : ''}${can && ME_TESTED[ev.key] ? `<span class="help">${esc(ME_TESTED[ev.key])}</span>` : ''}</div>
          <div class="inputs">${body}</div></div>`;
    };
    return `<div class="group"><div class="section-head"><h3>Missed events</h3>${riskTag('tested')}
        <p>Re-offer a time-limited side activity that can no longer be started, by marking its announcement post read in the save.</p>
        <p>Confirmed in game, including on a save already past the story, where the activity normally can’t be started again. The method was found by eversi1ver on a GTA forum, and Kumima wrote up the steps in issue #68.</p>
        <p>Other missable events are listed too, so you can see what this save missed. Only an event with a switch can be brought back.</p></div>
        <div class="fields">${C.events.map(card).join('')}</div>
        <p class="note">Only the post’s state is changed, not the murals, code, car or garage: you play the activity in the game.</p></div>`;
  }

  // ---- story fixes (engine/storyfixes.py): known story softlocks the save shows, and a switch for the one a save is
  // stuck on. GET /api/completion carries 'storyFixes'; picks go in draftOf(file).completion.storyFixes as {fix key:
  // true}, and change no 100% line. The switch is only shown when the engine reads the save as stuck ('canFix').
  const SF_HELP = {raulCall: 'Chapter 4, Raul’s Plan: after Heavy Lifting or Photo/Shoot the story list says “Raul will call Lucia”, and the call never comes. Calling Raul goes to voicemail and the Meet Raul marker for Making Gainz never appears.'};
  const SF_STATE = {stuck: 'This save is stuck here: the story step that makes Raul call is marked finished, but Making Gainz hasn’t started.',
                    armed: 'Not stuck: the story step that makes Raul call is waiting to fire. Play as Lucia for a few minutes.',
                    done: 'Not stuck: Raul has already called in this save.',
                    not_reached: 'This save hasn’t reached this point of the story yet.',
                    no_sign: 'This save doesn’t show the known sign of this bug, so the fix isn’t offered. The call may still come: play as Lucia for a few minutes.',
                    unknown: 'This save can’t tell yet.'};
  const SF_WHAT = {raulCall: 'What it changes: one story-flow step (0x377F9929) moves from the finished list back to the active list, with an activation count of 1 and no results triggered. Nothing else in the save changes: no mission, money, fee, contact or timer.'};
  const SF_AFTER = {raulCall: 'After loading the save: switch to Lucia and walk around for 2 to 3 minutes. Raul should call, then Lucia calls Jason and the Meet Raul marker appears. Keep a copy of the stuck save.'};
  function storyFixes(s) {
    const C = S.comp[s.file].storyFixes;
    if (!C) return '<p class="note">This part of the save can’t be read yet.</p>';
    if (C.problem) return `<div class="callout">${esc(ERR['save_' + C.problem] || ERR.save_layout_changed)}</div>`;
    const d = draftOf(s.file).completion.storyFixes || {};
    const card = f => {
      const picked = !!d[f.key], can = !!f.canFix;
      let body = `<span class="${can ? 'note' : 'why'}">${esc(SF_STATE[f.state] || SF_STATE.unknown)}</span>`;
      if (can) body += (f.photoShoot === false ? `<span class="note">Photo/Shoot isn’t done in this save yet. Guides say Raul calls after it and after Abe’s fee is paid, so finish those first if you can.</span>` : '')
        + `<label class="toggle"><input type="checkbox" role="switch" data-act="sf-pick" data-fix="${esc(f.key)}" ${picked ? 'checked' : ''}><span class="track" aria-hidden="true"></span> Fix this</label>`
        + `<span class="note">${esc(SF_WHAT[f.key] || '')}</span>`
        + (picked ? `<span class="note">Will be fixed. Save edits to apply it.</span><span class="note">${esc(SF_AFTER[f.key] || '')}</span>` : '');
      return `<div class="field sf-fix" data-state="${esc(f.state)}"><div class="name"><span>${esc(f.name)}</span>${can ? ` ${riskTag(f.status === 'reported' ? 'reported' : 'experimental')}` : ''}<span class="help">${esc(SF_HELP[f.key] || '')}</span></div>
          <div class="inputs">${body}</div></div>`;
    };
    return `<div class="group"><div class="section-head"><h3>Story fixes</h3>${riskTag('experimental')}
        <p>Repair a known story softlock in the save. A fix is only offered when this save shows the sign of that bug.</p>
        <p>Experimental: reported working on a PS5 by players, not tested on our own PS5 yet. The fix was shared on r/RockstarSupport.</p></div>
        <div class="fields">${(C.fixes || []).map(card).join('')}</div></div>`;
  }

  function smFilteredMissions(SM) {
    const f = S.sm, q = (f.q || '').trim().toLowerCase();
    return (SM.missions || []).filter(m => {
      if (f.giver && m.giver !== f.giver) return false;
      if (f.chapter && m.chapter !== f.chapter) return false;
      if (f.protagonist && m.protagonist !== f.protagonist) return false;
      if (f.trophy && m.trophy !== f.trophy) return false;
      if (f.timeSensitive && !m.timeSensitive) return false;
      if (q && !(m.title.toLowerCase().includes(q) || m.internalKey.toLowerCase().includes(q)
          || m.hash.toLowerCase().includes(q) || m.giver.toLowerCase().includes(q)
          || (m.trophy && m.trophy.toLowerCase().includes(q)))) return false;
      return true;
    });
  }

  function smListHtml(s) {
    const SM = S.comp[s.file]?.sidemissions;
    if (!SM) return '';
    const pick = draftOf(s.file).completion.sidemissions;
    const allMissionsStaged = pick && (pick.mode === 'all' || pick.mode === 'missions99');
    const selectedSet = new Set(pick?.mode === 'selected' ? (pick.hashes || []).map(x => String(x).toLowerCase()) : []);
    const list = smFilteredMissions(SM);
    if (!list.length) return '<p class="note">No optional side missions match the current filters.</p>';
    const byGiver = new Map();
    for (const m of list) {
      if (!byGiver.has(m.giver)) byGiver.set(m.giver, []);
      byGiver.get(m.giver).push(m);
    }
    const statusLabel = (m, staged) => m.done ? '<span class="sm-badge sm-done">Completed</span>'
      : staged ? '<span class="sm-badge sm-will">Will Complete</span>'
      : m.status === 'in_progress' ? '<span class="sm-badge sm-warn">In Progress</span>'
      : m.status === 'active' ? '<span class="sm-badge sm-warn">Active</span>'
      : m.status === 'partial' ? '<span class="sm-badge sm-warn">Partial</span>'
      : '<span class="sm-badge sm-todo">Not Started</span>';
    return `<div class="sm-groups">${[...byGiver.entries()].map(([giver, rows]) => {
      const doneN = rows.filter(m => m.done).length;
      return `<div class="sm-group"><div class="sm-group-head"><strong>${esc(giver)}</strong><span>${doneN} / ${rows.length} completed</span></div>
        <div class="sm-rows">${rows.map(m => {
          const staged = !m.done && (allMissionsStaged || selectedSet.has(m.hash.toLowerCase()));
          return `<label class="sm-row${m.done ? ' is-done' : staged ? ' is-staged' : ''}">
            <input type="checkbox" data-sm-hash="${esc(m.hash)}" ${(m.done || staged) ? 'checked' : ''} ${(m.done || allMissionsStaged) ? 'disabled' : ''}>
            <div class="sm-row-main">
              <div class="sm-row-top"><span class="sm-title" data-no-i18n>${esc(m.title)}</span><code class="sm-hash">${esc(m.hash)}</code></div>
              <div class="sm-badges">
                <span class="sm-badge">${esc(m.chapter)}</span>
                <span class="sm-badge">${esc(m.protagonist)}</span>
                ${m.timeSensitive ? `<span class="sm-badge sm-missable" title="${esc(m.missableNote || 'Time-sensitive / missable')}">⏳ Missable</span>` : ''}
                ${m.trophy ? `<span class="sm-badge sm-trophy">${esc(m.trophy)}</span>` : ''}
                <span class="sm-badge sm-req">${esc(m.requirementType)}</span>
                ${statusLabel(m, staged)}
              </div>
              ${m.missableNote ? `<div class="sm-note">${esc(m.missableNote)}</div>` : ''}
            </div>
          </label>`;
        }).join('')}</div></div>`;
    }).join('')}</div>`;
  }

  function sideMissionsPanel(s) {
    if (otherPlatform(S.state?.platform?.source)) return '';
    const SM = S.comp[s.file]?.sidemissions;
    if (!SM) return '';
    const sum = SM.summary || {}, F = SM.filters || {}, f = S.sm;
    const pick = draftOf(s.file).completion.sidemissions;
    const mcDone = (sum.liquorDone ?? 0) + (sum.rangePoolsDone ?? 0) + (sum.activityBlipsDone ?? 0);
    const mcTotal = (sum.liquorTotal ?? 14) + (sum.rangePoolsTotal ?? 12) + (sum.activityBlipsTotal ?? 63);
    const mcTip = `Liquor ${sum.liquorDone ?? 0}/${sum.liquorTotal ?? 14} · Shooting Ranges ${sum.rangePoolsDone ?? 0}/${sum.rangePoolsTotal ?? 12} · Activity & Hub Blips ${sum.activityBlipsDone ?? 0}/${sum.activityBlipsTotal ?? 63}`;
    const gangsReg = sum.gangsRegistered ?? 0, gangsSync = sum.gangsSynced ?? 0;
    const mapAllDone = sum.mapCheckmarksAllDone ?? true;
    const allComplete = sum.optional99Done >= sum.optional99Total && sum.subTasksDone >= sum.subTasksTotal
      && sum.ambientObjectivesDone >= sum.ambientObjectivesTotal && sum.racesAllFirstPlace
      && sum.checklistDoneLines >= sum.checklistTotalLines && mapAllDone;
    const opt = (vals, cur, allLabel) => `<option value="">${esc(allLabel)}</option>`
      + (vals || []).map(v => `<option value="${esc(v)}" ${v === cur ? 'selected' : ''}>${esc(v)}</option>`).join('');
    const stagedDesc = !pick ? '' : pick.mode === 'all'
      ? 'Staged: All 99 optional side missions, 186 sub-tasks/labs, 10 ambient objectives, 1st-place all 41 races/series, 13 gold race challenges, 42 drone trials, full 100% checklist, verified map checkmarks (14 liquor, 12 shooting range pools, 63 activity/hub blips, verified AOs) & 3-way Gang Operations sync. ScriptFlow & story locks stay untouched.'
      : pick.mode === 'missions99'
      ? 'Staged: All 99 optional side missions, 186 sub-tasks/labs & 10 ambient objectives (Completed + Victory).'
      : pick.mode === 'races'
      ? 'Staged: 1st-Place (Rank = 1) on all 41 races, all 6 series, race ContentPools, VC persistent records, 13 gold race challenges & 42 drone time trials.'
      : pick.mode === 'mapcheckmarks'
      ? 'Staged: Verified PS5 map checkmarks (14 liquor stores, 12 shooting range ContentPools / 42 gold tiers, 63 activity & race hub Discovery blips, verified active AOs) + 3-way Gang Operations sync (Enterprises + FlagState + Stats). ScriptFlow & ContentTags stay untouched.'
      : `Staged: ${(pick.hashes || []).length} selected optional side mission hash${(pick.hashes || []).length === 1 ? '' : 'es'} (Completed + Victory).`;
    const filtered = smFilteredMissions(SM), openFiltered = filtered.filter(m => !m.done).length;
    return `<div class="group sm-panel">
      <div class="section-head">
        <h3>PS5 Side Missions, 1st-Place Races, Map Checkmarks & 100% <span class="sm-ps5-tag">PS5 JSAV ONLY</span></h3>
        <p>Upserts every side mission, missable task, sub-stage, race, map checkmark, and registered gang operation by its unique 32-bit <code>joaat</code> hash into PS5 <code>ScriptGameCompletion</code>, <code>ScriptAmbientObjective</code>, <code>Discovery</code>, <code>ContentPools</code>, <code>ScriptContentPersistent</code>, <code>Enterprises</code>, and <code>Stats</code>. Existing story records, <code>ScriptFlow</code>, <code>ContentTags</code>, and story-chapter locks are never modified, and every write is verified on read-back.</p>
      </div>
      <div class="sm-metrics">
        <div class="sm-metric"><span>99 Optional Missions</span><strong>${sum.optional99Done} / ${sum.optional99Total}</strong></div>
        <div class="sm-metric"><span>Sub-Tasks & Labs</span><strong>${sum.subTasksDone} / ${sum.subTasksTotal}</strong></div>
        <div class="sm-metric"><span>⏳ Missables</span><strong>${sum.timeSensitiveDone} / ${sum.timeSensitiveTotal}</strong></div>
        <div class="sm-metric"><span>1st-Place Races</span><strong>${sum.racesWon} / ${sum.racesTotal} ${sum.racesAllFirstPlace ? '✓ 1st' : '⚠'}</strong></div>
        <div class="sm-metric"><span>Race Challenges Gold</span><strong>${sum.raceChallengesGold} / ${sum.raceChallengesTotal}</strong></div>
        <div class="sm-metric"><span>Drone Time Trials</span><strong>${sum.droneRoutesDone} / ${sum.droneRoutesTotal}</strong></div>
        <div class="sm-metric" title="${esc(mcTip)}"><span>Map Checkmarks</span><strong>${mcDone} / ${mcTotal} ${mcDone >= mcTotal ? '✓' : '⚠'}</strong></div>
        <div class="sm-metric" title="Registered gang operations synced across Enterprises, Discovery FlagState & Stats"><span>Gang Map Sync</span><strong>${gangsSync} / ${gangsReg} ${gangsReg === 0 || gangsSync >= gangsReg ? '✓' : '⚠'}</strong></div>
      </div>
      <div class="row sm-actions">
        <button class="btn primary" data-act="sm-preset" data-mode="all" ${allComplete && !pick ? 'disabled' : ''}>${allComplete ? 'All 99 Side Missions, Races, Map Checkmarks & 100% Complete' : 'Complete All 99 Side Missions, Races, Map Checkmarks & 100%'}</button>
        <button class="btn small" data-act="sm-preset" data-mode="missions99" ${sum.totalOptionalDone >= sum.totalOptionalTotal && sum.ambientObjectivesDone >= sum.ambientObjectivesTotal ? 'disabled' : ''}>Complete All 99 Side Missions</button>
        <button class="btn small" data-act="sm-preset" data-mode="races" ${sum.racesAllFirstPlace ? 'disabled' : ''}>1st-Place All Races & Time Trials</button>
        <button class="btn small" data-act="sm-preset" data-mode="mapcheckmarks" ${mapAllDone ? 'disabled' : ''}>Complete Map Checkmarks & Gang Sync</button>
        ${pick ? '<button class="btn small" data-act="sm-clear">Clear PS5 Pick</button>' : ''}
      </div>
      ${stagedDesc ? `<div class="callout">${esc(stagedDesc)} Save edits to apply.</div>` : ''}
      <details class="more-opts" data-keep="compSmList" ${S.keep.compSmList ? 'open' : ''}>
        <summary>Browse & filter all 99 optional side missions (${filtered.length} shown)</summary>
        <div class="sm-filters">
          <select data-sm-filter="giver" aria-label="Filter by Quest Giver">${opt(F.givers, f.giver, 'All Givers')}</select>
          <select data-sm-filter="chapter" aria-label="Filter by Chapter">${opt(F.chapters, f.chapter, 'All Chapters')}</select>
          <select data-sm-filter="protagonist" aria-label="Filter by Protagonist">${opt(F.protagonists, f.protagonist, 'All Protagonists')}</select>
          <select data-sm-filter="trophy" aria-label="Filter by Trophy">${opt(F.trophies, f.trophy, 'All Trophies')}</select>
          <label class="toggle small"><input type="checkbox" role="switch" data-sm-filter="timeSensitive" ${f.timeSensitive ? 'checked' : ''}><span class="track" aria-hidden="true"></span> ⏳ Missable only</label>
          <input type="search" data-sm-q value="${esc(f.q || '')}" placeholder="Search title, script key, or 0x hash…" aria-label="Search side missions">
          ${openFiltered ? `<button class="btn small" data-act="sm-pick-filtered">Select ${openFiltered} filtered</button>` : ''}
        </div>
        <div id="sm-list">${smListHtml(s)}</div>
      </details>
    </div>`;
  }

  function panelCompletion(s) {
    const C = S.comp[s.file];
    const missing = Object.keys(C.errors || {});
    schedulePreview(s.file);
    return `<div class="section-head"><h2>Completion</h2>${riskTag('tested')}
        <p>The game’s own 100% checklist for this save. Pick the lines to complete, or pick everything at once, and the figure it would reach shows before you save.</p></div>
      ${compSummary(s)}
      ${sideMissionsPanel(s)}
      ${missing.length ? `<div class="callout">Some parts can’t be read in this save yet, usually because it’s early in the story: ${missing.map(esc).join(', ')}. Everything else works.</div>` : ''}
      ${checklistSections(s)}
      <details class="more-opts" data-keep="compMore" ${S.keep.compMore ? 'open' : ''}><summary>Every option, part by part</summary>
        <p class="note">The same edits in finer steps, plus extras the checklist doesn’t count: map discoveries, gym memberships, convenience-store robberies, single challenge categories, and the experiments.</p>
        ${stuntGroups(s)}${compParts(s)}</details>
      <details class="more-opts" data-keep="compMissed" ${S.keep.compMissed ? 'open' : ''}><summary>Missed events</summary>${missedEvents(s)}</details>
      <details class="more-opts" data-keep="compFixes" ${(S.keep.compFixes ?? S.comp[s.file].storyFixes?.fixes?.some(f => f.canFix)) ? 'open' : ''}><summary>Story fixes</summary>${storyFixes(s)}</details>
      <details class="more-opts" data-keep="compCheats" ${S.keep.compCheats ? 'open' : ''}><summary>Cheats</summary>${cheatParts(s)}</details>
      <details class="more-opts" data-keep="compLeft" ${S.keep.compLeft ? 'open' : ''}><summary>What’s left to play in the game</summary>${leftToPlay(s) || '<p class="note">Not available for this save.</p>'}</details>`;
  }

  // ---- cheats: GTA VI's 62 story cheats (challenges.read_cheats; engine/cheatdata.py holds EizoVoid's 61 from
  // GTA-VI-61-CheatCodes-Unlocker, whose author tested the unlock on a PS5, plus Super Jump's recovered unlock ID). One
  // pick unlocks them all the way the game
  // unlocks one ({cheats: 'all'}); the option also sets the story marker, which lets them be used before the ending
  // (story_flag, offered only while the save's marker isn't set). What the save has already isn't a change. The names
  // are the game's own, never translated; each cheat's buttons are drawn as D-pad arrows.
  const DPAD = {UP: ['dpad-up', 'Up'], DOWN: ['dpad-down', 'Down'], LEFT: ['dpad-left', 'Left'], RIGHT: ['dpad-right', 'Right']};
  // the presses in order, each an arrow in a key cap with its word for screen readers. The arrows point where the pad
  // does, so they're never mirrored, also right to left (where the presses read from the right, like any list)
  const dpad = buttons => `<ol class="dpad">${(buttons || []).filter(b => DPAD[b]).map(b => `<li>${ic(DPAD[b][0])}<span class="vh">${DPAD[b][1]}</span></li>`).join('')}</ol>`;
  function cheatParts(s) {
    const C = S.comp[s.file].cheats, p = draftOf(s.file).completion.cheats;
    if (!C) return '<p class="note">This part of the save can’t be read yet.</p>';
    if (C.problem) return `<div class="callout">${esc(ERR['save_' + C.problem] || ERR.save_layout_changed)}</div>`;
    const n = C.cheats.length, all = p?.cheats === 'all', has = C.cheats.every(c => c.unlocked && c.trackerDone);
    const act = all && !has ? '<span class="note">Will be unlocked. Save edits to apply it.</span> <button class="btn small" data-act="cheats-undo">Undo</button>'
      : `<button class="btn" data-act="cheats-add" ${has ? 'disabled' : ''}>${has ? 'All unlocked' : `Unlock all ${n} cheats`}</button>`;
    const flag = C.storyFlag?.set ? '' : `<div class="cheat-opt"><label class="toggle small"><input type="checkbox" role="switch" id="cheat-flag" aria-describedby="cheat-flag-help" ${p?.story_flag ? 'checked' : ''}><span class="track" aria-hidden="true"></span> Let me use them before the story ends</label>
        <p class="help" id="cheat-flag-help">This also turns on a flag the game uses after the ending, so some menus meant for after the story may show early.</p></div>`;
    const card = c => `<li class="cheat"><div class="cheat-top"><span class="nm" data-no-i18n>${esc(c.name)}</span>${c.unlocked ? '<span class="done-mark">Unlocked</span>' : all ? '<span class="will">Will be unlocked</span>' : ''}</div>
      ${c.effect ? `<p class="fx">${esc(c.effect)}</p>` : ''}${dpad(c.buttons)}${c.condition ? `<p class="cond"><b>To unlock:</b> ${esc(c.condition)}</p>` : ''}</li>`;
    return `<div class="group cheats-part"><div class="section-head"><h3>Cheat unlocks</h3>${riskTag('tested')}
        <p>Unlocks the story cheats as if you had met each one’s condition in the game. EizoVoid tested the same edit on a PS5. ${nf.format(C.unlocked)} of ${nf.format(n)} are unlocked in this save.</p></div>
      <div class="cheat-acts"><div class="row">${act}</div>${flag}</div>
      <div class="callout">Using a cheat in the game turns off trophies and saving for the rest of that session. The game warns about this when you use one. Unlocking a cheat here doesn’t use it.</div>
      <p class="note cheat-how">To use a cheat, press up on the D-pad to take out the phone, then hold L1 and R1 and press its buttons.</p>
      <ul class="cheat-list">${C.cheats.map(card).join('')}</ul></div>`;
  }
  // the story option: on its own it changes only the marker ({cheats: []}); with Unlock all it goes along. Nothing else
  // on the page shows it, so the switch keeps its place and lights up without a new render
  function onCheatFlag(el) {
    const s = slotOf(S.slot);
    if (!s) return;
    const d = draftOf(s.file).completion, all = d.cheats?.cheats === 'all';
    if (el.checked) d.cheats = {cheats: all ? 'all' : [], story_flag: true};
    else if (all) d.cheats = {cheats: 'all'};
    else delete d.cheats;
    renderPending(); renderCounts();
  }
  // the cheats pick in the review list, a line for each part that changes the save (the older {trackers} pick as before)
  function cheatReview(p, C) {
    if (p?.trackers) return [{label: 'Cheat trackers', value: '', newValue: `${p.trackers === 'all' ? 'all' : p.trackers.length} completed`}];
    const [unlock, flag] = cheatPick(p, C), known = !!(C && !C.problem && C.cheats?.length), n = known ? C.cheats.length : 62;
    return [unlock && (p.cheats === 'all' ? {label: `Cheats: ${n} unlocked`, value: known ? C.unlocked : '', newValue: n} : {label: 'Cheats to unlock', value: '', newValue: p.cheats.length}),
      flag && {label: 'Cheats usable before the ending', value: false, newValue: true}].filter(Boolean);
  }

  function compParts(s) {
    const C = S.comp[s.file], d = draftOf(s.file).completion;
    const pending = (k, text) => `<span class="note">${esc(text)} Save edits to apply it.</span> <button class="btn small" data-act="comp-undo" data-feature="${k}">Undo</button>`;
    // compendium: animals and weapons (vehicles aren't offered: the game's vehicle pages don't match the save's list)
    const types = (C.compendium?.types || []).filter(t => t.group === 'animals' || t.group === 'weapons');
    const cg = new Set(d.compendium?.groups || []);
    const comp = !C.compendium ? '' : `<div class="group"><div class="section-head"><h3>Compendium</h3><p>Marks animals and weapons as discovered in the game’s compendium, with the counters and the 100% checklist rows that go with them. Vehicles aren’t offered: the game’s vehicle pages don’t match the list in the save.</p></div>
      <div class="fields">${types.map(t => `<div class="field"><div class="name">${t.group === 'animals' ? 'Animals' : 'Weapons'}<span class="help">${nf.format(t.discovered)} of ${nf.format(t.candidates)} discovered in this save.</span></div>
        <div class="inputs">${cg.has(t.group) ? pending('compendium:' + t.group, 'Will be marked discovered.') : `<button class="btn small" data-act="comp-add" data-feature="compendium" data-value="${t.group}" ${t.discovered >= t.candidates ? 'disabled' : ''}>${t.discovered >= t.candidates ? 'All discovered' : 'Mark all discovered'}</button>`}</div></div>`).join('')}</div></div>`;
    // map discoveries: shop and place categories
    const places = (C.discovery?.categories || []).filter(x => x.kind === 'place');
    const placeDone = places.filter(x => x.state === 'complete').length;
    const disc = !C.discovery ? '' : `<div class="group"><div class="section-head"><h3>Map discoveries</h3>${riskTag('tested')}<p>Shops and places on the map, by kind: ${nf.format(placeDone)} of ${nf.format(places.length)} kinds fully discovered. Completing a kind marks all its locations discovered, the way the game records a finished kind. Stunt and gang locations aren’t touched here.</p></div>
      <div class="fields"><div class="field"><div class="name">Every shop and place<span class="help">${places.some(x => x.state !== 'complete') ? `<span data-no-i18n>${places.filter(x => x.state !== 'complete').map(x => `${esc(x.label)} ${x.found}/${x.locations}`).join(', ')}</span>` : 'All done.'}</span></div>
        <div class="inputs">${d.discovery ? pending('discovery', 'Will be discovered.') : `<button class="btn small" data-act="comp-add" data-feature="discovery" data-value="all" ${placeDone >= places.length ? 'disabled' : ''}>${placeDone >= places.length ? 'All discovered' : 'Discover all'}</button>`}</div></div></div></div>`;
    // challenges by category
    const cats = C.challenges?.categories || [];
    const chosen = d.challenges ? (d.challenges.categories === 'all' ? new Set(cats.map(x => x.key)) : new Set(d.challenges.categories)) : new Set();
    const chal = !C.challenges ? '' : `<div class="group"><div class="section-head"><h3>Challenges</h3>${cats.some(x => x.done < x.of && !chosen.has(x.key)) ? '<button class="btn small" data-act="comp-add" data-feature="challenges" data-value="all">Complete every challenge</button>' : ''}
        <p>The 100% checklist needs 70 of the game’s 80 challenges. Completed in this save: ${nf.format(C.challenges?.done ?? 0)}. Completing one sets it done and moves its counters; rewards the game hands out itself, such as vehicles, may not unlock.</p></div>
      <div class="fields">${cats.map(x => `<div class="field"><div class="name">${esc(x.label)}<span class="help">${x.done} of ${x.of} completed.</span></div>
        <div class="inputs">${chosen.has(x.key) ? pending('challenges:' + x.key, 'Will be completed.') : `<button class="btn small" data-act="comp-add" data-feature="challenges" data-value="${x.key}" ${x.done >= x.of ? 'disabled' : ''}>${x.done >= x.of ? 'All done' : 'Complete'}</button>`}</div></div>`).join('')}</div></div>`;
    // gym memberships
    const gyms = C.gyms?.gyms || [];
    const owned = gyms.filter(g => g.owned).length;
    const gymBox = !C.gyms ? '' : `<div class="group"><div class="section-head"><h3>Gym memberships</h3>${riskTag('tested')}<p>The 100% checklist needs all 8. Owned in this save: ${owned}. A membership is added the way the game adds one; the gyms marked “not seen yet” have never been bought in a real save, so their item IDs come from the game’s text.</p></div>
      <div class="fields"><div class="field"><div class="name">All gym memberships<span class="help">${gyms.map(g => `<span data-no-i18n>${esc(g.label)}</span>${g.owned ? ' <span>(owned)</span>' : g.grade !== 'confirmed' ? ' <span>(not seen yet)</span>' : ''}`).join(', ')}.</span></div>
        <div class="inputs">${d.gyms ? pending('gyms', 'Will be added.') : `<button class="btn small" data-act="comp-add" data-feature="gyms" data-value="all" ${owned >= gyms.length ? 'disabled' : ''}>${owned >= gyms.length ? 'All owned' : 'Add all'}</button>`}</div></div></div></div>`;
    // meditation spots
    const m = C.activities?.meditation;
    const med = !m ? '' : `<div class="group"><div class="section-head"><h3>Meditation spots</h3><p>The 100% checklist needs 15; the save has ${m.total} spots and ${m.done} are done. Completing them records a meditation at each spot, for Lucia, with the counters and the checklist row in step. Focus training rewards aren’t given.</p></div>
      <div class="fields"><div class="field"><div class="name">Every meditation spot<span class="help">${m.done} of ${m.total} done.</span></div>
        <div class="inputs">${d.activities ? pending('activities', 'Will be completed.') : `<button class="btn small" data-act="comp-add" data-feature="activities" data-value="all" ${m.done >= m.total ? 'disabled' : ''}>${m.done >= m.total ? 'All done' : 'Complete all'}</button>`}</div></div></div></div>`;
    return comp + disc + chal + gymBox + med + robberyParts(s) + activityParts(s) + collectibleParts(s);
  }

  // collectibles: the proven kinds, the experimental ones (no save has one to copy), and the ones that can't be written yet
  const COLL = {
    cards: ['Collectible cards', c => `All ${c.entries} cards in their 18 sets (the checklist needs 15); ${c.found} found in this save.${c.turnedIn ? ` ${c.turnedIn === 1 ? '1 card turned in.' : `${nf.format(c.turnedIn)} cards turned in.`}` : ''} This fills the checklist line only. You don’t get the cards or the card sets, and the Don’t Touch My Deck trophy doesn’t count them: on a PS5 it stayed at 0 of 3, and the cards were still on the map. If you want that trophy, collect the cards in the game before using this, or keep your backup.`],
    magazines: ['Magazines, books and comics', c => `The ${c.entries} identified so far; ${c.found} found. They count toward MAGAZINES, BOOKS & COMICS (${c.line?.value ?? '?'} of ${c.line?.of ?? 30}).`],
    watches: ['Luxury watches', c => `All ${c.entries} watches, which count as discovered styles (${c.line?.value ?? '?'} of ${c.line?.of ?? 70}); ${c.found} found. The watches themselves aren’t added to the wardrobe.`],
    bookswaps: ['Book swaps (experimental)', c => `${c.entries} library book swaps that count toward magazines, books and comics. No save has one yet, so how the game records it is a best guess. Tested on a PS5: the game counts them.`],
    magazinestyles: ['Magazine styles (experimental)', c => `${c.entries} tattoos, make-up looks and hairstyles from magazines that count as discovered styles. No save has one yet, and the store unlock they give may be stored elsewhere. Tested on a PS5: the game counts them.`],
    flamingos: ['Cocaine flamingos (experimental)', c => `All ${c.entries} are identified, but no save has had one destroyed, so how the game records it is a best guess. Tested on a PS5: the game counts them.`]};
  function collectibleParts(s) {
    const C = S.comp[s.file], d = draftOf(s.file).completion;
    if (!C.collectibles) return '';
    const cats = (C.collectibles.categories || []).filter(c => COLL[c.key] && (c.state === 'proven' || c.state === 'experimental'));
    const chosen = new Set(d.collectibles?.categories || []);
    const rows = cats.map(c => `<div class="field"><div class="name">${esc(COLL[c.key][0])}<span class="help">${COLL[c.key][1](c)}</span></div>
      <div class="inputs">${chosen.has(c.key) ? `<span class="note">Will be marked found. Save edits to apply it.</span> <button class="btn small" data-act="coll-undo" data-value="${c.key}">Undo</button>`
        : `<button class="btn small" data-act="coll-add" data-value="${c.key}" ${c.found >= c.entries ? 'disabled' : ''}>${c.found >= c.entries ? 'All found' : 'Mark found'}</button>`}</div></div>`).join('');
    const refused = (C.collectibles.categories || []).filter(c => c.state === 'refused' && c.key !== 'kenton').map(c => esc((c.label || c.key).charAt(0) + (c.label || c.key).slice(1).toLowerCase().replace('waink', 'WAiNK')));
    return `<div class="group"><div class="section-head"><h3>Collectibles</h3><p>Marked found the way the game records a pickup. Marking one found may stop it appearing in the world, so keep your backup until the PS5 shows it counted.</p></div>
      <div class="fields">${rows}</div>${refused.length ? `<p class="note">Not possible yet, because the save doesn’t show which entries they are or how the game records them: <span data-no-i18n>${refused.join(', ')}</span>.</p>` : ''}</div>`;
  }

  // activities, hoops and the vehicle compendium
  function activityParts(s) {
    const C = S.comp[s.file], d = draftOf(s.file).completion;
    if (!C.activities2 || !C.hoops || !C.vehicles) return '';
    const label = t => t.charAt(0) + t.slice(1).toLowerCase().replace(/bret's/, 'Bret’s');
    const chosen = new Set(d.activities2?.lines || []);
    const lines = C.activities2.lines;
    const open = lines.filter(l => !l.done_line && l.counter < l.of && !chosen.has(l.key) && l.key !== 'bret');
    const help = l => l.key === 'shootingranges' ? 'Wins gold on every course, with the medal and unlock counters a completed save has. Scores aren’t written.'
      : l.confidence === 'verified' ? 'Marks each one played.'
      : l.key === 'races' ? 'Marks every race won, with the game’s own race results for Hit \'n\' Run VC and the one Mud Club race whose id is known. Tested on a PS5: the trophy Earn Cash, Not Kudos came.'
      : l.key === 'drones' ? 'Marks every route flown and every venue found, the way the game records a flown route. Best times aren’t written. Tested on a PS5: the trophy Top Fun came.'
      : l.key === 'bret' ? 'Sets the count only: deck progress isn’t in the save.' : 'Sets the checklist count; the individual results aren’t written, since no save has one played to copy.';
    const vc = C.activities2.vc;
    const vcField = vc ? `<div class="field"><div class="name"><span data-no-i18n>${esc(vc.label)}</span>
        <span class="help">${nf.format(vc.counter)} of ${nf.format(vc.of)} races won.</span>
        <span class="help" data-no-i18n>Reward: ${esc(vc.reward)}</span>${!vc.available ? '<span class="help">This part of the save can’t be read yet.</span>' : ''}</div>
        <div class="inputs">${!vc.done_line && chosen.has('vc') ? '<span class="note">Will be completed. Save edits to apply it.</span> <button class="btn small" data-act="act-line-undo" data-value="vc">Undo</button>'
          : `<button class="btn small" data-act="act-line" data-value="vc" ${!vc.available || vc.done_line ? 'disabled' : ''}>${vc.done_line ? 'Done' : 'Apply'}</button>`}</div></div>` : '';
    const acts = `<div class="group"><div class="section-head"><h3>Activities</h3>${open.length > 1 ? '<button class="btn small" data-act="act-line" data-value="all">Complete all</button>' : ''}<p>Races, ranges, video games, pool, mini golf, drone trials and Bret’s target decks. Prize money and trophies for them aren’t given.</p></div>
      <div class="fields">${lines.map(l => `<div class="field${l.key === 'shootingranges' ? ' srfield' : ''}"><div class="name">${esc(label(l.label))}<span class="help">${nf.format(l.counter)} of ${nf.format(l.of)}. ${help(l)}${oldSilver(l) ? ' Save Garage 1.36 wrote these medals as gold; the game reads them as silver.' : ''}</span></div>
        <div class="inputs">${chosen.has(l.key) ? `<span class="note">${l.key === 'shootingranges' && d.activities2.courses ? (d.activities2.courses.length === 1 ? '1 course will get gold.' : `${nf.format(d.activities2.courses.length)} courses will get gold.`) : 'Will be completed.'} Save edits to apply it.</span> <button class="btn small" data-act="act-line-undo" data-value="${l.key}">Undo</button>`
          : canRaise(l) ? `<button class="btn small" data-act="act-line" data-value="${l.key}">Raise to gold</button>`
          : l.counter >= l.of && C.again?.[l.key] ? `<span class="done-mark">Done, can be updated</span> <button class="btn small" data-act="act-line" data-value="${l.key}">Apply again</button>`
          : `<button class="btn small" data-act="act-line" data-value="${l.key}" ${l.counter >= l.of ? 'disabled' : ''}>${l.counter >= l.of ? 'Done' : 'Complete'}</button>`}</div>
        ${l.key === 'shootingranges' && (l.items || []).length ? rangeCourses(s, l) : ''}</div>${l.key === 'races' ? vcField : ''}`).join('')}</div></div>`;
    const h = C.hoops, ht = h.countyTotals || {};
    const hoopBox = `<div class="group"><div class="section-head"><h3>Basketball hoops</h3><p>The 100% checklist needs 90 of the game’s 100 hoops. Found ${h.found}, scored ${h.scored}. Every hoop is marked found and scored, with each county’s count (${Object.entries(ht).map(([k, v]) => `${esc(k)} ${v}`).join(', ')}, from the game’s own hoop numbers on public maps). A county whose hoops are all scored also gets its map category completed, as the game records it, so its hoop markers should go from the map. The basketball page’s shots are raised to the hoops scored where they are lower, and with every hoop scored its Eris challenge is ticked. Kelly, Leonard and Lummox only once one of their hoops was shot in the game. Tested on a PS5: the basketball page showed 100 of 100 hoops, the shots and the Eris challenge ticked. The hoop markers on the map aren’t checked yet.</p></div>
      <div class="fields"><div class="field"><div class="name">Every hoop<span class="help">${h.scored} of ${h.total} scored.</span>${h.scored >= h.total && h.mapToComplete ? `<span class="help">Counties whose map is still to complete: ${h.mapToComplete}.</span>` : ''}</div>
        <div class="inputs">${d.hoops ? `<span class="note">Will be scored. Save edits to apply it.</span> <button class="btn small" data-act="comp-undo" data-feature="hoops">Undo</button>` : `<button class="btn small" data-act="comp-add" data-feature="hoops" data-value="all" ${h.scored >= h.total && !h.mapToComplete ? 'disabled' : ''}>${h.scored < h.total ? 'Score all' : h.mapToComplete ? 'Complete the map' : 'All scored'}</button>`}</div></div></div></div>`;
    const v = C.vehicles;
    const veh = `<div class="group"><div class="section-head"><h3>Vehicle compendium</h3><p>BASE MODEL VEHICLES on the 100% checklist: ${v.checklist.value} of ${v.checklist.of}. Adds the vehicles still needed to the compendium, cars, bikes, boats and aircraft, each counted on its own page. “Discover all” also adds the emergency, military, truck, industrial and off-road vehicles, each counted on its own page as an all-cars-discovered save counts them. Transport vehicles, Ultimate Edition vehicles and the unique standout presets aren’t added.</p></div>
      <div class="fields"><div class="field vfield"><div class="name">Discover ${v.min ? v.min.adds : v.needed} more vehicles<span class="help">Reaches ${v.min ? v.min.reaches : v.checklist.value + v.needed} of ${v.checklist.of}, from ${v.candidates} candidates.</span></div>
        <div class="inputs">${d.vehicles ? `<span class="note">Will be discovered. Save edits to apply it.</span> <button class="btn small" data-act="comp-undo" data-feature="vehicles">Undo</button>` : `<button class="btn small" data-act="comp-add" data-feature="vehicles" data-value="min" ${!v.needed || !(v.min ? v.min.adds : v.candidates) ? 'disabled' : ''}>${!v.needed ? 'Done' : !(v.min ? v.min.adds : v.candidates) ? 'No candidates left' : 'Discover'}</button> <button class="btn small" data-act="comp-add" data-feature="vehicles" data-value="all" ${!(v.all && v.all.adds) ? 'disabled' : ''}>${v.all && v.all.adds ? 'Discover all' : 'All discovered'}</button>`}</div>
        ${v.needed ? vehicleStrip(v) : ''}</div></div></div>`;
    return acts + hoopBox + veh;
  }

  // the 42 shooting-range courses one by one (GitHub issue #37), by venue and range, each with the medal it has: a tick gets
  // it gold, so a player can leave some to finish in the game. Range and venue names are the game's
  const SR_TIER = {beginner: 'Beginner', intermediate: 'Intermediate', advanced: 'Advanced', master: 'Master'};
  const SR_MEDAL = {none: 'None', passed: 'Passed', bronze: 'Bronze', silver: 'Silver', gold: 'Gold'};
  function rangeCourses(s, l) {
    const picked = srPicked(s.file), below = l.items.filter(x => (x.medal || 0) < 4);
    const n = below.filter(x => picked.has(x.id)).length;
    const venues = (l.venues || []).map(v => [v.id, v.label]);
    const course = x => { const gold = (x.medal || 0) >= 4, on = gold || picked.has(x.id), id = 'sr-' + x.id.replace('/', '-');
      return `<li class="${gold ? 'gold' : on ? 'on' : ''}"><label for="${id}"><input type="checkbox" id="${id}" data-sr="${esc(x.id)}" ${on ? 'checked' : ''} ${gold ? 'disabled' : ''}>
        <span class="tier">${SR_TIER[x.tier] || esc(x.tier)}</span><span class="medal medal--${esc(x.medalName || 'none')}">${SR_MEDAL[x.medalName] || SR_MEDAL.none}</span></label></li>`; };
    const ranges = v => [...new Set(l.items.filter(x => x.venue === v).map(x => x.range))].map(r => {
      const xs = l.items.filter(x => x.range === r);
      return `<div class="sr-range" role="group" aria-labelledby="sr-${esc(r)}"><h5 id="sr-${esc(r)}" data-no-i18n>${esc(xs[0].rangeLabel || r)}</h5><ul>${xs.map(course).join('')}</ul></div>`;
    }).join('');
    return `<details class="sr" data-keep="srCourses" ${S.keep.srCourses ? 'open' : ''}><summary>Pick courses${n ? ` <span class="wd-tag ga-tag--picked">${esc(`${nf.format(n)} picked`)}</span>` : ''}</summary>
      <p class="note">Each course you tick gets gold, its unlock and one completion. The others keep what you played, and the medal counters are counted again from every course.</p>
      <div class="row"><button class="btn small" data-act="sr-all" ${below.length && n < below.length ? '' : 'disabled'}>Pick all</button><button class="btn small quiet" data-act="sr-none" ${n ? '' : 'disabled'}>Clear</button></div>
      ${venues.map(([v, name]) => `<h4 data-no-i18n>${esc(name)}</h4><div class="sr-grid">${ranges(v)}</div>`).join('')}</details>`;
  }

  // the vehicles the compendium could still take, as pictures (those there is a picture of); the names are the game's
  function vehicleStrip(v) {
    const seen = new Set(), list = [];
    for (const p of v.pages || []) for (const c of p.candidates || []) {
      const x = ART.vehicles[c.model];
      if (x && !seen.has(c.model)) { seen.add(c.model); list.push(x); }
    }
    return list.length ? `<div class="vlist" role="region" tabindex="0" aria-label="Vehicle compendium"><ul class="vehicles">${list.map(x => `<li><button type="button" class="pic-btn" data-act="art-preview" data-kind="vehicle" data-src="art/vehicles/${esc(x[1])}" data-title="${esc(x[0])}" aria-label="${esc(T(`Preview ${x[0]}`))}"><img src="art/vehicles/${esc(x[1])}" width="${x[2]}" height="${x[3]}" alt="" loading="lazy" decoding="async"></button><span data-no-i18n>${esc(x[0])}</span></li>`).join('')}</ul></div>` : '';
  }

  // robberies and fencing: lines of the checklist, each marked as the game records it
  function robberyParts(s) {
    const C = S.comp[s.file], d = draftOf(s.file).completion;
    if (!C.robberies || !C.fencing) return '';
    const fmtv = l => l.of >= 1000 ? `$${nf.format(l.value)} of $${nf.format(l.of)}` : `${nf.format(l.value)} of ${nf.format(l.of)}`;
    const part = (feat, title, intro, lines) => {
      const chosen = new Set(d[feat]?.lines || []);
      const open = lines.filter(l => !l.done && !chosen.has(l.key));
      return `<div class="group"><div class="section-head"><h3>${title}</h3>${open.length > 1 ? `<button class="btn small" data-act="comp-line" data-feature="${feat}" data-value="all">Complete all</button>` : ''}<p>${intro}</p></div>
        <div class="fields">${lines.map(l => `<div class="field"><div class="name">${esc(l.label.charAt(0) + l.label.slice(1).toLowerCase())}<span class="help">${fmtv(l)}${l.missing ? `, $${nf.format(l.missing)} to go` : ''}.</span></div>
          <div class="inputs">${chosen.has(l.key) ? `<span class="note">Will be completed. Save edits to apply it.</span> <button class="btn small" data-act="comp-line-undo" data-feature="${feat}" data-value="${l.key}">Undo</button>`
            : l.done && C.again?.[feat === 'fencing' && l.key === 'vehicles' ? 'vehiclesfenced' : l.key] ? `<span class="done-mark">Done, can be updated</span> <button class="btn small" data-act="comp-line" data-feature="${feat}" data-value="${l.key}">Apply again</button>`
            : `<button class="btn small" data-act="comp-line" data-feature="${feat}" data-value="${l.key}" ${l.done ? 'disabled' : ''}>${l.done ? 'Done' : 'Complete'}</button>`}</div></div>`).join('')}</div></div>`;
    };
    return part('robberies', 'Robberies', `Marks robbery locations fully hit the way the game records it, with the per-type counters and the checklist rows. No cash, goods or robbery counts are added. ${nf.format(C.robberies.vaultBanks?.length ?? 5)} of the ${nf.format(C.robberies.lines.find(l => l.key === 'vaults')?.of ?? 8)} banks with a vault are known, one a small bank (Fleeca - Tequesta). Those and the other large banks get their vault marked, ${nf.format(C.robberies.likelyVaults?.length ?? 13)} in all. Kiosks, delis and gun shops are shown but not marked.`, C.robberies.lines)
      + part('fencing', 'Fencing', 'Records one sale per unfinished line, worth exactly what’s missing, to the fence the game uses most for it, as Lucia. The earnings totals that a real sale raises go up with it.', C.fencing.lines);
  }

  // optional tasks and gang operations can't be completed by editing the save: show what's left to play
  function leftToPlay(s) {
    const C = S.comp[s.file], t = C.tasks, g = C.gangs;
    if (!t || !g) return '';
    const np = (t.sideMissions || []).some(x => x.title) ? t.sideMissions.filter(x => x.state !== 'done') : (t.notPassed || []), titled = np.filter(x => x.title), untitled = np.length - titled.length;
    const taskList = titled.length ? `<span data-no-i18n>${titled.map(x => esc(x.title)).join(', ')}</span>` + (untitled ? `<span>, and ${untitled} more without a title in the game’s text</span>` : '') : '';
    const tasks = `<div class="group"><div class="section-head"><h3>Optional tasks</h3><p>${t.checklist.value} of ${t.checklist.of} done. These can’t be completed by editing the save: the game records a task only once it’s played, and recording one that wasn’t played would leave it still on offer in the world, without its rewards. ${t.left > 0 ? `Any ${t.left} more will do: there are a few hundred optional tasks, and 102 give the full 100%, because each one is worth 0.99%.` : 'This line is complete.'}</p></div>
      ${taskList ? `<p class="note">Side missions not passed in this save, a good place to look: ${taskList}.</p>` : ''}</div>`;
    const left = (g.locations || []).filter(x => !x.cleared && x.counted !== false);
    const byGang = Object.fromEntries((g.gangs || []).map(x => [x.key, x.name]));
    const gangs = `<div class="group"><div class="section-head"><h3>Gang operations</h3><p>${g.checklist.value} of ${g.checklist.of} cleared. These can’t be completed by editing the save either: a clear is written in three places, many operations have no record yet, and each one hands out its own weapons, vehicles and safes. Left to clear:</p></div>
      <table class="raw"><thead><tr><th>Operation</th><th>Gang</th><th>State</th></tr></thead><tbody>${left.map(x => `
        <tr><td class="key" data-no-i18n>${esc(x.label || x.owner || x.id)}${x.hint ? `<small>${esc(x.hint)}</small>` : ''}</td><td data-no-i18n>${esc(byGang[x.gang] || x.gang || '')}</td><td>${esc(x.state || '')}</td></tr>`).join('')}</tbody></table></div>`;
    return tasks + gangs;
  }

  // ---- world: time of day, health, armour
  const two = n => String(n).padStart(2, '0');
  const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
  // the month in the page's language (the game's date is kept as it is)
  const monthName = m => { try { return new Intl.DateTimeFormat(document.documentElement.lang || 'en', {month: 'long', timeZone: 'UTC'}).format(new Date(Date.UTC(2000, m - 1, 1))); } catch { return MONTHS[m - 1] || ''; } };
  function panelWorld(s) {
    const w = S.world[s.file], d = draftOf(s.file).world, c = w.clock;
    const t = d.time || {hour: c.hour, minute: c.minute};
    const hp = d.health ?? w.health;
    return `<div class="section-head"><h2>World</h2>${riskTag('caution')}
        <p>The time of day, health and armour the save was made with.</p></div>
      <div class="fields">
        <div class="field"><div class="name">Time of day ${riskTag('tested')}<span class="help">Now ${two(c.hour)}:${two(c.minute)} on ${c.day} ${monthName(c.month)} ${c.year} in the game. The date stays the same.</span></div>
          <div class="inputs"><div class="cell narrow ${d.time ? 'changed' : ''}"><label for="w-hour">Hour</label><span class="with-unit"><input id="w-hour" type="number" min="0" max="23" step="1" value="${t.hour}" data-world="hour"></span></div>
            <div class="cell narrow ${d.time ? 'changed' : ''}"><label for="w-min">Minute</label><span class="with-unit"><input id="w-min" type="number" min="0" max="59" step="1" value="${two(t.minute)}" data-world="minute"></span></div></div></div>
        <div class="field"><div class="name">Health ${riskTag('tested')}<span class="help">Now ${nf2.format(w.health)}. Up to ${nf.format(w.healthMax)}; above 100 is overpowered health.</span></div>
          <div class="inputs"><div class="cell ${d.health != null ? 'changed' : ''}"><label for="w-hp">Health</label><span class="with-unit"><input id="w-hp" type="number" min="1" max="${w.healthMax}" step="any" value="${hp}" data-world="health">
            <button class="btn small" data-act="world-fill" data-what="health">Max</button></span></div></div></div>
        <div class="field"><div class="name">Armour ${riskTag('tested')}<span class="help">Now ${nf2.format(w.armour)} of ${nf2.format(w.armourMax)}, for both characters’ armour together. The game shows a character’s armour only while that character wears the vest.</span></div>
          <div class="inputs">${d.armour === 'full' ? '<span class="note">Will be filled. Save edits to apply it.</span> <button class="btn small" data-act="world-undo" data-what="armour">Undo</button>'
            : `<button class="btn small" data-act="world-fill" data-what="armour" ${w.armour >= w.armourMax ? 'disabled' : ''}>${w.armour >= w.armourMax ? 'Already full' : 'Fill armour'}</button>`}</div></div>
      </div>
      ${mapGroup(s)}${characterGroups(s)}`;
  }

  // a World field with its own risk label; help is plain text
  const worldField = (name, risk, help, ctl) => `<div class="field"><div class="name">${name} ${riskTag(risk)}<span class="help">${esc(help)}</span></div>
    <div class="inputs">${ctl}</div></div>`;
  // a number cell of the World tab: what = skills | profile | relationship, who = lucia | jason (none for the relationship)
  function worldCell(o) {
    const {what, who, label, min, max, step, value, init, was, changed, extra = '', bar} = o, id = `w-${what}-${who || 'both'}`;
    return `<div class="cell narrow ${changed ? 'changed' : ''}"><label for="${id}">${esc(label)}</label><span class="with-unit"><input id="${id}" type="number" min="${min}" max="${max}" step="${step}"
      value="${esc(value)}" data-world="${what}" ${who ? `data-who="${who}"` : ''} data-init="${esc(init)}" data-was="${esc(was)}">${extra}</span>
      ${bar != null ? `<span class="capbar" aria-hidden="true"><span style="--p: ${bar}%"></span></span>` : ''}<span class="was">${changed ? 'was ' + esc(was) : ''}</span></div>`;
  }

  // the map's fog of war: every region Save Garage knows, with each named region marked visited (fog.py); or all but
  // one named region the player hasn't visited and the map hasn't uncovered, left for the game to uncover (the trophy's
  // own moment)
  function mapGroup(s) {
    const F = S.world[s.file].fog, d = draftOf(s.file).world;
    let help = 'This part of the save can’t be read yet.', ctl = '', leave = '';
    if (F?.problem) help = ERR['save_' + F.problem] || ERR.save_layout_changed;
    else if (F) {
      const todo = F.missing || F.visitedMissing;
      help = (F.known >= F.mapTotal ? `Clears the fog of war from the whole map, all ${nf.format(F.mapTotal)} regions. This save has ${nf.format(F.regions)} uncovered, and ${nf.format(F.missing)} are still covered.`
        : `Clears the fog of war from the regions Save Garage knows so far, about ${nf.format(F.known)} of the map’s ${nf.format(F.mapTotal)}; the others stay covered until you explore them. This save has ${nf.format(F.regions)} uncovered, and ${nf.format(F.missing)} of the known ones are still covered.`)
        + ' Every named region is marked as visited too, as the game does when it has revealed the whole map itself.';
      ctl = d.fog === 'known' ? '<span class="note">Will be revealed. Save edits to apply it.</span> <button class="btn small" data-act="world-undo" data-what="fog">Undo</button>'
        : `<button class="btn small" data-act="world-fill" data-what="fog" ${todo ? '' : 'disabled'}>${todo ? 'Reveal the map' : F.known >= F.mapTotal ? 'Whole map revealed' : 'All known regions revealed'}</button>`;
      // only a region not visited and not on the map yet: one the map has uncovered can't be covered again (fog.py;
      // a PS5 test on a save with it uncovered showed no fog at all)
      const named = F.namedRegions || [], open = named.filter(r => r.visited === false && !r.revealed);
      const lhelp = 'For the trophy The Goodtime State. Reveals the map and marks every named region visited except the one you pick. Go there in the game, and the game uncovers the last region itself. Tested on a PS5 by .88888: entering the region left popped The Goodtime State. It only works on a save where that region isn’t revealed yet: a region already on the map can’t be covered again. The region you pick keeps its fog: only the map’s smaller areas known to lie outside it are uncovered, so a little fog can stay nearby too. Saint Attaway, Frampton and Zephyr Islands always turned up together, so leaving one keeps all three covered. Keeping the fog is new and not tested on a PS5 yet.';
      const left = d.fog?.leave && named.find(r => r.key === d.fog.leave);
      const lctl = left ? `<span class="note">Will be revealed except one region. Save edits to apply it.</span> <span class="note">Left for the game:</span> <b data-no-i18n>${esc(left.name)}</b> ${left.keptCovered ? `<span class="note">${nf.format(left.keptCovered)} of the map’s smaller areas stay covered.</span> ` : ''}<button class="btn small" data-act="world-undo" data-what="fog">Undo</button>`
        : open.length ? `<label class="vh" for="w-fog-leave">Region to leave</label><select id="w-fog-leave">${open.map(r => `<option value="${esc(r.key)}" ${r.key === F.leaveDefault ? 'selected' : ''}>${esc(r.name)}</option>`).join('')}</select>`
          + ` <button class="btn small" data-act="world-fill" data-what="fogLeave">Reveal all but this region</button>`
        : `<button class="btn small" disabled>Reveal all but this region</button> <span class="note">${named.some(r => r.visited === false)
          ? 'Every named region is already revealed on this save’s map, so there is none to leave. This only works on a save where a region isn’t revealed yet.'
          : 'Every named region is visited already in this save, so there is none to leave.'}</span>`;
      leave = worldField('Reveal the map, but leave one region', 'fogLeave', lhelp, lctl);
    }
    return `<div class="group"><div class="section-head"><h3>Map</h3></div><div class="fields">${worldField('Reveal the map', 'tested', help, ctl)}${leave}</div></div>`;
  }

  // ---- Teleport (teleport.py, experimental; its own tab since 1.50.0): where the player loads in. A 3D map of the
  // ground (ui/teleport-map.js with three.js, or a flat relief where WebGL isn't available) drawn from map data
  // derived from the game's files (ui/map/, tools/gen_teleportmap.py). A marker placed on it takes its height from the
  // 8 m ground grid, worked out here exactly as the engine does when it writes (teleport.ground()). The named spots
  // are a searchable list and pins; a custom x/y/z is the other way in. The choice travels with the World edits
  // (draft.world.teleport: {marker: {x, y, level}}, {spot} or {custom}). S.tpx[file]: {mode, m (the marker's x, y),
  // level ('street', 'lowest' or 'upper'), res, problem, q, raw}; S.tpData: the module and the map data (loaded once), S.tpMap: the map (made once,
  // moved into each new drawing of the tab)
  const xyz = p => `${nf2.format(p.x)}, ${nf2.format(p.y)}, ${nf2.format(p.z)}`;
  const tpName = x => { const b = x.kind === 'save' ? T('Save spot') + (x.what ? ': ' + x.what : '') : T(x.what); return x.n ? `${b} ${x.n}` : b; };
  const tpFull = x => `${x.area}, ${tpName(x)}`;
  const TP_CONF = {ground: 'At street level', shore: 'At the water’s edge', lower: 'Lowest level', upper: 'Upper floor or roof', deck: 'Probably a road deck', named: 'A named spot', custom: 'Your own height'};
  const TP_RISK = {ground: 'tested', shore: 'caution', lower: 'caution', upper: 'caution', deck: 'danger', named: 'caution', custom: 'danger'};
  const TP_LEVELS = [['street', 'Street level'], ['lowest', 'Lowest level'], ['upper', 'Upper floor or roof']];
  const tpLevel = st => TP_LEVELS.some(([k]) => k === st.level) ? st.level : 'street';
  const r1 = v => Math.round(v * 10) / 10;
  const tpx = file => ((S.tpx ||= {})[file] ||= {});
  const tpTeleport = s => S.world[s.file]?.teleport;
  const tpGround = () => S.tpData?.d?.ground;
  function panelTeleport(s) {
    const P = tpTeleport(s);
    const head = `<div class="section-head"><h2>Teleport</h2>${riskTag('tpOnce')}
      <p>Place a marker on the map of Leonida, and the save loads in there. Experimental: it doesn’t fully work yet.</p></div>`;
    if (!P || P.problem) return `${head}<div class="callout">${esc(P ? ERR['save_' + P.problem] || ERR.save_layout_changed : 'This part of the save can’t be read yet.')}</div>`;
    const st = tpx(s.file), t = draftOf(s.file).world.teleport;
    tpFromDraft(s, st, t);
    const who = P.character === 'jason' ? 'Jason' : 'Lucia';
    const B = P.bounds;
    const c = t?.custom ? {x: t.custom.x, y: t.custom.y, z: t.custom.z} : (st.raw || {});
    const cell = (a, label) => `<div class="cell narrow"><label for="tp-${a}">${label}</label><span class="with-unit"><input id="tp-${a}" type="number" step="any" min="${B[a][0]}" max="${B[a][1]}" value="${esc(c[a] ?? '')}" data-tp="${a}"></span></div>`;
    const custom = `<details class="plat-more tp-custom" data-keep="tpCustom" ${S.keep.tpCustom || t?.custom ? 'open' : ''}><summary><span class="pm-text"><span>Custom x, y and z</span>${riskTag('experimental')}</span></summary>
      <div class="plat-more-body"><p class="note">For advanced users, and an alternative to the map. x and y must be on walkable ground (x ${nf.format(B.x[0])} to ${nf.format(B.x[1])}, y ${nf.format(B.y[0])} to ${nf.format(B.y[1])}). The height is your own: ${nf.format(P.lift)} m is added to it, so a ground height puts the player on the ground rather than in it, and a height more than ${nf.format(P.belowM)} m under the lowest walkable ground there is refused.</p>
      <div class="fields"><div class="field"><div class="name">Custom position<span class="help" data-tp-help>${t?.custom ? 'Will load in here. Save edits to apply it.' : 'Fill in all three to use it.'}</span></div>
        <div class="inputs">${cell('x', 'X (east)')}${cell('y', 'Y (north)')}${cell('z', 'Z (height)')}
          <div class="world-acts"><button class="btn small" data-act="tp-fill">${st.m && st.res && !st.problem ? 'Start from the marker' : 'Start from the current position'}</button></div></div></div></div></div></details>`;
    const D = S.tpData;
    const wait = D?.failed ? `<div class="tpm-wait callout danger">The map couldn’t be loaded. The named spots and the custom position below still work.</div>`
      : `<div class="tpm-wait">${ic('spinner')}<span>Loading the map…</span></div>`;
    const key = (cls, text) => `<li><span class="tpm-key ${cls}" aria-hidden="true"></span>${text}</li>`;
    return `${head}
      <div class="callout">Experimental, and it doesn’t fully work yet. Street markers loaded on a PS5 in the owner’s test, but a rooftop or upper-floor marker can load the player under a bridge or an overpass instead. ${who === 'Jason' ? 'Only Jason, the character this save was made as, moves.' : 'Only Lucia, the character this save was made as, moves.'} The save keeps a position for that character alone. Inside a building, or somewhere only open during a mission, the game may not let them in. A save made during a mission may put them back where the mission needs them. The car they parked stays where it was. Keep a backup.</div>
      <div class="tp-grid">
        <div class="tpm">
          <div class="tpm-bar" role="group" aria-label="Map">
            <button class="btn small" data-act="tpm-zoom" data-z="in" aria-label="Zoom in">${ic('plus')}</button><button class="btn small" data-act="tpm-zoom" data-z="out" aria-label="Zoom out">${ic('minus')}</button>
            <button class="btn small" data-act="tpm-zoom" data-z="top">Top-down</button><button class="btn small" data-act="tpm-zoom" data-z="now">Where it loads in now</button><button class="btn small" data-act="tpm-zoom" data-z="fit">Whole map</button>
            <fieldset class="tp-level"><legend class="vh">Height</legend>${TP_LEVELS.map(([k, label]) => `<label><input type="radio" name="tp-level" value="${k}" data-tp-level ${tpLevel(st) === k ? 'checked' : ''}><span>${label}</span></label>`).join('')}</fieldset>
          </div>
          <div class="tpm-box" data-tpm-host>${S.tpMap ? '' : wait}</div>
          <p class="note" id="tpm-help">${S.tpMap?.mode === '2d' ? 'This browser can’t show the 3D map, so this is a flat relief map. ' : ''}Click or tap the map to place the marker. Drag to move the map, ${S.tpMap?.mode === '2d' ? '' : 'drag with the right mouse button or two fingers to turn it, '}and use the mouse wheel or pinch to zoom. With the keyboard: the arrow keys move the marker (with Shift, further), plus and minus zoom, T looks straight down and 0 shows the whole map.</p>
          <p class="vh" id="tpm-live" role="status" aria-live="polite"></p>
          <ul class="tpm-legend">${key('k-pin', 'The marker')}${key('k-now', 'Where the save loads in now')}${key('k-spot', 'Named spots')}${key('k-motorway', 'Motorways')}${key('k-road', 'Main roads')}${key('k-coast', 'Coastline')}</ul>
        </div>
        <div class="tp-side">
          <div class="tp-read" id="tp-read">${tpReadout(s, P, st, t)}</div>
          <div class="tp-spots"><h3 id="tp-spots-h">Named spots</h3>
            <p class="note">Where the game loaded a player in, and places it recorded a crime at. Picking one moves the marker there.</p>
            <label class="vh" for="tp-q">Search the named spots</label><input type="search" id="tp-q" placeholder="Search the named spots" value="${esc(st.q || '')}" data-tp-q autocomplete="off">
            <ul class="tp-list" id="tp-list" aria-labelledby="tp-spots-h">${tpList(P, st, t)}</ul></div>
        </div>
      </div>
      <div class="tp-about"><h3>Where the heights come from</h3>
        <p class="note">The map and the heights come from the game’s own files: its height map, coastline and roads, and the navigation mesh that says where people can walk. A marker stands on the walkable surface at street level in its ${nf.format(P.cell)} m square, plus ${nf.format(P.lift)} m, so the player drops a little rather than loading into the ground. Where a square has several levels, street level is the one nearest the ground around it; Lowest level picks a canal path, an underpass or a basement below it, and Upper floor or roof the highest surface. At the 26 places where the game itself loaded a player in, 19 were within 1 m, and only the 6 on upper floors were below it. Water, and places where no one can walk, are refused. The area names are rough.</p></div>
      ${custom}`;
  }
  // the draft's choice when the tab is drawn again (another tab, a reload): the marker goes back where it was
  function tpFromDraft(s, st, t) {
    const P = tpTeleport(s);
    if (!t) { if (!(st.mode === 'marker' && st.problem)) { st.m = null; st.res = null; st.problem = null; st.mode = null; } return; }   // a refused marker stays, to say why
    if (t.marker && !(st.mode === 'marker' && st.m && st.m.x === t.marker.x && st.m.y === t.marker.y && tpLevel(st) === (t.marker.level || 'street'))) {
      st.mode = 'marker'; st.m = {x: t.marker.x, y: t.marker.y}; st.level = t.marker.level || 'street'; st.problem = null;
      st.res = tpGround() ? tpWork(st) : null;
    }
    if (st.mode === 'marker' && st.m && !st.res && !st.problem && tpGround()) st.res = tpWork(st);   // the grid came after the draft
    if (t.spot && !(st.mode === 'spot' && st.res?.spot?.id === t.spot)) { const x = P.spots.find(q => q.id === t.spot); if (x) tpSpotState(st, x, P); }
    if (t.custom && st.mode !== 'custom') { st.mode = 'custom'; st.m = {x: t.custom.x, y: t.custom.y}; st.res = {confidence: 'custom', x: t.custom.x, y: t.custom.y, z: t.custom.z + P.lift}; st.problem = null; }
  }
  function tpSpotState(st, x, P) {
    st.mode = 'spot'; st.m = {x: x.x, y: x.y}; st.problem = null;
    st.res = {confidence: 'named', x: x.x, y: x.y, z: x.z, spot: x};
  }
  // the marker's height from the grid (teleport-map.js groundAt, the engine's teleport.ground()); null with st.problem set
  function tpWork(st) {
    const r = S.tpData.m.groundAt(tpGround(), st.m.x, st.m.y, tpLevel(st));
    if (r.problem) { st.problem = r.problem; return null; }
    st.problem = null;
    return r;
  }
  // what the marker does: where the player goes, the height and where it comes from, how sure that is, and the choice
  function tpReadout(s, P, st, t) {
    const row = (dt, dd, raw) => `<dt>${dt}</dt><dd ${raw ? '' : 'data-no-i18n'}>${dd}</dd>`;
    const now = `<dl class="tp-dl tp-now">${row('Loads in now', esc(xyz(P.position)))}${P.area ? row('Area, roughly', esc(P.area)) : ''}${row('Saved as', P.character === 'jason' ? 'Jason' : 'Lucia', true)}</dl>`;
    if (!st.m) return `<h3>The marker</h3><p class="note">No marker yet. Click or tap the map, or pick a named spot.</p>${now}`;
    const area = S.tpData?.m && st.problem !== 'out_of_range' ? row('Area, roughly', esc(S.tpData.m.areaOf(st.m.x, st.m.y))) : '';
    const at = row('Marker at', esc(`x ${nf2.format(st.m.x)}, y ${nf2.format(st.m.y)}`));
    if (st.mode === 'marker' && !st.res && !st.problem) return `<h3>The marker</h3><dl class="tp-dl">${at}</dl><p class="note">Loading the map…</p>${now}`;
    if (st.problem) return `<h3>The marker</h3><p class="tp-conf">${riskTagText('danger', 'No walkable ground here')}</p><dl class="tp-dl">${at}${area}</dl><div class="callout danger">${esc(tpProblem(st.problem, P, st))}</div>${now}`;
    const r = st.res, c = r.confidence, lines = [], m = nf.format(P.cell), lift = nf.format(P.lift);
    if (c === 'ground' || c === 'shore') lines.push(`The walkable surface at street level in this ${m} m square of the game’s navigation mesh, plus ${lift} m, so the player drops a little rather than loading into the ground.`);
    if (c === 'lower') lines.push(`The lowest walkable surface in this ${m} m square, plus ${lift} m: a canal path, an underpass, a basement or a tunnel.`);
    if (c === 'deck') lines.push(`The highest walkable surface in this ${m} m square, plus ${lift} m. A motorway or a main road runs through here, so this is probably that road on a bridge or an overpass, not a roof. In the owner’s PS5 test the game moved the player off one, to the ground under it.`);
    if (c === 'upper') lines.push(`The highest walkable surface in this ${m} m square, plus ${lift} m: a roof, an upper floor, a bridge or a hillside. Inside a building, the game may not let the player in.`);
    if (r.same && r.level === 'upper') lines.push('Nothing walkable is higher than street level here, so street level is used.');
    if (r.same && r.level === 'lowest') lines.push('Nothing walkable is lower than street level here, so street level is used.');
    if (c === 'ground' || c === 'shore') {
      if (r.low != null) lines.push(`A lower walkable level is ${nf2.format(r.street - r.low)} m down here (a canal path, an underpass, a basement or a tunnel). Choose Lowest level to use it.`);
      if (r.high != null) lines.push(r.deck ? `Something walkable is ${nf2.format(r.high - r.street)} m higher here, probably a road on a bridge or an overpass. The game may move the player off it.`
        : `Something walkable is ${nf2.format(r.high - r.street)} m higher here (a roof, a bridge, an upper floor or a slope). Choose Upper floor or roof to use it.`);
    }
    if (c === 'shore') lines.push('At sea level next to water: this may be the beach or shallow water.');
    if (c === 'named') lines.push(r.spot.kind === 'save' ? 'Where the game itself loaded a player in.' : 'A place the game recorded a crime at.', r.spot.high ? 'High up, maybe indoors.' : '');
    if (c === 'custom') lines.push('Your own height: only checked against the lowest walkable ground here.');
    const h = v => esc(nf2.format(v) + ' m');
    const dl = `<dl class="tp-dl">${at}${area}${c === 'named' ? row('Named spot', esc(tpFull(r.spot))) : ''}${row('Loads in at', esc(xyz(r)))}`
      + (r.street != null ? row('Street level here', h(r.street)) : '') + (r.low != null ? row('Lowest level here', h(r.low)) : '')
      + (r.high != null ? row('Highest surface here', h(r.high)) : '') + '</dl>';
    const act = t ? `<div class="world-acts"><span class="note">Will load in here. Save edits to apply it.</span> <button class="btn small" data-act="world-undo" data-what="teleport">Undo</button></div>` : '';
    return `<h3>The marker</h3><p class="tp-conf">${riskTagText(TP_RISK[c], TP_CONF[c])}</p>${dl}${lines.filter(Boolean).map(x => `<p class="note">${x}</p>`).join('')}${act}${now}`;
  }
  // a road sign with the page's own words
  const riskTagText = (r, text) => `<span class="risk ${r === 'tested' ? 'tested' : r === 'danger' ? 'danger' : 'caution'}">${sign(r === 'tested' ? 'tested' : r === 'danger' ? 'danger' : 'caution')}${esc(text)}</span>`;
  function tpProblem(code, P, st) {
    const B = P.bounds;
    if (code === 'out_of_range') return `Outside the map: x ${nf.format(B.x[0])} to ${nf.format(B.x[1])}, y ${nf.format(B.y[0])} to ${nf.format(B.y[1])}.`;
    if (code === 'teleport_water') return st?.level === 'upper' ? 'Water, with no pier, deck or bridge here. Pick a point on land.' : 'Water: there is no walkable ground here. Pick a point on land, or choose Upper floor or roof for a pier or a bridge.';
    if (code === 'teleport_no_ground') return 'No walkable ground here: off the map, or a place no one can walk. Pick another point.';
    if (code === 'teleport_below_ground') return `This height is more than ${nf.format(P.belowM)} m under the lowest walkable ground here, so the player would be under the map.`;
    return ERR[code] || ERR.internal;
  }
  // the named spots, filtered by the search: a button each, the chosen one pressed
  function tpList(P, st, t) {
    const q = (st.q || '').trim().toLowerCase();
    const xs = P.spots.filter(x => !q || `${x.area} ${tpName(x)} ${x.what}`.toLowerCase().includes(q));
    if (!xs.length) return `<li class="note">No named spot matches.</li>`;
    return xs.map(x => `<li><button type="button" class="tp-spot" data-act="tp-spot" data-id="${esc(x.id)}" aria-pressed="${t?.spot === x.id}">
      <span class="t" data-no-i18n>${esc(tpName(x))}</span><small><span data-no-i18n>${esc(x.area)}</span>${x.high ? ', <span>high up, maybe indoors</span>' : ''}</small></button></li>`).join('');
  }
  // the map's marks for this save: the marker, where it loads in now, the named spots
  function tpMarks(file) {
    const s = slotOf(file), P = s && tpTeleport(s), M = S.tpMap;
    if (!P || !M || !M.setMarker) return;
    const st = tpx(file), r = st.res;
    M.setMarker(st.m ? {x: st.m.x, y: st.m.y, z: r ? r.z - P.lift : 0, bad: !!st.problem} : null);
    M.setNow(P.position || null);
    if (M.spotsFor !== file) { M.setSpots(P.spots.map(x => ({id: x.id, x: x.x, y: x.y, z: x.z - (x.kind === 'ground' ? P.lift : 0)}))); M.spotsFor = file; }
  }
  // the parts that change as the marker moves, without drawing the tab again (the map keeps its focus and its view)
  function tpRedraw(file, announce) {
    const s = slotOf(file), P = s && tpTeleport(s);
    if (!P || S.slot !== file || S.tab !== 'teleport') return;
    const st = tpx(file), t = draftOf(file).world.teleport;
    tpMarks(file);
    const read = $('#tp-read'); if (read) read.innerHTML = tpReadout(s, P, st, t);
    const list = $('#tp-list'); if (list) for (const b of $$('.tp-spot', list)) b.setAttribute('aria-pressed', String(t?.spot === b.dataset.id));
    const fill = $('[data-act="tp-fill"]'); if (fill) fill.textContent = T(st.m && st.res && !st.problem ? 'Start from the marker' : 'Start from the current position');
    if (announce) { const live = $('#tpm-live'); if (live) live.textContent = tpSay(P, st); }
    renderPending(); renderCounts();
  }
  function tpSay(P, st) {
    if (!st.m) return '';
    const at = `x ${nf2.format(st.m.x)}, y ${nf2.format(st.m.y)}. `;
    if (st.problem) return T(at) + T(tpProblem(st.problem, P, st));
    if (!st.res) return T(at);
    return T(at) + T(TP_CONF[st.res.confidence]) + '. ' + T(`Height ${nf2.format(st.res.z)} m.`);
  }
  // the marker placed (map, keyboard): its height from the grid, and the choice when there is ground
  function tpSetMarker(file, x, y) {
    const s = slotOf(file), P = s && tpTeleport(s);
    if (!P || P.problem || !tpGround()) return;
    const st = tpx(file), d = draftOf(file).world;
    st.mode = 'marker'; st.m = {x: r1(x), y: r1(y)};
    st.res = tpWork(st);
    if (st.res) d.teleport = {marker: {x: st.m.x, y: st.m.y, level: tpLevel(st)}};
    else if (d.teleport) delete d.teleport;             // refused: no choice (a spot or a custom position gives way too)
    tpRedraw(file, true);
  }
  // the map: the module and its data once, then the map moved into this drawing of the tab
  async function tpMount() {
    const host0 = $('[data-tpm-host]');
    if (!host0 || S.tpMounting) return;
    S.tpMounting = true;
    try {
      if (!S.tpData) {
        try { const m = await import('./teleport-map.js'); S.tpData = {m, d: await m.loadData('map/')}; }
        catch (e) { console.error('Teleport map', e); S.tpData = {failed: true}; }
        S.tpMounting = false;
        if (S.tab === 'teleport') { S.mainKey = ''; renderMain(); }   // the marker's height, now the grid is here (and the map)
        return;
      }
      const host = $('[data-tpm-host]');
      if (!host || S.tpData.failed) return;
      if (!S.tpMap) {
        const P = tpTeleport(slotOf(S.slot) || {});
        S.tpMap = {mode: 'loading'};
        S.tpMap = await S.tpData.m.createMap(host, S.tpData.d, {
          describedBy: 'tpm-help', label: {role: T('map'), name: 'Teleport map of Leonida'},   // the name is translated on the page, as it changes language
          onPick: (x, y) => tpSetMarker(S.slot, x, y),
          onSpot: id => tpPickSpot(id),
          onArrow: (dx, dy, big) => {
            const s = slotOf(S.slot), P2 = s && tpTeleport(s);
            if (!P2 || P2.problem || !S.tpMap.step) return;
            const st = tpx(S.slot), from = st.m || P2.position, k = S.tpMap.step() * (big ? 5 : 1);
            const x = from.x + dx * k, y = from.y + dy * k;
            tpSetMarker(S.slot, x, y);
            S.tpMap.keepInView(x, y);
          }});
        if (S.tpMap.mode === '2d') { S.tpMounting = false; S.mainKey = ''; renderMain(); return; }   // the help text for the flat map
      }
      const h = $('[data-tpm-host]');
      if (h && S.tpMap.el && S.tpMap.el.parentNode !== h) { h.querySelector('.tpm-wait')?.remove(); h.append(S.tpMap.el); }
      h?.querySelector('.tpm-wait')?.remove();
      tpMarks(S.slot);
      S.tpMap.resize?.();
    } finally { S.tpMounting = false; }
  }
  function tpPickSpot(id) {
    const s = slotOf(S.slot), P = s && tpTeleport(s), x = P?.spots.find(q => q.id === id);
    if (!x) return;
    const st = tpx(s.file);
    draftOf(s.file).world.teleport = {spot: x.id}; tpSpotState(st, x, P);
    S.tpMap?.centre?.(x.x, x.y, 2500);
    tpRedraw(s.file, true);
  }
  // the custom position's three fields: all valid and on walkable ground, it is the choice; anything else clears a
  // custom choice
  function onTeleport(el) {
    const s = slotOf(S.slot), P = s && tpTeleport(s);
    if (!P || P.problem) return;
    const d = draftOf(s.file).world, st = tpx(s.file), box = el.closest('.tp-custom'), v = {}, raw = {};
    let ok = true;
    for (const a of ['x', 'y', 'z']) {
      const inp = box.querySelector(`[data-tp="${a}"]`), n = Number(inp.value), lo = P.bounds[a][0], hi = P.bounds[a][1];
      const good = inp.value.trim() !== '' && Number.isFinite(n) && n >= lo && n <= hi;
      raw[a] = inp.value;
      inp.setAttribute('aria-invalid', good || inp.value.trim() === '' ? 'false' : 'true');
      if (good) v[a] = n; else ok = false;
    }
    st.raw = raw;
    let why = '';
    if (ok && tpGround()) {                              // the engine's checks: walkable ground at x, y, the height not under it
      const g = S.tpData.m.groundAt(tpGround(), v.x, v.y, 'lowest');
      const floor = g.problem ? null : g.surface;
      if (g.problem) why = tpProblem(g.problem, P, {level: 'upper'});
      else if (v.z < floor - P.belowM) why = tpProblem('teleport_below_ground', P);
      if (why) ok = false;
    }
    if (ok) { d.teleport = {custom: v}; st.mode = 'custom'; st.m = {x: v.x, y: v.y}; st.problem = null; st.res = {confidence: 'custom', x: v.x, y: v.y, z: v.z + P.lift}; }
    else if (d.teleport?.custom) { delete d.teleport; st.m = null; st.res = null; st.mode = null; }
    const help = box.querySelector('[data-tp-help]'); if (help) help.textContent = why || T(ok ? 'Will load in here. Save edits to apply it.' : 'Fill in all three to use it.');
    tpRedraw(s.file, false);
  }

  // Lucia and Jason: special meter, skills, levels, capacity bars, criminal profile and a vest each, then their
  // relationship (player.py, levels.py, growth.py)
  const barPct = (v, max) => Math.max(0, Math.min(100, (Number(v) || 0) / (max || 100) * 100)).toFixed(1);
  function characterGroups(s) {
    const P = S.world[s.file].player, L = S.world[s.file].levels, G = S.world[s.file].growth, d = draftOf(s.file).world;
    if (!P) return '<div class="group"><div class="section-head"><h3>Jason and Lucia</h3></div><div class="callout">This part of the save can’t be read yet.</div></div>';
    return P.characters.map(c => characterGroup(P, c, d[c.key] || {}, L, d.levels?.[c.key] || {}, G, d.growth?.[c.key] || {})).join('') + relationshipGroup(P, d);
  }

  // strength, cardio and focus: the save counts levels from 0, the page from 1 as the game shows them
  const LEVELS = ['muscle', 'cardio', 'focus'];
  const LEVEL_LABEL = {muscle: 'Strength', cardio: 'Cardio', focus: 'Focus'};
  const LEVEL_REVIEW = {muscle: n => `Strength level (${n})`, cardio: n => `Cardio level (${n})`, focus: n => `Focus level (${n})`};
  const CAPACITIES = ['healthmax', 'staminamax', 'meleestaminamax', 'specialabilitymax'];
  const CAPACITY_LABEL = {healthmax: 'Health bar', staminamax: 'Stamina bar', meleestaminamax: 'Melee bar', specialabilitymax: 'Focus bar'};
  const CAPACITY_REVIEW = {healthmax: 'Health capacity', staminamax: 'Stamina capacity', meleestaminamax: 'Melee stamina capacity', specialabilitymax: 'Focus capacity'};
  function levelsField(L, key, dl) {
    const name = 'Strength, cardio and focus';
    if (!L || L.problem) return worldField(name, 'experimental', L ? ERR['save_' + L.problem] || ERR.save_layout_changed : 'This part of the save can’t be read yet.', '');
    const c = L.characters.find(x => x.key === key);
    if (!c || !c.levels.muscle) return '';
    // the level the game shows is the one outside the stats (levels.py); the stats copy follows it when a level is set
    const atMax = LEVELS.every(a => c.levels[a].value === c.levels[a].max && !c.levels[a].stuck && dl[a] == null);
    const cells = LEVELS.map(a => {
      const x = c.levels[a], now = x.value + 1, max = x.max + 1, v = dl[a] != null ? dl[a] + 1 : now, id = `w-${a}-${key}`;
      const btn = (by, icon, text, off) => `<button type="button" id="${id}-${by > 0 ? 'up' : 'down'}" data-act="lvl-step" data-for="${id}" data-by="${by}" aria-labelledby="${id}-${by > 0 ? 'up' : 'down'} ${id}-l" ${off ? 'disabled' : ''}>${ic(icon)}<span class="vh">${text}</span></button>`;
      // a level past what Save Garage writes (Jason's strength 5 from an older version) still shows as it is
      return `<div class="cell lvl ${dl[a] != null ? 'changed' : ''}">${ring({label: `<span id="${id}-l">${LEVEL_LABEL[a]}</span>`, icon: LEVEL_ICON[a], level: v, max: Math.max(max, v), labelFor: id, changed: dl[a] != null})}
        <span class="stepper">${btn(-1, 'minus', 'Lower', v <= 1)}<input id="${id}" type="number" min="1" max="${max}" step="1" value="${v}" data-world="${a}" data-who="${key}" data-init="${now}" data-was="${now}"><span class="of" aria-hidden="true">/${max}</span>${btn(1, 'plus', 'Raise', v >= max)}</span>
        <span class="was">${dl[a] != null ? 'was ' + now : ''}</span></div>`;
    }).join('');
    // Jason's strength stops one level below the top (levels.py): a level 5 written into the save gets stuck in the game
    const capped = c.levels.muscle.max < L.max.muscle;
    const help = `Strength goes up to level ${c.levels.muscle.max + 1}, cardio and focus up to level ${c.levels.cardio.max + 1}.`
      + (capped ? ` Jason’s last strength level has to come from the gym in the game: a level ${L.max.muscle + 1} written into the save gets stuck there.` : '')
      + ' The game keeps each level in two places, and both are changed together.';
    // a level past that top (or a copy of it): the fix sets the top in both places, as choosing it does
    const stuck = LEVELS.filter(a => c.levels[a].stuck);
    const fixed = stuck.length && stuck.every(a => dl[a] === c.levels[a].max);
    const fix = !stuck.length ? '' : fixed ? ' <span class="note">Will be fixed. Save edits to apply it.</span>'
      : ` <span class="note">This level is above what Save Garage writes, which can leave it stuck in the game.</span> <button class="btn small primary" data-act="world-fill" data-what="levelsFix" data-who="${key}">Fix the level</button>`;
    return worldField(name, 'experimental', help,
      `<div class="levels">${cells}</div><div class="world-acts"><button class="btn small" data-act="world-fill" data-what="levels" data-who="${key}" ${atMax ? 'disabled' : ''}>Max all</button>${fix}</div>`);
  }

  // the length of the four bars: two copies in the attribute set and the points and rank in the stats, all written
  // together (growth.py). A save where those copies disagree is still offered, and all four are set alike.
  function capacityField(G, key, dg) {
    const name = 'Health, stamina, melee and focus bars';
    if (!G || G.problem) return worldField(name, 'experimental', G ? ERR['save_' + G.problem] || ERR.save_layout_changed : 'This part of the save can’t be read yet.', '');
    const c = G.characters.find(x => x.key === key);
    if (!c) return '';
    // a bar whose copies disagree (common in game saves) still counts as a change at its shown value, which repairs it
    const full = x => x && x.value === G.max && x.consistent !== false;
    const atMax = CAPACITIES.every(q => !c.capacities[q] || (full(c.capacities[q]) && dg[q] == null));
    const cells = CAPACITIES.filter(q => c.capacities[q]).map(q => {
      const x = c.capacities[q], now = x?.value;
      return worldCell({what: q, who: key, label: CAPACITY_LABEL[q], min: 0, max: G.max, step: 1, value: dg[q] ?? now,
        init: now, was: String(now), changed: dg[q] != null, bar: barPct(dg[q] ?? now, G.max)});
    }).join('');
    return worldField(name, 'tested', `The game keeps a capacity in four places, and all four are set together. ${G.max} is the highest value the game writes; the bars are separate from the levels above and from the special meter.`,
      `<div class="caps-bars">${cells}</div><div class="world-acts"><button class="btn small" data-act="world-fill" data-what="capacities" data-who="${key}" ${atMax ? 'disabled' : ''}>Max all</button> `
        + `<button class="btn small" data-act="world-fill" data-what="everything" data-who="${key}">Max everything</button></div>`);
  }

  function characterGroup(P, c, dc, L, dl, G, dg) {
    const pending = (what, text) => `<span class="note">${text} Save edits to apply it.</span> <button class="btn small" data-act="world-undo" data-what="${what}" data-who="${c.key}">Undo</button>`;
    let rows = '';
    if (c.attributesProblem || !c.skills) rows += worldField('Special meter and skills', 'experimental', ERR['save_' + c.attributesProblem] || ERR.save_layout_changed, '');
    else {
      const full = c.meter >= P.meterFull, lo = Math.min(...c.skills), hi = Math.max(...c.skills), now = lo === hi ? String(lo) : `${lo} to ${hi}`;
      rows += worldField('Special meter', 'untested', `Now ${c.meter}. Attribute slot ${P.meterSlot}, which other editors call the special ability meter; the game’s own name for it isn’t known. Filling it sets ${P.meterFull}, a value the game writes there itself.`,
        dc.meter ? pending('meter', 'Will be filled.') : `<button class="btn small" data-act="world-fill" data-what="meter" data-who="${c.key}" ${full ? 'disabled' : ''}>${full ? 'Already full' : `Fill to ${P.meterFull}`}</button>`);
      rows += worldField('Skills', 'experimental', `Now ${now}. Attribute slots ${P.skillSlots.slice(0, -1).join(', ')} and ${P.skillSlots.at(-1)}, which other editors call skills. Each is raised to the value you pick and never lowered. In the game’s own saves none is above ${P.skillChoices[0]}; GarlicSaves writes ${P.skillChoices[1]} and says it was tested in the game.`,
        worldCell({what: 'skills', who: c.key, label: 'Raise to', min: P.skillMin, max: P.skillMax, step: 1, value: dc.skills ?? lo, init: lo, was: now, changed: dc.skills != null,
          extra: P.skillChoices.map(v => `<button class="btn small" data-act="world-fill" data-what="skills" data-who="${c.key}" data-to="${v}">${v}</button>`).join('')}));
    }
    rows += levelsField(L, c.key, dl);
    rows += capacityField(G, c.key, dg);
    if (c.profile != null) rows += profileField(P, c, dc);
    // the game shows a vest's armour only while the vest is worn, and keeps it while the vest is off (stored); the vest
    // edit gives a bare character's vest its armour but doesn't put the vest on (player.py)
    const V = c.vest || {};
    const vhelp = {can_add: `Wears no armour, and a vest is in the wardrobe. Adding it gives the vest ${nf.format(P.vestArmour)} of ${nf.format(P.vestArmour)} armour. The game shows armour only while the vest is on: if it isn’t on after loading, put it on at a wardrobe in the game.`,
      worn: `Wears the vest now: armour ${nf2.format(V.armour)} of ${nf2.format(V.max)}.` + (V.armour < V.max ? ' Fill armour above tops it up.' : ''),
      stored: `Isn’t wearing the vest now. The game keeps ${nf2.format(V.armour)} of ${nf2.format(V.max)} armour for it and shows armour only while the vest is on: put it on at a wardrobe in the game.`
        + (V.armour < V.max ? ' Fill armour above fills the kept armour.' : ''), no_vest: ERR.save_no_vest}[V.state]
      || 'The armour in this save doesn’t look the way Save Garage expects, so it is left alone.';
    rows += worldField('Vest', 'tested', vhelp, V.state !== 'can_add' ? '' : dc.vest ? pending('vest', 'Will be added.')
      : `<button class="btn small" data-act="world-fill" data-what="vest" data-who="${c.key}">Add a vest</button>`);
    // put the vest on in the save: writes the two marks a worn vest has (EquippedFlags and the vest in the outfit worn now)
    // so the armour shows without a wardrobe visit. Experimental, and offered only when the vest is off and has a wardrobe
    // row to equip (player.canWear); equipping in the save rather than at a wardrobe is the part the owner must PS5-test.
    if (V.canWear) {
      const wearHelp = (V.state === 'can_add'
        ? `Gives the vest ${nf.format(P.vestArmour)} of ${nf.format(P.vestArmour)} armour and puts it on in the save, so the armour bar shows without a wardrobe visit.`
        : `Puts the vest on in the save, so the armour kept for it shows without a wardrobe visit.`)
        + ` It writes the vest the way the game marks one that is worn. Putting it on in the save instead of at a wardrobe isn’t tested on a PS5 yet, so the game may still need you to open a wardrobe once.`;
      rows += worldField('Wear the vest', 'experimental', wearHelp, dc.wearVest ? pending('wearVest', 'Will be put on.')
        : `<button class="btn small" data-act="world-fill" data-what="wearVest" data-who="${c.key}">Wear the vest</button>`);
    }
    // remove body armour (issue #95): the game keeps a vest as a permanent wardrobe item, so its colour can't be changed.
    // This takes the character's vests out (the wardrobe's, worn or not, and the locker's spares), clears the armour kept
    // for them and takes a worn vest out of the outfit on now, so a new vest can be bought in the game and its colour
    // picked (player.py removeVest, items.remove_vests). Experimental: not tested on a PS5 yet. Offered whenever there is
    // a vest row, kept armour or a worn vest to clear (canRemove); a layout the game doesn't write is shown, not offered.
    if (V.canRemove || V.removeProblem) {
      const rmHelp = V.removeProblem ? (ERR['save_' + V.removeProblem] || ERR.save_layout_changed)
        : `Takes this character’s armour vests out of the save (${nf.format(V.vests || 0)} in all): the one in the wardrobe, worn or not, and the spares in the locker.`
          + ' The armour kept for the vest is cleared and a worn vest comes off, as in a save from before the first vest.'
          + ' Then buy a new vest in the game and pick its colour.'
          + ' This is for the game’s bug that keeps a vest’s colour from changing (issue #95).'
          + ' Tested on a PS5: a new vest could be bought and its colour picked.';
      rows += worldField('Remove body armour', 'tested', rmHelp, V.removeProblem ? ''
        : dc.removeVest ? pending('removeVest', 'Will be removed.')
        : `<button class="btn small" data-act="world-fill" data-what="removeVest" data-who="${c.key}">Remove body armour</button>`);
    }
    return `<div class="group" id="who-${c.key}" style="--tube: var(--sg-tube-${c.key === 'jason' ? 'jason' : 'lucia'})"><div class="section-head"><h3>${person(c.key === 'jason' ? 'jason' : 'lucia', c.name)}</h3></div><div class="fields">${rows}</div></div>`;
  }

  function relationshipGroup(P, d) {
    const R = P.relationship || {};
    const lvl = P.relationshipForceLevel ?? 4;
    // when the story has locked or switched the relationship off, the value can't be set, but the override can max it out
    const canForce = (R.problem === 'relationship_locked' || R.problem === 'relationship_disabled') && R.value != null;
    let help, ctl = '';
    if (R.problem) {
      help = (R.value != null ? `Now ${R.value}. ` : '') + (ERR['save_' + R.problem] || ERR.save_layout_changed);
      if (canForce) {
        help += ` Save Garage can override that and max the relationship out to ${lvl}/${lvl}. Confirmed working on a PS5 — it stays unlocked until the game re-locks it (replaying the final mission locks it back in).`;
        ctl = d.relationshipForce
          ? `<span class="note">Will be maxed out to ${lvl}/${lvl}. Save edits to apply it.</span> <button class="btn small" data-act="world-undo" data-what="relationshipForce">Undo</button>`
          : `<button class="btn small" data-act="world-fill" data-what="relationshipForce">Max it out (${lvl}/${lvl})</button>`;
      }
    } else {
      help = `Now ${R.value}. At this point in the story the game keeps it from ${R.lowerCap} to ${R.cap}, so that is the range here. The relationship level the game shows is stored on its own and isn’t changed.`;
      ctl = worldCell({what: 'relationship', label: 'Score', min: R.lowerCap, max: R.cap, step: 1, value: d.relationship ?? R.value, init: R.value, was: String(R.value), changed: d.relationship != null});
    }
    return `<div class="group"><div class="section-head"><h3>Jason and Lucia</h3></div><div class="fields">${worldField('Relationship', 'tested', help, ctl)}</div></div>`;
  }

  // the criminal profile (player.py): a pick of the profiles a PS5 has shown for a score (P.profiles: Professional at +4,
  // Hardened at -25), not a raw number; the level next to it is only shown. Tagged per character (P.risk.profile): on the
  // owner's PS5 (5 Dec 2026) Jason set to Professional showed Professional, Lucia still showed Irredeemable
  const PROFILE_PS5 = {jason: 'Tested on a PS5 for Jason: set to Professional, he showed as Professional.',
    lucia: 'On a PS5, Lucia set to Professional still showed as Irredeemable: like the relationship, her profile may stay where the story holds it.'};
  const PROFILE_WHAT = {professional: 'Professional: crimes done cleanly, without casualties', hardened: 'Hardened: force used, enemies killed when needed'};
  function profileField(P, c, dc) {
    const was = nf2.format(c.profile), tier = (P.profiles || []).find(x => x.key === c.profileTier), pick = dc.profile;
    const sign = v => (v > 0 ? '+' : '') + nf.format(v);
    const help = `Now ${was}.` + (tier ? ` The game shows this as ${tier.name}.` : '')
      + ' The game’s criminal profiles, from best to worst: Professional, Hardened, Violent, Psycho and Irredeemable. A higher score is better.'
      + ` On a PS5 a score of +4 showed as Professional and -24.2 to -27 as Hardened. Where the other three begin isn’t known yet, so only these two are offered.`
      + (PROFILE_PS5[c.key] ? ' ' + PROFILE_PS5[c.key] : '')
      + (c.profileLevel != null ? ` Its level is ${nf.format(c.profileLevel)}: shown only, as what it counts isn’t known yet.` : '');
    const opts = [`<option value="" ${pick == null ? 'selected' : ''}>${esc(T('Keep it as it is'))}</option>`]
      .concat((P.profiles || []).map(x => `<option value="${x.value}" ${pick === x.value ? 'selected' : ''}>${esc(T(PROFILE_WHAT[x.key] || x.name) + ' (' + sign(x.value) + ')')}</option>`));
    return worldField('Criminal profile', P.risk?.profile?.[c.key] || 'experimental', help, `<div class="cell ${pick != null ? 'changed' : ''}"><label class="ga-sel"><span>Profile</span>
      <select data-world-profile data-who="${c.key}">${opts.join('')}</select></label><span class="was">${pick != null ? 'was ' + esc(was) : ''}</span></div>`);
  }
  function onProfilePick(el) {
    const s = slotOf(S.slot);
    if (!s || !S.world[s.file]?.player) return;
    const d = draftOf(s.file).world, who = el.dataset.who, c = S.world[s.file].player.characters.find(x => x.key === who);
    const ch = d[who] || {}, v = el.value === '' ? null : Number(el.value);
    if (v == null || !Number.isFinite(v) || Math.fround(v) === Math.fround(c.profile)) delete ch.profile; else ch.profile = v;
    if (Object.keys(ch).length) d[who] = ch; else delete d[who];
    S.mainKey = ''; renderMain(); renderPending(); renderCounts();
    $(`[data-world-profile][data-who="${who}"]`)?.focus();
  }

  function onWorld(el) {
    const s = slotOf(S.slot);
    if (!s || !S.world[s.file]) return;
    const w = S.world[s.file], d = draftOf(s.file).world, c = w.clock;
    const what = el.dataset.world, v = Number(el.value);
    if (what === 'hour' || what === 'minute') {
      const t = {hour: d.time?.hour ?? c.hour, minute: d.time?.minute ?? c.minute};
      t[what] = v;
      const ok = el.value !== '' && Number.isInteger(v) && v >= 0 && v <= (what === 'hour' ? 23 : 59);
      el.setAttribute('aria-invalid', ok ? 'false' : 'true');
      if (!ok) { delete d.time; }
      else if (t.hour === c.hour && t.minute === c.minute) delete d.time;
      else d.time = t;
    } else if (what === 'health') {
      const ok = el.value !== '' && v >= 1 && v <= w.healthMax;
      el.setAttribute('aria-invalid', ok ? 'false' : 'true');
      if (!ok || v === w.health) delete d.health; else d.health = v;
    } else if ((what === 'skills' || what === 'profile' || what === 'relationship') && w.player) {
      const who = el.dataset.who, c = w.player.characters.find(x => x.key === who);
      const ok = el.value.trim() !== '' && Number.isFinite(v) && (what === 'profile' || Number.isInteger(v)) && v >= Number(el.min) && v <= Number(el.max);
      el.setAttribute('aria-invalid', ok ? 'false' : 'true');
      // skills are only ever raised, so a value at or below the lowest one changes nothing; the profile is a float32 in the save
      const same = what === 'skills' ? v <= Math.min(...c.skills) : what === 'profile' ? Math.fround(v) === Math.fround(c.profile) : v === w.player.relationship.value;
      if (what === 'relationship') { if (!ok || same) delete d.relationship; else d.relationship = v; }
      else {
        const ch = d[who] || {};
        if (!ok || same) delete ch[what]; else ch[what] = v;
        if (Object.keys(ch).length) d[who] = ch; else delete d[who];
      }
      mark(el.closest('.cell'), ok && !same, el);
    } else if (LEVELS.includes(what) && w.levels?.characters) {
      // the page shows levels from 1, the save and the drafts hold them from 0
      const who = el.dataset.who, x = w.levels.characters.find(c => c.key === who)?.levels?.[what];
      if (!x) return;
      const ok = el.value.trim() !== '' && Number.isInteger(v) && v >= 1 && v <= x.max + 1;
      el.setAttribute('aria-invalid', ok ? 'false' : 'true');
      const same = v - 1 === x.value && !x.stuck;          // a stuck level written again at its own value is the fix
      const all = d.levels || {}, ch = all[who] || {};
      if (!ok || same) delete ch[what]; else ch[what] = v - 1;
      if (Object.keys(ch).length) all[who] = ch; else delete all[who];
      if (Object.keys(all).length) d.levels = all; else delete d.levels;
      mark(el.closest('.cell'), ok && !same, el);
      syncLevel(el, ok ? v : 0);
    } else if (CAPACITIES.includes(what) && w.growth?.characters) {
      const who = el.dataset.who, x = w.growth.characters.find(c => c.key === who)?.capacities?.[what];
      if (!x) return;
      const ok = el.value.trim() !== '' && Number.isInteger(v) && v >= Number(el.min) && v <= Number(el.max);
      el.setAttribute('aria-invalid', ok ? 'false' : 'true');
      const same = v === x.value && x.consistent !== false;
      const all = d.growth || {}, ch = all[who] || {};
      if (!ok || same) delete ch[what]; else ch[what] = v;
      if (Object.keys(ch).length) all[who] = ch; else delete all[who];
      if (Object.keys(all).length) d.growth = all; else delete d.growth;
      mark(el.closest('.cell'), ok && !same, el);
      const bar = el.closest('.cell')?.querySelector('.capbar span');
      if (bar && ok) bar.style.setProperty('--p', barPct(v, el.max) + '%');
    }
    renderPending(); renderCounts();
  }

  // a level's ring and its Lower and Raise follow the level's input (typed or stepped); a level raised lights its new
  // segment. level: the valid level typed, or 0
  function syncLevel(el, level) {
    const cell = el.closest('.cell'), r = cell?.querySelector('.ring');
    if (!r) return;
    const max = Number(el.max), before = Number(r.dataset.level) || 0;
    if (level) {
      r.dataset.level = level;
      r.querySelector('.ring-dial').innerHTML = dial(level, max);
      if (level > before) r.querySelectorAll(`.ring-seg:nth-of-type(${2 * level - 1}), .ring-core:nth-of-type(${2 * level})`).forEach(ignite);   // paths alternate: tube, core
    }
    r.classList.toggle('is-changed', cell.classList.contains('changed'));
    const lo = $(`#${el.id}-down`), hi = $(`#${el.id}-up`), v = Number(el.value), had = document.activeElement;
    if (lo) lo.disabled = !(v > 1);
    if (hi) hi.disabled = !(v < max);
    if ((had === lo && lo.disabled) || (had === hi && hi.disabled)) el.focus({preventScroll: true});   // at its bound: the keyboard stays on the level
  }

  // ---- save data: every section, one number or true/false at a time
  function panelData(s) {
    const sd = S.sd[s.file], d = draftOf(s.file).raw;
    const head = `<div class="section-head"><h2>Save data</h2>${riskTag('danger')}
        <p>Every section of the save, with names where they’re known. A number that is the ID of an item, stat, place or vehicle the app knows shows that name under it. Numbers and true/false values can be changed one at a time; text, the story flow, heists, vehicle records and anything another tab handles stay read-only. Most of these values have unknown meanings, so change one thing, send the save and check it loads.</p></div>`;
    if (!sd.cur) {
      return head + `<table class="raw"><thead><tr><th>Section</th><th>Size</th><th></th></tr></thead><tbody>${sd.sections.map(x => `
        <tr><td class="key"><span data-no-i18n>${esc(x.name || '0x' + x.hash)}</span><small>0x${x.hash}${x.readOnly ? ', read-only: ' + esc(x.readOnly) : x.risky ? ', not recommended' : ''}</small></td>
          <td>${nf.format(x.bytes)} bytes</td><td><button class="btn small" data-act="sd-open" data-section="${x.hash}" data-path="[]">Open</button></td></tr>`).join('')}</tbody></table>`;
    }
    const n = sd.node, sec = sd.sections.find(x => x.hash === sd.cur.section);
    const crumbs = [`<button class="btn small" data-act="sd-home">Sections</button>`, `<button class="btn small" data-act="sd-open" data-section="${sd.cur.section}" data-path="[]">${esc(sec?.name || '0x' + sd.cur.section)}</button>`]
      .concat(sd.cur.path.map((p, i) => `<button class="btn small" data-act="sd-open" data-section="${sd.cur.section}" data-path='${esc(JSON.stringify(sd.cur.path.slice(0, i + 1)))}'>${esc(String(sd.cur.labels[i] ?? p))}</button>`));
    if (!n) return head + `<div class="crumbs">${crumbs.join(' ')}</div><div class="empty">Reading…</div>`;
    const ro = n.readOnly;
    const rows = n.items.map(x => {
      const path = [...n.path, x.key], k = rawKey(n.section, path), dr = d[k], lid = 'sd-' + n.section + '-' + String(x.key).replace(/[^\w-]/g, '_');
      let cell;
      if (x.kind === 'object' || x.kind === 'array') cell = `<button class="btn small" data-act="sd-open" data-section="${n.section}" data-path='${esc(JSON.stringify(path))}' data-label="${esc(String(x.label))}">${x.kind === 'array' ? `Open, ${nf.format(x.count)} items` : `Open, ${nf.format(x.count)} fields`}</button>`;
      else if (ro || x.readOnly || !['int', 'float', 'bool'].includes(x.kind)) cell = `<span class="lock">${esc(x.raw)}${x.readOnly ? `, read-only: ${esc(x.readOnly)}` : ''}</span>`;
      else if (x.kind === 'bool') { const on = dr ? dr.newValue : x.raw === 'true';
        cell = `<label class="toggle"><input type="checkbox" data-raw="1" data-section="${n.section}" data-path='${esc(JSON.stringify(path))}' data-orig="${esc(x.raw)}" data-label="${esc(String(x.label))}" ${on ? 'checked' : ''}><span class="track" aria-hidden="true"></span> ${on ? 'true' : 'false'}</label>`; }
      else cell = `<input type="number" step="any" ${x.min != null ? `min="${x.min}" max="${x.max}"` : ''} data-raw="1" data-kind="${x.kind}" data-section="${n.section}" data-path='${esc(JSON.stringify(path))}' data-orig="${esc(x.raw)}" data-label="${esc(String(x.label))}" value="${esc(dr ? String(dr.newValue) : x.raw)}" aria-labelledby="${lid}">`;
      return `<tr class="${dr ? 'changed' : ''}"><td class="key" data-no-i18n><span id="${lid}">${esc(String(x.label))}</span>${typeof x.key === 'string' && x.label !== x.key ? `<small>${esc(x.key)}</small>` : ''}</td><td>${esc(x.kind)}</td><td>${cell}${x.means ? meansTag(x.means) : ''}</td></tr>`;
    }).join('');
    const more = n.total > n.offset + n.items.length ? `<div class="more"><button class="btn small" data-act="sd-more">Show more (${nf.format(n.total - n.offset - n.items.length)} left)</button></div>` : '';
    return head + `<div class="crumbs">${crumbs.join(' ')}</div>${ro ? `<div class="callout">Read-only: ${esc(ro)}.</div>` : n.risky ? '<div class="callout">Not recommended: this section is tied to the story or its meaning isn’t known.</div>' : ''}
      <table class="raw"><thead><tr><th>Field</th><th>Type</th><th>Value</th></tr></thead><tbody>${rows}</tbody></table>${more}`;
  }

  async function sdOpen(file, section, path, labelText, append) {
    const sd = S.sd[file];
    if (!append) {
      const same = sd.cur && sd.cur.section === section;
      const labels = same ? sd.cur.labels.slice(0, path.length) : [];
      if (labelText && path.length) labels[path.length - 1] = labelText;
      sd.cur = {section, path, labels};
      sd.node = null; S.mainKey = ''; renderMain();
    }
    const offset = append ? sd.node.offset + sd.node.items.length : 0;
    try {
      const n = await api('/api/savedata?file=' + encodeURIComponent(file) + '&section=' + section + '&path=' + encodeURIComponent(JSON.stringify(path)) + '&offset=' + offset);
      if (append) { n.items = sd.node.items.concat(n.items); n.offset = sd.node.offset; }
      sd.node = n;
    } catch (e) { toast(ERR[e.code] || ERR.internal); }
    S.mainKey = ''; renderMain();
  }

  function onRaw(el) {
    const s = slotOf(S.slot);
    if (!s) return;
    const d = draftOf(s.file).raw, path = JSON.parse(el.dataset.path), k = rawKey(el.dataset.section, path);
    let nv;
    if (el.type === 'checkbox') { nv = el.checked; const lab = el.closest('label'); if (lab && lab.lastChild?.nodeType === 3) lab.lastChild.textContent = ' ' + String(nv); }
    else {
      nv = Number(el.value);
      const ok = el.value.trim() !== '' && Number.isFinite(nv) && (el.dataset.kind !== 'int' || Number.isInteger(nv))
        && (el.min === '' || nv >= Number(el.min)) && (el.max === '' || nv <= Number(el.max));
      el.setAttribute('aria-invalid', ok ? 'false' : 'true');
      if (!ok) { delete d[k]; renderPending(); renderCounts(); if (el.max !== '') toast(`This value can be ${el.min} to ${el.max}.`); return; }
    }
    const orig = el.dataset.orig;
    const same = el.type === 'checkbox' ? String(nv) === orig : Number(orig) === nv;
    if (same) delete d[k];
    else d[k] = {section: el.dataset.section, path, value: orig, newValue: nv, label: el.dataset.label};
    el.closest('tr')?.classList.toggle('changed', !same);
    renderPending(); renderCounts();
  }

  async function setStunts(file, ids) {
    const d = draftOf(file);
    for (const k of S.stuntKeys[file] || []) delete d.stats[k];
    S.stuntKeys[file] = new Set();
    S.stuntSel[file] = new Set(ids);
    if (ids.length) d.completion.stuntDiscovery = [...ids]; else delete d.completion.stuntDiscovery;
    if (ids.length) {
      try {
        const r = await api('/api/stunt-edits', {file, groups: ids});
        for (const e of r.edits) { const k = `${e.group}:${e.row}`; d.stats[k] = e; S.stuntKeys[file].add(k); }
      } catch (e) { S.stuntSel[file] = new Set(); toast(ERR[e.code] || ERR.internal); }
    }
    S.mainKey = ''; renderMain(); renderPending(); renderCounts();
  }

  // the grade's label (translated) and its dot colour
  const TGRADE = {platinum: ['Platinum', '#dbe4f1'], gold: ['Gold', '#fbd26b'], silver: ['Silver', '#cbd0d8'], bronze: ['Bronze', '#cd8e63']};
  // why a trophy can't be set from the save, by the kind trophydata sends (kept in step with trophydata.REASONS; a
  // test checks the keys line up). story and money reuse sentences the page already has translated.
  const TROPHY_REASON = {
    story: 'Mission progress is spread across many unnamed values, and getting them wrong can lock a mission later.',
    oneoff: 'A one-off moment you do in play, so the save keeps no progress value to set for it.',
    money: 'Add money in the Money tab, send the save back, then spend it in the game.',
    hundred: 'This needs the whole game completed, including the story and lines that can’t be set here.',
    platinum: 'The PS5 awards this once every other trophy is earned, so there is nothing in the save to set.',
    waink: 'The save doesn’t record which spots are scanned, so this can’t be set here.',
    gangs: 'A gang clear is written in several places and hands out its own rewards, so it isn’t safe to set here.',
    mirror: 'This tracks your Criminal Profile, which looks like the trophy mirror Save Garage never edits.',
    gym: 'The World tab takes Lucia’s strength to level 5 and Jason’s to level 4. Jason’s last level has to come from the gym in the game, because a level 5 written into the save gets stuck.',
    cards: 'The game counts a card set once you hold its cards and complete it. Marking cards found in the Completion tab doesn’t give you the cards, so on a PS5 this trophy stayed at 0 of 3. Collect the cards in the game.'};
  const TROPHY_REASON_ORDER = ['story', 'oneoff', 'gym', 'cards', 'money', 'hundred', 'waink', 'gangs', 'mirror', 'platinum'];
  const gradeBadge = g => { const [label, color] = TGRADE[g] || TGRADE.bronze;
    return `<span class="tgrade" style="display:inline-flex;align-items:center;gap:.3rem;font-size:var(--sg-text-label);font-weight:600;color:var(--sg-text-3)"><i aria-hidden="true" style="display:inline-block;width:.55rem;height:.55rem;border-radius:50%;background:${color}"></i>${label}</span>`; };
  const trophyProg = d => d && d.value != null ? (d.unit === 'dollars' ? `$${nf.format(d.value)} of $${nf.format(d.of)}` : `${nf.format(d.value)} of ${nf.format(d.of)}`) : '';
  const trophyPct = d => d && d.value != null && d.of ? Math.max(0, Math.min(100, d.value / d.of * 100)) : 0;

  // whether this save could read the parts a settable trophy needs (so its pick can be applied). Fog needs nothing;
  // lines and stunts need the Completion data, which loads alongside the trophies (not ready -> the row waits).
  function trophyReady(file, t) {
    const p = t.plan; if (!p) return false;
    if (p.fog || p.levels) return true;
    if (!S.comp[file] || S.comp[file].failed) return false;
    if (p.stunts) return !!S.comp[file].stunts;
    return p.lines.every(k => lineReady(file, k));
  }
  // whether this trophy's backing progress is already picked in the draft (also reflects the Completion tab's picks)
  function trophyPicked(file, t) {
    const p = t.plan; if (!p) return false;
    if (p.fog) return !!draftOf(file).world.fog;
    if (p.levels) return Object.entries(p.levels).every(([who, a]) => Object.entries(a).every(([k, v]) => draftOf(file).world.levels?.[who]?.[k] === v));
    if (!S.comp[file] || S.comp[file].failed) return false;
    if (p.stunts) { const open = openStunts(file), sel = S.stuntSel[file] || new Set(); return open.length > 0 && open.every(g => sel.has(g)); }
    return p.lines.length > 0 && p.lines.every(k => linePicked(file, k));
  }
  // set (or unset) the save progress behind one trophy, through the same draft picks the Completion and World tabs use
  async function setTrophy(file, t, on) {
    const p = t.plan; if (!p || !trophyReady(file, t)) return;
    if (p.stunts) { await setStunts(file, on ? openStunts(file) : []); return; }   // setStunts re-renders
    for (const k of p.lines) setLine(file, k, on);
    if (p.fog) { const w = draftOf(file).world; if (on) w.fog = 'known'; else delete w.fog; }
    if (p.levels) setTrophyLevels(file, p.levels, on);
    S.mainKey = ''; renderMain(); renderPending(); renderCounts();
  }
  // a trophy's level picks go in the World draft's levels, as the World tab's Max all does; undo takes them out again
  function setTrophyLevels(file, levels, on) {
    const w = draftOf(file).world;
    for (const [who, a] of Object.entries(levels)) {
      for (const [k, v] of Object.entries(a)) {
        if (on) ((w.levels ??= {})[who] ??= {})[k] = v;
        else if (w.levels?.[who]) { delete w.levels[who][k]; if (!Object.keys(w.levels[who]).length) delete w.levels[who]; }
      }
    }
    if (w.levels && !Object.keys(w.levels).length) delete w.levels;
  }
  // set every trophy that can be done and isn't done already
  async function setAllTrophies(file) {
    const list = (S.trophies[file]?.trophies || []).filter(t => t.settable && t.state !== 'done' && trophyReady(file, t));
    let stunts = false;
    for (const t of list) {
      if (t.plan.stunts) { stunts = true; continue; }
      for (const k of t.plan.lines) setLine(file, k, true);
      if (t.plan.fog) draftOf(file).world.fog = 'known';
      if (t.plan.levels) setTrophyLevels(file, t.plan.levels, true);
    }
    if (stunts) await setStunts(file, openStunts(file));          // re-renders
    else { S.mainKey = ''; renderMain(); renderPending(); renderCounts(); }
  }

  function trophyRow(s, t) {
    const file = s.file, settable = t.settable, picked = settable && trophyPicked(file, t);
    const done = settable && t.state === 'done' && !picked, ready = settable && trophyReady(file, t);
    const pctNow = trophyPct(t.detail), pctAfter = picked ? 100 : pctNow;
    let act = '';
    if (settable && done) act = '';                                   // the "In this save" column already shows Done
    else if (settable && picked) act = `<span class="note">Marked done. Save edits to apply it.</span> <button class="btn small" data-act="trophy-set" data-id="${esc(t.id)}">Undo</button>`;
    else if (settable && !ready) act = '<span class="why">This part of the save can’t be read yet.</span>';
    else if (settable) act = `<button class="btn small pick" data-act="trophy-set" data-id="${esc(t.id)}">Set done</button><small class="${t.tested === false ? 'untested' : 'tested'}">${t.tested === false ? 'Not tested on a PS5 yet' : 'Tested on PS5'}</small>`;
    const prog = settable && !done ? trophyProg(t.detail) : '';
    return `<tr class="${picked ? 'picked' : ''}${done ? ' full' : ''}">
        <td class="key"><span data-no-i18n>${esc(t.name)}</span> ${gradeBadge(t.grade)}<small data-no-i18n>${esc(t.req)}</small>${settable
          ? `<span class="mini" aria-hidden="true"><span style="width:${pctNow}%"></span>${pctAfter > pctNow ? `<span class="add" style="inset-inline-start:${pctNow}%;width:${pctAfter - pctNow}%"></span>` : ''}</span>` : ''}</td>
        <td class="num">${settable ? (done ? '<span class="done-mark">Done</span>' : prog) : ''}</td>
        <td class="act">${act}</td></tr>`;
  }

  function panelTrophies(s) {
    const data = S.trophies[s.file], list = data.trophies || [];
    const settable = list.filter(t => t.settable);
    const canSet = settable.filter(t => t.state !== 'done' && trophyReady(s.file, t) && !trophyPicked(s.file, t)).length;
    const notice = `<div class="facts">
        <div class="fact maybe"><svg class="mark" aria-hidden="true"><use href="#i-sign-caution"/></svg><div><h3>Set the save progress, not the trophy</h3><p>Each trophy below shows the progress in your save that counts toward it, and lets you set that progress to its done state. Nobody has tested this on GTA VI yet, and the game may only award a trophy at the moment the real thing happens.</p></div></div>
        <div class="fact no"><svg class="mark" aria-hidden="true"><use href="#i-sign-danger"/></svg><div><h3>Trophies can’t be edited directly</h3><p>The PS5 keeps trophies outside the game save and syncs them to PSN. No public tool can write them on system software 14.23, and any “no jailbreak trophy unlocker” is a scam or malware.</p></div></div>
        <div class="fact no"><svg class="mark" aria-hidden="true"><use href="#i-sign-danger"/></svg><div><h3>Trophy sites can flag save edits</h3><p>PSNProfiles’ rules list save editors as a reason to flag a trophy list, even when the game itself awarded the trophy. Sony’s terms forbid modifying game data, though no ban for single-player save edits has been reported. Never give your PSN login to a trophy service.</p></div></div>
      </div>`;
    const setBlock = `<div class="group"><div class="section-head"><h2>Trophies you can set here</h2>
        ${canSet > 1 ? '<button class="btn small" data-act="trophy-set-all">Set all that can be done</button>' : ''}
        <p>Setting one puts its progress to the game’s own total in your save, then the game decides the trophy when you next play.</p></div>
        <table class="raw ck"><thead><tr><th>Trophy</th><th class="num">In this save</th><th><span class="vh">Set done</span></th></tr></thead>
          <tbody>${settable.map(t => trophyRow(s, t)).join('')}</tbody></table></div>`;
    const A = data.awards, picked = !!draftOf(s.file).completion.awards;
    const awardsBlock = !A || A.problem || A.done == null ? '' : `<div class="group"><div class="section-head"><h2>Profile awards</h2>
        ${A.done >= A.of ? '' : picked ? '<button class="btn small" data-act="awards-undo">Undo</button>'
          : `<button class="btn small pick" data-act="awards-add">Set all ${nf.format(A.of)} awards</button>`}
        <p>Your save holds ${nf.format(A.of)} profile-wide awards, one fewer than the trophy list, and they carry over to a new playthrough the way trophies do. They are very likely the save’s copy of the trophy list, but their names are unknown, so they can only be set all together, not one per trophy. Done in this save: <strong>${nf.format(A.done)} of ${nf.format(A.of)}</strong>${picked ? '. Marked to be set. Save edits to apply it' : ''}.
        A 100% completion save has all of them. Nobody has tested whether the game then awards trophies, and it can’t edit the trophies themselves.</p></div></div>`;
    const groups = TROPHY_REASON_ORDER.map(kind => {
      const rows = list.filter(t => !t.settable && t.reason === kind);
      if (!rows.length) return '';
      return `<div class="group"><div class="section-head"><p class="note">${TROPHY_REASON[kind]}</p></div>
          <table class="raw ck"><tbody>${rows.map(t => trophyRow(s, t)).join('')}</tbody></table></div>`;
    }).join('');
    const notBlock = `<div class="section-head"><h2>Trophies you can’t set here</h2></div>${groups}`;
    return `<div class="section-head"><h2>Trophies</h2><p>Every GTA VI story trophy, and the save progress behind it.</p></div>
      ${notice}${setBlock}${awardsBlock}${notBlock}`;
  }

  // ---- after the edit view renders: load what it needs
  async function afterEdit() {
    const s = slotOf(S.slot);
    if (!s) return;
    const file = s.file;
    if (!SECTIONS.some(([id]) => id === S.tab) || S.tab === 'overview') {   // the overview's rings come from World, read in the background
      if (!S.world[file] && !S.worldBusy?.[file]) {
        (S.worldBusy ??= {})[file] = true;
        try { S.world[file] = await api('/api/world?file=' + encodeURIComponent(file)); } catch (e) { S.world[file] = {failed: e.code || 'request_failed'}; }
        delete S.worldBusy[file];
        const panelEl = $('#panel');
        if (S.slot === file && viewFor(S.state) === 'edit') {
          if (S.tab === 'world' || S.tab === 'teleport') { S.mainKey = ''; renderMain(); }
          else if (panelEl && S.tab === 'overview') panelEl.innerHTML = panelOverview(slotOf(file));   // only the cards: the page keeps its focus
        }
      }
      renderCounts();
      return;
    }
    if (S.tab === 'trophies') {                                       // the Completion data its picks go through, then each trophy's state
      if (!S.comp[file]) { try { S.comp[file] = await api('/api/completion?file=' + encodeURIComponent(file)); } catch (e) { S.comp[file] = {failed: e.code || 'request_failed'}; } S.mainKey = ''; renderMain(); }
      if (!S.trophies[file]) { try { S.trophies[file] = await api('/api/trophies?file=' + encodeURIComponent(file)); } catch (e) { S.trophies[file] = {failed: e.code || 'request_failed'}; } S.mainKey = ''; renderMain(); }
      return;
    }
    if (S.tab === 'wardrobe') {
      gmLoad();
      oaLoad();
      m3dLoad();
      if (!S.catalog || !S.items[file]) {      // the catalogue once, then what this save has
        if (!S.catalog) { try { S.catalog = await api('/api/items/catalog'); } catch (e) { S.catalog = {failed: e.code || 'request_failed'}; } }
        if (!S.items[file]) { try { S.items[file] = await api('/api/items?file=' + encodeURIComponent(file)); } catch (e) { S.items[file] = {failed: e.code || 'request_failed'}; }
          if (!S.items[file].failed) ofPrune(file); }
        S.mainKey = ''; renderMain(); return;
      }
    }
    if (S.tab === 'garage') m3dLoad();
    if (S.tab === 'garage' && !S.garage[file]) {                   // what this save has, and the model catalogue
      try { S.garage[file] = await api('/api/garage?file=' + encodeURIComponent(file)); } catch (e) { S.garage[file] = {failed: e.code || 'request_failed'}; }
      if (!S.garage[file].failed && !S.garage[file].problem) gaTidy(file);
      S.mainKey = ''; renderMain(); renderPending(); return;
    }
    if (S.tab === 'teleport' && !S.world[file]) {                 // the position and the map come with World (read once: it takes seconds)
      if (S.worldBusy?.[file]) return;
      (S.worldBusy ??= {})[file] = true;
      try { S.world[file] = await api('/api/world?file=' + encodeURIComponent(file)); } catch (e) { S.world[file] = {failed: e.code || 'request_failed'}; }
      delete S.worldBusy[file];
      if (S.slot === file && S.tab === 'teleport') { S.mainKey = ''; renderMain(); }
      return;
    }
    if (S.tab !== 'money' && S.tab !== 'trophies' && S.tab !== 'wardrobe' && S.tab !== 'garage' && S.tab !== 'teleport' && !S.detail[file]) {
      try { S.detail[file] = await api('/api/slot?file=' + encodeURIComponent(file)); } catch (e) { S.detail[file] = {failed: e.code || 'request_failed', featured: [], ammo: []}; }
      S.mainKey = ''; renderMain(); return;
    }
    if (S.tab === 'all' && !S.stats[file]) {
      try { S.stats[file] = await api('/api/stats?file=' + encodeURIComponent(file)); } catch (e) { S.stats[file] = {failed: e.code || 'request_failed'}; }
      S.mainKey = ''; renderMain(); return;
    }
    if (S.tab === 'data' && !S.sd[file]) {
      try { S.sd[file] = {sections: (await api('/api/savedata?file=' + encodeURIComponent(file))).sections, cur: null, node: null}; }
      catch (e) { S.sd[file] = {failed: e.code || 'request_failed'}; }
      S.mainKey = ''; renderMain(); return;
    }
    if (S.tab === 'world' && !S.world[file]) {
      try { S.world[file] = await api('/api/world?file=' + encodeURIComponent(file)); } catch (e) { S.world[file] = {failed: e.code || 'request_failed'}; }
      S.mainKey = ''; renderMain(); return;
    }
    if (S.tab === 'completion' && !S.comp[file]) {
      try { S.comp[file] = await api('/api/completion?file=' + encodeURIComponent(file)); } catch (e) { S.comp[file] = {failed: e.code || 'request_failed'}; }
      S.mainKey = ''; renderMain(); return;
    }
    if (S.tab === 'completion' && !S.comp[file].failed && !S.comp[file].again) {   // then the done lines a pick would still change (reapply.py)
      const C = S.comp[file];
      C.again = {};
      try { C.again = (await api('/api/completion/reapply?file=' + encodeURIComponent(file))).lines || {}; } catch (e) { C.again = {}; }
      if (S.slot === file && S.tab === 'completion' && Object.keys(C.again).length) { S.mainKey = ''; renderMain(); }
      return;
    }
    renderCounts();
  }

  function renderCounts() {
    const d = draftOf(S.slot);
    const n = {money: Object.keys(d.money).length, ammo: Object.keys(d.ammo).length + gunCount(d.guns) + consCount(d.missingAmmo), consumables: consCount(d.consumables), stats: 0, all: 0};
    const feat = new Set((S.detail[S.slot]?.featured || []).flatMap(f => f.entries.map(e => `${e.group}:${e.row}`)));
    const stunt = S.stuntKeys[S.slot] || new Set();
    n.completion = compCount(d.completion, S.slot); n.world = worldCount(d.world) - (d.world?.teleport ? 1 : 0); n.teleport = d.world?.teleport ? 1 : 0; n.data = Object.keys(d.raw || {}).length; n.wardrobe = wdCount(d.items) + rmCount(d.removeItems) + ofCount(d.outfits) + eqCount(d.equip) + oeCount(d.outfitEditor) + (d.fixVariants ? 1 : 0) + fiCount(d.fixInventory); n.garage = gaCount(d.garage);
    n.wardrobe += shCount(d.storyHair);                             // a story hairstyle (storyhair.py)
    for (const k of Object.keys(d.stats)) n[stunt.has(k) ? 'completion' : feat.has(k) ? 'stats' : 'all']++;
    for (const el of $$('[data-count]')) el.textContent = n[el.dataset.count] || '';
  }

  // ------------------------------------------------------------ send back
  // another user of the PS5 the saves are going to (state.users), or null for the account they came from
  const sendTarget = st => (st.users || []).find(u => u.id === S.sendTo && u.id !== String(st.user?.id || '').toLowerCase()) || null;
  function accountChoice(st) {
    const others = (st.users || []).filter(u => u.id !== String(st.user?.id || '').toLowerCase());
    if (!others.length) return '';
    const target = sendTarget(st);
    return `<div class="panel"><h2 class="h3">Send to another account on this PS5</h2>
      <p class="detail">The saves are signed for the account you pick, through GarlicSaves, before they go to the PS5. The account you downloaded from keeps its own saves.</p>
      <p class="note">Signing keeps each save’s encrypted image as it is, so Save Garage can check the size it declares for one copy only, not every save it signs.</p>
      <div class="saves" role="group" aria-label="Send to"><button class="save" data-act="sendto" data-user="" aria-pressed="${!target}"><span class="t" data-no-i18n>${esc(st.user?.name || '')}</span></button>${others.map(u => `
        <button class="save" data-act="sendto" data-user="${esc(u.id)}" aria-pressed="${target?.id === u.id}"><span class="t" data-no-i18n>${esc(u.name)}</span></button>`).join('')}</div></div>`;
  }

  function viewSend() {
    const st = S.state;
    const job = st.job || {};
    const target = sendTarget(st);
    const done = job.kind === 'upload' && job.stage === 'uploaded';
    const edited = (st.slots || []).filter(x => x.modified);
    const summary = edited.length ? `<div class="panel"><h2 class="h3">What’s being sent</h2><ul class="review" style="max-height:none">${edited.map(x => { const ch = sentChanges(x.changes);
      if (x.recovered && !ch.length) return `<li><span>${esc(missionName(x))}</span><span>your file from this computer</span></li>`;
      return ch.slice(0, 60).map(c => `<li><span>${esc(missionName(x))}: ${esc(changeLabel(c))}</span><span>${c.count > 1 ? `${nf.format(c.count)} changes` : c.from === '' || c.from == null ? esc(fmtChange(c.to)) : `${esc(fmtChange(c.from))} to ${esc(fmtChange(c.to))}`}</span></li>`).join('')
      + (ch.length > 60 ? `<li><span>${esc(missionName(x))}: and ${nf.format(ch.length - 60)} more changes</span><span></span></li>` : '') ||
      `<li><span>${esc(missionName(x))}</span><span>edited</span></li>`; }).join('')}</ul></div>` : '';
    const all = sortedSlots(st);
    const total = Math.max(st.fileCount || 0, all.length);
    const allList = all.length ? `<div class="panel"><h2 class="h3">All ${total} saves are sent back</h2>
      <p class="detail">Everything the PS5 had for ${esc(st.user?.name || 'this account')} in GTA VI goes back, not only the save you edited. Edited saves carry your changes. The others are sent exactly as downloaded.</p>
      <ul class="review" style="max-height:none">${all.map(x => `<li><span>${esc(label(x))}: ${esc(missionName(x))}</span><span>${x.modified ? 'edited' : 'unchanged'}</span></li>`).join('')}${total > all.length ? `<li><span>${total - all.length} other file${total - all.length > 1 ? 's' : ''}</span><span>unchanged</span></li>` : ''}</ul></div>` : '';
    if (job.kind === 'restore' && job.status === 'running')
      return `<section class="title-card"><h1>Undo all edits</h1></section>${jobBox('restore')}`;
    if (st.backupReady === false)             // the originals or the edited library don't match their hashes (pull request #34)
      return `<section class="title-card"><span class="chip">Step ${stepNo('send', st)}</span><h1>Send your save back</h1></section>
        <div class="stack"><div class="callout danger" role="alert">${esc(ERR.incomplete_backup)}</div>
          <div class="row"><button class="btn primary" data-act="go" data-view="download">${ic('download')}Download save</button>
            <button class="btn danger" data-act="restore" ${running() ? 'disabled' : ''}>${ic('restore')}Undo all edits</button></div>${jobBox('restore')}</div>`;
    if (done) {
      return `<section class="title-card"><span class="chip">Done</span><h1>Your save is back on the PS5</h1>
          <p>Start GTA VI and load the save you edited. Check the values in the game before you play on.</p></section>
        <div class="stack">
          ${supportCard()}
          <div class="panel stack"><h2 class="h3">If the save won’t load</h2>
            <ol class="how"><li><strong>Delete the GTA VI save on the PS5 again.</strong><span class="path">${PS5_DELETE}.</span></li>
              <li><strong>Click Put the originals back.</strong><span class="path">This swaps your untouched saves back in.</span></li>
              <li><strong>Send the save to the PS5 again from this page.</strong></li></ol>
            <div class="row"><button class="btn danger" data-act="restore" ${running() ? 'disabled' : ''}>${ic('restore')}Put the originals back</button>
              <button class="btn" data-act="go" data-view="edit">Edit more</button></div>
            <p class="note">Your backup is the original save, which Save Garage keeps on this computer. Don’t upload the edited save to PS Plus cloud storage as a backup for now: one player’s edited save wouldn’t download back from the cloud (CE-100028-1), while the original did.</p></div>
          ${jobBox('restore')}
        </div>`;
    }
    if (!st.readyToUpload && !target) {
      return `<section class="title-card"><span class="chip">Step ${stepNo('send', st)}</span><h1>Nothing to send yet</h1><p>Save some edits first. They’ll wait here until you send them.</p></section>
        <div class="stack"><div class="row"><button class="btn primary" data-act="go" data-view="edit">Edit a save</button></div>${accountChoice(st)}${jobBox('restore upload')}${stallSlot}</div>`;
    }
    return `
      <section class="title-card"><span class="chip">Step ${stepNo('send', st)}</span><h1>Send your save back</h1>
        <p>Your edits are encrypted and waiting. The PS5 won’t overwrite a save, so the old ones have to be deleted first. Every save of this account comes back, and the originals stay backed up on this computer.</p></section>
      <div class="stack">
        ${accountChoice(st)}
        ${summary || allList ? `<div class="send-lists">${summary}${allList}</div>` : ''}
        <ol class="how">
          <li><strong>Optional: back up the original save to PS Plus cloud storage first.</strong><span class="path">The save on the PS5 is still the original now, and Save Garage keeps it on this computer too. Don’t rely on a cloud copy of the edited save for now: one player’s edited save wouldn’t download back from the cloud (CE-100028-1), while the original did. Turn off auto-sync for GTA VI until you know the edited save works.</span></li>
          <li><strong>${target ? 'Switch the PS5 to that account and delete its GTA VI save.' : 'Delete the GTA VI save on the PS5.'}</strong><span class="path">${PS5_DELETE}, then pick Grand Theft Auto VI.</span>
            <label class="check"><input type="checkbox" data-act="deleted" ${S.deleted ? 'checked' : ''}><span>I deleted the GTA VI save on my PS5</span></label></li>
          <li><strong>Click Send save to PS5, then start the transfer on the PS5.</strong><span class="path">${PS5_TRANSFER}, then pick “Save Garage” and choose Start Transfer.</span></li>
          <li><strong>${NO_POWER}</strong><span class="path">${NO_POWER_WHY}</span></li>
        </ol>
        ${snapshotNote(st)}
        ${st.slots.some(slot => slot.recovered) ? '<div class="callout info">Saves that hold your file from this computer keep their own mission titles on the PS5.</div>' : ''}
        ${st.slots.some(slot => slot.modified && slot.cloudRisk) ? `<div class="callout cloud-risk">${esc(CLOUD_RISK)}</div>` : ''}
        <div class="opt"><label class="toggle small"><input type="checkbox" role="switch" data-ipv4-send aria-describedby="ipv4-help" ${S.ipv4 ? 'checked' : ''} ${running() ? 'disabled' : ''}><span class="track" aria-hidden="true"></span> Send over IPv4, the way older versions did</label> ${riskTag('experimental')}
          <p class="help" id="ipv4-help">Try this if the PS5 shows a network error right after you pick Save Garage. Some PS5s ask to get the save over IPv6, which some home networks block.</p></div>
        <div class="opt"><label class="toggle small"><input type="checkbox" role="switch" data-global-ipv6 aria-describedby="global-ipv6-help" ${S.globalIpv6 ? 'checked' : ''} ${running() ? 'disabled' : ''}><span class="track" aria-hidden="true"></span> Send over your main IPv6 address</label> ${riskTag('experimental')}
          <p class="help" id="global-ipv6-help">For a PS5 Pro that never opens the save connection (it reaches the native transfer screen but the send-back stalls). It points the PS5 at this computer’s main IPv6 address instead of its link-local one. Save Garage already switches to this on its own if the first tries don’t connect; this just forces it from the start.</p></div>
        <div class="opt"><label class="toggle small"><input type="checkbox" role="switch" data-overwrite-send aria-describedby="overwrite-help" ${S.overwrite ? 'checked' : ''} ${running() ? 'disabled' : ''}><span class="track" aria-hidden="true"></span> Try replacing without deleting the save on the PS5</label> ${riskTag('experimental')}
          <p class="help" id="overwrite-help">Stamps the current time on the outgoing save list and file headers, clears cloud auto-sync flags, and uses a fresh source console ID so the PS5 may replace the existing GTA VI save without deleting it first. Keep a backup first. If the PS5 still says there’s nothing to transfer, turn this off and delete the GTA VI save on the PS5 as usual.</p></div>
        <div class="row"><button class="btn primary" data-act="upload" ${(S.deleted || S.overwrite) && !running() ? '' : 'disabled'}>${ic('send', 1)}Send save to PS5</button>
          <button class="btn danger" data-act="restore" ${running() ? 'disabled' : ''}>${ic('restore')}Undo all edits</button></div>
        ${jobBox('upload restore')}${stallSlot}
      </div>`;
  }
  // under the job box: the network checklist when the upload sits at "PS5 connected" (renderStall). The slot stays in
  // the page as a live region, so a screen reader reads the checklist out when it appears.
  const stallSlot = '<div class="stall-slot" data-stall role="status"></div>';

  // ---- Credits (issue #36): the projects Save Garage is built on and the people who helped make it, then where the GTA VI
  // artwork and the weapon and vehicle pictures come from, and the licences of the fonts and icons. The art is not covered
  // by the GPL (see art/CREDITS.md and NOTICE). Who did what follows CREDITS.md, in the plain words HelloMoon-1 asked for
  // on #36; the issue and pull request numbers are in CREDITS.md and the README. Names stay as they are (data-no-i18n) and
  // each description is one text, so it translates whole.
  const CREDIT_ART = ['place-leonida-keys-1600.webp', 'place-mount-kalaga-1600.webp', 'texture-sunset-palms-1600.webp', 'extra-vice-city-sign-1600.webp',
    'texture-night-city-1600.webp', 'place-port-gellhorn-1600.webp', 'lucia-portrait-1200.webp', 'jason-portrait-1200.webp'];
  // [project, its GitHub repository, its author, what Save Garage uses from it, its licence]: GPL-3.0, as Save Garage is,
  // or MIT (gta6-ps5-to-victory, whose notice is in engine/xboxsave.py; gta6-hash-database, whose notice is in engine/garmentdata.py)
  const MADE = [
    ['gta6-save-editor', 'https://github.com/CoreyLyu76/gta6-save-editor', 'CoreyLyu76',
      'Save Garage started from it: the local service, the money editor and the GarlicSaves client.', 'GNU GPL v3'],
    ['GarlicTransfer', 'https://github.com/earthonion/GarlicTransfer', 'earthonion',
      'Save Garage uses its PS5 Data Transfer code and signs in to GarlicSaves the way it does.', 'GNU GPL v3'],
    ['GTA-VI-61-CheatCodes-Unlocker', 'https://github.com/Eizovoid/GTA-VI-61-CheatCodes-Unlocker', 'EizoVoid',
      'Save Garage unlocks the 61 story cheats with its list of where the save keeps each one.', 'GNU GPL v3'],
    ['gta6-ps5-to-victory', 'https://github.com/Noamb15/gta6-ps5-to-victory', 'Noamb15',
      'Save Garage reads and writes the game’s save container with code ported from it, for saves from an Xbox, VIctory and Whiplash.', 'MIT'],
    ['gta6-hash-database', 'https://github.com/NotHGM/gta6-hash-database', 'NotHGM',
      'The clothing data names garments by hashing over the game’s model file names it lists, and links each garment to its model.', 'MIT']];
  // [name, where to find them when it isn't GitHub, what they did]
  const PEOPLE = [
    ['bacedgod', '', 'the export for Garlic Manager on a jailbroken PS5, and the first Xbox save loaded on a PS5.'],
    ['HelloMoon-1', '', 'PS5 Pro send-back support, the PS5 menu names in every language, troubleshooting for players in China, safer send-backs, reusing a download, saves on this computer, the transfer diagnostic, the save-padding fix, and the plate and spot-picker ideas.'],
    ['ImNotTom', '', 'the PS5 Pro findings behind the send-back fix.'],
    ['LotteWS', '', 'the experimental Xbox cloud transfer on Windows: downloading GTA VI’s cloud saves from an Xbox and sending edited ones back, tested on an Xbox Series X.'],
    ['marczukmichal', '', 'the Outfit editor, Equip item by hash and the garment notes, seven StateName words (the tucked T-shirts among them) and the black surgical mask’s hash.'],
    ['NexusRisen', '', 'fixes for cash stats, edit ordering and GarlicSaves outages, and the plate idea.'],
    ['ShujiJaeger', '', 'the strength, cardio and focus levels and the capacity bars.'],
    ['slaysohard', '(on Discord)', 'the fully unlocked save used to research garages, clothing, properties, the bank tier and the full map.']];
  const outLink = (href, text) => `<a href="${esc(href)}" target="_blank" rel="noopener noreferrer">${esc(text)}</a>`;
  function viewCredits() {
    const pics = (kind, rows) => `<ul class="credit-list">${(rows || []).map(([name, file, page, by, pd]) => `<li><img src="art/${kind}/${esc(file)}" alt="" width="${kind === 'weapons' ? '192" height="96' : '320" height="180'}" loading="lazy" decoding="async">
      <a href="${esc(page)}" target="_blank" rel="noopener noreferrer" data-no-i18n>${esc(name)}</a><span class="by"><span data-no-i18n>${esc(by)}</span>${pd ? ', <em>public domain</em>' : ''}</span></li>`).join('')}</ul>`;
    const made = MADE.map(([name, repo, by, what, licence]) => `<li>
            <h3><a href="${esc(repo)}" target="_blank" rel="noopener noreferrer"><span data-no-i18n>${esc(name)}</span>${ic('external', 1)}</a></h3>
            <p class="made-by">${ic('user')} <span data-no-i18n>${esc(by)}</span> · <span data-no-i18n>${esc(licence)}</span></p>
            <p>${what}</p></li>`).join('');
    // the colon after each name comes from the stylesheet (.people .what::before), in the reader's own punctuation
    const people = PEOPLE.map(([name, where, what]) => `<li><b data-no-i18n>${esc(name)}</b>${where ? ` <span>${where}</span>` : ''}<span class="what">${what}</span></li>`).join('');
    return `
      <section class="title-card"><h1>Credits</h1>
        <p>Save Garage builds on the work of the projects and people below.</p>
        <p class="note">Come say hello in the Save Garage community: ${outLink('https://discord.gg/7EMQKtMX48', 'Join our Discord')}</p></section>
      <div class="credits">
        <section aria-labelledby="cr-code"><h2 id="cr-code">Built on</h2>
          <ul class="made">${made}</ul></section>
        <section aria-labelledby="cr-people"><h2 id="cr-people">Contributors</h2>
          <ul class="people">${people}</ul></section>
        <section aria-labelledby="cr-art"><h2 id="cr-art">GTA VI artwork</h2><p>From Rockstar Games’ GTA VI website, resized.</p>
          <ul class="src-links" data-no-i18n><li>${outLink('https://www.rockstargames.com/VI/media/artwork-wallpapers', 'rockstargames.com/VI/media/artwork-wallpapers')}</li>
            <li>${outLink('https://www.rockstargames.com/VI/media/screenshots', 'rockstargames.com/VI/media/screenshots')}</li></ul>
          <ul class="thumbs">${CREDIT_ART.map(f => `<li><img${f.includes('portrait') ? ' class="tall"' : ''} src="art/${f}" alt="" width="${f.includes('portrait') ? '900" height="1200' : '1600" height="900'}" loading="lazy" decoding="async"></li>`).join('')}</ul>
          <p class="note">GTA VI artwork © Rockstar Games. Save Garage is a fan-made tool, not made, approved or endorsed by Rockstar Games or Take-Two Interactive.</p></section>
        <section aria-labelledby="cr-pics"><h2 id="cr-pics">Weapons and vehicles</h2>
          <p>Pictures from GTA Wiki (gta.wiki), resized. They show GTA VI and are used as fair use: the wiki’s CC BY-NC-SA 3.0 licence covers its text, not these pictures. Each one links to its file page on the wiki and names who uploaded it.</p>
          <h3>Weapons</h3>${pics('weapons', ART.credits.weapons)}
          <h3>Vehicles</h3>${pics('vehicles', ART.credits.vehicles)}</section>
        <section aria-labelledby="cr-3d"><h2 id="cr-3d">3D models</h2>
          <p>View in 3D shows models from GTA VI Explorer (six.mics.dev) by Mic Scripts, a fan website about the game’s files. Save Garage bundles none of them: it asks the site for one model when you open it. The viewer uses three.js, MIT licence.</p>
          <ul class="src-links" data-no-i18n><li>${outLink('https://six.mics.dev', 'six.mics.dev')}</li><li>${outLink('vendor/three/LICENSE', 'three.js LICENSE')}</li></ul></section>
        <section aria-labelledby="cr-type"><h2 id="cr-type">Fonts and icons</h2>
          <p>Archivo and Onest, SIL Open Font License 1.1. Icons from Lucide, ISC licence, and the GitHub mark from Simple Icons, CC0. The wordmark, the app icon and the gun and ammo icons were drawn for Save Garage.</p>
          <ul class="src-links" data-no-i18n><li>${outLink('fonts/Archivo-OFL.txt', 'Archivo-OFL.txt')}</li><li>${outLink('fonts/Onest-OFL.txt', 'Onest-OFL.txt')}</li><li>${outLink('icons-LICENSE.txt', 'icons-LICENSE.txt')}</li></ul></section>
        <section aria-labelledby="cr-map"><h2 id="cr-map">Teleport map</h2>
          <p>The Teleport tab’s map and ground heights are derived from the game’s own files: its height map, water, roads and navigation mesh. Save Garage’s own tool turns them into small height grids and lines; the game files themselves aren’t included. The 3D map is drawn with three.js (version 170), MIT licence.</p>
          <ul class="src-links" data-no-i18n><li>${outLink('vendor/three/LICENSE', 'three.js LICENSE')}</li></ul></section>
        <div class="row"><button class="btn primary" data-act="go" data-view="back">Continue${ic('arrow-right', 1)}</button></div>
      </div>`;
  }

  // ---- Help (issue #31): answers for every step, built into the page, so they work offline and in every language (from
  // China, GitHub and savegarage.dev can't always be reached). The answers come from the README's Troubleshooting table,
  // the website guide's troubleshooting and FAQ, and docs/transfer-network.md. Each is a <details> with an id that the
  // Help links on errors (HELP_ERR) and the "PS5 connected" callout (renderStall) open. Each text is whole sentences, so
  // the page translates it.
  const para = (...texts) => texts.map(t => `<p>${t}</p>`).join('');
  const quote = t => `<q>${t}</q>`;                 // a message the page shows, word for word
  const howList = list => `<ol class="how">${list.map(([lead, more]) => `<li><strong>${lead}</strong>${more ? `<div class="path">${more}</div>` : ''}</li>`).join('')}</ol>`;
  // a command to copy: left to right in every language, never translated
  const codeBox = (id, label, text) => `<div class="codebox"><div class="codebox-head"><span data-no-i18n>${label}</span>
      <button class="btn small quiet" type="button" data-act="copy-code" data-code="${id}" aria-describedby="${id}">${ic('copy')}Copy</button></div>
    <pre id="${id}" dir="ltr" data-no-i18n>${esc(text)}</pre></div>`;
  // the firewall rule from docs/transfer-network.md, for an administrator PowerShell in the Windows download's folder
  const PS_RULE = "$program = (Resolve-Path -LiteralPath '.\\app\\python\\python.exe' -ErrorAction Stop).Path\n"
    + "New-NetFirewallRule -DisplayName 'Save Garage PS5 TCP 1004-1005' -Direction Inbound -Action Allow -Program $program -Profile Private -Protocol TCP -LocalPort 1004-1005 -RemoteAddress LocalSubnet";
  const PS_UNDO = "Remove-NetFirewallRule -DisplayName 'Save Garage PS5 TCP 1004-1005', 'Save Garage PS5 data TCP 1005' -ErrorAction SilentlyContinue";
  const LINUX_PORTS = 'sudo sysctl -w net.ipv4.ip_unprivileged_port_start=1004\nsudo sysctl -w net.ipv4.ip_unprivileged_port_start=1024';
  const osSteps = () => `<dl class="os-steps">${[['Windows', IPV6_HOW.win32], ['Mac', IPV6_HOW.darwin], ['Linux', IPV6_HOW.linux]]
    .map(([os, how]) => `<div><dt data-no-i18n>${os}</dt><dd>${how}</dd></div>`).join('')}</dl>`;
  // what to check when sending back fails with NW-102248-7 or NW-102264-5, or sits at "PS5 connected", in this order:
  // [the step, what Help says under it]. The callout under the job box lists the steps alone.
  const NW_CHECKS = [
    ['Update Save Garage.', para('Click Check for updates at the bottom of the page. An earlier update fixed NW-102248-7 on some consoles.')],
    ['Turn off any VPN or proxy on this computer, including the “TUN” and “system proxy” modes of proxy apps.',
      para('If you need it to reach GarlicSaves, set it to bypass the local network (LAN) instead.')],
    ['Keep the PS5 and this computer on the same home network, not guest Wi-Fi.',
      para('Check for guest Wi-Fi or client isolation. Connecting both to a phone’s hotspot is a quick test: if it works there, the router is the cause.')],
    ['Turn IPv6 on for the network adapter this computer uses.', osSteps()],
    ['On Windows, set the network to Private and allow Python through the firewall.',
      para('When Windows Firewall asks about Python, allow it on private networks. Or add this rule: open PowerShell as administrator in the Save Garage folder, the one with Start Save Garage.bat, and run:')
      + codeBox('ps-rule', 'PowerShell', PS_RULE) + para('To remove the rule later, run:') + codeBox('ps-undo', 'PowerShell', PS_UNDO)],
    ['If a security suite is installed, add an exception for Save Garage instead of turning it off.'],
    ['If it still fails, turn on Send over IPv4 on the Send back step and try again.',
      para('Some PS5s ask to get the save over IPv6, which some home networks block. This gives the PS5 the answer older versions gave, so the save comes over IPv4.')]];
  const AGAIN = 'Keep this page open. Search again on the PS5 and select Save Garage.';
  const AFTER_DELETE = `${PS5_DELETE}, then pick Grand Theft Auto VI.`;
  // [group, heading, icon, mirrored right to left, [[answer id, question, answer], ...]]
  const HELP = [
    ['connect', 'Connecting and pairing', 'console', 0, [
      ['not-found', 'Find my PS5 finds nothing', para('Check that the PS5 is on and that both devices are on the same home network, not a guest Wi-Fi network.',
        'Then type the PS5’s IP address instead. To find it on the PS5, open Settings, then Network, then Connection Status, then View Connection Status.',
        'When Windows Firewall asks about Python, allow it on private networks.')],
      ['not-listed', 'The PS5 doesn’t list Save Garage Pairing',
        para('Check that the PS5 and this computer are on the same network, and that your firewall allows TCP ports 1004 and 1005 and UDP port 1006 from the PS5.')],
      ['permission', 'Pairing or sending fails at once with a permission error',
        para('On Linux, ports below 1024 need permission. Allow them while you use Save Garage, and set them back afterwards:') + codeBox('linux-ports', 'Linux', LINUX_PORTS)],
      ['ports', quote('Ports 1004 to 1006 are already in use.'), para('Close any other save-transfer tool or another copy of Save Garage.')]]],
    ['signin', 'Signing in to GarlicSaves', 'sign-in', 1, [
      ['code-expired', quote('The code expired before the sign-in was approved.'),
        para('Click Sign in to GarlicSaves again for a new code, and enter it on GarlicSaves before the time shown runs out.')],
      ['refused', quote('GarlicSaves sign-in refused'),
        para('It may have been turned off, or it may have expired. Click Sign in again and approve Save Garage on GarlicSaves once more, then try again.')],
      ['offline', quote('Decryption service offline'), para('Check your internet connection, then try again. GarlicSaves may also be down for a while.')]]],
    ['download', 'Downloading', 'download', 0, [
      ['power', quote('The power-button wait timed out.'),
        para('Download again. When this page asks, hold the PS5 power button for about one second, then let go. It beeps after you let go. Holding it longer turns the PS5 off. You have about 5 minutes.')],
      ['key-busy', quote('GarlicSaves’ key service didn’t answer in time.'),
        para('The GarlicSaves consoles that work out the transfer keys were busy. Before the power prompt, Save Garage tries once more by itself. If that fails too, wait a minute and download again. Nothing is wrong with your PS5 or Save Garage.')],
      ['limited', quote('GarlicSaves is getting too many requests right now, so it is briefly limiting them.'),
        para('GarlicSaves takes only so many requests a minute from each sign-in. Before the power prompt, Save Garage waits as long as GarlicSaves asks, about a minute, and tries once more by itself. If that is limited too, wait a minute and try again. Nothing is wrong with your PS5 or Save Garage.')],
      ['no-answer', quote('The PS5 didn’t answer.'), para('Go back to the PS5 home screen, make sure no other tool is using Data Transfer, and try again.')],
      ['unreadable', 'Some saves couldn’t be read',
        para('GarlicSaves now and then sends back a damaged copy of a save. Save Garage asks for it again twice. Saves that are still damaged are left out. They stay on the PS5 as they are, and you can edit the other saves as usual. Downloading again later may help.')]]],
    ['edit', 'Editing', 'gauge', 0, [
      ['not-in-game', 'My edits don’t show when the game starts',
        para('Each save keeps its own values, and the game starts on the Autosave: it’s the one Continue loads. An edit to another save doesn’t show there.',
          'Load the save you edited in the game, or copy your edits to the Autosave:')
        + howList([['Click Copy to other saves in the bar at the bottom of the page.'], ['Tick the saves you want, or click Pick all, then click Copy edits.'], ['Save them all in one go.']])
        + para('Each edit goes to the same thing in each save, up to what that save allows.')],
      ['cheats', 'How do I use the cheats?',
        para('On the Completion tab, open Cheats and click Unlock all 62 cheats. Then save your edits and send the save back. The list there shows each cheat’s buttons, and an option lets you use them before the story ends.',
          'To use a cheat, press up on the D-pad to take out the phone, then hold L1 and R1 and press its buttons.',
          'Using a cheat in the game turns off trophies and saving for the rest of that session.')],
      ['zero', 'A balance of 0 can’t be edited', para('The game doesn’t store an empty balance. Get a little money in the game, save, and download again.')],
      ['ammo', 'An ammo type isn’t listed', para('Only ammo a character is carrying is listed. Pick some up in the game, save, and download again.')],
      ['spend', 'Money I added can’t be spent, or the game nearly freezes when it pays',
        para('Older versions, and the experimental option on the Money tab, put money past the bank’s own boxes in extra stacks. The game may not let you spend them, and thousands of stacks make it nearly freeze whenever it pays. On the Money tab, click Make it spendable: it sets the bank to what its own boxes hold and empties the stacks.')]]],
    ['send', 'Sending back', 'send', 1, [
      ['nw', 'Sending back fails with NW-102248-7, NW-102264-5 or NW-102265-6, or stops after “PS5 connected”',
        para('This is nearly always caused by the network on this computer or at home. Check these, in this order:') + howList(NW_CHECKS)
        + para('Running Save Garage as administrator isn’t needed. Only adding the firewall rule needs an administrator PowerShell.', AGAIN)],
      ['ipv6', quote('This transfer needs IPv6 on the local network.'),
        para('Some PS5 consoles fetch the save over IPv6, even when everything else uses IPv4. The page names the network adapter this computer uses for the PS5 and says how to turn IPv6 on for it. Nothing needs to change on the router.', AGAIN)],
      ['nothing', 'The PS5 says there’s nothing to transfer, or stops before any file arrives',
        para('The PS5 still has a GTA VI save, so it has nothing to receive. Delete the save on the PS5, then open Data Transfer again.') + `<p class="path">${AFTER_DELETE}</p>`
        + para('If PS Plus auto-sync is on for GTA VI, it can put the save back from cloud storage after you delete it. Turn off auto-sync for GTA VI until you know the edited save works.',
          'The Japan-only PS5 Digital Edition 日本語専用 can also refuse a send-back for another reason. It asks for a detail of your account, which Save Garage reads from the PS5 during a download. Download once, even if no GTA VI save is found, then send back again.')],
      ['no-power', 'The PS5 asks me to press the power button on the other PS5',
        para(NO_POWER + ' ' + NO_POWER_WHY,
          'When you send a save back, your PS5 receives it, and the other console is Save Garage. Only a download needs your PS5’s power button, because then your PS5 is the one sending. This page tells you when.',
          'If you pressed it, turn the PS5 on again, open Data Transfer and pick Save Garage again. If this page no longer waits for the PS5, click Send save to PS5 first.')],
      ['user-data', 'The PS5 asks what to transfer', para('Pick user data. It’s the right option for sending your saves back.')],
      ['wont-load', 'If the save won’t load',
        howList([['Delete the GTA VI save on the PS5 again.', AFTER_DELETE], ['On the Send back step, click Put the originals back.', 'This swaps your untouched saves back in.'], ['Send the saves to the PS5 again.']])
        + para('Then try fewer edits, starting with ones labelled Tested on PS5.')]]],
    ['updates', 'Updates', 'refresh', 0, [
      ['update', 'How do I update Save Garage?',
        para('With Update automatically on, Save Garage checks for a new version when it starts and every 6 hours, and downloads it in the background. When one is out, it shows what’s new, and Update and restart installs it straight away. Later asks again the next time you start Save Garage, and Skip this version waits for the one after.',
          'With Update automatically off, it checks only when you click Check for updates, and downloads a new version only when you click Update and restart. Every update is signed by the maintainer and checked before it installs. Updates never touch your saves, your backups or your sign-in.',
          'The version button at the top of the page shows the version you have and checks for updates.')
        + `<div class="row"><button class="btn small" type="button" data-act="update-check">${ic('refresh')}Check for updates</button></div>`],
      ['update-failed', 'The bottom of the page says “Update failed”',
        para('Nothing changed, and Save Garage stays on the version you have. A download that didn’t finish or failed a check is tried again at the next check, or when you click Check for updates. The file update/update.log in the data folder says what happened.')],
      ['github', quote('Couldn’t reach GitHub to check for updates.'),
        para('Save Garage keeps working on the version you have. It checks again when it starts and every 6 hours, or when you click Check for updates.')]]],
    // 1.37.0: tips, through the Support dialog (its links open the website; Help itself links out only to the guide)
    ['privacy', 'Privacy', 'lock', 0, [
      ['models3d', 'View in 3D: where do the models come from?',
        () => para('The 3D buttons in Wardrobe and gear and in the Garage show a model of the item or vehicle. The models come from GTA VI Explorer (six.mics.dev), a fan website about the game’s files. None is bundled with Save Garage.')
          + m3dSettingsHtml()]]],
    ['support', 'Supporting Save Garage', 'heart', 0, [
      ['tips', 'How can I support Save Garage?',
        para('Save Garage is free and made in spare time. Tips keep it going: fixes after GTA VI updates, new features and testing on a PS5.',
          'To leave a tip, click Support at the top of the page or the button below. Each choice opens savegarage.dev in your browser.')
        + `<div class="row"><button class="btn small" type="button" data-act="support" aria-haspopup="dialog">${ic('heart')}Support Save Garage</button></div>`
        + para('Tipping is up to you, and every feature stays free. Reporting a problem or telling a friend about Save Garage helps too.')]]]];

  // Usage view (owner tool, not linked anywhere): open #usage in the address bar. Shows how the decryption service is
  // answering and, when a personal worker is set, how often it has stepped in. Reads state only; no controls.
  function viewUsage() {
    const st = S.state || {};
    const gh = st.garlicHealth, fo = st.failover;
    const GSTATE = {ok: 'answering normally', slow: 'slow', busy: 'busy / overloaded', limited: 'rate-limiting this sign-in'};
    const gline = !gh ? 'No recent activity yet.'
      : gh.state === 'limited' ? `Rate-limiting this sign-in${gh.minutes ? ` for about ${gh.minutes} min` : ''}.`
      : `${GSTATE[gh.state] || gh.state}${gh.seconds != null ? ` — last ${gh.kind === 'keys' ? 'keys' : 'job'} took ${gh.seconds}s` : ''}.`;
    const foBlock = !fo ? `<p class="detail">No personal worker is set on this install, so the decryption service does everything.</p>`
      : `<div class="panel"><h2 class="h3">Your worker</h2>
          <dl class="kv"><dt>Worker</dt><dd data-no-i18n>${esc(fo.host || 'set')}</dd>
            <dt>Keys it has served</dt><dd>${nf.format(fo.localKeys || 0)}</dd>
            <dt>Decryption service now</dt><dd>${esc(gline)}</dd></dl>
          <p class="detail">Your worker answers key requests only when the decryption service is rate-limiting, busy or too slow. Everything else still goes to the service.</p></div>`;
    return `<section class="title-card"><span class="chip">Usage</span><h1>Service and failover</h1>
        <p>How the decryption service is answering this computer right now. Timings only — nothing about a save or an account.</p></section>
      <div class="stack">
        <div class="panel"><h2 class="h3">Decryption service</h2><p data-no-i18n>${esc(gline)}</p></div>
        ${foBlock}
        <div class="row"><button class="btn" data-act="go" data-view="connect">Back</button></div>
      </div>`;
  }

  function viewHelp() {
    m3dLoad();
    const toc = HELP.map(([g, name, icon, flip]) => `<li><a href="#help-${g}">${ic(icon, flip)}<span>${name}</span></a></li>`).join('');
    const groups = HELP.map(([g, name, icon, flip, list]) => `
        <section class="help-group" id="help-${g}" aria-labelledby="help-${g}-h">
          <h2 id="help-${g}-h" tabindex="-1"><span class="porthole" aria-hidden="true">${ic(icon, flip)}</span>${name}</h2>
          <div class="qa-list">${list.map(([id, q, a]) => `
            <details class="qa" id="help-${id}" data-keep="help-${id}" ${S.keep['help-' + id] ? 'open' : ''}><summary><span class="qa-q">${q}</span>${ic('chevron-down')}</summary>
              <div class="qa-a">${typeof a === 'function' ? a() : a}</div></details>`).join('')}</div>
        </section>`).join('');
    return `
      <section class="title-card"><h1>Help</h1>
        <p>Find the message or the problem you see. When a step fails, Show details lists what happened.</p></section>
      <div class="help">
        <nav class="help-toc" aria-label="Help"><ol>${toc}</ol></nav>
        <div class="help-groups">${groups}
          <p class="note help-more">More answers are on the Save Garage website: <a href="https://savegarage.dev/guide#troubleshooting" target="_blank" rel="noopener noreferrer" data-no-i18n>savegarage.dev</a></p>
          <div class="row"><button class="btn primary" data-act="go" data-view="back">Continue${ic('arrow-right', 1)}</button></div>
        </div>
      </div>`;
  }

  // a Help link: the Help view at a group, with one answer open; text: "Help" on an error, "More help" in a callout
  // a job's error message. A rate limit GarlicSaves announced for longer than a minute or so (it can ask for an hour,
  // issue #49) says how long, from the time the engine worked out (error.until), counting down as the page renders.
  const LIMIT_CODES = ['key_rate_limited', 'garlic_rate_limited'];
  function errMessage(e) {
    const code = e?.code || 'internal';
    const left = LIMIT_CODES.includes(code) && e.until ? Math.ceil((e.until * 1000 - Date.now()) / 60000) : 0;
    if (left > 1) return `GarlicSaves is limiting requests from your sign-in for about ${left} minutes. Try again after that. Nothing is wrong with your PS5 or Save Garage.`;
    return ERR[code] || ERR.internal;
  }
  const helpLink = (group, entry, text = 'Help') => `<button class="link help-link" type="button" data-act="go" data-view="help" data-help="${group}"${entry ? ` data-entry="${entry}"` : ''}>${ic('help', 1)}${text}</button>`;
  // the Help an error has: [group, answer], by its code (a permission error on Linux has its own)
  const HELP_ERR = {
    console_not_found: ['connect', 'not-found'], pair_failed: ['connect', 'not-listed'], port_in_use: ['connect', 'ports'],
    garlic_unreachable: ['signin', 'offline'], garlic_unavailable: ['signin', 'offline'], key_disabled: ['signin', 'refused'], garlic_key_disabled: ['signin', 'refused'],
    power_timeout: ['download', 'power'], key_timeout: ['download', 'key-busy'], key_rate_limited: ['download', 'limited'], garlic_rate_limited: ['download', 'limited'],
    console_timeout: ['download', 'no-answer'], decrypt_bad: ['download', 'unreadable'], decrypt_failed: ['download', 'unreadable'], download_failed: ['download'], upload_failed: ['send', 'nw']};
  const errHelp = (code, perm) => { const t = perm ? ['connect', 'permission'] : HELP_ERR[code]; return t ? `<div class="row">${helpLink(...t)}</div>` : ''; };
  // the Help view's group, with the answer open, scrolled to and focused
  function helpGo(group, entry) {
    const d = entry && document.getElementById('help-' + entry), sec = document.getElementById('help-' + group);
    if (d) d.open = true;
    const to = d || sec;
    if (!to) return;
    to.scrollIntoView({block: 'start', behavior: motionOK() ? 'smooth' : 'auto'});
    (d ? d.querySelector('summary') : sec.querySelector('h2')).focus({preventScroll: true});
  }

  // ---- Support Save Garage (1.37.0). Save Garage is free; a player it helped can leave a tip on savegarage.dev/support,
  // the page that holds the payment links, so they can change there without an update. The
  // page makes no request of its own for any of this: it only shows links, which open in the player's browser
  // (target=_blank: both desktop apps hand those to the system browser). The Support pill in the masthead, the footer link
  // and the Help answer open the Support dialog; the Done screen after a send-back shows a quiet card; and after a
  // send-back this page saw succeed, the dialog asks, not while a job runs. It keeps a little in this browser's
  // localStorage, as the language is kept (save-garage-support: {"since": first seen, "asked": the version last seen}).
  const SUPPORT_URL = 'https://savegarage.dev/support';
  const TIPS = [1, 5, 10];                         // the website’s ?a= amounts, in pounds: "£5" in every language
  const SUPPORT_KEY = 'save-garage-support';
  const SUPPORT_WAIT = 3800;                       // after a send-back: the "Save delivered" moment (2.6 s), then a breath
  // what it remembers, or null where this browser keeps nothing (then it never asks)
  const prefs = () => { try { return JSON.parse(localStorage.getItem(SUPPORT_KEY) || '{}') || {}; } catch { return null; } };
  const savePrefs = p => { try { localStorage.setItem(SUPPORT_KEY, JSON.stringify(p)); } catch { /* private mode */ } };
  // the first run: the browser session that first opened Save Garage here (a reload keeps it, in sessionStorage). A
  // language picked here before (i18n.js keeps it under save-garage-language) means it isn't new here.
  const FIRST_RUN = (() => {
    try {
      if (sessionStorage.getItem(SUPPORT_KEY + '-first-run')) return true;
      const p = prefs();
      if (!p) return true;
      if (p.since) return false;
      savePrefs({...p, since: Date.now()});
      if (localStorage.getItem('save-garage-language')) return false;
      sessionStorage.setItem(SUPPORT_KEY + '-first-run', '1');
      return true;
    } catch { return true; }
  })();
  // ... and a Save Garage that has just installed an update ran here before
  const firstRun = () => FIRST_RUN && !S.state?.update?.installed;
  // the dialog may ask whenever this browser keeps its settings (it only comes up after a send-back this page saw succeed)
  const supportMay = () => !!prefs();
  // the player has seen it in this version (opened Support, or followed a tip link), so the dialog won't ask in it
  const supportSeen = () => { const v = S.state?.version, p = prefs(); if (v && p && p.asked !== v) savePrefs({...p, asked: v}); };

  const heartMark = `<span class="porthole heart" aria-hidden="true">${ic('heart')}</span>`;
  const LINK_OUT = 'target="_blank" rel="noopener noreferrer"';   // a new window: the player's browser
  // the tip choices, each a link to the website: £1, £5 and £10, and another amount (id: the label's)
  const tipChoices = id => `<div class="tip-pick"><p class="tip-label" id="${id}">Leave a tip</p>
      <div class="tips" role="group" aria-labelledby="${id}">${TIPS.map(a => `<a class="btn small tip" href="${SUPPORT_URL}?a=${a}" ${LINK_OUT} data-act="tip" data-value="${a}"><span data-no-i18n>£${a}</span></a>`).join('')}<a class="btn small tip" href="${SUPPORT_URL}" ${LINK_OUT} data-act="tip" data-value="other">Another amount</a></div>
      <p class="note">Each choice opens savegarage.dev in your browser.</p></div>`;
  const SUPPORT_LEAD = 'Save Garage is free and made in spare time. Tips keep it going: fixes after GTA VI updates, new features and testing on a PS5.';
  // the Done screen's card, under the success message: quiet (no primary button, nothing lit), and it blocks nothing
  const supportCard = () => `<section class="panel support-card" aria-labelledby="support-card-h">
      <div class="support-head">${heartMark}<div class="support-text"><h2 class="h3" id="support-card-h">Support Save Garage</h2>
        <p class="detail">Save Garage is free and made in spare time. If it helped, a tip keeps it going.</p></div></div>
      ${tipChoices('tip-label-card')}</section>`;
  // the dialog's content: 'panel', the tip choices (from the pill, the footer and Help), or 'ask', the once-per-version
  // question after a send-back, whose Support Save Garage turns it into the panel. data-first: where the keyboard starts
  // ("Not now" when it asks, so a stray Enter only closes it)
  function supportBody(mode) {
    const head = `<div class="support-head">${heartMark}<h2 id="support-title" tabindex="-1"${mode === 'panel' ? ' data-first' : ''}>Support Save Garage</h2></div>
        <p class="support-lead" id="support-lead">${SUPPORT_LEAD}</p>`;
    if (mode === 'ask') return `<div class="dialog-box">
        <p class="support-done">${ic('check-circle')}<span>Your save is back on the PS5</span></p>${head}
        <div class="dialog-actions"><button class="btn primary" type="button" data-act="support-open">${ic('heart')}Support Save Garage</button>
          <button class="btn" type="button" data-act="support-later" data-first>Not now</button></div></div>`;
    return `<div class="dialog-box">${head}${tipChoices('tip-label-dialog')}
        <div class="dialog-actions"><button class="btn" type="button" data-act="support-close">Close</button></div></div>`;
  }
  // the dialog is in the page only while it is open (a <dialog> at the end of <body>), so nothing of it is left closed
  let supportDlg = null;
  let supportFrom = null;                          // what opened it: the keyboard goes back there when it closes
  const supportFocus = () => supportDlg?.querySelector('[data-first]')?.focus();
  const supportClose = () => supportDlg?.close();
  function openSupport(mode, from) {
    if (supportDlg) { if (mode === 'panel') supportPanel(); return; }
    supportFrom = from || (document.activeElement !== document.body ? document.activeElement : null);
    const d = supportDlg = document.createElement('dialog');
    d.className = 'dialog'; d.id = 'support'; d.dataset.mode = mode;
    d.setAttribute('aria-labelledby', 'support-title');
    d.setAttribute('aria-describedby', 'support-lead');
    d.innerHTML = supportBody(mode);
    // however it closes (Close, Not now, Escape, a click outside it, a tip link): gone, and the keyboard back where it was
    d.addEventListener('close', () => {
      const back = supportFrom;
      supportFrom = null; supportDlg = null;
      d.remove();
      if (back?.isConnected) back.focus({preventScroll: true});
    });
    d.addEventListener('click', e => { if (e.target === d && mode !== 'ask') d.close(); });   // the backdrop closes it, except the send-back ask, so a tap outside doesn't miss it
    // Tab and Shift+Tab go round the dialog's controls, never out of it
    d.addEventListener('keydown', e => {
      if (e.key !== 'Tab') return;
      const stops = $$('a[href], button:not(:disabled)', d);
      if (!stops.length) return;
      const i = stops.indexOf(document.activeElement);
      if (e.shiftKey && i <= 0) { e.preventDefault(); stops[stops.length - 1].focus(); }
      else if (!e.shiftKey && i === stops.length - 1) { e.preventDefault(); stops[0].focus(); }
    });
    document.body.append(d);
    d.showModal();                                 // modal: the page under it is inert
    supportFocus();
    if (mode === 'panel') supportSeen();
  }
  function supportPanel() {
    const d = supportDlg;
    if (!d) return;
    d.dataset.mode = 'panel';
    d.innerHTML = supportBody('panel');
    supportFocus();
    supportSeen();
  }
  // a send-back this page saw succeed: ask a few seconds on, once the "Save delivered" moment has gone, if it may
  function supportSoon() {
    clearTimeout(supportSoon.t);
    if (supportMay()) supportSoon.t = setTimeout(supportAsk, SUPPORT_WAIT);
  }

  // Enlarged picture preview (vehicles and weapons): native modal <dialog> matching Support's keyboard/backdrop behavior
  let lightboxDlg = null, lightboxFrom = null;
  function openLightbox(info, from) {
    if (!info?.src) return;
    if (lightboxDlg) lightboxDlg.close();
    lightboxFrom = from || (document.activeElement !== document.body ? document.activeElement : null);
    const kind = info.kind === 'weapon' ? 'weapon' : info.kind === 'outfit' ? 'outfit' : 'vehicle';
    const d = lightboxDlg = document.createElement('dialog');
    d.className = `dialog lightbox lightbox--${kind}`;
    d.setAttribute('aria-labelledby', 'lb-title');
    d.innerHTML = `<div class="dialog-box lightbox-box">
      <div class="lightbox-head">
        <div class="lightbox-txt"><h2 id="lb-title" tabindex="-1" data-no-i18n>${esc(info.title || '')}</h2>${info.sub ? `<p class="lightbox-sub">${esc(info.sub)}</p>` : ''}</div>
        <button type="button" class="btn small quiet" data-act="lightbox-close">Close</button>
      </div>
      <div class="lightbox-stage"><img src="${esc(info.src)}" alt="${esc(info.title || '')}" decoding="async"></div>
    </div>`;
    d.addEventListener('close', () => {
      const back = lightboxFrom;
      lightboxFrom = null; lightboxDlg = null;
      d.remove();
      if (back?.isConnected) back.focus({preventScroll: true});
    });
    d.addEventListener('click', e => { if (e.target === d) d.close(); });
    d.addEventListener('keydown', e => {
      if (e.key !== 'Tab') return;
      const stops = $$('button:not(:disabled)', d);
      if (!stops.length) return;
      const i = stops.indexOf(document.activeElement);
      if (e.shiftKey && i <= 0) { e.preventDefault(); stops[stops.length - 1].focus(); }
      else if (!e.shiftKey && i === stops.length - 1) { e.preventDefault(); stops[0].focus(); }
    });
    document.body.append(d);
    d.showModal();
    d.querySelector('[data-act="lightbox-close"]')?.focus();
  }
  function supportAsk() {
    // only from the Done screen (its card is there), never while a job runs or another dialog is open
    if (!supportMay() || running() || supportDlg || !main.querySelector('.support-card')) return;
    if (!$('#passed').hidden) { supportSoon.t = setTimeout(supportAsk, 400); return; }
    savePrefs({...prefs(), asked: S.state.version});
    openSupport('ask');
  }

  // ---- The update prompt (1.49.0). When Save Garage finds a newer version (the engine checks at start-up and every 6
  // hours while Update automatically is on, and when asked), this dialog says so once per page: the version, its release
  // notes and what to do. Update and restart gets the version ready (POST /api/update/install: the engine downloads it
  // and makes the same signature and checksum checks as ever, even with automatic updates off, because the user chose
  // it) and then starts Save Garage again to install it, as Restart now does. Later puts it off until Save Garage is
  // started again (this browser session: sessionStorage); Skip this version (config.json skipVersion) stops it coming
  // up, downloading or installing on its own until a newer one is out. A copy that can't update itself (a source checkout,
  // a folder it can't write, a version that needs a new runtime) offers the release page instead. The masthead's version
  // pill and the footer open it at any time. Never in the savegarage.dev demo (window.SG_DEMO, and no state.update).
  // The notes are GitHub's release text as plain text (GET /api/update/notes): shown through mdBlocks, which escapes
  // everything and keeps a few markdown forms; only https links become links, and they open in the browser.
  const UPD_LATER = 'save-garage-update-later';       // sessionStorage: the version Later put off
  const updLater = () => { try { return sessionStorage.getItem(UPD_LATER); } catch { return null; } };
  const UPD_WHY_NOT = {
    checkout: 'This copy runs from source code, so it doesn’t update itself. Download the new version from the release page.',
    read_only: 'Save Garage can’t write to its own folder here, so it can’t update itself. Download the new version from the release page.',
    not_desktop: 'This copy serves other devices on your network, so it doesn’t update itself. Download the new version from the release page.',
    runtime: 'This version needs a newer Python than the one this copy came with, so it has to be downloaded by hand. Download it from the release page.',
    final: 'This version didn’t start on this computer, so Save Garage went back to the version you have. Download it from the release page to install it by hand.',
    other: 'This copy can’t update itself. Download the new version from the release page.'};
  const safeUrl = u => { try { const x = new URL(u); return x.protocol === 'https:' && !x.username && !x.password; } catch { return false; } };
  // inline markdown: **bold**, `code`, [text](https://...) and bare https addresses. Escaped piece by piece.
  function mdInline(t) {
    const re = /\*\*(.+?)\*\*|`([^`]+)`|\[([^\]]+)\]\(([^()\s]+)\)|(https:\/\/[^\s<>()"']*[^\s<>()"'.,;:!?])/g;
    let out = '', i = 0, m;
    while ((m = re.exec(t))) {
      out += esc(t.slice(i, m.index));
      i = re.lastIndex;
      if (m[1] != null) out += `<strong>${mdInline(m[1])}</strong>`;
      else if (m[2] != null) out += `<code>${esc(m[2])}</code>`;
      else if (m[3] != null) out += safeUrl(m[4]) ? `<a href="${esc(m[4])}" ${LINK_OUT}>${esc(m[3])}</a>` : esc(m[3]);
      else out += safeUrl(m[5]) ? `<a href="${esc(m[5])}" ${LINK_OUT}>${esc(m[5])}</a>` : esc(m[5]);
    }
    return out + esc(t.slice(i));
  }
  // block markdown: headings, paragraphs, bullet and numbered lists (one level of nesting) and quotes as paragraphs;
  // rules are dropped and anything else is text
  function mdBlocks(text) {
    const out = [];
    let para = [], list = null;
    const endPara = () => { if (para.length) out.push(`<p>${mdInline(para.join(' '))}</p>`); para = []; };
    const endList = () => {
      if (list) out.push(`<ul>${list.map(it => `<li>${mdInline(it.text)}${it.sub.length ? `<ul>${it.sub.map(x => `<li>${mdInline(x)}</li>`).join('')}</ul>` : ''}</li>`).join('')}</ul>`);
      list = null;
    };
    for (const raw of String(text || '').slice(0, 20000).split('\n')) {
      const line = raw.replace(/\t/g, '    ').trimEnd();
      let m;
      if (!line.trim()) { endPara(); continue; }
      if (/^\s{0,3}([-*_])(\s*\1){2,}$/.test(line)) { endPara(); endList(); continue; }
      if ((m = /^\s{0,3}#{1,6}\s+(.*?)(\s+#+)?$/.exec(line))) { endPara(); endList(); out.push(`<h3>${mdInline(m[1])}</h3>`); continue; }
      if ((m = /^(\s*)(?:[-*+]|\d{1,3}[.)])\s+(.*)$/.exec(line))) {
        endPara();
        list ||= [];
        if (m[1].length >= 2 && list.length) list[list.length - 1].sub.push(m[2]);
        else list.push({text: m[2], sub: []});
        continue;
      }
      if (list && /^\s{2,}\S/.test(line)) {                // a list item that goes on over another line
        const it = list[list.length - 1];
        if (it.sub.length) it.sub[it.sub.length - 1] += ' ' + line.trim(); else it.text += ' ' + line.trim();
        continue;
      }
      endList();
      para.push(line.trim().replace(/^>\s?/, ''));
    }
    endPara(); endList();
    return out.join('');
  }
  // the notes for the prompt: the first sentence as its headline (the rest of that paragraph says how to install, which
  // the prompt does), and the rest without the Downloads section
  function updNotesParts(text) {
    const lines = String(text || '').split('\n');
    let lead = '', i = 0;
    while (i < lines.length && !lines[i].trim()) i++;
    if (i < lines.length && !/^\s*(#|[-*+]\s|\d{1,3}[.)]\s|>)/.test(lines[i])) {
      const start = i;
      while (i < lines.length && lines[i].trim() && !/^\s*#/.test(lines[i])) i++;
      lead = lines.slice(start, i).map(l => l.trim()).join(' ');
      lead = (/^(.+?[.!?])(?=\s+[A-Z*“"'(]|$)/.exec(lead) || [, lead])[1];
      if (lead.length > 320) lead = lead.slice(0, 320).replace(/\s+\S*$/, '') + '…';
    }
    const rest = [];
    let skip = 0;                                         // inside the Downloads section: its heading's level
    for (const l of lines.slice(i)) {
      const h = /^\s{0,3}(#{1,6})\s+(.*)$/.exec(l);
      if (h && skip && h[1].length <= skip) skip = 0;
      if (h && /^downloads?\b/i.test(h[2].replace(/[*_`]/g, '').trim())) { skip = h[1].length; continue; }
      if (!skip) rest.push(l);
    }
    return {lead, body: rest.join('\n').trim()};
  }

  let updDlg = null, updFrom = null, updNotes = null, updNotesFor = null, updOnItsOwn = false;
  // what the prompt shows for state.update u
  function updMode(u) {
    if (S.restarting || u.restarting) return 'restarting';
    if (u.status === 'checking') return 'checking';
    if (u.status === 'downloading') return 'downloading';
    if (u.action === 'restart') return 'ready';
    if (u.action === 'install') return u.status === 'failed' ? 'failed' : 'available';
    if (u.action === 'download') return 'manual';
    if (u.status === 'check_failed') return 'check_failed';
    return 'current';
  }
  const updIsNew = u => ['install', 'restart', 'download'].includes(u?.action);
  function updChecked(u) {
    if (!u.checked) return '';
    const min = Math.max(0, Math.round((Date.now() / 1000 - u.checked) / 60));
    return min < 1 ? 'Checked just now.' : min < 2 ? 'Checked a minute ago.' : min < 90 ? `Checked ${min} minutes ago.` : `Checked ${Math.round(min / 60)} hours ago.`;
  }
  function updHead(u, mode) {
    const icon = {current: 'check-circle', check_failed: 'danger', failed: 'danger'}[mode] || 'refresh';
    const isNew = !['current', 'checking', 'check_failed'].includes(mode);
    const title = mode === 'current' ? 'Save Garage is up to date' : mode === 'checking' ? 'Checking for updates…'
      : mode === 'check_failed' ? 'Couldn’t check for updates' : mode === 'restarting' ? `Installing Save Garage ${u.latest || ''}`.trim()
      : `Save Garage ${u.latest} is out`;
    const sub = mode === 'current' ? `You have version ${u.current}. ${updChecked(u)}`.trim() : `You have version ${u.current}.`;
    return `<div class="upd-head${isNew ? ' is-new' : ''}${mode === 'current' ? ' is-ok' : ''}"><span class="porthole" aria-hidden="true">${ic(icon)}</span>
        <div class="upd-title"><h2 id="upd-title" tabindex="-1">${esc(title)}</h2><p class="upd-sub" id="upd-sub">${esc(sub)}</p></div></div>`;
  }
  function updNotesHtml(u, mode) {
    if (['current', 'checking', 'check_failed'].includes(mode)) return '';
    const link = typeof u.notes === 'string' && u.notes.startsWith(RELEASES + '/') ? u.notes : RELEASES;
    const all = `<a class="upd-all" href="${esc(link)}" ${LINK_OUT}>${ic('external', 1)}Full release notes on GitHub</a>`;
    const n = updNotes && updNotes.version === u.latest ? updNotes : null;
    if (!n) return `<p class="note">${updNotesFor === u.latest ? 'The release notes are on GitHub.' : 'Loading the release notes…'} ${all}</p>`;
    const {lead, body} = updNotesParts(n.notes);
    return `${lead ? `<p class="upd-lead" dir="auto" data-no-i18n>${mdInline(lead)}</p>` : ''}
      ${body ? `<div class="upd-notes" role="region" tabindex="0" aria-label="What’s new in ${esc(u.latest)}"><div dir="auto" data-no-i18n>${mdBlocks(body)}</div></div>` : ''}
      <p class="upd-links">${all}</p>`;
  }
  function updLive(u, mode) {
    const pct = u.total > 0 && u.progress >= 0 ? Math.min(100, Math.floor(100 * u.progress / u.total)) : null;
    const want = S.updWant && S.updWant === u.latest;
    const busy = running();
    const later = `<button class="btn" type="button" data-act="update-later">Later</button>`;
    const skip = `<button class="btn quiet upd-skip" type="button" data-act="update-skip">Skip this version</button>`;
    const close = `<button class="btn" type="button" data-act="update-close">Close</button>`;
    const go = (text, primary = true) => `<button class="btn${primary ? ' primary' : ''}" type="button" data-act="update-go"${busy && mode === 'ready' ? ' disabled' : ''}>${ic('refresh')}${text}</button>`;
    let status = '', actions = '';
    if (S.updErr) status = `<div class="callout danger" role="alert">${esc(ERR[S.updErr] || ERR.internal)}</div>`;
    if (mode === 'restarting') {
      status = `<div class="upd-progress"><p class="upd-step">Restarting Save Garage. This page comes back by itself.</p><div class="bar"><span></span></div></div>`;
    } else if (mode === 'downloading') {
      const verify = u.phase === 'verify';
      status = `<div class="upd-progress"><p class="upd-step">${verify ? 'Checking the download against the signed checksums…' : 'Downloading…'}${!verify && pct != null ? `<span class="pct" data-no-i18n>${pct}%</span>` : ''}</p>
          <div class="bar${!verify && pct != null ? ' fixed' : ''}"${!verify && pct != null ? ` role="progressbar" aria-label="Download" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${pct}"` : ''}><span${!verify && pct != null ? ` style="width:${Math.max(3, pct)}%"` : ''}></span></div>
          ${want ? `<p class="note">${busy ? 'Save Garage restarts once it is ready and the current task has finished.' : 'Save Garage restarts by itself once it is ready.'}</p>` : ''}</div>`;
      actions = (want ? '' : go('Update and restart')) + later + skip;
    } else if (mode === 'ready') {
      status = `<p class="upd-ok">${ic('check-circle')}<span>Downloaded and checked. It installs when Save Garage starts again.</span></p>`
        + (busy ? `<p class="note">${want ? 'Save Garage restarts once the current task has finished.' : 'Wait for the current task to finish to restart.'}</p>` : '');
      actions = go('Update and restart') + later + skip;
    } else if (mode === 'failed') {
      status ||= `<div class="callout danger" role="alert">The update didn’t install: ${esc(UPD_WHY[u.error] || UPD_WHY.internal)}. Save Garage stays on ${esc(u.current)}.</div>`;
      actions = go('Try again') + later + skip;
    } else if (mode === 'available') {
      actions = go('Update and restart') + later + skip;
    } else if (mode === 'manual') {
      const why = u.error === 'runtime' ? 'runtime' : u.status === 'failed' ? 'final' : UPD_WHY_NOT[u.why] ? u.why : 'other';
      const link = typeof u.notes === 'string' && u.notes.startsWith(RELEASES + '/') ? u.notes : RELEASES;
      status = `<p class="upd-why">${UPD_WHY_NOT[why]}</p>`;
      actions = `<a class="btn primary" href="${esc(link)}" ${LINK_OUT} data-act="update-page">${ic('external', 1)}Open the download page</a>` + later + skip;
    } else if (mode === 'checking') {
      status = `<div class="upd-progress"><div class="bar"><span></span></div></div>`;
      actions = close;
    } else if (mode === 'check_failed') {
      status = `<p class="upd-why">Save Garage couldn’t reach GitHub. It keeps working on the version you have.</p>`;
      actions = `<button class="btn primary" type="button" data-act="update-check">Try again</button>` + close;
    } else {
      actions = `<button class="btn" type="button" data-act="update-check">${ic('refresh')}Check again</button>` + close;
    }
    return `<div class="upd-state">${status}</div>${actions ? `<div class="dialog-actions">${actions}</div>` : ''}`;
  }
  function updFoot(u, mode) {
    const auto = S.updAuto ?? u.auto;
    return mode === 'restarting' ? '' : `
        ${u.mode === 'install' ? `<label class="toggle small"><input type="checkbox" role="switch" data-act="update-auto" ${auto ? 'checked' : ''}><span class="track" aria-hidden="true"></span> Update automatically</label>` : ''}
        <p class="upd-safe">${ic('lock')}<span>Every update is signed by the maintainer and checked before it installs. Your saves, backups and sign-in are never touched.</span></p>`;
  }
  // the parts of the open dialog, each drawn again only when it changes (the notes keep their scroll, the keyboard its place)
  function updRender() {
    const d = updDlg, u = S.state?.update;
    if (!d || !u) return;
    const mode = updMode(u);
    if (u.latest && updIsNew(u) && updNotesFor !== u.latest) updLoadNotes(u.latest);
    const parts = {head: updHead(u, mode), notes: updNotesHtml(u, mode), live: updLive(u, mode), foot: updFoot(u, mode)};
    const focused = d.contains(document.activeElement) ? document.activeElement.dataset?.act || (document.activeElement.id === 'upd-title' ? '#title' : null) : null;
    let redrawn = false;
    for (const [k, html] of Object.entries(parts)) {
      const el = d.querySelector(`[data-upd="${k}"]`);
      if (el.dataset.html === html) continue;
      el.innerHTML = html; el.dataset.html = html; el.hidden = !html; redrawn = true;
    }
    // for screen readers: each new step once (the progress itself is not read out every second)
    const say = {checking: 'Checking for updates…', current: 'Save Garage is up to date', check_failed: 'Couldn’t check for updates',
      downloading: u.phase === 'verify' ? 'Checking the download against the signed checksums…' : 'Downloading…',
      ready: 'Downloaded and checked. It installs when Save Garage starts again.', restarting: 'Restarting Save Garage. This page comes back by itself.'}[mode] || '';
    const sr = d.querySelector('.upd-say');
    if (sr.dataset.said !== say) { sr.dataset.said = say; sr.textContent = say; }
    d.dataset.mode = mode;
    if (redrawn && focused && !d.contains(document.activeElement)) {
      (focused === '#title' ? d.querySelector('#upd-title') : d.querySelector(`[data-act="${focused}"]:not(:disabled)`) || d.querySelector('#upd-title'))?.focus({preventScroll: true});
    }
  }
  function updLoadNotes(v) {
    updNotesFor = v;
    api('/api/update/notes').then(n => { if (n && n.version === v) updNotes = n; }).catch(() => {}).finally(() => updRender());
  }
  // onItsOwn: the prompt came up by itself (a new version); closing it then counts as Later
  function openUpdate(onItsOwn, from) {
    if (updDlg) { updRender(); return; }
    if (!S.state?.update) return;
    updOnItsOwn = !!onItsOwn; S.updErr = null;
    updFrom = from || (document.activeElement !== document.body ? document.activeElement : null);
    const d = updDlg = document.createElement('dialog');
    d.className = 'dialog upd-dlg'; d.id = 'update-dlg';
    d.setAttribute('aria-labelledby', 'upd-title');
    d.setAttribute('aria-describedby', 'upd-sub');
    // the parts: the version, the notes, what is happening with what to do (kept in view while the notes scroll past),
    // and the setting and the reassurance
    d.innerHTML = `<div class="dialog-box"><div data-upd="head"></div><div class="upd-body" data-upd="notes"></div><div class="upd-now" data-upd="live"></div><div class="upd-foot" data-upd="foot"></div><p class="vh upd-say" aria-live="polite"></p></div>`;
    d.addEventListener('close', () => {
      const u = S.state?.update, back = updFrom;
      if (updOnItsOwn && u && updIsNew(u) && !S.updWant && !S.restarting) { try { sessionStorage.setItem(UPD_LATER, u.latest); } catch { /* private mode */ } }
      updFrom = null; updDlg = null; S.updErr = null;
      d.remove();
      if (back?.isConnected) back.focus({preventScroll: true});
    });
    d.addEventListener('cancel', e => { if (S.restarting) e.preventDefault(); });   // Escape closes it, except while it restarts
    d.addEventListener('click', e => { if (e.target === d && !S.restarting) d.close(); });
    d.addEventListener('keydown', e => {                  // Tab and Shift+Tab go round the dialog's controls
      if (e.key !== 'Tab') return;
      const stops = $$('a[href], button:not(:disabled), input:not(:disabled), [tabindex="0"]', d).filter(x => !x.closest('[hidden]'));
      if (!stops.length) return;
      const i = stops.indexOf(document.activeElement);
      if (e.shiftKey && i <= 0) { e.preventDefault(); stops[stops.length - 1].focus(); }
      else if (!e.shiftKey && i === stops.length - 1) { e.preventDefault(); stops[0].focus(); }
    });
    document.body.append(d);
    updRender();
    d.showModal();
    d.querySelector('#upd-title')?.focus();
  }
  // the prompt by itself: a newer version this page hasn't shown yet, not skipped, not put off, and nothing else going on
  function updMaybePrompt(u) {
    if (window.SG_DEMO || updDlg || !updIsNew(u) || !u.latest || u.skip === u.latest) return;
    if (S.updPrompted === u.latest || updLater() === u.latest || S.restarting || u.restarting) return;
    if (running() || $('dialog[open]') || !S.state?.version) return;
    S.updPrompted = u.latest;
    openUpdate(true);
  }
  // Update and restart (and Try again): restart when it is staged, else have the engine get it ready first
  function updGo() {
    const u = S.state?.update;
    if (!u) return;
    const unsaved = (S.state?.slots || []).some(x => editCount(draftOf(x.file), x.file) && dirty(x));
    if (unsaved && !S.updAsked && !confirm(T('Restart Save Garage now? Edits you haven’t saved here are lost.'))) return;
    S.updAsked = true; S.updErr = null; S.updWant = u.latest;
    if (u.action === 'restart' && u.canRestart && !running()) { updRestart(); return; }
    if (u.action === 'restart') { updRender(); return; }   // after the task: onState restarts it
    api('/api/update/install', {}).then(next => { if (S.state) S.state.update = next; })
      .catch(e => { S.updErr = e.code || 'internal'; S.updWant = null; })
      .finally(() => { renderUpdate(); updRender(); });
  }
  function updRestart() {
    const from = S.state?.version, host = S.state?.console?.host || null;
    api('/api/update/restart', {}).then(() => { S.updWant = null; S.restartDrafts = {sig: S.sig, drafts: S.drafts, slot: S.slot}; S.restarting = {from, host, down: false, at: Date.now()}; renderUpdate(); renderStatus(); })
      .catch(e => { S.updErr = e.code || 'internal'; S.updWant = null; toast(ERR[e.code] || ERR.internal); updRender(); });
  }
  // each state: a version the user chose to install restarts as soon as it is staged and no task runs
  function updFollow(u) {
    if (!u || !S.updWant) return;
    if (u.latest !== S.updWant || u.status === 'failed' || u.action === 'download' || u.status === 'current') { if (u.status !== 'checking') S.updWant = null; return; }
    if (u.action === 'restart' && u.canRestart && !running() && !S.restarting && !u.restarting) { S.updWant = null; updRestart(); }
  }

  const changeLabel = c => c.label || ({bank: 'Bank account', pending: 'BuckMe pending', savings: 'Family Savings', stash: 'Bed stash', cash: 'Cash'})[c.kind] || c.kind;
  // a saved save's changes (slot.changes) as the Send back step lists them: the engine names each cheat it unlocked
  // ("Cheat unlocked: Drunk", docs/API.md), up to 62 lines, so those are one line with their count
  const CHEAT_LINES = [['Cheat unlocked: ', 'Cheats unlocked'], ['Cheat tracker completed: ', 'Cheat trackers completed']];
  function sentChanges(list) {
    const out = [], group = {};
    for (const c of list || []) {
      const name = CHEAT_LINES.find(([pre]) => String(c.label || '').startsWith(pre))?.[1];
      if (!name) out.push(c);
      else if (group[name]) { group[name].count += c.count || 1; group[name].label = name; }
      else out.push(group[name] = {...c, count: c.count || 1});
    }
    return out;
  }
  const fmtChange = v => typeof v === 'boolean' ? (v ? 'yes' : 'no') : typeof v === 'number' ? (Number.isInteger(v) ? nf.format(v) : nf2.format(v)) : String(v);

  // ------------------------------------------------------------ job box
  // a PS5 asked for IPv6 data (issue #7) and the adapter carrying its connection has no link-local IPv6 address
  // (job.hint from upload_network_hint, PR #14): how to turn it on, for the computer's system. The upload keeps
  // waiting, so the player can turn IPv6 on and pick Save Garage on the PS5 again.
  function uploadNetworkHelp(hint) {
    if (hint?.code === 'ipv6_data_unreached') {
      return `<div class="callout ipv6" role="status"><strong>The PS5 connected, but the IPv6 data connection has not reached TCP port 1005.</strong>
        <div>Use the same home network on both devices. Check for guest Wi-Fi or client isolation.</div>
        ${hint.platform === 'win32' ? '<div>On Windows, see app/docs/transfer-network.md for the private-network firewall repair.</div>' : ''}
        <div>Keep this page open. Search again on the PS5 and select Save Garage.</div>
        <div class="row">${helpLink('send', 'nw', 'More help')}</div></div>`;
    }
    if (hint?.code !== 'local_ipv6') return '';
    const steps = IPV6_HOW[hint.platform] || IPV6_HOW.linux;
    return `<div class="callout ipv6" role="status"><div><strong>This transfer needs IPv6 on the local network.</strong>
      ${hint.adapter ? `<div><span>Network adapter</span>: <b data-no-i18n>${esc(hint.adapter)}</b></div>` : ''}
      <div>${esc(steps)}</div><div>Keep this page open. Search again on the PS5 and select Save Garage.</div>
      <div class="row">${helpLink('send', 'ipv6', 'More help')}</div></div></div>`;
  }

  // the upload has sat at "PS5 connected" for about a minute (trackStall): the PS5 has most likely shown NW-102248-7 or
  // NW-102264-5, which the network on this computer or at home nearly always causes. The checklist goes once the
  // transfer moves on.
  const STALL_MS = 60000;
  function renderStall() {
    const on = !!S.stall && Date.now() - S.stall.since >= STALL_MS;
    const html = on ? `<div class="callout stall"><strong>The PS5 connected, but the transfer hasn’t started.</strong>
        <div>${NO_POWER} ${NO_POWER_WHY}</div>
        <div>If the PS5 shows NW-102248-7 or NW-102264-5, check these, in this order:</div>
        <ol>${NW_CHECKS.map(([lead]) => `<li>${lead}</li>`).join('')}</ol>
        <div>${AGAIN}</div>
        <div class="row">${helpLink('send', 'nw', 'More help')}</div></div>` : '';
    for (const box of $$('[data-stall]')) if (box.dataset.html !== html) { box.innerHTML = html; box.dataset.html = html; }
  }

  function renderJob() {
    const st = S.state;
    if (!st) return;
    const job = st.job || {};
    for (const box of $$('[data-job]')) {
      const kinds = box.dataset.job.split(' ');
      const err = S.localError;
      let html = '';
      if (err) {
        html = `<div class="job err"><div class="stage">${esc(ERR[err.code] || ERR.internal)}</div>${err.detail ? `<div class="detail">${esc(err.detail)}</div>` : ''}${signinFix(err.code, kinds[0])}${errHelp(err.code)}</div>`;
      } else if (kinds.includes(job.kind) && job.status !== 'idle') {
        const stage = STAGE[job.stage] || job.stage || '';
        if (job.status === 'running') {
          const p = job.progress;
          const pct = p && p.total ? Math.round(100 * p.files / p.total) : null;
          html = `<div class="job"><div class="stage">${esc(stage)}</div>
            ${p ? `<div class="detail">${p.total ? `File ${p.files} of ${p.total}` : `${p.files} files so far`}</div>` : ''}
            ${job.stage === 'key_rate_wait' && job.wait != null ? `<div class="detail">Trying again in ${esc(job.wait)} s</div>` : ''}
            <div class="bar ${pct != null ? 'fixed' : ''}"><span ${pct != null ? `style="width:${pct}%"` : ''}></span></div>
            ${stageList(job)}
            ${job.needPower ? `<div class="power"><svg viewBox="0 0 48 48" aria-hidden="true"><path d="M15 12a16 16 0 1 0 18 0"/><line x1="24" y1="5" x2="24" y2="22"/></svg>
              <div><strong>Hold the PS5 power button for about one second</strong>Then let go. The PS5 beeps and restarts into transfer mode. Holding it longer turns the PS5 off. You have about 5 minutes.</div></div>` : ''}
            ${job.stage === 'choose_account' && job.accounts ? `<div class="accounts"><strong>Which account’s save do you want to edit?</strong>
              <div class="row">${job.accounts.map(a => `<button class="btn primary" data-act="choose-account" data-owner="${esc(a.id)}">${ic('user')}<span data-no-i18n>${esc(a.name)}</span></button>`).join('')}</div>
              <div class="detail">These accounts each have a GTA VI save on this PS5.</div></div>` : ''}
            ${job.kind === 'upload' && ['waiting_console', 'console_connected'].includes(job.stage) ? `<div class="callout"><strong>${NO_POWER}</strong>
              <div>${NO_POWER_WHY}</div><div class="row">${helpLink('send', 'no-power', 'More help')}</div></div>` : ''}
            ${uploadNetworkHelp(job.hint)}
            ${backupNote(job)}
            ${job.kind === 'upload' && job.keyBusy ? `<div class="callout"><div>GarlicSaves’ key service is slow or busy right now, so the PS5 may give up and show NW-102254-4. Nothing is wrong with your PS5 or Save Garage.</div>
              <div>Keep this page open, wait a few minutes, then pick Save Garage on the PS5 again. Show details lists each try.</div></div>` : ''}
            ${['upload_no_files_yet', 'upload_no_files_unsupported', 'upload_overwrite_rejected'].includes(job.hint) ? `<div class="callout"><div>${
              job.hint === 'upload_overwrite_rejected'
                ? 'The PS5 read the save list and stopped without taking the save, likely because the existing GTA VI save is still on the PS5. Turn off the experimental replace option, delete the GTA VI save on the PS5, and try again.'
                : 'The PS5 stopped before any file arrived. If it’s still transferring, wait. Otherwise start Data Transfer again.'
            }</div>
              ${job.hint === 'upload_no_files_unsupported' ? '<div>The PS5 requested information this version could not supply. Show details lists the request.</div>' : ''}
              <div class="row">${helpLink('send', 'nothing', 'More help')}</div></div>` : ''}
            ${['waiting_receipts', 'waiting_console', 'pair_waiting_console', 'connecting', 'key_retry', 'key_rate_wait', 'need_power', 'choose_account'].includes(job.stage) ? '<div class="row"><button class="link" data-act="cancel">Cancel</button></div>' : ''}
            ${logBlock(job)}</div>`;
        } else if (job.status === 'error') {
          const code = job.error?.code || 'internal';
          const detail = job.error?.detail || '';
          const perm = /PermissionError/.test(detail);
          html = `<div class="job err"><div class="stage">${esc(errMessage(job.error))}</div>
            ${perm ? '<div class="detail">This computer isn’t allowed to use ports 1004 to 1006. On Linux, run sudo sysctl -w net.ipv4.ip_unprivileged_port_start=1004 in a terminal, then try again.</div>' : ''}
            ${detail && !perm ? `<div class="detail">${esc(detail)}</div>` : ''}${signinFix(code, job.kind)}${errHelp(code, perm)}${logBlock(job)}</div>`;
        } else if (job.status === 'done') {
          html = `<div class="job ok"><div class="stage">${esc(stage)}</div>${backupNote(job)}</div>`;
        }
      }
      if (box.dataset.html !== html) {           // only real changes: the page translates what it shows, and keeps focus
        const open = box.querySelector('details')?.open;
        box.innerHTML = html; box.dataset.html = html;
        if (open && box.querySelector('details')) box.querySelector('details').open = true;
      }
    }
    renderStall();
  }

  // for an error a sign-in fixes: GarlicSaves refused the sign-in (Sign in again), or there is none yet; kind: the job's
  // kind or the step's job box, to come back to that step once signed in
  function signinFix(code, kind) {
    if (!S.state?.garlic) return '';
    const back = SIGNIN_BACK[kind] || '';
    if (['key_disabled', 'garlic_key_disabled'].includes(code)) return `<div class="row"><button class="btn small primary" data-act="signin" data-back="${back}">${ic('sign-in', 1)}Sign in again</button></div>`;
    if (code === 'not_signed_in') return `<div class="row"><button class="btn small primary" data-act="signin" data-back="${back}">${ic('sign-in', 1)}Sign in to GarlicSaves</button></div>`;
    return '';
  }

  // the stages a job goes through, using the job's own stage names: done, current, to come
  const STAGES = {pair: ['pair_waiting_console', 'pair_reading', 'paired'], download: ['connecting', 'need_power', 'reading_list', 'downloading', 'decrypting', 'ready'],
    patch: ['patching', 'encrypting', 'importing', 'ready_to_upload'], upload: ['preparing', 'waiting_console', 'console_connected', 'transferring', 'uploaded'],
    recover: ['recover_check', 'encrypting', 'importing', 'ready_to_upload'],
    'enc-open': ['enc_decrypting', 'enc_checking', 'enc_opened'], 'enc-export': ['enc_preparing', 'encrypting', 'enc_checking', 'enc_exported']};
  // waiting_receipts: the PS5 closed its side before the last files were confirmed, still part of sending (PR #32)
  const STAGE_AT = {key_retry: 'connecting', key_rate_wait: 'connecting', choose_account: 'reading_list', resigning: 'preparing', resign_check: 'preparing',
    waiting_receipts: 'transferring'};
  function stageList(job) {
    const list = STAGES[job.kind], at = list ? list.indexOf(STAGE_AT[job.stage] || job.stage) : -1;
    if (at < 0) return '';
    return `<ol class="stages">${list.map((k, i) => `<li${i < at ? ' class="done"' : i === at ? ' aria-current="step"' : ''}>${esc(STAGE[k])}</li>`).join('')}</ol>`;
  }

  // a step Save Garage's backup service did because GarlicSaves couldn't (state.job.backup); Show details names it
  const backupNote = job => (job.backup || []).length ? `<div class="callout backup-used"><div>GarlicSaves couldn’t do a step of this job in time, so Save Garage’s backup service at savegarage.dev did it. The save was processed in memory there and not stored.</div></div>` : '';
  // tabindex: a long log scrolls inside its box, so the keyboard can scroll it too
  const logBlock = job => (job.log || []).length ? `<details class="log"><summary>Show details</summary><pre tabindex="0">${esc(job.log.map(l => l.m).join('\n'))}</pre></details>` : '';

  // ------------------------------------------------------------ pending bar
  // ---- copying one save's edits to others (issue #27): the server matches each edit to the same thing in each save
  const otherSlots = (st, s) => (st.slots || []).filter(x => x.file !== s.file);
  const dirtySlots = st => (st.slots || []).filter(x => S.drafts[x.file] && dirty(x) && editCount(draftOf(x.file), x.file));
  const copyButton = st => (st.slots || []).length > 1 ? ` <button class="btn" data-act="copy-open" aria-expanded="${S.copyOpen}">${ic('copy')}Copy to other saves</button>` : '';
  // one job for every save with edits not saved yet; on a save already saved it names the others
  function saveAllButton(st, busy) {
    const list = dirtySlots(st), k = list.length, here = list.some(x => x.file === S.slot), others = k - (here ? 1 : 0);
    const text = here ? (k > 1 ? `Save edits to all ${k} saves` : '') : others === 1 ? 'Save edits to the other save' : others > 1 ? `Save edits to the other ${others} saves` : '';
    return text ? ` <button class="btn" data-act="save-all" ${busy ? 'disabled' : ''}>${busy && !here && st.job.kind === 'patch' ? 'Saving…' : text}</button>` : '';
  }
  function copyPanel(st, s) {
    const rows = otherSlots(st, s).map(x => `<label class="copy-to"><input type="checkbox" data-copy-to="${esc(x.file)}" ${S.copyTo[x.file] ? 'checked' : ''}>
        <span class="k">${label(x)}</span> <span data-no-i18n>${esc(missionName(x))}</span></label>`).join('');
    return `<div class="copy-panel"><p><strong>Copy this save’s edits to:</strong> Each edit goes to the same thing in the other save: the bank, an ammo type, a stat or a World setting. Anything a save doesn’t have is left out. Garage cars go to the first free spot of each save. Plate changes stay with this save, and so do Equip item by hash and Outfit editor changes (they depend on what each save holds; the Outfit editor’s “Copy to another save” does that one slot at a time).</p>
      <div class="copy-list">${rows}</div>
      <div class="row"><button class="btn small" data-act="copy-all">Pick all</button><button class="btn small quiet" data-act="copy-cancel">Cancel</button>
        <button class="btn" data-act="copy-run" ${S.copyBusy ? 'disabled aria-busy="true"' : ''}>${ic(S.copyBusy ? 'spinner' : 'copy')}${S.copyBusy ? 'Copying…' : 'Copy edits'}</button></div></div>`;
  }
  // the copied edits join what that save already has; the same field takes the copied value
  function mergeDraft(file, e) {
    const slot = slotOf(file);
    if (slot) seedDraft(slot);
    const d = draftOf(file);
    d.stacksOn = d.stacksOn || {}; d.repairOn = d.repairOn || {};
    for (const c of e.money || []) {
      const k = `${c.inv}:${c.idx}`;
      d.money[k] = c;
      if (c.stacks) d.stacksOn[k] = true;
      if (c.repair) d.repairOn[k] = true;
    }
    for (const c of e.ammo || []) d.ammo[`${c.inv}:${c.idx}`] = c;
    for (const c of e.stats || []) d.stats[`${c.group}:${c.row}`] = c;
    for (const [k, v] of Object.entries(e.world || {})) {
      if ((k === 'levels' || k === 'growth') && v && typeof v === 'object') {
        const cur = d.world[k] || {};
        for (const [who, c] of Object.entries(v)) cur[who] = {...(cur[who] || {}), ...c};
        d.world[k] = cur;
      } else if ((k === 'lucia' || k === 'jason') && v && typeof v === 'object') d.world[k] = {...(d.world[k] || {}), ...v};
      else d.world[k] = v;
    }
    d.completion = {...(d.completion || {}), ...(e.completion || {})};
    for (const [mode, src] of [['verified', e.guns], ['experimental', e.guns?.experimental], ['copy', e.guns?.copy]]) {
      for (const who of ['lucia', 'jason']) {
        const ids = src?.[who];
        if (!Array.isArray(ids) || !ids.length) continue;
        setGunPick(d, mode, who, [...new Set([...gunModeList(d.guns, mode, who), ...ids])]);
        for (const other of ['verified', 'experimental', 'copy']) {
          if (other !== mode) setGunPick(d, other, who, gunModeList(d.guns, other, who).filter(x => !ids.includes(x)));
        }
      }
    }
    for (const k of ARMORY) if (armoryOn(e.guns, k)) setArmory(d, k, true);
    d.items ||= {};
    for (const p of e.items?.add || []) d.items[wdKey(p.owner, p.item, p.gun)] = p;
    d.consumables ||= {};
    for (const [who, ids] of Object.entries(e.consumables || {})) if (Array.isArray(ids)) d.consumables[who] = [...new Set([...(d.consumables[who] || []), ...ids])];
    d.missingAmmo ||= {};
    for (const [who, ids] of Object.entries(e.missingAmmo || {})) if (Array.isArray(ids)) d.missingAmmo[who] = [...new Set([...(d.missingAmmo[who] || []), ...ids])];
    d.outfits ||= {};
    for (const [who, v] of Object.entries(e.outfits || {})) {         // merge the added outfits, cleared slots and places, either shape
      const inc = ofWho(v), cur = ofWho(d.outfits[who]);
      const add = [...new Set([...cur.add, ...inc.add])], clear = [...new Set([...cur.clear, ...inc.clear])], place = {...cur.place, ...inc.place};
      if (add.length || clear.length) d.outfits[who] = ofShape({add, clear, place});
    }
    if (e.garage) { gaMerge(d, e.garage); if (S.garage[file] && !S.garage[file].failed && !S.garage[file].problem) gaTidy(file); }
  }

  function renderPending() {
    if (xboxUI() && window.SGXboxFlow.getStep() !== 'edit') { pendingEl.hidden = true; $('#passed').hidden = true; return; }
    const st = S.state;
    const s = slotOf(S.slot);
    if (!st || viewFor(st) !== 'edit' || !s) { hideBar(false); return; }
    const d = draftOf(s.file);
    const n = editCount(d, s.file);
    const isDirty = dirty(s);
    main.querySelector('[data-act="local-return"]')?.classList.toggle('primary', !isDirty);     // the bar's Save edits is the one then
    const busy = running();
    main.querySelector('[data-act="attach-local"]')?.classList.toggle('primary', !n && !s.modified);
    if (!n && !s.modified) { hideBar(true); return; }
    const w = d.world || {}, now = S.world[s.file], P = now?.player, F = now?.fog;
    const who = k => P?.characters?.find(x => x.key === k);
    const worldList = [w.time && {label: 'Time of day', value: now ? `${two(now.clock.hour)}:${two(now.clock.minute)}` : '', newValue: `${two(w.time.hour)}:${two(w.time.minute)}`},
      w.health != null && {label: 'Health', value: now ? now.health : '', newValue: w.health},
      w.armour && {label: 'Armour', value: now ? now.armour : '', newValue: 'full'},
      w.fog && {label: 'Map regions uncovered', value: F ? F.regions : '', newValue: F ? F.regions + F.missing - (w.fog.leave && !F.namedRegions?.find(r => r.key === w.fog.leave)?.revealed ? 1 + (F.namedRegions.find(r => r.key === w.fog.leave).keptCovered || 0) : 0) : 'all known'},
      w.fog && F?.visited != null && {label: 'Named regions visited', value: F.visited, newValue: F.visited + F.visitedMissing - (w.fog.leave ? 1 : 0)},
      w.fog?.leave && {label: 'Region left for the game', value: '', newValue: F?.namedRegions?.find(r => r.key === w.fog.leave)?.name || w.fog.leave},
      w.teleport && {label: 'Load-in position', value: now?.teleport?.position ? xyz(now.teleport.position) : '',
        newValue: w.teleport.custom ? xyz({x: w.teleport.custom.x, y: w.teleport.custom.y, z: w.teleport.custom.z + (now?.teleport?.lift ?? 1)})
          : w.teleport.marker ? (r => r ? xyz(r) : `${nf2.format(w.teleport.marker.x)}, ${nf2.format(w.teleport.marker.y)}`)(S.tpx?.[s.file]?.mode === 'marker' && S.tpx[s.file].res)
          : (x => x ? tpFull(x) : w.teleport.spot)(now?.teleport?.spots?.find(x => x.id === w.teleport.spot))},
      ...['lucia', 'jason'].flatMap(k => {
        const e = w[k], c = who(k), name = c?.name || (k === 'lucia' ? 'Lucia' : 'Jason');
        return !e ? [] : [e.meter && {label: `Special meter (${name})`, value: c?.meter ?? '', newValue: P?.meterFull ?? 100},
          e.skills != null && {label: `Skills (${name})`, value: c?.skills ? Math.min(...c.skills) : '', newValue: e.skills},
          e.profile != null && {label: `Criminal profile (${name})`, value: c?.profile ?? '', newValue: e.profile},
          e.vest && {label: `Vest (${name})`, value: c?.vest?.armour ?? '', newValue: P?.vestArmour ?? 150},
          e.wearVest && {label: `Wear the vest (${name})`, value: '', newValue: 'on'},
          e.removeVest && {label: `Remove body armour (${name})`, value: c?.vest?.vests ?? '', newValue: 'removed'}];
      }),
      ...Object.entries(w.levels || {}).flatMap(([k, ch]) => {
        const c = now?.levels?.characters?.find(x => x.key === k), name = c?.name || (k === 'lucia' ? 'Lucia' : 'Jason');
        return Object.entries(ch || {}).map(([a, v]) => ({label: LEVEL_REVIEW[a] ? LEVEL_REVIEW[a](name) : a, value: c?.levels?.[a] ? c.levels[a].value + 1 : '', newValue: v + 1}));
      }),
      ...Object.entries(w.growth || {}).flatMap(([k, ch]) => {
        const c = now?.growth?.characters?.find(x => x.key === k), name = c?.name || (k === 'lucia' ? 'Lucia' : 'Jason');
        return Object.entries(ch || {}).map(([q, v]) => ({label: `${CAPACITY_REVIEW[q] || q} (${name})`, value: c?.capacities?.[q]?.value ?? '', newValue: v}));
      }),
      w.relationship != null && {label: 'Relationship', value: P?.relationship?.value ?? '', newValue: w.relationship}].filter(Boolean);
    const cp = d.completion || {};
    const compList = [cp.compendium && {label: 'Compendium: ' + cp.compendium.groups.join(' and '), value: '', newValue: 'discovered'},
      cp.discovery && {label: 'Map: every shop and place', value: '', newValue: 'discovered'},
      cp.challenges && {label: 'Challenges: ' + (cp.challenges.categories === 'all' ? 'every category' : cp.challenges.categories.join(', ')), value: '', newValue: 'completed'},
      cp.gyms && {label: 'Gym memberships: ' + (cp.gyms.gyms === 'all' ? 'all' : cp.gyms.gyms.length), value: '', newValue: 'owned'},
      cp.activities && {label: 'Meditation spots: all, as ' + (cp.activities.character === 'jason' ? 'Jason' : 'Lucia'), value: '', newValue: 'completed'},
      cp.robberies && {label: 'Robberies: ' + cp.robberies.lines.join(', '), value: '', newValue: 'fully hit'},
      cp.fencing && {label: 'Fencing: ' + cp.fencing.lines.join(', '), value: '', newValue: 'completed'},
      cp.activities2 && {label: 'Activities: ' + cp.activities2.lines.map(k => k === 'vc' ? "Hit 'n' Run VC" : k).join(', ') + (cp.activities2.courses ? ` (${cp.activities2.courses.length} shooting-range courses)` : ''), value: '', newValue: 'completed'},
      cp.hoops && {label: 'Basketball hoops: all', value: '', newValue: 'scored'},
      cp.vehicles && {label: cp.vehicles.count === 'all' ? 'Vehicle compendium: every vehicle' : 'Vehicle compendium: up to 200 base models', value: '', newValue: 'discovered'},
      cp.collectibles && {label: 'Collectibles: ' + cp.collectibles.categories.join(', '), value: '', newValue: 'found'},
      cp.sidemissions && {label: cp.sidemissions.mode === 'all' ? 'PS5: All 99 side missions, 1st-place races, map checkmarks & 100% checklist'
        : cp.sidemissions.mode === 'missions99' ? 'PS5: All 99 side missions & sub-tasks'
        : cp.sidemissions.mode === 'races' ? 'PS5: 1st-place all races, race challenges & drone trials'
        : cp.sidemissions.mode === 'mapcheckmarks' ? 'PS5: Verified map checkmarks & 3-way Gang Operations sync'
        : `PS5: ${(cp.sidemissions.hashes || []).length} selected side missions`, value: '', newValue: 'completed + audited'},
      cp.awards && {label: 'Profile awards: all ' + (S.trophies[s.file]?.awards?.of ?? 54), value: S.trophies[s.file]?.awards?.done ?? '', newValue: 'completed'},
      ...Object.keys(cp.storyFixes || {}).filter(k => cp.storyFixes[k]).map(k => ({label: 'Story fix: ' + (S.comp[s.file]?.storyFixes?.fixes?.find(f => f.key === k)?.name || k), value: '', newValue: 'applied'})),
      ...cheatReview(cp.cheats, S.comp[s.file]?.cheats)].filter(Boolean);
    const gunList = ['lucia', 'jason'].flatMap(k => {
      const added = (Array.isArray(d.guns?.[k]) ? d.guns[k].length : 0) + (Array.isArray(d.guns?.experimental?.[k]) ? d.guns.experimental[k].length : 0);
      const copied = Array.isArray(d.guns?.copy?.[k]) ? d.guns.copy[k].length : 0;
      const nm = k === 'lucia' ? 'Lucia' : 'Jason';
      return [added ? {label: `Guns added (${nm})`, value: '', newValue: added} : null,
              copied ? {label: `Guns copied to ${nm}`, value: '', newValue: copied} : null];
    }).filter(Boolean).concat([['variants', 'Gun finishes added'], ['mods', 'Gun extra parts added'], ['discover', 'Weapons and finishes discovered'], ['named', 'Finishes only named in the game’s text']]
      .filter(([k]) => armoryOn(d.guns, k)).map(([, label]) => ({label, value: '', newValue: 'all'})));
    const itemList = ['lucia', 'jason'].map(k => [k, Object.values(d.items || {}).filter(p => p.owner === k).length]).filter(([, n]) => n)
      .map(([k, n]) => ({label: k === 'lucia' ? 'Items added (Lucia)' : 'Items added (Jason)', value: '', newValue: n}))
      .concat(d.fixVariants && S.items[s.file]?.variantStates?.count !== 0 ? [{label: 'Weapon variants made equippable', value: '', newValue: S.items[s.file]?.variantStates?.count || 'all'}] : [])
      .concat(shReview(d.storyHair, s.file))
      .concat((d.fixInventory || []).map(k => { const R = S.items[s.file]?.invRepair?.characters?.find(x => x.key === k);
        return {label: k === 'lucia' ? 'Inventory fixed (Lucia)' : 'Inventory fixed (Jason)', value: '', newValue: R?.changes ? R.changes.rows + R.changes.items : 'yes'}; }))
      .concat(d.fixVariants && S.items[s.file]?.variantStates?.garments ? [{label: 'Owned garments shown in the wardrobe', value: '', newValue: S.items[s.file].variantStates.garments}] : []);
    // a consumable as the engine's log names it, "Adrenaline (Lucia)", from what it carries to the most (once the Ammo tab has read it)
    const consList = Object.entries(d.consumables || {}).flatMap(([k, ids]) => (Array.isArray(ids) ? ids : []).map(id => {
      const x = S.detail[s.file]?.consumables?.characters?.find(c => c.key === k)?.consumables?.find(y => y.id === id);
      return {label: `${x?.label || id} (${whoName(k)})`, value: x ? x.value : '', newValue: x ? x.max : 'max'};
    }));
    const mammoList = Object.entries(d.missingAmmo || {}).flatMap(([k, ids]) => (Array.isArray(ids) ? ids : []).map(id => {
      const x = S.detail[s.file]?.missingAmmo?.characters?.find(c => c.key === k)?.missing?.find(y => y.id === id);
      return {label: `${x?.label || 'Ammo'} (${whoName(k)})`, value: 0, newValue: x ? x.full : 'full'};
    }));
    const outfitList = ['lucia', 'jason'].flatMap(k => {             // added outfits, and slots cleared (not the ones a replace refills)
      const w = ofWho(d.outfits?.[k]), nm = k === 'lucia' ? 'Lucia' : 'Jason';
      const replaced = new Set(Object.values(w.place));
      const cleared = w.clear.filter(sl => !replaced.has(sl)).length;
      return [w.add.length ? {label: `Saved outfits added (${nm})`, value: '', newValue: w.add.length} : null,
              cleared ? {label: `Saved outfit slots cleared (${nm})`, value: '', newValue: cleared} : null].filter(Boolean);
    });
    const eqList = ['lucia', 'jason'].flatMap(k => ['equip', 'unequip'].flatMap(m => (d.equip?.[k]?.[m] || []).map(h =>
      ({label: `${m === 'equip' ? 'Equip' : 'Unequip'} 0x${h.toUpperCase()} (${k === 'lucia' ? 'Lucia' : 'Jason'})`, value: m === 'equip' ? 'off' : 'worn', newValue: m === 'equip' ? 'worn' : 'off'}))));
    const oeList = ['lucia', 'jason'].flatMap(k => Object.entries(d.outfitEditor?.[k]?.slots || {}).map(([sl, t]) =>
      ({label: `Outfit slot ${sl} ${t ? 'set' : 'emptied'} (${k === 'lucia' ? 'Lucia' : 'Jason'})`, value: '', newValue: t ? t.kits.length + ' garments' : 'empty'})));
    const list = [...Object.values(d.money), ...Object.values(d.ammo), ...mammoList, ...gunList, ...consList, ...itemList, ...outfitList, ...eqList, ...oeList, ...(gaCount(d.garage) ? gaReview(s.file) : []), ...Object.values(d.stats), ...worldList, ...Object.values(d.raw || {}), ...compList];
    // a PS5 save opened on its own goes straight to the PS5 from the bar (pull request #87); an encrypted one (a jailbroken
    // PS5's, encrypted again on the Edit step) and one from another platform (its destinations there) keep the Edit step
    const direct = !xboxUI() && st.localEdit && !st.encrypted && !otherPlatform(st.platform?.source);
    const html = st.localEdit && !isDirty && direct
      ? `<div class="sum"><span id="pending-title">Edits saved on this computer</span><small><span data-no-i18n>${esc(missionName(s))}.</span> Export the file or send it straight to your PS5.</small></div>
         <div class="row"><button class="btn" data-act="local-export">${ic('download')}Export the file</button>
           <button class="btn primary" data-act="local-return">${ic('send', 1)}Send to PS5</button></div>`
      : st.localEdit && !isDirty
      ? `<div class="sum"><span id="pending-title">Edits saved on this computer</span><small><span data-no-i18n>${esc(missionName(s))}.</span> ${xboxUI() ? 'Edit another save, or send them back to Xbox.' : 'Export the file, or prepare to send it to the PS5.'}</small></div>`
      : !n && s.modified && !isDirty
      ? `<div class="sum"><span id="pending-title">Edits waiting to be sent</span><small><span data-no-i18n>${esc(missionName(s))}.</span> They were saved earlier. Send them to the PS5, or undo them on the Send back step.</small></div>
         <div class="row"><button class="btn primary" data-act="go" data-view="send">${ic('send', 1)}Go to send back</button></div>`
      : isDirty
      ? `<div class="sum"><span id="pending-title">${n === 1 ? '1 change not saved yet' : `${nf.format(n)} changes not saved yet`}</span><small><span data-no-i18n>${esc(missionName(s))}.</span> ${st.localEdit ? 'Saving keeps an edited copy on this computer.' : 'Saving encrypts the save through GarlicSaves and gets it ready to send.'}</small></div>
         <div class="row"><button class="btn quiet" data-act="review" aria-expanded="${S.reviewOpen}">${S.reviewOpen ? 'Hide list' : 'Review'}</button>
           <button class="btn quiet" data-act="discard">Discard</button>${copyButton(st)}${saveAllButton(st, busy)}
           <button class="btn primary" data-act="save" ${busy ? 'disabled' : ''}${busy && st.job.kind === 'patch' ? ' aria-busy="true"' : ''}>${ic(busy && st.job.kind === 'patch' ? 'spinner' : 'save')}${busy && st.job.kind === 'patch' ? 'Saving…' : 'Save edits to this save'}</button></div>`
      : `<div class="sum"><span id="pending-title">Edits saved</span><small><span data-no-i18n>${esc(missionName(s))}.</span> ${n === 1 ? '1 change.' : `${n} changes.`} ${xboxUI() ? 'Edit another save, or send them back to Xbox.' : 'Edit another save, or send them back to the PS5.'}</small></div>
         <div class="row"><button class="btn quiet" data-act="review" aria-expanded="${S.reviewOpen}">${S.reviewOpen ? 'Hide list' : 'Review'}</button>${copyButton(st)}${saveAllButton(st, busy)}
           <button class="btn primary" data-act="go" data-view="send">${ic('send', 1)}Go to send back</button></div>`;
    const review = S.reviewOpen ? `<ul class="review">${list.map(c => `<li><span>${esc(c.label || 'Change')}</span><span>${esc(fmtChange(c.value))} to ${esc(fmtChange(c.newValue))}</span></li>`).join('')}</ul>` : '';
    const job = st.job || {};
    const jobLine = job.kind === 'patch' && job.status !== 'idle' && !(job.status === 'done' && !isDirty)
      ? `<div class="job-line">${job.status === 'error' ? `<span class="risk danger">${sign('danger')}${esc(ERR[job.error?.code] || ERR.internal)}</span>${signinFix(job.error?.code, 'patch')}${job.error?.detail ? `<div class="detail">${esc(job.error.detail)}</div>` : ''}${logBlock(job)}` : `<span class="pill"><span class="dot ${job.status === 'done' ? 'ok' : 'wait'}"></span>${esc(STAGE[job.stage] || job.stage)}</span>${job.slotCount > 1 && job.slotIndex ? ` <small>Save ${job.slotIndex} of ${job.slotCount}</small>` : ''}`}</div>` : '';
    const z = isDirty && s.file === AUTOSAVE ? editSize(s.file) : null;
    const big = job.kind === 'patch' && job.status === 'error' && tooBig(job.error?.code) ? autosaveNote(s.file)
      : z?.limit && z.add && z.size > z.limit ? `<div class="job-line"><span class="risk danger">${sign('danger')}${esc(`The Autosave can hold at most ${mb(z.limit)} MB. That’s more than the Autosave can take.`)}</span></div>${autosaveNote(s.file)}` : '';
    const full = html + jobLine + big + (S.copyOpen ? copyPanel(st, s) : '') + review;
    if (pendingEl.dataset.html !== full) { pendingEl.innerHTML = full; pendingEl.dataset.html = full; }
    const rising = pendingEl.hidden || pendingEl.classList.contains('is-leaving');
    pendingEl.classList.remove('is-leaving');
    pendingEl.hidden = false;
    if (rising && motionOK()) { pendingEl.classList.remove('is-rising'); void pendingEl.offsetWidth; pendingEl.classList.add('is-rising'); }   // the bar rises with the first change
    barHeight();
  }

  // the bar leaves when everything is saved or discarded (animated), or at once when the Edit step is left
  function hideBar(animate) {
    if (pendingEl.hidden) return;
    if (!animate || !motionOK()) { pendingEl.hidden = true; pendingEl.classList.remove('is-leaving'); barHeight(); return; }
    if (pendingEl.classList.contains('is-leaving')) return;
    pendingEl.classList.add('is-leaving');
    const done = () => { if (!pendingEl.classList.contains('is-leaving')) return; pendingEl.hidden = true; pendingEl.classList.remove('is-leaving'); barHeight(); };
    pendingEl.addEventListener('animationend', done, {once: true});
    setTimeout(done, 400);
  }
  // the page keeps room for the bar, and toasts sit above it
  const barHeight = () => document.documentElement.style.setProperty('--bar-h', pendingEl.hidden ? '0px' : pendingEl.offsetHeight + 'px');
  new ResizeObserver(barHeight).observe(pendingEl);

  // ------------------------------------------------------------ input handling
  function onEdit(el) {
    const s = slotOf(S.slot);
    if (!s) return;
    const kind = el.dataset.edit;
    const bucket = kind === 'stat' ? 'stats' : kind;
    const key = el.dataset.key;
    const d = draftOf(s.file);
    const cellEl = el.closest('.cell') || el.closest('tr');
    let newValue, orig = JSON.parse(el.dataset.orig ?? 'null'), same;
    if (el.type === 'checkbox') {
      newValue = el.checked;
      orig = el.dataset.orig === '1';
      same = newValue === orig;
      const lab = el.closest('label');
      if (lab && lab.lastChild && lab.lastChild.nodeType === 3) lab.lastChild.textContent = ' ' + (el.closest('table') ? String(newValue) : (newValue ? 'Yes' : 'No'));
    } else {
      newValue = fromDisplay(el.value, el.dataset.unit, el.dataset.type);
      same = el.value.trim() === el.dataset.init;
      const max = Number(el.max), min = Number(el.min);
      const bad = !same && (newValue === null || (el.max !== '' && newValue > max * (el.dataset.unit === 'ms' ? 3600000 : el.dataset.unit === 'distance' ? 1000 : 1)) || newValue < (Number.isFinite(min) ? min : 0));
      el.setAttribute('aria-invalid', bad ? 'true' : 'false');
      if (bad) { delete d[bucket][key]; mark(cellEl, false, el); renderPending(); renderCounts(); return; }
    }
    const fix = kind === 'money' && repairOn(s.file, key);
    if (same && !fix) delete d[bucket][key];
    else {
      const base = {value: orig, newValue: same ? orig : newValue, label: el.dataset.label || ''};
      d[bucket][key] = kind === 'stat'
        ? {group: el.dataset.group, row: +el.dataset.row, base: +el.dataset.base, qual: +el.dataset.qual, owner: +el.dataset.owner, ...base}
        : {inv: +el.dataset.inv, idx: +el.dataset.idx, ...base, ...(kind === 'money' && stacksOn(s.file, key) ? {stacks: true} : {}),
           ...(fix ? {repair: true} : {})};
    }
    mark(cellEl, !same, el);
    if (kind === 'stat') updateTotal(el);
    if (kind === 'money') { const f = $(`[data-face="${key}"]`); if (f) f.textContent = '$' + nf.format(same ? orig : newValue); }   // the bank card shows the new balance
    renderPending();
    renderCounts();
  }

  // a money amount that jumps (Max) rolls from the old value to the new one; typing never animates
  function roll(el, from, to) {
    if (!motionOK() || from === to) return;
    const t0 = performance.now(), dur = 420, ease = t => 1 - Math.pow(1 - t, 3);
    const tick = now => { const t = Math.min(1, (now - t0) / dur); el.textContent = '$' + nf.format(Math.round(from + (to - from) * ease(t))); if (t < 1) requestAnimationFrame(tick); };
    requestAnimationFrame(tick);
  }

  function mark(cellEl, changed, el) {
    if (!cellEl) return;
    cellEl.classList.toggle('changed', changed);
    const was = cellEl.querySelector('.was');
    if (was) was.textContent = changed ? (el.type === 'checkbox' ? 'was ' + (el.dataset.orig === '1' ? 'yes' : 'no') : 'was ' + (el.dataset.was || el.dataset.init)) : '';
  }

  function updateTotal(el) {
    const wrap = el.closest('[data-spec]');
    const total = wrap && wrap.querySelector('[data-total]');
    if (!total) return;
    const ins = $$('input[data-edit]', wrap);
    const unit = ins[0]?.dataset.unit;
    const sum = ins.reduce((a, x) => a + (fromDisplay(x.value, x.dataset.unit, x.dataset.type) ?? JSON.parse(x.dataset.orig)), 0);
    total.value = toDisplay(sum, unit);
  }

  // ------------------------------------------------------------ events
  document.addEventListener('toggle', e => {
    const k = e.target?.dataset?.keep; if (k) S.keep[k] = e.target.open;
    const recent = e.target.open && e.target.querySelector?.(':scope > section [data-local-recent]');
    if (recent && !recent.dataset.filled) showRecent(recent);
  }, true);
  // forms are handled by their buttons: none submits the page (the Content-Security-Policy allows no inline handler)
  document.addEventListener('submit', e => {
    const f = e.target;
    if (!f.matches?.('[data-eq-form], [data-m3d-assets]')) return;
    e.preventDefault();
    if (f.matches('[data-m3d-assets]')) {
      const input = f.querySelector('input'), btn = f.querySelector('button');
      btn.disabled = true;
      m3dSettings({assetsBase: input.value.trim()}).then(st => {
        input.value = st.assetsBase;
        toast(T('Saved. Reload the page to use it.'));
      }).catch(err => toast(err.code === 'bad_request' ? T('That isn’t an https:// address of a folder.') : (ERR[err.code] || ERR.internal)))
        .finally(() => { btn.disabled = false; });
    }
  });
  document.addEventListener('click', e => {
    const b = e.target.closest('[data-act]');
    if (!b || b.disabled) return;
    const a = b.dataset.act;
    if (a === 'deleted') { S.deleted = b.checked; const up = $('[data-act="upload"]'); if (up) up.disabled = !((S.deleted || S.overwrite) && !running()); return; }
    if (a === 'pick-exp') { S.compExp[S.slot] = b.checked; return; }
    if (a === 'backup-service') {               // saved in data/config.json as backupService (false only)
      const on = b.checked;
      api('/api/backup/settings', {on}).then(v => { if (S.state) S.state.backupService = v; })
        .catch(e => { b.checked = !on; toast(ERR[e.code] || ERR.internal); }).finally(() => { S.mainKey = ''; renderMain(); });
      return;
    }
    if (a === 'm3d-six') {                      // saved in data/config.json as models3d.six (false only)
      const on = b.checked;
      m3dSettings({six: on}).catch(e => { b.checked = !on; toast(ERR[e.code] || ERR.internal); })
        .finally(() => { for (const x of $$('[data-act="m3d-six"]')) x.checked = !!S.models3d?.six?.on; M3X = null; S.mainKey = ''; renderMain(); });
      return;
    }
    if (a === 'update-auto') {                  // saved in data/config.json as autoUpdate
      const on = b.checked;
      S.updAuto = on;
      api('/api/update/settings', {auto: on}).then(u => { if (S.state) S.state.update = u; })
        .catch(e => toast(ERR[e.code] || ERR.internal)).finally(() => { S.updAuto = null; renderUpdate(); updRender(); });
      return;
    }
    if (a === 'tip') {                          // a link to savegarage.dev: it opens in the browser as it is
      supportSeen();
      if (b.closest('dialog')) setTimeout(supportClose);
      return;
    }
    if (b.tagName === 'A') return;
    e.preventDefault();
    if (a === 'support') { openSupport('panel', b); return; }   // the masthead pill, the footer link, Help's button
    if (a === 'support-open') { supportPanel(); return; }       // the question's Support Save Garage: the tip choices
    if (a === 'support-later' || a === 'support-close') { supportClose(); return; }
    if (a === 'art-preview') { openLightbox(b.dataset, b); return; }
    if (a === 'm3d') { openM3d(b.dataset, b); return; }
    if (a === 'lightbox-close') { lightboxDlg?.close(); return; }
    if (a === 'go') {
      const v = b.dataset.view;
      // Send back opens at once, and a full check of the backup follows (about a second for a whole download), which
      // redraws it if the backup doesn't match; sending checks it again on the server anyway (pull request #34)
      if (v === 'send') api('/api/state?verifyBackup=1').then(st => { if (S.manualView === 'send') onState(st); }).catch(() => {});
      if (SIDE.includes(v) && !SIDE.includes(S.manualView)) S.sideFrom = S.manualView;   // Credits and Help come back to this step
      S.localError = null; S.manualView = v === 'back' ? S.sideFrom || null : v; if (v !== 'signin') S.signinFor = null; S.mainKey = '';
      renderRoute(); renderMain(); renderSigninLeft(); renderJob(); renderPending();
      if (v === 'help' && b.dataset.help) { helpGo(b.dataset.help, b.dataset.entry); return; }   // a Help link: its answer, open
      const top = !!b.closest('.foot') || v === 'back';   // Credits, Help and back from the footer: from the bottom of the page to the top
      if (top) window.scrollTo({top: 0}); main.focus({preventScroll: !top}); return;
    }
    if (a === 'copy-code') {                    // a command in Help: to the clipboard, else selected for Ctrl+C
      const pre = document.getElementById(b.dataset.code), text = pre?.textContent || '';
      const done = () => toast('Copied.', 'ok');
      const select = () => { const r = document.createRange(); r.selectNodeContents(pre); const sel = getSelection(); sel.removeAllRanges(); sel.addRange(r);
        try { if (document.execCommand('copy')) done(); } catch { /* left selected */ } };
      if (navigator.clipboard?.writeText) navigator.clipboard.writeText(text).then(done, select); else select();
      return;
    }
    if (a === 'discover') {
      S.searching = true; S.consoles = null; renderMain();
      act('/api/discover', {}, out => { S.consoles = out.consoles || []; }).finally(() => { S.searching = false; S.mainKey = ''; renderMain(); renderJob(); });
      return;
    }
    if (a === 'pick') { act('/api/console', {host: b.dataset.host}, st => { S.manualView = null; onState(st); autoPackReturn(st); }); return; }
    if (a === 'signin') { goSignIn(b.dataset.back, true); return; }
    if (a === 'signin-cancel') {
      act('/api/signin/cancel', {}, g => { if (S.state) S.state.garlic = g; S.mainKey = ''; renderMain(); renderSigninLeft(); });
      return;
    }
    if (a === 'signin-done') { S.manualView = null; S.signinFor = null; S.mainKey = ''; renderRoute(); renderMain(); renderJob(); renderPending(); main.focus(); return; }
    if (a === 'signout') {                      // forgets the key on this computer (config.json); refused while a task runs
      if (!confirm(T('Sign out of GarlicSaves? Save Garage forgets its key on this computer, and you’ll need to sign in again to pair, download, save edits or send saves back.'))) return;
      act('/api/signout', {}, g => { if (S.state) S.state.garlic = g; S.signinFor = null; S.mainKey = ''; renderStatus(); renderRoute(); renderMain(); });
      return;
    }
    // pairing, downloading, saving edits and sending need the GarlicSaves sign-in: without it, the sign-in step comes first
    if (['pair', 'download', 'retry-decrypt', 'upload'].includes(a) && mustSignIn(S.state)) { goSignIn(SIGNIN_BACK[a]); return; }
    if (a === 'pair') { act('/api/pair'); return; }
    if (a === 'pair-forget') {
      if (running()) return;
      act('/api/pair/forget', {}, st => { onState(st); toast('Pairing removed.', 'ok'); });
      return;
    }
    if (['local-export','local-close','local-return'].includes(a)) { localFileAction(a); return; }
    if (a === 'enc-pick') { encOpen(b.dataset.name); return; }           // an encrypted save of a folder or zip
    if (a === 'enc-export') { encExport(); return; }                    // the edited save encrypted again for the PS5
    if (a === 'saved-edit') { openLocalSave('/api/local-reopen', {id: b.dataset.id}); return; }
    if (a === 'local-delete') { deleteLocalItem(b); return; }
    if (a === 'choose-backup') {                 // a download, or a copy recovered into one
      if (running()) return;
      pickSay(null);
      const id = b.dataset.id, st = S.state;
      if (st.console) {                          // opened as the download to edit and send
        const why = snapshotWhy({older: b.dataset.latest !== 'true', sent: b.dataset.sent === 'true'});
        if (why && !confirm(T(`${why} Sending it replaces every GTA VI save on the PS5 with the versions from that download. Open it?`) + '\n' + dateOf(id.split('/')[0]))) return;
        if (dirtySlots(st).length && !confirm(T('Open another save? Edits you haven’t saved here are lost.'))) return;
        api('/api/open-history', {session: id}).then(next => { returnTarget = null; S.returnSession = null; S.manualView = 'edit'; S.mainKey = ''; onState(next); }).catch(pickError);
        return;
      }
      const box = b.closest('li')?.querySelector('[data-backup-slots]');      // before a PS5 is chosen: its saves, to open one on its own
      if (!box) return;
      for (const other of $$('[data-backup-slots]')) if (other !== box) other.innerHTML = '';
      box.innerHTML = '<p class="loading" role="status">Reading the saves on this computer…</p>';
      api('/api/offline-backups?' + new URLSearchParams({backup: id})).then(({slots}) => {
        if (!box.isConnected) return;
        const names = Object.keys(slots || {});
        box.innerHTML = names.length ? `<p class="note">Choose the save to edit.</p><div class="saves wrap">${names.map(name => `
            <button class="save" type="button" data-act="backup-slot" data-id="${esc(id)}" data-name="${esc(name)}"><span class="k">${slotLabel(name)}</span>
              <span class="t" data-no-i18n>${esc(slots[name] ? missionName({subtitle: slots[name]}) : name)}</span></button>`).join('')}</div>`
          : '<p class="note">There are no decrypted saves in this download.</p>';
      }).catch(e => { if (box.isConnected) box.innerHTML = `<div class="callout danger" role="alert">${esc(ERR[e.code] || ERR.internal)}</div>`; });
      return;
    }
    if (a === 'backup-slot') { openLocalSave('/api/open-backup-slot', {backup: b.dataset.id, name: b.dataset.name}); return; }
    // saves from other platforms: open one save of what a file holds, the key file, and a save written for a platform
    if (a === 'plat-open') { platOpen(Number(b.dataset.save)); return; }
    if (a === 'plat-send') { platOpenForSend(Number(b.dataset.save)); return; }
    if (a === 'keys-fetch' || a === 'keys-forget') { keysAction(a === 'keys-fetch' ? 'fetch' : 'forget'); return; }
    if (a === 'plat-export') { platExport(b.dataset.where); return; }
    if (a === 'return-cancel') { returnFile = null; returnTarget = null; returnFrom = null; S.sendIntent = false; pickSay(null); S.mainKey = ''; renderMain(); renderPending(); return; }
    if (a === 'attach-local' && returnFile) {
      if (mustSignIn(S.state)) { goSignIn('edit'); return; }
      const target = slotOf(returnTarget);
      if (target) recoverIntoSlot(returnFile, target, S.state.selectionId);
      return;
    }
    if (a === 'download') { act('/api/download', {reuse: S.reuse === true}); return; }
    if (a === 'retry-decrypt') { act('/api/retry-decrypt'); return; }
    if (a === 'choose-account') { act('/api/choose-account', {owner: b.dataset.owner}); return; }
    if (a === 'cancel') { act('/api/cancel'); return; }
    if (a === 'update-check') {                 // checks now, and the prompt shows what it finds
      if (!updDlg) openUpdate(false, b);
      S.updErr = null;
      api('/api/update/check', {}).then(u => { if (S.state) { S.state.update = u; renderUpdate(); } }).catch(e => { S.updErr = e.code || 'internal'; updRender(); });
      return;
    }
    if (a === 'update-open') { openUpdate(false, b); return; }
    if (a === 'update-go') { updGo(); return; }
    if (a === 'update-close') { updDlg?.close(); return; }
    if (a === 'update-later') {                 // not until Save Garage starts again (a download under way goes on)
      const v = S.state?.update?.latest;
      try { if (v) sessionStorage.setItem(UPD_LATER, v); } catch { /* private mode */ }
      S.updWant = null;
      updDlg?.close();
      return;
    }
    if (a === 'update-skip') {                  // saved as skipVersion: no prompt, download or install of it on its own
      const v = S.state?.update?.latest;
      if (!v) return;
      S.updWant = null;
      api('/api/update/settings', {skip: v}).then(u => { if (S.state) S.state.update = u; updDlg?.close(); renderUpdate(); toast(`Skipped ${v}. Check for updates shows it again.`); })
        .catch(e => { S.updErr = e.code || 'internal'; updRender(); });
      return;
    }
    if (a === 'update-page') { setTimeout(() => updDlg?.close()); return; }   // the release page opens in the browser
    if (a === 'update-restart') {               // Save Garage starts again and installs the update; refused while a task runs
      if (running()) return;
      const unsaved = (S.state?.slots || []).some(x => editCount(draftOf(x.file), x.file) && dirty(x));
      if (unsaved && !confirm(T('Restart Save Garage now? Edits you haven’t saved here are lost.'))) return;
      updRestart();
      return;
    }
    if (a === 'upload') {
      const {snapshot} = S.state, why = snapshotWhy(snapshot);
      if (why && !confirm(T(`${why} Sending it replaces every GTA VI save on the PS5 with the versions from that download. Send it?`) + '\n' + dateOf(snapshot.date))) return;
      const to = sendTarget(S.state);
      act('/api/upload', {...(to ? {to: to.id} : {}), ...(S.ipv4 ? {ipv4: true} : {}), ...(S.globalIpv6 ? {globalIpv6: true} : {}), ...(S.overwrite ? {overwrite: true} : {})});
      return;
    }
    if (a === 'restore') {
      if (confirm(T('Put the original saves back? Every edit you saved here is undone. You still need to send the save to the PS5 afterwards.'))) act('/api/restore', {selectionId: S.state.selectionId}, () => { S.drafts = {}; });
      return;
    }
    if (a === 'slot') { S.slot = b.dataset.file; if (returnFile) returnTarget = S.slot; S.reviewOpen = false; S.copyOpen = false; S.copyTo = {}; S.mainKey = ''; renderMain(); renderPending(); return; }
    if (a === 'sendto') { S.sendTo = b.dataset.user || null; S.mainKey = ''; renderMain(); return; }
    if (a === 'tab') {                         // a section, from its round button or from a card on the overview
      const was = S.tab;
      S.tab = b.dataset.tab;
      if (b.dataset.who) S.scrollTo = 'who-' + b.dataset.who;
      S.refocus = b.classList.contains('round') && document.activeElement === b;
      S.mainKey = ''; renderMain();
      if (was !== S.tab) ignite($(`.round[data-tab="${S.tab}"]`));
      return;
    }
    if (a === 'lvl-step') {                    // Lower and Raise: step the level's own input, as typing would
      const input = document.getElementById(b.dataset.for);
      if (!input) return;
      const v = Number(input.value), from = Number.isInteger(v) && input.getAttribute('aria-invalid') !== 'true' ? v : Number(input.dataset.init);
      input.value = Math.min(Number(input.max), Math.max(Number(input.min), from + Number(b.dataset.by)));
      input.dispatchEvent(new Event('input', {bubbles: true}));
      return;
    }
    if (a === 'unstick') {      // move bank money out of the Savings boxes an older version used: same or lower total, saved explicitly
      const s = slotOf(S.slot), d = draftOf(s.file);
      const key = `${b.dataset.inv}:${b.dataset.idx}`, fix = (slotOf(S.slot)?.items || []).some(x => `${x.inv}:${x.idx}` === key && x.foreignBoxes > 0);
      d.money[key] = {inv: +b.dataset.inv, idx: +b.dataset.idx, value: +b.dataset.value, newValue: +b.dataset.to, label: 'Bank account (made spendable)', ...(fix ? {repair: true} : {})};
      if (fix) (d.repairOn = d.repairOn || {})[key] = true;    // the Savings boxes go too, so BuckMe's limit is the game's again (issue #19)
      toast('The bank money will be moved into the bank’s own boxes when you save edits.');
      renderPending(); renderCounts();
      return;
    }
    if (a === 'repair' || a === 'repair-undo') {   // the BuckMe limit fix (issue #19): the bank's amount stays as it is
      const s = slotOf(S.slot), d = draftOf(s.file), key = a === 'repair' ? `${b.dataset.inv}:${b.dataset.idx}` : b.dataset.key;
      d.repairOn = d.repairOn || {};
      if (a === 'repair') {
        d.repairOn[key] = true;
        const cur = d.money[key];
        d.money[key] = cur ? {...cur, repair: true}
          : {inv: +b.dataset.inv, idx: +b.dataset.idx, value: +b.dataset.value, newValue: +b.dataset.value, label: 'Bank account (BuckMe limit fixed)', repair: true,
             ...(b.dataset.stacks === '1' ? {stacks: true} : {})};
        toast('The BuckMe limit will be fixed when you save edits.');
      } else {
        delete d.repairOn[key];
        const cur = d.money[key];
        if (cur) { delete cur.repair; if (cur.newValue === cur.value) delete d.money[key]; }
      }
      S.mainKey = ''; renderMain(); renderPending(); renderCounts();
      return;
    }
    if (a === 'unstack') {      // a bank past its own boxes, the rest in extra stacks: set it to what the boxes hold, stacks emptied
      const field = b.closest('.field'), input = field?.querySelector('input[data-edit="money"]'), box = field?.querySelector('[data-stacks]');
      if (!input) return;
      if (box?.checked) { box.checked = false; onStacks(box); }
      input.value = b.dataset.to; onEdit(input);
      const c = draftOf(S.slot).money[input.dataset.key];
      if (c) c.label = 'Bank account (made spendable)';
      toast(`The bank will be set to $${nf.format(+b.dataset.to)}, all in its own money boxes, when you save edits.`);
      return;
    }
    if (a === 'fill') {
      const input = b.parentElement.querySelector('input[type="number"]');
      const face = input && $(`[data-face="${input.dataset.key}"]`), from = face ? Number(face.textContent.replace(/[^0-9]/g, '')) : null;
      if (input) { input.value = b.dataset.to; onEdit(input); }
      if (face && from != null) roll(face, from, Number(b.dataset.to));   // Max: the balance rolls up on the card
      return;
    }
    if (a === 'line-pick') {
      const file = S.slot, key = b.dataset.line, on = !linePicked(file, key);
      if (LINE_PICK[key]?.[0] === 'stunts') { setStunts(file, on ? openStunts(file) : []); return; }
      setLine(file, key, on);
      S.mainKey = ''; renderMain(); renderPending(); renderCounts();
      return;
    }
    if (a === 'line-again') {                   // a done line picked again, as the engine checked it (reapply.py)
      const file = S.slot, key = b.dataset.line, again = S.comp[file]?.again?.[key];
      if (!again) return;
      if (LINE_PICK[key]?.[0] === 'stunts') { setStunts(file, again.choice.groups || []); return; }
      setLine(file, key, true);
      S.mainKey = ''; renderMain(); renderPending(); renderCounts();
      return;
    }
    if (a === 'pick-all') { pickEverything(S.slot, !!S.compExp[S.slot]); return; }
    if (a === 'pick-none') { clearPicks(S.slot); return; }
    if (a === 'trophy-set') {
      const file = S.slot, t = (S.trophies[file]?.trophies || []).find(x => x.id === b.dataset.id);
      if (t) setTrophy(file, t, !trophyPicked(file, t));
      return;
    }
    if (a === 'trophy-set-all') { setAllTrophies(S.slot); return; }
    if (a === 'sm-preset') {
      const s = slotOf(S.slot), d = draftOf(s.file).completion, mode = b.dataset.mode;
      d.sidemissions = mode === 'all'
        ? {mode: 'all', include_subtasks: true, include_races: true, include_checklist: true, include_map_checkmarks: true, include_gang_sync: true}
        : mode === 'missions99'
        ? {mode: 'missions99', include_subtasks: true, include_races: false, include_checklist: false, include_map_checkmarks: false, include_gang_sync: false}
        : mode === 'mapcheckmarks'
        ? {mode: 'mapcheckmarks', include_subtasks: false, include_races: false, include_checklist: false, include_map_checkmarks: true, include_gang_sync: true}
        : {mode: 'races', include_subtasks: false, include_races: true, include_checklist: false, include_map_checkmarks: false, include_gang_sync: false};
      S.mainKey = ''; renderMain(); renderPending(); renderCounts();
      return;
    }
    if (a === 'sm-pick-filtered') {
      const s = slotOf(S.slot), SM = S.comp[s.file]?.sidemissions, d = draftOf(s.file).completion;
      if (SM) {
        const cur = new Set(d.sidemissions?.mode === 'selected' ? (d.sidemissions.hashes || []) : []);
        for (const m of smFilteredMissions(SM)) if (!m.done) cur.add(m.hash);
        if (cur.size) d.sidemissions = {mode: 'selected', hashes: [...cur], include_races: false, include_checklist: false};
        S.mainKey = ''; renderMain(); renderPending(); renderCounts();
      }
      return;
    }
    if (a === 'sm-clear') {
      const s = slotOf(S.slot), d = draftOf(s.file).completion;
      delete d.sidemissions;
      S.mainKey = ''; renderMain(); renderPending(); renderCounts();
      return;
    }
    if (a === 'coll-add' || a === 'coll-undo') {
      const s = slotOf(S.slot), d = draftOf(s.file).completion, v = b.dataset.value;
      const cur = new Set(d.collectibles?.categories || []);
      if (a === 'coll-add') cur.add(v); else cur.delete(v);
      const exp = [...cur].filter(k => ['bookswaps', 'magazinestyles', 'flamingos'].includes(k));
      if (cur.size) d.collectibles = {categories: [...cur], card_items: 'skip', watch_items: 'skip', ...(exp.length ? {experimental: exp} : {})};
      else delete d.collectibles;
      S.mainKey = ''; renderMain(); renderPending(); renderCounts();
      return;
    }
    if (a === 'act-line' || a === 'act-line-undo') {
      const s = slotOf(S.slot), d = draftOf(s.file).completion, C = S.comp[s.file];
      const lines = C.activities2.lines, v = b.dataset.value;
      const cur = new Set(d.activities2?.lines || []);
      if (a === 'act-line') { if (v === 'all') lines.filter(l => l.counter < l.of && l.key !== 'bret').forEach(l => cur.add(l.key)); else cur.add(v); } else cur.delete(v);
      if (cur.size) d.activities2 = actPick(lines, cur, v === 'shootingranges' || v === 'all' ? null : d.activities2?.courses); else delete d.activities2;
      S.mainKey = ''; renderMain(); renderPending(); renderCounts();
      return;
    }
    if (a === 'sr-all' || a === 'sr-none') {    // every shooting-range course below gold, or none
      pickCourses(S.slot, a === 'sr-all' ? null : []);
      S.mainKey = ''; renderMain(); renderPending(); renderCounts();
      $(`[data-act="${a}"]`)?.disabled ? $(`[data-act="${a === 'sr-all' ? 'sr-none' : 'sr-all'}"]`)?.focus({preventScroll: true}) : null;
      return;
    }
    if (a === 'comp-line' || a === 'comp-line-undo') {
      const s = slotOf(S.slot), d = draftOf(s.file).completion, C = S.comp[s.file];
      const feat = b.dataset.feature, v = b.dataset.value, all = C[feat].lines.filter(l => !l.done).map(l => l.key);
      const cur = new Set(d[feat]?.lines || []);
      if (a === 'comp-line') { if (v === 'all') all.forEach(k => cur.add(k)); else cur.add(v); } else cur.delete(v);
      if (cur.size) d[feat] = feat === 'robberies' ? {lines: [...cur], vaults: 'large'} : {lines: [...cur], character: 'lucia'}; else delete d[feat];
      S.mainKey = ''; renderMain(); renderPending(); renderCounts();
      return;
    }
    if (a === 'comp-add' || a === 'comp-undo') {
      const s = slotOf(S.slot), d = draftOf(s.file).completion, C = S.comp[s.file];
      const [feat, sub] = (a === 'comp-add' ? b.dataset.feature : b.dataset.feature).split(':');
      const v = b.dataset.value;
      if (a === 'comp-add') {
        if (feat === 'compendium') { const g = new Set(d.compendium?.groups || []); g.add(v); d.compendium = {groups: [...g]}; }
        if (feat === 'discovery') d.discovery = {categories: 'all'};
        if (feat === 'gyms') d.gyms = {gyms: 'all'};
        if (feat === 'activities') d.activities = {spots: 'all', character: 'lucia'};
        if (feat === 'hoops') d.hoops = {hoops: 'all', scored: true, county_counters: 'update'};
        if (feat === 'vehicles') d.vehicles = {count: v === 'all' ? 'all' : 'min'};
        if (feat === 'challenges') {
          if (v === 'all') d.challenges = {categories: 'all'};
          else { const cur = d.challenges ? (d.challenges.categories === 'all' ? C.challenges.categories.map(x => x.key) : d.challenges.categories) : [];
                 d.challenges = {categories: [...new Set([...cur, v])]}; }
        }
      } else {
        if (feat === 'compendium') { const g = (d.compendium?.groups || []).filter(x => x !== sub); if (g.length) d.compendium = {groups: g}; else delete d.compendium; }
        else if (feat === 'challenges') {
          const cur = d.challenges ? (d.challenges.categories === 'all' ? C.challenges.categories.map(x => x.key) : d.challenges.categories) : [];
          const left = cur.filter(x => x !== sub);
          if (left.length) d.challenges = {categories: left}; else delete d.challenges;
        } else delete d[feat];
      }
      S.mainKey = ''; renderMain(); renderPending(); renderCounts();
      return;
    }
    if (a === 'stats-max' || a === 'stats-max-undo') {
      const d = draftOf(S.slot).stats;
      for (const {f, e} of boostPlan(S.slot)) {
        const k = `${e.group}:${e.row}`;
        if (a === 'stats-max-undo') { if (d[k]?.newValue === f.max) delete d[k]; }
        else if (e.value < f.max) d[k] = {group: e.group, row: e.row, base: e.base, qual: e.qual, owner: e.owner, value: e.value, newValue: f.max, label: `${f.label} (${OWNER[e.owner]})`};
      }
      S.mainKey = ''; renderMain(); renderPending(); renderCounts();
      return;
    }
    if (a === 'awards-add' || a === 'awards-undo') {   // every profile award at once (challenges.apply_awards)
      const d = draftOf(S.slot).completion;
      if (a === 'awards-add') d.awards = {awards: 'all'}; else delete d.awards;
      S.mainKey = ''; renderMain(); renderPending(); renderCounts();
      return;
    }
    if (a === 'cheats-add' || a === 'cheats-undo') {   // all the cheats; the story option stays as it is
      const d = draftOf(S.slot).completion, flag = !!d.cheats?.story_flag;
      if (a === 'cheats-add') d.cheats = flag ? {cheats: 'all', story_flag: true} : {cheats: 'all'};
      else if (flag) d.cheats = {cheats: [], story_flag: true};
      else delete d.cheats;
      S.mainKey = ''; renderMain(); renderPending(); renderCounts();
      $(`[data-act="${a === 'cheats-add' ? 'cheats-undo' : 'cheats-add'}"]`)?.focus({preventScroll: true});   // the keyboard stays on the pick
      return;
    }
    if (a === 'me-pick') {                      // re-offer a missed event, or take it back (socialposts.py)
      const d = draftOf(S.slot).completion, key = b.dataset.event, me = d.missedEvents || (d.missedEvents = {});
      if (b.checked) me[key] = me[key] || (b.dataset.kind === 'post' ? 'read' : true); else delete me[key];   // a record event takes true
      if (!Object.keys(me).length) delete d.missedEvents;
      S.mainKey = ''; renderMain(); renderPending(); renderCounts();
      return;
    }
    if (a === 'sf-pick') {                      // apply a story fix, or take it back (storyfixes.py)
      const d = draftOf(S.slot).completion, key = b.dataset.fix, sf = d.storyFixes || (d.storyFixes = {});
      if (b.checked) sf[key] = true; else delete sf[key];
      if (!Object.keys(sf).length) delete d.storyFixes;
      S.mainKey = ''; renderMain(); renderPending(); renderCounts();
      return;
    }
    if (a === 'me-mode') {                      // which value to write: 'read' (the forum method) or 'delivered'
      const d = draftOf(S.slot).completion, key = b.dataset.event, me = d.missedEvents || (d.missedEvents = {});
      me[key] = b.dataset.mode;
      S.mainKey = ''; renderMain(); renderPending(); renderCounts();
      return;
    }
    if (a.startsWith('cons-')) { onCons(a, b); return; }
    if (a.startsWith('mammo-')) { onMissingAmmo(a, b); return; }
    if (a.startsWith('of-')) { onOutfits(a, b); return; }
    if (a.startsWith('eq-')) { onEquip(a, b); return; }
    if (a.startsWith('oe-')) { onOutfitEditor(a, b); return; }
    if (a === 'guns-complete' || a === 'guns-complete-clear') {
      const s = slotOf(S.slot), d = draftOf(s.file), chars = S.detail[s.file]?.guns?.characters || [];
      for (const k of ARMORY) setArmory(d, k, a === 'guns-complete' && k !== 'named');
      for (const c of chars) {
        if (c.problem) continue;
        setGunPick(d, 'verified', c.key, a === 'guns-complete' ? (c.offered || []).map(g => g.id) : []);
        setGunPick(d, 'experimental', c.key, a === 'guns-complete' ? (c.experimental || []).map(g => g.id) : []);
        if (a === 'guns-complete') setGunPick(d, 'copy', c.key, []);
      }
      S.mainKey = ''; renderMain(); renderPending(); renderCounts();
      return;
    }
    if (a === 'guns-all' || a === 'guns-none') {
      const s = slotOf(S.slot), d = draftOf(s.file), who = b.dataset.who, mode = b.dataset.gunMode || 'verified';
      const c = S.detail[s.file]?.guns?.characters?.find(x => x.key === who);
      const list = mode === 'verified' ? (c?.offered || []) : mode === 'experimental' ? (c?.experimental || []) : (c?.copyable || []);
      if (a === 'guns-all' && list.length) {
        const ids = list.map(g => g.id);
        setGunPick(d, mode, who, ids);
        // Remove any overlapping IDs from the other modes for this character
        for (const other of ['verified', 'experimental', 'copy']) {
          if (other === mode) continue;
          const kept = gunModeList(d.guns, other, who).filter(x => !ids.includes(x));
          setGunPick(d, other, who, kept);
        }
      } else setGunPick(d, mode, who, []);
      S.mainKey = ''; renderMain(); renderPending(); renderCounts();
      return;
    }
    if (a.startsWith('wd-')) {                  // Wardrobe and gear
      const s = slotOf(S.slot), W = S.wd, d = draftOf(S.slot);
      if (!s || !WDX) return;
      if (a === 'wd-who') { W.who = b.dataset.who; W.limit = WD_PAGE; W.q = ''; W.partKind = ''; wdRender(true); return; }
      if (a === 'wd-sub') {
        const sub = b.dataset.sub;
        if (['clothing', 'weapons', 'outfits', 'editor', 'tools'].includes(sub)) {
          W.sub = sub; W.limit = WD_PAGE; wdRender(true); $(`#wd-tab-${sub}`)?.focus({preventScroll: true});
        }
        return;
      }
      if (a === 'wd-cat') {
        const cat = b.dataset.cat;
        if (cat === 'outfit-editor') W.sub = 'editor';
        else if (cat === 'outfits') W.sub = 'outfits';
        else if (cat === 'equip') W.sub = 'tools';
        else if (cat === 'weapons' || cat === 'gear') { W.sub = 'weapons'; W.gearCat = cat; }
        else { W.sub = 'clothing'; W.cat = cat; }
        W.limit = WD_PAGE; W.q = ''; W.partKind = ''; wdRender(true); return;
      }
      if (a === 'wd-gearcat') { W.sub = 'weapons'; W.gearCat = b.dataset.cat === 'gear' ? 'gear' : 'weapons'; W.limit = WD_PAGE; W.q = ''; W.partKind = ''; wdRender(true); return; }
      if (a === 'wd-gun') { W.gun = b.dataset.gun; W.limit = WD_PAGE; W.q = ''; W.partKind = ''; const m = $('#wd-main'); if (m) m.innerHTML = wdMain(s); $(`[data-act="wd-gun"][data-gun="${CSS.escape(W.gun)}"]`)?.focus({preventScroll: true}); return; }
      if (a === 'wd-partkind') { W.partKind = b.dataset.kind || ''; W.limit = WD_PAGE; const m = $('#wd-main'); if (m) m.innerHTML = wdMain(s); $(`[data-act="wd-partkind"][data-kind="${CSS.escape(W.partKind)}"]`)?.focus({preventScroll: true}); return; }
      if (a === 'wd-view') {
        const v = b.dataset.value === 'list' ? 'list' : 'grid';
        if (W.view === v) return;
        W.view = v;
        $$('[data-act="wd-view"]').forEach(el => el.setAttribute('aria-pressed', String(el.dataset.value === v)));
        const m = $('#wd-items'); if (m) m.innerHTML = wdList(s);
        return;
      }
      if (a === 'wd-offilter') { W.ofFilter = b.dataset.filter || 'all'; wdRender(true); $(`[data-act="wd-offilter"][data-filter="${CSS.escape(W.ofFilter)}"]`)?.focus({preventScroll: true}); return; }
      if (a === 'wd-more') { W.limit += WD_PAGE * 3; const m = $('#wd-items'); if (m) m.innerHTML = wdList(s); return; }
      if (a === 'wd-all') { wdAddAll(s.file, W.who, wdActiveCat(), W.gun); wdRender(true); return; }
      if (a === 'wd-everything') { wdAddAll(s.file, b.dataset.who, 'all'); wdRender(true); return; }
      if (a === 'wd-clothing') { wdAddClothing(s.file); wdRender(true); return; }
      if (a === 'wd-fix-variants') {              // stage or unstage making the owned weapon variants equippable
        if (d.fixVariants) delete d.fixVariants; else d.fixVariants = true;
        wdRender(true);
        return;
      }
      if (a === 'wd-fix-inventory') {             // stage or unstage repairing a character's inventory (invrepair.py)
        const who = b.dataset.who, cur = new Set(d.fixInventory || []);
        if (cur.has(who)) cur.delete(who); else cur.add(who);
        if (cur.size) d.fixInventory = [...cur]; else delete d.fixInventory;
        wdRender(true);
        return;
      }
      if (a === 'wd-remove-shops') {              // stage or unstage removing a character's shop cosmetics (hair, make-up, tattoos)
        const who = b.dataset.who, rem = S.items[s.file]?.removable?.[who];
        if (rem && rem.count) {
          const on = rem.items.every(i => d.removeItems[`${who}:${i}`]);
          for (const i of rem.items) { const k = `${who}:${i}`; if (on) delete d.removeItems[k]; else d.removeItems[k] = {owner: who, item: i}; }
        }
        wdRender(true);
        return;
      }
      const drop = p => { for (const [k, x] of Object.entries(d.items || {})) if (p(x)) delete d.items[k]; };
      if (a === 'wd-none') {
        const cat = wdActiveCat();
        const ids = new Set(wdFiltered(s.file, W.who, cat, W.gun).map(e => e.id));
        drop(x => x.owner === W.who && ids.has(x.item) && (cat !== 'gear' || x.gun === W.gun));
        if (cat === 'weapons') for (const id of ids) wdSet(s.file, W.who, WDX.byId.get(id), '', false);
      }
      if (a === 'wd-clear-all') { drop(x => x.owner === b.dataset.who); if (d.outfits) delete d.outfits[b.dataset.who]; }
      wdRender(true);
      return;
    }
    if (a.startsWith('ga-')) {                  // Garage
      const s = slotOf(S.slot), G = s && S.garage[s.file];
      if (!G || G.failed || G.problem) return;
      const g = gaDraft(s.file), list = () => { const m = $('#ga-models'); if (m) m.innerHTML = gaModelList(s, gaPlan(s.file), gaCanAdd(s.file, gaPlan(s.file))); };
      if (a === 'ga-sub') {
        const sub = b.dataset.sub;
        if (['mine', 'add', 'special', 'props'].includes(sub)) { S.ga.sub = sub; gaRender(); $(`#ga-tab-${sub}`)?.focus({preventScroll: true}); }
        return;
      }
      if (a === 'ga-gfilter') { S.ga.garageKey = b.dataset.key || ''; gaRender(); return; }
      if (a === 'ga-lfilter') { S.ga.looseFilter = b.dataset.filter || ''; gaRender(); return; }
      if (a === 'ga-pfilter') { S.ga.propFilter = b.dataset.filter || 'all'; gaRender(); return; }
      if (a === 'ga-add') {
        if (S.ga.replaceFor && S.ga.replaceFor.file === s.file) {
          const spot = S.ga.replaceFor.spot;
          gaReplacePick(s.file, b.dataset.id, b.dataset.police === '1', b.dataset.variant || '');
          S.ga.sub = 'mine'; S.ga.garageKey = ''; S.ga.mineQ = '';
          gaRender();
          const li = document.getElementById(gaSid(spot));
          if (li) { li.scrollIntoView({block: 'center', behavior: motionOK() ? 'smooth' : 'auto'}); li.focus({preventScroll: true}); }
          return;
        }
        if (!gaAdd(s.file, b.dataset.id, b.dataset.police === '1', b.dataset.variant || '')) toast('No free spot. Give a garage under Garages and properties first.'); gaRender(); return;
      }
      if (a === 'ga-customize') {               // toggle the Customize workshop panel for a parked car
        const spot = b.dataset.spot, ok = `${s.file}:${spot}`;
        S.ga.open[ok] = !S.ga.open[ok];
        gaRender();
        $(`[data-act="ga-customize"][data-spot="${CSS.escape(spot)}"]`)?.focus({preventScroll: true});
        return;
      }
      if (a === 'ga-up-car-all' || a === 'ga-up-car-clear') {
        const k = b.dataset.key, v = (G.vehicles || []).find(x => x.key === k);
        if (a === 'ga-up-car-all' && v?.upgrades?.canAdd?.length) g.upgrades[k] = [...v.upgrades.canAdd];
        else delete g.upgrades[k];
        gaTidy(s.file); gaRender();
        return;
      }
      if (a === 'ga-untag') {                   // clear (or keep) the red tag flag of one added car
        const k = b.dataset.key;
        if (g.untag[k]) delete g.untag[k]; else g.untag[k] = true;
        gaTidy(s.file); gaRender();
        $(`[data-act="ga-untag"][data-key="${CSS.escape(k)}"]`)?.focus({preventScroll: true});
        return;
      }
      if (a === 'ga-untrack') {                 // take out (or keep) one parked car's tracker
        const k = b.dataset.key;
        if (g.untrack[k]) delete g.untrack[k]; else g.untrack[k] = true;
        gaTidy(s.file); gaRender();
        $(`[data-act="ga-untrack"][data-key="${CSS.escape(k)}"]`)?.focus({preventScroll: true});
        return;
      }
      if (a === 'ga-untag-all' || a === 'ga-untag-none') {
        for (const v of G.vehicles || []) if (v.untagEdit && v.key) { if (a === 'ga-untag-all') g.untag[v.key] = true; else delete g.untag[v.key]; }
        gaTidy(s.file); gaRender();
        return;
      }
      if (a === 'ga-plate-reset') {
        delete g.plates[b.dataset.key];
        gaTidy(s.file); gaRender();
        return;
      }
      if (a === 'ga-up-all' || a === 'ga-up-clear') {
        const plan = gaPlan(s.file);
        for (const o of plan.spots.values()) {
          const v = o.car?.v;
          if (!v || !v.upgradeEdit || !v.key || g.remove[o.id] || g.replace[o.id]) continue;
          if (a === 'ga-up-all' && v.upgrades?.canAdd?.length) g.upgrades[v.key] = [...v.upgrades.canAdd];
          else if (a === 'ga-up-clear') delete g.upgrades[v.key];
        }
        gaTidy(s.file); gaRender();
        return;
      }
      if (a === 'ga-rmcar') {                   // take a parked car out of the save (or keep it); the keyboard stays near it
        const spot = b.dataset.spot;
        if (!g.remove[spot] && gaOnlyCar(s.file, gaCarAt(s.file, spot).v) && !confirm(T(GA_ONLY_CAR))) return;
        if (g.remove[spot]) delete g.remove[spot];
        else { const car = gaCarAt(s.file, spot); g.remove[spot] = {spot, ident: b.dataset.ident || spot, model: car.v?.model, label: car.label};
          if (car.v) delete g.remove[gaLooseId(car.v)];
          delete g.replace[spot]; delete S.ga.open[`${s.file}:${spot}`];
          if (car.v?.key) { delete g.plates[car.v.key]; delete g.upgrades[car.v.key]; }
          if (S.ga.replaceFor?.spot === spot) S.ga.replaceFor = null; }
        gaTidy(s.file); gaRender();
        ($(`[data-act="ga-rmcar"][data-spot="${CSS.escape(spot)}"]`) || $('#ga-mine-q') || $('[data-ga-q]'))?.focus({preventScroll: true});
        return;
      }
      if (a === 'ga-rmloose') {                 // take a phone / personal / non-garage car out of the save (or keep it)
        const rid = b.dataset.rid;
        if (!g.remove[rid] && gaOnlyCar(s.file, gaLooseCar(s.file, rid).v) && !confirm(T(GA_ONLY_CAR))) return;
        if (g.remove[rid]) delete g.remove[rid];
        else { const car = gaLooseCar(s.file, rid); g.remove[rid] = {rid, ident: b.dataset.ident || rid, model: car.v?.model, label: car.label, from: car.from};
          if (car.v?.spotId) delete g.remove[car.v.spotId]; }
        gaTidy(s.file); gaRender();
        ($(`[data-act="ga-rmloose"][data-rid="${CSS.escape(rid)}"]`) || $('#ga-mine-q') || $('[data-ga-q]'))?.focus({preventScroll: true});
        return;
      }
      if (a === 'ga-replace') {                 // choose a model for this car's spot; switches straight to Add a car
        const spot = b.dataset.spot, on = S.ga.replaceFor?.file === s.file && S.ga.replaceFor.spot === spot;
        if (on) S.ga.replaceFor = null;
        else { const car = gaCarAt(s.file, spot); S.ga.replaceFor = {file: s.file, spot, ident: b.dataset.ident || spot, label: car.label};
          delete g.remove[spot]; delete S.ga.open[`${s.file}:${spot}`];
          if (car.v?.key) { delete g.plates[car.v.key]; delete g.upgrades[car.v.key]; }
          S.ga.sub = 'add'; }
        gaRender();
        if (!on) { $('#ga-replace-bar')?.scrollIntoView({block: 'center', behavior: motionOK() ? 'smooth' : 'auto'}); $('#ga-q')?.focus({preventScroll: true}); }
        return;
      }
      if (a === 'ga-repl-cancel') {
        const spot = S.ga.replaceFor?.spot; S.ga.replaceFor = null; S.ga.sub = 'mine'; gaRender();
        ((spot && $(`[data-act="ga-replace"][data-spot="${CSS.escape(spot)}"]`)) || $('#ga-mine-q'))?.focus({preventScroll: true});
        return;
      }
      if (a === 'ga-repl-undo') {               // keep the car that was going to be replaced
        const spot = b.dataset.spot; delete g.replace[spot]; gaTidy(s.file); gaRender();
        ($(`[data-act="ga-replace"][data-spot="${CSS.escape(spot)}"]`) || $('[data-ga-q]'))?.focus({preventScroll: true});
        return;
      }
      if (a === 'ga-remove') {                  // the keyboard goes to the next car's Remove, else to the search
        const all = $$('[data-act="ga-remove"]'), i = all.indexOf(b);
        delete g.add[b.dataset.key]; gaTidy(s.file); gaRender();
        const left = $$('[data-act="ga-remove"]');
        (left[Math.min(i, left.length - 1)] || $('[data-ga-q]'))?.focus({preventScroll: true});
        return;
      }
      if (a === 'ga-cls') { S.ga.cls = b.dataset.cat; S.ga.limit = GA_PAGE; S.ga.q = ''; gaRender(); return; }
      if (a === 'ga-view') {
        const v = b.dataset.value === 'list' ? 'list' : 'grid';
        if (S.ga.view === v) return;
        S.ga.view = v;
        $$('[data-act="ga-view"]').forEach(el => el.setAttribute('aria-pressed', String(el.dataset.value === v)));
        list();
        return;
      }
      if (a === 'ga-here') {                    // the next car goes to this spot; switches straight to Add a car
        const spot = b.dataset.spot, on = S.ga.target?.file === s.file && S.ga.target.spot === spot;
        S.ga.target = on ? null : {file: s.file, spot};
        if (!on) S.ga.sub = 'add';
        gaRender();
        if (!on) { $('#ga-target')?.scrollIntoView({block: 'center', behavior: motionOK() ? 'smooth' : 'auto'}); $('#ga-q')?.focus({preventScroll: true}); }
        return;
      }
      if (a === 'ga-target-clear') {            // back to the first free spot
        S.ga.target = null; gaRender();
        $('#ga-q')?.focus({preventScroll: true});
        return;
      }
      if (a === 'ga-goto') {                    // a car's "parked here" link: jump to Your garages and focus its spot card
        const spot = b.dataset.spot;
        if (S.ga.sub !== 'mine' || S.ga.garageKey || S.ga.mineQ) {
          S.ga.sub = 'mine'; S.ga.garageKey = ''; S.ga.mineQ = ''; gaRender();
        }
        const li = document.getElementById(gaSid(spot));
        if (li) { li.scrollIntoView({block: 'center', behavior: motionOK() ? 'smooth' : 'auto'}); li.focus({preventScroll: true}); }
        return;
      }
      if (a === 'ga-more') { S.ga.limit += GA_PAGE * 3; list(); return; }
      if (a === 'ga-ed' || a === 'ga-ed-undo') {   // the keyboard stays on the edition car: on Undo, then on its first Add
        const id = b.dataset.id;
        if (a === 'ga-ed') gaPut(g, {model: id, edition: true, record: b.dataset.value === 'donor' ? 'donor' : 'none'}); else delete g.add['e:' + id];
        gaTidy(s.file); gaRender();
        $(`[data-act="${a === 'ga-ed' ? 'ga-ed-undo' : 'ga-ed'}"][data-id="${CSS.escape(id)}"]`)?.focus({preventScroll: true});
        return;
      }
      return;
    }
    if (a === 'tp-spot') { tpPickSpot(b.dataset.id); return; }   // Teleport: a named spot, the marker moves there
    if (a === 'tpm-zoom') {                         // Teleport map: zoom in or out, straight down, the save's position, the whole map
      const M = S.tpMap, z = b.dataset.z;
      if (!M?.view) return;
      if (z === 'in' || z === 'out') M.zoom(z === 'in' ? 1.5 : 1 / 1.5); else M.view(z === 'fit' ? 'all' : z);
      return;
    }
    if (a === 'sd-home') { S.sd[S.slot].cur = null; S.sd[S.slot].node = null; S.mainKey = ''; renderMain(); return; }
    if (a === 'sd-open') { sdOpen(S.slot, b.dataset.section, JSON.parse(b.dataset.path), b.dataset.label, false); return; }
    if (a === 'sd-more') { const c = S.sd[S.slot].cur; sdOpen(S.slot, c.section, c.path, null, true); return; }
    if (a === 'tp-fill') {                          // Teleport: the custom fields start from the marker or the save's position
      const s = slotOf(S.slot), P = s && S.world[s.file]?.teleport, st = s && tpx(s.file);
      if (!P || P.problem) return;
      const x = st.m && st.res && !st.problem ? st.res : P.position;
      if (!x) return;
      const box = b.closest('.tp-custom'), r = v => String(Math.round(v * 100) / 100);
      const z = Math.max(P.bounds.z[0], x.z - P.lift);    // the lift is added again when it is written
      for (const [a, v] of [['x', x.x], ['y', x.y], ['z', z]]) box.querySelector(`[data-tp="${a}"]`).value = r(v);
      onTeleport(box.querySelector('[data-tp="x"]'));
      return;
    }
    if (a === 'world-fill' || a === 'world-undo') {
      const s = slotOf(S.slot), w = S.world[s.file], d = draftOf(s.file).world, what = b.dataset.what, who = b.dataset.who;
      if (what === 'levels' || what === 'everything') {   // one character's strength, cardio and focus, to the highest
        const c = w.levels?.characters?.find(x => x.key === who), all = d.levels || {}, ch = {};
        for (const a of LEVELS) { const x = c?.levels?.[a]; if (x && (x.value !== x.max || x.stuck)) ch[a] = x.max; }
        if (Object.keys(ch).length) all[who] = ch; else delete all[who];
        if (Object.keys(all).length) d.levels = all; else delete d.levels;
      } else if (what === 'levelsFix') {          // a level stuck past what Save Garage writes: its top, in both places (levels.py)
        const c = w.levels?.characters?.find(x => x.key === who), all = d.levels || {}, ch = all[who] || {};
        for (const a of LEVELS) { const x = c?.levels?.[a]; if (x?.stuck) ch[a] = x.max; }
        if (Object.keys(ch).length) all[who] = ch;
        if (Object.keys(all).length) d.levels = all;
      } else if (what === 'capacities') {         // one character's four bars, each to the maximum the game writes
        const c = w.growth?.characters?.find(x => x.key === who), all = d.growth || {}, ch = {};
        if (a === 'world-fill') for (const q of CAPACITIES) { const x = c?.capacities?.[q]; if (x && (x.value !== x.max || x.consistent === false)) ch[q] = x.max; }
        if (Object.keys(ch).length) all[who] = ch; else delete all[who];
        if (Object.keys(all).length) d.growth = all; else delete d.growth;
      } else if (who) {                           // one character's special meter, skills or vest
        const ch = d[who] || {}, c = w.player.characters.find(x => x.key === who);
        if (a === 'world-undo') delete ch[what];
        else if (what === 'skills') { const to = Number(b.dataset.to); if (to > Math.min(...c.skills)) ch.skills = to; else delete ch.skills; }
        else {
          ch[what] = what === 'meter' ? 'full' : true;
          if (what === 'wearVest') delete ch.vest; else if (what === 'vest') delete ch.wearVest;   // wear includes the armour the plain vest edit adds, so the two are one choice
          if (what === 'removeVest') { delete ch.vest; delete ch.wearVest; }                     // removing the vest and adding or wearing it contradict
          else if (what === 'vest' || what === 'wearVest') delete ch.removeVest;
        }
        if (Object.keys(ch).length) d[who] = ch; else delete d[who];
      } else if (what === 'fog') { if (a === 'world-fill') d.fog = 'known'; else delete d.fog; }
      else if (what === 'fogLeave') { const r = $('#w-fog-leave')?.value; if (r) d.fog = {leave: r}; }   // fog.py's leave-one choice
      else if (what === 'teleport') { delete d.teleport; const st = tpx(s.file); st.m = st.res = st.problem = st.mode = st.raw = null; }
      else if (what === 'relationshipForce') { if (a === 'world-fill') d.relationshipForce = true; else delete d.relationshipForce; }
      else if (what === 'health') d.health = w.healthMax;
      else if (a === 'world-fill') d.armour = 'full';
      else delete d.armour;
      if (what === 'everything') {                // also fill the four bars and the special meter for that character
        const c = w.growth?.characters?.find(x => x.key === who), all = d.growth || {}, ch = {};
        for (const q of CAPACITIES) { const x = c?.capacities?.[q]; if (x && (x.value !== x.max || x.consistent === false)) ch[q] = x.max; }
        if (Object.keys(ch).length) all[who] = ch; else delete all[who];
        if (Object.keys(all).length) d.growth = all; else delete d.growth;
        const cur = w.player?.characters?.find(x => x.key === who);
        if (cur && cur.meter < (w.player.meterFull ?? 100)) {
          const pc = d[who] || {}; pc.meter = 'full'; d[who] = pc;
        }
      }
      S.mainKey = ''; renderMain(); renderPending(); renderCounts();
      return;
    }
    if (a === 'stunts' || a === 'stunts-undo') {
      const file = S.slot, sel = new Set(S.stuntSel[file] || []);
      const g = b.dataset.group;
      if (a === 'stunts-undo') sel.delete(g);
      else if (g === 'all') for (const x of S.comp[file].stunts.groups) { if (x.done < x.count) sel.add(x.id); }
      else sel.add(g);
      setStunts(file, [...sel]);
      return;
    }
    if (a === 'fillall') {                       // each ammo type with a known full load, to that load
      for (const w of $$(`.inputs[data-scope="${b.dataset.scope}"]`)) {
        const input = w.querySelector('input[type="number"]');
        const to = input && input.dataset.full;
        if (to) { input.value = to; onEdit(input); }
      }
      return;
    }
    if (a === 'reload') { const f = S.slot; delete S.detail[f]; delete S.stats[f]; delete S.comp[f]; delete S.world[f]; delete S.sd[f]; delete S.preview[f]; delete S.items[f]; delete S.garage[f]; eqForget(f); oeForget(f);
      if (S.catalog?.failed) S.catalog = null; if (S.garments?.failed) { S.garments = null; GMX = null; } S.outfitArt = null; S.mainKey = ''; renderMain(); return; }
    if (a === 'more') { S.find.limit += 300; $('#allrows').innerHTML = allRows(slotOf(S.slot)); return; }
    if (a === 'review') { S.reviewOpen = !S.reviewOpen; renderPending(); return; }
    if (a === 'discard') {
      const s = slotOf(S.slot);
      delete S.drafts[s.file]; delete S.stuntSel[s.file]; delete S.stuntKeys[s.file]; seedDraft(s); S.mainKey = ''; renderMain(); renderPending(); return;
    }
    if (a === 'copy-open' || a === 'copy-cancel') { S.copyOpen = a === 'copy-open' && !S.copyOpen; renderPending(); return; }
    if (a === 'copy-open-manual') {             // from the Autosave's size note: Copy to other saves, a lone manual save picked
      const manual = otherSlots(S.state, slotOf(S.slot)).filter(x => x.file !== AUTOSAVE);
      S.copyOpen = true;
      if (manual.length === 1) S.copyTo[manual[0].file] = true;
      renderPending();
      pendingEl.querySelector('.copy-panel')?.scrollIntoView({block: 'nearest'});
      return;
    }
    if (a === 'copy-all') { for (const x of otherSlots(S.state, slotOf(S.slot))) S.copyTo[x.file] = true; renderPending(); return; }
    if (a === 'copy-run') {
      const s = slotOf(S.slot), to = otherSlots(S.state, s).map(x => x.file).filter(f => S.copyTo[f]);
      if (!to.length) { toast('Pick at least one save to copy to.'); return; }
      S.copyBusy = true; renderPending();
      api('/api/copy-edits', {from: s.file, to, edits: draftList(draftOf(s.file))}).then(out => {
        let copied = 0, left = 0;
        for (const [f, r] of Object.entries(out.results || {})) {
          if (r.error || !r.count) { left += (r.skipped || []).length; continue; }
          mergeDraft(f, r.edits); copied++; left += (r.skipped || []).length;
        }
        S.copyBusy = false; S.copyOpen = false; S.copyTo = {};
        const leftOut = left === 1 ? ' 1 edit didn’t fit a save and was left out.' : left > 1 ? ` ${left} edits didn’t fit a save and were left out.` : '';
        toast(!copied ? 'Nothing to copy: those saves already have these edits, or don’t have what they change.'
          : (copied === 1 ? 'Copied to 1 save.' : `Copied to ${copied} saves.`) + leftOut);
        renderPending(); renderCounts();
      }).catch(e => { S.copyBusy = false; renderPending(); toast(ERR[e.code] || ERR.internal); });
      return;
    }
    if (a === 'save-all') {
      if (mustSignIn(S.state)) { goSignIn('edit'); return; }
      const items = dirtySlots(S.state).map(x => ({slot: x.file, ...draftList(draftOf(x.file))}));
      if (items.length) act('/api/patch-many', {items, ...(xboxUI() ? {selectionId: S.state.selectionId} : {})});
      return;
    }
    if (a === 'save') { saveCurrentSlot(); }
  });

  function saveCurrentSlot() {
    const s = slotOf(S.slot);
    if (!s) return false;
    const d = draftList(draftOf(s.file));
    const none = !d.money.length && !d.ammo.length && !d.stats.length && !Object.keys(d.world).length && !d.raw.length && !compCount(d.completion, s.file) && !gunCount(d.guns) && !d.items?.add?.length && !d.removeItems?.remove?.length && !d.fixVariants && !d.fixInventory && !d.garage && !d.consumables && !d.missingAmmo && !d.outfits && !d.equip && !d.outfitEditor && !d.storyHair;
    if (none && !s.modified) return false;
    if (none) {
      // this save's original only: the other saves keep their edits, saved or not
      if (confirm(T('You removed every edit for this save. Put its original back instead?'))) act('/api/restore', {selectionId: S.state.selectionId, slot: s.file}, () => dropDrafts([s.file]));
      return false;
    }
    if (mustSignIn(S.state)) { goSignIn('edit'); return false; }   // the drafts stay here while signing in
    const stuntKeys = S.stuntKeys[s.file] || new Set();
    const risky = d.stats.some(c => !stuntKeys.has(`${c.group}:${c.row}`) && !(S.detail[s.file]?.featured || []).some(f => f.entries.some(e => e.group === c.group && e.row === c.row)));
    if (risky && !confirm(T('Some of these edits come from All stats, where most values have unknown meanings and can break the save. Keep the originals backed up and check the save loads. Continue?'))) return false;
    act('/api/patch', {slot: s.file, selectionId: S.state.selectionId, ...d});
    return true;
  }

  // the Garage's select options are translated as they are drawn (the page's translation leaves options alone): drawn
  // again when the language changes
  new MutationObserver(() => { if (S.state && S.tab === 'garage' && $('#ga-sum')) gaRender(); })
    .observe(document.documentElement, {attributes: true, attributeFilter: ['lang']});
  $('#passed').addEventListener('click', () => { $('#passed').hidden = true; });
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && !$('#passed').hidden) { $('#passed').hidden = true; return; }   // "Edits saved" closes on Escape too
    if (e.key === 'Escape' && e.target.type === 'search' && !e.target.value) { e.target.blur(); return; }
    if (e.key === '/' && !e.ctrlKey && !e.metaKey && !e.altKey && !$('dialog[open]')) {
      const tag = e.target.tagName;
      if (tag !== 'INPUT' && tag !== 'TEXTAREA' && tag !== 'SELECT' && !e.target.isContentEditable) {
        const box = $('input[type="search"]', main);
        if (box && box.offsetParent !== null) { e.preventDefault(); box.focus(); box.select(); return; }
      }
    }
    if (e.target.dataset?.half) { gaPlateKey(e); return; }                                      // between a plate's halves
    // the section buttons and sub-tabs are tabs: the arrow keys, Home and End move between them, Enter or Space opens one
    const t = e.target.closest?.('.round[role="tab"], .ga-tab[role="tab"]');
    if (!t || !['ArrowRight', 'ArrowLeft', 'Home', 'End'].includes(e.key)) return;
    const list = t.closest('[role="tablist"]');
    const tabs = list ? $$('[role="tab"]', list) : $$('.round[role="tab"]'), i = tabs.indexOf(t), back = (e.key === 'ArrowLeft') !== (document.documentElement.dir === 'rtl');
    const next = e.key === 'Home' ? 0 : e.key === 'End' ? tabs.length - 1 : (i + (back ? -1 : 1) + tabs.length) % tabs.length;
    e.preventDefault(); tabs[next].focus();
  });
  // pointer light: the bank card's sheen and the masthead's art follow a mouse (not touch, not under reduced motion)
  document.addEventListener('pointermove', e => {
    if (e.pointerType !== 'mouse' || !motionOK()) return;
    const card = e.target.closest?.('[data-sheen]');
    if (card) { const r = card.getBoundingClientRect(); card.style.setProperty('--mx', ((e.clientX - r.left) / r.width * 100).toFixed(1) + '%'); card.style.setProperty('--my', ((e.clientY - r.top) / r.height * 100).toFixed(1) + '%'); }
  });
  (() => {
    const mast = $('#mast');
    let to = 0, x = 0, raf = 0;
    const step = () => { x += (to - x) * .12; mast.style.setProperty('--drift', x.toFixed(2) + 'px'); raf = Math.abs(to - x) > .05 ? requestAnimationFrame(step) : 0; };
    const aim = v => { to = v; if (!raf) raf = requestAnimationFrame(step); };
    mast.addEventListener('pointermove', e => { if (e.pointerType !== 'mouse' || !motionOK()) return; const r = mast.getBoundingClientRect(); aim((.5 - (e.clientX - r.left) / r.width) * 16); });
    mast.addEventListener('pointerleave', () => aim(0));
  })();
  $('#quit').addEventListener('click', () => {
    if (!confirm(T('Quit Save Garage? Edits you haven\u2019t saved here are lost.'))) return;
    api('/api/quit', {}).then(() => { document.body.innerHTML = '<main id="main"><section class="title-card"><h1>Save Garage has closed</h1><p>You can close this tab.</p></section></main>'; })
      .catch(e => toast(ERR[e.code] || ERR.internal));
  });

  let oeTimer = 0;                                 // the Outfit editor's catalogue search, as you type (keeps the caret)
  document.addEventListener('input', e => {
    const el = e.target;
    if (el.dataset?.eqQ !== undefined) {
      clearTimeout(oeTimer);
      oeTimer = setTimeout(() => { EQ.q = el.value; const pos = el.selectionStart; wdRender(true);
        const n = $('[data-eq-q]'); if (n) { n.focus(); n.setSelectionRange(pos, pos); } }, 250);
      return;
    }
    if (el.dataset?.oe !== 'q') return;
    clearTimeout(oeTimer);
    oeTimer = setTimeout(() => { OE.q = el.value; const pos = el.selectionStart; wdRender(true);
      const n = $('[data-oe="q"]'); if (n) { n.focus(); n.setSelectionRange(pos, pos); } }, 250);
  });
  document.addEventListener('change', e => {
    const el = e.target;
    if (el.hasAttribute('data-local-folder')) {      // a folder: its save files go up as one zip, to see what it holds
      const files = Array.from(el.files);
      el.value = '';
      if (files.length) folderUpload(files);
      return;
    }
    if (el.hasAttribute('data-local-open')) {        // a file of any platform, or a zip
      const file = el.files[0]; el.value = '';
      S.sendIntent = false;
      if (file) openAnyFile(file, file.name);
      return;
    }
    if (el.hasAttribute('data-send-open')) {         // "Already have a save for your PS5?": open it straight to Send back
      const file = el.files[0]; el.value = '';
      S.sendIntent = true;
      if (file) openAnyFile(file, file.name); else S.sendIntent = false;
      return;
    }
    // an encrypted PS5 save (jailbroken PS5 or no Data Transfer): its image or a zip, or the folder it is in
    if (el.hasAttribute('data-enc-open')) { const file = el.files[0]; el.value = ''; if (file) encFile(file, file.name); return; }
    if (el.hasAttribute('data-enc-folder')) { const files = Array.from(el.files); el.value = ''; if (files.length) encFolder(files); return; }
    // saves from other platforms: the key file, where a file comes from, and where an edited save goes
    if (el.hasAttribute('data-keys-file')) { const file = el.files[0]; el.value = ''; if (file) keysAction('file', file); return; }
    if (el.hasAttribute('data-plat-from') && S.found) { S.found.from = el.value; platRedraw(); return; }
    if (el.dataset.platBase !== undefined) { const file = el.files[0]; el.value = ''; if (file) platBaseFile(el.dataset.platBase, file); return; }
    if (el.dataset.platBaseFolder !== undefined) { const files = Array.from(el.files); el.value = ''; if (files.length) platBaseFolder(el.dataset.platBaseFolder, files); return; }
    if (el.dataset.platDest !== undefined || el.dataset.platHow !== undefined || el.dataset.platSlot !== undefined) {
      const where = el.dataset.platDest ?? el.dataset.platHow ?? el.dataset.platSlot, P = platState(where);
      if (el.dataset.platDest !== undefined) { P.dest = el.value; P.error = null; }
      else if (el.dataset.platHow !== undefined) { P.how = el.value; P.error = null; }
      else P.slot = el.value;
      platRedraw();
      return;
    }
    if (el.dataset && el.dataset.copyTo !== undefined) { S.copyTo[el.dataset.copyTo] = el.checked; }
    if (el.hasAttribute('data-reuse-download')) S.reuse = el.checked;
    if (el.hasAttribute('data-ipv4-send')) { S.ipv4 = el.checked; try { localStorage.setItem(IPV4_KEY, el.checked ? '1' : '0'); } catch {} }
    if (el.hasAttribute('data-global-ipv6')) { S.globalIpv6 = el.checked; try { localStorage.setItem(GLOBAL_IPV6_KEY, el.checked ? '1' : '0'); } catch {} }
    if (el.hasAttribute('data-overwrite-send')) { S.overwrite = el.checked; const up = $('[data-act="upload"]'); if (up) up.disabled = !((S.deleted || S.overwrite) && !running()); }
    if (el.checked && el.nextElementSibling?.classList.contains('track')) ignite(el.nextElementSibling);   // a switch lights up when turned on
  });

  document.addEventListener('input', e => {
    const el = e.target;
    if (el.dataset.edit && el.type !== 'checkbox') onEdit(el);
    if (el.dataset.world) onWorld(el);
    if (el.dataset.tp) onTeleport(el);
    if (el.dataset.tpQ !== undefined) {             // Teleport: the named spots, as you type
      const s = slotOf(S.slot), P = s && tpTeleport(s);
      if (P) { const st = tpx(s.file); st.q = el.value; const list = $('#tp-list'); if (list) list.innerHTML = tpList(P, st, draftOf(s.file).world.teleport); }
    }
    if (el.dataset.raw && el.type !== 'checkbox') onRaw(el);
    if (el.hasAttribute('data-enc-account')) {      // the account an encrypted save is encrypted for: checked as it is typed
      encState().account = el.value;
      const ok = /^[0-9a-fA-F]{16}$/.test(el.value.trim());
      for (const n of $$('[data-enc-bad]')) n.hidden = ok;
      for (const btn of $$('[data-act="enc-export"]')) btn.disabled = !ok || running() || !S.state?.encryptedCrypto;
    }
    if (el.dataset.wdQ !== undefined) {
      S.wd.q = el.value; S.wd.limit = WD_PAGE;
      clearTimeout(S.wdT);
      S.wdT = setTimeout(() => { const m = $('#wd-items'), s = slotOf(S.slot); if (m && s) { m.innerHTML = wdList(s); wdButtons(s); } }, 160);
    }
    if (el.dataset.ofQ !== undefined) {
      S.wd.ofQ = el.value;
      clearTimeout(S.ofT);
      S.ofT = setTimeout(() => {
        const s = slotOf(S.slot), pos = el.selectionStart;
        if (s) { wdRender(true); const n = $('[data-of-q]'); if (n) { n.focus(); n.setSelectionRange(pos, pos); } }
      }, 160);
    }
    if (el.dataset.gaPlate !== undefined || el.dataset.gaPickPlate !== undefined) gaPlateInput(el, true, e.isComposing, e.inputType);
    if (el.dataset.gaQ !== undefined) {
      S.ga.q = el.value; S.ga.limit = GA_PAGE;
      clearTimeout(S.gaT);
      S.gaT = setTimeout(() => { const m = $('#ga-models'), s = slotOf(S.slot); if (m && s && S.garage[s.file]) { const plan = gaPlan(s.file); m.innerHTML = gaModelList(s, plan, gaCanAdd(s.file, plan)); } }, 160);
    }
    if (el.dataset.gaMineQ !== undefined) {
      S.ga.mineQ = el.value;
      clearTimeout(S.gaMT);
      S.gaMT = setTimeout(() => { const m = $('#ga-mine-body'), s = slotOf(S.slot); if (m && s && S.garage[s.file]) m.innerHTML = gaMineBody(s, gaPlan(s.file)); }, 120);
    }
    if (el.dataset.smQ !== undefined) {
      S.sm.q = el.value;
      const box = $('#sm-list'), s = slotOf(S.slot);
      if (box && s) box.innerHTML = smListHtml(s);
    }
    if (el.dataset.find === 'q') {
      S.find.q = el.value; S.find.limit = 150;
      clearTimeout(S.findT);
      S.findT = setTimeout(() => { const box = $('#allrows'); if (box) box.innerHTML = allRows(slotOf(S.slot)); }, 160);
    }
  });

  document.addEventListener('change', e => {
    const el = e.target;
    if (el.dataset.worldProfile !== undefined) { onProfilePick(el); return; }   // World: the criminal profile pick
    if (el.dataset.tpLevel !== undefined) {         // Teleport: street level, lowest level or upper floor, for the marker as it is and the next one
      const st = tpx(S.slot);
      st.level = el.value;
      if (st.mode === 'marker' && st.m) tpSetMarker(S.slot, st.m.x, st.m.y);
      return;
    }
    if (el.dataset.gun && el.type === 'checkbox') onGun(el);
    if (el.dataset.arm && el.type === 'checkbox') onArmory(el);
    if (el.dataset.wdItem !== undefined && el.type === 'checkbox') onWardrobe(el);
    if (el.dataset.of !== undefined && el.type === 'checkbox') onOutfitBox(el);
    if (el.dataset.ofPhoto !== undefined && el.files?.[0]) { oaUpload(el.dataset.ofPhoto, el.files[0]); el.value = ''; return; }
    if (el.dataset.ofSlot !== undefined) onOutfitSlot(el);
    if (el.dataset.oe !== undefined) onOutfitEditorChange(el);
    if (el.dataset.eqOpt !== undefined && el.type === 'checkbox') { const s = slotOf(S.slot); if (s) { const d = draftOf(s.file); d.equip ||= {}; (d.equip[S.wd.who] ||= {equip: [], unequip: []})[el.dataset.eqOpt] = el.checked; } }       // no re-render: the typed hash stays
    if (el.dataset.shStyle !== undefined || el.dataset.shColour !== undefined) onStoryHair(el);   // Story hairstyles (Lucia)
    if (el.dataset.wdHairmulti !== undefined) {   // the override of one hairstyle per edit; off again keeps the latest pick only
      S.wd.hairMulti = el.checked;
      const s = slotOf(S.slot);
      if (s && !el.checked) for (const who of ['lucia', 'jason']) { const last = wdPicks(s.file, who).filter(p => WDX?.byId.get(p.item)?.cat === 'hair').pop(); if (last) wdHairTrim(s.file, who, last.item); }
      wdRender(true);
      $('[data-wd-hairmulti]')?.focus();
    }
    if (el.dataset.wdStory !== undefined) { S.wd.story = el.checked; wdRender(true); $('[data-wd-story]')?.focus(); }
    if (el.dataset.wdWatch !== undefined) { S.wd.watch = el.checked; wdRender(true); $('[data-wd-watch]')?.focus(); }
    if (el.dataset.wdGame !== undefined) { S.wd.game = el.checked; S.wd.limit = WD_PAGE; const m = $('#wd-main'), s = slotOf(S.slot); if (m && s) m.innerHTML = wdMain(s); $('[data-wd-game]')?.focus(); }
    if (el.dataset.wdGunpick !== undefined) { S.wd.gun = el.value; S.wd.limit = WD_PAGE; S.wd.q = ''; const m = $('#wd-main'), s = slotOf(S.slot); if (m && s) m.innerHTML = wdMain(s); $('[data-wd-gunpick]')?.focus(); }
    if (el.dataset.smFilter !== undefined) {
      const k = el.dataset.smFilter;
      S.sm[k] = el.type === 'checkbox' ? el.checked : el.value;
      S.mainKey = ''; renderMain();
      return;
    }
    if (el.dataset.smHash !== undefined && el.type === 'checkbox') {
      const s = slotOf(S.slot), d = draftOf(s.file).completion, h = el.dataset.smHash;
      const cur = new Set(d.sidemissions?.mode === 'selected' ? (d.sidemissions.hashes || []) : []);
      if (el.checked) cur.add(h); else cur.delete(h);
      if (cur.size) d.sidemissions = {mode: 'selected', hashes: [...cur], include_races: false, include_checklist: false};
      else delete d.sidemissions;
      S.mainKey = ''; renderMain(); renderPending(); renderCounts();
      return;
    }
    if (el.id === 'cheat-flag') onCheatFlag(el);
    if (el.dataset.sr !== undefined && el.type === 'checkbox') {   // one shooting-range course in or out
      const p = srPicked(S.slot);
      if (el.checked) p.add(el.dataset.sr); else p.delete(el.dataset.sr);
      pickCourses(S.slot, [...p]);
      S.mainKey = ''; renderMain(); renderPending(); renderCounts();
    }
    if (el.dataset.pairRemember !== undefined && el.type === 'checkbox') {
      const on = el.checked;
      api('/api/pair/settings', {remember: on}).then(onState).catch(err => { el.checked = !on; toast(ERR[err.code] || ERR.internal); });
      return;
    }
    if (el.dataset.gaSpot !== undefined || el.dataset.gaRecord !== undefined || el.dataset.gaPolice !== undefined || el.dataset.gaGive !== undefined || el.dataset.gaExp !== undefined
        || el.dataset.gaSeen !== undefined || el.dataset.gaUp !== undefined || el.dataset.gaTracker !== undefined) onGarage(el);
    if (el.dataset.stacks && el.type === 'checkbox') onStacks(el);
    if (el.dataset.edit && el.type === 'checkbox') onEdit(el);
    if (el.dataset.raw && el.type === 'checkbox') onRaw(el);
    if (el.dataset.find === 'varies' || el.dataset.find === 'named' || el.dataset.find === 'game') {
      S.find[el.dataset.find] = el.checked; S.find.limit = 150;
      const box = $('#allrows'); if (box) box.innerHTML = allRows(slotOf(S.slot));
    }
  });

  // Interactive body-slot highlight sync between SVG silhouette zones and layer groups inside .opv-studio
  const opvSync = (el, on) => {
    const src = el?.closest?.('[data-opv-z], [data-opv-group]');
    const studio = src?.closest?.('.opv-studio');
    if (!studio) return;
    const z = src.dataset.opvZ || src.dataset.opvGroup;
    if (!z) return;
    studio.dataset.opvHot = on ? z : '';
    for (const n of studio.querySelectorAll('[data-opv-z], [data-opv-group]')) {
      const hit = on && (n.dataset.opvZ === z || n.dataset.opvGroup === z);
      n.classList.toggle('is-hot', hit);
    }
  };
  document.addEventListener('pointerover', e => opvSync(e.target, true));
  document.addEventListener('pointerout', e => {
    const src = e.target?.closest?.('[data-opv-z], [data-opv-group]');
    if (src && !src.contains(e.relatedTarget)) opvSync(src, false);
  });

  // a plate's halves (Garage): leaving the plate puts the last good one back; a whole plate pasted fills both halves; an
  // input method's text, once it is in, is made capitals like typed text
  document.addEventListener('focusout', e => { if (e.target.dataset?.half) gaPlateLeave(e.target, e.relatedTarget); });
  document.addEventListener('paste', e => { if (e.target.dataset?.half) gaPlatePaste(e); });
  document.addEventListener('compositionend', e => { if (e.target.dataset?.half) gaPlateInput(e.target, true, false); });

  document.addEventListener('submit', e => {
    const f = e.target;
    if (f.dataset.eqForm !== undefined) { e.preventDefault(); return; }   // the item-hash form: Enter does nothing (no inline handler: the page's CSP)
    if (f.dataset.form !== 'ip') return;
    e.preventDefault();
    const host = $('#ip').value.trim();
    if (!/^\d{1,3}(\.\d{1,3}){3}$/.test(host)) { S.localError = {code: 'console_not_found', detail: ''}; renderJob(); return; }
    act('/api/console', {host}, st => { S.manualView = null; onState(st); autoPackReturn(st); });
  });

  window.addEventListener('beforeunload', e => {
    if (reloading) return;                       // reloadForVersion: the edits come back after the reload
    const s = S.state?.slots?.find(x => editCount(draftOf(x.file), x.file) && dirty(x));
    if (s) { e.preventDefault(); e.returnValue = ''; }
  });

  // ------------------------------------------------------------ start
  const openHash = () => { if (location.hash === '#usage') { S.manualView = 'usage'; S.mainKey = ''; renderMain(); renderStatus?.(); } };
  window.addEventListener('hashchange', openHash);
  takeCarry();                                   // after a reload for a new version: the edits, save, tab and PS5 it had
  api('/api/network', {}).catch(() => {});
  poll();
  openHash();
})();
