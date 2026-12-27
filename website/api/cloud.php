<?php
declare(strict_types=1);

/**
 * Vice Custom Cloud Backup API (https://vicecustom.net/api/cloud/*)
 *
 * Zero-account, Vault-Key isolated encrypted PS5 save backups stored on Shock Hosting
 * under VC_CACHE_DIR/vc_cloud/ (blocked from direct web access by .htaccess).
 *
 * Security invariants:
 *   - Every request requires an official Vice Custom client (X-VC-Client + X-VC-Protocol),
 *     passes Relay Guard (min_version, HWID ban, Ed25519 Signed Session Ticket + X-VC-Nonce).
 *   - Vaults are isolated by SHA-256(vault_key); raw vault keys are NEVER stored on disk.
 *   - Only encrypted PS5 save bundles (ZIP, <= 128 MiB per backup) are accepted.
 *   - Unlimited backups per vault by default (no artificial slot cap).
 *
 * Routes (via .htaccess -> api/cloud.php?route=...):
 *   GET  /api/cloud/list               -> list backups in this vault
 *   POST /api/cloud/upload             -> upload a new backup bundle (raw ZIP body + metadata headers)
 *   GET  /api/cloud/download?id=<hex>  -> stream backup ZIP back to Vice Custom
 *   POST /api/cloud/delete             -> delete a backup by id
 */

require_once __DIR__ . '/../includes/config.php';
require_once __DIR__ . '/../includes/relay_live.php';
require_once __DIR__ . '/../includes/relay_guard.php';
require_once __DIR__ . '/../includes/vc_worker_queue.php';

@ini_set('display_errors', '0');
@ini_set('html_errors', '0');

$secretFile = __DIR__ . '/../includes/garlic_secret.php';
if (is_file($secretFile)) {
    require_once $secretFile;
}

const VC_CLOUD_DIR        = VC_CACHE_DIR . DIRECTORY_SEPARATOR . 'vc_cloud';
const VC_CLOUD_MAX_BYTES  = 128 * 1024 * 1024; // 128 MiB per backup bundle
const VC_CLOUD_TIME_WIN   = 90;

header('Cache-Control: no-store, no-cache, must-revalidate');
header('X-LiteSpeed-Cache-Control: no-cache');
header('X-Robots-Tag: noindex, nofollow');

function vc_cloud_clear(): void
{
    while (ob_get_level() > 0) {
        @ob_end_clean();
    }
}

function vc_cloud_json(int $status, array $data): never
{
    vc_cloud_clear();
    http_response_code($status);
    header('Date: ' . gmdate('D, d M Y H:i:s') . ' GMT');
    header('Content-Type: application/json; charset=utf-8');
    echo json_encode($data, JSON_UNESCAPED_SLASHES);
    exit;
}

function vc_cloud_text(int $status, string $code): never
{
    vc_cloud_clear();
    http_response_code($status);
    header('Date: ' . gmdate('D, d M Y H:i:s') . ' GMT');
    header('Content-Type: text/plain; charset=ascii');
    echo $code;
    exit;
}

function vc_cloud_header(string $name): string
{
    $k = 'HTTP_' . strtoupper(str_replace('-', '_', $name));
    if (isset($_SERVER[$k])) {
        return trim((string)$_SERVER[$k]);
    }
    if (function_exists('getallheaders')) {
        $low = strtolower($name);
        foreach (getallheaders() as $hk => $hv) {
            if (strtolower((string)$hk) === $low) {
                return trim((string)$hv);
            }
        }
    }
    return '';
}

function vc_cloud_client_ip(): string
{
    $cf = trim((string)($_SERVER['HTTP_CF_CONNECTING_IP'] ?? ''));
    if ($cf !== '' && filter_var($cf, FILTER_VALIDATE_IP)) {
        return $cf;
    }
    return trim((string)($_SERVER['REMOTE_ADDR'] ?? '0.0.0.0')) ?: '0.0.0.0';
}

