// Vice Custom — 1-Click Re-Region & Account Transfer Modal (Retail PS5, PS5 JB, Xbox & PC)
// Exposes window.VCSaveTransfer = { open(slotInfo), readSfoInto(inputEl) }
(() => {
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const fmtSize = b => b >= 1048576 ? (b / 1048576).toFixed(2) + ' MB' : b >= 1024 ? (b / 1024).toFixed(1) + ' KB' : b + ' B';

  const ST = {
    mode: 'slot',      // 'slot' | 'standalone'
    slotFile: '',
    slotLabel: '',
    slotInner: '',
    tab: 'recent',     // 'recent' | 'upload'
    recent: [],
    selectedRecentId: '',
    uploadName: '',
    uploadB64: '',
    targetName: '',
    targetB64: '',
    accountOverride: '',
    downloadUrl: '',
    downloadName: '',
    preview: null,
    error: '',
    busy: false,
    doneMsg: '',
    el: null,
  };

  function fileToB64(file) {
    return new Promise((resolve, reject) => {
      const fr = new FileReader();
      fr.onload = () => {
        const res = String(fr.result || '');
        const idx = res.indexOf(',');
        resolve(idx >= 0 ? res.slice(idx + 1) : res);
      };
      fr.onerror = () => reject(new Error('Could not read file'));
      fr.readAsDataURL(file);
    });
  }

  async function apiPost(url, payload) {
    const r = await fetch(url, {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(payload || {}),
    });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || d.error || ('HTTP ' + r.status));
    return d;
  }

  function ensureModal() {
    if (ST.el && document.body.contains(ST.el)) return ST.el;
    const wrap = document.createElement('div');
    wrap.id = 'vc-transfer-modal';
    wrap.className = 'vc-tr-backdrop';
    wrap.setAttribute('role', 'dialog');
    wrap.setAttribute('aria-modal', 'true');
    wrap.setAttribute('aria-label', 'Re-Region & Account Transfer');
    wrap.addEventListener('click', (ev) => {
      if (ev.target === wrap && !ST.busy) close();
    });
    document.body.appendChild(wrap);
    ST.el = wrap;
    return wrap;
  }

  function close() {
    if (ST.el) ST.el.remove();
    ST.el = null;
  }

  async function loadRecentList() {
    try {
      const r = await fetch('/api/recent-saves');
      const d = await r.json();
      ST.recent = Array.isArray(d.entries) ? d.entries : [];
    } catch {
      ST.recent = [];
    }
  }

  async function inspectSource() {
    ST.preview = null;
    ST.error = '';
    ST.doneMsg = '';
    if (ST.tab === 'recent' && !ST.selectedRecentId) { render(); return; }
    if (ST.tab === 'upload' && !ST.uploadB64) { render(); return; }
    ST.busy = true;
    render();
    try {
      const payload = ST.tab === 'recent'
        ? {recentId: ST.selectedRecentId}
        : {name: ST.uploadName, b64: ST.uploadB64};
      ST.preview = await apiPost('/api/transfer/inspect', payload);
    } catch (e) {
      ST.error = e.message || 'Could not inspect source save.';
    } finally {
      ST.busy = false;
      render();
    }
  }

  async function applyTransfer() {
    if (ST.busy || !ST.preview) return;
    if (ST.mode === 'standalone') {
      if (!ST.targetB64) { ST.error = 'Choose a target encrypted PS5 save (sdimg_*) first.'; render(); return; }
      ST.busy = true;
      ST.error = '';
      ST.doneMsg = '';
      ST.downloadUrl = '';
      render();
      try {
        const payload = {
          targetName: ST.targetName,
          targetB64: ST.targetB64,
          accountId: ST.accountOverride.trim(),
          ...(ST.tab === 'recent'
            ? {recentId: ST.selectedRecentId}
            : {sourceName: ST.uploadName, sourceB64: ST.uploadB64}),
        };
        const res = await apiPost('/api/transfer/standalone', payload);
        ST.downloadUrl = res.downloadUrl || '';
        ST.downloadName = res.filename || ST.targetName;
        ST.doneMsg = `Ready! Replaced & re-signed ${ST.downloadName} for account ${res.account} (${fmtSize(res.size)}).`;
      } catch (e) {
        ST.error = e.message || 'Standalone replace failed.';
      } finally {
        ST.busy = false;
        render();
      }
      return;
    }
    if (!ST.slotFile) return;
    ST.busy = true;
    ST.error = '';
    ST.doneMsg = '';
    render();
    try {
      const payload = ST.tab === 'recent'
        ? {slot: ST.slotFile, recentId: ST.selectedRecentId}
        : {slot: ST.slotFile, name: ST.uploadName, b64: ST.uploadB64};
      const res = await apiPost('/api/transfer/apply', payload);
      ST.doneMsg = res.job
        ? 'Transplant started! Re-encrypting for this account & region — once finished, click Save & Send to PS5 (or Push to PS5 JB).'
        : 'Save transplanted & re-regioned into this slot! Your original save was backed up automatically.';
      render();
      if (typeof window.vcRefreshAfterHex === 'function') {
        window.vcRefreshAfterHex(res.job || null);
      }
      if (res.job) {
        setTimeout(() => close(), 1200);
      }
    } catch (e) {
      ST.error = e.message || 'Transfer failed.';
      render();
    } finally {
      ST.busy = false;
      render();
    }
  }

  function render() {
    const wrap = ensureModal();
    const isStandalone = ST.mode === 'standalone';
    const canApply = !ST.busy && !!ST.preview && (!isStandalone || !!ST.targetB64) && (!ST.doneMsg || isStandalone);
    wrap.innerHTML = `
      <div class="vc-tr-card" data-no-i18n>
        <div class="vc-tr-head">
          <div>
            <span class="vc-tr-kicker">${isStandalone ? 'Splash Screen Quick Replace · PS5 Re-Region & Re-Sign' : 'Retail PS5 · Jailbroken PS5 · Xbox · PC'}</span>
            <h2>${isStandalone ? 'Replace &amp; Re-Region a Save' : 'Re-Region &amp; Account Transfer'}</h2>
          </div>
          <button type="button" class="vc-tr-close" data-tr-close aria-label="Close">&times;</button>
        </div>

        ${isStandalone ? `
          <div class="vc-tr-target">
            <div class="vc-tr-target-row">
              <span class="vc-tr-badge">STEP 1 · TARGET SAVE</span>
              <strong>${ST.targetName ? esc(ST.targetName) : 'Pick destination encrypted PS5 save (sdimg_*)'}</strong>
            </div>
            <p>Drop a starter/donor encrypted PS5 image (<code>sdimg_SAVEDATASARCxxxx</code> or <code>sdimg_sce_sdmemory</code>) from the destination account &amp; region. Vice Custom preserves its <strong>Account ID, Region Title ID &amp; 96-byte Keystone</strong> automatically. <em>(On a retail PS5 without FTP? Connect your PS5, pull a starter save, and click <b>⇄ Transfer / Re-Region</b> inside Edit instead.)</em></p>
            <div class="row" style="gap:8px;margin-top:9px;flex-wrap:wrap;align-items:center">
              <label class="btn small primary" style="cursor:pointer">
                <input type="file" id="vc-tr-target-file" hidden>
                ${ST.targetName ? 'Change Target sdimg_*' : 'Choose Target sdimg_*'}
              </label>
              <input class="ip" id="vc-tr-acct-ov" type="text" maxlength="16" placeholder="Optional: override 16-hex Account ID" value="${esc(ST.accountOverride)}" style="width:230px;font-size:12px;padding:6px 9px">
              <button type="button" class="btn small quiet" id="vc-tr-acct-sfo" title="Read 16-hex Account ID from param.sfo">param.sfo</button>
              <button type="button" class="btn small quiet" id="vc-tr-acct-flip" title="Flip LE/BE byte order">Flip</button>
            </div>
          </div>
        ` : `
          <div class="vc-tr-target">
            <div class="vc-tr-target-row">
              <span class="vc-tr-badge">TARGET SLOT</span>
              <strong>${esc(ST.slotLabel || ST.slotInner)}</strong>
              <code>${esc(ST.slotInner)}</code>
            </div>
            <p>Drop in any GTA VI save from another PSN account, region (<code>PPSA01547</code> / <code>PPSA38500</code> / <code>PPSA29660</code>), or platform. Vice Custom automatically keeps <strong>this slot's PSN Account ID, Region Title ID &amp; 96-byte Keystone</strong> intact — zero PSN ID typing and zero corrupted-save errors.</p>
          </div>
        `}

        <div class="vc-tr-tabs" role="tablist">
          <button type="button" class="vc-tr-tab${ST.tab === 'recent' ? ' is-on' : ''}" data-tr-tab="recent">${isStandalone ? 'Step 2A: ' : '1. '}Source from Recent Saves (${ST.recent.length})</button>
          <button type="button" class="vc-tr-tab${ST.tab === 'upload' ? ' is-on' : ''}" data-tr-tab="upload">${isStandalone ? 'Step 2B: ' : '2. '}Upload Source Save File</button>
        </div>

        <div class="vc-tr-body">
          ${ST.tab === 'recent' ? `
            <div class="vc-tr-list">
              ${ST.recent.length ? ST.recent.slice(0, 25).map(e => `
                <button type="button" class="vc-tr-item${ST.selectedRecentId === e.id ? ' is-sel' : ''}" data-tr-recent="${esc(e.id)}">
                  <div class="vc-tr-item-top">
                    <strong>${esc(e.mission || e.filename || 'GTA VI Save')}</strong>
                    <span class="vc-tr-pill">${esc((e.platform || 'ps5').toUpperCase())} · ${esc(e.action || 'backup')}</span>
                  </div>
                  <div class="vc-tr-item-sub">
                    <code>${esc(e.filename || '')}</code>
                    <span>${esc(e.savedAt ? new Date(e.savedAt).toLocaleString() : '')}</span>
                  </div>
                </button>
              `).join('') : `<div class="vc-tr-empty">No Recent Saves yet. Pull a save from Account A / Region A first, or switch to <b>Upload Source Save File</b>.</div>`}
            </div>
          ` : `
            <label class="vc-tr-drop" id="vc-tr-drop">
              <input type="file" id="vc-tr-file" hidden>
              <div class="vc-tr-drop-title">${ST.uploadName ? esc(ST.uploadName) : 'Click to choose or drop any GTA VI source save'}</div>
              <div class="vc-tr-drop-sub">Supports decrypted <code>SARCxxxx</code> / <code>memory.dat</code>, encrypted PS5 <code>sdimg_*</code>, Xbox/PC <code>ASAV</code>, or VIctory / Whiplash <code>.zip</code></div>
            </label>
          `}

          ${ST.error ? `<div class="vc-tr-alert is-err">${esc(ST.error)}</div>` : ''}
          ${ST.doneMsg ? `<div class="vc-tr-alert is-ok">${esc(ST.doneMsg)}${ST.downloadUrl ? `<div style="margin-top:9px"><a class="btn small primary" href="${esc(ST.downloadUrl)}" download="${esc(ST.downloadName)}">Download ${esc(ST.downloadName)}</a></div>` : ''}</div>` : ''}

          ${ST.preview ? `
            <div class="vc-tr-preview">
              <div class="vc-tr-prev-top">
                <span class="vc-tr-ok-dot">✓ Source Verified</span>
                <strong>${esc(ST.preview.name)}</strong>
              </div>
              <div class="vc-tr-prev-grid">
                <div><span>Source Format</span><b>${esc(ST.preview.sourceFormat)}</b></div>
                <div><span>Size</span><b>${fmtSize(ST.preview.size)}</b></div>
                <div><span>JSAV Sections</span><b>${ST.preview.sections != null ? ST.preview.sections : 'Decrypts automatically'}</b></div>
                <div><span>Pre-Edit Backup</span><b style="color:#6ee7b7">Automatic</b></div>
              </div>
            </div>
          ` : ''}
        </div>

        <div class="vc-tr-foot">
          <span class="vc-tr-foot-note">${isStandalone ? 'Keeps target region Keystone &amp; Account ID intact.' : 'Original target slot is backed up automatically before transplanting.'}</span>
          <div class="vc-tr-foot-btns">
            <button type="button" class="btn small quiet" data-tr-close ${ST.busy ? 'disabled' : ''}>Close</button>
            <button type="button" class="btn small primary" id="vc-tr-apply" ${canApply ? '' : 'disabled'}>
              ${ST.busy ? 'Working…' : (isStandalone ? 'Replace & Re-Sign Save' : 'Transfer & Re-Region Into Slot')}
            </button>
          </div>
        </div>
      </div>`;

    wrap.querySelectorAll('[data-tr-close]').forEach(b => b.addEventListener('click', () => { if (!ST.busy) close(); }));
    wrap.querySelectorAll('[data-tr-tab]').forEach(b => b.addEventListener('click', () => {
      if (ST.busy) return;
      ST.tab = b.dataset.trTab;
      ST.preview = null;
      ST.error = '';
      ST.doneMsg = '';
      render();
    }));
    wrap.querySelectorAll('[data-tr-recent]').forEach(b => b.addEventListener('click', () => {
      if (ST.busy) return;
      ST.selectedRecentId = b.dataset.trRecent;
      inspectSource();
    }));
    const tf = wrap.querySelector('#vc-tr-target-file');
    if (tf) {
      tf.addEventListener('change', async () => {
        const f = tf.files?.[0];
        if (!f) return;
        ST.targetName = f.name;
        ST.targetB64 = await fileToB64(f);
        ST.error = '';
        ST.doneMsg = '';
        render();
      });
    }
    const aOv = wrap.querySelector('#vc-tr-acct-ov');
    if (aOv) aOv.addEventListener('input', () => { ST.accountOverride = aOv.value; });
    wrap.querySelector('#vc-tr-acct-sfo')?.addEventListener('click', () => readSfoInto(aOv, null));
    wrap.querySelector('#vc-tr-acct-flip')?.addEventListener('click', () => flipAccountInput(aOv));
    const fi = wrap.querySelector('#vc-tr-file');
    if (fi) {
      fi.addEventListener('change', async () => {
        const f = fi.files?.[0];
        if (!f) return;
        ST.uploadName = f.name;
        ST.uploadB64 = await fileToB64(f);
        await inspectSource();
      });
    }
    const drop = wrap.querySelector('#vc-tr-drop');
    if (drop) {
      drop.addEventListener('dragover', ev => { ev.preventDefault(); drop.classList.add('is-over'); });
      drop.addEventListener('dragleave', () => drop.classList.remove('is-over'));
      drop.addEventListener('drop', async ev => {
        ev.preventDefault();
        drop.classList.remove('is-over');
        const f = ev.dataTransfer?.files?.[0];
        if (!f) return;
        ST.uploadName = f.name;
        ST.uploadB64 = await fileToB64(f);
        await inspectSource();
      });
    }
    const applyBtn = wrap.querySelector('#vc-tr-apply');
    if (applyBtn) applyBtn.addEventListener('click', applyTransfer);
  }

  async function open(slotInfo) {
    if (!slotInfo || !slotInfo.file) return;
    ST.mode = 'slot';
    ST.slotFile = slotInfo.file;
    ST.slotLabel = slotInfo.label || slotInfo.inner || slotInfo.file;
    ST.slotInner = slotInfo.inner || slotInfo.file;
    ST.selectedRecentId = '';
    ST.uploadName = '';
    ST.uploadB64 = '';
    ST.downloadUrl = '';
    ST.preview = null;
    ST.error = '';
    ST.doneMsg = '';
    ST.busy = false;
    await loadRecentList();
    ST.tab = ST.recent.length ? 'recent' : 'upload';
    render();
  }

  async function openStandalone() {
    ST.mode = 'standalone';
    ST.slotFile = '';
    ST.targetName = '';
    ST.targetB64 = '';
    ST.accountOverride = '';
    ST.selectedRecentId = '';
    ST.uploadName = '';
    ST.uploadB64 = '';
    ST.downloadUrl = '';
    ST.downloadName = '';
    ST.preview = null;
    ST.error = '';
    ST.doneMsg = '';
    ST.busy = false;
    await loadRecentList();
    ST.tab = ST.recent.length ? 'recent' : 'upload';
    render();
  }

  // Standalone encrypted export helper: read 16-hex ACCOUNT_ID straight from a param.sfo file
  function readSfoInto(inputEl, statusEl) {
    const pick = document.createElement('input');
    pick.type = 'file';
    pick.accept = '.sfo,*/*';
    pick.addEventListener('change', async () => {
      const f = pick.files?.[0];
      if (!f) return;
      try {
        const b64 = await fileToB64(f);
        const res = await apiPost('/api/transfer/read-sfo', {name: f.name, b64});
        if (inputEl && res.accountId) {
          inputEl.value = res.accountId;
          inputEl.dispatchEvent(new Event('input', {bubbles: true}));
        }
        if (statusEl) {
          statusEl.textContent = `Loaded Account ID ${res.accountId}${res.titleId ? ' (' + res.titleId + ')' : ''} from ${f.name}`;
        }
      } catch (e) {
        if (statusEl) statusEl.textContent = 'Could not read param.sfo: ' + e.message;
      }
    });
    pick.click();
  }

  function flipAccountInput(inputEl) {
    if (!inputEl) return;
    const raw = (inputEl.value || '').trim();
    if (!/^[0-9a-fA-F]{16}$/.test(raw)) return;
    const pairs = raw.match(/.{2}/g);
    if (!pairs) return;
    inputEl.value = pairs.reverse().join('').toLowerCase();
    inputEl.dispatchEvent(new Event('input', {bubbles: true}));
  }

  window.VCSaveTransfer = { open, openStandalone, close, readSfoInto, flipAccountInput };
})();
