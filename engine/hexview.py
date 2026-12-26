"""ImHex-inspired raw Hex Inspector & Editor backend for GTA VI saves.

Reads, searches, validates, and patches raw bytes of decrypted GTA VI save files
(SARC0000 / memory.dat, sce_sys/param.sfo, chives.dat, etc.) with full JSAV
section awareness and pre-write integrity checks.
"""
import base64
import json
import math
import re
import struct
from pathlib import Path

MAX_SLICE = 65536
MAX_MATCHES = 400

# Well-known GTA VI JSAV section names (fallback when savebrowse has no label)
KNOWN_SECTIONS = {
    0x0635cbd9: 'Stats',
    0x9653b39d: 'PlayerAppearance',
    0x46f14889: 'ScriptCharacterPhysique',
    0x24d043f2: 'ScriptSaveBlock',
    0x3000010d: 'Challenges',
    0xba7a26ca: 'ContentPools',
    0x5112c9a6: 'PlayerInventories',
    0xd3263e6f: 'Garage / Vehicles',
    0x85df7d83: 'World / Clock',
    0x1d7c0137: 'Player / Attributes',
    0x2a6922c5: 'Compendium',
}


def _section_name(h):
    try:
        import savebrowse
        names = getattr(savebrowse, 'SECTION_NAMES', None) or getattr(savebrowse, 'NAMES', None)
        if isinstance(names, dict):
            n = names.get(h) or names.get(f'{h:08x}') or names.get(f'0x{h:08x}')
            if isinstance(n, tuple):
                n = n[0]
            if n:
                return str(n)
    except Exception:
        pass
    return KNOWN_SECTIONS.get(h, f'Section 0x{h:08X}')


def list_files(orig_dir, mod_dir=None, main_inner=''):
    """List every file inside a decrypted save workspace (preferring mod_dir overlays)."""
    orig = Path(orig_dir)
    mod = Path(mod_dir) if mod_dir else None
    seen = {}
    if orig.is_dir():
        for p in sorted(orig.rglob('*')):
            if p.is_file():
                rel = p.relative_to(orig).as_posix()
                seen[rel] = {'path': rel, 'size': p.stat().st_size, 'modified': False, 'isMain': rel == main_inner}
    if mod and mod.is_dir():
        for p in sorted(mod.rglob('*')):
            if p.is_file():
                rel = p.relative_to(mod).as_posix()
                if rel.endswith('.hex_backup'):
                    continue
                seen[rel] = {'path': rel, 'size': p.stat().st_size, 'modified': True, 'isMain': rel == main_inner}
    rows = list(seen.values())
    rows.sort(key=lambda r: (0 if r['isMain'] else 1, r['path'].lower()))
    return rows


def resolve_file(orig_dir, mod_dir, rel_path):
    """Safely resolve a relative path inside orig_dir / mod_dir (rejecting path traversal)."""
    if not rel_path or '\\' in rel_path or rel_path.startswith('/') or '..' in rel_path.split('/'):
        raise ValueError('invalid_target_path')
    if mod_dir:
        mp = (Path(mod_dir) / rel_path).resolve()
        mr = Path(mod_dir).resolve()
        if str(mp).startswith(str(mr)) and mp.is_file():
            return mp
    op = (Path(orig_dir) / rel_path).resolve()
    oroot = Path(orig_dir).resolve()
    if str(op).startswith(str(oroot)) and op.is_file():
        return op
    raise FileNotFoundError('target_not_found')


