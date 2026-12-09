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

    $title = $opts['title'] ?? (VC_SITE_NAME . ' - GTA VI Save Editor for PS5, Xbox & PC (Save Garage Alternative)');
    $desc  = $opts['description'] ?? 'Vice Custom is a free Windows desktop app and web save editor for GTA VI story saves on PS5, Xbox Series, VIctory, and Whiplash. An independent Save Garage alternative with a real installer, live GarlicSaves queue tracking, and Discord support.';
    $path  = $opts['path'] ?? '/';
    $canonical = VC_BASE_URL . $path;
    $ogImg = VC_BASE_URL . '/assets/screens/banner.png';
    $schemaJson = $opts['schema'] ?? '';
    $installerUrl = $latest['installer']['url'] ?? VC_GITHUB_RELEASES_URL;
    $assetV = $version . '.4';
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
  <meta name="keywords" content="Vice Custom, GTA VI save editor, GTA 6 save editor, Save Garage alternative, SaveGarage competitor, PS5 GTA 6 save editor, Xbox GTA VI save editor, VIctory save editor, Whiplash save editor, GTA 6 money editor, GTA VI garage plate editor, Leonida save editor">
  <meta name="robots" content="index, follow, max-image-preview:large, max-snippet:-1">
  <link rel="canonical" href="<?= vc_e($canonical) ?>">
  <link rel="manifest" href="manifest.php">

  <meta property="og:type" content="website">
  <meta property="og:site_name" content="<?= vc_e(VC_SITE_NAME) ?>">
  <meta property="og:title" content="<?= vc_e($title) ?>">
  <meta property="og:description" content="<?= vc_e($desc) ?>">
  <meta property="og:url" content="<?= vc_e($canonical) ?>">
  <meta property="og:image" content="<?= vc_e($ogImg) ?>">
  <meta property="og:image:width" content="1280">
  <meta property="og:image:height" content="640">

  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="<?= vc_e($title) ?>">
  <meta name="twitter:description" content="<?= vc_e($desc) ?>">
  <meta name="twitter:image" content="<?= vc_e($ogImg) ?>">

  <link rel="icon" href="assets/art/icon.svg" type="image/svg+xml">
  <link rel="apple-touch-icon" sizes="512x512" href="assets/art/icon-512.png">
  <link rel="apple-touch-icon" sizes="128x128" href="assets/art/icon-128.png">
  <link rel="preload" href="assets/fonts/archivo-display.woff2" as="font" type="font/woff2" crossorigin>
  <link rel="preload" href="assets/fonts/onest-text.woff2" as="font" type="font/woff2" crossorigin>
  <link rel="stylesheet" href="assets/css/miami.css?v=<?= vc_e($assetV) ?>">
<?php if ($schemaJson !== ''): ?>
  <script type="application/ld+json"><?= $schemaJson ?></script>
<?php endif; ?>
</head>
<body data-active-page="<?= vc_e($active) ?>">
  <div class="vc-deco-bar" aria-hidden="true"></div>
  <header class="vc-nav">
    <div class="vc-wrap vc-nav-inner">
      <a class="vc-brand" href="index.php" aria-label="Vice Custom Home">
        <img class="vc-brand-logo" src="assets/art/icon.svg" alt="Vice Custom logo" width="38" height="38">
        <span class="vc-brand-text">
          <span class="vc-brand-name">Vice Custom</span>
          <span class="vc-brand-sub">GTA VI SAVE STUDIO</span>
        </span>
      </a>

      <nav class="vc-nav-links" aria-label="Main navigation">
        <a href="index.php" class="<?= $active === 'home' ? 'active' : '' ?>">Home</a>
        <a href="editor.php" class="<?= $active === 'editor' ? 'active' : '' ?>">Web Editor</a>
        <a href="releases.php" class="<?= $active === 'releases' ? 'active' : '' ?>">Releases</a>
        <a href="compare.php" class="<?= $active === 'compare' ? 'active' : '' ?>">vs Save Garage</a>
        <a href="support.php" class="<?= $active === 'support' ? 'active' : '' ?>">Support</a>
        <div class="vc-drawer-extras">
          <a class="vc-btn vc-btn-sm vc-btn-discord" href="<?= vc_e(VC_DISCORD_URL) ?>" target="_blank" rel="noopener noreferrer">
            <span class="vc-dot" style="background:#38e59b;"></span>
            Discord &middot; <?= (int)($discord['online'] ?? 0) ?> online
          </a>
          <a class="vc-btn vc-btn-sm vc-btn-sunset" href="<?= vc_e($installerUrl) ?>">
            Download Setup.exe (v<?= vc_e($version) ?>)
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
}

/**
 * Render the shared footer (GPL v3 + NOTICE section 7 compliant) + Native Mobile Bottom Dock.
 */
