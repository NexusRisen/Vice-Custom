<?php
declare(strict_types=1);

require_once __DIR__ . '/includes/layout.php';
require_once __DIR__ . '/includes/showcase_lib.php';

$gh = vc_github_releases();
$discord = vc_discord_stats();
$latest = $gh['latest'];
$version = $latest['version'] ?? VC_FALLBACK_VERSION;
$installerUrl = $latest['installer']['url'] ?? VC_GITHUB_RELEASES_URL;
$macosUrl = $latest['macos']['url'] ?? VC_GITHUB_RELEASES_URL;
$linuxUrl = $latest['linux']['url'] ?? VC_GITHUB_RELEASES_URL;

// Determine view mode: single code (/code/VO-...), creator (/creator/VC-...), or gallery (/showcase)
$rawCode = trim((string)($_GET['code'] ?? ''));
$rawCreator = trim((string)($_GET['creator'] ?? ''));
$quickLookup = trim((string)($_GET['lookup'] ?? ''));

if ($quickLookup !== '') {
    $norm = vc_normalize_short_code($quickLookup);
    if ($norm !== null) {
        $dest = str_starts_with($norm, 'VC-')
            ? ('/creator/' . rawurlencode($norm))
            : ('/code/' . rawurlencode($norm));
        header('Location: ' . $dest, true, 302);
        exit;
    }
    // Otherwise pass as search query
    $_GET['q'] = $quickLookup;
}

$mode = 'gallery';
$detailItem = null;
$creatorProfile = null;
$creatorItems = [];
$lookupError = '';
$dbReady = true;

try {
    if ($rawCode !== '') {
        $norm = vc_normalize_short_code($rawCode);
        if ($norm !== null && str_starts_with($norm, 'VC-')) {
            header('Location: /creator/' . rawurlencode($norm), true, 301);
            exit;
        }
        $mode = 'detail';
        $res = vc_showcase_lookup($rawCode, false);
        if (!empty($res['ok']) && ($res['type'] ?? '') === 'share') {
            $detailItem = $res['item'];
        } else {
            http_response_code(404);
            $lookupError = (string)($res['error'] ?? 'That code could not be found.');
        }
    } elseif ($rawCreator !== '') {
        $mode = 'creator';
        $res = vc_showcase_lookup($rawCreator, false);
        if (!empty($res['ok']) && ($res['type'] ?? '') === 'creator') {
            $creatorProfile = $res['creator'];
            $creatorItems = $res['items'] ?? [];
        } else {
            http_response_code(404);
            $lookupError = (string)($res['error'] ?? 'That creator code could not be found.');
        }
    }
} catch (Throwable $e) {
    $dbReady = false;
    $lookupError = 'The Showcase database is temporarily unavailable. Please check back in a moment.';
}

$filterKind = strtolower(trim((string)($_GET['kind'] ?? 'all')));
if (!in_array($filterKind, ['all', 'outfit', 'vehicle'], true)) {
    $filterKind = 'all';
}
$filterChar = strtolower(trim((string)($_GET['character'] ?? '')));
if (!in_array($filterChar, ['', 'lucia', 'jason'], true)) {
    $filterChar = '';
}
if ($filterChar !== '') {
    $filterKind = 'outfit';
}
$searchQ = trim((string)($_GET['q'] ?? ''));
$sort = strtolower(trim((string)($_GET['sort'] ?? 'trending')));
if (!in_array($sort, ['trending', 'newest', 'downloads', 'likes'], true)) {
    $sort = 'trending';
}
$page = max(1, (int)($_GET['page'] ?? 1));

$stats = vc_showcase_stats();
$gallery = ['items' => [], 'total' => 0, 'page' => 1, 'pages' => 1];
if ($mode === 'gallery' && $dbReady) {
    try {
        $gallery = vc_showcase_browse([
            'kind'      => $filterKind,
            'character' => $filterChar,
            'q'         => $searchQ,
            'sort'      => $sort,
            'page'      => $page,
            'limit'     => 24,
        ]);
    } catch (Throwable $e) {
        $dbReady = false;
    }
}

/**
 * Helper to resolve a clean card preview image URL (uploaded thumb, local vehicle art, or curated SVG fallback).
 */
function vc_showcase_thumb(array $item): array
{
    $tp = (string)($item['thumb_path'] ?? '');
    if ($tp !== '' && str_starts_with($tp, '/uploads/showcase/')) {
        return ['src' => $tp, 'is_upload' => true];
    }
    return ['src' => '', 'is_upload' => false];
}

