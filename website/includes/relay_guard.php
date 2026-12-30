<?php
declare(strict_types=1);

/**
 * Vice Custom Relay Guard & Cryptographic Session Handshake
 *
 * Implements Sony/Microsoft-style challenge-response verification and short-lived
 * server-signed session tickets so only official Vice Custom clients can submit jobs
 * to the PS5 relay queue:
 *
 *   1. Client calls GET /relay/challenge -> server returns a random challenge + ts
 *      signed by the server-only master secret (never leaves PHP).
 *   2. Client proves ownership of the build signing key via POST /relay/session with
 *      a fresh X-VC-Nonce + X-VC-Client-Id + build version.
 *   3. Server verifies the one-time challenge, build proof, min_version, and IP ban list,
 *      then issues a 15-minute server-signed session ticket (NOT IP-locked, so VPNs,
 *      Starlink, and mobile hotspots stay uninterrupted).
 *   4. Both sides derive an ephemeral per-session signing key from the ticket signature
 *      + challenge; every /relay/keys and /relay/crypt request includes a one-time
 *      X-VC-Nonce (replay-protected for 120s) and is guarded by per-IP concurrency
 *      and hourly caps to block third-party backend proxies.
 */

const VC_GUARD_CFG_FILE    = VC_CACHE_DIR . DIRECTORY_SEPARATOR . 'relay_guard_cfg.json';
const VC_GUARD_STATS_FILE  = VC_CACHE_DIR . DIRECTORY_SEPARATOR . 'relay_guard_stats.json';
const VC_GUARD_NONCE_DIR   = VC_CACHE_DIR . DIRECTORY_SEPARATOR . 'relay_nonces';
const VC_GUARD_IPLOCK_DIR  = VC_CACHE_DIR . DIRECTORY_SEPARATOR . 'relay_ip_locks';
const VC_GUARD_CH_TTL      = 60;   // challenge valid for 60s
const VC_GUARD_TICKET_TTL  = 900;  // session ticket valid for 15 minutes
const VC_GUARD_NONCE_TTL   = 120;  // replay cache window

$edSecretFile = __DIR__ . '/relay_ed25519_secret.php';
if (is_file($edSecretFile)) {
    require_once $edSecretFile;
}

/**
 * Sign a message with the server-only Ed25519 private seed (libsodium, constant-time).
 * Returns 128-hex signature or null if Ed25519 is not configured on this host.
 */
function vc_guard_ed25519_sign(string $msg): ?string
{
    if (!defined('VC_RELAY_ED25519_SEED') || !function_exists('sodium_crypto_sign_seed_keypair')) {
        return null;
    }
    $seedHex = strtolower(trim((string)VC_RELAY_ED25519_SEED));
    if (!preg_match('/^[0-9a-f]{64}$/', $seedHex)) {
        return null;
    }
    $seed = @hex2bin($seedHex);
    if ($seed === false || strlen($seed) !== 32) {
        return null;
    }
    $kp = sodium_crypto_sign_seed_keypair($seed);
    $sk = sodium_crypto_sign_secretkey($kp);
    $sig = sodium_crypto_sign_detached($msg, $sk);
    return bin2hex($sig);
}

function vc_guard_b64u_enc(string $raw): string
{
    return rtrim(strtr(base64_encode($raw), '+/', '-_'), '=');
}

function vc_guard_b64u_dec(string $s): ?string
{
    $pad = strlen($s) % 4;
    if ($pad > 0) {
        $s .= str_repeat('=', 4 - $pad);
    }
    $out = base64_decode(strtr($s, '-_', '+/'), true);
    return is_string($out) ? $out : null;
}

/**
 * Server-only master signing key (binary, 32 bytes).
 * Derived from unreadable server-side secrets in garlic_secret.php; NEVER leaves PHP.
 */
function vc_guard_master_key(): string
{
    if (defined('VC_RELAY_MASTER_SECRET') && is_string(VC_RELAY_MASTER_SECRET) && strlen(VC_RELAY_MASTER_SECRET) >= 16) {
        return hash('sha256', 'vc-guard-master-v1|' . VC_RELAY_MASTER_SECRET, true);
    }
    $seed = [];
    if (defined('VC_RELAY_ADMIN_SECRET') && is_string(VC_RELAY_ADMIN_SECRET)) {
        $seed[] = VC_RELAY_ADMIN_SECRET;
    }
    if (defined('VC_RELAY_TOKENS') && is_array(VC_RELAY_TOKENS)) {
        $seed[] = implode(',', array_map('strval', VC_RELAY_TOKENS));
    }
    $seed[] = __FILE__;
    return hash('sha256', 'vc-guard-master-v1|' . implode('|', $seed), true);
}

