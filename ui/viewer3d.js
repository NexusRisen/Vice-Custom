// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The 3D viewer behind View in 3D, the Wardrobe's 3D outfit editor and the garage. app.js imports it only when a 3D
// view first opens. It uses three.js 0.170.0 (ui/vendor/three, MIT, unmodified) through the page's import map, and
// meshoptimizer's reference decoder (ui/vendor/meshoptimizer, MIT, unmodified: plain JavaScript, no WASM and no worker,
// so the page's Content-Security-Policy stays as it is) for the Save Garage assets' EXT_meshopt_compression.
//
// SOURCES. A model is {url, size} (or an ArrayBuffer). Only two kinds of address are ever fetched: this server's
// /api/models3d/file (GTA VI Explorer's files, which the engine fetches and checks, engine/models3d.py) and files of
// the Save Garage assets base the player set (the page's Content-Security-Policy allows that one origin and no other).
// Every file is checked before it is parsed (checkGlb, the same check as models3d.check_glb, plus meshopt, which this
// viewer decodes itself): a glTF 2.0 binary with all its buffers and images inside it. The loader's URL modifier
// refuses any other address on top, so a model can't make the page load anything from anywhere else. Pictures inside a
// model are read as <img> from blob: URLs (img-src), never fetched, so the demo's connect-src 'self' is enough.
//
// LOOK. Physically based materials as the files have them (normal maps, specular), image-based lighting from three.js's
// RoomEnvironment (made here, nothing downloaded), ACES tone mapping, sRGB output, a soft shadow on a floor, and
// either studio lights (key, fill, rim) or the room light alone. Phones get a lower pixel ratio.
//
// API (one Viewer per 3D view):
//   show(src)                       one model on its own (a garment, a vehicle), framed
//   loadBase(src, {meshLayers})     a character's skinned body: garments then attach to its skeleton
//   setSlot(slot, src, {tint, layer, hides, defer})  add or replace a piece (skinned pieces are bound to the base's
//                                   bones by name; bones the base lacks are grafted under their parent)
//   removeSlot(slot)                take a slot's piece off
//   cull()                          hide the triangles other worn pieces cover (the game's layer masks)
//   setTint(slot, rgb | null)       a garment's colour, multiplied into its material (the preset's RGB)
//   setPose(pose | null)            a body shape: {bones: {name: {t, r, s}}} over the base skeleton's rest pose
//   highlight(slot | null)          make one piece stand out
//   setHidden(slot, hidden)         hide a piece from view only (its layer masks stop applying too)
//   preset(name)                    a camera preset on a character: front, back, left, right, face, torso, legs, feet,
//                                   hands or reset
//   hideBase(test)                  hide the base's meshes whose material name test(name) is true (a piece it wears)
//   loadVehicle(src, {paint})       a vehicle; paint: material-name parts that are its paint
//   setConfig(src)                  another configuration of the vehicle (its paint stays)
//   setPart(name, src | null)       add, replace or remove a part model
//   setPaint(rgb | null)            the paint colour, where the materials allow
//   setLights('studio' | 'room'), setSpin(on), rotate(dx, dy), zoom(f), reset(), resize(), dispose()
// new Viewer(host, {view, quality, spin}): view is the direction the camera looks from; quality 'hd', 'web' or 'simple'
//
// QUALITY (1.54.0, issue #172; ui/quality3d.js keeps the player's pick): 'hd' High, 'web' Normal, 'simple' Simple (the
// phone profile: no smoothing, a pixel ratio of 1, pictures at most SIMPLE_TEX pixels a side, smaller shadows and no
// game room behind the model). A graphics driver that draws in software gets Simple unless the player picked a quality.
// CONTEXT LOSS: when the browser takes a view's WebGL context away (the graphics memory ran out), the view stops
// drawing, the default (a page that can't get it back) is prevented, and the view's host gets an 'sg-3d-lost' event
// (bubbling): the page switches to Simple and shows the view again, so nothing ever reloads the page over it.
import * as THREE from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {RoomEnvironment} from 'three/addons/environments/RoomEnvironment.js';
import {LineSegments2} from 'three/addons/lines/LineSegments2.js';
import {LineSegmentsGeometry} from 'three/addons/lines/LineSegmentsGeometry.js';
import {LineMaterial} from 'three/addons/lines/LineMaterial.js';
import {MeshoptDecoder} from './vendor/meshoptimizer/meshopt_decoder_reference.js';

export const MAX_BYTES = 64 << 20;
const OK_REQUIRED = new Set(['EXT_texture_webp', 'KHR_mesh_quantization', 'KHR_texture_transform',
  'KHR_materials_emissive_strength', 'KHR_materials_specular', 'KHR_materials_ior', 'KHR_materials_unlit',
  'KHR_materials_clearcoat', 'KHR_materials_sheen', 'KHR_materials_transmission', 'KHR_materials_volume',
  'KHR_materials_iridescence', 'KHR_materials_anisotropy', 'KHR_materials_dispersion',
  'KHR_materials_diffuse_transmission', 'KHR_materials_variants']);
const NEEDS_DECODER = ['KHR_draco_mesh_compression', 'EXT_meshopt_compression', 'KHR_meshopt_compression',
  'KHR_texture_basisu', 'EXT_texture_avif'];
// the bundled meshopt decoder (meshoptimizer's plain-JavaScript reference decoder, npm meshoptimizer 1.3.0, unmodified:
// no WASM, so the page's CSP needs no 'wasm-unsafe-eval', and no worker) reads these, for the Save Garage assets only
const DECODED = new Set(['EXT_meshopt_compression']);

export class ModelError extends Error {
  constructor(code, detail) { super(detail || code); this.code = code; }
}

// a glTF binary Save Garage may show: throws ModelError('bad') if not. meshopt: true lets EXT_meshopt_compression
// through, for the Save Garage assets only (the web3d export is meshopt-compressed; the decoder is bundled, above)
export function checkGlb(buf, {meshopt = false} = {}) {
  const bad = why => { throw new ModelError('bad', why); };
  if (!(buf instanceof ArrayBuffer) || buf.byteLength < 28) bad('too short');
  const v = new DataView(buf);
  if (v.getUint32(0, true) !== 0x46546c67 || v.getUint32(4, true) !== 2 || v.getUint32(8, true) !== buf.byteLength) bad('not glTF 2.0');
  const len = v.getUint32(12, true);
  if (v.getUint32(16, true) !== 0x4e4f534a || 20 + len > buf.byteLength) bad('no JSON chunk');
  let j;
  try { j = JSON.parse(new TextDecoder('utf-8', {fatal: true}).decode(new Uint8Array(buf, 20, len))); } catch { bad('JSON chunk'); }
  if (!j || typeof j !== 'object' || !String(j.asset?.version || '').startsWith('2.')) bad('asset version');
  const used = new Set([...(j.extensionsUsed || []), ...(j.extensionsRequired || [])]);
  const decoded = x => meshopt && DECODED.has(x);
  if (NEEDS_DECODER.some(x => used.has(x) && !decoded(x))) bad('needs a decoder');
  if ((j.extensionsRequired || []).some(x => !OK_REQUIRED.has(x) && !decoded(x))) bad('required extension');
  for (const k of ['buffers', 'images']) for (const x of j[k] || []) if (!x || typeof x !== 'object' || 'uri' in x) bad(`${k} with a URI`);
  for (const x of j.images || []) if (!('bufferView' in x)) bad('image outside the file');
  return true;
}

// the files read lately, newest last, up to CACHE_BYTES: putting a garment back on (or opening the same outfit again)
// doesn't fetch it again. The bytes only: every use parses its own copy of the model
const CACHE_BYTES = 48 << 20, cache = new Map();
let cached = 0;
function remember(key, buf) {
  if (buf.byteLength > CACHE_BYTES / 4) return;
  if (cache.has(key)) { cached -= cache.get(key).byteLength; cache.delete(key); }
  cache.set(key, buf); cached += buf.byteLength;
  for (const [k, b] of cache) { if (cached <= CACHE_BYTES) break; cache.delete(k); cached -= b.byteLength; }
}
export function forget() { cache.clear(); cached = 0; }

// the bytes of a model, with progress (got, total); credentials only for this server's own address
export async function fetchModel(src, opts = {}) {
  if (src instanceof ArrayBuffer) return src;
  const key = new URL(src.url, location.href).href, hit = cache.get(key);
  if (hit) { cache.delete(key); cache.set(key, hit); opts.onProgress?.(hit.byteLength, hit.byteLength); return hit; }
  const buf = await download(src, opts);
  remember(key, buf);
  return buf;
}
async function download(src, {onProgress, signal} = {}) {
  const url = new URL(src.url, location.href);
  const same = url.origin === location.origin;
  let r;
  try {
    r = await fetch(url.href, {credentials: same ? 'same-origin' : 'omit', referrerPolicy: 'no-referrer', mode: same ? 'same-origin' : 'cors', signal});
  } catch (e) {
    if (e?.name === 'AbortError') throw e;
    throw new ModelError('offline', String(e?.message || e));
  }
  if (!r.ok) {
    let code = '';
    try { code = (await r.json()).error || ''; } catch { /* a file host's own error page */ }
    throw new ModelError(code === 'models3d_off' ? 'off' : r.status === 404 || code === 'models3d_unknown' ? 'none'
      : code === 'models3d_bad' ? 'bad' : code === 'models3d_too_large' ? 'large' : 'offline', `HTTP ${r.status}`);
  }
  const total = Number(r.headers.get('Content-Length')) || src.size || 0;
  if (total > MAX_BYTES) throw new ModelError('large');
  if (!r.body || !onProgress) return r.arrayBuffer();
  const reader = r.body.getReader(), parts = [];
  let got = 0;
  for (;;) {
    const {done, value} = await reader.read();
    if (done) break;
    got += value.byteLength;
    if (got > MAX_BYTES) { reader.cancel(); throw new ModelError('large'); }
    parts.push(value);
    onProgress(got, total);
  }
  const out = new Uint8Array(got);
  let at = 0;
  for (const p of parts) { out.set(p, at); at += p.byteLength; }
  return out.buffer;
}

