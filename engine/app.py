# Save Garage - Copyright (C) 2026 CoreyLyu76 (gta6-save-editor) and NotHGM - GNU GPL v3; NotHGM's parts also carry
# the additional terms in NOTICE. See LICENSE.
"""Save Garage local service. The web UI only talks to the /api endpoints here; see docs/API.md."""
import atexit, json, os, sys, subprocess, threading, time, shutil, struct, zipfile, sqlite3, mimetypes, re, traceback, ipaddress, math, secrets, hashlib, queue, filecmp, tempfile
from functools import lru_cache
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import money, garlic, savedit, updater, slotreuse, savetimes

MAX_RECOVERY = 32 * 1024 * 1024

FROZEN = getattr(sys, 'frozen', False)
# Desktop mode (packaged builds, or the portable launchers set SAVEGARAGE_DESKTOP=1): per-user data folder,
# a Quit button in the UI and an automatic exit when the page has been closed for a while.
DESKTOP = FROZEN or os.environ.get('SAVEGARAGE_DESKTOP') == '1'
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
DATA = APP_SUPPORT / 'SaveGarage' if DESKTOP else ROOT / 'data'
# GarlicTransfer (Electron) user-data folder, used to reuse a pairing it already made.
if MAC:
    GT_DIR = Path.home() / 'Library' / 'Application Support' / 'garlic-transfer'
elif os.name == 'nt':
    GT_DIR = Path(os.environ.get('APPDATA', '')) / 'garlic-transfer'
else:
    GT_DIR = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config') / 'garlic-transfer'
VERSION = '1.41.1'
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
CLOSED_PAGE = ('<!doctype html><meta charset="utf-8"><meta name="color-scheme" content="dark"><title>Save Garage</title>'
               '<body style="font:16px system-ui,sans-serif;background:#100f27;color:#f8f0e8;margin:3em">'
               '<h1>This Save Garage page has closed</h1><p>Open Save Garage again from its app.</p></body>').encode('utf-8')
GTA_TITLES = ['PPSA01547', 'PPSA38500', 'PPSA29660']   # GTA VI title IDs (regions); PPSA29660: GarlicSaves treats it as GTA VI too
# the World tab's edits: world.py (time, health, armour), player.py (each character and the relationship), levels.py
# (strength, cardio and focus), growth.py (the four capacity bars), fog.py (the map)
WORLD_KEYS = ('time', 'health', 'armour', 'lucia', 'jason', 'relationship', 'levels', 'growth', 'fog')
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
SIGNED_IN = 'garlicSaves'                                   # its entry in config.json
DEV_KEY = os.environ.get(garlic.DEV_KEY_ENV) if garlic.valid_key(os.environ.get(garlic.DEV_KEY_ENV)) else None


def stored_signin(cfg):
    """The sign-in config.json holds, checked: {'key', 'installation', 'username'}, or None."""
    a = cfg.get(SIGNED_IN) if isinstance(cfg, dict) else None
    if not isinstance(a, dict) or not garlic.valid_key(a.get('workerKey')):
        return None
    inst = a.get('installationId')
    return {'key': a['workerKey'], 'installation': inst if isinstance(inst, str) and garlic.INSTALL_RE.fullmatch(inst) else '',
            'username': garlic.clean_username(a.get('username'))}


ACCOUNT = {'signin': stored_signin(CFG)}                     # the stored sign-in, or None
G = garlic.Garlic(CFG.get('serverUrl'), DEV_KEY or (ACCOUNT['signin'] or {}).get('key'), CFG.get('proxy'))


def _failover_backend():
    """The backend that serves transfer keys when GarlicSaves is rate limited, busy or too slow. In order:
    a worker console on the user's own network (config.json "worker": host/keyPort/jobPort), else Save Garage's own relay
    at savegarage.dev when this is an official build (it carries a signing token; a source build or fork has none and
    gets None). GarlicSaves stays primary; this only steps in. Keys only — no save or account ID ever goes to it."""
    w = CFG.get('worker') if isinstance(CFG, dict) else None
    if isinstance(w, dict) and w.get('host'):
        try:
            import localworker
            return localworker.LocalWorker(w['host'], w.get('keyPort', localworker.KEY_PORT), w.get('jobPort', localworker.JOB_PORT))
        except Exception:
            return None
    try:
        import relayworker
        r = relayworker.RelayWorker(version=VERSION)
        return r if r.available() else None
    except Exception:
        return None


LOCAL_WORKER = _failover_backend()


def write_private(path, text):
    """Write a file so a reader never sees half of it and it survives a power cut once this returns, readable and
    writable by its owner only (mode 600; on Windows the per-user data folder keeps it to the user)."""
    path = Path(path)
    tmp = path.with_name('%s.%s.tmp' % (path.name, secrets.token_hex(4)))
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0), 0o600)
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
        DATA.mkdir(parents=True, exist_ok=True)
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
    if a and os.name != 'nt':
        try:
            if path.stat().st_mode & 0o077:
                os.chmod(str(path), 0o600)
        except OSError:
            pass
    with LOCK:
        ACCOUNT['signin'] = a
        G.key = DEV_KEY or (a or {}).get('key')
    return a


# Updates (engine/updater.py): a check at start-up and every 6 hours while autoUpdate is on (the default). A release
# build downloads and stages a newer signed version, installed on the next start; a source checkout or any other
# layout only shows that one is out.
UPDATER = updater.Updater(VERSION, updater.detect(ROOT, VERSION, DESKTOP), proxy=G.proxy,
                          busy=lambda: JOB['status'] == 'running', auto=CFG.get('autoUpdate', True) is not False)
RESTART = threading.Event()                                 # set by /api/update/restart: main() starts Save Garage again
SRV = {'s': None}

STATE = {'console': None, 'paired': False, 'pairingStatus': 'unpaired', 'session': None, 'user': None, 'entryId': None, 'title': None, 'fileCount': 0,
         'slots': [], 'skipped': [], 'users': [], 'readyToUpload': False, 'network': None, 'reuseSummary': None,
         'platform': None}
JOB = {'id': 0, 'kind': None, 'status': 'idle', 'stage': None, 'needPower': False, 'progress': None, 'error': None, 'hint': None, 'accounts': None,
       'wait': None, 'log': []}
CHOICE = {'event': threading.Event(), 'owner': None}      # the PS5 account picked on the download page
CANCEL = threading.Event()                                  # set by /api/cancel, so a job waiting between tries stops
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