def parse_regions(raw):
    """Parse GTA VI JSAV section table (or PSF header) into navigable regions."""
    n = len(raw)
    regions = []
    if n >= 16 and raw[:4] == b'JSAV':
        ver, count, pad = struct.unpack_from('<III', raw, 4)
        table_end = 16 + 20 * count
        if count <= 512 and table_end <= n:
            regions.append({
                'name': f'JSAV Header (v{ver}, {count} sections)',
                'hash': 'JSAV',
                'offset': 0,
                'length': 16,
                'kind': 'header',
            })
            regions.append({
                'name': 'JSAV Section Table',
                'hash': 'TABLE',
                'offset': 16,
                'length': 20 * count,
                'kind': 'table',
            })
            for i in range(count):
                sh, flg, unk, off, length = struct.unpack_from('<IIIII', raw, 16 + 20 * i)
                if off <= n:
                    clamped_len = min(length, n - off)
                    head = raw[off:off + 1]
                    kind = 'json' if head in (b'{', b'[') else 'binary'
                    regions.append({
                        'name': _section_name(sh),
                        'hash': f'0x{sh:08X}',
                        'offset': off,
                        'length': clamped_len,
                        'kind': kind,
                    })
            return {'format': 'JSAV', 'version': ver, 'sections': count, 'regions': regions}
    if n >= 20 and raw[:4] == b'\x00PSF':
        ver, key_off, data_off, entries = struct.unpack_from('<IIII', raw, 4)
        regions.append({'name': 'PSF Header', 'hash': 'PSF', 'offset': 0, 'length': 20, 'kind': 'header'})
        if key_off < n:
            regions.append({'name': 'Key Table', 'hash': 'KEYS', 'offset': key_off, 'length': max(0, min(data_off, n) - key_off), 'kind': 'table'})
        if data_off < n:
            regions.append({'name': 'Data Table', 'hash': 'DATA', 'offset': data_off, 'length': n - data_off, 'kind': 'binary'})
        return {'format': 'PSF', 'version': ver, 'sections': entries, 'regions': regions}
    return {'format': 'RAW', 'version': 0, 'sections': 0, 'regions': [
        {'name': 'Raw File', 'hash': 'RAW', 'offset': 0, 'length': n, 'kind': 'binary'}
    ]}


def _region_at(regions, offset):
    for r in regions:
        if r['offset'] <= offset < r['offset'] + r['length']:
            return r['name']
    return ''


def read_slice(raw, offset, length):
    total = len(raw)
    off = max(0, min(int(offset), total))
    ln = max(0, min(int(length), MAX_SLICE, total - off))
    chunk = raw[off:off + ln]
    return {
        'offset': off,
        'length': ln,
        'total': total,
        'b64': base64.b64encode(chunk).decode('ascii'),
    }


def search(raw, query, mode='hex', case_sensitive=False, limit=MAX_MATCHES):
    """Search raw bytes by Hex pattern (supports ?? wildcards) or UTF-8 text."""
    q = (query or '').strip()
    if not q:
        return {'matches': [], 'truncated': False}
    info = parse_regions(raw)
    regions = info['regions']
    matches = []
    truncated = False

    if mode == 'hex':
        tokens = re.findall(r'[0-9a-fA-F]{2}|\?\?', q.replace('0x', '').replace(',', ' '))
        if not tokens:
            # Allow unspaced hex string like 4A534156
            clean = re.sub(r'[^0-9a-fA-F?]', '', q)
            if len(clean) >= 2 and len(clean) % 2 == 0:
                tokens = [clean[i:i + 2] for i in range(0, len(clean), 2)]
        if not tokens:
            raise ValueError('invalid_hex_pattern')
        parts = []
        for tok in tokens:
            if tok == '??':
                parts.append(b'.')
            else:
                parts.append(re.escape(bytes([int(tok, 16)])))
        pat = re.compile(b''.join(parts), re.DOTALL)
        for m in pat.finditer(raw):
            if len(matches) >= limit:
                truncated = True
                break
            off = m.start()
            matches.append({'offset': off, 'length': len(tokens), 'region': _region_at(regions, off)})
    else:
        needle = q.encode('utf-8')
        if case_sensitive:
            pos = 0
            while True:
                idx = raw.find(needle, pos)
                if idx < 0:
                    break
                if len(matches) >= limit:
                    truncated = True
                    break
                matches.append({'offset': idx, 'length': len(needle), 'region': _region_at(regions, idx)})
                pos = idx + 1
        else:
            pat = re.compile(re.escape(needle), re.IGNORECASE)
            for m in pat.finditer(raw):
                if len(matches) >= limit:
                    truncated = True
                    break
                off = m.start()
                matches.append({'offset': off, 'length': len(needle), 'region': _region_at(regions, off)})

    return {'matches': matches, 'truncated': truncated, 'count': len(matches)}


