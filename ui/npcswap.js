/* Vice Custom - Copyright (C) 2026 NexusRisen - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
 * NPC Swap UI module (Wardrobe & Gear -> NPC Swap):
 *   1. Primary (Working PS5 & Xbox method via engine/charlooks.py):
 *      Writes NPC face, hair, body, worn outfit (9d26590d), ActiveOutfitSlot pointers, and render cache into
 *      PlayerAppearance for Lucia (513 female fr1 looks) AND Jason (793 male mr1 looks) independently in the same save.
 *      Auto-matches portrait thumbnails & 3D GLB previews from the GTA VI ped catalog by model name.
 *   2. Advanced / Experimental (PlayerPed Model Swap via engine/npcswap.py):
 *      All 2,548 verified GTA VI peds, animals, creatures, cross-body peds, and custom joaat hashes.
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
    hulk: ['kyle_monster', 'farm monster'],
    niko: ['niko', 'hitman'],
    kodak: ['kodak', 'tal_kb'],
    sexy: ['sexyy', 'tal_sr'],
    sexyy: ['sexyy', 'tal_sr'],
    cop: ['police', 'sheriff', 'deputy', 'polcc', 'swat'],
    cops: ['police', 'sheriff', 'deputy', 'polcc', 'swat'],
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
    return terms.some(t => hay.includes(t));
  }

  const state = {
    // Working Character Looks (charlooks.py)
    lookWho: 'lucia',
    lookFilter: 'all',          // 'proven' | 'cast' | 'all'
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
    syncSpawn: true,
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
      return `Different skeleton (${b}) — not compatible with Lucia/Jason fr1/mr1 look swap; uses PlayerPed swap`;
    }
    if (p?.category === 'animal' || p?.category === 'creature') {
      return 'Non-human rig — uses PlayerPed model swap';
    }
    return 'No PlayerAppearance look kits in GTA VI data — uses PlayerPed model swap';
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
    const grp = state.sliderGroup || 'all';
    const counts = {all: sliders.length, proportions: 0, muscle: 0, weight: 0, other: 0};
    for (const sl of sliders) counts[sliderGroupOf(sl.name)]++;
    const shown = grp === 'all' ? sliders : sliders.filter(sl => sliderGroupOf(sl.name) === grp);
    const groups = [
      ['all', 'All', counts.all],
      ['proportions', 'Proportions', counts.proportions],
      ['muscle', 'Muscle', counts.muscle],
      ['weight', 'Weight', counts.weight],
      ...(counts.other ? [['other', 'Other', counts.other]] : []),
    ];
    const open = !!(state.slidersOpen || stagedCount);
    const badge = stagedCount
      ? `<span class="vc-npc-pill is-pending">${stagedCount} staged</span>`
      : activeCount
        ? `<span class="vc-npc-pill is-ok">${activeCount} active in save</span>`
        : '<span class="vc-npc-tag is-proven">Tested on PS5</span>';
    return `<details class="vc-cl-sliders" data-npc-sliders${open ? ' open' : ''}>
      <summary>
        <span class="vc-sl-sum-main"><strong>Body Sliders for ${whoName}</strong> <span class="vc-sl-sum-sub">— ${sliders.length} body shape controls (weight, muscle, chest, butt, hips)</span></span>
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
        <div class="vc-npc-cats" role="tablist" aria-label="Body slider groups">
          ${groups.map(([id, lbl, n]) => `<button type="button" class="chip-btn${grp === id ? ' is-on' : ''}" data-act="npc-slider-group" data-group="${id}" aria-pressed="${grp === id}">${esc(lbl)} <span class="vc-npc-cnt">${n}</span></button>`).join('')}
        </div>
        <div class="vc-sl-grid">${shown.map(sl => {
          const opts = Array.isArray(sl.opts) ? sl.opts : [];
          const curKit = effective[sl.id] || '';
          const idx = curKit ? opts.findIndex(([, k]) => k === curKit) + 1 : 0;
          const isStaged = Object.prototype.hasOwnProperty.call(draftShape, sl.id);
          const valLabel = idx > 0 ? formatSliderAmt(opts[idx - 1][0]) : (isStaged && draftShape[sl.id] === '' ? 'Cleared' : 'Base');
          const help = SLIDER_HELP[sl.name] || 'A body control the game doesn’t name; try small steps and check in game.';
          return `<div class="vc-sl-row${idx > 0 ? ' is-set' : ''}${isStaged ? ' is-staged' : ''}">
            <div class="vc-sl-row-h">
              <label class="vc-sl-name" for="vc-sl-${esc(who)}-${esc(sl.id)}">${esc(sl.name)}</label>
              <span class="vc-sl-val" data-sl-val="${esc(sl.id)}">${esc(valLabel)}</span>
            </div>
            <input type="range" class="vc-sl-range" id="vc-sl-${esc(who)}-${esc(sl.id)}" min="0" max="${opts.length}" step="1" value="${idx}" data-npc-slider="${esc(sl.id)}" data-who="${who}" title="${esc(help)}">
            <div class="vc-sl-help">${esc(help)}</div>
          </div>`;
        }).join('')}</div>
      </div>
    </details>`;
  }

  function renderLooksSection({charLooks, charLooksDraft, world, draftEdit, can3d, ic}) {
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

    const activePick = draft[who] || null;
    const activePreset = activePick?.preset ? findLookPreset(charLooks, who, activePick.preset) : null;
    let stagedBar = '';
    if (activePick && activePreset && activePreset.id !== 'own') {
      const availParts = (activePreset.parts || ['face', 'hair', 'body']).filter(p => PART_LABELS[p]);
      const chosenParts = Array.isArray(activePick.parts) ? activePick.parts : availParts;
      const hasOutfitPart = availParts.includes('outfit') || !!activePreset.whole;
      const outfitLabel = activePreset.pieces ? (activePreset.pieces.label || 'Accessory') : PART_LABELS.outfit;
      const bodyNote = activePreset.skinMatched
        ? `<div class="vc-cl-subnote">Matched body skin (upper &amp; lower body) is included so head and body skin tones match — tick <strong>Keep ${whoName}’s own skin</strong> or untick <strong>Body</strong> to keep ${whoName}’s original skin.</div>`
        : '';
      const clothesNote = !hasOutfitPart
        ? `<div class="vc-cl-subnote vc-cl-clothes-bar"><span><strong>Clothes:</strong> ${whoName}’s own outfit stays on (GTA VI only renders NPC-only garments when exact draw-cache entries exist, such as Mandy, Vicki, Sexyy Red, Valentina, Nicole, and Niko Bellic).</span><button type="button" class="btn small quiet" data-act="wd-sub" data-sub="editor">Dress in Outfit Editor</button></div>`
        : (activePreset.pieces?.rest ? `<div class="vc-cl-subnote vc-cl-clothes-bar"><span>${esc(activePreset.pieces.rest)}</span><button type="button" class="btn small quiet" data-act="wd-sub" data-sub="editor">Dress in Outfit Editor</button></div>` : '');
      stagedBar = `<div class="vc-cl-staged">
        <div class="vc-cl-staged-h">
          <span>Staged for <strong>${whoName}</strong>: <strong data-no-i18n>${esc(activePreset.name)}</strong>${activePreset.tested ? ' <span class="vc-npc-pill is-ok">Proven on PS5/Xbox</span>' : activePreset.playerConfirmed ? ` <span class="vc-npc-pill is-ok">${esc(activePreset.playerConfirmed.label || 'Confirmed by players')}</span>` : ''}</span>
          <button type="button" class="btn small quiet" data-act="npc-look-clear" data-who="${who}">Clear</button>
        </div>
        ${availParts.length > 1 && !activePreset.whole ? `<div class="vc-cl-parts">
          <span class="vc-cl-parts-lbl">Parts to swap:</span>
          ${availParts.map(pt => `<label class="vc-cl-chk"><input type="checkbox" data-npc-look-part="${pt}" data-who="${who}"${chosenParts.includes(pt) ? ' checked' : ''}><span>${pt === 'outfit' ? esc(outfitLabel) : PART_LABELS[pt]}</span></label>`).join('')}
          ${activePreset.skinUnsure ? `<label class="vc-cl-chk"><input type="checkbox" data-npc-look-skin="1" data-who="${who}"${activePick.ownSkin ? ' checked' : ''}><span>Keep ${whoName}’s own skin</span></label>` : ''}
        </div>` : ''}
        ${bodyNote}
        ${clothesNote}
      </div>`;
    } else if (activePick?.preset === 'own') {
      stagedBar = `<div class="vc-cl-staged">
        <div class="vc-cl-staged-h">
          <span>Staged for <strong>${whoName}</strong>: <strong>Restore ${whoName}’s own look</strong></span>
          <button type="button" class="btn small quiet" data-act="npc-look-clear" data-who="${who}">Cancel</button>
        </div>
      </div>`;
    }

    const all = allLooksFor(charLooks, who);
    const otherAll = allLooksFor(charLooks, otherWho);
    const provenCount = all.filter(p => p.tested || p.playerConfirmed).length;
    const castCount = all.filter(p => !p.gen || p.kind === 'cast').length;
    const clothesCount = all.filter(p => (p.parts || []).includes('outfit') || p.whole).length;
    const q = state.lookQ.trim().toLowerCase();
    const qTerms = queryTerms(q);
    const flt = state.lookFilter;
    const matchLook = p => matchesTerms(qTerms, p.name, p.id, p.model);
    const list = all.filter(p => {
      if (flt === 'proven' && !p.tested && !p.playerConfirmed) return false;
      if (flt === 'cast' && p.gen && p.kind !== 'cast') return false;
      if (flt === 'clothes' && !(p.parts || []).includes('outfit') && !p.whole) return false;
      if (!q) return true;
      return matchLook(p);
    });
    const shown = list.slice(0, state.lookLimit);
    const otherHits = q ? otherAll.filter(matchLook) : [];

    // Unified search: when searching, also surface GTA VI peds that aren't in PlayerAppearance
    // (e.g. Nate Bozer mb1, Francisco Delgado mb1, Raina Koleva fb1, Shanese fo1, Able mo1, Kent Paul, Ghost, animals)
    let extraPedHtml = '';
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
      if (extraPeds.length) {
        const showExtra = extraPeds.slice(0, 12);
        extraPedHtml = `<div class="vc-cl-extra">
          <div class="vc-cl-extra-h">
            <strong>Full-Model Ped Matches (${extraPeds.length}) — PlayerPed Swap (Experimental)</strong>
            <span>Characters with a different body skeleton (like <code>mb1</code>/<code>fb1</code>/<code>fo1</code>/<code>mo1</code>) or without <code>PlayerAppearance</code> kits swap via <code>PlayerPed</code> instead of Lucia/Jason looks.</span>
          </div>
          <div class="vc-npc-grid">${showExtra.map(p => {
            const isStaged = pendingModel?.target?.id === p.id;
            const isCur = !pendingModel && ns?.pedHash === p.id;
            const b3d = can3d && p.glb
              ? `<button type="button" class="wd-3d-link is-sm" data-act="m3d" data-kind="ped" data-key="${esc(p.id)}" data-title="${esc(p.label)}" data-sub="${esc(p.name || ('0x' + p.id.toUpperCase()))}" title="View in 3D"><span data-no-i18n>3D</span></button>`
              : '';
            return `<div class="vc-npc-card${isStaged ? ' is-staged' : isCur ? ' is-cur' : ''}">
              <div class="vc-npc-card-top">
                ${avatarHtml(p)}
                <div class="vc-npc-card-txt">
                  <div class="vc-npc-card-name" data-no-i18n>${esc(p.label)}</div>
                  <div class="vc-npc-card-code" data-no-i18n>${p.name ? `<code>${esc(p.name)}</code> · ` : ''}<code>0x${esc(p.id.toUpperCase())}</code></div>
                  <div class="vc-npc-card-tags">
                    <span class="vc-npc-tag is-warn">PlayerPed Swap</span>
                    ${p.body ? `<span class="vc-npc-tag is-soft">${esc(bodyLabel(p.body))}</span>` : `<span class="vc-npc-tag">${esc(catLabel(p.category))}</span>`}
                  </div>
                </div>
              </div>
              <div class="vc-cl-extra-why">${esc(nonAppearReason(p))}</div>
              <div class="vc-npc-card-acts">
                <button type="button" class="btn small${isStaged ? ' primary' : ''}" data-act="npc-pick" data-model="${esc(p.name || p.id)}">${isStaged ? 'Selected' : isCur ? 'Current' : 'Set PlayerPed'}</button>
                ${b3d}
              </div>
            </div>`;
          }).join('')}</div>
          ${extraPeds.length > showExtra.length ? `<p class="note">Showing first ${showExtra.length} of ${extraPeds.length} matches — open <strong>Advanced: Player Model Swap</strong> below to browse all ${extraPeds.length}.</p>` : ''}
        </div>`;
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
                </div>
              </div>
            </div>
            <div class="vc-npc-card-acts">
              <button type="button" class="btn small${isStaged ? ' primary' : ''}" data-act="npc-look-pick" data-who="${who}" data-preset="${esc(p.id)}">${isStaged ? 'Selected' : isNow ? 'Wearing now' : `Swap ${whoName}`}</button>
              ${b3d}
            </div>
          </div>`;
        }).join('')}</div>`
      : (!extraPedHtml && !otherSwitchHtml
        ? `<p class="note">No ${whoName} looks match “${esc(state.lookQ)}”.${state.genLoading ? ' Loading full NPC look list…' : ''}</p>`
        : `<p class="note">No ${whoName} (${who === 'jason' ? 'mr1' : 'fr1'}) appearance looks match “${esc(state.lookQ)}” — see the matches below.</p>`);

    const moreHtml = list.length > shown.length
      ? `<div class="vc-npc-more"><button type="button" class="btn small" data-act="npc-look-more">Show more (${list.length - shown.length} remaining)</button></div>`
      : '';

    const bothHint = draft.lucia && draft.jason
      ? `<div class="vc-cl-both-note">Both <strong>Lucia</strong> and <strong>Jason</strong> have swaps staged — click <strong>Save edits</strong> to apply both to this save!</div>`
      : `<p class="note"><strong>How it works:</strong> Swaps <strong>Face, Hair &amp; matched Body skin</strong> inside <code>PlayerAppearance</code> (female <code>fr1</code> on Lucia, male <code>mr1</code> on Jason) while keeping <code>PlayerPed</code> vanilla — plus full NPC <strong>Clothes</strong> on looks with verified draw caches (Mandy, Vicki, Sexyy Red, Valentina, Nicole, Niko Bellic &amp; Kodak’s chain; other NPCs keep ${whoName}’s clothes, editable in the Outfit Editor). You can swap <strong>both Lucia and Jason</strong> on the same save. Looking for a different-skeleton ped like <strong>Nate Bozer</strong> (<code>mb1</code>), <strong>Shanese</strong> (<code>fo1</code>), <strong>Kent Paul</strong>, or wildlife? Search right here or open <strong>Advanced: Player Model Swap</strong> below.</p>`;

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
          <div class="vc-npc-search-wrap">
            <input type="search" class="vc-npc-search" data-npc-look-search placeholder="Search ${all.length.toLocaleString()} ${whoName} looks or any GTA VI ped (e.g. ${who === 'jason' ? 'Cal, Dre’Quan, Niko, Nate' : 'Vicki, Mandy, Stripper, Shanese'})…" value="${esc(state.lookQ)}" autocomplete="off">
            <span class="vc-npc-showing">${shown.length} of ${list.length}</span>
          </div>
        </div>
        ${otherSwitchHtml}
        ${cardsHtml}
        ${moreHtml}
        ${extraPedHtml}
      </div>
    </div>`;
  }

  function renderModelSwapAdvanced({slot, world, draftEdit, can3d, ic}) {
    const ns = world?.npcswap;
    curNs = ns || null;
    const pending = describeEdit(draftEdit);
    if (!world || !ns || ns.problem) return '';

    const curPed = ns.pedInfo || {id: ns.pedHash, hash: ns.pedUnsigned, name: '', label: 'Unknown Ped 0x' + ns.pedHash.toUpperCase(), category: 'custom', thumb: '', glb: ''};
    const savedSwap = slot?.applied?.world?.npcswap;
    const isSavedMatch = !!(pending && savedSwap && JSON.stringify(savedSwap) === JSON.stringify(draftEdit));
    const syncVal = draftEdit ? (draftEdit.restore ? true : draftEdit.syncSpawn !== false) : state.syncSpawn;
    const keepVal = (draftEdit && !draftEdit.restore && draftEdit.keepCharacter) || state.keepCharacter || ns.protagonist || 'lucia';
    const target = keepVal === 'jason' ? 'jason' : 'lucia';
    const sexNow = activeSex(ns);

    const heroHtml = `<div class="vc-npc-hero">
      <div class="vc-npc-hero-main">
        ${avatarHtml(pending ? pending.target : curPed)}
        <div class="vc-npc-hero-info">
          <div class="vc-npc-hero-badges">
            <span class="vc-npc-pill ${ns.isVanilla ? 'is-vanilla' : 'is-swapped'}">${ns.isVanilla ? 'Vanilla PlayerPed' : 'Model Swapped'}</span>
            ${pending ? `<span class="vc-npc-pill ${isSavedMatch ? 'is-ok' : 'is-pending'}">${isSavedMatch ? 'Swap Saved' : 'Swap Staged'}</span>` : ''}
          </div>
          <h3 class="vc-npc-hero-title" data-no-i18n>${esc(pending ? `${curPed.label} → ${pending.target.label}` : curPed.label)}</h3>
          <div class="vc-npc-meta" data-no-i18n>
            <span><strong>PlayerPed:</strong> <code>0x${esc(ns.pedHash.toUpperCase())}</code>${curPed.name ? ` · <code>${esc(curPed.name)}</code>` : ''}</span>
          </div>
        </div>
      </div>
      <div class="vc-npc-hero-acts">
        <button type="button" class="btn small" data-act="npc-restore" data-who="lucia"${!pending && ns.pedHash === 'd058819f' && ns.synced ? ' disabled' : ''}>Restore Lucia</button>
        <button type="button" class="btn small" data-act="npc-restore" data-who="jason"${!pending && ns.pedHash === '072b3ff4' && ns.synced ? ' disabled' : ''}>Restore Jason</button>
        ${pending ? `<button type="button" class="btn small quiet" data-act="npc-clear">Cancel</button>` : ''}
      </div>
    </div>`;

    const allPeds = state.catalog?.peds || [];
    const counts = {featured: 0, all: allPeds.filter(sexOk).length, story: 0, creature: 0, street: 0, animal: 0};
    for (const p of allPeds) {
      if (!sexOk(p)) continue;
      if (p.featured) counts.featured++;
      if (counts[p.category] !== undefined) counts[p.category]++;
    }
    const cats = [
      ['all', 'All', counts.all],
      ['story', 'Story Cast', counts.story],
      ['street', 'Street & Mission', counts.street],
      ['animal', 'Animals & Wildlife', counts.animal],
      ['creature', 'Creatures', counts.creature],
    ];
    const list = filteredPeds();
    const shown = list.slice(0, state.limit);
    const customRes = state.custom.trim() ? resolveLocal(state.custom) : null;

    return `<details class="vc-npc-adv-models" data-npc-adv-models${state.advOpen || pending ? ' open' : ''}>
      <summary>Advanced: Player Model Swap — ${allPeds.length ? allPeds.length.toLocaleString() : '2,500+'} Peds, Animals &amp; Custom Hash (Experimental)</summary>
      <div class="vc-npc-adv-body">
        <div class="callout warn vc-npc-warn"><p><strong>Experimental — back up your save first.</strong> Overwrites the raw <code>PlayerPed</code> model hash directly (allows animals, creatures, cross-body peds, or any custom hash). Untested in-game and may stop a save from loading — use the working <strong>NPC Swap</strong> above for guaranteed PS5/Xbox character looks.</p></div>
        ${heroHtml}
        <div class="vc-npc-target">
          <div class="vc-npc-sex" role="group" aria-label="Body type filter">
            <span class="vc-npc-sex-lbl">Body filter:</span>
            ${[['f', 'Female'], ['m', 'Male'], ['any', 'Any body']].map(([k, l]) => `<button type="button" class="chip-btn${sexNow === k ? ' is-on' : ''}" data-act="npc-sex" data-sex="${k}" aria-pressed="${sexNow === k}">${l}</button>`).join('')}
          </div>
          <label class="vc-npc-radio"><input type="checkbox" data-npc-sync="1"${syncVal ? ' checked' : ''}><span>Sync <code>LastPlayerCharacter</code></span></label>
        </div>
        <div class="vc-npc-custom">
          <div class="vc-npc-custom-bar">
            <input type="text" class="vc-npc-input" data-npc-custom placeholder="Custom ped name or 8-hex hash (e.g. cs_mandy, crr_alligator_american_m_00, 0x13EE48C8)" value="${esc(state.custom)}" spellcheck="false" autocomplete="off">
            <button type="button" class="btn small primary" data-act="npc-apply-custom"${!customRes || customRes.error ? ' disabled' : ''}>Use custom model</button>
          </div>
          ${customHintHtml(state.custom)}
        </div>
        <div class="vc-npc-catalog">
          <div class="vc-npc-toolbar">
            <div class="vc-npc-cats" role="tablist" aria-label="Model categories">
              ${cats.map(([id, lbl, n]) => `<button type="button" class="chip-btn${state.cat === id ? ' is-on' : ''}" data-act="npc-cat" data-cat="${id}" aria-pressed="${state.cat === id}">${esc(lbl)} <span class="vc-npc-cnt">${n}</span></button>`).join('')}
            </div>
            <div class="vc-npc-search-wrap">
              <input type="search" class="vc-npc-search" data-npc-search placeholder="Search ${allPeds.length.toLocaleString()} peds, animals, hashes…" value="${esc(state.q)}" autocomplete="off">
              <span class="vc-npc-showing">${shown.length} of ${list.length}</span>
            </div>
          </div>
          ${shown.length ? `<div class="vc-npc-grid">${shown.map(p => {
            const isStaged = pending?.target?.id === p.id;
            const isCur = !pending && ns.pedHash === p.id;
            const b3d = can3d && p.glb ? `<button type="button" class="wd-3d-link is-sm" data-act="m3d" data-kind="ped" data-key="${esc(p.id)}" data-title="${esc(p.label)}" data-sub="${esc(p.name || ('0x' + p.id.toUpperCase()))}" title="View in 3D"><span data-no-i18n>3D</span></button>` : '';
            return `<div class="vc-npc-card${isStaged ? ' is-staged' : isCur ? ' is-cur' : ''}">
              <div class="vc-npc-card-top">
                ${avatarHtml(p)}
                <div class="vc-npc-card-txt">
                  <div class="vc-npc-card-name" data-no-i18n>${esc(p.label)}</div>
                  <div class="vc-npc-card-code" data-no-i18n>${p.name ? `<code>${esc(p.name)}</code> · ` : ''}<code>0x${esc(p.id.toUpperCase())}</code></div>
                  <div class="vc-npc-card-tags"><span class="vc-npc-tag">${esc(catLabel(p.category))}</span>${p.body ? `<span class="vc-npc-tag is-soft">${esc(bodyLabel(p.body))}</span>` : ''}</div>
                </div>
              </div>
              <div class="vc-npc-card-acts">
                <button type="button" class="btn small${isStaged ? ' primary' : ''}" data-act="npc-pick" data-model="${esc(p.name || p.id)}">${isStaged ? 'Selected' : isCur ? 'Current' : 'Set PlayerPed'}</button>
                ${b3d}
              </div>
            </div>`;
          }).join('')}</div>` : `<p class="note">No ped models match “${esc(state.q)}”.</p>`}
          ${list.length > shown.length ? `<div class="vc-npc-more"><button type="button" class="btn small" data-act="npc-more">Show more (${list.length - shown.length} remaining)</button></div>` : ''}
        </div>
      </div>
    </details>`;
  }

  function render({slot, world, charLooks, charLooksDraft, draftEdit, can3d, ic}) {
    const ns = world?.npcswap;
    const nonVanillaBanner = ns && !ns.problem && !ns.isVanilla && !draftEdit?.restore
      ? `<div class="callout warn vc-npc-warn"><p><strong>Leftover PlayerPed model swap detected (<code>${esc(ns.pedInfo?.name || ('0x' + (ns.pedHash || '').toUpperCase()))}</code>):</strong> Working NPC Swap requires <code>PlayerPed</code> to stay vanilla <code>player_lucia</code> or <code>player_jason</code>. Click below to restore it before saving:</p><div class="row"><button type="button" class="btn small primary" data-act="npc-restore" data-who="lucia">Restore PlayerPed to Lucia</button><button type="button" class="btn small" data-act="npc-restore" data-who="jason">Restore PlayerPed to Jason</button></div></div>`
      : '';
    return `<div class="group vc-npc-wrap">
      ${nonVanillaBanner}
      ${renderLooksSection({charLooks, charLooksDraft, world, draftEdit, can3d, ic})}
      ${renderModelSwapAdvanced({slot, world, draftEdit, can3d, ic})}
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
