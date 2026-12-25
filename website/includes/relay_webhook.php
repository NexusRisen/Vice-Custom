<?php
declare(strict_types=1);

/**
 * Privacy-Safe Discord Webhook Helper for Vice Custom Relay Activity.
 *
 * Strictly sends ONLY:
 *   - Timestamp
 *   - Op (keys / decrypt / encrypt / resign)
 *   - Result (OK / Error + status/code)
 *   - Duration (ms / s)
 *   - Size (bytes formatted)
 *
 * NEVER sends or exposes:
 *   - Client or worker IP addresses
 *   - Backend / pool identifiers or upstream hosts
 *   - API keys, tokens, or save contents
 *
 * Webhook URL resolution (never hardcoded in git-tracked files):
 *   1. VC_DISCORD_RELAY_WEBHOOK constant (in gitignored webhook_secret.php or garlic_secret.php)
 *   2. VC_DISCORD_RELAY_WEBHOOK environment variable
 *   3. Server-only gitignored cache/relay_webhook_cfg.json
 */

require_once __DIR__ . '/config.php';

$vcWebhookSecretFile = __DIR__ . '/webhook_secret.php';
if (is_file($vcWebhookSecretFile)) {
    require_once $vcWebhookSecretFile;
}

const VC_RELAY_WEBHOOK_CFG_FILE = VC_CACHE_DIR . DIRECTORY_SEPARATOR . 'relay_webhook_cfg.json';

function vc_relay_webhook_read_cfg(): array
{
    $defaults = [
        'auto_send' => true,
        'webhook_url' => '',
        'updated_at' => null,
    ];
    if (!is_file(VC_RELAY_WEBHOOK_CFG_FILE)) {
        return $defaults;
    }
    $raw = @file_get_contents(VC_RELAY_WEBHOOK_CFG_FILE);
    $dec = is_string($raw) && $raw !== '' ? json_decode($raw, true) : null;
    if (!is_array($dec)) {
        return $defaults;
    }
    return [
        'auto_send' => isset($dec['auto_send']) ? (bool)$dec['auto_send'] : true,
        'webhook_url' => trim((string)($dec['webhook_url'] ?? '')),
        'updated_at' => isset($dec['updated_at']) ? (int)$dec['updated_at'] : null,
    ];
}

function vc_relay_webhook_save_cfg(array $patch): array
{
    if (!is_dir(VC_CACHE_DIR)) {
        @mkdir(VC_CACHE_DIR, 0755, true);
    }
    $cur = vc_relay_webhook_read_cfg();
    if (array_key_exists('auto_send', $patch)) {
        $cur['auto_send'] = (bool)$patch['auto_send'];
    }
    if (array_key_exists('webhook_url', $patch)) {
        $url = trim((string)$patch['webhook_url']);
        if ($url === '' || vc_relay_webhook_is_valid_url($url)) {
            $cur['webhook_url'] = $url;
        }
    }
    $cur['updated_at'] = time();
    $tmp = VC_RELAY_WEBHOOK_CFG_FILE . '.' . bin2hex(random_bytes(4)) . '.tmp';
    $json = json_encode($cur, JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES);
    if ($json !== false && @file_put_contents($tmp, $json, LOCK_EX) !== false) {
        @rename($tmp, VC_RELAY_WEBHOOK_CFG_FILE);
    }
    return $cur;
}

function vc_relay_webhook_is_valid_url(string $url): bool
{
    return (bool)preg_match('#^https://(?:canary\.|ptb\.)?discord(?:app)?\.com/api/webhooks/\d+/[A-Za-z0-9_-]+$#', trim($url));
}

function vc_relay_webhook_url(): string
{
    if (defined('VC_DISCORD_RELAY_WEBHOOK')) {
        $u = trim((string)VC_DISCORD_RELAY_WEBHOOK);
        if (vc_relay_webhook_is_valid_url($u)) {
            return $u;
        }
    }
    $env = trim((string)(getenv('VC_DISCORD_RELAY_WEBHOOK') ?: ''));
    if (vc_relay_webhook_is_valid_url($env)) {
        return $env;
    }
    $cfg = vc_relay_webhook_read_cfg();
    if (vc_relay_webhook_is_valid_url($cfg['webhook_url'])) {
        return $cfg['webhook_url'];
    }
    return '';
}

function vc_relay_webhook_status(): array
{
    $cfg = vc_relay_webhook_read_cfg();
    $url = vc_relay_webhook_url();
    $masked = '';
    if ($url !== '' && preg_match('#/webhooks/(\d+)/#', $url, $m)) {
        $masked = 'Webhook #' . $m[1];
    }
    return [
        'configured' => ($url !== ''),
        'auto_send' => (bool)$cfg['auto_send'],
        'masked' => $masked,
    ];
}

