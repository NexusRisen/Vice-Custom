<?php
declare(strict_types=1);

require_once __DIR__ . '/includes/config.php';

header('Content-Type: application/manifest+json; charset=utf-8');
header('Cache-Control: public, max-age=86400');

echo json_encode([
    'name' => 'Vice Custom - GTA 6 & GTA VI Save Editor',
    'short_name' => 'Vice Custom',
    'description' => 'Free open-source GTA 6 and GTA VI story save editor for Windows, macOS, Linux, PS5, Xbox Series X|S, VODKA, VIctory, and Whiplash saves.',
    'start_url' => '/',
    'scope' => '/',
    'display' => 'standalone',
    'orientation' => 'any',
    'background_color' => '#060814',
    'theme_color' => '#ff2e93',
    'categories' => ['utilities', 'games'],
    'icons' => [
        [
            'src' => '/assets/art/icon-128.png',
            'sizes' => '128x128',
            'type' => 'image/png',
            'purpose' => 'any',
        ],
        [
            'src' => '/assets/art/icon-512.png',
            'sizes' => '512x512',
            'type' => 'image/png',
            'purpose' => 'any maskable',
        ],
        [
            'src' => '/assets/art/icon.svg',
            'sizes' => 'any',
            'type' => 'image/svg+xml',
            'purpose' => 'any',
        ],
    ],
], JSON_UNESCAPED_SLASHES | JSON_PRETTY_PRINT);
