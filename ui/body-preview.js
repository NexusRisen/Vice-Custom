// Vice Custom / Save Garage - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// Live 3D body-slider preview ported from Save Garage PR #464 and adapted for Vice Custom's viewer3d.js.
import * as THREE from 'three';

// The Wardrobe's +1/-1 files are absolute local transforms, each exported
// against neutral. Subtract neutral first: applying a whole file directly
// would reset unrelated parts of Lucia's or Jason's preset.
export function controlName(label) {
  const [group, part] = label.split(': ');
  if (group === 'Muscle' || group === 'Weight') {
    return 'gc' + group.toLowerCase() + (part === 'obliques' ? 'muffin' : part.replaceAll(' ', ''));
  }
  return ({
    'Belly: roundness': 'gcbellyround', 'Breasts: plastic': 'gcplasticbreasts',
    'Breasts: spacing': 'gcbreastspacing',
    'Chest: height': 'gcchestheight', 'Chest: lift': 'gcbreastheight',
    'Chest: volume': 'gcbreasts', 'Butt: shape': 'gcbutt',
    'Hip: height': 'gchipheight', 'Thigh: upper width': 'gchipwidth'
  })[label];
}

export function poseDelta(rest, neutral, target) {
  const changes = new Map();
  for (const key of new Set([...Object.keys(neutral), ...Object.keys(target)])) {
    const home = rest.get(key);
    if (!home) continue;
    const read = (pose, field, i) => {
      const v = pose[key]?.[field];
      if (!v) return home[i].clone();
      if (!Array.isArray(v) || v.length !== (i === 1 ? 4 : 3) || !v.every(Number.isFinite)) throw new Error('Invalid pose');
      return home[i].clone().fromArray(v);
    };
    const t = read(target, 't', 0).sub(read(neutral, 't', 0));
    const r = read(target, 'r', 1).normalize().multiply(read(neutral, 'r', 1).normalize().invert());
    const s = read(target, 's', 2).divide(read(neutral, 's', 2));
    if (!s.toArray().every(x => Number.isFinite(x) && x > 0)) continue;
    if (t.lengthSq() < 1e-12 && Math.abs(r.w) > 1 - 1e-12 && s.toArray().every(x => Math.abs(x - 1) < 1e-6)) continue;
    changes.set(key, {t, r, s});
  }
  return changes;
}

export function blendPose(rest, deltas, amounts) {
  const mixed = new Map(), fallback = {};
  // Fixed order makes overlapping rotations independent of the drag order.
  for (const label of Object.keys(amounts).sort()) {
    const value = amounts[label], control = controlName(label);
    if (!control || !value) continue;
    const minus = value < 0 && deltas.has(control + '-1');
    const delta = deltas.get(control + (minus ? '-1' : '+1'));
    if (!delta?.size) { fallback[label] = value; continue; }
    const w = minus ? -value : value;
    for (const [key, change] of delta) {
      if (!mixed.has(key)) mixed.set(key, rest.get(key).map(v => v.clone()));
      const [t, r, s] = mixed.get(key);
      t.addScaledVector(change.t, w);
      const q = new THREE.Quaternion().slerp(change.r, Math.abs(w));
      r.premultiply(w < 0 ? q.invert() : q);
      // When only +1 exists, mirror the relative scale by its reciprocal.
      const scale = new THREE.Vector3(1, 1, 1).lerp(change.s, Math.abs(w));
      if (w < 0) s.divide(scale); else s.multiply(scale);
    }
  }
  const bones = {};
  for (const [key, [t, r, s]] of mixed) bones[key] = {t: t.toArray(), r: r.toArray(), s: s.toArray()};
  return {bones, fallback};
}

