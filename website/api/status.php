<?php
declare(strict_types=1);

require_once __DIR__ . '/../includes/config.php';
require_once __DIR__ . '/../includes/community.php';

header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: public, max-age=20');

echo json_encode([
    'discord' => vc_discord_stats(),
    'garlic'  => vc_garlic_stats(),
    'server_time' => gmdate('c'),
], JSON_UNESCAPED_SLASHES | JSON_PRETTY_PRINT);
