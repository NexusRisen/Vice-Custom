<?php
declare(strict_types=1);

/**
 * Vice Custom Priority Relay API (vicecustom.net/relay/status, /relay/keys, /relay/crypt)
 *
 * Server-side HMAC-authenticated relay backed by the server-only GarlicSaves Service/API key
 * in website/includes/garlic_secret.php (gitignored, blocked by .htaccess).
 *
 * Security invariants:
 *   - VC_GARLIC_SERVICE_KEY NEVER leaves this server, is NEVER returned to clients, and is NEVER logged.
 *   - Official Vice Custom builds authenticate with a separate rotatable 64-hex HMAC token (VC_RELAY_TOKENS).
 *   - Every request requires a fresh timestamp (X-SG-Time within +/- 90s) and valid HMAC-SHA256 signature.
 *   - Uploaded saves and result archives live only in transient temp files deleted immediately on exit/abort.
 */

require_once __DIR__ . '/../includes/config.php';
require_once __DIR__ . '/../includes/community.php';
require_once __DIR__ . '/../includes/relay_live.php';
require_once __DIR__ . '/../includes/relay_guard.php';
require_once __DIR__ . '/../includes/relay_webhook.php';
require_once __DIR__ . '/../includes/vc_worker_queue.php';
require_once __DIR__ . '/../includes/asav_codec.php';

@ini_set('display_errors', '0');
@ini_set('html_errors', '0');

$secretFile = __DIR__ . '/../includes/garlic_secret.php';
if (is_file($secretFile)) {
    require_once $secretFile;
}

const VC_RELAY_GARLIC_BASE = 'https://garlicsaves.com';
const VC_RELAY_TIME_WINDOW = 90;
const VC_RELAY_MAX_UPLOAD  = 64 * 1024 * 1024; // 64 MiB hard cap
const VC_RELAY_RL_DIR      = VC_CACHE_DIR . DIRECTORY_SEPARATOR . 'relay_rl';
const VC_RELAY_TMP_DIR     = VC_CACHE_DIR . DIRECTORY_SEPARATOR . 'relay_tmp';

$VC_RELAY_METRIC = ['op' => null, 'pool' => '', 'start' => microtime(true), 'bytes' => 0, 'ver' => '', 'done' => false];

header('Cache-Control: no-store, no-cache, must-revalidate');
header('X-LiteSpeed-Cache-Control: no-cache');
header('X-Robots-Tag: noindex, nofollow');

// ------------------------------------------------------------------ helpers

function vc_relay_log_err(string $tag, array $ctx = []): void
{
    if (!is_dir(VC_CACHE_DIR)) {
        @mkdir(VC_CACHE_DIR, 0755, true);
    }
    if (is_file(VC_RELAY_ERR_LOG) && @filesize(VC_RELAY_ERR_LOG) > 524288) {
        @rename(VC_RELAY_ERR_LOG, VC_RELAY_ERR_LOG . '.old');
    }
    $safe = [];
    foreach ($ctx as $k => $v) {
        $s = is_scalar($v) ? (string)$v : json_encode($v);
        $s = preg_replace('/gsp_[A-Za-z0-9_-]+/', '[REDACTED]', (string)$s);
        $s = preg_replace('/[0-9a-fA-F]{40,}/', '[HEX]', (string)$s);
        $safe[$k] = substr((string)$s, 0, 180);
    }
    $line = gmdate('Y-m-d\TH:i:s\Z') . ' ' . $tag . ' ' . json_encode($safe, JSON_UNESCAPED_SLASHES) . "\n";
    @file_put_contents(VC_RELAY_ERR_LOG, $line, FILE_APPEND | LOCK_EX);
}

function vc_relay_clear_buffers(): void
{
    while (ob_get_level() > 0) {
        @ob_end_clean();
    }
}

function vc_relay_record_metric(int $status, string $code = ''): void
{
    global $VC_RELAY_METRIC;
    $op = $VC_RELAY_METRIC['op'] ?? null;
    if (!is_string($op) || $op === '' || !empty($VC_RELAY_METRIC['done'])) {
        return;
    }
    $VC_RELAY_METRIC['done'] = true;
    // Do not spam the Relay Activity dashboard or Discord webhook with expected 503 failover signals
    // (worker offline/busy redirects to GarlicSaves).
    if ($status === 503 && in_array(strtolower($code), ['unavailable', 'off', 'busy'], true)) {
        return;
    }
    if (!is_dir(VC_CACHE_DIR)) {
        @mkdir(VC_CACHE_DIR, 0755, true);
    }
    $ok = ($status >= 200 && $status < 300);
    $ms = (int)max(0, round((microtime(true) - (float)$VC_RELAY_METRIC['start']) * 1000.0));
    $entry = [
        'ts' => time(),
        'op' => $op,
        'pool' => substr(preg_replace('/[^0-9A-Za-z._-]/', '', (string)($VC_RELAY_METRIC['pool'] ?? '')), 0, 24),
        'ok' => $ok,
        'status' => $status,
        'code' => $ok ? 'ok' : substr(preg_replace('/[^a-z0-9_]/i', '', $code), 0, 32),
        'ms' => $ms,
        'bytes' => (int)($VC_RELAY_METRIC['bytes'] ?? 0),
        'ver' => substr(preg_replace('/[^0-9A-Za-z._-]/', '', (string)($VC_RELAY_METRIC['ver'] ?? '')), 0, 16),
    ];
    $fp = @fopen(VC_RELAY_STATS_FILE, 'c+');
    if (!$fp) {
        return;
    }
    if (@flock($fp, LOCK_EX)) {
        $raw = stream_get_contents($fp);
        $data = is_string($raw) && $raw !== '' ? json_decode($raw, true) : null;
        if (!is_array($data)) {
            $data = ['counts' => [], 'recent' => []];
        }
        if (!isset($data['counts']) || !is_array($data['counts'])) {
            $data['counts'] = [];
        }
        if (!isset($data['recent']) || !is_array($data['recent'])) {
            $data['recent'] = [];
        }
        $ck = $op . '_' . ($ok ? 'ok' : 'err');
        $data['counts'][$ck] = (int)($data['counts'][$ck] ?? 0) + 1;
        $data['counts']['total'] = (int)($data['counts']['total'] ?? 0) + 1;
        array_unshift($data['recent'], $entry);
        if (count($data['recent']) > 100) {
            $data['recent'] = array_slice($data['recent'], 0, 100);
        }
        $data['updated_at'] = time();
        ftruncate($fp, 0);
        rewind($fp);
        fwrite($fp, json_encode($data, JSON_UNESCAPED_SLASHES));
        @flock($fp, LOCK_UN);
    }
    @fclose($fp);
    vc_relay_webhook_maybe_notify($entry);
}

function vc_relay_text(int $status, string $code, array $extraHeaders = []): never
{
    vc_relay_record_metric($status, $code);
    vc_relay_clear_buffers();
    if (!headers_sent()) {
        http_response_code($status);
        header('Date: ' . gmdate('D, d M Y H:i:s') . ' GMT');
        header('Content-Type: text/plain; charset=ascii');
        foreach ($extraHeaders as $k => $v) {
            header($k . ': ' . $v);
        }
    }
    echo $code;
    exit;
}

function vc_relay_json(int $status, array $payload): never
{
    vc_relay_clear_buffers();
    if (!headers_sent()) {
        http_response_code($status);
        header('Date: ' . gmdate('D, d M Y H:i:s') . ' GMT');
        header('Content-Type: application/json; charset=utf-8');
    }
    echo json_encode($payload, JSON_UNESCAPED_SLASHES);
    exit;
}

function vc_relay_header(string $name): string
{
    $serverKey = 'HTTP_' . strtoupper(str_replace('-', '_', $name));
    if (isset($_SERVER[$serverKey])) {
        return trim((string)$_SERVER[$serverKey]);
    }
    if (function_exists('getallheaders')) {
        $lower = strtolower($name);
        foreach (getallheaders() as $k => $v) {
            if (strtolower((string)$k) === $lower) {
                return trim((string)$v);
            }
        }
    }
    return '';
}

function vc_relay_config(): array
{
    $enabled = vc_relay_live_enabled();
    $pool = vc_relay_pool_backends();
    $rawTokens = defined('VC_RELAY_TOKENS') && is_array(VC_RELAY_TOKENS) ? VC_RELAY_TOKENS : [];
    $tokens = [];
    foreach ($rawTokens as $t) {
        $t = strtolower(trim((string)$t));
        if (preg_match('/^[0-9a-f]{64}$/', $t)) {
            $tokens[] = $t;
        }
    }
    $maxConc = vc_relay_live_max_concurrent();
    $hasVcWorker = true; // Open community Vice Custom workers (or restricted if VC_WORKER_KEYS is set)
    return [
        'enabled' => ($enabled && ($hasVcWorker || count($pool) > 0) && count($tokens) > 0),
        'has_vc_worker' => $hasVcWorker,
        'pool' => $pool,
        'tokens' => $tokens,
        'max_concurrent' => $maxConc,
    ];
}

function vc_relay_verify_hmac(string $authHex, string $message, array $tokens): bool
{
    $authHex = strtolower(trim($authHex));
    if (!preg_match('/^[0-9a-f]{64}$/', $authHex)) {
        return false;
    }
    foreach ($tokens as $tokHex) {
        $bin = @hex2bin($tokHex);
        if ($bin === false) {
            continue;
        }
        $expected = hash_hmac('sha256', $message, $bin);
        if (hash_equals($expected, $authHex)) {
            return true;
        }
    }
    return false;
}