def key_line(msg):
    """The transfer-key relay's line for the job log. A key that came too late or not at all during a send-back also
    marks the job (keyBusy), for the Send back step's note (issue #48): the PS5 gives up after about 30 seconds and can
    show NW-102254-4 while GarlicSaves' key service is busy. The first file that moves clears it."""
    log(msg)
    if msg.startswith('Key service:') and not msg.startswith('Key service: answered in'):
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


def relay():
    if RELAY['r'] is None:
        RELAY['r'] = garlic.OracleRelay(G, key_line, wait=KEY_WAIT, local=LOCAL_WORKER)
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
    def __init__(self, code, detail=''):
        super().__init__(code); self.code, self.detail = code, detail


# A decrypt or encrypt job GarlicSaves turned down (garlic.GarlicRefused) ends with these codes; an invalid request is 'internal'.
# One it couldn't take, a 5xx (garlic.Unavailable), ends with garlic_unavailable; no answer at all (garlic.NetworkError),
# after the tries garlic.py makes, with garlic_unreachable.
GARLIC_REFUSED = {'rate_limited': 'garlic_rate_limited', 'key_disabled': 'garlic_key_disabled'}


def start_job(kind, fn):
    with LOCK:
        if JOB['status'] == 'running' or RESTART.is_set():      # nothing new starts while Save Garage restarts
            raise Fail('busy')
        JOB.update(id=JOB['id'] + 1, kind=kind, status='running', stage='starting', needPower=False, progress=None, error=None, hint=None, accounts=None,
                   wait=None, log=[], slotFile=None, slotIndex=None, slotCount=None, keyBusy=False)
        CANCEL.clear()

    def failed(code, detail):
        log('FAIL %s %s' % (code, detail))
        error = {'code': code, 'detail': scrub(detail)[:300]}
        if code in LIMIT_CODES and G.limited():  # when the rate limit ends (issue #49: GarlicSaves can ask for an hour)
            error['until'] = round(time.time() + G.limit_left())
        with LOCK:
            JOB.update(status='error', error=error, needPower=False, accounts=None, wait=None)

    def run():
        try:
            fn()
            with LOCK:
                JOB.update(status='done', needPower=False, accounts=None)
        except Fail as e:
            failed(e.code, e.detail)
        except garlic.NotSignedIn:              # a backstop: no job that needs the key starts without one, and Sign out waits
            failed('not_signed_in', '')
        except garlic.GarlicRefused as e:       # its text is the HTTP status and the wait, never GarlicSaves' words
            failed(GARLIC_REFUSED.get(e.reason, 'internal'), e)
        except garlic.Unavailable as e:         # a 5xx: GarlicSaves (or Cloudflare in front of it) is down or overloaded
            failed('garlic_unavailable', e)
        except garlic.NetworkError as e:        # no answer at all, after the tries garlic.py makes: the connection or GarlicSaves
            failed('garlic_unreachable', e)
        except Exception as e:
            log_traceback(e)
            with LOCK:
                JOB.update(status='error', error={'code': 'internal', 'detail': scrub(repr(e))[:300]}, needPower=False, accounts=None)
        finally:
            kill_proc()
    threading.Thread(target=run, daemon=True).start()
    return JOB['id']


def stage(s, **kw):
    with LOCK:
        JOB.update(stage=s, **kw)
    log('stage: ' + s)


def kill_proc():
    p = PROC['p']; PROC['p'] = None
    if p and p.poll() is None:
        try:
            subprocess.run(['taskkill', '/PID', str(p.pid), '/T', '/F'], capture_output=True, creationflags=NOWIN) if os.name == 'nt' else p.kill()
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
    r = subprocess.run(py_cmd(*args), cwd=str(DATA), env=vendor_env(), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout, creationflags=NOWIN)
    if r.returncode != 0:
        raise Fail('tool_failed', (r.stdout + r.stderr)[-300:])
    return r.stdout


# ---------------- GarlicSaves sign-in (docs/API.md, "Signing in to GarlicSaves")
# One sign-in at a time, in a thread: status idle, starting (asking for a code), waiting (the code is shown until the
# user approves it on GarlicSaves), done or error (with the reason and HTTP status). Each run has a number, so a run that
# was cancelled or replaced changes nothing when it ends.
SIGNIN = {'run': 0, 'status': 'idle', 'code': None, 'link': None, 'until': None, 'error': None, 'http': None, 'stop': None}
# the jobs that go through GarlicSaves (the key relay, decrypt, encrypt): refused with not_signed_in without a key
NEEDS_SIGNIN = ('/api/pair', '/api/download', '/api/retry-decrypt', '/api/patch', '/api/patch-many', '/api/upload')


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
    """Store a new sign-in in config.json (mode 600) and use its key from now on."""
    with LOCK:
        save_config(**{SIGNED_IN: {'workerKey': got['worker_key'], 'installationId': got['installation_id'],
                                   'username': got['username']}})
        ACCOUNT['signin'] = {'key': got['worker_key'], 'installation': got['installation_id'], 'username': got['username']}
        G.key = DEV_KEY or got['worker_key']


def signin_cancel():
    with LOCK:
        if SIGNIN['status'] in ('starting', 'waiting'):
            SIGNIN['stop'].set()
            SIGNIN.update(run=SIGNIN['run'] + 1, status='idle', code=None, link=None, until=None, error=None, http=None)


def sign_out():
    """Forget the GarlicSaves sign-in on this computer: its entry in config.json and its key. Refused while a job runs,
    which may still need the key."""
    with LOCK:
        if JOB['status'] == 'running':
            raise Fail('busy')
        signin_cancel()
        save_config(remove=(SIGNED_IN,))
        ACCOUNT['signin'] = None
        G.key = DEV_KEY
        SIGNIN.update(status='idle', error=None, http=None)