function vc_relay_webhook_fmt_duration(int $ms): string
{
    if ($ms < 0) {
        return '—';
    }
    if ($ms >= 1000) {
        return number_format($ms / 1000.0, 2) . 's';
    }
    return $ms . 'ms';
}

function vc_relay_webhook_fmt_size(int $bytes): string
{
    if ($bytes <= 0) {
        return '—';
    }
    if ($bytes >= 1048576) {
        return number_format($bytes / 1048576.0, 2) . ' MB';
    }
    if ($bytes >= 1024) {
        return round($bytes / 1024.0) . ' KB';
    }
    return $bytes . ' B';
}

function vc_relay_webhook_fmt_result(array $entry): string
{
    $ok = !empty($entry['ok']);
    $status = (int)($entry['status'] ?? ($ok ? 200 : 500));
    $code = trim((string)($entry['code'] ?? ''));
    if ($ok) {
        return 'OK (' . $status . ')';
    }
    $cleanCode = preg_replace('/[^a-zA-Z0-9_ -]/', '', $code);
    return 'ERROR (' . $status . ($cleanCode !== '' ? (' · ' . $cleanCode) : '') . ')';
}

/**
 * Build a privacy-safe Discord embed for a single relay activity entry.
 * STRICTLY excludes IP address and backend/pool fields.
 */
function vc_relay_webhook_build_entry_payload(array $entry): array
{
    $ts = isset($entry['ts']) && (int)$entry['ts'] > 0 ? (int)$entry['ts'] : time();
    $op = strtoupper(preg_replace('/[^a-zA-Z0-9_-]/', '', (string)($entry['op'] ?? 'UNKNOWN')) ?: 'UNKNOWN');
    $ok = !empty($entry['ok']);
    $result = vc_relay_webhook_fmt_result($entry);
    $duration = vc_relay_webhook_fmt_duration((int)($entry['ms'] ?? 0));
    $size = vc_relay_webhook_fmt_size((int)($entry['bytes'] ?? 0));

    $iconUrl = VC_BASE_URL . '/assets/art/vc-ps5-relay-512.png';

    return [
        'username' => 'VC PS5 Relay',
        'avatar_url' => $iconUrl,
        'allowed_mentions' => ['parse' => []],
        'embeds' => [
            [
                'title' => ($ok ? 'Relay Activity' : 'Relay Error') . ' · ' . $op,
                'color' => $ok ? 0x22C55E : 0xEF4444,
                'thumbnail' => [
                    'url' => $iconUrl,
                ],
                'fields' => [
                    [
                        'name' => 'Timestamp',
                        'value' => '<t:' . $ts . ':F> (<t:' . $ts . ':R>)',
                        'inline' => false,
                    ],
                    [
                        'name' => 'Op',
                        'value' => '`' . $op . '`',
                        'inline' => true,
                    ],
                    [
                        'name' => 'Result',
                        'value' => '`' . $result . '`',
                        'inline' => true,
                    ],
                    [
                        'name' => 'Duration',
                        'value' => '`' . $duration . '`',
                        'inline' => true,
                    ],
                    [
                        'name' => 'Size',
                        'value' => '`' . $size . '`',
                        'inline' => true,
                    ],
                ],
                'footer' => [
                    'text' => 'VC PS5 Relay Activity',
                    'icon_url' => $iconUrl,
                ],
                'timestamp' => gmdate('Y-m-d\TH:i:s\Z', $ts),
            ],
        ],
    ];
}

/**
 * Build a privacy-safe Discord embed for a batch of recent relay activity entries (max 15).
 * STRICTLY excludes IP address and backend/pool fields.
 */
