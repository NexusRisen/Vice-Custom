<?php
declare(strict_types=1);

/**
 * Private Vice Custom Priority Relay Admin Dashboard (https://vicecustom.net/relay-admin.php)
 *
 * Real-time split-lane dashboard:
 *   - ?json=fast     (<20ms, polled every 1.5s): local slot locks, live in-flight jobs, relay_stats.json, errors
 *   - ?json=upstream (polled every 5s): fresh uncached GarlicSaves /api/v1/stats, /api/v1/jobs, /api/v1/account
 *
 * Protected by VC_RELAY_ADMIN_SECRET (stored only in gitignored website/includes/garlic_secret.php).
 * NEVER exposes VC_GARLIC_SERVICE_KEY, VC_GARLIC_INSTALLATION_ID, VC_RELAY_TOKENS, or any save data.
 */

require_once __DIR__ . '/includes/config.php';
require_once __DIR__ . '/includes/community.php';
require_once __DIR__ . '/includes/relay_live.php';

@ini_set('display_errors', '0');
@ini_set('html_errors', '0');

$secretFile = __DIR__ . '/includes/garlic_secret.php';
if (is_file($secretFile)) {
    require_once $secretFile;
}

header('Cache-Control: no-store, no-cache, must-revalidate');
header('X-LiteSpeed-Cache-Control: no-cache');
header('X-Robots-Tag: noindex, nofollow');
header('Referrer-Policy: no-referrer');
header('X-Frame-Options: DENY');

$adminSecret = defined('VC_RELAY_ADMIN_SECRET') ? trim((string)VC_RELAY_ADMIN_SECRET) : '';
if ($adminSecret === '' || strlen($adminSecret) < 8) {
    http_response_code(503);
    header('Content-Type: text/plain; charset=utf-8');
    echo 'Relay admin dashboard is not configured.';
    exit;
}

const VC_ADMIN_COOKIE = 'vc_relay_admin';
const VC_ADMIN_TTL    = 86400; // 24 hours

function vc_admin_ip(): string
{
    $cf = trim((string)($_SERVER['HTTP_CF_CONNECTING_IP'] ?? ''));
    if ($cf !== '' && filter_var($cf, FILTER_VALIDATE_IP)) {
        return $cf;
    }
    return trim((string)($_SERVER['REMOTE_ADDR'] ?? '0.0.0.0')) ?: '0.0.0.0';
}

function vc_admin_login_rl(): bool
{
    $dir = VC_CACHE_DIR . DIRECTORY_SEPARATOR . 'relay_rl';
    if (!is_dir($dir)) {
        @mkdir($dir, 0755, true);
    }
    $file = $dir . DIRECTORY_SEPARATOR . hash('sha256', 'admin_login|' . vc_admin_ip()) . '.json';
    $fp = @fopen($file, 'c+');
    if (!$fp) {
        return true;
    }
    $ok = true;
    if (@flock($fp, LOCK_EX)) {
        $raw = stream_get_contents($fp);
        $now = time();
        $cutoff = $now - 300;
        $hits = [];
        if (is_string($raw) && $raw !== '') {
            $dec = json_decode($raw, true);
            if (is_array($dec)) {
                foreach ($dec as $t) {
                    $ti = (int)$t;
                    if ($ti > $cutoff && $ti <= $now + 5) {
                        $hits[] = $ti;
                    }
                }
            }
        }
        if (count($hits) >= 8) {
            $ok = false;
        } else {
            $hits[] = $now;
            ftruncate($fp, 0);
            rewind($fp);
            fwrite($fp, json_encode($hits));
        }
        @flock($fp, LOCK_UN);
    }
    @fclose($fp);
    return $ok;
}

function vc_admin_cookie_token(int $exp, string $secret): string
{
    $sig = hash_hmac('sha256', 'vc-relay-admin-v1|' . $exp, $secret);
    return $exp . '.' . $sig;
}

