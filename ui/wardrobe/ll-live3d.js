// Vice Custom - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// Live 3D Eyes, Tattoos, Skin Tone & Hair Colour painters built on LeonidaLabsSE by Boyley1996
// (ll-eyes3d.js & ll-tattoos3d.js), streaming textures/overlays from https://vicecustom.net/assets/wardrobe/.
import * as THREE from 'three';

const CDN = 'https://vicecustom.net/assets/wardrobe/';
const OV = CDN + 'previews/';

// ---- 1. Live 3D Eyes (ll-eyes3d.js)
const eyeCache = new Map();
const eyeLoader = new THREE.TextureLoader();
eyeLoader.setCrossOrigin('anonymous');

function loadEyeTex(url) {
  if (!eyeCache.has(url)) {
    eyeCache.set(
      url,
      eyeLoader.loadAsync(url).then(
        t => { t.colorSpace = THREE.SRGBColorSpace; t.flipY = false; t.anisotropy = 4; return t; },
        () => null,
      ),
    );
  }
  return eyeCache.get(url);
}

const EYE_RE = /_eyes(_full)?(\/|geom|shader|$)/i;
const isEye = o => o.isMesh && (EYE_RE.test(o.name || '') || [].concat(o.material).some(m => EYE_RE.test(m?.name || '')));

export async function paintEyes(root, url) {
  if (!root) return 0;
  const t = url ? await loadEyeTex(url) : null;
  let n = 0;
  root.traverse(o => {
    if (!isEye(o)) return;
    for (const m of [].concat(o.material)) {
      if (!m) continue;
      if (!('llEyeMap0' in m.userData)) m.userData.llEyeMap0 = m.map || null;
      const want = t || m.userData.llEyeMap0;
      if (m.map !== want) { m.map = want; m.needsUpdate = true; }
      n++;
    }
  });
  return n;
}

// ---- 2. Live 3D Tattoos (ll-tattoos3d.js)
let TAT_INDEX = null;
const loadOv = (dir, pre) =>
  fetch(OV + dir + '/ov-index.json', {cache: 'no-cache', mode: 'cors'})
    .then(r => (r.ok ? r.json() : {}))
    .catch(() => ({}))
    .then(j => Object.fromEntries(
      Object.entries(j || {}).map(([k, v]) => [
        pre ? k.replace('__', '__' + pre) : k,
        (v || []).map(x => ({...x, file: dir + '/' + x.file})),
      ]),
    ));

export const tattooIndex = () => (TAT_INDEX ||= Promise.all([loadOv('npctattoo', ''), loadOv('tattoo', 'p:')]).then(([a, b]) => ({...a, ...b})));

const tatImgs = new Map();
const loadTatImg = url => {
  if (!tatImgs.has(url)) {
    tatImgs.set(url, new Promise(ok => {
      const i = new Image();
      i.crossOrigin = 'anonymous';
      i.onload = () => ok(i);
      i.onerror = () => ok(null);
      i.src = url;
    }));
  }
  return tatImgs.get(url);
};

const TAT_STATE = new WeakMap();
function skinMeshes(root) {
  const out = [];
  root.traverse(o => { if (o.isMesh && !o.userData.llTattoo && /nude|head_/.test(o.name) && !/eyes/.test(o.name)) out.push(o); });
  return out;
}
const samePart = (mesh, part) => mesh.name === part || mesh.name.replace(/[^a-z0-9_]/gi, '') === String(part).replace(/[^a-z0-9_]/gi, '');

function tatLayer(st, src, uv, w, h) {
  const k = src.uuid + ':' + uv + ':' + w + 'x' + h;
  let L = st.layers.get(k);
  if (L) return L;
  const canvas = Object.assign(document.createElement('canvas'), {width: w, height: h});
  const tex = new THREE.CanvasTexture(canvas);
  tex.flipY = false; tex.colorSpace = THREE.SRGBColorSpace; tex.channel = uv; tex.anisotropy = 4;
  const s0 = [].concat(src.material)[0], mat = s0.clone();
  const back = s0.polygonOffset || s0.userData?.llBack;
  Object.assign(mat, {map: tex, transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: back ? 3 : -1, polygonOffsetUnits: back ? 9 : -2});
  for (const t of ['aoMap', 'lightMap', 'emissiveMap', 'alphaMap', 'normalMap', 'roughnessMap', 'metalnessMap']) mat[t] = null;
  if (mat.color) mat.color.set(0xffffff);
  if ('roughness' in mat) mat.roughness = 0.75;
  if ('metalness' in mat) mat.metalness = 0;
  for (const p of ['sheen', 'clearcoat', 'specularIntensity', 'transmission']) if (p in mat) mat[p] = 0;
  mat.needsUpdate = true;
  const m = src.isSkinnedMesh ? new THREE.SkinnedMesh(src.geometry, mat) : new THREE.Mesh(src.geometry, mat);
  if (src.isSkinnedMesh) m.bind(src.skeleton, src.bindMatrix);
  m.position.copy(src.position); m.quaternion.copy(src.quaternion); m.scale.copy(src.scale);
  m.name = src.name + ' tattoos'; m.renderOrder = 2; m.frustumCulled = false;
  m.userData = {llTattoo: true, sgLayer: src.userData.sgLayer};
  src.parent.add(m);
  L = {canvas, tex, mesh: m, src};
  st.layers.set(k, L);
  return L;
}