function vc_relay_webhook_build_batch_payload(array $entries, string $filterLabel = 'All'): array
{
    $slice = array_slice($entries, 0, 15);
    $lines = [];
    $okCount = 0;
    $errCount = 0;

    foreach ($slice as $e) {
        if (!is_array($e)) {
            continue;
        }
        $ts = isset($e['ts']) && (int)$e['ts'] > 0 ? (int)$e['ts'] : time();
        $op = strtoupper(preg_replace('/[^a-zA-Z0-9_-]/', '', (string)($e['op'] ?? 'UNKNOWN')) ?: 'UNKNOWN');
        $ok = !empty($e['ok']);
        if ($ok) {
            $okCount++;
        } else {
            $errCount++;
        }
        $res = vc_relay_webhook_fmt_result($e);
        $dur = vc_relay_webhook_fmt_duration((int)($e['ms'] ?? 0));
        $sz = vc_relay_webhook_fmt_size((int)($e['bytes'] ?? 0));
        $lines[] = sprintf(
            '<t:%d:T> · **%s** · `%s` · `%s` · `%s`',
            $ts,
            $op,
            $res,
            $dur,
            $sz
        );
    }

    $desc = count($lines) > 0
        ? implode("\n", $lines)
        : 'No relay activity recorded yet.';

    $iconUrl = VC_BASE_URL . '/assets/art/vc-ps5-relay-512.png';

    return [
        'username' => 'VC PS5 Relay',
        'avatar_url' => $iconUrl,
        'allowed_mentions' => ['parse' => []],
        'embeds' => [
            [
                'title' => 'Relay Activity Snapshot (' . $filterLabel . ' · ' . count($lines) . ')',
                'description' => $desc,
                'color' => $errCount > 0 ? 0xF59E0B : 0x38BDF8,
                'thumbnail' => [
                    'url' => $iconUrl,
                ],
                'fields' => [
                    [
                        'name' => 'Summary',
                        'value' => sprintf('`%d OK` · `%d Errors`', $okCount, $errCount),
                        'inline' => true,
                    ],
                    [
                        'name' => 'Format',
                        'value' => '`Time · Op · Result · Duration · Size`',
                        'inline' => true,
                    ],
                ],
                'footer' => [
                    'text' => 'VC PS5 Relay Activity',
                    'icon_url' => $iconUrl,
                ],
                'timestamp' => gmdate('Y-m-d\TH:i:s\Z'),
            ],
        ],
    ];
}

function vc_relay_webhook_post(array $payload, int $timeoutSec = 3): array
{
    $url = vc_relay_webhook_url();
    if ($url === '') {
        return ['ok' => false, 'reason' => 'not_configured'];
    }
    $json = json_encode($payload, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE);
    if ($json === false) {
        return ['ok' => false, 'reason' => 'encode_failed'];
    }

    $code = 0;
    $err = '';
    if (function_exists('curl_init')) {
        $ch = curl_init($url);
        curl_setopt_array($ch, [
            CURLOPT_POST => true,
            CURLOPT_POSTFIELDS => $json,
            CURLOPT_HTTPHEADER => [
                'Content-Type: application/json',
                'User-Agent: ViceCustom-Relay/1.0',
            ],
            CURLOPT_RETURNTRANSFER => true,
            CURLOPT_CONNECTTIMEOUT => min(2, $timeoutSec),
            CURLOPT_TIMEOUT => $timeoutSec,
        ]);
        curl_exec($ch);
        $code = (int)curl_getinfo($ch, CURLINFO_RESPONSE_CODE);
        $err = curl_error($ch);
        curl_close($ch);
    } else {
        $ctx = stream_context_create([
            'http' => [
                'method' => 'POST',
                'header' => "Content-Type: application/json\r\nUser-Agent: ViceCustom-Relay/1.0\r\n",
                'content' => $json,
                'timeout' => $timeoutSec,
                'ignore_errors' => true,
            ],
        ]);
        @file_get_contents($url, false, $ctx);
        if (!empty($http_response_header[0]) && preg_match('/\s(\d{3})\s/', $http_response_header[0], $m)) {
            $code = (int)$m[1];
        }
    }

    if ($code >= 200 && $code < 300) {
        return ['ok' => true, 'http' => $code];
    }
    return ['ok' => false, 'http' => $code, 'error' => $err !== '' ? $err : ('HTTP ' . $code)];
}

function vc_relay_webhook_send_entry(array $entry): array
{
    return vc_relay_webhook_post(vc_relay_webhook_build_entry_payload($entry), 3);
}

function vc_relay_webhook_send_batch(array $entries, string $filterLabel = 'All'): array
{
    return vc_relay_webhook_post(vc_relay_webhook_build_batch_payload($entries, $filterLabel), 5);
}

function vc_relay_webhook_send_test(): array
{
    return vc_relay_webhook_send_entry([
        'ts' => time(),
        'op' => 'test',
        'ok' => true,
        'status' => 200,
        'code' => 'ok',
        'ms' => 12,
        'bytes' => 0,
    ]);
}

/**
 * Non-blocking auto-notify hook for website/api/relay.php.
 * Only fires when webhook URL is configured AND auto_send is enabled.
 */
function vc_relay_webhook_maybe_notify(array $entry): void
{
    $op = strtolower((string)($entry['op'] ?? ''));
    if (!in_array($op, ['encrypt', 'decrypt', 'resign'], true)) {
        return;
    }
    $cfg = vc_relay_webhook_read_cfg();
    if (!$cfg['auto_send'] || vc_relay_webhook_url() === '') {
        return;
    }
    register_shutdown_function(static function () use ($entry): void {
        if (function_exists('fastcgi_finish_request')) {
            @fastcgi_finish_request();
        } elseif (function_exists('litespeed_finish_request')) {
            @litespeed_finish_request();
        }
        @vc_relay_webhook_send_entry($entry);
    });
}
