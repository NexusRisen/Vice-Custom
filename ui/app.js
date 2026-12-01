// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
'use strict';
// Save Garage: redesigned UI for the local save editor service (same /api as the original UI, plus /api/slot and /api/stats).
(() => {
  const $ = (sel, el = document) => el.querySelector(sel);
  const $$ = (sel, el = document) => [...el.querySelectorAll(sel)];
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const T = s => window.SGI18N?.tr(s) ?? s;          // text shown outside the page (dialogs) in the chosen language
  const nf = new Intl.NumberFormat('en-US');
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
  const SECTIONS = [['overview', 'Overview', 'gauge'], ['money', 'Money', 'cash'], ['ammo', 'Ammo', 'ammo'], ['wardrobe', 'Wardrobe and gear', 'shirt'], ['garage', 'Garage', 'car'], ['stats', 'Stats', 'stats'],
    ['completion', 'Completion', 'checklist'], ['world', 'World', 'world'], ['all', 'All stats', 'search'], ['data', 'Save data', 'data'], ['trophies', 'Trophies', 'trophy']];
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
    console_connected: 'PS5 connected. Keep this page open.', transferring: 'Sending your save', uploaded: 'Your save is back on the PS5', starting: 'Starting'};
  // GarlicSaves limits the jobs it takes from each sign-in's key: in a download's key requests (key_rate_limited) or in
  // decrypting and encrypting a save (garlic_rate_limited)
  const RATE_LIMITED = 'GarlicSaves is getting too many requests right now, so it is briefly limiting them. Wait a minute and try again. Nothing is wrong with your PS5 or Save Garage.';
  // saves from other platforms (engine/platforms.py and xboxsave.py): the refusals that say the same thing to a player
  const PLAT_DAMAGED = 'This save is damaged, or it wasn’t written by the game, so Save Garage won’t open it.';
  const PLAT_NONE = 'Save Garage found no GTA VI story save in it. Choose a save file, the folder of a save, a zip of saves, or the folder a cloud save download made.';
  const PLAT_BIG = 'That’s too big. Save Garage opens files, folders and zips of up to 64 MB.';
  const PLAT_GONE = 'That file isn’t on this computer any more. Choose it again.';
  const PLAT_FORMAT = 'This save is in another platform’s format than the files around it, so Save Garage leaves it alone.';
  const ERR = {
    garlic_unreachable: 'The decryption service (garlicsaves.com) can’t be reached. Check your internet connection, then try again.',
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
    save_attributes_layout: 'This character’s attributes don’t have the 37 values Save Garage expects, so they are left alone.',
    save_relationship_locked: 'The game has locked the relationship at this point in the story, so it can’t be changed.',
    save_relationship_disabled: 'The game has switched the relationship off at this point in the story, so it can’t be changed.',
    save_no_vest: 'This character wears no armour and has no vest in the wardrobe to put on.',
    save_guns_layout: 'This character’s inventory doesn’t look the way Save Garage expects, so no guns are added.',
    save_inventory_damaged: 'This character’s inventory already breaks a rule the game keeps, such as an item listed twice, so it is left alone to keep it safe.',
    save_item_limit: 'There isn’t room in the inventory for all of these. Save Garage fills a character’s inventory up to 4,422 slots, the most the game has been seen to save. Pick fewer.',
    save_not_offered: 'That item can’t be added to this character. Reload the page and try again.',
    save_items_layout: 'This character’s inventory doesn’t look the way Save Garage expects, so no items are added.',
    save_consumables_layout: 'This character’s inventory doesn’t look the way Save Garage expects, so its consumables are left as they are.',
    save_ammo_layout: 'This character’s inventory doesn’t look the way Save Garage expects, so missing ammo is left as it is.',
    save_outfits_layout: 'The saved outfits in this save don’t look the way Save Garage expects, so none are added.',
    save_gun_not_owned: 'A part or kit is for a gun this character doesn’t have. Pick the gun under Weapons too.',
    save_no_base_kit: 'A part is for a gun with no standard kit to fit it on. Pick the gun’s standard kit too.',
    save_guid_overflow: 'This save has no room left for new item IDs, so nothing is added.',
    // the Garage (garage.py): the page keeps to both, so these come only from a save that changed in between
    save_vehicle_limit: 'More than the 40 vehicles the phone lists. Pick fewer cars.',
    save_no_free_spot: 'No free spot. Give a garage under Garages and properties first.',
    save_model_not_garageable: 'That vehicle isn’t one the game keeps in a garage — an aircraft, boat, train, or a military, emergency or service vehicle. The game has no story-mode way to own one, so a car added from it has no wheels and can stop the save loading. Turn on Experimental to add it anyway, then load the game to check.',
    save_record_shared: 'That car shares its record with another vehicle, so Save Garage won’t remove it. Reload the page and try again.',
    save_remove_unsupported: 'That car has parts Save Garage doesn’t recognise, so it won’t remove it rather than risk the save. Reload the page and try again.',
    save_bad_spot: 'That spot isn’t one a car can go in. Reload the page and try again.',
    save_bad_plate: 'A plate needs 1 to 3 letters or numbers left of the state emblem, and takes up to 3 right of it.',
    save_plate_too_long: 'A plate takes up to 3 letters or numbers on each side of the state emblem.',
    save_plate_characters: 'A plate takes only the letters A to Z and the numbers 0 to 9.',
    save_plate_right_short: 'To stay on the car in game, a plate needs 3 letters or numbers on the right of the state emblem (the left side can be shorter). For example “AB CDE”, not “ABC DE”.',
    // the Autosave goes back into a fixed 2 MiB file: an edit that makes it bigger than this is refused (app.py)
    save_autosave_too_big: 'The Autosave would get too big to send back: at most 2,080,000 bytes fit. Make these edits on a manual save instead, or add fewer items.',
    save_cheats_layout: 'This save’s cheat lists don’t look the way Save Garage expects, so they are left alone.',
    save_read_only: 'That part of the save is read-only.',
    save_not_editable: 'Only numbers and true/false values can be changed.',
    save_bad_request: 'The edit didn’t match this save. Reload the page and try again.',
    no_change: 'Nothing changed. Edit a value first.',
    port_in_use: 'Ports 1004 to 1006 are already in use. Close any other save-transfer tool or another copy of Save Garage.',
    upload_incomplete: 'Only part of the save reached the PS5. Your backup is safe, so send it again.',
    // a file from this computer, or putting it into a save of a download (pull request #34)
    invalid_recovery_file: 'That file isn’t a decrypted GTA VI story save Save Garage can open. Choose memory.dat or a SARC file, such as SARC0001, of up to 32 MB.',
    incomplete_backup: 'The backup on this computer doesn’t match what was downloaded. Keep the saves on your PS5 and download them again.',
    recovery_import_failed: 'Your file couldn’t be checked once it was in the save, so nothing changed. Try again.',
    recovery_interrupted: 'Putting your file into the save was stopped, so nothing changed.',
    bad_slot: 'That save isn’t there any more. Reload the page, then choose again.',
    selection_changed: 'What’s open here changed, in another tab or after a restart. Reload the page, then try again.',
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
  const SIGNIN_BACK = {pair: 'pair', download: 'download', 'retry-decrypt': 'download', patch: 'edit', upload: 'send', restore: 'send'};
  // a sign-in link GarlicSaves gave (the server only passes on http and https addresses; checked again here)
  const webLink = v => typeof v === 'string' && /^https?:\/\/[!-~]+$/i.test(v) ? v : null;

  const IPV4_KEY = 'save-garage-ipv4-send';     // IPv4 send-back (issue #48), on or off, kept across starts
  const GLOBAL_IPV6_KEY = 'save-garage-global-ipv6';   // global IPv6 send-back (issue #56), on or off, kept across starts
  const S = {
    state: null, failures: 0, offline: false, manualView: null, consoles: null, searching: false, mainKey: '',
    slot: null, tab: 'overview', detail: {}, stats: {}, comp: {}, trophies: {}, world: {}, sd: {}, stuntSel: {}, stuntKeys: {}, drafts: {}, sig: '', deleted: false, reviewOpen: false,
    preview: {}, compExp: {}, keep: {}, items: {}, catalog: null, wd: {who: 'lucia', cat: 'tops', q: '', gun: null, game: false, limit: 120},
    garage: {}, ga: {q: '', cls: '', seen: false, view: 'grid', limit: 60, exp: false, target: null, replaceFor: null, open: {}},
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
  const label = s => s.file === 'sdimg_sce_sdmemory' ? 'Autosave' : 'Manual save';
  const missionName = s => String(s.subtitle || s.file).replace(/^\(Autosave\)\s*/, '');
  // a slot left out of the download because it couldn't be read (state.skipped): its title, else its file's number
  const skippedName = s => s.subtitle ? missionName(s) : s.file.replace(/^sdimg_(SAVEDATA)?/, '');
  // the steps: a Save Garage from before 1.30.0 has no GarlicSaves sign-in (no state.garlic), so no Sign in step either
  const stepsOf = st => st?.garlic ? STEPS : STEPS.filter(([id]) => id !== 'signin');
  const stepNo = (id, st) => stepsOf(st).findIndex(([x]) => x === id) + 1;
  // pairing, downloads, saving edits and sending go through GarlicSaves: without a sign-in the page asks for one first
  const mustSignIn = st => !!(!st?.localEdit && st?.garlic && !st.garlic.signedIn);

  // views outside the steps, opened from the masthead, the footer or a Help link; the steps stay as they are under them
  const SIDE = ['credits', 'help', 'usage'];
  // the screen to show: Credits or Help when one was opened, else the step the flow is at
  const viewFor = st => SIDE.includes(S.manualView) ? S.manualView : flowView(st);
  function flowView(st) {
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

  function onState(st) {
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
    if (supportDlg?.dataset.mode === 'ask' && job.status === 'running') supportClose();   // never during a job
    if (prevJob && prevJob !== jobKey && job.status === 'done') jobDone(job);
    if (prevJob && prevJob !== jobKey && job.status === 'error') S.localError = null;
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
    if (job.kind === 'patch' && S.state?.localEdit) passed('Edits saved', 'Edits saved on this computer');
    else if (job.kind === 'recover') S.mainKey = '';
    else if (job.kind === 'patch') passed('Edits saved', 'Ready to send back to your PS5');
    else if (job.kind === 'upload') passed('Save delivered', 'Load it in GTA VI to check your changes');
    else if (msg) toast(msg);
    if (job.kind === 'download') S.reuse = false;
    if (job.kind === 'pair' || job.kind === 'download') {   // on to the next step; under Help or Credits, once that is closed
      if (SIDE.includes(S.manualView)) S.sideFrom = null; else S.manualView = null;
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
    $('#version').textContent = st.version ? 'Version ' + st.version : '';
    $('#quit').hidden = !st.canQuit;
    renderUpdate();
  }

  // the update row of the footer: what the updater is doing (state.update, see docs/API.md) and its controls
  function renderUpdate() {
    const box = $('#update'), u = S.state?.update;
    if (!u) { box.hidden = true; return; }       // a Save Garage from before 1.30.0
    const link = typeof u.notes === 'string' && u.notes.startsWith(RELEASES + '/') ? u.notes : RELEASES;
    const pct = u.status === 'downloading' && u.total > 0 && u.progress >= 0 ? Math.min(100, Math.floor(100 * u.progress / u.total)) : null;
    const [dot, text] = S.restarting || u.restarting ? ['wait', 'Restarting Save Garage…']
      : u.status === 'checking' ? ['wait', 'Checking for updates…']
      : u.status === 'downloading' ? ['wait', `Downloading Save Garage ${u.latest}`]
      : u.status === 'ready' ? ['ok', `${u.latest} will install next time you start Save Garage.`]
      : u.status === 'failed' ? ['bad', `Update failed: ${UPD_WHY[u.error] || UPD_WHY.internal}, Save Garage stays on ${u.current}.`]
      : u.status === 'available' ? ['wait', `A new version is out: ${u.latest}.`]
      : u.status === 'check_failed' ? ['bad', 'Couldn’t reach GitHub to check for updates.']
      : u.installed ? ['ok', `Save Garage was updated to ${u.installed}.`]
      : u.status === 'current' ? ['ok', 'Up to date'] : ['', ''];
    const status = text ? `<span class="dot ${dot}"></span><span>${esc(text)}</span>${pct != null ? `<span class="pct" data-no-i18n>${pct}%</span>` : ''}` : '';
    const auto = S.updAuto ?? u.auto, busy = running(), restarting = !!(S.restarting || u.restarting);
    const actions = [
      u.status === 'ready' && !restarting ? `<button class="btn small primary" type="button" data-act="update-restart" ${u.canRestart && !busy ? '' : 'disabled'}${busy ? ` title="${esc(ERR.busy)}"` : ''}>Restart now</button>` : '',
      u.status === 'available' ? `<a class="link" href="${esc(link)}" target="_blank" rel="noopener noreferrer">Download it</a>`
        : `<a class="link" href="${esc(link)}" target="_blank" rel="noopener noreferrer">Release notes</a>`,
      `<button class="link" type="button" data-act="update-check" ${['checking', 'downloading'].includes(u.status) || restarting ? 'disabled' : ''}>Check for updates</button>`,
      `<label class="toggle"><input type="checkbox" role="switch" data-act="update-auto" ${auto ? 'checked' : ''}><span class="track" aria-hidden="true"></span> Update automatically</label>`].join('');
    const sEl = $('#update-status'), aEl = $('#update-actions');
    if (sEl.dataset.html !== status) { sEl.innerHTML = status; sEl.dataset.html = status; }
    if (aEl.dataset.html !== actions) { aEl.innerHTML = actions; aEl.dataset.html = actions; }
    box.hidden = false;
  }

  function passed(big, small) {
    const el = $('#passed');
    el.innerHTML = `<div class="band"><div class="big">${esc(big)}</div><div class="line" aria-hidden="true"></div><div class="small">${esc(small)}</div></div>`;
    el.hidden = false;
    clearTimeout(passed.t);
    passed.t = setTimeout(() => { el.hidden = true; }, 2600);
  }

  function renderStatus() {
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
    main.innerHTML = ({connect: viewConnect, signin: viewSignin, pair: viewPair, download: viewDownload, edit: viewEdit, send: viewSend, credits: viewCredits, help: viewHelp, usage: viewUsage})[view]();
    const recent = main.querySelector('[data-local-recent]');
    if (recent && !recent.closest('details:not([open])')) showRecent(recent);
    const pendingDec = main.querySelector('[data-pending-decrypt]');
    if (pendingDec) showPendingDecrypt(pendingDec);
    if (newView && motionOK()) { main.classList.remove('is-entering'); void main.offsetWidth; main.classList.add('is-entering'); }   // a new screen rises in
    if (view === 'edit') {                       // the save chosen stays in view in its row, which scrolls sideways on phones
      afterEdit(); main.querySelector('.saves .save[aria-pressed="true"]')?.scrollIntoView({block: 'nearest', inline: 'nearest'}); window.scrollTo(0, scroll);
    }
    if (S.refocus) { main.querySelector('.round[aria-selected="true"]')?.focus({preventScroll: true}); S.refocus = false; }   // keyboard: stay on the section buttons
    else if (had && !newView) { try { main.querySelector(had)?.focus({preventScroll: true}); } catch { /* not a selector */ } }
    const to = S.scrollTo && document.getElementById(S.scrollTo);   // a character card's Edit: their part of World
    if (to) { S.scrollTo = null; to.scrollIntoView({block: 'start', behavior: motionOK() ? 'smooth' : 'auto'}); }
    if (!codeShown && main.querySelector('[data-signin-code]')) main.querySelector('[data-signin-open]')?.focus();   // the code came: next, open GarlicSaves
  }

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
    return [g.signedIn, g.username, g.stored, g.devKey, g.refused, s.status, s.code, s.link, s.error, s.http, S.signinFor, st.console?.host, st.paired, st.hasSession].join(',');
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
  let returnFile = null;                     // an edited file on its way to a PS5 (Prepare to send to the PS5), as a File
  let returnTarget = null;                   // the save of the open download it replaces
  let returnFrom = null;                     // the platform that file came from (state.platform.source), for the steps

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
        ${returnFile && !st.hasSession ? returnNote() : ''}
        <div class="local-recent" data-local-recent><p class="loading" role="status">Reading the saves on this computer…</p></div>
        <div class="file-pick"><span class="porthole" aria-hidden="true">${ic('pc')}</span>
          <div class="fp-text"><strong>Open a save file</strong>
            <p class="note">A decrypted PS5 save, such as memory.dat or SARC0001, or a save from an Xbox, VIctory or Whiplash: a file, a folder or a zip, of up to ${nf.format(Math.round(platMax() / 1048576))} MB.</p></div>
          <div class="row fp-acts"><label class="btn small file-btn">${ic('upload')}<span>Choose a file</span><input type="file" data-local-open ${busy}></label>
            <label class="btn small file-btn">${ic('upload')}<span>Choose a folder</span><input type="file" webkitdirectory data-local-folder ${busy}></label></div>
          <p class="vh" role="status" data-plat-live></p></div>
        <div class="fp-found" data-found>${foundBox()}</div>
        <div data-pick-msg>${pickNote()}</div>
        ${platGuides()}
      </section>`;
  }
  // an edited file waiting for a download of its PS5 to go back in (Prepare to send to the PS5, with no download open)
  const returnNote = () => `<div class="callout info return-note"><span>Your edited file is ready to send. Open a download of the PS5 it goes to, then choose the save it replaces.</span>
      <button class="link" type="button" data-act="return-cancel">Cancel</button></div>${otherPlatform(returnFrom) ? journey('pick', returnFrom) : ''}`;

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
    const consoles = new Set(downloads.map(id => id.includes('/') ? id.split('/')[0] : ''));
    const open = !st.localEdit && !st.recoveredSlot ? st.snapshot?.date : null;       // the download open now
    const n = k => ` <span class="n" data-no-i18n>${nf.format(k)}</span>`;
    const card = ({act, id, icon, title = '', date, tags = [], sub = '', data = '', now = false, slots = false}) => `<li>
        <button class="dl-card" type="button" data-act="${act}" data-id="${esc(id)}"${data}${now ? ' disabled' : ''}>
          <span class="porthole" aria-hidden="true">${ic(icon)}</span>
          <span class="dl-text">${title ? `<span class="dl-title">${title}</span>` : ''}${when(date)}${sub}${tags.length ? `<span class="dl-tags">${tags.join('')}</span>` : ''}</span>
          ${now ? '' : ic('chevron-right', 1)}</button>${slots ? `<div class="dl-slots" data-backup-slots="${esc(id)}" aria-live="polite"></div>` : ''}</li>`;
    const tags = (date, id, now) => [now && '<span class="dl-tag now">Open now</span>', sent.has(date) && '<span class="dl-tag sent">Sent to the PS5</span>',
      consoles.size > 1 && id.includes('/') && `<span class="dl-tag" data-no-i18n>PS5 · ${esc(id.split('/')[0].slice(-4))}</span>`].filter(Boolean);
    const download = (id, i) => {
      const date = id.split('/').pop(), now = date === open && !id.includes('/');
      return card({act: 'choose-backup', id, icon: 'download', title: i ? '' : 'Latest download', date, tags: tags(date, id, now), now, slots: !st.console,
        data: ` data-latest="${!i}" data-sent="${sent.has(date)}"`});
    };
    const recovered = r => card({act: 'choose-backup', id: r.id, icon: 'restore', title: 'Recovered copy', date: '@' + r.created, tags: tags(r.date, r.id),
      sub: `<span class="dl-sub">Download date: ${when(r.date)}</span>`, data: ` data-latest="${r.date === latest}" data-sent="${sent.has(r.date)}"`});
    const edited = f => card({act: 'saved-edit', id: f.id, icon: 'pc', title: slotLabel(f.name), date: '@' + f.modified,
      tags: otherPlatform(f.platform) ? [platTag(f.platform)] : []});
    const more = (key, summary, list, open) => `<details class="dl-more" data-keep="${key}" ${S.keep[key] ?? open ? 'open' : ''}><summary>${summary}${n(list.length)}</summary>
        <ul class="dl-list">${list.join('')}</ul></details>`;
    const recs = history.recoveries || [];
    return [latest ? `<ul class="dl-list">${download(latest, 0)}</ul>` : '<p class="note">No downloads on this computer yet.</p>',
      downloads.length > 1 ? more('dlEarlier', 'Earlier downloads', downloads.slice(1).map((id, i) => download(id, i + 1)), false) : '',
      recs.length ? more('dlRecovered', 'Recovered copies', recs.map(recovered), false) : '',
      files.length ? more('dlEdited', 'Saves edited on this computer', files.map(edited), !downloads.length) : ''].join('');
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
  // from the player's own cloud storage, downloaded with a read-only tool Save Garage links to and never runs, and
  // nothing goes back onto an Xbox: Xbox cloud storage refuses uploads from other apps.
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
  const XBOX_ONE_WAY = 'Saves can’t go back onto an Xbox console yet, because Xbox cloud storage refuses uploads from other apps.';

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
    const chip = x => `<button class="save" type="button" id="pf-save-${x.id}" data-act="plat-open" data-save="${x.id}" ${locked || running() ? 'disabled' : ''}>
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
        ${ok.length ? `<div class="found-saves"><p class="note">Choose the save to edit.</p><div class="saves wrap">${ok.map(chip).join('')}</div></div>` : ''}
        ${why.length ? `<ul class="found-why">${why.map(x => `<li><b>${slotText(x.slot) || `<span data-no-i18n>${esc(x.path || x.name || '')}</span>`}</b> <span>${esc(platErr(x.why || 'xbox_not_a_save'))}</span></li>`).join('')}</ul>` : ''}
      </div>`;
  }

  // a file chosen, or a folder made into one zip: what it holds, then a save with nothing to choose opens at once
  async function openAnyFile(blob, name) {
    if (running()) return;
    pickSay(null);
    if (!blob || !blob.size || blob.size > platMax()) { S.found = {error: blob?.size ? 'platform_too_big' : 'platform_no_saves'}; platRedraw(); platFocus('[data-found] [role="alert"]'); return; }
    S.found = {busy: 'read'}; platRedraw(); platSay('Reading the file…');
    try {
      const info = await api('/api/platform/inspect?' + new URLSearchParams({name}), blob);
      const ok = (info.saves || []).filter(x => x.supported);
      S.found = Object.assign(info, {from: info.platform});
      if (!info.supported) info.error = info.why || 'platform_no_saves';
      else if (ok.some(x => x.encrypted) && !keysReady()) platLoad(true);
      else if (ok.length === 1 && XBOX_FORMAT.filter(p => (info.platforms || []).includes(p)).length < 2) { platSay(''); platOpen(ok[0].id); return; }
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
      ['pick', 'Choose the PS5 save it replaces', ['Choose Prepare to send to the PS5, then open a download of your PS5 and choose the save it goes into. It keeps that save’s mission title on the PS5.']],
      ['send', 'Send the download back to the PS5', ['Send it as usual. If the game doesn’t load the save, click Put the originals back on the Send back step to undo it.']]].filter(Boolean);
    const now = steps.findIndex(x => x[0] === at);
    return `<ol class="how journey${compact ? ' compact' : ''}">${steps.map(([, title, lines, extra], i) => `<li class="${i < now ? 'done' : i === now ? 'now' : ''}"${i === now ? ' aria-current="step"' : ''}>
        <strong>${title}</strong>${lines.map(l => `<span class="path">${l}</span>`).join('')}${extra ? `<span class="path">${extra}</span>` : ''}</li>`).join('')}</ol>`;
  }
  // under the file picker: the way from an Xbox to a PS5, and the key file
  const platGuides = () => `<div class="plat-guides">
      <details class="plat-more" data-keep="xboxGuide" ${S.keep.xboxGuide ? 'open' : ''}><summary><span class="pm-text"><span>From an Xbox to a PS5</span>${riskTag('platform')}</span></summary>
        <div class="plat-more-body">${journey('get', 'xbox')}<p class="note">Saves can’t go back onto an Xbox console yet, because Xbox cloud storage refuses uploads from other apps. So from an Xbox to a PS5 is one way.</p></div></details>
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
  function destBody(where) {
    const st = S.state, s = slotOf(S.slot);
    if (!st || !s) return '';
    const P = platState(where), local = where === 'local', p = local ? st.platform : null, src = local ? p?.source || 'ps5' : 'ps5', dest = P.dest;
    if (!dest) return '<p class="note">Choose where you’ll play it.</p>';
    if (dest === 'ps5') {
      return `${otherPlatform(src) ? `<p class="plat-risk">${riskTag('caution')}<span>No save from an Xbox, VIctory or Whiplash has been loaded on a PS5 yet.</span></p>${journey('pick', src)}`
          : '<p class="detail">Save your edits, then export the file, or send it to the PS5 in a save of one of its downloads.</p>'}
        <div class="row"><button class="btn${dirty(s) ? '' : ' primary'}" type="button" data-act="local-return">${ic('send', 1)}Prepare to send to the PS5</button>
          <button class="btn" type="button" data-act="local-export">${ic('download')}Export the file</button></div>`;
    }
    const how = dest === 'xbox' ? 'blobs' : platHow(P), withBase = how === 'profile' || how === 'backup';
    const base = platBase(P, p);
    const slot = platSlot(P, s, p);
    const titles = Object.fromEntries((base?.saves || []).filter(x => x.slot).map(x => [x.slot, x.title || '']));
    const busy = !!P.busy, off = busy || running() ? 'disabled' : '';
    const slotPick = `<label class="plat-slot"><span>Save slot</span><select id="ps-${where}" data-plat-slot="${where}" ${off}>${STORY_SLOTS.map(x => `<option value="${x}" ${x === slot ? 'selected' : ''}>${esc(T(slotText(x)) + (x in titles ? ' · ' + (missionName({subtitle: titles[x]}) || x) : ''))}</option>`).join('')}</select></label>`;
    const unsaved = dirty(s) ? '<p class="note">Save your edits first: the download takes the save as it was last saved.</p>' : '';
    const keys = keysReady() ? '' : `<div class="keys-in"><p class="keys-why">Writing a save for this platform needs the key file.</p><div data-keys>${keysBody()}</div></div>`;
    const ready = keysReady() && !(withBase && !base);
    const go = label => `<button class="btn${ready && !dirty(s) ? ' primary' : ''}" type="button" data-act="plat-export" data-where="${where}" ${off || !ready ? 'disabled' : ''}${busy ? ' aria-busy="true"' : ''}>${ic(P.busy === 'export' ? 'spinner' : 'download')}${P.busy === 'export' ? 'Writing the save…' : label}</button>`;
    const err = P.error ? `<div class="callout danger" role="alert" tabindex="-1">${esc(platErr(P.error))}</div>` : '';
    const done = P.result && P.result.target === dest && P.result.mode === how ? platDone(P.result) : '';
    if (dest === 'xbox') {
      return `<div class="callout"><div>${XBOX_ONE_WAY}</div><div>This download is the Save Game Data and Save Game Header files an Xbox keeps for a save, for PC builds that read them.</div></div>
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
        ${keeps ? `<div>${keeps}</div>` : ''}${s.unchanged ? '<div>The save is as the game wrote it, byte for byte.</div>' : ''}
        <div><a class="link" href="${esc(url)}" download="${esc(r.name)}">Download it again</a></div></div>`;
  }
  async function platExport(where) {
    const st = S.state, s = slotOf(S.slot);
    if (!s || running()) return;
    const P = platState(where), local = where === 'local', p = local ? st.platform : null;
    if (P.busy || !P.dest || P.dest === 'ps5') return;
    if (dirty(s) && !confirm(T('Edits you haven’t saved yet are left out. Go on?'))) return;
    const body = {target: P.dest, slot: platSlot(P, s, p)};
    if (local) body.selectionId = st.selectionId; else body.file = s.file;
    if (P.dest !== 'xbox') { const base = platBase(P, p); body.mode = platHow(P); body.base = base ? base.id || 'source' : 'none'; }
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

  // the file from this computer into the save chosen in the open download, after saying what that does (pull request #34)
  function recoverIntoSlot(file, slot, selectionId) {
    if (!slot || !saveFilename(file.name)) return;
    const cross = (file.name === 'memory.dat') !== (slot.inner === 'memory.dat');
    const pair = `\n${T(slotLabel(file.name))} (${file.name}) → ${T(slotLabel(slot.inner))}: ${missionName(slot)}`;
    if (!confirm(T('Replace this save’s story progress with your file? It keeps its own mission title on the PS5.') + pair)) return;
    if (cross && !confirm(T('This moves progress between the Autosave and a manual save. Continue in the game loads the Autosave. Go on?') + pair)) return;
    const query = new URLSearchParams({file: slot.file, source: file.name, selectionId});
    if (cross) query.set('confirmTypeChange', '1');
    act('/api/recover-slot?' + query, file);
  }

  // an earlier download, or one sent back already, opened again: what sending it does, with its date (pull request #34)
  const snapshotWhy = sn => [sn?.older && 'A newer download exists.', sn?.sent && 'This download was sent to the PS5 before.'].filter(Boolean).join(' ');
  function snapshotNote(st) {
    const why = snapshotWhy(st.snapshot);
    return why ? `<div class="callout snapshot"><strong>${why}</strong> Sending it replaces every GTA VI save on the PS5 with the versions from that download. Download date: ${when(st.snapshot.date)}</div>` : '';
  }

  // a decrypted file open on its own (localEdit): export it, send it to a PS5 in a save of one of its downloads, or close it
  async function localFileAction(action) {
    const st = S.state, current = slotOf(S.slot);
    if (running() || !current) return;
    if (dirty(current) && !confirm(T(action === 'local-close' ? 'Close the file? Edits you haven’t saved here are lost.' : 'Edits you haven’t saved yet are left out. Go on?'))) return;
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
      S.manualView = next.hasSession ? 'edit' : null; S.mainKey = '';
      onState(next);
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
      <fieldset class="plat-dest"><legend>Where you’ll play it</legend><div class="plat-picks">${['ps5', ...XBOX_FORMAT].map(d => destPick('local', d, platState('local').dest)).join('')}</div></fieldset>
      <div class="plat-out" data-plat-out="local">${destBody('local')}</div>
      <div class="row"><button class="btn quiet" data-act="local-close">Close the file</button></div>
      <div data-pick-msg>${pickNote()}</div></section>`;
  };
  // the open download's Edit step while an edited file waits to go into one of its saves
  function returnPanel(s) {
    const target = slotOf(returnTarget), cross = !!target && (returnFile.name === 'memory.dat') !== (target.inner === 'memory.dat');
    const first = !editCount(draftOf(s.file), s.file) && !s.modified;      // else the bar's Save or Go to send back is the one
    const from = otherPlatform(returnFrom) ? returnFrom : null;
    return `<section class="panel return-file" aria-labelledby="rf-h"><div class="lf-head"><h2 class="h3" id="rf-h">Send your edited file to the PS5</h2>${from ? `${platTag(from)}${riskTag('caution')}` : ''}</div>
      <p class="detail">Choose the save it replaces above. Your file takes that save’s place and keeps its mission title on the PS5. The other saves of this download go back as they are.</p>
      ${from ? `<p class="detail">No save from an Xbox, VIctory or Whiplash has been loaded on a PS5 yet.</p>${journey('pick', from, true)}` : ''}
      <dl class="from-to"><div><dt>Your file</dt><dd><span>${slotLabel(returnFile.name)}</span> <span data-no-i18n>(${esc(returnFile.name)})</span></dd></div>
        <div><dt>Replaces</dt><dd>${target ? `<span>${slotLabel(target.inner)}</span>: <span data-no-i18n>${esc(missionName(target))}</span>` : '<span>Choose a save above.</span>'}</dd></div></dl>
      ${cross ? '<div class="callout">This moves progress between the Autosave and a manual save. Continue in the game loads the Autosave.</div>' : ''}
      <div class="row"><button class="btn${first ? ' primary' : ''}" data-act="attach-local" ${!target || running() ? 'disabled' : ''}>Use your file in this save</button>
        <button class="btn quiet" data-act="return-cancel">Cancel</button></div>
      ${jobBox('recover')}</section>`;
  }

  function viewConnect() {
    const list = S.consoles, found = !!list?.length;
    return `
      <section class="title-card"><span class="chip">Step 1</span><h1>Find your PS5</h1>
        <p>Turn the PS5 on and leave it on the home screen. It has to be on the same home network as this computer.</p></section>
      <div class="stack">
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
        ${openLocal()}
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
          <span class="k">${label(x)}</span><span class="t" data-no-i18n>${esc(missionName(x))}</span>${saved(x.savedAt, newest)}${x.modified ? '<span class="m">Edited</span>' : ''}</button>`).join('')}</div>
      ${st.reuseSummary?.localGroup ? `<div class="callout info reused">Save Garage used an earlier download again instead of copying the saves from the PS5.${st.reuseSummary.sourceDate ? ` Download date: ${when(st.reuseSummary.sourceDate)}` : ''}</div>` : ''}
      ${snapshotNote(st)}
      ${st.localEdit ? localPanel(s) : `
      ${returnFile ? returnPanel(s) : ''}
      ${s.recovered && !returnFile ? `<div class="callout info recovered">This save holds your file from this computer now, and it goes to the PS5 with the rest of this download. It keeps its own mission title on the PS5.</div>${S.journeyFrom && st.recoveredSlot === s.file ? `<div class="plat-journey">${journey('send', S.journeyFrom, true)}</div>` : ''}` : ''}
      ${onThisComputer() ? `<details class="other-save" data-keep="otherSave" ${S.keep.otherSave ? 'open' : ''}><summary>${ic('chevron-down')}Open another save</summary>${openLocal()}</details>${downloadOut()}` : ''}`}
      ${(st.skipped || []).length ? `<div class="callout skipped"><div>Save Garage couldn’t read these saves, so they can’t be edited this time. They stay on the PS5 as they are, and you can edit the other saves as usual. Downloading again later may help.<ul class="skipped-list">${st.skipped.map(x => `
        <li><span>${label(x)}</span>: <span data-no-i18n>${esc(skippedName(x))}</span>${saved(x.savedAt)}</li>`).join('')}</ul></div></div>` : ''}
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
    const d = S.detail[s.file];
    if (!d) return loading('Reading this save…');
    if (d.failed) return failed(d.failed);
    if (S.tab === 'all' && S.stats[s.file]?.failed) return failed(S.stats[s.file].failed);
    if (S.tab === 'ammo') return panelAmmo(s, d);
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
        const x = c?.levels?.[a], n = x ? x.max + 1 : (a === 'muscle' ? 5 : 4);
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
                         platform: `<span class="risk caution">${sign('caution')}Experimental, not tested yet</span>`,   // saves from other platforms
                         stacks: `<span class="risk caution">${sign('caution')}May not be spendable</span>`})[r] || '';
  // a road sign: tested (green square), caution (yellow diamond), danger (red octagon)
  function sign(kind) { return `<svg aria-hidden="true"><use href="#i-sign-${kind}"/></svg>`; }

  // ---- drafts: what the user wants each save to look like, always relative to the original save
  function seedDraft(s) {
    if (S.drafts[s.file]) return;
    const d = {money: {}, ammo: {}, stats: {}, world: {}, raw: {}, completion: {}, guns: {}, items: {}, consumables: {}, missingAmmo: {}, outfits: {}, stacksOn: {}, repairOn: {}};
    const a = s.applied || {};
    for (const p of a.items?.add || []) d.items[wdKey(p.owner, p.item, p.gun)] = p;
    if (a.garage) gaMerge(d, a.garage);
    if (a.world) d.world = JSON.parse(JSON.stringify(a.world));
    if (a.completion) d.completion = JSON.parse(JSON.stringify(a.completion));
    if (a.guns) d.guns = JSON.parse(JSON.stringify(a.guns));
    for (const [who, ids] of Object.entries(a.consumables || {})) if (Array.isArray(ids) && ids.length) d.consumables[who] = [...ids];
    for (const [who, ids] of Object.entries(a.missingAmmo || {})) if (Array.isArray(ids) && ids.length) d.missingAmmo[who] = [...ids];
    for (const [who, v] of Object.entries(a.outfits || {})) { const w = ofWho(v); if (w.add.length || w.clear.length) d.outfits[who] = w.clear.length ? {add: [...w.add], clear: [...w.clear]} : [...w.add]; }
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
  const draftOf = file => S.drafts[file] || (S.drafts[file] = {money: {}, ammo: {}, stats: {}, world: {}, raw: {}, completion: {}, guns: {}, items: {}, consumables: {}, missingAmmo: {}, outfits: {}, stacksOn: {}, repairOn: {}});
  // the bank's experimental extra stacks, ticked for this bank field ("inv:idx"); its changes then carry stacks: true
  const stacksOn = (file, key) => !!draftOf(file).stacksOn?.[key];
  // the BuckMe limit fix for this bank field: its change carries repair: true, and stays a change at the same amount
  const repairOn = (file, key) => !!draftOf(file).repairOn?.[key];
  // Saved outfits (outfits.py) draft: d.outfits[who] is [outfit ids] to add, or {add: [ids], clear: [slot hexes]} once a
  // slot is cleared or replaced; the engine takes either shape. These read and write it either way.
  const ofWho = v => Array.isArray(v) ? {add: v, clear: []} : (v && typeof v === 'object') ? {add: v.add || [], clear: v.clear || []} : {add: [], clear: []};
  const ofPicks = (file, who) => ofWho(draftOf(file).outfits?.[who]).add;             // the outfit ids to add for a character
  const ofClears = (file, who) => ofWho(draftOf(file).outfits?.[who]).clear;          // the outfit slots (hex) to empty
  const ofCount = o => Object.values(o || {}).reduce((n, v) => { const w = ofWho(v); return n + w.add.length + w.clear.length; }, 0);
  const ofEdit = o => { const out = {}; for (const w of ['lucia', 'jason']) { const x = ofWho(o?.[w]); if (x.add.length || x.clear.length) out[w] = x.clear.length ? {add: [...x.add], clear: [...x.clear]} : [...x.add]; } return out; };
  const ofKey = o => stable(Object.fromEntries(['lucia', 'jason'].map(w => { const x = ofWho(o?.[w]); return [w, {add: [...x.add].sort(), clear: [...x.clear].sort()}]; }).filter(([, v]) => v.add.length || v.clear.length)));
  // write a character's outfit draft from an add list and a clear list, in the engine shape (a plain array when no clears)
  const ofSetDraft = (file, who, add, clear) => { const d = draftOf(file); d.outfits ||= {}; const a = [...new Set(add)], c = [...new Set(clear)];
    if (!a.length && !c.length) delete d.outfits[who]; else d.outfits[who] = c.length ? {add: a, clear: c} : a; };
  const draftList = d => ({money: Object.values(d.money), ammo: Object.values(d.ammo), stats: Object.values(d.stats), world: {...(d.world || {})},
                           raw: Object.values(d.raw || {}), completion: JSON.parse(JSON.stringify(d.completion || {})), guns: JSON.parse(JSON.stringify(d.guns || {})),
                           ...(wdCount(d.items) ? {items: {add: Object.values(d.items)}} : {}), ...(gaCount(d.garage) ? {garage: gaEdit(d.garage)} : {}),
                           ...(consCount(d.consumables) ? {consumables: JSON.parse(JSON.stringify(d.consumables))} : {}),
                           ...(consCount(d.missingAmmo) ? {missingAmmo: JSON.parse(JSON.stringify(d.missingAmmo))} : {}),
                           ...(ofCount(d.outfits) ? {outfits: ofEdit(d.outfits)} : {})});
  // the Completion parts the 100% checklist counts, one change each
  const COMP_PARTS = ['compendium', 'discovery', 'challenges', 'gyms', 'activities', 'robberies', 'fencing', 'activities2', 'hoops', 'vehicles', 'collectibles', 'tasks', 'gangs'];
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
  // Completion picks as changes: one per part, the cheats up to two (unlocking them, using them before the ending), and
  // each missed event re-offered
  const compCount = (c, file) => partCount(c) + meCount(c) + (c?.awards ? 1 : 0) + cheatPick(c?.cheats, S.comp[file]?.cheats).filter(Boolean).length;
  // what the checklist preview works with: the cheats and the missed events change no 100% line, so they're left out of it
  const checklistPicks = c => Object.fromEntries(Object.entries(c || {}).filter(([k]) => k !== 'cheats' && k !== 'missedEvents' && k !== 'awards'));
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
                         + Object.keys(d.raw || {}).length + compCount(d.completion, file) + gunCount(d.guns) + wdCount(d.items) + gaCount(d.garage)
                         + consCount(d.consumables) + consCount(d.missingAmmo) + ofCount(d.outfits);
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
  const norm = e => JSON.stringify(['money', 'ammo', 'stats'].map(k => (e?.[k] || []).map(c => [c.inv, c.idx, c.group, c.row, c.newValue]).sort())) + worldKey(e?.world)
    + JSON.stringify((e?.raw || []).map(c => [rawKey(c.section, c.path), c.newValue]).sort()) + worldKey(e?.completion) + gunsKey(e?.guns) + '|' + itemsKey(e?.items) + '|' + gaSig(e?.garage)
    + '|' + gunsKey(e?.consumables) + '|' + gunsKey(e?.missingAmmo) + '|' + ofKey(e?.outfits);          // consumables' and missing ammo's picks have the guns' shape {who: [ids]}; outfits add {who: {add, clear}}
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
      ${consumablesSection(s, d)}
      ${gunsSection(s, d)}`;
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
        <p>Adds ordinary ammo types a character isn’t carrying yet, at a full load. Each type takes one inventory slot, up to ${nf.format(M?.itemMax ?? 4422)} in all. Grenades, sticky bombs and special launchers aren’t listed here.</p></div>`;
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
        <p>If a character has none of one, it is added, which takes one inventory slot. Other pocket items aren’t offered yet, because the game hasn’t been seen saving the most of them. Tested on a PS5 for Lucia’s Adrenaline and Zombix. Jason’s consumables, and Lucia’s Cigarettes and Macizo Cigars, haven’t been checked yet.</p></div>`;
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
        <p>Adds guns a character doesn’t have yet, each with the kit and default parts the game gives a gun you buy. Tested on a PS5: they show up in the loadout, as guns you buy do. Only guns whose parts Save Garage has seen the game write are offered, and nothing a character already has is changed. Each gun takes a few inventory slots, up to ${nf.format(G?.itemMax ?? 4422)} in all: the most the game has been seen to save.</p>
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
      if (c.items > (G.itemLimit ?? 4095)) help += ` ${esc(`More than the ${nf.format(G.itemLimit ?? 4095)} slots most saves stay under. The game itself has saved up to ${nf.format(G.itemMax ?? 4422)}, but it hasn’t been tested on a PS5.`)}`;   // a long Items array: over the usual size, not damaged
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
  // Other parts of this section plug in here, each a category of its own after Weapon parts, shown for the character picked
  // above: {id, name, count: (s, who) => number, picked: (s, who) => number, main: (s, who) => html}. Their edits travel in
  // their own draft key and edit kind, like items do: the Saved outfits (outfits.py) in d.outfits, {lucia: [ids], jason: [ids]}
  const WD_MORE = [{id: 'outfits', name: 'Saved outfits', count: (s, who) => ofOpen(s.file, who).length,
                    picked: (s, who) => ofPicks(s.file, who).length, main: (s, who) => ofMain(s, who)}];
  const WD_TAG = {game: 'Game save', edited: 'Edited saves only', edition: 'Edition or bonus', story: 'Story item'};
  const WD_LEGEND = {game: 'Seen in a game-written save.', edited: 'Only seen in edited saves: the game may drop it.', edition: 'Edition or bonus item.',
    story: 'Story item: adding it before its mission may clash.'};
  const WD_PAGE = 120, WD_PART = ['attachment', 'camo', 'finish'], WD_ORDER = {weapon: 0, weapon_kit: 1, attachment: 2, camo: 2, finish: 2};
  const WD_STRIP = /^(garment_s01_|weaponmod_[a-z]+_[a-z0-9]+_|weaponkit_[a-z]+_[a-z0-9]+_|weaponspec_|phone_mod_)/;
  let WDX = null;                                // the catalogue, indexed once it has come
  const wdKey = (who, id, gun) => `${who}|${id}|${gun || ''}`;
  const whoName = who => who === 'jason' ? 'Jason' : 'Lucia';

  // an item's name: the game's text, else its type and numbers (garments) or its id without the prefix, else its hash
  function wdName(e, types) {
    if (e.t) return e.t;
    const n = e.n || '', g = /^garment_s01_([a-z]+)_(?:fr1|mr1)_\d{3}_\d{3}$/.exec(n);
    if (g) return types[g[1]] || g[1];
    if (n) { const x = n.replace(WD_STRIP, '').replace(/_/g, ' '); return x.charAt(0).toUpperCase() + x.slice(1); }
    return '0x' + e.id.toUpperCase();
  }
  function wdIndex() {
    if (WDX || !S.catalog || S.catalog.failed) return WDX;
    const C = S.catalog, byId = new Map(), byCat = {}, fits = {};
    for (const e of C.items) {
      e.name = wdName(e, C.types);
      const g = /^garment_s01_[a-z]+_(?:fr1|mr1)_(\d{3})_(\d{3})$/.exec(e.n || '');
      e.sub = g ? `${g[1]} · ${g[2]}` : e.t && e.n ? e.n : e.t ? '0x' + e.id.toUpperCase() : '';   // several Golf Clubs: the hash tells them apart
      e.text = `${e.name} ${e.sub} ${e.n || ''} ${e.id} 0x${e.id}`.toLowerCase();
      byId.set(e.id, e);
      (byCat[e.cat] ||= []).push(e);
      for (const g2 of e.g || []) (fits[g2] ||= []).push(e);
    }
    const rank = e => e.k === 'weapon_kit' ? (e.b ? 0 : 1) : e.k === 'camo' ? 2 : e.k === 'finish' ? 3 : 4;
    const anon = e => !e.t && !e.n ? 1 : 0;           // items known only by their hash go after the named ones
    for (const l of Object.values(byCat)) l.sort((a, b) => anon(a) - anon(b) || a.name.localeCompare(b.name) || a.sub.localeCompare(b.sub) || a.id.localeCompare(b.id));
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
  // what the list shows: the search, and with the filter on only items seen in a game-written save
  function wdFiltered(file, who, cat, gun) {
    const words = S.wd.q.toLowerCase().split(/\s+/).filter(Boolean);
    let list = wdOffered(file, who, cat, gun);
    if (S.wd.game) list = list.filter(e => e.tg[0] === 'game');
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

  function panelWardrobe(s) {
    const X = wdIndex(), R = S.items[s.file], W = S.wd;
    if (!X || !R) return loading('Reading this save…');
    const who = W.who, c = wdChar(s.file, who), d = draftOf(s.file);
    const head = `<div class="section-head"><h2>Wardrobe and gear</h2>${riskTag('caution')}
        <p>Adds clothing in every colour, makeup, piercings, hair, tattoos, phone mods, weapons, editions and weapon parts to Lucia’s or Jason’s inventory. Everything listed was seen in a save, most of it only in saves another tool had edited, so the game may drop some items. Nothing a character has already is added again, and nothing is worn or fitted: do that in the game. Tested on a PS5 for clothing: it shows in the wardrobe once the save loads. Not checked yet: the other items, and whether everything stays after the game saves and loads again.</p></div>
      <div class="saves wd-who" role="group" aria-label="Whose inventory">${['lucia', 'jason'].map(k => {
        const n = wdPickCount(s.file, k);
        return `<button class="save" data-act="wd-who" data-who="${k}" aria-pressed="${who === k}">${person(k, whoName(k))}${n ? `<span class="m fig">${nf.format(n)}</span>` : ''}</button>`;
      }).join('')}</div>`;
    if (!c || c.problem) return head + `<div class="callout danger">${esc(ERR['save_' + (c?.problem || 'items_layout')] || ERR.save_items_layout)}</div>`;
    const gunsHere = [...wdGuns(s.file, who)].filter(g => (X.fits[g] || []).length).sort((a, b) => (X.byId.get(a)?.name || a).localeCompare(X.byId.get(b)?.name || b));
    if (W.cat === 'gear' && !gunsHere.includes(W.gun)) W.gun = gunsHere[0] || null;
    const count = cat => cat === 'gear' ? gunsHere.reduce((a, g) => a + wdGear(s.file, who, g).length, 0) : wdOffered(s.file, who, cat).length;
    const picked = cat => wdPicks(s.file, who).filter(p => { const e = X.byId.get(p.item); return e && (e.cat === cat || (cat === 'gear' && e.cat === 'gear')); }).length;
    let groupOpen = false;
    const cats = WD_CATS.map(([id, name, clothing]) => {
      const first = clothing && !groupOpen;
      if (clothing) groupOpen = true;
      const n = count(id), p = picked(id);
      return `${first ? '<li class="wd-group" aria-hidden="true">Clothing</li>' : ''}<li><button class="wd-cat${clothing ? ' sub' : ''}" data-act="wd-cat" data-cat="${id}" aria-pressed="${W.cat === id}">
        <span class="nm">${name}</span><span class="n fig">${p ? `<b>${nf.format(p)}</b> / ` : ''}${nf.format(n)}</span></button></li>`;
    }).join('') + WD_MORE.map(m => { const p = m.picked ? m.picked(s, who) : 0;
      return `<li><button class="wd-cat" data-act="wd-cat" data-cat="${esc(m.id)}" aria-pressed="${W.cat === m.id}">
        <span class="nm">${m.name}</span><span class="n fig">${p ? `<b>${nf.format(p)}</b> / ` : ''}${nf.format(m.count(s, who))}</span></button></li>`; }).join('');
    return head + `<div class="wd-sum" id="wd-sum" aria-live="polite">${wdSummary(s)}</div>
      <div class="wd-layout"><nav aria-label="Categories"><ul class="wd-cats">${cats}</ul></nav>
        <div class="wd-main" id="wd-main">${wdMain(s, gunsHere)}</div></div>
      <div class="wd-foot"><div class="row"><button class="btn" data-act="wd-everything" data-who="${who}">${ic('plus')}${who === 'jason' ? 'Add everything for Jason' : 'Add everything for Lucia'}</button>
        <button class="btn" data-act="wd-clothing">${ic('plus')}Unlock all clothing for both</button>
        <button class="btn quiet" data-act="wd-clear-all" data-who="${who}" ${wdPickCount(s.file, who) ? '' : 'disabled'}>Clear all categories</button></div>
        <p class="note">Add everything picks every item in every category, and every part for the guns the character has or gets. Unlock all clothing picks every garment for Lucia and for Jason, nothing else; Saved outfits has the outfits.</p></div>
      <dl class="wd-legend">${Object.keys(WD_TAG).map(t => `<div><dt>${wdTag(t)}</dt><dd>${WD_LEGEND[t]}</dd></div>`).join('')}</dl>`;
  }
  const wdTag = t => `<span class="wd-tag wd-tag--${t}">${WD_TAG[t]}</span>`;

  // the picks, the size they add and the inventory slots they use, with the limits
  function wdSummary(s) {
    const who = S.wd.who, c = wdChar(s.file, who), X = WDX;
    if (!c || c.problem) return '';
    // the whole save's size and Lucia's slots count the Garage's picks too: they go in her inventory, and in the same file
    const e = wdEstimate(s.file, who), z = editSize(s.file), slots = who === 'lucia' ? luciaSlots(s.file) : c.items + e.rows + consRows(s.file, 'jason') + missingAmmoRows(s.file, 'jason') + ofRows(s.file, 'jason');
    const parts = [`<span class="lbl">Picked</span> <b class="fig">${nf.format(wdPickCount(s.file, who))}</b>`,
      z.add ? `<span class="lbl">Size</span> <b class="wd-val">${esc(`About ${kb(z.add)} KB more, ${mb(z.size)} MB in all`)}</b>` : '',
      `<span class="lbl">Inventory slots</span> <b class="wd-val">${esc(`${nf.format(slots)} of ${nf.format(X.max)}`)}</b>`].filter(Boolean);   // words with numbers: not .fig, which runs left to right as a whole
    const warn = [];
    if (z.limit && z.add) warn.push(z.size > z.limit ? `<div class="callout danger">${esc(`The Autosave can hold at most ${mb(z.limit)} MB. That’s more than the Autosave can take. Pick fewer items, or add them to a manual save instead.`)}</div>`
      : `<p class="note">${esc(`The Autosave can hold at most ${mb(z.limit)} MB.`)}</p>`);
    if (slots > X.max) warn.push(`<div class="callout danger">${esc(`More than Save Garage adds: at most ${nf.format(X.max)} slots. Pick fewer items.`)}</div>`);
    else if (slots > X.limit) warn.push(`<div class="callout">${esc(`More than the ${nf.format(X.limit)} slots most saves stay under. The game itself has saved up to ${nf.format(X.max)}, but it hasn’t been tested on a PS5.`)}</div>`);
    return `<div class="wd-stats">${parts.map(p => `<span>${p}</span>`).join('')}</div>${warn.join('')}`;
  }

  // the category's tools and a page of its items
  function wdMain(s, gunsHere) {
    const W = S.wd, who = W.who, X = WDX, more = WD_MORE.find(m => m.id === W.cat);
    if (more) return more.main(s, who);
    gunsHere ||= [...wdGuns(s.file, who)].filter(g => (X.fits[g] || []).length);
    if (W.cat === 'gear' && !gunsHere.length) return empty('This character has no guns yet. Pick some under Weapons first.', 'gun');
    const list = wdFiltered(s.file, who, W.cat, W.gun), all = wdOffered(s.file, who, W.cat, W.gun);
    const key = e => wdKey(who, e.id, W.cat === 'gear' ? W.gun : e.k === 'weapon_kit' ? e.g?.[0] : '');
    const d = draftOf(s.file), c = wdChar(s.file, who);
    const owned = W.cat === 'gear' ? 0 : W.cat === 'weapons' ? Object.keys(c.guns || {}).filter(g => X.byId.has(g)).length
      : (X.byCat[W.cat] || []).filter(e => e.c.includes(who === 'jason' ? 'J' : 'L') && c._have.has(e.id)).length;
    const pickedHere = list.filter(e => d.items[key(e)]).length;
    const picker = W.cat === 'gear' ? `<label class="wd-gun"><span>Gun</span><select data-wd-gunpick>${gunsHere.map(g =>
      `<option value="${esc(g)}" ${g === W.gun ? 'selected' : ''} data-no-i18n>${esc(X.byId.get(g)?.name || g)}</option>`).join('')}</select></label>` : '';
    const tools = `${picker}<div class="finder wd-tools"><span class="search">${ic('search')}<input type="search" placeholder="Search this category" aria-label="Search items" value="${esc(W.q)}" data-wd-q><kbd class="kbd" data-no-i18n aria-hidden="true">/</kbd></span>
      <div class="row"><button class="btn small primary" data-act="wd-all" ${list.length && pickedHere < list.length ? '' : 'disabled'}>Add all in this category</button>
        <button class="btn small quiet" data-act="wd-none" ${pickedHere ? '' : 'disabled'}>Clear</button></div>
      <label class="toggle"><input type="checkbox" role="switch" data-wd-game ${W.game ? 'checked' : ''}><span class="track" aria-hidden="true"></span> Only items seen in a game-written save</label></div>
      ${owned ? `<p class="note">${esc(`${nf.format(owned)} already in the inventory.`)}</p>` : ''}`;
    return tools + `<div id="wd-items">${all.length ? wdList(s, list) : empty('Everything in this category is already in the inventory.', 'check')}</div>`;
  }
  // a page of the category's items that match the search
  function wdList(s, list) {
    const W = S.wd, who = W.who, d = draftOf(s.file), ammoTab = new Set(gunPicksOf(d.guns, who));
    list ||= wdFiltered(s.file, who, W.cat, W.gun);
    if (!list.length) return `<div class="empty"><p>No items match. Clear the search.</p></div>`;
    const shown = list.slice(0, W.limit);
    const rows = shown.map(e => {
      const gun = W.cat === 'gear' ? W.gun : e.k === 'weapon_kit' ? e.g?.[0] : '';
      const on = !!d.items[wdKey(who, e.id, gun)] || (e.k === 'weapon' && ammoTab.has(e.id));
      const lock = e.k === 'weapon' && ammoTab.has(e.id);
      const name = e.k === 'weapon_kit' && e.b ? 'Standard kit, with its default parts' : e.name;
      return `<li class="${on ? 'on' : ''}"><label><input type="checkbox" data-wd-item="${esc(e.id)}" data-wd-gun="${esc(gun || '')}" data-wd-kind="${esc(e.k)}" ${on ? 'checked' : ''} ${lock ? 'disabled' : ''}>
        ${e.k === 'weapon' ? `<span class="pic">${weaponPic(e.n, e.t)}</span>` : ''}<span class="txt"><span class="nm"${e.k === 'weapon_kit' && e.b ? '' : ' data-no-i18n'}>${esc(name)}</span>${e.sub ? `<span class="sub" data-no-i18n>${esc(e.sub)}</span>` : ''}${lock ? '<span class="sub">Picked on the Ammo tab</span>' : ''}</span>
        <span class="tags">${e.tg.map(wdTag).join('')}</span></label></li>`;
    }).join('');
    return `<ul class="wd-list${W.cat === 'weapons' ? ' with-pics' : ''}">${rows}</ul>${list.length > shown.length ? `<div class="more"><button class="btn small" data-act="wd-more">${esc(`Show more (${nf.format(list.length - shown.length)} left)`)}</button></div>` : ''}`;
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
  function wdAddAll(file, who, cat, gun) {
    const add = (c, g, shown) => { for (const e of (shown ? wdFiltered : wdOffered)(file, who, c, g)) wdSet(file, who, e, c === 'gear' ? g : e.k === 'weapon_kit' ? e.g?.[0] : '', true); };
    if (cat !== 'all') { add(cat, gun, true); return; }
    add('weapons');
    for (const g of wdGuns(file, who)) add('gear', g);
    for (const [c] of WD_CATS) if (c !== 'weapons' && c !== 'gear') add(c);
  }
  // every garment the catalogue has for each character (the wardrobe list: clothing, accessories and the game's piercings; engine items.clothing_ids)
  function wdAddClothing(file) {
    for (const who of ['lucia', 'jason'])
      for (const [c, , clothing] of WD_CATS)
        if (clothing || c === 'piercings') for (const e of wdOffered(file, who, c)) if (e.l === 4) wdSet(file, who, e, '', true);
  }
  // re-render the section after a change of picks; a click on a single box only touches its row and the counts
  function wdRender(full) {
    const s = slotOf(S.slot);
    if (!s) return;
    if (full) { S.mainKey = ''; renderMain(); }
    else {
      const sum = $('#wd-sum');
      if (sum) sum.innerHTML = wdSummary(s);
      for (const b of $$('.wd-who .save')) {
        const n = wdPickCount(s.file, b.dataset.who), m = b.querySelector('.m');
        if (n && !m) b.insertAdjacentHTML('beforeend', `<span class="m fig">${nf.format(n)}</span>`); else if (m) { if (n) m.textContent = nf.format(n); else m.remove(); }
      }
    }
    renderPending(); renderCounts();
  }
  // Add all and Clear act on what the list shows; Clear all categories on every pick of the character
  function wdButtons(s) {
    const W = S.wd, d = draftOf(s.file), list = wdFiltered(s.file, W.who, W.cat, W.gun);
    const k = list.filter(x => d.items[wdKey(W.who, x.id, W.cat === 'gear' ? W.gun : x.k === 'weapon_kit' ? x.g?.[0] : '')]).length;
    const all = $('[data-act="wd-all"]'), none = $('[data-act="wd-none"]'), clear = $('[data-act="wd-clear-all"]');
    if (all) all.disabled = !list.length || k >= list.length;
    if (none) none.disabled = !k;
    if (clear) clear.disabled = !wdPickCount(s.file, W.who);
  }
  function onWardrobe(el) {
    const s = slotOf(S.slot), e = WDX?.byId.get(el.dataset.wdItem);
    if (!s || !e) return;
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
    wdButtons(s);
  }

  // ---- Saved outfits (engine/outfits.py): the saved outfits of two finished saves from other players copied into Lucia's
  // and Jason's outfit slots, and clearing or replacing a slot already in use. A part of Wardrobe and gear (WD_MORE); GET
  // /api/items carries what each character can take and each outfit slot's occupancy ('outfits'). The draft is
  // d.outfits[who] = [ids] to add, or {add: [ids], clear: [slot hexes]} once a slot is cleared or replaced (ofPicks,
  // ofClears and ofSetDraft read and write it). Outfit and garment names are the game's, kept as they are
  const OF_KIT_BYTES = 73, OF_ROW_BYTES = 70;         // an outfit's garment in its record ({KitName, StateName} and a comma); a wardrobe row
  const ofData = file => { const R = S.items[file]; return R && !R.failed ? R.outfits || null : null; };
  const ofChar = (file, who) => ofData(file)?.characters?.find(c => c.key === who) || null;
  // an outfit's garments can be added (the inventory read, or it holds no catalogue garment)
  const ofItemsOk = (c, o) => !(c.itemsProblem && o.garments.some(g => g.catalog));
  // an offered outfit a character can add now: its slot is empty and its garments can be added
  const ofCan = (c, o) => o.state === 'add' && ofItemsOk(c, o);
  const ofOpen = (file, who) => { const c = ofChar(file, who); return c && !c.problem ? c.outfits.filter(o => ofCan(c, o)) : []; };
  // the occupied outfit slots (the character's own outfits, or ones copied before), for the clear/replace controls
  const ofOccupied = (file, who) => { const c = ofChar(file, who); return c && !c.problem ? (c.outfitSlots || []).filter(sl => !sl.empty) : []; };
  // the picked outfits that will actually be written: a plain add into an empty slot, or a replace into a slot being cleared
  const ofWritten = (file, who) => { const c = ofChar(file, who); if (!c || c.problem) return [];
    const picked = new Set(ofPicks(file, who)), clears = new Set(ofClears(file, who));
    return c.outfits.filter(o => picked.has(o.id) && ofItemsOk(c, o) && (o.state === 'add' || (o.state === 'slot_in_use' && clears.has(o.slot)))); };
  // the slot control's value: 'replace:<id>' when an outfit of this slot is picked, else 'remove' when it is cleared, else 'keep'
  const ofSlotChoice = (file, who, slot) => { const c = ofChar(file, who), adds = new Set(ofPicks(file, who));
    const rep = (c?.outfits || []).find(o => o.slot === slot && adds.has(o.id));
    return rep ? 'replace:' + rep.id : ofClears(file, who).includes(slot) ? 'remove' : 'keep'; };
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
  // a garment's name: the catalogue's (the game's text, else its type), else the type of the name a hash search found
  function ofGarmentName(g) {
    const e = WDX?.byId.get(g.id);
    if (e && (e.t || e.n)) return e.name;
    const m = /^garment_s01_([a-z]+)_(?:fr1|mr1)_\d{3}_\d{3}$/.exec(g.n || '');
    return m ? S.catalog?.types?.[m[1]] || ofData(S.slot)?.types?.[m[1]] || m[1] : null;
  }
  // an outfit as a card: its box, its name (the game's) or number, where it was found, a short list of its garments (the
  // catalogue's names; costume pieces no save holds as an item are counted) and what picking it does, or why it can't be.
  // replacing: this outfit is the chosen replacement for the (in-use) slot it belongs to, so it will be written there
  function ofCard(c, o, title, on, replacing) {
    const can = ofCan(c, o), names = [], adds = [];
    let pieces = 0;
    for (const g of o.garments) {
      const name = ofGarmentName(g), add = (can || replacing) && g.catalog && !g.owned;
      if (name) names.push(`<li${add ? ' class="add"' : ''}><span data-no-i18n>${esc(name)}</span></li>`); else pieces++;   // the name isolated, the item in the page's direction
      if (add) adds.push(g.id);
    }
    if (pieces) names.push(`<li class="of-pieces">${pieces === 1 ? '1 costume piece' : `${nf.format(pieces)} costume pieces`}</li>`);
    const note = o.state === 'has' ? 'Already in this save.'
      : o.state === 'slot_in_use' ? (replacing ? 'Will replace the outfit in its slot.' : 'Its slot holds another outfit. Use “Your outfit slots” below to put this one in.')
      : !can ? 'Its wardrobe items can’t be added to this inventory.'
      : adds.length === 1 ? 'Adds 1 garment to the wardrobe.' : adds.length ? `Adds ${nf.format(adds.length)} garments to the wardrobe.` : '';
    const id = `of-${c.key}-${o.id}`, checked = (can && on) || o.state === 'has' || replacing;
    return `<li class="of-card${checked ? ' on' : ''}${can ? '' : ' off'}"><label><input type="checkbox" id="${id}" data-of="${c.key}" data-id="${esc(o.id)}" ${checked ? 'checked' : ''} ${can ? '' : 'disabled'}
          aria-describedby="${id}-g${note ? ` ${id}-note` : ''}">
        <span class="txt"><span class="nm"${title ? ' data-no-i18n' : ''}>${esc(title || `Outfit ${o.number}`)}</span>
        <span class="wd-tag">${o.src === 'both' ? 'In both saves' : 'In one save only'}</span></span></label>
      <ul class="of-garments" id="${id}-g">${names.join('')}</ul>${note ? `<p class="of-note" id="${id}-note">${note}</p>` : ''}</li>`;
  }
  // one occupied outfit slot's control: keep it, empty it, or replace it with a saved outfit that belongs in that slot
  function ofSlotRow(c, file, sl, titleDisp) {
    const who = c.key, choice = ofSlotChoice(file, who, sl.slot);
    const held = sl.has ? c.outfits.find(o => o.id === sl.has) : null;
    const label = held ? `Holds <span data-no-i18n>${esc(titleDisp(held))}</span>` : 'An outfit you saved in the game';
    const reps = c.outfits.filter(o => o.slot === sl.slot && ofItemsOk(c, o));
    const opts = [`<option value="keep"${choice === 'keep' ? ' selected' : ''}>Keep it</option>`,
                  `<option value="remove"${choice === 'remove' ? ' selected' : ''}>Remove (empty the slot)</option>`]
      .concat(reps.map(o => `<option value="replace:${esc(o.id)}"${choice === 'replace:' + o.id ? ' selected' : ''}>Replace with ${esc(titleDisp(o))}</option>`));
    return `<li class="of-slot${choice === 'keep' ? '' : ' on'}"><span class="of-slot-held">${label}</span>
      <label class="of-slot-ctl"><span class="vh">What to do with this outfit slot</span>
        <select data-of-slot="${who}|${sl.slot}">${opts.join('')}</select></label></li>`;
  }
  // the part's page: the character's outfits, the occupied slots' clear/replace controls, the empty-slot count and the actions
  function ofMain(s, who) {
    const O = ofData(s.file);
    const head = `<div class="section-head of-head"><h3>Saved outfits</h3>${riskTag('tested')}
        <p>Copies the saved outfits of two finished saves from other players into Lucia’s and Jason’s outfit slots. Each outfit goes into the slot it has in those saves: an empty slot is filled, and a slot you already use can be emptied or replaced below.</p></div>`;
    if (!O) return head + '<div class="callout">This part of the save can’t be read yet.</div>';
    const c = O.characters.find(x => x.key === who);
    if (!c || c.problem) return head + `<div class="callout danger">${esc(ERR['save_' + (c?.problem || 'outfits_layout')] || ERR.save_outfits_layout)}</div>`;
    const picks = new Set(ofPicks(s.file, who)), clears = new Set(ofClears(s.file, who)), open = c.outfits.filter(o => ofCan(c, o));
    const left = open.filter(o => !picks.has(o.id)).length;
    const leftAll = ['lucia', 'jason'].reduce((n, w) => n + ofOpen(s.file, w).filter(o => !ofPicks(s.file, w).includes(o.id)).length, 0);
    const written = ofWritten(s.file, who);              // empty-slot adds lower the free count, pure clears raise it, replaces are net zero
    const plainAdds = written.filter(o => o.state === 'add').length;
    const replaced = new Set(written.filter(o => o.state === 'slot_in_use').map(o => o.slot));
    const pureClears = [...clears].filter(sl => !replaced.has(sl)).length;
    const projFree = Math.max(0, Math.min(O.slots || 11, c.free - plainAdds + pureClears));
    const num = {}; for (const o of c.outfits) if (o.name) num[o.name] = (num[o.name] || 0) + 1;
    const seen = {}, titleGame = {};                     // two outfits with one name (Lucia's Nudist) are numbered
    for (const o of c.outfits) titleGame[o.id] = o.name ? o.name + (num[o.name] > 1 ? ` (${seen[o.name] = (seen[o.name] || 0) + 1})` : '') : null;
    const titleDisp = o => titleGame[o.id] || `Outfit ${o.number}`;
    const cards = c.outfits.map(o => {
      const replacing = o.state === 'slot_in_use' && picks.has(o.id) && clears.has(o.slot);
      return ofCard(c, o, titleGame[o.id], picks.has(o.id), replacing);
    }).join('');
    const occupied = ofOccupied(s.file, who);
    const slots = occupied.length ? `<div class="of-slots"><h4>Your outfit slots</h4>
        <p class="note">Each outfit slot this save already uses. Empty one to free it, or replace it with a saved outfit that belongs in that slot.</p>
        <ul class="of-slot-list" aria-label="Your outfit slots">${occupied.map(sl => ofSlotRow(c, s.file, sl, titleDisp)).join('')}</ul></div>` : '';
    return head + `<div class="callout">Most of their garments are costume pieces that no save holds as an item. Those can’t be added to the wardrobe, so the outfits keep them as the two saves do. Garments that are wardrobe items are added first, if the character hasn’t got them.</div>
      ${c.itemsProblem ? `<p class="note">${esc(ERR['save_' + c.itemsProblem] || ERR.save_items_layout)}</p>` : ''}
      <div class="wd-stats of-stats"><span><span class="lbl">Empty outfit slots left</span> <b class="wd-val">${esc(`${nf.format(projFree)} of ${nf.format(O.slots || 11)}`)}</b></span></div>
      <div class="row of-acts"><button class="btn small primary" data-act="of-these" data-who="${who}" ${left ? '' : 'disabled'}>Add these outfits</button>
        <button class="btn small" data-act="of-all" ${leftAll ? '' : 'disabled'}>Add all saved outfits</button>
        <button class="btn small quiet" data-act="of-none" data-who="${who}" ${picks.size || clears.size ? '' : 'disabled'}>Clear picks</button></div>
      <p class="note of-note-all">Add all saved outfits picks every outfit Lucia and Jason can add to an empty slot.</p>
      ${open.length || picks.size || occupied.length ? '' : empty('Nothing to add: each outfit is in this save already, or its slot holds another outfit.', 'check')}
      ${slots}
      <ul class="of-list" aria-label="Saved outfits">${cards}</ul>`;
  }
  // Add these outfits (the character shown), Add all saved outfits (both characters) and Clear picks (the character shown).
  // Adding keeps any clears/replaces already chosen; Clear picks resets both for that character
  function onOutfits(a, b) {
    const s = slotOf(S.slot);
    if (!s || !ofData(s.file)) return;
    const pick = who => ofSetDraft(s.file, who, [...ofPicks(s.file, who), ...ofOpen(s.file, who).map(o => o.id)], ofClears(s.file, who));
    if (a === 'of-these') pick(b.dataset.who);
    else if (a === 'of-all') { pick('lucia'); pick('jason'); }
    else if (a === 'of-none') ofSetDraft(s.file, b.dataset.who, [], []);
    wdRender(true);
    const next = $(`[data-act="${a === 'of-none' ? 'of-these' : 'of-none'}"]:not(:disabled)`) || $(`[data-act="${a}"]:not(:disabled)`);
    next?.focus({preventScroll: true});
  }
  // one offered outfit's box: add it to, or drop it from, the empty-slot adds (replaces are driven by the slot control)
  function onOutfitBox(el) {
    const s = slotOf(S.slot);
    if (!s) return;
    const who = el.dataset.of, cur = new Set(ofPicks(s.file, who));
    if (el.checked) cur.add(el.dataset.id); else cur.delete(el.dataset.id);
    ofSetDraft(s.file, who, [...cur], ofClears(s.file, who));
    wdRender(true);
    document.getElementById(el.id)?.focus({preventScroll: true});
  }
  // one occupied slot's control (a select): keep it, remove (clear) it, or replace it with an outfit that belongs there
  function onOutfitSlot(el) {
    const s = slotOf(S.slot);
    if (!s) return;
    const [who, slot] = el.dataset.ofSlot.split('|'), c = ofChar(s.file, who), v = el.value;
    const adds = new Set(ofPicks(s.file, who)), clears = new Set(ofClears(s.file, who));
    for (const o of (c?.outfits || [])) if (o.slot === slot) adds.delete(o.id);   // at most one outfit a slot
    clears.delete(slot);
    if (v === 'remove') clears.add(slot);
    else if (v.startsWith('replace:')) { adds.add(v.slice('replace:'.length)); clears.add(slot); }
    ofSetDraft(s.file, who, [...adds], [...clears]);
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
    edition: 'Edition, GTA+ or pack vehicle.', record: 'Comes with a record of its look and parts from a save.'};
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
  const gaDraft = file => { const d = draftOf(file), g = d.garage || (d.garage = {add: {}, give: {}, plates: {}, upgrades: {}, remove: {}, replace: {}, exp: false, seq: 0}); g.plates ||= {}; g.upgrades ||= {}; g.remove ||= {}; g.replace ||= {}; return g; };
  const gaUpCount = u => Object.values(u || {}).reduce((n, list) => n + (Array.isArray(list) ? list.length : 0), 0);
  const gaCount = g => Object.keys(g?.add || {}).length + Object.keys(g?.give || {}).length + Object.keys(g?.plates || {}).length + gaUpCount(g?.upgrades) + Object.keys(g?.remove || {}).length + Object.keys(g?.replace || {}).length;
  // a pick's key: its spot (one car a spot), its edition car, or a car copied without a spot; uid keeps a pick's place and
  // its controls' ids while its spot changes
  const gaKey = a => a.edition ? 'e:' + a.model : a.spot ? 's:' + a.spot : 'a:' + a.model + ':' + a.uid;
  const gaPut = (g, a) => { if (!a.uid) a.uid = ++g.seq; g.add[gaKey(a)] = a; return a; };
  // a garage edit (saved earlier, or copied from another save) into a draft's picks. A copy has no spots: its cars wait for
  // the first free spot, and copying the same edit again adds no more of them
  function gaMerge(d, e) {
    const g = d.garage || (d.garage = {add: {}, give: {}, plates: {}, upgrades: {}, remove: {}, replace: {}, exp: false, seq: 0}), had = {}, got = {};
    g.plates ||= {}; g.upgrades ||= {}; g.remove ||= {}; g.replace ||= {};
    // remove and replace name a car by its record id or a spot of this save: they are not carried to another save (a
    // copy or a restore drops them), the way a spot is, so a car of another save is never taken out by mistake
    for (const a of Object.values(g.add)) if (!a.edition && !a.spot) had[a.model] = (had[a.model] || 0) + 1;
    for (const a of e.add || []) {
      const m = String(a.model || '').toLowerCase();
      if (!/^[0-9a-f]{8}$/.test(m)) continue;
      if (!a.edition && !a.spot && (got[m] = (got[m] || 0) + 1) <= (had[m] || 0)) continue;
      const pl = a.record === 'donor' && typeof a.plate === 'string' && a.plate ? gaParsePlate(a.plate) : null;
      gaPut(g, {model: m, ...(a.edition ? {edition: true} : {}), ...(a.spot ? {spot: String(a.spot)} : {}), ...(a.record ? {record: a.record === 'donor' ? 'donor' : 'none'} : {}),
        ...(pl && !pl.error ? {plate: gaPlateText(pl.l, pl.r)} : {})});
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
  }
  const gaCanAdd = (file, plan) => gaVehicles(file) < (S.garage[file].maxVehicles || 40) && !!(gaTarget(file, plan) || gaSpotFor(file, plan));
  // the garage edit as garage.py takes it: edition cars first, then cars with a spot, then cars without one (which take
  // the first spot left), so a car without a spot never takes one picked for another
  function gaEdit(g) {
    if (!gaCount(g)) return null;
    const rank = a => a.edition ? 0 : a.spot ? 1 : 2;
    const add = Object.values(g.add || {}).sort((a, b) => rank(a) - rank(b))
      .map(a => ({model: a.model, ...(a.edition ? {edition: true} : {}), ...(a.spot ? {spot: a.spot} : {}), ...(a.record ? {record: a.record} : {}),
                  ...(a.plate && a.record === 'donor' ? {plate: a.plate} : {})}));
    const give = Object.keys(g.give || {}), plates = Object.values(g.plates || {}).map(p => ({key: p.key, from: p.from, to: p.to}));
    const upgrades = Object.entries(g.upgrades || {}).filter(([, a]) => Array.isArray(a) && a.length).map(([key, add]) => ({key, add}));
    const remove = Object.values(g.remove || {}).map(r => r.ident);
    const replace = Object.values(g.replace || {}).map(r => ({key: r.ident, model: r.model}));
    return {...(add.length ? {add} : {}), ...(give.length ? {properties: {give}} : {}), ...(plates.length ? {plates} : {}),
            ...(upgrades.length ? {upgrades} : {}), ...(remove.length ? {remove} : {}), ...(replace.length ? {replace} : {}), ...(g.exp ? {experimental: true} : {})};
  }
  // a plate as read() will show it, however it was written ("NZT EST", "NZTEST"), so the same plate is the same edit
  const gaPlateNorm = t => { if (!t) return ''; const p = gaParsePlate(t); return p.error ? String(t) : gaPlateText(p.l, p.r); };
  const gaSig = e => e ? JSON.stringify([(e.add || []).map(a => [a.model, a.spot || '', a.record || '', !!a.edition, gaPlateNorm(a.plate)]).sort(), [...(e.properties?.give || [])].sort(), !!e.experimental,
    (e.plates || []).map(p => [p.key, gaPlateNorm(p.to)]).sort(), (e.upgrades || []).map(u => [u.key, [...(u.add || [])].sort()]).sort(),
    [...(e.remove || [])].sort(), (e.replace || []).map(r => [r.key, r.model]).sort()]) : '';
  // the save's data, indexed once: the properties by id, the models by id with their search text, in list order
  function gaIndex(G) {
    if (G._ix) return G._ix;
    const props = new Map(G.properties.map(p => [p.id, p])), editionOf = {};
    for (const e of G.editionCars || []) editionOf[e.garage] = e.edition;
    const strip = t => String(t || '').replace(/^'\d+\s+/, '');
    const rank = {garage_seen: 0, edition: 1, garage_unseen: 2};
    const models = [...G.catalogue].map(m => ({...m, text: `${m.label} ${m.name} ${m.model} 0x${m.model} ${m.class}`.toLowerCase()}))
      .sort((a, b) => (rank[a.tag] ?? 3) - (rank[b.tag] ?? 3) || strip(a.label).localeCompare(strip(b.label)) || a.model.localeCompare(b.model));
    return (G._ix = {props, models, byId: new Map(models.map(m => [m.model, m])), editionOf});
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
    // drop any remove/replace whose spot no longer holds a car of the save (its data changed under the draft)
    const occupied = new Set((S.garage[file]?.vehicles || []).map(v => v.spotId).filter(Boolean));
    for (const spot of Object.keys(g.remove || {})) if (!occupied.has(spot)) delete g.remove[spot];
    for (const spot of Object.keys(g.replace || {})) if (!occupied.has(spot)) delete g.replace[spot];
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
  // what a car gets without asking (garage.py's "auto"): a garage_seen civilian car takes no record, so the game treats
  // it as undelivered and rebuilds it complete and registered (wheels/tyres and its mod subtree); any other car keeps the
  // donor record when it carries no upgrade words. Mirrors garage._record_mode so the picker sends what the engine resolves.
  const gaAutoRecord = m => m && m.tag === 'garage_seen' && !m.edition ? 'none'
    : (m?.donor && !(m.donor.upgrades || []).length ? 'donor' : 'none');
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
  const gaVehicles = (file, plan) => (S.garage[file].vehicles || []).length + Object.keys(gaDraft(file).add).length - Object.keys(gaDraft(file).remove || {}).length;

  function panelGarage(s) {
    const G = S.garage[s.file];
    const head = `<div class="section-head"><h2>Garage</h2>${riskTag('caution')}
        <p>Parks cars in free spots of the garages the save owns, adds edition cars, and gives garages and properties, each written the way the game writes it. Nothing is bought, and no money is spent.</p></div>`;
    if (G.problem) return head + `<div class="callout danger">${esc(ERR['save_' + G.problem] || ERR.save_layout_changed)}</div>`;
    const plan = gaPlan(s.file);
    return head + `<div class="wd-sum ga-sum" id="ga-sum">${gaSummary(s, plan)}</div>`
      + gaGarages(s, plan) + gaAddCar(s, plan) + gaEditions(s, plan) + gaSpecials(s, plan) + gaProperties(s);
  }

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
      if (m?.trunk) row(false);
      if (a.record === 'donor' && m?.donor) record(m.donor.bytes);
      const o = a.spot && plan.spots.get(a.spot), gk = o ? o.garage.key : null;
      if (gk && !firstIn.has(gk) && !o.garage.spots.some(x => x.car?.v)) { firstIn.add(gk); out.bytes += 22; }   // the garage's first car
    }
    for (const ids of Object.values(g.upgrades || {})) {
      for (let i = 0; i < (ids || []).length; i++) { row(false); out.bytes += 16; }   // one main row plus 4 bytes in the vehicle record
    }
    return out;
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

  // the picks' count, the vehicles, free spots, size and inventory slots, with the limits
  function gaSummary(s, plan) {
    const G = S.garage[s.file], g = gaDraft(s.file), n = gaCount(g), z = editSize(s.file), slots = luciaSlots(s.file);
    const cars = gaVehicles(s.file, plan), max = G.maxVehicles || 40, itemMax = G.itemMax || 4422;
    const parts = [`<span class="lbl">Picked</span> <b class="fig">${nf.format(n)}</b>`,
      `<span class="lbl">Vehicles</span> <b class="wd-val">${esc(`${nf.format(cars)} of ${nf.format(max)}`)}</b>`,
      `<span class="lbl">Free spots</span> <b class="fig">${nf.format(plan.free)}</b>`,
      z.add ? `<span class="lbl">Size</span> <b class="wd-val">${esc(`About ${kb(z.add)} KB more, ${mb(z.size)} MB in all`)}</b>` : '',
      slots != null ? `<span class="lbl">Inventory slots</span> <b class="wd-val">${esc(`${nf.format(slots)} of ${nf.format(itemMax)}`)}</b>` : ''].filter(Boolean);
    const warn = [];
    if (z.limit && z.add) warn.push(z.size > z.limit ? `<div class="callout danger">${esc(`The Autosave can hold at most ${mb(z.limit)} MB. That’s more than the Autosave can take. Pick fewer cars and garages, or add them to a manual save instead.`)}</div>`
      : `<p class="note">${esc(`The Autosave can hold at most ${mb(z.limit)} MB.`)}</p>`);
    if (cars > max) warn.push(`<div class="callout danger">${esc(`More than the ${nf.format(max)} vehicles the phone lists. Pick fewer cars.`)}</div>`);
    if (slots != null && slots > itemMax) warn.push(`<div class="callout danger">${esc(`There isn’t room in the inventory for all of these. Save Garage fills a character’s inventory up to ${nf.format(itemMax)} slots, the most the game has been seen to save. Pick fewer.`)}</div>`);
    return `<div class="wd-stats">${parts.map(p => `<span>${p}</span>`).join('')}</div>${warn.join('')}`;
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
    const extra = (v.installedParts || []).length;
    if (extra && !open) pills.push(`<span class="ga-mod-chip is-part">${esc(extra === 1 ? '1 part' : `${extra} parts`)}</span>`);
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
    return `<div class="ga-car-acts">${custBtn}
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
  function gaGarages(s, plan) {
    const G = S.garage[s.file], X = gaIndex(G), exp = gaExpOn(s.file), target = gaTarget(s.file, plan);
    const room = gaVehicles(s.file, plan) < (G.maxVehicles || 40);
    const carName = m => m ? `<span class="nm" data-no-i18n>${esc(m.label || m.name || m.model)}</span>` : '';
    const g = gaDraft(s.file);
    const spotLine = (x, o) => {
      const c = o.car, m = c?.v ? X.byId.get(c.v.model) || {label: c.v.label} : c?.pick ? X.byId.get(c.pick.model) : null, sid = gaSid(o.id), on = target === o.id;
      const rm = c?.v && g.remove[o.id], rep = c?.v && g.replace[o.id], repM = rep ? X.byId.get(rep.model) : null;
      const open = !!(c?.v && !rm && !rep && S.ga.open[`${s.file}:${o.id}`]);
      const dirtyCar = !!(c?.v && ((c.v.plateEdit && g.plates[c.v.key]) || (c.v.upgradeEdit && (g.upgrades[c.v.key] || []).length)));
      const flag = c?.pick ? '<span class="ga-flag new">Will be added</span>'
        : rm ? '<span class="ga-flag warn">Will be removed</span>'
        : rep ? '<span class="ga-flag new">Will be replaced</span>'
        : c?.v && c.v.where === 'exclusive' && !c.v.record ? '<span class="ga-flag">Waiting for delivery</span>'
        : dirtyCar ? '<span class="ga-flag new">Will be changed</span>' : '';
      const what = !c ? `<span class="ga-free">Free</span>${on ? '<span class="ga-flag new">Next car goes here</span>' : ''}`
        : c.taken ? '<span class="ga-free">Taken</span>'
        : `${gaPic(m, 'ga-thumb')}<span class="ga-cartxt">${carName(m)}${flag}${rep ? ` <span class="ga-repl-to">${ic('arrow-right', true)}${carName(repM || {label: rep.label || rep.model})}</span>` : ''}</span>`;
      // pick the garage, then the space (pull request #41 by HelloMoon-1): a free spot the page may fill takes the next car
      const here = !c && (!x.ambient || exp) && x.kind !== 'impound' ? `<button class="btn small quiet ga-here" data-act="ga-here" data-spot="${esc(o.id)}" aria-pressed="${on}"
          aria-describedby="${sid}-n ${gaGid(x.key)}" ${room ? '' : 'disabled'}>${ic('plus')}Add a car here</button>` : '';
      const meta = c?.v && !rm && !rep ? gaCarMeta(s.file, c.v, open) : '';
      const panel = open ? gaCustomizePanel(s.file, c.v, o, sid) : '';
      const cls = !c ? 'is-free' : c.pick || rep || dirtyCar ? 'is-new' : rm ? 'is-removing' : 'is-taken';
      return `<li id="${sid}" tabindex="-1" class="${cls}${on ? ' is-target' : ''}${open ? ' is-open' : ''}"><span class="ga-n" id="${sid}-n">${esc(`Spot ${o.index + 1}`)}</span>
        <span class="ga-car">${what}${here}</span>${meta}${c?.v ? gaCarActions(s.file, c.v, o, sid) : ''}${panel}</li>`;
    };
    const cards = plan.garages.map(x => {
      const freeN = x.spots.filter(o => !o.car).length, totalN = x.spots.length;
      const capFlag = x.kind !== 'impound' && totalN ? `<span class="ga-flag${freeN ? ' free' : ''}">${freeN ? esc(`${nf.format(freeN)} / ${nf.format(totalN)} free`) : 'Full'}</span>` : '';
      return `<li class="ga-garage${x.planned ? ' is-new' : ''}${x.ambient ? ' is-parking' : ''}">
        <div class="ga-head" id="${gaGid(x.key)}">${gaPropTitle(x.prop)}<span class="ga-flags">${capFlag}${x.ambient ? '<span class="ga-flag">Parking</span>' : ''}${x.planned ? '<span class="ga-flag new">Will be given</span>' : ''}</span></div>
        <ol class="ga-spots">${[...x.spots].sort((a, b) => a.index - b.index).map(o => spotLine(x, o)).join('')}</ol></li>`;
    }).join('');
    const placed = new Set([...plan.spots.values()].filter(o => o.car?.v).map(o => o.car.v));
    const loose = (G.vehicles || []).filter(v => !placed.has(v));
    const where = v => v.where === 'impound' ? 'Impounded' : v.where === 'exclusive' ? (v.record ? 'Edition car' : 'Waiting for delivery') : 'Personal vehicle';
    const edLoose = Object.values(gaDraft(s.file).add).filter(a => a.edition && !plan.spots.has(`${(G.editionCars || []).find(e => e.model === a.model)?.garage}:0`));
    const looseList = loose.map(v => `<li>${gaPic(X.byId.get(v.model), 'ga-thumb')}${carName(X.byId.get(v.model) || {label: v.label})}<span class="ga-flag">${where(v)}</span></li>`).join('')
      + edLoose.map(a => `<li class="is-new">${gaPic(X.byId.get(a.model), 'ga-thumb')}${carName(X.byId.get(a.model))}<span class="ga-flag new">Will be added</span><span class="ga-flag">Waiting for delivery</span></li>`).join('');
    return `<div class="group ga-own"><div class="section-head"><h3>Your garages</h3>${riskTag('tested')}
        <p id="ga-plate-help">Select Customize on a parked car to change its plate or install Turbo, Transmission, and Nitrous — confirmed on a PS5. Plates take up to 3 letters or numbers on each side of the state emblem (3 on the right). Engine stages and visual mods vary by vehicle and aren’t editable yet.</p></div>
      ${gaUpgradeBar(s.file, plan)}
      ${plan.garages.length ? `<ul class="ga-garages">${cards}</ul>` : empty('This save has no garage yet. Give one under Garages and properties.', 'car')}
      ${looseList ? `<h4 class="ga-sub">Not in a garage</h4><ul class="ga-loose">${looseList}</ul>` : ''}</div>`;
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
    return gaPlateField({id: `ga-plate-${k}`, data: `data-ga-plate="${k}"`, l: h.l, r: h.r, pic: p && !h.error ? gaLay(h.l, h.r) : v.plate || '',
      describe: `${sid}-n ga-plate-err-${k}`}) + gaPlateErr('ga-plate-err-' + k);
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
    const up = (m.donor.upgrades || []).length;
    return `<label class="ga-sel"><span>Record</span><select id="ga-rec-${a.uid}" data-ga-record="${esc(key)}">
      <option value="donor" ${a.record === 'donor' ? 'selected' : ''}>${esc(T(up ? 'With a car record that has upgrades' : 'With a car record'))}</option>
      <option value="none" ${a.record !== 'donor' ? 'selected' : ''}>${esc(T('Without a car record'))}</option></select></label>`;
  }

  // Add a car: the cars picked so far with their spot and record, then the models by class with a search
  function gaAddCar(s, plan) {
    const G = S.garage[s.file], X = gaIndex(G), g = gaDraft(s.file), W = S.ga;
    const picks = Object.entries(g.add).filter(([, a]) => !a.edition).sort((p, q) => p[1].uid - q[1].uid);
    const pickList = picks.length ? `<h4 class="ga-sub" id="ga-picks-h">Cars to add</h4>${picks.some(([, a]) => a.record === 'donor') ? gaPickPlateNote('ga-pplate-note') : ''}<ul class="ga-picks" aria-labelledby="ga-picks-h">${picks.map(([key, a]) => {
      const m = X.byId.get(a.model);
      return `<li>${gaPic(m, 'ga-thumb')}<span class="ga-pick-nm"><span class="nm" data-no-i18n>${esc(m?.label || a.model)}</span>${m ? `<span class="sub">${esc(gaClass(m.class))}</span>` : ''}</span>
        <span class="ga-pick-ctl">${gaSpotSelect(s.file, plan, key, a)}${gaRecordSelect(key, a, m)}${gaPickPlate(key, a)}
        <button class="btn small quiet" data-act="ga-remove" data-key="${esc(key)}">Remove</button></span>${a.record === 'donor' ? gaPlateErr('ga-pplate-err-' + a.uid) : ''}</li>`;
    }).join('')}</ul>` : '';
    const expOn = gaExpOn(s.file);
    // ungaragerable models (aircraft/boats/trains/military/emergency/...) stay out of the picker until Experimental is on:
    // the game has no story-mode way to own them, so a car added from one spawns incomplete and can stop the save loading
    const vis = m => !m.special && (expOn || m.tag !== 'garage_unseen');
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
        · <span>${esc(`Spot ${to.index + 1}`)}</span></span><button class="btn small quiet" data-act="ga-target-clear">First free spot</button></div>` : '';
    return `<div class="group ga-add"><div class="section-head"><h3>Add a car</h3>${riskTag('caution')}
        <p>Puts a car in a free spot, as the game parks one. Where a save holds a record of the model’s look and parts, the car comes with it. A car added with a record was tested on a PS5: the game delivered it when asked. Without one, the game has to make the record when the car first comes out, which a PS5 test still has to show.</p>
        <p>Turbo, transmission and nitrous work on parked cars under Your garages — confirmed on a PS5. Newly added cars and engine stages aren’t supported yet.</p></div>
      ${expOn
        ? `<div class="callout danger">${esc('With Experimental on, the picker also lists vehicles the game keeps no story-mode way to own — aircraft, boats, construction machines, military and emergency vehicles. A car added from one has no wheels until the game rebuilds it, which it can’t do for these, and adding one can make GTA VI refuse to load the save. Save Garage keeps a backup, but add one at a time and load the game to check before you rely on it.')}</div>`
        : unseenHeld ? `<div class="callout">${esc('Some vehicles aren’t shown — aircraft, boats, trains, military, emergency and other kinds never kept in a game garage. The game has no story-mode way to own them, so a car added from one spawns with no wheels and can stop the save loading. Turn on Experimental under Garages and properties to add one anyway.')}</div>` : ''}
      ${!repFor && noSpot && !to ? '<div class="callout">No free spot. Give a garage under Garages and properties first.</div>' : ''}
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
        <div><dt><span class="wd-tag ga-tag--record">Car record</span></dt><dd>${GA_LEGEND.record}</dd></div></dl></div>`;
  }
  // the models the class, the filter and the search leave: the search reads the class in the page's language too, and
  // skips spaces and dashes, so 300h finds the 300-H (as pull request #41's search does)
  function gaFiltered(file) {
    const X = gaIndex(S.garage[file]), W = S.ga, words = W.q.toLowerCase().split(/\s+/).filter(Boolean), cls = {};
    const expOn = gaExpOn(file);
    const squash = t => t.replace(/[\s\u2010-\u2015-]+/g, '');
    const text = m => m.text + ' ' + (cls[m.class] ??= String(T(gaClass(m.class))).toLowerCase());
    return X.models.filter(m => !m.special && (expOn || m.tag !== 'garage_unseen') && (!W.cls || m.class === W.cls) && (!W.seen || m.tag === 'garage_seen')
      && words.every(w => { const t = text(m); return t.includes(w) || squash(t).includes(squash(w)); }));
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
    for (const a of Object.values(g.add)) if (!a.edition) n[a.model] = (n[a.model] || 0) + 1;
    // an ungaragerable model's catalogue reason, as a tooltip: why the game keeps no story-mode way to own one
    const why = m => m.tag === 'garage_unseen' && m.reason ? ` title="${esc(m.reason)}"` : '';
    const shown = list.slice(0, W.limit);
    const meta = `<div class="ga-meta"><span class="ga-count">${esc(list.length === 1 ? '1 vehicle' : `${nf.format(list.length)} vehicles`)}${shown.length < list.length ? esc(` · showing ${nf.format(shown.length)}`) : ''}</span></div>`;
    const more = list.length > shown.length ? `<div class="more"><button class="btn small" data-act="ga-more">${esc(`Show more (${nf.format(list.length - shown.length)} left)`)}</button></div>` : '';
    if (W.view !== 'list') {
      const cards = shown.map(m => {
        const picked = n[m.model] || 0;
        const badges = [picked ? `<span class="wd-tag ga-tag--picked">${esc(`${nf.format(picked)} picked`)}</span>` : '',
          m.owned ? '<span class="wd-tag ga-tag--owned">In this save</span>' : ''].filter(Boolean).join('');
        const parked = m.owned ? gaParked(s.file, plan, m.model) : '';
        return `<li class="ga-card${picked ? ' on' : ''}"${why(m)}>
          <div class="ga-card-media">${gaPic(m, 'ga-card-pic')}${badges ? `<div class="ga-card-badges">${badges}</div>` : ''}</div>
          <div class="ga-card-body">
            <span class="nm" data-no-i18n>${esc(m.label || m.name || m.model)}</span>
            <span class="sub"><span>${esc(gaClass(m.class))}</span>${m.edition ? `<span data-no-i18n> · ${esc(m.edition)}</span>` : ''}</span>
            <div class="ga-card-tags">${gaTagChip(m.tag)}${gaAutoRecord(m) === 'donor' ? '<span class="wd-tag ga-tag--record">Car record</span>' : ''}${parked}</div>
          </div>
          <div class="ga-card-foot"><button class="btn small" data-act="ga-add" data-id="${esc(m.model)}" ${can ? '' : 'disabled'}>${ic('plus')}Add</button></div>
        </li>`;
      }).join('');
      return `${meta}<ul class="ga-grid">${cards}</ul>${more}`;
    }
    const rows = shown.map(m => `<li class="${n[m.model] ? 'on' : ''}"${why(m)}><div class="ga-mrow">${gaPic(m)}
        <span class="txt"><span class="nm" data-no-i18n>${esc(m.label || m.name || m.model)}</span><span class="sub"><span>${esc(gaClass(m.class))}</span>${m.edition ? `<span data-no-i18n> · ${esc(m.edition)}</span>` : ''}</span></span>
        <span class="tags">${gaTagChip(m.tag)}${gaAutoRecord(m) === 'donor' ? '<span class="wd-tag ga-tag--record">Car record</span>' : ''}${m.owned ? '<span class="wd-tag">In this save</span>' + gaParked(s.file, plan, m.model) : ''}${n[m.model] ? `<span class="wd-tag ga-tag--picked">${esc(`${nf.format(n[m.model])} picked`)}</span>` : ''}</span>
        <button class="btn small" data-act="ga-add" data-id="${esc(m.model)}" ${can ? '' : 'disabled'}>${ic('plus')}Add</button></div></li>`).join('');
    return `${meta}<ul class="ga-list${shown.some(gaArt) ? ' with-pics' : ''}">${rows}</ul>${more}`;
  }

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
      else state = `<button class="btn small" data-act="ga-ed" data-id="${esc(e.model)}" data-value="none" ${room ? '' : 'disabled'}>Add, waiting for delivery</button>
        <button class="btn small" data-act="ga-ed" data-id="${esc(e.model)}" data-value="donor" ${room && e.donor ? '' : 'disabled'}>Add, delivered</button>`;
      return `<li class="ga-ed${a ? ' is-new' : ''}">${gaPic(m)}<div class="ga-ed-txt"><span class="nm" data-no-i18n>${esc(e.label)}</span>
          <span class="sub"><span data-no-i18n>${esc(e.edition)}</span> · ${gaPropTitle(garage)}</span></div><div class="ga-ed-act">${state}</div></li>`;
    }).join('');
    return `<div class="group ga-eds"><div class="section-head"><h3>Edition cars</h3>${riskTag('caution')}
        <p>Each as the game writes it: waiting for delivery, so the game delivers it, or delivered, together with its garage.</p></div>
      ${(G.editionCars || []).some(e => !e.owned && g.add['e:' + e.model]?.record === 'donor') ? gaPickPlateNote('ga-eplate-note') : ''}<ul class="ga-ed-list">${cards}</ul></div>`;
  }

  // Experimental: special vehicles the game gives no way to own in the story (military, emergency, service). Offered on
  // their own — never in the normal car list — and added like any other car, with the donor record that lets the game
  // deliver one, as it delivered the Rhino Tank (issue #45). Collapsed by default, so it stays opt-in.
  function gaSpecials(s, plan) {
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
      return `<li class="ga-ed${picked ? ' is-new' : ''}">${gaPic(m)}<div class="ga-ed-txt"><span class="nm" data-no-i18n>${esc(m.label || m.name || m.model)}</span>
          <span class="sub"><span>${esc(gaClass(m.class))}</span>${tested ? ` · ${riskTag('tested')}` : ''}</span></div>
        <div class="ga-ed-act">${state}</div></li>`;
    }).join('');
    return `<details class="group ga-specials" data-keep="gaSpecials" ${S.keep.gaSpecials ? 'open' : ''}>
        <summary class="section-head ga-specials-head">${ic('chevron-down')}<span class="ga-specials-title"><h3>Special vehicles</h3>${riskTag('experimental')}</span></summary>
        <p>Military, emergency and service vehicles the game gives no way to own in the story. Each is added like any car, with a record so the game can deliver it. Only the Rhino Tank has been delivered on a PS5; the rest take the same route but no PS5 has shown them yet.</p>
        ${noSpot ? '<div class="callout">No free spot. Give a garage under Garages and properties first.</div>' : ''}
        <ul class="ga-ed-list">${cards}</ul></details>`;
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
      const on = !!g.give[p.id], chips = [p.owned ? '<span class="wd-tag ga-tag--owned">Owned</span>' : '',
        p.kind !== 'garage' ? `<span class="wd-tag${GA_EXP.has(p.kind) ? ' ga-tag--exp' : ''}">${GA_KIND[p.kind]}</span>` : '',
        X.editionOf[p.id] ? `<span class="wd-tag wd-tag--edition" data-no-i18n>${esc(X.editionOf[p.id])}</span>` : '',
        p.storyGiven ? '<span class="wd-tag">Given by the story</span>' : '', p.layout === 'mega' ? '<span class="wd-tag wd-tag--edited">Edited saves only</span>' : ''].join('');
      return `<li class="${on ? 'on' : ''}${p.owned ? ' owned' : ''}"><label><input type="checkbox" id="ga-give-${esc(p.id)}" data-ga-give="${esc(p.id)}" ${p.owned || on ? 'checked' : ''} ${p.owned ? 'disabled' : ''}>
        <span class="txt">${gaPropTitle(p)}<span class="sub">${spotsText(p)}</span></span><span class="tags">${chips}</span></label></li>`;
    };
    const normal = G.properties.filter(p => !GA_EXP.has(p.kind)), more = G.properties.filter(p => GA_EXP.has(p.kind));
    const rank = p => (p.kind === 'edition' ? 1 : 0);
    return `<div class="group ga-props"><div class="section-head"><h3>Garages and properties</h3>${riskTag('caution')}
        <p>Gives a garage the way the game records one you own, with its spots empty. A garage Vice City Real Estate sells also gets a $0 purchase in the bank’s history, as buying it would add; nothing is paid.</p></div>
      <ul class="wd-list ga-prop-list">${[...normal].sort((a, b) => rank(a) - rank(b)).map(item).join('')}</ul>
      <div class="ga-exp">
        <label class="toggle"><input type="checkbox" role="switch" id="ga-exp" data-ga-exp aria-describedby="ga-exp-help" ${exp ? 'checked' : ''}><span class="track" aria-hidden="true"></span> Experimental: story safehouses, impound lots and garages never on sale</label>
        <p class="note" id="ga-exp-help">These can break the story, so they stay hidden until this is on.</p>
        ${exp ? `<div class="callout danger">They can break the story. Missions decide which safehouse you have and when, and no game save has two at once. Every save has the impound lots already, and the game never puts the last two garages on sale. A story safehouse’s parking spots can take cars too while this is on.</div>
          <div class="ga-exp-risk">${riskTag('experimental')}</div>
          <ul class="wd-list ga-prop-list">${more.map(item).join('')}</ul>` : ''}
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
    } else if (d.gaGive !== undefined) gaGive(s.file, d.gaGive, el.checked);
    else if (d.gaExp !== undefined) { if (el.checked) S.ga.exp = true; else gaExpOff(s.file); }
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
  function gaAdd(file, model) {
    const G = S.garage[file], g = gaDraft(file), m = gaIndex(G).byId.get(model), plan = gaPlan(file), t = gaTarget(file, plan);
    const o = t ? plan.spots.get(t) : gaSpotFor(file, plan);
    if (!m || !o) return false;
    gaPut(g, {model, spot: o.id, record: gaAutoRecord(m)});
    if (t) S.ga.target = null;                  // one car a spot: the car after it goes to the first free spot again
    gaTidy(file);
    return true;
  }
  // the model chosen while replacing a parked car: it goes into that car's spot in its place (the car is taken out and
  // this model added there by garage.py's replace). Replace and remove are one or the other on a spot.
  function gaReplacePick(file, model) {
    const rf = S.ga.replaceFor;
    if (!rf || rf.file !== file) return false;
    const m = gaIndex(S.garage[file]).byId.get(model);
    if (!m) return false;
    const g = gaDraft(file);
    g.replace[rf.spot] = {spot: rf.spot, ident: rf.ident, model, label: m.label || m.name || model};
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
      const li = box.closest('li'), txt = li?.querySelector('.ga-cartxt'), flag = txt?.querySelector('.ga-flag.new');
      const dirtyCar = !!(g.plates[v.key] || (g.upgrades?.[v.key] || []).length);
      if (dirtyCar && !flag) txt?.insertAdjacentHTML('beforeend', '<span class="ga-flag new">Will be changed</span>');
      else if (!dirtyCar && flag) flag.remove();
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
  // Experimental off: its properties, the cars in parking spots, and any ungaragerable (garage_unseen) picks go
  function gaExpOff(file) {
    const G = S.garage[file], g = gaDraft(file), X = gaIndex(G), P = X.props;
    for (const pid of Object.keys(g.give)) if (GA_EXP.has(P.get(pid)?.kind)) delete g.give[pid];
    for (const [k, a] of Object.entries(g.add)) {
      const m = !a.edition && X.byId.get(a.model);
      if (/:ambient:/.test(a.spot || '') || (m && m.tag === 'garage_unseen' && !m.special)) delete g.add[k];
    }
    S.ga.exp = false;
    gaTidy(file);
  }
  // the review list's lines for the garage picks (in English, as the review keeps the game's names)
  function gaReview(file) {
    const G = S.garage[file], g = gaDraft(file), adds = Object.values(g.add), gives = Object.keys(g.give), ups = gaUpCount(g.upgrades);
    const rems = Object.values(g.remove || {}), reps = Object.values(g.replace || {});
    if (!G || G.failed || G.problem) return [adds.length && {label: 'Vehicles added', value: '', newValue: adds.length}, gives.length && {label: 'Properties given', value: '', newValue: gives.length}, ups && {label: 'Vehicle upgrades', value: '', newValue: ups}, rems.length && {label: 'Vehicles removed', value: '', newValue: rems.length}, reps.length && {label: 'Vehicles replaced', value: '', newValue: reps.length}].filter(Boolean);
    const X = gaIndex(G), name = id => X.byId.get(id)?.label || id, prop = id => gaPropName(X.props.get(id)) || id;
    const plate = a => a.record === 'donor' ? `, plate ${a.plate || GA_DONOR}` : '';
    const carAt = spot => gaCarAt(file, spot).label;
    return [...adds.map(a => {
      if (a.edition) { const e = (G.editionCars || []).find(x => x.model === a.model); return {label: `Edition car added: ${e?.label || name(a.model)} (${e?.edition || ''})`, value: '', newValue: (a.record === 'donor' ? 'delivered' : 'waiting for delivery') + plate(a)}; }
      const [pid, x, y] = (a.spot || '').split(':');
      return {label: `Vehicle added: ${name(a.model)}${a.spot ? ` (${prop(pid)}${x === 'ambient' ? ', parking' : ''}, spot ${Number(y ?? x) + 1})` : ''}`, value: '', newValue: (a.spot ? 'added' : 'first free spot') + plate(a)};
    }), ...rems.map(r => ({label: `Vehicle removed: ${r.label || r.ident}`, value: 'parked', newValue: 'removed'})),
    ...reps.map(r => ({label: `Vehicle replaced: ${carAt(r.spot)}`, value: carAt(r.spot), newValue: `${name(r.model)}`})),
    ...gives.map(pid => ({label: `Property given: ${prop(pid)}`, value: '', newValue: 'owned'})),
    ...Object.values(g.plates || {}).map(p => { const v = (G.vehicles || []).find(x => x.key === p.key); return {label: `Plate: ${v ? name(v.model) : p.key}`, value: p.from, newValue: p.to}; }),
    ...Object.entries(g.upgrades || {}).filter(([, a]) => a?.length).map(([k, a]) => { const v = (G.vehicles || []).find(x => x.key === k); return {label: `Upgrades: ${v ? name(v.model) : k}`, value: '', newValue: a.map(id => GA_UP_LABELS[id] || id).join(', ')}; })];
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
  // the activities pick: 'full' for verified lines and raises, else the counter; 'full' on an inferred line, and Bret's
  // decks, need unverified_ok
  // courses: the shooting-range courses picked one by one (issue #37), kept while the shooting ranges stay picked
  function actPick(lines, cur, courses) {
    const level = {};
    for (const k of cur) { const l = lines.find(x => x.key === k) || {}; level[k] = l.confidence === 'verified' || canRaise(l) ? 'full' : 'counter'; }
    return {lines: [...cur], level, unverified_ok: cur.has('bret') || [...cur].some(k => level[k] === 'full' && (lines.find(x => x.key === k) || {}).confidence !== 'verified'),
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
        ${failed.length ? `<div class="callout danger">These picks don’t work on this save, so saving would fail: ${failed.map(esc).join(', ')}. Undo them, or reload the save.</div>` : ''}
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
    let act;
    if (full && raise) act = `<button class="btn small pick${picked ? ' on' : ''}" data-act="line-pick" data-line="${esc(l.key)}" aria-pressed="${picked}">${picked ? 'Picked' : 'Raise to gold'}</button>`;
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

  // ---- missed events (engine/socialposts.py, experimental): re-offer a time-limited side activity that can no longer
  // be started, by marking its announcement post read in the save. GET /api/completion carries 'missedEvents'; picks go
  // in draftOf(file).completion.missedEvents as {event key: 'read' | 'delivered'}, and change no 100% line.
  const ME_HELP = {collab1010: 'A Chapter 3 side task: photograph five murals, enter the code 1010 at the garage behind Slator Towing, and win a one-off ’95 Grotti Cheetah and its garage.'};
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
      let body;
      if (!ev.present) body = '<span class="why">The post hasn’t appeared in this save yet, so there’s nothing to re-offer.</span>';
      else body = `<label class="toggle"><input type="checkbox" role="switch" data-act="me-pick" data-event="${esc(ev.key)}" ${picked ? 'checked' : ''}><span class="track" aria-hidden="true"></span> Re-offer this event</label>`
        + (picked ? `<fieldset class="me-modes"><legend class="vh">Which value to write</legend>${meMode(ev, 'read', mode)}${meMode(ev, 'delivered', mode)}</fieldset>
          <span class="note">Will be re-offered. Save edits to apply it.</span>`
          : ev.alreadyOn ? '<span class="note">This post is already marked read in this save.</span>' : '');
      return `<div class="field me-event"><div class="name"><span data-no-i18n>${esc(ev.name)}</span><span class="help">${esc(ME_HELP[ev.key] || '')}</span></div>
          <div class="inputs">${body}</div></div>`;
    };
    return `<div class="group"><div class="section-head"><h3>Missed events</h3>${riskTag('tested')}
        <p>Re-offer a time-limited side activity that can no longer be started, by marking its announcement post read in the save.</p>
        <p class="note">Confirmed in game, including on a save already past the story, where the activity normally can’t be started again. The method was found by eversi1ver on a GTA forum, and Kumima wrote up the steps in issue #68.</p></div>
        <div class="fields">${C.events.map(card).join('')}</div>
        <p class="note">Only the post’s state is changed, not the murals, code, car or garage: you play the activity in the game.</p></div>`;
  }

  function panelCompletion(s) {
    const C = S.comp[s.file];
    const missing = Object.keys(C.errors || {});
    schedulePreview(s.file);
    return `<div class="section-head"><h2>Completion</h2>${riskTag('tested')}
        <p>The game’s own 100% checklist for this save. Pick the lines to complete, or pick everything at once, and the figure it would reach shows before you save.</p></div>
      ${compSummary(s)}
      ${missing.length ? `<div class="callout">Some parts can’t be read in this save yet, usually because it’s early in the story: ${missing.map(esc).join(', ')}. Everything else works.</div>` : ''}
      ${checklistSections(s)}
      <details class="more-opts" data-keep="compMore" ${S.keep.compMore ? 'open' : ''}><summary>Every option, part by part</summary>
        <p class="note">The same edits in finer steps, plus extras the checklist doesn’t count: map discoveries, gym memberships, convenience-store robberies, single challenge categories, and the experiments.</p>
        ${stuntGroups(s)}${compParts(s)}</details>
      <details class="more-opts" data-keep="compMissed" ${S.keep.compMissed ? 'open' : ''}><summary>Missed events</summary>${missedEvents(s)}</details>
      <details class="more-opts" data-keep="compCheats" ${S.keep.compCheats ? 'open' : ''}><summary>Cheats</summary>${cheatParts(s)}</details>
      <details class="more-opts" data-keep="compLeft" ${S.keep.compLeft ? 'open' : ''}><summary>What’s left to play in the game</summary>${leftToPlay(s) || '<p class="note">Not available for this save.</p>'}</details>`;
  }

  // ---- cheats: GTA VI's 61 story cheats (challenges.read_cheats; engine/cheatdata.py is EizoVoid's mapping from
  // GTA-VI-61-CheatCodes-Unlocker, whose author tested the unlock on a PS5). One pick unlocks them all the way the game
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
    return `<div class="group cheats-part"><div class="section-head"><h3>Cheat unlocks</h3>${riskTag('caution')}
        <p>Unlocks the story cheats as if you had met each one’s condition in the game. EizoVoid tested the same edit on a PS5. ${nf.format(C.unlocked)} of ${nf.format(n)} are unlocked in this save. The game has one more, Super Jump, that can’t be unlocked here yet.</p></div>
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
    const [unlock, flag] = cheatPick(p, C), known = !!(C && !C.problem && C.cheats?.length), n = known ? C.cheats.length : 61;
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
    cards: ['Collectible cards', c => `All ${c.entries} cards in their 18 sets (the checklist needs 15); ${c.found} found in this save.${c.turnedIn ? ` ${c.turnedIn === 1 ? '1 card turned in.' : `${nf.format(c.turnedIn)} cards turned in.`}` : ''} The cards don’t appear in Lucia’s pocket.`],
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
      : l.confidence === 'verified' ? 'Marks each one played.' : l.key === 'bret' ? 'Sets the count only: deck progress isn’t in the save.' : 'Sets the checklist count; the individual results aren’t written, since no save has one played to copy.';
    const acts = `<div class="group"><div class="section-head"><h3>Activities</h3>${open.length > 1 ? '<button class="btn small" data-act="act-line" data-value="all">Complete all</button>' : ''}<p>Races, ranges, video games, pool, mini golf, drone trials and Bret’s target decks. Prize money, rewards and trophies for them aren’t given.</p></div>
      <div class="fields">${lines.map(l => `<div class="field${l.key === 'shootingranges' ? ' srfield' : ''}"><div class="name">${esc(label(l.label))}<span class="help">${nf.format(l.counter)} of ${nf.format(l.of)}. ${help(l)}${oldSilver(l) ? ' Save Garage 1.36 wrote these medals as gold; the game reads them as silver.' : ''}</span></div>
        <div class="inputs">${chosen.has(l.key) ? `<span class="note">${l.key === 'shootingranges' && d.activities2.courses ? (d.activities2.courses.length === 1 ? '1 course will get gold.' : `${nf.format(d.activities2.courses.length)} courses will get gold.`) : 'Will be completed.'} Save edits to apply it.</span> <button class="btn small" data-act="act-line-undo" data-value="${l.key}">Undo</button>`
          : canRaise(l) ? `<button class="btn small" data-act="act-line" data-value="${l.key}">Raise to gold</button>`
          : `<button class="btn small" data-act="act-line" data-value="${l.key}" ${l.counter >= l.of ? 'disabled' : ''}>${l.counter >= l.of ? 'Done' : 'Complete'}</button>`}</div>
        ${l.key === 'shootingranges' && (l.items || []).length ? rangeCourses(s, l) : ''}</div>`).join('')}</div></div>`;
    const h = C.hoops, ht = h.countyTotals || {};
    const hoopBox = `<div class="group"><div class="section-head"><h3>Basketball hoops</h3><p>The 100% checklist needs 90 of the game’s 100 hoops. Found ${h.found}, scored ${h.scored}. Every hoop is marked found and scored, with each county’s count (${Object.entries(ht).map(([k, v]) => `${esc(k)} ${v}`).join(', ')}, from the game’s own hoop numbers on public maps).</p></div>
      <div class="fields"><div class="field"><div class="name">Every hoop<span class="help">${h.scored} of ${h.total} scored.</span></div>
        <div class="inputs">${d.hoops ? `<span class="note">Will be scored. Save edits to apply it.</span> <button class="btn small" data-act="comp-undo" data-feature="hoops">Undo</button>` : `<button class="btn small" data-act="comp-add" data-feature="hoops" data-value="all" ${h.scored >= h.total ? 'disabled' : ''}>${h.scored >= h.total ? 'All scored' : 'Score all'}</button>`}</div></div></div></div>`;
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

  // the map's fog of war: every region Save Garage knows (fog.py)
  function mapGroup(s) {
    const F = S.world[s.file].fog, d = draftOf(s.file).world;
    let help = 'This part of the save can’t be read yet.', ctl = '';
    if (F?.problem) help = ERR['save_' + F.problem] || ERR.save_layout_changed;
    else if (F) {
      help = F.known >= F.mapTotal ? `Clears the fog of war from the whole map, all ${nf.format(F.mapTotal)} regions. This save has ${nf.format(F.regions)} uncovered, and ${nf.format(F.missing)} are still covered.`
        : `Clears the fog of war from the regions Save Garage knows so far, about ${nf.format(F.known)} of the map’s ${nf.format(F.mapTotal)}; the others stay covered until you explore them. This save has ${nf.format(F.regions)} uncovered, and ${nf.format(F.missing)} of the known ones are still covered.`;
      ctl = d.fog ? '<span class="note">Will be revealed. Save edits to apply it.</span> <button class="btn small" data-act="world-undo" data-what="fog">Undo</button>'
        : `<button class="btn small" data-act="world-fill" data-what="fog" ${F.missing ? '' : 'disabled'}>${F.missing ? 'Reveal the map' : F.known >= F.mapTotal ? 'Whole map revealed' : 'All known regions revealed'}</button>`;
    }
    return `<div class="group"><div class="section-head"><h3>Map</h3></div><div class="fields">${worldField('Reveal the map', 'tested', help, ctl)}</div></div>`;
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
    const atMax = LEVELS.every(a => c.levels[a].value === c.levels[a].max && dl[a] == null);
    const cells = LEVELS.map(a => {
      const x = c.levels[a], now = x.value + 1, max = x.max + 1, v = dl[a] != null ? dl[a] + 1 : now, id = `w-${a}-${key}`;
      const btn = (by, icon, text, off) => `<button type="button" id="${id}-${by > 0 ? 'up' : 'down'}" data-act="lvl-step" data-for="${id}" data-by="${by}" aria-labelledby="${id}-${by > 0 ? 'up' : 'down'} ${id}-l" ${off ? 'disabled' : ''}>${ic(icon)}<span class="vh">${text}</span></button>`;
      return `<div class="cell lvl ${dl[a] != null ? 'changed' : ''}">${ring({label: `<span id="${id}-l">${LEVEL_LABEL[a]}</span>`, icon: LEVEL_ICON[a], level: v, max, labelFor: id, changed: dl[a] != null})}
        <span class="stepper">${btn(-1, 'minus', 'Lower', v <= 1)}<input id="${id}" type="number" min="1" max="${max}" step="1" value="${v}" data-world="${a}" data-who="${key}" data-init="${now}" data-was="${now}"><span class="of" aria-hidden="true">/${max}</span>${btn(1, 'plus', 'Raise', v >= max)}</span>
        <span class="was">${dl[a] != null ? 'was ' + now : ''}</span></div>`;
    }).join('');
    return worldField(name, 'experimental', `Strength goes up to level ${L.max.muscle + 1}, cardio and focus up to level ${L.max.cardio + 1}. The game keeps each level in two places, and both are changed together.`,
      `<div class="levels">${cells}</div><div class="world-acts"><button class="btn small" data-act="world-fill" data-what="levels" data-who="${key}" ${atMax ? 'disabled' : ''}>Max all</button></div>`);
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
    if (c.profile != null) {
      const was = nf2.format(c.profile);
      rows += worldField('Criminal profile', 'experimental', `Now ${was}. The game calls it the criminal profile: a temperament score behind the Professional, Hardened, Violent, Psycho and Irredeemable profiles in the Jason & Lucia menu. Which score gives which profile isn’t known yet. Lucia starts a new game at ${nf.format(P.profileNewGame)}; saves written by the game hold ${nf.format(P.profileMin)} to ${nf2.format(P.profileMax)}.`,
        worldCell({what: 'profile', who: c.key, label: 'Score', min: P.profileMin, max: P.profileMax, step: 'any', value: dc.profile ?? Number(c.profile.toFixed(2)), init: Number(c.profile.toFixed(2)), was, changed: dc.profile != null}));
    }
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
    return `<div class="group" id="who-${c.key}" style="--tube: var(--sg-tube-${c.key === 'jason' ? 'jason' : 'lucia'})"><div class="section-head"><h3>${person(c.key === 'jason' ? 'jason' : 'lucia', c.name)}</h3></div><div class="fields">${rows}</div></div>`;
  }

  function relationshipGroup(P, d) {
    const R = P.relationship || {};
    let help, ctl = '';
    if (R.problem) help = (R.value != null ? `Now ${R.value}. ` : '') + (ERR['save_' + R.problem] || ERR.save_layout_changed);
    else {
      help = `Now ${R.value}. At this point in the story the game keeps it from ${R.lowerCap} to ${R.cap}, so that is the range here. The relationship level the game shows is stored on its own and isn’t changed.`;
      ctl = worldCell({what: 'relationship', label: 'Score', min: R.lowerCap, max: R.cap, step: 1, value: d.relationship ?? R.value, init: R.value, was: String(R.value), changed: d.relationship != null});
    }
    return `<div class="group"><div class="section-head"><h3>Jason and Lucia</h3></div><div class="fields">${worldField('Relationship', 'experimental', help, ctl)}</div></div>`;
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
      const same = v - 1 === x.value;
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
    mirror: 'This tracks your Criminal Profile, which looks like the trophy mirror Save Garage never edits.'};
  const TROPHY_REASON_ORDER = ['story', 'oneoff', 'money', 'hundred', 'waink', 'gangs', 'mirror', 'platinum'];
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
          if (S.tab === 'world') { S.mainKey = ''; renderMain(); }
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
    if (S.tab === 'wardrobe' && (!S.catalog || !S.items[file])) {      // the catalogue once, then what this save has
      if (!S.catalog) { try { S.catalog = await api('/api/items/catalog'); } catch (e) { S.catalog = {failed: e.code || 'request_failed'}; } }
      if (!S.items[file]) { try { S.items[file] = await api('/api/items?file=' + encodeURIComponent(file)); } catch (e) { S.items[file] = {failed: e.code || 'request_failed'}; } }
      S.mainKey = ''; renderMain(); return;
    }
    if (S.tab === 'garage' && !S.garage[file]) {                   // what this save has, and the model catalogue
      try { S.garage[file] = await api('/api/garage?file=' + encodeURIComponent(file)); } catch (e) { S.garage[file] = {failed: e.code || 'request_failed'}; }
      if (!S.garage[file].failed && !S.garage[file].problem) gaTidy(file);
      S.mainKey = ''; renderMain(); renderPending(); return;
    }
    if (S.tab !== 'money' && S.tab !== 'trophies' && S.tab !== 'wardrobe' && S.tab !== 'garage' && !S.detail[file]) {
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
    renderCounts();
  }

  function renderCounts() {
    const d = draftOf(S.slot);
    const n = {money: Object.keys(d.money).length, ammo: Object.keys(d.ammo).length + gunCount(d.guns) + consCount(d.consumables) + consCount(d.missingAmmo), stats: 0, all: 0};
    const feat = new Set((S.detail[S.slot]?.featured || []).flatMap(f => f.entries.map(e => `${e.group}:${e.row}`)));
    const stunt = S.stuntKeys[S.slot] || new Set();
    n.completion = compCount(d.completion, S.slot); n.world = worldCount(d.world); n.data = Object.keys(d.raw || {}).length; n.wardrobe = wdCount(d.items) + ofCount(d.outfits); n.garage = gaCount(d.garage);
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
              <button class="btn" data-act="go" data-view="edit">Edit more</button></div></div>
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
          <li><strong>Optional: upload your GTA VI save to PS Plus cloud storage.</strong><span class="path">That gives you a second backup. Turn off auto-sync for GTA VI until you know the edited save works.</span></li>
          <li><strong>${target ? 'Switch the PS5 to that account and delete its GTA VI save.' : 'Delete the GTA VI save on the PS5.'}</strong><span class="path">${PS5_DELETE}, then pick Grand Theft Auto VI.</span>
            <label class="check"><input type="checkbox" data-act="deleted" ${S.deleted ? 'checked' : ''}><span>I deleted the GTA VI save on my PS5</span></label></li>
          <li><strong>Click Send save to PS5, then start the transfer on the PS5.</strong><span class="path">${PS5_TRANSFER}, then pick “Save Garage” and choose Start Transfer.</span></li>
        </ol>
        ${snapshotNote(st)}
        ${st.slots.some(slot => slot.recovered) ? '<div class="callout info">Saves that hold your file from this computer keep their own mission titles on the PS5.</div>' : ''}
        <div class="opt"><label class="toggle small"><input type="checkbox" role="switch" data-ipv4-send aria-describedby="ipv4-help" ${S.ipv4 ? 'checked' : ''} ${running() ? 'disabled' : ''}><span class="track" aria-hidden="true"></span> Send over IPv4, the way older versions did</label> ${riskTag('experimental')}
          <p class="help" id="ipv4-help">Try this if the PS5 shows a network error right after you pick Save Garage. Some PS5s ask to get the save over IPv6, which some home networks block.</p></div>
        <div class="opt"><label class="toggle small"><input type="checkbox" role="switch" data-global-ipv6 aria-describedby="global-ipv6-help" ${S.globalIpv6 ? 'checked' : ''} ${running() ? 'disabled' : ''}><span class="track" aria-hidden="true"></span> Send over your main IPv6 address</label> ${riskTag('experimental')}
          <p class="help" id="global-ipv6-help">For a PS5 Pro that never opens the save connection (it reaches the native transfer screen but the send-back stalls). It points the PS5 at this computer’s main IPv6 address instead of its link-local one. Save Garage already switches to this on its own if the first tries don’t connect; this just forces it from the start.</p></div>
        <div class="opt"><label class="toggle small"><input type="checkbox" role="switch" data-overwrite-send aria-describedby="overwrite-help" ${S.overwrite ? 'checked' : ''} ${running() ? 'disabled' : ''}><span class="track" aria-hidden="true"></span> Try replacing without deleting the save on the PS5</label> ${riskTag('experimental')}
          <p class="help" id="overwrite-help">Stamps a newer transfer time on the outgoing save catalogue and file headers with a fresh source console ID so the PS5 may replace the existing GTA VI save during Data Transfer without deleting it first. Keep a backup first. If the PS5 still says there’s nothing to transfer, delete the GTA VI save on the PS5 as usual.</p></div>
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
  // or MIT (gta6-ps5-to-victory, whose notice is in engine/xboxsave.py)
  const MADE = [
    ['gta6-save-editor', 'https://github.com/CoreyLyu76/gta6-save-editor', 'CoreyLyu76',
      'Save Garage started from it: the local service, the money editor and the GarlicSaves client.', 'GNU GPL v3'],
    ['GarlicTransfer', 'https://github.com/earthonion/GarlicTransfer', 'earthonion',
      'Save Garage uses its PS5 Data Transfer code and signs in to GarlicSaves the way it does.', 'GNU GPL v3'],
    ['GTA-VI-61-CheatCodes-Unlocker', 'https://github.com/Eizovoid/GTA-VI-61-CheatCodes-Unlocker', 'EizoVoid',
      'Save Garage unlocks the 61 story cheats with its list of where the save keeps each one.', 'GNU GPL v3'],
    ['gta6-ps5-to-victory', 'https://github.com/Noamb15/gta6-ps5-to-victory', 'Noamb15',
      'Save Garage reads and writes the game’s save container with code ported from it, for saves from an Xbox, VIctory and Whiplash.', 'MIT']];
  // [name, where to find them when it isn't GitHub, what they did]
  const PEOPLE = [
    ['HelloMoon-1', '', 'PS5 Pro send-back support, the PS5 menu names in every language, troubleshooting for players in China, safer send-backs, reusing a download, saves on this computer, the transfer diagnostic, the save-padding fix, and the plate and spot-picker ideas.'],
    ['ImNotTom', '', 'the PS5 Pro findings behind the send-back fix.'],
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
        <section aria-labelledby="cr-type"><h2 id="cr-type">Fonts and icons</h2>
          <p>Archivo and Onest, SIL Open Font License 1.1. Icons from Lucide, ISC licence, and the GitHub mark from Simple Icons, CC0. The wordmark, the app icon and the gun and ammo icons were drawn for Save Garage.</p>
          <ul class="src-links" data-no-i18n><li>${outLink('fonts/Archivo-OFL.txt', 'Archivo-OFL.txt')}</li><li>${outLink('fonts/Onest-OFL.txt', 'Onest-OFL.txt')}</li><li>${outLink('icons-LICENSE.txt', 'icons-LICENSE.txt')}</li></ul></section>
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
        para('On the Completion tab, open Cheats and click Unlock all 61 cheats. Then save your edits and send the save back. The list there shows each cheat’s buttons, and an option lets you use them before the story ends.',
          'To use a cheat, press up on the D-pad to take out the phone, then hold L1 and R1 and press its buttons.',
          'Using a cheat in the game turns off trophies and saving for the rest of that session. The game has one more, Super Jump, that can’t be unlocked here yet.')],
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
      ['user-data', 'The PS5 asks what to transfer', para('Pick user data. It’s the right option for sending your saves back.')],
      ['wont-load', 'If the save won’t load',
        howList([['Delete the GTA VI save on the PS5 again.', AFTER_DELETE], ['On the Send back step, click Put the originals back.', 'This swaps your untouched saves back in.'], ['Send the saves to the PS5 again.']])
        + para('Then try fewer edits, starting with ones labelled Tested on PS5.')]]],
    ['updates', 'Updates', 'refresh', 0, [
      ['update', 'How do I update Save Garage?',
        para('You don’t have to. Save Garage downloads new versions in the background, checks their signature and installs them the next time you start it. When an update is ready, Restart now at the bottom of the page installs it straight away.',
          'Updates never touch your saves, your backups or your sign-in. The version you have is shown at the bottom of the page.')],
      ['update-failed', 'The bottom of the page says “Update failed”',
        para('Nothing changed, and Save Garage stays on the version you have. A download that didn’t finish or failed a check is tried again at the next check, or when you click Check for updates. The file update/update.log in the data folder says what happened.')],
      ['github', quote('Couldn’t reach GitHub to check for updates.'),
        para('Save Garage keeps working on the version you have. It checks again when it starts and every 6 hours, or when you click Check for updates.')]]],
    // 1.37.0: tips, through the Support dialog (its links open the website; Help itself links out only to the guide)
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
    const toc = HELP.map(([g, name, icon, flip]) => `<li><a href="#help-${g}">${ic(icon, flip)}<span>${name}</span></a></li>`).join('');
    const groups = HELP.map(([g, name, icon, flip, list]) => `
        <section class="help-group" id="help-${g}" aria-labelledby="help-${g}-h">
          <h2 id="help-${g}-h" tabindex="-1"><span class="porthole" aria-hidden="true">${ic(icon, flip)}</span>${name}</h2>
          <div class="qa-list">${list.map(([id, q, a]) => `
            <details class="qa" id="help-${id}" data-keep="help-${id}" ${S.keep['help-' + id] ? 'open' : ''}><summary><span class="qa-q">${q}</span>${ic('chevron-down')}</summary>
              <div class="qa-a">${a}</div></details>`).join('')}</div>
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
    console_timeout: ['download', 'no-answer'], decrypt_bad: ['download', 'unreadable'], download_failed: ['download'], upload_failed: ['send', 'nw']};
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
  const TIPS = [1, 5, 10];                         // the website's ?a= amounts, in US dollars: "$5" in every language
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
  // the tip choices, each a link to the website: $1, $5 and $10, and another amount (id: the label's)
  const tipChoices = id => `<div class="tip-pick"><p class="tip-label" id="${id}">Leave a tip</p>
      <div class="tips" role="group" aria-labelledby="${id}">${TIPS.map(a => `<a class="btn small tip" href="${SUPPORT_URL}?a=${a}" ${LINK_OUT} data-act="tip" data-value="${a}"><span data-no-i18n>$${a}</span></a>`).join('')}<a class="btn small tip" href="${SUPPORT_URL}" ${LINK_OUT} data-act="tip" data-value="other">Another amount</a></div>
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
    d.addEventListener('click', e => { if (e.target === d) d.close(); });   // the backdrop: the box fills the dialog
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
    const kind = info.kind === 'weapon' ? 'weapon' : 'vehicle';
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

  const changeLabel = c => c.label || ({bank: 'Bank account', pending: 'BuckMe pending', savings: 'Family Savings', stash: 'Bed stash', cash: 'Cash'})[c.kind] || c.kind;
  // a saved save's changes (slot.changes) as the Send back step lists them: the engine names each cheat it unlocked
  // ("Cheat unlocked: Drunk", docs/API.md), up to 61 lines, so those are one line with their count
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
            ${uploadNetworkHelp(job.hint)}
            ${job.kind === 'upload' && job.keyBusy ? `<div class="callout"><div>GarlicSaves’ key service is slow or busy right now, so the PS5 may give up and show NW-102254-4. Nothing is wrong with your PS5 or Save Garage.</div>
              <div>Keep this page open, wait a few minutes, then pick Save Garage on the PS5 again. Show details lists each try.</div></div>` : ''}
            ${['upload_no_files_yet', 'upload_no_files_unsupported'].includes(job.hint) ? `<div class="callout"><div>The PS5 stopped before any file arrived. If it’s still transferring, wait. Otherwise start Data Transfer again.</div>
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
          html = `<div class="job ok"><div class="stage">${esc(stage)}</div></div>`;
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
    recover: ['recover_check', 'encrypting', 'importing', 'ready_to_upload']};
  // waiting_receipts: the PS5 closed its side before the last files were confirmed, still part of sending (PR #32)
  const STAGE_AT = {key_retry: 'connecting', key_rate_wait: 'connecting', choose_account: 'reading_list', resigning: 'preparing', resign_check: 'preparing',
    waiting_receipts: 'transferring'};
  function stageList(job) {
    const list = STAGES[job.kind], at = list ? list.indexOf(STAGE_AT[job.stage] || job.stage) : -1;
    if (at < 0) return '';
    return `<ol class="stages">${list.map((k, i) => `<li${i < at ? ' class="done"' : i === at ? ' aria-current="step"' : ''}>${esc(STAGE[k])}</li>`).join('')}</ol>`;
  }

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
    return `<div class="copy-panel"><p><strong>Copy this save’s edits to:</strong> Each edit goes to the same thing in the other save: the bank, an ammo type, a stat or a World setting. Anything a save doesn’t have is left out. Garage cars go to the first free spot of each save. Plate changes stay with this save.</p>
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
    for (const [who, v] of Object.entries(e.outfits || {})) {         // merge the added outfits and cleared slots, either shape
      const inc = ofWho(v), cur = ofWho(d.outfits[who]);
      const add = [...new Set([...cur.add, ...inc.add])], clear = [...new Set([...cur.clear, ...inc.clear])];
      if (add.length || clear.length) d.outfits[who] = clear.length ? {add, clear} : add;
    }
    if (e.garage) { gaMerge(d, e.garage); if (S.garage[file] && !S.garage[file].failed && !S.garage[file].problem) gaTidy(file); }
  }

  function renderPending() {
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
      w.fog && {label: 'Map regions uncovered', value: F ? F.regions : '', newValue: F ? F.regions + F.missing : 'all known'},
      ...['lucia', 'jason'].flatMap(k => {
        const e = w[k], c = who(k), name = c?.name || (k === 'lucia' ? 'Lucia' : 'Jason');
        return !e ? [] : [e.meter && {label: `Special meter (${name})`, value: c?.meter ?? '', newValue: P?.meterFull ?? 100},
          e.skills != null && {label: `Skills (${name})`, value: c?.skills ? Math.min(...c.skills) : '', newValue: e.skills},
          e.profile != null && {label: `Criminal profile (${name})`, value: c?.profile ?? '', newValue: e.profile},
          e.vest && {label: `Vest (${name})`, value: c?.vest?.armour ?? '', newValue: P?.vestArmour ?? 150},
          e.wearVest && {label: `Wear the vest (${name})`, value: '', newValue: 'on'}];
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
      cp.activities2 && {label: 'Activities: ' + cp.activities2.lines.join(', ') + (cp.activities2.courses ? ` (${cp.activities2.courses.length} shooting-range courses)` : ''), value: '', newValue: 'completed'},
      cp.hoops && {label: 'Basketball hoops: all', value: '', newValue: 'scored'},
      cp.vehicles && {label: cp.vehicles.count === 'all' ? 'Vehicle compendium: every vehicle' : 'Vehicle compendium: up to 200 base models', value: '', newValue: 'discovered'},
      cp.collectibles && {label: 'Collectibles: ' + cp.collectibles.categories.join(', '), value: '', newValue: 'found'},
      cp.awards && {label: 'Profile awards: all ' + (S.trophies[s.file]?.awards?.of ?? 54), value: S.trophies[s.file]?.awards?.done ?? '', newValue: 'completed'},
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
      .map(([k, n]) => ({label: k === 'lucia' ? 'Items added (Lucia)' : 'Items added (Jason)', value: '', newValue: n}));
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
      const w = ofWho(d.outfits?.[k]), nm = k === 'lucia' ? 'Lucia' : 'Jason', adds = new Set(w.add);
      const replaced = new Set((ofChar(s.file, k)?.outfits || []).filter(o => adds.has(o.id)).map(o => o.slot));
      const cleared = w.clear.filter(sl => !replaced.has(sl)).length;
      return [w.add.length ? {label: `Saved outfits added (${nm})`, value: '', newValue: w.add.length} : null,
              cleared ? {label: `Saved outfit slots cleared (${nm})`, value: '', newValue: cleared} : null].filter(Boolean);
    });
    const list = [...Object.values(d.money), ...Object.values(d.ammo), ...mammoList, ...gunList, ...consList, ...itemList, ...outfitList, ...(gaCount(d.garage) ? gaReview(s.file) : []), ...Object.values(d.stats), ...worldList, ...Object.values(d.raw || {}), ...compList];
    const html = st.localEdit && !isDirty
      ? `<div class="sum"><span id="pending-title">Edits saved on this computer</span><small><span data-no-i18n>${esc(missionName(s))}.</span> Export the file, or prepare to send it to the PS5.</small></div>`
      : !n && s.modified && !isDirty
      ? `<div class="sum"><span id="pending-title">Edits waiting to be sent</span><small><span data-no-i18n>${esc(missionName(s))}.</span> They were saved earlier. Send them to the PS5, or undo them on the Send back step.</small></div>
         <div class="row"><button class="btn primary" data-act="go" data-view="send">${ic('send', 1)}Go to send back</button></div>`
      : isDirty
      ? `<div class="sum"><span id="pending-title">${n === 1 ? '1 change not saved yet' : `${nf.format(n)} changes not saved yet`}</span><small><span data-no-i18n>${esc(missionName(s))}.</span> ${st.localEdit ? 'Saving keeps an edited copy on this computer.' : 'Saving encrypts the save through GarlicSaves and gets it ready to send.'}</small></div>
         <div class="row"><button class="btn quiet" data-act="review" aria-expanded="${S.reviewOpen}">${S.reviewOpen ? 'Hide list' : 'Review'}</button>
           <button class="btn quiet" data-act="discard">Discard</button>${copyButton(st)}${saveAllButton(st, busy)}
           <button class="btn primary" data-act="save" ${busy ? 'disabled' : ''}${busy && st.job.kind === 'patch' ? ' aria-busy="true"' : ''}>${ic(busy && st.job.kind === 'patch' ? 'spinner' : 'save')}${busy && st.job.kind === 'patch' ? 'Saving…' : 'Save edits to this save'}</button></div>`
      : `<div class="sum"><span id="pending-title">Edits saved</span><small><span data-no-i18n>${esc(missionName(s))}.</span> ${n === 1 ? '1 change.' : `${n} changes.`} Edit another save, or send them back to the PS5.</small></div>
         <div class="row"><button class="btn quiet" data-act="review" aria-expanded="${S.reviewOpen}">${S.reviewOpen ? 'Hide list' : 'Review'}</button>${copyButton(st)}${saveAllButton(st, busy)}
           <button class="btn primary" data-act="go" data-view="send">${ic('send', 1)}Go to send back</button></div>`;
    const review = S.reviewOpen ? `<ul class="review">${list.map(c => `<li><span>${esc(c.label || 'Change')}</span><span>${esc(fmtChange(c.value))} to ${esc(fmtChange(c.newValue))}</span></li>`).join('')}</ul>` : '';
    const job = st.job || {};
    const jobLine = job.kind === 'patch' && job.status !== 'idle' && !(job.status === 'done' && !isDirty)
      ? `<div class="job-line">${job.status === 'error' ? `<span class="risk danger">${sign('danger')}${esc(ERR[job.error?.code] || ERR.internal)}</span>${signinFix(job.error?.code, 'patch')}${job.error?.detail ? `<div class="detail">${esc(job.error.detail)}</div>` : ''}${logBlock(job)}` : `<span class="pill"><span class="dot ${job.status === 'done' ? 'ok' : 'wait'}"></span>${esc(STAGE[job.stage] || job.stage)}</span>${job.slotCount > 1 && job.slotIndex ? ` <small>Save ${job.slotIndex} of ${job.slotCount}</small>` : ''}`}</div>` : '';
    const full = html + jobLine + (S.copyOpen ? copyPanel(st, s) : '') + review;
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
  document.addEventListener('click', e => {
    const b = e.target.closest('[data-act]');
    if (!b || b.disabled) return;
    const a = b.dataset.act;
    if (a === 'deleted') { S.deleted = b.checked; const up = $('[data-act="upload"]'); if (up) up.disabled = !((S.deleted || S.overwrite) && !running()); return; }
    if (a === 'pick-exp') { S.compExp[S.slot] = b.checked; return; }
    if (a === 'update-auto') {                  // saved in data/config.json as autoUpdate
      const on = b.checked;
      S.updAuto = on;
      api('/api/update/settings', {auto: on}).then(u => { if (S.state) S.state.update = u; })
        .catch(e => toast(ERR[e.code] || ERR.internal)).finally(() => { S.updAuto = null; renderUpdate(); });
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
    if (a === 'pick') { act('/api/console', {host: b.dataset.host}, st => { S.manualView = null; onState(st); }); return; }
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
    if (a === 'saved-edit') { openLocalSave('/api/local-reopen', {id: b.dataset.id}); return; }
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
    if (a === 'keys-fetch' || a === 'keys-forget') { keysAction(a === 'keys-fetch' ? 'fetch' : 'forget'); return; }
    if (a === 'plat-export') { platExport(b.dataset.where); return; }
    if (a === 'return-cancel') { returnFile = null; returnTarget = null; returnFrom = null; pickSay(null); S.mainKey = ''; renderMain(); renderPending(); return; }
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
    if (a === 'update-check') {
      api('/api/update/check', {}).then(u => { if (S.state) { S.state.update = u; renderUpdate(); } }).catch(e => toast(ERR[e.code] || ERR.internal));
      return;
    }
    if (a === 'update-restart') {               // Save Garage starts again and installs the update; refused while a task runs
      if (running()) return;
      const unsaved = (S.state?.slots || []).some(x => editCount(draftOf(x.file), x.file) && dirty(x));
      if (unsaved && !confirm(T('Restart Save Garage now? Edits you haven’t saved here are lost.'))) return;
      const from = S.state?.version, host = S.state?.console?.host || null;
      api('/api/update/restart', {}).then(() => { S.restartDrafts = {sig: S.sig, drafts: S.drafts, slot: S.slot}; S.restarting = {from, host, down: false, at: Date.now()}; renderUpdate(); renderStatus(); })
        .catch(e => toast(ERR[e.code] || ERR.internal));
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
    if (a === 'pick-all') { pickEverything(S.slot, !!S.compExp[S.slot]); return; }
    if (a === 'pick-none') { clearPicks(S.slot); return; }
    if (a === 'trophy-set') {
      const file = S.slot, t = (S.trophies[file]?.trophies || []).find(x => x.id === b.dataset.id);
      if (t) setTrophy(file, t, !trophyPicked(file, t));
      return;
    }
    if (a === 'trophy-set-all') { setAllTrophies(S.slot); return; }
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
      if (b.checked) me[key] = me[key] || 'read'; else delete me[key];
      if (!Object.keys(me).length) delete d.missedEvents;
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
      if (a === 'wd-who') { W.who = b.dataset.who; W.limit = WD_PAGE; W.q = ''; wdRender(true); return; }
      if (a === 'wd-cat') { W.cat = b.dataset.cat; W.limit = WD_PAGE; W.q = ''; wdRender(true); return; }
      if (a === 'wd-more') { W.limit += WD_PAGE * 3; const m = $('#wd-items'); if (m) m.innerHTML = wdList(s); return; }
      if (a === 'wd-all') { wdAddAll(s.file, W.who, W.cat, W.gun); wdRender(true); return; }
      if (a === 'wd-everything') { wdAddAll(s.file, b.dataset.who, 'all'); wdRender(true); return; }
      if (a === 'wd-clothing') { wdAddClothing(s.file); wdRender(true); return; }
      const drop = p => { for (const [k, x] of Object.entries(d.items || {})) if (p(x)) delete d.items[k]; };
      if (a === 'wd-none') {
        const ids = new Set(wdFiltered(s.file, W.who, W.cat, W.gun).map(e => e.id));
        drop(x => x.owner === W.who && ids.has(x.item) && (W.cat !== 'gear' || x.gun === W.gun));
        if (W.cat === 'weapons') for (const id of ids) wdSet(s.file, W.who, WDX.byId.get(id), '', false);
      }
      if (a === 'wd-clear-all') { drop(x => x.owner === b.dataset.who); if (d.outfits) delete d.outfits[b.dataset.who]; }
      wdRender(true);
      return;
    }
    if (a.startsWith('ga-')) {                  // Garage
      const s = slotOf(S.slot), G = s && S.garage[s.file];
      if (!G || G.failed || G.problem) return;
      const g = gaDraft(s.file), list = () => { const m = $('#ga-models'); if (m) m.innerHTML = gaModelList(s, gaPlan(s.file), gaCanAdd(s.file, gaPlan(s.file))); };
      if (a === 'ga-add') {
        if (S.ga.replaceFor && S.ga.replaceFor.file === s.file) { gaReplacePick(s.file, b.dataset.id); gaRender(); return; }
        if (!gaAdd(s.file, b.dataset.id)) toast('No free spot. Give a garage under Garages and properties first.'); gaRender(); return;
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
        if (g.remove[spot]) delete g.remove[spot];
        else { const car = gaCarAt(s.file, spot); g.remove[spot] = {spot, ident: b.dataset.ident || spot, model: car.v?.model, label: car.label};
          delete g.replace[spot]; delete S.ga.open[`${s.file}:${spot}`];
          if (car.v?.key) { delete g.plates[car.v.key]; delete g.upgrades[car.v.key]; }
          if (S.ga.replaceFor?.spot === spot) S.ga.replaceFor = null; }
        gaTidy(s.file); gaRender();
        ($(`[data-act="ga-rmcar"][data-spot="${CSS.escape(spot)}"]`) || $('[data-ga-q]'))?.focus({preventScroll: true});
        return;
      }
      if (a === 'ga-replace') {                 // choose a model for this car's spot; the keyboard goes to the search
        const spot = b.dataset.spot, on = S.ga.replaceFor?.file === s.file && S.ga.replaceFor.spot === spot;
        if (on) S.ga.replaceFor = null;
        else { const car = gaCarAt(s.file, spot); S.ga.replaceFor = {file: s.file, spot, ident: b.dataset.ident || spot, label: car.label};
          delete g.remove[spot]; delete S.ga.open[`${s.file}:${spot}`];
          if (car.v?.key) { delete g.plates[car.v.key]; delete g.upgrades[car.v.key]; } }
        gaRender();
        if (!on) { $('#ga-replace-bar')?.scrollIntoView({block: 'center', behavior: motionOK() ? 'smooth' : 'auto'}); $('#ga-q')?.focus({preventScroll: true}); }
        return;
      }
      if (a === 'ga-repl-cancel') { S.ga.replaceFor = null; gaRender(); $('[data-ga-q]')?.focus({preventScroll: true}); return; }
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
      if (a === 'ga-here') {                    // the next car goes to this spot (again: the first free spot); the keyboard goes to the search
        const spot = b.dataset.spot, on = S.ga.target?.file === s.file && S.ga.target.spot === spot;
        S.ga.target = on ? null : {file: s.file, spot};
        gaRender();
        if (!on) { $('#ga-target')?.scrollIntoView({block: 'center', behavior: motionOK() ? 'smooth' : 'auto'}); $('#ga-q')?.focus({preventScroll: true}); }
        return;
      }
      if (a === 'ga-target-clear') {            // back to the first free spot; the keyboard goes back to the spot it was
        const spot = S.ga.target?.spot;
        S.ga.target = null; gaRender();
        ((spot && $(`[data-act="ga-here"][data-spot="${CSS.escape(spot)}"]`)) || $('#ga-q'))?.focus({preventScroll: true});
        return;
      }
      if (a === 'ga-goto') {                    // a car's "parked here" link: its spot under Your garages
        const li = document.getElementById(gaSid(b.dataset.spot));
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
    if (a === 'sd-home') { S.sd[S.slot].cur = null; S.sd[S.slot].node = null; S.mainKey = ''; renderMain(); return; }
    if (a === 'sd-open') { sdOpen(S.slot, b.dataset.section, JSON.parse(b.dataset.path), b.dataset.label, false); return; }
    if (a === 'sd-more') { const c = S.sd[S.slot].cur; sdOpen(S.slot, c.section, c.path, null, true); return; }
    if (a === 'world-fill' || a === 'world-undo') {
      const s = slotOf(S.slot), w = S.world[s.file], d = draftOf(s.file).world, what = b.dataset.what, who = b.dataset.who;
      if (what === 'levels' || what === 'everything') {   // one character's strength, cardio and focus, to the highest
        const c = w.levels?.characters?.find(x => x.key === who), all = d.levels || {}, ch = {};
        for (const a of LEVELS) { const x = c?.levels?.[a]; if (x && x.value !== x.max) ch[a] = x.max; }
        if (Object.keys(ch).length) all[who] = ch; else delete all[who];
        if (Object.keys(all).length) d.levels = all; else delete d.levels;
      } else if (what === 'capacities') {         // one character's four bars, each to the maximum the game writes
        const c = w.growth?.characters?.find(x => x.key === who), all = d.growth || {}, ch = {};
        if (a === 'world-fill') for (const q of CAPACITIES) { const x = c?.capacities?.[q]; if (x && (x.value !== x.max || x.consistent === false)) ch[q] = x.max; }
        if (Object.keys(ch).length) all[who] = ch; else delete all[who];
        if (Object.keys(all).length) d.growth = all; else delete d.growth;
      } else if (who) {                           // one character's special meter, skills or vest
        const ch = d[who] || {}, c = w.player.characters.find(x => x.key === who);
        if (a === 'world-undo') delete ch[what];
        else if (what === 'skills') { const to = Number(b.dataset.to); if (to > Math.min(...c.skills)) ch.skills = to; else delete ch.skills; }
        else { ch[what] = what === 'meter' ? 'full' : true; if (what === 'wearVest') delete ch.vest; else if (what === 'vest') delete ch.wearVest; }  // wear includes the armour the plain vest edit adds, so the two are one choice
        if (Object.keys(ch).length) d[who] = ch; else delete d[who];
      } else if (what === 'fog') { if (a === 'world-fill') d.fog = 'known'; else delete d.fog; }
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
    if (a === 'reload') { const f = S.slot; delete S.detail[f]; delete S.stats[f]; delete S.comp[f]; delete S.world[f]; delete S.sd[f]; delete S.preview[f]; delete S.items[f]; delete S.garage[f];
      if (S.catalog?.failed) S.catalog = null; S.mainKey = ''; renderMain(); return; }
    if (a === 'more') { S.find.limit += 300; $('#allrows').innerHTML = allRows(slotOf(S.slot)); return; }
    if (a === 'review') { S.reviewOpen = !S.reviewOpen; renderPending(); return; }
    if (a === 'discard') {
      const s = slotOf(S.slot);
      delete S.drafts[s.file]; delete S.stuntSel[s.file]; delete S.stuntKeys[s.file]; seedDraft(s); S.mainKey = ''; renderMain(); renderPending(); return;
    }
    if (a === 'copy-open' || a === 'copy-cancel') { S.copyOpen = a === 'copy-open' && !S.copyOpen; renderPending(); return; }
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
      if (items.length) act('/api/patch-many', {items});
      return;
    }
    if (a === 'save') {
      const s = slotOf(S.slot);
      const d = draftList(draftOf(s.file));
      const none = !d.money.length && !d.ammo.length && !d.stats.length && !Object.keys(d.world).length && !d.raw.length && !compCount(d.completion, s.file) && !gunCount(d.guns) && !d.items?.add?.length && !d.garage && !d.consumables && !d.missingAmmo && !d.outfits;
      if (none && !s.modified) return;
      if (none) {
        // this save's original only: the other saves keep their edits, saved or not
        if (confirm(T('You removed every edit for this save. Put its original back instead?'))) act('/api/restore', {selectionId: S.state.selectionId, slot: s.file}, () => dropDrafts([s.file]));
        return;
      }
      if (mustSignIn(S.state)) { goSignIn('edit'); return; }   // the drafts stay here while signing in
      const stuntKeys = S.stuntKeys[s.file] || new Set();
      const risky = d.stats.some(c => !stuntKeys.has(`${c.group}:${c.row}`) && !(S.detail[s.file]?.featured || []).some(f => f.entries.some(e => e.group === c.group && e.row === c.row)));
      if (risky && !confirm(T('Some of these edits come from All stats, where most values have unknown meanings and can break the save. Keep the originals backed up and check the save loads. Continue?'))) return;
      act('/api/patch', {slot: s.file, selectionId: S.state.selectionId, ...d});
    }
  });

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
    // the section buttons are tabs: the arrow keys, Home and End move between them, Enter or Space opens one
    const t = e.target.closest?.('.round[role="tab"]');
    if (!t || !['ArrowRight', 'ArrowLeft', 'Home', 'End'].includes(e.key)) return;
    const tabs = $$('.round[role="tab"]'), i = tabs.indexOf(t), back = (e.key === 'ArrowLeft') !== (document.documentElement.dir === 'rtl');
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
      if (file) openAnyFile(file, file.name);
      return;
    }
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
    if (el.dataset.raw && el.type !== 'checkbox') onRaw(el);
    if (el.dataset.wdQ !== undefined) {
      S.wd.q = el.value; S.wd.limit = WD_PAGE;
      clearTimeout(S.wdT);
      S.wdT = setTimeout(() => { const m = $('#wd-items'), s = slotOf(S.slot); if (m && s) { m.innerHTML = wdList(s); wdButtons(s); } }, 160);
    }
    if (el.dataset.gaPlate !== undefined || el.dataset.gaPickPlate !== undefined) gaPlateInput(el, true, e.isComposing, e.inputType);
    if (el.dataset.gaQ !== undefined) {
      S.ga.q = el.value; S.ga.limit = GA_PAGE;
      clearTimeout(S.gaT);
      S.gaT = setTimeout(() => { const m = $('#ga-models'), s = slotOf(S.slot); if (m && s && S.garage[s.file]) { const plan = gaPlan(s.file); m.innerHTML = gaModelList(s, plan, gaCanAdd(s.file, plan)); } }, 160);
    }
    if (el.dataset.find === 'q') {
      S.find.q = el.value; S.find.limit = 150;
      clearTimeout(S.findT);
      S.findT = setTimeout(() => { const box = $('#allrows'); if (box) box.innerHTML = allRows(slotOf(S.slot)); }, 160);
    }
  });

  document.addEventListener('change', e => {
    const el = e.target;
    if (el.dataset.gun && el.type === 'checkbox') onGun(el);
    if (el.dataset.arm && el.type === 'checkbox') onArmory(el);
    if (el.dataset.wdItem !== undefined && el.type === 'checkbox') onWardrobe(el);
    if (el.dataset.of !== undefined && el.type === 'checkbox') onOutfitBox(el);
    if (el.dataset.ofSlot !== undefined) onOutfitSlot(el);
    if (el.dataset.wdGame !== undefined) { S.wd.game = el.checked; S.wd.limit = WD_PAGE; const m = $('#wd-main'), s = slotOf(S.slot); if (m && s) m.innerHTML = wdMain(s); $('[data-wd-game]')?.focus(); }
    if (el.dataset.wdGunpick !== undefined) { S.wd.gun = el.value; S.wd.limit = WD_PAGE; S.wd.q = ''; const m = $('#wd-main'), s = slotOf(S.slot); if (m && s) m.innerHTML = wdMain(s); $('[data-wd-gunpick]')?.focus(); }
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
    if (el.dataset.gaSpot !== undefined || el.dataset.gaRecord !== undefined || el.dataset.gaGive !== undefined || el.dataset.gaExp !== undefined
        || el.dataset.gaSeen !== undefined || el.dataset.gaUp !== undefined) onGarage(el);
    if (el.dataset.stacks && el.type === 'checkbox') onStacks(el);
    if (el.dataset.edit && el.type === 'checkbox') onEdit(el);
    if (el.dataset.raw && el.type === 'checkbox') onRaw(el);
    if (el.dataset.find === 'varies' || el.dataset.find === 'named' || el.dataset.find === 'game') {
      S.find[el.dataset.find] = el.checked; S.find.limit = 150;
      const box = $('#allrows'); if (box) box.innerHTML = allRows(slotOf(S.slot));
    }
  });

  // a plate's halves (Garage): leaving the plate puts the last good one back; a whole plate pasted fills both halves; an
  // input method's text, once it is in, is made capitals like typed text
  document.addEventListener('focusout', e => { if (e.target.dataset?.half) gaPlateLeave(e.target, e.relatedTarget); });
  document.addEventListener('paste', e => { if (e.target.dataset?.half) gaPlatePaste(e); });
  document.addEventListener('compositionend', e => { if (e.target.dataset?.half) gaPlateInput(e.target, true, false); });

  document.addEventListener('submit', e => {
    const f = e.target;
    if (f.dataset.form !== 'ip') return;
    e.preventDefault();
    const host = $('#ip').value.trim();
    if (!/^\d{1,3}(\.\d{1,3}){3}$/.test(host)) { S.localError = {code: 'console_not_found', detail: ''}; renderJob(); return; }
    act('/api/console', {host}, st => { S.manualView = null; onState(st); });
  });

  window.addEventListener('beforeunload', e => {
    const s = S.state?.slots?.find(x => editCount(draftOf(x.file), x.file) && dirty(x));
    if (s) { e.preventDefault(); e.returnValue = ''; }
  });

  // ------------------------------------------------------------ start
  const openHash = () => { if (location.hash === '#usage') { S.manualView = 'usage'; S.mainKey = ''; renderMain(); renderStatus?.(); } };
  window.addEventListener('hashchange', openHash);
  api('/api/network', {}).catch(() => {});
  poll();
  openHash();
})();