function vc_relay_client_ip(): string
{
    $cf = trim((string)($_SERVER['HTTP_CF_CONNECTING_IP'] ?? ''));
    if ($cf !== '' && filter_var($cf, FILTER_VALIDATE_IP)) {
        return $cf;
    }
    $remote = trim((string)($_SERVER['REMOTE_ADDR'] ?? ''));
    return $remote !== '' ? $remote : '0.0.0.0';
}

function vc_relay_rate_limit(string $bucket, int $limit, int $windowSec, ?string $subject = null): array
{
    if (!is_dir(VC_RELAY_RL_DIR)) {
        @mkdir(VC_RELAY_RL_DIR, 0755, true);
    }
    $keyId = ($subject !== null && $subject !== '') ? $subject : vc_relay_client_ip();
    $file = VC_RELAY_RL_DIR . DIRECTORY_SEPARATOR . hash('sha256', $bucket . '|' . $keyId) . '.json';
    $fp = @fopen($file, 'c+');
    if (!$fp) {
        return ['ok' => true, 'retry_after' => 0];
    }
    $ok = true;
    $retryAfter = 0;
    if (@flock($fp, LOCK_EX)) {
        $raw = stream_get_contents($fp);
        $now = time();
        $cutoff = $now - $windowSec;
        $hits = [];
        if (is_string($raw) && $raw !== '') {
            $decoded = json_decode($raw, true);
            if (is_array($decoded)) {
                foreach ($decoded as $ts) {
                    $t = (int)$ts;
                    if ($t > $cutoff && $t <= $now + 5) {
                        $hits[] = $t;
                    }
                }
            }
        }
        if (count($hits) >= $limit) {
            $ok = false;
            $oldest = (int)min($hits);
            $retryAfter = max(1, ($oldest + $windowSec) - $now);
        } else {
            $hits[] = $now;
            ftruncate($fp, 0);
            rewind($fp);
            fwrite($fp, json_encode($hits));
        }
        @flock($fp, LOCK_UN);
    }
    @fclose($fp);
    return ['ok' => $ok, 'retry_after' => $retryAfter];
}

/**
 * Acquire a free save slot from the least-loaded backend in $pool (random tie-break for even 50/50 balancing).
 * Returns ['fp' => resource, 'slot' => int, 'backend' => array] or null if all slots are full.
 */
function vc_relay_acquire_pool_slot(array $pool, array $excludeIds = []): ?array
{
    if (!is_dir(VC_RELAY_LOCK_DIR)) {
        @mkdir(VC_RELAY_LOCK_DIR, 0755, true);
    }
    $ranked = [];
    foreach ($pool as $be) {
        if (in_array($be['id'], $excludeIds, true)) {
            continue;
        }
        $busy = count(vc_relay_live_slot_locks((int)$be['capacity'], (int)$be['slot_start']));
        $ratio = $busy / max(1, (int)$be['capacity']);
        $ranked[] = ['be' => $be, 'ratio' => $ratio, 'tie' => random_int(0, 999999)];
    }
    usort($ranked, static fn(array $a, array $b): int => ($a['ratio'] <=> $b['ratio']) ?: ($a['tie'] <=> $b['tie']));

    foreach ($ranked as $item) {
        $be = $item['be'];
        $start = (int)$be['slot_start'];
        $end = $start + (int)$be['capacity'];
        for ($i = $start; $i < $end; $i++) {
            $path = VC_RELAY_LOCK_DIR . DIRECTORY_SEPARATOR . sprintf('slot_%02d.lock', $i);
            $fp = @fopen($path, 'c+');
            if (!$fp) {
                continue;
            }
            if (@flock($fp, LOCK_EX | LOCK_NB)) {
                @ftruncate($fp, 0);
                @fwrite($fp, (string)time());
                @fflush($fp);
                return ['fp' => $fp, 'slot' => $i, 'backend' => $be];
            }
            @fclose($fp);
        }
    }
    return null;
}

function vc_relay_release_slot($slot): void
{
    $fp = is_array($slot) ? ($slot['fp'] ?? null) : $slot;
    if (is_resource($fp)) {
        @flock($fp, LOCK_UN);
        @fclose($fp);
    }
}

function vc_relay_inflight_start(string $id, string $kind, string $op, string $stage, int $bytes, string $ver, ?int $slot = null, string $poolLabel = ''): ?array
{
    if (!is_dir(VC_RELAY_INFLIGHT_DIR)) {
        @mkdir(VC_RELAY_INFLIGHT_DIR, 0755, true);
    }
    $path = VC_RELAY_INFLIGHT_DIR . DIRECTORY_SEPARATOR . preg_replace('/[^a-zA-Z0-9_-]/', '', $id) . '.json';
    $fp = @fopen($path, 'c+');
    if (!$fp || !@flock($fp, LOCK_EX | LOCK_NB)) {
        if (is_resource($fp)) {
            @fclose($fp);
        }
        return null;
    }
    $meta = [
        'id' => substr($id, 0, 12),
        'kind' => $kind,
        'op' => $op,
        'pool' => substr(preg_replace('/[^0-9A-Za-z._-]/', '', $poolLabel), 0, 24),
        'slot' => $slot,
        'stage' => $stage,
        'started' => microtime(true),
        'bytes' => $bytes,
        'ver' => substr(preg_replace('/[^0-9A-Za-z._-]/', '', $ver), 0, 16),
    ];
    @ftruncate($fp, 0);
    @rewind($fp);
    @fwrite($fp, json_encode($meta, JSON_UNESCAPED_SLASHES));
    @fflush($fp);
    return ['fp' => $fp, 'path' => $path, 'meta' => $meta];
}

function vc_relay_inflight_stage(?array &$handle, string $stage, ?int $slot = null, ?int $bytes = null, ?string $poolLabel = null): void
{
    if (!$handle || !is_resource($handle['fp'] ?? null)) {
        return;
    }
    $handle['meta']['stage'] = $stage;
    if ($slot !== null) {
        $handle['meta']['slot'] = $slot;
    }
    if ($bytes !== null) {
        $handle['meta']['bytes'] = $bytes;
    }
    if ($poolLabel !== null) {
        $handle['meta']['pool'] = substr(preg_replace('/[^0-9A-Za-z._-]/', '', $poolLabel), 0, 24);
    }
    @ftruncate($handle['fp'], 0);
    @rewind($handle['fp']);
    @fwrite($handle['fp'], json_encode($handle['meta'], JSON_UNESCAPED_SLASHES));
    @fflush($handle['fp']);
}

function vc_relay_inflight_end(?array &$handle): void
{
    if (!$handle) {
        return;
    }
    $path = $handle['path'] ?? '';
    $fp = $handle['fp'] ?? null;
    $handle = null;
    if (is_resource($fp)) {
        @flock($fp, LOCK_UN);
        @fclose($fp);
    }
    if (is_string($path) && $path !== '' && is_file($path)) {
        @unlink($path);
    }
}

function vc_garlic_request(string $method, string $path, string $serviceKey, string $installId, ?array $postFields = null, int $timeout = 30, ?string $outFile = null): array
{
    $url = VC_RELAY_GARLIC_BASE . $path;
    $last = ['ok' => false, 'code' => 0, 'headers' => [], 'body' => '', 'error' => 'not_run'];
    $maxTries = 2;
    for ($attempt = 1; $attempt <= $maxTries; $attempt++) {
        $ch = curl_init($url);
        $respHeaders = [];
        $headers = [
            'X-Worker-Key: ' . $serviceKey,
            'X-Installation-Id: ' . $installId,
            'User-Agent: ViceCustomRelay/1.0 (+https://vicecustom.net)',
        ];
        if ($outFile === null) {
            $headers[] = 'Accept: application/json';
        }
        if ($postFields !== null) {
            $headers[] = 'Expect:';
        }
        $opts = [
            CURLOPT_HTTPHEADER => $headers,
            CURLOPT_CONNECTTIMEOUT => min(10, $timeout),
            CURLOPT_TIMEOUT => $timeout,
            CURLOPT_FOLLOWLOCATION => false,
            CURLOPT_SSL_VERIFYPEER => true,
            CURLOPT_HEADERFUNCTION => static function ($chObj, string $line) use (&$respHeaders): int {
                $len = strlen($line);
                $parts = explode(':', $line, 2);
                if (count($parts) === 2) {
                    $respHeaders[strtolower(trim($parts[0]))] = trim($parts[1]);
                }
                return $len;
            },
        ];
        if ($postFields !== null) {
            $opts[CURLOPT_POST] = true;
            $opts[CURLOPT_POSTFIELDS] = $postFields;
        } elseif ($method !== 'GET') {
            $opts[CURLOPT_CUSTOMREQUEST] = $method;
        }
        $outFp = null;
        if ($outFile !== null) {
            $outFp = @fopen($outFile, 'wb');
            if (!$outFp) {
                curl_close($ch);
                return ['ok' => false, 'code' => 0, 'headers' => [], 'body' => '', 'error' => 'tmp_open_failed'];
            }
            // IMPORTANT (PHP 8.4 libcurl): NEVER set CURLOPT_RETURNTRANSFER => false after CURLOPT_FILE,
            // because PHP's curl extension resets CURLOPT_FILE back to stdout when RETURNTRANSFER is set to false.
            $opts[CURLOPT_FILE] = $outFp;
        } else {
            $opts[CURLOPT_RETURNTRANSFER] = true;
        }

        curl_setopt_array($ch, $opts);
        $res = curl_exec($ch);
        $code = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE);
        $errNo = curl_errno($ch);
        curl_close($ch);
        if (is_resource($outFp)) {
            @fflush($outFp);
            @fclose($outFp);
        }
        if ($outFile !== null) {
            clearstatcache(true, $outFile);
        }
        if ($res === false || $errNo !== 0) {
            $last = ['ok' => false, 'code' => $code, 'headers' => $respHeaders, 'body' => '', 'error' => 'curl_' . $errNo];
            // Never retry a POST after a full operation timeout (CURLE_OPERATION_TIMEDOUT = 28):
            // that would duplicate the upstream job and double total wait time.
            if ($postFields !== null && $errNo === 28) {
                return $last;
            }
        } else {
            $last = [
                'ok' => ($code >= 200 && $code < 300),
                'code' => $code,
                'headers' => $respHeaders,
                'body' => $outFile === null ? (string)$res : '',
                'error' => '',
            ];
            if ($last['ok'] || !in_array($code, [502, 503, 504], true)) {
                return $last;
            }
        }
        if ($attempt < $maxTries) {
            usleep(400000);
        }
    }
    return $last;
}