function vc_guard_default_cfg(): array
{
    return [
        'min_version'       => '',
        'require_ticket'    => true,
        'max_active_per_ip' => 0, // 0 = unlimited concurrent saves per IP
        'hourly_save_limit' => 0, // 0 = unlimited saves for Vice Custom users
        'banned_hwids'      => [],
        'banned_ips'        => [],
        'announcement'      => '',
        'announcement_id'   => '',
        'announcement_i18n' => [],
        'updated_at'        => 0,
    ];
}

function vc_guard_translate_announcement(string $text): array
{
    $text = trim($text);
    if ($text === '') {
        return [];
    }
    $targets = [
        'de'    => 'de',
        'nl'    => 'nl',
        'fr'    => 'fr',
        'es'    => 'es',
        'pt-BR' => 'pt',
        'it'    => 'it',
        'pl'    => 'pl',
        'ru'    => 'ru',
        'ar'    => 'ar',
        'ja'    => 'ja',
        'ko'    => 'ko',
        'zh-CN' => 'zh-CN',
    ];
    $out = [];
    if (!function_exists('curl_multi_init')) {
        return $out;
    }
    $mh = curl_multi_init();
    $handles = [];
    $q = rawurlencode($text);
    foreach ($targets as $code => $tl) {
        $ch = curl_init('https://translate.googleapis.com/translate_a/single?client=gtx&sl=en&tl=' . $tl . '&dt=t&q=' . $q);
        curl_setopt_array($ch, [
            CURLOPT_RETURNTRANSFER => true,
            CURLOPT_CONNECTTIMEOUT => 3,
            CURLOPT_TIMEOUT        => 5,
            CURLOPT_USERAGENT      => 'ViceCustom-Admin/1.0',
        ]);
        curl_multi_add_handle($mh, $ch);
        $handles[$code] = $ch;
    }
    $running = null;
    do {
        $status = curl_multi_exec($mh, $running);
        if ($running) {
            curl_multi_select($mh, 0.2);
        }
    } while ($running > 0 && $status === CURLM_OK);

    foreach ($handles as $code => $ch) {
        $http = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE);
        $body = curl_multi_getcontent($ch);
        curl_multi_remove_handle($mh, $ch);
        curl_close($ch);
        if ($http === 200 && is_string($body) && $body !== '') {
            $dec = json_decode($body, true);
            if (is_array($dec) && isset($dec[0]) && is_array($dec[0])) {
                $parts = [];
                foreach ($dec[0] as $seg) {
                    if (is_array($seg) && isset($seg[0]) && is_string($seg[0])) {
                        $parts[] = $seg[0];
                    }
                }
                $tr = trim(implode('', $parts));
                if ($tr !== '') {
                    $out[$code] = $tr;
                }
            }
        }
    }
    curl_multi_close($mh);
    return $out;
}