// Fetch the same controls regardless of a save's contents. Prioritise chest
// controls, limit concurrent downloads and cancel on character change.
const controlCache = new Map();
async function loadControls(urls, rest, signal, ready) {
  if (!urls?.neutral) return;
  async function read(url) {
    if (controlCache.has(url)) return controlCache.get(url);
    const response = await fetch(url, {credentials: 'omit', referrerPolicy: 'no-referrer', signal});
    if (!response.ok) throw new Error('Pose unavailable');
    const {bones} = await response.json();
    if (!bones || typeof bones !== 'object') throw new Error('Missing pose bones');
    controlCache.set(url, bones);
    return bones;
  }
  const neutral = await read(urls.neutral);
  const keys = Object.keys(urls).filter(k => /^gc(?:weight[a-z]+|muscle[a-z]+|bellyround|plasticbreasts|breastspacing|chestheight|breastheight|breasts|butt|hipheight|hipwidth)[+-]1$/.test(k))
    .sort((a, b) => Number(/chest|breast/.test(b)) - Number(/chest|breast/.test(a)));
  async function next() {
    while (keys.length && !signal.aborted) {
      const key = keys.shift();
      try {
        const delta = poseDelta(rest, neutral, await read(urls[key]));
        if (!signal.aborted) ready(key, delta);
      } catch { /* Missing files retain the geometric estimate. */ }
    }
  }
  await Promise.all(Array.from({length: 4}, next));
}

// Fallback for the mannequin or unavailable poses. Estimate local displacements in
// bind space, before any stance bends the arms. Distances are fractions of standing
// height. Never infer a shape for an unidentified control.
const bell = x => Math.max(0, 1 - x * x) ** 2;
const clamp = x => Math.max(0, Math.min(1, x));
function offsets(add, x, y, z, arm) {
  const side = Math.sign(x), width = Math.abs(x);
  const bulk = (part, w, dx, dz) => {
    add('Weight: ' + part, w, dx, 0, dz);
    add('Muscle: ' + part, w * .75, dx, 0, dz);
  };
  if (arm) {
    const {t, dx, dy, dz} = arm;
    const segment = (part, w) => {
      add('Weight: ' + part, w, dx, dy, dz);
      add('Muscle: ' + part, w * .8, dx, dy, dz);
    };
    segment('shoulder', bell(t / .62));
    segment('upper arm', bell((t - .52) / .58));
    segment('forearm', bell((t - 1.38) / .62));
    const b = bell((t - .55) / .46);
    add('Muscle: biceps', b * clamp(dz * 80), dx, dy, dz);
    add('Muscle: triceps', b * clamp(-dz * 80), dx, dy, dz);
    return;
  }
  if (width > .16) return; // hands in the bind pose
  const band = (centre, radius) => bell((y - centre) / radius);
  const front = clamp(z * 40), back = clamp(-z * 40);
  const leg = x - side * .052;
  bulk('calf', band(.205, .125), leg * .34, z * .34);
  bulk('thigh', band(.41, .145), leg * .33, z * .32);
  add('Thigh: upper width', band(.465, .09), leg * .36, 0, 0);
  const hip = band(.528, .095);
  bulk('hip', hip, x * .19, z * .08);
  add('Hip: height', hip * clamp(width * 16), 0, .026, 0);
  const seat = band(.505, .085) * back;
  bulk('butt', seat, x * .08, -.027);
  add('Butt: shape', seat, x * .05, .009, -.026);
  bulk('obliques', band(.625, .105), x * .24, z * .08);
  bulk('belly', band(.595, .1) * front, x * .08, .033);
  add('Belly: roundness', band(.595, .095) * front, x * .06, -.004, .036);
  bulk('back', band(.722, .128) * back, x * .12, -.02);
  const chest = band(.733, .085) * front;
  bulk('chest', chest, x * .12, .018);
  add('Chest: volume', chest, x * .13, 0, .031);
  add('Chest: height', chest, 0, .021, 0);
  add('Chest: lift', chest * clamp(z * 13), 0, .016, .008);
  add('Breasts: plastic', chest, x * .11, .012, .034);
  add('Breasts: spacing', chest, side * .018, 0, 0);
  bulk('neck', band(.855, .052), x * .32, z * .32);
}

