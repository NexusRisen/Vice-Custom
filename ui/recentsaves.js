// Vice Custom - Recent Saves & Dated Downloads UI (GNU GPL v3; see LICENSE).
// Lets players save dated copies anytime while editing (to resume later or reuse),
// and browse/reopen/download every save sent to PS5 or Xbox or saved from the editor.
(function (window, document) {
  'use strict';

  let bridge = null;
  let dlg = null;
  let dlgFrom = null;
  let filter = 'all';
  let data = {entries: [], downloadsDir: ''};
  let loading = false;
  let busyId = null;

  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));

  function fmtDate(ts, iso) {
    const d = ts ? new Date(Number(ts) * 1000) : new Date(iso || NaN);
    if (isNaN(d)) return '';
    try {
      return new Intl.DateTimeFormat(document.documentElement.lang || undefined, {
        dateStyle: 'medium',
        timeStyle: 'short',
      }).format(d);
    } catch {
      return d.toISOString().slice(0, 16).replace('T', ' ');
    }
  }

  function fmtSize(n) {
    const k = Number(n || 0);
    if (!k) return '';
    if (k >= 1048576) return (k / 1048576).toFixed(2) + ' MB';
    return Math.max(1, Math.round(k / 1024)) + ' KB';
  }

  function badgeClass(action) {
    if (action === 'original_backup') return 'is-copy';
    if (action === 'sent_ps5') return 'is-ps5';
    if (action === 'sent_xbox') return 'is-xbox';
    if (action === 'saved_copy') return 'is-copy';
    return 'is-wip';
  }

  function updatePill(count) {
    const pill = document.getElementById('recent-pill');
    if (!pill) return;
    const n = Number(count || 0);
    const badge = pill.querySelector('.vc-recent-cnt');
    if (badge) {
      badge.textContent = n > 0 ? String(n) : '';
      badge.hidden = n <= 0;
    }
    pill.title = n > 0
      ? `Recent Saves (${n} saved or sent copies). Click to reopen, download, or open folder.`
      : 'Recent Saves & Downloads. Saved copies and PS5/Xbox sent backups appear here.';
  }

  function filteredEntries() {
    const list = data.entries || [];
    if (filter === 'all') return list;
    if (filter === 'saved') return list.filter(e => e.action === 'saved_copy' || e.action === 'saved_edit');
    if (filter === 'backups') return list.filter(e => e.action === 'original_backup');
    return list.filter(e => e.action === filter);
  }

  function dialogBody() {
    const all = data.entries || [];
    const list = filteredEntries();
    const counts = {
      all: all.length,
      backups: all.filter(e => e.action === 'original_backup').length,
      saved: all.filter(e => e.action === 'saved_copy' || e.action === 'saved_edit').length,
      sent_ps5: all.filter(e => e.action === 'sent_ps5').length,
      sent_xbox: all.filter(e => e.action === 'sent_xbox').length,
    };
    const tab = (k, label) => `<button type="button" class="vc-rs-tab${filter === k ? ' is-on' : ''}" data-vc-rs-filter="${k}" aria-pressed="${filter === k}">${esc(label)} <span class="n">${counts[k]}</span></button>`;

    const rows = loading
      ? '<p class="loading" role="status">Loading your recent saves…</p>'
      : !list.length
      ? `<div class="vc-rs-empty"><p><strong>No saved copies here yet.</strong></p><p class="note">Click <strong>Save file</strong> while editing a save, or send an edited save to your PS5 or Xbox, and a dated copy will automatically appear here and in your Downloads folder so you can reopen and keep editing anytime.</p></div>`
      : `<ul class="vc-rs-list">${list.map(e => {
          const ch = Array.isArray(e.changes) ? e.changes : [];
          const chHtml = ch.length
            ? `<div class="vc-rs-changes">${ch.slice(0, 3).map(c => `<span>${esc(c)}</span>`).join('')}${ch.length > 3 ? `<span>+${ch.length - 3} more</span>` : ''}</div>`
            : '';
          const busy = busyId === e.id;
          const mission = (e.mission && e.mission.toLowerCase() !== String(e.innerName || '').toLowerCase() && e.mission.toLowerCase() !== String(e.slotLabel || '').toLowerCase()) ? e.mission : '';
          return `<li class="vc-rs-card">
            <div class="vc-rs-top">
              <div class="vc-rs-meta">
                <span class="vc-rs-badge ${badgeClass(e.action)}">${esc(e.action === 'original_backup' && e.platformLabel ? `${e.platformLabel} · Pre-edit backup` : (e.actionLabel || 'Saved copy'))}</span>
                <span class="vc-rs-slot">${esc(e.slotLabel || e.innerName)}</span>
                <span class="vc-rs-file">${esc(e.innerName)}</span>
                ${e.size ? `<span class="vc-rs-size">${esc(fmtSize(e.size))}</span>` : ''}
              </div>
              <time class="vc-rs-date" datetime="${esc(e.createdAt || '')}">${esc(fmtDate(e.timestamp, e.createdAt))}</time>
            </div>
            ${mission ? `<div class="vc-rs-mission">${esc(mission)}</div>` : ''}
            ${chHtml}
            ${e.downloadsPath ? `<div class="vc-rs-path"><span>Saved in Downloads:</span> <code class="vc-priv-id">${esc(e.downloadsPath)}</code></div>` : ''}
            <div class="vc-rs-acts">
              <button type="button" class="btn small primary" data-vc-rs-reopen="${esc(e.id)}" ${busy ? 'disabled' : ''}>${busy ? 'Opening…' : (e.action === 'original_backup' ? 'Restore / Edit' : 'Edit again')}</button>
              <button type="button" class="btn small" data-vc-rs-cloud="${esc(e.id)}" ${busy ? 'disabled' : ''} title="Back up this save to your Vice Custom Cloud vault">☁️ Send to Cloud</button>
              <a class="btn small" href="/api/recent-saves/download?${new URLSearchParams({id: e.id})}" download="${esc(e.innerName)}">Download file</a>
              <button type="button" class="btn small quiet" data-vc-rs-folder="${esc(e.id)}">Open folder</button>
              <button type="button" class="btn small quiet vc-rs-del" data-vc-rs-delete="${esc(e.id)}" title="Delete from Recent Saves">Delete</button>
            </div>
          </li>`;
        }).join('')}</ul>`;

    return `<div class="dialog-box vc-recent-box" data-no-i18n>
      <div class="vc-rs-head">
        <div>
          <h2 id="vc-recent-title" tabindex="-1" data-first>Recent Saves &amp; Downloads</h2>
          <p class="detail" id="vc-recent-lead">Automatic pre-edit backups from PS5/Xbox plus every save you edit or send. Reopen any copy without creating duplicates.</p>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <button type="button" class="btn small" data-vc-rs-cloud-open>☁️ Vice Custom Cloud</button>
          <button type="button" class="btn small" data-vc-rs-folder="">Open Downloads folder</button>
        </div>
      </div>
      ${data.downloadsDir ? `<p class="vc-rs-dir">Downloads archive: <code class="vc-priv-id">${esc(data.downloadsDir)}</code></p>` : ''}
      <div class="vc-rs-tabs" role="group" aria-label="Filter recent saves">
        ${tab('all', 'All')}
        ${tab('backups', 'Pre-edit Backups')}
        ${tab('saved', 'Edited in App')}
        ${tab('sent_ps5', 'Sent to PS5')}
        ${tab('sent_xbox', 'Sent to Xbox')}
      </div>
      <div class="vc-rs-scroll">${rows}</div>
      <div class="dialog-actions">
        <button type="button" class="btn small quiet" data-vc-rs-refresh>Refresh</button>
        <button type="button" class="btn primary" data-vc-rs-close>Close</button>
      </div>
    </div>`;
  }

  function renderDialog() {
    if (!dlg) return;
    dlg.innerHTML = dialogBody();
  }

  async function refresh() {
    if (!bridge?.api) return;
    loading = true;
    renderDialog();
    try {
      const res = await bridge.api('/api/recent-saves');
      if (res && typeof res === 'object') {
        data = {entries: res.entries || [], downloadsDir: res.downloadsDir || ''};
        updatePill(data.entries.length);
      }
    } catch (e) {
      bridge?.toast?.('Could not read Recent Saves.', 'bad');
    } finally {
      loading = false;
      renderDialog();
    }
  }

  function openDialog(fromEl) {
    if (dlg) { refresh(); return; }
    dlgFrom = fromEl || (document.activeElement !== document.body ? document.activeElement : null);
    const d = dlg = document.createElement('dialog');
    d.className = 'dialog vc-recent-dlg';
    d.id = 'vc-recent-dialog';
    d.setAttribute('aria-labelledby', 'vc-recent-title');
    d.setAttribute('aria-describedby', 'vc-recent-lead');
    d.innerHTML = dialogBody();
    d.addEventListener('close', () => {
      const back = dlgFrom;
      dlgFrom = null;
      dlg = null;
      busyId = null;
      d.remove();
      if (back?.isConnected) back.focus({preventScroll: true});
    });
    d.addEventListener('click', async e => {
      if (e.target === d || e.target.closest?.('[data-vc-rs-close]')) { d.close(); return; }
      const f = e.target.closest?.('[data-vc-rs-filter]');
      if (f) { filter = f.dataset.vcRsFilter || 'all'; renderDialog(); return; }
      if (e.target.closest?.('[data-vc-rs-refresh]')) { refresh(); return; }
      if (e.target.closest?.('[data-vc-rs-cloud-open]')) {
        d.close();
        window.VCCloud?.open();
        return;
      }
      const cld = e.target.closest?.('[data-vc-rs-cloud]');
      if (cld) {
        const id = cld.dataset.vcRsCloud;
        const origTxt = cld.textContent;
        cld.disabled = true;
        cld.textContent = 'Uploading…';
        try {
          const r = await bridge.api('/api/cloud/upload', {recent_id: id});
          cld.textContent = '☁️ Backed up!';
          bridge?.toast?.(`Sent "${r?.backup?.label || 'save'}" to Vice Custom Cloud!`, 'ok');
          setTimeout(() => { if (cld.isConnected) { cld.textContent = origTxt; cld.disabled = false; } }, 2200);
        } catch (err) {
          cld.textContent = origTxt;
          cld.disabled = false;
          bridge?.toast?.(err?.message || err?.detail || 'Could not upload to Vice Custom Cloud.', 'bad');
        }
        return;
      }
      const fld = e.target.closest?.('[data-vc-rs-folder]');
      if (fld) {
        try {
          await bridge.api('/api/recent-saves/open-folder', fld.dataset.vcRsFolder ? {id: fld.dataset.vcRsFolder} : {});
        } catch (err) {
          bridge?.toast?.(err?.detail || 'Could not open folder on this computer.', 'bad');
        }
        return;
      }
      const del = e.target.closest?.('[data-vc-rs-delete]');
      if (del) {
        if (!window.confirm('Remove this entry from Recent Saves? (Copies in your Downloads folder are kept.)')) return;
        try {
          const r = await bridge.api('/api/recent-saves/delete', {id: del.dataset.vcRsDelete});
          updatePill(r?.count ?? Math.max(0, (data.entries || []).length - 1));
          await refresh();
          bridge?.toast?.('Removed from Recent Saves.', 'ok');
        } catch {
          bridge?.toast?.('Could not remove entry.', 'bad');
        }
        return;
      }
      const reo = e.target.closest?.('[data-vc-rs-reopen]');
      if (reo) {
        const id = reo.dataset.vcRsReopen;
        if (bridge?.hasUnsaved?.() && !window.confirm('Open this saved copy? Unsaved changes in the current editor will be replaced.')) return;
        busyId = id;
        renderDialog();
        try {
          const st = await bridge.api('/api/recent-saves/reopen', {id});
          d.close();
          bridge?.onReopened?.(st);
          bridge?.toast?.('Saved copy loaded in the editor. Keep editing anytime!', 'ok');
        } catch (err) {
          busyId = null;
          renderDialog();
          bridge?.toast?.(err?.detail || 'Could not reopen that saved copy.', 'bad');
        }
      }
    });
    document.body.append(d);
    d.showModal();
    refresh();
  }

  function triggerDownload(url, filename) {
    const a = document.createElement('a');
    a.href = url;
    if (filename) a.download = filename;
    document.body.append(a);
    a.click();
    a.remove();
  }

  async function saveCopyNow(slotFile, alsoDownload) {
    if (!bridge?.api) return;
    try {
      const res = await bridge.api('/api/recent-saves/save', slotFile ? {slot: slotFile} : {});
      if (res?.count != null) updatePill(res.count);
      const ent = res?.entry;
      if (alsoDownload && ent?.id) {
        triggerDownload('/api/recent-saves/download?' + new URLSearchParams({id: ent.id}), ent.innerName);
      }
      const msg = alsoDownload
        ? `Saved dated copy (${ent?.innerName || 'save'}) to Recent Saves, Downloads, and started file download.`
        : `Saved dated copy (${ent?.innerName || 'save'}) to Recent Saves and Downloads/Vice Custom Saves.`;
      bridge?.toast?.(msg, 'ok');
      return ent;
    } catch (err) {
      bridge?.toast?.(err?.detail || 'Could not save copy right now.', 'bad');
      return null;
    }
  }

  function downloadCurrentFile(slotFile, selectionId, innerName) {
    const qs = new URLSearchParams();
    if (slotFile) qs.set('slot', slotFile);
    if (selectionId) qs.set('selectionId', selectionId);
    triggerDownload('/api/slot-file?' + qs.toString(), innerName || 'SARC0000');
  }

  function bind(b) {
    bridge = b;
  }

  window.VCRecentSaves = Object.freeze({
    bind,
    openDialog,
    refresh,
    updatePill,
    saveCopyNow,
    downloadCurrentFile,
  });
})(window, document);
