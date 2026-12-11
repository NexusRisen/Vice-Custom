<?php
declare(strict_types=1);

require_once __DIR__ . '/includes/config.php';
require_once __DIR__ . '/includes/github.php';

header('Content-Type: application/xml; charset=utf-8');
header('X-Robots-Tag: noindex', false);

$gh = vc_github_releases();
$lastMod = !empty($gh['latest']['published_at'])
    ? gmdate('Y-m-d', strtotime($gh['latest']['published_at']) ?: time())
    : gmdate('Y-m-d');

$pages = [
    [
        'loc' => VC_BASE_URL . '/',
        'changefreq' => 'daily',
        'priority' => '1.0',
        'images' => [
            ['loc' => VC_BASE_URL . '/assets/screens/og-card.png', 'title' => 'Vice Custom GTA 6 & GTA VI Save Editor for PS5, Xbox Series, and PC'],
            ['loc' => VC_BASE_URL . '/assets/screens/garage-studio.png', 'title' => 'Vice Custom 3D Garage and Car Editor Studio for GTA 6'],
            ['loc' => VC_BASE_URL . '/assets/screens/garage-fleet.png', 'title' => 'GTA 6 Car Quick Actions Repair Fuel Clean Bigger Trunk and 25 Radio Stations'],
            ['loc' => VC_BASE_URL . '/assets/screens/trunk-editor.png', 'title' => 'GTA 6 Car Trunk Editor Capacity and Stash Bags in Vice Custom'],
            ['loc' => VC_BASE_URL . '/assets/screens/guns-consumables.png', 'title' => 'GTA 6 Pocket Consumables Zombix Adrenaline Coke Baggie Editor'],
            ['loc' => VC_BASE_URL . '/assets/screens/world-map-regions.png', 'title' => 'GTA 6 30 Leonida Map Regions Fog Unlocks in Vice Custom'],
            ['loc' => VC_BASE_URL . '/assets/screens/studio-editor.png', 'title' => 'Vice Custom GTA 6 Save Editor Main Studio Screen'],
            ['loc' => VC_BASE_URL . '/assets/screens/editor-money.png', 'title' => 'GTA VI Money and BuckMe Bank Account Save Editor'],
        ],
    ],
    [
        'loc' => VC_BASE_URL . '/showcase',
        'changefreq' => 'daily',
        'priority' => '0.96',
        'images' => [],
    ],
    [
        'loc' => VC_BASE_URL . '/gta-6-save-editor',
        'changefreq' => 'weekly',
        'priority' => '0.95',
        'images' => [
            ['loc' => VC_BASE_URL . '/assets/screens/garage-studio.png', 'title' => 'Vice Custom 3D Garage and Car Editor Studio for GTA 6'],
            ['loc' => VC_BASE_URL . '/assets/screens/garage-fleet.png', 'title' => 'GTA 6 Car Quick Actions Repair Fuel Clean Trunk and Radio Stations'],
            ['loc' => VC_BASE_URL . '/assets/screens/trunk-editor.png', 'title' => 'GTA 6 Car Trunk Editor with Stash Bags and Commodities'],
            ['loc' => VC_BASE_URL . '/assets/screens/guns-consumables.png', 'title' => 'GTA 6 Pocket Consumables Zombix Adrenaline Coke Baggie 0 to max'],
            ['loc' => VC_BASE_URL . '/assets/screens/world-map-regions.png', 'title' => 'GTA 6 30 Leonida Map Region Fog Unlocks'],
            ['loc' => VC_BASE_URL . '/assets/screens/studio-editor.png', 'title' => 'GTA 6 and GTA VI Save Editor Overview in Vice Custom'],
            ['loc' => VC_BASE_URL . '/assets/screens/magazine-styles.png', 'title' => 'GTA 6 WAiNK Magazine 28 Beards Hairstyles and Makeup Unlocks'],
            ['loc' => VC_BASE_URL . '/assets/screens/recent-saves.png', 'title' => 'Vice Custom Dated Recent Saves and Downloads Backup Manager'],
            ['loc' => VC_BASE_URL . '/assets/screens/streamer-mode.png', 'title' => 'Vice Custom Streamer Mode Privacy Settings for GTA 6'],
        ],
    ],
    [
        'loc' => VC_BASE_URL . '/ps5-gta-6-save-editor',
        'changefreq' => 'weekly',
        'priority' => '0.92',
        'images' => [
            ['loc' => VC_BASE_URL . '/assets/screens/console-connect.png', 'title' => 'PS5 GTA 6 Save Editor Wi-Fi Data Transfer and Console Connect'],
        ],
    ],
    [
        'loc' => VC_BASE_URL . '/xbox-gta-6-save-editor',
        'changefreq' => 'weekly',
        'priority' => '0.92',
        'images' => [
            ['loc' => VC_BASE_URL . '/assets/screens/console-connect.png', 'title' => 'Xbox Series X|S, VIctory, and Whiplash GTA 6 Save Editor'],
        ],
    ],
    [
        'loc' => VC_BASE_URL . '/releases.php',
        'changefreq' => 'daily',
        'priority' => '0.90',
        'images' => [
            ['loc' => VC_BASE_URL . '/assets/screens/windows-installer.png', 'title' => 'Vice Custom Windows Setup.exe Installer for GTA 6 Save Editor'],
        ],
    ],
    [
        'loc' => VC_BASE_URL . '/compare.php',
        'changefreq' => 'weekly',
        'priority' => '0.88',
        'images' => [
            ['loc' => VC_BASE_URL . '/assets/screens/splash-loader.png', 'title' => 'Vice Custom Desktop App vs Save Garage Comparison'],
        ],
    ],
    [
        'loc' => VC_BASE_URL . '/support.php',
        'changefreq' => 'weekly',
        'priority' => '0.80',
        'images' => [],
    ],
];

echo '<?xml version="1.0" encoding="UTF-8"?>' . "\n";
?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"
        xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">
<?php foreach ($pages as $p): ?>
  <url>
    <loc><?= vc_e($p['loc']) ?></loc>
    <lastmod><?= vc_e($lastMod) ?></lastmod>
    <changefreq><?= vc_e($p['changefreq']) ?></changefreq>
    <priority><?= vc_e($p['priority']) ?></priority>
<?php foreach ($p['images'] as $img): ?>
    <image:image>
      <image:loc><?= vc_e($img['loc']) ?></image:loc>
      <image:title><?= vc_e($img['title']) ?></image:title>
    </image:image>
<?php endforeach; ?>
  </url>
<?php endforeach; ?>
</urlset>
