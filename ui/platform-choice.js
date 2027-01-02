// Save Garage - platform choice for the experimental Xbox cloud transfer (pull request #120 by LotteWS). GNU GPL v3; see LICENSE.
// Shown only where the Xbox transfer can work (Windows: state.xboxCloud.supported), only on the Connect step, and only
// until a platform is chosen (kept in this browser). Everywhere else getPlatform() is 'playstation' and the PS5 flow
// is exactly as before.
(function (window, document) {
  'use strict';
  const KEY = 'save-garage-platform';
  const stored = () => { try { return window.localStorage.getItem(KEY); } catch { return null; } };
  let platform = ['xbox', 'playstation', 'jbps5', 'pc'].includes(stored()) ? stored() : null;
  let supported = false;
  let refresh = () => {};

  function platformChoiceHTML() {
    return `<div class="sgpm" data-sgpm-screen="platform">
      <section class="title-card st3-head"><span class="step-chips"><span class="chip"><span class="st3-here">You are here:</span> <span>Step 1</span></span></span><h1>Choose your platform</h1>
        <p>Vice Custom edits GTA VI story saves from a retail PS5, a jailbroken PS5 over direct LAN (<strong>Vice Custom JB</strong>), an Xbox Series console on Windows, or <strong>PC</strong> (<strong>VODKA</strong>, <strong>VIctory</strong>, <strong>Whiplash</strong> &amp; local saves).</p></section>
      <div class="sgpm-platforms sgpm-platforms--4" role="group" aria-label="Choose your platform">
        <button class="sgpm-choice" type="button" data-sgpm-choice="playstation">
          <svg class="icon" aria-hidden="true"><use href="#i-console"/></svg>
          <span class="sgpm-name">PS5</span>
          <span class="sgpm-note">Pair with your PS5 over your home network via Data Transfer.</span>
        </button>
        <button class="sgpm-choice sgpm-choice--jb" type="button" data-sgpm-choice="jbps5">
          <svg class="icon" aria-hidden="true"><use href="#i-console"/></svg>
          <span class="sgpm-name">Vice Custom JB</span>
          <span class="risk info" style="font-size:.78rem;">Jailbroken PS5 · Direct LAN (:9024)</span>
          <span class="sgpm-note">No Data Transfer, no cloud queue, no manual FTP. FW &le;13.60 &amp; 14.00–14.42.</span>
        </button>
        ${supported ? `<button class="sgpm-choice" type="button" data-sgpm-choice="xbox">
          <svg class="icon" aria-hidden="true"><use href="#i-pc"/></svg>
          <span class="sgpm-name">Xbox Series X|S</span>
          <span class="risk caution"><svg aria-hidden="true"><use href="#i-sign-caution"/></svg>Experimental, tested by players, Windows only</span>
          <span class="sgpm-note">Through the Xbox app on this PC and your Xbox cloud saves.</span>
        </button>` : ''}
        <button class="sgpm-choice sgpm-choice--pc" type="button" data-sgpm-choice="pc">
          <svg class="icon" aria-hidden="true"><use href="#i-pc"/></svg>
          <span class="sgpm-name">PC</span>
          <span class="risk info" style="font-size:.78rem;">VODKA · VIctory · Whiplash · Local</span>
          <span class="sgpm-note">No console or Xbox login needed. Auto-detects local 7952987A saves or open any save file / zip.</span>
        </button>
      </div>
      <div class="vc-splash-transfer" data-no-i18n>
        <div class="vc-splash-tr-copy">
          <strong>⇄ Replace or Re-Region a Save</strong>
          <span>Swap a save between PSN accounts or regions (<code>PPSA01547</code> / <code>PPSA38500</code> / <code>PPSA29660</code>) right from here — keeps the target's Account ID &amp; 96-byte Keystone intact.</span>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;flex-shrink:0">
          <button type="button" class="btn small vc-btn-transfer" data-act="vc-transfer-standalone">Replace / Re-Region Save</button>
          <button type="button" class="btn small" data-act="vc-cloud-open" title="Unlimited encrypted PS5 save backups on Vice Custom Cloud — no account required">☁️ Vice Custom Cloud</button>
        </div>
      </div>
      <div class="vc-streamer-quick" data-no-i18n style="margin-top:14px">
        <label class="toggle small"><input type="checkbox" role="switch" data-vc-streamer-quick ${window.VCStreamer?.isOn() ? 'checked' : ''}><span class="track" aria-hidden="true"></span> <strong>Streamer Mode</strong> <span class="vc-streamer-quick-note">Blur nude characters and hide PSN / Xbox IP addresses and account IDs</span></label>
        <button type="button" class="btn small quiet" data-act="streamer-open">Privacy settings</button>
      </div>
    </div>`;
  }

  function selectPlatform(value) {
    if (![null, 'xbox', 'playstation', 'jbps5', 'pc'].includes(value)) throw new TypeError('Unknown platform');
    platform = value;
    try { value ? window.localStorage.setItem(KEY, value) : window.localStorage.removeItem(KEY); } catch { /* private window */ }
    document.dispatchEvent(new CustomEvent('sgpm:platform-selected', {detail: {platform: value}}));
    refresh();
  }

  document.addEventListener('click', event => {
    const button = event.target.closest?.('[data-sgpm-choice]');
    if (!button || button.disabled) return;
    event.preventDefault();
    selectPlatform(button.dataset.sgpmChoice === 'reset' ? null : button.dataset.sgpmChoice);
  });

  window.SGPlatformChoice = Object.freeze({
    // 'jbps5' and 'pc' work on every OS; 'xbox' only on Windows; otherwise 'playstation' (or null while the choice is open)
    getPlatform: () => (platform === 'jbps5' || platform === 'pc') ? platform : (!supported ? 'playstation' : platform),
    needsChoice: () => supported && !platform,
    isSupported: () => supported,
    setSupported: value => { supported = value === true; },
    setRefresh: fn => { if (typeof fn !== 'function') throw new TypeError('refresh must be a function'); refresh = fn; },
    selectPlatform,
    platformChoiceHTML,
  });
})(window, document);
