<?php
declare(strict_types=1);

/**
 * Private Vice Custom Priority Relay Admin Dashboard (https://vicecustom.net/relay-admin.php)
 *
 * Ultra real-time architecture (zero page refreshes, zero DOM flicker):
 *   - ?stream=1      (Server-Sent Events / EventSource): 200ms server-side change detection pushing
 *                    instant deltas for all 40 save slots, live in-flight jobs, PPR keys, counters,
 *                    and recent activity; cleanly recycles every 42s (under LiteSpeed 60s & CF 100s).
 *   - ?json=fast     (<15ms local fallback if SSE is paused/reconnecting).
 *   - ?json=upstream (20s background sync for GarlicSaves /api/v1/stats, /api/v1/account, /api/v1/jobs).
 *
 * Protected by VC_RELAY_ADMIN_SECRET (stored only in gitignored website/includes/garlic_secret.php).
 * NEVER exposes VC_GARLIC_SERVICE_KEY, VC_GARLIC_INSTALLATION_ID, VC_RELAY_TOKENS, or any save data.
 */

require_once __DIR__ . '/includes/config.php';
require_once __DIR__ . '/includes/community.php';
require_once __DIR__ . '/includes/relay_live.php';
require_once __DIR__ . '/includes/vc_worker_queue.php';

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
const VC_ADMIN_TTL    = 2592000; // 30 days (stays unlocked continuously on a monitoring display)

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
        'path' => '/admin',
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
        header('Location: /admin');
        exit;
    }
    if (!vc_admin_login_rl()) {
        $loginError = 'Too many login attempts. Please wait 5 minutes.';
    } else {
        $pass = trim((string)($_POST['passcode'] ?? ''));
        if ($pass !== '' && hash_equals($adminSecret, $pass)) {
            $exp = time() + VC_ADMIN_TTL;
            vc_admin_set_cookie(vc_admin_cookie_token($exp, $adminSecret), $exp);
            header('Location: /admin');
            exit;
        }
        $loginError = 'Invalid admin passcode.';
    }
}

$authed = vc_admin_authed($adminSecret);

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

    $vcHb = [];
    if (is_file(VC_WORKER_HB_FILE)) {
        $hbRaw = @file_get_contents(VC_WORKER_HB_FILE);
        $hbDec = is_string($hbRaw) ? json_decode($hbRaw, true) : null;
        if (is_array($hbDec)) {
            $vcHb = $hbDec;
        }
    }
    $nowTs = time();
    $ps5Ts = (int)($vcHb['ps5'] ?? 0);
    $ps4Ts = (int)($vcHb['ps4'] ?? 0);
    $vcJobs = [];
    if (is_dir(VC_WORKER_QUEUE_DIR)) {
        foreach ((@scandir(VC_WORKER_QUEUE_DIR) ?: []) as $d) {
            if ($d === '.' || $d === '..') {
                continue;
            }
            $metaPath = VC_WORKER_QUEUE_DIR . DIRECTORY_SEPARATOR . $d . DIRECTORY_SEPARATOR . 'meta.json';
            if (!is_file($metaPath)) {
                continue;
            }
            $mRaw = @file_get_contents($metaPath);
            $meta = is_string($mRaw) ? json_decode($mRaw, true) : null;
            if (!is_array($meta)) {
                continue;
            }
            $vcJobs[] = [
                'id' => substr((string)($meta['id'] ?? $d), 0, 8),
                'platform' => (string)($meta['platform'] ?? 'ps5'),
                'operation' => (string)($meta['operation'] ?? ''),
                'status' => (string)($meta['status'] ?? ''),
                'created_at' => (int)($meta['created_at'] ?? 0),
                'updated_at' => (int)($meta['updated_at'] ?? 0),
                'error' => (string)($meta['error'] ?? ''),
            ];
        }
        usort($vcJobs, static fn(array $a, array $b): int => $b['created_at'] <=> $a['created_at']);
        $vcJobs = array_slice($vcJobs, 0, 60);
    }

    return [
        'server_now' => microtime(true),
        'generated_at' => $nowTs,
        'vc_workers' => [
            'ps5_online' => ($ps5Ts > 0 && ($nowTs - $ps5Ts) <= 90),
            'ps4_online' => ($ps4Ts > 0 && ($nowTs - $ps4Ts) <= 90),
            'ps5_age' => $ps5Ts > 0 ? max(0, $nowTs - $ps5Ts) : null,
            'ps4_age' => $ps4Ts > 0 ? max(0, $nowTs - $ps4Ts) : null,
            'queued' => count($vcJobs),
            'open_mode' => (count(vc_worker_configured_keys()) === 0),
            'jobs' => $vcJobs,
        ],
        'relay' => [
            'enabled' => $live['enabled'],
            'state' => $live['state'],
            'active' => $live['active'],
            'active_saves' => $live['active_saves'],
            'active_keys' => $live['active_keys'],
            'total_active' => $live['total_active'],
            'capacity' => $live['capacity'],
            'busy_slots' => $live['busy_slots'],
            'pools' => $live['pools'],
            'inflight' => $live['inflight'],
            'counts' => $relayStats['counts'],
            'recent' => $relayStats['recent'],
            'errors' => $errors,
        ],
    ];
}