function vc_garlic_retry_after(array $headers, int $default = 5): int
{
    $raw = trim((string)($headers['retry-after'] ?? ''));
    if ($raw !== '' && ctype_digit($raw)) {
        return max(1, min(60, (int)$raw));
    }
    return $default;
}

// ------------------------------------------------------------------ routing

$cfg = vc_relay_config();
$guardCfg = vc_guard_load_cfg();
$clientIp = vc_relay_client_ip();
$clientHwid = vc_guard_clean_hwid(vc_relay_header('X-VC-Hwid'));
$endpoint = strtolower(trim((string)($_GET['endpoint'] ?? '')));
if ($endpoint === '') {
    $uriPath = (string)parse_url((string)($_SERVER['REQUEST_URI'] ?? ''), PHP_URL_PATH);
    if (preg_match('#/relay/(status|challenge|session|keys|crypt)/?$#i', $uriPath, $m)) {
        $endpoint = strtolower($m[1]);
    }
}
$method = strtoupper((string)($_SERVER['REQUEST_METHOD'] ?? 'GET'));

// ---- 1b. GET /relay/challenge (Step 1 of encrypted client handshake)
if ($endpoint === 'challenge') {
    if ($method !== 'GET') {
        vc_relay_text(405, 'method_not_allowed');
    }
    if (!$cfg['enabled']) {
        vc_relay_text(503, 'off');
    }
    if ($clientHwid !== '' && vc_guard_hwid_banned($clientHwid, $guardCfg)) {
        vc_guard_record_event($clientIp, vc_relay_header('X-SG-Ver'), 'challenge', true, 'hwid_banned', $clientHwid);
        vc_relay_text(403, 'hwid_banned');
    }
    if (vc_guard_ip_banned($clientIp, $guardCfg)) {
        vc_guard_record_event($clientIp, vc_relay_header('X-SG-Ver'), 'challenge', true, 'ip_banned', $clientHwid);
        vc_relay_text(403, 'ip_banned');
    }
    if (vc_relay_header('X-VC-Client') !== 'vice-custom' || vc_relay_header('X-VC-Protocol') !== VC_WORKER_PROTOCOL) {
        vc_guard_record_event($clientIp, vc_relay_header('X-SG-Ver'), 'challenge', true, 'vice_custom_required');
        vc_relay_text(403, 'vice_custom_required');
    }
    $rl = vc_relay_rate_limit('challenge', 60, 60);
    if (!$rl['ok']) {
        vc_relay_text(429, 'rate_limited', ['Retry-After' => (string)$rl['retry_after']]);
    }
    vc_relay_json(200, vc_guard_issue_challenge());
}

// ---- 1c. POST /relay/session (Step 2: verify challenge proof -> mint 15-min signed session ticket)
if ($endpoint === 'session') {
    if ($method !== 'POST') {
        vc_relay_text(405, 'method_not_allowed');
    }
    if (!$cfg['enabled']) {
        vc_relay_text(503, 'off');
    }
    $verHdr = vc_relay_header('X-SG-Ver');
    if ($clientHwid !== '' && vc_guard_hwid_banned($clientHwid, $guardCfg)) {
        vc_guard_record_event($clientIp, $verHdr, 'session', true, 'hwid_banned', $clientHwid);
        vc_relay_text(403, 'hwid_banned');
    }
    if (vc_guard_ip_banned($clientIp, $guardCfg)) {
        vc_guard_record_event($clientIp, $verHdr, 'session', true, 'ip_banned', $clientHwid);
        vc_relay_text(403, 'ip_banned');
    }
    if (vc_relay_header('X-VC-Client') !== 'vice-custom' || vc_relay_header('X-VC-Protocol') !== VC_WORKER_PROTOCOL) {
        vc_guard_record_event($clientIp, $verHdr, 'session', true, 'vice_custom_required');
        vc_relay_text(403, 'vice_custom_required');
    }
    $rl = vc_relay_rate_limit('session', 30, 60);
    if (!$rl['ok']) {
        vc_relay_text(429, 'rate_limited', ['Retry-After' => (string)$rl['retry_after']]);
    }
    $raw = (string)file_get_contents('php://input', false, null, 0, 4096);
    $req = json_decode($raw, true);
    if (!is_array($req)) {
        vc_relay_text(400, 'bad_handshake');
    }
    if (!isset($req['ver']) && $verHdr !== '') {
        $req['ver'] = $verHdr;
    }
    if (empty($req['hwid']) && $clientHwid !== '') {
        $req['hwid'] = $clientHwid;
    }
    $effHwid = vc_guard_clean_hwid((string)($req['hwid'] ?? $clientHwid));
    $res = vc_guard_exchange_session($req, $cfg['tokens'], $guardCfg);
    if (!$res['ok']) {
        vc_guard_record_event($clientIp, (string)($req['ver'] ?? $verHdr), 'session', true, (string)$res['code'], $effHwid);
        vc_relay_text((int)$res['status'], (string)$res['code']);
    }
    $resp = [
        'ticket' => $res['ticket'],
        'exp'    => $res['exp'],
        'ttl'    => $res['ttl'],
    ];
    if (!empty($res['ed_sig'])) {
        $resp['ed_sig'] = $res['ed_sig'];
    }
    vc_relay_json(200, $resp);
}

// ---- 1. GET /relay/status
if ($endpoint === 'status') {
    if ($method !== 'GET' && $method !== 'HEAD') {
        vc_relay_text(405, 'method_not_allowed');
    }
    if (!$cfg['enabled']) {
        vc_relay_json(200, ['crypt' => 'off', 'active' => 0, 'active_saves' => 0, 'active_keys' => 0, 'capacity' => $cfg['max_concurrent'], 'service' => 'Vice Custom relay', 'ts' => time()]);
    }
    $live = vc_relay_live_snapshot();
    $vcWorkerOnline = vc_worker_is_online('ps5', 30);
    $vcSlots = $vcWorkerOnline ? vc_worker_slot_usage('ps5', 30) : ['active' => 0, 'capacity' => 0, 'busy' => false];
    $state = $live['state'];
    if (!$vcWorkerOnline) {
        $state = 'down';
    } elseif ($vcSlots['busy']) {
        $state = 'busy';
    } elseif ($vcSlots['active'] > 0) {
        $state = 'queued';
    } elseif ($state === 'off' || $state === 'down') {
        $state = 'idle';
    }
    $activeOut = $vcWorkerOnline ? max((int)$live['active'], (int)$vcSlots['active']) : (int)$live['active'];
    $capOut = $vcWorkerOnline ? max((int)$live['capacity'], (int)$vcSlots['capacity']) : (int)$live['capacity'];
    vc_relay_json(200, [
        'crypt' => $state,
        'active' => $activeOut,
        'active_saves' => max((int)$live['active_saves'], (int)$vcSlots['active']),
        'active_keys' => $live['active_keys'],
        'capacity' => $capOut,
        'worker_online' => $vcWorkerOnline,
        'min_version' => (string)($guardCfg['min_version'] ?? ''),
        'announcement' => [
            'id'   => (string)($guardCfg['announcement_id'] ?? ''),
            'text' => (string)($guardCfg['announcement'] ?? ''),
            'i18n' => !empty($guardCfg['announcement_i18n']) && is_array($guardCfg['announcement_i18n'])
                ? $guardCfg['announcement_i18n']
                : new stdClass(),
        ],
        'service' => 'Vice Custom relay',
        'ts' => $live['ts'],
    ]);
}

