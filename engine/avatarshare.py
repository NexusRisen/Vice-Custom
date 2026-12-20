# Vice Custom - Character & Avatar Share Codes (GNU GPL v3; see LICENSE).
"""Strict, CRC-32-verified share codes for Vice Custom Characters & Avatars:
  SGA1-L-<base64url>   (Lucia / female avatar build)
  SGA1-J-<base64url>   (Jason / male avatar build)

Bundles an NPC Swap look (preset, parts, skin tone, face complexion, hairFrom),
Body Sliders (up to 40 clamped float values), an optional Outfit Share code (SG1-L-/SG1-J-),
and the creator's chosen Boutique Studio backdrop into a single verifiable code that
Community Showcase mints as VA-XXXX-XXXX.

Format:
  Prefix: 'SGA1-' + ('L' | 'J') + '-'
  Payload: base64url (unpadded, canonical) of (compact UTF-8 JSON bytes + 4-byte big-endian CRC-32)
  CRC-32 covers: b'SGA1' + letter.encode('ascii') + json_bytes
"""
import base64
import json
import re
import struct
import zlib

VERSION = 1
PREFIX = 'SGA1'
WHO = {'L': 'lucia', 'J': 'jason'}
LETTER = {'lucia': 'L', 'jason': 'J'}

MAX_CODE = 3200
MAX_SLIDERS = 40
ALLOWED_KEYS = frozenset({'v', 'p', 'pn', 'pts', 'sk', 'cx', 'hr', 'sh', 'oc', 'sc'})
ALLOWED_PARTS = frozenset({'face', 'hair', 'body', 'outfit'})
SLUG_RE = re.compile(r'^[a-z0-9_-]{1,80}$', re.I)
SLIDER_KEY_RE = re.compile(r'^[a-z0-9_]{1,48}$', re.I)
CTRL_RE = re.compile(r'[\x00-\x1f\x7f<>]')
CODE_RE = re.compile(r'^SGA(\d{1,3})-([A-Za-z])-([A-Za-z0-9_-]+)$')


class AvatarShareError(ValueError):
    def __init__(self, code, detail=''):
        super().__init__(f'{code}: {detail}' if detail else code)
        self.code = code
        self.detail = detail


