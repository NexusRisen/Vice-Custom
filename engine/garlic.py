# Save Garage - Copyright (C) 2026 CoreyLyu76 (gta6-save-editor) and NotHGM - GNU GPL v3; NotHGM's parts also carry
# the additional terms in NOTICE. See LICENSE.
"""GarlicSaves client: decrypt, encrypt and transfer-key derivation, and the sign-in that gets this installation its
worker key. Uses curl because Cloudflare blocks Python's own HTTP fingerprint."""
import json, math, select, subprocess, sys, tempfile, time, urllib.request, urllib.parse, shutil, os, re, socket, threading, unicodedata, uuid, zipfile
from pathlib import Path

DEFAULT_SERVER = 'https://garlicsaves.com'
# No worker key is built in. GarlicSaves authorises each installation with the user's own account (Garlic.sign_in);
# engine/app.py keeps the key it gives in config.json in the data folder. For development and tests only, a key can
# come from this environment variable instead.
DEV_KEY_ENV = 'SAVEGARAGE_DEV_WORKER_KEY'
NOWIN = 0x08000000 if os.name == 'nt' else 0


def curl_env():
    """Environment for packaged Linux curl calls: restore the pre-bundle LD_LIBRARY_PATH so system curl does not
    pick up an older OpenSSL bundled inside PyInstaller's _internal directory. Returns None when unchanged."""
    if sys.platform != 'linux' or not getattr(sys, 'frozen', False):
        return None
    env = dict(os.environ)
    orig = env.get('LD_LIBRARY_PATH_ORIG')
    if orig:
        env['LD_LIBRARY_PATH'] = orig
    else:
        env.pop('LD_LIBRARY_PATH', None)
    return env
# GarlicSaves takes at most so many jobs a minute from each worker key. A rate limit that comes without a Retry-After is
# taken to last this many seconds.
RATE_WINDOW = 60

# The sign-in: GarlicSaves' device authorisation, adapted from GarlicTransfer 0.4.0 (electron/device_auth.cjs, GPL-3.0).
DEVICE_NAME = 'Vice Custom'     # what GarlicSaves calls this installation: the app's name, nothing about the computer
SIGNIN_LIMIT = 600              # seconds a sign-in waits for the user at most (less when its code expires sooner)
SIGNIN_EVERY = 3                # the fewest seconds between two checks, whatever interval GarlicSaves asks for
SIGNIN_SLOWER = 5               # seconds added to the interval each time GarlicSaves asks to slow down (HTTP 429)
SIGNIN_MISSES = 3               # checks in a row that may get no answer, or a 5xx, before the sign-in gives up
# What the sign-in accepts from GarlicSaves. A worker key or device code is printable ASCII without spaces, quotes or
# backslashes (it goes in a header, and to curl on its standard input); the code the user types is letters, digits,
# hyphens and spaces; an installation ID letters, digits and ._:-
TOKEN_RE = re.compile(r'[!#-\[\]-~]{16,512}')
DEVICE_CODE_RE = re.compile(r'[!#-\[\]-~]{1,512}')
USER_CODE_RE = re.compile(r'[A-Za-z0-9](?:[A-Za-z0-9 -]{0,30}[A-Za-z0-9])?')
INSTALL_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9._:-]{0,127}')
# the words a device answer's "error" (or "status") may hold, lower-case: RFC 8628's and the obvious variants
PENDING = {'authorization_pending', 'pending'}
SLOW_DOWN = {'slow_down'}
EXPIRED = {'expired_token', 'expired', 'token_expired', 'code_expired', 'expired_code'}
DENIED = {'access_denied', 'denied', 'authorization_denied', 'rejected', 'declined'}


def valid_key(v):
    """Whether v can be a worker key."""
    return isinstance(v, str) and TOKEN_RE.fullmatch(v) is not None


def clean_username(v):
    """A GarlicSaves username to show on the page: text without control or formatting characters, at most 64
    characters; '' for anything that isn't text."""
    if not isinstance(v, str):
        return ''
    return ''.join(c for c in v if c == ' ' or unicodedata.category(c)[0] not in 'CZ').strip()[:64]


def web_link(v):
    """Whether v is an http or https address with a host: plain ASCII, no spaces, no user name in front of the host."""
    if not isinstance(v, str) or not 0 < len(v) <= 2048 or any(not 0x21 <= ord(c) <= 0x7e for c in v) or '\\' in v:
        return False
    try:
        u = urllib.parse.urlsplit(v)
        host = u.hostname
    except ValueError:
        return False
    return u.scheme.lower() in ('http', 'https') and bool(host) and '@' not in u.netloc


class GarlicError(Exception):
    pass


class ClockRefused(GarlicError):
    """One of Save Garage's own services (relayworker: the backup key service or the backup service for the save crypto)
    refused a request because its time was too far from the service's own clock: this computer's date and time are wrong
    (HTTP 401 from the relay). Its text is fixed words and how far off the clock is. It is noted as it is raised
    (note_clock), so a job that then fails some other way, GarlicSaves' error or a timeout, can still name the clock,
    the cause the player can fix (clock_refused_since; engine/app.py)."""


_CLOCK = {'at': None, 'error': None}
_CLOCK_LOCK = threading.Lock()


def note_clock(error):
    """Remember a ClockRefused just raised, with when (time.monotonic(): the clock that is wrong doesn't move it)."""
    with _CLOCK_LOCK:
        _CLOCK['at'], _CLOCK['error'] = time.monotonic(), error
    return error


def clock_refused_since(t0):
    """The latest ClockRefused noted at or after t0 (a time.monotonic() value), or None."""
    with _CLOCK_LOCK:
        return _CLOCK['error'] if _CLOCK['at'] is not None and _CLOCK['at'] >= t0 else None


class NotSignedIn(GarlicError):
    """No worker key: Save Garage isn't signed in to GarlicSaves (and no development key is set)."""

    def __init__(self):
        super().__init__('not signed in to GarlicSaves')


class SignInError(GarlicError):
    """Why a sign-in stopped. code: unreachable (no answer from GarlicSaves), rate_limited (HTTP 429 to the first
    request), unavailable (a 5xx), expired (the code ran out first, or GarlicSaves said so), refused (GarlicSaves turned
    the sign-in down), bad_link (a sign-in link that isn't an http or https address), bad_answer (an answer Save Garage
    doesn't understand) or cancelled. status: the HTTP status of the answer it stopped at, if any. Its text is these two
    only, never GarlicSaves' words, which could quote a key."""

    def __init__(self, code, status=None):
        self.code, self.status = code, status
        super().__init__('GarlicSaves sign-in: %s%s' % (code, ' (HTTP %d)' % status if status is not None else ''))


class GarlicRefused(GarlicError):
    """GarlicSaves answered and turned the request down; `reason` says why. Its text holds the HTTP status and the wait
    only, never the server's own words, which can quote what was sent."""
    reason = what = None

    def __init__(self, status, retry_after=None):
        self.status, self.retry_after = status, retry_after
        wait = ', retry after %d s' % retry_after if retry_after is not None else ''
        super().__init__('GarlicSaves %s (HTTP %d%s)' % (self.what, status, wait))


class RateLimited(GarlicRefused):
    """HTTP 429: the worker key sent more jobs in the last minute than GarlicSaves takes from one key. retry_after is the
    wait it asked for, in seconds, or None when it gave none."""
    reason, what = 'rate_limited', 'is limiting requests'


class KeyDisabled(GarlicRefused):
    """HTTP 401, or a 403 from GarlicSaves' API: the worker key isn't accepted (the sign-in was turned off or has
    expired) or this kind of job is turned off for it."""
    reason, what = 'key_disabled', 'turned the request down for this worker key'


class BadRequest(GarlicRefused):
    """HTTP 400: GarlicSaves found a value in the request invalid."""
    reason, what = 'bad_request', 'called the request invalid'


class FreeQueueClosed(GarlicRefused):
    """HTTP 403 from GarlicSaves indicating the free queue is closed or on cooldown (Priority accounts only).
    The user's Free OAuth sign-in is still valid; nothing is wrong with their account."""
    reason, what = 'free_queue_closed', 'has temporarily closed the free queue'

    def __init__(self, status=403, retry_after=None, cooldown=False):
        self.cooldown = bool(cooldown)
        super().__init__(status, retry_after)


class Unavailable(GarlicError):
    """HTTP 5xx: GarlicSaves, or Cloudflare in front of it, couldn't take the request (down or overloaded). Not a
    refusal: nothing is wrong with the request or the key. Its text is the HTTP status only, never the server's words."""

    def __init__(self, status):
        self.status = status
        super().__init__('GarlicSaves is unavailable (HTTP %d)' % status)


class JobFailed(GarlicError):
    """The job ran and its worker ended it as failed (GarlicSaves' status 'failed', e.g. 'No saves could be decrypted' for
    one Autosave of a download whose five manual saves decrypted fine). Nothing is wrong with the request, the key or
    the connection, so it is about this one file: a download leaves that slot out and goes on (app.load_slot). Its text
    is the worker's own error message."""


class JobTimedOut(GarlicError):
    """GarlicSaves accepted a save job but did not finish within the polling budget."""


class BadResult(GarlicError):
    """A save job finished, but what came back isn't what the job makes (not a ZIP, not one save image, an empty
    archive), or the caller's own check of it (FailoverGarlic's check) turned it down. About the service that made it,
    not the save: FailoverGarlic has the other service do the job."""


class ResultRefused(BadResult):
    """FailoverGarlic's check (the caller's) turned down what a service sent back: service is 'garlic' or 'backup',
    error is what the check raised (for a decrypt, Save Garage's damaged-copy check: app.DamagedCopy). The reason the
    other service is asked, in FailoverGarlic's notify."""

    def __init__(self, service, error):
        super().__init__('%s: its result was refused (%s)' % (service, type(error).__name__))
        self.service, self.error = service, error


class QueueBusy(GarlicError):
    """A save job waited long enough in GarlicSaves' queue (or its queue is long, or GarlicSaves stopped answering for a
    moment) to have the backup try it too. Never raised: FailoverGarlic's notify gets it as the reason the fallback
    stepped in early."""


class Cancelled(Exception):
    """The user cancelled the job (Garlic.stop was set) while a save job was being waited for. Not a GarlicError, so
    nothing that handles GarlicSaves' own errors turns it into one; engine/app.py ends the job as cancelled."""


class NetworkError(GarlicError):
    """No answer from GarlicSaves at all: curl failed (no connection, a timeout with nothing received, a DNS or proxy
    failure). Its text starts with 'network: ' and never holds the worker key."""


DOWN_TRIES = 4      # tries in a row of a job's request (_submit), status check (_wait) or result download (_result) that may
                    # get a 5xx, or no answer at all, before Unavailable or NetworkError ends it


def retry_after(value):
    """The seconds a Retry-After header asks for (its number-of-seconds form), or None."""
    v = (value or '').strip()
    return int(v) if re.fullmatch(r'[0-9]{1,7}', v) else None


def _json_object(body):
    try:
        return isinstance(json.loads(body), dict)
    except ValueError:
        return False


def _word(ans):
    """A device answer's "error", else its "status", lower-case ('' when it has neither), to compare with the words
    above. Only compared, never shown."""
    for k in ('error', 'status'):
        v = ans.get(k) if isinstance(ans, dict) else None
        if isinstance(v, str) and v.strip():
            return v.strip().lower()[:64]
    return ''


def _seconds(ans, key, low, high, default):
    """A number of seconds from a device answer: `default` when it is missing or null, None when it isn't a number from
    low to high."""
    v = ans.get(key)
    if v is None:
        return float(default)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or not low <= v <= high:
        return None
    return float(v)


def _credentials(ans, status):
    """What an authorised sign-in gives: the worker key, the installation ID and the username, checked."""
    key, inst = ans.get('worker_key'), ans.get('installation_id')
    if isinstance(inst, int) and not isinstance(inst, bool) and inst >= 0:
        inst = str(inst)
    if not valid_key(key) or not isinstance(inst, str) or not INSTALL_RE.fullmatch(inst):
        raise SignInError('bad_answer', status)
    return {'worker_key': key, 'installation_id': inst, 'username': clean_username(ans.get('username'))}