def garlic_state():
    """state.garlic for the page (docs/API.md): whether Save Garage is signed in to GarlicSaves, and how a sign-in is
    going. Never the key."""
    with LOCK:
        a, s = ACCOUNT['signin'], dict(SIGNIN)
    waiting = s['status'] == 'waiting'
    return {'signedIn': bool(G.key), 'username': (a['username'] or None) if a and not DEV_KEY else None, 'stored': bool(a),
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
    kind = 'relay' if getattr(LOCAL_WORKER, 'SERVICE', '') == 'the Save Garage relay' else 'worker'
    return {'worker': True, 'kind': kind, 'localKeys': getattr(r, 'local_keys', 0) if r else 0,
            'garlic': garlic_health(), 'host': (CFG.get('worker') or {}).get('host') if kind == 'worker' else None}


# ---------------- steps ----------------
def local_ipv4s():
    """(IP, broadcast) for each local interface. On macOS gethostbyname_ex often returns only 127.0.0.1, so read ifconfig."""
    if MAC:
        txt = subprocess.run(['/sbin/ifconfig'], capture_output=True, text=True, timeout=5).stdout
        return re.findall(r'inet (\d+\.\d+\.\d+\.\d+) netmask \S+ broadcast (\d+\.\d+\.\d+\.\d+)', txt)
    import socket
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
    return [{'host': c['host'], 'name': c['name'], 'hostId': c['hostId'], 'firmware': c['firmware']} for c in cons
            if c.get('hostId') and not c['hostId'].startswith('0200000000') and not c['host'].startswith('127.')]


def probe_host(host):
    out = run_tool(['poc.dt_discovery', '--broadcast', host, '--timeout', '3'], timeout=30)
    cons = json.loads(out.strip().splitlines()[-1])['consoles']
    return cons[0] if cons else None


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
    """A story slot that can't be read: why is 'damaged' (GarlicSaves kept sending back a copy that isn't a save) or
    'layout' (a save, but not laid out the way Save Garage knows)."""

    def __init__(self, name, why, detail=''):
        super().__init__('%s: %s %s' % (name, why, detail))
        self.why = why


def inner_name(name):
    return 'memory.dat' if name == 'sdimg_sce_sdmemory' else name.replace('sdimg_SAVEDATA', '')


def damaged(name, top):
    """Why a decrypted slot folder isn't a readable save copy, or None. GarlicSaves has sent back a damaged copy now and
    then (issue #11: the slot's save file replaced by a 450 KB file starting with ASAV and its chives.dat missing), while
    the same image decrypted fine before and after."""
    f = top / inner_name(name)
    if not f.is_file():
        return 'no %s in it' % inner_name(name)
    if not (top / 'sce_sys' / 'param.sfo').is_file():
        return 'no param.sfo in it'
    with open(f, 'rb') as fh:
        head = fh.read(4)
    if head != b'JSAV':
        return 'its save file starts with %r, not JSAV' % head
    return None


def load_slot(sess, name, enc_path):
    """Decrypt one save slot and read its balances. A damaged copy is asked for again, up to DECRYPT_TRIES decrypts in all;
    raises Unreadable when the slot still can't be read."""
    dec_root = sess / 'dec'
    for n in range(1, DECRYPT_TRIES + 1):
        top = Path(G.decrypt(str(enc_path), str(dec_root), on_status=lambda s: log('decrypt %s: %s' % (name, s))))
        problem = damaged(name, top)
        if not problem:
            try:
                return read_slot(name, top)
            except Exception as e:              # a JSAV copy laid out in a way the reader doesn't know
                raise Unreadable(name, 'layout', repr(e))
        log('decrypt %s: GarlicSaves sent back a damaged copy (%s)%s' % (name, problem, '; asking again' if n < DECRYPT_TRIES else ''))
        if top.parent == dec_root and top.is_dir():
            shutil.rmtree(top)              # so the next copy isn't mixed with this one's files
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
                G.resign(str(src), account, str(dest), on_status=lambda s, n=src.name: log('resign %s: %s' % (n, s)))
                break
            except garlic.RateLimited as e:
                if attempt == RESIGN_TRIES:
                    raise
                wait = min(e.retry_after or 60, 75)
                log('resign %s: GarlicSaves is limiting requests, trying again in %d s' % (src.name, wait))
                if pause(wait):
                    raise Fail('cancelled')
            except (garlic.GarlicRefused, garlic.Unavailable, garlic.NetworkError):
                raise
            except garlic.GarlicError as e:
                raise Fail('resign_failed', '%s: %s' % (src.name, e))
        fresh.append((dest, cached))
        out.append(dest)
    with LOCK:
        JOB['progress'] = {'files': len(sources), 'total': len(sources)}
    # check one copy: decrypted again, it must carry the new account (the smallest story slot, else the first file)
    if fresh:
        created = [src for src, _ in fresh]
        probe = min((d for d in created if SLOT_RE.fullmatch(d.name)), key=lambda d: d.stat().st_size, default=created[0])
        stage('resign_check')
        top = Path(G.decrypt(str(probe), str(work / 'check'), on_status=lambda s: log('check %s: %s' % (probe.name, s))))
        got = sfo_fields(top / 'sce_sys' / 'param.sfo').get('_account')
        if got != account:
            raise Fail('resign_failed', 'the copy is still signed for another account')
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
            'savedAt': savetimes.from_params(sfo.get('PARAMS')), 'modified': False, 'changes': [], 'applied': None}


# ---------------- detail data for the editor ----------------
CACHE = {}


def slot_by_file(name):
    return next((s for s in STATE['slots'] if s['file'] == name), None)


def slot_bytes(slot):
    return (Path(slot['dir']) / slot['inner']).read_bytes()


def cached(key, fn):
    k = (STATE['session'],) + key
    if k not in CACHE:
        CACHE[k] = fn()
    return CACHE[k]


def completion_readers(b, parts=None):
    """(key, reader) for every part of the Completion tab. The checklist comes last: run in order with parts = the dict
    the results go into, it checks each line against the other parts' items (itemsAgree) without reading them again."""
    import compendium, discovery, challenges, gyms, activities, checklist, tasks, gangs, robberies, fencing, activities2, hoops, vehicles_compendium, socialposts
    import collectibles2 as collectibles
    return [('stunts', lambda: savedit.stunts(savedit.section(b, money.SEC_STAT))), ('compendium', lambda: compendium.read(b)),
            ('discovery', lambda: discovery.read(b)), ('challenges', lambda: challenges.read(b)), ('gyms', lambda: gyms.read(b)),
            ('activities', lambda: activities.read(b)), ('tasks', lambda: tasks.read(b)),
            ('gangs', lambda: gangs.read(b)), ('robberies', lambda: robberies.read(b)), ('fencing', lambda: fencing.read(b)),
            ('activities2', lambda: activities2.read(b)), ('hoops', lambda: hoops.read(b)), ('vehicles', lambda: vehicles_compendium.read(b)),
            ('collectibles', lambda: collectibles.read(b)), ('missedEvents', lambda: socialposts.read(b)), ('cheats', lambda: challenges.read_cheats(b)),
            ('checklist', lambda: checklist.read(b, parts=parts))]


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
        try:
            import outfits
            out['outfits'], out['errors'] = outfits.read(b), {}
        except Exception as e:                  # a save this can't read leaves the rest of the section working
            out['outfits'], out['errors'] = None, {'outfits': repr(e)[:200]}
        return out
    return cached(('items', slot['file']), build)


def slot_garage(slot):
    """The Garage section's data for one save (garage.read): its vehicles, garages and spots, every property, the model
    catalogue and the budgets, with the Autosave's size limit."""
    def build():
        import garage
        out = garage.read(slot_bytes(slot))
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


