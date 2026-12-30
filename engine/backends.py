# Vice Custom - Copyright (C) 2026 NexusRisen - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Multi-backend PS5 save-crypto & transfer-key failover (Vice Custom feature module).

Replaces reliance on a single central relay with a user-controlled, hot-reconfigurable failover chain:
  1. 'garlic'    : User's own GarlicSaves account (free OAuth device sign-in OR $5/mo Priority Donor API key).
  2. 'local'     : User's own exploited PS5 running garlic-local-worker.elf on LAN (TCP ports 9022 keys / 9023 jobs).
  3. 'secondary' : Optional secondary backup resigning provider (any GarlicSaves-compatible HTTPS or LAN HTTP server
                   URL + optional X-Worker-Key).

Any configured backend can be set as Primary, and all other enabled backends automatically act as ordered Failbacks
whenever the active backend is down, rate-limited (HTTP 429), overloaded (5xx), times out, or returns a damaged copy.
Secrets (worker/API keys) stay strictly in config.json (mode 0600) and are NEVER returned to the browser UI.
"""
import ipaddress
import json
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.parse
import uuid

import garlic
import localworker
import relayworker
import velocity

SETTING = 'backends'
MODES = ('vicecustom', 'garlic', 'velocity', 'local', 'secondary')
NOWIN = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def mask_key(k):
    """Safe display hint for a stored API/worker key (never exposes the secret)."""
    if not isinstance(k, str) or len(k) < 10:
        return ''
    return '%s…%s' % (k[:4], k[-4:])


def _is_lan_host(host):
    if not host:
        return False
    low = host.lower().strip('[]')
    if low in ('localhost',) or low.endswith('.local') or low.endswith('.lan'):
        return True
    try:
        ip = ipaddress.ip_address(low)
        return ip.is_private or ip.is_loopback or ip.is_link_local
    except ValueError:
        return False


def valid_server_url(raw):
    """Validate and normalize a secondary GarlicSaves-compatible server URL, or raise ValueError.
    Allows https:// for any host, and http:// only for localhost / private LAN addresses."""
    if raw is None or raw == '':
        return ''
    if not isinstance(raw, str) or len(raw) > 256:
        raise ValueError('Secondary server URL must be a valid address')
    s = raw.strip().rstrip('/')
    if not s:
        return ''
    if any(not 0x21 <= ord(c) <= 0x7e for c in s) or '\\' in s:
        raise ValueError('Secondary server URL contains invalid characters')
    try:
        u = urllib.parse.urlsplit(s)
    except ValueError:
        raise ValueError('Secondary server URL is not valid')
    scheme = (u.scheme or '').lower()
    host = u.hostname or ''
    if scheme not in ('https', 'http') or not host or '@' in u.netloc or u.query or u.fragment:
        raise ValueError('Secondary server URL must be https://host (or http:// on your local network) with no query')
    if scheme == 'http' and not _is_lan_host(host):
        raise ValueError('Secondary server URL must use https:// for internet servers (http:// is allowed on LAN only)')
    try:
        _ = u.port
    except ValueError:
        raise ValueError('Secondary server URL has an invalid port')
    return s


def _clean_port(val, default, name):
    if val is None or val == '':
        return default
    if isinstance(val, bool):
        raise ValueError('%s must be a port number from 1 to 65535' % name)
    try:
        p = int(val)
    except (TypeError, ValueError):
        raise ValueError('%s must be a port number from 1 to 65535' % name) from None
    if not 1 <= p <= 65535:
        raise ValueError('%s must be a port number from 1 to 65535' % name)
    return p


def _clean_label(val, default):
    if not isinstance(val, str):
        return default
    s = ''.join(c for c in val if c.isprintable()).strip()[:40]
    return s or default


def read_config(cfg):
    """Normalized backend config dict from config.json (backward compatible with legacy 'worker' key)."""
    cfg = cfg if isinstance(cfg, dict) else {}
    raw = cfg.get(SETTING) if isinstance(cfg.get(SETTING), dict) else {}
    legacy_w = cfg.get('worker') if isinstance(cfg.get('worker'), dict) else {}

    primary = raw.get('primary')
    has_vc_token = bool(relayworker.load_token())
    has_explicit_vc = isinstance(raw.get('vicecustom'), dict)
    rvc = raw.get('vicecustom') if has_explicit_vc else {}
    vc_enabled = bool(rvc.get('enabled', has_vc_token)) and has_vc_token
    try:
        vc_keys_url = valid_server_url(rvc.get('keysUrl') or relayworker.RELAY_URL) or relayworker.RELAY_URL
    except ValueError:
        vc_keys_url = relayworker.RELAY_URL
    try:
        vc_crypt_url = valid_server_url(rvc.get('cryptUrl') or relayworker.CRYPT_URL) or relayworker.CRYPT_URL
    except ValueError:
        vc_crypt_url = relayworker.CRYPT_URL
    if primary not in MODES:
        primary = 'vicecustom' if vc_enabled else 'garlic'
    elif vc_enabled and not has_explicit_vc and primary == 'garlic':
        # Auto-migrate existing users upgrading from pre-v1.1.94 configs (which saved primary='garlic'
        # before Vice Custom Server existed) so Vice Custom workers become primary with GarlicSaves as backup.
        primary = 'vicecustom'

    rloc = raw.get('local') if isinstance(raw.get('local'), dict) else {}
    if not rloc and legacy_w.get('host'):
        loc_enabled = True
        loc_host = str(legacy_w.get('host') or '').strip()
        loc_kp = legacy_w.get('keyPort', localworker.KEY_PORT)
        loc_jp = legacy_w.get('jobPort', localworker.JOB_PORT)
    else:
        loc_enabled = bool(rloc.get('enabled', False))
        loc_host = str(rloc.get('host') or '').strip()
        loc_kp = rloc.get('keyPort', localworker.KEY_PORT)
        loc_jp = rloc.get('jobPort', localworker.JOB_PORT)
    try:
        loc_kp = _clean_port(loc_kp, localworker.KEY_PORT, 'keyPort')
    except ValueError:
        loc_kp = localworker.KEY_PORT
    try:
        loc_jp = _clean_port(loc_jp, localworker.JOB_PORT, 'jobPort')
    except ValueError:
        loc_jp = localworker.JOB_PORT
    if loc_host and not localworker.valid_host(loc_host):
        loc_enabled = False

    rsec = raw.get('secondary') if isinstance(raw.get('secondary'), dict) else {}
    sec_enabled = bool(rsec.get('enabled', False))
    try:
        sec_url = valid_server_url(rsec.get('url') or '')
    except ValueError:
        sec_url, sec_enabled = '', False
    sec_key = rsec.get('apiKey') if isinstance(rsec.get('apiKey'), str) and garlic.valid_key(rsec.get('apiKey')) else ''
    sec_label = _clean_label(rsec.get('label'), 'Secondary Backup')
    if not sec_url:
        sec_enabled = False

    rvel = raw.get('velocity') if isinstance(raw.get('velocity'), dict) else {}
    vel_enabled = bool(rvel.get('enabled', True))
    try:
        vel_url = valid_server_url(rvel.get('url') or velocity.DEFAULT_BASE_URL) or velocity.DEFAULT_BASE_URL
    except ValueError:
        vel_url = velocity.DEFAULT_BASE_URL
    if os.environ.get(velocity.ENV_FAILOVER, '').strip().lower() in velocity._OFF and 'enabled' not in rvel:
        vel_enabled = False

    return {
        'primary': primary,
        'vicecustom': {
            'enabled': vc_enabled,
            'keysUrl': vc_keys_url,
            'cryptUrl': vc_crypt_url,
        },
        'velocity': {
            'enabled': vel_enabled,
            'url': vel_url,
        },
        'local': {
            'enabled': bool(loc_enabled and loc_host),
            'host': loc_host,
            'keyPort': loc_kp,
            'jobPort': loc_jp,
        },
        'secondary': {
            'enabled': bool(sec_enabled and sec_url),
            'url': sec_url,
            'apiKey': sec_key,
            'label': sec_label,
        },
    }


