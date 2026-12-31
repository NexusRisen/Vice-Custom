<?php
declare(strict_types=1);

require_once __DIR__ . '/includes/layout.php';
require_once __DIR__ . '/includes/showcase_lib.php';
require_once __DIR__ . '/includes/relay_live.php';

$secretFile = __DIR__ . '/includes/garlic_secret.php';
if (is_file($secretFile)) {
    require_once $secretFile;
}

$gh = vc_github_releases();
$discord = vc_discord_stats();
$garlic = vc_garlic_stats();
$garlicUi = vc_garlic_ui($garlic);
$relayLive = vc_relay_live_snapshot();
$scStats = vc_showcase_stats();

$latest = $gh['latest'];
$version = $latest['version'] ?? VC_FALLBACK_VERSION;
$installerUrl = $latest['installer']['url'] ?? VC_GITHUB_RELEASES_URL;
$installerName = $latest['installer']['name'] ?? ('ViceCustom-' . $version . '-Setup.exe');
$installerSize = vc_format_bytes((int)($latest['installer']['size'] ?? 0));
$portableUrl = $latest['portable']['url'] ?? VC_GITHUB_RELEASES_URL;
$portableName = $latest['portable']['name'] ?? ('ViceCustom-' . $version . '-windows-x64.zip');
$portableSize = vc_format_bytes((int)($latest['portable']['size'] ?? 0));
$macosUrl = $latest['macos']['url'] ?? VC_GITHUB_RELEASES_URL;
$macosName = $latest['macos']['name'] ?? ('ViceCustom-' . $version . '-macos.zip');
$macosSize = vc_format_bytes((int)($latest['macos']['size'] ?? 0));
$macosDmgUrl = $latest['macos_dmg']['url'] ?? '';
$macosDmgName = $latest['macos_dmg']['name'] ?? ('ViceCustom-' . $version . '-macos-arm64.dmg');
$macosDmgSize = vc_format_bytes((int)($latest['macos_dmg']['size'] ?? 0));
$linuxUrl = $latest['linux']['url'] ?? VC_GITHUB_RELEASES_URL;
$linuxName = $latest['linux']['name'] ?? ('ViceCustom-' . $version . '-linux-x64.tar.gz');
$linuxSize = vc_format_bytes((int)($latest['linux']['size'] ?? 0));
$shaText = vc_latest_sha256_text($latest);
$publishedIso = !empty($latest['published_at']) ? gmdate('Y-m-d', strtotime($latest['published_at']) ?: time()) : gmdate('Y-m-d');

$schema = json_encode([
    '@context' => 'https://schema.org',
    '@graph' => [
        [
            '@type' => 'Organization',
            '@id' => VC_BASE_URL . '/#organization',
            'name' => 'Vice Custom',
            'url' => VC_BASE_URL . '/',
            'logo' => VC_BASE_URL . '/assets/art/icon-512.png',
            'sameAs' => [
                VC_GITHUB_URL,
                VC_DISCORD_URL,
            ],
        ],
        [
            '@type' => 'WebSite',
            '@id' => VC_BASE_URL . '/#website',
            'name' => 'Vice Custom - GTA VI Save Editor',
            'alternateName' => ['GTA 6 Save Editor', 'GTA VI Save Editor', 'Vice Custom'],
            'url' => VC_BASE_URL . '/',
            'publisher' => ['@id' => VC_BASE_URL . '/#organization'],
            'description' => 'Vice Custom is a free, open-source GTA VI story save editor for PS5, Xbox Series X|S, VODKA, VIctory, and Whiplash saves on Windows, macOS, and Linux.',
        ],
        [
            '@type' => 'SoftwareApplication',
            '@id' => VC_BASE_URL . '/#app',
            'name' => 'Vice Custom',
            'alternateName' => [
                'GTA 6 Save Editor',
                'GTA VI Save Editor',
                'Vice Custom GTA 6 Save Editor',
                'Vice Custom GTA VI Save Editor',
                'PS5 GTA 6 Save Editor',
                'Xbox GTA 6 Save Editor',
            ],
            'operatingSystem' => 'Windows 10, Windows 11, macOS, Linux',
            'applicationCategory' => 'UtilitiesApplication',
            'softwareVersion' => $version,
            'dateModified' => $publishedIso,
            'license' => 'https://www.gnu.org/licenses/gpl-3.0.en.html',
            'url' => VC_BASE_URL . '/',
            'downloadUrl' => $installerUrl,
            'releaseNotes' => VC_BASE_URL . '/releases.php',
            'softwareHelp' => VC_BASE_URL . '/support.php',
            'image' => VC_BASE_URL . '/assets/screens/og-card.png?v=1167',
            'screenshot' => [
                VC_BASE_URL . '/assets/screens/garage-studio.png?v=1167',
                VC_BASE_URL . '/assets/screens/npc-swap.png?v=1167',
                VC_BASE_URL . '/assets/screens/body-sliders.png?v=1167',
                VC_BASE_URL . '/assets/screens/teleport-map.png?v=1167',
                VC_BASE_URL . '/assets/screens/studio-editor.png?v=1167',
                VC_BASE_URL . '/assets/screens/garage-fleet.png?v=1167',
                VC_BASE_URL . '/assets/screens/trunk-editor.png?v=1167',
                VC_BASE_URL . '/assets/screens/guns-consumables.png?v=1167',
                VC_BASE_URL . '/assets/screens/world-map-regions.png?v=1167',
                VC_BASE_URL . '/assets/screens/editor-money.png?v=1167',
                VC_BASE_URL . '/assets/screens/console-connect.png?v=1167',
                VC_BASE_URL . '/assets/screens/magazine-styles.png?v=1167',
                VC_BASE_URL . '/assets/screens/recent-saves.png?v=1167',
                VC_BASE_URL . '/assets/screens/cloud-vault.png?v=2030',
                VC_BASE_URL . '/assets/screens/cloud-upload.png?v=2030',
                VC_BASE_URL . '/assets/screens/cloud-2fa.png?v=2030',
                VC_BASE_URL . '/assets/screens/cloud-recover.png?v=2030',
                VC_BASE_URL . '/assets/screens/streamer-mode.png?v=1167',
            ],
            'featureList' => [
                'GTA VI story save editing for PS5, Xbox Series X|S, VODKA, VIctory, and Whiplash',
                'Vice Custom Cloud: unlimited free encrypted save backups on vicecustom.net with Personal Vault Key, Ed25519-signed sessions, optional Google Authenticator (2FA), and 6-digit lost Vault Key recovery — no account required',
                'Independent ViceSave PS5 Worker Relay Server with 3-tier failover (Vice Custom Server -> GarlicSaves -> Velocity Save Crypto)',
                'Built-in 60 FPS Pro Hex Studio (ImHex-style virtualized hex & ASCII editor, JSAV region navigator, pinned bookmarks, click-to-copy Data Inspector, live CRC32, Shannon Entropy graph)',
                '1-Click Re-Region & Account Transfer across PSN accounts and regions (PPSA01547, PPSA38500, PPSA29660) preserving destination Account ID, Title ID & 96-byte keystone on retail and jailbroken PS5s',
                '3D Garage & Car Studio with Shared / Jason / Lucia vehicle ownership, Bulletproof Vehicles (stackable 5-part armour), AWD/FWD/RWD drive sets, Police Spec, Stance, Condition, and 25 Car Radio Stations',
                '1,300+ NPC Swap looks for Lucia and Jason, 35 PS5-tested Body Sliders with Live 3D Preview, Physique Freeze (no hunger, tiredness, or fitness loss), Fursuit, NPC Chains & Eye Colour',
                'Interactive 2D/3D Leonida Teleport Map with 1,764 POIs, 114 named landmarks, Skyfall (+1,000 m), and HALO Jump',
                'Lucia and Jason cash, BuckMe Checking, Family Savings, Safehouse Bed Stash, and 13 BuckMe Pending Deposit Senders (Anonymous, Moses Watkins, Yasmani, Tyrone, Dunk, Brian, Cal, Randy, Pete, Kenton, Billy, Andy, Bret) with reload persistence',
                'Automatic pre-edit original save backups with 1-click Restore Original, Vice Custom JB direct-LAN payload, offline LAN QR codes, and automated VirusTotal API verification & Ed25519-signed releases',
            ],
            'offers' => [
                '@type' => 'Offer',
                'price' => '0',
                'priceCurrency' => 'USD',
            ],
            'author' => [
                '@type' => 'Person',
                'name' => 'NexusRisen',
                'url' => VC_GITHUB_URL,
            ],
        ],
        [
            '@type' => 'FAQPage',
            'mainEntity' => [
                [
                    '@type' => 'Question',
                    'name' => 'Does Vice Custom work as a GTA VI save editor on PS5 and Xbox?',
                    'acceptedAnswer' => [
                        '@type' => 'Answer',
                        'text' => 'Yes. Vice Custom edits GTA 6 (GTA VI) story saves for PlayStation 5 (via home Wi-Fi Data Transfer and GarlicSaves), Xbox Series X|S (via Windows Xbox Cloud sync), VODKA, VIctory, and Whiplash. You can switch between PS5 and Xbox in one click from the top bar.',
                    ],
                ],
                [
                    '@type' => 'Question',
                    'name' => 'Can I choose whether added or modded cars belong to Jason, Lucia, or Shared?',
                    'acceptedAnswer' => [
                        '@type' => 'Answer',
                        'text' => 'Yes. Vice Custom lets you assign Shared, Jason, or Lucia ownership directly in the 3D Garage & Car Studio, Add a car, Replace, Police & emergency, Standouts, Special vehicles, Your garages, and when importing VV- or SGV1- shared vehicle codes.',
                    ],
                ],
                [
                    '@type' => 'Question',
                    'name' => 'Does Vice Custom include NPC Swap, 3D Body Sliders, Eye Colour, and a Teleport Map?',
                    'acceptedAnswer' => [
                        '@type' => 'Answer',
                        'text' => 'Yes. Vice Custom includes 1,300+ NPC Swap looks for Lucia and Jason (including PS5/Xbox-proven cast looks, custom skin tones, hair swaps, and face complexions), 35 PS5-tested Body Sliders with a live 3D mannequin preview, Experimental curated NPC chains & clothes and Eye Colour swaps with render-cache drawing data, and an interactive Leonida Teleport Map with 1,764 POIs, 114 landmarks, and Skyfall/HALO jumps.',
                    ],
                ],
                [
                    '@type' => 'Question',
                    'name' => 'Why should I use the Vice Custom desktop program instead of a website?',
                    'acceptedAnswer' => [
                        '@type' => 'Answer',
                        'text' => 'Real GTA 6 console saves on PS5, Xbox Series X|S, VODKA, VIctory, and Whiplash are encrypted binary containers (not plain JSON) and need direct home network transfers and automatic local backups. The Vice Custom desktop app handles encryption, checksums, local LAN QR access, optional on-disk 3D model caching, and console transfers properly on Windows, macOS, and Linux without uploading your saves to a website.',
                    ],
                ],
                [
                    '@type' => 'Question',
                    'name' => 'Does Vice Custom run on Mac (Apple Silicon / Intel) and Linux / Steam Deck?',
                    'acceptedAnswer' => [
                        '@type' => 'Answer',
                        'text' => 'Yes. Vice Custom ships official signed builds for Windows (.EXE installer + portable ZIP), macOS (Universal Apple Silicon & Intel auto-updating ZIP + Apple Silicon DMG), and Linux x64 / Steam Deck (self-contained auto-updating tar.gz with desktop menu launcher).',
                    ],
                ],
                [
                    '@type' => 'Question',
                    'name' => 'Can Vice Custom re-region or transfer GTA 6 PS5 saves between accounts?',
                    'acceptedAnswer' => [
                        '@type' => 'Answer',
                        'text' => 'Yes. Vice Custom includes a built-in 1-click Re-Region & Account Transfer tool (plus a splash-screen Replace Save wizard) that transfers GTA VI saves across PSN accounts and regions (PPSA01547, PPSA38500, PPSA29660) on both non-jailbroken retail PS5s and jailbroken PS5s while keeping the destination Account ID, Title ID, and 96-byte keystone intact.',
                    ],
                ],
                [
                    '@type' => 'Question',
                    'name' => 'Does Vice Custom have a built-in GTA VI hex editor and independent PS5 save server?',
                    'acceptedAnswer' => [
                        '@type' => 'Answer',
                        'text' => 'Yes. Vice Custom includes a built-in 60 FPS Pro Hex Studio (ImHex-style hex/ASCII viewer, JSAV region navigator, Data Inspector, CRC32, Shannon Entropy) and operates an independent ViceSave PS5 worker relay server with 3-tier failover (Vice Custom Server -> GarlicSaves -> Velocity Save Crypto) so you avoid single-queue bottlenecks.',
                    ],
                ],
                [
                    '@type' => 'Question',
                    'name' => 'Does Vice Custom include free cloud save backups?',
                    'acceptedAnswer' => [
                        '@type' => 'Answer',
                        'text' => 'Yes. Vice Custom Cloud provides unlimited free encrypted save backups on vicecustom.net for PS5, Xbox, and PC saves with zero account or signup required. Your private vault is protected by a Personal Vault Key (VC-XXXX-XXXX-XXXX-XXXX) and Ed25519-signed sessions, with optional Google Authenticator (2FA) to lock restores and deletes and automatically recover your Vault Key if you ever lose it.',
                    ],
                ],
                [
                    '@type' => 'Question',
                    'name' => 'Is Vice Custom free and safe to download?',
                    'acceptedAnswer' => [
                        '@type' => 'Answer',
                        'text' => 'Yes. Vice Custom is free and open source under GNU GPL v3 with no ads, trackers, or keyloggers. Every GitHub release ships with SHA256SUMS.txt, an Ed25519 signature (SHA256SUMS.txt.sig) verified by the built-in updater, and live VirusTotal API scan reports on vicecustom.net.',
                    ],
                ],
            ],
        ],
    ],
], JSON_UNESCAPED_SLASHES);

