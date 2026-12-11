<?php
declare(strict_types=1);

require_once __DIR__ . '/config.php';

/**
 * Discord Release Announcement Webhook Helper for vicecustom.net.
 *
 * Reads the Discord webhook URL from server-only gitignored VC_DISCORD_RELEASE_WEBHOOK
 * (defined in website/includes/webhook_secret.php) or environment variable.
 * Deduplicates by release tag in cache/discord_announced.json so concurrent GitHub
 * "published" + "released" deliveries never double-post the same version.
 */

function vc_discord_webhook_url(): string
{
    if (defined('VC_DISCORD_RELEASE_WEBHOOK')) {
        return trim((string)VC_DISCORD_RELEASE_WEBHOOK);
    }
    return trim((string)(getenv('VC_DISCORD_RELEASE_WEBHOOK') ?: ''));
}

function vc_discord_announced_path(): string
{
    return VC_CACHE_DIR . DIRECTORY_SEPARATOR . 'discord_announced.json';
}

function vc_discord_read_announced(): array
{
    $p = vc_discord_announced_path();
    if (!is_file($p)) {
        return [];
    }
    $raw = @file_get_contents($p);
    if ($raw === false) {
        return [];
    }
    $data = json_decode($raw, true);
    return is_array($data) ? $data : [];
}

function vc_discord_save_announced(array $map): void
{
    if (!is_dir(VC_CACHE_DIR)) {
        @mkdir(VC_CACHE_DIR, 0755, true);
    }
    $p = vc_discord_announced_path();
    $tmp = $p . '.' . bin2hex(random_bytes(4)) . '.tmp';
    $payload = json_encode($map, JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES);
    if ($payload !== false && @file_put_contents($tmp, $payload, LOCK_EX) !== false) {
        @rename($tmp, $p);
    }
}

/**
 * Clean up GitHub release markdown for a crisp Discord embed description.
 * Strips the redundant Downloads/Support footer sections since those appear in structured embed fields.
 */
function vc_discord_format_notes(string $body, int $maxLen = 1550): string
{
    $body = preg_replace('/^\xEF\xBB\xBF/', '', $body) ?? $body;
    $body = str_replace(["\r\n", "\r"], "\n", trim($body));
    $body = str_replace("\xE2\x80\x94", ' - ', $body);

    if ($body === '') {
        return 'A new Vice Custom update is live! Download the latest build for Windows, macOS, or Linux below.';
    }

    $lines = explode("\n", $body);
    $kept = [];
    $skipSection = false;

    foreach ($lines as $rawLine) {
        $line = trim($rawLine);

        // Skip top-level release title if it just repeats the embed title
        if (preg_match('/^#{1,2}\s+Vice Custom\s+v?\d/i', $line)) {
            continue;
        }
        // Skip redundant Downloads / Checksums section (we render structured download fields)
        if (preg_match('/^#{1,4}\s*(Downloads|Verification|Checksums)\b/i', $line)) {
            $skipSection = true;
            continue;
        }
        // Resume if another section starts after Downloads
        if (preg_match('/^#{1,4}\s+(.+)$/', $line, $m)) {
            $skipSection = false;
            $heading = trim($m[1]);
            if (strtolower($heading) === "what's new" || strtolower($heading) === 'whats new') {
                $kept[] = "**What's New**";
            } else {
                $kept[] = '**' . $heading . '**';
            }
            continue;
        }
        if ($skipSection) {
            continue;
        }
        // Skip standalone footer line repeating Discord/website links
        if (preg_match('/^Support\s*\(Discord/i', $line)) {
            continue;
        }
        if ($line === '') {
            if (!empty($kept) && end($kept) !== '') {
                $kept[] = '';
            }
            continue;
        }
        // Turn markdown bullets into neat Discord bullets
        if (preg_match('/^[-*]\s+(.+)$/', $line, $m)) {
            $kept[] = '• ' . trim($m[1]);
        } else {
            $kept[] = $line;
        }
    }

    $text = trim(implode("\n", $kept));
    if ($text === '') {
        $text = 'A new Vice Custom update is live! Download the latest build for Windows, macOS, or Linux below.';
    }
    if (strlen($text) > $maxLen) {
        $cut = strrpos(substr($text, 0, $maxLen - 3), "\n");
        if ($cut === false || $cut < (int)($maxLen * 0.5)) {
            $cut = $maxLen - 3;
        }
        $text = rtrim(substr($text, 0, $cut)) . '...';
    }
    return $text;
}