def merge_settings(cur, patch):
    """Validate and merge a POST /api/backend/settings payload into current backend config.
    For secondary.apiKey: omit or pass None to keep existing key, '' to clear, or a valid key to replace."""
    if not isinstance(patch, dict):
        raise ValueError('settings must be an object')
    out = {
        'primary': cur['primary'],
        'vicecustom': dict(cur.get('vicecustom') or {'enabled': False, 'keysUrl': relayworker.RELAY_URL, 'cryptUrl': relayworker.CRYPT_URL}),
        'velocity': dict(cur.get('velocity') or {'enabled': True, 'url': velocity.DEFAULT_BASE_URL}),
        'local': dict(cur['local']),
        'secondary': dict(cur['secondary']),
    }
    if 'primary' in patch:
        p = patch['primary']
        if p not in MODES:
            raise ValueError('primary must be vicecustom, garlic, velocity, local, or secondary')
        out['primary'] = p

    if 'vicecustom' in patch:
        vc = patch['vicecustom']
        if not isinstance(vc, dict):
            raise ValueError('vicecustom must be an object')
        if 'enabled' in vc:
            if not isinstance(vc['enabled'], bool):
                raise ValueError('vicecustom.enabled must be true or false')
            out['vicecustom']['enabled'] = vc['enabled'] and bool(relayworker.load_token())
        if 'keysUrl' in vc:
            u = str(vc['keysUrl'] or '').strip()
            out['vicecustom']['keysUrl'] = valid_server_url(u) if u else relayworker.RELAY_URL
        if 'cryptUrl' in vc:
            u = str(vc['cryptUrl'] or '').strip()
            out['vicecustom']['cryptUrl'] = valid_server_url(u) if u else relayworker.CRYPT_URL

    if 'velocity' in patch:
        vel = patch['velocity']
        if not isinstance(vel, dict):
            raise ValueError('velocity must be an object')
        if 'enabled' in vel:
            if not isinstance(vel['enabled'], bool):
                raise ValueError('velocity.enabled must be true or false')
            out['velocity']['enabled'] = vel['enabled']
        if 'url' in vel:
            u = str(vel['url'] or '').strip()
            out['velocity']['url'] = valid_server_url(u) if u else velocity.DEFAULT_BASE_URL

    if 'local' in patch:
        loc = patch['local']
        if not isinstance(loc, dict):
            raise ValueError('local must be an object')
        if 'enabled' in loc:
            if not isinstance(loc['enabled'], bool):
                raise ValueError('local.enabled must be true or false')
            out['local']['enabled'] = loc['enabled']
        if 'host' in loc:
            h = str(loc['host'] or '').strip()
            if h and not localworker.valid_host(h):
                raise ValueError('Local PS5 host must be a valid IP address or hostname (no http:// or port)')
            out['local']['host'] = h
        if 'keyPort' in loc:
            out['local']['keyPort'] = _clean_port(loc['keyPort'], localworker.KEY_PORT, 'keyPort')
        if 'jobPort' in loc:
            out['local']['jobPort'] = _clean_port(loc['jobPort'], localworker.JOB_PORT, 'jobPort')
        if out['local']['enabled'] and not out['local']['host']:
            raise ValueError('Enter your exploited PS5 IP address or hostname to enable the Local PS5 Worker')

    if 'secondary' in patch:
        sec = patch['secondary']
        if not isinstance(sec, dict):
            raise ValueError('secondary must be an object')
        if 'enabled' in sec:
            if not isinstance(sec['enabled'], bool):
                raise ValueError('secondary.enabled must be true or false')
            out['secondary']['enabled'] = sec['enabled']
        if 'url' in sec:
            out['secondary']['url'] = valid_server_url(sec['url'])
        if 'label' in sec:
            out['secondary']['label'] = _clean_label(sec['label'], 'Secondary Backup')
        if 'apiKey' in sec and sec['apiKey'] is not None:
            k = str(sec['apiKey']).strip()
            if k == '':
                out['secondary']['apiKey'] = ''
            elif not garlic.valid_key(k):
                raise ValueError('Secondary API key format is invalid (expected 16-512 printable characters without spaces)')
            else:
                out['secondary']['apiKey'] = k
        if out['secondary']['enabled'] and not out['secondary']['url']:
            raise ValueError('Enter a Secondary Backup Server URL before enabling it')

    # Keep primary coherent: if user picked vicecustom/velocity/local/secondary as primary while disabled, auto-validate
    if out['primary'] == 'vicecustom' and not out['vicecustom']['enabled']:
        raise ValueError('Enable Vice Custom Server (with relay token) before selecting it as Primary')
    if out['primary'] == 'velocity' and not out['velocity']['enabled']:
        raise ValueError('Enable Velocity before selecting it as Primary')
    if out['primary'] == 'local' and not (out['local']['enabled'] and out['local']['host']):
        raise ValueError('Enable and set a Local PS5 host before selecting it as Primary')
    if out['primary'] == 'secondary' and not (out['secondary']['enabled'] and out['secondary']['url']):
        raise ValueError('Enable and set a Secondary Backup URL before selecting it as Primary')

    return out