function vc_guard_load_cfg(): array
{
    $cfg = vc_guard_default_cfg();
    if (!is_file(VC_GUARD_CFG_FILE)) {
        return $cfg;
    }
    $raw = @file_get_contents(VC_GUARD_CFG_FILE);
    $dec = is_string($raw) && $raw !== '' ? json_decode($raw, true) : null;
    if (!is_array($dec)) {
        return $cfg;
    }
    if (isset($dec['min_version']) && is_string($dec['min_version'])) {
        $cfg['min_version'] = preg_replace('/[^0-9A-Za-z._-]/', '', trim($dec['min_version'])) ?? '';
    }
    if (isset($dec['require_ticket'])) {
        $cfg['require_ticket'] = (bool)$dec['require_ticket'];
    }
    if (isset($dec['max_active_per_ip'])) {
        $v = (int)$dec['max_active_per_ip'];
        $cfg['max_active_per_ip'] = ($v <= 0) ? 0 : min(10, $v);
    }
    if (isset($dec['hourly_save_limit'])) {
        $v = (int)$dec['hourly_save_limit'];
        $cfg['hourly_save_limit'] = ($v <= 0) ? 0 : min(500, $v);
    }
    if (isset($dec['banned_hwids']) && is_array($dec['banned_hwids'])) {
        $cleanH = [];
        foreach ($dec['banned_hwids'] as $hw) {
            $s = strtolower(trim((string)$hw));
            if (preg_match('/^[0-9a-f]{32}$/', $s)) {
                $cleanH[$s] = true;
            }
        }
        $cfg['banned_hwids'] = array_keys($cleanH);
    }
    if (isset($dec['banned_ips']) && is_array($dec['banned_ips'])) {
        $clean = [];
        foreach ($dec['banned_ips'] as $ip) {
            $s = trim((string)$ip);
            if ($s !== '' && filter_var($s, FILTER_VALIDATE_IP)) {
                $clean[$s] = true;
            }
        }
        $cfg['banned_ips'] = array_keys($clean);
    }
    if (isset($dec['announcement']) && is_string($dec['announcement'])) {
        $cfg['announcement'] = trim(substr($dec['announcement'], 0, 600));
    }
    if (isset($dec['announcement_id']) && is_string($dec['announcement_id'])) {
        $cfg['announcement_id'] = preg_replace('/[^0-9A-Za-z_-]/', '', trim($dec['announcement_id'])) ?? '';
    }
    if (isset($dec['announcement_i18n']) && is_array($dec['announcement_i18n'])) {
        $cleanI18n = [];
        foreach ($dec['announcement_i18n'] as $k => $v) {
            if (is_string($k) && is_string($v) && trim($v) !== '') {
                $cleanI18n[$k] = trim(substr($v, 0, 1200));
            }
        }
        $cfg['announcement_i18n'] = $cleanI18n;
    }
    $cfg['updated_at'] = (int)($dec['updated_at'] ?? 0);
    return $cfg;
}

function vc_guard_save_cfg(array $patch): array
{
    if (!is_dir(VC_CACHE_DIR)) {
        @mkdir(VC_CACHE_DIR, 0755, true);
    }
    $cur = vc_guard_load_cfg();
    if (array_key_exists('min_version', $patch)) {
        $v = trim((string)$patch['min_version']);
        $v = ltrim($v, 'vV');
        $cur['min_version'] = preg_replace('/[^0-9A-Za-z._-]/', '', substr($v, 0, 16)) ?? '';
    }
    if (array_key_exists('require_ticket', $patch)) {
        $cur['require_ticket'] = (bool)$patch['require_ticket'];
    }
    if (array_key_exists('max_active_per_ip', $patch)) {
        $v = (int)$patch['max_active_per_ip'];
        $cur['max_active_per_ip'] = ($v <= 0) ? 0 : min(10, $v);
    }
    if (array_key_exists('hourly_save_limit', $patch)) {
        $v = (int)$patch['hourly_save_limit'];
        $cur['hourly_save_limit'] = ($v <= 0) ? 0 : min(500, $v);
    }
    if (array_key_exists('banned_hwids', $patch) && is_array($patch['banned_hwids'])) {
        $cleanH = [];
        foreach ($patch['banned_hwids'] as $hw) {
            $s = strtolower(trim((string)$hw));
            if (preg_match('/^[0-9a-f]{32}$/', $s)) {
                $cleanH[$s] = true;
            }
        }
        $cur['banned_hwids'] = array_keys($cleanH);
    }
    if (array_key_exists('announcement', $patch)) {
        $txt = trim(str_replace("\r\n", "\n", (string)$patch['announcement']));
        if (function_exists('mb_substr')) {
            $txt = mb_substr($txt, 0, 600, 'UTF-8');
        } else {
            $txt = substr($txt, 0, 600);
        }
        if ($txt === '') {
            $cur['announcement'] = '';
            $cur['announcement_id'] = '';
            $cur['announcement_i18n'] = [];
        } elseif ($txt !== ($cur['announcement'] ?? '') || empty($cur['announcement_i18n'])) {
            $cur['announcement'] = $txt;
            $cur['announcement_id'] = substr(sha1($txt . '|' . time()), 0, 12);
            $cur['announcement_i18n'] = vc_guard_translate_announcement($txt);
        }
    }
    if (array_key_exists('banned_ips', $patch) && is_array($patch['banned_ips'])) {
        $clean = [];
        foreach ($patch['banned_ips'] as $ip) {
            $s = trim((string)$ip);
            if ($s !== '' && filter_var($s, FILTER_VALIDATE_IP)) {
                $clean[$s] = true;
            }
        }
        $cur['banned_ips'] = array_keys($clean);
    }
    $cur['updated_at'] = time();

    $fp = @fopen(VC_GUARD_CFG_FILE, 'c+');
    if ($fp) {
        if (@flock($fp, LOCK_EX)) {
            ftruncate($fp, 0);
            rewind($fp);
            fwrite($fp, json_encode($cur, JSON_UNESCAPED_SLASHES | JSON_PRETTY_PRINT));
            @fflush($fp);
            @flock($fp, LOCK_UN);
        }
        @fclose($fp);
    }
    return $cur;
}