/**
 * Build a Discord webhook payload with a neat Vice Custom release embed.
 */
function vc_discord_build_release_payload(array $release): array
{
    $tag = (string)($release['tag'] ?? '');
    $version = (string)($release['version'] ?? ltrim($tag, 'vV'));
    $name = trim((string)($release['name'] ?? ''));
    $htmlUrl = (string)($release['html_url'] ?? VC_GITHUB_RELEASES_URL);
    $publishedAt = (string)($release['published_at'] ?? gmdate('c'));
    $body = (string)($release['body'] ?? '');

    // Build crisp title without duplicate version strings or em-dashes
    $cleanName = str_replace("\xE2\x80\x94", ' - ', $name);
    if ($cleanName === '' || stripos($cleanName, $version) === false) {
        $title = 'Vice Custom v' . $version . ($cleanName !== '' ? (' - ' . $cleanName) : ' Released');
    } else {
        $title = $cleanName;
    }
    if (strlen($title) > 240) {
        $title = substr($title, 0, 237) . '...';
    }

    $fields = [];

    // Windows Downloads
    $winLines = [];
    if (!empty($release['installer']['url'])) {
        $sz = vc_format_bytes((int)($release['installer']['size'] ?? 0));
        $winLines[] = '[Setup.exe](' . $release['installer']['url'] . ') (' . $sz . ')';
    }
    if (!empty($release['portable']['url'])) {
        $sz = vc_format_bytes((int)($release['portable']['size'] ?? 0));
        $winLines[] = '[Portable ZIP](' . $release['portable']['url'] . ') (' . $sz . ')';
    }
    if (!empty($winLines)) {
        $fields[] = [
            'name' => 'Windows 10 & 11',
            'value' => implode("\n", $winLines),
            'inline' => true,
        ];
    }

    // macOS Downloads
    $macLines = [];
    if (!empty($release['macos']['url'])) {
        $sz = vc_format_bytes((int)($release['macos']['size'] ?? 0));
        $macLines[] = '[Universal ZIP (M1-M4 & Intel)](' . $release['macos']['url'] . ') (' . $sz . ')';
    }
    if (!empty($release['macos_dmg']['url'])) {
        $sz = vc_format_bytes((int)($release['macos_dmg']['size'] ?? 0));
        $macLines[] = '[Apple Silicon DMG](' . $release['macos_dmg']['url'] . ') (' . $sz . ')';
    }
    if (!empty($macLines)) {
        $fields[] = [
            'name' => 'macOS',
            'value' => implode("\n", $macLines),
            'inline' => true,
        ];
    }

    // Linux Downloads
    $linLines = [];
    if (!empty($release['linux']['url'])) {
        $sz = vc_format_bytes((int)($release['linux']['size'] ?? 0));
        $linLines[] = '[Linux x64 tar.gz](' . $release['linux']['url'] . ') (' . $sz . ')';
        $linLines[] = 'openSUSE, Fedora, Ubuntu & Steam Deck';
    }
    if (!empty($linLines)) {
        $fields[] = [
            'name' => 'Linux & Steam Deck',
            'value' => implode("\n", $linLines),
            'inline' => true,
        ];
    }

    // Quick Links & Verification
    $quickLinks = [
        '[Website](' . VC_BASE_URL . '/)',
        '[PS5 & Xbox Guides](' . VC_BASE_URL . '/gta-6-save-editor)',
        '[Full Changelog](' . VC_BASE_URL . '/releases.php)',
        '[GitHub Release](' . $htmlUrl . ')',
    ];
    if (!empty($release['checksums']['url'])) {
        $quickLinks[] = '[SHA256SUMS.txt](' . $release['checksums']['url'] . ')';
    }
    $fields[] = [
        'name' => 'Links & Verification',
        'value' => implode('  •  ', $quickLinks),
        'inline' => false,
    ];

    $ts = strtotime($publishedAt);
    $isoTimestamp = $ts ? gmdate('Y-m-d\TH:i:s\Z', $ts) : gmdate('Y-m-d\TH:i:s\Z');

    return [
        'username' => 'Vice Custom Releases',
        'avatar_url' => VC_BASE_URL . '/assets/art/icon-512.png',
        'allowed_mentions' => ['parse' => []],
        'embeds' => [
            [
                'author' => [
                    'name' => 'Vice Custom • New Release Live',
                    'url' => VC_BASE_URL . '/',
                    'icon_url' => VC_BASE_URL . '/assets/art/icon-128.png',
                ],
                'title' => $title,
                'url' => $htmlUrl,
                'description' => vc_discord_format_notes($body),
                'color' => 0xFF2E93,
                'thumbnail' => [
                    'url' => VC_BASE_URL . '/assets/art/icon-512.png',
                ],
                'fields' => $fields,
                'image' => [
                    'url' => VC_BASE_URL . '/assets/screens/og-card.png?v=1129',
                ],
                'footer' => [
                    'text' => 'Vice Custom v' . $version . ' • Free & Open Source (GPL v3) • Ed25519 Signed',
                    'icon_url' => VC_BASE_URL . '/assets/art/icon-128.png',
                ],
                'timestamp' => $isoTimestamp,
            ],
        ],
    ];
}