def slot_detail(slot):
    guns, err = slot_guns(slot)
    cons, cerr = slot_consumables(slot)
    mammo, merr = slot_missing_ammo(slot)
    errors = {k: v for k, v in (('guns', err), ('consumables', cerr), ('missingAmmo', merr)) if v}
    return {'file': slot['file'], 'featured': slot_featured(slot), 'ammo': slot.get('ammo') or [], 'weapons': slot_weapons(slot),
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
    for x in plog:
        w = x.get('what')
        if w == 'money':
            out.append({'kind': x.get('kind'), 'from': x.get('from'), 'to': x.get('to')})
        elif w == 'ammo':
            out.append({'kind': 'ammo', 'label': '%s (%s)' % (x.get('label') or x['type'] + ' ammo', 'Lucia' if x['inv'] == 0 else 'Jason'),
                        'from': x['from'], 'to': x['to']})
        elif w in ('world', 'raw', 'completion', 'guns', 'items', 'consumables', 'missing_ammo', 'outfits', 'garage'):
            label = str(x.get('label') or _completion_label(x))
            same = next((c for c in out if c.get('kind') == 'stat' and c['label'] == label), None)
            if same and w == 'completion':
                same['count'] = same.get('count', 1) + 1
            else:
                to = x.get('to', ('%s added' % x['added']) if 'added' in x else 'done')
                out.append({'kind': 'stat', 'label': label, 'from': x.get('from', ''), 'to': to})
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


def saved_edits(sess, name):
    """(applied, changes) kept for the save name in sess/mod: None and [] for one that isn't there or can't be read."""
    def kept(suffix, kind):
        try:
            v = json.loads((sess / 'mod' / (name + suffix)).read_text('utf-8'))
        except (OSError, ValueError):
            return None
        return v if isinstance(v, kind) else None
    return kept(SAVED_EDITS[0], dict), kept(SAVED_EDITS[1], list) or []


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
        finally:
            db.close()
    except sqlite3.Error:
        return None
    candidates = []
    for entry_id, path in rows:
        parts = path.strip('/').split('/')
        if len(parts) > 2 and parts[-1] in GTA_TITLES and (lib / 'Saves' / parts[2] / parts[-1]).is_dir():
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
    for f in imgs:
        if SLOT_RE.fullmatch(f.name):
            try:
                cache = slotreuse.scope(console_dir(), owner, title, f.name)
                dest = sess / 'dec' / f.name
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
                log('%s: left out, it can\'t be read (%s)' % (f.name, u))
                skipped.append(skipped_slot(sess, f.name, u.why))
    if not slots:
        if skipped:
            raise Fail('decrypt_bad' if any(s['why'] == 'damaged' for s in skipped) else 'save_layout_changed',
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
                     users=ps5_users(lib), readyToUpload=False, fileCount=len(imgs))
    remember_recovery(None)
    stage('ready')


def job_retry_decrypt():
    """Retry GarlicSaves decryption on the latest already-downloaded session without reconnecting to the PS5."""
    if not G.reachable():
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
    finally:
        db.close()
    candidates = []
    for entry_id, path in rows:
        parts = path.strip('/').split('/')
        if len(parts) > 2 and parts[-1] in GTA_TITLES and (lib / 'Saves' / parts[2] / parts[-1]).is_dir():
            candidates.append((entry_id, parts[2], parts[-1]))
    selected = sess / 'download-entry.txt'
    if selected.is_file():
        picked = selected.read_text('utf-8').strip()
        candidates = [c for c in candidates if str(c[0]) == picked]
    if not candidates:
        return
    entry_id, owner, title = candidates[0]
    slots, skipped = [], []
    for f in sorted((lib / 'Saves' / owner / title).glob('sdimg_*')):
        top = sess / 'dec' / f.name
        if SLOT_RE.fullmatch(f.name) and top.is_dir():
            why = 'damaged' if damaged(f.name, top) else None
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
            if s['modified']:                   # edits saved before a restart, and what they changed
                s['applied'], s['changes'] = saved_edits(sess, f.name)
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
                     fileCount=len(list((lib / 'Saves' / owner / title).glob('sdimg_*'))), reuseSummary=None)
    if selected_session:
        remember_recovery(recovery)
    log('restored session ' + sess.name)
    return True


# The transfer code waits 30 s for each set of keys from the relay (derive_with_oracle in vendor/poc/dt_ppr_client.py),
# so a derivation that hasn't answered by then has failed it. How long the PS5 itself waits in that handshake isn't
# known, so these waits stay as they are.
KEY_WAIT = 30
KEY_RETRY_WAIT = 5                      # seconds before the one automatic second try when the key service was too slow
# ... and when GarlicSaves rate limited a key request: until its Retry-After is over (60 s when it gave none), at most 75 s
KEY_LIMIT_WAIT, KEY_LIMIT_MAX = garlic.RATE_WINDOW, 75
# A key request GarlicSaves refused ends the download with the code for its reason. A refused invalid request has none:
# the transfer code's own error gives the code then.
KEY_REFUSED = {'key_disabled': 'key_disabled', 'rate_limited': 'key_rate_limited'}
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
        elif t == 'accounts':                   # several PS5 accounts have a save: ask which one, then tell the worker
            CHOICE['owner'] = None; CHOICE['event'].clear()
            at('choose_account', accounts=ev.get('accounts') or [])
            while not CHOICE['event'].wait(0.5):
                if p.poll() is not None:        # cancelled or the worker died
                    break
            if p.poll() is not None or not CHOICE['owner']:
                raise Fail('download_failed', 'cancelled while choosing the account')
            p.stdin.write(json.dumps({'owner': CHOICE['owner']}) + '\n'); p.stdin.flush()
            at('downloading', accounts=None)
        elif t == 'reused':
            r.setdefault('reusedEntries', []).append(ev['entryId'])
            r.setdefault('reuseDates', {})[ev['entryId']] = ev.get('sourceDate')
        elif t == 'owner':
            r['chosen'] = ev.get('owner')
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


def job_download(reuse=False):
    c = STATE['console']
    if not STATE['paired']:
        raise Fail('not_paired')
    if not G.reachable():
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
    e = next((x for x in entries if chosen and x['owner'].lower() == chosen.lower()), entries[0]); owner = e['owner']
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