// ---- Ultra Real-Time SSE Push Stream (?stream=1) ----
if (isset($_GET['stream'])) {
    if (!$authed) {
        http_response_code(401);
        header('Content-Type: text/plain; charset=ascii');
        echo 'unauthorized';
        exit;
    }
    @set_time_limit(50);
    @ini_set('zlib.output_compression', '0');
    @ini_set('output_buffering', '0');
    @ini_set('implicit_flush', '1');
    while (ob_get_level() > 0) {
        @ob_end_clean();
    }
    header('Content-Type: text/event-stream; charset=utf-8');
    header('Cache-Control: no-cache, no-store, must-revalidate');
    header('X-Accel-Buffering: no');
    header('X-LiteSpeed-Cache-Control: no-cache');
    header('Connection: keep-alive');

    // Initial 2 KiB comment pad so proxies/LiteSpeed flush chunked SSE frames immediately
    echo ':' . str_repeat(' ', 2048) . "\n";
    echo "retry: 300\n\n";
    @flush();

    $startAt = microtime(true);
    $lastSig = '';
    $lastPing = $startAt;

    // Recycle cleanly at 42s (well under LiteSpeed 60s & Cloudflare 100s) -> EventSource reconnects in 300ms
    while ((microtime(true) - $startAt) < 42.0) {
        if (connection_aborted()) {
            break;
        }
        $fast = vc_admin_fast_snapshot();
        $r = $fast['relay'];
        // Build lightweight change signature ignoring volatile elapsed_ms
        $infSig = [];
        foreach ($r['inflight'] as $it) {
            $infSig[] = $it['id'] . ':' . ($it['slot'] ?? 'k') . ':' . $it['stage'] . ':' . $it['pool'];
        }
        $vcw = $fast['vc_workers'] ?? [];
        $sig = $r['state'] . '|' . $r['active'] . '|' . $r['active_keys'] . '|'
            . implode(',', $r['busy_slots']) . '|' . implode(';', $infSig) . '|'
            . json_encode($r['counts']) . '|' . count($r['errors']) . '|'
            . json_encode($vcw) . '|'
            . (isset($r['recent'][0]['ts']) ? $r['recent'][0]['ts'] . ':' . ($r['recent'][0]['ms'] ?? 0) : '');

        $now = microtime(true);
        if ($sig !== $lastSig) {
            $lastSig = $sig;
            $lastPing = $now;
            echo "event: fast\n";
            echo 'data: ' . json_encode($fast, JSON_UNESCAPED_SLASHES) . "\n\n";
            @flush();
        } elseif (($now - $lastPing) >= 4.0) {
            $lastPing = $now;
            echo "event: ping\n";
            echo 'data: ' . json_encode(['server_now' => $now, 'ts' => time()]) . "\n\n";
            @flush();
        }
        usleep(200000); // 200ms (5 checks/sec)
    }
    exit;
}

if (isset($_GET['json'])) {
    if (!$authed) {
        http_response_code(401);
        header('Content-Type: application/json; charset=utf-8');
        echo json_encode(['error' => 'unauthorized']);
        exit;
    }
    header('Content-Type: application/json; charset=utf-8');
    echo json_encode(vc_admin_fast_snapshot(), JSON_UNESCAPED_SLASHES);
    exit;
}