def _b64_enc(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode('ascii').rstrip('=')


def _b64_dec(text: str) -> bytes:
    if not text or not re.fullmatch(r'[A-Za-z0-9_-]+', text) or len(text) % 4 == 1:
        raise AvatarShareError('avatar_checksum', 'base64')
    pad = '=' * ((4 - len(text) % 4) % 4)
    try:
        raw = base64.urlsafe_b64decode(text + pad)
    except Exception as e:
        raise AvatarShareError('avatar_checksum', 'base64') from e
    if _b64_enc(raw) != text:
        raise AvatarShareError('avatar_checksum', 'non-canonical')
    return raw


def _clean_slug(val, what, max_len=80):
    if not val:
        return ''
    s = str(val).strip()
    if len(s) > max_len or not SLUG_RE.fullmatch(s):
        raise AvatarShareError('avatar_bad_code', what)
    return s


def _clean_text(val, what, max_len=64):
    if not val:
        return ''
    s = CTRL_RE.sub('', str(val).strip())[:max_len]
    return s


def normalize_spec(spec: dict) -> dict:
    """Validate and normalize an avatar build specification dict."""
    if not isinstance(spec, dict):
        raise AvatarShareError('avatar_bad_code', 'object')
    who = str(spec.get('character') or spec.get('who') or '').strip().lower()
    if who not in LETTER:
        raise AvatarShareError('avatar_bad_code', 'character')

    preset = _clean_slug(spec.get('preset') or '', 'preset', 80)
    preset_name = _clean_text(spec.get('presetName') or spec.get('preset_name') or '', 'presetName', 60)

    raw_parts = spec.get('parts')
    parts = []
    if isinstance(raw_parts, list):
        for p in raw_parts:
            ps = str(p).strip().lower()
            if ps in ALLOWED_PARTS and ps not in parts:
                parts.append(ps)
    if preset and not parts:
        parts = ['face', 'hair', 'body']

    skin = _clean_slug(spec.get('skin') or '', 'skin', 32)
    complexion = _clean_slug(spec.get('complexion') or '', 'complexion', 40)
    hair_from = _clean_slug(spec.get('hairFrom') or spec.get('hair_from') or '', 'hairFrom', 80)
    scene = _clean_slug(spec.get('scene') or '', 'scene', 48)

    shape_in = spec.get('shape') or {}
    shape = {}
    if not isinstance(shape_in, dict):
        raise AvatarShareError('avatar_bad_code', 'shape')
    if len(shape_in) > MAX_SLIDERS:
        raise AvatarShareError('avatar_bad_code', 'too many sliders')
    for k, v in shape_in.items():
        ks = str(k).strip()
        if not SLIDER_KEY_RE.fullmatch(ks):
            raise AvatarShareError('avatar_bad_code', 'slider key')
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise AvatarShareError('avatar_bad_code', 'slider value')
        fv = round(float(v), 3)
        if not (-2.5 <= fv <= 2.5):
            raise AvatarShareError('avatar_bad_code', 'slider bounds')
        shape[ks] = fv

    outfit_code = str(spec.get('outfitCode') or spec.get('outfit_code') or '').strip()
    if outfit_code:
        import outfitshare
        try:
            od = outfitshare.decode(outfit_code)
            if od['character'] != who:
                raise AvatarShareError('avatar_bad_code', 'outfit character mismatch')
        except AvatarShareError:
            raise
        except Exception as e:
            raise AvatarShareError('avatar_bad_code', f'outfit: {e}') from e

    if not preset and not shape and not outfit_code:
        raise AvatarShareError('avatar_bad_code', 'empty avatar build')

    return {
        'character': who,
        'preset': preset,
        'presetName': preset_name,
        'parts': parts,
        'skin': skin,
        'complexion': complexion,
        'hairFrom': hair_from,
        'shape': shape,
        'outfitCode': outfit_code,
        'scene': scene,
    }


def encode(spec: dict) -> str:
    """Encode a normalized Character/Avatar spec into a CRC-32 verified SGA1-<L|J>-... share code."""
    n = normalize_spec(spec)
    compact = {'v': VERSION}
    if n['preset']:
        compact['p'] = n['preset']
    if n['presetName']:
        compact['pn'] = n['presetName']
    if n['parts']:
        compact['pts'] = n['parts']
    if n['skin']:
        compact['sk'] = n['skin']
    if n['complexion']:
        compact['cx'] = n['complexion']
    if n['hairFrom']:
        compact['hr'] = n['hairFrom']
    if n['shape']:
        compact['sh'] = n['shape']
    if n['outfitCode']:
        compact['oc'] = n['outfitCode']
    if n['scene']:
        compact['sc'] = n['scene']

    letter = LETTER[n['character']]
    body = json.dumps(compact, separators=(',', ':'), ensure_ascii=True, sort_keys=True).encode('utf-8')
    crc = zlib.crc32(f'{PREFIX}{letter}'.encode('ascii') + body) & 0xFFFFFFFF
    code = f'{PREFIX}-{letter}-{_b64_enc(body + struct.pack(">I", crc))}'
    if len(code) > MAX_CODE:
        raise AvatarShareError('avatar_too_long', 'code exceeds limit')
    return code


def decode(text: str) -> dict:
    """Decode and strictly verify an SGA1-<L|J>-... Character/Avatar share code."""
    if not isinstance(text, str):
        raise AvatarShareError('avatar_empty')
    clean = re.sub(r'\s+', '', text.strip()).strip('`\'"<>*_|~')
    if not clean:
        raise AvatarShareError('avatar_empty')
    if len(clean) > MAX_CODE:
        raise AvatarShareError('avatar_too_long')
    m = CODE_RE.fullmatch(clean)
    if not m:
        raise AvatarShareError('avatar_not_code')
    if int(m.group(1)) != VERSION:
        raise AvatarShareError('avatar_version', m.group(1))
    letter = m.group(2).upper()
    if letter not in WHO:
        raise AvatarShareError('avatar_bad_code', 'character')

    raw = _b64_dec(m.group(3))
    if len(raw) < 6:
        raise AvatarShareError('avatar_checksum', 'short')
    body, expected_crc = raw[:-4], struct.unpack('>I', raw[-4:])[0]
    actual_crc = zlib.crc32(f'{PREFIX}{letter}'.encode('ascii') + body) & 0xFFFFFFFF
    if actual_crc != expected_crc:
        raise AvatarShareError('avatar_checksum', 'mismatch')

    try:
        obj = json.loads(body.decode('utf-8'))
    except Exception as e:
        raise AvatarShareError('avatar_bad_code', 'json') from e

    if not isinstance(obj, dict) or set(obj.keys()) - ALLOWED_KEYS or obj.get('v') != VERSION:
        raise AvatarShareError('avatar_bad_code', 'schema')

    return normalize_spec({
        'character': WHO[letter],
        'preset': obj.get('p', ''),
        'presetName': obj.get('pn', ''),
        'parts': obj.get('pts', []),
        'skin': obj.get('sk', ''),
        'complexion': obj.get('cx', ''),
        'hairFrom': obj.get('hr', ''),
        'shape': obj.get('sh', {}),
        'outfitCode': obj.get('oc', ''),
        'scene': obj.get('sc', ''),
    })
