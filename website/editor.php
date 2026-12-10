<?php
declare(strict_types=1);

require_once __DIR__ . '/includes/layout.php';

$gh = vc_github_releases();
$discord = vc_discord_stats();
$garlic = vc_garlic_stats();
$latest = $gh['latest'];
$version = $latest['version'] ?? VC_FALLBACK_VERSION;
$installerUrl = $latest['installer']['url'] ?? VC_GITHUB_RELEASES_URL;
$autoDemo = isset($_GET['demo']) && $_GET['demo'] === '1';

$breadcrumbs = [
    ['name' => 'Home', 'url' => '/'],
    ['name' => 'Online GTA 6 & GTA VI Web Save Editor', 'url' => '/editor.php'],
];

$schema = json_encode([
    '@context' => 'https://schema.org',
    '@graph' => [
        [
            '@type' => 'WebApplication',
            'name' => 'Vice Custom Online GTA 6 & GTA VI Web Save Editor',
            'alternateName' => ['GTA 6 Online Save Editor', 'GTA VI Web Save Editor', 'GTA 6 JSAV Save Editor'],
            'url' => VC_BASE_URL . '/editor.php',
            'applicationCategory' => 'UtilitiesApplication',
            'operatingSystem' => 'Windows, macOS, Linux, iOS, Android',
            'image' => VC_BASE_URL . '/assets/screens/web-editor.png',
            'screenshot' => VC_BASE_URL . '/assets/screens/web-editor.png',
            'offers' => ['@type' => 'Offer', 'price' => '0', 'priceCurrency' => 'USD'],
            'description' => 'Free browser-based GTA 6 and GTA VI story save editor and ASAV/JSAV file checker for PS5, Xbox Series, VIctory, and Whiplash saves. Edit money, BuckMe, custom plates, and 28 WAiNK magazine beards, hairstyles & makeup with dated Recent Saves.',
        ],
        [
            '@type' => 'FAQPage',
            'mainEntity' => [
                [
                    '@type' => 'Question',
                    'name' => 'What GTA 6 save files can I open in the Web Save Editor?',
                    'acceptedAnswer' => [
                        '@type' => 'Answer',
                        'text' => 'You can edit decrypted GTA 6 / GTA VI JSAV saves (memory.dat, SARC0000-SARC0014, .jsav) directly in your browser, or upload encrypted PS5, Xbox Series, VIctory, or Whiplash ASAV files and ZIP backups to check headers, slot info, and checksums.',
                    ],
                ],
                [
                    '@type' => 'Question',
                    'name' => 'Are my GTA 6 save files stored on the vicecustom.net server?',
                    'acceptedAnswer' => [
                        '@type' => 'Answer',
                        'text' => 'No. Temporary editing buffers wipe automatically after 15 minutes (or immediately when you click Close & Wipe). Your dated Recent Saves stay privately inside your own browser using IndexedDB.',
                    ],
                ],
            ],
        ],
    ],
], JSON_UNESCAPED_SLASHES);

vc_render_head([
    'gh' => $gh,
    'discord' => $discord,
    'active' => 'editor',
    'path' => '/editor.php',
    'title' => 'Online GTA 6 & GTA VI Web Save Editor (Free JSAV & ASAV Tool) - Vice Custom',
    'description' => 'Open, inspect, and edit GTA 6 and GTA VI story saves right in your browser on PC, iPhone, or Android. Edit JSAV cash, BuckMe, custom plates, and 28 WAiNK Magazine beards/hairstyles/makeup with dated Recent Saves, or check PS5/Xbox ASAV saves.',
    'keywords' => 'GTA 6 online save editor, GTA VI web save editor, GTA 6 save editor online, JSAV save editor, ASAV checker, GTA 6 money editor online, GTA 6 plate editor, GTA 6 WAiNK magazine unlock',
    'og_image' => VC_BASE_URL . '/assets/screens/web-editor.png',
    'og_image_width' => 1440,
    'og_image_height' => 940,
    'og_image_alt' => 'Vice Custom Online GTA 6 and GTA VI Web Save Editor',
    'breadcrumbs' => $breadcrumbs,
    'schema' => $schema,
]);
?>

