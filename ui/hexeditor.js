// Vice Custom — Pro Hex Studio (60 FPS Virtualized 3 AM Dark Hex Editor for GTA VI Saves)
// Exposes window.VCHexEditor = { renderHtml(slotFile), mount(container, slotFile) }
(() => {
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const hex2 = b => b.toString(16).toUpperCase().padStart(2, '0');
  const hex8 = n => '0x' + (n >>> 0).toString(16).toUpperCase().padStart(8, '0');
  const fmtSize = b => b >= 1048576 ? (b / 1048576).toFixed(2) + ' MB' : b >= 1024 ? (b / 1024).toFixed(1) + ' KB' : b + ' B';

  const ROW_H = 26;       // fixed pixel height per 16-byte row for 60 FPS virtual scrolling
  const OVERSCAN = 8;     // extra rows rendered above & below viewport

  const CRC_TABLE = (() => {
    const t = new Uint32Array(256);
    for (let i = 0; i < 256; i++) {
      let c = i;
      for (let k = 0; k < 8; k++) c = (c & 1) ? (0xEDB88320 ^ (c >>> 1)) : (c >>> 1);
      t[i] = c >>> 0;
    }
    return t;
  })();
  function crc32Bytes(arr) {
    let c = 0xFFFFFFFF;
    for (let i = 0; i < arr.length; i++) c = CRC_TABLE[(c ^ arr[i]) & 0xFF] ^ (c >>> 8);
    return (c ^ 0xFFFFFFFF) >>> 0;
  }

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
    pageSize: 16384,       // 16 KB default — instant with virtual scrolling
    pageOffset: 0,
    sliceBytes: new Uint8Array(0),
    cursor: 0,
    selAnchor: null,       // multi-byte selection anchor (Shift+Click or drag)
    dragging: false,
    nibble: 0,             // 0 = high nibble, 1 = low nibble
    focusPane: 'hex',      // 'hex' | 'ascii'
    littleEndian: true,
    unlocked: false,       // MUST stay false until user explicitly unlocks expert warning!
    leftTab: 'regions',    // 'regions' | 'bookmarks'
    dockTab: 'entropy',    // 'entropy' | 'patterns'
    dockOpen: true,
    regFilter: '',
    edits: new Map(),      // offset -> {orig, val}
    bookmarks: [],         // [{offset, label}]
    undoStack: [],
    redoStack: [],
    searchQuery: '',
    searchMode: 'hex',
    matches: [],
    matchSet: new Set(),
    matchIdx: -1,
    statusMsg: '',
    statusTone: '',
    busy: false,
    root: null,
    winStart: -1,
    winEnd: -1,
    scrollRaf: 0,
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

  // O(log N) binary search over sorted regions
  function regionAt(off) {
    const regs = ST.regions;
    let lo = 0, hi = regs.length - 1;
    while (lo <= hi) {
      const mid = (lo + hi) >>> 1;
      const r = regs[mid];
      if (off < r.offset) hi = mid - 1;
      else if (off >= r.offset + r.length) lo = mid + 1;
      else return r;
    }
    return null;
  }

  function rebuildMatchSet() {
    const s = new Set();
    const p0 = ST.pageOffset;
    const p1 = p0 + ST.sliceBytes.length;
    for (const m of ST.matches) {
      if (m.offset + m.length >= p0 && m.offset < p1) {
        for (let k = 0; k < m.length; k++) s.add(m.offset + k);
      }
    }
    ST.matchSet = s;
  }

  function selRange() {
    if (ST.selAnchor == null || ST.selAnchor === ST.cursor) return [ST.cursor, ST.cursor];
    return ST.selAnchor < ST.cursor ? [ST.selAnchor, ST.cursor] : [ST.cursor, ST.selAnchor];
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
      ST.regions = (d.regions || [])
        .map((r, i) => ({...r, color: REG_COLORS[i % REG_COLORS.length]}))
        .sort((a, b) => a.offset - b.offset);
      ST.entropy = d.entropy || null;
      ST.localEdit = !!d.localEdit;
      ST.edits.clear();
      ST.undoStack = [];
      ST.redoStack = [];
      ST.matches = [];
      ST.matchSet.clear();
      ST.matchIdx = -1;
      ST.pageOffset = 0;
      ST.cursor = 0;
      ST.selAnchor = null;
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
    const q = new URLSearchParams({file: ST.slotFile, target: ST.target, offset: String(aligned), length: String(ST.pageSize)});
    const d = await apiJson('/api/hex/slice?' + q.toString());
    ST.pageOffset = d.offset || 0;
    ST.size = d.total ?? ST.size;
    ST.sliceBytes = b64ToBytes(d.b64);
    ST.winStart = -1;
    ST.winEnd = -1;
    rebuildMatchSet();
  }

  function scrollCursorIntoView(instant = true) {
    const grid = ST.root?.querySelector('#hx-grid');
    if (!grid) return;
    const rel = ST.cursor - ST.pageOffset;
    if (rel < 0 || rel >= ST.sliceBytes.length) return;
    const rowIdx = Math.floor(rel / 16);
    const rowTop = rowIdx * ROW_H;
    const rowBot = rowTop + ROW_H;
    const viewTop = grid.scrollTop;
    const viewBot = viewTop + grid.clientHeight;
    if (rowTop < viewTop) {
      grid.scrollTo({top: Math.max(0, rowTop - ROW_H), behavior: instant ? 'instant' : 'smooth'});
    } else if (rowBot > viewBot) {
      grid.scrollTo({top: Math.max(0, rowBot - grid.clientHeight + ROW_H), behavior: instant ? 'instant' : 'smooth'});
    }
  }

  async function jumpTo(offset, extendSel = false) {
    const targetOff = Math.max(0, Math.min(offset, Math.max(0, ST.size - 1)));
    if (extendSel) {
      if (ST.selAnchor == null) ST.selAnchor = ST.cursor;
    } else {
      ST.selAnchor = null;
    }
    ST.cursor = targetOff;
    ST.nibble = 0;
    let reloaded = false;
    if (targetOff < ST.pageOffset || targetOff >= ST.pageOffset + ST.sliceBytes.length) {
      const pageStart = Math.max(0, Math.floor((targetOff - 256) / 16) * 16);
      await loadSlice(pageStart);
      reloaded = true;
    }
    scrollCursorIntoView(true);
    if (reloaded) drawGrid(true);
    else {
      drawGrid(false);
      syncSelectionClasses();
    }
    drawInspector();
    highlightActiveRegion();
    drawToolbarState();
  }

  function writeByte(off, newVal) {
    if (!ST.unlocked) {
      setStatus('Read-only mode: click Unlock Raw Editing above to modify bytes.', 'warn');
      return;
    }
    const orig = origByteAt(off);
    const prev = byteAt(off);
    if (prev === newVal) return;
    ST.undoStack.push({off, prev, next: newVal, orig});
    ST.redoStack = [];
    if (newVal === orig) ST.edits.delete(off);
    else ST.edits.set(off, {orig, val: newVal});
    drawGrid(true);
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
    ST.selAnchor = null;
    ST.nibble = 0;
    scrollCursorIntoView(true);
    drawGrid(true); drawInspector(); highlightActiveRegion(); drawToolbarState();
  }

  function doRedo() {
    const op = ST.redoStack.pop();
    if (!op) return;
    ST.undoStack.push(op);
    if (op.next === op.orig) ST.edits.delete(op.off);
    else ST.edits.set(op.off, {orig: op.orig, val: op.next});
    ST.cursor = op.off;
    ST.selAnchor = null;
    ST.nibble = 0;
    scrollCursorIntoView(true);
    drawGrid(true); drawInspector(); highlightActiveRegion(); drawToolbarState();
  }

  async function doSearch() {
    const q = (ST.root?.querySelector('#hx-q')?.value || '').trim();
    const mode = ST.root?.querySelector('#hx-mode')?.value || 'hex';
    ST.searchQuery = q;
    ST.searchMode = mode;
    if (!q) { ST.matches = []; ST.matchSet.clear(); ST.matchIdx = -1; drawGrid(true); drawToolbarState(); return; }
    setStatus(`Searching ${mode === 'hex' ? 'hex pattern' : 'text'}…`);
    try {
      const d = await apiJson('/api/hex/search', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({file: ST.slotFile, target: ST.target, query: q, mode}),
      });
      ST.matches = d.matches || [];
      ST.matchIdx = ST.matches.length ? 0 : -1;
      rebuildMatchSet();
      if (ST.matches.length) {
        await jumpTo(ST.matches[0].offset);
        drawGrid(true);
        setStatus(`Found ${ST.matches.length}${d.truncated ? '+' : ''} match(es)`, 'ok');
      } else {
        drawGrid(true);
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
      {k: 'Binary (8b)', v: '0b' + b0.toString(2).padStart(8, '0')},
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
      rows.push({k: 'float32', v: Number(dv.getFloat32(0, le)).toPrecision(6), edit: 'f32'});
      rows.push({k: 'RGBA8', v: `rgba(${buf[0]},${buf[1]},${buf[2]},${(buf[3]/255).toFixed(2)})`, swatch: `rgba(${buf[0]},${buf[1]},${buf[2]},${(buf[3]/255).toFixed(2)})`});
    }
    if (avail >= 8) {
      try { rows.push({k: 'uint64_t', v: dv.getBigUint64(0, le).toString()}); } catch {}
      rows.push({k: 'float64', v: Number(dv.getFloat64(0, le)).toPrecision(8)});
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

  function drawDangerBanner() {
    const wrap = ST.root?.querySelector('#hx-danger-wrap');
    if (!wrap) return;
    if (ST.unlocked) {
      wrap.innerHTML = `
        <div class="hx-safety-ribbon is-unlocked" role="status">
          <div class="hx-safety-left">
            <span class="hx-danger-badge is-live">UNLOCKED · LIVE EDIT</span>
            <span class="hx-safety-msg">Raw Hex &amp; ASCII editing active. Automatic pre-edit <code>.bak</code> backup &amp; <code>JSAV</code> + JSON validation enforced before saving.</span>
          </div>
          <button type="button" class="hx-ribbon-btn is-lock" id="hx-lock-btn">Lock Read-Only</button>
        </div>`;
    } else {
      wrap.innerHTML = `
        <div class="hx-safety-ribbon is-locked" role="alert">
          <div class="hx-safety-left">
            <span class="hx-danger-badge">EXPERTS ONLY · RAW HEX</span>
            <span class="hx-safety-msg"><strong>Do not touch unless you know what you’re doing.</strong> Breaking a <code>JSAV</code> header, offset, or JSON byte can corrupt your save. Auto-backup &amp; validation stay on.</span>
          </div>
          <label class="hx-unlock-pill" title="Acknowledge warning to enable byte editing">
            <input type="checkbox" id="hx-unlock">
            <span>Unlock Raw Editing</span>
          </label>
        </div>`;
    }
  }

  function drawToolbarState() {
    if (!ST.root) return;
    const applyBtn = ST.root.querySelector('#hx-apply');
    const discBtn = ST.root.querySelector('#hx-discard');
    const undoBtn = ST.root.querySelector('#hx-undo');
    const redoBtn = ST.root.querySelector('#hx-redo');
    const mInfo = ST.root.querySelector('#hx-match-info');
    const pgInfo = ST.root.querySelector('#hx-page-info');
    const selInfo = ST.root.querySelector('#hx-sel-info');
    if (applyBtn) {
      applyBtn.disabled = !ST.unlocked || ST.edits.size === 0 || ST.busy;
      applyBtn.textContent = ST.edits.size ? `Apply (${ST.edits.size}B)` : 'Apply Hex';
    }
    if (discBtn) discBtn.disabled = ST.edits.size === 0;
    if (undoBtn) undoBtn.disabled = ST.undoStack.length === 0;
    if (redoBtn) redoBtn.disabled = ST.redoStack.length === 0;
    if (mInfo) mInfo.textContent = ST.matches.length ? `${ST.matchIdx + 1}/${ST.matches.length}` : '';
    if (pgInfo) {
      const end = Math.min(ST.size, ST.pageOffset + ST.sliceBytes.length);
      pgInfo.textContent = `${hex8(ST.pageOffset)} – ${hex8(Math.max(0, end - 1))} / ${fmtSize(ST.size)}`;
    }
    if (selInfo) {
      const [s0, s1] = selRange();
      const len = s1 - s0 + 1;
      if (len > 1 && len <= 8192) {
        const bytes = [];
        for (let o = s0; o <= s1; o++) {
          const v = byteAt(o);
          if (v != null) bytes.push(v);
        }
        const crc = bytes.length ? hex8(crc32Bytes(bytes)) : '—';
        selInfo.innerHTML = `Sel <b>${hex8(s0)}–${hex8(s1)}</b> · ${len} B · CRC32 <b>${crc}</b>`;
      } else {
        selInfo.innerHTML = `Cursor <b>${hex8(ST.cursor)}</b> · ${ST.focusPane.toUpperCase()}`;
      }
    }
  }

  // Fast O(visible) class toggle without rebuilding DOM on click / drag / arrow navigation
  function syncSelectionClasses() {
    const grid = ST.root?.querySelector('#hx-grid');
    if (!grid) return;
    const [sel0, sel1] = selRange();
    const hasSel = sel1 > sel0;
    const cells = grid.querySelectorAll('.hx-b:not(.is-pad), .hx-a:not(.is-pad)');
    for (let i = 0; i < cells.length; i++) {
      const el = cells[i];
      const off = Number(el.dataset.off);
      el.classList.toggle('is-cur', off === ST.cursor);
      el.classList.toggle('is-sel', hasSel && off >= sel0 && off <= sel1);
    }
  }

  // 60 FPS Virtualized Grid Renderer — renders ONLY the visible viewport rows + overscan
  function drawGrid(force = false) {
    const grid = ST.root?.querySelector('#hx-grid');
    if (!grid) return;
    const totalRows = Math.ceil(ST.sliceBytes.length / 16);
    if (!totalRows) {
      grid.innerHTML = '<div class="hx-empty">Empty file.</div>';
      ST.winStart = -1;
      ST.winEnd = -1;
      return;
    }

    const viewH = grid.clientHeight || 540;
    const scrollTop = grid.scrollTop || 0;
    const startRow = Math.max(0, Math.floor(scrollTop / ROW_H) - OVERSCAN);
    const endRow = Math.min(totalRows, Math.ceil((scrollTop + viewH) / ROW_H) + OVERSCAN);

    if (!force && startRow === ST.winStart && endRow === ST.winEnd) {
      return;
    }
    ST.winStart = startRow;
    ST.winEnd = endRow;

    const topPad = startRow * ROW_H;
    const botPad = Math.max(0, (totalRows - endRow) * ROW_H);
    const [sel0, sel1] = selRange();
    const hasSel = sel1 > sel0;
    const matchSet = ST.matchSet;
    const rows = [];

    if (topPad > 0) rows.push(`<div class="hx-spacer" style="height:${topPad}px"></div>`);

    for (let r = startRow; r < endRow; r++) {
      const rowOff = ST.pageOffset + r * 16;
      const rowReg = regionAt(rowOff);
      const stripe = rowReg ? ` style="--reg-c:${rowReg.color}"` : '';
      const zebra = (r & 1) ? ' is-alt' : '';
      let hexCols = '';
      let ascCols = '';
      for (let c = 0; c < 16; c++) {
        const idx = r * 16 + c;
        const off = rowOff + c;
        if (idx >= ST.sliceBytes.length) {
          hexCols += '<span class="hx-b is-pad">  </span>';
          ascCols += '<span class="hx-a is-pad"> </span>';
          continue;
        }
        const edited = ST.edits.has(off);
        const val = edited ? ST.edits.get(off).val : ST.sliceBytes[idx];
        const inSel = hasSel && off >= sel0 && off <= sel1;
        const isHit = matchSet.has(off);
        const cls = ['hx-b'];
        if (off === ST.cursor) cls.push('is-cur');
        if (inSel) cls.push('is-sel');
        if (edited) cls.push('is-mod');
        else if (isHit) cls.push('is-hit');
        else if (val === 0) cls.push('is-zero');
        else if (val >= 32 && val <= 126) cls.push('is-asc');
        else cls.push('is-hi');
        if (c === 7) cls.push('is-gap');

        const reg = (rowReg && off < rowReg.offset + rowReg.length) ? rowReg : regionAt(off);
        const bgTint = (!edited && !inSel && !isHit && off !== ST.cursor && reg && (reg.kind === 'header' || reg.kind === 'table'))
          ? ` style="background:${reg.color}20"` : '';
        hexCols += `<span class="${cls.join(' ')}" data-off="${off}" data-pane="hex"${bgTint}>${hex2(val)}</span>`;

        const ch = (val >= 32 && val <= 126) ? esc(String.fromCharCode(val)) : '·';
        const acls = ['hx-a'];
        if (off === ST.cursor) acls.push('is-cur');
        if (inSel) acls.push('is-sel');
        if (edited) acls.push('is-mod');
        else if (isHit) acls.push('is-hit');
        else if (val < 32 || val > 126) acls.push('is-zero');
        ascCols += `<span class="${acls.join(' ')}" data-off="${off}" data-pane="ascii">${ch}</span>`;
      }
      rows.push(`<div class="hx-row${zebra}"${stripe}><span class="hx-off">${hex8(rowOff)}</span><span class="hx-hex">${hexCols}</span><span class="hx-ascii">${ascCols}</span></div>`);
    }

    if (botPad > 0) rows.push(`<div class="hx-spacer" style="height:${botPad}px"></div>`);
    grid.innerHTML = rows.join('');
  }

  function highlightActiveRegion() {
    const reg = regionAt(ST.cursor);
    const list = ST.root?.querySelector('#hx-regions');
    if (!list) return;
    list.querySelectorAll('.hx-reg-btn.is-active').forEach(b => b.classList.remove('is-active'));
    if (reg) {
      const btn = list.querySelector(`.hx-reg-btn[data-jump="${reg.offset}"]`);
      if (btn) btn.classList.add('is-active');
    }
  }

  function drawInspector() {
    const ins = ST.root?.querySelector('#hx-inspector');
    if (!ins) return;
    const reg = regionAt(ST.cursor);
    const rows = decodeInspector(ST.cursor);
    const patches = [...ST.edits.entries()].sort((a, b) => a[0] - b[0]);
    ins.innerHTML = `
      <div class="hx-pane-h hx-pane-flex">
        <span>Data Inspector</span>
        <button type="button" class="hx-end-btn" id="hx-endian" title="Toggle Little / Big Endian">${ST.littleEndian ? 'LITTLE ENDIAN' : 'BIG ENDIAN'}</button>
      </div>
      <div class="hx-cur-meta">
        <div><span>Offset</span><code>${hex8(ST.cursor)} (${ST.cursor.toLocaleString()})</code></div>
        <div><span>Region</span><code style="color:${reg ? reg.color : '#e2ebff'}" title="${esc(reg ? reg.name : '')}">${esc(reg ? reg.name : '—')}</code></div>
        <div><span>Mode</span><code class="hx-mode-chip ${ST.unlocked ? 'is-live' : 'is-ro'}">${ST.unlocked ? 'UNLOCKED' : 'READ-ONLY'}</code></div>
      </div>
      <div class="hx-ins-table">
        ${rows.map(r => `<div class="hx-ins-row"><span>${esc(r.k)}</span><span class="hx-ins-v">${r.swatch ? `<i class="hx-swatch" style="background:${r.swatch}"></i>` : ''}<code class="hx-copy-val" data-copy-v="${esc(r.v)}" title="Click to copy">${esc(r.v)}</code>${r.edit && ST.unlocked ? `<button type="button" class="hx-ed-btn" data-edit-type="${r.edit}" title="Edit ${esc(r.k)} at cursor">✎</button>` : ''}</span></div>`).join('')}
      </div>
      <div class="hx-pane-h hx-pane-flex" style="margin-top:auto">
        <span>Modified Bytes</span>
        <span class="hx-count-pill${patches.length ? ' is-hot' : ''}">${patches.length}</span>
      </div>
      <div class="hx-patches">
        ${patches.length ? patches.slice(0, 80).map(([off, e]) =>
          `<div class="hx-patch-row"><button type="button" class="hx-jump-btn" data-jump="${off}">${hex8(off)}</button><code>${hex2(e.orig)} → ${hex2(e.val)}</code><button type="button" class="hx-rev-btn" data-rev="${off}" title="Revert byte">×</button></div>`
        ).join('') : '<div class="hx-muted">No bytes modified yet.</div>'}
      </div>`;
  }

  function drawRegions() {
    const el = ST.root?.querySelector('#hx-regions');
    if (!el) return;
    const q = ST.regFilter.trim().toLowerCase();
    const filtered = q
      ? ST.regions.filter(r => `${r.name} ${r.hash || ''} ${r.kind || ''}`.toLowerCase().includes(q))
      : ST.regions;
    const curReg = regionAt(ST.cursor);
    el.innerHTML = `
      <div class="hx-left-tabs">
        <button type="button" class="hx-ltab${ST.leftTab === 'regions' ? ' is-on' : ''}" data-ltab="regions">Regions <em>${ST.regions.length}</em></button>
        <button type="button" class="hx-ltab${ST.leftTab === 'bookmarks' ? ' is-on' : ''}" data-ltab="bookmarks">Pins <em>${ST.bookmarks.length}</em></button>
      </div>
      ${ST.leftTab === 'regions' ? `
        <div class="hx-reg-filter"><input id="hx-reg-q" class="hx-inp" style="width:100%" placeholder="Filter sections or hash…" value="${esc(ST.regFilter)}"></div>
        <div class="hx-reg-list">
          ${filtered.map(r => `
            <button type="button" class="hx-reg-btn${curReg && curReg.offset === r.offset ? ' is-active' : ''}" data-jump="${r.offset}" style="--reg-c:${r.color}">
              <span class="hx-reg-top"><strong>${esc(r.name)}</strong><span class="hx-tag is-${esc(r.kind)}">${esc(r.kind)}</span></span>
              <span class="hx-reg-sub">${hex8(r.offset)} · ${fmtSize(r.length)}</span>
            </button>`).join('') || '<div class="hx-muted" style="padding:12px">No matching regions.</div>'}
        </div>
      ` : `
        <div class="hx-reg-list">
          ${ST.bookmarks.map((bm, i) => `
            <div class="hx-bm-row">
              <button type="button" class="hx-bm-jump" data-jump="${bm.offset}"><strong>${esc(bm.label)}</strong><span>${hex8(bm.offset)}</span></button>
              <button type="button" class="hx-rev-btn" data-del-bm="${i}" title="Remove pin">×</button>
            </div>`).join('') || '<div class="hx-muted" style="padding:12px">No pinned offsets yet. Click <b>★ Pin</b> in the toolbar to bookmark the current offset.</div>'}
        </div>
      `}`;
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

  function drawEntropyCanvas(hoverX = null) {
    const cvs = ST.root?.querySelector('#hx-entropy-cvs');
    const meta = ST.root?.querySelector('#hx-entropy-meta');
    const clsBar = ST.root?.querySelector('#hx-byte-classes');
    const ent = ST.entropy;
    if (!cvs || !ent) return;
    if (meta && hoverX == null) meta.textContent = `Avg: ${(ent.avg * 8).toFixed(2)} / 8.00 bits`;
    if (clsBar && ent.classes && hoverX == null) {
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
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const cssW = cvs.clientWidth || 720;
    const cssH = 104;
    cvs.width = Math.round(cssW * dpr);
    cvs.height = Math.round(cssH * dpr);
    const ctx = cvs.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, cssW, cssH);

    ctx.strokeStyle = 'rgba(255,255,255,0.05)';
    ctx.lineWidth = 1;
    for (let g = 1; g < 4; g++) {
      const y = Math.round((cssH / 4) * g) + 0.5;
      ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(cssW, y); ctx.stroke();
    }
    const bins = ent.bins || [];
    if (!bins.length) return;
    const grad = ctx.createLinearGradient(0, 0, 0, cssH);
    grad.addColorStop(0, 'rgba(255,62,165,0.42)');
    grad.addColorStop(0.55, 'rgba(34,211,238,0.26)');
    grad.addColorStop(1, 'rgba(34,211,238,0.02)');
    ctx.beginPath();
    ctx.moveTo(0, cssH);
    bins.forEach((b, i) => {
      const x = (i / Math.max(1, bins.length - 1)) * cssW;
      const y = cssH - Math.max(2, b.e * (cssH - 10)) - 4;
      ctx.lineTo(x, y);
    });
    ctx.lineTo(cssW, cssH);
    ctx.closePath();
    ctx.fillStyle = grad;
    ctx.fill();

    ctx.beginPath();
    bins.forEach((b, i) => {
      const x = (i / Math.max(1, bins.length - 1)) * cssW;
      const y = cssH - Math.max(2, b.e * (cssH - 10)) - 4;
      if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    });
    ctx.strokeStyle = '#38bdf8';
    ctx.lineWidth = 1.6;
    ctx.stroke();

    if (hoverX != null && hoverX >= 0 && hoverX <= cssW && ST.size > 0) {
      const frac = hoverX / Math.max(1, cssW);
      const binIdx = Math.min(bins.length - 1, Math.max(0, Math.round(frac * (bins.length - 1))));
      const off = Math.floor(frac * (ST.size - 1));
      const reg = regionAt(off);
      ctx.strokeStyle = 'rgba(255, 62, 165, 0.9)';
      ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(hoverX, 0); ctx.lineTo(hoverX, cssH); ctx.stroke();
      if (meta) {
        meta.textContent = `${hex8(off)} · ${(bins[binIdx].e * 8).toFixed(2)} bits${reg ? ' · ' + reg.name : ''}`;
      }
    }
  }

  function syncDockState() {
    const dock = ST.root?.querySelector('#hx-dock');
    if (!dock) return;
    dock.classList.toggle('is-collapsed', !ST.dockOpen);
    dock.querySelectorAll('[data-dtab]').forEach(b => b.classList.toggle('is-on', b.dataset.dtab === ST.dockTab));
    const pEnt = dock.querySelector('#hx-dock-entropy');
    const pPat = dock.querySelector('#hx-dock-patterns');
    if (pEnt) pEnt.hidden = ST.dockTab !== 'entropy';
    if (pPat) pPat.hidden = ST.dockTab !== 'patterns';
    const tog = dock.querySelector('#hx-dock-toggle');
    if (tog) tog.textContent = ST.dockOpen ? '▾ Hide' : '▴ Expand';
    if (ST.dockOpen && ST.dockTab === 'entropy') requestAnimationFrame(() => drawEntropyCanvas());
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
    drawDangerBanner();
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
    ST.root?.querySelector('.hx-workbench')?.classList.toggle('is-unlocked', ST.unlocked);
    drawRegions();
    drawGrid(true);
    drawInspector();
    drawPatternTable();
    syncDockState();
    drawToolbarState();
  }

  function bindEvents(root) {
    const grid = root.querySelector('#hx-grid');
    if (grid) {
      grid.addEventListener('scroll', () => {
        if (ST.scrollRaf) return;
        ST.scrollRaf = requestAnimationFrame(() => {
          ST.scrollRaf = 0;
          drawGrid(false);
        });
      }, {passive: true});
    }

    root.addEventListener('change', async (ev) => {
      if (ev.target.id === 'hx-unlock') {
        ST.unlocked = !!ev.target.checked;
        drawDangerBanner();
        root.querySelector('.hx-workbench')?.classList.toggle('is-unlocked', ST.unlocked);
        setStatus(ST.unlocked ? 'Hex editing UNLOCKED — type hex digits or ASCII directly. Automatic backup will be saved.' : 'Returned to safe Read-Only mode.', ST.unlocked ? 'warn' : 'ok');
        drawInspector();
        drawToolbarState();
      } else if (ev.target.id === 'hx-file') {
        if (ST.edits.size && !confirm('Discard unsaved hex edits and switch files?')) {
          ev.target.value = ST.target;
          return;
        }
        await loadMeta(ST.slotFile, ev.target.value);
      } else if (ev.target.id === 'hx-pgsize') {
        ST.pageSize = Number(ev.target.value) || 16384;
        await loadSlice(ST.pageOffset);
        drawGrid(true);
        drawToolbarState();
      }
    });

    root.addEventListener('input', (ev) => {
      if (ev.target.id === 'hx-reg-q') {
        ST.regFilter = ev.target.value;
        const pos = ev.target.selectionStart;
        drawRegions();
        const inp = root.querySelector('#hx-reg-q');
        if (inp) { inp.focus(); inp.setSelectionRange(pos, pos); }
      }
    });

    root.addEventListener('mousedown', (ev) => {
      const cell = ev.target.closest('.hx-b:not(.is-pad), .hx-a:not(.is-pad)');
      if (!cell || ev.button !== 0) return;
      const off = Number(cell.dataset.off);
      ST.focusPane = cell.dataset.pane || 'hex';
      if (ev.shiftKey) {
        if (ST.selAnchor == null) ST.selAnchor = ST.cursor;
        ST.cursor = off;
      } else {
        ST.selAnchor = off;
        ST.cursor = off;
        ST.dragging = true;
      }
      ST.nibble = 0;
      syncSelectionClasses();
      drawInspector();
      highlightActiveRegion();
      drawToolbarState();
      root.querySelector('#hx-grid')?.focus({preventScroll: true});
    });

    root.addEventListener('mouseover', (ev) => {
      if (!ST.dragging) return;
      const cell = ev.target.closest('.hx-b:not(.is-pad), .hx-a:not(.is-pad)');
      if (!cell) return;
      const off = Number(cell.dataset.off);
      if (off !== ST.cursor) {
        ST.cursor = off;
        syncSelectionClasses();
        drawToolbarState();
      }
    });

    window.addEventListener('mouseup', () => {
      if (ST.dragging) {
        ST.dragging = false;
        if (ST.selAnchor === ST.cursor) ST.selAnchor = null;
        syncSelectionClasses();
        drawInspector();
        highlightActiveRegion();
        drawToolbarState();
      }
    });

    root.addEventListener('mousemove', (ev) => {
      if (ev.target.id === 'hx-entropy-cvs') {
        const rect = ev.target.getBoundingClientRect();
        drawEntropyCanvas(ev.clientX - rect.left);
      }
    });

    root.addEventListener('mouseleave', (ev) => {
      if (ev.target.id === 'hx-entropy-cvs') drawEntropyCanvas(null);
    }, true);

    root.addEventListener('click', async (ev) => {
      const copyEl = ev.target.closest('[data-copy-v]');
      if (copyEl && navigator.clipboard) {
        navigator.clipboard.writeText(copyEl.dataset.copyV).then(() => setStatus(`Copied "${copyEl.dataset.copyV}"`, 'ok'));
        return;
      }
      const ltab = ev.target.closest('[data-ltab]');
      if (ltab) {
        ST.leftTab = ltab.dataset.ltab;
        drawRegions();
        return;
      }
      const dtab = ev.target.closest('[data-dtab]');
      if (dtab) {
        ST.dockTab = dtab.dataset.dtab;
        ST.dockOpen = true;
        syncDockState();
        return;
      }
      if (ev.target.id === 'hx-dock-toggle') {
        ST.dockOpen = !ST.dockOpen;
        syncDockState();
        return;
      }
      const delBm = ev.target.closest('[data-del-bm]');
      if (delBm) {
        ST.bookmarks.splice(Number(delBm.dataset.delBm), 1);
        drawRegions();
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
      if (ev.target.id === 'hx-lock-btn') {
        ST.unlocked = false;
        drawDangerBanner();
        root.querySelector('.hx-workbench')?.classList.remove('is-unlocked');
        setStatus('Locked — back in safe Read-Only mode.', 'ok');
        drawInspector();
        drawToolbarState();
        return;
      }
      const rev = ev.target.closest('[data-rev]');
      if (rev) {
        const off = Number(rev.dataset.rev);
        if (ST.edits.has(off)) {
          ST.edits.delete(off);
          drawGrid(true); drawInspector(); drawToolbarState();
        }
        return;
      }
      const btn = ev.target.closest('button');
      if (!btn) return;
      if (btn.id === 'hx-go-btn') {
        const raw = (root.querySelector('#hx-goto')?.value || '').trim();
        const off = raw.toLowerCase().startsWith('0x') ? parseInt(raw, 16) : parseInt(raw, 10);
        if (!isNaN(off)) await jumpTo(off);
      } else if (btn.id === 'hx-pin-btn') {
        const reg = regionAt(ST.cursor);
        const def = reg ? `${reg.name} @ ${hex8(ST.cursor)}` : `Offset ${hex8(ST.cursor)}`;
        const lbl = prompt('Bookmark label:', def);
        if (lbl !== null && lbl.trim()) {
          ST.bookmarks.unshift({offset: ST.cursor, label: lbl.trim()});
          ST.leftTab = 'bookmarks';
          drawRegions();
          setStatus(`Pinned ${hex8(ST.cursor)}`, 'ok');
        }
      } else if (btn.id === 'hx-find-btn') await doSearch();
      else if (btn.id === 'hx-prev-hit') await stepMatch(-1);
      else if (btn.id === 'hx-next-hit') await stepMatch(1);
      else if (btn.id === 'hx-pg-prev') {
        await loadSlice(Math.max(0, ST.pageOffset - ST.pageSize));
        if (grid) grid.scrollTop = 0;
        drawGrid(true); drawToolbarState();
      } else if (btn.id === 'hx-pg-next') {
        await loadSlice(Math.min(Math.max(0, ST.size - 16), ST.pageOffset + ST.pageSize));
        if (grid) grid.scrollTop = 0;
        drawGrid(true); drawToolbarState();
      } else if (btn.id === 'hx-undo') doUndo();
      else if (btn.id === 'hx-redo') doRedo();
      else if (btn.id === 'hx-discard') { ST.edits.clear(); ST.undoStack = []; ST.redoStack = []; drawGrid(true); drawInspector(); drawToolbarState(); setStatus('Discarded unsaved hex edits.', 'ok'); }
      else if (btn.id === 'hx-apply') await applyHexEdits(false);
    });

    root.addEventListener('keydown', async (ev) => {
      if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === 'f') {
        ev.preventDefault(); root.querySelector('#hx-q')?.focus(); return;
      }
      if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === 'g') {
        ev.preventDefault(); root.querySelector('#hx-goto')?.focus(); return;
      }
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
      if (ev.key === 'ArrowRight') { ev.preventDefault(); await jumpTo(ST.cursor + 1, ev.shiftKey); return; }
      if (ev.key === 'ArrowLeft') { ev.preventDefault(); await jumpTo(ST.cursor - 1, ev.shiftKey); return; }
      if (ev.key === 'ArrowDown') { ev.preventDefault(); await jumpTo(ST.cursor + 16, ev.shiftKey); return; }
      if (ev.key === 'ArrowUp') { ev.preventDefault(); await jumpTo(ST.cursor - 16, ev.shiftKey); return; }
      if (ev.key === 'PageDown') { ev.preventDefault(); await jumpTo(ST.cursor + 256, ev.shiftKey); return; }
      if (ev.key === 'PageUp') { ev.preventDefault(); await jumpTo(ST.cursor - 256, ev.shiftKey); return; }

      if (ST.focusPane === 'hex' && /^[0-9a-fA-F]$/.test(ev.key)) {
        ev.preventDefault();
        if (!ST.unlocked) { setStatus('Read-only mode: click Unlock Raw Editing to modify bytes.', 'warn'); return; }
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
          if (!ST.unlocked) { setStatus('Read-only mode: click Unlock Raw Editing to modify bytes.', 'warn'); return; }
          writeByte(ST.cursor, code);
          if (ST.cursor + 1 < ST.size) await jumpTo(ST.cursor + 1);
        }
      }
    });
  }

  function renderHtml(slotFile) {
    return `
      <div class="hx-shell" data-hx-slot="${esc(slotFile)}">
        <div id="hx-danger-wrap"></div>

        <div class="hx-toolbar">
          <div class="hx-tb-left">
            <select id="hx-file" class="hx-sel hx-file-sel" title="Select file inside save"></select>
            <div class="hx-seg-input">
              <input id="hx-goto" class="hx-inp" placeholder="0x0000" title="Jump to offset (Ctrl+G)">
              <button type="button" class="hx-tbtn" id="hx-go-btn">Go</button>
            </div>
            <div class="hx-seg-input hx-search-box">
              <select id="hx-mode" class="hx-sel-inline" title="Search mode">
                <option value="hex"${ST.searchMode === 'hex' ? ' selected' : ''}>HEX</option>
                <option value="text"${ST.searchMode === 'text' ? ' selected' : ''}>TXT</option>
              </select>
              <input id="hx-q" class="hx-inp" placeholder="4A 53 ?? 56 (Ctrl+F)" value="${esc(ST.searchQuery)}">
              <button type="button" class="hx-tbtn" id="hx-find-btn">Find</button>
              <button type="button" class="hx-tbtn hx-icon-btn" id="hx-prev-hit" title="Previous match">↑</button>
              <button type="button" class="hx-tbtn hx-icon-btn" id="hx-next-hit" title="Next match">↓</button>
              <span class="hx-match-pill" id="hx-match-info"></span>
            </div>
          </div>

          <div class="hx-tb-right">
            <button type="button" class="hx-tbtn" id="hx-pin-btn" title="Pin current offset to Bookmarks">★ Pin</button>
            <div class="hx-btn-cluster">
              <button type="button" class="hx-tbtn" id="hx-undo" title="Undo (Ctrl+Z)" disabled>Undo</button>
              <button type="button" class="hx-tbtn" id="hx-redo" title="Redo (Ctrl+Y)" disabled>Redo</button>
            </div>
            <button type="button" class="hx-tbtn" id="hx-discard" disabled>Discard</button>
            <a class="hx-tbtn" id="hx-export" href="#" download>Export</a>
            <button type="button" class="hx-apply-btn" id="hx-apply" disabled>Apply Hex</button>
          </div>
        </div>

        <div class="hx-workbench${ST.unlocked ? ' is-unlocked' : ''}">
          <aside class="hx-pane hx-left" id="hx-regions"></aside>

          <div class="hx-pane hx-center">
            <div class="hx-grid-head">
              <span class="hx-off">OFFSET</span>
              <span class="hx-hex-hdr"><span>00 01 02 03 04 05 06 07</span><i class="hx-mid-div"></i><span>08 09 0A 0B 0C 0D 0E 0F</span></span>
              <span class="hx-ascii-hdr">ASCII</span>
            </div>
            <div class="hx-grid" id="hx-grid" tabindex="0"></div>
            <div class="hx-center-foot">
              <div class="hx-foot-nav">
                <button type="button" class="hx-fbtn" id="hx-pg-prev">← Prev</button>
                <span class="hx-muted" id="hx-page-info">—</span>
                <button type="button" class="hx-fbtn" id="hx-pg-next">Next →</button>
                <select id="hx-pgsize" class="hx-sel hx-sel-mini" title="Bytes per loaded window">
                  <option value="16384"${ST.pageSize === 16384 ? ' selected' : ''}>16 KB</option>
                  <option value="32768"${ST.pageSize === 32768 ? ' selected' : ''}>32 KB</option>
                  <option value="65536"${ST.pageSize === 65536 ? ' selected' : ''}>64 KB</option>
                </select>
              </div>
              <span class="hx-sel-info" id="hx-sel-info">—</span>
              <span class="hx-status" id="hx-status">Ready</span>
            </div>
          </div>

          <aside class="hx-pane hx-right" id="hx-inspector"></aside>
        </div>

        <div class="hx-dock" id="hx-dock">
          <div class="hx-dock-bar">
            <div class="hx-dock-tabs">
              <button type="button" class="hx-dtab is-on" data-dtab="entropy">Entropy &amp; Byte Map</button>
              <button type="button" class="hx-dtab" data-dtab="patterns">Structure Table (JSAV)</button>
            </div>
            <div class="hx-dock-right">
              <span class="hx-muted" id="hx-entropy-meta">—</span>
              <button type="button" class="hx-fbtn" id="hx-dock-toggle">▾ Hide</button>
            </div>
          </div>
          <div class="hx-dock-body">
            <div id="hx-dock-entropy" class="hx-ent-wrap">
              <div id="hx-byte-classes"></div>
              <canvas id="hx-entropy-cvs" class="hx-entropy-cvs" title="Hover to inspect entropy, click anywhere to jump"></canvas>
            </div>
            <div id="hx-dock-patterns" class="hx-pt-scroll" hidden>
              <table class="hx-pt-table">
                <thead><tr><th>Name</th><th>Start</th><th>End</th><th>Size</th><th>Type</th><th>ID / Hash</th></tr></thead>
                <tbody id="hx-pattern-body"></tbody>
              </table>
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
