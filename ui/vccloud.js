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
  let state = {
    vault_key: '',
    backups: [],
    local: [],
    recent: [],
    total_bytes: 0,
    totp_enabled: false,
    totp_setup: null,
    query: '',
    tab: 'cloud',
    loading: false,
    error: '',
    msg: '',
    dialog: null, // {type: 'switch-key'|'recover-key'|'totp-code'|'confirm-delete', ...}
  };

  function ensureModal() {
    if (modal) return modal;
    const style = document.createElement('style');
    style.textContent = `
      .vcc-backdrop{position:fixed;inset:0;z-index:9990;background:rgba(4,7,16,.78);backdrop-filter:blur(10px);display:none;align-items:center;justify-content:center;padding:16px}
      .vcc-backdrop.is-open{display:flex}
      .vcc-card{position:relative;width:min(780px,96vw);max-height:90vh;overflow:auto;border-radius:18px;background:linear-gradient(180deg,rgba(15,22,42,.97),rgba(8,12,24,.98));border:1px solid rgba(255,255,255,.12);box-shadow:0 28px 80px rgba(0,0,0,.65);color:#eef2ff;padding:22px 24px;font-family:inherit}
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
      .vcc-sheet-wrap{position:fixed;inset:0;z-index:9995;background:rgba(4,7,16,.72);backdrop-filter:blur(8px);display:flex;align-items:center;justify-content:center;padding:16px}
      .vcc-sheet{width:min(460px,94vw);border-radius:16px;background:linear-gradient(180deg,rgba(18,26,50,.99),rgba(10,14,28,.99));border:1px solid rgba(103,232,249,.32);box-shadow:0 24px 70px rgba(0,0,0,.78),0 0 0 1px rgba(255,62,165,.12);padding:20px 22px;color:#eef2ff}
      .vcc-sheet.is-danger{border-color:rgba(244,63,94,.42);box-shadow:0 24px 70px rgba(0,0,0,.78),0 0 0 1px rgba(244,63,94,.16)}
      .vcc-sheet h3{margin:0;font-size:16px;font-weight:800;letter-spacing:-.01em;color:#fff}
      .vcc-sheet-sub{margin:6px 0 14px;font-size:12.5px;line-height:1.45;color:#a5b6d4}
      .vcc-field{margin-bottom:12px}
      .vcc-field label{display:block;font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:.07em;color:#9eb0d0;margin-bottom:5px}
      .vcc-input{width:100%;box-sizing:border-box;padding:10px 12px;border-radius:10px;border:1px solid rgba(255,255,255,.16);background:rgba(5,8,18,.9);color:#fff;font:600 13.5px inherit;outline:none;transition:border-color .15s,box-shadow .15s}
      .vcc-input:focus{border-color:rgba(103,232,249,.65);box-shadow:0 0 0 3px rgba(34,211,238,.16)}
      .vcc-input.mono{font:700 14px ui-monospace,Consolas,monospace;letter-spacing:.06em;color:#67e8f9}
      .vcc-input.totp{font:800 20px ui-monospace,Consolas,monospace;letter-spacing:.28em;text-align:center;color:#fff;padding:11px 12px}
      .vcc-sheet-err{padding:8px 10px;border-radius:9px;background:rgba(244,63,94,.15);border:1px solid rgba(244,63,94,.36);color:#fda4af;font-size:12px;margin-bottom:12px}
      .vcc-sheet-foot{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-top:16px}
      .vcc-sheet-btns{display:flex;gap:8px;margin-left:auto}
      .vcc-sheet-alt{margin-top:14px;padding-top:12px;border-top:1px solid rgba(255,255,255,.08);display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;font-size:12px;color:#94a3b8}
      .vcc-link{background:none;border:none;padding:0;color:#67e8f9;font:700 12px inherit;cursor:pointer;text-decoration:underline;text-underline-offset:3px}
      .vcc-link:hover{color:#ffd4ec}
      .vcc-btn-danger{background:linear-gradient(135deg,#e11d48,#be123c)!important;border-color:rgba(251,113,133,.5)!important;color:#fff!important}
    `;
    document.head.appendChild(style);
    modal = document.createElement('div');
    modal.className = 'vcc-backdrop';
    modal.setAttribute('data-no-i18n', '');
    modal.addEventListener('click', ev => { if (ev.target === modal && !state.dialog) close(); });
    document.addEventListener('keydown', ev => {
      if (ev.key === 'Escape' && modal?.classList.contains('is-open')) {
        if (state.dialog) { state.dialog = null; render(); }
        else close();
      }
    });
    document.body.appendChild(modal);
    return modal;
  }

  function close() {
    state.dialog = null;
    if (modal) modal.classList.remove('is-open');
  }

  function openDialog(dlg) {
    state.dialog = Object.assign({error: '', busy: false}, dlg);
    render();
    requestAnimationFrame(() => {
      const inp = modal?.querySelector('#vcc-dlg-key, #vcc-dlg-totp');
      if (inp) { inp.focus(); inp.select?.(); }
    });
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

  function renderDialog() {
    const d = state.dialog;
    if (!d) return '';
    if (d.type === 'switch-key') {
      return `
        <div class="vcc-sheet-wrap" data-vcc-sheet="backdrop">
          <div class="vcc-sheet" role="dialog" aria-modal="true" aria-label="Switch Vault Key">
            <h3>🔑 Switch or Import Vault Key</h3>
            <p class="vcc-sheet-sub">Paste your Personal Vault Key from another PC or load your saved <code>ViceCustom-Vault-Key.txt</code> backup file.</p>
            ${d.error ? `<div class="vcc-sheet-err">${esc(d.error)}</div>` : ''}
            <div class="vcc-field">
              <label for="vcc-dlg-key">Personal Vault Key</label>
              <input type="text" id="vcc-dlg-key" class="vcc-input mono" placeholder="VC-XXXX-XXXX-XXXX-XXXX" value="${esc(d.value || '')}" autocomplete="off" spellcheck="false">
              ${state.vault_key ? `<div style="font-size:11px;color:#7f93b8;margin-top:5px">Current key: <code>${esc(state.vault_key)}</code></div>` : ''}
            </div>
            <div class="vcc-sheet-foot">
              <input type="file" id="vcc-dlg-keyfile" accept=".txt,text/plain" style="display:none">
              <button type="button" class="btn small quiet" data-vcc="dlg-load-file" ${d.busy ? 'disabled' : ''}>📄 Load .txt</button>
              <div class="vcc-sheet-btns">
                <button type="button" class="btn small quiet" data-vcc="dlg-cancel" ${d.busy ? 'disabled' : ''}>Cancel</button>
                <button type="button" class="btn small primary" data-vcc="dlg-submit" ${d.busy ? 'disabled' : ''}>${d.busy ? 'Switching…' : 'Switch Vault'}</button>
              </div>
            </div>
            <div class="vcc-sheet-alt">
              <span>Lost your Vault Key?</span>
              <button type="button" class="vcc-link" data-vcc="dlg-to-recover">🔐 Recover with Google Authenticator →</button>
            </div>
          </div>
        </div>
      `;
    }
    if (d.type === 'recover-key') {
      return `
        <div class="vcc-sheet-wrap" data-vcc-sheet="backdrop">
          <div class="vcc-sheet" role="dialog" aria-modal="true" aria-label="Recover Lost Vault Key">
            <h3>🔐 Recover Lost Vault Key</h3>
            <p class="vcc-sheet-sub">Enter the current 6-digit code from your <strong>Google Authenticator</strong> app. If 2FA was enabled on your vault, Vice Custom Cloud will locate and restore your Vault Key automatically.</p>
            ${d.error ? `<div class="vcc-sheet-err">${esc(d.error)}</div>` : ''}
            <div class="vcc-field">
              <label for="vcc-dlg-totp">6-Digit Authenticator Code</label>
              <input type="text" id="vcc-dlg-totp" class="vcc-input totp" inputmode="numeric" maxlength="6" placeholder="123456" value="${esc(d.code || '')}" autocomplete="one-time-code">
            </div>
            <div class="vcc-field">
              <label for="vcc-dlg-hint">Vault Key Prefix (Optional)</label>
              <input type="text" id="vcc-dlg-hint" class="vcc-input mono" placeholder="e.g. VC-9550 (only needed if multiple matches)" value="${esc(d.hint || '')}" autocomplete="off" spellcheck="false">
            </div>
            <div class="vcc-sheet-foot">
              <button type="button" class="btn small quiet" data-vcc="dlg-to-switch" ${d.busy ? 'disabled' : ''}>← Back</button>
              <div class="vcc-sheet-btns">
                <button type="button" class="btn small quiet" data-vcc="dlg-cancel" ${d.busy ? 'disabled' : ''}>Cancel</button>
                <button type="button" class="btn small primary" data-vcc="dlg-submit" ${d.busy ? 'disabled' : ''}>${d.busy ? 'Recovering…' : 'Recover Vault Key'}</button>
              </div>
            </div>
          </div>
        </div>
      `;
    }
    if (d.type === 'totp-code') {
      return `
        <div class="vcc-sheet-wrap" data-vcc-sheet="backdrop">
          <div class="vcc-sheet" role="dialog" aria-modal="true" aria-label="Google Authenticator Verification">
            <h3>🔐 ${esc(d.title || 'Authenticator Code Required')}</h3>
            <p class="vcc-sheet-sub">${esc(d.subtitle || 'Enter the 6-digit code from your Google Authenticator app to continue.')}</p>
            ${d.error ? `<div class="vcc-sheet-err">${esc(d.error)}</div>` : ''}
            <div class="vcc-field">
              <label for="vcc-dlg-totp">6-Digit Authenticator Code</label>
              <input type="text" id="vcc-dlg-totp" class="vcc-input totp" inputmode="numeric" maxlength="6" placeholder="123456" value="${esc(d.code || '')}" autocomplete="one-time-code">
            </div>
            <div class="vcc-sheet-foot">
              <div class="vcc-sheet-btns">
                <button type="button" class="btn small quiet" data-vcc="dlg-cancel" ${d.busy ? 'disabled' : ''}>Cancel</button>
                <button type="button" class="btn small primary" data-vcc="dlg-submit" ${d.busy ? 'disabled' : ''}>${d.busy ? 'Verifying…' : esc(d.confirmText || 'Continue')}</button>
              </div>
            </div>
          </div>
        </div>
      `;
    }
    if (d.type === 'confirm-delete') {
      return `
        <div class="vcc-sheet-wrap" data-vcc-sheet="backdrop">
          <div class="vcc-sheet is-danger" role="dialog" aria-modal="true" aria-label="Delete Cloud Backup">
            <h3>🗑 Delete Cloud Backup?</h3>
            <p class="vcc-sheet-sub">Permanently delete <strong>${esc(d.label || d.id)}</strong> from Vice Custom Cloud? This cannot be undone.</p>
            ${d.error ? `<div class="vcc-sheet-err">${esc(d.error)}</div>` : ''}
            ${state.totp_enabled ? `
              <div class="vcc-field">
                <label for="vcc-dlg-totp">6-Digit Authenticator Code</label>
                <input type="text" id="vcc-dlg-totp" class="vcc-input totp" inputmode="numeric" maxlength="6" placeholder="123456" value="${esc(d.code || '')}" autocomplete="one-time-code">
              </div>
            ` : ''}
            <div class="vcc-sheet-foot">
              <div class="vcc-sheet-btns">
                <button type="button" class="btn small quiet" data-vcc="dlg-cancel" ${d.busy ? 'disabled' : ''}>Cancel</button>
                <button type="button" class="btn small primary vcc-btn-danger" data-vcc="dlg-submit" ${d.busy ? 'disabled' : ''}>${d.busy ? 'Deleting…' : 'Delete Permanently'}</button>
              </div>
            </div>
          </div>
        </div>
      `;
    }
    return '';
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
            <button type="button" class="btn small quiet" data-vcc="recover-key">🔐 Recover Lost Key</button>
          </div>
        </div>

        <div class="vcc-2fa">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap">
            <div>
              <strong style="font-size:13px">${state.totp_enabled ? '🔐 Google Authenticator (2FA) Active' : '🔐 Protect &amp; Back Up Vault with Google Authenticator (Optional 2FA)'}</strong>
              <div style="font-size:11.5px;color:#b4c4e0;margin-top:2px">${state.totp_enabled ? 'A 6-digit Authenticator code protects restores &amp; deletes, and lets you recover your Vault Key if you ever lose it.' : 'Scan a QR code in Google Authenticator, Authy, or Apple Passwords to lock restores &amp; deletes — and recover your Vault Key if lost.'}</div>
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
                    <button type="button" class="btn small" data-vcc="download" data-id="${esc(b.id)}" data-label="${esc(b.label || b.id)}" ${state.loading ? 'disabled' : ''}>Save .zip</button>
                    <button type="button" class="btn small quiet" data-vcc="delete" data-id="${esc(b.id)}" data-label="${esc(b.label || b.id)}" ${state.loading ? 'disabled' : ''}>Delete</button>
                  </div>
                </div>
              `).join('');
            })()}
          </div>
        </div>
        ` : ''}
      </div>
      ${renderDialog()}
    `;
    el.querySelectorAll('[data-vcc]').forEach(btn => {
      btn.addEventListener('click', () => handleAction(btn));
    });
    const sheetBg = el.querySelector('[data-vcc-sheet="backdrop"]');
    if (sheetBg) {
      sheetBg.addEventListener('click', ev => {
        if (ev.target === sheetBg && !state.dialog?.busy) { state.dialog = null; render(); }
      });
    }
    el.querySelectorAll('#vcc-dlg-key, #vcc-dlg-totp, #vcc-dlg-hint').forEach(inp => {
      inp.addEventListener('keydown', ev => {
        if (ev.key === 'Enter') { ev.preventDefault(); submitDialog(); }
      });
    });
    const keyFileIn = el.querySelector('#vcc-dlg-keyfile');
    if (keyFileIn) {
      keyFileIn.addEventListener('change', async () => {
        const file = keyFileIn.files && keyFileIn.files[0];
        if (!file) return;
        const txt = await file.text().catch(() => '');
        const m = txt.match(/VC-[A-F0-9]{4}-[A-F0-9]{4}-[A-F0-9]{4}-[A-F0-9]{4}/i);
        const key = m ? m[0].toUpperCase() : (txt.trim().split(/\r?\n/)[0] || '').trim();
        if (state.dialog) {
          state.dialog.value = key;
          state.dialog.error = key ? '' : 'Could not find a VC-XXXX-XXXX-XXXX-XXXX key in that file.';
          render();
          modal?.querySelector('#vcc-dlg-key')?.focus();
        }
      });
    }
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

  async function runRestore(id, label, totp = '') {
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
  }

  function runDownload(id, totp = '') {
    const q = new URLSearchParams({id});
    if (totp) q.set('totp', totp);
    const a = document.createElement('a');
    a.href = '/api/cloud/download?' + q.toString();
    a.download = `ViceCustom-Cloud-${id.slice(0, 8)}.zip`;
    document.body.appendChild(a);
    a.click();
    a.remove();
  }

  async function submitDialog() {
    const d = state.dialog;
    if (!d || d.busy) return;

    if (d.type === 'switch-key') {
      const k = (modal?.querySelector('#vcc-dlg-key')?.value || '').trim();
      d.value = k;
      if (!k) { d.error = 'Please paste a Vault Key or load your .txt backup file.'; render(); return; }
      d.busy = true; d.error = ''; render();
      try {
        await api('/api/cloud/vault', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({vault_key: k})});
        state.dialog = null;
        await refresh(true);
        state.tab = 'cloud';
        state.msg = `Switched Vault Key! Loaded ${state.backups.length} cloud backup${state.backups.length === 1 ? '' : 's'}.`;
        render();
      } catch (e) {
        d.busy = false; d.error = e.message; render();
      }
      return;
    }

    if (d.type === 'recover-key') {
      const code = (modal?.querySelector('#vcc-dlg-totp')?.value || '').replace(/\D+/g, '');
      const hint = (modal?.querySelector('#vcc-dlg-hint')?.value || '').trim();
      d.code = code; d.hint = hint;
      if (!/^\d{6}$/.test(code)) { d.error = 'Enter the 6-digit code shown in Google Authenticator.'; render(); return; }
      d.busy = true; d.error = ''; render();
      try {
        const res = await api('/api/cloud/recover', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({code, hint}),
        });
        state.dialog = null;
        await refresh(true);
        state.tab = 'cloud';
        state.msg = `Recovered Vault Key ${res.vault_key}! Loaded ${state.backups.length} cloud backup${state.backups.length === 1 ? '' : 's'}.`;
        render();
      } catch (e) {
        d.busy = false; d.error = e.message; render();
      }
      return;
    }

    if (d.type === 'totp-code') {
      const code = (modal?.querySelector('#vcc-dlg-totp')?.value || '').replace(/\D+/g, '');
      d.code = code;
      if (!/^\d{6}$/.test(code)) { d.error = 'Enter the 6-digit code shown in Google Authenticator.'; render(); return; }
      if (d.action === 'download') {
        const id = d.id;
        state.dialog = null; render();
        runDownload(id, code);
        return;
      }
      if (d.action === 'restore') {
        const id = d.id, label = d.label || '';
        state.dialog = null;
        await runRestore(id, label, code);
        return;
      }
      if (d.action === 'totp-disable') {
        d.busy = true; d.error = ''; render();
        try {
          await api('/api/cloud/totp', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({action: 'disable', code})});
          state.dialog = null;
          state.totp_enabled = false;
          state.msg = 'Google Authenticator (2FA) disabled.';
          render();
        } catch (e) {
          d.busy = false; d.error = e.message; render();
        }
        return;
      }
    }

    if (d.type === 'confirm-delete') {
      let totp = '';
      if (state.totp_enabled) {
        totp = (modal?.querySelector('#vcc-dlg-totp')?.value || '').replace(/\D+/g, '');
        d.code = totp;
        if (!/^\d{6}$/.test(totp)) { d.error = 'Enter your 6-digit Google Authenticator code to delete this backup.'; render(); return; }
      }
      d.busy = true; d.error = ''; render();
      try {
        await api('/api/cloud/delete', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({id: d.id, totp})});
        state.dialog = null;
        state.msg = 'Backup deleted from Vice Custom Cloud.';
        await refresh(true);
      } catch (e) {
        d.busy = false; d.error = e.message; render();
      }
    }
  }

  async function handleAction(btn) {
    const act = btn.dataset.vcc;
    if (act === 'close') { close(); return; }
    if (act === 'dlg-cancel') { state.dialog = null; render(); return; }
    if (act === 'dlg-submit') { submitDialog(); return; }
    if (act === 'dlg-load-file') { modal?.querySelector('#vcc-dlg-keyfile')?.click(); return; }
    if (act === 'dlg-to-recover') { openDialog({type: 'recover-key'}); return; }
    if (act === 'dlg-to-switch') { openDialog({type: 'switch-key'}); return; }
    if (act === 'tab') { state.tab = btn.dataset.tab || 'cloud'; render(); return; }
    if (act === 'pick-file') { modal?.querySelector('#vcc-file-in')?.click(); return; }
    if (act === 'download') {
      const id = btn.dataset.id, label = btn.dataset.label || id;
      if (state.totp_enabled) {
        openDialog({
          type: 'totp-code',
          action: 'download',
          id,
          label,
          title: 'Download Cloud Backup (.zip)',
          subtitle: `Enter your 6-digit Google Authenticator code to download "${label}".`,
          confirmText: '⬇ Download .zip',
        });
        return;
      }
      runDownload(id);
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
        '  2. Click "Use Another Key" and paste or load this file',
        '  3. Click "Restore" on any saved backup',
        '',
        'If Google Authenticator (2FA) is enabled, you will also',
        'need the 6-digit code from your Authenticator app (and you',
        'can use Google Authenticator to recover your Vault Key if lost).',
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
        state.msg = 'Google Authenticator (2FA) is now active! Your Vault Key can also be recovered with your Authenticator.';
      } catch (e) { state.error = e.message; }
      finally { state.loading = false; render(); }
      return;
    }
    if (act === 'totp-disable') {
      openDialog({
        type: 'totp-code',
        action: 'totp-disable',
        title: 'Disable Google Authenticator (2FA)',
        subtitle: 'Enter your current 6-digit Google Authenticator code to turn off 2FA on this vault.',
        confirmText: 'Disable 2FA',
      });
      return;
    }
    if (act === 'set-key') {
      openDialog({type: 'switch-key'});
      return;
    }
    if (act === 'recover-key') {
      openDialog({type: 'recover-key'});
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
      if (state.totp_enabled) {
        openDialog({
          type: 'totp-code',
          action: 'restore',
          id,
          label,
          title: 'Restore Cloud Backup',
          subtitle: `Enter your 6-digit Google Authenticator code to restore "${label || id}".`,
          confirmText: '↓ Restore Save',
        });
        return;
      }
      await runRestore(id, label);
      return;
    }
    if (act === 'delete') {
      const id = btn.dataset.id, label = btn.dataset.label || id;
      openDialog({type: 'confirm-delete', id, label});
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
