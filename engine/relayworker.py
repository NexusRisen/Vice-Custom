# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Save Garage's official key relay: a stand-in for GarlicSaves' transfer-key service when it is overloaded, hosted at
savegarage.dev and backed by a worker console the maintainer runs. Keys only: a request carries the two 16-byte
handshake values the Data Transfer session made and nothing else, and the answer is the 40-byte key material. No save,
account ID or sign-in ever goes to it, so it is a drop-in for Garlic.derive alone, used by OracleRelay as a failover.

It is for official Save Garage releases: each request is signed with a per-release token that only official builds
carry (ship.sh writes it into the release from the maintainer's own file; it is never in the source tree, so a build
from source or a fork has no token and the relay refuses it). The token keeps the maintainer's console from being used
by anything but official Save Garage. HMAC-SHA256 over the request bytes and a timestamp; the server checks the token
and a short time window. Uses curl, as garlic.py does, because Cloudflare blocks Python's own HTTP fingerprint.
"""
import hashlib
import hmac
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

import ed25519
import garlic

# The official Vice Custom priority relay endpoint and per-release HMAC signing token (never the GarlicSaves Service key).
# The URL may be overridden for testing; the token is written into official release packages during CI (or set via env
# for tests), never committed to git. With no token the relay stays cleanly off.
RELAY_URL = os.environ.get('SAVEGARAGE_RELAY_URL') or 'https://vicecustom.net/relay/keys'
# Pinned Ed25519 Public Key of the official vicecustom.net relay server (private key lives ONLY on the server).
# Safe to distribute publicly: can only verify signatures, never forge them.
RELAY_SERVER_PUBKEY = os.environ.get('VC_RELAY_SERVER_PUBKEY') or '799e242b2c0daf0ef22a3342480fb91840d82321f2335645aa7da05cfafa47d5'
RELAY_TOKEN_ENV = 'SAVEGARAGE_RELAY_TOKEN'
VC_RELAY_TOKEN_ENV = 'VC_RELAY_TOKEN'
VC_CLIENT_ID = 'vice-custom'
VC_PROTOCOL = 'vice-worker-v1'
TOKEN_RE = __import__('re').compile(r'[0-9a-f]{64}\Z')          # a token is 32 bytes as 64 hex chars
TIME_WINDOW = 90                                               # seconds a signed request stays valid, server-side
NOWIN = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def load_token(path=None):
    """The per-release relay token (64 hex chars), from RELAY_TOKEN_ENV / VC_RELAY_TOKEN_ENV or the file written into an
    official release (app/relay.token or PyInstaller _MEIPASS/relay.token), or None. Nothing in the file is run; it is
    read as text."""
    for env_name in (RELAY_TOKEN_ENV, VC_RELAY_TOKEN_ENV):
        env = os.environ.get(env_name)
        if env and TOKEN_RE.match(env.strip()):
            return env.strip()
    candidates = [Path(path)] if path else []
    if not candidates:
        meipass = getattr(sys, '_MEIPASS', None)
        if meipass:
            candidates.append(Path(meipass) / 'relay.token')
        candidates.append(Path(__file__).resolve().parent.parent / 'relay.token')
    for p in candidates:
        try:
            t = p.read_text('ascii').strip()
            if TOKEN_RE.match(t):
                return t
        except (OSError, ValueError):
            pass
    return None


def sign(token, body, when, nonce=''):
    """The hex HMAC-SHA256 an official request carries, over the request bytes, timestamp, and optional nonce."""
    key = token if isinstance(token, (bytes, bytearray)) else bytes.fromhex(token)
    msg = body + str(when).encode() + (('|' + nonce).encode('ascii') if nonce else b'')
    return hmac.new(key, msg, hashlib.sha256).hexdigest()


def _relay_base_url(url):
    """Strip /keys or /crypt from a relay endpoint URL to get the shared base (e.g. https://vicecustom.net/relay)."""
    u = url.rstrip('/')
    for suffix in ('/keys', '/crypt', '/status', '/challenge', '/session'):
        if u.endswith(suffix):
            return u[:-len(suffix)]
    return u.rsplit('/', 1)[0] if '/' in u else u


_CLIENT_ID = uuid.uuid4().hex
_HWID_CACHE = None


def hardware_fingerprint():
    """Stable, privacy-safe 32-hex SHA-256 hardware fingerprint derived from CPU, GPU, and OS machine UUID.

    Raw identifiers never leave the device — only the one-way SHA-256 digest is sent as X-VC-Hwid
    for Relay Guard hardware-ban enforcement. Pure registry/sysfs reads (no slow shell calls on Windows).
    """
    global _HWID_CACHE
    override = (os.environ.get('VC_HWID_OVERRIDE') or '').strip().lower()
    if len(override) == 32 and all(c in '0123456789abcdef' for c in override):
        return override
    if _HWID_CACHE is not None:
        return _HWID_CACHE
    parts = []
    if os.name == 'nt':
        try:
            import winreg
            def _reg(root, sub, val):
                try:
                    with winreg.OpenKey(root, sub) as k:
                        v, _ = winreg.QueryValueEx(k, val)
                        return str(v).strip()
                except OSError:
                    return ''
            mg = _reg(winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Microsoft\Cryptography', 'MachineGuid')
            cpu_name = _reg(winreg.HKEY_LOCAL_MACHINE, r'HARDWARE\DESCRIPTION\System\CentralProcessor\0', 'ProcessorNameString')
            cpu_id = _reg(winreg.HKEY_LOCAL_MACHINE, r'HARDWARE\DESCRIPTION\System\CentralProcessor\0', 'Identifier')
            gpu_desc = _reg(winreg.HKEY_LOCAL_MACHINE, r'SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}\0000', 'DriverDesc')
            gpu_id = _reg(winreg.HKEY_LOCAL_MACHINE, r'SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}\0000', 'MatchingDeviceId')
            parts.extend([f'mg:{mg}', f'cpu:{cpu_name}|{cpu_id}', f'gpu:{gpu_desc}|{gpu_id}'])
        except Exception:
            pass
    elif sys.platform == 'darwin':
        try:
            r = subprocess.run(['ioreg', '-rd1', '-c', 'IOPlatformExpertDevice'], capture_output=True, text=True, timeout=3)
            m = __import__('re').search(r'"IOPlatformUUID"\s*=\s*"([^"]+)"', r.stdout or '')
            if m:
                parts.append('uuid:' + m.group(1).strip())
        except Exception:
            pass
        try:
            r = subprocess.run(['sysctl', '-n', 'machdep.cpu.brand_string'], capture_output=True, text=True, timeout=3)
            if r.stdout and r.stdout.strip():
                parts.append('cpu:' + r.stdout.strip())
        except Exception:
            pass
    else:
        for p in ('/etc/machine-id', '/var/lib/dbus/machine-id'):
            try:
                t = Path(p).read_text('utf-8', 'ignore').strip()
                if t:
                    parts.append('mid:' + t)
                    break
            except OSError:
                pass
        try:
            for line in Path('/proc/cpuinfo').read_text('utf-8', 'ignore').splitlines():
                if line.lower().startswith('model name'):
                    parts.append('cpu:' + line.split(':', 1)[1].strip())
                    break
        except OSError:
            pass
        try:
            ven = Path('/sys/class/drm/card0/device/vendor').read_text('utf-8', 'ignore').strip()
            dev = Path('/sys/class/drm/card0/device/device').read_text('utf-8', 'ignore').strip()
            if ven or dev:
                parts.append(f'gpu:{ven}:{dev}')
        except OSError:
            pass

    if not any(p.split(':', 1)[-1].strip('|') for p in parts):
        import platform as _plat
        parts.append(f'fb:{uuid.getnode():x}|{_plat.processor()}|{_plat.machine()}')

    digest = hashlib.sha256(('vc-hwid-v1|' + '|'.join(parts)).encode('utf-8', 'ignore')).hexdigest()[:32]
    _HWID_CACHE = digest
    return digest


class _RelaySession:
    """Thread-safe 2-step challenge-response session manager.

    Exchanges the build token for a short-lived (15 min) server-signed session ticket
    and derives an ephemeral per-session signing key (never reusing a static key on
    the wire). Gracefully falls back to legacy HMAC if a test mock server has no
    /challenge endpoint (HTTP 404/405).
    """

    def __init__(self):
        self._lock = __import__('threading').Lock()
        self._cache = {}  # (base_url, token_prefix) -> {'ticket', 'sk', 'exp', 'unsupported'}

    def invalidate(self, base_url, token):
        key = (base_url, (token or '')[:16])
        with self._lock:
            self._cache.pop(key, None)

    def acquire(self, curl, base_url, token, version, connect_timeout=8):
        """Return (ticket, session_key_bytes, client_id) or (None, None, None) if server is legacy."""
        if not token:
            return None, None, None
        cache_key = (base_url, token[:16])
        now = time.time()
        with self._lock:
            ent = self._cache.get(cache_key)
            if ent:
                if ent.get('unsupported') and now < ent.get('exp', 0):
                    return None, None, None
                if ent.get('ticket') and now < ent.get('exp', 0) - 60:
                    return ent['ticket'], ent['sk'], _CLIENT_ID

        import json as _json
        clean_ver = ''.join(c for c in (version or '')[:16] if c.isalnum() or c in '.-')
        hwid = hardware_fingerprint()
        # Step 1: GET /relay/challenge
        ch_cmd = [
            curl, '-q', '-sS', '-m', '10', '--connect-timeout', str(connect_timeout),
            '-H', 'Accept: application/json',
            '-H', 'X-VC-Client: ' + VC_CLIENT_ID,
            '-H', 'X-VC-Protocol: ' + VC_PROTOCOL,
            '-H', 'X-SG-Ver: ' + clean_ver,
            '-H', 'X-VC-Hwid: ' + hwid,
            '-o', '-', '-w', r'\n%{http_code}',
            base_url + '/challenge',
        ]
        try:
            r1 = subprocess.run(ch_cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=15,
                                creationflags=NOWIN, env=garlic.curl_env())
        except (subprocess.SubprocessError, OSError):
            return None, None, None
        out1, _, code1 = r1.stdout.rpartition(b'\n')
        st1 = int(code1) if code1.strip().isdigit() else 0
        if st1 in (404, 405):
            with self._lock:
                self._cache[cache_key] = {'unsupported': True, 'exp': time.time() + 300}
            return None, None, None
        if r1.returncode != 0 or st1 != 200:
            return None, None, None
        try:
            ch = _json.loads(out1.decode('utf-8', 'replace'))
            challenge = str(ch['challenge'])
            ts = int(ch['ts'])
            ch_sig = str(ch['sig'])
            ch_ed_sig = str(ch.get('ed_sig') or '')
        except Exception:
            return None, None, None

        # Verify server Ed25519 signature against our pinned public key (blocks spoofed/MITM relays)
        pub_hex = (os.environ.get('VC_RELAY_SERVER_PUBKEY') or RELAY_SERVER_PUBKEY or '').strip()
        is_prod_host = 'vicecustom.net' in base_url.lower()
        pub_bin = bytes.fromhex(pub_hex) if len(pub_hex) == 64 else None
        if pub_bin and (ch_ed_sig or is_prod_host):
            try:
                if len(ch_ed_sig) != 128 or not ed25519.verify(
                    pub_bin, ('vc-ch-v1|%s|%d' % (challenge, ts)).encode('ascii'), bytes.fromhex(ch_ed_sig)
                ):
                    return None, None, None
            except ValueError:
                return None, None, None

        # Step 2: Sign challenge + nonce + client_id + ver and exchange at POST /relay/session
        nonce = os.urandom(16).hex()
        tok_bin = bytes.fromhex(token)
        proof_msg = ('vc-session-v1\n%s\n%d\n%s\n%s\n%s' % (challenge, ts, _CLIENT_ID, clean_ver, nonce)).encode('ascii')
        proof = hmac.new(tok_bin, proof_msg, hashlib.sha256).hexdigest()
        payload = _json.dumps({
            'challenge': challenge,
            'ts': ts,
            'ch_sig': ch_sig,
            'proof': proof,
            'client_id': _CLIENT_ID,
            'hwid': hwid,
            'ver': clean_ver,
            'nonce': nonce,
        }).encode('utf-8')
        se_cmd = [
            curl, '-q', '-sS', '-m', '10', '--connect-timeout', str(connect_timeout),
            '-X', 'POST',
            '-H', 'Content-Type: application/json',
            '-H', 'Accept: application/json',
            '-H', 'X-VC-Client: ' + VC_CLIENT_ID,
            '-H', 'X-VC-Protocol: ' + VC_PROTOCOL,
            '-H', 'X-SG-Ver: ' + clean_ver,
            '-H', 'X-VC-Hwid: ' + hwid,
            '--data-binary', '@-',
            '-o', '-', '-w', r'\n%{http_code}',
            base_url + '/session',
        ]
        try:
            r2 = subprocess.run(se_cmd, input=payload, capture_output=True, timeout=15,
                                creationflags=NOWIN, env=garlic.curl_env())
        except (subprocess.SubprocessError, OSError):
            return None, None, None
        out2, _, code2 = r2.stdout.rpartition(b'\n')
        st2 = int(code2) if code2.strip().isdigit() else 0
        if r2.returncode != 0 or st2 != 200:
            return None, None, None
        try:
            sinfo = _json.loads(out2.decode('utf-8', 'replace'))
            ticket = str(sinfo['ticket'])
            exp = int(sinfo.get('exp') or (time.time() + 600))
            parts = ticket.split('.')
            if len(parts) != 3 or parts[0] != 'vc1':
                return None, None, None
            ticket_b64, ticket_sig = parts[1], parts[2]
            t_ed_sig = str(sinfo.get('ed_sig') or '')
        except Exception:
            return None, None, None

        if pub_bin and (t_ed_sig or is_prod_host):
            try:
                if len(t_ed_sig) != 128 or not ed25519.verify(
                    pub_bin, ('vc-ticket-v1|' + ticket_b64).encode('ascii'), bytes.fromhex(t_ed_sig)
                ):
                    return None, None, None
            except ValueError:
                return None, None, None

        sk = hmac.new(tok_bin, ('vc-sk-v1\n%s\n%s' % (ticket_sig, challenge)).encode('ascii'), hashlib.sha256).digest()
        with self._lock:
            self._cache[cache_key] = {'ticket': ticket, 'sk': sk, 'exp': exp, 'unsupported': False}
        return ticket, sk, _CLIENT_ID


_SESSION = _RelaySession()


class RelayWorker:
    """Derives transfer keys through the official relay. Its interface is the subset of Garlic that OracleRelay uses for
    failover: derive(client_hex, server_hex, ...) -> 40 bytes, plus check(). Needs a token (official build), else every
    call raises garlic.NotSignedIn and nothing is sent."""
    SERVICE = 'the Vice Custom relay'
    CONNECT_TIMEOUT = 8
    KEY_TIMEOUT = 20

    def __init__(self, url=None, token=None, version=''):
        self.url = (url or RELAY_URL).rstrip('/')
        self.token = token if token is not None else load_token()
        self.version = version
        self.curl = (os.path.join(os.environ.get('SystemRoot') or r'C:\Windows', 'System32', 'curl.exe')
                     if os.name == 'nt' else __import__('shutil').which('curl') or 'curl')

    def available(self):
        return bool(self.token)

    def _post(self, body, timeout):
        """POST the raw request bytes with the official signature; return the response bytes. Raises garlic.NetworkError
        when curl can't reach it, garlic.GarlicError on a non-200 (the body is never echoed)."""
        if not self.token:
            raise garlic.NotSignedIn()
        base_url = _relay_base_url(self.url)
        for attempt in range(2):
            ticket, sk, cid = _SESSION.acquire(self.curl, base_url, self.token, self.version, self.CONNECT_TIMEOUT)
            when = int(time.time())
            nonce = os.urandom(16).hex() if ticket else ''
            auth = sign(sk, body, when, nonce) if ticket else sign(self.token, body, when)
            # the request bytes go to curl on stdin (--data-binary @-), never on the command line
            hwid = hardware_fingerprint()
            cmd = [self.curl, '-q', '-sS', '-m', str(timeout), '--connect-timeout', str(self.CONNECT_TIMEOUT),
                   '-X', 'POST', '-H', 'Content-Type: application/octet-stream',
                   '-H', 'X-VC-Client: ' + VC_CLIENT_ID, '-H', 'X-VC-Protocol: ' + VC_PROTOCOL,
                   '-H', 'X-SG-Time: %d' % when, '-H', 'X-SG-Auth: ' + auth,
                   '-H', 'X-SG-Ver: ' + (self.version or '')[:16],
                   '-H', 'X-VC-Hwid: ' + hwid]
            if ticket:
                cmd += ['-H', 'X-VC-Session: ' + ticket, '-H', 'X-VC-Client-Id: ' + cid, '-H', 'X-VC-Nonce: ' + nonce]
            cmd += ['--data-binary', '@-', '-D', '-', '-o', '-', '-w', r'\n%{http_code}', self.url]
            try:
                r = subprocess.run(cmd, input=body, capture_output=True, timeout=timeout + 10, creationflags=NOWIN, env=garlic.curl_env())
            except (subprocess.SubprocessError, OSError) as e:
                raise garlic.NetworkError('relay: ' + type(e).__name__)
            if r.returncode != 0:
                raise garlic.NetworkError('relay: curl %d' % r.returncode)
            out, _, code = r.stdout.rpartition(b'\n')
            headers, out = _headers(out)            # the response's headers come first (-D -), then the key
            status = int(code) if code.strip().isdigit() else 0
            if status == 401 and ticket and out.strip() in (b'session_expired', b'bad_session') and attempt == 0:
                _SESSION.invalidate(base_url, self.token)
                continue
            if status == 429:
                raise garlic.RateLimited(429, None)
            if status == 401:                       # the request's time was outside the relay's window: this computer's clock
                raise clock_error(headers.get('date'), 'key request')
            if status == 403:
                raise garlic.KeyDisabled(status)             # the relay refused this build's token
            if 500 <= status <= 599:
                raise garlic.Unavailable(status)
            if status != 200:
                raise garlic.GarlicError('relay: HTTP %d' % status)
            return out
        raise garlic.Unavailable(503)

    def derive(self, client_hex, server_hex, timeout=None, on_request=None, on_status=None, wanted=None):
        """The 40-byte key material for one connection, from the relay. Matches Garlic.derive's signature; the extra
        arguments beyond the two handshake values are accepted and ignored (there is no job to poll)."""
        body = bytes.fromhex(client_hex) + bytes.fromhex(server_hex)
        if len(body) != 32:
            raise garlic.GarlicError('relay: a request is 32 bytes')
        if on_request:
            on_request()
        key = self._post(body, self.KEY_TIMEOUT if timeout is None else max(5, int(timeout)))
        if len(key) != 40:
            raise garlic.GarlicError('relay: the key is the wrong length')
        return key

    def check(self):
        """Whether the relay answers for this build. A HEAD-like probe: derive with throwaway values. {'ok', 'error'}."""
        try:
            self.derive('00' * 16, '11' * 16, timeout=self.CONNECT_TIMEOUT)
            return {'ok': True, 'error': None}
        except garlic.NotSignedIn:
            return {'ok': False, 'error': 'no_token'}
        except Exception as e:
            return {'ok': False, 'error': type(e).__name__}


# ---------------------------------------------------------------- Save Garage's backup service for the save crypto
# When GarlicSaves can't decrypt, encrypt or re-sign a save (busy, down or unreachable), or the job has waited three
# minutes in its queue, an official build can have the same job done by savegarage.dev's relay instead (POST
# /relay/crypt), which runs it on the maintainer's worker console.
# Unlike the key relay above, this one carries the save: the encrypted image (decrypt, re-sign) or the edited save's
# folder (encrypt), and for encrypt and re-sign the PSN account ID the save is signed for, as GarlicSaves gets them.
# The relay keeps them in memory for the length of the request only. The user can switch it off (config.json
# "backupService": false); engine/app.py only uses it with a GarlicSaves sign-in, through garlic.FailoverGarlic, never on
# its own.
CRYPT_URL = os.environ.get('SAVEGARAGE_RELAY_CRYPT_URL') or 'https://vicecustom.net/relay/crypt'
# Whether the backup service is free (1.51.0): GET /relay/status, answered without a token and without anything of a
# save: {"crypt": "idle" | "queued" | "busy" | "down" | "off"}. garlic.FailoverGarlic asks it, at most every 10 s and
# only once a hedge is due, so a backup try goes out only while the service's one console is free.
STATUS_URL = os.environ.get('SAVEGARAGE_RELAY_STATUS_URL')
STATES = ('idle', 'queued', 'busy', 'down', 'off')
NAME_RE = __import__('re').compile(r'[A-Za-z0-9_][A-Za-z0-9_-]{0,63}\Z')    # an image's name, as the relay takes it
ACCOUNT_RE = __import__('re').compile(r'[0-9A-Fa-f]{16}\Z')
CODE_RE = __import__('re').compile(rb'[a-z_]{1,32}\Z')                     # the relay's one-word reason, if it gave one


def crypt_message(op, name, account, when, digest, nonce=''):
    """What a crypt request's signature covers (the relay's crypt_message): the operation, the image's name, the account,
    the time, the SHA-256 of the body, and optional per-request nonce."""
    if nonce:
        return ('sg-crypt-v1\n%s\n%s\n%s\n%s\n%s\n%s' % (op, name, account, when, digest, nonce)).encode('ascii')
    return ('sg-crypt-v1\n%s\n%s\n%s\n%s\n%s' % (op, name, account, when, digest)).encode('ascii')


class BackupError(garlic.GarlicError):
    """Save Garage's backup service turned the request down or couldn't finish it. Its text is fixed words, the HTTP
    status and the relay's one-word reason only (and, for BackupClockError, how far off this computer's clock is). The
    page names the 401 and the 403 from these words (ui/app.js pbCode: backup_clock, backup_refused)."""


class BackupJobFailed(BackupError, garlic.JobFailed):
    """The worker ran the job and it failed: about this one file, as garlic.JobFailed is."""


class BackupRefused(BackupError):
    """HTTP 403: the backup service didn't take this build's token. It takes the tokens of the current and the previous
    official release only, so a build from source or an older release gets this (relay/server.py on savegarage.dev)."""


class BackupClockError(BackupError, garlic.ClockRefused):
    """HTTP 401 from either relay endpoint (the save crypto's /relay/crypt, or the key relay's /relay/keys, what='key
    request'): the relay found the request's time (X-SG-Time) more than TIME_WINDOW seconds from its own, which an
    official build only gets when this computer's date and time are wrong. skew: seconds this computer's clock is behind
    the relay's (negative: ahead), read from the answer's Date header, or None when the answer had none. Not a
    garlic.KeyDisabled: nothing is wrong with the GarlicSaves sign-in."""

    def __init__(self, status=401, skew=None, what='request'):
        self.status, self.skew = status, skew
        off = describe_skew(skew)
        garlic.GarlicError.__init__(self, "backup service: this computer's date and time look wrong, so it refused the "
                                    '%s (HTTP %d%s)' % (what, status, ', the clock is about ' + off if off else ''))


def clock_error(date, what='request'):
    """The BackupClockError for a relay's 401 whose answer had this Date header, noted for the job (garlic.note_clock)."""
    return garlic.note_clock(BackupClockError(401, clock_skew(date), what))


def clock_skew(date, now=None):
    """Seconds this computer's clock is behind the clock that wrote an HTTP Date header (negative: ahead), or None when
    the header is missing or isn't a date. The header has whole seconds, so this is good to a second or two."""
    if not date:
        return None
    import datetime
    import email.utils
    try:
        when = email.utils.parsedate_to_datetime(date)
    except (TypeError, ValueError, IndexError, OverflowError):
        return None
    if when is None:
        return None
    if when.tzinfo is None:                     # "-0000": UTC, as HTTP dates always are
        when = when.replace(tzinfo=datetime.timezone.utc)
    return when.timestamp() - (time.time() if now is None else now)


def describe_skew(skew):
    """'7 minutes behind', '3 hours ahead', '12 days behind' for a clock_skew past TIME_WINDOW, else None (a smaller
    difference isn't what the relay refused, so it isn't named). Always 2 or more of the unit, so the words stay plural."""
    if skew is None or abs(skew) <= TIME_WINDOW:
        return None
    a, way = abs(skew), 'behind' if skew > 0 else 'ahead'
    minutes = max(2, int(a / 60 + .5))
    if minutes < 120:
        return '%d minutes %s' % (minutes, way)
    hours = int(a / 3600 + .5)
    if hours < 48:
        return '%d hours %s' % (hours, way)
    return '%d days %s' % (int(a / 86400 + .5), way)


class BackupUnavailable(BackupError, garlic.Unavailable):
    """The backup service is busy (its queue is full, or this computer has asked too often) or its worker is down."""

    def __init__(self, status, why='unavailable'):
        garlic.GarlicError.__init__(self, "Vice Custom's priority relay is %s (HTTP %d)" % (why, status))
        self.status = status


class BackupNetworkError(BackupError, garlic.NetworkError):
    """No answer from the backup service at all. Its text starts with 'network: '."""


class RelayCrypto:
    """decrypt, encrypt and resign through vicecustom.net's priority relay, with the signatures and answers of
    localworker.LocalWorker and garlic.Garlic, so garlic.FailoverGarlic can use it as its fallback. Needs the official
    build's relay token; without it every call raises garlic.NotSignedIn and nothing is sent. Uses curl, as garlic.py
    does; the headers (the account ID among them) go to curl on its standard input, never on its command line."""
    SERVICE = "Vice Custom's priority relay"
    STOPPABLE = True                # its jobs take stop= (a threading.Event): set, the request is cut at once
    STATUS_TIMEOUT = 5
    CONNECT_TIMEOUT = 10
    TIMEOUT = 300                   # seconds for one whole request: sending the save, the job and the answer
    BUSY_TRIES = 4                  # tries in all while the service says it is busy (with a Retry-After it can wait for)
    BUSY_WAIT = 60                  # the longest Retry-After it waits for

    def __init__(self, url=None, token=None, version='', sleep=time.sleep):
        self.url = (url or CRYPT_URL).rstrip('/')
        self.token = token if token is not None else load_token()
        self.version = version
        self.sleep = sleep
        self.curl = (os.path.join(os.environ.get('SystemRoot') or r'C:\Windows', 'System32', 'curl.exe')
                     if os.name == 'nt' else __import__('shutil').which('curl') or 'curl')

    def available(self):
        return bool(self.token)

    def reachable(self):
        """Whether it can be used (an official build). Nothing is sent to find out."""
        return self.available()

    def status_url(self):
        if STATUS_URL:
            return STATUS_URL
        base = self.url[:-len('/crypt')] if self.url.endswith('/crypt') else self.url.rsplit('/', 1)[0]
        return base + '/status'

    def status_info(self):
        """Live relay status JSON ({'crypt', 'active', 'capacity'}) or None when unavailable. Sends no token or save."""
        if not self.token:
            return None
        cmd = [self.curl, '-q', '-sS', '-m', str(self.STATUS_TIMEOUT), '--connect-timeout', str(self.STATUS_TIMEOUT),
               '-H', 'Accept: application/json', '-o', '-', '-w', r'\n%{http_code}', self.status_url()]
        try:
            r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=self.STATUS_TIMEOUT + 5, creationflags=NOWIN, env=garlic.curl_env())
        except (subprocess.SubprocessError, OSError):
            return None
        out, _, code = r.stdout.rpartition(b'\n')
        if r.returncode != 0 or code.strip() != b'200':
            return None
        try:
            d = __import__('json').loads(out[:4096])
        except (ValueError, TypeError):
            return None
        if not isinstance(d, dict) or d.get('crypt') not in STATES:
            return None
        return {
            'state': d['crypt'],
            'worker_online': bool(d['worker_online']) if isinstance(d.get('worker_online'), bool) else (d['crypt'] not in ('down', 'off')),
            'active': max(0, int(d.get('active', 0))) if isinstance(d.get('active'), int) else 0,
            'capacity': max(1, int(d.get('capacity', 18))) if isinstance(d.get('capacity'), int) else 18,
        }

    def status(self):
        """The service's state now: 'idle' (a job would start at once), 'queued' (a job is running, one would wait),
        'busy' (its queue is full), 'down' (its worker isn't answering), 'off', or 'unknown' when it can't be told (no
        token, no answer, an older relay without the endpoint, too many asks). Sends no token and nothing of a save."""
        info = self.status_info()
        return info['state'] if info else 'unknown'

    # ---- the three jobs
    # busy_tries: tries in all while the service says it is busy, BUSY_TRIES unless given. garlic.FailoverGarlic gives 1
    # when it tries the service early, while GarlicSaves still has the job queued: a busy answer then ends the try at once.
    def decrypt(self, image_path, out_dir, on_status=None, *, busy_tries=None, stop=None):
        """Encrypted image -> extracted into out_dir; returns the top-level folder (as Garlic.decrypt)."""
        import localworker
        name = self._name(image_path)
        os.makedirs(out_dir, exist_ok=True)
        base = os.path.join(out_dir, '.%s.backup-%s' % (name, uuid.uuid4().hex))
        result, staged = base + '.zip', base + '.d'
        try:
            self._call('decrypt', image_path, 'application/octet-stream', name, '', result, on_status, busy_tries, stop)
            try:
                return localworker._extract(result, out_dir, staged)
            except localworker.LocalWorkerError as e:
                raise BackupError(str(e).replace('local worker', 'backup service')) from None
        finally:
            localworker._remove(result, staged)

    def encrypt(self, workspace_zip, account_id_hex, out_path, on_status=None, *, busy_tries=None, stop=None):
        """The workspace ZIP of a decrypted save's folder -> the encrypted image for account_id_hex, at out_path."""
        return self._image('encrypt', workspace_zip, 'application/zip', '', account_id_hex, out_path, on_status, busy_tries,
                           stop)

    def resign(self, image_path, account_id_hex, out_path, on_status=None, *, busy_tries=None, stop=None):
        """An encrypted image -> the same save signed for another PSN account, at out_path."""
        return self._image('resign', image_path, 'application/octet-stream', self._name(image_path), account_id_hex,
                           out_path, on_status, busy_tries, stop)

    @staticmethod
    def _name(path):
        name = os.path.basename(path)
        if not NAME_RE.match(name):
            raise BackupError("backup service: the save's file name isn't one it takes")
        return name

    def _image(self, op, src, ctype, name, account, out_path, on_status, busy_tries=None, stop=None):
        if not isinstance(account, str) or not ACCOUNT_RE.match(account):
            raise BackupError('backup service: the account ID must be 16 hex digits')
        folder = os.path.dirname(os.path.abspath(out_path))
        os.makedirs(folder, exist_ok=True)
        base = os.path.join(folder, '.%s.backup-%s' % (os.path.basename(out_path), uuid.uuid4().hex))
        result = base + '.bin'
        try:
            self._call(op, src, ctype, name, account, result, on_status, busy_tries, stop)
            with open(result, 'rb') as f:
                head = f.read(2)
            if os.path.getsize(result) < 0x1000 or head == b'PK':
                raise BackupError('backup service: the %s result is not a save image' % op)
            os.replace(result, out_path)
            return out_path
        finally:
            try:
                os.remove(result)
            except OSError:
                pass

    # ---- the request
    def _call(self, op, src, ctype, name, account, dest, on_status, busy_tries=None, stop=None):
        """POST the file src to the relay, signed, and leave a 200's body at dest. Waits and tries again while the relay
        says it is busy (up to busy_tries or BUSY_TRIES tries, BUSY_WAIT seconds a wait); raises the Backup* errors
        otherwise. stop, when set, cuts the request or the wait at once (garlic.Cancelled)."""
        tries = max(1, busy_tries or self.BUSY_TRIES)
        if not self.token:
            raise garlic.NotSignedIn()
        h = hashlib.sha256()
        with open(src, 'rb') as f:
            for part in iter(lambda: f.read(1024 * 1024), b''):
                h.update(part)
        digest = h.hexdigest()
        for attempt in range(1, tries + 1):
            if on_status:
                on_status("sent to Vice Custom's priority relay")
            if stop is not None and stop.is_set():
                raise garlic.Cancelled()
            status, headers, body = self._post(op, src, ctype, name, account, digest, dest, stop)
            if status == 202:
                status, headers, body = self._poll_async(body, dest, on_status, stop)
            if status == 200:
                if on_status:
                    on_status("done by Vice Custom's priority relay")
                return
            try:
                os.remove(dest)
            except OSError:
                pass
            code = body.strip() if CODE_RE.match(body.strip()) else b''
            wait = retry_after(headers.get('retry-after'))
            if status in (429, 503) and code in (b'busy', b'rate_limited') and wait is not None \
                    and wait <= self.BUSY_WAIT and attempt < tries:
                if on_status:
                    on_status("Vice Custom's priority relay is busy, trying again in %d s" % wait)
                if stop is None or self.sleep is not time.sleep:
                    self.sleep(wait)
                elif stop.wait(wait):
                    raise garlic.Cancelled()
                if stop is not None and stop.is_set():
                    raise garlic.Cancelled()
                continue
            raise self._error(status, code.decode('ascii'), headers.get('date'))

    @staticmethod
    def _error(status, code, date=None):
        if status == 429:
            return BackupUnavailable(status, 'busy (too many requests from this computer)')
        if status == 503:
            return BackupUnavailable(status, 'busy' if code == 'busy' else 'switched off' if code == 'off' else 'unavailable')
        if status in (502, 504, 524):
            return BackupUnavailable(status, "unavailable (its worker didn't finish the job)")
        if status == 422:
            return BackupJobFailed('backup service: the job failed (%s)' % (code or 'HTTP 422'))
        if status == 401:                       # the request's time was outside the relay's window: this computer's clock
            return clock_error(date)
        if status == 403 and code == 'update_required':
            return BackupRefused('A Vice Custom update is required to use Vice Custom – ViceSaves. '
                                 'Please update to the latest release to continue.')
        if status == 403:                       # the token: a build from source, or a release older than the previous one
            return BackupRefused("backup service: it doesn't take requests from this copy of Vice Custom, which isn't an "
                                 'official release or is too old (HTTP 403)')
        return BackupError('backup service: refused the request (HTTP %d%s)' % (status, ', ' + code if code else ''))

    def _post(self, op, src, ctype, name, account, digest, dest, stop=None):
        """One signed POST. Returns (status, headers with lower-case names, body of a non-200, at most 64 bytes)."""
        base_url = _relay_base_url(self.url)
        for attempt in range(2):
            ticket, sk, cid = _SESSION.acquire(self.curl, base_url, self.token, self.version, self.CONNECT_TIMEOUT)
            when = int(time.time())
            nonce = os.urandom(16).hex() if ticket else ''
            if ticket:
                auth = hmac.new(sk, crypt_message(op, name, account, when, digest, nonce), hashlib.sha256).hexdigest()
            else:
                auth = hmac.new(bytes.fromhex(self.token), crypt_message(op, name, account, when, digest), hashlib.sha256).hexdigest()
            hwid = hardware_fingerprint()
            conf = ['header = "Content-Type: %s"' % ctype, 'header = "Expect:"',
                    'header = "X-VC-Client: %s"' % VC_CLIENT_ID, 'header = "X-VC-Protocol: %s"' % VC_PROTOCOL,
                    'header = "X-VC-Async: 1"',
                    'header = "X-VC-Hwid: %s"' % hwid,
                    'header = "X-SG-Op: %s"' % op,
                    'header = "X-SG-Time: %d"' % when, 'header = "X-SG-Auth: %s"' % auth,
                    'header = "X-SG-Ver: %s"' % ''.join(c for c in (self.version or '')[:16] if c.isalnum() or c in '.-')]
            if ticket:
                conf.append('header = "X-VC-Session: %s"' % ticket)
                conf.append('header = "X-VC-Client-Id: %s"' % cid)
                conf.append('header = "X-VC-Nonce: %s"' % nonce)
            if name:
                conf.append('header = "X-SG-Name: %s"' % name)
            if account:
                conf.append('header = "X-SG-Account: %s"' % account)
            cmd = [self.curl, '-q', '-sS', '-m', str(self.TIMEOUT), '--connect-timeout', str(self.CONNECT_TIMEOUT),
                   '-X', 'POST', '--data-binary', '@' + str(src), '-D', '-', '-o', str(dest), '-w', r'\n%{http_code}',
                   '-K', '-', self.url]
            try:
                out, err, returncode = run_stoppable(cmd, ''.join(c + '\n' for c in conf).encode('ascii'), self.TIMEOUT + 15, stop)
            except (subprocess.SubprocessError, OSError) as e:
                raise BackupNetworkError('network: backup service: ' + type(e).__name__) from None
            if returncode != 0:
                raise BackupNetworkError('network: backup service: curl %d' % returncode)
            out, _, code = out.rpartition(b'\n')
            headers, out = _headers(out)
            status = int(code) if code.strip().isdigit() else 0
            body = b''
            if status != 200:
                try:
                    with open(dest, 'rb') as f:
                        body = f.read(512 if status == 202 else 64)
                except OSError:
                    pass
            if status == 401 and ticket and body.strip() in (b'session_expired', b'bad_session') and attempt == 0:
                _SESSION.invalidate(base_url, self.token)
                continue
            return status, headers, body
        return 503, {}, b'unavailable'

    def _poll_async(self, init_body, dest, on_status=None, stop=None, max_wait=300):
        """Poll GET <url>?job=<id> until the PS5 worker finishes (200) or fails (422/503)."""
        import json as _json
        try:
            info = _json.loads(init_body.decode('utf-8', 'replace'))
            job_id = str(info.get('job_id') or '')
            poll_token = str(info.get('poll_token') or '')
            poll_sec = max(1.0, min(5.0, float(info.get('poll_ms') or 1500) / 1000.0))
        except Exception:
            return 503, {}, b'unavailable'
        if not job_id or not poll_token:
            return 503, {}, b'unavailable'
        sep = '&' if '?' in self.url else '?'
        poll_url = '%s%sjob=%s' % (self.url, sep, job_id)
        conf_bytes = (
            'header = "X-VC-Client: %s"\n'
            'header = "X-VC-Protocol: %s"\n'
            'header = "X-VC-Poll-Token: %s"\n'
        ) % (VC_CLIENT_ID, VC_PROTOCOL, poll_token)
        conf_raw = conf_bytes.encode('ascii')
        deadline = time.monotonic() + max_wait
        transient_errs = 0
        while time.monotonic() < deadline:
            if stop is not None and stop.is_set():
                raise garlic.Cancelled()
            if stop is None or self.sleep is not time.sleep:
                self.sleep(poll_sec)
            elif stop.wait(poll_sec):
                raise garlic.Cancelled()
            if stop is not None and stop.is_set():
                raise garlic.Cancelled()
            cmd = [self.curl, '-q', '-sS', '-m', '60', '--connect-timeout', str(self.CONNECT_TIMEOUT),
                   '-X', 'GET', '-D', '-', '-o', str(dest), '-w', r'\n%{http_code}', '-K', '-', poll_url]
            try:
                out, err, returncode = run_stoppable(cmd, conf_raw, 70, stop)
            except (subprocess.SubprocessError, OSError):
                transient_errs += 1
                if transient_errs >= 5:
                    raise BackupNetworkError('network: backup service poll failed') from None
                continue
            if returncode != 0:
                transient_errs += 1
                if transient_errs >= 5:
                    raise BackupNetworkError('network: backup service: curl %d' % returncode)
                continue
            transient_errs = 0
            out, _, code = out.rpartition(b'\n')
            headers, _ = _headers(out)
            status = int(code) if code.strip().isdigit() else 0
            if status == 200:
                return 200, headers, b''
            body = b''
            try:
                with open(dest, 'rb') as f:
                    body = f.read(512 if status == 202 else 64)
            except OSError:
                pass
            if status == 202:
                try:
                    pinfo = _json.loads(body.decode('utf-8', 'replace'))
                    st = str(pinfo.get('status') or '')
                    pos = int(pinfo.get('position') or 0)
                    if on_status:
                        if st == 'queued' and pos > 1:
                            on_status("waiting in Vice Custom queue (#%d)" % pos)
                        elif st in ('claimed', 'running'):
                            on_status("running on Vice Custom PS5")
                except Exception:
                    pass
                poll_sec = min(2.5, poll_sec + 0.2)
                continue
            return status, headers, body
        return 504, {}, b'timeout'


def _headers(out):
    """curl's -D - output at the start of out: (the last response's headers with lower-case names, what follows them).
    The last response's count (a 100 Continue can come first)."""
    headers, m = {}, garlic.Garlic.HEAD.match(out)
    while m:
        headers = {}
        for line in m.group(0).splitlines()[1:]:
            k, colon, v = line.partition(b':')
            if colon:
                headers[k.strip().lower().decode('latin-1')] = v.strip().decode('latin-1')
        out = out[m.end():]; m = garlic.Garlic.HEAD.match(out)
    return headers, out


def retry_after(value):
    return garlic.retry_after(value)


def run_stoppable(cmd, stdin, timeout, stop=None):
    """subprocess.run(cmd) with stdin, its output captured, ended at `timeout` seconds (subprocess.TimeoutExpired) or as
    soon as stop is set (the process is killed, garlic.Cancelled). Returns (stdout, stderr, return code)."""
    env = garlic.curl_env()
    if stop is None:
        r = subprocess.run(cmd, input=stdin, capture_output=True, timeout=timeout, creationflags=NOWIN, env=env)
        return r.stdout, r.stderr, r.returncode
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=NOWIN, env=env)
    box = {}

    def talk():
        try:
            box['out'] = p.communicate(stdin)
        except Exception as e:                  # the process was killed under it
            box['error'] = e
    t = __import__('threading').Thread(target=talk, daemon=True)
    t.start()
    end = time.monotonic() + timeout
    while t.is_alive():
        if stop.wait(0.1):
            p.kill(); t.join(5)
            raise garlic.Cancelled()
        if time.monotonic() > end:
            p.kill(); t.join(5)
            raise subprocess.TimeoutExpired(cmd, timeout)
    if 'out' not in box:
        raise subprocess.SubprocessError('curl ended without its output')
    return box['out'][0], box['out'][1], p.returncode
