// Vice Custom — 1-Click Re-Region & Account Transfer Modal (Retail PS5, PS5 JB, Xbox & PC)
// Exposes window.VCSaveTransfer = { open(slotInfo), readSfoInto(inputEl) }
(() => {
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const fmtSize = b => b >= 1048576 ? (b / 1048576).toFixed(2) + ' MB' : b >= 1024 ? (b / 1024).toFixed(1) + ' KB' : b + ' B';

  const ST = {
    slotFile: '',
    slotLabel: '',
    slotInner: '',
    tab: 'recent',     // 'recent' | 'upload'
    recent: [],
    selectedRecentId: '',
    uploadName: '',
    uploadB64: '',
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
    if (ST.busy || !ST.preview || !ST.slotFile) return;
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
    const canApply = !ST.busy && !!ST.preview && !ST.doneMsg;
    wrap.innerHTML = `
      <div class="vc-tr-card" data-no-i18n>
        <div class="vc-tr-head">
          <div>
            <span class="vc-tr-kicker">Retail PS5 · Jailbroken PS5 · Xbox · PC</span>
            <h2>Re-Region &amp; Account Transfer</h2>
          </div>
          <button type="button" class="vc-tr-close" data-tr-close aria-label="Close">&times;</button>
        </div>

        <div class="vc-tr-target">
          <div class="vc-tr-target-row">
            <span class="vc-tr-badge">TARGET SLOT</span>
            <strong>${esc(ST.slotLabel || ST.slotInner)}</strong>
            <code>${esc(ST.slotInner)}</code>
          </div>
          <p>Drop in any GTA VI save from another PSN account, region (<code>PPSA01547</code> / <code>PPSA38500</code> / <code>PPSA29660</code>), or platform. Vice Custom automatically keeps <strong>this slot's PSN Account ID, Region Title ID &amp; 96-byte Keystone</strong> intact — zero PSN ID typing and zero corrupted-save errors.</p>
        </div>

        <div class="vc-tr-tabs" role="tablist">
          <button type="button" class="vc-tr-tab${ST.tab === 'recent' ? ' is-on' : ''}" data-tr-tab="recent">1. Pick from Recent Saves (${ST.recent.length})</button>
          <button type="button" class="vc-tr-tab${ST.tab === 'upload' ? ' is-on' : ''}" data-tr-tab="upload">2. Upload Any Save File</button>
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
              `).join('') : `<div class="vc-tr-empty">No Recent Saves yet. Pull a save from Account A / Region A first, or switch to <b>Upload Any Save File</b>.</div>`}
            </div>
          ` : `
            <label class="vc-tr-drop" id="vc-tr-drop">
              <input type="file" id="vc-tr-file" hidden>
              <div class="vc-tr-drop-title">${ST.uploadName ? esc(ST.uploadName) : 'Click to choose or drop any GTA VI save file'}</div>
              <div class="vc-tr-drop-sub">Supports decrypted <code>SARCxxxx</code> / <code>memory.dat</code>, encrypted PS5 <code>sdimg_*</code>, Xbox/PC <code>ASAV</code>, or VIctory / Whiplash <code>.zip</code></div>
            </label>
          `}

          ${ST.error ? `<div class="vc-tr-alert is-err">${esc(ST.error)}</div>` : ''}
          ${ST.doneMsg ? `<div class="vc-tr-alert is-ok">${esc(ST.doneMsg)}</div>` : ''}

          ${ST.preview ? `
            <div class="vc-tr-preview">
              <div class="vc-tr-prev-top">
                <span class="vc-tr-ok-dot">✓ Ready to Transfer</span>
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
          <span class="vc-tr-foot-note">Original target slot is backed up automatically before transplanting.</span>
          <div class="vc-tr-foot-btns">
            <button type="button" class="btn small quiet" data-tr-close ${ST.busy ? 'disabled' : ''}>Cancel</button>
            <button type="button" class="btn small primary" id="vc-tr-apply" ${canApply ? '' : 'disabled'}>
              ${ST.busy ? 'Working…' : 'Transfer & Re-Region Into Slot'}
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
    ST.slotFile = slotInfo.file;
    ST.slotLabel = slotInfo.label || slotInfo.inner || slotInfo.file;
    ST.slotInner = slotInfo.inner || slotInfo.file;
    ST.selectedRecentId = '';
    ST.uploadName = '';
    ST.uploadB64 = '';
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

  window.VCSaveTransfer = { open, close, readSfoInto, flipAccountInput };
})();