function vc_guard_clean_hwid(string $hwid): string
{
    $s = strtolower(trim($hwid));
    return preg_match('/^[0-9a-f]{32}$/', $s) ? $s : '';
}

function vc_guard_hwid_banned(string $hwid, ?array $cfg = null): bool
{
    $h = vc_guard_clean_hwid($hwid);
    if ($h === '') {
        return false;
    }
    $cfg = $cfg ?? vc_guard_load_cfg();
    return in_array($h, $cfg['banned_hwids'] ?? [], true);
}

function vc_guard_ip_banned(string $ip, ?array $cfg = null): bool
{
    $cfg = $cfg ?? vc_guard_load_cfg();
    return in_array($ip, $cfg['banned_ips'] ?? [], true);
}

function vc_guard_version_allowed(string $ver, ?array $cfg = null): bool
{
    $cfg = $cfg ?? vc_guard_load_cfg();
    $min = trim((string)($cfg['min_version'] ?? ''));
    if ($min === '') {
        return true;
    }
    $clean = ltrim(trim($ver), 'vV');
    if ($clean === '' || !preg_match('/^\d+(\.\d+){1,3}/', $clean)) {
        return false;
    }
    return version_compare($clean, $min, '>=');
}

/**
 * Consume a one-time nonce (or challenge). Returns true if fresh, false if already seen.
 */
function vc_guard_consume_nonce(string $scope, string $nonce, int $ttl = VC_GUARD_NONCE_TTL): bool
{
    $nonce = strtolower(trim($nonce));
    if (!preg_match('/^[0-9a-f]{16,64}$/', $nonce)) {
        return false;
    }
    if (!is_dir(VC_GUARD_NONCE_DIR)) {
        @mkdir(VC_GUARD_NONCE_DIR, 0755, true);
    }
    $key = hash('sha256', $scope . '|' . $nonce);
    $path = VC_GUARD_NONCE_DIR . DIRECTORY_SEPARATOR . substr($key, 0, 24) . '.n';
    $now = time();

    // Opportunistic lightweight cleanup (~2% of calls)
    if (random_int(1, 50) === 1) {
        $files = @glob(VC_GUARD_NONCE_DIR . DIRECTORY_SEPARATOR . '*.n');
        if (is_array($files)) {
            $cutoff = $now - max(180, $ttl + 30);
            foreach ($files as $f) {
                $mt = @filemtime($f);
                if ($mt !== false && $mt < $cutoff) {
                    @unlink($f);
                }
            }
        }
    }

    if (is_file($path)) {
        $mt = @filemtime($path);
        if ($mt !== false && ($now - $mt) <= $ttl) {
            return false; // replay!
        }
        @unlink($path);
    }
    $fp = @fopen($path, 'x');
    if (!$fp) {
        return false; // race: another request just consumed it
    }
    @fwrite($fp, (string)$now);
    @fclose($fp);
    return true;
}

/**
 * Step 1: Issue a stateless server-signed challenge (valid for VC_GUARD_CH_TTL seconds).
 */
function vc_guard_issue_challenge(): array
{
    $challenge = bin2hex(random_bytes(16));
    $ts = time();
    $msg = "vc-ch-v1|{$challenge}|{$ts}";
    $sig = hash_hmac('sha256', $msg, vc_guard_master_key());
    $edSig = vc_guard_ed25519_sign($msg);
    $out = [
        'alg'       => $edSig !== null ? 'vc-ed25519-v1' : 'vc-handshake-v1',
        'challenge' => $challenge,
        'ts'        => $ts,
        'exp'       => $ts + VC_GUARD_CH_TTL,
        'sig'       => $sig,
    ];
    if ($edSig !== null) {
        $out['ed_sig'] = $edSig;
    }
    return $out;
}

/**
 * Step 2: Verify client proof over challenge + nonce + client_id + ver and mint a
 * 15-minute server-signed session ticket (NOT IP-locked).
 *
 * Returns ['ok' => true, 'ticket' => string, 'exp' => int, 'ttl' => int]
 *      or ['ok' => false, 'status' => int, 'code' => string].
 */