$snap = $authed ? vc_admin_fast_snapshot() : null;
?><!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <meta name="robots" content="noindex,nofollow">
  <title>Vice Custom · Relay Mission Control</title>
  <style>
    :root{
      --bg:#060911;--bg2:#0b1120;--panel:rgba(14,20,36,.86);--panel2:rgba(22,31,54,.9);
      --line:rgba(255,255,255,.08);--line2:rgba(255,255,255,.16);
      --txt:#f3f6ff;--muted:#8fa3c6;--dim:#5d7094;
      --pink:#ff3ea5;--coral:#ff6b6b;--cyan:#22d3ee;--violet:#8b5cf6;
      --ok:#34d399;--warn:#fbbf24;--bad:#fb7185;
    }
    *{box-sizing:border-box}
    body{
      margin:0;min-height:100vh;color:var(--txt);
      font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Inter,sans-serif;
      background:
        radial-gradient(ellipse 55% 40% at 10% -8%,rgba(255,62,165,.20),transparent 65%),
        radial-gradient(ellipse 50% 38% at 90% -6%,rgba(34,211,238,.17),transparent 65%),
        radial-gradient(ellipse 60% 45% at 50% 108%,rgba(139,92,246,.14),transparent 60%),
        var(--bg);
      -webkit-font-smoothing:antialiased;
    }
    .wrap{max-width:1280px;margin:0 auto;padding:22px 20px 56px}

    /* Top Navigation Bar */
    .top{
      display:flex;align-items:center;justify-content:space-between;gap:14px;flex-wrap:wrap;
      margin-bottom:20px;padding:12px 16px;border-radius:16px;
      background:var(--panel);backdrop-filter:blur(16px);
      border:1px solid var(--line);box-shadow:0 14px 36px rgba(0,0,0,.38);
    }
    .brand{display:flex;align-items:center;gap:11px;flex-wrap:wrap}
    .logo-mark{
      width:34px;height:34px;border-radius:10px;display:grid;place-items:center;flex-shrink:0;
      font:800 13px/1 inherit;letter-spacing:-.03em;color:#fff;
      background:linear-gradient(135deg,var(--pink),var(--violet) 55%,var(--cyan));
      box-shadow:0 0 18px rgba(255,62,165,.35);
    }
    .brand-txt{display:flex;flex-direction:column;gap:1px}
    .brand h1{
      margin:0;font-size:17px;font-weight:800;letter-spacing:-.02em;
      background:linear-gradient(90deg,#fff 15%,#ffd2ec 60%,#a5f3fc 100%);
      -webkit-background-clip:text;background-clip:text;color:transparent;
    }
    .brand-sub{font-size:11px;color:var(--muted);letter-spacing:.04em;text-transform:uppercase;font-weight:600}

    .pill{
      display:inline-flex;align-items:center;gap:7px;padding:6px 12px;border-radius:999px;
      font-size:12px;font-weight:600;background:rgba(255,255,255,.05);
      border:1px solid var(--line);text-decoration:none;color:var(--txt);transition:.15s;
    }
    .pill-live{background:rgba(52,211,153,.12);border-color:rgba(52,211,153,.35);color:var(--ok)}
    .pill-dl{background:rgba(34,211,238,.09);border-color:rgba(34,211,238,.28);color:#a5f3fc}
    .pill-dl:hover{background:rgba(34,211,238,.2);border-color:rgba(34,211,238,.55);color:#fff;transform:translateY(-1px)}
    .dot{width:8px;height:8px;border-radius:50%;background:var(--dim);flex-shrink:0}
    .dot.ok{background:var(--ok);box-shadow:0 0 10px var(--ok)}
    .dot.warn{background:var(--warn);box-shadow:0 0 10px var(--warn)}
    .dot.bad{background:var(--bad);box-shadow:0 0 10px var(--bad)}
    .dot.pulse{animation:vcPulse 1.3s ease-in-out infinite}
    @keyframes vcPulse{0%,100%{opacity:1;transform:scale(1)}50%{opacity:.35;transform:scale(.82)}}
    @keyframes vcRowFlash{0%{background:rgba(34,211,238,.22)}100%{background:transparent}}
    @keyframes vcDoneGlow{0%{background:rgba(52,211,153,.45);border-color:var(--ok);box-shadow:0 0 14px rgba(52,211,153,.55);color:#fff}100%{background:rgba(255,255,255,.045);border-color:rgba(255,255,255,.08);box-shadow:none;color:rgba(255,255,255,.32)}}

    .actions{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
    button,.btn{
      appearance:none;border:1px solid var(--line);background:var(--panel2);color:var(--txt);
      padding:7px 13px;border-radius:10px;font:600 12.5px/1 inherit;cursor:pointer;transition:.15s;
    }
    button:hover{border-color:var(--line2);background:#1f2e4e}
    .btn-primary{background:linear-gradient(135deg,var(--pink),var(--coral));border:0;color:#fff;box-shadow:0 8px 20px rgba(255,62,165,.3)}
    .btn-primary:hover{filter:brightness(1.08);transform:translateY(-1px)}

    /* Hero Worker Node Cards */
    .nodes{display:grid;grid-template-columns:1.15fr 1fr;gap:14px;margin-bottom:16px}
    @media (max-width:860px){.nodes{grid-template-columns:1fr}}
    .node-card{
      position:relative;overflow:hidden;background:var(--panel);backdrop-filter:blur(14px);
      border:1px solid var(--line);border-radius:16px;padding:18px 20px;
      box-shadow:0 12px 32px rgba(0,0,0,.3);transition:border-color .2s;
    }
    .node-card::before{content:"";position:absolute;inset:0 0 auto 0;height:3px;background:linear-gradient(90deg,var(--pink),var(--violet),var(--cyan));opacity:.75}
    .node-card.is-online{border-color:rgba(52,211,153,.28)}
    .node-card.is-online::before{background:linear-gradient(90deg,var(--ok),var(--cyan));opacity:1}
    .node-top{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:8px}
    .node-title{display:flex;align-items:center;gap:9px;font-size:15px;font-weight:700;letter-spacing:-.01em}
    .node-sub{font-size:13px;color:var(--muted);margin-bottom:11px}
    .hb-track{height:4px;border-radius:999px;background:rgba(255,255,255,.07);overflow:hidden;margin-bottom:12px}
    .hb-fill{height:100%;width:0%;border-radius:999px;background:linear-gradient(90deg,var(--ok),var(--cyan));transition:width .4s ease}
    .hb-fill.is-off{background:rgba(251,191,36,.45)}
    .cmd-bar{
      display:flex;align-items:center;justify-content:space-between;gap:10px;
      background:rgba(6,9,17,.8);border:1px solid var(--line);border-radius:10px;padding:8px 11px;
    }
    .cmd-bar code{font:12px/1.4 ui-monospace,SFMono-Regular,Consolas,monospace;color:#a5f3fc;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
    .cmd-copy{padding:5px 10px;font-size:11px;border-radius:7px;flex-shrink:0}

    /* 4-Card KPI Strip */
    .grid{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-bottom:16px}
    @media (max-width:960px){.grid{grid-template-columns:repeat(2,1fr)}}
    @media (max-width:520px){.grid{grid-template-columns:1fr}}
    .card{
      background:var(--panel);backdrop-filter:blur(14px);border:1px solid var(--line);
      border-radius:16px;padding:16px 18px;box-shadow:0 10px 26px rgba(0,0,0,.24);transition:border-color .15s;
    }
    .card:hover{border-color:var(--line2)}
    .kpi{position:relative;overflow:hidden}
    .kpi::after{content:"";position:absolute;inset:auto 0 0 0;height:2px;background:linear-gradient(90deg,rgba(255,62,165,.55),rgba(34,211,238,.55));opacity:.45}
    .k{font-size:11px;text-transform:uppercase;letter-spacing:.08em;color:var(--muted);font-weight:700}
    .v{font-size:28px;font-weight:800;margin:6px 0 4px;letter-spacing:-.03em;font-variant-numeric:tabular-nums}
    .v.is-ok{color:var(--ok)}.v.is-warn{color:var(--warn)}.v.is-cyan{color:var(--cyan)}.v.is-pink{color:#ff82c8}
    .m{font-size:12px;color:var(--muted)}

    /* Filter Chips */
    .filters{display:inline-flex;gap:5px;background:rgba(6,9,17,.65);padding:3px;border-radius:10px;border:1px solid var(--line)}
    .fbtn{padding:4px 10px;border:0;background:transparent;color:var(--muted);border-radius:7px;font-size:11.5px;font-weight:700;cursor:pointer}
    .fbtn:hover{color:var(--txt);background:rgba(255,255,255,.06)}
    .fbtn.is-on{background:linear-gradient(135deg,rgba(255,62,165,.28),rgba(34,211,238,.25));color:#fff}

    /* Slot Matrix & Tables */
    .slot-group{margin-top:10px}
    .slot-group-h{display:flex;justify-content:space-between;align-items:center;font-size:11px;color:var(--muted);margin-bottom:6px;letter-spacing:.05em;text-transform:uppercase;font-weight:700}
    .slot-bar{display:grid;grid-template-columns:repeat(20,1fr);gap:5px}
    @media (max-width:720px){.slot-bar{grid-template-columns:repeat(10,1fr)}}
    .slot-pip{height:24px;border-radius:6px;background:rgba(255,255,255,.04);border:1px solid rgba(255,255,255,.07);display:flex;align-items:center;justify-content:center;font:600 10px/1 ui-monospace,Consolas,monospace;color:rgba(255,255,255,.28);transition:.15s}
    .slot-pip.is-busy{background:linear-gradient(135deg,rgba(255,62,165,.55),rgba(34,211,238,.52));border-color:rgba(34,211,238,.9);color:#fff;box-shadow:0 0 14px rgba(34,211,238,.45)}
    .slot-pip.is-done-flash{animation:vcDoneGlow 1.6s ease-out}

    .cols{display:grid;grid-template-columns:1fr 1.45fr;gap:14px;margin-top:14px}
    @media (max-width:960px){.cols{grid-template-columns:1fr}}
    .sec-h{display:flex;align-items:center;justify-content:space-between;gap:10px;margin:0 0 12px;flex-wrap:wrap}
    .sec-h h2{margin:0;font-size:15px;font-weight:700;display:flex;align-items:center;gap:8px;letter-spacing:-.01em}
    table{width:100%;border-collapse:collapse;font-size:13px}
    th,td{text-align:left;padding:8px 9px;border-bottom:1px solid var(--line);white-space:nowrap}
    th{position:sticky;top:0;background:#0e1526;font-size:10.5px;text-transform:uppercase;letter-spacing:.07em;color:var(--muted);z-index:1}
    tbody tr:hover{background:rgba(255,255,255,.03)}
    tr.is-new{animation:vcRowFlash 1.8s ease-out}
    .tscroll{overflow-x:auto;max-height:380px;overflow-y:auto;border-radius:10px}

    .badge{display:inline-flex;align-items:center;gap:5px;padding:3px 9px;border-radius:999px;font-size:10.5px;font-weight:700;text-transform:uppercase;letter-spacing:.05em}
    .b-ok{background:rgba(52,211,153,.14);color:var(--ok);border:1px solid rgba(52,211,153,.3)}
    .b-warn{background:rgba(251,191,36,.14);color:var(--warn);border:1px solid rgba(251,191,36,.3)}
    .b-bad{background:rgba(251,113,133,.15);color:var(--bad);border:1px solid rgba(251,113,133,.3)}
    .b-op{background:rgba(34,211,238,.12);color:var(--cyan);border:1px solid rgba(34,211,238,.26)}
    .b-live{background:rgba(255,62,165,.16);color:#ff88cc;border:1px solid rgba(255,62,165,.32)}
    .mono{font-family:ui-monospace,SFMono-Regular,Consolas,monospace;font-size:12px;font-variant-numeric:tabular-nums}
    .errbox{background:rgba(6,9,17,.85);border:1px solid var(--line);border-radius:11px;padding:12px 14px;font:12px/1.6 ui-monospace,SFMono-Regular,Consolas,monospace;color:#fda4af;max-height:190px;overflow:auto;white-space:pre-wrap;word-break:break-word}
    details.fold{margin-top:14px}
    details.fold > summary{list-style:none;cursor:pointer;display:flex;align-items:center;justify-content:space-between;gap:10px;font-size:14px;font-weight:700}
    details.fold > summary::-webkit-details-marker{display:none}
    details.fold[open] > summary{margin-bottom:12px}

    .login{max-width:410px;margin:13vh auto;background:var(--panel);backdrop-filter:blur(18px);border:1px solid var(--line);border-radius:20px;padding:30px;box-shadow:0 24px 60px rgba(0,0,0,.5)}
    .login-brand{display:flex;align-items:center;gap:11px;margin-bottom:14px}
    .login h1{margin:0;font-size:20px;font-weight:800;background:linear-gradient(90deg,#fff,#ff9ed2,#a5f3fc);-webkit-background-clip:text;background-clip:text;color:transparent}
    .login p{margin:0 0 18px;color:var(--muted);font-size:13px;line-height:1.55}
    .login input{width:100%;padding:12px 14px;border-radius:11px;border:1px solid var(--line);background:rgba(6,9,17,.85);color:var(--txt);font:14px inherit;margin-bottom:12px;outline:none;transition:.15s}
    .login input:focus{border-color:var(--cyan);box-shadow:0 0 0 3px rgba(34,211,238,.18)}
    .login .err{color:var(--bad);font-size:13px;margin-bottom:10px}
  </style>
</head>
<body>
<?php if (!$authed): ?>
  <form class="login" method="post" action="/admin">
    <input type="hidden" name="action" value="login">
    <div class="login-brand"><span class="logo-mark">VC</span><h1>Vice Custom Admin</h1></div>
    <p>Enter your admin passcode to monitor live Vice Custom workers, queue throughput, and relay telemetry.</p>
    <?php if ($loginError !== ''): ?><div class="err"><?= vc_e($loginError) ?></div><?php endif; ?>
    <input type="password" name="passcode" placeholder="Admin passcode" autocomplete="current-password" autofocus required>
    <button type="submit" class="btn-primary" style="width:100%;padding:11px 14px;font-size:14px">Unlock Mission Control</button>
  </form>
<?php else: ?>
  <div class="wrap">
    <div class="top">
      <div class="brand">
        <span class="logo-mark">VC</span>
        <div class="brand-txt">
          <h1>Vice Custom · Relay Mission Control</h1>
          <span class="brand-sub">vice-worker-v1 · Live Telemetry</span>
        </div>
        <span class="pill pill-live" id="live-pill"><span class="dot ok pulse"></span><span id="live-mode">LIVE · 200ms</span></span>
        <span class="pill" id="state-pill"><span class="dot ok"></span><span>Connecting…</span></span>
      </div>
      <div class="actions">
        <a class="pill pill-dl" href="/worker/vice-worker-ps5.elf" download>↓ PS5 ELF</a>
        <a class="pill pill-dl" href="/worker/vice-worker-ps4.elf" download>↓ PS4 ELF</a>
        <form method="post" action="/admin" style="margin:0">
          <input type="hidden" name="action" value="logout">
          <button type="submit">Sign out</button>
        </form>
      </div>
    </div>

    <div class="nodes">
      <section class="node-card" id="vc-ps5-node">
        <div class="node-top">
          <div class="node-title"><span class="dot warn" id="vcw-dot"></span>PS5 Worker Node <span class="badge b-op">Primary</span></div>
          <span class="badge b-warn" id="vcw-ps5-badge">OFFLINE</span>
        </div>
        <div class="node-sub" id="vcw-summary">Checking worker heartbeats…</div>
        <div class="hb-track"><div class="hb-fill is-off" id="vcw-ps5-bar"></div></div>
        <div class="cmd-bar">
          <code id="vcw-cmd">cat vice-worker-ps5.elf | nc -w 2 &lt;PS5_IP&gt; 9021</code>
          <button type="button" class="cmd-copy" onclick="navigator.clipboard?.writeText(document.getElementById('vcw-cmd').textContent);this.textContent='Copied!';setTimeout(()=>this.textContent='Copy',1400)">Copy</button>
        </div>
      </section>

      <section class="node-card" id="vc-ps4-node">
        <div class="node-top">
          <div class="node-title"><span class="dot warn" id="vcw-ps4-dot"></span>PS4 Worker &amp; Access Mode</div>
          <span class="badge b-warn" id="vcw-ps4-badge">OFFLINE</span>
        </div>
        <div class="node-sub" id="vcw-ps4-summary">Waiting for PS4 worker check-in…</div>
        <div class="hb-track"><div class="hb-fill is-off" id="vcw-ps4-bar"></div></div>
        <div class="cmd-bar">
          <code>http://vicecustom.net/api/vc-worker/next</code>
          <span class="badge b-ok" id="vcw-mode-badge">OPEN COMMUNITY</span>
        </div>
      </section>
    </div>

    <div class="grid" id="kpis"></div>

    <div class="cols">
      <section class="card">
        <div class="sec-h">
          <h2><span class="dot ok pulse" id="vcw-q-dot"></span>Worker API Queue</h2>
          <span class="m" id="vcw-jobs-count">—</span>
        </div>
        <div class="tscroll">
          <table>
            <thead><tr><th>Time</th><th>Platform</th><th>Job ID</th><th>Op</th><th>Status</th></tr></thead>
            <tbody id="vcw-jobs"></tbody>
          </table>
        </div>
      </section>

      <section class="card">
        <div class="sec-h">
          <h2>Relay Activity</h2>
          <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">
            <div class="filters" id="act-filters">
              <button type="button" class="fbtn is-on" data-f="all">All</button>
              <button type="button" class="fbtn" data-f="keys">Keys</button>
              <button type="button" class="fbtn" data-f="saves">Saves</button>
              <button type="button" class="fbtn" data-f="err">Errors</button>
            </div>
            <span class="m" id="vc-jobs-count">—</span>
          </div>
        </div>
        <div class="tscroll">
          <table>
            <thead><tr><th>Time</th><th>Backend</th><th>Op</th><th>Result</th><th>Duration</th><th>Size</th><th>Ver</th></tr></thead>
            <tbody id="vc-jobs"></tbody>
          </table>
        </div>
      </section>
    </div>

    <details class="card fold" open>
      <summary>
        <span style="display:inline-flex;align-items:center;gap:8px"><span class="dot ok pulse" id="inflight-dot"></span>Live Active Slots &amp; In-Flight Jobs</span>
        <span class="m" id="inflight-summary">—</span>
      </summary>
      <div id="slot-bar"></div>
      <div class="tscroll" style="margin-top:12px">
        <table>
          <thead><tr><th>Slot</th><th>Backend</th><th>Type</th><th>Operation</th><th>Stage</th><th>Elapsed</th><th>Payload</th><th>Client</th></tr></thead>
          <tbody id="live-jobs"></tbody>
        </table>
      </div>
    </details>

    <details class="card fold">
      <summary>
        <span>Relay Diagnostic Log (Redacted)</span>
        <span class="m" id="updated-at">—</span>
      </summary>
      <div id="err-area"></div>
    </details>
  </div>

  <script>
    const STATE = Object.assign(
      {relay:null, vc_workers:{ps5_online:false,ps4_online:false,queued:0,open_mode:true,jobs:[]}, server_now:Date.now()/1000},
      <?= json_encode($snap, JSON_UNESCAPED_SLASHES) ?>
    );
    let clockSkewMs = (STATE.server_now * 1000) - Date.now();
    let prevBusy = new Set();
    let lastRecentKey = '';
    let lastKpiSig = '', lastInfSig = '', lastVcSig = '', lastErrSig = '', lastGsSig = '', slotLayoutSig = '';
    let sseConnected = false, sseEvents = 0, actFilter = 'all';
    document.getElementById('act-filters')?.addEventListener('click', (ev) => {
      const btn = ev.target.closest?.('.fbtn');
      if (!btn) return;
      actFilter = btn.dataset.f || 'all';
      document.querySelectorAll('#act-filters .fbtn').forEach(b => b.classList.toggle('is-on', b === btn));
      lastVcSig = '';
      renderLive();
    });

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

    function ensureSlotBars(pools, cap) {
      const sig = pools.map(p => `${p.label}:${p.slot_start}:${p.capacity}`).join('|') + ':' + cap;
      if (sig === slotLayoutSig) return;
      slotLayoutSig = sig;
      document.getElementById('slot-bar').innerHTML = pools.map((p, idx) => {
        let pips = '';
        for (let i = p.slot_start; i < p.slot_start + p.capacity; i++) {
          pips += `<div class="slot-pip" id="slot-pip-${i}" title="${esc(p.label)} · Slot #${i + 1} (idle)">${i + 1}</div>`;
        }
        return `<div class="slot-group"><div class="slot-group-h"><span>${esc(p.label)} · Slots ${p.slot_start + 1}–${p.slot_start + p.capacity}</span><span id="slot-pool-cnt-${idx}">0 / ${p.capacity} active</span></div><div class="slot-bar">${pips}</div></div>`;
      }).join('');
    }

    function renderLive() {
      const r = STATE.relay;
      if (!r) return;
      const g = STATE.garlic_stats || {}, c = r.counts || {};
      const stDot = r.state === 'idle' ? 'ok' : (r.state === 'queued' || r.state === 'busy') ? 'warn' : 'bad';
      const activeSaves = r.active_saves ?? r.active ?? 0;
      const activeKeys = r.active_keys ?? 0;
      const cap = r.capacity ?? 40;
      document.getElementById('state-pill').innerHTML =
        `<span class="dot ${stDot}"></span><span>Relay ${esc(r.state.toUpperCase())} · ${activeSaves}/${cap} saves${activeKeys ? ` · ${activeKeys} key${activeKeys===1?'':'s'} live` : ''}</span>`;

      // KPIs (diff-patched only when values actually change -> zero DOM thrash)
      const okSum = (c.keys_ok||0) + (c.decrypt_ok||0) + (c.encrypt_ok||0) + (c.resign_ok||0);
      const saveErrSum = (c.decrypt_err||0) + (c.encrypt_err||0) + (c.resign_err||0);
      const errSum = (c.keys_err||0) + saveErrSum;
      const vcw = STATE.vc_workers || {};
      const ps5State = vcw.ps5_online ? 'ONLINE' : 'OFFLINE';
      const ps4State = vcw.ps4_online ? 'ONLINE' : 'OFFLINE';
      const ps5Meta = vcw.ps5_age != null ? `Last check-in ${vcw.ps5_age}s ago` : 'Waiting for vice-worker-ps5.elf';
      const ps4Meta = vcw.ps4_age != null ? `Last check-in ${vcw.ps4_age}s ago` : 'Waiting for vice-worker-ps4.elf';
      const totOps = okSum + errSum;
      const ratePct = totOps > 0 ? ((okSum / totOps) * 100).toFixed(1) + '%' : '100%';
      const kpiSig = `${activeSaves}|${activeKeys}|${cap}|${r.state}|${vcw.queued}|${vcw.open_mode}|${c.keys_ok}|${c.keys_err}|${c.decrypt_ok}|${c.encrypt_ok}|${c.resign_ok}|${saveErrSum}`;
      if (kpiSig !== lastKpiSig) {
        lastKpiSig = kpiSig;
        document.getElementById('kpis').innerHTML = [
          {k:'Success Rate', v:ratePct, cls:errSum===0?'is-ok':'is-cyan', m:`${okSum} succeeded · ${errSum} errors`},
          {k:'Transfer Keys (PPR)', v:c.keys_ok || 0, cls:'is-cyan', m:`${activeKeys} live · ${c.keys_err || 0} errors`},
          {k:'Save Jobs Completed', v:(c.decrypt_ok||0)+(c.encrypt_ok||0)+(c.resign_ok||0), cls:'is-ok', m:`D:${c.decrypt_ok||0} · E:${c.encrypt_ok||0} · R:${c.resign_ok||0} · Err:${saveErrSum}`},
          {k:'Worker Queue & Slots', v:`${vcw.queued || 0} queued`, cls:'is-pink', m:`${activeSaves}/${cap} relay slots · ${r.state.toUpperCase()}`},
        ].map(x => `<div class="card kpi"><div class="k">${esc(x.k)}</div><div class="v ${x.cls||''}">${esc(x.v)}</div><div class="m">${esc(x.m)}</div></div>`).join('');
      }

      // In-place 40-slot pip updates with completion glow animation (never rebuilds DOM!)
      const pools = (r.pools && r.pools.length) ? r.pools : [{label:'Primary', slot_start:0, capacity:cap, active:activeSaves}];
      ensureSlotBars(pools, cap);
      const busySet = new Set(r.busy_slots || []);
      pools.forEach((p, idx) => {
        const cntEl = document.getElementById(`slot-pool-cnt-${idx}`);
        if (cntEl) cntEl.textContent = `${p.active} / ${p.capacity} active`;
        for (let i = p.slot_start; i < p.slot_start + p.capacity; i++) {
          const pip = document.getElementById(`slot-pip-${i}`);
          if (!pip) continue;
          const isBusy = busySet.has(i);
          const wasBusy = prevBusy.has(i);
          if (isBusy && !wasBusy) {
            pip.classList.remove('is-done-flash');
            pip.classList.add('is-busy');
            pip.title = `${p.label} · Slot #${i + 1} (ACTIVE)`;
          } else if (!isBusy && wasBusy) {
            pip.classList.remove('is-busy');
            pip.classList.remove('is-done-flash');
            void pip.offsetWidth; // restart glow animation
            pip.classList.add('is-done-flash');
            pip.title = `${p.label} · Slot #${i + 1} (idle)`;
          }
        }
      });
      prevBusy = busySet;

      // Live in-flight table (only rebuilt when rows/stages change; elapsed ticks smoothly at 100ms)
      const inf = r.inflight || [];
      document.getElementById('inflight-summary').textContent = inf.length
        ? `${activeSaves} save slot${activeSaves===1?'':'s'} + ${activeKeys} key derivation${activeKeys===1?'':'s'} running right now`
        : `All ${cap} save slots idle · instant push stream active`;
      document.getElementById('inflight-dot').className = 'dot pulse ' + (inf.length ? 'warn' : 'ok');

      const infSig = inf.map(it => `${it.id}|${it.slot}|${it.pool}|${it.kind}|${it.op}|${it.stage}|${it.bytes}|${it.ver}`).join(';');
      if (infSig !== lastInfSig) {
        lastInfSig = infSig;
        const nowSrv = Date.now() + clockSkewMs;
        document.getElementById('live-jobs').innerHTML = inf.length ? inf.map(it => {
          const elMs = Math.max(0, nowSrv - (it.started * 1000));
          return `<tr>
            <td class="mono">${it.slot != null ? '#' + (it.slot + 1) : 'PPR'}</td>
            <td class="mono">${esc(it.pool || '—')}</td>
            <td><span class="badge ${it.kind==='keys'?'b-op':'b-live'}">${esc(it.kind)}</span></td>
            <td><span class="badge b-op">${esc(it.op)}</span></td>
            <td><span class="badge b-warn">${esc(it.stage)}</span></td>
            <td class="mono" data-started="${it.started}">${esc(fmtMs(elMs))}</td>
            <td class="mono">${esc(fmtSize(it.bytes))}</td>
            <td class="mono">${esc(it.ver || '—')}</td>
          </tr>`;
        }).join('') : `<tr><td colspan="8" class="m">No jobs currently in flight — any active save decrypt/encrypt/resign or transfer key streams in here within ~200ms.</td></tr>`;
      }

      // Recent activity table (with live filter chips + flash on new arrivals!)
      const vjAll = r.recent || [];
      const vj = vjAll.filter(j => actFilter === 'all' ? true
        : actFilter === 'keys' ? j.op === 'keys'
        : actFilter === 'saves' ? j.op !== 'keys'
        : !j.ok);
      const topKey = vjAll.length ? `${vjAll[0].ts}:${vjAll[0].op}:${vjAll[0].ms}:${vjAll[0].pool}` : '';
      const vcSig = `${actFilter}|${vj.length}|${okSum}|${errSum}|${topKey}`;
      if (vcSig !== lastVcSig) {
        const isNewArrival = lastRecentKey !== '' && topKey !== '' && topKey !== lastRecentKey;
        lastRecentKey = topKey;
        lastVcSig = vcSig;
        document.getElementById('vc-jobs-count').textContent = `${vj.length} shown`;
        document.getElementById('vc-jobs').innerHTML = vj.length ? vj.map((j, idx) =>
          `<tr class="${isNewArrival && idx === 0 ? 'is-new' : ''}"><td>${esc(fmtTime(j.ts))}</td><td class="mono">${esc(j.pool || '—')}</td><td><span class="badge b-op">${esc(j.op)}</span></td><td>${j.ok ? statusBadge('ok') : `<span class="badge b-bad">${esc(j.status)} ${esc(j.code)}</span>`}</td><td class="mono">${esc(fmtMs(j.ms))}</td><td class="mono">${esc(fmtSize(j.bytes))}</td><td class="mono">${esc(j.ver || '—')}</td></tr>`
        ).join('') : `<tr><td colspan="7" class="m">No matching relay activity recorded.</td></tr>`;
      }

      const errs = r.errors || [];
      const errSig = errs.join('\n');
      if (errSig !== lastErrSig) {
        lastErrSig = errSig;
        document.getElementById('err-area').innerHTML = errs.length
          ? `<div class="errbox">${esc(errSig)}</div>`
          : `<span class="badge b-ok">0 relay errors recorded</span>`;
      }
      document.getElementById('updated-at').textContent = (sseConnected ? 'Stream live · ' : 'Fast sync · ') + fmtTime(STATE.generated_at);
      const vcwDot = document.getElementById('vcw-dot');
      const vcwSum = document.getElementById('vcw-summary');
      const ps5Node = document.getElementById('vc-ps5-node');
      const ps4Node = document.getElementById('vc-ps4-node');
      const ps5Badge = document.getElementById('vcw-ps5-badge');
      const ps4Dot = document.getElementById('vcw-ps4-dot');
      const ps4Badge = document.getElementById('vcw-ps4-badge');
      const ps4Sum = document.getElementById('vcw-ps4-summary');
      const modeBadge = document.getElementById('vcw-mode-badge');
      if (vcwDot && vcwSum) {
        const ps5Txt = vcw.ps5_online ? `Active · last heartbeat ${vcw.ps5_age}s ago · ${vcw.queued || 0} job(s) in queue` : (vcw.ps5_age != null ? `Offline · last seen ${vcw.ps5_age}s ago · auto-backup active` : 'No PS5 worker connected yet · auto-backup active');
        vcwDot.className = 'dot ' + (vcw.ps5_online ? 'ok pulse' : 'warn');
        vcwSum.textContent = ps5Txt;
        if (ps5Node) ps5Node.classList.toggle('is-online', !!vcw.ps5_online);
        if (ps5Badge) { ps5Badge.className = 'badge ' + (vcw.ps5_online ? 'b-ok' : 'b-warn'); ps5Badge.textContent = vcw.ps5_online ? 'ONLINE' : 'OFFLINE'; }
      }
      if (ps4Dot && ps4Sum) {
        const ps4Txt = vcw.ps4_online ? `Active · last heartbeat ${vcw.ps4_age}s ago` : (vcw.ps4_age != null ? `Offline · last seen ${vcw.ps4_age}s ago` : 'No PS4 worker connected yet · optional');
        ps4Dot.className = 'dot ' + (vcw.ps4_online ? 'ok pulse' : 'warn');
        ps4Sum.textContent = ps4Txt;
        if (ps4Node) ps4Node.classList.toggle('is-online', !!vcw.ps4_online);
        if (ps4Badge) { ps4Badge.className = 'badge ' + (vcw.ps4_online ? 'b-ok' : 'b-warn'); ps4Badge.textContent = vcw.ps4_online ? 'ONLINE' : 'OFFLINE'; }
      }
      const ps5Bar = document.getElementById('vcw-ps5-bar');
      const ps4Bar = document.getElementById('vcw-ps4-bar');
      if (ps5Bar) {
        const pct = vcw.ps5_online && vcw.ps5_age != null ? Math.max(8, Math.round(100 * (1 - vcw.ps5_age / 90))) : 0;
        ps5Bar.style.width = pct + '%';
        ps5Bar.classList.toggle('is-off', !vcw.ps5_online);
      }
      if (ps4Bar) {
        const pct = vcw.ps4_online && vcw.ps4_age != null ? Math.max(8, Math.round(100 * (1 - vcw.ps4_age / 90))) : 0;
        ps4Bar.style.width = pct + '%';
        ps4Bar.classList.toggle('is-off', !vcw.ps4_online);
      }
      if (modeBadge) {
        modeBadge.className = 'badge ' + (vcw.open_mode ? 'b-ok' : 'b-live');
        modeBadge.textContent = vcw.open_mode ? 'OPEN COMMUNITY' : 'KEY-RESTRICTED';
      }
      const wj = vcw.jobs || [];
      const wjSig = wj.map(j => `${j.id}:${j.platform}:${j.operation}:${j.status}:${j.updated_at}`).join(',');
      if (wjSig !== lastGsSig) {
        lastGsSig = wjSig;
        document.getElementById('vcw-jobs-count').textContent = `${wj.length} active in queue`;
        document.getElementById('vcw-jobs').innerHTML = wj.length ? wj.map(j =>
          `<tr><td>${esc(fmtTime(j.created_at))}</td><td class="mono">${esc((j.platform || 'ps5').toUpperCase())}</td><td class="mono">${esc(j.id)}…</td><td><span class="badge b-op">${esc(j.operation)}</span></td><td>${statusBadge(j.status)}</td></tr>`
        ).join('') : `<tr><td colspan="5" class="m">No jobs currently queued on /api/vc-worker/*.</td></tr>`;
      }
    }

    function applyFast(d) {
      if (!d || !d.relay) return;
      STATE.relay = d.relay;
      if (d.vc_workers) STATE.vc_workers = d.vc_workers;
      STATE.generated_at = d.generated_at || Math.floor(Date.now() / 1000);
      if (d.server_now) clockSkewMs = (d.server_now * 1000) - Date.now();
      renderLive();
    }

    // ---- Ultra Real-Time SSE Connection + Seamless 500ms Fallback (NEVER reloads page) ----
    let es = null, fallbackTimer = null, fastBusy = false, upBusy = false;

    function setLiveBadge(modeText, ok = true) {
      document.getElementById('live-pill').innerHTML =
        `<span class="dot ${ok ? 'ok pulse' : 'warn pulse'}"></span><span>${esc(modeText)}</span>`;
    }

    async function pollFastOnce() {
      if (fastBusy) return;
      fastBusy = true;
      try {
        const res = await fetch('/admin?json=fast', {cache:'no-store'});
        if (res.ok) applyFast(await res.json());
      } catch {} finally { fastBusy = false; }
    }

    function startFallback() {
      if (fallbackTimer) return;
      setLiveBadge('ULTRA LIVE · 0.5s', true);
      fallbackTimer = setInterval(() => { if (!document.hidden) pollFastOnce(); }, 500);
    }

    function stopFallback() {
      if (fallbackTimer) { clearInterval(fallbackTimer); fallbackTimer = null; }
    }

    function connectStream() {
      if (es) { try { es.close(); } catch {} es = null; }
      if (typeof EventSource === 'undefined') { startFallback(); return; }
      let gotFirstEvent = false;
      es = new EventSource('/admin?stream=1');
      es.addEventListener('fast', (ev) => {
        gotFirstEvent = true;
        sseConnected = true;
        sseEvents++;
        stopFallback();
        setLiveBadge('ULTRA LIVE · 200ms STREAM', true);
        try { applyFast(JSON.parse(ev.data)); } catch {}
      });
      es.addEventListener('ping', (ev) => {
        gotFirstEvent = true;
        sseConnected = true;
        stopFallback();
        setLiveBadge('ULTRA LIVE · 200ms STREAM', true);
        try {
          const p = JSON.parse(ev.data);
          if (p.server_now) clockSkewMs = (p.server_now * 1000) - Date.now();
          STATE.generated_at = p.ts || Math.floor(Date.now() / 1000);
          document.getElementById('updated-at').textContent = 'Stream live · ' + fmtTime(STATE.generated_at);
        } catch {}
      });
      es.onerror = () => {
        sseConnected = false;
        // EventSource auto-reconnects after retry: 300ms; run seamless 500ms fallback in the gap
        startFallback();
      };
      // If proxy ever buffers SSE for >3s without delivering first event, immediately activate 500ms fallback
      setTimeout(() => { if (!gotFirstEvent) startFallback(); }, 3000);
    }

    // Smooth 10fps (100ms) live elapsed timer ticker for in-flight jobs
    setInterval(() => {
      const cells = document.querySelectorAll('#live-jobs td[data-started]');
      if (!cells.length) return;
      const nowSrv = Date.now() + clockSkewMs;
      cells.forEach(td => {
        const st = Number(td.dataset.started) * 1000;
        if (st > 0) td.textContent = fmtMs(Math.max(0, nowSrv - st));
      });
    }, 100);

    document.addEventListener('visibilitychange', () => {
      if (!document.hidden) { pollFastOnce(); }
    });

    renderLive();
    connectStream();
  </script>
<?php endif; ?>
</body>
</html>