def apply_patches(raw, patches):
    """Apply in-place byte patches [{offset: int, bytes: 'AA BB'}] to raw bytes."""
    if not isinstance(patches, list) or not patches:
        raise ValueError('no_patches')
    buf = bytearray(raw)
    total = len(buf)
    changed = 0
    for p in patches:
        if not isinstance(p, dict):
            raise ValueError('bad_patch')
        off = int(p.get('offset', -1))
        hex_str = re.sub(r'\s+', '', str(p.get('bytes', '')))
        if off < 0 or not hex_str or len(hex_str) % 2 != 0:
            raise ValueError('bad_patch')
        data = bytes.fromhex(hex_str)
        if off + len(data) > total:
            raise ValueError('patch_out_of_bounds')
        for i, b in enumerate(data):
            if buf[off + i] != b:
                buf[off + i] = b
                changed += 1
    return bytes(buf), changed


def entropy_profile(raw, bins=140):
    """Compute ImHex-style Shannon entropy (0..8 -> normalized 0..1) and byte-class stats across the file."""
    n = len(raw)
    if n == 0:
        return {'bins': [], 'classes': {'null': 0, 'ascii': 0, 'digit': 0, 'ctrl': 0, 'high': 0}, 'avg': 0.0}
    step = max(1, n // bins)
    out_bins = []
    # Sample up to 2048 bytes per bin so even 20 MB saves finish in <15ms
    for i in range(bins):
        start = i * step
        if start >= n:
            break
        end = min(n, start + step)
        chunk = raw[start:min(end, start + 2048)]
        if not chunk:
            continue
        counts = [0] * 256
        for b in chunk:
            counts[b] += 1
        clen = len(chunk)
        ent = 0.0
        for c in counts:
            if c:
                p = c / clen
                ent -= p * math.log2(p)
        out_bins.append({'offset': start, 'e': round(ent / 8.0, 3)})
    # Byte class percentages (sampled evenly across file)
    stride = max(1, n // 32768)
    sample = raw[::stride]
    sn = len(sample) or 1
    nulls = sample.count(0)
    digits = sum(1 for b in sample if 48 <= b <= 57)
    ascii_p = sum(1 for b in sample if 32 <= b <= 126) - digits
    high = sum(1 for b in sample if b >= 128)
    ctrl = max(0, sn - nulls - digits - ascii_p - high)
    avg = round(sum(x['e'] for x in out_bins) / max(1, len(out_bins)), 3)
    return {
        'bins': out_bins,
        'avg': avg,
        'classes': {
            'null': round(100.0 * nulls / sn, 1),
            'ascii': round(100.0 * ascii_p / sn, 1),
            'digit': round(100.0 * digits / sn, 1),
            'ctrl': round(100.0 * ctrl / sn, 1),
            'high': round(100.0 * high / sn, 1),
        },
    }


def validate_bytes(raw, is_main=True):
    """Run GTA VI JSAV & JSON sanity checks before committing raw hex edits."""
    warnings = []
    if not is_main:
        return {'valid': True, 'warnings': warnings}
    if len(raw) < 16 or raw[:4] != b'JSAV':
        warnings.append('JSAV magic header ("JSAV" at 0x00) is missing or corrupted.')
        return {'valid': False, 'warnings': warnings}
    ver, count, _ = struct.unpack_from('<III', raw, 4)
    if count == 0 or count > 512 or 16 + 20 * count > len(raw):
        warnings.append(f'JSAV section table is invalid (count={count}).')
        return {'valid': False, 'warnings': warnings}
    for i in range(count):
        sh, _, _, off, length = struct.unpack_from('<IIIII', raw, 16 + 20 * i)
        if off + length > len(raw):
            warnings.append(f'Section 0x{sh:08X} extends past end of file ({off}+{length} > {len(raw)}).')
            continue
        payload = raw[off:off + length]
        if payload[:1] in (b'{', b'['):
            try:
                json.loads(payload.decode('utf-8'))
            except Exception as e:
                name = _section_name(sh)
                warnings.append(f'Broken JSON in {name} (0x{sh:08X}): {str(e)[:120]}')
    return {'valid': len(warnings) == 0, 'warnings': warnings}