function vc_guard_exchange_session(array $req, array $tokens, array $cfg): array
{
    $challenge = strtolower(trim((string)($req['challenge'] ?? '')));
    $ts        = (int)($req['ts'] ?? 0);
    $chSig     = strtolower(trim((string)($req['ch_sig'] ?? '')));
    $proof     = strtolower(trim((string)($req['proof'] ?? '')));
    $clientId  = strtolower(trim((string)($req['client_id'] ?? '')));
    $hwid      = vc_guard_clean_hwid((string)($req['hwid'] ?? ''));
    $ver       = trim((string)($req['ver'] ?? ''));
    $nonce     = strtolower(trim((string)($req['nonce'] ?? '')));

    if ($hwid !== '' && vc_guard_hwid_banned($hwid, $cfg)) {
        return ['ok' => false, 'status' => 403, 'code' => 'hwid_banned'];
    }

    if (!preg_match('/^[0-9a-f]{32}$/', $challenge)
        || !preg_match('/^[0-9a-f]{64}$/', $chSig)
        || !preg_match('/^[0-9a-f]{64}$/', $proof)
        || !preg_match('/^[0-9a-f]{16,64}$/', $clientId)
        || !preg_match('/^[0-9a-f]{16,64}$/', $nonce)
    ) {
        return ['ok' => false, 'status' => 400, 'code' => 'bad_handshake'];
    }

    $now = time();
    if ($ts <= 0 || abs($now - $ts) > VC_GUARD_CH_TTL) {
        return ['ok' => false, 'status' => 401, 'code' => 'challenge_expired'];
    }

    $expectedChSig = hash_hmac('sha256', "vc-ch-v1|{$challenge}|{$ts}", vc_guard_master_key());
    if (!hash_equals($expectedChSig, $chSig)) {
        return ['ok' => false, 'status' => 403, 'code' => 'bad_challenge'];
    }

    if (!vc_guard_version_allowed($ver, $cfg)) {
        return ['ok' => false, 'status' => 403, 'code' => 'update_required'];
    }

    if (!vc_guard_consume_nonce('ch', $challenge, VC_GUARD_CH_TTL + 30)) {
        return ['ok' => false, 'status' => 403, 'code' => 'challenge_reused'];
    }

    $msg = "vc-session-v1\n{$challenge}\n{$ts}\n{$clientId}\n{$ver}\n{$nonce}";
    $matchedTokIdx = -1;
    foreach ($tokens as $idx => $tokHex) {
        $bin = @hex2bin($tokHex);
        if ($bin === false) {
            continue;
        }
        if (hash_equals(hash_hmac('sha256', $msg, $bin), $proof)) {
            $matchedTokIdx = $idx;
            break;
        }
    }
    if ($matchedTokIdx < 0) {
        return ['ok' => false, 'status' => 403, 'code' => 'forbidden'];
    }

    $exp = $now + VC_GUARD_TICKET_TTL;
    $payload = [
        'v'    => 1,
        'cid'  => $clientId,
        'hwid' => $hwid,
        'ver'  => substr(preg_replace('/[^0-9A-Za-z._-]/', '', $ver) ?? '', 0, 16),
        'ch'   => $challenge,
        'ti'   => $matchedTokIdx,
        'iat'  => $now,
        'exp'  => $exp,
        'jti'  => bin2hex(random_bytes(8)),
    ];
    $b64 = vc_guard_b64u_enc((string)json_encode($payload, JSON_UNESCAPED_SLASHES));
    $sig = hash_hmac('sha256', 'vc-ticket-v1|' . $b64, vc_guard_master_key());
    $edSig = vc_guard_ed25519_sign('vc-ticket-v1|' . $b64);
    $out = [
        'ok'     => true,
        'ticket' => 'vc1.' . $b64 . '.' . $sig,
        'exp'    => $exp,
        'ttl'    => VC_GUARD_TICKET_TTL,
    ];
    if ($edSig !== null) {
        $out['ed_sig'] = $edSig;
    }
    return $out;
}

/**
 * Verify a server-signed X-VC-Session ticket and derive its ephemeral per-session signing key (binary).
 * Returns ['ok' => true, 'payload' => array, 'sig' => string, 'session_keys' => string[]]
 *      or ['ok' => false, 'status' => int, 'code' => string].
 */
