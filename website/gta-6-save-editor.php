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
$portableUrl = $latest['portable']['url'] ?? VC_GITHUB_RELEASES_URL;
$publishedIso = !empty($latest['published_at']) ? gmdate('Y-m-d', strtotime($latest['published_at']) ?: time()) : gmdate('Y-m-d');

$breadcrumbs = [
    ['name' => 'Home', 'url' => '/'],
    ['name' => 'GTA VI Save Editor', 'url' => '/gta-6-save-editor'],
];

$schema = json_encode([
    '@context' => 'https://schema.org',
    '@graph' => [
        [
            '@type' => 'SoftwareApplication',
            'name' => 'Vice Custom - GTA VI Save Editor',
            'alternateName' => ['GTA 6 Save Editor', 'GTA VI Save Editor', 'Grand Theft Auto 6 Save Editor', 'Leonida Save Editor'],
            'operatingSystem' => 'Windows 10, Windows 11, macOS, Linux',
            'applicationCategory' => 'UtilitiesApplication',
            'softwareVersion' => $version,
            'dateModified' => $publishedIso,
            'url' => VC_BASE_URL . '/gta-6-save-editor',
            'downloadUrl' => $installerUrl,
            'license' => 'https://www.gnu.org/licenses/gpl-3.0.en.html',
            'image' => VC_BASE_URL . '/assets/screens/og-card.png?v=1167',
            'offers' => ['@type' => 'Offer', 'price' => '0', 'priceCurrency' => 'USD'],
        ],
        [
            '@type' => 'FAQPage',
            'mainEntity' => [
                [
                    '@type' => 'Question',
                    'name' => 'What can I edit with Vice Custom GTA 6 Save Editor?',
                    'acceptedAnswer' => [
                        '@type' => 'Answer',
                        'text' => 'You can edit Lucia and Jason cash, BuckMe Checking, Family Savings, Safehouse Bed Stash, 330+ garage vehicles with Shared/Jason/Lucia ownership, Bulletproof Vehicles (stackable 5-part armour), 57 police/emergency looks with Police Spec, 55 standout builds, custom license plates, 3D Mod Shop parts, 1,300+ NPC Swap looks, 35 PS5-tested Body Sliders with live 3D preview, Experimental curated NPC chains & clothes and Eye Colour swaps with render-cache data, 28 WAiNK Magazine styles, outfits, weapons, ammo, consumables (Manifesticks up to 10, Flare Gun 6), all 62 story cheats, 100% completion checklists, stats, 6 Criminal Profiles, and an interactive Teleport Map with 1,764 POIs.',
                    ],
                ],
                [
                    '@type' => 'Question',
                    'name' => 'Does Vice Custom work on GTA 6 Online or Story Mode?',
                    'acceptedAnswer' => [
                        '@type' => 'Answer',
                        'text' => 'Story Mode only. Vice Custom edits your local single-player story saves for PS5, Xbox Series X|S, VODKA, VIctory, and Whiplash, and never touches online accounts.',
                    ],
                ],
                [
                    '@type' => 'Question',
                    'name' => 'Can I unlock GTA 6 WAiNK Magazine beards and hairstyles without scanning them in game?',
                    'acceptedAnswer' => [
                        '@type' => 'Answer',
                        'text' => 'Yes. The Vice Custom desktop app (Windows, macOS, and Linux) lets you unlock all 28 WAiNK Magazine barber and salon styles (Jason 6 beards and 7 hairstyles, Lucia 7 hairstyles and 8 makeup styles) in one click.',
                    ],
                ],
                [
                    '@type' => 'Question',
                    'name' => 'What is Vice Custom Unlimited Cloud and how does it protect my saves?',
                    'acceptedAnswer' => [
                        '@type' => 'Answer',
                        'text' => 'Vice Custom Unlimited Cloud lets you back up unlimited encrypted PS5, Xbox, and PC saves on vicecustom.net with zero account or login needed. Your vault is secured by a Personal Vault Key (VC-XXXX-XXXX-XXXX-XXXX) and Ed25519-signed sessions, with optional Google Authenticator (2FA) to lock restores and deletes and automatically recover your Vault Key if lost.',
                    ],
                ],
                [
                    '@type' => 'Question',
                    'name' => 'Does Vice Custom have a Streamer Mode for Twitch and YouTube?',
                    'acceptedAnswer' => [
                        '@type' => 'Answer',
                        'text' => 'Yes. Turning on Streamer Mode in the Vice Custom desktop app (Windows, macOS, and Linux) blurs undressed 3D character previews and swimwear/underwear thumbnails, and masks PS5/Xbox IP addresses, console names, PSN Account IDs, Xbox Gamertags/XUIDs, and local file paths.',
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
    'path' => '/gta-6-save-editor',
    'title' => 'GTA VI Save Editor (PS5, Xbox, Hex Studio & Re-Region) - Free Download | Vice Custom',
    'description' => 'Complete guide to Vice Custom, the best free open-source GTA VI (GTA 6) save editor for Windows, macOS & Linux. Independent PS5 worker relay with 3-tier failover, built-in 60 FPS Pro Hex Studio, 1-click Re-Region & Account Transfer, 13 BuckMe pending senders, 3D Garage, 1,300+ NPC Swap, 35 Body Sliders & VirusTotal verified builds.',
    'keywords' => 'GTA 6 save editor, GTA VI save editor, best GTA 6 save editor, Save Garage alternative, GTA 6 hex editor, GTA 6 re-region PS5 save, GTA 6 account transfer, GTA 6 money editor, GTA 6 BuckMe pending deposits, GTA 6 garage editor, GTA 6 NPC swap, GTA 6 body sliders, GTA VI PS5 save editor, GTA 6 Xbox save editor',
    'breadcrumbs' => $breadcrumbs,
    'schema' => $schema,
]);
?>

<main class="vc-section" style="padding-top:34px;">
  <div class="vc-wrap">
    <?php vc_render_breadcrumbs($breadcrumbs); ?>

    <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:flex-end;gap:20px;margin-bottom:32px;">
      <div style="max-width:760px;">
        <div class="vc-kicker pink">Complete Feature Hub &middot; v<?= vc_e($version) ?></div>
        <h1 style="font-family:'Archivo',sans-serif;font-size:clamp(2.05rem,4.2vw,3.2rem);line-height:1.06;margin:0 0 12px;">
          GTA VI <span class="vc-text-sunset">Save Editor</span>
        </h1>
        <p class="vc-muted" style="margin:0;font-size:1.02rem;">
          Vice Custom is a free, open-source story save editor for <strong>Grand Theft Auto VI (GTA 6)</strong> on <strong>PS5, Xbox Series X|S, VODKA, VIctory, and Whiplash</strong>. Runs natively on <strong>Windows, macOS (Apple Silicon &amp; Intel), and Linux (openSUSE, Fedora, Ubuntu, Steam Deck)</strong> so encrypted console saves stay in the right format with automatic backups.
        </p>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:10px;">
        <a class="vc-btn vc-btn-sunset" href="<?= vc_e($installerUrl) ?>">Download for Windows</a>
        <a class="vc-btn vc-btn-lagoon" href="<?= vc_e($macosUrl) ?>">Download for macOS</a>
        <a class="vc-btn vc-btn-glass" href="<?= vc_e($linuxUrl) ?>">Download for Linux</a>
      </div>
    </div>

    <!-- Platform Quick Jump -->
    <div class="vc-grid-3" style="margin-bottom:38px;">
      <a class="vc-guide-card" href="/ps5-gta-6-save-editor">
        <div>
          <span class="vc-pill cyan">PlayStation 5</span>
          <h3>PS5 Wi-Fi Data Transfer</h3>
          <p>Pull saves directly over your home Wi-Fi, edit anything, and send back to PS5 with live GarlicSaves queue tracking.</p>
        </div>
        <span class="vc-guide-link">Read PS5 Guide &rarr;</span>
      </a>
      <a class="vc-guide-card" href="/xbox-gta-6-save-editor">
        <div>
          <span class="vc-pill green">Xbox Series &amp; PC</span>
          <h3>Xbox Cloud, VODKA, VIctory &amp; Whiplash</h3>
          <p>Switch to Xbox in 1 click from the top bar, edit cloud slots via the Windows Xbox app, or load VODKA, VIctory &amp; Whiplash files.</p>
        </div>
        <span class="vc-guide-link">Read Xbox &amp; PC Guide &rarr;</span>
      </a>
      <a class="vc-guide-card" href="/releases.php">
        <div>
          <span class="vc-pill gold">Windows · macOS · Linux</span>
          <h3>Downloads &amp; Update Log</h3>
          <p>Grab the latest Ed25519-signed Setup.exe, macOS ZIP / Apple Silicon DMG, or universal Linux tar.gz with SHA-256 hashes.</p>
        </div>
        <span class="vc-guide-link">Open Downloads &rarr;</span>
      </a>
    </div>

    <!-- Full Feature Breakdown -->
    <div class="vc-sec-head">
      <div class="vc-kicker cyan">What You Can Edit</div>
      <h2>Every GTA 6 Story Save Feature, Clearly Tagged</h2>
      <p>Every panel inside Vice Custom is labeled <strong>Tested on PS5</strong>, <strong>Experimental</strong>, or <strong>Advanced</strong> so you always know what is safe before saving.</p>
    </div>

    <div class="vc-grid-2" style="margin-bottom:40px;">
      <article class="vc-card">
        <span class="vc-pill gold" style="margin-bottom:10px;">Tested on PS5 &amp; Xbox</span>
        <h3>Money, BuckMe Checking, Family Savings &amp; Bed Stash</h3>
        <p class="vc-muted" style="font-size:0.93rem;">
          Edit Lucia and Jason's pocket cash (up to $20,000), BuckMe Checking (matched to your account tier boxes, up to $2,000,000 spendable on Premium), Family Savings (up to $2,000,000), Safehouse Bed Stash ($20,000 without touching mailbox payouts), and pending BuckMe payouts. Vice Custom keeps the bank ledger and stat mirrors aligned so balances stay spendable after reload.
        </p>
      </article>

      <article class="vc-card">
        <span class="vc-pill pink" style="margin-bottom:10px;">330+ Models + Jason / Lucia Ownership</span>
        <h3>3D Garage Studio, Car Ownership, Bulletproof Armour &amp; Trunks</h3>
        <p class="vc-muted" style="font-size:0.93rem;">
          Assign <strong>Shared, Jason, or Lucia</strong> ownership on any newly made, replaced, imported (<code>VV-</code> / <code>SGV1-</code>), police, standout, special, or parked garage car. Toggle <strong>Bulletproof Vehicles</strong> (stackable 5-part glass, tyres, and body armour), add police-look vehicles directly on their <strong>Police Spec</strong>, test <strong>Experimental Rim Sizing (28-40)</strong>, customize paint, stance, plates, and parts in 3D, pack Car Trunks (0-10 slots), or use 1-click Fleet Actions and <strong>25 Leonida radio stations</strong>.
        </p>
      </article>

      <article class="vc-card">
        <span class="vc-pill pink" style="margin-bottom:10px;">1,300+ Swappable Looks + Live 3D Sliders</span>
        <h3>NPC Swap, Custom Skin/Hair/Complexion &amp; 35 Body Sliders</h3>
        <p class="vc-muted" style="font-size:0.93rem;">
          Swap Lucia (513 female looks) and Jason (792 male looks) in the same save — including PS5/Xbox-proven cast looks (Mandy, Vicki with full torso/tattoos, Valentina, Sexyy Red, Nicole, Niko Bellic, Mud Park Party Trailer Girl), custom Skin Tone, Hair Swap, Face Complexion, Wear-It-Now outfits, and <strong>35 PS5-tested Body Sliders</strong> with a live 3D preview and automatic worn/render-cache sync.
        </p>
      </article>

      <article class="vc-card">
        <span class="vc-pill gold" style="margin-bottom:10px;">Experimental + Barber / Salon Unlocks</span>
        <h3>NPC Chains &amp; Clothes, Eye Colour &amp; 28 WAiNK Styles</h3>
        <p class="vc-muted" style="font-size:0.93rem;">
          Equip 11 curated NPC-only pieces (Experimental) directly on the active outfit with their <code>0xcabbe057</code> render-cache entries placed only in empty slots (Jason: Chrome Hearts pants, Kodak's bracelet, S4S, Boobie Ike's &amp; Gold chains; Lucia: Roxy Gold/Silver, Bae-Luxe, Sexyy Red's &amp; pendant chains, Police officer badge). Swap <strong>Eye Colour</strong> (Experimental — Lucia's PS5-confirmed Blue eye kit + Lucia &amp; Jason own-eye revert kits), unlock all <strong>28 WAiNK Magazine styles</strong>, and stay protected with automatic <strong>Chapter 5 ("Bird in the Hand")</strong> wardrobe warnings.
        </p>
      </article>

      <article class="vc-card">
        <span class="vc-pill cyan" style="margin-bottom:10px;">1,764 POIs, Consumables &amp; 30 Map Regions</span>
        <h3>Teleport Map (1,764 POIs), Consumables &amp; 100% Completion</h3>
        <p class="vc-muted" style="font-size:0.93rem;">
          Drop pins anywhere on the interactive <strong>Leonida Teleport Map</strong> (1,764 searchable POIs, 114 landmarks, Skyfall +1,000 m, HALO Jump), dial PS5-verified pocket consumables (<strong>Zombix</strong>, <strong>Adrenaline</strong>, <strong>Cigarettes</strong>, <strong>Coke Baggie</strong>, <strong>Joint</strong>, and <strong>Manifesticks 0-10</strong> + Flare Gun 6), reveal <strong>30 Leonida Map Regions</strong> + 44 shops, recover Stuck Story Missions, preserve Endgame Relationship locks, and track <strong>100% completion</strong>.
        </p>
      </article>

      <article class="vc-card">
        <span class="vc-pill cyan" style="margin-bottom:10px;">Offline SVG QR + Optional Local Disk Cache</span>
        <h3>Phone/Tablet LAN QR Codes &amp; On-Disk 3D Model Cache</h3>
        <p class="vc-muted" style="font-size:0.93rem;">
          Scan offline inline SVG QR codes right from Vice Custom (zero third-party QR APIs) to approve GarlicSaves sign-in on your phone or open the Vice Custom editor from a phone/tablet on your home Wi-Fi. Enable optional on-disk 3D model caching (<code>"models3d": {"cache": true}</code> in <code>config.json</code>, HTTPS-pinned) so repeat 3D Studio &amp; Wardrobe loads open instantly and keep working offline.
        </p>
      </article>

      <article class="vc-card">
        <span class="vc-pill green" style="margin-bottom:10px;">Never Lose Progress</span>
        <h3>Hardened Backups, Live Transfer Pipeline &amp; Dated Recent Saves</h3>
        <p class="vc-muted" style="font-size:0.93rem;">
          Click <strong>Save file to Recent</strong> or <strong>Save &amp; Download file</strong> anytime to keep a dated copy in <strong>Recent Saves</strong> and <code>Downloads/Vice Custom Saves</code> with exact <code>SARCxxxx</code> / <code>memory.dat</code> names. Includes hardened <strong>Send the originals, keep my edits</strong> rollback, a bold <strong>Don't delete your only copy</strong> Send-Back safety guard, and a live segmented transfer pipeline (<code>GarlicSaves &rarr; Backup</code> / <code>Your PS5</code>) with tab-title alerts and late transfer-keys detection.
        </p>
      </article>

      <article class="vc-card">
        <span class="vc-pill pink" style="margin-bottom:10px;">Desktop App Privacy &amp; Themes</span>
        <h3>Dark Colour Themes, Streamer Mode &amp; PS5 | Xbox Switcher</h3>
        <p class="vc-muted" style="font-size:0.93rem;">
          Pick from custom <strong>Dark Colour Themes</strong>, flip on <strong>Streamer Mode</strong> to blur undressed 3D models and mask PS5/Xbox LAN IPs, PSN Account IDs, Xbox XUIDs, and local paths, and toggle <strong>PS5 | Xbox</strong> straight from the top bar on any screen.
        </p>
      </article>
    </div>

    <!-- Real v1.1.67 Screenshots Gallery -->
    <div class="vc-sec-head">
      <div class="vc-kicker gold">Real Screenshots</div>
      <h2>Inside Vice Custom v<?= vc_e($version) ?></h2>
      <p>Fresh screenshots straight from Vice Custom v<?= vc_e($version) ?>. Tap any photo to zoom in.</p>
    </div>

    <div class="vc-grid-2" style="margin-bottom:44px;">
      <figure class="vc-card" style="padding:14px;margin:0;">
        <img class="vc-zoomable" src="/assets/screens/garage-studio.png?v=1167" width="1440" height="940" alt="Vice Custom 3D Garage and Car Editor Studio showing Zorrusso supercar, Fuel, Condition, and Car Radio" style="width:100%;height:auto;border-radius:12px;cursor:zoom-in;" loading="lazy" decoding="async">
        <figcaption class="vc-muted" style="font-size:0.86rem;margin-top:10px;"><strong>3D Garage &amp; Car Studio:</strong> Live 3D showroom, Shared / Jason / Lucia ownership, Leonida plates, Paint, Bulletproof Armour, Wheel Spacing/Stance, Rim Sizing, Fuel, Condition, and Car Radio.</figcaption>
      </figure>
      <figure class="vc-card" style="padding:14px;margin:0;">
        <img class="vc-zoomable" src="/assets/screens/npc-swap.png?v=1167" width="1440" height="940" alt="Vice Custom NPC Swap for Lucia and Jason with 1,300+ looks, ethnicity filters, and skin tone controls" style="width:100%;height:auto;border-radius:12px;cursor:zoom-in;" loading="lazy" decoding="async">
        <figcaption class="vc-muted" style="font-size:0.86rem;margin-top:10px;"><strong>1,300+ NPC Swap Looks:</strong> Swap Lucia (513 looks) &amp; Jason (792 looks) with PS5/Xbox-proven cast looks, custom Skin Tone, Hair Swap, and Face Complexion.</figcaption>
      </figure>
      <figure class="vc-card" style="padding:14px;margin:0;">
        <img class="vc-zoomable" src="/assets/screens/body-sliders.png?v=1167" width="1440" height="940" alt="Vice Custom 35 PS5-tested Body Sliders with Live 3D Mannequin Preview" style="width:100%;height:auto;border-radius:12px;cursor:zoom-in;" loading="lazy" decoding="async">
        <figcaption class="vc-muted" style="font-size:0.86rem;margin-top:10px;"><strong>Live 3D Body Sliders:</strong> 35 PS5-tested body-shape controls with live 3D preview, camera angles, and automatic render-cache sync.</figcaption>
      </figure>
      <figure class="vc-card" style="padding:14px;margin:0;">
        <img class="vc-zoomable" src="/assets/screens/teleport-map.png?v=1167" width="1440" height="940" alt="Vice Custom Interactive Leonida Teleport Map with 1,764 POIs, 114 landmarks, and Skyfall/HALO Jump" style="width:100%;height:auto;border-radius:12px;cursor:zoom-in;" loading="lazy" decoding="async">
        <figcaption class="vc-muted" style="font-size:0.86rem;margin-top:10px;"><strong>Interactive Teleport Map:</strong> 1,764 searchable Leonida POIs, 114 verified landmarks, live X/Y/Z coordinates, and Skyfall / HALO Jump drops.</figcaption>
      </figure>
      <figure class="vc-card" style="padding:14px;margin:0;">
        <img class="vc-zoomable" src="/assets/screens/garage-fleet.png?v=1167" width="1440" height="940" alt="Vice Custom Car Quick Actions Repair every car Full fuel Clean cars Bigger trunk and 25 Car Radio Stations" style="width:100%;height:auto;border-radius:12px;cursor:zoom-in;" loading="lazy" decoding="async">
        <figcaption class="vc-muted" style="font-size:0.86rem;margin-top:10px;"><strong>Car Quick Actions &amp; Radio:</strong> Repair every car, fill fuel, wash dirt, upgrade eligible trunks to 10 slots, and set any of 25 Leonida radio stations.</figcaption>
      </figure>
      <figure class="vc-card" style="padding:14px;margin:0;">
        <img class="vc-zoomable" src="/assets/screens/trunk-editor.png?v=1167" width="1440" height="940" alt="Vice Custom Car Trunk Editor with 0 to 10 slot capacity and Narcotics and Jewelry stash bags" style="width:100%;height:auto;border-radius:12px;cursor:zoom-in;" loading="lazy" decoding="async">
        <figcaption class="vc-muted" style="font-size:0.86rem;margin-top:10px;"><strong>Car Trunk Editor:</strong> Resize trunks safely up to 10 slots, pack Narcotics &amp; Jewelry stash bags with commodities up to x99, or load weapons.</figcaption>
      </figure>
      <figure class="vc-card" style="padding:14px;margin:0;">
        <img class="vc-zoomable" src="/assets/screens/guns-consumables.png?v=1167" width="1440" height="940" alt="Vice Custom Pocket Consumables with Zombix, Adrenaline, Cigarettes, Macizo Cigar, Driip Vape, Coke Baggie, and 0..max steppers" style="width:100%;height:auto;border-radius:12px;cursor:zoom-in;" loading="lazy" decoding="async">
        <figcaption class="vc-muted" style="font-size:0.86rem;margin-top:10px;"><strong>Pocket Consumables (0 to max):</strong> Official GTA VI in-game names (Zombix, Adrenaline, Coke Baggie, Driip Vape, Joint, Manifesticks 0-10) for Lucia &amp; Jason.</figcaption>
      </figure>
      <figure class="vc-card" style="padding:14px;margin:0;">
        <img class="vc-zoomable" src="/assets/screens/world-map-regions.png?v=1167" width="1440" height="940" alt="Vice Custom World Map 30 Leonida Map Regions unlocks" style="width:100%;height:auto;border-radius:12px;cursor:zoom-in;" loading="lazy" decoding="async">
        <figcaption class="vc-muted" style="font-size:0.86rem;margin-top:10px;"><strong>Map: 30 Leonida Regions:</strong> Uncover individual Leonida regions one by one (plus Show all 52) alongside 44 Shop &amp; Place map discoveries.</figcaption>
      </figure>
      <figure class="vc-card" style="padding:14px;margin:0;">
        <img class="vc-zoomable" src="/assets/screens/editor-money.png?v=1167" width="1440" height="920" alt="Vice Custom Money and BuckMe Bank Accounts editor with Net Worth KPIs" style="width:100%;height:auto;border-radius:12px;cursor:zoom-in;" loading="lazy" decoding="async">
        <figcaption class="vc-muted" style="font-size:0.86rem;margin-top:10px;"><strong>Money &amp; BuckMe:</strong> Net Worth KPIs, tier-safe BuckMe Checking &amp; Family Savings, Pocket Cash, Safehouse Bed Stash ($20,000), and Yasmani/Anonymous Pending Deposits.</figcaption>
      </figure>
      <figure class="vc-card" style="padding:14px;margin:0;">
        <img class="vc-zoomable" src="/assets/screens/studio-editor.png?v=1167" width="1440" height="940" alt="Vice Custom GTA 6 Save Editor main studio hub with PS5 Xbox switcher" style="width:100%;height:auto;border-radius:12px;cursor:zoom-in;" loading="lazy" decoding="async">
        <figcaption class="vc-muted" style="font-size:0.86rem;margin-top:10px;"><strong>Main Save Studio:</strong> 1-click PS5/Xbox toggle, Dark Colour Themes, persistent Save/Download buttons, Community Showcase, and category hub.</figcaption>
      </figure>
      <figure class="vc-card" style="padding:14px;margin:0;">
        <img class="vc-zoomable" src="/assets/screens/magazine-styles.png?v=1167" width="1440" height="940" alt="GTA 6 WAiNK Magazine 28 special beards hairstyles and makeup unlock tool" style="width:100%;height:auto;border-radius:12px;cursor:zoom-in;" loading="lazy" decoding="async">
        <figcaption class="vc-muted" style="font-size:0.86rem;margin-top:10px;"><strong>WAiNK Magazine Styles:</strong> Unlock all 28 special beards, hairstyles, and makeup for Jason and Lucia in one click.</figcaption>
      </figure>
      <figure class="vc-card" style="padding:14px;margin:0;">
        <img class="vc-zoomable" src="/assets/screens/streamer-mode.png?v=1167" width="1440" height="900" alt="Vice Custom Streamer Mode privacy dialog blurring models and PSN Xbox IP addresses" style="width:100%;height:auto;border-radius:12px;cursor:zoom-in;" loading="lazy" decoding="async">
        <figcaption class="vc-muted" style="font-size:0.86rem;margin-top:10px;"><strong>Streamer Mode:</strong> Blurs undressed 3D models and hides PS5/Xbox IP addresses, account IDs, and logs.</figcaption>
      </figure>
    </div>

    <!-- FAQ -->
    <div style="max-width:920px;margin:0 auto 40px;">
      <div class="vc-sec-head center">
        <div class="vc-kicker">Quick Answers</div>
        <h2>GTA 6 Save Editor Questions</h2>
      </div>
      <div class="vc-faq">
        <details>
          <summary>Is Vice Custom for GTA 6 Story Mode only?</summary>
          <p>Yes. Vice Custom only edits single-player story saves for PS5, Xbox Series X|S, VODKA, VIctory, and Whiplash. Online accounts and multiplayer data are never touched.</p>
        </details>
        <details>
          <summary>What is Vice Custom Unlimited Cloud and how does it protect my saves?</summary>
          <p><strong>Vice Custom Unlimited Cloud</strong> lets you back up unlimited encrypted PS5, Xbox, and PC saves on <code>vicecustom.net</code> with zero account or login needed. Your vault is secured by a Personal Vault Key (<code>VC-XXXX-XXXX-XXXX-XXXX</code>) and Ed25519-signed sessions, with optional <strong>Google Authenticator (2FA)</strong> to lock restores &amp; deletes and automatically recover your Vault Key if lost.</p>
        </details>
        <details>
          <summary>Should I edit my Autosave or a Manual Save slot?</summary>
          <p>Always prefer a <strong>Manual Save</strong> slot (<code>SARC0000</code> to <code>SARC0014</code>). GTA 6 overwrites the Autosave frequently and enforces a tight ~2 MiB cap on Autosave, whereas manual saves give you much more headroom and stay safe.</p>
        </details>
        <details>
          <summary>Why does Vice Custom show a warning during Chapter 5 ("Bird in the Hand")?</summary>
          <p>Changing Lucia's or Jason's outfit during Chapter 5 ("Bird in the Hand") can block a scripted mission trigger in-game. Vice Custom automatically warns you before applying wardrobe changes on Chapter 5 saves so you can finish the chapter first or keep a backup.</p>
        </details>
        <details>
          <summary>How is Vice Custom related to Save Garage?</summary>
          <p>Vice Custom is an independent modified version of NotHGM's open-source Save Garage under GNU GPL v3. It is maintained by NexusRisen and is not made, checked, or supported by NotHGM.</p>
        </details>
      </div>
    </div>

    <!-- Bottom CTA -->
    <div class="vc-card glow-cyan" style="text-align:center;padding:34px;">
      <h2 style="font-family:'Archivo',sans-serif;font-size:1.8rem;margin:0 0 10px;">Ready to edit your GTA 6 save?</h2>
      <p class="vc-muted" style="max-width:600px;margin:0 auto 22px;">
        Grab the free signed Vice Custom app for Windows, macOS, or Linux right now.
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
