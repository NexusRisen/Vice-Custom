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
  let state = {vault_key: '', backups: [], local: [], recent: [], total_bytes: 0, totp_enabled: false, totp_setup: null, query: '', tab: 'cloud', loading: false, error: '', msg: ''};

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
      .vcc-2fa{padding:12px 14px;border-radius:12px;background:rgba(167,139,250,.08);border:1px solid rgba(167,139,250,.28);margin-bottom:16px}
      .vcc-qr-box{display:flex;gap:14px;align-items:center;flex-wrap:wrap;margin-top:10px}
      .vcc-qr-svg{width:144px;height:144px;background:#fff;padding:8px;border-radius:10px;flex-shrink:0}
      .vcc-qr-svg svg{width:100%;height:100%;display:block}
      .vcc-code-in{padding:7px 10px;border-radius:9px;border:1px solid rgba(255,255,255,.18);background:rgba(5,8,16,.85);color:#fff;font:700 14px ui-monospace,Consolas,monospace;width:120px;letter-spacing:.15em;text-align:center}
      .vcc-tabs{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:14px;border-bottom:1px solid rgba(255,255,255,.08);padding-bottom:10px}
      .vcc-tab{padding:7px 13px;border-radius:10px;border:1px solid rgba(255,255,255,.1);background:rgba(255,255,255,.04);color:#b4c4e0;font:700 12.5px inherit;cursor:pointer}
      .vcc-tab.is-on{background:linear-gradient(135deg,rgba(255,62,165,.24),rgba(34,211,238,.22));border-color:rgba(103,232,249,.45);color:#fff}
      .vcc-search{padding:6px 10px;border-radius:9px;border:1px solid rgba(255,255,255,.14);background:rgba(5,8,16,.8);color:#fff;font:12.5px inherit;width:190px}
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
      state.recent = d.recent || [];
      state.total_bytes = d.total_bytes || 0;
      state.totp_enabled = !!d.totp_enabled;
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

        <div class="vcc-tabs">
          <button type="button" class="vcc-tab ${state.tab === 'cloud' ? 'is-on' : ''}" data-vcc="tab" data-tab="cloud">☁️ Cloud Saves (${state.backups.length})</button>
          <button type="button" class="vcc-tab ${state.tab === 'upload' ? 'is-on' : ''}" data-vcc="tab" data-tab="upload">⬆ Upload Saves</button>
          <button type="button" class="vcc-tab ${state.tab === 'security' ? 'is-on' : ''}" data-vcc="tab" data-tab="security">🔐 Vault Key &amp; 2FA</button>
        </div>

        ${state.tab === 'security' ? `
        <div class="vcc-vault">
          <div>
            <div style="font-size:11px;text-transform:uppercase;letter-spacing:.08em;color:#9eb0d0;font-weight:700;margin-bottom:4px">Your Personal Vault Key (save this to restore on a new PC)</div>
            <div class="vcc-vault-code">${esc(state.vault_key || 'Generating…')}</div>
          </div>
          <div class="vcc-actions">
            <button type="button" class="btn small" data-vcc="copy-key">Copy Key</button>
            <button type="button" class="btn small" data-vcc="save-key-file">⬇ Save Key (.txt)</button>
            <button type="button" class="btn small quiet" data-vcc="set-key">Use Another Key</button>
          </div>
        </div>

        <div class="vcc-2fa">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap">
            <div>
              <strong style="font-size:13px">${state.totp_enabled ? '🔐 Google Authenticator (2FA) Active' : '🔐 Protect Vault with Google Authenticator (Optional 2FA)'}</strong>
              <div style="font-size:11.5px;color:#b4c4e0;margin-top:2px">${state.totp_enabled ? 'A 6-digit Authenticator code is required to download, restore, or delete backups.' : 'Scan a QR code in Google Authenticator, Authy, or Apple Passwords to lock restores &amp; deletes.'}</div>
            </div>
            <div class="vcc-actions">
              ${state.totp_enabled
                ? `<button type="button" class="btn small quiet" data-vcc="totp-disable" ${state.loading ? 'disabled' : ''}>Disable 2FA</button>`
                : `<button type="button" class="btn small" data-vcc="totp-setup" ${state.loading ? 'disabled' : ''}>Set up Authenticator</button>`}
            </div>
          </div>
          ${state.totp_setup ? `
            <div class="vcc-qr-box">
              <div class="vcc-qr-svg">${window.SGQR ? window.SGQR.svg(state.totp_setup.otpauth_uri, 'Google Authenticator QR') : ''}</div>
              <div style="flex:1;min-width:200px">
                <div style="font-size:12px;color:#dbe7ff;margin-bottom:6px">1. Scan this QR code with <strong>Google Authenticator</strong> (or enter key manually: <code>${esc(state.totp_setup.secret)}</code>).</div>
                <div style="font-size:12px;color:#dbe7ff;margin-bottom:8px">2. Enter the 6-digit code shown in your app to confirm:</div>
                <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
                  <input type="text" id="vcc-totp-code" class="vcc-code-in" inputmode="numeric" maxlength="6" placeholder="123456">
                  <button type="button" class="btn small primary" data-vcc="totp-enable">Confirm &amp; Enable</button>
                  <button type="button" class="btn small quiet" data-vcc="totp-cancel">Cancel</button>
                </div>
              </div>
            </div>
          ` : ''}
        </div>
        ` : ''}

        ${state.tab === 'upload' ? `
        <div class="vcc-sec" style="margin-top:0">
          <h3><span>Upload Any Save File From This PC</span><span style="font-weight:500;text-transform:none">sdimg_*, SARC*, memory.dat, or .zip</span></h3>
          <div class="vcc-row">
            <div>
              <div class="vcc-row-title">Pick a save file to store in Vice Custom Cloud</div>
              <div class="vcc-row-meta">Up to 128 MB per backup · Unlimited backups</div>
            </div>
            <div class="vcc-actions">
              <input type="file" id="vcc-file-in" style="display:none">
              <button type="button" class="btn small primary" data-vcc="pick-file" ${state.loading ? 'disabled' : ''}>📁 Choose Save File…</button>
            </div>
          </div>
        </div>

        <div class="vcc-sec">
          <h3><span>Recent Saves (${state.recent.length})</span><span style="font-weight:500;text-transform:none">Edited, PS5, Xbox &amp; Original Backups</span></h3>
          <div class="vcc-list">
            ${state.recent.length ? state.recent.slice(0, 10).map(r => `
              <div class="vcc-row">
                <div>
                  <div class="vcc-row-title">${esc(r.label)}</div>
                  <div class="vcc-row-meta">${esc(r.actionLabel || 'Saved copy')} · ${esc(r.innerName)} · ${fmtBytes(r.size)} · ${esc(fmtDate(r.timestamp))}</div>
                </div>
                <div class="vcc-actions">
                  <button type="button" class="btn small primary" data-vcc="upload-recent" data-id="${esc(r.id)}" data-label="${esc(r.label)}" ${state.loading ? 'disabled' : ''}>☁️ Send to Cloud</button>
                </div>
              </div>
            `).join('') : '<div class="vcc-empty">No recent saves yet. Edit or download a save to see it here.</div>'}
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
            `).join('') : '<div class="vcc-empty">No local PS5 story downloads found yet.</div>'}
          </div>
        </div>
        ` : ''}

        ${state.tab === 'cloud' ? `
        <div class="vcc-sec" style="margin-top:0">
          <h3>
            <span>Your Cloud Vault (${state.backups.length}) · ${fmtBytes(state.total_bytes)} · Unlimited</span>
            <span style="display:inline-flex;gap:6px;align-items:center">
              <input type="search" id="vcc-q" class="vcc-search" placeholder="Search cloud saves…" value="${esc(state.query)}">
              <button type="button" class="btn small quiet" data-vcc="refresh" ${state.loading ? 'disabled' : ''}>↻</button>
            </span>
          </h3>
          <div class="vcc-list">
            ${(() => {
              const q = (state.query || '').trim().toLowerCase();
              const list = q ? state.backups.filter(b => `${b.label || ''} ${b.title || ''} ${b.id || ''}`.toLowerCase().includes(q)) : state.backups;
              if (state.loading && !state.backups.length) return '<div class="vcc-empty">Connecting to Vice Custom Cloud…</div>';
              if (!list.length) return `<div class="vcc-empty">${q ? 'No matching cloud saves.' : 'No cloud backups yet — click <strong>⬆ Upload Saves</strong> above to back up a save!'}</div>`;
              return list.map(b => `
                <div class="vcc-row">
                  <div>
                    <div class="vcc-row-title">${esc(b.label || b.id)}</div>
                    <div class="vcc-row-meta">${esc(fmtDate(b.created_at))} · ${b.slots || 0} slot${b.slots === 1 ? '' : 's'} · ${fmtBytes(b.bytes)} · ${esc(b.title || 'PPSA01547')} · sha:${esc((b.sha256 || '').slice(0, 8))}</div>
                  </div>
                  <div class="vcc-actions">
                    <button type="button" class="btn small primary" data-vcc="restore" data-id="${esc(b.id)}" data-label="${esc(b.label || b.id)}" ${state.loading ? 'disabled' : ''}>↓ Restore</button>
                    <button type="button" class="btn small" data-vcc="download" data-id="${esc(b.id)}" ${state.loading ? 'disabled' : ''}>Save .zip</button>
                    <button type="button" class="btn small quiet" data-vcc="delete" data-id="${esc(b.id)}" ${state.loading ? 'disabled' : ''}>Delete</button>
                  </div>
                </div>
              `).join('');
            })()}
          </div>
        </div>
        ` : ''}
      </div>
    `;
    el.querySelectorAll('[data-vcc]').forEach(btn => {
      btn.addEventListener('click', () => handleAction(btn));
    });
    const qIn = el.querySelector('#vcc-q');
    if (qIn) {
      qIn.addEventListener('input', () => { state.query = qIn.value; render(); const again = modal?.querySelector('#vcc-q'); if (again) { again.focus(); again.setSelectionRange(again.value.length, again.value.length); } });
    }
    const fIn = el.querySelector('#vcc-file-in');
    if (fIn) {
      fIn.addEventListener('change', async () => {
        const file = fIn.files && fIn.files[0];
        if (!file) return;
        state.loading = true; state.error = ''; state.msg = `Uploading "${file.name}" to Vice Custom Cloud…`; render();
        try {
          const buf = await file.arrayBuffer();
          const bytes = new Uint8Array(buf);
          let bin = '';
          for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
          const b64 = btoa(bin);
          const d = await api('/api/cloud/upload-raw', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({filename: file.name, label: file.name, data_b64: b64}),
          });
          state.tab = 'cloud';
          state.msg = `Uploaded "${d.backup?.label || file.name}" to Vice Custom Cloud!`;
          await refresh(true);
        } catch (e) {
          state.error = e.message; state.msg = ''; state.loading = false; render();
        }
      });
    }
  }

  async function handleAction(btn) {
    const act = btn.dataset.vcc;
    if (act === 'close') { close(); return; }
    if (act === 'tab') { state.tab = btn.dataset.tab || 'cloud'; render(); return; }
    if (act === 'pick-file') { modal?.querySelector('#vcc-file-in')?.click(); return; }
    if (act === 'download') {
      const id = btn.dataset.id;
      let totp = '';
      if (state.totp_enabled) {
        totp = (prompt('Enter your 6-digit Google Authenticator code to download this backup:', '') || '').trim();
        if (!totp) return;
      }
      const q = new URLSearchParams({id});
      if (totp) q.set('totp', totp);
      const a = document.createElement('a');
      a.href = '/api/cloud/download?' + q.toString();
      a.download = `ViceCustom-Cloud-${id.slice(0, 8)}.zip`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      return;
    }
    if (act === 'refresh') { refresh(); return; }
    if (act === 'copy-key') {
      if (state.vault_key) {
        navigator.clipboard?.writeText(state.vault_key);
        btn.textContent = 'Copied!';
        setTimeout(() => { btn.textContent = 'Copy Key'; }, 1400);
      }
      return;
    }
    if (act === 'save-key-file') {
      if (!state.vault_key) return;
      const txt = [
        '====================================================',
        '  VICE CUSTOM CLOUD — PERSONAL VAULT KEY BACKUP',
        '====================================================',
        '',
        'Vault Key: ' + state.vault_key,
        '',
        'Keep this file somewhere safe (USB drive, password manager,',
        'or cloud drive). To restore your encrypted PS5 saves on a new PC:',
        '  1. Open Vice Custom -> click "Vice Custom Cloud"',
        '  2. Click "Use Another Key" and paste the Vault Key above',
        '  3. Click "Restore" on any saved backup',
        '',
        'If Google Authenticator (2FA) is enabled, you will also',
        'need the 6-digit code from your Authenticator app.',
        '',
      ].join('\r\n');
      const blob = new Blob([txt], {type: 'text/plain;charset=utf-8'});
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'ViceCustom-Vault-Key.txt';
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      state.msg = 'Downloaded ViceCustom-Vault-Key.txt — keep it somewhere safe!';
      render();
      return;
    }
    if (act === 'totp-setup') {
      state.loading = true; state.error = ''; state.msg = ''; render();
      try {
        const d = await api('/api/cloud/totp', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({action: 'setup'})});
        state.totp_setup = {secret: d.secret, otpauth_uri: d.otpauth_uri};
      } catch (e) { state.error = e.message; }
      finally { state.loading = false; render(); }
      return;
    }
    if (act === 'totp-cancel') {
      state.totp_setup = null; render(); return;
    }
    if (act === 'totp-enable') {
      const code = (document.getElementById('vcc-totp-code')?.value || '').trim();
      if (!/^\d{6}$/.test(code)) { state.error = 'Please enter the 6-digit code from Google Authenticator.'; render(); return; }
      state.loading = true; state.error = ''; render();
      try {
        await api('/api/cloud/totp', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({action: 'enable', code})});
        state.totp_setup = null;
        state.totp_enabled = true;
        state.msg = 'Google Authenticator (2FA) is now protecting your Vice Custom Cloud vault!';
      } catch (e) { state.error = e.message; }
      finally { state.loading = false; render(); }
      return;
    }
    if (act === 'totp-disable') {
      const code = prompt('Enter your current 6-digit Google Authenticator code to disable 2FA:', '');
      if (!code || !code.trim()) return;
      state.loading = true; state.error = ''; render();
      try {
        await api('/api/cloud/totp', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({action: 'disable', code: code.trim()})});
        state.totp_enabled = false;
        state.msg = 'Google Authenticator (2FA) disabled.';
      } catch (e) { state.error = e.message; }
      finally { state.loading = false; render(); }
      return;
    }
    if (act === 'set-key') {
      const k = prompt('Paste your Vice Custom Cloud Vault Key (e.g. VC-XXXX-XXXX-XXXX-XXXX):', state.vault_key || '');
      if (!k || !k.trim()) return;
      state.loading = true; state.error = ''; state.msg = 'Switching Vault Key…'; render();
      try {
        await api('/api/cloud/vault', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({vault_key: k.trim()})});
        await refresh(true);
        state.tab = 'cloud';
        state.msg = `Switched Vault Key! Loaded ${state.backups.length} cloud backup${state.backups.length === 1 ? '' : 's'}.`;
        render();
      } catch (e) {
        state.error = e.message; state.msg = ''; state.loading = false; render();
      }
      return;
    }
    if (act === 'upload' || act === 'upload-recent') {
      const id = btn.dataset.id, label = btn.dataset.label || id;
      const body = act === 'upload-recent' ? {recent_id: id, label} : {backup: id, label};
      state.loading = true; state.error = ''; state.msg = 'Uploading backup to Vice Custom Cloud…'; render();
      try {
        const d = await api('/api/cloud/upload', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
        state.msg = `Backed up "${d.backup?.label || label}" to Vice Custom Cloud!`;
        await refresh(true);
      } catch (e) {
        state.error = e.message; state.msg = ''; state.loading = false; render();
      }
      return;
    }
    if (act === 'restore') {
      const id = btn.dataset.id, label = btn.dataset.label || '';
      let totp = '';
      if (state.totp_enabled) {
        totp = (prompt('Enter your 6-digit Google Authenticator code to restore this backup:', '') || '').trim();
        if (!totp) return;
      }
      state.loading = true; state.error = ''; state.msg = 'Downloading & verifying backup from Vice Custom Cloud…'; render();
      try {
        const d = await api('/api/cloud/restore', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({id, label, totp})});
        state.msg = d.added_to_recent
          ? `Restored into Recent Saves (${d.added_to_recent} save${d.added_to_recent === 1 ? '' : 's'} — open Recent Saves to edit!) and saved to: ${d.restored_dir}`
          : `Restored ${d.files} files safely to: ${d.restored_dir}`;
        window.VCRecentSaves?.refresh?.();
        state.loading = false; render();
      } catch (e) {
        state.error = e.message; state.msg = ''; state.loading = false; render();
      }
      return;
    }
    if (act === 'delete') {
      if (!confirm('Delete this backup from Vice Custom Cloud?')) return;
      const id = btn.dataset.id;
      let totp = '';
      if (state.totp_enabled) {
        totp = (prompt('Enter your 6-digit Google Authenticator code to delete this backup:', '') || '').trim();
        if (!totp) return;
      }
      state.loading = true; state.error = ''; state.msg = ''; render();
      try {
        await api('/api/cloud/delete', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({id, totp})});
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