function vc_guard_verify_ticket(string $ticket, string $clientId, array $tokens): array
{
    $ticket = trim($ticket);
    if (!str_starts_with($ticket, 'vc1.')) {
        return ['ok' => false, 'status' => 401, 'code' => 'bad_session'];
    }
    $parts = explode('.', $ticket, 3);
    if (count($parts) !== 3 || !preg_match('/^[0-9a-f]{64}$/', $parts[2])) {
        return ['ok' => false, 'status' => 401, 'code' => 'bad_session'];
    }
    $expected = hash_hmac('sha256', 'vc-ticket-v1|' . $parts[1], vc_guard_master_key());
    if (!hash_equals($expected, $parts[2])) {
        return ['ok' => false, 'status' => 403, 'code' => 'bad_session'];
    }
    $raw = vc_guard_b64u_dec($parts[1]);
    $payload = is_string($raw) ? json_decode($raw, true) : null;
    if (!is_array($payload)) {
        return ['ok' => false, 'status' => 401, 'code' => 'bad_session'];
    }
    $now = time();
    $exp = (int)($payload['exp'] ?? 0);
    if ($exp < $now || $exp > $now + VC_GUARD_TICKET_TTL + 120) {
        return ['ok' => false, 'status' => 401, 'code' => 'session_expired'];
    }
    $cid = strtolower(trim((string)($payload['cid'] ?? '')));
    if ($cid === '' || !hash_equals($cid, strtolower(trim($clientId)))) {
        return ['ok' => false, 'status' => 403, 'code' => 'session_mismatch'];
    }
    $ch = strtolower(trim((string)($payload['ch'] ?? '')));
    if (!preg_match('/^[0-9a-f]{32}$/', $ch)) {
        return ['ok' => false, 'status' => 401, 'code' => 'bad_session'];
    }

    // Derive ephemeral per-session signing key(s) from configured tokens
    $sessionKeys = [];
    foreach ($tokens as $tokHex) {
        $bin = @hex2bin($tokHex);
        if ($bin === false) {
            continue;
        }
        $sessionKeys[] = hash_hmac('sha256', "vc-sk-v1\n{$parts[2]}\n{$ch}", $bin, true);
    }
    if (count($sessionKeys) === 0) {
        return ['ok' => false, 'status' => 403, 'code' => 'forbidden'];
    }

    return [
        'ok'           => true,
        'payload'      => $payload,
        'sig'          => $parts[2],
        'session_keys' => $sessionKeys,
    ];
}

function vc_guard_verify_session_hmac(string $authHex, string $message, array $sessionKeys): bool
{
    $authHex = strtolower(trim($authHex));
    if (!preg_match('/^[0-9a-f]{64}$/', $authHex)) {
        return false;
    }
    foreach ($sessionKeys as $skBin) {
        if (hash_equals(hash_hmac('sha256', $message, $skBin), $authHex)) {
            return true;
        }
    }
    return false;
}

/**
 * Per-IP concurrent active job lock (max $limit active PS5 jobs per IP at once).
 * Automatically released when the PHP process exits or aborts.
 */
function vc_guard_acquire_ip_slot(string $ip, int $limit): ?array
{
    if (!is_dir(VC_GUARD_IPLOCK_DIR)) {
        @mkdir(VC_GUARD_IPLOCK_DIR, 0755, true);
    }
    $limit = max(1, min(10, $limit));
    $hash = substr(hash('sha256', 'ip|' . $ip), 0, 16);
    for ($i = 0; $i < $limit; $i++) {
        $path = VC_GUARD_IPLOCK_DIR . DIRECTORY_SEPARATOR . "ip_{$hash}_{$i}.lock";
        $fp = @fopen($path, 'c+');
        if (!$fp) {
            continue;
        }
        if (@flock($fp, LOCK_EX | LOCK_NB)) {
            @ftruncate($fp, 0);
            @fwrite($fp, (string)time());
            @fflush($fp);
            return ['fp' => $fp, 'path' => $path];
        }
        @fclose($fp);
    }
    return null;
}

function vc_guard_release_ip_slot(?array &$lock): void
{
    if (!$lock) {
        return;
    }
    $fp = $lock['fp'] ?? null;
    $lock = null;
    if (is_resource($fp)) {
        @flock($fp, LOCK_UN);
        @fclose($fp);
    }
}

/**
 * Record persistent Relay Guard client telemetry (keyed by HWID when available, else IP) for /admin.
 */
