<?php
declare(strict_types=1);

/**
 * Shared real-time Priority Relay pool, lock & in-flight telemetry reader (zero PII; never exposes keys).
 * Supports multi-key pooling via VC_GARLIC_POOL (e.g. 2x 20-slot Service keys = 40 concurrent save slots).
 */

const VC_RELAY_LOCK_DIR     = VC_CACHE_DIR . DIRECTORY_SEPARATOR . 'relay_locks';
const VC_RELAY_INFLIGHT_DIR = VC_CACHE_DIR . DIRECTORY_SEPARATOR . 'relay_inflight';
const VC_RELAY_STATS_FILE   = VC_CACHE_DIR . DIRECTORY_SEPARATOR . 'relay_stats.json';
const VC_RELAY_ERR_LOG      = VC_CACHE_DIR . DIRECTORY_SEPARATOR . 'relay_errors.log';

function vc_relay_live_enabled(): bool
{
    return defined('VC_RELAY_ENABLED') && (bool)VC_RELAY_ENABLED;
}

/**
 * Normalized server-side GarlicSaves backend pool.
 * Each item: ['id', 'label', 'key', 'install_id', 'slot_start', 'capacity'].
 * NEVER expose 'key' or 'install_id' in any HTTP/JSON response!
 */
function vc_relay_pool_backends(): array
{
    $pool = [];
    $slotStart = 0;

    if (defined('VC_GARLIC_POOL') && is_array(VC_GARLIC_POOL)) {
        foreach (VC_GARLIC_POOL as $idx => $entry) {
            if (!is_array($entry)) {
                continue;
            }
            $key = trim((string)($entry['key'] ?? ''));
            $iid = trim((string)($entry['install_id'] ?? ''));
            if ($key === '' || $iid === '') {
                continue;
            }
            $cap = max(1, min(50, (int)($entry['max_concurrent'] ?? 20)));
            $id = preg_replace('/[^a-zA-Z0-9_-]/', '', (string)($entry['id'] ?? ('k' . ($idx + 1)))) ?: ('k' . ($idx + 1));
            $label = trim((string)($entry['label'] ?? $id)) ?: $id;
            $pool[] = [
                'id' => $id,
                'label' => $label,
                'key' => $key,
                'install_id' => $iid,
                'slot_start' => $slotStart,
                'capacity' => $cap,
            ];
            $slotStart += $cap;
        }
    }

    if (count($pool) === 0) {
        $key = defined('VC_GARLIC_SERVICE_KEY')
            ? trim((string)VC_GARLIC_SERVICE_KEY)
            : trim((string)(getenv('VC_GARLIC_SERVICE_KEY') ?: ''));
        $iid = defined('VC_GARLIC_INSTALLATION_ID')
            ? trim((string)VC_GARLIC_INSTALLATION_ID)
            : trim((string)(getenv('VC_GARLIC_INSTALLATION_ID') ?: ''));
        if ($key !== '' && $iid !== '') {
            $cap = defined('VC_RELAY_MAX_CONCURRENT') ? max(1, min(50, (int)VC_RELAY_MAX_CONCURRENT)) : 20;
            $pool[] = [
                'id' => 'k1',
                'label' => 'Primary',
                'key' => $key,
                'install_id' => $iid,
                'slot_start' => 0,
                'capacity' => $cap,
            ];
            $slotStart = $cap;
        }
    }

    return $pool;
}

function vc_relay_live_max_concurrent(): int
{
    $pool = vc_relay_pool_backends();
    if (count($pool) > 0) {
        $sum = 0;
        foreach ($pool as $be) {
            $sum += (int)$be['capacity'];
        }
        return max(1, min(100, $sum));
    }
    return defined('VC_RELAY_MAX_CONCURRENT')
        ? max(1, min(100, (int)VC_RELAY_MAX_CONCURRENT))
        : 20;
}

/**
 * Return busy slot indices within [$start, $start + $count).
 */
function vc_relay_live_slot_locks(int $count, int $start = 0): array
{
    $busySlots = [];
    if (!is_dir(VC_RELAY_LOCK_DIR)) {
        return $busySlots;
    }
    $end = $start + $count;
    for ($i = $start; $i < $end; $i++) {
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
            $mtime = @filemtime($path);
            @flock($fp, LOCK_UN);
            @fclose($fp);
            if ($mtime === false || ($now - $mtime) > 2.0) {
                @unlink($path);
            }
            continue;
        }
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
            'pool' => (string)($d['pool'] ?? ''),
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
 * Full real-time snapshot of local relay load across all pooled keys (local disk only, <15ms).
 * Contains ZERO secrets or PII.
 */
function vc_relay_live_snapshot(): array
{
    $enabled = vc_relay_live_enabled();
    $pool = vc_relay_pool_backends();
    $maxConc = vc_relay_live_max_concurrent();
    $busySlots = vc_relay_live_slot_locks($maxConc, 0);
    $inflight = vc_relay_live_inflight();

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
    $activeSaves = max(count($busySlots), $inflightSaves);

    $poolsOut = [];
    foreach ($pool as $be) {
        $start = (int)$be['slot_start'];
        $cap = (int)$be['capacity'];
        $end = $start + $cap;
        $pBusy = [];
        foreach ($busySlots as $s) {
            if ($s >= $start && $s < $end) {
                $pBusy[] = $s;
            }
        }
        $poolsOut[] = [
            'id' => $be['id'],
            'label' => $be['label'],
            'slot_start' => $start,
            'capacity' => $cap,
            'active' => count($pBusy),
            'busy_slots' => $pBusy,
        ];
    }

    $state = !$enabled ? 'off'
        : ($activeSaves >= $maxConc ? 'busy'
        : ($activeSaves >= max(1, $maxConc - 4) ? 'queued' : 'idle'));

    return [
        'enabled' => $enabled,
        'state' => $state,
        'active' => $activeSaves,
        'active_saves' => $activeSaves,
        'active_keys' => $activeKeys,
        'total_active' => $activeSaves + $activeKeys,
        'capacity' => $maxConc,
        'busy_slots' => $busySlots,
        'pools' => $poolsOut,
        'inflight' => $inflight,
        'ts' => time(),
    ];
}