<main class="vc-section" style="padding-top:34px;">
  <div class="vc-wrap">
    <?php vc_render_breadcrumbs($breadcrumbs); ?>
    <!-- Top Header -->
    <div style="display:flex;flex-wrap:wrap;align-items:flex-end;justify-content:space-between;gap:20px;margin-bottom:28px;">
      <div>
        <div class="vc-kicker pink">Browser Save Editor</div>
        <h1 style="font-family:'Archivo',sans-serif;font-size:clamp(2rem,4vw,3.05rem);line-height:1.06;margin:0 0 10px;">
          GTA 6 &amp; GTA VI <span class="vc-text-sunset">Web Save Editor</span>
        </h1>
        <p class="vc-muted" style="margin:0;max-width:720px;">
          Drop in a <strong>decrypted JSAV save</strong> to edit Lucia &amp; Jason's cash, BuckMe Checking, Family Savings, custom garage plates, <strong>WAiNK Magazine beards, hairstyles &amp; makeup</strong>, and raw sections - or drop an encrypted <strong>PS5, Xbox, VIctory, or Whiplash ASAV save (or ZIP)</strong> to check its header, slot, and checksum.
        </p>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;">
        <button id="vc-btn-recent-open" class="vc-btn vc-btn-glass" type="button">
          Recent Saves <span id="vc-recent-count-badge" class="vc-pill gold" style="display:none;margin-left:2px;">0</span>
        </button>
        <button id="vc-btn-demo" class="vc-btn vc-btn-lagoon" type="button">
          Try Sample Save
        </button>
        <a class="vc-btn vc-btn-sunset" href="<?= vc_e($installerUrl) ?>">
          Get Windows App (PS5 / Xbox)
        </a>
      </div>
    </div>

    <!-- Privacy & Queue Strip -->
    <div id="vc-desktop-banner" class="vc-card" style="padding:16px 20px;margin-bottom:22px;display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:14px;">
      <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;">
        <span class="vc-pill cyan">Private by default</span>
        <span class="vc-muted" style="font-size:0.88rem;">
          Server buffers auto-wipe after 15 minutes (or click <strong>Close &amp; Wipe</strong> anytime). <strong>Recent Saves</strong> stay privately in your browser so you can come back and keep editing later.
        </span>
      </div>
      <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;font-size:0.84rem;">
        <span id="vc-local-bridge-badge" class="vc-pill">Checking local desktop app...</span>
        <span class="vc-pill gold">GarlicSaves Queue: <strong id="vc-live-garlic" style="margin-left:4px;"><?= !empty($garlic['ok']) ? ((int)$garlic['free_queued'] . ' queued / ' . (int)$garlic['workers_online'] . ' workers') : 'Live' ?></strong></span>
      </div>
    </div>

    <!-- Upload Dropzone -->
    <div id="vc-dropzone" class="vc-dropzone" tabindex="0" role="button" aria-label="Upload a GTA VI save file">
      <input id="vc-file-input" type="file" hidden>
      <div style="width:62px;height:62px;margin:0 auto 14px;border-radius:18px;display:flex;align-items:center;justify-content:center;background:linear-gradient(135deg,rgba(255,46,147,0.22),rgba(0,240,255,0.22));border:1px solid var(--border-cyan);color:var(--cyan);">
        <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v12"/><path d="m17 8-5-5-5 5"/><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/></svg>
      </div>
      <h2 style="font-family:'Archivo',sans-serif;font-size:1.38rem;margin:0 0 8px;">Drop a GTA VI save here, or tap to pick one</h2>
      <p class="vc-muted" style="margin:0 0 18px;font-size:0.93rem;">
        Works on PC, iPhone Files, and Android Downloads. Supports decrypted <code>JSAV</code> saves (<code>memory.dat</code>, <code>SARC0000</code>, <code>.jsav</code>), encrypted PS5 / Xbox / VIctory / Whiplash <code>ASAV</code> files, and <code>.zip</code> backups (up to 48 MB).
      </p>
      <div style="display:flex;justify-content:center;gap:10px;flex-wrap:wrap;">
        <span class="vc-pill pink">Edit JSAV Saves</span>
        <span class="vc-pill gold">28 WAiNK Magazine Styles</span>
        <span class="vc-pill cyan">Dated Recent Saves</span>
        <span class="vc-pill green">Check ASAV &amp; ZIPs</span>
      </div>
    </div>

    <!-- Quick Recent Saves Strip (visible whenever browser has saved copies) -->
    <div id="vc-recent-strip" class="vc-card vc-recent-strip" style="display:none;margin-top:18px;"></div>

    <!-- Error Alert -->
    <div id="vc-editor-error" class="vc-card" style="display:none;margin-top:18px;border-color:rgba(255,77,109,0.55);background:rgba(60,12,26,0.68);padding:18px 22px;">
      <strong style="color:#ff8fa3;display:block;margin-bottom:4px;">Couldn't open that file</strong>
      <span id="vc-editor-error-msg" style="color:#ffe2e7;font-size:0.93rem;"></span>
    </div>

    <!-- ASAV / ZIP Inspector Panel -->
    <div id="vc-asav-panel" style="display:none;margin-top:24px;"></div>

    <!-- JSAV Full Interactive Editor Shell -->
    <div id="vc-editor-shell" class="vc-editor-shell" style="display:none;" data-autodemo="<?= $autoDemo ? '1' : '0' ?>">
      <aside class="vc-editor-nav">
        <div style="padding:8px 10px 12px;border-bottom:1px solid rgba(255,255,255,0.08);margin-bottom:4px;">
          <div id="vc-loaded-name" style="font-weight:800;font-size:0.92rem;word-break:break-word;color:#fff;">save.jsav</div>
          <small id="vc-loaded-meta" class="vc-muted">JSAV &middot; 0 KB</small>
        </div>
        <div class="vc-editor-tabs-list">
          <button class="vc-ed-tab is-active" type="button" data-ed-tab="money">
            <span>Money &amp; BuckMe</span>
            <span class="vc-pill gold" id="vc-tab-badge-money">Edit</span>
          </button>
          <button class="vc-ed-tab" type="button" data-ed-tab="garage">
            <span>Garage Plates</span>
            <span class="vc-pill pink" id="vc-tab-badge-veh">0</span>
          </button>
          <button class="vc-ed-tab" type="button" data-ed-tab="magstyles">
            <span>Magazine Styles</span>
            <span class="vc-pill gold" id="vc-tab-badge-mag">0/28</span>
          </button>
          <button class="vc-ed-tab" type="button" data-ed-tab="stats">
            <span>Save Info</span>
            <span class="vc-pill cyan" id="vc-tab-badge-sec">0</span>
          </button>
          <button class="vc-ed-tab" type="button" data-ed-tab="raw">
            <span>Raw JSON</span>
            <span class="vc-pill">View</span>
          </button>
          <button class="vc-ed-tab" type="button" data-ed-tab="transfer">
            <span>Send to Console</span>
            <span class="vc-pill green">PS5/Xbox</span>
          </button>
        </div>

        <div class="vc-editor-actions">
          <button id="vc-btn-apply" class="vc-btn vc-btn-sm vc-btn-sunset" type="button">Apply &amp; Save</button>
          <button id="vc-btn-download" class="vc-btn vc-btn-sm vc-btn-lagoon" type="button">Save &amp; Download</button>
          <button id="vc-btn-wipe" class="vc-btn vc-btn-sm vc-btn-danger" type="button">Close &amp; Wipe</button>
        </div>
      </aside>

      <div style="display:grid;gap:20px;min-width:0;">
        <!-- Persistent Save File & Recent Saves Toolbar -->
        <div id="vc-editor-savebar" class="vc-card vc-savebar">
          <div class="vc-savebar-status">
            <span id="vc-dirty-badge" class="vc-pill green">Ready to save anytime</span>
            <small class="vc-muted">Keep a dated copy in Recent Saves or Downloads so you can stop and come back to edit more later.</small>
          </div>
          <div class="vc-savebar-btns">
            <button id="vc-btn-save-recent" class="vc-btn vc-btn-sm vc-btn-save-copy" type="button">Save file to Recent</button>
            <button id="vc-btn-save-download" class="vc-btn vc-btn-sm vc-btn-lagoon" type="button">Save &amp; Download file</button>
            <button id="vc-btn-save-dated" class="vc-btn vc-btn-sm vc-btn-glass" type="button">Download dated copy</button>
            <button id="vc-btn-recent-inline" class="vc-btn vc-btn-sm vc-btn-glass" type="button">Recent Saves</button>
          </div>
        </div>

        <!-- Applied banner -->
        <div id="vc-applied-bar" class="vc-card" style="display:none;padding:16px 20px;border-color:rgba(56,229,155,0.48);background:rgba(12,48,38,0.68);">
          <strong style="color:var(--green);display:block;margin-bottom:4px;">Edits applied and verified</strong>
          <div id="vc-applied-list" style="font-size:0.9rem;color:#d6ffec;"></div>
        </div>

        <!-- TAB: Money & BuckMe -->
        <section class="vc-card" data-ed-panel="money">
          <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:12px;margin-bottom:20px;">
            <div>
              <span class="vc-pill gold" style="margin-bottom:8px;">Safe money edits</span>
              <h2 style="font-family:'Archivo',sans-serif;font-size:1.5rem;margin:0;">Cash, BuckMe Checking &amp; Family Savings</h2>
            </div>
            <button id="vc-btn-max-all" class="vc-btn vc-btn-sm vc-btn-glass" type="button">Max All Balances</button>
          </div>
          <div id="vc-money-fields" class="vc-grid-2"></div>
        </section>

        <!-- TAB: Garage Plates -->
        <section class="vc-card" data-ed-panel="garage" style="display:none;">
          <span class="vc-pill pink" style="margin-bottom:8px;">Tag-7 + CRC-32</span>
          <h2 style="font-family:'Archivo',sans-serif;font-size:1.5rem;margin:0 0 8px;">Custom Garage License Plates</h2>
          <p class="vc-muted" style="margin:0 0 20px;font-size:0.92rem;">
            Type up to 3 letters or numbers on each side of the emblem (like <code>MIA 305</code> or <code>VIC E06</code>), or a 7-8 character block (<code>LEONIDA6</code>). Checksums update automatically when you apply or save.
          </p>
          <div id="vc-vehicles-list" style="display:grid;gap:14px;"></div>
        </section>

        <!-- TAB: WAiNK Magazine Special Beards, Hairstyles & Makeup -->
        <section class="vc-card" data-ed-panel="magstyles" style="display:none;">
          <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:flex-start;gap:14px;margin-bottom:16px;">
            <div>
              <span class="vc-pill gold" style="margin-bottom:8px;">WAiNK Magazine Unlocks &middot; Barber &amp; Salon</span>
              <h2 style="font-family:'Archivo',sans-serif;font-size:1.5rem;margin:0 0 6px;">Special Beards, Hairstyles &amp; Makeup</h2>
              <p class="vc-muted" style="margin:0;font-size:0.9rem;max-width:640px;">
                Unlock all 28 magazine-exclusive styles (normally found by scanning WAiNK magazines across Leonida) directly in your save's unlock lists so they appear at in-game barbers and Hair &amp; Beauty salons.
              </p>
            </div>
            <span id="vc-mag-summary-pill" class="vc-pill cyan">0 / 28 unlocked</span>
          </div>
          <div id="vc-mag-toolbar" class="vc-mag-web-toolbar"></div>
          <div id="vc-mag-groups" class="vc-grid-2"></div>
        </section>

        <!-- TAB: Save Info -->
        <section class="vc-card" data-ed-panel="stats" style="display:none;">
          <span class="vc-pill cyan" style="margin-bottom:8px;">JSAV File Breakdown</span>
          <h2 style="font-family:'Archivo',sans-serif;font-size:1.5rem;margin:0 0 18px;">Save File Details &amp; Sections</h2>
          <div id="vc-overview-body"></div>
        </section>

        <!-- TAB: Raw JSAV Sections Explorer -->
        <section class="vc-card" data-ed-panel="raw" style="display:none;">
          <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:12px;margin-bottom:16px;">
            <div>
              <span class="vc-pill" style="margin-bottom:8px;">Section Viewer</span>
              <h2 style="font-family:'Archivo',sans-serif;font-size:1.5rem;margin:0;">Raw JSAV JSON</h2>
            </div>
            <button id="vc-copy-json" class="vc-btn vc-btn-sm vc-btn-glass" type="button">Copy JSON</button>
          </div>
          <div style="display:flex;flex-wrap:wrap;gap:10px;margin-bottom:14px;">
            <select id="vc-section-select" class="vc-input" style="max-width:440px;"></select>
            <input id="vc-section-search" class="vc-input" type="search" placeholder="Search lines in this section..." style="max-width:280px;">
          </div>
          <pre id="vc-json-viewer" class="vc-json-viewer">Pick a section above to view its JSON...</pre>
        </section>

        <!-- TAB: Send to Console -->
        <section class="vc-card" data-ed-panel="transfer" style="display:none;">
          <span class="vc-pill green" style="margin-bottom:8px;">Console Transfer</span>
          <h2 style="font-family:'Archivo',sans-serif;font-size:1.5rem;margin:0 0 12px;">Putting your edited save back on PS5 or Xbox</h2>
          <p class="vc-muted" style="margin:0 0 18px;">
            Web browsers can't connect directly to your PS5 on home Wi-Fi ports (TCP 1004-1005 / UDP 1006). For direct PS5 transfers, full 3D garage editing, outfits, weapons, Streamer Mode, and teleporting, use <strong>Vice Custom v<?= vc_e($version) ?></strong> on Windows.
          </p>
          <div class="vc-grid-2">
            <div class="vc-card" style="padding:20px;">
              <h3>PlayStation 5</h3>
              <p style="font-size:0.9rem;">Click <strong>Save &amp; Download file</strong> (keeps the exact <code>SARCxxxx</code> / <code>memory.dat</code> filename), open it in <strong>Vice Custom</strong> on Windows, and click <strong>Save &amp; Send to PS5</strong>.</p>
            </div>
            <div class="vc-card" style="padding:20px;">
              <h3>Xbox Series / VIctory / Whiplash</h3>
              <p style="font-size:0.9rem;">Open your VIctory/Whiplash ZIP or Xbox cloud save directly in the Windows app so it re-packs and signs the ASAV container automatically and saves a dated copy in Downloads.</p>
            </div>
          </div>
          <div style="margin-top:20px;display:flex;flex-wrap:wrap;gap:12px;">
            <a class="vc-btn vc-btn-sunset" href="<?= vc_e($installerUrl) ?>">Download Setup.exe (v<?= vc_e($version) ?>)</a>
            <a class="vc-btn vc-btn-discord" href="<?= vc_e(VC_DISCORD_URL) ?>" target="_blank" rel="noopener noreferrer">Ask in Discord</a>
          </div>
        </section>
      </div>
    </div>

    <!-- Helpful Platform Links below Editor -->
    <section class="vc-card" style="margin-top:30px;padding:24px;">
      <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:14px;">
        <div style="max-width:680px;">
          <h2 style="font-family:'Archivo',sans-serif;font-size:1.25rem;margin:0 0 6px;">Need direct PS5 Wi-Fi transfers or Xbox Cloud sync?</h2>
          <p class="vc-muted" style="margin:0;font-size:0.9rem;">
            Grab the free Windows desktop app to pull saves straight from your console, unlock Streamer Mode, and use the 3D garage &amp; outfit editors.
          </p>
        </div>
        <div style="display:flex;flex-wrap:wrap;gap:10px;">
          <a class="vc-btn vc-btn-sm vc-btn-glass" href="/gta-6-save-editor">GTA 6 Feature Guide</a>
          <a class="vc-btn vc-btn-sm vc-btn-glass" href="/ps5-gta-6-save-editor">PS5 Transfer Guide</a>
          <a class="vc-btn vc-btn-sm vc-btn-glass" href="/xbox-gta-6-save-editor">Xbox &amp; PC Guide</a>
        </div>
      </div>
    </section>
  </div>
