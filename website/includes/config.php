<?php
declare(strict_types=1);

/**
 * Vice Custom Website Configuration (PHP)
 * Independent modified GTA VI Story Save Editor based on Save Garage by NotHGM (GNU GPL v3 + NOTICE).
 */

define('VC_SITE_NAME', 'Vice Custom');
define('VC_TAGLINE', 'GTA 6 & GTA VI Story Save Editor for Windows, macOS, Linux, PS5 & Xbox');
define('VC_DOMAIN', 'vicecustom.net');
define('VC_BASE_URL', 'https://vicecustom.net');
define('VC_GITHUB_OWNER', 'NexusRisen');
define('VC_GITHUB_REPO', 'Vice-Custom');
define('VC_GITHUB_URL', 'https://github.com/NexusRisen/Vice-Custom');
define('VC_GITHUB_RELEASES_URL', 'https://github.com/NexusRisen/Vice-Custom/releases');
define('VC_GITHUB_ISSUES_URL', 'https://github.com/NexusRisen/Vice-Custom/issues');

define('VC_DISCORD_INVITE_CODE', 'vicecustom');
define('VC_DISCORD_URL', 'https://discord.gg/vicecustom');

// Vice Custom tips (directly to NexusRisen, independent of Save Garage / NotHGM)
define('VC_PAYPAL_BUSINESS', 'billing@genacnh.com');
define('VC_PAYPAL_BASE', 'https://www.paypal.com/donate/?business=billing%40genacnh.com&item_name=Vice+Custom+Tip&currency_code=USD');
define('VC_STRIPE_KOFI_URL', 'https://ko-fi.com/genacnh');

// Required upstream GPL v3 / NOTICE section 7 attribution
define('VC_UPSTREAM_TEXT', 'Based on Save Garage by NotHGM');
define('VC_UPSTREAM_REPO', 'https://github.com/NotHGM/save-garage');
define('VC_UPSTREAM_SUPPORT', 'https://savegarage.dev/support');

// IndexNow instant SEO indexing key (matches /a8f4c92e71d35b096e4c1a83f7b29d4e.txt)
define('VC_INDEXNOW_KEY', 'a8f4c92e71d35b096e4c1a83f7b29d4e');
define('VC_INDEXNOW_KEY_URL', VC_BASE_URL . '/' . VC_INDEXNOW_KEY . '.txt');

// Cache paths & TTLs (seconds)
define('VC_CACHE_DIR', dirname(__DIR__) . DIRECTORY_SEPARATOR . 'cache');
define('VC_GITHUB_CACHE_TTL', 60);       // 60 sec with ETag (304 Not Modified = 0 GitHub quota) + instant webhook purge
define('VC_COMMUNITY_CACHE_TTL', 120);   // 2 min for Discord invite counts
define('VC_GARLIC_CACHE_TTL', 20);       // 20 sec for live GarlicSaves queue telemetry

define('VC_FALLBACK_VERSION', '1.1.92');

/**
 * Resolve current request scheme/origin for canonical & asset helpers.
 */