class Derivation:
    """One transfer-key derivation as the transfer code sees it: when it started, how many requests went to GarlicSaves
    and what became of each, and whether it answered and after how long, or gave up and why. Timings, counts and reasons
    only, never a key, a client or server value, the worker key or an account ID, so its summary can go in a job's details."""

    def __init__(self):
        self._lock = threading.Lock()
        self.started = time.monotonic()
        self.requests = 0
        self.statuses = {}                      # request number -> the last thing seen of it (Garlic.derive's on_status)
        self.retry_after = None                 # the wait GarlicSaves asked for when it rate limited a request, in seconds
        self.held_for = None                    # seconds the relay was to hold it without asking (OracleRelay's pause)
        self.by_local = False                   # the local worker served this derivation (key failover)
        self.local_name = None                  # who that was: 'the Save Garage relay' or 'the local worker' (its SERVICE)
        self.limited_at = None                  # when it did, a time.monotonic() value
        self.answered = None                    # True: answered, False: gave up, None: still waiting
        self.seconds = None                     # from the start until it answered or gave up
        self.reported = False                   # a job has already said it got no answer, so its end isn't logged again

    def sent(self):
        with self._lock:
            self.requests += 1

    def saw(self, n, status, retry_after=None):
        """What became of request n: Garlic.derive's on_status."""
        with self._lock:
            self.statuses[n] = status
            if status == 'rate_limited':
                self.retry_after, self.limited_at = retry_after, time.monotonic()
            elif status == 'held':
                self.held_for = retry_after
            elif status == 'local':
                self.by_local = True
                if isinstance(retry_after, str):
                    self.local_name = retry_after

    # why a derivation gave no keys, from what its requests got, the first that applies: a refusal, a worker that took
    # the request and didn't finish it, a worker that failed it, requests nobody took, requests that got no answer, and
    # none sent at all, the relay holding it while GarlicSaves was too busy (OracleRelay's pause)
    WHY = (('key_disabled', 'key_disabled'), ('rate_limited', 'rate_limited'), ('free_queue_closed', 'free_queue_closed'),
           ('bad_request', 'bad_request'), ('running', 'worker_slow'), ('failed', 'worker_failed'),
           ('queued', 'no_worker'), ('network', 'network'), ('held', 'held'))

    def reason(self, wait=None):
        """Why it gave the transfer code no keys: None when it answered (within `wait` seconds when that is given) or
        while nothing is known yet, 'late' when it answered after `wait`, else rate_limited, key_disabled, bad_request,
        worker_slow, worker_failed, no_worker, network or held (see WHY)."""
        with self._lock:
            return self._reason(wait)

    def _reason(self, wait=None):
        if self.answered:
            return 'late' if wait is not None and self.seconds >= wait else None
        seen = set(self.statuses.values())
        return next((why for status, why in self.WHY if status in seen), None)

    def limit_left(self, default):
        """Seconds until the rate limit GarlicSaves announced for it is over (`default` seconds from the refusal when it
        gave no Retry-After), or None when it wasn't rate limited."""
        with self._lock:
            if self.limited_at is None:
                return None
            wait = self.retry_after if self.retry_after is not None else default
            return max(0.0, self.limited_at + wait - time.monotonic())

    def end(self, answered):
        """Record how it ended. Returns False when a job has already reported it as unanswered."""
        with self._lock:
            if self.answered is None:
                self.answered, self.seconds = bool(answered), time.monotonic() - self.started
            return not self.reported

    def late(self, wait):
        """Whether it gave no keys within `wait` seconds: it gave up, is still waiting, or answered after that."""
        with self._lock:
            return self.answered is not True or self.seconds >= wait

    def report_unanswered(self):
        """For a job that stopped waiting: the summary if it is still waiting (marked as reported), else None."""
        with self._lock:
            if self.answered is not None or self.reported:
                return None
            self.reported = True
            return self._summary()

    def summary(self, wait=None):
        """One line for the details: its timing, its requests and, when it gave no keys, why. `wait` is how long the
        transfer code waits for keys, so an answer after it reads as too late."""
        with self._lock:
            return self._summary(wait)

    def _summary(self, wait=None):
        def count(k):
            return '%d request%s' % (k, '' if k == 1 else 's')
        n = count(self.requests)
        secs = self.seconds if self.seconds is not None else time.monotonic() - self.started
        if self.by_local and self.answered:
            if self.local_name == 'the Vice Custom relay':
                return "Key service: Vice Custom's priority relay answered in %.1f s" % secs
            return 'Key service: your PS5 answered in %.1f s (GarlicSaves was busy)' % secs
        why = self._reason(wait)
        if self.answered:
            return 'Key service: %s %.1f s (%s)' % ('answered too late, after' if why == 'late' else 'answered in', secs, n)
        if why == 'rate_limited':
            return 'Key service: rate limited by GarlicSaves (%s)' % (
                'retry after %d s' % self.retry_after if self.retry_after is not None else 'no retry time given')
        if why == 'key_disabled':
            return 'Key service: refused (key requests turned off for this key)'
        if why == 'free_queue_closed':
            return 'Key service: GarlicSaves free queue is temporarily closed or on cooldown (your sign-in is fine)'
        if why == 'bad_request':
            return 'Key service: refused (GarlicSaves called the request invalid)'
        if why == 'no_worker':
            q = sum(1 for s in self.statuses.values() if s == 'queued')
            return 'Key service: no worker free after %d s (%s queued)' % (round(secs), count(q) if q == self.requests else '%d of %s' % (q, n))
        if why == 'worker_slow':
            return 'Key service: worker took too long (running after %d s, %s)' % (round(secs), n)
        if why == 'worker_failed':
            return 'Key service: worker failed (no keys after %d s, %s)' % (round(secs), n)
        if why == 'network':
            return 'Key service: could not reach GarlicSaves (no keys after %d s, %s)' % (round(secs), n)
        if why == 'held':
            return ('Key service: not asked, GarlicSaves was too busy for the last tries (Vice Custom pauses its key '
                    'requests for %d s)' % (self.held_for or 0))
        return 'Key service: no answer after %d s (%s)' % (round(secs), n)


class Derivations:
    """The latest derivations, oldest first, for a job that needs to know whether the key service let it down."""

    def __init__(self, keep=50):
        self._lock = threading.Lock(); self._items = []; self.keep = keep

    def start(self):
        d = Derivation()
        with self._lock:
            self._items.append(d)
            del self._items[:-self.keep]
        return d

    def since(self, t):
        """The derivations started at or after t, a time.monotonic() value."""
        with self._lock:
            return [d for d in self._items if d.started >= t]


class Health:
    """How GarlicSaves has been answering this installation lately, measured on Save Garage's own requests only (nothing
    is sent to find out): the newest set of transfer keys and the newest decrypt, encrypt or re-sign job. For the status
    pill, so a player can see when GarlicSaves is slow or busy, which isn't Save Garage's doing. Timings only."""
    WINDOW = 900                # seconds an observation counts for
    KEYS_SLOW = 10              # keys that took this many seconds or more: slow (the transfer code waits 30 s for them)
    JOB_SLOW, JOB_BUSY = 60, 180    # a job that waited in GarlicSaves' queue this many seconds: slow, busy
    ORDER = ('ok', 'slow', 'busy')

    def __init__(self, clock=time.monotonic):
        self._lock = threading.Lock(); self._clock = clock; self._newest = {}

    def _note(self, kind, state, seconds):
        with self._lock:
            self._newest[kind] = (self._clock(), state, float(seconds))

    def keys(self, seconds, in_time):
        """A derivation that ended after `seconds`: with keys in time for the transfer code, or not (too late, no worker
        free, no answer)."""
        self._note('keys', 'busy' if not in_time else 'slow' if seconds >= self.KEYS_SLOW else 'ok', seconds)

    def job(self, queued, left_queue=True):
        """A decrypt, encrypt or re-sign job that left GarlicSaves' queue after `queued` seconds, or (left_queue False)
        one given up after that long while still queued or while GarlicSaves didn't answer."""
        state = 'busy' if not left_queue or queued >= self.JOB_BUSY else 'slow' if queued >= self.JOB_SLOW else 'ok'
        self._note('job', state, queued)

    def state(self):
        """The worst of the newest observations within WINDOW: {'state': 'ok', 'slow' or 'busy', 'kind': 'keys' or
        'job', 'seconds': how long it took, 'ago': seconds since}, or None when there is none."""
        now = self._clock()
        with self._lock:
            seen = [(self.ORDER.index(st), k, s, now - t) for k, (t, st, s) in self._newest.items() if now - t <= self.WINDOW]
        if not seen:
            return None
        rank, kind, secs, ago = max(seen)
        return {'state': self.ORDER[rank], 'kind': kind, 'seconds': int(round(secs)), 'ago': int(ago)}