function vc_admin_authed(string $secret): bool
{
    $raw = trim((string)($_COOKIE[VC_ADMIN_COOKIE] ?? ''));
    if ($raw === '' || !str_contains($raw, '.')) {
        return false;
    }
    [$expStr, $sig] = explode('.', $raw, 2);
    if (!ctype_digit($expStr) || !preg_match('/^[0-9a-f]{64}$/', $sig)) {
        return false;
    }
    $exp = (int)$expStr;
    if ($exp < time() || $exp > time() + VC_ADMIN_TTL + 60) {
        return false;
    }
    $expected = hash_hmac('sha256', 'vc-relay-admin-v1|' . $exp, $secret);
    return hash_equals($expected, $sig);
}

function vc_admin_set_cookie(string $val, int $exp): void
{
    setcookie(VC_ADMIN_COOKIE, $val, [
        'expires' => $exp,
        'path' => '/relay-admin.php',
        'secure' => true,
        'httponly' => true,
        'samesite' => 'Strict',
    ]);
}

$loginError = '';
$method = strtoupper((string)($_SERVER['REQUEST_METHOD'] ?? 'GET'));
if ($method === 'POST') {
    $action = (string)($_POST['action'] ?? 'login');
    if ($action === 'logout') {
        vc_admin_set_cookie('', time() - 3600);
        header('Location: /relay-admin.php');
        exit;
    }
    if (!vc_admin_login_rl()) {
        $loginError = 'Too many login attempts. Please wait 5 minutes.';
    } else {
        $pass = trim((string)($_POST['passcode'] ?? ''));
        if ($pass !== '' && hash_equals($adminSecret, $pass)) {
            $exp = time() + VC_ADMIN_TTL;
            vc_admin_set_cookie(vc_admin_cookie_token($exp, $adminSecret), $exp);
            header('Location: /relay-admin.php');
            exit;
        }
        $loginError = 'Invalid admin passcode.';
    }
}

$authed = vc_admin_authed($adminSecret);

function vc_admin_garlic_get(string $path, int $timeout = 8, bool $auth = true): array
{
    if (!function_exists('curl_init')) {
        return ['ok' => false, 'code' => 0, 'data' => null];
    }
    $headers = [
        'Accept: application/json',
        'User-Agent: ViceCustomRelayAdmin/1.0 (+https://vicecustom.net)',
    ];
    if ($auth) {
        $key = defined('VC_GARLIC_SERVICE_KEY') ? trim((string)VC_GARLIC_SERVICE_KEY) : '';
        $iid = defined('VC_GARLIC_INSTALLATION_ID') ? trim((string)VC_GARLIC_INSTALLATION_ID) : '';
        if ($key === '' || $iid === '') {
            return ['ok' => false, 'code' => 0, 'data' => null];
        }
        $headers[] = 'X-Worker-Key: ' . $key;
        $headers[] = 'X-Installation-Id: ' . $iid;
    }
    $ch = curl_init('https://garlicsaves.com' . $path);
    curl_setopt_array($ch, [
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_TIMEOUT => $timeout,
        CURLOPT_CONNECTTIMEOUT => min(5, $timeout),
        CURLOPT_SSL_VERIFYPEER => true,
        CURLOPT_HTTPHEADER => $headers,
    ]);
    $res = curl_exec($ch);
    $code = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE);
    curl_close($ch);
    if ($res === false || $code < 200 || $code >= 300) {
        return ['ok' => false, 'code' => $code, 'data' => null];
    }
    $decoded = json_decode((string)$res, true);
    return ['ok' => is_array($decoded), 'code' => $code, 'data' => is_array($decoded) ? $decoded : null];
}

/**
 * Fast local-only snapshot (<15ms): live active slots, live in-flight jobs, recent relay activity & errors.
 */
