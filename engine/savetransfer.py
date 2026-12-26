# Vice Custom - Copyright (C) 2026 NexusRisen - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Re-Region & Account Transfer helpers for GTA VI saves.

The inner decrypted GTA VI save (JSAV: SARCxxxx / memory.dat) is 100% region-free and
account-free. Transplanting a validated source JSAV into a target account/region's save
container preserves the target's ACCOUNT_ID, TITLE_ID (PPSA01547 / PPSA38500 / PPSA29660),
and valid 96-byte sce_sys/keystone — preventing PS5 'Corrupted data' errors on both
stock (non-jailbroken) retail PS5s and jailbroken PS5s.
"""
import base64
import io
import os
import re
import zipfile

import encsave
import hexview
import platforms
import xboxsave

MAX_TRANSFER_BYTES = 64 * 1024 * 1024  # 64 MiB max single source upload


class TransferError(Exception):
    def __init__(self, code, detail=''):
        super().__init__(detail or code)
        self.code = code
        self.detail = detail or code


def flip_account_id(account_hex):
    """Swap byte order of a 16-hex-digit (8-byte) PSN Account ID between little-endian and big-endian."""
    acct = encsave.checked_account(account_hex)
    return bytes.fromhex(acct)[::-1].hex()


def read_sfo_info(data):
    """Extract ACCOUNT_ID (16 hex) and TITLE_ID from a raw param.sfo byte buffer."""
    if not isinstance(data, (bytes, bytearray)) or len(data) < 20 or bytes(data[:4]) != b'\x00PSF':
        raise TransferError('bad_sfo', 'Not a valid PS5 param.sfo file.')
    raw = bytes(data)
    acct = encsave.account_of(raw)
    title_id = ''
    subtitle = ''
    for key, fmt, ln, at in encsave._sfo_entries(raw):
        if fmt == encsave.SFO_UTF8 and at + ln <= len(raw):
            val = raw[at:at + ln].split(b'\x00', 1)[0].decode('utf-8', 'replace').strip()
            if key == 'TITLE_ID':
                title_id = val[:16]
            elif key == 'SUBTITLE':
                subtitle = val[:128]
    return {
        'accountId': acct,
        'accountIdFlipped': flip_account_id(acct),
        'titleId': title_id,
        'subtitle': subtitle,
    }


def extract_jsav(filename, data):
    """Extract clean decrypted JSAV bytes from any supported GTA VI save format.

    Returns dict:
      - {'kind': 'jsav', 'jsav': bytes, 'sourceFormat': str, 'inner': str}
      - OR {'kind': 'encrypted_ps5', 'imageName': str, 'raw': bytes, 'sourceFormat': 'Encrypted PS5 Image'}
        when the source is an encrypted PS5 PFS image (sdimg_*) that needs PS5 worker decryption first.
    """
    if not isinstance(data, (bytes, bytearray)) or not data:
        raise TransferError('empty_file', 'The selected file is empty.')
    if len(data) > MAX_TRANSFER_BYTES:
        raise TransferError('too_big', 'File exceeds the 64 MB transfer limit.')
    raw = bytes(data)
    base = os.path.basename(str(filename or 'save').replace('\\', '/'))

    # 1. Raw decrypted JSAV (SARCxxxx / memory.dat)
    if raw[:4] == b'JSAV':
        return {'kind': 'jsav', 'jsav': raw, 'sourceFormat': 'Decrypted PS5 / JSAV', 'inner': base}

    # 2. Wrapped ASAV or SLAYER1 container (Xbox / VIctory / Whiplash / VODKA / chives.dat)
    if raw[:4] == b'ASAV' or raw[:7] == b'SLAYER1':
        try:
            jsav, _hdr = xboxsave.decode(raw)
        except Exception as e:
            raise TransferError('bad_container', f'Could not unwrap ASAV/SLAYER1 save: {e}') from None
        if jsav[:4] != b'JSAV':
            raise TransferError('bad_jsav', 'Unwrapped save is not a valid GTA VI JSAV file.')
        return {'kind': 'jsav', 'jsav': jsav, 'sourceFormat': 'Xbox / PC (ASAV)', 'inner': base}

    # 3. Encrypted PS5 PFS save image (sdimg_SAVEDATASARCxxxx / sdimg_sce_sdmemory)
    if encsave.is_image(raw):
        canon = encsave.canon_image(base) or 'sdimg_SAVEDATASARC0000'
        return {'kind': 'encrypted_ps5', 'imageName': canon, 'raw': raw, 'sourceFormat': 'Encrypted PS5 Image (PFS)'}

    # 4. ZIP archive (VIctory / Whiplash / Xbox / Vice Custom backup ZIP)
    if raw[:2] == b'PK':
        # First try platforms.inspect_upload (handles VIctory, Whiplash, VODKA, Xbox profile zips)
        try:
            insp = platforms.inspect_upload(base, raw)
            slots = insp.get('slots') or []
            if slots:
                chosen = slots[0]
                blob = chosen.get('bytes') or b''
                if blob[:4] == b'JSAV':
                    return {'kind': 'jsav', 'jsav': blob, 'sourceFormat': f"{insp.get('platform', 'ZIP').upper()} Archive", 'inner': chosen.get('inner') or base}
                if blob[:4] == b'ASAV' or blob[:7] == b'SLAYER1':
                    jsav, _ = xboxsave.decode(blob)
                    return {'kind': 'jsav', 'jsav': jsav, 'sourceFormat': f"{insp.get('platform', 'ZIP').upper()} Archive", 'inner': chosen.get('inner') or base}
        except Exception:
            pass
        # Fallback: scan ZIP entries — prioritize raw JSAV (SARCxxxx / memory.dat) before ASAV/SLAYER1 or encrypted sdimg_*
        try:
            best_asav = None
            best_enc = None
            with zipfile.ZipFile(io.BytesIO(raw)) as zf:
                for info in zf.infolist():
                    if info.is_dir() or info.file_size <= 0 or info.file_size > MAX_TRANSFER_BYTES:
                        continue
                    ename = os.path.basename(info.filename.replace('\\', '/'))
                    if not ename or ename.startswith('.'):
                        continue
                    entry = zf.read(info)
                    if entry[:4] == b'JSAV':
                        return {'kind': 'jsav', 'jsav': entry, 'sourceFormat': 'ZIP (Decrypted JSAV)', 'inner': ename}
                    if best_asav is None and (entry[:4] == b'ASAV' or entry[:7] == b'SLAYER1') and ename.lower() != 'chives.dat':
                        try:
                            jsav, _ = xboxsave.decode(entry)
                            if jsav[:4] == b'JSAV':
                                best_asav = {'kind': 'jsav', 'jsav': jsav, 'sourceFormat': 'ZIP (ASAV Container)', 'inner': ename}
                        except Exception:
                            pass
                    if best_enc is None and encsave.is_image(entry):
                        canon = encsave.canon_image(ename) or 'sdimg_SAVEDATASARC0000'
                        best_enc = {'kind': 'encrypted_ps5', 'imageName': canon, 'raw': entry, 'sourceFormat': 'ZIP (Encrypted PS5 Image)'}
            if best_asav is not None:
                return best_asav
            if best_enc is not None:
                return best_enc
        except Exception as e:
            raise TransferError('bad_zip', f'Could not read ZIP archive: {e}') from None

    raise TransferError(
        'unsupported_save',
        'Unrecognized save format. Choose a decrypted GTA VI save (SARCxxxx / memory.dat), an encrypted PS5 image (sdimg_*), or an Xbox / VIctory / Whiplash save.',
    )


def summarize_jsav(jsav_bytes, source_format='Decrypted JSAV', name=''):
    """Validate JSAV integrity and return a clean UI preview summary."""
    chk = hexview.validate_bytes(jsav_bytes, is_main=True)
    if not chk.get('valid'):
        warns = '; '.join(chk.get('warnings') or ['Invalid JSAV structure'])
        raise TransferError('invalid_jsav', f'Source save failed integrity check: {warns}')
    reg = hexview.parse_regions(jsav_bytes)
    return {
        'ok': True,
        'name': name,
        'sourceFormat': source_format,
        'size': len(jsav_bytes),
        'sections': reg.get('sections', 0),
        'format': reg.get('format', 'JSAV'),
    }


def decode_b64_payload(b64_str):
    if not isinstance(b64_str, str) or not b64_str.strip():
        raise TransferError('empty_file', 'No file data received.')
    try:
        return base64.b64decode(b64_str, validate=False)
    except Exception:
        raise TransferError('bad_upload', 'Could not decode uploaded file.') from None
