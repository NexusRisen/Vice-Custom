(() => {
  'use strict';

  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const fmtBytes = b => !b ? '0 B' : b >= 1048576 ? (b / 1048576).toFixed(1) + ' MB' : b >= 1024 ? Math.round(b / 1024) + ' KB' : b + ' B';
  const fmtDate = ts => {
    if (!ts) return '—';
    const d = new Date(ts * 1000);
    return isNaN(d) ? '—' : d.toLocaleString([], {month:'short', day:'numeric', hour:'2-digit', minute:'2-digit'});
  };

  let modal = null;
  let state = {vault_key: '', backups: [], local: [], total_bytes: 0, loading: false, error: '', msg: ''};

  function ensureModal() {
    if (modal) return modal;
    const style = document.createElement('style');
    style.textContent = `
      .vcc-backdrop{position:fixed;inset:0;z-index:9990;background:rgba(4,7,16,.78);backdrop-filter:blur(10px);display:none;align-items:center;justify-content:center;padding:16px}
      .vcc-backdrop.is-open{display:flex}
      .vcc-card{width:min(780px,96vw);max-height:90vh;overflow:auto;border-radius:18px;background:linear-gradient(180deg,rgba(15,22,42,.97),rgba(8,12,24,.98));border:1px solid rgba(255,255,255,.12);box-shadow:0 28px 80px rgba(0,0,0,.65);color:#eef2ff;padding:22px 24px;font-family:inherit}
      .vcc-head{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;padding-bottom:14px;border-bottom:1px solid rgba(255,255,255,.08);margin-bottom:16px}
      .vcc-head h2{margin:0;font-size:20px;font-weight:800;letter-spacing:-.02em;background:linear-gradient(90deg,#fff,#ffd4ec,#67e8f9);-webkit-background-clip:text;background-clip:text;color:transparent}
      .vcc-head p{margin:4px 0 0;font-size:12.5px;color:#9eb0d0}
      .vcc-close{background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.14);color:#e2ebff;border-radius:10px;padding:6px 11px;font:700 13px inherit;cursor:pointer}
      .vcc-vault{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;padding:12px 14px;border-radius:12px;background:rgba(34,211,238,.08);border:1px solid rgba(34,211,238,.25);margin-bottom:16px}
      .vcc-vault-code{font:700 14px/1 ui-monospace,Consolas,monospace;color:#67e8f9;letter-spacing:.04em}
      .vcc-sec{margin-top:16px}
      .vcc-sec h3{margin:0 0 8px;font-size:13px;text-transform:uppercase;letter-spacing:.08em;color:#9eb0d0;display:flex;align-items:center;justify-content:space-between}
      .vcc-list{display:flex;flex-direction:column;gap:8px}
      .vcc-row{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;padding:10px 13px;border-radius:12px;background:rgba(255,255,255,.035);border:1px solid rgba(255,255,255,.08)}
      .vcc-row-title{font-weight:700;font-size:13.5px;color:#fff}
      .vcc-row-meta{font-size:11.5px;color:#94a3b8;margin-top:2px;font-family:ui-monospace,Consolas,monospace}
      .vcc-actions{display:flex;gap:6px;flex-wrap:wrap}
      .vcc-msg{padding:9px 12px;border-radius:10px;font-size:12.5px;margin-bottom:12px}
      .vcc-msg.ok{background:rgba(52,211,153,.13);border:1px solid rgba(52,211,153,.32);color:#6ee7b7}
      .vcc-msg.err{background:rgba(244,63,94,.14);border:1px solid rgba(244,63,94,.34);color:#fda4af}
      .vcc-empty{padding:16px;text-align:center;border:1px dashed rgba(255,255,255,.12);border-radius:12px;font-size:12.5px;color:#94a3b8}
    `;
    document.head.appendChild(style);
    modal = document.createElement('div');
    modal.className = 'vcc-backdrop';
    modal.setAttribute('data-no-i18n', '');
    modal.addEventListener('click', ev => { if (ev.target === modal) close(); });
    document.body.appendChild(modal);
    return modal;
  }

  function close() {
    if (modal) modal.classList.remove('is-open');
  }

  async function api(url, opts = {}) {
    const r = await fetch(url, Object.assign({cache: 'no-store'}, opts));
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.message || d.error || ('HTTP ' + r.status));
    return d;
  }

  async function refresh(keepMsg = false) {
    state.loading = true;
    if (!keepMsg) { state.error = ''; state.msg = ''; }
    render();
    try {
      const d = await api('/api/cloud/status');
      state.vault_key = d.vault_key || '';
      state.backups = d.backups || [];
      state.local = d.local || [];
      state.total_bytes = d.total_bytes || 0;
      state.error = d.cloud_error || '';
    } catch (e) {
      state.error = e.message || 'Could not reach Vice Custom Cloud.';
    } finally {
      state.loading = false;
      render();
    }
  }

  function render() {
    const el = ensureModal();
    el.innerHTML = `
      <div class="vcc-card" role="dialog" aria-modal="true" aria-label="Vice Custom Cloud">
        <div class="vcc-head">
          <div>
            <h2>☁️ Vice Custom Cloud</h2>
            <p>Unlimited encrypted PS5 save backups on vicecustom.net — no account needed. Secured by your Personal Vault Key &amp; Ed25519.</p>
          </div>
          <button type="button" class="vcc-close" data-vcc="close">✕ Close</button>
        </div>

        ${state.msg ? `<div class="vcc-msg ok">${esc(state.msg)}</div>` : ''}
        ${state.error ? `<div class="vcc-msg err">${esc(state.error)}</div>` : ''}

        <div class="vcc-vault">
          <div>
            <div style="font-size:11px;text-transform:uppercase;letter-spacing:.08em;color:#9eb0d0;font-weight:700;margin-bottom:4px">Your Personal Vault Key (save this to restore on a new PC)</div>
            <div class="vcc-vault-code">${esc(state.vault_key || 'Generating…')}</div>
          </div>
          <div class="vcc-actions">
            <button type="button" class="btn small" data-vcc="copy-key">Copy Key</button>
            <button type="button" class="btn small quiet" data-vcc="set-key">Use Another Key</button>
            <button type="button" class="btn small quiet" data-vcc="refresh" ${state.loading ? 'disabled' : ''}>↻ Refresh</button>
          </div>
        </div>

        <div class="vcc-sec">
          <h3><span>Local PS5 Story Downloads (${state.local.length})</span><span style="font-weight:500;text-transform:none">Encrypted files only</span></h3>
          <div class="vcc-list">
            ${state.local.length ? state.local.map(l => `
              <div class="vcc-row">
                <div>
                  <div class="vcc-row-title">${esc(l.label)}</div>
                  <div class="vcc-row-meta">${esc(l.id)} · ${l.slots} slot${l.slots === 1 ? '' : 's'}</div>
                </div>
                <div class="vcc-actions">
                  <button type="button" class="btn small primary" data-vcc="upload" data-id="${esc(l.id)}" data-label="${esc(l.label)}" ${state.loading ? 'disabled' : ''}>☁️ Back up to Cloud</button>
                </div>
              </div>
            `).join('') : '<div class="vcc-empty">No local PS5 story downloads found yet. Download a save from your PS5 first, then back it up here in 1 click.</div>'}
          </div>
        </div>

        <div class="vcc-sec">
          <h3><span>Vice Custom Cloud Backups (${state.backups.length})</span><span style="font-weight:500;text-transform:none">${fmtBytes(state.total_bytes)} stored · Unlimited</span></h3>
          <div class="vcc-list">
            ${state.loading && !state.backups.length ? '<div class="vcc-empty">Connecting to Vice Custom Cloud…</div>'
              : state.backups.length ? state.backups.map(b => `
              <div class="vcc-row">
                <div>
                  <div class="vcc-row-title">${esc(b.label || b.id)}</div>
                  <div class="vcc-row-meta">${esc(fmtDate(b.created_at))} · ${b.slots || 0} slot${b.slots === 1 ? '' : 's'} · ${fmtBytes(b.bytes)} · ${esc(b.title || 'PPSA01547')}</div>
                </div>
                <div class="vcc-actions">
                  <button type="button" class="btn small" data-vcc="restore" data-id="${esc(b.id)}" ${state.loading ? 'disabled' : ''}>↓ Restore</button>
                  <button type="button" class="btn small quiet" data-vcc="delete" data-id="${esc(b.id)}" ${state.loading ? 'disabled' : ''}>Delete</button>
                </div>
              </div>
            `).join('') : '<div class="vcc-empty">No cloud backups in this vault yet.</div>'}
          </div>
        </div>
      </div>
    `;
    el.querySelectorAll('[data-vcc]').forEach(btn => {
      btn.addEventListener('click', () => handleAction(btn));
    });
  }

  async function handleAction(btn) {
    const act = btn.dataset.vcc;
    if (act === 'close') { close(); return; }
    if (act === 'refresh') { refresh(); return; }
    if (act === 'copy-key') {
      if (state.vault_key) {
        navigator.clipboard?.writeText(state.vault_key);
        btn.textContent = 'Copied!';
        setTimeout(() => { btn.textContent = 'Copy Key'; }, 1400);
      }
      return;
    }
    if (act === 'set-key') {
      const k = prompt('Paste your Vice Custom Cloud Vault Key (e.g. VC-XXXX-XXXX-XXXX-XXXX):', state.vault_key || '');
      if (!k || !k.trim()) return;
      state.loading = true; state.error = ''; state.msg = ''; render();
      try {
        await api('/api/cloud/vault', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({vault_key: k.trim()})});
        state.msg = 'Switched Vault Key! Loading your cloud backups…';
        await refresh(true);
      } catch (e) {
        state.error = e.message; state.loading = false; render();
      }
      return;
    }
    if (act === 'upload') {
      const id = btn.dataset.id, label = btn.dataset.label || id;
      state.loading = true; state.error = ''; state.msg = 'Encrypting & uploading backup to Vice Custom Cloud…'; render();
      try {
        const d = await api('/api/cloud/upload', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({backup: id, label})});
        state.msg = `Backed up "${d.backup?.label || label}" to Vice Custom Cloud!`;
        await refresh(true);
      } catch (e) {
        state.error = e.message; state.msg = ''; state.loading = false; render();
      }
      return;
    }
    if (act === 'restore') {
      const id = btn.dataset.id;
      state.loading = true; state.error = ''; state.msg = 'Downloading & verifying backup from Vice Custom Cloud…'; render();
      try {
        const d = await api('/api/cloud/restore', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({id})});
        state.msg = `Restored ${d.files} files safely to: ${d.restored_dir}`;
        state.loading = false; render();
      } catch (e) {
        state.error = e.message; state.msg = ''; state.loading = false; render();
      }
      return;
    }
    if (act === 'delete') {
      if (!confirm('Delete this backup from Vice Custom Cloud?')) return;
      const id = btn.dataset.id;
      state.loading = true; state.error = ''; state.msg = ''; render();
      try {
        await api('/api/cloud/delete', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({id})});
        state.msg = 'Backup deleted from Vice Custom Cloud.';
        await refresh(true);
      } catch (e) {
        state.error = e.message; state.loading = false; render();
      }
    }
  }

  window.VCCloud = {
    open() {
      ensureModal().classList.add('is-open');
      refresh();
    },
    close,
  };
})();