class Garlic:
    SAVE_JOB_TIMEOUT = 20 * 60      # seconds to wait for an accepted decrypt, encrypt or resign job
    QUEUE_BACKOFF = 120             # seconds to prefer the backup after observing a backed-up save queue
    # seconds to prefer the backup after GarlicSaves gave no answer or a 5xx and the backup did the job
    # (1.53.0: GarlicSaves was down for about an hour; each save waited for it to fail again before the backup started).
    # GarlicSaves still gets each job too after FailoverGarlic.PRIMARY_DELAY, and one it takes ends this at once.
    OUTAGE_BACKOFF = 600

    def __init__(self, server=None, key=None, proxy=None):
        self.server = (server or DEFAULT_SERVER).rstrip('/')
        self.key = key or None                  # the worker key: from the sign-in (engine/app.py), None while signed out
        self.proxy = proxy if proxy is not None else self.detect_proxy()
        # on Windows the curl Windows ships: a curl.exe in the current folder, which Windows would look in first, must never run
        self.curl = (os.path.join(os.environ.get('SystemRoot') or r'C:\Windows', 'System32', 'curl.exe') if os.name == 'nt'
                     else shutil.which('curl') or 'curl')
        self.limited_until = 0.0                # time.monotonic() until which GarlicSaves said it is limiting requests
        self.queue_busy_until = 0.0             # time.monotonic() until which the backup goes first (a job stayed queued)
        self._queue_lock = threading.Lock()     # queue_busy_until is shared by every job that uses this sign-in
        self.stop = None                        # a threading.Event that cancels a wait for a save job (engine/app.py CANCEL)
        self.refused_key = None                 # the key GarlicSaves turned down in its latest answer (KeyDisabled)
        self.health = Health()                  # how it has been answering lately, from these requests' timings
        self._qstats_lock = threading.Lock()
        self._qstats = {'at': 0.0, 'data': None}

    @staticmethod
    def detect_proxy():
        p = urllib.request.getproxies()
        v = p.get('https') or p.get('http') or ''
        if v and '://' not in v:
            v = 'http://' + v
        return v

    HEAD = re.compile(rb'HTTP/[^\r\n]*\r?\n(?:[^\r\n]+\r?\n)*\r?\n')    # a response's status line and headers

    def _curl(self, args, timeout=320, key=True, data=None, stall=None):
        """Run curl. Returns (HTTP status, headers, body), the headers a dict with lower-case names. curl prints each
        response's headers (-D -; a proxy's CONNECT answer or a 100 Continue comes before the real one), then the body
        unless -o sends it to a file, then the status (-w). Without -f an HTTP error comes back like any other answer.
        The worker key (sent unless key is False: the sign-in's own requests) and a request body (data) go to curl on its
        standard input (-K -), never on its command line, which other users of the computer can read; -q keeps a
        ~/.curlrc out. Without a key NotSignedIn is raised before anything is sent. A curl failure raises
        NetworkError('network: ...'). stall: seconds with no byte moving before curl gives up (save jobs), with a
        CONNECT_TIMEOUT to connect."""
        conf, k = [], None
        if key:
            k = self.key
            if not valid_key(k):
                raise NotSignedIn()
            conf.append('header = "X-Worker-Key: %s"' % k)
        if data is not None:
            conf.append('data-raw = "%s"' % data.replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n'))
        cmd = [self.curl, '-q', '-sS', '-m', str(timeout if stall else timeout - 10), '-D', '-', '-w', r'\n%{http_code}', '-K', '-']
        if stall:
            cmd += ['--connect-timeout', str(min(self.CONNECT_TIMEOUT, timeout)), '--speed-limit', '1', '--speed-time', str(int(stall))]
        if self.proxy:
            cmd += ['-x', self.proxy]
        cmd += args
        try:
            r = subprocess.run(cmd, input=''.join(c + '\n' for c in conf).encode('utf-8'), capture_output=True,
                               timeout=timeout + 5, creationflags=NOWIN, env=curl_env())
        except subprocess.TimeoutExpired:
            raise NetworkError('network: no answer in %g s' % timeout) from None
        if r.returncode != 0:
            err = r.stderr.decode('utf-8', 'replace').strip()
            raise NetworkError('network: ' + (err.replace(k, '<worker key>') if k else err)[:200])
        out, _, code = r.stdout.rpartition(b'\n')
        headers, m = {}, self.HEAD.match(out)
        while m:                                # the last response's headers count
            headers = {}
            for line in m.group(0).splitlines()[1:]:
                name, colon, value = line.partition(b':')
                if colon:
                    headers[name.strip().lower().decode('latin-1')] = value.strip().decode('latin-1')
            out = out[m.end():]; m = self.HEAD.match(out)
        return (int(code) if code.strip().isdigit() else 0), headers, out

    def _refusal(self, status, headers, body):
        """Raise the GarlicRefused an answer stands for: RateLimited (429, which also starts limited()), KeyDisabled (401,
        or a 403 from GarlicSaves' API, which answers in JSON; a Cloudflare 403 page isn't about the key; it also marks
        the key refused()) or BadRequest (400). Any other answer returns; a 2xx clears refused()."""
        if status == 429:
            wait = retry_after(headers.get('retry-after'))
            self.limited_until = time.monotonic() + (RATE_WINDOW if wait is None else wait)
            raise RateLimited(status, wait)
        if status == 401 or status == 403 and _json_object(body):
            # A non-JSON HTML 401 (e.g. a web-session-only route like /api/upload/init or a proxy/Cloudflare page)
            # is not an API key revocation — don't lock out a valid worker/Priority key.
            if status == 401:
                ctype = (headers.get('content-type') or '').lower()
                low_head = body[:256].lstrip().lower()
                if 'text/html' in ctype or low_head.startswith((b'<!doctype html', b'<html')):
                    return
            # A 403 saying the free queue is closed or on cooldown is a queue gate, NOT a broken/revoked sign-in key
            if status == 403:
                low = body.decode('utf-8', 'ignore').lower()
                if any(k in low for k in ('free_queue', 'free queue', 'queue_closed', 'queue closed', 'cooldown',
                                          'priority only', 'priority_only', 'free_disabled', 'free disabled')):
                    wait = retry_after(headers.get('retry-after'))
                    if wait is None:
                        try:
                            obj = json.loads(body)
                            for rk in ('free_queue_reopen_in', 'reopen_in', 'retry_after'):
                                rv = obj.get(rk)
                                if isinstance(rv, (int, float)) and not isinstance(rv, bool) and rv > 0:
                                    wait = int(rv)
                                    break
                        except Exception:
                            pass
                    raise FreeQueueClosed(status, wait, cooldown=('cooldown' in low))
            self.refused_key = self.key
            raise KeyDisabled(status)
        if status == 400:
            raise BadRequest(status)
        if 200 <= status < 300:
            self.refused_key = None

    def limited(self):
        """Whether a rate limit GarlicSaves announced is still on."""
        return time.monotonic() < self.limited_until

    def limit_left(self):
        """Whole seconds until that rate limit is over (at least 1), or 0 when none is on."""
        left = self.limited_until - time.monotonic()
        return max(1, int(left + 0.999)) if left > 0 else 0

    def refused(self):
        """Whether GarlicSaves turned down the worker key in use (HTTP 401, or a 403 from its API) in its latest answer
        to a request that carried it: the sign-in was turned off or has expired, or that job is turned off for it."""
        return self.key is not None and self.refused_key == self.key

    def _json(self, args, **kw):
        status, headers, body = self._curl(args, **kw)
        self._refusal(status, headers, body)
        if 500 <= status <= 599:
            raise Unavailable(status)
        try:
            return json.loads(body)
        except ValueError:                      # only the status and type: a page from a proxy can quote this computer's address
            raise GarlicError('bad response: HTTP %d, %s' % (status, headers.get('content-type', 'no content type')[:40]))

    QUEUE_STATS_TTL = 15.0
    QUEUE_STATS_FORCE_MIN = 4.0

    def queue_stats(self, force=False):
        """Read GarlicSaves' public /api/v1/stats queue & worker telemetry (cached 15s, no auth key sent)."""
        now = time.monotonic()
        with self._qstats_lock:
            cached = self._qstats['data']
            age = now - self._qstats['at']
            if cached is not None and age < (self.QUEUE_STATS_FORCE_MIN if force else self.QUEUE_STATS_TTL):
                return dict(cached, ageSec=int(max(0, age)))
        try:
            status, _, body = self._curl([self.server + '/api/v1/stats'], timeout=18, key=False)
            if not 200 <= status < 300:
                raise GarlicError('stats HTTP %d' % status)
            raw = json.loads(body)
            if not isinstance(raw, dict):
                raise GarlicError('stats not a dict')
            def _int(v, default=0):
                try:
                    return max(0, int(v))
                except (TypeError, ValueError):
                    return default
            def _flt(v, default=0.0):
                try:
                    f = float(v)
                    return f if f == f and f >= 0 else default
                except (TypeError, ValueError):
                    return default
            queued = _int(raw.get('queued'))
            free_q = _int(raw.get('free_queued'), queued)
            free_run = _int(raw.get('free_running'))
            prio_q = _int(raw.get('priority_queued'))
            prio_run = _int(raw.get('priority_running'))
            workers = _int(raw.get('workers_online'))
            online = _int(raw.get('online_now'))
            st = raw.get('stats') if isinstance(raw.get('stats'), dict) else {}
            ppr_per_min = round(_flt(st.get('ppr_submissions_per_min')), 1)
            save_per_min = round(_flt(st.get('save_submissions_per_min')), 1)
            spm = round(_flt(st.get('spm')), 1)
            ppr_op = next((x for x in (raw.get('op_stats') or []) if isinstance(x, dict) and x.get('operation') == 'ppr_derive'), {})
            ppr_done = _int(ppr_op.get('done'))
            free_closed = bool(raw.get('free_queue_closed'))
            free_cooldown = bool(raw.get('free_queue_cooldown'))
            free_reopen = _int(raw.get('free_queue_reopen_in'))
            ppr_fail = _int(ppr_op.get('failed'))
            ppr_total = _int(ppr_op.get('total'))
            ppr_active = max(0, ppr_total - ppr_done - ppr_fail) if ppr_total else free_q
            ppr_rate = str(ppr_op.get('rate') or '')
            total_ahead = free_q + prio_q
            prio_est_wait = 0 if prio_q == 0 else round(prio_q / max(spm / 60.0, 1.0 / 20.0))
            active_workers = workers if workers > 0 else (free_run + prio_run)
            if active_workers <= 0 and spm <= 0:
                level = 'offline'
                prio_level = 'offline'
                est_wait = None
            else:
                prio_level = 'ready' if prio_q <= 5 else 'busy' if prio_q <= 15 else 'overloaded'
                if free_closed:
                    level = 'closed'
                    est_wait = None
                elif free_cooldown:
                    level = 'cooldown'
                    est_wait = free_reopen if free_reopen > 0 else None
                else:
                    est_wait = 0 if total_ahead == 0 else (round(total_ahead / (spm / 60.0)) if spm > 0 else None)
                    level = 'ready' if total_ahead <= 5 else 'busy' if total_ahead <= 25 else 'overloaded'
            can_key = (active_workers > 0 or spm > 0) and not free_closed and not free_cooldown and (total_ahead <= 5 or (est_wait is not None and est_wait < 25))
            data = {
                'ok': True,
                'queued': queued,
                'freeQueued': free_q,
                'freeRunning': free_run,
                'freeQueueClosed': free_closed,
                'freeQueueCooldown': free_cooldown,
                'freeQueueReopenIn': free_reopen,
                'freeOpen': (active_workers > 0 or spm > 0) and not free_closed and not free_cooldown,
                'priorityOpen': active_workers > 0 or spm > 0,
                'priorityQueued': prio_q,
                'priorityRunning': prio_run,
                'workersOnline': workers,
                'onlineNow': online,
                'pprActive': ppr_active,
                'pprPerMin': ppr_per_min,
                'savePerMin': save_per_min,
                'pprRate': ppr_rate,
                'spm': spm,
                'estWaitSec': est_wait,
                'priorityEstWaitSec': prio_est_wait,
                'level': level,
                'priorityLevel': prio_level,
                'canKeyInTime': can_key,
                'fetchedAt': int(time.time()),
                'ageSec': 0,
            }
            with self._qstats_lock:
                self._qstats['at'] = time.monotonic()
                self._qstats['data'] = data
            return dict(data)
        except Exception:
            with self._qstats_lock:
                if self._qstats['data'] is not None:
                    return dict(self._qstats['data'], stale=True, ageSec=int(max(0, time.monotonic() - self._qstats['at'])))
            return {'ok': False}

    def reachable(self):
        try:
            # Probe the public API, not the website: garlicsaves.com's home page sits behind a Cloudflare browser
            # challenge (HTTP 403) that a program can't pass, while /api/v1/stats answers 200 when the service is up
            cmd = [self.curl, '-sS', '-m', '10', '-o', os.devnull, '-w', '%{http_code}']
            if self.proxy:
                cmd += ['-x', self.proxy]
            r = subprocess.run(cmd + [self.server + '/api/v1/stats'], stdin=subprocess.DEVNULL, capture_output=True, timeout=15, creationflags=NOWIN, env=curl_env())
            code = r.stdout.strip()
            if code == b'200':
                return True
            if r.returncode == 0 and code.isdigit() and int(code) < 500 and code not in (b'403', b'429'):
                return True         # a custom server without /stats: it answered (401, 404, 405...) so it is up
            return False
        except Exception:
            return False

    # How often a job's status is checked: every 1.5 s at first, then less often the longer it has waited in the queue,
    # since a long wait means a long queue at GarlicSaves, where every check is one more request to answer. At most every
    # 5 s. Once a worker has the job (running) it is checked every RUNNING_EVERY seconds whatever it waited: an encrypt
    # takes seconds on a worker, so a slow check there only adds to the wait (1.51.0: up to 5 s more).
    CHECK_EVERY = ((30, 1.5), (120, 3.0), (None, 5.0))     # (while it has waited less than so many seconds, check every)
    RUNNING_EVERY = 1.5
    # How long one request of a save job may take (1.51.0; before, a status check could hang for 60 s and sending a save
    # for 310 s, four times each, before the backup was asked). A request that moves no byte for STALL_TIME seconds is
    # given up (curl --speed-limit/--speed-time), so a slow upload of a big save still goes through, a hung one doesn't.
    # 1.53.0 (speed): a status check gets 10 s (it answers in well under one; 20 before) and a request moving nothing is
    # given up after 15 s (30 before), so a GarlicSaves that hangs hands the job to the backup sooner.
    CONNECT_TIMEOUT = 10        # seconds to connect
    POLL_TIMEOUT = 10           # seconds for a status check in all
    SEND_TIMEOUT = 320          # seconds for sending a save (the job's request) or downloading a result in all
    STALL_TIME = 15             # seconds with nothing moving before a request is given up
    DOWN_WAITS = (3, 6, 9)      # seconds between the tries after a 5xx or no answer (DOWN_TRIES tries in all)

    def check_every(self, waited, running=False):
        """Seconds until the next status check of a job that has waited `waited` seconds (CHECK_EVERY), or RUNNING_EVERY
        once a worker has it."""
        if running:
            return self.RUNNING_EVERY
        return next(every for until, every in self.CHECK_EVERY if until is None or waited < until)

    def queue_busy(self):
        """Whether recent save jobs suggest asking the backup first, while this sign-in is usable."""
        with self._queue_lock:
            until = self.queue_busy_until
        return valid_key(self.key) and not self.refused() and time.monotonic() < until

    def set_queue_busy(self, busy, seconds=None):
        """Prefer the backup for QUEUE_BACKOFF seconds from now (a job stayed queued and the backup did it; `seconds`
        for another span, OUTAGE_BACKOFF after GarlicSaves didn't answer), or not."""
        with self._queue_lock:
            self.queue_busy_until = time.monotonic() + (self.QUEUE_BACKOFF if seconds is None else seconds) if busy else 0.0

    def _stopped(self, stop=None):
        """Raise Cancelled when the user cancelled (self.stop) or this one job was called off (stop: FailoverGarlic's
        race, once the other service's result is used)."""
        for ev in (self.stop, stop):
            if ev is not None and ev.is_set():
                raise Cancelled()

    def _pause(self, seconds, stop=None):
        """Sleep between status checks or tries; raises Cancelled at once when stop or self.stop is set."""
        if stop is None:
            if self.stop is None:
                time.sleep(seconds)
            elif self.stop.wait(seconds):
                raise Cancelled()
            return
        end = time.monotonic() + seconds
        while True:
            self._stopped(stop)
            left = end - time.monotonic()
            if left <= 0:
                return
            stop.wait(min(left, 0.25))  # both events are looked at, at least four times a second

    @staticmethod
    def _queue_info(j):
        """Where a queued job stands, when GarlicSaves says: (position, ETA in seconds), each None when it doesn't. Its
        worker API (/api/v1/jobs/<id>) gave neither as of 1.51.0 (GarlicTransfer reads only status, error and logs); a
        later one may, under any of these names. Only whole numbers from 0 and up are taken."""
        def num(*keys, high):
            for k in keys:
                v = j.get(k)
                if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or not 0 <= v <= high:
                    continue
                return int(v)
            return None
        return (num('queue_position', 'position', 'queuePosition', high=100000),
                num('eta_seconds', 'eta', 'etaSeconds', 'estimated_wait', high=86400))

    def _wait(self, job_id, timeout=None, on_status=None, stop=None, on_progress=None, on_trouble=None):
        """Return the completed job. stop: this job is called off (Cancelled). on_progress(info), when given, hears each
        answer: {'job', 'status', 'waited' (seconds since it was sent), 'running' (seconds on a worker, or None),
        'position', 'eta'}. on_trouble(error) hears each 5xx or missing answer before it is asked again."""
        timeout = self.SAVE_JOB_TIMEOUT if timeout is None else timeout
        t0 = time.monotonic()
        deadline = t0 + timeout
        last, down, queued, ran = None, 0, True, None

        def given_up():                         # for the status pill: a job that never left the queue, or got no answer
            if queued:
                self.health.job(time.monotonic() - t0, left_queue=False)

        while (remaining := deadline - time.monotonic()) > 0:
            self._stopped(stop)
            try:
                j = self._json([self.server + '/api/v1/jobs/' + job_id], timeout=min(self.POLL_TIMEOUT, max(1, remaining)),
                               stall=self.STALL_TIME)
                # an answer about another job (a cache or proxy mixing answers up) is no answer about this one
                other = j.get('job_id') if isinstance(j, dict) else None
                if not isinstance(j, dict) or isinstance(other, str) and other and other != job_id:
                    raise NetworkError('network: an answer about another job')
            except (Unavailable, NetworkError) as e:    # the job may still be running: asked again, as _submit asks
                down += 1
                if down == DOWN_TRIES:
                    given_up()
                    raise
                if on_trouble:
                    on_trouble(e)
                if on_status and isinstance(e, NetworkError):
                    on_status('no answer from GarlicSaves, asking again')
                self._pause(min(self.DOWN_WAITS[min(down, len(self.DOWN_WAITS)) - 1], max(0, deadline - time.monotonic())), stop)
                continue
            down = 0
            if j.get('status') != last and on_status:
                on_status(j.get('status'))
            last = j.get('status')
            now = time.monotonic()
            waited = now - t0
            if queued and last not in (None, 'queued', 'pending'):
                queued = False                  # a worker has it: how long it waited in the queue
                ran = now
                self.set_queue_busy(False)
                self.health.job(waited)
            if on_progress:
                pos, eta = self._queue_info(j) if queued else (None, None)
                on_progress({'job': job_id, 'status': last, 'waited': waited, 'running': None if ran is None else now - ran,
                             'position': pos, 'eta': eta})
            if last == 'done':
                return j
            if last == 'failed':
                raise JobFailed(j.get('error') or 'job failed')
            self._pause(min(self.check_every(waited, not queued), max(0, deadline - time.monotonic())), stop)
        given_up()
        raise JobTimedOut('the save job timed out after %g s' % timeout)

    CHUNK_SIZE = 10 * 1024 * 1024
    CHUNK_RETRIES = 3

    def _upload_chunks(self, file_path, filename, stop=None, on_trouble=None):
        """Chunk files larger than 10 MiB through GarlicSaves' upload API with per-chunk retries (PR #357).
        Returns the upload_id, or None when /api/upload/init does not accept API-key auth (e.g. Priority gsp_ keys
        getting a Flask HTML 401) so _submit can fall back cleanly to direct multipart upload on /api/v1/jobs."""
        size = os.path.getsize(file_path)
        status, headers, body = self._curl(
            ['-X', 'POST', self.server + '/api/upload/init',
             '-H', 'Content-Type: application/json', '-H', 'Accept: application/json'],
            data=json.dumps({'filename': filename, 'total_size': size, 'chunk_size': self.CHUNK_SIZE}),
            timeout=self.SEND_TIMEOUT, stall=self.STALL_TIME,
        )
        if status in (401, 403, 404, 405):
            # Do not mark self.refused_key here: /api/upload/init may require a browser session cookie rather than
            # X-Worker-Key. Falling back to POST /api/v1/jobs lets the real API endpoint validate the key.
            return None
        self._refusal(status, headers, body)
        if 500 <= status <= 599:
            raise Unavailable(status)
        try:
            init = json.loads(body)
        except ValueError:
            return None
        upload_id = init.get('upload_id') if isinstance(init, dict) else None
        if not upload_id:
            return None
        with open(file_path, 'rb') as source:
            index = 0
            while True:
                chunk = source.read(self.CHUNK_SIZE)
                if not chunk:
                    break
                last = None
                for attempt in range(1, self.CHUNK_RETRIES + 1):
                    self._stopped(stop)
                    if self.limited():
                        raise RateLimited(429, self.limit_left())
                    temporary = tempfile.NamedTemporaryFile(delete=False)
                    try:
                        with temporary as output:
                            output.write(chunk)
                        try:
                            self._json(
                                ['-X', 'POST', self.server + '/api/upload/%s/chunk/%d' % (upload_id, index),
                                 '-H', 'Content-Type: application/octet-stream', '--data-binary', '@' + temporary.name],
                                timeout=self.SEND_TIMEOUT, stall=self.STALL_TIME,
                            )
                            last = None
                            break
                        except (RateLimited, GarlicRefused):
                            raise
                        except GarlicError as e:
                            last = e
                    finally:
                        try:
                            os.unlink(temporary.name)
                        except OSError:
                            pass
                    if last is None:
                        break
                    if attempt < self.CHUNK_RETRIES:
                        if on_trouble and isinstance(last, (Unavailable, NetworkError)):
                            on_trouble(last)
                        self._pause(self.DOWN_WAITS[min(attempt - 1, len(self.DOWN_WAITS) - 1)], stop)
                if last is not None:
                    raise last
                index += 1
        self._json(
            ['-X', 'POST', self.server + '/api/upload/%s/complete' % upload_id],
            timeout=self.SEND_TIMEOUT, stall=self.STALL_TIME,
        )
        return upload_id

    def _submit(self, fields, file_path, filename, stop=None, on_trouble=None):
        if self.limited():                      # a rate limit GarlicSaves announced is still on: nothing goes out (issue #49)
            raise RateLimited(429, self.limit_left())
        fields = dict(fields)
        chunked = os.path.getsize(file_path) > self.CHUNK_SIZE
        if chunked:
            upload_id = self._upload_chunks(file_path, filename, stop, on_trouble)
            if upload_id:
                fields['upload_ids'] = json.dumps([upload_id])
            else:
                chunked = False
        args = ['-X', 'POST', self.server + '/api/v1/jobs']
        for k, v in fields.items():
            args += ['--form-string', '%s=%s' % (k, v)]
        if not chunked:
            args += ['-F', 'files=@%s;filename=%s;type=application/octet-stream' % (Path(file_path).as_posix(), filename)]
        last = None
        # Cloudflare sometimes answers 5xx: retry. Not a refusal, which would only be refused again and count against the
        # key's limit. A 5xx to the last try too ends it with Unavailable.
        for attempt in range(DOWN_TRIES):
            self._stopped(stop)
            try:
                j = self._json(args, timeout=self.SEND_TIMEOUT, stall=self.STALL_TIME)
                if j.get('job_id'):
                    return j['job_id']
                last = GarlicError(j.get('error') or 'no job id')
            except GarlicRefused:
                raise
            except GarlicError as e:
                last = e
            if attempt == DOWN_TRIES - 1:
                break
            if on_trouble and isinstance(last, (Unavailable, NetworkError)):
                on_trouble(last)
            self._pause(self.DOWN_WAITS[min(attempt, len(self.DOWN_WAITS) - 1)], stop)
        raise last

    def _result(self, job_id, path, stop=None):
        """Download a finished job's result to path. A 5xx or no answer at all is tried again, up to DOWN_TRIES tries in
        all, as a status check is; then, or at any other HTTP error, it raises (a refusal as its GarlicRefused, a 5xx as
        Unavailable, no answer as NetworkError) and leaves no file."""
        for attempt in range(1, DOWN_TRIES + 1):
            self._stopped(stop)
            try:
                return self._fetch_result(job_id, path)
            except (Unavailable, NetworkError):
                if attempt == DOWN_TRIES:
                    raise
                self._pause(self.DOWN_WAITS[min(attempt, len(self.DOWN_WAITS)) - 1], stop)

    def _fetch_result(self, job_id, path):
        """One try of _result."""
        try:
            status, headers, _ = self._curl([self.server + '/api/v1/jobs/%s/result' % job_id, '-o', path],
                                            timeout=self.SEND_TIMEOUT, stall=self.STALL_TIME)
        except NetworkError:
            try:
                os.remove(path)                 # a part of the file curl had written
            except OSError:
                pass
            raise
        if 200 <= status < 300:
            self.refused_key = None
            return
        body = b''
        try:
            with open(path, 'rb') as f:
                body = f.read(4096)
            os.remove(path)
        except OSError:
            pass
        self._refusal(status, headers, body)
        if 500 <= status <= 599:
            raise Unavailable(status)
        raise GarlicError('result: HTTP %d' % status)

    def _job(self, fields, src, filename, on_status, stop, on_progress, on_trouble):
        """Send one save job and wait for it to finish; its job ID."""
        if on_progress:
            on_progress({'job': None, 'status': 'sending', 'waited': 0.0, 'running': None, 'position': None, 'eta': None})
        jid = self._submit(fields, src, filename, stop=stop, on_trouble=on_trouble)
        self._wait(jid, on_status=on_status, stop=stop, on_progress=on_progress, on_trouble=on_trouble)
        self._stopped(stop)                     # called off meanwhile: its result is never downloaded
        return jid

    def decrypt(self, image_path, out_dir, on_status=None, *, stop=None, on_progress=None, on_trouble=None):
        """Encrypted image -> extracted into out_dir; returns the top-level folder. stop, on_progress and on_trouble: see
        _wait (FailoverGarlic's race passes them)."""
        jid = self._job({'operation': 'decrypt', 'include_sce_sys': 'true', 'platform': 'ps5'}, image_path,
                        os.path.basename(image_path), on_status, stop, on_progress, on_trouble)
        z = os.path.join(out_dir, os.path.basename(image_path) + '.zip')
        os.makedirs(out_dir, exist_ok=True)
        self._result(jid, z, stop)
        try:
            with zipfile.ZipFile(z) as zf:
                infos = zf.infolist()
                if not infos:
                    raise BadResult('decrypt result is empty')
                for i in infos:                             # guard against path traversal
                    n = i.filename.replace('\\', '/')
                    if n.startswith('/') or '..' in n.split('/') or ':' in n:
                        raise GarlicError('unsafe archive')
                zf.extractall(out_dir)
                top = infos[0].filename.split('/')[0]
        except zipfile.BadZipFile:
            raise BadResult('decrypt result is not a ZIP') from None
        finally:
            try:
                os.remove(z)
            except OSError:
                pass
        return os.path.join(out_dir, top)

    def _image_result(self, op, z, out_path):
        """An encrypt or resign result (a ZIP of one file, the image) -> the image at out_path. BadResult when it is
        anything else."""
        try:
            with zipfile.ZipFile(z) as zf:
                files = [i for i in zf.infolist() if not i.is_dir()]
                if len(files) != 1:
                    raise BadResult('unexpected %s result' % op)
                data = zf.read(files[0])
        except zipfile.BadZipFile:
            raise BadResult('%s result is not a ZIP' % op) from None
        finally:
            try:
                os.remove(z)
            except OSError:
                pass
        if len(data) < 0x1000 or data[:2] == b'PK':
            raise BadResult('%s result is not a save image' % op)
        with open(out_path, 'wb') as f:
            f.write(data)
        return out_path

    def encrypt(self, workspace_zip, account_id_hex, out_path, on_status=None, *, stop=None, on_progress=None,
                on_trouble=None):
        jid = self._job({'operation': 'encrypt', 'account_id': account_id_hex, 'platform': 'ps5'}, workspace_zip,
                        'workspace.zip', on_status, stop, on_progress, on_trouble)
        z = out_path + '.zip'
        self._result(jid, z, stop)
        return self._image_result('encrypt', z, out_path)

    def resign(self, image_path, account_id_hex, out_path, on_status=None, *, stop=None, on_progress=None, on_trouble=None):
        """An encrypted save image -> the same save signed for another PSN account (GarlicSaves' resign job), written to
        out_path. account_id_hex is in the order param.sfo stores it, the same as encrypt takes."""
        jid = self._job({'operation': 'resign', 'account_id': account_id_hex, 'platform': 'ps5'}, image_path,
                        os.path.basename(image_path), on_status, stop, on_progress, on_trouble)
        z = out_path + '.zip'
        self._result(jid, z, stop)
        return self._image_result('resign', z, out_path)

    # ---- the sign-in: GarlicSaves' device authorisation ----
    def _device(self, path, obj):
        """POST obj as JSON to one of GarlicSaves' device endpoints, without the worker key. Returns (HTTP status,
        headers, the answer when it is a JSON object, else None). No answer at all raises SignInError('unreachable')."""
        try:
            status, headers, body = self._curl(['-X', 'POST', '-H', 'Content-Type: application/json', '-H', 'Accept: application/json',
                                                self.server + path], timeout=40, key=False, data=json.dumps(obj))
        except (GarlicError, subprocess.SubprocessError, OSError):   # curl's own words can name this computer's address
            raise SignInError('unreachable') from None
        if not 100 <= status <= 599:
            raise SignInError('unreachable')
        try:
            ans = json.loads(body)
        except ValueError:
            ans = None
        return status, headers, ans if isinstance(ans, dict) else None

    def sign_in(self, on_code, stop, name=DEVICE_NAME, limit=None, clock=time.monotonic):
        """Sign this installation in to GarlicSaves, as GarlicTransfer 0.4.0 does (electron/device_auth.cjs): ask for a
        code (POST /api/v1/device/code with the installation's name), hand it to on_code(user_code, verification_uri,
        seconds left) for the user to enter on GarlicSaves, then check (POST /api/v1/device/token) every
        max(SIGNIN_EVERY, interval) seconds until they approve it: authorization_pending (HTTP 202) waits on, HTTP 429
        slows down. Gives up after `limit` seconds (SIGNIN_LIMIT) or when the code expires, whichever is sooner.
        stop: a threading.Event that cancels it. Returns {'worker_key', 'installation_id', 'username'}, every field
        checked; anything else raises SignInError. Of GarlicSaves' answers nothing but those fields is kept or shown."""
        limit = SIGNIN_LIMIT if limit is None else limit
        start = clock()
        status, headers, ans = self._device('/api/v1/device/code', {'name': str(name)[:64]})
        if not 200 <= status < 300:
            raise SignInError('rate_limited' if status == 429 else 'unavailable' if status >= 500 else 'bad_answer', status)
        a = ans or {}
        dc, uc, link = a.get('device_code'), a.get('user_code'), a.get('verification_uri')
        expires, interval = _seconds(a, 'expires_in', 1, 86400, SIGNIN_LIMIT), _seconds(a, 'interval', 0, 3600, SIGNIN_EVERY)
        if (ans is None or not isinstance(dc, str) or not DEVICE_CODE_RE.fullmatch(dc) or not isinstance(uc, str)
                or not USER_CODE_RE.fullmatch(uc) or not isinstance(link, str) or not link or expires is None or interval is None):
            raise SignInError('bad_answer', status)
        if not web_link(link):                  # never opened, never shown: javascript:, file:, a user name before the host...
            raise SignInError('bad_link', status)
        deadline = min(start + limit, clock() + expires)
        on_code(uc, link, max(0.0, deadline - clock()))
        interval, misses = max(SIGNIN_EVERY, interval), 0
        while True:
            if stop.wait(max(0.0, min(interval, deadline - clock()))):
                raise SignInError('cancelled')
            if clock() >= deadline:
                raise SignInError('expired')
            try:
                status, headers, ans = self._device('/api/v1/device/token', {'device_code': dc})
            except SignInError:                 # no answer this time
                misses += 1
                if misses >= SIGNIN_MISSES:
                    raise
                continue
            if stop.is_set():
                raise SignInError('cancelled')
            word = _word(ans)
            if status == 429 or word in SLOW_DOWN:  # wait longer from now on: 5 s more (RFC 8628), or what Retry-After asks
                interval, misses = max(interval + SIGNIN_SLOWER, retry_after(headers.get('retry-after')) or 0), 0
                continue
            if status >= 500:
                misses += 1
                if misses >= SIGNIN_MISSES:
                    raise SignInError('unavailable', status)
                continue
            misses = 0
            if word in PENDING:
                continue
            if 200 <= status < 300 and word == 'authorized':
                return _credentials(ans, status)
            if word in EXPIRED or status == 410:
                raise SignInError('expired', status)
            if word in DENIED or status == 403 and ans is not None:
                raise SignInError('refused', status)
            raise SignInError('bad_answer', status)

    # ---- transfer key derivation ----
    # GarlicSaves hands its queued jobs to worker consoles oldest first, and has no way to call a job off. So a second
    # request for the same keys can't be answered before a first one that is still queued: it only waits behind it, and
    # later a worker derives keys nobody waits for, while the queue is at its longest. A second request therefore goes out
    # only when the first has been on a worker (running) for HEDGE_AFTER seconds, a slow console, or ended without keys
    # (failed, or its request got no answer: then RETRY_AFTER seconds later), and never once HEDGE_LAST seconds have gone,
    # when its keys couldn't come in time. Before 1.37.2 a second request went out at 7 s and a third at 14 s, queued or not.
    HEDGES, HEDGE_AFTER, HEDGE_LAST, RETRY_AFTER = 2, 7, 20, 3
    # A request or a status check that GarlicSaves doesn't answer at all (the connection opens and nothing comes back)
    # is another matter. It used to be waited on for 30 s, which is as long as the PS5 waits for its keys, so one silent
    # request lost the whole try: "could not reach GarlicSaves (no keys after 30 s, 1 request)" and NW-102254-4 on the
    # PS5, while the next request would have had keys in a second (PR #173). Now a request with no answer after ANSWER
    # seconds is sent again RESEND_AFTER seconds later, and up to SILENT such silent requests don't count towards HEDGES.
    # A silent request stays open, though: it may have made a job all the same (a slow link, a slow GarlicSaves), and if
    # its answer comes late that job is checked like any other, not left in the queue for nobody. Once GarlicSaves has
    # answered any request of the derivation, every request counts again (an open one may be in its queue), so silent
    # requests are only replaced while nothing at all comes back. No request is sent again with less than ANSWER seconds
    # left, when its keys couldn't come in time. At most HEDGES + SILENT requests in all. An HTTP error (5xx) is an
    # answer: it counts and waits RETRY_AFTER, as before. A status check is given up after ANSWER seconds and asked again
    # at the next POLL: its job goes on at GarlicSaves.
    ANSWER, RESEND_AFTER, SILENT = 5, 0.5, 2
    POLL = 1.0                  # base poll interval; adaptive backoff below avoids rate-limiting long queue waits
    TICK = 0.25                 # seconds between two looks at how the requests are doing
    DERIVE_LIMIT = 300          # wait up to 5 min while the PS5 socket stays open (still_waiting stops early on close/cancel)
    STATUSES = ('queued', 'running', 'done', 'failed')     # a job's statuses on GarlicSaves, in order

    def derive(self, client_hex, server_hex, timeout=None, on_request=None, on_status=None, wanted=None, on_progress=None):
        """The transfer keys for one connection: a ppr_derive job on GarlicSaves, and at most one more when the first is
        slow on its worker or ends without keys (see HEDGES above). While GarlicSaves answers none of them, a request with
        no answer after ANSWER seconds is sent again, up to SILENT times, without counting as one of those two, and stays
        open: a late answer's job is checked too (see ANSWER above). Gives up after `timeout` seconds in all (DERIVE_LIMIT),
        or as soon as wanted() says nobody waits for the keys any more (the transfer code stopped waiting): then no
        request goes on asking. A status check that gets no answer doesn't end its request: the job goes on at GarlicSaves,
        so it is asked about again. Once a request is refused no other goes out, and while a rate limit is known
        (limited()) none does; the refusal is raised once no other request is waited on.
        on_request() is called as each request goes out. on_status(n, status, retry_after) is told what became of
        request n (0, 1, ...): each job status seen ('queued', 'running', 'done', 'failed'), 'network' when a request or a
        check got no usable answer, or the refusal's reason ('rate_limited' with the seconds GarlicSaves asked to wait or
        None, 'key_disabled', 'bad_request'). Without a worker key it raises NotSignedIn and sends nothing."""
        if not self.key:
            raise NotSignedIn()
        if self.limited():                      # a rate limit GarlicSaves announced is still on: nothing goes out (issue #49)
            left = self.limit_left()
            if on_status:
                on_status(0, 'rate_limited', left)
            raise RateLimited(429, left)
        start = time.monotonic()
        deadline = start + (self.DERIVE_LIMIT if timeout is None else timeout)
        result = {}; done = threading.Event(); stop = threading.Event(); lock = threading.Lock()
        reqs = []                               # per request: when it went out, its last status and since when, whether it ended

        def tell(n, status, retry_after=None, pos=None, eta=None):
            with lock:
                r, now = reqs[n], time.monotonic()
                if status != r['status']:
                    r['status'], r['since'] = status, now
                if status == 'running' and r['running'] is None:
                    r['running'] = now
                elif status == 'queued':        # back in the queue (a worker failed it and GarlicSaves gave it to another)
                    r['running'] = None
                req_count = len(reqs)
            if on_status:
                on_status(n, status, retry_after)
            if on_progress:
                try:
                    on_progress({'status': status, 'position': pos, 'eta': eta, 'waited': round(now - start, 1),
                                 'limit': int(max(30, deadline - start)), 'requests': req_count, 'retryAfter': retry_after})
                except Exception:
                    pass

        def check(args):
            # a check doesn't outlast the derivation: curl's limit is the time left, at most ANSWER seconds (at least 1):
            # a check that gets no answer is asked again at the next POLL
            return self._json(args, timeout=min(self.ANSWER + 10, max(11, deadline - time.monotonic() + 10)))

        def one(n):
            try:
                answered = False
                try:
                    # waited on until the derivation ends (curl's limit is the time left plus a little, at most 30 s):
                    # after ANSWER seconds another may go out in its place, but a late answer's job is still used
                    j = self._json(['-X', 'POST', self.server + '/api/v1/jobs', '-F', 'operation=ppr_derive',
                                    '-F', 'client_value=' + client_hex, '-F', 'server_value=' + server_hex],
                                   timeout=min(40, max(11, deadline - time.monotonic() + 10)))
                    answered = True
                except NetworkError:            # no answer at all
                    raise
                except Exception:               # an HTTP error or a refusal is an answer
                    answered = True
                    raise
                finally:
                    with lock:
                        reqs[n]['answered'] = answered
                if stop.is_set():               # answered after the derivation ended: nobody waits for this job
                    return
                jid = j['job_id']
                pos, eta = self._queue_info(j)
                tell(n, j.get('status') if j.get('status') in self.STATUSES else 'queued', pos=pos, eta=eta)
                while True:
                    waited_so_far = time.monotonic() - start
                    # Gentle backoff when waiting in a long queue so status polls don't trigger 429 rate limits;
                    # unit tests that patch POLL < 0.5 keep their fast synthetic poll interval.
                    step_wait = self.POLL if self.POLL < 0.5 else (1.5 if waited_so_far < 15 else 2.5 if waited_so_far < 45 else 4.0)
                    if stop.wait(step_wait):
                        break
                    try:
                        info = check([self.server + '/api/v1/jobs/' + jid])
                        s = info.get('status') if isinstance(info, dict) else None
                        pos, eta = self._queue_info(info) if isinstance(info, dict) else (None, None)
                        if s == 'done':
                            tell(n, s)
                            if stop.is_set():   # the derivation has ended meanwhile: nobody takes these keys
                                return
                            r = check([self.server + '/api/v1/jobs/%s/result' % jid])
                            out = bytes.fromhex(r['key1'] + r['key2'] + r['nonce1'] + r['nonce2'])
                            if len(out) != 40:
                                raise GarlicError('derive: keys of the wrong length')
                            with lock:
                                result.setdefault('v', out)
                            done.set()
                            return
                    except (Unavailable, NetworkError):     # no answer this time: the job goes on, ask again
                        tell(n, 'network')
                        continue
                    if s in self.STATUSES:
                        tell(n, s, pos=pos, eta=eta)
                    if s == 'failed':
                        return
            except GarlicRefused as e:
                with lock:
                    result.setdefault('refused', e)
                tell(n, e.reason, e.retry_after)
            except Exception as e:
                with lock:
                    result.setdefault('err', repr(e))
                tell(n, 'network')
            finally:
                with lock:
                    reqs[n]['over'] = time.monotonic()
                    if 'refused' in result and all(r['over'] for r in reqs):
                        done.set()              # refused, and no other request left to wait for

        def send():
            with lock:
                n = len(reqs)
                now = time.monotonic()
                reqs.append({'sent': now, 'status': None, 'since': now, 'running': None, 'over': None, 'answered': None})
            if on_request:
                on_request()
            threading.Thread(target=one, args=(n,), daemon=True).start()

        def silent_since(r):
            """Since when request r has been silent (see ANSWER above): no answer after ANSWER seconds, or it ended without
            one. None when it was answered or may still be in time."""
            if r['answered']:
                return None
            since = r['sent'] + self.ANSWER
            return min(since, r['over']) if r['over'] else since

        def another(now):
            """'now' when a second request should go out now (see HEDGES above), 'later' while one still may, else None."""
            with lock:
                heard = any(r['answered'] for r in reqs)
                quiet = [] if heard else [s for s in map(silent_since, reqs) if s is not None and s <= now]
                if (len(reqs) - min(len(quiet), self.SILENT) >= self.HEDGES or now - start > self.HEDGE_LAST
                        or 'refused' in result or 'v' in result or self.limited()):
                    return None
                last = reqs[-1]
                since = silent_since(last) if not heard else None
                if since is not None and since <= now:  # nothing back from GarlicSaves at all: send it again
                    if deadline - now < self.ANSWER:
                        return None             # its keys couldn't come in time
                    return 'now' if now - since >= self.RESEND_AFTER else 'later'
                if last['over']:                # ended without keys (failed, or no usable answer to the request itself)
                    return 'now' if now - last['over'] >= self.RETRY_AFTER else 'later'
                return 'now' if last['running'] is not None and now - last['running'] >= self.HEDGE_AFTER else 'later'
        send()
        try:
            while not done.is_set():
                now = time.monotonic()
                if now >= deadline or (wanted is not None and not wanted()):
                    break
                more = another(now)
                if more == 'now':
                    send()
                else:
                    with lock:
                        over = all(r['over'] for r in reqs)
                    if over and more is None:   # every request ended without keys and none more may go out
                        break
                done.wait(min(self.TICK, max(0.01, deadline - now)))
        finally:
            stop.set()                          # the requests stop asking
        with lock:
            keys, refused, err = result.get('v'), result.get('refused'), result.get('err')
        if keys:
            return keys
        if refused:
            raise refused
        raise GarlicError('derive failed: ' + (err or 'timeout'))


def still_waiting(c):
    """Whether the other end of the relay connection c still waits for its keys: False once it has closed it (the
    transfer code stopped waiting, after 30 s) or the connection failed."""
    try:
        ready, _, _ = select.select([c], [], [], 0)
        return not ready or c.recv(1, socket.MSG_PEEK) != b''
    except (OSError, ValueError):
        return False


# Derivations that ended without keys for one of these reasons are about the sign-in or queue gate, not capacity
NOT_CAPACITY = ('rate_limited', 'key_disabled', 'bad_request', 'free_queue_closed')


class OracleRelay:
    """Local port: receives 32 bytes, returns 40. The transfer code in vendor/poc uses it as its local key oracle.
    Each derivation is kept in self.derivations and summed up in the log (timings, counts and reasons only). `wait` is
    how long the transfer code waits for its keys, so an answer after that is logged as too late. A derivation stops
    once the transfer code has stopped waiting for it (still_waiting), and its timing goes to the client's health.

    When GarlicSaves gave no keys in time BUSY_IN_A_ROW times in a row (no worker free, a slow worker, no answer), the
    relay asks it nothing for PAUSE seconds: the PS5 tries again by itself every half minute or so, and while
    GarlicSaves is that busy each try would only add a job to its queue that comes too late. A request that arrives
    meanwhile is held, unsent, until the pause is over (then asked for, if its asker still waits) or its asker gives up.
    A refusal (rate limit, key turned off) is handled by the client itself, and keys in time end the streak."""
    BUSY_IN_A_ROW, PAUSE = 2, 120
    FAILOVER_PRIMARY_WAIT = 12       # with a local worker set, how long to wait on GarlicSaves before the local one takes over
    # 1.52.0: with a fallback set, how long GarlicSaves has alone before the fallback is asked too, in parallel. Pairing's
    # PS5 gives up within seconds (a pairing failed with "could not reach GarlicSaves (no keys after 4 s, 2 requests)",
    # then EOFError), so the fallback starts at once when GarlicSaves' first request fails or is refused, and after
    # KEY_HEDGE_AFTER seconds when it is merely slow. The first keys to come are used.
    KEY_HEDGE_AFTER = 4
    TICK = 0.05

    def __init__(self, garlic, log=lambda m: None, wait=None, local=None, local_allowed=None, on_key_progress=None,
                 prefer_local=False):
        self.g = garlic; self.log = log; self.wait = wait
        self.local = local                      # a localworker.LocalWorker or relayworker.RelayWorker for key failover, or None
        self.local_allowed = local_allowed      # asked before each use of it (the user's backup setting), None: always
        self.on_key_progress = on_key_progress  # optional live ppr_derive queue/status callback for UI progress
        self.prefer_local = bool(prefer_local)  # True: try local/priority relay FIRST, fall back to GarlicSaves if signed in
        self.derivations = Derivations()
        self._lock = threading.Lock(); self._busy = 0; self._paused_until = 0.0
        self.local_keys = 0                     # key requests the local worker served (for the usage view)
        self.sock = socket.socket(); self.sock.bind(('127.0.0.1', 0)); self.sock.listen(8)
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while True:
            c, _ = self.sock.accept()
            threading.Thread(target=self._handle, args=(c,), daemon=True).start()

    def paused(self):
        """Seconds left of the pause after GarlicSaves was too busy (see above), 0 when there is none."""
        with self._lock:
            return max(0.0, self._paused_until - time.monotonic())

    def _hold(self, c, rec):
        """While the relay pauses: hold this request, unsent. True when its asker still waits once the pause is over."""
        left = self.paused()
        if not left:
            return True
        rec.saw(0, 'held', math.ceil(left))
        while self.paused():
            if not still_waiting(c):
                return False
            time.sleep(Garlic.TICK)
        return still_waiting(c)

    def _handle(self, c):
        try:
            d = b''
            while len(d) < 32:
                x = c.recv(32 - len(d))
                if not x:
                    return
                d += x
            rec = self.derivations.start()
            try:
                key = self._keys(c, d, rec)
            except Exception:
                if rec.end(False):
                    self.log(rec.summary())
                self._after(rec, False)
                return
            if rec.end(True):
                self.log(rec.summary(self.wait))
            self._after(rec, True)
            c.sendall(key)
        except Exception as e:                  # only the type: the text of a failure can quote a server answer
            self.log('key relay: %s' % type(e).__name__)
        finally:
            if self.on_key_progress:
                try:
                    self.on_key_progress(None)
                except Exception:
                    pass
            c.close()

    def _degraded(self):
        """Whether the primary (GarlicSaves) is in no state to serve keys in time: it has a rate limit on, or its latest
        requests have been busy/slow. Used only to decide to go to the local worker first, when one is set."""
        g = self.g
        if g.limited():
            return True
        health = getattr(g, 'health', None)
        state = health.state() if health is not None else None
        return bool(state and state['state'] == 'busy')

    def _local_ok(self):
        """Whether the fallback may be asked now: one is set and the user lets it step in."""
        if self.local is None:
            return False
        try:
            return self.local_allowed is None or bool(self.local_allowed())
        except Exception:
            return False

    def _served_by_local(self, rec):
        rec.saw(0, 'local', getattr(self.local, 'SERVICE', None))
        with self._lock:
            self.local_keys += 1
            self._busy = 0; self._paused_until = 0.0     # the local worker served it: GarlicSaves' streak is moot

    def _derive_local(self, c, d, rec, wanted=None):
        """Keys from the local worker (used when GarlicSaves can't). Its timings don't feed GarlicSaves' health; counted
        for the usage view."""
        key = self.local.derive(d[:16].hex(), d[16:].hex(), wanted=wanted or (lambda: still_waiting(c)))
        self._served_by_local(rec)
        return key

    def _mark_busy(self, start):
        """Tell GarlicSaves' health a key attempt took this long without keys, so _degraded() sends the next request to
        the local worker first, instead of waiting FAILOVER_PRIMARY_WAIT on GarlicSaves again."""
        health = getattr(self.g, 'health', None)
        if health is not None:
            health.keys(max(Health.KEYS_SLOW, time.monotonic() - start), in_time=False)

    def _keys(self, c, d, rec):
        """Transfer keys for one request. Without a local worker: GarlicSaves, holding while it is paused (1.37.2). With
        one: if prefer_local is enabled (or no personal GarlicSaves key is signed in), the relay goes first and falls
        back to GarlicSaves only when a personal key is signed in; otherwise GarlicSaves goes first with hedge/failover."""
        if not self._local_ok():
            if not self._hold(c, rec):
                raise GarlicError('held while GarlicSaves was busy')
            kw = {'on_progress': self.on_key_progress} if self.on_key_progress else {}
            return self.g.derive(d[:16].hex(), d[16:].hex(), on_request=rec.sent, on_status=rec.saw,
                                 wanted=lambda: still_waiting(c), **kw)
        has_garlic_key = bool(getattr(self.g, 'key', None))
        if self.prefer_local or not has_garlic_key:
            try:
                return self._derive_local(c, d, rec)
            except Exception as e:
                self._local_failed(e)
                if not has_garlic_key or not still_waiting(c):
                    raise
                kw = {'on_progress': self.on_key_progress} if self.on_key_progress else {}
                return self.g.derive(d[:16].hex(), d[16:].hex(), on_request=rec.sent, on_status=rec.saw,
                                     wanted=lambda: still_waiting(c), **kw)
        if self.paused() or self._degraded():
            try:
                return self._derive_local(c, d, rec)
            except Exception as e:
                self._local_failed(e)
                if not still_waiting(c):
                    raise
        return self._race(c, d, rec)

    def _local_failed(self, error):
        """The fallback gave no keys. Its failures are left out of the details (their text could quote a server), except
        a refusal for this computer's clock, which is fixed words and the one the player can fix (ClockRefused)."""
        if isinstance(error, ClockRefused):
            self.log('Key service: %s' % error)

    def _race(self, c, d, rec):
        """GarlicSaves first; the fallback too, in parallel, as soon as GarlicSaves' first request fails or is refused,
        GarlicSaves gives up, or KEY_HEDGE_AFTER seconds pass without keys (1.52.0). The first keys are used; the other
        try is called off (GarlicSaves through wanted(); the fallback's answer, if any, is dropped). When neither gives
        keys, GarlicSaves' error is raised (the fallback's when GarlicSaves gave none)."""
        start = time.monotonic()
        lock = threading.Lock()
        box = {}                                # 'key', 'by' ('garlic'|'local'), 'gerr', 'lerr', 'gdone', 'ldone'
        hedge = threading.Event()

        def wanted():
            with lock:
                return 'key' not in box and still_waiting(c)

        def saw(n, status, retry_after=None):
            rec.saw(n, status, retry_after)
            if status in ('network', 'failed') + NOT_CAPACITY:
                hedge.set()

        def run(which, fn):
            try:
                k = fn()
                with lock:
                    if 'key' not in box:
                        box['key'], box['by'] = k, which
            except BaseException as e:          # noqa: B036 - kept to raise later
                with lock:
                    box[which[0] + 'err'] = e
            finally:
                with lock:
                    box[which[0] + 'done'] = True

        kw = {'on_progress': self.on_key_progress} if self.on_key_progress else {}
        threading.Thread(target=run, daemon=True, args=('garlic', lambda: self.g.derive(
            d[:16].hex(), d[16:].hex(), timeout=self.FAILOVER_PRIMARY_WAIT, on_request=rec.sent, on_status=saw,
            wanted=wanted, **kw))).start()
        local_started = False
        while True:
            with lock:
                got, gdone, ldone = 'key' in box, box.get('gdone'), box.get('ldone')
            if got or (gdone and (ldone or not local_started and not self._local_ok())) or (local_started and gdone and ldone):
                break
            if not still_waiting(c):
                break
            if (not local_started and (gdone or hedge.is_set() or time.monotonic() - start >= self.KEY_HEDGE_AFTER)
                    and self._local_ok()):
                local_started = True
                why = ('GarlicSaves gave no keys' if gdone else "GarlicSaves' request failed" if hedge.is_set()
                       else 'no keys from GarlicSaves after %d s' % self.KEY_HEDGE_AFTER)
                self.log('Key service: %s, so %s is asked too' % (why, getattr(self.local, 'SERVICE', 'the fallback')))
                threading.Thread(target=run, daemon=True, args=('local', lambda: self.local.derive(
                    d[:16].hex(), d[16:].hex(), wanted=wanted))).start()
            time.sleep(self.TICK)
        with lock:
            key, by, gerr, lerr = box.get('key'), box.get('by'), box.get('gerr'), box.get('lerr')
        if lerr is not None:
            self._local_failed(lerr)
        if key is not None and by == 'garlic':
            return key
        self._mark_busy(start)                  # GarlicSaves was too slow, failed or refused: the next goes local first
        if key is not None:
            self._served_by_local(rec)
            return key
        raise gerr or lerr or GarlicError('derive: no keys before the asker gave up')

    def _after(self, rec, answered):
        """Note how this derivation went, in the client's health and in the busy streak (see above): keys in time or not.
        A refusal is about the sign-in, not how busy GarlicSaves is; neither is a derivation that sent nothing (held) or
        that was given up within seconds (a cancelled job)."""
        if rec.by_local:
            return                              # the local worker served it: not a GarlicSaves health or busy signal
        in_time = answered and (self.wait is None or rec.seconds < self.wait)
        busy = not in_time and (answered or rec.reason() not in NOT_CAPACITY + ('held',)) and rec.seconds >= Health.KEYS_SLOW
        health = getattr(self.g, 'health', None)
        if health is not None and (in_time or busy):
            health.keys(rec.seconds, in_time)
        with self._lock:
            if in_time:
                self._busy = 0
            elif busy:
                self._busy += 1
                if self._busy >= self.BUSY_IN_A_ROW:
                    self._busy, self._paused_until = 0, time.monotonic() + self.PAUSE
                    self.log('Key service: GarlicSaves was too busy for %d tries in a row, so Vice Custom asks it nothing '
                             'for %d s' % (self.BUSY_IN_A_ROW, self.PAUSE))


class _Runner:
    """One service's try at a save job in FailoverGarlic's race: its own output path, its own stop, and how it ended."""

    def __init__(self, name, private, reason=None, early=False):
        self.name, self.private, self.reason, self.early = name, private, reason, early
        self.stop = threading.Event()
        self.started = time.monotonic()
        self.outcome = None                     # ('ok', value) or ('err', exception), once it has ended
        self.checked = None                     # the caller's check refused its result: that error
        self.handled = False


def _discard(path):
    """Remove a file or a folder that a try left, if it is there."""
    if not path:
        return
    for p in (path, path + '.zip'):
        try:
            if os.path.isdir(p) and not os.path.islink(p):
                shutil.rmtree(p, ignore_errors=True)
            else:
                os.remove(p)
        except OSError:
            pass


class FailoverGarlic:
    """GarlicSaves with a fallback for the save crypto: a worker on the user's own console, or Save Garage's backup
    service (relayworker.RelayCrypto). Every other attribute is GarlicSaves' own. .failovers counts the backup's tries.

    With a fallback the user lets step in (allowed), decrypt, encrypt and resign are a race of at most two tries, one per
    service, each writing to a path of its own (1.51.0):
      * GarlicSaves goes first. The backup starts too (a "hedge") as soon as one of these holds, and then whichever
        finishes first with a good result is used: GarlicSaves answered a 5xx or nothing (once is enough; GarlicSaves
        is asked again meanwhile), its queue is long by its own numbers (LONG_QUEUE, LONG_ETA, when it gives them), the
        job is still queued after HEDGE_AFTER seconds, still being sent after SEND_HEDGE, or on a worker for RUN_HEDGE,
        and the backup says it is idle (its status, asked at most every STATUS_EVERY seconds). When the backup can't say
        (an older relay, a worker on the user's own console) it is tried once after EARLY_AFTER seconds queued. A
        backup that is busy, has a queue, is down or off gets no hedge.
      * When GarlicSaves fails in a way that isn't about the save or the sign-in (RETRYABLE, or its worker's CoW step,
        WORKER_FAILED), the backup does the job, waiting out its busy answers; once a hedge has failed for being busy,
        it gets this one more try. A refusal (400, 401/403) or a job that failed on the save itself never goes to it.
      * Right after a job the backup did because GarlicSaves' queue was long (Garlic.queue_busy), the backup goes first,
        and GarlicSaves gets the job too after PRIMARY_DELAY seconds, or at once if the backup fails.
    Exactly one result is used: the first try to end with a result that passes the caller's check (check=, a callable
    given the result's path; a result it refuses is a ResultRefused, so the other service is asked: 1.52.0, a damaged
    decrypted copy from GarlicSaves goes to the backup at once) wins, under a lock; only its output is moved to the path asked for, the other try is called
    off (GarlicSaves' job is never downloaded; the backup's request is cut) and whatever it wrote is removed. A hedge
    takes the backup's one place at a time (the relay takes one request per address), so two saves at once never send
    it two. Cancel (primary.stop) stops both at once.

    allowed, when given, is asked before the backup starts (the user's "use the backup service" setting); while it says
    no, nothing goes to the backup and GarlicSaves does the job alone, as before 1.51.0, in the paths asked for.
    notify(op, phase, error) hears about the backup: 'start' (error: QueueBusy for a hedge, or what GarlicSaves raised),
    then 'done', 'failed' (error: what it raised), 'superseded' (GarlicSaves finished first; it was called off), and
    'resume' after a hedge failed (GarlicSaves carries on). progress(op, info), passed per call as on_progress, hears
    which service is working: {'service': 'garlic', 'backup' or 'both', 'status', 'position', 'eta', 'waited'}."""
    RETRYABLE = (RateLimited, Unavailable, NetworkError, JobTimedOut, BadResult)
    # a job GarlicSaves' worker ran and failed in a way that is about its own console, not the save: tried once on the
    # fallback (another console) too. 'Cannot finalize the populated CoW image' is the encrypt worker's last step (the
    # kernel's CoW conversion of the filled image); what Save Garage sends is checked for it first (encsave.check_cow).
    # When the fallback fails as well, GarlicSaves' own error is the one raised, so the page names it (enc_cow_failed).
    WORKER_FAILED = ('populated CoW image',)
    EARLY_HOLD = 300        # seconds with no hedge after the fallback was busy, limiting or unreachable on one
    HEDGE_AFTER = 15        # seconds queued at GarlicSaves before an idle backup starts too
    SEND_HEDGE = 30         # seconds of sending the save to GarlicSaves, with no job ID yet, before an idle backup starts
    EARLY_AFTER = 60        # seconds queued before a backup that can't tell its state is tried once
    LONG_QUEUE = 3          # GarlicSaves puts the job this far back in its queue (when it says): the backup starts now
    LONG_ETA = 45           # or says it starts in this many seconds or more
    RUN_HEDGE = 120         # seconds on a GarlicSaves worker before an idle backup starts too
    PRIMARY_DELAY = 30      # backup first: seconds before GarlicSaves gets the job too
    STATUS_EVERY = 10       # seconds the backup's status is used for before it is asked again
    TICK = 0.1              # seconds between two looks at the race
    BACKUP_TRIES = 2        # tries of the backup per job at most: a hedge, then one after GarlicSaves failed
    NOT_FREE = ('busy', 'queued', 'down', 'off')

    def __init__(self, primary, fallback, allowed=None, notify=None, prefer_fallback=False):
        self.primary, self.fallback = primary, fallback
        self.allowed, self.notify = allowed, notify
        self.prefer_fallback = bool(prefer_fallback)    # True: use priority relay FIRST, fall back to primary if signed in
        self.failovers = {'decrypt': 0, 'encrypt': 0, 'resign': 0}
        self.early_hold_until = 0.0
        self._lock = threading.Lock()
        self._gate = threading.Semaphore(4 if prefer_fallback else 1)
        self._status = {'value': None, 'at': None, 'busy': False}

    def _tell(self, op, phase, error):
        if self.notify is not None:
            try:
                self.notify(op, phase, error)
            except Exception:                                   # a log line must never change the job's outcome
                pass

    def _can_failover(self):
        return self.fallback is not None and (self.allowed is None or self.allowed())

    def _early_ok(self):
        """Whether a hedge may go to the fallback now: allowed, and not just after it was busy on one."""
        with self._lock:
            held = time.monotonic() < self.early_hold_until
        return not held and self._can_failover()

    def _hold_early(self):
        with self._lock:
            self.early_hold_until = time.monotonic() + self.EARLY_HOLD

    def backup_state(self):
        """The backup's state as last heard: 'idle', 'queued', 'busy', 'down', 'off' or 'unknown' (it can't say), or
        None while the first answer is awaited. Asks again in the background once STATUS_EVERY seconds have passed."""
        fn = getattr(self.fallback, 'status', None)
        if fn is None:
            return 'unknown'
        now = time.monotonic()
        with self._lock:
            st = self._status
            fresh = st['at'] is not None and now - st['at'] < self.STATUS_EVERY
            if fresh or st['busy']:
                return st['value']
            st['busy'] = True

        def ask():
            try:
                v = fn()
            except Exception:
                v = 'unknown'
            with self._lock:
                self._status.update(value=v if v in self.NOT_FREE + ('idle', 'unknown') else 'unknown',
                                    at=time.monotonic(), busy=False)
        threading.Thread(target=ask, daemon=True).start()
        return st['value']

    def _prefer_backup(self, outage):
        """The next jobs go to the backup first for a while (Garlic.set_queue_busy): QUEUE_BACKOFF after a long queue,
        OUTAGE_BACKOFF when GarlicSaves didn't answer."""
        seconds = getattr(self.primary, 'OUTAGE_BACKOFF', None) if outage else None
        if seconds is not None:
            try:
                return self.primary.set_queue_busy(True, seconds)
            except TypeError:                   # a stand-in for GarlicSaves without the span
                pass
        self.primary.set_queue_busy(True)

    def _failover_error(self, e):
        """Whether GarlicSaves' error e may send the job to the backup."""
        return isinstance(e, self.RETRYABLE) or (isinstance(e, JobFailed) and any(t in str(e) for t in self.WORKER_FAILED))

    # ---- without GarlicSaves' job details (a primary that isn't a Garlic): one try, then the fallback once
    def _run_simple(self, op, args, kw):
        try:
            return getattr(self.primary, op)(*args, **kw)
        except self.RETRYABLE as e:
            if not self._can_failover():
                raise
            return self._run_fallback(op, args, kw, e)
        except JobFailed as e:
            if not self._can_failover() or not any(t in str(e) for t in self.WORKER_FAILED):
                raise
            try:
                return self._run_fallback(op, args, kw, e)
            except Cancelled:
                raise
            except Exception:
                raise e from None

    def _run_fallback(self, op, args, kw, reason):
        with self._lock:
            self.failovers[op] += 1
        self._tell(op, 'start', reason)
        try:
            out = getattr(self.fallback, op)(*args, **kw)
        except Exception as e:
            self._tell(op, 'failed', e)
            raise
        self._tell(op, 'done', None)
        return out

    def _run_fallback_first(self, op, args, kw, check, progress):
        """Priority-relay-first path: run on the relay immediately (up to 4 concurrent slots per client), validate via
        check(), and only fall back to primary (GarlicSaves) if the relay fails AND the user signed in to GarlicSaves."""
        at = 1 if op == 'decrypt' else 2
        name = 'out_dir' if op == 'decrypt' else 'out_path'
        args = list(args)
        if len(args) <= at:
            args += [None] * (at + 1 - len(args))
            args[at] = kw.pop(name)
        final = str(args[at])
        tag = uuid.uuid4().hex[:12]
        if op == 'decrypt':
            priv = os.path.join(final, '.sg-relay-' + tag)
        else:
            folder, base = os.path.split(final)
            priv = os.path.join(folder, '.%s.sg-relay-%s' % (base, tag))
        user_stop = getattr(self.primary, 'stop', None)
        backup_kw = {k: v for k, v in kw.items() if k == 'on_status'}
        if getattr(self.fallback, 'STOPPABLE', False) and user_stop is not None:
            backup_kw['stop'] = user_stop
        while not self._gate.acquire(timeout=self.TICK):
            if user_stop is not None and user_stop.is_set():
                raise Cancelled()
        t0 = time.monotonic()
        try:
            with self._lock:
                self.failovers[op] += 1
            self._tell(op, 'primary_start', None)
            if progress is not None:
                self._report(progress, 'backup', {'status': 'running', 'waited': 0.0}, backup=True)
            a = list(args); a[at] = priv
            val = getattr(self.fallback, op)(*a, **backup_kw)
            if check is not None:
                try:
                    check(val)
                except Cancelled:
                    raise
                except BaseException as e:
                    raise ResultRefused('backup', e) from None
            try:
                if op == 'decrypt':
                    top = os.path.basename(os.path.normpath(val))
                    dest = os.path.join(final, top)
                    if os.path.isdir(dest):
                        shutil.copytree(val, dest, dirs_exist_ok=True)
                    else:
                        os.replace(val, dest)
                    val = dest
                else:
                    os.replace(val, final)
                    val = final
            finally:
                _discard(priv)
            if progress is not None:
                self._report(progress, 'backup', {'status': 'done', 'waited': round(time.monotonic() - t0, 1)}, backup=True)
            self._tell(op, 'done', None)
            return val
        except Cancelled:
            _discard(priv)
            raise
        except BaseException as e:
            _discard(priv)
            self._tell(op, 'failed', e)
            has_primary = bool(getattr(self.primary, 'key', None))
            if not has_primary or isinstance(e, JobFailed):
                raise (e.error if isinstance(e, ResultRefused) else e) from None
            self._tell(op, 'resume', None)
            pkw = dict(kw)
            if progress is not None:
                pkw['on_progress'] = lambda info: self._report(progress, 'garlic', info)
            out = getattr(self.primary, op)(*args, **pkw)
            if check is not None:
                check(out)
            return out
        finally:
            self._gate.release()

    def _run(self, op, args, kw):
        kw = dict(kw)
        check = kw.pop('check', None)
        progress = kw.pop('on_progress', None)
        if not isinstance(self.primary, Garlic):
            return self._run_simple(op, args, kw)
        if not self._can_failover():            # GarlicSaves alone, in the paths asked for, as before 1.51.0
            if progress is not None:
                kw['on_progress'] = lambda info: self._report(progress, 'garlic', info)
            out = getattr(self.primary, op)(*args, **kw)
            if check is not None:
                check(out)
            return out
        if self.prefer_fallback or not getattr(self.primary, 'key', None):
            return self._run_fallback_first(op, args, kw, check, progress)
        return self._race(op, list(args), kw, check, progress)

    @staticmethod
    def _report(progress, service, info, backup=False):
        try:
            progress({'service': service, 'status': (info or {}).get('status'), 'position': (info or {}).get('position'),
                      'eta': (info or {}).get('eta'), 'waited': (info or {}).get('waited'), 'backup': backup})
        except Exception:
            pass

    def _race(self, op, args, kw, check, progress):
        at = 1 if op == 'decrypt' else 2
        name = 'out_dir' if op == 'decrypt' else 'out_path'
        if len(args) <= at:
            args += [None] * (at + 1 - len(args))
            args[at] = kw.pop(name)
        final = str(args[at])
        tag = uuid.uuid4().hex[:12]

        def private(who):
            if op == 'decrypt':
                return os.path.join(final, '.sg-%s-%s' % (who, tag))
            folder, base = os.path.split(final)
            return os.path.join(folder, '.%s.sg-%s-%s' % (base, who, tag))

        lock, changed = threading.Lock(), threading.Event()
        race = {'closed': False, 'winner': None, 'progress': {}, 'trouble': None, 'order': [], 'tries': 0, 'all': []}
        runners = {}
        user_stop = getattr(self.primary, 'stop', None)
        backup_kw = {k: v for k, v in kw.items() if k == 'on_status'}
        stoppable = getattr(self.fallback, 'STOPPABLE', False)

        def finish(r, outcome):
            with lock:
                r.outcome = outcome
                race['order'].append(r)
                closed = race['closed']
            if closed:
                _discard(r.private)             # the race is over: this try's output is never used
            changed.set()

        def run(r, call):
            try:
                val = call()
            except BaseException as e:
                return finish(r, ('err', e))
            if check is not None:
                try:
                    check(val)
                except Cancelled:
                    return finish(r, ('err', Cancelled()))
                except BaseException as e:      # the caller turned this result down: the other service may do better
                    r.checked = e
                    return finish(r, ('err', ResultRefused(r.name, e)))
            finish(r, ('ok', val))

        def start_primary():
            r = runners['primary'] = _Runner('garlic', private('garlic'))
            race['all'].append(r)
            a = list(args); a[at] = r.private

            def prog(info):
                with lock:
                    race['progress'] = dict(info)
                changed.set()

            def trouble(e):
                with lock:
                    race['trouble'] = e
                changed.set()
            pkw = dict(kw, stop=r.stop, on_progress=prog, on_trouble=trouble)
            threading.Thread(target=run, args=(r, lambda: getattr(self.primary, op)(*a, **pkw)), daemon=True).start()

        def start_backup(reason, early):
            """Start the backup (the gate is held already). early: a hedge, which asks the backup once only."""
            race['tries'] += 1
            r = runners['backup'] = _Runner('backup', private('backup') + '-%d' % race['tries'], reason, early)
            race['all'].append(r)
            with self._lock:
                self.failovers[op] += 1
            self._tell(op, 'start', reason)
            a = list(args); a[at] = r.private
            bkw = dict(backup_kw)
            if early and getattr(self.fallback, 'BUSY_TRIES', None):
                bkw['busy_tries'] = 1
            if stoppable:
                bkw['stop'] = r.stop

            def call():
                try:
                    return getattr(self.fallback, op)(*a, **bkw)
                finally:
                    self._gate.release()
            threading.Thread(target=run, args=(r, call), daemon=True).start()

        def gate(blocking):
            """The backup's one place: at once (a hedge), or waiting for it while watching for Cancel."""
            if not blocking:
                return self._gate.acquire(blocking=False)
            while not self._gate.acquire(timeout=self.TICK):
                if user_stop is not None and user_stop.is_set():
                    raise Cancelled()
            return True

        def win(r):
            with lock:
                race['closed'], race['winner'] = True, r
                done = [x for x in runners.values() if x is not r and x.outcome is not None]
                still = [x for x in runners.values() if x is not r and x.outcome is None]
            for x in runners.values():
                if x is not r:
                    x.stop.set()
            for x in done:
                _discard(x.private)
            val = r.outcome[1]
            try:
                if op == 'decrypt':
                    top = os.path.basename(os.path.normpath(val))
                    dest = os.path.join(final, top)
                    if os.path.isdir(dest):     # a folder already there: the result goes over it, as an unzip would
                        shutil.copytree(val, dest, dirs_exist_ok=True)
                    else:
                        os.replace(val, dest)
                    val = dest
                else:
                    os.replace(val, final)
                    val = final
            finally:
                _discard(r.private)
            if r.name == 'backup':
                self._tell(op, 'done', None)
                primary = runners.get('primary')
                down = race['trouble'] is not None or (primary is not None and primary.outcome is not None and
                                                        isinstance(primary.outcome[1], (Unavailable, NetworkError)))
                if r.early and primary is not None and race['progress'].get('status') in ('queued', 'pending', 'sending', None):
                    # from when the backup finished; longer when GarlicSaves wasn't answering or never took the save
                    self._prefer_backup(down or race['progress'].get('status') in ('sending', None))
                elif not r.early and down:
                    self._prefer_backup(True)   # GarlicSaves failed this one for want of an answer: the next goes to the backup first
            elif any(x.name == 'backup' for x in still):
                self._tell(op, 'superseded', None)
            return val

        def hedge_reason(now, t0):
            """Why the backup should start too, now, or None. Each reason needs an idle backup, or ('free') one that is
            idle or can't tell its state; its state is asked only once a reason holds."""
            with lock:
                prog, trouble = dict(race['progress']), race['trouble']
            st, waited = prog.get('status'), prog.get('waited') or 0
            found = []
            if trouble is not None:
                why = ('GarlicSaves answered HTTP %d' % trouble.status if isinstance(trouble, Unavailable)
                       else 'no answer from GarlicSaves')
                found.append((QueueBusy(why + ', asking it again meanwhile'), 'free'))
            if st in (None, 'sending'):
                sending = now - t0
                if sending >= self.SEND_HEDGE:
                    found.append((QueueBusy('no job ID from GarlicSaves after %d s' % round(sending)),
                                  'free' if sending >= self.EARLY_AFTER else 'idle'))
            elif st in ('queued', 'pending'):
                pos, eta = prog.get('position'), prog.get('eta')
                if pos is not None and pos >= self.LONG_QUEUE:
                    found.append((QueueBusy('number %d in its queue' % pos), 'free'))
                elif eta is not None and eta >= self.LONG_ETA:
                    found.append((QueueBusy('about %d s before it starts' % eta), 'free'))
                if waited >= self.HEDGE_AFTER:
                    found.append((QueueBusy('still queued after %d s' % round(waited)),
                                  'free' if waited >= self.EARLY_AFTER else 'idle'))
            elif st == 'running' and (prog.get('running') or 0) >= self.RUN_HEDGE:
                found.append((QueueBusy('still on its worker after %d s' % round(prog['running'])), 'idle'))
            if not found:
                return None
            state = self.backup_state()
            return next((why for why, need in found if state == 'idle' or (need == 'free' and state == 'unknown')), None)

        def failure(r):
            e = r.outcome[1]
            return r.checked if r.checked is not None else e

        t0 = time.monotonic()
        last_emit = (None, 0.0)
        if self.primary.queue_busy() and self._early_ok() and self.backup_state() not in self.NOT_FREE and gate(False):
            # backup first, right after it did a job because GarlicSaves' queue was long (its state, when not yet known,
            # doesn't hold it up)
            start_backup(QueueBusy('its queue was backed up a moment ago'), early=True)
        else:
            start_primary()
        try:
            while True:
                if user_stop is not None and user_stop.is_set():
                    raise Cancelled()
                with lock:                      # a backup's end first, so two ends at once are taken in a fixed order
                    ended = sorted((r for r in race['order'] if not r.handled), key=lambda r: r.name != 'backup')
                for r in ended:
                    r.handled = True
                    kind, e = r.outcome
                    if kind == 'ok':
                        return win(r)
                    backup, primary = runners.get('backup'), runners.get('primary')
                    if isinstance(e, Cancelled) and (user_stop is not None and user_stop.is_set()):
                        raise Cancelled()
                    if r is primary:
                        if not self._failover_error(e):
                            raise failure(r)        # about the save or the sign-in: never the backup's to do
                        if backup is not None:
                            outcome = backup.outcome
                            if outcome is None:
                                continue            # the backup is at it already
                            if outcome[0] == 'ok':
                                return win(backup)  # completed since this pass took its snapshot
                        if (backup is None or (isinstance(outcome[1], self.RETRYABLE) and backup.checked is None
                                                and race['tries'] < self.BACKUP_TRIES)) \
                                and self._can_failover():
                            gate(True)
                            start_backup(e, early=False)
                            continue
                        raise failure(r)
                    # the backup ended without a result
                    self._tell(op, 'failed', e)
                    if r is not backup:
                        continue                    # an earlier try; a later one is under way already
                    if r.early and isinstance(e, self.RETRYABLE) and r.checked is None:
                        self._hold_early()          # busy, limiting or unreachable: no hedge for a while
                    if primary is None:
                        self._tell(op, 'resume', None)
                        start_primary()
                        continue
                    outcome = primary.outcome
                    if outcome is None:
                        self._tell(op, 'resume', None)
                    elif outcome[0] == 'ok':
                        return win(primary)
                    else:                           # both failed
                        pe = failure(primary)
                        if r.early and isinstance(e, self.RETRYABLE) and r.checked is None \
                                and self._failover_error(primary.outcome[1]) and race['tries'] < self.BACKUP_TRIES and self._can_failover():
                            gate(True)
                            start_backup(primary.outcome[1], early=False)
                            continue
                        if isinstance(primary.outcome[1], JobFailed) or r.early or \
                                (primary.checked is not None and r.checked is None):
                            raise pe                # GarlicSaves' own error (or its refused result) names the trouble
                        raise failure(r)
                now = time.monotonic()
                backup, primary = runners.get('backup'), runners.get('primary')
                # A backup hedge that finished busy (e.g. backup-first ended busy before GarlicSaves started) must not
                # strand the save on GarlicSaves alone: once the early-hold cooldown passes, re-try the backup while
                # GarlicSaves is still waiting/rate-limited.
                backup_retry = (backup is not None and backup.outcome is not None
                                and backup.early and isinstance(backup.outcome[1], self.RETRYABLE)
                                and backup.checked is None and race['tries'] < self.BACKUP_TRIES)
                if primary is None and now - t0 >= self.PRIMARY_DELAY:
                    start_primary()             # the backup is slow too: GarlicSaves gets the job as well
                elif (backup is None or backup_retry) and primary is not None and primary.outcome is None and self._early_ok():
                    reason = hedge_reason(now, t0)
                    if reason is not None and gate(False):
                        start_backup(reason, early=True)
                if progress is not None:
                    b_on = backup is not None and backup.outcome is None
                    p_on = primary is not None and primary.outcome is None
                    service = 'both' if b_on and p_on else 'backup' if b_on else 'garlic'
                    with lock:
                        info = dict(race['progress'])
                    key = (service, info.get('status'), info.get('position'), info.get('eta'))
                    if key != last_emit[0] or now - last_emit[1] >= 1:
                        last_emit = (key, now)
                        self._report(progress, service, info, b_on)
                changed.wait(self.TICK)
                changed.clear()
        finally:
            with lock:
                race['closed'] = True
                left = [r for r in race['all'] if r.outcome is not None and r is not race['winner']]
            for r in race['all']:
                r.stop.set()
            for r in left:
                _discard(r.private)

    def decrypt(self, *a, **k):
        return self._run('decrypt', a, k)

    def encrypt(self, *a, **k):
        return self._run('encrypt', a, k)

    def resign(self, *a, **k):
        return self._run('resign', a, k)

    def __getattr__(self, name):                               # everything else (sign_in, health, reachable, key, ...)
        return getattr(self.primary, name)