// SEO metadata & JSON-LD per mode
if ($mode === 'detail' && $detailItem) {
    $isCar = $detailItem['kind'] === 'vehicle';
    $kindLabel = $isCar ? 'GTA 6 Modded Vehicle' : (ucfirst($detailItem['character'] ?: 'Custom') . ' GTA 6 Outfit');
    $pageTitle = $detailItem['title'] . ' (' . $detailItem['share_code'] . ') - ' . $kindLabel . ' | Vice Custom Showcase';
    $pageDesc  = 'Import ' . $detailItem['title'] . ' by ' . $detailItem['creator']['display_name']
        . ' (' . $detailItem['share_code'] . ') directly into your GTA 6 PS5, Xbox, or PC save with Vice Custom.';
    $pagePath  = '/code/' . rawurlencode($detailItem['share_code']);
    $ogImg     = !empty($detailItem['thumb_url']) ? $detailItem['thumb_url'] : (VC_BASE_URL . '/assets/screens/og-card.png');
    $crumbs    = [
        ['name' => 'Home', 'url' => '/'],
        ['name' => 'Community Showcase', 'url' => '/showcase'],
        ['name' => $detailItem['share_code'], 'url' => $pagePath],
    ];
} elseif ($mode === 'creator' && $creatorProfile) {
    $pageTitle = $creatorProfile['display_name'] . ' (' . $creatorProfile['creator_code'] . ') - GTA 6 Outfits & Modded Cars | Vice Custom';
    $pageDesc  = 'Browse ' . (int)$creatorProfile['total_shares'] . ' shared GTA 6 outfits and modded vehicles by '
        . $creatorProfile['display_name'] . ' (Creator Code ' . $creatorProfile['creator_code'] . ') on Vice Custom.';
    $pagePath  = '/creator/' . rawurlencode($creatorProfile['creator_code']);
    $ogImg     = VC_BASE_URL . '/assets/screens/og-card.png';
    $crumbs    = [
        ['name' => 'Home', 'url' => '/'],
        ['name' => 'Community Showcase', 'url' => '/showcase'],
        ['name' => $creatorProfile['display_name'], 'url' => $pagePath],
    ];
} else {
    $pageTitle = 'GTA 6 Outfits & Modded Vehicles Showcase (Creator Codes) | Vice Custom';
    $pageDesc  = 'Browse community-made GTA 6 custom outfits for Lucia and Jason plus modded vehicles. Copy a short VO-, VV-, or Creator VC- code and import straight into your PS5, Xbox, or PC save in Vice Custom.';
    $pagePath  = '/showcase';
    $ogImg     = VC_BASE_URL . '/assets/screens/og-card.png';
    $crumbs    = [
        ['name' => 'Home', 'url' => '/'],
        ['name' => 'Community Showcase', 'url' => '/showcase'],
    ];
}

$schema = json_encode([
    '@context'    => 'https://schema.org',
    '@type'       => 'CollectionPage',
    'name'        => $pageTitle,
    'description' => $pageDesc,
    'url'         => VC_BASE_URL . $pagePath,
    'isPartOf'    => ['@id' => VC_BASE_URL . '/#website'],
], JSON_UNESCAPED_SLASHES);

vc_render_head([
    'gh'          => $gh,
    'discord'     => $discord,
    'active'      => 'showcase',
    'path'        => $pagePath,
    'title'       => $pageTitle,
    'description' => $pageDesc,
    'keywords'    => 'GTA 6 outfit codes, GTA VI custom outfits, GTA 6 modded cars share codes, Vice Custom showcase, GTA 6 creator codes, Lucia outfits, Jason outfits, GTA 6 garage builds',
    'og_image'    => $ogImg,
    'schema'      => $schema,
    'breadcrumbs' => $crumbs,
]);

/**
 * Render one showcase creation card.
 */