function vc_cloud_tokens(): array
{
    $raw = defined('VC_RELAY_TOKENS') && is_array(VC_RELAY_TOKENS) ? VC_RELAY_TOKENS : [];
    $out = [];
    foreach ($raw as $t) {
        $s = strtolower(trim((string)$t));
        if (preg_match('/^[0-9a-f]{64}$/', $s)) {
            $out[] = $s;
        }
    }
    return $out;
}

function vc_cloud_clean_vault_key(string $rawKey): string
{
    $k = strtoupper(preg_replace('/[^A-Za-z0-9-]/', '', trim($rawKey)) ?? '');
    if (strlen($k) < 16 || strlen($k) > 64) {
        return '';
    }
    return $k;
}

/**
 * Return the 32-hex server-side vault directory ID (never stores the raw key on disk).
 */
function vc_cloud_vault_id(string $cleanKey): string
{
    if ($cleanKey === '') {
        return '';
    }
    return substr(hash_hmac('sha256', 'vc-cloud-vault-v1|' . $cleanKey, vc_guard_master_key()), 0, 32);
}

function vc_cloud_vault_dir(string $vaultId): string
{
    if (!is_dir(VC_CLOUD_DIR)) {
        @mkdir(VC_CLOUD_DIR, 0755, true);
    }
    $dir = VC_CLOUD_DIR . DIRECTORY_SEPARATOR . $vaultId;
    if (!is_dir($dir)) {
        @mkdir($dir, 0755, true);
    }
    return $dir;
}

function vc_cloud_read_index(string $vaultDir): array
{
    $idxFile = $vaultDir . DIRECTORY_SEPARATOR . 'index.json';
    if (!is_file($idxFile)) {
        return [];
    }
    $raw = @file_get_contents($idxFile);
    $dec = is_string($raw) && $raw !== '' ? json_decode($raw, true) : null;
    if (!is_array($dec)) {
        return [];
    }
    $clean = [];
    foreach ($dec as $item) {
        if (!is_array($item) || empty($item['id'])) {
            continue;
        }
        $bid = (string)$item['id'];
        if (!preg_match('/^[a-f0-9]{16,32}$/', $bid)) {
            continue;
        }
        if (!is_file($vaultDir . DIRECTORY_SEPARATOR . $bid . '.zip')) {
            continue;
        }
        $clean[] = $item;
    }
    usort($clean, static fn(array $a, array $b): int => ((int)($b['created_at'] ?? 0)) <=> ((int)($a['created_at'] ?? 0)));
    return $clean;
}

function vc_cloud_write_index(string $vaultDir, array $items): void
{
    $idxFile = $vaultDir . DIRECTORY_SEPARATOR . 'index.json';
    $fp = @fopen($idxFile, 'c+');
    if (!$fp) {
        return;
    }
    if (@flock($fp, LOCK_EX)) {
        ftruncate($fp, 0);
        rewind($fp);
        fwrite($fp, json_encode(array_values($items), JSON_UNESCAPED_SLASHES | JSON_PRETTY_PRINT));
        @fflush($fp);
        @flock($fp, LOCK_UN);
    }
    @fclose($fp);
}

// ------------------------------------------------------------------ RFC 6238 TOTP (Google Authenticator)

function vc_cloud_b32_encode(string $bytes): string
{
    $alpha = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
    $bits = '';
    for ($i = 0, $n = strlen($bytes); $i < $n; $i++) {
        $bits .= str_pad(decbin(ord($bytes[$i])), 8, '0', STR_PAD_LEFT);
    }
    $out = '';
    for ($i = 0, $n = strlen($bits); $i < $n; $i += 5) {
        $chunk = substr($bits, $i, 5);
        if (strlen($chunk) < 5) {
            $chunk = str_pad($chunk, 5, '0', STR_PAD_RIGHT);
        }
        $out .= $alpha[bindec($chunk)];
    }
    return $out;
}

