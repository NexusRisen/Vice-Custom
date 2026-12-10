/* Vice Custom - Pure PHP Web Save Editor Client Controller
 * Supports Money & BuckMe, Custom Garage Plates, WAiNK Magazine Styles (28 unlocks),
 * Persistent Save/Download controls, and browser-private Dated Recent Saves (IndexedDB).
 */
(function () {
  'use strict';

  const dropzone = document.getElementById('vc-dropzone');
  const fileInput = document.getElementById('vc-file-input');
  const btnDemo = document.getElementById('vc-btn-demo');
  const errBox = document.getElementById('vc-editor-error');
  const errMsg = document.getElementById('vc-editor-error-msg');
  const asavPanel = document.getElementById('vc-asav-panel');
  const shell = document.getElementById('vc-editor-shell');
  const appliedBar = document.getElementById('vc-applied-bar');
  const appliedList = document.getElementById('vc-applied-list');

  const moneyWrap = document.getElementById('vc-money-fields');
  const vehWrap = document.getElementById('vc-vehicles-list');
  const magToolbar = document.getElementById('vc-mag-toolbar');
  const magGroupsWrap = document.getElementById('vc-mag-groups');
  const magSummaryPill = document.getElementById('vc-mag-summary-pill');
  const overviewWrap = document.getElementById('vc-overview-body');
  const secSelect = document.getElementById('vc-section-select');
  const secSearch = document.getElementById('vc-section-search');
  const jsonViewer = document.getElementById('vc-json-viewer');

  const btnApply = document.getElementById('vc-btn-apply');
  const btnDownload = document.getElementById('vc-btn-download');
  const btnWipe = document.getElementById('vc-btn-wipe');
  const btnMaxAll = document.getElementById('vc-btn-max-all');
  const btnCopyJson = document.getElementById('vc-copy-json');

  const dirtyBadge = document.getElementById('vc-dirty-badge');
  const btnSaveRecent = document.getElementById('vc-btn-save-recent');
  const btnSaveDownload = document.getElementById('vc-btn-save-download');
  const btnSaveDated = document.getElementById('vc-btn-save-dated');
  const btnRecentOpen = document.getElementById('vc-btn-recent-open');
  const btnRecentInline = document.getElementById('vc-btn-recent-inline');
  const recentCountBadge = document.getElementById('vc-recent-count-badge');
  const recentStrip = document.getElementById('vc-recent-strip');

  const recentModal = document.getElementById('vc-recent-modal');
  const recentListWrap = document.getElementById('vc-recent-list-wrap');
  const recentClose = document.getElementById('vc-recent-close');
  const recentCloseX = document.getElementById('vc-recent-close-x');
  const recentClear = document.getElementById('vc-recent-clear');

  let currentSave = null;
  let currentRawJson = '';
  let pickedMagIds = new Set();
  let lastAppliedChanges = [];
  let recentEntries = [];
  let recentFilter = 'all';
  let busy = false;

  const toast = (msg) => {
    if (typeof window.vcToast === 'function') window.vcToast(msg);
  };

  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function fmtMoney(n) {
    return '$' + Number(n || 0).toLocaleString('en-US');
  }

  function fmtBytes(n) {
    const k = Number(n || 0);
    if (!k) return '0 B';
    if (k >= 1048576) return (k / 1048576).toFixed(2) + ' MB';
    return Math.max(1, Math.round(k / 1024)) + ' KB';
  }

  function fmtDate(ts) {
    const d = new Date(Number(ts || 0));
    if (isNaN(d.getTime())) return '';
    try {
      return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(d);
    } catch {
      return d.toISOString().slice(0, 16).replace('T', ' ');
    }
  }

  function datedFilename(filename, ts) {
    const d = new Date(Number(ts || Date.now()));
    const pad = (x) => String(x).padStart(2, '0');
    const stamp = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}_${pad(d.getHours())}-${pad(d.getMinutes())}`;
    const clean = String(filename || 'save.jsav').replace(/^\d{4}-\d{2}-\d{2}_\d{2}-\d{2}_/, '');
    return `${stamp}_${clean}`;
  }

  function slotLabelFor(filename) {
    const f = String(filename || '');
    if (f === 'memory.dat') return 'Autosave';
    const m = /^SARC(\d{4})$/i.exec(f);
    if (m) return 'Manual save ' + (parseInt(m[1], 10) + 1);
    return f || 'JSAV Save';
  }

  function showError(msg) {
    errMsg.textContent = msg;
    errBox.style.display = 'block';
  }

  function clearError() {
    errBox.style.display = 'none';
  }

  // ---- Browser-Private IndexedDB Recent Saves Store ----
  const IDB_NAME = 'ViceCustomWebRecent';
  const IDB_STORE = 'saves';
  const MAX_RECENT = 30;
  let dbPromise = null;

  function openRecentDb() {
    if (dbPromise) return dbPromise;
    if (!('indexedDB' in window)) return Promise.resolve(null);
    dbPromise = new Promise((resolve) => {
      try {
        const req = indexedDB.open(IDB_NAME, 1);
        req.onupgradeneeded = () => {
          const db = req.result;
          if (!db.objectStoreNames.contains(IDB_STORE)) {
            db.createObjectStore(IDB_STORE, { keyPath: 'id' });
          }
        };
        req.onsuccess = () => resolve(req.result);
        req.onerror = () => resolve(null);
      } catch {
        resolve(null);
      }
    });
    return dbPromise;
  }

  async function idbAll() {
    const db = await openRecentDb();
    if (!db) return [];
    return new Promise((resolve) => {
      try {
        const tx = db.transaction(IDB_STORE, 'readonly');
        const req = tx.objectStore(IDB_STORE).getAll();
        req.onsuccess = () => {
          const arr = Array.isArray(req.result) ? req.result : [];
          arr.sort((a, b) => Number(b.timestamp || 0) - Number(a.timestamp || 0));
          resolve(arr);
        };
        req.onerror = () => resolve([]);
      } catch {
        resolve([]);
      }
    });
  }

  async function idbPut(entry) {
    const db = await openRecentDb();
    if (!db) return false;
    const all = await idbAll();
    // Deduplicate if an identical saved copy of the same file & size was archived in the last 30s with same changes
    const dup = all.find((x) =>
      x.filename === entry.filename &&
      x.size === entry.size &&
      x.action === entry.action &&
      Math.abs(Number(x.timestamp || 0) - entry.timestamp) < 30000 &&
      JSON.stringify(x.changes || []) === JSON.stringify(entry.changes || [])
    );
    if (dup) entry.id = dup.id;

    return new Promise((resolve) => {
      try {
        const tx = db.transaction(IDB_STORE, 'readwrite');
        const store = tx.objectStore(IDB_STORE);
        store.put(entry);
        // Prune oldest beyond MAX_RECENT
        const kept = all.filter((x) => x.id !== entry.id);
        if (kept.length >= MAX_RECENT) {
          kept.slice(MAX_RECENT - 1).forEach((old) => store.delete(old.id));
        }
        tx.oncomplete = () => resolve(true);
        tx.onerror = () => resolve(false);
      } catch {
        resolve(false);
      }
    });
  }

  async function idbDelete(id) {
    const db = await openRecentDb();
    if (!db) return;
    return new Promise((resolve) => {
      try {
        const tx = db.transaction(IDB_STORE, 'readwrite');
        tx.objectStore(IDB_STORE).delete(id);
        tx.oncomplete = () => resolve();
        tx.onerror = () => resolve();
      } catch {
        resolve();
      }
    });
  }

  async function idbClear() {
    const db = await openRecentDb();
    if (!db) return;
    return new Promise((resolve) => {
      try {
        const tx = db.transaction(IDB_STORE, 'readwrite');
        tx.objectStore(IDB_STORE).clear();
        tx.oncomplete = () => resolve();
        tx.onerror = () => resolve();
      } catch {
        resolve();
      }
    });
  }

  function triggerBlobDownload(bytes, filename) {
    const blob = bytes instanceof Blob ? bytes : new Blob([bytes], { type: 'application/octet-stream' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 4000);
  }

  async function refreshRecentUI() {
    recentEntries = await idbAll();
    const n = recentEntries.length;
    if (recentCountBadge) {
      recentCountBadge.textContent = String(n);
      recentCountBadge.style.display = n > 0 ? 'inline-flex' : 'none';
    }
    if (btnRecentInline) {
      btnRecentInline.textContent = n > 0 ? `Recent Saves (${n})` : 'Recent Saves';
    }
    renderRecentStrip();
    if (recentModal && recentModal.open) renderRecentModalList();
  }

  function renderRecentStrip() {
    if (!recentStrip) return;
    if (!recentEntries.length) {
      recentStrip.style.display = 'none';
      return;
    }
    const top = recentEntries.slice(0, 3);
    recentStrip.style.display = 'block';
    recentStrip.innerHTML = `
      <div class="vc-rs-strip-head">
        <div>
          <span class="vc-pill gold">Recent Saves on this browser</span>
          <strong style="margin-left:8px;font-size:0.98rem;">Pick up right where you left off</strong>
        </div>
        <button type="button" class="vc-btn vc-btn-sm vc-btn-glass" data-rs-open-all>View all (${recentEntries.length})</button>
      </div>
      <div class="vc-rs-strip-grid">
        ${top.map((e) => `
          <div class="vc-rs-mini">
            <div class="vc-rs-mini-top">
              <span class="vc-pill ${e.action === 'downloaded' ? 'cyan' : 'gold'}">${e.action === 'downloaded' ? 'Downloaded' : 'Saved copy'}</span>
              <small class="vc-muted">${esc(fmtDate(e.timestamp))}</small>
            </div>
            <div class="vc-rs-mini-title">${esc(slotLabelFor(e.filename))}${slotLabelFor(e.filename) !== e.filename ? ` <span class="vc-muted" style="font-weight:500;">(${esc(e.filename)})</span>` : ''}</div>
            <div class="vc-rs-mini-sub">${esc(fmtBytes(e.size))}${e.changes && e.changes.length ? ' · ' + esc(e.changes[0]) : ''}</div>
            <div class="vc-rs-mini-acts">
              <button type="button" class="vc-btn vc-btn-sm vc-btn-sunset" data-rs-reopen="${esc(e.id)}">Edit again</button>
              <button type="button" class="vc-btn vc-btn-sm vc-btn-glass" data-rs-dl="${esc(e.id)}">Download</button>
            </div>
          </div>
        `).join('')}
      </div>
    `;
  }

  function renderRecentModalList() {
    if (!recentListWrap) return;
    const all = recentEntries;
    const saved = all.filter((e) => e.action !== 'downloaded');
    const downloaded = all.filter((e) => e.action === 'downloaded');
    const counts = { all: all.length, saved: saved.length, downloaded: downloaded.length };

    recentModal.querySelectorAll('[data-rs-cnt]').forEach((el) => {
      el.textContent = String(counts[el.dataset.rsCnt] || 0);
    });
    recentModal.querySelectorAll('[data-rs-filter]').forEach((btn) => {
      btn.classList.toggle('is-on', btn.dataset.rsFilter === recentFilter);
    });

    const list = recentFilter === 'all' ? all : (recentFilter === 'downloaded' ? downloaded : saved);
    if (!list.length) {
      recentListWrap.innerHTML = `
        <div class="vc-rs-empty">
          <strong>No saved copies here yet.</strong>
          <p class="vc-muted" style="margin:6px 0 0;font-size:0.9rem;">
            Load a save in the editor and click <strong>Save file to Recent</strong> or <strong>Save &amp; Download file</strong>. Dated copies appear here so you can reopen them anytime.
          </p>
        </div>
      `;
      return;
    }

    recentListWrap.innerHTML = `<div class="vc-rs-cards">${list.map((e) => {
      const ch = Array.isArray(e.changes) ? e.changes : [];
      return `
        <div class="vc-rs-card">
          <div class="vc-rs-card-top">
            <div class="vc-rs-card-meta">
              <span class="vc-pill ${e.action === 'downloaded' ? 'cyan' : 'gold'}">${e.action === 'downloaded' ? 'Downloaded' : 'Saved copy'}</span>
              <strong>${esc(slotLabelFor(e.filename))}</strong>
              ${slotLabelFor(e.filename) !== e.filename ? `<code class="vc-rs-fname">${esc(e.filename)}</code>` : ''}
              <span class="vc-muted" style="font-size:0.8rem;">${esc(fmtBytes(e.size))}</span>
            </div>
            <time class="vc-muted" style="font-size:0.8rem;">${esc(fmtDate(e.timestamp))}</time>
          </div>
          ${ch.length ? `<div class="vc-rs-changes">${ch.slice(0, 4).map((c) => `<span>${esc(c)}</span>`).join('')}${ch.length > 4 ? `<span>+${ch.length - 4} more</span>` : ''}</div>` : ''}
          <div class="vc-rs-card-acts">
            <button type="button" class="vc-btn vc-btn-sm vc-btn-sunset" data-rs-reopen="${esc(e.id)}">Edit again</button>
            <button type="button" class="vc-btn vc-btn-sm vc-btn-lagoon" data-rs-dl="${esc(e.id)}">Download file</button>
            <button type="button" class="vc-btn vc-btn-sm vc-btn-glass" data-rs-dl-dated="${esc(e.id)}">Dated copy</button>
            <button type="button" class="vc-btn vc-btn-sm vc-btn-danger" style="margin-left:auto;" data-rs-del="${esc(e.id)}">Delete</button>
          </div>
        </div>
      `;
    }).join('')}</div>`;
  }

  function openRecentModal() {
    if (!recentModal) return;
    renderRecentModalList();
    if (!recentModal.open) recentModal.showModal();
  }

  async function reopenRecentById(id) {
    const ent = recentEntries.find((x) => x.id === id);
    if (!ent || !ent.bytes) {
      toast('Could not find that saved copy.');
      return;
    }
    if (recentModal && recentModal.open) recentModal.close();
    const file = new File([ent.bytes], ent.filename || 'save.jsav', { type: 'application/octet-stream' });
    await uploadFile(file, true);
    toast(`Reopened ${ent.filename} from ${fmtDate(ent.timestamp)}. Keep editing!`);
  }

  function downloadRecentById(id, dated) {
    const ent = recentEntries.find((x) => x.id === id);
    if (!ent || !ent.bytes) return;
    const outName = dated ? datedFilename(ent.filename, ent.timestamp) : ent.filename;
    triggerBlobDownload(ent.bytes, outName);
    toast(`Downloaded ${outName}`);
  }

  // ---- Check if local Vice Custom Desktop (.exe) is open on 127.0.0.1:7283 ----
  const bridgeBadge = document.getElementById('vc-local-bridge-badge');
  if (bridgeBadge) {
    const ctrl = new AbortController();
    setTimeout(() => ctrl.abort(), 1400);
    fetch('http://127.0.0.1:7283/api/state', { mode: 'no-cors', signal: ctrl.signal })
      .then(() => {
        bridgeBadge.className = 'vc-pill green';
        bridgeBadge.innerHTML = '<a href="http://127.0.0.1:7283/" target="_blank" style="color:inherit;">Vice Custom Desktop Active (Open Local Studio &rarr;)</a>';
      })
      .catch(() => {
        bridgeBadge.className = 'vc-pill';
        bridgeBadge.textContent = 'Web Mode Active (Desktop .EXE optional)';
      });
  }

  // ---- Tab Switching ----
  document.querySelectorAll('[data-ed-tab]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const target = btn.dataset.edTab;
      document.querySelectorAll('[data-ed-tab]').forEach((b) => b.classList.toggle('is-active', b === btn));
      document.querySelectorAll('[data-ed-panel]').forEach((p) => {
        p.style.display = p.dataset.edPanel === target ? 'block' : 'none';
      });
      if (target === 'raw' && currentSave && !currentRawJson && secSelect.options.length) {
        loadSection(secSelect.value);
      }
    });
  });

  // ---- Unsaved Changes Counter & Payload Builder ----
  function collectPendingEdits() {
    const edits = { cash: {}, plates: {} };
    let count = 0;

    if (currentSave) {
      const m = currentSave.money || {};
      const byInv = {};
      (m.protagonists || []).forEach((p) => { byInv[String(p.inv)] = Number(p.cash || 0); });

      moneyWrap.querySelectorAll('[data-edit-cash]').forEach((inp) => {
        if (!inp.disabled) {
          const val = Number(inp.value) || 0;
          edits.cash[inp.dataset.editCash] = val;
          if (val !== byInv[inp.dataset.editCash]) count++;
        }
      });
      const chkEl = document.getElementById('vc-checking');
      if (chkEl) {
        const val = Number(chkEl.value) || 0;
        edits.checking = val;
        if (val !== Number(m.checking?.value || 0)) count++;
      }
      const savEl = document.getElementById('vc-savings');
      if (savEl) {
        const val = Number(savEl.value) || 0;
        edits.savings = val;
        if (val !== Number(m.savings?.value || 0)) count++;
      }

      vehWrap.querySelectorAll('[data-plate-idx]').forEach((inp) => {
        const val = inp.value.toUpperCase().trim();
        const orig = (inp.dataset.origPlate || '').toUpperCase().trim();
        if (val && val !== orig) {
          edits.plates[inp.dataset.plateIdx] = val;
          count++;
        }
      });

      if (pickedMagIds.size > 0) {
        edits.magazineStyles = { ids: Array.from(pickedMagIds) };
        count += pickedMagIds.size;
      }
    }
    return { edits, count };
  }

  function updateDirtyBadge() {
    const { count } = collectPendingEdits();
    if (dirtyBadge) {
      if (count > 0) {
        dirtyBadge.className = 'vc-pill pink';
        dirtyBadge.textContent = `${count} unsaved edit${count === 1 ? '' : 's'}`;
      } else {
        dirtyBadge.className = 'vc-pill green';
        dirtyBadge.textContent = 'All changes saved · Ready to download';
      }
    }
    const magBadge = document.getElementById('vc-tab-badge-mag');
    if (magBadge && currentSave && currentSave.magazine_styles) {
      const ms = currentSave.magazine_styles;
      if (pickedMagIds.size > 0) {
        magBadge.className = 'vc-pill pink';
        magBadge.textContent = `+${pickedMagIds.size}`;
      } else {
        magBadge.className = ms.unlocked >= ms.total && ms.total > 0 ? 'vc-pill green' : 'vc-pill gold';
        magBadge.textContent = `${ms.unlocked}/${ms.total}`;
      }
    }
  }

  // ---- Render WAiNK Magazine Styles Tab ----
  function renderMagazineStyles(save) {
    const ms = save.magazine_styles;
    if (!magGroupsWrap || !magToolbar) return;
    if (!ms || ms.problem) {
      magSummaryPill.className = 'vc-pill';
      magSummaryPill.textContent = 'Not in this save';
      magToolbar.innerHTML = '';
      magGroupsWrap.innerHTML = `<p class="vc-muted">This save does not contain standard unlock lists (<code>0x6df5d2cf</code> / <code>0x7f587594</code>), or uses an unrecognized layout${ms?.problem ? ' (' + esc(ms.problem) + ')' : ''}.</p>`;
      return;
    }

    const total = Number(ms.total || 28);
    const unlocked = Number(ms.unlocked || 0);
    const lockedIds = [];
    const jasonLocked = [];
    const luciaLocked = [];
    (ms.groups || []).forEach((g) => {
      (g.items || []).forEach((it) => {
        if (it.present && !it.unlocked) {
          lockedIds.push(it.id);
          if (g.who === 'jason') jasonLocked.push(it.id);
          if (g.who === 'lucia') luciaLocked.push(it.id);
        }
      });
    });

    magSummaryPill.className = unlocked >= total ? 'vc-pill green' : 'vc-pill cyan';
    magSummaryPill.textContent = `${unlocked} / ${total} unlocked` + (pickedMagIds.size ? ` (+${pickedMagIds.size} queued)` : '');

    magToolbar.innerHTML = `
      <button type="button" class="vc-btn vc-btn-sm vc-btn-sunset" data-mag-bulk="all" ${lockedIds.length ? '' : 'disabled'}>
        Unlock all ${lockedIds.length ? `(${lockedIds.length} remaining)` : '(All unlocked!)'}
      </button>
      <button type="button" class="vc-btn vc-btn-sm vc-btn-glass" data-mag-bulk="jason" ${jasonLocked.length ? '' : 'disabled'}>
        Unlock all Jason (${jasonLocked.length})
      </button>
      <button type="button" class="vc-btn vc-btn-sm vc-btn-glass" data-mag-bulk="lucia" ${luciaLocked.length ? '' : 'disabled'}>
        Unlock all Lucia (${luciaLocked.length})
      </button>
      ${pickedMagIds.size ? `<button type="button" class="vc-btn vc-btn-sm vc-btn-danger" data-mag-clear>Clear queued (${pickedMagIds.size})</button>` : ''}
    `;

    magGroupsWrap.innerHTML = (ms.groups || []).map((g) => {
      const gLocked = (g.items || []).filter((it) => it.present && !it.unlocked);
      const avatar = g.who === 'lucia' ? 'assets/art/lucia-avatar-256.webp' : 'assets/art/jason-avatar-256.webp';
      const shopLabel = g.shop === 'barber' ? 'Barber Shop' : 'Hair & Beauty Salon';
      return `
        <div class="vc-card vc-mag-card">
          <div class="vc-mag-card-head">
            <div style="display:flex;align-items:center;gap:10px;">
              <img src="${avatar}" alt="${esc(g.who)}" width="36" height="36" style="border-radius:10px;">
              <div>
                <h3 style="margin:0;font-size:1.05rem;">${esc(g.label)}</h3>
                <small class="vc-muted">${g.unlocked}/${g.total} unlocked &middot; ${shopLabel}</small>
              </div>
            </div>
            <button type="button" class="vc-btn vc-btn-sm vc-btn-glass" data-mag-group="${esc(g.key)}" ${gLocked.length ? '' : 'disabled'}>
              ${gLocked.length ? `Unlock all (${gLocked.length})` : 'Done'}
            </button>
          </div>
          <div class="vc-mag-items">
            ${(g.items || []).map((it) => {
              const isQueued = pickedMagIds.has(it.id);
              const cls = it.unlocked ? 'is-unlocked' : (isQueued ? 'is-picked' : (it.present ? 'is-locked' : 'is-missing'));
              const statusTxt = it.unlocked ? 'Unlocked' : (isQueued ? 'Queued' : (it.present ? 'Locked' : 'Not in save'));
              return `
                <button type="button" class="vc-mag-item ${cls}" data-mag-id="${esc(it.id)}" ${(it.unlocked || !it.present) ? 'disabled' : ''} title="ID 0x${esc(it.id)}">
                  <span class="vc-mag-item-name">${esc(it.name)}</span>
                  <span class="vc-mag-item-st">${statusTxt}</span>
                </button>
              `;
            }).join('')}
          </div>
        </div>
      `;
    }).join('');
    updateDirtyBadge();
  }

  // ---- Render ASAV / ZIP Inspector ----
  function renderAsav(save) {
    shell.style.display = 'none';
    asavPanel.style.display = 'block';

    if (save.format === 'asav_zip') {
      const rows = (save.slots || []).map((s) => `
        <tr>
          <td><strong>${esc(s.slot)}</strong>${s.is_autosave ? ' <span class="vc-pill gold">Autosave</span>' : ''}</td>
          <td>${esc(s.title)}</td>
          <td><span class="vc-pill cyan">${esc(s.platform)}</span></td>
          <td><strong>${esc(s.completion)}%</strong></td>
          <td>${esc(s.saved_at)}</td>
          <td>${s.checksum_valid ? '<span class="vc-pill green">Valid</span>' : '<span class="vc-pill pink">Mismatch</span>'}</td>
        </tr>
      `).join('');

      asavPanel.innerHTML = `
        <div class="vc-card glow-cyan">
          <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:12px;margin-bottom:18px;">
            <div>
              <span class="vc-pill cyan" style="margin-bottom:8px;">ZIP Archive Inspected</span>
              <h2 style="font-family:'Archivo',sans-serif;font-size:1.55rem;margin:0;">${esc(save.filename)} (${save.slot_count} story slots found)</h2>
            </div>
            <a class="vc-btn vc-btn-sunset" href="releases.php">Edit with Vice Custom Desktop</a>
          </div>
          <div class="vc-compare-wrap">
            <table class="vc-compare-table">
              <thead>
                <tr><th>Slot</th><th>Mission / Title</th><th>Platform</th><th>Completion</th><th>Saved (UTC)</th><th>Checksum</th></tr>
              </thead>
              <tbody>${rows}</tbody>
            </table>
          </div>
          <p class="vc-muted" style="margin:16px 0 0;font-size:0.9rem;">
            These ASAV containers are encrypted by GTA VI. To decrypt, edit every tab (Garage, 3D Viewer, Money, Outfits, Weapons, Magazine Styles, Teleport), and re-pack automatically for Xbox / VIctory / Whiplash or PS5, open this ZIP inside <strong>Vice Custom Desktop .EXE</strong>.
          </p>
        </div>
      `;
      return;
    }

    asavPanel.innerHTML = `
      <div class="vc-card glow-pink">
        <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:12px;margin-bottom:20px;">
          <div>
            <span class="vc-pill pink" style="margin-bottom:8px;">Encrypted ASAV Container Verified</span>
            <h2 style="font-family:'Archivo',sans-serif;font-size:1.65rem;margin:0;">${esc(save.title)}</h2>
            <small class="vc-muted">${esc(save.filename)} &middot; ${esc(save.size_human)}</small>
          </div>
          <span class="vc-pill ${save.checksum_valid ? 'green' : 'pink'}">${save.checksum_valid ? 'Header Checksum Valid (' + esc(save.checksum_hex) + ')' : 'Header Checksum Invalid'}</span>
        </div>

        <div class="vc-grid-4" style="margin-bottom:22px;">
          <div class="vc-stat-tile"><div class="vc-stat-k">Platform</div><div class="vc-stat-v" style="font-size:1.1rem;">${esc(save.platform)}</div></div>
          <div class="vc-stat-tile"><div class="vc-stat-k">Slot</div><div class="vc-stat-v" style="font-size:1.2rem;">${esc(save.slot)}</div><div class="vc-stat-sub">${save.is_autosave ? 'Autosave slot' : 'Manual save #' + (Number(save.slot_index) + 1)}</div></div>
          <div class="vc-stat-tile"><div class="vc-stat-k">Story Completion</div><div class="vc-stat-v vc-text-lagoon">${esc(save.completion)}%</div></div>
          <div class="vc-stat-tile"><div class="vc-stat-k">Saved Timestamp</div><div class="vc-stat-v" style="font-size:0.98rem;">${esc(save.saved_at)}</div></div>
        </div>

        <div style="padding:18px;border-radius:16px;background:rgba(5,8,20,0.72);border:1px solid rgba(255,255,255,0.1);display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:16px;">
          <div style="max-width:660px;">
            <strong style="display:block;margin-bottom:4px;">Ready to edit this encrypted ${esc(save.platform)} save?</strong>
            <span class="vc-muted" style="font-size:0.9rem;">
              Encrypted ASAV files require decryption before editing JSAV sections. Open this file in <strong>Vice Custom Desktop .EXE</strong> (automatic GarlicSaves PS5 decryption or local Xbox/VIctory keys), or upload the decrypted JSAV file here to edit in PHP.
            </span>
          </div>
          <a class="vc-btn vc-btn-sunset" href="releases.php">Get Vice Custom Desktop</a>
        </div>
      </div>
    `;
  }

  // ---- Render Full JSAV Interactive Editor ----
  function renderJsav(save) {
    currentSave = save;
    currentRawJson = '';
    pickedMagIds = new Set();
    asavPanel.style.display = 'none';
    shell.style.display = 'grid';

    document.getElementById('vc-loaded-name').textContent = save.filename;
    document.getElementById('vc-loaded-meta').textContent =
      'JSAV · ' + save.size_human + ' · ' + save.section_count + ' sections' + (save.is_demo ? ' · Demo' : '');
    document.getElementById('vc-tab-badge-veh').textContent = String((save.vehicles || []).length);
    document.getElementById('vc-tab-badge-sec').textContent = String(save.section_count || 0);

    // 1. Money fields
    const m = save.money || {};
    const prots = m.protagonists || [];
    let html = '';

    prots.forEach((p) => {
      const avatar = p.inv === 0 ? 'assets/art/lucia-avatar-256.webp' : 'assets/art/jason-avatar-256.webp';
      const hasCash = (p.cash_rows || []).length > 0;
      html += `
        <div class="vc-card" style="padding:20px;">
          <div style="display:flex;align-items:center;gap:12px;margin-bottom:14px;">
            <img src="${avatar}" alt="${esc(p.name)}" width="44" height="44" style="border-radius:12px;">
            <div>
              <h3 style="margin:0;font-size:1.12rem;">${esc(p.name)} Pocket Cash</h3>
              <small class="vc-muted">Current: ${fmtMoney(p.cash)} &middot; Safe Max: ${fmtMoney(p.cash_max)}</small>
            </div>
          </div>
          <div class="vc-field" style="margin-bottom:0;">
            <label for="vc-cash-${p.inv}">Cash Amount (USD)</label>
            <input id="vc-cash-${p.inv}" class="vc-input" type="number" min="0" max="${p.cash_max}" value="${p.cash}" data-edit-cash="${p.inv}" ${hasCash ? '' : 'disabled'}>
          </div>
        </div>
      `;
    });

    if (m.checking && m.checking.max > 0) {
      html += `
        <div class="vc-card glow-cyan" style="padding:20px;">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
            <h3 style="margin:0;font-size:1.12rem;">BuckMe Checking</h3>
            <span class="vc-pill cyan">${esc(String(m.checking.tier || 'standard').toUpperCase())} TIER</span>
          </div>
          <small class="vc-muted" style="display:block;margin-bottom:12px;">Current: ${fmtMoney(m.checking.value)} &middot; Tier Limit: ${fmtMoney(m.checking.max)}</small>
          <div class="vc-field" style="margin-bottom:0;">
            <label for="vc-checking">Checking Balance (USD)</label>
            <input id="vc-checking" class="vc-input" type="number" min="0" max="${m.checking.max}" value="${m.checking.value}">
          </div>
        </div>
      `;
    }

    if (m.savings && m.savings.max > 0) {
      html += `
        <div class="vc-card glow-pink" style="padding:20px;">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
            <h3 style="margin:0;font-size:1.12rem;">Family Savings</h3>
            <span class="vc-pill pink">LEDGER SYNCED</span>
          </div>
          <small class="vc-muted" style="display:block;margin-bottom:12px;">Current: ${fmtMoney(m.savings.value)} &middot; Box Limit: ${fmtMoney(m.savings.max)}</small>
          <div class="vc-field" style="margin-bottom:0;">
            <label for="vc-savings">Family Savings Balance (USD)</label>
            <input id="vc-savings" class="vc-input" type="number" min="0" max="${m.savings.max}" value="${m.savings.value}">
          </div>
        </div>
      `;
    }

    moneyWrap.innerHTML = html || '<p class="vc-muted">No editable BuckMe or wallet money rows were detected in section 0xd3f59a5e.</p>';
    moneyWrap.querySelectorAll('input').forEach((inp) => inp.addEventListener('input', updateDirtyBadge));

    // 2. Garage Vehicles & License Plates
    const vehs = save.vehicles || [];
    if (!vehs.length) {
      vehWrap.innerHTML = '<p class="vc-muted">No vehicle records with editable tag-7 plates were found in section 0x7e56d644.</p>';
    } else {
      vehWrap.innerHTML = vehs.map((v, i) => `
        <div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:16px;padding:16px 18px;border-radius:16px;background:rgba(6,9,22,0.74);border:1px solid rgba(255,255,255,0.1);">
          <div>
            <div style="display:flex;align-items:center;gap:8px;margin-bottom:4px;">
              <strong>Vehicle Record #${i + 1}</strong>
              <span class="vc-pill ${v.form === 'garage' ? 'green' : 'gold'}">${esc(v.form)}</span>
              <span class="vc-pill">Model ${esc(v.model_hash)}</span>
            </div>
            <small class="vc-muted">Record ID: ${v.id} &middot; ${v.byte_length} bytes &middot; CRC-32 Verified</small>
          </div>
          <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;">
            <span class="vc-plate-preview" id="vc-plate-prev-${v.index}">${esc(v.plate || 'NO PLATE')}</span>
            <input class="vc-input" type="text" maxlength="8" placeholder="e.g. MIA 305" value="${esc(v.plate)}" data-plate-idx="${v.index}" data-orig-plate="${esc(v.plate)}" style="width:155px;text-transform:uppercase;letter-spacing:0.1em;">
          </div>
        </div>
      `).join('');

      vehWrap.querySelectorAll('[data-plate-idx]').forEach((inp) => {
        inp.addEventListener('input', () => {
          const prev = document.getElementById('vc-plate-prev-' + inp.dataset.plateIdx);
          if (prev) prev.textContent = inp.value.toUpperCase().trim() || 'NO PLATE';
          updateDirtyBadge();
        });
      });
    }

    // 3. WAiNK Magazine Styles
    renderMagazineStyles(save);

    // 4. Overview & Stats
    const st = save.stats || {};
    const ms = save.magazine_styles || { unlocked: 0, total: 28 };
    const secRows = (save.sections || []).map((s) => `
      <tr>
        <td><code>${esc(s.hash)}</code></td>
        <td>${esc(s.name)}</td>
        <td>${esc(s.size_human)}</td>
        <td><button class="vc-btn vc-btn-sm vc-btn-glass" type="button" data-jump-sec="${s.index}">Inspect JSON</button></td>
      </tr>
    `).join('');

    overviewWrap.innerHTML = `
      <div class="vc-grid-4" style="margin-bottom:20px;">
        <div class="vc-stat-tile"><div class="vc-stat-k">Format</div><div class="vc-stat-v vc-text-lagoon">JSAV</div><div class="vc-stat-sub">Decrypted Story Save</div></div>
        <div class="vc-stat-tile"><div class="vc-stat-k">File Size</div><div class="vc-stat-v">${esc(save.size_human)}</div><div class="vc-stat-sub">${save.autosave_warning ? 'Near 2 MiB Autosave cap' : '16-byte aligned'}</div></div>
        <div class="vc-stat-tile"><div class="vc-stat-k">Magazine Styles</div><div class="vc-stat-v">${ms.unlocked}/${ms.total}</div><div class="vc-stat-sub">WAiNK Barber &amp; Salon</div></div>
        <div class="vc-stat-tile"><div class="vc-stat-k">Tracked Stats</div><div class="vc-stat-v">${Number(st.total_rows || 0).toLocaleString()}</div><div class="vc-stat-sub">${st.groups || 0} typed groups</div></div>
      </div>
      <div class="vc-compare-wrap">
        <table class="vc-compare-table">
          <thead><tr><th>Hash</th><th>Section</th><th>Size</th><th>Action</th></tr></thead>
          <tbody>${secRows}</tbody>
        </table>
      </div>
    `;

    overviewWrap.querySelectorAll('[data-jump-sec]').forEach((b) => {
      b.addEventListener('click', () => {
        secSelect.value = b.dataset.jumpSec;
        document.querySelector('[data-ed-tab="raw"]').click();
        loadSection(b.dataset.jumpSec);
      });
    });

    // 5. Raw Section Selector
    secSelect.innerHTML = (save.sections || []).map((s) =>
      `<option value="${s.index}">${esc(s.hash)} - ${esc(s.name)} (${esc(s.size_human)})</option>`
    ).join('');

    updateDirtyBadge();
  }

  // ---- Load Raw Section JSON ----
  function loadSection(idx) {
    if (!currentSave) return;
    jsonViewer.textContent = 'Loading section JSON from PHP...';
    fetch('api/save.php?action=section&token=' + encodeURIComponent(currentSave.token) + '&index=' + encodeURIComponent(idx))
      .then((r) => r.json())
      .then((d) => {
        if (!d.ok) throw new Error(d.error || 'Could not load section');
        currentRawJson = d.json || '';
        renderFilteredJson();
      })
      .catch((e) => {
        jsonViewer.textContent = 'Error: ' + e.message;
      });
  }

  function renderFilteredJson() {
    const q = (secSearch.value || '').trim().toLowerCase();
    if (!q) {
      jsonViewer.textContent = currentRawJson;
      return;
    }
    const lines = currentRawJson.split('\n').filter((l) => l.toLowerCase().includes(q));
    jsonViewer.textContent = lines.length ? lines.slice(0, 800).join('\n') : '(No matching lines in this section)';
  }

  secSelect.addEventListener('change', () => loadSection(secSelect.value));
  secSearch.addEventListener('input', renderFilteredJson);
  btnCopyJson.addEventListener('click', () => {
    if (navigator.clipboard && currentRawJson) {
      navigator.clipboard.writeText(currentRawJson).then(() => toast('Section JSON copied!'));
    }
  });

  // ---- Upload File ----
  async function uploadFile(file, silent) {
    if (!file) return;
    clearError();
    appliedBar.style.display = 'none';
    lastAppliedChanges = [];
    const fd = new FormData();
    fd.append('save', file);
    dropzone.style.opacity = '0.6';

    try {
      const r = await fetch('api/save.php?action=upload', { method: 'POST', body: fd });
      const d = await r.json();
      dropzone.style.opacity = '1';
      if (!d.ok) throw new Error(d.error || 'Upload failed.');
      if (d.save.format === 'jsav') {
        renderJsav(d.save);
        if (!silent) toast('Loaded JSAV save in Web Editor!');
      } else {
        renderAsav(d.save);
        if (!silent) toast('Inspected ASAV save header!');
      }
    } catch (e) {
      dropzone.style.opacity = '1';
      showError(e.message);
    }
  }

  // ---- Load Sample Demo JSAV ----
  async function loadDemo() {
    clearError();
    appliedBar.style.display = 'none';
    lastAppliedChanges = [];
    btnDemo.disabled = true;
    try {
      const r = await fetch('api/save.php?action=demo', { method: 'POST' });
      const d = await r.json();
      btnDemo.disabled = false;
      if (!d.ok) throw new Error(d.error || 'Demo failed');
      renderJsav(d.save);
      toast('Sample Leonida JSAV save loaded!');
    } catch (e) {
      btnDemo.disabled = false;
      showError(e.message);
    }
  }

  // ---- Core Apply + Archive to Recent Saves + Optional Download ----
  function setBusy(state, label) {
    busy = state;
    [btnApply, btnDownload, btnSaveRecent, btnSaveDownload, btnSaveDated].forEach((b) => {
      if (b) b.disabled = state;
    });
    if (btnApply) btnApply.textContent = state && label ? label : 'Apply & Save';
  }

  async function applyAndSave({ archiveRecent = true, downloadMode = null } = {}) {
    if (!currentSave || busy) return;
    clearError();
    const { edits, count } = collectPendingEdits();
    setBusy(true, count > 0 ? 'Patching...' : 'Saving...');

    try {
      let appliedNow = [];
      if (count > 0) {
        const pr = await fetch('api/save.php?action=patch', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ token: currentSave.token, edits }),
        });
        const pd = await pr.json();
        if (!pd.ok) throw new Error(pd.error || 'Patch failed');
        appliedNow = Array.isArray(pd.applied) ? pd.applied : [];
        if (appliedNow.length) {
          lastAppliedChanges = lastAppliedChanges.concat(appliedNow).slice(-12);
        }
        renderJsav(pd.save);
        appliedBar.style.display = 'block';
        appliedList.textContent = appliedNow.length
          ? appliedNow.join(' | ')
          : 'No values changed (file verified cleanly).';
      }

      if (archiveRecent || downloadMode) {
        const dlUrl = 'api/save.php?action=download&token=' + encodeURIComponent(currentSave.token);
        const resp = await fetch(dlUrl);
        if (!resp.ok) throw new Error('Could not fetch save bytes from session.');
        const buf = await resp.arrayBuffer();
        const now = Date.now();
        const fname = currentSave.filename || 'save.jsav';

        if (archiveRecent) {
          await idbPut({
            id: `${now}-${Math.random().toString(16).slice(2, 8)}`,
            timestamp: now,
            filename: fname,
            size: buf.byteLength,
            action: downloadMode ? 'downloaded' : 'saved',
            changes: lastAppliedChanges.slice(),
            bytes: buf,
          });
          await refreshRecentUI();
        }

        if (downloadMode === 'dated') {
          const outName = datedFilename(fname, now);
          triggerBlobDownload(buf, outName);
          toast(`Saved to Recent Saves & downloaded ${outName}`);
        } else if (downloadMode === 'exact') {
          triggerBlobDownload(buf, fname);
          toast(`Saved to Recent Saves & downloaded ${fname}`);
        } else if (archiveRecent) {
          toast(`Saved dated copy (${fname}) to Recent Saves. Come back to edit anytime!`);
        }
      }
    } catch (e) {
      showError(e.message);
    } finally {
      setBusy(false);
    }
  }

  // ---- Wire Save / Apply / Download Buttons ----
  btnApply.addEventListener('click', () => applyAndSave({ archiveRecent: true, downloadMode: null }));
  btnDownload.addEventListener('click', () => applyAndSave({ archiveRecent: true, downloadMode: 'exact' }));
  if (btnSaveRecent) btnSaveRecent.addEventListener('click', () => applyAndSave({ archiveRecent: true, downloadMode: null }));
  if (btnSaveDownload) btnSaveDownload.addEventListener('click', () => applyAndSave({ archiveRecent: true, downloadMode: 'exact' }));
  if (btnSaveDated) btnSaveDated.addEventListener('click', () => applyAndSave({ archiveRecent: true, downloadMode: 'dated' }));

  // ---- Magazine Styles Click Handlers ----
  if (magToolbar) {
    magToolbar.addEventListener('click', (e) => {
      if (!currentSave || !currentSave.magazine_styles) return;
      const clearBtn = e.target.closest('[data-mag-clear]');
      if (clearBtn) {
        pickedMagIds.clear();
        renderMagazineStyles(currentSave);
        return;
      }
      const bulkBtn = e.target.closest('[data-mag-bulk]');
      if (!bulkBtn) return;
      const mode = bulkBtn.dataset.magBulk;
      (currentSave.magazine_styles.groups || []).forEach((g) => {
        if (mode === 'all' || g.who === mode) {
          (g.items || []).forEach((it) => {
            if (it.present && !it.unlocked) pickedMagIds.add(it.id);
          });
        }
      });
      renderMagazineStyles(currentSave);
      toast(`Queued ${pickedMagIds.size} WAiNK magazine style${pickedMagIds.size === 1 ? '' : 's'}. Click Apply & Save or Save & Download.`);
    });
  }

  if (magGroupsWrap) {
    magGroupsWrap.addEventListener('click', (e) => {
      if (!currentSave || !currentSave.magazine_styles) return;
      const grpBtn = e.target.closest('[data-mag-group]');
      if (grpBtn) {
        const gk = grpBtn.dataset.magGroup;
        const g = (currentSave.magazine_styles.groups || []).find((x) => x.key === gk);
        if (g) {
          (g.items || []).forEach((it) => {
            if (it.present && !it.unlocked) pickedMagIds.add(it.id);
          });
          renderMagazineStyles(currentSave);
        }
        return;
      }
      const itemBtn = e.target.closest('[data-mag-id]');
      if (itemBtn && !itemBtn.disabled) {
        const id = itemBtn.dataset.magId;
        if (pickedMagIds.has(id)) pickedMagIds.delete(id);
        else pickedMagIds.add(id);
        renderMagazineStyles(currentSave);
      }
    });
  }

  // ---- Recent Saves Modal & Strip Events ----
  if (btnRecentOpen) btnRecentOpen.addEventListener('click', openRecentModal);
  if (btnRecentInline) btnRecentInline.addEventListener('click', openRecentModal);
  if (recentClose) recentClose.addEventListener('click', () => recentModal.close());
  if (recentCloseX) recentCloseX.addEventListener('click', () => recentModal.close());
  if (recentModal) {
    recentModal.addEventListener('click', async (e) => {
      if (e.target === recentModal) {
        recentModal.close();
        return;
      }
      const fBtn = e.target.closest('[data-rs-filter]');
      if (fBtn) {
        recentFilter = fBtn.dataset.rsFilter || 'all';
        renderRecentModalList();
        return;
      }
      const reo = e.target.closest('[data-rs-reopen]');
      if (reo) {
        await reopenRecentById(reo.dataset.rsReopen);
        return;
      }
      const dl = e.target.closest('[data-rs-dl]');
      if (dl) {
        downloadRecentById(dl.dataset.rsDl, false);
        return;
      }
      const dlDated = e.target.closest('[data-rs-dl-dated]');
      if (dlDated) {
        downloadRecentById(dlDated.dataset.rsDlDated, true);
        return;
      }
      const del = e.target.closest('[data-rs-del]');
      if (del) {
        await idbDelete(del.dataset.rsDel);
        await refreshRecentUI();
        toast('Removed from Recent Saves.');
      }
    });
  }
  if (recentClear) {
    recentClear.addEventListener('click', async () => {
      if (!recentEntries.length) return;
      if (!window.confirm('Clear all saved copies stored in this browser?')) return;
      await idbClear();
      await refreshRecentUI();
      toast('Cleared all browser Recent Saves.');
    });
  }
  if (recentStrip) {
    recentStrip.addEventListener('click', async (e) => {
      if (e.target.closest('[data-rs-open-all]')) {
        openRecentModal();
        return;
      }
      const reo = e.target.closest('[data-rs-reopen]');
      if (reo) {
        await reopenRecentById(reo.dataset.rsReopen);
        return;
      }
      const dl = e.target.closest('[data-rs-dl]');
      if (dl) {
        downloadRecentById(dl.dataset.rsDl, false);
      }
    });
  }

  // ---- Max Safe Balances shortcut ----
  btnMaxAll.addEventListener('click', () => {
    moneyWrap.querySelectorAll('input[type="number"]').forEach((inp) => {
      if (!inp.disabled && inp.max) inp.value = inp.max;
    });
    updateDirtyBadge();
    toast('Set all balances to safe tier caps. Click Apply & Save or Save & Download.');
  });

  // ---- Wipe Save ----
  btnWipe.addEventListener('click', () => {
    if (!currentSave) return;
    const tok = currentSave.token;
    currentSave = null;
    pickedMagIds = new Set();
    lastAppliedChanges = [];
    shell.style.display = 'none';
    appliedBar.style.display = 'none';
    fetch('api/save.php?action=wipe', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ token: tok }),
    }).finally(() => toast('Save wiped from temporary server buffer.'));
  });

  // ---- Dropzone events ----
  dropzone.addEventListener('click', () => fileInput.click());
  dropzone.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      fileInput.click();
    }
  });
  fileInput.addEventListener('change', () => {
    if (fileInput.files && fileInput.files[0]) uploadFile(fileInput.files[0]);
    fileInput.value = '';
  });
  ['dragenter', 'dragover'].forEach((ev) => {
    dropzone.addEventListener(ev, (e) => {
      e.preventDefault();
      dropzone.classList.add('is-dragover');
    });
  });
  ['dragleave', 'drop'].forEach((ev) => {
    dropzone.addEventListener(ev, (e) => {
      e.preventDefault();
      dropzone.classList.remove('is-dragover');
    });
  });
  dropzone.addEventListener('drop', (e) => {
    const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
    if (f) uploadFile(f);
  });
  btnDemo.addEventListener('click', loadDemo);

  refreshRecentUI();
  if (shell && shell.dataset.autodemo === '1') {
    loadDemo();
  }
})();
