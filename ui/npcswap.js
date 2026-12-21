/* Vice Custom - Copyright (C) 2026 NexusRisen - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
 * NPC Swap UI module (Wardrobe & Gear -> NPC Swap):
 *   Working PS5 & Xbox NPC Swap via engine/charlooks.py:
 *     Writes NPC face, hair, matched body skin, worn outfit (9d26590d), ActiveOutfitSlot pointers, render cache,
 *     and Body Sliders (35 controls) into PlayerAppearance for Lucia (female fr1 looks) AND Jason (male mr1 looks)
 *     independently in the same save, while keeping PlayerPed vanilla.
 *     Auto-matches portrait thumbnails & 3D GLB previews from the GTA VI ped catalog (86% coverage).
 *   Also auto-shows a 1-click PlayerPed recovery banner if an older save contains a broken non-vanilla PlayerPed hash.
 */
(() => {
  'use strict';

  const SIX_BASE = 'https://six.mics.dev/explorer/assets/';
  const HEX_RE = /^(?:0x)?([0-9a-fA-F]{8})$/;
  const NAME_RE = /^[A-Za-z][A-Za-z0-9_]{1,79}$/;
  const BLOCKED = new Set(['cs_null', 'cs_kat_baby', 'cs_kats_kid', 'cs_baby', 'cs_kid', 'cs_child']);
  const PAGE_STEP = 60;
  const PART_LABELS = {face: 'Face', hair: 'Hair', body: 'Body', outfit: 'Outfit'};
  const SEARCH_ALIASES = {
    stripper: ['strip club', 'stripclub'],
    strippers: ['strip club', 'stripclub'],
    dancer: ['dancer', 'strip club'],
    dancers: ['dancer', 'strip club'],
    mud: ['mud park', 'mudpark', 'trailer girl', 'redneck', 'swamp', 'trailer park'],
    mudpark: ['mud park', 'mudpark', 'trailer girl', 'redneck', 'swamp'],
    'mud park': ['mud park', 'mudpark', 'trailer girl', 'redneck', 'swamp'],
    'mud girl': ['mud_park_trailer', 'trailer girl', 'mud park', 'mudpark', 'party redneck', 'bikini'],
    'mud girls': ['mud_park_trailer', 'trailer girl', 'mud park', 'mudpark', 'party redneck', 'bikini'],
    'mud club': ['mud_park_trailer', 'trailer girl', 'mud park', 'mudpark', 'party redneck', 'swamp'],
    trailer: ['mud_park_trailer', 'trailer girl', 'mud park'],
    'trailer girl': ['mud_park_trailer', 'trailer girl', 'mud park'],
    '1993942f': ['mud_park_trailer_pale', 'belinda_harrington', 's_f_x_aa_countryclubstaffbar_00'],
    '0x1993942f': ['mud_park_trailer_pale', 'belinda_harrington', 's_f_x_aa_countryclubstaffbar_00'],
    '469caf38': ['mud_park_trailer', 'belinda_harrington'],
    '0x469caf38': ['mud_park_trailer', 'belinda_harrington'],
    cau_089: ['mud_park_trailer', 'mud_park_trailer_pale', 'belinda_harrington', 's_f_x_aa_countryclubstaffbar_00'],
    thrillbilly: ['mud_park_trailer', 'trailer girl', 'mud park', 'mudpark', 'party redneck', 'swamp'],
    hulk: ['kyle_monster', 'farm monster'],
    niko: ['niko', 'hitman'],
    kodak: ['kodak', 'tal_kb'],
    sexy: ['sexyy', 'tal_sr'],
    sexyy: ['sexyy', 'tal_sr'],
    cop: ['police', 'sheriff', 'deputy', 'polcc', 'swat'],
    cops: ['police', 'sheriff', 'deputy', 'polcc', 'swat'],
  };
  const ETH_BUCKETS = [
    ['', 'All Faces'],
    ['cau', 'Light'],
    ['lat', 'Tan · Latina/o'],
    ['afr', 'Black'],
    ['asi', 'East Asian'],
    ['mea', 'Olive · S. Asian'],
  ];
  const ETH_NAMES = {
    cau: 'Light',
    lat: 'Tan / Latina·o',
    afr: 'Black',
    asi: 'East Asian',
    mea: 'Olive / S. Asian',
  };
  const ethBucket = e => {
    if (!e) return '';
    if (e === 'nat') return 'lat';
    if (e === 'sas') return 'mea';
    return e;
  };
  const skinToEthBucket = (sk, who) => {
    if (!sk || sk === 'auto') return '';
    if (sk === 'own') return who === 'lucia' ? 'lat' : 'cau';
    if (sk === 'tan') return 'mea';
    if (sk === 'pale' || sk === 'cau') return 'cau';
    if (sk === 'dark' || sk === 'afr') return 'afr';
    return ethBucket(sk);
  };

  function queryTerms(q) {
    const clean = String(q || '').trim().toLowerCase();
    if (!clean) return [];
    const terms = [clean];
    for (const [alias, extra] of Object.entries(SEARCH_ALIASES)) {
      if (clean === alias || clean.includes(alias)) {
        for (const t of extra) if (!terms.includes(t)) terms.push(t);
      }
    }
    return terms;
  }

  function matchesTerms(terms, ...fields) {
    if (!terms.length) return true;
    const hay = fields.filter(Boolean).join(' ').toLowerCase();
    return terms.some(t => {
      if (hay.includes(t)) return true;
      const bare = t.replace(/^0x/i, '');
      if (bare !== t && /^[0-9a-f]{4,8}$/i.test(bare) && hay.includes(bare.toLowerCase())) return true;
      if (NAME_RE.test(t) && t.includes('_')) {
        const hx = hex8(joaat(t));
        if (hay.includes(hx)) return true;
      }
      return false;
    });
  }

  const state = {
    // Working Character Looks (charlooks.py)
    lookWho: 'lucia',
    lookFilter: 'all',          // 'proven' | 'cast' | 'clothes' | 'all'
    lookEth: '',                // '' | 'cau' | 'lat' | 'afr' | 'asi' | 'mea'
    lookQ: '',
    lookLimit: PAGE_STEP,
    genPresets: null,           // GET /api/charlooks/presets -> {lucia: [...], jason: [...]}
    genLoading: false,
    genFailed: '',
    slidersOpen: false,
    sliderGroup: 'all',         // 'all' | 'proportions' | 'muscle' | 'weight' | 'other'
    advOpen: false,

    // Advanced Player Model Swap (npcswap.py — 2,548 peds & animals)
    catalog: null,
    byHash: new Map(),
    byName: new Map(),
    loading: false,
    failed: '',
    cat: 'all',
    sex: '',                    // '' = follow character, else 'f', 'm', 'any'
    q: '',
    limit: PAGE_STEP,
    syncSpawn: false,
    keepCharacter: '',
    custom: '',
  };

  function joaat(str) {
    const bytes = new TextEncoder().encode(String(str || '').toLowerCase());
    let h = 0;
    for (let i = 0; i < bytes.length; i++) {
      h = (h + bytes[i]) >>> 0;
      h = (h + ((h << 10) >>> 0)) >>> 0;
      h = (h ^ (h >>> 6)) >>> 0;
    }
    h = (h + ((h << 3) >>> 0)) >>> 0;
    h = (h ^ (h >>> 11)) >>> 0;
    h = (h + ((h << 15) >>> 0)) >>> 0;
    return h >>> 0;
  }

  function signed32(u) {
    u = u >>> 0;
    return u >= 0x80000000 ? u - 0x100000000 : u;
  }

  function hex8(u) {
    return (u >>> 0).toString(16).padStart(8, '0');
  }

  function esc(s) {
    return String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  }

  function thumbUrl(rel) {
    return rel ? SIX_BASE + rel : '';
  }

  function resolveLocal(raw) {
    const s = String(raw || '').trim();
    if (!s) return null;
    const low = s.toLowerCase();
    if (low === 'lucia') return state.byName.get('player_lucia') || {id: 'd058819f', hash: 0xd058819f, signed: signed32(0xd058819f), name: 'player_lucia', label: 'Lucia (Player Default)', category: 'protagonist', known: true};
    if (low === 'jason') return state.byName.get('player_jason') || {id: '072b3ff4', hash: 0x072b3ff4, signed: signed32(0x072b3ff4), name: 'player_jason', label: 'Jason (Player Default)', category: 'protagonist', known: true};
    if (BLOCKED.has(low) || /_(?:baby|kid|child|mk1|fk1)(?:_|$)/.test(low)) return {error: 'not_offered'};
    if (state.byName.has(low)) return state.byName.get(low);
    const mh = HEX_RE.exec(s);
    if (mh) {
      const hx = mh[1].toLowerCase();
      const u = parseInt(hx, 16) >>> 0;
      if (!u) return {error: 'bad_model'};
      if (state.byHash.has(hx)) return state.byHash.get(hx);
      return {id: hx, hash: u, signed: signed32(u), name: '', label: 'Custom ped 0x' + hx.toUpperCase(), category: 'custom', body: '', glb: '', thumb: '', size: 0, known: false};
    }
    if (NAME_RE.test(s)) {
      const u = joaat(low);
      const hx = hex8(u);
      if (state.byHash.has(hx)) return state.byHash.get(hx);
      return {id: hx, hash: u, signed: signed32(u), name: low, label: low, category: 'custom', body: '', glb: '', thumb: '', size: 0, known: false};
    }
    return {error: 'bad_model'};
  }

  async function loadCatalog(api, onDone) {
    if (state.catalog || state.loading) return state.catalog;
    state.loading = true;
    state.failed = '';
    try {
      const data = await api('/api/npcswap/catalog');
      state.catalog = data;
      state.byHash.clear();
      state.byName.clear();
      for (const p of (data?.peds || [])) {
        state.byHash.set(p.id, p);
        if (p.name) state.byName.set(p.name.toLowerCase(), p);
      }
    } catch (e) {
      state.failed = e?.code || 'request_failed';
    } finally {
      state.loading = false;
    }
    onDone?.();
    return state.catalog;
  }

  async function loadLookPresets(api, onDone) {
    if (state.genPresets || state.genLoading) return state.genPresets;
    state.genLoading = true;
    state.genFailed = '';
    try {
      const data = await api('/api/charlooks/presets');
      if (data && typeof data === 'object') state.genPresets = data;
    } catch (e) {
      state.genFailed = e?.code || 'request_failed';
    } finally {
      state.genLoading = false;
    }
    onDone?.();
    return state.genPresets;
  }

  function allLooksFor(charLooks, who) {
    const base = (charLooks?.presets?.[who] || []).filter(p => p.id !== 'own');
    const gen = (state.genPresets?.[who] || []).filter(p => p.id !== 'own');
    const seen = new Set();
    const merged = [];
    for (const p of base) {
      if (!seen.has(p.id)) { seen.add(p.id); merged.push(p); }
    }
    for (const p of gen) {
      if (!seen.has(p.id)) { seen.add(p.id); merged.push(p); }
    }
    // Sort: Proven on PS5/Xbox first, then Player Confirmed, then Story Cast (non-gen), then generated
    merged.sort((a, b) => {
      const ap = a.tested ? 0 : a.playerConfirmed ? 1 : !a.gen ? 2 : a.kind === 'cast' ? 3 : 4;
      const bp = b.tested ? 0 : b.playerConfirmed ? 1 : !b.gen ? 2 : b.kind === 'cast' ? 3 : 4;
      if (ap !== bp) return ap - bp;
      return String(a.name || a.id).localeCompare(String(b.name || b.id));
    });
    return merged;
  }

  function findLookPreset(charLooks, who, pid) {
    if (!pid) return null;
    if (pid === 'own') return {id: 'own', name: who === 'jason' ? 'Jason (Own Look)' : 'Lucia (Own Look)', model: who === 'jason' ? 'player_jason' : 'player_lucia', parts: ['face', 'hair', 'body']};
    return allLooksFor(charLooks, who).find(p => p.id === pid) || null;
  }

  function matchPedArt(modelName) {
    if (!modelName) return null;
    const low = String(modelName).trim().toLowerCase();
    const byN = state.byName.get(low);
    if (byN) return byN;
    const mh = HEX_RE.exec(low);
    if (mh) {
      const byH = state.byHash.get(mh[1].toLowerCase());
      if (byH) return byH;
    }
    if (!low.startsWith('0x')) {
      const byJ = state.byHash.get(hex8(joaat(low)));
      if (byJ) return byJ;
    }
    if (low.startsWith('cs_')) {
      const parts = low.split('_');
      if (parts.length >= 3) {
        const byP = state.byName.get(parts.slice(0, 2).join('_'));
        if (byP) return byP;
      }
    }
    return null;
  }

  function catLabel(cat) {
    return {protagonist: 'Protagonist', story: 'Story Cast', creature: 'Creature', street: 'Street / Mission', animal: 'Wildlife', custom: 'Custom'}[cat] || cat || '';
  }

  function bodyLabel(b) {
    if (!b) return '';
    return {
      fr1: 'Female (fr1)', mr1: 'Male (mr1)',
      fb1: 'Female Heavy (fb1)', mb1: 'Male Heavy (mb1)',
      fo1: 'Female Older (fo1)', mo1: 'Male Older (mo1)',
      creature: 'Special',
    }[b] || b;
  }

  function nonAppearReason(p) {
    const b = (p?.body || '').toLowerCase();
    if (b === 'mb1' || b === 'fb1' || b === 'mo1' || b === 'fo1') {
      return `Uses the ${b} body skeleton (incompatible with Lucia fr1 / Jason mr1). Retail PS5/Xbox saves cannot load non-protagonist PlayerPed swaps — requires a live mod menu.`;
    }
    if (p?.category === 'animal' || p?.category === 'creature') {
      return 'Non-human rig. Retail PS5/Xbox saves cannot load non-protagonist PlayerPed swaps — requires a live mod menu.';
    }
    return 'No Lucia/Jason PlayerAppearance kits exist in GTA VI data. Retail PS5/Xbox saves cannot load non-protagonist PlayerPed swaps — requires a live mod menu.';
  }

  function describeEdit(edit) {
    if (!edit || typeof edit !== 'object') return null;
    if (edit.restore) {
      const name = edit.restore === 'jason' ? 'Jason (player_jason)' : 'Lucia (player_lucia)';
      return {label: `Restore ${name}`, target: resolveLocal(edit.restore), syncSpawn: true, restore: edit.restore};
    }
    const target = resolveLocal(edit.model);
    if (!target || target.error) return null;
    const sync = edit.syncSpawn !== false;
    return {
      label: `${target.label} (0x${target.id.toUpperCase()})`,
      target,
      syncSpawn: sync,
      keepCharacter: edit.keepCharacter || '',
    };
  }

  function avatarHtml(ped, fallbackText) {
    const url = thumbUrl(ped?.thumb);
    const initials = esc((fallbackText || ped?.label || ped?.name || '?').replace(/[^A-Za-z0-9]/g, '').slice(0, 2).toUpperCase() || '?');
    if (url) {
      return `<div class="vc-npc-av"><img class="vc-npc-img" src="${esc(url)}" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer"><span class="vc-npc-av-fb" hidden>${initials}</span></div>`;
    }
    return `<div class="vc-npc-av"><span class="vc-npc-av-fb">${initials}</span></div>`;
  }

  document.addEventListener('error', e => {
    const img = e.target;
    if (img && img.tagName === 'IMG' && img.classList?.contains('vc-npc-img')) {
      img.hidden = true;
      if (img.nextElementSibling) img.nextElementSibling.hidden = false;
    }
  }, true);

  function customHintHtml(raw) {
    const s = String(raw || '').trim();
    const res = s ? resolveLocal(s) : null;
    if (!s) return '<span class="vc-npc-custom-hint">Type any GTA VI ped archetype name (auto-hashed via joaat) or an 8-digit hex hash like <code>0xD7C0CDFF</code>.</span>';
    if (res?.error) {
      return `<span class="vc-npc-custom-hint is-err">${res.error === 'not_offered' ? 'That ped model is blocked (null/child model).' : 'Enter a valid ped name (letters, digits, underscores) or 8-hex hash.'}</span>`;
    }
    return `<span class="vc-npc-custom-hint is-ok" data-no-i18n>Resolved: <strong>${esc(res.label)}</strong> · <code>0x${esc(res.id.toUpperCase())}</code> (u32 <code>${esc(res.hash)}</code>, i32 <code>${esc(res.signed)}</code>)${res.known ? ' · Verified in GTA VI hash DB' : ' · Custom joaat hash'}</span>`;
  }

  function updateCustomInput(inputEl) {
    state.custom = inputEl.value;
    const box = inputEl.closest('.vc-npc-custom');
    if (!box) return;
    const res = state.custom.trim() ? resolveLocal(state.custom) : null;
    const btn = box.querySelector('[data-act="npc-apply-custom"]');
    if (btn) btn.disabled = !res || !!res.error;
    const hint = box.querySelector('.vc-npc-custom-hint');
    if (hint) hint.outerHTML = customHintHtml(state.custom);
  }

  const sexOf = p => /^f/.test(p.body || '') ? 'f' : /^m/.test(p.body || '') ? 'm' : '';
  const targetOf = ns => state.keepCharacter || ns?.protagonist || 'lucia';
  const activeSex = ns => state.sex || (targetOf(ns) === 'jason' ? 'm' : 'f');
  const NO_SEX = new Set(['animal', 'creature']);
  let curNs = null;

  function sexOk(p) {
    const want = activeSex(curNs);
    if (want === 'any' || NO_SEX.has(p.category)) return true;
    const x = sexOf(p);
    return !x || x === want;
  }

  function filteredPeds() {
    const all = state.catalog?.peds || [];
    const q = state.q.trim().toLowerCase();
    const cat = state.cat;
    return all.filter(p => {
      if (!sexOk(p)) return false;
      if (!q) {
        if (cat === 'featured') return !!p.featured;
        if (cat !== 'all' && p.category !== cat) return false;
        return true;
      }
      if (cat !== 'all' && cat !== 'featured' && p.category !== cat) return false;
      return (p.label || '').toLowerCase().includes(q)
        || (p.name || '').toLowerCase().includes(q)
        || (p.id || '').includes(q.replace(/^0x/, ''))
        || (p.body || '').toLowerCase().includes(q);
    });
  }

  function nowLabel(charLooks, nowId, who) {
    if (!nowId || nowId === 'own') return who === 'jason' ? 'Jason (Own Look)' : 'Lucia (Own Look)';
    if (nowId === 'mixed') return 'Custom / Mixed Look';
    const p = findLookPreset(charLooks, who, nowId);
    return p?.name || nowId;
  }

  const SLIDER_HELP = {
    'Belly: roundness': 'Rounds the belly, from a light change (0.2) to the strongest (1.0).',
    'Breasts: plastic': 'Makes the breasts larger, rounder and higher, from the base look (0) to the strongest (1.0).',
    'Breasts: spacing': 'Sets how far apart the breasts sit, from −1.0 at one end to +1.0 at the other.',
    'Butt: shape': 'Changes the shape of the butt, from a light change (0.1) to the strongest (1.0).',
    'Chest: height': 'Sets the chest lower (−1.0) or higher (+1.0) on the body.',
    'Chest: lift': 'Makes the chest sag more (−1.0) or sit more lifted (+1.0).',
    'Chest: volume': 'Makes the chest smaller (−1.0) or bigger (+1.0).',
    'Hip: height': 'Sets the hips lower (−1.0) or higher (+1.0) on the body.',
    'Muscle: back': '0 is the base look, 1.0 the most muscle on the back.',
    'Muscle: belly': '0 is the base look, 1.0 the most muscle on the stomach (abs).',
    'Muscle: biceps': '0 is the base look, 1.0 the most muscle on the front of the upper arms (biceps).',
    'Muscle: butt': '0 is the base look, 1.0 the most muscle on the butt.',
    'Muscle: calf': '0 is the base look, 1.0 the most muscle on the calves.',
    'Muscle: chest': '0 is the base look, 1.0 the most muscle on the chest.',
    'Muscle: forearm': '0 is the base look, 1.0 the most muscle on the forearms.',
    'Muscle: hip': '0 is the base look, 1.0 the most muscle around the hips.',
    'Muscle: neck': '0 is the base look, 1.0 the most muscle on the neck.',
    'Muscle: obliques': '0 is the base look, 1.0 the most muscle on the sides of the waist (obliques).',
    'Muscle: shoulder': '0 is the base look, 1.0 the most muscle on the shoulders.',
    'Muscle: thigh': '0 is the base look, 1.0 the most muscle on the thighs.',
    'Muscle: triceps': '0 is the base look, 1.0 the most muscle on the back of the upper arms (triceps).',
    'Muscle: upper arm': '0 is the base look, 1.0 the most muscle on the upper arms.',
    'Thigh: upper width': 'Widens the tops of the thighs, from the base look (0) to the widest (1.0).',
    'Weight: back': 'Makes the back thinner (−1.0) or fuller (+1.0).',
    'Weight: belly': 'Makes the stomach slimmer (−1.0) or rounder (+1.0).',
    'Weight: butt': 'Makes the butt smaller (−1.0) or fuller (+1.0).',
    'Weight: calf': 'Makes the calves thinner (−1.0) or thicker (+1.0).',
    'Weight: chest': 'Makes the chest thinner (−1.0) or fuller (+1.0).',
    'Weight: forearm': 'Makes the forearms thinner (−1.0) or thicker (+1.0).',
    'Weight: hip': 'Makes the hips narrower (−1.0) or fuller (+1.0).',
    'Weight: neck': 'Makes the neck thinner (−1.0) or thicker (+1.0).',
    'Weight: obliques': 'Makes the sides of the waist slimmer (−1.0) or fuller (+1.0).',
    'Weight: shoulder': 'Makes the shoulders thinner (−1.0) or fuller (+1.0).',
    'Weight: thigh': 'Makes the thighs thinner (−1.0) or thicker (+1.0).',
    'Weight: upper arm': 'Makes the upper arms thinner (−1.0) or thicker (+1.0).',
  };

  function sliderGroupOf(name) {
    const n = String(name || '');
    if (n.startsWith('Muscle:')) return 'muscle';
    if (n.startsWith('Weight:')) return 'weight';
    if (n.startsWith('Other:')) return 'other';
    return 'proportions';
  }

  function formatSliderAmt(a) {
    const n = Number(a);
    if (!Number.isFinite(n)) return String(a);
    return (n > 0 ? '+' : '') + n.toFixed(1);
  }

  function bodyRegion(name) {
    const [group, part] = String(name || '').split(': ');
    if (group === 'Other') return group;
    if (group === 'Chest' || part === 'chest') return 'Chest';
    if (group === 'Butt' || group === 'Hip' || part === 'butt' || part === 'hip') return 'Hips';
    if (group === 'Thigh' || part === 'thigh' || part === 'calf') return 'Legs';
    if (part === 'belly' || part === 'obliques') return 'Belly';
    if (part === 'neck') return 'Neck';
    if (part === 'back') return 'Back';
    return 'Arms';
  }

  function renderSlidersSection({charLooks, charLooksDraft, who, whoName}) {
    const sliders = Array.isArray(charLooks?.sliders) ? charLooks.sliders : [];
    if (!sliders.length) return '';
    const savedShape = charLooks.characters?.[who]?.shape || {};
    const draftShape = charLooksDraft?.[who]?.shape || {};
    const savedCount = Object.keys(savedShape).length;
    const stagedKeys = Object.keys(draftShape);
    const stagedCount = stagedKeys.length;
    const effective = {};
    for (const [k, v] of Object.entries(savedShape)) effective[k] = v;
    for (const [k, v] of Object.entries(draftShape)) {
      if (v) effective[k] = v; else delete effective[k];
    }
    const activeCount = Object.keys(effective).length;
    const open = !!(state.slidersOpen || stagedCount);
    const badge = stagedCount
      ? `<span class="vc-npc-pill is-pending">${stagedCount} staged</span>`
      : activeCount
        ? `<span class="vc-npc-pill is-ok">${activeCount} active in save</span>`
        : '<span class="vc-npc-tag is-proven">Tested on PS5</span>';
    let lastGroup = '';
    const rows = sliders.map(sl => {
      const [g, part] = String(sl.name || '').split(': ');
      const head = g !== lastGroup ? `<h3 class="cl-sl-g">${esc(g)}</h3>` : '';
      lastGroup = g;
      const opts = Array.isArray(sl.opts) ? sl.opts : [];
      const curKit = effective[sl.id] || '';
      const idx = curKit ? opts.findIndex(([, k]) => k === curKit) + 1 : 0;
      const isStaged = Object.prototype.hasOwnProperty.call(draftShape, sl.id);
      const valLabel = idx > 0 ? formatSliderAmt(opts[idx - 1][0]) : (isStaged && draftShape[sl.id] === '' ? 'Cleared' : 'Base');
      const note = isStaged ? '' : (idx > 0 ? 'in save' : '');
      const help = SLIDER_HELP[sl.name] || 'A body control the game doesn’t name; try small steps and check in game.';
      return `${head}<div class="cl-sl vc-sl-row${idx > 0 ? ' is-set' : ''}${isStaged ? ' is-on is-staged' : ''}" data-part="${bodyRegion(sl.name)}">
        <label class="vc-sl-name" for="vc-sl-${esc(who)}-${esc(sl.id)}" title="${esc(help)}">${esc(part || sl.name)}</label>
        <span class="cl-sl-n">${esc(note)}</span>
        <output class="cl-sl-v vc-sl-val" data-sl-val="${esc(sl.id)}">${esc(valLabel)}</output>
        <input type="range" class="vc-sl-range" id="vc-sl-${esc(who)}-${esc(sl.id)}" min="0" max="${opts.length}" step="1" value="${idx}" data-npc-slider="${esc(sl.id)}" data-who="${who}" title="${esc(help)}">
      </div>`;
    }).join('');
    return `<details class="vc-cl-sliders" data-npc-sliders${open ? ' open' : ''}>
      <summary>
        <span class="vc-sl-sum-main"><strong>Body Sliders for ${whoName}</strong> <span class="vc-sl-sum-sub">— ${sliders.length} body shape controls + live 3D preview</span></span>
        ${badge}
      </summary>
      <div class="vc-sl-body">
        <div class="vc-sl-top">
          <p class="vc-sl-lead">Adjust ${whoName}’s proportions directly or stack on top of any NPC Swap look. <strong>Base</strong> leaves that control unchanged; minus makes it smaller/thinner/lower, plus bigger/fuller/higher (Muscle runs 0 to +1.0).</p>
          <div class="vc-sl-acts">
            ${stagedCount ? `<button type="button" class="btn small quiet" data-act="npc-sliders-reset" data-who="${who}">Reset staged (${stagedCount})</button>` : ''}
            ${savedCount ? `<button type="button" class="btn small quiet" data-act="npc-sliders-clear-save" data-who="${who}">Clear ${savedCount} saved</button>` : ''}
          </div>
        </div>
        <div class="bs-layout">
          <aside class="bs-preview" data-body-preview="${who}">
            <div class="bs-choices">
              <label>3D model<select data-bs-model data-no-i18n></select></label>
              <label>Outfit<select data-bs-fit data-no-i18n></select></label>
            </div>
            <div class="bs-toolbar">
              <select data-m3q aria-label="3D quality">
                <option value="simple">Simple</option>
                <option value="web">Normal</option>
                <option value="hd">HD+</option>
              </select>
              <span class="bs-status">Loading…</span>
              <button type="button" data-before aria-pressed="false">Before</button>
              <button type="button" data-dots aria-pressed="true">Dots</button>
            </div>
            <div class="bs-canvas"></div>
            <div class="bs-angles">
              ${[['front','Front'],['left','Side'],['back','Back'],['face','Face'],['torso','Upper body'],['legs','Legs'],['reset','Full body']].map(([key, label]) =>
                `<button type="button" data-angle="${key}">${esc(label)}</button>`).join('')}
            </div>
            <p>Estimated shape only. Model and outfit selections here affect only the preview. Unnamed controls are omitted.</p>
          </aside>
          <div class="bs-controls">
            <div class="bs-id">
              <img src="art/${who}-avatar-256.webp" width="52" height="52" alt="">
              <div><small>Body sliders</small><strong>${whoName}</strong></div>
              ${stagedCount ? '<span>◆ Changed</span>' : ''}
            </div>
            <div class="bs-regions">
              ${['All','Chest','Belly','Hips','Legs','Arms','Back','Neck','Other'].map(part =>
                `<button type="button" data-region="${part}" aria-pressed="${part === 'All'}">${esc(part)}</button>`).join('')}
            </div>
            <div class="cl-sl-list">${rows}</div>
          </div>
        </div>
      </div>
    </details>`;
  }

  function renderLooksSection({charLooks, charLooksDraft, npcDressDraft, charStateDraft, world, draftEdit, can3d, ic}) {
    if (!charLooks) {
      return `<div class="vc-cl-wrap"><p class="note">Loading Lucia &amp; Jason appearance data…</p></div>`;
    }
    if (charLooks.problem) {
      return `<div class="vc-cl-wrap"><div class="callout warn"><p>Could not read PlayerAppearance looks from this save (${esc(charLooks.problem)}).</p></div></div>`;
    }

    const who = state.lookWho === 'jason' ? 'jason' : 'lucia';
    const otherWho = who === 'jason' ? 'lucia' : 'jason';
    const whoName = who === 'jason' ? 'Jason' : 'Lucia';
    const otherName = who === 'jason' ? 'Lucia' : 'Jason';
    const chars = charLooks.characters || {};
    const draft = charLooksDraft || {};
    const pendingModel = describeEdit(draftEdit);
    const ns = world?.npcswap;

    // Dual Protagonist Summary Cards (Lucia AND Jason can BOTH be swapped in the same save!)
    const dualHtml = `<div class="vc-cl-dual" role="tablist" aria-label="Choose protagonist to swap">
      ${['lucia', 'jason'].map(w => {
        const ch = chars[w] || {};
        const pick = draft[w] || null;
        const pickPreset = pick?.preset ? findLookPreset(charLooks, w, pick.preset) : null;
        const curPreset = ch.now && ch.now !== 'own' && ch.now !== 'mixed' ? findLookPreset(charLooks, w, ch.now) : null;
        const curLbl = nowLabel(charLooks, ch.now, w);
        const curArt = matchPedArt(pickPreset?.model || curPreset?.model || (w === 'jason' ? 'player_jason' : 'player_lucia'));
        const isOn = who === w;
        const countAll = allLooksFor(charLooks, w).length;
        const isOwnNow = !ch.now || ch.now === 'own';
        return `<div class="vc-cl-protag${isOn ? ' is-on' : ''}${pick ? ' is-staged' : ''}" data-act="npc-look-who" data-who="${w}" role="tab" tabindex="0" aria-selected="${isOn}">
          <div class="vc-cl-protag-top">
            ${avatarHtml(curArt, w === 'jason' ? 'JA' : 'LU')}
            <div class="vc-cl-protag-txt">
              <div class="vc-cl-protag-head">
                <strong>${w === 'jason' ? 'Jason' : 'Lucia'}</strong>
                <span class="vc-npc-tag is-soft">${w === 'jason' ? 'Male · mr1' : 'Female · fr1'} · ${countAll} looks</span>
              </div>
              <div class="vc-cl-protag-now">
                <span>Now: <strong data-no-i18n>${esc(curLbl)}</strong></span>
                ${pickPreset ? `<span class="vc-cl-arrow">→ <strong data-no-i18n>${esc(pickPreset.name)}</strong></span>` : ''}
              </div>
            </div>
          </div>
          <div class="vc-cl-protag-acts">
            ${!isOwnNow && pick?.preset !== 'own' ? `<button type="button" class="btn small quiet" data-act="npc-look-own" data-who="${w}">Restore ${w === 'jason' ? 'Jason' : 'Lucia'}</button>` : ''}
            ${pick ? `<button type="button" class="btn small quiet" data-act="npc-look-clear" data-who="${w}">Undo</button>` : ''}
          </div>
        </div>`;
      }).join('')}
    </div>`;

    const all = allLooksFor(charLooks, who);
    const otherAll = allLooksFor(charLooks, otherWho);
    const allEthCounts = {};
    for (const p of all) {
      const b = ethBucket(p.eth);
      if (b) allEthCounts[b] = (allEthCounts[b] || 0) + 1;
    }
    const skinOpts = Array.isArray(charLooks?.skins) && charLooks.skins.length ? charLooks.skins : [
      {id: 'auto', label: 'Auto (Match Face)'}, {id: 'own', label: 'Player Own Skin'},
      {id: 'pale', label: 'Very Fair / Pale'}, {id: 'cau', label: 'Fair / Light'},
      {id: 'asi', label: 'Light Warm (E. Asian)'}, {id: 'lat', label: 'Warm Tan (Latina/o)'},
      {id: 'mea', label: 'Deep Tan / Bronze'}, {id: 'afr', label: 'Deep (Black)'},
      {id: 'dark', label: 'Very Deep (Dark)'},
    ];
    const complexionOpts = Array.isArray(charLooks?.complexions) && charLooks.complexions.length ? charLooks.complexions : [
      {id: 'auto', label: 'Auto (Look Default)'}, {id: 'none', label: 'None (Raw Face)'},
      {id: 'vicki', label: 'Very Fair · Vicki ★'}, {id: 'val', label: 'Warm Fair · Valentina ★'},
      {id: 'lucia', label: 'Deep Warm · Lucia ★'}, {id: 'mandy', label: 'Fair · Mandy (Uncached)'},
      {id: 'bailey', label: 'Light · Bailey (Uncached)'}, {id: 'lat', label: 'Warm Tan · Lorena (Uncached)'},
      {id: 'tan', label: 'Golden Tan · Mia (Uncached)'}, {id: 'afr', label: 'Deep · Jaylah (Uncached)'},
      {id: 'dark', label: 'Very Deep · Yolanda (Uncached)'},
    ];
    const dressPresets = Array.isArray(charLooks?.dressPresets?.[who]) ? charLooks.dressPresets[who] : [];
    const stagedDress = npcDressDraft?.[who] || null;
    const stagedDressKey = Array.isArray(stagedDress?.kits) ? stagedDress.kits.map(k => k[0]).join(',') : '';
    const activeDressMatch = dressPresets.find(dp => (dp.kits || []).map(k => k[0]).join(',') === stagedDressKey) || null;
    const renderDressBox = () => {
      if (!dressPresets.length) return '';
      return `<div class="vc-cl-custom-row">
        <div class="vc-cl-custom-h">
          <span class="vc-cl-parts-lbl">New Clothes (Mud Club &amp; Party Outfits · PS5/Xbox wearable):</span>
          <div class="vc-cl-custom-acts">
            ${stagedDress ? `<button type="button" class="btn small quiet" data-act="npc-dress-clear" data-who="${who}">Clear outfit</button>` : ''}
            <button type="button" class="btn small quiet" data-act="wd-sub" data-sub="editor">Full Outfit Editor</button>
          </div>
        </div>
        <div class="vc-cl-dress-chips">
          ${dressPresets.map(dp => {
            const on = activeDressMatch?.id === dp.id;
            return `<button type="button" class="chip-btn${on ? ' is-on' : ''}" data-act="npc-dress-preset" data-who="${who}" data-dress="${esc(dp.id)}" title="${esc(dp.about)}" aria-pressed="${on}">${esc(dp.name)} <span class="vc-npc-cnt">${dp.kits.length}</span></button>`;
          }).join('')}
        </div>
        ${activeDressMatch ? `<div class="vc-cl-subnote"><strong>Staged outfit:</strong> ${esc(activeDressMatch.items.join(' · '))}</div>`
          : stagedDress ? `<div class="vc-cl-subnote"><strong>Custom outfit staged:</strong> ${stagedDress.kits.length} wardrobe piece${stagedDress.kits.length === 1 ? '' : 's'} will be worn over this NPC look.</div>` : ''}
      </div>`;
    };

    const activePick = draft[who] || null;
    const activePreset = activePick?.preset ? findLookPreset(charLooks, who, activePick.preset) : null;
    const activeInSave = !activePick && chars[who]?.now && chars[who].now !== 'own';
    const activeInSavePreset = activeInSave ? findLookPreset(charLooks, who, chars[who].now) : null;
    let stagedBar = '';
    if (activePick && activePreset && activePreset.id !== 'own') {
      const availParts = (activePreset.parts || ['face', 'hair', 'body']).filter(p => PART_LABELS[p]);
      const chosenParts = Array.isArray(activePick.parts) ? activePick.parts : availParts;
      const hasOutfitPart = availParts.includes('outfit') || !!activePreset.whole;
      const outfitLabel = activePreset.pieces ? (activePreset.pieces.label || 'Accessory') : PART_LABELS.outfit;
      const curSkin = activePick.skin || (activePick.ownSkin ? 'own' : 'auto');
      const curComplexion = activePick.complexion || 'auto';
      const curHairFrom = activePick.hairFrom || '';
      const faceB = ethBucket(activePreset.eth);
      const faceEthName = ETH_NAMES[faceB] || '';
      const targetSkinB = skinToEthBucket(curSkin, who);
      const skinDiffersFromFace = !!(curSkin !== 'auto' && faceB && targetSkinB && targetSkinB !== faceB);
      const hairOpts = all.filter(p => p.id !== 'own' && !p.whole && (p.parts || []).includes('hair'));
      const jumpChips = ETH_BUCKETS.filter(([id]) => !id || allEthCounts[id]).map(([id, lbl]) => {
        const cnt = id ? allEthCounts[id] : all.length;
        return `<button type="button" class="chip-btn is-sm" data-act="npc-look-browse-eth" data-eth="${id}">${esc(id ? `${lbl} Faces` : `All ${cnt} Faces`)}${id ? ` <span class="vc-npc-cnt">${cnt}</span>` : ''}</button>`;
      }).join('');
      const trailerNote = activePreset.id === 'mud_park_trailer'
        ? `<div class="vc-cl-subnote vc-cl-pool-box">
            <div><strong>Trailer 1 Mud Girl · Tanned (<code>head_fr1_cau_089_m_full</code> · story-paletted <code>0x469caf38</code>):</strong> Uses GTA VI’s tanned / skin-paletted version of her exact face sculpt &amp; eyes, Mud Park long wavy hair &amp; verified Tan body skin (<code>48f70771</code> / <code>e1b598c9</code>). Click below to stage her exact White US Flag bikini, stained denim cutoffs, Mud Club cap, black logger boots &amp; wristband! <em>(Tip: walk/roll in the mud at Thrillbilly Mud Club in-game to coat her in real mud.)</em></div>
            <div class="vc-cl-jump-row"><button type="button" class="btn small primary" data-act="npc-trailer-mud-full" data-who="lucia">Apply Full Trailer Outfit (US Flag Bikini &amp; Cutoffs)</button></div>
          </div>`
        : activePreset.id === 'mud_park_trailer_pale'
        ? `<div class="vc-cl-subnote vc-cl-pool-box">
            <div><strong>Trailer 1 Mud Girl · Pale (<code>head_fr1_cau_089_m_full</code> · ambient Variant #0 <code>0x1993942f</code>):</strong> Uses her natural pale face sculpt &amp; eyes underneath the in-game sunburn, Mud Park long wavy hair, Very Fair / Pale body skin (<code>0e906361</code> / <code>322b75c7</code>), and drops Lucia’s tanned upper-body skin (<code>c4a50ff5</code>) so the torso matches.</div>
            <div class="vc-cl-jump-row"><button type="button" class="btn small primary" data-act="npc-trailer-mud-full" data-who="lucia">Apply Full Trailer Outfit (US Flag Bikini &amp; Cutoffs)</button></div>
          </div>`
        : '';
      const poolNote = trailerNote || (activePreset.kind === 'people' && activePreset.outfits > 1
        ? `<div class="vc-cl-subnote vc-cl-pool-box">
            <div><strong>Ambient ped pool (1 of ${activePreset.outfits} in-game variants):</strong> GTA VI spawns ${activePreset.outfits} people under this model, but only <strong>1 baked ${faceEthName ? `${esc(faceEthName)} ` : ''}face</strong> is stored here — changing Body Skin Tone below will <strong>not</strong> change this face. To play as a different girl with another face &amp; skin tone, pick any of the <strong>${all.length} ${whoName} faces</strong> below (your Mud Club clothes stay selected!):</div>
            <div class="vc-cl-jump-row">${jumpChips}</div>
          </div>`
        : '');
      const skinWarn = skinDiffersFromFace
        ? `<div class="vc-cl-skin-warn">
            <span><strong>Body only — face stays ${esc(faceEthName)}:</strong> Body Skin Tone re-skins arms &amp; legs, not <strong>${esc(activePreset.name)}</strong>’s baked head. Want a ${esc(ETH_NAMES[targetSkinB] || 'different')} face + matching body together?</span>
            <div class="vc-cl-jump-row">
              ${allEthCounts[targetSkinB] ? `<button type="button" class="btn small" data-act="npc-look-browse-eth" data-eth="${targetSkinB}">Browse ${allEthCounts[targetSkinB]} ${esc(ETH_NAMES[targetSkinB])} Faces</button>` : ''}
              <button type="button" class="btn small quiet" data-act="npc-look-browse-eth" data-eth="">Browse All ${all.length} Faces</button>
            </div>
          </div>`
        : '';
      const customizerHtml = !activePreset.whole ? `
        <div class="vc-cl-customizer">
          <div class="vc-cl-custom-row">
            <span class="vc-cl-parts-lbl">Body Skin Tone (arms &amp; legs only — keeps ${esc(activePreset.name)}’s face):</span>
            <div class="vc-cl-skin-chips">
              ${skinOpts.map(so => {
                const on = curSkin === so.id;
                const lbl = so.id === 'own'
                  ? `${whoName}’s Own`
                  : (so.id === 'auto' && faceEthName ? `Auto · ${faceEthName}` : so.label);
                return `<button type="button" class="chip-btn${on ? ' is-on' : ''}" data-act="npc-look-skin" data-who="${who}" data-skin="${esc(so.id)}" aria-pressed="${on}">${esc(lbl)}</button>`;
              }).join('')}
            </div>
            ${skinWarn}
          </div>
          <div class="vc-cl-custom-row">
            <span class="vc-cl-parts-lbl">Face Complexion (Head Skin Tone · Experimental — writes a GTA VI complexion tint kit):</span>
            <div class="vc-cl-skin-chips">
              ${complexionOpts.map(co => {
                const on = curComplexion === co.id;
                return `<button type="button" class="chip-btn${on ? ' is-on' : ''}" data-act="npc-look-complexion" data-who="${who}" data-complexion="${esc(co.id)}" aria-pressed="${on}">${esc(co.label)}</button>`;
              }).join('')}
            </div>
            ${curComplexion !== 'auto' ? `<div class="vc-cl-subnote"><strong>Experimental head tint:</strong> ${curComplexion === 'none' ? 'Removes the look’s complexion kit so only the raw head texture shows.' : 'Applies a real GTA VI <code>skin_tones</code> complexion kit (<code>★</code> = PS5/Xbox-proven save kit; cached entries also update the render cache).'}</div>` : ''}
          </div>
          <div class="vc-cl-custom-row">
            <label class="vc-cl-hair-row">
              <span class="vc-cl-parts-lbl">Swap Hair (mix with any ${whoName} look):</span>
              <select class="vc-cl-select" data-npc-hair-from data-who="${who}">
                <option value=""${!curHairFrom ? ' selected' : ''}>Default hair (${esc(activePreset.name)})</option>
                ${hairOpts.map(hp => `<option value="${esc(hp.id)}"${curHairFrom === hp.id ? ' selected' : ''}>${esc(hp.name)}${hp.tested ? ' ★' : hp.kind === 'cast' ? ' (Story)' : ''}</option>`).join('')}
              </select>
            </label>
          </div>
          ${renderDressBox()}
        </div>` : '';
      const clothesNote = !hasOutfitPart && !dressPresets.length
        ? `<div class="vc-cl-subnote vc-cl-clothes-bar"><span><strong>Clothes:</strong> ${whoName}’s own outfit stays on.</span><button type="button" class="btn small quiet" data-act="wd-sub" data-sub="editor">Dress in Outfit Editor</button></div>`
        : (activePreset.pieces?.rest ? `<div class="vc-cl-subnote vc-cl-clothes-bar"><span>${esc(activePreset.pieces.rest)}</span><button type="button" class="btn small quiet" data-act="wd-sub" data-sub="editor">Dress in Outfit Editor</button></div>` : '');
      stagedBar = `<div class="vc-cl-staged">
        <div class="vc-cl-staged-h">
          <span>Staged for <strong>${whoName}</strong>: <strong data-no-i18n>${esc(activePreset.name)}</strong>${activePreset.tested ? ' <span class="vc-npc-pill is-ok">Proven on PS5/Xbox</span>' : activePreset.playerConfirmed ? ` <span class="vc-npc-pill is-ok">${esc(activePreset.playerConfirmed.label || 'Confirmed by players')}</span>` : ''}</span>
          <span class="row"><button type="button" class="btn small primary" data-act="avatar-publish" data-who="${who}">${ic('sparkles')}<span>Publish Avatar (VA-)</span></button><button type="button" class="btn small quiet" data-act="npc-look-clear" data-who="${who}">Clear</button></span>
        </div>
        ${availParts.length > 1 && !activePreset.whole ? `<div class="vc-cl-parts">
          <span class="vc-cl-parts-lbl">Parts to swap:</span>
          ${availParts.map(pt => `<label class="vc-cl-chk"><input type="checkbox" data-npc-look-part="${pt}" data-who="${who}"${chosenParts.includes(pt) ? ' checked' : ''}><span>${pt === 'outfit' ? esc(outfitLabel) : PART_LABELS[pt]}</span></label>`).join('')}
          ${who === 'lucia' && activePreset.id === 'mandy' && chosenParts.includes('face') ? `<label class="vc-cl-chk"><input type="checkbox" data-npc-look-mandy-decals data-who="lucia"${activePick.omitMandyDecals ? ' checked' : ''}><span>Leave out Mandy’s right-hand mark</span></label>` : ''}
        </div>` : ''}
        ${poolNote}
        ${customizerHtml}
        ${clothesNote}
      </div>`;
    } else if (activePick?.preset === 'own') {
      stagedBar = `<div class="vc-cl-staged">
        <div class="vc-cl-staged-h">
          <span>Staged for <strong>${whoName}</strong>: <strong>Restore ${whoName}’s own look</strong></span>
          <button type="button" class="btn small quiet" data-act="npc-look-clear" data-who="${who}">Cancel</button>
        </div>
      </div>`;
    } else if (activeInSave && (dressPresets.length || activeInSavePreset)) {
      stagedBar = `<div class="vc-cl-staged">
        <div class="vc-cl-staged-h">
          <span>Active NPC look on <strong>${whoName}</strong>: <strong data-no-i18n>${esc(nowLabel(charLooks, chars[who].now, who))}</strong></span>
          <span class="row"><button type="button" class="btn small primary" data-act="avatar-publish" data-who="${who}">${ic('sparkles')}<span>Publish Avatar (VA-)</span></button>${activeInSavePreset && !activeInSavePreset.whole ? `<button type="button" class="btn small" data-act="npc-look-pick" data-who="${who}" data-preset="${esc(activeInSavePreset.id)}">Customize Body Skin &amp; Hair</button>` : ''}</span>
        </div>
        <div class="vc-cl-customizer">${renderDressBox()}</div>
      </div>`;
    }

    const provenCount = all.filter(p => p.tested || p.playerConfirmed).length;
    const castCount = all.filter(p => !p.gen || p.kind === 'cast').length;
    const clothesCount = all.filter(p => (p.parts || []).includes('outfit') || p.whole).length;
    const q = state.lookQ.trim().toLowerCase();
    const qTerms = queryTerms(q);
    const flt = state.lookFilter;
    const ethFlt = state.lookEth || '';
    const matchLook = p => matchesTerms(qTerms, p.name, p.id, p.model);
    const baseFiltered = all.filter(p => {
      if (flt === 'proven' && !p.tested && !p.playerConfirmed) return false;
      if (flt === 'cast' && p.gen && p.kind !== 'cast') return false;
      if (flt === 'clothes' && !(p.parts || []).includes('outfit') && !p.whole) return false;
      if (!q) return true;
      return matchLook(p);
    });
    const ethCounts = {};
    for (const p of baseFiltered) {
      const b = ethBucket(p.eth);
      if (b) ethCounts[b] = (ethCounts[b] || 0) + 1;
    }
    const list = ethFlt ? baseFiltered.filter(p => ethBucket(p.eth) === ethFlt) : baseFiltered;
    const shown = list.slice(0, state.lookLimit);
    const otherHits = q ? otherAll.filter(matchLook) : [];

    // When searching for a character that isn't swappable on Lucia (fr1) or Jason (mr1)
    // (e.g. Nate Bozer mb1, Shanese fo1, animals), explain cleanly in one line without broken cards.
    let unavailNoteHtml = '';
    if (q && state.catalog?.peds?.length) {
      const lookModels = new Set();
      const lookHashes = new Set();
      for (const arr of [all, otherAll]) {
        for (const p of arr) {
          const m = (p.model || '').trim().toLowerCase();
          if (!m) continue;
          lookModels.add(m);
          const mh = HEX_RE.exec(m);
          if (mh) lookHashes.add(mh[1].toLowerCase());
          else lookHashes.add(hex8(joaat(m)));
        }
      }
      const qHex = q.replace(/^0x/, '');
      const pedTerms = qHex !== q ? [...qTerms, qHex] : qTerms;
      const extraPeds = state.catalog.peds.filter(p => {
        if (p.category === 'protagonist') return false;
        if (p.name && lookModels.has(p.name.toLowerCase())) return false;
        if (p.id && lookHashes.has(p.id.toLowerCase())) return false;
        return matchesTerms(pedTerms, p.label, p.name, p.id, p.body);
      });
      const namedExtra = extraPeds.filter(p => p.category === 'story' || p.body === 'mb1' || p.body === 'fb1' || p.body === 'fo1' || p.body === 'mo1');
      if (namedExtra.length) {
        const names = namedExtra.slice(0, 4).map(p => p.body ? `${p.label} (${p.body})` : p.label).join(', ');
        unavailNoteHtml = `<p class="note vc-cl-unavail-note"><strong>Why isn’t ${esc(names)} listed?</strong> Only NPCs sharing Lucia’s (<code>fr1</code>) or Jason’s (<code>mr1</code>) body skeleton can be swapped on retail PS5 &amp; Xbox saves; different skeletons (like <code>mb1</code>/<code>fb1</code>/<code>fo1</code>/<code>mo1</code>) and cutscene-only peds cannot load via save edits.</p>`;
      }
    }

    const otherSwitchHtml = otherHits.length
      ? `<div class="vc-cl-other-hit"><span>Found <strong>${otherHits.length}</strong> ${otherName} look${otherHits.length === 1 ? '' : 's'} matching “${esc(state.lookQ)}”.</span><button type="button" class="btn small quiet" data-act="npc-look-who" data-who="${otherWho}">Switch to ${otherName}</button></div>`
      : '';

    const filters = [
      ['all', `All ${whoName} Looks`, all.length],
      ...(provenCount ? [['proven', 'Confirmed on PS5/Xbox', provenCount]] : []),
      ['cast', 'Story Cast', castCount],
      ...(clothesCount ? [['clothes', 'Includes Clothes', clothesCount]] : []),
    ];

    const cardsHtml = shown.length
      ? `<div class="vc-npc-grid">${shown.map(p => {
          const isStaged = activePick?.preset === p.id;
          const isNow = !activePick && chars[who]?.now === p.id;
          const art = matchPedArt(p.model);
          const pParts = p.parts || [];
          const hasBody = !p.faceOnly && pParts.includes('body');
          const hasOutfit = pParts.includes('outfit') || !!p.whole;
          const b3d = can3d && art?.glb
            ? `<button type="button" class="wd-3d-link is-sm" data-act="m3d" data-kind="ped" data-key="${esc(art.id)}" data-title="${esc(p.name)}" data-sub="${esc(p.model || p.id)}" title="View in 3D"><span data-no-i18n>3D</span></button>`
            : '';
          const statusTag = p.tested
            ? '<span class="vc-npc-tag is-proven">Proven on PS5/Xbox</span>'
            : p.playerConfirmed
              ? `<span class="vc-npc-tag is-proven">${esc(p.playerConfirmed.label || 'Confirmed by players')}</span>`
              : (!p.gen || p.kind === 'cast')
                ? '<span class="vc-npc-tag is-soft">Story Cast</span>'
                : '<span class="vc-npc-tag">GTA VI Ped</span>';
          const partTag = hasBody
            ? '<span class="vc-npc-tag is-body">Face · Hair · Body</span>'
            : '<span class="vc-npc-tag">Face &amp; hair</span>';
          const clothesTag = hasOutfit
            ? `<span class="vc-npc-tag is-clothes">${p.pieces ? '+ Chain' : '+ Clothes'}</span>`
            : '';
          const poolTag = p.kind === 'people' && p.outfits > 1
            ? `<span class="vc-npc-tag is-pool" title="GTA VI spawns ${p.outfits} people under this ambient ped pool; Vice Custom includes 1 extracted face here. Mix with any face, skin tone, hair &amp; Mud Club clothes above.">1 of ${p.outfits} variants</span>`
            : '';
          return `<div class="vc-npc-card${isStaged ? ' is-staged' : isNow ? ' is-cur' : ''}">
            <div class="vc-npc-card-top">
              ${avatarHtml(art, p.name)}
              <div class="vc-npc-card-txt">
                <div class="vc-npc-card-name" data-no-i18n>${esc(p.name)}</div>
                <div class="vc-npc-card-code" data-no-i18n><code>${esc(p.model || p.id)}</code></div>
                <div class="vc-npc-card-tags">
                  ${statusTag}
                  ${partTag}
                  ${clothesTag}
                  ${poolTag}
                </div>
              </div>
            </div>
            <div class="vc-npc-card-acts">
              <button type="button" class="btn small${isStaged ? ' primary' : ''}" data-act="npc-look-pick" data-who="${who}" data-preset="${esc(p.id)}">${isStaged ? 'Selected' : isNow ? 'Wearing now' : `Swap ${whoName}`}</button>
              ${b3d}
            </div>
          </div>`;
        }).join('')}</div>`
      : (ethFlt && q && allEthCounts[ethFlt]
        ? `<div class="vc-cl-empty-eth"><p class="note">No ${whoName} looks matching “${esc(state.lookQ)}” have a <strong>${esc(ETH_NAMES[ethFlt] || ethFlt)}</strong> face.</p><button type="button" class="btn small" data-act="npc-look-browse-eth" data-eth="${ethFlt}">Show all ${allEthCounts[ethFlt]} ${esc(ETH_NAMES[ethFlt] || ethFlt)} ${whoName} faces (clear search)</button></div>`
        : (!unavailNoteHtml && !otherSwitchHtml
          ? `<p class="note">No ${whoName} looks match “${esc(state.lookQ)}”.${state.genLoading ? ' Loading full NPC look list…' : ''}</p>`
          : `<p class="note">No swappable ${whoName} (${who === 'jason' ? 'mr1' : 'fr1'}) looks match “${esc(state.lookQ)}”.</p>`));

    const moreHtml = list.length > shown.length
      ? `<div class="vc-npc-more"><button type="button" class="btn small" data-act="npc-look-more">Show more (${list.length - shown.length} remaining)</button></div>`
      : '';

    const bothHint = draft.lucia && draft.jason
      ? `<div class="vc-cl-both-note">Both <strong>Lucia</strong> and <strong>Jason</strong> have swaps staged — click <strong>Save edits</strong> to apply both to this save!</div>`
      : `<p class="note"><strong>How it works:</strong> Swaps <strong>Face, Hair &amp; matched Body skin</strong> (female <code>fr1</code> NPCs on Lucia, male <code>mr1</code> NPCs on Jason) — plus full NPC <strong>Clothes</strong> on looks with verified draw caches (Mandy, Vicki, Sexyy Red, Valentina, Nicole, Niko Bellic &amp; Kodak’s chain; other NPCs keep ${whoName}’s clothes, editable in the Outfit Editor). You can swap <strong>both Lucia and Jason</strong> on the same save and customize proportions with <strong>Body Sliders</strong>. <strong>In-game tip:</strong> if you swapped Lucia, load the save as Jason and switch to Lucia (or vice versa); if it doesn’t appear on the first load, load the save a second time.</p>`;

    const slidersHtml = renderSlidersSection({charLooks, charLooksDraft, who, whoName});

    return `<div class="vc-cl-wrap">
      ${dualHtml}
      ${bothHint}
      ${stagedBar}
      ${slidersHtml}
      <div class="vc-npc-catalog">
        <div class="vc-npc-toolbar">
          <div class="vc-npc-cats" role="tablist" aria-label="${whoName} look filters">
            ${filters.map(([id, lbl, n]) => `<button type="button" class="chip-btn${flt === id ? ' is-on' : ''}" data-act="npc-look-filter" data-filter="${id}" aria-pressed="${flt === id}">${esc(lbl)} <span class="vc-npc-cnt">${n}</span></button>`).join('')}
          </div>
          ${Object.keys(allEthCounts).length > 1 ? `<div class="vc-npc-cats vc-npc-eth-bar" role="tablist" aria-label="Filter faces by ethnicity">
            ${ETH_BUCKETS.filter(([id]) => !id || allEthCounts[id]).map(([id, lbl]) => {
              const cnt = id ? (ethCounts[id] || 0) : baseFiltered.length;
              return `<button type="button" class="chip-btn is-sm${ethFlt === id ? ' is-on' : ''}" data-act="npc-look-eth" data-eth="${id}" aria-pressed="${ethFlt === id}">${esc(lbl)} <span class="vc-npc-cnt">${cnt}</span></button>`;
            }).join('')}
          </div>` : ''}
          <div class="vc-npc-search-wrap">
            <input type="search" class="vc-npc-search" data-npc-look-search placeholder="Search ${all.length.toLocaleString()} swappable ${whoName} looks (e.g. ${who === 'jason' ? 'Cal, Dre’Quan, Niko, Hulk, Mud Park' : 'Mud Park, Thrillbilly, Vicki, Mandy, Stripper'})…" value="${esc(state.lookQ)}" autocomplete="off">
            <span class="vc-npc-showing">${shown.length} of ${list.length}</span>
          </div>
        </div>
        ${otherSwitchHtml}
        ${cardsHtml}
        ${moreHtml}
        ${unavailNoteHtml}
      </div>
    </div>`;
  }

  function render({slot, world, charLooks, charLooksDraft, npcDressDraft, charStateDraft, draftEdit, can3d, ic}) {
    const ns = world?.npcswap;
    const recoveryBanner = ns && !ns.problem && !ns.isVanilla && !draftEdit?.restore
      ? `<div class="callout danger vc-npc-warn"><p><strong>Broken PlayerPed model swap detected (<code>${esc(ns.pedInfo?.name || ('0x' + (ns.pedHash || '').toUpperCase()))}</code>):</strong> Retail PS5/Xbox saves will not load with a non-protagonist <code>PlayerPed</code> hash. Click below to restore <code>PlayerPed</code> to Jason or Lucia and recover this save:</p><div class="row"><button type="button" class="btn small primary" data-act="npc-restore" data-who="lucia">Restore PlayerPed to Lucia</button><button type="button" class="btn small primary" data-act="npc-restore" data-who="jason">Restore PlayerPed to Jason</button></div></div>`
      : draftEdit?.restore
        ? `<div class="vc-cl-both-note"><span>Staged recovery: <strong>Restore PlayerPed to ${draftEdit.restore === 'jason' ? 'Jason' : 'Lucia'}</strong> — click <strong>Save edits</strong> to repair this save.</span> <button type="button" class="btn small quiet" data-act="npc-clear">Cancel</button></div>`
        : '';
    return `<div class="group vc-npc-wrap">
      ${recoveryBanner}
      ${renderLooksSection({charLooks, charLooksDraft, npcDressDraft, charStateDraft, world, draftEdit, can3d, ic})}
    </div>`;
  }

  window.VCNpcSwap = {
    state,
    sexOf,
    joaat,
    signed32,
    hex8,
    resolveLocal,
    describeEdit,
    allLooksFor,
    findLookPreset,
    formatSliderAmt,
    loadCatalog,
    loadLookPresets,
    updateCustomInput,
    render,
    PAGE_STEP,
  };
})();
