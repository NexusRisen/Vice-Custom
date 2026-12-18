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
            'name' => 'Why did my PS5 GTA 6 save download fail when the GarlicSaves queue hit 0?',
            'acceptedAnswer' => [
                '@type' => 'Answer',
                'text' => 'Sony PS5 firmware closes port 1004 if the Data Transfer handshake sits idle for 30 to 60 seconds. If GarlicSaves free queue takes over 2 minutes during rush hour, try again when the queue drops below 25, use a Priority key, or point to a local jailbroken PS5.',
            ],
        ],
        [
            '@type' => 'Question',
            'name' => 'How do I fix WinError 10054 or CE-112025-1 when connecting PS5 to Vice Custom?',
            'acceptedAnswer' => [
                '@type' => 'Answer',
                'text' => 'Put your PC and PS5 on the same home Wi-Fi or router (no VPN or guest network), set your Windows network profile to Private, and click Allow Vice Custom through Windows Firewall inside the app to open TCP 1004-1005 and UDP 1006.',
            ],
        ],
        [
            '@type' => 'Question',
            'name' => 'How do I fix CE-120064-3 when sending an edited GTA 6 save back to PS5?',
            'acceptedAnswer' => [
                '@type' => 'Answer',
                'text' => 'PS5 Data Transfer will not overwrite an existing GTA VI save on console storage. Delete your current GTA VI save under PS5 Settings -> Saved Data (PS5) -> Console Storage first, then open Data Transfer again without pressing the PS5 power button.',
            ],
        ],
    ],
], JSON_UNESCAPED_SLASHES);

vc_render_head([
    'gh' => $gh,
    'discord' => $discord,
    'active' => 'support',
    'path' => '/support.php',
    'title' => 'GTA 6 & GTA VI Save Editor Help, PS5 Fixes & Discord Support - Vice Custom',
    'description' => 'Get help with Vice Custom GTA 6 / GTA VI Save Editor on discord.gg/vicecustom, check live GarlicSaves queue status, and fix PS5 CE-112025-1, CE-120064-3, and WinError 10054 Firewall issues.',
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
        <h3>Download failed right when queue hit 0</h3>
        <p>Sony's PS5 firmware closes port 1004 if the handshake sits idle too long (~30-60s). When GarlicSaves takes 2+ minutes in rush hour, your PS5 hangs up before the key arrives. Try again when the queue drops, use Priority, or point to a local jailbroken PS5.</p>
      </div>
      <div class="vc-card">
        <h3>WinError 10054 or Firewall block</h3>
        <p>Make sure your PC and PS5 are on the same home Wi-Fi or router, click <strong>Allow Vice Custom through Windows Firewall</strong> inside the app (opens TCP 1004-1005 &amp; UDP 1006), and leave your PS5 awake on the home screen.</p>
      </div>
      <div class="vc-card">
        <h3>macOS &amp; Linux (openSUSE, Ubuntu, Fedora) PS5 setup</h3>
        <p><strong>macOS:</strong> Right-click <code>Start Vice Custom.command</code> &rarr; <strong>Open</strong> once and allow Local Network access. <strong>Linux / openSUSE / Steam Deck:</strong> run <code>./setup-ps5-ports.sh</code> (configures <code>sysctl</code> + <code>firewall-cmd</code> on openSUSE/Fedora or <code>ufw</code> on Ubuntu/Debian). See our <a href="/ps5-gta-6-save-editor">PS5 Guide</a>.</p>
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
