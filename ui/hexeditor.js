// Vice Custom — ImHex-inspired 3 AM Dark Hex Editor for GTA VI Saves (JSAV / PSF / Raw)
// Exposes window.VCHexEditor = { render(slotFile), mount(container, slotFile) }
(() => {
  const PAGE_SIZE = 4096; // 256 rows x 16 bytes per crisp, zero-lag window
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const hex2 = b => b.toString(16).toUpperCase().padStart(2, '0');
  const hex8 = n => '0x' + (n >>> 0).toString(16).toUpperCase().padStart(8, '0');
  const fmtSize = b => b >= 1048576 ? (b / 1048576).toFixed(2) + ' MB' : b >= 1024 ? (b / 1024).toFixed(1) + ' KB' : b + ' B';

  const REG_COLORS = ['#fbbf24', '#a78bfa', '#22d3ee', '#34d399', '#f472b6', '#60a5fa', '#fb923c', '#c084fc', '#2dd4bf', '#f87171'];
  const ST = {
    slotFile: '',
    files: [],
    target: '',
    size: 0,
    format: 'RAW',
    regions: [],
    entropy: null,
    localEdit: false,
    pageOffset: 0,
    sliceBytes: new Uint8Array(0),
    cursor: 0,
    nibble: 0,        // 0 = high nibble, 1 = low nibble
    focusPane: 'hex', // 'hex' | 'ascii'
    littleEndian: true,
    unlocked: false,  // MUST stay false until user explicitly checks expert warning!
    edits: new Map(), // offset -> {orig, val}
    bookmarks: [],    // [{offset, label}]
    undoStack: [],
    redoStack: [],
    searchQuery: '',
    searchMode: 'hex',
    matches: [],
    matchIdx: -1,
    statusMsg: '',
    statusTone: '',
    busy: false,
    root: null,
  };

  function b64ToBytes(b64) {
    const bin = atob(b64 || '');
    const out = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
    return out;
  }

  function byteAt(off) {
    if (ST.edits.has(off)) return ST.edits.get(off).val;
    const rel = off - ST.pageOffset;
    if (rel >= 0 && rel < ST.sliceBytes.length) return ST.sliceBytes[rel];
    return null;
  }

  function origByteAt(off) {
    if (ST.edits.has(off)) return ST.edits.get(off).orig;
    const rel = off - ST.pageOffset;
    if (rel >= 0 && rel < ST.sliceBytes.length) return ST.sliceBytes[rel];
    return 0;
  }

  function regionAt(off) {
    for (const r of ST.regions) {
      if (off >= r.offset && off < r.offset + r.length) return r;
    }
    return null;
  }

  function setStatus(msg, tone = '') {
    ST.statusMsg = msg;
    ST.statusTone = tone;
    const el = ST.root?.querySelector('#hx-status');
    if (el) { el.textContent = msg; el.className = 'hx-status' + (tone ? ' is-' + tone : ''); }
  }

  async function apiJson(url, opts) {
    const r = await fetch(url, opts);
    const d = await r.json().catch(() => ({}));
    if (!r.ok) { const e = new Error(d.detail || d.error || ('HTTP ' + r.status)); e.status = r.status; e.data = d; throw e; }
    return d;
  }

  async function loadMeta(slotFile, target = '') {
    ST.busy = true;
    setStatus('Loading file structure…');
    try {
      const q = new URLSearchParams({file: slotFile});
      if (target) q.set('target', target);
      const d = await apiJson('/api/hex/files?' + q.toString());
      ST.slotFile = slotFile;
      ST.files = d.files || [];
      ST.target = d.target || '';
      ST.size = d.size || 0;
      ST.format = d.format || 'RAW';
      ST.regions = (d.regions || []).map((r, i) => ({...r, color: REG_COLORS[i % REG_COLORS.length]}));
      ST.entropy = d.entropy || null;
      ST.localEdit = !!d.localEdit;
      ST.edits.clear();
      ST.undoStack = [];
      ST.redoStack = [];
      ST.matches = [];
      ST.matchIdx = -1;
      ST.pageOffset = 0;
      ST.cursor = 0;
      ST.nibble = 0;
      await loadSlice(0);
      setStatus(`Loaded ${ST.target} (${fmtSize(ST.size)} · ${ST.format})`, 'ok');
    } catch (e) {
      setStatus('Could not load save file: ' + e.message, 'bad');
    } finally {
      ST.busy = false;
      drawAll();
    }
  }

  async function loadSlice(offset) {
    const aligned = Math.max(0, Math.min(Math.floor(offset / 16) * 16, Math.max(0, ST.size - 1)));
    const q = new URLSearchParams({file: ST.slotFile, target: ST.target, offset: String(aligned), length: String(PAGE_SIZE)});
    const d = await apiJson('/api/hex/slice?' + q.toString());
    ST.pageOffset = d.offset || 0;
    ST.size = d.total ?? ST.size;
    ST.sliceBytes = b64ToBytes(d.b64);
  }

  async function jumpTo(offset) {
    const targetOff = Math.max(0, Math.min(offset, Math.max(0, ST.size - 1)));
    ST.cursor = targetOff;
    ST.nibble = 0;
    if (targetOff < ST.pageOffset || targetOff >= ST.pageOffset + ST.sliceBytes.length) {
      const pageStart = Math.max(0, Math.floor((targetOff - 128) / 16) * 16);
      await loadSlice(pageStart);
    }
    drawGrid();
    drawInspector();
    const cell = ST.root?.querySelector(`.hx-b[data-off="${targetOff}"]`);
    if (cell) cell.scrollIntoView({block: 'center', behavior: 'instant'});
  }

  function writeByte(off, newVal) {
    if (!ST.unlocked) {
      setStatus('Read-only mode: tick the expert warning checkbox above to unlock editing.', 'warn');
      return;
    }
    const orig = origByteAt(off);
    const prev = byteAt(off);
    if (prev === newVal) return;
    ST.undoStack.push({off, prev, next: newVal, orig});
    ST.redoStack = [];
    if (newVal === orig) ST.edits.delete(off);
    else ST.edits.set(off, {orig, val: newVal});
    drawGrid();
    drawInspector();
    drawToolbarState();
  }

  function doUndo() {
    const op = ST.undoStack.pop();
    if (!op) return;
    ST.redoStack.push(op);
    if (op.prev === op.orig) ST.edits.delete(op.off);
    else ST.edits.set(op.off, {orig: op.orig, val: op.prev});
    ST.cursor = op.off;
    ST.nibble = 0;
    drawGrid(); drawInspector(); drawToolbarState();
  }

  function doRedo() {
    const op = ST.redoStack.pop();
    if (!op) return;
    ST.undoStack.push(op);
    if (op.next === op.orig) ST.edits.delete(op.off);
    else ST.edits.set(op.off, {orig: op.orig, val: op.next});
    ST.cursor = op.off;
    ST.nibble = 0;
    drawGrid(); drawInspector(); drawToolbarState();
  }

  async function doSearch() {
    const q = (ST.root?.querySelector('#hx-q')?.value || '').trim();
    const mode = ST.root?.querySelector('#hx-mode')?.value || 'hex';
    ST.searchQuery = q;
    ST.searchMode = mode;
    if (!q) { ST.matches = []; ST.matchIdx = -1; drawGrid(); drawToolbarState(); return; }
    setStatus(`Searching ${mode === 'hex' ? 'hex pattern' : 'text'}…`);
    try {
      const d = await apiJson('/api/hex/search', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({file: ST.slotFile, target: ST.target, query: q, mode}),
      });
      ST.matches = d.matches || [];
      ST.matchIdx = ST.matches.length ? 0 : -1;
      if (ST.matches.length) {
        await jumpTo(ST.matches[0].offset);
        setStatus(`Found ${ST.matches.length}${d.truncated ? '+' : ''} match(es)`, 'ok');
      } else {
        setStatus('No matches found.', 'warn');
      }
      drawToolbarState();
    } catch (e) {
      setStatus('Search error: ' + e.message, 'bad');
    }
  }

  async function stepMatch(delta) {
    if (!ST.matches.length) return;
    ST.matchIdx = (ST.matchIdx + delta + ST.matches.length) % ST.matches.length;
    await jumpTo(ST.matches[ST.matchIdx].offset);
    drawToolbarState();
  }

  async function applyHexEdits(force = false) {
    if (!ST.unlocked || ST.edits.size === 0) return;
    const patches = [...ST.edits.entries()]
      .sort((a, b) => a[0] - b[0])
      .map(([offset, e]) => ({offset, bytes: hex2(e.val)}));
    ST.busy = true;
    setStatus(`Writing ${patches.length} raw byte(s) + automatic backup…`);
    try {
      const d = await apiJson('/api/hex/patch', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
          file: ST.slotFile,
          target: ST.target,
          patches,
          acknowledge: true,
          force,
        }),
      });
      ST.edits.clear();
      ST.undoStack = [];
      ST.redoStack = [];
      await loadSlice(ST.pageOffset);
      const msg = d.job
        ? `Saved ${d.changed} byte(s) & started PS5 re-encrypt! Backup created.`
        : `Saved ${d.changed} byte(s) to workspace! Backup created.`;
      setStatus(msg, 'ok');
      drawAll();
      if (typeof window.vcRefreshAfterHex === 'function') window.vcRefreshAfterHex(d.job || null);
    } catch (e) {
      if (e.status === 409 && e.data?.error === 'validation_warning') {
        const warnText = (e.data.warnings || []).join('\n• ');
        const ok = confirm(
          '⚠ SAVE INTEGRITY WARNING\n\nYour raw hex edit broke GTA VI save validation:\n• ' + warnText +
          '\n\nWriting this may make the save fail to load in GTA VI.\n\nClick OK to FORCE WRITE anyway (a backup will still be saved), or Cancel to fix your bytes.'
        );
        if (ok) { ST.busy = false; return applyHexEdits(true); }
        setStatus('Write cancelled — fix the highlighted bytes or revert.', 'warn');
      } else {
        setStatus('Write failed: ' + e.message, 'bad');
      }
    } finally {
      ST.busy = false;
      drawToolbarState();
    }
  }

  function decodeInspector(off) {
    const buf = new Uint8Array(8);
    let avail = 0;
    for (let i = 0; i < 8; i++) {
      const b = byteAt(off + i);
      if (b == null) break;
      buf[i] = b;
      avail++;
    }
    if (!avail) return [];
    const dv = new DataView(buf.buffer);
    const le = ST.littleEndian;
    const b0 = buf[0];
    const rows = [
      {k: 'Binary (8-bit)', v: '0b' + b0.toString(2).padStart(8, '0')},
      {k: 'uint8_t', v: String(b0), edit: 'u8'},
      {k: 'int8_t', v: String(dv.getInt8(0)), edit: 'i8'},
      {k: 'bool', v: b0 ? 'true' : 'false'},
    ];
    if (avail >= 2) {
      rows.push({k: 'uint16_t', v: String(dv.getUint16(0, le)), edit: 'u16'});
      rows.push({k: 'int16_t', v: String(dv.getInt16(0, le)), edit: 'i16'});
    }
    if (avail >= 4) {
      const u32 = dv.getUint32(0, le);
      rows.push({k: 'uint32_t', v: String(u32), edit: 'u32'});
      rows.push({k: 'int32_t', v: String(dv.getInt32(0, le)), edit: 'i32'});
      rows.push({k: 'Hex32 / JOAAT', v: '0x' + u32.toString(16).toUpperCase().padStart(8, '0'), edit: 'hex32'});
      rows.push({k: 'float (32-bit)', v: Number(dv.getFloat32(0, le)).toPrecision(6), edit: 'f32'});
      rows.push({k: 'RGBA8 Color', v: `rgba(${buf[0]},${buf[1]},${buf[2]},${(buf[3]/255).toFixed(2)})`, swatch: `rgba(${buf[0]},${buf[1]},${buf[2]},${(buf[3]/255).toFixed(2)})`});
    }
    if (avail >= 8) {
      try { rows.push({k: 'uint64_t', v: dv.getBigUint64(0, le).toString()}); } catch {}
      rows.push({k: 'double (64-bit)', v: Number(dv.getFloat64(0, le)).toPrecision(8)});
    }
    let ascii = '';
    for (let i = 0; i < 16; i++) {
      const b = byteAt(off + i);
      if (b == null) break;
      ascii += (b >= 32 && b <= 126) ? String.fromCharCode(b) : '·';
    }
    rows.push({k: 'ASCII (16B)', v: ascii});
    return rows;
  }

  function drawToolbarState() {
    if (!ST.root) return;
    const applyBtn = ST.root.querySelector('#hx-apply');
    const discBtn = ST.root.querySelector('#hx-discard');
    const undoBtn = ST.root.querySelector('#hx-undo');
    const redoBtn = ST.root.querySelector('#hx-redo');
    const mInfo = ST.root.querySelector('#hx-match-info');
    const pgInfo = ST.root.querySelector('#hx-page-info');
    if (applyBtn) {
      applyBtn.disabled = !ST.unlocked || ST.edits.size === 0 || ST.busy;
      applyBtn.textContent = ST.edits.size ? `Apply Hex (${ST.edits.size} byte${ST.edits.size === 1 ? '' : 's'})` : 'Apply Hex';
    }
    if (discBtn) discBtn.disabled = ST.edits.size === 0;
    if (undoBtn) undoBtn.disabled = ST.undoStack.length === 0;
    if (redoBtn) redoBtn.disabled = ST.redoStack.length === 0;
    if (mInfo) mInfo.textContent = ST.matches.length ? `${ST.matchIdx + 1} / ${ST.matches.length}` : '';
    if (pgInfo) {
      const end = Math.min(ST.size, ST.pageOffset + ST.sliceBytes.length);
      pgInfo.textContent = `${hex8(ST.pageOffset)} – ${hex8(Math.max(0, end - 1))} of ${fmtSize(ST.size)}`;
    }
  }

  function drawGrid() {
    const grid = ST.root?.querySelector('#hx-grid');
    if (!grid) return;
    const matchSet = new Set();
    for (const m of ST.matches) {
      if (m.offset + m.length >= ST.pageOffset && m.offset < ST.pageOffset + ST.sliceBytes.length) {
        for (let k = 0; k < m.length; k++) matchSet.add(m.offset + k);
      }
    }
    const rows = [];
    const totalRows = Math.ceil(ST.sliceBytes.length / 16);
    for (let r = 0; r < totalRows; r++) {
      const rowOff = ST.pageOffset + r * 16;
      let hexCols = '';
      let ascCols = '';
      for (let c = 0; c < 16; c++) {
        const off = rowOff + c;
        if (r * 16 + c >= ST.sliceBytes.length) {
          hexCols += '<span class="hx-b is-pad">  </span>';
          ascCols += '<span class="hx-a is-pad"> </span>';
          continue;
        }
        const edited = ST.edits.has(off);
        const val = edited ? ST.edits.get(off).val : ST.sliceBytes[r * 16 + c];
        const cls = ['hx-b'];
        if (off === ST.cursor) cls.push('is-cur');
        if (edited) cls.push('is-mod');
        else if (matchSet.has(off)) cls.push('is-hit');
        else if (val === 0) cls.push('is-zero');
        else if (val >= 32 && val <= 126) cls.push('is-asc');
        else cls.push('is-hi');
        if (c === 7) cls.push('is-gap');
        const reg = regionAt(off);
        const bgTint = (!edited && !matchSet.has(off) && off !== ST.cursor && reg && (reg.kind === 'header' || reg.kind === 'table'))
          ? ` style="background:${reg.color}22"` : '';
        const tip = edited ? ` title="Modified: ${hex2(ST.edits.get(off).orig)} → ${hex2(val)}"` : (reg ? ` title="${esc(reg.name)} · ${hex8(off)}"` : '');
        hexCols += `<span class="${cls.join(' ')}" data-off="${off}" data-pane="hex"${bgTint}${tip}>${hex2(val)}</span>`;

        const ch = (val >= 32 && val <= 126) ? esc(String.fromCharCode(val)) : '·';
        const acls = ['hx-a'];
        if (off === ST.cursor) acls.push('is-cur');
        if (edited) acls.push('is-mod');
        else if (matchSet.has(off)) acls.push('is-hit');
        else if (val < 32 || val > 126) acls.push('is-zero');
        ascCols += `<span class="${acls.join(' ')}" data-off="${off}" data-pane="ascii">${ch}</span>`;
      }
      rows.push(`<div class="hx-row"><span class="hx-off">${hex8(rowOff)}</span><span class="hx-hex">${hexCols}</span><span class="hx-ascii">${ascCols}</span></div>`);
    }
    grid.innerHTML = rows.join('') || '<div class="hx-empty">Empty file.</div>';
  }

  function drawInspector() {
    const ins = ST.root?.querySelector('#hx-inspector');
    if (!ins) return;
    const reg = regionAt(ST.cursor);
    const rows = decodeInspector(ST.cursor);
    const patches = [...ST.edits.entries()].sort((a, b) => a[0] - b[0]);
    ins.innerHTML = `
      <div class="hx-pane-h" style="display:flex;justify-content:space-between;align-items:center">
        <span>Data Inspector</span>
        <button type="button" class="hx-end-btn" id="hx-endian" title="Toggle Little / Big Endian">${ST.littleEndian ? 'Little Endian' : 'Big Endian'}</button>
      </div>
      <div class="hx-cur-meta">
        <div><span>Offset</span><code>${hex8(ST.cursor)} (${ST.cursor.toLocaleString()})</code></div>
        <div><span>Region</span><code>${esc(reg ? reg.name : '—')}</code></div>
        <div><span>Mode</span><code style="color:${ST.unlocked ? '#fb7185' : '#6ee7b7'}">${ST.unlocked ? 'UNLOCKED (EDITING)' : 'READ-ONLY (SAFE)'}</code></div>
      </div>
      <div class="hx-ins-table">
        ${rows.map(r => `<div class="hx-ins-row"><span>${esc(r.k)}</span><span class="hx-ins-v">${r.swatch ? `<i class="hx-swatch" style="background:${r.swatch}"></i>` : ''}<code>${esc(r.v)}</code>${r.edit && ST.unlocked ? `<button type="button" class="hx-ed-btn" data-edit-type="${r.edit}" title="Edit ${esc(r.k)} at cursor">✎</button>` : ''}</span></div>`).join('')}
      </div>
      <div class="hx-pane-h" style="margin-top:10px">Modified Bytes (${patches.length})</div>
      <div class="hx-patches">
        ${patches.length ? patches.slice(0, 80).map(([off, e]) =>
          `<div class="hx-patch-row"><button type="button" class="hx-jump-btn" data-jump="${off}">${hex8(off)}</button><code>${hex2(e.orig)} → ${hex2(e.val)}</code><button type="button" class="hx-rev-btn" data-rev="${off}" title="Revert byte">×</button></div>`
        ).join('') : '<div class="hx-muted">No bytes modified yet.</div>'}
      </div>`;
  }

  function drawRegions() {
    const el = ST.root?.querySelector('#hx-regions');
    if (!el) return;
    el.innerHTML = `
      <div class="hx-pane-h">${esc(ST.format)} Regions (${ST.regions.length})</div>
      <div class="hx-reg-list">
        ${ST.regions.map(r => `
          <button type="button" class="hx-reg-btn" data-jump="${r.offset}">
            <span class="hx-reg-top"><strong>${esc(r.name)}</strong><span class="hx-tag is-${esc(r.kind)}">${esc(r.kind)}</span></span>
            <span class="hx-reg-sub">${hex8(r.offset)} · ${fmtSize(r.length)}</span>
          </button>`).join('')}
      </div>`;
  }

  function drawPatternTable() {
    const el = ST.root?.querySelector('#hx-pattern-body');
    if (!el) return;
    el.innerHTML = ST.regions.map(r => `
      <tr data-jump="${r.offset}" class="hx-pt-row">
        <td><span class="hx-pt-dot" style="background:${r.color}"></span>${esc(r.name)}</td>
        <td class="mono">${hex8(r.offset)}</td>
        <td class="mono">${hex8(Math.max(0, r.offset + r.length - 1))}</td>
        <td class="mono">${fmtSize(r.length)}</td>
        <td><span class="hx-tag is-${esc(r.kind)}">${esc(r.kind)}</span></td>
        <td class="mono" style="color:#a5f3fc">${esc(r.hash)}</td>
      </tr>`).join('') || '<tr><td colspan="6" class="hx-muted">No structured regions detected.</td></tr>';
  }

  function drawEntropyCanvas() {
    const cvs = ST.root?.querySelector('#hx-entropy-cvs');
    const meta = ST.root?.querySelector('#hx-entropy-meta');
    const clsBar = ST.root?.querySelector('#hx-byte-classes');
    const ent = ST.entropy;
    if (!cvs || !ent) return;
    if (meta) meta.textContent = `Avg entropy: ${(ent.avg * 8).toFixed(2)} / 8.00 bits`;
    if (clsBar && ent.classes) {
      const c = ent.classes;
      clsBar.innerHTML = `
        <div class="hx-cls-track" title="Byte distribution across entire save">
          <i style="width:${c.ascii}%;background:#22d3ee" title="ASCII text: ${c.ascii}%"></i>
          <i style="width:${c.digit}%;background:#34d399" title="Digits: ${c.digit}%"></i>
          <i style="width:${c.high}%;background:#a78bfa" title="High/Binary: ${c.high}%"></i>
          <i style="width:${c.ctrl}%;background:#fbbf24" title="Control: ${c.ctrl}%"></i>
          <i style="width:${c.null}%;background:#334155" title="Null (00): ${c.null}%"></i>
        </div>
        <div class="hx-cls-leg">
          <span><i style="background:#22d3ee"></i>ASCII ${c.ascii}%</span>
          <span><i style="background:#34d399"></i>Digits ${c.digit}%</span>
          <span><i style="background:#a78bfa"></i>Binary ${c.high}%</span>
          <span><i style="background:#334155"></i>Null ${c.null}%</span>
        </div>`;
    }
    const ctx = cvs.getContext('2d');
    const w = cvs.width = cvs.clientWidth || 420;
    const h = cvs.height = 110;
    ctx.clearRect(0, 0, w, h);
    ctx.strokeStyle = 'rgba(255,255,255,0.06)';
    ctx.lineWidth = 1;
    for (let g = 1; g < 4; g++) {
      const y = Math.round((h / 4) * g);
      ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke();
    }
    const bins = ent.bins || [];
    if (!bins.length) return;
    const grad = ctx.createLinearGradient(0, 0, 0, h);
    grad.addColorStop(0, 'rgba(255,62,165,0.45)');
    grad.addColorStop(0.55, 'rgba(34,211,238,0.28)');
    grad.addColorStop(1, 'rgba(34,211,238,0.02)');
    ctx.beginPath();
    ctx.moveTo(0, h);
    bins.forEach((b, i) => {
      const x = (i / Math.max(1, bins.length - 1)) * w;
      const y = h - Math.max(2, b.e * (h - 10)) - 4;
      ctx.lineTo(x, y);
    });
    ctx.lineTo(w, h);
    ctx.closePath();
    ctx.fillStyle = grad;
    ctx.fill();

    ctx.beginPath();
    bins.forEach((b, i) => {
      const x = (i / Math.max(1, bins.length - 1)) * w;
      const y = h - Math.max(2, b.e * (h - 10)) - 4;
      if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    });
    ctx.strokeStyle = '#38bdf8';
    ctx.lineWidth = 1.6;
    ctx.stroke();
  }

  function editInspectorValue(type) {
    if (!ST.unlocked) return;
    const raw = prompt(`Enter new ${type} value at ${hex8(ST.cursor)} (${ST.littleEndian ? 'Little' : 'Big'} Endian):`);
    if (raw === null || raw.trim() === '') return;
    const s = raw.trim();
    const buf = new ArrayBuffer(8);
    const dv = new DataView(buf);
    const le = ST.littleEndian;
    let len = 0;
    try {
      if (type === 'u8') { dv.setUint8(0, Number(s)); len = 1; }
      else if (type === 'i8') { dv.setInt8(0, Number(s)); len = 1; }
      else if (type === 'u16') { dv.setUint16(0, Number(s), le); len = 2; }
      else if (type === 'i16') { dv.setInt16(0, Number(s), le); len = 2; }
      else if (type === 'u32') { dv.setUint32(0, Number(s), le); len = 4; }
      else if (type === 'i32') { dv.setInt32(0, Number(s), le); len = 4; }
      else if (type === 'hex32') { dv.setUint32(0, parseInt(s.replace(/^0x/i, ''), 16) >>> 0, le); len = 4; }
      else if (type === 'f32') { dv.setFloat32(0, Number(s), le); len = 4; }
    } catch {
      setStatus('Invalid number for ' + type, 'bad');
      return;
    }
    const bytes = new Uint8Array(buf, 0, len);
    for (let i = 0; i < len; i++) {
      if (ST.cursor + i < ST.size) writeByte(ST.cursor + i, bytes[i]);
    }
    setStatus(`Wrote ${type} (${len} bytes) at ${hex8(ST.cursor)}`, 'ok');
  }

  function drawAll() {
    const fileSel = ST.root?.querySelector('#hx-file');
    if (fileSel) {
      fileSel.innerHTML = ST.files.map(f =>
        `<option value="${esc(f.path)}"${f.path === ST.target ? ' selected' : ''}>${esc(f.path)} (${fmtSize(f.size)})${f.modified ? ' *' : ''}</option>`
      ).join('');
    }
    const dl = ST.root?.querySelector('#hx-export');
    if (dl && ST.slotFile && ST.target) {
      dl.href = `/api/hex/download?file=${encodeURIComponent(ST.slotFile)}&target=${encodeURIComponent(ST.target)}`;
    }
    drawRegions();
    drawGrid();
    drawInspector();
    drawPatternTable();
    drawEntropyCanvas();
    drawToolbarState();
  }

  function bindEvents(root) {
    root.addEventListener('change', async (ev) => {
      if (ev.target.id === 'hx-unlock') {
        ST.unlocked = !!ev.target.checked;
        root.querySelector('.hx-workbench')?.classList.toggle('is-unlocked', ST.unlocked);
        setStatus(ST.unlocked ? '⚠ Hex editing UNLOCKED — type hex digits or ASCII directly. Automatic backup will be saved.' : 'Returned to safe Read-Only mode.', ST.unlocked ? 'warn' : 'ok');
        drawInspector();
        drawToolbarState();
      } else if (ev.target.id === 'hx-file') {
        if (ST.edits.size && !confirm('Discard unsaved hex edits and switch files?')) {
          ev.target.value = ST.target;
          return;
        }
        await loadMeta(ST.slotFile, ev.target.value);
      }
    });

    root.addEventListener('click', async (ev) => {
      const cell = ev.target.closest('.hx-b:not(.is-pad), .hx-a:not(.is-pad)');
      if (cell) {
        ST.cursor = Number(cell.dataset.off);
        ST.nibble = 0;
        ST.focusPane = cell.dataset.pane || 'hex';
        drawGrid();
        drawInspector();
        root.querySelector('#hx-grid')?.focus();
        return;
      }
      const jmp = ev.target.closest('[data-jump]');
      if (jmp) { await jumpTo(Number(jmp.dataset.jump)); return; }
      const ed = ev.target.closest('[data-edit-type]');
      if (ed) { editInspectorValue(ed.dataset.editType); return; }
      if (ev.target.id === 'hx-entropy-cvs' && ST.size > 0) {
        const rect = ev.target.getBoundingClientRect();
        const frac = Math.max(0, Math.min(1, (ev.clientX - rect.left) / Math.max(1, rect.width)));
        await jumpTo(Math.floor(frac * (ST.size - 1)));
        return;
      }
      if (ev.target.id === 'hx-endian') {
        ST.littleEndian = !ST.littleEndian;
        drawInspector();
        return;
      }
      const rev = ev.target.closest('[data-rev]');
      if (rev) {
        const off = Number(rev.dataset.rev);
        if (ST.edits.has(off)) {
          ST.edits.delete(off);
          drawGrid(); drawInspector(); drawToolbarState();
        }
        return;
      }
      const btn = ev.target.closest('button');
      if (!btn) return;
      if (btn.id === 'hx-go-btn') {
        const raw = (root.querySelector('#hx-goto')?.value || '').trim();
        const off = raw.toLowerCase().startsWith('0x') ? parseInt(raw, 16) : parseInt(raw, 10);
        if (!isNaN(off)) await jumpTo(off);
      } else if (btn.id === 'hx-find-btn') await doSearch();
      else if (btn.id === 'hx-prev-hit') await stepMatch(-1);
      else if (btn.id === 'hx-next-hit') await stepMatch(1);
      else if (btn.id === 'hx-pg-prev') { await loadSlice(Math.max(0, ST.pageOffset - PAGE_SIZE)); drawGrid(); drawToolbarState(); }
      else if (btn.id === 'hx-pg-next') { await loadSlice(Math.min(Math.max(0, ST.size - 16), ST.pageOffset + PAGE_SIZE)); drawGrid(); drawToolbarState(); }
      else if (btn.id === 'hx-undo') doUndo();
      else if (btn.id === 'hx-redo') doRedo();
      else if (btn.id === 'hx-discard') { ST.edits.clear(); ST.undoStack = []; ST.redoStack = []; drawGrid(); drawInspector(); drawToolbarState(); setStatus('Discarded unsaved hex edits.', 'ok'); }
      else if (btn.id === 'hx-apply') await applyHexEdits(false);
    });

    root.addEventListener('keydown', async (ev) => {
      if (ev.target.tagName === 'INPUT' || ev.target.tagName === 'SELECT') {
        if (ev.key === 'Enter' && ev.target.id === 'hx-q') { ev.preventDefault(); await doSearch(); }
        if (ev.key === 'Enter' && ev.target.id === 'hx-goto') {
          ev.preventDefault();
          const raw = ev.target.value.trim();
          const off = raw.toLowerCase().startsWith('0x') ? parseInt(raw, 16) : parseInt(raw, 10);
          if (!isNaN(off)) await jumpTo(off);
        }
        return;
      }
      if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === 'z') { ev.preventDefault(); doUndo(); return; }
      if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === 'y') { ev.preventDefault(); doRedo(); return; }
      if (ev.key === 'ArrowRight') { ev.preventDefault(); await jumpTo(ST.cursor + 1); return; }
      if (ev.key === 'ArrowLeft') { ev.preventDefault(); await jumpTo(ST.cursor - 1); return; }
      if (ev.key === 'ArrowDown') { ev.preventDefault(); await jumpTo(ST.cursor + 16); return; }
      if (ev.key === 'ArrowUp') { ev.preventDefault(); await jumpTo(ST.cursor - 16); return; }

      if (ST.focusPane === 'hex' && /^[0-9a-fA-F]$/.test(ev.key)) {
        ev.preventDefault();
        if (!ST.unlocked) { setStatus('Read-only mode: tick the expert warning checkbox to edit bytes.', 'warn'); return; }
        const cur = byteAt(ST.cursor);
        if (cur == null) return;
        const nib = parseInt(ev.key, 16);
        const nextVal = ST.nibble === 0 ? ((nib << 4) | (cur & 0x0F)) : ((cur & 0xF0) | nib);
        writeByte(ST.cursor, nextVal);
        if (ST.nibble === 0) {
          ST.nibble = 1;
        } else {
          ST.nibble = 0;
          if (ST.cursor + 1 < ST.size) await jumpTo(ST.cursor + 1);
        }
      } else if (ST.focusPane === 'ascii' && ev.key.length === 1 && !ev.ctrlKey && !ev.metaKey && !ev.altKey) {
        const code = ev.key.charCodeAt(0);
        if (code >= 32 && code <= 126) {
          ev.preventDefault();
          if (!ST.unlocked) { setStatus('Read-only mode: tick the expert warning checkbox to edit bytes.', 'warn'); return; }
          writeByte(ST.cursor, code);
          if (ST.cursor + 1 < ST.size) await jumpTo(ST.cursor + 1);
        }
      }
    });
  }

  function renderHtml(slotFile) {
    return `
      <div class="hx-shell" data-hx-slot="${esc(slotFile)}">
        <div class="hx-danger-banner" role="alert">
          <div class="hx-danger-head">
            <span class="hx-danger-badge">EXPERTS ONLY · RAW HEX EDITOR</span>
            <strong>Do NOT touch this if you do not know what you are doing!</strong>
          </div>
          <p>Editing raw hex bytes directly modifies your decrypted GTA VI save file. Breaking a <code>JSAV</code> header, section offset, length, or JSON syntax can <strong>permanently corrupt your save</strong> or prevent GTA VI from loading it. Vice Custom automatically keeps a pre-edit backup and runs a <code>JSAV</code> + JSON integrity check before saving.</p>
          <label class="hx-unlock-row">
            <input type="checkbox" id="hx-unlock"${ST.unlocked ? ' checked' : ''}>
            <span>I know what I’m doing — unlock raw Hex &amp; ASCII editing</span>
          </label>
        </div>

        <div class="hx-toolbar">
          <select id="hx-file" class="hx-sel" title="Select file inside save"></select>
          <div class="hx-group">
            <input id="hx-goto" class="hx-inp" placeholder="Offset 0x0000" style="width:128px">
            <button type="button" class="btn small" id="hx-go-btn">Jump</button>
          </div>
          <div class="hx-group">
            <select id="hx-mode" class="hx-sel" style="width:82px">
              <option value="hex"${ST.searchMode === 'hex' ? ' selected' : ''}>Hex</option>
              <option value="text"${ST.searchMode === 'text' ? ' selected' : ''}>Text</option>
            </select>
            <input id="hx-q" class="hx-inp" placeholder="4A 53 ?? 56 or 0x41102f7b" value="${esc(ST.searchQuery)}" style="width:205px">
            <button type="button" class="btn small" id="hx-find-btn">Find</button>
            <button type="button" class="btn small" id="hx-prev-hit" title="Previous match">↑</button>
            <button type="button" class="btn small" id="hx-next-hit" title="Next match">↓</button>
            <span class="hx-muted" id="hx-match-info"></span>
          </div>
          <div class="hx-group" style="margin-left:auto">
            <button type="button" class="btn small" id="hx-undo" title="Undo (Ctrl+Z)" disabled>Undo</button>
            <button type="button" class="btn small" id="hx-redo" title="Redo (Ctrl+Y)" disabled>Redo</button>
            <button type="button" class="btn small" id="hx-discard" disabled>Discard</button>
            <a class="btn small" id="hx-export" href="#" download>Export Raw</a>
            <button type="button" class="btn small primary" id="hx-apply" disabled>Apply Hex</button>
          </div>
        </div>

        <div class="hx-bar-meta">
          <div class="hx-group">
            <button type="button" class="btn small" id="hx-pg-prev">← Prev 4 KB</button>
            <span class="hx-muted" id="hx-page-info">—</span>
            <button type="button" class="btn small" id="hx-pg-next">Next 4 KB →</button>
          </div>
          <span class="hx-status" id="hx-status">Ready</span>
        </div>

        <div class="hx-workbench${ST.unlocked ? ' is-unlocked' : ''}">
          <aside class="hx-pane hx-left" id="hx-regions"></aside>
          <div class="hx-pane hx-center">
            <div class="hx-grid-head">
              <span class="hx-off">OFFSET</span>
              <span class="hx-hex">00 01 02 03 04 05 06 07  08 09 0A 0B 0C 0D 0E 0F</span>
              <span class="hx-ascii">ASCII</span>
            </div>
            <div class="hx-grid" id="hx-grid" tabindex="0"></div>
          </div>
          <aside class="hx-pane hx-right" id="hx-inspector"></aside>
        </div>

        <div class="hx-bottom-grid">
          <div class="hx-pane">
            <div class="hx-pane-h">Pattern Data · GTA VI Structure</div>
            <div class="hx-pt-scroll">
              <table class="hx-pt-table">
                <thead><tr><th>Name</th><th>Start</th><th>End</th><th>Size</th><th>Type</th><th>ID / Hash</th></tr></thead>
                <tbody id="hx-pattern-body"></tbody>
              </table>
            </div>
          </div>
          <div class="hx-pane">
            <div class="hx-pane-h" style="display:flex;justify-content:space-between;align-items:center">
              <span>Data Information · Shannon Entropy</span>
              <span class="hx-muted" id="hx-entropy-meta">—</span>
            </div>
            <div class="hx-ent-wrap">
              <div id="hx-byte-classes"></div>
              <canvas id="hx-entropy-cvs" class="hx-entropy-cvs" title="Click anywhere on the entropy curve to jump to that offset"></canvas>
              <div class="hx-muted" style="font-size:10.5px;margin-top:4px">Click anywhere on the entropy graph to jump directly to that offset in the save.</div>
            </div>
          </div>
        </div>
      </div>`;
  }

  function mount(container, slotFile) {
    if (!container || !slotFile) return;
    const root = container.querySelector('.hx-shell');
    if (!root) return;
    if (ST.root !== root) {
      ST.root = root;
      bindEvents(root);
    }
    if (ST.slotFile !== slotFile || !ST.files.length) {
      loadMeta(slotFile);
    } else {
      drawAll();
    }
  }

  window.VCHexEditor = { renderHtml, mount };
})();