function vc_cloud_b32_decode(string $b32): string
{
    $alpha = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
    $b32 = strtoupper(preg_replace('/[^A-Z2-7]/', '', $b32) ?? '');
    $bits = '';
    for ($i = 0, $n = strlen($b32); $i < $n; $i++) {
        $pos = strpos($alpha, $b32[$i]);
        if ($pos === false) {
            return '';
        }
        $bits .= str_pad(decbin($pos), 5, '0', STR_PAD_LEFT);
    }
    $out = '';
    for ($i = 0, $n = strlen($bits) - 7; $i <= $n; $i += 8) {
        $out .= chr(bindec(substr($bits, $i, 8)));
    }
    return $out;
}

function vc_cloud_totp_code(string $secretB32, int $step): string
{
    $key = vc_cloud_b32_decode($secretB32);
    if ($key === '') {
        return '';
    }
    $binCounter = pack('N*', 0) . pack('N*', $step);
    $hash = hash_hmac('sha1', $binCounter, $key, true);
    $off = ord($hash[19]) & 0x0f;
    $num = ((ord($hash[$off]) & 0x7f) << 24)
        | ((ord($hash[$off + 1]) & 0xff) << 16)
        | ((ord($hash[$off + 2]) & 0xff) << 8)
        | (ord($hash[$off + 3]) & 0xff);
    return str_pad((string)($num % 1000000), 6, '0', STR_PAD_LEFT);
}

function vc_cloud_totp_verify(string $secretB32, string $code): bool
{
    $clean = preg_replace('/\D/', '', trim($code)) ?? '';
    if (strlen($clean) !== 6) {
        return false;
    }
    $step = (int)floor(time() / 30);
    for ($d = -1; $d <= 1; $d++) {
        $exp = vc_cloud_totp_code($secretB32, $step + $d);
        if ($exp !== '' && hash_equals($exp, $clean)) {
            return true;
        }
    }
    return false;
}

function vc_cloud_read_totp(string $vaultDir): array
{
    $p = $vaultDir . DIRECTORY_SEPARATOR . 'totp.json';
    if (!is_file($p)) {
        return ['enabled' => false, 'secret' => ''];
    }
    $dec = json_decode((string)@file_get_contents($p), true);
    if (!is_array($dec)) {
        return ['enabled' => false, 'secret' => ''];
    }
    return [
        'enabled' => !empty($dec['enabled']) && !empty($dec['secret']),
        'secret'  => (string)($dec['secret'] ?? ''),
    ];
}

function vc_cloud_write_totp(string $vaultDir, array $state): void
{
    $p = $vaultDir . DIRECTORY_SEPARATOR . 'totp.json';
    @file_put_contents($p, json_encode($state, JSON_UNESCAPED_SLASHES), LOCK_EX);
}

function vc_cloud_encrypt_key(string $plain): string
{
    if (!function_exists('openssl_encrypt')) {
        return '';
    }
    $iv = random_bytes(12);
    $tag = '';
    $ct = openssl_encrypt($plain, 'aes-256-gcm', vc_guard_master_key(), OPENSSL_RAW_DATA, $iv, $tag);
    if (!is_string($ct) || $ct === '') {
        return '';
    }
    return base64_encode($iv . $tag . $ct);
}

function vc_cloud_decrypt_key(string $blob): string
{
    if ($blob === '' || !function_exists('openssl_decrypt')) {
        return '';
    }
    $raw = base64_decode($blob, true);
    if (!is_string($raw) || strlen($raw) <= 28) {
        return '';
    }
    $iv  = substr($raw, 0, 12);
    $tag = substr($raw, 12, 16);
    $ct  = substr($raw, 28);
    $pt  = openssl_decrypt($ct, 'aes-256-gcm', vc_guard_master_key(), OPENSSL_RAW_DATA, $iv, $tag);
    return is_string($pt) ? $pt : '';
}

