# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Direct Jailbroken PS5 bridge (PC Save Garage <-> savegarage-jb-ps5.elf over LAN).

Talks to the dedicated savegarage-jb-ps5.elf payload running on the user's
jailbroken PS5 (default port 9024, optional ELF deploy via elfldr port 9021).
No PS5 Data Transfer, no GarlicSaves account, and no manual FTP zipping.

STRICT NON-OVERWRITE INVARIANTS:
- Scanning, raw backup, and pulling a save never modify any console save file.
- Every pull stores an immutable timestamped backup ZIP on the PC before opening.
- Pushing back to a PS5 slot requires explicit confirm_overwrite=True (both here
  and on the PS5 payload), creates a pre-overwrite backup on the PS5 itself, and
  verifies the rebuilt PFS image before replacing the target slot.
"""
import hashlib
import io
import ipaddress
import json
import os
import re
import socket
import struct
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import encsave
import xboxsave

DEFAULT_PORT = 9024
DEFAULT_ELFLDR_PORT = 9021
DEFAULT_PLDMGR_PORT = 8084
PAYLOAD_VERSION = '1.68.6'
JB_SERVICE_NAME = 'vicecustom-jb-ps5'
JB_PROTOCOL_HEADER = 'X-ViceCustom-JB'
JB_PROTOCOL_VALUE = 'vice-jb-v1'
CONNECT_TIMEOUT = 5
PULL_TIMEOUT = 120
PUSH_TIMEOUT = 240
MAX_BUNDLE = 128 * 1024 * 1024

HOST_LABEL = r'[A-Za-z0-9_](?:[A-Za-z0-9_-]{0,61}[A-Za-z0-9_])?'
HOST_RE = re.compile(r'(?=.{1,253}$)%s(?:\.%s)*' % (HOST_LABEL, HOST_LABEL))
PS5_PATH_RE = re.compile(r'^/user/home/[0-9a-fA-F]{1,16}/savedata_prospero/[A-Za-z0-9_-]{1,32}/sdimg_[A-Za-z0-9_.-]+$')
ACCOUNT_RE = re.compile(r'^[0-9a-fA-F]{16}$')
PAYLOAD_VER_RE = re.compile(r'^([0-9]+)\.([0-9]+)\.([0-9]+)(?:-jb-ps5\.([0-9]+))?$')


def parse_payload_version(version):
    if not isinstance(version, str):
        return None
    m = PAYLOAD_VER_RE.fullmatch(version.strip())
    if not m:
        return None
    return tuple(int(m.group(i) or 0) for i in (1, 2, 3, 4))


def payload_outdated(health_doc, expected=PAYLOAD_VERSION):
    """True when the connected PS5 payload reports a version older than expected."""
    if not isinstance(health_doc, dict):
        return False
    have = parse_payload_version(health_doc.get('version'))
    want = parse_payload_version(expected)
    if want is None:
        return False
    return have is None or have < want


class JbPs5Error(Exception):
    """Error surfaced cleanly to the UI and job log."""

    def __init__(self, code, detail=''):
        super().__init__('%s%s' % (code, ': ' + detail if detail else ''))
        self.code = code
        self.detail = detail


def valid_host(host):
    if not isinstance(host, str) or not host.strip():
        return False
    h = host.strip()
    try:
        ipaddress.ip_address(h)
        return True
    except ValueError:
        return HOST_RE.fullmatch(h) is not None


def check_port(port, default=DEFAULT_PORT):
    p = default if port is None else port
    if isinstance(p, bool) or not isinstance(p, int) or not 1 <= p <= 65535:
        raise ValueError('port must be between 1 and 65535')
    return p


def normalize_cfg(cfg):
    if not isinstance(cfg, dict):
        return {'host': '', 'port': DEFAULT_PORT, 'elfldrPort': DEFAULT_ELFLDR_PORT, 'pldmgrPort': DEFAULT_PLDMGR_PORT}
    host = str(cfg.get('host') or '').strip()
    if host and not valid_host(host):
        raise ValueError('invalid PS5 IP address or hostname')
    return {
        'host': host,
        'port': check_port(cfg.get('port'), DEFAULT_PORT),
        'elfldrPort': check_port(cfg.get('elfldrPort'), DEFAULT_ELFLDR_PORT),
        'pldmgrPort': check_port(cfg.get('pldmgrPort'), DEFAULT_PLDMGR_PORT),
    }


def valid_ps5_path(path):
    return isinstance(path, str) and '..' not in path and '//' not in path and PS5_PATH_RE.fullmatch(path) is not None


def _base_url(host, port):
    if not valid_host(host):
        raise JbPs5Error('jb_bad_host', 'Enter a valid PS5 IP address or hostname')
    h = host.strip()
    if ':' in h and not h.startswith('['):
        h = '[%s]' % h
    return 'http://%s:%d' % (h, check_port(port, DEFAULT_PORT))


def _request(method, url, body=None, headers=None, timeout=CONNECT_TIMEOUT):
    hdrs = dict(headers or {})
    if '/api/jb/' in url:
        hdrs.setdefault(JB_PROTOCOL_HEADER, JB_PROTOCOL_VALUE)
    req = urllib.request.Request(url, data=body, method=method, headers=hdrs)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            doc = json.loads(raw.decode('utf-8', 'replace'))
            raise JbPs5Error(doc.get('error') or ('http_%d' % e.code), doc.get('detail') or raw.decode('utf-8', 'replace')[:240])
        except ValueError:
            raise JbPs5Error('http_%d' % e.code, raw.decode('utf-8', 'replace')[:240]) from None
    except urllib.error.URLError as e:
        raise JbPs5Error('jb_unreachable', str(e.reason)[:200]) from None
    except OSError as e:
        raise JbPs5Error('jb_unreachable', str(e)[:200]) from None


def health(host, port=DEFAULT_PORT):
    _, raw = _request('GET', _base_url(host, port) + '/api/jb/health', timeout=CONNECT_TIMEOUT)
    try:
        doc = json.loads(raw.decode('utf-8'))
    except ValueError as e:
        raise JbPs5Error('jb_bad_response', str(e)) from None
    if not isinstance(doc, dict) or doc.get('service') != JB_SERVICE_NAME:
        raise JbPs5Error('jb_wrong_service', 'Port %d did not answer as %s' % (port, JB_SERVICE_NAME))
    return doc


def list_saves(host, port=DEFAULT_PORT):
    _, raw = _request('GET', _base_url(host, port) + '/api/jb/saves', timeout=15)
    try:
        doc = json.loads(raw.decode('utf-8'))
    except ValueError as e:
        raise JbPs5Error('jb_bad_response', str(e)) from None
    if not isinstance(doc, dict) or not doc.get('ok'):
        raise JbPs5Error(doc.get('error') or 'jb_scan_failed', doc.get('detail') or '')
    return doc.get('saves') or []


def download_raw(host, port, ps5_path):
    if not valid_ps5_path(ps5_path):
        raise JbPs5Error('jb_bad_path', str(ps5_path))
    q = urllib.parse.urlencode({'path': ps5_path})
    _, raw = _request('GET', _base_url(host, port) + '/api/jb/raw?' + q, timeout=PULL_TIMEOUT)
    if not encsave.is_image(raw):
        raise JbPs5Error('jb_bad_image', 'Downloaded console file is not a valid PS5 PFS image')
    return raw


def pull_bundle(host, port, ps5_path):
    if not valid_ps5_path(ps5_path):
        raise JbPs5Error('jb_bad_path', str(ps5_path))
    q = urllib.parse.urlencode({'path': ps5_path})
    _, raw = _request('POST', _base_url(host, port) + '/api/jb/pull?' + q, body=b'', timeout=PULL_TIMEOUT)
    if not raw.startswith(b'PK\x03\x04'):
        raise JbPs5Error('jb_bad_bundle', 'PS5 payload did not return a ZIP bundle')
    return raw


def push_bundle(host, port, target_path, zip_bytes, account_hex=None, confirm_overwrite=False):
    if confirm_overwrite is not True:
        raise JbPs5Error('jb_overwrite_not_confirmed', 'Refusing to modify console save without explicit user confirmation')
    if not valid_ps5_path(target_path):
        raise JbPs5Error('jb_bad_path', str(target_path))
    params = {'path': target_path, 'confirm_overwrite': '1'}
    if account_hex:
        if not ACCOUNT_RE.fullmatch(account_hex.strip()):
            raise JbPs5Error('enc_bad_account', 'Account ID must be 16 hex digits')
        params['aid'] = account_hex.strip().lower()
    q = urllib.parse.urlencode(params)
    _, raw = _request(
        'POST',
        _base_url(host, port) + '/api/jb/push?' + q,
        body=zip_bytes,
        headers={'Content-Type': 'application/zip', 'Content-Length': str(len(zip_bytes))},
        timeout=PUSH_TIMEOUT,
    )
    try:
        doc = json.loads(raw.decode('utf-8'))
    except ValueError as e:
        raise JbPs5Error('jb_bad_response', str(e)) from None
    if not isinstance(doc, dict) or not doc.get('ok'):
        raise JbPs5Error(doc.get('error') or 'jb_push_failed', doc.get('detail') or '')
    return doc


def _wait_for_health(host, jb_port, timeout_s=8.0, unreachable_msg=None):
    deadline = time.monotonic() + timeout_s
    last_err = None
    while time.monotonic() < deadline:
        time.sleep(0.6)
        try:
            return health(host.strip(), jb_port)
        except JbPs5Error as e:
            last_err = e
    raise last_err or JbPs5Error('jb_unreachable', unreachable_msg or ('Port %d did not respond yet' % jb_port))


def send_elfldr(host, elf_path, elfldr_port=DEFAULT_ELFLDR_PORT, jb_port=DEFAULT_PORT):
    """Send savegarage-jb-ps5.elf directly to elfldr on TCP port 9021 and wait for health."""
    if not valid_host(host):
        raise JbPs5Error('jb_bad_host', 'Enter a valid PS5 IP address or hostname')
    p = Path(elf_path)
    if not p.is_file():
        raise JbPs5Error('jb_elf_missing', 'PS5 payload ELF not found: %s' % p)
    data = p.read_bytes()
    if len(data) < 64 or data[:4] != b'\x7fELF':
        raise JbPs5Error('jb_elf_invalid', 'Payload is not a valid ELF binary')
    port = check_port(elfldr_port, DEFAULT_ELFLDR_PORT)
    try:
        with socket.create_connection((host.strip(), port), timeout=5) as sock:
            sock.settimeout(30)
            sock.sendall(data)
    except OSError as e:
        raise JbPs5Error('jb_elfldr_unreachable', 'Cannot connect to elfldr on %s:%d (%s)' % (host.strip(), port, e)) from None
    return _wait_for_health(host, jb_port, unreachable_msg='Payload sent to :%d, but port %d did not respond yet' % (port, jb_port))


def _pldmgr_slug(filename):
    """Mirror itsPLK/ps5-payload-manager src/slot.c slot_local_key() slugging."""
    base = filename.rsplit('/', 1)[-1]
    clean = re.sub(r'\.(?:elf|bin)$', '', base, flags=re.I)
    clean = re.sub(r'[_\-. ]v?\d.*$', '', clean, flags=re.I)
    clean = re.sub(r'[-_. ]ps[45]$', '', clean, flags=re.I)
    if not clean:
        clean = re.sub(r'\.[^.]+$', '', base)
    return re.sub(r'[^A-Za-z0-9._-]+', '_', clean).strip('._-') or 'payload'


def _find_pldmgr_slot(list_doc, filename):
    want = filename.lower()
    want_slug = _pldmgr_slug(filename).lower()
    items = (
        list_doc
        if isinstance(list_doc, list)
        else (
            list_doc.get('items')
            if isinstance(list_doc, dict) and isinstance(list_doc.get('items'), list)
            else (list_doc.get('payloads') if isinstance(list_doc, dict) else None)
        )
    )
    if isinstance(items, list):
        for item in items:
            if not isinstance(item, dict):
                continue
            fname = str(item.get('filename') or item.get('name') or '').lower()
            slot = item.get('slot') or item.get('slot_key') or item.get('path') or ''
            if fname == want and isinstance(slot, str) and slot:
                return slot
        for item in items:
            if not isinstance(item, dict):
                continue
            slot = item.get('slot') or item.get('slot_key') or ''
            if isinstance(slot, str) and (
                slot.lower() == 'local/' + want_slug
                or slot.lower().startswith('local/' + want_slug + '-')
                or slot.lower().endswith('/' + want[:-4])
            ):
                return slot
    return 'local/' + _pldmgr_slug(filename)


def _stop_old_pldmgr_process(base, filename):
    """Stop any already-running SaveGarage payload process via Payload Manager before launching the replacement."""
    stem = _pldmgr_slug(filename).lower()
    full_stem = re.sub(r'\.(?:elf|bin)$', '', filename, flags=re.I).lower()
    names = {filename.lower(), full_stem, stem, stem + '.elf', 'savegarage-jb-ps5.elf', 'savegarage-jb-ps5', 'savegarage-jb', 'savegarage-jb.elf'}
    try:
        _, raw_procs = _request('GET', base + '/processes_list', timeout=4)
        doc = json.loads(raw_procs.decode('utf-8', 'replace'))
    except (JbPs5Error, ValueError):
        return
    procs = doc.get('processes') if isinstance(doc, dict) else None
    if not isinstance(procs, list):
        return
    killed = False
    for proc in procs:
        if not isinstance(proc, dict):
            continue
        pid = proc.get('pid')
        pname = str(proc.get('name') or '').strip().rsplit('/', 1)[-1].lower()
        if isinstance(pid, int) and pid > 0 and pname in names:
            try:
                _request(
                    'POST',
                    base + '/process_kill?' + urllib.parse.urlencode({'pid': str(pid)}),
                    body=b'',
                    headers={'X-PLDMGR-Request': '1', 'Content-Length': '0'},
                    timeout=5,
                )
                killed = True
            except JbPs5Error:
                pass
    if killed:
        time.sleep(0.6)


def send_pldmgr(host, elf_path, pldmgr_port=DEFAULT_PLDMGR_PORT, jb_port=DEFAULT_PORT):
    """Upload and launch savegarage-jb-ps5.elf via itsPLK PS5 Payload Manager HTTP API (:8084)."""
    if not valid_host(host):
        raise JbPs5Error('jb_bad_host', 'Enter a valid PS5 IP address or hostname')
    p = Path(elf_path)
    if not p.is_file():
        raise JbPs5Error('jb_elf_missing', 'PS5 payload ELF not found: %s' % p)
    data = p.read_bytes()
    if len(data) < 64 or data[:4] != b'\x7fELF':
        raise JbPs5Error('jb_elf_invalid', 'Payload is not a valid ELF binary')
    port = check_port(pldmgr_port, DEFAULT_PLDMGR_PORT)
    base = _base_url(host, port)
    try:
        _, raw_list = _request('GET', base + '/list_payloads', timeout=4)
    except JbPs5Error as e:
        raise JbPs5Error('jb_pldmgr_unreachable', 'Cannot reach Payload Manager on %s:%d (%s)' % (host.strip(), port, e.detail or e.code)) from None
    try:
        list_doc = json.loads(raw_list.decode('utf-8', 'replace'))
    except ValueError:
        raise JbPs5Error('jb_pldmgr_unreachable', 'Port %d did not answer as Payload Manager' % port) from None
    if not isinstance(list_doc, (list, dict)):
        raise JbPs5Error('jb_pldmgr_unreachable', 'Port %d did not answer as Payload Manager' % port)

    fname = p.name if p.name.endswith('.elf') else 'vicecustom-jb-ps5.elf'
    up_url = base + '/manage:upload?' + urllib.parse.urlencode({'filename': fname, 'mode': 'replace'})
    _request(
        'POST',
        up_url,
        body=data,
        headers={
            'X-PLDMGR-Request': '1',
            'Content-Type': 'application/octet-stream',
            'Content-Length': str(len(data)),
        },
        timeout=30,
    )
    try:
        _, raw_after = _request('GET', base + '/list_payloads', timeout=5)
        list_doc = json.loads(raw_after.decode('utf-8', 'replace'))
    except (JbPs5Error, ValueError):
        pass
    _stop_old_pldmgr_process(base, fname)
    slot = _find_pldmgr_slot(list_doc, fname)
    candidates = [slot]
    if fname not in candidates:
        candidates.append(fname)
    last_err = None
    for cand in candidates:
        launch_url = base + '/loadpayload:' + urllib.parse.quote(cand, safe='/')
        try:
            _request(
                'POST',
                launch_url,
                body=b'',
                headers={'X-PLDMGR-Request': '1', 'Content-Length': '0'},
                timeout=15,
            )
            last_err = None
            break
        except JbPs5Error as e:
            last_err = e
    if last_err is not None:
        raise last_err
    return _wait_for_health(host, jb_port, unreachable_msg='Launched via Payload Manager (:%d), but port %d did not respond yet' % (port, jb_port))


def auto_deploy(host, elf_path, elfldr_port=DEFAULT_ELFLDR_PORT, pldmgr_port=DEFAULT_PLDMGR_PORT, jb_port=DEFAULT_PORT):
    """Automatically push and start savegarage-jb-ps5.elf via elfldr (:9021) or Payload Manager (:8084)."""
    errors = []
    try:
        doc = send_elfldr(host, elf_path, elfldr_port=elfldr_port, jb_port=jb_port)
        return {'health': doc, 'method': 'elfldr', 'port': check_port(elfldr_port, DEFAULT_ELFLDR_PORT)}
    except JbPs5Error as e:
        if e.code in ('jb_bad_host', 'jb_elf_missing', 'jb_elf_invalid'):
            raise
        errors.append('elfldr :%d (%s)' % (check_port(elfldr_port, DEFAULT_ELFLDR_PORT), e.detail or e.code))
    try:
        doc = send_pldmgr(host, elf_path, pldmgr_port=pldmgr_port, jb_port=jb_port)
        return {'health': doc, 'method': 'pldmgr', 'port': check_port(pldmgr_port, DEFAULT_PLDMGR_PORT)}
    except JbPs5Error as e:
        if e.code in ('jb_bad_host', 'jb_elf_missing', 'jb_elf_invalid'):
            raise
        errors.append('Payload Manager :%d (%s)' % (check_port(pldmgr_port, DEFAULT_PLDMGR_PORT), e.detail or e.code))
    raise JbPs5Error('jb_auto_deploy_unavailable', 'Could not auto-start payload via ' + '; '.join(errors))


def save_immutable_backup(backup_root, host, uid, title_id, save_name, raw_image_bytes, bundle_bytes):
    """Write a never-overwritten timestamped backup ZIP on the PC before opening/editing."""
    safe_host = re.sub(r'[^A-Za-z0-9._-]+', '_', str(host or 'ps5').strip())[:64]
    safe_uid = re.sub(r'[^A-Za-z0-9_-]+', '_', str(uid or 'user'))[:32]
    safe_title = re.sub(r'[^A-Za-z0-9_-]+', '_', str(title_id or 'title'))[:32]
    safe_name = encsave.canon_image(save_name) or re.sub(r'[^A-Za-z0-9._-]+', '_', str(save_name))[:64]
    dest_dir = Path(backup_root) / safe_host / safe_uid / safe_title
    dest_dir.mkdir(parents=True, exist_ok=True)
    ts = time.strftime('%Y%m%d-%H%M%S', time.gmtime())
    candidate = dest_dir / ('%s_%s.zip' % (safe_name, ts))
    seq = 1
    while candidate.exists():
        candidate = dest_dir / ('%s_%s_%d.zip' % (safe_name, ts, seq))
        seq += 1
    tmp = dest_dir / ('.tmp_%s_%d.zip' % (safe_name, os.getpid()))
    with zipfile.ZipFile(tmp, 'w', compression=zipfile.ZIP_STORED) as zf:
        zf.writestr('raw/' + safe_name, raw_image_bytes)
        zf.writestr('decrypted_bundle.zip', bundle_bytes)
        zf.writestr('backup_info.json', json.dumps({
            'host': host,
            'uid': uid,
            'titleId': title_id,
            'saveName': safe_name,
            'rawSha256': hashlib.sha256(raw_image_bytes).hexdigest(),
            'rawSize': len(raw_image_bytes),
            'createdUtc': ts,
        }, indent=2))
    os.replace(tmp, candidate)
    return candidate


def _bundle_entries(bundle_bytes):
    if len(bundle_bytes) > MAX_BUNDLE:
        raise JbPs5Error('jb_bad_bundle', 'Bundle too large')
    try:
        with zipfile.ZipFile(io.BytesIO(bundle_bytes), 'r') as zf:
            out = []
            for info in zf.infolist():
                if info.is_dir():
                    continue
                name = info.filename.replace('\\', '/').lstrip('/')
                out.append((name, zf.read(info)))
            return out
    except (zipfile.BadZipFile, OSError, ValueError) as e:
        raise JbPs5Error('jb_bad_bundle', str(e)) from None


def _find_entry(entries, target_rel):
    low = target_rel.lower()
    for name, data in entries:
        if name.lower() == low:
            return name, data
    return None, None


def extract_sfo_from_bundle(bundle_bytes):
    """Read sce_sys/param.sfo from a pulled bundle ZIP without decrypting save data."""
    entries = _bundle_entries(bundle_bytes)
    _, sfo_raw = _find_entry(entries, 'sce_sys/param.sfo')
    if not sfo_raw:
        raise JbPs5Error('enc_no_sfo', 'Bundle is missing sce_sys/param.sfo')
    return sfo_raw, encsave.account_of(sfo_raw)


def extract_save_from_bundle(bundle_bytes, save_name, keys):
    """Extract and ASAV-decode a PS5 story save from a pulled bundle ZIP."""
    entries = _bundle_entries(bundle_bytes)
    inner = encsave.canon_image(save_name)
    if not inner:
        raise JbPs5Error('jb_not_story', 'Only GTA VI story saves (Autosave or manual slots) are supported: %s' % save_name)
    inner_file = encsave.inner_name(inner)

    _, sfo_raw = _find_entry(entries, 'sce_sys/param.sfo')
    if not sfo_raw:
        raise JbPs5Error('enc_no_sfo', 'Bundle is missing sce_sys/param.sfo')
    _, keystone = _find_entry(entries, 'sce_sys/keystone')
    if not keystone or len(keystone) != encsave.KEYSTONE_SIZE:
        raise JbPs5Error('enc_no_keystone', 'Bundle is missing the 96-byte sce_sys/keystone')

    _, raw_save = _find_entry(entries, inner_file)
    if raw_save is None:
        raise JbPs5Error('jb_missing_save_file', 'Bundle does not contain %s' % inner_file)

    tag_ok = True
    if raw_save[:4] == b'JSAV':
        jsav = raw_save
        asav_template = None
    elif raw_save[:4] == b'ASAV':
        if keys is None:
            raise JbPs5Error('xbox_keys_missing', 'GTA VI save key file (keys.json) is required to unlock ASAV save data')
        try:
            jsav, _ = xboxsave.decode(raw_save, keys, check_tag=True)
        except xboxsave.XboxSaveError as e:
            if e.code != 'xbox_bad_tag':
                raise
            # Some retail PS5 builds (e.g. PPSA38500) pass header checksum, AES-CTR,
            # PKCS#7, LZ4, and full JSAV validation while using a different 32-byte trailer.
            jsav, _ = xboxsave.decode(raw_save, keys, check_tag=False)
            tag_ok = False
        asav_template = raw_save
    else:
        raise JbPs5Error('xbox_not_a_save', '%s is neither ASAV nor JSAV' % inner_file)

    account = encsave.account_of(sfo_raw)
    return {
        'inner': inner_file,
        'imageName': inner,
        'jsav': jsav,
        'asavTemplate': asav_template,
        'rawSave': raw_save,
        'sfoRaw': sfo_raw,
        'account': account,
        'tagOk': tag_ok,
    }


def build_push_zip(bundle_bytes, asav_template, inner_file, jsav, keys, account_hex=None, raw_old_save=None):
    """Build a PS5-ready upload ZIP containing the edited save without altering unrelated metadata."""
    entries = _bundle_entries(bundle_bytes)
    _, sfo_raw = _find_entry(entries, 'sce_sys/param.sfo')
    if not sfo_raw:
        raise JbPs5Error('enc_no_sfo', 'Missing sce_sys/param.sfo')
    orig_account = encsave.account_of(sfo_raw)
    target_account = encsave.checked_account(account_hex) if account_hex else orig_account
    account_changed = target_account != orig_account
    if account_changed:
        sfo_raw = encsave.with_account(sfo_raw, target_account)

    if asav_template is not None:
        if keys is None:
            raise JbPs5Error('xbox_keys_missing', 'GTA VI save key file (keys.json) is required to pack PS5 ASAV save data')
        updated_tpl, when = encsave.newer_header(asav_template)
        asav = xboxsave.encode(jsav, updated_tpl, keys, version=xboxsave.PS5)
        if inner_file == 'memory.dat':
            packed_save = xboxsave.to_ps5_autosave_file(asav, old=raw_old_save)
        else:
            packed_save = asav
    else:
        when = int(time.time())
        packed_save = jsav

    buf = io.BytesIO()
    replaced_inner = False
    replaced_sfo = False
    with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_STORED) as zf:
        for name, data in entries:
            low = name.lower()
            if low == inner_file.lower():
                zf.writestr(inner_file, packed_save)
                replaced_inner = True
            elif low == 'sce_sys/param.sfo':
                zf.writestr('sce_sys/param.sfo', sfo_raw)
                replaced_sfo = True
            else:
                zf.writestr(name, data)
        if not replaced_inner:
            zf.writestr(inner_file, packed_save)
        if not replaced_sfo:
            zf.writestr('sce_sys/param.sfo', sfo_raw)

    return buf.getvalue(), {
        'account': target_account,
        'accountChanged': account_changed,
        'time': when,
        'jsavSha256': hashlib.sha256(jsav).hexdigest(),
        'inner': inner_file,
        'packedSize': len(packed_save),
    }


def _local_ipv4_subnets():
    """Return local private /24 IPv4 networks attached to this computer (excluding loopback & link-local)."""
    nets = []
    seen = set()
    ips = []
    try:
        import psutil
        for addrs in psutil.net_if_addrs().values():
            for a in addrs:
                if a.family == socket.AF_INET and a.address:
                    ips.append(a.address)
    except Exception:
        pass
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(('192.0.2.1', 80))
            ips.append(s.getsockname()[0])
    except OSError:
        pass
    for raw in ips:
        try:
            ip = ipaddress.IPv4Address(raw)
        except ValueError:
            continue
        if ip.is_loopback or ip.is_link_local or not ip.is_private:
            continue
        net = ipaddress.IPv4Network(f'{ip}/24', strict=False)
        if str(net) not in seen:
            seen.add(str(net))
            nets.append((net, str(ip)))
    return nets[:3]


def _tcp_open(host, port, timeout=0.35):
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _probe_jb_host(host, jb_port=DEFAULT_PORT, elfldr_port=DEFAULT_ELFLDR_PORT, pldmgr_port=DEFAULT_PLDMGR_PORT):
    """Probe a single LAN IP for Vice Custom JB (:9024), Payload Manager (:8084), or elfldr (:9021)."""
    has_jb = _tcp_open(host, jb_port, timeout=0.32)
    has_pm = _tcp_open(host, pldmgr_port, timeout=0.32)
    has_elf = _tcp_open(host, elfldr_port, timeout=0.32)
    if not (has_jb or has_pm or has_elf):
        return None
    jb_ok = False
    jb_ver = None
    if has_jb:
        try:
            doc = health(host, jb_port)
            jb_ok = True
            jb_ver = doc.get('version')
        except JbPs5Error:
            pass
    pm_ok = False
    if has_pm:
        try:
            _, raw = _request('GET', _base_url(host, pldmgr_port) + '/list_payloads', timeout=1.2)
            doc = json.loads(raw.decode('utf-8', 'replace'))
            pm_ok = isinstance(doc, (list, dict))
        except (JbPs5Error, ValueError):
            pass
    if not (jb_ok or pm_ok or has_elf):
        return None
    return {
        'host': host,
        'jbReady': jb_ok,
        'jbVersion': jb_ver,
        'pldmgr': pm_ok,
        'elfldr': has_elf,
    }


def discover_jb_ps5(known_consoles=None, jb_port=DEFAULT_PORT, elfldr_port=DEFAULT_ELFLDR_PORT, pldmgr_port=DEFAULT_PLDMGR_PORT):
    """Automatically find jailbroken PS5s on the local LAN via PS5 discovery + fast parallel port probe."""
    found = {}
    for c in (known_consoles or []):
        h = str((c or {}).get('host') or '').strip()
        if h and valid_host(h):
            found[h] = {
                'host': h,
                'name': str(c.get('name') or 'PS5'),
                'firmware': str(c.get('firmware') or ''),
                'jbReady': False,
                'jbVersion': None,
                'pldmgr': False,
                'elfldr': False,
            }
    targets = []
    seen_t = set()
    for h in list(found):
        seen_t.add(h)
        targets.append(h)
    for net, self_ip in _local_ipv4_subnets():
        for ip in net.hosts():
            s = str(ip)
            if s != self_ip and s not in seen_t:
                seen_t.add(s)
                targets.append(s)

    if targets:
        with ThreadPoolExecutor(max_workers=64) as ex:
            futs = {ex.submit(_probe_jb_host, h, jb_port, elfldr_port, pldmgr_port): h for h in targets}
            for fut in as_completed(futs):
                try:
                    res = fut.result()
                except Exception:
                    continue
                if not res:
                    continue
                h = res['host']
                if h in found:
                    found[h].update(res)
                else:
                    res.setdefault('name', 'Jailbroken PS5')
                    res.setdefault('firmware', '')
                    found[h] = res

    out = list(found.values())
    out.sort(key=lambda x: (not x['jbReady'], not x['pldmgr'], not x['elfldr'], x['host']))
    return out