function vc_admin_fast_snapshot(): array
{
    $live = vc_relay_live_snapshot();

    $relayStats = ['counts' => [], 'recent' => [], 'updated_at' => null];
    if (is_file(VC_RELAY_STATS_FILE)) {
        $raw = @file_get_contents(VC_RELAY_STATS_FILE);
        $dec = is_string($raw) ? json_decode($raw, true) : null;
        if (is_array($dec)) {
            $relayStats['counts'] = is_array($dec['counts'] ?? null) ? $dec['counts'] : [];
            $relayStats['recent'] = is_array($dec['recent'] ?? null) ? array_slice($dec['recent'], 0, 100) : [];
            $relayStats['updated_at'] = $dec['updated_at'] ?? null;
        }
    }

    $errors = [];
    if (is_file(VC_RELAY_ERR_LOG)) {
        $lines = @file(VC_RELAY_ERR_LOG, FILE_IGNORE_NEW_LINES | FILE_SKIP_EMPTY_LINES);
        if (is_array($lines)) {
            $errors = array_reverse(array_slice($lines, -25));
        }
    }

    return [
        'server_now' => microtime(true),
        'generated_at' => time(),
        'relay' => [
            'enabled' => $live['enabled'],
            'state' => $live['state'],
            'active' => $live['active'],
            'active_saves' => $live['active_saves'],
            'active_keys' => $live['active_keys'],
            'total_active' => $live['total_active'],
            'capacity' => $live['capacity'],
            'busy_slots' => $live['busy_slots'],
            'inflight' => $live['inflight'],
            'counts' => $relayStats['counts'],
            'recent' => $relayStats['recent'],
            'errors' => $errors,
        ],
    ];
}

/**
 * Fresh uncached upstream GarlicSaves snapshot (live queue, workers, Service API jobs & tier).
 */
function vc_admin_upstream_snapshot(): array
{
    $acctRes = vc_admin_garlic_get('/api/v1/account', 7, true);
    $jobsRes = vc_admin_garlic_get('/api/v1/jobs', 8, true);
    $statsRes = vc_admin_garlic_get('/api/v1/stats', 6, false);

    $safeAcct = null;
    if ($acctRes['ok'] && is_array($acctRes['data'])) {
        $a = $acctRes['data'];
        $safeAcct = [
            'username' => (string)($a['username'] ?? ''),
            'tier' => (string)($a['tier'] ?? ''),
            'supporter' => !empty($a['supporter']),
            'next_renewal' => (string)($a['next_renewal'] ?? $a['supporter_until'] ?? ''),
            'save_concurrency' => $a['limits']['save_concurrency'] ?? null,
            'ppr_concurrency' => $a['limits']['ppr_concurrency'] ?? null,
            'deployment_limit' => $a['limits']['deployment_limit'] ?? null,
        ];
    }

    $safeJobs = [];
    if ($jobsRes['ok'] && is_array($jobsRes['data'])) {
        foreach (array_slice($jobsRes['data'], 0, 50) as $j) {
            if (!is_array($j)) {
                continue;
            }
            $id = (string)($j['id'] ?? '');
            $safeJobs[] = [
                'id' => substr($id, 0, 8),
                'operation' => (string)($j['operation'] ?? ''),
                'status' => (string)($j['status'] ?? ''),
                'created_at' => (string)($j['created_at'] ?? ''),
            ];
        }
    }

    $gs = ['ok' => false];
    if ($statsRes['ok'] && is_array($statsRes['data'])) {
        $d = $statsRes['data'];
        $gs = [
            'ok' => true,
            'queued' => (int)($d['queued'] ?? 0),
            'free_queued' => (int)($d['free_queued'] ?? ($d['queued'] ?? 0)),
            'free_running' => (int)($d['free_running'] ?? 0),
            'priority_queued' => (int)($d['priority_queued'] ?? 0),
            'priority_running' => (int)($d['priority_running'] ?? 0),
            'workers_online' => (int)($d['workers_online'] ?? 0),
            'online_now' => (int)($d['online_now'] ?? 0),
            'spm' => isset($d['stats']['spm']) ? (float)$d['stats']['spm'] : 0.0,
            'ppr_per_min' => isset($d['stats']['ppr_submissions_per_min']) ? (float)$d['stats']['ppr_submissions_per_min'] : 0.0,
        ];
    }

    return [
        'upstream_at' => time(),
        'account' => $safeAcct,
        'garlic_jobs' => $safeJobs,
        'garlic_stats' => $gs,
    ];
}