function vc_cloud_require_totp_if_enabled(string $vaultDir, string $code): void
{
    $t = vc_cloud_read_totp($vaultDir);
    if (!$t['enabled']) {
        return;
    }
    if (trim($code) === '') {
        vc_cloud_text(401, 'totp_required');
    }
    if (!vc_cloud_totp_verify($t['secret'], $code)) {
        vc_cloud_text(403, 'bad_totp');
    }
}

// ------------------------------------------------------------------ auth & guard

$route = strtolower(trim((string)($_GET['route'] ?? '')));
if ($route === '') {
    $uriPath = (string)parse_url((string)($_SERVER['REQUEST_URI'] ?? ''), PHP_URL_PATH);
    if (preg_match('#/api/cloud/(list|upload|download|delete|totp|recover)/?$#i', $uriPath, $m)) {
        $route = strtolower($m[1]);
    }
}
$method = strtoupper((string)($_SERVER['REQUEST_METHOD'] ?? 'GET'));

if (!in_array($route, ['list', 'upload', 'download', 'delete', 'totp', 'recover'], true)) {
    vc_cloud_text(404, 'not_found');
}

$tokens = vc_cloud_tokens();
if (count($tokens) === 0) {
    vc_cloud_text(503, 'off');
}

$guardCfg   = vc_guard_load_cfg();
$clientIp   = vc_cloud_client_ip();
$clientHwid = vc_guard_clean_hwid(vc_cloud_header('X-VC-Hwid'));
$verHdr     = vc_cloud_header('X-SG-Ver');

if ($clientHwid !== '' && vc_guard_hwid_banned($clientHwid, $guardCfg)) {
    vc_guard_record_event($clientIp, $verHdr, 'cloud', true, 'hwid_banned', $clientHwid);
    vc_cloud_text(403, 'hwid_banned');
}
if (vc_guard_ip_banned($clientIp, $guardCfg)) {
    vc_guard_record_event($clientIp, $verHdr, 'cloud', true, 'ip_banned', $clientHwid);
    vc_cloud_text(403, 'ip_banned');
}
if (vc_cloud_header('X-VC-Client') !== 'vice-custom' || vc_cloud_header('X-VC-Protocol') !== VC_WORKER_PROTOCOL) {
    vc_guard_record_event($clientIp, $verHdr, 'cloud', true, 'vice_custom_required', $clientHwid);
    vc_cloud_text(403, 'vice_custom_required');
}
if (!vc_guard_version_allowed($verHdr, $guardCfg)) {
    vc_guard_record_event($clientIp, $verHdr, 'cloud', true, 'update_required', $clientHwid);
    vc_cloud_text(403, 'update_required');
}

$when       = vc_cloud_header('X-SG-Time');
$auth       = vc_cloud_header('X-SG-Auth');
$sessTicket = vc_cloud_header('X-VC-Session');
$sessCid    = vc_cloud_header('X-VC-Client-Id');
$reqNonce   = vc_cloud_header('X-VC-Nonce');
$vaultKey   = vc_cloud_header('X-VC-Vault');

if ($when === '' || !ctype_digit($when) || abs(time() - (int)$when) > VC_CLOUD_TIME_WIN) {
    vc_cloud_text(401, 'unauthorized');
}

$cleanVault = vc_cloud_clean_vault_key($vaultKey);
$vaultId = vc_cloud_vault_id($cleanVault);
if ($route !== 'recover' && $vaultId === '') {
    vc_cloud_text(400, 'bad_vault_key');
}

