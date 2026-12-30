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
require_once __DIR__ . '/includes/relay_guard.php';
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
    if (in_array($action, ['guard_save', 'guard_announce', 'guard_ban', 'guard_unban', 'guard_ban_hwid', 'guard_unban_hwid'], true)) {
        header('Content-Type: application/json; charset=utf-8');
        if (!vc_admin_authed($adminSecret)) {
            http_response_code(401);
            echo json_encode(['ok' => false, 'error' => 'unauthorized']);
            exit;
        }
        if ($action === 'guard_announce') {
            $saved = vc_guard_save_cfg([
                'announcement' => (string)($_POST['announcement'] ?? ''),
            ]);
            echo json_encode([
                'ok' => true,
                'translated' => count($saved['announcement_i18n'] ?? []),
                'guard' => vc_guard_admin_snapshot(),
            ], JSON_UNESCAPED_SLASHES);
            exit;
        }
        if ($action === 'guard_save') {
            vc_guard_save_cfg([
                'min_version'       => (string)($_POST['min_version'] ?? ''),
                'require_ticket'    => ((string)($_POST['require_ticket'] ?? '0')) === '1',
                'max_active_per_ip' => (int)($_POST['max_active_per_ip'] ?? 0),
                'hourly_save_limit' => (int)($_POST['hourly_save_limit'] ?? 0),
            ]);
            echo json_encode(['ok' => true, 'guard' => vc_guard_admin_snapshot()], JSON_UNESCAPED_SLASHES);
            exit;
        }
        $curCfg = vc_guard_load_cfg();
        if (in_array($action, ['guard_ban_hwid', 'guard_unban_hwid'], true)) {
            $targetHw = vc_guard_clean_hwid((string)($_POST['hwid'] ?? ''));
            if ($targetHw === '') {
                http_response_code(400);
                echo json_encode(['ok' => false, 'error' => 'Invalid 32-hex Hardware ID.']);
                exit;
            }
            $list = $curCfg['banned_hwids'] ?? [];
            if ($action === 'guard_ban_hwid') {
                if (!in_array($targetHw, $list, true)) {
                    $list[] = $targetHw;
                }
            } else {
                $list = array_values(array_filter($list, static fn(string $x): bool => $x !== $targetHw));
            }
            vc_guard_save_cfg(['banned_hwids' => $list]);
            echo json_encode(['ok' => true, 'guard' => vc_guard_admin_snapshot()], JSON_UNESCAPED_SLASHES);
            exit;
        }
        $targetIp = trim((string)($_POST['ip'] ?? ''));
        if ($targetIp === '' || !filter_var($targetIp, FILTER_VALIDATE_IP)) {
            http_response_code(400);
            echo json_encode(['ok' => false, 'error' => 'Invalid IP address.']);
            exit;
        }
        $list = $curCfg['banned_ips'] ?? [];
        if ($action === 'guard_ban') {
            if (!in_array($targetIp, $list, true)) {
                $list[] = $targetIp;
            }
        } else {
            $list = array_values(array_filter($list, static fn(string $x): bool => $x !== $targetIp));
        }
        vc_guard_save_cfg(['banned_ips' => $list]);
        echo json_encode(['ok' => true, 'guard' => vc_guard_admin_snapshot()], JSON_UNESCAPED_SLASHES);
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

    $activeVcJobs = array_values(array_filter($vcJobs, static function (array $j) use ($nowTs): bool {
        $st = strtolower((string)($j['status'] ?? ''));
        if (!in_array($st, ['queued', 'claimed', 'running'], true)) {
            return false;
        }
        $upd = (int)($j['updated_at'] ?: $j['created_at']);
        return ($upd <= 0 || ($nowTs - $upd) <= 300);
    }));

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
            'queued' => count($activeVcJobs),
            'open_mode' => (count(vc_worker_configured_keys()) === 0),
            'jobs' => $activeVcJobs,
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
        'guard' => vc_guard_admin_snapshot(),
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
        clearstatcache(true);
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
            . json_encode($fast['guard']['totals'] ?? []) . '|'
            . (int)($fast['guard']['cfg']['updated_at'] ?? 0) . '|'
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
$loginOnlineCount = !$authed ? count(vc_worker_online_nodes('ps5', 30)) : 0;
$loginQueuedCount = !$authed ? vc_worker_count_active_jobs('ps5') : 0;
?><!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <meta name="robots" content="noindex,nofollow">
  <link rel="icon" href="/assets/art/icon.svg" type="image/svg+xml">
  <title>Vice Custom · Admin</title>
  <style>
    :root{
      --bg:#05070e;--bg2:#0a0f1d;--panel:rgba(12,18,34,.82);--panel2:rgba(19,28,50,.9);
      --line:rgba(255,255,255,.075);--line2:rgba(255,255,255,.16);
      --txt:#f4f7ff;--muted:#8a9ec2;--dim:#5b6f94;
      --pink:#ff3ea5;--coral:#ff6b6b;--cyan:#22d3ee;--violet:#a78bfa;
      --ok:#34d399;--warn:#fbbf24;--bad:#fb7185;
      --sb:244px;
    }
    *{box-sizing:border-box}
    html{scrollbar-color:rgba(148,163,184,.28) transparent;scrollbar-width:thin}
    ::-webkit-scrollbar{width:7px;height:7px}
    ::-webkit-scrollbar-track{background:transparent}
    ::-webkit-scrollbar-thumb{background:rgba(148,163,184,.22);border-radius:999px}
    ::-webkit-scrollbar-thumb:hover{background:rgba(148,163,184,.4)}
    body{
      margin:0;min-height:100vh;color:var(--txt);
      font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Inter,sans-serif;
      background:
        radial-gradient(ellipse 48% 36% at 15% -6%,rgba(255,62,165,.15),transparent 65%),
        radial-gradient(ellipse 46% 34% at 92% -4%,rgba(34,211,238,.14),transparent 65%),
        radial-gradient(ellipse 52% 40% at 55% 110%,rgba(139,92,246,.12),transparent 60%),
        var(--bg);
      -webkit-font-smoothing:antialiased;
    }

    /* ==================== CINEMATIC GTA VI ADMIN LOGIN ==================== */
    .login-stage{
      position:relative;min-height:100vh;width:100%;display:flex;align-items:center;
      padding:88px clamp(22px,7.5vw,108px) 44px;overflow:hidden;
      background:#05070e url('/assets/art/admin-login-bg.jpg?v=1') 74% center / cover no-repeat;
    }
    .login-stage::before{
      content:"";position:absolute;inset:0;pointer-events:none;
      background:
        linear-gradient(102deg,rgba(4,6,13,.88) 0%,rgba(4,6,13,.64) 36%,rgba(4,6,13,.14) 66%,rgba(4,6,13,.04) 100%),
        linear-gradient(180deg,rgba(4,6,13,.46) 0%,transparent 22%,transparent 76%,rgba(4,6,13,.62) 100%),
        radial-gradient(circle at 16% 32%,rgba(255,62,165,.20),transparent 42%),
        radial-gradient(circle at 24% 84%,rgba(34,211,238,.15),transparent 42%);
    }
    .login-topbar{
      position:fixed;top:0;left:0;right:0;z-index:10;
      display:flex;align-items:center;justify-content:space-between;gap:12px;
      padding:18px clamp(22px,7.5vw,108px);
    }
    .login-tb-brand{
      display:inline-flex;align-items:center;gap:10px;text-decoration:none;color:#fff;
      font-weight:800;font-size:15px;letter-spacing:-.02em;
    }
    .login-tb-brand img{width:30px;height:30px;border-radius:8px;filter:drop-shadow(0 0 12px rgba(255,62,165,.4))}
    .login-tb-right{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
    .login-pill{
      display:inline-flex;align-items:center;gap:7px;padding:7px 13px;border-radius:999px;
      background:rgba(8,12,24,.66);backdrop-filter:blur(14px);-webkit-backdrop-filter:blur(14px);
      border:1px solid rgba(255,255,255,.13);color:#dbe7ff;font-size:12px;font-weight:600;
      text-decoration:none;transition:.15s;
    }
    .login-pill:hover{color:#fff;border-color:rgba(255,255,255,.3);background:rgba(14,20,38,.84)}
    .login-wrap{position:relative;z-index:2;width:100%;max-width:430px}
    .login-card{
      position:relative;overflow:hidden;
      padding:36px 32px 30px;border-radius:26px;
      background:linear-gradient(165deg,rgba(12,18,36,.78),rgba(6,10,20,.86));
      backdrop-filter:blur(28px) saturate(1.3);-webkit-backdrop-filter:blur(28px) saturate(1.3);
      border:1px solid rgba(255,255,255,.15);
      box-shadow:0 40px 100px rgba(0,0,0,.76),0 0 60px -20px rgba(255,62,165,.28),inset 0 1px 0 rgba(255,255,255,.16);
    }
    .login-card::before{
      content:"";position:absolute;inset:0 0 auto 0;height:3px;
      background:linear-gradient(90deg,#ff3ea5,#a855f7 50%,#22d3ee);
    }
    .login-logo-wrap{display:flex;align-items:center;gap:16px;margin-bottom:22px}
    .login-logo-ring{
      width:62px;height:62px;border-radius:18px;padding:3px;flex-shrink:0;
      background:linear-gradient(135deg,#ff3ea5,#a855f7 52%,#22d3ee);
      box-shadow:0 0 32px rgba(255,62,165,.38);
    }
    .login-logo-ring img{width:100%;height:100%;border-radius:15px;display:block;background:#070b16}
    .login-eyebrow{
      display:inline-flex;align-items:center;gap:6px;padding:3px 9px;border-radius:999px;margin-bottom:6px;
      background:rgba(34,211,238,.12);border:1px solid rgba(34,211,238,.3);
      font-size:10px;font-weight:800;letter-spacing:.12em;text-transform:uppercase;color:#67e8f9;
    }
    .login-brand-name{
      margin:0;font-size:28px;font-weight:900;letter-spacing:-.04em;line-height:1.02;
      background:linear-gradient(90deg,#fff 22%,#ffd4ec 65%,#a5f3fc 100%);
      -webkit-background-clip:text;background-clip:text;color:transparent;
    }
    .login-desc{margin:0 0 20px;color:#c4d2ec;font-size:13.5px;line-height:1.6}
    .login-stats{
      display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:22px;
    }
    .ls-box{
      padding:11px 13px;border-radius:13px;
      background:rgba(255,255,255,.04);border:1px solid rgba(255,255,255,.09);
    }
    .ls-k{font-size:10px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--muted)}
    .ls-v{margin-top:4px;font-size:15px;font-weight:800;color:#fff;display:flex;align-items:center;gap:7px;font-variant-numeric:tabular-nums}
    .login-err{
      color:#fecdd3;font-size:13px;margin-bottom:16px;padding:11px 13px;border-radius:12px;
      background:rgba(244,63,94,.16);border:1px solid rgba(244,63,94,.4);line-height:1.45;
    }
    .btn-discord{
      position:relative;overflow:hidden;display:flex;align-items:center;justify-content:center;gap:11px;width:100%;
      padding:15px 20px;border-radius:14px;background:linear-gradient(135deg,#5865F2,#4752C4);color:#fff;
      font-weight:800;font-size:15px;letter-spacing:-.01em;text-decoration:none;
      border:1px solid rgba(255,255,255,.24);
      box-shadow:0 18px 36px -10px rgba(88,101,242,.88),inset 0 1px 0 rgba(255,255,255,.24);
      transition:transform .14s,box-shadow .18s,filter .15s;
    }
    .btn-discord::after{
      content:"";position:absolute;top:0;left:-120%;width:70%;height:100%;
      background:linear-gradient(90deg,transparent,rgba(255,255,255,.22),transparent);
      transform:skewX(-20deg);transition:left .55s ease;
    }
    .btn-discord:hover::after{left:140%}
    .btn-discord:hover{transform:translateY(-2px);filter:brightness(1.06);box-shadow:0 24px 42px -10px rgba(88,101,242,.95)}
    .login-note{
      margin-top:15px;display:flex;align-items:center;justify-content:center;gap:6px;
      font-size:11.5px;color:#93a6c8;
    }
    @media (max-width:760px){
      .login-stage{justify-content:center;padding-top:86px;background-position:76% center}
      .login-stage::before{background:linear-gradient(180deg,rgba(4,6,13,.45) 0%,rgba(4,6,13,.82) 52%,rgba(4,6,13,.95) 100%)}
      .login-topbar{padding:14px 18px}
    }

    /* ==================== SIDEBAR STAFF PANEL SHELL ==================== */
    .app{display:grid;grid-template-columns:var(--sb) minmax(0,1fr);min-height:100vh}
    .sidebar{
      position:sticky;top:0;height:100vh;display:flex;flex-direction:column;justify-content:space-between;
      padding:20px 14px 16px;
      background:linear-gradient(180deg,rgba(10,15,30,.94),rgba(6,9,18,.96));
      backdrop-filter:blur(22px);
      border-right:1px solid var(--line);box-shadow:8px 0 32px rgba(0,0,0,.3);z-index:20;
    }
    .sb-brand{display:flex;align-items:center;gap:11px;padding:2px 6px 16px;border-bottom:1px solid var(--line);margin-bottom:14px}
    .sb-brand-ring{
      width:38px;height:38px;border-radius:11px;padding:2px;flex-shrink:0;
      background:linear-gradient(135deg,rgba(255,62,165,.7),rgba(34,211,238,.7));
      box-shadow:0 0 18px rgba(255,62,165,.25);
    }
    .sb-brand-ring img{width:100%;height:100%;border-radius:9px;display:block;background:#070b16}
    .sb-title{
      margin:0;font-size:16px;font-weight:900;letter-spacing:-.025em;
      background:linear-gradient(90deg,#fff 20%,#ffd4ec 65%,#a5f3fc 100%);
      -webkit-background-clip:text;background-clip:text;color:transparent;
    }
    .sb-sub{font-size:10px;font-weight:700;letter-spacing:.1em;text-transform:uppercase;color:var(--dim);margin-top:1px}

    .sb-live{
      display:flex;align-items:center;justify-content:space-between;gap:8px;padding:8px 12px;border-radius:11px;margin-bottom:18px;
      background:linear-gradient(135deg,rgba(52,211,153,.11),rgba(34,211,238,.06));
      border:1px solid rgba(52,211,153,.26);
      font-size:11.5px;font-weight:700;color:#6ee7b7;letter-spacing:.02em;
    }
    .sb-sec{font-size:9.5px;font-weight:800;letter-spacing:.12em;text-transform:uppercase;color:var(--dim);padding:0 10px 7px}
    .sb-nav{display:flex;flex-direction:column;gap:4px}
    .nav-btn{
      position:relative;display:flex;align-items:center;justify-content:space-between;gap:10px;width:100%;
      padding:10px 12px;border-radius:11px;border:1px solid transparent;
      background:transparent;color:var(--muted);font:600 13px/1 inherit;cursor:pointer;
      text-align:left;transition:background .15s,color .15s,border-color .15s;
    }
    .nav-btn:hover{background:rgba(255,255,255,.045);color:var(--txt)}
    .nav-btn.is-on{
      background:linear-gradient(135deg,rgba(255,62,165,.16),rgba(34,211,238,.11));
      border-color:rgba(255,255,255,.11);color:#fff;
      box-shadow:0 6px 18px rgba(0,0,0,.22),inset 0 1px 0 rgba(255,255,255,.09);
    }
    .nav-btn.is-on::before{
      content:"";position:absolute;left:-14px;top:8px;bottom:8px;width:3px;border-radius:0 4px 4px 0;
      background:linear-gradient(180deg,var(--pink),var(--cyan));
    }
    .nav-l{display:flex;align-items:center;gap:10px}
    .nav-l svg{width:16px;height:16px;opacity:.85;flex-shrink:0}
    .nav-count{
      font:700 10.5px/1 ui-monospace,Consolas,monospace;padding:3px 7px;border-radius:999px;
      background:rgba(255,255,255,.06);color:var(--muted);
    }
    .nav-btn.is-on .nav-count{background:rgba(255,255,255,.15);color:#fff}
    .nav-count.is-ok{background:rgba(52,211,153,.15);color:#6ee7b7}
    .nav-count.is-bad{background:rgba(251,113,133,.18);color:#fda4af}

    .sb-foot{padding-top:14px;border-top:1px solid var(--line);display:flex;flex-direction:column;gap:10px}
    .staff-card{
      display:flex;align-items:center;gap:10px;padding:9px 10px;border-radius:12px;
      background:linear-gradient(145deg,rgba(88,101,242,.15),rgba(17,24,45,.75));
      border:1px solid rgba(88,101,242,.3);
    }
    .staff-card img{width:32px;height:32px;border-radius:50%;object-fit:cover;flex-shrink:0;border:1.5px solid rgba(255,255,255,.22)}
    .staff-name{font-size:12.5px;font-weight:700;color:#eef2ff;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
    .staff-role{font-size:10px;font-weight:700;letter-spacing:.07em;text-transform:uppercase;color:#6ee7b7}
    .sb-foot-actions{display:grid;grid-template-columns:1fr 1fr;gap:6px}
    .sb-mini-btn{
      display:inline-flex;align-items:center;justify-content:center;gap:5px;width:100%;
      padding:8px 8px;border-radius:9px;border:1px solid var(--line);
      background:rgba(255,255,255,.04);color:var(--muted);font:600 11.5px/1 inherit;
      text-decoration:none;cursor:pointer;transition:.14s;
    }
    .sb-mini-btn:hover{color:#fff;border-color:var(--line2);background:rgba(255,255,255,.09)}

    /* Main Content Stage */
    .main{min-width:0;padding:24px clamp(18px,2.8vw,36px) 52px;max-width:1440px}
    .page-head{
      display:flex;align-items:flex-end;justify-content:space-between;gap:14px;flex-wrap:wrap;
      margin-bottom:22px;padding-bottom:16px;border-bottom:1px solid rgba(255,255,255,.06);
    }
    .page-head h1{margin:0;font-size:24px;font-weight:800;letter-spacing:-.035em}
    .page-head p{margin:4px 0 0;font-size:13px;color:var(--muted)}
    .view{display:none}
    .view.is-on{display:block;animation:vcTabIn .18s ease-out}
    @keyframes vcTabIn{from{opacity:0;transform:translateY(4px)}to{opacity:1;transform:none}}

    /* Overview Vice City Welcome Banner */
    .ov-hero{
      position:relative;overflow:hidden;display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap;
      padding:20px 24px;margin-bottom:18px;border-radius:18px;
      background:linear-gradient(120deg,rgba(16,23,44,.94) 0%,rgba(12,18,35,.86) 55%,rgba(22,14,38,.78) 100%);
      border:1px solid rgba(255,255,255,.1);
      box-shadow:0 18px 44px rgba(0,0,0,.38),inset 0 1px 0 rgba(255,255,255,.07);
    }
    .ov-hero::before{
      content:"";position:absolute;inset:0;pointer-events:none;
      background:url('/assets/art/admin-login-bg.jpg?v=1') 82% 28% / cover no-repeat;
      opacity:.24;mask-image:linear-gradient(90deg,transparent 12%,rgba(0,0,0,.85) 75%,#000 100%);
      -webkit-mask-image:linear-gradient(90deg,transparent 12%,rgba(0,0,0,.85) 75%,#000 100%);
    }
    .ov-hero::after{
      content:"";position:absolute;inset:0 0 auto 0;height:2px;
      background:linear-gradient(90deg,var(--pink),var(--violet) 50%,var(--cyan));opacity:.9;
    }
    .ov-hero-l,.ov-hero-r{position:relative;z-index:2}
    .ov-hero h1{
      margin:0;font-size:23px;font-weight:900;letter-spacing:-.035em;
      background:linear-gradient(90deg,#fff 35%,#ffd4ec 78%,#a5f3fc 100%);
      -webkit-background-clip:text;background-clip:text;color:transparent;
    }
    .ov-hero p{margin:4px 0 0;font-size:13px;color:#b4c4e0}
    .ov-hero-r{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
    .hero-pill{
      display:inline-flex;align-items:center;gap:7px;padding:7px 13px;border-radius:999px;
      background:rgba(6,10,20,.72);backdrop-filter:blur(12px);
      border:1px solid rgba(255,255,255,.12);font-size:12px;font-weight:700;color:#e2ebff;
    }

    /* Dots & Badges */
    .dot{width:8px;height:8px;border-radius:50%;background:var(--dim);flex-shrink:0}
    .dot.ok{background:var(--ok);box-shadow:0 0 10px var(--ok)}
    .dot.warn{background:var(--warn);box-shadow:0 0 10px var(--warn)}
    .dot.bad{background:var(--bad);box-shadow:0 0 10px var(--bad)}
    .dot.pulse{animation:vcPulse 1.5s ease-in-out infinite}
    @keyframes vcPulse{0%,100%{opacity:1;transform:scale(1)}50%{opacity:.38;transform:scale(.82)}}
    @keyframes vcRowFlash{0%{background:rgba(34,211,238,.2)}100%{background:transparent}}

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

    button,.btn{
      appearance:none;border:1px solid var(--line);background:rgba(255,255,255,.045);color:var(--txt);
      padding:7px 12px;border-radius:10px;font:600 12px/1 inherit;cursor:pointer;transition:.15s;
      text-decoration:none;display:inline-flex;align-items:center;gap:6px;
    }
    button:hover,.btn:hover{border-color:var(--line2);background:rgba(255,255,255,.1)}
    .btn-ghost{background:transparent;color:var(--muted)}
    .btn-ghost:hover{color:#fff;background:rgba(255,255,255,.06)}
    .btn-cyan{background:rgba(34,211,238,.11);border-color:rgba(34,211,238,.32);color:#a5f3fc}
    .btn-cyan:hover{background:rgba(34,211,238,.2);color:#fff}
    .btn-danger{background:rgba(244,63,94,.1);border-color:rgba(244,63,94,.3);color:#fda4af}
    .btn-danger:hover{background:rgba(244,63,94,.2);color:#fff}

    /* Glass Cards & KPI Strip */
    .card{
      background:linear-gradient(180deg,rgba(15,22,40,.84),rgba(10,15,29,.84));
      backdrop-filter:blur(18px);border:1px solid var(--line);
      border-radius:16px;padding:18px 20px;
      box-shadow:0 14px 36px rgba(0,0,0,.3),inset 0 1px 0 rgba(255,255,255,.05);
    }
    .grid4{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-bottom:16px}
    @media (max-width:1100px){.grid4{grid-template-columns:repeat(2,1fr)}}
    @media (max-width:560px){.grid4{grid-template-columns:1fr}}
    .kpi{position:relative;overflow:hidden;padding:17px 18px 16px;transition:transform .16s,border-color .16s,box-shadow .18s}
    .kpi:hover{transform:translateY(-2px);border-color:var(--line2)}
    .kpi.k-ok:hover{box-shadow:0 16px 36px rgba(16,185,129,.14),inset 0 1px 0 rgba(255,255,255,.08)}
    .kpi.k-pink:hover{box-shadow:0 16px 36px rgba(255,62,165,.15),inset 0 1px 0 rgba(255,255,255,.08)}
    .kpi.k-cyan:hover{box-shadow:0 16px 36px rgba(34,211,238,.14),inset 0 1px 0 rgba(255,255,255,.08)}
    .kpi.k-amber:hover{box-shadow:0 16px 36px rgba(251,191,36,.14),inset 0 1px 0 rgba(255,255,255,.08)}
    .kpi::before{content:"";position:absolute;inset:0 0 auto 0;height:2px;background:var(--accent)}
    .kpi.k-ok{--accent:linear-gradient(90deg,#10b981,#22d3ee)}
    .kpi.k-pink{--accent:linear-gradient(90deg,#ec4899,#a855f7)}
    .kpi.k-cyan{--accent:linear-gradient(90deg,#06b6d4,#818cf8)}
    .kpi.k-amber{--accent:linear-gradient(90deg,#f59e0b,#ff3ea5)}
    .kpi-head{display:flex;align-items:center;justify-content:space-between;gap:8px}
    .kpi-ico{
      width:28px;height:28px;border-radius:8px;display:grid;place-items:center;flex-shrink:0;
      background:rgba(255,255,255,.05);border:1px solid var(--line);color:var(--muted);
    }
    .kpi.k-ok .kpi-ico{background:rgba(52,211,153,.12);border-color:rgba(52,211,153,.28);color:#6ee7b7}
    .kpi.k-pink .kpi-ico{background:rgba(255,62,165,.12);border-color:rgba(255,62,165,.28);color:#f9a8d4}
    .kpi.k-cyan .kpi-ico{background:rgba(34,211,238,.12);border-color:rgba(34,211,238,.28);color:#67e8f9}
    .kpi.k-amber .kpi-ico{background:rgba(251,191,36,.12);border-color:rgba(251,191,36,.28);color:#fde68a}
    .k{font-size:11px;text-transform:uppercase;letter-spacing:.08em;color:var(--muted);font-weight:700}
    .v{font-size:31px;font-weight:800;margin:8px 0 6px;letter-spacing:-.04em;line-height:1.02;font-variant-numeric:tabular-nums}
    .v.is-ok{color:var(--ok)}.v.is-cyan{color:var(--cyan)}.v.is-pink{color:#ff7ac6}
    .m{font-size:12px;color:var(--muted)}
    .kpi-bar{height:4px;border-radius:999px;background:rgba(255,255,255,.06);overflow:hidden;margin-top:11px}
    .kpi-bar > i{display:block;height:100%;border-radius:999px;background:var(--accent);transition:width .4s ease}
    .mini-chips{display:flex;gap:6px;flex-wrap:wrap;margin-top:6px}
    .mchip{font:700 11px/1 ui-monospace,Consolas,monospace;padding:3px 7px;border-radius:6px;background:rgba(255,255,255,.05);border:1px solid var(--line)}
    .mchip.c-d{color:#67e8f9;border-color:rgba(34,211,238,.25);background:rgba(34,211,238,.08)}
    .mchip.c-e{color:#f9a8d4;border-color:rgba(255,62,165,.25);background:rgba(255,62,165,.08)}
    .mchip.c-r{color:#fde68a;border-color:rgba(251,191,36,.25);background:rgba(251,191,36,.08)}

    /* Live 24-Job Pulse Sparkbar */
    .spark-card{margin-bottom:16px;padding:14px 18px}
    .spark-top{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:10px}
    .spark-title{font-size:12px;font-weight:700;color:var(--muted);display:flex;align-items:center;gap:8px}
    .spark-legend{display:flex;gap:10px;flex-wrap:wrap;font-size:11px;color:var(--dim);font-weight:600}
    .spark-legend span{display:inline-flex;align-items:center;gap:5px}
    .spark-legend i{width:7px;height:7px;border-radius:2px;display:inline-block}
    .spark-bars{
      display:grid;grid-template-columns:repeat(24,1fr);gap:5px;align-items:end;height:44px;
      padding:4px 2px 0;
    }
    .sp-bar{
      position:relative;height:100%;display:flex;align-items:flex-end;cursor:pointer;
    }
    .sp-bar::after{
      content:attr(data-tip);position:absolute;bottom:calc(100% + 8px);left:50%;transform:translateX(-50%) translateY(4px);
      padding:5px 9px;border-radius:8px;white-space:nowrap;pointer-events:none;opacity:0;z-index:30;
      background:rgba(7,11,22,.96);border:1px solid rgba(255,255,255,.16);
      font:600 11px/1.2 ui-monospace,Consolas,monospace;color:#f4f7ff;
      box-shadow:0 10px 24px rgba(0,0,0,.55);transition:opacity .12s,transform .12s;
    }
    .sp-bar[data-tip]:hover::after{opacity:1;transform:translateX(-50%) translateY(0)}
    .sp-fill{
      width:100%;min-height:5px;border-radius:4px 4px 2px 2px;transition:height .25s ease,filter .15s;
      background:rgba(255,255,255,.07);
    }
    .sp-bar:hover .sp-fill{filter:brightness(1.3)}
    .sp-fill.c-enc{background:linear-gradient(180deg,#ff4db0,#a855f7)}
    .sp-fill.c-dec{background:linear-gradient(180deg,#22d3ee,#3b82f6)}
    .sp-fill.c-res{background:linear-gradient(180deg,#fbbf24,#f97316)}
    .sp-fill.c-key{background:linear-gradient(180deg,#a78bfa,#6366f1)}
    .sp-fill.c-err{background:linear-gradient(180deg,#fb7185,#e11d48)}

    /* Fixed-height In-Flight Strip */
    .inflight-bar{
      display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;
      min-height:42px;padding:8px 14px;margin-bottom:16px;border-radius:12px;
      background:rgba(10,16,30,.72);border:1px solid var(--line);font-size:12.5px;color:var(--muted);
      transition:border-color .2s,background .2s;
    }
    .inflight-bar.is-active{
      background:linear-gradient(90deg,rgba(255,62,165,.13),rgba(34,211,238,.11),rgba(139,92,246,.13));
      border-color:rgba(34,211,238,.38);color:var(--txt);
    }
    .inf-list{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
    .inf-pill{display:inline-flex;align-items:center;gap:6px;padding:3px 9px;border-radius:8px;background:rgba(6,10,20,.84);border:1px solid rgba(255,255,255,.12);font-size:11.5px}

    /* Overview 2-Column Split */
    .ov-split{display:grid;grid-template-columns:1fr 1.55fr;gap:14px}
    @media (max-width:1080px){.ov-split{grid-template-columns:1fr}}

    /* Fleet Cards */
    .sec-h{display:flex;align-items:center;justify-content:space-between;gap:10px;margin:0 0 14px;flex-wrap:wrap}
    .sec-h h2{margin:0;font-size:15px;font-weight:800;display:flex;align-items:center;gap:8px;letter-spacing:-.015em}
    .hb-track{height:3px;border-radius:999px;background:rgba(255,255,255,.06);overflow:hidden;margin-bottom:14px}
    .hb-fill{height:100%;width:0%;border-radius:999px;background:linear-gradient(90deg,var(--ok),var(--cyan));transition:width .4s ease}
    .hb-fill.is-off{background:rgba(251,191,36,.45)}
    .cmd-bar{
      display:none;align-items:center;justify-content:space-between;gap:10px;margin-bottom:14px;
      background:rgba(5,8,16,.88);border:1px solid var(--line);border-radius:10px;padding:9px 12px;
    }
    .cmd-bar.is-open{display:flex}
    .cmd-bar code{font:12px/1.4 ui-monospace,Consolas,monospace;color:#a5f3fc;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
    .fleet-search{
      padding:6px 11px;border-radius:9px;border:1px solid var(--line);
      background:rgba(5,8,16,.8);color:var(--txt);font:12px inherit;width:190px;outline:none;
    }
    .fleet-search:focus{border-color:var(--cyan)}
    .fleet-scroll{max-height:560px;overflow-y:auto;padding-right:4px}
    .fleet-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(270px,1fr));gap:11px}
    .fleet-grid.is-compact{grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:8px}
    .fleet-node{
      position:relative;overflow:hidden;padding:14px 16px 13px;border-radius:14px;
      background:linear-gradient(160deg,rgba(20,30,54,.82),rgba(9,14,28,.88));
      border:1px solid rgba(52,211,153,.2);
      box-shadow:0 8px 22px rgba(0,0,0,.22),inset 0 1px 0 rgba(255,255,255,.05);
      transition:border-color .16s,transform .16s;
    }
    .fleet-node:hover{border-color:rgba(52,211,153,.48);transform:translateY(-1px)}
    .fn-bar{height:3px;border-radius:999px;background:rgba(255,255,255,.06);overflow:hidden;margin-top:10px}
    .fn-bar > i{display:block;height:100%;border-radius:999px;background:linear-gradient(90deg,var(--ok),var(--cyan));transition:width .35s ease}
    .fleet-grid.is-compact .fleet-node{padding:9px 12px}
    .fn-head{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px}
    .fn-id{display:flex;align-items:center;gap:8px;font:700 13px/1 ui-monospace,Consolas,monospace;color:#fff}
    .fn-ip{font:500 11.5px/1 ui-monospace,Consolas,monospace;color:var(--muted);margin-bottom:10px;display:flex;align-items:center;justify-content:space-between}
    .fn-meta{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;padding-top:9px;border-top:1px solid rgba(255,255,255,.06)}
    .fn-stat{display:flex;flex-direction:column;gap:2px}
    .fn-lbl{font-size:9.5px;text-transform:uppercase;letter-spacing:.07em;color:var(--dim);font-weight:700}
    .fn-val{font:600 12px/1.2 ui-monospace,Consolas,monospace;color:#dbe7ff}
    .fleet-empty{padding:24px;text-align:center;border-radius:12px;border:1px dashed rgba(255,255,255,.12);color:var(--muted);font-size:13px}

    /* Tables & Filters */
    .filters{display:inline-flex;gap:4px;background:rgba(5,8,16,.75);padding:3px;border-radius:10px;border:1px solid var(--line)}
    .fbtn{padding:5px 10px;border:0;background:transparent;color:var(--muted);border-radius:7px;font-size:11.5px;font-weight:700;cursor:pointer}
    .fbtn:hover{color:#fff;background:rgba(255,255,255,.07)}
    .fbtn.is-on{background:linear-gradient(135deg,rgba(255,62,165,.32),rgba(34,211,238,.28));color:#fff}
    .tscroll{overflow-x:auto;-webkit-overflow-scrolling:touch;max-height:560px;overflow-y:auto;border-radius:11px;border:1px solid rgba(255,255,255,.05);background:rgba(6,10,20,.48)}
    .tscroll.is-short{max-height:360px}
    table{width:100%;border-collapse:collapse;font-size:12.5px}
    th,td{text-align:left;padding:9px 11px;border-bottom:1px solid rgba(255,255,255,.05);white-space:nowrap}
    th{position:sticky;top:0;background:#0c1324;font-size:10px;text-transform:uppercase;letter-spacing:.08em;color:var(--dim);font-weight:700;z-index:1;border-bottom:1px solid var(--line)}
    tbody tr:hover{background:rgba(255,255,255,.03)}
    tr.is-new{animation:vcRowFlash 1.6s ease-out}
    .mono{font-family:ui-monospace,SFMono-Regular,Consolas,monospace;font-size:12px;font-variant-numeric:tabular-nums}
    .errbox{background:rgba(5,8,16,.88);border:1px solid var(--line);border-radius:12px;padding:14px 16px;font:12px/1.65 ui-monospace,Consolas,monospace;color:#fda4af;max-height:420px;overflow:auto;white-space:pre-wrap;word-break:break-word}

    /* Mobile & Tablet Responsive Optimization */
    @media (max-width:860px){
      body{overflow-x:hidden}
      .app{grid-template-columns:1fr;min-height:100dvh}
      .sidebar{
        position:sticky;top:0;height:auto;z-index:40;
        border-right:0;border-bottom:1px solid var(--line);
        padding:10px 12px 10px;gap:8px;
        background:rgba(7,11,22,.96);backdrop-filter:blur(20px);
        box-shadow:0 8px 24px rgba(0,0,0,.4);
      }
      .sidebar > div:first-child{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px}
      .sb-brand{padding:0;margin:0;border-bottom:0;gap:9px}
      .sb-brand-ring{width:32px;height:32px;border-radius:9px}
      .sb-title{font-size:14.5px}
      .sb-sub{font-size:9px}
      .sb-live{margin:0;padding:5px 10px;font-size:11px;border-radius:999px}
      .sb-sec{display:none}
      .sb-nav{
        width:100%;flex-direction:row;overflow-x:auto;-webkit-overflow-scrolling:touch;
        scrollbar-width:none;gap:6px;padding:2px 0 0;
      }
      .sb-nav::-webkit-scrollbar{display:none}
      .nav-btn{
        width:auto;flex:0 0 auto;white-space:nowrap;
        padding:9px 12px;min-height:38px;font-size:12.5px;border-radius:10px;
      }
      .nav-btn.is-on::before{display:none}
      .sb-foot{
        padding-top:8px;border-top:1px solid rgba(255,255,255,.06);
        flex-direction:row;align-items:center;justify-content:space-between;gap:8px;flex-wrap:nowrap;
      }
      .staff-card{padding:5px 9px;gap:8px;border-radius:999px;min-width:0;flex:0 1 auto}
      .staff-card img{width:24px;height:24px}
      .staff-name{font-size:12px}
      .staff-role{display:none}
      .sb-foot-actions{display:flex;gap:6px;width:auto;flex-shrink:0}
      .sb-mini-btn{padding:7px 10px;min-height:34px;font-size:11.5px;white-space:nowrap}

      .main{padding:14px 12px calc(36px + env(safe-area-inset-bottom, 0px))}
      .ov-hero{padding:16px 16px;border-radius:15px;gap:10px;margin-bottom:14px}
      .ov-hero h1{font-size:19px}
      .ov-hero p{font-size:12px}
      .ov-hero-r{width:100%;gap:7px}
      .hero-pill{padding:5px 10px;font-size:11px}

      .page-head{margin-bottom:14px;padding-bottom:12px;gap:10px}
      .page-head h1{font-size:20px}
      .card{padding:14px 14px;border-radius:14px}
      .sec-h{gap:8px;margin-bottom:11px}
      .sec-h h2{font-size:14px}
      .fleet-search{font-size:16px;min-height:38px;padding:7px 11px}
      button,.btn,.fbtn{min-height:36px}
      .filters{max-width:100%;overflow-x:auto;-webkit-overflow-scrolling:touch;scrollbar-width:none}
      .filters::-webkit-scrollbar{display:none}
      .tscroll table{min-width:520px}
      th,td{padding:8px 9px;font-size:12px}
      .spark-bars{gap:3px;height:38px}
    }
    @media (max-width:560px){
      .grid4{grid-template-columns:repeat(2,1fr);gap:10px;margin-bottom:12px}
      .kpi{padding:13px 13px 12px}
      .kpi-ico{width:24px;height:24px}
      .k{font-size:10px}
      .v{font-size:23px;margin:6px 0 4px}
      .m{font-size:11px}
      .fleet-grid,.fleet-grid.is-compact{grid-template-columns:1fr}
      .sec-h > div{width:100%}
      .sec-h .fleet-search{flex:1 1 130px;width:auto !important}
      .inflight-bar{padding:8px 11px;font-size:12px}
    }
  </style>
</head>
<body>
<?php if (!$authed): ?>
  <div class="login-stage">
    <header class="login-topbar">
      <a class="login-tb-brand" href="/">
        <img src="/assets/art/icon.svg" alt="Vice Custom">
        <span>Vice Custom</span>
      </a>
      <div class="login-tb-right">
        <span class="login-pill">
          <span class="dot <?= $loginOnlineCount > 0 ? 'ok pulse' : 'warn' ?>"></span>
          <?= $loginOnlineCount > 0 ? ($loginOnlineCount . ' PS5 host' . ($loginOnlineCount === 1 ? '' : 's') . ' online') : 'Backup mode' ?>
        </span>
        <a class="login-pill" href="/">← Back to site</a>
      </div>
    </header>
    <div class="login-wrap">
      <div class="login-card">
        <div class="login-logo-wrap">
          <div class="login-logo-ring"><img src="/assets/art/icon.svg" alt="Vice Custom logo"></div>
          <div>
            <div class="login-eyebrow">Staff Panel</div>
            <h1 class="login-brand-name">Vice Custom</h1>
          </div>
        </div>
        <p class="login-desc">Sign in with your Discord account to check live PS5 hosts, save activity, and error logs.</p>
        <div class="login-stats">
          <div class="ls-box">
            <div class="ls-k">PS5 Hosts</div>
            <div class="ls-v"><span class="dot <?= $loginOnlineCount > 0 ? 'ok pulse' : 'warn' ?>"></span><?= $loginOnlineCount ?> online</div>
          </div>
          <div class="ls-box">
            <div class="ls-k">Queue</div>
            <div class="ls-v"><?= $loginQueuedCount ?> / <?= max(6, $loginOnlineCount * 6) ?></div>
          </div>
        </div>
        <?php if ($loginError !== ''): ?><div class="login-err"><?= vc_e($loginError) ?></div><?php endif; ?>
        <?php if ($discordCfg !== null): ?>
          <a class="btn-discord" href="/admin?discord_login=1">
            <svg width="20" height="20" viewBox="0 0 127.14 96.36" fill="currentColor" aria-hidden="true"><path d="M107.7,8.07A105.15,105.15,0,0,0,81.47,0a72.06,72.06,0,0,0-3.36,6.83A97.68,97.68,0,0,0,49,6.83,72.37,72.37,0,0,0,45.64,0,105.89,105.89,0,0,0,19.39,8.09C2.79,32.65-1.71,56.6.54,80.21h0A105.73,105.73,0,0,0,32.71,96.36,77.7,77.7,0,0,0,39.6,85.25a68.42,68.42,0,0,1-10.85-5.18c.91-.66,1.8-1.34,2.66-2a75.57,75.57,0,0,0,64.32,0c.87.71,1.76,1.39,2.66,2a68.68,68.68,0,0,1-10.87,5.19,77,77,0,0,0,6.89,11.1A105.25,105.25,0,0,0,126.6,80.22h0C129.24,52.84,122.09,29.11,107.7,8.07ZM42.45,65.69C36.18,65.69,31,60,31,53s5-12.74,11.43-12.74S54,46,53.89,53,48.84,65.69,42.45,65.69Zm42.24,0C78.41,65.69,73.25,60,73.25,53s5-12.74,11.44-12.74S96.23,46,96.12,53,91.08,65.69,84.69,65.69Z"/></svg>
            Sign in with Discord
          </a>
          <div class="login-note">
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>
            Vice Customs Admins &amp; Mods only
          </div>
        <?php else: ?>
          <div class="login-err">Discord login isn’t set up on the server yet.</div>
        <?php endif; ?>
      </div>
    </div>
  </div>
<?php else: ?>
  <div class="app">
    <aside class="sidebar">
      <div>
        <div class="sb-brand">
          <div class="sb-brand-ring"><img src="/assets/art/icon.svg" alt="Vice Custom logo"></div>
          <div>
            <h2 class="sb-title">Vice Custom</h2>
            <div class="sb-sub">Staff Panel</div>
          </div>
        </div>
        <div class="sb-live" id="live-pill"><span style="display:inline-flex;align-items:center;gap:7px"><span class="dot ok pulse"></span><span>Live</span></span></div>
        <div class="sb-sec">Dashboard</div>
        <nav class="sb-nav" id="sb-nav">
          <button type="button" class="nav-btn is-on" data-tab="fleet">
            <span class="nav-l"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="3" width="20" height="7" rx="2"/><rect x="2" y="14" width="20" height="7" rx="2"/><circle cx="6.5" cy="6.5" r="1"/><circle cx="6.5" cy="17.5" r="1"/></svg>PS5 Hosts</span>
            <span class="nav-count is-ok" id="nav-fleet-cnt">0</span>
          </button>
          <button type="button" class="nav-btn" data-tab="feed">
            <span class="nav-l"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>Activity</span>
            <span class="nav-count" id="nav-feed-cnt">0</span>
          </button>
          <button type="button" class="nav-btn" data-tab="command">
            <span class="nav-l"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 11v2a1 1 0 0 0 1 1h2l4 5V5L6 10H4a1 1 0 0 0-1 1z"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/><path d="M19.07 4.93a10 10 0 0 1 0 14.14"/></svg>Announcement</span>
            <span class="nav-count" id="nav-cmd-cnt">Off</span>
          </button>
          <button type="button" class="nav-btn" data-tab="guard">
            <span class="nav-l"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>Relay Guard</span>
            <span class="nav-count is-ok" id="nav-guard-cnt">0</span>
          </button>
          <button type="button" class="nav-btn" data-tab="diag">
            <span class="nav-l"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 9v4"/><path d="M12 17h.01"/><path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z"/></svg>Logs</span>
            <span class="nav-count is-ok" id="nav-err-cnt">0</span>
          </button>
        </nav>
      </div>

      <div class="sb-foot">
        <?php if (!empty($adminSession['method']) && $adminSession['method'] === 'discord'): ?>
          <div class="staff-card">
            <?php if (!empty($adminSession['avatar'])): ?><img src="<?= vc_e($adminSession['avatar']) ?>" alt=""><?php endif; ?>
            <div style="min-width:0">
              <div class="staff-name"><?= vc_e($adminSession['name']) ?></div>
              <div class="staff-role">Vice Customs Staff</div>
            </div>
          </div>
        <?php endif; ?>
        <div class="sb-foot-actions">
          <a class="sb-mini-btn" href="/worker/vicesave-ps5.elf" download>↓ PS5 ELF</a>
          <form method="post" action="/admin" style="margin:0">
            <input type="hidden" name="action" value="logout">
            <button type="submit" class="sb-mini-btn">Sign out</button>
          </form>
        </div>
      </div>
    </aside>

    <main class="main">
      <!-- ==================== TAB 1: PS5 HOSTS ==================== -->
      <section class="view is-on" id="view-fleet">
        <div class="ov-hero">
          <div class="ov-hero-l">
            <h1>Welcome back<?= !empty($adminSession['name']) ? ', ' . vc_e($adminSession['name']) : '' ?></h1>
            <p id="vcw-summary">Checking connected PS5s…</p>
          </div>
          <div class="ov-hero-r">
            <span class="hero-pill mono" id="updated-at">Connecting…</span>
            <span class="badge b-ok" id="vcw-mode-badge">OPEN HOSTS</span>
            <span class="badge b-warn" id="vcw-ps5-badge">OFFLINE</span>
          </div>
        </div>

        <div class="grid4" id="kpis"></div>

        <div class="inflight-bar" id="vc-inflight">
          <div class="inf-list" id="vc-inflight-list">All quiet — waiting for the next save.</div>
          <span class="mono" style="font-size:11px;color:var(--dim)" id="vc-inflight-count">0 active</span>
        </div>

        <div class="card">
          <div class="sec-h">
            <h2>Connected Consoles</h2>
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
              <input type="search" id="vcw-search" class="fleet-search" placeholder="Search host, IP, version…" autocomplete="off">
              <button type="button" id="vcw-compact-btn" class="btn-ghost" onclick="toggleFleetCompact()">Compact</button>
              <button type="button" class="btn-ghost" onclick="document.getElementById('vcw-cmd-wrap').classList.toggle('is-open')">Send Command</button>
            </div>
          </div>
          <div class="hb-track"><div class="hb-fill is-off" id="vcw-ps5-bar"></div></div>
          <div class="cmd-bar" id="vcw-cmd-wrap">
            <code id="vcw-cmd">cat vicesave-ps5.elf | nc -w 2 &lt;PS5_IP&gt; 9021</code>
            <button type="button" onclick="navigator.clipboard?.writeText(document.getElementById('vcw-cmd').textContent);this.textContent='Copied!';setTimeout(()=>this.textContent='Copy',1400)">Copy</button>
          </div>
          <div class="fleet-scroll"><div class="fleet-grid" id="vcw-nodes"></div></div>
        </div>
      </section>

      <!-- ==================== TAB 2: ACTIVITY ==================== -->
      <section class="view" id="view-feed">
        <div class="page-head">
          <div>
            <h1>Activity</h1>
            <p>Recent keys, decrypts, encrypts, and resigns.</p>
          </div>
          <span class="m" id="vc-jobs-count">—</span>
        </div>

        <div class="card spark-card">
          <div class="spark-top">
            <div class="spark-title">Recent Job Speed <span class="mono" style="color:var(--dim);font-weight:500" id="spark-avg">—</span></div>
            <div class="spark-legend">
              <span><i style="background:#ff4db0"></i>Encrypt</span>
              <span><i style="background:#22d3ee"></i>Decrypt</span>
              <span><i style="background:#fbbf24"></i>Resign</span>
              <span><i style="background:#a78bfa"></i>Keys</span>
              <span><i style="background:#fb7185"></i>Error</span>
            </div>
          </div>
          <div class="spark-bars" id="spark-bars"></div>
        </div>

        <div class="card">
          <div class="sec-h">
            <div class="filters" id="act-filters">
              <button type="button" class="fbtn is-on" data-f="all">All</button>
              <button type="button" class="fbtn" data-f="saves">Saves</button>
              <button type="button" class="fbtn" data-f="keys">Keys</button>
              <button type="button" class="fbtn" data-f="err">Errors</button>
            </div>
            <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">
              <div class="filters" id="wh-bar" title="Posts Time, Op, Result, Speed &amp; Size to Discord (never IPs)">
                <button type="button" class="fbtn" id="wh-toggle">Discord Auto: —</button>
                <button type="button" class="fbtn" id="wh-send-batch">Post to Discord</button>
                <button type="button" class="fbtn" id="wh-test">Test</button>
                <button type="button" class="fbtn" id="wh-set-url">Webhook URL</button>
              </div>
              <span class="m" id="wh-msg" style="font-size:12px"></span>
            </div>
          </div>
          <div class="tscroll">
            <table>
              <thead><tr><th>Time</th><th>Host</th><th>Op</th><th>Result</th><th>Speed</th><th>Size</th><th>Ver</th><th>Discord</th></tr></thead>
              <tbody id="vc-jobs"></tbody>
            </table>
          </div>
        </div>
      </section>

      <!-- ==================== TAB 3: ANNOUNCEMENT ==================== -->
      <section class="view" id="view-command">
        <div class="page-head">
          <div>
            <h1>Announcement</h1>
            <p>Post a live notice to both Vice Custom (in all 12 app languages) and vicecustom.net.</p>
          </div>
          <span class="badge b-dim" id="cmd-live-badge">No Active Notice</span>
        </div>

        <div class="card" style="margin-bottom:14px">
          <div class="sec-h">
            <h2>Live Notice</h2>
            <span class="m" id="g-ann-status" style="font-size:12px">Hidden (blank)</span>
          </div>
          <p style="margin:0 0 12px;font-size:13px;color:var(--muted);line-height:1.5">Type a quick notice in English to show at the top of Vice Custom and on vicecustom.net. Leave it empty to hide it. When you hit Publish, it translates into all 12 app languages automatically. Users can collapse it anytime, and it stays separate from the Minimum App Version alert.</p>
          <div style="display:flex;flex-direction:column;gap:10px">
            <textarea id="g-ann-text" class="fleet-search" rows="3" maxlength="600" style="width:100%;resize:vertical;font-family:inherit;line-height:1.45" placeholder="Write an announcement in English (leave blank to hide)…"></textarea>
            <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">
              <button type="button" class="btn btn-cyan" id="g-ann-save">Publish</button>
              <button type="button" class="btn-s" id="g-ann-clear" style="padding:7px 14px;font-size:12.5px">Clear</button>
              <span class="m" id="g-ann-msg" style="font-size:12px"></span>
            </div>
          </div>
        </div>
      </section>

      <!-- ==================== TAB 4: RELAY GUARD ==================== -->
      <section class="view" id="view-guard">
        <div class="page-head">
          <div>
            <h1>Relay Guard</h1>
            <p>Ed25519 session tickets, minimum version gate, per-device (CPU/GPU HWID) limits, and instant hardware bans.</p>
          </div>
          <span class="badge b-ok" id="guard-worker-badge">WORKER KEYS</span>
        </div>

        <div class="grid4" id="guard-kpis"></div>

        <div class="card" style="margin-bottom:14px">
          <div class="sec-h">
            <h2>Queue Protection Policy</h2>
            <span class="m" id="guard-msg" style="font-size:12px"></span>
          </div>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;align-items:end">
            <label style="display:flex;flex-direction:column;gap:5px;font-size:12px;color:var(--muted)">
              <span>Minimum App Version</span>
              <input type="text" id="g-min-ver" class="fleet-search" style="width:100%" placeholder="e.g. 2.0.23 (blank = any)">
            </label>
            <label style="display:flex;flex-direction:column;gap:5px;font-size:12px;color:var(--muted)">
              <span>Max Active Saves / Device (0 = Unlimited)</span>
              <input type="number" id="g-max-ip" class="fleet-search" style="width:100%" min="0" max="10" value="0">
            </label>
            <label style="display:flex;flex-direction:column;gap:5px;font-size:12px;color:var(--muted)">
              <span>Hourly Save Limit / Device (0 = Unlimited)</span>
              <input type="number" id="g-hr-lim" class="fleet-search" style="width:100%" min="0" max="500" value="0">
            </label>
            <label style="display:flex;align-items:center;gap:8px;font-size:13px;color:var(--text);padding:8px 10px;border:1px solid var(--border);border-radius:10px;cursor:pointer">
              <input type="checkbox" id="g-req-ticket">
              <span>Require Signed Session Ticket</span>
            </label>
            <button type="button" class="btn btn-cyan" id="g-save-btn">Save Policy</button>
          </div>
        </div>

        <div class="ov-split">
          <div class="card">
            <div class="sec-h">
              <h2>Known Devices &amp; Clients <span class="m" id="guard-ips-cnt" style="font-size:12px;font-weight:500"></span></h2>
              <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
                <input type="search" id="g-ip-filter" class="fleet-search" style="width:140px" placeholder="Filter HWID / ver…">
                <input type="text" id="g-ban-ip-in" class="fleet-search" style="width:150px" placeholder="Ban Hardware ID…">
                <button type="button" class="btn-danger" id="g-ban-ip-btn" style="padding:6px 10px;font-size:12px">HWID Ban</button>
              </div>
            </div>
            <div class="tscroll is-short" style="max-height:360px">
              <table style="table-layout:fixed">
                <thead><tr><th style="width:34%">Hardware ID / Client</th><th style="width:14%">Hits</th><th style="width:15%">Mode</th><th style="width:12%">Ver</th><th style="width:25%;text-align:right">Action</th></tr></thead>
                <tbody id="guard-ips"></tbody>
              </table>
            </div>
            <div id="guard-pager" style="display:none;margin-top:10px;align-items:center;justify-content:space-between;gap:8px">
              <button type="button" class="btn-ghost" id="g-prev-btn" style="font-size:12px;padding:4px 12px">← Prev</button>
              <span class="m mono" id="g-page-info" style="font-size:12px">Page 1 / 1</span>
              <button type="button" class="btn-ghost" id="g-next-btn" style="font-size:12px;padding:4px 12px">Next →</button>
            </div>
          </div>

          <div class="card">
            <div class="sec-h">
              <h2>Recent Blocked Attempts</h2>
              <span class="m" id="guard-banned-cnt">0 banned</span>
            </div>
            <div class="tscroll is-short" style="max-height:360px">
              <table style="table-layout:fixed">
                <thead><tr><th style="width:20%">Time</th><th style="width:36%">HWID / IP</th><th style="width:16%">Ver</th><th style="width:28%">Reason</th></tr></thead>
                <tbody id="guard-blocked"></tbody>
              </table>
            </div>
          </div>
        </div>
      </section>

      <!-- ==================== TAB 5: LOGS ==================== -->
      <section class="view" id="view-diag">
        <div class="page-head">
          <div>
            <h1>Error Logs</h1>
            <p>Relay errors, PS5 worker download, and log reset.</p>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap">
            <a class="btn btn-cyan" href="/worker/vicesave-ps5.elf" download>↓ Download vicesave-ps5.elf</a>
            <form method="post" action="/admin" style="margin:0" onsubmit="return confirm('Clear all activity and error logs?')">
              <input type="hidden" name="action" value="clear_logs">
              <button type="submit" class="btn-danger">Clear Logs</button>
            </form>
          </div>
        </div>

        <div class="card">
          <div class="sec-h">
            <h2>Recent Errors</h2>
            <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">
              <button type="button" class="btn-s" id="btn-copy-errs" onclick="copyErrLogs()" style="display:none;padding:5px 11px;font-size:11.5px">Copy Text</button>
              <span class="m" id="diag-updated">—</span>
            </div>
          </div>
          <div id="err-area"></div>
        </div>
      </section>
    </main>
  </div>

  <script>
    const STATE = Object.assign(
      {relay:null, vc_workers:{ps5_online:false,ps4_online:false,queued:0,open_mode:true,jobs:[]}, server_now:Date.now()/1000},
      <?= json_encode($snap, JSON_UNESCAPED_SLASHES) ?>
    );
    let clockSkewMs = (STATE.server_now * 1000) - Date.now();
    let lastRecentKey = '';
    let lastKpiSig = '', lastInfSig = '', lastVcSig = '', lastErrSig = '', lastNodesLayoutSig = '', lastOvNodesSig = '', lastLiveBadgeSig = '', lastGuardSig = '';
    let guardFormInit = false, guardPage = 1, guardIpQuery = '';
    const GUARD_PAGE_SIZE = 15;
    const shortIp = ip => {
      const s = String(ip || '');
      if (s.length <= 18) return s;
      return s.slice(0, 10) + '…' + s.slice(-6);
    };
    const shortHwid = hw => {
      const s = String(hw || '');
      return s.length === 32 ? ('hw_' + s.slice(0, 6) + '…' + s.slice(-4)) : s;
    };
    window.copyGuardIp = (el, ip) => {
      navigator.clipboard?.writeText(ip);
      const prev = el.textContent;
      el.textContent = 'Copied!';
      setTimeout(() => { el.textContent = prev; }, 900);
    };
    const VALID_TABS = ['fleet', 'feed', 'command', 'guard', 'diag'];
    function getSavedTab() {
      const h = (window.location.hash || '').replace(/^#/, '').trim().toLowerCase();
      if (VALID_TABS.includes(h)) return h;
      try {
        const s = sessionStorage.getItem('vc_admin_tab') || localStorage.getItem('vc_admin_tab') || '';
        if (VALID_TABS.includes(s)) return s;
      } catch {}
      return 'fleet';
    }
    let sseConnected = false, actFilter = 'all', currentTab = getSavedTab();
    let fleetCompactManual = null, fleetQuery = '';

    function switchTab(tab, updateHash = true) {
      if (!VALID_TABS.includes(tab)) tab = 'fleet';
      currentTab = tab;
      document.querySelectorAll('#sb-nav .nav-btn').forEach(b => b.classList.toggle('is-on', b.dataset.tab === tab));
      document.querySelectorAll('.view').forEach(v => v.classList.toggle('is-on', v.id === 'view-' + tab));
      try {
        sessionStorage.setItem('vc_admin_tab', tab);
        localStorage.setItem('vc_admin_tab', tab);
      } catch {}
      if (updateHash && window.location.hash !== '#' + tab) {
        try { history.replaceState(null, '', '#' + tab); } catch {}
      }
    }
    switchTab(currentTab, false);
    window.addEventListener('hashchange', () => {
      const h = (window.location.hash || '').replace(/^#/, '').trim().toLowerCase();
      if (VALID_TABS.includes(h) && h !== currentTab) switchTab(h, false);
    });
    document.getElementById('sb-nav')?.addEventListener('click', (ev) => {
      const btn = ev.target.closest?.('.nav-btn');
      if (btn && btn.dataset.tab) switchTab(btn.dataset.tab);
    });

    function toggleFleetCompact() {
      const el = document.getElementById('vcw-nodes');
      fleetCompactManual = !(el ? el.classList.contains('is-compact') : false);
      lastNodesLayoutSig = '';
      renderLive();
    }
    document.getElementById('vcw-search')?.addEventListener('input', (ev) => {
      fleetQuery = (ev.target.value || '').trim().toLowerCase();
      lastNodesLayoutSig = '';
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
    const fmtUp = s => s >= 3600 ? Math.floor(s/3600) + 'h ' + Math.floor((s%3600)/60) + 'm' : s >= 60 ? Math.floor(s/60) + 'm ' + (s%60) + 's' : s + 's';
    const statusBadge = st => {
      const s = String(st || '').toLowerCase();
      const cls = s === 'done' || s === 'ok' ? 'b-ok' : (s === 'pending' || s === 'running' || s === 'queued' || s === 'claimed') ? 'b-warn' : 'b-bad';
      return `<span class="badge ${cls}">${esc(s || '—')}</span>`;
    };
    const opBadge = op => {
      const s = String(op || '').toLowerCase();
      const cls = s === 'encrypt' ? 'b-enc' : s === 'decrypt' ? 'b-dec' : s === 'resign' ? 'b-res' : s === 'keys' ? 'b-key' : 'b-op';
      return `<span class="badge ${cls}">${esc(s || '—')}</span>`;
    };

    function fleetCardHtml(n) {
      const freshPct = Math.max(12, Math.min(100, Math.round(100 * (1 - Math.min(30, Number(n.age || 0)) / 30))));
      return `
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
            <div class="fn-stat"><span class="fn-lbl">Ping</span><span class="fn-val" data-k="age" style="color:var(--ok)">${n.age}s ago</span></div>
            <div class="fn-stat"><span class="fn-lbl">Uptime</span><span class="fn-val" data-k="up">${esc(fmtUp(n.uptime || 0))}</span></div>
            <div class="fn-stat"><span class="fn-lbl">Polls</span><span class="fn-val" data-k="polls">${Number(n.polls || 1).toLocaleString()}</span></div>
          </div>
          <div class="fn-bar"><i data-k="bar" style="width:${freshPct}%"></i></div>
        </div>`;
    }

    function patchFleetCounters(container, nodes) {
      for (const n of nodes) {
        const card = container.querySelector(`.fleet-node[data-nid="${CSS.escape(n.id)}"]`);
        if (!card) continue;
        const aEl = card.querySelector('[data-k="age"]');
        const uEl = card.querySelector('[data-k="up"]');
        const pEl = card.querySelector('[data-k="polls"]');
        const bEl = card.querySelector('[data-k="bar"]');
        const aTxt = `${n.age}s ago`, uTxt = fmtUp(n.uptime || 0), pTxt = Number(n.polls || 1).toLocaleString();
        const freshPct = Math.max(12, Math.min(100, Math.round(100 * (1 - Math.min(30, Number(n.age || 0)) / 30)))) + '%';
        if (aEl && aEl.textContent !== aTxt) aEl.textContent = aTxt;
        if (uEl && uEl.textContent !== uTxt) uEl.textContent = uTxt;
        if (pEl && pEl.textContent !== pTxt) pEl.textContent = pTxt;
        if (bEl && bEl.style.width !== freshPct) bEl.style.width = freshPct;
      }
    }

    function renderLive() {
      const r = STATE.relay;
      if (!r) return;
      const c = r.counts || {};
      const activeKeys = r.active_keys ?? 0;
      const okSum = (c.keys_ok||0) + (c.decrypt_ok||0) + (c.encrypt_ok||0) + (c.resign_ok||0);
      const saveErrSum = (c.decrypt_err||0) + (c.encrypt_err||0) + (c.resign_err||0);
      const errSum = (c.keys_err||0) + saveErrSum;
      const vcw = STATE.vc_workers || {};
      const allNodes = vcw.ps5_nodes || [];
      const ps5Cnt = Number(vcw.ps5_count || allNodes.length || 0);
      const capTotal = Math.max(6, ps5Cnt * 6);
      const qCount = Number(vcw.queued || 0);
      const qPct = Math.min(100, Math.round((qCount / capTotal) * 100));
      const saveTotal = (c.decrypt_ok||0)+(c.encrypt_ok||0)+(c.resign_ok||0);
      const totOps = okSum + errSum;
      const rateNum = totOps > 0 ? (okSum / totOps) * 100 : 100;
      const ratePct = totOps > 0 ? rateNum.toFixed(1) + '%' : '100%';

      // Sidebar badges
      const nf = document.getElementById('nav-fleet-cnt');
      if (nf) { nf.textContent = String(ps5Cnt); nf.className = 'nav-count ' + (ps5Cnt > 0 ? 'is-ok' : ''); }
      const nfd = document.getElementById('nav-feed-cnt');
      if (nfd) nfd.textContent = String((r.recent || []).length);
      const errs = r.errors || [];
      const ne = document.getElementById('nav-err-cnt');
      if (ne) { ne.textContent = String(errs.length); ne.className = 'nav-count ' + (errs.length > 0 ? 'is-bad' : 'is-ok'); }

      // KPIs
      const kpiSig = `${activeKeys}|${qCount}|${capTotal}|${c.keys_ok}|${c.keys_err}|${c.decrypt_ok}|${c.encrypt_ok}|${c.resign_ok}|${saveErrSum}`;
      if (kpiSig !== lastKpiSig) {
        lastKpiSig = kpiSig;
        document.getElementById('kpis').innerHTML = `
          <div class="card kpi k-ok">
            <div class="kpi-head"><span class="k">Success Rate</span><span class="kpi-ico"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg></span></div>
            <div class="v ${errSum===0?'is-ok':'is-cyan'}">${esc(ratePct)}</div>
            <div class="m">${okSum.toLocaleString()} ok · ${errSum} failed</div>
            <div class="kpi-bar"><i style="width:${rateNum.toFixed(1)}%"></i></div>
          </div>
          <div class="card kpi k-pink">
            <div class="kpi-head"><span class="k">Saves</span><span class="kpi-ico"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"/><polyline points="17 21 17 13 7 13 7 21"/></svg></span></div>
            <div class="v is-ok">${saveTotal.toLocaleString()}</div>
            <div class="mini-chips">
              <span class="mchip c-d">D:${c.decrypt_ok||0}</span>
              <span class="mchip c-e">E:${c.encrypt_ok||0}</span>
              <span class="mchip c-r">R:${c.resign_ok||0}</span>
            </div>
          </div>
          <div class="card kpi k-cyan">
            <div class="kpi-head"><span class="k">Transfer Keys</span><span class="kpi-ico"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="m21 2-2 2m-7.61 7.61a5.5 5.5 0 1 1-7.778 7.778 5.5 5.5 0 0 1 7.777-7.777zm0 0L15.5 7.5m0 0 3 3L22 7l-3-3m-3.5 3.5L19 4"/></svg></span></div>
            <div class="v is-cyan">${(c.keys_ok||0).toLocaleString()}</div>
            <div class="m">${activeKeys} running · ${c.keys_err || 0} failed</div>
          </div>
          <div class="card kpi k-amber">
            <div class="kpi-head"><span class="k">Queue</span><span class="kpi-ico"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><line x1="8" y1="6" x2="21" y2="6"/><line x1="8" y1="12" x2="21" y2="12"/><line x1="8" y1="18" x2="21" y2="18"/><line x1="3" y1="6" x2="3.01" y2="6"/><line x1="3" y1="12" x2="3.01" y2="12"/><line x1="3" y1="18" x2="3.01" y2="18"/></svg></span></div>
            <div class="v is-pink">${qCount} <span style="font-size:15px;font-weight:700;color:var(--muted)">/ ${capTotal}</span></div>
            <div class="m">${qCount ? 'Running on PS5 hosts' : 'Ready for saves'}</div>
            <div class="kpi-bar"><i style="width:${qPct}%"></i></div>
          </div>`;
      }

      // Fixed-height In-Flight bar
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
          infList.innerHTML = activeJobs.length
            ? activeJobs.map(j => `<div class="inf-pill">${opBadge(j.operation)}<span class="mono" style="color:var(--muted)">#${esc(j.id)}</span>${statusBadge(j.status)}</div>`).join('')
            : 'All quiet — waiting for the next save.';
        }
      }

      // Fleet status + Overview preview + Full Fleet view (zero DOM rebuild on counter ticks)
      const ps5Txt = vcw.ps5_online
        ? `${ps5Cnt} PS5 host${ps5Cnt === 1 ? '' : 's'} online · last ping ${vcw.ps5_age ?? 0}s ago · ${qCount} of ${capTotal} queue slots in use`
        : 'No PS5 hosts online right now — GarlicSaves is covering saves until one connects.';
      const vcwSum = document.getElementById('vcw-summary');
      if (vcwSum && vcwSum.textContent !== ps5Txt) vcwSum.textContent = ps5Txt;
      const ovDot = document.getElementById('ov-dot');
      if (ovDot) ovDot.className = 'dot ' + (vcw.ps5_online ? 'ok pulse' : 'warn');
      const ovHostPill = document.getElementById('ov-host-pill');
      if (ovHostPill) {
        const hpHtml = `<span class="dot ${vcw.ps5_online ? 'ok pulse' : 'warn'}"></span>${vcw.ps5_online ? `${ps5Cnt} PS5 host${ps5Cnt === 1 ? '' : 's'} online` : 'GarlicSaves backup'}`;
        if (ovHostPill.dataset.sig !== hpHtml) { ovHostPill.dataset.sig = hpHtml; ovHostPill.innerHTML = hpHtml; }
      }
      const ps5Badge = document.getElementById('vcw-ps5-badge');
      if (ps5Badge) {
        ps5Badge.className = 'badge ' + (vcw.ps5_online ? 'b-ok' : 'b-warn');
        ps5Badge.textContent = vcw.ps5_online ? `${ps5Cnt} PS5 ONLINE` : 'OFFLINE';
      }
      const modeBadge = document.getElementById('vcw-mode-badge');
      if (modeBadge) {
        modeBadge.className = 'badge ' + (vcw.open_mode ? 'b-ok' : 'b-live');
        modeBadge.textContent = vcw.open_mode ? 'OPEN HOSTS' : 'KEY ONLY';
      }
      const hbPct = vcw.ps5_online && vcw.ps5_age != null ? Math.max(10, Math.round(100 * (1 - vcw.ps5_age / 90))) : 0;
      for (const bid of ['vcw-ps5-bar', 'ov-hb-bar']) {
        const b = document.getElementById(bid);
        if (b) { b.style.width = hbPct + '%'; b.classList.toggle('is-off', !vcw.ps5_online); }
      }

      const ovFleet = document.getElementById('ov-fleet-preview');
      if (ovFleet) {
        const top4 = allNodes.slice(0, 4);
        const ovSig = top4.map(n => `${n.id}:${n.ip}:${n.version||''}`).join(',');
        if (ovSig !== lastOvNodesSig) {
          lastOvNodesSig = ovSig;
          ovFleet.innerHTML = top4.length ? top4.map(fleetCardHtml).join('')
            : `<div class="fleet-empty">No PS5 hosts online right now.</div>`;
        } else {
          patchFleetCounters(ovFleet, top4);
        }
      }

      const nodesEl = document.getElementById('vcw-nodes');
      if (nodesEl) {
        const useCompact = fleetCompactManual !== null ? fleetCompactManual : (allNodes.length > 6);
        nodesEl.classList.toggle('is-compact', useCompact);
        const cBtn = document.getElementById('vcw-compact-btn');
        if (cBtn) cBtn.textContent = useCompact ? 'Cards' : 'Compact';
        const nodes = fleetQuery
          ? allNodes.filter(n => `${n.id} ${n.ip} ${n.version || ''}`.toLowerCase().includes(fleetQuery))
          : allNodes;
        const layoutSig = `${useCompact?'c':'f'}|${fleetQuery}|` + nodes.map(n => `${n.id}:${n.ip}:${n.version||''}`).join(',');
        if (layoutSig !== lastNodesLayoutSig) {
          lastNodesLayoutSig = layoutSig;
          nodesEl.innerHTML = nodes.length ? nodes.map(fleetCardHtml).join('')
            : `<div class="fleet-empty">${fleetQuery ? 'No PS5 hosts match that search.' : 'No PS5 hosts online right now. GarlicSaves is covering saves until one connects.'}</div>`;
        } else {
          patchFleetCounters(nodesEl, nodes);
        }
      }

      // Recent Activity (Overview 8-row preview + Full Feed)
      const vjAll = r.recent || [];
      const vj = vjAll.filter(j => actFilter === 'all' ? true
        : actFilter === 'keys' ? j.op === 'keys'
        : actFilter === 'saves' ? j.op !== 'keys'
        : !j.ok);
      const topKey = vjAll.length ? `${vjAll[0].ts}:${vjAll[0].op}:${vjAll[0].ms}:${vjAll[0].pool}` : '';
      const vcSig = `${actFilter}|${vj.length}|${okSum}|${errSum}|${topKey}`;
      if (vcSig !== lastVcSig) {
        const isNew = lastRecentKey !== '' && topKey !== '' && topKey !== lastRecentKey;
        lastRecentKey = topKey;
        lastVcSig = vcSig;
        document.getElementById('vc-jobs-count').textContent = `${vj.length} shown`;
        document.getElementById('vc-jobs').innerHTML = vj.length ? vj.map((j, idx) =>
          `<tr class="${isNew && idx === 0 ? 'is-new' : ''}"><td>${esc(fmtTime(j.ts))}</td><td class="mono">${esc(j.pool || '—')}</td><td>${opBadge(j.op)}</td><td>${j.ok ? statusBadge('ok') : `<span class="badge b-bad">${esc(j.status)} ${esc(j.code)}</span>`}</td><td class="mono">${esc(fmtMs(j.ms))}</td><td class="mono">${esc(fmtSize(j.bytes))}</td><td class="mono">${esc(j.ver || '—')}</td><td><button type="button" class="fbtn wh-row-btn" data-ts="${j.ts||0}" data-op="${esc(j.op||'')}" data-ok="${j.ok?1:0}" data-status="${j.status||200}" data-code="${esc(j.code||'')}" data-ms="${j.ms||0}" data-bytes="${j.bytes||0}">Send</button></td></tr>`
        ).join('') : `<tr><td colspan="8" class="m">No matching relay activity recorded.</td></tr>`;

        const ovRec = document.getElementById('ov-recent');
        if (ovRec) {
          const slice = vjAll.slice(0, 8);
          ovRec.innerHTML = slice.length ? slice.map((j, idx) =>
            `<tr class="${isNew && idx === 0 ? 'is-new' : ''}"><td>${esc(fmtTime(j.ts))}</td><td>${opBadge(j.op)}</td><td>${j.ok ? statusBadge('ok') : `<span class="badge b-bad">${esc(j.status)}</span>`}</td><td class="mono">${esc(fmtMs(j.ms))}</td><td class="mono">${esc(fmtSize(j.bytes))}</td><td class="mono">${esc(j.ver || '—')}</td></tr>`
          ).join('') : `<tr><td colspan="6" class="m">No relay activity yet.</td></tr>`;
        }

        // 24-job live speed sparkbar
        const spEl = document.getElementById('spark-bars');
        const spAvg = document.getElementById('spark-avg');
        if (spEl) {
          const last24 = vjAll.slice(0, 24).reverse();
          const maxMs = Math.max(1000, ...last24.map(j => Number(j.ms || 0)));
          const pads = Array(Math.max(0, 24 - last24.length)).fill(null);
          const bars = [...pads, ...last24];
          spEl.innerHTML = bars.map(j => {
            if (!j) return `<div class="sp-bar"><div class="sp-fill" style="height:12%"></div></div>`;
            const pct = Math.max(16, Math.min(100, Math.round((Number(j.ms || 0) / maxMs) * 100)));
            const op = String(j.op || '').toLowerCase();
            const cls = !j.ok ? 'c-err' : op === 'encrypt' ? 'c-enc' : op === 'decrypt' ? 'c-dec' : op === 'resign' ? 'c-res' : 'c-key';
            const tip = `${op.toUpperCase()} · ${fmtMs(j.ms)} · ${fmtSize(j.bytes)} · ${fmtTime(j.ts)}`;
            return `<div class="sp-bar" data-tip="${esc(tip)}"><div class="sp-fill ${cls}" style="height:${pct}%"></div></div>`;
          }).join('');
          if (spAvg) {
            const savesOnly = last24.filter(j => j.op !== 'keys' && j.ok && j.ms > 0);
            const avgSave = savesOnly.length ? savesOnly.reduce((a, b) => a + Number(b.ms || 0), 0) / savesOnly.length : 0;
            spAvg.textContent = avgSave ? `avg save ${fmtMs(avgSave)}` : (last24.length ? `${last24.length} recent` : '—');
          }
        }
      }
      renderWebhookBar();

      const errSig = errs.join('\n');
      if (errSig !== lastErrSig) {
        lastErrSig = errSig;
        document.getElementById('err-area').innerHTML = errs.length
          ? `<div class="errbox">${esc(errSig)}</div>`
          : `<span class="badge b-ok">No errors logged</span>`;
        const cbtn = document.getElementById('btn-copy-errs');
        if (cbtn) cbtn.style.display = errs.length ? 'inline-flex' : 'none';
      }
      const tsTxt = (sseConnected ? 'Live · ' : 'Updated · ') + fmtTime(STATE.generated_at);
      document.getElementById('updated-at').textContent = tsTxt;
      const du = document.getElementById('diag-updated');
      if (du) du.textContent = tsTxt;
    }

    function copyErrLogs() {
      if (!lastErrSig) return;
      const btn = document.getElementById('btn-copy-errs');
      const done = () => {
        if (!btn) return;
        const prev = btn.textContent;
        btn.textContent = 'Copied!';
        setTimeout(() => { btn.textContent = prev; }, 1600);
      };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(lastErrSig).then(done).catch(() => {
          const ta = document.createElement('textarea');
          ta.value = lastErrSig; document.body.appendChild(ta); ta.select();
          try { document.execCommand('copy'); done(); } catch(_) {}
          document.body.removeChild(ta);
        });
      } else {
        const ta = document.createElement('textarea');
        ta.value = lastErrSig; document.body.appendChild(ta); ta.select();
        try { document.execCommand('copy'); done(); } catch(_) {}
        document.body.removeChild(ta);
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
      const res = await fetch('/admin', {method: 'POST', body: new URLSearchParams(params), cache: 'no-store'});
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
      const btn = ev.currentTarget; btn.disabled = true;
      try {
        const d = await postAdmin({action: 'webhook_send_batch', filter: actFilter});
        setWhMsg(d.ok ? `Sent ${d.count ?? 0} rows to Discord` : (d.error || d.reason || 'Send failed'), !!d.ok);
      } catch { setWhMsg('Send failed', false); }
      finally { renderWebhookBar(); }
    });
    document.getElementById('wh-test')?.addEventListener('click', async (ev) => {
      const btn = ev.currentTarget; btn.disabled = true;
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
      btn.disabled = true; const orig = btn.textContent; btn.textContent = '…';
      try {
        const d = await postAdmin({
          action: 'webhook_send_row', ts: btn.dataset.ts || '0', op: btn.dataset.op || '',
          ok: btn.dataset.ok || '0', status: btn.dataset.status || '200', code: btn.dataset.code || '',
          ms: btn.dataset.ms || '0', bytes: btn.dataset.bytes || '0',
        });
        btn.textContent = d.ok ? 'Sent!' : 'Err';
        setWhMsg(d.ok ? 'Row sent to Discord' : (d.error || d.reason || 'Send failed'), !!d.ok);
      } catch { btn.textContent = 'Err'; setWhMsg('Send failed', false); }
      finally { setTimeout(() => { btn.textContent = orig; btn.disabled = false; }, 1600); }
    });

    function applyFast(d) {
      if (!d || !d.relay) return;
      STATE.relay = d.relay;
      if (d.vc_workers) STATE.vc_workers = d.vc_workers;
      if (d.webhook) STATE.webhook = d.webhook;
      if (d.guard) STATE.guard = d.guard;
      STATE.generated_at = d.generated_at || Math.floor(Date.now() / 1000);
      if (d.server_now) clockSkewMs = (d.server_now * 1000) - Date.now();
      renderLive();
      renderGuard();
    }

    function renderGuard() {
      const g = STATE.guard;
      if (!g) return;
      const t = g.totals || {ticket:0, legacy:0, blocked:0};
      const cfg = g.cfg || {};
      const bannedHw = Array.isArray(cfg.banned_hwids) ? cfg.banned_hwids : [];
      const bannedIp = Array.isArray(cfg.banned_ips) ? cfg.banned_ips : [];
      const totalBanned = bannedHw.length + bannedIp.length;
      const ng = document.getElementById('nav-guard-cnt');
      if (ng) { ng.textContent = String(t.blocked || 0); ng.className = 'nav-count ' + ((t.blocked || 0) > 0 ? 'is-bad' : 'is-ok'); }
      const wb = document.getElementById('guard-worker-badge');
      if (wb) {
        wb.className = 'badge ' + (g.worker_keys_locked ? 'b-ok' : 'b-warn');
        wb.textContent = g.worker_keys_locked ? 'WORKER KEYS LOCKED' : 'WORKER OPEN MODE';
      }
      if (!guardFormInit) {
        guardFormInit = true;
        const mv = document.getElementById('g-min-ver'); if (mv) mv.value = cfg.min_version || '';
        const mx = document.getElementById('g-max-ip'); if (mx) mx.value = String(cfg.max_active_per_ip ?? 0);
        const hr = document.getElementById('g-hr-lim'); if (hr) hr.value = String(cfg.hourly_save_limit ?? 0);
        const rt = document.getElementById('g-req-ticket'); if (rt) rt.checked = !!cfg.require_ticket;
        const an = document.getElementById('g-ann-text'); if (an) an.value = cfg.announcement || '';
      }
      const annSt = document.getElementById('g-ann-status');
      const cmdCnt = document.getElementById('nav-cmd-cnt');
      const cmdBadge = document.getElementById('cmd-live-badge');
      const hasAnn = !!(cfg.announcement && cfg.announcement.trim());
      const trCnt = cfg.announcement_i18n ? Object.keys(cfg.announcement_i18n).length : 0;
      if (annSt) {
        annSt.textContent = hasAnn ? `Live · ${trCnt}/12 languages` : 'Hidden (blank)';
        annSt.style.color = hasAnn ? 'var(--green)' : 'var(--muted)';
      }
      if (cmdCnt) {
        cmdCnt.textContent = hasAnn ? 'Live' : 'Off';
        cmdCnt.className = 'nav-count' + (hasAnn ? ' is-ok' : '');
      }
      if (cmdBadge) {
        cmdBadge.textContent = hasAnn ? 'Announcement Live' : 'No Active Notice';
        cmdBadge.className = 'badge ' + (hasAnn ? 'b-ok' : 'b-dim');
      }
      const allRows = g.clients || g.top_ips || [];
      const sig = JSON.stringify([t, totalBanned, cfg.min_version, cfg.require_ticket, allRows.length, allRows[0]?.last || 0, (g.recent_blocked||[])[0]?.ts || 0, guardPage, guardIpQuery]);
      if (sig === lastGuardSig) return;
      lastGuardSig = sig;
      const gk = document.getElementById('guard-kpis');
      if (gk) {
        gk.innerHTML = `
          <div class="card kpi k-ok"><div class="kpi-head"><span class="k">Signed Sessions</span></div><div class="v is-ok">${(t.ticket||0).toLocaleString()}</div><div class="m">Ed25519 + HWID + nonce</div></div>
          <div class="card kpi k-cyan"><div class="kpi-head"><span class="k">Known Devices</span></div><div class="v is-cyan">${allRows.length.toLocaleString()}</div><div class="m">${(g.cloud?.backups||0)} cloud backups (${fmtSize(g.cloud?.bytes||0)})</div></div>
          <div class="card kpi k-pink"><div class="kpi-head"><span class="k">Blocked Attempts</span></div><div class="v ${(t.blocked||0)>0?'is-pink':'is-ok'}">${(t.blocked||0).toLocaleString()}</div><div class="m">HWID bans, replays &amp; bad keys</div></div>
          <div class="card kpi k-amber"><div class="kpi-head"><span class="k">Hardware Bans</span></div><div class="v">${bannedHw.length}</div><div class="m">${bannedIp.length ? `${bannedIp.length} IP ban${bannedIp.length===1?'':'s'} · ` : ''}${cfg.min_version ? 'Min v' + esc(cfg.min_version) : 'Persistent'}</div></div>`;
      }
      const bc = document.getElementById('guard-banned-cnt');
      if (bc) bc.textContent = `${bannedHw.length} hardware banned`;
      const ipsBody = document.getElementById('guard-ips');
      if (ipsBody) {
        const ic = document.getElementById('guard-ips-cnt');
        if (ic) ic.textContent = allRows.length ? `(${allRows.length} total)` : '';
        const filtered = guardIpQuery
          ? allRows.filter(r => `${r.hwid || ''} ${r.ip || ''} ${r.ver || ''} ${r.mode || ''}`.toLowerCase().includes(guardIpQuery))
          : allRows;
        const totalPages = Math.max(1, Math.ceil(filtered.length / GUARD_PAGE_SIZE));
        if (guardPage > totalPages) guardPage = totalPages;
        if (guardPage < 1) guardPage = 1;
        const start = (guardPage - 1) * GUARD_PAGE_SIZE;
        const rows = filtered.slice(start, start + GUARD_PAGE_SIZE);
        const pager = document.getElementById('guard-pager');
        const pInfo = document.getElementById('g-page-info');
        const prevBtn = document.getElementById('g-prev-btn');
        const nextBtn = document.getElementById('g-next-btn');
        if (pager) {
          pager.style.display = filtered.length > GUARD_PAGE_SIZE ? 'flex' : 'none';
          if (pInfo) pInfo.textContent = `Page ${guardPage} / ${totalPages} (${filtered.length})`;
          if (prevBtn) prevBtn.disabled = guardPage <= 1;
          if (nextBtn) nextBtn.disabled = guardPage >= totalPages;
        }
        ipsBody.innerHTML = rows.length ? rows.map(r => {
          const hasHw = !!(r.hwid && r.hwid.length === 32);
          const idLabel = hasHw ? shortHwid(r.hwid) : shortIp(r.ip);
          const copyVal = hasHw ? r.hwid : r.ip;
          const hoverTxt = hasHw ? `HWID: ${r.hwid} | IP: ${r.ip} (click to copy)` : `IP: ${r.ip} (legacy client — click to copy)`;
          const btnHtml = hasHw
            ? `<button type="button" class="fbtn" style="padding:3px 8px;font-size:11px" onclick="guardToggleHwid('${esc(r.hwid)}', ${r.banned ? 'false' : 'true'})">${r.banned ? 'Unban HWID' : 'Hardware Ban'}</button>`
            : `<span class="badge b-live" style="font-size:10px">No HWID</span>`;
          return `<tr>
            <td class="mono" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;cursor:pointer" title="${esc(hoverTxt)}" onclick="copyGuardIp(this,'${esc(copyVal)}')">${esc(idLabel)}</td>
            <td class="mono">${r.hits}${r.blocked ? ` <span style="color:#fb7185;font-size:11px">(${r.blocked} blk)</span>` : ''}</td>
            <td><span class="badge ${r.mode==='ticket'?'b-ok':'b-live'}">${esc(r.mode || '—')}</span></td>
            <td class="mono">${esc(r.ver || '—')}</td>
            <td style="text-align:right">${btnHtml}</td>
          </tr>`;
        }).join('') : `<tr><td colspan="5" style="text-align:center;color:var(--dim);padding:18px">${guardIpQuery ? 'No matching devices.' : 'No relay traffic recorded yet.'}</td></tr>`;
      }
      const blkBody = document.getElementById('guard-blocked');
      if (blkBody) {
        const bl = (g.recent_blocked || []).slice(0, 15);
        blkBody.innerHTML = bl.length ? bl.map(b => {
          const hasHw = !!(b.hwid && b.hwid.length === 32);
          const idLbl = hasHw ? shortHwid(b.hwid) : shortIp(b.ip);
          const cpVal = hasHw ? b.hwid : b.ip;
          return `<tr>
            <td class="mono">${esc(fmtTime(b.ts))}</td>
            <td class="mono" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;cursor:pointer" title="${esc(hasHw ? ('HWID: ' + b.hwid + ' | IP: ' + b.ip) : b.ip)}" onclick="copyGuardIp(this,'${esc(cpVal)}')">${esc(idLbl)}</td>
            <td class="mono">${esc(b.ver || '—')}</td>
            <td><span class="badge b-bad">${esc(b.reason || 'blocked')}</span></td>
          </tr>`;
        }).join('') : '<tr><td colspan="4" style="text-align:center;color:var(--dim);padding:18px">No blocked requests.</td></tr>';
      }
    }

    async function guardPost(params) {
      const msg = document.getElementById('guard-msg');
      try {
        const res = await fetch('/admin', {
          method: 'POST',
          headers: {'Content-Type': 'application/x-www-form-urlencoded'},
          body: new URLSearchParams(params),
        });
        const j = await res.json();
        if (!res.ok || !j.ok) {
          if (msg) msg.textContent = j.error || 'Error saving policy';
          return;
        }
        if (j.guard) { STATE.guard = j.guard; lastGuardSig = ''; renderGuard(); }
        if (msg) { msg.textContent = 'Saved!'; setTimeout(() => { if (msg.textContent === 'Saved!') msg.textContent = ''; }, 2500); }
      } catch {
        if (msg) msg.textContent = 'Network error';
      }
    }
    window.guardToggleBan = (ip, doBan) => guardPost({action: doBan ? 'guard_ban' : 'guard_unban', ip});
    window.guardToggleHwid = (hwid, doBan) => guardPost({action: doBan ? 'guard_ban_hwid' : 'guard_unban_hwid', hwid});
    document.getElementById('g-save-btn')?.addEventListener('click', () => {
      guardPost({
        action: 'guard_save',
        min_version: document.getElementById('g-min-ver')?.value || '',
        max_active_per_ip: document.getElementById('g-max-ip')?.value || '0',
        hourly_save_limit: document.getElementById('g-hr-lim')?.value || '0',
        require_ticket: document.getElementById('g-req-ticket')?.checked ? '1' : '0',
      });
    });
    async function saveAnnouncement(text) {
      const msg = document.getElementById('g-ann-msg');
      const btn = document.getElementById('g-ann-save');
      if (btn) btn.disabled = true;
      if (msg) { msg.textContent = text.trim() ? 'Publishing & translating into 12 languages…' : 'Clearing announcement…'; msg.style.color = 'var(--cyan)'; }
      try {
        const fd = new FormData();
        fd.append('action', 'guard_announce');
        fd.append('announcement', text);
        const r = await fetch('/admin', { method: 'POST', body: fd, credentials: 'same-origin' });
        const d = await r.json();
        if (d.ok && d.guard) {
          STATE.guard = d.guard;
          const an = document.getElementById('g-ann-text'); if (an) an.value = d.guard.config?.announcement || '';
          lastGuardSig = '';
          renderGuard();
          if (msg) {
            msg.textContent = text.trim() ? `Published live (${d.translated || 0}/12 languages translated)` : 'Announcement cleared — hidden in Vice Custom';
            msg.style.color = 'var(--green)';
          }
        } else if (msg) {
          msg.textContent = d.error || 'Could not save announcement';
          msg.style.color = 'var(--red)';
        }
      } catch (e) {
        if (msg) { msg.textContent = 'Network error'; msg.style.color = 'var(--red)'; }
      } finally {
        if (btn) btn.disabled = false;
      }
    }
    document.getElementById('g-ann-save')?.addEventListener('click', () => {
      saveAnnouncement(document.getElementById('g-ann-text')?.value || '');
    });
    document.getElementById('g-ann-clear')?.addEventListener('click', () => {
      const an = document.getElementById('g-ann-text'); if (an) an.value = '';
      saveAnnouncement('');
    });
    document.getElementById('g-ip-filter')?.addEventListener('input', (ev) => {
      guardIpQuery = (ev.target.value || '').trim().toLowerCase();
      guardPage = 1;
      lastGuardSig = '';
      renderGuard();
    });
    document.getElementById('g-prev-btn')?.addEventListener('click', () => {
      if (guardPage > 1) { guardPage--; lastGuardSig = ''; renderGuard(); }
    });
    document.getElementById('g-next-btn')?.addEventListener('click', () => {
      guardPage++; lastGuardSig = ''; renderGuard();
    });
    document.getElementById('g-ban-ip-btn')?.addEventListener('click', () => {
      const inp = document.getElementById('g-ban-ip-in');
      const val = (inp?.value || '').trim();
      if (!val) return;
      const isHwid = /^[0-9a-f]{32}$/i.test(val);
      const p = isHwid ? {action: 'guard_ban_hwid', hwid: val.toLowerCase()} : {action: 'guard_ban', ip: val};
      guardPost(p).then(() => { if (inp) inp.value = ''; });
    });

    let es = null, fallbackTimer = null, fastBusy = false, lastEventAt = Date.now(), reconnectTimer = null;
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
      const ctrl = typeof AbortController !== 'undefined' ? new AbortController() : null;
      const tid = ctrl ? setTimeout(() => ctrl.abort(), 6000) : null;
      try {
        const res = await fetch('/admin?json=fast&_=' + Date.now(), {cache:'no-store', signal: ctrl ? ctrl.signal : undefined});
        if (res.status === 401) { window.location.reload(); return; }
        if (res.ok) {
          lastEventAt = Date.now();
          applyFast(await res.json());
        }
      } catch {} finally {
        if (tid) clearTimeout(tid);
        fastBusy = false;
      }
    }
    function startFallback() {
      if (fallbackTimer) return;
      setLiveBadge('Live', true);
      pollFastOnce();
      fallbackTimer = setInterval(() => { if (!document.hidden) pollFastOnce(); }, 1000);
    }
    function stopFallback() {
      if (fallbackTimer) { clearInterval(fallbackTimer); fallbackTimer = null; }
    }
    function scheduleReconnect(delayMs = 4000) {
      if (reconnectTimer) return;
      reconnectTimer = setTimeout(() => {
        reconnectTimer = null;
        if (!document.hidden && (!es || es.readyState === 2)) connectStream();
      }, delayMs);
    }
    function connectStream() {
      if (es) { try { es.close(); } catch {} es = null; }
      if (typeof EventSource === 'undefined') { startFallback(); return; }
      let gotFirst = false;
      es = new EventSource('/admin?stream=1');
      es.addEventListener('fast', (ev) => {
        gotFirst = true; sseConnected = true; lastEventAt = Date.now(); stopFallback();
        setLiveBadge('Live', true);
        try { applyFast(JSON.parse(ev.data)); } catch {}
      });
      es.addEventListener('ping', (ev) => {
        gotFirst = true; sseConnected = true; lastEventAt = Date.now(); stopFallback();
        setLiveBadge('Live', true);
        try {
          const p = JSON.parse(ev.data);
          if (p.server_now) clockSkewMs = (p.server_now * 1000) - Date.now();
          STATE.generated_at = p.ts || Math.floor(Date.now() / 1000);
          const tsTxt = 'Live · ' + fmtTime(STATE.generated_at);
          document.getElementById('updated-at').textContent = tsTxt;
          const du = document.getElementById('diag-updated');
          if (du) du.textContent = tsTxt;
        } catch {}
      });
      es.onerror = () => {
        sseConnected = false;
        startFallback();
        if (es && es.readyState === 2) scheduleReconnect(4000);
      };
      setTimeout(() => { if (!gotFirst) startFallback(); }, 3000);
    }
    // Watchdog: if no SSE frame or poll arrived in >12s while tab is visible, recover automatically
    setInterval(() => {
      if (document.hidden) return;
      if ((Date.now() - lastEventAt) > 12000) {
        sseConnected = false;
        startFallback();
        pollFastOnce();
        if (!es || es.readyState === 2) connectStream();
      }
    }, 5000);
    document.addEventListener('visibilitychange', () => {
      if (!document.hidden) {
        pollFastOnce();
        if (!es || es.readyState === 2) connectStream();
      }
    });
    renderLive();
    renderGuard();
    connectStream();
  </script>
<?php endif; ?>
</body>
</html>