export const disposeTree = root => root?.traverse(o => {
  if (o.geometry && !o.geometry.userData?.sgCached) o.geometry.dispose();
  for (const m of [].concat(o.material || [])) {
    for (const v of Object.values(m)) if (v && v.isTexture && !v.userData?.sgCached) v.dispose();
    m.dispose();
  }
});
export function shareTree(root) {
  root?.traverse(o => {
    if (o.geometry) o.geometry.userData.sgCached = true;
    for (const m of [].concat(o.material || [])) for (const v of Object.values(m)) if (v && v.isTexture) v.userData.sgCached = true;
  });
  return root;
}
export function shareGeometry(root) {
  root?.traverse(o => {
    if (!o.isMesh || !o.geometry || o.geometry.userData?.sgShell || o.geometry.isInstancedBufferGeometry) return;
    const a = o.geometry, g = new THREE.BufferGeometry();
    if (a.index) g.setIndex(new THREE.BufferAttribute(a.index.array.slice(), 1));
    for (const [k, v] of Object.entries(a.attributes)) g.setAttribute(k, v);
    g.morphAttributes = a.morphAttributes; g.morphTargetsRelative = a.morphTargetsRelative;
    for (const x of a.groups) g.addGroup(x.start, x.count, x.materialIndex);
    g.boundingBox = a.boundingBox; g.boundingSphere = a.boundingSphere;
    g.userData = {sgShell: true};
    o.geometry = g;
  });
  return root;
}
export function copyScene(obj) {
  const c = obj.clone(true);
  c.traverse(o => { if (o.material) o.material = Array.isArray(o.material) ? o.material.map(m => m.clone()) : o.material.clone(); });
  const map = new Map(), a = [], b = [];
  obj.traverse(o => a.push(o));
  c.traverse(o => b.push(o));
  if (a.length === b.length) a.forEach((o, i) => map.set(o, b[i]));
  for (const o of b) if (o.isSkinnedMesh && o.skeleton) {
    const bones = o.skeleton.bones.map(x => map.get(x) || x);
    if (bones.some((x, i) => x !== o.skeleton.bones[i])) o.bind(new THREE.Skeleton(bones, o.skeleton.boneInverses), o.bindMatrix);
  }
  return c;
}
export const STUDIO_PANELS = Object.freeze([
  {az: -42, el: 28, w: 1.7, h: 2.1, c: [1, 0.98, 0.95], i: 7},
  {az: 55, el: 8, w: 2.6, h: 2.2, c: [0.86, 0.92, 1], i: 1.7},
  {az: -135, el: 18, w: 0.55, h: 2.4, c: [0.7, 0.82, 1], i: 4.5},
  {az: 138, el: 16, w: 0.55, h: 2.4, c: [1, 0.8, 0.68], i: 3.8},
  {az: 0, el: 78, w: 1.6, h: 1.6, c: [1, 1, 1], i: 1.6},
]);
function studioRoom() {
  const scene = new THREE.Scene();
  const box = new THREE.Mesh(new THREE.BoxGeometry(12, 8, 12), new THREE.MeshBasicMaterial({color: new THREE.Color(0.03, 0.032, 0.038), side: THREE.BackSide}));
  box.position.y = 2.5;
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(12, 12), new THREE.MeshBasicMaterial({color: new THREE.Color(0.05, 0.05, 0.055)}));
  floor.rotation.x = -Math.PI / 2; floor.position.y = -1.4;
  scene.add(box, floor);
  for (const p of STUDIO_PANELS) {
    const a = THREE.MathUtils.degToRad(p.az), e = THREE.MathUtils.degToRad(p.el), d = 4.2;
    const m = new THREE.Mesh(new THREE.PlaneGeometry(p.w, p.h), new THREE.MeshBasicMaterial({color: new THREE.Color(...p.c).multiplyScalar(p.i), side: THREE.DoubleSide}));
    m.position.set(Math.sin(a) * Math.cos(e) * d, Math.sin(e) * d, Math.cos(a) * Math.cos(e) * d);
    m.lookAt(0, 0, 0);
    scene.add(m);
  }
  return scene;
}
const meshesOf = root => { const out = []; root?.traverse(o => { if (o.isMesh) out.push(o); }); return out; };
const matName = m => String(m?.name || '');
// each mesh its own materials, so a tint or a paint never reaches another piece that shared one
function ownMaterials(root) {
  for (const o of meshesOf(root)) {
    if (o.userData.sgOwn) continue;
    o.material = Array.isArray(o.material) ? o.material.map(m => m.clone()) : o.material.clone();
    for (const m of [].concat(o.material)) if (m.color) m.userData.sgBase = m.color.clone();
    o.userData.sgOwn = true;
  }
}
function colourOf(rgb) {
  if (rgb == null || rgb === '') return null;
  const c = new THREE.Color();
  if (Array.isArray(rgb)) c.setRGB(rgb[0] / 255, rgb[1] / 255, rgb[2] / 255, THREE.SRGBColorSpace);
  else if (/^#[0-9a-f]{6}$/i.test(String(rgb))) c.set(String(rgb));
  else throw new ModelError('bad', 'colour');
  return c;
}
function tintTree(root, rgb, test = () => true) {
  const c = colourOf(rgb);
  ownMaterials(root);
  for (const o of meshesOf(root)) for (const m of [].concat(o.material)) {
    if (!m.color || !test(matName(m))) continue;
    m.color.copy(c || m.userData.sgBase || new THREE.Color(1, 1, 1));
    if (!m.map && /hair/i.test(matName(m))) {
      if ('roughness' in m) m.roughness = Math.max(m.roughness ?? 0.72, 0.72);
      if ('metalness' in m) m.metalness = 0;
    }
    m.needsUpdate = true;
  }
}

// a phone, a small screen or a connection the browser says is slow or metered: the light settings
export function lowEnd() {
  const c = typeof navigator !== 'undefined' ? navigator.connection : null;
  return !!(c && (c.saveData || /(?:^|-)(?:2g|3g)$/.test(String(c.effectiveType || ''))))
    || (typeof matchMedia === 'function' && matchMedia('(max-width: 720px), (pointer: coarse)').matches);
}

// the graphics driver's name, where the browser tells it (for Simple on a driver that draws in software)
function gpuName(gl) {
  try {
    const x = gl.getExtension('WEBGL_debug_renderer_info');
    return String(gl.getParameter(x ? x.UNMASKED_RENDERER_WEBGL : gl.RENDERER) || '');
  } catch { return ''; }
}
// a picture made smaller for Simple: at most max pixels a side (the shape kept), drawn into a canvas once loaded
export function shrinkTexture(tex, max) {
  const im = tex?.image, w = im?.naturalWidth || im?.width || 0, h = im?.naturalHeight || im?.height || 0;
  if (!w || !h || Math.max(w, h) <= max || typeof document === 'undefined') return false;
  const k = max / Math.max(w, h), c = document.createElement('canvas');
  c.width = Math.max(1, Math.round(w * k)); c.height = Math.max(1, Math.round(h * k));
  try { c.getContext('2d').drawImage(im, 0, 0, c.width, c.height); } catch { return false; }
  tex.image = c;
  tex.needsUpdate = true;
  return true;
}

// ---- BACKDROPS (1.53.0): the game's own rooms around the subject, from the Save Garage assets (manifest.json
// "backdrops", tools' web3d export of two interiors, meshopt-compressed like the other files): the Y hotel safehouse's
// walk-in wardrobe, where the game's outfit menu stands the player, behind a character or a garment, and a mod shop's
// workshop around a car. Each file is cut into chunks (floor, ceiling, twelve slices around the spot in two rings), and
// the slices between the camera and the subject are hidden as it turns (a cut-away), so the whole room never blocks
// the view. The backdrop is fetched only after the model is on show, and anything wrong with it (no entry, offline, a
// bad file) leaves the plain background, silently. "Simple background" (a button over the view, remembered in
// localStorage) keeps the plain one: on by default with Data Saver, and on a phone or small screen whose first frames
// with the room are slow. Nothing in it moves, so reduced motion changes nothing here.
let backdropsOf = () => null;
// app.js: before a heavy load (the game room), guard(kind) answers a function to call once it is over (the page keeps
// its unsaved edits and marks the load, ui/quality3d.js begin())
let guardOf = () => () => {};
export function setGuard(f) { guardOf = typeof f === 'function' ? f : () => () => {}; }
const SIMPLE_TEX = 512;                   // Simple: no picture larger than this a side
const Q3 = () => (typeof window !== 'undefined' && window.SGQuality3D) || null;
// app.js: a function giving {wardrobe: src, garage: src} (manifest.json's backdrops), read each time a view is framed
export function setBackdrops(get) { backdropsOf = typeof get === 'function' ? get : () => get || null; }
const BD_PREF = 'sg.backdrop';            // '1' simple (picked), '0' the room (picked), 'auto' simple after slow frames
function bdPref() { try { return localStorage.getItem(BD_PREF) || ''; } catch { return ''; } }
function bdSetPref(v) { try { localStorage.setItem(BD_PREF, v); } catch { /* private mode: this page only */ } }
const saveData = () => !!(typeof navigator !== 'undefined' && navigator.connection?.saveData);
export function simpleBackground() { const p = bdPref(); return p === '1' || p === 'auto' || (!p && saveData()); }
// per room: the clear colour around it, image-based light, the studio lights' colour and strength, the room's lamps
// (point lights from the file's own, hd only) and how much the room's materials are toned down, so the subject (lit by
// the key and a rim light) stays the brightest thing in view
const BD_LOOK = {
  wardrobe: {bg: 0x0c0806, env: 0.38, key: [0xffe6cc, 2.3], fill: [0xffd9b0, 0.5], rim: [0xffcf9a, 1.9], lamps: 3, lamp: 2.2, tone: 0.78},
  garage: {bg: 0x0a0b0d, env: 0.62, key: [0xffffff, 1.25], fill: [0xe4ecff, 0.35], rim: [0xd2deff, 0.8], lamps: 2, lamp: 6, tone: 0.82},
};
// where a lone garment's body would stand: the floor under the skeleton's root, in the files' body space
const BODY_FLOOR = -1.03;

// a body mesh's or a garment's layer mask: 64 hex digits, bit n-1 for region n, highest digit first
function maskBits(mask) {
  const out = new Uint8Array(256);
  if (typeof mask !== 'string' || !/^[0-9a-f]{1,64}$/i.test(mask)) return out;
  for (let n = 1; n < 256; n++) {
    const bit = n - 1, i = bit >> 2;
    if (i < mask.length && (parseInt(mask[mask.length - 1 - i], 16) >> (bit & 3)) & 1) out[n] = 1;
  }
  return out;
}
const sameRest = (a, b) => a.position.distanceTo(b.position) < 1e-3 && a.scale.distanceTo(b.scale) < 1e-3
  && Math.abs(a.quaternion.dot(b.quaternion)) > 0.99999;
const HIGHLIGHT = new THREE.Color(0.22, 0.42, 1);

export class Viewer {
  // host: the element the canvas goes in. onChange(): after anything is drawn differently (for the page's status)
  // view: the direction the camera looks from, [x, y, z] (vehicles face -z, so they are looked at from the front)
  // quality: 'hd' (full pixel ratio, sharper shadows) or 'web' (phones). spin: turn slowly on its own (a turntable)
  // backdrop: 'wardrobe', 'garage' or null, the game room drawn around the subject (BACKDROPS below); a viewer with a
  // floor gets the wardrobe unless it says otherwise
  constructor(host, {onChange, view = [0.55, 0.28, 1], quality, spin = false, lights = 'studio', floor = true, backdrop} = {}) {
    this.host = host;
    this.view = new THREE.Vector3(...view).normalize();
    this.onChange = onChange || (() => {});
    this.quality = quality === 'simple' || quality === 'web' ? quality : quality !== 'hd' && lowEnd() ? 'web' : 'hd';
    let renderer;
    try {
      renderer = new THREE.WebGLRenderer({antialias: this.quality !== 'simple', alpha: true, preserveDrawingBuffer: true, powerPreference: this.quality === 'hd' ? 'default' : 'low-power'});
    } catch (e) { throw new ModelError('webgl', String(e?.message || e)); }
    if (!renderer.getContext()) throw new ModelError('webgl');
    // a driver that draws in software: Simple, unless the player picked a quality themselves
    this.gpu = gpuName(renderer.getContext());
    this.software = !!Q3()?.softwareGpu(this.gpu);
    if (this.software && this.quality === 'web' && !Q3()?.picked()) this.quality = 'simple';
    // the context taken away (graphics memory ran out): stop drawing and tell the page (CONTEXT LOSS above)
    this.lost = false;
    this.onLost = e => {
      e.preventDefault();
      if (this.disposing || this.lost) return;
      this.lost = true;
      cancelAnimationFrame(this.raf); this.raf = 0;
      if (this.bd) { this.bd.job++; cancelAnimationFrame(this.bd.timer); }
      try { host.dispatchEvent(new CustomEvent('sg-3d-lost', {bubbles: true, detail: {quality: this.quality}})); } catch { /* no DOM events */ }
    };
    renderer.domElement.addEventListener('webglcontextlost', this.onLost);
    renderer.setPixelRatio(this.quality === 'simple' ? 1 : Math.min(window.devicePixelRatio || 1, this.quality === 'hd' && !lowEnd() ? 2 : 1.5));
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.0;
    renderer.shadowMap.enabled = floor;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    renderer.domElement.setAttribute('aria-hidden', 'true');
    renderer.domElement.tabIndex = -1;
    host.append(renderer.domElement);
    this.renderer = renderer;
    this.anisotropy = this.quality === 'simple' ? 1 : Math.min(renderer.capabilities.getMaxAnisotropy?.() || 1, this.quality === 'hd' ? 8 : 4);
    this.scene = new THREE.Scene();
    // image-based light: three.js's room, made here (no picture downloaded), prefiltered once per viewer
    const pmrem = new THREE.PMREMGenerator(renderer);
    const room = new RoomEnvironment();
    this.envMap = pmrem.fromScene(room, 0.04).texture;
    room.traverse(o => { o.geometry?.dispose(); o.material?.dispose?.(); });
    pmrem.dispose();
    this.scene.environment = this.envMap;
    this.camera = new THREE.PerspectiveCamera(30, 1, 0.01, 1000);
    // three-point studio lights; the key casts the floor's shadow
    this.lights = new THREE.Group();
    this.key = new THREE.DirectionalLight(0xfff4e8, 2.2);
    this.key.position.set(2.2, 4.2, 3.2);
    this.key.castShadow = floor;
    const sm = {hd: 2048, web: 1024, simple: 512}[this.quality];
    this.key.shadow.mapSize.set(sm, sm);
    this.key.shadow.bias = -0.0004;
    this.key.shadow.normalBias = 0.02;
    this.key.shadow.radius = 4;
    this.fill = new THREE.DirectionalLight(0xdfe8ff, 0.7); this.fill.position.set(-3.5, 1.6, 2);
    this.rim = new THREE.DirectionalLight(0xc8d6ff, 1.4); this.rim.position.set(-1.5, 3, -4);
    this.lights.add(this.key, this.key.target, this.fill, this.rim);
    this.scene.add(this.lights);
    this.ground = null;                   // a shadow-catching floor under a character or a piece
    if (floor) {
      this.ground = new THREE.Mesh(new THREE.CircleGeometry(1, 64), new THREE.ShadowMaterial({opacity: 0.32}));
      this.ground.rotation.x = -Math.PI / 2;
      this.ground.receiveShadow = true;
      this.ground.visible = false;
      this.scene.add(this.ground);
    }
    this.setLights(lights, false);
    this.root = new THREE.Group();
    this.scene.add(this.root);
    this.charPackGrp = new THREE.Group();
    this.scene.add(this.charPackGrp);
    this._charPackJob = 0;
    this._charPackCfg = null;
    this.controls = new OrbitControls(this.camera, renderer.domElement);
    this.controls.enableDamping = false;
    this.controls.enablePan = false;
    this.controls.autoRotateSpeed = 1.6;
    this.controls.addEventListener('change', () => this.render());
    // a model's file holds every resource; anything else it might name is refused here as well
    const manager = new THREE.LoadingManager();
    manager.setURLModifier(u => (/^(blob|data):/.test(u) ? u : 'data:,'));
    this.loader = new GLTFLoader(manager);
    this.loader.setMeshoptDecoder(MeshoptDecoder);
    // pictures as <img> (img-src blob:) rather than fetch() + createImageBitmap, which needs connect-src blob:
    this.loader.register(parser => { parser.textureLoader = new THREE.TextureLoader(parser.options.manager); return {name: 'sg_img'}; });
    this.slots = new Map();               // slot -> {root, tint, bound, layer, hides}
    this.base = null;                     // {root, bones: Map name -> Bone, rest: Map name -> [p, q, s], layers}
    this.vehicle = null;                  // {root, paint: [name parts], colour}
    this.parts = new Map();               // vehicle part name -> root
    this.lit = null;                      // the highlighted slot
    this.home = null;                     // the framed view, for reset()
    this.raf = 0;
    this.ro = new ResizeObserver(() => this.resize());
    this.ro.observe(host);
    this.resize();
    if (spin) this.setSpin(true);
    this.bdInit(backdrop === undefined ? (floor ? 'wardrobe' : null) : backdrop);
  }

  // ---- loading. meshopt: the file is one of the Save Garage assets (fetched from the assets address, never from GTA VI
  // Explorer), so a meshopt-compressed one is decoded
  async parse(buf, {meshopt = false} = {}) {
    checkGlb(buf, {meshopt});
    const gltf = await new Promise((res, rej) => this.loader.parse(buf, '', res, e => rej(new ModelError('bad', String(e?.message || e)))));
    return this.prepare(gltf.scene);
  }
  async open(src, opts) { return this.parse(await fetchModel(src, opts), {meshopt: !!src?.meshopt}); }
  // shadows, sharper textures at an angle, and the room's light on every material. Strand hair (line segments, one
  // pixel wide in WebGL) becomes strands of a real width, with the file's own colours
  prepare(obj) {
    const lines = [];
    obj.traverse(o => { if ((o.isLineSegments || o.isLine) && !o.isLineSegments2) lines.push(o); });
    for (const o of lines) {
      const g = o.geometry, pos = g.getAttribute('position'), col = g.getAttribute('color');
      if (!pos) continue;
      const idx = g.index ? g.index.array : null, n = idx ? idx.length : pos.count;
      const seg = o.isLineSegments ? n - (n % 2) : Math.max(0, (n - 1) * 2);
      const at = k => (idx ? idx[k] : k), order = i => (o.isLineSegments ? at(i) : at((i >> 1) + (i & 1)));
      const P = new Float32Array(seg * 3), C = new Float32Array(seg * 3);
      for (let i = 0; i < seg; i++) {
        const v = order(i);
        P[i * 3] = pos.getX(v); P[i * 3 + 1] = pos.getY(v); P[i * 3 + 2] = pos.getZ(v);
        if (col) { C[i * 3] = col.getX(v); C[i * 3 + 1] = col.getY(v); C[i * 3 + 2] = col.getZ(v); }
      }
      let len = 0;
      for (let i = 0; i + 1 < seg; i += 2) len += Math.hypot(P[i * 3 + 3] - P[i * 3], P[i * 3 + 4] - P[i * 3 + 1], P[i * 3 + 5] - P[i * 3 + 2]);
      len /= Math.max(1, seg / 2);                 // brows and lashes have short segments: thinner strands
      const lg = new LineSegmentsGeometry();
      lg.setPositions(P);
      if (col) lg.setColors(C);
      const mat = new LineMaterial({color: col ? 0xffffff : 0x2a1a10, vertexColors: !!col, worldUnits: true,
        linewidth: /lash/i.test(o.name) ? 0.00025 : /brow/i.test(o.name) ? 0.0004
          : Math.max(0.00025, Math.min(this.quality === 'hd' ? 0.0011 : 0.0016, len * 0.12)), alphaToCoverage: false});
      mat.resolution.set(Math.max(1, this.host.clientWidth), Math.max(1, this.host.clientHeight));
      const ribbon = new LineSegments2(lg, mat);
      ribbon.name = o.name;
      ribbon.position.copy(o.position); ribbon.quaternion.copy(o.quaternion); ribbon.scale.copy(o.scale);
      o.parent.add(ribbon);
      o.parent.remove(o);
      g.dispose(); [].concat(o.material || []).forEach(m => m.dispose());
    }
    const small = new Set();
    obj.traverse(o => {
      if (o.isMesh) {
        o.castShadow = true;
        o.receiveShadow = true;
        for (const m of [].concat(o.material || [])) {
          if (this.quality === 'simple') for (const v of Object.values(m)) if (v?.isTexture && !small.has(v)) { small.add(v); shrinkTexture(v, SIMPLE_TEX); }
          for (const k of ['map', 'normalMap', 'roughnessMap', 'metalnessMap', 'aoMap', 'specularIntensityMap', 'specularColorMap']) if (m[k]) m[k].anisotropy = this.anisotropy;
          if ('envMapIntensity' in m) m.envMapIntensity = 1;
        }
      }
    });
    return obj;
  }

  clear() {
    for (const c of [...this.root.children]) { this.root.remove(c); disposeTree(c); }
    if (this.charPackGrp) {
      this._charPackJob++;
      for (const c of [...this.charPackGrp.children]) { this.charPackGrp.remove(c); disposeTree(c); }
    }
    this.slots.clear(); this.parts.clear();
    this.base = null; this.vehicle = null; this.lit = null;
  }

  // Lightweight streamed studio backdrop behind transparent WebGL canvas (zero VRAM - great for Light/Balanced 3D)
  setBackdropImage(url = '') {
    if (!this.host) return;
    const clean = String(url || '').trim();
    if (clean && /^(?:\/api\/studio\/scene\/|\/studio\/scenes\/)/.test(clean)) {
      this.host.style.backgroundImage = `url("${clean}")`;
      this.host.style.backgroundSize = 'cover';
      this.host.style.backgroundPosition = 'center';
      this.host.style.backgroundRepeat = 'no-repeat';
      if (this.scene && !(this.bd?.on || this.sixGar?.on)) this.scene.background = null;
    } else {
      this.host.style.backgroundImage = '';
    }
    this.render();
  }

  // Studio lighting moods for Characters & Vehicles (Character & Boutique Studio Pack)
  setStudioRig(rig = 'studio') {
    const RIGS = {
      studio:      {key: [0xfff4e8, 2.2], fill: [0xdfe8ff, 0.7], rim: [0xc8d6ff, 1.4], env: 0.9},
      vice_neon:   {key: [0xfff0f8, 1.9], fill: [0x22d3ee, 1.05], rim: [0xff2f92, 2.2], env: 0.75},
      luxury_gold: {key: [0xffe4b8, 2.3], fill: [0xffd2a6, 0.65], rim: [0xf6c978, 1.8], env: 0.95},
      editorial:   {key: [0xffffff, 2.5], fill: [0xb8c7e0, 0.45], rim: [0xe2e8f0, 2.1], env: 0.72},
      club_night:  {key: [0xd8b4fe, 1.5], fill: [0x06b6d4, 0.95], rim: [0xec4899, 2.4], env: 0.55},
    };
    const r = RIGS[rig] || RIGS.studio;
    this._studioRig = rig;
    if (this.key) { this.key.color.setHex(r.key[0]); this.key.intensity = this.vehicle ? r.key[1] * 0.55 : r.key[1]; }
    if (this.fill) { this.fill.color.setHex(r.fill[0]); this.fill.intensity = this.vehicle ? r.fill[1] * 0.55 : r.fill[1]; }
    if (this.rim) { this.rim.color.setHex(r.rim[0]); this.rim.intensity = this.vehicle ? r.rim[1] * 0.55 : r.rim[1]; }
    if (this.scene && !(this.bd?.on || this.sixGar?.on)) this.scene.environmentIntensity = r.env;
    this.render();
  }

  // Mount Character & Boutique Studio Pack (3D neon turntable pedestal + lighting rig + streamed backdrop)
  async setCharacterPack(cfg = {}) {
    this._charPackCfg = cfg || {};
    if (cfg.rig) this.setStudioRig(cfg.rig);
    if ('backdropUrl' in cfg) this.setBackdropImage(cfg.backdropUrl || '');
    if (!this.charPackGrp) return;
    const job = ++this._charPackJob;
    for (const c of [...this.charPackGrp.children]) { this.charPackGrp.remove(c); disposeTree(c); }
    if (!cfg.pedestal) { this.render(); return; }
    try {
      const obj = await this.open({url: '/api/assets3d/packs/file/glb/studio_pedestal.glb?v=2', meshopt: false});
      if (job !== this._charPackJob || !this.renderer || this.disposing) { disposeTree(obj); return; }
      const ringCol = colourOf(cfg.pedestalColor || ({vice_neon: '#ff2f92', luxury_gold: '#e8c488', editorial: '#e2e8f0', club_night: '#a855f7'}[cfg.rig] || '#38bdf8'));
      obj.traverse(o => {
        if (!o.isMesh) return;
        o.receiveShadow = true;
        for (const m of [].concat(o.material || [])) {
          if (/pedestal_ring_glow/i.test(matName(m)) && ringCol) {
            if (m.color) m.color.copy(ringCol);
            if (m.emissive) { m.emissive.copy(ringCol); m.emissiveIntensity = 2.6; }
          }
        }
      });
      if (this.root.children.length) {
        this.root.updateMatrixWorld(true);
        const box = new THREE.Box3().setFromObject(this.root, true);
        if (!box.isEmpty()) {
          const c = box.getCenter(new THREE.Vector3());
          obj.position.set(c.x, box.min.y, c.z);
        }
      }
      this.charPackGrp.add(obj);
      this.render();
    } catch { /* pedestal optional */ }
  }

  async show(src, opts) {
    const obj = await this.open(src, opts);
    this.clear();
    this.root.add(obj);
    this.frame();
    return obj;
  }

  // ---- characters
  // meshLayers: {mesh name prefix (the drawable's GUID): layer hash}, which of the other pieces' masks cover each mesh.
  // src may be a single model source or an array of sources (multi-part character base: head, eyes, body_hand, body_feet).
  async loadBase(src, {meshLayers = {}, defer = false, ...opts} = {}) {
    let obj;
    if (Array.isArray(src)) {
      const parts = await Promise.all(src.map(s => this.open(s, opts)));
      if (opts.signal?.aborted) { for (const p of parts) disposeTree(p); throw new DOMException('aborted', 'AbortError'); }
      obj = new THREE.Group();
      obj.name = 'char-base';
      parts.forEach((p, idx) => {
        const s = src[idx];
        const isSkin = !!(s?.skin || (typeof s?.url === 'string' && /body_(?:hand|feet)/i.test(s.url)));
        if (isSkin) {
          ownMaterials(p);
          for (const o of meshesOf(p)) for (const m of [].concat(o.material)) {
            m.polygonOffset = true;
            m.polygonOffsetFactor = 2;
            m.polygonOffsetUnits = 2;
            m.needsUpdate = true;
          }
        }
        obj.add(p);
      });
    } else {
      obj = await this.open(src, opts);
      if (opts.signal?.aborted) { disposeTree(obj); throw new DOMException('aborted', 'AbortError'); }
    }
    this.useBase(obj, {meshLayers, defer});
    return obj;
  }
  useBase(obj, {meshLayers = {}, defer = false} = {}) {
    this.clear();
    const bones = new Map(), rest = new Map();
    obj.traverse(o => {
      if (!o.isBone || bones.has(o.name)) return;
      bones.set(o.name, o);
      rest.set(o.name, [o.position.clone(), o.quaternion.clone(), o.scale.clone()]);
    });
    for (const o of meshesOf(obj)) {
      const k = Object.keys(meshLayers).find(g => o.name.startsWith(g));
      if (k) o.userData.sgLayer = meshLayers[k];
    }
    if (defer) obj.visible = false;
    this.root.add(obj);
    this.base = {root: obj, bones, rest, pose: null};
    if (!defer) this.frame();
    return obj;
  }
  hideBase(test) {
    if (!this.base) return 0;
    let n = 0;
    for (const o of meshesOf(this.base.root)) {
      const hide = [].concat(o.material).some(m => test(matName(m)));
      o.userData.sgHidden = hide;
      o.visible = !hide;
      n += hide ? 1 : 0;
    }
    this.render();
    return n;
  }
  // a skinned piece's meshes take the base's bones of the same names. A bone the base lacks, or one whose rest pose
  // differs (a garment's own rig bones), is copied under the matching parent, so it follows the body. false: no base,
  // or nothing skinned
  bindToBase(obj) {
    if (!this.base) return false;
    const skinned = meshesOf(obj).filter(o => o.isSkinnedMesh);
    if (!skinned.length) return false;
    const B = this.base.bones, root = B.get('SKEL_ROOT') || this.base.root, mine = new Map(), grafted = [];
    // b: a joint, or a node above one (a parent the file keeps as a plain node because no vertex uses it)
    const pick = b => {
      if (mine.has(b)) return mine.get(b);
      const shared = B.get(b.name);
      if (b.name === 'SKEL_ROOT' && shared) { mine.set(b, shared); return shared; }
      const up = b.parent && !b.parent.isScene && b.parent !== obj && b.parent.parent ? b.parent : null;
      const par = up ? pick(up) : null;
      if (shared && (!par || (sameRest(shared, b) && par === shared.parent))) { mine.set(b, shared); return shared; }
      const nb = new THREE.Bone();
      nb.name = b.name;
      nb.position.copy(b.position); nb.quaternion.copy(b.quaternion); nb.scale.copy(b.scale);
      nb.userData.sgRest = [nb.position.clone(), nb.quaternion.clone(), nb.scale.clone()];
      (par || root).add(nb);
      grafted.push(nb);
      mine.set(b, nb);
      return nb;
    };
    for (const o of skinned) {
      const bones = o.skeleton.bones.map(pick);
      o.bind(new THREE.Skeleton(bones, o.skeleton.boneInverses.map(m => m.clone())), o.bindMatrix);
    }
    obj.userData.sgGrafted = grafted;
    if (this.base.pose) this.poseGrafted(grafted, this.base.pose.bones || {});
    return true;
  }
  // a piece's own copies of body bones (same name, another rest pose) take the body shape's change of that bone
  poseGrafted(list, pose) {
    const rest = this.base.rest, q = new THREE.Quaternion();
    for (const b of list) {
      const [p0, q0, s0] = b.userData.sgRest || [];
      if (!p0) continue;
      b.position.copy(p0); b.quaternion.copy(q0); b.scale.copy(s0);
      const x = pose[b.name], r = rest.get(b.name);
      if (!x || !r) continue;
      if (Array.isArray(x.t) && x.t.length === 3) b.position.add(new THREE.Vector3().fromArray(x.t).sub(r[0]));
      if (Array.isArray(x.r) && x.r.length === 4) b.quaternion.premultiply(q.fromArray(x.r).normalize().multiply(r[1].clone().invert()));
      if (Array.isArray(x.s) && x.s.length === 3) b.scale.multiply(new THREE.Vector3().fromArray(x.s).divide(r[2]));
    }
  }
  async setSlot(slot, src, {tint = null, layer = '', hides = [], fabric = false, defer = false, ...opts} = {}) {
    const obj = await this.open(src, opts);
    if (opts.signal?.aborted) { disposeTree(obj); throw new DOMException('aborted', 'AbortError'); }
    return this.putSlot(slot, obj, {tint, layer, hides, fabric, defer});
  }
  setStance(stance, draw = true) {
    if (!this.base) return false;
    this.base.stance = stance && typeof stance.bones === 'object' ? stance : null;
    this.posed();
    if (this.slots.size) this.cull(false);
    if (draw) this.render();
    return true;
  }
  posed() {
    this.base.llPoseN = (this.base.llPoseN || 0) + 1;
    const {bones, rest, pose, stance} = this.base, list = pose && typeof pose.bones === 'object' ? pose.bones : {};
    for (const [name, b] of bones) { const r = rest.get(name); b.position.copy(r[0]); b.quaternion.copy(r[1]); b.scale.copy(r[2]); }
    const num = v => Array.isArray(v) && v.every(Number.isFinite);
    for (const [name, x] of Object.entries(list)) {
      const b = bones.get(name);
      if (!b || !x) continue;
      if (num(x.t) && x.t.length === 3) b.position.fromArray(x.t);
      if (num(x.r) && x.r.length === 4) b.quaternion.fromArray(x.r).normalize();
      if (num(x.s) && x.s.length === 3) b.scale.fromArray(x.s);
    }
    const q = new THREE.Quaternion();
    for (const [name, x] of Object.entries(stance?.bones || {})) {
      const b = bones.get(name);
      if (!b || !x) continue;
      if (num(x.r) && x.r.length === 4) b.quaternion.multiply(q.fromArray(x.r).normalize());
      if (num(x.t) && x.t.length === 3) b.position.add(new THREE.Vector3().fromArray(x.t));
    }
    for (const sl of this.slots.values()) if (sl.root?.userData?.sgGrafted) this.poseGrafted(sl.root.userData.sgGrafted, list);
    this.base.root.updateMatrixWorld(true);
  }
  renameSlot(from, to) {
    const s = this.slots.get(from);
    if (!s || from === to) return false;
    this.removeSlot(to, false);
    this.slots.delete(from);
    this.slots.set(to, s);
    if (this.lit === from) this.lit = to;
    return true;
  }
  replaceBase(obj, {meshLayers = {}} = {}) {
    if (!this.base) return null;
    const old = meshesOf(this.base.root).filter(o => !this.isSlotMesh(o));
    const fresh = meshesOf(obj);
    for (const o of fresh) {
      const k = Object.keys(meshLayers).find(g => o.name.startsWith(g));
      o.userData.sgLayer = k ? meshLayers[k] : '';
      const was = old.find(x => x.name === o.name);
      if (was) o.userData.sgHidden = was.userData.sgHidden;
    }
    const wrap = new THREE.Group();
    for (const o of fresh) wrap.add(o);
    this.bindToBase(wrap);
    for (const o of fresh) this.base.root.add(o);
    obj.traverse(o => { if (o.isMesh && !fresh.includes(o)) disposeTree(o); });
    return {fresh, old};
  }
  isSlotMesh(o) {
    for (let p = o; p && p !== this.base?.root; p = p.parent) for (const s of this.slots.values()) if (s.root === p) return true;
    return false;
  }
  dropMeshes(list = []) {
    for (const o of list) { o.parent?.remove(o); disposeTree(o); }
    if (this.base) this.cull(false);
    this.render();
  }
  setTier(q) {
    if (!this.renderer || (q !== 'web' && q !== 'hd') || this.quality === 'simple' || this.quality === q) return false;
    this.quality = q;
    this.renderer.setPixelRatio(Math.min(devicePixelRatio || 1, q === 'hd' ? 2 : 1.5));
    this.anisotropy = Math.min(this.renderer.capabilities.getMaxAnisotropy?.() || 1, q === 'hd' ? 8 : 4);
    const sm = q === 'hd' ? 2048 : 1024;
    if (this.key?.shadow) { this.key.shadow.mapSize.set(sm, sm); this.key.shadow.map?.dispose(); this.key.shadow.map = null; }
    this.resize();
    return true;
  }
  studioEnv() {
    if (this.studioMap || !this.renderer) return this.studioMap || null;
    const pmrem = new THREE.PMREMGenerator(this.renderer), room = studioRoom();
    this.studioMap = pmrem.fromScene(room, 0.02).texture;
    room.traverse(o => { o.geometry?.dispose(); o.material?.dispose?.(); });
    pmrem.dispose();
    return this.studioMap;
  }
  // a parsed piece into a slot (setSlot, or the page's own loading of several at once)
  putSlot(slot, obj, {tint = null, layer = '', hides = [], fabric = false, defer = false} = {}) {
    this.removeSlot(slot, false);
    const bound = this.bindToBase(obj);
    (bound ? this.base.root : this.root).add(obj);
    for (const o of meshesOf(obj)) {
      o.userData.sgLayer = typeof layer === 'string' ? layer : '';
      if (fabric) {
        ownMaterials(o);
        for (const m of [].concat(o.material)) {
          if (!m.metalnessMap && typeof m.metalness === 'number' && m.metalness > 0.3) {
            m.metalness = 0.05;
            if (typeof m.roughness === 'number') m.roughness = Math.max(m.roughness, 0.72);
            m.needsUpdate = true;
          }
        }
      }
    }
    this.slots.set(slot, {root: obj, tint: null, bound, layer, hides: Array.isArray(hides) ? hides : []});
    if (tint != null) this.setTint(slot, tint, false);
    if (this.lit === slot) this.highlight(slot, false);
    if (defer) return obj;
    if (this.base) this.cull();
    if (!this.base && this.slots.size === 1) this.frame(); else this.render();
    return obj;
  }
  removeSlot(slot, draw = true) {
    const s = this.slots.get(slot);
    if (!s) return false;
    s.root.parent?.remove(s.root);
    for (const b of s.root.userData.sgGrafted || []) b.parent?.remove(b);
    disposeTree(s.root);
    this.slots.delete(slot);
    if (draw) { if (this.base) this.cull(); this.render(); }
    return true;
  }
  // the game's layer rule: a triangle of a mesh on layer L is hidden when its three vertices' regions (COLOR_1's first
  // byte) are all in the masks other worn pieces give for L. An inner garment the outer ones cover mostly goes whole,
  // so it can't poke through
  cull(draw = true) {
    const owners = [{root: this.base?.root, base: true}, ...[...this.slots.entries()].filter(([, s]) => !s.hidden).map(([k, s]) => ({...s, key: k}))];
    for (const own of owners) {
      if (!own.root) continue;
      for (const o of meshesOf(own.root)) {
        const g = o.geometry, layer = o.userData.sgLayer;
        if (!g.index) continue;
        if (!o.userData.sgIndex) o.userData.sgIndex = g.index.array.slice();
        const all = o.userData.sgIndex, reg = g.getAttribute('color_1');
        const masks = layer && reg ? owners.filter(x => x !== own).flatMap(x => (x.hides || []).filter(h => Array.isArray(h) && h[0] === layer).map(h => h[1])) : [];
        o.visible = o.userData.sgHidden !== true;
        if (!masks.length) { if (g.index.count !== all.length) g.setIndex(new THREE.BufferAttribute(all, 1)); continue; }
        const hide = new Uint8Array(256);
        for (const m of masks) { const b = maskBits(m); for (let n = 1; n < 256; n++) hide[n] |= b[n]; }
        const r = i => Math.round(reg.getX(i) * 255), keep = new (all.constructor)(all.length);
        let k = 0;
        for (let t = 0; t < all.length; t += 3) {
          const a = all[t], b = all[t + 1], c = all[t + 2];
          if (hide[r(a)] && hide[r(b)] && hide[r(c)]) continue;
          keep[k++] = a; keep[k++] = b; keep[k++] = c;
        }
        g.setIndex(new THREE.BufferAttribute(keep.slice(0, k), 1));
        if (!own.base && k < all.length * 0.5) o.visible = false;
      }
    }
    if (draw) this.render();
  }
  setTint(slot, rgb, draw = true) {
    const s = this.slots.get(slot);
    if (!s) return false;
    tintTree(s.root, rgb);
    s.tint = rgb ?? null;
    if (draw) this.render();
    return true;
  }
  // a body shape: per bone glTF TRS (absolute) over the rest pose; null goes back to the base's own shape
  setPose(pose, draw = true) {
    if (!this.base) return false;
    const {bones, rest} = this.base, list = pose && typeof pose.bones === 'object' ? pose.bones : {};
    for (const [name, b] of bones) { const r = rest.get(name); b.position.copy(r[0]); b.quaternion.copy(r[1]); b.scale.copy(r[2]); }
    const num = v => Array.isArray(v) && v.every(Number.isFinite);
    for (const [name, x] of Object.entries(list)) {
      const b = bones.get(name);
      if (!b || !x) continue;
      if (num(x.t) && x.t.length === 3) b.position.fromArray(x.t);
      if (num(x.r) && x.r.length === 4) b.quaternion.fromArray(x.r).normalize();
      if (num(x.s) && x.s.length === 3) b.scale.fromArray(x.s);
    }
    this.base.pose = pose || null;
    for (const sl of this.slots.values()) this.poseGrafted(sl.root.userData.sgGrafted || [], list);
    if (draw) this.render();
    return true;
  }
  // a piece hidden from view (a preview only: the outfit keeps it); the body under it shows again
  setHidden(slot, hidden, draw = true) {
    const s = this.slots.get(slot);
    if (!s || !!s.hidden === !!hidden) return false;
    s.hidden = !!hidden;
    s.root.visible = !hidden;
    if (this.base) this.cull(false);
    if (draw) this.render();
    return true;
  }
  // camera presets on a character: the whole body from four sides, or close on the face, torso, legs, feet or hands
  preset(name) {
    if (name === 'reset' || !this.base || !this.home) { this.reset(); return; }
    this.base.root.updateMatrixWorld(true);
    const at = n => { const b = this.base.bones.get(n); return b ? b.getWorldPosition(new THREE.Vector3()) : null; };
    const far = this.home.position.distanceTo(this.home.target), c = this.home.target.clone();
    const dirs = {front: [0, 0.08, 1], back: [0, 0.08, -1], left: [1, 0.08, 0], right: [-1, 0.08, 0]};
    let target = c, dir = dirs[name], dist = far;
    const close = {face: [['SKEL_Head'], 0.22, [0.15, 0.05, 1]], torso: [['SKEL_Spine3', 'SKEL_Spine2'], 0.5, [0.2, 0.05, 1]],
      legs: [['SKEL_L_Calf', 'SKEL_R_Calf'], 0.62, [0.2, 0.05, 1]], feet: [['SKEL_L_Foot', 'SKEL_R_Foot'], 0.34, [0.3, 0.35, 1]],
      hands: [['SKEL_R_Hand'], 0.3, [-0.55, 0.15, 1]]}[name];
    if (close) {
      const ps = close[0].map(at).filter(Boolean);
      if (ps.length) {
        target = ps.reduce((a, p) => a.add(p), new THREE.Vector3()).divideScalar(ps.length);
        if (name === 'legs' || name === 'feet') { const l = at('SKEL_L_Foot'), r = at('SKEL_R_Foot'); if (l && r) target.x = (l.x + r.x) / 2; }
        dist = far * close[1];
        dir = close[2];
      } else {
        // Static multi-part character base (no skeleton): aim by anatomical height ratio of the base bounding box
        const box = new THREE.Box3().setFromObject(this.base.root, true);
        if (box.isEmpty()) return;
        const h = box.max.y - box.min.y, w = box.max.x - box.min.x, cx = (box.min.x + box.max.x) / 2, cz = (box.min.z + box.max.z) / 2;
        const ratios = {face: [cx, 0.90, 0.24], torso: [cx, 0.67, 0.48], legs: [cx, 0.34, 0.58], feet: [cx, 0.08, 0.34], hands: [box.min.x + w * 0.14, 0.54, 0.32]}[name];
        if (!ratios) return;
        target = new THREE.Vector3(ratios[0], box.min.y + h * ratios[1], cz);
        dist = far * ratios[2];
        dir = close[2];
      }
    }
    if (!dir) return;
    this.controls.target.copy(target);
    this.camera.position.copy(target).addScaledVector(new THREE.Vector3(...dir).normalize(), Math.max(dist, this.controls.minDistance));
    this.controls.update();
  }
  // one piece glows faintly in the page's accent colour; null: none
  highlight(slot, draw = true) {
    for (const [k, s] of this.slots) {
      const on = k === slot;
      ownMaterials(s.root);
      for (const o of meshesOf(s.root)) for (const m of [].concat(o.material)) {
        if (!m.emissive) continue;
        if (!m.userData.sgEmissive) m.userData.sgEmissive = [m.emissive.clone(), m.emissiveIntensity];
        if (on) { m.emissive.copy(HIGHLIGHT); m.emissiveIntensity = 0.7; }
        else { m.emissive.copy(m.userData.sgEmissive[0]); m.emissiveIntensity = m.userData.sgEmissive[1]; }
      }
    }
    this.lit = this.slots.has(slot) ? slot : null;
    if (draw) this.render();
    return this.lit != null;
  }

  // ---- Interactive Procedural 3D Player Figure (Lucia / Jason anatomical figure + live 3D garments)
  // Built directly in Three.js so 3D Player Figure mode always works smoothly even without external .glb assets.
  loadProceduralFigure(who = 'lucia', pieces = [], opts = {}) {
    const isMale = who === 'jason';
    const H = isMale ? 1.80 : 1.70;
    const poseMap = {
      named_thin: [0.91, 0.93],
      named_regular: [1.0, 1.0],
      named_midmuscle: [1.03, 1.07],
      named_muscle: [1.06, 1.13],
      named_heavy: [1.14, 1.05],
    };
    const [bx, bm] = poseMap[opts.pose] || [1.0, 1.0];

    this.clear();

    const baseGrp = new THREE.Group();
    baseGrp.name = 'procedural-char-base';
    const bones = new Map();
    const rest = new Map();
    const addBone = (name, x, y, z) => {
      const b = new THREE.Bone();
      b.name = name;
      b.position.set(x, y, z);
      baseGrp.add(b);
      bones.set(name, b);
      rest.set(name, [b.position.clone(), b.quaternion.clone(), b.scale.clone()]);
      return b;
    };

    // PBR Skin, Hair & Facial Materials
    const skinMat = new THREE.MeshPhysicalMaterial({
      color: new THREE.Color(isMale ? '#d4a686' : '#ce9979'),
      roughness: 0.50,
      metalness: 0.0,
      sheen: 0.24,
      sheenColor: new THREE.Color('#ffe5d2'),
      clearcoat: 0.04,
      clearcoatRoughness: 0.68,
    });
    const hairMat = new THREE.MeshStandardMaterial({
      color: new THREE.Color(isMale ? '#4c3726' : '#241610'),
      roughness: 0.64,
      metalness: 0.04,
    });
    const beardMat = new THREE.MeshStandardMaterial({
      color: new THREE.Color('#5a4332'),
      roughness: 0.88,
      metalness: 0.0,
    });
    const eyeWhiteMat = new THREE.MeshStandardMaterial({color: '#f5f7fb', roughness: 0.14});
    const irisMat = new THREE.MeshStandardMaterial({color: isMale ? '#4f767e' : '#4a3121', roughness: 0.20});
    const pupilMat = new THREE.MeshStandardMaterial({color: '#0c0d11', roughness: 0.10});
    const lashMat = new THREE.MeshStandardMaterial({color: '#1b1412', roughness: 0.65});
    const lipMat = new THREE.MeshStandardMaterial({color: isMale ? '#b17463' : '#b8625e', roughness: 0.42});
    const goldMat = new THREE.MeshStandardMaterial({color: '#e2b535', roughness: 0.22, metalness: 0.88});
    const gunmetalMat = new THREE.MeshStandardMaterial({color: '#3c4250', roughness: 0.34, metalness: 0.78});

    const cast = m => { m.castShadow = true; m.receiveShadow = true; return m; };
    const smooth = t => t * t * (3 - 2 * t);

    // Key anatomical landmarks (natural 7.5-head proportions, meters from floor y=0)
    const yFoot = 0.036;
    const yAnkle = 0.092;
    const yKnee = H * 0.278;
    const yCrotch = H * 0.468;
    const yHip = H * 0.522;
    const yWaist = H * 0.608;
    const yChest = H * 0.718;
    const yShoulder = H * 0.790;
    const yNeckBase = H * 0.818;
    const yNeckTop = H * 0.862;
    const yHeadC = H * 0.924;
    const shX = (isMale ? 0.194 : 0.160) * bx;
    const hipX = (isMale ? 0.088 : 0.086) * bx;

    // Register standard GTA skeleton bone names so Viewer.preset('face'|'top'|'legs'|'shoes') frames cleanly
    addBone('SKEL_Pelvis', 0, yHip, 0);
    addBone('SKEL_Spine0', 0, yWaist, 0);
    addBone('SKEL_Spine2', 0, yChest, 0);
    addBone('SKEL_Spine3', 0, yShoulder - 0.02, 0);
    addBone('SKEL_Neck_1', 0, yNeckTop, 0);
    addBone('SKEL_Head', 0, yHeadC, 0);
    addBone('SKEL_L_Thigh', -hipX, yHip - 0.04, 0);
    addBone('SKEL_R_Thigh', hipX, yHip - 0.04, 0);
    addBone('SKEL_L_Calf', -hipX, yKnee, 0);
    addBone('SKEL_R_Calf', hipX, yKnee, 0);
    addBone('SKEL_L_Foot', -hipX, yFoot, 0.04);
    addBone('SKEL_R_Foot', hipX, yFoot, 0.04);
    addBone('SKEL_R_Hand', shX + 0.16, yHip - 0.02, 0.02);

    // Pre-check clothing coverage so underlayers / pelvis never poke through equipped garments
    const visPieces = (pieces || []).filter(p => p && p.id);
    let covTop = false, covBot = false, covFeet = false;
    for (const p of visPieces) {
      if (p.hidden) continue;
      if (p.slot === 'full' || p.covers === 'both') { covTop = true; covBot = true; }
      else if (p.slot === 'top' || p.slot === 'outer' || p.covers === 'top') covTop = true;
      else if (p.slot === 'bottom' || p.covers === 'bottom') covBot = true;
      else if (p.slot === 'feet') covFeet = true;
    }

    // Smooth torso profile shared by bare skin AND offset clothing shells so zero skin ever clips through
    const torsoProfile = isMale ? [
      [yCrotch - 0.012, 0.116, 0.082],
      [yCrotch + 0.028, 0.136, 0.094],
      [yHip,            0.146, 0.102],
      [yWaist,          0.132, 0.092],
      [(yWaist + yChest) * 0.5, 0.146, 0.102],
      [yChest,          0.168, 0.114],
      [yShoulder - 0.018, 0.184, 0.102],
      [yShoulder + 0.008, 0.156, 0.082],
      [yNeckBase,       0.062, 0.058],
      [yNeckTop,        0.054, 0.054],
    ] : [
      [yCrotch - 0.012, 0.110, 0.078],
      [yCrotch + 0.028, 0.138, 0.094],
      [yHip,            0.154, 0.104],
      [yWaist,          0.110, 0.078],
      [(yWaist + yChest) * 0.5, 0.124, 0.088],
      [yChest,          0.142, 0.100],
      [yShoulder - 0.018, 0.152, 0.086],
      [yShoulder + 0.006, 0.126, 0.068],
      [yNeckBase,       0.049, 0.047],
      [yNeckTop,        0.043, 0.043],
    ];

    const sampleTorso = y => {
      if (y <= torsoProfile[0][0]) return [torsoProfile[0][1], torsoProfile[0][2]];
      const last = torsoProfile[torsoProfile.length - 1];
      if (y >= last[0]) return [last[1], last[2]];
      for (let i = 0; i < torsoProfile.length - 1; i++) {
        const a = torsoProfile[i], b = torsoProfile[i + 1];
        if (y >= a[0] && y <= b[0]) {
          const t = smooth((y - a[0]) / Math.max(1e-5, b[0] - a[0]));
          return [a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
        }
      }
      return [0.1, 0.08];
    };

    const frontTorsoZ = (y, offset = 0, flare = 0) => {
      const [, rz0] = sampleTorso(y);
      const rz = rz0 * bx + offset + flare * 0.85;
      const chestBand = Math.exp(-Math.pow((y - (yChest - 0.012)) / 0.058, 2));
      const lift = (isMale ? 0.016 * bm : 0.032 * bx) * chestBand * 0.35;
      return rz + lift;
    };

    const buildSculptedTorso = (y0, y1, offset = 0, mat = skinMat, flareBot = 0, flareTop = 0, segY = 36, segR = 38, isSkirtFlow = false) => {
      const pos = [];
      const idx = [];
      const [hipRx, hipRz] = sampleTorso(yHip);
      for (let iy = 0; iy <= segY; iy++) {
        const v = iy / segY;
        const y = y0 + (y1 - y0) * v;
        let [rx, rz] = sampleTorso(y);
        if (isSkirtFlow && y < yHip) {
          // Smooth tailored A-line drape below the hip instead of pinching inward to crotch
          const st = Math.max(0, Math.min(1, (yHip - y) / Math.max(0.05, yHip - y0)));
          rx = hipRx * bx + offset + flareBot * st;
          rz = hipRz * bx + offset + flareBot * 0.88 * st;
        } else {
          rx = rx * bx + offset + (1 - v) * (isSkirtFlow ? 0 : flareBot) + v * flareTop;
          rz = rz * bx + offset + (1 - v) * (isSkirtFlow ? 0 : flareBot * 0.85) + v * flareTop * 0.85;
        }
        const chestBand = Math.exp(-Math.pow((y - (yChest - 0.012)) / 0.058, 2));
        const gluteBand = isSkirtFlow && y < yHip - 0.02 ? 0 : Math.exp(-Math.pow((y - (yHip - 0.025)) / 0.068, 2));
        for (let ir = 0; ir <= segR; ir++) {
          const th = (ir / segR) * Math.PI * 2;
          const sx = Math.sin(th);
          const cz = Math.cos(th); // +1 is front (+Z), -1 is back (-Z)
          const px = sx * rx;
          let pz = cz * rz;
          if (cz > 0) {
            const dual = Math.exp(-Math.pow((Math.abs(sx) - 0.46) / 0.34, 2));
            const lift = (isMale ? 0.016 * bm : 0.032 * bx) * chestBand * Math.pow(cz, 1.3) * (0.35 + 0.65 * dual);
            pz += lift;
          } else {
            const glute = (isMale ? 0.015 : 0.030) * bx * gluteBand * Math.pow(-cz, 1.4);
            pz -= glute;
          }
          pos.push(px, y, pz);
        }
      }
      const stride = segR + 1;
      for (let iy = 0; iy < segY; iy++) {
        for (let ir = 0; ir < segR; ir++) {
          const a = iy * stride + ir;
          const b = a + stride;
          idx.push(a, a + 1, b, a + 1, b + 1, b);
        }
      }
      const geom = new THREE.BufferGeometry();
      geom.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
      geom.setIndex(idx);
      geom.computeVertexNormals();
      return cast(new THREE.Mesh(geom, mat));
    };

    const buildLimb = (pts, segs = 24, mat = skinMat) => {
      const v2 = pts.map(([r, y]) => new THREE.Vector2(Math.max(0.001, r), y));
      const g = new THREE.LatheGeometry(v2, segs);
      g.computeVertexNormals();
      return cast(new THREE.Mesh(g, mat));
    };

    // Helper: close pelvic crotch cleanly in skin OR matching garment fabric
    const makePelvicCap = (mat, pad = 0) => {
      const m = cast(new THREE.Mesh(new THREE.SphereGeometry((isMale ? 0.114 : 0.109) * bx + pad, 22, 16), mat));
      m.scale.set(1.01, 0.56, 0.72);
      m.position.set(0, yCrotch + 0.008, 0);
      return m;
    };

    // 1. Bare Torso & Pelvis (tucked safely inside clothing shells)
    baseGrp.add(buildSculptedTorso(yCrotch - 0.006, yNeckTop, 0, skinMat));
    if (!covBot) {
      baseGrp.add(makePelvicCap(skinMat, -0.003));
    }

    // 2. Sculpted Head, Refined Face & Signature Hair
    const headGrp = new THREE.Group();
    headGrp.position.set(0, yHeadC, 0.008);
    const hR = isMale ? 0.104 : 0.098;
    const cranium = cast(new THREE.Mesh(new THREE.SphereGeometry(hR, 30, 24), skinMat));
    cranium.scale.set(0.84, 1.05, 0.94);
    headGrp.add(cranium);
    // Natural tapered lower face / chin
    const jaw = cast(new THREE.Mesh(new THREE.SphereGeometry(hR * 0.65, 24, 18), skinMat));
    jaw.scale.set(0.84, 0.90, 0.88);
    jaw.position.set(0, -hR * 0.43, hR * 0.21);
    headGrp.add(jaw);
    // Refined nose bridge
    const nose = cast(new THREE.Mesh(new THREE.ConeGeometry(0.0095, 0.030, 14), skinMat));
    nose.rotation.x = Math.PI * 0.42;
    nose.position.set(0, -0.008, hR * 0.91);
    headGrp.add(nose);
    // Expressive natural eyes, lash lines, eyebrows, and ears
    for (const s of [-1, 1]) {
      const ew = new THREE.Mesh(new THREE.SphereGeometry(0.0118, 16, 12), eyeWhiteMat);
      ew.scale.set(1.22, 0.66, 0.52);
      ew.position.set(s * 0.030, 0.010, hR * 0.805);
      headGrp.add(ew);
      const ir = new THREE.Mesh(new THREE.SphereGeometry(0.0064, 14, 10), irisMat);
      ir.position.set(s * 0.030, 0.010, hR * 0.858);
      headGrp.add(ir);
      const pu = new THREE.Mesh(new THREE.SphereGeometry(0.0033, 12, 8), pupilMat);
      pu.position.set(s * 0.030, 0.010, hR * 0.892);
      headGrp.add(pu);
      const lash = new THREE.Mesh(new THREE.CapsuleGeometry(0.0018, 0.018, 6, 10), lashMat);
      lash.rotation.z = Math.PI * 0.5 - s * 0.05;
      lash.position.set(s * 0.030, 0.0165, hR * 0.855);
      headGrp.add(lash);
      const br = new THREE.Mesh(new THREE.CapsuleGeometry(0.0028, 0.023, 6, 10), hairMat);
      br.rotation.z = Math.PI * 0.5 - s * 0.08;
      br.position.set(s * 0.031, 0.028, hR * 0.835);
      headGrp.add(br);
      const ear = cast(new THREE.Mesh(new THREE.SphereGeometry(0.016, 14, 10), skinMat));
      ear.scale.set(0.40, 1.12, 0.70);
      ear.position.set(s * (hR * 0.83), -0.006, -0.004);
      headGrp.add(ear);
    }
    // Natural sculpted lips
    const lips = new THREE.Mesh(new THREE.CapsuleGeometry(0.0038, 0.021, 6, 12), lipMat);
    lips.rotation.z = Math.PI * 0.5;
    lips.position.set(0, -0.044, hR * 0.83);
    headGrp.add(lips);

    // Hair angled cleanly backward so forehead & eyes stay unobstructed
    const hairGrp = new THREE.Group();
    hairGrp.name = 'char-hair';
    const hairCap = cast(new THREE.Mesh(
      new THREE.SphereGeometry(hR * 1.032, 28, 20, 0, Math.PI * 2, 0, Math.PI * 0.50),
      hairMat
    ));
    hairCap.scale.set(0.86, 1.04, 0.98);
    hairCap.rotation.x = -0.34;
    hairCap.position.set(0, 0.015, -0.014);
    hairGrp.add(hairCap);
    const backHair = cast(new THREE.Mesh(new THREE.SphereGeometry(hR * 0.94, 22, 16), hairMat));
    backHair.scale.set(0.84, 0.95, 0.62);
    backHair.position.set(0, 0.008, -hR * 0.42);
    hairGrp.add(backHair);

    if (!isMale) {
      // Lucia signature high ponytail + soft temple framing strands + gold hoop earrings
      const ponyKnot = cast(new THREE.Mesh(new THREE.SphereGeometry(0.028, 16, 12), hairMat));
      ponyKnot.position.set(0, 0.056, -0.094);
      hairGrp.add(ponyKnot);
      const band = new THREE.Mesh(new THREE.TorusGeometry(0.023, 0.004, 8, 18), lashMat);
      band.rotation.x = Math.PI * 0.38;
      band.position.set(0, 0.048, -0.100);
      hairGrp.add(band);
      const ponyTail = cast(new THREE.Mesh(new THREE.CapsuleGeometry(0.023, 0.19, 10, 16), hairMat));
      ponyTail.position.set(0, -0.062, -0.120);
      ponyTail.rotation.x = 0.20;
      hairGrp.add(ponyTail);
      for (const s of [-1, 1]) {
        const strand = cast(new THREE.Mesh(new THREE.CapsuleGeometry(0.008, 0.048, 6, 10), hairMat));
        strand.position.set(s * (hR * 0.72), 0.020, hR * 0.34);
        strand.rotation.z = s * 0.14;
        hairGrp.add(strand);
        const hoop = new THREE.Mesh(new THREE.TorusGeometry(0.014, 0.0018, 8, 22), goldMat);
        hoop.rotation.y = Math.PI * 0.5;
        hoop.position.set(s * (hR * 0.84), -0.032, -0.004);
        headGrp.add(hoop);
      }
    } else {
      // Jason sleek short chin/jawline stubble hugging lower jaw without bulk
      const chinStub = cast(new THREE.Mesh(
        new THREE.SphereGeometry(hR * 0.655, 22, 16, 0, Math.PI * 2, Math.PI * 0.60, Math.PI * 0.40),
        beardMat
      ));
      chinStub.scale.set(0.84, 0.88, 0.88);
      chinStub.position.set(0, -hR * 0.445, hR * 0.218);
      hairGrp.add(chinStub);
      const stache = new THREE.Mesh(new THREE.CapsuleGeometry(0.0028, 0.026, 6, 10), beardMat);
      stache.rotation.z = Math.PI * 0.5;
      stache.position.set(0, -0.032, hR * 0.845);
      hairGrp.add(stache);
    }
    headGrp.add(hairGrp);
    baseGrp.add(headGrp);

    // 3. Sleek Articulated Arms (natural relaxed A-pose, tucked smoothly into shoulder slope)
    const armAngle = 0.22;
    const armLenU = H * 0.160;
    const armLenF = H * 0.152;
    const armRu = (isMale ? 0.040 : 0.033) * bm;
    const armRf = (isMale ? 0.031 : 0.025) * bm;
    const armAnchorX = shX * 0.86;
    const armAnchorY = yShoulder - 0.024;
    const armAnchors = {};
    for (const s of [-1, 1]) {
      const armGrp = new THREE.Group();
      armGrp.position.set(s * armAnchorX, armAnchorY, -0.004);
      armGrp.rotation.z = s * armAngle;
      // Low-profile anatomical deltoid tucked flush inside shoulder slope
      const delt = cast(new THREE.Mesh(new THREE.SphereGeometry(armRu * 0.98, 18, 14), skinMat));
      delt.scale.set(0.92, 0.72, 0.88);
      armGrp.add(delt);
      const armPts = [
        [0.019, -(armLenU + armLenF)],
        [armRf * 0.86, -(armLenU + armLenF * 0.72)],
        [armRf * 1.04, -(armLenU + armLenF * 0.22)],
        [armRu * 0.90, -armLenU],
        [armRu * 1.03, -armLenU * 0.44],
        [armRu * 0.96, 0],
      ];
      armGrp.add(buildLimb(armPts, 20, skinMat));
      const hand = cast(new THREE.Mesh(new THREE.CapsuleGeometry(0.020, 0.056, 8, 12), skinMat));
      hand.scale.set(0.94, 1.0, 0.54);
      hand.position.set(0, -(armLenU + armLenF) - 0.036, 0.006);
      armGrp.add(hand);
      baseGrp.add(armGrp);
      armAnchors[s < 0 ? 'L' : 'R'] = armGrp;
    }

    // 4. Sculpted Legs & Feet (natural tapered stance)
    const legR = isMale ? 0.063 : 0.062;
    const legProfile = [
      [0.028, yFoot],
      [0.030, yAnkle - 0.012],
      [0.033, yAnkle + 0.015],
      [0.044 * bm, (yAnkle + yKnee) * 0.56],
      [0.045 * bx, yKnee],
      [legR * bx, (yKnee + yHip) * 0.54],
      [(legR - 0.002) * bx, yHip - 0.018],
      [0.002, yHip + 0.004],
    ];
    for (const s of [-1, 1]) {
      const leg = buildLimb(legProfile, 24, skinMat);
      leg.position.set(s * hipX, 0, 0);
      baseGrp.add(leg);
      if (!covFeet) {
        const foot = cast(new THREE.Mesh(new THREE.CapsuleGeometry(0.033, 0.112, 10, 16), skinMat));
        foot.rotation.x = Math.PI * 0.5;
        foot.scale.set(0.98, 1.0, 0.60);
        foot.position.set(s * hipX, yFoot, 0.046);
        baseGrp.add(foot);
      }
    }

    this.root.add(baseGrp);
    this.base = {root: baseGrp, bones, rest, pose: null, procedural: true, who};

    // Helper: derive realistic garment colour & material from item rgb or name
    const NAME_COLORS = [
      [/\b(black|onyx|obsidian|midnight|ebony|charcoal|jet)\b/i, '#1c1f28'],
      [/\b(white|ivory|snow|pearl|alabaster)\b/i, '#eceff5'],
      [/\b(crimson|burgundy|maroon|wine)\b/i, '#8b1e2d'],
      [/\b(red|scarlet|ruby|cherry)\b/i, '#c92a2a'],
      [/\b(navy|indigo)\b/i, '#1e3557'],
      [/\b(blue|cobalt|royal|sapphire|denim|jean)\b/i, '#355c96'],
      [/\b(teal|cyan|aqua|turquoise|mint|hellblau|light blue|sky)\b/i, '#1498b8'],
      [/\b(olive|khaki|army|camo|sage)\b/i, '#4d5d3b'],
      [/\b(green|emerald|forest|lime)\b/i, '#1e7a44'],
      [/\b(gold|brass)\b/i, '#d9a421'],
      [/\b(yellow|amber|mustard|lemon)\b/i, '#d9a616'],
      [/\b(orange|coral|rust|sunset)\b/i, '#d95d1e'],
      [/\b(pink|rose|fuchsia|magenta|hot pink)\b/i, '#db3b87'],
      [/\b(purple|violet|lavender|plum)\b/i, '#6d39c9'],
      [/\b(brown|chocolate|espresso|leather|mahogany)\b/i, '#5c3a21'],
      [/\b(tan|beige|cream|sand|camel|taupe)\b/i, '#c7ae8b'],
      [/\b(silver|chrome|platinum|steel)\b/i, '#c7d0db'],
      [/\b(grey|gray|slate|ash|heather)\b/i, '#586272'],
    ];
    const PALETTE = ['#2b3446', '#7c2d4a', '#244f63', '#3b4d3b', '#523a63', '#7a452b', '#273c59', '#444854'];
    const colorFor = p => {
      if (Array.isArray(p.rgb) && p.rgb.length >= 3) {
        return new THREE.Color().setRGB(p.rgb[0] / 255, p.rgb[1] / 255, p.rgb[2] / 255, THREE.SRGBColorSpace);
      }
      if (typeof p.rgb === 'string' && p.rgb) {
        const c = colourOf(p.rgb);
        if (c) return c;
      }
      const nm = String(p.name || '');
      for (const [re, hex] of NAME_COLORS) if (re.test(nm)) return new THREE.Color(hex);
      let h = 0;
      const s = String(p.id || nm);
      for (let i = 0; i < s.length; i++) h = ((h << 5) - h + s.charCodeAt(i)) | 0;
      return new THREE.Color(PALETTE[Math.abs(h) % PALETTE.length]);
    };
    const matFor = (p, metal = false) => {
      const nm = String(p.name || '').toLowerCase();
      const col = colorFor(p);
      if (metal || /gold|silver|chrome|diamond|chain|watch|jewel|ring|pendant|bracelet|earring/.test(nm)) {
        return new THREE.MeshStandardMaterial({color: col, roughness: 0.22, metalness: 0.86, side: THREE.DoubleSide});
      }
      if (/leather|vinyl|latex|biker|patent|gloss/.test(nm)) {
        return new THREE.MeshPhysicalMaterial({color: col, roughness: 0.34, metalness: 0.06, clearcoat: 0.42, clearcoatRoughness: 0.34, side: THREE.DoubleSide});
      }
      return new THREE.MeshPhysicalMaterial({color: col, roughness: 0.84, metalness: 0.01, sheen: 0.32, sheenRoughness: 0.80, side: THREE.DoubleSide});
    };

    // Contoured front placket / zipper strip hugging exact chest-to-hem curve
    const buildFrontPlacket = (y0, y1, pad, flareBot, mat, width = 0.010) => {
      const segs = 18;
      const pos = [];
      const idx = [];
      for (let i = 0; i <= segs; i++) {
        const v = i / segs;
        const y = y0 + (y1 - y0) * v;
        const z = frontTorsoZ(y, pad, (1 - v) * flareBot) + 0.0025;
        pos.push(-width * 0.5, y, z, width * 0.5, y, z);
      }
      for (let i = 0; i < segs; i++) {
        const a = i * 2, b = a + 2;
        idx.push(a, a + 1, b, a + 1, b + 1, b);
      }
      const g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
      g.setIndex(idx);
      g.computeVertexNormals();
      return new THREE.Mesh(g, mat);
    };

    const addSleeve = (grp, mat, fracLen = 0.42, pad = 0.008) => {
      for (const s of [-1, 1]) {
        const ag = new THREE.Group();
        ag.position.set(s * armAnchorX, armAnchorY, -0.004);
        ag.rotation.z = s * armAngle;
        // Smooth flush shoulder cap so sleeves blend seamlessly out of the torso shoulder
        const cap = cast(new THREE.Mesh(new THREE.SphereGeometry(armRu * 0.98 + pad * 0.65, 18, 14), mat));
        cap.scale.set(0.92, 0.72, 0.88);
        ag.add(cap);
        const totalArm = armLenU + armLenF;
        const end = -Math.max(0.08, totalArm * fracLen);
        const pts = [
          [(fracLen > 0.65 ? armRf * 0.98 : armRu * 0.98) + pad, end],
          [armRu * 1.03 + pad, end * 0.45],
          [armRu * 0.98 + pad * 0.85, 0],
        ];
        ag.add(buildLimb(pts, 20, mat));
        grp.add(ag);
      }
    };

    const buildLegShell = (mat, endY, pad = 0.009) => {
      const g = new THREE.Group();
      for (const s of [-1, 1]) {
        const pts = legProfile
          .filter(([, y]) => y >= endY - 0.005 && y <= yHip + 0.004)
          .map(([r, y]) => [r + pad, y]);
        if (!pts.length || pts[0][1] > endY + 0.005) {
          pts.unshift([(endY < yKnee ? 0.039 : legR * bx) + pad, endY]);
        }
        const lg = buildLimb(pts, 24, mat);
        lg.position.set(s * hipX, 0, 0);
        g.add(lg);
      }
      return g;
    };

    // Build cleanly offset 3D shell mesh for each worn garment slot
    const buildGarment = p => {
      const grp = new THREE.Group();
      grp.name = `garment-${p.id}`;
      const slot = p.slot || 'accessory';
      const nm = String(p.name || '').toLowerCase();
      const mat = matFor(p);

      if (slot === 'full') {
        const isDress = /dress|gown|skirt/.test(nm);
        if (isDress) {
          grp.add(buildSculptedTorso(yKnee - 0.02, yShoulder - 0.006, 0.013, mat, 0.042, 0, 38, 38, true));
          if (!/strapless|slip|camisole/.test(nm)) addSleeve(grp, mat, 0.28, 0.009);
        } else {
          grp.add(buildSculptedTorso(yCrotch - 0.006, yNeckBase + 0.010, 0.013, mat));
          grp.add(makePelvicCap(mat, 0.012));
          grp.add(buildLegShell(mat, yAnkle - 0.015, 0.010));
          addSleeve(grp, mat, 0.88, 0.010);
        }
      } else if (slot === 'top' || slot === 'outer') {
        const isOuter = slot === 'outer' || /jacket|coat|blazer|bomber|parka|hoodie|vest|gilet/.test(nm);
        const isHoodie = /hoodie/.test(nm);
        const isZipJacket = /jacket|bomber|biker|zip|coat|parka|track/.test(nm) && !isHoodie;
        const isCrop = !isOuter && /crop|bra|bikini|bustier|sports bra/.test(nm);
        const isTank = !isOuter && /tank|vest|gilet|bra|bikini|camisole|singlet|sleeveless/.test(nm);
        const isLong = isOuter || /hoodie|sweat|sweater|long|pullover|cardigan|coat|blazer|bomber|jacket/.test(nm);
        const pad = isOuter ? 0.018 : 0.011;
        const flareBot = isOuter ? 0.004 : 0.002;
        const botY = isCrop ? yWaist + 0.025 : (isOuter && /coat|trench/.test(nm) ? yCrotch - 0.04 : yHip + 0.012);
        const topY = isOuter ? yNeckBase + 0.014 : yNeckBase - 0.005;
        grp.add(buildSculptedTorso(botY, topY, pad, mat, flareBot, 0));
        if (!isTank) addSleeve(grp, mat, isLong ? 0.88 : 0.34, isOuter ? 0.012 : 0.008);
        if (isOuter) {
          const collar = cast(new THREE.Mesh(new THREE.TorusGeometry(isMale ? 0.068 : 0.056, 0.013, 10, 26), mat));
          collar.rotation.x = Math.PI * 0.5;
          collar.position.set(0, yNeckBase + 0.010, 0.002);
          grp.add(collar);
          if (isHoodie) {
            const hood = cast(new THREE.Mesh(new THREE.TorusGeometry(isMale ? 0.088 : 0.076, 0.024, 10, 20, Math.PI * 1.15), mat));
            hood.rotation.x = Math.PI * 0.58;
            hood.rotation.z = Math.PI * 0.92;
            hood.position.set(0, yNeckBase + 0.006, -0.028);
            grp.add(hood);
          } else if (isZipJacket) {
            const seamCol = colorFor(p).clone().multiplyScalar(0.55);
            const placketMat = new THREE.MeshStandardMaterial({color: seamCol, roughness: 0.45, metalness: 0.35, side: THREE.DoubleSide});
            grp.add(buildFrontPlacket(botY + 0.012, topY - 0.024, pad, flareBot, placketMat, 0.011));
            grp.add(buildFrontPlacket(botY + 0.014, topY - 0.026, pad + 0.001, flareBot, gunmetalMat, 0.0032));
            const pull = new THREE.Mesh(new THREE.BoxGeometry(0.007, 0.014, 0.004), gunmetalMat);
            pull.position.set(0, topY - 0.042, frontTorsoZ(topY - 0.042, pad, 0) + 0.005);
            grp.add(pull);
          }
        }
      } else if (slot === 'bottom') {
        const isSkirt = /skirt|kilt/.test(nm);
        const isShort = /short|brief|boxer|thong|undie|swim|bikini|trunk/.test(nm);
        const isUndie = /brief|thong|undie|bikini|panty|boxer/.test(nm);
        const pad = /baggy|cargo|loose/.test(nm) ? 0.015 : 0.009;
        if (isSkirt) {
          const skBot = /mini/.test(nm) ? (yKnee + yCrotch) * 0.55 : /long|maxi/.test(nm) ? yAnkle + 0.06 : yKnee + 0.02;
          grp.add(buildSculptedTorso(skBot, yWaist + 0.01, pad, mat, 0.042, 0, 36, 38, true));
          grp.add(makePelvicCap(mat, pad - 0.002));
        } else {
          grp.add(buildSculptedTorso(yCrotch - 0.006, yWaist + 0.012, pad + 0.004, mat));
          grp.add(makePelvicCap(mat, pad + 0.002));
          if (!isUndie) {
            const endY = isShort ? (yKnee + yCrotch) * 0.52 : yAnkle - 0.016;
            grp.add(buildLegShell(mat, endY, pad));
          }
        }
      } else if (slot === 'feet') {
        const isBoot = /boot|high/.test(nm);
        const isHeel = /heel|pump|stiletto/.test(nm);
        const isWhite = /white|ivory|cream/.test(nm);
        const soleMat = new THREE.MeshStandardMaterial({color: isBoot ? '#151820' : (isWhite ? '#d9dee8' : '#e5e8f0'), roughness: 0.72});
        const sockMat = new THREE.MeshStandardMaterial({color: isBoot ? '#161922' : '#262b38', roughness: 0.85});
        for (const s of [-1, 1]) {
          const fg = new THREE.Group();
          fg.position.set(s * hipX, 0, 0);
          const sole = cast(new THREE.Mesh(new THREE.CapsuleGeometry(0.044, 0.128, 10, 18), soleMat));
          sole.rotation.x = Math.PI * 0.5;
          sole.scale.set(1.0, 1.0, 0.36);
          sole.position.set(0, 0.016, 0.052);
          fg.add(sole);
          const upper = cast(new THREE.Mesh(new THREE.CapsuleGeometry(0.042, 0.118, 10, 18), mat));
          upper.rotation.x = Math.PI * 0.5;
          upper.scale.set(0.98, 0.98, 0.72);
          upper.position.set(0, 0.046, 0.048);
          fg.add(upper);
          if (isBoot) {
            const shaft = cast(new THREE.Mesh(new THREE.CylinderGeometry(0.054, 0.047, 0.175, 20), mat));
            shaft.position.set(0, 0.128, 0.002);
            fg.add(shaft);
          } else {
            const collar = cast(new THREE.Mesh(new THREE.CylinderGeometry(0.041, 0.044, 0.054, 18), mat));
            collar.position.set(0, 0.068, 0.004);
            fg.add(collar);
            const sock = new THREE.Mesh(new THREE.CylinderGeometry(0.036, 0.037, 0.036, 16), sockMat);
            sock.position.set(0, 0.095, 0.002);
            fg.add(sock);
            if (isHeel) {
              const spike = cast(new THREE.Mesh(new THREE.CylinderGeometry(0.009, 0.006, 0.055, 10), mat));
              spike.position.set(0, 0.028, -0.032);
              fg.add(spike);
            }
          }
          grp.add(fg);
        }
      } else if (slot === 'hat') {
        const hg = new THREE.Group();
        hg.position.set(0, yHeadC + 0.034, 0.004);
        const isBeanie = /beanie|knit/.test(nm);
        const isBucket = /bucket|sun|cowboy|fedora|boater/.test(nm);
        const isHelmet = /helmet/.test(nm);
        const dome = cast(new THREE.Mesh(
          new THREE.SphereGeometry(isHelmet ? hR * 1.18 : hR * 1.045, 26, 18, 0, Math.PI * 2, 0, Math.PI * (isHelmet ? 0.68 : 0.50)),
          mat
        ));
        dome.scale.set(0.89, 1.02, 1.02);
        hg.add(dome);
        if (!isBeanie && !isHelmet) {
          if (isBucket) {
            const brim = cast(new THREE.Mesh(new THREE.CylinderGeometry(hR * 0.96, hR * 1.52, 0.016, 26, 1, true), mat));
            brim.position.set(0, 0.002, 0);
            hg.add(brim);
          } else {
            const visor = cast(new THREE.Mesh(new THREE.SphereGeometry(hR * 0.94, 20, 12, 0, Math.PI * 2, 0, Math.PI * 0.36), mat));
            visor.scale.set(0.84, 0.16, 1.08);
            visor.position.set(0, 0.002, hR * 0.68);
            visor.rotation.x = 0.15;
            hg.add(visor);
          }
        }
        grp.add(hg);
      } else if (slot === 'mask') {
        const mg = new THREE.Group();
        mg.position.set(0, yHeadC, 0.008);
        const isFull = /ski|balaclava|helmet|gas|full/.test(nm);
        if (isFull) {
          const hood = cast(new THREE.Mesh(new THREE.SphereGeometry(hR * 1.05, 24, 18), mat));
          hood.scale.set(0.86, 1.07, 0.98);
          mg.add(hood);
        } else {
          const m = cast(new THREE.Mesh(new THREE.CylinderGeometry(hR * 0.84, hR * 0.70, 0.068, 20, 1, false, -Math.PI * 0.42, Math.PI * 0.84), mat));
          m.position.set(0, -0.036, 0.022);
          mg.add(m);
        }
        grp.add(mg);
      } else if (slot === 'glasses' || /glass|shade|aviator|goggle|visor/.test(nm)) {
        const gg = new THREE.Group();
        gg.position.set(0, yHeadC + 0.010, hR * 0.955);
        const lensMat = new THREE.MeshPhysicalMaterial({color: '#0e1320', roughness: 0.06, metalness: 0.72, clearcoat: 1.0});
        const frameMat = matFor(p, true);
        for (const s of [-1, 1]) {
          const lens = new THREE.Mesh(new THREE.CylinderGeometry(0.017, 0.017, 0.004, 18), lensMat);
          lens.rotation.x = Math.PI * 0.5;
          lens.scale.set(1.18, 1.0, 0.84);
          lens.position.set(s * 0.030, -0.001, 0.005);
          gg.add(lens);
          const rim = new THREE.Mesh(new THREE.TorusGeometry(0.0175, 0.0022, 8, 22), frameMat);
          rim.scale.set(1.18, 0.84, 1.0);
          rim.position.set(s * 0.030, -0.001, 0.005);
          gg.add(rim);
          const arm = new THREE.Mesh(new THREE.BoxGeometry(0.0032, 0.0032, 0.102), frameMat);
          arm.position.set(s * 0.052, 0.003, -0.048);
          gg.add(arm);
        }
        const bridge = new THREE.Mesh(new THREE.BoxGeometry(0.020, 0.0032, 0.0032), frameMat);
        bridge.position.set(0, 0.004, 0.006);
        gg.add(bridge);
        grp.add(gg);
      } else if (slot === 'neck') {
        const nmMat = matFor(p, true);
        const chain = new THREE.Mesh(new THREE.TorusGeometry(isMale ? 0.078 : 0.066, 0.0048, 10, 28), nmMat);
        chain.rotation.x = Math.PI * 0.54;
        chain.position.set(0, yNeckBase - 0.018, 0.026);
        grp.add(chain);
        const pend = new THREE.Mesh(new THREE.OctahedronGeometry(0.011), nmMat);
        pend.position.set(0, yNeckBase - 0.066, frontTorsoZ(yNeckBase - 0.066, 0.016, 0) + 0.008);
        grp.add(pend);
      } else if (slot === 'watch' || slot === 'bracelet') {
        const wm = matFor(p, true);
        const ag = armAnchors.L;
        const wGrp = new THREE.Group();
        wGrp.position.copy(ag.position);
        wGrp.rotation.copy(ag.rotation);
        const band = new THREE.Mesh(new THREE.TorusGeometry(armRf * 0.94, 0.0055, 10, 20), wm);
        band.rotation.x = Math.PI * 0.5;
        band.position.set(0, -(armLenU + armLenF) + 0.028, 0.004);
        wGrp.add(band);
        grp.add(wGrp);
      } else if (slot === 'gloves') {
        for (const s of [-1, 1]) {
          const ag = armAnchors[s < 0 ? 'L' : 'R'];
          const gGrp = new THREE.Group();
          gGrp.position.copy(ag.position);
          gGrp.rotation.copy(ag.rotation);
          const gl = cast(new THREE.Mesh(new THREE.CapsuleGeometry(0.023, 0.060, 8, 12), mat));
          gl.scale.set(0.96, 1.0, 0.58);
          gl.position.set(0, -(armLenU + armLenF) - 0.036, 0.006);
          gGrp.add(gl);
          grp.add(gGrp);
        }
      } else {
        const belt = cast(new THREE.Mesh(new THREE.TorusGeometry((isMale ? 0.138 : 0.118) * bx, 0.010, 10, 28), mat));
        belt.rotation.x = Math.PI * 0.5;
        belt.scale.set(1, 0.76, 1);
        belt.position.set(0, yWaist - 0.025, 0);
        grp.add(belt);
      }
      return grp;
    };

    // Dress all worn pieces into this.slots (so highlight() and setHidden() work natively!)
    for (const p of visPieces) {
      const grp = buildGarment(p);
      grp.visible = !p.hidden;
      this.root.add(grp);
      this.slots.set(p.id, {root: grp, layer: '', hides: [], hidden: !!p.hidden});
    }
    if (!covTop) {
      const mTop = buildGarment({id: 'modesty-top', slot: 'top', name: isMale ? 'Fitted Tank Black' : 'Sports Tank Black', rgb: [28, 32, 44]});
      this.root.add(mTop);
      this.slots.set('modesty-top', {root: mTop, layer: '', hides: [], hidden: false});
    }
    if (!covBot) {
      const mBot = buildGarment({id: 'modesty-bottom', slot: 'bottom', name: 'Athletic Shorts Black', rgb: [22, 26, 36]});
      this.root.add(mBot);
      this.slots.set('modesty-bottom', {root: mBot, layer: '', hides: [], hidden: false});
    }

    if (!opts.keepView) this.frame();
    else this.render();
    return baseGrp;
  }

  // ---- vehicles
  async loadVehicle(src, {paint = [], ...opts} = {}) {
    const obj = await this.open(src, opts);
    const keep = this.vehicle?.colour ?? null;
    this.clear();
    this.root.add(obj);
    this.vehicle = {root: obj, paint: paint.filter(p => typeof p === 'string' && p), colour: null};
    if (keep != null) this.setPaint(keep, false);
    this.frame();
    return obj;
  }
  async setConfig(src, opts) {
    if (!this.vehicle) throw new ModelError('none');
    const {paint, colour} = this.vehicle, parts = [...this.parts.keys()];
    const obj = await this.open(src, opts);
    this.root.remove(this.vehicle.root); disposeTree(this.vehicle.root);
    for (const k of parts) this.setPart(k, null);
    this.root.add(obj);
    this.vehicle = {root: obj, paint, colour: null};
    if (colour != null) this.setPaint(colour, false);
    this.render();
    return obj;
  }
  async setPart(name, src, opts) {
    const old = this.parts.get(name);
    if (old) { old.parent?.remove(old); disposeTree(old); this.parts.delete(name); }
    if (src == null) { this.render(); return null; }
    const obj = await this.open(src, opts);
    (this.vehicle?.root || this.root).add(obj);
    this.parts.set(name, obj);
    if (this.vehicle?.colour != null) tintTree(obj, this.vehicle.colour, n => this.vehicle.paint.some(p => n.includes(p)));
    this.render();
    return obj;
  }
  setPaint(rgb, draw = true) {
    if (!this.vehicle || !this.vehicle.paint.length) return false;
    const test = n => this.vehicle.paint.some(p => n.includes(p));
    tintTree(this.vehicle.root, rgb, test);
    for (const p of this.parts.values()) tintTree(p, rgb, test);
    this.vehicle.colour = rgb ?? null;
    if (draw) this.render();
    return true;
  }


  // ---- view
  // studio: key, fill and rim lights over the room's light; room: the room's light alone (softer, flatter)
  setLights(mode, draw = true) {
    this.lightMode = mode === 'room' ? 'room' : 'studio';
    const studio = this.lightMode === 'studio';
    this.fill.visible = this.rim.visible = studio;
    this.key.intensity = studio ? 2.2 : 0.9;
    this.scene.environmentIntensity = studio ? 0.7 : 1.15;
    if (this.bd?.on) this.bdLook(true, true);
    if (this.sixGar?.on) this.sixGarageLook(true, this.sixGar.cache.get(this.sixGar.activeId)?.env || null);
    if (draw) this.render();
  }
  // a slow turn, for a piece on its own; stops for good with dispose()
  setSpin(on) {
    this.controls.autoRotate = !!on;
    cancelAnimationFrame(this.raf);
    this.raf = 0;
    if (!on) return;
    let last = performance.now();
    const tick = now => {
      if (!this.renderer || !this.controls.autoRotate) return;
      this.controls.update((now - last) / 1000);
      last = now;
      this.raf = requestAnimationFrame(tick);
    };
    this.raf = requestAnimationFrame(tick);
  }
  frame() {
    if (this.base?.root) this.base.root.visible = true;
    this.root.updateMatrixWorld(true);
    const box = new THREE.Box3().setFromObject(this.root, true);
    if (box.isEmpty()) { this.render(); return; }
    const size = box.getSize(new THREE.Vector3()), centre = box.getCenter(new THREE.Vector3());
    const r = Math.max(size.length() / 2, 0.05);
    const fov = THREE.MathUtils.degToRad(this.camera.fov);
    // a standing character (arms out, so not much taller than wide): fit full height (incl. hair/hat) with clean headroom
    // and space above the bottom camera chips; anything else uses its bounding sphere
    const isChar = !!this.base;
    const tall = isChar || size.y > Math.max(size.x, size.z) * 1.2;
    const t = Math.tan(fov / 2);
    const vPad = isChar ? 0.62 : 0.54;
    const dist = tall ? Math.max(size.y * vPad / t, size.x * 0.56 / (t * this.camera.aspect)) + size.z / 2
      : r / Math.sin(Math.min(fov, fov * this.camera.aspect) / 2) * 1.05;
    if (isChar) centre.y -= size.y * 0.04;
    this.controls.target.copy(centre);
    this.camera.near = Math.max(dist / 200, 0.005);
    this.camera.far = dist * 20;
    this.camera.updateProjectionMatrix();
    this.camera.position.copy(centre).addScaledVector(this.view, dist);
    this.controls.minDistance = dist * 0.12;
    this.controls.maxDistance = dist * 4;
    this.controls.update();
    this.home = {target: centre.clone(), position: this.camera.position.clone()};
    // the floor under it, the key light's shadow fitted around it
    if (this.ground) {
      this.ground.position.set(centre.x, box.min.y - 0.002, centre.z);
      this.ground.scale.setScalar(Math.max(size.x, size.z) * 1.6 + 0.4);
      this.ground.visible = true;
      const k = this.key, sc = k.shadow.camera, ext = Math.max(size.x, size.y, size.z) * 0.75;
      k.target.position.copy(centre);
      k.position.copy(centre).add(new THREE.Vector3(2.2, 4.2, 3.2).normalize().multiplyScalar(ext * 4));
      sc.left = sc.bottom = -ext; sc.right = sc.top = ext;
      sc.near = ext * 0.5; sc.far = ext * 8;
      sc.updateProjectionMatrix();
    }
    this.bdSchedule();
    this.render();
  }
  reset() {
    if (!this.home) return;
    this.controls.target.copy(this.home.target);
    this.camera.position.copy(this.home.position);
    this.controls.update();
  }
  // turn around the target: dx left/right, dy up/down, in radians
  rotate(dx, dy = 0) {
    const off = this.camera.position.clone().sub(this.controls.target);
    const s = new THREE.Spherical().setFromVector3(off);
    s.theta -= dx;
    s.phi = THREE.MathUtils.clamp(s.phi - dy, 0.05, Math.PI - 0.05);
    off.setFromSpherical(s);
    this.camera.position.copy(this.controls.target).add(off);
    this.controls.update();
  }
  // f < 1 comes closer, f > 1 moves away, within the distances frame() set
  zoom(f) {
    const off = this.camera.position.clone().sub(this.controls.target);
    const d = THREE.MathUtils.clamp(off.length() * f, this.controls.minDistance, this.controls.maxDistance);
    this.camera.position.copy(this.controls.target).add(off.setLength(d));
    this.controls.update();
  }
  resize() {
    if (!this.renderer) return;
    const w = Math.max(1, this.host.clientWidth), h = Math.max(1, this.host.clientHeight);
    this.renderer.setSize(w, h, false);
    this.root.traverse(o => { if (o.isLineSegments2) o.material.resolution.set(w, h); });
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.bd?.btn?.classList.toggle('is-compact', w < 760);
    this.render();
  }
  // ---- backdrop (BACKDROPS above). kind: 'wardrobe' or 'garage'
  bdInit(kind) {
    this.bd = {kind: BD_LOOK[kind] ? kind : null, root: null, chunks: [], lamps: [], on: false, state: 'idle', job: 0, btn: null,
      saved: null, colours: [this.key.color.clone(), this.fill.color.clone(), this.rim.color.clone()], timer: 0};
  }
  get bdSrc() {
    if (!this.bd?.kind) return null;
    let all = null;
    try { all = backdropsOf(); } catch { all = null; }
    const s = all?.[this.bd.kind];
    return s && typeof s.url === 'string' ? s : null;
  }
  // the toggle over the view, once there is a backdrop to show
  bdButton() {
    if (!this.bd?.kind || !this.host || !this.bdSrc) return;
    let b = this.bd.btn;
    if (!b) {
      b = this.bd.btn = document.createElement('button');
      b.type = 'button';
      b.className = 'bd3-toggle';
      b.title = 'Show a plain background instead of the game’s room';
      const box = document.createElement('span'); box.className = 'bd3-box'; box.setAttribute('aria-hidden', 'true');
      const NS = 'http://www.w3.org/2000/svg', svg = document.createElementNS(NS, 'svg'), path = document.createElementNS(NS, 'path');
      svg.setAttribute('viewBox', '0 0 24 24'); svg.setAttribute('class', 'bd3-icon'); svg.setAttribute('aria-hidden', 'true');
      path.setAttribute('d', 'M4 5h16v14H4zM4 16l5-5 4 4 2-2 5 5');    // a picture: the plain background
      svg.append(path);
      const txt = document.createElement('span'); txt.className = 'bd3-label'; txt.textContent = 'Simple background';
      b.append(box, svg, txt);
      b.addEventListener('click', () => this.setSimple(!simpleBackground(), true));
      this.host.append(b);
    }
    b.setAttribute('aria-pressed', String(simpleBackground()));
    b.classList.toggle('is-compact', this.host.clientWidth < 760);   // beside a view's own camera buttons: the icon only
    b.classList.toggle('is-loading', this.bd.state === 'loading');
    b.hidden = this.bd.state === 'failed' || this.quality === 'simple';   // no room to switch off (Simple has none): no button
  }
  // the plain background (true) or the room (false); byUser: remembered for every 3D view
  setSimple(simple, byUser = false) {
    if (!this.bd?.kind) return;
    if (byUser) bdSetPref(simple ? '1' : '0');
    if (simple) this.bdShow(false);
    else if (this.bd.root) this.bdShow(true);
    else if (this.bd.state !== 'loading') { this.bd.state = 'idle'; this.bdSync(); }
    this.bdButton();
    this.render();
  }
  // after frame(): place the room under the subject, loading it first (in an idle moment after the model is drawn)
  // (a microtask: a subclass's frame() finishes setting the camera first)
  bdSchedule() {
    if (!this.bd?.kind || this.bd.queued) return;
    this.bd.queued = true;
    queueMicrotask(() => { this.bd.queued = false; this.bdSync(); });
  }
  bdSync() {
    if (!this.bd?.kind || !this.renderer) return;
    this.bdButton();
    if (this.quality === 'simple' || this.lost || simpleBackground() || !this.bdSrc) { if (this.bd.on) { this.bdShow(false); this.render(); } return; }
    if (this.bd.root) {
      this.bdPlace();
      if (this.bd.on) { this.bd.saved.far = this.controls.maxDistance; this.bdLook(true); } else this.bdShow(true);
      this.render();
      return;
    }
    if (this.bd.state !== 'idle') return;
    this.bd.state = 'loading';
    const job = ++this.bd.job;
    const later = typeof requestIdleCallback === 'function' ? f => requestIdleCallback(f, {timeout: 1500}) : f => setTimeout(f, 300);
    later(() => this.bdLoad(job));
  }
  async bdLoad(job) {
    const src = this.bdSrc;
    let done = () => {};
    try {
      if (!src) throw new ModelError('none');
      if (job !== this.bd.job || !this.renderer) return;
      try { done = (await guardOf('backdrop', this.quality)) || done; } catch { /* the page's guard: never in the way */ }
      if (job !== this.bd.job || !this.renderer) return;
      const obj = await this.parse(await fetchModel(src), {meshopt: true});
      if (job !== this.bd.job || !this.renderer) { disposeTree(obj); return; }
      this.bdAdopt(obj);
      this.bd.state = 'ready';
      if (simpleBackground()) { this.bdButton(); return; }
      this.bdPlace();
      this.bdShow(true);
      this.render();
      this.bdButton();
      this.bdCheckSpeed();
      if (typeof requestAnimationFrame === 'function') requestAnimationFrame(() => requestAnimationFrame(() => done()));
      else done();
    } catch {
      done();
      if (job === this.bd.job) { this.bd.state = 'failed'; this.bdButton(); }   // the plain background stays
    } finally {
      if (job !== this.bd.job || !this.renderer) done();
    }
  }
  // the file's chunks: floor and ceiling always drawn (the ceiling not from above it), the slices cut away towards the
  // camera; nothing in the room casts a shadow or takes the studio's shadow map (the floor shadow is the Viewer's own)
  bdAdopt(obj) {
    const L = BD_LOOK[this.bd.kind], root = new THREE.Group();
    root.name = 'backdrop';
    root.add(obj);
    obj.updateMatrixWorld(true);
    const chunks = [], tone = new THREE.Color(L.tone, L.tone, L.tone);
    let ceil = Infinity;
    obj.traverse(o => {
      if (!o.isMesh) return;
      o.castShadow = false; o.receiveShadow = false;
      rgbOnly(o.geometry);
      for (const m of [].concat(o.material)) {
        if (m.color) m.color.multiply(tone);
        if ('envMapIntensity' in m) m.envMapIntensity = 0.6;
        if (m.emissive && m.emissiveMap) m.emissiveIntensity = 1.4;
      }
      let n = ''; for (let p = o; p && !/^bd_/.test(n); p = p.parent) n = p.name || '';
      const box = new THREE.Box3().setFromObject(o, true), c = box.getCenter(new THREE.Vector3());
      const kind = /^bd_floor/.test(n) ? 'floor' : /^bd_ceil/.test(n) ? 'ceil' : 'slice';
      if (kind === 'ceil') ceil = Math.min(ceil, box.min.y);
      const dx = Math.max(box.min.x, 0, -box.max.x), dz = Math.max(box.min.z, 0, -box.max.z);
      chunks.push({o, kind, az: Math.atan2(c.x, c.z), r0: Math.hypot(dx, dz)});
    });
    this.bd.ceil = ceil;
    // the room's own lamps near the spot (hd: a few point lights, warm in the wardrobe)
    const lamps = (this.bdSrc?.lights || []).slice(0, this.quality === 'hd' ? L.lamps : 0);
    this.bd.lamps = lamps.map(l => {
      const p = new THREE.PointLight(new THREE.Color(l.colour || '#ffd2a0'), L.lamp, 6, 2);
      p.position.fromArray(l.p);
      root.add(p);
      return p;
    });
    root.visible = false;
    this.scene.add(root);
    this.bd.root = root; this.bd.chunks = chunks;
  }
  // the spot (the backdrop's origin) under the subject: on the floor it stands on, the room's open side towards the
  // camera's home side (+z for a character, -z for a car, which faces the camera from -z)
  bdPlace() {
    const r = this.bd.root;
    if (!r) return;
    this.root.updateMatrixWorld(true);
    const subject = this.base?.root || this.vehicle?.root || this.root, box = new THREE.Box3().setFromObject(subject, true);
    if (box.isEmpty()) return;
    const c = box.getCenter(new THREE.Vector3());
    let y = box.min.y;
    if (!this.base && !this.vehicle && this.bd.kind === 'wardrobe') y = Math.min(y, BODY_FLOOR);   // a garment on its own
    r.position.set(c.x, y, c.z);
    r.rotation.set(0, this.view.z >= 0 ? 0 : Math.PI, 0);
    r.updateMatrixWorld(true);
  }
  bdShow(on) {
    const B = this.bd;
    if (!B.root) { B.on = false; return; }
    B.on = !!on;
    B.root.visible = B.on;
    this.bdLook(B.on);
    this.onBackdrop?.(B.on);
  }
  // the room's light over the viewer's: base: the light settings just changed (setLights), take them as the new base
  bdLook(on, base = false) {
    const B = this.bd, L = BD_LOOK[B.kind], c = this.controls;
    if (on) {
      if (!B.saved || base) B.saved = {bg: B.saved?.bg ?? this.scene.background, env: this.scene.environmentIntensity,
        key: this.key.intensity, fill: this.fill.intensity, rim: this.rim.intensity, fillOn: this.fill.visible, rimOn: this.rim.visible,
        polar: B.saved?.polar ?? c.maxPolarAngle, far: B.saved?.far ?? c.maxDistance};
      this.scene.background = new THREE.Color(L.bg);
      this.scene.environmentIntensity = L.env;
      this.key.color.setHex(L.key[0]); this.key.intensity = L.key[1];
      this.fill.color.setHex(L.fill[0]); this.fill.intensity = L.fill[1]; this.fill.visible = true;
      this.rim.color.setHex(L.rim[0]); this.rim.intensity = L.rim[1]; this.rim.visible = true;
      // the camera stays above the floor and inside the room's reach
      c.maxPolarAngle = Math.min(B.saved.polar, Math.PI / 2 - 0.04);
      if (this.home) c.maxDistance = Math.min(B.saved.far, Math.max(this.home.position.distanceTo(this.home.target) * 1.6, 4));
    } else if (B.saved) {
      const S = B.saved;
      this.scene.background = S.bg;
      this.scene.environmentIntensity = S.env;
      [this.key, this.fill, this.rim].forEach((l, i) => l.color.copy(B.colours[i]));
      this.key.intensity = S.key; this.fill.intensity = S.fill; this.rim.intensity = S.rim;
      this.fill.visible = S.fillOn; this.rim.visible = S.rimOn;
      c.maxPolarAngle = S.polar; c.maxDistance = S.far;
      B.saved = null;
    }
  }
  // the cut-away: slices within 62 degrees of the camera's side are hidden; the ceiling when the camera is above it
  bdCull() {
    const B = this.bd, r = B.root;
    if (!r?.visible) return;
    const p = r.worldToLocal(this.camera.position.clone()), az = Math.atan2(p.x, p.z), lim = THREE.MathUtils.degToRad(62);
    for (const ch of B.chunks) {
      if (ch.kind === 'floor') continue;
      if (ch.kind === 'ceil') { ch.o.visible = p.y < B.ceil - 0.05; continue; }
      let d = Math.abs(ch.az - az) % (Math.PI * 2);
      if (d > Math.PI) d = Math.PI * 2 - d;
      ch.o.visible = !(d < lim && ch.r0 < Math.hypot(p.x, p.z) + 0.5);
    }
  }
  // a phone or small screen that draws the room slowly (eight frames, median over 45 ms) goes back to the plain
  // background, and stays so ('auto') until the toggle is used
  bdCheckSpeed() {
    if (bdPref() || !lowEnd() || typeof requestAnimationFrame !== 'function') return;
    const times = [];
    let last = 0;
    const step = now => {
      if (!this.renderer || !this.bd.on) return;
      if (last) times.push(now - last);
      last = now;
      this.render();
      if (times.length < 8) { this.bd.timer = requestAnimationFrame(step); return; }
      times.sort((a, b) => a - b);
      if (times[4] > 45) { bdSetPref('auto'); this.setSimple(true); }
    };
    this.bd.timer = requestAnimationFrame(step);
  }
  bdDispose() {
    const B = this.bd;
    if (!B) return;
    B.job++;
    cancelAnimationFrame(B.timer);
    B.btn?.remove(); B.btn = null;
    if (B.root) { this.scene.remove(B.root); disposeTree(B.root); B.lamps.forEach(l => l.dispose?.()); }
    B.root = null; B.chunks = []; B.lamps = []; B.on = false;
  }
  render() {
    if (!this.renderer || this.lost) return;
    if (this.bd?.on) this.bdCull();
    this.renderer.render(this.scene, this.camera);
    this.onChange();
  }
  dispose() {
    cancelAnimationFrame(this.raf);
    this.bdDispose();
    this.ro?.disconnect();
    this.controls?.dispose();
    this.clear();
    this.envMap?.dispose();
    if (this.ground) { this.ground.geometry.dispose(); this.ground.material.dispose(); }
    this.key?.shadow?.map?.dispose();
    if (this.renderer) {
      this.disposing = true;                // forceContextLoss() fires webglcontextlost: not a lost context to report
      this.renderer.domElement.removeEventListener('webglcontextlost', this.onLost);
      this.renderer.dispose();
      if (!this.lost) this.renderer.forceContextLoss();   // a lost one has nothing left to give back
      this.renderer.domElement.remove();
    }
    this.renderer = null;
  }
}

// ---- the showroom (1.51.0): the Garage's 3D editor, and View in 3D for a vehicle. A Viewer with a studio look: a
// neutral studio environment (three.js's RoomEnvironment, made here: no file, nothing fetched), ACES tone
// mapping, soft key light, a contact shadow under the car, on the high-detail setting a real shadow
// on a dark floor, clear-coated paint, see-through glass, chrome, matte tyres, decals (the stickers a livery
// part puts on the car), a slow turntable and, on police and emergency cars, flashing light bars.
//   loadAssembly({files, hidden, paint}, opts)  a car from several files (body, parts, decals) as one model
//   setQuality('hd' | 'web')    pixel ratio, shadows, texture filtering (the files are the caller's choice)
//   setSpin(on), setSirens(on)  the turntable; the light bars (steady when the system asks for reduced motion)
//   setSirenPattern(p)          'patrol' (red and blue), 'amber' or 'steady' (pull request #132 by NexusRisen); each
//                               flashing one changes at most about 3 times a second (WCAG 2.3.1), and none flashes
//                               with reduced motion on
//   setSirenAudio(m)            a siren tone made here (Web Audio, nothing fetched): 'off' (always the start),
//                               'wail' or 'yelp'; only on the user's pick, only while the bars are on and the page shows
//   setPaint(rgb)               the body paint, '#rrggbb' sRGB (materials named '#paint', the web3d export's convention)
//
// WHAT THE EXPORT'S FILES NEED (checked on the Police '19 Buffalo, 5 Dec 2026):
// * every material is double-sided in the files, and a car's panels are modelled as overlapping shells: drawn from both
//   sides, the inner faces show through with their normals turned away from the light (the near-black, blotchy paint
//   with blown-out patches). Opaque materials are drawn front-side only; only cut-out ones (grilles, mesh) stay two-sided.
// * COLOR_0 holds the part colours the export baked (black plastic, grey trim, white where the paint goes) in RGB and
//   another of the game's masks in alpha. three.js multiplies alpha into the material's, which cut holes in the
//   alpha-tested trims (the screen-door pattern): only RGB is kept.
// * the body's own primary paint shader is the one to repaint: other '#paint' materials (a secondary paint, such as the
//   black door panels of a patrol car) keep the colour the export gave them.
const REDUCED = () => typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
const GLASS = /glass|window|windscreen|screen_[fr]/i;
const SIX_VPART = /^six_vpart_/i;
const SIX_GLASS = /^six_glass/i;
const SIX_STOCK_RULES = [
  [/_(bumf|bumper_f)_([a-z]+_)?\d+[a-z]?(_hi)?$/, 'bumper_f'],
  [/_(bumr|bumper_r)_([a-z]+_)?\d+[a-z]?(_hi)?$/, 'bumper_r'],
  [/_bonnet_(mu_)?\d+[a-z]?(_hi)?$/, 'bonnet'],
  [/_exhausts?_([a-z]+_)?\d+[a-z]?(_hi)?$/, 'exhaust'],
  [/_(induction|intakes)_/, 'bonnet'],
];
const sixMetaCache = new Map();
async function fetchSixMeta(relPath, signal) {
  if (!relPath) return null;
  if (sixMetaCache.has(relPath)) return sixMetaCache.get(relPath);
  try {
    const r = await fetch(`/api/models3d/meta?f=${encodeURIComponent(relPath)}`, {
      credentials: 'same-origin', referrerPolicy: 'no-referrer', signal,
    });
    if (!r.ok) return null;
    const j = await r.json();
    if (j && typeof j === 'object') { sixMetaCache.set(relPath, j); return j; }
  } catch { /* optional metadata: ignore offline/abort */ }
  return null;
}

// Hide factory stock triangles (bumper, hood, exhaust) on a six.mics.dev chassis when an aftermarket part replaces them.
function applySixStock(bodyObj, stockData, partNames) {
  if (!bodyObj || !stockData?.groups || !stockData?.prims || !partNames?.length) return;
  const want = new Set();
  for (const pn of partNames) for (const [rx, grp] of SIX_STOCK_RULES) if (rx.test(pn)) want.add(grp);
  if (!want.size) return;
  const hide = stockData.groups.map(g => want.has(g));
  if (!hide.some(Boolean)) return;
  const lab = new Map();
  for (const [k, vc, rle] of stockData.prims) {
    const a = new Uint8Array(vc);
    let v = 0;
    for (let i = 0; i < rle.length; i += 2) {
      if (rle[i] && hide[rle[i] - 1]) a.fill(1, v, v + rle[i + 1]);
      v += rle[i + 1];
    }
    lab.set(k, a);
  }
  bodyObj.traverse(n => {
    if (!n.isMesh || n.userData.sxPrim === undefined || !n.geometry?.index) return;
    const a = lab.get(n.userData.sxPrim);
    if (!a || n.geometry.attributes.position.count !== a.length) return;
    const src = n.geometry.index.array, keep = [];
    for (let t = 0; t < src.length; t += 3) {
      if (a[src[t]] + a[src[t + 1]] + a[src[t + 2]] < 2) keep.push(src[t], src[t + 1], src[t + 2]);
    }
    if (keep.length === src.length) return;
    const idxArr = new src.constructor(keep);
    n.geometry.setIndex(new THREE.BufferAttribute(idxArr, 1));
  });
}

const SIREN = /siren|lightbar|light_bar|beacon|#siren|#light|emissive/i;
const LAMP = /#lamp|#siren/;
const shaderOf = n => (/shader\d+_([0-9a-f]{8})/.exec(n) || [])[1] || '';

// Rounded rubber tyre ring around the X axis for GTA VI Explorer chassis models (outer radius tk * rim radius).
function sixTyreGeometry(s, wx = 1, tk = 1.25) {
  const ro = s * tk, ri = s * 0.97, w = s * 1.05 * wx;
  const pts = [new THREE.Vector2(ri, -w / 2)];
  for (let i = 0; i <= 16; i++) {
    const a = -Math.PI / 2 + Math.PI * i / 16;
    pts.push(new THREE.Vector2(ro - (1 - Math.cos(a)) * 0.35 * (ro - ri), w / 2 * Math.sin(a)));
  }
  pts.push(new THREE.Vector2(ri, w / 2));
  const g = new THREE.LatheGeometry(pts, 48);
  g.rotateZ(Math.PI / 2);
  return g;
}

function hasSixMaterials(root) {
  let found = false;
  root?.traverse(o => {
    if (found || !o.isMesh) return;
    for (const m of [].concat(o.material || [])) {
      const n = matName(m);
      if (SIX_VPART.test(n) || SIX_GLASS.test(n)) { found = true; break; }
    }
  });
  return found;
}

// a soft round shadow, and the floor's fade at its edge, each drawn once on a canvas
function radial(stops) {
  const c = document.createElement('canvas'); c.width = c.height = 128;
  const g = c.getContext('2d'), r = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  for (const [at, col] of stops) r.addColorStop(at, col);
  g.fillStyle = r; g.fillRect(0, 0, 128, 128);
  return new THREE.CanvasTexture(c);
}
const contactShadow = () => Object.assign(radial([[0, 'rgba(0,0,0,0.62)'], [0.55, 'rgba(0,0,0,0.3)'], [1, 'rgba(0,0,0,0)']]), {colorSpace: THREE.SRGBColorSpace});
const floorFade = () => radial([[0, '#fff'], [0.45, '#fff'], [1, '#000']]);
// COLOR_0 without its alpha (see above); geometry shared by two meshes is changed once
function rgbOnly(geo) {
  const a = geo?.attributes?.color;
  if (!a || a.itemSize !== 4) return;
  const out = new a.array.constructor(a.count * 3);
  for (let i = 0; i < a.count; i++) { out[i * 3] = a.array[i * 4]; out[i * 3 + 1] = a.array[i * 4 + 1]; out[i * 3 + 2] = a.array[i * 4 + 2]; }
  geo.setAttribute('color', new THREE.BufferAttribute(out, 3, a.normalized));
}

// the pieces of an assembled car that don't touch its body at all (a switch piece whose mount bone the file lacks
// comes out at the skeleton's rest pose, floating beside the car: the self-check found one on the Lure Predator's
// configuration 19, where SixNG's whole-car file has it on the bow). Wheels and decals are left to their own checks.
export function unattached(car, margin = 0.15) {
  car.updateMatrixWorld(true);
  const body = new THREE.Box3(), out = [];
  for (const o of car.children) if (o.userData.sgRole === 'body') body.union(new THREE.Box3().setFromObject(o, true));
  if (body.isEmpty()) return out;
  body.expandByScalar(margin);
  for (const o of car.children) {
    if (['body', 'wheel', 'decal'].includes(o.userData.sgRole)) continue;
    const b = new THREE.Box3().setFromObject(o, true);
    if (!b.isEmpty() && !b.intersectsBox(body)) out.push(o);
  }
  return out;
}

// a node of a part from another car (garage3d.js foreignFiles)
function isForeign(o) {
  for (let x = o; x; x = x.parent) if (x.userData?.sgForeign) return true;
  return false;
}
// PARTS FROM OTHER CARS (1.55.0, experimental): the game fits a part on the car's own bones of the names the part is
// modelled around, so each bone of another car's part that this car has by name is put where this car's is (top down,
// so a bone's children follow it); a part whose bones this car hasn't got stays where it sits on its own model. Answers
// how many foreign files found none of their bones here
export function fitForeign(car) {
  car.updateMatrixWorld(true);
  const own = new Map();
  for (const c of car.children) if (!c.userData.sgForeign) c.traverse(o => { if (o.isBone && o.name && !own.has(o.name)) own.set(o.name, o); });
  const inv = new THREE.Matrix4(), m = new THREE.Matrix4();
  let lost = 0;
  const walk = (o, hit) => {
    const t = o.isBone ? own.get(o.name) : null;
    if (t) {
      m.copy(inv.copy(o.parent.matrixWorld).invert()).multiply(t.matrixWorld);
      m.decompose(o.position, o.quaternion, o.scale);
      o.updateMatrixWorld(true);
      hit.n++;
    }
    for (const c of o.children) walk(c, hit);
  };
  for (const c of car.children) {
    if (!c.userData.sgForeign) continue;
    const hit = {n: 0};
    walk(c, hit);
    if (!hit.n) lost++;
    // a skinned piece's bounds follow its bones, so it isn't culled where it used to be
    else c.traverse(o => { if (o.isSkinnedMesh) { o.computeBoundingBox(); o.computeBoundingSphere(); } });
  }
  return lost;
}

export class Showroom extends Viewer {
  constructor(host, {quality = 'web', spin, ...o} = {}) {
    // the Viewer's own floor stays off: the showroom has its own (stage()); quality is set below, by setQuality
    super(host, {view: [-0.68, 0.20, -1], backdrop: 'garage', ...o, quality, floor: false});
    const r = this.renderer;
    r.toneMapping = THREE.ACESFilmicToneMapping;
    r.toneMappingExposure = 1.0;
    r.shadowMap.type = THREE.PCFSoftShadowMap;
    // the Viewer's neutral studio (three.js's RoomEnvironment, made here) lights the car; of its key, fill and rim
    // lights only soft ones stay, as a car's clear coat shows a strong light as a blown-out hot spot
    this.setLights('studio', false);
    this.key.intensity = 1.1; this.fill.intensity = 0.3; this.rim.intensity = 0.55;
    this.scene.environmentIntensity = 0.9;
    this.floor = new THREE.Group();
    this.scene.add(this.floor);
    this.shadowTex = contactShadow();
    this.fadeTex = floorFade();
    this.quality = this.quality === 'hd' && quality === 'hd' ? 'hd' : this.quality === 'simple' ? 'simple' : 'web';
    this.spin = !REDUCED();
    this.sirens = {on: false, pattern: 'patrol', audio: 'off', ac: null, osc: null, lfo: null, gain: null, meshes: [], lights: [], t0: 0};
    this.sixGar = {on: false, activeId: '', spec: null, cache: new Map(), job: 0, saved: null};
    this.addons = {
      grp: new THREE.Group(), job: 0, cfg: {},
      ugMesh: null, ugLight: null,
      hlGrp: new THREE.Group(), flameGrp: new THREE.Group(),
      wigwagMeshes: [], wigwagLights: [],
      extraSirenMeshes: [], extraSirenLights: [],
    };
    this.scene.add(this.addons.grp);
    this.mirror = null;
    this.raf = 0;
    this.controls.autoRotateSpeed = 1.2;
    this.controls.addEventListener('start', () => { if (this.spin) this.setSpin(false, true); });
    this.vis = () => {
      const ac = this.sirens.ac;                    // no siren tone from a page nobody is looking at
      if (ac) { if (document.visibilityState === 'hidden') ac.suspend().catch(() => {}); else if (this.sirens.osc) ac.resume().catch(() => {}); }
      this.tick();
    };
    document.addEventListener('visibilitychange', this.vis);
    // the dark studio disc gives way to the garage's own floor while the backdrop shows (the contact shadow stays)
    this.onBackdrop = on => { for (const c of this.floor.children) if (c.userData.sgDisc) c.visible = !(on || this.sixGar?.on); };
    this.setQuality(this.quality);
  }

  get phone() { return typeof matchMedia === 'function' && matchMedia('(pointer: coarse)').matches; }
  // 'simple' keeps a view made on Simple as it is (its smoothing is set when it is made: the page makes a new one)
  setQuality(q) {
    this.quality = q === 'hd' ? 'hd' : q === 'simple' || (this.software && !Q3()?.picked()) ? 'simple' : 'web';
    if (this.lost) return;
    this.renderer.setPixelRatio(this.quality === 'simple' ? 1 : Math.min(window.devicePixelRatio || 1, this.quality === 'hd' && !this.phone ? 2 : 1.5));
    this.renderer.shadowMap.enabled = this.quality === 'hd';
    if (this.key) {
      this.key.castShadow = this.quality === 'hd';
      this.key.shadow.mapSize.set(2048, 2048);
      this.key.shadow.bias = -0.0003;
      this.key.shadow.radius = 6;
    }
    this.renderer.shadowMap.needsUpdate = true;
    if (this.vehicle) this.filter(this.vehicle.root);
    if (this.sixGar) {
      if (this.quality === 'simple' && this.sixGar.on) this.setSixGarage(null);
      else if (this.quality !== 'simple' && this.sixGar.spec && !this.sixGar.on) this.setSixGarage(this.sixGar.spec);
    }
    this.stage();
    this.resize();
    if (this.vehicle) this.bdSync();        // Simple: the game room goes; Normal and High: it comes back
  }
  // anisotropic filtering on the high-detail setting on a desktop (textures seen at a slant, the side of a car, stay sharp)
  filter(root) {
    const a = this.quality === 'hd' && !this.phone ? this.anisotropy : 1;
    root.traverse(o => { if (o.isMesh) for (const m of [].concat(o.material)) for (const v of Object.values(m)) if (v?.isTexture && v.anisotropy !== a) { v.anisotropy = a; v.needsUpdate = true; } });
  }

  // a car from several files: files [{src, siren, role}] (the body first; role 'body', 'part', 'wheel', 'decal' ...),
  // hidden: body nodes this configuration or a mod leaves out (their names as the export wrote them), paint: '#rrggbb'
  // (sRGB) or [r, g, b] in linear RGB. Files are fetched four at a time; the previous car is disposed of only once the
  // new one is ready, so a failed load leaves it on show. keepView: the camera stays where it is (a mod or a livery
  // changed on the same car).
  async loadAssembly({files = [], hidden = [], paint = null} = {}, {onProgress, signal, keepView = false} = {}) {
    if (!files.length) throw new ModelError('none');
    const got = new Array(files.length).fill(0), size = files.map(f => f.src.size || 0), total = size.reduce((a, b) => a + b, 0);
    const prog = () => onProgress?.(got.reduce((a, b) => a + b, 0), total);
    const objs = new Array(files.length);
    let next = 0;
    const worker = async () => {
      while (next < files.length) {
        const i = next++;
        objs[i] = await this.open(files[i].src, {signal, onProgress: g => { got[i] = g; prog(); }});
        if (signal?.aborted) throw new DOMException('aborted', 'AbortError');
      }
    };
    try { await Promise.all(Array.from({length: Math.min(4, files.length)}, worker)); }
    catch (e) { for (const o of objs) if (o) disposeTree(o); throw e; }
    const car = new THREE.Group();
    car.name = 'vehicle';
    objs.forEach((o, i) => { o.userData.sgSiren = !!files[i].siren; o.userData.sgRole = files[i].role || (i ? 'part' : 'body');
      o.userData.sgForeign = !!files[i].foreign; o.userData.sgRef = !!files[i].ref; car.add(o); });
    // body geometry this configuration leaves out (three.js names a node without [ ] . : /)
    const hide = new Set(hidden.map(n => THREE.PropertyBinding.sanitizeNodeName(String(n))));
    if (hide.size) car.traverse(o => { if (hide.has(o.name) && !isForeign(o)) o.visible = false; });
    fitForeign(car);
    for (const o of unattached(car)) if (!o.userData.sgForeign) o.visible = false;
    for (const o of car.children) if (o.userData.sgRef) o.visible = false;
    const view = keepView && this.vehicle ? {t: this.controls.target.clone(), p: this.camera.position.clone(), home: this.home} : null;
    this.setSirens(false);
    this.clear();
    this.root.add(car);
    this.vehicle = {root: car, paint: ['#paint'], colour: null};
    this.dress(car);
    this.filter(car);
    if (paint != null) this.setPaint(Array.isArray(paint) ? '#' + new THREE.Color().setRGB(...paint, THREE.LinearSRGBColorSpace).getHexString() : paint, false);
    if (view) {
      this.controls.target.copy(view.t); this.camera.position.copy(view.p); this.home = view.home; this.controls.update();
    } else this.frame();
    this.stage();
    this.findSirens();
    this.tick();
    return car;
  }
  // a car fills more of a wide stage than a garment does: frame on its box, not its bounding sphere
  frame() {
    super.frame();
    const box = new THREE.Box3().setFromObject(this.root, true);
    if (box.isEmpty()) return;
    const size = box.getSize(new THREE.Vector3()), fov = THREE.MathUtils.degToRad(this.camera.fov);
    const need = Math.max(size.y * 0.5 / Math.tan(fov / 2), Math.max(size.x, size.z) * 0.5 / Math.tan(Math.atan(Math.tan(fov / 2) * this.camera.aspect))) * 1.28;
    const off = this.camera.position.clone().sub(this.controls.target).setLength(Math.max(need, size.length() * 0.62));
    // Slightly lower target so the full car sits comfortably above the bottom garage dock
    this.controls.target.y -= size.y * 0.08;
    this.camera.position.copy(this.controls.target).add(off);
    this.controls.update();
    this.home = {target: this.controls.target.clone(), position: this.camera.position.clone()};
    this.render();
  }
  // a single-file vehicle (GTA VI Explorer's) gets the same treatment; show() is for vehicles here
  async show(src, o) { return this.loadVehicle(src, o); }
  async loadVehicle(src, {paint = [], wheels = null, rimOverride = '', tuningParts = [], stockStem = '', isSix = false, keepView = false, stance = null, garage = undefined, ...o} = {}) {
    const activeRim = rimOverride || (wheels?.rim ? String(wheels.rim) : '');
    const fr = wheels?.p?.length && activeRim ? activeRim : '';
    const rr = fr && /_f_\d/.test(fr) ? fr.replace('_f_', '_r_') : fr;
    const rimSrc = r => ({url: `/api/models3d/file?f=${encodeURIComponent(`rims/${r}.glb?v=1`)}`, meshopt: true});
    const partList = Array.isArray(tuningParts) ? tuningParts.filter(tp => tp && typeof tp.name === 'string' && tp.name) : [];
    const subOpts = {signal: o.signal};
    const needStock = stockStem && partList.some(tp => SIX_STOCK_RULES.some(([rx]) => rx.test(tp.name)));
    const [obj, rimF, rimR, stockData, partObjs] = await Promise.all([
      this.open(src, o),
      fr ? this.open(rimSrc(fr), subOpts).catch(() => null) : Promise.resolve(null),
      rr && rr !== fr ? this.open(rimSrc(rr), subOpts).catch(() => null) : Promise.resolve(null),
      needStock ? fetchSixMeta(`stock/${stockStem}.json?v=2`, o.signal) : Promise.resolve(null),
      partList.length
        ? Promise.all(partList.map(tp => this.open({url: `/api/models3d/file?f=${encodeURIComponent(`tuning/${tp.name}.glb?v=1`)}`, meshopt: true}, subOpts).catch(() => null)))
        : Promise.resolve([]),
    ]);
    if (o.signal?.aborted) {
      disposeTree(obj); if (rimF) disposeTree(rimF); if (rimR) disposeTree(rimR);
      for (const po of partObjs) if (po) disposeTree(po);
      throw new DOMException('aborted', 'AbortError');
    }
    // Tag chassis primitives in glTF order before stock-part triangle hiding
    let primIdx = 0;
    obj.traverse(n => { if (n.isMesh) n.userData.sxPrim = primIdx++; });
    const fittedNames = [];
    partObjs.forEach((po, idx) => { if (po) fittedNames.push(partList[idx].name); });
    if (stockData && fittedNames.length) applySixStock(obj, stockData, fittedNames);

    const car = new THREE.Group();
    car.name = 'vehicle';
    const bodyWrap = new THREE.Group();
    bodyWrap.name = 'six_body_wrap';
    bodyWrap.userData.sgRole = 'body';
    obj.userData.sgRole = 'body';
    bodyWrap.add(obj);
    partObjs.forEach((po, idx) => {
      if (!po) return;
      const a = partList[idx].at;
      if (Array.isArray(a) && a.length >= 7) {
        po.position.set(a[0], a[1], a[2]);
        po.quaternion.set(a[3], a[4], a[5], a[6]);
      }
      po.userData.sgRole = 'part';
      bodyWrap.add(po);
    });
    car.add(bodyWrap);

    if (wheels?.p?.length && rimF) {
      const wg = new THREE.Group();
      wg.name = 'six_wheels';
      wg.userData.sgRole = 'wheel';
      wg.userData.sixWheels = true;
      const wx = Number.isFinite(wheels.wx) && wheels.wx > 0 ? wheels.wx : 1;
      const tk = Number.isFinite(wheels.tk) && wheels.tk > 1 ? wheels.tk : 1.25;
      const rimMat = new THREE.MeshStandardMaterial({color: 0xd0d6df, metalness: 0.86, roughness: 0.22, side: THREE.DoubleSide, envMapIntensity: 1.15});
      const tyreMat = new THREE.MeshStandardMaterial({color: 0x1a1b1e, metalness: 0.04, roughness: 0.90, side: THREE.DoubleSide, envMapIntensity: 0.45});
      const rotorMat = new THREE.MeshStandardMaterial({color: 0x343840, metalness: 0.78, roughness: 0.42, side: THREE.DoubleSide, envMapIntensity: 0.8});
      for (const p of wheels.p) {
        if (!Array.isArray(p) || p.length < 4) continue;
        const s = p[3] ? wheels.s : (wheels.sr || wheels.s);
        if (!Number.isFinite(s) || s <= 0) continue;
        const wNode = new THREE.Group();
        wNode.position.set(p[0], p[1], p[2]);
        wNode.userData.sixW = {x: p[0], y: p[1], z: p[2], front: !!p[3], s, wx, tk};
        const baseRim = (p[3] || !rimR) ? rimF : rimR;
        const rMesh = baseRim.clone(true);
        rMesh.traverse(n => {
          if (!n.isMesh) return;
          n.material = rimMat.clone();
          n.userData.sixWheelPart = true;
          n.castShadow = true; n.receiveShadow = false;
        });
        rMesh.scale.multiplyScalar(s * 2);
        rMesh.scale.x *= wx;
        if (p[0] > 0) rMesh.rotation.y = Math.PI;
        const tyre = new THREE.Mesh(sixTyreGeometry(s, wx, tk), tyreMat.clone());
        tyre.userData.sixWheelPart = true;
        tyre.castShadow = true; tyre.receiveShadow = false;
        wNode.add(rMesh, tyre);
        // Inner brake disc backing behind open alloy spokes on 4-wheeled vehicles
        if (wx >= 0.75) {
          const rGeo = new THREE.CylinderGeometry(s * 0.72, s * 0.72, Math.max(0.02, s * 0.08), 28);
          rGeo.rotateZ(Math.PI / 2);
          const rotor = new THREE.Mesh(rGeo, rotorMat.clone());
          rotor.position.set(p[0] > 0 ? -s * 0.14 : s * 0.14, 0, 0);
          rotor.userData.sixWheelPart = true;
          rotor.castShadow = false; rotor.receiveShadow = false;
          wNode.add(rotor);
        }
        wg.add(wNode);
      }
      rimMat.dispose(); tyreMat.dispose(); rotorMat.dispose();
      disposeTree(rimF);
      if (rimR) disposeTree(rimR);
      car.add(wg);
    } else {
      if (rimF) disposeTree(rimF);
      if (rimR) disposeTree(rimR);
    }
    const sixMode = !!(isSix || hasSixMaterials(obj));
    const view = keepView && this.vehicle ? {t: this.controls.target.clone(), p: this.camera.position.clone(), home: this.home} : null;
    this.setSirens(false);
    this.clear();
    this.root.add(car);
    this.vehicle = {root: car, bodyWrap, paint: paint.filter(p => typeof p === 'string' && p), colour: null, isSix: sixMode};
    this.dress(car, {isSix: sixMode});
    if (stance) this.setStance(stance, false);
    this.filter(car);
    if (view) {
      this.controls.target.copy(view.t); this.camera.position.copy(view.p); this.home = view.home; this.controls.update();
    } else this.frame();
    this.stage();
    if (garage !== undefined) this.setSixGarage(garage);
    this.findSirens();
    this.tick();
    return car;
  }

  // Live wheel spacing, camber, wheel size, and suspension ride-height preview on six.mics.dev vehicles.
  setStance(st = null, draw = true) {
    const car = this.vehicle?.root;
    if (!car) return;
    const s = st && typeof st === 'object' ? st : {};
    const num = k => Number.isFinite(Number(s[k])) ? Number(s[k]) : 0;
    const body = this.vehicle.bodyWrap;
    if (body) {
      const suspAll = num('suspension_all'), suspF = num('suspension_front'), suspR = num('suspension_rear');
      const lift = THREE.MathUtils.clamp((suspAll + (suspF + suspR) * 0.5) * 0.012, -0.14, 0.28);
      const rake = THREE.MathUtils.clamp((suspF - suspR) * 0.0045, -0.08, 0.08);
      body.position.y = lift;
      body.rotation.x = rake;
    }
    const wg = car.getObjectByName('six_wheels');
    if (wg) {
      for (const wn of wg.children) {
        const w = wn.userData?.sixW;
        if (!w) continue;
        const side = w.x >= 0 ? 1 : -1;
        const sp = num('spacing_all') + (w.front ? num('spacing_front') : num('spacing_rear'));
        const cb = num('camber_all') + (w.front ? num('camber_front') : num('camber_rear'));
        const sz = num('size_all') + (w.front ? num('size_front') : num('size_rear'));
        const wid = num('width_all') + (w.front ? num('width_front') : num('width_rear'));
        const sc = THREE.MathUtils.clamp(1 + sz * 0.018, 0.84, 1.24);
        const wSc = THREE.MathUtils.clamp(1 + wid * 0.04, 0.82, 1.28);
        wn.scale.set(sc * wSc, sc, sc);
        wn.position.set(w.x + side * sp * 0.014, w.y + w.s * w.tk * (sc - 1), w.z);
        wn.rotation.z = -side * cb * 0.022;
      }
    }
    if (draw) { this.stage(); this.render(); }
  }

  // Real GTA VI 3D garage interior backdrops from six.mics.dev (Euroform, Sky Garage, Paint Shop, Race Garage, Hangar).
  setSixGarage(spec) {
    const G = this.sixGar;
    if (!G || !this.renderer) return;
    const want = spec && typeof spec === 'object' && spec.id && spec.file && this.quality !== 'simple' ? spec : null;
    G.spec = want;
    const job = ++G.job;
    for (const entry of G.cache.values()) if (entry.grp) entry.grp.visible = false;
    if (!want) {
      G.on = false;
      G.activeId = '';
      this.sixGarageLook(false);
      this.onBackdrop?.(false);
      this.render();
      return;
    }
    const hit = G.cache.get(want.id);
    if (hit) {
      G.activeId = want.id;
      G.on = true;
      hit.grp.visible = true;
      this.sixGaragePlace();
      this.sixGarageLook(true, hit.env);
      this.onBackdrop?.(true);
      this.render();
      return;
    }
    G.activeId = want.id;
    Promise.all([
      this.open({url: `/api/models3d/file?f=${encodeURIComponent(want.file)}`, meshopt: true}),
      want.lights ? fetchSixMeta(want.lights) : Promise.resolve(null),
    ]).then(([room, lightsJson]) => {
      if (job !== G.job || !this.renderer || this.disposing) { disposeTree(room); return; }
      const at = Array.isArray(want.at) && want.at.length >= 3 ? want.at : [0, 0, 0];
      room.updateMatrixWorld(true);
      // Light up ceiling lamp meshes matched to the room's game light positions
      const lights = Array.isArray(lightsJson?.lights) ? lightsJson.lights : [];
      if (lights.length) {
        const rc = new THREE.Raycaster(), lit = new Map(), bx = new THREE.Box3(), v3 = new THREE.Vector3(), up = new THREE.Vector3();
        rc.far = 0.5;
        for (const l of lights) {
          if (!Array.isArray(l) || l.length < 6 || l[1] < 2) continue;
          let best = null;
          for (const dy of [1, -1]) {
            rc.set(v3.set(l[0], l[1] - 0.02 * dy, l[2]), up.set(0, dy, 0));
            const h = rc.intersectObject(room, true)[0];
            if (h && (!best || h.distance < best.distance)) best = h;
          }
          if (!best || lit.has(best.object) || Array.isArray(best.object.material)) continue;
          const sz = bx.setFromObject(best.object).getSize(v3).toArray().sort((a, b) => a - b);
          if (sz[2] > 3.5 || sz[1] > 0.6) continue;
          lit.set(best.object, l);
        }
        const emis = new Map();
        for (const [n, l] of lit) {
          const m0 = n.material;
          if (!m0 || !m0.isMeshStandardMaterial) continue;
          if (!emis.has(m0)) {
            const m = m0.clone();
            m.emissive = new THREE.Color(l[3] / 255, l[4] / 255, l[5] / 255);
            if (m0.map) m.emissiveMap = m0.map;
            m.emissiveIntensity = 4.5;
            emis.set(m0, m);
          }
          n.material = emis.get(m0);
        }
      }
      room.position.set(-at[0], -at[1], -at[2]);
      const roomTone = new THREE.Color(0.76, 0.76, 0.78);
      const tonedMats = new Set();
      room.traverse(n => {
        if (!n.isMesh) return;
        n.castShadow = false; n.receiveShadow = false;
        for (const m of [].concat(n.material || [])) {
          if (!m) continue;
          if (!tonedMats.has(m)) {
            tonedMats.add(m);
            if (m.color && (!m.emissive || m.emissive.getHex() === 0)) m.color.multiply(roomTone);
            if ('envMapIntensity' in m) m.envMapIntensity = 0.5;
          }
          if (/~dcl$/.test(m.name || '')) {
            m.depthWrite = false; m.polygonOffset = true; m.polygonOffsetFactor = -2; m.polygonOffsetUnits = -4; n.renderOrder = 1;
          }
        }
      });
      const lamps = new THREE.Group();
      const near = lights
        .filter(l => Array.isArray(l) && l.length >= 6 && l[1] > 2.5)
        .map(l => ({l, d: Math.hypot(l[0] - at[0], l[2] - at[2])}))
        .filter(o => o.d < 11)
        .sort((a, b) => a.d - b.d)
        .slice(0, 6);
      for (const {l} of near) {
        const p = new THREE.PointLight(new THREE.Color(l[3] / 255, l[4] / 255, l[5] / 255), 5.5, 16, 2);
        p.position.set(l[0] - at[0], l[1] - at[1], l[2] - at[2]);
        lamps.add(p);
      }
      const pivot = new THREE.Group();
      pivot.rotation.y = Number.isFinite(want.rot) ? want.rot : 0;
      pivot.add(room, lamps);
      // Bake reflections directly from the garage interior so clearcoat paint reflects the room
      let env = null;
      try {
        const pm = new THREE.PMREMGenerator(this.renderer), tmp = new THREE.Scene(), hold = new THREE.Group();
        hold.position.y = -0.8;
        hold.add(pivot);
        tmp.add(hold, new THREE.HemisphereLight(0xf0f4ff, 0x3a3c42, 1.45));
        tmp.background = new THREE.Color(0x0b0b0d);
        env = pm.fromScene(tmp, 0.02, 0.05, 80).texture;
        pm.dispose();
      } catch { env = null; }
      const grp = new THREE.Group();
      grp.name = `six_garage_${want.id}`;
      grp.add(pivot);
      this.scene.add(grp);
      G.cache.set(want.id, {grp, env, lamps});
      G.on = true;
      this.sixGaragePlace();
      this.sixGarageLook(true, env);
      this.onBackdrop?.(true);
      this.render();
    }).catch(() => {
      if (job === G.job) { G.on = false; this.sixGarageLook(false); this.onBackdrop?.(false); this.render(); }
    });
  }

  sixGaragePlace() {
    const G = this.sixGar;
    if (!G?.on || !G.activeId) return;
    const hit = G.cache.get(G.activeId);
    const car = this.vehicle?.root;
    if (!hit?.grp || !car) return;
    car.updateMatrixWorld(true);
    const box = new THREE.Box3().setFromObject(car, true);
    if (box.isEmpty()) return;
    const c = box.getCenter(new THREE.Vector3());
    hit.grp.position.set(c.x, box.min.y, c.z);
    hit.grp.updateMatrixWorld(true);
  }

  sixGarageLook(on, env = null) {
    const G = this.sixGar, c = this.controls;
    if (!G) return;
    if (on) {
      if (!G.saved) G.saved = {
        bg: this.scene.background, env: this.scene.environment, envI: this.scene.environmentIntensity,
        key: this.key.intensity, fill: this.fill.intensity, rim: this.rim.intensity,
        polar: c.maxPolarAngle, far: c.maxDistance,
      };
      this.scene.background = new THREE.Color(0x0b0b0d);
      this.scene.environment = env || this.envMap;
      const night = this.lightMode === 'room';
      this.scene.environmentIntensity = night ? 0.55 : 0.85;
      this.key.intensity = night ? 0.7 : 1.05;
      this.fill.intensity = night ? 0.2 : 0.3;
      this.rim.intensity = night ? 0.4 : 0.65;
      c.maxPolarAngle = Math.min(G.saved.polar, Math.PI / 2 - 0.04);
      if (this.home) c.maxDistance = Math.min(G.saved.far, 7.2);
    } else if (G.saved) {
      const S = G.saved;
      this.scene.background = S.bg;
      this.scene.environment = S.env || this.envMap;
      this.scene.environmentIntensity = S.envI;
      this.key.intensity = S.key; this.fill.intensity = S.fill; this.rim.intensity = S.rim;
      c.maxPolarAngle = S.polar; c.maxDistance = S.far;
      G.saved = null;
    }
  }

  // the showroom materials (see WHAT THE EXPORT'S FILES NEED above): every mesh its own materials; clear-coated paint
  // on the body's primary paint shader, see-through glass, polished chrome, matte tyres, decals drawn over the paint
  dress(root, {isSix = false} = {}) {
    const sixMode = !!(isSix || hasSixMaterials(root));
    const count = {};
    root.traverse(o => {
      if (!o.isMesh) return;
      let role = ''; for (let p = o; p && !role; p = p.parent) role = p.userData.sgRole || '';
      if (role === 'body') for (const m of [].concat(o.material)) if (matName(m).endsWith('#paint')) count[shaderOf(matName(m))] = (count[shaderOf(matName(m))] || 0) + 1;
    });
    const top = Math.max(0, ...Object.values(count)), primary = new Set(Object.keys(count).filter(k => count[k] === top));
    for (const o of meshesOf(root)) {
      if (o.userData.sixWheelPart) { o.castShadow = true; o.receiveShadow = false; continue; }
      let role = ''; for (let p = o; p && !role; p = p.parent) role = p.userData.sgRole || '';
      rgbOnly(o.geometry);
      const glassy = GLASS.test(o.name);
      const swap = m => {
        if (!m || !m.isMeshStandardMaterial) return m;
        const n = matName(m), cut = m.alphaTest > 0 && !m.transparent;
        if (SIX_VPART.test(n)) {
          const p = new THREE.MeshPhysicalMaterial();
          THREE.MeshStandardMaterial.prototype.copy.call(p, m);
          Object.assign(p, {
            vertexColors: !!o.geometry?.attributes?.color,
            metalness: 0.32,
            roughness: 0.36,
            clearcoat: 1,
            clearcoatRoughness: 0.05,
            envMapIntensity: 1.05,
            side: m.side,
          });
          // Neutral dark grey (17, 17, 18) in COLOR_0 marks interior/trim on six_vpart meshes: keep it matte
          p.onBeforeCompile = sh => {
            sh.fragmentShader = sh.fragmentShader
              .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\n#if defined( USE_COLOR ) || defined( USE_COLOR_ALPHA )\nfloat vcSixTrim = 1.0 - step( 0.015, distance( vColor.rgb, vec3( 17.0, 17.0, 18.0 ) / 255.0 ) );\nroughnessFactor = mix( roughnessFactor, 0.78, vcSixTrim );\n#endif')
              .replace('#include <metalnessmap_fragment>', '#include <metalnessmap_fragment>\n#if defined( USE_COLOR ) || defined( USE_COLOR_ALPHA )\nmetalnessFactor = mix( metalnessFactor, 0.05, vcSixTrim );\n#endif')
              .replace('material.clearcoat = clearcoat;', 'material.clearcoat = clearcoat;\n#if defined( USE_COLOR ) || defined( USE_COLOR_ALPHA )\nmaterial.clearcoat *= ( 1.0 - vcSixTrim );\n#endif');
          };
          p.customProgramCacheKey = () => 'vc-six-vpart-v1';
          p.userData.sixPaint = true;
          p.userData.sgPaint = true;
          m.dispose();
          return p;
        }
        if (n.endsWith('#paint') && role !== 'decal' && (!primary.size || primary.has(shaderOf(n)) || !shaderOf(n))) {
          const p = new THREE.MeshPhysicalMaterial();
          THREE.MeshStandardMaterial.prototype.copy.call(p, m);
          Object.assign(p, {metalness: 0.3, roughness: 0.32, clearcoat: 1, clearcoatRoughness: 0.03, envMapIntensity: 1, side: THREE.FrontSide});
          // a paint material's picture that is a colour strip (16 x 256: the game's trim palette, which the export
          // also binds to the paint) made a car's paint near-black on the panels whose UVs fall in its dark rows
          // (the Comet S2): the paint is the configuration's colour on its own, as GTA VI Explorer shows it
          const im = p.map?.image;
          if (im && Math.min(im.width || 0, im.height || 0) <= 32 && Math.max(im.width || 0, im.height || 0) >= 128) p.map = null;
          p.userData.sgPaint = true;
          m.dispose();
          return p;
        }
        const c = m.clone();
        c.side = sixMode ? m.side : (cut ? THREE.DoubleSide : THREE.FrontSide);
        if (role === 'decal') {
          Object.assign(c, {transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -4, side: THREE.FrontSide});
          if (c.isMeshPhysicalMaterial || 'clearcoat' in c) Object.assign(c, {clearcoat: 1, clearcoatRoughness: 0.03});
        } else if (sixMode && SIX_GLASS.test(n)) {
          Object.assign(c, {transparent: true, opacity: Math.min(c.opacity, 0.35), roughness: 0.03, metalness: 0.05, envMapIntensity: 1.25, depthWrite: false, side: THREE.DoubleSide});
          if (!c.map) c.color.set(0x1a2026);
          c.userData.sgGlass = {opacity: c.opacity, colour: c.color.clone()};
        } else if (sixMode && m.transparent && c.map) {
          // Textured alpha-blend decals, badges, and headlight lenses on six.mics.dev GLBs keep their full alpha texture
          Object.assign(c, {transparent: true, depthWrite: false, envMapIntensity: 0.95});
        } else if ((m.transparent && !LAMP.test(n)) || glassy) {
          // glass: see-through and glossy, tinted a little where the file gives it no picture
          Object.assign(c, {transparent: true, opacity: Math.min(c.opacity, 0.35), roughness: 0.02, metalness: 0, envMapIntensity: 1.2, depthWrite: false});
          if (!c.map) c.color.set(0x20262c);
          c.userData.sgGlass = {opacity: c.opacity, colour: c.color.clone()};
        } else if (m.transparent) {
          Object.assign(c, {opacity: Math.min(c.opacity, 0.7), roughness: 0.05, depthWrite: false});      // lamp lenses
        } else if (c.metalness >= 0.75) {
          Object.assign(c, {metalness: 1, roughness: Math.min(c.roughness, 0.15), envMapIntensity: 1.1});   // chrome
        } else if (role === 'wheel' && c.roughness >= 0.7) {
          Object.assign(c, {metalness: 0, roughness: 0.92, envMapIntensity: 0.4});                           // tyre rubber
        } else c.envMapIntensity = 0.9;
        m.dispose();
        return c;
      };
      o.material = Array.isArray(o.material) ? o.material.map(swap) : swap(o.material);
      for (const m of [].concat(o.material)) if (m.color) m.userData.sgBase = m.color.clone();
      o.userData.sgOwn = true;
      o.castShadow = role !== 'decal';
      o.receiveShadow = false;
      if (role === 'decal') o.renderOrder = 2;
    }
  }

  // the floor: a contact shadow always; on the high-detail setting a dark floor that takes the shadow
  stage() {
    for (const c of [...this.floor.children]) { this.floor.remove(c); if (c !== this.mirror) { c.geometry?.dispose(); c.material?.dispose(); } }
    this.mirror = null;
    const car = this.vehicle?.root;
    if (!car) { this.render(); return; }
    car.updateMatrixWorld(true);
    const box = new THREE.Box3().setFromObject(car, true);
    if (box.isEmpty()) return;
    const size = box.getSize(new THREE.Vector3()), c = box.getCenter(new THREE.Vector3()), y = box.min.y;
    const blob = new THREE.Mesh(new THREE.PlaneGeometry(size.x * 1.5, size.z * 1.25),
      new THREE.MeshBasicMaterial({map: this.shadowTex, transparent: true, depthWrite: false, toneMapped: false}));
    blob.rotation.x = -Math.PI / 2; blob.position.set(c.x, y + 0.004, c.z); blob.renderOrder = 1;
    this.floor.add(blob);
    if (this.key) {
      // the key light high and to the front left, wide enough not to throw hard edges
      this.key.position.set(c.x + size.z * 0.5, y + size.z * 1.8, c.z + size.z * 0.8);
      this.key.target.position.copy(c);
      this.key.target.updateMatrixWorld();
    }
    if (this.quality === 'hd') {
      const r = Math.max(size.x, size.z) * 1.5;
      // no mirror image: the car's pieces are skinned, and a clone(true) of a skinned mesh keeps the original's bones, so
      // a flipped copy came out as wheels, suspension and panels scattered under the car (the owner's 5 Dec screenshots)
      // the floor is unlit (a spotlit disc under a key light looks like a stage, not a studio), the shadow a layer of its own
      const floor = new THREE.Mesh(new THREE.CircleGeometry(r, 64), new THREE.MeshBasicMaterial({color: 0x101116, transparent: true,
        opacity: 0.9, alphaMap: this.fadeTex, depthWrite: false}));
      floor.rotation.x = -Math.PI / 2; floor.position.set(c.x, y, c.z);
      floor.userData.sgDisc = true; floor.visible = !(this.bd?.on || this.sixGar?.on);
      this.floor.add(floor);
      const shade = new THREE.Mesh(new THREE.CircleGeometry(r, 64), new THREE.ShadowMaterial({opacity: 0.45, depthWrite: false}));
      shade.rotation.x = -Math.PI / 2; shade.position.set(c.x, y + 0.002, c.z); shade.receiveShadow = true; shade.renderOrder = 1;
      this.floor.add(shade);
      if (this.key) {
        const s = this.key.shadow.camera, e = Math.max(size.x, size.z) * 0.9;
        Object.assign(s, {left: -e, right: e, top: e, bottom: -e, near: 0.1, far: size.z * 6});
        s.updateProjectionMatrix();
      }
    }
    this.sixGaragePlace();
    this.bdSchedule();
    if (this.addons?.cfg && Object.keys(this.addons.cfg).length) this.setAddonPack(this.addons.cfg);
    this.render();
  }

  // Measure the active vehicle's exact bounds and raycast down to find the real roof surface Y & width
  _carMetrics() {
    const car = this.vehicle?.root;
    if (!car) return null;
    car.updateMatrixWorld(true);
    const box = new THREE.Box3().setFromObject(car, true);
    if (box.isEmpty()) return null;
    const size = box.getSize(new THREE.Vector3());
    const center = box.getCenter(new THREE.Vector3());
    let roofY = box.max.y - size.y * 0.04;
    let roofZ = center.z - size.z * 0.02;
    try {
      const rc = new THREE.Raycaster();
      const down = new THREE.Vector3(0, -1, 0);
      const targets = [];
      car.traverse(o => { if (o.isMesh && o.visible && !o.userData.sixWheelPart) targets.push(o); });
      let bestY = -Infinity;
      for (const dz of [-0.08, 0.0, 0.08, -0.14]) {
        const z = center.z + size.z * dz;
        rc.set(new THREE.Vector3(center.x, box.max.y + 0.5, z), down);
        const hit = rc.intersectObjects(targets, false)[0];
        if (hit && hit.point.y > bestY && hit.point.y >= box.min.y + size.y * 0.65) {
          bestY = hit.point.y;
          roofZ = z;
        }
      }
      if (bestY > -Infinity) roofY = bestY;
    } catch { /* fallback to bounding box roof estimate */ }
    return {box, size, center, roofY, roofZ};
  }

  _clearAddonGroup() {
    const A = this.addons;
    if (!A) return;
    for (const l of [...A.extraSirenLights, ...A.wigwagLights, ...(A.ugLight ? [A.ugLight] : [])]) {
      l.parent?.remove(l); l.dispose?.();
    }
    for (const c of [...A.grp.children]) { A.grp.remove(c); disposeTree(c); }
    A.ugMesh = null; A.ugLight = null;
    A.wigwagMeshes = []; A.wigwagLights = [];
    A.extraSirenMeshes = []; A.extraSirenLights = [];
  }

  // Mount Vice Custom Add-On Packs onto the live 3D vehicle (Police lightbars, pushbar, spotlights,
  // antennas, wig-wags, 3D neon underglow, headlights/taillights, exhaust flames, and custom .glb props).
  async setAddonPack(cfg = {}) {
    const A = this.addons;
    if (!A || !this.renderer) return;
    A.cfg = cfg || {};
    const job = ++A.job;
    this._clearAddonGroup();
    const M = this._carMetrics();
    if (!M) { this.render(); return; }
    const {box, size, center, roofY, roofZ} = M;

    // 1. Real 3D Neon Underglow (radial glow disc + subtle under-chassis PointLight)
    const ugHex = String(cfg.underglow || '').trim();
    const ugCol = ugHex ? colourOf(ugHex) : null;
    if (ugCol) {
      const hexStr = '#' + ugCol.getHexString();
      const r = Math.round(ugCol.r * 255), g = Math.round(ugCol.g * 255), b = Math.round(ugCol.b * 255);
      const tex = radial([[0, `rgba(${r},${g},${b},0.85)`], [0.48, `rgba(${r},${g},${b},0.35)`], [1, `rgba(${r},${g},${b},0)`]]);
      tex.colorSpace = THREE.SRGBColorSpace;
      const ugGeo = new THREE.PlaneGeometry(size.x * 1.48, size.z * 1.18);
      const ugMat = new THREE.MeshBasicMaterial({map: tex, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false});
      const ugMesh = new THREE.Mesh(ugGeo, ugMat);
      ugMesh.rotation.x = -Math.PI / 2;
      ugMesh.position.set(center.x, box.min.y + 0.008, center.z);
      ugMesh.renderOrder = 2;
      A.grp.add(ugMesh);
      A.ugMesh = ugMesh;
      const ugL = new THREE.PointLight(hexStr, 2.2, Math.max(size.x, size.z) * 1.25, 2);
      ugL.position.set(center.x, box.min.y + 0.16, center.z);
      A.grp.add(ugL);
      A.ugLight = ugL;
    }

    // 2. Real 3D Headlights / DRLs + Red Taillights
    const hlHex = String(cfg.headlights || '').trim();
    const hlCol = hlHex ? colourOf(hlHex) : null;
    if (hlCol) {
      const hlY = box.min.y + size.y * 0.42;
      const hlX = size.x * 0.34;
      const frontZ = box.min.z - 0.02;
      const rearZ = box.max.z + 0.02;
      for (const sx of [-hlX, hlX]) {
        const bulb = new THREE.Mesh(
          new THREE.SphereGeometry(Math.max(0.055, size.x * 0.036), 14, 12),
          new THREE.MeshBasicMaterial({color: hlCol, transparent: true, opacity: 0.92, blending: THREE.AdditiveBlending, depthWrite: false})
        );
        bulb.position.set(center.x + sx, hlY, frontZ);
        A.grp.add(bulb);
        const coneGeo = new THREE.ConeGeometry(size.x * 0.22, size.z * 0.58, 18, 1, true);
        coneGeo.rotateX(-Math.PI / 2);
        const coneMat = new THREE.MeshBasicMaterial({color: hlCol, transparent: true, opacity: 0.14, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide});
        const cone = new THREE.Mesh(coneGeo, coneMat);
        cone.position.set(center.x + sx, hlY - 0.06, frontZ - size.z * 0.30);
        A.grp.add(cone);
        // Subtle red rear taillight glow
        const tail = new THREE.Mesh(
          new THREE.BoxGeometry(size.x * 0.14, size.y * 0.055, 0.03),
          new THREE.MeshBasicMaterial({color: 0xff1e2d, transparent: true, opacity: 0.85, blending: THREE.AdditiveBlending, depthWrite: false})
        );
        tail.position.set(center.x + sx, box.min.y + size.y * 0.48, rearZ);
        A.grp.add(tail);
      }
      const fl = new THREE.PointLight(hlCol, 2.4, size.z * 1.4, 2);
      fl.position.set(center.x, hlY, frontZ - 0.35);
      A.grp.add(fl);
    }

    // 3. Real 3D Exhaust Flame Preview (twin rear exhaust jet cones)
    const flHex = String(cfg.flame || '').trim();
    const flCol = flHex ? colourOf(flHex) : null;
    if (flCol) {
      const exY = box.min.y + size.y * 0.17;
      const exX = size.x * 0.27;
      const rearZ = box.max.z + 0.03;
      for (const sx of [-exX, exX]) {
        const outerGeo = new THREE.ConeGeometry(0.065, 0.52, 16, 1, true);
        outerGeo.rotateX(Math.PI / 2);
        const outer = new THREE.Mesh(outerGeo, new THREE.MeshBasicMaterial({color: flCol, transparent: true, opacity: 0.65, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide}));
        outer.position.set(center.x + sx, exY, rearZ + 0.25);
        const coreGeo = new THREE.ConeGeometry(0.032, 0.32, 12);
        coreGeo.rotateX(Math.PI / 2);
        const core = new THREE.Mesh(coreGeo, new THREE.MeshBasicMaterial({color: 0xffffff, transparent: true, opacity: 0.88, blending: THREE.AdditiveBlending, depthWrite: false}));
        core.position.set(center.x + sx, exY, rearZ + 0.16);
        A.grp.add(outer, core);
      }
      const rl = new THREE.PointLight(flCol, 2.6, size.z * 0.8, 2);
      rl.position.set(center.x, exY + 0.05, rearZ + 0.35);
      A.grp.add(rl);
    }

    // 4. Police & Emergency 3D Add-On Pack (streamed .glb assets + undercover visor/grille + wig-wags)
    const pol = cfg.police && typeof cfg.police === 'object' ? cfg.police : null;
    const loads = [];
    const registerSirenMeshes = (obj) => {
      obj.traverse(o => {
        if (!o.isMesh) return;
        o.castShadow = true;
        const n = (o.name || '') + ' ' + [].concat(o.material || []).map(matName).join(' ');
        if (/siren_l|siren_r|siren_c/i.test(n)) {
          const side = /siren_r/i.test(n) ? 1 : /siren_c/i.test(n) ? 2 : 0;
          for (const m of [].concat(o.material || [])) {
            if (m.emissive) m.userData.sgEmissive = {c: m.emissive.clone(), i: m.emissiveIntensity ?? 1};
          }
          A.extraSirenMeshes.push({o, side});
        }
      });
    };

    if (pol?.on) {
      const bar = pol.bar || 'valor_vbar';
      const barMap = {
        valor_vbar: '/api/assets3d/packs/file/glb/police_lightbar_valor.glb?v=2',
        slim_led: '/api/assets3d/packs/file/glb/police_lightbar_slim.glb?v=2',
        classic_beacon: '/api/assets3d/packs/file/glb/police_lightbar_classic.glb?v=2',
      };
      if (barMap[bar]) {
        loads.push(this.open({url: barMap[bar], meshopt: false}).then(obj => {
          const wScale = THREE.MathUtils.clamp((size.x * 0.64) / 1.18, 0.72, 1.35);
          obj.scale.setScalar(wScale);
          obj.position.set(center.x, roofY - 0.012, roofZ);
          registerSirenMeshes(obj);
          return obj;
        }).catch(() => null));
      } else if (bar === 'visor_undercover') {
        // Interior windshield visor bar + front grille pods + rear deck LED bar (stealth unmarked unit)
        const ug = new THREE.Group();
        const mkPod = (name, x, y, z, w, h, d, col) => {
          const m = new THREE.Mesh(
            new THREE.BoxGeometry(w, h, d),
            new THREE.MeshStandardMaterial({color: col, emissive: col, emissiveIntensity: 1.5, roughness: 0.15, metalness: 0.1})
          );
          m.name = name;
          m.position.set(x, y, z);
          return m;
        };
        const vz = center.z - size.z * 0.18, vy = roofY - size.y * 0.08;
        ug.add(mkPod('siren_l_visor', center.x - size.x * 0.16, vy, vz, size.x * 0.20, 0.036, 0.045, 0xff2020));
        ug.add(mkPod('siren_r_visor', center.x + size.x * 0.16, vy, vz, size.x * 0.20, 0.036, 0.045, 0x2050ff));
        const gz = box.min.z - 0.015, gy = box.min.y + size.y * 0.34;
        ug.add(mkPod('siren_l_grille', center.x - size.x * 0.15, gy, gz, 0.13, 0.035, 0.03, 0xff2020));
        ug.add(mkPod('siren_r_grille', center.x + size.x * 0.15, gy, gz, 0.13, 0.035, 0.03, 0x2050ff));
        const rz = center.z + size.z * 0.26, ry = roofY - size.y * 0.10;
        ug.add(mkPod('siren_l_deck', center.x - size.x * 0.15, ry, rz, size.x * 0.20, 0.034, 0.04, 0xff2020));
        ug.add(mkPod('siren_r_deck', center.x + size.x * 0.15, ry, rz, size.x * 0.20, 0.034, 0.04, 0x2050ff));
        registerSirenMeshes(ug);
        loads.push(Promise.resolve(ug));
      }

      if (pol.pushbar) {
        loads.push(this.open({url: '/api/assets3d/packs/file/glb/police_pushbar.glb?v=2', meshopt: false}).then(obj => {
          const pScale = THREE.MathUtils.clamp((size.x * 0.56) / 0.80, 0.72, 1.35);
          obj.scale.setScalar(pScale);
          obj.position.set(center.x, box.min.y + size.y * 0.11, box.min.z - 0.04);
          registerSirenMeshes(obj);
          return obj;
        }).catch(() => null));
      }

      if (pol.spotlights) {
        loads.push(this.open({url: '/api/assets3d/packs/file/glb/police_spotlight.glb?v=2', meshopt: false}).then(obj => {
          const grp = new THREE.Group();
          const left = obj;
          const right = obj.clone(true);
          const sy = roofY - size.y * 0.19;
          const sz = center.z - size.z * 0.16;
          left.position.set(center.x - size.x * 0.44, sy, sz);
          right.position.set(center.x + size.x * 0.44, sy, sz);
          right.scale.x = -1;
          grp.add(left, right);
          return grp;
        }).catch(() => null));
      }

      if (pol.antennas) {
        loads.push(this.open({url: '/api/assets3d/packs/file/glb/police_antennas.glb?v=2', meshopt: false}).then(obj => {
          const aScale = THREE.MathUtils.clamp(size.x / 1.85, 0.75, 1.25);
          obj.scale.setScalar(aScale);
          obj.position.set(center.x, roofY - 0.015, roofZ + size.z * 0.16);
          return obj;
        }).catch(() => null));
      }

      if (pol.wigwag) {
        const wy = box.min.y + size.y * 0.42;
        const wx = size.x * 0.34;
        const wz = box.min.z - 0.025;
        for (const [side, sx] of [[0, -wx], [1, wx]]) {
          const orb = new THREE.Mesh(
            new THREE.SphereGeometry(Math.max(0.065, size.x * 0.042), 14, 12),
            new THREE.MeshBasicMaterial({color: 0xffffff, transparent: true, opacity: 0.0, blending: THREE.AdditiveBlending, depthWrite: false})
          );
          orb.position.set(center.x + sx, wy, wz);
          A.grp.add(orb);
          A.wigwagMeshes.push({o: orb, side});
        }
      }
    }

    // 5. Optional User-Dropped Custom .glb Prop (/api/assets3d/packs/file/custom/<slug>.glb)
    if (cfg.customUrl && /^\/api\/assets3d\/packs\/file\/custom\/[a-z0-9_-]+\.glb$/i.test(cfg.customUrl)) {
      loads.push(this.open({url: cfg.customUrl, meshopt: false}).then(obj => {
        const anchor = cfg.customAnchor || 'roof';
        if (anchor === 'front_bumper') obj.position.set(center.x, box.min.y + size.y * 0.18, box.min.z - 0.06);
        else if (anchor === 'rear_bumper') obj.position.set(center.x, box.min.y + size.y * 0.22, box.max.z + 0.06);
        else if (anchor === 'floor') obj.position.set(center.x, box.min.y, center.z);
        else obj.position.set(center.x, roofY, roofZ);
        registerSirenMeshes(obj);
        return obj;
      }).catch(() => null));
    }

    const built = await Promise.all(loads);
    if (job !== A.job || !this.renderer || this.disposing) {
      for (const b of built) if (b) disposeTree(b);
      return;
    }
    for (const b of built) if (b) A.grp.add(b);

    // Dynamic red/blue/amber emergency PointLights reflecting onto roof paint & garage floor
    if (A.extraSirenMeshes.length || A.wigwagMeshes.length) {
      const top = roofY + 0.34, w = size.x * 0.38;
      for (const [col, dx] of [[0xff2020, -w], [0x2050ff, w]]) {
        const l = new THREE.PointLight(col, 0, Math.max(size.x, size.z) * 1.9, 2);
        l.position.set(center.x + dx, top, roofZ);
        A.grp.add(l);
        A.extraSirenLights.push(l);
      }
    }

    if (pol?.on) {
      if (pol.pattern) this.sirens.pattern = pol.pattern;
      this.sirens.on = (this.sirens.meshes.length + A.extraSirenMeshes.length + A.wigwagMeshes.length) > 0;
      this.sirens.t0 = performance.now();
      this.lightUp(this.sirens.on ? 0 : -1);
      if (pol.audio !== undefined) this.setSirenAudio(pol.audio);
      this.tick();
    } else if (!this.sirens.meshes.length) {
      this.setSirens(false);
    } else {
      this.render();
    }
  }

  // light bar lamps: the meshes of the files marked siren (the parts only this police or emergency configuration has)
  // that are lamps (see-through, emissive or named so), and any mesh or material named siren or light bar. Each takes
  // red or blue by its side of the car.
  findSirens() {
    const car = this.vehicle?.root, S = this.sirens;
    for (const l of S.lights) { l.parent?.remove(l); l.dispose?.(); }
    S.meshes = []; S.lights = [];
    if (!car) return;
    car.updateMatrixWorld(true);
    const cbox = new THREE.Box3().setFromObject(car, true), cx = cbox.getCenter(new THREE.Vector3()).x;
    car.traverse(o => {
      if (!o.isMesh || !o.visible) return;
      let fileSiren = false;
      for (let p = o; p && p !== car; p = p.parent) if (p.userData.sgSiren) fileSiren = true;
      const mats = [].concat(o.material);
      const lamp = mats.some(m => m.transparent || (m.emissive && m.emissive.getHex() !== 0) || SIREN.test(matName(m))) || SIREN.test(o.name);
      if (!(fileSiren && lamp) && !SIREN.test(o.name) && !mats.some(m => SIREN.test(matName(m)))) return;
      const b = new THREE.Box3().setFromObject(o, true), x = b.getCenter(new THREE.Vector3()).x;
      for (const m of mats) if (m.emissive) m.userData.sgEmissive = {c: m.emissive.clone(), i: m.emissiveIntensity};
      S.meshes.push({o, side: x < cx ? 0 : 1});
    });
    if (S.meshes.length) {
      const top = cbox.max.y + 0.15, c = cbox.getCenter(new THREE.Vector3()), w = (cbox.max.x - cbox.min.x) * 0.3;
      for (const [col, dx] of [[0xff2020, -w], [0x2050ff, w]]) {
        const l = new THREE.PointLight(col, 0, (cbox.max.z - cbox.min.z) * 1.4, 2);
        l.position.set(c.x + dx, top, c.z);
        this.root.add(l); S.lights.push(l);
      }
    }
    if (S.on) this.setSirens(true);
  }
  get hasSirens() { return (this.sirens.meshes.length + (this.addons?.extraSirenMeshes?.length || 0) + (this.addons?.wigwagMeshes?.length || 0)) > 0; }
  setSirens(on) {
    const S = this.sirens;
    S.on = !!on && this.hasSirens;
    S.t0 = performance.now();
    this.lightUp(S.on ? 0 : -1);
    if (!S.on) this.setSirenAudio('off');
    this.tick();
    return S.on;
  }
  setSirenPattern(pattern) {
    const ok = ['patrol', 'state', 'ems', 'amber', 'steady'];
    this.sirens.pattern = ok.includes(pattern) ? pattern : 'patrol';
    this.sirens.t0 = performance.now();
    if (this.sirens.on) { this.lightUp(0); this.tick(); }
    return this.sirens.pattern;
  }
  setSirenAudio(mode) {
    const S = this.sirens;
    const ok = ['off', 'wail', 'yelp', 'phaser'];
    const m = ok.includes(mode) && S.on ? mode : 'off';
    if (S.osc) { try { S.osc.stop(); S.osc.disconnect(); } catch {} S.osc = null; }
    if (S.lfo) { try { S.lfo.stop(); S.lfo.disconnect(); } catch {} S.lfo = null; }
    if (S.gain) { try { S.gain.disconnect(); } catch {} S.gain = null; }
    S.audio = m;
    const AC = window.AudioContext || window.webkitAudioContext;
    if (m === 'off' || !AC) { S.audio = 'off'; return 'off'; }
    try {
      if (!S.ac) S.ac = new AC();
      if (S.ac.state === 'suspended') S.ac.resume().catch(() => {});
      const osc = S.ac.createOscillator(), lfo = S.ac.createOscillator(), lfoGain = S.ac.createGain();
      const filter = S.ac.createBiquadFilter(), gain = S.ac.createGain();
      osc.type = 'sawtooth';
      filter.type = 'bandpass'; filter.frequency.value = 1150; filter.Q.value = 1.6;
      const cfg = m === 'wail'
        ? {base: 950, span: 380, rate: 0.28, wave: 'sine'}
        : m === 'phaser'
          ? {base: 1120, span: 440, rate: 7.5, wave: 'sawtooth'}
          : {base: 1050, span: 420, rate: 2.6, wave: 'sine'};
      osc.frequency.value = cfg.base;
      lfo.type = cfg.wave; lfo.frequency.value = cfg.rate; lfoGain.gain.value = cfg.span;
      gain.gain.value = 0.045;
      lfo.connect(lfoGain); lfoGain.connect(osc.frequency);
      osc.connect(filter); filter.connect(gain); gain.connect(S.ac.destination);
      osc.start(); lfo.start();
      S.osc = osc; S.lfo = lfo; S.gain = gain;
    } catch { S.audio = 'off'; }
    return S.audio;
  }
  // phase -1: off (the lamps as the file has them); otherwise the left side lit in even phases, the right in odd ones
  // across stock sirens + Police Add-On Pack lightbars, pushbar grille strobes, and headlight wig-wags
  lightUp(phase) {
    const S = this.sirens, pat = S.pattern || 'patrol', steady = REDUCED() || pat === 'steady';
    const PALETTES = {
      patrol: [0xff2020, 0x2050ff, 0xffffff],
      state:  [0x1d4ed8, 0xe0f2fe, 0x38bdf8],
      ems:    [0xff1e2d, 0xffffff, 0xff4040],
      amber:  [0xff9800, 0xffd166, 0xfff3c4],
      steady: [0xff2020, 0x2050ff, 0xffffff],
    };
    const colors = PALETTES[pat] || PALETTES.patrol;
    const allMeshes = [...S.meshes, ...(this.addons?.extraSirenMeshes || [])];
    for (const {o, side} of allMeshes) for (const m of [].concat(o.material)) {
      if (!m.emissive) continue;
      if (phase === -1) { const e = m.userData.sgEmissive; if (e) { m.emissive.copy(e.c); m.emissiveIntensity = e.i; } continue; }
      const lit = steady || (side === 2 ? true : (phase % 2) === side);
      const col = colors[side] ?? colors[0];
      m.emissive.set(col);
      if (m.color) m.color.set(col);
      m.emissiveIntensity = lit ? 6.5 : 0.14;
    }
    const allLights = [...S.lights, ...(this.addons?.extraSirenLights || [])];
    allLights.forEach((l, i) => {
      const side = i % 2;
      if (phase < 0) { l.intensity = 0; return; }
      l.color.set(colors[side]);
      l.intensity = (steady || (phase % 2) === side) ? 4.4 : 0;
    });
    for (const {o, side} of (this.addons?.wigwagMeshes || [])) {
      const m = o.material;
      if (!m) continue;
      if (phase < 0) { m.opacity = 0; continue; }
      const lit = steady || (phase % 2) !== side;
      m.opacity = lit ? 0.92 : 0.08;
    }
  }
  setSpin(on, byUser = false) {
    this.spin = !!on;
    this.controls.autoRotate = this.spin;
    if (byUser) this.host.dispatchEvent(new CustomEvent('sg-spin', {detail: this.spin}));
    this.tick();
  }
  // the frame loop runs only while something moves (the turntable, flashing lamps) and the page is visible
  tick() {
    const moving = this.renderer && !this.lost && (this.spin || (this.sirens.on && !REDUCED() && this.sirens.pattern !== 'steady')) && document.visibilityState !== 'hidden';
    this.controls.autoRotate = !!this.spin;
    if (!moving) { if (this.raf) cancelAnimationFrame(this.raf); this.raf = 0; this.render(); return; }
    if (this.raf) return;
    const step = () => {
      this.raf = 0;
      if (!this.renderer) return;
      // each side lit for 320 ms, then the other: about 1.6 flashes a second a side, under WCAG 2.3.1's three
      if (this.sirens.on && !REDUCED()) this.lightUp(Math.floor((performance.now() - this.sirens.t0) / 160) % 4 < 2 ? 0 : 1);
      this.controls.update();
      this.render();
      if ((this.spin || (this.sirens.on && !REDUCED() && this.sirens.pattern !== 'steady')) && document.visibilityState !== 'hidden') this.raf = requestAnimationFrame(step);
    };
    this.raf = requestAnimationFrame(step);
  }
  // window tint, shown only (the game's five: stock, light smoke, dark smoke, limo, pure black): the glass dress() marked
  setWindowTint(level = 0, draw = true) {
    if (!this.vehicle) return;
    const k = [0, 0.3, 0.55, 0.75, 0.9][Math.max(0, Math.min(4, level | 0))];
    this.vehicle.root.traverse(o => {
      if (!o.isMesh) return;
      for (const m of [].concat(o.material)) {
        const g = m.userData.sgGlass;
        if (!g) continue;
        m.opacity = g.opacity + (0.97 - g.opacity) * k;
        m.color.copy(g.colour).lerp(new THREE.Color(0x050608), k);
      }
    });
    if (draw) this.render();
  }
  // the body paint: the materials dress() marked as the primary paint ('#rrggbb' sRGB, null for the file's own).
  // On GTA VI Explorer six_vpart meshes, paint lives in COLOR_0 while neutral grey (17, 17, 18) marks matte trim/interior.
  setPaint(rgb, draw = true) {
    if (!this.vehicle) return false;
    const c = colourOf(rgb);
    let n = 0;
    const paintedGeos = new Set();
    this.vehicle.root.traverse(o => {
      if (!o.isMesh) return;
      for (const m of [].concat(o.material)) {
        if (m.userData.sixPaint) {
          const at = o.geometry?.attributes?.color;
          if (at && !paintedGeos.has(o.geometry)) {
            paintedGeos.add(o.geometry);
            const arr = at.array, k = at.itemSize;
            if (!o.geometry.userData.sixOrigColor) o.geometry.userData.sixOrigColor = arr.slice();
            const orig = o.geometry.userData.sixOrigColor;
            const sc = arr instanceof Float32Array ? 1 : 255;
            const g0 = (17 / 255) * sc, g2 = (18 / 255) * sc, eps = (1.2 / 255) * sc;
            for (let i = 0; i < at.count; i++) {
              const j = i * k;
              const isTrim = Math.abs(orig[j] - g0) <= eps && Math.abs(orig[j + 1] - g0) <= eps && Math.abs(orig[j + 2] - g2) <= eps;
              if (!c || isTrim) {
                arr[j] = orig[j]; arr[j + 1] = orig[j + 1]; arr[j + 2] = orig[j + 2];
              } else {
                arr[j] = c.r * sc; arr[j + 1] = c.g * sc; arr[j + 2] = c.b * sc;
              }
            }
            at.needsUpdate = true;
          }
          n++;
        } else if (m.userData.sgPaint) {
          m.color.copy(c || m.userData.sgBase || new THREE.Color(1, 1, 1));
          n++;
        }
      }
    });
    this.vehicle.colour = rgb ?? null;
    if (draw) this.render();
    return n > 0;
  }
  clear() {
    if (this.sirens) this.setSirenAudio('off');
    if (this.addons) { this.addons.job++; this._clearAddonGroup(); }
    if (this.mirror) { this.floor.remove(this.mirror); this.mirror = null; }
    for (const l of this.sirens?.lights || []) l.parent?.remove(l);
    if (this.sirens) { this.sirens.meshes = []; this.sirens.lights = []; }
    super.clear();
  }
  dispose() {
    this.setSirenAudio('off');
    if (this.sirens?.ac) { this.sirens.ac.close().catch(() => {}); this.sirens.ac = null; }
    if (this.raf) cancelAnimationFrame(this.raf);
    this.raf = 0;
    document.removeEventListener('visibilitychange', this.vis);
    this.clear();
    if (this.addons?.grp) { this.scene.remove(this.addons.grp); }
    if (this.sixGar) {
      this.sixGar.job++;
      for (const entry of this.sixGar.cache.values()) {
        if (entry.grp) { this.scene.remove(entry.grp); disposeTree(entry.grp); }
        entry.lamps?.traverse?.(l => l.dispose?.());
        entry.env?.dispose?.();
      }
      this.sixGar.cache.clear();
    }
    for (const c of [...this.floor.children]) { this.floor.remove(c); c.geometry?.dispose(); c.material?.dispose(); }
    this.shadowTex?.dispose(); this.fadeTex?.dispose();
    super.dispose();
  }
}
