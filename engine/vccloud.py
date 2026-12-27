# Vice Custom - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Vice Custom Cloud — zero-account encrypted PS5 save backup & restore client.

Stores only encrypted PS5 save bundles in a private server-side vault on vicecustom.net
(never pairing data, credentials, or local transfer DBs). Every request is authenticated
with Vice Custom's Ed25519-verified session ticket, ephemeral signing key, Hardware ID
(X-VC-Hwid), and one-time X-VC-Nonce.

Users need NO account: a personal Vault Key (VC-XXXX-XXXX-XXXX-XXXX) is auto-generated
on first use and saved locally; pasting that key on another PC restores all their backups.
"""
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import time
import zipfile
from pathlib import Path

import garlic
import relayworker

CLOUD_BASE = os.environ.get('VC_CLOUD_URL') or 'https://vicecustom.net/api/cloud'
RELAY_BASE = os.environ.get('VC_RELAY_BASE_URL') or relayworker._relay_base_url(relayworker.RELAY_URL)
VAULT_RE = re.compile(r'^[A-Z0-9-]{16,64}$')
BID_RE = re.compile(r'^[a-f0-9]{16,32}$')
NOWIN = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


class CloudError(Exception):
    def __init__(self, message, code='cloud_error', status=0):
        super().__init__(message)
        self.code = code
        self.status = status


def _curl():
    if os.name == 'nt':
        return os.path.join(os.environ.get('SystemRoot') or r'C:\Windows', 'System32', 'curl.exe')
    return shutil.which('curl') or 'curl'


def clean_vault_key(raw):
    k = re.sub(r'[^A-Za-z0-9-]', '', str(raw or '').strip()).upper()
    return k if VAULT_RE.match(k) else ''


def generate_vault_key():
    """Generate a readable 20-char personal Vault Key: VC-XXXX-XXXX-XXXX-XXXX."""
    h = secrets.token_hex(8).upper()
    return f'VC-{h[0:4]}-{h[4:8]}-{h[8:12]}-{h[12:16]}'


def vault_key_path(data_dir):
    return Path(data_dir) / 'cloud_vault.key'


def get_vault_key(data_dir):
    p = vault_key_path(data_dir)
    try:
        if p.is_file():
            k = clean_vault_key(p.read_text('utf-8'))
            if k:
                return k
    except OSError:
        pass
    k = generate_vault_key()
    set_vault_key(data_dir, k)
    return k


def set_vault_key(data_dir, raw_key):
    k = clean_vault_key(raw_key)
    if not k:
        raise CloudError('Vault Key must be 16–64 letters, numbers, or dashes (e.g. VC-XXXX-XXXX-XXXX-XXXX).', 'bad_vault_key', 400)
    p = vault_key_path(data_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(k + '\n', encoding='utf-8')
    try:
        os.chmod(p, 0o600)
    except OSError:
        pass
    return k


def _acquire_auth(token, version, relay_base=None):
    if not token:
        raise CloudError('Vice Custom Cloud requires an official Vice Custom release.', 'no_token', 403)
    rb = (relay_base or RELAY_BASE).rstrip('/')
    ticket, sk, cid = relayworker._SESSION.acquire(_curl(), rb, token, version or '', 8)
    if not ticket or not sk:
        raise CloudError('Could not establish a verified Ed25519 session with vicecustom.net.', 'session_failed', 503)
    return ticket, sk, cid, relayworker.hardware_fingerprint(), rb


def _common_headers(ticket, cid, hwid, version, vault_key, when, nonce, auth_hex):
    clean_ver = ''.join(c for c in (version or '')[:16] if c.isalnum() or c in '.-')
    return [
        f'header = "X-VC-Client: {relayworker.VC_CLIENT_ID}"',
        f'header = "X-VC-Protocol: {relayworker.VC_PROTOCOL}"',
        f'header = "X-SG-Ver: {clean_ver}"',
        f'header = "X-VC-Hwid: {hwid}"',
        f'header = "X-VC-Session: {ticket}"',
        f'header = "X-VC-Client-Id: {cid}"',
        f'header = "X-VC-Nonce: {nonce}"',
        f'header = "X-VC-Vault: {vault_key}"',
        f'header = "X-SG-Time: {when}"',
        f'header = "X-SG-Auth: {auth_hex}"',
    ]


def _run_curl(method, url, conf_lines, timeout=30, data_file=None, out_file=None, raw_body=None):
    tmp_body = None
    try:
        cmd = [_curl(), '-q', '-sS', '-m', str(timeout), '--connect-timeout', '10', '-X', method]
        if data_file is not None:
            cmd += ['--data-binary', '@' + str(data_file)]
        elif raw_body is not None:
            tf = tempfile.NamedTemporaryFile(delete=False, suffix='.json')
            tf.write(raw_body.encode('utf-8') if isinstance(raw_body, str) else raw_body)
            tf.close()
            tmp_body = tf.name
            cmd += ['--data-binary', '@' + tmp_body]
        if out_file is not None:
            cmd += ['-o', str(out_file)]
        else:
            cmd += ['-o', '-']
        cmd += ['-w', r'\n%{http_code}', '-K', '-', url]
        conf = ('\n'.join(conf_lines) + '\n').encode('ascii')
        try:
            r = subprocess.run(cmd, input=conf, capture_output=True, timeout=timeout + 10, creationflags=NOWIN, env=garlic.curl_env())
        except (subprocess.SubprocessError, OSError) as e:
            raise CloudError('Network error reaching Vice Custom Cloud: ' + type(e).__name__, 'network', 0)
        if r.returncode != 0:
            raise CloudError(f'Network error reaching Vice Custom Cloud (curl {r.returncode}).', 'network', 0)
        out, _, code_b = r.stdout.rpartition(b'\n')
        status = int(code_b) if code_b.strip().isdigit() else 0
        return status, out
    finally:
        if tmp_body:
            try:
                os.unlink(tmp_body)
            except OSError:
                pass


def _raise_http(status, body_bytes):
    code = body_bytes.decode('utf-8', 'replace').strip()[:48]
    if status == 404 and code == 'no_matching_vault':
        raise CloudError('No 2FA-protected vault matched that 6-digit Authenticator code.', 'no_matching_vault', 404)
    if status == 409 and code == 'multiple_matches':
        raise CloudError('Multiple vaults matched that code — add the first 4 characters of your Vault Key as a hint.', 'multiple_matches', 409)
    if status == 429:
        raise CloudError('Too many recovery attempts. Please wait a few minutes and try again.', 'rate_limited', 429)
    if status == 401 and code == 'totp_required':
        raise CloudError('Enter your 6-digit Google Authenticator code to continue.', 'totp_required', 401)
    if status == 403 and code == 'bad_totp':
        raise CloudError('Invalid 6-digit Authenticator code. Please try again.', 'bad_totp', 403)
    if status == 403 and code == 'hwid_banned':
        raise CloudError('This device is banned from Vice Custom Cloud.', 'hwid_banned', 403)
    if status == 403 and code == 'update_required':
        raise CloudError('Please update Vice Custom to the latest version to use Vice Custom Cloud.', 'update_required', 403)
    if status == 413:
        raise CloudError('This save bundle exceeds the 128 MB single-backup limit.', 'too_large', 413)
    raise CloudError(f'Vice Custom Cloud refused the request (HTTP {status}: {code or "error"}).', code or 'http_error', status)


def list_backups(data_dir, version='', token=None, cloud_base=None, relay_base=None):
    tok = token or relayworker.load_token()
    vault_key = get_vault_key(data_dir)
    base = (cloud_base or CLOUD_BASE).rstrip('/')
    for attempt in range(2):
        ticket, sk, cid, hwid, rb = _acquire_auth(tok, version, relay_base)
        when = int(time.time())
        nonce = os.urandom(16).hex()
        msg = f'vc-cloud-v1\nlist\n{vault_key}\n{when}\n{nonce}'.encode('ascii')
        auth = hmac.new(sk, msg, hashlib.sha256).hexdigest()
        conf = _common_headers(ticket, cid, hwid, version, vault_key, when, nonce, auth)
        status, out = _run_curl('GET', base + '/list', conf, timeout=20)
        if status == 401 and out.strip() in (b'session_expired', b'bad_session') and attempt == 0:
            relayworker._SESSION.invalidate(rb, tok)
            continue
        if status != 200:
            _raise_http(status, out)
        res = json.loads(out.decode('utf-8', 'replace'))
        res['vault_key'] = vault_key
        return res
    raise CloudError('Session expired.', 'session_expired', 401)


def _pack_backup_zip(folder_path, zip_path):
    """Pack encrypted PS5 save files from folder_path into zip_path (skips scratch/lock files)."""
    root = Path(folder_path)
    if not root.is_dir():
        raise CloudError('Selected backup folder does not exist.', 'bad_folder', 400)
    slots = 0
    file_count = 0
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in sorted(root.rglob('*')):
            if not p.is_file():
                continue
            rel = p.relative_to(root).as_posix()
            low = rel.lower()
            if low.endswith('.lock') or low.startswith('.tmp') or '/.tmp' in low or 'decrypted-edits' in low:
                continue
            if p.name.startswith('sdimg_'):
                slots += 1
            zf.write(p, rel)
            file_count += 1
    if file_count == 0:
        raise CloudError('No save files found in that folder to back up.', 'empty_folder', 400)
    return slots, file_count


def _upload_zip(data_dir, zpath, slots, label='', account='', title='PPSA01547', version='', token=None, cloud_base=None, relay_base=None):
    tok = token or relayworker.load_token()
    vault_key = get_vault_key(data_dir)
    base = (cloud_base or CLOUD_BASE).rstrip('/')
    h = hashlib.sha256()
    with open(zpath, 'rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    digest = h.hexdigest()

    clean_label = re.sub(r'[^\w\s.\-()/]', '', str(label or 'Save Backup'))[:80]
    clean_acct = re.sub(r'[^0-9a-fA-F]', '', str(account or ''))[:16]
    clean_title = re.sub(r'[^A-Za-z0-9]', '', str(title or 'PPSA01547')).upper()[:16]

    for attempt in range(2):
        ticket, sk, cid, hwid, rb = _acquire_auth(tok, version, relay_base)
        when = int(time.time())
        nonce = os.urandom(16).hex()
        msg = f'vc-cloud-v1\nupload\n{vault_key}\n{when}\n{digest}\n{nonce}'.encode('ascii')
        auth = hmac.new(sk, msg, hashlib.sha256).hexdigest()
        conf = _common_headers(ticket, cid, hwid, version, vault_key, when, nonce, auth) + [
            'header = "Content-Type: application/zip"',
            'header = "Expect:"',
            f'header = "X-VC-Label: {clean_label}"',
            f'header = "X-VC-Account: {clean_acct}"',
            f'header = "X-VC-Title: {clean_title}"',
            f'header = "X-VC-Slots: {slots}"',
        ]
        status, out = _run_curl('POST', base + '/upload', conf, timeout=180, data_file=zpath)
        if status == 401 and out.strip() in (b'session_expired', b'bad_session') and attempt == 0:
            relayworker._SESSION.invalidate(rb, tok)
            continue
        if status != 200:
            _raise_http(status, out)
        res = json.loads(out.decode('utf-8', 'replace'))
        res['vault_key'] = vault_key
        return res
    raise CloudError('Upload failed.', 'upload_failed', 503)


def upload_folder(data_dir, folder_path, label='', account='', title='PPSA01547', version='', token=None, cloud_base=None, relay_base=None):
    with tempfile.TemporaryDirectory() as td:
        zpath = Path(td) / 'backup.zip'
        slots, _ = _pack_backup_zip(folder_path, zpath)
        return _upload_zip(data_dir, zpath, slots, label=label or Path(folder_path).name,
                           account=account, title=title, version=version,
                           token=token, cloud_base=cloud_base, relay_base=relay_base)


def upload_file(data_dir, file_path, inner_name='', label='', account='', title='PPSA01547', version='', token=None, cloud_base=None, relay_base=None):
    """Pack a single save file (e.g. a Recent Save) into a ZIP bundle and upload to Vice Custom Cloud."""
    src = Path(file_path)
    if not src.is_file():
        raise CloudError('Selected save file does not exist.', 'bad_file', 400)
    arc_name = re.sub(r'[^A-Za-z0-9._-]', '_', str(inner_name or src.name))[:64] or 'save.bin'
    with tempfile.TemporaryDirectory() as td:
        zpath = Path(td) / 'recent_backup.zip'
        with zipfile.ZipFile(zpath, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            zf.write(src, arc_name)
        return _upload_zip(data_dir, zpath, 1, label=label or arc_name,
                           account=account, title=title, version=version,
                           token=token, cloud_base=cloud_base, relay_base=relay_base)


def download_zip_bytes(data_dir, backup_id, version='', token=None, cloud_base=None, relay_base=None, totp_code=''):
    """Download raw ZIP bytes for a cloud backup so the browser can save it directly."""
    bid = str(backup_id or '').strip().lower()
    if not BID_RE.match(bid):
        raise CloudError('Invalid backup ID.', 'bad_id', 400)
    tok = token or relayworker.load_token()
    vault_key = get_vault_key(data_dir)
    base = (cloud_base or CLOUD_BASE).rstrip('/')
    clean_totp = re.sub(r'\D', '', str(totp_code or ''))[:6]
    with tempfile.TemporaryDirectory() as td:
        zpath = Path(td) / f'{bid}.zip'
        for attempt in range(2):
            ticket, sk, cid, hwid, rb = _acquire_auth(tok, version, relay_base)
            when = int(time.time())
            nonce = os.urandom(16).hex()
            msg = f'vc-cloud-v1\ndownload\n{vault_key}\n{bid}\n{when}\n{nonce}'.encode('ascii')
            auth = hmac.new(sk, msg, hashlib.sha256).hexdigest()
            conf = _common_headers(ticket, cid, hwid, version, vault_key, when, nonce, auth)
            if clean_totp:
                conf.append(f'header = "X-VC-Totp: {clean_totp}"')
            status, _ = _run_curl('GET', f'{base}/download?id={bid}', conf, timeout=180, out_file=zpath)
            if status == 401 and zpath.is_file() and zpath.read_bytes()[:32].strip() in (b'session_expired', b'bad_session') and attempt == 0:
                relayworker._SESSION.invalidate(rb, tok)
                continue
            if status != 200:
                err_b = zpath.read_bytes()[:64] if zpath.is_file() else b''
                _raise_http(status, err_b)
            return zpath.read_bytes()
    raise CloudError('Download failed.', 'download_failed', 503)


def restore_backup(data_dir, backup_id, dest_root, version='', token=None, cloud_base=None, relay_base=None, totp_code=''):
    bid = str(backup_id or '').strip().lower()
    if not BID_RE.match(bid):
        raise CloudError('Invalid backup ID.', 'bad_id', 400)
    tok = token or relayworker.load_token()
    vault_key = get_vault_key(data_dir)
    base = (cloud_base or CLOUD_BASE).rstrip('/')
    clean_totp = re.sub(r'\D', '', str(totp_code or ''))[:6]

    with tempfile.TemporaryDirectory() as td:
        zpath = Path(td) / f'{bid}.zip'
        for attempt in range(2):
            ticket, sk, cid, hwid, rb = _acquire_auth(tok, version, relay_base)
            when = int(time.time())
            nonce = os.urandom(16).hex()
            msg = f'vc-cloud-v1\ndownload\n{vault_key}\n{bid}\n{when}\n{nonce}'.encode('ascii')
            auth = hmac.new(sk, msg, hashlib.sha256).hexdigest()
            conf = _common_headers(ticket, cid, hwid, version, vault_key, when, nonce, auth)
            if clean_totp:
                conf.append(f'header = "X-VC-Totp: {clean_totp}"')
            status, _ = _run_curl('GET', f'{base}/download?id={bid}', conf, timeout=180, out_file=zpath)
            if status == 401 and zpath.is_file() and zpath.read_bytes()[:32].strip() in (b'session_expired', b'bad_session') and attempt == 0:
                relayworker._SESSION.invalidate(rb, tok)
                continue
            if status != 200:
                err_b = zpath.read_bytes()[:64] if zpath.is_file() else b''
                _raise_http(status, err_b)
            break

        # Safe extract into a fresh timestamped folder under dest_root (never overwrites existing backups)
        dest_dir = Path(dest_root) / f'cloud_restore_{bid[:8]}_{time.strftime("%Y%m%d-%H%M%S")}'
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest_resolved = dest_dir.resolve()
        extracted = 0
        with zipfile.ZipFile(zpath, 'r') as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                target = (dest_dir / info.filename).resolve()
                if not str(target).startswith(str(dest_resolved) + os.sep):
                    raise CloudError('Unsafe path in cloud backup archive.', 'bad_archive', 400)
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info, 'r') as src, open(target, 'wb') as dst:
                    shutil.copyfileobj(src, dst)
                extracted += 1
        return {'ok': True, 'restored_dir': str(dest_dir), 'files': extracted, 'id': bid}


def delete_backup(data_dir, backup_id, version='', token=None, cloud_base=None, relay_base=None, totp_code=''):
    bid = str(backup_id or '').strip().lower()
    if not BID_RE.match(bid):
        raise CloudError('Invalid backup ID.', 'bad_id', 400)
    tok = token or relayworker.load_token()
    vault_key = get_vault_key(data_dir)
    base = (cloud_base or CLOUD_BASE).rstrip('/')
    body = json.dumps({'id': bid})
    clean_totp = re.sub(r'\D', '', str(totp_code or ''))[:6]
    for attempt in range(2):
        ticket, sk, cid, hwid, rb = _acquire_auth(tok, version, relay_base)
        when = int(time.time())
        nonce = os.urandom(16).hex()
        msg = f'vc-cloud-v1\ndelete\n{vault_key}\n{bid}\n{when}\n{nonce}'.encode('ascii')
        auth = hmac.new(sk, msg, hashlib.sha256).hexdigest()
        conf = _common_headers(ticket, cid, hwid, version, vault_key, when, nonce, auth) + [
            'header = "Content-Type: application/json"',
        ]
        if clean_totp:
            conf.append(f'header = "X-VC-Totp: {clean_totp}"')
        status, out = _run_curl('POST', base + '/delete', conf, timeout=20, raw_body=body)
        if status == 401 and out.strip() in (b'session_expired', b'bad_session') and attempt == 0:
            relayworker._SESSION.invalidate(rb, tok)
            continue
        if status != 200:
            _raise_http(status, out)
        return json.loads(out.decode('utf-8', 'replace'))
    raise CloudError('Delete failed.', 'delete_failed', 503)


def totp_action(data_dir, action, code='', version='', token=None, cloud_base=None, relay_base=None):
    act = str(action or '').strip().lower()
    if act not in ('setup', 'enable', 'disable'):
        raise CloudError('Invalid 2FA action.', 'bad_action', 400)
    tok = token or relayworker.load_token()
    vault_key = get_vault_key(data_dir)
    base = (cloud_base or CLOUD_BASE).rstrip('/')
    body = json.dumps({'action': act, 'code': re.sub(r'\D', '', str(code or ''))[:6]})
    for attempt in range(2):
        ticket, sk, cid, hwid, rb = _acquire_auth(tok, version, relay_base)
        when = int(time.time())
        nonce = os.urandom(16).hex()
        msg = f'vc-cloud-v1\ntotp\n{vault_key}\n{act}\n{when}\n{nonce}'.encode('ascii')
        auth = hmac.new(sk, msg, hashlib.sha256).hexdigest()
        conf = _common_headers(ticket, cid, hwid, version, vault_key, when, nonce, auth) + [
            'header = "Content-Type: application/json"',
        ]
        status, out = _run_curl('POST', base + '/totp', conf, timeout=20, raw_body=body)
        if status == 401 and out.strip() in (b'session_expired', b'bad_session') and attempt == 0:
            relayworker._SESSION.invalidate(rb, tok)
            continue
        if status != 200:
            _raise_http(status, out)
        return json.loads(out.decode('utf-8', 'replace'))
    raise CloudError('2FA request failed.', 'totp_failed', 503)


def recover_vault_key(data_dir, code, hint='', version='', token=None, cloud_base=None, relay_base=None):
    """Recover a lost Personal Vault Key using a live 6-digit Google Authenticator code and save it locally."""
    clean_code = re.sub(r'\D', '', str(code or ''))[:6]
    if len(clean_code) != 6:
        raise CloudError('Please enter a valid 6-digit Authenticator code.', 'bad_totp', 400)
    clean_hint = re.sub(r'[^A-Za-z0-9-]', '', str(hint or '')).upper()[:24]
    tok = token or relayworker.load_token()
    base = (cloud_base or CLOUD_BASE).rstrip('/')
    body = json.dumps({'code': clean_code, 'hint': clean_hint})
    for attempt in range(2):
        ticket, sk, cid, hwid, rb = _acquire_auth(tok, version, relay_base)
        when = int(time.time())
        nonce = os.urandom(16).hex()
        msg = f'vc-cloud-v1\nrecover\n{clean_code}\n{when}\n{nonce}'.encode('ascii')
        auth = hmac.new(sk, msg, hashlib.sha256).hexdigest()
        conf = _common_headers(ticket, cid, hwid, version, 'RECOVER-0000-0000', when, nonce, auth) + [
            'header = "Content-Type: application/json"',
        ]
        status, out = _run_curl('POST', base + '/recover', conf, timeout=20, raw_body=body)
        if status == 401 and out.strip() in (b'session_expired', b'bad_session') and attempt == 0:
            relayworker._SESSION.invalidate(rb, tok)
            continue
        if status != 200:
            _raise_http(status, out)
        res = json.loads(out.decode('utf-8', 'replace'))
        vk = set_vault_key(data_dir, res.get('vault_key', ''))
        return {'ok': True, 'vault_key': vk}
    raise CloudError('Recovery failed.', 'recover_failed', 503)