def ordered_ids(primary):
    """Failover order starting with primary."""
    base = [primary] + [m for m in MODES if m != primary]
    return base


class SecondaryProvider(garlic.Garlic):
    """GarlicSaves-compatible backup provider client supporting both X-Worker-Key and keyless LAN servers."""
    _KEYLESS = '__vc_keyless_secondary__'

    def __init__(self, server, key=None, proxy=None):
        self._has_real_key = bool(key and garlic.valid_key(key))
        super().__init__(server, key if self._has_real_key else self._KEYLESS, proxy)

    def _curl(self, args, timeout=60, key=True, data=None, stall=None):
        return super()._curl(args, timeout=timeout, key=(key and self._has_real_key), data=data, stall=stall)


class ChainKeyDeriver:
    """Ordered fallback key deriver for garlic.OracleRelay (tries each configured backup backend in order)."""

    def __init__(self, entries):
        # entries: list of (id, label, backend_obj)
        self.entries = list(entries)
        self.SERVICE = self.entries[0][1] if len(self.entries) == 1 else 'fallback key backend'

    def available(self):
        return bool(self.entries)

    def derive(self, client_hex, server_hex, timeout=None, on_request=None, on_status=None, wanted=None):
        last_err = garlic.NotSignedIn()
        for idx, (bid, label, backend) in enumerate(self.entries):
            if wanted is not None and not wanted():
                raise garlic.GarlicError('derive cancelled')
            if bid == 'vicecustom':
                vc_live = _vc_live_status(True, getattr(backend, 'url', ''))
                if vc_live.get('workerOnline') is False or vc_live.get('liveState') in ('down', 'off', 'busy'):
                    last_err = garlic.Unavailable(503)
                    continue
            try:
                self.SERVICE = label
                kw = {'on_request': on_request if idx == 0 else None, 'on_status': on_status, 'wanted': wanted}
                if timeout is not None:
                    kw['timeout'] = timeout
                return backend.derive(client_hex, server_hex, **kw)
            except garlic.Cancelled:
                raise
            except Exception as e:
                if bid == 'vicecustom' and isinstance(e, (garlic.Unavailable, garlic.RateLimited, garlic.NetworkError)):
                    surl = _vc_status_url(getattr(backend, 'url', ''))
                    if surl:
                        msg = str(e).lower()
                        is_busy = ('busy' in msg) or ('rate_limited' in msg) or isinstance(e, garlic.RateLimited)
                        with _VC_LIVE_LOCK:
                            if _VC_LIVE_CACHE['url'] in ('', surl):
                                if is_busy:
                                    _VC_LIVE_CACHE.update({'url': surl, 'ts': time.monotonic() - max(0.0, _VC_LIVE_TTL - 5.0), 'state': 'busy', 'workerOnline': True})
                                else:
                                    _VC_LIVE_CACHE.update({'url': surl, 'ts': time.monotonic(), 'state': 'down', 'workerOnline': False})
                last_err = e
        raise last_err