if (isset($_GET['json'])) {
    if (!$authed) {
        http_response_code(401);
        header('Content-Type: application/json; charset=utf-8');
        echo json_encode(['error' => 'unauthorized']);
        exit;
    }
    $mode = strtolower(trim((string)$_GET['json']));
    header('Content-Type: application/json; charset=utf-8');
    if ($mode === 'fast') {
        echo json_encode(vc_admin_fast_snapshot(), JSON_UNESCAPED_SLASHES);
    } elseif ($mode === 'upstream') {
        echo json_encode(vc_admin_upstream_snapshot(), JSON_UNESCAPED_SLASHES);
    } else {
        echo json_encode(array_merge(vc_admin_fast_snapshot(), vc_admin_upstream_snapshot()), JSON_UNESCAPED_SLASHES);
    }
    exit;
}

$snap = $authed ? array_merge(vc_admin_fast_snapshot(), vc_admin_upstream_snapshot()) : null;
?><!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <meta name="robots" content="noindex,nofollow">
  <title>Vice Custom · Priority Relay Admin (Live)</title>
  <style>
    :root{--bg:#090d16;--panel:#111829;--panel2:#151f33;--line:rgba(255,255,255,.09);--txt:#eef2ff;--muted:#93a4c3;--pink:#ff3ea5;--cyan:#22d3ee;--ok:#34d399;--warn:#fbbf24;--bad:#fb7185;}
    *{box-sizing:border-box}
    body{margin:0;background:radial-gradient(circle at 15% 0%,rgba(255,62,165,.14),transparent 42%),radial-gradient(circle at 85% 0%,rgba(34,211,238,.12),transparent 42%),var(--bg);color:var(--txt);font:14px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;min-height:100vh}
    .wrap{max-width:1220px;margin:0 auto;padding:22px 18px 48px}
    .top{display:flex;align-items:center;justify-content:space-between;gap:14px;flex-wrap:wrap;margin-bottom:18px}
    .brand{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
    .brand h1{margin:0;font-size:20px;letter-spacing:-.02em}
    .pill{display:inline-flex;align-items:center;gap:7px;padding:5px 11px;border-radius:999px;font-size:12px;font-weight:600;background:rgba(255,255,255,.06);border:1px solid var(--line)}
    .pill-live{background:rgba(52,211,153,.12);border-color:rgba(52,211,153,.35);color:var(--ok)}
    .dot{width:8px;height:8px;border-radius:50%;background:var(--muted)}
    .dot.ok{background:var(--ok);box-shadow:0 0 8px var(--ok)}
    .dot.warn{background:var(--warn);box-shadow:0 0 8px var(--warn)}
    .dot.bad{background:var(--bad);box-shadow:0 0 8px var(--bad)}
    .dot.pulse{animation:vcPulse 1.4s ease-in-out infinite}
    @keyframes vcPulse{0%,100%{opacity:1;transform:scale(1)}50%{opacity:.4;transform:scale(.85)}}
    .actions{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
    button,.btn{appearance:none;border:1px solid var(--line);background:var(--panel2);color:var(--txt);padding:8px 13px;border-radius:10px;font:600 13px/1 inherit;cursor:pointer;transition:.15s}
    button:hover{border-color:rgba(255,255,255,.22);background:#1b2842}
    .btn-primary{background:linear-gradient(135deg,var(--pink),#ff7b54);border:0;color:#fff}
    .btn-primary:hover{filter:brightness(1.08)}
    .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;margin-bottom:14px}
    .card{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:14px 16px}
    .k{font-size:11px;text-transform:uppercase;letter-spacing:.07em;color:var(--muted);font-weight:600}
    .v{font-size:25px;font-weight:700;margin:4px 0 2px;letter-spacing:-.02em}
    .m{font-size:12px;color:var(--muted)}
    .slot-bar{display:grid;grid-template-columns:repeat(20,1fr);gap:5px;margin-top:10px}
    @media (max-width:720px){.slot-bar{grid-template-columns:repeat(10,1fr)}}
    .slot-pip{height:24px;border-radius:6px;background:rgba(255,255,255,.05);border:1px solid rgba(255,255,255,.08);display:flex;align-items:center;justify-content:center;font:600 10px/1 ui-monospace,Consolas,monospace;color:rgba(255,255,255,.32);transition:background .2s,border-color .2s,box-shadow .2s}
    .slot-pip.is-busy{background:linear-gradient(135deg,rgba(255,62,165,.38),rgba(34,211,238,.36));border-color:rgba(34,211,238,.72);color:#fff;box-shadow:0 0 10px rgba(34,211,238,.35)}
    .cols{display:grid;grid-template-columns:1fr 1.35fr;gap:14px;margin-top:14px}
    @media (max-width:920px){.cols{grid-template-columns:1fr}}
    .sec-h{display:flex;align-items:center;justify-content:space-between;gap:10px;margin:0 0 10px}
    .sec-h h2{margin:0;font-size:15px;display:flex;align-items:center;gap:8px}
    table{width:100%;border-collapse:collapse;font-size:13px}
    th,td{text-align:left;padding:7px 8px;border-bottom:1px solid var(--line);white-space:nowrap}
    th{font-size:11px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted)}
    .tscroll{overflow-x:auto;max-height:400px;overflow-y:auto}
    .badge{display:inline-block;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:.04em}
    .b-ok{background:rgba(52,211,153,.15);color:var(--ok)}
    .b-warn{background:rgba(251,191,36,.15);color:var(--warn)}
    .b-bad{background:rgba(251,113,133,.16);color:var(--bad)}
    .b-op{background:rgba(34,211,238,.14);color:var(--cyan)}
    .b-live{background:rgba(255,62,165,.18);color:#ff7ac6}
    .mono{font-family:ui-monospace,SFMono-Regular,Consolas,monospace;font-size:12px}
    .errbox{background:#0b101d;border:1px solid var(--line);border-radius:10px;padding:10px 12px;font:12px/1.55 ui-monospace,SFMono-Regular,Consolas,monospace;color:#fda4af;max-height:190px;overflow:auto;white-space:pre-wrap;word-break:break-word}
    .login{max-width:410px;margin:12vh auto;background:var(--panel);border:1px solid var(--line);border-radius:16px;padding:26px}
    .login h1{margin:0 0 6px;font-size:20px}
    .login p{margin:0 0 18px;color:var(--muted);font-size:13px}
    .login input{width:100%;padding:11px 12px;border-radius:10px;border:1px solid var(--line);background:#0b101d;color:var(--txt);font:14px inherit;margin-bottom:12px}
    .login .err{color:var(--bad);font-size:13px;margin-bottom:10px}
    label.chk{display:inline-flex;align-items:center;gap:6px;font-size:12px;color:var(--muted);cursor:pointer}
  </style>
</head>
<body>
<?php if (!$authed): ?>
  <form class="login" method="post" action="/relay-admin.php">
    <input type="hidden" name="action" value="login">
    <h1>Priority Relay Admin</h1>
    <p>Enter your private Vice Custom relay passcode to inspect live jobs, queue health, and slot usage in real time.</p>
    <?php if ($loginError !== ''): ?><div class="err"><?= vc_e($loginError) ?></div><?php endif; ?>
    <input type="password" name="passcode" placeholder="Admin passcode" autocomplete="current-password" autofocus required>
    <button type="submit" class="btn-primary" style="width:100%">Unlock Dashboard</button>
  </form>
<?php else: ?>
  <div class="wrap">
    <div class="top">
      <div class="brand">
        <h1>Vice Custom · Priority Relay Admin</h1>
        <span class="pill pill-live" id="live-pill"><span class="dot ok pulse"></span><span>LIVE · 1.5s</span></span>
        <span class="pill" id="state-pill"><span class="dot ok"></span><span>Loading…</span></span>
      </div>
      <div class="actions">
        <label class="chk"><input type="checkbox" id="auto-ref" checked> Real-time (1.5s)</label>
        <button type="button" id="btn-ref">Refresh</button>
        <form method="post" action="/relay-admin.php" style="margin:0">
          <input type="hidden" name="action" value="logout">
          <button type="submit">Sign out</button>
        </form>
      </div>
    </div>

    <div class="grid" id="kpis"></div>

    <section class="card">
      <div class="sec-h">
        <h2><span class="dot ok pulse" id="inflight-dot"></span>Live Active Slots &amp; In-Flight Jobs</h2>
        <span class="m" id="inflight-summary">—</span>
      </div>
      <div class="slot-bar" id="slot-bar"></div>
      <div class="tscroll" style="margin-top:12px">
        <table>
          <thead><tr><th>Slot</th><th>Type</th><th>Operation</th><th>Stage</th><th>Elapsed</th><th>Payload</th><th>Client</th></tr></thead>
          <tbody id="live-jobs"></tbody>
        </table>
      </div>
    </section>

    <div class="cols">
      <section class="card">
        <div class="sec-h">
          <h2>GarlicSaves Service API Jobs</h2>
          <span class="m" id="gs-jobs-count">—</span>
        </div>
        <div class="tscroll">
          <table>
            <thead><tr><th>Time</th><th>Job ID</th><th>Op</th><th>Status</th></tr></thead>
            <tbody id="gs-jobs"></tbody>
          </table>
        </div>
      </section>

      <section class="card">
        <div class="sec-h">
          <h2>Vice Custom Relay Activity (Keys + Saves)</h2>
          <span class="m" id="vc-jobs-count">—</span>
        </div>
        <div class="tscroll">
          <table>
            <thead><tr><th>Time</th><th>Op</th><th>Result</th><th>Duration</th><th>Size</th><th>Ver</th></tr></thead>
            <tbody id="vc-jobs"></tbody>
          </table>
        </div>
      </section>
    </div>

    <section class="card" style="margin-top:14px">
      <div class="sec-h">
        <h2>Relay Diagnostic Log (Redacted)</h2>
        <span class="m" id="updated-at">—</span>
      </div>
      <div id="err-area"></div>
    </section>
  </div>

  <script>
    const STATE = Object.assign({relay:null, account:null, garlic_jobs:[], garlic_stats:{}, server_now:Date.now()/1000}, <?= json_encode($snap, JSON_UNESCAPED_SLASHES) ?>);
    let clockSkewMs = (STATE.server_now * 1000) - Date.now();

    const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    const fmtTime = ts => {
      if (!ts) return '—';
      const d = typeof ts === 'number' ? new Date(ts * 1000) : new Date(ts.includes('T') ? ts : ts.replace(' ', 'T') + 'Z');
      return isNaN(d) ? String(ts) : d.toLocaleTimeString([], {hour:'2-digit', minute:'2-digit', second:'2-digit'});
    };
    const fmtSize = b => !b ? '—' : b >= 1048576 ? (b / 1048576).toFixed(1) + ' MB' : b >= 1024 ? Math.round(b / 1024) + ' KB' : b + ' B';
    const fmtMs = ms => ms == null ? '—' : ms >= 1000 ? (ms / 1000).toFixed(1) + 's' : Math.round(ms) + 'ms';
    const statusBadge = st => {
      const s = String(st || '').toLowerCase();
      const cls = s === 'done' || s === 'ok' ? 'b-ok' : (s === 'pending' || s === 'running' || s === 'queued') ? 'b-warn' : 'b-bad';
      return `<span class="badge ${cls}">${esc(s || '—')}</span>`;
    };

    function renderLive() {
      const r = STATE.relay;
      if (!r) return;
      const a = STATE.account, g = STATE.garlic_stats || {}, c = r.counts || {};
      const stDot = r.state === 'idle' ? 'ok' : (r.state === 'queued' || r.state === 'busy') ? 'warn' : 'bad';
      const activeSaves = r.active_saves ?? r.active ?? 0;
      const activeKeys = r.active_keys ?? 0;
      const cap = r.capacity ?? 20;
      document.getElementById('state-pill').innerHTML =
        `<span class="dot ${stDot}"></span><span>Relay ${esc(r.state.toUpperCase())} · ${activeSaves}/${cap} saves${activeKeys ? ` · ${activeKeys} keys` : ''}</span>`;

      const okSum = (c.keys_ok||0) + (c.decrypt_ok||0) + (c.encrypt_ok||0) + (c.resign_ok||0);
      const saveErrSum = (c.decrypt_err||0) + (c.encrypt_err||0) + (c.resign_err||0);
      const errSum = (c.keys_err||0) + saveErrSum;
      const activeWorkers = (g.workers_online > 0) ? g.workers_online : ((g.free_running || 0) + (g.priority_running || 0));

      document.getElementById('kpis').innerHTML = [
        {k:'Save Slots Active', v:`${activeSaves} / ${cap}`, m:`${activeKeys} live key${activeKeys===1?'':'s'} · State: ${r.state}`},
        {k:'Priority Queue', v:g.priority_queued ?? '—', m:`${g.priority_running ?? 0} running · ${activeWorkers || '—'} workers`},
        {k:'Free Queue (Bypassed)', v:g.free_queued ?? '—', m:`${g.online_now ?? '—'} online · ${g.spm ? g.spm + '/min' : 'Users skip'}`},
        {k:'GarlicSaves Service Tier', v:a ? `${a.save_concurrency ?? 20} slots` : '—', m:a ? `${a.username} (${a.tier}) · PPR: ${a.ppr_concurrency ?? 'Unlimited'}` : 'Checking tier…'},
        {k:'Relay Keys (PPR)', v:c.keys_ok || 0, m:`${c.keys_err || 0} errors since telemetry start`},
        {k:'Relay Save Jobs', v:(c.decrypt_ok||0)+(c.encrypt_ok||0)+(c.resign_ok||0), m:`D:${c.decrypt_ok||0} · E:${c.encrypt_ok||0} · R:${c.resign_ok||0} · Err:${saveErrSum}`},
      ].map(x => `<div class="card"><div class="k">${esc(x.k)}</div><div class="v">${esc(x.v)}</div><div class="m">${esc(x.m)}</div></div>`).join('');

      // 20-slot live pip bar
      const busySet = new Set(r.busy_slots || []);
      let barHtml = '';
      for (let i = 0; i < cap; i++) {
        barHtml += `<div class="slot-pip${busySet.has(i) ? ' is-busy' : ''}" title="Slot #${i + 1}${busySet.has(i) ? ' (ACTIVE)' : ' (idle)'}">${i + 1}</div>`;
      }
      document.getElementById('slot-bar').innerHTML = barHtml;

      // Live in-flight table
      const inf = r.inflight || [];
      document.getElementById('inflight-summary').textContent = inf.length
        ? `${activeSaves} save slot${activeSaves===1?'':'s'} + ${activeKeys} key derivation${activeKeys===1?'':'s'} running right now`
        : `All ${cap} save slots idle right now — updates every 1.5s`;
      const dotEl = document.getElementById('inflight-dot');
      dotEl.className = 'dot pulse ' + (inf.length ? 'warn' : 'ok');

      const nowSrv = Date.now() + clockSkewMs;
      document.getElementById('live-jobs').innerHTML = inf.length ? inf.map(it => {
        const elMs = Math.max(0, nowSrv - (it.started * 1000));
        return `<tr>
          <td class="mono">${it.slot != null ? '#' + (it.slot + 1) : 'PPR'}</td>
          <td><span class="badge ${it.kind==='keys'?'b-op':'b-live'}">${esc(it.kind)}</span></td>
          <td><span class="badge b-op">${esc(it.op)}</span></td>
          <td><span class="badge b-warn">${esc(it.stage)}</span></td>
          <td class="mono" data-started="${it.started}">${esc(fmtMs(elMs))}</td>
          <td class="mono">${esc(fmtSize(it.bytes))}</td>
          <td class="mono">${esc(it.ver || '—')}</td>
        </tr>`;
      }).join('') : `<tr><td colspan="7" class="m">No jobs currently in flight — any active save decrypt/encrypt/resign or transfer key appears here immediately.</td></tr>`;

      const vj = r.recent || [];
      document.getElementById('vc-jobs-count').textContent = `${vj.length} recent · ${okSum} ok / ${errSum} err`;
      document.getElementById('vc-jobs').innerHTML = vj.length ? vj.map(j =>
        `<tr><td>${esc(fmtTime(j.ts))}</td><td><span class="badge b-op">${esc(j.op)}</span></td><td>${j.ok ? statusBadge('ok') : `<span class="badge b-bad">${esc(j.status)} ${esc(j.code)}</span>`}</td><td class="mono">${esc(fmtMs(j.ms))}</td><td class="mono">${esc(fmtSize(j.bytes))}</td><td class="mono">${esc(j.ver || '—')}</td></tr>`
      ).join('') : `<tr><td colspan="6" class="m">No relay activity recorded yet.</td></tr>`;

      const errs = r.errors || [];
      document.getElementById('err-area').innerHTML = errs.length
        ? `<div class="errbox">${esc(errs.join('\n'))}</div>`
        : `<span class="badge b-ok">0 relay errors recorded</span>`;
      document.getElementById('updated-at').textContent = 'Live sync ' + fmtTime(STATE.generated_at);
    }

    function renderUpstream() {
      const gj = STATE.garlic_jobs || [];
      document.getElementById('gs-jobs-count').textContent = `${gj.length} shown · live every 5s`;
      document.getElementById('gs-jobs').innerHTML = gj.length ? gj.map(j =>
        `<tr><td>${esc(fmtTime(j.created_at))}</td><td class="mono">${esc(j.id)}…</td><td><span class="badge b-op">${esc(j.operation)}</span></td><td>${statusBadge(j.status)}</td></tr>`
      ).join('') : `<tr><td colspan="4" class="m">No recent Service API save jobs returned.</td></tr>`;
    }

    let fastBusy = false, upBusy = false;
    async function pollFast() {
      if (fastBusy) return;
      fastBusy = true;
      try {
        const res = await fetch('/relay-admin.php?json=fast', {cache:'no-store'});
        if (res.status === 401) { location.reload(); return; }
        if (res.ok) {
          const d = await res.json();
          STATE.relay = d.relay;
          STATE.generated_at = d.generated_at;
          if (d.server_now) clockSkewMs = (d.server_now * 1000) - Date.now();
          renderLive();
        }
      } catch {} finally { fastBusy = false; }
    }
    async function pollUpstream() {
      if (upBusy) return;
      upBusy = true;
      try {
        const res = await fetch('/relay-admin.php?json=upstream', {cache:'no-store'});
        if (res.status === 401) { location.reload(); return; }
        if (res.ok) {
          const d = await res.json();
          if (d.account) STATE.account = d.account;
          STATE.garlic_jobs = d.garlic_jobs || [];
          STATE.garlic_stats = d.garlic_stats || {};
          renderUpstream();
          renderLive();
        }
      } catch {} finally { upBusy = false; }
    }

    // Smooth elapsed timer ticker for live in-flight rows (250ms)
    setInterval(() => {
      const cells = document.querySelectorAll('#live-jobs td[data-started]');
      if (!cells.length) return;
      const nowSrv = Date.now() + clockSkewMs;
      cells.forEach(td => {
        const st = Number(td.dataset.started) * 1000;
        if (st > 0) td.textContent = fmtMs(Math.max(0, nowSrv - st));
      });
    }, 250);

    document.getElementById('btn-ref').addEventListener('click', () => { pollFast(); pollUpstream(); });
    document.getElementById('auto-ref').addEventListener('change', (e) => {
      document.getElementById('live-pill').innerHTML = e.target.checked
        ? '<span class="dot ok pulse"></span><span>LIVE · 1.5s</span>'
        : '<span class="dot"></span><span>PAUSED</span>';
    });
    document.addEventListener('visibilitychange', () => {
      if (!document.hidden && document.getElementById('auto-ref').checked) { pollFast(); pollUpstream(); }
    });

    setInterval(() => { if (document.getElementById('auto-ref').checked && !document.hidden) pollFast(); }, 1500);
    setInterval(() => { if (document.getElementById('auto-ref').checked && !document.hidden) pollUpstream(); }, 5000);

    renderUpstream();
    renderLive();
  </script>
<?php endif; ?>
</body>
</html>
