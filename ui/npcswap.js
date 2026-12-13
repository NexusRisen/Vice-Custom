/* Vice Custom - Copyright (C) 2026 NexusRisen - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
 * NPC / Player Model Swap UI module (Wardrobe & outfits -> NPC Swap).
 * Edits PlayerPed (0xe528fe31 -> $0x4e97df33, unsigned u32) and optionally ScriptInitialSpawn
 * (0xec2a7ce9 -> InitialSpawnSaveData -> LastPlayerCharacter $0x72f469e2, signed i32).
 */
(() => {
  'use strict';

  const SIX_BASE = 'https://six.mics.dev/explorer/assets/';
  const HEX_RE = /^(?:0x)?([0-9a-fA-F]{8})$/;
  const NAME_RE = /^[A-Za-z][A-Za-z0-9_]{1,79}$/;
  const BLOCKED = new Set(['cs_null', 'cs_kat_baby', 'cs_kats_kid', 'cs_baby', 'cs_kid', 'cs_child']);
  const PAGE_STEP = 60;

  const state = {
    catalog: null,
    byHash: new Map(),
    byName: new Map(),
    loading: false,
    failed: '',
    cat: 'all',
    sex: '',           // '' = follow the character being replaced, else 'f', 'm' or 'any'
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
        if (p.name) state.byName.set(p.name, p);
      }
    } catch (e) {
      state.failed = e?.code || 'request_failed';
    } finally {
      state.loading = false;
    }
    onDone?.();
    return state.catalog;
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

  // body frame -> sex: Lucia's is female (fr1), Jason's male (mr1); animals and creatures have none
  const sexOf = p => /^f/.test(p.body || '') ? 'f' : /^m/.test(p.body || '') ? 'm' : '';
  const targetOf = ns => state.keepCharacter || ns?.protagonist || 'lucia';
  const activeSex = ns => state.sex || (targetOf(ns) === 'jason' ? 'm' : 'f');
  const NO_SEX = new Set(['animal', 'creature']);
  let curNs = null;           // the save's NPC swap data of the render in progress (for filteredPeds)
  function sexOk(p) {
    const want = activeSex(curNs);
    if (want === 'any' || NO_SEX.has(p.category)) return true;
    const x = sexOf(p);
    return !x || x === want;  // a ped with no known body stays in both lists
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

  function render({slot, world, draftEdit, can3d, ic}) {
    const ns = world?.npcswap;
    curNs = ns || null;
    const pending = describeEdit(draftEdit);
    const T = s => s;

    if (!world) {
      return `<div class="group"><p class="note">Loading save player model data…</p></div>`;
    }
    if (!ns || ns.problem) {
      const msg = ns?.problem === 'npcswap_no_player'
        ? 'This save has a zeroed PlayerPed record (no active player spawned yet), so NPC Swap is unavailable for this slot.'
        : 'Could not read PlayerPed (0xe528fe31) from this save. Make sure the save is a valid GTA VI story save.';
      return `<div class="group"><div class="callout warn"><p>${esc(msg)}</p></div></div>`;
    }

    const curPed = ns.pedInfo || {id: ns.pedHash, hash: ns.pedUnsigned, name: '', label: 'Unknown Ped 0x' + ns.pedHash.toUpperCase(), category: 'custom', thumb: '', glb: ''};
    const curSpawn = ns.spawnInfo || (ns.spawnHash ? {id: ns.spawnHash, label: '0x' + ns.spawnHash.toUpperCase()} : null);
    const savedSwap = slot?.applied?.world?.npcswap;
    const isSavedMatch = !!(pending && savedSwap && JSON.stringify(savedSwap) === JSON.stringify(draftEdit));
    const activeTargetId = pending?.target?.id || ns.pedHash;
    const syncVal = draftEdit ? (draftEdit.restore ? true : draftEdit.syncSpawn !== false) : state.syncSpawn;
    const keepVal = (draftEdit && !draftEdit.restore && draftEdit.keepCharacter) || state.keepCharacter || ns.protagonist || 'lucia';

    const cur3dBtn = can3d && curPed.glb
      ? `<button type="button" class="btn small quiet" data-act="m3d" data-kind="ped" data-key="${esc(curPed.id)}" data-title="${esc(curPed.label)}" data-sub="${esc(curPed.name || ('0x' + curPed.id.toUpperCase()))}">${ic('eye')} View in 3D</button>`
      : '';

    const heroHtml = `<div class="vc-npc-hero">
      <div class="vc-npc-hero-main">
        ${avatarHtml(pending ? pending.target : curPed)}
        <div class="vc-npc-hero-info">
          <div class="vc-npc-hero-badges">
            <span class="vc-npc-pill ${ns.isVanilla ? 'is-vanilla' : 'is-swapped'}">${ns.isVanilla ? 'Vanilla Protagonist' : 'NPC Swapped'}</span>
            <span class="vc-npc-pill ${ns.synced ? 'is-ok' : 'is-warn'}">${ns.synced ? 'PlayerPed &amp; Spawn Synced' : 'PlayerPed Only'}</span>
            ${pending ? `<span class="vc-npc-pill ${isSavedMatch ? 'is-ok' : 'is-pending'}">${isSavedMatch ? 'Swap Saved' : 'Swap Staged'}</span>` : ''}
          </div>
          <h3 class="vc-npc-hero-title" data-no-i18n>${esc(pending ? `${curPed.label} → ${pending.target.label}` : curPed.label)}</h3>
          <div class="vc-npc-meta" data-no-i18n>
            <span><strong>PlayerPed (0xe528fe31):</strong> <code>0x${esc(ns.pedHash.toUpperCase())}</code>${curPed.name ? ` · <code>${esc(curPed.name)}</code>` : ''} (${esc(ns.pedUnsigned)})</span>
            ${ns.hasSpawn ? `<span><strong>LastPlayerCharacter (0xec2a7ce9):</strong> <code>0x${esc((ns.spawnHash || '').toUpperCase())}</code>${curSpawn?.name ? ` · <code>${esc(curSpawn.name)}</code>` : ''} (${esc(ns.spawnSigned)})</span>` : ''}
          </div>
        </div>
      </div>
      <div class="vc-npc-hero-acts">
        <button type="button" class="btn small" data-act="npc-restore" data-who="lucia"${!pending && ns.pedHash === 'd058819f' && ns.synced ? ' disabled' : ''}>Restore Lucia</button>
        <button type="button" class="btn small" data-act="npc-restore" data-who="jason"${!pending && ns.pedHash === '072b3ff4' && ns.synced ? ' disabled' : ''}>Restore Jason</button>
        ${cur3dBtn}
        ${pending ? `<button type="button" class="btn small quiet" data-act="npc-clear">Cancel swap</button>` : ''}
      </div>
    </div>`;

    const target = keepVal === 'jason' ? 'jason' : 'lucia';
    const sexNow = activeSex(ns);
    const targetHtml = `<div class="vc-npc-target">
      <div class="vc-npc-target-lbl">Who are you swapping?</div>
      <div class="vc-npc-seg" role="group" aria-label="Character to swap">
        <button type="button" class="vc-npc-seg-btn${target === 'lucia' ? ' is-on' : ''}" data-act="npc-target" data-who="lucia" aria-pressed="${target === 'lucia'}"><strong>Lucia</strong><small>Female peds</small></button>
        <button type="button" class="vc-npc-seg-btn${target === 'jason' ? ' is-on' : ''}" data-act="npc-target" data-who="jason" aria-pressed="${target === 'jason'}"><strong>Jason</strong><small>Male peds</small></button>
      </div>
      <div class="vc-npc-sex" role="group" aria-label="Body type filter">
        <span class="vc-npc-sex-lbl">Show:</span>
        ${[['f', 'Female'], ['m', 'Male'], ['any', 'Any body']].map(([k, l]) => `<button type="button" class="chip-btn${sexNow === k ? ' is-on' : ''}" data-act="npc-sex" data-sex="${k}" aria-pressed="${sexNow === k}">${l}</button>`).join('')}
      </div>
    </div>`;
    const modeHtml = `<div class="callout warn vc-npc-warn"><p><strong>Experimental — back up your save first.</strong> This changes the ped model the save loads in as. Nobody has shown the game accepting it, and it may stop the save from loading. Animals and creatures almost certainly will not work as the player. Use <em>Restore Lucia / Jason</em> to undo.</p></div>
      ${targetHtml}
      <details class="vc-npc-mode"><summary>Advanced: how the model is written</summary>
        <div class="vc-npc-mode-row">
          <label class="vc-npc-radio"><input type="radio" name="vc-npc-sync" value="1" data-npc-sync="1"${syncVal ? ' checked' : ''}><span><strong>Sync both PlayerPed &amp; LastPlayerCharacter</strong> (recommended — keeps both sections matched)</span></label>
          <label class="vc-npc-radio"><input type="radio" name="vc-npc-sync" value="0" data-npc-sync="0"${!syncVal ? ' checked' : ''}><span><strong>PlayerPed only</strong> (the script tracker stays as ${target === 'jason' ? 'Jason' : 'Lucia'})</span></label>
        </div>
        <p class="note">Edits only the player model hash in <code>PlayerPed</code> (<code>0xe528fe31</code>) and <code>ScriptInitialSpawn</code> (<code>0xec2a7ce9</code>). Wardrobe and stats stay untouched.</p>
      </details>`;

    const customRes = state.custom.trim() ? resolveLocal(state.custom) : null;
    const customHtml = `<div class="vc-npc-custom">
      <div class="vc-npc-custom-bar">
        <input type="text" class="vc-npc-input" data-npc-custom placeholder="Custom ped name or 8-hex hash (e.g. cs_mandy, crr_alligator_american_m_00, 0x13EE48C8)" value="${esc(state.custom)}" spellcheck="false" autocomplete="off">
        <button type="button" class="btn small primary" data-act="npc-apply-custom"${!customRes || customRes.error ? ' disabled' : ''}>Use custom model</button>
      </div>
      ${customHintHtml(state.custom)}
    </div>`;

    if (state.loading && !state.catalog) {
      return `<div class="group vc-npc-wrap">${heroHtml}${modeHtml}${customHtml}<p class="note">Loading verified GTA VI ped catalog…</p></div>`;
    }
    if (state.failed && !state.catalog) {
      return `<div class="group vc-npc-wrap">${heroHtml}${modeHtml}${customHtml}<div class="callout warn"><p>Couldn’t load the NPC catalog (${esc(state.failed)}). You can still enter any ped name or 8-hex hash above.</p></div></div>`;
    }

    const allPeds = state.catalog?.peds || [];
    const counts = {featured: 0, all: allPeds.filter(sexOk).length, protagonist: 0, story: 0, creature: 0, street: 0, animal: 0};
    for (const p of allPeds) {
      if (!sexOk(p)) continue;
      if (p.featured) counts.featured++;
      if (counts[p.category] !== undefined) counts[p.category]++;
    }
    const cats = [
      ['all', 'All', counts.all],
      ['featured', 'Featured', counts.featured],
      ['story', 'Story Cast', counts.story],
      ['street', 'Street & Mission', counts.street],
      ['animal', 'Animals (won’t work)', counts.animal],
      ['creature', 'Creatures', counts.creature],
    ];

    const list = filteredPeds();
    const shown = list.slice(0, state.limit);

    const cardsHtml = shown.length
      ? `<div class="vc-npc-grid">${shown.map(p => {
          const isStaged = pending?.target?.id === p.id;
          const isCur = !pending && ns.pedHash === p.id;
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
                  <span class="vc-npc-tag">${esc(catLabel(p.category))}</span>
                  ${p.body ? `<span class="vc-npc-tag is-soft">${esc(bodyLabel(p.body))}</span>` : ''}
                </div>
              </div>
            </div>
            <div class="vc-npc-card-acts">
              <button type="button" class="btn small${isStaged ? ' primary' : ''}" data-act="npc-pick" data-model="${esc(p.name || p.id)}">${isStaged ? 'Selected' : isCur ? 'Current' : 'Use as ' + (target === 'jason' ? 'Jason' : 'Lucia')}</button>
              ${b3d}
            </div>
          </div>`;
        }).join('')}</div>`
      : `<p class="note">No GTA VI ped models match “${esc(state.q)}”. Try clearing the filter or use the custom name / hash box above.</p>`;

    const moreHtml = list.length > shown.length
      ? `<div class="vc-npc-more"><button type="button" class="btn small" data-act="npc-more">Show more (${list.length - shown.length} remaining)</button></div>`
      : '';

    const catalogHtml = `<div class="vc-npc-catalog">
      <div class="vc-npc-toolbar">
        <div class="vc-npc-cats" role="tablist" aria-label="NPC categories">
          ${cats.map(([id, lbl, n]) => `<button type="button" class="chip-btn${state.cat === id ? ' is-on' : ''}" data-act="npc-cat" data-cat="${id}" aria-pressed="${state.cat === id}">${esc(lbl)} <span class="vc-npc-cnt">${n}</span></button>`).join('')}
        </div>
        <div class="vc-npc-search-wrap">
          <input type="search" class="vc-npc-search" data-npc-search placeholder="Search ${allPeds.length.toLocaleString()} GTA VI NPCs, animals, hashes…" value="${esc(state.q)}" autocomplete="off">
          <span class="vc-npc-showing">${shown.length} of ${list.length}</span>
        </div>
      </div>
      ${cardsHtml}
      ${moreHtml}
    </div>`;

    return `<div class="group vc-npc-wrap">${heroHtml}${modeHtml}${customHtml}${catalogHtml}</div>`;
  }

  window.VCNpcSwap = {
    state,
    sexOf,
    joaat,
    signed32,
    hex8,
    resolveLocal,
    describeEdit,
    loadCatalog,
    updateCustomInput,
    render,
    PAGE_STEP,
  };
})();
