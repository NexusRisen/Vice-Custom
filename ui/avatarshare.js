// Vice Custom - Character & Avatar Share Codes (GNU GPL v3; see LICENSE).
// Mirrors engine/avatarshare.py and website/includes/showcase_lib.php byte-for-byte:
//   SGA1-L-<base64url(compact_json + crc32_be4)>  (Lucia / female avatar)
//   SGA1-J-<base64url(compact_json + crc32_be4)>  (Jason / male avatar)
(() => {
  'use strict';

  const VERSION = 1, PREFIX = 'SGA1';
  const WHO = {L: 'lucia', J: 'jason'}, LETTER = {lucia: 'L', jason: 'J'};
  const MAX_CODE = 3200, MAX_SLIDERS = 40;
  const ALLOWED_KEYS = new Set(['v', 'p', 'pn', 'pts', 'sk', 'cx', 'hr', 'sh', 'oc', 'sc']);
  const ALLOWED_PARTS = new Set(['face', 'hair', 'body', 'outfit']);
  const SLUG_RE = /^[a-z0-9_-]{1,80}$/i;
  const SLIDER_KEY_RE = /^[a-z0-9_]{1,48}$/i;
  const CTRL_RE = /[\u0000-\u001f\u007f<>]/g;
  const CODE_RE = /^SGA(\d{1,3})-([A-Za-z])-([A-Za-z0-9_-]+)$/;

  const fail = (code, detail) => {
    const e = new Error(detail ? `${code}: ${detail}` : code);
    e.code = code;
    if (detail) e.detail = detail;
    return e;
  };

  let TABLE = null;
  function crc32(bytes) {
    if (!TABLE) {
      TABLE = new Uint32Array(256);
      for (let n = 0; n < 256; n++) {
        let c = n;
        for (let k = 0; k < 8; k++) c = (c & 1) ? (0xedb88320 ^ (c >>> 1)) : (c >>> 1);
        TABLE[n] = c >>> 0;
      }
    }
    let c = 0xffffffff;
    for (let i = 0; i < bytes.length; i++) c = TABLE[(c ^ bytes[i]) & 0xff] ^ (c >>> 8);
    return (c ^ 0xffffffff) >>> 0;
  }

  const B64 = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_';
  function b64Enc(bytes) {
    let s = '';
    for (let i = 0; i < bytes.length; i += 3) {
      const n = (bytes[i] << 16) | ((bytes[i + 1] ?? 0) << 8) | (bytes[i + 2] ?? 0);
      const m = Math.min(3, bytes.length - i);
      s += B64[(n >> 18) & 63] + B64[(n >> 12) & 63] + (m > 1 ? B64[(n >> 6) & 63] : '') + (m > 2 ? B64[n & 63] : '');
    }
    return s;
  }

  function b64Dec(s) {
    if (!s || !/^[A-Za-z0-9_-]+$/.test(s) || s.length % 4 === 1) throw fail('avatar_checksum', 'base64');
    const out = [];
    for (let i = 0; i < s.length; i += 4) {
      const q = s.slice(i, i + 4);
      const v = [...q].map(ch => B64.indexOf(ch));
      const n = (v[0] << 18) | (v[1] << 12) | ((v[2] ?? 0) << 6) | (v[3] ?? 0);
      out.push((n >> 16) & 255);
      if (q.length > 2) out.push((n >> 8) & 255);
      if (q.length > 3) out.push(n & 255);
    }
    const bytes = Uint8Array.from(out);
    if (b64Enc(bytes) !== s) throw fail('avatar_checksum', 'non-canonical');
    return bytes;
  }

  const cleanSlug = (val, what, maxLen = 80) => {
    if (!val) return '';
    const s = String(val).trim();
    if (s.length > maxLen || !SLUG_RE.test(s)) throw fail('avatar_bad_code', what);
    return s;
  };
  const cleanText = (val, maxLen = 60) => val ? String(val).trim().replace(CTRL_RE, '').slice(0, maxLen) : '';

  function normalizeSpec(spec) {
    if (!spec || typeof spec !== 'object' || Array.isArray(spec)) throw fail('avatar_bad_code', 'object');
    const who = String(spec.character || spec.who || '').trim().toLowerCase();
    if (!LETTER[who]) throw fail('avatar_bad_code', 'character');

    const preset = cleanSlug(spec.preset || '', 'preset', 80);
    const presetName = cleanText(spec.presetName || spec.preset_name || '', 60);
    const parts = [];
    if (Array.isArray(spec.parts)) {
      for (const p of spec.parts) {
        const ps = String(p || '').trim().toLowerCase();
        if (ALLOWED_PARTS.has(ps) && !parts.includes(ps)) parts.push(ps);
      }
    }
    if (preset && !parts.length) parts.push('face', 'hair', 'body');

    const skin = cleanSlug(spec.skin || '', 'skin', 32);
    const complexion = cleanSlug(spec.complexion || '', 'complexion', 40);
    const hairFrom = cleanSlug(spec.hairFrom || spec.hair_from || '', 'hairFrom', 80);
    const scene = cleanSlug(spec.scene || '', 'scene', 48);

    const shapeIn = spec.shape || {};
    if (!shapeIn || typeof shapeIn !== 'object' || Array.isArray(shapeIn)) throw fail('avatar_bad_code', 'shape');
    const keys = Object.keys(shapeIn);
    if (keys.length > MAX_SLIDERS) throw fail('avatar_bad_code', 'too many sliders');
    const shape = {};
    for (const k of keys.sort()) {
      const ks = String(k).trim();
      if (!SLIDER_KEY_RE.test(ks)) throw fail('avatar_bad_code', 'slider key');
      const v = shapeIn[k];
      if (typeof v !== 'number' || !Number.isFinite(v)) throw fail('avatar_bad_code', 'slider value');
      const fv = Math.round(v * 1000) / 1000;
      if (fv < -2.5 || fv > 2.5) throw fail('avatar_bad_code', 'slider bounds');
      shape[ks] = fv;
    }

    const outfitCode = String(spec.outfitCode || spec.outfit_code || '').trim();
    if (outfitCode && window.SGOutfitShare?.decode) {
      const od = window.SGOutfitShare.decode(outfitCode);
      if (od.character !== who) throw fail('avatar_bad_code', 'outfit character mismatch');
    }

    if (!preset && !Object.keys(shape).length && !outfitCode) {
      throw fail('avatar_bad_code', 'empty avatar build');
    }

    return {character: who, preset, presetName, parts, skin, complexion, hairFrom, shape, outfitCode, scene};
  }

  function sortedJson(obj) {
    const out = {};
    for (const k of Object.keys(obj).sort()) {
      const v = obj[k];
      if (v && typeof v === 'object' && !Array.isArray(v)) {
        const sub = {};
        for (const sk of Object.keys(v).sort()) sub[sk] = v[sk];
        out[k] = sub;
      } else {
        out[k] = v;
      }
    }
    return JSON.stringify(out);
  }

  function encode(spec) {
    const n = normalizeSpec(spec);
    const compact = {v: VERSION};
    if (n.preset) compact.p = n.preset;
    if (n.presetName) compact.pn = n.presetName;
    if (n.parts.length) compact.pts = n.parts;
    if (n.skin) compact.sk = n.skin;
    if (n.complexion) compact.cx = n.complexion;
    if (n.hairFrom) compact.hr = n.hairFrom;
    if (Object.keys(n.shape).length) compact.sh = n.shape;
    if (n.outfitCode) compact.oc = n.outfitCode;
    if (n.scene) compact.sc = n.scene;

    const letter = LETTER[n.character];
    const body = new TextEncoder().encode(sortedJson(compact));
    const head = new TextEncoder().encode(PREFIX + letter);
    const all = new Uint8Array(head.length + body.length);
    all.set(head);
    all.set(body, head.length);
    const out = new Uint8Array(body.length + 4);
    out.set(body);
    new DataView(out.buffer).setUint32(body.length, crc32(all));
    const code = `${PREFIX}-${letter}-${b64Enc(out)}`;
    if (code.length > MAX_CODE) throw fail('avatar_too_long');
    return code;
  }

  function decode(text) {
    if (typeof text !== 'string') throw fail('avatar_empty');
    const clean = text.trim().replace(/\s+/g, '').replace(/^[`'"<>*_|~]+|[`'"<>*_|~]+$/g, '');
    if (!clean) throw fail('avatar_empty');
    if (clean.length > MAX_CODE) throw fail('avatar_too_long');
    const m = CODE_RE.exec(clean);
    if (!m) throw fail('avatar_not_code');
    if (Number(m[1]) !== VERSION) throw fail('avatar_version', m[1]);
    const letter = m[2].toUpperCase();
    if (!WHO[letter]) throw fail('avatar_bad_code', 'character');
    const raw = b64Dec(m[3]);
    if (raw.length < 6) throw fail('avatar_checksum', 'short');
    const body = raw.subarray(0, raw.length - 4);
    const expected = new DataView(raw.buffer, raw.byteOffset).getUint32(raw.length - 4);
    const head = new TextEncoder().encode(PREFIX + letter);
    const all = new Uint8Array(head.length + body.length);
    all.set(head);
    all.set(body, head.length);
    if (crc32(all) !== expected) throw fail('avatar_checksum', 'mismatch');

    let obj;
    try { obj = JSON.parse(new TextDecoder().decode(body)); } catch { throw fail('avatar_bad_code', 'json'); }
    if (!obj || typeof obj !== 'object' || Array.isArray(obj) || obj.v !== VERSION) throw fail('avatar_bad_code', 'schema');
    for (const k of Object.keys(obj)) if (!ALLOWED_KEYS.has(k)) throw fail('avatar_bad_code', 'schema');

    return normalizeSpec({
      character: WHO[letter],
      preset: obj.p || '',
      presetName: obj.pn || '',
      parts: obj.pts || [],
      skin: obj.sk || '',
      complexion: obj.cx || '',
      hairFrom: obj.hr || '',
      shape: obj.sh || {},
      outfitCode: obj.oc || '',
      scene: obj.sc || '',
    });
  }

  const api = {encode, decode, normalizeSpec, crc32, PREFIX, VERSION, MAX_CODE};
  if (typeof window !== 'undefined') window.VCAvatarShare = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})();