if ($sessTicket === '') {
    vc_guard_record_event($clientIp, $verHdr, 'cloud', true, 'ticket_required', $clientHwid);
    vc_cloud_text(403, 'ticket_required');
}
$tv = vc_guard_verify_ticket($sessTicket, $sessCid, $tokens);
if (!$tv['ok']) {
    vc_guard_record_event($clientIp, $verHdr, 'ticket', true, (string)$tv['code'], $clientHwid);
    vc_cloud_text((int)$tv['status'], (string)$tv['code']);
}
$ticketHwid = vc_guard_clean_hwid((string)($tv['payload']['hwid'] ?? ''));
$effHwid = $ticketHwid !== '' ? $ticketHwid : $clientHwid;
if ($effHwid !== '' && vc_guard_hwid_banned($effHwid, $guardCfg)) {
    vc_guard_record_event($clientIp, $verHdr, 'ticket', true, 'hwid_banned', $effHwid);
    vc_cloud_text(403, 'hwid_banned');
}
if (!vc_guard_consume_nonce('cloud_' . $route, $reqNonce)) {
    vc_guard_record_event($clientIp, $verHdr, 'ticket', true, 'replay_detected', $effHwid);
    vc_cloud_text(403, 'replay_detected');
}

$cleanNonce = strtolower(trim($reqNonce));

// Helper to verify HMAC for non-upload routes
function vc_cloud_check_sig(string $auth, string $msg, array $sessionKeys, string $ip, string $ver, string $hwid): void
{
    if (!vc_guard_verify_session_hmac($auth, $msg, $sessionKeys)) {
        vc_guard_record_event($ip, $ver, 'ticket', true, 'forbidden', $hwid);
        vc_cloud_text(403, 'forbidden');
    }
    vc_guard_record_event($ip, $ver, 'ticket', false, '', $hwid);
}

// ---- 6. POST /api/cloud/recover (recover a lost Vault Key using Google Authenticator 6-digit code)
if ($route === 'recover') {
    if ($method !== 'POST') {
        vc_cloud_text(405, 'method_not_allowed');
    }
    $raw = (string)file_get_contents('php://input', false, null, 0, 1024);
    $body = json_decode($raw, true);
    $code = is_array($body) ? (preg_replace('/\D/', '', (string)($body['code'] ?? '')) ?? '') : '';
    $hint = is_array($body) ? strtoupper(preg_replace('/[^A-Za-z0-9-]/', '', (string)($body['hint'] ?? '')) ?? '') : '';
    if (strlen($code) !== 6) {
        vc_cloud_text(400, 'bad_totp');
    }
    $sigMsg = "vc-cloud-v1\nrecover\n{$code}\n{$when}\n{$cleanNonce}";
    vc_cloud_check_sig($auth, $sigMsg, $tv['session_keys'], $clientIp, $verHdr, $effHwid);

    // Strict brute-force rate limit: max 5 recovery tries per 10 minutes per HWID/IP
    $rlDir = VC_CACHE_DIR . DIRECTORY_SEPARATOR . 'relay_rl';
    if (!is_dir($rlDir)) {
        @mkdir($rlDir, 0755, true);
    }
    $rlKey = $effHwid !== '' ? ('hw:' . $effHwid) : ('ip:' . $clientIp);
    $rlFile = $rlDir . DIRECTORY_SEPARATOR . hash('sha256', 'cloud_recover|' . $rlKey) . '.json';
    $fp = @fopen($rlFile, 'c+');
    if ($fp && @flock($fp, LOCK_EX)) {
        $now = time();
        $hits = json_decode((string)stream_get_contents($fp), true);
        $hits = is_array($hits) ? array_values(array_filter($hits, static fn($x): bool => ((int)$x) > ($now - 600))) : [];
        if (count($hits) >= 5) {
            @flock($fp, LOCK_UN);
            @fclose($fp);
            vc_cloud_text(429, 'rate_limited');
        }
        $hits[] = $now;
        ftruncate($fp, 0);
        rewind($fp);
        fwrite($fp, json_encode($hits));
        @flock($fp, LOCK_UN);
        @fclose($fp);
    }

    $matches = [];
    if (is_dir(VC_CLOUD_DIR)) {
        $vdirs = @scandir(VC_CLOUD_DIR);
        if (is_array($vdirs)) {
            foreach ($vdirs as $vd) {
                if (!preg_match('/^[a-f0-9]{32}$/', $vd)) {
                    continue;
                }
                $tp = VC_CLOUD_DIR . DIRECTORY_SEPARATOR . $vd . DIRECTORY_SEPARATOR . 'totp.json';
                if (!is_file($tp)) {
                    continue;
                }
                $dec = json_decode((string)@file_get_contents($tp), true);
                if (!is_array($dec) || empty($dec['enabled']) || empty($dec['secret']) || empty($dec['enc_key'])) {
                    continue;
                }
                if (vc_cloud_totp_verify((string)$dec['secret'], $code)) {
                    $vk = vc_cloud_decrypt_key((string)$dec['enc_key']);
                    if ($vk !== '' && ($hint === '' || str_contains($vk, $hint))) {
                        $matches[] = $vk;
                    }
                }
            }
        }
    }
    if (count($matches) === 0) {
        vc_cloud_text(404, 'no_matching_vault');
    }
    if (count($matches) > 1) {
        vc_cloud_text(409, 'multiple_matches');
    }
    vc_cloud_json(200, ['ok' => true, 'vault_key' => $matches[0]]);
}

