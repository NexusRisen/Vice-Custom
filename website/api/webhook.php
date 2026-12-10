<?php
declare(strict_types=1);

/**
 * Instant GitHub Release Webhook Receiver for vicecustom.net
 * Verifies X-Hub-Signature-256 (HMAC-SHA256) against server-only VC_WEBHOOK_SECRET,
 * immediately purges and refreshes the GitHub release + SHA256SUMS cache, purges LiteSpeed
 * cache if enabled, and submits updated pages to IndexNow.
 */

require_once __DIR__ . '/../includes/config.php';
require_once __DIR__ . '/../includes/github.php';
require_once __DIR__ . '/../includes/indexnow.php';
require_once __DIR__ . '/../includes/discord_webhook.php';

$secretFile = __DIR__ . '/../includes/webhook_secret.php';
if (is_file($secretFile)) {
    require_once $secretFile;
}

header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');
header('X-Robots-Tag: noindex, nofollow');

function vc_hook_reply(int $status, array $body): never
{
    http_response_code($status);
    echo json_encode($body, JSON_UNESCAPED_SLASHES);
    exit;
}

if (strtoupper((string)($_SERVER['REQUEST_METHOD'] ?? '')) !== 'POST') {
    vc_hook_reply(405, ['ok' => false, 'error' => 'method_not_allowed']);
}

$secret = defined('VC_WEBHOOK_SECRET')
    ? (string)VC_WEBHOOK_SECRET
    : (string)(getenv('VC_WEBHOOK_SECRET') ?: '');

if ($secret === '' || strlen($secret) < 16) {
    vc_hook_reply(503, ['ok' => false, 'error' => 'webhook_not_configured']);
}

$raw = (string)file_get_contents('php://input');
$sigHeader = (string)($_SERVER['HTTP_X_HUB_SIGNATURE_256'] ?? '');
$expected = 'sha256=' . hash_hmac('sha256', $raw, $secret);

if ($sigHeader === '' || !hash_equals($expected, $sigHeader)) {
    vc_hook_reply(403, ['ok' => false, 'error' => 'invalid_signature']);
}

$event = strtolower(trim((string)($_SERVER['HTTP_X_GITHUB_EVENT'] ?? '')));
$delivery = (string)($_SERVER['HTTP_X_GITHUB_DELIVERY'] ?? '');
$payload = json_decode($raw, true);
if (!is_array($payload)) {
    $payload = [];
}

if ($event === 'ping') {
    vc_hook_reply(200, [
        'ok' => true,
        'event' => 'ping',
        'delivery' => $delivery,
        'zen' => (string)($payload['zen'] ?? 'ready'),
    ]);
}

// Signed admin test event (verifies HMAC-SHA256 above) to announce a specific or latest release to Discord
if ($event === 'discord_test') {
    if (!is_dir(VC_CACHE_DIR)) {
        @mkdir(VC_CACHE_DIR, 0755, true);
    }
    $lockFp = @fopen(VC_CACHE_DIR . DIRECTORY_SEPARATOR . 'webhook.lock', 'c+');
    if ($lockFp) {
        @flock($lockFp, LOCK_EX);
    }
    try {
        $gh = vc_github_releases(true);
        $wantTag = trim((string)($payload['tag'] ?? ''));
        $target = is_array($gh['latest'] ?? null) ? $gh['latest'] : [];
        if ($wantTag !== '' && is_array($gh['releases'] ?? null)) {
            foreach ($gh['releases'] as $r) {
                if (strcasecmp((string)($r['tag'] ?? ''), $wantTag) === 0) {
                    $target = $r;
                    break;
                }
            }
        }
        $force = !empty($payload['force']);
        $discordRes = !empty($target)
            ? vc_discord_announce_release($target, $force)
            : ['ok' => false, 'sent' => false, 'reason' => 'no_release_found'];
    } finally {
        if ($lockFp) {
            @flock($lockFp, LOCK_UN);
            @fclose($lockFp);
        }
    }
    vc_hook_reply($discordRes['ok'] ? 200 : 502, [
        'ok' => (bool)$discordRes['ok'],
        'event' => 'discord_test',
        'discord' => $discordRes,
    ]);
}

if ($event !== 'release') {
    vc_hook_reply(200, [
        'ok' => true,
        'ignored' => true,
        'event' => $event,
    ]);
}

$action = strtolower((string)($payload['action'] ?? ''));
$relPayload = is_array($payload['release'] ?? null) ? $payload['release'] : null;