// Project onto shoulder-elbow and elbow-wrist segments. This also works on
// the local mannequin, whose arms are already lowered.
function onArm(p, joints) {
  let best = .055 ** 2, hit = null;
  for (let i = 0; i < 2; i++) {
    const a = joints[i], d = joints[i + 1].clone().sub(a);
    const lenSq = d.lengthSq();
    if (lenSq < 1e-10) continue;
    const v = p.clone().sub(a), t = v.dot(d) / lenSq;
    v.addScaledVector(d, -clamp(t));
    if (v.lengthSq() < best && t >= -.22 && t <= 1.22) {
      best = v.lengthSq();
      hit = {t: i + t, dx: v.x * .38, dy: v.y * .38, dz: v.z * .38};
    }
  }
  return hit;
}

export function bindShape(root, arms) {
  root.updateMatrixWorld(true);
  const box = new THREE.Box3().setFromObject(root, true), height = box.max.y - box.min.y;
  if (!Number.isFinite(height) || height <= 1e-5) return () => {};
  const origin = box.getCenter(new THREE.Vector3());
  origin.y = box.min.y;
  const normalise = p => p.sub(origin).multiplyScalar(1 / height);
  const segments = arms.map(line => line.map(p => normalise(p.clone())));
  const meshes = [];
  root.traverse(o => {
    if (!o.isMesh || !o.geometry?.attributes?.position) return;
    const g = o.geometry, src = g.attributes.position;
    const base = new Float32Array(src.count * 3), pos = new THREE.BufferAttribute(base.slice(), 3);
    const inverse = new THREE.Matrix3().setFromMatrix4(o.matrixWorld).invert().multiplyScalar(height);
    const p = new THREE.Vector3(), delta = new THREE.Vector3(), changes = new Map();
    let index;
    function add(key, strength, dx, dy, dz) {
      if (!strength) return;
      delta.set(dx, dy, dz).multiplyScalar(strength).applyMatrix3(inverse);
      if (!changes.has(key)) changes.set(key, []);
      changes.get(key).push(index, delta.x, delta.y, delta.z);
    }
    for (index = 0; index < base.length; index += 3) {
      p.fromBufferAttribute(src, index / 3).toArray(base, index);
      normalise(p.applyMatrix4(o.matrixWorld));
      if (p.y < .07 || p.y > .91) continue;
      const arm = segments.length === 2 && p.y > .4 && Math.abs(p.x) > .065 && onArm(p, segments[p.x > 0 ? 1 : 0]);
      offsets(add, p.x, p.y, p.z, arm);
    }
    if (!changes.size) return;
    pos.array.set(base);
    g.setAttribute('position', pos);
    for (const [key, list] of changes) changes.set(key, Float32Array.from(list));
    meshes.push({g, base, pos, changes});
  });
  return amounts => {
    for (const {g, base, pos, changes} of meshes) {
      const out = pos.array;
      out.set(base);
      for (const [key, amount] of Object.entries(amounts)) {
        const list = changes.get(key);
        if (!list || !amount) continue;
        for (let i = 0; i < list.length; i += 4) {
          const j = list[i];
          out[j] += amount * list[i + 1];
          out[j + 1] += amount * list[i + 2];
          out[j + 2] += amount * list[i + 3];
        }
      }
      pos.needsUpdate = true;
      if (!g.attributes.skinIndex) g.computeVertexNormals(); // keep the authored skin normals and welded seams
    }
  };
}

