// Vice Custom - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// Built on Save Garage by NotHGM and LeonidaLabsSE wardrobe data/assets by Boyley1996.
// Phase 3: Vice Custom Looks Studio — Wearing Now, NPC Clothes (all colours), NPC Eyes,
// Hair Colours, Skin Tones, and NPC Tattoos, backed by https://vicecustom.net/assets/wardrobe/.
(function () {
  'use strict';

  const CDN = 'https://vicecustom.net/assets/wardrobe';
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const nf = new Intl.NumberFormat();

  const ST = {
    view: 'wearing', // wearing | clothes | eyes | hair | tones | tattoos
    slot: '',        // NPC clothes slot filter
    q: '',
    toneGroup: '',
    limit: 80,
    catalog: null,
    clothes: null,
    clothesKey: '',
    sections: {},
    wearing: {},
    loading: {},
    live: {lucia: {eyeUrl: null, tattoos: [], skinRgb: null, hairRgb: null}, jason: {eyeUrl: null, tattoos: [], skinRgb: null, hairRgb: null}},
    hostApi: null,
  };

  function apiGet(url) {
    return fetch(url, {headers: {'Accept': 'application/json'}}).then(r => {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    });
  }

  function redraw() {
    ST.hostApi?.redraw?.();
  }

  function ensureCatalog() {
    if (ST.catalog || ST.loading.catalog) return;
    ST.loading.catalog = true;
    apiGet('/api/wardrobe/vc-catalog').then(d => { ST.catalog = d; }).catch(() => {}).finally(() => { ST.loading.catalog = false; redraw(); });
  }

  function ensureWearing(file) {
    if (!file || ST.wearing[file] || ST.loading['w:' + file]) return;
    ST.loading['w:' + file] = true;
    apiGet('/api/wardrobe/vc-wearing?slot=' + encodeURIComponent(file))
      .then(d => { ST.wearing[file] = d; })
      .catch(() => { ST.wearing[file] = {characters: {}}; })
      .finally(() => { ST.loading['w:' + file] = false; redraw(); });
  }

  function ensureSection(name) {
    if (ST.sections[name] || ST.loading['s:' + name]) return;
    ST.loading['s:' + name] = true;
    apiGet('/api/wardrobe/vc-section?name=' + encodeURIComponent(name))
      .then(d => { ST.sections[name] = d; })
      .catch(() => { ST.sections[name] = null; })
      .finally(() => { ST.loading['s:' + name] = false; redraw(); });
  }

  function ensureClothes(who) {
    const body = who === 'jason' ? 'male' : 'female';
    const key = `${body}|${ST.slot}|${ST.q}|${ST.limit}`;
    if (ST.clothesKey === key && ST.clothes) return;
    if (ST.loading['c:' + key]) return;
    ST.loading['c:' + key] = true;
    const qs = new URLSearchParams({body, limit: String(ST.limit)});
    if (ST.slot) qs.set('slot', ST.slot);
    if (ST.q.trim()) qs.set('q', ST.q.trim());
    apiGet('/api/wardrobe/vc-clothes?' + qs.toString())
      .then(d => { ST.clothes = d; ST.clothesKey = key; })
      .catch(() => {})
      .finally(() => { ST.loading['c:' + key] = false; redraw(); });
  }

  // Stage or unstage a custom look hash through Vice Custom's native draftOf(file).charLooks[who].custom pipeline
  function customList(file, who) {
    const d = ST.hostApi?.draftOf?.(file);
    return d?.charLooks?.[who]?.custom || [];
  }

  function isStaged(file, who, hash, state) {
    const h = String(hash || '').toLowerCase();
    const st = String(state || '').toLowerCase();
    return customList(file, who).some(x => String(x.hash || '').toLowerCase() === h && (!st || !x.state || String(x.state).toLowerCase() === st));
  }

  function togglePiece(file, who, {part = 'piece', hash, state = ''}) {
    const d = ST.hostApi?.draftOf?.(file);
    if (!d || !hash) return;
    d.charLooks ||= {};
    d.charLooks[who] ||= {};
    const list = Array.isArray(d.charLooks[who].custom) ? [...d.charLooks[who].custom] : [];
    const h = String(hash).toLowerCase();
    const st = state && state !== '44e21c90' ? String(state).toLowerCase() : '';
    const idx = list.findIndex(x => String(x.hash || '').toLowerCase() === h && String(x.state || '').toLowerCase() === st);
    if (idx >= 0) {
      list.splice(idx, 1);
    } else {
      const entry = {part, hash: h, anyway: true};
      if (st) entry.state = st;
      list.push(entry);
    }
    if (list.length) d.charLooks[who].custom = list;
    else {
      delete d.charLooks[who].custom;
      if (!Object.keys(d.charLooks[who]).length) delete d.charLooks[who];
      if (!Object.keys(d.charLooks).length) delete d.charLooks;
    }
    ST.hostApi?.commitDraft?.();
  }

  function renderWearing(file, who) {
    ensureWearing(file);
    const data = ST.wearing[file];
    if (!data) return '<p class="note">Reading currently worn pieces from this save…</p>';
    const c = data.characters?.[who];
    if (!c) return '<p class="note">No equipped look data found for this character in this save.</p>';
    const worn = c.worn || [], body = c.bodyKits || [], tats = c.tattoos || [];
    const chip = x => `<li class="vcl-wear-item"><strong data-no-i18n>${esc(x.name || ('0x' + x.hash.toUpperCase()))}</strong>
      <span class="vcl-wear-meta" data-no-i18n><code>${esc(x.hash)}</code>${x.state && x.state !== '44e21c90' ? ` · state <code>${esc(x.state)}</code>` : ''}${x.slot ? ` · ${esc(x.slot)}` : ''}</span></li>`;
    return `<div class="vcl-wearing">
      <div class="vcl-wear-kpis">
        <div class="vcl-kpi"><b data-no-i18n>${nf.format(worn.length)}</b><span>Worn clothing &amp; accessories</span></div>
        <div class="vcl-kpi"><b data-no-i18n>${nf.format(body.length)}</b><span>Bare-body / skin kits</span></div>
        <div class="vcl-kpi"><b data-no-i18n>${nf.format(tats.length)}</b><span>Active tattoos</span></div>
      </div>
      <h4>Equipped clothing &amp; accessories (${nf.format(worn.length)})</h4>
      ${worn.length ? `<ul class="vcl-wear-list">${worn.map(chip).join('')}</ul>` : '<p class="note">No clothing items detected in the worn record.</p>'}
      ${tats.length ? `<h4>Active tattoos (${nf.format(tats.length)})</h4><ul class="vcl-wear-list">${tats.map(t => `<li class="vcl-wear-item"><strong data-no-i18n>${esc(t.label || t.name || t.id)}</strong><span class="vcl-wear-meta" data-no-i18n>${esc(t.zone || '')}</span></li>`).join('')}</ul>` : ''}
      ${body.length ? `<details class="wd3-fold"><summary>Bare-body &amp; skin kits (${nf.format(body.length)}) — protected when stripping clothes</summary><ul class="vcl-wear-list">${body.map(chip).join('')}</ul></details>` : ''}
    </div>`;
  }

  function renderClothes(file, who) {
    ensureClothes(who);
    const d = ST.clothes;
    const slots = [['', 'All'], ['tops', 'Tops'], ['bottoms', 'Bottoms'], ['full', 'Full body'], ['under', 'Underwear & swim'], ['feet', 'Shoes'], ['acc', 'Accessories'], ['hair', 'Hair'], ['other', 'Other']];
    const pills = slots.map(([k, l]) => `<button type="button" class="ga-pill small${ST.slot === k ? ' is-on' : ''}" data-vcl-slot="${k}">${esc(l)}</button>`).join('');
    if (!d) return `<div class="vcl-bar">${pills}</div><p class="note">Loading NPC clothes catalog…</p>`;
    const cards = (d.entries || []).map(e => {
      const on = isStaged(file, who, e.hash, e.state);
      const label = e.name || ('0x' + e.hash.toUpperCase());
      return `<li class="vcl-card${on ? ' is-on' : ''}">
        <div class="vcl-card-top"><strong data-no-i18n>${esc(label)}</strong><span class="vcl-tag">${esc(e.slot || 'piece')}</span></div>
        <div class="vcl-card-meta" data-no-i18n><code>${esc(e.hash)}</code>${e.state && e.state !== '44e21c90' ? ` · <code>${esc(e.state)}</code>` : ''}</div>
        <button type="button" class="btn small${on ? ' is-on' : ' primary'}" data-vcl-put="piece" data-hash="${esc(e.hash)}" data-state="${esc(e.state || '')}">${on ? 'Picked (Undo)' : 'Equip'}</button>
      </li>`;
    }).join('');
    return `<div class="vcl-tools">
        <input type="search" class="in" data-vcl-q value="${esc(ST.q)}" placeholder="Search 4,802 NPC clothes by name, hash, or colour state…" autocomplete="off" spellcheck="false">
      </div>
      <div class="vcl-bar">${pills}</div>
      <p class="note" data-no-i18n>${nf.format(d.total || 0)} NPC garments match (${who === 'jason' ? 'Jason / male' : 'Lucia / female'}).</p>
      ${cards ? `<ul class="vcl-grid">${cards}</ul>` : '<p class="note">No NPC garments match this filter.</p>'}
      ${(d.total || 0) > (d.entries || []).length ? `<button type="button" class="btn small" data-vcl-more>Show more (${nf.format((d.total || 0) - (d.entries || []).length)} left)</button>` : ''}`;
  }

  function renderEyes(file, who) {
    ensureSection('eyes');
    const raw = ST.sections.eyes;
    if (!raw) return '<p class="note">Loading 1,033 NPC eye colours…</p>';
    const wantG = who === 'jason' ? 'm' : 'f';
    const q = ST.q.trim().toLowerCase();
    const list = Object.entries(raw)
      .filter(([h, v]) => (!v.g || v.g === wantG) && (!q || `${v.c || ''} ${h} ${(v.s || []).join(' ')}`.toLowerCase().includes(q)));
    const shown = list.slice(0, ST.limit);
    const cards = shown.map(([h, v]) => {
      const on = isStaged(file, who, h, '');
      const img = v.t ? `<img class="vcl-eye-img" src="${CDN}/eyes/${esc(v.t)}.webp" alt="" loading="lazy" decoding="async">` : '';
      return `<li class="vcl-card vcl-eye-card${on ? ' is-on' : ''}">
        <div class="vcl-eye-head">${img}<div><strong data-no-i18n>${esc(v.c || ('Eye 0x' + h.toUpperCase()))}</strong><div class="vcl-card-meta" data-no-i18n><code>${esc(h)}</code></div></div></div>
        <button type="button" class="btn small${on ? ' is-on' : ' primary'}" data-vcl-put="piece" data-hash="${esc(h)}" data-live-eye="${v.t ? esc(`${CDN}/eyes/${v.t}.webp`) : ''}">${on ? 'Picked (Undo)' : 'Apply eyes'}</button>
      </li>`;
    }).join('');
    return `<div class="vcl-tools"><input type="search" class="in" data-vcl-q value="${esc(ST.q)}" placeholder="Search NPC eyes (e.g. demon, green, blue, hazel, amber)…" autocomplete="off" spellcheck="false"></div>
      <p class="note" data-no-i18n>${nf.format(list.length)} NPC eye colours available (textures hosted on vicecustom.net).</p>
      <ul class="vcl-grid">${cards}</ul>
      ${list.length > shown.length ? `<button type="button" class="btn small" data-vcl-more>Show more (${nf.format(list.length - shown.length)} left)</button>` : ''}`;
  }

  function renderHairColours(file, who) {
    ensureSection('hairColours');
    const raw = ST.sections.hairColours;
    if (!raw) return '<p class="note">Loading 314 NPC hair colours…</p>';
    const q = ST.q.trim().toLowerCase();
    const list = (raw.colours || []).filter(c => !q || `${c.n || ''} ${c.colour || ''} ${(c.who || []).join(' ')} ${c.id || ''}`.toLowerCase().includes(q));
    const shown = list.slice(0, ST.limit);
    const cards = shown.map(c => {
      const h = (c.kits && c.kits[0]) || c.id;
      const on = isStaged(file, who, h, '');
      const bg = c.grad || c.rgb || '#666';
      return `<li class="vcl-card${on ? ' is-on' : ''}">
        <div class="vcl-swatch-row"><span class="vcl-swatch" style="background:${esc(bg)}"></span><div><strong data-no-i18n>${esc(c.n || c.colour || h)}</strong><div class="vcl-card-meta" data-no-i18n><code>${esc(h)}</code></div></div></div>
        <button type="button" class="btn small${on ? ' is-on' : ' primary'}" data-vcl-put="piece" data-hash="${esc(h)}" data-live-hair="${esc(c.rgb || '')}">${on ? 'Picked (Undo)' : 'Apply colour'}</button>
      </li>`;
    }).join('');
    return `<div class="vcl-tools"><input type="search" class="in" data-vcl-q value="${esc(ST.q)}" placeholder="Search hair colours (blonde, violet, silver, crimson, character name)…" autocomplete="off" spellcheck="false"></div>
      <p class="note" data-no-i18n>${nf.format(list.length)} NPC hair colour presets.</p>
      <ul class="vcl-grid">${cards}</ul>
      ${list.length > shown.length ? `<button type="button" class="btn small" data-vcl-more>Show more (${nf.format(list.length - shown.length)} left)</button>` : ''}`;
  }

  function renderSkinTones(file, who) {
    ensureSection('skinTones');
    const raw = ST.sections.skinTones;
    if (!raw) return '<p class="note">Loading 128 NPC skin tones…</p>';
    const groups = raw.groups || {};
    const pills = [['', 'All']].concat(Object.entries(groups)).map(([k, l]) =>
      `<button type="button" class="ga-pill small${ST.toneGroup === k ? ' is-on' : ''}" data-vcl-tgrp="${esc(k)}">${esc(l)}</button>`
    ).join('');
    const q = ST.q.trim().toLowerCase();
    const list = (raw.tones || []).filter(t =>
      (!ST.toneGroup || String(t.g) === ST.toneGroup) &&
      (!q || `${t.id} ${(t.who || []).join(' ')} ${groups[String(t.g)] || ''}`.toLowerCase().includes(q))
    );
    const shown = list.slice(0, ST.limit);
    const cards = shown.map(t => {
      const on = isStaged(file, who, t.id, '');
      const whoSample = (t.who || []).slice(0, 3).join(', ');
      return `<li class="vcl-card${on ? ' is-on' : ''}">
        <div class="vcl-swatch-row"><span class="vcl-swatch" style="background:${esc(t.rgb || '#c9a087')}"></span><div><strong data-no-i18n>${esc(groups[String(t.g)] || 'Skin tone')}</strong><div class="vcl-card-meta" data-no-i18n><code>${esc(t.id)}</code>${whoSample ? ` · ${esc(whoSample)}` : ''}</div></div></div>
        <button type="button" class="btn small${on ? ' is-on' : ' primary'}" data-vcl-put="piece" data-hash="${esc(t.id)}" data-live-skin="${esc(t.rgb || '')}">${on ? 'Picked (Undo)' : 'Apply tone'}</button>
      </li>`;
    }).join('');
    return `<div class="vcl-tools"><input type="search" class="in" data-vcl-q value="${esc(ST.q)}" placeholder="Search skin tones by character or hash…" autocomplete="off" spellcheck="false"></div>
      <div class="vcl-bar">${pills}</div>
      <p class="note" data-no-i18n>${nf.format(list.length)} NPC skin tones.</p>
      <ul class="vcl-grid">${cards}</ul>
      ${list.length > shown.length ? `<button type="button" class="btn small" data-vcl-more>Show more (${nf.format(list.length - shown.length)} left)</button>` : ''}`;
  }

  function renderNpcTattoos(file, who) {
    ensureSection('npcTattoos');
    const raw = ST.sections.npcTattoos;
    if (!raw) return '<p class="note">Loading NPC tattoos…</p>';
    const q = ST.q.trim().toLowerCase();
    const list = (raw[who] || []).filter(([h, npcs]) => !q || `${h} ${(npcs || []).join(' ')}`.toLowerCase().includes(q));
    const shown = list.slice(0, ST.limit);
    const cards = shown.map(([h, npcs]) => {
      const on = isStaged(file, who, h, '');
      return `<li class="vcl-card${on ? ' is-on' : ''}">
        <div class="vcl-card-top"><strong data-no-i18n>${esc((npcs && npcs[0]) || ('Tattoo 0x' + h.toUpperCase()))}</strong></div>
        <div class="vcl-card-meta" data-no-i18n><code>${esc(h)}</code>${npcs && npcs.length > 1 ? ` · +${npcs.length - 1} NPCs` : ''}</div>
        <button type="button" class="btn small${on ? ' is-on' : ' primary'}" data-vcl-put="piece" data-hash="${esc(h)}" data-live-tat="${esc(h)}">${on ? 'Picked (Undo)' : 'Apply tattoo'}</button>
      </li>`;
    }).join('');
    return `<div class="vcl-tools"><input type="search" class="in" data-vcl-q value="${esc(ST.q)}" placeholder="Search NPC tattoos by NPC name or hash…" autocomplete="off" spellcheck="false"></div>
      <p class="note" data-no-i18n>${nf.format(list.length)} NPC tattoos for ${who === 'jason' ? 'Jason' : 'Lucia'}.</p>
      <ul class="vcl-grid">${cards}</ul>
      ${list.length > shown.length ? `<button type="button" class="btn small" data-vcl-more>Show more (${nf.format(list.length - shown.length)} left)</button>` : ''}`;
  }

  function render(file, who, api) {
    ST.hostApi = api;
    ensureCatalog();
    const stagedCount = customList(file, who).length;
    const subTabs = [
      ['wearing', 'Wearing now'],
      ['clothes', 'NPC Clothes (4,802)'],
      ['eyes', 'NPC Eyes (1,033)'],
      ['hair', 'Hair Colours (314)'],
      ['tones', 'Skin Tones (128)'],
      ['tattoos', 'NPC Tattoos'],
    ];
    const nav = subTabs.map(([id, label]) =>
      `<button type="button" class="ga-pill small${ST.view === id ? ' is-on' : ''}" data-vcl-view="${id}" aria-pressed="${ST.view === id}">${esc(label)}</button>`
    ).join('');
    const body = ST.view === 'clothes' ? renderClothes(file, who)
      : ST.view === 'eyes' ? renderEyes(file, who)
      : ST.view === 'hair' ? renderHairColours(file, who)
      : ST.view === 'tones' ? renderSkinTones(file, who)
      : ST.view === 'tattoos' ? renderNpcTattoos(file, who)
      : renderWearing(file, who);
    return `<div class="group vcl-studio" data-vcl-file="${esc(file)}" data-vcl-who="${esc(who)}">
      <div class="section-head">
        <h3>Vice Custom Looks Studio</h3>
        <p>Inspect what ${who === 'jason' ? 'Jason' : 'Lucia'} is wearing right now, or equip NPC clothes (every colour state), NPC eyes, hair colours, skin tones, and NPC tattoos. Previews stream from <code>vicecustom.net</code> and edits write safely through Vice Custom’s draft pipeline.${stagedCount ? ` <b>${nf.format(stagedCount)} custom piece${stagedCount === 1 ? '' : 's'} staged.</b>` : ''}</p>
      </div>
      <div class="vcl-subnav" role="tablist" aria-label="Looks Studio sections">${nav}</div>
      <div class="vcl-body">${body}</div>
      <p class="note vcl-credit">Clothing &amp; looks catalogs powered by Save Garage (NotHGM) &amp; LeonidaLabsSE (Boyley1996) under GPL v3.</p>
    </div>`;
  }

  document.addEventListener('click', e => {
    const root = e.target.closest?.('.vcl-studio');
    if (!root) return;
    const file = root.dataset.vclFile, who = root.dataset.vclWho;
    const bView = e.target.closest?.('[data-vcl-view]');
    if (bView) { ST.view = bView.dataset.vclView; ST.q = ''; ST.limit = 80; redraw(); return; }
    const bSlot = e.target.closest?.('[data-vcl-slot]');
    if (bSlot) { ST.slot = bSlot.dataset.vclSlot; ST.limit = 80; redraw(); return; }
    const bTgrp = e.target.closest?.('[data-vcl-tgrp]');
    if (bTgrp) { ST.toneGroup = bTgrp.dataset.vclTgrp; ST.limit = 80; redraw(); return; }
    const bMore = e.target.closest?.('[data-vcl-more]');
    if (bMore) { ST.limit += 120; redraw(); return; }
    const bPut = e.target.closest?.('[data-vcl-put]');
    if (bPut) {
      const h = bPut.dataset.hash, wasOn = isStaged(file, who, h, bPut.dataset.state || '');
      togglePiece(file, who, {part: bPut.dataset.vclPut || 'piece', hash: h, state: bPut.dataset.state || ''});
      const lv = ST.live[who] || (ST.live[who] = {eyeUrl: null, tattoos: [], skinRgb: null, hairRgb: null});
      if ('liveEye' in bPut.dataset) lv.eyeUrl = wasOn ? null : (bPut.dataset.liveEye || null);
      if ('liveSkin' in bPut.dataset) lv.skinRgb = wasOn ? null : (bPut.dataset.liveSkin || null);
      if ('liveHair' in bPut.dataset) lv.hairRgb = wasOn ? null : (bPut.dataset.liveHair || null);
      if ('liveTat' in bPut.dataset) {
        const th = bPut.dataset.liveTat;
        lv.tattoos = wasOn ? lv.tattoos.filter(x => x !== th) : [...new Set([...lv.tattoos, th])];
      }
      ST.hostApi?.paintLive?.({who, ...lv});
      redraw();
    }
  });

  let qTimer = 0;
  document.addEventListener('input', e => {
    const el = e.target;
    if (!el?.matches?.('[data-vcl-q]')) return;
    ST.q = el.value;
    ST.limit = 80;
    clearTimeout(qTimer);
    qTimer = setTimeout(() => {
      const pos = el.selectionStart;
      redraw();
      const inp = document.querySelector('[data-vcl-q]');
      if (inp) { inp.focus({preventScroll: true}); if (pos != null) inp.setSelectionRange(pos, pos); }
    }, 220);
  });

  window.VCWardrobe = {render};
})();