function vc_render_showcase_card(array $item): void
{
    $isCar = ($item['kind'] ?? '') === 'vehicle';
    $char = (string)($item['character'] ?? '');
    $meta = is_array($item['meta'] ?? null) ? $item['meta'] : [];
    $thumb = vc_showcase_thumb($item);
    $sensitive = !empty($item['is_sensitive']);
    $code = (string)$item['share_code'];
    $badgeClass = $isCar ? 'cyan' : ($char === 'jason' ? 'gold' : 'pink');
    $badgeText = $isCar
        ? 'Modded Car'
        : ($char === 'jason' ? 'Jason Outfit' : 'Lucia Outfit');
    $subFact = $isCar
        ? trim(($meta['model_label'] ?? $meta['model'] ?? 'Custom Vehicle') . (!empty($meta['plate']) ? ' · ' . $meta['plate'] : ''))
        : (((int)($meta['piece_count'] ?? 0)) . ' piece' . (((int)($meta['piece_count'] ?? 0)) === 1 ? '' : 's'));
    ?>
    <article class="vc-sc-card" data-code="<?= vc_e($code) ?>">
      <a class="vc-sc-media<?= $sensitive ? ' is-sensitive' : '' ?>" href="/code/<?= rawurlencode($code) ?>">
        <?php if ($thumb['src'] !== ''): ?>
          <img src="<?= vc_e($thumb['src']) ?>" alt="<?= vc_e($item['title']) ?>" loading="lazy">
        <?php else: ?>
          <div class="vc-sc-placeholder <?= $isCar ? 'is-car' : ($char === 'jason' ? 'is-jason' : 'is-lucia') ?>">
            <div class="vc-sc-ph-icon" aria-hidden="true">
              <?php if ($isCar): ?>
                <svg width="42" height="42" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M5 17h14v-5l-2-5H7l-2 5v5z"/><circle cx="7.5" cy="17.5" r="1.5"/><circle cx="16.5" cy="17.5" r="1.5"/><path d="M5 12h14"/></svg>
              <?php else: ?>
                <svg width="42" height="42" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M20.38 3.46 16 2a4 4 0 0 1-8 0L3.62 3.46a2 2 0 0 0-1.34 2.23l.58 3.47a1 1 0 0 0 .99.84H6v10c0 1.1.9 2 2 2h8a2 2 0 0 0 2-2V10h2.15a1 1 0 0 0 .99-.84l.58-3.47a2 2 0 0 0-1.34-2.23z"/></svg>
              <?php endif; ?>
            </div>
            <span class="vc-sc-ph-label"><?= vc_e($subFact ?: $badgeText) ?></span>
          </div>
        <?php endif; ?>
        <span class="vc-sc-badge vc-pill <?= vc_e($badgeClass) ?>"><?= vc_e($badgeText) ?></span>
        <?php if ($sensitive): ?>
          <span class="vc-sc-sens-tag">Hover to preview</span>
        <?php endif; ?>
      </a>

      <div class="vc-sc-body">
        <div class="vc-sc-head">
          <h3><a href="/code/<?= rawurlencode($code) ?>"><?= vc_e($item['title']) ?></a></h3>
          <div class="vc-sc-sub">
            <span>by <a href="/creator/<?= rawurlencode($item['creator']['creator_code']) ?>"><?= vc_e($item['creator']['display_name']) ?></a></span>
            <?php if ($subFact !== ''): ?>
              <span>&middot;</span>
              <span><?= vc_e($subFact) ?></span>
            <?php endif; ?>
          </div>
        </div>

        <?php if (!empty($item['tags'])): ?>
          <div class="vc-sc-tags">
            <?php foreach (array_slice($item['tags'], 0, 4) as $tag): ?>
              <a class="vc-sc-tag" href="/showcase?q=<?= rawurlencode($tag) ?>">#<?= vc_e($tag) ?></a>
            <?php endforeach; ?>
          </div>
        <?php endif; ?>

        <div class="vc-sc-code-row">
          <code class="vc-sc-code" title="Paste into Vice Custom to import"><?= vc_e($code) ?></code>
          <button type="button" class="vc-btn vc-btn-sm vc-btn-sunset vc-sc-copy" data-copy-code="<?= vc_e($code) ?>">Copy</button>
        </div>

        <div class="vc-sc-foot">
          <button type="button" class="vc-sc-like<?= !empty($item['liked']) ? ' is-liked' : '' ?>" data-like-code="<?= vc_e($code) ?>" aria-label="Like creation">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="<?= !empty($item['liked']) ? 'currentColor' : 'none' ?>" stroke="currentColor" stroke-width="2.1"><path d="M12 21.35l-1.45-1.32C5.4 15.36 2 12.28 2 8.5 2 5.42 4.42 3 7.5 3c1.74 0 3.41.81 4.5 2.09C13.09 3.81 14.76 3 16.5 3 19.58 3 22 5.42 22 8.5c0 3.78-3.4 6.86-8.55 11.54L12 21.35z"/></svg>
            <span class="vc-sc-like-n"><?= number_format((int)$item['likes']) ?></span>
          </button>
          <span class="vc-sc-stat" title="Imports & copies">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1"><path d="M12 15V3"/><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5"/></svg>
            <span class="vc-sc-dl-n"><?= number_format((int)$item['downloads']) ?></span>
          </span>
          <span class="vc-sc-time"><?= vc_e($item['time_ago'] ?: vc_format_date($item['created_at'])) ?></span>
        </div>
      </div>
    </article>
    <?php
}
?>