vc_render_head([
    'gh' => $gh,
    'discord' => $discord,
    'active' => 'home',
    'path' => '/',
    'title' => 'Vice Custom - Best Free GTA VI Save Editor (PS5, Xbox, Hex Studio & Re-Region)',
    'description' => 'Download Vice Custom v' . $version . ' for Windows, macOS & Linux. The #1 free, open-source GTA VI (GTA 6) save editor for PS5, Xbox Series X|S, VODKA, VIctory & Whiplash — featuring unlimited Vice Custom Cloud encrypted save backups with Google Authenticator 2FA, an independent PS5 worker server with 3-tier failover, built-in 60 FPS Pro Hex Studio, 1-click Re-Region & Account Transfer, 3D Garage Studio, 1,300+ NPC Swaps, 35 Body Sliders & VirusTotal Verified Clean builds.',
    'keywords' => 'GTA 6 save editor, GTA VI save editor, Vice Custom Cloud, GTA 6 cloud save backup, best GTA 6 save editor, Save Garage alternative, GTA 6 save editor PS5, GTA 6 save editor Xbox, GTA 6 re-region PS5 save, GTA 6 hex editor, GTA 6 account transfer save, GTA 6 NPC swap, GTA 6 body sliders, Vice Custom',
    'schema' => $schema,
]);
?>

