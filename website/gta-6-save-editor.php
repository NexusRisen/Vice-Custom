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
    ['name' => 'GTA 6 & GTA VI Save Editor', 'url' => '/gta-6-save-editor'],
];

$schema = json_encode([
    '@context' => 'https://schema.org',
    '@graph' => [
        [
            '@type' => 'SoftwareApplication',
            'name' => 'Vice Custom - GTA 6 & GTA VI Save Editor',
            'alternateName' => ['GTA 6 Save Editor', 'GTA VI Save Editor', 'Grand Theft Auto 6 Save Editor', 'Leonida Save Editor'],
            'operatingSystem' => 'Windows 10, Windows 11, macOS, Linux, Web Browser',
            'applicationCategory' => 'UtilitiesApplication',
            'softwareVersion' => $version,
            'dateModified' => $publishedIso,
            'url' => VC_BASE_URL . '/gta-6-save-editor',
            'downloadUrl' => $installerUrl,
            'license' => 'https://www.gnu.org/licenses/gpl-3.0.en.html',
            'image' => VC_BASE_URL . '/assets/screens/og-card.png',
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
                        'text' => 'You can edit Lucia and Jason cash, BuckMe Checking and Family Savings, 330+ garage vehicles, 23 police/emergency cars, 54 standout builds, custom license plates, 3D Mod Shop parts, 28 WAiNK Magazine beards/hairstyles/makeup, outfits, weapons, ammo, consumables, all 62 story cheats, 100% completion checklists, stats, 6 Criminal Profiles, and map teleport coordinates.',
                    ],
                ],
                [
                    '@type' => 'Question',
                    'name' => 'Does Vice Custom work on GTA 6 Online or Story Mode?',
                    'acceptedAnswer' => [
                        '@type' => 'Answer',
                        'text' => 'Story Mode only. Vice Custom edits your local single-player story saves for PS5, Xbox Series X|S, VIctory, and Whiplash, and never touches online accounts.',
                    ],
                ],
                [
                    '@type' => 'Question',
                    'name' => 'Can I unlock GTA 6 WAiNK Magazine beards and hairstyles without scanning them in game?',
                    'acceptedAnswer' => [
                        '@type' => 'Answer',
                        'text' => 'Yes. Both the Vice Custom Windows app and the online Web Save Editor let you unlock all 28 WAiNK Magazine barber and salon styles (Jason 6 beards and 7 hairstyles, Lucia 7 hairstyles and 8 makeup styles) in one click.',
                    ],
                ],
                [
                    '@type' => 'Question',
                    'name' => 'Does Vice Custom have a Streamer Mode for Twitch and YouTube?',
                    'acceptedAnswer' => [
                        '@type' => 'Answer',
                        'text' => 'Yes. Turning on Streamer Mode in the Windows app blurs undressed 3D character previews and swimwear/underwear thumbnails, and masks PS5/Xbox IP addresses, console names, PSN Account IDs, Xbox Gamertags/XUIDs, and local file paths.',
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
    'title' => 'GTA 6 & GTA VI Save Editor (PS5, Xbox Series & PC) - Free Download | Vice Custom',
    'description' => 'Complete guide to Vice Custom, the free open-source GTA 6 & GTA VI story save editor for Windows, macOS, Linux / Steam Deck, and Web. Edit PS5, Xbox Series X|S, VIctory, and Whiplash saves: money, BuckMe, 330+ cars, custom plates, 28 WAiNK Magazine styles, and 100% completion.',
    'keywords' => 'GTA 6 save editor, GTA VI save editor, Grand Theft Auto 6 save editor, GTA 6 money editor, GTA 6 garage editor, macOS GTA 6 save editor, Linux GTA 6 save editor, Steam Deck GTA 6 save editor, GTA 6 WAiNK magazine beards hairstyles, GTA VI PS5 save editor, GTA 6 Xbox save editor',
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
          GTA 6 &amp; GTA VI <span class="vc-text-sunset">Save Editor</span>
        </h1>
        <p class="vc-muted" style="margin:0;font-size:1.02rem;">
          Vice Custom is a free, open-source story save editor for <strong>Grand Theft Auto VI (GTA 6)</strong> on <strong>PS5, Xbox Series X|S, VIctory, and Whiplash</strong>. Runs natively on <strong>Windows, macOS (Apple Silicon &amp; Intel), and Linux / Steam Deck</strong>, or right in your browser via our <a href="/editor.php">online web save editor</a>.
        </p>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:10px;">
        <a class="vc-btn vc-btn-sunset" href="<?= vc_e($installerUrl) ?>">Download for Windows</a>
        <a class="vc-btn vc-btn-lagoon" href="<?= vc_e($macosUrl) ?>">Download for macOS</a>
        <a class="vc-btn vc-btn-glass" href="<?= vc_e($linuxUrl) ?>">Download for Linux</a>
        <a class="vc-btn vc-btn-glass" href="/editor.php">Open Web Editor</a>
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
          <h3>Xbox Cloud, VIctory &amp; Whiplash</h3>
          <p>Switch to Xbox in 1 click from the top bar, edit cloud slots via the Windows Xbox app, or load VIctory/Whiplash files.</p>
        </div>
        <span class="vc-guide-link">Read Xbox &amp; PC Guide &rarr;</span>
      </a>
      <a class="vc-guide-card" href="/editor.php">
        <div>
          <span class="vc-pill gold">PC, iPhone &amp; Android</span>
          <h3>Browser Web Save Editor</h3>
          <p>No download needed. Edit decrypted JSAV money, custom plates, and 28 WAiNK Magazine styles, or check ASAV/ZIP headers.</p>
        </div>
        <span class="vc-guide-link">Open Web Editor &rarr;</span>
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
        <h3>Money, BuckMe Checking &amp; Family Savings</h3>
        <p class="vc-muted" style="font-size:0.93rem;">
          Edit Lucia and Jason's pocket cash (up to $20,000), BuckMe Checking (matched to your account tier boxes, up to $2,000,000 spendable on Premium), Family Savings (up to $2,000,000), and pending BuckMe payouts. Vice Custom keeps the bank ledger and stat mirrors aligned so balances stay spendable after reload.
        </p>
      </article>

      <article class="vc-card">
        <span class="vc-pill pink" style="margin-bottom:10px;">330+ Models + 3D Mod Shop</span>
        <h3>Garages, Custom License Plates &amp; Special Vehicles</h3>
        <p class="vc-muted" style="font-size:0.93rem;">
          Add cars and bikes across your owned garages (up to the 40-vehicle cap, tracker-free), including <strong>23 Police &amp; Emergency vehicles</strong>, <strong>54 Standout builds</strong>, Rhino Tank, Brigade, Hauners Ridgway, Pulsebike (Rocket Bike), and phone watercraft like the Calder Dibnah yacht. Change custom license plates cleanly (stripping fixed <code>plate_text</code> overrides) and preview parts in 3D.
        </p>
      </article>

      <article class="vc-card">
        <span class="vc-pill gold" style="margin-bottom:10px;">App + Web Editor</span>
        <h3>28 WAiNK Magazine Beards, Hairstyles &amp; Makeup</h3>
        <p class="vc-muted" style="font-size:0.93rem;">
          Skip hunting down every WAiNK magazine around Leonida. Unlock all 28 magazine-exclusive barber and salon styles directly in your save's native unlock arrays: Jason's 6 beards (including the Cowboy Horseshoe Mustache), Jason's 7 hairstyles, Lucia's 7 hairstyles, and Lucia's 8 makeup styles.
        </p>
      </article>

      <article class="vc-card">
        <span class="vc-pill cyan" style="margin-bottom:10px;">Outfits, Weapons &amp; 100%</span>
        <h3>Wardrobe, 3D Outfit Editor, Guns &amp; Completion</h3>
        <p class="vc-muted" style="font-size:0.93rem;">
          Unlock clothing safely (skipping mission-breaking outfits by default), build custom outfits piece-by-piece in 3D, fix stuck story hair/piercings, add missing weapons with equippable unlock state 15, refill ammo &amp; consumables, enable all <strong>62 story cheats</strong>, and track or fill your <strong>100% completion</strong> checklist.
        </p>
      </article>

      <article class="vc-card">
        <span class="vc-pill green" style="margin-bottom:10px;">Never Lose Progress</span>
        <h3>Persistent Save Button &amp; Dated Recent Saves</h3>
        <p class="vc-muted" style="font-size:0.93rem;">
          Don't have time to finish every edit in one sitting? Click <strong>Save file to Recent</strong> or <strong>Save &amp; Download file</strong> anytime to keep a dated copy in <strong>Recent Saves</strong> and <code>Downloads/Vice Custom Saves</code> with the exact <code>SARCxxxx</code> / <code>memory.dat</code> filename, then pick right back up with <strong>Edit again</strong>.
        </p>
      </article>

      <article class="vc-card">
        <span class="vc-pill pink" style="margin-bottom:10px;">Desktop App Privacy</span>
        <h3>Streamer Mode &amp; 1-Click PS5 | Xbox Switcher</h3>
        <p class="vc-muted" style="font-size:0.93rem;">
          Streaming on Twitch, Kick, or YouTube? Flip on <strong>Streamer Mode</strong> to blur undressed 3D models and swimwear thumbnails while masking PS5/Xbox LAN IPs, console names, PSN Account IDs, Xbox XUIDs, and local paths. Play on both consoles? Toggle <strong>PS5 | Xbox</strong> straight from the top bar on any screen.
        </p>
      </article>
    </div>

    <!-- Real v1.1.12 Screenshots Gallery -->
    <div class="vc-sec-head">
      <div class="vc-kicker gold">Real Screenshots</div>
      <h2>Inside Vice Custom v<?= vc_e($version) ?></h2>
      <p>Tap any screenshot to zoom in.</p>
    </div>

    <div class="vc-grid-2" style="margin-bottom:44px;">
      <figure class="vc-card" style="padding:14px;margin:0;">
        <img class="vc-zoomable" src="/assets/screens/studio-editor.png" alt="Vice Custom GTA 6 Save Editor main studio with PS5 Xbox switcher and Quick Boosts" style="width:100%;border-radius:12px;cursor:zoom-in;">
        <figcaption class="vc-muted" style="font-size:0.86rem;margin-top:10px;"><strong>Main Save Studio:</strong> 1-click PS5/Xbox toggle, persistent Save/Download buttons, and PS5-safe Quick Boosts.</figcaption>
      </figure>
      <figure class="vc-card" style="padding:14px;margin:0;">
        <img class="vc-zoomable" src="/assets/screens/magazine-styles.png" alt="GTA 6 WAiNK Magazine 28 special beards hairstyles and makeup unlock tool" style="width:100%;border-radius:12px;cursor:zoom-in;">
        <figcaption class="vc-muted" style="font-size:0.86rem;margin-top:10px;"><strong>WAiNK Magazine Styles:</strong> Unlock all 28 special beards, hairstyles, and makeup for Jason and Lucia.</figcaption>
      </figure>
      <figure class="vc-card" style="padding:14px;margin:0;">
        <img class="vc-zoomable" src="/assets/screens/recent-saves.png" alt="Vice Custom dated Recent Saves and Downloads backup manager" style="width:100%;border-radius:12px;cursor:zoom-in;">
        <figcaption class="vc-muted" style="font-size:0.86rem;margin-top:10px;"><strong>Recent Saves &amp; Downloads:</strong> Dated copies from every save and PS5/Xbox send with 1-click Edit again.</figcaption>
      </figure>
      <figure class="vc-card" style="padding:14px;margin:0;">
        <img class="vc-zoomable" src="/assets/screens/streamer-mode.png" alt="Vice Custom Streamer Mode privacy dialog blurring models and PSN Xbox IP addresses" style="width:100%;border-radius:12px;cursor:zoom-in;">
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
        <details open>
          <summary>Is Vice Custom for GTA 6 Story Mode only?</summary>
          <p>Yes. Vice Custom only edits single-player story saves for PS5, Xbox Series X|S, VIctory, and Whiplash. Online accounts and multiplayer data are never touched.</p>
        </details>
        <details>
          <summary>Should I edit my Autosave or a Manual Save slot?</summary>
          <p>Always prefer a <strong>Manual Save</strong> slot (<code>SARC0000</code> to <code>SARC0014</code>). GTA 6 overwrites the Autosave frequently and enforces a tight ~2 MiB cap on Autosave, whereas manual saves give you much more headroom and stay safe.</p>
        </details>
        <details>
          <summary>How is Vice Custom related to Save Garage?</summary>
          <p>Vice Custom is an independent modified version of NotHGM's open-source Save Garage under GNU GPL v3. See the full <a href="/compare.php">Vice Custom vs Save Garage comparison</a> to see everything Vice Custom adds.</p>
        </details>
      </div>
    </div>

    <!-- Bottom CTA -->
    <div class="vc-card glow-cyan" style="text-align:center;padding:34px;">
      <h2 style="font-family:'Archivo',sans-serif;font-size:1.8rem;margin:0 0 10px;">Ready to edit your GTA 6 save?</h2>
      <p class="vc-muted" style="max-width:600px;margin:0 auto 22px;">
        Grab the free signed Windows installer, download the portable ZIP, or test-drive the browser editor right now.
      </p>
      <div style="display:flex;justify-content:center;gap:12px;flex-wrap:wrap;">
        <a class="vc-btn vc-btn-lg vc-btn-sunset" href="<?= vc_e($installerUrl) ?>">Download for Windows</a>
        <a class="vc-btn vc-btn-lg vc-btn-lagoon" href="<?= vc_e($macosUrl) ?>">Download for macOS</a>
        <a class="vc-btn vc-btn-lg vc-btn-glass" href="<?= vc_e($linuxUrl) ?>">Download for Linux</a>
        <a class="vc-btn vc-btn-lg vc-btn-glass" href="/editor.php">Open Web Editor</a>
      </div>
    </div>
  </div>
</main>

<?php vc_render_footer($gh, 'guides'); ?>