class ChainCrypto:
    """Ordered multi-backend failover for decrypt / encrypt / resign.

    Duck-types garlic.Garlic & garlic.FailoverGarlic so engine/app.py works identically whether there are
    1, 2, or 3 configured backends (e.g. GarlicSaves -> Local PS5 Worker -> Secondary Backup Provider).
    """
    RETRYABLE = (
        garlic.NotSignedIn,
        garlic.KeyDisabled,
        garlic.FreeQueueClosed,
        garlic.RateLimited,
        garlic.Unavailable,
        garlic.NetworkError,
        garlic.JobTimedOut,
        garlic.BadResult,
        garlic.ResultRefused,
        localworker.LocalWorkerError,
        velocity.VelocityError,
        relayworker.BackupError,
    )
    WORKER_FAILED = ('populated CoW image',)

    def __init__(self, entries, primary_garlic=None, notify=None):
        # entries: non-empty list of (id, label, backend_obj)
        self.entries = list(entries)
        self.primary = entries[0][2] if entries else primary_garlic
        self.fallback = entries[1][2] if len(entries) > 1 else None
        self._garlic = primary_garlic
        self.notify = notify
        self.failovers = {'decrypt': 0, 'encrypt': 0, 'resign': 0}
        self._lock = threading.Lock()
        self.last_used = None

    @property
    def stop(self):
        return getattr(self._garlic, 'stop', None)

    @property
    def key(self):
        return getattr(self._garlic, 'key', None)

    def _tell(self, op, phase, error, label=''):
        if self.notify is not None:
            try:
                self.notify(op, phase, error, label)
            except TypeError:
                try:
                    self.notify(op, phase, error)
                except Exception:
                    pass
            except Exception:
                pass

    def _discard(self, path):
        try:
            if os.path.isdir(path) and not os.path.islink(path):
                shutil.rmtree(path)
            elif os.path.lexists(path):
                os.remove(path)
        except OSError:
            pass

    def reachable(self):
        for _, _, b in self.entries:
            try:
                if b.reachable():
                    return True
            except Exception:
                pass
        return False

    def _run(self, op, args, kw):
        kw = dict(kw)
        check = kw.pop('check', None)
        progress = kw.pop('on_progress', None)
        at = 1 if op == 'decrypt' else 2
        name = 'out_dir' if op == 'decrypt' else 'out_path'
        args = list(args)
        if len(args) <= at:
            args += [None] * (at + 1 - len(args))
            args[at] = kw.pop(name)
        final = str(args[at])
        user_stop = self.stop

        last_err = None
        first_err = None
        for idx, (bid, label, backend) in enumerate(self.entries):
            if user_stop is not None and user_stop.is_set():
                raise garlic.Cancelled()
            # Skip GarlicSaves account when not signed in if another backend is available
            if isinstance(backend, garlic.Garlic) and bid == 'garlic' and not getattr(backend, 'key', None):
                if idx + 1 < len(self.entries):
                    if first_err is None:
                        first_err = garlic.NotSignedIn()
                    continue
            # Skip Vice Custom Server immediately when live status already reports its PS5 worker offline or busy
            if bid == 'vicecustom' and idx + 1 < len(self.entries):
                vc_live = _vc_live_status(True, getattr(backend, 'url', ''))
                if vc_live.get('workerOnline') is False or vc_live.get('liveState') in ('down', 'off', 'busy'):
                    why = 'Vice Custom worker is busy' if vc_live.get('liveState') == 'busy' else 'Vice Custom worker is offline'
                    if first_err is None:
                        first_err = relayworker.BackupError(why)
                    last_err = first_err
                    continue
            if idx > 0:
                with self._lock:
                    self.failovers[op] += 1
                self._tell(op, 'start', last_err, label)
            elif bid != 'garlic':
                self._tell(op, 'primary_start', None, label)

            tag = uuid.uuid4().hex[:10]
            if op == 'decrypt':
                priv = os.path.join(final, '.sg-%s-%s' % (bid, tag))
            else:
                folder, base = os.path.split(final)
                priv = os.path.join(folder, '.%s.sg-%s-%s' % (base, bid, tag))

            call_args = list(args)
            call_args[at] = priv
            call_kw = {}
            if 'on_status' in kw:
                call_kw['on_status'] = kw['on_status']
            if isinstance(backend, velocity.VelocityCrypt):
                if user_stop is not None:
                    call_kw['stop'] = user_stop
                if progress is not None:
                    call_kw['on_progress'] = lambda info: self._report(progress, 'velocity', info, bid != 'garlic')
            elif isinstance(backend, relayworker.RelayCrypto):
                if user_stop is not None:
                    call_kw['stop'] = user_stop
                if idx + 1 < len(self.entries):
                    call_kw['busy_tries'] = 1
                if progress is not None:
                    self._report(progress, 'backup', {'status': 'running', 'waited': 0.0}, True)
            elif progress is not None and isinstance(backend, garlic.Garlic):
                svc = 'garlic' if bid == 'garlic' else 'backup'
                call_kw['on_progress'] = lambda info, _s=svc, _b=(bid != 'garlic'): self._report(progress, _s, info, _b)
            elif progress is not None:
                self._report(progress, 'backup', {'status': 'running', 'waited': 0.0}, True)

            try:
                t0 = time.monotonic()
                val = getattr(backend, op)(*call_args, **call_kw)
                if check is not None:
                    try:
                        check(val)
                    except garlic.Cancelled:
                        raise
                    except BaseException as ce:
                        raise garlic.ResultRefused(bid, ce) from None
                try:
                    if op == 'decrypt':
                        os.makedirs(final, exist_ok=True)
                        top = os.path.basename(os.path.normpath(val))
                        dest = os.path.join(final, top)
                        if os.path.isdir(dest):
                            shutil.copytree(val, dest, dirs_exist_ok=True)
                        else:
                            os.replace(val, dest)
                        val = dest
                    else:
                        out_dir = os.path.dirname(final)
                        if out_dir:
                            os.makedirs(out_dir, exist_ok=True)
                        os.replace(val, final)
                        val = final
                finally:
                    self._discard(priv)
                self.last_used = (bid, label)
                if progress is not None and not isinstance(backend, garlic.Garlic):
                    self._report(progress, 'backup', {'status': 'done', 'waited': round(time.monotonic() - t0, 1)}, True)
                if idx > 0 or bid != 'garlic':
                    self._tell(op, 'done', None, label)
                return val
            except garlic.Cancelled:
                self._discard(priv)
                raise
            except BaseException as e:
                self._discard(priv)
                if first_err is None:
                    first_err = e
                last_err = e
                retryable = (not isinstance(e, relayworker.BackupJobFailed)) and (
                    isinstance(e, self.RETRYABLE) or (
                        isinstance(e, garlic.JobFailed) and any(t in str(e) for t in self.WORKER_FAILED)
                    )
                )
                if bid == 'vicecustom' and retryable:
                    surl = _vc_status_url(getattr(backend, 'url', ''))
                    if surl:
                        msg = str(e).lower()
                        is_busy = ('busy' in msg) or ('rate_limited' in msg) or isinstance(e, garlic.RateLimited)
                        with _VC_LIVE_LOCK:
                            if _VC_LIVE_CACHE['url'] in ('', surl):
                                if is_busy:
                                    # Keep workerOnline=True and expire busy cache after 5s so next job snaps back to Vice Custom when free
                                    _VC_LIVE_CACHE.update({'url': surl, 'ts': time.monotonic() - max(0.0, _VC_LIVE_TTL - 5.0), 'state': 'busy', 'workerOnline': True})
                                else:
                                    _VC_LIVE_CACHE.update({'url': surl, 'ts': time.monotonic(), 'state': 'down', 'workerOnline': False})
                if idx > 0:
                    self._tell(op, 'failed', e, label)
                if not retryable or idx + 1 >= len(self.entries):
                    raise (e.error if isinstance(e, garlic.ResultRefused) else e) from None
        raise first_err or garlic.NotSignedIn()

    @staticmethod
    def _report(progress, service, info, backup=False):
        try:
            progress({
                'service': service,
                'status': (info or {}).get('status'),
                'position': (info or {}).get('position'),
                'eta': (info or {}).get('eta'),
                'waited': (info or {}).get('waited'),
                'backup': backup,
            })
        except Exception:
            pass

    def decrypt(self, *args, **kw):
        return self._run('decrypt', args, kw)

    def encrypt(self, *args, **kw):
        return self._run('encrypt', args, kw)

    def resign(self, *args, **kw):
        return self._run('resign', args, kw)