// Local fitting form for builds without the hosted models. Each section is
// [height, horizontal radius, depth radius, horizontal centre, depth centre].
export function mannequin(who) {
  const root = new THREE.Group(), wide = who === 'jason', arms = [];
  const mat = new THREE.MeshStandardMaterial({color: 0x94baca, roughness: .65});
  function form(rows, side = 1) {
    const path = rows.map(([y, rx, rz, x = 0, z = 0]) => [y, rx, rz, x * side, z]);
    const curves = path[0].map((_, i) => new THREE.CatmullRomCurve3(path.map(r => new THREE.Vector3(r[0], r[i], 0))));
    const verts = [], faces = [], n = 36;
    for (let j = 0; j <= 48; j++) {
      const [y, rx, rz, x, z] = curves.map(c => c.getPoint(j / 48).y);
      for (let k = 0; k < n; k++) {
        const a = k * 2 * Math.PI / n, i = j * n + k, b = j * n + (k + 1) % n;
        verts.push(x + rx * Math.sin(a), y, z + rz * Math.cos(a));
        if (j) faces.push(i - n, b - n, i, i, b - n, b);
      }
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(verts, 3));
    g.setIndex(faces); g.computeVertexNormals();
    root.add(new THREE.Mesh(g, mat));
  }
  form([[.45,0,0],[.49,.092,.07],[.53,wide ? .092:.105,.076],[.62,wide ? .086:.071,.058],
    [.73,wide ? .117:.094,.079],[.792,wide ? .121:.098,.063],[.823,.066,.042],[.85,.032,.034],[.9,.032,.032],[.91,0,0]]);
  form([[.864,0,0,0,.026],[.89,.042,.046,0,.012],[.943,.051,.059],[.982,.04,.042],[1,0,0]]);
  for (const s of [-1, 1]) {
    form([[0,0,0,.056,.026],[.012,.028,.069,.056,.026],[.044,.022,.03,.056],[.084,.018,.021,.056],
      [.205,.035,.041,.055,-.006],[.296,.032,.034,.054,.006],[.41,.05,.056,.052],[.5,.055,.068,.05],[.55,0,0,.05]], s);
    const a = wide ? .123 : .102;
    form([[.37,0,0,a+.075],[.415,.018,.029,a+.072],[.466,.015,.016,a+.066],[.56,.027,.032,a+.053],
      [.622,.023,.025,a+.04],[.722,.032,.036,a+.019],[.786,.036,.041,a],[.82,0,0,a-.008]], s);
    arms.push([[a,.786],[a+.04,.622],[a+.066,.466]].map(([x,y]) => new THREE.Vector3(x*s,y,0)));
  }
  return {root, arms};
}

function isSkinMat(m) {
  const n = String(m?.name || '');
  return /skin|body|head|hand|feet|ped_skin/i.test(n);
}

// Some garments carry almost none of the fine chest weights. For close-fitting
// tops, transfer the underlying surface weights once in bind space. Retain the
// original rig at hems and wherever the fabric is far from the skin.
function fitChest(root, garments) {
  const cell = .045, grid = new Map();
  const key = (x, y, z) => (x * 1024 + y) * 1024 + z;
  const index = p => [p.x, p.y, p.z].map(x => Math.floor(x / cell));
  const point = (o, i) => new THREE.Vector3().fromBufferAttribute(o.geometry.attributes.position, i).applyMatrix4(o.bindMatrix);
  root.traverse(o => {
    if (!o.isSkinnedMesh || ![].concat(o.material).some(isSkinMat)) return;
    const {skinIndex, skinWeight, position} = o.geometry.attributes;
    if (!skinIndex || !skinWeight || !position) return;
    const flags = o.skeleton.bones.map(b => /Breast|Pectoralis|Cleavage|Sternum|BraStrap|PecUpper/.test(b.name));
    for (let i = 0; i < position.count; i++) {
      let w = 0;
      for (let k = 0; k < 4; k++) if (flags[skinIndex.getComponent(i, k)]) w += skinWeight.getComponent(i, k);
      if (w < .01) continue;
      const p = point(o, i), id = key(...index(p));
      if (!grid.has(id)) grid.set(id, []);
      grid.get(id).push({p, i, skinIndex, skinWeight, skeleton: o.skeleton});
    }
  });
  if (!grid.size) return;
  for (const garment of garments) garment.traverse(o => {
    if (!o.isSkinnedMesh) return;
    const g = o.geometry, {skinIndex, skinWeight, position} = g.attributes;
    if (!skinIndex || !skinWeight || !position) return;
    const bones = [...o.skeleton.bones], inverses = [...o.skeleton.boneInverses];
    const ids = new Map(), indices = new Uint16Array(position.count * 4), weights = new Float32Array(indices.length);
    for (let i = 0; i < position.count; i++) {
      const p = point(o, i), [a, b, c] = index(p), nearby = [];
      for (let x = a - 1; x <= a + 1; x++) for (let y = b - 1; y <= b + 1; y++) for (let z = c - 1; z <= c + 1; z++) {
        const group = grid.get(key(x, y, z));
        if (group) for (const v of group) {
          const d = v.p.distanceToSquared(p);
          if (d < cell * cell) nearby.push({v, d});
        }
      }
      const mix = new Map();
      const add = (id, w) => mix.set(id, (mix.get(id) || 0) + w);
      const closest = nearby.sort((x, y) => x.d - y.d).slice(0, 4);
      const f = closest.length ? clamp((cell - Math.sqrt(closest[0].d)) / .022) : 0;
      for (let k = 0; k < 4; k++) add(skinIndex.getComponent(i, k), (1 - f) * skinWeight.getComponent(i, k));
      const sum = closest.reduce((s, x) => s + 1 / (x.d + 1e-5), 0);
      for (const {v, d} of closest) for (let k = 0; k < 4; k++) {
        const j = v.skinIndex.getComponent(v.i, k), bone = v.skeleton.bones[j];
        if (!ids.has(bone)) {
          ids.set(bone, bones.length);
          bones.push(bone);
          inverses.push(v.skeleton.boneInverses[j]);
        }
        add(ids.get(bone), f * v.skinWeight.getComponent(v.i, k) / ((d + 1e-5) * sum));
      }
      const top = [...mix].sort((x, y) => y[1] - x[1]).slice(0, 4);
      const total = top.reduce((s, pair) => s + pair[1], 0);
      if (total > 0) top.forEach(([id, w], k) => { indices[i * 4 + k] = id; weights[i * 4 + k] = w / total; });
    }
    if (!ids.size) return;
    g.setAttribute('skinIndex', new THREE.BufferAttribute(indices, 4));
    g.setAttribute('skinWeight', new THREE.BufferAttribute(weights, 4));
    o.bind(new THREE.Skeleton(bones, inverses), o.bindMatrix);
  });
}