function vc_guard_record_event(string $ip, string $ver, string $mode, bool $blocked = false, string $reason = '', string $hwid = ''): void
{
    if (!is_dir(VC_CACHE_DIR)) {
        @mkdir(VC_CACHE_DIR, 0755, true);
    }
    $fp = @fopen(VC_GUARD_STATS_FILE, 'c+');
    if (!$fp) {
        return;
    }
    if (@flock($fp, LOCK_EX)) {
        $raw = stream_get_contents($fp);
        $data = is_string($raw) && $raw !== '' ? json_decode($raw, true) : null;
        if (!is_array($data)) {
            $data = ['totals' => ['ticket' => 0, 'legacy' => 0, 'blocked' => 0], 'clients' => [], 'ips' => [], 'recent_blocked' => []];
        }
        if (!isset($data['totals']) || !is_array($data['totals'])) {
            $data['totals'] = ['ticket' => 0, 'legacy' => 0, 'blocked' => 0];
        }
        if (!isset($data['clients']) || !is_array($data['clients'])) {
            $data['clients'] = [];
            // Migrate any legacy 'ips' map once
            if (isset($data['ips']) && is_array($data['ips'])) {
                foreach ($data['ips'] as $oldIp => $info) {
                    if (is_array($info)) {
                        $data['clients']['ip:' . $oldIp] = [
                            'hwid'    => '',
                            'ip'      => (string)$oldIp,
                            'hits'    => (int)($info['hits'] ?? 0),
                            'blocked' => (int)($info['blocked'] ?? 0),
                            'ver'     => (string)($info['ver'] ?? ''),
                            'mode'    => (string)($info['mode'] ?? ''),
                            'first'   => (int)($info['last'] ?? time()),
                            'last'    => (int)($info['last'] ?? time()),
                        ];
                    }
                }
            }
        }
        if (!isset($data['recent_blocked']) || !is_array($data['recent_blocked'])) {
            $data['recent_blocked'] = [];
        }
        $now = time();
        $cleanVer = substr(preg_replace('/[^0-9A-Za-z._-]/', '', $ver) ?? '', 0, 16);
        $cleanHwid = vc_guard_clean_hwid($hwid);

        if ($blocked) {
            $data['totals']['blocked'] = (int)($data['totals']['blocked'] ?? 0) + 1;
            array_unshift($data['recent_blocked'], [
                'ts'     => $now,
                'hwid'   => $cleanHwid,
                'ip'     => $ip,
                'ver'    => $cleanVer,
                'reason' => substr(preg_replace('/[^a-z0-9_]/i', '', $reason) ?? '', 0, 32),
            ]);
            if (count($data['recent_blocked']) > 50) {
                $data['recent_blocked'] = array_slice($data['recent_blocked'], 0, 50);
            }
        } elseif ($mode === 'ticket') {
            $data['totals']['ticket'] = (int)($data['totals']['ticket'] ?? 0) + 1;
        } else {
            $data['totals']['legacy'] = (int)($data['totals']['legacy'] ?? 0) + 1;
        }

        // Only track real Hardware ID devices in persistent Known Devices (non-HWID probes stay in recent_blocked)
        if ($cleanHwid !== '') {
            $clientKey = 'hw:' . $cleanHwid;
            $rec = isset($data['clients'][$clientKey]) && is_array($data['clients'][$clientKey]) ? $data['clients'][$clientKey] : [
                'hwid' => $cleanHwid, 'ip' => $ip, 'hits' => 0, 'blocked' => 0, 'ver' => '', 'mode' => '', 'first' => $now, 'last' => 0,
            ];
            $rec['hwid'] = $cleanHwid;
            $rec['ip'] = $ip;
            if ($blocked) {
                $rec['blocked'] = (int)($rec['blocked'] ?? 0) + 1;
            } else {
                $rec['hits'] = (int)($rec['hits'] ?? 0) + 1;
                $rec['mode'] = $mode;
            }
            if ($cleanVer !== '') {
                $rec['ver'] = $cleanVer;
            }
            if (empty($rec['first'])) {
                $rec['first'] = $now;
            }
            $rec['last'] = $now;
            $data['clients'][$clientKey] = $rec;
        }
        // Drop any legacy ip:* entries from persistent clients
        foreach (array_keys($data['clients']) as $ck) {
            if (!str_starts_with((string)$ck, 'hw:')) {
                unset($data['clients'][$ck]);
            }
        }

        // Keep up to 500 persistent clients (never auto-deletes after 15m)
        if (count($data['clients']) > 500) {
            uasort($data['clients'], static fn(array $a, array $b): int => ((int)($b['last'] ?? 0)) <=> ((int)($a['last'] ?? 0)));
            $data['clients'] = array_slice($data['clients'], 0, 500, true);
        }
        unset($data['ips']);
        $data['updated_at'] = $now;

        ftruncate($fp, 0);
        rewind($fp);
        fwrite($fp, json_encode($data, JSON_UNESCAPED_SLASHES));
        @flock($fp, LOCK_UN);
    }
    @fclose($fp);
}