// Ignore draft-release events (gh release create uploads assets while draft=true before publishing)
if ($relPayload !== null && !empty($relPayload['draft'])) {
    vc_hook_reply(200, [
        'ok' => true,
        'ignored' => true,
        'reason' => 'draft',
        'event' => $event,
        'action' => $action,
    ]);
}

$refreshActions = ['published', 'released', 'edited', 'deleted', 'prereleased', 'unpublished'];
if ($action !== '' && !in_array($action, $refreshActions, true)) {
    vc_hook_reply(200, [
        'ok' => true,
        'ignored' => true,
        'event' => $event,
        'action' => $action,
    ]);
}

// Serialize concurrent published/released deliveries so an older request can never overwrite a newer one
if (!is_dir(VC_CACHE_DIR)) {
    @mkdir(VC_CACHE_DIR, 0755, true);
}
$lockFp = @fopen(VC_CACHE_DIR . DIRECTORY_SEPARATOR . 'webhook.lock', 'c+');
if ($lockFp) {
    @flock($lockFp, LOCK_EX);
}

try {
    // 1. Purge old disk cache + signal LiteSpeed Web Server cache purge (if enabled)
    $purged = vc_github_purge_release_cache();
    header('X-LiteSpeed-Purge: *');

    // 2. Immediately fetch fresh release list (retrying once if REST API lags, or merging signed payload directly)
    $gh = vc_github_apply_webhook_release($action === 'deleted' || $action === 'unpublished' ? null : $relPayload);
    $latest = is_array($gh['latest'] ?? null) ? $gh['latest'] : [];
    $latestTag = (string)($latest['tag'] ?? '');

    // 3. Pre-warm SHA256SUMS.txt cache for the latest release
    $shaText = $latest ? vc_latest_sha256_text($latest) : '';

    // 4. Notify IndexNow / Bing on published/released/edited events
    $indexnowOk = null;
    if (in_array($action, ['published', 'released', 'edited', ''], true)) {
        try {
            $idx = vc_indexnow_submit();
            $indexnowOk = !empty($idx['results']['indexnow']['ok']) || !empty($idx['results']['bing']['ok']);
        } catch (Throwable) {
            $indexnowOk = false;
        }
    }

    // 5. Announce newly published/released versions cleanly in Discord (deduplicated per tag inside flock)
    $discordResult = null;
    if (in_array($action, ['published', 'released'], true) && !empty($latest) && empty($latest['prerelease'])) {
        $relForDiscord = $latest;
        // Prefer matching payload tag if it exists in releases list
        $pTag = (string)($relPayload['tag_name'] ?? '');
        if ($pTag !== '' && strcasecmp($pTag, $latestTag) !== 0 && is_array($gh['releases'] ?? null)) {
            foreach ($gh['releases'] as $r) {
                if (strcasecmp((string)($r['tag'] ?? ''), $pTag) === 0) {
                    $relForDiscord = $r;
                    break;
                }
            }
        }
        try {
            $discordResult = vc_discord_announce_release($relForDiscord, false);
        } catch (Throwable $e) {
            $discordResult = ['ok' => false, 'sent' => false, 'error' => substr($e->getMessage(), 0, 120)];
        }
    }

    // 6. Record last delivery metadata (never stores secrets)
    @file_put_contents(
        VC_CACHE_DIR . DIRECTORY_SEPARATOR . 'webhook_last.json',
        json_encode([
            'received_at' => gmdate('c'),
            'delivery' => $delivery,
            'event' => $event,
            'action' => $action,
            'payload_tag' => (string)($relPayload['tag_name'] ?? ''),
            'latest_tag' => $latestTag,
            'release_count' => (int)($gh['release_count'] ?? 0),
            'purged_files' => $purged,
            'cache_mode' => (string)($gh['cache_mode'] ?? ''),
            'sha256_warmed' => ($shaText !== ''),
            'indexnow_ok' => $indexnowOk,
            'discord' => $discordResult,
        ], JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES),
        LOCK_EX
    );
} finally {
    if ($lockFp) {
        @flock($lockFp, LOCK_UN);
        @fclose($lockFp);
    }
}

vc_hook_reply(200, [
    'ok' => true,
    'event' => $event,
    'action' => $action,
    'delivery' => $delivery,
    'purged_files' => $purged,
    'latest_tag' => $latestTag,
    'release_count' => (int)($gh['release_count'] ?? 0),
    'cache_mode' => (string)($gh['cache_mode'] ?? ''),
    'sha256_warmed' => ($shaText !== ''),
    'indexnow_ok' => $indexnowOk,
    'discord' => $discordResult,
]);
