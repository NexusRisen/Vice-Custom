<?php
declare(strict_types=1);

require_once __DIR__ . '/includes/layout.php';

$gh = vc_github_releases();
$discord = vc_discord_stats();
$garlic = vc_garlic_stats();
$garlicUi = vc_garlic_ui($garlic);
$latest = $gh['latest'];
$version = $latest['version'] ?? VC_FALLBACK_VERSION;

$breadcrumbs = [
    ['name' => 'Home', 'url' => '/'],
    ['name' => 'Support & Troubleshooting', 'url' => '/support.php'],
];

$schema = json_encode([
    '@context' => 'https://schema.org',
    '@type' => 'FAQPage',
    'mainEntity' => [
        [
            '@type' => 'Question',
            'name' => 'Why did my PS5 GTA 6 save download fail when the GarlicSaves queue hit 0 or say late transfer keys?',
            'acceptedAnswer' => [
                '@type' => 'Answer',
                'text' => 'Sony PS5 firmware closes port 1004 if the Data Transfer handshake sits idle for 30 to 60 seconds. When keys arrive late, Vice Custom tells you directly that nothing needs to be deleted on your PS5. Try again when the queue drops below 25, toggle a Priority Donor key, or point to a Local Exploited PS5 Worker.',
            ],
        ],
        [
            '@type' => 'Question',
            'name' => 'How do I fix WinError 10054 or CE-112025-1 when connecting PS5 to Vice Custom?',
            'acceptedAnswer' => [
                '@type' => 'Answer',
                'text' => 'Put your PC and PS5 on the same home Wi-Fi or router (no VPN or guest network), set your Windows network profile to Private, and click Allow Vice Custom through Windows Firewall inside the app to open TCP 1004-1005 and UDP 1006. Virtual adapters (WSL, VMware, link-local) are skipped automatically.',
            ],
        ],
        [
            '@type' => 'Question',
            'name' => 'How do I fix CE-120064-3 when sending an edited GTA 6 save back to PS5?',
            'acceptedAnswer' => [
                '@type' => 'Answer',
                'text' => 'PS5 Data Transfer will not overwrite an existing GTA VI save on console storage. First verify you have a backup copy in PS Plus cloud, USB, or Vice Custom (never delete your only save), delete your current GTA VI save under PS5 Settings -> Saved Data (PS5) -> Console Storage, then open Data Transfer again without pressing the PS5 power button.',
            ],
        ],
        [
            '@type' => 'Question',
            'name' => 'Why does Vice Custom warn about wardrobe edits during Chapter 5 ("Bird in the Hand")?',
            'acceptedAnswer' => [
                '@type' => 'Answer',
                'text' => 'Changing outfits during Chapter 5 ("Bird in the Hand") can block scripted mission progression in GTA VI. Vice Custom automatically warns you on Chapter 5 saves so you can finish the chapter before changing outfits.',
            ],
        ],
        [
            '@type' => 'Question',
            'name' => 'Can I open Vice Custom from my phone/tablet or cache 3D models locally on disk?',
            'acceptedAnswer' => [
                '@type' => 'Answer',
                'text' => 'Yes. Click Open on another device in the footer to scan an offline local SVG QR code from any phone or tablet on your home Wi-Fi. To keep 3D vehicle and wardrobe models cached on disk for faster repeat loads and offline viewing, add "models3d": {"cache": true} to config.json.',
            ],
        ],
    ],
], JSON_UNESCAPED_SLASHES);

vc_render_head([
    'gh' => $gh,
    'discord' => $discord,
    'active' => 'support',
    'path' => '/support.php',
    'title' => 'GTA VI Save Editor Help, PS5 Fixes & Discord Support - Vice Custom',
    'description' => 'Get help with Vice Custom GTA VI Save Editor on discord.gg/vicecustom, check live GarlicSaves queue status, and fix PS5 CE-112025-1, CE-120064-3, late transfer keys, Chapter 5 wardrobe warnings, and WinError 10054 Firewall issues.',
    'keywords' => 'GTA 6 save editor help, Vice Custom Discord, PS5 CE-112025-1 fix, CE-120064-3 GTA 6, GarlicSaves queue status, GTA VI save editor troubleshooting',
    'breadcrumbs' => $breadcrumbs,
    'schema' => $schema,
]);
?>