def choose_account(owner):
    """Called when the user picks a PS5 account during a download; unblocks job_download."""
    with LOCK:
        if JOB['status'] != 'running' or JOB['stage'] != 'choose_account':
            raise Fail('bad_request')
        if str(owner or '').lower() not in [str(a['id']).lower() for a in JOB['accounts'] or []]:
            raise Fail('bad_request')
        CHOICE['owner'] = str(owner)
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
    if body.get('garage'):                      # the Garage section's cars and properties (garage.py)
        if not isinstance(body['garage'], dict):
            raise ValueError('garage must be an object')
        edits['garage'] = body['garage']
    if body.get('raw'):
        if not isinstance(body['raw'], list):
            raise ValueError('raw must be a list')
        edits['raw'] = body['raw']
    if body.get('world'):
        if not isinstance(body['world'], dict):
            raise ValueError('world must be an object')
        edits['world'] = {k: body['world'][k] for k in WORLD_KEYS if body['world'].get(k) is not None}
    return edits


def job_patch_many(items):
    """Several saves' edits in one job, one after the other (issue #27). A save whose edits change nothing is passed over;
    any other refusal stops the job there, and the saves before it stay saved."""
    done = []
    for n, (slot_file, edits) in enumerate(items, 1):
        stage('patching', slotFile=slot_file, slotIndex=n, slotCount=len(items))
        try:
            job_patch(slot_file, edits)
            done.append(slot_file)
        except Fail as e:
            if e.code == 'no_change':
                continue
            raise Fail(e.code, (e.detail + ' ' if e.detail else '') + '(save %d of %d: %s)' % (n, len(items), slot_file))
    if not done:
        raise Fail('no_change')
    stage('ready_to_upload', slotFile=None, slotIndex=None, slotCount=None)


def job_patch(slot_file, edits):
    """edits: what savedit.apply takes (money, ammo, stats, guns, items, consumables, outfits, garage, completion, world, raw), always applied
    to the original slot. An Autosave whose memory.dat would pass savedit.AUTOSAVE_MAX is refused (save_autosave_too_big),
    whatever the edits are."""
    sess = Path(STATE['session'])
    slot = slot_by_file(slot_file)
    if not slot:
        raise Fail('bad_slot')
    stage('patching')
    src = Path(slot['dir']) / slot['inner']
    try:
        data, plog = savedit.apply(src.read_bytes(), edits)
    except money.SaveError as e:
        raise Fail('save_' + str(e))
    if not plog:
        raise Fail('no_change')
    if slot['file'] == savedit.AUTOSAVE_FILE and len(data) > savedit.AUTOSAVE_MAX:
        # the Autosave goes back into a fixed 2 MiB chives.dat; past this it may not fit a re-pack without compression
        raise Fail('save_autosave_too_big', '%d bytes, at most %d' % (len(data), savedit.AUTOSAVE_MAX))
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
        stage('local_saved')
        return
    mod = sess / 'mod' / Path(slot['dir']).name
    if mod.exists():
        shutil.rmtree(mod)
    shutil.copytree(slot['dir'], mod)
    (mod / slot['inner']).write_bytes(data)
    encrypt_and_import(sess, slot, mod)
    changes = summarize(plog)
    for suffix, kept in zip(SAVED_EDITS, (edits, changes)):
        (sess / 'mod' / (slot['file'] + suffix)).write_text(json.dumps(kept), 'utf-8')
    with LOCK:
        slot['modified'] = True; slot['applied'] = edits; slot['changes'] = changes
        STATE['readyToUpload'] = True
    stage('ready_to_upload')


LOCAL_PREVIOUS = {}
SAVED_AT = 'saved-at.txt'                       # in a decrypted-edits folder: when the PS5 wrote the save (open_decrypted)
SESSION_FIELDS = ('session', 'slots', 'user', 'users', 'title', 'fileCount', 'selectionId',
                  'entryId', 'readyToUpload', 'skipped', 'reuseSummary', 'platform')


def open_decrypted(filename, data, subtitle='', platform=None, saved_at=None):
    """Open a decrypted save on its own (localEdit). platform, for a save that came from another platform or with its
    container (docs/API.md, "Saves from other platforms"): {'info': what state.platform shows, 'container': the ASAV it
    came in or None, 'base': the profile zip it came from or None}; kept in the session's platform/ folder, so the
    edited save can go back the way it came. saved_at: when the PS5 wrote the save (savedAt), for one from a download
    on this computer; kept in saved-at.txt, so the list of saves edited here and opening one again have it too."""
    if not re.fullmatch(r'SARC[0-9]{4}|memory\.dat', filename):
        raise Fail('invalid_recovery_file')
    validate_recovery(data)
    name = 'sdimg_sce_sdmemory' if filename == 'memory.dat' else 'sdimg_SAVEDATA' + filename
    with LOCK:
        if JOB['status'] == 'running' or STATE.get('localEdit'):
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
        public = platform_keep(dest, filename, data, platform) if platform else None
        LOCAL_PREVIOUS.update({key: STATE.get(key) for key in SESSION_FIELDS})
        STATE.update(localEdit=True, session=str(dest), slots=[slot], user=None, users=[], title=None, fileCount=1,
                     selectionId=secrets.token_hex(12), entryId=None, readyToUpload=False, skipped=[], reuseSummary=None,
                     platform=public)
        CACHE.clear()


def offline_backups():
    sessions = {}
    for path in (DATA / 'consoles').glob('*/sessions/*'):
        device = path.parent.parent.name
        if (re.fullmatch(r'[0-9a-fA-F]{12}', device) and re.fullmatch(r'\d{8}-\d{6}', path.name)
                and (path / 'dec').is_dir() and (path / 'orig').is_dir()):
            sessions[device + '/' + path.name] = path
    return sessions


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
    """The files edited on their own: {'id', 'name', 'modified', 'platform', 'savedAt'}, platform being where a save
    opened from another platform came from (its platform/info.json), else None, and savedAt when the PS5 wrote the save
    it was opened from (its saved-at.txt), else None."""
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
                            'platform': source if source in ('ps5', 'xbox', 'victory', 'whiplash') else None, 'savedAt': saved})
    return sorted(entries, key=lambda e: e['modified'], reverse=True)


def close_decrypted(selection):
    with LOCK:
        if JOB['status'] == 'running':
            raise Fail('busy')
        if not STATE.get('localEdit') or selection != STATE['selectionId']:
            raise Fail('selection_changed')
        STATE.update(LOCAL_PREVIOUS, localEdit=False)
        LOCAL_PREVIOUS.clear()
        STATE['selectionId'] = secrets.token_hex(12)
        CACHE.clear()


def local_result(slot):
    output = Path(STATE['session']) / 'edited' / slot['inner']
    return output if output.exists() else Path(slot['dir']) / slot['inner']


