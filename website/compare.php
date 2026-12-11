<?php
declare(strict_types=1);

require_once __DIR__ . '/includes/layout.php';

$gh = vc_github_releases();
$discord = vc_discord_stats();
$latest = $gh['latest'];
$version = $latest['version'] ?? VC_FALLBACK_VERSION;
$installerUrl = $latest['installer']['url'] ?? VC_GITHUB_RELEASES_URL;
$macosUrl = $latest['macos']['url'] ?? VC_GITHUB_RELEASES_URL;
$linuxUrl = $latest['linux']['url'] ?? VC_GITHUB_RELEASES_URL;

$breadcrumbs = [
    ['name' => 'Home', 'url' => '/'],
    ['name' => 'Vice Custom vs Save Garage', 'url' => '/compare.php'],
];

$schema = json_encode([
    '@context' => 'https://schema.org',
    '@type' => 'FAQPage',
    'mainEntity' => [
        [
            '@type' => 'Question',
            'name' => 'What is the best Save Garage alternative for GTA 6 / GTA VI?',
            'acceptedAnswer' => [
                '@type' => 'Answer',
                'text' => 'Vice Custom is a free, open-source Save Garage alternative built on NotHGM\'s GPL v3 engine. It adds a standalone Windows .EXE and Setup installer, native macOS and Linux/openSUSE builds, a 1-click PS5 | Xbox console switcher, Streamer Mode, 28 WAiNK Magazine styles, persistent Save & dated Recent Saves, live GarlicSaves queue tracking, and Discord support.',
            ],
        ],
        [
            '@type' => 'Question',
            'name' => 'Will Vice Custom keep my Save Garage PS5 pairings and backups?',
            'acceptedAnswer' => [
                '@type' => 'Answer',
                'text' => 'Yes. On first launch, Vice Custom automatically imports your existing Save Garage pairings and save backups while leaving your original Save Garage folder untouched.',
            ],
        ],
    ],
], JSON_UNESCAPED_SLASHES);

vc_render_head([
    'gh' => $gh,
    'discord' => $discord,
    'active' => 'compare',
    'path' => '/compare.php',
    'title' => 'Vice Custom vs Save Garage - Best Free GTA 6 & GTA VI Save Editor Alternative',
    'description' => 'Side-by-side comparison of Vice Custom vs Save Garage for GTA 6 and GTA VI story saves. Compare Windows .EXE packaging, macOS & Linux/openSUSE builds, 1-click PS5/Xbox switching, Streamer Mode, 28 WAiNK Magazine styles, and dated Recent Saves.',
    'keywords' => 'Save Garage alternative, Vice Custom vs Save Garage, SaveGarage competitor, GTA 6 save editor comparison, GTA VI save editor Windows app, best GTA 6 save editor',
    'breadcrumbs' => $breadcrumbs,
    'schema' => $schema,
]);
?>