function tiersForSrc(src, quality) {
  if (!src) return [];
  const out = [];
  if (quality === 'hd' && src.hd) out.push({src: src.hd, tier: 'hd'});
  if (src.web) out.push({src: src.web, tier: 'web'});
  if (quality !== 'hd' && src.hd) out.push({src: src.hd, tier: 'hd'});
  return out;
}

function armsFrom(root, bones, who) {
  if (bones?.size) {
    const have = ['L', 'R'].every(s => ['UpperArm', 'Forearm', 'Hand'].every(p => bones.has('SKEL_' + s + '_' + p)));
    if (have) {
      const arms = ['L', 'R'].map(side => ['UpperArm', 'Forearm', 'Hand'].map(part =>
        bones.get('SKEL_' + side + '_' + part).getWorldPosition(new THREE.Vector3())));
      arms.sort((a, b) => a[0].x - b[0].x);
      return arms;
    }
  }
  root.updateMatrixWorld(true);
  const box = new THREE.Box3().setFromObject(root, true);
  const h = box.max.y - box.min.y;
  const c = box.getCenter(new THREE.Vector3());
  const a = who === 'jason' ? .123 : .102;
  return [-1, 1].map(s => [[a, .786], [a + .04, .622], [a + .066, .466]].map(([x, y]) =>
    new THREE.Vector3(c.x + x * s * h, box.min.y + y * h, c.z)));
}