$vaultDir = vc_cloud_vault_dir($vaultId);

// ---- 1. GET /api/cloud/list
if ($route === 'list') {
    if ($method !== 'GET') {
        vc_cloud_text(405, 'method_not_allowed');
    }
    $sigMsg = "vc-cloud-v1\nlist\n{$cleanVault}\n{$when}\n{$cleanNonce}";
    vc_cloud_check_sig($auth, $sigMsg, $tv['session_keys'], $clientIp, $verHdr, $effHwid);
    $items = vc_cloud_read_index($vaultDir);
    $totalBytes = 0;
    foreach ($items as $it) {
        $totalBytes += (int)($it['bytes'] ?? 0);
    }
    $totpInfo = vc_cloud_read_totp($vaultDir);
    vc_cloud_json(200, [
        'ok'           => true,
        'backups'      => $items,
        'count'        => count($items),
        'total_bytes'  => $totalBytes,
        'totp_enabled' => $totpInfo['enabled'],
    ]);
}

// ---- 2. POST /api/cloud/upload (raw ZIP body)
if ($route === 'upload') {
    if ($method !== 'POST') {
        vc_cloud_text(405, 'method_not_allowed');
    }
    @set_time_limit(240);
    $label   = substr(preg_replace('/[^\w\s.\-()\/]/u', '', vc_cloud_header('X-VC-Label')) ?? '', 0, 80);
    $account = preg_replace('/[^0-9A-Fa-f]/', '', vc_cloud_header('X-VC-Account')) ?? '';
    $titleId = strtoupper(preg_replace('/[^A-Za-z0-9]/', '', vc_cloud_header('X-VC-Title')) ?? '');
    $slots   = max(0, min(99, (int)vc_cloud_header('X-VC-Slots')));

    $backupId = bin2hex(random_bytes(10));
    $tmpPath  = $vaultDir . DIRECTORY_SEPARATOR . '.tmp_' . $backupId . '.zip';
    $dstPath  = $vaultDir . DIRECTORY_SEPARATOR . $backupId . '.zip';

    $inSrc = @fopen('php://input', 'rb');
    $inDst = @fopen($tmpPath, 'wb');
    if (!$inSrc || !$inDst) {
        if (is_resource($inSrc)) @fclose($inSrc);
        if (is_resource($inDst)) @fclose($inDst);
        @unlink($tmpPath);
        vc_cloud_text(500, 'io_error');
    }

    $ctx = hash_init('sha256');
    $totalBytes = 0;
    $head = '';
    while (!feof($inSrc)) {
        $chunk = fread($inSrc, 262144);
        if ($chunk === false) {
            break;
        }
        $len = strlen($chunk);
        if ($len === 0) {
            continue;
        }
        if (strlen($head) < 4) {
            $head .= substr($chunk, 0, 4 - strlen($head));
        }
        $totalBytes += $len;
        if ($totalBytes > VC_CLOUD_MAX_BYTES) {
            @fclose($inSrc);
            @fclose($inDst);
            @unlink($tmpPath);
            vc_cloud_text(413, 'too_large');
        }
        hash_update($ctx, $chunk);
        if (fwrite($inDst, $chunk) !== $len) {
            @fclose($inSrc);
            @fclose($inDst);
            @unlink($tmpPath);
            vc_cloud_text(500, 'io_error');
        }
    }
    @fclose($inSrc);
    @fclose($inDst);

    if ($totalBytes < 22 || substr($head, 0, 2) !== 'PK') {
        @unlink($tmpPath);
        vc_cloud_text(400, 'bad_bundle');
    }

    $digest = hash_final($ctx);
    $sigMsg = "vc-cloud-v1\nupload\n{$cleanVault}\n{$when}\n{$digest}\n{$cleanNonce}";
    if (!vc_guard_verify_session_hmac($auth, $sigMsg, $tv['session_keys'])) {
        @unlink($tmpPath);
        vc_guard_record_event($clientIp, $verHdr, 'ticket', true, 'forbidden', $effHwid);
        vc_cloud_text(403, 'forbidden');
    }
    vc_guard_record_event($clientIp, $verHdr, 'ticket', false, '', $effHwid);

    if (!@rename($tmpPath, $dstPath)) {
        @unlink($tmpPath);
        vc_cloud_text(500, 'io_error');
    }

    $entry = [
        'id'         => $backupId,
        'label'      => $label !== '' ? $label : ('PS5 Backup ' . gmdate('M j, H:i')),
        'account'    => strtolower($account),
        'title'      => $titleId !== '' ? $titleId : 'PPSA01547',
        'slots'      => $slots,
        'bytes'      => $totalBytes,
        'sha256'     => $digest,
        'created_at' => time(),
    ];
    $items = vc_cloud_read_index($vaultDir);
    array_unshift($items, $entry);
    vc_cloud_write_index($vaultDir, $items);

    vc_cloud_json(200, ['ok' => true, 'backup' => $entry]);
}