// ---- 2. POST /relay/keys (PPR transfer-key derivation: 32 raw bytes -> 40 raw bytes)
if ($endpoint === 'keys') {
    if ($method !== 'POST') {
        vc_relay_text(405, 'method_not_allowed');
    }
    if (!$cfg['enabled']) {
        vc_relay_text(503, 'off');
    }
    $verHdr = vc_relay_header('X-SG-Ver');
    if ($clientHwid !== '' && vc_guard_hwid_banned($clientHwid, $guardCfg)) {
        vc_guard_record_event($clientIp, $verHdr, 'keys', true, 'hwid_banned', $clientHwid);
        vc_relay_text(403, 'hwid_banned');
    }
    if (vc_guard_ip_banned($clientIp, $guardCfg)) {
        vc_guard_record_event($clientIp, $verHdr, 'keys', true, 'ip_banned', $clientHwid);
        vc_relay_text(403, 'ip_banned');
    }
    if (vc_relay_header('X-VC-Client') !== 'vice-custom' || vc_relay_header('X-VC-Protocol') !== VC_WORKER_PROTOCOL) {
        vc_guard_record_event($clientIp, $verHdr, 'keys', true, 'vice_custom_required');
        vc_relay_text(403, 'vice_custom_required');
    }
    if (!vc_guard_version_allowed($verHdr, $guardCfg)) {
        vc_guard_record_event($clientIp, $verHdr, 'keys', true, 'update_required');
        vc_relay_text(403, 'update_required');
    }

    $when = vc_relay_header('X-SG-Time');
    $auth = vc_relay_header('X-SG-Auth');
    if ($when === '' || !ctype_digit($when) || abs(time() - (int)$when) > VC_RELAY_TIME_WINDOW) {
        vc_relay_text(401, 'unauthorized');
    }

    $body = (string)file_get_contents('php://input', false, null, 0, 64);
    if (strlen($body) !== 32) {
        vc_relay_text(400, 'bad_request');
    }

    $sessTicket = vc_relay_header('X-VC-Session');
    $sessCid    = vc_relay_header('X-VC-Client-Id');
    $reqNonce   = vc_relay_header('X-VC-Nonce');
    $authMode   = 'legacy';
    if ($sessTicket !== '') {
        $tv = vc_guard_verify_ticket($sessTicket, $sessCid, $cfg['tokens']);
        if (!$tv['ok']) {
            vc_guard_record_event($clientIp, $verHdr, 'ticket', true, (string)$tv['code'], $clientHwid);
            vc_relay_text((int)$tv['status'], (string)$tv['code']);
        }
        $ticketHwid = vc_guard_clean_hwid((string)($tv['payload']['hwid'] ?? ''));
        $effHwid = $ticketHwid !== '' ? $ticketHwid : $clientHwid;
        if ($effHwid !== '' && vc_guard_hwid_banned($effHwid, $guardCfg)) {
            vc_guard_record_event($clientIp, $verHdr, 'ticket', true, 'hwid_banned', $effHwid);
            vc_relay_text(403, 'hwid_banned');
        }
        if (!vc_guard_consume_nonce('keys', $reqNonce)) {
            vc_guard_record_event($clientIp, $verHdr, 'ticket', true, 'replay_detected', $effHwid);
            vc_relay_text(403, 'replay_detected');
        }
        if (!vc_guard_verify_session_hmac($auth, $body . $when . '|' . strtolower(trim($reqNonce)), $tv['session_keys'])) {
            vc_guard_record_event($clientIp, $verHdr, 'ticket', true, 'forbidden', $effHwid);
            vc_relay_text(403, 'forbidden');
        }
        $authMode = 'ticket';
        $clientHwid = $effHwid;
    } else {
        if (!empty($guardCfg['require_ticket'])) {
            vc_guard_record_event($clientIp, $verHdr, 'legacy', true, 'ticket_required', $clientHwid);
            vc_relay_text(403, 'ticket_required');
        }
        if (!vc_relay_verify_hmac($auth, $body . $when, $cfg['tokens'])) {
            vc_guard_record_event($clientIp, $verHdr, 'legacy', true, 'forbidden', $clientHwid);
            vc_relay_text(403, 'forbidden');
        }
    }
    vc_guard_record_event($clientIp, $verHdr, $authMode, false, '', $clientHwid);

    $VC_RELAY_METRIC['op'] = 'keys';
    $VC_RELAY_METRIC['bytes'] = 32;
    $VC_RELAY_METRIC['ver'] = $verHdr;

    $keysSubject = ($clientHwid !== '' ? ('hw:' . $clientHwid) : ('ip:' . $clientIp));
    $rl = vc_relay_rate_limit('keys', 60, 60, $keysSubject);
    if (!$rl['ok']) {
        vc_relay_text(429, 'rate_limited', ['Retry-After' => (string)$rl['retry_after']]);
    }

    @set_time_limit(55);
    $clientHex = bin2hex(substr($body, 0, 16));
    $serverHex = bin2hex(substr($body, 16, 16));

    // Primary: dispatch to Vice Custom's own PS5 worker when online and not saturated;
    // fail fast with 503 busy (or fall through to GarlicSaves pool) instead of stalling 20s behind a save job.
    if (vc_worker_is_online('ps5', 30)) {
        $vcKeySlots = vc_worker_slot_usage('ps5', 30);
        if ($vcKeySlots['busy']) {
            if (count($cfg['pool']) === 0 || !function_exists('curl_init')) {
                vc_relay_text(503, 'busy', ['Retry-After' => '5']);
            }
        } else {
            $vcJobId = vc_worker_enqueue_job('ps5', 'ppr_derive', [
                'client_value' => $clientHex,
                'server_value' => $serverHex,
            ]);
            if ($vcJobId !== null) {
                $vcRes = vc_worker_wait_job($vcJobId, 14.0);
                if ($vcRes['ok'] && is_file($vcRes['result_path'])) {
                    $r = json_decode((string)@file_get_contents($vcRes['result_path']), true);
                    vc_worker_cleanup_job($vcJobId);
                    if (is_array($r) && isset($r['key1'], $r['key2'], $r['nonce1'], $r['nonce2'])) {
                        $hex = (string)$r['key1'] . (string)$r['key2'] . (string)$r['nonce1'] . (string)$r['nonce2'];
                        if (preg_match('/^[0-9a-fA-F]{80}$/', $hex)) {
                            $rawKey = hex2bin($hex);
                            if ($rawKey !== false && strlen($rawKey) === 40) {
                                $VC_RELAY_METRIC['pool'] = trim((string)($vcRes['worker_ip'] ?? '')) ?: trim((string)($vcRes['worker_node'] ?? '')) ?: 'vice-worker';
                                vc_relay_record_metric(200, 'ok');
                                vc_relay_clear_buffers();
                                http_response_code(200);
                                header('Date: ' . gmdate('D, d M Y H:i:s') . ' GMT');
                                header('X-VC-Backend: vice-worker');
                                header('Content-Type: application/octet-stream');
                                header('Content-Length: 40');
                                echo $rawKey;
                                exit;
                            }
                        }
                    }
                } else {
                    vc_worker_cleanup_job($vcJobId);
                    // Routine fallback to upstream key service; only log if the fallback itself fails.
                }
            }
        }
    }

    if (count($cfg['pool']) === 0 || !function_exists('curl_init')) {
        vc_relay_text(503, 'unavailable');
    }

    $poolOrder = $cfg['pool'];
    if (count($poolOrder) > 1) {
        $startIdx = random_int(0, count($poolOrder) - 1);
        $poolOrder = array_merge(array_slice($poolOrder, $startIdx), array_slice($poolOrder, 0, $startIdx));
    }
    $be = $poolOrder[0];
    $VC_RELAY_METRIC['pool'] = $be['label'];
    $inflight = vc_relay_inflight_start('k_' . bin2hex(random_bytes(5)), 'keys', 'keys', 'deriving', 32, $VC_RELAY_METRIC['ver'], null, $be['label']);
    register_shutdown_function(static function () use (&$inflight): void {
        vc_relay_inflight_end($inflight);
    });

    // GarlicSaves frequently executes ppr_derive synchronously inside POST /api/v1/jobs (returning 201 status=done),
    // which can take 1-25s under load. Give the single POST up to 30s; if another pooled key exists and the first
    // fails fast (429/502/503, not curl_28 timeout), automatically fail over to the next key.
    $sub = null;
    foreach ($poolOrder as $tryIdx => $cand) {
        $be = $cand;
        $VC_RELAY_METRIC['pool'] = $be['label'];
        if ($tryIdx > 0) {
            vc_relay_inflight_stage($inflight, 'deriving', null, null, $be['label']);
        }
        $sub = vc_garlic_request('POST', '/api/v1/jobs', $be['key'], $be['install_id'], [
            'operation' => 'ppr_derive',
            'client_value' => $clientHex,
            'server_value' => $serverHex,
        ], 30);
        if ($sub['ok']) {
            break;
        }
        if ($sub['error'] === 'curl_28' || !in_array($sub['code'], [429, 502, 503], true)) {
            break;
        }
    }

    if ($sub['code'] === 429) {
        vc_relay_text(429, 'rate_limited', ['Retry-After' => (string)vc_garlic_retry_after($sub['headers'], 5)]);
    }
    if (!$sub['ok']) {
        vc_relay_log_err('keys_submit_failed', ['pool' => $be['label'], 'code' => $sub['code'], 'err' => $sub['error']]);
        vc_relay_text(503, 'unavailable');
    }
    $subJson = json_decode($sub['body'], true);
    $jobId = is_array($subJson) ? trim((string)($subJson['job_id'] ?? '')) : '';
    if ($jobId === '' || !preg_match('/^[A-Za-z0-9_-]{4,128}$/', $jobId)) {
        vc_relay_text(502, 'bad_upstream');
    }

    $deadline = microtime(true) + 22.0;
    $stepUs = 350000; // 0.35s initial poll
    $subSt = is_array($subJson) ? strtolower((string)($subJson['status'] ?? '')) : '';
    $done = ($subSt === 'done');
    if ($subSt === 'failed') {
        vc_relay_text(502, 'job_failed');
    }
    if (!$done) {
        vc_relay_inflight_stage($inflight, 'polling');
    }
    while (!$done && microtime(true) < $deadline) {
        if (connection_aborted()) {
            exit;
        }
        usleep($stepUs);
        $stepUs = min(1200000, (int)($stepUs * 1.35));

        $poll = vc_garlic_request('GET', '/api/v1/jobs/' . rawurlencode($jobId), $be['key'], $be['install_id'], null, 10);
        if ($poll['code'] === 429) {
            vc_relay_text(429, 'rate_limited', ['Retry-After' => (string)vc_garlic_retry_after($poll['headers'], 5)]);
        }
        if (!$poll['ok']) {
            continue;
        }
        $info = json_decode($poll['body'], true);
        $st = is_array($info) ? strtolower((string)($info['status'] ?? '')) : '';
        if ($st === 'done') {
            $done = true;
            break;
        }
        if ($st === 'failed') {
            vc_relay_text(502, 'job_failed');
        }
    }
    if (!$done) {
        vc_relay_log_err('keys_timeout', ['pool' => $be['label'], 'code' => 504]);
        vc_relay_text(504, 'timeout');
    }

    vc_relay_inflight_stage($inflight, 'fetching');
    $res = vc_garlic_request('GET', '/api/v1/jobs/' . rawurlencode($jobId) . '/result', $be['key'], $be['install_id'], null, 10);
    if (!$res['ok']) {
        vc_relay_text(502, 'bad_result');
    }
    $r = json_decode($res['body'], true);
    if (!is_array($r) || !isset($r['key1'], $r['key2'], $r['nonce1'], $r['nonce2'])) {
        vc_relay_text(502, 'bad_result');
    }
    $hex = (string)$r['key1'] . (string)$r['key2'] . (string)$r['nonce1'] . (string)$r['nonce2'];
    if (!preg_match('/^[0-9a-fA-F]{80}$/', $hex)) {
        vc_relay_text(502, 'bad_result');
    }
    $rawKey = hex2bin($hex);
    if ($rawKey === false || strlen($rawKey) !== 40) {
        vc_relay_text(502, 'bad_result');
    }

    vc_relay_record_metric(200, 'ok');
    vc_relay_clear_buffers();
    http_response_code(200);
    header('Date: ' . gmdate('D, d M Y H:i:s') . ' GMT');
    header('Content-Type: application/octet-stream');
    header('Content-Length: 40');
    echo $rawKey;
    exit;
}

