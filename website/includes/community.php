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
        'name' => 'Vice Custom',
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
            'name' => (string)($guild['name'] ?? 'Vice Custom'),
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
        'free_running' => null,
        'free_queue_closed' => false,
        'free_queue_cooldown' => false,
        'free_queue_reopen_in' => 0,
        'free_open' => false,
        'priority_open' => false,
        'priority_queued' => null,
        'priority_running' => null,
        'workers_online' => null,
        'online_now' => null,
        'ppr_per_min' => null,
        'status' => 'unknown',
    ];

    return vc_cache_remember('garlic_public_stats_v2', VC_GARLIC_CACHE_TTL, static function (): ?array {
        $res = vc_http_get('https://garlicsaves.com/api/v1/stats', 5);
        if (!$res['ok']) {
            return null;
        }
        $d = json_decode($res['body'], true);
        if (!is_array($d)) {
            return null;
        }
        $freeQ = isset($d['free_queued']) ? (int)$d['free_queued'] : (int)($d['queued'] ?? 0);
        $freeRun = (int)($d['free_running'] ?? 0);
        $prioQ = (int)($d['priority_queued'] ?? 0);
        $prioRun = (int)($d['priority_running'] ?? 0);
        $freeClosed = !empty($d['free_queue_closed']);
        $freeCooldown = !empty($d['free_queue_cooldown']);
        $freeReopen = max(0, (int)($d['free_queue_reopen_in'] ?? 0));
        $workers = (int)($d['workers_online'] ?? 0);
        $activeWorkers = $workers > 0 ? $workers : ($freeRun + $prioRun);
        $freeOpen = $activeWorkers > 0 && !$freeClosed && !$freeCooldown;
        $prioOpen = $activeWorkers > 0;
        $status = 'fast';
        if ($activeWorkers <= 0) {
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
            'free_running' => $freeRun,
            'free_queue_closed' => $freeClosed,
            'free_queue_cooldown' => $freeCooldown,
            'free_queue_reopen_in' => $freeReopen,
            'free_open' => $freeOpen,
            'priority_open' => $prioOpen,
            'priority_queued' => $prioQ,
            'priority_running' => $prioRun,
            'workers_online' => $workers,
            'online_now' => (int)($d['online_now'] ?? 0),
            'ppr_per_min' => isset($d['stats']['ppr_submissions_per_min']) ? (int)$d['stats']['ppr_submissions_per_min'] : null,
            'status' => $status,
            'checked_at' => gmdate('c'),
        ];
    }, $fallback);
}

/**
 * Standardized SSR display labels for GarlicSaves live tiles (matches miami.js 1:1).
 */
function vc_garlic_ui(array $g): array
{
    if (empty($g['ok'])) {
        return [
            'headline' => 'Free Account + Optional Priority',
            'sub' => 'GarlicSaves Free · Optional Priority · Local PS5',
            'free_value' => '-',
            'free_sub' => 'Checked live in-app',
            'workers_value' => '-',
            'prio_sub' => 'Priority optional',
            'color' => '',
        ];
    }
    $w = (int)($g['workers_online'] ?? 0);
    $fq = (int)($g['free_queued'] ?? ($g['queued'] ?? 0));
    $pq = (int)($g['priority_queued'] ?? 0);
    $closed = !empty($g['free_queue_closed']);
    $cooldown = !$closed && !empty($g['free_queue_cooldown']);
    $reopen = max(0, (int)($g['free_queue_reopen_in'] ?? 0));
    $reopenTxt = '';
    if ($reopen > 0) {
        $reopenTxt = $reopen < 60 ? ('~' . $reopen . 's') : ('~' . max(1, (int)round($reopen / 60)) . ' min');
    }

    if ($w <= 0) {
        return [
            'headline' => 'Offline · 0 workers',
            'sub' => 'Local PS5 & Backup failback ready',
            'free_value' => 'Offline',
            'free_sub' => 'No GarlicSaves workers online',
            'workers_value' => '0',
            'prio_sub' => 'Local PS5 / Backup ready',
            'color' => '#ff9bc2',
        ];
    }
    if ($closed) {
        return [
            'headline' => 'Free Closed · ' . $w . ' workers',
            'sub' => 'Auto-opens with free · Priority Q: ' . $pq . ' (optional)',
            'free_value' => 'Closed',
            'free_sub' => 'Waiting for GarlicSaves free · Priority optional',
            'workers_value' => (string)$w,
            'prio_sub' => 'Optional Priority Q: ' . $pq,
            'color' => '#ff9bc2',
        ];
    }
    if ($cooldown) {
        return [
            'headline' => 'Free Cooldown · ' . $w . ' workers',
            'sub' => ($reopenTxt !== '' ? 'Reopens ' . $reopenTxt : 'Reopens soon') . ' · Priority Q: ' . $pq . ' (optional)',
            'free_value' => 'Cooldown',
            'free_sub' => ($reopenTxt !== '' ? 'Reopens in ' . $reopenTxt : 'Free queue paused') . ' · Priority optional',
            'workers_value' => (string)$w,
            'prio_sub' => 'Optional Priority Q: ' . $pq,
            'color' => '#ffd485',
        ];
    }
    return [
        'headline' => $w . ' Workers',
        'sub' => 'Free Q: ' . $fq . ' · Priority Q: ' . $pq . ' (optional)',
        'free_value' => 'Open (' . $fq . ')',
        'free_sub' => $fq <= 25 ? 'Free queue open and fast' : 'Free queue open · busy right now',
        'workers_value' => (string)$w,
        'prio_sub' => 'Optional Priority Q: ' . $pq,
        'color' => $fq <= 25 ? '#7af5b1' : '#ffd485',
    ];
}