// ---- 3. GET /api/cloud/download?id=<20-hex>
if ($route === 'download') {
    if ($method !== 'GET') {
        vc_cloud_text(405, 'method_not_allowed');
    }
    $bid = strtolower(trim((string)($_GET['id'] ?? '')));
    if (!preg_match('/^[a-f0-9]{16,32}$/', $bid)) {
        vc_cloud_text(400, 'bad_id');
    }
    $sigMsg = "vc-cloud-v1\ndownload\n{$cleanVault}\n{$bid}\n{$when}\n{$cleanNonce}";
    vc_cloud_check_sig($auth, $sigMsg, $tv['session_keys'], $clientIp, $verHdr, $effHwid);
    vc_cloud_require_totp_if_enabled($vaultDir, vc_cloud_header('X-VC-Totp'));

    $path = $vaultDir . DIRECTORY_SEPARATOR . $bid . '.zip';
    if (!is_file($path)) {
        vc_cloud_text(404, 'not_found');
    }
    $size = (int)filesize($path);
    vc_cloud_clear();
    http_response_code(200);
    header('Date: ' . gmdate('D, d M Y H:i:s') . ' GMT');
    header('Content-Type: application/zip');
    header('Content-Length: ' . $size);
    header('Content-Disposition: attachment; filename="vc_cloud_' . $bid . '.zip"');
    readfile($path);
    exit;
}