function vc_render_footer(array $gh = [], string $active = ''): void
{
    $latest = $gh['latest'] ?? [];
    $version = $latest['version'] ?? VC_FALLBACK_VERSION;
    $installerUrl = $latest['installer']['url'] ?? VC_GITHUB_RELEASES_URL;
    $assetV = $version . '.4';
    $script = basename((string)($_SERVER['SCRIPT_NAME'] ?? 'index.php'));
    if ($active === '') {
        $active = match ($script) {
            'editor.php'   => 'editor',
            'releases.php' => 'releases',
            'compare.php'  => 'compare',
            'support.php'  => 'support',
            default        => 'home',
        };
    }
?>
  <footer class="vc-footer">
    <div class="vc-wrap">
      <div class="vc-footer-grid">
        <div>
          <a class="vc-brand" href="index.php" style="margin-bottom:14px;">
            <img class="vc-brand-logo" src="assets/art/icon.svg" alt="Vice Custom logo" width="36" height="36">
            <span class="vc-brand-text">
              <span class="vc-brand-name">Vice Custom</span>
              <span class="vc-brand-sub">GTA VI SAVE STUDIO</span>
            </span>
          </a>
          <p class="vc-muted" style="max-width:340px;font-size:0.9rem;margin:0 0 14px;">
            Free, open-source GTA VI story save editor for PS5, Xbox Series, VIctory, and Whiplash saves. Maintained by NexusRisen as a standalone Windows app with a built-in web save editor.
          </p>
          <div style="display:flex;flex-wrap:wrap;gap:8px;">
            <span class="vc-pill pink">v<?= vc_e($version) ?> Live</span>
            <span class="vc-pill cyan">Ed25519 Signed</span>
            <span class="vc-pill green">GNU GPL v3</span>
          </div>
        </div>

        <div>
          <h4>Platform</h4>
          <ul>
            <li><a href="index.php">Overview</a></li>
            <li><a href="editor.php">Web Save Editor (PHP)</a></li>
            <li><a href="releases.php">GitHub Releases &amp; Changelogs</a></li>
            <li><a href="compare.php">Vice Custom vs Save Garage</a></li>
            <li><a href="<?= vc_e($installerUrl) ?>">Download Setup.exe</a></li>
          </ul>
        </div>

        <div>
          <h4>Community</h4>
          <ul>
            <li><a href="<?= vc_e(VC_DISCORD_URL) ?>" target="_blank" rel="noopener noreferrer">Discord Support (discord.gg/vicecustom)</a></li>
            <li><a href="<?= vc_e(VC_GITHUB_URL) ?>" target="_blank" rel="noopener noreferrer">GitHub Repository</a></li>
            <li><a href="<?= vc_e(VC_GITHUB_RELEASES_URL) ?>" target="_blank" rel="noopener noreferrer">All Releases &amp; SHA-256</a></li>
            <li><a href="<?= vc_e(VC_GITHUB_ISSUES_URL) ?>" target="_blank" rel="noopener noreferrer">Bug Reports &amp; Ideas</a></li>
            <li><a href="support.php">Troubleshooting &amp; Guides</a></li>
          </ul>
        </div>

        <div>
          <h4>Support Vice Custom</h4>
          <ul>
            <li><a href="<?= vc_e(VC_PAYPAL_BASE) ?>" target="_blank" rel="noopener noreferrer">Tip via PayPal / Venmo</a></li>
            <li><a href="<?= vc_e(VC_STRIPE_KOFI_URL) ?>" target="_blank" rel="noopener noreferrer">Card / Apple Pay / Google Pay</a></li>
            <li><a href="sitemap.php">XML Sitemap</a></li>
            <li><a href="LICENSE">GNU GPL v3 License</a></li>
            <li><a href="NOTICE">Upstream NOTICE</a></li>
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
          Grand Theft Auto VI and Leonida artwork are &copy; Rockstar Games / Take-Two Interactive. Vice Custom is a fan-made tool and is not affiliated with, approved, or endorsed by Rockstar Games, Take-Two Interactive, Sony, or Microsoft.
        </div>
      </div>
    </div>
  </footer>

  <!-- Native Mobile Bottom Dock (Apple iOS & Android safe-area aware) -->
  <nav class="vc-mobile-dock" aria-label="Mobile quick navigation">
    <a href="index.php" class="<?= $active === 'home' ? 'is-active' : '' ?>">
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V20a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9.5"/></svg>
      <span>Home</span>
    </a>
    <a href="editor.php" class="<?= $active === 'editor' ? 'is-active' : '' ?>">
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/><path d="M18.375 2.625a1 1 0 0 1 3 3l-9.013 9.014a2 2 0 0 1-.853.505l-2.873.84a.5.5 0 0 1-.62-.62l.84-2.873a2 2 0 0 1 .506-.852z"/></svg>
      <span>Editor</span>
    </a>
    <a href="releases.php" class="<?= $active === 'releases' ? 'is-active' : '' ?>">
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M12 15V3"/><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5"/></svg>
      <span>Releases</span>
    </a>
    <a href="compare.php" class="<?= $active === 'compare' ? 'is-active' : '' ?>">
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M16 3h5v5"/><path d="M4 20 21 3"/><path d="M21 16v5h-5"/><path d="M15 15l6 6"/><path d="M4 4l5 5"/></svg>
      <span>Compare</span>
    </a>
    <a href="support.php" class="<?= $active === 'support' ? 'is-active' : '' ?>">
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>
      <span>Support</span>
    </a>
  </nav>

  <!-- Image Lightbox Modal -->
  <div id="vc-lightbox" class="vc-lightbox" aria-hidden="true" role="dialog">
    <button class="vc-lightbox-close" type="button" aria-label="Close preview">&times;</button>
    <img id="vc-lightbox-img" src="" alt="Vice Custom screenshot preview">
  </div>

  <script defer src="assets/js/miami.js?v=<?= vc_e($assetV) ?>"></script>
</body>
</html>
<?php
}