def build_runtime(cfg, garlic_client, codec_keys=None, proxy='', notify=None, auth_kind=None, version=''):
    """Construct live backend objects from config.json + current Garlic client.
    Returns dict with:
      cfg          : normalized config dict
      local_worker : LocalWorker or None
      secondary    : Garlic(secondary_url, secondary_key, proxy) or None
      crypto       : ChainCrypto (or garlic_client when GarlicSaves is the only backend)
      key_primary  : primary key backend
      key_fallback : ChainKeyDeriver or None
      prefer_local : bool (True when OracleRelay should try key_fallback before garlic_client)
      chain        : [{'id', 'label', 'role', 'crypto', 'keys', 'ready', 'detail'}]
      crypto_ready : bool (whether at least one crypto backend can run jobs now)
      keys_ready   : bool (whether at least one key backend can run now)
    """
    bcfg = read_config(cfg)
    has_codec = codec_keys is not None

    vc_keys = None
    vc_crypt = None
    if bcfg.get('vicecustom', {}).get('enabled') and relayworker.load_token():
        vc_keys = relayworker.RelayWorker(url=bcfg['vicecustom']['keysUrl'], version=version)
        vc_keys.SERVICE = 'Vice Custom Server'
        vc_crypt = relayworker.RelayCrypto(url=bcfg['vicecustom']['cryptUrl'], version=version)
        vc_crypt.SERVICE = 'Vice Custom Server'

    vel = None
    if bcfg['velocity']['enabled']:
        vel = velocity.VelocityCrypt(bcfg['velocity']['url'])
        vel.SERVICE = 'Velocity (%s)' % bcfg['velocity']['url']

    lw = None
    if bcfg['local']['enabled'] and bcfg['local']['host']:
        lw = localworker.LocalWorker(
            bcfg['local']['host'],
            bcfg['local']['keyPort'],
            bcfg['local']['jobPort'],
            keys=codec_keys,
        )
        lw.SERVICE = 'your local PS5 worker (%s)' % bcfg['local']['host']

    sec = None
    if bcfg['secondary']['enabled'] and bcfg['secondary']['url']:
        sec = SecondaryProvider(bcfg['secondary']['url'], bcfg['secondary']['apiKey'] or None, proxy)
        sec.stop = garlic_client.stop
        sec.SERVICE = bcfg['secondary']['label']

    order = ordered_ids(bcfg['primary'])
    crypto_entries = []
    key_entries = []
    chain_info = []

    for bid in order:
        if bid == 'vicecustom' and vc_crypt is not None and vc_keys is not None:
            lbl = 'Vice Custom Server'
            crypto_entries.append(('vicecustom', lbl, vc_crypt))
            key_entries.append(('vicecustom', lbl, vc_keys))
            chain_info.append({
                'id': 'vicecustom',
                'label': lbl,
                'role': 'primary' if bid == bcfg['primary'] else 'fallback',
                'crypto': True,
                'keys': True,
                'ready': True,
                'detail': 'Vice Custom worker primary (GarlicSaves automatic backup)',
            })
        elif bid == 'garlic':
            has_key = bool(getattr(garlic_client, 'key', None))
            g_label = 'GarlicSaves (Priority Donor Key)' if (has_key and auth_kind == 'apikey') else 'GarlicSaves (Free Account)' if has_key else 'GarlicSaves (your account)'
            g_detail = 'Priority Donor API key active' if (has_key and auth_kind == 'apikey') else 'Free OAuth account signed in' if has_key else 'Not signed in'
            crypto_entries.append(('garlic', g_label, garlic_client))
            key_entries.append(('garlic', g_label, garlic_client))
            chain_info.append({
                'id': 'garlic',
                'label': g_label,
                'role': 'primary' if bid == bcfg['primary'] else 'fallback',
                'crypto': has_key,
                'keys': has_key,
                'ready': has_key,
                'detail': g_detail,
            })
        elif bid == 'velocity' and vel is not None:
            lbl = 'Velocity (%s)' % bcfg['velocity']['url'].replace('https://', '').replace('http://', '')
            crypto_entries.append(('velocity', lbl, vel))
            chain_info.append({
                'id': 'velocity',
                'label': lbl,
                'role': 'primary' if bid == bcfg['primary'] else 'fallback',
                'crypto': True,
                'keys': False,
                'ready': True,
                'detail': 'No sign-in needed · automatic PS5 save decrypt/encrypt' + (' (custom URL)' if bcfg['velocity']['url'] != velocity.DEFAULT_BASE_URL else ''),
            })
        elif bid == 'local' and lw is not None:
            lbl = 'Local PS5 (%s:%d)' % (bcfg['local']['host'], bcfg['local']['jobPort'])
            key_entries.append(('local', lbl, lw))
            if has_codec:
                crypto_entries.append(('local', lbl, lw))
            chain_info.append({
                'id': 'local',
                'label': lbl,
                'role': 'primary' if bid == bcfg['primary'] else 'fallback',
                'crypto': has_codec,
                'keys': True,
                'ready': True,
                'detail': 'Full PS5 crypto + keys (LAN)' if has_codec else 'Transfer keys (port %d); load GTA VI keys for offline save crypto' % bcfg['local']['keyPort'],
            })
        elif bid == 'secondary' and sec is not None:
            lbl = bcfg['secondary']['label']
            crypto_entries.append(('secondary', lbl, sec))
            key_entries.append(('secondary', lbl, sec))
            chain_info.append({
                'id': 'secondary',
                'label': lbl,
                'role': 'primary' if bid == bcfg['primary'] else 'fallback',
                'crypto': True,
                'keys': True,
                'ready': True,
                'detail': bcfg['secondary']['url'] + (' (API key set)' if bcfg['secondary']['apiKey'] else ' (no API key)'),
            })

    if len(crypto_entries) > 1 or (crypto_entries and crypto_entries[0][0] != 'garlic'):
        crypto = ChainCrypto(crypto_entries, primary_garlic=garlic_client, notify=notify)
    else:
        crypto = garlic_client

    # OracleRelay always receives garlic_client as `g`, plus optional `local` fallback deriver and `prefer_local`
    non_garlic_keys = [e for e in key_entries if e[0] != 'garlic']
    key_fallback = ChainKeyDeriver(non_garlic_keys) if non_garlic_keys else None
    prefer_local = bool(key_fallback is not None and (bcfg['primary'] != 'garlic' or not getattr(garlic_client, 'key', None)))

    crypto_ready = any(c['crypto'] and c['ready'] for c in chain_info)
    keys_ready = any(c['keys'] and c['ready'] for c in chain_info)

    return {
        'cfg': bcfg,
        'velocity': vel,
        'local_worker': lw,
        'secondary': sec,
        'crypto': crypto,
        'key_fallback': key_fallback,
        'prefer_local': prefer_local,
        'chain': chain_info,
        'crypto_ready': crypto_ready,
        'keys_ready': keys_ready,
        'has_codec_keys': has_codec,
    }


