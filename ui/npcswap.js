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

  const state = {
    // Working Character Looks (charlooks.py)
    lookWho: 'lucia',
    lookFilter: 'all',          // 'proven' | 'cast' | 'all'
    lookQ: '',
    lookLimit: PAGE_STEP,
    genPresets: null,           // GET /api/charlooks/presets -> {lucia: [...], jason: [...]}
    genLoading: false,
    genFailed: '',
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
    // Sort: Proven on PS5/Xbox first, then Story Cast (non-gen), then generated
    merged.sort((a, b) => {
      const ap = a.tested ? 0 : !a.gen ? 1 : a.kind === 'cast' ? 2 : 3;
      const bp = b.tested ? 0 : !b.gen ? 1 : b.kind === 'cast' ? 2 : 3;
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
    const low = String(modelName).toLowerCase();
    return state.byName.get(low) || null;
  }

  function catLabel(cat) {
    return {protagonist: 'Protagonist', story: 'Story Cast', creature: 'Creature', street: 'Street / Mission', animal: 'Wildlife', custom: 'Custom'}[cat] || cat || '';
  }

  function bodyLabel(b) {
    if (!b) return '';
    return {fr1: 'Female (fr1)', mr1: 'Male (mr1)', fb1: 'Female (fb1)', mb1: 'Male (mb1)', fo1: 'Female (fo1)', mo1: 'Male (mo1)', creature: 'Special'}[b] || b;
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

  function renderLooksSection({charLooks, charLooksDraft, can3d, ic}) {
    if (!charLooks) {
      return `<div class="vc-cl-wrap"><p class="note">Loading Lucia &amp; Jason appearance data…</p></div>`;
    }
    if (charLooks.problem) {
      return `<div class="vc-cl-wrap"><div class="callout warn"><p>Could not read PlayerAppearance looks from this save (${esc(charLooks.problem)}).</p></div></div>`;
    }

    const who = state.lookWho === 'jason' ? 'jason' : 'lucia';
    const whoName = who === 'jason' ? 'Jason' : 'Lucia';
    const otherName = who === 'jason' ? 'Lucia' : 'Jason';
    const chars = charLooks.characters || {};
    const draft = charLooksDraft || {};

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
      stagedBar = `<div class="vc-cl-staged">
        <div class="vc-cl-staged-h">
          <span>Staged for <strong>${whoName}</strong>: <strong data-no-i18n>${esc(activePreset.name)}</strong>${activePreset.tested ? ' <span class="vc-npc-pill is-ok">Proven on PS5/Xbox</span>' : ''}</span>
          <button type="button" class="btn small quiet" data-act="npc-look-clear" data-who="${who}">Clear</button>
        </div>
        ${availParts.length > 1 && !activePreset.whole ? `<div class="vc-cl-parts">
          <span class="vc-cl-parts-lbl">Parts to swap:</span>
          ${availParts.map(pt => `<label class="vc-cl-chk"><input type="checkbox" data-npc-look-part="${pt}" data-who="${who}"${chosenParts.includes(pt) ? ' checked' : ''}><span>${PART_LABELS[pt]}</span></label>`).join('')}
          ${activePreset.skinUnsure ? `<label class="vc-cl-chk"><input type="checkbox" data-npc-look-skin="1" data-who="${who}"${activePick.ownSkin ? ' checked' : ''}><span>Keep ${whoName}’s own skin</span></label>` : ''}
        </div>` : ''}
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
    const provenCount = all.filter(p => p.tested).length;
    const castCount = all.filter(p => !p.gen || p.kind === 'cast').length;
    const q = state.lookQ.trim().toLowerCase();
    const flt = state.lookFilter;
    const list = all.filter(p => {
      if (flt === 'proven' && !p.tested) return false;
      if (flt === 'cast' && p.gen && p.kind !== 'cast') return false;
      if (!q) return true;
      return (p.name || '').toLowerCase().includes(q)
        || (p.id || '').toLowerCase().includes(q)
        || (p.model || '').toLowerCase().includes(q);
    });
    const shown = list.slice(0, state.lookLimit);

    const filters = [
      ['all', `All ${whoName} Looks`, all.length],
      ...(provenCount ? [['proven', 'Proven on PS5/Xbox', provenCount]] : []),
      ['cast', 'Story Cast', castCount],
    ];

    const cardsHtml = shown.length
      ? `<div class="vc-npc-grid">${shown.map(p => {
          const isStaged = activePick?.preset === p.id;
          const isNow = !activePick && chars[who]?.now === p.id;
          const art = matchPedArt(p.model);
          const b3d = can3d && art?.glb
            ? `<button type="button" class="wd-3d-link is-sm" data-act="m3d" data-kind="ped" data-key="${esc(art.id)}" data-title="${esc(p.name)}" data-sub="${esc(p.model || p.id)}" title="View in 3D"><span data-no-i18n>3D</span></button>`
            : '';
          const statusTag = p.tested
            ? '<span class="vc-npc-tag is-proven">Proven on PS5/Xbox</span>'
            : (!p.gen || p.kind === 'cast')
              ? '<span class="vc-npc-tag is-soft">Story Cast</span>'
              : '<span class="vc-npc-tag">GTA VI Ped</span>';
          return `<div class="vc-npc-card${isStaged ? ' is-staged' : isNow ? ' is-cur' : ''}">
            <div class="vc-npc-card-top">
              ${avatarHtml(art, p.name)}
              <div class="vc-npc-card-txt">
                <div class="vc-npc-card-name" data-no-i18n>${esc(p.name)}</div>
                <div class="vc-npc-card-code" data-no-i18n><code>${esc(p.model || p.id)}</code></div>
                <div class="vc-npc-card-tags">
                  ${statusTag}
                  ${p.faceOnly ? '<span class="vc-npc-tag">Face &amp; hair</span>' : ''}
                </div>
              </div>
            </div>
            <div class="vc-npc-card-acts">
              <button type="button" class="btn small${isStaged ? ' primary' : ''}" data-act="npc-look-pick" data-who="${who}" data-preset="${esc(p.id)}">${isStaged ? 'Selected' : isNow ? 'Wearing now' : `Swap ${whoName}`}</button>
              ${b3d}
            </div>
          </div>`;
        }).join('')}</div>`
      : `<p class="note">No ${whoName} looks match “${esc(state.lookQ)}”.${state.genLoading ? ' Loading full NPC look list…' : ''}</p>`;

    const moreHtml = list.length > shown.length
      ? `<div class="vc-npc-more"><button type="button" class="btn small" data-act="npc-look-more">Show more (${list.length - shown.length} remaining)</button></div>`
      : '';

    const bothHint = draft.lucia && draft.jason
      ? `<div class="vc-cl-both-note">Both <strong>Lucia</strong> and <strong>Jason</strong> have swaps staged — click <strong>Save edits</strong> to apply both to this save!</div>`
      : `<p class="note"><strong>How it works:</strong> Writes the NPC’s look, worn outfit, and render cache into <code>PlayerAppearance</code> (female <code>fr1</code> on Lucia, male <code>mr1</code> on Jason) while keeping <code>PlayerPed</code> vanilla. You can swap <strong>both Lucia and Jason</strong> on the same save — pick ${whoName}’s look here, then click ${otherName} above! <strong>In-game tip:</strong> if you swapped Lucia, load the save as Jason and switch to Lucia (or vice versa); if it doesn’t appear on the first load, load the save a second time.</p>`;

    return `<div class="vc-cl-wrap">
      ${dualHtml}
      ${bothHint}
      ${stagedBar}
      <div class="vc-npc-catalog">
        <div class="vc-npc-toolbar">
          <div class="vc-npc-cats" role="tablist" aria-label="${whoName} look filters">
            ${filters.map(([id, lbl, n]) => `<button type="button" class="chip-btn${flt === id ? ' is-on' : ''}" data-act="npc-look-filter" data-filter="${id}" aria-pressed="${flt === id}">${esc(lbl)} <span class="vc-npc-cnt">${n}</span></button>`).join('')}
          </div>
          <div class="vc-npc-search-wrap">
            <input type="search" class="vc-npc-search" data-npc-look-search placeholder="Search ${all.length.toLocaleString()} ${whoName} looks (e.g. ${who === 'jason' ? 'Cal, Dre’Quan, Hulk' : 'Vicki, Mandy, Valentina'})…" value="${esc(state.lookQ)}" autocomplete="off">
            <span class="vc-npc-showing">${shown.length} of ${list.length}</span>
          </div>
        </div>
        ${cardsHtml}
        ${moreHtml}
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
      ${renderLooksSection({charLooks, charLooksDraft, can3d, ic})}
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
    loadCatalog,
    loadLookPresets,
    updateCustomInput,
    render,
    PAGE_STEP,
  };
})();