// ---- 4. POST /api/cloud/delete
if ($route === 'delete') {
    if ($method !== 'POST') {
        vc_cloud_text(405, 'method_not_allowed');
    }
    $raw = (string)file_get_contents('php://input', false, null, 0, 1024);
    $body = json_decode($raw, true);
    $bid = is_array($body) ? strtolower(trim((string)($body['id'] ?? ''))) : '';
    if (!preg_match('/^[a-f0-9]{16,32}$/', $bid)) {
        vc_cloud_text(400, 'bad_id');
    }
    $sigMsg = "vc-cloud-v1\ndelete\n{$cleanVault}\n{$bid}\n{$when}\n{$cleanNonce}";
    vc_cloud_check_sig($auth, $sigMsg, $tv['session_keys'], $clientIp, $verHdr, $effHwid);
    vc_cloud_require_totp_if_enabled($vaultDir, vc_cloud_header('X-VC-Totp'));

    $path = $vaultDir . DIRECTORY_SEPARATOR . $bid . '.zip';
    if (is_file($path)) {
        @unlink($path);
    }
    $items = vc_cloud_read_index($vaultDir);
    $items = array_values(array_filter($items, static fn(array $x): bool => (string)($x['id'] ?? '') !== $bid));
    vc_cloud_write_index($vaultDir, $items);

    vc_cloud_json(200, ['ok' => true, 'deleted' => $bid, 'count' => count($items)]);
}

// ---- 5. POST /api/cloud/totp (setup / enable / disable Google Authenticator 2FA)
if ($route === 'totp') {
    if ($method !== 'POST') {
        vc_cloud_text(405, 'method_not_allowed');
    }
    $raw = (string)file_get_contents('php://input', false, null, 0, 2048);
    $body = json_decode($raw, true);
    $act = is_array($body) ? strtolower(trim((string)($body['action'] ?? ''))) : '';
    if (!in_array($act, ['setup', 'enable', 'disable'], true)) {
        vc_cloud_text(400, 'bad_action');
    }
    $sigMsg = "vc-cloud-v1\ntotp\n{$cleanVault}\n{$act}\n{$when}\n{$cleanNonce}";
    vc_cloud_check_sig($auth, $sigMsg, $tv['session_keys'], $clientIp, $verHdr, $effHwid);

    $cur = vc_cloud_read_totp($vaultDir);
    if ($act === 'setup') {
        $secret = vc_cloud_b32_encode(random_bytes(20));
        vc_cloud_write_totp($vaultDir, ['enabled' => false, 'pending_secret' => $secret, 'secret' => $cur['secret']]);
        // Include the full Vault Key in the Authenticator label so it's also saved right inside their Authenticator app!
        $label = rawurlencode('Vice Custom Cloud:' . $cleanVault);
        $uri = "otpauth://totp/{$label}?secret={$secret}&issuer=" . rawurlencode('Vice Custom Cloud') . '&digits=6&period=30';
        vc_cloud_json(200, ['ok' => true, 'secret' => $secret, 'otpauth_uri' => $uri]);
    }
    if ($act === 'enable') {
        $code = (string)($body['code'] ?? '');
        $p = $vaultDir . DIRECTORY_SEPARATOR . 'totp.json';
        $dec = is_file($p) ? json_decode((string)@file_get_contents($p), true) : null;
        $pending = is_array($dec) ? (string)($dec['pending_secret'] ?? '') : '';
        if ($pending === '') {
            vc_cloud_text(400, 'no_pending_setup');
        }
        if (!vc_cloud_totp_verify($pending, $code)) {
            vc_cloud_text(403, 'bad_totp');
        }
        vc_cloud_write_totp($vaultDir, [
            'enabled'    => true,
            'secret'     => $pending,
            'enc_key'    => vc_cloud_encrypt_key($cleanVault),
            'enabled_at' => time(),
        ]);
        vc_cloud_json(200, ['ok' => true, 'totp_enabled' => true]);
    }
    // disable
    $code = (string)($body['code'] ?? '');
    if ($cur['enabled'] && !vc_cloud_totp_verify($cur['secret'], $code)) {
        vc_cloud_text(403, 'bad_totp');
    }
    vc_cloud_write_totp($vaultDir, ['enabled' => false, 'secret' => '']);
    vc_cloud_json(200, ['ok' => true, 'totp_enabled' => false]);
}