<main class="vc-sc-page">
  <section class="vc-page-hero vc-sc-hero">
    <div class="vc-wrap">
      <?php vc_render_breadcrumbs($crumbs); ?>

      <?php if ($mode === 'detail' && $detailItem): ?>
        <?php
          $isCar = $detailItem['kind'] === 'vehicle';
          $char = (string)($detailItem['character'] ?? '');
          $meta = is_array($detailItem['meta'] ?? null) ? $detailItem['meta'] : [];
          $thumb = vc_showcase_thumb($detailItem);
          $code = (string)$detailItem['share_code'];
        ?>
        <div class="vc-sc-detail-grid">
          <div class="vc-sc-detail-media">
            <?php if ($thumb['src'] !== ''): ?>
              <img src="<?= vc_e($thumb['src']) ?>" alt="<?= vc_e($detailItem['title']) ?>" class="vc-zoomable">
            <?php else: ?>
              <div class="vc-sc-placeholder vc-sc-ph-lg <?= $isCar ? 'is-car' : ($char === 'jason' ? 'is-jason' : 'is-lucia') ?>">
                <span class="vc-pill <?= $isCar ? 'cyan' : ($char === 'jason' ? 'gold' : 'pink') ?>"><?= vc_e($isCar ? 'Modded Vehicle Build' : (ucfirst($char) . ' Custom Outfit')) ?></span>
                <div class="vc-sc-ph-bigcode"><?= vc_e($code) ?></div>
                <p>Preview in 3D inside Vice Custom before importing into your save.</p>
              </div>
            <?php endif; ?>
          </div>

          <div class="vc-sc-detail-panel">
            <div style="display:flex;flex-wrap:wrap;gap:8px;margin-bottom:12px;">
              <span class="vc-pill <?= $isCar ? 'cyan' : ($char === 'jason' ? 'gold' : 'pink') ?>">
                <?= vc_e($isCar ? 'Modded Vehicle' : (ucfirst($char ?: 'Custom') . ' Outfit')) ?>
              </span>
              <span class="vc-pill">CRC-32 Verified</span>
              <span class="vc-pill">PS5 &middot; Xbox &middot; PC</span>
            </div>

            <h1 style="margin:0 0 10px;font-size:clamp(1.7rem,3.4vw,2.5rem);"><?= vc_e($detailItem['title']) ?></h1>

            <div class="vc-sc-creator-strip">
              <div>
                <div class="vc-muted" style="font-size:0.78rem;">Shared by Creator</div>
                <a class="vc-sc-creator-link" href="/creator/<?= rawurlencode($detailItem['creator']['creator_code']) ?>">
                  <strong><?= vc_e($detailItem['creator']['display_name']) ?></strong>
                  <span class="vc-sc-mini-code"><?= vc_e($detailItem['creator']['creator_code']) ?></span>
                </a>
              </div>
              <a class="vc-btn vc-btn-sm vc-btn-glass" href="/creator/<?= rawurlencode($detailItem['creator']['creator_code']) ?>">View All by Creator</a>
            </div>

            <?php if ($detailItem['description'] !== ''): ?>
              <p class="vc-sc-desc"><?= vc_e($detailItem['description']) ?></p>
            <?php endif; ?>

            <div class="vc-sc-big-copy">
              <div>
                <div class="vc-muted" style="font-size:0.76rem;text-transform:uppercase;letter-spacing:0.1em;">Vice Custom Share Code</div>
                <div class="vc-sc-big-code-val"><?= vc_e($code) ?></div>
              </div>
              <div style="display:flex;gap:8px;flex-wrap:wrap;">
                <button type="button" class="vc-btn vc-btn-sunset vc-sc-copy" data-copy-code="<?= vc_e($code) ?>">Copy Share Code</button>
                <button type="button" class="vc-btn vc-btn-glass vc-sc-copy-link" data-copy-url="<?= vc_e($detailItem['url']) ?>">Copy Link</button>
              </div>
            </div>

            <div class="vc-sc-action-bar">
              <button type="button" class="vc-btn vc-btn-sm vc-btn-glass vc-sc-like<?= !empty($detailItem['liked']) ? ' is-liked' : '' ?>" data-like-code="<?= vc_e($code) ?>">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="<?= !empty($detailItem['liked']) ? 'currentColor' : 'none' ?>" stroke="currentColor" stroke-width="2.1"><path d="M12 21.35l-1.45-1.32C5.4 15.36 2 12.28 2 8.5 2 5.42 4.42 3 7.5 3c1.74 0 3.41.81 4.5 2.09C13.09 3.81 14.76 3 16.5 3 19.58 3 22 5.42 22 8.5c0 3.78-3.4 6.86-8.55 11.54L12 21.35z"/></svg>
                <span>Like</span>
                <strong class="vc-sc-like-n"><?= number_format((int)$detailItem['likes']) ?></strong>
              </button>
              <span class="vc-pill">
                <strong class="vc-sc-dl-n"><?= number_format((int)$detailItem['downloads']) ?></strong>&nbsp;imports
              </span>
              <span class="vc-muted" style="font-size:0.84rem;">Posted <?= vc_e(vc_format_date($detailItem['created_at'])) ?></span>
              <button type="button" class="vc-sc-report-btn" data-report-code="<?= vc_e($code) ?>">Report</button>
            </div>

            <?php if ($isCar): ?>
              <div class="vc-sc-specs">
                <h3>Vehicle Build Details</h3>
                <div class="vc-sc-spec-grid">
                  <?php if (!empty($meta['model_label']) || !empty($meta['model'])): ?>
                    <div><span>Model</span><strong><?= vc_e((string)($meta['model_label'] ?: $meta['model'])) ?></strong></div>
                  <?php endif; ?>
                  <?php if (!empty($meta['vehicle_class'])): ?>
                    <div><span>Class</span><strong><?= vc_e((string)$meta['vehicle_class']) ?></strong></div>
                  <?php endif; ?>
                  <?php if (!empty($meta['plate'])): ?>
                    <div><span>License Plate</span><strong class="vc-plate-chip"><?= vc_e((string)$meta['plate']) ?></strong></div>
                  <?php endif; ?>
                  <?php if (!empty($meta['app_name'])): ?>
                    <div><span>Phone App Name</span><strong><?= vc_e((string)$meta['app_name']) ?></strong></div>
                  <?php endif; ?>
                  <?php if (!empty($meta['mod_count'])): ?>
                    <div><span>Mod Parts</span><strong><?= number_format((int)$meta['mod_count']) ?> parts</strong></div>
                  <?php endif; ?>
                </div>
                <?php if (!empty($meta['upgrades']) || !empty($meta['parts'])): ?>
                  <div class="vc-sc-chips" style="margin-top:12px;">
                    <?php foreach (($meta['upgrades'] ?? []) as $u): ?>
                      <span class="vc-pill green"><?= vc_e((string)$u) ?></span>
                    <?php endforeach; ?>
                    <?php foreach (($meta['parts'] ?? []) as $p): ?>
                      <span class="vc-pill"><?= vc_e((string)$p) ?></span>
                    <?php endforeach; ?>
                  </div>
                <?php endif; ?>
              </div>
            <?php else: ?>
              <div class="vc-sc-specs">
                <h3>Outfit Breakdown (<?= (int)($meta['piece_count'] ?? 0) ?> pieces)</h3>
                <?php if (!empty($meta['piece_names'])): ?>
                  <div class="vc-sc-chips">
                    <?php foreach ($meta['piece_names'] as $pn): ?>
                      <span class="vc-pill"><?= vc_e((string)$pn) ?></span>
                    <?php endforeach; ?>
                  </div>
                <?php else: ?>
                  <p class="vc-muted" style="margin:0;font-size:0.9rem;">Paste <code><?= vc_e($code) ?></code> into Vice Custom's Outfit Editor to inspect every piece in 3D before saving.</p>
                <?php endif; ?>
              </div>
            <?php endif; ?>

            <?php if (!empty($detailItem['tags'])): ?>
              <div class="vc-sc-tags" style="margin-top:14px;">
                <?php foreach ($detailItem['tags'] as $tag): ?>
                  <a class="vc-sc-tag" href="/showcase?q=<?= rawurlencode($tag) ?>">#<?= vc_e($tag) ?></a>
                <?php endforeach; ?>
              </div>
            <?php endif; ?>

            <div class="vc-sc-howto">
              <h4>How to import this into your GTA 6 save</h4>
              <ol>
                <li>Open <strong>Vice Custom</strong> on Windows, macOS, or Linux and load your PS5, Xbox, or PC save.</li>
                <li>Click <strong>Showcase</strong> in the top bar (or open <?= $isCar ? '<strong>Garage &rarr; Share &amp; import</strong>' : '<strong>Wardrobe &rarr; Outfit Editor &rarr; Import</strong>' ?>).</li>
                <li>Paste <code><?= vc_e($code) ?></code>, preview it in 3D, and save straight back to your console.</li>
              </ol>
              <div style="display:flex;flex-wrap:wrap;gap:10px;margin-top:12px;">
                <a class="vc-btn vc-btn-sm vc-btn-sunset" href="<?= vc_e($installerUrl) ?>">Download Vice Custom v<?= vc_e($version) ?></a>
                <a class="vc-btn vc-btn-sm vc-btn-glass" href="/showcase">Back to Showcase</a>
              </div>
            </div>
          </div>
        </div>

      <?php elseif ($mode === 'creator' && $creatorProfile): ?>
        <div class="vc-sc-creator-hero">
          <div>
            <span class="vc-kicker pink">Vice Custom Creator Boutique</span>
            <h1><?= vc_e($creatorProfile['display_name']) ?></h1>
            <?php if ($creatorProfile['bio'] !== ''): ?>
              <p class="vc-hero-lead" style="margin-bottom:16px;"><?= vc_e($creatorProfile['bio']) ?></p>
            <?php endif; ?>
            <div class="vc-sc-creator-codebox">
              <span class="vc-muted">Creator Code:</span>
              <code><?= vc_e($creatorProfile['creator_code']) ?></code>
              <button type="button" class="vc-btn vc-btn-sm vc-btn-sunset vc-sc-copy" data-copy-code="<?= vc_e($creatorProfile['creator_code']) ?>" data-no-dl="1">Copy Creator Code</button>
              <button type="button" class="vc-btn vc-btn-sm vc-btn-glass vc-sc-copy-link" data-copy-url="<?= vc_e($creatorProfile['url']) ?>">Share Profile Link</button>
            </div>
          </div>
          <div class="vc-sc-creator-stats">
            <div class="vc-stat-tile">
              <div class="vc-stat-k">Outfits</div>
              <div class="vc-stat-v"><?= number_format((int)$creatorProfile['outfit_count']) ?></div>
            </div>
            <div class="vc-stat-tile">
              <div class="vc-stat-k">Modded Cars</div>
              <div class="vc-stat-v"><?= number_format((int)$creatorProfile['vehicle_count']) ?></div>
            </div>
            <div class="vc-stat-tile">
              <div class="vc-stat-k">Imports</div>
              <div class="vc-stat-v"><?= number_format((int)$creatorProfile['total_downloads']) ?></div>
            </div>
            <div class="vc-stat-tile">
              <div class="vc-stat-k">Likes</div>
              <div class="vc-stat-v"><?= number_format((int)$creatorProfile['total_likes']) ?></div>
            </div>
          </div>
        </div>

        <div style="margin-top:34px;">
          <?php if (empty($creatorItems)): ?>
            <div class="vc-card" style="text-align:center;padding:42px 24px;">
              <h3>No active uploads yet</h3>
              <p>This creator has not shared any outfits or modded vehicles yet.</p>
              <a class="vc-btn vc-btn-glass" href="/showcase" style="margin-top:16px;">Browse All Community Creations</a>
            </div>
          <?php else: ?>
            <div class="vc-sc-grid">
              <?php foreach ($creatorItems as $item): ?>
                <?php vc_render_showcase_card($item); ?>
              <?php endforeach; ?>
            </div>
          <?php endif; ?>
        </div>

      <?php elseif ($lookupError !== ''): ?>
        <div class="vc-card" style="text-align:center;padding:48px 24px;max-width:640px;margin:20px auto;">
          <span class="vc-pill pink">Code Not Found</span>
          <h1 style="margin:14px 0 10px;font-size:2rem;">We couldn't find that code</h1>
          <p><?= vc_e($lookupError) ?></p>
          <form class="vc-sc-lookup-form" action="/showcase" method="get" style="margin-top:20px;">
            <input type="text" name="lookup" placeholder="Try VO-XXXX-XXXX, VV-XXXX-XXXX, or VC-XXXX-XXXX" autocomplete="off">
            <button type="submit" class="vc-btn vc-btn-sunset">Look Up Code</button>
          </form>
          <a class="vc-btn vc-btn-glass" href="/showcase" style="margin-top:16px;">Back to Community Showcase</a>
        </div>

      <?php else: ?>
        <!-- ==================== MAIN SHOWCASE GALLERY ==================== -->
        <div class="vc-sc-header-row">
          <div>
            <span class="vc-kicker">ACNH-Style Creator Codes for GTA 6</span>
            <h1>Community <span class="vc-text-sunset">Showcase</span></h1>
            <p class="vc-hero-lead" style="max-width:680px;">
              Discover custom <strong>Lucia &amp; Jason outfits</strong> and <strong>modded garage builds</strong> shared by Vice Custom players. Grab any short <code>VO-</code>, <code>VV-</code>, or Creator <code>VC-</code> code and import it straight into your PS5, Xbox, or PC save using the desktop app.
            </p>
          </div>
          <div class="vc-sc-mini-stats">
            <div class="vc-stat-tile">
              <div class="vc-stat-k">Outfits</div>
              <div class="vc-stat-v"><?= number_format((int)$stats['total_outfits']) ?></div>
            </div>
            <div class="vc-stat-tile">
              <div class="vc-stat-k">Modded Cars</div>
              <div class="vc-stat-v"><?= number_format((int)$stats['total_vehicles']) ?></div>
            </div>
            <div class="vc-stat-tile">
              <div class="vc-stat-k">Creators</div>
              <div class="vc-stat-v"><?= number_format((int)$stats['active_creators']) ?></div>
            </div>
          </div>
        </div>

        <!-- Code Lookup + Filter Toolbar -->
        <div class="vc-sc-toolbar">
          <form class="vc-sc-lookup-form" action="/showcase" method="get">
            <input type="text" name="lookup" value="<?= vc_e($searchQ) ?>" placeholder="Enter a code (VO-..., VV-..., VC-...) or search outfits, cars, tags, creators..." autocomplete="off">
            <button type="submit" class="vc-btn vc-btn-sunset">Search / Look Up</button>
          </form>

          <div class="vc-sc-filters">
            <div class="vc-sc-pills" role="navigation" aria-label="Category filters">
              <a class="vc-tab-btn<?= ($filterKind === 'all' && $filterChar === '') ? ' is-active' : '' ?>" href="/showcase?sort=<?= rawurlencode($sort) ?><?= $searchQ !== '' ? '&amp;q=' . rawurlencode($searchQ) : '' ?>">All Creations</a>
              <a class="vc-tab-btn<?= $filterChar === 'lucia' ? ' is-active' : '' ?>" href="/showcase?kind=outfit&amp;character=lucia&amp;sort=<?= rawurlencode($sort) ?><?= $searchQ !== '' ? '&amp;q=' . rawurlencode($searchQ) : '' ?>">Lucia Outfits</a>
              <a class="vc-tab-btn<?= $filterChar === 'jason' ? ' is-active' : '' ?>" href="/showcase?kind=outfit&amp;character=jason&amp;sort=<?= rawurlencode($sort) ?><?= $searchQ !== '' ? '&amp;q=' . rawurlencode($searchQ) : '' ?>">Jason Outfits</a>
              <a class="vc-tab-btn<?= $filterKind === 'vehicle' ? ' is-active' : '' ?>" href="/showcase?kind=vehicle&amp;sort=<?= rawurlencode($sort) ?><?= $searchQ !== '' ? '&amp;q=' . rawurlencode($searchQ) : '' ?>">Modded Vehicles</a>
            </div>

            <form class="vc-sc-sort-form" action="/showcase" method="get">
              <?php if ($filterKind !== 'all'): ?><input type="hidden" name="kind" value="<?= vc_e($filterKind) ?>"><?php endif; ?>
              <?php if ($filterChar !== ''): ?><input type="hidden" name="character" value="<?= vc_e($filterChar) ?>"><?php endif; ?>
              <?php if ($searchQ !== ''): ?><input type="hidden" name="q" value="<?= vc_e($searchQ) ?>"><?php endif; ?>
              <label for="vc-sc-sort" class="vc-muted" style="font-size:0.84rem;">Sort:</label>
              <select id="vc-sc-sort" name="sort" onchange="this.form.submit()">
                <option value="trending"<?= $sort === 'trending' ? ' selected' : '' ?>>Trending</option>
                <option value="newest"<?= $sort === 'newest' ? ' selected' : '' ?>>Newest</option>
                <option value="downloads"<?= $sort === 'downloads' ? ' selected' : '' ?>>Most Imported</option>
                <option value="likes"<?= $sort === 'likes' ? ' selected' : '' ?>>Most Liked</option>
              </select>
            </form>
          </div>
        </div>

        <?php if (!empty($gallery['items'])): ?>
          <div class="vc-sc-grid">
            <?php foreach ($gallery['items'] as $item): ?>
              <?php vc_render_showcase_card($item); ?>
            <?php endforeach; ?>
          </div>

          <?php if (($gallery['pages'] ?? 1) > 1): ?>
            <nav class="vc-sc-pager" aria-label="Showcase pages">
              <?php for ($p = 1; $p <= min(12, (int)$gallery['pages']); $p++): ?>
                <?php
                  $qs = http_build_query(array_filter([
                      'kind'      => $filterKind !== 'all' ? $filterKind : null,
                      'character' => $filterChar !== '' ? $filterChar : null,
                      'q'         => $searchQ !== '' ? $searchQ : null,
                      'sort'      => $sort,
                      'page'      => $p > 1 ? $p : null,
                  ]));
                ?>
                <a class="vc-tab-btn<?= $p === (int)$gallery['page'] ? ' is-active' : '' ?>" href="/showcase<?= $qs ? '?' . vc_e($qs) : '' ?>"><?= $p ?></a>
              <?php endfor; ?>
            </nav>
          <?php endif; ?>
        <?php else: ?>
          <div class="vc-card vc-sc-empty">
            <span class="vc-pill cyan">Ready for Your First Build</span>
            <h2><?= $searchQ !== '' ? 'No creations matched "' . vc_e($searchQ) . '"' : 'Be the first Creator in the Showcase!' ?></h2>
            <p>
              Open <strong>Vice Custom v<?= vc_e($version) ?></strong> on Windows, macOS, or Linux, design a custom outfit for Lucia or Jason or tune a car in the Mod Shop, then click <strong>Share &rarr; Publish to Showcase</strong> to mint your own Creator Code (<code>VC-XXXX-XXXX</code>) and shareable build code!
            </p>
            <div style="display:flex;flex-wrap:wrap;gap:12px;justify-content:center;margin-top:20px;">
              <?php if ($searchQ !== '' || $filterKind !== 'all'): ?>
                <a class="vc-btn vc-btn-glass" href="/showcase">Clear Filters</a>
              <?php endif; ?>
              <a class="vc-btn vc-btn-sunset" href="<?= vc_e($installerUrl) ?>">Download for Windows</a>
              <a class="vc-btn vc-btn-glass" href="<?= vc_e($macosUrl) ?>">Download for macOS</a>
              <a class="vc-btn vc-btn-glass" href="<?= vc_e($linuxUrl) ?>">Download for Linux</a>
            </div>
          </div>
        <?php endif; ?>

        <!-- How Creator Codes Work Band -->
        <div class="vc-grid-3" style="margin-top:46px;">
          <div class="vc-card glow-pink">
            <span class="vc-pill pink">VC-XXXX-XXXX</span>
            <h3 style="margin-top:12px;">Your Creator Code</h3>
            <p>Just like Animal Crossing's Able Sisters kiosk. Publish once in Vice Custom and get your permanent Creator Code (no login or password needed) so friends can browse all your outfits and builds.</p>
          </div>
          <div class="vc-card glow-cyan">
            <span class="vc-pill cyan">VO- &amp; VV- Short Codes</span>
            <h3 style="margin-top:12px;">Easy to Share Anywhere</h3>
            <p>Short 10-character codes like <code>VO-7K2M-9P4R</code> (outfit) and <code>VV-3H8N-5Q2W</code> (modded car) fit in TikTok bios, YouTube descriptions, Twitch chats, and Discord without pasting walls of text.</p>
          </div>
          <div class="vc-card">
            <span class="vc-pill green">Safe &amp; Verified</span>
            <h3 style="margin-top:12px;">3D Preview Before Saving</h3>
            <p>Every code is CRC-32 verified and checked against your save inside the Vice Custom desktop app before anything changes. Your save files stay strictly on your own computer.</p>
          </div>
        </div>
      <?php endif; ?>
    </div>
  </section>
</main>

<div id="vc-sc-toast" class="vc-sc-toast" role="status" aria-live="polite"></div>
<script defer src="/assets/js/showcase.js?v=<?= vc_e($version) ?>.1"></script>

<?php vc_render_footer($gh, 'showcase'); ?>
