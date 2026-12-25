# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Encrypted PS5 save images, for a PS5 that can't use Data Transfer (a jailbroken console, or one that won't pair).
EXPERIMENTAL. engine/app.py drives it (docs/API.md, "Encrypted PS5 saves"); this module holds the parts that need no
network, so the tests can check each of them on its own.

The player copies a GTA VI save off the PS5 over FTP, from /user/home/<user>/savedata_prospero/<TITLE>/: one encrypted
image per save, sdimg_SAVEDATASARC0000 to sdimg_SAVEDATASARC0014 for the manual saves and sdimg_sce_sdmemory for the
Autosave, each a PFS image (8 MiB for a manual save, 20 MiB for the Autosave). Save Garage has it decrypted (GarlicSaves
with the player's own sign-in, or the local worker), opens it in the editor as a file on this computer, and on export has
the edited save encrypted again, for the same account, as an image of the same size the player copies back over the
original with the game closed. No pairing and no Data Transfer.

What a PS5 needs, learned on a jailbroken PS5 on 2 Dec 2026 (Helm board, gta-main-45):
- The image must hold the save's own sce_sys: param.sfo, the 96-byte keystone, and icon0.png when there is one. Without
  the keystone the game says the data is corrupted and deletes it. So the whole decrypted folder of the source image
  is kept and goes back into the encrypt, with only the save file (and chives.dat's header time and room) changed.
- The account the image is signed for comes from param.sfo's ACCOUNT_ID field, in the byte order param.sfo keeps it.
  A user that was never activated for PSN (common on a jailbroken console) has 0000000000000000 there, and encrypting
  for zero is right for them. app.sfo_fields' '_account' fallback reads an all-zero ACCOUNT_ID as 5341564544415441
  ("SAVEDATA", the bytes that follow it), so it is never used here.
- Continue loads the newest save by the time in its ASAV header (offset 0x20, a u64 Unix time). The re-encode copies
  the header of the template it is given (chives.dat, xboxsave.encode and GarlicSaves alike), so the export sets the
  current time in that template and works out the header checksum (0x160) again; without it Continue would load the
  newer Autosave the game wrote since.
- The size and layout of the image come from chives.json, kept with the rest, and the result must have the size the
  image it came from had.
"""
import io
import json
import os
import re
import shutil
import struct
import time
import uuid
import zipfile
import zlib

import xboxsave

# the story saves' images, as the PS5 names them on its disk (the other images of the title, sdimg_SAVEDATAPlayer,
# sdimg_SAVEDATA00 and sdimg_SAVEDATASettingsProfileSettings, are profile and settings data and are left alone)
IMAGE_RE = re.compile(r'sdimg_(SAVEDATASARC[0-9]{4}|sce_sdmemory)')
AUTOSAVE_IMAGE = 'sdimg_sce_sdmemory'
PFS_MAGIC = struct.pack('<I', 20130315)          # 0x01332A0B at 0x08 of every PFS image (the PS4's too); PS5's version is 2
PFS_BLOCK = 0x10000                              # an image is a whole number of 64 KiB blocks
MAX_IMAGE = 32 * 1024 * 1024                     # an Autosave image is 20 MiB; nothing of a save is bigger
MAX_UPLOAD = 192 * 1024 * 1024                   # a zip of a whole title folder: 15 manual saves, the Autosave and more
MAX_ZIP_ENTRIES = 4096
KEYSTONE_SIZE = 96
ACCOUNT_RE = re.compile(r'[0-9A-Fa-f]{16}')      # an account ID as encrypt takes it: 16 hex digits, param.sfo's order
SFO_UTF8 = 0x204                                 # param.sfo's text format; ACCOUNT_ID is 0x004, 8 raw bytes


class EncSaveError(Exception):
    """A refusal, with the code the page shows (ERR in ui/app.js) and a detail for the job log."""

    def __init__(self, code, detail=''):
        super().__init__('%s %s' % (code, detail))
        self.code, self.detail = code, detail


def inner_name(image):
    """The save file inside an image: memory.dat for the Autosave, SARCnnnn for a manual save (as app.inner_name)."""
    return 'memory.dat' if image == AUTOSAVE_IMAGE else image.replace('sdimg_SAVEDATA', '')


def canon_image(name):
    """A story save image's name as the PS5 writes it (sdimg_SAVEDATASARC0001, sdimg_sce_sdmemory), from its own name in
    any case, or None."""
    n = str(name or '').replace('\\', '/').rsplit('/', 1)[-1]
    m = re.fullmatch(r'sdimg_(savedatasarc([0-9]{4})|sce_sdmemory)', n, re.I)
    if not m:
        return None
    return 'sdimg_SAVEDATASARC' + m.group(2) if m.group(2) else AUTOSAVE_IMAGE


# ---------------------------------------------------------------- what the player chose
def is_image(data):
    """Whether data looks like an encrypted PFS save image as it came off the PS5: the PFS magic at 0x08, and a whole
    number of 64 KiB blocks, at most MAX_IMAGE. The content stays encrypted: nothing more can be read without a key."""
    return (PFS_BLOCK <= len(data) <= MAX_IMAGE and len(data) % PFS_BLOCK == 0
            and bytes(data[8:12]) == PFS_MAGIC)


def _refuse_decrypted(name, data):
    """A file the editor's Open a save file takes (a decrypted save or a save in the game's container) is said to be one,
    rather than "not a save"."""
    if bytes(data[:4]) in (b'JSAV', b'ASAV') or bytes(data[:7]) == b'SLAYER1':
        raise EncSaveError('enc_decrypted', name)


def base_name(name):
    """The file's own name from what the browser sent (a folder pick sends "PPSA01547/sdimg_..."), never a path."""
    return str(name or '').replace('\\', '/').rstrip('/').rsplit('/', 1)[-1][:200]


def read_upload(name, data):
    """What the player chose: one encrypted image under its own name, or a zip of the title folder (or of anything
    holding its images). Returns {image name: bytes} of the story saves in it, in the order the game numbers them.
    Refuses, with a code the page explains, a file that is no image, an image renamed so it can't be told which save it
    is, a decrypted save (Open a save file takes those), a zip with no story save or with two copies of one."""
    if not 0 < len(data) <= MAX_UPLOAD:
        raise EncSaveError('enc_too_big', '%d bytes' % len(data))
    name = base_name(name)
    if bytes(data[:2]) == b'PK':
        return _read_zip(data)
    _refuse_decrypted(name, data)
    if not is_image(data):
        raise EncSaveError('enc_not_image', name)
    if not IMAGE_RE.fullmatch(name):
        raise EncSaveError('enc_bad_name', name)
    return {name: bytes(data)}


def _read_zip(data):
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        infos = z.infolist()
    except (zipfile.BadZipFile, zipfile.LargeZipFile, ValueError, EOFError, NotImplementedError):
        raise EncSaveError('enc_not_image', 'not a usable zip') from None
    if len(infos) > MAX_ZIP_ENTRIES:
        raise EncSaveError('enc_not_image', 'too many entries')
    found, decrypted = {}, False
    for i in infos:
        if i.is_dir():
            continue
        n = base_name(i.filename)
        if n in ('memory.dat',) or re.fullmatch(r'SARC[0-9]{4}', n):
            decrypted = True                     # a decrypted save's folder: Open a save file is the way for it
        if not IMAGE_RE.fullmatch(n):
            continue
        if n in found:
            raise EncSaveError('enc_two_copies', n)
        if not 0 < i.file_size <= MAX_IMAGE:
            raise EncSaveError('enc_not_image', n)
        try:
            with z.open(i) as f:
                b = f.read(MAX_IMAGE + 1)
        except (zipfile.BadZipFile, ValueError, EOFError, NotImplementedError, RuntimeError, OSError, zlib.error):
            raise EncSaveError('enc_not_image', n) from None
        if not is_image(b):
            raise EncSaveError('enc_not_image', n)
        found[n] = b
    if not found:
        raise EncSaveError('enc_decrypted' if decrypted else 'enc_none', 'no story save image in the zip')
    return dict(sorted(found.items(), key=lambda kv: (kv[0] == AUTOSAVE_IMAGE, kv[0])))


# ---------------------------------------------------------------- param.sfo
def _sfo_entries(sfo):
    """param.sfo's entries: [(key, format, length, data offset)]. Raises EncSaveError('enc_bad_sfo') when it isn't one."""
    try:
        magic, _ver, kt, dt, n = struct.unpack_from('<4sIIII', sfo, 0)
        if magic != b'\0PSF' or n > 1024:
            raise ValueError
        out = []
        for i in range(n):
            ko, fmt, ln, _mx, do = struct.unpack_from('<HHIII', sfo, 20 + 16 * i)
            end = sfo.index(b'\0', kt + ko)
            out.append((sfo[kt + ko:end].decode('ascii'), fmt, ln, dt + do))
        return out
    except (struct.error, ValueError, UnicodeDecodeError):
        raise EncSaveError('enc_bad_sfo', 'param.sfo can not be read') from None


def account_of(sfo):
    """The account a save is signed for: param.sfo's ACCOUNT_ID, 8 bytes, as 16 hex digits in the order param.sfo keeps
    them (what Garlic.encrypt and LocalWorker.encrypt take). 0000000000000000 for a user never activated for PSN, which
    is the right account to encrypt for then. Never app.sfo_fields' '_account', which reads zero as "SAVEDATA"."""
    for key, fmt, ln, at in _sfo_entries(sfo):
        if key == 'ACCOUNT_ID':
            if fmt == SFO_UTF8 or ln != 8 or at + 8 > len(sfo):
                raise EncSaveError('enc_no_account', 'ACCOUNT_ID is not 8 bytes')
            return bytes(sfo[at:at + 8]).hex()
    raise EncSaveError('enc_no_account', 'param.sfo has no ACCOUNT_ID')


def with_account(sfo, account):
    """param.sfo with ACCOUNT_ID set to account (16 hex digits, param.sfo's order); nothing else changes. Used when the
    player signs the save for another account than the one it came from, so the image and its param.sfo agree."""
    account = checked_account(account)
    for key, fmt, ln, at in _sfo_entries(sfo):
        if key == 'ACCOUNT_ID' and fmt != SFO_UTF8 and ln == 8:
            out = bytearray(sfo)
            out[at:at + 8] = bytes.fromhex(account)
            return bytes(out)
    raise EncSaveError('enc_no_account', 'param.sfo has no ACCOUNT_ID')


def checked_account(account):
    """account as 16 lower-case hex digits, or EncSaveError('enc_bad_account')."""
    if not isinstance(account, str) or not ACCOUNT_RE.fullmatch(account.strip()):
        raise EncSaveError('enc_bad_account', 'an account ID is 16 hex digits')
    return account.strip().lower()


# ---------------------------------------------------------------- the ASAV header's time
def newer_header(asav, now=None):
    """The ASAV container (or just its 0x170-byte header and more) with the time at 0x20 set to now and the header checksum
    at 0x160 worked out again, so the game takes the save as its newest. The time is never set back: when this
    computer's clock is behind the save's own time, it becomes one second past that. A container whose checksum is wrong
    already is refused (enc_bad_checksum), and the new header is read back and checked. Returns (bytes, new time)."""
    try:
        h = xboxsave.parse_header(asav)
    except xboxsave.XboxSaveError as e:
        raise EncSaveError('enc_bad_template', e.detail) from None
    if not h.checksum_ok:
        raise EncSaveError('enc_bad_checksum', 'the header checksum of the save does not match')
    when = max(int(time.time() if now is None else now), h.time + 1)
    b = bytearray(asav)
    struct.pack_into('<Q', b, xboxsave.OFF_TIME, when)
    struct.pack_into('<I', b, xboxsave.OFF_CHECKSUM, xboxsave.header_checksum(bytes(b)))
    back = xboxsave.parse_header(bytes(b))
    if not back.checksum_ok or back.time != when or bytes(b[:xboxsave.OFF_TIME]) != bytes(asav[:xboxsave.OFF_TIME]):
        raise EncSaveError('enc_bad_checksum', 'the new header does not check out')
    return bytes(b), when


def _slayer_asav(chives):
    """Where the ASAV container sits in a chives.dat (the SLAYER1 wrapper xboxsave.unwrap_slayer reads): (start, size),
    or None."""
    if not chives.startswith(b'SLAYER1\0'):
        return None
    at = 12
    while at + 4 <= len(chives):
        nlen = struct.unpack_from('<I', chives, at)[0]
        at += 4 + nlen
        if at + 8 > len(chives):
            return None
        size = struct.unpack_from('<Q', chives, at)[0]
        at += 8
        if at + size > len(chives):
            return None
        if chives[at:at + 4] == b'ASAV':
            return at, size
        at += size
    return None


def newer_chives(chives, now=None):
    """chives.dat with its container's header made the newest (newer_header), changed in place: same size, same wrapper,
    only the time and the checksum differ. It is the template the re-encode copies its header from, at GarlicSaves and in
    the local worker alike. Returns (bytes, new time); EncSaveError('enc_no_template') without a container in it."""
    where = _slayer_asav(chives)
    if where is None or where[1] < xboxsave.HDR:
        raise EncSaveError('enc_no_template', 'chives.dat holds no save container')
    start, size = where
    head, when = newer_header(chives[start:start + xboxsave.HDR], now)
    out = bytearray(chives)
    out[start:start + xboxsave.HDR] = head
    return bytes(out), when


# ---------------------------------------------------------------- carrying slot metadata on move (Save Garage #661)
_AUTOSAVE_PREFIX = '(Autosave) '
_TITLE_LEN = xboxsave.OFF_SLOT - xboxsave.OFF_TITLE  # 0x100 bytes (128 UTF-16LE code units)


def _strip_autosave_prefix(title, src_autosave, dst_autosave):
    """Drop the '(Autosave) ' prefix when an autosave's title moves into a manual slot."""
    if src_autosave and not dst_autosave and title.startswith(_AUTOSAVE_PREFIX):
        return title[len(_AUTOSAVE_PREFIX):]
    return title


def carry_header_meta(target_asav, source_asav, now=None):
    """Return (new_target_asav, meta) with source_asav's title (0x28), list param (0x154) and percent (0x158) written
    into target_asav while keeping target_asav's slot name (0x128), autosave flag (0x150) and slot index (0x15C).
    When an autosave moves into a manual slot, the leading '(Autosave) ' prefix is stripped from the title.
    The header checksum (0x160) is recomputed and verified; optional `now` also advances the timestamp (0x20)."""
    try:
        dst = xboxsave.parse_header(target_asav)
        src = xboxsave.parse_header(source_asav)
    except xboxsave.XboxSaveError as e:
        raise EncSaveError('enc_bad_template', e.detail) from None
    if not dst.checksum_ok or not src.checksum_ok:
        raise EncSaveError('enc_bad_checksum', 'the header checksum of the save does not match')
    title = _strip_autosave_prefix(src.title, src.autosave, dst.autosave)
    encoded_title = title.encode('utf-16-le')[:_TITLE_LEN - 2]
    b = bytearray(target_asav)
    b[xboxsave.OFF_TITLE:xboxsave.OFF_SLOT] = encoded_title.ljust(_TITLE_LEN, b'\0')
    b[xboxsave.OFF_LIST:xboxsave.OFF_LIST + 4] = source_asav[xboxsave.OFF_LIST:xboxsave.OFF_LIST + 4]
    b[xboxsave.OFF_PERCENT:xboxsave.OFF_PERCENT + 4] = source_asav[xboxsave.OFF_PERCENT:xboxsave.OFF_PERCENT + 4]
    if now is not None:
        when = max(int(now), dst.time + 1)
        struct.pack_into('<Q', b, xboxsave.OFF_TIME, when)
    struct.pack_into('<I', b, xboxsave.OFF_CHECKSUM, xboxsave.header_checksum(bytes(b)))
    back = xboxsave.parse_header(bytes(b))
    if not back.checksum_ok or back.slot != dst.slot or back.autosave != dst.autosave or back.index != dst.index:
        raise EncSaveError('enc_bad_checksum', 'the updated header does not check out')
    list_param = struct.unpack_from('<I', b, xboxsave.OFF_LIST)[0]
    return bytes(b), {'title': back.title, 'listParam': list_param, 'percent': back.percent}


def carry_chives_meta(target_chives, source_chives, now=None):
    """Same as carry_header_meta, operating on SLAYER1-wrapped chives.dat files. Returns (new_chives, meta)."""
    dst_where = _slayer_asav(target_chives)
    src_where = _slayer_asav(source_chives)
    if dst_where is None or dst_where[1] < xboxsave.HDR:
        raise EncSaveError('enc_no_template', 'target chives.dat holds no save container')
    if src_where is None or src_where[1] < xboxsave.HDR:
        raise EncSaveError('enc_no_template', 'source chives.dat holds no save container')
    ds = dst_where[0]
    ss = src_where[0]
    head, meta = carry_header_meta(target_chives[ds:ds + xboxsave.HDR], source_chives[ss:ss + xboxsave.HDR], now=now)
    out = bytearray(target_chives)
    out[ds:ds + xboxsave.HDR] = head
    return bytes(out), meta


def with_sfo_meta(sfo, title=None, list_param=None):
    """Return param.sfo with SUBTITLE and/or SAVEDATA_LIST_PARAM updated in place (same byte length, ACCOUNT_ID untouched).
    Raises EncSaveError('enc_bad_sfo') if param.sfo cannot be parsed."""
    entries = _sfo_entries(sfo)
    out = bytearray(sfo)
    for i, (key, fmt, ln, at) in enumerate(entries):
        if key == 'SUBTITLE' and title is not None and fmt == SFO_UTF8:
            # Read max length from index table entry (offset 20 + 16*i + 8)
            max_ln = struct.unpack_from('<I', sfo, 20 + 16 * i + 8)[0]
            enc = title.encode('utf-8')[:max(0, max_ln - 1)] + b'\0'
            out[at:at + max_ln] = enc.ljust(max_ln, b'\0')
            struct.pack_into('<I', out, 20 + 16 * i + 4, len(enc))
        elif key == 'SAVEDATA_LIST_PARAM' and list_param is not None and fmt != SFO_UTF8 and ln == 4:
            if isinstance(list_param, (bytes, bytearray)):
                if len(list_param) != 4:
                    raise EncSaveError('enc_bad_sfo', 'SAVEDATA_LIST_PARAM must be 4 bytes')
                out[at:at + 4] = bytes(list_param)
            else:
                struct.pack_into('<I', out, at, int(list_param) & 0xffffffff)
    return bytes(out)


# ---------------------------------------------------------------- room for the re-pack (cloud download, CE-100028-1)
# GarlicSaves packs the edited JSAV back into the save file of the template in chives.dat. Every re-encrypted manual
# save seen on the owner's PS5 (Nov-Dec 2026) follows one rule: when the packed container fits the template's file it is
# written over it, LZ4-compressed as the game packs (the file keeps the template's length, as memory.dat does); when it
# doesn't, the JSAV goes in uncompressed, about 3.2 times the size the game writes. An edit that grows the save by even
# 240 bytes did it: SARC0006 went from 597,872 bytes to 1,886,384 (Nov 25) and kept that size on every later send-back,
# SARC0005 from 565,488 to 1,839,056. The save still loads in game, but its data is three times what param.sfo's
# SAVEDATA_BLOCKS planned for, and an edited save uploaded to PS Plus cloud storage then fails to download back with
# CE-100028-1 ("not enough free space", gta-main-50). So the template's file is given room for the edited save packed:
# zeros after the container's end, which the game ignores (it reads to the end the header names, 0x168). A template
# that already has more room than that loses the excess, so a save an older version inflated shrinks back on its next
# send-back as far as its container allows. The Autosave's memory.dat is a fixed 2 MiB file and is left alone; the local
# worker packs manual saves itself and ignores what follows the container. It is not proven to be what CE-100028-1 comes
# from: a failing package someasshole looked at was compressed in every manual save already. The image's allocation
# (normalize_allocation, below) is checked as well, and the two are independent: this changes a file inside the image,
# never the image's size or param.sfo's counts.
SLOT_SLACK = 0x10000                             # at least 64 KiB more than the edited save packs to
SLOT_MARGIN = 16                                 # or a sixteenth more, for a packer a little less tight than ours


_PACKED = []                    # [(jsav, packed size)] of the last few saves sized (packed_size), the newest last
_PACKED_KEEP = 4


def packed_size(jsav):
    """The bytes a container holding jsav takes when it is packed as the game packs it: the header, the LZ4 block
    (xboxsave.lz4_compress, within about 2% of the game's and GarlicSaves' own on real saves) padded to 16 bytes, and
    the integrity trailer. Packing a save takes about a second, so the answer for the last few saves is kept (1.53.0,
    speed: Try again after an encrypt that failed sizes the same save again); only for a save byte for byte the same."""
    jsav = bytes(jsav)
    for seen, size in list(_PACKED):
        if seen == jsav:
            return size
    comp = len(xboxsave.lz4_compress(jsav))
    size = xboxsave.HDR + comp + 16 - comp % 16 + xboxsave.TAG
    _PACKED.append((jsav, size))
    del _PACKED[:-_PACKED_KEEP]
    return size


def slot_for(jsav):
    """The file length a template should have so that jsav, packed, fits it with room to spare (a multiple of 16)."""
    need = packed_size(jsav)
    want = need + max(SLOT_SLACK, need // SLOT_MARGIN)
    return want + (-want % 16)


def roomy_chives(chives, jsav, inner):
    """chives.dat with its container's file sized for jsav packed (slot_for): zeros added after the file, or what lies
    past the container's own end cut down to that size. The container itself (up to the end its header names) is kept
    byte for byte, and the SLAYER1 entry's size says the new length. inner is the save file's name: memory.dat (the
    Autosave's fixed 2 MiB file) is never changed. Returns (chives.dat, the file length before, after); a chives.dat
    without a container, or one whose header doesn't add up, comes back as it was."""
    where = _slayer_asav(chives)
    if inner == 'memory.dat' or where is None:
        return chives, None, None
    start, size = where
    try:
        h = xboxsave.parse_header(chives[start:start + size])
    except xboxsave.XboxSaveError:
        return chives, size, size
    if h.autosave or not xboxsave.HDR < h.end <= size:
        return chives, size, size
    new = max(h.end, slot_for(jsav))
    if new == size:
        return chives, size, size
    asav = chives[start:start + min(size, new)] + bytes(max(0, new - size))
    return chives[:start - 8] + struct.pack('<Q', new) + asav + chives[start + size:], size, new


# ---------------------------------------------------------------- the decrypted folder
def sce_sys_problem(top):
    """Why a decrypted folder can't go back into an image, or None: it must hold sce_sys/param.sfo and the 96-byte
    sce_sys/keystone (a PS5 deletes a save without it as corrupted), and chives.dat (the template of the re-encode) and
    chives.json (the image's size and layout)."""
    sys_dir = os.path.join(top, 'sce_sys')
    if not os.path.isfile(os.path.join(sys_dir, 'param.sfo')):
        return 'enc_no_sfo'
    k = os.path.join(sys_dir, 'keystone')
    if not os.path.isfile(k) or os.path.getsize(k) != KEYSTONE_SIZE:
        return 'enc_no_keystone'
    if not os.path.isfile(os.path.join(top, 'chives.dat')):
        return 'enc_no_template'
    if not os.path.isfile(os.path.join(top, 'chives.json')):
        return 'enc_no_layout'
    return None


def image_size_of(top):
    """The size chives.json says the image had (original_image_size_bytes), or None."""
    try:
        with open(os.path.join(top, 'chives.json'), encoding='utf-8') as f:
            v = json.load(f).get('original_image_size_bytes')
        return v if isinstance(v, int) and v > 0 else None
    except (OSError, ValueError, AttributeError):
        return None


# ---------------------------------------------------------------- the image's allocation (cloud download, CE-100028-1)
# A PS5 save image is (SAVEDATA_BLOCKS + SYSTEM_BLOCKS) blocks of 64 KiB, the two counts its param.sfo declares (8 bytes
# each, little-endian). Every image the game wrote that we have follows it: a manual save 64 + 64 = 128 blocks (8 MiB),
# the Autosave 160 + 160 = 320 (20 MiB), the Player and settings saves 48 + 48 = 96 (6 MiB); chives.json's pfs.block_count
# and original_image_size_bytes agree with it, and so does the block count in the image's own plain PFS header (0x38).
# The size and layout of a re-encrypted image come from chives.json; the param.sfo inside it is the one we give.
#
# someasshole (TwistIt) found rebuilt saves whose image was bigger than their param.sfo declares, by exactly one
# SYSTEM_BLOCKS region (32 + 64 declared, 160 blocks in the image), and that such a save uploaded to PS Plus cloud
# storage won't download back (CE-100028-1, "not enough free space"). Setting SAVEDATA_BLOCKS to 160 - 64 = 96, with
# everything else kept, and encrypting again fixed the download in their test; padding, compression and leaving out the
# Autosave didn't. So before an encrypt (normalize_allocation, on the copy that goes to the encrypt, never the source):
# - image == savedata + system: nothing changes;
# - image == savedata + 2 * system, with a PS5 geometry we know (PFS version 2, mode 13, 64 KiB blocks, the system
#   region's size in chives.json the same as SYSTEM_BLOCKS): SAVEDATA_BLOCKS becomes image - system, in param.sfo and in
#   chives.json's "sfo" copy when it has one. Those 8 bytes only: the account, SYSTEM_BLOCKS, PARAMS, icon, keystone and
#   the save itself are kept;
# - anything else is never guessed at: it is sent as it is, logged, and the page warns that a PS Plus cloud copy of it
#   may not download back (a save that loaded before still loads); only a geometry that contradicts itself is refused
#   (enc_bad_layout);
# - a folder without the geometry (no chives.json pfs, a zero or missing count, not a PS5 save) is "unchecked" and left
#   as it is, so nothing is invented.
# After the encrypt, check_allocation_result compares the image with what its param.sfo declares: a different size is a
# warning, an image that contradicts itself (enc_bad_result) is refused. An image is never cut down or padded to fit the
# formula. A re-sign of an encrypted image, and the Garlic Manager export (only the save file inside an
# image already on the PS5), can't be checked this way: their param.sfo is inside the encrypted image.
SFO_BLOCKS_KEYS = ('SAVEDATA_BLOCKS', 'SYSTEM_BLOCKS')
SFO_BINARY = 0x004                               # param.sfo's raw-bytes format (the block counts, ACCOUNT_ID)
PS5_PFS_VERSION = 2
PS5_PFS_MODE = 13                                # chives.json's pfs.mode_raw on every GTA VI image seen (0x0d at 0x1C)
PFS_HDR_BLOCKS = 0x38                            # the image's block count in its plain PFS header, a u64


def sfo_blocks(sfo):
    """param.sfo's (SAVEDATA_BLOCKS, SYSTEM_BLOCKS), or None when it lacks either or holds one in another form than 8 raw
    bytes. EncSaveError('enc_bad_sfo') when param.sfo itself can't be read."""
    found = {}
    for key, fmt, ln, at in _sfo_entries(sfo):
        if key in SFO_BLOCKS_KEYS:
            if fmt != SFO_BINARY or ln != 8 or at + 8 > len(sfo):
                return None
            found[key] = struct.unpack_from('<Q', sfo, at)[0]
    if len(found) != 2:
        return None
    return found['SAVEDATA_BLOCKS'], found['SYSTEM_BLOCKS']


def with_savedata_blocks(sfo, blocks):
    """param.sfo with SAVEDATA_BLOCKS set to blocks; every other byte as it was."""
    for key, fmt, ln, at in _sfo_entries(sfo):
        if key == 'SAVEDATA_BLOCKS' and fmt == SFO_BINARY and ln == 8 and at + 8 <= len(sfo):
            out = bytearray(sfo)
            struct.pack_into('<Q', out, at, blocks)
            return bytes(out)
    raise EncSaveError('enc_bad_sfo', 'param.sfo has no SAVEDATA_BLOCKS')


def _read_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            v = json.load(f)
        return v if isinstance(v, dict) else None
    except (OSError, ValueError):
        return None


def _count(v):
    return v if isinstance(v, int) and not isinstance(v, bool) and v > 0 else None


def image_geometry(layout):
    """The image's geometry from chives.json (a dict): {'blocks', 'blockSize', 'bytes', 'version', 'mode', 'fsExt', 'sfo':
    (savedata, system) from its "sfo" copy or None}, or None when it doesn't say (an older decrypt, no pfs) or isn't a
    PS5 save. A geometry that contradicts itself (block count times block size isn't the size it gives) is refused."""
    if not isinstance(layout, dict) or str(layout.get('platform', 'PS5')).upper() != 'PS5':
        return None
    pfs = layout.get('pfs')
    if not isinstance(pfs, dict):
        return None
    blocks, bs = _count(pfs.get('block_count')), _count(pfs.get('block_size_bytes'))
    if blocks is None or bs is None:
        return None
    size = layout.get('original_image_size_bytes')
    if size is not None and size != blocks * bs:
        raise EncSaveError('enc_bad_layout', 'chives.json: %r blocks of %r bytes, but %r bytes' % (blocks, bs, size))
    copy = layout.get('sfo')
    sfo_copy = None
    if isinstance(copy, dict) and ('savedata_blocks' in copy or 'system_blocks' in copy):
        sfo_copy = (copy.get('savedata_blocks'), copy.get('system_blocks'))
    return {'blocks': blocks, 'blockSize': bs, 'bytes': blocks * bs, 'version': pfs.get('version'),
            'mode': pfs.get('mode_raw'), 'fsExt': pfs.get('fs_ext'), 'sfo': sfo_copy}


# ---------------------------------------------------------------- the worker's CoW rebuild (JobFailed 'Cannot finalize the populated CoW image')
# The encrypt worker (GarlicTransfer's local worker, poc/local_worker/src/ps5: worker.c, pfs_rebuild.c; GarlicSaves, the
# backup service and the PS5 helper run that code) rebuilds a PS5 image whose system region (fs_ext) isn't zero as a
# copy-on-write image: it makes a PFS of (block_count - fs_ext) & ~0xF blocks, fills it, then grows it to block_count
# and has the kernel add the system region (chives_ppr_convert_cow, ioctl 0x80109115 {data, system}). The geometry it
# uses is chives.json's "pfs" when the folder has a chives.json (param.sfo's counts are not read then), else param.sfo's
# SAVEDATA_BLOCKS + SYSTEM_BLOCKS. Both steps refuse unless: PFS version 2, 64 KiB blocks, block_count fits in 32 bits,
# fs_ext < block_count, data blocks (block_count - fs_ext) at least 2, backup_header_count 1, and the image size is
# block_count blocks. The rest of what makes the last step fail (the filled image's header changed, the grow, the ioctl)
# is on the worker's console, not in what is sent: cow_problem checks what is, and app.py names the worker's message
# (enc_cow_failed) for the rest. normalize_allocation changes SAVEDATA_BLOCKS only, never chives.json's "pfs".
COW_BLOCK = 0x10000                              # CMP_PFS_NATIVE_BLOCK_BYTES
COW_MAX_BLOCKS = 0xFFFFFFFF                      # the ioctl's counts are 32-bit


def cow_geometry(top):
    """The geometry the encrypt worker rebuilds the folder top's image with: {'source': 'chives.json' or 'param.sfo',
    'version', 'blockSize', 'blocks', 'fsExt', 'backups', 'bytes'}, or None when it has none to go by (no chives.json
    "pfs", no counts in param.sfo; the worker then makes a plain image, or refuses the folder, never a CoW one)."""
    path = os.path.join(top, 'chives.json')
    if os.path.isfile(path):
        layout = _read_json(path)
        pfs = layout.get('pfs') if layout else None
        if not isinstance(pfs, dict):
            return None
        g = {k: pfs.get(f) for k, f in (('version', 'version'), ('blockSize', 'block_size_bytes'),
                                         ('blocks', 'block_count'), ('fsExt', 'fs_ext'))}
        g['backups'] = pfs.get('backup_header_count', 0)          # the worker reads a missing one as 0
        g['bytes'] = layout.get('original_image_size_bytes')
        g['source'] = 'chives.json'
        return g
    try:
        with open(os.path.join(top, 'sce_sys', 'param.sfo'), 'rb') as f:
            counts = sfo_blocks(f.read())
    except (OSError, EncSaveError):
        return None
    if not counts or not counts[0]:
        return None
    blocks = counts[0] + counts[1]
    return {'source': 'param.sfo', 'version': PS5_PFS_VERSION, 'blockSize': COW_BLOCK, 'blocks': blocks,
            'fsExt': counts[1], 'backups': 1, 'bytes': blocks * COW_BLOCK}


def cow_problem(geo):
    """Why the encrypt worker's CoW rebuild would refuse geometry geo (cow_geometry), as text, or None when it wouldn't,
    or won't make a CoW image at all (no geometry, fs_ext zero)."""
    if not geo or not _count(geo.get('fsExt')):
        return None
    blocks, system, backups = geo.get('blocks'), geo['fsExt'], geo.get('backups')
    where = '%s: ' % geo.get('source', 'chives.json')
    if geo.get('version') != PS5_PFS_VERSION:
        return where + 'PFS version %r, not %d' % (geo.get('version'), PS5_PFS_VERSION)
    if geo.get('blockSize') != COW_BLOCK:
        return where + 'blocks of %r bytes, not %d' % (geo.get('blockSize'), COW_BLOCK)
    if not _count(blocks) or blocks > COW_MAX_BLOCKS:
        return where + 'block count %r' % (blocks,)
    if system >= blocks:
        return where + 'system region %d of %d blocks' % (system, blocks)
    if blocks - system < 2:
        return where + '%d data blocks (%d - %d), at least 2 needed' % (blocks - system, blocks, system)
    if backups != 1:
        return where + 'backup_header_count %r, not 1' % (backups,)
    if geo.get('bytes') != blocks * COW_BLOCK:
        return where + '%r bytes for %d blocks' % (geo.get('bytes'), blocks)
    return None


def check_cow(top):
    """EncSaveError('enc_cow_layout') when the encrypt worker would refuse to rebuild the folder top's image (cow_problem),
    so it is never sent; else None."""
    problem = cow_problem(cow_geometry(top))
    if problem:
        raise EncSaveError('enc_cow_layout', problem)


def check_allocation(top):
    """What normalize_allocation would do with the decrypted folder top, without changing it: a dict with 'status' ('ok',
    'repair', 'mismatch' or 'unchecked'), and for a checked folder 'imageBlocks', 'imageBytes', 'savedata', 'system' and
    'newSavedata'; 'mismatch' (an image the counts don't explain, which is sent as it is, with a warning) and 'unchecked'
    also give 'why'. EncSaveError('enc_bad_layout') for a geometry that contradicts itself, enc_bad_sfo for a param.sfo
    that can't be read."""
    try:
        with open(os.path.join(top, 'sce_sys', 'param.sfo'), 'rb') as f:
            sfo = f.read()
    except OSError:
        return {'status': 'unchecked', 'why': 'no param.sfo'}
    counts = sfo_blocks(sfo)
    if counts is None or not all(counts):
        return {'status': 'unchecked', 'why': 'param.sfo gives no block counts'}
    geo = image_geometry(_read_json(os.path.join(top, 'chives.json')))
    if geo is None:
        return {'status': 'unchecked', 'why': 'chives.json gives no PS5 image geometry'}
    savedata, system = counts
    out = {'imageBlocks': geo['blocks'], 'imageBytes': geo['bytes'], 'savedata': savedata, 'system': system,
           'newSavedata': savedata}
    detail = 'image %d blocks, param.sfo %d savedata + %d system' % (geo['blocks'], savedata, system)
    if geo['blockSize'] != PFS_BLOCK:
        raise EncSaveError('enc_bad_layout', detail + ', blocks of %d bytes' % geo['blockSize'])
    if geo['sfo'] is not None and geo['sfo'] != (savedata, system):
        return dict(out, status='mismatch', why=detail + ', chives.json says %r + %r' % geo['sfo'])
    if geo['blocks'] == savedata + system:
        return dict(out, status='ok')
    if geo['blocks'] == savedata + 2 * system:
        trusted = (geo['version'] == PS5_PFS_VERSION and geo['mode'] == PS5_PFS_MODE and geo['fsExt'] == system)
        if not trusted:
            return dict(out, status='mismatch', why=detail + ', a PFS geometry not known well enough to repair')
        cow = cow_problem(cow_geometry(top))          # only repaired when the encrypt worker can rebuild it as it is
        if cow:
            return dict(out, status='mismatch', why=detail + ', not repaired: the encrypt worker would refuse it (%s)' % cow)
        return dict(out, status='repair', newSavedata=geo['blocks'] - system)
    return dict(out, status='mismatch', why=detail)


def _replace(path, data):
    tmp = path + '.alloc.tmp'
    with open(tmp, 'wb') as f:
        f.write(data)
    os.replace(tmp, path)


def normalize_allocation(top):
    """Make the decrypted folder top (a copy about to be encrypted, never the source kept for Undo) declare the image it
    will become: check_allocation, and for 'repair' SAVEDATA_BLOCKS set to image - system in sce_sys/param.sfo and in
    chives.json's "sfo" copy, both written or neither, then read back. Idempotent: a repaired folder checks 'ok'.
    Returns check_allocation's dict, with 'status' 'repaired' when it changed something. EncSaveError('enc_cow_layout'),
    with nothing changed, for a folder the encrypt worker would refuse to rebuild (check_cow), repaired or not; a geometry
    that contradicts itself is check_allocation's enc_bad_layout first."""
    report = check_allocation(top)
    check_cow(top)
    if report['status'] != 'repair':
        return report
    sfo_path, layout_path = os.path.join(top, 'sce_sys', 'param.sfo'), os.path.join(top, 'chives.json')
    with open(sfo_path, 'rb') as f:
        old_sfo = f.read()
    new_sfo = with_savedata_blocks(old_sfo, report['newSavedata'])
    with open(layout_path, 'rb') as f:
        old_layout = f.read()
    layout = json.loads(old_layout.decode('utf-8'))
    new_layout = None
    if isinstance(layout.get('sfo'), dict) and 'savedata_blocks' in layout['sfo']:
        layout['sfo']['savedata_blocks'] = report['newSavedata']
        new_layout = (json.dumps(layout, indent=2) + '\n').encode('utf-8')
    _replace(sfo_path, new_sfo)
    try:
        if new_layout is not None:
            _replace(layout_path, new_layout)
        back = check_allocation(top)
        if back['status'] != 'ok' or back['savedata'] != report['newSavedata']:
            raise EncSaveError('enc_bad_layout', 'the repaired counts do not read back')
        check_cow(top)
    except BaseException:
        _replace(sfo_path, old_sfo)
        _replace(layout_path, old_layout)
        raise
    return dict(report, status='repaired')


def allocation_line(name, report):
    """The job log's line for normalize_allocation's report: block counts only, never an account."""
    if report['status'] == 'unchecked':
        return 'Image allocation of %s: unchecked (%s).' % (name, report.get('why', ''))
    line = 'Image allocation of %s: %d blocks, param.sfo %d savedata + %d system' % (
        name, report['imageBlocks'], report['savedata'], report['system'])
    if report['status'] == 'repaired':
        return line + '; SAVEDATA_BLOCKS %d -> %d.' % (report['savedata'], report['newSavedata'])
    if report['status'] == 'repair':
        return line + '; SAVEDATA_BLOCKS goes to %d when it is encrypted.' % report['newSavedata']
    if report['status'] == 'mismatch':
        return line + '; not the declared size and not a known pattern, so left as it is (a PS Plus cloud copy may not ' \
            'download back, CE-100028-1).'
    return line + ', as declared.'


def check_allocation_result(path, report):
    """The encrypted image the encrypt gave back, against normalize_allocation's report. EncSaveError('enc_bad_result')
    only for an image that contradicts itself (no PFS magic, not whole 64 KiB blocks, or a block count in its plain PFS
    header that isn't its size). Otherwise None when it is the size its param.sfo declares, or for an 'unchecked'
    folder; else a warning (the image's and the declared block counts) for the job log and the page: such an image loads
    on a PS5, but a PS Plus cloud copy of it may not download back (CE-100028-1). It is not refused."""
    with open(path, 'rb') as f:
        head = f.read(PFS_HDR_BLOCKS + 8)
    got = os.path.getsize(path)
    blocks = struct.unpack_from('<Q', head, PFS_HDR_BLOCKS)[0] if len(head) == PFS_HDR_BLOCKS + 8 else None
    if report.get('status') not in ('ok', 'repaired', 'mismatch'):
        return None
    if head[8:12] != PFS_MAGIC or got % PFS_BLOCK or blocks != got // PFS_BLOCK:
        raise EncSaveError('enc_bad_result', '%d bytes back, header %r blocks' % (got, blocks))
    declared = report['newSavedata'] + report['system']
    if got == declared * PFS_BLOCK:
        return None
    return 'the encrypted image is %d blocks, its param.sfo declares %d + %d = %d' % (
        got // PFS_BLOCK, report['newSavedata'], report['system'], declared)


FRESH_REVISION_ENV = 'VICECUSTOM_FRESH_REVISION'
PARAMS_COMMITS = 0x4C                            # u32, one more at every write of the save
PARAMS_MTIME = 0x68                              # u64 Unix seconds, the time the PS5 lists
UUID_EPOCH = 0x01B21DD213814000                  # 1582-10-15 to 1970-01-01, in 100 ns
REVISION_LAG = 1000000                           # 0.1 s: the revision's time is 0.1 to 0.9 s after PARAMS' on the PS5
REVISION_SLACK = 5                               # seconds a revision's time may be from PARAMS' and still be read


def fresh_revision_env():
    """What VICECUSTOM_FRESH_REVISION (or SAVEGARAGE_FRESH_REVISION) says: True (1), False (0), or None."""
    val = (os.environ.get(FRESH_REVISION_ENV) or os.environ.get('SAVEGARAGE_FRESH_REVISION') or '').strip()
    return {'1': True, '0': False}.get(val)


def fresh_revision_setting():
    """The player's switch (app.py puts its own here); without the app, off."""
    return False


def fresh_revision_on():
    forced = fresh_revision_env()
    return forced if forced is not None else bool(fresh_revision_setting())


def _sfo_value(sfo, name, length):
    for key, fmt, ln, at in _sfo_entries(sfo):
        if key == name:
            return at if fmt == SFO_BINARY and ln == length and at + length <= len(sfo) else None
    return None


def revision_of(sfo):
    """param.sfo's revision as the PS5 writes it, or None when it isn't laid out that way."""
    rev_at, par_at = _sfo_value(sfo, 'SAVEDATA_REVISION', 16), _sfo_value(sfo, 'PARAMS', 1024)
    if rev_at is None or par_at is None:
        return None
    raw = bytes(sfo[rev_at:rev_at + 16])
    u = uuid_le(raw)
    if u is None:
        return None
    when = (u.time - UUID_EPOCH) / 1e7
    mtime = struct.unpack_from('<Q', sfo, par_at + PARAMS_MTIME)[0]
    if abs(when - mtime) > REVISION_SLACK:
        return None
    return {'revision': raw.hex(), 'time': when, 'mtime': mtime,
            'commits': struct.unpack_from('<I', sfo, par_at + PARAMS_COMMITS)[0]}


def container_time(top):
    """The time in the header of the save container in the folder top's chives.dat, or None."""
    try:
        with open(os.path.join(top, 'chives.dat'), 'rb') as f:
            chives = f.read()
        start, size = _slayer_asav(chives)
        return xboxsave.parse_header(chives[start:start + size]).time
    except (OSError, TypeError, struct.error, xboxsave.XboxSaveError):
        return None


def stale_revision(sfo, saved):
    """Whether a save's container is newer than param.sfo's PARAMS time and revision."""
    try:
        r = revision_of(sfo)
    except EncSaveError:
        return False
    return bool(r) and saved > r['mtime'] + REVISION_SLACK


def uuid_le(raw):
    """raw (16 bytes, a GUID's byte order) as a version-1 RFC 4122 UUID, or None when it isn't one."""
    u = uuid.UUID(bytes_le=bytes(raw))
    if u.version != 1 or u.variant != uuid.RFC_4122:
        return None
    return u


def fresh_revision(sfo, now=None, rand=os.urandom):
    """param.sfo as a game write would leave it at time now: new v1 UUID SAVEDATA_REVISION, updated PARAMS mtime & commits."""
    old = revision_of(sfo)
    if old is None:
        return sfo, None
    now = int(time.time() if now is None else now)
    if now <= old['mtime']:
        now = old['mtime'] + 1
    node = uuid_le(bytes.fromhex(old['revision'])).node
    stamp = now * 10000000 + REVISION_LAG + UUID_EPOCH
    seq = struct.unpack('<H', rand(2))[0] & 0x3FFF
    new = uuid.UUID(fields=(stamp & 0xFFFFFFFF, (stamp >> 32) & 0xFFFF, ((stamp >> 48) & 0x0FFF) | 0x1000,
                            0x80 | (seq >> 8), seq & 0xFF, node))
    out = bytearray(sfo)
    rev_at, par_at = _sfo_value(sfo, 'SAVEDATA_REVISION', 16), _sfo_value(sfo, 'PARAMS', 1024)
    out[rev_at:rev_at + 16] = new.bytes_le
    struct.pack_into('<Q', out, par_at + PARAMS_MTIME, now)
    struct.pack_into('<I', out, par_at + PARAMS_COMMITS, min(old['commits'] + 1, 0xFFFFFFFF))
    return bytes(out), {'old': old, 'new': revision_of(bytes(out))}


def refresh_revision(top, now=None):
    """fresh_revision on the folder top's sce_sys/param.sfo when fresh_revision_on()."""
    if not fresh_revision_on():
        return None
    path = os.path.join(top, 'sce_sys', 'param.sfo')
    try:
        with open(path, 'rb') as f:
            sfo = f.read()
    except OSError:
        return None
    out, info = fresh_revision(sfo, now)
    if info:
        _replace(path, out)
    return info


def revision_line(name, info):
    """Log line for refresh_revision (times and counts only, never the revision node)."""
    if not info:
        return 'Save revision of %s: kept as it was (param.sfo has no revision the PS5 wrote).' % name
    return 'Save revision of %s: renewed (saved %s -> %s, commit %d -> %d).' % (
        name, _utc(info['old']['mtime']), _utc(info['new']['mtime']), info['old']['commits'], info['new']['commits'])


def _utc(t):
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t))


def build_workspace(source, image, jsav, account, work, now=None):
    """The encrypt input for an edited save: the source image's whole decrypted folder (source: its sce_sys with param.sfo,
    keystone and icon0.png, chives.json, chives.dat), copied into work/ws/<image>, with the save file replaced by jsav,
    chives.dat's header made the newest (newer_chives) and its file given room for jsav packed (roomy_chives), its
    param.sfo made to declare the image's own size (normalize_allocation), and, when account isn't the one param.sfo
    names, param.sfo's ACCOUNT_ID set to it. Zipped as app.encrypt_and_import zips a send-back: entries under "<image>/".
    Returns (zip path, {'time': the new header time, 'account', 'accountChanged', 'allocation': normalize_allocation's
    report, for check_allocation_result})."""
    problem = sce_sys_problem(source)
    if problem:
        raise EncSaveError(problem, 'in the decrypted copy')
    account = checked_account(account)
    ws_root = os.path.join(work, 'ws')
    if os.path.exists(ws_root):
        shutil.rmtree(ws_root)
    ws = os.path.join(ws_root, image)
    shutil.copytree(source, ws)
    with open(os.path.join(ws, inner_name(image)), 'wb') as f:
        f.write(jsav)
    with open(os.path.join(ws, 'chives.dat'), 'rb') as f:
        chives, when = newer_chives(f.read(), now)
    chives = roomy_chives(chives, jsav, inner_name(image))[0]
    with open(os.path.join(ws, 'chives.dat'), 'wb') as f:
        f.write(chives)
    alloc = normalize_allocation(ws)
    sfo_path = os.path.join(ws, 'sce_sys', 'param.sfo')
    with open(sfo_path, 'rb') as f:
        sfo = f.read()
    changed = account_of(sfo) != account
    if changed:
        with open(sfo_path, 'wb') as f:
            f.write(with_account(sfo, account))
    rev = refresh_revision(ws, when)
    z = os.path.join(work, image + '.zip')
    with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for root, ds, fs in os.walk(ws):
            ds.sort()
            for f in sorted(fs):
                fp = os.path.join(root, f)
                zf.write(fp, os.path.relpath(fp, ws_root).replace(os.sep, '/'))
    return z, {'time': when, 'account': account, 'accountChanged': changed, 'allocation': alloc, 'revision': rev}


def check_result(path, size):
    """The encrypted image the encrypt gave back: a PFS image of exactly the size of the one the player opened (8 MiB for
    a manual save, 20 MiB for the Autosave), or EncSaveError('enc_size_changed')."""
    with open(path, 'rb') as f:
        head = f.read(16)
    got = os.path.getsize(path)
    if got != size or head[8:12] != PFS_MAGIC:
        raise EncSaveError('enc_size_changed', '%d bytes back, %d expected' % (got, size))
