// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
'use strict';
// The 3D quality (1.54.0, issue #172): one remembered setting for every 3D view (the Mod shop, the Police section,
// View in 3D, the Wardrobe's 3D), kept in this browser's localStorage.
//   simple  Simple: the light files, no game room behind the model, smaller pictures, no smoothing (the phone profile)
//   web     Normal: the light files, the game room behind the model
//   hd      High: the high-detail files (the whole car in full detail, every picture full size)
// A player on the 1.53.1 Windows app opened the Mod shop: on a desktop it loaded High by itself, with no way to pick
// another quality while it loaded, and the high-detail car and the room took the page's memory, so the web view's page
// ended and the app reloaded it. So:
//  - High is never picked for anyone: it loads only when the player picks it (and then on the Load button).
//  - Without a pick: Simple on a phone or small screen, with Data Saver or a slow connection, or on a device that says
//    it has 4 GB of memory or less (navigator.deviceMemory); Normal otherwise.
//  - A Normal or High view marks localStorage while it loads (begin()), and clears the mark once it has drawn. A mark
//    still there when the page starts again (recover()) means the page ended during a load: Simple from then on, and a
//    note says why. The same when a view's WebGL context is lost (lost()): out of graphics memory.
// The page (app.js) reads it as window.SGQuality3D; the tests read it with require().
(() => {
  const KEY = 'sg-3d-quality';          // the player's pick: simple, web or hd
  const WHY = 'sg-3d-quality-why';      // why Simple was set for the player: crash or lost (the note shows until a pick)
  const LOADING = 'sg-3d-loading';      // {q, kind, at} while a Normal or High view loads
  const LEVELS = ['simple', 'web', 'hd'];
  const ENGINE_KEY = 'vc-engine-mode';  // auto | studio2d | 3d-light | 3d-balanced | 3d-ultra
  const ENGINE_WHY = 'vc-engine-why';   // 'nogpu' | 'lost' | null
  const ENGINE_MODES = ['auto', 'studio2d', '3d-light', '3d-balanced', '3d-ultra'];
  const get = (store, k) => { try { return store ? store.getItem(k) : null; } catch { return null; } };
  const put = (store, k, v) => { try { if (store) store.setItem(k, v); } catch { /* storage off or full: this page only */ } };
  const drop = (store, k) => { try { if (store) store.removeItem(k); } catch { /* storage off */ } };
  const envOf = env => env || (typeof globalThis !== 'undefined' ? globalThis : {});
  const storeOf = env => { try { return envOf(env).localStorage || null; } catch { return null; } };

  // a device that should start on Simple: a phone or small screen, Data Saver or a slow connection, or 4 GB of memory
  // or less (Chromium and the Windows app's WebView2 say it; Firefox and Safari don't, so for them only the rest counts)
  function lowEnd(env) {
    const e = envOf(env), n = e.navigator || {}, c = n.connection;
    const mem = Number(n.deviceMemory);
    if (Number.isFinite(mem) && mem > 0 && mem <= 4) return true;
    if (c && (c.saveData || /(?:^|-)(?:2g|3g)$/.test(String(c.effectiveType || '')))) return true;
    try { return typeof e.matchMedia === 'function' && e.matchMedia('(max-width: 720px), (pointer: coarse)').matches; } catch { return false; }
  }
  // a graphics driver that draws in software (no GPU, or Windows' basic display driver): Simple / Studio 2D suits it
  const softwareGpu = name => /swiftshader|llvmpipe|softpipe|software|basic render|microsoft basic|\bwarp\b|mesa offscreen|subzero/i.test(String(name || ''));

  const HIGH_END_GPU_RE = /(?:rtx\s*[2-9]\d{3}|rx\s*[6-9]\d{3}|radeon\s*pro|arc\s*[ab][5-9]\d{2}|apple\s*m[1-9]\s*(?:pro|max|ultra)|gtx\s*(?:10[78]0|16[56]0|980)|quadro\s*rtx|\btitan\b)/i;
  const DEDICATED_GPU_RE = /(?:nvidia|geforce|gtx|rtx|quadro|radeon\s*rx|radeon\s*r[79]|arc\s*[ab]\d{3}|apple\s*m[1-9])/i;
  const INTEGRATED_GPU_RE = /(?:intel.*(?:hd|uhd|iris|graphics|xe)|amd.*(?:vega|radeon\(tm\)\s*graphics|raphael|phoenix|6[68]0m|7[68]0m|8[68]0m)|mali|adreno|powervr|apple\s*gpu)/i;

  function shortGpuName(raw) {
    const s = String(raw || '').trim();
    if (!s) return 'No GPU detected';
    const angle = /^ANGLE\s*\([^,]*,\s*([^,(]+)/i.exec(s);
    const cleaned = (angle ? angle[1] : s)
      .replace(/\s+Direct3D\d+.*$/i, '')
      .replace(/\s+vs_\d+_\d+.*$/i, '')
      .replace(/\s*\(0x[0-9a-f]+\)/ig, '')
      .replace(/\s+/g, ' ')
      .trim();
    return cleaned.slice(0, 48) || s.slice(0, 48);
  }

  // Pure hardware classification (unit-testable without a DOM)
  function classifyGpu(info = {}) {
    const renderer = String(info.renderer || '');
    const webgl = info.webgl !== false;
    const webgl2 = !!info.webgl2;
    const maxTex = Number(info.maxTex) || 0;
    const mem = Number(info.mem) || 0;
    const mobile = !!info.mobile;
    const sw = softwareGpu(renderer);
    const gpuLabel = !webgl ? 'No WebGL GPU' : shortGpuName(renderer || (webgl2 ? 'WebGL2 GPU' : 'WebGL GPU'));

    if (!webgl || sw) {
      return {
        tier: 'studio2d',
        recommended3d: 'simple',
        is3d: false,
        can3d: webgl,
        software: sw,
        dedicated: false,
        highEnd: false,
        gpuLabel,
        tierLabel: 'No-GPU Studio (2D)',
        reason: !webgl ? 'WebGL is unavailable — using zero-GPU Studio Engine.' : 'Software graphics driver detected — using zero-GPU Studio Engine for smooth 60 FPS.',
      };
    }

    const highEnd = HIGH_END_GPU_RE.test(renderer) && (!mem || mem >= 6) && (!maxTex || maxTex >= 8192) && !mobile;
    const dedicated = highEnd || (DEDICATED_GPU_RE.test(renderer) && !INTEGRATED_GPU_RE.test(renderer) && !mobile);
    const integrated = !dedicated && (INTEGRATED_GPU_RE.test(renderer) || mobile || (mem > 0 && mem <= 4) || (maxTex > 0 && maxTex < 8192));

    if (highEnd) {
      return {
        tier: '3d-balanced',
        recommended3d: 'web',
        hdReady: true,
        is3d: true,
        can3d: true,
        software: false,
        dedicated: true,
        highEnd: true,
        gpuLabel,
        tierLabel: 'Dedicated GPU · 3D Ready',
        reason: 'Dedicated GPU detected — full 3D WebGL with PBR clearcoat, lighting & Add-On Packs.',
      };
    }
    if (dedicated) {
      return {
        tier: '3d-balanced',
        recommended3d: 'web',
        hdReady: false,
        is3d: true,
        can3d: true,
        software: false,
        dedicated: true,
        highEnd: false,
        gpuLabel,
        tierLabel: 'Balanced 3D GPU',
        reason: 'Hardware GPU detected — Balanced 3D WebGL with on-demand rendering.',
      };
    }
    if (integrated) {
      return {
        tier: '3d-light',
        recommended3d: 'simple',
        hdReady: false,
        is3d: true,
        can3d: true,
        software: false,
        dedicated: false,
        highEnd: false,
        gpuLabel,
        tierLabel: 'Light 3D (Integrated GPU)',
        reason: 'Integrated or low-memory GPU detected — Light 3D uses streamed backdrops to save ~80% VRAM.',
      };
    }
    return {
      tier: '3d-balanced',
      recommended3d: 'web',
      hdReady: false,
      is3d: true,
      can3d: true,
      software: false,
      dedicated: false,
      highEnd: false,
      gpuLabel,
      tierLabel: 'Balanced 3D',
      reason: 'Hardware WebGL GPU available — Balanced 3D mode with automatic fallback.',
    };
  }

  let _probeCache = null;
  function probeGpu(env, {force = false} = {}) {
    if (_probeCache && !force && !env) return _probeCache;
    const e = envOf(env);
    const n = e.navigator || {};
    const mem = Number(n.deviceMemory) || 0;
    const cores = Number(n.hardwareConcurrency) || 0;
    const mobile = lowEnd(e);
    let webgl = false, webgl2 = false, renderer = '', maxTex = 0;
    try {
      const doc = e.document;
      if (doc && typeof doc.createElement === 'function') {
        const cv = doc.createElement('canvas');
        let gl = null;
        try { gl = cv.getContext('webgl2', {powerPreference: 'default', failIfMajorPerformanceCaveat: false}); } catch {}
        if (gl) { webgl = true; webgl2 = true; }
        else {
          try { gl = cv.getContext('webgl', {failIfMajorPerformanceCaveat: false}) || cv.getContext('experimental-webgl'); } catch {}
          if (gl) webgl = true;
        }
        if (gl) {
          try {
            const ext = gl.getExtension('WEBGL_debug_renderer_info');
            renderer = String(gl.getParameter(ext ? ext.UNMASKED_RENDERER_WEBGL : gl.RENDERER) || '');
          } catch {}
          try { maxTex = Number(gl.getParameter(gl.MAX_TEXTURE_SIZE)) || 0; } catch {}
          try { gl.getExtension('WEBGL_lose_context')?.loseContext(); } catch {}
        }
      }
    } catch {}
    const res = {...classifyGpu({renderer, webgl, webgl2, maxTex, mem, cores, mobile}), rawRenderer: renderer, maxTex, mem, cores, webgl, webgl2};
    if (!env) _probeCache = res;
    return res;
  }

  function engineMode(store = storeOf()) {
    const p = get(store, ENGINE_KEY);
    return ENGINE_MODES.includes(p) ? p : 'auto';
  }
  function engineWhy(store = storeOf()) {
    const w = get(store, ENGINE_WHY);
    return (w === 'nogpu' || w === 'lost') ? w : null;
  }
  function chooseEngine(mode, store = storeOf()) {
    if (!ENGINE_MODES.includes(mode)) return engineMode(store);
    put(store, ENGINE_KEY, mode);
    drop(store, ENGINE_WHY);
    if (mode === '3d-light') choose('simple', store);
    else if (mode === '3d-balanced') choose('web', store);
    else if (mode === '3d-ultra') choose('hd', store);
    return mode;
  }
  function fallbackToNoGpu(reason = 'lost', store = storeOf()) {
    put(store, ENGINE_KEY, 'studio2d');
    put(store, ENGINE_WHY, reason === 'nogpu' ? 'nogpu' : 'lost');
    return 'studio2d';
  }
  function resolveEngine({store = storeOf(), env, probe} = {}) {
    const pick = engineMode(store);
    const hw = probe || probeGpu(env);
    let active = pick === 'auto' ? hw.tier : pick;
    // If user explicitly picked 3D but WebGL does not exist at all, stay safe on studio2d
    if (active !== 'studio2d' && !hw.can3d) active = 'studio2d';
    const is3d = active !== 'studio2d';
    const quality = active === '3d-ultra' ? 'hd' : active === '3d-balanced' ? 'web' : 'simple';
    const labels = {
      studio2d: 'No-GPU Studio (2D)',
      '3d-light': 'Light 3D',
      '3d-balanced': 'Balanced 3D',
      '3d-ultra': 'Ultra 3D',
    };
    return {
      mode: pick,
      active,
      is3d,
      quality,
      useRoom: active === '3d-balanced' || active === '3d-ultra',
      useStudioBackdrop: active === 'studio2d' || active === '3d-light' || active === '3d-balanced',
      label: pick === 'auto' ? `Auto · ${labels[active]}` : labels[active],
      activeLabel: labels[active],
      hw,
      why: engineWhy(store),
    };
  }

  // the player's own pick, or null
  function picked(store = storeOf()) { const p = get(store, KEY); return LEVELS.includes(p) ? p : null; }
  // the quality to use now: the pick, else Simple or Normal by the device. Never High unless picked.
  function current({store = storeOf(), env} = {}) { return picked(store) || (lowEnd(env) ? 'simple' : 'web'); }
  // the files to load for a quality: the high-detail tier on High only
  const tier = q => (q === 'hd' ? 'hd' : 'web');
  // a pick from the 3D quality menu (remembered; the note about an automatic switch goes)
  function choose(q, store = storeOf()) {
    if (!LEVELS.includes(q)) return current({store});
    put(store, KEY, q); drop(store, WHY);
    return q;
  }
  // why Simple was set by Save Garage ('crash' or 'lost'), for the note under the views; null when the player picked
  function why(store = storeOf()) { const w = get(store, WHY); return w === 'crash' || w === 'lost' ? w : null; }

  // a Normal or High view starts loading: the mark goes into localStorage (synchronously, before the heavy work starts),
  // and the returned done() takes it away once the view has drawn, failed or was closed. Several at once share it.
  let active = 0;
  function begin(q, kind = '', store = storeOf()) {
    if (q === 'simple') return () => {};
    active++;
    put(store, LOADING, JSON.stringify({q, kind: String(kind).slice(0, 20), at: Date.now()}));
    let over = false;
    return () => {
      if (over) return;
      over = true;
      active = Math.max(0, active - 1);
      if (!active) drop(store, LOADING);
    };
  }
  // at the page's start: a mark left over means the page ended while a 3D view loaded (the web view's page ran out of
  // memory, or it stopped answering and was reloaded). Simple from now on. Answers {q, kind, at} of that load, or null.
  function recover(store = storeOf()) {
    const raw = get(store, LOADING);
    if (raw == null) return null;
    drop(store, LOADING);
    let r = null;
    try { r = JSON.parse(raw); } catch { r = null; }
    if (!r || typeof r !== 'object') r = {};
    put(store, KEY, 'simple'); put(store, WHY, 'crash');
    return {q: LEVELS.includes(r.q) ? r.q : null, kind: typeof r.kind === 'string' ? r.kind : '', at: Number(r.at) || 0};
  }
  // a view's WebGL context was lost (the graphics memory ran out): Simple from now on. False when it was Simple already
  // (there is nothing lighter to switch to).
  function lost(q, store = storeOf()) {
    if (q === 'simple') return false;
    put(store, KEY, 'simple'); put(store, WHY, 'lost');
    return true;
  }
  const api = {
    KEY, WHY, LOADING, LEVELS, ENGINE_KEY, ENGINE_WHY, ENGINE_MODES,
    lowEnd, softwareGpu, shortGpuName, classifyGpu, probeGpu,
    engineMode, engineWhy, chooseEngine, fallbackToNoGpu, resolveEngine,
    picked, current, tier, choose, why, begin, recover, lost,
    _reset: () => { active = 0; _probeCache = null; },
  };
  if (typeof window !== 'undefined') window.SGQuality3D = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})();