def encrypt_and_import(sess, slot, mod):
    cache = slotreuse.scope(console_dir(), STATE['user']['id'], STATE['title'], slot['file'])
    try:
        saved = slotreuse.cached_image(cache, mod, slot['account'])
    except (OSError, ValueError):
        saved = None
    if saved:
        stage('importing')
        run_tool(['poc.dt_local_saves', 'import', str(sess / 'lib'), str(STATE['entryId']), slot['file'], str(saved)])
        log('Reused packaged slot ' + slot['file'])
        return saved
    (sess / 'mod').mkdir(exist_ok=True)
    z = sess / 'mod' / (slot['file'] + '.zip')
    with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for root, ds, fs in os.walk(mod):
            ds.sort()
            for f in sorted(fs):
                fp = Path(root) / f
                zf.write(fp, fp.relative_to(mod.parent).as_posix())
    stage('encrypting')
    enc = sess / 'enc'; enc.mkdir(exist_ok=True)
    out = G.encrypt(str(z), slot['account'], str(enc / slot['file']), on_status=lambda s: log('encrypt: ' + s))
    stage('importing')
    run_tool(['poc.dt_local_saves', 'import', str(sess / 'lib'), str(STATE['entryId']), slot['file'], out])
    try:
        slotreuse.remember_pair(cache, Path(out), mod, slot['account'])
    except (OSError, ValueError):
        log('Could not cache the packaged slot.')
    return Path(out)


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
        # after the JSON only zero bytes, at most 17: the most the game writes there (money.jsav_padding)
        if not {money.SEC_INV, money.SEC_LEDGER, money.SEC_STAT} <= ids or data[end:end+len(tail)] != tail or len(data) - end - len(tail) > 17 or any(data[end+len(tail):]):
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
        raise Fail('save_autosave_too_big', '%d bytes, at most %d' % (len(data), savedit.AUTOSAVE_MAX))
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
        for suffix in SAVED_EDITS:              # the other saves' edits, and what they changed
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
        if (not 0 < output.stat().st_size <= (sess / 'orig' / name).stat().st_size
                or not filecmp.cmp(output, image, shallow=False) or not backup_ready(dest, owner, title, entry_id)):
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
            for suffix in SAVED_EDITS:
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
                s['modified'] = False; s['changes'] = []; s['applied'] = None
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


def registry_note(line):
    """The transfer tool's line for an account registry value the PS5 asked for (0xB5) as a Show details line, without
    the PS5 user's ID: the key, its type and whether it went from the download or empty (issue #43). None for others."""
    m = re.match(r'\[data\] (no )?registry value for user=\S+ key=(0x[0-9a-f]+) type=(\d+)', line)
    if not m:
        return None
    return 'The PS5 asked for account registry value %s (type %s): %s' % (
        m[2], m[3], 'the download has none, sent empty' if m[1] else 'sent the one from the download')


UPLOAD_RECEIPT_WAIT = 120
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
           'DT_AUTO_POWER': '1', 'DT_PORT': '1004', 'DT_DATA_PORT': '1005', 'DT_DISCOVERY_PORT': '1006', "DT_HOST_NAME": "Save Garage",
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
            log('The PS5 searched for Save Garage.')
        if 'srch' in low or not line:
            continue
        note = transfer_path_note(line)
        if note:
            log(note)
        if '[data] connection from' in low or '[tcp] connection from' in low:
            log(connection_note(line))
        note = registry_note(line)
        if note:
            log(note)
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
        raise Fail('upload_incomplete', receipts_short(files, total, [p for k, p in expected if (k, p) not in completed]))
    if not (closed and finished and files == total):
        refused_key_request(t0)
        raise Fail('upload_failed', 'process ended')
    time.sleep(3)
    remember_recovery(None)
    (source_snapshot(sess) / 'uploaded').touch()                 # a download that was sent back is not picked up again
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
        s.pop('session', None)
        s['hasSession'] = bool(STATE['session'])
        if s['console']:
            s['console']['sameSubnet'] = same_subnet(s['console']['host'])
        s['job'] = json.loads(json.dumps(JOB)); s['job']['log'] = s['job']['log'][-40:]
        s['titles'] = GTA_TITLES
        s['rememberPairing'] = remember_pairing()
        s['canQuit'] = DESKTOP
        s['shell'] = SHELL or None
        s['version'] = VERSION
        s['update'] = update_state()
        s['garlic'] = garlic_state()
        s['garlicHealth'] = garlic_health()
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
XBOX_NOTE = '''GTA VI story save in the Xbox Series format, made by Save Garage {version}.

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
PLATFORM_TARGETS = ('xbox', 'victory', 'whiplash', 'ps5-file')
PLATFORM_MODES = {'xbox': ('blobs',), 'victory': ('profile', 'alone', 'folder'), 'whiplash': ('backup', 'folder'),
                  'ps5-file': ('file',)}
PLATFORM_NAMES = {'ps5': 'PS5', 'xbox': 'Xbox Series', 'victory': 'VIctory', 'whiplash': 'Whiplash'}
PLATFORM_README = {
    'victory': '''GTA VI story save for VIctory, made by Save Garage {version}: {what}.

EXPERIMENTAL: NOT TESTED ON VICTORY YET. Keep the zip VIctory makes of your saves before an import.

1. Put this zip in the Saves folder beside game_scarlett_master.exe (where F1 > EXPORT SAVE puts its zips).
2. In the game, press F1 > IMPORT SAVE and pick this zip.
3. Restart the game. VIctory puts the import in place at the start, after zipping your old saves into the Saves folder
   ("backup before import ...").
4. Load the save from Load Game.

{keeps}
''',
    'victory-folder': '''GTA VI story save, made by Save Garage {version}: {what}.

EXPERIMENTAL: NOT TESTED ON VICTORY OR WHIPLASH YET. Keep a copy of your saves folder first.

The zip holds one slot's folder, {folder}, with a newer version (v{n}) than the
one you have. With the game closed, copy the 7952987A folder in this zip into the game's data folder (the one that holds
7952987A), and let it merge with the folders there or replace that slot's folder. The game reads the newest version.
''',
    'whiplash': '''GTA VI story save for Whiplash, made by Save Garage {version}: {what}.

EXPERIMENTAL: NOT TESTED ON WHIPLASH YET.

This is your backup of the game's 7952987A folder with that one save changed: {keeps}
1. Close the game.
2. In the game's data folder, rename the 7952987A folder (to 7952987A-before, for example), so you keep it.
3. Put the 7952987A folder from this zip in its place.
4. Start the game and load the save. To go back, delete the new folder and give the old one its name again.

