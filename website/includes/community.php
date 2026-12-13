<?php
declare(strict_types=1);

require_once __DIR__ . '/config.php';

/**
 * Live Discord server invite statistics (discord.gg/vicecustom).
 */
function vc_discord_stats(): array
{
    $fallback = [
        'ok' => false,
        'name' => 'Vice Customs',
        'code' => VC_DISCORD_INVITE_CODE,
        'url' => VC_DISCORD_URL,
        'members' => 33,
        'online' => 2,
        'icon' => null,
    ];

    return vc_cache_remember('discord_invite_v1', VC_COMMUNITY_CACHE_TTL, static function (): ?array {
        $url = 'https://discord.com/api/v9/invites/' . rawurlencode(VC_DISCORD_INVITE_CODE) . '?with_counts=true';
        $res = vc_http_get($url, 6);
        if (!$res['ok']) {
            return null;
        }
        $d = json_decode($res['body'], true);
        if (!is_array($d) || empty($d['guild'])) {
            return null;
        }
        $guild = $d['guild'];
        $icon = null;
        if (!empty($guild['id']) && !empty($guild['icon'])) {
            $icon = 'https://cdn.discordapp.com/icons/' . rawurlencode((string)$guild['id']) . '/' . rawurlencode((string)$guild['icon']) . '.png?size=128';
        }
        return [
            'ok' => true,
            'name' => (string)($guild['name'] ?? 'Vice Customs'),
            'code' => VC_DISCORD_INVITE_CODE,
            'url' => VC_DISCORD_URL,
            'members' => (int)($d['approximate_member_count'] ?? 0),
            'online' => (int)($d['approximate_presence_count'] ?? 0),
            'icon' => $icon,
        ];
    }, $fallback);
}

/**
 * Public GarlicSaves worker & ppr_derive queue telemetry (zero auth key sent).
 */
function vc_garlic_stats(): array
{
    $fallback = [
        'ok' => false,
        'queued' => null,
        'free_queued' => null,
        'priority_queued' => null,
        'workers_online' => null,
        'online_now' => null,
        'ppr_per_min' => null,
        'status' => 'unknown',
    ];

    return vc_cache_remember('garlic_public_stats_v1', VC_GARLIC_CACHE_TTL, static function (): ?array {
        $res = vc_http_get('https://garlicsaves.com/api/v1/stats', 5);
        if (!$res['ok']) {
            return null;
        }
        $d = json_decode($res['body'], true);
        if (!is_array($d)) {
            return null;
        }
        $freeQ = isset($d['free_queued']) ? (int)$d['free_queued'] : (int)($d['queued'] ?? 0);
        $freeClosed = !empty($d['free_queue_closed']);
        $freeCooldown = !empty($d['free_queue_cooldown']);
        $freeReopen = (int)($d['free_queue_reopen_in'] ?? 0);
        $workers = (int)($d['workers_online'] ?? 0);
        $status = 'fast';
        if ($workers <= 0) {
            $status = 'offline';
        } elseif ($freeClosed) {
            $status = 'closed';
        } elseif ($freeCooldown) {
            $status = 'cooldown';
        } elseif ($freeQ > 60) {
            $status = 'busy';
        } elseif ($freeQ > 15) {
            $status = 'moderate';
        }
        return [
            'ok' => true,
            'queued' => (int)($d['queued'] ?? $freeQ),
            'free_queued' => $freeQ,
            'free_queue_closed' => $freeClosed,
            'free_queue_cooldown' => $freeCooldown,
            'free_queue_reopen_in' => $freeReopen,
            'priority_queued' => (int)($d['priority_queued'] ?? 0),
            'workers_online' => $workers,
            'online_now' => (int)($d['online_now'] ?? 0),
            'ppr_per_min' => isset($d['stats']['ppr_submissions_per_min']) ? (int)$d['stats']['ppr_submissions_per_min'] : null,
            'status' => $status,
            'checked_at' => gmdate('c'),
        ];
    }, $fallback);
}