export function createPreview(host, who, {Viewer, disposeTree}, T, quality) {
  const canvas = host.querySelector('.bs-canvas'), status = host.querySelector('.bs-status');
  const viewer = new Viewer(canvas, {view: [.22, .04, 1], quality, backdrop: null, floor: false});

  const controller = new AbortController(), {signal} = controller;
  let shape, amounts = {}, frame = 0, loading = false;
  const before = host.querySelector('[data-before]'), dots = host.querySelector('[data-dots]');
  let saved = {}, showingSaved = false, bounds;
  const markers = [
    ['Neck', 0, .85, .035], ['Chest', 0, .735, .08], ['Back', 0, .72, -.07],
    ['Belly', 0, .605, .064], ['Hips', .073, .52, .055], ['Hips', -.073, .52, .055],
    ['Arms', .13, .69, .025], ['Arms', -.13, .69, .025],
    ['Legs', .055, .38, .055], ['Legs', -.055, .38, .055]
  ].map(([region, x, y, z]) => {
    const button = document.createElement('button');
    button.type = 'button';
    button.dataset.dot = region;
    button.title = T(region);
    button.setAttribute('aria-label', T(region));
    canvas.append(button);
    return {button, x, y, z};
  });
  function placeMarkers() {
    if (!bounds || !viewer.camera || !viewer.controls) return;
    const centre = bounds.getCenter(new THREE.Vector3()), height = bounds.max.y - bounds.min.y;
    const direction = viewer.camera.position.clone().sub(viewer.controls.target).normalize();
    for (const {button, x, y, z} of markers) {
      const p = new THREE.Vector3(centre.x + x * height, bounds.min.y + y * height, centre.z + z * height);
      if (button.dataset.dot === 'Arms' && viewer.base?.bones?.size) {
        const u = viewer.base.bones.get('SKEL_' + (x > 0 ? 'L_' : 'R_') + 'UpperArm');
        const f = viewer.base.bones.get('SKEL_' + (x > 0 ? 'L_' : 'R_') + 'Forearm');
        if (u && f) p.copy(u.getWorldPosition(new THREE.Vector3())).lerp(f.getWorldPosition(new THREE.Vector3()), .52);
      }
      p.project(viewer.camera);
      button.hidden = dots.getAttribute('aria-pressed') === 'false' || direction.z * z < 0 ||
        (Math.abs(direction.x) > .94 && direction.x * x < 0) ||
        Math.abs(p.x) > 1 || Math.abs(p.y) > 1 || Math.abs(p.z) > 1;
      button.style.left = (p.x + 1) * 50 + '%';
      button.style.top = (1 - p.y) * 50 + '%';
    }
  }
  viewer.onChange = placeMarkers;
  function frameBody() {
    viewer.frame();
    if (!viewer.base?.root) return;
    bounds = new THREE.Box3().setFromObject(viewer.base.root, true);
    if (viewer.base.bones.size || bounds.max.y - bounds.min.y > 1.2) {
      const shift = .145 * (bounds.max.y - bounds.min.y);
      viewer.controls.target.y += shift;
      viewer.camera.position.y += shift;
      viewer.zoom(.71);
    }
    placeMarkers();
  }
  function draw() {
    frame = 0;
    if (shape) shape(showingSaved ? saved : amounts);
    viewer.render();
  }
  function local() {
    const {root, arms} = mannequin(who);
    shape = bindShape(root, arms);
    viewer.useBase(root);
    frameBody();
    status.textContent = T('Mannequin');
    draw();
  }
  local();
  host.addEventListener('click', e => {
    const angle = e.target.closest('[data-angle]')?.dataset.angle;
    if (e.target === before) {
      showingSaved = !showingSaved;
      before.setAttribute('aria-pressed', showingSaved);
      if (!frame) frame = requestAnimationFrame(draw);
    }
    if (e.target === dots) {
      dots.setAttribute('aria-pressed', dots.getAttribute('aria-pressed') !== 'true');
      placeMarkers();
    }
    if (!bounds) return;
    if (angle === 'torso' || angle === 'legs' || angle === 'face') {
      viewer.preset('front');
      const shift = (angle === 'face' ? .404 : angle === 'torso' ? .21 : -.22) * (bounds.max.y - bounds.min.y);
      viewer.controls.target.y += shift;
      viewer.camera.position.y += shift;
      viewer.zoom(angle === 'face' ? .24 : .57);
    } else if (angle) viewer.preset(angle);
  }, {signal});
  return {
    highlight(region) {
      for (const {button} of markers) button.setAttribute('aria-pressed', button.dataset.dot === region);
    },
    update(next, original = saved) {
      saved = original;
      showingSaved = false;
      before.setAttribute('aria-pressed', 'false');
      amounts = next;
      if (!frame) frame = requestAnimationFrame(draw);
    },
    async load(character, outfit, {model, name, npcGlb} = {}) {
      if (loading) return;
      loading = true;
      // 1) If an NPC Swap model with a 3D GLB was chosen, preview it directly with body slider deformation.
      if (model && model !== 'own' && model !== 'mixed' && npcGlb) {
        status.textContent = T('Loading…');
        try {
          const root = await viewer.open({url: npcGlb, meshopt: false}, {signal});
          if (signal.aborted) { disposeTree(root); return; }
          viewer.useBase(root);
          const arms = armsFrom(root, viewer.base.bones, who);
          const estimate = bindShape(root, arms);
          shape = values => estimate(values);
          frameBody();
          status.textContent = name || model;
          draw();
          return;
        } catch (e) {
          if (signal.aborted) return;
          console.info('Body preview NPC GLB:', e?.code || e?.name || e);
          if (!character?.base) {
            status.textContent = (name || model) + ' · ' + T('Mannequin');
            return;
          }
        }
      }
      if (!character?.base) {
        status.textContent = T('Mannequin');
        return;
      }
      status.textContent = T('Loading…');
      const clothing = [];
      for (const item of outfit || []) {
        let piece = null;
        for (const {src} of tiersForSrc(item.src, quality)) {
          try { piece = await viewer.open(src, {signal}); break; }
          catch { if (signal.aborted) { clothing.forEach(disposeTree); return; } }
        }
        if (piece) clothing.push({obj: piece, item});
      }
      let dressed = false;
      for (const {src, tier} of tiersForSrc(character.base, quality)) {
        try {
          const root = await viewer.loadBase(src, {meshLayers: character.layers || {}, defer: true, signal});
          if (signal.aborted) return;
          root.visible = true;
          const arms = armsFrom(root, viewer.base.bones, who);
          clothing.forEach(({obj, item}, i) => {
            const {layer, hides, tint, rgb} = item;
            viewer.putSlot('fit-' + i, obj, {layer, hides, tint: tint ?? rgb ?? null, fabric: true, defer: true});
          });
          if (who === 'lucia' && viewer.base.bones.size) {
            fitChest(root, clothing.filter(({item}) => ['top', 'full'].includes(item.slot)).map(x => x.obj));
          }
          // Attach character base hair if present
          if (character.hair) {
            for (const {src: hsrc} of tiersForSrc(character.hair, quality)) {
              try {
                const hobj = await viewer.open(hsrc, {signal});
                if (!signal.aborted) viewer.putSlot('base-hair', hobj, {tint: character.hairColor ?? null, defer: true});
                break;
              } catch { if (signal.aborted) return; }
            }
          }
          if (character.beard) {
            for (const {src: bsrc} of tiersForSrc(character.beard, quality)) {
              try {
                const bobj = await viewer.open(bsrc, {signal});
                if (!signal.aborted) viewer.putSlot('base-beard', bobj, {tint: character.hairColor ?? null, defer: true});
                break;
              } catch { if (signal.aborted) return; }
            }
          }
          dressed = true;
          const estimate = bindShape(root, arms), {rest} = viewer.base, deltas = new Map();
          let usedEstimate = false;
          shape = values => {
            if (rest.size && deltas.size) {
              const {bones, fallback} = blendPose(rest, deltas, values);
              const needsEstimate = Object.keys(fallback).length > 0;
              if (needsEstimate || usedEstimate) estimate(fallback);
              usedEstimate = needsEstimate;
              viewer.setPose({bones}, false);
            } else {
              estimate(values);
            }
          };
          if (rest.size && character.poses?.neutral) {
            loadControls(character.poses, rest, signal, (key, delta) => {
              deltas.set(key, delta);
              const current = showingSaved ? saved : amounts;
              if (!frame && Object.keys(current).some(label => current[label] && controlName(label) === key.slice(0, -2))) {
                frame = requestAnimationFrame(draw);
              }
            }).catch(() => { /* Geometric estimate remains active offline. */ });
          }
          viewer.cull(false);
          frameBody();
          status.textContent = (model && model !== 'own' ? name : T('Base model')) + ({hd: ' · HD'}[tier] || '');
          draw();
          break;
        } catch (e) {
          if (signal.aborted) break;
          console.info('Body preview:', tier, e?.code || e?.name || e);
          local();
          if (dressed) return;
        }
      }
      if (!dressed) clothing.forEach(({obj}) => disposeTree(obj));
    },
    dispose() {
      controller.abort();
      cancelAnimationFrame(frame);
      viewer.dispose();
    }
  };
}
