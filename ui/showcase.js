// Vice Custom - Community Showcase & Creator Codes UI (GNU GPL v3; see LICENSE).
// Browse custom outfits (VO-XXXX-XXXX) and modded vehicles (VV-XXXX-XXXX), look up Creator Codes
// (VC-XXXX-XXXX), publish directly from the Outfit Editor or Garage, and import into the active save.
(function (window, document) {
  'use strict';

  const CODE_RE = /^(VO|VV|VA|VC)-?([A-Za-z0-9]{4})-?([A-Za-z0-9]{4})$/i;
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));

  let hooks = {
    api: null,
    toast: null,
    hasSave: () => false,
    onImportOutfit: null,
    onImportVehicle: null,
    onImportAvatar: null,
  };

  let dlg = null;
  let dlgFrom = null;
  let pubDlg = null;
  let pubFrom = null;

  const ST = {
    tab: 'browse',       // 'browse' | 'lookup' | 'creator'
    kind: 'all',         // 'all' | 'outfit' | 'vehicle'
    character: '',       // '' | 'lucia' | 'jason'
    sort: 'trending',
    q: '',
    page: 1,
    pages: 1,
    total: 0,
    loading: false,
    error: '',
    items: [],
    lookupCode: '',
    lookupLoading: false,
    lookupError: '',
    lookupResult: null,  // {type: 'share'|'creator', item?, creator?, items?}
    me: null,            // {registered, creatorCode, displayName, bio, url, showcaseUrl}
    myItems: [],
    myLoading: false,
    myMsg: '',
  };

  const PUB = {
    open: false,
    kind: 'outfit',
    payload: '',
    character: '',
    title: '',
    description: '',
    tags: '',
    creatorName: '',
    meta: {},
    thumb: '',
    studioThumb: '',
    customThumb: '',
    thumbMode: 'studio', // 'studio' | 'custom'
    useThumb: true,
    isSensitive: false,
    busy: false,
    error: '',
    result: null,        // published response {item, creator, duplicate}
  };

  function normalizeCode(raw) {
    const clean = String(raw || '').trim().replace(/[^A-Za-z0-9-]/g, '');
    const m = CODE_RE.exec(clean);
    if (!m) return null;
    return `${m[1].toUpperCase()}-${m[2].toUpperCase()}-${m[3].toUpperCase()}`;
  }

  function isShortCode(raw) {
    return !!normalizeCode(raw);
  }

  async function req(url, body) {
    if (hooks.api) return hooks.api(url, body);
    const opt = body !== undefined
      ? {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)}
      : {method: 'GET'};
    const r = await fetch(url, opt);
    return r.json();
  }

  function toast(msg, kind) {
    if (hooks.toast) hooks.toast(msg, kind);
  }

  async function copyText(text, msg) {
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(text);
        toast(msg || `Copied ${text}`, 'ok');
        return true;
      }
    } catch {}
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.setAttribute('readonly', '');
    ta.className = 'vh';
    document.body.appendChild(ta);
    ta.select();
    let ok = false;
    try { ok = document.execCommand('copy'); } catch {}
    ta.remove();
    toast(ok ? (msg || `Copied ${text}`) : 'Could not copy automatically.', ok ? 'ok' : 'error');
    return ok;
  }

  function captureCanvasThumb(canvas) {
    if (!canvas || typeof canvas.toDataURL !== 'function' || !canvas.width || !canvas.height) return '';
    try {
      const maxDim = 512;
      const scale = Math.min(1, maxDim / Math.max(canvas.width, canvas.height));
      const w = Math.max(64, Math.round(canvas.width * scale));
      const h = Math.max(64, Math.round(canvas.height * scale));
      const out = document.createElement('canvas');
      out.width = w;
      out.height = h;
      const ctx = out.getContext('2d');
      ctx.fillStyle = '#090d1e';
      ctx.fillRect(0, 0, w, h);
      ctx.drawImage(canvas, 0, 0, w, h);
      // Reject blank / single-color WebGL frames so GTA VI Explorer or local vehicle art is used instead
      try {
        const px = ctx.getImageData(0, 0, w, h).data;
        let minR = 255, maxR = 0, minG = 255, maxG = 0, minB = 255, maxB = 0;
        const stepX = Math.max(1, Math.floor(w / 12));
        const stepY = Math.max(1, Math.floor(h / 12));
        for (let y = stepY; y < h - stepY; y += stepY) {
          for (let x = stepX; x < w - stepX; x += stepX) {
            const i = (y * w + x) * 4;
            const r = px[i], g = px[i + 1], b = px[i + 2];
            if (r < minR) minR = r; if (r > maxR) maxR = r;
            if (g < minG) minG = g; if (g > maxG) maxG = g;
            if (b < minB) minB = b; if (b > maxB) maxB = b;
          }
        }
        if (Math.max(maxR - minR, maxG - minG, maxB - minB) < 12) return '';
      } catch {}
      let data = out.toDataURL('image/webp', 0.82);
      if (!data.startsWith('data:image/webp') || data.length > 210000) {
        data = out.toDataURL('image/jpeg', 0.80);
      }
      return data.length <= 240000 ? data : '';
    } catch {
      return '';
    }
  }

  function captureImageSrcThumb(src) {
    return new Promise(resolve => {
      if (!src) return resolve('');
      const img = new Image();
      img.onload = () => {
        try {
          const maxDim = 512;
          const scale = Math.min(1, maxDim / Math.max(img.naturalWidth || 320, img.naturalHeight || 180));
          const w = Math.max(64, Math.round((img.naturalWidth || 320) * scale));
          const h = Math.max(64, Math.round((img.naturalHeight || 180) * scale));
          const cv = document.createElement('canvas');
          cv.width = w;
          cv.height = h;
          const ctx = cv.getContext('2d');
          ctx.fillStyle = '#090d1e';
          ctx.fillRect(0, 0, w, h);
          ctx.drawImage(img, 0, 0, w, h);
          let data = cv.toDataURL('image/webp', 0.82);
          if (!data.startsWith('data:image/webp')) data = cv.toDataURL('image/jpeg', 0.82);
          resolve(data.length <= 240000 ? data : '');
        } catch {
          resolve('');
        }
      };
      img.onerror = () => resolve('');
      img.src = src;
    });
  }

  async function loadMe() {
    try {
      const r = await req('/api/showcase/me');
      if (r && typeof r === 'object') ST.me = r;
    } catch {}
    return ST.me;
  }

  async function loadBrowse(page = 1) {
    ST.loading = true;
    ST.error = '';
    ST.page = page;
    renderDialog();
    const qs = new URLSearchParams({
      kind: ST.kind,
      character: ST.character,
      q: ST.q,
      sort: ST.sort,
      page: String(page),
      limit: '18',
    });
    try {
      const r = await req('/api/showcase/browse?' + qs.toString());
      if (r?.ok) {
        ST.items = Array.isArray(r.items) ? r.items : [];
        ST.total = Number(r.total || 0);
        ST.pages = Number(r.pages || 1);
      } else {
        ST.error = r?.error || 'Could not load Community Showcase right now.';
      }
    } catch (e) {
      ST.error = e?.message || 'Could not reach vicecustom.net Showcase.';
    } finally {
      ST.loading = false;
      renderDialog();
    }
  }

  async function runLookup(rawCode) {
    const norm = normalizeCode(rawCode);
    ST.lookupCode = norm || String(rawCode || '').trim().toUpperCase();
    ST.lookupError = '';
    ST.lookupResult = null;
    if (!norm) {
      ST.lookupError = 'Enter a code like VO-XXXX-XXXX (outfit), VV-XXXX-XXXX (modded car), VA-XXXX-XXXX (character/avatar), or VC-XXXX-XXXX (creator).';
      renderDialog();
      return;
    }
    ST.lookupLoading = true;
    renderDialog();
    try {
      const r = await req('/api/showcase/lookup?code=' + encodeURIComponent(norm));
      if (r?.ok) {
        ST.lookupResult = r;
      } else {
        ST.lookupError = r?.error || `No creation or creator found for ${norm}.`;
      }
    } catch {
      ST.lookupError = 'Could not reach vicecustom.net Showcase.';
    } finally {
      ST.lookupLoading = false;
      renderDialog();
    }
  }

  async function loadMyUploads() {
    await loadMe();
    ST.myItems = [];
    if (!ST.me?.registered || !ST.me?.creatorCode) {
      renderDialog();
      return;
    }
    ST.myLoading = true;
    renderDialog();
    try {
      const r = await req('/api/showcase/lookup?code=' + encodeURIComponent(ST.me.creatorCode));
      if (r?.ok && Array.isArray(r.items)) {
        ST.myItems = r.items;
      }
    } catch {}
    ST.myLoading = false;
    renderDialog();
  }

  async function importItem(item) {
    if (!item || !item.payload) {
      toast('This creation has no payload to import.', 'error');
      return;
    }
    if (!hooks.hasSave()) {
      toast('Open or load a save first, then click Import into Save.', 'error');
      return;
    }
    // Count download cleanly in background
    req('/api/showcase/lookup?count=1&code=' + encodeURIComponent(item.share_code)).catch(() => {});
    closeDialog();
    if (item.kind === 'outfit' && hooks.onImportOutfit) {
      await hooks.onImportOutfit(item);
    } else if (item.kind === 'vehicle' && hooks.onImportVehicle) {
      await hooks.onImportVehicle(item);
    } else if (item.kind === 'avatar' && hooks.onImportAvatar) {
      await hooks.onImportAvatar(item);
    }
  }

  function renderCard(item, opts = {}) {
    const isCar = item.kind === 'vehicle';
    const isAvatar = item.kind === 'avatar';
    const meta = item.meta || {};
    const char = item.character || '';
    const badge = isCar ? 'Modded Car'
      : isAvatar ? (char === 'jason' ? 'Jason Avatar' : 'Lucia Avatar')
      : (char === 'jason' ? 'Jason Outfit' : 'Lucia Outfit');
    const badgeCls = isCar ? 'is-car' : isAvatar ? 'is-avatar' : (char === 'jason' ? 'is-jason' : 'is-lucia');
    const sub = isCar
      ? [meta.model_label || meta.model || 'Custom Vehicle', meta.plate ? `Plate ${meta.plate}` : ''].filter(Boolean).join(' · ')
      : isAvatar
        ? [meta.npc_name || (char === 'jason' ? 'Jason' : 'Lucia'), meta.slider_count ? `${meta.slider_count} sliders` : '', meta.piece_count ? `${meta.piece_count} pieces` : ''].filter(Boolean).join(' · ')
        : `${Number(meta.piece_count || 0)} ${Number(meta.piece_count || 0) === 1 ? 'piece' : 'pieces'}`;
    const sensAttr = item.is_sensitive ? ' data-vc-sensitive="1"' : '';
    const em = item.explorer_media || {};
    const isExplorer = item.thumb_source === 'explorer' || (item.thumb_url && item.thumb_url.startsWith('https://six.mics.dev/'));
    let imgHtml = '';
    if (!isCar && item.thumb_source === 'explorer' && (em.explorer_char_url || (Array.isArray(em.garments) && em.garments.length))) {
      const pieces = Array.isArray(em.garments) ? em.garments.slice(0, 4) : [];
      imgHtml = `<div class="vc-sc-mlook ${badgeCls}${pieces.length ? ' has-pieces' : ''}">
        ${em.explorer_char_url ? `<div class="vc-sc-mlook-char"><img src="${esc(em.explorer_char_url)}"${sensAttr} alt="${esc(item.title)}" referrerpolicy="no-referrer" loading="lazy" decoding="async"></div>` : ''}
        ${pieces.length ? `<div class="vc-sc-mlook-grid">${pieces.map(p => `<div class="vc-sc-mlook-tile"><img src="${esc(p.url)}"${sensAttr} alt="${esc(p.name || 'Outfit piece')}" referrerpolicy="no-referrer" loading="lazy" decoding="async"></div>`).join('')}</div>` : ''}
      </div>`;
    } else if (item.thumb_url) {
      imgHtml = `<img src="${esc(item.thumb_url)}" class="${isExplorer ? 'is-explorer' : ''}"${sensAttr}${isExplorer ? ' referrerpolicy="no-referrer"' : ''} alt="${esc(item.title)}" loading="lazy" decoding="async">`;
    } else {
      imgHtml = `<div class="vc-sc-ph ${badgeCls}"><span>${esc(badge)}</span><small>${esc(sub)}</small></div>`;
    }
    const canSave = hooks.hasSave();
    const creator = item.creator || {};
    const tags = Array.isArray(item.tags) ? item.tags.slice(0, 4) : [];

    return `<article class="vc-sc-mcard" data-sc-code="${esc(item.share_code)}">
      <div class="vc-sc-mcard-media">${imgHtml}<span class="vc-sc-mbadge ${badgeCls}">${esc(badge)}</span></div>
      <div class="vc-sc-mcard-body">
        <div class="vc-sc-mcard-title" title="${esc(item.title)}">${esc(item.title)}</div>
        <div class="vc-sc-mcard-meta">
          ${!opts.hideCreator && creator.creator_code ? `<button type="button" class="link vc-sc-clink" data-sc-act="creator-view" data-code="${esc(creator.creator_code)}">${esc(creator.display_name || creator.creator_code)}</button><span>·</span>` : ''}
          <span>${esc(sub)}</span>
        </div>
        ${tags.length ? `<div class="vc-sc-mtags">${tags.map(t => `<span class="vc-sc-mtag">#${esc(t)}</span>`).join('')}</div>` : ''}
        <div class="vc-sc-mcode-row">
          <code class="vc-sc-mcode">${esc(item.share_code)}</code>
          <button type="button" class="btn small quiet" data-sc-act="copy-code" data-code="${esc(item.share_code)}">Copy</button>
          <button type="button" class="btn small quiet vc-sc-mlike${item.liked ? ' is-liked' : ''}" data-sc-act="like" data-code="${esc(item.share_code)}" title="Like">&#9829; <span>${Number(item.likes || 0)}</span></button>
        </div>
        <div class="vc-sc-macts">
          <button type="button" class="btn small primary" data-sc-act="import" data-code="${esc(item.share_code)}" ${canSave ? '' : 'title="Load a save first to import"'}>Import into save</button>
          ${opts.mine ? `<button type="button" class="btn small quiet danger" data-sc-act="delete" data-code="${esc(item.share_code)}">Delete</button>` : ''}
        </div>
      </div>
    </article>`;
  }

  function findItemByCode(code) {
    const all = [
      ...ST.items,
      ...ST.myItems,
      ...(ST.lookupResult?.item ? [ST.lookupResult.item] : []),
      ...(Array.isArray(ST.lookupResult?.items) ? ST.lookupResult.items : []),
    ];
    return all.find(x => x && x.share_code === code) || null;
  }

  function renderDialog() {
    if (!dlg) return;
    const body = dlg.querySelector('.vc-sc-dlg-body');
    if (!body) return;
    const tabBtn = (id, label) => `<button type="button" class="vc-sc-tab${ST.tab === id ? ' is-on' : ''}" data-sc-act="tab" data-tab="${id}">${esc(label)}</button>`;
    const meCode = ST.me?.registered ? `<span class="vc-sc-mybadge" title="Your Creator Code">${esc(ST.me.creatorCode)}</span>` : '';

    let content = '';
    if (ST.tab === 'browse') {
      const fPill = (k, ch, lbl) => {
        const on = ST.kind === k && ST.character === ch;
        return `<button type="button" class="btn small ${on ? 'primary' : 'quiet'}" data-sc-act="filter" data-kind="${k}" data-char="${ch}">${esc(lbl)}</button>`;
      };
      content = `<div class="vc-sc-bar">
          <form class="vc-sc-search" data-sc-form="browse">
            <input type="search" class="in" name="q" value="${esc(ST.q)}" placeholder="Search outfits, modded cars, tags, creators, or paste VO-/VV-/VC- code..." autocomplete="off">
            <select class="in vc-sc-sort" data-sc-sort>
              <option value="trending"${ST.sort === 'trending' ? ' selected' : ''}>Trending</option>
              <option value="newest"${ST.sort === 'newest' ? ' selected' : ''}>Newest</option>
              <option value="downloads"${ST.sort === 'downloads' ? ' selected' : ''}>Most Imported</option>
              <option value="likes"${ST.sort === 'likes' ? ' selected' : ''}>Most Liked</option>
            </select>
            <button type="submit" class="btn small primary">Search</button>
          </form>
          <div class="vc-sc-fpills">${fPill('all', '', 'All')}${fPill('avatar', '', 'Characters & Avatars')}${fPill('outfit', 'lucia', 'Lucia Outfits')}${fPill('outfit', 'jason', 'Jason Outfits')}${fPill('vehicle', '', 'Modded Cars')}</div>
        </div>
        ${ST.error ? `<div class="callout danger">${esc(ST.error)}</div>` : ''}
        ${ST.loading ? '<p class="note">Loading Community Showcase...</p>'
          : ST.items.length ? `<div class="vc-sc-mgrid">${ST.items.map(it => renderCard(it)).join('')}</div>
              ${ST.pages > 1 ? `<div class="vc-sc-mpager">
                <button type="button" class="btn small quiet" data-sc-act="page" data-page="${ST.page - 1}" ${ST.page <= 1 ? 'disabled' : ''}>Previous</button>
                <span>Page ${ST.page} of ${ST.pages} (${ST.total} creations)</span>
                <button type="button" class="btn small quiet" data-sc-act="page" data-page="${ST.page + 1}" ${ST.page >= ST.pages ? 'disabled' : ''}>Next</button>
              </div>` : ''}`
          : `<div class="empty"><p>No outfits or cars match yet. Share an outfit from the Outfit Editor or a modded car from your Garage to be the first.</p></div>`}`;
    } else if (ST.tab === 'lookup') {
      let resHtml = '';
      if (ST.lookupLoading) {
        resHtml = '<p class="note">Looking up code on vicecustom.net...</p>';
      } else if (ST.lookupError) {
        resHtml = `<div class="callout danger">${esc(ST.lookupError)}</div>`;
      } else if (ST.lookupResult?.type === 'share' && ST.lookupResult.item) {
        resHtml = `<div class="vc-sc-single">${renderCard(ST.lookupResult.item)}</div>`;
      } else if (ST.lookupResult?.type === 'creator' && ST.lookupResult.creator) {
        const c = ST.lookupResult.creator;
        const items = ST.lookupResult.items || [];
        resHtml = `<div class="vc-sc-cboutique">
          <div class="vc-sc-cb-head">
            <div>
              <h4>${esc(c.display_name)}</h4>
              ${c.bio ? `<p class="note">${esc(c.bio)}</p>` : ''}
              <div class="vc-sc-cb-meta">
                <code class="vc-sc-mcode">${esc(c.creator_code)}</code>
                <span>${Number(c.outfit_count || 0)} outfits</span>
                <span>·</span>
                <span>${Number(c.vehicle_count || 0)} modded cars</span>
                <span>·</span>
                <span>${Number(c.total_downloads || 0)} imports</span>
              </div>
            </div>
            <button type="button" class="btn small quiet" data-sc-act="copy-code" data-code="${esc(c.creator_code)}">Copy Creator Code</button>
          </div>
          ${items.length ? `<div class="vc-sc-mgrid">${items.map(it => renderCard(it, {hideCreator: true})).join('')}</div>`
            : '<p class="note">This creator has not shared any designs yet.</p>'}
        </div>`;
      }
      content = `<div class="vc-sc-lookup-box">
          <p class="note">Enter a Creator Code (<code>VC-XXXX-XXXX</code>) to browse all of a creator's designs, or a single Outfit (<code>VO-XXXX-XXXX</code>), Vehicle (<code>VV-XXXX-XXXX</code>), or Character/Avatar (<code>VA-XXXX-XXXX</code>) code.</p>
          <form class="vc-sc-search" data-sc-form="lookup">
            <input type="text" class="in" name="code" value="${esc(ST.lookupCode)}" placeholder="VO-, VV-, VA-, or VC-XXXX-XXXX" autocomplete="off" spellcheck="false" autocapitalize="characters">
            <button type="submit" class="btn small primary">Look Up Code</button>
          </form>
        </div>
        ${resHtml}`;
    } else if (ST.tab === 'creator') {
      const me = ST.me || {};
      content = `<div class="vc-sc-me-panel">
          ${me.registered ? `<div class="vc-sc-me-card">
              <div>
                <div class="vc-sc-me-lbl">Your Creator Code</div>
                <div class="vc-sc-me-code">${esc(me.creatorCode)}</div>
                <p class="note">Share this code so friends can browse all your outfits and modded vehicles in Vice Custom or on <a href="${esc(me.url)}" target="_blank" rel="noopener">vicecustom.net</a>.</p>
              </div>
              <div class="row">
                <button type="button" class="btn small primary" data-sc-act="copy-code" data-code="${esc(me.creatorCode)}">Copy Creator Code</button>
                <button type="button" class="btn small quiet" data-sc-act="copy-code" data-code="${esc(me.url)}">Copy Profile Link</button>
              </div>
            </div>` : `<div class="callout info"><p>Claim your permanent Creator Code (<code>VC-XXXX-XXXX</code>) with no account or password. Your private edit token is stored safely on this computer in <code>config.json</code>.</p></div>`}
          <form class="vc-sc-profile-form" data-sc-form="profile">
            <label><span>Creator Display Name</span><input type="text" class="in" name="display_name" maxlength="40" required value="${esc(me.displayName || '')}" placeholder="e.g. ViceStylist"></label>
            <label><span>Short Bio (optional)</span><input type="text" class="in" name="bio" maxlength="200" value="${esc(me.bio || '')}" placeholder="Custom Lucia fits & widebody Vice City builds"></label>
            <div class="row"><button type="submit" class="btn small primary">${me.registered ? 'Update Creator Profile' : 'Claim My Creator Code (VC-...)'}</button></div>
            ${ST.myMsg ? `<p class="note">${esc(ST.myMsg)}</p>` : ''}
          </form>
          ${me.registered ? `<div class="vc-sc-my-uploads">
            <h4>Your Published Outfits &amp; Modded Cars (${ST.myItems.length})</h4>
            ${ST.myLoading ? '<p class="note">Loading your uploads...</p>'
              : ST.myItems.length ? `<div class="vc-sc-mgrid">${ST.myItems.map(it => renderCard(it, {mine: true, hideCreator: true})).join('')}</div>`
              : '<p class="note">You have not published any creations yet. Open an outfit in the Outfit Editor or a parked car in Garage -> Share &amp; import and pick <strong>Publish to Showcase</strong>.</p>'}
          </div>` : ''}
        </div>`;
    }

    body.innerHTML = `<div class="vc-sc-dlg-top">
        <div>
          <h3>Community Showcase ${meCode}</h3>
          <p class="note">Creator Codes (<code>VC-</code>), Outfits (<code>VO-</code>), Characters/Avatars (<code>VA-</code>), and Modded Cars (<code>VV-</code>) from <a href="https://vicecustom.net/showcase" target="_blank" rel="noopener">vicecustom.net/showcase</a>.</p>
        </div>
        <button type="button" class="btn small quiet" data-sc-act="close" aria-label="Close Showcase">Close</button>
      </div>
      <div class="vc-sc-tabs" role="tablist">
        ${tabBtn('browse', 'Browse Showcase')}
        ${tabBtn('lookup', 'Enter Code (VO / VV / VA / VC)')}
        ${tabBtn('creator', ST.me?.registered ? 'My Creator ID' : 'Get Creator Code')}
      </div>
      <div class="vc-sc-content">${content}</div>`;
  }

  function ensureDialog() {
    if (dlg) return dlg;
    dlg = document.createElement('div');
    dlg.className = 'vc-sc-overlay';
    dlg.setAttribute('role', 'dialog');
    dlg.setAttribute('aria-modal', 'true');
    dlg.setAttribute('aria-label', 'Community Showcase');
    dlg.setAttribute('data-no-i18n', '');
    dlg.innerHTML = '<div class="vc-sc-dlg-body"></div>';
    dlg.addEventListener('click', async (ev) => {
      if (ev.target === dlg) { closeDialog(); return; }
      const b = ev.target.closest('[data-sc-act]');
      if (!b) return;
      const a = b.dataset.scAct;
      if (a === 'close') { closeDialog(); return; }
      if (a === 'tab') {
        ST.tab = b.dataset.tab;
        renderDialog();
        if (ST.tab === 'browse' && !ST.items.length && !ST.loading) loadBrowse(1);
        if (ST.tab === 'creator') loadMyUploads();
        return;
      }
      if (a === 'filter') {
        ST.kind = b.dataset.kind || 'all';
        ST.character = b.dataset.char || '';
        loadBrowse(1);
        return;
      }
      if (a === 'page') {
        const p = Number(b.dataset.page) || 1;
        if (p >= 1 && p <= ST.pages) loadBrowse(p);
        return;
      }
      if (a === 'copy-code') {
        copyText(b.dataset.code || '');
        return;
      }
      if (a === 'creator-view') {
        ST.tab = 'lookup';
        runLookup(b.dataset.code || '');
        return;
      }
      if (a === 'like') {
        const code = b.dataset.code || '';
        if (!code || b.disabled) return;
        b.disabled = true;
        try {
          const r = await req('/api/showcase/like', {code});
          if (r?.ok) {
            const item = findItemByCode(code);
            if (item) { item.likes = r.likes; item.liked = r.liked; }
            renderDialog();
          } else {
            toast(r?.error || 'Could not like right now.', 'error');
          }
        } catch {
          toast('Network error liking creation.', 'error');
        } finally {
          b.disabled = false;
        }
        return;
      }
      if (a === 'import') {
        const code = b.dataset.code || '';
        const item = findItemByCode(code);
        if (item) await importItem(item);
        return;
      }
      if (a === 'delete') {
        const code = b.dataset.code || '';
        if (!code || !window.confirm(`Remove ${code} from the public Showcase?`)) return;
        const r = await req('/api/showcase/delete', {code});
        if (r?.ok) {
          toast(`Deleted ${code} from Showcase.`, 'ok');
          ST.myItems = ST.myItems.filter(x => x.share_code !== code);
          ST.items = ST.items.filter(x => x.share_code !== code);
          renderDialog();
        } else {
          toast(r?.error || 'Could not delete creation.', 'error');
        }
      }
    });
    dlg.addEventListener('change', (ev) => {
      if (ev.target.matches('[data-sc-sort]')) {
        ST.sort = ev.target.value;
        loadBrowse(1);
      }
    });
    dlg.addEventListener('submit', async (ev) => {
      const f = ev.target.closest('[data-sc-form]');
      if (!f) return;
      ev.preventDefault();
      const kind = f.dataset.scForm;
      if (kind === 'browse') {
        const q = (f.querySelector('[name="q"]')?.value || '').trim();
        if (isShortCode(q)) {
          ST.tab = 'lookup';
          runLookup(q);
        } else {
          ST.q = q;
          loadBrowse(1);
        }
      } else if (kind === 'lookup') {
        runLookup(f.querySelector('[name="code"]')?.value || '');
      } else if (kind === 'profile') {
        const dn = (f.querySelector('[name="display_name"]')?.value || '').trim();
        const bio = (f.querySelector('[name="bio"]')?.value || '').trim();
        if (!dn) { ST.myMsg = 'Enter a display name first.'; renderDialog(); return; }
        ST.myMsg = 'Saving Creator profile...';
        renderDialog();
        try {
          const r = await req('/api/showcase/profile', {display_name: dn, bio});
          if (r?.ok) {
            ST.me = r.me || ST.me;
            ST.myMsg = r.is_new ? `Creator Code claimed: ${ST.me.creatorCode}!` : 'Creator profile updated.';
            toast(ST.myMsg, 'ok');
            loadMyUploads();
          } else {
            ST.myMsg = r?.error || 'Could not save Creator profile.';
            renderDialog();
          }
        } catch {
          ST.myMsg = 'Network error saving profile.';
          renderDialog();
        }
      }
    });
    document.body.appendChild(dlg);
    return dlg;
  }

  function closeDialog() {
    if (dlg) { dlg.remove(); dlg = null; }
    if (dlgFrom && typeof dlgFrom.focus === 'function') {
      try { dlgFrom.focus({preventScroll: true}); } catch {}
    }
    dlgFrom = null;
  }

  async function open(trigger, opts = {}) {
    dlgFrom = trigger || document.activeElement;
    ST.tab = opts.tab || (opts.code ? 'lookup' : 'browse');
    ensureDialog();
    renderDialog();
    await loadMe();
    if (opts.code) {
      await runLookup(opts.code);
    } else if (ST.tab === 'creator') {
      await loadMyUploads();
    } else {
      await loadBrowse(1);
    }
  }

  // Re-encode a user-uploaded screenshot (PS5/Xbox/PC photo) cleanly into <= 340 KB WebP/JPEG
  function readFileToThumb(file) {
    return new Promise(resolve => {
      if (!file || !/^image\/(png|jpeg|webp)$/i.test(file.type || '')) return resolve('');
      const reader = new FileReader();
      reader.onload = () => {
        const img = new Image();
        img.onload = () => {
          try {
            const maxDim = 800;
            const scale = Math.min(1, maxDim / Math.max(img.naturalWidth || 800, img.naturalHeight || 450));
            const w = Math.max(64, Math.round((img.naturalWidth || 800) * scale));
            const h = Math.max(64, Math.round((img.naturalHeight || 450) * scale));
            const cv = document.createElement('canvas');
            cv.width = w; cv.height = h;
            const ctx = cv.getContext('2d');
            ctx.fillStyle = '#090d1e';
            ctx.fillRect(0, 0, w, h);
            ctx.drawImage(img, 0, 0, w, h);
            let data = cv.toDataURL('image/webp', 0.84);
            if (!data.startsWith('data:image/webp') || data.length > 360000) data = cv.toDataURL('image/jpeg', 0.82);
            if (data.length > 380000) data = cv.toDataURL('image/jpeg', 0.70);
            resolve(data.length <= 390000 ? data : '');
          } catch { resolve(''); }
        };
        img.onerror = () => resolve('');
        img.src = String(reader.result || '');
      };
      reader.onerror = () => resolve('');
      reader.readAsDataURL(file);
    });
  }

  // ---- Publish Online Modal (VO- / VV- / VA- short code minting + Studio Snapshot / Custom Photo) ----
  function renderPublishDialog() {
    if (!pubDlg) return;
    const body = pubDlg.querySelector('.vc-sc-pub-body');
    if (!body) return;
    const isCar = PUB.kind === 'vehicle';
    const isAvatar = PUB.kind === 'avatar';
    const kindPrefix = isCar ? 'VV-' : isAvatar ? 'VA-' : 'VO-';
    const kindTitle = isCar ? 'Modded Car' : isAvatar ? 'Character / Avatar' : 'Custom Outfit';
    const activeThumb = PUB.thumbMode === 'custom' && PUB.customThumb ? PUB.customThumb : (PUB.studioThumb || PUB.customThumb || '');

    if (PUB.result?.item) {
      const it = PUB.result.item;
      const cr = it.creator || {};
      const labelTxt = isCar ? 'GTA 6 Modded Car' : isAvatar ? `${it.character === 'jason' ? 'Jason' : 'Lucia'} GTA 6 Character / Avatar` : `${it.character === 'jason' ? 'Jason' : 'Lucia'} GTA 6 Outfit`;
      const discordPost = `**${it.title}** (${labelTxt})\nShare Code: \`${it.share_code}\`\nCreator Code: \`${cr.creator_code || ''}\`\nImport in Vice Custom or preview: ${it.url}`;
      body.innerHTML = `<div class="vc-sc-dlg-top">
          <div>
            <h3>${PUB.result.duplicate ? 'Already Published on Showcase!' : 'Published to Community Showcase!'}</h3>
            <p class="note">Anyone can now import this ${kindTitle.toLowerCase()} in Vice Custom using your short code.</p>
          </div>
          <button type="button" class="btn small quiet" data-pub-act="close">Close</button>
        </div>
        <div class="vc-sc-share-card">
          ${it.thumb_url ? `<img class="vc-sc-share-thumb" src="${esc(it.thumb_url)}" alt="${esc(it.title)}">` : ''}
          <div class="vc-sc-share-codes">
            <div><span>${esc(kindTitle)} Code</span><strong class="vc-sc-bigcode">${esc(it.share_code)}</strong></div>
            ${cr.creator_code ? `<div><span>Your Creator Code (${esc(cr.display_name || '')})</span><strong class="vc-sc-bigcode is-cyan">${esc(cr.creator_code)}</strong></div>` : ''}
          </div>
          <div class="row">
            <button type="button" class="btn primary" data-pub-act="copy-code" data-val="${esc(it.share_code)}">Copy Share Code</button>
            <button type="button" class="btn" data-pub-act="copy-discord" data-val="${esc(discordPost)}">Copy Discord Post</button>
            <a class="btn quiet" href="${esc(it.url)}" target="_blank" rel="noopener">View on vicecustom.net</a>
          </div>
        </div>`;
      return;
    }

    body.innerHTML = `<div class="vc-sc-dlg-top">
        <div>
          <h3>Publish ${esc(kindTitle)} to Showcase</h3>
          <p class="note">Get a short <code>${kindPrefix}XXXX-XXXX</code> share code and your permanent <code>VC-XXXX-XXXX</code> Creator Code on vicecustom.net.</p>
        </div>
        <button type="button" class="btn small quiet" data-pub-act="close">Cancel</button>
      </div>
      ${PUB.error ? `<div class="callout danger">${esc(PUB.error)}</div>` : ''}
      <form class="vc-sc-pub-form" data-pub-form>
        <div class="vc-sc-pub-prev">
          ${activeThumb ? `<img src="${esc(activeThumb)}" alt="Preview snapshot"${PUB.isSensitive ? ' data-vc-sensitive="1"' : ''}>` : '<p class="note">Upload an in-game PS5/Xbox screenshot or use the Studio snapshot below.</p>'}
          <div class="vc-sc-upload-row">
            ${PUB.studioThumb && PUB.customThumb ? `<button type="button" class="btn small ${PUB.thumbMode === 'studio' ? 'primary' : 'quiet'}" data-pub-act="thumb-mode" data-mode="studio">Studio Render</button><button type="button" class="btn small ${PUB.thumbMode === 'custom' ? 'primary' : 'quiet'}" data-pub-act="thumb-mode" data-mode="custom">Custom Photo</button>` : ''}
            <label class="btn small quiet vc-sc-file-lbl"><input type="file" accept="image/png,image/jpeg,image/webp" data-pub-file><span>${PUB.customThumb ? 'Change custom screenshot' : 'Upload PS5 / Xbox screenshot'}</span></label>
            ${activeThumb ? `<label class="toggle"><input type="checkbox" name="use_thumb" ${PUB.useThumb ? 'checked' : ''}><span class="track" aria-hidden="true"></span> Include image</label>` : ''}
          </div>
        </div>
        <label><span>Title *</span><input type="text" class="in" name="title" maxlength="80" required value="${esc(PUB.title)}" placeholder="${isCar ? 'e.g. Midnight Neon Tempesta' : isAvatar ? 'e.g. Trailer Mud Park Lucia' : 'e.g. Vice Beach Streetwear'}"></label>
        <label><span>Your Creator Name</span><input type="text" class="in" name="creator_name" maxlength="40" required value="${esc(PUB.creatorName)}" placeholder="e.g. LeonidaStylist"></label>
        <label><span>Tags (comma-separated, up to 6)</span><input type="text" class="in" name="tags" maxlength="140" value="${esc(PUB.tags)}" placeholder="${isCar ? 'jdm, neon, drift, widebody' : isAvatar ? 'npcswap, sliders, vice-city, custom' : 'streetwear, vice-city, night, casual'}"></label>
        <label><span>Description (optional)</span><textarea class="in" name="description" rows="2" maxlength="280" placeholder="Quick note about this build...">${esc(PUB.description)}</textarea></label>
        <label class="toggle"><input type="checkbox" name="is_sensitive" ${PUB.isSensitive ? 'checked' : ''}><span class="track" aria-hidden="true"></span> Blur preview image by default for Streamer Mode (swimwear / revealing outfits)</label>
        <div class="row">
          <button type="submit" class="btn primary" ${PUB.busy ? 'disabled' : ''}>${PUB.busy ? 'Publishing...' : `Publish & Get ${kindPrefix} Code`}</button>
          <button type="button" class="btn quiet" data-pub-act="close" ${PUB.busy ? 'disabled' : ''}>Cancel</button>
        </div>
      </form>`;
  }

  function closePublishDialog() {
    if (pubDlg) { pubDlg.remove(); pubDlg = null; }
    if (pubFrom && typeof pubFrom.focus === 'function') {
      try { pubFrom.focus({preventScroll: true}); } catch {}
    }
    pubFrom = null;
  }

  async function openPublish(opts, trigger) {
    pubFrom = trigger || document.activeElement;
    await loadMe();
    let thumb = (typeof opts.thumbDataUrl === 'string' && opts.thumbDataUrl.startsWith('data:image/')) ? opts.thumbDataUrl : '';
    if (!thumb && opts.thumbCanvas) thumb = captureCanvasThumb(opts.thumbCanvas);
    if (!thumb && opts.thumbImgSrc) thumb = await captureImageSrcThumb(opts.thumbImgSrc);

    const normalizedKind = opts.kind === 'vehicle' ? 'vehicle' : opts.kind === 'avatar' ? 'avatar' : 'outfit';
    Object.assign(PUB, {
      open: true,
      kind: normalizedKind,
      payload: String(opts.payload || ''),
      character: String(opts.character || ''),
      title: String(opts.defaultTitle || '').slice(0, 80),
      description: '',
      tags: String(opts.defaultTags || ''),
      creatorName: ST.me?.displayName || 'Leonida Creator',
      meta: opts.meta || {},
      thumb,
      studioThumb: thumb,
      customThumb: '',
      thumbMode: 'studio',
      useThumb: !!thumb,
      isSensitive: !!opts.isSensitive,
      busy: false,
      error: '',
      result: null,
    });

    if (pubDlg) pubDlg.remove();
    pubDlg = document.createElement('div');
    pubDlg.className = 'vc-sc-overlay';
    pubDlg.setAttribute('role', 'dialog');
    pubDlg.setAttribute('aria-modal', 'true');
    pubDlg.setAttribute('aria-label', 'Publish to Showcase');
    pubDlg.setAttribute('data-no-i18n', '');
    pubDlg.innerHTML = '<div class="vc-sc-pub-body"></div>';
    pubDlg.addEventListener('click', (ev) => {
      if (ev.target === pubDlg && !PUB.busy) { closePublishDialog(); return; }
      const b = ev.target.closest('[data-pub-act]');
      if (!b) return;
      const a = b.dataset.pubAct;
      if (a === 'close') closePublishDialog();
      else if (a === 'copy-code') copyText(b.dataset.val || '', 'Share code copied!');
      else if (a === 'copy-discord') copyText(b.dataset.val || '', 'Discord share post copied!');
      else if (a === 'thumb-mode') {
        PUB.thumbMode = b.dataset.mode === 'custom' ? 'custom' : 'studio';
        PUB.thumb = PUB.thumbMode === 'custom' ? (PUB.customThumb || PUB.studioThumb) : (PUB.studioThumb || PUB.customThumb);
        renderPublishDialog();
      }
    });
    pubDlg.addEventListener('change', async (ev) => {
      const inp = ev.target.closest('[data-pub-file]');
      if (!inp || !inp.files?.[0]) return;
      const encoded = await readFileToThumb(inp.files[0]);
      if (!encoded) {
        PUB.error = 'Please choose a valid PNG, JPG, or WebP screenshot.';
      } else {
        PUB.error = '';
        PUB.customThumb = encoded;
        PUB.thumb = encoded;
        PUB.thumbMode = 'custom';
        PUB.useThumb = true;
      }
      renderPublishDialog();
    });
    pubDlg.addEventListener('submit', async (ev) => {
      const f = ev.target.closest('[data-pub-form]');
      if (!f || PUB.busy) return;
      ev.preventDefault();
      PUB.title = (f.querySelector('[name="title"]')?.value || '').trim();
      PUB.creatorName = (f.querySelector('[name="creator_name"]')?.value || '').trim() || 'Leonida Creator';
      PUB.tags = (f.querySelector('[name="tags"]')?.value || '').trim();
      PUB.description = (f.querySelector('[name="description"]')?.value || '').trim();
      PUB.useThumb = f.querySelector('[name="use_thumb"]')?.checked ?? true;
      PUB.isSensitive = !!f.querySelector('[name="is_sensitive"]')?.checked;
      const chosenThumb = PUB.thumbMode === 'custom' && PUB.customThumb ? PUB.customThumb : (PUB.studioThumb || PUB.customThumb || '');
      if (PUB.title.length < 2) {
        PUB.error = 'Please enter a title (at least 2 characters).';
        renderPublishDialog();
        return;
      }
      PUB.busy = true;
      PUB.error = '';
      renderPublishDialog();
      try {
        const r = await req('/api/showcase/publish', {
          kind: PUB.kind,
          title: PUB.title,
          description: PUB.description,
          tags: PUB.tags,
          creator_name: PUB.creatorName,
          payload: PUB.payload,
          meta: PUB.meta,
          thumb: PUB.useThumb ? chosenThumb : '',
          is_sensitive: PUB.isSensitive,
        });
        if (r?.ok && r.item) {
          if (r.me) ST.me = r.me;
          PUB.result = r;
          toast(`Published! Share code: ${r.item.share_code}`, 'ok');
        } else {
          PUB.error = r?.error || 'Could not publish right now.';
        }
      } catch {
        PUB.error = 'Could not reach vicecustom.net Showcase.';
      } finally {
        PUB.busy = false;
        renderPublishDialog();
      }
    });
    document.body.appendChild(pubDlg);
    renderPublishDialog();
    pubDlg.querySelector('[name="title"]')?.focus({preventScroll: true});
  }

  document.addEventListener('keydown', (ev) => {
    if (ev.key !== 'Escape') return;
    if (pubDlg && !PUB.busy) { closePublishDialog(); ev.stopPropagation(); }
    else if (dlg) { closeDialog(); ev.stopPropagation(); }
  });

  window.VCShowcase = {
    bind(nextHooks) { hooks = {...hooks, ...(nextHooks || {})}; },
    open,
    openPublish,
    isShortCode,
    normalizeCode,
    lookupRaw: (code, count = false) => req(`/api/showcase/lookup?code=${encodeURIComponent(code)}${count ? '&count=1' : ''}`),
  };
})(window, document);
