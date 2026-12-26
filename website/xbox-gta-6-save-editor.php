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
    ['name' => 'GTA 6 Save Editor', 'url' => '/gta-6-save-editor'],
    ['name' => 'Xbox Series, VODKA, VIctory & Whiplash Guide', 'url' => '/xbox-gta-6-save-editor'],
];

$schema = json_encode([
    '@context' => 'https://schema.org',
    '@graph' => [
        [
            '@type' => 'HowTo',
            'name' => 'How to Edit a GTA VI Save on Xbox Series X|S with Vice Custom',
            'description' => 'Guide to syncing, editing, backing up, and uploading GTA 6 (GTA VI) Xbox Series X|S cloud saves, VODKA saves, VIctory export ZIPs, and Whiplash saves in Vice Custom.',
            'image' => VC_BASE_URL . '/assets/screens/console-connect.png?v=1167',
            'totalTime' => 'PT8M',
            'tool' => [
                ['@type' => 'HowToTool', 'name' => 'Vice Custom Desktop App (v' . $version . ')'],
                ['@type' => 'HowToTool', 'name' => 'Windows Xbox app signed in to your Xbox account'],
            ],
            'step' => [
                [
                    '@type' => 'HowToStep',
                    'position' => 1,
                    'name' => 'Save and close GTA VI completely on Xbox',
                    'text' => 'Save your story progress on Xbox Series X|S, quit GTA VI fully from the Xbox guide, and wait about a minute so your Xbox finishes syncing to cloud storage.',
                ],
                [
                    '@type' => 'HowToStep',
                    'position' => 2,
                    'name' => 'Switch Vice Custom to Xbox mode',
                    'text' => 'Sign in to the official Xbox app on your Windows PC, open Vice Custom, and click Xbox in the top-bar PS5 | Xbox switcher.',
                ],
                [
                    '@type' => 'HowToStep',
                    'position' => 3,
                    'name' => 'Download your Xbox cloud saves',
                    'text' => 'Tick the experimental Xbox checkbox, click Check Xbox account -> Use this account, and click Download saves.',
                ],
                [
                    '@type' => 'HowToStep',
                    'position' => 4,
                    'name' => 'Edit and send back to Xbox Cloud',
                    'text' => 'Make your edits (money, BuckMe, garage cars assignable to Shared/Jason/Lucia, custom plates, NPC Swap, 3D Body Sliders, NPC chains & eye colour, 28 WAiNK Magazine styles, outfits, weapons, completion) and click Save & Send to Xbox. Vice Custom backs up your originals first, uploads only changed slots, verifies readback, and archives a dated copy in Recent Saves.',
                ],
            ],
        ],
        [
            '@type' => 'FAQPage',
            'mainEntity' => [
                [
                    '@type' => 'Question',
                    'name' => 'Does Vice Custom store my Xbox password or Microsoft login?',
                    'acceptedAnswer' => [
                        '@type' => 'Answer',
                        'text' => 'No. Vice Custom uses the Windows Xbox app sign-in directly against Microsoft endpoints (profile.xboxlive.com, titlehub.xboxlive.com, titlestorage.xboxlive.com) and never stores your password or login token.',
                    ],
                ],
                [
                    '@type' => 'Question',
                    'name' => 'Can I switch between PS5 and Xbox saves in the same Vice Custom app?',
                    'acceptedAnswer' => [
                        '@type' => 'Answer',
                        'text' => 'Yes. Vice Custom includes a permanent PS5 | Xbox toggle in the top bar on every screen on Windows so you can switch consoles anytime.',
                    ],
                ],
                [
                    '@type' => 'Question',
                    'name' => 'Does Vice Custom also support VODKA, VIctory, and Whiplash GTA 6 saves?',
                    'acceptedAnswer' => [
                        '@type' => 'Answer',
                        'text' => 'Yes. Click Open a save on this computer in the Vice Custom desktop app (Windows, macOS, or Linux) to open VODKA saves, VIctory F1 export ZIPs, Whiplash 7952987A backups, Xbox folders, or decrypted JSAV files cleanly.',
                    ],
                ],
            ],
        ],
    ],
], JSON_UNESCAPED_SLASHES);

