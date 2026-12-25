/* Vice Custom - Copyright (C) 2026 NexusRisen - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
 * Multi-backend PS5 Save Crypto & Transfer-Key Failback UI (Sign in & Save Backend).
 * Supports:
 *   1. Vice Custom Server (powered by Vice Custom workers, with live status)
 *   2. User's own GarlicSaves account (Free OAuth device sign-in OR $5/mo Priority Donor API key gsp_...)
 *   3. Velocity Save Crypto (api.vty.dev, no sign-in required)
 */
(() => {
  'use strict';

  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));

  const S = {
    dirty: false,
    saving: false,
    draft: null,
    msg: {text: '', err: false},
    tests: {garlic: null, velocity: null},
    testing: {garlic: false, velocity: false},
  };

  function syncFromState(be) {
    if (!be) return;
    if (!S.dirty || !S.draft) {
      const rawPrim = be.primary || (be.vicecustom?.enabled ? 'vicecustom' : 'garlic');
      const prim = ['vicecustom', 'garlic', 'velocity'].includes(rawPrim)
        ? rawPrim
        : (be.vicecustom?.enabled ? 'vicecustom' : 'garlic');
      S.draft = {
        primary: prim,
        vicecustom: {
          enabled: !!be.vicecustom?.enabled,
        },
        velocity: {
          enabled: be.velocity?.enabled !== false,
          url: be.velocity?.url || 'https://api.vty.dev',
        },
      };
    }
  }

  function testResultHtml(kind) {
    if (S.testing[kind]) return `<div class="vc-be-test-res is-wait">Testing connection…</div>`;
    const r = S.tests[kind];
    if (!r) return '';
    return `<div class="vc-be-test-res ${r.ok ? 'is-ok' : 'is-err'}" data-no-i18n>${esc(r.detail || (r.ok ? 'Reachable' : 'Unreachable'))}</div>`;
  }

  function chainHtml(be) {
    const chain = be?.chain || [];
    if (!chain.length) return '';
    const vc = be?.vicecustom || {};
    const vcOff = vc.workerOnline === false || vc.liveState === 'down' || vc.liveState === 'off';
    const vcBusy = !vcOff && vc.liveState === 'busy';
    return `<div class="vc-be-chain" aria-label="Active failover order">
      <div class="vc-be-chain-hdr">Active PS5 Failover Chain</div>
      <ol class="vc-be-chain-list">${chain.map((c, i) => {
        const isVc = c.id === 'vicecustom';
        const liveOff = isVc && vcOff;
        const liveBusy = isVc && vcBusy;
        const itemCls = liveOff ? 'is-off' : (c.ready ? 'is-ready' : 'is-off');
        const badgeCls = liveOff ? 'is-err' : liveBusy ? 'is-warn' : (c.ready ? 'is-ok' : 'is-warn');
        const badgeTxt = liveOff ? 'Worker Offline'
          : liveBusy ? 'Worker Busy'
          : c.ready ? (c.crypto && c.keys ? 'Full Crypto + Keys' : c.crypto ? 'Save Crypto Ready' : 'Keys Ready')
          : 'Needs Setup';
        return `
        <li class="vc-be-chain-item ${itemCls}">
          <span class="vc-be-step">${i + 1}</span>
          <div class="vc-be-chain-txt">
            <strong data-no-i18n>${esc(c.label)}</strong>
            <span class="vc-be-chain-meta">${c.role === 'primary' ? 'Primary' : 'Auto-Failback'} · ${esc(c.detail || '')}</span>
          </div>
          <span class="vc-be-badge ${badgeCls}">${badgeTxt}</span>
        </li>`;
      }).join('')}
      </ol>
    </div>`;
  }

  function renderTierSwitcher() { return ''; }
  function renderDonorKeyBox() { return ''; }

  function renderPanel(st, busy) {
    const be = st?.backends || {};
    syncFromState(be);
    const d = S.draft;
    const canVcPrim = !!d.vicecustom?.enabled;
    const canVelPrim = !!d.velocity.enabled;

    return `<section class="group vc-be-panel" aria-labelledby="vc-be-h">
      <div class="vc-be-head">
        <div>
          <h2 class="h3" id="vc-be-h">Save Backend &amp; Automatic Failback</h2>
          <p class="note">Choose your primary PS5 save backend. Vice Custom automatically fails over to the next available backend if your primary is busy or offline.</p>
        </div>
      </div>

      ${chainHtml(be)}

      <div class="vc-be-primary">
        <span class="vc-be-lbl">Primary PS5 backend:</span>
        <div class="vc-be-radios" role="radiogroup" aria-label="Primary PS5 backend">
          ${canVcPrim ? `<label class="vc-be-radio${d.primary === 'vicecustom' ? ' is-on' : ''}">
            <input type="radio" name="vc-be-primary" value="vicecustom" data-be-primary="vicecustom"${d.primary === 'vicecustom' ? ' checked' : ''}${busy ? ' disabled' : ''}>
            <span><strong>Vice Custom Server</strong><small>No sign-in needed · GarlicSaves auto-backup</small></span>
          </label>` : ''}
          <label class="vc-be-radio${d.primary === 'garlic' ? ' is-on' : ''}">
            <input type="radio" name="vc-be-primary" value="garlic" data-be-primary="garlic"${d.primary === 'garlic' ? ' checked' : ''}${busy ? ' disabled' : ''}>
            <span><strong>GarlicSaves Account</strong><small>Free or Priority automatically via sign-in</small></span>
          </label>
          <label class="vc-be-radio${d.primary === 'velocity' ? ' is-on' : ''}${!canVelPrim ? ' is-dis' : ''}">
            <input type="radio" name="vc-be-primary" value="velocity" data-be-primary="velocity"${d.primary === 'velocity' ? ' checked' : ''}${busy || !canVelPrim ? ' disabled' : ''}>
            <span><strong>Velocity (api.vty.dev)</strong><small>No sign-in needed · fast save crypto</small></span>
          </label>
        </div>
      </div>

      <div class="vc-be-cards">
        <div class="vc-be-card">
          <div class="vc-be-card-top">
            <div>
              <h3>Velocity Save Crypto (<code>api.vty.dev</code>)</h3>
              <p class="note">Built-in PS5 save decrypt &amp; encrypt service with no account or sign-in required. Enabled by default as automatic failback whenever GarlicSaves’ free queue is closed or busy — or pick it as Primary above.</p>
            </div>
            <label class="toggle small">
              <input type="checkbox" role="switch" data-be-field="velocity.enabled"${d.velocity.enabled ? ' checked' : ''}${busy ? ' disabled' : ''}>
              <span class="track" aria-hidden="true"></span> Enable
            </label>
          </div>
          <div class="vc-be-fields">
            <label class="vc-be-field vc-be-field--wide">
              <span>Velocity API URL (default: <code>https://api.vty.dev</code>)</span>
              <input type="url" class="vc-be-input" data-be-field="velocity.url" placeholder="https://api.vty.dev" value="${esc(d.velocity.url)}" autocomplete="off" spellcheck="false"${busy ? ' disabled' : ''}>
            </label>
          </div>
          <div class="vc-be-card-foot">
            <button type="button" class="btn small quiet" data-act="be-test" data-kind="velocity"${S.testing.velocity ? ' disabled' : ''}>${S.testing.velocity ? 'Testing…' : 'Test Velocity'}</button>
            <span class="vc-be-sub">Handles PS5 save decrypt/encrypt automatically; pairing transfer keys use Vice Custom Server or GarlicSaves.</span>
          </div>
          ${testResultHtml('velocity')}
        </div>
      </div>

      <div class="vc-be-actions">
        <button type="button" class="btn primary" data-act="be-save"${busy || S.saving ? ' disabled' : ''}>${S.saving ? 'Saving…' : 'Save Backend &amp; Failback Settings'}</button>
        ${S.dirty ? `<button type="button" class="btn quiet" data-act="be-reset"${busy || S.saving ? ' disabled' : ''}>Reset unsaved edits</button>` : ''}
        ${S.msg.text ? `<span class="vc-be-msg ${S.msg.err ? 'is-err' : 'is-ok'}">${esc(S.msg.text)}</span>` : ''}
      </div>
    </section>`;
  }

  function onInput(el) {
    const f = el.getAttribute('data-be-field');
    if (f && S.draft) {
      const [grp, key] = f.split('.');
      if (S.draft[grp]) {
        S.draft[grp][key] = el.type === 'checkbox' ? !!el.checked : el.value;
        if (S.draft.primary === 'velocity' && !S.draft.velocity.enabled) S.draft.primary = 'garlic';
        const syncRadio = (kind, ok) => {
          const r = document.querySelector(`[data-be-primary="${kind}"]`);
          if (!r) return;
          r.disabled = !ok;
          r.checked = S.draft.primary === kind;
          r.closest('.vc-be-radio')?.classList.toggle('is-dis', !ok);
          r.closest('.vc-be-radio')?.classList.toggle('is-on', S.draft.primary === kind);
        };
        syncRadio('garlic', true);
        syncRadio('velocity', !!S.draft.velocity.enabled);
        S.dirty = true;
        S.msg = {text: '', err: false};
        return true;
      }
    }
    return false;
  }

  function onChange(el, redraw) {
    if (el.hasAttribute('data-be-primary') && S.draft) {
      S.draft.primary = el.value;
      S.dirty = true;
      S.msg = {text: '', err: false};
      redraw();
      return true;
    }
    const f = el.getAttribute('data-be-field');
    if (f && el.type === 'checkbox' && S.draft) {
      onInput(el);
      redraw();
      return true;
    }
    return false;
  }

  async function onAction(act, btn, {api, onState, redraw}) {
    if (act === 'be-reset') {
      S.dirty = false; S.draft = null; S.msg = {text: '', err: false}; redraw();
      return true;
    }
    if (act === 'be-save') {
      if (!S.draft) return true;
      S.saving = true; S.msg = {text: '', err: false}; redraw();
      try {
        const payload = {
          primary: S.draft.primary,
          velocity: {
            enabled: !!S.draft.velocity.enabled,
            url: String(S.draft.velocity.url || 'https://api.vty.dev').trim(),
          },
          local: {enabled: false, host: '', keyPort: 9022, jobPort: 9023},
          secondary: {enabled: false, label: 'Secondary Backup', url: '', apiKey: ''},
        };
        const st = await api('/api/backend/settings', payload);
        S.dirty = false; S.draft = null;
        S.msg = {text: 'Backend & failback settings saved and active immediately.', err: false};
        onState(st);
      } catch (e) {
        S.msg = {text: e?.detail || e?.message || 'Could not save backend settings.', err: true};
      } finally {
        S.saving = false; redraw();
      }
      return true;
    }
    if (act === 'be-test') {
      const kind = btn.dataset.kind;
      if (!['garlic', 'velocity'].includes(kind)) return true;
      S.testing[kind] = true; S.tests[kind] = null; redraw();
      try {
        const payload = {kind};
        if (kind === 'velocity' && S.draft) {
          payload.url = String(S.draft.velocity.url || 'https://api.vty.dev').trim();
        }
        S.tests[kind] = await api('/api/backend/test', payload);
      } catch (e) {
        S.tests[kind] = {ok: false, detail: e?.detail || e?.message || 'Connection test failed.'};
      } finally {
        S.testing[kind] = false; redraw();
      }
      return true;
    }
    return false;
  }

  window.VCBackends = {
    state: S,
    renderTierSwitcher,
    renderDonorKeyBox,
    renderPanel,
    onInput,
    onChange,
    onAction,
  };
})();