A build with VIctory's F1 > IMPORT SAVE can import this zip instead: put it in the Saves folder beside the game.
''',
    'xbox': '''GTA VI story save in the Xbox Series format, made by Save Garage {version}: {what}.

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
        keys = xbox_keys()
        if keys is None:
            raise Fail('xbox_keys_missing')
        profile, _ = platform_base(body, src) if target in ('victory', 'whiplash') else (None, None)
        if mode is None:
            mode = {'xbox': 'blobs', 'victory': 'profile' if profile is not None else None,
                    'whiplash': 'backup' if profile is not None else 'folder'}[target]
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
        asav = platforms.make_asav(jsav, keys, dest, xboxsave.XBOX, container=container, original=jsav if unchanged else None,
                                   template=template, title=src['title'],
                                   percent=platform_percent(jsav) if container is None and template is None else None)
        h = xboxsave.parse_header(asav)
        what = '%s, "%s"' % (dest, h.title)
        if target == 'xbox':
            data, summary = platforms.xbox_zip(asav, dest, jsav, keys, PLATFORM_README['xbox'].format(version=VERSION, what=what, slot=dest))
            name = '%s-xbox.zip' % dest
        elif mode == 'folder':
            folder = platforms.TITLE_ID + '/' + platforms.SAVES + platforms.container_folder(dest)
            readme = PLATFORM_README['victory-folder'].format(version=VERSION, what=what, folder=folder,
                                                               n=platforms.folder_version(profile, dest))
            data, summary = platforms.slot_folder_zip(asav, dest, jsav, keys, profile, readme)
            name = 'Save Garage - %s folder.zip' % dest
        elif target == 'victory':
            keeps = ('It keeps your other saves and your VIctory profile as they were in the zip you gave Save Garage.'
                     if mode == 'profile' else
                     'It holds only this save: VIctory replaces all your saves with it, and makes a new profile.')
            readme = PLATFORM_README['victory'].format(version=VERSION, what=what, keeps=keeps)
            data, summary = platforms.victory_import(asav, dest, jsav, keys, profile if mode == 'profile' else None, readme)
            name = 'Save Garage - %s for VIctory.zip' % dest
        else:
            readme = PLATFORM_README['whiplash'].format(version=VERSION, what=what,
                                                         keeps='every other save, your profile and storage stay as they were in it.')
            data, summary = platforms.whiplash_backup(asav, dest, jsav, keys, profile, readme)
            name = 'Save Garage - %s for Whiplash.zip' % dest
        summary.update(title=h.title, header='container' if container is not None else 'template' if template is not None else 'made',
                       unchanged=unchanged and dest == src['slot'])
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


def content_disposition(name):
    """attachment, with an ASCII name and the exact one in RFC 5987 form."""
    from urllib.parse import quote
    plain = re.sub(r'[^A-Za-z0-9 ._()-]', '_', name) or 'save'
    return 'attachment; filename="%s"; filename*=UTF-8\'\'%s' % (plain, quote(name))


