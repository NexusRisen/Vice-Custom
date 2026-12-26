<?php
declare(strict_types=1);

require_once __DIR__ . '/includes/layout.php';

$gh = vc_github_releases();
$discord = vc_discord_stats();
$latest = $gh['latest'];
$version = $latest['version'] ?? VC_FALLBACK_VERSION;
$releases = $gh['releases'] ?? [];
$shaText = vc_latest_sha256_text($latest);

$publishedIso = !empty($latest['published_at']) ? gmdate('Y-m-d', strtotime($latest['published_at']) ?: time()) : gmdate('Y-m-d');
$breadcrumbs = [
    ['name' => 'Home', 'url' => '/'],
    ['name' => 'Downloads & Update Log', 'url' => '/releases.php'],
];

$schema = json_encode([
    '@context' => 'https://schema.org',
    '@type' => 'SoftwareApplication',
    'name' => 'Vice Custom GTA 6 & GTA VI Save Editor',
    'alternateName' => ['GTA 6 Save Editor Download', 'GTA VI Save Editor Windows macOS Linux'],
    'softwareVersion' => $version,
    'datePublished' => $publishedIso,
    'operatingSystem' => 'Windows 10, Windows 11, macOS, Linux',
    'applicationCategory' => 'UtilitiesApplication',
    'downloadUrl' => $latest['installer']['url'] ?? VC_GITHUB_RELEASES_URL,
    'url' => VC_BASE_URL . '/releases.php',
    'license' => 'https://www.gnu.org/licenses/gpl-3.0.en.html',
    'offers' => ['@type' => 'Offer', 'price' => '0', 'priceCurrency' => 'USD'],
], JSON_UNESCAPED_SLASHES);

vc_render_head([
    'gh' => $gh,
    'discord' => $discord,
    'active' => 'releases',
    'path' => '/releases.php',
    'title' => 'Download GTA 6 & GTA VI Save Editor v' . $version . ' (Windows, macOS & Linux) - Vice Custom',
    'description' => 'Download Vice Custom v' . $version . ' for Windows (Setup.exe & Portable ZIP), macOS (Apple Silicon & Intel ZIP / DMG), and Linux x64 / Steam Deck (.tar.gz). Free GTA 6 & GTA VI save editor for PS5, Xbox Series X|S, VODKA, VIctory, and Whiplash, Ed25519 signed with SHA-256 checksums.',
    'keywords' => 'GTA 6 save editor download, GTA VI save editor download, Vice Custom Mac download, Vice Custom Linux download, Steam Deck GTA 6 save editor, ViceCustom Setup.exe',
    'breadcrumbs' => $breadcrumbs,
    'schema' => $schema,
]);
?>

