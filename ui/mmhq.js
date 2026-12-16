/* Vice Custom / Save Garage PR #329 - Local HQ 3D Car Model Importer (ui/mmhq.js) */
(() => {
  'use strict';

  const PREF_KEY = 'vc.studio.useHq';
  let useHq = (() => { try { return localStorage.getItem(PREF_KEY) !== '0'; } catch { return true; } })();
  let lastStatus = {state: 'idle', have: {cars: 0, files: 0}};
  let indexDoc = null;
  let dlg = null;
  let pollTimer = null;
  let onChangeCb = null;

  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));

  async function req(url, body) {
    const opts = body !== undefined
      ? {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)}
      : {cache: 'no-store'};
    const r = await fetch(url, opts);
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.error || ('HTTP ' + r.status));
    return j;
  }

  async function loadIndex() {
    try {
      const r = await fetch('/mm-hq/index.json?t=' + Date.now(), {cache: 'no-store'});
      if (!r.ok) { indexDoc = null; return null; }
      indexDoc = await r.json();
      return indexDoc;
    } catch {
      indexDoc = null;
      return null;
    }
  }

  async function refreshStatus() {
    try {
      lastStatus = await req('/api/mymods/hq');
      if (lastStatus.have?.cars > 0 && !indexDoc) await loadIndex();
      if (lastStatus.state === 'done') await loadIndex();
      return lastStatus;
    } catch {
      return lastStatus;
    }
  }

  function hqUrlFor(modelName) {
    if (!useHq || !indexDoc?.cars || !modelName) return null;
    const key = String(modelName).toLowerCase();
    const entry = indexDoc.cars[key];
    if (!entry) return null;
    const glb = typeof entry === 'string' ? entry : (entry.body || entry.glb || entry.file || (Array.isArray(entry.files) ? entry.files[0] : null));
    if (!glb) return null;
    return '/mm-hq/' + String(glb).replace(/^\/+/, '');
  }

  function toggleUse() {
    useHq = !useHq;
    try { localStorage.setItem(PREF_KEY, useHq ? '1' : '0'); } catch { /* private mode */ }
    onChangeCb?.();
    return useHq;
  }

  function renderDir(box, data) {
    const folders = data.folders || [], zips = data.zips || [];
    const found = data.found;
    const foundLine = found
      ? `<p class="note" style="margin:.4rem 0"><strong>Ready to import:</strong> ${esc(found.cars || 0)} cars · ${esc(found.files || 0)} files${found.note ? ' — ' + esc(found.note) : ''}</p>`
      : '';
    box.innerHTML = `
      <div class="row" style="gap:.4rem;margin-bottom:.5rem">
        ${data.parent != null ? `<button type="button" class="btn small quiet" data-hq-go="${esc(data.parent)}">↑ Up</button>` : ''}
        <input type="text" data-hq-path value="${esc(data.path || '')}" placeholder="Paste folder or .zip path…" style="flex:1;min-width:10rem">
        <button type="button" class="btn small" data-hq-open>Open</button>
      </div>
      ${foundLine}
      ${data.path ? `<div class="row" style="margin-bottom:.6rem"><button type="button" class="btn small primary" data-hq-import="${esc(data.path)}">Import from this ${data.zip ? 'zip' : 'folder'}</button></div>` : ''}
      <div style="max-height:16rem;overflow-y:auto;display:grid;gap:.3rem">
        ${folders.map(f => `<button type="button" class="btn small quiet" style="justify-content:flex-start;text-align:left" data-hq-go="${esc(f.path)}">📁 ${esc(f.name)}</button>`).join('')}
        ${zips.map(z => `<button type="button" class="btn small quiet" style="justify-content:flex-start;text-align:left" data-hq-go="${esc(z.path)}">📦 ${esc(z.name)}</button>`).join('')}
        ${!folders.length && !zips.length ? '<p class="note">No subfolders or .zip files here.</p>' : ''}
      </div>`;
  }

  function renderJob(box, st) {
    if (!box) return;
    if (st.state === 'running') {
      const pct = st.total ? ` (${st.done}/${st.total})` : '';
      box.innerHTML = `<div class="callout info">Importing HQ 3D models — ${esc(st.stage || 'working')}${pct}…</div>`;
    } else if (st.state === 'error') {
      box.innerHTML = `<div class="callout warn">Import failed: ${esc(st.error || 'unknown error')}${st.detail ? ' — ' + esc(st.detail) : ''}</div>`;
    } else if (st.state === 'done') {
      box.innerHTML = `<div class="callout info">Import complete! ${esc(st.have?.cars || 0)} HQ cars ready in Vice Custom Studio.</div>`;
    } else {
      box.innerHTML = st.have?.cars
        ? `<p class="note">Currently imported: <strong>${esc(st.have.cars)}</strong> cars (${esc(st.have.files)} files) in local <code>mm-hq</code>.</p>`
        : '<p class="note">No local HQ 3D models imported yet. Pick a folder or .zip (split zips can be imported one part at a time).</p>';
    }
  }

  function startPoll() {
    clearInterval(pollTimer);
    pollTimer = setInterval(async () => {
      const st = await refreshStatus();
      renderJob(dlg?.querySelector('[data-hq-job]'), st);
      if (st.state !== 'running') {
        clearInterval(pollTimer); pollTimer = null;
        onChangeCb?.();
      }
    }, 900);
  }

  async function browse(path) {
    const dirBox = dlg?.querySelector('[data-hq-dir]');
    if (!dirBox) return;
    dirBox.innerHTML = '<p class="note">Reading folder…</p>';
    try {
      const data = await req('/api/mymods/hq/ls', {path: path || ''});
      renderDir(dirBox, data);
    } catch (e) {
      dirBox.innerHTML = `<div class="callout warn">Could not read path: ${esc(e.message)}</div>`;
    }
  }

  async function openDialog(onChange) {
    if (onChange) onChangeCb = onChange;
    if (!dlg) {
      dlg = document.createElement('dialog');
      dlg.className = 'vc-theme-dlg';
      dlg.setAttribute('aria-labelledby', 'vc-hq-h');
      dlg.innerHTML = `
        <div class="vc-theme-head">
          <h2 id="vc-hq-h">Import Local HQ 3D Car Models</h2>
          <button type="button" class="btn small quiet" data-hq-close aria-label="Close">✕</button>
        </div>
        <div class="vc-theme-body">
          <p class="note" style="margin:0">Import your own high-quality car GLB pack from a folder or zip on this PC (loopback only; never bundled in releases).</p>
          <div data-hq-job></div>
          <div data-hq-dir></div>
        </div>
        <div class="vc-theme-foot">
          <span class="note">Stored locally in <code>mm-hq/</code></span>
          <button type="button" class="btn small primary" data-hq-close>Done</button>
        </div>`;
      dlg.addEventListener('click', async e => {
        if (e.target.closest('[data-hq-close]') || e.target === dlg) { dlg.close(); return; }
        const go = e.target.closest('[data-hq-go]');
        if (go) { browse(go.dataset.hqGo); return; }
        if (e.target.closest('[data-hq-open]')) {
          browse(dlg.querySelector('[data-hq-path]')?.value || '');
          return;
        }
        const imp = e.target.closest('[data-hq-import]');
        if (imp) {
          try {
            const st = await req('/api/mymods/hq/import', {path: imp.dataset.hqImport});
            lastStatus = st;
            renderJob(dlg.querySelector('[data-hq-job]'), st);
            startPoll();
          } catch (err) {
            renderJob(dlg.querySelector('[data-hq-job]'), {state: 'error', error: err.message});
          }
        }
      });
      document.body.appendChild(dlg);
    }
    const st = await refreshStatus();
    renderJob(dlg.querySelector('[data-hq-job]'), st);
    if (st.state === 'running') startPoll();
    browse('');
    if (!dlg.open) dlg.showModal();
  }

  refreshStatus();

  window.VCMmHq = {
    openDialog,
    refreshStatus,
    hqUrlFor,
    toggleUse,
    isEnabled: () => useHq,
    status: () => lastStatus,
  };
})();