// ---- 3. POST /relay/crypt (sync or async submit) & GET /relay/crypt?job=<id> (async poll)
if ($endpoint === 'crypt') {
    if (!$cfg['enabled']) {
        vc_relay_text(503, 'off');
    }
    if (vc_relay_header('X-VC-Client') !== 'vice-custom' || vc_relay_header('X-VC-Protocol') !== VC_WORKER_PROTOCOL) {
        vc_relay_text(403, 'vice_custom_required');
    }

    // Async poll endpoint: GET /relay/crypt?job=<24-hex> with X-VC-Poll-Token: <32-hex>
    if ($method === 'GET') {
        $jobId = trim((string)($_GET['job'] ?? ''));
        $pollToken = trim(vc_relay_header('X-VC-Poll-Token'));
        if (!preg_match('/^[a-f0-9]{16,40}$/', $jobId) || !preg_match('/^[a-f0-9]{32}$/', $pollToken)) {
            vc_relay_text(400, 'bad_request');
        }
        $meta = vc_worker_read_meta($jobId);
        if (!is_array($meta)) {
            vc_relay_text(404, 'job_not_found');
        }
        $expectedToken = (string)($meta['poll_token'] ?? '');
        if ($expectedToken === '' || !hash_equals($expectedToken, $pollToken)) {
            vc_relay_text(403, 'forbidden');
        }
        $op = strtolower((string)($meta['operation'] ?? ''));
        $st = strtolower((string)($meta['status'] ?? ''));
        $VC_RELAY_METRIC['op'] = $op;
        $VC_RELAY_METRIC['bytes'] = (int)($meta['client_bytes'] ?? 0);
        $VC_RELAY_METRIC['ver'] = (string)($meta['client_ver'] ?? '');
        if (isset($meta['started_at']) && is_numeric($meta['started_at'])) {
            $VC_RELAY_METRIC['start'] = (float)$meta['started_at'];
        }
        if (in_array($st, ['queued', 'claimed', 'running'], true)) {
            $pos = ($st === 'queued') ? vc_worker_queue_position($jobId, (string)($meta['platform'] ?? 'ps5')) : 0;
            vc_relay_clear_buffers();
            http_response_code(202);
            header('Date: ' . gmdate('D, d M Y H:i:s') . ' GMT');
            header('Content-Type: application/json; charset=utf-8');
            echo json_encode([
                'job_id' => $jobId,
                'status' => $st,
                'position' => $pos,
                'poll_ms' => 1500,
            ], JSON_UNESCAPED_SLASHES);
            exit;
        }
        if ($st === 'failed') {
            $vcErr = (string)($meta['error'] ?? '');
            vc_worker_cleanup_job($jobId);
            vc_relay_log_err('vc_worker_crypt_fallback', ['op' => $op, 'status' => 'failed', 'err' => $vcErr, 'async' => true]);
            $asavKeys = vc_asav_load_keys();
            if ($asavKeys !== null && preg_match('/copy files into pfs|out of space|missing or truncated/i', $vcErr)) {
                vc_relay_text(422, 'pfs_full');
            }
            vc_relay_text(503, 'unavailable');
        }
        if ($st === 'done') {
            $dir = vc_worker_job_dir($jobId);
            $resultPath = $dir ? ($dir . DIRECTORY_SEPARATOR . 'result.bin') : '';
            if ($resultPath === '' || !is_file($resultPath) || filesize($resultPath) <= 0) {
                vc_worker_cleanup_job($jobId);
                vc_relay_text(503, 'unavailable');
            }
            if (!is_dir(VC_RELAY_TMP_DIR)) {
                @mkdir(VC_RELAY_TMP_DIR, 0755, true);
            }
            $tmpFiles = [];
            register_shutdown_function(static function () use (&$tmpFiles): void {
                foreach ($tmpFiles as $f) {
                    if (is_string($f) && $f !== '' && is_file($f)) {
                        @unlink($f);
                    }
                }
            });
            $reqId = bin2hex(random_bytes(8));
            $resZipPath = VC_RELAY_TMP_DIR . DIRECTORY_SEPARATOR . 'res_' . $reqId . '.zip';
            $tmpFiles[] = $resZipPath;
            $copied = @copy($resultPath, $resZipPath);
            vc_worker_cleanup_job($jobId);
            if ($copied && is_file($resZipPath)) {
                $VC_RELAY_METRIC['pool'] = trim((string)($meta['worker_ip'] ?? '')) ?: trim((string)($meta['worker_node'] ?? '')) ?: 'vice-worker';
                $asavKeys = vc_asav_load_keys();
                if ($op === 'decrypt') {
                    if ($asavKeys !== null) {
                        vc_asav_decode_zip_inplace($resZipPath, $asavKeys);
                    }
                    $dlSize = (int)filesize($resZipPath);
                    $fh = @fopen($resZipPath, 'rb');
                    $magic = $fh ? fread($fh, 2) : '';
                    if ($fh) @fclose($fh);
                    if ($magic === 'PK' && $dlSize >= 22) {
                        vc_relay_record_metric(200, 'ok');
                        vc_relay_clear_buffers();
                        http_response_code(200);
                        header('Date: ' . gmdate('D, d M Y H:i:s') . ' GMT');
                        header('X-VC-Backend: vice-worker');
                        header('Content-Type: application/zip');
                        header('Content-Length: ' . $dlSize);
                        readfile($resZipPath);
                        exit;
                    }
                } else {
                    $zip = new ZipArchive();
                    if ($zip->open($resZipPath) === true) {
                        $entryIndex = null;
                        $fileCount = 0;
                        for ($i = 0; $i < $zip->numFiles; $i++) {
                            $stInfo = $zip->statIndex($i);
                            $en = is_array($stInfo) ? (string)($stInfo['name'] ?? '') : '';
                            if ($en !== '' && !str_ends_with($en, '/')) {
                                $fileCount++;
                                $entryIndex = $i;
                            }
                        }
                        if ($fileCount === 1 && $entryIndex !== null) {
                            $outBinPath = VC_RELAY_TMP_DIR . DIRECTORY_SEPARATOR . 'out_' . $reqId . '.bin';
                            $tmpFiles[] = $outBinPath;
                            $zStream = $zip->getStream($zip->getNameIndex($entryIndex));
                            $outDst = @fopen($outBinPath, 'wb');
                            $outBytes = 0;
                            if ($zStream && $outDst) {
                                while (!feof($zStream)) {
                                    $chunk = fread($zStream, 262144);
                                    if ($chunk === false) break;
                                    $len = strlen($chunk);
                                    if ($len > 0) {
                                        $outBytes += $len;
                                        fwrite($outDst, $chunk);
                                    }
                                }
                            }
                            if (is_resource($zStream)) @fclose($zStream);
                            if (is_resource($outDst)) @fclose($outDst);
                            $zip->close();
                            @unlink($resZipPath);
                            if ($outBytes >= 0x1000) {
                                $fh = @fopen($outBinPath, 'rb');
                                $head = $fh ? fread($fh, 2) : '';
                                if ($fh) @fclose($fh);
                                if ($head !== 'PK') {
                                    vc_relay_record_metric(200, 'ok');
                                    vc_relay_clear_buffers();
                                    http_response_code(200);
                                    header('Date: ' . gmdate('D, d M Y H:i:s') . ' GMT');
                                    header('X-VC-Backend: vice-worker');
                                    header('Content-Type: application/octet-stream');
                                    header('Content-Length: ' . $outBytes);
                                    readfile($outBinPath);
                                    exit;
                                }
                            }
                        } else {
                            $zip->close();
                        }
                    }
                }
            }
            vc_relay_text(503, 'unavailable');
        }
        vc_relay_text(503, 'unavailable');
    }

    if ($method !== 'POST') {
        vc_relay_text(405, 'method_not_allowed');
    }
    if (!class_exists('CURLFile') || !class_exists('ZipArchive')) {
        vc_relay_text(503, 'unavailable');
    }

    @set_time_limit(295);
    @ini_set('max_execution_time', '295');

    $op = strtolower(vc_relay_header('X-SG-Op'));
    $name = vc_relay_header('X-SG-Name');
    $account = vc_relay_header('X-SG-Account');
    $when = vc_relay_header('X-SG-Time');
    $auth = vc_relay_header('X-SG-Auth');

    if ($when === '' || !ctype_digit($when) || abs(time() - (int)$when) > VC_RELAY_TIME_WINDOW) {
        vc_relay_text(401, 'unauthorized');
    }
    if (!in_array($op, ['decrypt', 'encrypt', 'resign'], true)) {
        vc_relay_text(400, 'bad_op');
    }
    if ($op === 'decrypt') {
        if (!preg_match('/^[A-Za-z0-9_][A-Za-z0-9_-]{0,63}$/', $name) || $account !== '') {
            vc_relay_text(400, 'bad_request');
        }
    } elseif ($op === 'encrypt') {
        if ($name !== '' || !preg_match('/^[0-9A-Fa-f]{16}$/', $account)) {
            vc_relay_text(400, 'bad_request');
        }
    } else { // resign
        if (!preg_match('/^[A-Za-z0-9_][A-Za-z0-9_-]{0,63}$/', $name) || !preg_match('/^[0-9A-Fa-f]{16}$/', $account)) {
            vc_relay_text(400, 'bad_request');
        }
    }

    if (!is_dir(VC_RELAY_TMP_DIR)) {
        @mkdir(VC_RELAY_TMP_DIR, 0755, true);
    }

    $tmpFiles = [];
    $slotFp = null;
    $vcSlotFp = null;
    $ipSlotLock = null;
    $inflight = null;
    register_shutdown_function(static function () use (&$tmpFiles, &$slotFp, &$vcSlotFp, &$ipSlotLock, &$inflight): void {
        foreach ($tmpFiles as $f) {
            if (is_string($f) && $f !== '' && is_file($f)) {
                @unlink($f);
            }
        }
        vc_relay_inflight_end($inflight);
        vc_relay_release_slot($slotFp);
        vc_worker_release_slot($vcSlotFp);
        vc_guard_release_ip_slot($ipSlotLock);
    });

    $reqId = bin2hex(random_bytes(10));
    $inPath = VC_RELAY_TMP_DIR . DIRECTORY_SEPARATOR . 'in_' . $reqId . '.bin';
    $tmpFiles[] = $inPath;

    $inSrc = @fopen('php://input', 'rb');
    $inDst = @fopen($inPath, 'wb');
    if (!$inSrc || !$inDst) {
        if (is_resource($inSrc)) {
            @fclose($inSrc);
        }
        if (is_resource($inDst)) {
            @fclose($inDst);
        }
        vc_relay_text(500, 'io_error');
    }

    $ctx = hash_init('sha256');
    $totalBytes = 0;
    while (!feof($inSrc)) {
        $chunk = fread($inSrc, 262144);
        if ($chunk === false) {
            break;
        }
        $len = strlen($chunk);
        if ($len === 0) {
            continue;
        }
        $totalBytes += $len;
        if ($totalBytes > VC_RELAY_MAX_UPLOAD) {
            @fclose($inSrc);
            @fclose($inDst);
            vc_relay_text(413, 'too_large');
        }
        hash_update($ctx, $chunk);
        if (fwrite($inDst, $chunk) !== $len) {
            @fclose($inSrc);
            @fclose($inDst);
            vc_relay_text(500, 'io_error');
        }
    }
    @fclose($inSrc);
    @fclose($inDst);

    if ($totalBytes <= 0) {
        vc_relay_text(400, 'empty_body');
    }

    $verHdr = vc_relay_header('X-SG-Ver');
    if ($clientHwid !== '' && vc_guard_hwid_banned($clientHwid, $guardCfg)) {
        vc_guard_record_event($clientIp, $verHdr, 'crypt', true, 'hwid_banned', $clientHwid);
        vc_relay_text(403, 'hwid_banned');
    }
    if (vc_guard_ip_banned($clientIp, $guardCfg)) {
        vc_guard_record_event($clientIp, $verHdr, 'crypt', true, 'ip_banned', $clientHwid);
        vc_relay_text(403, 'ip_banned');
    }
    if (!vc_guard_version_allowed($verHdr, $guardCfg)) {
        vc_guard_record_event($clientIp, $verHdr, 'crypt', true, 'update_required', $clientHwid);
        vc_relay_text(403, 'update_required');
    }

    $digest = hash_final($ctx);
    $sessTicket = vc_relay_header('X-VC-Session');
    $sessCid    = vc_relay_header('X-VC-Client-Id');
    $reqNonce   = vc_relay_header('X-VC-Nonce');
    $authMode   = 'legacy';
    if ($sessTicket !== '') {
        $tv = vc_guard_verify_ticket($sessTicket, $sessCid, $cfg['tokens']);
        if (!$tv['ok']) {
            vc_guard_record_event($clientIp, $verHdr, 'ticket', true, (string)$tv['code'], $clientHwid);
            vc_relay_text((int)$tv['status'], (string)$tv['code']);
        }
        $ticketHwid = vc_guard_clean_hwid((string)($tv['payload']['hwid'] ?? ''));
        $effHwid = $ticketHwid !== '' ? $ticketHwid : $clientHwid;
        if ($effHwid !== '' && vc_guard_hwid_banned($effHwid, $guardCfg)) {
            vc_guard_record_event($clientIp, $verHdr, 'ticket', true, 'hwid_banned', $effHwid);
            vc_relay_text(403, 'hwid_banned');
        }
        if (!vc_guard_consume_nonce('crypt', $reqNonce)) {
            vc_guard_record_event($clientIp, $verHdr, 'ticket', true, 'replay_detected', $effHwid);
            vc_relay_text(403, 'replay_detected');
        }
        $sigMsg = "sg-crypt-v1\n{$op}\n{$name}\n{$account}\n{$when}\n{$digest}\n" . strtolower(trim($reqNonce));
        if (!vc_guard_verify_session_hmac($auth, $sigMsg, $tv['session_keys'])) {
            vc_guard_record_event($clientIp, $verHdr, 'ticket', true, 'forbidden', $effHwid);
            vc_relay_text(403, 'forbidden');
        }
        $authMode = 'ticket';
        $clientHwid = $effHwid;
    } else {
        if (!empty($guardCfg['require_ticket'])) {
            vc_guard_record_event($clientIp, $verHdr, 'legacy', true, 'ticket_required', $clientHwid);
            vc_relay_text(403, 'ticket_required');
        }
        $sigMsg = "sg-crypt-v1\n{$op}\n{$name}\n{$account}\n{$when}\n{$digest}";
        if (!vc_relay_verify_hmac($auth, $sigMsg, $cfg['tokens'])) {
            vc_guard_record_event($clientIp, $verHdr, 'legacy', true, 'forbidden', $clientHwid);
            vc_relay_text(403, 'forbidden');
        }
    }
    vc_guard_record_event($clientIp, $verHdr, $authMode, false, '', $clientHwid);

    $VC_RELAY_METRIC['op'] = $op;
    $VC_RELAY_METRIC['bytes'] = $totalBytes;
    $VC_RELAY_METRIC['ver'] = $verHdr;

    $rateSubject = ($clientHwid !== '' ? ('hw:' . $clientHwid) : ('ip:' . $clientIp));
    $rl = vc_relay_rate_limit('crypt', 20, 300, $rateSubject);
    if (!$rl['ok']) {
        vc_guard_record_event($clientIp, $verHdr, $authMode, true, 'rate_limited', $clientHwid);
        vc_relay_text(429, 'rate_limited', ['Retry-After' => (string)min(60, max(5, $rl['retry_after']))]);
    }
    $hrLim = (int)($guardCfg['hourly_save_limit'] ?? 0);
    if ($hrLim > 0) {
        $rlHr = vc_relay_rate_limit('crypt_hr', $hrLim, 3600, $rateSubject);
        if (!$rlHr['ok']) {
            vc_guard_record_event($clientIp, $verHdr, $authMode, true, 'hourly_limit', $clientHwid);
            vc_relay_text(429, 'rate_limited', ['Retry-After' => (string)min(60, max(10, $rlHr['retry_after']))]);
        }
    }
    $maxIp = (int)($guardCfg['max_active_per_ip'] ?? 0);
    if ($maxIp > 0) {
        $ipSlotLock = vc_guard_acquire_ip_slot($rateSubject, $maxIp);
        if ($ipSlotLock === null) {
            vc_guard_record_event($clientIp, $verHdr, $authMode, true, 'device_busy', $clientHwid);
            vc_relay_text(429, 'busy', ['Retry-After' => '8']);
        }
    }

    // Primary: route to Vice Custom PS5 worker when online.
    // Async clients (X-VC-Async: 1) enqueue and return 202 Accepted immediately with zero held PHP workers.
    // Legacy sync clients hold a slot and wait up to 78s.
    $wantAsync = (vc_relay_header('X-VC-Async') === '1');
    $vcOnline = vc_worker_is_online('ps5', 30);
    $vcCanRun = false;
    if ($vcOnline) {
        if ($wantAsync) {
            $usage = vc_worker_slot_usage('ps5', 30);
            if ($usage['busy']) {
                if (count($cfg['pool']) === 0 || !function_exists('curl_init')) {
                    vc_relay_text(503, 'busy', ['Retry-After' => '5']);
                }
            } else {
                $vcCanRun = true;
            }
        } else {
            $vcSlotFp = vc_worker_try_acquire_slot('ps5', 30);
            if ($vcSlotFp === null) {
                if (count($cfg['pool']) === 0 || !function_exists('curl_init')) {
                    vc_relay_text(503, 'busy', ['Retry-After' => '5']);
                }
            } else {
                $vcCanRun = true;
            }
        }
    }
    if ($vcCanRun) {
        $asavKeys = vc_asav_load_keys();
        $vcInZip = VC_RELAY_TMP_DIR . DIRECTORY_SEPARATOR . 'vc_in_' . $reqId . '.zip';
        $tmpFiles[] = $vcInZip;
        $packed = false;
        $vcParams = [];
        if ($op === 'decrypt') {
            $packed = vc_worker_pack_stored_zip($inPath, $name, $vcInZip);
            $vcParams = ['include_sce_sys' => true];
        } elseif ($op === 'encrypt') {
            if ($asavKeys !== null) {
                $packed = vc_asav_encode_zip_to_stored($inPath, $vcInZip, $asavKeys);
            } else {
                // Without gtavi_keys.json on the server, we cannot encode JSAV + chives.dat -> ASAV;
                // skip straight to 503 failover if chives.dat is present so GarlicSaves/Velocity handles it cleanly.
                $hasChivesDat = false;
                $ztmp = new ZipArchive();
                if ($ztmp->open($inPath) === true) {
                    for ($zi = 0; $zi < $ztmp->numFiles; $zi++) {
                        $zn = (string)$ztmp->getNameIndex($zi);
                        if (basename($zn) === 'chives.dat') {
                            $hasChivesDat = true;
                            break;
                        }
                    }
                    $ztmp->close();
                }
                $packed = $hasChivesDat ? false : vc_worker_repack_stored_zip($inPath, $vcInZip);
            }
            $vcParams = ['account_id' => $account];
        } else {
            $packed = vc_worker_pack_stored_zip($inPath, $name, $vcInZip);
            $vcParams = ['account_id' => $account];
        }
        if ($packed) {
            if ($wantAsync) {
                $pollToken = bin2hex(random_bytes(16));
                $vcJobId = vc_worker_enqueue_job('ps5', $op, $vcParams, $vcInZip, [
                    'poll_token' => $pollToken,
                    'client_bytes' => $totalBytes,
                    'client_ver' => (string)$VC_RELAY_METRIC['ver'],
                    'started_at' => (float)$VC_RELAY_METRIC['start'],
                ]);
                @unlink($vcInZip);
                @unlink($inPath);
                if ($vcJobId !== null) {
                    $pos = vc_worker_queue_position($vcJobId, 'ps5');
                    vc_relay_clear_buffers();
                    http_response_code(202);
                    header('Date: ' . gmdate('D, d M Y H:i:s') . ' GMT');
                    header('X-VC-Backend: vice-worker');
                    header('Content-Type: application/json; charset=utf-8');
                    echo json_encode([
                        'job_id' => $vcJobId,
                        'poll_token' => $pollToken,
                        'status' => 'queued',
                        'position' => $pos,
                        'poll_ms' => 1500,
                    ], JSON_UNESCAPED_SLASHES);
                    exit;
                }
            } else {
                $vcJobId = vc_worker_enqueue_job('ps5', $op, $vcParams, $vcInZip);
                @unlink($vcInZip);
                if ($vcJobId !== null) {
                    $vcRes = vc_worker_wait_job($vcJobId, 78.0);
                if ($vcRes['ok'] && is_file($vcRes['result_path'])) {
                    $resZipPath = VC_RELAY_TMP_DIR . DIRECTORY_SEPARATOR . 'res_' . $reqId . '.zip';
                    $tmpFiles[] = $resZipPath;
                    $copied = @copy($vcRes['result_path'], $resZipPath);
                    vc_worker_cleanup_job($vcJobId);
                    if ($copied && is_file($resZipPath)) {
                        $VC_RELAY_METRIC['pool'] = trim((string)($vcRes['worker_ip'] ?? '')) ?: trim((string)($vcRes['worker_node'] ?? '')) ?: 'vice-worker';
                        if ($op === 'decrypt') {
                            if ($asavKeys !== null) {
                                vc_asav_decode_zip_inplace($resZipPath, $asavKeys);
                            }
                            $dlSize = (int)filesize($resZipPath);
                            $fh = @fopen($resZipPath, 'rb');
                            $magic = $fh ? fread($fh, 2) : '';
                            if ($fh) @fclose($fh);
                            if ($magic === 'PK' && $dlSize >= 22) {
                                @unlink($inPath);
                                vc_relay_record_metric(200, 'ok');
                                vc_relay_clear_buffers();
                                http_response_code(200);
                                header('Date: ' . gmdate('D, d M Y H:i:s') . ' GMT');
                                header('X-VC-Backend: vice-worker');
                                header('Content-Type: application/zip');
                                header('Content-Length: ' . $dlSize);
                                readfile($resZipPath);
                                exit;
                            }
                        } else {
                            $zip = new ZipArchive();
                            if ($zip->open($resZipPath) === true) {
                                $entryIndex = null;
                                $fileCount = 0;
                                for ($i = 0; $i < $zip->numFiles; $i++) {
                                    $stInfo = $zip->statIndex($i);
                                    $en = is_array($stInfo) ? (string)($stInfo['name'] ?? '') : '';
                                    if ($en !== '' && !str_ends_with($en, '/')) {
                                        $fileCount++;
                                        $entryIndex = $i;
                                    }
                                }
                                if ($fileCount === 1 && $entryIndex !== null) {
                                    $outBinPath = VC_RELAY_TMP_DIR . DIRECTORY_SEPARATOR . 'out_' . $reqId . '.bin';
                                    $tmpFiles[] = $outBinPath;
                                    $zStream = $zip->getStream($zip->getNameIndex($entryIndex));
                                    $outDst = @fopen($outBinPath, 'wb');
                                    $outBytes = 0;
                                    if ($zStream && $outDst) {
                                        while (!feof($zStream)) {
                                            $chunk = fread($zStream, 262144);
                                            if ($chunk === false) break;
                                            $len = strlen($chunk);
                                            if ($len > 0) {
                                                $outBytes += $len;
                                                fwrite($outDst, $chunk);
                                            }
                                        }
                                    }
                                    if (is_resource($zStream)) @fclose($zStream);
                                    if (is_resource($outDst)) @fclose($outDst);
                                    $zip->close();
                                    @unlink($resZipPath);
                                    if ($outBytes >= 0x1000) {
                                        $fh = @fopen($outBinPath, 'rb');
                                        $head = $fh ? fread($fh, 2) : '';
                                        if ($fh) @fclose($fh);
                                        if ($head !== 'PK') {
                                            @unlink($inPath);
                                            vc_relay_record_metric(200, 'ok');
                                            vc_relay_clear_buffers();
                                            http_response_code(200);
                                            header('Date: ' . gmdate('D, d M Y H:i:s') . ' GMT');
                                            header('X-VC-Backend: vice-worker');
                                            header('Content-Type: application/octet-stream');
                                            header('Content-Length: ' . $outBytes);
                                            readfile($outBinPath);
                                            exit;
                                        }
                                    }
                                } else {
                                    $zip->close();
                                }
                            }
                        }
                    }
                } else {
                    vc_worker_cleanup_job($vcJobId);
                    $vcErr = (string)($vcRes['error'] ?? '');
                    vc_relay_log_err('vc_worker_crypt_fallback', ['op' => $op, 'status' => $vcRes['status'], 'err' => $vcErr]);
                    if ($asavKeys !== null && $vcRes['status'] === 'failed' && preg_match('/copy files into pfs|out of space|missing or truncated/i', $vcErr)) {
                        vc_worker_release_slot($vcSlotFp);
                        vc_relay_text(422, 'pfs_full');
                    }
                }
            }
            }
        }
        vc_worker_release_slot($vcSlotFp);
    }

    if (count($cfg['pool']) === 0 || !function_exists('curl_init')) {
        vc_relay_text(503, 'unavailable');
    }

    $slotFp = vc_relay_acquire_pool_slot($cfg['pool']);
    if ($slotFp === null) {
        vc_relay_text(503, 'busy', ['Retry-After' => '5']);
    }
    $be = $slotFp['backend'];
    $VC_RELAY_METRIC['pool'] = $be['label'];
    $inflight = vc_relay_inflight_start('s_' . $reqId, 'save', $op, 'submitting', $totalBytes, $VC_RELAY_METRIC['ver'], (int)$slotFp['slot'], $be['label']);

    if ($op === 'decrypt') {
        $fields = [
            'operation' => 'decrypt',
            'include_sce_sys' => 'true',
            'platform' => 'ps5',
            'files' => new CURLFile($inPath, 'application/octet-stream', $name),
        ];
    } elseif ($op === 'encrypt') {
        $fields = [
            'operation' => 'encrypt',
            'account_id' => $account,
            'platform' => 'ps5',
            'files' => new CURLFile($inPath, 'application/zip', 'workspace.zip'),
        ];
    } else {
        $fields = [
            'operation' => 'resign',
            'account_id' => $account,
            'platform' => 'ps5',
            'files' => new CURLFile($inPath, 'application/octet-stream', $name),
        ];
    }

    $sub = vc_garlic_request('POST', '/api/v1/jobs', $be['key'], $be['install_id'], $fields, 60);
    // Automatic cross-key failover if this key hit 429/502/503 and another pooled backend has free slots
    if (!$sub['ok'] && in_array($sub['code'], [429, 502, 503], true) && count($cfg['pool']) > 1) {
        $altSlot = vc_relay_acquire_pool_slot($cfg['pool'], [$be['id']]);
        if ($altSlot !== null) {
            vc_relay_release_slot($slotFp);
            $slotFp = $altSlot;
            $be = $slotFp['backend'];
            $VC_RELAY_METRIC['pool'] = $be['label'];
            vc_relay_inflight_stage($inflight, 'submitting', (int)$slotFp['slot'], null, $be['label']);
            $sub = vc_garlic_request('POST', '/api/v1/jobs', $be['key'], $be['install_id'], $fields, 60);
        }
    }
    @unlink($inPath); // input uploaded; remove immediately

    if ($sub['code'] === 429) {
        vc_relay_text(503, 'busy', ['Retry-After' => (string)vc_garlic_retry_after($sub['headers'], 10)]);
    }
    if ($sub['code'] === 400 || $sub['code'] === 422) {
        vc_relay_text(422, 'bad_save');
    }
    if (!$sub['ok']) {
        vc_relay_log_err('crypt_submit_failed', ['pool' => $be['label'], 'op' => $op, 'code' => $sub['code'], 'err' => $sub['error'], 'bytes' => $totalBytes]);
        vc_relay_text(502, 'upstream_failed');
    }

    $subJson = json_decode($sub['body'], true);
    $jobId = is_array($subJson) ? trim((string)($subJson['job_id'] ?? '')) : '';
    if ($jobId === '' || !preg_match('/^[A-Za-z0-9_-]{4,128}$/', $jobId)) {
        vc_relay_log_err('crypt_bad_jobid', ['pool' => $be['label'], 'op' => $op, 'code' => $sub['code']]);
        vc_relay_text(502, 'bad_upstream');
    }

    // Stay comfortably under Cloudflare's 100s origin read timeout (HTTP 524) so clients get a clean 504 timeout.
    vc_relay_inflight_stage($inflight, 'polling');
    $deadline = microtime(true) + 82.0;
    $waited = 0.0;
    $subSt = is_array($subJson) ? strtolower((string)($subJson['status'] ?? '')) : '';
    $done = ($subSt === 'done');
    if ($subSt === 'failed') {
        vc_relay_text(422, 'job_failed');
    }
    while (!$done && microtime(true) < $deadline) {
        if (connection_aborted()) {
            exit;
        }
        $sleepSec = ($waited < 10.0) ? 1.0 : (($waited < 45.0) ? 2.0 : 3.0);
        usleep((int)($sleepSec * 1000000));
        $waited += $sleepSec;

        $poll = vc_garlic_request('GET', '/api/v1/jobs/' . rawurlencode($jobId), $be['key'], $be['install_id'], null, 15);
        if ($poll['code'] === 429) {
            vc_relay_text(503, 'busy', ['Retry-After' => (string)vc_garlic_retry_after($poll['headers'], 10)]);
        }
        if (!$poll['ok']) {
            continue;
        }
        $info = json_decode($poll['body'], true);
        $st = is_array($info) ? strtolower((string)($info['status'] ?? '')) : '';
        if ($st === 'done') {
            $done = true;
            break;
        }
        if ($st === 'failed') {
            vc_relay_text(422, 'job_failed');
        }
    }
    if (!$done) {
        vc_relay_log_err('crypt_timeout', ['pool' => $be['label'], 'op' => $op, 'waited' => round($waited, 1)]);
        vc_relay_text(504, 'timeout');
    }

    vc_relay_inflight_stage($inflight, 'downloading');
    $resZipPath = VC_RELAY_TMP_DIR . DIRECTORY_SEPARATOR . 'res_' . $reqId . '.zip';
    $tmpFiles[] = $resZipPath;

    $dl = vc_garlic_request('GET', '/api/v1/jobs/' . rawurlencode($jobId) . '/result', $be['key'], $be['install_id'], null, 60, $resZipPath);
    clearstatcache(true, $resZipPath);
    $dlSize = is_file($resZipPath) ? (int)filesize($resZipPath) : 0;
    if (!$dl['ok'] || $dlSize < 22) {
        vc_relay_log_err('crypt_result_failed', ['pool' => $be['label'], 'op' => $op, 'code' => $dl['code'], 'err' => $dl['error'], 'size' => $dlSize]);
        vc_relay_text(502, 'bad_result');
    }

    if ($op === 'decrypt') {
        $fh = @fopen($resZipPath, 'rb');
        $magic = $fh ? fread($fh, 2) : '';
        if ($fh) {
            @fclose($fh);
        }
        if ($magic !== 'PK') {
            vc_relay_log_err('crypt_result_not_zip', ['op' => $op, 'size' => $dlSize]);
            vc_relay_text(502, 'bad_result');
        }
        vc_relay_record_metric(200, 'ok');
        vc_relay_clear_buffers();
        http_response_code(200);
        header('Date: ' . gmdate('D, d M Y H:i:s') . ' GMT');
        header('Content-Type: application/zip');
        header('Content-Length: ' . $dlSize);
        readfile($resZipPath);
        exit;
    }

    // encrypt / resign: GarlicSaves returns a ZIP wrapping a single save image; RelayCrypto expects the raw image bytes
    $zip = new ZipArchive();
    if ($zip->open($resZipPath) !== true) {
        vc_relay_text(502, 'bad_result');
    }
    $entryIndex = null;
    $fileCount = 0;
    for ($i = 0; $i < $zip->numFiles; $i++) {
        $stInfo = $zip->statIndex($i);
        if (!is_array($stInfo)) {
            continue;
        }
        $en = (string)($stInfo['name'] ?? '');
        if ($en === '' || str_ends_with($en, '/')) {
            continue;
        }
        $fileCount++;
        $entryIndex = $i;
    }
    if ($fileCount !== 1 || $entryIndex === null) {
        $zip->close();
        vc_relay_text(502, 'bad_result');
    }

    $outBinPath = VC_RELAY_TMP_DIR . DIRECTORY_SEPARATOR . 'out_' . $reqId . '.bin';
    $tmpFiles[] = $outBinPath;
    $zStream = $zip->getStream($zip->getNameIndex($entryIndex));
    $outDst = @fopen($outBinPath, 'wb');
    if (!$zStream || !$outDst) {
        if (is_resource($zStream)) {
            @fclose($zStream);
        }
        if (is_resource($outDst)) {
            @fclose($outDst);
        }
        $zip->close();
        vc_relay_text(502, 'bad_result');
    }
    $outBytes = 0;
    while (!feof($zStream)) {
        $chunk = fread($zStream, 262144);
        if ($chunk === false) {
            break;
        }
        $len = strlen($chunk);
        if ($len > 0) {
            $outBytes += $len;
            if ($outBytes > VC_RELAY_MAX_UPLOAD) {
                @fclose($zStream);
                @fclose($outDst);
                $zip->close();
                vc_relay_text(502, 'bad_result');
            }
            fwrite($outDst, $chunk);
        }
    }
    @fclose($zStream);
    @fclose($outDst);
    $zip->close();
    @unlink($resZipPath);

    if ($outBytes < 0x1000) {
        vc_relay_text(502, 'bad_result');
    }
    $fh = @fopen($outBinPath, 'rb');
    $head = $fh ? fread($fh, 2) : '';
    if ($fh) {
        @fclose($fh);
    }
    if ($head === 'PK') {
        vc_relay_text(502, 'bad_result');
    }

    vc_relay_record_metric(200, 'ok');
    vc_relay_clear_buffers();
    http_response_code(200);
    header('Date: ' . gmdate('D, d M Y H:i:s') . ' GMT');
    header('Content-Type: application/octet-stream');
    header('Content-Length: ' . $outBytes);
    readfile($outBinPath);
    exit;
}

vc_relay_text(404, 'not_found');
