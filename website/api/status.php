<?php
declare(strict_types=1);

require_once __DIR__ . '/../includes/config.php';
require_once __DIR__ . '/../includes/community.php';
require_once __DIR__ . '/../includes/relay_live.php';
require_once __DIR__ . '/../includes/vc_worker_queue.php';

$secretFile = __DIR__ . '/../includes/garlic_secret.php';
if (is_file($secretFile)) {
    require_once $secretFile;
}

header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store, no-cache, must-revalidate');
header('X-LiteSpeed-Cache-Control: no-cache');

$live = vc_relay_live_snapshot();
$vcWorkerOnline = vc_worker_is_online('ps5', 30);
$vcSlots = $vcWorkerOnline ? vc_worker_slot_usage('ps5', 30) : ['active' => 0, 'capacity' => 0, 'busy' => false];
$state = $live['state'];
if (!$live['enabled']) {
    $state = 'off';
} elseif (!$vcWorkerOnline) {
    $state = 'down';
} elseif ($vcSlots['busy']) {
    $state = 'busy';
} elseif ($vcSlots['active'] > 0) {
    $state = 'queued';
} elseif ($state === 'off' || $state === 'down') {
    $state = 'idle';
}
$activeOut = $vcWorkerOnline ? max((int)$live['active'], (int)$vcSlots['active']) : (int)$live['active'];
$capOut = $vcWorkerOnline ? max((int)$live['capacity'], (int)$vcSlots['capacity']) : (int)$live['capacity'];

echo json_encode([
    'discord' => vc_discord_stats(),
    'garlic'  => vc_garlic_stats(),
    'relay'   => [
        'enabled' => $live['enabled'],
        'state' => $state,
        'worker_online' => $vcWorkerOnline,
        'active' => $activeOut,
        'active_saves' => max((int)$live['active_saves'], (int)$vcSlots['active']),
        'active_keys' => $live['active_keys'],
        'capacity' => $capOut,
        'ts' => $live['ts'],
    ],
    'server_time' => gmdate('c'),
], JSON_UNESCAPED_SLASHES);
