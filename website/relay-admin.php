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
require_once __DIR__ . '/includes/relay_webhook.php';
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

const VC_ADMIN_COOKIE       = 'vc_relay_admin';
const VC_ADMIN_STATE_COOKIE = 'vc_discord_state';
const VC_ADMIN_TTL          = 2592000; // 30 days (stays unlocked continuously on a monitoring display)
const VC_DISCORD_REDIRECT   = 'https://vicecustom.net/admin';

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

function vc_admin_b64u_enc(string $s): string
{
    return rtrim(strtr(base64_encode($s), '+/', '-_'), '=');
}

function vc_admin_b64u_dec(string $s): ?string
{
    $pad = strlen($s) % 4;
    if ($pad > 0) {
        $s .= str_repeat('=', 4 - $pad);
    }
    $d = base64_decode(strtr($s, '-_', '+/'), true);
    return is_string($d) ? $d : null;
}

function vc_admin_cookie_token(int $exp, string $secret, ?array $user = null): string
{
    if (is_array($user)) {
        $payload = vc_admin_b64u_enc(json_encode([
            'exp' => $exp,
            'uid' => (string)($user['uid'] ?? ''),
            'name' => substr((string)($user['name'] ?? 'Admin'), 0, 48),
            'avatar' => substr((string)($user['avatar'] ?? ''), 0, 160),
        ], JSON_UNESCAPED_SLASHES));
        $sig = hash_hmac('sha256', 'vc-relay-admin-v2|' . $payload, $secret);
        return 'v2.' . $payload . '.' . $sig;
    }
    $sig = hash_hmac('sha256', 'vc-relay-admin-v1|' . $exp, $secret);
    return $exp . '.' . $sig;
}

function vc_admin_session(string $secret): ?array
{
    $raw = trim((string)($_COOKIE[VC_ADMIN_COOKIE] ?? ''));
    if ($raw === '' || !str_contains($raw, '.')) {
        return null;
    }
    if (str_starts_with($raw, 'v2.')) {
        $parts = explode('.', $raw, 3);
        if (count($parts) !== 3 || !preg_match('/^[0-9a-f]{64}$/', $parts[2])) {
            return null;
        }
        $expected = hash_hmac('sha256', 'vc-relay-admin-v2|' . $parts[1], $secret);
        if (!hash_equals($expected, $parts[2])) {
            return null;
        }
        $json = vc_admin_b64u_dec($parts[1]);
        $data = is_string($json) ? json_decode($json, true) : null;
        if (!is_array($data)) {
            return null;
        }
        $exp = (int)($data['exp'] ?? 0);
        if ($exp < time() || $exp > time() + VC_ADMIN_TTL + 60) {
            return null;
        }
        return [
            'method' => 'discord',
            'uid' => (string)($data['uid'] ?? ''),
            'name' => (string)($data['name'] ?? 'Admin'),
            'avatar' => (string)($data['avatar'] ?? ''),
        ];
    }
    [$expStr, $sig] = explode('.', $raw, 2);
    if (!ctype_digit($expStr) || !preg_match('/^[0-9a-f]{64}$/', $sig)) {
        return null;
    }
    $exp = (int)$expStr;
    if ($exp < time() || $exp > time() + VC_ADMIN_TTL + 60) {
        return null;
    }
    $expected = hash_hmac('sha256', 'vc-relay-admin-v1|' . $exp, $secret);
    if (!hash_equals($expected, $sig)) {
        return null;
    }
    return ['method' => 'passcode', 'uid' => '', 'name' => 'Admin', 'avatar' => ''];
}

function vc_admin_authed(string $secret): bool
{
    return vc_admin_session($secret) !== null;
}

function vc_admin_discord_cfg(): ?array
{
    $cid = defined('VC_DISCORD_CLIENT_ID') ? trim((string)VC_DISCORD_CLIENT_ID) : '';
    $csec = defined('VC_DISCORD_CLIENT_SECRET') ? trim((string)VC_DISCORD_CLIENT_SECRET) : '';
    $gid = defined('VC_DISCORD_GUILD_ID') ? trim((string)VC_DISCORD_GUILD_ID) : '1579938998250643559';
    $roles = defined('VC_DISCORD_ADMIN_ROLES') && is_array(VC_DISCORD_ADMIN_ROLES)
        ? array_values(array_filter(array_map('strval', VC_DISCORD_ADMIN_ROLES)))
        : [];
    if ($cid === '' || $csec === '' || $gid === '') {
        return null;
    }
    return ['client_id' => $cid, 'client_secret' => $csec, 'guild_id' => $gid, 'roles' => $roles];
}

function vc_admin_discord_http(string $method, string $url, array $headers = [], ?string $body = null): array
{
    if (!function_exists('curl_init')) {
        return ['ok' => false, 'status' => 0, 'json' => null];
    }
    $ch = curl_init($url);
    $opts = [
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_CONNECTTIMEOUT => 8,
        CURLOPT_TIMEOUT => 15,
        CURLOPT_USERAGENT => 'ViceCustomAdmin/2.0 (https://vicecustom.net)',
        CURLOPT_HTTPHEADER => $headers,
    ];
    if ($method === 'POST') {
        $opts[CURLOPT_POST] = true;
        $opts[CURLOPT_POSTFIELDS] = (string)$body;
    }
    curl_setopt_array($ch, $opts);
    $raw = curl_exec($ch);
    $status = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE);
    curl_close($ch);
    $dec = is_string($raw) ? json_decode($raw, true) : null;
    return ['ok' => ($status >= 200 && $status < 300 && is_array($dec)), 'status' => $status, 'json' => is_array($dec) ? $dec : null];
}

function vc_admin_set_cookie(string $val, int $exp): void
{
    setcookie(VC_ADMIN_COOKIE, $val, [
        'expires' => $exp,
        'path' => '/',
        'secure' => true,
        'httponly' => true,
        'samesite' => 'Lax',
    ]);
}

function vc_admin_set_state_cookie(string $val, int $exp): void
{
    setcookie(VC_ADMIN_STATE_COOKIE, $val, [
        'expires' => $exp,
        'path' => '/',
        'secure' => true,
        'httponly' => true,
        'samesite' => 'Lax',
    ]);
}

$discordCfg = vc_admin_discord_cfg();
$loginError = '';
$method = strtoupper((string)($_SERVER['REQUEST_METHOD'] ?? 'GET'));

// Discord OAuth2 start: GET /admin?discord_login=1
if ($method === 'GET' && isset($_GET['discord_login']) && $discordCfg !== null) {
    $state = bin2hex(random_bytes(16));
    vc_admin_set_state_cookie($state, time() + 600);
    $params = http_build_query([
        'client_id' => $discordCfg['client_id'],
        'response_type' => 'code',
        'redirect_uri' => VC_DISCORD_REDIRECT,
        'scope' => 'identify guilds guilds.members.read',
        'state' => $state,
    ], '', '&', PHP_QUERY_RFC3986);
    header('Location: https://discord.com/oauth2/authorize?' . $params);
    exit;
}

