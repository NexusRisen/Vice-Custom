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
            'name' => 'Vice Custom - GTA 6 & GTA VI Save Editor',
            'alternateName' => ['GTA 6 Save Editor', 'GTA VI Save Editor', 'Vice Custom'],
            'url' => VC_BASE_URL . '/',
            'publisher' => ['@id' => VC_BASE_URL . '/#organization'],
            'description' => 'Vice Custom is a free, open-source GTA 6 and GTA VI story save editor for PS5, Xbox Series X|S, VIctory, and Whiplash saves on Windows, macOS, and Linux.',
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
                'Save Garage Alternative',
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
            'image' => VC_BASE_URL . '/assets/screens/og-card.png?v=1129',
            'screenshot' => [
                VC_BASE_URL . '/assets/screens/studio-editor.png?v=1129',
                VC_BASE_URL . '/assets/screens/garage-studio.png?v=1129',
                VC_BASE_URL . '/assets/screens/garage-fleet.png?v=1129',
                VC_BASE_URL . '/assets/screens/trunk-editor.png?v=1129',
                VC_BASE_URL . '/assets/screens/guns-consumables.png?v=1129',
                VC_BASE_URL . '/assets/screens/world-map-regions.png?v=1129',
                VC_BASE_URL . '/assets/screens/editor-money.png?v=1129',
                VC_BASE_URL . '/assets/screens/console-connect.png?v=1129',
                VC_BASE_URL . '/assets/screens/magazine-styles.png?v=1129',
                VC_BASE_URL . '/assets/screens/recent-saves.png?v=1129',
                VC_BASE_URL . '/assets/screens/streamer-mode.png?v=1129',
            ],
            'featureList' => [
                'GTA 6 and GTA VI story save editing for PS5, Xbox Series X|S, VIctory, and Whiplash',
                '3D Garage & Car Editor Studio with Paint, Wheel Spacing/Stance, Condition, and 25 Car Radio Stations',
                'Car Quick Actions: Repair every car, Full fuel, Clean cars, Bigger 10-slot trunks, and Fleet Radio',
                'Car Trunk Editor for 0 to 10 slots, Narcotics and Jewelry stash bags, commodities, weapons, and consumables',
                'Pocket Consumables with official GTA VI names (Zombix, Adrenaline, Cigarettes, Macizo Cigar, Driip Vape, Coke Baggie, Joint) and 0..max controls',
                '30 individual Leonida Map Region unlocks plus 44 Shop and Place map discoveries',
                'Lucia and Jason cash, BuckMe Checking, Family Savings, and Yasmani/Anonymous Pending Deposits',
                '28 WAiNK Magazine beards, hairstyles, and makeup unlocks plus Community Showcase Share Codes',
                '1-click PS5 and Xbox console switcher, Streamer Mode privacy blur, and dated Recent Saves',
                'Native builds for Windows, macOS (Apple Silicon & Intel), and Linux / openSUSE / Steam Deck',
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
                    'name' => 'Does Vice Custom work as a GTA 6 / GTA VI save editor on PS5 and Xbox?',
                    'acceptedAnswer' => [
                        '@type' => 'Answer',
                        'text' => 'Yes. Vice Custom edits GTA 6 (GTA VI) story saves for PlayStation 5 (via home Wi-Fi Data Transfer and GarlicSaves), Xbox Series X|S (via Windows Xbox Cloud sync), VIctory, and Whiplash. You can switch between PS5 and Xbox in one click from the top bar.',
                    ],
                ],
                [
                    '@type' => 'Question',
                    'name' => 'How is Vice Custom different from Save Garage?',
                    'acceptedAnswer' => [
                        '@type' => 'Answer',
                        'text' => 'Vice Custom started from NotHGM\'s open-source Save Garage, and changed some of its layout and workflow. Both have Windows, macOS and Linux builds, PS5 and Xbox support, magazine styles, a live GarlicSaves queue view and a Discord. Vice Custom adds a PS5/Xbox toggle on every screen, Streamer Mode and a dated Recent Saves list, with support at discord.gg/vicecustom.',
                    ],
                ],
                [
                    '@type' => 'Question',
                    'name' => 'Why should I use the Vice Custom desktop program instead of a website?',
                    'acceptedAnswer' => [
                        '@type' => 'Answer',
                        'text' => 'Real GTA 6 console saves on PS5, Xbox Series X|S, VIctory, and Whiplash are encrypted binary containers (not plain JSON) and need direct home network transfers and automatic local backups. The Vice Custom desktop app handles encryption, checksums, and console transfers properly on Windows, macOS, and Linux without uploading your saves to a website.',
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
                    'name' => 'Is Vice Custom free and safe to download?',
                    'acceptedAnswer' => [
                        '@type' => 'Answer',
                        'text' => 'Yes. Vice Custom is free and open source under GNU GPL v3 with no ads, trackers, or keyloggers. Every GitHub release ships with SHA256SUMS.txt and an Ed25519 signature (SHA256SUMS.txt.sig) verified by the built-in updater before installation.',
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
    'title' => 'Vice Custom v' . $version . ' - Free GTA 6 & GTA VI Save Editor (Windows, macOS, Linux, PS5 & Xbox)',
    'description' => 'Download Vice Custom v' . $version . ' for Windows, macOS (Apple Silicon & Intel), and Linux (openSUSE, Fedora, Ubuntu, Steam Deck). Free GTA 6 & GTA VI story save editor for PS5, Xbox Series X|S, VIctory, and Whiplash.',
    'keywords' => 'GTA 6 save editor, GTA VI save editor, GTA 6 save editor PS5, GTA 6 save editor Xbox, GTA 6 save editor Mac, macOS GTA 6 save editor, Linux GTA 6 save editor, openSUSE GTA 6 save editor, Steam Deck GTA 6 save editor, Vice Custom, Save Garage alternative',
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
            GTA 6 &amp; GTA VI<br>
            <span class="vc-text-sunset">Save Editor</span><br>
            <span class="vc-text-lagoon">Vice Custom</span>
          </h1>

          <p class="vc-hero-lead">
            Free, open-source <strong>GTA 6 / GTA VI story save editor</strong> and Save Garage alternative for <strong>PS5, Xbox Series X|S, VIctory, and Whiplash</strong>. Runs natively on <strong>Windows, macOS (Apple Silicon &amp; Intel), and Linux (openSUSE, Fedora, Ubuntu, Steam Deck)</strong> with automatic backups and direct console transfers.
          </p>

          <div class="vc-os-dl-bar" role="group" aria-label="Download Vice Custom for Windows, macOS, or Linux">
            <a class="vc-os-btn vc-os-btn-win" data-os-dl="windows" href="<?= vc_e($installerUrl) ?>">
              <svg width="22" height="22" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M3 5.55 10.6 4.5v7.05H3V5.55zm0 12.9 7.6 1.05v-7H3v5.95zm8.55 1.18L21 21v-8.45h-9.45v7.08zm0-15.26v7.18H21V3l-9.45 1.37z"/></svg>
              <span class="vc-os-btn-text">
                <strong>Download for Windows</strong>
                <small>Setup.exe &middot; v<?= vc_e($version) ?> (<?= vc_e($installerSize) ?>)</small>
              </span>
            </a>
            <a class="vc-os-btn vc-os-btn-mac" data-os-dl="macos" href="<?= vc_e($macosUrl) ?>">
              <svg width="22" height="22" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M16.36 12.66c-.02-2.08 1.7-3.08 1.78-3.13-.97-1.42-2.48-1.61-3.01-1.63-1.28-.13-2.5.75-3.15.75-.66 0-1.66-.73-2.73-.71-1.4.02-2.7.82-3.42 2.08-1.47 2.55-.38 6.32 1.05 8.39.7 1.01 1.53 2.15 2.63 2.11 1.06-.04 1.46-.68 2.74-.68 1.28 0 1.64.68 2.75.66 1.14-.02 1.86-1.03 2.55-2.05.81-1.18 1.14-2.32 1.16-2.38-.03-.01-2.33-.89-2.35-3.41zM14.3 6.53c.58-.7.97-1.68.86-2.66-.84.03-1.85.56-2.45 1.26-.53.61-1 1.61-.87 2.56.93.07 1.88-.47 2.46-1.16z"/></svg>
              <span class="vc-os-btn-text">
                <strong>Download for macOS</strong>
                <small>M1-M4 &amp; Intel &middot; <?= vc_e($macosSize ?: 'ZIP') ?></small>
              </span>
            </a>
            <a class="vc-os-btn vc-os-btn-linux" data-os-dl="linux" href="<?= vc_e($linuxUrl) ?>">
              <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="3"/><path d="m7 10 3 2.5L7 15"/><path d="M13 15h4"/></svg>
              <span class="vc-os-btn-text">
                <strong>Download for Linux</strong>
                <small>openSUSE, Ubuntu, Fedora, Steam Deck &middot; <?= vc_e($linuxSize ?: 'tar.gz') ?></small>
              </span>
            </a>
          </div>

          <div class="vc-cta-row">
            <a class="vc-btn vc-btn-lg vc-btn-lagoon" href="/releases.php">
              All Downloads &amp; Changelog
            </a>
            <a class="vc-btn vc-btn-lg vc-btn-discord" href="<?= vc_e(VC_DISCORD_URL) ?>" target="_blank" rel="noopener noreferrer">
              Join Discord
            </a>
            <a class="vc-btn vc-btn-lg vc-btn-glass" href="/gta-6-save-editor">
              Feature Guide
            </a>
          </div>

          <div class="vc-hero-meta">
            <span><strong style="color:var(--gold);">&bull;</strong> <a href="<?= vc_e($portableUrl) ?>">Windows Portable ZIP (<?= vc_e($portableSize) ?>)</a></span>
            <?php if ($macosDmgUrl !== ''): ?>
            <span><strong style="color:var(--pink);">&bull;</strong> <a href="<?= vc_e($macosDmgUrl) ?>">macOS Apple Silicon DMG (<?= vc_e($macosDmgSize) ?>)</a></span>
            <?php endif; ?>
            <span><strong style="color:var(--green);">&bull;</strong> Free, open source &amp; Ed25519 signed</span>
          </div>
        </div>

        <div class="vc-hero-stage">
          <div class="vc-window">
            <div class="vc-window-bar">
              <div class="vc-window-dots"><i></i><i></i><i></i></div>
              <span id="vc-hero-win-title">ViceCustom.exe &middot; v<?= vc_e($version) ?> &middot; Save Studio</span>
              <span class="vc-pill green">Live Build</span>
            </div>
            <img id="vc-hero-preview-img" class="vc-window-img" src="/assets/screens/garage-studio.png?v=1129" alt="Vice Custom GTA 6 Save Editor 3D Garage and Car Studio with paint, condition, radio, and plates" width="1440" height="940" style="transition:opacity 0.2s ease;">
          </div>

          <div class="vc-hero-thumbs" role="group" aria-label="Switch preview screenshot">
            <button type="button" class="vc-hero-thumb is-active" data-hero-thumb
              data-img="/assets/screens/garage-studio.png?v=1129"
              data-alt="Vice Custom 3D Garage and Car Editor Studio"
              data-label="ViceCustom.exe · v<?= vc_e($version) ?> · 3D Garage Studio">3D Garage</button>
            <button type="button" class="vc-hero-thumb" data-hero-thumb
              data-img="/assets/screens/garage-fleet.png?v=1129"
              data-alt="Vice Custom Car Quick Actions and 25 Leonida Radio Stations"
              data-label="ViceCustom.exe · v<?= vc_e($version) ?> · Fleet &amp; Radio">Fleet &amp; Radio</button>
            <button type="button" class="vc-hero-thumb" data-hero-thumb
              data-img="/assets/screens/guns-consumables.png?v=1129"
              data-alt="Vice Custom GTA 6 Pocket Consumables with Zombix, Adrenaline, Coke Baggie, and 0..max steppers"
              data-label="ViceCustom.exe · v<?= vc_e($version) ?> · Consumables">Consumables</button>
            <button type="button" class="vc-hero-thumb" data-hero-thumb
              data-img="/assets/screens/world-map-regions.png?v=1129"
              data-alt="Vice Custom 30 Leonida Map Region Unlocks"
              data-label="ViceCustom.exe · v<?= vc_e($version) ?> · 30 Map Regions">Map Regions</button>
            <button type="button" class="vc-hero-thumb" data-hero-thumb
              data-img="/assets/screens/studio-editor.png?v=1129"
              data-alt="Vice Custom GTA 6 Save Editor main hub"
              data-label="ViceCustom.exe · v<?= vc_e($version) ?> · Save Studio">Save Studio</button>
          </div>

          <div class="vc-float-badge">
            <div>
              <strong>1-click PS5 / Xbox switcher &amp; real Windows app.</strong>
              <small>No .bat scripts, dated Recent Saves, Streamer Mode, and signed auto-updates</small>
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
          <div class="vc-stat-k">Priority Relay · Live</div>
          <div class="vc-stat-v" style="font-size:1.18rem;padding-top:4px;" id="vc-live-garlic">
            <?= (int)$relayLive['active'] ?> / <?= (int)$relayLive['capacity'] ?> active<?php if ((int)$relayLive['active_keys'] > 0): ?> &middot; <?= (int)$relayLive['active_keys'] ?> key<?= (int)$relayLive['active_keys'] === 1 ? '' : 's' ?><?php else: ?> &middot; <?= $relayLive['state'] === 'idle' ? 'Ready' : ucfirst((string)$relayLive['state']) ?><?php endif; ?>
          </div>
          <div class="vc-stat-sub" id="vc-live-garlic-sub">
            <?php if (!empty($garlic['ok'])): ?>
              Priority Q: <?= (int)$garlic['priority_queued'] ?> &middot; Free Q: <?= (int)$garlic['free_queued'] ?> bypassed
            <?php else: ?>
              40 concurrent slots &middot; Unlimited PPR
            <?php endif; ?>
          </div>
        </div>
        <div class="vc-stat-tile">
          <div class="vc-stat-k">Signed Builds</div>
          <div class="vc-stat-v vc-text-lagoon">Ed25519</div>
          <div class="vc-stat-sub">SHA-256 checked &middot; GPL v3</div>
        </div>
      </div>
    </div>
  </section>

  <!-- ==================== CAPABILITIES TICKER ==================== -->
  <div class="vc-marquee-bar" aria-hidden="true">
    <div class="vc-marquee-track">
      <span class="vc-marquee-item"><i></i>GTA 6 &amp; GTA VI Save Editor</span>
      <span class="vc-marquee-item"><i></i>PS5 Wi-Fi Data Transfer</span>
      <span class="vc-marquee-item"><i></i>Xbox Series X|S Cloud</span>
      <span class="vc-marquee-item"><i></i>VIctory &amp; Whiplash PC</span>
      <span class="vc-marquee-item"><i></i>BuckMe Checking &amp; Savings</span>
      <span class="vc-marquee-item"><i></i>28 WAiNK Magazine Styles</span>
      <span class="vc-marquee-item"><i></i>Streamer Mode Privacy</span>
      <span class="vc-marquee-item"><i></i>Dated Recent Saves</span>
      <span class="vc-marquee-item"><i></i>Windows · macOS · Linux</span>
      <span class="vc-marquee-item"><i></i>GTA 6 &amp; GTA VI Save Editor</span>
      <span class="vc-marquee-item"><i></i>PS5 Wi-Fi Data Transfer</span>
      <span class="vc-marquee-item"><i></i>Xbox Series X|S Cloud</span>
      <span class="vc-marquee-item"><i></i>VIctory &amp; Whiplash PC</span>
      <span class="vc-marquee-item"><i></i>BuckMe Checking &amp; Savings</span>
      <span class="vc-marquee-item"><i></i>28 WAiNK Magazine Styles</span>
      <span class="vc-marquee-item"><i></i>Streamer Mode Privacy</span>
      <span class="vc-marquee-item"><i></i>Dated Recent Saves</span>
      <span class="vc-marquee-item"><i></i>Windows · macOS · Linux</span>
    </div>
  </div>

  <!-- ==================== PLATFORM & GUIDE HUB (SEO INTERNAL LINKS) ==================== -->
  <section class="vc-steps-band">
    <div class="vc-wrap">
      <div class="vc-guide-grid vc-reveal">
        <a class="vc-guide-card" href="/gta-6-save-editor">
          <div>
            <span class="vc-pill pink">Complete Feature Guide</span>
            <h3>GTA 6 &amp; GTA VI Save Editor</h3>
            <p>Full breakdown of money, BuckMe, 330+ vehicles, custom plates, 28 WAiNK Magazine styles, Streamer Mode, and 100% completion.</p>
          </div>
          <span class="vc-guide-link">Explore GTA 6 features &rarr;</span>
        </a>

        <a class="vc-guide-card" href="/ps5-gta-6-save-editor">
          <div>
            <span class="vc-pill cyan">PlayStation 5</span>
            <h3>PS5 GTA 6 Save Editor</h3>
            <p>Step-by-step Wi-Fi Data Transfer guide, pairing once, Firewall ports 1004-1006, GarlicSaves queue tips, and error code fixes.</p>
          </div>
          <span class="vc-guide-link">Open PS5 guide &rarr;</span>
        </a>

        <a class="vc-guide-card" href="/xbox-gta-6-save-editor">
          <div>
            <span class="vc-pill green">Xbox Series &amp; PC</span>
            <h3>Xbox, VIctory &amp; Whiplash</h3>
            <p>Edit Xbox Series X|S cloud saves through the Windows Xbox app, switch PS5/Xbox in one click, or open VIctory &amp; Whiplash files.</p>
          </div>
          <span class="vc-guide-link">Open Xbox &amp; PC guide &rarr;</span>
        </a>

        <a class="vc-guide-card" href="/compare.php">
          <div>
            <span class="vc-pill gold">Why Switch</span>
            <h3>Vice Custom vs Save Garage</h3>
            <p>Compare Vice Custom and Save Garage side by side: UI layout, Streamer Mode, dated Recent Saves, Priority Relay routing, and platform builds.</p>
          </div>
          <span class="vc-guide-link">Compare side-by-side &rarr;</span>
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
            <p>Pull your save straight off <a href="/ps5-gta-6-save-editor">PS5 over Wi-Fi</a>, sync from <a href="/xbox-gta-6-save-editor">Xbox Series Cloud</a>, or open a local VIctory / Whiplash / decrypted save right inside the desktop app.</p>
          </div>
        </div>
        <div class="vc-step-card vc-reveal">
          <div class="vc-step-num">2</div>
          <div>
            <h3>Edit only what you want</h3>
            <p>Update Lucia &amp; Jason's cash, BuckMe accounts, garage cars, custom plates, 28 WAiNK Magazine styles, outfits, weapons, and stats. Save a dated copy anytime to finish later.</p>
          </div>
        </div>
        <div class="vc-step-card vc-reveal">
          <div class="vc-step-num">3</div>
          <div>
            <h3>Send it straight back</h3>
            <p>Vice Custom backs up your original slot automatically, archives a dated copy into Recent Saves &amp; Downloads, and sends your edited save back to PS5 or Xbox.</p>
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
          data-img="/assets/screens/garage-studio.png?v=1129"
          data-badge="3D Garage &amp; Car Studio"
          data-title="Live 3D car showroom, Paint, Stance, Condition &amp; Car Radio"
          data-desc="Spin any garage car in 3D, dial wheel spacing and suspension stance, set exact Tag-5 fuel, repair or wash street vehicles, pick any of 25 Leonida radio stations, and customize plates and body parts."
          data-bullets="3D preview for 330+ vehicles, 23 police/emergency looks, and 55 standouts|Per-car Fuel slider, Condition repair/clean toggles, and Car Radio station picker|Wheel spacing, camber, width, and suspension kits with proven bounds|Custom Leonida license plates with automatic plate_text override cleanup">
          3D Car Studio
        </button>
        <button class="vc-tab-btn" type="button" data-showcase-tab
          data-img="/assets/screens/garage-fleet.png?v=1129"
          data-badge="Car Quick Actions &amp; 25 Radio Stations"
          data-title="Repair every car, Full fuel, Clean cars, Bigger trunk &amp; Fleet Radio"
          data-desc="Fix your whole garage in one shot. Repair active damage and dollar repair bills, top off fuel tanks, wash away dirt, safely upgrade eligible cars to 10-slot trunks, or tune every car to your favorite GTA 6 radio station."
          data-bullets="Repair every car (active damage tags + RepairCosts cleared across all vehicles)|Full fuel (100%) and Clean cars (0% dirt) on active street records|Bigger trunk safely upgrades eligible native-trunk cars to 10 slots (skips bikes)|All 19 featured Leonida stations (V-Rock, Emotion 98.3, Flash FM, Media Player) + 6 bonus stations">
          Fleet &amp; Radio
        </button>
        <button class="vc-tab-btn" type="button" data-showcase-tab
          data-img="/assets/screens/trunk-editor.png?v=1129"
          data-badge="Car Trunk Editor"
          data-title="Resize trunks (0-10 slots) and pack Stash Bags &amp; items safely"
          data-desc="Upgrade any eligible vehicle up to a 10-slot trunk, pack Narcotics and Jewelry stash bags with Cocaine, Crystal, Weed, Lean, or Marked Bills up to x99 per stack, or load weapons and consumables straight into your car."
          data-bullets="Native per-model trunk size badges so you know what each car ships with|1-click Cocaine x99 ($118.8k/bag), Marked Bills T5, and custom dollar target fillers|Crash-safe validation prevents invalid bag stacks and protects 0-trunk motorcycles|Jump straight into any car's trunk from Your Garages or the 3D Studio">
          Trunk Editor
        </button>
        <button class="vc-tab-btn" type="button" data-showcase-tab
          data-img="/assets/screens/guns-consumables.png?v=1129"
          data-badge="Guns, Ammo &amp; Pocket Consumables"
          data-title="Official GTA VI in-game consumables (0 to max) &amp; unified Armory"
          data-desc="Dial exact quantities from 0 to pouch max or hit Max for Lucia and Jason: Zombix (Health pills), Adrenaline (Orange vial), Cigarettes, Macizo Cigar, Driip Vape, Coke Baggie, Joint, and both Manifesticks, plus 5 experimental catalog items."
          data-bullets="Uses exact GTA VI in-game names and verified catalog_sp pouch limits|Set any amount from 0 to max (0 cleanly drops the pocket row) or Fill all in 1 click|Unified Guns, Ammo &amp; Consumables studio shows wheel, armory, and trunk weapons|Optional Experimental drawer for Trauma Kit, First Aid Kit, Energy Bar, and Pet items">
          Consumables
        </button>
        <button class="vc-tab-btn" type="button" data-showcase-tab
          data-img="/assets/screens/world-map-regions.png?v=1129"
          data-badge="30 Leonida Map Regions + 44 Shops"
          data-title="Reveal individual Leonida map regions &amp; shop markers"
          data-desc="Clear the fog over the whole state of Leonida, leave Southwind covered for The Goodtime State trophy, or pick any of the 30 individual regions (from Abismo Key to Vice City International Airport) alongside all 44 shop and place types."
          data-bullets="All 30 main Leonida regions toggleable one by one (plus a Show all 52 toggle)|Removes region fog cells and marks Region visited stats explored in one save|Dedicated Unlock all map except Southwind mode for trophy hunters|44 shop and place map discovery toggles (Ammu-Nation, bars, salons, pawn shops, and more)">
          30 Map Regions
        </button>
        <button class="vc-tab-btn" type="button" data-showcase-tab
          data-img="/assets/screens/editor-money.png?v=1129"
          data-badge="Money &amp; BuckMe"
          data-title="BuckMe Checking, Family Savings, Cash &amp; Yasmani Pending Payouts"
          data-desc="Clean Money dashboard with live Net Worth summary, BuckMe Checking and Family Savings ledgers, pocket wallets, safehouse bed stash, and BuckMe Pending Deposits that can arrive from Anonymous or Yasmani."
          data-bullets="Respects BuckMe tier limits so edited cash stays 100% spendable in game|Updates checking ledger, savings ledger, and stat mirrors together|Pending Deposits support Anonymous or Yasmani's real game payout hashes|Sticky Save file and Download buttons right on every editor tab">
          Money &amp; BuckMe
        </button>
        <button class="vc-tab-btn" type="button" data-showcase-tab
          data-img="/assets/screens/studio-editor.png?v=1129"
          data-badge="Save Studio &amp; Overview"
          data-title="Clean home hub, 1-click PS5 / Xbox switcher &amp; Quick Boosts"
          data-desc="Switch between PS5 and Xbox from the top bar, jump into any category card, check net worth at a glance, save dated copies mid-session, or open the Community Showcase for outfit and vehicle share codes."
          data-bullets="1-click PS5 | Xbox switcher visible on every screen on Windows|Save to Recent &amp; Save &amp; Download buttons always one click away|Built-in Community Showcase for VO-... outfit and VV-... vehicle share codes|Edits only the exact values you change and keeps automatic original backups">
          Save Studio
        </button>
        <button class="vc-tab-btn" type="button" data-showcase-tab
          data-img="/assets/screens/magazine-styles.png?v=1129"
          data-badge="28 WAiNK Magazine Styles"
          data-title="Special Beards, Hairstyles &amp; Makeup Unlocks"
          data-desc="Unlock all 28 WAiNK magazine-scan styles directly in your save's barber and salon unlock lists (Jason's 6 beards including the Cowboy Horseshoe Mustache, Jason's 7 hairstyles, Lucia's 7 hairstyles, and Lucia's 8 makeup styles)."
          data-bullets="Works across PS5, Xbox Series X|S, VIctory, and Whiplash saves|Pick individual styles or unlock all 28 in one click|Writes directly to GTA 6's native barber &amp; salon unlock arrays|Reversible anytime with automatic backup copies">
          WAiNK Styles
        </button>
        <button class="vc-tab-btn" type="button" data-showcase-tab
          data-img="/assets/screens/console-connect.png?v=1129"
          data-badge="PS5, Xbox &amp; PC"
          data-title="PS5 &amp; Xbox connect without the guesswork"
          data-desc="Pair your PS5 once, see how busy GarlicSaves is before clicking Download, fix Windows Firewall in one click, or switch straight to Xbox Series X|S, VIctory, and Whiplash saves."
          data-bullets="1-click Windows Firewall rule setup that works even on standard accounts|Shows live GarlicSaves queue count and workers online right in the header|Switch freely between PS5 Data Transfer and Xbox Cloud anytime|One button to save and send straight back to PS5 or Xbox">
          PS5 &amp; Xbox
        </button>
        <button class="vc-tab-btn" type="button" data-showcase-tab
          data-img="/assets/screens/recent-saves.png?v=1129"
          data-badge="Recent Saves &amp; Downloads"
          data-title="Dated Recent Saves &amp; Downloads archive"
          data-desc="Stop editing mid-session and come back later without losing track of files. Every saved copy and every PS5/Xbox transfer automatically saves into a dated folder with a summary of your edits."
          data-bullets="Keeps exact game filenames (SARCxxxx / memory.dat) inside dated folders|Reopen any saved copy in 1 click with Edit again|Filter by Saved in Editor, Sent to PS5, or Sent to Xbox|Mirrors dated copies straight into Downloads/Vice Custom Saves">
          Recent Saves
        </button>
        <button class="vc-tab-btn" type="button" data-showcase-tab
          data-img="/assets/screens/streamer-mode.png?v=1129"
          data-badge="Streamer Mode (Desktop App)"
          data-title="Safe for live streams and screenshots"
          data-desc="Flip on Streamer Mode from the top bar to blur undressed 3D character previews and swimwear/underwear thumbnails while masking PS5/Xbox LAN IPs, console names, PSN Account IDs, XUIDs, and local paths."
          data-bullets="Blurs undressed 3D models and swimwear/underwear thumbnails automatically|Masks PS5 &amp; Xbox IP addresses across the UI and Show details logs|Hides PSN Account IDs, Xbox Gamertags/XUIDs, and GarlicSaves usernames|One-click toggle right in the top bar">
          Streamer Mode
        </button>
      </div>

      <div class="vc-showcase-frame vc-reveal">
        <div class="vc-showcase-media">
          <img id="vc-showcase-img" src="/assets/screens/garage-studio.png?v=1129" alt="Vice Custom GTA 6 Save Editor 3D Garage and Car Studio screen">
          <span class="vc-zoom-hint">Click to zoom</span>
        </div>
        <div class="vc-showcase-info">
          <div>
            <span id="vc-showcase-badge" class="vc-pill pink" style="margin-bottom:14px;">3D Garage &amp; Car Studio</span>
            <h3 id="vc-showcase-title" style="font-family:'Archivo',sans-serif;font-size:1.5rem;margin:0 0 12px;">Live 3D car showroom, Paint, Stance, Condition &amp; Car Radio</h3>
            <p id="vc-showcase-desc" class="vc-muted" style="margin:0;">Spin any garage car in 3D, dial wheel spacing and suspension stance, set exact Tag-5 fuel, repair or wash street vehicles, pick any of 25 Leonida radio stations, and customize plates and body parts.</p>
            <ul id="vc-showcase-bullets" class="vc-check-list">
              <li>3D preview for 330+ vehicles, 23 police/emergency looks, and 55 standouts</li>
              <li>Per-car Fuel slider, Condition repair/clean toggles, and Car Radio station picker</li>
              <li>Wheel spacing, camber, width, and suspension kits with proven bounds</li>
              <li>Custom Leonida license plates with automatic plate_text override cleanup</li>
            </ul>
          </div>
          <div style="display:flex;flex-wrap:wrap;gap:10px;padding-top:10px;">
            <a class="vc-btn vc-btn-sunset" href="<?= vc_e($installerUrl) ?>">Download v<?= vc_e($version) ?></a>
            <a class="vc-btn vc-btn-glass" href="/gta-6-save-editor">Full feature guide</a>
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
            Real GTA 6 saves on PS5, Xbox Series X|S, VIctory, and Whiplash use encrypted binary containers (not raw JSON files). Editing through the Vice Custom desktop program keeps every byte, header checksum, and encryption wrapper valid while talking directly to your console over your home network.
          </p>
          <div class="vc-grid-2" style="gap:14px;margin-bottom:24px;">
            <div class="vc-card" style="padding:18px;">
              <h3 style="font-size:1.02rem;">Proper ASAV &amp; JSAV handling</h3>
              <p style="font-size:0.87rem;">Handles PS5 Wi-Fi decrypt/re-encrypt, Xbox Series Cloud sync, VIctory ZIPs, and Whiplash saves in their native format so your console loads every edit cleanly.</p>
            </div>
            <div class="vc-card" style="padding:18px;">
              <h3 style="font-size:1.02rem;">100% private &amp; backed up locally</h3>
              <p style="font-size:0.87rem;">Your originals, drafts, and dated Recent Saves stay on your own Windows, Mac, or Linux machine instead of uploading save files to a website.</p>
            </div>
          </div>
          <div class="vc-cta-row" style="margin-bottom:0;">
            <a class="vc-btn vc-btn-sunset" href="<?= vc_e($installerUrl) ?>">Download for Windows</a>
            <a class="vc-btn vc-btn-lagoon" href="<?= vc_e($macosUrl) ?>">Download for macOS</a>
            <a class="vc-btn vc-btn-glass" href="<?= vc_e($linuxUrl) ?>">Download for Linux</a>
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
            <div class="vc-kicker pink">Community Showcase &amp; Share Codes</div>
            <h2 style="font-family:'Archivo',sans-serif;font-size:clamp(1.7rem,3.2vw,2.5rem);line-height:1.08;margin:0 0 12px;">
              Share Outfits &amp; Modded Cars with Short Codes
            </h2>
            <p class="vc-muted" style="margin:0 0 18px;font-size:0.98rem;">
              Upload a Lucia or Jason outfit (<code>VO-XXXX-XXXX</code>) or a modded garage car with its paint, rims, upgrades, and plate (<code>VV-XXXX-XXXX</code>) straight from Vice Custom. You also get a permanent Creator Code (<code>VC-XXXX-XXXX</code>) so anyone can pull up everything you've shared.
            </p>
            <div style="display:flex;flex-wrap:wrap;gap:10px;">
              <a class="vc-btn vc-btn-sunset" href="/showcase">Open Community Showcase</a>
              <a class="vc-btn vc-btn-glass" href="<?= vc_e($installerUrl) ?>">Get Vice Custom v<?= vc_e($version) ?></a>
            </div>
          </div>
          <div style="display:grid;gap:12px;">
            <form class="vc-sc-lookup-form" action="/showcase" method="get">
              <input type="text" name="lookup" placeholder="Enter VO-..., VV-..., or Creator VC-... code" autocomplete="off">
              <button type="submit" class="vc-btn vc-btn-lagoon">Look Up</button>
            </form>
            <div class="vc-grid-3" style="gap:10px;">
              <div class="vc-stat-tile" style="padding:14px;">
                <div class="vc-stat-k">Outfits</div>
                <div class="vc-stat-v"><?= number_format((int)($scStats['total_outfits'] ?? 0)) ?></div>
              </div>
              <div class="vc-stat-tile" style="padding:14px;">
                <div class="vc-stat-k">Modded Cars</div>
                <div class="vc-stat-v"><?= number_format((int)($scStats['total_vehicles'] ?? 0)) ?></div>
              </div>
              <div class="vc-stat-tile" style="padding:14px;">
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
              $scBrowse = vc_showcase_browse(['limit' => 2, 'sort' => 'trending']);
              $scLive = is_array($scBrowse['items'] ?? null) ? $scBrowse['items'] : [];
          } catch (Throwable $e) {
              $scLive = [];
          }
        ?>
        <div class="vc-home-sc-strip">
          <?php foreach (['lucia', 'jason'] as $who): ?>
            <?php $ch = $scFeatured['chars'][$who] ?? null; if (!$ch) continue; ?>
            <a class="vc-sc-preview-card is-<?= vc_e($who) ?>" href="/showcase?kind=outfit&amp;character=<?= vc_e($who) ?>">
              <div class="vc-sc-stage is-outfit is-<?= vc_e($who) ?> has-pieces">
                <div class="vc-sc-stage-glow" aria-hidden="true"></div>
                <div class="vc-sc-lb-char">
                  <?php if (!empty($ch['explorer_char_url'])): ?>
                    <img src="<?= vc_e((string)$ch['explorer_char_url']) ?>" alt="<?= vc_e($ch['name']) ?> GTA 6 character" class="vc-sc-char-model" referrerpolicy="no-referrer" loading="lazy" decoding="async">
                  <?php endif; ?>
                  <span class="vc-sc-char-chip">
                    <img src="<?= vc_e((string)$ch['avatar_url']) ?>" alt="<?= vc_e($ch['name']) ?>" width="22" height="22" loading="lazy">
                    <span><?= vc_e($ch['name']) ?></span>
                  </span>
                </div>
                <div class="vc-sc-lb-grid count-<?= min(4, count($ch['clothes'])) ?>">
                  <?php foreach (array_slice($ch['clothes'], 0, 4) as $cu): ?>
                    <div class="vc-sc-lb-tile">
                      <img src="<?= vc_e((string)$cu) ?>" alt="<?= vc_e($ch['name']) ?> GTA 6 clothing" referrerpolicy="no-referrer" loading="lazy" decoding="async">
                    </div>
                  <?php endforeach; ?>
                </div>
              </div>
              <div class="vc-sc-preview-foot">
                <strong><?= vc_e($ch['name']) ?> Outfits</strong>
                <span class="vc-muted">Browse &amp; share <code>VO-</code> outfit codes</span>
              </div>
            </a>
          <?php endforeach; ?>

          <?php
            $shownVehs = 0;
            foreach ($scLive as $liveIt):
                if (($liveIt['kind'] ?? '') !== 'vehicle' || $shownVehs >= 1) continue;
                $shownVehs++;
                $liveThumb = (string)($liveIt['thumb_url'] ?? '');
                $livePlate = trim((string)($liveIt['meta']['plate'] ?? ''));
          ?>
            <a class="vc-sc-preview-card is-car" href="/code/<?= rawurlencode((string)$liveIt['share_code']) ?>">
              <div class="vc-sc-stage is-car">
                <div class="vc-sc-stage-glow" aria-hidden="true"></div>
                <?php if ($liveThumb !== ''): ?>
                  <img src="<?= vc_e($liveThumb) ?>" alt="<?= vc_e((string)$liveIt['title']) ?>" class="vc-sc-car-img" referrerpolicy="no-referrer" loading="lazy" decoding="async">
                <?php endif; ?>
                <?php if ($livePlate !== ''): ?>
                  <span class="vc-sc-plate-float"><?= vc_e($livePlate) ?></span>
                <?php endif; ?>
              </div>
              <div class="vc-sc-preview-foot">
                <strong><?= vc_e((string)$liveIt['title']) ?></strong>
                <span class="vc-muted">Live code <code><?= vc_e((string)$liveIt['share_code']) ?></code></span>
              </div>
            </a>
          <?php endforeach; ?>

          <?php foreach (array_slice($scFeatured['vehicles'] ?? [], 0, max(1, 2 - $shownVehs)) as $fv): ?>
            <a class="vc-sc-preview-card is-car" href="/showcase?kind=vehicle">
              <div class="vc-sc-stage is-car">
                <div class="vc-sc-stage-glow" aria-hidden="true"></div>
                <img src="<?= vc_e((string)$fv['url']) ?>" alt="<?= vc_e((string)$fv['label']) ?> GTA 6 vehicle" class="vc-sc-car-img" referrerpolicy="no-referrer" loading="lazy" decoding="async">
                <span class="vc-sc-plate-float">VIC  CUS</span>
              </div>
              <div class="vc-sc-preview-foot">
                <strong><?= vc_e((string)$fv['label']) ?></strong>
                <span class="vc-muted"><?= vc_e((string)$fv['class']) ?> &middot; <code>VV-</code> car builds</span>
              </div>
            </a>
          <?php endforeach; ?>
        </div>
      </div>
    </div>
  </section>
  <section class="vc-section" id="compare">
    <div class="vc-wrap">
      <div class="vc-sec-head center vc-reveal">
        <div class="vc-kicker gold">Side-by-side</div>
        <h2>Vice Custom vs Save Garage</h2>
        <p>Vice Custom started from NotHGM's open-source Save Garage under GNU GPL v3, and changes some of its layout and workflow. Save Garage itself already ships desktop apps for Windows and macOS, a Linux build, and has its own Discord.</p>
      </div>

      <div class="vc-compare-wrap vc-reveal">
        <table class="vc-compare-table">
          <thead>
            <tr>
              <th>Feature</th>
              <th class="col-vc">Vice Custom v<?= vc_e($version) ?></th>
              <th>Original Save Garage</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td><strong>How it runs</strong></td>
              <td class="col-vc"><span class="vc-badge-yes">&#10003; Real Windows .EXE app + animated startup</span></td>
              <td class="vc-badge-yes">&#10003; Desktop app in its own window (Windows, macOS), or a zip that opens in your browser</td>
            </tr>
            <tr>
              <td><strong>Installation</strong></td>
              <td class="col-vc"><span class="vc-badge-yes">&#10003; Windows Setup.exe + Portable ZIP</span></td>
              <td class="vc-badge-yes">&#10003; Windows installer, macOS .dmg notarised by Apple, or a zip</td>
            </tr>
            <tr>
              <td><strong>PS5 / Xbox Switcher</strong></td>
              <td class="col-vc"><span class="vc-badge-yes">&#10003; 1-click PS5 | Xbox toggle in the top bar</span></td>
              <td class="vc-badge-yes">&#10003; PS5 or Xbox Series X|S, chosen on the first step</td>
            </tr>
            <tr>
              <td><strong>macOS &amp; Linux (openSUSE)</strong></td>
              <td class="col-vc"><span class="vc-badge-yes">&#10003; macOS Universal ZIP + Apple Silicon DMG, Linux glibc 2.31+ tar.gz</span></td>
              <td class="vc-badge-yes">&#10003; macOS desktop app (.dmg) or zip, Linux x64 tar.gz</td>
            </tr>
            <tr>
              <td><strong>WAiNK Magazine Styles</strong></td>
              <td class="col-vc"><span class="vc-badge-yes">&#10003; Unlock all 28 magazine beards, hair &amp; makeup</span></td>
              <td class="vc-badge-yes">&#10003; Magazine styles for Lucia and Jason in Completion</td>
            </tr>
            <tr>
              <td><strong>Save File &amp; Dated Archive</strong></td>
              <td class="col-vc"><span class="vc-badge-yes">&#10003; Persistent Save button + dated Recent Saves &amp; Downloads</span></td>
              <td class="vc-badge-yes">&#10003; A dated backup of every save before it is changed</td>
            </tr>
            <tr>
              <td><strong>Streamer Mode (Desktop App)</strong></td>
              <td class="col-vc"><span class="vc-badge-yes">&#10003; Blurs undressed 3D models &amp; PSN/Xbox IPs in Windows app</span></td>
              <td class="vc-badge-no">Not included</td>
            </tr>
            <tr>
              <td><strong>GarlicSaves Queue Visibility</strong></td>
              <td class="col-vc"><span class="vc-badge-yes">&#10003; Live queue/worker count + up to 5 min wait</span></td>
              <td class="vc-badge-yes">&#10003; Live GarlicSaves worker count and queue status, waits in the queue as long as you choose</td>
            </tr>
            <tr>
              <td><strong>PS5 Priority Relay</strong></td>
              <td class="col-vc"><span class="vc-badge-yes">&#10003; Vice Custom Priority Relay (routes saves &amp; PSN IDs via Vice Custom's paid GarlicSaves Service API pool: 40 slots + unlimited PPR; never stored)</span></td>
              <td class="vc-badge-yes">&#10003; Save Garage backup service &amp; community PS5 pool</td>
            </tr>
            <tr>
              <td><strong>Windows Firewall Setup</strong></td>
              <td class="col-vc"><span class="vc-badge-yes">&#10003; Works on standard accounts + 1-click fix</span></td>
              <td class="vc-badge-yes">&#10003; Reads the rules, names blocking rules and other firewalls, adds the rules in one click</td>
            </tr>
            <tr>
              <td><strong>Signed Auto-Updates</strong></td>
              <td class="col-vc"><span class="vc-badge-yes">&#10003; Ed25519 signed in-app updater</span></td>
              <td class="vc-badge-yes">&#10003; Signed updates</td>
            </tr>
            <tr>
              <td><strong>Where to get help</strong></td>
              <td class="col-vc"><span class="vc-badge-yes">&#10003; Discord community (discord.gg/vicecustom)</span></td>
              <td class="vc-badge-yes">&#10003; Discord (discord.gg/savegarage)</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div style="text-align:center;margin-top:26px;" class="vc-reveal">
        <a class="vc-btn vc-btn-lagoon" href="/compare.php">See full comparison &amp; switching guide</a>
      </div>
    </div>
  </section>

  <!-- ==================== LIVE GITHUB RELEASES & CHANGELOG ==================== -->
  <section class="vc-section vc-section-alt" id="releases">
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
              <span class="vc-pill green" style="margin-bottom:8px;">Linux x64 (openSUSE, Ubuntu, Fedora, Steam Deck)</span>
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

        <?php if ($shaText !== ''): ?>
        <div style="margin-top:16px;">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;">
            <small class="vc-muted" style="font-weight:700;text-transform:uppercase;letter-spacing:0.1em;">SHA256SUMS.txt (<?= vc_e($latest['tag'] ?? '') ?>)</small>
            <button class="vc-btn vc-btn-sm vc-btn-glass" type="button" data-copy-target="vc-latest-sha">Copy</button>
          </div>
          <pre id="vc-latest-sha" class="vc-sha-box"><?= vc_e($shaText) ?></pre>
        </div>
        <?php endif; ?>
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
              Stuck on something? Come hang out in <?= vc_e($discord['name'] ?? 'Vice Customs') ?>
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
            <input class="vc-input" type="number" min="1" max="500" placeholder="Custom $" data-tip-custom style="width:118px;padding:8px 12px;font-size:16px;">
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
        <h2>GTA 6 &amp; GTA VI Save Editor FAQ</h2>
      </div>

      <div class="vc-faq vc-reveal">
        <details open>
          <summary>Does Vice Custom work on both PS5 and Xbox Series X|S?</summary>
          <p>Yes. Vice Custom edits GTA 6 (GTA VI) story saves for <a href="/ps5-gta-6-save-editor">PS5 over home Wi-Fi Data Transfer</a>, <a href="/xbox-gta-6-save-editor">Xbox Series X|S via the Windows Xbox app</a>, VIctory, and Whiplash. You can switch between PS5 and Xbox anytime from the top bar.</p>
        </details>
        <details>
          <summary>Why use Vice Custom instead of Save Garage?</summary>
          <p>Vice Custom builds on Save Garage's open-source GPL v3 code, and changes some of its layout and workflow. Save Garage already has a Windows installer, a macOS app notarised by Apple, a Linux build, magazine styles, a live GarlicSaves queue view, a one-click Windows Firewall fix and its own Discord. Vice Custom adds a PS5/Xbox toggle on every screen, Streamer Mode and a dated Recent Saves list, with support at discord.gg/vicecustom.</p>
        </details>
        <details>
          <summary>Will I lose my Save Garage PS5 pairing or backups if I switch?</summary>
          <p>Nope. The first time you open Vice Custom, it copies over your existing Save Garage pairings and backups automatically and leaves your original Save Garage folder untouched.</p>
        </details>
        <details>
          <summary>Why does Vice Custom run as a desktop app instead of a website save editor?</summary>
          <p>Real GTA 6 saves on PS5, Xbox Series X|S, VIctory, and Whiplash are encrypted binary files (not raw JSON) and need direct local network ports and full checksum/container handling. Running the desktop app on Windows, macOS, or Linux keeps your saves in the proper format, protects your privacy, and unlocks full 3D garage/outfit modding and direct console transfers.</p>
        </details>
        <details>
          <summary>Does Vice Custom run on macOS (Mac) and Linux / Steam Deck?</summary>
          <p>Yes! Download the <strong>macOS Universal ZIP</strong> (Apple Silicon M1-M4 &amp; Intel, with signed auto-updates) or Apple Silicon <code>.dmg</code>, or the self-contained <strong>Linux x64 / Steam Deck</strong> <code>.tar.gz</code> bundle from <a href="/releases.php">Downloads &amp; Releases</a>. PS5 Wi-Fi transfers and local Xbox/VIctory/Whiplash/JSAV editing work across Windows, macOS, and Linux (Xbox Cloud sync requires Windows' Xbox app).</p>
        </details>
        <details>
          <summary>How does Vice Custom's Priority Relay work, and where do my saves go?</summary>
          <p><code>vicecustom.net/relay</code> is a lightweight PHP relay that forwards PS5 save decrypt/encrypt/resign and PPR transfer-key requests (including your save file and PSN Account ID) over HTTPS to <strong>GarlicSaves' paid Service API</strong> using Vice Custom's pooled Service API keys (40 concurrent save slots + unlimited PPR), so you don't need your own GarlicSaves sign-in. Save files are forwarded transiently and are never stored on <code>vicecustom.net</code>. You can turn the Priority Relay off anytime under <strong>Sign in &rarr; Advanced options</strong> in the app to talk directly to GarlicSaves with your own account or use your own LAN jailbroken PS5.</p>
        </details>
        <details>
          <summary>Is Vice Custom open source and safe to use?</summary>
          <p>Yes. All the source code is public on GitHub under GPL v3 with no trackers, ads, or keyloggers. Every release includes SHA256SUMS.txt and an Ed25519 signature that the updater verifies automatically.</p>
        </details>
      </div>
    </div>
  </section>
</main>

<?php vc_render_footer($gh); ?>
