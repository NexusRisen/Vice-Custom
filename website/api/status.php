<?php
declare(strict_types=1);

require_once __DIR__ . '/../includes/config.php';
require_once __DIR__ . '/../includes/community.php';
require_once __DIR__ . '/../includes/relay_live.php';

$secretFile = __DIR__ . '/../includes/garlic_secret.php';
if (is_file($secretFile)) {
    require_once $secretFile;
}

header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store, no-cache, must-revalidate');
header('X-LiteSpeed-Cache-Control: no-cache');

$live = vc_relay_live_snapshot();

echo json_encode([
    'discord' => vc_discord_stats(),
    'garlic'  => vc_garlic_stats(),
    'relay'   => [
        'enabled' => $live['enabled'],
        'state' => $live['state'],
        'active' => $live['active'],
        'active_saves' => $live['active_saves'],
        'active_keys' => $live['active_keys'],
        'capacity' => $live['capacity'],
        'ts' => $live['ts'],
    ],
    'server_time' => gmdate('c'),
], JSON_UNESCAPED_SLASHES);
