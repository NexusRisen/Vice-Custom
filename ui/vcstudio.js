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
      this.metricsCache = new Map();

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
        if (!this._sirenT0) this._sirenT0 = performance.now();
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
        this.metricsCache.clear();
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
      this.metricsCache.clear();
      this._draw();

      if (spinUrl) {
        const spin = await loadImg(spinUrl);
        if (this.disposed || this.state?.carId !== st.carId) return;
        this.spinImg = spin;
        this.paintedCache = {key: '', canvas: null};
        this.shadowCache = {key: '', canvas: null};
        this.glowCache = {key: '', canvas: null};
        this.metricsCache.clear();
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
          const ph = Math.floor((now - this._sirenT0) / 140) % 4;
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

    // Measure opaque vehicle alpha mask once per (carId, frame) to auto-fit roof lightbars, pushbar,
    // spotlights, antennas, headlights, and exhaust flames onto any car silhouette (supercar -> SUV).
    _measureFrame(src, sx, sy, sw, sh, key) {
      if (this.metricsCache.has(key)) return this.metricsCache.get(key);
      const mw = 160, mh = 90;
      let res = null;
      try {
        const cv = document.createElement('canvas');
        cv.width = mw; cv.height = mh;
        const c = cv.getContext('2d', {willReadFrequently: true});
        c.drawImage(src, sx, sy, sw, sh, 0, 0, mw, mh);
        const data = c.getImageData(0, 0, mw, mh).data;
        let minX = mw, maxX = 0, minY = mh, maxY = 0;
        const colTop = new Float32Array(mw).fill(-1);
        const colBot = new Float32Array(mw).fill(-1);
        for (let x = 0; x < mw; x++) {
          let top = mh, bot = -1;
          for (let y = 0; y < mh; y++) {
            if (data[(y * mw + x) * 4 + 3] >= 120) {
              if (y < top) top = y;
              if (y > bot) bot = y;
            }
          }
          if (bot >= 0) {
            colTop[x] = top / mh;
            colBot[x] = (bot + 1) / mh;
            if (x < minX) minX = x;
            if (x > maxX) maxX = x;
            if (top < minY) minY = top;
            if (bot > maxY) maxY = bot;
          }
        }
        if (maxX > minX && maxY > minY) {
          res = {mw, mh, bx0: minX / mw, bx1: (maxX + 1) / mw, by0: minY / mh, by1: (maxY + 1) / mh, colTop, colBot};
        }
      } catch { res = null; }
      if (this.metricsCache.size > 32) this.metricsCache.clear();
      this.metricsCache.set(key, res);
      return res;
    }

    // Calibrated 3D-to-2D vehicle projector locked to the 16-frame turntable yaw + measured roof/bumper bounds.
    // Local car space: x in [-1, 1] (car right -> car left), y in [0, 1] (ground -> roof), z in [-1, 1] (rear -> front).
    _makeCarProjector(m, fIdx, dx, dy, dw, dh) {
      const theta = ((fIdx - 1.55) / SPIN_FRAMES) * Math.PI * 2;
      const ct = Math.cos(theta), st = Math.sin(theta);
      const pitch = 23.5 * Math.PI / 180;
      const cp = Math.cos(pitch), sp = Math.sin(pitch);
      const hw = 1.0, hl = 2.08, hh = 1.18;

      let ux0 = Infinity, ux1 = -Infinity, uy0 = Infinity;
      for (const cx of [-hw, hw]) {
        for (const cy of [0, hh]) {
          for (const cz of [-hl, hl]) {
            const xc = cx * ct + cz * st;
            const zc = -cx * st + cz * ct;
            const yc = cy * cp - zc * sp;
            const persp = 1 / (1 - zc * 0.075);
            const px = xc * persp, py = -yc * persp;
            if (px < ux0) ux0 = px;
            if (px > ux1) ux1 = px;
            if (py < uy0) uy0 = py;
          }
        }
      }
      const bx0 = dx + (m ? m.bx0 : 0.08) * dw;
      const bx1 = dx + (m ? m.bx1 : 0.92) * dw;
      const by0 = dy + (m ? m.by0 : 0.14) * dh;
      const by1 = dy + (m ? m.by1 : 0.88) * dh;
      const scale = ((bx1 - bx0) / Math.max(0.001, ux1 - ux0)) * 0.94;
      const cxBox = (bx0 + bx1) * 0.5;
      const uxMid = (ux0 + ux1) * 0.5;

      const rawProj = (x, y, z) => {
        const cx = x * hw, cy = y * hh, cz = z * hl;
        const xc = cx * ct + cz * st;
        const zc = -cx * st + cz * ct;
        const yc = cy * cp - zc * sp;
        const persp = 1 / (1 - zc * 0.075);
        return [cxBox + (xc * persp - uxMid) * scale, (-yc * persp - uy0) * scale, zc, persp];
      };

      // Snap roof center directly onto the car's actual top opaque silhouette so bars never float
      const [rx0, ry0Rel] = rawProj(0, 1.0, -0.02);
      let realRoofY = by0;
      if (m) {
        const ci = Math.max(0, Math.min(m.mw - 1, Math.floor(((rx0 - dx) / dw) * m.mw)));
        let bestTop = 1;
        let found = false;
        for (let k = Math.max(0, ci - 5); k <= Math.min(m.mw - 1, ci + 5); k++) {
          if (m.colTop[k] >= 0 && m.colTop[k] < bestTop) { bestTop = m.colTop[k]; found = true; }
        }
        if (found) realRoofY = dy + bestTop * dh;
      }
      const yOffset = realRoofY - ry0Rel;

      const [, gyF] = rawProj(0, 0, 0.88);
      const [, gyR] = rawProj(0, 0, -0.88);
      const projSpan = Math.max(12, (Math.max(gyF, gyR) + yOffset) - realRoofY);
      const realSpan = Math.max(12, (by1 - realRoofY) * 0.96);
      const hRatio = Math.max(0.58, Math.min(1.12, realSpan / projSpan));

      const proj = (x, y, z) => {
        const yAdj = 1.0 - (1.0 - y) * hRatio;
        const [px, pyRel, zc, persp] = rawProj(x, yAdj, z);
        return {x: px, y: pyRel + yOffset, z: zc, s: persp};
      };

      const botAtX = sx => {
        if (!m) return by1;
        const ci = Math.max(0, Math.min(m.mw - 1, Math.floor(((sx - dx) / dw) * m.mw)));
        let best = -1;
        for (let k = Math.max(0, ci - 3); k <= Math.min(m.mw - 1, ci + 3); k++) {
          if (m.colBot[k] > best) best = m.colBot[k];
        }
        return best > 0 ? dy + best * dh : by1;
      };

      return {proj, theta, scale, frontVis: ct > -0.18, rearVis: ct < 0.28, by0, by1, realRoofY, botAtX};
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

        // 3b. Perspective-Accurate 3D-Projected Lighting & Police Emergency Pack (works at 60 FPS on GPU & No-GPU!)
        const drawBloom = (bx, by, br, hex, alpha = 0.85) => {
          const rgb = parseHex(hex);
          if (!rgb || br <= 0.5) return;
          ctx.save();
          ctx.globalCompositeOperation = 'screen';
          const grad = ctx.createRadialGradient(bx, by, br * 0.05, bx, by, br);
          grad.addColorStop(0, `rgba(255,255,255,${Math.min(1, alpha * 1.05)})`);
          grad.addColorStop(0.26, `rgba(${rgb.r},${rgb.g},${rgb.b},${alpha})`);
          grad.addColorStop(0.62, `rgba(${rgb.r},${rgb.g},${rgb.b},${alpha * 0.30})`);
          grad.addColorStop(1, `rgba(${rgb.r},${rgb.g},${rgb.b},0)`);
          ctx.fillStyle = grad;
          ctx.beginPath();
          ctx.arc(bx, by, br, 0, Math.PI * 2);
          ctx.fill();
          ctx.restore();
        };

        const poly = (pts, fill, stroke, lw = 1) => {
          ctx.beginPath();
          pts.forEach((p, i) => (i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y)));
          ctx.closePath();
          if (fill) { ctx.fillStyle = fill; ctx.fill(); }
          if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = lw; ctx.stroke(); }
        };

        const seg = (a, b, stroke, lw) => {
          ctx.beginPath();
          ctx.moveTo(a.x, a.y);
          ctx.lineTo(b.x, b.y);
          ctx.strokeStyle = stroke;
          ctx.lineWidth = lw;
          ctx.lineCap = 'round';
          ctx.stroke();
        };

        const needPack = !!(this.headlights || this.flame || this.police?.on);
        const frameMetrics = needPack ? this._measureFrame(srcImg, sx, sy, sw, sh, `${st.carId}|${useSpin ? fIdx : 'still'}`) : null;
        const P = needPack ? this._makeCarProjector(frameMetrics, useSpin ? fIdx : 0, dx, dy, dw, dh) : null;

        if (this.headlights && P && P.frontVis) {
          const hlL = P.proj(-0.56, 0.25, 0.94);
          const hlR = P.proj(0.56, 0.25, 0.94);
          const hlPool = P.proj(0, 0.0, 1.38);
          if (hlL.z > -0.25) drawBloom(hlL.x, hlL.y, dw * 0.095 * hlL.s, this.headlights, isNight ? 0.94 : 0.74);
          if (hlR.z > -0.25) drawBloom(hlR.x, hlR.y, dw * 0.095 * hlR.s, this.headlights, isNight ? 0.94 : 0.74);
          const hRgb = parseHex(this.headlights);
          if (hRgb) {
            ctx.save();
            ctx.globalCompositeOperation = 'screen';
            const fpool = ctx.createRadialGradient(hlPool.x, hlPool.y, dw * 0.02, hlPool.x, hlPool.y, dw * 0.26);
            fpool.addColorStop(0, `rgba(${hRgb.r},${hRgb.g},${hRgb.b},${isNight ? 0.44 : 0.24})`);
            fpool.addColorStop(1, `rgba(${hRgb.r},${hRgb.g},${hRgb.b},0)`);
            ctx.fillStyle = fpool;
            ctx.beginPath();
            ctx.ellipse(hlPool.x, hlPool.y, dw * 0.26, dh * 0.11, 0, 0, Math.PI * 2);
            ctx.fill();
            ctx.restore();
          }
        }

        if (this.flame && P && P.rearVis) {
          for (const sxE of [-0.28, 0.28]) {
            const e0 = P.proj(sxE, 0.12, -1.03);
            const e1 = P.proj(sxE, 0.12, -1.24);
            if (e0.z > -0.35) {
              drawBloom(e0.x, e0.y, dw * 0.068 * e0.s, this.flame, 0.92);
              drawBloom(e1.x, e1.y, dw * 0.048 * e1.s, this.flame, 0.74);
            }
          }
        }

        if (this.police?.on && P) {
          const patObj = POLICE_PATTERNS.find(p => p.id === this.police.pattern) || POLICE_PATTERNS[0];
          const [colL, colR, colC] = patObj.colors;
          const reduced = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
          const steady = reduced || this.police.pattern === 'steady' || opts.snapshot;
          const ph = this._sirenPhase || 0; // 4-step pattern cycle (0..3)
          const leftOn = steady || ph === 0 || ph === 1;
          const rightOn = steady || ph === 2 || ph === 3;
          const centerOn = steady || ph === 1 || ph === 3;
          const dimL = 'rgba(72, 18, 26, 0.72)';
          const dimR = 'rgba(18, 36, 92, 0.72)';
          const lwScale = Math.max(1, dw / 620);

          // Subtle garage floor & roof bounce reflection from active strobes
          const flPoolL = P.proj(-1.15, 0.0, 0.10);
          const flPoolR = P.proj(1.15, 0.0, 0.10);
          if (leftOn) drawBloom(flPoolL.x, flPoolL.y, dw * 0.28, colL, isNight ? 0.36 : 0.20);
          if (rightOn) drawBloom(flPoolR.x, flPoolR.y, dw * 0.28, colR, isNight ? 0.36 : 0.20);

          // A. Antennas & ALPR (rear roof whip antennas + dual trunk decklid ALPR pods)
          if (this.police.antennas) {
            ctx.save();
            for (const [ax, az, ah] of [[-0.22, -0.34, 0.28], [0.0, -0.38, 0.40], [0.22, -0.34, 0.26]]) {
              const a0 = P.proj(ax, 0.90, az);
              const a1 = P.proj(ax, 0.90 + ah, az);
              ctx.fillStyle = '#141822';
              ctx.beginPath();
              ctx.ellipse(a0.x, a0.y, 3.2 * lwScale, 1.8 * lwScale, 0, 0, Math.PI * 2);
              ctx.fill();
              seg(a0, a1, 'rgba(24, 28, 38, 0.94)', Math.max(1.5, 2.0 * lwScale));
              seg(a0, a1, 'rgba(165, 180, 204, 0.42)', Math.max(0.7, 0.8 * lwScale));
            }
            if (P.rearVis) {
              for (const ax of [-0.34, 0.34]) {
                const p0 = P.proj(ax - 0.055, 0.65, -0.66);
                const p1 = P.proj(ax + 0.055, 0.65, -0.66);
                const p2 = P.proj(ax + 0.055, 0.61, -0.68);
                const p3 = P.proj(ax - 0.055, 0.61, -0.68);
                poly([p0, p1, p2, p3], '#161b26', 'rgba(165, 180, 205, 0.55)', 1);
                const lens = P.proj(ax, 0.63, -0.69);
                ctx.fillStyle = 'rgba(56, 189, 248, 0.78)';
                ctx.beginPath();
                ctx.arc(lens.x, lens.y, 1.7 * lwScale, 0, Math.PI * 2);
                ctx.fill();
              }
            }
            ctx.restore();
          }

          // B. Roof Lightbar Hardware (clamped directly to measured car roof surface across all 16 angles)
          const barStyle = this.police.bar || 'valor_vbar';
          const rz = -0.02;
          if (barStyle === 'valor_vbar' || barStyle === 'slim_led') {
            const isValor = barStyle === 'valor_vbar';
            const dzApex = isValor ? 0.032 : 0.0;
            const dzWing = isValor ? -0.012 : 0.0;
            const bY0 = 0.955, bY1 = isValor ? 1.006 : 0.996;
            const halfW = 0.35;

            ctx.save();
            // Soft contact shadow cast onto roof beneath the lightbar
            const shPts = [
              P.proj(-halfW * 1.02, 0.942, rz + dzWing - 0.035),
              P.proj(0, 0.942, rz + dzApex + 0.035),
              P.proj(halfW * 1.02, 0.942, rz + dzWing - 0.035),
              P.proj(0, 0.942, rz + dzWing - 0.065),
            ];
            poly(shPts, 'rgba(4, 7, 14, 0.48)', null);

            // Anodized roof clamp feet
            for (const fx of [-0.24, 0.24]) {
              const fz = rz + (isValor ? -0.002 : 0);
              seg(P.proj(fx, 0.935, fz), P.proj(fx, bY0 + 0.015, fz), '#12161f', Math.max(2.6, 3.6 * lwScale));
            }

            // Left & right lens housings (sorted back-to-front by camera depth z)
            const wingL = {
              side: 0, on: leftOn, col: colL, dim: dimL,
              z: P.proj(-halfW * 0.5, bY0, rz + (dzApex + dzWing) * 0.5).z,
              pts: [
                P.proj(-halfW, bY1, rz + dzWing),
                P.proj(0, bY1, rz + dzApex),
                P.proj(0, bY0, rz + dzApex),
                P.proj(-halfW, bY0, rz + dzWing),
              ],
              mid: P.proj(-halfW * 0.56, (bY0 + bY1) * 0.5, rz + (dzApex + dzWing) * 0.5),
            };
            const wingR = {
              side: 1, on: rightOn, col: colR, dim: dimR,
              z: P.proj(halfW * 0.5, bY0, rz + (dzApex + dzWing) * 0.5).z,
              pts: [
                P.proj(0, bY1, rz + dzApex),
                P.proj(halfW, bY1, rz + dzWing),
                P.proj(halfW, bY0, rz + dzWing),
                P.proj(0, bY0, rz + dzApex),
              ],
              mid: P.proj(halfW * 0.56, (bY0 + bY1) * 0.5, rz + (dzApex + dzWing) * 0.5),
            };
            const ordered = [wingL, wingR].sort((a, b) => a.z - b.z);
            for (const wg of ordered) {
              poly(wg.pts, wg.on ? wg.col : wg.dim, 'rgba(14, 18, 28, 0.95)', Math.max(1.2, 1.5 * lwScale));
              // Inner bright LED filament strip when lit
              if (wg.on) {
                const i0 = {x: (wg.pts[0].x + wg.pts[3].x) * 0.5, y: (wg.pts[0].y + wg.pts[3].y) * 0.5};
                const i1 = {x: (wg.pts[1].x + wg.pts[2].x) * 0.5, y: (wg.pts[1].y + wg.pts[2].y) * 0.5};
                seg(i0, i1, 'rgba(255, 255, 255, 0.82)', Math.max(1.3, 2.0 * lwScale));
              }
            }
            // Dark anodized aluminum top cap & endcaps
            const capL = P.proj(-halfW * 1.02, bY1 + 0.008, rz + dzWing);
            const capM = P.proj(0, bY1 + 0.008, rz + dzApex);
            const capR = P.proj(halfW * 1.02, bY1 + 0.008, rz + dzWing);
            seg(capL, capM, '#1a202c', Math.max(2.0, 2.8 * lwScale));
            seg(capM, capR, '#1a202c', Math.max(2.0, 2.8 * lwScale));
            seg(capL, capM, 'rgba(255,255,255,0.22)', Math.max(0.7, 0.9 * lwScale));
            seg(capM, capR, 'rgba(255,255,255,0.22)', Math.max(0.7, 0.9 * lwScale));
            ctx.restore();

            // Realistic LED optical blooms + roof specular wash
            const roofWash = P.proj(0, 0.94, rz + 0.06);
            if (leftOn) {
              drawBloom(wingL.mid.x, wingL.mid.y, dw * (isValor ? 0.115 : 0.10) * wingL.mid.s, colL, isNight ? 0.92 : 0.78);
              drawBloom(roofWash.x, roofWash.y, dw * 0.13, colL, isNight ? 0.24 : 0.14);
            }
            if (rightOn) {
              drawBloom(wingR.mid.x, wingR.mid.y, dw * (isValor ? 0.115 : 0.10) * wingR.mid.s, colR, isNight ? 0.92 : 0.78);
              drawBloom(roofWash.x, roofWash.y, dw * 0.13, colR, isNight ? 0.24 : 0.14);
            }
            if (centerOn) {
              const midPt = P.proj(0, (bY0 + bY1) * 0.5, rz + dzApex);
              drawBloom(midPt.x, midPt.y, dw * 0.055 * midPt.s, colC, 0.62);
            }
          } else if (barStyle === 'classic_beacon') {
            ctx.save();
            // Retro aluminum roof crossbar + center chrome speaker + twin round beacon domes
            seg(P.proj(-0.35, 0.955, rz), P.proj(0.35, 0.955, rz), '#1e2430', Math.max(3.5, 5.0 * lwScale));
            seg(P.proj(-0.35, 0.962, rz), P.proj(0.35, 0.962, rz), 'rgba(210,220,235,0.55)', Math.max(1.2, 1.8 * lwScale));
            const spk = P.proj(0, 0.995, rz);
            ctx.fillStyle = '#c2ccd8';
            ctx.strokeStyle = '#1d2430';
            ctx.lineWidth = 1.2 * lwScale;
            roundRectPath(ctx, spk.x - 6.5 * lwScale, spk.y - 5.2 * lwScale, 13 * lwScale, 9.0 * lwScale, 2.5 * lwScale);
            ctx.fill(); ctx.stroke();

            const domes = [
              {p: P.proj(-0.23, 1.005, rz), on: leftOn, col: colL, dim: dimL},
              {p: P.proj(0.23, 1.005, rz), on: rightOn, col: colR, dim: dimR},
            ].sort((a, b) => a.p.z - b.p.z);
            for (const dm of domes) {
              const rx = Math.max(5.5, 9.5 * lwScale * dm.p.s);
              const ry = Math.max(6.5, 10.5 * lwScale * dm.p.s);
              ctx.fillStyle = dm.on ? dm.col : dm.dim;
              ctx.strokeStyle = 'rgba(18, 22, 32, 0.92)';
              ctx.lineWidth = 1.4 * lwScale;
              ctx.beginPath();
              ctx.ellipse(dm.p.x, dm.p.y, rx, ry, 0, Math.PI, 0);
              ctx.lineTo(dm.p.x + rx, dm.p.y + 2.5 * lwScale);
              ctx.lineTo(dm.p.x - rx, dm.p.y + 2.5 * lwScale);
              ctx.closePath();
              ctx.fill(); ctx.stroke();
              if (dm.on) {
                ctx.fillStyle = 'rgba(255,255,255,0.88)';
                ctx.beginPath();
                ctx.arc(dm.p.x, dm.p.y - ry * 0.25, rx * 0.36, 0, Math.PI * 2);
                ctx.fill();
              }
            }
            ctx.restore();
            for (const dm of domes) {
              if (dm.on) drawBloom(dm.p.x, dm.p.y - 2 * lwScale, dw * 0.125 * dm.p.s, dm.col, isNight ? 0.94 : 0.80);
            }
          } else if (barStyle === 'visor_undercover') {
            // Stealth unmarked unit: hidden upper-windshield visor LEDs + grille pods + rear decklid flashers
            if (P.frontVis) {
              const vL = P.proj(-0.22, 0.80, 0.28);
              const vR = P.proj(0.22, 0.80, 0.28);
              const gL = P.proj(-0.18, 0.20, 1.02);
              const gR = P.proj(0.18, 0.20, 1.02);
              if (leftOn) {
                drawBloom(vL.x, vL.y, dw * 0.085 * vL.s, colL, isNight ? 0.92 : 0.78);
                drawBloom(gL.x, gL.y, dw * 0.068 * gL.s, colL, 0.88);
              }
              if (rightOn) {
                drawBloom(vR.x, vR.y, dw * 0.085 * vR.s, colR, isNight ? 0.92 : 0.78);
                drawBloom(gR.x, gR.y, dw * 0.068 * gR.s, colR, 0.88);
              }
            }
            if (P.rearVis) {
              const dL = P.proj(-0.20, 0.72, -0.46);
              const dR = P.proj(0.20, 0.72, -0.46);
              if (leftOn) drawBloom(dL.x, dL.y, dw * 0.075 * dL.s, colL, 0.82);
              if (rightOn) drawBloom(dR.x, dR.y, dw * 0.075 * dR.s, colR, 0.82);
            }
          }

          // C. PIT Pushbar (matte-black tubular steel front ram bar with integrated grille LEDs)
          if (this.police.pushbar && P.frontVis) {
            ctx.save();
            const pz = 1.08;
            const clampB = pt => ({...pt, y: Math.min(pt.y, P.botAtX(pt.x) - 2 * lwScale)});
            const upL0 = clampB(P.proj(-0.27, 0.06, pz));
            const upL1 = P.proj(-0.27, 0.32, pz - 0.04);
            const upR0 = clampB(P.proj(0.27, 0.06, pz));
            const upR1 = P.proj(0.27, 0.32, pz - 0.04);
            const barLoL = clampB(P.proj(-0.32, 0.14, pz - 0.01));
            const barLoR = clampB(P.proj(0.32, 0.14, pz - 0.01));
            const barHiL = P.proj(-0.31, 0.27, pz - 0.03);
            const barHiR = P.proj(0.31, 0.27, pz - 0.03);

            // Outer black steel tubes + subtle metallic edge highlight
            for (const [a, b, w] of [[upL0, upL1, 5.2], [upR0, upR1, 5.2], [barLoL, barLoR, 4.2], [barHiL, barHiR, 4.2]]) {
              seg(a, b, '#12151c', Math.max(3, w * lwScale));
              seg(a, b, 'rgba(130, 144, 168, 0.45)', Math.max(1.1, w * 0.28 * lwScale));
            }
            ctx.restore();
            const pbL = P.proj(-0.15, 0.27, pz - 0.02);
            const pbR = P.proj(0.15, 0.27, pz - 0.02);
            if (leftOn) drawBloom(pbL.x, pbL.y, dw * 0.060 * pbL.s, colL, 0.90);
            if (rightOn) drawBloom(pbR.x, pbR.y, dw * 0.060 * pbR.s, colR, 0.90);
          }

          // D. A-Pillar Spotlights (Unity-style chrome/black housings + directional white beams)
          if (this.police.spotlights) {
            for (const sxS of [-0.74, 0.74]) {
              const sp = P.proj(sxS, 0.56, 0.34);
              const mount = P.proj(sxS * 0.86, 0.54, 0.31);
              if (sp.z > -0.35) {
                ctx.save();
                seg(mount, sp, '#1c222e', Math.max(2.2, 3.0 * lwScale));
                const r = Math.max(4.0, 5.6 * lwScale * sp.s);
                ctx.fillStyle = '#141923';
                ctx.strokeStyle = 'rgba(203, 213, 225, 0.88)';
                ctx.lineWidth = Math.max(1.2, 1.5 * lwScale);
                ctx.beginPath();
                ctx.arc(sp.x, sp.y, r, 0, Math.PI * 2);
                ctx.fill(); ctx.stroke();
                if (P.frontVis) {
                  ctx.fillStyle = '#f0f7ff';
                  ctx.beginPath();
                  ctx.arc(sp.x, sp.y, r * 0.52, 0, Math.PI * 2);
                  ctx.fill();
                }
                ctx.restore();
                if (P.frontVis) {
                  drawBloom(sp.x, sp.y, dw * 0.072 * sp.s, '#e8f4ff', isNight ? 0.86 : 0.64);
                }
              }
            }
          }

          // E. Headlight Wig-Wags (alternating bright high-beam pulses on exact left/right headlights)
          if (this.police.wigwag && P.frontVis) {
            const wwL = P.proj(-0.56, 0.25, 0.94);
            const wwR = P.proj(0.56, 0.25, 0.94);
            if (rightOn && wwL.z > -0.25) drawBloom(wwL.x, wwL.y, dw * 0.105 * wwL.s, '#ffffff', 0.94);
            if (leftOn && wwR.z > -0.25) drawBloom(wwR.x, wwR.y, dw * 0.105 * wwR.s, '#ffffff', 0.94);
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
  // 2. VCOutfitStudio — Interactive 360° In-Game Player Model Boutique Stage
  // =========================================================================
  const CHAR_BASE_RENDER = {
    lucia: 'clothes/fullbodysport_fr1_000_slim_ws00_full',
    jason: 'clothes/fullbodysport_mr1_000_slim_ws00_full',
  };
  const OUTFIT_CAM_PRESETS = {
    reset: {label: 'Full body', zoom: 1.0, focusY: 0.50},
    face:  {label: 'Face',      zoom: 2.55, focusY: 0.12},
    torso: {label: 'Top',       zoom: 1.82, focusY: 0.34},
    legs:  {label: 'Legs',      zoom: 1.78, focusY: 0.68},
    feet:  {label: 'Shoes',     zoom: 2.35, focusY: 0.90},
  };
  const POSE_SCALE_X = {
    named_thin: 0.93,
    named_regular: 1.0,
    named_midmuscle: 1.03,
    named_muscle: 1.07,
    named_heavy: 1.12,
  };

  class VCOutfitStudio {
    constructor(hostEl, callbacks = {}) {
      this.host = hostEl;
      this.cb = callbacks;
      this.manifest = FALLBACK_MANIFEST;
      this.sceneId = lsGet(BOUTIQUE_SCENE_KEY, 'boutique_luxury');
      this.lightMode = 'studio';
      this.studioRig = 'studio';
      this.state = null;

      // Live 360° character / focused-piece turntable state
      this.focusItemId = '';     // '' => full head-to-toe character; item id => real 360° render of that garment on Lucia/Jason
      this.frame = 0;            // 0..15.999
      this.targetFrame = null;
      this.autoSpin = false;
      this.dragging = false;
      this.dragStartX = 0;
      this.dragStartFrame = 0;
      this.camPreset = 'reset';
      this.camZoom = 1.0;
      this.targetZoom = 1.0;
      this.camFocusY = 0.50;
      this.targetFocusY = 0.50;

      this.bgImg = null;
      this.spinImg = null;
      this.stillImg = null;
      this.fallbackImg = null;
      this.loadedKey = '';
      this.boundsCache = new Map();
      this.loadJob = 0;
      this.rafId = 0;
      this.lastTs = 0;
      this.disposed = false;

      this._buildDom();
      this._bindEvents();
      this._initData();
      this._startLoop();
    }

    _buildDom() {
      this.root = document.createElement('div');
      this.root.className = 'vc-outfitstudio';
      this.root.innerHTML = `
        <div class="vc-os-stage">
          <canvas class="vc-os-cv" width="960" height="540" aria-label="Interactive 360 degree character boutique preview"></canvas>
          <div class="vc-os-rig" data-os-rig aria-hidden="true"></div>
          <div class="vc-os-top-hud">
            <div class="vc-os-identity" data-os-identity></div>
            <div class="vc-os-mode-pills" data-os-focusbar></div>
          </div>
          <div class="vc-os-rack vc-os-rack--left" data-os-left></div>
          <div class="vc-os-rack vc-os-rack--right" data-os-right></div>
          <div class="vc-os-bot-hud">
            <span class="vc-os-drag-hint">Drag to spin 360°</span>
            <div class="vc-os-cam-bar" role="group" aria-label="Character camera focus">
              <button type="button" class="vc-os-cambtn is-on" data-os-cam="reset">Full body</button>
              <button type="button" class="vc-os-cambtn" data-os-cam="face">Face</button>
              <button type="button" class="vc-os-cambtn" data-os-cam="torso">Top</button>
              <button type="button" class="vc-os-cambtn" data-os-cam="legs">Legs</button>
              <button type="button" class="vc-os-cambtn" data-os-cam="feet">Shoes</button>
              <button type="button" class="vc-os-cambtn is-ico" data-os-act="spin-step" data-dir="-1" title="Turn left" aria-label="Turn left">⟲</button>
              <button type="button" class="vc-os-cambtn is-ico" data-os-act="spin-step" data-dir="1" title="Turn right" aria-label="Turn right">⟳</button>
              <button type="button" class="vc-os-cambtn is-ico" data-os-act="autospin" title="Auto-spin turntable" aria-pressed="false" aria-label="Auto-spin turntable">↻</button>
            </div>
          </div>
          ${window.VCStreamer ? window.VCStreamer.shieldHtml('Character is missing top or bottom outerwear and is blurred by Streamer Mode.') : ''}
        </div>
        <div class="vc-os-scenes" data-os-scenes role="group" aria-label="Boutique store backdrop"></div>
      `;
      this.stageEl = this.root.querySelector('.vc-os-stage');
      this.cv = this.root.querySelector('.vc-os-cv');
      this.ctx = this.cv.getContext('2d');
      this.rigEl = this.root.querySelector('[data-os-rig]');
      this.idEl = this.root.querySelector('[data-os-identity]');
      this.focusBarEl = this.root.querySelector('[data-os-focusbar]');
      this.leftEl = this.root.querySelector('[data-os-left]');
      this.rightEl = this.root.querySelector('[data-os-right]');
      this.scenesEl = this.root.querySelector('[data-os-scenes]');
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
      this.root.dataset.osTheme = sc.lighting?.theme || 'dark';
      this.bgImg = sc.url ? await loadImg(sc.url) : null;
      this._draw();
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
      this._draw();
    }

    setCameraPreset(preset = 'reset') {
      const k = OUTFIT_CAM_PRESETS[preset] ? preset : 'reset';
      this.camPreset = k;
      this.targetZoom = OUTFIT_CAM_PRESETS[k].zoom;
      this.targetFocusY = OUTFIT_CAM_PRESETS[k].focusY;
      for (const b of this.root.querySelectorAll('[data-os-cam]')) {
        b.classList.toggle('is-on', b.dataset.osCam === k);
      }
      this._draw();
    }

    stepSpin(dir = 1) {
      this.autoSpin = false;
      this._syncAutoSpinBtn();
      const cur = Math.round(this.targetFrame != null ? this.targetFrame : this.frame);
      this.targetFrame = cur + (dir >= 0 ? 2 : -2);
    }

    setZoom(factor = 1) {
      this.targetZoom = Math.max(0.9, Math.min(3.0, this.targetZoom * factor));
    }

    focusItem(itemId = '') {
      const items = this.state?.items || [];
      const next = itemId && items.some(x => x.id === itemId && x.imgUrl) ? itemId : '';
      if (this.focusItemId === next) return;
      this.focusItemId = next;
      if (next) this.setCameraPreset('reset');
      this._syncRacksAndHud();
      this._loadSubject();
    }

    _syncAutoSpinBtn() {
      const b = this.root?.querySelector('[data-os-act="autospin"]');
      if (b) {
        b.classList.toggle('is-on', this.autoSpin);
        b.setAttribute('aria-pressed', String(this.autoSpin));
      }
    }

    _bindEvents() {
      this.root.addEventListener('click', e => {
        const scBtn = e.target.closest('[data-os-scene]');
        if (scBtn) {
          e.stopPropagation();
          this.setScene(scBtn.dataset.osScene);
          return;
        }
        const camBtn = e.target.closest('[data-os-cam]');
        if (camBtn) {
          e.stopPropagation();
          this.setCameraPreset(camBtn.dataset.osCam);
          return;
        }
        const focBtn = e.target.closest('[data-os-focus]');
        if (focBtn) {
          e.stopPropagation();
          this.focusItem(focBtn.dataset.osFocus === 'char' ? '' : focBtn.dataset.osFocus);
          return;
        }
        const tile = e.target.closest('[data-os-item]');
        if (tile) {
          const rm = e.target.closest('[data-os-rm]');
          if (rm) {
            e.stopPropagation();
            if (this.focusItemId === tile.dataset.osItem) this.focusItemId = '';
            this.cb.onRemoveItem?.(tile.dataset.osItem);
            return;
          }
          e.stopPropagation();
          const id = tile.dataset.osItem;
          this.focusItem(this.focusItemId === id ? '' : id);
          return;
        }
        const act = e.target.closest('[data-os-act]');
        if (act) {
          e.stopPropagation();
          const a = act.dataset.osAct;
          if (a === 'spin-step') this.stepSpin(Number(act.dataset.dir || 1));
          else if (a === 'autospin') {
            this.autoSpin = !this.autoSpin;
            this.targetFrame = null;
            this._syncAutoSpinBtn();
          }
        }
      });

      this.cv.addEventListener('pointerdown', e => {
        if (e.button !== 0) return;
        this.dragging = true;
        this.autoSpin = false;
        this.targetFrame = null;
        this._syncAutoSpinBtn();
        this.dragStartX = e.clientX;
        this.dragStartFrame = this.frame;
        this.cv.classList.add('is-dragging');
        this.cv.setPointerCapture?.(e.pointerId);
      });
      this.cv.addEventListener('pointermove', e => {
        if (!this.dragging) return;
        const dx = e.clientX - this.dragStartX;
        this.frame = this.dragStartFrame - dx / 24;
        this._draw();
      });
      const endDrag = () => {
        if (!this.dragging) return;
        this.dragging = false;
        this.cv.classList.remove('is-dragging');
      };
      this.cv.addEventListener('pointerup', endDrag);
      this.cv.addEventListener('pointercancel', endDrag);
      this.cv.addEventListener('wheel', e => {
        if (!e.ctrlKey && Math.abs(e.deltaY) < 4) return;
        e.preventDefault();
        this.setZoom(e.deltaY < 0 ? 1.12 : 0.89);
      }, {passive: false});
    }

    _resolveSubject() {
      const st = this.state || {};
      const who = st.who === 'jason' ? 'jason' : 'lucia';
      const items = Array.isArray(st.items) ? st.items : [];
      // 1. Explicit focused garment chosen by user
      if (this.focusItemId) {
        const it = items.find(x => x.id === this.focusItemId && x.imgUrl);
        if (it) {
          return {
            key: `item:${it.id}:${it.imgUrl}`,
            spinUrl: proxySpinClothUrl(it.imgUrl),
            stillUrl: proxyFullClothUrl(it.imgUrl),
            fallbackUrl: proxyRenderUrl(it.imgUrl),
            label: it.name || 'Garment',
            isFullBody: /(?:fullbody|bodysuit|boilersuit|flightsuit|overalls|scuba)/i.test(it.imgUrl || ''),
          };
        }
      }
      // 2. If wearing a full-body outfit whose render shows head-to-toe character, use it automatically
      const fullPiece = items.find(it => it.imgUrl && /(?:fullbodysport|fullbodyboilersuit|fullbodyflightsuit|fullbodyscuba)/i.test(it.imgUrl));
      if (fullPiece) {
        return {
          key: `full:${fullPiece.id}:${fullPiece.imgUrl}`,
          spinUrl: proxySpinClothUrl(fullPiece.imgUrl),
          stillUrl: proxyFullClothUrl(fullPiece.imgUrl),
          fallbackUrl: proxyRenderUrl(fullPiece.imgUrl),
          label: fullPiece.name || (who === 'jason' ? 'Jason' : 'Lucia'),
          isFullBody: true,
        };
      }
      // 3. Default real in-game 360° head-to-toe Lucia / Jason model
      const baseRel = CHAR_BASE_RENDER[who] || CHAR_BASE_RENDER.lucia;
      return {
        key: `base:${who}:${baseRel}`,
        spinUrl: `/api/studio/img?f=${encodeURIComponent(baseRel + '_spin.webp')}`,
        stillUrl: `/api/studio/img?f=${encodeURIComponent(baseRel + '.webp')}`,
        fallbackUrl: st.portraitUrl || (who === 'jason' ? 'art/jason-portrait-1200.webp' : 'art/lucia-portrait-1200.webp'),
        label: who === 'jason' ? 'Jason' : 'Lucia',
        isFullBody: true,
      };
    }

    async _loadSubject() {
      const sub = this._resolveSubject();
      if (sub.key === this.loadedKey && (this.spinImg || this.stillImg || this.fallbackImg)) {
        this._draw();
        return;
      }
      const job = ++this.loadJob;
      this.loadedKey = sub.key;
      const [still, spin] = await Promise.all([
        sub.stillUrl ? loadImg(sub.stillUrl) : Promise.resolve(null),
        sub.spinUrl ? loadImg(sub.spinUrl) : Promise.resolve(null),
      ]);
      if (job !== this.loadJob || this.disposed) return;
      this.stillImg = still;
      this.spinImg = spin;
      if (!still && !spin && sub.fallbackUrl) {
        this.fallbackImg = await loadImg(sub.fallbackUrl);
      } else {
        this.fallbackImg = null;
      }
      if (job !== this.loadJob || this.disposed) return;
      this._draw();
    }

    _measureBounds(im, sx, sy, sw, sh, cacheKey) {
      if (this.boundsCache.has(cacheKey)) return this.boundsCache.get(cacheKey);
      const cw = 120, ch = 68;
      if (!this._mCv) {
        this._mCv = document.createElement('canvas');
        this._mCv.width = cw;
        this._mCv.height = ch;
        this._mCtx = this._mCv.getContext('2d', {willReadFrequently: true});
      }
      const mctx = this._mCtx;
      mctx.clearRect(0, 0, cw, ch);
      mctx.drawImage(im, sx, sy, sw, sh, 0, 0, cw, ch);
      let d;
      try { d = mctx.getImageData(0, 0, cw, ch).data; } catch {
        const fb = {minX: 0.30, maxX: 0.70, minY: 0.05, maxY: 0.94};
        this.boundsCache.set(cacheKey, fb);
        return fb;
      }
      let minX = cw, maxX = 0, minY = ch, maxY = 0, found = false;
      for (let y = 0; y < ch; y++) {
        for (let x = 0; x < cw; x++) {
          if (d[(y * cw + x) * 4 + 3] > 28) {
            if (x < minX) minX = x;
            if (x > maxX) maxX = x;
            if (y < minY) minY = y;
            if (y > maxY) maxY = y;
            found = true;
          }
        }
      }
      const out = found
        ? {minX: minX / cw, maxX: (maxX + 1) / cw, minY: minY / ch, maxY: (maxY + 1) / ch}
        : {minX: 0.30, maxX: 0.70, minY: 0.05, maxY: 0.94};
      if (this.boundsCache.size > 200) this.boundsCache.clear();
      this.boundsCache.set(cacheKey, out);
      return out;
    }

    _startLoop() {
      const tick = ts => {
        if (this.disposed) return;
        const dt = this.lastTs ? Math.min(0.05, (ts - this.lastTs) / 1000) : 0.016;
        this.lastTs = ts;
        let dirty = false;
        if (this.autoSpin && !this.dragging) {
          this.frame = (this.frame + dt * 3.4) % SPIN_FRAMES;
          dirty = true;
        } else if (this.targetFrame != null && !this.dragging) {
          const diff = this.targetFrame - this.frame;
          if (Math.abs(diff) < 0.03) {
            this.frame = ((this.targetFrame % SPIN_FRAMES) + SPIN_FRAMES) % SPIN_FRAMES;
            this.targetFrame = null;
          } else {
            this.frame += diff * Math.min(1, dt * 11);
          }
          dirty = true;
        }
        if (Math.abs(this.targetZoom - this.camZoom) > 0.004) {
          this.camZoom += (this.targetZoom - this.camZoom) * Math.min(1, dt * 10);
          dirty = true;
        } else if (this.camZoom !== this.targetZoom) {
          this.camZoom = this.targetZoom;
          dirty = true;
        }
        if (Math.abs(this.targetFocusY - this.camFocusY) > 0.002) {
          this.camFocusY += (this.targetFocusY - this.camFocusY) * Math.min(1, dt * 10);
          dirty = true;
        } else if (this.camFocusY !== this.targetFocusY) {
          this.camFocusY = this.targetFocusY;
          dirty = true;
        }
        if (dirty) this._draw();
        this.rafId = requestAnimationFrame(tick);
      };
      this.rafId = requestAnimationFrame(tick);
    }

    _drawTo(ctx, W, H) {
      const st = this.state || {};
      const who = st.who === 'jason' ? 'jason' : 'lucia';
      const sc = this._currentScene();
      const rig = CHARACTER_RIGS.find(x => x.id === this.studioRig) || CHARACTER_RIGS[0];
      const accent = who === 'jason' ? '#38bdf8' : '#ff2f92';

      // 1. Boutique backdrop
      ctx.clearRect(0, 0, W, H);
      const baseG = ctx.createLinearGradient(0, 0, 0, H);
      baseG.addColorStop(0, '#120e24');
      baseG.addColorStop(1, '#070a16');
      ctx.fillStyle = baseG;
      ctx.fillRect(0, 0, W, H);

      if (this.bgImg && this.bgImg.naturalWidth) {
        ctx.save();
        if (this.lightMode === 'room') ctx.filter = 'brightness(0.68) saturate(1.08)';
        drawCover(ctx, this.bgImg, W, H, 0, 0, 1.03);
        ctx.restore();
      }

      // Subtle atmospheric boutique lighting & top/bottom readability vignette
      const vig = ctx.createLinearGradient(0, 0, 0, H);
      vig.addColorStop(0, 'rgba(6, 9, 20, 0.36)');
      vig.addColorStop(0.28, 'rgba(6, 9, 20, 0.08)');
      vig.addColorStop(0.75, 'rgba(6, 9, 20, 0.16)');
      vig.addColorStop(1, 'rgba(6, 9, 20, 0.72)');
      ctx.fillStyle = vig;
      ctx.fillRect(0, 0, W, H);

      // Soft studio key-light halo behind character
      const halo = ctx.createRadialGradient(W * 0.5, H * 0.44, 18, W * 0.5, H * 0.48, H * 0.52);
      halo.addColorStop(0, rig.id === 'luxury_gold' ? 'rgba(232,196,136,0.22)' : (who === 'jason' ? 'rgba(56,189,248,0.16)' : 'rgba(255,47,146,0.16)'));
      halo.addColorStop(1, 'rgba(0,0,0,0)');
      ctx.fillStyle = halo;
      ctx.fillRect(0, 0, W, H);

      // 2. Pick sharpest source frame (HD 960x540 .webp at hero front angle, 16-frame _spin.webp when rotated)
      const fNorm = ((this.frame % SPIN_FRAMES) + SPIN_FRAMES) % SPIN_FRAMES;
      const fIdx = Math.round(fNorm) % SPIN_FRAMES;
      const useHdFront = !!(this.stillImg && this.stillImg.naturalWidth && !this.dragging && !this.autoSpin && (fNorm < 0.08 || fNorm > SPIN_FRAMES - 0.08));
      let im = null, sx = 0, sy = 0, sw = 0, sh = 0, bKey = '';
      if (useHdFront) {
        im = this.stillImg;
        sw = im.naturalWidth;
        sh = im.naturalHeight;
        bKey = `${this.loadedKey}:hd`;
      } else if (this.spinImg && this.spinImg.naturalWidth) {
        im = this.spinImg;
        const fw = im.naturalWidth / SPIN_FRAMES;
        sx = Math.round(fIdx * fw);
        sw = Math.round(fw);
        sh = im.naturalHeight;
        bKey = `${this.loadedKey}:f${fIdx}`;
      } else if (this.stillImg && this.stillImg.naturalWidth) {
        im = this.stillImg;
        sw = im.naturalWidth;
        sh = im.naturalHeight;
        bKey = `${this.loadedKey}:hd`;
      } else if (this.fallbackImg && this.fallbackImg.naturalWidth) {
        im = this.fallbackImg;
        sw = im.naturalWidth;
        sh = im.naturalHeight;
        bKey = `${this.loadedKey}:fb`;
      }

      const floorY = H * (sc.lighting?.floorY ? Math.min(0.88, Math.max(0.78, sc.lighting.floorY + 0.06)) : 0.86);

      // 3. Turntable pedestal disc & contact shadow on boutique floor (scales gently with zoom)
      const zoom = this.camZoom;
      const pedRx = 122 * Math.min(1.35, zoom);
      const pedRy = 22 * Math.min(1.35, zoom);
      if (zoom < 2.2) {
        ctx.save();
        ctx.globalAlpha = Math.max(0, 1 - (zoom - 1.3) * 1.1);
        // Outer glow ring
        ctx.beginPath();
        ctx.ellipse(W * 0.5, floorY + 2, pedRx, pedRy, 0, 0, Math.PI * 2);
        const pFill = ctx.createRadialGradient(W * 0.5, floorY + 2, 12, W * 0.5, floorY + 2, pedRx);
        pFill.addColorStop(0, 'rgba(10, 14, 28, 0.62)');
        pFill.addColorStop(0.75, 'rgba(10, 14, 28, 0.36)');
        pFill.addColorStop(1, 'rgba(10, 14, 28, 0.0)');
        ctx.fillStyle = pFill;
        ctx.fill();

        ctx.beginPath();
        ctx.ellipse(W * 0.5, floorY + 2, pedRx * 0.88, pedRy * 0.86, 0, 0, Math.PI * 2);
        ctx.strokeStyle = accent;
        ctx.globalAlpha *= 0.42;
        ctx.lineWidth = 2;
        ctx.stroke();
        ctx.restore();
      }

      if (!im || !sw || !sh) return;

      // 4. Measure real alpha bounds so character feet land precisely on floorY
      const b = this._measureBounds(im, sx, sy, sw, sh, bKey);
      const visW = Math.max(0.12, b.maxX - b.minX);
      const visH = Math.max(0.20, b.maxY - b.minY);
      const targetVisH = H * 0.77 * zoom;
      const scaleY = targetVisH / (visH * sh);
      const poseMul = POSE_SCALE_X[st.pose] || 1.0;
      const scaleX = scaleY * poseMul;
      const dw = sw * scaleX;
      const dh = sh * scaleY;
      const visCenterX = ((b.minX + b.maxX) * 0.5) * dw;
      const dx = W * 0.5 - visCenterX;

      // Vertical placement: at zoom=1 feet sit on floorY; when zoomed in, focusY centers cleanly on H*0.48
      const baseDy = floorY - b.maxY * dh;
      const focusPointY = (b.minY + visH * this.camFocusY) * dh;
      const zoomDy = H * 0.48 - focusPointY;
      const blend = Math.max(0, Math.min(1, (zoom - 1.0) / 0.65));
      const dy = baseDy * (1 - blend) + zoomDy * blend;

      // Soft contact shadow right under shoes
      if (blend < 0.7) {
        const feetW = Math.max(48, visW * dw * 0.42);
        ctx.save();
        ctx.globalAlpha = (1 - blend) * 0.62;
        const shG = ctx.createRadialGradient(W * 0.5, floorY, 6, W * 0.5, floorY, feetW);
        shG.addColorStop(0, 'rgba(0, 0, 0, 0.85)');
        shG.addColorStop(0.55, 'rgba(0, 0, 0, 0.35)');
        shG.addColorStop(1, 'rgba(0, 0, 0, 0)');
        ctx.fillStyle = shG;
        ctx.beginPath();
        ctx.ellipse(W * 0.5, floorY, feetW, 13, 0, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();

        // Subtle polished boutique floor reflection under shoes
        ctx.save();
        ctx.beginPath();
        ctx.rect(0, floorY, W, H - floorY);
        ctx.clip();
        ctx.translate(0, floorY * 2);
        ctx.scale(1, -0.34);
        ctx.globalAlpha = (1 - blend) * 0.16;
        ctx.drawImage(im, sx, sy, sw, sh, dx, dy, dw, dh);
        ctx.restore();
      }

      // 5. Draw the real 360° character / garment render cleanly
      ctx.save();
      ctx.imageSmoothingEnabled = true;
      ctx.imageSmoothingQuality = 'high';
      if (this.lightMode === 'room') ctx.filter = 'brightness(0.92) contrast(1.04)';
      ctx.drawImage(im, sx, sy, sw, sh, dx, dy, dw, dh);
      ctx.restore();
    }

    _draw() {
      if (this.disposed || !this.ctx) return;
      this._drawTo(this.ctx, this.cv.width, this.cv.height);
    }

    _syncRacksAndHud() {
      const st = this.state || {};
      const who = st.who === 'jason' ? 'jason' : 'lucia';
      const whoLabel = who === 'jason' ? 'Jason' : 'Lucia';
      const items = Array.isArray(st.items) ? st.items : [];
      const editable = !!st.editable;
      const npc = st.npcLook || null;

      const badges = [];
      if (npc?.name) badges.push(`<span class="vc-os-pill is-npc">NPC: ${esc(npc.name)}</span>`);
      if (npc?.skin && npc.skin !== 'auto') badges.push(`<span class="vc-os-pill">Skin: ${esc(npc.skin)}</span>`);
      if (st.sliderCount > 0) badges.push(`<span class="vc-os-pill">${st.sliderCount} Body Sliders</span>`);
      badges.push(`<span class="vc-os-pill is-cnt">${items.length} ${items.length === 1 ? 'piece' : 'pieces'}</span>`);

      if (this.idEl) {
        this.idEl.innerHTML = `
          <span class="vc-os-hero-eyebrow">${esc(st.title || `${whoLabel} Outfit`)}</span>
          <strong>${esc(npc?.name || whoLabel)}</strong>
          <div class="vc-os-pills">${badges.join('')}</div>
        `;
      }

      if (this.focusBarEl) {
        const focused = this.focusItemId ? items.find(x => x.id === this.focusItemId) : null;
        this.focusBarEl.innerHTML = `
          <button type="button" class="vc-os-fpill${!focused ? ' is-on' : ''}" data-os-focus="char">360° ${esc(whoLabel)}</button>
          ${focused ? `<button type="button" class="vc-os-fpill is-on is-piece" data-os-focus="${esc(focused.id)}" title="Inspecting 360° piece render">${esc(focused.name || 'Piece')}</button>` : ''}
        `;
      }

      const leftItems = [];
      const rightItems = [];
      items.slice(0, 8).forEach((it, idx) => (idx % 2 === 0 ? leftItems : rightItems).push(it));

      const renderTile = it => {
        const src = proxyRenderUrl(it.imgUrl);
        const isFoc = this.focusItemId === it.id;
        return `<div class="vc-os-tile${it.lit || isFoc ? ' is-lit' : ''}${isFoc ? ' is-focused' : ''}" data-os-item="${esc(it.id)}" title="${esc((it.name || 'Garment') + (isFoc ? ' — Click to return to full character' : ' — Click to inspect 360° on stage'))}">
          <div class="vc-os-tile-pic">
            ${src ? `<img src="${esc(src)}" alt="" loading="lazy" decoding="async">` : `<span class="vc-os-tile-fb">${esc((it.cat || 'Item').slice(0, 3))}</span>`}
          </div>
          <div class="vc-os-tile-meta">
            <span class="vc-os-tile-nm">${esc(it.name || 'Garment')}</span>
            <small>${esc(isFoc ? '360° On Stage' : (it.cat || ''))}</small>
          </div>
          ${editable ? `<button type="button" class="vc-os-tile-rm" data-os-rm="${esc(it.id)}" title="Take off" aria-label="Take off ${esc(it.name || '')}">×</button>` : ''}
        </div>`;
      };

      if (this.leftEl) this.leftEl.innerHTML = leftItems.map(renderTile).join('');
      if (this.rightEl) this.rightEl.innerHTML = rightItems.map(renderTile).join('');
    }

    update(st) {
      const prevWho = this.state?.who;
      this.state = st || {};
      const items = Array.isArray(this.state.items) ? this.state.items : [];
      if (prevWho && prevWho !== this.state.who) {
        this.focusItemId = '';
        this.frame = 0;
        this.setCameraPreset('reset');
      }
      if (this.focusItemId && !items.some(x => x.id === this.focusItemId)) {
        this.focusItemId = '';
      }
      if (window.VCStreamer) {
        this.root.dataset.vcNude = this.state.isNude ? '1' : '0';
      }
      this._syncRacksAndHud();
      this._loadSubject();
      this._draw();
    }

    async captureSnapshot(width = 960, height = 540) {
      const st = this.state || {};
      const who = st.who === 'jason' ? 'jason' : 'lucia';
      const sc = this._currentScene();
      const items = (st.items || []).slice(0, 6);

      if (!this.spinImg && !this.stillImg && !this.fallbackImg) await this._loadSubject();
      const pieceIms = await Promise.all(items.map(it => loadImg(proxyRenderUrl(it.imgUrl))));

      const off = document.createElement('canvas');
      off.width = width;
      off.height = height;
      const ctx = off.getContext('2d');

      // 1. Render live Boutique 360° character stage cleanly
      this._drawTo(ctx, width, height);

      // 2. Flanking Boutique Garment Cards (3 left, 3 right)
      const tileW = 248, tileH = 108, gap = 14;
      items.forEach((it, idx) => {
        const isLeft = idx % 2 === 0;
        const row = (idx / 2) | 0;
        const tx = isLeft ? 28 : width - 28 - tileW;
        const ty = 56 + row * (tileH + gap);
        ctx.save();
        roundRectPath(ctx, tx, ty, tileW, tileH, 13);
        ctx.fillStyle = 'rgba(11, 15, 32, 0.76)';
        ctx.fill();
        ctx.strokeStyle = 'rgba(255, 255, 255, 0.16)';
        ctx.lineWidth = 1;
        ctx.stroke();

        const pim = pieceIms[idx];
        if (pim && pim.naturalWidth) {
          const box = 90;
          const r = Math.min(box / pim.naturalWidth, box / pim.naturalHeight);
          const dw = pim.naturalWidth * r, dh = pim.naturalHeight * r;
          ctx.drawImage(pim, tx + 9 + (box - dw) / 2, ty + (tileH - dh) / 2, dw, dh);
        }

        ctx.fillStyle = '#ffffff';
        ctx.font = '700 13.5px Onest, system-ui, sans-serif';
        ctx.textAlign = 'left';
        ctx.fillText(String(it.name || 'Outfit Piece').slice(0, 18), tx + 108, ty + 48);
        ctx.fillStyle = 'rgba(203, 213, 225, 0.78)';
        ctx.font = '500 11.5px Onest, system-ui, sans-serif';
        ctx.fillText(String(it.cat || 'Wardrobe').slice(0, 20), tx + 108, ty + 68);
        ctx.restore();
      });

      // 3. Clean Editorial Title Bar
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
      this._draw();
    }

    dispose() {
      this.disposed = true;
      cancelAnimationFrame(this.rafId);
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