<main class="vc-section" style="padding-top:34px;">
  <div class="vc-wrap">
    <?php vc_render_breadcrumbs($breadcrumbs); ?>
    <div class="vc-sec-head">
      <div class="vc-kicker">Need a hand?</div>
      <h1 style="font-family:'Archivo',sans-serif;font-size:clamp(2rem,4vw,3.05rem);margin:0 0 12px;">
        GTA 6 Save Editor <span class="vc-text-lagoon">Support &amp; Fixes</span>
      </h1>
      <p>We handle all Vice Custom help in our Discord server (no email support) and on GitHub Issues.</p>
    </div>

    <div class="vc-grid-2" style="margin-bottom:34px;">
      <div class="vc-discord-banner">
        <div>
          <span class="vc-pill" style="background:rgba(88,101,242,0.28);color:#dce1ff;margin-bottom:14px;">
            <span class="vc-dot"></span> <?= (int)($discord['online'] ?? 0) ?> online &middot; <?= (int)($discord['members'] ?? 0) ?> members
          </span>
          <h2 style="font-family:'Archivo',sans-serif;font-size:1.8rem;margin:0 0 12px;">Join Vice Custom Discord</h2>
          <p class="vc-muted" style="margin:0 0 20px;">
            Hop in if your PS5 won't pair, you want to share custom garage builds or outfits, or you ran into a bug. Quick reminder: never attach an encrypted save file publicly since it holds your PlayStation account ID.
          </p>
        </div>
        <div style="display:flex;gap:12px;flex-wrap:wrap;">
          <a class="vc-btn vc-btn-lg vc-btn-discord" href="<?= vc_e(VC_DISCORD_URL) ?>" target="_blank" rel="noopener noreferrer">Open discord.gg/vicecustom</a>
          <a class="vc-btn vc-btn-lg vc-btn-glass" href="<?= vc_e(VC_GITHUB_ISSUES_URL) ?>" target="_blank" rel="noopener noreferrer">GitHub Issues</a>
        </div>
      </div>

      <div class="vc-card glow-cyan">
        <span class="vc-pill cyan" style="margin-bottom:12px;">Live Check</span>
        <h2 style="font-family:'Archivo',sans-serif;font-size:1.6rem;margin:0 0 10px;">GarlicSaves Free &amp; Priority Queue</h2>
        <p class="vc-muted" style="font-size:0.92rem;margin:0 0 18px;">
          Vice Custom uses <strong>GarlicSaves Free by default</strong> and automatically detects the moment GarlicSaves opens or pauses its free queue. If free is closed or busy, you can wait for it to reopen or optionally toggle your own Priority Donor key in 1 click:
        </p>
        <div class="vc-grid-2" style="gap:12px;">
          <div class="vc-stat-tile">
            <div class="vc-stat-k">Free Queue (Default)</div>
            <div class="vc-stat-v" id="vc-live-free-q" style="<?= $garlicUi['color'] !== '' ? 'color:' . vc_e($garlicUi['color']) . ';' : '' ?>"><?= vc_e($garlicUi['free_value']) ?></div>
            <div class="vc-stat-sub" id="vc-live-free-sub"><?= vc_e($garlicUi['free_sub']) ?></div>
          </div>
          <div class="vc-stat-tile">
            <div class="vc-stat-k">Workers Online</div>
            <div class="vc-stat-v vc-text-lagoon" id="vc-live-workers"><?= vc_e($garlicUi['workers_value']) ?></div>
            <div class="vc-stat-sub" id="vc-live-prio-sub"><?= vc_e($garlicUi['prio_sub']) ?></div>
          </div>
        </div>
      </div>
    </div>

    <!-- Common Fixes -->
    <div class="vc-grid-3" style="margin-bottom:38px;">
      <div class="vc-card">
        <h3>Download failed / Late transfer keys</h3>
        <p>Sony's PS5 firmware closes port 1004 if the handshake sits idle (~30-60s). When GarlicSaves keys arrive late, Vice Custom tells you directly that <strong>nothing needs to be deleted on your PS5</strong>. Retry when the queue drops, toggle Priority, or point to a Local Exploited PS5 Worker.</p>
      </div>
      <div class="vc-card">
        <h3>WinError 10054, Firewall &amp; Multi-NIC pairing</h3>
        <p>Put your PC and PS5 on the same home Wi-Fi/router (virtual WSL, VMware, and link-local adapters are skipped automatically), click <strong>Allow Vice Custom through Windows Firewall</strong> inside the app (TCP 1004-1005 &amp; UDP 1006), and leave your PS5 awake on the home screen.</p>
      </div>
      <div class="vc-card">
        <h3>macOS &amp; Linux (openSUSE, Ubuntu, Fedora) PS5 setup</h3>
        <p><strong>macOS:</strong> Right-click <code>Start Vice Custom.command</code> &rarr; <strong>Open</strong> once and allow Local Network access. <strong>Linux / openSUSE / Steam Deck:</strong> run <code>./setup-ps5-ports.sh</code> (configures <code>sysctl</code> + <code>firewall-cmd</code> on openSUSE/Fedora or <code>ufw</code> on Ubuntu/Debian). See our <a href="/ps5-gta-6-save-editor">PS5 Guide</a>.</p>
      </div>
      <div class="vc-card">
        <h3>Don't delete your only PS5 save &amp; Hardened Undo</h3>
        <p>PS5 Data Transfer requires deleting the current slot on Console Storage before Send Back — always make sure you have a safe backup copy first (PS Plus cloud, USB, or Vice Custom). If you ever undo, hardened <strong>Send the originals, keep my edits</strong> verifies the backup copy before touching your edited save.</p>
      </div>
      <div class="vc-card">
        <h3>Chapter 5 ("Bird in the Hand") wardrobe warning</h3>
        <p>Changing Lucia's or Jason's outfit during Chapter 5 ("Bird in the Hand") can stall a mission trigger in-game. Vice Custom flags Chapter 5 saves automatically so you can finish that chapter first — and also includes <strong>Stuck Story Missions</strong> recovery if you hit a progression lock.</p>
      </div>
      <div class="vc-card">
        <h3>Phone/Tablet LAN QR &amp; On-Disk 3D Cache</h3>
        <p>Use the offline SVG QR code in the footer (<strong>Open on another device</strong>) to edit from your phone or tablet on home Wi-Fi, or approve GarlicSaves sign-in by QR. For faster repeat 3D views &amp; offline browsing, add <code>"models3d": {"cache": true}</code> to <code>config.json</code>.</p>
      </div>
    </div>

    <!-- Tips Widget -->
    <div class="vc-tip-box" data-tip-widget style="max-width:760px;margin:0 auto;">
      <span class="vc-pill gold" style="margin-bottom:12px;">Optional Tips</span>
      <h2 style="font-family:'Archivo',sans-serif;font-size:1.75rem;margin:0 0 10px;">Support NexusRisen</h2>
      <p class="vc-muted" style="margin:0 0 16px;">Vice Custom is always free. If you want to toss a tip toward NexusRisen for hosting and updates (separate from Save Garage / NotHGM), you can use PayPal or card below.</p>

      <div class="vc-seg">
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
      <div data-tip-summary style="font-size:0.86rem;color:var(--gold);font-weight:700;margin-bottom:14px;">$10 USD one-time tip directly to NexusRisen</div>
      <div style="display:flex;flex-wrap:wrap;gap:10px;">
        <a class="vc-btn vc-btn-sunset" data-tip-paypal href="<?= vc_e(VC_PAYPAL_BASE) ?>" target="_blank" rel="noopener noreferrer">PayPal / Venmo</a>
        <a class="vc-btn vc-btn-lagoon" data-tip-card href="<?= vc_e(VC_STRIPE_KOFI_URL) ?>" target="_blank" rel="noopener noreferrer">Card / Apple Pay / Google Pay</a>
      </div>
    </div>
  </div>
</main>

<?php vc_render_footer($gh); ?>