_VC_LIVE_LOCK = threading.Lock()
_VC_LIVE_CACHE = {'url': '', 'ts': 0.0, 'busy': False, 'state': None, 'workerOnline': None, 'active': 0, 'capacity': 0, 'minVersion': '', 'announcement': None}
_VC_LIVE_TTL = 10.0


def _clean_announcement(raw):
    if not isinstance(raw, dict):
        return None
    text = str(raw.get('text') or '').strip()[:600]
    if not text:
        return None
    aid = str(raw.get('id') or '').strip()[:32]
    i18n = {}
    if isinstance(raw.get('i18n'), dict):
        for k, v in raw['i18n'].items():
            if isinstance(k, str) and isinstance(v, str) and v.strip():
                i18n[k[:16]] = v.strip()[:1200]
    return {'id': aid, 'text': text, 'i18n': i18n}


def _ver_tuple(v):
    s = str(v or '').strip().lstrip('vV').split('-', 1)[0].split('+', 1)[0]
    parts = [int(p) for p in s.split('.') if p.isdigit()]
    return tuple(parts)


def _ver_lt(cur, minimum):
    a, b = _ver_tuple(cur), _ver_tuple(minimum)
    if not a or not b:
        return False
    n = max(len(a), len(b))
    return a + (0,) * (n - len(a)) < b + (0,) * (n - len(b))


def _vc_status_url(crypt_url):
    u = (crypt_url or relayworker.CRYPT_URL or '').rstrip('/')
    if not u:
        return ''
    base = u[:-len('/crypt')] if u.endswith('/crypt') else u.rsplit('/', 1)[0]
    return base + '/status'


def _vc_live_probe(status_url):
    """Background HTTP GET /relay/status (non-blocking for /api/state; 4s timeout)."""
    res = None
    try:
        cmd = [_curl_path(), '-q', '-sS', '-m', '4', '--connect-timeout', '3',
               '-H', 'Accept: application/json', '-o', '-', '-w', r'\n%{http_code}', status_url]
        r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=6,
                           creationflags=relayworker.NOWIN, env=garlic.curl_env())
        out, _, code = r.stdout.rpartition(b'\n')
        if r.returncode == 0 and code.strip() == b'200':
            d = json.loads(out[:32768])
            if isinstance(d, dict) and d.get('crypt') in relayworker.STATES:
                st = d['crypt']
                wo = bool(d['worker_online']) if isinstance(d.get('worker_online'), bool) else (st not in ('down', 'off'))
                res = {
                    'state': st,
                    'workerOnline': wo,
                    'active': max(0, int(d.get('active', 0))) if isinstance(d.get('active'), int) else 0,
                    'capacity': max(1, int(d.get('capacity', 1))) if isinstance(d.get('capacity'), int) else 1,
                    'minVersion': str(d.get('min_version') or '').strip()[:24],
                    'announcement': _clean_announcement(d.get('announcement')),
                }
    except Exception:
        pass
    with _VC_LIVE_LOCK:
        _VC_LIVE_CACHE['busy'] = False
        _VC_LIVE_CACHE['ts'] = time.monotonic()
        if res is not None:
            _VC_LIVE_CACHE.update(res)


def _vc_live_status(enabled, crypt_url):
    """Return cached live Vice Custom Server status and refresh in background every 15s."""
    if not enabled:
        return {'liveState': 'off', 'workerOnline': False, 'active': 0, 'capacity': 0, 'minVersion': '', 'announcement': None}
    surl = _vc_status_url(crypt_url)
    if not surl:
        return {'liveState': 'unknown', 'workerOnline': None, 'active': 0, 'capacity': 0, 'minVersion': '', 'announcement': None}
    now = time.monotonic()
    with _VC_LIVE_LOCK:
        if _VC_LIVE_CACHE['url'] != surl:
            _VC_LIVE_CACHE.update({'url': surl, 'ts': 0.0, 'state': None, 'workerOnline': None, 'active': 0, 'capacity': 0, 'minVersion': '', 'announcement': None})
        need = (now - _VC_LIVE_CACHE['ts']) >= _VC_LIVE_TTL and not _VC_LIVE_CACHE['busy']
        if need:
            _VC_LIVE_CACHE['busy'] = True
            threading.Thread(target=_vc_live_probe, args=(surl,), name='vc-relay-status', daemon=True).start()
        return {
            'liveState': _VC_LIVE_CACHE['state'],
            'workerOnline': _VC_LIVE_CACHE['workerOnline'],
            'active': _VC_LIVE_CACHE['active'],
            'capacity': _VC_LIVE_CACHE['capacity'],
            'minVersion': _VC_LIVE_CACHE['minVersion'],
            'announcement': _VC_LIVE_CACHE['announcement'],
        }