function vc_guard_admin_snapshot(): array
{
    $cfg = vc_guard_load_cfg();
    $stats = ['totals' => ['ticket' => 0, 'legacy' => 0, 'blocked' => 0], 'clients' => [], 'recent_blocked' => []];
    if (is_file(VC_GUARD_STATS_FILE)) {
        $raw = @file_get_contents(VC_GUARD_STATS_FILE);
        $dec = is_string($raw) && $raw !== '' ? json_decode($raw, true) : null;
        if (is_array($dec)) {
            $stats = array_merge($stats, $dec);
        }
    }
    $source = [];
    if (!empty($stats['clients']) && is_array($stats['clients'])) {
        $source = $stats['clients'];
    } elseif (!empty($stats['ips']) && is_array($stats['ips'])) {
        foreach ($stats['ips'] as $oldIp => $info) {
            if (is_array($info)) {
                $source['ip:' . $oldIp] = ['hwid' => '', 'ip' => (string)$oldIp] + $info;
            }
        }
    }
    $bannedHwids = $cfg['banned_hwids'] ?? [];
    $bannedIps = $cfg['banned_ips'] ?? [];
    $clientsList = [];
    foreach ($source as $info) {
        if (!is_array($info)) {
            continue;
        }
        $hwid = vc_guard_clean_hwid((string)($info['hwid'] ?? ''));
        if ($hwid === '') {
            continue;
        }
        $ip = (string)($info['ip'] ?? '');
        $isBanned = in_array($hwid, $bannedHwids, true);
        $clientsList[] = [
            'hwid'    => $hwid,
            'ip'      => $ip,
            'hits'    => (int)($info['hits'] ?? 0),
            'blocked' => (int)($info['blocked'] ?? 0),
            'ver'     => (string)($info['ver'] ?? ''),
            'mode'    => (string)($info['mode'] ?? ''),
            'first'   => (int)($info['first'] ?? ($info['last'] ?? 0)),
            'last'    => (int)($info['last'] ?? 0),
            'banned'  => $isBanned,
        ];
    }
    usort($clientsList, static fn(array $a, array $b): int => ($b['last'] <=> $a['last']));

    $workerKeysLocked = function_exists('vc_worker_configured_keys') && count(vc_worker_configured_keys()) > 0;

    // Lightweight Vice Custom Cloud storage telemetry
    $cloudVaults = 0;
    $cloudBackups = 0;
    $cloudBytes = 0;
    $cloudDir = VC_CACHE_DIR . DIRECTORY_SEPARATOR . 'vc_cloud';
    if (is_dir($cloudDir)) {
        $vdirs = @scandir($cloudDir);
        if (is_array($vdirs)) {
            foreach ($vdirs as $vd) {
                if ($vd === '.' || $vd === '..' || !preg_match('/^[a-f0-9]{32}$/', $vd)) {
                    continue;
                }
                $vp = $cloudDir . DIRECTORY_SEPARATOR . $vd;
                if (!is_dir($vp)) {
                    continue;
                }
                $zips = @glob($vp . DIRECTORY_SEPARATOR . '*.zip');
                if (is_array($zips) && count($zips) > 0) {
                    $cloudVaults++;
                    foreach ($zips as $zp) {
                        if (str_starts_with(basename($zp), '.tmp_')) {
                            continue;
                        }
                        $cloudBackups++;
                        $cloudBytes += (int)@filesize($zp);
                    }
                }
            }
        }
    }

    return [
        'cfg'                => $cfg,
        'totals'             => $stats['totals'] ?? ['ticket' => 0, 'legacy' => 0, 'blocked' => 0],
        'clients'            => $clientsList,
        'recent_blocked'     => array_slice(is_array($stats['recent_blocked'] ?? null) ? $stats['recent_blocked'] : [], 0, 25),
        'worker_keys_locked' => $workerKeysLocked,
        'cloud'              => [
            'vaults'  => $cloudVaults,
            'backups' => $cloudBackups,
            'bytes'   => $cloudBytes,
        ],
    ];
}