<main>
  <!-- ==================== SUNSET HERO ==================== -->
  <section class="vc-hero">
    <div class="vc-hero-bg-art" aria-hidden="true"></div>
    <canvas id="vc-miami-canvas" class="vc-hero-canvas" aria-hidden="true"></canvas>
    <div class="vc-hero-vignette" aria-hidden="true"></div>

    <div class="vc-wrap">
      <div class="vc-hero-grid">
        <div>
          <div class="vc-eyebrow">
            <span class="vc-eyebrow-tag">Latest v<?= vc_e($version) ?></span>
            <span>Updated <?= vc_e(vc_time_ago($latest['published_at'] ?? null) ?: vc_format_date($latest['published_at'] ?? null)) ?> &middot; Windows, macOS &amp; Linux</span>
          </div>

          <h1>
            <span class="vc-text-sunset">Vice Custom</span><br>
            The GTA VI<br>
            <span class="vc-text-lagoon">Save Editor</span>
          </h1>

          <p class="vc-hero-lead">
            The flagship free, open-source <strong>GTA VI story save editor</strong> for <strong>PS5, Xbox Series X|S, VODKA, VIctory, and Whiplash</strong>. Featuring <strong>Unlimited Vice Custom Cloud Backups</strong> (with Google Authenticator 2FA), a <strong>3D Garage Studio</strong>, <strong>1,300+ NPC Swaps &amp; 3D Body Sliders</strong>, <strong>1,764 Teleport POIs</strong>, <strong>Built-in Hex Editor</strong>, and <strong>Bulletproof Vehicles</strong> — natively on Windows, macOS, and Linux.
          </p>

          <div class="vc-os-dl-bar" role="group" aria-label="Download Vice Custom for Windows, macOS, or Linux">
            <a class="vc-os-btn vc-os-btn-win" data-os-dl="windows" href="<?= vc_e($installerUrl) ?>" aria-label="Download Vice Custom Installer for Windows">
              <svg width="22" height="22" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M3 5.55 10.6 4.5v7.05H3V5.55zm0 12.9 7.6 1.05v-7H3v5.95zm8.55 1.18L21 21v-8.45h-9.45v7.08zm0-15.26v7.18H21V3l-9.45 1.37z"/></svg>
              <span class="vc-os-btn-text">
                <strong>Windows</strong>
                <small>Installer ZIP &middot; v<?= vc_e($version) ?></small>
              </span>
            </a>
            <a class="vc-os-btn vc-os-btn-mac" data-os-dl="macos" href="<?= vc_e($macosUrl) ?>" aria-label="Download Vice Custom for macOS">
              <svg width="22" height="22" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M16.36 12.66c-.02-2.08 1.7-3.08 1.78-3.13-.97-1.42-2.48-1.61-3.01-1.63-1.28-.13-2.5.75-3.15.75-.66 0-1.66-.73-2.73-.71-1.4.02-2.7.82-3.42 2.08-1.47 2.55-.38 6.32 1.05 8.39.7 1.01 1.53 2.15 2.63 2.11 1.06-.04 1.46-.68 2.74-.68 1.28 0 1.64.68 2.75.66 1.14-.02 1.86-1.03 2.55-2.05.81-1.18 1.14-2.32 1.16-2.38-.03-.01-2.33-.89-2.35-3.41zM14.3 6.53c.58-.7.97-1.68.86-2.66-.84.03-1.85.56-2.45 1.26-.53.61-1 1.61-.87 2.56.93.07 1.88-.47 2.46-1.16z"/></svg>
              <span class="vc-os-btn-text">
                <strong>macOS</strong>
                <small>Universal &middot; <?= vc_e($macosSize ?: 'ZIP') ?></small>
              </span>
            </a>
            <a class="vc-os-btn vc-os-btn-linux" data-os-dl="linux" href="<?= vc_e($linuxUrl) ?>" aria-label="Download Vice Custom for Linux">
              <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="3"/><path d="m7 10 3 2.5L7 15"/><path d="M13 15h4"/></svg>
              <span class="vc-os-btn-text">
                <strong>Linux</strong>
                <small>x64 &middot; <?= vc_e($linuxSize ?: 'tar.gz') ?></small>
              </span>
            </a>
          </div>

          <div class="vc-cta-row">
            <a class="vc-btn vc-btn-glass" href="/why-vice-custom">
              Why Vice Custom?
            </a>
            <a class="vc-btn vc-btn-glass" href="/releases.php">
              All Downloads &amp; Checksums
            </a>
            <a class="vc-btn vc-btn-discord" href="<?= vc_e(VC_DISCORD_URL) ?>" target="_blank" rel="noopener noreferrer">
              Join Discord
            </a>
          </div>

          <div class="vc-hero-meta">
            <span><strong style="color:var(--gold);">&bull;</strong> <a href="<?= vc_e($portableUrl) ?>">Windows Portable ZIP (<?= vc_e($portableSize) ?>)</a></span>
            <?php if ($macosDmgUrl !== ''): ?>
            <span><strong style="color:var(--pink);">&bull;</strong> <a href="<?= vc_e($macosDmgUrl) ?>">macOS Apple Silicon DMG (<?= vc_e($macosDmgSize) ?>)</a></span>
            <?php endif; ?>
            <span><strong style="color:var(--green);">&bull;</strong> Free, open source &amp; Ed25519 signed</span>
          </div>

          <?php
            $vtRowsHero = $shaText !== '' ? vc_parse_sha256_sums($shaText, is_array($latest['assets'] ?? null) ? $latest['assets'] : []) : [];
            $vtSetupRow = null;
            foreach ($vtRowsHero as $vr) {
                $fl = strtolower($vr['file']);
                if (str_contains($fl, 'windows-x64') && str_ends_with($fl, '.zip')) { $vtSetupRow = $vr; break; }
            }
            if (!$vtSetupRow) {
                foreach ($vtRowsHero as $vr) {
                    if (str_ends_with(strtolower($vr['file']), 'installer.zip')) { $vtSetupRow = $vr; break; }
                }
            }
            $vtSealUrl = $vtSetupRow['vt_url'] ?? '#releases';
          ?>
          <a class="vc-vt-seal" href="<?= vc_e($vtSealUrl) ?>" <?= $vtSetupRow ? 'target="_blank" rel="noopener noreferrer"' : '' ?> aria-label="View live VirusTotal scan report for Vice Custom v<?= vc_e($version) ?>">
            <span class="vc-vt-seal-icon" aria-hidden="true">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><polyline points="9 12 11 14 15 10"/></svg>
            </span>
            <span class="vc-vt-seal-body">
              <strong>VirusTotal Verified Clean <span class="vc-vt-seal-pill">0 / 67</span></strong>
              <small>SHA-256 &amp; Ed25519 signed &middot; Inspect v<?= vc_e($version) ?> scan report &rarr;</small>
            </span>
          </a>
        </div>

        <div class="vc-hero-stage">
          <div class="vc-window">
            <div class="vc-window-bar">
              <div class="vc-window-dots"><i></i><i></i><i></i></div>
              <span id="vc-hero-win-title">ViceCustom.exe &middot; v<?= vc_e($version) ?> &middot; Save Studio</span>
              <span class="vc-pill green">Live Build</span>
            </div>
            <img id="vc-hero-preview-img" class="vc-window-img" src="/assets/screens/garage-studio.png?v=1167" alt="Vice Custom GTA 6 Save Editor 3D Garage and Car Studio with paint, condition, radio, and plates" width="1440" height="940" style="transition:opacity 0.2s ease;">
          </div>

          <div class="vc-hero-thumbs" role="group" aria-label="Switch preview screenshot">
            <button type="button" class="vc-hero-thumb is-active" data-hero-thumb
              data-img="/assets/screens/garage-studio.png?v=1167"
              data-alt="Vice Custom 3D Garage and Car Editor Studio"
              data-label="ViceCustom.exe · v<?= vc_e($version) ?> · 3D Garage Studio">3D Garage</button>
            <button type="button" class="vc-hero-thumb" data-hero-thumb
              data-img="/assets/screens/npc-swap.png?v=1167"
              data-alt="Vice Custom 1,300+ NPC Swap for Lucia and Jason with Mud Park Party, Vicki, Mandy, and skin tone controls"
              data-label="ViceCustom.exe · v<?= vc_e($version) ?> · 1,300+ NPC Swap">NPC Swap</button>
            <button type="button" class="vc-hero-thumb" data-hero-thumb
              data-img="/assets/screens/body-sliders.png?v=1167"
              data-alt="Vice Custom 35 PS5-tested Body Sliders with Live 3D Body Preview"
              data-label="ViceCustom.exe · v<?= vc_e($version) ?> · 3D Body Sliders">3D Body Sliders</button>
            <button type="button" class="vc-hero-thumb" data-hero-thumb
              data-img="/assets/screens/teleport-map.png?v=1167"
              data-alt="Vice Custom Interactive Leonida Teleport Map with 1,764 POIs and 114 landmarks"
              data-label="ViceCustom.exe · v<?= vc_e($version) ?> · Teleport Map (1,764 POIs)">Teleport Map</button>
            <button type="button" class="vc-hero-thumb" data-hero-thumb
              data-img="/assets/screens/cloud-vault.png?v=2030"
              data-alt="Vice Custom Unlimited Cloud encrypted save vault with Google Authenticator 2FA"
              data-label="ViceCustom.exe · v<?= vc_e($version) ?> · Vice Custom Cloud">Cloud Vault</button>
            <button type="button" class="vc-hero-thumb" data-hero-thumb
              data-img="/assets/screens/studio-editor.png?v=1167"
              data-alt="Vice Custom GTA 6 Save Editor main hub"
              data-label="ViceCustom.exe · v<?= vc_e($version) ?> · Save Studio">Save Studio</button>
          </div>

          <div class="vc-float-badge">
            <div>
              <strong>Vice Custom Cloud (Unlimited Vault + 2FA), 3D Garage Studio, 1,300+ NPC Swaps &amp; 1-click PS5 / Xbox switcher.</strong>
              <small>Google Authenticator Vault Key recovery, Bulletproof Vehicles, offline LAN QR codes, on-disk 3D cache &amp; signed auto-updates</small>
            </div>
            <a class="vc-btn vc-btn-sm vc-btn-lagoon" href="#releases">What's new</a>
          </div>
        </div>
      </div>

      <!-- Live Status Bar -->
      <div class="vc-stats-strip">
        <div class="vc-stat-tile">
          <div class="vc-stat-k">Current Version</div>
          <div class="vc-stat-v vc-text-sunset"><?= vc_e($latest['tag'] ?? ('v' . $version)) ?></div>
          <div class="vc-stat-sub">Released <?= vc_e(vc_format_date($latest['published_at'] ?? null)) ?></div>
        </div>
        <div class="vc-stat-tile">
          <div class="vc-stat-k">GitHub Releases</div>
          <div class="vc-stat-v"><?= (int)($gh['release_count'] ?? 1) ?> Builds</div>
          <div class="vc-stat-sub"><?= number_format((int)($gh['total_downloads'] ?? 0)) ?> total downloads</div>
        </div>
        <div class="vc-stat-tile">
          <div class="vc-stat-k">Discord Server</div>
          <div class="vc-stat-v" style="color:#a7b2ff;"><?= (int)($discord['members'] ?? 0) ?> Members</div>
          <div class="vc-stat-sub"><span class="vc-dot" style="display:inline-block;margin-right:6px;vertical-align:middle;"></span><span id="vc-live-discord-online"><?= (int)($discord['online'] ?? 0) ?> online right now</span></div>
        </div>
        <div class="vc-stat-tile">
          <div class="vc-stat-k">GarlicSaves · Live</div>
          <div class="vc-stat-v vc-stat-v-fit" style="<?= $garlicUi['color'] !== '' ? 'color:' . vc_e($garlicUi['color']) . ';' : '' ?>" id="vc-live-garlic"><?= vc_e($garlicUi['headline']) ?></div>
          <div class="vc-stat-sub" id="vc-live-garlic-sub"><?= vc_e($garlicUi['sub']) ?></div>
        </div>
        <div class="vc-stat-tile">
          <div class="vc-stat-k">Security &amp; Trust</div>
          <div class="vc-stat-v vc-text-lagoon">VirusTotal</div>
          <div class="vc-stat-sub"><a href="<?= vc_e($vtSealUrl) ?>" <?= $vtSetupRow ? 'target="_blank" rel="noopener noreferrer"' : '' ?> style="color:var(--green);font-weight:700;">Clean (0/67)</a> &middot; Ed25519 signed</div>
        </div>
      </div>
    </div>
  </section>

  <!-- ==================== PLATFORM & GUIDE HUB (SEO INTERNAL LINKS) ==================== -->
  <section class="vc-steps-band">
    <div class="vc-wrap">
      <div class="vc-guide-grid vc-reveal">
        <a class="vc-guide-card" href="/gta-6-save-editor">
          <div>
            <span class="vc-pill pink">Complete Feature Guide</span>
            <h3>GTA VI Save Editor</h3>
            <p>Full breakdown of money, BuckMe, 330+ vehicles with Jason/Lucia ownership, NPC Swap, Body Sliders, NPC chains &amp; eye colour, 28 WAiNK styles, and 100% completion.</p>
          </div>
          <span class="vc-guide-link">Explore GTA 6 features &rarr;</span>
        </a>

        <a class="vc-guide-card" href="/ps5-gta-6-save-editor">
          <div>
            <span class="vc-pill cyan">PlayStation 5</span>
            <h3>PS5 GTA 6 Save Editor</h3>
            <p>Step-by-step Wi-Fi Data Transfer guide, pairing once, Firewall ports 1004-1006, GarlicSaves Free/Priority queue tips, QR sign-in, and error fixes.</p>
          </div>
          <span class="vc-guide-link">Open PS5 guide &rarr;</span>
        </a>

        <a class="vc-guide-card" href="/xbox-gta-6-save-editor">
          <div>
            <span class="vc-pill green">Xbox Series &amp; PC</span>
            <h3>Xbox, VODKA, VIctory &amp; Whiplash</h3>
            <p>Edit Xbox Series X|S cloud saves through the Windows Xbox app, switch PS5/Xbox in one click, or open VODKA, VIctory &amp; Whiplash files.</p>
          </div>
          <span class="vc-guide-link">Open Xbox &amp; PC guide &rarr;</span>
        </a>

        <a class="vc-guide-card" href="/showcase">
          <div>
            <span class="vc-pill gold">Share Codes</span>
            <h3>Community Showcase</h3>
            <p>Browse and import Lucia &amp; Jason outfits (<code>VO-</code>), modded garage cars (<code>VV-</code>, with Shared/Jason/Lucia owner pick), and Creator profiles (<code>VC-</code>).</p>
          </div>
          <span class="vc-guide-link">Open Showcase &rarr;</span>
        </a>
      </div>
    </div>
  </section>

  <!-- ==================== 3-STEP WORKFLOW ==================== -->
  <section class="vc-section" style="padding-bottom:24px;">
    <div class="vc-wrap">
      <div class="vc-grid-3">
        <div class="vc-step-card vc-reveal">
          <div class="vc-step-num">1</div>
          <div>
            <h3>Grab your GTA 6 save</h3>
            <p>Pull your save straight off <a href="/ps5-gta-6-save-editor">PS5 over Wi-Fi</a>, sync from <a href="/xbox-gta-6-save-editor">Xbox Series Cloud</a>, or open a local VODKA / VIctory / Whiplash / decrypted save right inside the desktop app.</p>
          </div>
        </div>
        <div class="vc-step-card vc-reveal">
          <div class="vc-step-num">2</div>
          <div>
            <h3>Edit only what you want</h3>
            <p>Update cash, BuckMe accounts, garage cars (assigned to Shared, Jason, or Lucia), custom plates, NPC swaps, 3D body sliders, NPC chains &amp; eye colour, 28 WAiNK styles, weapons, and completion. Save a dated copy anytime.</p>
          </div>
        </div>
        <div class="vc-step-card vc-reveal">
          <div class="vc-step-num">3</div>
          <div>
            <h3>Send it back &amp; back up to Cloud</h3>
            <p>Vice Custom guards your saves with automatic pre-edit backups, dated Recent Saves, and <strong>Vice Custom Cloud</strong> — unlimited encrypted cloud backups with optional Google Authenticator 2FA — plus a live transfer pipeline back to PS5 or Xbox.</p>
          </div>
        </div>
      </div>
    </div>
  </section>

  <!-- ==================== INSIDE THE APP ==================== -->
  <section class="vc-section" id="features">
    <div class="vc-wrap">
      <div class="vc-sec-head vc-reveal">
        <div class="vc-kicker">Inside the app</div>
        <h2>A GTA 6 save editor that feels good to use.</h2>
        <p>Real screenshots from Vice Custom v<?= vc_e($version) ?>. Click through the tabs below or tap any screenshot to zoom in.</p>
      </div>

      <div class="vc-showcase-tabs vc-reveal" role="tablist">
        <button class="vc-tab-btn is-active" type="button" data-showcase-tab
          data-img="/assets/screens/garage-studio.png?v=1167"
          data-badge="3D Garage &amp; Car Studio"
          data-title="Live 3D car showroom, Jason / Lucia Ownership, Bulletproof Armour &amp; Police Spec"
          data-desc="Spin any garage car in 3D, assign ownership to Shared, Jason, or Lucia on any newly made, replaced, imported, or parked car, stack bulletproof glass/tyres/armour, add police-look vehicles on Police Spec, test rim sizes (28-40), and customize plates and radio."
          data-bullets="Choose Shared, Jason, or Lucia owner across 3D Studio, Add, Replace, Police, Standouts, Special &amp; VV- imports|3D preview for 330+ vehicles &amp; 57 police/emergency looks (with optional on-disk 3D model cache for instant repeat loads)|PS5-tested Bulletproof Vehicles (stackable 5-part armour), Wheel Stance &amp; Experimental Rim Sizing 28-40|Per-car Fuel slider, Condition repair/clean toggles, 25 Leonida Radio stations &amp; custom Leonida license plates">
          3D Car Studio
        </button>
        <button class="vc-tab-btn" type="button" data-showcase-tab
          data-img="/assets/screens/npc-swap.png?v=1167"
          data-badge="1,300+ NPC Swap, Chains &amp; Eye Colour"
          data-title="Swap Lucia (513 looks) &amp; Jason (792 looks), plus NPC Chains &amp; Eye Colour"
          data-desc="Swap Lucia and Jason into PS5/Xbox-proven characters (Mandy, Vicki, Valentina, Sexyy Red, Nicole, Niko Bellic, Mud Park Party Trailer Girl) or 1,000+ Leonida residents — plus Experimental curated NPC chains &amp; clothes and Eye Colour swaps with render-cache drawing data."
          data-bullets="513 female looks for Lucia &amp; 792 male looks for Jason with ethnicity filters and instant search|Curated NPC Chains &amp; Clothes (Experimental): 11 iconic NPC pieces (Chrome Hearts pants, Roxy/Bae-Luxe/Boobie Ike/Sexyy Red/S4S chains, Kodak bracelet, Police badge) written with render-cache data|Eye Colour Changer (Experimental): Lucia's PS5-confirmed Blue eye kit + Lucia &amp; Jason revert kits in Barber &amp; Salon|Mix Face, Hair, Skin Tone, Face Complexion &amp; Wear-It-Now clothes, with 1-click Restore anytime">
          NPC Swap &amp; Looks
        </button>
        <button class="vc-tab-btn" type="button" data-showcase-tab
          data-img="/assets/screens/body-sliders.png?v=1167"
          data-badge="Live 3D Body Sliders (Tested on PS5)"
          data-title="35 named body-shape sliders with interactive 3D mannequin preview"
          data-desc="Dial chest, belly, hips, butt, waist, arms, legs, back, and neck controls with real-time 3D visual feedback, camera angle presets (Front, Side, Back, Face, Full Body), and automatic worn/render-cache synchronization."
          data-bullets="35 named GTA VI body-shape controls organized by body region (Tested on PS5)|Live interactive 3D mannequin preview with camera presets and Before/After comparison|Works standalone on Lucia/Jason or layered cleanly on top of any NPC Swap look|Reconciles stale shape-control entries in both the worn record and render cache automatically">
          3D Body Sliders
        </button>
        <button class="vc-tab-btn" type="button" data-showcase-tab
          data-img="/assets/screens/teleport-map.png?v=1167"
          data-badge="Interactive Leonida Teleport Map"
          data-title="1,764 searchable POIs, 114 landmarks &amp; Skyfall / HALO Jump drops"
          data-desc="Drop a pin anywhere across Leonida, search 1,764 collectibles, stunts, shops, and hidden spots, pick from 114 verified named landmarks, or launch into a Skyfall (+1,000 m) or HALO Jump (2,500 m ceiling)."
          data-bullets="Interactive Leonida map showing your current area, live X/Y/Z coordinates, and destination pin|1,764 searchable places on the map plus 114 one-click verified named landmarks|Street level, Lowest level, and Upper floor/roof elevation presets|One-click Skyfall (+1,000 m), HALO Jump (2,500 m), and Map Waypoint teleport">
          Teleport Map
        </button>
        <button class="vc-tab-btn" type="button" data-showcase-tab
          data-img="/assets/screens/hex-editor.png?v=2016"
          data-badge="ImHex-Style GTA VI Hex Editor"
          data-title="Inspect &amp; edit raw JSAV bytes, Data Inspector, Pattern Data &amp; Entropy Graph"
          data-desc="Built-in reverse-engineering workspace for decrypted GTA VI saves. Browse color-coded JSAV sections, inspect Little/Big Endian integers, floats, JOAAT hashes, and RGBA8 colors inline, search wildcard hex patterns, and jump directly on the Shannon Entropy graph — protected by an expert-only safety gate and automatic pre-edit backups."
          data-bullets="Expert-only safety gate defaults to Read-Only, creates automatic .bak backups, and validates JSAV + JSON integrity before saving|Live Little/Big Endian Data Inspector (u8–u64, i8–i64, f32/f64, JOAAT hash, RGBA8 color swatch) with inline editing|Clickable JSAV Regions sidebar &amp; Pattern Data GTA VI structure table plus interactive Shannon Entropy canvas graph|Wildcard hex pattern search (e.g. 4A 53 ?? 56), UTF-8 text search, Undo/Redo, and 1-click Export Raw">
          Hex Editor
        </button>
        <button class="vc-tab-btn" type="button" data-showcase-tab
          data-img="/assets/screens/garage-fleet.png?v=1167"
          data-badge="Car Quick Actions &amp; 25 Radio Stations"
          data-title="Repair every car, Full fuel, Clean cars, Bigger trunk &amp; Fleet Radio"
          data-desc="Fix your whole garage in one shot. Repair active damage and dollar repair bills, top off fuel tanks, wash away dirt, safely upgrade eligible cars to 10-slot trunks, or tune every car to your favorite GTA 6 radio station."
          data-bullets="Repair every car (active damage tags + RepairCosts cleared across all vehicles)|Full fuel (100%) and Clean cars (0% dirt) on active street records|Bigger trunk safely upgrades eligible native-trunk cars to 10 slots (skips bikes)|All 19 featured Leonida stations (V-Rock, Emotion 98.3, Flash FM, Media Player) + 7 bonus stations">
          Fleet &amp; Radio
        </button>
        <button class="vc-tab-btn" type="button" data-showcase-tab
          data-img="/assets/screens/trunk-editor.png?v=1167"
          data-badge="Car Trunk Editor"
          data-title="Resize trunks (0-10 slots) and fill one or many cars at once"
          data-desc="Expand any eligible car up to a 10-slot trunk, pack stash bags with Cocaine, Crystal, Weed, Lean, or Marked Bills up to x99 per stack, or use the built-in bulk trunk filler to load multiple cars at once with live slot checks and one-click undo."
          data-bullets="Fill many trunks at once across all cars or just the ones you pick, with one-click Undo|Native per-model trunk size badges so you know what each car comes with|1-click Cocaine x99 ($118.8k/bag), Marked Bills T5, and custom dollar target fillers|Crash-safe checks stop bad stacks and protect 0-trunk motorcycles">
          Trunk Editor
        </button>
        <button class="vc-tab-btn" type="button" data-showcase-tab
          data-img="/assets/screens/guns-consumables.png?v=1167"
          data-badge="Guns, Ammo &amp; Pocket Consumables"
          data-title="Official GTA VI in-game consumables (0 to max) &amp; PS5-verified caps"
          data-desc="Dial exact quantities from 0 to pouch max or hit Max for Lucia and Jason: Zombix (0-5), Adrenaline (0-3), Cigarettes (0-40), Macizo Cigar (0-3), Driip Vape (0-3), Coke Baggie (0-5), Joint (0-3), and Vitality &amp; Pure Manifesticks (0-10), plus Flare Gun ammo (6)."
          data-bullets="Uses exact GTA VI in-game names and PS5-verified pouch limits (Manifesticks up to 10)|Set any amount from 0 to max (0 cleanly drops the pocket row) or Fill all in 1 click|Unified Guns, Ammo &amp; Consumables studio shows wheel, armory, and trunk weapons|Optional Experimental drawer for Trauma Kit, First Aid Kit, Energy Bar, and Pet items">
          Consumables
        </button>
        <button class="vc-tab-btn" type="button" data-showcase-tab
          data-img="/assets/screens/world-map-regions.png?v=1167"
          data-badge="30 Leonida Map Regions + 44 Shops"
          data-title="Reveal individual Leonida map regions &amp; shop markers"
          data-desc="Clear the fog over the whole state of Leonida, leave Southwind covered for The Goodtime State trophy, or pick any of the 30 individual regions (from Abismo Key to Vice City International Airport) alongside all 44 shop and place types."
          data-bullets="All 30 main Leonida regions toggleable one by one (plus a Show all 52 toggle)|Removes region fog cells and marks Region visited stats explored in one save|Dedicated Unlock all map except Southwind mode for trophy hunters|44 shop and place map discovery toggles (Ammu-Nation, bars, salons, pawn shops, and more)">
          30 Map Regions
        </button>
        <button class="vc-tab-btn" type="button" data-showcase-tab
          data-img="/assets/screens/editor-money.png?v=1167"
          data-badge="Money &amp; BuckMe"
          data-title="BuckMe Checking, Family Savings, Bed Stash &amp; Pending Deposits"
          data-desc="See your total net worth at a glance, edit BuckMe Checking and Family Savings, raise BuckMe tier limits early, top up pocket cash and the safehouse bed stash ($20,000 without touching mailbox payouts), and inspect every queued BuckMe pending deposit one by one."
          data-bullets="Respects BuckMe tier limits so edited cash stays 100% spendable in shops|Inspect every queued BuckMe pending deposit by payer, character, and dollar amount|Pick from 13 BuckMe payout senders (Anonymous, Yasmani, Tyrone, Moses, and more)|Safehouse Bed Stash only edits Jason's stash box, leaving mailbox cash untouched">
          Money &amp; BuckMe
        </button>
        <button class="vc-tab-btn" type="button" data-showcase-tab
          data-img="/assets/screens/studio-editor.png?v=1167"
          data-badge="Save Studio &amp; 12 Languages"
          data-title="12 fluent languages, all 80 challenge goals, Dark Themes &amp; PS5 / Xbox switcher"
          data-desc="Use Vice Custom in English or 12 other fluent languages, switch between PS5, PS5 JB, and Xbox from the top bar, check off any of the 80 story challenges with full names and goals, or scan the built-in QR code to edit from your phone on home Wi-Fi."
          data-bullets="Full fluent translations across 12 languages (Spanish, French, German, Portuguese, Japanese, Arabic &amp; more)|All 80 challenge names and goals listed cleanly so you can pick them one by one|1-click PS5, PS5 JB &amp; Xbox switcher plus Dark Colour Themes right in the header|Built-in Community Showcase for VO- outfits &amp; VV- vehicle codes plus local QR phone access">
          Save Studio
        </button>
        <button class="vc-tab-btn" type="button" data-showcase-tab
          data-img="/assets/screens/magazine-styles.png?v=1167"
          data-badge="28 WAiNK Magazine Styles"
          data-title="Special Beards, Hairstyles &amp; Makeup Unlocks"
          data-desc="Unlock all 28 WAiNK magazine-scan styles directly in your save's barber and salon unlock lists (Jason's 6 beards including the Cowboy Horseshoe Mustache, Jason's 7 hairstyles, Lucia's 7 hairstyles, and Lucia's 8 makeup styles)."
          data-bullets="Works across PS5, Xbox Series X|S, VODKA, VIctory, and Whiplash saves|Pick individual styles or unlock all 28 in one click|Writes directly to GTA 6's native barber &amp; salon unlock arrays|Reversible anytime with automatic backup copies">
          WAiNK Styles
        </button>
        <button class="vc-tab-btn" type="button" data-showcase-tab
          data-img="/assets/screens/console-connect.png?v=1167"
          data-badge="PS5, Xbox &amp; PC"
          data-title="Live segmented PS5 pipeline, offline QR sign-in, multi-NIC LAN &amp; Xbox / VODKA"
          data-desc="Pair your PS5 once (auto-skipping virtual and link-local NICs), scan GarlicSaves Free sign-in via built-in local SVG QR code, watch the live segmented GarlicSaves → Backup / Your PS5 rail with late transfer-keys detection, or switch to Xbox Series X|S, VODKA, VIctory, and Whiplash."
          data-bullets="1-click Windows Firewall setup, smart multi-NIC LAN pairing &amp; offline SVG QR code for GarlicSaves sign-in|Live segmented transfer pipeline with tab-title progress, desktop alerts &amp; late transfer-keys detection|GarlicSaves Free default with live queue telemetry, optional 1-click Priority key &amp; local worker / backup failover|Switch freely between PS5 Data Transfer, Xbox Cloud, VODKA, VIctory, and Whiplash anytime">
          PS5 &amp; Xbox
        </button>
        <button class="vc-tab-btn" type="button" data-showcase-tab
          data-img="/assets/screens/cloud-vault.png?v=2030"
          data-badge="Vice Custom Unlimited Cloud"
          data-title="Unlimited encrypted Cloud Vault, Google Authenticator 2FA &amp; Lost Key Recovery"
          data-desc="Back up unlimited PS5, Xbox, and PC saves to your private Vice Custom Cloud vault with zero account needed — secured by your Personal Vault Key and optional Google Authenticator (2FA) with automatic 6-digit lost Vault Key recovery. Plus automatic pre-edit backups and dated Recent Saves on your PC."
          data-bullets="Unlimited free encrypted cloud save backups on vicecustom.net — no email, login, or account required|Personal Vault Key (VC-XXXX-XXXX-XXXX-XXXX) with 1-click .txt backup/import and Ed25519-signed sessions|Optional Google Authenticator (2FA) locks restores &amp; deletes and recovers your Vault Key automatically if lost|1-click Send to Cloud from Recent Saves, instant Restore back into Recent Saves, plus separated Pre-edit Backups &amp; Edited tabs">
          Vice Custom Cloud
        </button>
        <button class="vc-tab-btn" type="button" data-showcase-tab
          data-img="/assets/screens/cloud-upload.png?v=2030"
          data-badge="1-Click Cloud Upload"
          data-title="Upload any PS5, Xbox, or PC save file or send straight from Recent Saves"
          data-desc="Pick any sdimg_*, SARC*, memory.dat, or .zip save from your computer (up to 128 MB per backup, unlimited total backups) or send any Recent Save or PS5 story download straight to your encrypted Vice Custom Cloud vault in one click."
          data-bullets="Supports sdimg_*, SARCxxxx, memory.dat, and .zip backups up to 128 MB per save|1-click Send to Cloud directly from Recent Saves (Edited in app, Sent to PS5, or Pre-edit backups)|1-click Back up to Cloud for encrypted local PS5 story downloads|Unlimited backups stored under your Personal Vault Key">
          Cloud Upload
        </button>
        <button class="vc-tab-btn" type="button" data-showcase-tab
          data-img="/assets/screens/cloud-2fa.png?v=2030"
          data-badge="Vault Key &amp; Google Authenticator (2FA)"
          data-title="Personal Vault Key + QR Setup for Google Authenticator, Authy &amp; Apple Passwords"
          data-desc="Copy or download your Personal Vault Key as a .txt backup file, switch vaults anytime, and scan a live QR code in Google Authenticator, Authy, or Apple Passwords to protect restores &amp; deletes — and recover your Vault Key automatically if you ever lose it."
          data-bullets="Copy Key, Save Key (.txt), Use Another Key (with .txt import), and Recover Lost Key in one place|Standard RFC 6238 TOTP QR code works with Google Authenticator, Authy, 1Password, and Apple Passwords|Full Vault Key embedded in the Authenticator label for quick reference on your phone|Lost your Vault Key on a new PC? Enter your 6-digit Authenticator code to recover it automatically">
          Cloud 2FA &amp; Recovery
        </button>
        <button class="vc-tab-btn" type="button" data-showcase-tab
          data-img="/assets/screens/cloud-recover.png?v=2030"
          data-badge="Lost Vault Key Recovery"
          data-title="Recover your lost Vault Key in seconds using Google Authenticator"
          data-desc="Got a new PC and forgot your Vault Key? If Google Authenticator (2FA) was enabled on your vault, just enter your current 6-digit code in the inline recovery dialog and Vice Custom Cloud automatically locates and restores your Vault Key."
          data-bullets="AES-256-GCM encrypted server-side Vault Key recovery unlocked only by your live 6-digit TOTP code|Rate-limited per hardware ID &amp; IP to prevent brute-force guesses|Optional Vault Key prefix hint if needed, with instant automatic switch back into your Cloud Saves|Sleek dark-glass inline dialogs throughout Vice Custom Cloud (zero browser popups)">
          Recover Key
        </button>
        <button class="vc-tab-btn" type="button" data-showcase-tab
          data-img="/assets/screens/streamer-mode.png?v=1167"
          data-badge="Streamer Mode (Desktop App)"
          data-title="Safe for live streams and screenshots"
          data-desc="Flip on Streamer Mode from the top bar to blur undressed 3D character previews and swimwear/underwear thumbnails while masking PS5/Xbox LAN IPs, console names, PSN Account IDs, XUIDs, and local paths."
          data-bullets="Blurs undressed 3D models and swimwear/underwear thumbnails automatically|Masks PS5 &amp; Xbox IP addresses across the UI and Show details logs|Hides PSN Account IDs, Xbox Gamertags/XUIDs, and GarlicSaves usernames|One-click toggle right in the top bar">
          Streamer Mode
        </button>
      </div>

      <div class="vc-showcase-frame vc-reveal">
        <div class="vc-showcase-media">
          <img id="vc-showcase-img" src="/assets/screens/garage-studio.png?v=1167" alt="Vice Custom GTA 6 Save Editor 3D Garage and Car Studio screen">
          <span class="vc-zoom-hint">Click to zoom</span>
        </div>
        <div class="vc-showcase-info">
          <div>
            <span id="vc-showcase-badge" class="vc-pill pink" style="margin-bottom:14px;">3D Garage &amp; Car Studio</span>
            <h3 id="vc-showcase-title" style="font-family:'Archivo',sans-serif;font-size:1.5rem;margin:0 0 12px;">Live 3D car showroom, Jason / Lucia Ownership, Bulletproof Armour &amp; Police Spec</h3>
            <p id="vc-showcase-desc" class="vc-muted" style="margin:0;">Spin any garage car in 3D, assign ownership to Shared, Jason, or Lucia on any newly made, replaced, imported, or parked car, stack bulletproof glass/tyres/armour, add police-look vehicles on Police Spec, test rim sizes (28-40), and customize plates and radio.</p>
            <ul id="vc-showcase-bullets" class="vc-check-list">
              <li>Choose Shared, Jason, or Lucia owner across 3D Studio, Add, Replace, Police, Standouts, Special &amp; VV- imports</li>
              <li>3D preview for 330+ vehicles &amp; 57 police/emergency looks (with optional on-disk 3D model cache for instant repeat loads)</li>
              <li>PS5-tested Bulletproof Vehicles (stackable 5-part armour), Wheel Stance &amp; Experimental Rim Sizing 28-40</li>
              <li>Per-car Fuel slider, Condition repair/clean toggles, 25 Leonida Radio stations &amp; custom Leonida license plates</li>
            </ul>
          </div>
          <div style="display:flex;flex-wrap:wrap;gap:10px;padding-top:10px;">
            <a class="vc-btn vc-btn-lagoon" href="/gta-6-save-editor">Explore full feature guide &rarr;</a>
          </div>
        </div>
      </div>
    </div>
  </section>

  <!-- ==================== WHY DESKTOP APP SPOTLIGHT ==================== -->
  <section class="vc-section vc-sec-keys">
    <div class="vc-wrap">
      <div class="vc-grid-2" style="align-items:center;">
        <div class="vc-reveal">
          <div class="vc-kicker pink">Built for Real Console Saves</div>
          <h2 style="font-family:'Archivo',sans-serif;font-size:clamp(1.85rem,3.4vw,2.7rem);line-height:1.08;margin:0 0 16px;">
            Runs right on your computer so your saves stay intact.
          </h2>
          <p class="vc-muted" style="font-size:1rem;margin:0 0 20px;">
            Real GTA 6 saves on PS5, Xbox Series X|S, VODKA, VIctory, and Whiplash use encrypted binary containers (not raw JSON files). Editing through the Vice Custom desktop program keeps every byte, header checksum, and encryption wrapper valid while talking directly to your console over your home network.
          </p>
          <div class="vc-grid-2" style="gap:14px;margin-bottom:24px;">
            <div class="vc-card" style="padding:18px;">
              <h3 style="font-size:1.02rem;">Proper ASAV &amp; JSAV handling</h3>
              <p style="font-size:0.87rem;">Handles PS5 Wi-Fi decrypt/re-encrypt, Xbox Series Cloud sync, VODKA, VIctory ZIPs, and Whiplash saves in their native format so your console loads every edit cleanly.</p>
            </div>
            <div class="vc-card" style="padding:18px;">
              <h3 style="font-size:1.02rem;">Unlimited Vice Custom Cloud Vault</h3>
              <p style="font-size:0.87rem;">Keep local pre-edit backups on your PC — or send unlimited saves to <strong>Vice Custom Cloud</strong> (zero account needed, Personal Vault Key + Google Authenticator 2FA &amp; lost key recovery) to restore on any PC anytime.</p>
            </div>
          </div>
        </div>

        <div class="vc-card glow-cyan vc-reveal" style="padding:28px;">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:18px;flex-wrap:wrap;">
            <span class="vc-pill cyan">Windows · macOS · Linux</span>
            <span class="vc-pill green">Auto-Backups On</span>
          </div>
          <div style="display:grid;gap:14px;">
            <div style="display:flex;align-items:center;justify-content:space-between;padding:14px 16px;border-radius:14px;background:rgba(5,8,20,0.74);border:1px solid rgba(255,255,255,0.08);">
              <div style="display:flex;align-items:center;gap:12px;">
                <img src="/assets/art/lucia-avatar-256.webp" alt="Lucia GTA 6 save money" width="42" height="42" style="border-radius:12px;">
                <div>
                  <strong style="display:block;">Lucia &middot; BuckMe Black</strong>
                  <small class="vc-muted">Cash, Checking &amp; Savings kept in sync</small>
                </div>
              </div>
              <strong class="vc-text-lagoon" style="font-family:'Archivo',sans-serif;font-size:1.15rem;">$2,000,000</strong>
            </div>

            <div style="display:flex;align-items:center;justify-content:space-between;padding:14px 16px;border-radius:14px;background:rgba(5,8,20,0.74);border:1px solid rgba(255,255,255,0.08);">
              <div style="display:flex;align-items:center;gap:12px;">
                <img src="/assets/art/jason-avatar-256.webp" alt="Jason GTA 6 magazine styles and custom plates" width="42" height="42" style="border-radius:12px;">
                <div>
                  <strong style="display:block;">WAiNK Magazine Styles &amp; Plates</strong>
                  <small class="vc-muted">28 beard/hair/makeup unlocks + dated Recent Saves</small>
                </div>
              </div>
              <span class="vc-plate-preview" style="min-width:118px;font-size:0.9rem;padding:4px 10px;">VIC E06</span>
            </div>

            <div style="padding:14px 16px;border-radius:14px;background:rgba(255,46,147,0.09);border:1px solid var(--border-pink);font-size:0.87rem;color:#ffe2f0;">
              <strong>Direct PS5 Wi-Fi &amp; Xbox Cloud Transfers:</strong> Follow our <a href="/ps5-gta-6-save-editor" style="color:#fff;text-decoration:underline;">PS5 Transfer Guide</a> or <a href="/xbox-gta-6-save-editor" style="color:#fff;text-decoration:underline;">Xbox &amp; PC Guide</a> to get started in minutes.
            </div>
          </div>
        </div>
      </div>
    </div>
  </section>

  <!-- ==================== COMMUNITY SHOWCASE CALLOUT ==================== -->
  <section class="vc-section vc-section-alt">
    <div class="vc-wrap">
      <div class="vc-card glow-pink" style="padding:32px;">
        <div class="vc-grid-2" style="align-items:center;">
          <div>
            <div class="vc-kicker pink">Community Showcase &amp; Custom Studios</div>
            <h2 style="font-family:'Archivo',sans-serif;font-size:clamp(1.7rem,3.2vw,2.5rem);line-height:1.08;margin:0 0 12px;">
              Share Characters, Avatars, Outfits &amp; Modded Cars
            </h2>
            <p class="vc-muted" style="margin:0 0 18px;font-size:0.98rem;">
              Capture your build inside our streamed <strong>Mod Shop &amp; Boutique Studios</strong> (or upload a PS5/Xbox photo) and publish custom <strong>Characters &amp; Avatars</strong> (<code>VA-</code>), <strong>Lucia &amp; Jason outfits</strong> (<code>VO-</code>), and <strong>modded vehicles</strong> (<code>VV-</code>) with your permanent Creator Code (<code>VC-</code>).
            </p>
            <div style="display:flex;flex-wrap:wrap;gap:10px;">
              <a class="vc-btn vc-btn-sunset" href="/showcase">Open Community Showcase</a>
              <a class="vc-btn vc-btn-glass" href="/showcase?kind=avatar">Browse Avatars</a>
            </div>
          </div>
          <div style="display:grid;gap:12px;">
            <form class="vc-sc-lookup-form" action="/showcase" method="get">
              <input type="text" name="lookup" placeholder="Enter VO-..., VA-..., VV-..., or Creator VC-... code" autocomplete="off">
              <button type="submit" class="vc-btn vc-btn-lagoon">Look Up</button>
            </form>
            <div class="vc-grid-4" style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;">
              <div class="vc-stat-tile" style="padding:12px;">
                <div class="vc-stat-k">Avatars</div>
                <div class="vc-stat-v"><?= number_format((int)($scStats['total_avatars'] ?? 0)) ?></div>
              </div>
              <div class="vc-stat-tile" style="padding:12px;">
                <div class="vc-stat-k">Outfits</div>
                <div class="vc-stat-v"><?= number_format((int)($scStats['total_outfits'] ?? 0)) ?></div>
              </div>
              <div class="vc-stat-tile" style="padding:12px;">
                <div class="vc-stat-k">Modded Cars</div>
                <div class="vc-stat-v"><?= number_format((int)($scStats['total_vehicles'] ?? 0)) ?></div>
              </div>
              <div class="vc-stat-tile" style="padding:12px;">
                <div class="vc-stat-k">Creators</div>
                <div class="vc-stat-v"><?= number_format((int)($scStats['active_creators'] ?? 0)) ?></div>
              </div>
            </div>
          </div>
        </div>
        <?php
          $scFeatured = function_exists('vc_explorer_featured_previews') ? vc_explorer_featured_previews() : ['chars' => [], 'vehicles' => []];
          $scLive = [];
          try {
              $scBrowse = vc_showcase_browse(['limit' => 4, 'sort' => 'trending']);
              $scLive = is_array($scBrowse['items'] ?? null) ? $scBrowse['items'] : [];
          } catch (Throwable $e) {
              $scLive = [];
          }
          $shownLive = 0;
        ?>
        <div class="vc-home-sc-strip">
          <?php foreach ($scLive as $liveIt): ?>
            <?php
              if ($shownLive >= 4) break;
              $lKind = (string)($liveIt['kind'] ?? 'outfit');
              $lIsCar = $lKind === 'vehicle';
              $lIsAv = $lKind === 'avatar';
              $lCreated = !empty($liveIt['created_at']) ? strtotime((string)$liveIt['created_at'] . ' UTC') : 0;
              $lMeta = is_array($liveIt['meta'] ?? null) ? $liveIt['meta'] : [];
              $lLegacy = (($liveIt['thumb_source'] ?? '') === 'upload') && empty($lMeta['studio_scene']) && $lCreated > 0 && $lCreated < strtotime('2026-12-20 05:00:00 UTC');
              $lMedia = vc_showcase_resolve_media($liveIt);
              $liveThumb = $lLegacy
                ? ($lIsCar ? (string)($lMedia['vehicle_url'] ?? '') : (string)($lMedia['garments'][0]['url'] ?? $lMedia['portrait_url'] ?? ''))
                : (string)($liveIt['thumb_url'] ?? '');
              if ($liveThumb === '') continue;
              $shownLive++;
              $lPlate = trim((string)($lMeta['plate'] ?? ''));
              $lBadge = $lIsCar ? 'Modded Car' : ($lIsAv ? 'Character / Avatar' : 'Custom Outfit');
              $lBg = $lLegacy ? ($lIsCar ? '/studio/scenes/garage_vice_neon.webp?v=2' : '/studio/scenes/boutique_luxury.webp') : '';
            ?>
            <a class="vc-sc-preview-card <?= $lIsCar ? 'is-car' : 'is-' . vc_e((string)($liveIt['character'] ?: 'lucia')) ?>" href="/code/<?= rawurlencode((string)$liveIt['share_code']) ?>">
              <div class="vc-sc-stage <?= $lIsCar ? 'is-car' : 'is-outfit' ?><?= $lBg !== '' ? ' has-studio-bg' : '' ?>"<?= $lBg !== '' ? ' style="background-image:url(\'' . vc_e($lBg) . '\');background-size:cover;background-position:center;background-repeat:no-repeat;"' : '' ?>>
                <div class="vc-sc-stage-glow" aria-hidden="true"></div>
                <?php if ($lIsCar && $lLegacy): ?>
                  <div class="vc-sc-car-stack">
                    <img src="<?= vc_e($liveThumb) ?>" alt="" class="vc-sc-car-shadow is-wide" referrerpolicy="no-referrer" loading="lazy" decoding="async" aria-hidden="true">
                    <img src="<?= vc_e($liveThumb) ?>" alt="" class="vc-sc-car-shadow is-ao" referrerpolicy="no-referrer" loading="lazy" decoding="async" aria-hidden="true">
                    <img src="<?= vc_e($liveThumb) ?>" alt="<?= vc_e((string)$liveIt['title']) ?>" class="vc-sc-car-img" referrerpolicy="no-referrer" loading="lazy" decoding="async">
                  </div>
                <?php else: ?>
                  <img src="<?= vc_e($liveThumb) ?>" alt="<?= vc_e((string)$liveIt['title']) ?>" class="<?= (!$lLegacy && ($liveIt['thumb_source'] ?? '') === 'upload') ? 'vc-sc-upload-img' : 'vc-sc-car-img' ?>" referrerpolicy="no-referrer" loading="lazy" decoding="async" style="width:100%;height:100%;object-fit:<?= (!$lLegacy && ($liveIt['thumb_source'] ?? '') === 'upload') ? 'cover' : 'contain' ?>;background:transparent;">
                <?php endif; ?>
                <?php if ($lPlate !== ''): ?>
                  <span class="vc-sc-plate-float"><?= vc_e($lPlate) ?></span>
                <?php endif; ?>
              </div>
              <div class="vc-sc-preview-foot">
                <strong><?= vc_e((string)$liveIt['title']) ?></strong>
                <span class="vc-muted"><?= vc_e($lBadge) ?> &middot; <code><?= vc_e((string)$liveIt['share_code']) ?></code></span>
              </div>
            </a>
          <?php endforeach; ?>

          <?php if ($shownLive < 4): ?>
            <?php foreach (['lucia', 'jason'] as $who): ?>
              <?php if ($shownLive >= 4) break; $ch = $scFeatured['chars'][$who] ?? null; if (!$ch) continue; $shownLive++; ?>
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
                        <img src="<?= vc_e((string)$cu) ?>" alt="<?= vc_e($ch['name']) ?> GTA 6 clothing" referrerpolicy="no-referrer" loading="lazy" decoding="async">
                      </div>
                    <?php endforeach; ?>
                  </div>
                </div>
                <div class="vc-sc-preview-foot">
                  <strong><?= vc_e($ch['name']) ?> Outfits &amp; Avatars</strong>
                  <span class="vc-muted">Browse <code>VO-</code> &amp; <code>VA-</code> codes</span>
                </div>
              </a>
            <?php endforeach; ?>

            <?php if ($shownLive < 4): ?>
              <?php $shownLive++; ?>
              <a class="vc-sc-preview-card is-lucia" href="/showcase?kind=avatar">
                <div class="vc-sc-stage is-outfit" style="background:url('/studio/scenes/thumbs/boutique_luxury.webp') center/cover no-repeat;">
                  <div class="vc-sc-stage-glow" aria-hidden="true"></div>
                  <span class="vc-sc-char-chip is-float"><span>Boutique Studio</span></span>
                </div>
                <div class="vc-sc-preview-foot">
                  <strong>Custom Characters &amp; Avatars</strong>
                  <span class="vc-muted">NPC Swap + Body Sliders &middot; <code>VA-</code></span>
                </div>
              </a>
            <?php endif; ?>

            <?php foreach (array_slice($scFeatured['vehicles'] ?? [], 0, max(0, 4 - $shownLive)) as $fv): ?>
              <?php $shownLive++; ?>
              <a class="vc-sc-preview-card is-car" href="/showcase?kind=vehicle">
                <div class="vc-sc-stage is-car has-studio-bg" style="background:url('/studio/scenes/garage_vice_neon.webp?v=2') center/cover no-repeat;">
                  <div class="vc-sc-stage-glow" aria-hidden="true"></div>
                  <div class="vc-sc-car-stack">
                    <img src="<?= vc_e((string)$fv['url']) ?>" alt="" class="vc-sc-car-shadow is-wide" referrerpolicy="no-referrer" loading="lazy" decoding="async" aria-hidden="true">
                    <img src="<?= vc_e((string)$fv['url']) ?>" alt="" class="vc-sc-car-shadow is-ao" referrerpolicy="no-referrer" loading="lazy" decoding="async" aria-hidden="true">
                    <img src="<?= vc_e((string)$fv['url']) ?>" alt="<?= vc_e((string)$fv['label']) ?> GTA 6 vehicle" class="vc-sc-car-img" referrerpolicy="no-referrer" loading="lazy" decoding="async">
                  </div>
                  <span class="vc-sc-plate-float">VIC  CUS</span>
                </div>
                <div class="vc-sc-preview-foot">
                  <strong><?= vc_e((string)$fv['label']) ?></strong>
                  <span class="vc-muted"><?= vc_e((string)$fv['class']) ?> &middot; <code>VV-</code> car builds</span>
                </div>
              </a>
            <?php endforeach; ?>
          <?php endif; ?>
        </div>
      </div>
    </div>
  </section>
  <!-- ==================== LIVE GITHUB RELEASES & CHANGELOG ==================== -->
  <section class="vc-section" id="releases">
    <div class="vc-wrap">
      <div class="vc-sec-head vc-reveal">
        <div class="vc-kicker">Straight from GitHub</div>
        <h2>GTA 6 Save Editor Downloads &amp; Update Log</h2>
        <p>Pulled live from <a href="<?= vc_e(VC_GITHUB_RELEASES_URL) ?>" target="_blank" rel="noopener noreferrer">NexusRisen/Vice-Custom</a> whenever a new release drops.</p>
      </div>

      <!-- Latest Release Card -->
      <div class="vc-release-hero vc-reveal">
        <div class="vc-release-top">
          <div style="display:flex;align-items:center;flex-wrap:wrap;gap:12px;">
            <span class="vc-ver-chip">Latest &middot; <?= vc_e($latest['tag'] ?? ('v' . $version)) ?></span>
            <h3 style="font-family:'Archivo',sans-serif;font-size:1.5rem;margin:0;"><?= vc_e($latest['name'] ?? ('Vice Custom ' . $version)) ?></h3>
          </div>
          <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
            <span class="vc-pill cyan">Posted <?= vc_e(vc_format_date($latest['published_at'] ?? null)) ?></span>
            <a class="vc-btn vc-btn-sm vc-btn-glass" href="<?= vc_e($latest['html_url'] ?? VC_GITHUB_RELEASES_URL) ?>" target="_blank" rel="noopener noreferrer">View on GitHub</a>
          </div>
        </div>

        <div class="vc-asset-grid">
          <a class="vc-asset-card primary" data-os-card="windows" href="<?= vc_e($installerUrl) ?>">
            <div>
              <span class="vc-pill gold" style="margin-bottom:8px;">Windows 10 &amp; 11</span>
              <strong style="display:block;font-size:1.04rem;">Windows Setup Installer</strong>
              <small class="vc-muted"><?= vc_e($installerName) ?></small>
            </div>
            <div style="display:flex;justify-content:space-between;align-items:center;font-size:0.84rem;color:#ffe6f2;">
              <span><?= vc_e($installerSize) ?></span>
              <strong>Download .EXE &rarr;</strong>
            </div>
          </a>

          <a class="vc-asset-card" data-os-card="windows-zip" href="<?= vc_e($portableUrl) ?>">
            <div>
              <span class="vc-pill cyan" style="margin-bottom:8px;">Windows Portable</span>
              <strong style="display:block;font-size:1.04rem;">Windows x64 ZIP</strong>
              <small class="vc-muted"><?= vc_e($portableName) ?></small>
            </div>
            <div style="display:flex;justify-content:space-between;align-items:center;font-size:0.84rem;color:var(--cyan);">
              <span><?= vc_e($portableSize) ?></span>
              <strong>Download .ZIP &rarr;</strong>
            </div>
          </a>

          <?php if (!empty($latest['macos']['url'])): ?>
          <a class="vc-asset-card" data-os-card="macos" href="<?= vc_e($macosUrl) ?>">
            <div>
              <span class="vc-pill pink" style="margin-bottom:8px;">macOS &middot; M1-M4 &amp; Intel</span>
              <strong style="display:block;font-size:1.04rem;">macOS Universal (Auto-Updates)</strong>
              <small class="vc-muted"><?= vc_e($macosName) ?></small>
            </div>
            <div style="display:flex;justify-content:space-between;align-items:center;font-size:0.84rem;color:#ff9dce;">
              <span><?= vc_e($macosSize) ?></span>
              <strong>Download .ZIP &rarr;</strong>
            </div>
          </a>
          <?php endif; ?>

          <?php if ($macosDmgUrl !== ''): ?>
          <a class="vc-asset-card" data-os-card="macos-dmg" href="<?= vc_e($macosDmgUrl) ?>">
            <div>
              <span class="vc-pill pink" style="margin-bottom:8px;">macOS &middot; Apple Silicon</span>
              <strong style="display:block;font-size:1.04rem;">macOS .app Installer (DMG)</strong>
              <small class="vc-muted"><?= vc_e($macosDmgName) ?></small>
            </div>
            <div style="display:flex;justify-content:space-between;align-items:center;font-size:0.84rem;color:#ff9dce;">
              <span><?= vc_e($macosDmgSize) ?></span>
              <strong>Download .DMG &rarr;</strong>
            </div>
          </a>
          <?php endif; ?>

          <?php if (!empty($latest['linux']['url'])): ?>
          <a class="vc-asset-card" data-os-card="linux" href="<?= vc_e($linuxUrl) ?>">
            <div>
              <span class="vc-pill green" style="margin-bottom:8px;">Linux x64 &middot; Steam Deck</span>
              <strong style="display:block;font-size:1.04rem;">Linux Universal Bundle (glibc 2.31+)</strong>
              <small class="vc-muted"><?= vc_e($linuxName) ?></small>
            </div>
            <div style="display:flex;justify-content:space-between;align-items:center;font-size:0.84rem;color:var(--green);">
              <span><?= vc_e($linuxSize) ?></span>
              <strong>Download .tar.gz &rarr;</strong>
            </div>
          </a>
          <?php endif; ?>

          <?php if (!empty($latest['checksums']['url'])): ?>
          <a class="vc-asset-card" href="<?= vc_e($latest['checksums']['url']) ?>">
            <div>
              <span class="vc-pill" style="margin-bottom:8px;">Checksums</span>
              <strong style="display:block;font-size:1.04rem;">SHA-256 + Signature</strong>
              <small class="vc-muted">SHA256SUMS.txt &amp; .sig</small>
            </div>
            <div style="display:flex;justify-content:space-between;align-items:center;font-size:0.84rem;color:var(--gold);">
              <span>Ed25519 signed</span>
              <strong>Download &rarr;</strong>
            </div>
          </a>
          <?php endif; ?>
        </div>

        <div class="vc-release-body" style="padding:12px 0 0;border-top:1px solid rgba(255,255,255,0.09);">
          <?= vc_render_release_markdown((string)($latest['body'] ?? '')) ?>
        </div>

        <?= vc_render_sha256_vt_panel($latest, 'vc-home-vt') ?>
      </div>

      <!-- Previous Releases -->
      <?php $history = array_slice($gh['releases'] ?? [], 1, 6); ?>
      <?php if (!empty($history)): ?>
      <div class="vc-timeline vc-reveal">
        <?php foreach ($history as $rel): ?>
        <details class="vc-release-item">
          <summary>
            <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;">
              <span class="vc-pill pink"><?= vc_e($rel['tag']) ?></span>
              <span><?= vc_e($rel['name']) ?></span>
            </div>
            <div style="display:flex;align-items:center;gap:12px;font-size:0.84rem;" class="vc-muted">
              <span><?= vc_e(vc_format_date($rel['published_at'])) ?></span>
              <span><?= (int)$rel['downloads'] ?> downloads</span>
            </div>
          </summary>
          <div class="vc-release-body">
            <?= vc_render_release_markdown((string)$rel['body']) ?>
            <div style="display:flex;flex-wrap:wrap;gap:10px;margin-top:14px;">
              <?php if (!empty($rel['installer']['url'])): ?>
                <a class="vc-btn vc-btn-sm vc-btn-sunset" href="<?= vc_e($rel['installer']['url']) ?>">Setup.exe (<?= vc_e(vc_format_bytes((int)$rel['installer']['size'])) ?>)</a>
              <?php endif; ?>
              <?php if (!empty($rel['portable']['url'])): ?>
                <a class="vc-btn vc-btn-sm vc-btn-glass" href="<?= vc_e($rel['portable']['url']) ?>">Portable ZIP</a>
              <?php endif; ?>
              <a class="vc-btn vc-btn-sm vc-btn-glass" href="<?= vc_e($rel['html_url']) ?>" target="_blank" rel="noopener noreferrer">GitHub &rarr;</a>
            </div>
          </div>
        </details>
        <?php endforeach; ?>
      </div>
      <?php endif; ?>

      <div style="text-align:center;margin-top:26px;" class="vc-reveal">
        <a class="vc-btn vc-btn-glass" href="/releases.php">See all past releases &rarr;</a>
      </div>
    </div>
  </section>

  <!-- ==================== DISCORD & TIPS ==================== -->
  <section class="vc-section vc-sec-night" id="community">
    <div class="vc-wrap">
      <div class="vc-grid-2">
        <div class="vc-discord-banner vc-reveal">
          <div>
            <span class="vc-pill" style="background:rgba(88,101,242,0.28);color:#dce1ff;margin-bottom:14px;">
              <span class="vc-dot"></span> Discord Community
            </span>
            <h2 style="font-family:'Archivo',sans-serif;font-size:1.95rem;margin:0 0 12px;">
              Stuck on something? Come hang out in <?= vc_e($discord['name'] ?? 'Vice Custom') ?>
            </h2>
            <p class="vc-muted" style="margin:0 0 20px;">
              We handle all support in Discord instead of slow email tickets. Jump in for PS5 or Xbox setup help, custom car builds, outfits, or to suggest what gets added next.
            </p>
            <div style="display:flex;gap:22px;flex-wrap:wrap;margin-bottom:22px;">
              <div>
                <strong style="font-family:'Archivo',sans-serif;font-size:1.45rem;display:block;color:#fff;"><?= (int)($discord['members'] ?? 0) ?></strong>
                <small class="vc-muted">Members</small>
              </div>
              <div>
                <strong style="font-family:'Archivo',sans-serif;font-size:1.45rem;display:block;color:var(--green);"><?= (int)($discord['online'] ?? 0) ?></strong>
                <small class="vc-muted">Online now</small>
              </div>
            </div>
          </div>

          <div style="display:flex;flex-wrap:wrap;gap:12px;">
            <a class="vc-btn vc-btn-lg vc-btn-discord" href="<?= vc_e(VC_DISCORD_URL) ?>" target="_blank" rel="noopener noreferrer">
              Join discord.gg/vicecustom
            </a>
            <a class="vc-btn vc-btn-lg vc-btn-glass" href="/support.php">
              Common fixes
            </a>
          </div>
        </div>

        <div class="vc-tip-box vc-reveal" data-tip-widget>
          <span class="vc-pill gold" style="margin-bottom:14px;">Always Free &middot; Optional Tips</span>
          <h2 style="font-family:'Archivo',sans-serif;font-size:1.95rem;margin:0 0 10px;">Support Vice Custom</h2>
          <p class="vc-muted" style="margin:0 0 18px;font-size:0.95rem;">
            Vice Custom is free and open source, and always will be. If it saved you time and you want to leave a tip for <strong>NexusRisen</strong>, it helps cover hosting and keeps new updates rolling out.
          </p>

          <div class="vc-seg" role="group" aria-label="Tip frequency">
            <button type="button" class="is-active" data-tip-freq="once">One-time</button>
            <button type="button" data-tip-freq="monthly">Monthly</button>
          </div>

          <div class="vc-tier-row">
            <button type="button" class="vc-tier-btn" data-tip-amt="5">$5</button>
            <button type="button" class="vc-tier-btn is-active" data-tip-amt="10">$10</button>
            <button type="button" class="vc-tier-btn" data-tip-amt="25">$25</button>
            <button type="button" class="vc-tier-btn" data-tip-amt="50">$50</button>
            <input id="vc-tip-custom" name="custom_tip" aria-label="Custom tip amount in USD" class="vc-input" type="number" min="1" max="500" placeholder="Custom $" data-tip-custom style="width:118px;padding:8px 12px;font-size:16px;">
          </div>

          <div data-tip-summary style="font-size:0.86rem;color:var(--gold);font-weight:700;margin-bottom:14px;">
            $10 USD one-time tip directly to NexusRisen
          </div>

          <div style="display:flex;flex-wrap:wrap;gap:10px;margin-bottom:14px;">
            <a class="vc-btn vc-btn-sunset" data-tip-paypal href="<?= vc_e(VC_PAYPAL_BASE) ?>" target="_blank" rel="noopener noreferrer">
              PayPal / Venmo
            </a>
            <a class="vc-btn vc-btn-lagoon" data-tip-card href="<?= vc_e(VC_STRIPE_KOFI_URL) ?>" target="_blank" rel="noopener noreferrer">
              Card / Apple Pay / Google Pay
            </a>
          </div>

          <small class="vc-muted" style="display:block;font-size:0.78rem;line-height:1.45;">
            Tips here go directly to NexusRisen for Vice Custom (separate from Save Garage / NotHGM). Want to support the original Save Garage project too? Visit <a href="<?= vc_e(VC_UPSTREAM_SUPPORT) ?>" target="_blank" rel="noopener noreferrer">savegarage.dev/support</a>.
          </small>
        </div>
      </div>
    </div>
  </section>

  <!-- ==================== FAQ ==================== -->
  <section class="vc-section vc-section-alt">
    <div class="vc-wrap" style="max-width:920px;">
      <div class="vc-sec-head center vc-reveal">
        <div class="vc-kicker">Quick Answers</div>
        <h2>GTA VI Save Editor FAQ</h2>
      </div>

      <div class="vc-faq vc-reveal">
        <details>
          <summary>Does Vice Custom work on both PS5 and Xbox Series X|S?</summary>
          <p>Yes. Vice Custom edits GTA 6 (GTA VI) story saves for <a href="/ps5-gta-6-save-editor">PS5 over home Wi-Fi Data Transfer</a>, <a href="/xbox-gta-6-save-editor">Xbox Series X|S via the Windows Xbox app</a>, VODKA, VIctory, and Whiplash. You can switch between PS5 and Xbox anytime from the top bar.</p>
        </details>
        <details>
          <summary>What is Vice Custom Unlimited Cloud and how do I back up my GTA 6 saves?</summary>
          <p><strong>Vice Custom Unlimited Cloud</strong> is a built-in, free, unlimited encrypted save backup vault hosted on <code>vicecustom.net</code> — with <strong>no account or signup required</strong>. Click <strong>Vice Custom Cloud</strong> in the top bar (or <strong>Send to Cloud</strong> on any Recent Save) to store unlimited PS5, Xbox, or PC saves under your Personal Vault Key (<code>VC-XXXX-XXXX-XXXX-XXXX</code>). Enable optional <strong>Google Authenticator (2FA)</strong> to lock restores &amp; deletes and automatically recover your Vault Key with a 6-digit code if you ever lose it.</p>
        </details>
        <details>
          <summary>Can I choose whether added or modded cars belong to Jason, Lucia, or Shared?</summary>
          <p>Yes. Every Garage flow — including the <strong>3D Garage &amp; Car Studio</strong>, <strong>Add a car</strong>, <strong>Replace</strong>, <strong>Police &amp; emergency</strong>, <strong>Standouts</strong>, <strong>Special vehicles</strong>, <strong>Your garages</strong>, and <strong>Share &amp; import</strong> (<code>VV-</code> / <code>SGV1-</code>) — includes a direct <strong>Shared / Jason / Lucia</strong> owner selector without needing Experimental.</p>
        </details>
        <details>
          <summary>What can I customize with NPC Swap, Body Sliders, NPC Chains &amp; Eye Colour?</summary>
          <p>Vice Custom includes <strong>1,300+ swappable looks</strong> (513 female looks for Lucia and 792 male looks for Jason), including PS5/Xbox-proven cast looks like Mandy, Vicki, Valentina, Sexyy Red, Nicole, Niko Bellic, and the Trailer Mud Park Party Girl — plus custom Skin Tone, Hair Swap, Face Complexion, and Wear-It-Now outfits. Pair any look with <strong>35 PS5-tested Body Sliders</strong> and a live interactive 3D body preview, or try Experimental <strong>curated NPC chains &amp; clothes</strong> (11 pieces with render-cache drawing data) and <strong>Eye Colour swaps</strong> (Lucia's PS5-confirmed Blue eye kit + Lucia &amp; Jason own-eye revert kits).</p>
        </details>
        <details>
          <summary>Does Vice Custom support VODKA, VIctory, and Whiplash PC saves too?</summary>
          <p>Yes. Alongside retail PS5 Wi-Fi Data Transfer and Xbox Series X|S Cloud sync, you can open local <strong>VODKA</strong>, <strong>VIctory F1 ZIPs</strong>, <strong>Whiplash</strong> backups, and decrypted <code>JSAV</code> save files directly in the app with automatic original backups.</p>
        </details>
        <details>
          <summary>Why does Vice Custom run as a desktop app instead of a website save editor?</summary>
          <p>Real GTA 6 saves on PS5, Xbox Series X|S, VODKA, VIctory, and Whiplash are encrypted binary files (not raw JSON) and need direct local network ports and full checksum/container handling. Running the desktop app on Windows, macOS, or Linux keeps your saves in the proper format, unlocks full 3D garage/outfit modding with optional on-disk 3D model caching, and even gives you an offline local QR code to open the editor from your phone or tablet on your home Wi-Fi.</p>
        </details>
        <details>
          <summary>Does Vice Custom run on macOS (Mac) and Linux / Steam Deck?</summary>
          <p>Yes! Download the <strong>macOS Universal ZIP</strong> (Apple Silicon M1-M4 &amp; Intel, with signed auto-updates) or Apple Silicon <code>.dmg</code>, or the self-contained <strong>Linux x64 / Steam Deck</strong> <code>.tar.gz</code> bundle from <a href="/releases.php">Downloads &amp; Releases</a>. PS5 Wi-Fi transfers and local Xbox/VODKA/VIctory/Whiplash/JSAV editing work across Windows, macOS, and Linux (Xbox Cloud sync requires Windows' Xbox app).</p>
        </details>
        <details>
          <summary>How does PS5 save decrypting work — Independent ViceSave Server &amp; 3-Tier Failover?</summary>
          <p>Vice Custom operates its own independent <strong>ViceSave PS5 Worker Relay Server</strong> powered by community PS5 nodes (<code>vicesave-ps5.elf</code> at <a href="/host">vicecustom.net/host</a>) and automatically fails over across a <strong>3-tier chain: Vice Custom Server &rarr; GarlicSaves &rarr; Velocity Save Crypto</strong>. That means you don't get stuck behind single-server queue bottlenecks — and if you have a jailbroken PS5, <a href="/jb">Vice Custom JB</a> edits directly over your home LAN with zero internet server at all. See our <a href="/why-vice-custom">Why Vice Custom comparison</a> for the full breakdown.</p>
        </details>
        <details>
          <summary>Can Vice Custom re-region or transfer GTA 6 PS5 saves between accounts?</summary>
          <p>Yes. Vice Custom includes a built-in <strong>1-Click Re-Region &amp; Account Transfer</strong> wizard (plus a splash-screen <strong>Replace / Re-Region Save</strong> tool) that transplants any GTA VI save across PSN accounts and regions (<code>PPSA01547</code>, <code>PPSA38500</code>, <code>PPSA29660</code>) while keeping the destination Account ID, Title ID, and 96-byte <code>keystone</code> intact — working on both non-jailbroken retail PS5s and jailbroken PS5s.</p>
        </details>
        <details>
          <summary>Is Vice Custom open source, VirusTotal verified, and safe to use?</summary>
          <p>Yes. All source code is public on GitHub under GNU GPL v3 with no trackers, ads, or keyloggers. Every release ships with <code>SHA256SUMS.txt</code>, an Ed25519 signature verified automatically by the updater, live <strong>VirusTotal Verified Clean</strong> scan links, and automatic pre-edit original save backups so you can restore your untouched save in 1 click.</p>
        </details>
      </div>
    </div>
  </section>
</main>

<script defer src="/assets/js/showcase.js"></script>
<?php vc_render_footer($gh); ?>
