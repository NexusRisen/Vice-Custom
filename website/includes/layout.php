<?php
declare(strict_types=1);

require_once __DIR__ . '/config.php';
require_once __DIR__ . '/github.php';
require_once __DIR__ . '/community.php';

/**
 * Render the shared page header (Apple iOS & Android PWA meta, SEO, JSON-LD, sticky glass navbar).
 */
function vc_render_head(array $opts = []): void
{
    $gh = $opts['gh'] ?? vc_github_releases();
    $discord = $opts['discord'] ?? vc_discord_stats();
    $latest = $gh['latest'];
    $version = $latest['version'] ?? VC_FALLBACK_VERSION;
    $active = $opts['active'] ?? 'home';

    $title = $opts['title'] ?? (VC_SITE_NAME . ' - Free GTA VI Save Editor for Windows, macOS, Linux, PS5 & Xbox');
    $desc  = $opts['description'] ?? 'Vice Custom is a free GTA VI story save editor for Windows, macOS (Apple Silicon & Intel), and Linux / Steam Deck. Edits PS5, Xbox Series X|S, VODKA, VIctory, and Whiplash saves safely on your computer.';
    $keywords = $opts['keywords'] ?? 'GTA 6 save editor, GTA VI save editor, Vice Custom, PS5 GTA 6 save editor, Xbox GTA 6 save editor, GTA 6 NPC swap, GTA 6 body sliders, GTA 6 Jason Lucia car owner, GTA 6 eye colour, macOS GTA 6 save editor, Linux GTA 6 save editor, Steam Deck GTA 6 save editor';
    $path  = $opts['path'] ?? '/';
    $canonical = VC_BASE_URL . $path;
    $ogType = $opts['og_type'] ?? 'website';
    $ogImg = $opts['og_image'] ?? (VC_BASE_URL . '/assets/screens/og-card.png?v=1167');
    $ogImgW = (int)($opts['og_image_width'] ?? 1200);
    $ogImgH = (int)($opts['og_image_height'] ?? 630);
    $ogImgAlt = $opts['og_image_alt'] ?? 'Vice Custom GTA VI Save Editor for PS5, Xbox Series X|S, and PC';
    $schemaJson = $opts['schema'] ?? '';
    $breadcrumbs = is_array($opts['breadcrumbs'] ?? null) ? $opts['breadcrumbs'] : [];
    $installerUrl = $latest['portable']['url'] ?? $latest['installer']['url'] ?? VC_GITHUB_RELEASES_URL;
    $macosUrl = $latest['macos']['url'] ?? VC_GITHUB_RELEASES_URL;
    $linuxUrl = $latest['linux']['url'] ?? VC_GITHUB_RELEASES_URL;
    $assetV = $version . '.26';

    $breadcrumbSchema = '';
    if (!empty($breadcrumbs)) {
        $items = [];
        foreach (array_values($breadcrumbs) as $idx => $crumb) {
            $item = [
                '@type' => 'ListItem',
                'position' => $idx + 1,
                'name' => (string)($crumb['name'] ?? ''),
            ];
            if (!empty($crumb['url'])) {
                $item['item'] = str_starts_with((string)$crumb['url'], 'http')
                    ? (string)$crumb['url']
                    : (VC_BASE_URL . (string)$crumb['url']);
            }
            $items[] = $item;
        }
        $breadcrumbSchema = (string)json_encode([
            '@context' => 'https://schema.org',
            '@type' => 'BreadcrumbList',
            'itemListElement' => $items,
        ], JSON_UNESCAPED_SLASHES);
    }
?>
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <meta name="color-scheme" content="dark">
  <meta name="theme-color" content="#070918">
  <meta name="apple-mobile-web-app-capable" content="yes">
  <meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
  <meta name="apple-mobile-web-app-title" content="Vice Custom">
  <meta name="mobile-web-app-capable" content="yes">
  <meta name="format-detection" content="telephone=no">
  <title><?= vc_e($title) ?></title>
  <meta name="description" content="<?= vc_e($desc) ?>">
  <meta name="keywords" content="<?= vc_e($keywords) ?>">
  <meta name="author" content="NexusRisen">
  <meta name="robots" content="index, follow, max-image-preview:large, max-snippet:-1, max-video-preview:-1">
  <link rel="canonical" href="<?= vc_e($canonical) ?>">
  <link rel="manifest" href="/manifest.php">

  <meta property="og:type" content="<?= vc_e($ogType) ?>">
  <meta property="og:locale" content="en_US">
  <meta property="og:site_name" content="<?= vc_e(VC_SITE_NAME) ?>">
  <meta property="og:title" content="<?= vc_e($title) ?>">
  <meta property="og:description" content="<?= vc_e($desc) ?>">
  <meta property="og:url" content="<?= vc_e($canonical) ?>">
  <meta property="og:image" content="<?= vc_e($ogImg) ?>">
  <meta property="og:image:type" content="image/png">
  <meta property="og:image:width" content="<?= $ogImgW ?>">
  <meta property="og:image:height" content="<?= $ogImgH ?>">
  <meta property="og:image:alt" content="<?= vc_e($ogImgAlt) ?>">

  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="<?= vc_e($title) ?>">
  <meta name="twitter:description" content="<?= vc_e($desc) ?>">
  <meta name="twitter:image" content="<?= vc_e($ogImg) ?>">
  <meta name="twitter:image:alt" content="<?= vc_e($ogImgAlt) ?>">

  <link rel="icon" href="/assets/art/icon.svg" type="image/svg+xml">
  <link rel="apple-touch-icon" sizes="512x512" href="/assets/art/icon-512.png">
  <link rel="apple-touch-icon" sizes="128x128" href="/assets/art/icon-128.png">
  <link rel="preload" href="/assets/fonts/archivo-display.woff2" as="font" type="font/woff2" crossorigin>
  <link rel="preload" href="/assets/fonts/onest-text.woff2" as="font" type="font/woff2" crossorigin>
  <link rel="stylesheet" href="/assets/css/miami.css?v=<?= vc_e($assetV) ?>">
<?php if ($schemaJson !== ''): ?>
  <script type="application/ld+json"><?= $schemaJson ?></script>
<?php endif; ?>
<?php if ($breadcrumbSchema !== ''): ?>
  <script type="application/ld+json"><?= $breadcrumbSchema ?></script>
<?php endif; ?>
</head>
<body data-active-page="<?= vc_e($active) ?>">
  <div class="vc-deco-bar" aria-hidden="true"></div>
  <header class="vc-nav">
    <div class="vc-wrap vc-nav-inner">
      <a class="vc-brand" href="/" aria-label="Vice Custom GTA VI Save Editor Home">
        <img class="vc-brand-logo" src="/assets/art/icon.svg" alt="Vice Custom logo" width="38" height="38">
        <span class="vc-brand-text">
          <span class="vc-brand-name">Vice Custom</span>
          <span class="vc-brand-sub">GTA VI SAVE EDITOR</span>
        </span>
      </a>

      <nav class="vc-nav-links" aria-label="Main navigation">
        <a href="/" class="<?= $active === 'home' ? 'active' : '' ?>">Home</a>
        <a href="/why-vice-custom" class="<?= $active === 'compare' ? 'active' : '' ?>">Why VC</a>
        <a href="/showcase" class="<?= $active === 'showcase' ? 'active' : '' ?>">Showcase</a>
        <a href="/gta-6-save-editor" class="<?= $active === 'guides' ? 'active' : '' ?>">Guides</a>
        <a href="/releases.php" class="<?= $active === 'releases' ? 'active' : '' ?>">Releases</a>
        <a href="/jb" class="<?= $active === 'jb' ? 'active' : '' ?>">PS5 JB</a>
        <a href="/host" class="<?= $active === 'host' ? 'active' : '' ?>">Host</a>
        <a href="/support.php" class="<?= $active === 'support' ? 'active' : '' ?>">Support</a>
        <div class="vc-drawer-extras">
          <a class="vc-btn vc-btn-sm vc-btn-glass" href="/why-vice-custom">Why Vice Custom (Comparison)</a>
          <a class="vc-btn vc-btn-sm vc-btn-glass" href="/ps5-gta-6-save-editor">PS5 Save Editor Guide</a>
          <a class="vc-btn vc-btn-sm vc-btn-glass" href="/xbox-gta-6-save-editor">Xbox &amp; PC Save Guide</a>
          <a class="vc-btn vc-btn-sm vc-btn-discord" href="<?= vc_e(VC_DISCORD_URL) ?>" target="_blank" rel="noopener noreferrer">
            <span class="vc-dot" style="background:#38e59b;"></span>
            Discord &middot; <?= (int)($discord['online'] ?? 0) ?> online
          </a>
          <a class="vc-btn vc-btn-sm vc-btn-sunset" href="<?= vc_e($installerUrl) ?>">
            Download for Windows (v<?= vc_e($version) ?>)
          </a>
          <a class="vc-btn vc-btn-sm vc-btn-glass" href="<?= vc_e($macosUrl) ?>">
            Download for macOS
          </a>
          <a class="vc-btn vc-btn-sm vc-btn-glass" href="<?= vc_e($linuxUrl) ?>">
            Download for Linux
          </a>
        </div>
      </nav>

      <div class="vc-nav-actions">
        <a class="vc-live-pill" href="<?= vc_e(VC_DISCORD_URL) ?>" target="_blank" rel="noopener noreferrer" title="Join official Vice Custom Discord">
          <span class="vc-dot"></span>
          <span>Discord</span>
          <span id="vc-live-discord-online" class="vc-muted"><?= (int)($discord['online'] ?? 0) ?> online</span>
        </a>
        <a class="vc-btn vc-btn-sm vc-btn-sunset vc-nav-dl" href="<?= vc_e($installerUrl) ?>">
          <span class="vc-dl-full">Download v<?= vc_e($version) ?></span>
          <span class="vc-dl-short">v<?= vc_e($version) ?></span>
        </a>
        <button class="vc-nav-toggle" type="button" aria-label="Toggle navigation menu" aria-expanded="false">
          <svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round"><path d="M4 7h16M4 12h16M4 17h16"/></svg>
        </button>
      </div>
    </div>
  </header>
<?php
    $vcAnnCfgFile = (defined('VC_CACHE_DIR') ? VC_CACHE_DIR : dirname(__DIR__) . '/cache') . '/relay_guard_cfg.json';
    $vcAnnText = '';
    $vcAnnId = '';
    if (is_file($vcAnnCfgFile)) {
        $vcAnnRaw = @file_get_contents($vcAnnCfgFile);
        $vcAnnDec = is_string($vcAnnRaw) && $vcAnnRaw !== '' ? json_decode($vcAnnRaw, true) : null;
        if (is_array($vcAnnDec) && !empty($vcAnnDec['announcement']) && is_string($vcAnnDec['announcement'])) {
            $vcAnnText = trim($vcAnnDec['announcement']);
            $vcAnnId = (string)($vcAnnDec['announcement_id'] ?? substr(sha1($vcAnnText), 0, 12));
        }
    }
    if ($vcAnnText !== ''):
?>
  <div class="vc-site-ann-bar" id="vc-site-ann" data-ann-id="<?= vc_e($vcAnnId) ?>" role="region" aria-label="Announcement">
    <style>
      .vc-site-ann-bar{position:relative;z-index:40;width:100%;background:linear-gradient(90deg,rgba(255,62,165,.12) 0%,rgba(14,12,28,.96) 25%,rgba(14,12,28,.96) 75%,rgba(34,211,238,.12) 100%);border-bottom:1px solid rgba(255,255,255,.09)}
      .vc-site-ann-bar.is-hidden{background:none;border-bottom:0;height:0;overflow:visible}
      .vc-site-ann{max-width:1200px;margin:0 auto;padding:9px 24px;display:flex;align-items:center;justify-content:center;gap:12px;position:relative}
      .vc-site-ann-bar.is-hidden .vc-site-ann{display:none}
      .vc-site-ann-badge{display:inline-flex;align-items:center;gap:5px;padding:3px 9px;border-radius:999px;font-size:10.5px;font-weight:800;text-transform:uppercase;letter-spacing:.06em;color:#0b0816;background:linear-gradient(90deg,#ff4db0,#ffb347);flex:none;line-height:1.2}
      .vc-site-ann-body{margin:0;font-size:13.5px;font-weight:500;line-height:1.45;color:#f8fafc;overflow-wrap:anywhere;text-align:center;padding-right:28px}
      .vc-site-ann-btn{position:absolute;right:20px;top:50%;transform:translateY(-50%);width:26px;height:26px;display:inline-flex;align-items:center;justify-content:center;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.12);color:rgba(241,245,249,.75);border-radius:999px;font-size:15px;line-height:1;cursor:pointer;transition:background .15s ease,color .15s ease}
      .vc-site-ann-btn:hover{background:rgba(255,255,255,.16);color:#fff}
      .vc-site-ann-reopen{display:none;position:absolute;right:20px;top:8px;align-items:center;gap:6px;padding:4px 11px;border-radius:999px;background:rgba(14,12,28,.88);border:1px solid rgba(255,77,176,.35);color:#f8fafc;font-size:11.5px;font-weight:600;cursor:pointer;backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px);box-shadow:0 4px 14px rgba(0,0,0,.35);transition:border-color .15s ease,background .15s ease}
      .vc-site-ann-reopen:hover{background:rgba(30,22,56,.96);border-color:rgba(255,77,176,.65)}
      .vc-site-ann-bar.is-hidden .vc-site-ann-reopen{display:inline-flex}
    </style>
    <div class="vc-site-ann">
      <span class="vc-site-ann-badge">
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 11v2a1 1 0 0 0 1 1h2l4 5V5L6 10H4a1 1 0 0 0-1 1z"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/></svg>
        Announcement
      </span>
      <p class="vc-site-ann-body"><?= nl2br(vc_e($vcAnnText)) ?></p>
      <button type="button" class="vc-site-ann-btn" id="vc-site-ann-close" title="Hide announcement" aria-label="Hide announcement">&times;</button>
    </div>
    <button type="button" class="vc-site-ann-reopen" id="vc-site-ann-open" aria-label="Show announcement">
      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#ff4db0" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 11v2a1 1 0 0 0 1 1h2l4 5V5L6 10H4a1 1 0 0 0-1 1z"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/></svg>
      Show announcement
    </button>
    <script>
      (function(){
        var w = document.getElementById('vc-site-ann'), closeBtn = document.getElementById('vc-site-ann-close'), openBtn = document.getElementById('vc-site-ann-open');
        if (!w || !closeBtn || !openBtn) return;
        var id = w.getAttribute('data-ann-id') || '', key = 'vc-site-ann-dismissed';
        function setHidden(h){
          w.classList.toggle('is-hidden', h);
          try { if (h && id) localStorage.setItem(key, id); else localStorage.removeItem(key); } catch(_) {}
        }
        try { if (id && localStorage.getItem(key) === id) w.classList.add('is-hidden'); } catch(_) {}
        closeBtn.addEventListener('click', function(){ setHidden(true); });
        openBtn.addEventListener('click', function(){ setHidden(false); });
      })();
    </script>
  </div>
<?php
    endif;
}

/**
 * Render clean visual breadcrumbs matching BreadcrumbList JSON-LD.
 */
function vc_render_breadcrumbs(array $crumbs): void
{
    if (empty($crumbs)) {
        return;
    }
    echo '<nav class="vc-breadcrumb" aria-label="Breadcrumb"><ol>';
    $lastIdx = count($crumbs) - 1;
    foreach (array_values($crumbs) as $idx => $crumb) {
        $name = vc_e((string)($crumb['name'] ?? ''));
        $url = (string)($crumb['url'] ?? '');
        echo '<li>';
        if ($idx < $lastIdx && $url !== '') {
            echo '<a href="' . vc_e($url) . '">' . $name . '</a>';
        } else {
            echo '<span aria-current="page">' . $name . '</span>';
        }
        echo '</li>';
    }
    echo '</ol></nav>';
}

/**
 * Render the shared footer (GPL v3 + NOTICE section 7 compliant) + Native Mobile Bottom Dock.
 */
function vc_render_footer(array $gh = [], string $active = ''): void
{
    $latest = $gh['latest'] ?? [];
    $version = $latest['version'] ?? VC_FALLBACK_VERSION;
    $installerUrl = $latest['portable']['url'] ?? $latest['installer']['url'] ?? VC_GITHUB_RELEASES_URL;
    $macosUrl = $latest['macos']['url'] ?? VC_GITHUB_RELEASES_URL;
    $linuxUrl = $latest['linux']['url'] ?? VC_GITHUB_RELEASES_URL;
    $assetV = $version . '.26';
    $script = basename((string)($_SERVER['SCRIPT_NAME'] ?? 'index.php'));
    if ($active === '') {
        $active = match ($script) {
            'showcase.php' => 'showcase',
            'why-vice-custom.php' => 'compare',
            'releases.php' => 'releases',
            'support.php'  => 'support',
            'gta-6-save-editor.php', 'ps5-gta-6-save-editor.php', 'xbox-gta-6-save-editor.php' => 'guides',
            default        => 'home',
        };
    }
?>
  <footer class="vc-footer">
    <div class="vc-wrap">
      <div class="vc-footer-grid">
        <div>
          <a class="vc-brand" href="/" style="margin-bottom:14px;">
            <img class="vc-brand-logo" src="/assets/art/icon.svg" alt="Vice Custom logo" width="36" height="36">
            <span class="vc-brand-text">
              <span class="vc-brand-name">Vice Custom</span>
              <span class="vc-brand-sub">GTA VI SAVE EDITOR</span>
            </span>
          </a>
          <p class="vc-muted" style="max-width:340px;font-size:0.9rem;margin:0 0 14px;">
            Free, open-source GTA VI story save editor for PS5, Xbox Series X|S, VODKA, VIctory, and Whiplash saves. Runs natively on Windows, macOS, and Linux / Steam Deck.
          </p>
          <div style="display:flex;flex-wrap:wrap;gap:8px;">
            <span class="vc-pill pink">v<?= vc_e($version) ?> Live</span>
            <span class="vc-pill cyan">Ed25519 Signed</span>
            <span class="vc-pill green">GNU GPL v3</span>
          </div>
        </div>

        <div>
          <h4>Save Editor</h4>
          <ul>
            <li><a href="/">Vice Custom Home</a></li>
            <li><a href="/why-vice-custom">Why Vice Custom (vs Save Garage)</a></li>
            <li><a href="/showcase">Community Showcase (Codes)</a></li>
            <li><a href="/gta-6-save-editor">GTA VI Save Editor</a></li>
            <li><a href="/releases.php">Downloads &amp; Changelogs</a></li>
            <li><a href="<?= vc_e($installerUrl) ?>">Download for Windows (Setup.exe)</a></li>
            <li><a href="<?= vc_e($macosUrl) ?>">Download for macOS (M1-M4 &amp; Intel)</a></li>
            <li><a href="<?= vc_e($linuxUrl) ?>">Download for Linux / Steam Deck</a></li>
          </ul>
        </div>

        <div>
          <h4>Consoles &amp; Guides</h4>
          <ul>
            <li><a href="/ps5-gta-6-save-editor">PS5 GTA 6 Save Editor Guide</a></li>
            <li><a href="/xbox-gta-6-save-editor">Xbox Series &amp; PC Save Editor</a></li>
            <li><a href="/support.php">PS5 Fixes &amp; Troubleshooting</a></li>
            <li><a href="/sitemap.xml">XML Sitemap</a></li>
          </ul>
        </div>

        <div>
          <h4>Community &amp; Support</h4>
          <ul>
            <li><a href="<?= vc_e(VC_DISCORD_URL) ?>" target="_blank" rel="noopener noreferrer">Discord (discord.gg/vicecustom)</a></li>
            <li><a href="<?= vc_e(VC_GITHUB_URL) ?>" target="_blank" rel="noopener noreferrer">GitHub Source &amp; SHA-256</a></li>
            <li><a href="<?= vc_e(VC_PAYPAL_BASE) ?>" target="_blank" rel="noopener noreferrer">Tip via PayPal / Venmo</a></li>
            <li><a href="<?= vc_e(VC_STRIPE_KOFI_URL) ?>" target="_blank" rel="noopener noreferrer">Card / Apple Pay / Google Pay</a></li>
            <li><a href="/LICENSE">GNU GPL v3</a> &middot; <a href="/NOTICE">Upstream NOTICE</a></li>
          </ul>
        </div>
      </div>

      <div class="vc-legal-bar">
        <div>
          <strong>Independent Modified Version:</strong> Vice Custom is an independent modified version of Save Garage maintained by NexusRisen and is not the official Save Garage release, nor is it made, checked, or supported by NotHGM.
        </div>
        <div>
          <?= vc_e(VC_UPSTREAM_TEXT) ?> (<a href="<?= vc_e(VC_UPSTREAM_REPO) ?>" target="_blank" rel="noopener noreferrer"><?= vc_e(VC_UPSTREAM_REPO) ?></a>)
          &middot;
          <a href="<?= vc_e(VC_UPSTREAM_SUPPORT) ?>" target="_blank" rel="noopener noreferrer">Support Save Garage</a>
          &middot;
          Voluntary tips through Vice Custom go directly to NexusRisen (independent of Save Garage / NotHGM).
        </div>
        <div>
          Grand Theft Auto VI (GTA 6) and Leonida artwork are &copy; Rockstar Games / Take-Two Interactive. Vice Custom is a fan-made tool and is not affiliated with, approved, or endorsed by Rockstar Games, Take-Two Interactive, Sony, or Microsoft.
        </div>
      </div>
    </div>
  </footer>

  <!-- Native Mobile Bottom Dock (Apple iOS & Android safe-area aware) -->
  <nav class="vc-mobile-dock" aria-label="Mobile quick navigation">
    <a href="/" class="<?= $active === 'home' ? 'is-active' : '' ?>">
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V20a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9.5"/></svg>
      <span>Home</span>
    </a>
    <a href="/showcase" class="<?= $active === 'showcase' ? 'is-active' : '' ?>">
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/></svg>
      <span>Showcase</span>
    </a>
    <a href="/releases.php" class="<?= $active === 'releases' ? 'is-active' : '' ?>">
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M12 15V3"/><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5"/></svg>
      <span>Releases</span>
    </a>
    <a href="/gta-6-save-editor" class="<?= $active === 'guides' ? 'is-active' : '' ?>">
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1 0-5H20"/></svg>
      <span>Guides</span>
    </a>
    <a href="/support.php" class="<?= $active === 'support' ? 'is-active' : '' ?>">
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>
      <span>Support</span>
    </a>
  </nav>

  <!-- Image Lightbox Modal -->
  <div id="vc-lightbox" class="vc-lightbox" aria-hidden="true" role="dialog">
    <button class="vc-lightbox-close" type="button" aria-label="Close preview">&times;</button>
    <img id="vc-lightbox-img" src="" alt="Vice Custom screenshot preview">
  </div>

  <script defer src="/assets/js/miami.js?v=<?= vc_e($assetV) ?>"></script>
</body>
</html>
<?php
}