// Discord OAuth2 callback: GET /admin?code=...&state=...
if ($method === 'GET' && isset($_GET['error']) && !isset($_GET['json']) && !isset($_GET['stream'])) {
    vc_admin_set_state_cookie('', time() - 3600);
    $loginError = 'Discord sign-in was cancelled.';
} elseif ($method === 'GET' && isset($_GET['code'], $_GET['state']) && $discordCfg !== null) {
    $code = trim((string)$_GET['code']);
    $state = trim((string)$_GET['state']);
    $savedState = trim((string)($_COOKIE[VC_ADMIN_STATE_COOKIE] ?? ''));
    vc_admin_set_state_cookie('', time() - 3600);

    if ($code === '' || $state === '' || $savedState === '' || !hash_equals($savedState, $state)) {
        $loginError = 'Discord login session expired or invalid. Please try again.';
    } elseif (!vc_admin_login_rl()) {
        $loginError = 'Too many login attempts. Please wait 5 minutes.';
    } else {
        $tokRes = vc_admin_discord_http(
            'POST',
            'https://discord.com/api/v10/oauth2/token',
            ['Content-Type: application/x-www-form-urlencoded'],
            http_build_query([
                'client_id' => $discordCfg['client_id'],
                'client_secret' => $discordCfg['client_secret'],
                'grant_type' => 'authorization_code',
                'code' => $code,
                'redirect_uri' => VC_DISCORD_REDIRECT,
            ])
        );
        $accessToken = (string)($tokRes['json']['access_token'] ?? '');
        if (!$tokRes['ok'] || $accessToken === '') {
            $dErr = (string)($tokRes['json']['error_description'] ?? $tokRes['json']['error'] ?? ('HTTP ' . $tokRes['status']));
            $loginError = 'Discord token error: ' . $dErr . ' (make sure https://vicecustom.net/admin is in OAuth2 Redirects).';
        } else {
            $authHdr = ['Authorization: Bearer ' . $accessToken];
            $meRes = vc_admin_discord_http('GET', 'https://discord.com/api/v10/users/@me', $authHdr);
            $me = $meRes['json'] ?? null;
            if (!$meRes['ok'] || !is_array($me) || empty($me['id'])) {
                $loginError = 'Could not read your Discord profile. Please try again.';
            } else {
                $uid = (string)$me['id'];
                $displayName = trim((string)($me['global_name'] ?? '')) ?: trim((string)($me['username'] ?? 'Admin'));
                $avatarHash = trim((string)($me['avatar'] ?? ''));
                $avatarUrl = $avatarHash !== ''
                    ? 'https://cdn.discordapp.com/avatars/' . rawurlencode($uid) . '/' . rawurlencode($avatarHash) . '.png?size=64'
                    : '';

                $authorized = false;
                $gid = $discordCfg['guild_id'];

                // 1. Check Vice Customs guild member roles via guilds.members.read
                $memRes = vc_admin_discord_http(
                    'GET',
                    'https://discord.com/api/v10/users/@me/guilds/' . rawurlencode($gid) . '/member',
                    $authHdr
                );
                if ($memRes['ok'] && is_array($memRes['json'])) {
                    $userRoles = is_array($memRes['json']['roles'] ?? null)
                        ? array_map('strval', $memRes['json']['roles'])
                        : [];
                    if (count(array_intersect($userRoles, $discordCfg['roles'])) > 0) {
                        $authorized = true;
                    }
                }

                // 2. Also allow Vice Customs Server Owner or Discord Administrator permission (bit 0x8)
                if (!$authorized) {
                    $gRes = vc_admin_discord_http('GET', 'https://discord.com/api/v10/users/@me/guilds', $authHdr);
                    if ($gRes['ok'] && is_array($gRes['json'])) {
                        foreach ($gRes['json'] as $g) {
                            if (is_array($g) && (string)($g['id'] ?? '') === $gid) {
                                $isOwner = !empty($g['owner']);
                                $perms = (int)($g['permissions'] ?? 0);
                                if ($isOwner || (($perms & 0x8) === 0x8)) {
                                    $authorized = true;
                                }
                                break;
                            }
                        }
                    }
                }

                if ($authorized) {
                    $exp = time() + VC_ADMIN_TTL;
                    vc_admin_set_cookie(vc_admin_cookie_token($exp, $adminSecret, [
                        'uid' => $uid,
                        'name' => $displayName,
                        'avatar' => $avatarUrl,
                    ]), $exp);
                    header('Location: /admin');
                    exit;
                }
                $loginError = 'Signed in as ' . $displayName . ', but you do not have an authorized Vice Customs admin role.';
            }
        }
    }
}
if ($method === 'POST') {
    $action = (string)($_POST['action'] ?? 'login');
    if ($action === 'logout') {
        vc_admin_set_cookie('', time() - 3600);
        // Also clear any legacy cookie previously scoped to /admin
        setcookie(VC_ADMIN_COOKIE, '', [
            'expires' => time() - 3600,
            'path' => '/admin',
            'secure' => true,
            'httponly' => true,
            'samesite' => 'Lax',
        ]);
        header('Location: /admin');
        exit;
    }
    if ($action === 'clear_logs' && vc_admin_authed($adminSecret)) {
        @unlink(VC_RELAY_ERR_LOG);
        @unlink(VC_RELAY_ERR_LOG . '.old');
        @unlink(VC_RELAY_STATS_FILE);
        header('Location: /admin');
        exit;
    }
    if (in_array($action, ['webhook_toggle', 'webhook_save_url', 'webhook_send_batch', 'webhook_send_row', 'webhook_test'], true)) {
        header('Content-Type: application/json; charset=utf-8');
        if (!vc_admin_authed($adminSecret)) {
            http_response_code(401);
            echo json_encode(['ok' => false, 'error' => 'unauthorized']);
            exit;
        }
        if ($action === 'webhook_toggle') {
            $on = ((string)($_POST['auto_send'] ?? '1')) === '1';
            vc_relay_webhook_save_cfg(['auto_send' => $on]);
            echo json_encode(['ok' => true, 'webhook' => vc_relay_webhook_status()], JSON_UNESCAPED_SLASHES);
            exit;
        }
        if ($action === 'webhook_save_url') {
            $url = trim((string)($_POST['webhook_url'] ?? ''));
            if ($url !== '' && !vc_relay_webhook_is_valid_url($url)) {
                http_response_code(400);
                echo json_encode(['ok' => false, 'error' => 'Invalid Discord webhook URL.']);
                exit;
            }
            vc_relay_webhook_save_cfg(['webhook_url' => $url]);
            echo json_encode(['ok' => true, 'webhook' => vc_relay_webhook_status()], JSON_UNESCAPED_SLASHES);
            exit;
        }
        if ($action === 'webhook_test') {
            $res = vc_relay_webhook_send_test();
            echo json_encode($res + ['webhook' => vc_relay_webhook_status()], JSON_UNESCAPED_SLASHES);
            exit;
        }
        if ($action === 'webhook_send_row') {
            // Strictly accept ONLY Timestamp, Op, Result (ok/status/code), Duration (ms), Size (bytes).
            // Never accept or forward IP address or backend/pool!
            $entry = [
                'ts' => max(0, (int)($_POST['ts'] ?? time())),
                'op' => (string)($_POST['op'] ?? 'unknown'),
                'ok' => ((string)($_POST['ok'] ?? '0')) === '1',
                'status' => (int)($_POST['status'] ?? 200),
                'code' => (string)($_POST['code'] ?? ''),
                'ms' => max(0, (int)($_POST['ms'] ?? 0)),
                'bytes' => max(0, (int)($_POST['bytes'] ?? 0)),
            ];
            $res = vc_relay_webhook_send_entry($entry);
            echo json_encode($res, JSON_UNESCAPED_SLASHES);
            exit;
        }
        if ($action === 'webhook_send_batch') {
            $filter = (string)($_POST['filter'] ?? 'all');
            $recent = [];
            if (is_file(VC_RELAY_STATS_FILE)) {
                $raw = @file_get_contents(VC_RELAY_STATS_FILE);
                $dec = is_string($raw) ? json_decode($raw, true) : null;
                if (is_array($dec) && is_array($dec['recent'] ?? null)) {
                    $recent = $dec['recent'];
                }
            }
            $filtered = array_values(array_filter($recent, static function ($j) use ($filter): bool {
                if (!is_array($j)) {
                    return false;
                }
                if ($filter === 'keys') {
                    return (string)($j['op'] ?? '') === 'keys';
                }
                if ($filter === 'saves') {
                    return (string)($j['op'] ?? '') !== 'keys';
                }
                if ($filter === 'err') {
                    return empty($j['ok']);
                }
                return true;
            }));
            $labels = ['all' => 'All', 'keys' => 'Keys', 'saves' => 'Saves', 'err' => 'Errors'];
            $res = vc_relay_webhook_send_batch($filtered, $labels[$filter] ?? 'All');
            echo json_encode($res + ['count' => min(15, count($filtered))], JSON_UNESCAPED_SLASHES);
            exit;
        }
    }
    $loginError = 'Please sign in with Discord.';
}

