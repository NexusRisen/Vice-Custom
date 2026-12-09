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
    ['loc' => VC_BASE_URL . '/',             'changefreq' => 'daily',  'priority' => '1.0'],
    ['loc' => VC_BASE_URL . '/editor.php',   'changefreq' => 'weekly', 'priority' => '0.95'],
    ['loc' => VC_BASE_URL . '/releases.php', 'changefreq' => 'daily',  'priority' => '0.9'],
    ['loc' => VC_BASE_URL . '/compare.php',  'changefreq' => 'weekly', 'priority' => '0.9'],
    ['loc' => VC_BASE_URL . '/support.php',  'changefreq' => 'weekly', 'priority' => '0.8'],
];

echo '<?xml version="1.0" encoding="UTF-8"?>' . "\n";
?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
<?php foreach ($pages as $p): ?>
  <url>
    <loc><?= vc_e($p['loc']) ?></loc>
    <lastmod><?= vc_e($lastMod) ?></lastmod>
    <changefreq><?= vc_e($p['changefreq']) ?></changefreq>
    <priority><?= vc_e($p['priority']) ?></priority>
  </url>
<?php endforeach; ?>
</urlset>