<main class="vc-section" style="padding-top:34px;">
  <div class="vc-wrap">
    <?php vc_render_breadcrumbs($breadcrumbs); ?>
    <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:flex-end;gap:18px;margin-bottom:26px;">
      <div>
        <div class="vc-kicker">GitHub Releases &middot; Windows, macOS &amp; Linux</div>
        <h1 style="font-family:'Archivo',sans-serif;font-size:clamp(2rem,4vw,3.15rem);margin:0 0 10px;">
          GTA 6 Save Editor <span class="vc-text-sunset">Downloads</span>
        </h1>
        <p class="vc-muted" style="margin:0;max-width:690px;">
          Every official Vice Custom build for <strong>Windows, macOS (Apple Silicon &amp; Intel), and Linux / Steam Deck</strong> is published on <a href="<?= vc_e(VC_GITHUB_URL) ?>" target="_blank" rel="noopener noreferrer">NexusRisen/Vice-Custom</a> and signed with our Ed25519 release key. Works with <strong>PS5, Xbox Series X|S, VODKA, VIctory, and Whiplash</strong> saves, with offline phone/tablet LAN QR codes and optional on-disk 3D model caching.
        </p>
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;">
        <a class="vc-btn vc-btn-glass" href="<?= vc_e(VC_GITHUB_RELEASES_URL) ?>" target="_blank" rel="noopener noreferrer">View All on GitHub &rarr;</a>
      </div>
    </div>

    <!-- Cross-Platform Quick Install Cards -->
    <div class="vc-grid-3" style="margin-bottom:28px;">
      <div class="vc-card vc-os-install-card">
        <span class="vc-pill gold" style="margin-bottom:10px;align-self:flex-start;">Windows 10 &amp; 11</span>
        <h3>Setup.exe or Portable ZIP</h3>
        <p class="vc-muted" style="font-size:0.89rem;margin:0 0 14px;">
          Run <code>ViceCustom-<?= vc_e($version) ?>-Setup.exe</code> for Start Menu &amp; Desktop shortcuts (no admin needed), or unzip the portable ZIP and launch <code>ViceCustom.exe</code>. Supports PS5 Wi-Fi Data Transfer, Xbox Cloud sync, VODKA, VIctory, and Whiplash.
        </p>
        <div class="vc-os-install-actions">
          <a class="vc-btn vc-btn-sm vc-btn-sunset" href="<?= vc_e($latest['installer']['url'] ?? VC_GITHUB_RELEASES_URL) ?>">Setup.exe</a>
          <a class="vc-btn vc-btn-sm vc-btn-glass" href="<?= vc_e($latest['portable']['url'] ?? VC_GITHUB_RELEASES_URL) ?>">Portable ZIP</a>
        </div>
      </div>

      <div class="vc-card vc-os-install-card">
        <span class="vc-pill pink" style="margin-bottom:10px;align-self:flex-start;">macOS (M1-M4 &amp; Intel)</span>
        <h3>Universal ZIP or Apple Silicon DMG</h3>
        <p class="vc-muted" style="font-size:0.89rem;margin:0 0 14px;">
          Unzip and right-click <code>Start Vice Custom.command</code> &rarr; <strong>Open</strong> once (sets up its own venv and auto-updates), or drag <code>Vice Custom.app</code> from the DMG. Click <strong>Allow</strong> when macOS asks for Local Network access.
        </p>
        <div class="vc-os-install-actions">
          <?php if (!empty($latest['macos']['url'])): ?>
            <a class="vc-btn vc-btn-sm vc-btn-sunset" href="<?= vc_e($latest['macos']['url']) ?>">Universal ZIP</a>
          <?php endif; ?>
          <?php if (!empty($latest['macos_dmg']['url'])): ?>
            <a class="vc-btn vc-btn-sm vc-btn-glass" href="<?= vc_e($latest['macos_dmg']['url']) ?>">Apple Silicon DMG</a>
          <?php endif; ?>
        </div>
      </div>

      <div class="vc-card vc-os-install-card">
        <span class="vc-pill green" style="margin-bottom:10px;align-self:flex-start;">Linux x64 &middot; Steam Deck</span>
        <h3>Universal glibc 2.31+ .tar.gz Bundle</h3>
        <p class="vc-muted" style="font-size:0.89rem;margin:0 0 14px;">
          Built for <strong>openSUSE, Fedora, Ubuntu, Debian, Arch &amp; SteamOS</strong>. Extract and run <code>./ViceCustom --open</code> (or <code>./install-desktop.sh</code>). For PS5 ports 1004-1006, run <code>./setup-ps5-ports.sh</code>.
        </p>
        <div class="vc-os-install-actions">
          <?php if (!empty($latest['linux']['url'])): ?>
            <a class="vc-btn vc-btn-sm vc-btn-sunset" href="<?= vc_e($latest['linux']['url']) ?>">Linux x64 tar.gz</a>
          <?php endif; ?>
          <a class="vc-btn vc-btn-sm vc-btn-glass" href="<?= vc_e(VC_GITHUB_RELEASES_URL) ?>" target="_blank" rel="noopener noreferrer">GitHub</a>
        </div>
      </div>
    </div>

    <!-- Verification Guide + SHA-256 & VirusTotal -->
    <div class="vc-card glow-cyan" style="margin-bottom:30px;">
      <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:flex-end;gap:14px;margin-bottom:14px;">
        <div>
          <span class="vc-pill green" style="margin-bottom:10px;">Ed25519 Signed &amp; VirusTotal Verified</span>
          <h2 style="font-family:'Archivo',sans-serif;font-size:1.38rem;margin:0 0 6px;">Check your download hash &amp; VirusTotal report</h2>
          <p class="vc-muted" style="font-size:0.92rem;margin:0;max-width:720px;">
            Every release includes <code>SHA256SUMS.txt</code> and an Ed25519 signature (<code>SHA256SUMS.txt.sig</code>) verified automatically by the built-in updater. Check any binary on VirusTotal below, or verify locally:
          </p>
        </div>
        <div class="vc-verify-tabs" role="tablist" aria-label="Verification command OS">
          <button type="button" class="vc-vtab is-active" data-verify-os="win" data-cmd="Get-FileHash .\<?= vc_e($latest['installer']['name'] ?? ('ViceCustom-' . $version . '-Setup.exe')) ?> -Algorithm SHA256">Windows</button>
          <button type="button" class="vc-vtab" data-verify-os="mac" data-cmd="shasum -a 256 ~/Downloads/<?= vc_e($latest['macos']['name'] ?? ('ViceCustom-' . $version . '-macos.zip')) ?>">macOS</button>
          <button type="button" class="vc-vtab" data-verify-os="linux" data-cmd="sha256sum ~/Downloads/<?= vc_e($latest['linux']['name'] ?? ('ViceCustom-' . $version . '-linux-x64.tar.gz')) ?>">Linux</button>
          <button class="vc-btn vc-btn-sm vc-btn-glass" type="button" data-copy-target="vc-ps-verify">Copy Cmd</button>
        </div>
      </div>
      <pre id="vc-ps-verify" class="vc-sha-box" style="margin:0 0 16px;">Get-FileHash .\<?= vc_e($latest['installer']['name'] ?? ('ViceCustom-' . $version . '-Setup.exe')) ?> -Algorithm SHA256</pre>
      <?= vc_render_sha256_vt_panel($latest, 'vc-rel-vt') ?>
    </div>

    <!-- Full Release Archive -->
    <div class="vc-timeline">
      <?php foreach ($releases as $idx => $rel):
        $binAssets = array_values(array_filter($rel['assets'] ?? [], static function (array $a): bool {
            $low = strtolower((string)($a['name'] ?? ''));
            return $low !== 'sha256sums.txt' && $low !== 'sha256sums.txt.sig';
        }));
      ?>
      <details class="vc-release-item" <?= $idx === 0 ? 'open' : '' ?>>
        <summary>
          <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;">
            <span class="<?= $idx === 0 ? 'vc-ver-chip' : 'vc-pill pink' ?>"><?= vc_e($rel['tag']) ?></span>
            <span style="font-family:'Archivo',sans-serif;font-size:1.06rem;"><?= vc_e($rel['name']) ?></span>
            <?php if ($idx === 0): ?><span class="vc-pill green">Latest</span><?php endif; ?>
          </div>
          <div style="display:flex;align-items:center;gap:14px;font-size:0.84rem;" class="vc-muted">
            <span><?= vc_e(vc_format_date($rel['published_at'])) ?></span>
            <span><?= (int)$rel['downloads'] ?> downloads</span>
          </div>
        </summary>
        <div class="vc-release-body">
          <?= vc_render_release_markdown((string)$rel['body']) ?>

          <div class="vc-asset-grid" style="margin:18px 0 6px;">
            <?php foreach ($binAssets as $asset): ?>
            <a class="vc-asset-card <?= str_ends_with(strtolower($asset['name']), 'setup.exe') ? 'primary' : '' ?>" href="<?= vc_e($asset['url']) ?>">
              <strong style="font-size:0.92rem;overflow-wrap:anywhere;"><?= vc_e($asset['name']) ?></strong>
              <div style="display:flex;justify-content:space-between;font-size:0.8rem;" class="vc-muted">
                <span><?= vc_e(vc_format_bytes((int)$asset['size'])) ?></span>
                <span><?= (int)$asset['downloads'] ?> dl</span>
              </div>
            </a>
            <?php endforeach; ?>
          </div>
          <?php if ($idx > 0 && $idx < 6): ?>
            <?= vc_render_sha256_vt_panel($rel, 'vc-arch-vt-' . $idx, true) ?>
          <?php endif; ?>
        </div>
      </details>
      <?php endforeach; ?>
    </div>
  </div>
</main>

<?php vc_render_footer($gh); ?>
