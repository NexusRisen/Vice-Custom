// Vice Custom - Hybrid 360° Mod Shop & Boutique Outfit Studio Engine (GNU GPL v3; see LICENSE).
// Streams custom garage and boutique store backdrops from https://vicecustom.net/studio/ via local
// disk-cached /api/studio/* routes, composites transparent RGBA 16-frame 360° vehicle & garment
// turntables with live paint, clearcoat, neon underglow, stance, license plates, and character/NPC
// showcase stages, and exports crisp non-tainted WebP snapshots for Community Showcase (VV-/VO-/VA-).
(() => {
  'use strict';

  const GARAGE_SCENE_KEY = 'vc-studio-garage-scene';
  const BOUTIQUE_SCENE_KEY = 'vc-studio-boutique-scene';
  const UNDERGLOW_KEY = 'vc-studio-underglow';
  const SPIN_FRAMES = 16;

  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));

  const FALLBACK_MANIFEST = {
    ok: true,
    version: 2,
    source: 'builtin',
    garages: [
      {id: 'garage_vice_neon', name: 'Vice Neon Mod Shop', tagline: 'Midnight Miami custom bay', url: '/api/studio/scene/scenes/garage_vice_neon.webp?v=2', thumbUrl: '/api/studio/scene/scenes/thumbs/garage_vice_neon.webp?v=2', default: true, lighting: {theme: 'dark', accent: '#ff2f92', accent2: '#00e5ff', floorY: 0.94, carScale: 0.88, shadowAlpha: 0.84, reflectionAlpha: 0.0, ambientTint: 'rgba(18, 12, 34, 0.14)'}},
    ],
    boutiques: [
      {id: 'boutique_luxury', name: 'Vice Luxury Boutique', tagline: 'Ocean Drive designer house', url: '/api/studio/scene/scenes/boutique_luxury.webp?v=2', thumbUrl: '/api/studio/scene/scenes/thumbs/boutique_luxury.webp?v=2', default: true, lighting: {theme: 'warm', accent: '#e8c488', accent2: '#ff87b2', floorY: 0.80, shadowAlpha: 0.45, ambientTint: 'rgba(255, 236, 206, 0.08)'}},
    ],
  };

  const PLAIN_GARAGE = {
    id: 'plain', name: 'Dark Studio', tagline: 'Minimal showroom backdrop', url: '', thumbUrl: '',
    lighting: {theme: 'dark', accent: '#60a5fa', accent2: '#f472b6', floorY: 0.94, carScale: 0.89, shadowAlpha: 0.84, reflectionAlpha: 0.0, ambientTint: 'rgba(6, 9, 20, 0)'},
  };
  const PLAIN_BOUTIQUE = {
    id: 'plain', name: 'Minimal Studio', tagline: 'Clean dark lookbook stage', url: '', thumbUrl: '',
    lighting: {theme: 'dark', accent: '#c084fc', accent2: '#38bdf8', floorY: 0.82, shadowAlpha: 0.65, ambientTint: 'rgba(6, 9, 20, 0)'},
  };

  // Preset quick styles for Garage & Car Editor (one-click visual + save mood setups)
  const CAR_STYLE_PRESETS = [
    {id: 'vice_neon', name: 'Vice Neon', paint: '#d91b7a', secondary: '#09c6f9', underglow: '#ff2f92', tint: 2, scene: 'garage_vice_neon', badge: 'Neon'},
    {id: 'murdered', name: 'Murdered Out', paint: '#111318', secondary: '#1e2028', underglow: '', tint: 3, scene: 'garage_drift_bay', badge: 'Stealth'},
    {id: 'ocean_sunset', name: 'Ocean Sunset', paint: '#f97316', secondary: '#facc15', underglow: '#fb923c', tint: 1, scene: 'garage_ocean_customs', badge: 'Sunset'},
    {id: 'penthouse_ice', name: 'Penthouse Ice', paint: '#e2e8f0', secondary: '#38bdf8', underglow: '#38bdf8', tint: 2, scene: 'garage_penthouse', badge: 'Luxury'},
    {id: 'stock_clean', name: 'Factory Clean', paint: '', secondary: '', underglow: '', tint: 0, scene: '', badge: 'OEM'},
  ];

  const UNDERGLOW_SWATCHES = [
    {id: '', name: 'Off', hex: ''},
    {id: '#ff2f92', name: 'Vice Pink', hex: '#ff2f92'},
    {id: '#00e5ff', name: 'Miami Cyan', hex: '#00e5ff'},
    {id: '#a855f7', name: 'Ultraviolet', hex: '#a855f7'},
    {id: '#22c55e', name: 'Toxic Green', hex: '#22c55e'},
    {id: '#f97316', name: 'Sunset Orange', hex: '#f97316'},
    {id: '#facc15', name: 'Solar Gold', hex: '#facc15'},
    {id: '#ef4444', name: 'Crimson', hex: '#ef4444'},
    {id: '#ffffff', name: 'Ice White', hex: '#ffffff'},
  ];

  const HEADLIGHT_SWATCHES = [
    {id: '', name: 'Off', hex: ''},
    {id: '#e8f4ff', name: 'Xenon White', hex: '#e8f4ff'},
    {id: '#38bdf8', name: 'Ice Blue', hex: '#38bdf8'},
    {id: '#ff2f92', name: 'Vice Pink', hex: '#ff2f92'},
    {id: '#facc15', name: 'GT Yellow', hex: '#facc15'},
  ];

  const FLAME_SWATCHES = [
    {id: '', name: 'Off', hex: ''},
    {id: '#38bdf8', name: 'Nitro Blue', hex: '#38bdf8'},
    {id: '#ff2f92', name: 'Vice Pink', hex: '#ff2f92'},
    {id: '#f97316', name: 'Solar Orange', hex: '#f97316'},
    {id: '#a855f7', name: 'Ultraviolet', hex: '#a855f7'},
  ];

  const POLICE_BARS = [
    {id: 'valor_vbar', name: 'Valor V-Bar LED'},
    {id: 'slim_led', name: 'Slim Legacy LED'},
    {id: 'classic_beacon', name: 'Classic Vice Aero'},
    {id: 'visor_undercover', name: 'Undercover Visor'},
    {id: 'none', name: 'No Roof Bar'},
  ];

  const POLICE_PATTERNS = [
    {id: 'patrol', name: 'Red & Blue Patrol', colors: ['#ff2020', '#2055ff', '#ffffff']},
    {id: 'state', name: 'State Trooper Blue', colors: ['#1d4ed8', '#e0f2fe', '#38bdf8']},
    {id: 'ems', name: 'Fire / EMS Red & White', colors: ['#ff1e2d', '#ffffff', '#ff4040']},
    {id: 'amber', name: 'Amber Tow / Security', colors: ['#ff9800', '#ffd166', '#fff3c4']},
    {id: 'steady', name: 'Steady Burn', colors: ['#ff2020', '#2055ff', '#ffffff']},
  ];

  const CHARACTER_RIGS = [
    {id: 'studio', name: 'Clean Studio', accent: '#60a5fa', overlay: ''},
    {id: 'vice_neon', name: 'Vice Neon Rim', accent: '#ff2f92', overlay: 'radial-gradient(circle at 82% 22%, rgba(255,47,146,0.22), transparent 54%), radial-gradient(circle at 18% 72%, rgba(34,211,238,0.18), transparent 54%)'},
    {id: 'luxury_gold', name: 'Luxury Gold', accent: '#e8c488', overlay: 'radial-gradient(circle at 50% 15%, rgba(232,196,136,0.22), transparent 60%)'},
    {id: 'editorial', name: 'Editorial Contrast', accent: '#e2e8f0', overlay: 'linear-gradient(135deg, rgba(255,255,255,0.08), transparent 48%, rgba(0,0,0,0.28))'},
    {id: 'club_night', name: 'Midnight Club', accent: '#a855f7', overlay: 'radial-gradient(circle at 20% 25%, rgba(168,85,247,0.26), transparent 52%), radial-gradient(circle at 82% 70%, rgba(6,182,212,0.20), transparent 52%)'},
  ];

  const POLICE_MODEL_RE = /\b(police|pol\w*|sheriff|trooper|interceptor|cruiser|fbi|fib|riot|ambulance|firetruk|fire\s*truck|lifeguard|pranger|swat|patrol|emergency)\b/i;
  function isPoliceVehicle(label = '', modelSlug = '', cls = '') {
    return POLICE_MODEL_RE.test(`${label} ${modelSlug} ${cls}`);
  }

  let packsPromise = null;
  let packsCache = null;
  async function loadPacksManifest(force = false) {
    if (packsCache && !force) return packsCache;
    if (!packsPromise || force) {
      packsPromise = fetch('/api/assets3d/packs/manifest' + (force ? '?force=1' : ''))
        .then(r => r.ok ? r.json() : null)
        .then(d => {
          packsCache = (d && Array.isArray(d.packs)) ? d : {ok: false, packs: [], customItems: []};
          return packsCache;
        })
        .catch(() => {
          packsCache = {ok: false, packs: [], customItems: []};
          return packsCache;
        });
    }
    return packsPromise;
  }

  let manifestPromise = null;
  let manifestCache = null;
  let vehMetaPromise = null;
  let vehMetaCache = null;
  const imgCache = new Map();

  function lsGet(k, def = '') {
    try { return localStorage.getItem(k) || def; } catch { return def; }
  }
  function lsSet(k, v) {
    try { localStorage.setItem(k, String(v ?? '')); } catch {}
  }

  // Convert external six.mics.dev render URLs to same-origin /api/studio/img?f=... so canvas stays non-tainted & disk-cached
  function proxyRenderUrl(url) {
    if (!url) return '';
    const s = String(url);
    const m = /^https:\/\/six\.mics\.dev\/img\/renders\/((?:vehicles|clothes)\/[A-Za-z0-9._-]+\.webp)$/i.exec(s);
    if (m) return '/api/studio/img?f=' + encodeURIComponent(m[1]);
    return s;
  }

  function proxyFullClothUrl(thumbUrl) {
    const u = proxyRenderUrl(thumbUrl);
    if (!u) return '';
    return u.replace(/_t\.webp$/i, '.webp');
  }

  function proxySpinClothUrl(thumbUrl) {
    const u = proxyRenderUrl(thumbUrl);
    if (!u) return '';
    return u.replace(/(?:_t)?\.webp$/i, '_spin.webp');
  }

  function loadImg(url) {
    if (!url) return Promise.resolve(null);
    if (imgCache.has(url)) return imgCache.get(url);
    const p = new Promise(resolve => {
      const im = new Image();
      im.decoding = 'async';
      im.onload = () => resolve(im.naturalWidth > 0 ? im : null);
      im.onerror = () => resolve(null);
      im.src = url;
    });
    imgCache.set(url, p);
    return p;
  }

  async function loadManifest(force = false) {
    if (manifestCache && !force) return manifestCache;
    if (!manifestPromise || force) {
      manifestPromise = fetch('/api/studio/manifest' + (force ? '?force=1' : ''))
        .then(r => r.ok ? r.json() : FALLBACK_MANIFEST)
        .then(d => {
          manifestCache = (d && Array.isArray(d.garages) && d.garages.length) ? d : FALLBACK_MANIFEST;
          return manifestCache;
        })
        .catch(() => {
          manifestCache = FALLBACK_MANIFEST;
          return manifestCache;
        });
    }
    return manifestPromise;
  }

  async function loadVehicles() {
    if (vehMetaCache) return vehMetaCache;
    if (!vehMetaPromise) {
      vehMetaPromise = fetch('/api/studio/vehicles')
        .then(r => r.ok ? r.json() : null)
        .then(d => {
          vehMetaCache = d && d.byHash ? d : {ok: false, byName: {}, byHash: {}};
          return vehMetaCache;
        })
        .catch(() => {
          vehMetaCache = {ok: false, byName: {}, byHash: {}};
          return vehMetaCache;
        });
    }
    return vehMetaPromise;
  }

  function lookupVehicleMeta(modelHash, modelName, label) {
    if (!vehMetaCache) return null;
    const h = String(modelHash || '').toLowerCase().replace(/^0x/, '');
    if (h && vehMetaCache.byHash?.[h]) return vehMetaCache.byHash[h];
    const n = String(modelName || '').toLowerCase().trim();
    if (n && vehMetaCache.byName?.[n]) return vehMetaCache.byName[n];
    if (label) {
      const slug = String(label).toLowerCase().replace(/[^a-z0-9]/g, '');
      if (vehMetaCache.byName?.[slug]) return vehMetaCache.byName[slug];
    }
    return null;
  }

  function parseHex(hex) {
    const m = /^#?([0-9a-f]{6})$/i.exec(String(hex || '').trim());
    if (!m) return null;
    const v = parseInt(m[1], 16);
    return {r: (v >> 16) & 255, g: (v >> 8) & 255, b: v & 255};
  }

  function drawCover(ctx, img, w, h, ox = 0, oy = 0, zoom = 1.04) {
    if (!img || !img.naturalWidth || !img.naturalHeight) return;
    const ir = img.naturalWidth / img.naturalHeight;
    const cr = w / h;
    let dw, dh;
    if (ir > cr) {
      dh = h * zoom;
      dw = dh * ir;
    } else {
      dw = w * zoom;
      dh = dw / ir;
    }
    const dx = (w - dw) / 2 + ox;
    const dy = (h - dh) / 2 + oy;
    ctx.drawImage(img, dx, dy, dw, dh);
  }

  function roundRectPath(ctx, x, y, w, h, r) {
    const rr = Math.min(r, w / 2, h / 2);
    ctx.beginPath();
    ctx.moveTo(x + rr, y);
    ctx.arcTo(x + w, y, x + w, y + h, rr);
    ctx.arcTo(x + w, y + h, x, y + h, rr);
    ctx.arcTo(x, y + h, x, y, rr);
    ctx.arcTo(x, y, x + w, y, rr);
    ctx.closePath();
  }

  // Luminance-preserving selective vehicle paint shader on an offscreen canvas.
  // Keeps wheels, glass, dark trim, chrome highlights and shadow depth crisp while coloring body panels.
  function renderPaintedVehicle(srcImg, sx, sy, sw, sh, dw, dh, paintHex, tintLevel, finishStyle) {
    const w = Math.max(16, Math.round(dw));
    const h = Math.max(16, Math.round(dh));
    const cv = document.createElement('canvas');
    cv.width = w;
    cv.height = h;
    const ctx = cv.getContext('2d');
    ctx.drawImage(srcImg, sx, sy, sw, sh, 0, 0, w, h);

    const rgb = parseHex(paintHex);
    if (!rgb && !tintLevel) return cv;

    try {
      const imgData = ctx.getImageData(0, 0, w, h);
      const d = imgData.data;
      const pr = rgb ? rgb.r / 255 : 0;
      const pg = rgb ? rgb.g / 255 : 0;
      const pb = rgb ? rgb.b / 255 : 0;
      const pLum = rgb ? (0.299 * pr + 0.587 * pg + 0.114 * pb) : 0.5;
      const isDarkPaint = pLum < 0.22;
      const isLightPaint = pLum > 0.78;

      for (let i = 0; i < d.length; i += 4) {
        const a = d[i + 3];
        if (a < 18) continue;
        const r = d[i] / 255, g = d[i + 1] / 255, b = d[i + 2] / 255;
        const lum = 0.299 * r + 0.587 * g + 0.114 * b;
        const maxC = Math.max(r, g, b), minC = Math.min(r, g, b);
        const sat = maxC > 0 ? (maxC - minC) / maxC : 0;

        // Protect pure blacks (tires/wheel arches) and bright specular glints; affect mid/body tones
        if (rgb) {
          // Smooth mask: skip very dark tire/shadow areas (lum < 0.11) and preserve bright headlight/chrome glints (lum > 0.94)
          let mask = 0;
          if (lum > 0.10 && lum < 0.95) {
            const lowRamp = Math.min(1, (lum - 0.10) / 0.14);
            const highRamp = Math.min(1, (0.95 - lum) / 0.12);
            mask = lowRamp * highRamp * (sat > 0.12 ? 0.92 : 0.74);
          }
          if (mask > 0.01) {
            // Preserve sculpted shading by modulating target paint color with source luminance curve
            const shade = isDarkPaint
              ? Math.pow(lum, 1.35) * 0.85 + 0.04
              : isLightPaint
                ? 0.22 + lum * 0.88
                : 0.10 + Math.pow(lum, 0.92) * 1.18;
            let nr = pr * shade;
            let ng = pg * shade;
            let nb = pb * shade;
            // Clearcoat specular highlight boost on curved upper body
            if (lum > 0.68 && finishStyle !== 'matte') {
              const spec = Math.pow((lum - 0.68) / 0.32, 2.0) * (finishStyle === 'chrome' ? 0.55 : 0.26);
              nr += spec; ng += spec; nb += spec;
            }
            d[i] = Math.max(0, Math.min(255, Math.round((r * (1 - mask) + nr * mask) * 255)));
            d[i + 1] = Math.max(0, Math.min(255, Math.round((g * (1 - mask) + ng * mask) * 255)));
            d[i + 2] = Math.max(0, Math.min(255, Math.round((b * (1 - mask) + nb * mask) * 255)));
          }
        }

        // Window tint pass: darken neutral cool mid-tones in upper 48% of car silhouette
        if (tintLevel > 0) {
          const py = ((i >> 2) / w) | 0;
          if (py < h * 0.56 && sat < 0.18 && lum > 0.14 && lum < 0.62) {
            const factor = 1 - Math.min(0.68, tintLevel * 0.21);
            d[i] = Math.round(d[i] * factor);
            d[i + 1] = Math.round(d[i + 1] * factor);
            d[i + 2] = Math.round(d[i + 2] * factor);
          }
        }
      }
      ctx.putImageData(imgData, 0, 0);
    } catch {
      // If canvas ever tainted (e.g. non-proxied external image), keep clean untinted render
    }
    return cv;
  }

  // =========================================================================
  // 1. VCCarStudio — Interactive 360° Mod Shop Garage Stage
  // =========================================================================
  class VCCarStudio {
    constructor(hostEl, callbacks = {}) {
      this.host = hostEl;
      this.cb = callbacks;
      this.manifest = FALLBACK_MANIFEST;
      this.sceneId = lsGet(GARAGE_SCENE_KEY, 'garage_vice_neon');
      this.underglow = lsGet(UNDERGLOW_KEY, '');
      this.state = null;

      this.frame = 0; // Hero 3/4 front angle on 16-frame spin sheet
      this.targetFrame = 0;
      this.zoom = 1.0;
      this.spin = false;
      this.lightMode = 'studio';
      this.parallaxX = 0;
      this.parallaxY = 0;
      this.dragging = false;
      this.dragStartX = 0;
      this.dragStartFrame = 0;
      this.velocity = 0;

      this.bgImg = null;
      this.spinImg = null;
      this.stillImg = null;
      this.fallbackImg = null;
      this.vehMeta = null;
      this.paintedCache = {key: '', canvas: null};
      this.shadowCache = {key: '', canvas: null};
      this.glowCache = {key: '', canvas: null};

      this.police = {on: false, bar: 'valor_vbar', pushbar: false, spotlights: false, antennas: false, wigwag: false, pattern: 'patrol', audio: 'off'};
      this.headlights = '';
      this.flame = '';
      this._sirenPhase = 0;
      this._sirenT0 = 0;
      this._sirenAudio = {ac: null, osc: null, lfo: null, gain: null, mode: 'off'};

      this.rafId = 0;
      this.lastTick = 0;
      this.disposed = false;

      this._buildDom();
      this._bindEvents();
      this._initData();
    }

    _buildDom() {
      this.root = document.createElement('div');
      this.root.className = 'vc-carstudio';
      this.root.innerHTML = `
        <canvas class="vc-cs-canvas" aria-label="Interactive 360° Mod Shop"></canvas>
        <div class="vc-cs-hud-tr" data-cs-stats hidden></div>
        <div class="vc-cs-drag-pill" data-cs-hint>
          <span>Drag to spin 360°</span>
        </div>
        <div class="vc-cs-angles" role="group" aria-label="Camera angles">
          <button type="button" class="vc-cs-ang is-on" data-cs-ang="0">3/4 Front</button>
          <button type="button" class="vc-cs-ang" data-cs-ang="14">Side</button>
          <button type="button" class="vc-cs-ang" data-cs-ang="8">Rear</button>
          <button type="button" class="vc-cs-ang" data-cs-ang="2">Front</button>
        </div>
        <div class="vc-cs-scenes" data-cs-scenes role="group" aria-label="Mod shop backdrop"></div>
      `;
      this.canvas = this.root.querySelector('.vc-cs-canvas');
      this.ctx = this.canvas.getContext('2d');
      this.statsEl = this.root.querySelector('[data-cs-stats]');
      this.hintEl = this.root.querySelector('[data-cs-hint]');
      this.scenesEl = this.root.querySelector('[data-cs-scenes]');
      this.host.innerHTML = '';
      this.host.appendChild(this.root);

      this._ro = new ResizeObserver(() => this._resize());
      this._ro.observe(this.root);
      this._resize();
    }

    async _initData() {
      const [mf] = await Promise.all([loadManifest(), loadVehicles()]);
      if (this.disposed) return;
      this.manifest = mf || FALLBACK_MANIFEST;
      this._renderSceneBar();
      await this._loadCurrentScene();
      if (this.state) this._loadVehicleAssets(this.state);
      this._startLoop();
    }

    _scenesList() {
      return [...(this.manifest?.garages || []), PLAIN_GARAGE];
    }

    _currentScene() {
      const list = this._scenesList();
      return list.find(s => s.id === this.sceneId) || list[0] || PLAIN_GARAGE;
    }

    _renderSceneBar() {
      if (!this.scenesEl) return;
      const list = this._scenesList();
      this.scenesEl.innerHTML = list.map(sc => `
        <button type="button" class="vc-cs-scbtn${sc.id === this.sceneId ? ' is-on' : ''}" data-cs-scene="${esc(sc.id)}" title="${esc(sc.name + (sc.tagline ? ' — ' + sc.tagline : ''))}">
          ${sc.thumbUrl ? `<img src="${esc(sc.thumbUrl)}" alt="" loading="lazy" decoding="async">` : `<span class="vc-cs-scplain"></span>`}
          <span>${esc(sc.name.replace(/\s+(Mod Shop|Showroom|Hangar)$/i, ''))}</span>
        </button>
      `).join('');
    }

    async _loadCurrentScene() {
      const sc = this._currentScene();
      this.bgImg = sc.url ? await loadImg(sc.url) : null;
      this._draw();
    }

    setScene(sceneId) {
      if (!sceneId) return;
      this.sceneId = sceneId;
      lsSet(GARAGE_SCENE_KEY, sceneId);
      this._renderSceneBar();
      this._loadCurrentScene();
      this.cb.onSceneChange?.(sceneId);
    }

    setUnderglow(hex) {
      this.underglow = hex || '';
      lsSet(UNDERGLOW_KEY, this.underglow);
      this._draw();
    }

    setHeadlights(hex) {
      this.headlights = hex || '';
      this._draw();
    }

    setExhaustFlame(hex) {
      this.flame = hex || '';
      this._draw();
    }

    setPolicePack(cfg = {}) {
      this.police = {
        on: !!cfg.on,
        bar: cfg.bar || 'valor_vbar',
        pushbar: !!cfg.pushbar,
        spotlights: !!cfg.spotlights,
        antennas: !!cfg.antennas,
        wigwag: !!cfg.wigwag,
        pattern: cfg.pattern || 'patrol',
        audio: cfg.audio || 'off',
      };
      this._sirenT0 = performance.now();
      this._syncSirenAudio(this.police.on ? this.police.audio : 'off');
      this._renderStatsHud();
      this._draw();
    }

    _syncSirenAudio(mode) {
      const A = this._sirenAudio;
      const m = (['wail', 'yelp', 'phaser'].includes(mode) && this.police.on) ? mode : 'off';
      if (A.mode === m) return;
      if (A.osc) { try { A.osc.stop(); A.osc.disconnect(); } catch {} A.osc = null; }
      if (A.lfo) { try { A.lfo.stop(); A.lfo.disconnect(); } catch {} A.lfo = null; }
      if (A.gain) { try { A.gain.disconnect(); } catch {} A.gain = null; }
      A.mode = m;
      const AC = window.AudioContext || window.webkitAudioContext;
      if (m === 'off' || !AC) { A.mode = 'off'; return; }
      try {
        if (!A.ac) A.ac = new AC();
        if (A.ac.state === 'suspended') A.ac.resume().catch(() => {});
        const osc = A.ac.createOscillator(), lfo = A.ac.createOscillator(), lfoGain = A.ac.createGain();
        const filter = A.ac.createBiquadFilter(), gain = A.ac.createGain();
        osc.type = 'sawtooth';
        filter.type = 'bandpass'; filter.frequency.value = 1150; filter.Q.value = 1.6;
        const cfg = m === 'wail'
          ? {base: 950, span: 380, rate: 0.28, wave: 'sine'}
          : m === 'phaser'
            ? {base: 1120, span: 440, rate: 7.5, wave: 'sawtooth'}
            : {base: 1050, span: 420, rate: 2.6, wave: 'sine'};
        osc.frequency.value = cfg.base;
        lfo.type = cfg.wave; lfo.frequency.value = cfg.rate; lfoGain.gain.value = cfg.span;
        gain.gain.value = 0.04;
        lfo.connect(lfoGain); lfoGain.connect(osc.frequency);
        osc.connect(filter); filter.connect(gain); gain.connect(A.ac.destination);
        osc.start(); lfo.start();
        A.osc = osc; A.lfo = lfo; A.gain = gain;
      } catch { A.mode = 'off'; }
    }

    setSpin(on) {
      this.spin = !!on;
      this._draw();
    }

    setLightMode(mode) {
      this.lightMode = mode === 'room' ? 'room' : 'studio';
      this._draw();
    }

    zoomBy(delta) {
      this.zoom = Math.max(0.82, Math.min(1.42, this.zoom + delta));
      this._draw();
    }

    resetView() {
      this.zoom = 1.0;
      this.targetFrame = 0;
      this.frame = 0;
      this.velocity = 0;
      this.parallaxX = 0;
      this.parallaxY = 0;
      this._syncAngleChips();
      this._draw();
    }

    _syncAngleChips() {
      const cur = ((Math.round(this.frame) % SPIN_FRAMES) + SPIN_FRAMES) % SPIN_FRAMES;
      for (const b of this.root.querySelectorAll('[data-cs-ang]')) {
        const target = Number(b.dataset.csAng);
        const dist = Math.min(Math.abs(cur - target), SPIN_FRAMES - Math.abs(cur - target));
        b.classList.toggle('is-on', dist <= 1);
      }
    }

    _bindEvents() {
      this.root.addEventListener('click', e => {
        const scBtn = e.target.closest('[data-cs-scene]');
        if (scBtn) {
          e.stopPropagation();
          this.setScene(scBtn.dataset.csScene);
          return;
        }
        const angBtn = e.target.closest('[data-cs-ang]');
        if (angBtn) {
          e.stopPropagation();
          this.spin = false;
          this.velocity = 0;
          this.targetFrame = Number(angBtn.dataset.csAng) || 0;
          this.frame = this.targetFrame;
          this._syncAngleChips();
          this._draw();
        }
      });

      this.canvas.addEventListener('pointerdown', e => {
        if (e.button !== 0) return;
        this.dragging = true;
        this.spin = false;
        this.velocity = 0;
        this.dragStartX = e.clientX;
        this.dragStartFrame = this.frame;
        this.canvas.setPointerCapture?.(e.pointerId);
        this.canvas.classList.add('is-dragging');
        if (this.hintEl) this.hintEl.classList.add('is-fade');
      });

      this.canvas.addEventListener('pointermove', e => {
        const rect = this.canvas.getBoundingClientRect();
        if (rect.width > 0 && rect.height > 0) {
          this.parallaxX = ((e.clientX - rect.left) / rect.width - 0.5) * 2;
          this.parallaxY = ((e.clientY - rect.top) / rect.height - 0.5) * 2;
        }
        if (this.dragging) {
          const dx = e.clientX - this.dragStartX;
          const prev = this.frame;
          this.frame = this.dragStartFrame - dx / 26;
          this.targetFrame = this.frame;
          this.velocity = (this.frame - prev) * 0.65;
          this._syncAngleChips();
        }
      });

      const endDrag = () => {
        if (!this.dragging) return;
        this.dragging = false;
        this.canvas.classList.remove('is-dragging');
      };
      this.canvas.addEventListener('pointerup', endDrag);
      this.canvas.addEventListener('pointercancel', endDrag);
      this.canvas.addEventListener('wheel', e => {
        if (!e.ctrlKey && !e.shiftKey) return;
        e.preventDefault();
        this.zoomBy(e.deltaY < 0 ? 0.08 : -0.08);
      }, {passive: false});
    }

    _resize() {
      const rect = this.root.getBoundingClientRect();
      const eng = window.SGQuality3D?.resolveEngine?.();
      const maxDpr = eng && !eng.hw?.is3d ? 1 : 2;
      const dpr = Math.min(maxDpr, window.devicePixelRatio || 1);
      const w = Math.max(320, Math.round(rect.width * dpr));
      const h = Math.max(220, Math.round(rect.height * dpr));
      if (this.canvas.width !== w || this.canvas.height !== h) {
        this.canvas.width = w;
        this.canvas.height = h;
      }
      this._draw();
    }

    async update(st) {
      const prevId = this.state?.carId;
      const prevModel = this.state?.modelHash;
      this.state = st || {};
      this.lightMode = this.state.lightMode === 'room' ? 'room' : 'studio';
      if (this.state.underglow !== undefined) this.underglow = this.state.underglow;
      if (this.state.headlights !== undefined) this.headlights = this.state.headlights;
      if (this.state.flame !== undefined) this.flame = this.state.flame;
      if (this.state.police !== undefined) {
        this.police = {
          on: !!this.state.police?.on,
          bar: this.state.police?.bar || 'valor_vbar',
          pushbar: !!this.state.police?.pushbar,
          spotlights: !!this.state.police?.spotlights,
          antennas: !!this.state.police?.antennas,
          wigwag: !!this.state.police?.wigwag,
          pattern: this.state.police?.pattern || 'patrol',
          audio: this.state.police?.audio || 'off',
        };
        this._syncSirenAudio(this.police.on ? this.police.audio : 'off');
      }
      this.paintedCache = {key: '', canvas: null};
      this.shadowCache = {key: '', canvas: null};
      this.glowCache = {key: '', canvas: null};

      if (prevId !== this.state.carId || prevModel !== this.state.modelHash) {
        this.spinImg = null;
        this.stillImg = null;
        this.fallbackImg = null;
        this.vehMeta = null;
        this._renderStatsHud();
        await this._loadVehicleAssets(this.state);
      } else {
        this._renderStatsHud();
        this._draw();
      }
    }

    async _loadVehicleAssets(st) {
      await loadVehicles();
      if (this.disposed || this.state?.carId !== st.carId) return;

      const meta = lookupVehicleMeta(st.modelHash, st.modelSlug, st.label);
      this.vehMeta = meta;
      this._renderStatsHud();

      const imgSlug = meta?.img || st.explorerImg || '';
      const stillUrl = imgSlug ? `/api/studio/img?f=${encodeURIComponent('vehicles/' + imgSlug + '.webp')}` : '';
      const spinUrl = (meta?.spin && imgSlug) ? `/api/studio/img?f=${encodeURIComponent('vehicles/' + imgSlug + '_spin.webp')}` : '';
      const fbUrl = st.fallbackImg ? proxyRenderUrl(st.fallbackImg) : '';

      // Show high-res still or fallback IMMEDIATELY while the 16-frame 360° turntable streams in
      const [still, fb] = await Promise.all([
        stillUrl ? loadImg(stillUrl) : Promise.resolve(null),
        fbUrl ? loadImg(fbUrl) : Promise.resolve(null),
      ]);
      if (this.disposed || this.state?.carId !== st.carId) return;
      this.stillImg = still;
      this.fallbackImg = fb;
      this.paintedCache = {key: '', canvas: null};
      this.shadowCache = {key: '', canvas: null};
      this.glowCache = {key: '', canvas: null};
      this._draw();

      if (spinUrl) {
        const spin = await loadImg(spinUrl);
        if (this.disposed || this.state?.carId !== st.carId) return;
        this.spinImg = spin;
        this.paintedCache = {key: '', canvas: null};
        this.shadowCache = {key: '', canvas: null};
        this.glowCache = {key: '', canvas: null};
        if (this.hintEl) {
          this.hintEl.innerHTML = spin ? '<span>360° Turntable · Drag to spin</span>' : '<span>Studio View</span>';
        }
        this._draw();
      } else if (this.hintEl) {
        this.hintEl.innerHTML = '<span>Mod Shop Studio</span>';
      }
    }

    _renderStatsHud() {
      if (!this.statsEl) return;
      const meta = this.vehMeta;
      const st = this.state || {};
      const chips = [];
      if (st.ownerLabel && st.ownerLabel !== 'Shared') chips.push(`<span class="vc-cs-chip is-owner">${esc(st.ownerLabel)}</span>`);
      if (st.paintHex) chips.push(`<span class="vc-cs-chip"><i style="background:${esc(st.paintHex)}"></i>${esc(st.paintName || 'Custom Paint')}</span>`);
      if (this.underglow) chips.push(`<span class="vc-cs-chip"><i style="background:${esc(this.underglow)}"></i>Underglow</span>`);
      if (this.police?.on) chips.push(`<span class="vc-cs-chip"><i style="background:linear-gradient(135deg,#ff2020 50%,#2055ff 50%)"></i>Police Lights</span>`);
      if (this.headlights) chips.push(`<span class="vc-cs-chip"><i style="background:${esc(this.headlights)}"></i>Headlights</span>`);
      if (this.flame) chips.push(`<span class="vc-cs-chip"><i style="background:${esc(this.flame)}"></i>Exhaust Flame</span>`);
      if (st.modSummary?.length) {
        for (const m of st.modSummary.slice(0, 3)) chips.push(`<span class="vc-cs-chip">${esc(m)}</span>`);
      }

      const stats = meta?.stats;
      let barsHtml = '';
      if (stats && (stats.speed || stats.accel || stats.handling)) {
        const bar = (lbl, val) => {
          const pct = Math.max(8, Math.min(100, Math.round((Number(val) || 0) * 1.9)));
          return `<div class="vc-cs-srow"><span>${lbl}</span><div class="vc-cs-sbar"><i style="width:${pct}%"></i></div><b>${Math.round(val)}</b></div>`;
        };
        barsHtml = `<div class="vc-cs-sbox">
          ${bar('Speed', stats.speed || 0)}
          ${bar('Accel', stats.accel || 0)}
          ${bar('Brakes', stats.brakes || 0)}
          ${bar('Handling', stats.handling || 0)}
        </div>`;
      }

      if (!barsHtml && !chips.length) {
        this.statsEl.hidden = true;
        return;
      }
      this.statsEl.hidden = false;
      this.statsEl.innerHTML = `${barsHtml}${chips.length ? `<div class="vc-cs-chips">${chips.join('')}</div>` : ''}`;
    }

    _startLoop() {
      const step = now => {
        if (this.disposed) return;
        const dt = this.lastTick ? Math.min(0.05, (now - this.lastTick) / 1000) : 0.016;
        this.lastTick = now;
        let dirty = false;

        if (this.spin && !this.dragging && this.spinImg) {
          this.frame = (this.frame + dt * 3.8) % SPIN_FRAMES;
          this._syncAngleChips();
          dirty = true;
        } else if (!this.dragging && Math.abs(this.velocity) > 0.008) {
          this.frame += this.velocity;
          this.velocity *= 0.89;
          this._syncAngleChips();
          dirty = true;
        }
        const reduced = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
        if (this.police?.on && !reduced && this.police.pattern !== 'steady' && document.visibilityState !== 'hidden') {
          const ph = Math.floor((now - this._sirenT0) / 160) % 4 < 2 ? 0 : 1;
          if (ph !== this._sirenPhase) {
            this._sirenPhase = ph;
            dirty = true;
          }
        }
        if (dirty) this._draw();
        this.rafId = requestAnimationFrame(step);
      };
      this.rafId = requestAnimationFrame(step);
    }

    _makeSilhouette(src, sx, sy, sw, sh, dw, dh, fillColor, cacheProp, key) {
      if (this[cacheProp].key === key && this[cacheProp].canvas) {
        return this[cacheProp].canvas;
      }
      const w = Math.max(32, Math.round(dw * 0.55));
      const h = Math.max(18, Math.round(dh * 0.55));
      const cv = document.createElement('canvas');
      cv.width = w;
      cv.height = h;
      const c = cv.getContext('2d');
      c.drawImage(src, sx, sy, sw, sh, 0, 0, w, h);
      c.globalCompositeOperation = 'source-in';
      c.fillStyle = fillColor;
      c.fillRect(0, 0, w, h);
      this[cacheProp] = {key, canvas: cv};
      return cv;
    }

    _drawTo(ctx, W, H, opts = {}) {
      const sc = this._currentScene();
      const L = sc.lighting || {};
      const st = this.state || {};
      const isNight = this.lightMode === 'room';

      // 1. Background
      ctx.save();
      const bgGrad = ctx.createLinearGradient(0, 0, 0, H);
      bgGrad.addColorStop(0, '#090d1b');
      bgGrad.addColorStop(0.6, '#101528');
      bgGrad.addColorStop(1, '#070912');
      ctx.fillStyle = bgGrad;
      ctx.fillRect(0, 0, W, H);

      if (this.bgImg) {
        const px = opts.snapshot ? 0 : -this.parallaxX * W * 0.010;
        const py = opts.snapshot ? 0 : -this.parallaxY * H * 0.006;
        drawCover(ctx, this.bgImg, W, H, px, py, 1.04);
      }

      // Ambient tint / Night dim
      if (L.ambientTint) {
        ctx.fillStyle = L.ambientTint;
        ctx.fillRect(0, 0, W, H);
      }
      if (isNight) {
        ctx.fillStyle = 'rgba(5, 8, 22, 0.44)';
        ctx.fillRect(0, 0, W, H);
      }

      // Subtle top & bottom framing vignette (kept light so garage floor texture stays crisp)
      const vigTop = ctx.createLinearGradient(0, 0, 0, H * 0.28);
      vigTop.addColorStop(0, 'rgba(6, 9, 20, 0.58)');
      vigTop.addColorStop(1, 'rgba(6, 9, 20, 0)');
      ctx.fillStyle = vigTop;
      ctx.fillRect(0, 0, W, H * 0.28);

      const vigBot = ctx.createLinearGradient(0, H * 0.78, 0, H);
      vigBot.addColorStop(0, 'rgba(6, 9, 20, 0)');
      vigBot.addColorStop(1, 'rgba(6, 9, 20, 0.62)');
      ctx.fillStyle = vigBot;
      ctx.fillRect(0, H * 0.78, W, H * 0.22);

      // 2. Grounding geometry (matched to 30° downward vehicle camera perspective)
      const stanceDrop = Math.max(-12, Math.min(12, Number(st.stanceDrop || 0)));
      // Negative suspension = lowered (sits tighter on floor), positive = lifted
      const suspPx = stanceDrop * (H * 0.0026);
      const zoom = opts.snapshot ? 1.02 : this.zoom;
      const floorBottom = H * (L.floorY || 0.94) - suspPx;
      const shAlpha = Math.max(0.45, Math.min(0.92, (L.shadowAlpha || 0.84) - stanceDrop * 0.012));

      // 3. Draw Vehicle + Silhouette-Derived Floor Cast Shadow & Underglow
      const useSpin = !!this.spinImg;
      const srcImg = useSpin ? this.spinImg : (this.stillImg || this.fallbackImg);
      if (srcImg && srcImg.naturalWidth > 0) {
        let sx = 0, sy = 0, sw = srcImg.naturalWidth, sh = srcImg.naturalHeight;
        let fIdx = 0;
        if (useSpin) {
          const fw = Math.round(srcImg.naturalWidth / SPIN_FRAMES);
          fIdx = ((Math.round(this.frame) % SPIN_FRAMES) + SPIN_FRAMES) % SPIN_FRAMES;
          sx = fIdx * fw;
          sw = fw;
        }

        const scaleBase = (L.carScale || 0.88) * zoom;
        const maxW = W * scaleBase;
        const maxH = H * (scaleBase * 0.96);
        const ratio = sw / sh;
        let dw = maxW, dh = dw / ratio;
        if (dh > maxH) {
          dh = maxH;
          dw = dh * ratio;
        }
        const dx = (W - dw) / 2;
        const dy = floorBottom - dh;
        const frameTag = `${st.carId}|${useSpin ? fIdx : 'still'}|${Math.round(dw)}x${Math.round(dh)}`;

        // Paint & tint offscreen shader cache
        const paintHex = st.paintHex || '';
        const tintLv = Number(st.tint || 0);
        const finishStyle = st.finishStyle || 'metallic';
        let drawSource = srcImg;
        let drawSx = sx, drawSy = sy, drawSw = sw, drawSh = sh;

        if (paintHex || tintLv > 0) {
          const pKey = `${frameTag}|${paintHex}|${tintLv}|${finishStyle}`;
          if (this.paintedCache.key !== pKey) {
            this.paintedCache = {
              key: pKey,
              canvas: renderPaintedVehicle(srcImg, sx, sy, sw, sh, dw, dh, paintHex, tintLv, finishStyle),
            };
          }
          if (this.paintedCache.canvas) {
            drawSource = this.paintedCache.canvas;
            drawSx = 0; drawSy = 0;
            drawSw = drawSource.width;
            drawSh = drawSource.height;
          }
        }

        // Neon underglow silhouette pool directly under chassis & tires (tracks all 16 spin angles)
        const ugRgb = parseHex(this.underglow);
        if (this.underglow && ugRgb) {
          const glowSil = this._makeSilhouette(srcImg, sx, sy, sw, sh, dw, dh, this.underglow, 'glowCache', `${frameTag}|${this.underglow}`);
          ctx.save();
          ctx.globalCompositeOperation = 'screen';
          ctx.globalAlpha = isNight ? 0.68 : 0.50;
          ctx.filter = `blur(${Math.max(12, Math.round(W * 0.022))}px)`;
          ctx.translate(dx + dw * 0.5, dy + dh);
          ctx.scale(1.06, 0.84);
          ctx.drawImage(glowSil, -dw * 0.5, -dh + dh * 0.06, dw, dh);
          ctx.restore();
        }

        // True silhouette-derived floor cast shadow (dual-layer on GPU, single fast pass on No-GPU)
        const noGpu = !!(window.SGQuality3D?.resolveEngine && !window.SGQuality3D.resolveEngine().hw?.is3d);
        const blkSil = this._makeSilhouette(srcImg, sx, sy, sw, sh, dw, dh, '#000000', 'shadowCache', frameTag);
        if (!noGpu) {
          // Layer A: Wide soft ambient floor shadow (GPU-accelerated)
          ctx.save();
          ctx.globalAlpha = shAlpha * 0.56;
          ctx.filter = `blur(${Math.max(10, Math.round(W * 0.016))}px)`;
          ctx.translate(dx + dw * 0.5 + dw * 0.012, dy + dh + dh * 0.062);
          ctx.scale(1.03, 0.82);
          ctx.drawImage(blkSil, -dw * 0.5, -dh, dw, dh);
          ctx.restore();
        }

        // Layer B: Tight dark contact AO shadow right beneath tires & side skirts
        ctx.save();
        ctx.globalAlpha = shAlpha * (noGpu ? 0.86 : 0.92);
        ctx.filter = `blur(${Math.max(4, Math.round(W * (noGpu ? 0.008 : 0.0055)))}px)`;
        ctx.translate(dx + dw * 0.5 + dw * 0.005, dy + dh + dh * 0.036);
        ctx.scale(0.985, 0.84);
        ctx.drawImage(blkSil, -dw * 0.5, -dh, dw, dh);
        ctx.restore();

        // Main Hero Car (subtle luminance match for dark garages; no roof/wing halo shadow)
        ctx.save();
        if (L.theme === 'dark' || isNight) {
          ctx.filter = isNight ? 'brightness(0.86) contrast(1.08)' : 'brightness(0.94) contrast(1.05)';
        }
        ctx.drawImage(drawSource, drawSx, drawSy, drawSw, drawSh, dx, dy, dw, dh);
        ctx.restore();

        // 3b. No-GPU 2D Add-On Pack Lighting & Police Emergency Overlays (work at 60 FPS with 0 VRAM!)
        const drawBloom = (bx, by, br, hex, alpha = 0.85) => {
          const rgb = parseHex(hex);
          if (!rgb) return;
          ctx.save();
          ctx.globalCompositeOperation = 'screen';
          const grad = ctx.createRadialGradient(bx, by, br * 0.06, bx, by, br);
          grad.addColorStop(0, `rgba(255,255,255,${Math.min(1, alpha * 1.05)})`);
          grad.addColorStop(0.28, `rgba(${rgb.r},${rgb.g},${rgb.b},${alpha})`);
          grad.addColorStop(0.65, `rgba(${rgb.r},${rgb.g},${rgb.b},${alpha * 0.32})`);
          grad.addColorStop(1, `rgba(${rgb.r},${rgb.g},${rgb.b},0)`);
          ctx.fillStyle = grad;
          ctx.beginPath();
          ctx.arc(bx, by, br, 0, Math.PI * 2);
          ctx.fill();
          ctx.restore();
        };

        const fAng = useSpin ? (fIdx / SPIN_FRAMES) * Math.PI * 2 : 0;
        const frontFacing = Math.cos(fAng - 0.35) > -0.35;
        const rearFacing = Math.cos(fAng - 0.35) < 0.35;

        if (this.headlights && frontFacing) {
          drawBloom(dx + dw * 0.30, dy + dh * 0.67, dw * 0.11, this.headlights, isNight ? 0.92 : 0.72);
          drawBloom(dx + dw * 0.56, dy + dh * 0.72, dw * 0.13, this.headlights, isNight ? 0.96 : 0.76);
          const hRgb = parseHex(this.headlights);
          if (hRgb) {
            ctx.save();
            ctx.globalCompositeOperation = 'screen';
            const fpool = ctx.createRadialGradient(dx + dw * 0.36, dy + dh * 1.01, dw * 0.02, dx + dw * 0.36, dy + dh * 1.01, dw * 0.28);
            fpool.addColorStop(0, `rgba(${hRgb.r},${hRgb.g},${hRgb.b},${isNight ? 0.42 : 0.24})`);
            fpool.addColorStop(1, `rgba(${hRgb.r},${hRgb.g},${hRgb.b},0)`);
            ctx.fillStyle = fpool;
            ctx.beginPath();
            ctx.ellipse(dx + dw * 0.36, dy + dh * 1.01, dw * 0.28, dh * 0.12, 0, 0, Math.PI * 2);
            ctx.fill();
            ctx.restore();
          }
        }

        if (this.flame) {
          const exX = rearFacing ? (dx + dw * 0.52) : (dx + dw * 0.80);
          const exY = rearFacing ? (dy + dh * 0.72) : (dy + dh * 0.56);
          drawBloom(exX, exY, dw * 0.11, this.flame, 0.88);
          drawBloom(exX + dw * 0.04, exY + dh * 0.02, dw * 0.075, this.flame, 0.78);
        }

        if (this.police?.on) {
          const patObj = POLICE_PATTERNS.find(p => p.id === this.police.pattern) || POLICE_PATTERNS[0];
          const [colL, colR, colC] = patObj.colors;
          const reduced = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
          const steady = reduced || this.police.pattern === 'steady' || opts.snapshot;
          const ph = this._sirenPhase || 0;
          const leftOn = steady || ph === 0;
          const rightOn = steady || ph === 1;

          if (leftOn) drawBloom(dx + dw * 0.22, dy + dh * 0.92, dw * 0.32, colL, isNight ? 0.50 : 0.30);
          if (rightOn) drawBloom(dx + dw * 0.76, dy + dh * 0.74, dw * 0.30, colR, isNight ? 0.50 : 0.30);

          if (this.police.bar !== 'none') {
            const isVisor = this.police.bar === 'visor_undercover';
            const barCx = dx + dw * (isVisor ? 0.45 : 0.49);
            const barCy = dy + dh * (isVisor ? 0.37 : 0.25);
            const barW = dw * (isVisor ? 0.18 : 0.23);
            const barH = Math.max(5, dh * (this.police.bar === 'classic_beacon' ? 0.042 : 0.028));

            if (!isVisor) {
              ctx.save();
              ctx.translate(barCx, barCy);
              ctx.rotate(-0.10);
              ctx.fillStyle = 'rgba(14, 18, 28, 0.92)';
              roundRectPath(ctx, -barW * 0.5, -barH * 0.5, barW, barH, barH * 0.45);
              ctx.fill();
              ctx.strokeStyle = 'rgba(255, 255, 255, 0.22)';
              ctx.lineWidth = 1;
              ctx.stroke();
              ctx.fillStyle = leftOn ? colL : 'rgba(120, 20, 28, 0.45)';
              roundRectPath(ctx, -barW * 0.47, -barH * 0.38, barW * 0.41, barH * 0.76, 3);
              ctx.fill();
              ctx.fillStyle = rightOn ? colR : 'rgba(20, 45, 130, 0.45)';
              roundRectPath(ctx, barW * 0.06, -barH * 0.38, barW * 0.41, barH * 0.76, 3);
              ctx.fill();
              ctx.restore();
            }

            if (leftOn) drawBloom(barCx - barW * 0.30, barCy + barH * 0.1, dw * (isVisor ? 0.11 : 0.16), colL, isNight ? 0.96 : 0.85);
            if (rightOn) drawBloom(barCx + barW * 0.30, barCy - barH * 0.2, dw * (isVisor ? 0.11 : 0.16), colR, isNight ? 0.96 : 0.85);
            if (steady || (leftOn && rightOn)) drawBloom(barCx, barCy, dw * 0.07, colC, 0.55);
          }

          if (frontFacing && (this.police.pushbar || this.police.bar === 'visor_undercover')) {
            if (leftOn) drawBloom(dx + dw * 0.35, dy + dh * 0.72, dw * 0.075, colL, 0.88);
            if (rightOn) drawBloom(dx + dw * 0.49, dy + dh * 0.75, dw * 0.075, colR, 0.88);
          }
          if (frontFacing && this.police.wigwag) {
            if (rightOn) drawBloom(dx + dw * 0.29, dy + dh * 0.67, dw * 0.11, '#ffffff', 0.92);
            if (leftOn) drawBloom(dx + dw * 0.57, dy + dh * 0.72, dw * 0.12, '#ffffff', 0.94);
          }
          if (this.police.spotlights) {
            drawBloom(dx + dw * 0.36, dy + dh * 0.38, dw * 0.065, '#e8f4ff', 0.76);
          }
        }
      } else {
        // Loading shimmer placeholder
        ctx.fillStyle = 'rgba(255,255,255,0.65)';
        ctx.font = `600 ${Math.round(H * 0.032)}px Onest, system-ui, sans-serif`;
        ctx.textAlign = 'center';
        ctx.fillText('Loading Mod Shop render…', W * 0.5, H * 0.54);
      }

      // 4. Snapshot-only clean magazine badge (vehicle title + plate + vicecustom.net stamp)
      if (opts.snapshot) {
        const pad = Math.round(W * 0.032);
        ctx.save();
        ctx.fillStyle = 'rgba(9, 13, 28, 0.72)';
        roundRectPath(ctx, pad, H - pad - 54, Math.min(W * 0.54, 420), 54, 12);
        ctx.fill();
        ctx.strokeStyle = 'rgba(255,255,255,0.16)';
        ctx.lineWidth = 1;
        ctx.stroke();

        ctx.fillStyle = '#ffffff';
        ctx.font = '700 20px Archivo, Onest, system-ui, sans-serif';
        ctx.textAlign = 'left';
        ctx.fillText(String(st.label || 'Custom Vehicle').slice(0, 32), pad + 16, H - pad - 28);

        ctx.fillStyle = 'rgba(226, 232, 240, 0.78)';
        ctx.font = '500 12px Onest, system-ui, sans-serif';
        const sub = [sc.name, st.plate ? `PLATE: ${st.plate}` : '', st.ownerLabel && st.ownerLabel !== 'Shared' ? st.ownerLabel : ''].filter(Boolean).join(' · ');
        ctx.fillText(sub.slice(0, 56), pad + 16, H - pad - 10);

        ctx.fillStyle = 'rgba(255, 255, 255, 0.70)';
        ctx.font = '700 12px Archivo, Onest, system-ui, sans-serif';
        ctx.textAlign = 'right';
        ctx.fillText('VICECUSTOM.NET', W - pad, H - pad - 12);
        ctx.restore();
      }
      ctx.restore();
    }

    _draw() {
      if (this.disposed || !this.ctx) return;
      this._drawTo(this.ctx, this.canvas.width, this.canvas.height, {snapshot: false});
    }

    captureSnapshot(width = 960, height = 540) {
      const off = document.createElement('canvas');
      off.width = width;
      off.height = height;
      const ctx = off.getContext('2d');
      this._drawTo(ctx, width, height, {snapshot: true});
      try {
        let data = off.toDataURL('image/webp', 0.86);
        if (!data.startsWith('data:image/webp') || data.length > 360000) {
          data = off.toDataURL('image/jpeg', 0.84);
        }
        return data.length <= 390000 ? data : off.toDataURL('image/jpeg', 0.72);
      } catch {
        return '';
      }
    }

    dispose() {
      this.disposed = true;
      this._syncSirenAudio('off');
      if (this._sirenAudio?.ac) { this._sirenAudio.ac.close().catch(() => {}); this._sirenAudio.ac = null; }
      cancelAnimationFrame(this.rafId);
      this._ro?.disconnect();
      this.root?.remove();
    }
  }

  // =========================================================================
  // 2. VCOutfitStudio — Interactive Boutique Wardrobe & Avatar Stage
  // =========================================================================
  class VCOutfitStudio {
    constructor(hostEl, callbacks = {}) {
      this.host = hostEl;
      this.cb = callbacks;
      this.manifest = FALLBACK_MANIFEST;
      this.sceneId = lsGet(BOUTIQUE_SCENE_KEY, 'boutique_luxury');
      this.lightMode = 'studio';
      this.studioRig = 'studio';
      this.state = null;
      this.inspectId = '';       // garment id currently inspected in 360° turntable overlay
      this.inspectFrame = 1;
      this.inspectSpinImg = null;
      this.inspectDragging = false;
      this.inspectStartX = 0;
      this.inspectStartFrame = 1;
      this.bgImg = null;
      this.disposed = false;

      this._buildDom();
      this._bindEvents();
      this._initData();
    }

    _buildDom() {
      this.root = document.createElement('div');
      this.root.className = 'vc-outfitstudio';
      this.root.innerHTML = `
        <div class="vc-os-stage">
          <div class="vc-os-bg" data-os-bg></div>
          <div class="vc-os-rig" data-os-rig aria-hidden="true"></div>
          <div class="vc-os-vignette"></div>
          <div class="vc-os-layout">
            <div class="vc-os-rack vc-os-rack--left" data-os-left></div>
            <div class="vc-os-hero" data-os-hero></div>
            <div class="vc-os-rack vc-os-rack--right" data-os-right></div>
          </div>
          <div class="vc-os-inspector" data-os-inspector hidden>
            <div class="vc-os-insp-head">
              <strong data-os-insp-name></strong>
              <span data-os-insp-sub>Drag to rotate 360°</span>
              <button type="button" class="vc-os-insp-close" data-os-act="close-insp" aria-label="Close">×</button>
            </div>
            <canvas class="vc-os-insp-cv" width="440" height="248"></canvas>
            <div class="vc-os-insp-acts">
              <button type="button" class="btn small quiet" data-os-act="spin-step" data-dir="-1">⟲</button>
              <button type="button" class="btn small quiet" data-os-act="spin-step" data-dir="1">⟳</button>
              <button type="button" class="btn small danger" data-os-act="remove-insp" data-os-insp-rm>Take off</button>
            </div>
          </div>
          ${window.VCStreamer ? window.VCStreamer.shieldHtml('Character is missing top or bottom outerwear and is blurred by Streamer Mode.') : ''}
        </div>
        <div class="vc-os-scenes" data-os-scenes role="group" aria-label="Boutique store backdrop"></div>
      `;
      this.bgEl = this.root.querySelector('[data-os-bg]');
      this.rigEl = this.root.querySelector('[data-os-rig]');
      this.leftEl = this.root.querySelector('[data-os-left]');
      this.heroEl = this.root.querySelector('[data-os-hero]');
      this.rightEl = this.root.querySelector('[data-os-right]');
      this.scenesEl = this.root.querySelector('[data-os-scenes]');
      this.inspEl = this.root.querySelector('[data-os-inspector]');
      this.inspCv = this.root.querySelector('.vc-os-insp-cv');
      this.inspCtx = this.inspCv.getContext('2d');
      this.host.innerHTML = '';
      this.host.appendChild(this.root);
    }

    async _initData() {
      const mf = await loadManifest();
      if (this.disposed) return;
      this.manifest = mf || FALLBACK_MANIFEST;
      this._renderSceneBar();
      await this._applyScene();
    }

    _scenesList() {
      return [...(this.manifest?.boutiques || []), PLAIN_BOUTIQUE];
    }

    _currentScene() {
      const list = this._scenesList();
      return list.find(s => s.id === this.sceneId) || list[0] || PLAIN_BOUTIQUE;
    }

    _renderSceneBar() {
      if (!this.scenesEl) return;
      const list = this._scenesList();
      this.scenesEl.innerHTML = list.map(sc => `
        <button type="button" class="vc-os-scbtn${sc.id === this.sceneId ? ' is-on' : ''}" data-os-scene="${esc(sc.id)}" title="${esc(sc.name + (sc.tagline ? ' — ' + sc.tagline : ''))}">
          ${sc.thumbUrl ? `<img src="${esc(sc.thumbUrl)}" alt="" loading="lazy" decoding="async">` : `<span class="vc-cs-scplain"></span>`}
          <span>${esc(sc.name.replace(/\s+(Boutique|Closet|Store|Lounge|Studio)$/i, ''))}</span>
        </button>
      `).join('');
    }

    async _applyScene() {
      const sc = this._currentScene();
      if (this.bgEl) {
        this.bgEl.style.backgroundImage = sc.url ? `url("${sc.url}")` : 'none';
        this.root.dataset.osTheme = sc.lighting?.theme || 'dark';
      }
      this.bgImg = sc.url ? await loadImg(sc.url) : null;
    }

    setScene(sceneId) {
      if (!sceneId) return;
      this.sceneId = sceneId;
      lsSet(BOUTIQUE_SCENE_KEY, sceneId);
      this._renderSceneBar();
      this._applyScene();
      this.cb.onSceneChange?.(sceneId);
    }

    setLightMode(mode) {
      this.lightMode = mode === 'room' ? 'room' : 'studio';
      this.root.classList.toggle('is-dim', this.lightMode === 'room');
    }

    _bindEvents() {
      this.root.addEventListener('click', e => {
        const scBtn = e.target.closest('[data-os-scene]');
        if (scBtn) {
          e.stopPropagation();
          this.setScene(scBtn.dataset.osScene);
          return;
        }
        const tile = e.target.closest('[data-os-item]');
        if (tile) {
          const rm = e.target.closest('[data-os-rm]');
          if (rm) {
            e.stopPropagation();
            this.cb.onRemoveItem?.(tile.dataset.osItem);
            return;
          }
          e.stopPropagation();
          this._openInspector(tile.dataset.osItem);
          return;
        }
        const act = e.target.closest('[data-os-act]');
        if (act) {
          e.stopPropagation();
          const a = act.dataset.osAct;
          if (a === 'close-insp') this._closeInspector();
          else if (a === 'spin-step') {
            this.inspectFrame = ((this.inspectFrame + Number(act.dataset.dir || 1)) % SPIN_FRAMES + SPIN_FRAMES) % SPIN_FRAMES;
            this._drawInspector();
          } else if (a === 'remove-insp' && this.inspectId) {
            const id = this.inspectId;
            this._closeInspector();
            this.cb.onRemoveItem?.(id);
          }
        }
      });

      this.inspCv.addEventListener('pointerdown', e => {
        this.inspectDragging = true;
        this.inspectStartX = e.clientX;
        this.inspectStartFrame = this.inspectFrame;
        this.inspCv.setPointerCapture?.(e.pointerId);
      });
      this.inspCv.addEventListener('pointermove', e => {
        if (!this.inspectDragging) return;
        const dx = e.clientX - this.inspectStartX;
        this.inspectFrame = this.inspectStartFrame - dx / 18;
        this._drawInspector();
      });
      const end = () => { this.inspectDragging = false; };
      this.inspCv.addEventListener('pointerup', end);
      this.inspCv.addEventListener('pointercancel', end);
    }

    async _openInspector(itemId) {
      const items = this.state?.items || [];
      const it = items.find(x => x.id === itemId);
      if (!it) return;
      this.inspectId = itemId;
      this.inspectFrame = 1;
      this.inspectSpinImg = null;
      this.root.querySelector('[data-os-insp-name]').textContent = it.name || 'Garment';
      const rmBtn = this.root.querySelector('[data-os-insp-rm]');
      if (rmBtn) rmBtn.hidden = !this.state?.editable;
      this.inspEl.hidden = false;

      const spinUrl = proxySpinClothUrl(it.imgUrl);
      const stillUrl = proxyFullClothUrl(it.imgUrl);
      const [spin, still] = await Promise.all([
        spinUrl ? loadImg(spinUrl) : Promise.resolve(null),
        stillUrl ? loadImg(stillUrl) : Promise.resolve(null),
      ]);
      if (this.inspectId !== itemId || this.disposed) return;
      this.inspectSpinImg = spin || still;
      this.inspectIsSpin = !!spin;
      this.root.querySelector('[data-os-insp-sub]').textContent = spin
        ? `${it.cat || 'Garment'} · 360° Turntable (drag to spin)`
        : `${it.cat || 'Garment'} · High-res render`;
      this._drawInspector();
    }

    _closeInspector() {
      this.inspectId = '';
      this.inspectSpinImg = null;
      if (this.inspEl) this.inspEl.hidden = true;
    }

    _drawInspector() {
      const ctx = this.inspCtx;
      const W = this.inspCv.width, H = this.inspCv.height;
      ctx.clearRect(0, 0, W, H);
      const g = ctx.createRadialGradient(W / 2, H / 2, 16, W / 2, H / 2, W * 0.56);
      g.addColorStop(0, 'rgba(255,255,255,0.10)');
      g.addColorStop(1, 'rgba(6,9,20,0.65)');
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, W, H);

      const im = this.inspectSpinImg;
      if (!im || !im.naturalWidth) return;
      let sx = 0, sy = 0, sw = im.naturalWidth, sh = im.naturalHeight;
      if (this.inspectIsSpin) {
        const fw = Math.round(im.naturalWidth / SPIN_FRAMES);
        const f = ((Math.round(this.inspectFrame) % SPIN_FRAMES) + SPIN_FRAMES) % SPIN_FRAMES;
        sx = f * fw;
        sw = fw;
      }
      const r = Math.min((W * 0.86) / sw, (H * 0.88) / sh);
      const dw = sw * r, dh = sh * r;
      ctx.drawImage(im, sx, sy, sw, sh, (W - dw) / 2, (H - dh) / 2, dw, dh);
    }

    update(st) {
      this.state = st || {};
      const who = this.state.who === 'jason' ? 'jason' : 'lucia';
      const whoLabel = who === 'jason' ? 'Jason' : 'Lucia';
      const items = Array.isArray(this.state.items) ? this.state.items : [];
      const editable = !!this.state.editable;
      const npc = this.state.npcLook || null;
      const portrait = this.state.portraitUrl || (who === 'jason' ? 'art/jason-portrait-1200.webp' : 'art/lucia-portrait-1200.webp');

      // Streamer Mode nude shield check
      if (window.VCStreamer) {
        this.root.dataset.vcNude = this.state.isNude ? '1' : '0';
      }

      // Split equipped pieces evenly onto left & right boutique glass racks (up to 4 per side visible + badge for overflow)
      const leftItems = [];
      const rightItems = [];
      items.slice(0, 8).forEach((it, idx) => (idx % 2 === 0 ? leftItems : rightItems).push(it));

      const renderTile = it => {
        const src = proxyRenderUrl(it.imgUrl);
        return `<div class="vc-os-tile${it.lit ? ' is-lit' : ''}" data-os-item="${esc(it.id)}" title="${esc((it.name || 'Garment') + ' — Click for 360° spin')}">
          <div class="vc-os-tile-pic">
            ${src ? `<img src="${esc(src)}" alt="" loading="lazy" decoding="async">` : `<span class="vc-os-tile-fb">${esc((it.cat || 'Item').slice(0, 3))}</span>`}
          </div>
          <div class="vc-os-tile-meta">
            <span class="vc-os-tile-nm">${esc(it.name || 'Garment')}</span>
            <small>${esc(it.cat || '')}</small>
          </div>
          ${editable ? `<button type="button" class="vc-os-tile-rm" data-os-rm="${esc(it.id)}" title="Take off" aria-label="Take off ${esc(it.name || '')}">×</button>` : ''}
        </div>`;
      };

      this.leftEl.innerHTML = leftItems.map(renderTile).join('');
      this.rightEl.innerHTML = rightItems.map(renderTile).join('');

      const badges = [];
      if (npc?.name) badges.push(`<span class="vc-os-pill is-npc">NPC: ${esc(npc.name)}</span>`);
      if (npc?.skin && npc.skin !== 'auto') badges.push(`<span class="vc-os-pill">Skin: ${esc(npc.skin)}</span>`);
      if (this.state.sliderCount > 0) badges.push(`<span class="vc-os-pill">${this.state.sliderCount} Body Sliders</span>`);
      badges.push(`<span class="vc-os-pill is-cnt">${items.length} ${items.length === 1 ? 'piece' : 'pieces'}</span>`);
      if (items.length > 8) badges.push(`<span class="vc-os-pill">+${items.length - 8} more</span>`);

      this.heroEl.innerHTML = `
        <div class="vc-os-hero-frame is-${who}">
          <img class="vc-os-hero-img" src="${esc(portrait)}" alt="${esc(npc?.name || whoLabel)}" decoding="async">
          <div class="vc-os-hero-cap">
            <span class="vc-os-hero-eyebrow">${esc(this.state.title || `${whoLabel} Outfit`)}</span>
            <strong>${esc(npc?.name || whoLabel)}</strong>
            <div class="vc-os-pills">${badges.join('')}</div>
          </div>
        </div>
      `;
    }

    async captureSnapshot(width = 960, height = 540) {
      const st = this.state || {};
      const who = st.who === 'jason' ? 'jason' : 'lucia';
      const sc = this._currentScene();
      const items = (st.items || []).slice(0, 6);
      const portraitUrl = st.portraitUrl || (who === 'jason' ? 'art/jason-portrait-1200.webp' : 'art/lucia-portrait-1200.webp');

      const [bg, heroIm, ...pieceIms] = await Promise.all([
        sc.url ? loadImg(sc.url) : Promise.resolve(null),
        loadImg(portraitUrl),
        ...items.map(it => loadImg(proxyRenderUrl(it.imgUrl))),
      ]);

      const off = document.createElement('canvas');
      off.width = width;
      off.height = height;
      const ctx = off.getContext('2d');

      // 1. Boutique backdrop
      const grad = ctx.createLinearGradient(0, 0, 0, height);
      grad.addColorStop(0, '#120d22');
      grad.addColorStop(1, '#080b18');
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, width, height);
      if (bg) drawCover(ctx, bg, width, height, 0, 0, 1.04);

      ctx.fillStyle = 'rgba(7, 10, 22, 0.34)';
      ctx.fillRect(0, 0, width, height);

      // Soft bottom readability gradient
      const botG = ctx.createLinearGradient(0, height * 0.62, 0, height);
      botG.addColorStop(0, 'rgba(6, 9, 20, 0)');
      botG.addColorStop(1, 'rgba(6, 9, 20, 0.84)');
      ctx.fillStyle = botG;
      ctx.fillRect(0, height * 0.62, width, height * 0.38);

      // 2. Center Character / Avatar Hero Card
      const cardW = 280, cardH = 420;
      const cardX = (width - cardW) / 2, cardY = 34;
      ctx.save();
      roundRectPath(ctx, cardX, cardY, cardW, cardH, 20);
      ctx.fillStyle = 'rgba(10, 14, 30, 0.66)';
      ctx.fill();
      ctx.clip();
      if (heroIm) {
        const r = Math.max(cardW / heroIm.naturalWidth, cardH / heroIm.naturalHeight);
        const dw = heroIm.naturalWidth * r, dh = heroIm.naturalHeight * r;
        ctx.drawImage(heroIm, cardX + (cardW - dw) / 2, cardY + (cardH - dh) * 0.12, dw, dh);
      }
      const hFade = ctx.createLinearGradient(0, cardY + cardH * 0.58, 0, cardY + cardH);
      hFade.addColorStop(0, 'rgba(8, 11, 24, 0)');
      hFade.addColorStop(1, 'rgba(8, 11, 24, 0.90)');
      ctx.fillStyle = hFade;
      ctx.fillRect(cardX, cardY + cardH * 0.58, cardW, cardH * 0.42);
      ctx.restore();

      ctx.save();
      roundRectPath(ctx, cardX, cardY, cardW, cardH, 20);
      ctx.strokeStyle = who === 'jason' ? 'rgba(56, 189, 248, 0.65)' : 'rgba(244, 114, 182, 0.65)';
      ctx.lineWidth = 2;
      ctx.stroke();
      ctx.restore();

      // 3. Flanking Boutique Garment Cards (3 left, 3 right)
      const tileW = 266, tileH = 122, gap = 16;
      items.forEach((it, idx) => {
        const isLeft = idx % 2 === 0;
        const row = (idx / 2) | 0;
        const tx = isLeft ? 34 : width - 34 - tileW;
        const ty = 48 + row * (tileH + gap);
        ctx.save();
        roundRectPath(ctx, tx, ty, tileW, tileH, 14);
        ctx.fillStyle = 'rgba(11, 15, 32, 0.78)';
        ctx.fill();
        ctx.strokeStyle = 'rgba(255, 255, 255, 0.16)';
        ctx.lineWidth = 1;
        ctx.stroke();

        const pim = pieceIms[idx];
        if (pim && pim.naturalWidth) {
          const box = 104;
          const r = Math.min(box / pim.naturalWidth, box / pim.naturalHeight);
          const dw = pim.naturalWidth * r, dh = pim.naturalHeight * r;
          ctx.drawImage(pim, tx + 10 + (box - dw) / 2, ty + (tileH - dh) / 2, dw, dh);
        }

        ctx.fillStyle = '#ffffff';
        ctx.font = '700 14px Onest, system-ui, sans-serif';
        ctx.textAlign = 'left';
        ctx.fillText(String(it.name || 'Outfit Piece').slice(0, 18), tx + 122, ty + 54);
        ctx.fillStyle = 'rgba(203, 213, 225, 0.78)';
        ctx.font = '500 12px Onest, system-ui, sans-serif';
        ctx.fillText(String(it.cat || 'Wardrobe').slice(0, 20), tx + 122, ty + 76);
        ctx.restore();
      });

      // 4. Clean Editorial Title Bar
      ctx.save();
      ctx.fillStyle = '#ffffff';
      ctx.font = '700 22px Archivo, Onest, system-ui, sans-serif';
      ctx.textAlign = 'center';
      const titleText = st.npcLook?.name
        ? `${st.npcLook.name} · ${who === 'jason' ? 'Jason' : 'Lucia'}`
        : String(st.title || (who === 'jason' ? 'Jason Outfit' : 'Lucia Outfit'));
      ctx.fillText(titleText.slice(0, 38), width / 2, height - 34);

      ctx.fillStyle = 'rgba(226, 232, 240, 0.78)';
      ctx.font = '500 12px Onest, system-ui, sans-serif';
      ctx.fillText(`${sc.name} · ${(st.items || []).length} pieces · VICECUSTOM.NET`, width / 2, height - 14);
      ctx.restore();

      try {
        let data = off.toDataURL('image/webp', 0.86);
        if (!data.startsWith('data:image/webp') || data.length > 360000) {
          data = off.toDataURL('image/jpeg', 0.84);
        }
        return data.length <= 390000 ? data : off.toDataURL('image/jpeg', 0.72);
      } catch {
        return '';
      }
    }

    setStudioRig(rig = 'studio') {
      this.studioRig = rig || 'studio';
      const r = CHARACTER_RIGS.find(x => x.id === this.studioRig) || CHARACTER_RIGS[0];
      if (this.rigEl) {
        this.rigEl.style.background = r.overlay || '';
      }
      this.root?.style.setProperty('--vc-rig-accent', r.accent || '#60a5fa');
    }

    dispose() {
      this.disposed = true;
      this.root?.remove();
    }
  }

  window.VCStudio = {
    loadManifest,
    loadVehicles,
    loadPacksManifest,
    lookupVehicleMeta,
    proxyRenderUrl,
    isPoliceVehicle,
    CAR_STYLE_PRESETS,
    UNDERGLOW_SWATCHES,
    HEADLIGHT_SWATCHES,
    FLAME_SWATCHES,
    POLICE_BARS,
    POLICE_PATTERNS,
    CHARACTER_RIGS,
    getGarageScene: () => lsGet(GARAGE_SCENE_KEY, 'garage_vice_neon'),
    getBoutiqueScene: () => lsGet(BOUTIQUE_SCENE_KEY, 'boutique_luxury'),
    getUnderglow: () => lsGet(UNDERGLOW_KEY, ''),
    mountCar(hostEl, callbacks) {
      return new VCCarStudio(hostEl, callbacks);
    },
    mountOutfit(hostEl, callbacks) {
      return new VCOutfitStudio(hostEl, callbacks);
    },
  };
})();
