/* Vice Custom - Copyright (C) 2026 NexusRisen - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
 * Multi-backend PS5 Save Crypto & Transfer-Key Failback UI (Sign in & Save Backend).
 * Supports:
 *   1. User's own GarlicSaves account (Free OAuth device sign-in OR $5/mo Priority Donor API key gsp_...)
 *   2. Local Exploited PS5 Worker (garlic-local-worker.elf on LAN, TCP ports 9022 keys / 9023 jobs)
 *   3. Secondary Backup Resigning Provider (any GarlicSaves-compatible HTTPS or LAN HTTP server URL + optional API key)
 */
(() => {
  'use strict';

  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));

  const S = {
    dirty: false,
    saving: false,
    keySaving: false,
    modeSwitching: false,
    garlicKeyDraft: '',
    secKeyDraft: '',
    clearSecKey: false,
    draft: null,
    msg: {text: '', err: false},
    keyMsg: {text: '', err: false},
    tests: {garlic: null, velocity: null, local: null, secondary: null},
    testing: {garlic: false, velocity: false, local: false, secondary: false},
  };

  function syncFromState(be) {
    if (!be) return;
    if (!S.dirty || !S.draft) {
      S.draft = {
        primary: be.primary || (be.vicecustom?.enabled ? 'vicecustom' : 'garlic'),
        vicecustom: {
          enabled: !!be.vicecustom?.enabled,
        },
        velocity: {
          enabled: be.velocity?.enabled !== false,
          url: be.velocity?.url || 'https://api.vty.dev',
        },
        local: {
          enabled: !!be.local?.enabled,
          host: be.local?.host || '',
          keyPort: be.local?.keyPort || 9022,
          jobPort: be.local?.jobPort || 9023,
        },
        secondary: {
          enabled: !!be.secondary?.enabled,
          label: be.secondary?.label || 'Secondary Backup',
          url: be.secondary?.url || '',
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
    return `<div class="vc-be-chain" aria-label="Active failover order">
      <div class="vc-be-chain-hdr">Active PS5 Failover Chain</div>
      <ol class="vc-be-chain-list">${chain.map((c, i) => `
        <li class="vc-be-chain-item ${c.ready ? 'is-ready' : 'is-off'}">
          <span class="vc-be-step">${i + 1}</span>
          <div class="vc-be-chain-txt">
            <strong data-no-i18n>${esc(c.label)}</strong>
            <span class="vc-be-chain-meta">${c.role === 'primary' ? 'Primary' : 'Auto-Failback'} · ${esc(c.detail || '')}</span>
          </div>
          <span class="vc-be-badge ${c.ready ? 'is-ok' : 'is-warn'}">${c.ready ? (c.crypto && c.keys ? 'Full Crypto + Keys' : c.crypto ? 'Save Crypto Ready' : 'Keys Ready') : 'Needs Setup'}</span>
        </li>`).join('')}
      </ol>
    </div>`;
  }

  function renderTierSwitcher(g, busy) {
    if (!g || g.devKey) return '';
    const isPriority = g.signedIn && g.authKind === 'apikey';
    const isFree = g.signedIn && g.authKind !== 'apikey';
    const hasFree = !!g.hasFree || isFree;
    const hasPriority = !!g.hasPriority || isPriority;
    const dis = busy || S.keySaving || S.modeSwitching;
    const freeLabel = g.freeUsername || (isFree ? g.username : '') || 'Free OAuth account';
    const prioHint = g.priorityKeyHint || (isPriority ? g.keyHint : '') || 'saved';
    return `<div class="vc-be-tiers" aria-label="GarlicSaves account mode">
      <div class="vc-be-tier${isFree ? ' is-active' : ''}">
        <div class="vc-be-tier-top">
          <strong>GarlicSaves Free <span class="vc-be-tier-tag">Default</span></strong>
          ${isFree ? '<span class="vc-be-badge is-ok">Active</span>' : hasFree ? '<span class="vc-be-badge is-saved">Saved</span>' : ''}
        </div>
        <p class="vc-be-sub">${hasFree
          ? `Signed in as <strong class="vc-priv-id" data-no-i18n>${esc(freeLabel)}</strong>. Uses GarlicSaves’ free queue automatically whenever it is open.`
          : 'Sign in with your free GarlicSaves account (default). Works automatically whenever GarlicSaves’ free queue is open.'}</p>
        <div class="vc-be-tier-act">
          ${isFree ? '<span class="vc-be-tier-now">Currently selected</span>'
            : hasFree ? `<button type="button" class="btn small primary" data-act="be-garlic-mode" data-mode="oauth"${dis ? ' disabled' : ''}>${S.modeSwitching ? 'Switching…' : 'Use Free Account'}</button>`
            : `<button type="button" class="btn small primary" data-act="signin"${dis ? ' disabled' : ''}>Sign in with Free Account</button>`}
        </div>
      </div>
      <div class="vc-be-tier${isPriority ? ' is-active' : ''}">
        <div class="vc-be-tier-top">
          <strong>GarlicSaves Priority <span class="vc-be-tier-tag is-opt">Optional · $5/mo</span></strong>
          ${isPriority ? '<span class="vc-be-badge is-ok">Active</span>' : hasPriority ? '<span class="vc-be-badge is-saved">Saved</span>' : ''}
        </div>
        <p class="vc-be-sub">${hasPriority
          ? `Priority Donor API key <code data-no-i18n>${esc(prioHint)}</code> saved. Bypasses the free queue when selected (your free sign-in stays saved).`
          : 'Optional — only if you want to skip the free queue or use GarlicSaves while the free queue is closed.'}</p>
        <div class="vc-be-tier-act">
          ${isPriority
            ? `<span class="vc-be-tier-now">Currently selected</span><button type="button" class="btn small quiet" data-act="be-remove-garlic-key"${dis ? ' disabled' : ''}>Remove Priority Key</button>`
            : hasPriority
            ? `<button type="button" class="btn small" data-act="be-garlic-mode" data-mode="apikey"${dis ? ' disabled' : ''}>${S.modeSwitching ? 'Switching…' : 'Use Priority Key'}</button><button type="button" class="btn small quiet" data-act="be-remove-garlic-key"${dis ? ' disabled' : ''}>Remove</button>`
            : '<span class="vc-be-tier-hint">Paste a <code>gsp_…</code> key below if you have one</span>'}
        </div>
      </div>
    </div>`;
  }

  function renderDonorKeyBox(g, busy) {
    const isApiKey = g?.signedIn && g?.authKind === 'apikey';
    const hasPriority = !!g?.hasPriority || isApiKey;
    const prioHint = g?.priorityKeyHint || (isApiKey ? g?.keyHint : '') || 'saved';
    return `<div class="vc-be-keybox">
      <div class="vc-be-keybox-h">
        <strong>Optional: GarlicSaves Priority Donor API key (<code>gsp_…</code>)</strong>
        <span class="vc-be-sub">Completely optional ($5/mo at garlicsaves.com). Saving a Priority key keeps your Free account saved too so you can switch back to Free in 1 click anytime.</span>
      </div>
      ${hasPriority ? `<p class="vc-be-saved-note">Saved Priority Donor API key: <code data-no-i18n>${esc(prioHint)}</code>${isApiKey ? ' (active)' : ' (inactive — Free account is active)'}. Paste a new key below to replace it, or remove it above.</p>` : ''}
      <div class="vc-be-key-row">
        <input type="password" class="vc-be-input" data-be-garlic-key placeholder="gsp_… (optional, from garlicsaves.com → Priority queue)" value="${esc(S.garlicKeyDraft)}" autocomplete="off" spellcheck="false"${busy || S.keySaving ? ' disabled' : ''}>
        <button type="button" class="btn small primary" data-act="be-save-garlic-key"${busy || S.keySaving ? ' disabled' : ''}>${S.keySaving ? 'Saving…' : hasPriority ? 'Update Priority Key' : 'Save Priority Key'}</button>
        <button type="button" class="btn small quiet" data-act="be-test" data-kind="garlic"${S.testing.garlic ? ' disabled' : ''}>${S.testing.garlic ? 'Testing…' : 'Test GarlicSaves'}</button>
      </div>
      ${S.keyMsg.text ? `<div class="vc-be-msg ${S.keyMsg.err ? 'is-err' : 'is-ok'}">${esc(S.keyMsg.text)}</div>` : ''}
      ${testResultHtml('garlic')}
      <p class="note">Stored privately on your computer only (<code>config.json</code>, mode 0600) and sent directly to <code>garlicsaves.com</code> as <code>X-Worker-Key</code>. Never shared with vicecustom.net.</p>
    </div>`;
  }

  function renderPanel(st, busy) {
    const be = st?.backends || {};
    syncFromState(be);
    const d = S.draft;
    const canVcPrim = !!d.vicecustom?.enabled;
    const canVelPrim = !!d.velocity.enabled;
    const canLocalPrim = !!(d.local.enabled && d.local.host.trim());
    const canSecPrim = !!(d.secondary.enabled && d.secondary.url.trim());
    const secHasKey = !!be.secondary?.hasKey && !S.clearSecKey;

    return `<section class="group vc-be-panel" aria-labelledby="vc-be-h">
      <div class="vc-be-head">
        <div>
          <h2 class="h3" id="vc-be-h">Secondary Failback &amp; Self-Hosted Backends</h2>
          <p class="note">Keep Vice Custom working even when GarlicSaves is overloaded or offline. Configure a local exploited PS5 worker on your LAN and/or a secondary GarlicSaves-compatible backup server; Vice Custom automatically fails over in order.</p>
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
            <span><strong>GarlicSaves Account</strong><small>Free by default · optional $5 Priority</small></span>
          </label>
          <label class="vc-be-radio${d.primary === 'velocity' ? ' is-on' : ''}${!canVelPrim ? ' is-dis' : ''}">
            <input type="radio" name="vc-be-primary" value="velocity" data-be-primary="velocity"${d.primary === 'velocity' ? ' checked' : ''}${busy || !canVelPrim ? ' disabled' : ''}>
            <span><strong>Velocity (api.vty.dev)</strong><small>No sign-in needed · fast save crypto</small></span>
          </label>
          <label class="vc-be-radio${d.primary === 'local' ? ' is-on' : ''}${!canLocalPrim ? ' is-dis' : ''}">
            <input type="radio" name="vc-be-primary" value="local" data-be-primary="local"${d.primary === 'local' ? ' checked' : ''}${busy || !canLocalPrim ? ' disabled' : ''}>
            <span><strong>Local Exploited PS5</strong><small>100% LAN via <code>garlic-local-worker.elf</code></small></span>
          </label>
          <label class="vc-be-radio${d.primary === 'secondary' ? ' is-on' : ''}${!canSecPrim ? ' is-dis' : ''}">
            <input type="radio" name="vc-be-primary" value="secondary" data-be-primary="secondary"${d.primary === 'secondary' ? ' checked' : ''}${busy || !canSecPrim ? ' disabled' : ''}>
            <span><strong>Secondary Provider</strong><small>Custom backup server first</small></span>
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
            <span class="vc-be-sub">Handles PS5 save decrypt/encrypt automatically; pairing transfer keys still use GarlicSaves or Local PS5.</span>
          </div>
          ${testResultHtml('velocity')}
        </div>

        <div class="vc-be-card">
          <div class="vc-be-card-top">
            <div>
              <h3>Local Exploited PS5 Worker</h3>
              <p class="note">Point directly to <code>garlic-local-worker.elf</code> on a jailbroken PS5 on your home network (TCP protocol <code>garlic-local-v1</code>). Zero cloud dependency.</p>
            </div>
            <label class="toggle small">
              <input type="checkbox" role="switch" data-be-field="local.enabled"${d.local.enabled ? ' checked' : ''}${busy ? ' disabled' : ''}>
              <span class="track" aria-hidden="true"></span> Enable
            </label>
          </div>
          <div class="vc-be-fields">
            <label class="vc-be-field vc-be-field--wide">
              <span>PS5 Worker IP / Hostname</span>
              <input type="text" class="vc-be-input" data-be-field="local.host" placeholder="e.g. 192.168.1.50" value="${esc(d.local.host)}" autocomplete="off" spellcheck="false"${busy ? ' disabled' : ''}>
            </label>
            <label class="vc-be-field">
              <span>Key Port</span>
              <input type="number" min="1" max="65535" class="vc-be-input" data-be-field="local.keyPort" value="${esc(d.local.keyPort)}"${busy ? ' disabled' : ''}>
            </label>
            <label class="vc-be-field">
              <span>Job Port</span>
              <input type="number" min="1" max="65535" class="vc-be-input" data-be-field="local.jobPort" value="${esc(d.local.jobPort)}"${busy ? ' disabled' : ''}>
            </label>
          </div>
          <div class="vc-be-card-foot">
            <button type="button" class="btn small quiet" data-act="be-test" data-kind="local"${S.testing.local ? ' disabled' : ''}>${S.testing.local ? 'Testing…' : 'Test Local PS5'}</button>
            <span class="vc-be-codec ${be.hasCodecKeys ? 'is-ok' : 'is-warn'}">${be.hasCodecKeys ? 'GTA VI codec keys loaded — full offline decrypt/encrypt ready' : 'Transfer keys ready · Import GTA VI keys (Xbox/PC panel) for full offline save decrypt/encrypt'}</span>
          </div>
          ${testResultHtml('local')}
        </div>

        <div class="vc-be-card">
          <div class="vc-be-card-top">
            <div>
              <h3>Secondary Backup Resigning Provider</h3>
              <p class="note">Optional second GarlicSaves-compatible server (HTTPS, or HTTP on LAN). Automatically steps in if GarlicSaves is down, overloaded, or rate-limited.</p>
            </div>
            <label class="toggle small">
              <input type="checkbox" role="switch" data-be-field="secondary.enabled"${d.secondary.enabled ? ' checked' : ''}${busy ? ' disabled' : ''}>
              <span class="track" aria-hidden="true"></span> Enable
            </label>
          </div>
          <div class="vc-be-fields">
            <label class="vc-be-field">
              <span>Display Label</span>
              <input type="text" class="vc-be-input" data-be-field="secondary.label" placeholder="Secondary Backup" value="${esc(d.secondary.label)}" autocomplete="off"${busy ? ' disabled' : ''}>
            </label>
            <label class="vc-be-field vc-be-field--wide">
              <span>Server URL</span>
              <input type="url" class="vc-be-input" data-be-field="secondary.url" placeholder="https://backup-provider.example.com" value="${esc(d.secondary.url)}" autocomplete="off" spellcheck="false"${busy ? ' disabled' : ''}>
            </label>
            <label class="vc-be-field vc-be-field--wide">
              <span>API / Worker Key (optional <code>X-Worker-Key</code>)</span>
              <input type="password" class="vc-be-input" data-be-sec-key placeholder="${secHasKey ? `Saved (${be.secondary.keyHint || 'hidden'}) — enter new key to replace` : 'Optional worker/API key'}" value="${esc(S.secKeyDraft)}" autocomplete="off" spellcheck="false"${busy ? ' disabled' : ''}>
            </label>
          </div>
          <div class="vc-be-card-foot">
            <button type="button" class="btn small quiet" data-act="be-test" data-kind="secondary"${S.testing.secondary ? ' disabled' : ''}>${S.testing.secondary ? 'Testing…' : 'Test Backup Server'}</button>
            ${secHasKey ? `<button type="button" class="btn small quiet" data-act="be-clear-sec-key"${busy ? ' disabled' : ''}>Clear saved key</button>` : ''}
            ${S.clearSecKey ? `<span class="vc-be-sub">Saved key will be cleared on Save.</span>` : ''}
          </div>
          ${testResultHtml('secondary')}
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
    if (el.hasAttribute('data-be-garlic-key')) {
      S.garlicKeyDraft = el.value;
      S.keyMsg = {text: '', err: false};
      return true;
    }
    if (el.hasAttribute('data-be-sec-key')) {
      S.secKeyDraft = el.value;
      if (el.value) S.clearSecKey = false;
      S.dirty = true;
      S.msg = {text: '', err: false};
      return true;
    }
    const f = el.getAttribute('data-be-field');
    if (f && S.draft) {
      const [grp, key] = f.split('.');
      if (S.draft[grp]) {
        S.draft[grp][key] = el.type === 'checkbox' ? !!el.checked : el.value;
        if (S.draft.primary === 'velocity' && !S.draft.velocity.enabled) S.draft.primary = 'garlic';
        if (S.draft.primary === 'local' && !(S.draft.local.enabled && String(S.draft.local.host || '').trim())) S.draft.primary = 'garlic';
        if (S.draft.primary === 'secondary' && !(S.draft.secondary.enabled && String(S.draft.secondary.url || '').trim())) S.draft.primary = 'garlic';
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
        syncRadio('local', !!(S.draft.local.enabled && String(S.draft.local.host || '').trim()));
        syncRadio('secondary', !!(S.draft.secondary.enabled && String(S.draft.secondary.url || '').trim()));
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
    if (act === 'be-garlic-mode') {
      const mode = btn.dataset.mode;
      if (!['oauth', 'apikey'].includes(mode)) return true;
      S.modeSwitching = true; S.keyMsg = {text: '', err: false}; redraw();
      try {
        const st = await api('/api/backend/garlic-mode', {mode});
        S.keyMsg = {text: mode === 'oauth' ? 'Switched to your Free GarlicSaves account.' : 'Switched to your optional GarlicSaves Priority Donor key.', err: false};
        onState(st);
      } catch (e) {
        S.keyMsg = {text: e?.detail || e?.message || 'Could not switch GarlicSaves mode.', err: true};
      } finally {
        S.modeSwitching = false; redraw();
      }
      return true;
    }
    if (act === 'be-remove-garlic-key') {
      S.keySaving = true; S.keyMsg = {text: '', err: false}; redraw();
      try {
        const st = await api('/api/backend/garlic-key', {key: ''});
        S.garlicKeyDraft = '';
        S.keyMsg = {text: st?.garlic?.signedIn ? 'Priority Donor key removed — switched back to your Free GarlicSaves account.' : 'Priority Donor key removed.', err: false};
        onState(st);
      } catch (e) {
        S.keyMsg = {text: e?.detail || e?.message || 'Could not remove Priority key.', err: true};
      } finally {
        S.keySaving = false; redraw();
      }
      return true;
    }
    if (act === 'be-save-garlic-key') {
      const k = S.garlicKeyDraft.trim();
      if (!k) { S.keyMsg = {text: 'Paste your GarlicSaves Priority API key (gsp_…) first.', err: true}; redraw(); return true; }
      S.keySaving = true; S.keyMsg = {text: '', err: false}; redraw();
      try {
        const st = await api('/api/backend/garlic-key', {key: k});
        S.garlicKeyDraft = '';
        S.keyMsg = {text: 'Optional Priority Donor API key saved and active (your Free account stays saved too).', err: false};
        onState(st);
      } catch (e) {
        S.keyMsg = {text: e?.detail || e?.message || 'Could not save API key.', err: true};
      } finally {
        S.keySaving = false; redraw();
      }
      return true;
    }
    if (act === 'be-clear-sec-key') {
      S.secKeyDraft = ''; S.clearSecKey = true; S.dirty = true; redraw();
      return true;
    }
    if (act === 'be-reset') {
      S.dirty = false; S.draft = null; S.secKeyDraft = ''; S.clearSecKey = false; S.msg = {text: '', err: false}; redraw();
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
          local: {
            enabled: !!S.draft.local.enabled,
            host: String(S.draft.local.host || '').trim(),
            keyPort: Number(S.draft.local.keyPort) || 9022,
            jobPort: Number(S.draft.local.jobPort) || 9023,
          },
          secondary: {
            enabled: !!S.draft.secondary.enabled,
            label: String(S.draft.secondary.label || 'Secondary Backup').trim(),
            url: String(S.draft.secondary.url || '').trim(),
          },
        };
        if (S.secKeyDraft.trim()) payload.secondary.apiKey = S.secKeyDraft.trim();
        else if (S.clearSecKey) payload.secondary.apiKey = '';
        const st = await api('/api/backend/settings', payload);
        S.dirty = false; S.draft = null; S.secKeyDraft = ''; S.clearSecKey = false;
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
      if (!['garlic', 'velocity', 'local', 'secondary'].includes(kind)) return true;
      S.testing[kind] = true; S.tests[kind] = null; redraw();
      try {
        const payload = {kind};
        if (kind === 'garlic' && S.garlicKeyDraft.trim()) {
          payload.apiKey = S.garlicKeyDraft.trim();
        } else if (kind === 'velocity' && S.draft) {
          payload.url = String(S.draft.velocity.url || 'https://api.vty.dev').trim();
        } else if (kind === 'local' && S.draft) {
          payload.host = String(S.draft.local.host || '').trim();
          payload.keyPort = Number(S.draft.local.keyPort) || 9022;
          payload.jobPort = Number(S.draft.local.jobPort) || 9023;
        } else if (kind === 'secondary' && S.draft) {
          payload.url = String(S.draft.secondary.url || '').trim();
          if (S.secKeyDraft.trim()) payload.apiKey = S.secKeyDraft.trim();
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
