# Save Garage - Copyright (C) 2026 CoreyLyu76 (gta6-save-editor) and NotHGM - GNU GPL v3; NotHGM's parts also carry
# the additional terms in NOTICE. See LICENSE.
"""Save Garage local service. The web UI only talks to the /api endpoints here; see docs/API.md."""
import atexit, errno, json, os, sys, subprocess, threading, time, shutil, struct, zipfile, sqlite3, mimetypes, re, traceback, ipaddress, math, secrets, hashlib, queue, filecmp, tempfile
from contextlib import closing
from functools import lru_cache
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit, parse_qs, quote, unquote
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import money, garlic, savedit, updater, slotreuse, savetimes, gtatitles, drafts, savemgr, recentsaves, showcase, backends
import winfirewall
import assetcache
import models3d
import packs3d
import studio

MAX_RECOVERY = 32 * 1024 * 1024

FROZEN = getattr(sys, 'frozen', False)
# Desktop mode (packaged builds, or the portable launchers set SAVEGARAGE_DESKTOP=1): per-user data folder,
# a Quit button in the UI and an automatic exit when the page has been closed for a while.
DESKTOP = FROZEN or os.environ.get('SAVEGARAGE_DESKTOP') == '1' or os.environ.get('VICECUSTOM_DESKTOP') == '1'
ROOT = Path(getattr(sys, '_MEIPASS', None) or Path(__file__).resolve().parent.parent)
VENDOR, UI = ROOT / 'vendor', ROOT / 'ui'
MAC = sys.platform == 'darwin'
# A packaged build runs from a read-only folder, so runtime data goes to the user's folder.
if MAC:
    APP_SUPPORT = Path.home() / 'Library' / 'Application Support'
elif os.name == 'nt':
    APP_SUPPORT = Path(os.environ.get('LOCALAPPDATA', str(Path.home())))
else:
    APP_SUPPORT = Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local' / 'share')
DATA = APP_SUPPORT / 'ViceCustom' if DESKTOP else ROOT / 'data'


def _ensure_data_dir(path):
    """Create `path` safely on Windows even if a junction/symlink already points to a directory or a stray file
    blocks the path (Save Garage #678: FileExistsError [WinError 183] on DATA.mkdir)."""
    if path.is_dir():
        return
    if path.exists() or path.is_symlink():
        if path.is_symlink():
            path.unlink()
        else:
            backup = path.with_name(f'{path.name}.bak-{int(time.time())}')
            path.rename(backup)
    path.mkdir(parents=True, exist_ok=True)


def _migrate_legacy_data(dst, legacy):
    """One-time non-destructive copy of saves, drafts, backups, pairing and sign-in from legacy SaveGarage data."""
    marker = dst / '.migrated_from_savegarage'
    if not DESKTOP or marker.exists() or (dst / 'config.json').exists() or not legacy.is_dir():
        return
    try:
        dst.mkdir(parents=True, exist_ok=True)
        skip = {'update', 'run'}
        for entry in legacy.iterdir():
            if entry.name.lower() in skip or entry.name.endswith('.lock'):
                continue
            target = dst / entry.name
            if target.exists():
                continue
            try:
                if entry.is_dir():
                    shutil.copytree(entry, target, ignore=shutil.ignore_patterns('*.lock'))
                elif entry.is_file():
                    shutil.copy2(entry, target)
            except OSError:
                pass
        marker.write_text('migrated\n', encoding='utf-8')
    except OSError:
        pass


_migrate_legacy_data(DATA, APP_SUPPORT / 'SaveGarage')
# GarlicTransfer (Electron) user-data folder, used to reuse a pairing it already made.
if MAC:
    GT_DIR = Path.home() / 'Library' / 'Application Support' / 'garlic-transfer'
elif os.name == 'nt':
    GT_DIR = Path(os.environ.get('APPDATA', '')) / 'garlic-transfer'
else:
    GT_DIR = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config') / 'garlic-transfer'
VERSION = '2.0.45'
PORT = int(os.environ.get('SAVEGARAGE_PORT', '7283'))          # 7283 spells SAVE on a phone keypad
# The UI listens on this computer only unless SAVEGARAGE_HOST says otherwise. SAVEGARAGE_ALLOW lists the client
# networks that may use the UI and API (default: this computer). The Host and Origin checks below also accept
# the SAVEGARAGE_HOST address.
BIND = os.environ.get('SAVEGARAGE_HOST', '127.0.0.1')
ALLOW_NETS = [ipaddress.ip_network(n.strip(), strict=False) for n in os.environ.get('SAVEGARAGE_ALLOW', '127.0.0.0/8').split(',') if n.strip()]
OK_HOSTS = ['127.0.0.1', 'localhost'] + ([BIND] if BIND not in ('', '0.0.0.0', '127.0.0.1', 'localhost') else [])
# The desktop apps start the engine on a random port with a session token in SAVEGARAGE_TOKEN. Every request must then
# carry it: the app's own calls as the X-SaveGarage-Token header, the page as the cookie that GET /?sg_token=<token>
# sets (in the app's window or in the default browser). Other users of this computer, and programs that weren't given
# the token, get 403. Without SAVEGARAGE_TOKEN nothing changes.
TOKEN = os.environ.get('SAVEGARAGE_TOKEN', '')
if TOKEN and not re.fullmatch(r'[A-Za-z0-9_-]{32,128}', TOKEN):
    raise SystemExit('SAVEGARAGE_TOKEN must be 32 to 128 letters, digits, - or _')
COOKIE = 'sg_session_%d' % PORT                 # one per port: a browser sends 127.0.0.1's cookies to every port
# the desktop app that started this engine, "<platform>/<version>" (state.shell), else ''
SHELL = os.environ.get('SAVEGARAGE_SHELL', '')
SHELL = SHELL if re.fullmatch(r'[a-z][a-z-]{0,15}/[0-9][0-9.]{0,15}', SHELL) else ''
# what a browser without the session cookie gets for a page: an old tab of a desktop app's session, or a copied address
CLOSED_PAGE = ('<!doctype html><meta charset="utf-8"><meta name="color-scheme" content="dark"><title>Vice Custom</title>'
               '<body style="font:16px system-ui,sans-serif;background:#0a0d16;color:#f6f4f0;margin:3em">'
               '<h1>This Vice Custom page has closed</h1><p>Open Vice Custom again from its app.</p></body>').encode('utf-8')
# the page's own file types, named here rather than by the system's MIME table (Windows can map .js to text/plain, which
# a module script with nosniff refuses)
STATIC_TYPES = {'.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.json': 'application/json',
                '.svg': 'image/svg+xml', '.webp': 'image/webp', '.png': 'image/png', '.woff2': 'font/woff2',
                '.gz': 'application/octet-stream'}


GTA_TITLES = list(gtatitles.KNOWN)      # GTA VI title IDs (regions); PPSA29660: GarlicSaves treats it as GTA VI too
# the World tab's edits: world.py (time, health, armour), player.py (each character and the relationship), levels.py
# (strength, cardio and focus), growth.py (the four capacity bars), fog.py (the map), and teleport.py (where the player
# loads in, the Teleport tab) while savedit.TELEPORT is on (held back from 1.49.0, on in 1.50.0); 1.55.0: radio.py (story-gated
# radio tracks turned on) and phonecontacts.py (phone contacts put back or added), both experimental
WORLD_KEYS = ('time', 'health', 'armour', 'lucia', 'jason', 'relationship', 'relationshipForce',
              'relationshipLevel', 'relationshipRaiseCap', 'levels', 'growth',
              'fog', 'radio', 'contacts', 'news', 'charstate', 'worldstate', 'phone', 'npcswap') + (('teleport',) if savedit.TELEPORT else ())
NOWIN = 0x08000000 if os.name == 'nt' else 0
PY = sys.executable
LAST_SEEN = {'t': time.time()}


def py_cmd(mod, *args):
    """Run a module in a subprocess: through main.py from source, through the executable itself when packaged."""
    head = [PY, '--mod'] if FROZEN else [PY, '-u', str(ROOT / 'engine' / 'main.py'), '--mod']
    return head + [mod, *map(str, args)]
LOCK = threading.RLock()

CFG = {}
try:
    CFG = json.loads((DATA / 'config.json').read_text('utf-8'))
except Exception:
    pass
if not isinstance(CFG, dict):
    CFG = {}

# The GarlicSaves sign-in. GarlicSaves authorises each installation with the user's own account (garlic.Garlic.sign_in,
# docs/API.md). The worker key it gives is kept with the installation ID and the username in config.json in the data
# folder, as "garlicSaves", in a file only its owner can read (mode 600), and is sent nowhere but GarlicSaves: never to
# the page, the job log or an error. The update install and rollback (bootstrap.py) never touch the data folder's
# config.json. A key in SAVEGARAGE_DEV_WORKER_KEY, for development and tests only, takes the stored key's place.
SIGNED_IN = 'garlicSaves'                                   # active sign-in entry in config.json
SAVED_CREDS = 'garlicCredentials'                           # saved per-tier credentials ({oauth, apikey}) in config.json (mode 600)
DEV_KEY = os.environ.get(garlic.DEV_KEY_ENV) if garlic.valid_key(os.environ.get(garlic.DEV_KEY_ENV)) else None


def _clean_cred(a, default_kind='oauth'):
    """Validate one stored GarlicSaves credential dict -> {'key', 'installation', 'username', 'authKind'} or None."""
    if not isinstance(a, dict) or not garlic.valid_key(a.get('workerKey')):
        return None
    inst = a.get('installationId')
    kind = a.get('authKind') if a.get('authKind') in ('oauth', 'apikey') else default_kind
    return {'key': a['workerKey'], 'installation': inst if isinstance(inst, str) and garlic.INSTALL_RE.fullmatch(inst) else '',
            'username': garlic.clean_username(a.get('username')), 'authKind': kind}


def _cred_to_cfg(c):
    """Serialize a validated credential dict for config.json."""
    return {'workerKey': c['key'], 'installationId': c.get('installation') or '',
            'username': c.get('username') or '', 'authKind': c.get('authKind') or 'oauth'}


def stored_signin(cfg):
    """The active sign-in config.json holds, checked: {'key', 'installation', 'username', 'authKind'}, or None."""
    a = cfg.get(SIGNED_IN) if isinstance(cfg, dict) else None
    return _clean_cred(a, 'oauth')


def stored_credentials(cfg):
    """Saved per-mode GarlicSaves credentials ({'oauth': dict|None, 'apikey': dict|None}), seeded from garlicSaves."""
    raw = cfg.get(SAVED_CREDS) if isinstance(cfg, dict) and isinstance(cfg.get(SAVED_CREDS), dict) else {}
    creds = {
        'oauth': _clean_cred(raw.get('oauth'), 'oauth'),
        'apikey': _clean_cred(raw.get('apikey'), 'apikey'),
    }
    active = stored_signin(cfg)
    if active and creds.get(active['authKind']) is None:
        creds[active['authKind']] = active
    return creds


ACCOUNT = {'signin': stored_signin(CFG)}                     # the active stored sign-in, or None
G = garlic.Garlic(CFG.get('serverUrl'), DEV_KEY or (ACCOUNT['signin'] or {}).get('key'), CFG.get('proxy'))


def _codec_keys():
    """The GTA VI save keys (data/xbox/keys.json, as the Xbox import feature stores them) the local worker needs for the
    ASAV<->JSAV codec, so it can do the whole save crypto on this computer, or None when they aren't there."""
    try:
        import xboxsave
        return xboxsave.parse_keys((DATA / 'xbox' / 'keys.json').read_bytes())
    except Exception:
        return None


def _failover_backend():
    """User-configured failover backend (Local PS5 Worker and/or Secondary Backup Provider).
    Shared Vice Custom Priority Relay was retired after GarlicSaves discontinued the Service API tier;
    users now use their own GarlicSaves account (free or $5 Priority) plus optional LAN PS5 / secondary failback."""
    return None


LOCAL_WORKER = None
_CRYPTO_FALLBACK = None
BACKUP_SETTING = 'backupService'                            # kept for legacy config compatibility (always off)
STREAMER_SETTING = 'streamerMode'                           # config.json: {'on': bool, 'blurNude': bool, 'blurIp': bool}


def streamer_state():
    """Current Streamer Mode privacy settings (config.json 'streamerMode', off by default)."""
    raw = CFG.get(STREAMER_SETTING) if isinstance(CFG, dict) else None
    if isinstance(raw, bool):
        return {'on': raw, 'blurNude': True, 'blurIp': True}
    if isinstance(raw, dict):
        return {
            'on': bool(raw.get('on', False)),
            'blurNude': raw.get('blurNude', True) is not False,
            'blurIp': raw.get('blurIp', True) is not False,
        }
    return {'on': False, 'blurNude': True, 'blurIp': True}


def set_streamer_mode(body):
    """Update Streamer Mode settings in config.json and return the updated dict."""
    if not isinstance(body, dict) or not any(k in body for k in ('on', 'blurNude', 'blurIp')):
        raise ValueError('on, blurNude, or blurIp must be given')
    cur = streamer_state()
    for k in ('on', 'blurNude', 'blurIp'):
        if k in body:
            if not isinstance(body[k], bool):
                raise ValueError('%s must be true or false' % k)
            cur[k] = body[k]
    save_config(**{STREAMER_SETTING: cur})
    return streamer_state()


def _backup_service():
    """Retired: Vice Custom no longer ships a shared central Priority Relay."""
    return None


def backup_on():
    """Retired central relay flag (always False; users configure their own GarlicSaves / local PS5 / secondary failback)."""
    return False


def crypto_failover(op, phase, error, label=''):
    """Failover notify: a line in the job log each time a fallback backend steps in for the primary backend.
    No save content or secrets: operation, backend label, and scrubbed error type/status only."""
    service = label or getattr(getattr(W, 'fallback', None), 'SERVICE', 'the backup backend')
    refused = error.error if isinstance(error, garlic.ResultRefused) else None
    if phase == 'primary_start':
        log('Using %s for %s' % (service, op))
        return
    if phase == 'start' and isinstance(refused, DamagedCopy):
        log('Primary backend sent back a damaged copy (%s), so %s is decrypting it' % (refused, service))
    elif phase == 'start' and refused is not None:
        log("Primary backend sent back a result that failed Vice Custom's check, so %s is doing the %s" % (service, op))
    elif phase == 'start' and isinstance(error, garlic.QueueBusy):
        log("GarlicSaves hasn't finished this %s yet (%s), so %s is trying it too" % (op, error, service))
    elif phase == 'start':
        if isinstance(error, garlic.JobTimedOut):
            why = str(error)
        elif isinstance(error, garlic.JobFailed):
            why = "its worker couldn't finish the image: %s" % str(error)[:120]
        elif isinstance(error, garlic.BadResult):
            why = "what it sent back isn't a save image"
        elif isinstance(error, garlic.RateLimited):
            why = 'it is limiting requests'
        elif isinstance(error, garlic.Unavailable):
            why = 'it is down or overloaded (HTTP %s)' % error.status
        elif isinstance(error, garlic.NotSignedIn):
            why = 'not signed in'
        elif isinstance(error, garlic.KeyDisabled):
            why = 'key refused (HTTP %s)' % error.status
        elif isinstance(error, garlic.FreeQueueClosed):
            why = 'free queue is temporarily closed on GarlicSaves'
        else:
            why = 'no answer from it'
        log("Primary backend couldn't %s this save (%s), failing over to %s" % (op, why, service))
    elif phase == 'done':
        log('%s: %s finished' % (service, op))
        with LOCK:
            if JOB.get('status') == 'running' and op not in JOB.setdefault('backup', []):
                JOB['backup'].append(op)
                JOB['backendUsed'] = service
    elif phase == 'resume':
        log('Waiting for primary backend to %s it instead' % op)
    elif phase == 'superseded':
        log("Primary finished the %s first, so %s's try was stopped and not used" % (op, service))
    elif isinstance(refused, DamagedCopy):
        log('%s sent back a damaged copy too (%s)' % (service, refused))
    elif refused is not None:
        log("%s's result failed Vice Custom's check too" % service)
    else:
        log("%s couldn't %s it either: %s" % (service, op, str(error)[:200]))


BACKUP = None
BACKENDS_RT = None
W = G


def rebuild_backends():
    """Rebuild the live PS5 crypto + transfer-key backend chain from CFG and G (hot-reloaded, zero restart)."""
    global BACKENDS_RT, LOCAL_WORKER, _CRYPTO_FALLBACK, W
    ak = (ACCOUNT.get('signin') or {}).get('authKind')
    rt = backends.build_runtime(CFG, G, codec_keys=_codec_keys(), proxy=CFG.get('proxy') or '', notify=crypto_failover, auth_kind=ak, version=VERSION)
    BACKENDS_RT = rt
    LOCAL_WORKER = rt['key_fallback']
    _CRYPTO_FALLBACK = (rt['local_worker'] if rt['has_codec_keys'] and rt['local_worker'] is not None else None) or rt['secondary']
    W = rt['crypto']
    r = RELAY.get('r') if 'RELAY' in globals() else None
    if r is not None:
        r.local = rt['key_fallback']
        r.prefer_local = rt['prefer_local']
    return rt


def _alt_crypto_ready():
    """Whether a non-GarlicSaves crypto backend (Vice Custom Server, Local PS5 with codec keys, or Secondary Backup Provider) is enabled."""
    rt = BACKENDS_RT
    if not rt:
        return False
    vc_ready = any(c['id'] == 'vicecustom' and c['ready'] for c in rt.get('chain', []))
    return bool(vc_ready or (rt['local_worker'] is not None and rt['has_codec_keys']) or rt['secondary'] is not None)


def has_crypto_backend():
    """Whether at least one PS5 save decrypt/encrypt/resign backend is configured right now."""
    return bool(G.key) or _alt_crypto_ready()


def has_key_backend():
    """Whether at least one PS5 transfer-key (ppr_derive) backend is configured right now."""
    rt = BACKENDS_RT
    return bool(G.key) or bool(rt and rt['key_fallback'] is not None)


def backend_state():
    """Sanitized multi-backend failover status for /api/state and /api/backend/settings (zero secrets)."""
    ak = (ACCOUNT.get('signin') or {}).get('authKind')
    rt = backends.build_runtime(CFG, G, codec_keys=_codec_keys(), proxy=CFG.get('proxy') or '', notify=crypto_failover, auth_kind=ak, version=VERSION)
    return backends.public_state(rt, ACCOUNT.get('signin'), app_version=VERSION)


def set_backend_settings(body):
    """Validate, persist, and hot-reload multi-backend failover settings in config.json."""
    with LOCK:
        if JOB['status'] == 'running':
            raise Fail('busy')
    cur = backends.read_config(CFG)
    merged = backends.merge_settings(cur, body)
    save_config(remove=('worker',), **{backends.SETTING: merged})
    rebuild_backends()
    return public_state()


def set_garlic_api_key(raw_key, label=''):
    """Store (or remove when '') a user's optional GarlicSaves Priority Donor API key (gsp_...) in config.json (mode 600).
    Preserves any saved Free OAuth account so the user can switch freely between Free (default) and Priority anytime."""
    if raw_key is None:
        raise ValueError('key must be provided')
    if not isinstance(raw_key, str):
        raise ValueError('key must be text')
    k = raw_key.strip()
    if k == '':
        with LOCK:
            if JOB['status'] == 'running':
                raise Fail('busy')
            creds = stored_credentials(CFG)
            creds['apikey'] = None
            oauth = creds.get('oauth')
            if oauth:
                save_config(**{SIGNED_IN: _cred_to_cfg(oauth), SAVED_CREDS: {'oauth': _cred_to_cfg(oauth)}})
                ACCOUNT['signin'] = oauth
                G.key = DEV_KEY or oauth['key']
                G.refused_key = None
            else:
                sign_out()
                return public_state()
        rebuild_backends()
        return public_state()
    if not garlic.valid_key(k):
        raise ValueError('Invalid GarlicSaves API key format (expected e.g. gsp_... without spaces)')
    with LOCK:
        if JOB['status'] == 'running':
            raise Fail('busy')
        signin_cancel()
        creds = stored_credentials(CFG)
        prev = creds.get('apikey') or ACCOUNT.get('signin') or {}
        inst = prev.get('installation') or str(__import__('uuid').uuid4())
        uname = garlic.clean_username(label) or 'Priority Donor Key'
        entry = {'key': k, 'installation': inst, 'username': uname, 'authKind': 'apikey'}
        creds['apikey'] = entry
        saved_map = {m: _cred_to_cfg(v) for m, v in creds.items() if v}
        save_config(**{SIGNED_IN: _cred_to_cfg(entry), SAVED_CREDS: saved_map})
        ACCOUNT['signin'] = entry
        G.key = DEV_KEY or k
        G.refused_key = None
        SIGNIN.update(status='idle', code=None, link=None, until=None, error=None, http=None)
    rebuild_backends()
    return public_state()


def set_garlic_mode(mode):
    """Switch active GarlicSaves mode between saved Free OAuth account ('oauth') and optional Priority Donor key ('apikey')."""
    if mode not in ('oauth', 'apikey'):
        raise ValueError('mode must be oauth or apikey')
    with LOCK:
        if JOB['status'] == 'running':
            raise Fail('busy')
        creds = stored_credentials(CFG)
        entry = creds.get(mode)
        if not entry:
            raise ValueError('Sign in with your free GarlicSaves account first.' if mode == 'oauth'
                             else 'Save an optional GarlicSaves Priority Donor API key first.')
        saved_map = {m: _cred_to_cfg(v) for m, v in creds.items() if v}
        save_config(**{SIGNED_IN: _cred_to_cfg(entry), SAVED_CREDS: saved_map})
        ACCOUNT['signin'] = entry
        G.key = DEV_KEY or entry['key']
        G.refused_key = None
    rebuild_backends()
    return public_state()


def relay_active():
    """Retired shared Priority Relay (always False; users use their own GarlicSaves account or local/secondary failback)."""
    return False


def backup_state():
    """Legacy state.backupService (kept false for backwards compatibility; see state.backends for failover config)."""
    return {'available': False, 'on': False, 'primary': False}


def backend_reachable():
    """Whether at least one configured PS5 backend (GarlicSaves, Local PS5 Worker, or Secondary Provider) answers."""
    if isinstance(W, backends.ChainCrypto):          # GarlicSaves, Local PS5 and Secondary in their failover order
        return W.reachable()
    return G.reachable() or (_CRYPTO_FALLBACK is not None and _CRYPTO_FALLBACK.reachable())


rebuild_backends()


def _open_new(tmp):
    """Create a new private temp file; recreate missing data folder or surface Windows Controlled Folder Access as PermissionError."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0)
    try:
        return os.open(str(tmp), flags, 0o600)
    except FileNotFoundError as e:
        if not tmp.parent.is_dir():
            tmp.parent.mkdir(parents=True, exist_ok=True)
            return os.open(str(tmp), flags, 0o600)
        raise PermissionError(errno.EACCES, os.strerror(errno.EACCES), str(tmp)) from e


def write_private(path, text):
    """Write a file so a reader never sees half of it and it survives a power cut once this returns, readable and
    writable by its owner only (mode 600; on Windows the per-user data folder keeps it to the user)."""
    path = Path(path)
    tmp = path.with_name('%s.%s.tmp' % (path.name, secrets.token_hex(4)))
    fd = _open_new(tmp)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(text if isinstance(text, bytes) else text.encode('utf-8'))
            f.flush()
            os.fsync(f.fileno())
        if os.name != 'nt':
            os.chmod(str(tmp), 0o600)           # whatever the umask
        os.replace(str(tmp), str(path))
    except BaseException:
        try:
            os.unlink(str(tmp))
        except OSError:
            pass
        raise
    if os.name != 'nt':                         # the rename itself, too
        try:
            d = os.open(str(path.parent), os.O_RDONLY)
            try:
                os.fsync(d)
            finally:
                os.close(d)
        except OSError:
            pass


def save_config(remove=(), **changes):
    """Save settings to config.json in the data folder (written by write_private, mode 600: it can hold the sign-in),
    keeping what else it holds (serverUrl, proxy, autoUpdate, garlicSaves, ...). remove: entries to take out."""
    path = DATA / 'config.json'
    with LOCK:
        try:
            cur = json.loads(path.read_text('utf-8'))
        except FileNotFoundError:
            cur = {}
        except ValueError:
            raise Fail('internal', 'data/config.json is not valid JSON, so it was left as it is')
        if not isinstance(cur, dict):
            raise Fail('internal', 'data/config.json is not a JSON object, so it was left as it is')
        if not changes and not any(k in cur for k in remove):
            return                              # nothing to change: the file is left as it is
        cur.update(changes)
        for k in remove:
            cur.pop(k, None)
        _ensure_data_dir(DATA)
        write_private(path, json.dumps(cur, indent=2))
        CFG.update(changes)
        for k in remove:
            CFG.pop(k, None)


def load_signin():
    """Read the sign-in from config.json in the data folder again and use its key (the development key, when one is
    set, still comes first). A config.json holding a sign-in that others may read is made private (mode 600)."""
    path = DATA / 'config.json'
    try:
        cfg = json.loads(path.read_text('utf-8'))
    except (OSError, ValueError):
        cfg = {}
    a = stored_signin(cfg)
    creds = stored_credentials(cfg)
    bcfg = backends.read_config(cfg)
    if (a or creds['oauth'] or creds['apikey'] or bcfg['secondary']['apiKey']) and os.name != 'nt':
        try:
            if path.stat().st_mode & 0o077:
                os.chmod(str(path), 0o600)
        except OSError:
            pass
    with LOCK:
        if isinstance(cfg, dict):
            if backends.SETTING in cfg:
                CFG[backends.SETTING] = cfg[backends.SETTING]
            if SIGNED_IN in cfg:
                CFG[SIGNED_IN] = cfg[SIGNED_IN]
            else:
                CFG.pop(SIGNED_IN, None)
            if SAVED_CREDS in cfg:
                CFG[SAVED_CREDS] = cfg[SAVED_CREDS]
            else:
                CFG.pop(SAVED_CREDS, None)
        ACCOUNT['signin'] = a
        G.key = DEV_KEY or (a or {}).get('key')
    rebuild_backends()
    return a


# Updates (engine/updater.py): a check at start-up and every 6 hours while autoUpdate is on (the default). A release
# build downloads and stages a newer signed version, installed on the next start; a source checkout or any other
# layout only shows that one is out. The page's update prompt can install one version the user chooses
# (/api/update/install) and skip one (skipVersion).
UPDATER = updater.Updater(VERSION, updater.detect(ROOT, VERSION, DESKTOP), proxy=G.proxy,
                          busy=lambda: JOB['status'] == 'running', auto=CFG.get('autoUpdate', True) is not False,
                          skip=CFG.get('skipVersion'))
RESTART = threading.Event()                                 # set by /api/update/restart: main() starts Save Garage again
SRV = {'s': None}

STATE = {'console': None, 'paired': False, 'pairingStatus': 'unpaired', 'session': None, 'user': None, 'entryId': None, 'title': None, 'fileCount': 0,
         'slots': [], 'skipped': [], 'users': [], 'readyToUpload': False, 'network': None, 'reuseSummary': None,
         'platform': None, 'encrypted': None, 'jbPs5': None, 'titleCopy': None}
JOB = {'id': 0, 'kind': None, 'status': 'idle', 'stage': None, 'needPower': False, 'progress': None, 'error': None, 'hint': None, 'accounts': None,
       'wait': None, 'log': [], 'backup': [], 'crypto': {}, 'keyQueue': None}
CHOICE = {'event': threading.Event(), 'owner': None, 'title': None}   # the PS5 account and GTA VI copy picked on the download page
CANCEL = threading.Event()                                  # set by /api/cancel, so a job waiting between tries stops
G.stop = CANCEL                                             # ... and one waiting for a GarlicSaves save job (garlic.Cancelled)
PROC = {'p': None}
RELAY = {'r': None}


HOME = os.path.expanduser('~')
CONSOLE_DIR_RE = re.compile(r'(consoles[\\/])[0-9A-Fa-f]{12}(?![0-9A-Fa-f])')


def scrub(msg):
    """Text for the details, which people paste into bug reports: the data folder becomes <data>, the home folder (it
    holds the computer's user name) ~, and a PS5's ID in a consoles/ path <console>."""
    s = str(msg)
    for path, short in ((str(DATA), '<data>'), (HOME, '~')):
        if len(path) > 3:
            s = s.replace(path, short)
    return CONSOLE_DIR_RE.sub(r'\1<console>', s)


def log(msg):
    with LOCK:
        JOB['log'].append({'t': round(time.time(), 1), 'm': scrub(msg)[:300]})
        del JOB['log'][:-200]


PS5_KEY_TIMEOUT = 30        # seconds before the PS5 gives up waiting for transfer keys during a send-back


def key_line(msg):
    """The transfer-key relay's line for the job log. A key that came too late or not at all during a send-back also
    marks the job (keyBusy), for the Send back step's note: the PS5 gives up after about 30 seconds and can
    show NW-102254-4 while the key service is busy. The first file that moves clears it."""
    log(msg)
    late = re.match(r'Key service: answered in ([0-9.]+) s', msg)
    if msg.startswith('Key service:') and (not late or float(late.group(1)) > PS5_KEY_TIMEOUT):
        with LOCK:
            if JOB.get('kind') == 'upload' and JOB.get('status') == 'running':
                JOB['keyBusy'] = True


TRACE_PART = 2000           # the most the job log keeps of one part of a traceback: a frame, or the exception's text


def log_traceback(e):
    """The whole traceback of the exception that ended a job, as one entry of the job log, which the page shows under
    "Show details" for bug reports: every frame, scrubbed as every entry is. Only a part longer than TRACE_PART is cut
    (an exception's text can quote a whole value)."""
    parts = [scrub(p) for p in traceback.format_exception(type(e), e, e.__traceback__)]
    text = ''.join(p if len(p) <= TRACE_PART else p[:TRACE_PART] + '…\n' for p in parts).rstrip()
    with LOCK:
        JOB['log'].append({'t': round(time.time(), 1), 'm': text})
        del JOB['log'][:-200]


def key_backup_allowed():
    """Whether the user-configured Local PS5 Worker / Secondary Provider may serve transfer keys."""
    return LOCAL_WORKER is not None


def key_progress(info):
    """Live ppr_derive queue/status telemetry for the running job (state.job.keyQueue)."""
    with LOCK:
        if JOB.get('status') == 'running':
            JOB['keyQueue'] = (dict(info, updatedAt=time.time()) if info else None)
        else:
            JOB['keyQueue'] = None


def relay():
    if RELAY['r'] is None:
        rt = BACKENDS_RT or rebuild_backends()
        RELAY['r'] = garlic.OracleRelay(G, key_line, wait=KEY_WAIT, local=rt['key_fallback'],
                                        local_allowed=key_backup_allowed, on_key_progress=key_progress,
                                        prefer_local=rt['prefer_local'])
    return RELAY['r']


def vendor_env(extra=None):
    e = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONUNBUFFERED='1')
    e.pop(garlic.DEV_KEY_ENV, None)             # the tools get their keys from the relay, never a worker key
    e.update(extra or {})
    return e


PAIRING_TMP = {'dir': None}
FW_PAIR_RE = re.compile(r'^pairing-([0-9a-fA-F]{8})\.bin$')
GT_PAIR_RE = re.compile(r'^([0-9a-fA-F]{12})-([0-9a-fA-F]{8})$')


def remember_pairing():
    """Whether PS5 pairings are kept in the data folder across restarts (config.json rememberPairing, default True)."""
    return CFG.get('rememberPairing', True) is not False


def session_pairing_dir():
    """Private temp folder for session-only pairings, created on first use and removed on exit."""
    if PAIRING_TMP['dir'] is None:
        d = Path(tempfile.mkdtemp(prefix='savegarage-pairing-'))
        if os.name != 'nt':
            os.chmod(str(d), 0o700)
        PAIRING_TMP['dir'] = d
    return PAIRING_TMP['dir']


def cleanup_session_pairings():
    d = PAIRING_TMP.get('dir')
    PAIRING_TMP['dir'] = None
    if d is not None:
        shutil.rmtree(d, ignore_errors=True)


atexit.register(cleanup_session_pairings)


def _valid_prefix(path):
    try:
        return path.exists() and not path.is_symlink() and path.is_file() and path.stat().st_size == 32
    except OSError:
        return False


def console_dir():
    return DATA / 'consoles' / STATE['console']['hostId']


def prefix_path(persistent=None):
    c = STATE['console']
    keep = remember_pairing() if persistent is None else persistent
    if keep:
        return console_dir() / ('pairing-%s.bin' % c['firmware'])
    return session_pairing_dir() / c['hostId'] / ('pairing-%s.bin' % c['firmware'])


def _existing_prefix(c, persistent=None):
    keep = remember_pairing() if persistent is None else persistent
    if keep:
        p = DATA / 'consoles' / c['hostId'] / ('pairing-%s.bin' % c['firmware'])
    else:
        root = PAIRING_TMP.get('dir')
        if root is None:
            return None
        p = root / c['hostId'] / ('pairing-%s.bin' % c['firmware'])
    return p if _valid_prefix(p) else None


def _has_previous_pairing(c):
    """True if this console has a saved 32-byte pairing for a different firmware version."""
    fw = c['firmware'].upper()
    host = c['hostId'].upper()
    keep = remember_pairing()
    cdir = (DATA / 'consoles' / c['hostId']) if keep else (PAIRING_TMP['dir'] / c['hostId'] if PAIRING_TMP.get('dir') else None)
    if cdir is not None and cdir.is_dir() and not cdir.is_symlink():
        try:
            for entry in cdir.iterdir():
                m = FW_PAIR_RE.match(entry.name)
                if m and m.group(1).upper() != fw and _valid_prefix(entry):
                    return True
        except OSError:
            pass
    if keep:
        gt_root = GT_DIR / 'pairings'
        if gt_root.is_dir() and not gt_root.is_symlink():
            try:
                for entry in gt_root.iterdir():
                    m = GT_PAIR_RE.match(entry.name)
                    if m and m.group(1).upper() == host and m.group(2).upper() != fw and not entry.is_symlink():
                        if _valid_prefix(entry / 'pairing-prefix.bin'):
                            return True
            except OSError:
                pass
    return False


def account_registry(sess, user_id):
    """The account registry values to send back with (lib/Transfer-Metadata/user-registry.json, issue #43): this
    download's when they hold the PS5 user, else those of the newest download from this console that does. A save
    deleted from the PS5 can't be downloaded again, but any later download, even one that found no GTA VI save, reads
    them. None when no download has them."""
    name = Path('lib', 'Transfer-Metadata', 'user-registry.json')
    others = sorted((console_dir() / 'sessions').glob('*/' + name.as_posix()), reverse=True)
    for path in [Path(sess) / name] + others:
        try:
            if json.loads(path.read_text('utf-8')).get(str(user_id).lower()):
                return path
        except (OSError, ValueError, AttributeError):
            continue
    return None


def refresh_paired():
    c = STATE['console']
    if not c:
        STATE['paired'] = False
        STATE['pairingStatus'] = 'unpaired'
        return
    if remember_pairing():
        p = prefix_path(persistent=True)
        if not _valid_prefix(p):                      # reuse a pairing GarlicTransfer already made on this computer
            old = GT_DIR / 'pairings' / ('%s-%s' % (c['hostId'].upper(), c['firmware'].upper())) / 'pairing-prefix.bin'
            if _valid_prefix(old) and not old.parent.is_symlink():
                p.parent.mkdir(parents=True, exist_ok=True)
                write_private(p, old.read_bytes())
    paired = _existing_prefix(c) is not None
    STATE['paired'] = paired
    STATE['pairingStatus'] = 'paired' if paired else ('previous' if _has_previous_pairing(c) else 'unpaired')


def set_remember_pairing(remember):
    if not isinstance(remember, bool):
        raise ValueError('remember must be true or false')
    with LOCK:
        if JOB['status'] == 'running':
            raise Fail('busy')
    save_config(rememberPairing=remember)
    with LOCK:
        refresh_paired()


def forget_pairing():
    with LOCK:
        if JOB['status'] == 'running':
            raise Fail('busy')
        c = STATE['console']
        if not c:
            raise Fail('no_console')
        for root in (DATA / 'consoles', PAIRING_TMP.get('dir')):
            if root is None:
                continue
            p = root / c['hostId'] / ('pairing-%s.bin' % c['firmware'])
            try:
                if p.exists() or p.is_symlink():
                    p.unlink()
            except OSError:
                pass
        STATE['paired'] = False
        STATE['pairingStatus'] = 'previous' if _has_previous_pairing(c) else 'unpaired'


# ---------------- background jobs ----------------
class Fail(Exception):
    """part and field: for save_bad_request, the part of the edit that was refused and what in it (savedit.named), which
    the page's message names. slot: the save a refusal is about (save_autosave_too_big: always the Autosave), in the job's
    error, so the page can say which save it was when another one is open (1.51.0: "I'm not editing my autosave")."""
    def __init__(self, code, detail='', part=None, field=None, slot=None):
        super().__init__(code); self.code, self.detail, self.part, self.field, self.slot = code, detail, part, field, slot


# A decrypt or encrypt job GarlicSaves turned down (garlic.GarlicRefused) ends with these codes; an invalid request is 'internal'.
# An HTTP 5xx or a save job that times out ends with garlic_unavailable. No answer at all after the tries garlic.py
# makes ends with garlic_unreachable.
GARLIC_REFUSED = {'rate_limited': 'garlic_rate_limited', 'key_disabled': 'garlic_key_disabled', 'free_queue_closed': 'free_queue_closed'}
# A save job the worker ran and failed (garlic.JobFailed, from GarlicSaves, the backup service or the PS5 helper) whose
# message is known gets its own code; any other stays 'internal' with its traceback. 'Cannot finalize the populated CoW
# image' is the encrypt worker's last step (GarlicTransfer worker.c, chives_ppr_convert_cow): the filled image could not
# be grown to its size and given its system region on the worker's console. What Save Garage sends is checked for that
# step before it goes (encsave.check_cow, enc_cow_layout), so this one is the worker's; nothing was made or changed.
JOB_FAILED_CODES = (('populated CoW image', 'enc_cow_failed'),)


def job_failed_code(error):
    """The code for a garlic.JobFailed whose message is known (JOB_FAILED_CODES), else None."""
    text = str(error)
    return next((code for known, code in JOB_FAILED_CODES if known in text), None)


# A job's endings that stay as they are when a relay refused a request of the job for this computer's clock (start_job's
# clock_first): a Cancel, and the player's own steps or the save, which no service caused.
CLOCK_KEEPS = ('cancelled', 'backup_clock', 'busy', 'not_signed_in', 'not_paired', 'no_console', 'no_session', 'no_change',
               'nothing_to_upload', 'no_gta_save', 'no_story_slot', 'no_pending_download')


def start_job(kind, fn):
    with LOCK:
        if JOB['status'] == 'running' or RESTART.is_set():      # nothing new starts while Save Garage restarts
            raise Fail('busy')
        JOB.update(id=JOB['id'] + 1, kind=kind, status='running', stage='starting', needPower=False, progress=None, error=None, hint=None, accounts=None,
                   wait=None, log=[], slotFile=None, slotIndex=None, slotCount=None, keyBusy=False, keyQueue=None, backup=[], crypto={},
                   started=time.time(), stageSince=time.time(), timings=[])
        CANCEL.clear()
    t0 = time.monotonic()

    def clock_first(code, detail):
        """1.55.0: when one of Save Garage's relays refused a request of this job for this computer's clock (HTTP 401,
        garlic.ClockRefused, either relay), the job ends with backup_clock whatever else failed after it (GarlicSaves'
        error, a timeout): the clock is the cause the player can fix. A Cancel stays a Cancel, and so do the endings that
        are about the player's own steps or the save, not a service (CLOCK_KEEPS)."""
        keep = code in CLOCK_KEEPS or code.startswith('save_')
        clock = garlic.clock_refused_since(t0) if not keep else None
        if clock is None:
            return code, detail
        log('Ended with %s %s; a refusal for this computer\'s clock came first' % (code, detail))
        return 'backup_clock', '%s; then %s' % (clock, code)

    def failed(code, detail, part=None, field=None, slot=None):
        code, detail = clock_first(code, detail)
        log('FAIL %s %s' % (code, detail))
        error = {'code': code, 'detail': scrub(detail)[:300]}
        if slot:                                # the save the refusal is about (Fail.slot)
            error['slot'] = str(slot)[:80]
        if part:                                # the part of the edit a save_bad_request was about, and what in it (savedit.named)
            error['part'] = str(part)[:80]
            if field:
                error['field'] = scrub(field)[:120]
        if code in LIMIT_CODES and G.limited():  # when the rate limit ends (issue #49: GarlicSaves can ask for an hour)
            error['until'] = round(time.time() + G.limit_left())
        with LOCK:
            JOB.update(status='error', error=error, needPower=False, accounts=None, wait=None, keyQueue=None)

    def internal(e):                            # an error with no code: its traceback, unless the clock explains it
        log_traceback(e)
        if garlic.clock_refused_since(t0) is not None:
            return failed('internal', repr(e))
        with LOCK:
            JOB.update(status='error', error={'code': 'internal', 'detail': scrub(repr(e))[:300]}, needPower=False, accounts=None, keyQueue=None)

    def run():
        try:
            fn()
            with LOCK:
                _stage_ended(time.time())
            remember_stage_times()              # before the job reads as done, so the next one has them
            with LOCK:
                JOB.update(status='done', needPower=False, accounts=None, keyQueue=None)
        except Fail as e:
            failed(e.code, e.detail, e.part, e.field, e.slot)
        except (jbps5.JbPs5Error, xboxsave.XboxSaveError) as e:
            failed(e.code, e.detail)
        except garlic.NotSignedIn:              # a backstop: no job that needs the key starts without one, and Sign out waits
            failed('not_signed_in', '')
        except garlic.Cancelled:                # Cancel while a GarlicSaves save job was waited for
            failed('cancelled', '')
        except garlic.GarlicRefused as e:       # its text is the HTTP status and the wait, never GarlicSaves' words
            failed(GARLIC_REFUSED.get(e.reason, 'internal'), e)
        except (garlic.Unavailable, garlic.JobTimedOut) as e:
            failed('garlic_unavailable', e)
        except garlic.NetworkError as e:        # no answer at all, after the tries garlic.py makes: the connection or GarlicSaves
            failed('garlic_unreachable', e)
        except garlic.JobFailed as e:           # the worker's own message, when it is a known one (job_failed_code)
            code = job_failed_code(e)
            if code is None:
                internal(e)
            else:
                failed(code, str(e))
        except Exception as e:
            internal(e)
        finally:
            kill_proc()
    threading.Thread(target=run, daemon=True).start()
    return JOB['id']


def stage(s, **kw):
    with LOCK:
        now = time.time()
        if s != JOB.get('stage') or kw.get('slotIndex', JOB.get('slotIndex')) != JOB.get('slotIndex'):
            _stage_ended(now)
            JOB['stageSince'] = now
        JOB.update(stage=s, **kw)
    log('stage: ' + s)


# ---------------- how long a save takes, for the page's estimate (1.53.0) ----------------
# The time each stage of a Save edits job took, the last STAGE_TIMES_KEEP of each, kept in <DATA>/stage-times.json (only
# seconds: nothing about the save). public_state turns them into state.job.estimate while a save of one file runs:
# about how long is left, from this computer's own recent saves, or None until there is one of each stage.
STAGE_TIMES = None
STAGE_TIMES_KEEP = 8
TIMED_STAGES = ('patching', 'encrypting', 'importing')


def _stage_ended(now):
    """Under LOCK: the stage that ends now, with how long it took, in JOB['timings'] (a Save edits job of one save)."""
    if JOB.get('kind') == 'patch' and JOB.get('stage') in TIMED_STAGES and (JOB.get('slotCount') or 1) == 1 \
            and JOB.get('stageSince'):
        JOB.setdefault('timings', []).append((JOB['stage'], max(0.0, now - JOB['stageSince'])))


def stage_times():
    """{stage: [seconds, ...]} of the last Save edits jobs (stage-times.json), read once."""
    global STAGE_TIMES
    if STAGE_TIMES is None:
        try:
            got = json.loads((DATA / 'stage-times.json').read_text('utf-8'))
            STAGE_TIMES = {k: [float(x) for x in got.get(k, [])][-STAGE_TIMES_KEEP:] for k in TIMED_STAGES}
        except (OSError, ValueError, TypeError, AttributeError):
            STAGE_TIMES = {k: [] for k in TIMED_STAGES}
    return STAGE_TIMES


def remember_stage_times():
    """The stage times of the job that just ended well, added to stage-times.json (a job that reused an encrypted
    image or kept its edits on this computer is left out: it says nothing about the next send-back)."""
    with LOCK:
        done = list(JOB.get('timings') or [])
    if {k for k, _ in done} != set(TIMED_STAGES):
        return
    times = stage_times()
    for k, secs in done:
        times[k] = (times[k] + [round(secs, 2)])[-STAGE_TIMES_KEEP:]
    try:
        write_private(DATA / 'stage-times.json', json.dumps(times))
    except OSError:
        pass


def job_estimate(job, now):
    """{'seconds': about how long is left, 'late': the current stage is taking much longer than usual} for a running
    Save edits job of one save, from stage_times() (GarlicSaves' own ETA for the encrypt when it gives one); None when
    there is nothing to go on yet, or for any other job."""
    if job.get('kind') != 'patch' or job.get('status') != 'running' or (job.get('slotCount') or 1) != 1:
        return None
    cur = job.get('stage')
    if cur == 'starting':
        cur = 'patching'
    if cur not in TIMED_STAGES:
        return None
    times = stage_times()
    if not all(times[k] for k in TIMED_STAGES):
        return None
    med = {k: sorted(v)[len(v) // 2] for k, v in times.items()}
    spent = max(0.0, now - (job.get('stageSince') or now))
    left = med[cur] - spent
    late = spent > max(2 * med[cur], med[cur] + 15)
    etas = [c.get('eta') for c in (job.get('crypto') or {}).values() if c.get('eta') is not None]
    if cur == 'encrypting' and etas:
        left = max(etas)
        late = False
    rest = TIMED_STAGES[TIMED_STAGES.index(cur) + 1:]
    return {'seconds': int(round(max(1.0, left) + sum(med[k] for k in rest))), 'late': late}


def kill_proc():
    p = PROC['p']; PROC['p'] = None
    if p and p.poll() is None:
        try:
            subprocess.run(['taskkill', '/PID', str(p.pid), '/T', '/F'], stdin=subprocess.DEVNULL, capture_output=True, creationflags=NOWIN) if os.name == 'nt' else p.kill()
        except Exception:
            pass


def spawn(args, env=None, stdin_text=None):
    p = subprocess.Popen(py_cmd(*args), cwd=str(DATA), env=vendor_env(env), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         stdin=subprocess.PIPE, text=True, encoding='utf-8', errors='replace', creationflags=NOWIN)
    PROC['p'] = p
    if stdin_text is not None:
        p.stdin.write(stdin_text); p.stdin.flush()
    return p


def run_tool(args, timeout=120):
    r = subprocess.run(py_cmd(*args), cwd=str(DATA), env=vendor_env(), stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout, creationflags=NOWIN)
    if r.returncode != 0:
        raise Fail('tool_failed', (r.stdout + r.stderr)[-300:])
    return r.stdout


# ---------------- GarlicSaves sign-in (docs/API.md, "Signing in to GarlicSaves")
# One sign-in at a time, in a thread: status idle, starting (asking for a code), waiting (the code is shown until the
# user approves it on GarlicSaves), done or error (with the reason and HTTP status). Each run has a number, so a run that
# was cancelled or replaced changes nothing when it ends.
SIGNIN = {'run': 0, 'status': 'idle', 'code': None, 'link': None, 'until': None, 'error': None, 'http': None, 'stop': None}
# the jobs that go through GarlicSaves (the key relay, decrypt, encrypt): refused with not_signed_in without a key
NEEDS_SIGNIN = ('/api/pair', '/api/download', '/api/retry-decrypt', '/api/patch', '/api/patch-many', '/api/upload', '/api/cloud-fix')


def signin_start():
    """Start signing in to GarlicSaves, unless a sign-in is already under way."""
    with LOCK:
        if SIGNIN['status'] in ('starting', 'waiting'):
            return
        stop = threading.Event()
        SIGNIN.update(run=SIGNIN['run'] + 1, status='starting', code=None, link=None, until=None, error=None, http=None, stop=stop)
        run = SIGNIN['run']
    threading.Thread(target=signin_run, args=(run, stop), daemon=True).start()


def signin_end(run, status, error=None, http=None):
    with LOCK:
        if SIGNIN['run'] == run:
            SIGNIN.update(status=status, code=None, link=None, until=None, error=error, http=http)


def signin_run(run, stop):
    def mine():
        return SIGNIN['run'] == run and not stop.is_set()

    def on_code(code, link, seconds):
        with LOCK:
            if mine():
                SIGNIN.update(status='waiting', code=code, link=link, until=time.monotonic() + seconds)
    try:
        got = G.sign_in(on_code, stop)
    except garlic.SignInError as e:             # the reason and the HTTP status only, never GarlicSaves' words
        if e.code == 'cancelled':
            signin_end(run, 'idle')
        else:
            signin_end(run, 'error', e.code, e.status)
        return
    except Exception:
        signin_end(run, 'error', 'internal')
        return
    with LOCK:
        if not mine():
            return                              # cancelled while the last answer came: its key isn't kept
        try:
            keep_signin(got)
        except (Fail, OSError):                 # config.json couldn't be written: nothing is kept
            signin_end(run, 'error', 'not_saved')
            return
        SIGNIN.update(status='done', code=None, link=None, until=None, error=None, http=None)


def keep_signin(got):
    """Store a new Free GarlicSaves OAuth sign-in in config.json (mode 600) and activate Free mode.
    Preserves any optional Priority Donor API key so the user can switch between Free and Priority anytime."""
    with LOCK:
        creds = stored_credentials(CFG)
        entry = {'key': got['worker_key'], 'installation': got['installation_id'],
                 'username': got['username'], 'authKind': 'oauth'}
        creds['oauth'] = entry
        saved_map = {m: _cred_to_cfg(v) for m, v in creds.items() if v}
        save_config(**{SIGNED_IN: _cred_to_cfg(entry), SAVED_CREDS: saved_map})
        ACCOUNT['signin'] = entry
        G.key = DEV_KEY or got['worker_key']
        G.refused_key = None
    rebuild_backends()


def signin_cancel():
    with LOCK:
        if SIGNIN['status'] in ('starting', 'waiting'):
            SIGNIN['stop'].set()
            SIGNIN.update(run=SIGNIN['run'] + 1, status='idle', code=None, link=None, until=None, error=None, http=None)


def sign_out():
    """Forget all GarlicSaves credentials on this computer (active sign-in + saved Free/Priority credentials).
    Refused while a job runs, which may still need the key."""
    with LOCK:
        if JOB['status'] == 'running':
            raise Fail('busy')
        signin_cancel()
        save_config(remove=(SIGNED_IN, SAVED_CREDS))
        ACCOUNT['signin'] = None
        G.key = DEV_KEY
        G.refused_key = None
        SIGNIN.update(status='idle', error=None, http=None)
    rebuild_backends()


def garlic_state():
    """state.garlic for the page (docs/API.md): whether Vice Custom is signed in to GarlicSaves, saved Free/Priority
    tier availability, and how a sign-in is going. Never the full key."""
    with LOCK:
        a, s = ACCOUNT['signin'], dict(SIGNIN)
        creds = stored_credentials(CFG)
    waiting = s['status'] == 'waiting'
    oauth, apikey = creds.get('oauth'), creds.get('apikey')
    return {'signedIn': bool(G.key), 'username': (a['username'] or None) if a and not DEV_KEY else None, 'stored': bool(a),
            'authKind': (a.get('authKind') or 'oauth') if a and not DEV_KEY else None,
            'keyHint': backends.mask_key(a['key']) if a and not DEV_KEY else '',
            'hasFree': bool(oauth) and not DEV_KEY,
            'freeUsername': (oauth['username'] or None) if oauth and not DEV_KEY else None,
            'hasPriority': bool(apikey) and not DEV_KEY,
            'priorityKeyHint': backends.mask_key(apikey['key']) if apikey and not DEV_KEY else '',
            'devKey': bool(DEV_KEY), 'refused': G.refused(),
            'signin': {'status': s['status'], 'code': s['code'] if waiting else None, 'link': s['link'] if waiting else None,
                       'expiresIn': max(0, math.ceil(s['until'] - time.monotonic())) if waiting and s['until'] else None,
                       'error': s['error'], 'http': s['http']}}


def garlic_health():
    """state.garlicHealth for the status pill (docs/API.md): how GarlicSaves has been answering Save Garage's own requests
    lately (garlic.Health: nothing is sent to find out), or the rate limit it has put on this sign-in. Timings only.
    None until there is something to say."""
    if G.limited():
        return {'state': 'limited', 'minutes': max(1, math.ceil(G.limit_left() / 60))}
    h = G.health.state()
    if not h:
        return None
    return {'state': h['state'], 'kind': h['kind'], 'seconds': h['seconds'], 'minutes': h['ago'] // 60}


def failover_state():
    """state.failover for the usage view (private): only present when a local worker is configured. How GarlicSaves is
    answering, and how many key requests the local worker has served because GarlicSaves couldn't. Counts and timings
    only; nothing about a save or an account."""
    if LOCAL_WORKER is None:
        return None
    r = RELAY['r']
    kind = 'relay' if getattr(LOCAL_WORKER, 'SERVICE', '') in ('the Vice Custom relay', 'the Save Garage relay') else 'worker'
    out = {'worker': True, 'kind': kind, 'localKeys': getattr(r, 'local_keys', 0) if r else 0,
           'garlic': garlic_health(), 'host': (CFG.get('worker') or {}).get('host') if kind == 'worker' else None}
    if isinstance(W, (garlic.FailoverGarlic, backends.ChainCrypto)):
        out['saveJobs'] = dict(W.failovers)
    return out


# ---------------- steps ----------------
def local_ipv4s():
    """(IP, broadcast) for each local IPv4 interface on Windows, macOS, and Linux.
    Uses psutil first because gethostbyname_ex often returns only 127.0.0.1 / 127.0.1.1 on macOS and Linux."""
    import socket
    out, seen = [], set()
    try:
        import psutil
        for addrs in psutil.net_if_addrs().values():
            for a in addrs:
                if a.family == socket.AF_INET and a.address and a.address not in seen:
                    seen.add(a.address)
                    bc = a.broadcast or (a.address.rsplit('.', 1)[0] + '.255')
                    out.append((a.address, bc))
    except Exception:
        pass
    if out:
        return out
    if MAC:
        txt = subprocess.run(['/sbin/ifconfig'], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5).stdout
        return re.findall(r'inet (\d+\.\d+\.\d+\.\d+) netmask \S+ broadcast (\d+\.\d+\.\d+\.\d+)', txt)
    return [(ip, ip.rsplit('.', 1)[0] + '.255') for ip in set(socket.gethostbyname_ex(socket.gethostname())[2])]


def sweep(timeout=2.5):
    """If nobody answers the broadcast, unicast SRCH to every address in this computer's /24. Some routers don't pass broadcasts on (seen with a Mac on Wi-Fi)."""
    import socket, select
    from poc.dt_discovery import SRCH, parse_response
    found, socks = {}, []
    try:
        for ip, _ in local_ipv4s():
            if ip.startswith(('127.', '169.254.', '198.18.')):
                continue
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); socks.append(s)
            s.bind((ip, 0)); s.setblocking(False)
            for n in range(1, 255):
                host = ip.rsplit('.', 1)[0] + '.%d' % n
                if host != ip:
                    try:
                        s.sendto(SRCH, (host, 1006))
                    except OSError:
                        pass
        end = time.time() + timeout
        while socks and time.time() < end:
            for s in select.select(socks, [], [], 0.2)[0]:
                try:
                    d, a = s.recvfrom(4096)
                except OSError:
                    continue
                if d.startswith(b'HTTP/1.1'):
                    found[a[0]] = parse_response(d, a)
    finally:
        for s in socks:
            s.close()
    return list(found.values())


def discover():
    routes = [{'bind': '', 'target': '255.255.255.255'}]
    try:                                        # one broadcast per interface; the global broadcast often leaves through the wrong interface with VPNs or virtual adapters
        for ip, bc in local_ipv4s():
            if not ip.startswith(('127.', '169.254.', '198.18.')):
                routes.append({'bind': ip, 'target': bc})
    except (OSError, subprocess.SubprocessError):
        pass
    out = run_tool(['poc.dt_discovery', '--timeout', '3', '--routes', json.dumps(routes)], timeout=30)
    cons = json.loads(out.strip().splitlines()[-1])['consoles']
    try:                                        # probe the last console used directly (a broadcast cannot reach it from another subnet)
        last = json.loads((DATA / 'last_console.json').read_text('utf-8'))['host']
        if not any(c['host'] == last for c in cons):
            c = probe_host(last)
            if c:
                cons.append(c)
    except Exception:
        pass
    if not cons:
        try:
            cons = sweep()
        except (OSError, subprocess.SubprocessError):
            pass
    # drop transfer processes on this computer that pose as a console (hostId 02000000xxxx)
    found = [{'host': c['host'], 'name': c['name'], 'hostId': c['hostId'], 'firmware': c['firmware']} for c in cons
             if c.get('hostId') and not c['hostId'].startswith('0200000000') and not c['host'].startswith('127.')]
    FOUND.clear()
    FOUND.update({c['host']: (time.monotonic(), c) for c in found})
    return found


FOUND, FOUND_FOR = {}, 600                      # cache discovered consoles so a dropped UDP re-probe doesn't lose them


def picked_host(host):
    """Resolve a console at host: probe now, fall back to recent discovery cache if second UDP packet drops, else retry."""
    c = probe_host(host)
    if c:
        return c
    at, seen = FOUND.get(host, (None, None)) if isinstance(host, str) else (None, None)
    if seen and time.monotonic() - at <= FOUND_FOR:
        return dict(seen)
    return probe_host(host)


def probe_host(host):
    out = run_tool(['poc.dt_discovery', '--broadcast', host, '--timeout', '3'], timeout=30)
    cons = json.loads(out.strip().splitlines()[-1])['consoles']
    return cons[0] if cons else None


def _select_console(c):
    """Make c (probe_host's answer) the console in use: what POST /api/console and /api/console/last do. Picks up its
    latest download only as restore_session() does after a restart (restorable(): at most RESTORE_HOURS old and never
    sent back), so a save sent back since, or one the player may have played on since, is never opened without asking:
    sending it would put every save of that old download back on the PS5. An older download is opened from the list,
    where the page warns first."""
    with LOCK:
        STATE['console'] = {'host': c['host'], 'name': c['name'], 'hostId': c['hostId'], 'firmware': c['firmware']}
        STATE.update(session=None, slots=[], skipped=[], users=[], readyToUpload=False, user=None, entryId=None, reuseSummary=None,
                     titleCopy=None)
        refresh_paired()
        try:
            restore_session()
        except Exception as e:
            log('restore skipped: %r' % e)
        if JOB['status'] != 'running':      # what a recovery cut short by closing Save Garage left
            sweep_recoveries(console_dir() / 'sessions')
        (DATA / 'last_console.json').write_text(json.dumps({'host': c['host']}), 'utf-8')


def refused_key_request(t0):
    """Pairing and sending back can't go on without the keys of a transfer-key request either: when one GarlicSaves
    turned down (KEY_REFUSED) has ended since t0, a time.monotonic() value, raise its code, with its line as the detail."""
    for d in relay().derivations.since(t0):
        why = d.reason()
        if d.answered is False and why in KEY_REFUSED:
            raise Fail(KEY_REFUSED[why], d.summary())


def job_pair():
    c = STATE['console']; prefix_path().parent.mkdir(parents=True, exist_ok=True)
    opts = {'ps5Ip': c['host'], 'hostId': c['hostId'], 'systemVersion': c['firmware'], 'oracleHost': '127.0.0.1', 'oraclePort': relay().port,
            'prefixPath': str(prefix_path()), 'duration': 300}
    t0 = time.monotonic()
    p = spawn(['poc.dt_pair', '-'], stdin_text=json.dumps(opts) + '\n')
    stage('pair_waiting_console')
    ok = False
    for line in p.stdout:
        line = line.strip(); log(line)
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get('type') == 'status' and 'connected' in ev.get('message', ''):
            stage('pair_reading')
        if ev.get('type') == 'paired':
            ok = True
        if ev.get('type') == 'error':
            refused_key_request(t0)             # GarlicSaves turned the sign-in down: say so, not just "pairing failed"
            raise Fail('pair_failed', ev.get('message'))
    p.wait()
    if not ok:
        refused_key_request(t0)
        raise Fail('pair_failed')
    refresh_paired(); stage('paired')


def sfo_fields(path):
    p = Path(path).read_bytes(); out = {}
    magic, ver, kt, dt, n = struct.unpack_from('<4sIIII', p, 0)
    for i in range(n):
        ko, fmt, ln, mx, do = struct.unpack_from('<HHIII', p, 20 + 16 * i)
        k = p[kt + ko:p.index(b'\0', kt + ko)].decode()
        d = p[dt + do:dt + do + ln]
        out[k] = d.rstrip(b'\0').decode('utf-8', 'replace') if fmt == 0x204 else d
    acct = b''
    for off in (0x1b8, 0x15c):
        v = p[off:off + 8]
        if any(v):
            acct = v; break
    out['_account'] = acct.hex()
    return out


DECRYPT_TRIES = 3                       # decrypts of one slot, in all, before it is left out as unreadable


class Unreadable(Exception):
    """A story slot that can't be read: why is 'damaged' (GarlicSaves kept sending back a copy that isn't a save),
    'decrypt' (the decrypt job itself failed on this file, garlic.JobFailed: 'No saves could be decrypted' for an
    Autosave whose manual saves decrypted fine), 'layout' (a save, but not laid out the way Save Garage knows) or
    'empty' (1.53.0: a good copy of a slot the game hasn't saved anything in, empty_copy()).
    backup: Save Garage's backup service was asked for this slot too and sent back a damaged copy as well (1.52.0)."""

    def __init__(self, name, why, detail='', backup=False):
        super().__init__('%s: %s %s' % (name, why, detail))
        self.why, self.backup = why, backup


class DamagedCopy(Exception):
    """load_slot's check of a decrypted copy (W's check=): the copy at path isn't a readable save, and why (damaged()).
    garlic.FailoverGarlic takes it as a refused result and asks its fallback for the slot (1.52.0)."""

    def __init__(self, problem, path):
        super().__init__(problem)
        self.path = path


def inner_name(name):
    return 'memory.dat' if name == 'sdimg_sce_sdmemory' else name.replace('sdimg_SAVEDATA', '')


EMPTY_HEAD = 0x170                      # an ASAV header's size: the game writes its save from the file's first byte


def empty_copy(name, top):
    """Whether a decrypted slot folder is a good copy of a slot with no save in it (1.53.0, GitHub #157). The Autosave's
    memory.dat is a fixed 2 MiB file that starts out as zeros, and the game writes its save container (ASAV) from byte 0
    (every Autosave seen, 40 copies from three title IDs, holds one at 0 and only there). Until the game saves there, or
    for a PS5 account that opened the game without saving, the file is still zeros. GarlicSaves and Save Garage's backup
    service both hand such a file back as it is, so asking them again can't help: its first EMPTY_HEAD bytes are zero
    and chives.dat (the file as the game wrote it, when the service keeps it) holds no ASAV either. A damaged copy
    (issue #11: a save file starting with ASAV, chives.dat missing) never looks like this."""
    f = top / inner_name(name)
    if not f.is_file() or not (top / 'sce_sys' / 'param.sfo').is_file():
        return False
    with open(f, 'rb') as fh:
        head = fh.read(EMPTY_HEAD)
    if not head or any(head):
        return False
    chives = top / 'chives.dat'
    if chives.is_file():
        try:
            with open(chives, 'rb') as fh:
                wrapped = fh.read(xboxsave.MAX_FILE + xboxsave.PS5_AUTOSAVE_SIZE + 64)
        except OSError:
            return False
        if xboxsave.unwrap_slayer(wrapped) is not None:
            return False                    # the game's save is in there: a copy that wasn't taken apart, so damaged
    return True


def damaged(name, top):
    """Why a decrypted slot folder isn't a readable save copy, or None. GarlicSaves has sent back a damaged copy now and
    then (issue #11: the slot's save file replaced by a 450 KB file starting with ASAV and its chives.dat missing), while
    the same image decrypted fine before and after. A good copy of an empty slot (empty_copy()) isn't damaged: None, and
    the caller leaves it out as 'empty' instead of asking for it again (1.53.0)."""
    f = top / inner_name(name)
    if not f.is_file():
        return 'no %s in it' % inner_name(name)
    if not (top / 'sce_sys' / 'param.sfo').is_file():
        return 'no param.sfo in it'
    with open(f, 'rb') as fh:
        head = fh.read(4)
    if head != b'JSAV':
        if empty_copy(name, top):
            return None
        return 'its save file starts with %r, not JSAV' % head
    return None


def load_slot(sess, name, enc_path, backend=None):
    """Decrypt one save slot and read its balances. A damaged copy is asked for again, up to DECRYPT_TRIES decrypts in all;
    raises Unreadable when the slot still can't be read. A decrypt job that fails (garlic.JobFailed) is about this file
    only and isn't asked for again: Unreadable 'decrypt' at once, so the download goes on with the other slots. Refusals,
    a GarlicSaves that is down and no connection still end the whole job (they would fail every slot the same way).
    backend: what decrypts it, W unless given (an encrypted save file opened on its own picks its own, enc_backend).
    On W with a fallback the user lets step in (garlic.FailoverGarlic), each copy is checked as it comes back (1.52.0):
    a damaged one from GarlicSaves has the fallback (Save Garage's backup service, or the user's own worker) asked for
    the slot at once, and the first good copy is used. When the fallback's copy is damaged too, the slot is left out
    without asking again (Unreadable 'damaged', backup=True when it was Save Garage's backup service). A good copy of
    an empty slot (empty_copy()) is Unreadable 'empty' at once, without asking anyone again (1.53.0)."""
    dec_root = sess / 'dec'
    via = backend or W
    for n in range(1, DECRYPT_TRIES + 1):
        refused = []

        def check(path, refused=refused):
            problem = damaged(name, Path(path))
            if problem:
                refused.append(problem)
                raise DamagedCopy(problem, path)
        try:
            try:
                top = Path(via.decrypt(str(enc_path), str(dec_root), on_status=lambda s: log('decrypt %s: %s' % (name, s)),
                                       **(crypto_kw(name, 'decrypt', check=check) if via is W else {})))
            finally:
                crypto_end(name)
        except DamagedCopy as e:                # refused by the check: the fallback was off, busy or damaged too
            problem, top = str(e), Path(e.path)
        except garlic.JobFailed as e:
            log('decrypt %s: the decrypt job failed (%s)' % (name, scrub(str(e))[:200]))
            raise Unreadable(name, 'decrypt', scrub(str(e))[:200])
        else:
            problem = damaged(name, top)
            if not problem and empty_copy(name, top):
                log('decrypt %s: the slot is empty, the game hasn\'t saved anything in it' % name)
                raise Unreadable(name, 'empty')
            if not problem:
                try:
                    return read_slot(name, top)
                except Exception as e:          # a JSAV copy laid out in a way the reader doesn't know
                    raise Unreadable(name, 'layout', repr(e))
        if top.parent == dec_root and top.is_dir():
            shutil.rmtree(top)              # so the next copy isn't mixed with this one's files
        if len(refused) > 1:                # GarlicSaves' copy and the fallback's: both damaged, so not asked again
            service = getattr(getattr(W, 'fallback', None), 'SERVICE', 'the worker')
            log('decrypt %s: GarlicSaves and %s both sent back a damaged copy (%s)' % (name, service, problem))
            raise Unreadable(name, 'damaged', problem, backup=BACKUP is not None and W.fallback is BACKUP)
        log('decrypt %s: GarlicSaves sent back a damaged copy (%s)%s' % (name, problem, '; asking again' if n < DECRYPT_TRIES else ''))
    raise Unreadable(name, 'damaged')


def skipped_slot(sess, name, why):
    """How the page lists a slot left out: its file, and its title and when it was saved (savedAt) when the copy's
    param.sfo can be read. Without one, job_download and restore_session take the time from the download's headers."""
    try:
        sfo = sfo_fields(sess / 'dec' / name / 'sce_sys' / 'param.sfo')
    except Exception:
        sfo = {}
    subtitle = sfo.get('SUBTITLE', '')
    return {'file': name, 'subtitle': subtitle if isinstance(subtitle, str) else '', 'why': why,
            'savedAt': savetimes.from_params(sfo.get('PARAMS'))}



# ---------------- sending to another account on the same PS5 ----------------
def ps5_users(lib):
    """The users of the PS5 the session came from (its transfer data): [{'id': 8-hex user ID, 'name'}]. No account IDs."""
    try:
        db = sqlite3.connect((Path(lib) / 'Transfer-Metadata' / 'metadata.db').as_uri() + '?mode=ro', uri=True)
        try:
            rows = db.execute('SELECT user_id, user_name, login_id, online_id FROM user_info_tbl ORDER BY user_id').fetchall()
        finally:
            db.close()
    except sqlite3.Error:
        return []
    return [{'id': '%08x' % u, 'name': n or l or o or 'user'} for u, n, l, o in rows if isinstance(u, int)]


def sfo_account_of(metadata, user_id):
    """The PSN account ID of a PS5 user, in the byte order param.sfo stores it (what GarlicSaves' encrypt and resign take).
    The transfer data holds it as a 64-bit number whose hex digits run the other way."""
    db = sqlite3.connect(Path(metadata).as_uri() + '?mode=ro', uri=True)
    try:
        row = db.execute('SELECT account_id FROM user_info_tbl WHERE user_id = ?', (int(user_id, 16),)).fetchone()
    finally:
        db.close()
    if not row or not isinstance(row[0], int) or not row[0]:
        raise Fail('resign_failed', 'no account ID for that user')
    return (row[0] & 0xffffffffffffffff).to_bytes(8, 'big')[::-1].hex()


RESIGN_TRIES = 3                        # a resign job GarlicSaves rate-limits is sent again after its wait, this many times


def copy_to_user(sess, lib, entry_id, target):
    """The library entry's saves as another PS5 user's: every file re-signed for that user's account by GarlicSaves (one
    resign job a file), registered as a new entry under /user/home/<target>/savedata_prospero/<title>/. Each file keeps
    the PS5's own GFP5 header with only the entry ID and the user in its path changed. Before anything is sent, one
    re-signed file is decrypted again to check it carries the new account. Returns (new entry ID, {'id', 'name'}). A copy
    already made in this session from the same files is used again."""
    users = {u['id']: u for u in ps5_users(lib)}
    if target not in users:
        raise Fail('bad_request')
    meta = Path(lib) / 'Transfer-Metadata' / 'metadata.db'
    account = sfo_account_of(meta, target)
    root_manifest = Path(lib) / 'Transfer-Metadata' / 'manifest.json'
    doc = json.loads(root_manifest.read_text('utf-8'))
    entry = doc[str(entry_id)]
    owner, title = STATE['user']['id'], STATE['title']
    src_dir = Path(lib) / 'Saves' / owner / title
    sources = [src_dir / it['file'] for it in entry['files']]
    if not sources or not all(s.is_file() for s in sources):
        raise Fail('resign_failed', 'a save file of the entry is missing')
    digests = [slotreuse.digest(src) for src in sources]
    work = sess / 'copies' / target
    marker = work / 'copy.json'
    if marker.is_file():
        try:
            m = json.loads(marker.read_text('utf-8'))
            target_entry = doc.get(str(m.get('entry')), {})
            if (m.get('source') == digests and m.get('account') == account
                    and len(target_entry.get('files', [])) == len(sources)
                    and all(slotreuse.digest(lib / 'Saves' / target / title / f['file']) == f['sha256']
                            for f in target_entry['files'])):
                log('copy for %s: using the one made earlier in this session' % users[target]['name'])
                entry_row(meta, int(m['entry']), target, title, int(m.get('size') or 0))
                return int(m['entry']), dict(users[target])
        except (OSError, ValueError, KeyError, TypeError):
            pass
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    out = []
    fresh = []
    account_cache = slotreuse.cache_scope(console_dir(), 'resigned-cache', slotreuse.account_key(owner), title,
                                         slotreuse.account_key(target), slotreuse.account_key(account))
    for i, src in enumerate(sources):
        with LOCK:
            JOB['progress'] = {'files': i, 'total': len(sources)}
        stage('resigning')
        dest = work / src.name
        cached = account_cache / digests[i] / src.name
        try:
            if cached.is_file() and slotreuse.digest(cached) == cached.with_suffix('.sha256').read_text('ascii'):
                shutil.copyfile(cached, dest)
                out.append(dest)
                continue
        except (OSError, ValueError):
            pass
        for attempt in range(RESIGN_TRIES + 1):
            try:
                try:
                    W.resign(str(src), account, str(dest), on_status=lambda s, n=src.name: log('resign %s: %s' % (n, s)),
                             **crypto_kw(src.name, 'resign'))
                finally:
                    crypto_end(src.name)
                break
            except garlic.RateLimited as e:
                if attempt == RESIGN_TRIES:
                    raise
                wait = min(e.retry_after or 60, 75)
                log('resign %s: GarlicSaves is limiting requests, trying again in %d s' % (src.name, wait))
                if pause(wait):
                    raise Fail('cancelled')
            except (garlic.GarlicRefused, garlic.Unavailable, garlic.NetworkError, garlic.JobTimedOut):
                raise
            except garlic.GarlicError as e:
                raise Fail('resign_failed', '%s: %s' % (src.name, e))
        # A re-sign keeps the image's own param.sfo, which is encrypted inside it, so its block counts can't be checked
        # here (CE-100028-1; encsave.check_allocation): only that the copy is the size of the image it came from.
        if dest.stat().st_size != src.stat().st_size:
            log('Image allocation of %s: unchecked; the re-signed copy is %d bytes, the original %d.'
                % (src.name, dest.stat().st_size, src.stat().st_size))
        fresh.append((dest, cached))
        out.append(dest)
    with LOCK:
        JOB['progress'] = {'files': len(sources), 'total': len(sources)}
    # check one copy: decrypted again, it must carry the new account (the smallest story slot, else the first file)
    if fresh:
        created = [src for src, _ in fresh]
        probe = min((d for d in created if SLOT_RE.fullmatch(d.name)), key=lambda d: d.stat().st_size, default=created[0])
        stage('resign_check')

        def readable(path):                     # a damaged copy from GarlicSaves: the fallback decrypts it (1.52.0)
            problem = damaged(probe.name, Path(path)) if SLOT_RE.fullmatch(probe.name) else None
            if problem:
                raise DamagedCopy(problem, path)
        try:
            try:
                top = Path(W.decrypt(str(probe), str(work / 'check'), on_status=lambda s: log('check %s: %s' % (probe.name, s)),
                                     **crypto_kw(probe.name, 'decrypt', check=readable)))
            finally:
                crypto_end(probe.name)
        except DamagedCopy as e:
            log('check %s: the decrypted copy is damaged (%s)' % (probe.name, e))
            raise Fail('resign_failed', "the copy couldn't be checked: its decrypted copy is damaged")
        got = sfo_fields(top / 'sce_sys' / 'param.sfo').get('_account')
        if got != account:
            raise Fail('resign_failed', 'the copy is still signed for another account')
        resign_allocation_check(top, probe)
    for src, cachefile in fresh:
        try:
            slotreuse.private_dir(cachefile.parent)
            with tempfile.TemporaryDirectory(dir=cachefile.parent) as tmp:
                staged = Path(tmp) / 'image'
                shutil.copyfile(src, staged)
                checksum = Path(tmp) / 'hash'
                checksum.write_text(slotreuse.digest(staged), 'ascii')
                os.replace(staged, cachefile)
                os.replace(checksum, cachefile.with_suffix('.sha256'))
            slotreuse.prune_cache(console_dir() / 'resigned-cache' / 'v2')
        except OSError:
            log('Could not cache a re-signed slot.')
    new_id = register_copy(lib, entry_id, entry, target, title, out)
    marker.write_text(json.dumps({'source': digests, 'account': account, 'entry': new_id, 'size': sum(f.stat().st_size for f in out)}), 'utf-8')
    log('copy for %s: %d files re-signed and checked, entry %d' % (users[target]['name'], len(out), new_id))
    return new_id, dict(users[target])


def register_copy(lib, entry_id, entry, target, title, files):
    """Add the re-signed files as a library entry of user target: payloads under Saves/<target>/<title>/, the entry in
    both manifests (as dt_metadata.persist_manifest_entry writes them) and its row in the transfer data. Returns its ID."""
    lib = Path(lib)
    meta = lib / 'Transfer-Metadata' / 'metadata.db'
    root_manifest = lib / 'Transfer-Metadata' / 'manifest.json'
    doc = json.loads(root_manifest.read_text('utf-8'))
    db = sqlite3.connect(str(meta))
    try:
        used = {int(k) for k in doc if k.isdigit()} | {r[0] for r in db.execute('SELECT id FROM dir_entry_info_tbl')}
        new_id = max(used | {99999}) + 1       # above any ID a console browse gives
        dest = lib / 'Saves' / target / title
        dest.mkdir(parents=True, exist_ok=True)
        items, total = [], 0
        for it, f in zip(entry['files'], files):
            data = f.read_bytes()
            (dest / it['file']).write_bytes(data)
            path = '/user/home/%s/savedata_prospero/%s/%s' % (target, title, it['file'])
            header = bytearray.fromhex(it['header'])
            if len(header) != 1304 or header[276:1300].split(b'\0', 1)[0].decode() != it['path']:
                raise Fail('resign_failed', 'unexpected transfer header for ' + it['file'])
            struct.pack_into('<I', header, 4, new_id)
            header[276:1300] = bytes(1024)
            header[276:276 + len(path)] = path.encode()
            struct.pack_into('<Q', header, 0x20, len(data))
            struct.pack_into('<Q', header, 0xF0, len(data))
            items.append({'path': path, 'file': it['file'], 'size': len(data), 'sha256': hashlib.sha256(data).hexdigest(),
                          'header': header.hex()})
            total += len(data)
        final = bytearray.fromhex(entry['final_header'])
        struct.pack_into('<I', final, 4, new_id)
        new_entry = {'files': items, 'final_header': final.hex()}
        doc[str(new_id)] = new_entry
        tmp = root_manifest.with_name(root_manifest.name + '.copy.tmp')
        tmp.write_text(json.dumps(doc, indent=2) + '\n', 'utf-8')
        os.replace(tmp, root_manifest)
        em = lib / 'Transfer-Metadata' / str(new_id)
        em.mkdir(parents=True, exist_ok=True)
        (em / 'manifest.json').write_text(json.dumps({'entry_id': new_id, 'files': items, str(new_id): new_entry}, indent=2) + '\n', 'utf-8')
    finally:
        db.close()
    entry_row(meta, new_id, target, title, total)
    return new_id


def entry_row(meta, new_id, target, title, total):
    """Make the transfer data hold exactly one row for the target user's save folder of this title: dt_metadata's upload
    builder matches the copy to that row and sends it under the PS5's own entry ID. When the PS5 already listed the folder
    (the account had a save of this title when the saves were downloaded), its row is the one, and a row of ours for the
    same folder is taken out again; otherwise the copy gets a row of its own."""
    path = '/user/home/%s/savedata_prospero/%s/' % (target, title)
    db = sqlite3.connect(str(meta))
    try:
        rows = [r[0] for r in db.execute('SELECT id FROM dir_entry_info_tbl WHERE target_type = 3 AND lower(path) = lower(?)', (path,))]
        console = [r for r in rows if r != new_id]
        if console:
            db.execute('DELETE FROM dir_entry_info_tbl WHERE id = ?', (new_id,))
        elif not rows:
            db.execute('INSERT INTO dir_entry_info_tbl (id, path, partition, target_type, target_subtype, title_id, content_id, actual_size, '
                       'transfer_size, required_size, required_zone_size) VALUES (?, ?, 1, 3, 0, \'\', \'\', ?, ?, ?, 0)',
                       (new_id, path, total, total, total))
        db.commit()
    finally:
        db.close()


# sce_sdmemory is the game's autosave (what Continue loads); its memory.dat has the same format as manual saves
SLOT_RE = re.compile(r'sdimg_(SAVEDATASARC\d+|sce_sdmemory)')


def read_slot(name, top, standalone=False):
    """Read a save slot's balances from its decrypted folder, and when the PS5 last wrote it (savedAt, from its param.sfo:
    savetimes.py; None for a file on its own, which has none)."""
    inner = inner_name(name)
    f = top / inner
    if not f.is_file():
        raise Fail('unexpected_save_layout', name)
    sfo = {'_account': None, 'SUBTITLE': inner} if standalone else sfo_fields(top / 'sce_sys' / 'param.sfo')
    data = f.read_bytes()
    info = money.scan(data)
    try:                                        # ammo each protagonist carries
        ammo = savedit.ammo(savedit.section(data, money.SEC_INV))
    except Exception:
        ammo = []
    return {'file': name, 'inner': inner, 'subtitle': sfo.get('SUBTITLE', ''), 'revision': sfo.get('SAVEDATA_REVISION', b'').hex() if isinstance(sfo.get('SAVEDATA_REVISION'), bytes) else '',
            'dir': str(top), 'account': sfo['_account'], 'items': info['items'], 'ledger': info['ledger'], 'ammo': ammo,
            'size': len(data), 'sizeLimit': savedit.AUTOSAVE_MAX if name == savedit.AUTOSAVE_FILE else None,
            'savedAt': savetimes.from_params(sfo.get('PARAMS')), 'modified': False, 'changes': [], 'applied': None,
            'draftKey': drafts.key_for(name, data, '' if standalone else str(top))}     # which save the page's unsaved edits belong to (drafts.py)


def draft_store():
    """The unsaved edits the page keeps here across a restart (drafts.py), in the data folder."""
    return drafts.Store(DATA / 'drafts')


def draft_keys():
    """The draftKeys of the saves open now: the only drafts the page may read or write."""
    with LOCK:
        return {s.get('draftKey') for s in STATE.get('slots') or [] if s.get('draftKey')}


# ---------------- detail data for the editor ----------------
CACHE = {}


def slot_by_file(name):
    return next((s for s in STATE['slots'] if s['file'] == name), None)


def slot_bytes(slot):
    return (Path(slot['dir']) / slot['inner']).read_bytes()


def slot_latest_bytes(slot):
    """Latest bytes for a slot: edited file if modified, else original."""
    sess = STATE.get('session')
    if sess:
        sp = Path(sess)
        if STATE.get('localEdit'):
            ed = sp / 'edited' / slot['inner']
            if ed.is_file():
                return ed.read_bytes()
        else:
            mod = sp / 'mod' / Path(slot['dir']).name / slot['inner']
            if mod.is_file():
                return mod.read_bytes()
    return slot_bytes(slot)


def record_recent_bytes(raw_bytes, inner_name, *, action='saved_copy', platform='local', slot_file='',
                        mission='', changes=None, mirror_downloads=True, session_key=''):
    """Best-effort archive into DATA/recent-saves and Downloads/Vice Custom Saves."""
    try:
        return recentsaves.record(
            DATA, raw_bytes, inner_name,
            action=action, platform=platform, slot_file=slot_file,
            mission=mission, changes=changes,
            mirror_downloads=mirror_downloads, session_key=session_key,
        )
    except Exception:
        return None


def record_recent_slot(slot, action='saved_copy', platform=None, mirror_downloads=True):
    """Archive a slot's latest bytes into Recent Saves (and optionally Downloads)."""
    if not slot:
        return None
    plat = platform or ('xbox' if STATE.get('xboxCloudSession') else ('local' if STATE.get('localEdit') else 'ps5'))
    mission = slot.get('subtitle') or ''
    skey = STATE.get('selectionId') or ''
    return record_recent_bytes(
        slot_latest_bytes(slot), slot['inner'],
        action=action, platform=plat, slot_file=slot.get('file', ''),
        mission=mission, changes=slot.get('changes') or [],
        mirror_downloads=mirror_downloads, session_key=skey,
    )


def backup_original_slots(slots, platform='ps5'):
    """Automatically archive untouched original saves before any edit (deduplicated by SHA-256)."""
    backed = 0
    for sl in (slots or []):
        try:
            raw = slot_bytes(sl)
            if not raw:
                continue
            ent = record_recent_bytes(
                raw, sl['inner'],
                action='original_backup', platform=platform, slot_file=sl.get('file', ''),
                mission=sl.get('subtitle') or '', changes=[],
                mirror_downloads=True, session_key=STATE.get('selectionId') or '',
            )
            if ent:
                backed += 1
        except Exception:
            pass
    return backed


def open_folder_in_os(path_target):
    """Open a local folder (or select a file) in Explorer/Finder/xdg-open. Best effort."""
    p = Path(path_target)
    if not p.exists():
        p = p.parent
    if not p.exists():
        raise Fail('bad_slot', 'Folder no longer exists on this computer')
    try:
        if os.name == 'nt':
            if p.is_file():
                subprocess.Popen(['explorer.exe', '/select,' + str(p)], creationflags=NOWIN)
            else:
                os.startfile(str(p))
        elif MAC:
            subprocess.Popen(['open', '-R', str(p)] if p.is_file() else ['open', str(p)])
        else:
            env = None
            if sys.platform.startswith('linux') and getattr(sys, 'frozen', False):
                env = dict(os.environ)
                orig = env.get('LD_LIBRARY_PATH_ORIG')
                if orig:
                    env['LD_LIBRARY_PATH'] = orig
                else:
                    env.pop('LD_LIBRARY_PATH', None)
            subprocess.Popen(['xdg-open', str(p.parent if p.is_file() else p)], env=env)
    except OSError as e:
        raise Fail('internal', str(e)[:160])


def reopen_recent_entry(entry_id):
    """Reopen an archived Recent Save entry directly into the editor."""
    meta, fp = recentsaves.get_entry(DATA, entry_id)
    if meta is None or fp is None:
        raise Fail('bad_slot')
    if not 0 < fp.stat().st_size <= MAX_RECOVERY:
        raise Fail('invalid_recovery_file')
    data = fp.read_bytes()
    with LOCK:
        if JOB['status'] == 'running':
            raise Fail('busy')
        if STATE.get('localEdit'):
            if STATE.get('xboxCloudSession'):
                xbox_cloud().leave_editor()
            else:
                STATE.update(LOCAL_PREVIOUS, localEdit=False)
                LOCAL_PREVIOUS.clear()
                STATE['selectionId'] = secrets.token_hex(12)
                CACHE.clear()
    open_decrypted(
        meta['innerName'],
        data,
        subtitle=meta.get('mission') or '',
        record_original=False,
        session_key=(meta.get('sessionKey') or entry_id) if meta.get('action') == 'saved_edit' else None,
    )


CACHE_BUILDING = {}                             # key -> the lock its one build holds (cached)
_MISSING = object()


def cached(key, fn):
    """fn() for this session, built once: the page asks for the same data from several places at once (four GET
    /api/items when Wardrobe and gear opened, each building it, 1.53.0), so a second request for a key being built
    waits for that build instead of starting its own."""
    k = (STATE['session'],) + key
    got = CACHE.get(k, _MISSING)
    if got is not _MISSING:
        return got
    with LOCK:
        building = CACHE_BUILDING.setdefault(k, threading.Lock())
    with building:
        try:
            got = CACHE.get(k, _MISSING)
            if got is _MISSING:
                got = CACHE[k] = fn()
        finally:
            with LOCK:
                CACHE_BUILDING.pop(k, None)
    return got


def is_ps5_session():
    """Whether the open save is a PS5 one (a console transfer or a PS5 file). False for Xbox Series, VIctory and
    Whiplash saves."""
    if STATE.get('xboxCloudSession'):
        return False
    plat = STATE.get('platform')
    if not isinstance(plat, dict):
        return True
    return str(plat.get('source') or 'ps5').lower() == 'ps5'


def completion_readers(b, parts=None):
    """(key, reader) for every part of the Completion tab. The checklist comes last: run in order with parts = the dict
    the results go into, it checks each line against the other parts' items (itemsAgree) without reading them again."""
    import compendium, discovery, challenges, gyms, activities, checklist, tasks, gangs, robberies, fencing, activities2, hoops, vehicles_compendium, socialposts, storyfixes, sidemissions, hideoutwatches, heistprep, houserepairs, shopintros, rangerewards, encounters, missions, racetrials, trackraces, stylescans
    import collectibles2 as collectibles
    readers = [('stunts', lambda: savedit.stunts(savedit.section(b, money.SEC_STAT))), ('compendium', lambda: compendium.read(b)),
               ('discovery', lambda: discovery.read(b)), ('challenges', lambda: challenges.read(b)), ('gyms', lambda: gyms.read(b)),
               ('activities', lambda: activities.read(b)), ('tasks', lambda: tasks.read(b)),
               ('gangs', lambda: gangs.read(b)), ('robberies', lambda: robberies.read(b)), ('fencing', lambda: fencing.read(b)),
               ('activities2', lambda: activities2.read(b)), ('raceTrials', lambda: racetrials.read(b)), ('trackRaces', lambda: trackraces.read(b)),
               ('rangeRewards', lambda: rangerewards.read(b)), ('hoops', lambda: hoops.read(b)), ('vehicles', lambda: vehicles_compendium.read(b)),
               ('collectibles', lambda: collectibles.read(b)), ('styleScans', lambda: stylescans.read(b)),
               ('missedEvents', lambda: socialposts.read(b)), ('storyFixes', lambda: storyfixes.read(b)),
               ('hideoutWatches', lambda: hideoutwatches.read(b)), ('heistPrep', lambda: heistprep.read(b)),
               ('houseRepairs', lambda: houserepairs.read(b)), ('missions', lambda: missions.read(b)),
               ('shopIntros', lambda: shopintros.read(b)), ('encounters', lambda: encounters.read(b)),
               ('cheats', lambda: challenges.read_cheats(b)),
               ('sidemissions', lambda: sidemissions.read(b))]
    readers.append(('checklist', lambda: checklist.read(b, parts=parts)))
    return readers


def completion_preview(slot, body):
    """The game's 100% checklist as it would be after these stat, gun, item, garage and Completion edits (guns, items and
    garage cars add to the compendium, which the checklist counts). Nothing is written."""
    import checklist
    c = body.get('completion') or {}
    if not isinstance(c, dict) or not isinstance(body.get('stats') or [], list) or not isinstance(body.get('guns') or {}, dict) \
            or not isinstance(body.get('items') or {}, dict) or not isinstance(body.get('garage') or {}, dict):
        raise ValueError('completion, guns, items and garage must be objects and stats a list')
    edits = {'stats': body.get('stats') or [], 'completion': {k: c[k] for k in savedit.COMPLETION_KEYS if c.get(k)}}
    for part in ('guns', 'items', 'garage'):
        if body.get(part):
            edits[part] = body[part]
    b = slot_bytes(slot)
    try:
        nb, _ = savedit.apply(b, edits)
    except Exception as e:                      # find which parts fail on their own, so the page can say which
        failed = []
        for k, v in edits['completion'].items():
            try:
                savedit.apply(b, {'completion': {k: v}})
            except Exception:
                failed.append(k)
        for part in ('guns', 'items', 'garage'):
            if edits.get(part):
                try:
                    savedit.apply(b, {part: edits[part]})
                except Exception:
                    failed.append(part)
        if edits['stats']:
            try:
                savedit.apply(b, {'stats': edits['stats']})
            except Exception:
                failed.append('stats')
        return {'ok': False, 'failed': failed, 'detail': repr(e)[:200]}
    r = checklist.read(nb, items=False)
    return {'ok': True, 'overall': r['overall'],
            'lines': [{'key': l['key'], 'value': l.get('value'), 'of': l.get('of'), 'percent': l.get('percent'), 'done': l.get('done')} for l in r['lines']]}


def slot_featured(slot):
    return cached(('featured', slot['file']), lambda: savedit.featured(savedit.section(slot_bytes(slot), money.SEC_STAT)))


def varying_keys():
    """Stat keys whose value differs between the slots of this download (a sign the game actually uses them)."""
    def build():
        vals = {}
        for s in STATE['slots']:
            groups, _ = savedit.stat_rows(savedit.section(slot_bytes(s), money.SEC_STAT))
            for g, G in groups.items():
                for r in range(len(G['value'])):
                    vals.setdefault((g, G['base'][r], G['qual'][r], G['owner'][r]), set()).add(json.dumps(G['value'][r]))
        return {k for k, v in vals.items() if len(v) > 1}
    return cached(('varies',), build)


def slot_weapons(slot):
    return cached(('weapons', slot['file']), lambda: savedit.weapons(savedit.section(slot_bytes(slot), money.SEC_INV)))


def slot_guns(slot):
    """The guns each character can be given (guns.py), or None with the reason when the save can't show them."""
    def build():
        import guns
        try:
            return guns.read(slot_bytes(slot)), None
        except Exception as e:                  # a save this can't read leaves the rest of the Ammo tab working
            return None, repr(e)[:200]
    return cached(('guns', slot['file']), build)


def slot_consumables(slot):
    """Each character's consumables and the most it carries (consumables.py), or None with the reason when the save
    can't show them, for the Ammo tab."""
    def build():
        import consumables
        try:
            return consumables.read(slot_bytes(slot)), None
        except Exception as e:                  # a save this can't read leaves the rest of the Ammo tab working
            return None, repr(e)[:200]
    return cached(('consumables', slot['file']), build)


def slot_missing_ammo(slot):
    """Ordinary ammo types each character doesn't carry yet (ammo.py, experimental), or None with the reason when the
    save can't show them, for the Ammo tab."""
    def build():
        import ammo as ammo_add
        try:
            return ammo_add.read(slot_bytes(slot)), None
        except Exception as e:                  # a save this can't read leaves the rest of the Ammo tab working
            return None, repr(e)[:200]
    return cached(('missingAmmo', slot['file']), build)


def slot_items(slot):
    """What each character has of the item catalogue (items.py), for the Wardrobe and gear section, and the saved outfits
    each can be given (outfits.py, its Saved outfits part: None with the reason in errors when this save can't show them)."""
    def build():
        import items
        b = slot_bytes(slot)
        out = items.read(b)
        out['sizeLimit'] = slot.get('sizeLimit')
        out['removable'] = items.removable_status(b)       # shop cosmetics (hair, make-up, tattoos) the Remove button can take out
        try:                                    # 1.52.0: why the salon may be stuck (Show details under the Remove button)
            out['salonReport'] = items.salon_report(b)
        except Exception:
            out['salonReport'] = {'problem': 'items_layout', 'characters': {}}
        try:                                    # owned garments Remove owned clothing can take out (removeclothes.py, issue #129)
            import removeclothes
            out['removableClothing'] = removeclothes.status(b)
        except Exception as e:                  # a save this can't read leaves the rest of the section working
            out['removableClothing'] = {'lucia': {'problem': 'items_layout'}, 'jason': {'problem': 'items_layout'}}
        import weaponunlocks
        out['variantStates'] = weaponunlocks.status(b)     # owned weapon variants the locker won't equip yet (fixVariants)
        import givetools
        out['giveTools'] = givetools.read(b)
        try:
            import outfits
            out['outfits'], out['errors'] = outfits.read(b), {}
            try:
                out['trunkOutfits'] = outfits.trunk_assignments(b)
            except Exception as te:
                out['trunkOutfits'] = None
                out['errors']['trunkOutfits'] = repr(te)[:200]
        except Exception as e:                  # a save this can't read leaves the rest of the section working
            out['outfits'], out['errors'] = None, {'outfits': repr(e)[:200]}
        try:                                    # an inventory that breaks a rule: what is wrong and what can be repaired
            import invrepair
            out['invRepair'] = invrepair.read(b)
        except Exception as e:                  # a save this can't read leaves the rest of the section working
            out['invRepair'] = None
            out['errors']['invRepair'] = repr(e)[:200]
        try:                                    # Lucia's story hairstyle now and the ones on offer (storyhair.py)
            import storyhair
            out['storyHair'] = storyhair.read(b)
        except Exception as e:                  # a save this can't read leaves the rest of the section working
            out['storyHair'] = None
            out['errors']['storyHair'] = repr(e)[:200]
        try:                                    # the parlours' tattoos, and which ones each character has (tattoos.py)
            import tattoos
            out['tattoos'] = tattoos.read(b)
        except Exception as e:                  # a save this can't read leaves the rest of the section working
            out['tattoos'] = None
            out['errors']['tattoos'] = repr(e)[:200]
        try:                                    # the Barber: hair, colours, beards, brows and lashes now and on offer (barber.py)
            import barber
            out['barber'] = barber.read(b)
        except Exception as e:                  # a save this can't read leaves the rest of the section working
            out['barber'] = None
            out['errors']['barber'] = repr(e)[:200]
        try:                                    # Lucia's Nail Salon: manicure & pedicure (nails.py)
            import nails
            out['nails'] = nails.read(b)
        except Exception as e:
            out['nails'] = None
            out['errors']['nails'] = repr(e)[:200]
        try:                                    # Magazine beards, hairstyles and makeup shop unlocks (magstyles.py)
            import magstyles
            out['magazineStyles'] = magstyles.read(b)
        except Exception as e:
            out['magazineStyles'] = None
            out['errors']['magazineStyles'] = repr(e)[:200]
        try:                                    # Character looks / working NPC Swap (charlooks.py, PS5 & Xbox proven)
            import charlooks
            out['charLooks'] = charlooks.read(b, lazy=True)
        except Exception as e:
            out['charLooks'] = None
            out['errors']['charLooks'] = repr(e)[:200]
        try:                                    # Curated NPC garments with render-cache entries (npcwear.py)
            import npcwear
            out['npcWear'] = npcwear.read(b)
        except Exception as e:
            out['npcWear'] = None
            out['errors']['npcWear'] = repr(e)[:200]
        try:                                    # Curated eye-colour kits with render-cache entries (eyecolour.py)
            import eyecolour
            out['eyeColour'] = eyecolour.read(b)
        except Exception as e:
            out['eyeColour'] = None
            out['errors']['eyeColour'] = repr(e)[:200]
        try:                                    # Jason's custom-colour fursuit (fursuit.py, Save Garage 1.68.0)
            import fursuit
            out['fursuit'] = fursuit.read(b)
        except Exception as e:
            out['fursuit'] = None
            out['errors']['fursuit'] = repr(e)[:200]
        try:                                    # Jason's Poncho & Backpacks selector (ponchobag.py)
            import ponchobag
            out['ponchoBag'] = ponchobag.read(b)
        except Exception as e:
            out['ponchoBag'] = None
            out['errors']['ponchoBag'] = repr(e)[:200]
        return out
    return cached(('items', slot['file']), build)


def slot_looks_now(slot):
    """Latest charLooks state for Lucia & Jason from the slot's current (edited or original) save bytes."""
    import charlooks
    b = slot_bytes(slot)
    r = charlooks.read(b, lazy=True)
    return {
        'written': bool(slot.get('modified')),
        'characters': {
            w: {'now': c.get('now'), 'cacheMissing': bool(c.get('cacheMissing')), 'problem': c.get('problem')}
            for w, c in (r.get('characters') or {}).items()
        },
    }


def slot_garage(slot):
    """The Garage section's data for one save (garage.read): its vehicles, garages and spots, every property, the model
    catalogue and the budgets, with the Autosave's size limit."""
    def build():
        import carguns, garage
        b = slot_bytes(slot)
        out = garage.read(b)
        try:
            out['carGuns'] = carguns.read(b)
        except Exception:
            out['carGuns'] = None
        out['sizeLimit'] = slot.get('sizeLimit')
        return json.dumps(out, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    return cached(('garage', slot['file']), build)


ITEM_CATALOG = {}


def item_catalog():
    """The item catalogue as JSON bytes, built once."""
    if 'b' not in ITEM_CATALOG:
        import items
        ITEM_CATALOG['b'] = json.dumps(items.catalog(), ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    return ITEM_CATALOG['b']


def garment_catalog():
    """The clothing catalogue (garments.py, read only: names, categories, outfits, links) as JSON bytes, built once."""
    if 'g' not in ITEM_CATALOG:
        import garments
        ITEM_CATALOG['g'] = json.dumps(garments.build(), ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    return ITEM_CATALOG['g']


def garment_names(lang):
    """The wardrobe's garment names in one of the page's languages (garmentnames_i18n.py, display only) as JSON bytes,
    built once per language: {"lang", "names": {item hash: name}, "types": {type token: word}, "gameText": whether the
    game ships text in it}. An unknown language (or English) answers empty maps."""
    key = 'n:' + lang
    if key not in ITEM_CATALOG:
        import garmentnames_i18n as N
        known = lang in N.LANGS
        ITEM_CATALOG[key] = json.dumps({'lang': lang if known else 'en', 'names': N.names(lang), 'types': N.types(lang),
                                        'gameText': bool(N.LANGS.get(lang))}, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    return ITEM_CATALOG[key]


OUTFIT_ART_EXTS = {'.webp': 'image/webp', '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg'}
OUTFIT_ART_ORDER = {'.webp': 0, '.png': 1, '.jpg': 2, '.jpeg': 3}
OUTFIT_ART_MAX = 16 * 1024 * 1024
_OUTFIT_ART_NAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._ -]{0,95}\.(?:webp|png|jpe?g)$', re.IGNORECASE)
_OUTFIT_ART_KEY = re.compile(r'^[a-z0-9][a-z0-9-]{0,63}$')


def _sniff_image_ext(data):
    """Identify PNG, JPEG or WebP from magic bytes, or None."""
    if not data or len(data) < 12:
        return None
    if data.startswith(b'\x89PNG\r\n\x1a\n'):
        return '.png'
    if data.startswith(b'\xff\xd8\xff'):
        return '.jpg'
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return '.webp'
    return None


def outfit_art_save(key, data):
    """Save one validated user screenshot into <DATA>/outfit-art/<key>.<ext> and return the updated manifest."""
    clean = (key or '').strip().lower()
    if not _OUTFIT_ART_KEY.fullmatch(clean):
        raise Fail('bad_request')
    if not data or len(data) > OUTFIT_ART_MAX:
        raise Fail('bad_request')
    ext = _sniff_image_ext(data)
    if not ext:
        raise Fail('bad_image')
    folder = DATA / 'outfit-art'
    folder.mkdir(parents=True, exist_ok=True)
    target = (folder / f'{clean}{ext}').resolve()
    if folder.resolve() not in target.parents:
        raise Fail('bad_request')
    for old_ext in OUTFIT_ART_EXTS:
        old = (folder / f'{clean}{old_ext}').resolve()
        if folder.resolve() in old.parents and old != target:
            old.unlink(missing_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix='.tmp-art-', dir=str(folder))
    try:
        with os.fdopen(fd, 'wb') as out:
            out.write(data)
        os.replace(tmp_name, target)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    return outfit_art_manifest()


def outfit_art_remove(key):
    """Delete any user-uploaded screenshot for <key> in <DATA>/outfit-art/ and return the updated manifest."""
    clean = (key or '').strip().lower()
    if not _OUTFIT_ART_KEY.fullmatch(clean):
        raise Fail('bad_request')
    folder = DATA / 'outfit-art'
    if folder.is_dir():
        root = folder.resolve()
        for ext in OUTFIT_ART_EXTS:
            p = (folder / f'{clean}{ext}').resolve()
            if root in p.parents and p.is_file():
                p.unlink(missing_ok=True)
    return outfit_art_manifest()


def outfit_art_manifest():
    """Local user-supplied outfit screenshots in ui/art/outfits/ or <DATA>/outfit-art/ (read only: stem -> URL)."""
    items = {}
    sources = ((UI / 'art' / 'outfits', 'art/outfits/'), (DATA / 'outfit-art', '/api/outfit-art/'))
    for folder, prefix in sources:
        if not folder.is_dir():
            continue
        found = {}
        try:
            entries = sorted(folder.iterdir(), key=lambda p: (OUTFIT_ART_ORDER.get(p.suffix.lower(), 9), p.name.lower()))
        except OSError:
            continue
        for f in entries:
            if not f.is_file() or not _OUTFIT_ART_NAME.fullmatch(f.name):
                continue
            ext = f.suffix.lower()
            if ext not in OUTFIT_ART_EXTS:
                continue
            try:
                st = f.stat()
            except OSError:
                continue
            if st.st_size <= 0 or st.st_size > OUTFIT_ART_MAX:
                continue
            stem = f.stem.lower()
            if stem not in found:
                found[stem] = f'{prefix}{quote(f.name)}?m={int(st.st_mtime)}'
        items.update(found)
    return {'items': items}


def outfit_art_file(name):
    """Serve one validated image file from <DATA>/outfit-art/, or None if missing or invalid."""
    clean = unquote(name or '')
    if not _OUTFIT_ART_NAME.fullmatch(clean):
        return None
    ext = Path(clean).suffix.lower()
    ctype = OUTFIT_ART_EXTS.get(ext)
    if not ctype:
        return None
    folder = (DATA / 'outfit-art').resolve()
    if not folder.is_dir():
        return None
    target = (folder / clean).resolve()
    if folder not in target.parents or not target.is_file():
        return None
    try:
        st = target.stat()
        if st.st_size <= 0 or st.st_size > OUTFIT_ART_MAX:
            return None
        data = target.read_bytes()
    except OSError:
        return None
    if OUTFIT_ART_EXTS.get(_sniff_image_ext(data) or '') != ctype:     # a file dropped in by hand that isn't the image its name says
        return None
    return data, ctype


def slot_recordfill(slot):
    """The quick buttons of the Stats tab that clean a record (recordfill.py); None when they can't be worked out."""
    import recordfill

    def build():
        try:
            return recordfill.plans(savedit.section(slot_bytes(slot), money.SEC_STAT))
        except (money.SaveError, ValueError, KeyError, IndexError, TypeError):
            return None
    return cached(('recordfill', slot['file']), build)


def slot_detail(slot):
    guns, err = slot_guns(slot)
    cons, cerr = slot_consumables(slot)
    mammo, merr = slot_missing_ammo(slot)
    errors = {k: v for k, v in (('guns', err), ('consumables', cerr), ('missingAmmo', merr)) if v}
    return {'file': slot['file'], 'featured': slot_featured(slot), 'recordFill': slot_recordfill(slot), 'ammo': slot.get('ammo') or [], 'weapons': slot_weapons(slot),
            'guns': guns, 'consumables': cons, 'missingAmmo': mammo, 'errors': errors, 'applied': slot.get('applied'), 'modified': slot['modified']}


def slot_stats(slot):
    def build():
        t = savedit.stats_table(savedit.section(slot_bytes(slot), money.SEC_STAT))
        vk = varying_keys()
        for G in t['groups']:
            G['varies'] = [r for r in range(len(G['value'])) if (G['key'], G['base'][r], G['qual'][r], G['owner'][r]) in vk]
        return json.dumps(t, ensure_ascii=False).encode('utf-8')
    return cached(('stats', slot['file']), build)


def _completion_label(x):
    """A readable line for a Completion feature's log entry that has no label of its own."""
    if x.get('gym'):
        return 'Gym membership added'
    if x.get('title') or x.get('category') and x.get('n'):
        return 'Challenge completed: ' + str(x.get('category', '')).capitalize()
    if 'added' in x and x.get('group'):
        return 'Compendium: %s added' % x['group']
    if x.get('step') == 'compendium_vehicles':                 # the Completion tab's vehicles, or garage cars it lacked
        return 'Vehicle compendium'
    if 'score' in str(x.get('step', '')):
        return 'Challenge progress kept in step'
    return str(x.get('category') or x.get('feature') or 'Change')


def summarize(plog):
    out = []
    overall = None
    for x in plog:
        w = x.get('what')
        if w == 'money':
            out.append({'kind': x.get('kind'), 'from': x.get('from'), 'to': x.get('to')})
        elif w == 'ammo':
            out.append({'kind': 'ammo', 'label': '%s (%s)' % (x.get('label') or x['type'] + ' ammo', 'Lucia' if x['inv'] == 0 else 'Jason'),
                        'from': x['from'], 'to': x['to']})
        elif w in ('world', 'raw', 'completion', 'guns', 'items', 'consumables', 'missing_ammo', 'outfits', 'equip', 'garage', 'storyhair', 'tattoos', 'barber', 'magazineStyles', 'charlooks', 'npcdress', 'npcwear', 'eyecolour'):
            label = str(x.get('label') or _completion_label(x))
            if w == 'completion' and x.get('step') == 'stat' and label in ('100% completion (overall figure)', '100% completion'):
                # The feature modules and the final checklist refresh use different labels for the same figure.
                if overall is None:
                    overall = {'kind': 'stat', 'label': label, 'from': x['from'], 'to': x['to']}
                    out.append(overall)
                else:
                    overall['to'] = x['to']
                continue
            same = next((c for c in out if c.get('kind') == 'stat' and c['label'] == label), None)
            if same and w == 'completion':
                same['count'] = same.get('count', 1) + 1
            else:
                to = x.get('to', ('%s added' % x['added']) if 'added' in x else 'done')
                out.append({'kind': 'stat', 'label': label, 'from': x.get('from', ''), 'to': to})
                if w == 'charlooks':
                    out[-1].update({k: x[k] for k in ('feature', 'character', 'look', 'parts', 'tested', 'players',
                                                      'cacheSkipped', 'styleRow') if x.get(k) is not None})
        elif w == 'stat':
            label = x.get('label') or 'Stat'
            same = next((c for c in out if c.get('kind') == 'stat' and c['label'] == label), None)
            if same:                                   # bulk edits (such as every stunt) collapse into one line
                same['count'] = same.get('count', 1) + 1
            else:
                out.append({'kind': 'stat', 'label': label, 'from': x['from'], 'to': x['to']})
    return out


RESTORE_HOURS = float(os.environ.get('SAVEGARAGE_RESTORE_HOURS', 6))


def restorable(made, snapshot):
    """Whether the automatic restore after a restart may pick up a download (snapshot), or a recovery made from it: made,
    when it was downloaded or recovered (Unix time), at most RESTORE_HOURS ago and not later than now (a clock that went
    back); not sent back since; not an earlier download used again (reused-from.txt, pull request #33)."""
    return (0 <= time.time() - made <= RESTORE_HOURS * 3600 and not (snapshot / 'uploaded').exists()
            and not (snapshot / 'reused-from.txt').exists())


# What a save's edits were and what they changed (its "changes", which the Send step lists) are kept next to it in the
# session's mod/ folder when they are saved, so both are there again after a restart; restoring the save removes them.
SAVED_EDITS = ('.edits.json', '.changes.json')
SAVED_EDIT_DATE = '.edited-at.txt'


def saved_edits(sess, name):
    """(applied, changes) kept for the save name in sess/mod: None and [] for one that isn't there or can't be read."""
    def kept(suffix, kind):
        try:
            v = json.loads((sess / 'mod' / (name + suffix)).read_text('utf-8'))
        except (OSError, ValueError):
            return None
        return v if isinstance(v, kind) else None
    return kept(SAVED_EDITS[0], dict), kept(SAVED_EDITS[1], list) or []


def saved_edit_date(sess, name):
    """The timestamp of a successfully imported edit, independent of a later encryption attempt's workspace."""
    try:
        return savetimes.checked((sess / 'mod' / (name + SAVED_EDIT_DATE)).read_text('ascii').strip())
    except (OSError, UnicodeError):
        return None


def title_copy(lib, title):
    """Which GTA VI copy a download's saves are from (issue #159), for the page: {'title': its title ID, 'region': the
    store region gtatitles reads from the catalogue, or None when it isn't known, 'several': True when the PS5 has GTA VI
    saves under more than one title ID}. None when the catalogue can't be read."""
    try:
        with closing(sqlite3.connect((Path(lib) / 'Transfer-Metadata' / 'metadata.db').resolve().as_uri() + '?mode=ro', uri=True)) as db:
            info = gtatitles.read(db)
            found = {t for _, _, t in gtatitles.save_entries(db, info['titles'])}
    except (sqlite3.Error, OSError, ValueError):
        return None
    return {'title': title, 'region': gtatitles.region_of(info['content'].get(title)), 'several': len(found | {title}) > 1}


def _session_download_entry(sess):
    """The downloaded GTA VI entry of `sess`: (entry_id, owner, title, user_name), or None. Uses download-entry.txt
    written for the chosen PS5 account; without that file, only matches when there is unambiguously one GTA entry
    with downloaded files."""
    lib = sess / 'lib'
    meta = lib / 'Transfer-Metadata' / 'metadata.db'
    if not meta.is_file():
        return None
    try:
        db = sqlite3.connect(meta.as_uri() + '?mode=ro', uri=True)
        try:
            rows = db.execute('SELECT id, path FROM dir_entry_info_tbl ORDER BY id').fetchall()
            names = {'%08x' % u: n or l or o for u, n, l, o in db.execute('SELECT user_id, user_name, login_id, online_id FROM user_info_tbl')}
            titles = gtatitles.read(db)['titles']
        finally:
            db.close()
    except sqlite3.Error:
        return None
    candidates = []
    for entry_id, path in rows:
        parts = path.strip('/').split('/')
        if len(parts) > 2 and parts[-1] in titles and (lib / 'Saves' / parts[2] / parts[-1]).is_dir():
            candidates.append((entry_id, parts[2], parts[-1]))
    selected = sess / 'download-entry.txt'
    if selected.is_file():
        try:
            picked = selected.read_text('utf-8').strip()
        except OSError:
            return None
        candidates = [c for c in candidates if str(c[0]) == picked]
    elif len(candidates) != 1:
        return None                             # multiple accounts without download-entry.txt: never guess
    if not candidates:
        return None
    entry_id, owner, title = candidates[0]
    return entry_id, owner, title, names.get(owner.lower(), 'user')


def _pending_decrypt():
    """Latest restorable download for the selected PS5 that still has undecrypted story saves (e.g. after a GarlicSaves
    outage), using the account the download was made for. Runs on demand outside LOCK, never in public_state()."""
    with LOCK:
        console = dict(STATE['console']) if STATE.get('console') else None
        active = STATE.get('session')
        local_edit = bool(STATE.get('localEdit'))
    if not console or local_edit:
        return None
    sess_root = DATA / 'consoles' / console['hostId'] / 'sessions'
    if not sess_root.is_dir():
        return None
    active_snap = source_snapshot(Path(active)) if active else None
    sessions = sorted(p for p in sess_root.glob('*') if p.is_dir() and re.fullmatch(r'[0-9]{8}-[0-9]{6}', p.name))
    for sess in reversed(sessions):
        try:
            made = time.mktime(time.strptime(sess.name, '%Y%m%d-%H%M%S'))
        except ValueError:
            continue
        if time.time() - made > RESTORE_HOURS * 3600:
            break
        if time.time() < made:
            continue
        if not (sess / 'orig').is_dir():
            continue                            # aborted attempt before transfer finished
        if (sess / 'uploaded').exists() or (sess / 'reused-from.txt').exists():
            return None                         # a newer download was already sent back or reused
        if active_snap and active_snap == sess:
            return None
        found = _session_download_entry(sess)
        if not found:
            continue
        entry_id, owner, title, uname = found
        save_dir = sess / 'lib' / 'Saves' / owner / title
        imgs = transfer_files(save_dir) if save_dir.is_dir() else []
        slot_imgs = [f for f in imgs if SLOT_RE.fullmatch(f.name)]
        if not slot_imgs:
            continue
        already_ok = sum(1 for f in slot_imgs if (sess / 'dec' / f.name).is_dir() and not damaged(f.name, sess / 'dec' / f.name))
        if already_ok == len(slot_imgs):
            return None                         # newest completed download is already fully decrypted
        return {'session': sess, 'date': sess.name, 'entryId': entry_id, 'owner': owner, 'userName': uname,
                'title': title, 'imgs': imgs, 'slotImgs': slot_imgs, 'decryptedCount': already_ok}
    return None


def pending_decrypt_public():
    """What GET /api/pending-decrypt returns for the Download page: no local paths, hex IDs or section names."""
    p = _pending_decrypt()
    if not p:
        return None
    return {'date': p['date'], 'user': p['userName'], 'slotCount': len(p['slotImgs']), 'decryptedCount': p['decryptedCount']}


def _decrypt_download(sess, lib, entry_id, owner, uname, title, imgs, reuse_source=None, local_group=False):
    """Decrypt every story slot of a downloaded session (reusing already-decrypted valid copies and the slotreuse cache),
    fill save timestamps, publish the session in STATE and end at stage 'ready'."""
    reused = 0
    stage('decrypting')
    slots, skipped = [], []
    backup_bad = False                          # Save Garage's backup service sent back a damaged copy of one too
    for f in imgs:
        if SLOT_RE.fullmatch(f.name):
            try:
                cache = slotreuse.scope(console_dir(), owner, title, f.name)
                dest = sess / 'dec' / f.name
                if dest.is_dir() and not damaged(f.name, dest) and empty_copy(f.name, dest):
                    raise Unreadable(f.name, 'empty')   # decrypted before: still no save in it, not asked for again
                if dest.is_dir() and not damaged(f.name, dest):
                    try:
                        slots.append(read_slot(f.name, dest))
                        reused += 1
                        continue
                    except Exception as exc:
                        log('Reading the already-decrypted slot failed; retrying the downloaded image: %r' % exc)
                try:
                    if slotreuse.cached_dec(cache, f, dest) and not damaged(f.name, dest):
                        slots.append(read_slot(f.name, dest))
                        reused += 1
                        continue
                except Exception as exc:
                    log('Reading the cached slot failed; retrying the downloaded image: %r' % exc)
                if dest.exists():
                    shutil.rmtree(dest)
                slot = load_slot(sess, f.name, f)
                slots.append(slot)
                try:
                    slotreuse.remember_pair(cache, f, Path(slot['dir']), slot['account'])
                except (OSError, ValueError):
                    log('Could not cache the decrypted slot.')
            except Unreadable as u:             # left as it is: the PS5 gets its own copy back unchanged
                if u.why == 'empty':
                    log('%s: left out, the game hasn\'t saved anything in it yet' % f.name)
                else:
                    log('%s: left out, it can\'t be read (%s)' % (f.name, u))
                skipped.append(skipped_slot(sess, f.name, u.why))
                backup_bad = backup_bad or u.backup
    if not slots:
        if skipped:
            whys = {s['why'] for s in skipped}
            bad = 'decrypt_bad_backup' if backup_bad else 'decrypt_bad'     # the backup service sent a damaged copy too
            raise Fail(bad if 'damaged' in whys else 'decrypt_failed' if 'decrypt' in whys
                       else 'save_layout_changed' if 'layout' in whys else 'story_slots_empty',
                       ', '.join(s['file'] for s in skipped))
        raise Fail('no_story_slot')
    slots.sort(key=lambda s: s['file'])
    try:                                        # a time param.sfo couldn't give: the PS5's header of the file
        savetimes.fill_from_headers(slots + skipped, lib, entry_id)
    except Exception as exc:                    # never a reason to fail the download
        log('Could not read when the saves were written: %r' % exc)
    with LOCK:
        STATE['reuseSummary'] = {'decrypted': reused, 'total': len(slots) + len(skipped),
                                 'sourceDate': reuse_source, 'localGroup': bool(local_group)}
        STATE.update(selectionId=secrets.token_hex(12), session=str(sess), user={'id': owner, 'name': uname}, entryId=entry_id, title=title, slots=slots, skipped=skipped,
                     users=ps5_users(lib), readyToUpload=False, fileCount=len(imgs), titleCopy=title_copy(lib, title))
    backup_original_slots(slots, platform='ps5')
    remember_recovery(None)
    stage('ready')


def job_retry_decrypt():
    """Retry GarlicSaves decryption on the latest already-downloaded session without reconnecting to the PS5."""
    if not backend_reachable():
        raise Fail('garlic_unreachable')
    p = _pending_decrypt()
    if not p:
        raise Fail('no_pending_download')
    sess, lib, imgs = p['session'], p['session'] / 'lib', p['imgs']
    log('Retrying decryption of the downloaded save')
    orig = sess / 'orig'
    orig.mkdir(exist_ok=True)
    for f in imgs:
        dst = orig / f.name
        if not dst.is_file():
            shutil.copyfile(f, dst)
    if not (orig / 'hashes.json').is_file():
        (orig / 'hashes.json').write_text(json.dumps({f.name: backup_digest(orig / f.name) for f in imgs}), 'utf-8')
    if not (orig / 'sizes.json').is_file():
        (orig / 'sizes.json').write_text(json.dumps({f.name: f.stat().st_size for f in imgs}), 'utf-8')
    if not (sess / 'download-entry.txt').is_file():
        (sess / 'download-entry.txt').write_text(str(p['entryId']), 'utf-8')
    _decrypt_download(sess, lib, p['entryId'], p['owner'], p['userName'], p['title'], imgs)


def restore_session(selected_session=None):
    """After a restart, pick up the latest download so the power button doesn't have to be pressed again, or the recovery
    made from one that was in use (active-recovery.txt). Reads local files only. That automatic restore skips what
    restorable() rules out: the player may have saved new progress since; a recovery's window starts when it was made.
    selected_session: a download ("YYYYMMDD-HHMMSS") or a recovery ("YYYYMMDD-HHMMSS/<id>") the player picked, opened
    whatever its age (the page warns about older and already sent downloads). True once a session is restored."""
    sessions = sorted(p for p in (console_dir() / 'sessions').glob('*') if p.is_dir() and re.fullmatch(r'[0-9]{8}-[0-9]{6}', p.name))
    recovery = None
    automatic = not selected_session
    if selected_session and '/' in selected_session:
        recovery = resolve_recovery(selected_session, snapshot_history())
        if not recovery:
            return
        selected_session = source_snapshot(recovery).name
    elif not selected_session:
        recovery = resolve_recovery(active_recovery(), snapshot_history())
        if recovery and not restorable(recovery_made(recovery), source_snapshot(recovery)):
            recovery = None                     # too old, sent back or from a reused download: the latest download decides
        if recovery:
            selected_session = source_snapshot(recovery).name
    if selected_session:
        sessions = [s for s in sessions if s.name == selected_session]
    if not sessions:
        return
    sess = sessions[-1]
    try:
        made = time.mktime(time.strptime(sess.name, '%Y%m%d-%H%M%S'))
    except ValueError:
        return
    if automatic and not recovery and not restorable(made, sess):
        return
    if recovery:
        sess = recovery
    lib = sess / 'lib'
    db = sqlite3.connect((lib / 'Transfer-Metadata' / 'metadata.db').as_uri() + '?mode=ro', uri=True)
    try:
        rows = db.execute('SELECT id, path FROM dir_entry_info_tbl ORDER BY id').fetchall()
        names = {'%08x' % u: n or l or o for u, n, l, o in db.execute('SELECT user_id, user_name, login_id, online_id FROM user_info_tbl')}
        titles = gtatitles.read(db)['titles']
    finally:
        db.close()
    candidates = []
    for entry_id, path in rows:
        parts = path.strip('/').split('/')
        if len(parts) > 2 and parts[-1] in titles and (lib / 'Saves' / parts[2] / parts[-1]).is_dir():
            candidates.append((entry_id, parts[2], parts[-1]))
    selected = sess / 'download-entry.txt'
    if selected.is_file():
        picked = selected.read_text('utf-8').strip()
        candidates = [c for c in candidates if str(c[0]) == picked]
    elif len(candidates) > 1:
        return                                  # several accounts or GTA VI copies without download-entry.txt: never guess
    if not candidates:
        return
    entry_id, owner, title = candidates[0]
    slots, skipped = [], []
    for f in sorted((lib / 'Saves' / owner / title).glob('sdimg_*')):
        top = sess / 'dec' / f.name
        if SLOT_RE.fullmatch(f.name) and top.is_dir():
            why = 'damaged' if damaged(f.name, top) else 'empty' if empty_copy(f.name, top) else None
            if not why:
                try:
                    s = read_slot(f.name, top)
                except Exception:
                    why = 'layout'
            if why:                             # left out when it was downloaded, as job_download does
                skipped.append(skipped_slot(sess, f.name, why))
                continue
            orig = sess / 'orig' / f.name
            s['modified'] = orig.is_file() and orig.read_bytes() != f.read_bytes()   # the transfer library already holds an edited save
            s['recovered'] = (sess / 'before-recovery' / f.name).is_file()
            s['modified'] |= s['recovered']
            if s['modified']:                   # the page's CE-100028-1 warning, after a restart too
                made_from = sess / 'mod' / f.name
                s['cloudRisk'] = cloud_risk(f, made_from if made_from.is_dir() else top)
            if s['modified']:                   # edits saved before a restart, and what they changed
                s['applied'], s['changes'] = saved_edits(sess, f.name)
                s['editedAt'] = saved_edit_date(sess, f.name)
            slots.append(s)
    if not slots:
        return
    try:                                        # as job_download: a time param.sfo couldn't give, from the PS5's headers
        savetimes.fill_from_headers(slots + skipped, lib, entry_id)
    except Exception as exc:
        log('Could not read when the saves were written: %r' % exc)
    with LOCK:
        STATE.update(selectionId=secrets.token_hex(12), session=str(sess), user={'id': owner, 'name': names.get(owner.lower(), 'user')}, entryId=entry_id, title=title,
                     slots=slots, skipped=skipped, users=ps5_users(lib), readyToUpload=any(s['modified'] for s in slots),
                     fileCount=len(list((lib / 'Saves' / owner / title).glob('sdimg_*'))), reuseSummary=None,
                     titleCopy=title_copy(lib, title))
    if selected_session:
        remember_recovery(recovery)
    log('restored session ' + sess.name)
    return True


# The transfer code waits up to 300 s (5 min) for each set of keys from the relay while watching the PS5 socket
# (derive_with_oracle in vendor/poc/dt_ppr_client.py), so queued ppr_derive jobs aren't aborted at 30 s while still in queue.
KEY_WAIT = 300
KEY_RETRY_WAIT = 5                      # seconds before the one automatic second try when the key service was too slow
# ... and when GarlicSaves rate limited a key request: until its Retry-After is over (60 s when it gave none), at most 75 s
KEY_LIMIT_WAIT, KEY_LIMIT_MAX = garlic.RATE_WINDOW, 75
# A key request GarlicSaves refused ends the download with the code for its reason. A refused invalid request has none:
# the transfer code's own error gives the code then.
KEY_REFUSED = {'key_disabled': 'key_disabled', 'rate_limited': 'key_rate_limited', 'free_queue_closed': 'free_queue_closed'}
LIMIT_CODES = ('key_rate_limited', 'garlic_rate_limited')     # the error codes of a rate limit GarlicSaves announced


def download_try(opts):
    """Run the download worker once. Returns what it reported, with the last stage it reached."""
    p = spawn(['dl_worker', json.dumps(opts)])
    r = {'entries': [], 'users': [], 'nosave': False, 'err': None, 'files': 0, 'chosen': None, 'stage': None}

    def at(s, **kw):
        r['stage'] = s; stage(s, **kw)
    at('connecting')
    for line in p.stdout:
        line = line.rstrip()
        if line.startswith('[file] saved'):
            r['files'] += 1
            with LOCK:
                JOB['progress'] = {'files': r['files']}
            log('saved file %d' % r['files']); continue
        try:
            ev = json.loads(line)
        except ValueError:
            if line and not line.startswith(('[ddp]', 'host-', 'device-', 'system-', '[file]')):   # [file] paths hold the PS5 user ID
                log(line)
            continue
        t = ev.get('type')
        if t == 'powerRequired':
            at('need_power', needPower=True)
        elif t == 'status' and ev.get('step') == 3:
            at('reading_list', needPower=False)
        elif t == 'status' and ev.get('step') == 4:
            at('downloading', needPower=False)
        elif t == 'entries':
            r['entries'], r['users'] = ev['entries'], ev.get('users') or []
        elif t == 'accounts':                   # several PS5 accounts or GTA VI copies have a save: ask which, then tell the worker
            CHOICE['owner'] = CHOICE['title'] = None; CHOICE['event'].clear()
            at('choose_account', accounts=ev.get('accounts') or [])
            while not CHOICE['event'].wait(0.5):
                if p.poll() is not None:        # cancelled or the worker died
                    break
            if p.poll() is not None or not CHOICE['owner']:
                raise Fail('download_failed', 'cancelled while choosing the account')
            p.stdin.write(json.dumps({'owner': CHOICE['owner'], 'title': CHOICE['title']}) + '\n'); p.stdin.flush()
            at('downloading', accounts=None)
        elif t == 'reused':
            r.setdefault('reusedEntries', []).append(ev['entryId'])
            r.setdefault('reuseDates', {})[ev['entryId']] = ev.get('sourceDate')
        elif t == 'owner':
            r['chosen'], r['chosenTitle'] = ev.get('owner'), ev.get('title')
        elif t == 'nosave':
            r['nosave'] = True
        elif t == 'error':
            r['err'] = ev.get('message')
        elif t == 'log':
            msg = ev.get('message') or ''
            log('Encrypted channel: open' if msg.startswith('Encrypted channel:') else msg)    # not the PS5's address: details get shared in bug reports
    p.wait()
    return r


def download_error(err, reached, late, refused=None):
    """The error code for a failed download try. A key request GarlicSaves refused decides it (refused: that derivation's
    reason, see KEY_REFUSED): the transfer code can't go on without those keys. Otherwise a timeout while the power prompt
    is up is the power button's; any other timeout is the key service's when a derivation of this try gave the transfer
    code no keys in time (late), else the PS5's, which didn't answer."""
    if refused in KEY_REFUSED:
        return KEY_REFUSED[refused]
    m = err.lower()
    if 'timed out' not in m and 'timeout' not in m:
        return 'console_rejected' if 'rejected' in m else 'download_failed'
    if reached == 'need_power':
        return 'power_timeout'
    return 'key_timeout' if late else 'console_timeout'


def pause(seconds):
    """Wait before the automatic second try, with the seconds left in job.wait for the page. True when Cancel ended it."""
    end = time.monotonic() + seconds
    try:
        while True:
            left = end - time.monotonic()
            if left <= 0:
                return False
            with LOCK:
                JOB['wait'] = math.ceil(left)
            if CANCEL.wait(min(1.0, left)):
                return True
    finally:
        with LOCK:
            JOB['wait'] = None


def chosen_entry(entries, owner, title):
    """The downloaded entry of the account and GTA VI copy the worker downloaded (issue #159: an account can have a save
    under two title IDs, and the first one isn't the one picked). Without a choice, only an unambiguous single entry."""
    if owner:
        found = [x for x in entries if x['owner'].lower() == owner.lower() and (not title or x['title'] == title)]
    else:
        found = list(entries)
    if len(found) != 1:
        raise Fail('download_failed', 'the chosen save is not in the download')
    return found[0]


def job_download(reuse=False):
    c = STATE['console']
    if not STATE['paired']:
        raise Fail('not_paired')
    if not backend_reachable():
        raise Fail('garlic_unreachable')
    timestamp = time.time()
    while True:
        sess = (console_dir() / 'sessions') / time.strftime('%Y%m%d-%H%M%S', time.localtime(timestamp))
        try:
            sess.mkdir(parents=True)
            break
        except FileExistsError:
            timestamp += 1
    lib = sess / 'lib'
    lib.mkdir()
    keys = relay()
    opts = {'oracleHost': '127.0.0.1', 'oraclePort': keys.port, 'clientHost': c['host'], 'output': str(lib), 'interface': '',
            'hostId': c['hostId'], 'systemVersion': c['firmware'], 'hardware': 0, 'approvalPrefixPath': str(prefix_path()),
            'waitForSelection': True, 'reuseDownloads': reuse, 'titles': GTA_TITLES}
    for first in (True, False):
        t0 = time.monotonic()
        r = download_try(opts)
        if not r['err']:
            break
        tried = keys.derivations.since(t0)
        late = [d for d in tried if d.late(KEY_WAIT)]
        for d in late:                          # the worker stopped waiting for these: say so in the details
            line = d.report_unanswered()
            if line:
                log(line)
        refused = why = None; detail = r['err']
        for d in tried:                         # a key request GarlicSaves refused: the detail says why, not the closed connection it led to
            w = d.reason()
            if w in KEY_REFUSED:
                refused, why, detail = d, w, d.summary()
                break
        code = download_error(r['err'], r['stage'], late, why)
        # before the power prompt with nothing downloaded yet, one more try: 5 s later when the key service was too slow,
        # once the rate limit is over when GarlicSaves limited the requests
        again = first and r['stage'] == 'connecting' and not (r['files'] or r['entries'])
        if again and code == 'key_timeout':
            log('The key service was slow, trying again')
            stage('key_retry')
            wait = KEY_RETRY_WAIT
        elif again and code == 'key_rate_limited' and (refused.limit_left(KEY_LIMIT_WAIT) or 0) <= KEY_LIMIT_MAX:
            left = refused.limit_left(KEY_LIMIT_WAIT)      # a longer limit (GarlicSaves can ask for an hour) ends the job at once
            wait = min(KEY_LIMIT_WAIT if left is None else left, KEY_LIMIT_MAX)
            log('GarlicSaves is limiting requests, trying again in %d s' % math.ceil(wait))
            stage('key_rate_wait')
        else:
            raise Fail(code, detail)
        if pause(wait):
            raise Fail(code, detail)
    entries, users, chosen = r['entries'], r['users'], r['chosen']
    if r['nosave'] or not entries:
        raise Fail('no_gta_save')
    e = chosen_entry(entries, chosen, r.get('chosenTitle')); owner = e['owner']
    uname = next((u['name'] for u in users if u['id'].lower() == owner.lower()), 'user')
    save_dir = lib / 'Saves' / owner / e['title']
    imgs = transfer_files(save_dir) if save_dir.is_dir() else []        # no folder: the PS5 sent no file of the save
    if not imgs:
        raise Fail('download_failed', 'no files')
    (sess / 'orig').mkdir()
    for f in imgs:
        shutil.copyfile(f, sess / 'orig' / f.name)
    (sess / 'orig/hashes.json').write_text(json.dumps({f.name: backup_digest(sess / 'orig' / f.name) for f in imgs}), 'utf-8')
    (sess / 'orig' / 'sizes.json').write_text(json.dumps({f.name: f.stat().st_size for f in imgs}), 'utf-8')
    (sess / 'download-entry.txt').write_text(str(e['id']), 'utf-8')
    try:
        if e['id'] not in r.get('reusedEntries', []):
            slotreuse.remember_download(sess, e['id'], owner, e['title'])
        else:
            (sess / 'reused-from.txt').write_text(r['reuseDates'][e['id']], 'ascii')
    except (OSError, ValueError, KeyError, sqlite3.Error):
        log('This download has no reusable metadata snapshot.')
    _decrypt_download(sess, lib, e['id'], owner, uname, e['title'], imgs,
                      reuse_source=r.get('reuseDates', {}).get(e['id']),
                      local_group=e['id'] in r.get('reusedEntries', []))


def choose_account(owner, title=None):
    """Called when the user picks a PS5 account, and the GTA VI copy (title ID) when it has saves under several, during
    a download; unblocks job_download. title may be left out only when the account has one copy in job.accounts."""
    with LOCK:
        if JOB['status'] != 'running' or JOB['stage'] != 'choose_account':
            raise Fail('bad_request')
        if title is not None and not isinstance(title, str):
            raise Fail('bad_request')
        found = [a for a in JOB['accounts'] or [] if str(a.get('id')).lower() == str(owner or '').lower()
                 and (title is None or a.get('title') == title)]
        if len(found) != 1:
            raise Fail('bad_request')
        CHOICE['owner'], CHOICE['title'] = str(found[0]['id']), found[0].get('title')
    CHOICE['event'].set()


def patch_edits(body):
    """The edits of a /api/patch body (or one item of /api/patch-many) in the form savedit.apply takes; ValueError for a
    malformed one."""
    if not isinstance(body, dict):
        raise ValueError('edits must be an object')
    edits = {'money': body.get('money', body.get('changes')) or [], 'ammo': body.get('ammo') or [], 'stats': body.get('stats') or []}
    if not all(isinstance(v, list) for v in edits.values()):
        raise ValueError('edits must be lists')
    if any(isinstance(c, dict) and not isinstance(c.get('stacks', False), bool) for c in edits['money']):
        raise ValueError('stacks must be true or false')    # the bank's opt-in to its extra 85,000 stacks
    if any(isinstance(c, dict) and not isinstance(c.get('repair', False), bool) for c in edits['money']):
        raise ValueError('repair must be true or false')    # the BuckMe limit fix (issue #19)
    if any(isinstance(c, dict) and c.get('from') is not None and c['from'] not in money.PENDING_SENDERS for c in edits['money']):
        raise ValueError('from must be one of: ' + ', '.join(money.PENDING_SENDERS))   # who BuckMe pending says it's from
    if body.get('completion'):
        c = body['completion']
        if not isinstance(c, dict):
            raise ValueError('completion must be an object')
        edits['completion'] = {k: c[k] for k in savedit.COMPLETION_KEYS if c.get(k)}
    if body.get('guns'):
        if not isinstance(body['guns'], dict):
            raise ValueError('guns must be an object')
        edits['guns'] = body['guns']
    if body.get('items'):
        if not isinstance(body['items'], dict):
            raise ValueError('items must be an object')
        edits['items'] = body['items']
    if body.get('removeItems'):                 # take out the shop cosmetics that break the hair/make-up/tattoo shops (items.remove)
        if not isinstance(body['removeItems'], dict):
            raise ValueError('removeItems must be an object')
        edits['removeItems'] = body['removeItems']
    if body.get('removeClothing'):              # take owned garments back out of the wardrobe (removeclothes.py, issue #129)
        if not isinstance(body['removeClothing'], dict):
            raise ValueError('removeClothing must be an object')
        edits['removeClothing'] = body['removeClothing']
    if body.get('fixVariants') is not None:     # owned weapon variants made equippable (weaponunlocks.py)
        if body['fixVariants'] is not True and body['fixVariants'] is not False:
            raise ValueError('fixVariants must be true or false')
        if body['fixVariants']:
            edits['fixVariants'] = True
    if body.get('giveTools'):
        if not isinstance(body['giveTools'], dict):
            raise ValueError('giveTools must be an object')
        edits['giveTools'] = body['giveTools']
    if body.get('consumables'):                 # the Ammo tab's consumables, to the most a character carries (consumables.py)
        if not isinstance(body['consumables'], dict):
            raise ValueError('consumables must be an object')
        edits['consumables'] = body['consumables']
    if body.get('missingAmmo'):                 # missing ordinary ammo types, at a full load (ammo.py, experimental)
        if not isinstance(body['missingAmmo'], dict):
            raise ValueError('missingAmmo must be an object')
        edits['missingAmmo'] = body['missingAmmo']
    if body.get('outfits'):                     # the Wardrobe's saved outfits, into empty outfit slots (outfits.py, experimental)
        if not isinstance(body['outfits'], dict):
            raise ValueError('outfits must be an object')
        edits['outfits'] = body['outfits']
    if body.get('outfitEditor'):                # the Custom Outfit Editor's saved-outfit slots (outfiteditor.py, experimental)
        if not isinstance(body['outfitEditor'], dict):
            raise ValueError('outfitEditor must be an object')
        edits['outfitEditor'] = body['outfitEditor']
    if body.get('equip'):                       # equip/unequip an item by hash (equip.py, experimental)
        if not isinstance(body['equip'], dict):
            raise ValueError('equip must be an object')
        edits['equip'] = body['equip']
    if body.get('fixInventory'):                # a character's inventory repaired (invrepair.py, experimental)
        if not isinstance(body['fixInventory'], dict):
            raise ValueError('fixInventory must be an object')
        edits['fixInventory'] = body['fixInventory']
    if body.get('storyHair'):                   # Lucia's story hairstyle and colour (storyhair.py)
        if not isinstance(body['storyHair'], dict):
            raise ValueError('storyHair must be an object')
        edits['storyHair'] = body['storyHair']
    if body.get('tattoos'):                     # the parlours' tattoos, added or taken off (tattoos.py, 1.55.0)
        if not isinstance(body['tattoos'], dict):
            raise ValueError('tattoos must be an object')
        edits['tattoos'] = body['tattoos']
    if body.get('barber'):                      # the Barber: hair, colours, beards, brows and lashes (barber.py, experimental)
        if not isinstance(body['barber'], dict):
            raise ValueError('barber must be an object')
        edits['barber'] = body['barber']
    if body.get('nails'):                       # Lucia's Nail Salon: manicure & pedicure (nails.py, experimental)
        if not isinstance(body['nails'], dict):
            raise ValueError('nails must be an object')
        edits['nails'] = body['nails']
    if body.get('restoreSafehouse'):            # Restore Jason's Key Lento safehouse after Chapter 1 (safehouse.py)
        if not isinstance(body['restoreSafehouse'], dict):
            raise ValueError('restoreSafehouse must be an object')
        edits['restoreSafehouse'] = body['restoreSafehouse']
    if body.get('magazineStyles'):              # Magazine beards, hairstyles and makeup unlocks (magstyles.py, experimental)
        if body['magazineStyles'] is not True and not isinstance(body['magazineStyles'], dict):
            raise ValueError('magazineStyles must be true or an object')
        edits['magazineStyles'] = body['magazineStyles']
    if body.get('charLooks'):                   # Character looks / working NPC Swap (charlooks.py)
        if not isinstance(body['charLooks'], dict):
            raise ValueError('charLooks must be an object')
        edits['charLooks'] = body['charLooks']
    if body.get('npcDress'):                    # Dress an NPC look directly in 9d26590d (npcdress.py)
        if not isinstance(body['npcDress'], dict):
            raise ValueError('npcDress must be an object')
        edits['npcDress'] = body['npcDress']
    if body.get('npcWear'):                     # Curated NPC garments worn now with drawing data (npcwear.py)
        if not isinstance(body['npcWear'], dict):
            raise ValueError('npcWear must be an object')
        edits['npcWear'] = body['npcWear']
    if body.get('eyeColour'):                   # Curated eye-colour kits with drawing data (eyecolour.py)
        if not isinstance(body['eyeColour'], dict):
            raise ValueError('eyeColour must be an object')
        edits['eyeColour'] = body['eyeColour']
    if body.get('fursuit'):                     # Jason's custom-colour fursuit (fursuit.py, experimental)
        if not isinstance(body['fursuit'], dict):
            raise ValueError('fursuit must be an object')
        edits['fursuit'] = body['fursuit']
    if body.get('ponchoBag'):                   # Jason's Poncho & Backpacks selector (ponchobag.py, experimental)
        if not isinstance(body['ponchoBag'], dict):
            raise ValueError('ponchoBag must be an object')
        edits['ponchoBag'] = body['ponchoBag']
    if body.get('garage'):                      # the Garage section's cars and properties (garage.py)
        if not isinstance(body['garage'], dict):
            raise ValueError('garage must be an object')
        edits['garage'] = body['garage']
    if body.get('bypassItemLimit') is True:
        edits['bypassItemLimit'] = True
    if body.get('carGuns'):                     # Guns on any parked road vehicle (carguns.py, experimental)
        if not isinstance(body['carGuns'], dict):
            raise ValueError('carGuns must be an object')
        edits['carGuns'] = body['carGuns']
    if body.get('raw'):
        if not isinstance(body['raw'], list):
            raise ValueError('raw must be a list')
        edits['raw'] = body['raw']
    if body.get('world'):
        if not isinstance(body['world'], dict):
            raise ValueError('world must be an object')
        edits['world'] = {k: body['world'][k] for k in WORLD_KEYS if body['world'].get(k) is not None}
    return edits


# Saves encrypted at the same time by "Save edits to all saves" (1.51.0). Each encrypt waits in GarlicSaves' queue, so
# one after the other a batch waited for the queue once per save; two at a time it waits about half as long. The
# backup service still gets one request at a time (garlic.FailoverGarlic's gate). The saves are still imported, and
# their outcome decided, in order. 1.53.0: a save's encrypt starts as soon as its edits are applied, while the next
# saves' edits are applied, instead of after all of them.
ENCRYPT_AT_ONCE = 2


def job_patch_many(items):
    """Several saves' edits in one job (issue #27). A save whose edits change nothing is passed over. An Autosave that
    would get too big (save_autosave_too_big) is passed over too: the other saves are still saved, and the job ends with
    that refusal, naming the Autosave (1.51.0: a manual save's edits copied to the Autosave by Copy to other saves stopped
    "Save edits to all saves" before the manual save was saved). Any other refusal stops the job there, and the saves
    before it stay saved. The edits are applied one save after the other, and each edited save is encrypted as soon as
    it is ready, ENCRYPT_AT_ONCE at a time; the saves are imported in order; a save whose encrypt fails stops the job at
    that save, as before (the saves after it are not imported, and no new encrypt starts)."""
    if len(items) == 1:                          # one save: encrypted and imported as Save edits does it
        return _patch_one_of_many(items)
    done, too_big, failure = [], None, None
    sess = Path(STATE['session'])
    prepared, results, ended, threads = [], [], [], []
    cond, at = threading.Condition(), {'next': 0, 'stop': False, 'closed': False}

    def worker():
        while True:
            with cond:
                while at['next'] >= len(prepared) and not at['closed'] and not at['stop']:
                    cond.wait(0.2)
                if at['stop'] or at['next'] >= len(prepared):
                    return
                i = at['next']
                at['next'] += 1
                ready = prepared[i][2]
            try:
                results[i] = ('ok', encrypt_slot(sess, ready['slot'], ready['mod'], announce=False))
            except BaseException as e:
                results[i] = ('err', e)
                with cond:
                    at['stop'] = True            # no new encrypt starts after one failed
            finally:
                ended[i].set()

    def where(e, n, slot_file):
        return Fail(e.code, (e.detail + ' ' if e.detail else '') + '(save %d of %d: %s)' % (n, len(items), slot_file),
                    e.part, e.field, slot_file)
    try:
        for n, (slot_file, edits) in enumerate(items, 1):
            stage('patching', slotFile=slot_file, slotIndex=n, slotCount=len(items))
            try:
                ready = patch_prepare(slot_file, edits)
            except Fail as e:
                if e.code == 'no_change':
                    continue
                f = where(e, n, slot_file)
                if e.code == 'save_autosave_too_big':
                    log('The Autosave would get too big, so its edits were not saved; the other saves go on.')
                    too_big = f
                    continue
                failure = f
                break
            if ready is None:                    # kept on this computer (an encrypted-file session): nothing to encrypt
                done.append(slot_file)
                continue
            with cond:
                if at['stop']:                   # an encrypt failed already: the job stops at that save
                    break
                prepared.append((n, slot_file, ready))
                results.append(None)
                ended.append(threading.Event())
                cond.notify_all()
            # the encrypts start once a second save is ready (one save alone is encrypted and imported as Save edits
            # does it, below), and go on while the next saves' edits are applied
            while len(prepared) > 1 and len(threads) < min(ENCRYPT_AT_ONCE, len(prepared)):
                threads.append(threading.Thread(target=worker, daemon=True))
                threads[-1].start()
        with cond:
            at['closed'] = True
            cond.notify_all()
        if done:
            xbox_sync()                          # Xbox cloud saves: the ones saved go into the download, once (1.53.0)
        if len(prepared) == 1:                   # one save to encrypt: as Save edits does it
            n, slot_file, ready = prepared[0]
            try:
                patch_finish(ready)
                done.append(slot_file)
            except Fail as e:
                failure = where(e, n, slot_file)
            prepared = []
        if prepared and not all(e.is_set() for e in ended):
            first = next(p for p, e in zip(prepared, ended) if not e.is_set())
            stage('encrypting', slotFile=first[1], slotIndex=first[0], slotCount=len(items))
        for i, (n, slot_file, ready) in enumerate(prepared):
            while not ended[i].wait(0.2):
                if not any(t.is_alive() for t in threads):
                    break
            kind, val = results[i] or ('err', None)
            if kind == 'err':
                if val is None:                  # never started: an earlier one failed
                    break
                failure = where(val, n, slot_file) if isinstance(val, Fail) else val
                break
            stage('importing', slotFile=slot_file, slotIndex=n, slotCount=len(items))
            patch_finish(ready, val)
            done.append(slot_file)
    finally:
        with cond:
            at['stop'] = at['closed'] = True
            cond.notify_all()
        for t in threads:                        # an encrypt still running ends (or is cancelled) before the job does
            t.join()
    if failure is not None:
        raise failure
    if too_big:                                  # slotCount stays: the page says the Autosave's part of several saves didn't fit
        stage('ready_to_upload' if done else 'patching', slotFile=None, slotIndex=None)
        raise too_big
    if not done:
        raise Fail('no_change')
    stage('ready_to_upload', slotFile=None, slotIndex=None, slotCount=None)


def _patch_one_of_many(items):
    """job_patch_many for one save: its edits applied, encrypted and imported as Save edits does it."""
    (slot_file, edits), = items
    stage('patching', slotFile=slot_file, slotIndex=1, slotCount=1)
    try:
        ready = patch_prepare(slot_file, edits)
    except Fail as e:
        if e.code == 'no_change':
            raise Fail('no_change')
        raise Fail(e.code, (e.detail + ' ' if e.detail else '') + '(save 1 of 1: %s)' % slot_file, e.part, e.field, slot_file)
    if ready is None:
        xbox_sync()
    else:
        try:
            patch_finish(ready)
        except Fail as e:
            raise Fail(e.code, (e.detail + ' ' if e.detail else '') + '(save 1 of 1: %s)' % slot_file, e.part, e.field, slot_file)
    stage('ready_to_upload', slotFile=None, slotIndex=None, slotCount=None)


def job_patch(slot_file, edits):
    """edits: what savedit.apply takes (money, ammo, stats, guns, items, consumables, outfits, garage, completion, world, raw), always applied
    to the original slot. An Autosave whose memory.dat would pass savedit.AUTOSAVE_MAX is refused (save_autosave_too_big),
    whatever the edits are."""
    ready = patch_prepare(slot_file, edits)
    if ready is None:
        xbox_sync()                              # an Xbox cloud save's edits: into its download now (1.53.0)
        return
    patch_finish(ready)
    stage('ready_to_upload')


def patch_prepare(slot_file, edits):
    """A save's edits applied in its mod/ copy, ready to encrypt: {'slot', 'mod', 'edits', 'plog'}; None when the session
    keeps edits on this computer (an encrypted-file session: saved already, stage local_saved)."""
    sess = Path(STATE['session'])
    slot = slot_by_file(slot_file)
    if not slot:
        raise Fail('bad_slot')
    stage('patching')
    src = Path(slot['dir']) / slot['inner']
    try:
        data, plog = savedit.apply(src.read_bytes(), edits)
    except money.SaveError as e:                     # its detail, when it has one, names the item it was about; a
        # bad_request's names the part of the edit and the field (savedit.named), its part goes to the page too
        raise Fail('save_' + str(e), str(getattr(e, 'detail', '') or ''),
                   getattr(e, 'part', None), getattr(e, 'field', None))
    for x in plog:                                   # picks left out (a saved outfit no longer offered): in the job's log too
        if x.get('skippedPicks'):
            log('Skipped: %s' % x['label'])
    if not plog:
        raise Fail('no_change')
    if slot['file'] == savedit.AUTOSAVE_FILE and len(data) > savedit.AUTOSAVE_MAX:
        # the Autosave goes back into a fixed 2 MiB chives.dat; past this it may not fit a re-pack without compression
        raise Fail('save_autosave_too_big', '%d bytes, at most %d' % (len(data), savedit.AUTOSAVE_MAX), slot=slot['file'])
    if STATE.get('localEdit'):
        folder = sess / 'edited'
        folder.mkdir(exist_ok=True)
        tmp = folder / 'pending.tmp'
        # The editor can shrink a JSON section while preserving the old file length.
        # Export the meaningful bytes, then the zero bytes the game writes after them (money.jsav_padding; padding
        # only to 16 bytes left none when the JSON ended on a 16-byte boundary). The size guard above has measured
        # at least this much.
        data = money.repad(data)
        tmp.write_bytes(data)
        os.replace(tmp, folder / slot['inner'])
        with LOCK:
            slot.update(modified=True, applied=edits, changes=summarize(plog))
            enc_refresh()                       # an encrypted export made before this is out of date now
            jb_refresh()
        record_recent_slot(slot, action='saved_edit', mirror_downloads=False)
        stage('local_saved')
        return None
    mod = sess / 'mod' / Path(slot['dir']).name
    if mod.exists():
        shutil.rmtree(mod)
    shutil.copytree(slot['dir'], mod)
    (mod / slot['inner']).write_bytes(data)
    dated = date_edited(mod, slot['file'])
    if slot['file'] == savedit.AUTOSAVE_FILE:            # 1.52.0: the one edit players lost; the page says it too
        log('This is the Autosave: start the game with Continue and load nothing else first, or the game autosaves over '
            'these edits. A manual save keeps them for sure.')
    return {'slot': slot, 'mod': mod, 'edits': edits, 'plog': plog, 'dated': dated}


def date_edited(mod, name, source_chives=None):
    """1.52.0: an edited save sent back to the PS5 dated now (encsave.newer_chives on mod/chives.dat, the template whose
    header the encrypt copies: title, slot, time). When `source_chives` bytes are provided (Save Garage #661: moving
    a save into another slot), its title, list param and percent are carried into mod/chives.dat (and param.sfo if
    present) while preserving the target slot name, autosave flag, index and ACCOUNT_ID. Returns the new time, or None."""
    path = mod / 'chives.dat'
    try:
        raw = path.read_bytes()
        if source_chives is not None:
            raw, meta = encsave.carry_chives_meta(raw, source_chives)
            sfo_path = mod / 'sce_sys' / 'param.sfo'
            if sfo_path.is_file():
                sfo_path.write_bytes(encsave.with_sfo_meta(
                    sfo_path.read_bytes(), title=meta['title'], list_param=meta['listParam']))
        out, when = encsave.newer_chives(raw)
    except (OSError, encsave.EncSaveError) as e:
        log('Could not date the edited save %s now (%s); it keeps the time of the save it came from.'
            % (name, getattr(e, 'detail', None) or type(e).__name__))
        return None
    path.write_bytes(out)
    log('Edited save %s dated %s, so the game lists it as the newest save.' % (name, savetimes.iso(when) or when))
    return when


def patch_finish(ready, enc=None):
    """Encrypt an edited save and import it into the transfer (or import enc, encrypt_slot's image of it, when given),
    and mark the save saved."""
    sess, slot, edits = Path(STATE['session']), ready['slot'], ready['edits']
    if enc is None:
        encrypt_and_import(sess, slot, ready['mod'])
    else:
        import_slot(sess, slot, enc)
    changes = summarize(ready['plog'])
    for suffix, kept in zip(SAVED_EDITS, (edits, changes)):
        (sess / 'mod' / (slot['file'] + suffix)).write_text(json.dumps(kept), 'utf-8')
    edited_at = savetimes.iso(ready.get('dated'))
    date_path = sess / 'mod' / (slot['file'] + SAVED_EDIT_DATE)
    if edited_at:
        date_path.write_text(edited_at, 'ascii')
    else:
        date_path.unlink(missing_ok=True)
    with LOCK:
        slot['modified'] = True; slot['applied'] = edits; slot['changes'] = changes
        # the time the edited save now carries (date_edited), as the game's Load Game lists it: the Done screen names it
        slot['editedAt'] = edited_at
        STATE['readyToUpload'] = True
    record_recent_slot(slot, action='saved_edit', platform='ps5', mirror_downloads=False)


LOCAL_PREVIOUS = {}
SAVED_AT = 'saved-at.txt'                       # in a decrypted-edits folder: when the PS5 wrote the save (open_decrypted)
SESSION_FIELDS = ('session', 'slots', 'user', 'users', 'title', 'fileCount', 'selectionId',
                  'entryId', 'readyToUpload', 'skipped', 'reuseSummary', 'platform', 'encrypted', 'jbPs5', 'titleCopy', 'saveMgr')


def open_decrypted(filename, data, subtitle='', platform=None, saved_at=None, encrypted=None, jbps5=None, in_job=False,
                   record_original=True, session_key=None, save_mgr=None):
    """Open a decrypted save on its own (localEdit). platform, for a save that came from another platform or with its
    container (docs/API.md, "Saves from other platforms"): {'info': what state.platform shows, 'container': the ASAV it
    came in or None, 'base': the profile zip it came from or None}; kept in the session's platform/ folder, so the
    edited save can go back the way it came. saved_at: when the PS5 wrote the save (savedAt), for one from a download
    on this computer; kept in saved-at.txt, so the list of saves edited here and opening one again have it too.
    encrypted: for a save opened from an encrypted PS5 image (docs/API.md, "Encrypted PS5 saves"), the folder that keeps
    what its export needs (enc_keep lays it out: the image, its whole decrypted folder and info.json); copied into the
    session's encrypted/ folder, and state.encrypted says what it is. in_job: called from the job that decrypted it, which
    is the job running then."""
    if not re.fullmatch(r'SARC[0-9]{4}|memory\.dat', filename):
        raise Fail('invalid_recovery_file')
    validate_recovery(data)
    opened = data
    if len(data) - len(data.rstrip(b'\0')) > 17:
        # more zero bytes after the JSON than the game writes (a GarlicSaves website decrypt): it goes on with the game's
        # own (money.repad); one the game wrote stays byte for byte as it is
        data = money.repad(data)
    name = 'sdimg_sce_sdmemory' if filename == 'memory.dat' else 'sdimg_SAVEDATA' + filename
    with LOCK:
        if (JOB['status'] == 'running' and not in_job) or STATE.get('localEdit'):
            raise Fail('busy')
        dest = DATA / 'decrypted-edits' / secrets.token_hex(12)
        folder = dest / 'dec' / name
        folder.mkdir(parents=True)
        (folder / filename).write_bytes(data)
        slot = read_slot(name, folder, standalone=True)
        if subtitle:
            slot['subtitle'] = subtitle
        slot['savedAt'] = savetimes.checked(saved_at)
        if slot['savedAt']:
            try:
                (dest / SAVED_AT).write_text(slot['savedAt'], 'ascii')
            except OSError:                     # the list of edited saves goes without it
                pass
        public = platform_keep(dest, filename, opened, platform) if platform else None
        enc = None
        if encrypted is not None:
            shutil.copytree(encrypted, dest / ENC_DIR, ignore=shutil.ignore_patterns(*ENC_TRANSIENT))
            enc = enc_public(dest)
        jb = None
        if jbps5 is not None:
            shutil.copytree(jbps5, dest / JB_DIR, ignore=shutil.ignore_patterns(*JB_TRANSIENT))
            jb = jb_public(dest)
        LOCAL_PREVIOUS.update({key: STATE.get(key) for key in SESSION_FIELDS})
        STATE.update(localEdit=True, session=str(dest), slots=[slot], user=None, users=[], title=None, fileCount=1,
                     selectionId=session_key or secrets.token_hex(12), entryId=None, readyToUpload=False, skipped=[], reuseSummary=None,
                     platform=public, encrypted=enc, jbPs5=jb, titleCopy=None, saveMgr=save_mgr)
        CACHE.clear()
        if record_original:
            orig_plat = 'ps5' if (jb is not None or enc is not None or save_mgr is not None) else ('xbox' if (platform and str(platform.get('kind', '')).startswith('xbox')) else 'local')
            backup_original_slots([slot], platform=orig_plat)


SAVE_MGR_LOCK = threading.Lock()
SAVE_MGR_CLEANUP = {}


def save_mgr_action(action, body):
    """PR #1041: Optional LAN Garlic SaveMgr bridge. Only the open local edit can write back, and only to its original console and slot."""
    if not isinstance(body, dict):
        raise Fail('bad_request')
    if not SAVE_MGR_LOCK.acquire(blocking=False):
        raise Fail('busy')
    client = None
    try:
        with LOCK:
            if JOB['status'] == 'running':
                raise Fail('busy')
            if action == 'apply':
                target = STATE.get('saveMgr')
                if not target or not STATE.get('localEdit') or body.get('selectionId') != STATE['selectionId']:
                    raise Fail('selection_changed')
                client = savemgr.Client(target['host'])
                slot = STATE['slots'][0]
                if not slot['modified']:
                    raise Fail('no_change')
                edited = local_result(slot).read_bytes()
                validate_recovery(edited)
            else:
                client = savemgr.Client(body.get('host'))
                if action == 'open' and STATE.get('localEdit'):
                    raise Fail('busy')
        if action == 'cleanup':
            if client.host in SAVE_MGR_CLEANUP:
                client = SAVE_MGR_CLEANUP[client.host]
                client.finish(cancel=True)
                del SAVE_MGR_CLEANUP[client.host]
            return {'ok': True}
        if client.host in SAVE_MGR_CLEANUP:
            raise Fail('savemgr_cleanup', 'Retry SaveMgr cleanup before starting another transfer.')
        if action == 'list':
            return {'slots': client.catalog()}
        if action == 'open':
            key = body.get('id')
            if not isinstance(key, str):
                raise Fail('bad_slot')
            save, data = client.pull(key)
            source = {k: save[k] for k in ('id', 'title', 'profile', 'name')}
            source.update(host=client.host, original=hashlib.sha256(data).hexdigest())
            open_decrypted(save['name'], data, save_mgr=source)
        elif action == 'apply':
            client.push(target['id'], target['original'], edited)
            with LOCK:
                if STATE.get('saveMgr') == target:
                    close_decrypted(body['selectionId'])
        else:
            raise Fail('bad_request')
        return public_state()
    except savemgr.Error as exc:
        if client and client.transfer:
            SAVE_MGR_CLEANUP[client.host] = client
        raise Fail('savemgr_cleanup' if client and client.transfer else 'savemgr', str(exc)) from exc
    finally:
        SAVE_MGR_LOCK.release()


def offline_backups():
    sessions = {}
    for path in (DATA / 'consoles').glob('*/sessions/*'):
        device = path.parent.parent.name
        if (re.fullmatch(r'[0-9a-fA-F]{12}', device) and re.fullmatch(r'\d{8}-\d{6}', path.name)
                and (path / 'dec').is_dir() and (path / 'orig').is_dir()):
            sessions[device + '/' + path.name] = path
    return sessions


def _resolve_offline_recovery(key):
    if not isinstance(key, str) or not re.fullmatch(r'[0-9a-fA-F]{12}/[0-9]{8}-[0-9]{6}/[0-9a-f]{24}', key):
        return None
    device, date, rec_id = key.split('/')
    base = offline_backups().get(device + '/' + date)
    return next((p for p in recovery_copies(base) if p.name == rec_id), None) if base else None


def _resolve_offline_session(key):
    if not isinstance(key, str):
        return None
    return offline_backups().get(key) or _resolve_offline_recovery(key)


def backup_saves(session):
    """A download's decrypted story saves: {file name (SARC0001, memory.dat): {'title', 'savedAt'}}, savedAt as
    job_download gives it (the save's param.sfo, else the download's headers), or None."""
    saves = {}
    for folder in sorted((session / 'dec').glob('sdimg_*')):
        if not re.fullmatch(r'sdimg_(?:SAVEDATASARC[0-9]{4}|sce_sdmemory)', folder.name):
            continue
        name = inner_name(folder.name)
        if not (folder / name).is_file():
            continue
        try:
            sfo = sfo_fields(folder / 'sce_sys/param.sfo')
        except (OSError, ValueError, IndexError, struct.error):
            sfo = {}
        title = sfo.get('SUBTITLE', '')
        saves[name] = {'file': folder.name, 'title': title if isinstance(title, str) else '',
                       'savedAt': savetimes.from_params(sfo.get('PARAMS'))}
    try:
        savetimes.fill_from_headers(list(saves.values()), session / 'lib', (session / 'download-entry.txt').read_text('utf-8').strip())
    except (OSError, ValueError):                # a download from before 1.37.0 names no entry: param.sfo's time only
        pass
    return {name: {'title': s['title'], 'savedAt': s['savedAt']} for name, s in saves.items()}


def backup_slots(session):
    """A download's decrypted story saves: {file name: mission title}."""
    return {name: s['title'] for name, s in backup_saves(session).items()}


def local_edit_files():
    """The files edited on their own: {'id', 'name', 'modified', 'platform', 'savedAt', 'encrypted'}, platform being where
    a save opened from another platform came from (its platform/info.json), else None, savedAt when the PS5 wrote the
    save it was opened from (its saved-at.txt), else None, and encrypted whether it was opened from an encrypted PS5
    image, so it can be exported encrypted again (its encrypted/info.json)."""
    entries = []
    for f in (DATA / 'decrypted-edits').glob('*/edited/*'):
        if re.fullmatch(r'SARC[0-9]{4}|memory\.dat', f.name) and re.fullmatch('[0-9a-f]{24}', f.parents[1].name):
            try:
                source = json.loads((f.parents[1] / 'platform' / 'info.json').read_text('utf-8')).get('source')
            except (OSError, ValueError, AttributeError):
                source = None
            try:
                saved = savetimes.checked((f.parents[1] / SAVED_AT).read_text('ascii').strip())
            except (OSError, ValueError):
                saved = None
            entries.append({'id': f.parents[1].name, 'name': f.name, 'modified': int(f.stat().st_mtime),
                            'platform': source if source in ('ps5', 'xbox', 'victory', 'whiplash', 'vodka') else None, 'savedAt': saved,
                            'encrypted': (f.parents[1] / ENC_DIR / 'info.json').is_file()})
    return sorted(entries, key=lambda e: e['modified'], reverse=True)


def close_decrypted(selection):
    with LOCK:
        if JOB['status'] == 'running':
            raise Fail('busy')
        if not STATE.get('localEdit') or selection != STATE['selectionId']:
            raise Fail('selection_changed')
        if STATE.get('xboxCloudSession'):
            xbox_cloud().leave_editor()
            return
        STATE.update(LOCAL_PREVIOUS, localEdit=False)
        LOCAL_PREVIOUS.clear()
        STATE['selectionId'] = secrets.token_hex(12)
        CACHE.clear()


def _clear_session_fields(target):
    target.update(session=None, slots=[], skipped=[], readyToUpload=False, user=None, entryId=None,
                  title=None, fileCount=0, reuseSummary=None, selectionId=secrets.token_hex(12), titleCopy=None)


def _inside(target, root):
    """Whether the folder target is safe to delete as something kept under root (DATA's decrypted-edits or consoles):
    neither it nor any folder between it and root is a symlink (or a Windows junction), and it resolves to a folder
    strictly inside root. A link planted anywhere on that path would otherwise send shutil.rmtree outside the data."""
    try:
        rel = target.relative_to(root)
        p = root
        for part in rel.parts:
            p = p / part
            if p.is_symlink() or (hasattr(p, 'is_junction') and p.is_junction()):
                return False
        real, top = target.resolve(), root.resolve()
        return real != top and real.is_relative_to(top) and real.is_dir()
    except (OSError, ValueError):
        return False


def delete_local_item(kind, item_id):
    """POST /api/local-delete (pull request #88, NexusRisen; loopback only, as every /api/local- path is): delete from
    this computer a file edited on its own ('edited', its 24-hex id), a download ('download': "<date>" with a PS5
    chosen, "<console>/<date>" before one is) with its backups and the recovered copies in it, or one recovered copy
    ('recovery': "<date>/<copy>", or "<console>/<date>/<copy>"). The id must name an entry the lists offer
    (local_edit_files, snapshot_history, offline_backups, recovery_copies: fixed-pattern names, symlinks left out),
    and the folder must be inside DATA with no link on the way (_inside); else bad_slot. busy while a job runs. What
    was open from it is closed first (the state, the copy a file opened on its own returns to, active-recovery.txt).
    delete_failed when the folder can't be removed (a file in use on Windows): what was removed by then stays removed."""
    if kind not in ('edited', 'download', 'recovery') or not isinstance(item_id, str):
        raise Fail('bad_slot')
    with LOCK:
        if JOB['status'] == 'running':
            raise Fail('busy')
        device_dir = None
        if kind == 'edited':
            if not re.fullmatch(r'[0-9a-f]{24}', item_id) or not any(e['id'] == item_id for e in local_edit_files()):
                raise Fail('bad_slot')
            root = (DATA / 'decrypted-edits').resolve()
            target = DATA / 'decrypted-edits' / item_id
            if target.is_symlink() or not target.is_dir() or target.resolve().parent != root:
                raise Fail('bad_slot')
            if not _inside(target, DATA / ('decrypted-edits' if kind == 'edited' else 'consoles')):
                raise Fail('bad_slot')
            target_res = target.resolve()
            if STATE.get('localEdit') and STATE.get('session') and Path(STATE['session']).resolve() == target_res:
                STATE.update(LOCAL_PREVIOUS, localEdit=False)
                LOCAL_PREVIOUS.clear()
                STATE['selectionId'] = secrets.token_hex(12)
                CACHE.clear()
        elif kind == 'download':
            target = None
            if STATE.get('console') and re.fullmatch(r'[0-9]{8}-[0-9]{6}', item_id):
                target = snapshot_history().get(item_id)
                device_dir = console_dir()
            elif re.fullmatch(r'[0-9a-fA-F]{12}/[0-9]{8}-[0-9]{6}', item_id):
                target = offline_backups().get(item_id)
                device_dir = target.parent.parent if target else None
            if target is None or target.is_symlink() or target.resolve().parent != (device_dir / 'sessions').resolve():
                raise Fail('bad_slot')
            if not _inside(target, DATA / ('decrypted-edits' if kind == 'edited' else 'consoles')):
                raise Fail('bad_slot')
            target_res = target.resolve()
            if not STATE.get('localEdit') and STATE.get('session') and source_snapshot(Path(STATE['session'])).resolve() == target_res:
                _clear_session_fields(STATE)
                JOB.update(id=JOB['id'] + 1, kind=None, stage=None, status='idle', progress=None,
                           error=None, hint=None, log=[], needPower=False, accounts=None, wait=None)
                CACHE.clear()
            elif STATE.get('localEdit') and LOCAL_PREVIOUS.get('session') and source_snapshot(Path(LOCAL_PREVIOUS['session'])).resolve() == target_res:
                _clear_session_fields(LOCAL_PREVIOUS)
            ptr = device_dir / 'active-recovery.txt'
            try:
                if ptr.is_file() and ptr.read_text('ascii').strip().startswith(target.name + '/'):
                    ptr.unlink(missing_ok=True)
            except (OSError, UnicodeError):
                pass
        else:
            target = None
            if STATE.get('console') and re.fullmatch(r'[0-9]{8}-[0-9]{6}/[0-9a-f]{24}', item_id):
                target = resolve_recovery(item_id, snapshot_history())
                device_dir = console_dir()
            elif re.fullmatch(r'[0-9a-fA-F]{12}/[0-9]{8}-[0-9]{6}/[0-9a-f]{24}', item_id):
                target = _resolve_offline_recovery(item_id)
                device_dir = source_snapshot(target).parent.parent if target else None
            if target is None or target.is_symlink() or target.resolve().parent != (source_snapshot(target) / 'recoveries').resolve():
                raise Fail('bad_slot')
            if not _inside(target, DATA / ('decrypted-edits' if kind == 'edited' else 'consoles')):
                raise Fail('bad_slot')
            target_res = target.resolve()
            if not STATE.get('localEdit') and STATE.get('session') and Path(STATE['session']).resolve() == target_res:
                _clear_session_fields(STATE)
                JOB.update(id=JOB['id'] + 1, kind=None, stage=None, status='idle', progress=None,
                           error=None, hint=None, log=[], needPower=False, accounts=None, wait=None)
                CACHE.clear()
            elif STATE.get('localEdit') and LOCAL_PREVIOUS.get('session') and Path(LOCAL_PREVIOUS['session']).resolve() == target_res:
                _clear_session_fields(LOCAL_PREVIOUS)
            ptr = device_dir / 'active-recovery.txt'
            try:
                if ptr.is_file() and ptr.read_text('ascii').strip() == recovery_key(target):
                    ptr.unlink(missing_ok=True)
            except (OSError, UnicodeError):
                pass
        try:
            shutil.rmtree(target)
        except OSError as exc:
            raise Fail('delete_failed', str(exc)) from exc


def local_result(slot):
    output = Path(STATE['session']) / 'edited' / slot['inner']
    return output if output.exists() else Path(slot['dir']) / slot['inner']


def make_room(mod, inner):
    """mod/chives.dat with room for the edited save mod/<inner> packed (encsave.roomy_chives), so GarlicSaves packs it
    compressed, as the game does, rather than three times as big (an edited save then won't come back from PS Plus cloud
    storage, CE-100028-1). Done before the slot cache is asked, so its key covers the room. Anything unreadable leaves
    chives.dat as it is."""
    path = mod / 'chives.dat'
    try:
        chives, jsav = path.read_bytes(), (mod / inner).read_bytes()
        out, before, after = encsave.roomy_chives(chives, jsav, inner)
    except (OSError, ValueError, struct.error, xboxsave.XboxSaveError):
        return
    if out != chives:
        path.write_bytes(out)
        log('Re-pack room: the save file of %s goes from %d to %d bytes.' % (mod.name, before, after))


def image_size_note(sess, name, out):
    """Log it when the encrypted image isn't the size of the one downloaded: that size is what the save's param.sfo
    declares (SAVEDATA_BLOCKS + SYSTEM_BLOCKS, 64 KiB each), and GarlicSaves has given back bigger ones (pull request
    #87). Nothing is refused here; the line is for support and the PS Plus cloud test (gta-main-50)."""
    try:
        want, got = (source_snapshot(sess) / 'orig' / name).stat().st_size, out.stat().st_size
    except OSError:
        return
    if got != want:
        log('Encrypted image size: %s is %d bytes, the downloaded image and its param.sfo say %d.' % (name, got, want))


def resign_allocation_check(top, probe):
    """The one re-signed copy decrypted again (top), against what its param.sfo declares (encsave.check_allocation). A
    re-sign can't change param.sfo, so a mismatch is only logged (the copy loads as the original did); the other copies
    are not decrypted, so they stay unchecked. Fail for a geometry that contradicts itself (enc_bad_layout)."""
    try:
        report = encsave.check_allocation(str(top))
    except encsave.EncSaveError as e:
        log('Image allocation of %s: refused (%s).' % (probe.name, e.detail))
        raise Fail(e.code, e.detail)
    log(encsave.allocation_line(probe.name, report))
    if report['status'] in ('ok', 'repair', 'mismatch'):
        declared = (report['savedata'] + report['system']) * encsave.PFS_BLOCK
        if probe.stat().st_size != declared:
            log('Image allocation of %s: the re-signed copy is %d bytes, its param.sfo declares %d; a PS Plus cloud copy '
                'of it may not download back (CE-100028-1).' % (probe.name, probe.stat().st_size, declared))


def normalize_allocation(mod, name):
    """mod's param.sfo made to declare the image it becomes when the mismatch is the known one (encsave.
    normalize_allocation, someasshole's CE-100028-1 finding): SAVEDATA_BLOCKS + SYSTEM_BLOCKS blocks of 64 KiB, the size
    chives.json gives the image. Done on the copy that is encrypted, before the slot cache is asked, so its key covers
    it. Any other mismatch is left as it is and only logged; Fail('enc_bad_layout') for a geometry that contradicts
    itself. Returns the report for allocation_warning."""
    try:
        report = encsave.normalize_allocation(str(mod))
    except encsave.EncSaveError as e:
        log('Image allocation of %s: refused (%s).' % (name, e.detail))
        raise Fail(e.code, e.detail)
    except (OSError, ValueError) as e:
        raise Fail('enc_bad_layout', '%s: %s' % (name, type(e).__name__))
    log(encsave.allocation_line(name, report))
    return report


def allocation_warning(path, report, name=None):
    """encsave.check_allocation_result for the encrypted image at path: None when it is the size its param.sfo declares
    (or the folder was unchecked), else the warning, logged when name is given. Fail('enc_bad_result') for an image that
    contradicts itself."""
    try:
        warning = encsave.check_allocation_result(str(path), report)
    except encsave.EncSaveError as e:
        if name:
            log('Image allocation of %s: the encrypted image is refused (%s).' % (name, e.detail))
        raise Fail(e.code, e.detail)
    if warning and name:
        log('Image allocation of %s: %s; sent as it is, but a PS Plus cloud copy of it may not download back '
            '(CE-100028-1).' % (name, warning))
    return warning


def cloud_risk(image, folder):
    """Whether the encrypted image (a send-back's) is not the size the param.sfo of the folder it was made from (its mod/
    copy, else dec/) declares: state.slots[].cloudRisk, for the page's warning after a restart too. False when it
    can't be told."""
    try:
        report = encsave.check_allocation(str(folder))
        return bool(encsave.check_allocation_result(str(image), report)) if report['status'] != 'repair' else False
    except (encsave.EncSaveError, OSError, ValueError):
        return False


def encrypt_and_import(sess, slot, mod):
    """Encrypt an edited save's folder (or reuse its cached image) and import it into the transfer; the image's path."""
    return import_slot(sess, slot, encrypt_slot(sess, slot, mod))


def crypto_kw(key, op, check=None):
    """What a save job on W takes for the page (state.job.crypto[key]: which service is working on it, its place in
    GarlicSaves' queue or its ETA when GarlicSaves gives them, and since when) and, with GarlicSaves' backup, the check
    each service's result must pass before it is used (garlic.FailoverGarlic)."""
    since = time.time()

    def tell(info):
        with LOCK:
            if JOB.get('status') != 'running':
                return
            svc = info.get('service') or 'garlic'
            at = 'worker' if svc in ('worker', 'bothWorker') else ('backup' if svc in ('backup', 'both') else 'garlic')
            JOB.setdefault('crypto', {})[key] = {
                'op': op, 'service': svc, 'at': at, 'status': info.get('status'),
                'position': info.get('position'), 'eta': info.get('eta'), 'since': since}
    kw = {}
    fn = getattr(getattr(W, op, None), '__func__', None)     # only W's own job methods take these (not a stand-in)
    if isinstance(W, (garlic.FailoverGarlic, backends.ChainCrypto)) and fn is getattr(type(W), op):
        kw['on_progress'] = tell
        if check is not None:
            kw['check'] = check
    elif isinstance(W, garlic.Garlic) and fn is getattr(garlic.Garlic, op):
        kw['on_progress'] = lambda info: tell(dict(info, service='garlic'))
    tell({'service': 'garlic', 'status': 'sending'})
    return kw


def crypto_end(key):
    with LOCK:
        (JOB.get('crypto') or {}).pop(key, None)


def encrypt_slot(sess, slot, mod, announce=True):
    """An edited save's folder -> its encrypted image, or the cached one when the same folder was encrypted for the same
    account before (slotreuse). {'path', 'reused', 'alloc', 'cache', 'mod'} for import_slot. announce: set the job's
    stage to encrypting (not while job_patch_many applies the next saves' edits meanwhile)."""
    make_room(mod, slot['inner'])
    fresh_revision(mod, slot['file'], encsave.container_time(str(mod)))

    alloc = normalize_allocation(mod, slot['file'])
    cache = slotreuse.scope(console_dir(), STATE['user']['id'], STATE['title'], slot['file'])
    try:
        saved = slotreuse.cached_image(cache, mod, slot['account'])
    except (OSError, ValueError):
        saved = None
    if saved:
        try:
            stale = allocation_warning(saved, alloc)
        except Fail:
            stale = True
        if stale:
            log('The packaged slot cached for %s is not the size its param.sfo declares; encrypting it again.' % slot['file'])
            saved = None
    if saved:
        slot['cloudRisk'] = False
        return {'path': Path(saved), 'reused': True, 'alloc': alloc, 'cache': cache, 'mod': mod}
    (sess / 'mod').mkdir(exist_ok=True)
    z = sess / 'mod' / (slot['file'] + '.zip')
    with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for root, ds, fs in os.walk(mod):
            ds.sort()
            for f in sorted(fs):
                fp = Path(root) / f
                zf.write(fp, fp.relative_to(mod.parent).as_posix())
    if announce:
        stage('encrypting')
    enc = sess / 'enc'; enc.mkdir(exist_ok=True)
    many = (JOB.get('slotCount') or 1) > 1
    try:
        out = W.encrypt(str(z), slot['account'], str(enc / slot['file']),
                        on_status=lambda s: log('encrypt%s: %s' % (' ' + slot['file'] if many else '', s)),
                        **crypto_kw(slot['file'], 'encrypt', check=lambda p: allocation_warning(p, alloc)))
    finally:
        crypto_end(slot['file'])
    image_size_note(sess, slot['file'], Path(out))
    slot['cloudRisk'] = bool(allocation_warning(out, alloc, slot['file']))
    return {'path': Path(out), 'reused': False, 'alloc': alloc, 'cache': cache, 'mod': mod}


def import_slot(sess, slot, enc):
    """Import encrypt_slot's image into the transfer (and remember a new one in the slot cache); its path."""
    stage('importing')
    run_tool(['poc.dt_local_saves', 'import', str(sess / 'lib'), str(STATE['entryId']), slot['file'], str(enc['path'])])
    if enc['reused']:
        log('Reused packaged slot ' + slot['file'])
        return enc['path']
    try:
        slotreuse.remember_pair(enc['cache'], enc['path'], enc['mod'], slot['account'])
    except (OSError, ValueError):
        log('Could not cache the packaged slot.')
    return enc['path']


# ---------------- Check my saves for cloud problems (engine/cloudcheck.py, 1.51.0) ----------------
REPACK_LABEL = 'Re-packed for PS Plus cloud'


def cloud_check():
    """What an older send-back left in the saves of the open download (cloudcheck.check), for the page. Fail('no_slot')
    without a download from a PS5 (a file opened on its own has no image to check)."""
    if not STATE.get('session') or STATE.get('localEdit') or not STATE.get('slots'):
        raise Fail('no_slot')
    sess = Path(STATE['session'])
    title = sess / 'lib' / 'Saves' / str((STATE.get('user') or {}).get('id', '')) / str(STATE.get('title') or '')
    slots = [(s['file'], s['dir'], bool(s.get('modified'))) for s in STATE['slots']]
    import cloudcheck
    report = cloudcheck.public(cloudcheck.check(slots, str(source_snapshot(sess) / 'orig'), str(title)))
    for row in report['slots']:                 # a re-pack or a send-back of this session that came back the wrong size
        s = slot_by_file(row['file'])
        if row['repacked'] and s and s.get('cloudRisk'):
            row['problems'].append('allocation_mismatch')
            row['unfixable'].append('allocation_mismatch')
            row['flagged'] = True
    report['flagged'] = sum(r['flagged'] for r in report['slots'])
    return report


# ---------------- Earlier clothing edits that aren't on the PS5 (engine/wardrobecheck.py, 1.52.0) ----------------
def earlier_wardrobe_edit(sess, uid):
    """The newest clothing edit saved in a download of this PS5 before sess, for the same account: {'file', 'download',
    'garments'} (wardrobecheck.check's earlier), or None. A download's recovery copies count as that download."""
    import wardrobecheck
    for name, path in sorted(snapshot_history().items(), reverse=True):
        if name >= sess.name or (uid and not (path / 'lib' / 'Saves' / uid).is_dir()):
            continue
        found = []
        for root in [path] + sorted(recovery_copies(path), key=recovery_made):
            mod = root / 'mod'
            for f in (sorted(mod.glob('*' + SAVED_EDITS[0])) if mod.is_dir() and not mod.is_symlink() else []):
                image = f.name[:-len(SAVED_EDITS[0])]
                edits, _ = saved_edits(root, image)
                if wardrobecheck.total(wardrobecheck.added(edits)) < wardrobecheck.MIN_GARMENTS:
                    continue
                before = _jsav_in(root / 'dec' / image) or _jsav_in(path / 'dec' / image)
                g = wardrobecheck.given(edits, before, _jsav_in(mod / image))
                if wardrobecheck.total(g) >= wardrobecheck.MIN_GARMENTS:
                    found.append((f.stat().st_mtime, image, g))
        if found:
            _, file, g = max(found, key=lambda x: x[0])
            return {'file': file, 'download': name, 'garments': g}
    return None


def _jsav_in(folder):
    """The story save file (JSAV) directly in a save's folder, as bytes, or None."""
    try:
        for f in sorted(folder.iterdir()):
            if f.is_file() and not f.is_symlink():
                with f.open('rb') as fh:
                    if fh.read(4) == b'JSAV':
                        return f.read_bytes()
    except OSError:
        pass
    return None


def wardrobe_check():
    """Whether the clothes an earlier edit added are in the saves of the open download (wardrobecheck.check), for the
    page; worked out once a download. Fail('no_slot') without a download from a PS5."""
    if not STATE.get('session') or STATE.get('localEdit') or not STATE.get('slots') or not STATE.get('console'):
        raise Fail('no_slot')
    import wardrobecheck
    sess = source_snapshot(Path(STATE['session']))
    key = ('wardrobe-check', str(sess), STATE.get('selectionId'))
    if key not in CACHE:
        uid = str((STATE.get('user') or {}).get('id', '') or '')
        earlier = earlier_wardrobe_edit(sess, uid)
        saves = [(s['file'], (lambda s=s: slot_bytes(s))) for s in STATE['slots']] if earlier else []
        CACHE[key] = wardrobecheck.check(earlier, saves, incomplete=bool(STATE.get('skipped')))
    return CACHE[key]


FRESH_REVISION_SETTING = 'freshRevision'


def fresh_revision_state():
    """state.freshRevision for the page: {'on', 'forced'}."""
    return {'on': encsave.fresh_revision_on(), 'forced': encsave.fresh_revision_env() is not None}


def set_fresh_revision(body):
    if not isinstance(body, dict) or not isinstance(body.get('on'), bool):
        raise Fail('bad_request')
    save_config(**{FRESH_REVISION_SETTING: body['on']})
    return fresh_revision_state()


def fresh_revision(mod, name, when):
    """Renew PS5 save date/count/revision metadata on edited saves when the player's switch is on (CE-107174-0)."""
    if not encsave.fresh_revision_on():
        return None
    info = encsave.refresh_revision(str(mod), when)
    log(encsave.revision_line(name, info))
    return info


def job_repack(files, selection):
    """Re-pack the saves named in files for PS Plus cloud (cloudcheck): each one re-encrypted from its own decrypted
    folder with the save file as it is, through the send-back's own steps (encrypt_and_import: room for the save packed,
    1.49.0; param.sfo declaring the image, 1.50.0), then ready to send back like an edit. Only a slot the check flags
    and can fix is taken: one that is already edited or re-packed, or has a problem a re-pack can't fix, is refused
    (cloud_not_fixable), before anything is encrypted."""
    if selection != STATE.get('selectionId'):
        raise Fail('selection_changed')
    report = cloud_check()
    rows = {r['file']: r for r in report['slots']}
    if not files or any(f not in rows or not rows[f]['fixable'] for f in files):
        raise Fail('cloud_not_fixable')
    sess = Path(STATE['session'])
    for n, name in enumerate(files, 1):
        stage('repacking', slotFile=name, slotIndex=n, slotCount=len(files))
        slot = slot_by_file(name)
        mod = sess / 'mod' / Path(slot['dir']).name
        if mod.exists():
            shutil.rmtree(mod)
        shutil.copytree(slot['dir'], mod)
        log('Re-pack for PS Plus cloud: %s (%s).' % (name, ', '.join(rows[name]['problems'])))
        encrypt_and_import(sess, slot, mod)
        changes = [{'kind': 'stat', 'label': REPACK_LABEL, 'from': '', 'to': 'done'}]
        for suffix, kept in zip(SAVED_EDITS, ({}, changes)):
            (sess / 'mod' / (slot['file'] + suffix)).write_text(json.dumps(kept), 'utf-8')
        (sess / 'mod' / (slot['file'] + SAVED_EDIT_DATE)).unlink(missing_ok=True)
        with LOCK:
            slot['modified'] = True; slot['applied'] = {}; slot['changes'] = changes
            slot['editedAt'] = None
            STATE['readyToUpload'] = True
    stage('ready_to_upload', slotFile=None, slotIndex=None, slotCount=None)


def backup_digest(path):
    with path.open('rb') as stream:
        result = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(chunk)
        return result.hexdigest()


@lru_cache(maxsize=256)
def _poll_digest(path, signature):
    return backup_digest(path)


def poll_digest(path):
    status = path.stat()
    return _poll_digest(path, (status.st_ino, status.st_size, status.st_mtime_ns, status.st_ctime_ns))


def snapshot_history():
    history = {}
    if STATE.get('console') and not STATE.get('localEdit'):
        for root in (console_dir() / 'sessions',):
            for path in root.glob('????????-??????'):
                if re.fullmatch(r'[0-9]{8}-[0-9]{6}', path.name) and (path / 'orig').is_dir() and (path / 'dec').is_dir():
                    history.setdefault(path.name, path)
    return history


def recovery_copies(original):
    """A download's recovery copies, the newest first, by when each was made."""
    root = original / 'recoveries'
    if root.is_symlink() or not root.is_dir():
        return []
    return sorted((p for p in root.iterdir() if re.fullmatch('[0-9a-f]{24}', p.name)
                   and not p.is_symlink() and p.resolve().parent == root.resolve()
                   and (p / 'before-recovery').is_dir() and (p / 'lib').is_dir()),
                  key=recovery_made, reverse=True)


def recovery_made(path):
    """When a recovery copy was made (Unix time): "created" in its recovery-source.json. A copy without one, from a build
    of pull request #34 before its merge, falls back to when its folder last changed (which a send-back changes too)."""
    try:
        made = json.loads((path / 'recovery-source.json').read_text('utf-8'))['created']
        if isinstance(made, (int, float)) and not isinstance(made, bool) and math.isfinite(made):
            return float(made)
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return path.stat().st_mtime


def recovery_key(path):
    return source_snapshot(path).name + '/' + path.name


def active_recovery():
    try:
        return (console_dir() / 'active-recovery.txt').read_text('ascii').strip()
    except (OSError, UnicodeError):
        return ''


def remember_recovery(path):
    pointer = console_dir() / 'active-recovery.txt'
    if path is None:
        pointer.unlink(missing_ok=True)
        return
    pointer.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', dir=pointer.parent, delete=False) as tmp:
        tmp.write(recovery_key(path))
    os.replace(tmp.name, pointer)


def resolve_recovery(key, history):
    if not isinstance(key, str) or not re.fullmatch(r'[0-9]{8}-[0-9]{6}/[0-9a-f]{24}', key):
        return None
    date, name = key.split('/')
    original = history.get(date)
    return next((p for p in recovery_copies(original) if p.name == name), None) if original else None


def source_snapshot(session):
    return session.parent.parent if session.parent.name == 'recoveries' else session


BACKUP_MIGRATION = threading.Lock()


def transfer_file(name):
    return isinstance(name, str) and re.fullmatch(r'(?:sdimg_[A-Za-z0-9_]+|sce_bu_[A-Za-z0-9_.-]+\.bin)', name) is not None


def transfer_files(folder):
    return sorted(p for p in folder.iterdir() if transfer_file(p.name) and p.is_file())


def original_hashes(orig, live, rows, sizes):
    path = orig / 'hashes.json'
    with BACKUP_MIGRATION:
        existing = path.exists()
        hashes = json.loads(path.read_text('utf-8')) if existing else {}
        missing = {row['file'] for row in rows} - hashes.keys()
        if existing and (not missing or any(not name.startswith('sce_bu_') for name in missing)):
            return hashes
        # Older versions recorded only sdimg files. Preserve every existing baseline.
        # For a pre-hash backup, capture orig even when the working image has been edited.
        for row in rows:
            name = row['file']
            if name in hashes:
                continue
            source = orig / name
            if not source.exists() and name.startswith('sce_bu_'):
                # Older builds only copied sdimg files. Backfill an untouched sidecar after verification.
                if backup_digest(live / name) != row['sha256']:
                    raise ValueError('unverified backup sidecar')
                with tempfile.NamedTemporaryFile(dir=orig, delete=False) as tmp:
                    with (live / name).open('rb') as stream:
                        shutil.copyfileobj(stream, tmp)
                os.replace(tmp.name, source)
            if source.stat().st_size <= 0 or (name in sizes and source.stat().st_size != int(sizes[name])):
                raise ValueError('unexpected original image size')
            hashes[name] = backup_digest(source)
            if name.startswith('sce_bu_') and hashes[name] != row['sha256']:
                raise ValueError('unverified backup sidecar')
        with tempfile.NamedTemporaryFile(mode='w', dir=orig, delete=False) as tmp:
            json.dump(hashes, tmp)
        os.replace(tmp.name, path)
        return hashes


def backup_ready(sess, user, title, entry_id, polling=False, originals_only=False):
    try:
        manifest = json.loads((sess / 'lib/Transfer-Metadata/manifest.json').read_text('utf-8'))
        rows = manifest[str(entry_id)]['files']
        names = {r['file'] for r in rows}
        if not rows or len(names) != len(rows) or not all(transfer_file(n) for n in names):
            return False
        live, orig = sess / 'lib/Saves' / user / title, sess / 'orig'
        sizes_file = orig / 'sizes.json'
        sizes = json.loads(sizes_file.read_text('utf-8')) if sizes_file.is_file() else {}
        hashes = original_hashes(orig, live, rows, sizes)
        if set(hashes) != names or {p.name for p in transfer_files(orig)} != names:
            return False
        if not originals_only and {p.name for p in transfer_files(live)} != names:
            return False
        digest = poll_digest if polling else backup_digest
        for row in rows:
            name = row['file']
            if (orig / name).stat().st_size <= 0 or digest(orig / name) != hashes[name]:
                return False
            if not originals_only and ((live / name).stat().st_size != int(row['size']) or digest(live / name) != row['sha256']):
                return False
        return True
    except (OSError, KeyError, ValueError, TypeError, AttributeError):
        return False


def validate_recovery(data, template=None):
    try:
        header = template[:8] if template is not None else struct.pack('<4sI', b'JSAV', 3)
        if not 16 <= len(data) <= MAX_RECOVERY or data[:4] != b'JSAV' or data[:8] != header:
            raise ValueError
        count = sum(struct.unpack_from('<II', data, 8))
        end = 16 + count * 20
        if not 0 < count <= 4096 or end > len(data):
            raise ValueError
        ids = set()
        for section, _, _, start, size in struct.iter_unpack('<IIIII', data[16:end]):
            if section in ids or start < end or not size or start + size > len(data):
                raise ValueError
            ids.add(section)
            end = start + size
            json.loads(data[start:end])
        tail = money._load(template)[4] if template is not None else b']\r\n}'
        # after the JSON only zero bytes: the game writes 2 to 17 there (money.jsav_padding), the GarlicSaves website's
        # decrypts thousands more; any number is taken (within MAX_RECOVERY), and the save goes on with the game's own
        if not {money.SEC_INV, money.SEC_LEDGER, money.SEC_STAT} <= ids or data[end:end+len(tail)] != tail or any(data[end+len(tail):]):
            raise ValueError
        money.scan(data)
    except (ValueError, KeyError, IndexError, TypeError, RecursionError, money.SaveError) as exc:
        raise Fail('invalid_recovery_file') from exc


def sweep_recoveries(sessions):
    """Take out the working copies (.recovery-*, about 230 MB each) that recoveries cut short left in a console's sessions
    folder, when Save Garage was closed mid-job. Call it only while no other job runs: one job at a time uses one."""
    for leftover in sessions.glob('.recovery-*'):
        if leftover.is_dir() and not leftover.is_symlink():
            try:
                shutil.rmtree(leftover)
            except OSError as e:
                log('Could not remove what a recovery cut short left: %s' % e)


def job_recover(name, selection_id, data):
    with LOCK:
        slot = slot_by_file(name)
        if not STATE['session']:
            raise Fail('no_session')
        if selection_id != STATE.get('selectionId'):
            raise Fail('selection_changed')
        if not slot:
            raise Fail('bad_slot')
        sess = Path(STATE['session'])
        owner, title, entry_id = STATE['user']['id'], STATE['title'], STATE['entryId']
    stage('recover_check')
    if len(data) > (sess / 'orig' / name).stat().st_size:
        raise Fail('invalid_recovery_file')
    validate_recovery(data, slot_bytes(slot))
    # The save goes in with the zero bytes the game writes after its JSON (money.jsav_padding) in place of the file's
    # own, which may be none: a file saved on this computer had none when its JSON ended on a 16-byte boundary.
    data = money.repad(data)
    if slot['file'] == savedit.AUTOSAVE_FILE and len(data) > savedit.AUTOSAVE_MAX:
        # as job_patch: the Autosave goes back into a fixed 2 MiB chives.dat (a save from another platform can be bigger)
        raise Fail('save_autosave_too_big', '%d bytes, at most %d' % (len(data), savedit.AUTOSAVE_MAX), slot=slot['file'])
    if not backup_ready(sess, owner, title, entry_id):
        raise Fail('incomplete_backup')
    if not slot.get('modified') and data == slot_bytes(slot):
        # The template already contains exactly the requested content.
        with LOCK:
            STATE['readyToUpload'] = True
        log('The selected slot already contains this file; reusing its local image.')
        stage('ready_to_upload')
        return
    sweep_recoveries(source_snapshot(sess).parent)
    with tempfile.TemporaryDirectory(prefix='.recovery-', dir=source_snapshot(sess).parent) as scratch:
        dest = Path(scratch) / 'session'
        dest.mkdir()
        for folder in ('lib', 'dec', 'orig', 'before-recovery'):
            if (sess / folder).exists():
                shutil.copytree(sess / folder, dest / folder)
        for meta in ('download-entry.txt',):
            if (sess / meta).exists():
                shutil.copyfile(sess / meta, dest / meta)
        (dest / 'mod').mkdir()
        for suffix in (*SAVED_EDITS, SAVED_EDIT_DATE):  # retain metadata for the other saves
            for meta in (sess / 'mod').glob('*' + suffix):
                if meta.name != name + suffix:
                    shutil.copyfile(meta, dest / 'mod' / meta.name)
        folder = dest / 'dec' / name
        before = dest / 'before-recovery' / name
        before.parent.mkdir(exist_ok=True)
        if not before.exists():
            shutil.copyfile(folder / slot['inner'], before)
        (folder / slot['inner']).write_bytes(data)
        recovered = read_slot(name, folder)
        output = encrypt_and_import(dest, recovered, folder)
        image = dest / 'lib/Saves' / owner / title / name
        # The encrypted image may be larger than the one downloaded: GarlicSaves packs a GarlicSaves-made 8 MiB manual save
        # into a ~10.2 MiB PFS image (pull request #87, NexusRisen, Windows and PS5). job_patch has no such bound at all;
        # here it stays a sanity limit, MAX_RECOVERY (32 MiB), the most a recovered file may be.
        max_out = max((sess / 'orig' / name).stat().st_size, MAX_RECOVERY)
        out_size = output.stat().st_size
        if not 0 < out_size <= max_out:
            log('recovery import rejected: encrypted image size %d out of range (max %d)' % (out_size, max_out))
            raise Fail('recovery_import_failed')
        if not filecmp.cmp(output, image, shallow=False) or not backup_ready(dest, owner, title, entry_id):
            raise Fail('recovery_import_failed')
        with LOCK:
            if CANCEL.is_set() or selection_id != STATE.get('selectionId'):
                raise Fail('recovery_interrupted')
            recovery_root = source_snapshot(sess) / 'recoveries'
            recovery_root.mkdir(mode=0o700, exist_ok=True)
            final = recovery_root / secrets.token_hex(12)
            slots = [dict(recovered, modified=True, recovered=True) if s['file'] == name else dict(s) for s in STATE['slots']]
            for s in slots:
                s['dir'] = str(final / 'dec' / s['file'])
            (dest / 'recovery-source.json').write_text(json.dumps({     # created: when, for the restore window and the order
                'from': hashlib.sha256(str(sess).encode()).hexdigest()[:24], 'slot': name, 'created': round(time.time(), 3)}),
                encoding='utf-8')
            dest.rename(final)
            for s in slots:       # draft keys are scoped by folder: after the rename their folder moved,
                if not s.get('decrypt') and s.get('inner'):   # so recompute them from the final paths
                    p = final / 'dec' / s['file'] / s['inner']
                    if p.is_file():
                        s['draftKey'] = drafts.key_for(s['file'], p.read_bytes(), str(final / 'dec' / s['file']))
            for r in STATE.get('removedSaves') or []:
                s = r.get('slot')
                if s and not s.get('decrypt') and s.get('inner'):
                    p = final / 'dec' / s['file'] / s['inner']
                    if p.is_file():
                        s['draftKey'] = drafts.key_for(s['file'], p.read_bytes(), str(final / 'dec' / s['file']))
            remember_recovery(final)
            CACHE.clear()
            STATE.update(session=str(final), slots=slots, selectionId=secrets.token_hex(12), readyToUpload=True)
        # Keep the selected copy and the two most recent alternatives of this download.
        try:
            for old in [p for p in recovery_copies(source_snapshot(final)) if p != final][2:]:
                shutil.rmtree(old)
        except OSError as exc:
            log('Could not remove an older recovery: %s' % exc)
    stage('ready_to_upload')


STASH_SKIP = ('upload', 'uploaded', 'send-ready', 'snapshot-sent')


def stash_edits():
    """Send the originals, keep my edits: copy the open download, its edits included, to a new download folder
    of this PS5 (sessions/<now>, never sent back), so putting its originals back (POST /api/restore) and
    sending them loses nothing: the copy can be opened later from the downloads list and sent with its edits."""
    with LOCK:
        if JOB['status'] == 'running' or STATE.get('localEdit'):
            raise Fail('busy')
        sess = STATE.get('session')
        if not sess or not STATE.get('console') or not any(x.get('modified') for x in STATE.get('slots') or []):
            raise Fail('bad_slot')
        src = Path(sess)
        if src.parent.name != 'sessions':          # a recovered copy: its download folder
            src = source_snapshot(src)
        root = console_dir() / 'sessions'
        t = time.time()
        while True:
            name = time.strftime('%Y%m%d-%H%M%S', time.localtime(t))
            if not (root / name).exists():
                break
            t += 1
    dest = root / name
    try:
        shutil.copytree(src, dest, ignore=lambda d, names: [n for n in names if Path(d) == src and n in STASH_SKIP])
        (dest / 'stashed-from.txt').write_text(src.name, 'ascii')
    except Exception:
        shutil.rmtree(dest, ignore_errors=True)   # never leave a half-copied folder in the downloads list
        raise
    with LOCK:
        CACHE.clear()
    log('Your edits are kept in a copy of this download (%s). Open it from the downloads list to send them later.' % name)
    return {'id': name}


def job_restore(slot_file=None):
    """Put the original saves back into the transfer library (then send as usual to restore). slot_file: only that
    save's original, and only its edits forgotten; the other saves keep theirs (job.slotFile names it)."""
    sess = Path(STATE['session']); stage('importing', slotFile=slot_file)
    owner, title, entry = STATE['user']['id'], STATE['title'], STATE['entryId']
    if not backup_ready(sess, owner, title, entry, originals_only=True):
        raise Fail('incomplete_backup')
    targets = [s for s in STATE['slots'] if slot_file is None or s['file'] == slot_file]
    if not targets:
        raise Fail('bad_slot')
    for s in targets:
        if s['modified']:
            run_tool(['poc.dt_local_saves', 'import', str(sess / 'lib'), str(STATE['entryId']), s['file'], str(sess / 'orig' / s['file'])])
            for suffix in (*SAVED_EDITS, SAVED_EDIT_DATE):
                (sess / 'mod' / (s['file'] + suffix)).unlink(missing_ok=True)
            before = sess / 'before-recovery' / s['file']
            if before.is_file():
                shutil.copyfile(before, Path(s['dir']) / s['inner'])
                original = read_slot(s['file'], Path(s['dir']))
                with LOCK:
                    s.update(original, recovered=False)
                    STATE['selectionId'] = secrets.token_hex(12)
                    CACHE.clear()
                before.unlink()
            with LOCK:
                s.update(modified=False, changes=[], applied=None, editedAt=None)
    for original in transfer_files(sess / 'orig'):
        if slot_file is not None and original.name != slot_file:
            continue                            # one save put back: the other files stay as they are
        live = sess / 'lib/Saves' / owner / title / original.name
        if not live.is_file() or not filecmp.cmp(live, original, shallow=False):
            run_tool(['poc.dt_local_saves', 'import', str(sess / 'lib'), str(entry), original.name, str(original)])
    if not backup_ready(sess, owner, title, entry):
        raise Fail('incomplete_backup')
    with LOCK:
        STATE['readyToUpload'] = True
    stage('ready_to_upload')


def upload_network_hint(line):
    """job.hint for a [network] line of the transfer code: a PS5 asked for IPv6 data (issue #7) and the adapter carrying
    its connection has no link-local IPv6 address. The upload keeps waiting, so the player can turn IPv6 on and pick Save
    Garage on the PS5 again; the next connection clears the hint."""
    if not line.startswith('[network] '):
        return None
    try:
        event = json.loads(line[len('[network] '):])
    except ValueError:
        return None
    if not isinstance(event, dict) or event.get('issue') != 'local_ipv6':
        return None
    adapter = event.get('adapter')
    return {'code': 'local_ipv6', 'adapter': adapter if isinstance(adapter, str) else '',
            'platform': sys.platform}


def connection_note(line):
    """The transfer tool's "[data] connection from ('fe80::…', 51234, 0, 2)" as a Show details line: which connection
    (data or control) and over IPv4 or IPv6, without the address, which can identify the PS5. A send-back without a
    data line never got the PS5's data connection: network, firewall or VPN (issue #31)."""
    m = re.search(r"\[(data|tcp)\] connection from \('([^']*)'", line)
    if not m:
        return '[%s] connection from the PS5' % ('data' if '[data]' in line.lower() else 'tcp')
    host = m[2].lower()
    return '[%s] connection from the PS5 over %s' % (m[1], 'IPv6' if ':' in host and not host.startswith('::ffff:') else 'IPv4')


SEARCH_LINE = re.compile(r'\[ddp\] \S+: srch\b')       # dt_source's "[ddp] <address>: SRCH", lower-cased


def transfer_path_note(line):
    """The transfer tool's line for the answer the PS5 got to its console-info request, as a Show details line (issue
    #48): whether its data was to come over IPv6 (the newer answer, which some PS5s ask for) or IPv4. With the PS5
    searched line and connection_note's lines, a report shows how far the PS5 got. None for any other line."""
    low = line.lower()
    if low.startswith('[compat] the ps5 asked for the newer console info'):
        return 'The PS5 asked for the newer kind of answer: its data comes over IPv6.'
    if low.startswith('[compat] ipv4 send-back'):
        return 'The PS5 asked for the newer kind of answer and got the older one (IPv4 send-back): its data comes over IPv4.'
    if low.startswith('[compat] legacy console info'):
        return 'The PS5 got the older kind of answer: its data comes over IPv4.'
    return None


def data_address_note(line):
    """The transfer tool's lines for the data address a console-info answer gives the PS5, and for its data connections,
    as Show details lines (issue #158): which kind of address (IPv4, link-local or global IPv6, never the address
    itself), why, which one a data connection reached, and when none came after an answer. On 14.40 a send-back takes a
    second answer and a second data connection for the files, so a report that stops there shows what that answer said.
    None for any other line."""
    low = line.lower()
    m = re.match(r'\[compat\] console info advertises data address (ipv6 link-local|ipv6|ipv4) \S+ port (\d+)$', low)
    if m:
        kind = {'ipv6 link-local': 'link-local IPv6', 'ipv6': 'global IPv6', 'ipv4': 'IPv4'}[m[1]]
        return 'The answer points the PS5 at this computer\'s %s address, port %s.' % (kind, m[2])
    m = re.match(r"\[compat\] advertising the ipv6 data address the ps5's last data connection reached \(([\w-]+)\)", low)
    if m:
        return 'The PS5 gets the same %s IPv6 address its last data connection reached.' % m[1]
    m = re.match(r'\[compat\] advertising a global ipv6 data address \((.*)\)$', low)
    if m:
        why = m[1].replace('the console', 'the PS5')
        if why == 'dt_advertise=global':
            why = 'Send over global IPv6 is on'
        return 'The PS5 gets this computer\'s global IPv6 address (%s).' % why
    if low.startswith('[compat] wanted a global ipv6 data address but found none'):
        return 'This computer has no global IPv6 address, so the PS5 gets its link-local one.'
    m = re.match(r"\[compat\] the data connection reached this pc's ([\w-]+) ipv6 address", low)
    if m:
        return 'The data connection reached this computer\'s %s IPv6 address.' % m[1]
    if low.startswith('[compat] no data connection '):
        return 'No data connection ' + line[len('[compat] no data connection '):].replace(' PC', ' computer') + '.'
    return None


def registry_note(line):
    """The transfer tool's line for an account registry value the PS5 asked for (0xB5) as a Show details line, without
    the PS5 user's ID: the key, its type and whether it went from the download or empty (issue #43). None for others."""
    m = re.match(r'\[data\] (no )?registry value for user=\S+ key=(0x[0-9a-f]+) type=(\d+)', line)
    if not m:
        return None
    return 'The PS5 asked for account registry value %s (type %s): %s' % (
        m[2], m[3], 'the download has none, sent empty' if m[1] else 'sent the one from the download')


UPLOAD_RECEIPT_WAIT = 120
# dt_source's lines for the data channel's 0x92 (Echo), which the PS5 on system software 14.40 asks for with 4,000,000
# bytes and then sends nothing (issue #126): what was asked and how far it got go in the details as they are (sizes,
# flags and timings only). Each record's own line ("echo record") stays out.
ECHO_LINES = ('[data] echo request:', '[data] echo stopped:', '[data] echo done:')
# the transfer code's lines for a request from the PS5 it had no answer for (pull request #40, GitHub issue #43): a
# control or data request it doesn't support, or a user registry key it has no value for. They name the request without
# its payload or the PS5 user's ID, and go in the details as they are.
UNSUPPORTED_REQUEST = ('[compat] unsupported control request ', '[compat] unsupported data request ',
                       '[compat] no registry value ')


def receipt_name(path):
    """A transfer path's file name alone, for a detail people paste into bug reports: never its folders, which hold the
    PS5 user's ID."""
    return re.split(r'[\\/]', str(path).strip())[-1]


def receipt_mismatch(path, got, want):
    """upload_incomplete's detail for a file the PS5 confirmed with another size than the upload's, or that isn't one of
    its files."""
    if want is None:
        return '%s: %d bytes arrived, not one of the files sent' % (receipt_name(path), got)
    return '%s: %d bytes arrived, %d expected' % (receipt_name(path), got, want)


def receipts_short(files, total, missing):
    """upload_incomplete's detail when the PS5 stopped short: the files confirmed, and the names of those it wasn't."""
    names = sorted(receipt_name(p) for p in missing)
    if not names:
        return '%d of %d files arrived; the PS5 didn\'t finish the transfer' % (files, total)
    more = ' and %d more' % (len(names) - 4) if len(names) > 4 else ''
    return '%d of %d files arrived; missing %s%s' % (files, total, ', '.join(names[:4]), more)


def upload_lines(stream, deadline):
    """Read independent control/data notifications with a deadline only while draining a closed session."""
    events = queue.SimpleQueue()

    def pump():
        try:
            for line in stream:
                events.put(line)
        finally:
            events.put(None)

    threading.Thread(target=pump, daemon=True).start()
    while True:
        until = deadline()
        timeout = max(0., until - time.monotonic()) if until is not None else None
        try:
            line = events.get(timeout=timeout)
        except queue.Empty:
            return
        if line is None:
            return
        yield line


def b2_request_type(line):
    """If line is dt_source's "[data] body (8 bytes): ..." for a 0xB2 request, return its little-endian u32 file_type
    (1 = transfer catalogue metadata.db, 2 = save files, 3 = save file headers only); else None."""
    m = re.match(r'\[data\] body \(\d+ bytes\): ([0-9a-fA-F]{8,})$', line.strip())
    if not m:
        return None
    try:
        return struct.unpack_from('<I', bytes.fromhex(m[1][:8]), 0)[0]
    except (ValueError, struct.error):
        return None


def prepare_overwrite_upload(meta_db, manifest_path, now=None):
    """Experimental overwrite test: update the temporary upload catalogue and GFP5 file headers so the outgoing save
    carries a non-future timestamp strictly newer than the console's existing save, clears PS Plus cloud auto-sync
    flags, and assigns a fresh source device ID. Leaves the downloaded library's metadata.db and manifests untouched."""
    now_ts = int(time.time() if now is None else now)
    meta_db = Path(meta_db)
    manifest_path = Path(manifest_path)
    doc = json.loads(manifest_path.read_text('utf-8'))

    old_times = []
    db = sqlite3.connect(str(meta_db))
    try:
        for (ts,) in db.execute('SELECT last_modified_time FROM users_savedata_tbl'):
            if isinstance(ts, int) and savetimes.EARLIEST <= ts < savetimes.LATEST:
                old_times.append(ts)
    finally:
        db.close()

    for entry in doc.values():
        if not isinstance(entry, dict):
            continue
        for item in entry.get('files') or ():
            hdr_hex = item.get('header')
            if not isinstance(hdr_hex, str):
                continue
            try:
                hdr = bytes.fromhex(hdr_hex)
            except ValueError:
                continue
            if len(hdr) == savetimes.HEADER_SIZE and struct.unpack_from('<I', hdr, 0)[0] == savetimes.HEADER_MAGIC:
                t = struct.unpack_from('<Q', hdr, savetimes.HEADER_MTIME)[0]
                if savetimes.EARLIEST <= t < savetimes.LATEST:
                    old_times.append(t)

    old_max = max(old_times) if old_times else 0
    # Stay strictly newer than the console's save without jumping into the future (+3600 caused PS5 Data Transfer
    # to reject the catalogue on live hardware). Only step +1s past old_max if the PC clock trails the console's.
    new_ts = now_ts if now_ts > old_max else old_max + 1
    if new_ts >= savetimes.LATEST:
        new_ts = savetimes.LATEST - 1

    db = sqlite3.connect(str(meta_db))
    try:
        db.execute('PRAGMA journal_mode = DELETE')
        db.execute(
            'UPDATE users_savedata_tbl SET last_modified_time = ?, already_exists = 0, upload_setting = 0',
            (new_ts,),
        )
        db.execute('UPDATE user_info_tbl SET savedata_auto_upload = 0, savedata_auto_sync = 0')
        db.execute('UPDATE device_info_tbl SET device_id = ?', (secrets.token_hex(16),))
        db.commit()
    finally:
        db.close()

    updated_headers = 0
    for entry in doc.values():
        if not isinstance(entry, dict):
            continue
        for item in entry.get('files') or ():
            hdr_hex = item.get('header')
            if not isinstance(hdr_hex, str):
                continue
            try:
                hdr = bytearray.fromhex(hdr_hex)
            except ValueError:
                continue
            if len(hdr) != savetimes.HEADER_SIZE or struct.unpack_from('<I', hdr, 0)[0] != savetimes.HEADER_MAGIC:
                continue
            struct.pack_into('<Q', hdr, savetimes.HEADER_MTIME, new_ts)
            # Also advance adjacent stat timestamps (atime at 0xC0, ctime at 0xE0) only when they already hold a Unix time
            for off in (0xC0, 0xE0):
                t = struct.unpack_from('<Q', hdr, off)[0]
                if savetimes.EARLIEST <= t < savetimes.LATEST:
                    struct.pack_into('<Q', hdr, off, new_ts)
            item['header'] = hdr.hex()
            updated_headers += 1

    tmp = manifest_path.with_name(manifest_path.name + '.overwrite.tmp')
    tmp.write_text(json.dumps(doc, indent=2) + '\n', 'utf-8')
    os.replace(tmp, manifest_path)
    return old_max or None, new_ts, updated_headers


def job_upload(target=None, ipv4=False, global_ipv6=False, overwrite=False):
    """Send the session's saves back to the PS5: to the account they came from, or, with target (another user on this PS5,
    an 8-hex user ID), as that account's saves, signed for it first (copy_to_user)."""
    c = STATE['console']; sess = Path(STATE['session']); lib = sess / 'lib'; up = sess / 'upload'; up.mkdir(exist_ok=True)
    stage('preparing')
    if not backup_ready(sess, STATE['user']['id'], STATE['title'], STATE['entryId']):
        raise Fail('incomplete_backup')
    user, entry_id = STATE['user'], STATE['entryId']
    if target and target.lower() != str(user['id']).lower():
        entry_id, user = copy_to_user(sess, lib, entry_id, target.lower())
    run_tool(['poc.dt_metadata', '--output', str(up / 'generated-metadata.db'), '--user-id', user['id'], '--assets', str(lib),
              '--user-name', user['name'], '--manifest-output', str(up / 'generated-upload-manifest.json'),
              '--source', str(lib / 'Transfer-Metadata' / 'metadata.db'), '--entry-id', str(entry_id)])
    if overwrite:
        old_ts, new_ts, hdr_count = prepare_overwrite_upload(
            up / 'generated-metadata.db', up / 'generated-upload-manifest.json'
        )
        log('Replace without deleting is on (Experimental): stamped current time %s (was %s), cleared auto-sync flags, and updated %d file headers with a fresh source device ID.'
            % (savetimes.iso(new_ts) or str(new_ts), savetimes.iso(old_ts) or 'none', hdr_count))
    manifest = json.loads((up / 'generated-upload-manifest.json').read_text('utf-8'))
    expected = {(str(key), row['path']): int(row['size']) for key, entry in manifest.items() for row in entry['files']}
    total = len(expected)
    completed = set()
    if not total:
        raise Fail('upload_incomplete', 'empty manifest')
    env = {'DT_METADATA': str(up / 'generated-metadata.db'), 'DT_ASSETS': str(lib), 'DT_MANIFEST': str(up / 'generated-upload-manifest.json'),
           'DT_UPLOAD_KIND': 'save', 'DT_LOG': str(up / 'dt-source.log'), 'DT_PAIRING_PREFIX': str(prefix_path()), 'DT_EXPECTED_HOST_ID': c['hostId'],
           'DT_AUTO_POWER': '1', 'DT_PORT': '1004', 'DT_DATA_PORT': '1005', 'DT_DISCOVERY_PORT': '1006', "DT_HOST_NAME": "Vice Custom",
           'DT_ORACLE_HOST': '127.0.0.1', 'DT_ORACLE_PORT': str(relay().port), 'DT_SYSTEM_VERSION': c['firmware']}
    if MAC:     # a Mac on Wi-Fi often misses the console's search broadcast, so the source announces itself
        env['DT_CONSOLE_IP'] = c['host']
    registry = account_registry(sess, user['id'])
    if registry:                # a PS5 that takes only accounts from Japan asks for one of them (issue #43)
        env['DT_USER_REGISTRY'] = str(registry)
    if ipv4:                    # IPv4 send-back (issue #48): every PS5 gets the answer 1.30.0 gave, the data comes over IPv4
        env['DT_FORCE_LEGACY'] = '1'
        log('IPv4 send-back is on (Experimental): the PS5 gets the older kind of answer, with its data over IPv4.')
    if global_ipv6:             # global IPv6 send-back (issue #56): advertise a global IPv6 data address, not link-local
        env['DT_ADVERTISE'] = 'global'
        log('Send over global IPv6 is on (Experimental): the PS5 is pointed at this computer’s global IPv6 address for the save data.')
    t0 = time.monotonic()
    slotreuse.invalidate_group(console_dir() / 'sessions')
    p = spawn(['poc.dt_source'], env=env)
    stage('waiting_console')
    files = 0; finished = False
    closed = False
    drain_until = None
    waiting_for_data = False
    data_seen = False
    unsupported = False
    disconnects = 0
    searched = False
    pending_b2 = False
    catalogue_sent = False
    stat_seen = False
    transfer_logged = False
    for line in upload_lines(p.stdout, lambda: drain_until):
        line = line.rstrip(); low = line.lower()
        if low.startswith('[data] cmd='):
            pending_b2 = low.startswith('[data] cmd=0xb2 ')
        elif pending_b2 and low.startswith('[data] body ('):
            pending_b2 = False
            ftype = b2_request_type(line)
            if ftype == 1 and not catalogue_sent:
                catalogue_sent = True
                log('The PS5 downloaded the transfer catalogue.')
            elif ftype == 3 and not stat_seen:
                stat_seen = True
                log('The PS5 requested save file headers before transferring.')
        if low.startswith(UNSUPPORTED_REQUEST):
            # a note for the hint of a close before any file. The source ends the control connection after a request it
            # doesn't support, so the PS5 closes on a new one: the note waits for that close, or goes with a file.
            unsupported = True
            log(line)
        hint = upload_network_hint(line)
        if hint:
            stage('waiting_console', hint=hint)
            log('The console connection needs a local IPv6 address. Waiting for reconnection.')
            continue
        if not searched and SEARCH_LINE.match(low):     # the first search only: the PS5 looks every few seconds
            searched = True
            log('The PS5 searched for Vice Custom.')
        if 'srch' in low or not line:
            continue
        note = transfer_path_note(line) or data_address_note(line)
        if note:
            log(note)
        if '[data] connection from' in low or '[tcp] connection from' in low:
            log(connection_note(line))
        note = registry_note(line)
        if note:
            log(note)
        if low.startswith(ECHO_LINES):          # the data channel's 0x92 (issue #126): its size, how far it got
            log(line[len('[data] '):])
        if 'session ended' in low or 'connection ended' in low or 'traceback' in low or 'error' in low:
            refused_key_request(t0)             # a channel closed because GarlicSaves turned its key request down
        if 'could not read windows network adapters' in low:
            raise Fail('adapter_query_failed', line)
        if 'psutil package is missing' in low:
            raise Fail('tool_failed', line)     # a source checkout that predates the psutil requirement
        if '[compat] the ps5 asked for the newer console info' in low:
            waiting_for_data = not data_seen
        elif '[data] connection from' in low:
            data_seen = True
            waiting_for_data, disconnects = False, 0
            stage('console_connected', hint=None)
        elif waiting_for_data and not files and '[cmd] session ended: connection closed' in low:
            waiting_for_data = False
            disconnects += 1
            if disconnects >= 2:
                stage('waiting_console', hint={'code': 'ipv6_data_unreached', 'platform': sys.platform})
                log('The console reconnected without opening the IPv6 data connection (TCP 1005).')
        if '[tcp] connection from' in low:
            # A new control connection starts a fresh attempt. Never pool receipts across attempts.
            if (files or finished or closed) and not (finished and files == total):
                completed.clear()
                files, finished, closed = 0, False, False
                with LOCK:
                    JOB['progress'] = {'files': 0, 'total': total}
            pending_b2 = False
            catalogue_sent = False
            stat_seen = False
            transfer_logged = False
            drain_until = None
            if disconnects < 2:
                stage('console_connected', hint=None)
        elif 'gfp5 id=' in low and ' path=' in low and files == 0:
            if ' type=3 ' in low:
                if not stat_seen:
                    stat_seen = True
                    log('The PS5 requested save file headers before transferring.')
            else:
                if overwrite and not transfer_logged:
                    transfer_logged = True
                    log('The PS5 accepted the catalogue and started transferring save files.')
                unsupported = False
                stage('transferring', hint=None, keyBusy=False)
        elif drain_until is not None and '[data] gfp5 chunk' in low:
            drain_until = time.monotonic() + UPLOAD_RECEIPT_WAIT
        elif 'gfp5 file complete' in low:
            match = re.search(r'GFP5 file complete id=(\d+) bytes=(\d+) path=(.+)$', line)
            if not match:
                continue
            key = (match[1], match[3])
            if expected.get(key) != int(match[2]):
                raise Fail('upload_incomplete', receipt_mismatch(match[3], int(match[2]), expected.get(key)))
            if key not in completed:
                completed.add(key)
                files = len(completed)
                if closed and not (finished and files == total):
                    if drain_until is None:     # the first file since a close with none: that close's hint goes
                        stage('waiting_receipts', hint=None)
                    drain_until = time.monotonic() + UPLOAD_RECEIPT_WAIT
                elif files == 1:
                    stage('transferring', hint=None, keyBusy=False)
            with LOCK:
                JOB['progress'] = {'files': files, 'total': total}
        elif 'response complete cmd=0xb3' in low:
            finished = True
        elif 'response complete cmd=0x94' in low:
            closed = True
            if files and not (finished and files == total):
                stage('waiting_receipts', hint=None)
                # Data and control lines come from different threads. A late receipt or
                # a new control connection can still arrive after this notification.
                drain_until = time.monotonic() + UPLOAD_RECEIPT_WAIT
            elif not files:
                # A control-session close does not report what is on the destination console.
                with LOCK:
                    network_hint = isinstance(JOB.get('hint'), dict)
                if not network_hint:
                    if overwrite and not unsupported and (catalogue_sent or stat_seen):
                        hint_code = 'upload_overwrite_rejected'
                        if stat_seen:
                            log('Replace without deleting: the PS5 read the catalogue and save headers, then stopped before transferring files (0 of %d).' % total)
                        else:
                            log('Replace without deleting: the PS5 downloaded the catalogue and stopped without requesting save files (0 of %d).' % total)
                    elif not unsupported and (catalogue_sent or stat_seen):
                        # the PS5 read what Save Garage offers and stopped without asking for a file: the PS5's "no data
                        # to transfer" (CE-120064-3, exho.service, 1.50.0), which a GTA VI save still on it causes
                        hint_code = 'upload_save_on_ps5'
                        log('The PS5 read the save list%s and stopped before asking for any file (0 of %d): a GTA VI save '
                            'is most likely still on the PS5 (CE-120064-3). Delete it on the PS5, then start Data Transfer again.'
                            % (' and save headers' if stat_seen else '', total))
                    else:
                        hint_code = 'upload_no_files_unsupported' if unsupported else 'upload_no_files_yet'
                        log('Control session ended before the first file completed (0 of %d).' % total)
                    stage('waiting_console', hint=hint_code)
                unsupported = False             # it was this close's: a later attempt starts without it
        elif 'address already in use' in low or 'winerror 10048' in low:
            raise Fail('port_in_use', line)
        elif 'traceback' in low or 'error' in low:
            log(line)
        if closed and finished and files == total:
            break
    if files and (files != total or not finished or not closed):
        # Every file arrived whole (each receipt is checked against the manifest) but the PS5 never sent its finish or
        # close: GitHub issue #125's save was in the game with every edit. Say that, not "only part of the save".
        code = 'upload_unconfirmed' if files == total else 'upload_incomplete'
        raise Fail(code, receipts_short(files, total, [p for k, p in expected if (k, p) not in completed]))
    if not (closed and finished and files == total):
        refused_key_request(t0)
        raise Fail('upload_failed', 'process ended')
    time.sleep(3)
    remember_recovery(None)
    (source_snapshot(sess) / 'uploaded').touch()                 # a download that was sent back is not picked up again
    with LOCK:
        sent_slots = [sl for sl in (STATE.get('slots') or []) if sl.get('modified') or sl.get('recovered')]
        if not sent_slots and STATE.get('slots'):
            sent_slots = [STATE['slots'][0]]
    for sl in sent_slots:
        ent = record_recent_slot(sl, action='sent_ps5', platform='ps5', mirror_downloads=True)
        if ent and ent.get('downloadsPath'):
            log('Saved dated backup copy to %s' % ent['downloadsPath'])
    stage('uploaded')
    with LOCK:
        STATE['readyToUpload'] = False


# ---------------- HTTP ----------------
def same_subnet(host):
    """Whether this computer and the console share a /24. If not, downloads work but the console can't find the computer when sending back."""
    import socket
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as r:
            r.connect((host, 1006)); mine = r.getsockname()[0]
        return mine.rsplit('.', 1)[0] == host.rsplit('.', 1)[0]
    except OSError:
        return None


# ---------------- Xbox cloud saves: EXPERIMENTAL, Windows only (engine/xbox_cloud, by LotteWS; docs/API.md) ----------------
# Tested on Xbox by players (LotteWS on a Series X, NeoK182, jays8043; Bruh Momentum, иииии on a Series X and mezy on a
# Series S on Discord, 5-6 Dec 2026), not by us. The /api/xbox-cloud/ endpoints answer this computer only
# (H._local_only), and state.xboxCloud (the Xbox account's gamertag and XUID, and local folders) goes only to a page on
# this computer.
_XBOX_CLOUD = None
REQUEST = threading.local()                     # .loopback: whether the request being answered comes from this computer


def xbox_cloud():
    global _XBOX_CLOUD
    with LOCK:
        if _XBOX_CLOUD is None:
            from xbox_cloud.controller import Controller
            _XBOX_CLOUD = Controller(sys.modules[__name__])
        return _XBOX_CLOUD


def xbox_sync():
    """In the Xbox cloud editor: the edits just saved (or undone) written into the download's editable files at once
    (Controller.sync), so they survive closing or restarting Save Garage before Send to Xbox. Until 1.53.0 they only got
    there on Send, and a restart in between left nothing to send (xbox_no_changes, Discord, 6 Dec 2026). A failure here
    leaves the edits in the editor as before: Send to Xbox writes them again and says what is wrong."""
    if not STATE.get('xboxCloudSession'):
        return
    try:
        xbox_cloud().sync()
    except Exception as e:
        log('The edits are saved in the editor, but could not be written into the Xbox download yet (%s). Send to Xbox '
            'tries again.' % (getattr(e, 'code', None) or str(e) or type(e).__name__))


def public_state(polling=False):
    with LOCK:
        s = json.loads(json.dumps({k: v for k, v in STATE.items()}))
        for sl in s['slots']:
            sl.pop('dir', None); sl.pop('account', None)
            for it in sl['items']:
                it.pop('type', None)
        verify = (Path(s['session']), s['user']['id'], s['title'], s['entryId']) if s.get('session') and s.get('user') else None
        if s.get('session'):
            active = Path(s['session'])
            s['draftSession'] = hashlib.sha256(str(active).encode()).hexdigest()[:24]
            if active.parent.name == 'recoveries':
                try:
                    source = json.loads((active / 'recovery-source.json').read_text(encoding='utf-8'))
                    s.update(recoveredFrom=source['from'], recoveredSlot=source['slot'])
                except (OSError, ValueError, KeyError, TypeError):
                    pass
            if not s.get('localEdit'):
                snapshot = source_snapshot(active)
                s['snapshot'] = {'date': snapshot.name, 'sent': (snapshot / 'uploaded').exists(),
                                 'older': snapshot.name < max(snapshot_history(), default=snapshot.name)}
                if active.parent.name == 'recoveries':
                    s['snapshot']['recovery'] = recovery_key(active)
        s.pop('session', None)
        s['hasSession'] = bool(STATE['session'])
        if isinstance(s.get('saveMgr'), dict):
            s['saveMgr'].pop('original', None)
            s['saveMgr'].pop('id', None)
        if s['console']:
            s['console']['sameSubnet'] = same_subnet(s['console']['host'])
        s['job'] = json.loads(json.dumps(JOB)); s['job']['log'] = s['job']['log'][-200:]      # PR #1018: keep full job log
        now = time.time()
        for c in (s['job'].get('crypto') or {}).values():      # seconds since the save job started, for the page
            c['elapsed'] = max(0, int(now - c.pop('since', now)))
        job = s['job']                                          # seconds since the job and its stage started, and the estimate
        job['estimate'] = job_estimate(job, now)
        started, since = job.pop('started', None), job.pop('stageSince', None)
        running = job.get('status') == 'running'
        job['elapsed'] = int(max(0, now - started)) if running and started else None
        job['stageElapsed'] = int(max(0, now - since)) if running and since else None
        job.pop('timings', None)
        s['xboxCloud'] = xbox_cloud().public() if getattr(REQUEST, 'loopback', False) else {'supported': False}
        s['jbPs5Status'] = jb_status_public() if getattr(REQUEST, 'loopback', False) else {'elfReady': False, 'keysReady': False}
        s['titles'] = GTA_TITLES
        s['rememberPairing'] = remember_pairing()
        s['canQuit'] = DESKTOP
        s['shell'] = SHELL or None
        s['version'] = VERSION
        s['update'] = update_state()
        s['garlic'] = garlic_state()
        s['garlicHealth'] = garlic_health()
        s['encryptedCrypto'] = enc_crypto_ready()      # an encrypted PS5 save can be opened and exported (sign-in or worker)
        s['backupService'] = backup_state()
        s['backends'] = backend_state()
        s['streamerMode'] = streamer_state()
        s['freshRevision'] = fresh_revision_state()
        s['recentSavesCount'] = len(recentsaves.list_entries(DATA))
        fo = failover_state()
        if fo is not None:
            s['failover'] = fo
    # Polls snapshot the state under LOCK; hashing must not block other requests.
    s['backupReady'] = None if s['job']['status'] == 'running' else bool(verify and backup_ready(*verify, polling=polling))
    return s


def update_state():
    """state.update for the page (docs/API.md): the updater's status, plus whether Restart now can be used."""
    u = UPDATER.public()
    u['canRestart'] = u['status'] == 'ready' and JOB['status'] != 'running' and not RESTART.is_set()
    u['restarting'] = RESTART.is_set()
    return u


# ---------------- Xbox-format saves: EXPERIMENTAL, not tested on an Xbox yet (docs/API.md, "Xbox saves") ----------------
# engine/xboxsave.py reads and writes the game's own save container. The /api/xbox/ endpoints answer this computer only,
# send nothing anywhere (the one download, the key file, happens only when the user asks for it), and keep their files
# in the data folder's xbox/ folder. Save Garage has no key values of its own: the user gives them (xbox_install_keys).
import xboxsave

XBOX_KEEP = 20                                  # imports kept in the data folder; the oldest go first
XBOX_ID_RE = re.compile(r'[0-9a-f]{24}')
XBOX_NOTE = '''GTA VI story save in the Xbox Series format, made by Vice Custom {version}.

EXPERIMENTAL: NOT TESTED ON AN XBOX. Keep a copy of anything you replace with it.

{slot}/Save Game Data      the save: the game's ASAV container, version 2 (Xbox), "{title}"
{slot}/Save Game Header    the 296-byte header the game keeps next to it

On an Xbox the game keeps these two blobs in a connected-storage container named {slot}. There is no known way to copy
a save to or from a retail Xbox Series console, so this is for tools that can, now or later.
'''


def xbox_dir():
    return DATA / 'xbox'


def xbox_keys():
    """The key values the user gave (xbox/keys.json in the data folder, mode 600), or None."""
    try:
        return xboxsave.parse_keys((xbox_dir() / 'keys.json').read_bytes())
    except (OSError, xboxsave.XboxSaveError):
        return None


def xbox_imports():
    """The imports kept, newest first."""
    out = []
    for d in (xbox_dir() / 'imports').glob('*'):
        if XBOX_ID_RE.fullmatch(d.name) and (d / 'info.json').is_file():
            try:
                info = json.loads((d / 'info.json').read_text('utf-8'))
            except ValueError:
                continue
            out.append({k: info.get(k) for k in ('id', 'name', 'slot', 'title', 'platform', 'created')})
    return sorted(out, key=lambda i: i.get('created') or 0, reverse=True)


def xbox_status():
    return {'experimental': True, 'tested': False, 'keys': xbox_keys() is not None, 'keysSource': xboxsave.KEYS_SOURCE_URL,
            'keysSourceSha256': xboxsave.KEYS_SOURCE_SHA256, 'maxBytes': xboxsave.MAX_FILE, 'imports': xbox_imports()}


def xbox_install_keys(data):
    """Keep the four values of a key file the user gave, once they match xboxsave.KEYS_FINGERPRINT (nothing in the file
    runs: the values are read as text)."""
    keys = xboxsave.parse_keys(data)
    xbox_dir().mkdir(parents=True, exist_ok=True)
    write_private(xbox_dir() / 'keys.json', xboxsave.keys_json(keys))
    rebuild_backends()


def xbox_fetch_keys():
    """Only when the user asks on the page: download the published file once (HTTPS, at most 256 KiB, through the proxy
    Save Garage uses) and keep its values when it is exactly that file. Nothing about the user or the saves goes out."""
    try:
        data = updater.Fetcher(G.proxy).get(xboxsave.KEYS_SOURCE_URL, xboxsave.MAX_KEY_FILE, 60, accept='text/plain')
    except updater.UpdateError as e:
        raise Fail('xbox_keys_download', e.code)
    if hashlib.sha256(data).hexdigest() != xboxsave.KEYS_SOURCE_SHA256:
        raise Fail('xbox_keys_unknown', 'the downloaded file is not the one expected')
    xbox_install_keys(data)


def xbox_import(data):
    """An Xbox-format save file (the "Save Game Data" blob; a PS5 container or a GarlicSaves chives.dat holding one is read
    the same way) -> its JSAV, kept under xbox/imports/<id> in the data folder with the container it came in, and what
    the page shows (docs/API.md)."""
    info = xboxsave.detect(data)
    fmt = info.get('format')
    if fmt == 'jsav':
        raise Fail('xbox_already_decoded')              # open it as a local file instead
    if fmt not in ('asav', 'slayer'):
        raise Fail(info.get('why') or 'xbox_not_a_save')
    if fmt == 'slayer':
        data = xboxsave.unwrap_slayer(data)
    jsav, h = xboxsave.decode(data, xbox_keys())
    root = xbox_dir() / 'imports'
    iid = secrets.token_hex(12)
    d = root / iid
    d.mkdir(parents=True)
    (d / 'source.asav').write_bytes(data[:h.end])
    (d / 'save.jsav').write_bytes(jsav)
    menu = xboxsave.ps5_menu_fields(h)
    out = dict(xboxsave.describe(h), id=iid, created=int(time.time()), source=fmt, experimental=True, tested=False,
               ps5={'subtitle': menu['SUBTITLE'], 'listParam': menu['SAVEDATA_LIST_PARAM'].hex()})
    (d / 'info.json').write_text(json.dumps(out), 'utf-8')
    kept = sorted((p for p in root.glob('*') if XBOX_ID_RE.fullmatch(p.name)), key=lambda p: p.stat().st_mtime, reverse=True)
    for p in kept[XBOX_KEEP:]:
        shutil.rmtree(p, ignore_errors=True)
    return out


def xbox_import_dir(iid):
    d = xbox_dir() / 'imports' / str(iid)
    if not isinstance(iid, str) or not XBOX_ID_RE.fullmatch(iid) or not (d / 'info.json').is_file():
        raise Fail('xbox_no_import')
    return d


def xbox_export_import(iid, jsav=None):
    """An import as an Xbox "Save Game Data" blob: as it came when jsav is None or unchanged (a PS5 container converted
    1 to 1), else jsav packed into a new container that keeps the import's header (title, slot, time, percentage)."""
    d = xbox_import_dir(iid)
    src = (d / 'source.asav').read_bytes()
    if jsav is None or jsav == (d / 'save.jsav').read_bytes():
        if xboxsave.parse_header(src).version == xboxsave.XBOX:
            return src
        return xboxsave.convert(src, xbox_keys(), xboxsave.XBOX)
    return xboxsave.encode(jsav, src, xbox_keys(), xboxsave.XBOX)


def xbox_export_slot(slot_file):
    """A slot of the PS5 download as an Xbox "Save Game Data" blob: as the game wrote it (its container from chives.dat,
    converted 1 to 1 and checked against the decrypted copy), or, once Save Garage edited it, the edited JSAV packed
    into a new container that keeps the slot's header."""
    slot = slot_by_file(slot_file) if STATE['session'] else None
    if not slot:
        raise Fail('no_slot')
    chives = Path(slot['dir']) / 'chives.dat'
    ps5 = xboxsave.unwrap_slayer(chives.read_bytes()) if chives.is_file() else None
    if ps5 is None:
        raise Fail('xbox_no_container')                 # GarlicSaves sent no chives.dat with this slot
    edited = Path(STATE['session']) / 'mod' / Path(slot['dir']).name / slot['inner']
    if slot.get('modified') and edited.is_file():
        return xboxsave.encode(edited.read_bytes(), ps5, xbox_keys(), xboxsave.XBOX)
    return xboxsave.convert(ps5, xbox_keys(), xboxsave.XBOX, expect=slot_bytes(slot))


def xbox_zip(data):
    """The two blobs of an Xbox slot's container and a note, as a zip: (bytes, file name)."""
    import io
    h = xboxsave.parse_header(data)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        z.writestr('%s/%s' % (h.slot, xboxsave.BLOB_DATA), data)
        z.writestr('%s/%s' % (h.slot, xboxsave.BLOB_HEADER), xboxsave.save_game_header(data))
        z.writestr('README.txt', XBOX_NOTE.format(version=VERSION, slot=h.slot, title=h.title))
    return buf.getvalue(), '%s-xbox.zip' % h.slot


# ---------------- Saves from other platforms: Xbox Series, VIctory and Whiplash. EXPERIMENTAL, not tested there yet ----
# (docs/API.md, "Saves from other platforms"). engine/platforms.py finds the save in what the player has (a file, a slot
# folder, a profile zip, a backup) and writes an edited save back the way each platform takes it. The /api/platform/
# endpoints answer this computer only, as /api/xbox/ does; uploads and exports stay in the data folder's platform/
# folder, the newest PLATFORM_KEEP of each. Nothing is written to a game's own folders, and nothing goes anywhere.
import platforms

PLATFORM_KEEP = 12
PLATFORM_TARGETS = ('xbox', 'victory', 'whiplash', 'vodka', 'ps5-file', 'ps5-container')
PLATFORM_MODES = {'xbox': ('blobs',), 'victory': ('profile', 'alone', 'folder'), 'whiplash': ('backup', 'folder'),
                  'vodka': ('backup', 'folder'), 'ps5-file': ('file',), 'ps5-container': ('container',)}
PLATFORM_NAMES = {'ps5': 'PS5', 'xbox': 'Xbox Series', 'victory': 'VIctory', 'whiplash': 'Whiplash', 'vodka': 'VODKA'}
PLATFORM_README = {
    'victory': '''GTA VI story save for VIctory, made by Vice Custom {version}: {what}.

EXPERIMENTAL: NOT TESTED ON VICTORY YET. Keep the zip VIctory makes of your saves before an import.

1. Put this zip in the Saves folder beside game_scarlett_master.exe (where F1 > EXPORT SAVE puts its zips).
2. In the game, press F1 > IMPORT SAVE and pick this zip.
3. Close the game and start it again. VIctory puts the import in place at the start, after zipping your old saves into
   the Saves folder ("backup before import ..."). No new "backup before import" zip there means the import didn't run,
   and the game is still on your old saves: import again and restart.
4. Open Load Game and load this save ({what}) before you play. The game rewrites its Autosave as you play, and
   loading another save brings back that save's look. Once it is loaded, save to a manual slot.

Vice Custom dates an edited save with the time you made it, so it is the newest save the game lists.

{keeps}
''',
    'victory-folder': '''GTA VI story save, made by Vice Custom {version}: {what}.

EXPERIMENTAL: NOT TESTED ON VICTORY OR WHIPLASH YET. Keep a copy of your saves folder first.

The zip holds one slot's folder, {folder}, with a newer version (v{n}) than the
one you have. With the game closed, copy the 7952987A folder in this zip into the game's data folder (the one that holds
7952987A), and let it merge with the folders there or replace that slot's folder. The game reads the newest version.
''',
    'whiplash': '''GTA VI story save for Whiplash, made by Vice Custom {version}: {what}.

EXPERIMENTAL: NOT TESTED ON WHIPLASH YET.

This is your backup of the game's 7952987A folder with that one save changed: {keeps}
1. Close the game.
2. In the game's data folder, rename the 7952987A folder (to 7952987A-before, for example), so you keep it.
3. Put the 7952987A folder from this zip in its place.
4. Start the game and load the save. To go back, delete the new folder and give the old one its name again.

A build with VIctory's F1 > IMPORT SAVE can import this zip instead: put it in the Saves folder beside the game.
''',
    'vodka': '''GTA VI story save for VODKA, made by Vice Custom {version}: {what}.

EXPERIMENTAL: NOT TESTED ON VODKA YET.

This is your backup of VODKA's 7952987A folder with that one save changed: {keeps}
1. Close VODKA / GTA VI.
2. Open %APPDATA%\\app.skuza.vodka\\data and rename the 7952987A folder (to 7952987A-before, for example) so you keep a backup.
3. Extract the 7952987A folder from this zip into %APPDATA%\\app.skuza.vodka\\data.
4. Start VODKA and load the save. To go back, delete the new folder and rename 7952987A-before back to 7952987A.
''',
    'xbox': '''GTA VI story save in the Xbox Series format, made by Vice Custom {version}: {what}.

EXPERIMENTAL: NOT TESTED ON AN XBOX.

{slot}/Save Game Data      the save: the game's ASAV container, version 2 (Xbox)
{slot}/Save Game Header    the 296-byte header the game keeps next to it

On an Xbox the game keeps these two blobs in a connected-storage container named {slot}. There is no known way yet to
copy a save to or from a retail Xbox Series console, so this is for tools that can, now or later.
'''}


def platform_dir():
    return DATA / 'platform'


def platform_prune(root, keep=PLATFORM_KEEP):
    kept = sorted((p for p in root.glob('*') if XBOX_ID_RE.fullmatch(p.name)), key=lambda p: p.stat().st_mtime, reverse=True)
    for p in kept[keep:]:
        shutil.rmtree(p, ignore_errors=True)


def platform_status():
    return dict(xbox_status(), maxUpload=platforms.MAX_UPLOAD, platforms=list(platforms.PLATFORMS), targets=list(PLATFORM_TARGETS))


def platform_store(name, data):
    """Keep an upload (a file or a zip) and say what it is (platforms.inspect: no key needed)."""
    name = str(name or '')[-200:]
    info = platforms.inspect(name, data)
    root = platform_dir() / 'uploads'
    uid = secrets.token_hex(12)
    d = root / uid
    d.mkdir(parents=True)
    (d / 'upload.bin').write_bytes(data)
    public = dict(info, id=uid, fileName=name.replace('\\', '/').rsplit('/', 1)[-1], created=int(time.time()))
    (d / 'info.json').write_text(json.dumps(public), 'utf-8')
    platform_prune(root)
    return public


def platform_upload(uid):
    d = platform_dir() / 'uploads' / str(uid)
    if not isinstance(uid, str) or not XBOX_ID_RE.fullmatch(uid) or not (d / 'info.json').is_file():
        raise Fail('platform_no_upload')
    info = json.loads((d / 'info.json').read_text('utf-8'))
    return (d / 'upload.bin').read_bytes(), info


def platform_public(got, info, base=None):
    """What state.platform shows of a save opened from another platform (docs/API.md)."""
    out = {'source': got['platform'], 'platforms': got['platforms'], 'kind': got['kind'], 'slot': got['slot'],
           'name': got['name'], 'title': got.get('title'), 'container': got.get('container') is not None,
           'fileName': info.get('fileName'), 'experimental': True, 'tested': False, 'base': None}
    if base is not None:
        out['base'] = {'kind': info.get('kind'), 'profile': info.get('profile'),
                       'saves': [{k: s.get(k) for k in ('slot', 'name', 'title', 'percent', 'supported')} for s in info.get('saves', [])]}
    return out


def platform_keep(dest, filename, jsav, platform):
    """Keep what a save opened with platform info needs to go back: its container and profile, in dest/platform/."""
    d = dest / 'platform'
    d.mkdir()
    if platform.get('container'):
        (d / 'container.asav').write_bytes(platform['container'])
    if platform.get('base'):
        (d / 'base.zip').write_bytes(platform['base'])
    # the save the container holds: the one opened now, or, for a save edited earlier and opened again, the one it was
    # opened from first (an export of the edited save must never fall back on the container's 1-to-1 copy)
    sha = platform['containerSha256'] if 'containerSha256' in platform else \
        hashlib.sha256(jsav).hexdigest() if platform.get('container') else None
    info = dict(platform['info'], jsavSha256=sha)
    (d / 'info.json').write_text(json.dumps(info), 'utf-8')
    return {k: v for k, v in info.items() if k != 'jsavSha256'}


def platform_reload(folder):
    """The platform info of a save edited on this computer, to open it again with it (local-reopen)."""
    d = folder / 'platform'
    try:
        info = json.loads((d / 'info.json').read_text('utf-8'))
    except (OSError, ValueError):
        return None
    if not isinstance(info, dict):
        return None
    container = (d / 'container.asav').read_bytes() if (d / 'container.asav').is_file() else None
    base = (d / 'base.zip').read_bytes() if (d / 'base.zip').is_file() else None
    sha = info.pop('jsavSha256', None)
    return {'info': info, 'container': container, 'base': base, 'containerSha256': sha}


def platform_from_backup(folder, name, data, subtitle):
    """A PS5 save opened on its own from a download on this computer keeps the game's own container (chives.dat),
    so it can go to another platform 1 to 1."""
    try:
        container = xboxsave.unwrap_slayer((folder / 'chives.dat').read_bytes())
        if container is None:
            return None
        h = xboxsave.parse_header(container)
    except (OSError, xboxsave.XboxSaveError):
        return None
    got = {'platform': 'ps5', 'platforms': ['ps5'], 'kind': 'download', 'slot': h.slot, 'name': name, 'title': subtitle,
           'container': container}
    return {'info': platform_public(got, {'fileName': name}), 'container': container, 'base': None}


def platform_open(uid, save_id, source=None):
    """Open one save of an upload in the editor, as a local file with its platform. source: where the player says it
    comes from, one of the upload's platforms (the file alone can't tell an Xbox, VIctory or Whiplash save apart: a
    title-folder backup may be VIctory's as well as Whiplash's); else the one inspect gives."""
    if JOB['status'] == 'running' or STATE.get('localEdit'):
        raise Fail('busy')                          # a file open on its own is closed first, as for every local file
    data, info = platform_upload(uid)
    got = platforms.extract(info.get('fileName') or '', data, save_id, xbox_keys())
    if source is not None:
        if source not in got['platforms']:
            raise Fail('bad_request')
        got['platform'] = source
    base = data if got.get('profile') is not None else None
    public = platform_public(got, info, base)
    open_decrypted(got['name'], got['jsav'], got.get('title') or '', {'info': public, 'container': got.get('container'), 'base': base})


def platform_source(body):
    """The save an export starts from: the file open on its own, or a save of the PS5 download (body['file'])."""
    if STATE.get('localEdit'):
        if body.get('selectionId') != STATE.get('selectionId'):
            raise Fail('selection_changed')
        sl = STATE['slots'][0]
        sess = Path(STATE['session'])
        kept = platform_reload(sess) or {}
        info = kept.get('info') or {}
        jsav = local_result(sl).read_bytes()
        slot = info.get('slot') or (xboxsave.AUTOSAVE_SLOT if sl['inner'] == 'memory.dat' else sl['inner'])
        return {'jsav': jsav, 'slot': slot, 'title': info.get('title') or sl.get('subtitle') or '', 'container': kept.get('container'),
                'containerSha256': kept.get('containerSha256'), 'base': kept.get('base'), 'source': info.get('source') or 'ps5',
                'name': sl['inner']}
    if JOB['status'] == 'running':
        raise Fail('busy')
    sl = slot_by_file(body.get('file') or '') if STATE['session'] else None
    if not sl:
        raise Fail('no_slot')
    original = slot_bytes(sl)
    edited = Path(STATE['session']) / 'mod' / Path(sl['dir']).name / sl['inner']
    jsav = edited.read_bytes() if sl.get('modified') and edited.is_file() else original
    container = None
    try:
        container = xboxsave.unwrap_slayer((Path(sl['dir']) / 'chives.dat').read_bytes())
    except OSError:
        pass
    slot = xboxsave.AUTOSAVE_SLOT if sl['inner'] == 'memory.dat' else sl['inner']
    return {'jsav': jsav, 'slot': slot, 'title': sl.get('subtitle') or '', 'container': container,
            'containerSha256': hashlib.sha256(original).hexdigest() if container else None, 'base': None, 'source': 'ps5',
            'name': sl['inner']}


def platform_base(body, src):
    """The profile an export writes into: an upload the page names (body['base']), the one the save came from
    ('source', the default), or none ('none')."""
    b = body.get('base', 'source')
    if b == 'none':
        return None, None
    if b == 'source' or b is None:
        data = src.get('base')
        if data is None:
            return None, None
    else:
        data, info = platform_upload(b)
        if info.get('kind') not in ('profile', 'backup'):
            raise Fail('platform_not_a_profile')
    z, members = platforms.zip_members(data)
    return platforms.read_profile(z, members), data


def platform_percent(jsav):
    """The 100% checklist figure of a save, for a header made from nothing."""
    try:
        import checklist
        o = checklist.read(jsav, items=False)['overall']
        v = o.get('stored') if o.get('stored') is not None else o.get('computed')
        return float(v) if v is not None else 0.0
    except Exception:
        return 0.0


def platform_export(body):
    """Write the save for a platform (docs/API.md): the file kept in the data folder's platform/exports/, and what the
    page shows about it."""
    target = body.get('target')
    if target not in PLATFORM_TARGETS:
        raise Fail('bad_request')
    mode = body.get('mode') or None
    if mode is not None and mode not in PLATFORM_MODES[target]:
        raise Fail('bad_request')
    src = platform_source(body)
    dest = body.get('slot') or src['slot']
    if not isinstance(dest, str) or not platforms.STORY_RE.fullmatch(dest):
        raise Fail('platform_bad_slot')
    jsav = src['jsav']
    if target == 'ps5-file':
        # ending where its JSON does, with the zero bytes the game writes after it (money.jsav_padding): a save of a
        # PS5 download that an edit made shorter keeps its old length, and /api/recover-slot takes at most 17 zero bytes
        # there
        data, name = money.repad(jsav), xboxsave.name_for(dest)
        summary = {'how': 'file'}
    else:
        if target == 'ps5-container' and dest == xboxsave.AUTOSAVE_SLOT and len(jsav) > savedit.AUTOSAVE_MAX:
            raise Fail('save_autosave_too_big', '%d bytes, at most %d' % (len(jsav), savedit.AUTOSAVE_MAX))
        keys = xbox_keys()
        if keys is None:
            raise Fail('xbox_keys_missing')
        profile, _ = platform_base(body, src) if target in ('victory', 'whiplash', 'vodka') else (None, None)
        if mode is None:
            mode = {'xbox': 'blobs', 'ps5-container': 'container', 'victory': 'profile' if profile is not None else None,
                    'whiplash': 'backup' if profile is not None else 'folder',
                    'vodka': 'backup' if profile is not None else 'folder'}[target]
            if mode is None:
                raise Fail('platform_need_profile')
        if mode in ('profile', 'backup') and profile is None:
            raise Fail('platform_need_profile')
        container = src.get('container')
        unchanged = container is not None and src.get('containerSha256') == hashlib.sha256(jsav).hexdigest()
        template = None
        if container is None and profile is not None:
            found = next((s for s in platforms.profile_saves(profile) if s['slot'] == dest and s['asav']), None)
            template = found['asav'] if found else None
        version = xboxsave.PS5 if target == 'ps5-container' else xboxsave.XBOX
        asav = platforms.make_asav(jsav, keys, dest, version, container=container, original=jsav if unchanged else None,
                                   template=template, title=src['title'],
                                   percent=platform_percent(jsav) if container is None and template is None else None)
        fresh = target in ('victory', 'whiplash', 'vodka') and not (unchanged and dest == src['slot'])
        if fresh:          # 1.52.0: an edited save dated now, so the game lists it as the newest (platforms.newest)
            asav = platforms.newest(asav, jsav, keys)
        h = xboxsave.parse_header(asav)
        what = '%s, "%s"' % (dest, h.title)
        if target == 'xbox':
            data, summary = platforms.xbox_zip(asav, dest, jsav, keys, PLATFORM_README['xbox'].format(version=VERSION, what=what, slot=dest))
            name = '%s-xbox.zip' % dest
        elif target == 'ps5-container':
            data, summary = platforms.ps5_container(asav, jsav, keys)
            name = xboxsave.name_for(dest)
        elif mode == 'folder':
            folder = platforms.TITLE_ID + '/' + platforms.SAVES + platforms.container_folder(dest)
            readme = PLATFORM_README['victory-folder'].format(version=VERSION, what=what, folder=folder,
                                                               n=platforms.folder_version(profile, dest))
            data, summary = platforms.slot_folder_zip(asav, dest, jsav, keys, profile, readme)
            name = 'Vice Custom - %s folder.zip' % dest
        elif target == 'victory':
            keeps = ('It keeps your other saves and your VIctory profile as they were in the zip you gave Vice Custom.'
                     if mode == 'profile' else
                     'It holds only this save: VIctory replaces all your saves with it, and makes a new profile.')
            readme = PLATFORM_README['victory'].format(version=VERSION, what=what, keeps=keeps)
            data, summary = platforms.victory_import(asav, dest, jsav, keys, profile if mode == 'profile' else None, readme)
            name = 'Vice Custom - %s for VIctory.zip' % dest
        elif target == 'vodka':
            readme = PLATFORM_README['vodka'].format(version=VERSION, what=what,
                                                     keeps='every other save, your profile and storage stay as they were in it.')
            data, summary = platforms.whiplash_backup(asav, dest, jsav, keys, profile, readme)
            name = 'Vice Custom - %s for VODKA.zip' % dest
        else:
            readme = PLATFORM_README['whiplash'].format(version=VERSION, what=what,
                                                         keeps='every other save, your profile and storage stay as they were in it.')
            data, summary = platforms.whiplash_backup(asav, dest, jsav, keys, profile, readme)
            name = 'Vice Custom - %s for Whiplash.zip' % dest
        summary.update(title=h.title, header='container' if container is not None else 'template' if template is not None else 'made',
                       unchanged=unchanged and dest == src['slot'], time=h.time, dated=fresh)
    root = platform_dir() / 'exports'
    eid = secrets.token_hex(12)
    d = root / eid
    d.mkdir(parents=True)
    (d / 'file').write_bytes(data)
    out = {'id': eid, 'name': name, 'size': len(data), 'target': target, 'mode': mode, 'slot': dest, 'from': src['slot'],
           'source': src['source'], 'summary': summary, 'experimental': True, 'tested': False, 'created': int(time.time())}
    (d / 'info.json').write_text(json.dumps(out), 'utf-8')
    platform_prune(root)
    return out


def platform_download(eid):
    d = platform_dir() / 'exports' / str(eid)
    if not isinstance(eid, str) or not XBOX_ID_RE.fullmatch(eid) or not (d / 'info.json').is_file():
        raise Fail('platform_no_export')
    info = json.loads((d / 'info.json').read_text('utf-8'))
    return (d / 'file').read_bytes(), info


# ---------------- Local PC origin connector: VODKA, VIctory, Whiplash ---------------------------------------------------
# Direct read, decrypt, edit, and atomic send-back (v<N+1> with automatic backup and running-game check) for local PC
# 7952987A XGameSave folders. Protected by H._local_only().
import localorigin


def local_origin_backup_root():
    return DATA / 'backups' / 'local-pc'


def local_origin_custom_paths():
    raw = CFG.get('localOriginPaths')
    if not isinstance(raw, list):
        return []
    out = []
    for item in raw[:12]:
        if isinstance(item, dict) and isinstance(item.get('path'), str):
            out.append({'platform': item.get('platform'), 'path': item['path']})
    return out


def local_origin_remember(platform, path):
    try:
        root = str(localorigin.resolve_title_root(path))
    except localorigin.OriginError:
        return
    defaults = {localorigin._norm_key(p) for _, p in localorigin.default_candidates()}
    if localorigin._norm_key(root) in defaults:
        return
    cur = [x for x in local_origin_custom_paths() if localorigin._norm_key(x['path']) != localorigin._norm_key(root)]
    cur.insert(0, {'platform': platform if platform in localorigin.LOCAL_PLATFORMS else None, 'path': root})
    save_config(localOriginPaths=cur[:8])


def local_origin_detect(extra_path=None, extra_platform=None):
    custom = list(local_origin_custom_paths())
    if extra_path:
        custom.insert(0, {'platform': extra_platform, 'path': extra_path})
        local_origin_remember(extra_platform, extra_path)
    out = localorigin.detect_origins(custom_paths=custom)
    out['keys'] = xbox_keys() is not None
    return out


def local_origin_open(body):
    if JOB['status'] == 'running' or STATE.get('localEdit'):
        raise Fail('busy')
    path = (body.get('path') or '').strip()
    slot = (body.get('slot') or '').strip()
    plat = body.get('platform')
    if plat not in localorigin.LOCAL_PLATFORMS:
        plat = localorigin._infer_platform(path)
    keys = xbox_keys()
    if keys is None:
        raise Fail('xbox_keys_missing')
    got = localorigin.read_origin_slot(path, slot, keys)
    local_origin_remember(plat, got['titleRoot'])
    info = {
        'source': plat,
        'platforms': list(platforms.XBOX_FORMAT),
        'kind': 'local-origin',
        'slot': got['slot'],
        'name': got['name'],
        'title': got['title'],
        'container': True,
        'fileName': Path(got['titleRoot']).name,
        'experimental': True,
        'tested': False,
        'base': None,
        'localOrigin': {
            'platform': plat,
            'label': localorigin.PLATFORM_LABELS.get(plat, plat),
            'path': got['titleRoot'],
            'slot': got['slot'],
            'version': got['version'],
            'containerDir': got['containerDir'],
        },
    }
    open_decrypted(got['name'], got['jsav'], got['title'] or '',
                   {'info': info, 'container': got['asav'], 'base': None})
    return public_state()


def local_origin_send_back(body):
    src = platform_source(body)
    origin_meta = None
    if STATE.get('localEdit') and isinstance(STATE.get('platform'), dict):
        origin_meta = STATE['platform'].get('localOrigin')
    target_path = (body.get('path') or (origin_meta or {}).get('path') or '').strip()
    if not target_path:
        raise Fail('local_origin_bad_path', 'no origin folder path provided')
    target_plat = body.get('platform') or (origin_meta or {}).get('platform') or localorigin._infer_platform(target_path)
    if target_plat not in localorigin.LOCAL_PLATFORMS:
        target_plat = localorigin._infer_platform(target_path)
    dest_slot = (body.get('slot') or (origin_meta or {}).get('slot') or src['slot'] or '').strip()
    keys = xbox_keys()
    if keys is None:
        raise Fail('xbox_keys_missing')
    jsav = src['jsav']
    res = localorigin.write_origin_slot(
        target_path,
        dest_slot,
        jsav,
        keys,
        local_origin_backup_root(),
        platform=target_plat,
        template_asav=src.get('container'),
        original_sha256=src.get('containerSha256'),
        title=src.get('title') or '',
        percent=platform_percent(jsav),
        force=bool(body.get('force')),
    )
    local_origin_remember(target_plat, res['titleRoot'])
    # Keep session origin metadata in sync with the newly written v<N+1>
    with LOCK:
        if STATE.get('localEdit') and isinstance(STATE.get('platform'), dict):
            lo = STATE['platform'].get('localOrigin')
            if isinstance(lo, dict) and localorigin._norm_key(lo.get('path', '')) == localorigin._norm_key(res['titleRoot']) and lo.get('slot') == res['slot']:
                lo['version'] = res['version']
                try:
                    pinfo = Path(STATE['session']) / 'platform' / 'info.json'
                    if pinfo.is_file():
                        saved = json.loads(pinfo.read_text('utf-8'))
                        if isinstance(saved.get('localOrigin'), dict):
                            saved['localOrigin']['version'] = res['version']
                            pinfo.write_text(json.dumps(saved), 'utf-8')
                except (OSError, ValueError):
                    pass
    return res


def local_origin_restore(body):
    return localorigin.restore_origin_backup(
        local_origin_backup_root(),
        body.get('backupId') or '',
        force=bool(body.get('force')),
    )


# ---------------- Encrypted PS5 saves: a jailbroken PS5, or one that can't use Data Transfer. EXPERIMENTAL --------------
# (docs/API.md, "Encrypted PS5 saves"; engine/encsave.py). The player copies an encrypted save image off the PS5 over FTP
# (sdimg_SAVEDATASARC0001, sdimg_sce_sdmemory, or a zip of the title folder) and chooses it here. A job decrypts it with
# the player's own GarlicSaves sign-in (W, so the local worker steps in as it does for a download), or with the local
# worker alone when there is no sign-in, and opens it in the editor as a file on this computer (open_decrypted), keeping
# the image and its whole decrypted folder (sce_sys with the keystone, chives.json, chives.dat) in the session's
# encrypted/ folder. Export is a second job: the edited save goes back into that folder, chives.dat's header gets the
# current time, and it is encrypted for the account in param.sfo's ACCOUNT_ID (or one the player gives), to an image of
# the same size the player copies back over the original, with the game closed. Nothing is sent to the PS5.
# The /api/local-enc/ endpoints answer this computer only, as every /api/local- endpoint does (H._local_only).
import encsave
encsave.fresh_revision_setting = lambda: CFG.get(FRESH_REVISION_SETTING) is True

ENC_DIR = 'encrypted'                        # in a decrypted-edits session: what the export needs
ENC_TRANSIENT = ('work', 'export')           # not carried over when the save is opened again
ENC_KEEP = 6                                 # uploads kept in the data folder's encrypted/uploads/


def enc_root():
    return DATA / 'encrypted'


def enc_crypto_ready():
    """Whether an encrypted save can be decrypted and encrypted now: a GarlicSaves sign-in, a local PS5 worker with
    GTA VI save keys, or a secondary backup provider."""
    return has_crypto_backend()


def enc_backend():
    """What decrypts and encrypts an encrypted save: W when any crypto backend is configured, else Fail('not_signed_in')."""
    if has_crypto_backend():
        return W
    raise Fail('not_signed_in')


def enc_store(name, data):
    """Keep what the player chose (encsave.read_upload: one image, or the story images of a zip) in encrypted/uploads/<id>/,
    and say what it holds: {'id', 'fileName', 'saves': [{'name', 'inner', 'size', 'autosave'}], 'created'}."""
    try:
        saves = encsave.read_upload(name, data)
    except encsave.EncSaveError as e:
        raise Fail(e.code, e.detail)
    root = enc_root() / 'uploads'
    uid = secrets.token_hex(12)
    d = root / uid
    d.mkdir(parents=True)
    for n, b in saves.items():
        (d / n).write_bytes(b)
    public = {'id': uid, 'fileName': encsave.base_name(name), 'created': int(time.time()),
              'saves': [{'name': n, 'inner': encsave.inner_name(n), 'size': len(b), 'autosave': n == encsave.AUTOSAVE_IMAGE}
                        for n, b in saves.items()]}
    (d / 'info.json').write_text(json.dumps(public), 'utf-8')
    platform_prune(root, ENC_KEEP)
    return public


def enc_upload(uid, name):
    """One image of an upload: (its path, the upload's info), or Fail."""
    d = enc_root() / 'uploads' / str(uid)
    if not isinstance(uid, str) or not XBOX_ID_RE.fullmatch(uid) or not (d / 'info.json').is_file():
        raise Fail('enc_no_upload')
    info = json.loads((d / 'info.json').read_text('utf-8'))
    if not isinstance(name, str) or name not in [s['name'] for s in info.get('saves', [])] or not (d / name).is_file():
        raise Fail('bad_slot')
    return d / name, info


def enc_keep(keep, image, top, info):
    """Lay out what an export needs, as open_decrypted copies it into a session: image/<name> (the encrypted image as the
    player chose it), source/<name> (its whole decrypted folder, sce_sys and all) and info.json."""
    name = info['name']
    (keep / 'image').mkdir(parents=True)
    shutil.copyfile(image, keep / 'image' / name)
    shutil.copytree(top, keep / 'source' / name)
    (keep / 'info.json').write_text(json.dumps(info), 'utf-8')


def enc_info(enc):
    """A session's encrypted/info.json, or None."""
    try:
        info = json.loads((Path(enc) / 'info.json').read_text('utf-8'))
    except (OSError, ValueError):
        return None
    return info if isinstance(info, dict) and encsave.IMAGE_RE.fullmatch(str(info.get('name'))) else None


def enc_title(enc):
    """The mission title an encrypted save had when it was opened, or None."""
    return (enc_info(enc) or {}).get('subtitle') or None


def enc_export_info(enc):
    """The last export of a session (encrypted/export/export.json), or None."""
    try:
        meta = json.loads((Path(enc) / 'export' / 'export.json').read_text('utf-8'))
    except (OSError, ValueError):
        return None
    return meta if isinstance(meta, dict) and (Path(enc) / 'export' / str(meta.get('name'))).is_file() else None


def enc_public(dest):
    """state.encrypted for the page, for the session folder dest (docs/API.md): the image's name and size, the account
    its param.sfo names (16 hex digits) and the last export, with upToDate saying whether it holds the save as it is
    saved now. None when the session wasn't opened from an encrypted image."""
    dest = Path(dest)
    enc = dest / ENC_DIR
    info = enc_info(enc)
    if info is None:
        return None
    out = {k: info.get(k) for k in ('name', 'inner', 'size', 'account', 'titleId', 'fileName')}
    out.update(experimental=True, tested=False, export=None)
    meta = enc_export_info(enc)
    if meta:
        edited = dest / 'edited' / info['inner']
        current = edited if edited.is_file() else dest / 'dec' / info['name'] / info['inner']
        try:
            now = hashlib.sha256(current.read_bytes()).hexdigest()
        except OSError:
            now = None
        out['export'] = {k: meta.get(k) for k in ('name', 'size', 'account', 'accountChanged', 'time', 'created')}
        out['export']['cloudRisk'] = meta.get('cloudRisk') is True
        out['export']['upToDate'] = now is not None and now == meta.get('jsavSha256')
    return out


def enc_refresh():
    """After a save of the edits or an undo in a session opened from an encrypted image: state.encrypted again, so the
    page knows the last export is out of date. Under LOCK."""
    if STATE.get('localEdit') and STATE.get('encrypted') and STATE.get('session'):
        STATE['encrypted'] = enc_public(STATE['session'])


def enc_open_start(uid, name):
    """POST /api/local-enc/open: the job that decrypts one image of an upload and opens it in the editor."""
    with LOCK:
        if JOB['status'] == 'running' or STATE.get('localEdit'):
            raise Fail('busy')
    image, info = enc_upload(uid, name)
    backend = enc_backend()
    return start_job('enc-open', lambda: job_enc_open(image, name, info, backend))


def job_enc_open(image, name, upload, backend):
    """Decrypt image (as load_slot decrypts a download's slot: a damaged copy is asked for again), check that its folder
    can go back into an image (encsave.sce_sys_problem: the keystone above all), read its account from param.sfo's
    ACCOUNT_ID, check chives.dat's header, and open the save in the editor with what the export needs."""
    stage('enc_decrypting')
    work = enc_root() / 'work' / secrets.token_hex(12)
    work.mkdir(parents=True)
    try:
        try:
            slot = load_slot(work, name, image, backend)
        except Unreadable as u:
            raise Fail({'damaged': 'enc_decrypt_bad_backup' if u.backup else 'enc_decrypt_bad',
                        'decrypt': 'enc_decrypt_failed', 'empty': 'enc_save_empty'}.get(u.why, 'save_layout_changed'), name)
        stage('enc_checking')
        top = Path(slot['dir'])
        problem = encsave.sce_sys_problem(str(top))
        if problem:
            raise Fail(problem, 'the decrypted copy of %s' % name)
        sfo_raw = (top / 'sce_sys' / 'param.sfo').read_bytes()
        try:
            account = encsave.account_of(sfo_raw)
            encsave.newer_chives((top / 'chives.dat').read_bytes())    # a header that checks out, or refused now, not at export
        except encsave.EncSaveError as e:
            raise Fail(e.code, e.detail)
        size = image.stat().st_size
        said = encsave.image_size_of(str(top))
        if said is not None and said != size:
            log('chives.json says the image had %d bytes; the file has %d' % (said, size))
        try:
            # an image that isn't the size its param.sfo declares (CE-100028-1; encsave.check_allocation): the known
            # mismatch is repaired at export, any other only logged and warned about; a geometry that contradicts
            # itself is refused now, not at export
            log(encsave.allocation_line(name, encsave.check_allocation(str(top))))
        except encsave.EncSaveError as e:
            raise Fail(e.code, e.detail)
        sfo = sfo_fields(top / 'sce_sys' / 'param.sfo')
        subtitle = sfo.get('SUBTITLE') if isinstance(sfo.get('SUBTITLE'), str) else ''
        title_id = sfo.get('TITLE_ID') if isinstance(sfo.get('TITLE_ID'), str) else ''
        inner = slot['inner']
        info = {'name': name, 'inner': inner, 'size': size, 'account': account, 'titleId': title_id[:16], 'subtitle': subtitle,
                'fileName': upload.get('fileName'), 'sha256': backup_digest(image), 'created': int(time.time())}
        log('Encrypted save %s: %d bytes, %s, %s' % (name, size, title_id or 'no title ID',
                                                     'an account never activated for PSN' if account == '0' * 16 else 'an activated account'))
        keep = work / 'keep'
        enc_keep(keep, image, top, info)
        data = (top / inner).read_bytes()
        open_decrypted(inner, data, subtitle, platform_from_backup(top, inner, data, subtitle),
                       saved_at=savetimes.from_params(sfo.get('PARAMS')), encrypted=keep, in_job=True)
        stage('enc_opened')
    finally:
        shutil.rmtree(work, ignore_errors=True)


def enc_export_start(body):
    """POST /api/local-enc/export: the job that encrypts the edited save again. body: {'selectionId', 'account': 16 hex
    digits in param.sfo's order, or none for the account the save came with}."""
    with LOCK:
        if not STATE.get('localEdit') or body.get('selectionId') != STATE.get('selectionId'):
            raise Fail('selection_changed')
        if not STATE.get('encrypted'):
            raise Fail('enc_not_open')
        if JOB['status'] == 'running':
            raise Fail('busy')
        selection, info = STATE['selectionId'], enc_info(Path(STATE['session']) / ENC_DIR)
    if info is None:
        raise Fail('enc_not_open')
    given = body.get('account')
    try:
        account = info['account'] if given in (None, '') else encsave.checked_account(given)
    except encsave.EncSaveError as e:
        raise Fail(e.code, e.detail)
    backend = enc_backend()
    return start_job('enc-export', lambda: job_enc_export(selection, account, backend))


def job_enc_export(selection, account, backend):
    """The edited save (as saved: local_result) into a copy of the source image's decrypted folder, with chives.dat's
    header made the newest (encsave.build_workspace), encrypted for account, and checked to have the size of the image it
    came from. Kept in the session's encrypted/export/ under the image's own name, for /api/local-enc/download."""
    with LOCK:
        if not STATE.get('localEdit') or STATE.get('selectionId') != selection:
            raise Fail('selection_changed')
        sess, slot = Path(STATE['session']), STATE['slots'][0]
    enc = sess / ENC_DIR
    info = enc_info(enc)
    if info is None:
        raise Fail('enc_not_open')
    name = info['name']
    stage('enc_preparing')
    jsav = local_result(slot).read_bytes()
    if name == savedit.AUTOSAVE_FILE and len(jsav) > savedit.AUTOSAVE_MAX:
        # the Autosave goes back into a fixed 2 MiB memory.dat, as job_patch refuses it for a send-back
        raise Fail('save_autosave_too_big', '%d bytes, at most %d' % (len(jsav), savedit.AUTOSAVE_MAX))
    work = enc / 'work'
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir()
    try:
        try:
            z, made = encsave.build_workspace(str(enc / 'source' / name), name, jsav, account, str(work))
        except encsave.EncSaveError as e:
            raise Fail(e.code, e.detail)
        log('Export: header time %d, %s account%s' % (made['time'], 'zero' if made['account'] == '0' * 16 else 'the',
                                                      ' (changed from the save\'s own)' if made['accountChanged'] else ''))
        log(encsave.allocation_line(name, made['allocation']))
        stage('encrypting')
        out = work / ('out-' + name)
        backend.encrypt(z, made['account'], str(out), on_status=lambda s: log('encrypt: ' + s))
        stage('enc_checking')
        try:
            encsave.check_result(str(out), info['size'])
        except encsave.EncSaveError as e:
            raise Fail(e.code, e.detail)
        risk = bool(allocation_warning(out, made['allocation'], name))
        exp = enc / 'export'
        shutil.rmtree(exp, ignore_errors=True)
        exp.mkdir()
        os.replace(out, exp / name)
        meta = {'name': name, 'size': info['size'], 'account': made['account'], 'accountChanged': made['accountChanged'],
                'time': made['time'], 'created': int(time.time()), 'jsavSha256': hashlib.sha256(jsav).hexdigest(),
                'cloudRisk': risk}
        (exp / 'export.json').write_text(json.dumps(meta), 'utf-8')
        with LOCK:
            if STATE.get('session') == str(sess):
                STATE['encrypted'] = enc_public(sess)
        stage('enc_exported')
    finally:
        shutil.rmtree(work, ignore_errors=True)


def enc_download(selection):
    """GET /api/local-enc/download: the last export of the save open now, (bytes, the image's own name)."""
    with LOCK:
        if not STATE.get('localEdit') or selection != STATE.get('selectionId') or not STATE.get('encrypted'):
            raise Fail('selection_changed')
        enc = Path(STATE['session']) / ENC_DIR
    meta = enc_export_info(enc)
    if meta is None:
        raise Fail('enc_no_export')
    return (enc / 'export' / meta['name']).read_bytes(), meta['name']


# ---------------- Vice Custom JB: Direct Jailbroken PS5 bridge (engine/jbps5.py) ----------------
import jbps5

JB_SETTING = 'jbPs5'
JB_DIR = 'jbps5'
JB_TRANSIENT = ('work', 'export')
JB_LAST_HEALTH = {'host': None, 'port': None, 'version': None, 'outdated': False}


def _jb_record_health(host, port, info):
    ver = str(info.get('version') or '') if isinstance(info, dict) else ''
    outdated = jbps5.payload_outdated(info)
    JB_LAST_HEALTH.update(host=host, port=port, version=ver or None, outdated=outdated)
    return {'version': ver or None, 'outdated': outdated}


def jb_elf_path():
    p = ROOT / 'assets' / 'ps5' / 'vicecustom-jb-ps5.elf'
    return p if p.is_file() else ROOT / 'assets' / 'ps5' / 'savegarage-jb-ps5.elf'


def jb_backups_root():
    return DATA / 'jb-ps5' / 'backups'


def _jb_meta_cache_path():
    return DATA / 'jb-ps5' / 'meta_cache.json'


def _jb_meta_load():
    try:
        doc = json.loads(_jb_meta_cache_path().read_text('utf-8'))
        return doc if isinstance(doc, dict) else {}
    except (OSError, ValueError):
        return {}


def _jb_meta_save(cache):
    p = _jb_meta_cache_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.parent / ('.meta_%d.tmp' % threading.get_ident())
    tmp.write_text(json.dumps(cache, ensure_ascii=False), 'utf-8')
    os.replace(tmp, p)


def _jb_enrich_saves(saves, cache):
    for s in saves:
        m = cache.get(s.get('path') or '')
        if isinstance(m, dict) and m.get('size') == s.get('size') and m.get('mtime') == s.get('mtime'):
            if m.get('subtitle'):
                s['subtitle'] = m['subtitle']
            if m.get('savedAt'):
                s['savedAt'] = m['savedAt']
            if m.get('account'):
                s['account'] = m['account']
    return saves


def jb_cfg():
    try:
        return jbps5.normalize_cfg(CFG.get(JB_SETTING))
    except ValueError:
        return {'host': '', 'port': jbps5.DEFAULT_PORT, 'elfldrPort': jbps5.DEFAULT_ELFLDR_PORT,
                'pldmgrPort': jbps5.DEFAULT_PLDMGR_PORT}


def jb_status_public():
    c = jb_cfg()
    same = JB_LAST_HEALTH.get('host') == c['host'] and JB_LAST_HEALTH.get('port') == c['port']
    return {
        'host': c['host'],
        'port': c['port'],
        'elfldrPort': c['elfldrPort'],
        'pldmgrPort': c['pldmgrPort'],
        'keysReady': xbox_keys() is not None,
        'elfReady': jb_elf_path().is_file(),
        'backupsDir': str(jb_backups_root()),
        'payloadVersion': jbps5.PAYLOAD_VERSION,
        'ps5PayloadVersion': JB_LAST_HEALTH.get('version') if same else None,
        'ps5PayloadOutdated': bool(JB_LAST_HEALTH.get('outdated')) if same else False,
    }


def jb_info(jb):
    try:
        info = json.loads((Path(jb) / 'info.json').read_text('utf-8'))
    except (OSError, ValueError):
        return None
    return info if isinstance(info, dict) and jbps5.valid_ps5_path(info.get('ps5Path')) else None


def jb_export_info(jb):
    try:
        meta = json.loads((Path(jb) / 'export' / 'export.json').read_text('utf-8'))
    except (OSError, ValueError):
        return None
    return meta if isinstance(meta, dict) and (Path(jb) / 'export' / 'export.zip').is_file() else None


def jb_write_info(jb):
    try:
        meta = json.loads((Path(jb) / 'last_write.json').read_text('utf-8'))
    except (OSError, ValueError):
        return None
    return meta if isinstance(meta, dict) else None


def jb_public(dest):
    dest = Path(dest)
    jb = dest / JB_DIR
    info = jb_info(jb)
    if info is None:
        return None
    out = {k: info.get(k) for k in ('host', 'port', 'uid', 'titleId', 'saveName', 'inner', 'ps5Path',
                                    'account', 'subtitle', 'size', 'backupPath')}
    out['export'] = None
    out['lastWrite'] = None
    edited = dest / 'edited' / info['inner']
    current = edited if edited.is_file() else dest / 'dec' / info['saveName'] / info['inner']
    try:
        now_sha = hashlib.sha256(current.read_bytes()).hexdigest()
    except OSError:
        now_sha = None
    em = jb_export_info(jb)
    if em:
        out['export'] = {k: em.get(k) for k in ('account', 'accountChanged', 'time', 'created', 'packedSize')}
        out['export']['upToDate'] = now_sha is not None and now_sha == em.get('jsavSha256')
    wm = jb_write_info(jb)
    if wm:
        out['lastWrite'] = {k: wm.get(k) for k in ('targetPath', 'backupPath', 'account', 'writtenAt', 'size')}
        out['lastWrite']['upToDate'] = now_sha is not None and now_sha == wm.get('jsavSha256')
    return out


def jb_refresh():
    if STATE.get('localEdit') and STATE.get('jbPs5') and STATE.get('session'):
        STATE['jbPs5'] = jb_public(STATE['session'])


def jb_settings(body):
    cfg = jbps5.normalize_cfg(body)
    with LOCK:
        if JOB['status'] == 'running':
            raise Fail('busy')
        save_config(**{JB_SETTING: cfg})
    return jb_status_public()


def jb_discover(body=None):
    c = jb_cfg()
    body = body if isinstance(body, dict) else {}
    jb_port = jbps5.check_port(body.get('port'), c['port'])
    elf_port = jbps5.check_port(body.get('elfldrPort'), c['elfldrPort'])
    pm_port = jbps5.check_port(body.get('pldmgrPort'), c['pldmgrPort'])
    known = []
    try:
        known = discover() or []
    except Exception:
        pass
    consoles = jbps5.discover_jb_ps5(known_consoles=known, jb_port=jb_port, elfldr_port=elf_port, pldmgr_port=pm_port)
    return {'ok': True, 'consoles': consoles}


def jb_test(body):
    cfg = jbps5.normalize_cfg(body if isinstance(body, dict) and body.get('host') else jb_cfg())
    if not cfg['host']:
        raise Fail('jb_bad_host', 'Enter your jailbroken PS5 IP address')
    info = jbps5.health(cfg['host'], cfg['port'])
    hp = _jb_record_health(cfg['host'], cfg['port'], info)
    return {'ok': True, 'health': info, 'host': cfg['host'], 'port': cfg['port'],
            'ps5PayloadVersion': hp['version'], 'ps5PayloadOutdated': hp['outdated']}


def jb_deploy(body):
    cfg = jbps5.normalize_cfg(body if isinstance(body, dict) and body.get('host') else jb_cfg())
    if not cfg['host']:
        raise Fail('jb_bad_host', 'Enter your jailbroken PS5 IP address')
    res = jbps5.auto_deploy(
        cfg['host'],
        jb_elf_path(),
        elfldr_port=cfg['elfldrPort'],
        pldmgr_port=cfg['pldmgrPort'],
        jb_port=cfg['port'],
    )
    info = res['health']
    hp = _jb_record_health(cfg['host'], cfg['port'], info)
    with LOCK:
        save_config(**{JB_SETTING: cfg})
    return {'ok': True, 'health': info, 'method': res['method'], 'deployPort': res['port'],
            'host': cfg['host'], 'port': cfg['port'],
            'ps5PayloadVersion': hp['version'], 'ps5PayloadOutdated': hp['outdated']}


def jb_list_saves(host=None, port=None):
    c = jb_cfg()
    h = (host or c['host']).strip()
    p = jbps5.check_port(int(port) if port else None, c['port'])
    if not h:
        raise Fail('jb_bad_host', 'Enter your jailbroken PS5 IP address')
    raw_saves = jbps5.list_saves(h, p)
    hp = {'version': None, 'outdated': False}
    try:
        hp = _jb_record_health(h, p, jbps5.health(h, p))
    except jbps5.JbPs5Error:
        pass
    gta_set = set(GTA_TITLES)
    saves = []
    for s in raw_saves:
        tid = str(s.get('titleId') or '')
        sname = str(s.get('saveName') or '')
        is_gta = tid in gta_set
        is_story = bool(s.get('isStory'))
        saves.append({
            'uid': str(s.get('uid') or ''),
            'titleId': tid,
            'saveName': sname,
            'inner': encsave.inner_name(sname) if is_story else sname,
            'path': str(s.get('path') or ''),
            'size': int(s.get('size') or 0),
            'mtime': int(s.get('mtime') or 0),
            'isAutosave': bool(s.get('isAutosave')),
            'isStory': is_story,
            'isGta': is_gta,
        })
    _jb_enrich_saves(saves, _jb_meta_load())
    saves.sort(key=lambda x: (not x['isGta'], not x['isStory'], x['uid'], x['titleId'], x['isAutosave'], -(x['mtime'] or 0), x['saveName']))
    return {'ok': True, 'host': h, 'port': p, 'saves': saves,
            'payloadVersion': jbps5.PAYLOAD_VERSION,
            'ps5PayloadVersion': hp['version'],
            'ps5PayloadOutdated': hp['outdated']}


def jb_peek_saves(body):
    c = jb_cfg()
    h = str((body or {}).get('host') or c['host']).strip()
    p = jbps5.check_port((body or {}).get('port'), c['port'])
    if not h or not jbps5.valid_host(h):
        raise Fail('jb_bad_host', 'Enter a valid PS5 IP address')
    listed = jb_list_saves(h, p)
    saves = listed['saves']
    wanted = set((body or {}).get('paths') or [])
    cache = _jb_meta_load()
    changed = False
    for s in saves:
        ps5_path = s['path']
        if wanted and ps5_path not in wanted:
            continue
        if not wanted and not (s['isGta'] and s['isStory']):
            continue
        cached = cache.get(ps5_path)
        if isinstance(cached, dict) and cached.get('size') == s['size'] and cached.get('mtime') == s['mtime'] and cached.get('subtitle'):
            continue
        try:
            bundle = jbps5.pull_bundle(h, p, ps5_path)
            sfo_raw, acct = jbps5.extract_sfo_from_bundle(bundle)
            sfo = sfo_fields_bytes(sfo_raw)
            subtitle = sfo.get('SUBTITLE') if isinstance(sfo.get('SUBTITLE'), str) else ''
            saved_at = savetimes.from_params(sfo.get('PARAMS'))
            cache[ps5_path] = {
                'size': s['size'],
                'mtime': s['mtime'],
                'subtitle': subtitle,
                'savedAt': saved_at,
                'account': acct,
            }
            changed = True
        except Exception:
            continue
    if changed:
        _jb_meta_save(cache)
        _jb_enrich_saves(saves, cache)
    return {'ok': True, 'host': h, 'port': p, 'saves': saves}


def jb_open_start(body):
    with LOCK:
        if JOB['status'] == 'running' or STATE.get('localEdit'):
            raise Fail('busy')
    c = jb_cfg()
    host = str((body or {}).get('host') or c['host']).strip()
    port = jbps5.check_port((body or {}).get('port'), c['port'])
    ps5_path = str((body or {}).get('path') or '').strip()
    if not host or not jbps5.valid_host(host):
        raise Fail('jb_bad_host', 'Enter a valid PS5 IP address')
    if not jbps5.valid_ps5_path(ps5_path):
        raise Fail('jb_bad_path', 'Invalid PS5 save path')
    keys = xbox_keys()
    if keys is None:
        raise Fail('xbox_keys_missing', 'Download or load the GTA VI save key file (keys.json) first')
    return start_job('jb-open', lambda: job_jb_open(host, port, ps5_path, keys))


def job_jb_open(host, port, ps5_path, keys):
    stage('jb_backing_up')
    parts = ps5_path.split('/')
    uid, title_id, save_name = parts[3], parts[5], parts[6]
    log('Backing up original %s (%s) from %s...' % (save_name, title_id, host))
    raw_img = jbps5.download_raw(host, port, ps5_path)
    stage('jb_pulling')
    log('Decrypting temporary copy on jailbroken PS5 (original stays untouched)...')
    bundle = jbps5.pull_bundle(host, port, ps5_path)
    backup_zip = jbps5.save_immutable_backup(jb_backups_root(), host, uid, title_id, save_name, raw_img, bundle)
    log('Saved immutable backup: %s' % backup_zip)

    stage('jb_opening')
    extracted = jbps5.extract_save_from_bundle(bundle, save_name, keys)
    sfo = sfo_fields_bytes(extracted['sfoRaw'])
    subtitle = sfo.get('SUBTITLE') if isinstance(sfo.get('SUBTITLE'), str) else ''
    sfo_title = sfo.get('TITLE_ID') if isinstance(sfo.get('TITLE_ID'), str) else title_id
    saved_at = savetimes.from_params(sfo.get('PARAMS'))
    try:
        cache = _jb_meta_load()
        cache[ps5_path] = {
            'size': len(raw_img),
            'mtime': int(time.time()) if ps5_path not in cache else cache[ps5_path].get('mtime', 0),
            'subtitle': subtitle,
            'savedAt': saved_at,
            'account': extracted['account'],
        }
        _jb_meta_save(cache)
    except Exception:
        pass

    work = DATA / 'jb-ps5' / 'work' / secrets.token_hex(12)
    work.mkdir(parents=True, exist_ok=True)
    try:
        (work / 'bundle.zip').write_bytes(bundle)
        if extracted['asavTemplate'] is not None:
            (work / 'asav_template.bin').write_bytes(extracted['asavTemplate'])
        (work / 'raw_inner.bin').write_bytes(extracted['rawSave'])
        info = {
            'host': host,
            'port': port,
            'uid': uid,
            'titleId': sfo_title[:16] or title_id,
            'saveName': extracted['imageName'],
            'inner': extracted['inner'],
            'ps5Path': ps5_path,
            'account': extracted['account'],
            'subtitle': subtitle,
            'size': len(raw_img),
            'backupPath': str(backup_zip),
            'created': int(time.time()),
        }
        (work / 'info.json').write_text(json.dumps(info), 'utf-8')
        open_decrypted(
            extracted['inner'],
            extracted['jsav'],
            subtitle=subtitle,
            saved_at=saved_at,
            jbps5=work,
            in_job=True,
        )
        stage('jb_opened')
    finally:
        shutil.rmtree(work, ignore_errors=True)


def sfo_fields_bytes(raw_sfo):
    tmp = DATA / 'jb-ps5' / ('_sfo_%d.tmp' % threading.get_ident())
    tmp.parent.mkdir(parents=True, exist_ok=True)
    try:
        tmp.write_bytes(raw_sfo)
        return sfo_fields(tmp)
    finally:
        tmp.unlink(missing_ok=True)


def _jb_session_context(selection, account_given):
    with LOCK:
        if not STATE.get('localEdit') or STATE.get('selectionId') != selection:
            raise Fail('selection_changed')
        if not STATE.get('jbPs5'):
            raise Fail('jb_not_open')
        sess, slot = Path(STATE['session']), STATE['slots'][0]
    jb = sess / JB_DIR
    info = jb_info(jb)
    if info is None:
        raise Fail('jb_not_open')
    jsav = local_result(slot).read_bytes()
    keys = xbox_keys()
    acct = None if account_given in (None, '') else encsave.checked_account(account_given)
    return sess, jb, info, jsav, keys, acct


def _jb_build_for_session(selection, account_given):
    sess, jb, info, jsav, keys, acct = _jb_session_context(selection, account_given)
    if info['inner'] == savedit.AUTOSAVE_FILE and len(jsav) > savedit.AUTOSAVE_MAX:
        raise Fail('save_autosave_too_big', '%d bytes, at most %d' % (len(jsav), savedit.AUTOSAVE_MAX))
    bundle = (jb / 'bundle.zip').read_bytes()
    tpl_path = jb / 'asav_template.bin'
    asav_tpl = tpl_path.read_bytes() if tpl_path.is_file() else None
    raw_old_p = jb / 'raw_inner.bin'
    raw_old = raw_old_p.read_bytes() if raw_old_p.is_file() else None
    zip_bytes, meta = jbps5.build_push_zip(bundle, asav_tpl, info['inner'], jsav, keys, account_hex=acct, raw_old_save=raw_old)
    return sess, jb, info, zip_bytes, meta


def jb_export_start(body):
    with LOCK:
        if not STATE.get('localEdit') or body.get('selectionId') != STATE.get('selectionId'):
            raise Fail('selection_changed')
        if not STATE.get('jbPs5'):
            raise Fail('jb_not_open')
        if JOB['status'] == 'running':
            raise Fail('busy')
    sel = body.get('selectionId')
    acct = body.get('account')
    return start_job('jb-export', lambda: job_jb_export(sel, acct))


def job_jb_export(selection, account_given):
    stage('jb_packing')
    sess, jb, info, zip_bytes, meta = _jb_build_for_session(selection, account_given)
    exp = jb / 'export'
    shutil.rmtree(exp, ignore_errors=True)
    exp.mkdir(parents=True)
    (exp / 'export.zip').write_bytes(zip_bytes)
    meta['created'] = int(time.time())
    meta['name'] = '%s_%s_edited.zip' % (info['titleId'], info['saveName'])
    (exp / 'export.json').write_text(json.dumps(meta), 'utf-8')
    with LOCK:
        if STATE.get('session') == str(sess):
            STATE['jbPs5'] = jb_public(sess)
    stage('jb_exported')


def jb_download(selection):
    with LOCK:
        if not STATE.get('localEdit') or selection != STATE.get('selectionId') or not STATE.get('jbPs5'):
            raise Fail('selection_changed')
        jb = Path(STATE['session']) / JB_DIR
    meta = jb_export_info(jb)
    if meta is None:
        raise Fail('jb_no_export')
    return (jb / 'export' / 'export.zip').read_bytes(), meta.get('name') or 'ps5_save_edited.zip'


def jb_push_start(body):
    if not isinstance(body, dict) or body.get('confirmOverwrite') is not True:
        raise Fail('jb_overwrite_not_confirmed', 'You must explicitly confirm overwriting the PS5 save slot')
    with LOCK:
        if not STATE.get('localEdit') or body.get('selectionId') != STATE.get('selectionId'):
            raise Fail('selection_changed')
        if not STATE.get('jbPs5'):
            raise Fail('jb_not_open')
        if JOB['status'] == 'running':
            raise Fail('busy')
    sel = body.get('selectionId')
    acct = body.get('account')
    target_path = body.get('targetPath')
    return start_job('jb-push', lambda: job_jb_push(sel, acct, target_path))


def job_jb_push(selection, account_given, target_path):
    stage('jb_packing')
    sess, jb, info, jsav, keys, acct = _jb_session_context(selection, account_given)
    target = str(target_path or info['ps5Path']).strip()
    if not jbps5.valid_ps5_path(target):
        raise Fail('jb_bad_path', target)
    c = jb_cfg()
    host = info.get('host') or c['host']
    port = int(info.get('port') or c['port'])
    if target == info['ps5Path']:
        _, _, _, zip_bytes, meta = _jb_build_for_session(selection, account_given)
    else:
        parts = target.split('/')
        t_uid, t_title, t_save_name = parts[3], parts[5], parts[6]
        t_canon = encsave.canon_image(t_save_name)
        if not t_canon:
            raise Fail('jb_not_story', 'Only GTA VI story saves (Autosave or manual slots) are supported: %s' % t_save_name)
        t_inner = encsave.inner_name(t_canon)
        if t_inner == savedit.AUTOSAVE_FILE and len(jsav) > savedit.AUTOSAVE_MAX:
            raise Fail('save_autosave_too_big', '%d bytes, at most %d' % (len(jsav), savedit.AUTOSAVE_MAX))
        log('Reading target slot %s and saving PC backup before replacing...' % t_save_name)
        t_raw = jbps5.download_raw(host, port, target)
        t_bundle = jbps5.pull_bundle(host, port, target)
        jbps5.save_immutable_backup(jb_backups_root(), host, t_uid, t_title, t_save_name, t_raw, t_bundle)
        t_ex = jbps5.extract_save_from_bundle(t_bundle, t_save_name, keys)
        zip_bytes, meta = jbps5.build_push_zip(
            t_bundle,
            t_ex['asavTemplate'],
            t_ex['inner'],
            jsav,
            keys,
            account_hex=acct,
            raw_old_save=t_ex['rawSave'],
        )
    stage('jb_pushing')
    log('Backing up target slot on PS5, rebuilding PFS, verifying, and writing %s...' % target)
    res = jbps5.push_bundle(
        host, port, target, zip_bytes,
        account_hex=meta['account'] if meta.get('accountChanged') else None,
        confirm_overwrite=True,
    )
    log('PS5 write verified (PS5 backup at %s)' % (res.get('backupPath') or 'saved'))
    wm = {
        'targetPath': target,
        'backupPath': res.get('backupPath') or '',
        'account': meta['account'],
        'writtenAt': int(time.time()),
        'size': int(res.get('size') or 0),
        'jsavSha256': meta['jsavSha256'],
    }
    (jb / 'last_write.json').write_text(json.dumps(wm), 'utf-8')
    with LOCK:
        if STATE.get('session') == str(sess):
            STATE['jbPs5'] = jb_public(sess)
    stage('jb_pushed')


def content_disposition(name):
    """attachment, with an ASCII name and the exact one in RFC 5987 form."""
    from urllib.parse import quote
    plain = re.sub(r'[^A-Za-z0-9 ._()-]', '_', name) or 'save'
    return 'attachment; filename="%s"; filename*=UTF-8\'\'%s' % (plain, quote(name))


class H(BaseHTTPRequestHandler):
    server_version = "ViceCustom"

    def log_message(self, *a):
        pass

    def _send(self, code, obj=None, raw=None, ctype='application/json; charset=utf-8', headers=None):
        body = raw if raw is not None else json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(code); self.send_header('Content-Type', ctype); self.send_header('Content-Length', str(len(body)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        if 'Cache-Control' not in (headers or {}):
            self.send_header('Cache-Control', 'no-store')
        self.end_headers(); self.wfile.write(body)

    def _octets(self, n, limit=xboxsave.MAX_FILE, empty=False):
        """The request body as raw bytes: application/octet-stream, at most limit bytes."""
        if self.headers.get_content_type() != 'application/octet-stream' or not (0 if empty else 1) <= n <= limit:
            raise Fail('xbox_bad_upload', 'application/octet-stream, 1 to %d bytes' % limit)
        data = self.rfile.read(n) if n else b''
        if len(data) != n:
            raise Fail('xbox_bad_upload', 'the upload ended early')
        return data

    def _json_body(self, n):
        if not 0 < n <= 65536:
            raise Fail('bad_request')
        body = json.loads(self.rfile.read(n) or b'{}')
        if not isinstance(body, dict):
            raise Fail('bad_request')
        return body

    def _xbox(self, method, url, n=0):
        """The /api/xbox/ endpoints (docs/API.md, "Xbox saves"). This computer only, whatever SAVEGARAGE_ALLOW says."""
        path, q = url.path, parse_qs(url.query)
        try:
            try:
                local = ipaddress.ip_address(self.client_address[0]).is_loopback
            except ValueError:
                local = False
            if not local:
                return self._send(403, {'error': 'forbidden'})
            if method == 'GET' and path == '/api/xbox/status':
                return self._send(200, xbox_status())
            if method == 'GET' and path == '/api/xbox/jsav':          # an import's JSAV, for the local-file editor
                d = xbox_import_dir((q.get('id') or [''])[0])
                name = json.loads((d / 'info.json').read_text('utf-8'))['name']
                return self._send(200, raw=(d / 'save.jsav').read_bytes(), ctype='application/octet-stream',
                                  headers={'Content-Disposition': 'attachment; filename="%s"' % name})
            if method == 'POST' and path == '/api/xbox/inspect':      # what a file is; no key needed, nothing kept
                return self._send(200, xboxsave.detect(self._octets(n)))
            if method == 'POST' and path == '/api/xbox/import':
                return self._send(200, xbox_import(self._octets(n)))
            if method == 'POST' and path == '/api/xbox/export':
                if q.get('slot'):                                     # a slot of the PS5 download
                    if JOB['status'] == 'running':
                        raise Fail('busy')
                    data = xbox_export_slot(q['slot'][0])
                elif q.get('id'):                                     # an import, unchanged or with the edited JSAV
                    data = xbox_export_import(q['id'][0], self._octets(n, empty=True) if n else None)
                else:
                    raise Fail('bad_request')
                z, name = xbox_zip(data)
                return self._send(200, raw=z, ctype='application/zip',
                                  headers={'Content-Disposition': 'attachment; filename="%s"' % name})
            if method == 'GET' and path == '/api/platform/status':
                return self._send(200, platform_status())
            if method == 'POST' and path == '/api/platform/inspect':     # what a file or zip is, kept for open and export
                return self._send(200, platform_store((q.get('name') or [''])[0], self._octets(n, limit=platforms.MAX_UPLOAD)))
            if method == 'POST' and path == '/api/platform/open':        # one save of an upload, in the editor
                body = self._json_body(n)
                platform_open(body.get('id'), body.get('save'), body.get('platform'))
                return self._send(200, public_state())
            if method == 'POST' and path == '/api/platform/export':      # the save written for a platform
                return self._send(200, platform_export(self._json_body(n)))
            if method == 'GET' and path == '/api/platform/download':
                data, info = platform_download((q.get('id') or [''])[0])
                return self._send(200, raw=data, ctype='application/zip' if info['name'].endswith('.zip') else 'application/octet-stream',
                                  headers={'Content-Disposition': content_disposition(info['name'])})
            if method == 'GET' and path == '/api/local-origin/detect':
                extra = (q.get('path') or [''])[0].strip() or None
                eplat = (q.get('platform') or [''])[0].strip() or None
                return self._send(200, local_origin_detect(extra_path=extra, extra_platform=eplat))
            if method == 'POST' and path == '/api/local-origin/open':
                return self._send(200, local_origin_open(self._json_body(n)))
            if method == 'POST' and path == '/api/local-origin/send-back':
                return self._send(200, local_origin_send_back(self._json_body(n)))
            if method == 'POST' and path == '/api/local-origin/restore':
                return self._send(200, local_origin_restore(self._json_body(n)))
            if method == 'POST' and path == '/api/xbox/keys':
                if self.headers.get_content_type() == 'application/octet-stream':
                    if n > xboxsave.MAX_KEY_FILE:         # far bigger than the key file: say it's the wrong file, not "too big"
                        raise Fail('xbox_keys_unknown', 'file too big for the key file')
                    xbox_install_keys(self._octets(n, limit=xboxsave.MAX_KEY_FILE))
                else:
                    body = json.loads(self.rfile.read(n) or b'{}') if 0 < n <= 4096 else {}
                    if not isinstance(body, dict):
                        raise Fail('bad_request')
                    if body.get('forget') is True:
                        (xbox_dir() / 'keys.json').unlink(missing_ok=True)
                        rebuild_backends()
                    elif body.get('fetch') is True:
                        xbox_fetch_keys()
                    else:
                        raise Fail('bad_request')
                return self._send(200, xbox_status())
            return self._send(404, {'error': 'not_found'})
        except xboxsave.XboxSaveError as e:
            return self._send(409, {'error': e.code, 'detail': e.detail})
        except Fail as e:
            return self._send(409, {'error': e.code, 'detail': str(e.detail)})
        except (KeyError, ValueError) as e:
            return self._send(400, {'error': 'bad_request', 'detail': repr(e)[:300]})
        except Exception as e:
            return self._send(500, {'error': 'internal', 'detail': scrub(repr(e))[:300]})

    def _enc(self, method, url, n=0):
        """The /api/local-enc/ endpoints (docs/API.md, "Encrypted PS5 saves"). EXPERIMENTAL. This computer only: every
        /api/local- path is (_local_only)."""
        path, q = url.path, parse_qs(url.query)
        try:
            if method == 'POST' and path == '/api/local-enc/inspect':    # an image or a zip: kept, and what it holds
                return self._send(200, enc_store((q.get('name') or [''])[0], self._octets(n, limit=encsave.MAX_UPLOAD)))
            if method == 'POST' and path == '/api/local-enc/open':       # decrypt one image and open it (a job)
                body = self._json_body(n)
                return self._send(200, {'job': enc_open_start(body.get('id'), body.get('name'))})
            if method == 'POST' and path == '/api/local-enc/export':     # encrypt the edited save again (a job)
                return self._send(200, {'job': enc_export_start(self._json_body(n))})
            if method == 'GET' and path == '/api/local-enc/download':    # the last export, under the image's own name
                data, name = enc_download((q.get('selectionId') or [''])[0])
                return self._send(200, raw=data, ctype='application/octet-stream',
                                  headers={'Content-Disposition': content_disposition(name)})
            return self._send(404, {'error': 'not_found'})
        except xboxsave.XboxSaveError as e:
            return self._send(409, {'error': e.code, 'detail': e.detail})
        except Fail as e:
            return self._send(409, {'error': e.code, 'detail': str(e.detail)})
        except (KeyError, ValueError) as e:
            return self._send(400, {'error': 'bad_request', 'detail': repr(e)[:300]})
        except Exception as e:
            return self._send(500, {'error': 'internal', 'detail': scrub(repr(e))[:300]})

    def _jb(self, method, url, n=0):
        """Vice Custom JB: /api/jb-ps5/* endpoints for direct-LAN jailbroken PS5 transfers. Loopback only."""
        path, q = url.path, parse_qs(url.query)
        try:
            if method == 'GET' and path == '/api/jb-ps5/saves':
                return self._send(200, jb_list_saves((q.get('host') or [None])[0], (q.get('port') or [None])[0]))
            if method == 'GET' and path == '/api/jb-ps5/download':
                data, name = jb_download((q.get('selectionId') or [''])[0])
                return self._send(200, raw=data, ctype='application/zip',
                                  headers={'Content-Disposition': content_disposition(name)})
            if method == 'GET' and path == '/api/jb-ps5/elf':
                p = jb_elf_path()
                if not p.is_file():
                    raise Fail('jb_elf_missing', str(p))
                return self._send(200, raw=p.read_bytes(), ctype='application/octet-stream',
                                  headers={'Content-Disposition': content_disposition(p.name)})
            if method == 'POST':
                body = self._json_body(n) if n > 0 else {}
                if path == '/api/jb-ps5/settings':
                    return self._send(200, jb_settings(body))
                if path == '/api/jb-ps5/discover':
                    return self._send(200, jb_discover(body))
                if path == '/api/jb-ps5/test':
                    return self._send(200, jb_test(body))
                if path == '/api/jb-ps5/deploy':
                    return self._send(200, jb_deploy(body))
                if path == '/api/jb-ps5/peek':
                    return self._send(200, jb_peek_saves(body))
                if path == '/api/jb-ps5/open-elf-folder':
                    p = jb_elf_path()
                    if not p.is_file():
                        raise Fail('jb_elf_missing', str(p))
                    open_folder_in_os(p.parent)
                    return self._send(200, {'ok': True, 'folder': str(p.parent)})
                if path == '/api/jb-ps5/open':
                    return self._send(200, {'job': jb_open_start(body)})
                if path == '/api/jb-ps5/export':
                    return self._send(200, {'job': jb_export_start(body)})
                if path == '/api/jb-ps5/push':
                    return self._send(200, {'job': jb_push_start(body)})
            return self._send(404, {'error': 'not_found'})
        except jbps5.JbPs5Error as e:
            return self._send(409, {'error': e.code, 'detail': e.detail})
        except xboxsave.XboxSaveError as e:
            return self._send(409, {'error': e.code, 'detail': e.detail})
        except Fail as e:
            return self._send(409, {'error': e.code, 'detail': str(e.detail)})
        except (KeyError, ValueError) as e:
            return self._send(400, {'error': 'bad_request', 'detail': repr(e)[:300]})
        except Exception as e:
            return self._send(500, {'error': 'internal', 'detail': scrub(repr(e))[:300]})

    def _local_only(self, token=True):
        REQUEST.loopback = False
        try:                                    # only clients from SAVEGARAGE_ALLOW networks
            client = ipaddress.ip_address(self.client_address[0])
        except ValueError:
            return False
        REQUEST.loopback = client.is_loopback
        path = urlsplit(self.path).path
        if not client.is_loopback and (path.startswith(('/api/local-', '/api/jb-ps5/', '/api/xbox-cloud/')) or path in
                ('/api/open-history', '/api/recover-slot', '/api/offline-backups', '/api/open-backup-slot')
                or (getattr(self, 'command', '') == 'POST' and path.startswith('/api/outfit-art'))   # writes to the data folder
                or (STATE.get('localEdit') and path.startswith('/api/'))):
            return False
        if not any(client in net for net in ALLOW_NETS):
            return False
        host = (self.headers.get('Host') or '').split(':')[0]
        if host not in OK_HOSTS:
            return False
        o = self.headers.get('Origin')
        if o and re.fullmatch(r'https?://(%s)(:\d+)?' % '|'.join(re.escape(h) for h in OK_HOSTS), o) is None:
            return False
        return not (token and TOKEN) or self._has_token()      # no desktop token set: nothing more to check

    def _has_token(self):
        """With SAVEGARAGE_TOKEN set: whether the request carries it, as the X-SaveGarage-Token header or the cookie."""
        if not TOKEN:
            return True
        got = self.headers.get('X-SaveGarage-Token')
        if got is None:
            for part in (self.headers.get('Cookie') or '').split(';'):
                name, _, value = part.strip().partition('=')
                if name == COOKIE:
                    got = value
                    break
        return got is not None and secrets.compare_digest(got.encode('utf-8', 'replace'), TOKEN.encode('ascii'))

    def _start_session(self, given):
        """GET /?sg_token=<token>: a desktop app opens the page with its token. Sets the session cookie and goes on to
        the page, so the token doesn't stay in the address bar."""
        if not self._local_only(token=False) or not secrets.compare_digest(given.encode('utf-8', 'replace'), TOKEN.encode('ascii')):
            return self._send(403, {'error': 'forbidden'})
        self.send_response(303)
        self.send_header('Location', '/')
        self.send_header('Set-Cookie', '%s=%s; Path=/; HttpOnly; SameSite=Strict' % (COOKIE, TOKEN))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', '0')
        self.end_headers()

    def _port(self):
        """The port this server listens on (PORT, or the one a test server was given)."""
        try:
            return self.server.server_port
        except AttributeError:
            return PORT

    def _models_cache_base(self):
        """Local address for cached 3D models, matching the Host header already validated against OK_HOSTS."""
        host = (self.headers.get('Host') or '').split(':')[0]
        return 'http://%s:%d%s' % (host, self._port(), assetcache.PREFIX) if host in OK_HOSTS else None

    def _models_cache(self, rel):
        """GET /assets3d-local/<file>: serve a 3D asset from disk cache or fetch it over HTTPS into DATA/assets3d-cache."""
        upstream = models3d.settings(CFG)['assetsBase']
        if not assetcache.enabled(CFG) or not upstream.startswith('https://'):
            return self._send(404, {'error': 'not_found'})
        got = assetcache.get(DATA / 'assets3d-cache', rel, upstream, proxy=G.proxy or '')
        if not got:
            return self._send(404, {'error': 'not_found'})
        return self._send(200, raw=got[0], ctype=got[1], headers={'Cache-Control': 'private, max-age=86400'})

    def do_GET(self):
        url = urlsplit(self.path)
        path = url.path
        if TOKEN and path == '/' and 'sg_token' in parse_qs(url.query):
            return self._start_session(parse_qs(url.query)['sg_token'][0])
        if not self._local_only():
            if TOKEN and not path.startswith('/api/') and self._local_only(token=False):
                return self._send(403, raw=CLOSED_PAGE, ctype='text/html; charset=utf-8')
            return self._send(403, {'error': 'forbidden'})
        LAST_SEEN['t'] = time.time()
        if path.startswith(('/api/xbox/', '/api/platform/', '/api/local-origin/')):
            return self._xbox('GET', url)
        if path.startswith('/api/local-enc/'):
            return self._enc('GET', url)
        if path.startswith('/api/jb-ps5/'):
            return self._jb('GET', url)
        if path == '/api/local-file':
            with LOCK:
                if (not STATE.get('localEdit') or parse_qs(url.query).get('selectionId') != [STATE['selectionId']]):
                    return self._send(409, {'error': 'selection_changed'})
                return self._send(200, raw=local_result(STATE['slots'][0]).read_bytes(), ctype='application/octet-stream')
        if path == '/api/slot-file':
            q = parse_qs(url.query)
            with LOCK:
                if not STATE.get('hasSession') and not STATE.get('session'):
                    return self._send(409, {'error': 'no_session'})
                if q.get('selectionId') and q.get('selectionId') != [STATE.get('selectionId')]:
                    return self._send(409, {'error': 'selection_changed'})
                req_slot = (q.get('slot') or [''])[0]
                if req_slot:
                    sl = slot_by_file(req_slot) or next((s for s in STATE.get('slots', []) if s.get('inner') == req_slot), None)
                else:
                    sl = STATE['slots'][0] if STATE.get('slots') else None
                if sl is None:
                    return self._send(404, {'error': 'bad_slot'})
                raw = slot_latest_bytes(sl)
                name = sl['inner']
            return self._send(200, raw=raw, ctype='application/octet-stream',
                              headers={'Content-Disposition': content_disposition(name)})
        if path == '/api/recent-saves':
            return self._send(200, {'entries': recentsaves.list_entries(DATA),
                                    'downloadsDir': str(recentsaves.downloads_root())})
        if path == '/api/recent-saves/download':
            q = parse_qs(url.query)
            meta, fp = recentsaves.get_entry(DATA, (q.get('id') or [''])[0])
            if meta is None or fp is None:
                return self._send(404, {'error': 'bad_slot'})
            return self._send(200, raw=fp.read_bytes(), ctype='application/octet-stream',
                              headers={'Content-Disposition': content_disposition(meta['innerName'])})
        if path == '/api/transfer/standalone/download':
            q = parse_qs(url.query)
            tok = re.sub(r'[^A-Za-z0-9_-]', '', (q.get('token') or [''])[0])
            out_dir = DATA / 'transfer_out' / tok
            if not tok or not out_dir.is_dir():
                return self._send(404, {'error': 'bad_slot'})
            files = [p for p in out_dir.iterdir() if p.is_file()]
            if not files:
                return self._send(404, {'error': 'bad_slot'})
            return self._send(200, raw=files[0].read_bytes(), ctype='application/octet-stream',
                              headers={'Content-Disposition': content_disposition(files[0].name)})
        if path == '/api/cloud/download':
            import vccloud
            q = parse_qs(url.query)
            bid = (q.get('id') or [''])[0]
            totp = (q.get('totp') or [''])[0]
            try:
                raw_zip = vccloud.download_zip_bytes(DATA, bid, version=VERSION, totp_code=totp)
                return self._send(200, raw=raw_zip, ctype='application/zip',
                                  headers={'Content-Disposition': content_disposition(f'ViceCustom-Cloud-{bid[:8]}.zip')})
            except vccloud.CloudError as e:
                return self._send(e.status or 502, {'error': e.code, 'message': str(e)})
        if path == '/api/cloud/status':
            import vccloud
            backups_map = offline_backups()
            local_list = []
            for key in sorted(backups_map, key=lambda k: (k.split('/')[1], k), reverse=True):
                folder = backups_map[key]
                slot_cnt = len(backup_saves(folder))
                local_list.append({'id': key, 'label': f'PS5 Download ({key})', 'slots': slot_cnt})
            recent_list = []
            for e in (recentsaves.list_entries(DATA) or [])[:20]:
                mission = e.get('mission') or ''
                lbl = f"{e.get('slotLabel') or e.get('innerName') or 'Save'}" + (f" — {mission}" if mission else '')
                recent_list.append({
                    'id': e.get('id', ''),
                    'label': lbl,
                    'innerName': e.get('innerName', ''),
                    'actionLabel': e.get('actionLabel', 'Saved copy'),
                    'size': e.get('size', 0),
                    'timestamp': e.get('timestamp', 0),
                })
            vault_key = vccloud.get_vault_key(DATA)
            try:
                res = vccloud.list_backups(DATA, version=VERSION)
                return self._send(200, {
                    'ok': True, 'vault_key': vault_key, 'local': local_list, 'recent': recent_list,
                    'backups': res.get('backups', []), 'total_bytes': res.get('total_bytes', 0),
                    'totp_enabled': bool(res.get('totp_enabled', False)),
                })
            except vccloud.CloudError as e:
                return self._send(200, {
                    'ok': False, 'vault_key': vault_key, 'local': local_list, 'recent': recent_list,
                    'backups': [], 'total_bytes': 0, 'cloud_error': str(e),
                })
        if path == '/api/offline-backups':
            backups = offline_backups()
            query = parse_qs(url.query)
            if 'backup' in query:
                session = _resolve_offline_session(query['backup'][0])
                if session is None:
                    return self._send(404, {'error': 'bad_slot'})
                saves = backup_saves(session)
                return self._send(200, {'slots': {name: s['title'] for name, s in saves.items()},
                                        'savedAt': {name: s['savedAt'] for name, s in saves.items()}})
            ordered = sorted(backups, key=lambda key: (key.split('/')[1], key), reverse=True)
            recoveries = [{'id': key + '/' + copy.name, 'date': key.split('/')[1], 'created': int(recovery_made(copy))}
                          for key in ordered for copy in recovery_copies(backups[key])]
            sent = [key.split('/')[1] for key in ordered if (backups[key] / 'uploaded').exists()]
            return self._send(200, {'backups': ordered, 'recoveries': recoveries, 'sent': sent})
        if path == '/api/drafts':                  # the unsaved edits kept for the saves open now (drafts.py)
            keys = [k for k in parse_qs(url.query).get('keys', [''])[0].split(',') if k][:64]
            mine = draft_keys()
            return self._send(200, {'drafts': draft_store().get([k for k in keys if k in mine])})
        if path == '/api/local-library':
            return self._send(200, {'files': local_edit_files()})
        if path == '/api/local-history':
            with LOCK:
                history = snapshot_history()
                recoveries = [{'id': recovery_key(copy), 'date': date, 'created': int(recovery_made(copy))}
                                  for date in sorted(history, reverse=True) for copy in recovery_copies(history[date])]
                return self._send(200, {'sessions': sorted(history, reverse=True), 'recoveries': recoveries,
                                            'sent': [k for k, p in history.items() if (p / 'uploaded').exists()]})
        if path == '/api/pending-decrypt':
            return self._send(200, {'pending': pending_decrypt_public()})
        if path == '/api/firewall':                    # Windows only: the inbound rules pairing needs, the network profile, third-party firewalls (read only)
            return self._send(200, winfirewall.status(PY))
        if path == '/api/garlic-queue':                # public GarlicSaves queue telemetry (cached 15s)
            force = parse_qs(url.query).get('force') == ['1']
            out = G.queue_stats(force=force)
            return self._send(200, out)
        if path == '/api/backend/settings':            # sanitized PS5 failover backend settings & chain (no secrets)
            return self._send(200, backend_state())
        if path == '/api/update/notes':                # the latest release's notes, as plain text, for the update prompt
            return self._send(200, UPDATER.notes())
        if path == '/api/state':
            LAST_SEEN['t'] = time.time()
            return self._send(200, public_state(polling=parse_qs(url.query).get('verifyBackup') != ['1']))
        if path == '/api/hex/files':                   # ImHex-style raw hex editor: list files & JSAV sections for a slot
            q = parse_qs(url.query)
            slot = slot_by_file((q.get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                import hexview
                sess = Path(STATE['session'])
                mod_dir = (sess / 'edited') if STATE.get('localEdit') else (sess / 'mod' / Path(slot['dir']).name)
                files = hexview.list_files(slot['dir'], mod_dir if mod_dir.is_dir() else None, slot['inner'])
                target = (q.get('target') or [slot['inner']])[0] or slot['inner']
                fp = hexview.resolve_file(slot['dir'], mod_dir if mod_dir.is_dir() else None, target)
                raw = fp.read_bytes()
                parsed = hexview.parse_regions(raw)
                return self._send(200, {
                    'files': files,
                    'target': target,
                    'size': len(raw),
                    'format': parsed['format'],
                    'version': parsed['version'],
                    'sections': parsed['sections'],
                    'regions': parsed['regions'],
                    'entropy': hexview.entropy_profile(raw),
                    'localEdit': bool(STATE.get('localEdit')),
                })
            except Exception as e:
                return self._send(400, {'error': 'bad_request', 'detail': repr(e)[:300]})
        if path == '/api/hex/slice':                   # ImHex-style raw hex slice (base64, max 64 KiB)
            q = parse_qs(url.query)
            slot = slot_by_file((q.get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                import hexview
                sess = Path(STATE['session'])
                mod_dir = (sess / 'edited') if STATE.get('localEdit') else (sess / 'mod' / Path(slot['dir']).name)
                target = (q.get('target') or [slot['inner']])[0] or slot['inner']
                off = int((q.get('offset') or ['0'])[0])
                ln = int((q.get('length') or ['4096'])[0])
                fp = hexview.resolve_file(slot['dir'], mod_dir if mod_dir.is_dir() else None, target)
                return self._send(200, hexview.read_slice(fp.read_bytes(), off, ln))
            except Exception as e:
                return self._send(400, {'error': 'bad_request', 'detail': repr(e)[:300]})
        if path == '/api/hex/download':                # Export raw decrypted file (for external ImHex or backup)
            q = parse_qs(url.query)
            slot = slot_by_file((q.get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                import hexview
                sess = Path(STATE['session'])
                mod_dir = (sess / 'edited') if STATE.get('localEdit') else (sess / 'mod' / Path(slot['dir']).name)
                target = (q.get('target') or [slot['inner']])[0] or slot['inner']
                fp = hexview.resolve_file(slot['dir'], mod_dir if mod_dir.is_dir() else None, target)
                data = fp.read_bytes()
                fname = re.sub(r'[^A-Za-z0-9._-]', '_', fp.name) or 'save.bin'
                self.send_response(200)
                self.send_header('Content-Type', 'application/octet-stream')
                self.send_header('Content-Disposition', f'attachment; filename="{fname}"')
                self.send_header('Content-Length', str(len(data)))
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                self.wfile.write(data)
                return
            except Exception as e:
                return self._send(400, {'error': 'bad_request', 'detail': repr(e)[:300]})
        if path == '/api/savedata':                     # browse any section of the save
            q = parse_qs(url.query)
            slot = slot_by_file((q.get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                import savebrowse
                b = slot_bytes(slot)
                if not q.get('section'):
                    return self._send(200, {'sections': savebrowse.sections(b)})
                p = json.loads((q.get('path') or ['[]'])[0])
                if not isinstance(p, list) or not all(isinstance(x, (str, int)) for x in p):
                    raise ValueError('bad path')
                offset = int((q.get('offset') or ['0'])[0])
                if offset < 0:                  # a slice from the end, not a page of members
                    raise ValueError('bad offset')
                return self._send(200, savebrowse.node(b, int(q['section'][0], 16), p, offset, 200))
            except Exception as e:
                return self._send(400, {'error': 'bad_request', 'detail': repr(e)[:300]})
        if path == '/api/world':                        # time of day, health and armour, the characters, levels, capacities, the map and the position (the Teleport tab, while savedit.TELEPORT is on)
            slot = slot_by_file((parse_qs(url.query).get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                import world, player, levels, growth, fog, discovery, teleport, radio, phonecontacts, charstate, worldstate, phonecustom, npcswap, newsapp, safehouse
                b = slot_bytes(slot)
                out = world.read(b)
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': repr(e)[:300]})
            out['errors'] = {}
            mods = (('player', player), ('levels', levels), ('growth', growth), ('fog', fog), ('discovery', discovery),
                    ('radio', radio), ('contacts', phonecontacts), ('news', newsapp), ('safehouse', safehouse),
                    ('charstate', charstate), ('worldstate', worldstate),
                    ('phone', phonecustom), ('npcswap', npcswap)) \
                + ((('teleport', teleport),) if savedit.TELEPORT else ())
            for key, mod in mods:   # each on its own: one that can't be read leaves the rest working
                try:
                    out[key] = mod.read(b)
                except Exception as e:
                    out[key], out['errors'][key] = None, repr(e)[:200]
            return self._send(200, out)
        if path == '/api/teleport/ground':              # where a marker on the Teleport tab's map puts the player (no save needed, nothing written)
            if not savedit.TELEPORT:
                return self._send(404, {'error': 'not_found'})
            q = parse_qs(url.query)
            try:
                import teleport
                x, y = (float((q.get(a) or [''])[0]) for a in ('x', 'y'))
                level = (q.get('level') or ['street'])[0]
                if level not in teleport.LEVELS:
                    raise ValueError(level)
                return self._send(200, dict(teleport.ground(x, y, level), problem=None))
            except ValueError:
                return self._send(400, {'error': 'bad_request'})
            except Exception as e:
                import featurelib
                if isinstance(e, featurelib.FeatureError):      # out_of_range, teleport_water, teleport_no_ground: said on the page
                    return self._send(200, {'problem': str(e)})
                return self._send(500, {'error': 'internal', 'detail': repr(e)[:300]})
        if path == '/api/completion':                   # the Completion tab: stunts and their counters
            slot = slot_by_file((parse_qs(url.query).get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                b = slot_bytes(slot)
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': repr(e)[:300]})
            # each part on its own: one a save can't show yet (an early save lacks some records) leaves the rest working
            out, errors = {}, {}
            for key, fn in completion_readers(b, out):
                try:
                    out[key] = fn()
                except Exception as e:
                    out[key], errors[key] = None, repr(e)[:200]
            out['errors'] = errors
            return self._send(200, out)
        if path == '/api/completion/reapply':           # done lines the same pick would still change (reapply.py)
            slot = slot_by_file((parse_qs(url.query).get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                import reapply
                return self._send(200, {'lines': cached(('reapply', slot['file']), lambda: reapply.check(slot_bytes(slot)))})
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': repr(e)[:300]})
        if path == '/api/trophies':                   # the Trophies tab: each story trophy's state and what can be set
            slot = slot_by_file((parse_qs(url.query).get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                import trophydata
                return self._send(200, trophydata.read(slot_bytes(slot)))
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': repr(e)[:300]})
        if path == '/api/items/catalog':               # every item the Wardrobe and gear section can add (static)
            try:
                return self._send(200, raw=item_catalog())
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': repr(e)[:300]})
        if path == '/api/garments':                    # the clothing catalogue (static, no save needed, nothing written)
            try:
                return self._send(200, raw=garment_catalog())
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': repr(e)[:300]})
        if path == '/api/garment-names':              # the garments' names in the page's language (static, display only)
            try:
                lang = (parse_qs(url.query).get('lang') or [''])[0]
                return self._send(200, raw=garment_names(lang if re.fullmatch(r'[a-zA-Z]{2}(?:-[A-Za-z]{2})?', lang) else 'en'))
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': repr(e)[:300]})
        if path == '/api/mymods/hq':                   # PR #329: Import 3D models (mmhq.py): status & what mm-hq holds
            import mmhq
            return self._send(200, mmhq.status(DATA if FROZEN else UI))
        if FROZEN and path.startswith('/mm-hq/'):
            rel = unquote(path[len('/mm-hq/'):])
            target = (DATA / 'mm-hq' / rel).resolve()
            root_hq = (DATA / 'mm-hq').resolve()
            if target.is_relative_to(root_hq) and target.is_file():
                ctype = mimetypes.guess_type(target.name)[0] or 'application/octet-stream'
                return self._send_bytes(200, target.read_bytes(), ctype)
            return self._send(404, {'error': 'not_found'})
        if path == '/api/models3d':                    # 3D: Vice Custom static assets + allowlisted GTA VI Explorer catalog
            return self._send(200, models3d.index(CFG, self._models_cache_base() if assetcache.enabled(CFG) else None))
        if path == '/api/assets3d/packs/manifest':  # Streamed Vice Custom Add-On Packs + optional local custom-packs/
            force = (parse_qs(url.query).get('force') or [''])[0] == '1'
            return self._send(200, packs3d.manifest(
                CFG,
                cache_root=DATA / 'packs-cache',
                custom_dir=DATA / 'custom-packs',
                proxy=G.proxy or '',
                force=force,
            ))
        if path.startswith('/api/assets3d/packs/file/'):  # Verified GLB from official Add-On Packs or local custom-packs/
            rel = unquote(path[len('/api/assets3d/packs/file/'):])
            pk_ver = (parse_qs(url.query).get('v') or [None])[0]
            raw_pk, ctype_pk = packs3d.pack_file_bytes(
                CFG, rel,
                cache_root=DATA / 'packs-cache',
                custom_dir=DATA / 'custom-packs',
                proxy=G.proxy or '',
                version=pk_ver,
            )
            if not raw_pk:
                return self._send(404, {'error': 'not_found'})
            return self._send(200, raw=raw_pk, ctype=ctype_pk,
                              headers={'X-Content-Type-Options': 'nosniff', 'Cache-Control': 'private, max-age=86400'})
        if path == '/api/studio/manifest':             # Vice Custom Studio scenes streamed from vicecustom.net/studio/ (cached)
            force = (parse_qs(url.query).get('force') or [''])[0] == '1'
            return self._send(200, studio.manifest(CFG, cache_root=DATA / 'studio-cache', proxy=G.proxy or '', force=force))
        if path == '/api/studio/vehicles':             # Cached vehicle 360 spin + stats index
            return self._send(200, cached(('studio_vehicles',), lambda: studio.vehicle_catalog(cache_root=DATA / 'studio-cache', proxy=G.proxy or '')))
        if path.startswith('/api/studio/scene/'):      # Streamed & cached Mod Shop / Boutique studio scene image
            rel = unquote(path[len('/api/studio/scene/'):])
            sc_ver = (parse_qs(url.query).get('v') or [None])[0]
            raw_sc, ctype_sc = studio.scene_bytes(CFG, rel, cache_root=DATA / 'studio-cache', proxy=G.proxy or '', version=sc_ver)
            if not raw_sc:
                return self._send(404, {'error': 'not_found'})
            return self._send(200, raw=raw_sc, ctype=ctype_sc,
                              headers={'X-Content-Type-Options': 'nosniff', 'Cache-Control': 'private, max-age=86400'})
        if path == '/api/studio/img':                  # Same-origin cached proxy for RGBA vehicle/spin/garment renders
            rel = (parse_qs(url.query).get('f') or [''])[0]
            raw_im, ctype_im = studio.render_image_bytes(rel, cache_root=DATA / 'studio-cache', proxy=G.proxy or '')
            if not raw_im:
                return self._send(404, {'error': 'not_found'})
            return self._send(200, raw=raw_im, ctype=ctype_im,
                              headers={'X-Content-Type-Options': 'nosniff', 'Cache-Control': 'private, max-age=604800'})
        if path.startswith(assetcache.PREFIX):         # local on-disk 3D models cache (config.json models3d.cache: true)
            return self._models_cache(unquote(path[len(assetcache.PREFIX):]))
        if path == '/api/models3d/file':               # one allowlisted GTA VI Explorer .glb fetched on demand and verified
            try:
                croot = (DATA / 'assets3d-cache') if assetcache.enabled(CFG) else None
                data = models3d.six_file(CFG, (parse_qs(url.query).get('f') or [''])[0], proxy=G.proxy or '', cache_root=croot)
            except models3d.Refused as e:
                code = {'models3d_off': 403, 'models3d_unknown': 404, 'models3d_too_large': 413, 'models3d_bad': 422}.get(e.code, 502)
                return self._send(code, {'error': e.code})
            return self._send(200, raw=data, ctype='model/gltf-binary',
                              headers={'X-Content-Type-Options': 'nosniff', 'Cache-Control': 'private, max-age=604800'})
        if path == '/api/models3d/meta':               # one allowlisted GTA VI Explorer JSON (garage lights / stock mask)
            try:
                croot = (DATA / 'assets3d-cache') if assetcache.enabled(CFG) else None
                data = models3d.six_meta(CFG, (parse_qs(url.query).get('f') or [''])[0], proxy=G.proxy or '', cache_root=croot)
            except models3d.Refused as e:
                code = {'models3d_off': 403, 'models3d_unknown': 404, 'models3d_too_large': 413, 'models3d_bad': 422}.get(e.code, 502)
                return self._send(code, {'error': e.code})
            return self._send(200, raw=data, ctype='application/json',
                              headers={'X-Content-Type-Options': 'nosniff', 'Cache-Control': 'private, max-age=604800'})
        if path == '/api/outfit-art':                  # local user-supplied outfit screenshots (read only, never cached)
            try:
                return self._send(200, outfit_art_manifest())
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': repr(e)[:300]})
        if path.startswith('/api/outfit-art/'):
            got = outfit_art_file(path[len('/api/outfit-art/'):])
            if not got:
                return self._send(404, {'error': 'not_found'})
            return self._send(200, raw=got[0], ctype=got[1], headers={'X-Content-Type-Options': 'nosniff'})
        if path == '/api/items':                       # what each character of this save has of the catalogue
            slot = slot_by_file((parse_qs(url.query).get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                return self._send(200, slot_items(slot))
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': repr(e)[:300]})
        if path == '/api/charlooks/hash':              # Custom hash checker & drawing-data version lookup (charlookshash.py, Boyley1996)
            q = parse_qs(url.query)
            try:
                import charlookshash
                who = (q.get('who') or [''])[0]
                part = (q.get('part') or [''])[0]
                text = (q.get('hash') or [''])[0]
                slot = (q.get('slot') or [''])[0] or None
                return self._send(200, charlookshash.check(who, part, text, slot))
            except Exception as e:
                code = str(e) if getattr(e, '__class__', None).__name__ == 'FeatureError' else 'bad_request'
                return self._send(400, {'error': code, 'detail': repr(e)[:200]})
        if path == '/api/charlooks/catalog':           # Browsable 44k+ draw-cached NPC/wardrobe catalog (charlookshash.py, Boyley1996)
            q = parse_qs(url.query)
            try:
                import charlookshash
                who = (q.get('who') or ['lucia'])[0]
                cat = (q.get('cat') or ['all'])[0]
                text = (q.get('q') or [''])[0]
                named = (q.get('named') or ['0'])[0] in ('1', 'true')
                multi = (q.get('multi') or ['0'])[0] in ('1', 'true')
                offset = int((q.get('offset') or ['0'])[0] or 0)
                limit = int((q.get('limit') or ['60'])[0] or 60)
                return self._send(200, charlookshash.catalog_query(who, cat, text, named, multi, offset, limit))
            except Exception as e:
                code = str(e) if getattr(e, '__class__', None).__name__ == 'FeatureError' else 'bad_request'
                return self._send(400, {'error': code, 'detail': repr(e)[:200]})
        if path == '/api/charlooks/presets':           # All generated Lucia (fr1) & Jason (mr1) NPC looks (charlooks.py)
            try:
                import charlooks
                return self._send(200, cached(('charlooks_presets',), charlooks.generated))
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': repr(e)[:300]})
        if path == '/api/charlooks/now':               # Current Lucia & Jason looks on disk after Save edits
            slot = slot_by_file((parse_qs(url.query).get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                return self._send(200, slot_looks_now(slot))
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': repr(e)[:300]})
        if path == '/api/item-code':                   # Look up any wardrobe/barber/NPC garment hash (itemcode.py)
            try:
                import itemcode
                return self._send(200, itemcode.lookup((parse_qs(url.query).get('code') or [''])[0][:160]))
            except Exception as e:
                code = str(e) if type(e).__name__ == 'FeatureError' else 'internal'
                return self._send(400 if code != 'internal' else 500, {'error': code, 'detail': repr(e)[:300]})
        if path == '/api/hash-lookup':                 # Offline hash & dictionary lookup (works with no save loaded)
            try:
                import hashlookup
                q = parse_qs(url.query)
                return self._send(200, hashlookup.search(
                    (q.get('q') or [''])[0][:120],
                    category=(q.get('category') or ['all'])[0][:40],
                    limit=int((q.get('limit') or ['60'])[0] or 60),
                ))
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': repr(e)[:300]})
        if path == '/api/slot-notes':                  # Custom save slot names & notes (slotnotes.py)
            try:
                import slotnotes
                return self._send(200, {'notes': slotnotes.read_key_file(DATA / 'slot_notes.json')})
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': repr(e)[:300]})
        if path == '/api/npcswap/catalog':             # verified GTA VI ped catalog for NPC Swap (static, no save needed)
            try:
                import npcswap
                return self._send(200, cached(('npcswap_catalog',), npcswap.catalog))
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': repr(e)[:300]})
        if path == '/api/npcswap/resolve':             # resolve a ped name or 8-hex hash live (no save needed)
            q = (parse_qs(url.query).get('q') or [''])[0]
            try:
                import featurelib, npcswap
                return self._send(200, {'ok': True, 'ped': npcswap.resolve(q)})
            except Exception as e:
                import featurelib
                if isinstance(e, featurelib.FeatureError):
                    return self._send(200, {'ok': False, 'error': str(e)})
                return self._send(500, {'error': 'internal', 'detail': repr(e)[:300]})
        if path == '/api/modded-looks':               # Saved outfits' Tryhard and modded looks (moddedlooks.py): no save read
            try:
                import moddedlooks
                return self._send(200, moddedlooks.read())
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': repr(e)[:300]})
        if path in ('/api/outfit-editor', '/api/outfit-editor/export'):   # the outfit editor's data, or one slot as JSON
            q = parse_qs(url.query)
            slot = slot_by_file((q.get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                import outfiteditor
                if path == '/api/outfit-editor':          # read once a save (the page asks again after each save and undo)
                    return self._send(200, cached(('outfitEditor', slot['file']), lambda: outfiteditor.read(slot_bytes(slot))))
                return self._send(200, outfiteditor.export(slot_bytes(slot), (q.get('who') or [''])[0], (q.get('slot') or [''])[0]))
            except Exception as e:
                code = str(e) if type(e).__name__ == 'FeatureError' else 'internal'
                return self._send(400 if code != 'internal' else 500, {'error': code, 'detail': repr(e)[:300]})
        if path == '/api/story-hair':                  # Lucia's story hairstyle now, and with ?style= what a swap would change (storyhair.py)
            q = parse_qs(url.query)
            slot = slot_by_file((q.get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                import storyhair
                import featurelib as _fl
                out = storyhair.read(slot_bytes(slot))
                style = (q.get('style') or [''])[0]
                if style:                                 # nothing is written
                    try:
                        out['preview'] = storyhair.preview(slot_bytes(slot), {'lucia': {'style': style, 'colour': (q.get('colour') or ['keep'])[0]}})
                    except _fl.FeatureError as e:
                        out['refused'] = str(e)
                return self._send(200, out)
            except Exception as e:
                code = str(e) if type(e).__name__ == 'FeatureError' else 'internal'
                return self._send(400 if code != 'internal' else 500, {'error': code, 'detail': repr(e)[:300]})
        if path == '/api/equip':                       # look an item hash up for one character, and preview equipping it (equip.py)
            q = parse_qs(url.query)
            slot = slot_by_file((q.get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                import equip
                import featurelib as _fl
                who, h = (q.get('who') or [''])[0], (q.get('hash') or [''])[0]
                out = {'item': cached(('equip', slot['file'], who, h), lambda: equip.inspect(slot_bytes(slot), who, h))}
                mode = (q.get('mode') or [''])[0]
                if mode in ('equip', 'unequip'):          # what applying it would do (nothing is written)
                    edit = {who: {mode: [h], 'addIfMissing': (q.get('add') or [''])[0] == '1',
                                  'acknowledgeUnverified': (q.get('ack') or [''])[0] == '1'}}
                    if mode == 'unequip' and (q.get('kept') or [''])[0] == '1':
                        edit[who]['takeOffKept'] = True      # the Outfit editor's "Take off" (an unequip only, equip.py)
                    try:
                        out['preview'] = equip.preview(slot_bytes(slot), edit)
                    except _fl.FeatureError as e:
                        out['refused'] = str(e)
                return self._send(200, out)
            except Exception as e:
                code = str(e) if type(e).__name__ == 'FeatureError' else 'internal'
                return self._send(400 if code != 'internal' else 500, {'error': code, 'detail': repr(e)[:300]})
        if path == '/api/garage/mods':                 # the Garage mod editor's slots and options for some models (static data)
            try:
                import garage
                models = [x for v in parse_qs(url.query).get('model') or [] for x in v.split(',') if x][:400]
                return self._send(200, garage.mod_catalogue(models))
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': repr(e)[:300]})
        if path == '/api/garage/liveries':             # every livery of every model, for the Wraps section (static data)
            try:
                import garage
                return self._send(200, garage.livery_catalogue())
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': repr(e)[:300]})
        if path == '/api/wardrobe/vc-catalog':         # Vice Custom Clothing & Looks summary + CDN base (Phase 2)
            try:
                import vcwardrobe
                return self._send(200, vcwardrobe.catalog_summary())
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': repr(e)[:300]})
        if path == '/api/wardrobe/vc-section':         # Vice Custom Clothing & Looks static JSON section
            try:
                import vcwardrobe
                name = (parse_qs(url.query).get('name') or [''])[0]
                data = vcwardrobe.section_data(name)
                if data is None:
                    return self._send(404, {'error': 'not_found'})
                return self._send(200, data)
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': repr(e)[:300]})
        if path == '/api/wardrobe/vc-clothes':         # Searchable NPC clothes catalog with all colour states
            try:
                import vcwardrobe
                q = parse_qs(url.query)
                body = (q.get('body') or [''])[0] or None
                slot = (q.get('slot') or [''])[0] or None
                search = (q.get('q') or [''])[0] or None
                offset = int((q.get('offset') or ['0'])[0] or 0)
                limit = int((q.get('limit') or ['200'])[0] or 200)
                return self._send(200, vcwardrobe.clothes(body=body, slot=slot, q=search, offset=offset, limit=limit))
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': repr(e)[:300]})
        if path == '/api/wardrobe/vc-wearing':         # Live equipped kits, body-kits, and tattoos for open save
            try:
                import vcwardrobe
                slot_name = (parse_qs(url.query).get('slot') or [''])[0]
                s = slot_by_file(slot_name) if slot_name else None
                if not s:
                    return self._send(404, {'error': 'not_found'})
                return self._send(200, vcwardrobe.wearing(slot_latest_bytes(s)))
            except Exception as e:
                code = str(e) if type(e).__name__ == 'FeatureError' else 'internal'
                return self._send(400 if code != 'internal' else 500, {'error': code, 'detail': repr(e)[:300]})
        if path == '/api/garage/partswap':             # the Mod shop's parts from other cars for a model (static data;
            try:                                       # garage.py PARTS FROM OTHER CARS, EXPERIMENTAL)
                import garage
                q = parse_qs(url.query)
                model, donor = (q.get('model') or [''])[0], (q.get('donor') or [None])[0]
                return self._send(200, garage.partswap_catalogue(model, donor))
            except Exception as e:
                code = str(e) if type(e).__name__ == 'FeatureError' else 'internal'
                return self._send(400 if code != 'internal' else 500, {'error': code, 'detail': repr(e)[:300]})
        if path == '/api/showcase/me':
            return self._send(200, showcase.creator_public(CFG))
        if path == '/api/showcase/browse':
            q = parse_qs(url.query)
            params = {k: (q.get(k) or [''])[0] for k in ('kind', 'character', 'q', 'creator', 'sort', 'page', 'limit')}
            return self._send(200, showcase.browse(CFG, params))
        if path == '/api/showcase/lookup':
            q = parse_qs(url.query)
            code = (q.get('code') or [''])[0]
            cnt = (q.get('count') or [''])[0] in ('1', 'true', 'yes')
            return self._send(200, showcase.lookup(CFG, code, count_download=cnt))
        if path == '/api/wardrobe-check':              # an earlier clothing edit missing from this download (wardrobecheck.py)
            try:
                return self._send(200, wardrobe_check())
            except Fail as e:
                return self._send(404, {'error': e.code})
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': repr(e)[:300]})
        if path == '/api/cloud-check':                 # Check my saves for cloud problems (cloudcheck.py): nothing is changed
            try:
                return self._send(200, cloud_check())
            except Fail as e:
                return self._send(404, {'error': e.code})
        if path == '/api/garage':                      # the Garage section: vehicles, spots, properties, the model catalogue
            slot = slot_by_file((parse_qs(url.query).get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                return self._send(200, raw=slot_garage(slot))
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': repr(e)[:300]})
        if path in ('/api/slot', '/api/stats'):       # detail data for the editor
            slot = slot_by_file((parse_qs(url.query).get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                if path == '/api/slot':
                    return self._send(200, slot_detail(slot))
                return self._send(200, raw=slot_stats(slot))
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': repr(e)[:300]})
        base, rel = UI, path.lstrip('/')
        f = (base / (rel or 'index.html')).resolve()
        if base.resolve() not in f.parents or not f.is_file():
            return self._send(404, {'error': 'not_found'})
        data = f.read_bytes()
        # version the script and stylesheet URLs so an update is never served from a stale browser cache. This covers a
        # page that loads; a page left open across Restart now reloads itself when /api/state reports another version
        # (ui/app.js, onState, issue #84), and reads the version it is from out of app.js's own ?v=.
        if f.name == 'index.html':
            data = re.sub(rb'(src|href)="([^"?]+\.(?:js|css))"',
                          rb'\1="\2?v=' + VERSION.encode() + rb'"', data)
        headers = {'X-Content-Type-Options': 'nosniff'}
        if f.suffix == '.html':                          # engine/models3d.py: the page's one policy (Teleport map, View in 3D)
            headers.update({'Content-Security-Policy': models3d.page_csp(data, CFG), 'Referrer-Policy': 'no-referrer'})
        ctype = STATIC_TYPES.get(f.suffix.lower()) or mimetypes.guess_type(str(f))[0] or 'application/octet-stream'
        self._send(200, raw=data, ctype=ctype + ('; charset=utf-8' if f.suffix in ('.html', '.js', '.mjs', '.css') else ''), headers=headers)

    def do_POST(self):
        if not self._local_only():
            return self._send(403, {'error': 'forbidden'})
        LAST_SEEN['t'] = time.time()
        try:
            n = int(self.headers.get('Content-Length') or 0)
            if urlsplit(self.path).path.startswith('/api/xbox-cloud/'):
                if urlsplit(self.path).path == '/api/xbox-cloud/prepared':
                    raw = self._octets(n, limit=xboxsave.MAX_FILE)
                    container = parse_qs(urlsplit(self.path).query).get('container', [''])[0]
                    return self._send(200, xbox_cloud().dispatch('prepared', {'container': container, 'data': raw}))
                if not 0 <= n <= 131072:
                    raise Fail('bad_request')
                action = urlsplit(self.path).path[len('/api/xbox-cloud/'):]
                if not re.fullmatch(r'[a-z]{2,12}', action):
                    raise Fail('bad_request')
                return self._send(200, xbox_cloud().dispatch(action, self._json_body(n)))
            if urlsplit(self.path).path.startswith(('/api/xbox/', '/api/platform/', '/api/local-origin/')):
                return self._xbox('POST', urlsplit(self.path), n)
            if urlsplit(self.path).path.startswith('/api/local-enc/'):
                return self._enc('POST', urlsplit(self.path), n)
            if urlsplit(self.path).path.startswith('/api/jb-ps5/'):
                return self._jb('POST', urlsplit(self.path), n)
            if urlsplit(self.path).path == '/api/outfit-art':     # a screenshot the user picked, kept in <DATA>/outfit-art/
                if self.headers.get_content_type() != 'application/octet-stream' or not 0 < n <= OUTFIT_ART_MAX:
                    raise Fail('bad_request')
                data = self.rfile.read(n)
                if len(data) != n:
                    raise Fail('bad_request')
                key = parse_qs(urlsplit(self.path).query).get('key', [''])[0]
                return self._send(200, outfit_art_save(key, data))
            if urlsplit(self.path).path == '/api/local-open':
                if self.headers.get_content_type() != 'application/octet-stream' or not 0 < n <= MAX_RECOVERY:
                    raise Fail('invalid_recovery_file')
                data = self.rfile.read(n)
                if len(data) != n:
                    raise Fail('invalid_recovery_file')
                open_decrypted(parse_qs(urlsplit(self.path).query).get('name', [''])[0], data)
                return self._send(200, public_state())
            if urlsplit(self.path).path == '/api/recover-slot':
                if STATE.get('localEdit'):
                    raise Fail('selection_changed')
                if not has_crypto_backend():
                    raise Fail('not_signed_in')
                if self.headers.get_content_type() != 'application/octet-stream' or not 0 < n <= MAX_RECOVERY:
                    raise Fail('invalid_recovery_file')
                query = parse_qs(urlsplit(self.path).query)
                name = query.get('file', [''])[0]
                selection = query.get('selectionId', [''])[0]
                if not selection or selection != STATE.get('selectionId'):
                    raise Fail('selection_changed')
                if not slot_by_file(name):
                    raise Fail('bad_slot')
                source_name = query.get('source', [''])[0]
                if not re.fullmatch(r'SARC[0-9]{4}|memory\.dat', source_name):
                    raise Fail('invalid_recovery_file')
                cross_type = (source_name == 'memory.dat') != (inner_name(name) == 'memory.dat')
                if cross_type and query.get('confirmTypeChange') != ['1']:
                    raise Fail('invalid_recovery_file')
                data = self.rfile.read(n)
                if len(data) != n:
                    raise Fail('invalid_recovery_file')
                return self._send(200, {'job': start_job('recover', lambda: job_recover(name, selection, data))})
            if urlsplit(self.path).path == '/api/drafts' and n > 2 * drafts.MAX_DRAFT:
                left = n if n <= 64 * drafts.MAX_DRAFT else 0      # read and dropped, so the answer reaches the page
                while left > 0:
                    got = self.rfile.read(min(left, 1 << 16))
                    if not got:
                        break
                    left -= len(got)
                raise Fail('draft_too_big')
            body = json.loads(self.rfile.read(n) or b'{}') if n else {}
            path = self.path.split('?')[0]
            if path in ('/api/mymods/hq/ls', '/api/mymods/hq/import'):   # PR #329: Import 3D models (mmhq.py), loopback only
                import mmhq
                if not ipaddress.ip_address(self.client_address[0]).is_loopback:
                    raise Fail('forbidden')
                folder = body.get('path') if isinstance(body, dict) else ''
                try:
                    return self._send(200, mmhq.ls(str(folder or '')) if path.endswith('/ls') else mmhq.start(folder, DATA if FROZEN else UI))
                except mmhq.ImportError_ as e:
                    raise Fail(str(e))
            if path == '/api/drafts':                  # one save's unsaved edits kept ({key, draft}), or dropped (draft null)
                if not isinstance(body, dict) or body.get('key') not in draft_keys():
                    raise Fail('bad_slot')       # only a save open now: a draft never lands on another save
                try:
                    if body.get('draft') is None:
                        draft_store().drop(body['key'])
                    else:
                        draft_store().put(body['key'], body.get('file'), body['draft'], body.get('count'), body.get('stunts'))
                except drafts.DraftError as e:
                    raise Fail('draft_too_big' if 'big' in str(e) else 'bad_request', str(e))
                except OSError as e:             # the data folder can't be written: the page keeps its own copy
                    raise Fail('draft_not_kept', repr(e))
                return self._send(200, {'ok': True})
            if path == '/api/outfit-art/remove':
                if not isinstance(body, dict):
                    raise Fail('bad_request')
                return self._send(200, outfit_art_remove(body.get('key')))
            if path == '/api/open-backup-slot':
                backup = body.get('backup')
                session = _resolve_offline_session(backup)
                name = body.get('name')
                saves = backup_saves(session) if session is not None else {}
                if not isinstance(name, str) or name not in saves:
                    raise Fail('bad_slot')
                folder = 'sdimg_sce_sdmemory' if name == 'memory.dat' else 'sdimg_SAVEDATA' + name
                with (session / 'dec' / folder / name).open('rb') as source:
                    data = source.read(MAX_RECOVERY + 1)
                title = saves[name]['title']
                open_decrypted(name, data, title, platform_from_backup(session / 'dec' / folder, name, data, title),
                               saved_at=saves[name]['savedAt'])
                return self._send(200, public_state())
            if path == '/api/local-reopen':
                entry = next((e for e in local_edit_files() if e['id'] == body.get('id')), None)
                if not entry:
                    raise Fail('bad_slot')
                saved = DATA / 'decrypted-edits' / entry['id'] / 'edited' / entry['name']
                if not 0 < saved.stat().st_size <= MAX_RECOVERY:
                    raise Fail('invalid_recovery_file')
                kept = platform_reload(DATA / 'decrypted-edits' / entry['id'])
                enc = DATA / 'decrypted-edits' / entry['id'] / ENC_DIR       # opened from an encrypted image: still exportable
                open_decrypted(entry['name'], saved.read_bytes(), (kept or {}).get('info', {}).get('title') or enc_title(enc) or '',
                               kept, saved_at=entry['savedAt'], encrypted=enc if entry['encrypted'] else None)
                return self._send(200, public_state())
            if path == '/api/stash-edits':
                return self._send(200, stash_edits())
            if path == '/api/open-history':
                name = body.get('session')
                with LOCK:
                    if JOB['status'] == 'running' or STATE.get('localEdit'):
                        raise Fail('busy')
                    if not STATE.get('console'):
                        raise Fail('no_console')
                    if not isinstance(name, str) or not re.fullmatch(r'[0-9]{8}-[0-9]{6}(?:/[0-9a-f]{24})?', name):
                        raise Fail('bad_slot')
                    if not restore_session(selected_session=name):
                        raise Fail('incomplete_backup')
                    JOB.update(id=JOB['id'] + 1, kind=None, stage=None, status='idle', progress=None,
                               error=None, hint=None, log=[], needPower=False, accounts=None, wait=None)
                    CACHE.clear()
                return self._send(200, public_state())
            if path == '/api/local-close':
                close_decrypted(body.get('selectionId'))
                return self._send(200, public_state())
            if path == '/api/local-delete':
                delete_local_item(body.get('kind'), body.get('id'))
                return self._send(200, {'ok': True, 'state': public_state()})
            if path == '/api/recent-saves/save':
                with LOCK:
                    if not STATE.get('session') or not STATE.get('slots'):
                        raise Fail('no_session')
                    slot_arg = body.get('slot') if isinstance(body, dict) else None
                    if slot_arg:
                        sl = slot_by_file(slot_arg) or next((s for s in STATE.get('slots', []) if s.get('inner') == slot_arg), None)
                    else:
                        sl = STATE['slots'][0]
                    if sl is None:
                        raise Fail('bad_slot')
                entry = record_recent_slot(sl, action='saved_copy', mirror_downloads=True)
                if entry is None:
                    raise Fail('internal', 'Could not save copy to Recent Saves')
                return self._send(200, {'entry': entry, 'count': len(recentsaves.list_entries(DATA)),
                                        'downloadsDir': str(recentsaves.downloads_root())})
            if path == '/api/recent-saves/reopen':
                reopen_recent_entry(body.get('id') if isinstance(body, dict) else None)
                return self._send(200, public_state())
            if path == '/api/recent-saves/open-folder':
                eid = body.get('id') if isinstance(body, dict) else None
                if eid:
                    meta, fp = recentsaves.get_entry(DATA, eid)
                    if meta is None or fp is None:
                        raise Fail('bad_slot')
                    dl_p = Path(meta['downloadsPath']) if meta.get('downloadsPath') else None
                    open_folder_in_os(dl_p if (dl_p and dl_p.exists()) else fp)
                else:
                    dl = recentsaves.downloads_root()
                    dl.mkdir(parents=True, exist_ok=True)
                    open_folder_in_os(dl)
                return self._send(200, {'ok': True})
            if path == '/api/recent-saves/delete':
                ok = recentsaves.delete_entry(DATA, body.get('id') if isinstance(body, dict) else None)
                if not ok:
                    raise Fail('bad_slot')
                return self._send(200, {'ok': True, 'count': len(recentsaves.list_entries(DATA))})
            if path == '/api/showcase/profile':
                if not isinstance(body, dict):
                    raise Fail('bad_request')
                return self._send(200, showcase.update_profile(CFG, save_config, body.get('display_name', ''), body.get('bio', '')))
            if path == '/api/showcase/publish':
                if not isinstance(body, dict):
                    raise Fail('bad_request')
                return self._send(200, showcase.publish(CFG, save_config, body))
            if path == '/api/showcase/like':
                if not isinstance(body, dict):
                    raise Fail('bad_request')
                return self._send(200, showcase.like(CFG, body.get('code', '')))
            if path == '/api/showcase/report':
                if not isinstance(body, dict):
                    raise Fail('bad_request')
                return self._send(200, showcase.report(CFG, body.get('code', ''), body.get('reason', '')))
            if path == '/api/showcase/delete':
                if not isinstance(body, dict):
                    raise Fail('bad_request')
                return self._send(200, showcase.delete_share(CFG, body.get('code', '')))
            if path == '/api/firewall/allow':          # Windows only, on the player's click: add the two rules elevated (UAC prompt)
                if not winfirewall.supported():
                    raise Fail('not_supported')
                body = body if isinstance(body, dict) else {}
                public = body.get('public') is True                # the rules for Public networks too: only when the player chose it
                return self._send(200, winfirewall.allow(DATA, PY, public=public, private=not public or body.get('private') is not False))
            if path == '/api/firewall/disable':        # Windows only, on the player's click: turn off the block rules it was shown (UAC prompt)
                if not winfirewall.supported():
                    raise Fail('not_supported')
                ids = body.get('ids') if isinstance(body, dict) else None
                if not isinstance(ids, list) or not ids or len(ids) > 64 or not all(isinstance(i, str) and 0 < len(i) <= 1024 for i in ids):
                    raise Fail('bad_request')
                return self._send(200, winfirewall.disable_blocks(ids, PY))
            if STATE.get('localEdit'):
                xbox_multi = STATE.get('xboxCloudSession') and path in ('/api/patch-many', '/api/copy-edits')
                if path not in ('/api/patch', '/api/preview', '/api/stunt-edits', '/api/cancel', '/api/quit', '/api/network',
                                '/api/restore', '/api/update/check', '/api/update/settings', '/api/update/restart', '/api/update/install',
                                '/api/streamer/settings',
                                '/api/outfit-editor/check', '/api/outfit-editor/import', '/api/garage/share',
                                '/api/garage/import',
                                '/api/hex/search', '/api/hex/patch',
                                '/api/transfer/inspect', '/api/transfer/apply',
                                '/api/transfer/read-sfo', '/api/transfer/standalone',
                                '/api/cloud/vault', '/api/cloud/upload', '/api/cloud/upload-raw', '/api/cloud/restore', '/api/cloud/delete', '/api/cloud/totp', '/api/cloud/recover') and not xbox_multi:
                    raise Fail('selection_changed')
                if (xbox_multi or path in ('/api/patch', '/api/restore')) and body.get('selectionId') != STATE['selectionId']:
                    raise Fail('selection_changed')
                if path == '/api/restore':
                    with LOCK:
                        if JOB['status'] == 'running':
                            raise Fail('busy')
                        sl = slot_by_file(body.get('slot')) if STATE.get('xboxCloudSession') else STATE['slots'][0]
                        if sl is None:
                            raise Fail('bad_slot')
                        (Path(STATE['session']) / 'edited' / sl['inner']).unlink(missing_ok=True)
                        sl.update(modified=False, applied=None, changes=[])
                        enc_refresh()
                        jb_refresh()
                    xbox_sync()                 # an Xbox cloud save: the download gets back the save it opened with
                    return self._send(200, public_state())
            elif path in ('/api/patch', '/api/restore') and body.get('selectionId') and body['selectionId'] != STATE.get('selectionId'):
                raise Fail('selection_changed')         # a page that shows another download (a save's file names repeat)
            if path.startswith('/api/local-savemgr/'):
                return self._send(200, save_mgr_action(path.rsplit('/', 1)[1], body))
            if path == '/api/discover':
                cons = discover()
                return self._send(200, {'consoles': cons})
            if path == '/api/console':
                c = picked_host(body['host'])
                if not c:
                    raise Fail('console_not_found')
                _select_console(c)
                return self._send(200, public_state())
            if path == '/api/console/last':            # the PS5 used last (last_console.json), for Send to PS5 (#87)
                try:
                    host = json.loads((DATA / 'last_console.json').read_text('utf-8')).get('host')
                except (OSError, ValueError, AttributeError):
                    host = None
                c = probe_host(host) if isinstance(host, str) and host else None
                if not c:
                    return self._send(200, {'found': False})
                _select_console(c)
                return self._send(200, {'found': True, 'state': public_state()})
            if path == '/api/network':
                ok = backend_reachable()
                with LOCK:
                    STATE['network'] = {'ok': ok, 'proxy': bool(G.proxy)}
                return self._send(200, STATE['network'])
            if path == '/api/cancel':
                CANCEL.set(); kill_proc()
                return self._send(200, {'ok': True})
            if path == '/api/quit':
                if JOB['status'] == 'running' and JOB['stage'] in ('console_connected', 'transferring', 'waiting_receipts'):
                    raise Fail('busy')
                self._send(200, {'ok': True})
                threading.Thread(target=lambda: (time.sleep(0.3), kill_proc(), cleanup_session_pairings(), os._exit(0)), daemon=True).start()
                return
            if path == '/api/pair/settings':           # {"remember": false} keeps pairings for this session only
                set_remember_pairing(body.get('remember'))
                return self._send(200, public_state())
            if path == '/api/backup/settings':         # legacy toggle kept as no-op (shared Priority Relay retired)
                if not isinstance(body.get('on'), bool):
                    return self._send(400, {'error': 'bad_request'})
                return self._send(200, backup_state())
            if path == '/api/backend/settings':        # configure primary & failback PS5 backends (hot-reloaded)
                return self._send(200, set_backend_settings(body))
            if path == '/api/backend/garlic-key':      # set or remove user's optional GarlicSaves Priority Donor API key
                return self._send(200, set_garlic_api_key(body.get('key'), body.get('label') or ''))
            if path == '/api/backend/garlic-mode':     # switch active GarlicSaves tier between saved Free ('oauth') and Priority ('apikey')
                return self._send(200, set_garlic_mode(body.get('mode')))
            if path == '/api/backend/test':            # live probe of GarlicSaves, Local PS5 Worker, or Secondary server
                return self._send(200, backends.test_backend(body.get('kind'), body, CFG, G, codec_keys_ok=_codec_keys() is not None))
            if path == '/api/streamer/settings':       # {"on": bool, "blurNude": bool, "blurIp": bool}
                return self._send(200, set_streamer_mode(body))
            if path == '/api/update/check':            # check GitHub for a new version now
                UPDATER.check_now()
                return self._send(200, update_state())
            if path == '/api/update/settings':         # {"auto": false} turns automatic updates off; {"skip": "x.y.z" | null}
                auto, skip = body.get('auto'), body.get('skip')
                if 'auto' not in body and 'skip' not in body:
                    raise ValueError('auto or skip must be given')
                if 'auto' in body and not isinstance(auto, bool):
                    raise ValueError('auto must be true or false')
                if 'skip' in body and skip is not None and not updater.parse_version(skip):
                    raise ValueError('skip must be a version or null')
                if 'auto' in body:
                    save_config(autoUpdate=auto)
                    UPDATER.set_auto(auto)
                if 'skip' in body:
                    if skip:
                        save_config(skipVersion=skip)
                    else:
                        save_config(remove=('skipVersion',))
                    UPDATER.set_skip(skip)
                return self._send(200, update_state())
            if path == '/api/update/install':          # the update prompt's Update and restart: get the latest version ready
                why = UPDATER.install_now()
                if why:
                    raise Fail(why)
                return self._send(200, update_state())
            if path == '/api/update/restart':          # start again, so the staged update installs
                with LOCK:
                    if JOB['status'] == 'running' or RESTART.is_set():
                        raise Fail('busy')
                    if not UPDATER.ready() or not SRV['s']:
                        raise Fail('no_update')
                    RESTART.set()
                self._send(200, {'ok': True})
                threading.Thread(target=lambda: (time.sleep(0.3), SRV['s'].shutdown()), daemon=True).start()
                return
            if path == '/api/signin':                  # sign in to GarlicSaves (or go on with the sign-in under way)
                signin_start()
                return self._send(200, garlic_state())
            if path == '/api/signin/cancel':
                signin_cancel()
                return self._send(200, garlic_state())
            if path == '/api/signout':                 # forget the GarlicSaves sign-in on this computer
                sign_out()
                return self._send(200, garlic_state())
            if path == '/api/cloud/vault':
                import vccloud
                try:
                    k = vccloud.set_vault_key(DATA, body.get('vault_key', ''))
                    return self._send(200, {'ok': True, 'vault_key': k})
                except vccloud.CloudError as e:
                    return self._send(e.status or 400, {'error': e.code, 'message': str(e)})
            if path == '/api/cloud/upload-raw':
                import base64
                import vccloud
                b64 = str(body.get('data_b64') or '')
                fname = str(body.get('filename') or 'save.bin')
                lbl = str(body.get('label') or fname)
                if not b64:
                    return self._send(400, {'error': 'empty_file', 'message': 'No file data provided.'})
                try:
                    raw = base64.b64decode(b64)
                except Exception:
                    return self._send(400, {'error': 'bad_file', 'message': 'Invalid file encoding.'})
                if len(raw) > 128 * 1024 * 1024:
                    return self._send(413, {'error': 'too_large', 'message': 'File exceeds 128 MB limit.'})
                with tempfile.TemporaryDirectory() as td:
                    fp = Path(td) / (re.sub(r'[^A-Za-z0-9._-]', '_', fname)[:64] or 'save.bin')
                    fp.write_bytes(raw)
                    try:
                        if raw[:2] == b'PK':
                            res = vccloud._upload_zip(DATA, fp, 1, label=lbl, version=VERSION)
                        else:
                            res = vccloud.upload_file(DATA, fp, inner_name=fp.name, label=lbl, version=VERSION)
                        return self._send(200, res)
                    except vccloud.CloudError as e:
                        return self._send(e.status or 502, {'error': e.code, 'message': str(e)})
            if path == '/api/cloud/upload':
                import vccloud
                recent_id = str(body.get('recent_id') or '').strip()
                if recent_id:
                    meta, fp = recentsaves.get_entry(DATA, recent_id)
                    if meta is None or fp is None:
                        return self._send(404, {'error': 'bad_slot', 'message': 'Recent save entry not found.'})
                    mission = meta.get('mission') or ''
                    default_lbl = f"{meta.get('slotLabel') or meta.get('innerName') or 'Save'}" + (f" ({mission})" if mission else '')
                    try:
                        res = vccloud.upload_file(
                            DATA, fp, inner_name=meta.get('innerName') or fp.name,
                            label=str(body.get('label') or default_lbl),
                            version=VERSION,
                        )
                        return self._send(200, res)
                    except vccloud.CloudError as e:
                        return self._send(e.status or 502, {'error': e.code, 'message': str(e)})
                session = _resolve_offline_session(str(body.get('backup') or ''))
                if session is None:
                    return self._send(404, {'error': 'bad_slot', 'message': 'Local PS5 backup folder not found.'})
                try:
                    res = vccloud.upload_folder(
                        DATA, session, label=str(body.get('label') or body.get('backup') or ''),
                        version=VERSION,
                    )
                    return self._send(200, res)
                except vccloud.CloudError as e:
                    return self._send(e.status or 502, {'error': e.code, 'message': str(e)})
            if path == '/api/cloud/restore':
                import vccloud
                try:
                    res = vccloud.restore_backup(DATA, body.get('id', ''), DATA / 'cloud-restores', version=VERSION, totp_code=body.get('totp', ''))
                    added = 0
                    rest_dir = Path(res.get('restored_dir', ''))
                    if rest_dir.is_dir():
                        lbl = str(body.get('label') or 'Restored from Vice Custom Cloud')
                        for p in sorted(rest_dir.rglob('*')):
                            if p.is_file() and recentsaves.INNER_RE.fullmatch(p.name):
                                try:
                                    recentsaves.record(
                                        DATA, p.read_bytes(), p.name,
                                        action='saved_copy',
                                        platform='xbox' if p.name == 'memory.dat' else 'ps5',
                                        mission=lbl,
                                        mirror_downloads=True,
                                    )
                                    added += 1
                                except Exception:
                                    pass
                    res['added_to_recent'] = added
                    return self._send(200, res)
                except vccloud.CloudError as e:
                    return self._send(e.status or 502, {'error': e.code, 'message': str(e)})
            if path == '/api/cloud/delete':
                import vccloud
                try:
                    res = vccloud.delete_backup(DATA, body.get('id', ''), version=VERSION, totp_code=body.get('totp', ''))
                    return self._send(200, res)
                except vccloud.CloudError as e:
                    return self._send(e.status or 502, {'error': e.code, 'message': str(e)})
            if path == '/api/cloud/totp':
                import vccloud
                try:
                    res = vccloud.totp_action(DATA, body.get('action', ''), code=body.get('code', ''), version=VERSION)
                    return self._send(200, res)
                except vccloud.CloudError as e:
                    return self._send(e.status or 502, {'error': e.code, 'message': str(e)})
            if path == '/api/cloud/recover':
                import vccloud
                try:
                    res = vccloud.recover_vault_key(DATA, body.get('code', ''), hint=body.get('hint', ''), version=VERSION)
                    return self._send(200, res)
                except vccloud.CloudError as e:
                    return self._send(e.status or 502, {'error': e.code, 'message': str(e)})
            if not STATE.get('localEdit') and not STATE['console']:
                raise Fail('no_console')
            if path == '/api/pair/forget':
                forget_pairing()
                return self._send(200, public_state())
            if not STATE.get('localEdit') and path in NEEDS_SIGNIN and not (has_key_backend() if path == '/api/pair' else has_crypto_backend()):
                raise Fail('not_signed_in')
            if path == '/api/pair':
                return self._send(200, {'job': start_job('pair', job_pair)})
            if path == '/api/download':
                return self._send(200, {'job': start_job('download', lambda: job_download(body.get('reuse') is True))})
            if path == '/api/retry-decrypt':
                return self._send(200, {'job': start_job('download', job_retry_decrypt)})
            if path == '/api/choose-account':
                choose_account(body.get('owner'), body.get('title'))
                return self._send(200, {'ok': True})
            if not STATE['session']:
                raise Fail('no_session')
            if path == '/api/stunt-edits':             # stat edits that mark whole stunt types done
                slot = slot_by_file(body.get('file') or '') if STATE['session'] else None
                if not slot:
                    raise Fail('no_slot')
                ids = [i for i in (body.get('groups') or []) if i in {g[0] for g in savedit.STUNT_GROUPS}]
                # options (pull request #101): only the known keys with a boolean value; anything else is dropped
                opts = body.get('options') if isinstance(body.get('options'), dict) else {}
                opts = {k: v for k, v in opts.items() if k in savedit.STUNT_OPTIONS and isinstance(v, bool)}
                return self._send(200, {'edits': savedit.stunt_edits(savedit.section(slot_bytes(slot), money.SEC_STAT), ids, opts)})
            if path == '/api/preview':                 # the 100% checklist after the edits picked so far (nothing is written)
                slot = slot_by_file(body.get('file') or '')
                if not slot:
                    raise Fail('no_slot')
                return self._send(200, completion_preview(slot, body))
            if path in ('/api/garage/share', '/api/garage/import'):   # vehicle share codes and files (vehicleshare.py): nothing written
                import vehicleshare
                import featurelib as _fl
                slot = slot_by_file(body.get('file') or '') if STATE['session'] else None
                if not slot:
                    raise Fail('bad_slot')
                b = slot_bytes(slot)
                try:
                    if path == '/api/garage/share':        # parked cars (with optional live edits) or staged/police builds -> their codes
                        if isinstance(body.get('build'), dict):
                            cars = [vehicleshare.export_build(b, body['build'])]
                        elif 'edit' in body and 'key' in body:
                            cars = [vehicleshare.export_with_edit(b, body.get('key'), body.get('edit'))]
                        else:
                            keys = body.get('keys') if 'keys' in body else [body.get('key')]
                            if not isinstance(keys, list) or not 1 <= len(keys) <= vehicleshare.MAX_CARS:
                                raise _fl.FeatureError('bad_request')
                            cars = [vehicleshare.export(b, k, storage=True) for k in keys]
                        out = {'cars': cars, 'experimental': True,
                               'tested': vehicleshare.TESTED and all(c.get('spot') is not None for c in cars),
                               'file': vehicleshare.build_file([dict(c['car'], label=c['label']) for c in cars]),
                               'fileExt': vehicleshare.FILE_EXT}
                        return self._send(200, out)
                    # a code, a file or one car -> each car held against this save; with "target" ({"spot"} or
                    # {"replace"}) and one car, a trial of the whole Garage edit (garage.apply, nothing kept)
                    if isinstance(body.get('car'), dict):
                        cars = [body['car']]
                    else:
                        # "file" names the save here, as everywhere: a vehicle file's text comes as "text"
                        cars = vehicleshare.read({'code': body['code']} if 'code' in body else {'file': body['text']} if 'text' in body else {})
                    target = body.get('target')
                    if target is not None and (not isinstance(target, dict) or len(cars) != 1):
                        raise _fl.FeatureError('bad_request')
                    return self._send(200, {'cars': [vehicleshare.preview(b, c, target, body.get('plate'), body.get('name'), body.get('owner'))
                                                     for c in cars], 'experimental': True, 'tested': vehicleshare.TESTED})
                except _fl.FeatureError as e:
                    return self._send(200, {'refused': str(e), 'detail': getattr(e, 'detail', None)})
            if path in ('/api/outfit-editor/check', '/api/outfit-editor/import'):   # nothing written
                import outfiteditor
                import featurelib as _fl
                if path == '/api/outfit-editor/import':
                    if 'code' in body or 'file' in body:      # a share code or an outfit file (outfitshare.py): read, nothing checked against a save yet
                        import outfitshare
                        try:
                            return self._send(200, outfitshare.read(body))
                        except _fl.FeatureError as e:
                            return self._send(200, {'refused': str(e), 'detail': getattr(e, 'detail', None)})
                    try:
                        who, sk, target = outfiteditor.from_export(body.get('data'))
                    except _fl.FeatureError as e:
                        return self._send(200, {'refused': str(e)})
                    return self._send(200, {'character': who, 'slot': sk, 'target': target})
                slot = slot_by_file(body.get('file') or '') if STATE['session'] else None
                if not slot:
                    raise Fail('bad_slot')
                b = slot_bytes(slot)
                try:
                    pieces = outfiteditor.check_pieces(b, body.get('edit'))
                except _fl.FeatureError:
                    pieces = None
                try:
                    problems = outfiteditor.check(b, body.get('edit'))
                    _, plog = outfiteditor.apply(b, {w: {**v, 'acknowledgeUnverified': True} for w, v in (body.get('edit') or {}).items()})
                    return self._send(200, {'problems': problems, 'preview': plog, 'pieces': pieces})
                except _fl.FeatureError as e:
                    return self._send(200, {'refused': str(e), 'detail': getattr(e, 'detail', None), 'field': getattr(e, 'field', None),
                                            'pieces': pieces})
            if path == '/api/hex/search':              # ImHex-style hex (with ?? wildcards) or UTF-8 search
                slot = slot_by_file(body.get('file', '')) if STATE['session'] else None
                if not slot:
                    raise Fail('bad_slot')
                import hexview
                sess = Path(STATE['session'])
                mod_dir = (sess / 'edited') if STATE.get('localEdit') else (sess / 'mod' / Path(slot['dir']).name)
                target = body.get('target') or slot['inner']
                fp = hexview.resolve_file(slot['dir'], mod_dir if mod_dir.is_dir() else None, target)
                res = hexview.search(
                    fp.read_bytes(),
                    body.get('query', ''),
                    mode='text' if body.get('mode') == 'text' else 'hex',
                    case_sensitive=bool(body.get('caseSensitive')),
                )
                return self._send(200, res)
            if path == '/api/hex/patch':               # Apply raw hex byte patches with backup + JSAV/JSON sanity check
                if not body.get('acknowledge'):
                    raise Fail('bad_request', 'You must acknowledge the raw hex warning before writing.')
                slot = slot_by_file(body.get('file', '')) if STATE['session'] else None
                if not slot:
                    raise Fail('bad_slot')
                import hexview
                sess = Path(STATE['session'])
                is_local = bool(STATE.get('localEdit'))
                mod_dir = (sess / 'edited') if is_local else (sess / 'mod' / Path(slot['dir']).name)
                target = body.get('target') or slot['inner']
                fp = hexview.resolve_file(slot['dir'], mod_dir if mod_dir.is_dir() else None, target)
                raw = fp.read_bytes()
                patched, changed = hexview.apply_patches(raw, body.get('patches'))
                if changed == 0:
                    return self._send(200, {'ok': True, 'changed': 0, 'warnings': []})
                check = hexview.validate_bytes(patched, is_main=(target == slot['inner']))
                if not check['valid'] and not body.get('force'):
                    return self._send(409, {'error': 'validation_warning', 'warnings': check['warnings']})
                # Always save an automatic pre-edit backup before touching disk
                bak_dir = sess / 'hex_backups'
                bak_dir.mkdir(parents=True, exist_ok=True)
                bak_name = f"{re.sub(r'[^A-Za-z0-9._-]', '_', target)}_{time.strftime('%Y%m%d-%H%M%S')}.bak"
                bak_path = bak_dir / bak_name
                bak_path.write_bytes(raw)
                # Write patched bytes into workspace
                if is_local:
                    dest = mod_dir / target
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(patched)
                    with LOCK:
                        slot['modified'] = True
                        slot['changes'] = list(slot.get('changes') or []) + [
                            {'kind': 'hex', 'label': f'Hex edit ({target})', 'from': '', 'to': f'{changed} byte(s)'}
                        ]
                        STATE['readyToUpload'] = True
                    return self._send(200, {'ok': True, 'changed': changed, 'backup': str(bak_path), 'warnings': check['warnings']})
                # PS5/Xbox session: ensure mod folder exists, write patched file, and re-encrypt in background job
                if not mod_dir.exists():
                    shutil.copytree(slot['dir'], mod_dir)
                dest = mod_dir / target
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(patched)
                def _job_hex_repack():
                    stage('encrypting', slotFile=slot['file'], slotIndex=1, slotCount=1)
                    encrypt_and_import(sess, slot, mod_dir)
                    ch = list(slot.get('changes') or []) + [
                        {'kind': 'hex', 'label': f'Hex edit ({target})', 'from': '', 'to': f'{changed} byte(s)'}
                    ]
                    for suffix, kept in zip(SAVED_EDITS, (slot.get('applied') or {}, ch)):
                        (sess / 'mod' / (slot['file'] + suffix)).write_text(json.dumps(kept), 'utf-8')
                    with LOCK:
                        slot['modified'] = True
                        slot['changes'] = ch
                        STATE['readyToUpload'] = True
                    stage('ready_to_upload', slotFile=None, slotIndex=None, slotCount=None)
                jid = start_job('patch', _job_hex_repack)
                return self._send(200, {'ok': True, 'changed': changed, 'backup': str(bak_path), 'warnings': check['warnings'], 'job': jid})
            if path == '/api/transfer/read-sfo':
                import savetransfer
                try:
                    raw = savetransfer.decode_b64_payload((body or {}).get('b64', ''))
                    info = savetransfer.read_sfo_info(raw)
                    return self._send(200, {'ok': True, **info})
                except savetransfer.TransferError as e:
                    raise Fail(e.code, e.detail)
            if path == '/api/transfer/inspect':
                import savetransfer
                body = body if isinstance(body, dict) else {}
                try:
                    if body.get('recentId'):
                        meta, fp = recentsaves.get_entry(DATA, body.get('recentId'))
                        if meta is None or fp is None or not fp.exists():
                            raise savetransfer.TransferError('bad_slot', 'Recent save entry no longer exists.')
                        src_name = meta.get('filename') or fp.name
                        raw = fp.read_bytes()
                    else:
                        src_name = str(body.get('name') or 'save')
                        raw = savetransfer.decode_b64_payload(body.get('b64', ''))
                    ext = savetransfer.extract_jsav(src_name, raw)
                    if ext['kind'] == 'encrypted_ps5':
                        return self._send(200, {
                            'ok': True,
                            'name': ext['imageName'],
                            'sourceFormat': ext['sourceFormat'],
                            'size': len(ext['raw']),
                            'sections': None,
                            'needsDecrypt': True,
                        })
                    summary = savetransfer.summarize_jsav(ext['jsav'], source_format=ext['sourceFormat'], name=ext.get('inner') or src_name)
                    summary['needsDecrypt'] = False
                    return self._send(200, summary)
                except savetransfer.TransferError as e:
                    raise Fail(e.code, e.detail)
            if path == '/api/transfer/apply':
                import savetransfer
                body = body if isinstance(body, dict) else {}
                slot = slot_by_file(body.get('slot', '')) if STATE.get('session') else None
                if not slot:
                    raise Fail('bad_slot')
                try:
                    if body.get('recentId'):
                        meta, fp = recentsaves.get_entry(DATA, body.get('recentId'))
                        if meta is None or fp is None or not fp.exists():
                            raise savetransfer.TransferError('bad_slot', 'Recent save entry no longer exists.')
                        src_name = meta.get('filename') or fp.name
                        raw = fp.read_bytes()
                    else:
                        src_name = str(body.get('name') or 'save')
                        raw = savetransfer.decode_b64_payload(body.get('b64', ''))
                    ext = savetransfer.extract_jsav(src_name, raw)
                except savetransfer.TransferError as e:
                    raise Fail(e.code, e.detail)

                sess = Path(STATE['session'])
                is_local = bool(STATE.get('localEdit'))
                target_inner = slot['inner']

                def _resolve_source_jsav():
                    if ext['kind'] == 'jsav':
                        jsav = ext['jsav']
                    else:
                        if W is None:
                            raise Fail('not_signed_in', 'An active PS5 worker backend is needed to decrypt an encrypted PS5 image.')
                        tmp_dir = sess / 'transfer_tmp'
                        if tmp_dir.exists():
                            shutil.rmtree(tmp_dir, ignore_errors=True)
                        tmp_dir.mkdir(parents=True, exist_ok=True)
                        enc_in = tmp_dir / ext['imageName']
                        enc_in.write_bytes(ext['raw'])
                        dec_out = tmp_dir / 'dec'
                        dec_out.mkdir(parents=True, exist_ok=True)
                        top = Path(W.decrypt(str(enc_in), str(dec_out), on_status=lambda s: log(f'transfer decrypt: {s}')))
                        found = None
                        for cand in top.rglob('*'):
                            if cand.is_file() and cand.stat().st_size >= 16:
                                head = cand.read_bytes()[:4]
                                if head == b'JSAV':
                                    found = cand.read_bytes()
                                    break
                        if not found:
                            raise Fail('bad_jsav', 'No GTA VI JSAV save was found inside the encrypted PS5 image.')
                        jsav = found
                    summary = savetransfer.summarize_jsav(jsav, source_format=ext['sourceFormat'], name=src_name)
                    return jsav, summary

                # Always archive an untouched backup of the target slot before transplanting
                plat = STATE.get('platform') or ('ps5' if not is_local else 'local')
                backup_original_slots([slot], platform=plat)
                bak_dir = sess / 'transfer_backups'
                bak_dir.mkdir(parents=True, exist_ok=True)
                try:
                    cur_raw = slot_latest_bytes(slot)
                    if cur_raw:
                        (bak_dir / f"{slot['inner']}_{time.strftime('%Y%m%d-%H%M%S')}.bak").write_bytes(cur_raw)
                except Exception:
                    pass

                if is_local and ext['kind'] == 'jsav':
                    try:
                        jsav, summary = _resolve_source_jsav()
                    except savetransfer.TransferError as e:
                        raise Fail(e.code, e.detail)
                    mod_dir = sess / 'edited'
                    mod_dir.mkdir(parents=True, exist_ok=True)
                    (mod_dir / target_inner).write_bytes(jsav)
                    ch = list(slot.get('changes') or []) + [
                        {'kind': 'transfer', 'label': 'Re-Region / Account Transfer', 'from': slot.get('subtitle') or target_inner, 'to': f'{src_name} ({summary["sourceFormat"]})'}
                    ]
                    with LOCK:
                        slot['modified'] = True
                        slot['changes'] = ch
                        STATE['readyToUpload'] = True
                        enc_refresh()
                    return self._send(200, {'ok': True, 'summary': summary, 'slot': slot['file']})

                def _job_transfer():
                    try:
                        if ext['kind'] == 'encrypted_ps5':
                            stage('decrypting', slotFile=slot['file'], slotIndex=1, slotCount=1)
                        jsav, summary = _resolve_source_jsav()
                    except savetransfer.TransferError as e:
                        raise Fail(e.code, e.detail)
                    if is_local:
                        mod_dir = sess / 'edited'
                        mod_dir.mkdir(parents=True, exist_ok=True)
                        (mod_dir / target_inner).write_bytes(jsav)
                    else:
                        mod_dir = sess / 'mod' / Path(slot['dir']).name
                        if not mod_dir.exists():
                            shutil.copytree(slot['dir'], mod_dir)
                        (mod_dir / target_inner).write_bytes(jsav)
                        stage('encrypting', slotFile=slot['file'], slotIndex=1, slotCount=1)
                        encrypt_and_import(sess, slot, mod_dir)
                    ch = list(slot.get('changes') or []) + [
                        {'kind': 'transfer', 'label': 'Re-Region / Account Transfer', 'from': slot.get('subtitle') or target_inner, 'to': f'{src_name} ({summary["sourceFormat"]})'}
                    ]
                    if not is_local:
                        for suffix, kept in zip(SAVED_EDITS, (slot.get('applied') or {}, ch)):
                            (sess / 'mod' / (slot['file'] + suffix)).write_text(json.dumps(kept), 'utf-8')
                    with LOCK:
                        slot['modified'] = True
                        slot['changes'] = ch
                        STATE['readyToUpload'] = True
                    stage('ready_to_upload', slotFile=None, slotIndex=None, slotCount=None)

                jid = start_job('patch', _job_transfer)
                return self._send(200, {'ok': True, 'job': jid, 'slot': slot['file']})
            if path == '/api/transfer/standalone':
                import savetransfer
                body = body if isinstance(body, dict) else {}
                try:
                    tgt_name = str(body.get('targetName') or 'sdimg_SAVEDATASARC0000')
                    tgt_raw = savetransfer.decode_b64_payload(body.get('targetB64', ''))
                    if not encsave.is_image(tgt_raw):
                        raise savetransfer.TransferError('bad_target', 'Target save must be an encrypted PS5 image (sdimg_SAVEDATASARCxxxx or sdimg_sce_sdmemory). For retail PS5 Data Transfer, pull a starter save from your PS5 first and click Transfer / Re-Region inside Edit.')
                    tgt_canon = encsave.canon_image(tgt_name) or 'sdimg_SAVEDATASARC0000'
                    if body.get('recentId'):
                        meta, fp = recentsaves.get_entry(DATA, body.get('recentId'))
                        if meta is None or fp is None or not fp.exists():
                            raise savetransfer.TransferError('bad_slot', 'Recent save entry no longer exists.')
                        src_name = meta.get('filename') or fp.name
                        src_raw = fp.read_bytes()
                    else:
                        src_name = str(body.get('sourceName') or 'save')
                        src_raw = savetransfer.decode_b64_payload(body.get('sourceB64', ''))
                    src_ext = savetransfer.extract_jsav(src_name, src_raw)
                    acct_override = (body.get('accountId') or '').strip()
                    if acct_override:
                        acct_override = encsave.checked_account(acct_override)
                except (savetransfer.TransferError, encsave.EncSaveError) as e:
                    raise Fail(e.code, getattr(e, 'detail', str(e)))
                if W is None:
                    raise Fail('not_signed_in', 'An active PS5 worker backend is required to decrypt and re-encrypt PS5 save images.')
                tok = uuid.uuid4().hex[:16]
                work = DATA / 'transfer_work' / tok
                out_dir = DATA / 'transfer_out' / tok
                work.mkdir(parents=True, exist_ok=True)
                out_dir.mkdir(parents=True, exist_ok=True)
                tgt_path = work / tgt_canon
                tgt_path.write_bytes(tgt_raw)
                tgt_dec = work / 'tgt_dec'
                tgt_dec.mkdir(parents=True, exist_ok=True)
                top = Path(W.decrypt(str(tgt_path), str(tgt_dec), on_status=lambda s: log(f'standalone target decrypt: {s}')))
                if src_ext['kind'] == 'jsav':
                    src_jsav = src_ext['jsav']
                else:
                    src_enc = work / ('src_' + src_ext['imageName'])
                    src_enc.write_bytes(src_ext['raw'])
                    src_dec = work / 'src_dec'
                    src_dec.mkdir(parents=True, exist_ok=True)
                    stop_top = Path(W.decrypt(str(src_enc), str(src_dec), on_status=lambda s: log(f'standalone source decrypt: {s}')))
                    src_jsav = None
                    for cand in stop_top.rglob('*'):
                        if cand.is_file() and cand.stat().st_size >= 16 and cand.read_bytes()[:4] == b'JSAV':
                            src_jsav = cand.read_bytes()
                            break
                    if not src_jsav:
                        raise Fail('bad_jsav', 'No GTA VI JSAV save was found inside the source encrypted PS5 image.')
                try:
                    summary = savetransfer.summarize_jsav(src_jsav, source_format=src_ext['sourceFormat'], name=src_name)
                    sfo_p = top / 'sce_sys' / 'param.sfo'
                    sfo_bytes = sfo_p.read_bytes() if sfo_p.is_file() else b''
                    target_acct = acct_override or encsave.account_of(sfo_bytes)
                    ws_zip, info = encsave.build_workspace(str(top), tgt_canon, src_jsav, target_acct, str(work))
                    out_file = out_dir / tgt_canon
                    W.encrypt(ws_zip, target_acct, str(out_file), on_status=lambda s: log(f'standalone encrypt: {s}'))
                    encsave.check_result(str(out_file), len(tgt_raw))
                except (savetransfer.TransferError, encsave.EncSaveError) as e:
                    raise Fail(e.code, getattr(e, 'detail', str(e)))
                finally:
                    shutil.rmtree(work, ignore_errors=True)
                return self._send(200, {
                    'ok': True,
                    'token': tok,
                    'filename': tgt_canon,
                    'account': info['account'],
                    'size': out_file.stat().st_size,
                    'summary': summary,
                    'downloadUrl': f'/api/transfer/standalone/download?token={tok}',
                })
            if path == '/api/patch':                   # every edit for one save in one request
                slot = body['slot']
                if not isinstance(slot, str) or not slot_by_file(slot):
                    raise Fail('bad_slot')        # said before a job starts, as /api/patch-many does
                edits = patch_edits(body)
                return self._send(200, {'job': start_job('patch', lambda: job_patch(slot, edits))})
            if path == '/api/fresh-revision':          # toggle PS5 save metadata renewal (CE-107174-0)
                return self._send(200, set_fresh_revision(body))
            if path == '/api/cloud-fix':               # re-pack the saves the cloud check flags: {"files": [...], "selectionId"}
                files = body.get('files') if isinstance(body, dict) else None
                if not isinstance(files, list) or not files or len(files) > 32 or not all(isinstance(f, str) for f in files) \
                        or len(set(files)) != len(files):
                    raise Fail('bad_request')
                if body.get('selectionId') != STATE.get('selectionId'):
                    raise Fail('selection_changed')
                rows = {r['file']: r for r in cloud_check()['slots']}
                if any(f not in rows or not rows[f]['fixable'] for f in files):
                    raise Fail('cloud_not_fixable')
                sel = body['selectionId']
                return self._send(200, {'job': start_job('repack', lambda: job_repack(files, sel))})
            if path == '/api/patch-many':              # several saves in one job (issue #27): {"items": [{"slot": ..., edits}, ...]}
                items = body.get('items') if isinstance(body, dict) else None
                if not isinstance(items, list) or not items or len(items) > 32 or not all(isinstance(i, dict) and i.get('slot') for i in items):
                    raise Fail('bad_request')
                if any(not slot_by_file(i['slot']) for i in items) or len({i['slot'] for i in items}) != len(items):
                    raise Fail('bad_slot')
                todo = [(i['slot'], patch_edits(i)) for i in items]
                return self._send(200, {'job': start_job('patch', lambda: job_patch_many(todo))})
            if path == '/api/copy-edits':              # one save's edits matched to other saves (issue #27), nothing written
                src = slot_by_file(body.get('from') or '') if STATE['session'] else None
                to = body.get('to')
                if not src or not isinstance(to, list) or not to or not all(isinstance(t, str) for t in to):
                    raise Fail('bad_request')
                if any(not slot_by_file(t) or t == src['file'] for t in to):
                    raise Fail('bad_slot')
                import copyedits
                edits = patch_edits(body.get('edits') or {})
                sb = slot_bytes(src)
                results = {}
                for t in to:
                    try:
                        out, skipped = copyedits.translate(sb, slot_bytes(slot_by_file(t)), edits,
                                                           limit=savedit.AUTOSAVE_MAX if t == savedit.AUTOSAVE_FILE else None)
                        results[t] = {'edits': out, 'count': copyedits.count(out), 'skipped': skipped}
                    except money.SaveError as e:
                        results[t] = {'error': str(e) or 'copy_failed'}
                return self._send(200, {'results': results})
            if path == '/api/restore':                 # every save's original, or with {"slot": ...} that save's only
                slot_file = body.get('slot')
                if slot_file is not None and not (isinstance(slot_file, str) and slot_by_file(slot_file)):
                    raise Fail('bad_slot')
                return self._send(200, {'job': start_job('restore', lambda: job_restore(slot_file))})
            if path == '/api/upload':
                to = body.get('to') if isinstance(body, dict) else None
                if to is not None:              # another account on this PS5: the copy itself is the change
                    if not isinstance(to, str) or not re.fullmatch(r'[0-9a-fA-F]{8}', to) or \
                            to.lower() not in [u['id'] for u in STATE.get('users') or []]:
                        raise Fail('bad_request')
                    if not STATE['session'] or to.lower() == str((STATE['user'] or {}).get('id', '')).lower():
                        to = None
                if not to and not STATE['readyToUpload']:
                    raise Fail('nothing_to_upload')
                ipv4 = isinstance(body, dict) and body.get('ipv4') is True     # IPv4 send-back (issue #48)
                global_ipv6 = isinstance(body, dict) and body.get('globalIpv6') is True  # global IPv6 send-back (issue #56)
                overwrite = isinstance(body, dict) and body.get('overwrite') is True     # experimental overwrite-without-deleting test
                return self._send(200, {'job': start_job('upload', lambda: job_upload(to, ipv4, global_ipv6, overwrite))})
            self._send(404, {'error': 'not_found'})
        except Fail as e:
            self._send(409, {'error': e.code, 'detail': str(e.detail)})
        except (KeyError, ValueError) as e:
            self._send(400, {'error': 'bad_request', 'detail': repr(e)})
        except Exception as e:
            self._send(500, {'error': 'internal', 'detail': repr(e)})


def already_running():
    import urllib.request
    try:
        op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        req = urllib.request.Request('http://127.0.0.1:%d/api/state' % PORT, headers={'X-SaveGarage-Token': TOKEN} if TOKEN else {})
        with op.open(req, timeout=2) as r:
            return 'titles' in json.loads(r.read().decode('utf-8'))
    except Exception:
        return False


def lifeline_watch():
    """Exit when the desktop app that started this service has gone. With SAVEGARAGE_LIFELINE=stdin the app gives the
    service the read end of a pipe as its standard input and keeps the other end, which closes however the app ends, a
    crash or a force-quit included (the macOS app; the Windows app puts the service in a job object instead). The app
    never writes to it. An update's first start inherits the same standard input, so it ends with the app too."""
    try:
        while os.read(0, 4096):
            pass
    except OSError:
        pass
    kill_proc()
    cleanup_session_pairings()
    os._exit(0)


IDLE_TIMEOUT = 1800                                     # 30 minutes of complete silence in standalone browser mode


def _owned_by_desktop_shell():
    """True when the native Windows desktop shell owns this engine via a Kill-On-Close Job Object, so closing the
    window already terminates Python cleanly and idle_watch must never kill an active editing session."""
    return os.environ.get('SAVEGARAGE_SHELL', '').startswith('windows/')


def idle_watch():
    """Exit when the standalone browser page has been closed for IDLE_TIMEOUT seconds and no job is running, so nothing
    lingers in the background."""
    while True:
        time.sleep(30)
        if JOB['status'] != 'running' and not RESTART.is_set() and time.time() - LAST_SEEN['t'] > IDLE_TIMEOUT:
            kill_proc(); cleanup_session_pairings(); os._exit(0)


def open_browser(url):
    """Open the page in the default browser. On Linux the packaged app (PyInstaller) runs with LD_LIBRARY_PATH pointing
    at its own bundled libraries, and the desktop's opener (xdg-open, kde-open) inherited it and loaded the bundled
    libssl instead of the system's, so the browser never opened (Discord, gumpton, Steam Deck, 1.51.0: "kde-open:
    .../SaveGarage/_internal/libssl.so.3: version `OPENSSL_3.2.0' not found"). The opener gets the library path the
    app was started with (PyInstaller keeps it in LD_LIBRARY_PATH_ORIG), or none."""
    import webbrowser
    if not (sys.platform.startswith('linux') and getattr(sys, 'frozen', False)):
        return webbrowser.open(url)
    with BROWSER_ENV:
        before = os.environ.get('LD_LIBRARY_PATH')
        orig = os.environ.get('LD_LIBRARY_PATH_ORIG')
        if orig:
            os.environ['LD_LIBRARY_PATH'] = orig
        else:
            os.environ.pop('LD_LIBRARY_PATH', None)
        try:
            return webbrowser.open(url)
        finally:
            if before is None:
                os.environ.pop('LD_LIBRARY_PATH', None)
            else:
                os.environ['LD_LIBRARY_PATH'] = before


BROWSER_ENV = threading.Lock()


def main():
    url = 'http://%s:%d' % (BIND if BIND not in ('', '0.0.0.0') else '127.0.0.1', PORT)
    open_ui = (DESKTOP or '--open' in sys.argv) and not os.environ.get('SAVEGARAGE_NO_BROWSER')
    if already_running():                       # already running: just open the page again
        if open_ui:
            open_browser(url)
        return
    _ensure_data_dir(DATA)
    load_signin()                               # and a config.json holding a sign-in that others could read is made private
    srv = ThreadingHTTPServer((BIND, PORT), H)
    SRV['s'] = srv
    print('Vice Custom running: ' + url, flush=True)
    if DEV_KEY:
        print('Using the worker key in %s (development and tests only).' % garlic.DEV_KEY_ENV, flush=True)
    if os.environ.get('SAVEGARAGE_LIFELINE') == 'stdin':   # a desktop app owns this service: it ends with the app
        threading.Thread(target=lifeline_watch, daemon=True).start()
    elif _owned_by_desktop_shell():                        # Windows desktop shell owns this service via a Job Object
        pass
    elif DESKTOP and (MAC or os.name == 'nt' or open_ui):  # browser-tab builds: quit when the page has been gone a while
        threading.Thread(target=idle_watch, daemon=True).start()
    if open_ui:
        open_browser(url)
    UPDATER.start()
    srv.serve_forever()
    if RESTART.is_set():                           # Restart now: free the port, then start again (installs the update)
        srv.server_close()
        kill_proc()
        cleanup_session_pairings()
        print('Vice Custom is restarting to install %s' % (UPDATER.public().get('latest') or 'the update'), flush=True)
        updater.restart_process(chosen=UPDATER.chosen)


if __name__ == '__main__':
    main()
