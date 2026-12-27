<?php
declare(strict_types=1);

require_once __DIR__ . '/includes/layout.php';

$gh = vc_github_releases();
$discord = vc_discord_stats();
$garlic = vc_garlic_stats();
$garlicUi = vc_garlic_ui($garlic);
$latest = $gh['latest'];
$version = $latest['version'] ?? VC_FALLBACK_VERSION;
$installerUrl = $latest['installer']['url'] ?? VC_GITHUB_RELEASES_URL;
$macosUrl = $latest['macos']['url'] ?? VC_GITHUB_RELEASES_URL;
$linuxUrl = $latest['linux']['url'] ?? VC_GITHUB_RELEASES_URL;

$breadcrumbs = [
    ['name' => 'Home', 'url' => '/'],
    ['name' => 'GTA 6 Save Editor', 'url' => '/gta-6-save-editor'],
    ['name' => 'PS5 GTA 6 Save Editor Guide', 'url' => '/ps5-gta-6-save-editor'],
];

$schema = json_encode([
    '@context' => 'https://schema.org',
    '@graph' => [
        [
            '@type' => 'HowTo',
            'name' => 'How to Edit a GTA VI Story Save on PS5 with Vice Custom',
            'description' => 'Step-by-step guide to downloading, editing, and sending back a GTA 6 (GTA VI) PlayStation 5 story save over home Wi-Fi using Vice Custom and GarlicSaves.',
            'image' => VC_BASE_URL . '/assets/screens/console-connect.png?v=1167',
            'totalTime' => 'PT10M',
            'tool' => [
                ['@type' => 'HowToTool', 'name' => 'Vice Custom Desktop App for Windows, macOS, or Linux (v' . $version . ')'],
                ['@type' => 'HowToTool', 'name' => 'PlayStation 5 with GTA VI on the same home Wi-Fi or LAN'],
                ['@type' => 'HowToTool', 'name' => 'Free GarlicSaves account (with optional Priority Donor key)'],
            ],
            'step' => [
                [
                    '@type' => 'HowToStep',
                    'position' => 1,
                    'name' => 'Install Vice Custom and allow Firewall ports',
                    'text' => 'Install Vice Custom on your Windows, macOS, or Linux computer on the same home network as your PS5. Allow TCP ports 1004-1005 and UDP port 1006 on Private networks (1-click in Windows or ./setup-ps5-ports.sh on Linux).',
                ],
                [
                    '@type' => 'HowToStep',
                    'position' => 2,
                    'name' => 'Connect your PS5 and sign in to GarlicSaves (QR supported)',
                    'text' => 'Click Find my PS5 (or enter your PS5 LAN IP), then complete the one-time GarlicSaves Free sign-in in your browser or by scanning the built-in offline QR code on your phone.',
                ],
                [
                    '@type' => 'HowToStep',
                    'position' => 3,
                    'name' => 'Pair your PS5 once via Data Transfer',
                    'text' => 'Click Start pairing in Vice Custom (virtual/WSL/VMware and link-local adapters are skipped automatically), then on your PS5 open Settings -> System -> System Software -> Data Transfer and pick Vice Custom.',
                ],
                [
                    '@type' => 'HowToStep',
                    'position' => 4,
                    'name' => 'Download your GTA 6 save from PS5',
                    'text' => 'Make a manual save inside GTA VI, return to the PS5 home screen, click Download save in Vice Custom, and hold your PS5 power button for 1 second until it beeps when prompted. Watch progress on the live segmented transfer pipeline.',
                ],
                [
                    '@type' => 'HowToStep',
                    'position' => 5,
                    'name' => 'Edit your save and archive a backup',
                    'text' => 'Edit money, BuckMe balances, garage cars (assignable to Shared, Jason, or Lucia), custom plates, NPC Swap, 3D Body Sliders, NPC chains & eye colour, 28 WAiNK Magazine styles, outfits, weapons, or completion. Use Save file to Recent anytime to store a dated copy.',
                ],
                [
                    '@type' => 'HowToStep',
                    'position' => 6,
                    'name' => 'Keep a backup, delete the old PS5 save, and Send Back',
                    'text' => 'Confirm you have a backup copy (in PS Plus cloud, USB, or Vice Custom), delete the current GTA VI save on PS5 Console Storage (PS5 Data Transfer will not overwrite an existing save), click Save & Send to PS5, then start Data Transfer on PS5 without pressing the PS5 power button.',
                ],
            ],
        ],
        [
            '@type' => 'FAQPage',
            'mainEntity' => [
                [
                    '@type' => 'Question',
                    'name' => 'Do I need a jailbroken PS5 to edit my GTA 6 save with Vice Custom?',
                    'acceptedAnswer' => [
                        '@type' => 'Answer',
                        'text' => 'No. Retail non-jailbroken PS5 consoles work over regular home Wi-Fi using Sony PS5 Data Transfer and a free GarlicSaves account. If you own a local jailbroken PS5, Vice Custom can also open encrypted saves directly.',
                    ],
                ],
                [
                    '@type' => 'Question',
                    'name' => 'Should I press the PS5 power button when sending my edited GTA 6 save back?',
                    'acceptedAnswer' => [
                        '@type' => 'Answer',
                        'text' => 'No! Only press the PS5 power button during Download. During Send Back, Vice Custom answers the "press the power button on the other PS5" step automatically. Pressing your PS5 power button puts it in Rest Mode and stops the transfer.',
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
    'path' => '/ps5-gta-6-save-editor',
    'title' => 'PS5 GTA VI Save Editor - Wi-Fi Transfer, Re-Region & No-Queue Relay | Vice Custom',
    'description' => 'Step-by-step PS5 GTA VI (GTA 6) save editor guide for non-jailbroken retail and jailbroken PS5 consoles. Independent ViceSave PS5 worker server with 3-tier failover, 1-click Re-Region & Account Transfer (PPSA01547 / PPSA38500 / PPSA29660), built-in Hex Studio, and CE-120064-3 / CE-112025-1 fixes.',
    'keywords' => 'PS5 GTA 6 save editor, PS5 GTA VI save editor, GTA 6 PS5 save transfer, re-region GTA 6 PS5 save, transfer GTA 6 save between PSN accounts, GarlicSaves alternative, Save Garage alternative, PS5 Data Transfer save editor, CE-120064-3 GTA 6, CE-112025-1 fix',
    'og_image' => VC_BASE_URL . '/assets/screens/console-connect.png?v=1167',
    'og_image_width' => 1440,
    'og_image_height' => 900,
    'og_image_alt' => 'Vice Custom PS5 GTA 6 Save Editor Console Connect screen',
    'breadcrumbs' => $breadcrumbs,
    'schema' => $schema,
]);
?>

<main class="vc-section" style="padding-top:34px;">
  <div class="vc-wrap">
    <?php vc_render_breadcrumbs($breadcrumbs); ?>

    <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:flex-end;gap:20px;margin-bottom:32px;">
      <div style="max-width:760px;">
        <div class="vc-kicker cyan">PlayStation 5 Guide &middot; Retail &amp; Jailbroken PS5</div>
        <h1 style="font-family:'Archivo',sans-serif;font-size:clamp(2.05rem,4.2vw,3.15rem);line-height:1.06;margin:0 0 12px;">
          PS5 <span class="vc-text-lagoon">GTA VI</span> Save Editor
        </h1>
        <p class="vc-muted" style="margin:0;font-size:1.01rem;">
          Edit your PlayStation 5 GTA 6 story save (<code>PPSA01547</code>, <code>PPSA38500</code>, or <code>PPSA29660</code>) straight over home Wi-Fi or Ethernet without needing a jailbroken console. Works with any retail PS5, a <strong>Windows, macOS, or Linux / Steam Deck</strong> computer, and a free GarlicSaves account.
        </p>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:10px;">
        <a class="vc-btn vc-btn-sunset" href="<?= vc_e($installerUrl) ?>">Download for Windows</a>
        <a class="vc-btn vc-btn-lagoon" href="<?= vc_e($macosUrl) ?>">Download for macOS</a>
        <a class="vc-btn vc-btn-glass" href="<?= vc_e($linuxUrl) ?>">Download for Linux</a>
      </div>
    </div>

    <!-- Live Queue + Preview -->
    <div class="vc-grid-2" style="margin-bottom:38px;align-items:center;">
      <div class="vc-card" style="padding:14px;">
        <img class="vc-zoomable" src="/assets/screens/console-connect.png?v=1167" width="1440" height="900" alt="Vice Custom PS5 and Xbox Series console connect screen" style="width:100%;height:auto;border-radius:12px;cursor:zoom-in;">
      </div>
      <div class="vc-card glow-cyan">
        <span class="vc-pill cyan" style="margin-bottom:10px;">Live PS5 Key Queue</span>
        <h2 style="font-family:'Archivo',sans-serif;font-size:1.5rem;margin:0 0 10px;">Before you start a PS5 download</h2>
        <p class="vc-muted" style="font-size:0.93rem;margin:0 0 16px;">
          PS5 save keys never leave real PS5 hardware, so Vice Custom talks to GarlicSaves workers using your <strong>free GarlicSaves account by default</strong> (or an optional $5/mo Priority Donor API key if you want to skip the free queue). Live status updates automatically when GarlicSaves opens or pauses its free queue:
        </p>
        <div class="vc-grid-2" style="gap:12px;margin-bottom:16px;">
          <div class="vc-stat-tile">
            <div class="vc-stat-k">GarlicSaves Queue</div>
            <div class="vc-stat-v" id="vc-live-garlic" style="font-size:1.12rem;padding-top:4px;<?= $garlicUi['color'] !== '' ? 'color:' . vc_e($garlicUi['color']) . ';' : '' ?>"><?= vc_e($garlicUi['headline']) ?></div>
            <div class="vc-stat-sub" id="vc-live-garlic-sub"><?= vc_e($garlicUi['sub']) ?></div>
          </div>
          <div class="vc-stat-tile">
            <div class="vc-stat-k">Required LAN Ports</div>
            <div class="vc-stat-v vc-text-sunset" style="font-size:1.2rem;padding-top:4px;">1004-1006</div>
            <div class="vc-stat-sub">TCP 1004-1005 &middot; UDP 1006 (Private)</div>
          </div>
        </div>
        <p class="vc-muted" style="font-size:0.86rem;margin:0;">
          <strong>Tip:</strong> Turn off PS Plus Auto-Sync for GTA VI while testing edits so Sony's cloud doesn't overwrite your backup slot.
        </p>
      </div>
    </div>

    <!-- 6-Step PS5 Walkthrough -->
    <div class="vc-sec-head">
      <div class="vc-kicker pink">Step-by-Step</div>
      <h2>How PS5 Wi-Fi Save Transfers Work</h2>
    </div>

    <div class="vc-grid-3" style="margin-bottom:40px;">
      <div class="vc-step-card">
        <div class="vc-step-num">1</div>
        <div>
          <h3>Connect &amp; Firewall</h3>
          <p>Put your PC and PS5 on the same Wi-Fi/router (no VPN or guest Wi-Fi). Open Vice Custom, make sure <strong>PS5</strong> is selected in the top bar, allow Windows Firewall in 1 click, and click <strong>Find my PS5</strong>.</p>
        </div>
      </div>
      <div class="vc-step-card">
        <div class="vc-step-num">2</div>
        <div>
          <h3>GarlicSaves Free Sign-In (QR Ready)</h3>
          <p>Click <strong>Sign in to GarlicSaves (Free)</strong> and approve the device code in your browser — or scan the built-in <strong>offline SVG QR code</strong> straight from your phone. Optionally toggle a $5/mo Priority Donor key anytime in 1 click without losing your Free sign-in.</p>
        </div>
      </div>
      <div class="vc-step-card">
        <div class="vc-step-num">3</div>
        <div>
          <h3>Pair Your PS5 (Once)</h3>
          <p>Click <strong>Start pairing</strong> (Vice Custom automatically skips WSL, VMware, and link-local NICs). On your PS5 go to <strong>Settings &rarr; System &rarr; System Software &rarr; Data Transfer</strong> and choose Vice Custom. Seeing "cannot transfer data" is normal and means pairing worked.</p>
        </div>
      </div>
      <div class="vc-step-card">
        <div class="vc-step-num">4</div>
        <div>
          <h3>Download &amp; Live Pipeline</h3>
          <p>Make a <strong>Manual Save</strong> inside GTA 6, exit back to the PS5 home screen, and click <strong>Download save</strong>. Hold your PS5 power button ~1 second when prompted and track progress on the live segmented rail (<code>GarlicSaves &rarr; Backup</code> / <code>Your PS5</code>) with tab-title &amp; desktop alerts.</p>
        </div>
      </div>
      <div class="vc-step-card">
        <div class="vc-step-num">5</div>
        <div>
          <h3>Edit &amp; Archive Backups</h3>
          <p>Edit money, BuckMe, garage cars (assignable to <strong>Shared, Jason, or Lucia</strong>), plates, NPC Swap, 3D Body Sliders, NPC chains &amp; eye colour, 28 WAiNK styles, weapons, or completion. Click <strong>Save file to Recent</strong> anytime to store a dated copy.</p>
        </div>
      </div>
      <div class="vc-step-card">
        <div class="vc-step-num">6</div>
        <div>
          <h3>Keep a Backup, Delete Slot &amp; Send Back</h3>
          <p><strong>Don't delete your only copy:</strong> verify you have a backup in PS Plus, USB, or Vice Custom first. Then delete GTA VI under <strong>Saved Data (PS5) &rarr; Console Storage</strong>, click <strong>Save &amp; Send to PS5</strong>, start Data Transfer on PS5, and <strong>do NOT press the PS5 power button</strong>.</p>
        </div>
      </div>
    </div>

    <!-- PS5 Error Code Quick Fix Table -->
    <div class="vc-sec-head">
      <div class="vc-kicker gold">Error Code Reference</div>
      <h2>Common PS5 GTA 6 Transfer Fixes</h2>
    </div>

    <div class="vc-compare-wrap" style="margin-bottom:40px;">
      <table class="vc-compare-table">
        <thead>
          <tr>
            <th>PS5 Error / Symptom</th>
            <th>Why it happens &amp; how to fix it</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td><strong>CE-112025-1 / PS5 can't find PC</strong></td>
            <td>Windows Firewall or a VPN/guest Wi-Fi is blocking discovery. Set your Windows network to <strong>Private</strong>, disable any VPN, and click <strong>Allow in Windows Firewall</strong> inside Vice Custom (virtual WSL, VMware, and link-local adapters are skipped automatically).</td>
          </tr>
          <tr>
            <td><strong>CE-120064-3 / Nothing to transfer</strong></td>
            <td>A GTA VI save is still on PS5 Console Storage. Make sure you have a safe backup copy first, delete it under PS5 Saved Data, then open Data Transfer again. If you ever need to undo, hardened <strong>Send the originals, keep my edits</strong> restores your original save cleanly.</td>
          </tr>
          <tr>
            <td><strong>PS5 goes into Rest Mode on Send Back</strong></td>
            <td>Never press your PS5's power button during Send Back! Only Download needs the power button; Vice Custom handles the Send Back handshake automatically.</td>
          </tr>
          <tr>
            <td><strong>"No files came back" / Late transfer keys</strong></td>
            <td>If GarlicSaves keys arrive after your PS5 closed the idle transfer window, Vice Custom detects <strong>late transfer keys</strong> and tells you directly — <strong>nothing needs to be deleted on your PS5</strong>. Wait until the queue is shorter (or toggle Priority / Local Exploited PS5 Worker) and retry Download.</td>
          </tr>
          <tr>
            <td><strong>Chapter 5 ("Bird in the Hand") wardrobe warning</strong></td>
            <td>Editing Lucia's or Jason's outfit during Chapter 5 ("Bird in the Hand") can block mission progression in GTA 6. Vice Custom automatically warns you on Chapter 5 saves so you can finish that chapter before changing outfits.</td>
          </tr>
          <tr>
            <td><strong>NW-102248-7 / NW-102264-5</strong></td>
            <td>Router IPv6 or proxy quirk. Turn off any VPN/proxy, or toggle <strong>Send over IPv4</strong> on the Send Back screen.</td>
          </tr>
          <tr>
            <td><strong>CE-100028-1 cloud sync error</strong></td>
            <td>An older edited save doesn't match its declared <code>param.sfo</code> size. Click <strong>Check my saves for cloud problems</strong> on Send Back to repack it cleanly.</td>
          </tr>
          <tr>
            <td><strong>macOS Local Network or Gatekeeper prompt</strong></td>
            <td>Right-click <code>Start Vice Custom.command</code> (or <code>Vice Custom.app</code>) &rarr; <strong>Open</strong> once, then click <strong>Allow</strong> when macOS asks for Local Network access (or enable it under System Settings &rarr; Privacy &amp; Security &rarr; Local Network).</td>
          </tr>
          <tr>
            <td><strong>Linux (openSUSE / Fedora / Ubuntu / SteamOS) ports 1004-1006</strong></td>
            <td>Run <code>./setup-ps5-ports.sh</code> inside the Vice Custom folder (auto-sets <code>sysctl -w net.ipv4.ip_unprivileged_port_start=1004</code> and opens TCP <code>1004-1005</code> / UDP <code>1006</code> in <code>firewalld</code> on openSUSE/Fedora or <code>ufw</code> on Ubuntu/Debian).</td>
          </tr>
          <tr>
            <td><strong>WinError 10054 / download stopped at queue 0</strong></td>
            <td>Sony's PS5 closes port 1004 if the handshake waits idle for ~30-60s during GarlicSaves rush hour. Retry when the queue drops below ~25 or use a Priority key.</td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="vc-card" style="text-align:center;padding:32px;">
      <h2 style="font-family:'Archivo',sans-serif;font-size:1.7rem;margin:0 0 10px;">Still stuck on a PS5 transfer?</h2>
      <p class="vc-muted" style="max-width:580px;margin:0 auto 20px;">
        Hop into our Discord with the text from <strong>Show details</strong> (never share your save file publicly) and we will help you sort it out fast.
      </p>
      <div style="display:flex;justify-content:center;gap:12px;flex-wrap:wrap;">
        <a class="vc-btn vc-btn-lg vc-btn-sunset" href="<?= vc_e($installerUrl) ?>">Download Vice Custom v<?= vc_e($version) ?></a>
        <a class="vc-btn vc-btn-lg vc-btn-discord" href="<?= vc_e(VC_DISCORD_URL) ?>" target="_blank" rel="noopener noreferrer">Join discord.gg/vicecustom</a>
        <a class="vc-btn vc-btn-lg vc-btn-glass" href="/support.php">More Fixes</a>
      </div>
    </div>
  </div>
</main>

<?php vc_render_footer($gh, 'guides'); ?>