vc_render_head([
    'gh' => $gh,
    'discord' => $discord,
    'active' => 'guides',
    'path' => '/xbox-gta-6-save-editor',
    'title' => 'Xbox Series X|S, VODKA, VIctory & Whiplash GTA 6 Save Editor Guide | Vice Custom',
    'description' => 'Edit GTA VI story saves on Xbox Series X|S via Xbox Cloud, plus VODKA saves, VIctory F1 ZIPs, and Whiplash 7952987A backups. Switch between Xbox and PS5 in 1 click inside Vice Custom.',
    'keywords' => 'Xbox GTA 6 save editor, Xbox Series X GTA VI save editor, GTA 6 Xbox cloud save editor, VODKA save editor, VIctory save editor, Whiplash save editor, GTA 6 PC save editor, Vice Custom Xbox',
    'og_image' => VC_BASE_URL . '/assets/screens/console-connect.png?v=1167',
    'og_image_width' => 1440,
    'og_image_height' => 900,
    'og_image_alt' => 'Vice Custom Xbox Series X|S and PS5 GTA 6 Save Editor',
    'breadcrumbs' => $breadcrumbs,
    'schema' => $schema,
]);
?>

<main class="vc-section" style="padding-top:34px;">
  <div class="vc-wrap">
    <?php vc_render_breadcrumbs($breadcrumbs); ?>

    <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:flex-end;gap:20px;margin-bottom:32px;">
      <div style="max-width:760px;">
        <div class="vc-kicker" style="color:var(--green);">Xbox Series X|S &middot; VODKA &middot; VIctory &middot; Whiplash</div>
        <h1 style="font-family:'Archivo',sans-serif;font-size:clamp(2.05rem,4.2vw,3.15rem);line-height:1.06;margin:0 0 12px;">
          Xbox &amp; PC <span class="vc-text-sunset">GTA 6 Save Editor</span>
        </h1>
        <p class="vc-muted" style="margin:0;font-size:1.01rem;">
          Sync and edit <strong>Xbox Series X|S</strong> GTA 6 (GTA VI) story saves straight through the official Windows Xbox app, or load <strong>VODKA</strong>, <strong>VIctory F1 ZIPs</strong>, <strong>Whiplash <code>7952987A</code></strong> backups, and decrypted <code>JSAV</code> files locally.
        </p>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:10px;">
        <a class="vc-btn vc-btn-sunset" href="<?= vc_e($installerUrl) ?>">Download for Windows</a>
        <a class="vc-btn vc-btn-lagoon" href="<?= vc_e($macosUrl) ?>">Download for macOS</a>
        <a class="vc-btn vc-btn-glass" href="<?= vc_e($linuxUrl) ?>">Download for Linux</a>
      </div>
    </div>

    <!-- 4-Step Xbox Cloud Walkthrough -->
    <div class="vc-sec-head">
      <div class="vc-kicker cyan">Xbox Series X|S Cloud (Windows)</div>
      <h2>How to Edit Xbox GTA 6 Cloud Saves</h2>
      <p>Community-tested on real Xbox Series X and Series S consoles. You can jump between <strong>PS5</strong> and <strong>Xbox</strong> anytime using the top-bar console switcher.</p>
    </div>

    <div class="vc-grid-2" style="margin-bottom:38px;">
      <div class="vc-step-card">
        <div class="vc-step-num">1</div>
        <div>
          <h3>Save &amp; fully close GTA VI on Xbox</h3>
          <p>Make a manual save inside GTA 6 on your Xbox Series X|S, quit the game completely from the Xbox guide, and wait about 1 minute so cloud sync finishes cleanly.</p>
        </div>
      </div>
      <div class="vc-step-card">
        <div class="vc-step-num">2</div>
        <div>
          <h3>Switch to Xbox in Vice Custom</h3>
          <p>Make sure you are signed in to the official <strong>Xbox app</strong> on your Windows PC with the same account. Open Vice Custom and click <strong>Xbox</strong> in the top-bar <code>PS5 | Xbox</code> switcher.</p>
        </div>
      </div>
      <div class="vc-step-card">
        <div class="vc-step-num">3</div>
        <div>
          <h3>Download your cloud save slots</h3>
          <p>Tick the experimental Xbox box, click <strong>Check Xbox account</strong> &rarr; <strong>Use this account</strong>, then click <strong>Download saves</strong> to pull your story slots locally.</p>
        </div>
      </div>
      <div class="vc-step-card">
        <div class="vc-step-num">4</div>
        <div>
          <h3>Edit, Send Back &amp; Keep Dated Backups</h3>
          <p>Edit money, BuckMe, garage cars (assignable to <strong>Shared, Jason, or Lucia</strong>), plates, NPC Swap, 3D Body Sliders, NPC chains &amp; eye colour, 28 WAiNK styles, outfits, and completion, then click <strong>Save &amp; Send to Xbox</strong>. Vice Custom backs up your originals first, verifies readback, and archives a dated copy in <strong>Recent Saves</strong>.</p>
        </div>
      </div>
    </div>

    <!-- Xbox Privacy + VIctory / Whiplash Info -->
    <div class="vc-grid-2" style="margin-bottom:40px;">
      <article class="vc-card glow-cyan">
        <span class="vc-pill green" style="margin-bottom:10px;">Zero Passwords Stored</span>
        <h3>Xbox Privacy &amp; Known Limits</h3>
        <ul class="vc-check-list" style="margin-top:10px;">
          <li>Uses your local Windows Xbox app session directly against Microsoft endpoints (<code>profile.xboxlive.com</code>, <code>titlehub.xboxlive.com</code>, <code>titlestorage.xboxlive.com</code>).</li>
          <li>Vice Custom never sees or stores your Microsoft password or login token.</li>
          <li><strong>Restore backup</strong> puts your original Xbox cloud slots right back if anything looks off.</li>
          <li>Known Xbox limits: 9,999 sticky bombs and storing police vehicles do not work on Xbox yet.</li>
        </ul>
      </article>

      <article class="vc-card">
        <span class="vc-pill pink" style="margin-bottom:10px;">Local Files &amp; PC Formats</span>
        <h3>VODKA, VIctory, Whiplash &amp; Decrypted JSAV</h3>
        <ul class="vc-check-list" style="margin-top:10px;">
          <li>Click <strong>Open a save on this computer</strong> in Vice Custom (Windows, macOS, or Linux) to load <strong>VODKA</strong> saves, <strong>VIctory F1</strong> export ZIPs, <strong>Whiplash <code>7952987A</code></strong> backups, Xbox folders, or decrypted <code>SARCxxxx</code> / <code>memory.dat</code> files.</li>
          <li>Vice Custom does not bundle copyrighted game keys; clicking <strong>Download the key file</strong> fetches and fingerprint-checks <code>gta6_save_tool.py</code> safely.</li>
          <li>Every edit writes in the native save format with automatic original backups, hardened undo rollback, optional on-disk 3D model caching, offline LAN QR access from a phone/tablet, and dated Recent Saves in Downloads.</li>
        </ul>
      </article>
    </div>

    <div class="vc-card" style="text-align:center;padding:32px;">
      <h2 style="font-family:'Archivo',sans-serif;font-size:1.7rem;margin:0 0 10px;">Play on both PS5 and Xbox?</h2>
      <p class="vc-muted" style="max-width:580px;margin:0 auto 20px;">
        Vice Custom lets you switch between PS5 Data Transfer and Xbox Cloud in one click from the top bar without restarting.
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

<?php vc_render_footer($gh, 'guides'); ?>