def public_state(runtime, signin=None, app_version=''):
    """Sanitized backend status & config for GET /api/state and GET /api/backend/settings (zero secrets)."""
    bcfg = runtime['cfg']
    vc_live = _vc_live_status(bcfg['vicecustom']['enabled'], bcfg['vicecustom']['cryptUrl'])
    min_ver = vc_live['minVersion']
    upd_req = bool(min_ver and app_version and _ver_lt(app_version, min_ver))
    return {
        'primary': bcfg['primary'],
        'hasCodecKeys': runtime['has_codec_keys'],
        'cryptoReady': runtime['crypto_ready'],
        'keysReady': runtime['keys_ready'],
        'chain': runtime['chain'],
        'vicecustom': {
            'enabled': bcfg['vicecustom']['enabled'],
            'keysUrl': bcfg['vicecustom']['keysUrl'],
            'cryptUrl': bcfg['vicecustom']['cryptUrl'],
            'liveState': vc_live['liveState'],
            'workerOnline': vc_live['workerOnline'],
            'active': vc_live['active'],
            'capacity': vc_live['capacity'],
            'minVersion': min_ver,
            'appVersion': str(app_version or ''),
            'updateRequired': upd_req,
            'announcement': vc_live['announcement'],
        },
        'velocity': {
            'enabled': bcfg['velocity']['enabled'],
            'url': bcfg['velocity']['url'],
        },
        'local': {
            'enabled': bcfg['local']['enabled'],
            'host': bcfg['local']['host'],
            'keyPort': bcfg['local']['keyPort'],
            'jobPort': bcfg['local']['jobPort'],
        },
        'secondary': {
            'enabled': bcfg['secondary']['enabled'],
            'url': bcfg['secondary']['url'],
            'label': bcfg['secondary']['label'],
            'hasKey': bool(bcfg['secondary']['apiKey']),
            'keyHint': mask_key(bcfg['secondary']['apiKey']),
        },
    }


def _curl_path():
    return (os.path.join(os.environ.get('SystemRoot') or r'C:\Windows', 'System32', 'curl.exe')
            if os.name == 'nt' else shutil.which('curl') or 'curl')


def test_http_provider(url, api_key='', proxy='', timeout=8):
    """Probe a GarlicSaves-compatible server URL (/api/v1/health then /) and return {ok, status, detail, latencyMs}."""
    url = valid_server_url(url)
    if not url:
        return {'ok': False, 'status': 0, 'detail': 'Enter a server URL first.', 'latencyMs': 0}
    curl = _curl_path()
    t0 = time.monotonic()
    last_code = 0
    for suffix in ('/api/v1/health', '/api/v1/stats', '/'):
        cmd = [curl, '-q', '-sS', '-m', str(timeout), '--connect-timeout', '5',
               '-H', 'Accept: application/json', '-o', os.devnull, '-w', '%{http_code}']
        if api_key and garlic.valid_key(api_key):
            cmd += ['-H', 'X-Worker-Key: ' + api_key]
        if proxy:
            cmd += ['-x', proxy]
        cmd.append(url + suffix)
        try:
            r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout + 3, creationflags=NOWIN)
        except (subprocess.SubprocessError, OSError) as e:
            return {'ok': False, 'status': 0, 'detail': 'Connection failed (%s)' % type(e).__name__,
                    'latencyMs': int((time.monotonic() - t0) * 1000)}
        ms = int((time.monotonic() - t0) * 1000)
        if r.returncode != 0:
            return {'ok': False, 'status': 0, 'detail': 'Could not reach server (network error %d)' % r.returncode,
                    'latencyMs': ms}
        code_txt = r.stdout.decode('ascii', 'ignore').strip()
        code = int(code_txt) if code_txt.isdigit() else 0
        last_code = code
        if 200 <= code < 400:
            return {'ok': True, 'status': code, 'detail': 'Reachable (HTTP %d, %d ms)' % (code, ms), 'latencyMs': ms}
        if code in (401, 403):
            return {'ok': False, 'status': code, 'detail': 'Server reached but refused API key (HTTP %d)' % code, 'latencyMs': ms}
        if code in (404, 405) and suffix != '/':
            continue
        return {'ok': False, 'status': code, 'detail': 'Server answered HTTP %d' % code, 'latencyMs': ms}
    return {'ok': False, 'status': last_code, 'detail': 'Server answered HTTP %d' % last_code,
            'latencyMs': int((time.monotonic() - t0) * 1000)}