function vc_current_origin(): string
{
    $https = (!empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off')
        || (($_SERVER['HTTP_X_FORWARDED_PROTO'] ?? '') === 'https')
        || ((int)($_SERVER['SERVER_PORT'] ?? 80) === 443);
    $host = $_SERVER['HTTP_HOST'] ?? VC_DOMAIN;
    $host = preg_replace('/[^a-zA-Z0-9.\-:]/', '', $host) ?: VC_DOMAIN;
    return ($https ? 'https://' : 'http://') . $host;
}

/**
 * HTML-escape helper.
 */
function vc_e(?string $value): string
{
    return htmlspecialchars((string)$value, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
}

/**
 * Human-readable file size formatter.
 */
function vc_format_bytes(int $bytes): string
{
    if ($bytes <= 0) {
        return '0 B';
    }
    $units = ['B', 'KB', 'MB', 'GB'];
    $pow = (int)floor(log($bytes, 1024));
    $pow = min($pow, count($units) - 1);
    return number_format($bytes / (1024 ** $pow), $pow >= 2 ? 1 : 0) . ' ' . $units[$pow];
}

/**
 * Format ISO-8601 date string cleanly.
 */
function vc_format_date(?string $iso): string
{
    if (!$iso) {
        return 'Recent';
    }
    $ts = strtotime($iso);
    return $ts ? gmdate('M j, Y', $ts) : $iso;
}

/**
 * Relative time label (e.g., "2 hours ago").
 */
function vc_time_ago(?string $iso): string
{
    if (!$iso) {
        return '';
    }
    $ts = strtotime($iso);
    if (!$ts) {
        return '';
    }
    $diff = time() - $ts;
    if ($diff < 60) {
        return 'just now';
    }
    if ($diff < 3600) {
        $m = (int)floor($diff / 60);
        return $m . ' min' . ($m === 1 ? '' : 's') . ' ago';
    }
    if ($diff < 86400) {
        $h = (int)floor($diff / 3600);
        return $h . ' hr' . ($h === 1 ? '' : 's') . ' ago';
    }
    $d = (int)floor($diff / 86400);
    if ($d < 30) {
        return $d . ' day' . ($d === 1 ? '' : 's') . ' ago';
    }
    return gmdate('M j, Y', $ts);
}

/**
 * Ensure cache directory exists and perform a safe external HTTP GET with cURL fallback.
 */
function vc_http_get(string $url, int $timeout = 8, array $headers = []): array
{
    $defaultHeaders = [
        'User-Agent: ViceCustomWeb/1.0 (+https://vicecustom.net)',
        'Accept: application/json',
    ];
    $allHeaders = array_merge($defaultHeaders, $headers);
    $respHeaders = [];

    if (function_exists('curl_init')) {
        $ch = curl_init($url);
        curl_setopt_array($ch, [
            CURLOPT_RETURNTRANSFER => true,
            CURLOPT_FOLLOWLOCATION => true,
            CURLOPT_MAXREDIRS => 4,
            CURLOPT_CONNECTTIMEOUT => min(5, $timeout),
            CURLOPT_TIMEOUT => $timeout,
            CURLOPT_HTTPHEADER => $allHeaders,
            CURLOPT_SSL_VERIFYPEER => true,
            CURLOPT_HEADERFUNCTION => static function ($chObj, string $headerLine) use (&$respHeaders): int {
                $len = strlen($headerLine);
                $parts = explode(':', $headerLine, 2);
                if (count($parts) === 2) {
                    $respHeaders[strtolower(trim($parts[0]))] = trim($parts[1]);
                }
                return $len;
            },
        ]);
        $body = curl_exec($ch);
        $code = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE);
        $err = curl_error($ch);
        curl_close($ch);
        return [
            'ok' => ($body !== false && $code >= 200 && $code < 300),
            'not_modified' => ($code === 304),
            'code' => $code,
            'body' => (string)$body,
            'headers' => $respHeaders,
            'error' => $err,
        ];
    }

    $ctx = stream_context_create([
        'http' => [
            'method' => 'GET',
            'timeout' => $timeout,
            'header' => implode("\r\n", $allHeaders),
            'ignore_errors' => true,
        ],
    ]);
    $body = @file_get_contents($url, false, $ctx);
    $code = 0;
    if (!empty($http_response_header)) {
        if (preg_match('/\s(\d{3})\s/', $http_response_header[0], $m)) {
            $code = (int)$m[1];
        }
        foreach ($http_response_header as $hline) {
            $parts = explode(':', $hline, 2);
            if (count($parts) === 2) {
                $respHeaders[strtolower(trim($parts[0]))] = trim($parts[1]);
            }
        }
    }
    return [
        'ok' => ($body !== false && $code >= 200 && $code < 300),
        'not_modified' => ($code === 304),
        'code' => $code,
        'body' => (string)$body,
        'headers' => $respHeaders,
        'error' => $body === false ? 'request_failed' : '',
    ];
}

function vc_cache_path(string $key): string
{
    $safeKey = preg_replace('/[^a-zA-Z0-9_-]/', '_', $key);
    return VC_CACHE_DIR . DIRECTORY_SEPARATOR . $safeKey . '.json';
}

function vc_cache_read_raw(string $key): ?array
{
    $file = vc_cache_path($key);
    if (!is_file($file)) {
        return null;
    }
    $raw = @file_get_contents($file);
    if ($raw === false) {
        return null;
    }
    $decoded = json_decode($raw, true);
    return (is_array($decoded) && isset($decoded['_cached_at'], $decoded['data'])) ? $decoded : null;
}

function vc_cache_write_raw(string $key, array $data, array $meta = []): bool
{
    if (!is_dir(VC_CACHE_DIR)) {
        @mkdir(VC_CACHE_DIR, 0755, true);
    }
    $file = vc_cache_path($key);
    $envelope = array_merge($meta, ['_cached_at' => time(), 'data' => $data]);
    $payload = json_encode($envelope, JSON_UNESCAPED_SLASHES);
    if ($payload === false) {
        return false;
    }
    $tmp = $file . '.' . bin2hex(random_bytes(4)) . '.tmp';
    if (@file_put_contents($tmp, $payload, LOCK_EX) === false) {
        return false;
    }
    return @rename($tmp, $file);
}

function vc_cache_forget(string $key): bool
{
    $file = vc_cache_path($key);
    return is_file($file) ? @unlink($file) : false;
}

/**
 * Generic atomic file-backed JSON cache helper.
 */
function vc_cache_remember(string $key, int $ttl, callable $producer, ?array $fallback = null): array
{
    if (!is_dir(VC_CACHE_DIR)) {
        @mkdir(VC_CACHE_DIR, 0755, true);
    }
    $safeKey = preg_replace('/[^a-zA-Z0-9_-]/', '_', $key);
    $file = VC_CACHE_DIR . DIRECTORY_SEPARATOR . $safeKey . '.json';
    $stale = null;

    if (is_file($file)) {
        $raw = @file_get_contents($file);
        if ($raw !== false) {
            $decoded = json_decode($raw, true);
            if (is_array($decoded) && isset($decoded['_cached_at'], $decoded['data'])) {
                $stale = $decoded['data'];
                if ((time() - (int)$decoded['_cached_at']) < $ttl) {
                    return $decoded['data'];
                }
            }
        }
    }

    $fresh = $producer();
    if (is_array($fresh) && !empty($fresh)) {
        $payload = json_encode(['_cached_at' => time(), 'data' => $fresh], JSON_UNESCAPED_SLASHES);
        if ($payload !== false) {
            $tmp = $file . '.' . bin2hex(random_bytes(4)) . '.tmp';
            if (@file_put_contents($tmp, $payload, LOCK_EX) !== false) {
                @rename($tmp, $file);
            }
        }
        return $fresh;
    }

    if (is_array($stale)) {
        return $stale;
    }
    return $fallback ?? [];
}
