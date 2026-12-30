// Vice Custom JB — Direct-LAN Jailbroken PS5 flow (ui/jb-ps5.js)
// Based on Save Garage JB-PS5 by chewlord76 & NotHGM (GNU GPL v3; see LICENSE & NOTICE).
(function (window, document) {
  'use strict';

  let ctx = {
    refresh: () => {},
    request: async () => ({}),
    getState: () => ({}),
    toast: () => {},
    saveDrafts: async () => {},
    hasDrafts: () => false,
  };

  const JB = {
    step: 'connect',      // 'connect' | 'edit' | 'send'
    host: '',
    port: 9024,
    elfldrPort: 9021,
    pldmgrPort: 8084,
    initialized: false,
    busy: '',             // '' | 'connect' | 'deploy' | 'peek' | 'keys' | 'open' | 'push' | 'export'
    statusMsg: '',
    statusKind: 'info',   // 'info' | 'ok' | 'err'
    health: null,
    saves: null,          // null | Array
    foundConsoles: null,  // null | Array of discovered JB PS5s
    autoDiscovered: false,
    targetPath: '',
    accountHex: '',
    confirmOverwrite: false,
  };

  const ERRORS = {
    jb_bad_host: 'Enter a valid IP address or hostname for your jailbroken PS5.',
    jb_bad_path: 'That PS5 save path is not valid.',
    jb_unreachable: 'Could not reach the Vice Custom JB payload on your PS5. Start Payload Manager (:8084) or elfldr (:9021) and click Connect & Scan Saves.',
    jb_wrong_service: 'Port answered, but it is not vicecustom-jb-ps5.elf. Click Deploy / Update Payload to start Vice Custom JB.',
    jb_elf_missing: 'The bundled vicecustom-jb-ps5.elf payload file was not found.',
    jb_elfldr_unreachable: 'Could not connect to elfldr on your PS5.',
    jb_pldmgr_unreachable: 'Could not connect to Payload Manager on your PS5.',
    jb_auto_deploy_unavailable: 'Could not auto-start the payload via elfldr (:9021) or Payload Manager (:8084). Make sure one of them is running on your PS5, or launch vicecustom-jb-ps5.elf manually.',
    jb_overwrite_not_confirmed: 'Tick the confirmation checkbox before writing back to your PS5.',
    jb_not_story: 'Only GTA VI story saves (Autosave and manual slots SARC0000–SARC0014) can be edited.',
    jb_not_open: 'No Vice Custom JB save is currently open.',
    jb_no_export: 'Build the edited ZIP export first before downloading.',
    jb_push_failed: 'The PS5 refused or failed the save write. Your original save backup is safe.',
  };

  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));

  function fmtSize(n) {
    const v = Number(n) || 0;
    if (v >= 1024 * 1024) return (v / (1024 * 1024)).toFixed(1) + ' MB';
    if (v >= 1024) return Math.round(v / 1024) + ' KB';
    return v + ' B';
  }

  function slotNiceName(s) {
    if (s.isAutosave || s.saveName === 'sdimg_sce_sdmemory') return 'Autosave';
    const m = /SARC(\d{4})/i.exec(s.saveName || s.inner || '');
    if (m) return 'Manual save ' + (parseInt(m[1], 10) + 1);
    return s.saveName || s.inner || 'Save';
  }

  function syncFromState(st) {
    const js = st?.jbPs5Status;
    if (!JB.initialized && js) {
      if (js.host) JB.host = js.host;
      if (js.port) JB.port = js.port;
      if (js.elfldrPort) JB.elfldrPort = js.elfldrPort;
      if (js.pldmgrPort) JB.pldmgrPort = js.pldmgrPort;
      JB.initialized = true;
    }
    if (JB.initialized && !JB.autoDiscovered && !JB.host && !JB.busy && !(st?.localEdit && st?.jbPs5)) {
      JB.autoDiscovered = true;
      setTimeout(() => { if (!JB.host && !JB.busy) doDiscover(true); }, 80);
    }
    if (st?.jbPs5 && !JB.targetPath) {
      JB.targetPath = st.jbPs5.ps5Path || '';
    }
    if (!st?.jbPs5 && JB.step === 'send') {
      JB.step = 'connect';
    }
  }

  function getStep(st) {
    syncFromState(st);
    const job = st?.job || {};
    if (job.status === 'running') {
      if (job.kind === 'jb-open') return 'connect';
      if (job.kind === 'jb-push' || job.kind === 'jb-export') return 'send';
    }
    if (st?.localEdit && st?.jbPs5) {
      return JB.step === 'send' ? 'send' : 'edit';
    }
    return 'connect';
  }

  function setStep(step) {
    if (!['connect', 'edit', 'send'].includes(step)) return;
    JB.step = step;
    if (step === 'send') {
      JB.confirmOverwrite = false;
      const st = ctx.getState();
      if (st?.jbPs5?.ps5Path && !JB.targetPath) JB.targetPath = st.jbPs5.ps5Path;
    }
    ctx.refresh();
  }

  function renderStatus(el, st) {
    if (!el) return;
    el.dataset.mode = 'jbps5';
    delete el.dataset.html;
    syncFromState(st);
    const js = st?.jbPs5Status || {};
    const open = st?.jbPs5;
    const host = open?.host || JB.host || js.host;
    if (open) {
      el.innerHTML = `<span class="pill" data-no-i18n><span class="dot ok"></span>Vice Custom JB · <span class="vc-priv-ip">${esc(host || 'PS5')}</span></span>`;
    } else if (JB.health && host) {
      el.innerHTML = `<span class="pill" data-no-i18n><span class="dot ok"></span>Vice Custom JB · <span class="vc-priv-ip">${esc(host)}</span></span>`;
    } else {
      el.innerHTML = `<span class="pill" data-no-i18n><span class="dot"></span>Vice Custom JB · Direct LAN</span>`;
    }
  }

  function renderRoute(routeEl, st) {
    if (!routeEl) return;
    const step = getStep(st);
    const hasOpen = !!(st?.localEdit && st?.jbPs5);
    const items = [
      {id: 'connect', n: 1, label: 'Connect & Pick Save', ok: !hasOpen || step === 'connect'},
      {id: 'edit', n: 2, label: 'Edit Save', ok: hasOpen},
      {id: 'send', n: 3, label: 'Send Back to PS5', ok: hasOpen},
    ];
    const ol = routeEl.querySelector('ol');
    if (!ol) return;
    const html = items.map(it => {
      const cur = it.id === step;
      const done = (it.id === 'connect' && hasOpen) || (it.id === 'edit' && step === 'send');
      const cls = cur ? 'current' : done ? 'done' : '';
      return `<li><button type="button" class="step ${cls}" data-jb-step="${it.id}" ${!it.ok && !cur ? 'disabled' : ''} aria-current="${cur ? 'step' : 'false'}"><span class="n">${it.n}</span>${esc(it.label)}</button></li>`;
    }).join('');
    if (ol.dataset.html !== html) {
      ol.innerHTML = html;
      ol.dataset.html = html;
      ol.style.setProperty('--count', String(items.length));
    }
  }

  function jobPanelHTML(st, kinds) {
    const job = st?.job || {};
    if (!kinds.includes(job.kind) || job.status === 'idle') return '';
    const log = (job.log || []).slice(-12).join('\n');
    if (job.status === 'running') {
      return `<div class="callout info" data-no-i18n>
        <p><strong>Working…</strong> ${esc(job.stage || 'Running')}</p>
        ${log ? `<pre class="vc-jb-log">${esc(log)}</pre>` : ''}
      </div>`;
    }
    if (job.status === 'error') {
      const msg = ERRORS[job.error?.code] || job.error?.detail || job.error?.code || 'Operation failed.';
      return `<div class="callout danger" role="alert" data-no-i18n>
        <p><strong>${esc(msg)}</strong></p>
        ${job.error?.detail && job.error.detail !== msg ? `<p class="detail">${esc(job.error.detail)}</p>` : ''}
        ${log ? `<pre class="vc-jb-log">${esc(log)}</pre>` : ''}
      </div>`;
    }
    if (job.status === 'done' && job.kind === 'jb-push') {
      const lw = st?.jbPs5?.lastWrite;
      return `<div class="callout ok" data-no-i18n>
        <p><strong>Save verified and written back to your PS5!</strong> Start GTA VI and load your slot.</p>
        ${lw?.backupPath ? `<p class="detail">PS5 pre-overwrite backup: <code class="vc-priv-path">${esc(lw.backupPath)}</code></p>` : ''}
      </div>`;
    }
    return '';
  }

  function viewConnect(st) {
    syncFromState(st);
    const js = st?.jbPs5Status || {};
    const keysReady = !!js.keysReady;
    const elfReady = !!js.elfReady;
    const busy = !!JB.busy || st?.job?.status === 'running';
    const outdated = !!js.ps5PayloadOutdated;
    const allSaves = Array.isArray(JB.saves) ? JB.saves : [];
    const gtaSaves = allSaves.filter(s => s.isGta && s.isStory);
    const otherSaves = allSaves.filter(s => !(s.isGta && s.isStory));

    return `<div class="vc-jb-wrap" data-no-i18n>
      <section class="vc-jb-hero">
        <div class="vc-jb-hero-left">
          <span class="vc-jb-kicker"><span class="vc-jb-kicker-dot" aria-hidden="true"></span>Vice Custom JB · Direct LAN</span>
          <h1 class="vc-jb-title"><span class="vc-jb-title-accent">Vice Custom JB</span> for Jailbroken PS5</h1>
          <p class="vc-jb-sub">Pull, edit, and push GTA VI story saves straight over Wi-Fi / LAN — <strong>no PS5 Data Transfer, no cloud queue, no GarlicSaves account, and no manual FTP</strong>.</p>
          <div class="vc-jb-badges">
            <span class="vc-jb-badge is-cyan">100% Local LAN (:9024)</span>
            <span class="vc-jb-badge">FW &le;13.60 &amp; 14.00–14.42</span>
            <span class="vc-jb-badge">Locked to Vice Custom</span>
          </div>
        </div>
        <div class="vc-jb-ready-box">
          <div class="vc-jb-ready-row">
            <span class="vc-jb-ready-label">GTA VI Save Keys</span>
            <span class="vc-jb-ready-val ${keysReady ? 'is-ok' : 'is-warn'}">${keysReady ? '● Ready' : '● Needed'}</span>
          </div>
          ${!keysReady ? `<button type="button" class="btn primary small vc-btn-jb" data-jb-act="fetch-keys" ${busy ? 'disabled' : ''}>${JB.busy === 'keys' ? 'Downloading keys…' : 'Download GTA VI Key File'}</button>` : ''}
          <div class="vc-jb-ready-sep"></div>
          <div class="vc-jb-ready-row">
            <span class="vc-jb-ready-label">PS5 Payload ELF</span>
            <span class="vc-jb-ready-val ${elfReady ? 'is-ok' : 'is-warn'}">${elfReady ? '● v' + esc(js.payloadVersion || '1.68.6') + ' Ready' : '● Missing'}</span>
          </div>
          <div class="vc-jb-ready-row">
            <span class="vc-jb-ready-label">Connection</span>
            <span class="vc-jb-ready-val ${JB.health ? 'is-ok' : ''}">${JB.health ? '● Connected' : 'Not scanned yet'}</span>
          </div>
        </div>
      </section>

      ${outdated ? `<div class="callout warn">
        <p><strong>Outdated PS5 payload detected</strong> (running <code>v${esc(js.ps5PayloadVersion || '?')}</code>, bundled <code>v${esc(js.payloadVersion)}</code>). Click <strong>Deploy / Update Payload</strong> under Advanced Tools to upgrade it on your PS5.</p>
      </div>` : ''}

      <div class="vc-jb-cols">
        <section class="vc-jb-card">
          <div class="vc-jb-card-head">
            <h2 class="vc-jb-card-title"><span class="vc-jb-step-num">1</span>Connect to your jailbroken PS5</h2>
          </div>
          <p class="vc-jb-desc">Start <strong>Payload Manager</strong> (<code>:8084</code>) or <strong>elfldr</strong> (<code>:9021</code>) on your PS5. Vice Custom JB automatically uploads and starts <code>vicecustom-jb-ps5.elf</code> if port <code>9024</code> isn't running yet.</p>

          <div class="vc-jb-grid">
            <div class="vc-jb-field">
              <label for="vc-jb-host">PS5 Local IP Address</label>
              <input id="vc-jb-host" class="vc-priv-ip" type="text" placeholder="192.168.1.50" value="${esc(JB.host)}" autocomplete="off" ${busy ? 'disabled' : ''}>
            </div>
            <div class="vc-jb-field">
              <label for="vc-jb-port">Payload Port</label>
              <input id="vc-jb-port" type="number" min="1" max="65535" value="${esc(JB.port)}" ${busy ? 'disabled' : ''}>
            </div>
          </div>

          <div class="vc-jb-actions">
            <button type="button" class="btn primary vc-btn-jb" data-jb-act="connect" ${busy ? 'disabled' : ''}>${JB.busy === 'connect' ? 'Connecting & scanning…' : 'Connect & Scan Saves'}</button>
            <button type="button" class="btn" data-jb-act="discover" ${busy ? 'disabled' : ''}>${JB.busy === 'discover' ? 'Scanning LAN…' : 'Find PS5 Automatically'}</button>
            ${JB.saves ? `<button type="button" class="btn quiet" data-jb-act="peek" ${busy ? 'disabled' : ''}>${JB.busy === 'peek' ? 'Reading mission names…' : 'Load mission names'}</button>` : ''}
          </div>

          ${Array.isArray(JB.foundConsoles) && JB.foundConsoles.length ? `<div class="vc-jb-found-list">
            ${JB.foundConsoles.map(c => `<button type="button" class="vc-jb-found-item${c.host === JB.host ? ' is-selected' : ''}" data-jb-pick="${esc(c.host)}" ${busy ? 'disabled' : ''}>
              <span class="vc-jb-found-main">
                <strong>${esc(c.name || 'Jailbroken PS5')}</strong>
                <code class="vc-priv-ip">${esc(c.host)}</code>
              </span>
              <span class="vc-jb-found-tags">
                ${c.jbReady ? '<span class="vc-jb-badge is-ok">Vice Custom JB :9024</span>' : ''}
                ${c.pldmgr ? '<span class="vc-jb-badge is-cyan">Payload Mgr :8084</span>' : ''}
                ${c.elfldr ? '<span class="vc-jb-badge">elfldr :9021</span>' : ''}
              </span>
            </button>`).join('')}
          </div>` : ''}

          ${JB.statusMsg ? `<div class="callout ${JB.statusKind === 'err' ? 'danger' : JB.statusKind === 'ok' ? 'ok' : 'info'}" style="margin-top:14px;"><p>${esc(JB.statusMsg)}</p></div>` : ''}

          <details class="vc-jb-adv">
            <summary>Advanced ports &amp; manual ELF tools</summary>
            <div class="vc-jb-adv-grid">
              <div class="vc-jb-field">
                <label for="vc-jb-elfldr">elfldr Port (default 9021)</label>
                <input id="vc-jb-elfldr" type="number" min="1" max="65535" value="${esc(JB.elfldrPort)}" ${busy ? 'disabled' : ''}>
              </div>
              <div class="vc-jb-field">
                <label for="vc-jb-pldmgr">Payload Manager Port (default 8084)</label>
                <input id="vc-jb-pldmgr" type="number" min="1" max="65535" value="${esc(JB.pldmgrPort)}" ${busy ? 'disabled' : ''}>
              </div>
            </div>
            <div class="vc-jb-actions">
              <button type="button" class="btn small" data-jb-act="deploy" ${busy ? 'disabled' : ''}>${JB.busy === 'deploy' ? 'Deploying ELF…' : 'Deploy / Update Payload'}</button>
              <a class="btn small quiet" href="/api/jb-ps5/elf" download="vicecustom-jb-ps5.elf">Download ELF</a>
              <button type="button" class="btn small quiet" data-jb-act="open-elf-folder">Open ELF Folder</button>
            </div>
          </details>
        </section>

        <aside class="vc-jb-card">
          <div class="vc-jb-card-head">
            <h2 class="vc-jb-card-title">How Direct-LAN Works</h2>
          </div>
          <ul class="vc-jb-checklist">
            <li><span class="vc-jb-check-i">1</span><span><strong>Zero manual FTP:</strong> Enter your PS5 IP (from <em>Settings &rarr; Network &rarr; Connection Status</em>) and click <strong>Connect &amp; Scan Saves</strong>.</span></li>
            <li><span class="vc-jb-check-i">2</span><span><strong>Read-only pulling:</strong> Opening a save mounts a temporary copy in <code>/data/vicecustom-jb/tmp</code> and writes an immutable backup ZIP on your PC first.</span></li>
            <li><span class="vc-jb-check-i">3</span><span><strong>Safe atomic push:</strong> Close GTA VI before sending back. Your PS5 saves a backup to <code>/data/vicecustom-jb/backups/</code>, remount-verifies the keystone, and swaps atomically.</span></li>
          </ul>
        </aside>
      </div>

      ${jobPanelHTML(st, ['jb-open'])}

      ${JB.saves !== null ? `<section class="vc-jb-card">
        <div class="vc-jb-card-head">
          <div>
            <h2 class="vc-jb-card-title"><span class="vc-jb-step-num">2</span>Pick a GTA VI story save</h2>
            <p class="vc-jb-desc" style="margin:6px 0 0;">Opening a save never modifies your PS5 — an immutable backup ZIP is saved on your PC first.</p>
          </div>
          <button type="button" class="btn small quiet" data-jb-act="peek" ${busy ? 'disabled' : ''}>${JB.busy === 'peek' ? 'Loading…' : 'Refresh mission names'}</button>
        </div>
        ${gtaSaves.length ? `<div class="vc-jb-slots">${gtaSaves.map(s => `
          <div class="vc-jb-slot">
            <div class="vc-jb-slot-main">
              <div class="vc-jb-slot-title">
                <span>${esc(slotNiceName(s))}</span>
                <span class="vc-jb-badge">${esc(s.inner)}</span>
                <span class="vc-jb-badge is-cyan">${esc(s.titleId)}</span>
              </div>
              ${s.subtitle ? `<div class="vc-jb-slot-mission">${esc(s.subtitle)}</div>` : ''}
              <div class="vc-jb-slot-meta">
                <span>User <code class="vc-priv-id">${esc(s.uid)}</code></span>
                <span>${esc(fmtSize(s.size))}</span>
                ${s.savedAt ? `<span>${esc(s.savedAt)}</span>` : ''}
              </div>
            </div>
            <button type="button" class="btn primary small vc-btn-jb" data-jb-open="${esc(s.path)}" ${busy || !keysReady ? 'disabled' : ''}>Open &amp; Edit</button>
          </div>`).join('')}</div>`
          : `<div class="callout info" style="margin-top:12px;"><p>No GTA VI story saves (<code>PPSA01547</code> / <code>PPSA38500</code> / <code>PPSA29660</code>) were found on this PS5 yet. Save once in GTA VI story mode and click <strong>Connect &amp; Scan Saves</strong>.</p></div>`}
        ${otherSaves.length ? `<p class="detail" style="margin-top:12px;">${otherSaves.length} non-story or other-title save image${otherSaves.length === 1 ? '' : 's'} skipped for safety.</p>` : ''}
      </section>` : ''}
    </div>`;
  }

  function viewSend(st) {
    syncFromState(st);
    const info = st?.jbPs5;
    if (!info) return viewConnect(st);
    const busy = !!JB.busy || st?.job?.status === 'running';
    const slots = (Array.isArray(JB.saves) ? JB.saves : []).filter(s => s.isGta && s.isStory);
    const hasCurrent = slots.some(s => s.path === info.ps5Path);
    const options = hasCurrent ? slots : [{path: info.ps5Path, saveName: info.saveName, inner: info.inner, titleId: info.titleId, subtitle: info.subtitle, isAutosave: info.inner === 'memory.dat'}, ...slots];
    const selectedTarget = JB.targetPath || info.ps5Path;
    const exp = info.export;
    const dirty = ctx.hasDrafts();

    return `<div class="vc-jb-wrap" data-no-i18n>
      <section class="vc-jb-hero">
        <div class="vc-jb-hero-left">
          <span class="vc-jb-kicker"><span class="vc-jb-kicker-dot" aria-hidden="true"></span>Vice Custom JB · Step 3</span>
          <h1 class="vc-jb-title">Send Save Back to <span class="vc-jb-title-accent">PS5</span></h1>
          <p class="vc-jb-sub">Rebuilds the PFS container natively on your PS5, backs up the target slot to <code>/data/vicecustom-jb/backups/</code>, remount-verifies the keystone, and swaps atomically.</p>
        </div>
        <div class="vc-jb-ready-box">
          <div class="vc-jb-ready-row">
            <span class="vc-jb-ready-label">Console</span>
            <span class="vc-jb-ready-val is-ok"><span class="vc-priv-ip">${esc(info.host)}:${esc(info.port)}</span></span>
          </div>
          <div class="vc-jb-ready-row">
            <span class="vc-jb-ready-label">Opened Slot</span>
            <span class="vc-jb-ready-val">${esc(info.inner)} · ${esc(info.titleId)}</span>
          </div>
          <div class="vc-jb-ready-sep"></div>
          <div class="vc-jb-ready-row">
            <span class="vc-jb-ready-label">Unsaved Edits</span>
            <span class="vc-jb-ready-val ${dirty ? 'is-warn' : 'is-ok'}">${dirty ? 'Auto-saved on send' : 'All saved'}</span>
          </div>
        </div>
      </section>

      <div class="vc-jb-cols">
        <section class="vc-jb-card">
          <div class="vc-jb-card-head">
            <h2 class="vc-jb-card-title"><span class="vc-jb-step-num">3</span>Target PS5 Slot</h2>
            <button type="button" class="btn small quiet" data-jb-act="refresh-slots" ${busy ? 'disabled' : ''}>${JB.busy === 'connect' ? 'Refreshing…' : 'Refresh PS5 slots'}</button>
          </div>

          <div class="vc-jb-field" style="margin-bottom:14px;">
            <label for="vc-jb-target">PS5 Slot to Write</label>
            <select id="vc-jb-target" ${busy ? 'disabled' : ''}>
              ${options.map(s => `<option value="${esc(s.path)}" ${s.path === selectedTarget ? 'selected' : ''}>${esc(slotNiceName(s))} (${esc(s.inner)} · ${esc(s.titleId)})${s.subtitle ? ' — ' + esc(s.subtitle) : ''}${s.path === info.ps5Path ? ' [Opened slot]' : ''}</option>`).join('')}
            </select>
          </div>

          <details class="vc-jb-adv" style="margin:0 0 14px;">
            <summary>Optional: Cross-account resign (Account ID)</summary>
            <div class="vc-jb-field" style="margin-top:10px;">
              <label for="vc-jb-acct">Target PSN Account ID (16 hex digits, leave blank to keep <code>${esc(info.account || 'original')}</code>)</label>
              <input id="vc-jb-acct" class="vc-priv-id" type="text" maxlength="16" placeholder="${esc(info.account || '0000000000000000')}" value="${esc(JB.accountHex)}" autocomplete="off" ${busy ? 'disabled' : ''}>
            </div>
          </details>

          <label class="vc-jb-confirm">
            <input type="checkbox" id="vc-jb-confirm" ${JB.confirmOverwrite ? 'checked' : ''} ${busy ? 'disabled' : ''}>
            <span><strong>I closed GTA VI on my PS5</strong> and confirm overwriting the selected slot (an automatic pre-overwrite backup will be saved on my PS5 first).</span>
          </label>

          <div class="vc-jb-actions">
            <button type="button" class="btn primary vc-btn-jb" data-jb-act="push" ${busy || !JB.confirmOverwrite ? 'disabled' : ''}>${JB.busy === 'push' ? 'Sending to PS5…' : 'Send Save to PS5 (LAN)'}</button>
            <button type="button" class="btn" data-jb-act="export" ${busy ? 'disabled' : ''}>${JB.busy === 'export' ? 'Packing ZIP…' : 'Export Edited ZIP'}</button>
            ${exp?.upToDate ? `<a class="btn small ok" href="/api/jb-ps5/download?selectionId=${encodeURIComponent(st.selectionId || '')}">Download Edited ZIP</a>` : ''}
            <button type="button" class="btn quiet" data-jb-step="edit" ${busy ? 'disabled' : ''}>Back to Editor</button>
            <button type="button" class="btn quiet" data-jb-act="close-save" ${busy ? 'disabled' : ''}>Open Another Save</button>
          </div>

          ${JB.statusMsg ? `<div class="callout ${JB.statusKind === 'err' ? 'danger' : JB.statusKind === 'ok' ? 'ok' : 'info'}" style="margin-top:14px;"><p>${esc(JB.statusMsg)}</p></div>` : ''}
        </section>

        <aside class="vc-jb-card">
          <div class="vc-jb-card-head">
            <h2 class="vc-jb-card-title">Before You Push</h2>
          </div>
          <ul class="vc-jb-checklist">
            <li><span class="vc-jb-check-i">1</span><span><strong>Close GTA VI completely</strong> on your PS5 so the game doesn't overwrite your edited slot from RAM.</span></li>
            <li><span class="vc-jb-check-i">2</span><span><strong>Dual backups:</strong> Your original save is already backed up on this PC (<code class="vc-priv-path">${esc(info.backupPath ? info.backupPath.split(/[\\/]/).pop() : 'jb-ps5/backups')}</code>), and a pre-overwrite copy is saved to <code>/data/vicecustom-jb/backups/</code> on your PS5.</span></li>
            <li><span class="vc-jb-check-i">3</span><span><strong>Remount verification:</strong> The rebuilt PFS container is remounted and its 96-byte <code>keystone</code> is checked before swapping atomically.</span></li>
          </ul>
        </aside>
      </div>

      ${jobPanelHTML(st, ['jb-push', 'jb-export'])}
    </div>`;
  }

  function readInputs() {
    const h = document.getElementById('vc-jb-host');
    if (h) JB.host = h.value.trim();
    const p = document.getElementById('vc-jb-port');
    if (p && p.value) JB.port = parseInt(p.value, 10) || 9024;
    const ep = document.getElementById('vc-jb-elfldr');
    if (ep && ep.value) JB.elfldrPort = parseInt(ep.value, 10) || 9021;
    const pp = document.getElementById('vc-jb-pldmgr');
    if (pp && pp.value) JB.pldmgrPort = parseInt(pp.value, 10) || 8084;
    const t = document.getElementById('vc-jb-target');
    if (t) JB.targetPath = t.value;
    const a = document.getElementById('vc-jb-acct');
    if (a) JB.accountHex = a.value.trim();
    const c = document.getElementById('vc-jb-confirm');
    if (c) JB.confirmOverwrite = !!c.checked;
  }

  function errMsg(e) {
    return ERRORS[e?.code] || e?.detail || e?.message || 'Request failed.';
  }

  async function doDiscover(silentIfEmpty = false) {
    readInputs();
    JB.busy = 'discover';
    JB.statusKind = 'info';
    JB.statusMsg = 'Scanning your home LAN for jailbroken PS5s (:9024, :8084, :9021)…';
    ctx.refresh();
    let autoConnect = false;
    try {
      const res = await ctx.request('/api/jb-ps5/discover', {
        port: JB.port, elfldrPort: JB.elfldrPort, pldmgrPort: JB.pldmgrPort,
      });
      const list = res?.consoles || [];
      JB.foundConsoles = list;
      if (list.length) {
        const best = list[0];
        JB.host = best.host || JB.host;
        const caps = [best.jbReady && 'Vice Custom JB', best.pldmgr && 'Payload Manager', best.elfldr && 'elfldr'].filter(Boolean).join(' + ');
        JB.statusKind = 'ok';
        JB.statusMsg = `Found ${best.name || 'PS5'} at ${best.host}${caps ? ' (' + caps + ')' : ''}.`;
        if (best.jbReady) autoConnect = true;
      } else if (!silentIfEmpty) {
        JB.statusKind = 'info';
        JB.statusMsg = 'No jailbroken PS5 detected automatically. Make sure Payload Manager (:8084) or elfldr (:9021) is running, or enter your PS5 IP manually.';
      } else {
        JB.statusMsg = '';
      }
    } catch (e) {
      if (!silentIfEmpty) {
        JB.statusKind = 'err';
        JB.statusMsg = errMsg(e);
      } else {
        JB.statusMsg = '';
      }
    } finally {
      JB.busy = '';
      ctx.refresh();
    }
    if (autoConnect && JB.host) {
      doConnect(false);
    }
  }

  async function doConnect(autoDeploy = true) {
    readInputs();
    if (!JB.host) {
      JB.statusKind = 'err';
      JB.statusMsg = ERRORS.jb_bad_host;
      ctx.refresh();
      return;
    }
    JB.busy = 'connect';
    JB.statusKind = 'info';
    JB.statusMsg = 'Connecting to ' + JB.host + ':' + JB.port + '…';
    ctx.refresh();
    try {
      await ctx.request('/api/jb-ps5/settings', {
        host: JB.host, port: JB.port, elfldrPort: JB.elfldrPort, pldmgrPort: JB.pldmgrPort,
      });
      let res;
      try {
        res = await ctx.request('/api/jb-ps5/saves?' + new URLSearchParams({host: JB.host, port: String(JB.port)}));
      } catch (e) {
        if (!autoDeploy || (e?.code !== 'jb_unreachable' && e?.code !== 'jb_wrong_service')) throw e;
        JB.statusMsg = 'Port ' + JB.port + ' not running yet — auto-starting payload via elfldr / Payload Manager…';
        ctx.refresh();
        const dep = await ctx.request('/api/jb-ps5/deploy', {
          host: JB.host, port: JB.port, elfldrPort: JB.elfldrPort, pldmgrPort: JB.pldmgrPort,
        });
        JB.health = dep.health || null;
        res = await ctx.request('/api/jb-ps5/saves?' + new URLSearchParams({host: JB.host, port: String(JB.port)}));
      }
      JB.saves = res.saves || [];
      JB.health = {version: res.ps5PayloadVersion || 'ok'};
      const gtaCount = JB.saves.filter(s => s.isGta && s.isStory).length;
      JB.statusKind = 'ok';
      JB.statusMsg = `Connected to PS5! Found ${gtaCount} GTA VI story save${gtaCount === 1 ? '' : 's'}.`;
    } catch (e) {
      JB.statusKind = 'err';
      JB.statusMsg = errMsg(e);
    } finally {
      JB.busy = '';
      ctx.refresh();
    }
  }

  async function doDeploy() {
    readInputs();
    if (!JB.host) {
      JB.statusKind = 'err'; JB.statusMsg = ERRORS.jb_bad_host; ctx.refresh(); return;
    }
    JB.busy = 'deploy';
    JB.statusKind = 'info';
    JB.statusMsg = 'Uploading & starting vicecustom-jb-ps5.elf on ' + JB.host + '…';
    ctx.refresh();
    try {
      const dep = await ctx.request('/api/jb-ps5/deploy', {
        host: JB.host, port: JB.port, elfldrPort: JB.elfldrPort, pldmgrPort: JB.pldmgrPort,
      });
      JB.health = dep.health || null;
      JB.statusKind = 'ok';
      JB.statusMsg = `Payload started via ${dep.method} (:${dep.deployPort})! Scanning saves…`;
      ctx.refresh();
      const res = await ctx.request('/api/jb-ps5/saves?' + new URLSearchParams({host: JB.host, port: String(JB.port)}));
      JB.saves = res.saves || [];
    } catch (e) {
      JB.statusKind = 'err';
      JB.statusMsg = errMsg(e);
    } finally {
      JB.busy = '';
      ctx.refresh();
    }
  }

  async function doPeek() {
    readInputs();
    JB.busy = 'peek';
    JB.statusKind = 'info';
    JB.statusMsg = 'Reading mission names from PS5 saves (read-only)…';
    ctx.refresh();
    try {
      const res = await ctx.request('/api/jb-ps5/peek', {host: JB.host, port: JB.port});
      JB.saves = res.saves || JB.saves;
      JB.statusKind = 'ok';
      JB.statusMsg = 'Mission names loaded.';
    } catch (e) {
      JB.statusKind = 'err';
      JB.statusMsg = errMsg(e);
    } finally {
      JB.busy = '';
      ctx.refresh();
    }
  }

  async function doFetchKeys() {
    JB.busy = 'keys';
    JB.statusKind = 'info';
    JB.statusMsg = 'Downloading GTA VI key file…';
    ctx.refresh();
    try {
      await ctx.request('/api/xbox/keys', {fetch: true});
      JB.statusKind = 'ok';
      JB.statusMsg = 'GTA VI keys.json installed and verified.';
      ctx.toast('GTA VI key file ready.', 'ok');
    } catch (e) {
      JB.statusKind = 'err';
      JB.statusMsg = errMsg(e);
    } finally {
      JB.busy = '';
      ctx.refresh();
    }
  }

  async function doOpen(ps5Path) {
    readInputs();
    JB.busy = 'open';
    JB.statusKind = 'info';
    JB.statusMsg = 'Backing up and opening save from PS5…';
    ctx.refresh();
    try {
      await ctx.request('/api/jb-ps5/open', {host: JB.host, port: JB.port, path: ps5Path});
      JB.targetPath = ps5Path;
      JB.step = 'edit';
      JB.statusMsg = '';
    } catch (e) {
      JB.statusKind = 'err';
      JB.statusMsg = errMsg(e);
    } finally {
      JB.busy = '';
      ctx.refresh();
    }
  }

  async function doPush() {
    readInputs();
    if (!JB.confirmOverwrite) {
      JB.statusKind = 'err'; JB.statusMsg = ERRORS.jb_overwrite_not_confirmed; ctx.refresh(); return;
    }
    const st = ctx.getState();
    JB.busy = 'push';
    JB.statusKind = 'info';
    JB.statusMsg = '';
    ctx.refresh();
    try {
      if (ctx.hasDrafts()) {
        await ctx.saveDrafts();
      }
      const fresh = ctx.getState();
      await ctx.request('/api/jb-ps5/push', {
        selectionId: fresh.selectionId,
        targetPath: JB.targetPath || fresh.jbPs5?.ps5Path,
        account: JB.accountHex || null,
        confirmOverwrite: true,
      });
      JB.confirmOverwrite = false;
    } catch (e) {
      JB.statusKind = 'err';
      JB.statusMsg = errMsg(e);
    } finally {
      JB.busy = '';
      ctx.refresh();
    }
  }

  async function doExport() {
    readInputs();
    JB.busy = 'export';
    JB.statusKind = 'info';
    JB.statusMsg = '';
    ctx.refresh();
    try {
      if (ctx.hasDrafts()) await ctx.saveDrafts();
      const fresh = ctx.getState();
      await ctx.request('/api/jb-ps5/export', {
        selectionId: fresh.selectionId,
        account: JB.accountHex || null,
      });
    } catch (e) {
      JB.statusKind = 'err';
      JB.statusMsg = errMsg(e);
    } finally {
      JB.busy = '';
      ctx.refresh();
    }
  }

  async function doCloseSave() {
    const st = ctx.getState();
    try {
      if (st?.selectionId) await ctx.request('/api/local-close', {selectionId: st.selectionId});
    } catch { /* ignore */ }
    JB.step = 'connect';
    JB.confirmOverwrite = false;
    JB.statusMsg = '';
    ctx.refresh();
  }

  document.addEventListener('click', e => {
    const stepBtn = e.target.closest?.('[data-jb-step]');
    if (stepBtn && !stepBtn.disabled) {
      e.preventDefault();
      setStep(stepBtn.dataset.jbStep);
      return;
    }
    const pickBtn = e.target.closest?.('[data-jb-pick]');
    if (pickBtn && !pickBtn.disabled) {
      e.preventDefault();
      JB.host = pickBtn.dataset.jbPick;
      doConnect(true);
      return;
    }
    const openBtn = e.target.closest?.('[data-jb-open]');
    if (openBtn && !openBtn.disabled) {
      e.preventDefault();
      doOpen(openBtn.dataset.jbOpen);
      return;
    }
    const actBtn = e.target.closest?.('[data-jb-act]');
    if (!actBtn || actBtn.disabled) return;
    e.preventDefault();
    const act = actBtn.dataset.jbAct;
    if (act === 'connect' || act === 'refresh-slots') doConnect(act === 'connect');
    else if (act === 'discover') doDiscover();
    else if (act === 'deploy') doDeploy();
    else if (act === 'peek') doPeek();
    else if (act === 'fetch-keys') doFetchKeys();
    else if (act === 'open-elf-folder') ctx.request('/api/jb-ps5/open-elf-folder', {}).catch(err => ctx.toast(errMsg(err), 'err'));
    else if (act === 'push') doPush();
    else if (act === 'export') doExport();
    else if (act === 'close-save') doCloseSave();
  });

  document.addEventListener('change', e => {
    if (e.target?.id === 'vc-jb-confirm') {
      JB.confirmOverwrite = !!e.target.checked;
      ctx.refresh();
    } else if (e.target?.id === 'vc-jb-target') {
      JB.targetPath = e.target.value;
    }
  });

  document.addEventListener('input', e => {
    const id = e.target?.id;
    if (id === 'vc-jb-host') JB.host = e.target.value.trim();
    else if (id === 'vc-jb-port' && e.target.value) JB.port = parseInt(e.target.value, 10) || 9024;
    else if (id === 'vc-jb-elfldr' && e.target.value) JB.elfldrPort = parseInt(e.target.value, 10) || 9021;
    else if (id === 'vc-jb-pldmgr' && e.target.value) JB.pldmgrPort = parseInt(e.target.value, 10) || 8084;
    else if (id === 'vc-jb-acct') JB.accountHex = e.target.value.trim();
  });

  document.addEventListener('keydown', e => {
    if (e.key === 'Enter' && (e.target?.id === 'vc-jb-host' || e.target?.id === 'vc-jb-port')) {
      e.preventDefault();
      doConnect(true);
    }
  });

  function renderKey(st, view) {
    syncFromState(st);
    const js = st?.jbPs5Status || {};
    const job = st?.job || {};
    const info = st?.jbPs5 || {};
    return JSON.stringify([
      view, JB.busy, JB.statusKind, JB.statusMsg, !!JB.health,
      JB.host, JB.foundConsoles ? JB.foundConsoles.map(c => [c.host, !!c.jbReady, !!c.pldmgr, !!c.elfldr]) : null,
      JB.saves ? JB.saves.map(s => [s.path, s.subtitle || '', s.savedAt || '']) : null,
      JB.confirmOverwrite, JB.targetPath,
      !!js.keysReady, !!js.elfReady, js.payloadVersion, js.ps5PayloadVersion, !!js.ps5PayloadOutdated,
      job.kind, job.status, job.stage, (job.log || []).length, job.error?.code || '',
      info.ps5Path || '', info.export?.upToDate || false, info.lastWrite?.writtenAt || 0,
      ctx.hasDrafts(),
    ]);
  }

  function isEditingInput(root) {
    const a = document.activeElement;
    if (!a || !root || !root.contains(a)) return false;
    return a.tagName === 'INPUT' && a.type !== 'checkbox';
  }

  window.VCJbFlow = Object.freeze({
    bind(next) { ctx = Object.assign(ctx, next || {}); },
    getStep,
    setStep,
    renderKey,
    isEditingInput,
    renderStatus,
    renderRoute,
    viewConnect,
    viewSend,
    errors: ERRORS,
  });
})(window, document);