def test_backend(kind, body, cfg, garlic_client, codec_keys_ok=False):
    """Live connectivity test for POST /api/backend/test."""
    bcfg = read_config(cfg)
    if kind == 'vicecustom':
        crypt_url = (body.get('cryptUrl') if isinstance(body, dict) and body.get('cryptUrl') else bcfg['vicecustom']['cryptUrl'])
        surl = _vc_status_url(crypt_url)
        if not surl:
            return {'ok': False, 'status': 0, 'detail': 'Vice Custom relay URL is not configured.', 'latencyMs': 0}
        t0 = time.monotonic()
        try:
            cmd = [_curl_path(), '-q', '-sS', '-m', '6', '--connect-timeout', '4',
                   '-H', 'Accept: application/json', '-o', '-', '-w', r'\n%{http_code}', surl]
            r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=8,
                               creationflags=relayworker.NOWIN, env=garlic.curl_env())
            ms = int((time.monotonic() - t0) * 1000)
            out, _, code_b = r.stdout.rpartition(b'\n')
            code = int(code_b.strip()) if code_b.strip().isdigit() else 0
            if r.returncode != 0 or code != 200:
                return {'ok': False, 'status': code, 'detail': 'Could not reach Vice Custom Server (HTTP %d)' % code, 'latencyMs': ms}
            d = json.loads(out[:4096])
            st = d.get('crypt') if isinstance(d, dict) else None
            wo = bool(d.get('worker_online')) if isinstance(d, dict) and isinstance(d.get('worker_online'), bool) else (st not in ('down', 'off', None))
            active = max(0, int(d.get('active', 0))) if isinstance(d, dict) and isinstance(d.get('active'), int) else 0
            cap = max(1, int(d.get('capacity', 1))) if isinstance(d, dict) and isinstance(d.get('capacity'), int) else 1
            min_ver = str(d.get('min_version') or '').strip()[:24] if isinstance(d, dict) else ''
            with _VC_LIVE_LOCK:
                _VC_LIVE_CACHE.update({'url': surl, 'ts': time.monotonic(), 'state': st, 'workerOnline': wo, 'active': active, 'capacity': cap, 'minVersion': min_ver})
            if not wo or st in ('down', 'off'):
                detail = 'Vice Custom Server reached (%d ms), but no PS5 worker is online right now' % ms
            elif st == 'busy':
                detail = 'Vice Custom Server online (%d ms) · busy (%d/%d slots)' % (ms, active, cap)
            else:
                detail = 'Vice Custom Server online (%d ms) · %s (%d/%d slots)' % (ms, st or 'idle', active, cap)
            return {'ok': bool(wo and st not in ('down', 'off')), 'status': code, 'detail': detail, 'latencyMs': ms,
                    'workerOnline': wo, 'liveState': st, 'active': active, 'capacity': cap}
        except Exception as e:
            ms = int((time.monotonic() - t0) * 1000)
            return {'ok': False, 'status': 0, 'detail': 'Could not reach Vice Custom Server (%s)' % type(e).__name__, 'latencyMs': ms}
    if kind == 'garlic':
        raw_key = body.get('apiKey') if isinstance(body, dict) and body.get('apiKey') not in (None, '') else (getattr(garlic_client, 'key', '') or '')
        res = test_http_provider(garlic_client.server, raw_key, getattr(garlic_client, 'proxy', '') or '')
        res['signedIn'] = bool(getattr(garlic_client, 'key', None))
        return res
    if kind == 'local':
        host = str(body.get('host') if isinstance(body, dict) and 'host' in body else bcfg['local']['host'] or '').strip()
        if not host or not localworker.valid_host(host):
            return {'ok': False, 'keysOk': False, 'jobsOk': False, 'hasCodecKeys': codec_keys_ok,
                    'detail': 'Enter a valid IP address or hostname for your exploited PS5.'}
        kp = _clean_port(body.get('keyPort') if isinstance(body, dict) and 'keyPort' in body else bcfg['local']['keyPort'],
                         localworker.KEY_PORT, 'keyPort')
        jp = _clean_port(body.get('jobPort') if isinstance(body, dict) and 'jobPort' in body else bcfg['local']['jobPort'],
                         localworker.JOB_PORT, 'jobPort')
        t0 = time.monotonic()
        chk = localworker.check(host, kp, jp)
        ms = int((time.monotonic() - t0) * 1000)
        parts = []
        parts.append('Key port %d: %s' % (kp, 'OK' if chk.get('keys') else 'unreachable'))
        parts.append('Job port %d: %s' % (jp, 'OK (garlic-local-v1)' if chk.get('jobs') else 'unreachable'))
        if chk.get('ok'):
            parts.append('Full offline PS5 save crypto ready' if codec_keys_ok else 'Keys-only until GTA VI keys are imported')
        elif chk.get('error'):
            parts.append(str(chk['error']))
        return {
            'ok': bool(chk.get('ok')),
            'keysOk': bool(chk.get('keys')),
            'jobsOk': bool(chk.get('jobs')),
            'hasCodecKeys': codec_keys_ok,
            'detail': ' · '.join(parts),
            'latencyMs': ms,
        }
    if kind == 'velocity':
        url = body.get('url') if isinstance(body, dict) and body.get('url') else bcfg['velocity']['url']
        try:
            url = valid_server_url(url) or velocity.DEFAULT_BASE_URL
        except ValueError as e:
            return {'ok': False, 'status': 0, 'detail': str(e), 'latencyMs': 0}
        import json as _json
        import urllib.error as _ue
        import urllib.request as _ur
        t0 = time.monotonic()
        req = _ur.Request(url + '/v1/health', headers={'User-Agent': 'ViceCustom-Velocity/1', 'Accept': 'application/json'})
        try:
            with _ur.urlopen(req, timeout=8) as r:
                raw = r.read(16384)
                ms = int((time.monotonic() - t0) * 1000)
                doc = _json.loads(raw.decode('utf-8', 'replace'))
                ver = doc.get('version') or '?'
                q = doc.get('queue') or {}
                q_txt = ' · %d queued, %d active' % (q.get('queued', 0), q.get('claimed', 0)) if isinstance(q, dict) and 'queued' in q else ''
                ok = bool(doc.get('ok', True))
                return {
                    'ok': ok,
                    'status': r.status,
                    'detail': 'Velocity v%s online (%d ms%s)' % (ver, ms, q_txt),
                    'latencyMs': ms,
                    'queue': q if isinstance(q, dict) else None,
                }
        except _ue.HTTPError as e:
            ms = int((time.monotonic() - t0) * 1000)
            return {'ok': False, 'status': e.code, 'detail': 'Velocity answered HTTP %d (%d ms)' % (e.code, ms), 'latencyMs': ms}
        except Exception as e:
            ms = int((time.monotonic() - t0) * 1000)
            return {'ok': False, 'status': 0, 'detail': 'Could not reach Velocity (%s)' % type(e).__name__, 'latencyMs': ms}
    if kind == 'secondary':
        url = body.get('url') if isinstance(body, dict) and 'url' in body else bcfg['secondary']['url']
        raw_key = body.get('apiKey') if isinstance(body, dict) and body.get('apiKey') not in (None, '') else bcfg['secondary']['apiKey']
        try:
            url = valid_server_url(url)
        except ValueError as e:
            return {'ok': False, 'status': 0, 'detail': str(e), 'latencyMs': 0}
        return test_http_provider(url, raw_key or '', getattr(garlic_client, 'proxy', '') or '')
    raise ValueError('kind must be vicecustom, garlic, velocity, local, or secondary')
