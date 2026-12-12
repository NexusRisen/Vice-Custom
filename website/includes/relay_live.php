<?php
declare(strict_types=1);

/**
 * Shared real-time Priority Relay lock & in-flight telemetry reader (zero secrets, zero PII).
 * Used by api/relay.php (/relay/status), api/status.php (homepage live bar), and relay-admin.php.
 */

const VC_RELAY_LOCK_DIR     = VC_CACHE_DIR . DIRECTORY_SEPARATOR . 'relay_locks';
const VC_RELAY_INFLIGHT_DIR = VC_CACHE_DIR . DIRECTORY_SEPARATOR . 'relay_inflight';
const VC_RELAY_STATS_FILE   = VC_CACHE_DIR . DIRECTORY_SEPARATOR . 'relay_stats.json';
const VC_RELAY_ERR_LOG      = VC_CACHE_DIR . DIRECTORY_SEPARATOR . 'relay_errors.log';

function vc_relay_live_max_concurrent(): int
{
    return defined('VC_RELAY_MAX_CONCURRENT')
        ? max(1, min(20, (int)VC_RELAY_MAX_CONCURRENT))
        : 20;
}

function vc_relay_live_enabled(): bool
{
    return defined('VC_RELAY_ENABLED') && (bool)VC_RELAY_ENABLED;
}

/**
 * Count currently locked save slots (0..$maxConc-1) and return their slot indices.
 */
function vc_relay_live_slot_locks(int $maxConc): array
{
    $busySlots = [];
    if (!is_dir(VC_RELAY_LOCK_DIR)) {
        return $busySlots;
    }
    for ($i = 0; $i < $maxConc; $i++) {
        $path = VC_RELAY_LOCK_DIR . DIRECTORY_SEPARATOR . sprintf('slot_%02d.lock', $i);
        if (!is_file($path)) {
            continue;
        }
        $fp = @fopen($path, 'c+');
        if (!$fp) {
            continue;
        }
        if (@flock($fp, LOCK_EX | LOCK_NB)) {
            @flock($fp, LOCK_UN);
            @fclose($fp);
        } else {
            $busySlots[] = $i;
            @fclose($fp);
        }
    }
    return $busySlots;
}

/**
 * Read all genuinely active in-flight relay requests (both save jobs and PPR key derivations).
 * Uses non-blocking flock probes so crashed/exited jobs never stick around as ghosts.
 */
function vc_relay_live_inflight(): array
{
    $items = [];
    if (!is_dir(VC_RELAY_INFLIGHT_DIR)) {
        return $items;
    }
    $files = @glob(VC_RELAY_INFLIGHT_DIR . DIRECTORY_SEPARATOR . '*.json');
    if (!is_array($files)) {
        return $items;
    }
    $now = microtime(true);
    foreach ($files as $path) {
        $fp = @fopen($path, 'c+');
        if (!$fp) {
            continue;
        }
        if (@flock($fp, LOCK_EX | LOCK_NB)) {
            // Unlocked = process already finished; clean up stale file if older than 2s
            $mtime = @filemtime($path);
            @flock($fp, LOCK_UN);
            @fclose($fp);
            if ($mtime === false || ($now - $mtime) > 2.0) {
                @unlink($path);
            }
            continue;
        }
        // Locked by an active PHP worker! Read its current JSON state non-destructively.
        @fclose($fp);
        $raw = @file_get_contents($path);
        $d = is_string($raw) && $raw !== '' ? json_decode($raw, true) : null;
        if (!is_array($d)) {
            continue;
        }
        $started = isset($d['started']) ? (float)$d['started'] : $now;
        $items[] = [
            'id' => (string)($d['id'] ?? basename($path, '.json')),
            'kind' => (string)($d['kind'] ?? 'save'),
            'op' => (string)($d['op'] ?? 'unknown'),
            'slot' => isset($d['slot']) && is_int($d['slot']) ? $d['slot'] : null,
            'stage' => (string)($d['stage'] ?? 'running'),
            'started' => $started,
            'elapsed_ms' => (int)max(0, round(($now - $started) * 1000.0)),
            'bytes' => (int)($d['bytes'] ?? 0),
            'ver' => (string)($d['ver'] ?? ''),
        ];
    }
    usort($items, static fn(array $a, array $b): int => ($a['started'] <=> $b['started']));
    return $items;
}

/**
 * Full real-time snapshot of local relay load (fast: local disk only, <15ms).
 */
function vc_relay_live_snapshot(): array
{
    $enabled = vc_relay_live_enabled();
    $maxConc = vc_relay_live_max_concurrent();
    $busySlots = vc_relay_live_slot_locks($maxConc);
    $inflight = vc_relay_live_inflight();

    $activeSaves = count($busySlots);
    $activeKeys = 0;
    $inflightSaves = 0;
    foreach ($inflight as $it) {
        if ($it['kind'] === 'keys') {
            $activeKeys++;
        } else {
            $inflightSaves++;
            if ($it['slot'] !== null && !in_array($it['slot'], $busySlots, true)) {
                $busySlots[] = $it['slot'];
            }
        }
    }
    sort($busySlots);
    $activeSaves = max($activeSaves, $inflightSaves);

    $state = !$enabled ? 'off'
        : ($activeSaves >= $maxConc ? 'busy'
        : ($activeSaves >= max(1, $maxConc - 3) ? 'queued' : 'idle'));

    return [
        'enabled' => $enabled,
        'state' => $state,
        'active' => $activeSaves,
        'active_saves' => $activeSaves,
        'active_keys' => $activeKeys,
        'total_active' => $activeSaves + $activeKeys,
        'capacity' => $maxConc,
        'busy_slots' => $busySlots,
        'inflight' => $inflight,
        'ts' => time(),
    ];
}