</main>

<!-- Dated Recent Saves & Downloads Modal (Browser-Private IndexedDB) -->
<dialog id="vc-recent-modal" class="vc-recent-modal" aria-labelledby="vc-recent-modal-title">
  <div class="vc-recent-modal-box">
    <div class="vc-recent-modal-head">
      <div>
        <h2 id="vc-recent-modal-title">Recent Saves &amp; Copies</h2>
        <p class="vc-muted" style="margin:4px 0 0;font-size:0.88rem;">
          Dated copies saved in this browser so you can stop editing, come back anytime, download again, or pick up right where you left off.
        </p>
      </div>
      <button id="vc-recent-close-x" class="vc-btn vc-btn-sm vc-btn-glass" type="button" aria-label="Close Recent Saves">&times;</button>
    </div>

    <div class="vc-recent-filter-row" role="group" aria-label="Filter recent saves">
      <button type="button" class="vc-rs-filter is-on" data-rs-filter="all">All <span class="n" data-rs-cnt="all">0</span></button>
      <button type="button" class="vc-rs-filter" data-rs-filter="saved">Saved in Editor <span class="n" data-rs-cnt="saved">0</span></button>
      <button type="button" class="vc-rs-filter" data-rs-filter="downloaded">Downloaded <span class="n" data-rs-cnt="downloaded">0</span></button>
    </div>

    <div id="vc-recent-list-wrap" class="vc-recent-scroll"></div>

    <div class="vc-recent-modal-foot">
      <small class="vc-muted">Stored privately in your browser only (IndexedDB). Never uploaded or kept permanently on our server.</small>
      <div style="display:flex;gap:8px;flex-wrap:wrap;">
        <button id="vc-recent-clear" class="vc-btn vc-btn-sm vc-btn-danger" type="button">Clear all</button>
        <button id="vc-recent-close" class="vc-btn vc-btn-sm vc-btn-sunset" type="button">Close</button>
      </div>
    </div>
  </div>
</dialog>

<script defer src="/assets/js/editor.js?v=<?= vc_e($version) ?>.6"></script>
<?php vc_render_footer($gh); ?>
