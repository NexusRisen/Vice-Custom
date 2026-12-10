// Vice Custom - Streamer Mode privacy controls (GNU GPL v3; see LICENSE).
// Blurs nude/undressed 3D character previews & swimwear/underwear thumbnails,
// and blurs/redacts PSN & Xbox IP addresses, account IDs, gamertags, XUIDs, and logs.
(function (window, document) {
  'use strict';

  const STORAGE_KEY = 'vc-streamer-mode';
  const DEF = {on: false, blurNude: true, blurIp: true};

  let cfg = loadLocal();
  let dlg = null;
  let dlgFrom = null;
  let apiCaller = null;
  let secretGetter = null;

  function norm(v) {
    if (typeof v === 'boolean') return {on: v, blurNude: true, blurIp: true};
    if (!v || typeof v !== 'object') return {...DEF};
    return {
      on: !!v.on,
      blurNude: v.blurNude !== false,
      blurIp: v.blurIp !== false,
    };
  }

  function loadLocal() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return {...DEF};
      if (raw === '1' || raw === 'true') return {on: true, blurNude: true, blurIp: true};
      if (raw === '0' || raw === 'false') return {...DEF};
      return norm(JSON.parse(raw));
    } catch {
      return {...DEF};
    }
  }

  function saveLocal(next) {
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(next)); } catch {}
  }

  function isOn() { return !!cfg.on; }
  function blurNude() { return !!(cfg.on && cfg.blurNude); }
  function blurIp() { return !!(cfg.on && cfg.blurIp); }

  function applyDom() {
    const b = document.body;
    if (b) {
      b.classList.toggle('vc-streamer-mode', isOn());
      b.classList.toggle('vc-streamer-nude', blurNude());
      b.classList.toggle('vc-streamer-ip', blurIp());
    }
    const pill = document.getElementById('streamer-pill');
    if (pill) {
      const on = isOn();
      pill.classList.toggle('is-on', on);
      pill.setAttribute('aria-pressed', String(on));
      pill.title = on
        ? 'Streamer Mode is ON (nude characters and PSN/Xbox IPs blurred). Click for settings.'
        : 'Streamer Mode is OFF. Click to blur nude characters and PSN/Xbox IP addresses.';
      const use = pill.querySelector('use');
      if (use) use.setAttribute('href', on ? '#i-eyeoff' : '#i-eye');
      const lbl = pill.querySelector('.mast-pill-label');
      if (lbl) lbl.textContent = on ? 'Streamer: ON' : 'Streamer Mode';
    }
    for (const cb of document.querySelectorAll('[data-vc-streamer-quick]')) {
      cb.checked = isOn();
    }
  }

  function emitChange() {
    applyDom();
    try {
      window.dispatchEvent(new CustomEvent('vc-streamer-change', {detail: {...cfg}}));
    } catch {}
  }

  function syncFromServer(serverVal) {
    if (serverVal == null) return;
    const next = norm(serverVal);
    const same = next.on === cfg.on && next.blurNude === cfg.blurNude && next.blurIp === cfg.blurIp;
    cfg = next;
    saveLocal(cfg);
    applyDom();
    if (!same) emitChange();
    if (dlg) renderDialog();
  }

  async function save(patch, customApi) {
    const next = norm({...cfg, ...(patch || {})});
    cfg = next;
    saveLocal(cfg);
    emitChange();
    if (dlg) renderDialog();
    const fn = customApi || apiCaller;
    if (typeof fn === 'function') {
      try {
        const res = await fn('/api/streamer/settings', next);
        if (res && typeof res === 'object') {
          cfg = norm(res);
          saveLocal(cfg);
          applyDom();
          if (dlg) renderDialog();
        }
      } catch {
        // Local persistence still protects the streamer immediately.
      }
    }
    return {...cfg};
  }

  // ---- Log & diagnostics IP/ID redaction ----
  const IPV4_RE = /\b(?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\b/g;
  const MAC_RE = /\b(?:[0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}\b/g;
  const IPV6_RE = /\b(?:[0-9a-fA-F]{1,4}:){1,7}:(?:[0-9a-fA-F]{1,4}(?::[0-9a-fA-F]{1,4})*)?(?:%[a-zA-Z0-9._-]+)?\b|\b(?:[0-9a-fA-F]{1,4}:){2,7}[0-9a-fA-F]{1,4}(?:%[a-zA-Z0-9._-]+)?\b/g;
  const WIN_USER_RE = /([A-Za-z]:\\Users\\)([^\\/:*?"<>|\r\n]+)/g;
  const UNIX_USER_RE = /(\/(?:Users|home)\/)([^/\s]+)/g;
  const PSN_ACCT_RE = /\b(account(?:_id|Id)?\s*[:=]\s*["']?)([0-9a-fA-F]{16})\b/gi;
  const CONSOLE_DIR_RE = /((?:consoles|ps5)[\\/])([0-9a-fA-F]{12})\b/gi;

  function escRe(s) {
    return String(s).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  }

  function redact(text, extraSecrets) {
    if (!blurIp() || text == null) return text == null ? '' : String(text);
    let out = String(text);
    out = out.replace(IPV4_RE, m => (m === '127.0.0.1' || m === '0.0.0.0' || m === '255.255.255.255') ? m : '[IP HIDDEN]');
    out = out.replace(MAC_RE, '[MAC HIDDEN]');
    out = out.replace(IPV6_RE, m => (m === '::1' || m === '::') ? m : '[IPv6 HIDDEN]');
    out = out.replace(WIN_USER_RE, '$1[USER]');
    out = out.replace(UNIX_USER_RE, '$1[USER]');
    out = out.replace(PSN_ACCT_RE, '$1[PSN ID HIDDEN]');
    out = out.replace(CONSOLE_DIR_RE, '$1[CONSOLE ID]');

    const secrets = [];
    if (typeof secretGetter === 'function') {
      try { secrets.push(...(secretGetter() || [])); } catch {}
    }
    if (Array.isArray(extraSecrets)) secrets.push(...extraSecrets);
    const seen = new Set();
    for (const raw of secrets) {
      const s = String(raw || '').trim();
      if (s.length < 3 || seen.has(s.toLowerCase())) continue;
      seen.add(s.toLowerCase());
      try {
        out = out.replace(new RegExp(escRe(s), 'gi'), '[HIDDEN]');
      } catch {}
    }
    return out;
  }

  // ---- Nude / undressed character detector for 3D previews ----
  const FULL_BODY_RE = /\b(dress|gown|jumpsuit|romper|overall|overalls|catsuit|bodysuit|wetsuit|uniform|coveralls|boiler\s*suit|tracksuit|hazmat|robe|kimono|flight\s*suit|onesie)\b/i;
  const UNDERWEAR_RE = /\b(bikini|bra|bralette|panties|panty|brief|briefs|boxer|boxers|thong|lingerie|underwear|undergarment|swimsuit|swimwear|swim\s*trunks|speedo|corset|bustier|g-string|garter|pasties|naked|nude|bare|topless)\b/i;
  const TOP_RE = /\b(shirt|t-?shirt|tee|top|jacket|hoodie|sweater|sweatshirt|vest|blouse|tank|polo|coat|blazer|cardigan|jersey|tunic|pullover|parka|windbreaker|flannel|henley|camisole|crop|bomber|trench|anorak|poncho|cape|sweater|turtleneck|button|crewneck)\b/i;
  const BOTTOM_RE = /\b(pants|pant|jeans|jean|shorts|short|skirt|trousers|trouser|joggers|jogger|leggings|legging|chinos|chino|cargo|sweatpants|slacks|culottes|capris|capri|kilt|trunks|sweats|denim|dungarees)\b/i;

  function isSensitiveItem(meta) {
    if (!meta) return false;
    const cat = String(meta.cat || '').toLowerCase();
    if (cat === 'underwear' || cat === 'under' || cat === 'swimwear') return true;
    const nm = String(meta.name || meta.n || '');
    return UNDERWEAR_RE.test(nm);
  }

  function isOutfitNude(who, ids, look, getMeta, opts) {
    const o = opts || {};
    // While bare base body is loading before clothes attach, keep blurred to avoid any flash
    if (o.loading) return true;
    // Full game look: assumed clothed unless explicitly named bare/underwear/swim
    if (look && !o.wearSingle) {
      return UNDERWEAR_RE.test(String(look));
    }
    const list = Array.isArray(ids) ? ids.filter(Boolean) : [];
    // Single garment preview "On Lucia" / "On Jason" renders the character's rest of body bare
    if (o.wearSingle) {
      if (!list.length) return true;
      const m = typeof getMeta === 'function' ? getMeta(list[0]) : null;
      const nm = String(m?.name || m?.n || o.title || '');
      if (isSensitiveItem(m)) return true;
      if (FULL_BODY_RE.test(nm) && !UNDERWEAR_RE.test(nm)) return false;
      return true;
    }
    if (!list.length) return true;
    let hasTop = false;
    let hasBottom = false;
    for (const id of list) {
      const m = typeof getMeta === 'function' ? getMeta(id) : null;
      if (!m) continue;
      if (isSensitiveItem(m)) continue;
      const cat = String(m.cat || '').toLowerCase();
      const nm = String(m.name || m.n || '');
      if (FULL_BODY_RE.test(nm)) { hasTop = true; hasBottom = true; break; }
      if (cat === 'tops' || TOP_RE.test(nm)) hasTop = true;
      if (cat === 'bottoms' || BOTTOM_RE.test(nm)) hasBottom = true;
    }
    return !(hasTop && hasBottom);
  }

  function shieldHtml(reason) {
    const sub = reason || 'Nude or undressed character preview hidden while Streamer Mode is active.';
    return `<div class="vc-nude-shield" data-no-i18n aria-live="polite">
      <div class="vc-nude-shield-box">
        <span class="vc-nude-shield-ic" aria-hidden="true"><svg class="icon"><use href="#i-eyeoff"/></svg></span>
        <strong>Hidden by Streamer Mode</strong>
        <span>${String(sub).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]))}</span>
        <button type="button" class="btn small quiet" data-act="streamer-open">Streamer Settings</button>
      </div>
    </div>`;
  }

  // ---- Settings Modal Dialog ----
  function dialogBody() {
    const on = isOn(), nude = cfg.blurNude, ip = cfg.blurIp;
    return `<div class="dialog-box vc-streamer-box" data-no-i18n>
      <div class="vc-st-head">
        <span class="vc-st-badge${on ? ' is-on' : ''}"><svg class="icon" aria-hidden="true"><use href="${on ? '#i-eyeoff' : '#i-eye'}"/></svg>${on ? 'Protected' : 'Off'}</span>
        <h2 id="vc-streamer-title" tabindex="-1" data-first>Streamer Mode</h2>
        <p class="detail" id="vc-streamer-lead">Stay safe while streaming or recording live. Toggle privacy protections on or off at any time.</p>
      </div>
      <div class="vc-st-master${on ? ' is-on' : ''}">
        <label class="toggle">
          <input type="checkbox" role="switch" data-vc-st="on" ${on ? 'checked' : ''}>
          <span class="track" aria-hidden="true"></span>
          <span class="vc-st-master-txt">
            <strong>Enable Streamer Mode</strong>
            <small>${on ? 'Privacy blur is active across Vice Custom.' : 'Select to blur nude characters and hide PSN/Xbox IP addresses.'}</small>
          </span>
        </label>
      </div>
      <div class="vc-st-opts${on ? '' : ' is-dim'}">
        <div class="vc-st-row">
          <label class="toggle small">
            <input type="checkbox" role="switch" data-vc-st="blurNude" ${nude ? 'checked' : ''} ${on ? '' : 'disabled'}>
            <span class="track" aria-hidden="true"></span>
            <span class="vc-st-opt-txt">
              <strong>Blur nude &amp; undressed characters</strong>
              <small>Automatically blurs bare or partially dressed 3D character previews in the Outfit Editor, Wardrobe, and Barber View in 3D, plus underwear and swimwear thumbnails.</small>
            </span>
          </label>
          <span class="vc-st-pill${on && nude ? ' is-on' : ''}">${on && nude ? 'Active' : 'Off'}</span>
        </div>
        <div class="vc-st-row">
          <label class="toggle small">
            <input type="checkbox" role="switch" data-vc-st="blurIp" ${ip ? 'checked' : ''} ${on ? '' : 'disabled'}>
            <span class="track" aria-hidden="true"></span>
            <span class="vc-st-opt-txt">
              <strong>Blur PSN &amp; Xbox IP addresses and IDs</strong>
              <small>Blurs PS5 LAN IP addresses, manual IP input, console names, PSN Account names and 16-hex Account IDs, Xbox Gamertags and XUIDs, GarlicSaves username, local user paths, and redacts IPs inside Show details logs.</small>
            </span>
          </label>
          <span class="vc-st-pill${on && ip ? ' is-on' : ''}">${on && ip ? 'Active' : 'Off'}</span>
        </div>
      </div>
      <div class="dialog-actions">
        <button class="btn primary" type="button" data-vc-st-close>Done</button>
      </div>
    </div>`;
  }

  function renderDialog() {
    if (!dlg) return;
    const focusKey = document.activeElement?.dataset?.vcSt;
    dlg.innerHTML = dialogBody();
    if (focusKey) dlg.querySelector(`[data-vc-st="${focusKey}"]`)?.focus({preventScroll: true});
  }

  function closeDialog() {
    dlg?.close();
  }

  function openDialog(fromEl, customApi) {
    if (customApi) apiCaller = customApi;
    if (dlg) { renderDialog(); return; }
    dlgFrom = fromEl || (document.activeElement !== document.body ? document.activeElement : null);
    const d = dlg = document.createElement('dialog');
    d.className = 'dialog vc-streamer-dlg';
    d.id = 'vc-streamer-dialog';
    d.setAttribute('aria-labelledby', 'vc-streamer-title');
    d.setAttribute('aria-describedby', 'vc-streamer-lead');
    d.innerHTML = dialogBody();
    d.addEventListener('close', () => {
      const back = dlgFrom;
      dlgFrom = null;
      dlg = null;
      d.remove();
      if (back?.isConnected) back.focus({preventScroll: true});
    });
    d.addEventListener('click', e => {
      if (e.target === d || e.target.closest?.('[data-vc-st-close]')) d.close();
    });
    d.addEventListener('change', e => {
      const inp = e.target.closest?.('[data-vc-st]');
      if (!inp) return;
      const k = inp.dataset.vcSt;
      save({[k]: inp.checked});
    });
    document.body.append(d);
    d.showModal();
    d.querySelector('[data-vc-st="on"]')?.focus({preventScroll: true});
  }

  function bind(opts) {
    if (opts?.api) apiCaller = opts.api;
    if (opts?.getSecrets) secretGetter = opts.getSecrets;
    applyDom();
  }

  // Apply saved preference immediately when DOM is ready (zero unblurred flash)
  if (document.body) applyDom();
  else document.addEventListener('DOMContentLoaded', applyDom, {once: true});

  window.VCStreamer = Object.freeze({
    get: () => ({...cfg}),
    isOn,
    blurNude,
    blurIp,
    syncFromServer,
    save,
    bind,
    redact,
    isSensitiveItem,
    isOutfitNude,
    shieldHtml,
    openDialog,
    closeDialog,
    applyDom,
  });
})(window, document);