$adminSession = vc_admin_session($adminSecret);
$authed = ($adminSession !== null);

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

    $ps5Nodes = vc_worker_online_nodes('ps5', 30);
    return [
        'server_now' => microtime(true),
        'generated_at' => $nowTs,
        'vc_workers' => [
            'ps5_online' => (count($ps5Nodes) > 0 || ($ps5Ts > 0 && ($nowTs - $ps5Ts) <= 90)),
            'ps5_count' => count($ps5Nodes) > 0 ? count($ps5Nodes) : (($ps5Ts > 0 && ($nowTs - $ps5Ts) <= 90) ? 1 : 0),
            'ps5_nodes' => $ps5Nodes,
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
        'webhook' => vc_relay_webhook_status(),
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
      --bg:#05070e;--bg2:#0a0f1d;--panel:rgba(13,19,35,.82);--panel2:rgba(20,29,52,.88);
      --line:rgba(255,255,255,.075);--line2:rgba(255,255,255,.15);
      --txt:#f4f7ff;--muted:#8a9ec2;--dim:#5a6e94;
      --pink:#ff3ea5;--coral:#ff6b6b;--cyan:#22d3ee;--violet:#a78bfa;
      --ok:#34d399;--warn:#fbbf24;--bad:#fb7185;
    }
    *{box-sizing:border-box}
    html{scrollbar-color:rgba(148,163,184,.28) transparent;scrollbar-width:thin}
    ::-webkit-scrollbar{width:7px;height:7px}
    ::-webkit-scrollbar-track{background:transparent}
    ::-webkit-scrollbar-thumb{background:rgba(148,163,184,.24);border-radius:999px}
    ::-webkit-scrollbar-thumb:hover{background:rgba(148,163,184,.42)}
    body{
      margin:0;min-height:100vh;color:var(--txt);
      font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Inter,sans-serif;
      background:
        radial-gradient(ellipse 52% 36% at 8% -6%,rgba(255,62,165,.18),transparent 65%),
        radial-gradient(ellipse 48% 34% at 92% -4%,rgba(34,211,238,.16),transparent 65%),
        radial-gradient(ellipse 55% 42% at 50% 108%,rgba(139,92,246,.14),transparent 62%),
        var(--bg);
      -webkit-font-smoothing:antialiased;
    }
    .wrap{max-width:1320px;margin:0 auto;padding:18px 20px 52px}

    /* Top Command Bar */
    .top{
      display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;
      margin-bottom:18px;padding:11px 16px;border-radius:16px;
      background:linear-gradient(180deg,rgba(19,27,49,.88),rgba(12,18,34,.84));
      backdrop-filter:blur(18px);
      border:1px solid var(--line);box-shadow:0 16px 40px rgba(0,0,0,.42),inset 0 1px 0 rgba(255,255,255,.05);
    }
    .brand{display:flex;align-items:center;gap:11px;flex-wrap:wrap}
    .logo-mark{
      width:36px;height:36px;border-radius:11px;display:grid;place-items:center;flex-shrink:0;
      font:800 13px/1 inherit;letter-spacing:-.03em;color:#fff;
      background:linear-gradient(135deg,var(--pink),#9333ea 55%,var(--cyan));
      box-shadow:0 0 22px rgba(255,62,165,.38),inset 0 1px 0 rgba(255,255,255,.28);
    }
    .brand-txt{display:flex;flex-direction:column;gap:1px}
    .brand h1{
      margin:0;font-size:17px;font-weight:800;letter-spacing:-.025em;
      background:linear-gradient(90deg,#fff 20%,#ffd4ec 62%,#a5f3fc 100%);
      -webkit-background-clip:text;background-clip:text;color:transparent;
    }
    .brand-sub{font-size:10.5px;color:var(--muted);letter-spacing:.08em;text-transform:uppercase;font-weight:700}

    .pill{
      display:inline-flex;align-items:center;gap:7px;padding:6px 12px;border-radius:999px;
      font-size:11.5px;font-weight:700;letter-spacing:.02em;background:rgba(255,255,255,.045);
      border:1px solid var(--line);text-decoration:none;color:var(--txt);transition:.15s;
    }
    .pill-live{background:rgba(52,211,153,.11);border-color:rgba(52,211,153,.32);color:#6ee7b7;box-shadow:0 0 18px rgba(52,211,153,.14)}
    .pill-dl{background:rgba(34,211,238,.09);border-color:rgba(34,211,238,.28);color:#a5f3fc}
    .pill-dl:hover{background:rgba(34,211,238,.18);border-color:rgba(34,211,238,.55);color:#fff;transform:translateY(-1px)}
    .dot{width:8px;height:8px;border-radius:50%;background:var(--dim);flex-shrink:0}
    .dot.ok{background:var(--ok);box-shadow:0 0 10px var(--ok)}
    .dot.warn{background:var(--warn);box-shadow:0 0 10px var(--warn)}
    .dot.bad{background:var(--bad);box-shadow:0 0 10px var(--bad)}
    .dot.pulse{animation:vcPulse 1.4s ease-in-out infinite}
    @keyframes vcPulse{0%,100%{opacity:1;transform:scale(1)}50%{opacity:.38;transform:scale(.82)}}
    @keyframes vcRowFlash{0%{background:rgba(34,211,238,.22)}100%{background:transparent}}
    @keyframes vcShimmer{0%{background-position:-200% 0}100%{background-position:200% 0}}

    .actions{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
    button,.btn{
      appearance:none;border:1px solid var(--line);background:rgba(255,255,255,.045);color:var(--txt);
      padding:7px 12px;border-radius:10px;font:600 12px/1 inherit;cursor:pointer;transition:.15s;
    }
    button:hover{border-color:var(--line2);background:rgba(255,255,255,.1)}
    .btn-ghost{background:transparent;border-color:var(--line);color:var(--muted)}
    .btn-ghost:hover{color:var(--txt);background:rgba(255,255,255,.06)}
    .btn-primary{background:linear-gradient(135deg,var(--pink),var(--coral));border:0;color:#fff;box-shadow:0 8px 20px rgba(255,62,165,.3)}
    .btn-primary:hover{filter:brightness(1.08);transform:translateY(-1px)}

    /* 4-Column KPI Hero Strip */
    .grid{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-bottom:16px}
    @media (max-width:960px){.grid{grid-template-columns:repeat(2,1fr)}}
    @media (max-width:520px){.grid{grid-template-columns:1fr}}
    .card{
      background:var(--panel);backdrop-filter:blur(16px);border:1px solid var(--line);
      border-radius:16px;padding:16px 18px;
      box-shadow:0 12px 30px rgba(0,0,0,.28),inset 0 1px 0 rgba(255,255,255,.04);
      transition:border-color .18s,transform .18s;
    }
    .card:hover{border-color:var(--line2)}
    .kpi{position:relative;overflow:hidden;padding:16px 18px 15px}
    .kpi::before{content:"";position:absolute;inset:0 0 auto 0;height:2px;background:var(--accent,linear-gradient(90deg,var(--pink),var(--cyan)));opacity:.85}
    .kpi.k-ok{--accent:linear-gradient(90deg,#10b981,#22d3ee)}
    .kpi.k-cyan{--accent:linear-gradient(90deg,#06b6d4,#818cf8)}
    .kpi.k-pink{--accent:linear-gradient(90deg,#ec4899,#a855f7)}
    .kpi.k-amber{--accent:linear-gradient(90deg,#f59e0b,#ff3ea5)}
    .kpi-head{display:flex;align-items:center;justify-content:space-between;gap:8px}
    .k{font-size:10.5px;text-transform:uppercase;letter-spacing:.09em;color:var(--muted);font-weight:700}
    .v{font-size:30px;font-weight:800;margin:6px 0 6px;letter-spacing:-.035em;line-height:1.05;font-variant-numeric:tabular-nums}
    .v.is-ok{color:var(--ok)}.v.is-warn{color:var(--warn)}.v.is-cyan{color:var(--cyan)}.v.is-pink{color:#ff7ac6}
    .m{font-size:12px;color:var(--muted)}
    .kpi-bar{height:4px;border-radius:999px;background:rgba(255,255,255,.06);overflow:hidden;margin-top:10px}
    .kpi-bar > i{display:block;height:100%;border-radius:999px;background:var(--accent);transition:width .4s ease}
    .mini-chips{display:flex;gap:6px;flex-wrap:wrap;margin-top:2px}
    .mchip{font:700 11px/1 ui-monospace,Consolas,monospace;padding:3px 7px;border-radius:6px;background:rgba(255,255,255,.05);border:1px solid var(--line);color:var(--muted)}
    .mchip.c-d{color:#67e8f9;border-color:rgba(34,211,238,.25);background:rgba(34,211,238,.08)}
    .mchip.c-e{color:#f9a8d4;border-color:rgba(255,62,165,.25);background:rgba(255,62,165,.08)}
    .mchip.c-r{color:#fde68a;border-color:rgba(251,191,36,.25);background:rgba(251,191,36,.08)}

    /* PS5 Fleet Section */
    .node-card{
      position:relative;overflow:hidden;background:var(--panel);backdrop-filter:blur(16px);
      border:1px solid var(--line);border-radius:16px;padding:18px 20px;margin-bottom:16px;
      box-shadow:0 14px 36px rgba(0,0,0,.32),inset 0 1px 0 rgba(255,255,255,.04);
      transition:border-color .2s;
    }
    .node-card::before{content:"";position:absolute;inset:0 0 auto 0;height:2px;background:linear-gradient(90deg,var(--pink),var(--violet),var(--cyan));opacity:.8}
    .node-card.is-online{border-color:rgba(52,211,153,.24)}
    .node-card.is-online::before{background:linear-gradient(90deg,var(--ok),var(--cyan));opacity:1}
    .node-top{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:6px}
    .node-title{display:flex;align-items:center;gap:9px;font-size:15.5px;font-weight:800;letter-spacing:-.015em}
    .node-right{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
    .node-sub{font-size:12.5px;color:var(--muted);margin-bottom:12px}
    .hb-track{height:3px;border-radius:999px;background:rgba(255,255,255,.06);overflow:hidden;margin-bottom:14px}
    .hb-fill{height:100%;width:0%;border-radius:999px;background:linear-gradient(90deg,var(--ok),var(--cyan));transition:width .4s ease}
    .hb-fill.is-off{background:rgba(251,191,36,.45)}

    .cmd-bar{
      display:none;align-items:center;justify-content:space-between;gap:10px;margin-bottom:14px;
      background:rgba(5,8,16,.85);border:1px solid var(--line);border-radius:10px;padding:8px 12px;
    }
    .cmd-bar.is-open{display:flex}
    .cmd-bar code{font:12px/1.4 ui-monospace,SFMono-Regular,Consolas,monospace;color:#a5f3fc;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
    .cmd-copy{padding:5px 10px;font-size:11px;border-radius:7px;flex-shrink:0}

    /* Live Fleet Node Cards Grid (scales cleanly from 1 to 100+ workers) */
    .fleet-scroll{max-height:310px;overflow-y:auto;padding-right:4px}
    .fleet-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(275px,1fr));gap:11px}
    .fleet-grid.is-compact{grid-template-columns:repeat(auto-fill,minmax(215px,1fr));gap:8px}
    .fleet-grid.is-compact .fleet-node{padding:9px 12px}
    .fleet-grid.is-compact .fn-head{margin-bottom:5px}
    .fleet-grid.is-compact .fn-ip{margin-bottom:5px;font-size:11px}
    .fleet-grid.is-compact .fn-meta{padding-top:6px;gap:5px}
    .fleet-grid.is-compact .fn-val{font-size:11.5px}
    .fleet-search{
      display:none;padding:5px 10px;border-radius:8px;border:1px solid var(--line);
      background:rgba(5,8,16,.78);color:var(--txt);font:12px inherit;width:170px;outline:none;
    }
    .fleet-search.is-show{display:inline-block}
    .fleet-search:focus{border-color:var(--cyan)}
    .fleet-node{
      position:relative;padding:14px 16px;border-radius:13px;
      background:linear-gradient(160deg,rgba(22,32,56,.78),rgba(11,16,31,.82));
      border:1px solid rgba(52,211,153,.2);
      box-shadow:0 8px 22px rgba(0,0,0,.22),inset 0 1px 0 rgba(255,255,255,.04);
      transition:border-color .18s,transform .18s;
    }
    .fleet-node:hover{border-color:rgba(52,211,153,.45);transform:translateY(-1px)}
    .fn-head{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:10px}
    .fn-id{display:flex;align-items:center;gap:8px;font:700 13.5px/1 ui-monospace,Consolas,monospace;color:#fff}
    .fn-meta{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;padding-top:10px;border-top:1px solid rgba(255,255,255,.06)}
    .fn-stat{display:flex;flex-direction:column;gap:2px}
    .fn-lbl{font-size:10px;text-transform:uppercase;letter-spacing:.07em;color:var(--dim);font-weight:700}
    .fn-val{font:600 12.5px/1.2 ui-monospace,Consolas,monospace;color:#dbe7ff}
    .fn-ip{font:500 11.5px/1 ui-monospace,Consolas,monospace;color:var(--muted);margin-bottom:8px;display:flex;align-items:center;justify-content:space-between}
    .fleet-empty{padding:20px;text-align:center;border-radius:12px;border:1px dashed rgba(255,255,255,.12);color:var(--muted);font-size:13px}

    /* Live In-Flight Strip (fixed height inside Fleet card -> zero vertical page shift) */
    .inflight-bar{
      display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;
      min-height:38px;padding:7px 12px;margin-bottom:12px;border-radius:10px;
      background:rgba(5,8,16,.55);border:1px solid var(--line);font-size:12px;color:var(--muted);
      transition:border-color .2s,background .2s;
    }
    .inflight-bar.is-active{
      background:linear-gradient(90deg,rgba(255,62,165,.12),rgba(34,211,238,.1),rgba(139,92,246,.12));
      border-color:rgba(34,211,238,.35);color:var(--txt);
    }
    .inf-list{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
    .inf-pill{
      display:inline-flex;align-items:center;gap:6px;padding:3px 9px;border-radius:8px;
      background:rgba(6,10,20,.82);border:1px solid rgba(255,255,255,.12);font-size:11.5px;
    }

    /* Filter Chips & Toolbar */
    .filters{display:inline-flex;gap:4px;background:rgba(5,8,16,.72);padding:3px;border-radius:10px;border:1px solid var(--line)}
    .fbtn{padding:5px 10px;border:0;background:transparent;color:var(--muted);border-radius:7px;font-size:11.5px;font-weight:700;cursor:pointer;transition:.14s}
    .fbtn:hover{color:var(--txt);background:rgba(255,255,255,.07)}
    .fbtn.is-on{background:linear-gradient(135deg,rgba(255,62,165,.32),rgba(34,211,238,.28));color:#fff;box-shadow:0 2px 10px rgba(255,62,165,.2)}

    /* Activity Table */
    .sec-h{display:flex;align-items:center;justify-content:space-between;gap:10px;margin:0 0 12px;flex-wrap:wrap}
    .sec-h h2{margin:0;font-size:15.5px;font-weight:800;display:flex;align-items:center;gap:8px;letter-spacing:-.015em}
    table{width:100%;border-collapse:collapse;font-size:13px}
    th,td{text-align:left;padding:9px 11px;border-bottom:1px solid rgba(255,255,255,.055);white-space:nowrap}
    th{position:sticky;top:0;background:#0c1324;font-size:10.5px;text-transform:uppercase;letter-spacing:.08em;color:var(--dim);font-weight:700;z-index:1;border-bottom:1px solid var(--line)}
    tbody tr{transition:background .12s}
    tbody tr:hover{background:rgba(255,255,255,.035)}
    tr.is-new{animation:vcRowFlash 1.8s ease-out}
    .tscroll{overflow-x:auto;max-height:420px;overflow-y:auto;border-radius:11px;border:1px solid rgba(255,255,255,.05);background:rgba(6,10,20,.45)}

    .badge{display:inline-flex;align-items:center;gap:5px;padding:3px 9px;border-radius:999px;font-size:10.5px;font-weight:700;text-transform:uppercase;letter-spacing:.05em}
    .b-ok{background:rgba(52,211,153,.13);color:#6ee7b7;border:1px solid rgba(52,211,153,.3)}
    .b-warn{background:rgba(251,191,36,.13);color:#fde68a;border:1px solid rgba(251,191,36,.3)}
    .b-bad{background:rgba(251,113,133,.15);color:#fda4af;border:1px solid rgba(251,113,133,.32)}
    .b-op{background:rgba(34,211,238,.12);color:#67e8f9;border:1px solid rgba(34,211,238,.28)}
    .b-dec{background:rgba(34,211,238,.12);color:#67e8f9;border:1px solid rgba(34,211,238,.3)}
    .b-enc{background:rgba(255,62,165,.14);color:#f9a8d4;border:1px solid rgba(255,62,165,.34)}
    .b-res{background:rgba(251,191,36,.14);color:#fde68a;border:1px solid rgba(251,191,36,.34)}
    .b-key{background:rgba(167,139,250,.14);color:#c4b5fd;border:1px solid rgba(167,139,250,.32)}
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
    .login .err{color:var(--bad);font-size:13px;margin-bottom:12px;padding:9px 12px;border-radius:10px;background:rgba(248,113,113,.1);border:1px solid rgba(248,113,113,.28)}
    .btn-discord{display:flex;align-items:center;justify-content:center;gap:10px;width:100%;padding:12px 16px;border-radius:11px;background:#5865F2;color:#fff;font-weight:700;font-size:14.5px;text-decoration:none;border:1px solid rgba(255,255,255,.16);box-shadow:0 10px 24px -10px rgba(88,101,242,.75);transition:background .15s,transform .1s}
    .btn-discord:hover{background:#4752C4;transform:translateY(-1px)}
    .login-sub{font-size:12px;color:var(--muted);text-align:center;margin:10px 0 0}
    .admin-user{display:inline-flex;align-items:center;gap:8px;padding:4px 11px 4px 5px;border-radius:999px;background:rgba(88,101,242,.15);border:1px solid rgba(88,101,242,.36);font-size:12px;font-weight:700;color:#e0e7ff}
    .admin-user img{width:22px;height:22px;border-radius:50%;object-fit:cover;display:block}
    .admin-role-tag{font-size:9.5px;text-transform:uppercase;letter-spacing:.07em;padding:2px 6px;border-radius:999px;background:rgba(52,211,153,.18);color:#6ee7b7;border:1px solid rgba(52,211,153,.32)}
  </style>
</head>
<body>
<?php if (!$authed): ?>
  <div class="login">
    <div class="login-brand"><span class="logo-mark">VC</span><h1>Vice Custom Admin</h1></div>
    <p>Sign in to monitor live Vice Custom workers, queue throughput, and relay telemetry.</p>
    <?php if ($loginError !== ''): ?><div class="err"><?= vc_e($loginError) ?></div><?php endif; ?>
    <?php if ($discordCfg !== null): ?>
      <a class="btn-discord" href="/admin?discord_login=1">
        <svg width="20" height="20" viewBox="0 0 127.14 96.36" fill="currentColor" aria-hidden="true"><path d="M107.7,8.07A105.15,105.15,0,0,0,81.47,0a72.06,72.06,0,0,0-3.36,6.83A97.68,97.68,0,0,0,49,6.83,72.37,72.37,0,0,0,45.64,0,105.89,105.89,0,0,0,19.39,8.09C2.79,32.65-1.71,56.6.54,80.21h0A105.73,105.73,0,0,0,32.71,96.36,77.7,77.7,0,0,0,39.6,85.25a68.42,68.42,0,0,1-10.85-5.18c.91-.66,1.8-1.34,2.66-2a75.57,75.57,0,0,0,64.32,0c.87.71,1.76,1.39,2.66,2a68.68,68.68,0,0,1-10.87,5.19,77,77,0,0,0,6.89,11.1A105.25,105.25,0,0,0,126.6,80.22h0C129.24,52.84,122.09,29.11,107.7,8.07ZM42.45,65.69C36.18,65.69,31,60,31,53s5-12.74,11.43-12.74S54,46,53.89,53,48.84,65.69,42.45,65.69Zm42.24,0C78.41,65.69,73.25,60,73.25,53s5-12.74,11.44-12.74S96.23,46,96.12,53,91.08,65.69,84.69,65.69Z"/></svg>
        Sign in with Discord
      </a>
      <div class="login-sub">Restricted to authorized Vice Customs Discord admins</div>
    <?php else: ?>
      <div class="err">Discord login is not configured on the server.</div>
    <?php endif; ?>
  </div>
<?php else: ?>
  <div class="wrap">
    <div class="top">
      <div class="brand">
        <span class="logo-mark">VC</span>
        <div class="brand-txt">
          <h1>Vice Custom · Admin</h1>
          <span class="brand-sub">vice-worker-v1 · Live Monitor</span>
        </div>
        <span class="pill pill-live" id="live-pill"><span class="dot ok pulse"></span><span id="live-mode">LIVE · 200ms</span></span>
      </div>
      <div class="actions">
        <?php if (!empty($adminSession['method']) && $adminSession['method'] === 'discord'): ?>
          <span class="admin-user">
            <?php if (!empty($adminSession['avatar'])): ?><img src="<?= vc_e($adminSession['avatar']) ?>" alt=""><?php endif; ?>
            <?= vc_e($adminSession['name']) ?>
            <span class="admin-role-tag">Staff</span>
          </span>
        <?php endif; ?>
        <a class="pill pill-dl" href="/worker/vicesave-ps5.elf" download>↓ PS5 ELF</a>
        <form method="post" action="/admin" style="margin:0" onsubmit="return confirm('Clear relay activity and diagnostic logs?')">
          <input type="hidden" name="action" value="clear_logs">
          <button type="submit" class="btn-ghost">Clear logs</button>
        </form>
        <form method="post" action="/admin" style="margin:0">
          <input type="hidden" name="action" value="logout">
          <button type="submit" class="btn-ghost">Sign out</button>
        </form>
      </div>
    </div>

    <div class="grid" id="kpis"></div>

    <section class="node-card" id="vc-ps5-node">
      <div class="node-top">
        <div class="node-title"><span class="dot warn" id="vcw-dot"></span>PS5 Worker Fleet <span class="badge b-op">Primary</span> <span class="badge b-ok" id="vcw-mode-badge">OPEN COMMUNITY</span></div>
        <div class="node-right">
          <input type="search" id="vcw-search" class="fleet-search" placeholder="Filter nodes…" autocomplete="off">
          <button type="button" id="vcw-compact-btn" class="btn-ghost" style="padding:5px 10px;font-size:11px" onclick="toggleFleetCompact()">Compact</button>
          <button type="button" class="btn-ghost" style="padding:5px 10px;font-size:11px" onclick="document.getElementById('vcw-cmd-wrap').classList.toggle('is-open')">Deploy Cmd</button>
          <span class="badge b-warn" id="vcw-ps5-badge">OFFLINE</span>
        </div>
      </div>
      <div class="node-sub" id="vcw-summary">Checking worker heartbeats…</div>
      <div class="hb-track"><div class="hb-fill is-off" id="vcw-ps5-bar"></div></div>
      <div class="inflight-bar" id="vc-inflight">
        <div class="inf-list" id="vc-inflight-list">All workers idle · ready for incoming saves</div>
        <span class="mono" style="font-size:11px;color:var(--dim)" id="vc-inflight-count">0 active</span>
      </div>
      <div class="cmd-bar" id="vcw-cmd-wrap">
        <code id="vcw-cmd">cat vicesave-ps5.elf | nc -w 2 &lt;PS5_IP&gt; 9021</code>
        <button type="button" class="cmd-copy" onclick="navigator.clipboard?.writeText(document.getElementById('vcw-cmd').textContent);this.textContent='Copied!';setTimeout(()=>this.textContent='Copy',1400)">Copy</button>
      </div>
      <div class="fleet-scroll"><div class="fleet-grid" id="vcw-nodes"></div></div>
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
          <div class="filters" id="wh-bar" title="Sends Timestamp, Op, Result, Duration &amp; Size to Discord (never IP or Backend)">
            <button type="button" class="fbtn" id="wh-toggle">Discord Auto: —</button>
            <button type="button" class="fbtn" id="wh-send-batch">Send to Discord</button>
            <button type="button" class="fbtn" id="wh-test">Test</button>
            <button type="button" class="fbtn" id="wh-set-url" title="Set or change Discord webhook URL">Set URL</button>
          </div>
          <span class="m" id="wh-msg" style="font-size:12px"></span>
          <span class="m" id="vc-jobs-count">—</span>
        </div>
      </div>
      <div class="tscroll">
        <table>
          <thead><tr><th>Time</th><th>Backend</th><th>Op</th><th>Result</th><th>Duration</th><th>Size</th><th>Ver</th><th>Discord</th></tr></thead>
          <tbody id="vc-jobs"></tbody>
        </table>
      </div>
    </section>

    <details class="card fold">
      <summary>
        <span>Diagnostic Log</span>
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
    let lastKpiSig = '', lastInfSig = '', lastVcSig = '', lastErrSig = '', lastNodesLayoutSig = '', lastLiveBadgeSig = '';
    let sseConnected = false, sseEvents = 0, actFilter = 'all';
    let fleetCompactManual = null, fleetQuery = '';
    function toggleFleetCompact() {
      const el = document.getElementById('vcw-nodes');
      const cur = el ? el.classList.contains('is-compact') : false;
      fleetCompactManual = !cur;
      renderLive();
    }
    document.getElementById('vcw-search')?.addEventListener('input', (ev) => {
      fleetQuery = (ev.target.value || '').trim().toLowerCase();
      renderLive();
    });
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

    function renderLive() {
      const r = STATE.relay;
      if (!r) return;
      const c = r.counts || {};
      const activeKeys = r.active_keys ?? 0;

      // KPIs (diff-patched only when values actually change -> zero DOM thrash)
      const okSum = (c.keys_ok||0) + (c.decrypt_ok||0) + (c.encrypt_ok||0) + (c.resign_ok||0);
      const saveErrSum = (c.decrypt_err||0) + (c.encrypt_err||0) + (c.resign_err||0);
      const errSum = (c.keys_err||0) + saveErrSum;
      const vcw = STATE.vc_workers || {};
      const totOps = okSum + errSum;
      const rateNum = totOps > 0 ? (okSum / totOps) * 100 : 100;
      const ratePct = totOps > 0 ? rateNum.toFixed(1) + '%' : '100%';
      const ps5Cnt = Number(vcw.ps5_count || 0);
      const capTotal = Math.max(6, ps5Cnt * 6);
      const qCount = Number(vcw.queued || 0);
      const qPct = Math.min(100, Math.round((qCount / capTotal) * 100));
      const saveTotal = (c.decrypt_ok||0)+(c.encrypt_ok||0)+(c.resign_ok||0);
      const kpiSig = `${activeKeys}|${qCount}|${capTotal}|${c.keys_ok}|${c.keys_err}|${c.decrypt_ok}|${c.encrypt_ok}|${c.resign_ok}|${saveErrSum}`;
      if (kpiSig !== lastKpiSig) {
        lastKpiSig = kpiSig;
        document.getElementById('kpis').innerHTML = `
          <div class="card kpi k-ok">
            <div class="kpi-head"><span class="k">Success Rate</span><span class="badge ${errSum===0?'b-ok':'b-warn'}">${errSum===0?'Healthy':'Check'}</span></div>
            <div class="v ${errSum===0?'is-ok':'is-cyan'}">${esc(ratePct)}</div>
            <div class="m">${okSum.toLocaleString()} succeeded · ${errSum} errors</div>
            <div class="kpi-bar"><i style="width:${rateNum.toFixed(1)}%"></i></div>
          </div>
          <div class="card kpi k-pink">
            <div class="kpi-head"><span class="k">Save Jobs</span><span class="badge b-enc">ASAV + PFS</span></div>
            <div class="v is-ok">${saveTotal.toLocaleString()}</div>
            <div class="mini-chips">
              <span class="mchip c-d">D:${c.decrypt_ok||0}</span>
              <span class="mchip c-e">E:${c.encrypt_ok||0}</span>
              <span class="mchip c-r">R:${c.resign_ok||0}</span>
            </div>
          </div>
          <div class="card kpi k-cyan">
            <div class="kpi-head"><span class="k">Transfer Keys (PPR)</span><span class="badge b-key">Fast Lane</span></div>
            <div class="v is-cyan">${(c.keys_ok||0).toLocaleString()}</div>
            <div class="m">${activeKeys} live · ${c.keys_err || 0} errors</div>
          </div>
          <div class="card kpi k-amber">
            <div class="kpi-head"><span class="k">Live Queue</span><span class="badge ${qCount>0?'b-live':'b-ok'}">${qCount>0?'Active':'Idle'}</span></div>
            <div class="v is-pink">${qCount} <span style="font-size:15px;font-weight:700;color:var(--muted)">/ ${capTotal}</span></div>
            <div class="m">${qCount ? 'Processing on PS5 fleet' : 'Ready for instant jobs'}</div>
            <div class="kpi-bar"><i style="width:${qPct}%"></i></div>
          </div>`;
      }

      // Fixed-height in-flight bar (never shifts page vertically!)
      const infWrap = document.getElementById('vc-inflight');
      const infList = document.getElementById('vc-inflight-list');
      const infCnt = document.getElementById('vc-inflight-count');
      if (infWrap && infList) {
        const activeJobs = (vcw.jobs || []).filter(j => ['queued','claimed','running'].includes(String(j.status||'').toLowerCase()));
        const infSig = activeJobs.map(j => `${j.id}:${j.operation}:${j.status}`).join('|');
        if (infSig !== lastInfSig) {
          lastInfSig = infSig;
          infWrap.classList.toggle('is-active', activeJobs.length > 0);
          if (infCnt) infCnt.textContent = `${activeJobs.length} active`;
          if (activeJobs.length > 0) {
            infList.innerHTML = activeJobs.map(j => {
              const op = String(j.operation || '').toLowerCase();
              const opCls = op === 'encrypt' ? 'b-enc' : op === 'decrypt' ? 'b-dec' : op === 'resign' ? 'b-res' : 'b-key';
              return `<div class="inf-pill"><span class="badge ${opCls}">${esc(op || 'job')}</span><span class="mono" style="color:var(--muted)">#${esc(j.id)}</span>${statusBadge(j.status)}</div>`;
            }).join('');
          } else {
            infList.textContent = 'All workers idle · ready for incoming saves';
          }
        }
      }

      // Recent activity table (with color-coded op pills + flash on new arrivals!)
      const opBadge = op => {
        const s = String(op || '').toLowerCase();
        const cls = s === 'encrypt' ? 'b-enc' : s === 'decrypt' ? 'b-dec' : s === 'resign' ? 'b-res' : s === 'keys' ? 'b-key' : 'b-op';
        return `<span class="badge ${cls}">${esc(s || '—')}</span>`;
      };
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
          `<tr class="${isNewArrival && idx === 0 ? 'is-new' : ''}"><td>${esc(fmtTime(j.ts))}</td><td class="mono">${esc(j.pool || '—')}</td><td>${opBadge(j.op)}</td><td>${j.ok ? statusBadge('ok') : `<span class="badge b-bad">${esc(j.status)} ${esc(j.code)}</span>`}</td><td class="mono">${esc(fmtMs(j.ms))}</td><td class="mono">${esc(fmtSize(j.bytes))}</td><td class="mono">${esc(j.ver || '—')}</td><td><button type="button" class="fbtn wh-row-btn" data-ts="${j.ts||0}" data-op="${esc(j.op||'')}" data-ok="${j.ok?1:0}" data-status="${j.status||200}" data-code="${esc(j.code||'')}" data-ms="${j.ms||0}" data-bytes="${j.bytes||0}">Send</button></td></tr>`
        ).join('') : `<tr><td colspan="8" class="m">No matching relay activity recorded.</td></tr>`;
      }
      renderWebhookBar();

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
        const cnt = Number(vcw.ps5_count || 0);
        const ps5Txt = vcw.ps5_online
          ? `${cnt} PS5 worker${cnt === 1 ? '' : 's'} connected · last heartbeat ${vcw.ps5_age ?? 0}s ago · ${vcw.queued || 0} job(s) in queue`
          : (vcw.ps5_age != null ? `0 PS5 workers online · last seen ${vcw.ps5_age}s ago · GarlicSaves backup active` : '0 PS5 workers connected · GarlicSaves backup active');
        vcwDot.className = 'dot ' + (vcw.ps5_online ? 'ok pulse' : 'warn');
        vcwSum.textContent = ps5Txt;
        if (ps5Node) ps5Node.classList.toggle('is-online', !!vcw.ps5_online);
        if (ps5Badge) {
          ps5Badge.className = 'badge ' + (vcw.ps5_online ? 'b-ok' : 'b-warn');
          ps5Badge.textContent = vcw.ps5_online ? `${cnt} PS5 ONLINE` : '0 PS5 OFFLINE';
        }
      }
      const nodesEl = document.getElementById('vcw-nodes');
      if (nodesEl) {
        const allNodes = vcw.ps5_nodes || [];
        const useCompact = fleetCompactManual !== null ? fleetCompactManual : (allNodes.length > 6);
        nodesEl.classList.toggle('is-compact', useCompact);
        const cBtn = document.getElementById('vcw-compact-btn');
        if (cBtn) cBtn.textContent = useCompact ? 'Cards' : 'Compact';
        const sBox = document.getElementById('vcw-search');
        if (sBox) sBox.classList.toggle('is-show', allNodes.length >= 6 || fleetQuery !== '');
        const nodes = fleetQuery
          ? allNodes.filter(n => `${n.id} ${n.ip} ${n.version || ''}`.toLowerCase().includes(fleetQuery))
          : allNodes;
        const fmtUp = s => s >= 3600 ? Math.floor(s/3600) + 'h ' + Math.floor((s%3600)/60) + 'm' : s >= 60 ? Math.floor(s/60) + 'm ' + (s%60) + 's' : s + 's';
        const layoutSig = `${useCompact?'c':'f'}|${fleetQuery}|` + nodes.map(n => `${n.id}:${n.ip}:${n.version||''}`).join(',');
        if (layoutSig !== lastNodesLayoutSig) {
          lastNodesLayoutSig = layoutSig;
          nodesEl.innerHTML = nodes.length ? nodes.map(n => `
            <div class="fleet-node" data-nid="${esc(n.id)}">
              <div class="fn-head">
                <div class="fn-id"><span class="dot ok pulse"></span>${esc(n.id)}</div>
                <span class="badge b-ok">ONLINE</span>
              </div>
              <div class="fn-ip">
                <span>${esc(n.ip)}</span>
                <span class="badge b-op" style="font-size:9.5px;padding:2px 7px">${esc(n.version || 'v1.8')}</span>
              </div>
              <div class="fn-meta">
                <div class="fn-stat"><span class="fn-lbl">Heartbeat</span><span class="fn-val" data-k="age" style="color:var(--ok)">${n.age}s ago</span></div>
                <div class="fn-stat"><span class="fn-lbl">Uptime</span><span class="fn-val" data-k="up">${esc(fmtUp(n.uptime || 0))}</span></div>
                <div class="fn-stat"><span class="fn-lbl">Polls</span><span class="fn-val" data-k="polls">${Number(n.polls || 1).toLocaleString()}</span></div>
              </div>
            </div>`).join('') : `<div class="fleet-empty">${fleetQuery ? 'No PS5 workers match your filter.' : 'No PS5 workers connected right now — GarlicSaves backup is standing by automatically.'}</div>`;
        } else {
          // Patch live counters in place -> zero DOM rebuild, zero scroll reset, zero flicker
          for (const n of nodes) {
            const card = nodesEl.querySelector(`.fleet-node[data-nid="${CSS.escape(n.id)}"]`);
            if (!card) continue;
            const aEl = card.querySelector('[data-k="age"]');
            const uEl = card.querySelector('[data-k="up"]');
            const pEl = card.querySelector('[data-k="polls"]');
            const aTxt = `${n.age}s ago`, uTxt = fmtUp(n.uptime || 0), pTxt = Number(n.polls || 1).toLocaleString();
            if (aEl && aEl.textContent !== aTxt) aEl.textContent = aTxt;
            if (uEl && uEl.textContent !== uTxt) uEl.textContent = uTxt;
            if (pEl && pEl.textContent !== pTxt) pEl.textContent = pTxt;
          }
        }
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
    }

    function renderWebhookBar() {
      const wh = STATE.webhook || {configured: false, auto_send: false};
      const tog = document.getElementById('wh-toggle');
      const sendBtn = document.getElementById('wh-send-batch');
      const testBtn = document.getElementById('wh-test');
      if (tog) {
        tog.textContent = !wh.configured ? 'Discord: Not Set' : (wh.auto_send ? 'Discord Auto: ON' : 'Discord Auto: OFF');
        tog.classList.toggle('is-on', !!(wh.configured && wh.auto_send));
        tog.disabled = !wh.configured;
      }
      if (sendBtn) sendBtn.disabled = !wh.configured;
      if (testBtn) testBtn.disabled = !wh.configured;
    }

    function setWhMsg(text, ok = true) {
      const el = document.getElementById('wh-msg');
      if (!el) return;
      el.textContent = text;
      el.style.color = ok ? '#4ade80' : '#f87171';
      clearTimeout(setWhMsg._t);
      setWhMsg._t = setTimeout(() => { el.textContent = ''; }, 4000);
    }

    async function postAdmin(params) {
      const body = new URLSearchParams(params);
      const res = await fetch('/admin', {method: 'POST', body, cache: 'no-store'});
      return res.json();
    }

    document.getElementById('wh-toggle')?.addEventListener('click', async () => {
      const cur = !!(STATE.webhook && STATE.webhook.auto_send);
      try {
        const d = await postAdmin({action: 'webhook_toggle', auto_send: cur ? '0' : '1'});
        if (d.webhook) STATE.webhook = d.webhook;
        renderWebhookBar();
        setWhMsg(STATE.webhook?.auto_send ? 'Auto-send ON' : 'Auto-send OFF', true);
      } catch { setWhMsg('Toggle failed', false); }
    });

    document.getElementById('wh-send-batch')?.addEventListener('click', async (ev) => {
      const btn = ev.currentTarget;
      btn.disabled = true;
      try {
        const d = await postAdmin({action: 'webhook_send_batch', filter: actFilter});
        setWhMsg(d.ok ? `Sent ${d.count ?? 0} rows to Discord` : (d.error || d.reason || 'Send failed'), !!d.ok);
      } catch { setWhMsg('Send failed', false); }
      finally { renderWebhookBar(); }
    });

    document.getElementById('wh-test')?.addEventListener('click', async (ev) => {
      const btn = ev.currentTarget;
      btn.disabled = true;
      try {
        const d = await postAdmin({action: 'webhook_test'});
        setWhMsg(d.ok ? 'Test sent to Discord!' : (d.error || d.reason || 'Test failed'), !!d.ok);
      } catch { setWhMsg('Test failed', false); }
      finally { renderWebhookBar(); }
    });

    document.getElementById('wh-set-url')?.addEventListener('click', async () => {
      const url = prompt('Paste Discord Webhook URL (leave blank to use server secret):', '');
      if (url === null) return;
      try {
        const d = await postAdmin({action: 'webhook_save_url', webhook_url: url.trim()});
        if (d.webhook) STATE.webhook = d.webhook;
        renderWebhookBar();
        setWhMsg(d.ok ? (url.trim() ? 'Webhook URL saved' : 'Cleared override URL') : (d.error || 'Save failed'), !!d.ok);
      } catch { setWhMsg('Save failed', false); }
    });

    document.getElementById('vc-jobs')?.addEventListener('click', async (ev) => {
      const btn = ev.target.closest?.('.wh-row-btn');
      if (!btn) return;
      btn.disabled = true;
      const orig = btn.textContent;
      btn.textContent = '…';
      try {
        const d = await postAdmin({
          action: 'webhook_send_row',
          ts: btn.dataset.ts || '0',
          op: btn.dataset.op || '',
          ok: btn.dataset.ok || '0',
          status: btn.dataset.status || '200',
          code: btn.dataset.code || '',
          ms: btn.dataset.ms || '0',
          bytes: btn.dataset.bytes || '0',
        });
        btn.textContent = d.ok ? 'Sent!' : 'Err';
        setWhMsg(d.ok ? 'Row sent to Discord' : (d.error || d.reason || 'Send failed'), !!d.ok);
      } catch {
        btn.textContent = 'Err';
        setWhMsg('Send failed', false);
      } finally {
        setTimeout(() => { btn.textContent = orig; btn.disabled = false; }, 1600);
      }
    });

    function applyFast(d) {
      if (!d || !d.relay) return;
      STATE.relay = d.relay;
      if (d.vc_workers) STATE.vc_workers = d.vc_workers;
      if (d.webhook) STATE.webhook = d.webhook;
      STATE.generated_at = d.generated_at || Math.floor(Date.now() / 1000);
      if (d.server_now) clockSkewMs = (d.server_now * 1000) - Date.now();
      renderLive();
    }

    // ---- Ultra Real-Time SSE Connection + Seamless 500ms Fallback (NEVER reloads page) ----
    let es = null, fallbackTimer = null, fastBusy = false, upBusy = false;

    function setLiveBadge(modeText, ok = true) {
      const sig = `${modeText}|${ok ? 1 : 0}`;
      if (sig === lastLiveBadgeSig) return;
      lastLiveBadgeSig = sig;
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
