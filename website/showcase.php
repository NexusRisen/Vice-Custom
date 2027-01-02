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
if (!in_array($filterKind, ['all', 'outfit', 'vehicle', 'avatar'], true)) {
    $filterKind = 'all';
}
$filterChar = strtolower(trim((string)($_GET['character'] ?? '')));
if (!in_array($filterChar, ['', 'lucia', 'jason'], true)) {
    $filterChar = '';
}
if ($filterChar !== '' && $filterKind === 'all') {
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
 * Resolve Showcase preview media (verified uploaded 3D snapshot or GTA VI Explorer six.mics.dev renders).
 */
function vc_showcase_media(array $item): array
{
    return vc_showcase_resolve_media($item);
}

/**
 * Studio scene catalogue (matches website/studio/manifest.json).
 */
function vc_studio_scenes(bool $isCar): array
{
    if ($isCar) {
        return [
            ['id' => 'garage_vice_neon', 'name' => 'Vice Neon', 'file' => '/studio/scenes/garage_vice_neon.webp?v=2', 'thumb' => '/studio/scenes/thumbs/garage_vice_neon.webp?v=2'],
            ['id' => 'garage_ocean_customs', 'name' => 'Ocean Beach', 'file' => '/studio/scenes/garage_ocean_customs.webp?v=2', 'thumb' => '/studio/scenes/thumbs/garage_ocean_customs.webp?v=2'],
            ['id' => 'garage_drift_bay', 'name' => 'Drift Bay', 'file' => '/studio/scenes/garage_drift_bay.webp?v=2', 'thumb' => '/studio/scenes/thumbs/garage_drift_bay.webp?v=2'],
            ['id' => 'garage_penthouse', 'name' => 'Penthouse', 'file' => '/studio/scenes/garage_penthouse.webp?v=2', 'thumb' => '/studio/scenes/thumbs/garage_penthouse.webp?v=2'],
            ['id' => 'garage_hangar', 'name' => 'Airfield Hangar', 'file' => '/studio/scenes/garage_hangar.webp?v=2', 'thumb' => '/studio/scenes/thumbs/garage_hangar.webp?v=2'],
        ];
    }
    return [
        ['id' => 'boutique_luxury', 'name' => 'Luxury Boutique', 'file' => '/studio/scenes/boutique_luxury.webp', 'thumb' => '/studio/scenes/thumbs/boutique_luxury.webp'],
        ['id' => 'boutique_penthouse', 'name' => 'Y-Hotel Closet', 'file' => '/studio/scenes/boutique_penthouse.webp', 'thumb' => '/studio/scenes/thumbs/boutique_penthouse.webp'],
        ['id' => 'boutique_streetwear', 'name' => 'Streetwear', 'file' => '/studio/scenes/boutique_streetwear.webp', 'thumb' => '/studio/scenes/thumbs/boutique_streetwear.webp'],
        ['id' => 'boutique_neon_lounge', 'name' => 'Neon Lounge', 'file' => '/studio/scenes/boutique_neon_lounge.webp', 'thumb' => '/studio/scenes/thumbs/boutique_neon_lounge.webp'],
        ['id' => 'boutique_photo_studio', 'name' => 'Photo Studio', 'file' => '/studio/scenes/boutique_photo_studio.webp', 'thumb' => '/studio/scenes/thumbs/boutique_photo_studio.webp'],
    ];
}

/**
 * Render the visual media stage for a Showcase card or single-code detail view.
 * Renders interactive Mod Shop 360° & Boutique Studio stages alongside Creator Photos.
 */
function vc_render_showcase_visual(array $item, bool $large = false): void
{
    $isCar = ($item['kind'] ?? '') === 'vehicle';
    $isAvatar = ($item['kind'] ?? '') === 'avatar';
    $char = strtolower((string)($item['character'] ?? ''));
    if ($char !== 'lucia' && $char !== 'jason') {
        $char = 'lucia';
    }
    $meta = is_array($item['meta'] ?? null) ? $item['meta'] : [];
    $media = vc_showcase_media($item);
    $mode = (string)($media['mode'] ?? '');
    $title = (string)($item['title'] ?? 'Vice Custom Showcase');
    $lgCls = $large ? ' is-lg' : '';

    // Legacy pre-Studio WebGL uploads (before 2026-12-20 05:00 UTC with no studio_scene) default to Studio View,
    // while new Studio snapshots & custom PS5/Xbox photos default to Creator Photo with a 1-click Studio toggle.
    $createdTs = !empty($item['created_at']) ? strtotime((string)$item['created_at'] . ' UTC') : 0;
    $hasUpload = ($mode === 'upload' && !empty($media['src']));
    $isLegacyUpload = $hasUpload && empty($meta['studio_scene']) && $createdTs > 0 && $createdTs < strtotime('2026-12-20 05:00:00 UTC');

    $scenes = vc_studio_scenes($isCar);
    $wantedScene = (string)($meta['studio_scene'] ?? '');
    if ($isCar && $wantedScene === '') {
        $vHay = strtolower(trim((string)($meta['vehicle_class'] ?? '') . ' ' . (string)($meta['model_label'] ?? '') . ' ' . (string)($meta['model'] ?? '') . ' ' . $title));
        if (preg_match('/\b(plane|planes|jet|lazer|hydra|heli|helicopter|helicopters|aircraft|military|besra|alkonost|strikeforce)\b/', $vHay)) {
            $wantedScene = 'garage_hangar';
        }
    }
    $activeScene = $scenes[0];
    foreach ($scenes as $sc) {
        if ($sc['id'] === $wantedScene) {
            $activeScene = $sc;
            break;
        }
    }

    // ---- GALLERY CARD ($large === false) ----
    if (!$large) {
        $hasCarpic = $isCar && !empty($media['vehicle_url']) && str_starts_with((string)$media['vehicle_url'], '/assets3d/carpics/');
        if ($hasUpload && !$isLegacyUpload && !$hasCarpic) {
            $fb = (string)($media['fallback_url'] ?? '');
            ?>
            <img
              src="<?= vc_e((string)$media['src']) ?>"
              <?php if ($fb !== ''): ?>data-fallback-src="<?= vc_e($fb) ?>"<?php endif; ?>
              alt="<?= vc_e($title) ?>"
              class="vc-sc-upload-img"
              loading="lazy"
              decoding="async"
            >
            <?php
            return;
        }

        if ($isCar) {
            $vehSrc = (string)($media['vehicle_url'] ?: ($media['src'] ?? ''));
            $plate = trim((string)($meta['plate'] ?? ''));
            $modelLabel = trim((string)($meta['model_label'] ?? $meta['model'] ?? ''));
            $modelSlug = preg_replace('/[^a-z0-9_]+/', '', strtolower((string)($meta['model'] ?? ''))) ?? '';
            $localCarFb = ($modelSlug !== '' && is_file(__DIR__ . '/assets/art/vehicles/' . $modelSlug . '-320.webp'))
                ? ('/assets/art/vehicles/' . $modelSlug . '-320.webp')
                : '/assets/screens/garage-studio.png';
            ?>
            <div class="vc-sc-stage is-car has-studio-bg" style="background-image:url('<?= vc_e($activeScene['file']) ?>');background-size:cover;background-position:center;background-repeat:no-repeat;">
              <div class="vc-sc-stage-glow" aria-hidden="true"></div>
              <?php if ($vehSrc !== ''): ?>
                <div class="vc-sc-car-stack">
                  <img src="<?= vc_e($vehSrc) ?>" alt="" class="vc-sc-car-shadow is-wide" referrerpolicy="no-referrer" loading="lazy" decoding="async" aria-hidden="true">
                  <img src="<?= vc_e($vehSrc) ?>" alt="" class="vc-sc-car-shadow is-ao" referrerpolicy="no-referrer" loading="lazy" decoding="async" aria-hidden="true">
                  <img
                    src="<?= vc_e($vehSrc) ?>"
                    data-fallback-src="<?= vc_e($localCarFb) ?>"
                    alt="<?= vc_e($modelLabel !== '' ? ($title . ' - ' . $modelLabel) : $title) ?>"
                    class="vc-sc-car-img"
                    referrerpolicy="no-referrer"
                    loading="lazy"
                    decoding="async"
                  >
                </div>
              <?php endif; ?>
              <?php if ($plate !== ''): ?>
                <span class="vc-sc-plate-float" title="License plate"><?= vc_e($plate) ?></span>
              <?php endif; ?>
            </div>
            <?php
            return;
        }

        $garments = is_array($media['garments'] ?? null) ? $media['garments'] : [];
        $topPieces = array_slice($garments, 0, 4);
        $avatarImg = (string)($media['avatar_url'] ?? ('/assets/art/' . $char . '-avatar-256.webp'));
        $portraitImg = (string)($media['portrait_url'] ?? ('/assets/art/' . $char . '-portrait-1200.webp'));
        $charName = ucfirst($char);
        $hasPieces = !empty($topPieces);
        ?>
        <div class="vc-sc-stage is-outfit is-<?= vc_e($char) ?> has-studio-bg<?= $hasPieces ? ' has-pieces is-design-only' : ' is-solo' ?>" style="background-image:url('<?= vc_e($activeScene['file']) ?>');background-size:cover;background-position:center;background-repeat:no-repeat;">
          <div class="vc-sc-stage-glow" aria-hidden="true"></div>
          <span class="vc-sc-char-chip is-float">
            <img src="<?= vc_e($avatarImg) ?>" alt="<?= vc_e($charName) ?>" width="22" height="22" loading="lazy">
            <span><?= vc_e($charName) ?><?= $hasPieces ? (' · ' . count($garments) . (count($garments) === 1 ? ' piece' : ' pieces')) : '' ?></span>
          </span>
          <?php if (!$hasPieces): ?>
            <div class="vc-sc-lb-char">
              <img src="<?= vc_e($portraitImg) ?>" data-fallback-src="<?= vc_e($avatarImg) ?>" alt="<?= vc_e($charName . ' preview for ' . $title) ?>" class="vc-sc-char-model" loading="lazy" decoding="async">
            </div>
          <?php else: ?>
            <div class="vc-sc-lb-grid count-<?= min(4, count($topPieces)) ?>">
              <?php foreach ($topPieces as $gp): ?>
                <?php
                  $gpName = (string)($gp['name'] ?: ('#' . strtoupper((string)($gp['hash'] ?? ''))));
                  $gpSlot = (string)($gp['slot'] ?? '');
                  $gpRgb1 = (string)($gp['rgb1'] ?? '');
                  $gpRgb2 = (string)($gp['rgb2'] ?? '');
                  $gpUrl  = (string)($gp['url'] ?? '');
                ?>
                <div class="vc-sc-lb-tile<?= $gpUrl === '' ? ' is-swatch' : '' ?>" title="<?= vc_e($gpName) ?>" data-piece-name="<?= vc_e($gpName) ?>" data-piece-slot="<?= vc_e($gpSlot) ?>" data-piece-rgb1="<?= vc_e($gpRgb1) ?>" data-piece-rgb2="<?= vc_e($gpRgb2) ?>">
                  <?php if ($gpUrl !== ''): ?>
                    <img src="<?= vc_e($gpUrl) ?>" alt="<?= vc_e($gpName) ?>" referrerpolicy="no-referrer" loading="lazy" decoding="async">
                  <?php else: ?>
                    <div class="vc-sc-swatch-tile">
                      <span class="vc-sc-swatch-dot" style="background:<?= $gpRgb1 !== '' ? vc_e($gpRgb2 !== '' ? ('linear-gradient(135deg,' . $gpRgb1 . ' 50%,' . $gpRgb2 . ' 50%)') : $gpRgb1) : 'linear-gradient(135deg,#ff4da6,#24e5ff)' ?>"></span>
                      <strong class="vc-sc-swatch-name"><?= vc_e($gpName) ?></strong>
                    </div>
                  <?php endif; ?>
                </div>
              <?php endforeach; ?>
            </div>
          <?php endif; ?>
        </div>
        <?php
        return;
    }

    // ---- DETAIL VIEW ($large === true): Interactive Studio (+ Creator Photo Toggle for New Uploads Only) ----
    // Legacy pre-Studio WebGL captures are replaced cleanly by the interactive Studio stage (no "Original 3D Capture" tab).
    $showCreatorPhoto = $hasUpload && !$isLegacyUpload;
    $defaultToPhoto = $showCreatorPhoto;
    $studioLabel = $isCar ? 'Mod Shop 360°' : 'Boutique Studio';
    ?>
    <div class="vc-web-studio<?= $isCar ? ' is-car' : ' is-outfit' ?>" data-web-studio data-ws-active="<?= $defaultToPhoto ? 'photo' : 'studio' ?>">
      <?php if ($showCreatorPhoto): ?>
        <div class="vc-ws-topbar" role="tablist" aria-label="Preview mode">
          <button type="button" class="vc-ws-tab<?= $defaultToPhoto ? ' is-on' : '' ?>" data-ws-mode="photo" aria-selected="<?= $defaultToPhoto ? 'true' : 'false' ?>">Creator Photo</button>
          <button type="button" class="vc-ws-tab<?= !$defaultToPhoto ? ' is-on' : '' ?>" data-ws-mode="studio" aria-selected="<?= !$defaultToPhoto ? 'true' : 'false' ?>"><?= vc_e($studioLabel) ?></button>
        </div>
      <?php endif; ?>

      <div class="vc-ws-pane vc-ws-pane-studio" data-ws-pane="studio"<?= $defaultToPhoto ? ' hidden' : '' ?>>
        <?php if ($isCar): ?>
          <?php
            $vehUrl = (string)($media['vehicle_url'] ?: ($media['fallback_url'] ?? ''));
            $spinUrl = (string)($media['vehicle_spin_url'] ?? '');
            $plate = trim((string)($meta['plate'] ?? ''));
            $modelLabel = trim((string)($meta['model_label'] ?? $meta['model'] ?? ''));
            $modelSlug = preg_replace('/[^a-z0-9_]+/', '', strtolower((string)($meta['model'] ?? ''))) ?? '';
            $localCarFb = ($modelSlug !== '' && is_file(__DIR__ . '/assets/art/vehicles/' . $modelSlug . '-320.webp'))
                ? ('/assets/art/vehicles/' . $modelSlug . '-320.webp')
                : '/assets/screens/garage-studio.png';
          ?>
          <div class="vc-ws-stage is-car<?= $wantedScene === 'garage_hangar' ? ' is-aircraft' : '' ?>" data-ws-stage style="background-image:url('<?= vc_e($activeScene['file']) ?>');">
            <div class="vc-ws-vignette" aria-hidden="true"></div>
            <div class="vc-ws-car-box"<?= $spinUrl !== '' ? ' data-ws-spin="' . vc_e($spinUrl) . '"' : '' ?>>
              <div class="vc-ws-car-stack">
                <div class="vc-ws-spin-shadow is-wide" data-ws-shadow aria-hidden="true"></div>
                <div class="vc-ws-spin-shadow is-ao" data-ws-shadow aria-hidden="true"></div>
                <div class="vc-ws-spin-sprite" data-ws-sprite aria-hidden="true"></div>
                <?php if ($vehUrl !== ''): ?>
                  <img src="<?= vc_e($vehUrl) ?>" alt="" class="vc-ws-still-shadow is-wide" referrerpolicy="no-referrer" loading="eager" decoding="async" aria-hidden="true">
                  <img src="<?= vc_e($vehUrl) ?>" alt="" class="vc-ws-still-shadow is-ao" referrerpolicy="no-referrer" loading="eager" decoding="async" aria-hidden="true">
                  <img
                    src="<?= vc_e($vehUrl) ?>"
                    data-fallback-src="<?= vc_e($localCarFb) ?>"
                    alt="<?= vc_e($modelLabel !== '' ? ($title . ' - ' . $modelLabel) : $title) ?>"
                    class="vc-sc-car-img vc-ws-car-still"
                    referrerpolicy="no-referrer"
                    loading="eager"
                    decoding="async"
                  >
                <?php endif; ?>
              </div>
            </div>
            <?php if ($spinUrl !== ''): ?>
              <div class="vc-ws-spin-bar">
                <span class="vc-ws-drag-hint" data-ws-hint>Drag to spin 360°</span>
                <div class="vc-ws-ang-btns">
                  <button type="button" class="vc-ws-ang is-on" data-ws-frame="0">3/4 Front</button>
                  <button type="button" class="vc-ws-ang" data-ws-frame="14">Side</button>
                  <button type="button" class="vc-ws-ang" data-ws-frame="8">Rear</button>
                  <button type="button" class="vc-ws-ang" data-ws-frame="2">Front</button>
                  <button type="button" class="vc-ws-ang" data-ws-autospin title="Auto spin">⟳</button>
                </div>
              </div>
            <?php endif; ?>
            <?php if ($plate !== ''): ?>
              <span class="vc-sc-plate-float" title="License plate"><?= vc_e($plate) ?></span>
            <?php endif; ?>
          </div>
        <?php else: ?>
          <?php
            $garments = is_array($media['garments'] ?? null) ? $media['garments'] : [];
            $topPieces = array_slice($garments, 0, 6);
            $leftPieces = [];
            $rightPieces = [];
            foreach ($topPieces as $idx => $gp) {
                if ($idx % 2 === 0) {
                    $leftPieces[] = $gp;
                } else {
                    $rightPieces[] = $gp;
                }
            }
            $portraitImg = (string)($media['portrait_url'] ?? ('/assets/art/' . $char . '-portrait-1200.webp'));
            $avatarImg = (string)($media['avatar_url'] ?? ('/assets/art/' . $char . '-avatar-256.webp'));
            $charName = ucfirst($char);
            $npcLabel = trim((string)($meta['npc_name'] ?? ''));
          ?>
          <?php
            $bGridCls = count($topPieces) === 0 ? ' is-empty' : (count($topPieces) === 1 ? ' is-single' : '');
          ?>
          <div class="vc-ws-stage is-boutique is-<?= vc_e($char) ?>" data-ws-stage style="background-image:url('<?= vc_e($activeScene['file']) ?>');">
            <div class="vc-ws-vignette" aria-hidden="true"></div>
            <div class="vc-ws-boutique-grid<?= $bGridCls ?>">
              <?php if (!empty($leftPieces)): ?>
              <div class="vc-ws-rack">
                <?php foreach ($leftPieces as $gp): ?>
                  <?php $gpName = (string)($gp['name'] ?: ('#' . strtoupper((string)($gp['hash'] ?? '')))); ?>
                  <div class="vc-ws-rack-tile" title="<?= vc_e($gpName) ?>">
                    <?php if (!empty($gp['url'])): ?>
                      <img src="<?= vc_e((string)$gp['url']) ?>" alt="<?= vc_e($gpName) ?>" referrerpolicy="no-referrer" loading="eager" decoding="async">
                    <?php endif; ?>
                    <span><?= vc_e($gpName) ?></span>
                  </div>
                <?php endforeach; ?>
              </div>
              <?php endif; ?>

              <div class="vc-ws-hero-card is-<?= vc_e($char) ?>">
                <img src="<?= vc_e($portraitImg) ?>" data-fallback-src="<?= vc_e($avatarImg) ?>" alt="<?= vc_e($npcLabel !== '' ? $npcLabel : $charName) ?>" loading="eager" decoding="async">
                <div class="vc-ws-hero-cap">
                  <strong><?= vc_e($npcLabel !== '' ? $npcLabel : $charName) ?></strong>
                  <span><?= count($garments) ?> <?= count($garments) === 1 ? 'piece' : 'pieces' ?></span>
                </div>
              </div>

              <?php if (!empty($rightPieces)): ?>
              <div class="vc-ws-rack">
                <?php foreach ($rightPieces as $gp): ?>
                  <?php $gpName = (string)($gp['name'] ?: ('#' . strtoupper((string)($gp['hash'] ?? '')))); ?>
                  <div class="vc-ws-rack-tile" title="<?= vc_e($gpName) ?>">
                    <?php if (!empty($gp['url'])): ?>
                      <img src="<?= vc_e((string)$gp['url']) ?>" alt="<?= vc_e($gpName) ?>" referrerpolicy="no-referrer" loading="eager" decoding="async">
                    <?php endif; ?>
                    <span><?= vc_e($gpName) ?></span>
                  </div>
                <?php endforeach; ?>
              </div>
              <?php endif; ?>
            </div>
          </div>
        <?php endif; ?>

        <div class="vc-ws-scenes" role="group" aria-label="Switch studio backdrop">
          <?php foreach ($scenes as $sc): ?>
            <button type="button" class="vc-ws-scbtn<?= $sc['id'] === $activeScene['id'] ? ' is-on' : '' ?>" data-ws-scene="<?= vc_e($sc['file']) ?>">
              <img src="<?= vc_e($sc['thumb']) ?>" alt="" loading="lazy" decoding="async">
              <span><?= vc_e($sc['name']) ?></span>
            </button>
          <?php endforeach; ?>
        </div>
      </div>

      <?php if ($showCreatorPhoto): ?>
        <div class="vc-ws-pane vc-ws-pane-photo" data-ws-pane="photo"<?= !$defaultToPhoto ? ' hidden' : '' ?>>
          <img
            src="<?= vc_e((string)$media['src']) ?>"
            <?php if (!empty($media['fallback_url'])): ?>data-fallback-src="<?= vc_e((string)$media['fallback_url']) ?>"<?php endif; ?>
            alt="<?= vc_e($title) ?>"
            class="vc-sc-upload-img vc-zoomable"
            loading="eager"
            decoding="async"
          >
        </div>
      <?php endif; ?>
    </div>
    <?php
}

// SEO metadata & JSON-LD per mode
if ($mode === 'detail' && $detailItem) {
    $isCar = $detailItem['kind'] === 'vehicle';
    $isAvatar = $detailItem['kind'] === 'avatar';
    $kindLabel = $isCar ? 'GTA 6 Modded Vehicle' : ($isAvatar ? (ucfirst($detailItem['character'] ?: 'Custom') . ' GTA 6 Character / Avatar') : (ucfirst($detailItem['character'] ?: 'Custom') . ' GTA 6 Outfit'));
    $pageTitle = $detailItem['title'] . ' (' . $detailItem['share_code'] . ') - ' . $kindLabel . ' | Vice Custom Showcase';
    $pageDesc  = 'Import ' . $detailItem['title'] . ' by ' . $detailItem['creator']['display_name']
        . ' (' . $detailItem['share_code'] . ') directly into your GTA 6 PS5, Xbox, or PC save with Vice Custom.';
    $pagePath  = '/code/' . rawurlencode($detailItem['share_code']);
    $ogImg     = !empty($detailItem['thumb_url']) ? $detailItem['thumb_url'] : (VC_BASE_URL . '/assets/screens/og-card.png?v=1167');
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
    $ogImg     = VC_BASE_URL . '/assets/screens/og-card.png?v=1167';
    $crumbs    = [
        ['name' => 'Home', 'url' => '/'],
        ['name' => 'Community Showcase', 'url' => '/showcase'],
        ['name' => $creatorProfile['display_name'], 'url' => $pagePath],
    ];
} else {
    $pageTitle = 'GTA 6 Outfits, Characters, Avatars & Modded Cars Showcase | Vice Custom';
    $pageDesc  = 'Browse custom Lucia & Jason outfits, NPC Swap characters/avatars, and modded cars shared by Vice Custom users with custom Mod Shop and Boutique studio renders. Import any VO-, VA-, VV-, or Creator VC- code into PS5, Xbox, or PC saves.';
    $pagePath  = '/showcase';
    $ogImg     = VC_BASE_URL . '/assets/screens/og-card.png?v=1167';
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
    $isAvatar = ($item['kind'] ?? '') === 'avatar';
    $char = (string)($item['character'] ?? '');
    $meta = is_array($item['meta'] ?? null) ? $item['meta'] : [];
    $sensitive = !empty($item['is_sensitive']);
    $code = (string)$item['share_code'];
    $badgeClass = $isCar ? 'cyan' : ($isAvatar ? 'pink' : ($char === 'jason' ? 'gold' : 'pink'));
    $badgeText = $isCar
        ? 'Modded Car'
        : ($isAvatar ? (ucfirst($char ?: 'Custom') . ' Avatar') : ($char === 'jason' ? 'Jason Outfit' : 'Lucia Outfit'));
    $avatarFacts = array_filter([
        (string)($meta['npc_name'] ?? ''),
        !empty($meta['slider_count']) ? ((int)$meta['slider_count'] . ' sliders') : '',
        !empty($meta['piece_count']) ? ((int)$meta['piece_count'] . ' pcs') : '',
    ]);
    $subFact = $isCar
        ? trim(($meta['model_label'] ?? $meta['model'] ?? 'Custom Vehicle') . (!empty($meta['plate']) ? ' · ' . $meta['plate'] : ''))
        : ($isAvatar ? implode(' · ', $avatarFacts) : (((int)($meta['piece_count'] ?? 0)) . ' piece' . (((int)($meta['piece_count'] ?? 0)) === 1 ? '' : 's')));
    ?>
    <article class="vc-sc-card" data-code="<?= vc_e($code) ?>">
      <a class="vc-sc-media<?= $sensitive ? ' is-sensitive' : '' ?>" href="/code/<?= rawurlencode($code) ?>">
        <?php vc_render_showcase_visual($item, false); ?>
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
          $isAvatar = $detailItem['kind'] === 'avatar';
          $char = (string)($detailItem['character'] ?? '');
          $meta = is_array($detailItem['meta'] ?? null) ? $detailItem['meta'] : [];
          $detailMedia = vc_showcase_media($detailItem);
          $code = (string)$detailItem['share_code'];
        ?>
        <div class="vc-sc-detail-grid">
          <div class="vc-sc-detail-media<?= !empty($detailItem['is_sensitive']) ? ' is-sensitive' : '' ?>">
            <?php vc_render_showcase_visual($detailItem, true); ?>
            <?php if (!empty($detailItem['is_sensitive'])): ?>
              <button type="button" class="vc-sc-sens-toggle" data-sens-toggle aria-pressed="false">Tap or hover to preview</button>
            <?php endif; ?>
          </div>

          <div class="vc-sc-detail-panel">
            <div style="display:flex;flex-wrap:wrap;gap:8px;margin-bottom:12px;">
              <span class="vc-pill <?= $isCar ? 'cyan' : ($isAvatar ? 'pink' : ($char === 'jason' ? 'gold' : 'pink')) ?>">
                <?= vc_e($isCar ? 'Modded Vehicle' : ($isAvatar ? (ucfirst($char ?: 'Custom') . ' Character / Avatar') : (ucfirst($char ?: 'Custom') . ' Outfit'))) ?>
              </span>
              <span class="vc-pill">CRC-32 Verified</span>
              <span class="vc-pill">PS5 &middot; Xbox &middot; PC</span>
            </div>

            <h1 style="margin:0 0 10px;font-size:clamp(1.7rem,3.4vw,2.5rem);"><?= vc_e($detailItem['title']) ?></h1>

            <div class="vc-sc-creator-strip">
              <div>
                <div class="vc-muted" style="font-size:0.78rem;">Posted by</div>
                <a class="vc-sc-creator-link" href="/creator/<?= rawurlencode($detailItem['creator']['creator_code']) ?>">
                  <strong><?= vc_e($detailItem['creator']['display_name']) ?></strong>
                  <span class="vc-sc-mini-code"><?= vc_e($detailItem['creator']['creator_code']) ?></span>
                </a>
              </div>
              <a class="vc-btn vc-btn-sm vc-btn-glass" href="/creator/<?= rawurlencode($detailItem['creator']['creator_code']) ?>">More from <?= vc_e($detailItem['creator']['display_name']) ?></a>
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
              <?php $detailGarments = is_array($detailMedia['garments'] ?? null) ? $detailMedia['garments'] : []; ?>
              <?php if ($isAvatar): ?>
              <div class="vc-sc-specs" style="margin-bottom:14px;">
                <h3>Character &amp; Avatar Build</h3>
                <div class="vc-sc-spec-grid">
                  <div><span>Base Character</span><strong><?= vc_e(ucfirst($char ?: 'Lucia')) ?></strong></div>
                  <?php if (!empty($meta['npc_name']) || !empty($meta['npc_preset'])): ?>
                    <div><span>NPC Swap Look</span><strong><?= vc_e((string)($meta['npc_name'] ?: $meta['npc_preset'])) ?></strong></div>
                  <?php endif; ?>
                  <?php if (!empty($meta['skin'])): ?>
                    <div><span>Body Skin</span><strong><?= vc_e((string)$meta['skin']) ?></strong></div>
                  <?php endif; ?>
                  <?php if (!empty($meta['complexion'])): ?>
                    <div><span>Complexion</span><strong><?= vc_e((string)$meta['complexion']) ?></strong></div>
                  <?php endif; ?>
                  <?php if (!empty($meta['slider_count'])): ?>
                    <div><span>Body Sliders</span><strong><?= number_format((int)$meta['slider_count']) ?> customized</strong></div>
                  <?php endif; ?>
                  <?php if (!empty($meta['studio_scene'])): ?>
                    <div><span>Boutique Scene</span><strong><?= vc_e(ucwords(str_replace('_', ' ', (string)$meta['studio_scene']))) ?></strong></div>
                  <?php endif; ?>
                </div>
              </div>
              <?php endif; ?>
              <div class="vc-sc-specs">
                <h3><?= $isAvatar ? 'Bundled Outfit' : 'Outfit Breakdown' ?> (<?= (int)($meta['piece_count'] ?? count($detailGarments)) ?> pieces)</h3>
                <?php if (!empty($detailGarments)): ?>
                  <div class="vc-sc-piece-grid">
                    <?php foreach ($detailGarments as $gp): ?>
                      <?php
                        $gpName = (string)($gp['name'] ?: ('#' . strtoupper((string)($gp['hash'] ?? ''))));
                        $gpSlot = (string)($gp['slot'] ?? '');
                        $gpRgb1 = (string)($gp['rgb1'] ?? '');
                        $gpRgb2 = (string)($gp['rgb2'] ?? '');
                        $gpUrl  = (string)($gp['url'] ?? '');
                      ?>
                      <div class="vc-sc-piece-card" data-piece-name="<?= vc_e($gpName) ?>" data-piece-slot="<?= vc_e($gpSlot) ?>" data-piece-rgb1="<?= vc_e($gpRgb1) ?>" data-piece-rgb2="<?= vc_e($gpRgb2) ?>">
                        <?php if ($gpUrl !== ''): ?>
                          <img src="<?= vc_e($gpUrl) ?>" alt="<?= vc_e($gpName) ?>" referrerpolicy="no-referrer" loading="lazy" decoding="async">
                        <?php else: ?>
                          <div class="vc-sc-swatch-tile is-card">
                            <span class="vc-sc-swatch-dot" style="background:<?= $gpRgb1 !== '' ? vc_e($gpRgb2 !== '' ? ('linear-gradient(135deg,' . $gpRgb1 . ' 50%,' . $gpRgb2 . ' 50%)') : $gpRgb1) : 'linear-gradient(135deg,#ff4da6,#24e5ff)' ?>"></span>
                            <?php if ($gpSlot !== ''): ?><em class="vc-sc-swatch-slot"><?= vc_e($gpSlot) ?></em><?php endif; ?>
                          </div>
                        <?php endif; ?>
                        <span><?= vc_e($gpName) ?></span>
                      </div>
                    <?php endforeach; ?>
                  </div>
                <?php endif; ?>
                <?php if (empty($detailGarments) && !empty($meta['piece_names'])): ?>
                  <div class="vc-sc-chips">
                    <?php foreach ($meta['piece_names'] as $pn): ?>
                      <span class="vc-pill"><?= vc_e((string)$pn) ?></span>
                    <?php endforeach; ?>
                  </div>
                <?php elseif (empty($detailGarments)): ?>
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
              <h4>How to add this to your save</h4>
              <ol>
                <li>Open <strong>Vice Custom</strong> on Windows, Mac, or Linux and load your PS5, Xbox, VODKA, VIctory, or Whiplash save.</li>
                <li>Click <strong>Showcase</strong> at the top (or open <?= $isCar ? '<strong>Garage &rarr; Share &amp; import</strong>' : ($isAvatar ? '<strong>Wardrobe &rarr; NPC Swap</strong>' : '<strong>Wardrobe &rarr; Outfit Editor &rarr; Import</strong>') ?>).</li>
                <li>Paste <code><?= vc_e($code) ?></code><?= $isCar ? ', choose whether it belongs to <strong>Shared, Jason, or Lucia</strong>, inspect it in the Mod Shop Studio,' : ', preview it in the Boutique Studio,' ?> and save it back to your console.</li>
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
            <span class="vc-kicker pink">Creator Profile</span>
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
              <h3>Nothing posted yet</h3>
              <p>This creator hasn't uploaded any outfits or modded cars yet.</p>
              <a class="vc-btn vc-btn-glass" href="/showcase" style="margin-top:16px;">Back to Showcase</a>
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
            <span class="vc-kicker">Player-Made Characters, Outfits &amp; Modded Cars</span>
            <h1>Community <span class="vc-text-sunset">Showcase</span></h1>
            <p class="vc-hero-lead" style="max-width:680px;">
              Browse custom <strong>Characters &amp; Avatars</strong> (<code>VA-</code>), <strong>Lucia &amp; Jason outfits</strong> (<code>VO-</code>), and <strong>modded cars</strong> (<code>VV-</code>) captured in our custom Mod Shop &amp; Boutique Studios or in-game PS5/Xbox photos. Paste any code into Vice Custom to import straight into your save.
            </p>
          </div>
          <div class="vc-sc-mini-stats">
            <div class="vc-stat-tile">
              <div class="vc-stat-k">Avatars</div>
              <div class="vc-stat-v"><?= number_format((int)($stats['total_avatars'] ?? 0)) ?></div>
            </div>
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
            <input type="text" name="lookup" value="<?= vc_e($searchQ) ?>" placeholder="Enter a code (VO-..., VA-..., VV-..., VC-...) or search outfits, avatars, cars, tags..." autocomplete="off">
            <button type="submit" class="vc-btn vc-btn-sunset">Search / Look Up</button>
          </form>

          <div class="vc-sc-filters">
            <div class="vc-sc-pills" role="navigation" aria-label="Category filters">
              <a class="vc-tab-btn<?= ($filterKind === 'all' && $filterChar === '') ? ' is-active' : '' ?>" href="/showcase?sort=<?= rawurlencode($sort) ?><?= $searchQ !== '' ? '&amp;q=' . rawurlencode($searchQ) : '' ?>">Everything</a>
              <a class="vc-tab-btn<?= $filterKind === 'avatar' ? ' is-active' : '' ?>" href="/showcase?kind=avatar&amp;sort=<?= rawurlencode($sort) ?><?= $searchQ !== '' ? '&amp;q=' . rawurlencode($searchQ) : '' ?>">Characters &amp; Avatars</a>
              <a class="vc-tab-btn<?= ($filterKind === 'outfit' && $filterChar === 'lucia') ? ' is-active' : '' ?>" href="/showcase?kind=outfit&amp;character=lucia&amp;sort=<?= rawurlencode($sort) ?><?= $searchQ !== '' ? '&amp;q=' . rawurlencode($searchQ) : '' ?>">Lucia Outfits</a>
              <a class="vc-tab-btn<?= ($filterKind === 'outfit' && $filterChar === 'jason') ? ' is-active' : '' ?>" href="/showcase?kind=outfit&amp;character=jason&amp;sort=<?= rawurlencode($sort) ?><?= $searchQ !== '' ? '&amp;q=' . rawurlencode($searchQ) : '' ?>">Jason Outfits</a>
              <a class="vc-tab-btn<?= $filterKind === 'vehicle' ? ' is-active' : '' ?>" href="/showcase?kind=vehicle&amp;sort=<?= rawurlencode($sort) ?><?= $searchQ !== '' ? '&amp;q=' . rawurlencode($searchQ) : '' ?>">Modded Cars</a>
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
          <?php $featured = vc_explorer_featured_previews(); ?>
          <div class="vc-card vc-sc-empty">
            <span class="vc-pill cyan">Showcase</span>
            <h2><?= $searchQ !== '' ? 'Nothing matched "' . vc_e($searchQ) . '"' : 'No community uploads in this tab yet' ?></h2>
            <p>
              Open <strong>Vice Custom v<?= vc_e($version) ?></strong> on Windows, Mac, or Linux, put together a Lucia or Jason outfit or mod a car in your garage, then click <strong>Share &rarr; Publish online</strong>. You'll get your own Creator Code (<code>VC-XXXX-XXXX</code>) and a short code anyone can import.
            </p>
            <div style="display:flex;flex-wrap:wrap;gap:12px;justify-content:center;margin-top:20px;">
              <?php if ($searchQ !== '' || $filterKind !== 'all'): ?>
                <a class="vc-btn vc-btn-glass" href="/showcase">Show Everything</a>
              <?php endif; ?>
              <a class="vc-btn vc-btn-sunset" href="<?= vc_e($installerUrl) ?>">Download for Windows</a>
              <a class="vc-btn vc-btn-glass" href="<?= vc_e($macosUrl) ?>">Download for macOS</a>
              <a class="vc-btn vc-btn-glass" href="<?= vc_e($linuxUrl) ?>">Download for Linux</a>
            </div>
          </div>

          <?php if (!empty($featured['chars']) || !empty($featured['vehicles'])): ?>
            <div class="vc-sc-preview-band">
              <div class="vc-sc-preview-head">
                <div>
                  <span class="vc-kicker pink">GTA VI Explorer Visuals</span>
                  <h3>Characters, Outfits &amp; Vehicles Ready to Share</h3>
                </div>
                <a class="vc-btn vc-btn-sm vc-btn-glass" href="https://six.mics.dev/clothes" target="_blank" rel="noopener noreferrer">Browse GTA VI Explorer &rarr;</a>
              </div>
              <div class="vc-sc-preview-grid">
                <?php foreach (['lucia', 'jason'] as $who): ?>
                  <?php if ($filterKind === 'vehicle' || ($filterChar !== '' && $filterChar !== $who)) continue; ?>
                  <?php $ch = $featured['chars'][$who] ?? null; if (!$ch) continue; ?>
                  <div class="vc-sc-preview-card is-<?= vc_e($who) ?>">
                    <div class="vc-sc-stage is-outfit is-<?= vc_e($who) ?> has-pieces is-design-only">
                      <div class="vc-sc-stage-glow" aria-hidden="true"></div>
                      <span class="vc-sc-char-chip is-float">
                        <img src="<?= vc_e((string)$ch['avatar_url']) ?>" alt="<?= vc_e($ch['name']) ?>" width="22" height="22" loading="lazy">
                        <span><?= vc_e($ch['name']) ?></span>
                      </span>
                      <div class="vc-sc-lb-grid count-<?= min(4, count($ch['clothes'])) ?>">
                        <?php foreach (array_slice($ch['clothes'], 0, 4) as $cu): ?>
                          <div class="vc-sc-lb-tile" data-piece-name="<?= vc_e($ch['name'] . ' Outfit Piece') ?>" data-piece-slot="Clothing">
                            <img src="<?= vc_e((string)$cu) ?>" alt="<?= vc_e($ch['name']) ?> clothing render" referrerpolicy="no-referrer" loading="lazy" decoding="async">
                          </div>
                        <?php endforeach; ?>
                      </div>
                    </div>
                    <div class="vc-sc-preview-foot">
                      <strong><?= vc_e($ch['name']) ?> Custom Outfits</strong>
                      <span class="vc-muted">Share any wardrobe look with a <code>VO-</code> code</span>
                    </div>
                  </div>
                <?php endforeach; ?>

                <?php if ($filterKind !== 'outfit'): ?>
                  <?php foreach (array_slice($featured['vehicles'] ?? [], 0, 4) as $fv): ?>
                    <div class="vc-sc-preview-card is-car">
                      <div class="vc-sc-stage is-car">
                        <div class="vc-sc-stage-glow" aria-hidden="true"></div>
                        <img src="<?= vc_e((string)$fv['url']) ?>" alt="<?= vc_e((string)$fv['label']) ?> GTA VI render" class="vc-sc-car-img" referrerpolicy="no-referrer" loading="lazy" decoding="async">
                        <span class="vc-sc-plate-float">VIC  CUS</span>
                      </div>
                      <div class="vc-sc-preview-foot">
                        <strong><?= vc_e((string)$fv['label']) ?></strong>
                        <span class="vc-muted"><?= vc_e((string)$fv['class']) ?> &middot; Share builds via <code>VV-</code> code</span>
                      </div>
                    </div>
                  <?php endforeach; ?>
                <?php endif; ?>
              </div>
            </div>
          <?php endif; ?>
        <?php endif; ?>

        <!-- Explorer Character, Outfit & Vehicle Catalog Strip (always visible when gallery has < 6 items) -->
        <?php if (!empty($gallery['items']) && count($gallery['items']) < 6): ?>
          <?php $featured = vc_explorer_featured_previews(); ?>
          <div class="vc-sc-preview-band">
            <div class="vc-sc-preview-head">
              <div>
                <span class="vc-kicker pink">GTA VI Explorer Visuals</span>
                <h3>More Characters, Clothing &amp; Vehicles You Can Mod &amp; Share</h3>
              </div>
              <a class="vc-btn vc-btn-sm vc-btn-glass" href="https://six.mics.dev/clothes" target="_blank" rel="noopener noreferrer">Open GTA VI Explorer &rarr;</a>
            </div>
            <div class="vc-sc-preview-grid">
              <?php foreach (['lucia', 'jason'] as $who): ?>
                <?php $ch = $featured['chars'][$who] ?? null; if (!$ch) continue; ?>
                <a class="vc-sc-preview-card is-<?= vc_e($who) ?>" href="/showcase?kind=outfit&amp;character=<?= vc_e($who) ?>">
                  <div class="vc-sc-stage is-outfit is-<?= vc_e($who) ?> has-pieces is-design-only">
                    <div class="vc-sc-stage-glow" aria-hidden="true"></div>
                    <span class="vc-sc-char-chip is-float">
                      <img src="<?= vc_e((string)$ch['avatar_url']) ?>" alt="<?= vc_e($ch['name']) ?>" width="22" height="22" loading="lazy">
                      <span><?= vc_e($ch['name']) ?></span>
                    </span>
                    <div class="vc-sc-lb-grid count-<?= min(4, count($ch['clothes'])) ?>">
                      <?php foreach (array_slice($ch['clothes'], 0, 4) as $cu): ?>
                        <div class="vc-sc-lb-tile" data-piece-name="<?= vc_e($ch['name'] . ' Outfit Piece') ?>" data-piece-slot="Clothing">
                          <img src="<?= vc_e((string)$cu) ?>" alt="<?= vc_e($ch['name']) ?> clothing render" referrerpolicy="no-referrer" loading="lazy" decoding="async">
                        </div>
                      <?php endforeach; ?>
                    </div>
                  </div>
                  <div class="vc-sc-preview-foot">
                    <strong><?= vc_e($ch['name']) ?> Outfits</strong>
                    <span class="vc-muted">Share wardrobe outfits with <code>VO-</code> codes</span>
                  </div>
                </a>
              <?php endforeach; ?>
              <?php foreach (array_slice($featured['vehicles'] ?? [], 0, 2) as $fv): ?>
                <a class="vc-sc-preview-card is-car" href="/showcase?kind=vehicle">
                  <div class="vc-sc-stage is-car has-studio-bg" style="background-image:url('/studio/scenes/garage_vice_neon.webp?v=2');background-size:cover;background-position:center;background-repeat:no-repeat;">
                    <div class="vc-sc-stage-glow" aria-hidden="true"></div>
                    <div class="vc-sc-car-stack">
                      <img src="<?= vc_e((string)$fv['url']) ?>" alt="" class="vc-sc-car-shadow is-wide" referrerpolicy="no-referrer" loading="lazy" decoding="async" aria-hidden="true">
                      <img src="<?= vc_e((string)$fv['url']) ?>" alt="" class="vc-sc-car-shadow is-ao" referrerpolicy="no-referrer" loading="lazy" decoding="async" aria-hidden="true">
                      <img src="<?= vc_e((string)$fv['url']) ?>" alt="<?= vc_e((string)$fv['label']) ?> GTA VI render" class="vc-sc-car-img" referrerpolicy="no-referrer" loading="lazy" decoding="async">
                    </div>
                    <span class="vc-sc-plate-float">VIC  CUS</span>
                  </div>
                  <div class="vc-sc-preview-foot">
                    <strong><?= vc_e((string)$fv['label']) ?></strong>
                    <span class="vc-muted"><?= vc_e((string)$fv['class']) ?> &middot; Share modded cars with <code>VV-</code> codes</span>
                  </div>
                </a>
              <?php endforeach; ?>
            </div>
          </div>
        <?php endif; ?>

        <p class="vc-sc-explorer-credit">
          Character, clothing, and vehicle preview renders sourced from <a href="https://six.mics.dev/clothes" target="_blank" rel="noopener noreferrer">GTA VI Explorer (six.mics.dev)</a>.
        </p>

        <!-- How Creator Codes Work Band -->
        <div class="vc-grid-3" style="margin-top:46px;">
          <div class="vc-card glow-pink">
            <span class="vc-pill pink">VC-XXXX-XXXX</span>
            <h3 style="margin-top:12px;">One Code for All Your Builds</h3>
            <p>Upload once in Vice Custom and you get your own permanent Creator Code with no login or password needed. Give that code to friends so they can pull up every outfit and car you share in one spot.</p>
          </div>
          <div class="vc-card glow-cyan">
            <span class="vc-pill cyan">VO- &amp; VV- Codes</span>
            <h3 style="margin-top:12px;">Short Enough to Post Anywhere</h3>
            <p>Short 10-character codes like <code>VO-7K2M-9P4R</code> (outfit) and <code>VV-3H8N-5Q2W</code> (modded car) are easy to drop in Discord, TikTok bios, YouTube descriptions, or Twitch chat without pasting a huge block of text.</p>
          </div>
          <div class="vc-card">
            <span class="vc-pill green">Checked First</span>
            <h3 style="margin-top:12px;">Preview &amp; Pick Owner Before Saving</h3>
            <p>Vice Custom checks every code against your save, lets you view the outfit or car in 3D, and lets you assign imported <code>VV-</code> cars to <strong>Shared, Jason, or Lucia</strong> before changing anything. Your save files stay right on your own computer.</p>
          </div>
        </div>
      <?php endif; ?>
    </div>
  </section>
</main>

<div id="vc-sc-toast" class="vc-sc-toast" role="status" aria-live="polite"></div>
<script defer src="/assets/js/showcase.js?v=<?= vc_e($version) ?>.4"></script>

<?php vc_render_footer($gh, 'showcase'); ?>