<main class="vc-section" style="padding-top:34px;">
  <div class="vc-wrap">
    <?php vc_render_breadcrumbs($breadcrumbs); ?>
    <div class="vc-sec-head center">
      <div class="vc-kicker gold">Side-by-side</div>
      <h1 style="font-family:'Archivo',sans-serif;font-size:clamp(2.1rem,4.2vw,3.25rem);margin:0 0 14px;">
        <span class="vc-text-sunset">Vice Custom</span> vs Save Garage
      </h1>
      <p>
        Vice Custom started from NotHGM's open-source Save Garage under GNU GPL v3, then focused on fixing everyday annoyances - turning it into a real cross-platform desktop app for Windows, macOS, and Linux with Discord support.
      </p>
    </div>

    <div class="vc-grid-3" style="margin-bottom:38px;">
      <div class="vc-card glow-pink">
        <div class="vc-card-icon">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><rect x="2" y="3" width="20" height="14" rx="2"/><line x1="8" y1="21" x2="16" y2="21"/><line x1="12" y1="17" x2="12" y2="21"/></svg>
        </div>
        <h3>A real Windows .EXE</h3>
        <p>No black console windows, no <code>.bat</code> files, and no losing track of a browser tab. Just double-click ViceCustom.exe and it opens cleanly in its own window.</p>
      </div>
      <div class="vc-card glow-cyan">
        <div class="vc-card-icon cyan">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>
        </div>
        <h3>Priority relay &amp; queue fixes</h3>
        <p>Built-in Vice Custom Priority Relay (40 concurrent save slots + unlimited PPR key derivation) that runs first by default with no GarlicSaves sign-in needed, live Priority queue &amp; worker count right in the top bar, and 1-click Firewall setup.</p>
      </div>
      <div class="vc-card">
        <div class="vc-card-icon discord">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/></svg>
        </div>
        <h3>Keeps your Save Garage setup</h3>
        <p>Already paired your PS5 in Save Garage? Vice Custom copies your existing pairing and backups automatically on first launch and leaves your Save Garage folder alone.</p>
      </div>
    </div>

    <div class="vc-compare-wrap" style="margin-bottom:38px;">
      <table class="vc-compare-table">
        <thead>
          <tr>
            <th>What's different</th>
            <th class="col-vc">Vice Custom v<?= vc_e($version) ?></th>
            <th>Save Garage</th>
          </tr>
        </thead>
        <tbody>
          <tr><td><strong>Desktop builds</strong></td><td class="col-vc"><span class="vc-badge-yes">&#10003; Windows .EXE + Setup.exe, macOS Universal ZIP &amp; Apple Silicon DMG, Linux x64 tar.gz</span></td><td class="vc-badge-yes">&#10003; Windows installer (desktop app), macOS desktop app (.dmg, notarised by Apple), browser zips for Windows &amp; macOS, Linux x64 tar.gz</td></tr>
          <tr><td><strong>PS5 / Xbox Switcher</strong></td><td class="col-vc"><span class="vc-badge-yes">&#10003; 1-click PS5 | Xbox toggle on every screen</span></td><td class="vc-badge-no">Separate navigation flow</td></tr>
          <tr><td><strong>WAiNK Magazine Styles</strong></td><td class="col-vc"><span class="vc-badge-yes">&#10003; Unlock all 28 magazine beards, hair &amp; makeup</span></td><td class="vc-badge-no">Not included</td></tr>
          <tr><td><strong>Dated Recent Saves &amp; Downloads</strong></td><td class="col-vc"><span class="vc-badge-yes">&#10003; Persistent Save button + dated archive on save &amp; PS5/Xbox send</span></td><td class="vc-badge-no">No dated Downloads archive</td></tr>
          <tr><td><strong>Streamer Mode (Desktop App)</strong></td><td class="col-vc"><span class="vc-badge-yes">&#10003; Blurs undressed 3D models &amp; PSN/Xbox IPs in Windows app</span></td><td class="vc-badge-no">Not included</td></tr>
          <tr><td><strong>Look &amp; layout</strong></td><td class="col-vc"><span class="vc-badge-yes">&#10003; Redesigned UI (desktop + phone friendly)</span></td><td class="vc-badge-no">Standard dark web layout</td></tr>
          <tr><td><strong>GarlicSaves Queue Tracker</strong></td><td class="col-vc"><span class="vc-badge-yes">&#10003; Live worker count + queue status</span></td><td class="vc-badge-no">No live queue panel</td></tr>
          <tr><td><strong>Windows Firewall Check</strong></td><td class="col-vc"><span class="vc-badge-yes">&#10003; Non-admin fallback + Setup checkbox</span></td><td class="vc-badge-no">PowerShell check only</td></tr>
          <tr><td><strong>Save &amp; Send back</strong></td><td class="col-vc"><span class="vc-badge-yes">&#10003; Direct button in the editor bar</span></td><td class="vc-badge-no">Separate multi-step screen</td></tr>
          <tr><td><strong>PS5 Decrypt &amp; Transfer</strong></td><td class="col-vc"><span class="vc-badge-yes">&#10003; Vice Custom Priority Relay (40 concurrent slots + unlimited PPR), GarlicSaves, or LAN jailbroken PS5</span></td><td class="vc-badge-yes">&#10003; Uses GarlicSaves or your own LAN jailbroken PS5, plus Save Garage's own backup service if GarlicSaves is down or slow</td></tr>
          <tr><td><strong>Support</strong></td><td class="col-vc"><span class="vc-badge-yes">&#10003; Discord (discord.gg/vicecustom)</span></td><td class="vc-badge-yes">&#10003; Discord (discord.gg/savegarage)</td></tr>
          <tr><td><strong>Price &amp; License</strong></td><td class="col-vc"><span class="vc-badge-yes">&#10003; Free &middot; GNU GPL v3</span></td><td class="vc-badge-yes">&#10003; Free &middot; GNU GPL v3</td></tr>
        </tbody>
      </table>
    </div>

    <div class="vc-card" style="text-align:center;padding:34px;">
      <h2 style="font-family:'Archivo',sans-serif;font-size:1.8rem;margin:0 0 10px;">Want to give it a spin?</h2>
      <p class="vc-muted" style="max-width:580px;margin:0 auto 22px;">
        Download the free signed desktop app for Windows, macOS, or Linux right now.
      </p>
      <div style="display:flex;justify-content:center;gap:12px;flex-wrap:wrap;">
        <a class="vc-btn vc-btn-lg vc-btn-sunset" href="<?= vc_e($installerUrl) ?>">Download for Windows</a>
        <a class="vc-btn vc-btn-lg vc-btn-lagoon" href="<?= vc_e($macosUrl) ?>">Download for macOS</a>
        <a class="vc-btn vc-btn-lg vc-btn-glass" href="<?= vc_e($linuxUrl) ?>">Download for Linux</a>
        <a class="vc-btn vc-btn-lg vc-btn-discord" href="<?= vc_e(VC_DISCORD_URL) ?>" target="_blank" rel="noopener noreferrer">Join Discord</a>
      </div>
    </div>
  </div>
</main>

<?php vc_render_footer($gh); ?>
