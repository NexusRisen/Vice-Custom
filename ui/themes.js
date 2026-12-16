/* Vice Custom / Save Garage - GNU GPL v3 with the additional terms in NOTICE; see LICENSE. */
/* Optional Dark Colour Themes (ported from Save Garage PR #472).
   Runs synchronously in <head> so the chosen palette applies before first paint (zero flash). */
(function () {
  'use strict';

  var PALETTE_KEY = 'vice-custom-palette';
  var CUSTOM_KEY = 'vice-custom-custom-colours';
  var PALETTES = ['original', 'midnight', 'ocean', 'sunset', 'lavender', 'midnight-tropical', 'custom'];
  var PALETTE_NAMES = {
    original: 'Original',
    midnight: 'Midnight',
    ocean: 'Ocean',
    sunset: 'Sunset',
    lavender: 'Lavender',
    'midnight-tropical': 'Midnight Tropical',
    custom: 'Custom',
  };
  var PALETTE_DESCS = {
    original: 'Vice Custom’s default Leonida night colours, unchanged.',
    midnight: 'Near-black and graphite, with cool silver highlights.',
    ocean: 'Deep navy with turquoise and mint.',
    sunset: 'Dusky purple with coral and orange.',
    lavender: 'Soft purple and indigo.',
    'midnight-tropical': 'Black and charcoal with a faint pattern of fronds and silver details.',
    custom: 'Choose your own background, card and accent colours (auto-kept readable).',
  };
  var PALETTE_BG = {
    original: '#080b14',
    midnight: '#0b0b0d',
    ocean: '#0a1628',
    sunset: '#1c0e26',
    lavender: '#16122d',
    'midnight-tropical': '#0a0c0c',
  };
  var CUSTOM_DEFAULT = {bg: '#080b14', surface: '#14192b', accent: '#ff2a85'};
  var CUSTOM_PARTS = ['bg', 'surface', 'accent'];
  var CUSTOM_NAMES = {bg: 'Background', surface: 'Cards & panels', accent: 'Accent'};
  var WORDS = ['#f8f0e8', '#c4c1d8', '#a29fbb', '#fbd26b', '#c797fd', '#46ded6', '#6be49c', '#94e7b1', '#f6e281', '#fba8a0'];
  var SHAPES = ['#35c26d', '#f6d732', '#f3413c', '#ff689b'];
  var HEX = /^#[0-9a-f]{6}$/;

  var root = document.documentElement;
  var storageOk = true;
  var memory = {};

  function getItem(k) {
    if (storageOk) {
      try { return window.localStorage.getItem(k); } catch (e) { storageOk = false; }
    }
    return Object.prototype.hasOwnProperty.call(memory, k) ? memory[k] : null;
  }
  function setItem(k, v) {
    if (v == null) {
      delete memory[k];
      if (storageOk) { try { window.localStorage.removeItem(k); } catch (e) { storageOk = false; } }
    } else {
      memory[k] = v;
      if (storageOk) { try { window.localStorage.setItem(k, v); } catch (e) { storageOk = false; } }
    }
  }

  function copyCustom(v) { return {bg: v.bg, surface: v.surface, accent: v.accent}; }
  function keptPalette() {
    var v = getItem(PALETTE_KEY);
    if (v && PALETTES.indexOf(v) >= 0) return v;
    if (v != null) setItem(PALETTE_KEY, null);
    return 'original';
  }
  function keptCustom() {
    var raw = getItem(CUSTOM_KEY);
    if (raw == null) return copyCustom(CUSTOM_DEFAULT);
    var v = null;
    try { v = JSON.parse(raw); } catch (e) { v = null; }
    var ok = v && typeof v === 'object';
    for (var i = 0; ok && i < CUSTOM_PARTS.length; i++) {
      ok = typeof v[CUSTOM_PARTS[i]] === 'string' && HEX.test(v[CUSTOM_PARTS[i]]);
    }
    if (ok) return copyCustom(v);
    setItem(CUSTOM_KEY, null);
    return copyCustom(CUSTOM_DEFAULT);
  }

  function rgb(h) { return [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)]; }
  function hex(c) {
    var out = '#';
    for (var i = 0; i < 3; i++) {
      var v = Math.max(0, Math.min(255, Math.round(c[i])));
      out += (v < 16 ? '0' : '') + v.toString(16);
    }
    return out;
  }
  function mix(a, b, t) {
    var x = rgb(a), y = rgb(b);
    return hex([x[0] + (y[0] - x[0]) * t, x[1] + (y[1] - x[1]) * t, x[2] + (y[2] - x[2]) * t]);
  }
  function lum(h) {
    var c = rgb(h), out = 0, w = [0.2126, 0.7152, 0.0722];
    for (var i = 0; i < 3; i++) {
      var v = c[i] / 255;
      out += w[i] * (v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4));
    }
    return out;
  }
  function ratio(a, b) { var x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); }
  function readableOn(surfaces, colours, need) {
    for (var i = 0; i < surfaces.length; i++) {
      for (var j = 0; j < colours.length; j++) if (ratio(colours[j], surfaces[i]) < need) return false;
    }
    return true;
  }
  function surfacesOf(bg, surface) {
    return {
      '950': mix(bg, '#000000', 0.45),
      '900': bg,
      '850': surface,
      '800': mix(surface, '#ffffff', 0.06),
      '750': mix(surface, '#ffffff', 0.12),
    };
  }

  function derive(v) {
    v = copyCustom(v || CUSTOM_DEFAULT);
    var bg = v.bg, surface = v.surface, accent = v.accent, adjusted = false, s, list, i;
    var ok = function (l) { return readableOn(l, WORDS, 4.5) && readableOn(l, SHAPES, 3); };
    for (i = 0; i < 40; i++) {
      s = surfacesOf(bg, surface);
      if (ok([s['950'], s['900']])) break;
      bg = mix(bg, '#000000', 0.08); adjusted = true;
    }
    for (i = 0; i < 40; i++) {
      s = surfacesOf(bg, surface);
      if (ok([s['850'], s['800'], s['750']])) break;
      surface = mix(surface, '#000000', 0.08); adjusted = true;
    }
    s = surfacesOf(bg, surface);
    list = [s['950'], s['900'], s['850'], s['800'], s['750']];
    var ink = mix(accent, '#000000', 0.86);
    for (i = 0; i < 40 && ratio(ink, accent) < 4.5; i++) {
      accent = mix(accent, '#ffffff', 0.08);
      ink = mix(accent, '#000000', 0.86);
      adjusted = true;
    }
    if (ratio(ink, accent) < 4.5) ink = '#000000';
    var text = accent;
    for (i = 0; i < 40 && !readableOn(list, [text], 4.5); i++) text = mix(text, '#ffffff', 0.08);
    var a2 = mix(accent, '#ffffff', 0.15), a3 = mix(accent, '#ffffff', 0.3);
    var trip = function (h) { return rgb(h).join(' '); };
    return {
      adjusted: adjusted,
      used: {bg: bg, surface: surface, accent: accent},
      vars: {
        '--sg-custom-950': s['950'], '--sg-custom-900': s['900'], '--sg-custom-850': s['850'], '--sg-custom-800': s['800'],
        '--sg-custom-750': s['750'], '--sg-custom-700': mix(surface, '#ffffff', 0.24),
        '--sg-custom-a1': accent, '--sg-custom-a2': a2, '--sg-custom-a3': a3,
        '--sg-custom-hi-1': mix(accent, '#ffffff', 0.14), '--sg-custom-hi-2': mix(a2, '#ffffff', 0.14), '--sg-custom-hi-3': mix(a3, '#ffffff', 0.14),
        '--sg-custom-accent-text': text, '--sg-custom-ink': ink,
        '--sg-custom-bg-rgb': trip(bg), '--sg-custom-surface-rgb': trip(surface),
        '--sg-custom-a1-rgb': trip(accent), '--sg-custom-a2-rgb': trip(a2), '--sg-custom-a3-rgb': trip(a3),
      },
    };
  }

  var VAR_NAMES = Object.keys(derive(CUSTOM_DEFAULT).vars);
  function setVars(el, vars) {
    if (!el) return;
    for (var i = 0; i < VAR_NAMES.length; i++) {
      var k = VAR_NAMES[i];
      if (vars && Object.prototype.hasOwnProperty.call(vars, k)) {
        if (el.style.getPropertyValue(k) !== vars[k]) el.style.setProperty(k, vars[k]);
      } else if (el.style.getPropertyValue(k)) {
        el.style.removeProperty(k);
      }
    }
  }

  function current() { return {palette: keptPalette(), custom: keptCustom()}; }

  function apply() {
    var c = current();
    if (c.palette === 'original') root.removeAttribute('data-palette');
    else if (root.getAttribute('data-palette') !== c.palette) root.setAttribute('data-palette', c.palette);
    var custom = c.palette === 'custom' ? derive(c.custom) : null;
    setVars(root, custom && custom.vars);
    var color = custom ? custom.used.bg : (PALETTE_BG[c.palette] || PALETTE_BG.original);
    var m = document.querySelector('meta[name="theme-color"]');
    if (m && m.getAttribute('content') !== color) m.setAttribute('content', color);
    syncDialog(c);
    return c;
  }

  function choosePalette(v) {
    if (PALETTES.indexOf(v) < 0) return current();
    setItem(PALETTE_KEY, v === 'original' ? null : v);
    return apply();
  }
  function chooseCustom(v) {
    var c = keptCustom(), changed = false;
    for (var i = 0; i < CUSTOM_PARTS.length; i++) {
      var k = CUSTOM_PARTS[i], x = v && typeof v[k] === 'string' ? v[k].toLowerCase() : null;
      if (x && HEX.test(x)) { c[k] = x; changed = true; }
    }
    if (!changed) return current();
    setItem(CUSTOM_KEY, JSON.stringify(c));
    setItem(PALETTE_KEY, 'custom');
    return apply();
  }
  function reset() {
    setItem(PALETTE_KEY, null);
    setItem(CUSTOM_KEY, null);
    return apply();
  }

  var dlg = null;
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c];
    });
  }
  function syncDialog(c) {
    if (!dlg) return;
    var inputs = dlg.querySelectorAll('input[name="vc-palette"]');
    for (var i = 0; i < inputs.length; i++) inputs[i].checked = inputs[i].value === c.palette;
    var customBox = dlg.querySelector('#vc-theme-custom');
    if (customBox) customBox.hidden = c.palette !== 'custom';
    var customSwatch = dlg.querySelector('.ap-preview[data-palette-preview="custom"]');
    var derived = derive(c.custom);
    setVars(customSwatch, derived.vars);
    for (var j = 0; j < CUSTOM_PARTS.length; j++) {
      var k = CUSTOM_PARTS[j];
      var inp = dlg.querySelector('#vc-custom-' + k);
      if (inp && inp.value !== c.custom[k]) inp.value = c.custom[k];
    }
    var note = dlg.querySelector('#vc-theme-note');
    if (note) {
      var msg = c.palette === 'custom' && derived.adjusted ? 'Some colours were adjusted so text stays readable.' : '';
      note.textContent = msg;
      note.hidden = !msg;
    }
    var resetBtn = dlg.querySelector('[data-vc-theme-reset]');
    if (resetBtn) resetBtn.disabled = c.palette === 'original';
  }

  function ensureDialog() {
    if (dlg) return dlg;
    var c = current();
    dlg = document.createElement('dialog');
    dlg.className = 'vc-theme-dlg';
    dlg.setAttribute('aria-labelledby', 'vc-theme-h');
    dlg.innerHTML =
      '<div class="vc-theme-head"><h2 id="vc-theme-h">Colour Themes</h2>' +
      '<button type="button" class="btn small quiet" data-vc-theme-close aria-label="Close">✕</button></div>' +
      '<div class="vc-theme-body">' +
      '<fieldset class="vc-theme-list"><legend>Choose a dark palette</legend>' +
      PALETTES.map(function (v) {
        return '<label class="vc-theme-opt" for="vc-pal-' + v + '">' +
          '<input type="radio" name="vc-palette" id="vc-pal-' + v + '" value="' + v + '"' + (v === c.palette ? ' checked' : '') + '>' +
          '<span class="vc-theme-name">' + esc(PALETTE_NAMES[v]) + '</span>' +
          '<span class="ap-preview" data-palette-preview="' + v + '" aria-hidden="true"><i></i><i></i></span>' +
          '<span class="vc-theme-desc">' + esc(PALETTE_DESCS[v]) + '</span>' +
          '</label>';
      }).join('') +
      '</fieldset>' +
      '<fieldset class="ap-custom" id="vc-theme-custom"' + (c.palette === 'custom' ? '' : ' hidden') + '><legend>Custom colours</legend>' +
      '<div class="ap-custom-row">' +
      CUSTOM_PARTS.map(function (k) {
        return '<label class="ap-colour" for="vc-custom-' + k + '">' +
          '<input type="color" id="vc-custom-' + k + '" data-part="' + k + '" value="' + esc(c.custom[k]) + '">' +
          '<span>' + esc(CUSTOM_NAMES[k]) + '</span></label>';
      }).join('') +
      '</div></fieldset>' +
      '<p class="vc-theme-note" id="vc-theme-note" hidden></p>' +
      '</div>' +
      '<div class="vc-theme-foot">' +
      '<button type="button" class="btn small quiet" data-vc-theme-reset>Reset to default</button>' +
      '<button type="button" class="btn small primary" data-vc-theme-close>Done</button>' +
      '</div>';
    dlg.addEventListener('change', function (e) {
      if (e.target.name === 'vc-palette') choosePalette(e.target.value);
    });
    dlg.addEventListener('input', function (e) {
      var part = e.target.dataset && e.target.dataset.part;
      if (part) { var patch = {}; patch[part] = e.target.value; chooseCustom(patch); }
    });
    dlg.addEventListener('click', function (e) {
      if (e.target.closest('[data-vc-theme-close]') || e.target === dlg) dlg.close();
      if (e.target.closest('[data-vc-theme-reset]')) reset();
    });
    document.body.appendChild(dlg);
    syncDialog(c);
    return dlg;
  }

  function open() {
    var d = ensureDialog();
    syncDialog(current());
    if (!d.open) d.showModal();
  }

  window.addEventListener('storage', function (e) {
    if (e.key === PALETTE_KEY || e.key === CUSTOM_KEY || e.key === null) apply();
  });

  apply();
  window.VCThemes = {
    open: open,
    current: current,
    choosePalette: choosePalette,
    chooseCustom: chooseCustom,
    reset: reset,
    derive: derive,
    PALETTES: PALETTES,
  };
})();