class H(BaseHTTPRequestHandler):
    server_version = "SaveGarage"

    def log_message(self, *a):
        pass

    def _send(self, code, obj=None, raw=None, ctype='application/json; charset=utf-8', headers=None):
        body = raw if raw is not None else json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(code); self.send_header('Content-Type', ctype); self.send_header('Content-Length', str(len(body)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header('Cache-Control', 'no-store'); self.end_headers(); self.wfile.write(body)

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

    def _local_only(self, token=True):
        try:                                    # only clients from SAVEGARAGE_ALLOW networks
            client = ipaddress.ip_address(self.client_address[0])
        except ValueError:
            return False
        path = urlsplit(self.path).path
        if not client.is_loopback and (path.startswith('/api/local-') or path in
                ('/api/open-history', '/api/recover-slot', '/api/offline-backups', '/api/open-backup-slot')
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

    def do_GET(self):
        url = urlsplit(self.path)
        path = url.path
        if TOKEN and path == '/' and 'sg_token' in parse_qs(url.query):
            return self._start_session(parse_qs(url.query)['sg_token'][0])
        if not self._local_only():
            if TOKEN and not path.startswith('/api/') and self._local_only(token=False):
                return self._send(403, raw=CLOSED_PAGE, ctype='text/html; charset=utf-8')
            return self._send(403, {'error': 'forbidden'})
        if path.startswith(('/api/xbox/', '/api/platform/')):
            return self._xbox('GET', url)
        if path == '/api/local-file':
            with LOCK:
                if (not STATE.get('localEdit') or parse_qs(url.query).get('selectionId') != [STATE['selectionId']]):
                    return self._send(409, {'error': 'selection_changed'})
                return self._send(200, raw=local_result(STATE['slots'][0]).read_bytes(), ctype='application/octet-stream')
        if path == '/api/offline-backups':
            backups = offline_backups()
            query = parse_qs(url.query)
            if 'backup' in query:
                session = backups.get(query['backup'][0])
                if session is None:
                    return self._send(404, {'error': 'bad_slot'})
                saves = backup_saves(session)
                return self._send(200, {'slots': {name: s['title'] for name, s in saves.items()},
                                        'savedAt': {name: s['savedAt'] for name, s in saves.items()}})
            return self._send(200, {'backups': sorted(backups, key=lambda key: (key.split('/')[1], key), reverse=True)})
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
        if path == '/api/state':
            LAST_SEEN['t'] = time.time()
            return self._send(200, public_state(polling=parse_qs(url.query).get('verifyBackup') != ['1']))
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
        if path == '/api/world':                        # time of day, health and armour, the characters, levels, capacities and the map
            slot = slot_by_file((parse_qs(url.query).get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                import world, player, levels, growth, fog
                b = slot_bytes(slot)
                out = world.read(b)
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': repr(e)[:300]})
            out['errors'] = {}
            for key, mod in (('player', player), ('levels', levels), ('growth', growth), ('fog', fog)):   # each on its own: one that can't be read leaves the rest working
                try:
                    out[key] = mod.read(b)
                except Exception as e:
                    out[key], out['errors'][key] = None, repr(e)[:200]
            return self._send(200, out)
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
        if path == '/api/trophies':                     # the Trophies tab: each story trophy's state and what can be set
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
        if path == '/api/items':                       # what each character of this save has of the catalogue
            slot = slot_by_file((parse_qs(url.query).get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                return self._send(200, slot_items(slot))
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': repr(e)[:300]})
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
        self._send(200, raw=f.read_bytes(), ctype=(mimetypes.guess_type(str(f))[0] or 'application/octet-stream') + ('; charset=utf-8' if f.suffix in ('.html', '.js', '.css') else ''))

    def do_POST(self):
        if not self._local_only():
            return self._send(403, {'error': 'forbidden'})
        try:
            n = int(self.headers.get('Content-Length') or 0)
            if urlsplit(self.path).path.startswith(('/api/xbox/', '/api/platform/')):
                return self._xbox('POST', urlsplit(self.path), n)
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
                if not G.key:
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
            body = json.loads(self.rfile.read(n) or b'{}') if n else {}
            path = self.path.split('?')[0]
            if path == '/api/open-backup-slot':
                backup = body.get('backup')
                session = offline_backups().get(backup) if isinstance(backup, str) else None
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
                open_decrypted(entry['name'], saved.read_bytes(), (kept or {}).get('info', {}).get('title') or '', kept,
                               saved_at=entry['savedAt'])
                return self._send(200, public_state())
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
            if STATE.get('localEdit'):
                if path not in ('/api/patch', '/api/preview', '/api/stunt-edits', '/api/cancel', '/api/quit', '/api/network',
                                '/api/restore', '/api/update/check', '/api/update/settings', '/api/update/restart'):
                    raise Fail('selection_changed')
                if path in ('/api/patch', '/api/restore') and body.get('selectionId') != STATE['selectionId']:
                    raise Fail('selection_changed')
                if path == '/api/restore':
                    with LOCK:
                        if JOB['status'] == 'running':
                            raise Fail('busy')
                        sl = STATE['slots'][0]
                        (Path(STATE['session']) / 'edited' / sl['inner']).unlink(missing_ok=True)
                        sl.update(modified=False, applied=None, changes=[])
                    return self._send(200, public_state())
            elif path in ('/api/patch', '/api/restore') and body.get('selectionId') and body['selectionId'] != STATE.get('selectionId'):
                raise Fail('selection_changed')         # a page that shows another download (a save's file names repeat)
            if path == '/api/discover':
                cons = discover()
                return self._send(200, {'consoles': cons})
            if path == '/api/console':
                c = probe_host(body['host'])
                if not c:
                    raise Fail('console_not_found')
                with LOCK:
                    STATE['console'] = {'host': c['host'], 'name': c['name'], 'hostId': c['hostId'], 'firmware': c['firmware']}
                    STATE.update(session=None, slots=[], skipped=[], users=[], readyToUpload=False, user=None, entryId=None, reuseSummary=None)
                    refresh_paired()
                    try:
                        restore_session()
                    except Exception as e:
                        log('restore skipped: %r' % e)
                    if JOB['status'] != 'running':      # what a recovery cut short by closing Save Garage left
                        sweep_recoveries(console_dir() / 'sessions')
                    (DATA / 'last_console.json').write_text(json.dumps({'host': c['host']}), 'utf-8')
                return self._send(200, public_state())
            if path == '/api/network':
                ok = G.reachable()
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
            if path == '/api/update/check':            # check GitHub for a new version now
                UPDATER.check_now()
                return self._send(200, update_state())
            if path == '/api/update/settings':         # {"auto": false} turns automatic updates off
                auto = body.get('auto')
                if not isinstance(auto, bool):
                    raise ValueError('auto must be true or false')
                save_config(autoUpdate=auto)
                UPDATER.set_auto(auto)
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
            if not STATE.get('localEdit') and not STATE['console']:
                raise Fail('no_console')
            if path == '/api/pair/forget':
                forget_pairing()
                return self._send(200, public_state())
            if not STATE.get('localEdit') and path in NEEDS_SIGNIN and not G.key:
                raise Fail('not_signed_in')
            if path == '/api/pair':
                return self._send(200, {'job': start_job('pair', job_pair)})
            if path == '/api/download':
                return self._send(200, {'job': start_job('download', lambda: job_download(body.get('reuse') is True))})
            if path == '/api/retry-decrypt':
                return self._send(200, {'job': start_job('download', job_retry_decrypt)})
            if path == '/api/choose-account':
                choose_account(body.get('owner'))
                return self._send(200, {'ok': True})
            if not STATE['session']:
                raise Fail('no_session')
            if path == '/api/stunt-edits':             # stat edits that mark whole stunt types done
                slot = slot_by_file(body.get('file') or '') if STATE['session'] else None
                if not slot:
                    raise Fail('no_slot')
                ids = [i for i in (body.get('groups') or []) if i in {g[0] for g in savedit.STUNT_GROUPS}]
                return self._send(200, {'edits': savedit.stunt_edits(savedit.section(slot_bytes(slot), money.SEC_STAT), ids)})
            if path == '/api/preview':                 # the 100% checklist after the edits picked so far (nothing is written)
                slot = slot_by_file(body.get('file') or '')
                if not slot:
                    raise Fail('no_slot')
                return self._send(200, completion_preview(slot, body))
            if path == '/api/patch':                   # every edit for one save in one request
                slot = body['slot']
                edits = patch_edits(body)
                return self._send(200, {'job': start_job('patch', lambda: job_patch(slot, edits))})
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


def idle_watch():
    """Exit when the page has been closed for 10 minutes and no job is running, so nothing lingers in the background."""
    while True:
        time.sleep(30)
        if JOB['status'] != 'running' and time.time() - LAST_SEEN['t'] > 600:
            kill_proc(); cleanup_session_pairings(); os._exit(0)


def main():
    import webbrowser
    url = 'http://%s:%d' % (BIND if BIND not in ('', '0.0.0.0') else '127.0.0.1', PORT)
    open_ui = (DESKTOP or '--open' in sys.argv) and not os.environ.get('SAVEGARAGE_NO_BROWSER')
    if already_running():                       # already running: just open the page again
        if open_ui:
            webbrowser.open(url)
        return
    DATA.mkdir(parents=True, exist_ok=True)
    load_signin()                               # and a config.json holding a sign-in that others could read is made private
    srv = ThreadingHTTPServer((BIND, PORT), H)
    SRV['s'] = srv
    print('Save Garage running: ' + url, flush=True)
    if DEV_KEY:
        print('Using the worker key in %s (development and tests only).' % garlic.DEV_KEY_ENV, flush=True)
    if os.environ.get('SAVEGARAGE_LIFELINE') == 'stdin':   # a desktop app owns this service: it ends with the app
        threading.Thread(target=lifeline_watch, daemon=True).start()
    elif DESKTOP and (MAC or os.name == 'nt'):     # desktop builds: quit when the page has been gone a while
        threading.Thread(target=idle_watch, daemon=True).start()
    if open_ui:
        webbrowser.open(url)
    UPDATER.start()
    srv.serve_forever()
    if RESTART.is_set():                           # Restart now: free the port, then start again (installs the update)
        srv.server_close()
        kill_proc()
        cleanup_session_pairings()
        print('Save Garage is restarting to install %s' % (UPDATER.public().get('latest') or 'the update'), flush=True)
        updater.restart_process()


if __name__ == '__main__':
    main()