/**
 * Send a release embed to Discord if configured and not already posted for this tag.
 * Call inside the webhook flock critical section to guarantee single delivery.
 */
function vc_discord_announce_release(array $release, bool $force = false): array
{
    $webhookUrl = vc_discord_webhook_url();
    if ($webhookUrl === '' || !str_starts_with($webhookUrl, 'https://discord.com/api/webhooks/')) {
        return ['ok' => false, 'sent' => false, 'reason' => 'not_configured'];
    }

    $tag = trim((string)($release['tag'] ?? ''));
    if ($tag === '') {
        return ['ok' => false, 'sent' => false, 'reason' => 'missing_tag'];
    }

    $announced = vc_discord_read_announced();
    if (!$force && isset($announced[$tag])) {
        return [
            'ok' => true,
            'sent' => false,
            'reason' => 'already_announced',
            'tag' => $tag,
            'message_id' => (string)($announced[$tag]['message_id'] ?? ''),
        ];
    }

    $payload = vc_discord_build_release_payload($release);
    $json = json_encode($payload, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE);
    if ($json === false) {
        return ['ok' => false, 'sent' => false, 'reason' => 'encode_failed'];
    }

    $postUrl = $webhookUrl . (str_contains($webhookUrl, '?') ? '&' : '?') . 'wait=true';
    $code = 0;
    $respBody = '';
    $err = '';

    if (function_exists('curl_init')) {
        $ch = curl_init($postUrl);
        curl_setopt_array($ch, [
            CURLOPT_POST => true,
            CURLOPT_POSTFIELDS => $json,
            CURLOPT_RETURNTRANSFER => true,
            CURLOPT_CONNECTTIMEOUT => 6,
            CURLOPT_TIMEOUT => 12,
            CURLOPT_SSL_VERIFYPEER => true,
            CURLOPT_HTTPHEADER => [
                'Content-Type: application/json; charset=utf-8',
                'User-Agent: ViceCustomReleaseBot/1.0 (+https://vicecustom.net)',
            ],
        ]);
        $respBody = (string)curl_exec($ch);
        $code = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE);
        $err = curl_error($ch);
        curl_close($ch);
    } else {
        $ctx = stream_context_create([
            'http' => [
                'method' => 'POST',
                'timeout' => 12,
                'header' => "Content-Type: application/json; charset=utf-8\r\nUser-Agent: ViceCustomReleaseBot/1.0 (+https://vicecustom.net)\r\n",
                'content' => $json,
                'ignore_errors' => true,
            ],
        ]);
        $respBody = (string)@file_get_contents($postUrl, false, $ctx);
        if (!empty($http_response_header[0]) && preg_match('/\s(\d{3})\s/', $http_response_header[0], $m)) {
            $code = (int)$m[1];
        }
    }

    $ok = ($code >= 200 && $code < 300);
    $msgId = '';
    if ($ok && $respBody !== '') {
        $decoded = json_decode($respBody, true);
        if (is_array($decoded) && !empty($decoded['id'])) {
            $msgId = (string)$decoded['id'];
        }
    }

    if ($ok) {
        $announced[$tag] = [
            'announced_at' => gmdate('c'),
            'message_id' => $msgId,
            'forced' => $force,
        ];
        // Keep history tidy (last 50 releases)
        if (count($announced) > 50) {
            $announced = array_slice($announced, -50, null, true);
        }
        vc_discord_save_announced($announced);
    }

    return [
        'ok' => $ok,
        'sent' => $ok,
        'tag' => $tag,
        'http_code' => $code,
        'message_id' => $msgId,
        'error' => $ok ? '' : ($err !== '' ? $err : substr($respBody, 0, 200)),
    ];
}