export async function paintTattoos(root, who, kits) {
  if (!root) return 0;
  const key = who + '|' + [...new Set(kits || [])].sort().join(',');
  let st = TAT_STATE.get(root);
  if (!st) TAT_STATE.set(root, st = {layers: new Map(), key: ''});
  if (st.key === key) return -1;
  st.key = key;
  const I = await tattooIndex(), skins = skinMeshes(root), jobs = new Map();
  let drawn = 0;
  for (const k of new Set(kits || [])) {
    let any = false;
    for (const rec of I[who + '__' + k] || []) {
      const bodyOf = n => (String(n).match(/_([fm]r1)_/) || [])[1];
      const src = skins.find(m => samePart(m, rec.part)) || (/_head_|^head_/.test(rec.part)
        ? skins.find(m => /_head_|^head_/.test(m.name) && !/eyes/.test(m.name) && bodyOf(m.name) === bodyOf(rec.part)) : null);
      if (!src) continue;
      const im = await loadTatImg(OV + rec.file);
      if (!im) continue;
      const L = tatLayer(st, src, rec.uv || 0, rec.w, rec.h);
      (jobs.get(L) || jobs.set(L, []).get(L)).push([rec, im]);
      any = true;
    }
    if (any) drawn++;
  }
  if (st.key !== key) return drawn;
  for (const L of st.layers.values()) {
    const list = jobs.get(L) || [], x = L.canvas.getContext('2d');
    x.clearRect(0, 0, L.canvas.width, L.canvas.height);
    x.filter = 'saturate(1.5) contrast(1.35) brightness(0.75)';
    for (const [rec, im] of list) { x.drawImage(im, rec.x, rec.y, rec.cw, rec.ch); x.drawImage(im, rec.x, rec.y, rec.cw, rec.ch); }
    x.filter = 'none';
    L.mesh.visible = list.length > 0 && L.src.visible !== false;
    L.tex.needsUpdate = true;
  }
  return drawn;
}

// ---- 3. Live 3D Skin Tone & Hair Colour tinting
const HAIR_RE = /hair|scalp|brow|lash|beard/i;
export function paintSkin(root, hex) {
  if (!root) return 0;
  let n = 0;
  const c = hex && /^#[0-9a-f]{6}$/i.test(hex) ? new THREE.Color(hex) : null;
  for (const o of skinMeshes(root)) {
    for (const m of [].concat(o.material)) {
      if (!m?.color) continue;
      if (!m.userData.llSkin0) m.userData.llSkin0 = m.color.clone();
      if (c) m.color.copy(m.userData.llSkin0).lerp(c, 0.55);
      else m.color.copy(m.userData.llSkin0);
      m.needsUpdate = true;
      n++;
    }
  }
  return n;
}

export function paintHair(root, hex) {
  if (!root) return 0;
  let n = 0;
  const c = hex && /^#[0-9a-f]{6}$/i.test(hex) ? new THREE.Color(hex) : null;
  root.traverse(o => {
    if (!o.isMesh || o.userData.llTattoo) return;
    if (!HAIR_RE.test(o.name || '') && ![].concat(o.material).some(m => HAIR_RE.test(m?.name || ''))) return;
    for (const m of [].concat(o.material)) {
      if (!m?.color) continue;
      if (!m.userData.llHair0) m.userData.llHair0 = m.color.clone();
      if (c) m.color.copy(c);
      else m.color.copy(m.userData.llHair0);
      m.needsUpdate = true;
      n++;
    }
  });
  return n;
}
