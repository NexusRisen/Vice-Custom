/* Vice Custom - Pure PHP Web Save Editor Client Controller */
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
  const overviewWrap = document.getElementById('vc-overview-body');
  const secSelect = document.getElementById('vc-section-select');
  const secSearch = document.getElementById('vc-section-search');
  const jsonViewer = document.getElementById('vc-json-viewer');

  const btnApply = document.getElementById('vc-btn-apply');
  const btnDownload = document.getElementById('vc-btn-download');
  const btnWipe = document.getElementById('vc-btn-wipe');
  const btnMaxAll = document.getElementById('vc-btn-max-all');
  const btnCopyJson = document.getElementById('vc-copy-json');

  let currentSave = null;
  let currentRawJson = '';

  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function fmtMoney(n) {
    return '$' + Number(n || 0).toLocaleString('en-US');
  }

  function showError(msg) {
    errMsg.textContent = msg;
    errBox.style.display = 'block';
  }

  function clearError() {
    errBox.style.display = 'none';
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
            These ASAV containers are encrypted by GTA VI. To decrypt, edit every tab (Garage, 3D Viewer, Money, Outfits, Weapons, Teleport), and re-pack automatically for Xbox / VIctory / Whiplash or PS5, open this ZIP inside <strong>Vice Custom Desktop .EXE</strong>.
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
    asavPanel.style.display = 'none';
    shell.style.display = 'grid';

    document.getElementById('vc-loaded-name').textContent = save.filename;
    document.getElementById('vc-loaded-meta').textContent =
      'JSAV · ' + save.size_human + ' · ' + save.section_count + ' sections' + (save.is_demo ? ' · Demo' : '');
    document.getElementById('vc-tab-badge-veh').textContent = String((save.vehicles || []).length);
    document.getElementById('vc-tab-badge-sec').textContent = String(save.section_count || 0);
    btnDownload.href = 'api/save.php?action=download&token=' + encodeURIComponent(save.token);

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
        });
      });
    }

    // 3. Overview & Stats
    const st = save.stats || {};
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
        <div class="vc-stat-tile"><div class="vc-stat-k">JSAV Sections</div><div class="vc-stat-v">${save.section_count}</div><div class="vc-stat-sub">JSON validated</div></div>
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

    // 4. Raw Section Selector
    secSelect.innerHTML = (save.sections || []).map((s) =>
      `<option value="${s.index}">${esc(s.hash)} - ${esc(s.name)} (${esc(s.size_human)})</option>`
    ).join('');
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
      navigator.clipboard.writeText(currentRawJson).then(() => window.vcToast('Section JSON copied!'));
    }
  });

  // ---- Upload File ----
  function uploadFile(file) {
    if (!file) return;
    clearError();
    appliedBar.style.display = 'none';
    const fd = new FormData();
    fd.append('save', file);
    dropzone.style.opacity = '0.6';

    fetch('api/save.php?action=upload', { method: 'POST', body: fd })
      .then((r) => r.json())
      .then((d) => {
        dropzone.style.opacity = '1';
        if (!d.ok) throw new Error(d.error || 'Upload failed.');
        if (d.save.format === 'jsav') {
          renderJsav(d.save);
          window.vcToast('Loaded JSAV save in PHP Studio!');
        } else {
          renderAsav(d.save);
          window.vcToast('Inspected ASAV save header!');
        }
      })
      .catch((e) => {
        dropzone.style.opacity = '1';
        showError(e.message);
      });
  }

  // ---- Load Sample Demo JSAV ----
  function loadDemo() {
    clearError();
    appliedBar.style.display = 'none';
    btnDemo.disabled = true;
    fetch('api/save.php?action=demo', { method: 'POST' })
      .then((r) => r.json())
      .then((d) => {
        btnDemo.disabled = false;
        if (!d.ok) throw new Error(d.error || 'Demo failed');
        renderJsav(d.save);
        window.vcToast('Sample Leonida JSAV save loaded!');
      })
      .catch((e) => {
        btnDemo.disabled = false;
        showError(e.message);
      });
  }

  // ---- Apply Edits in Place via PHP ----
  btnApply.addEventListener('click', () => {
    if (!currentSave) return;
    clearError();
    const edits = { cash: {}, plates: {} };

    moneyWrap.querySelectorAll('[data-edit-cash]').forEach((inp) => {
      if (!inp.disabled) edits.cash[inp.dataset.editCash] = Number(inp.value) || 0;
    });
    const chkEl = document.getElementById('vc-checking');
    if (chkEl) edits.checking = Number(chkEl.value) || 0;
    const savEl = document.getElementById('vc-savings');
    if (savEl) edits.savings = Number(savEl.value) || 0;

    vehWrap.querySelectorAll('[data-plate-idx]').forEach((inp) => {
      const val = inp.value.toUpperCase().trim();
      const orig = (inp.dataset.origPlate || '').toUpperCase().trim();
      if (val && val !== orig) {
        edits.plates[inp.dataset.plateIdx] = val;
      }
    });

    btnApply.disabled = true;
    btnApply.textContent = 'Patching...';

    fetch('api/save.php?action=patch', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ token: currentSave.token, edits }),
    })
      .then((r) => r.json())
      .then((d) => {
        btnApply.disabled = false;
        btnApply.textContent = 'Apply Edits';
        if (!d.ok) throw new Error(d.error || 'Patch failed');
        renderJsav(d.save);
        appliedBar.style.display = 'block';
        appliedList.textContent = (d.applied && d.applied.length)
          ? d.applied.join(' | ')
          : 'No values changed (file verified cleanly).';
        window.vcToast('Edits applied cleanly! Click Download Save.');
      })
      .catch((e) => {
        btnApply.disabled = false;
        btnApply.textContent = 'Apply Edits';
        showError(e.message);
      });
  });

  // ---- Max Safe Balances shortcut ----
  btnMaxAll.addEventListener('click', () => {
    moneyWrap.querySelectorAll('input[type="number"]').forEach((inp) => {
      if (!inp.disabled && inp.max) inp.value = inp.max;
    });
    window.vcToast('Set all balances to safe tier caps. Click Apply Edits.');
  });

  // ---- Wipe Save ----
  btnWipe.addEventListener('click', () => {
    if (!currentSave) return;
    const tok = currentSave.token;
    currentSave = null;
    shell.style.display = 'none';
    appliedBar.style.display = 'none';
    fetch('api/save.php?action=wipe', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ token: tok }),
    }).finally(() => window.vcToast('Save wiped from temporary buffer.'));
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

  if (shell && shell.dataset.autodemo === '1') {
    loadDemo();
  }
})();
