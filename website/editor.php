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

$schema = json_encode([
    '@context' => 'https://schema.org',
    '@type' => 'WebApplication',
    'name' => 'Vice Custom Web Save Editor',
    'url' => VC_BASE_URL . '/editor.php',
    'applicationCategory' => 'UtilitiesApplication',
    'operatingSystem' => 'Any',
    'offers' => ['@type' => 'Offer', 'price' => '0', 'priceCurrency' => 'USD'],
    'description' => 'Browser-based GTA VI save editor and ASAV/JSAV file checker for PS5, Xbox Series, VIctory, and Whiplash saves.',
], JSON_UNESCAPED_SLASHES);

vc_render_head([
    'gh' => $gh,
    'discord' => $discord,
    'active' => 'editor',
    'path' => '/editor.php',
    'title' => 'Web Save Editor - Vice Custom GTA VI Save Editor',
    'description' => 'Open, inspect, and edit GTA VI story saves right in your browser. Supports decrypted JSAV money and custom plate edits plus PS5, Xbox Series, VIctory, and Whiplash ASAV checks.',
    'schema' => $schema,
]);
?>

<main class="vc-section" style="padding-top:46px;">
  <div class="vc-wrap">
    <!-- Top Header -->
    <div style="display:flex;flex-wrap:wrap;align-items:flex-end;justify-content:space-between;gap:20px;margin-bottom:28px;">
      <div>
        <div class="vc-kicker pink">Browser Save Editor</div>
        <h1 style="font-family:'Archivo',sans-serif;font-size:clamp(2rem,4vw,3.05rem);line-height:1.06;margin:0 0 10px;">
          GTA VI <span class="vc-text-sunset">Web Save Editor</span>
        </h1>
        <p class="vc-muted" style="margin:0;max-width:680px;">
          Drop in a <strong>decrypted JSAV save</strong> to edit Lucia &amp; Jason's cash, BuckMe Checking, Family Savings, custom garage plates, and raw sections - or drop an encrypted <strong>PS5, Xbox, VIctory, or Whiplash ASAV save (or ZIP)</strong> to check its header, slot, and checksum.
        </p>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;">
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
        <span class="vc-pill cyan">Saves aren't kept</span>
        <span class="vc-muted" style="font-size:0.88rem;">
          Temp files wipe automatically after 15 minutes (or hit <strong>Close &amp; Wipe</strong> anytime). Never post encrypted saves publicly.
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
        <span class="vc-pill cyan">Check ASAV Headers</span>
        <span class="vc-pill green">Scan VIctory / Xbox ZIPs</span>
      </div>
    </div>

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
          <button id="vc-btn-apply" class="vc-btn vc-btn-sm vc-btn-sunset" type="button">Apply Edits</button>
          <a id="vc-btn-download" class="vc-btn vc-btn-sm vc-btn-lagoon" href="#">Download Save</a>
          <button id="vc-btn-wipe" class="vc-btn vc-btn-sm vc-btn-danger" type="button">Close &amp; Wipe</button>
        </div>
      </aside>

      <div style="display:grid;gap:20px;">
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
            Type up to 3 letters or numbers on each side of the emblem (like <code>MIA 305</code> or <code>VIC E06</code>), or a 7-8 character block (<code>LEONIDA6</code>). Checksums update automatically when you click Apply Edits.
          </p>
          <div id="vc-vehicles-list" style="display:grid;gap:14px;"></div>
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
            Web browsers can't connect directly to your PS5 on home Wi-Fi ports (TCP 1004-1005 / UDP 1006). For direct PS5 transfers, full 3D garage editing, outfits, weapons, and teleporting, use <strong>Vice Custom v<?= vc_e($version) ?></strong> on Windows.
          </p>
          <div class="vc-grid-2">
            <div class="vc-card" style="padding:20px;">
              <h3>PlayStation 5</h3>
              <p style="font-size:0.9rem;">Download your patched JSAV file here, load it into <strong>Vice Custom</strong> on Windows (or re-encrypt with GarlicSaves), and hit <strong>Save &amp; Send to PS5</strong>.</p>
            </div>
            <div class="vc-card" style="padding:20px;">
              <h3>Xbox Series / VIctory / Whiplash</h3>
              <p style="font-size:0.9rem;">Open your VIctory/Whiplash ZIP or Xbox cloud save directly in the Windows app so it re-packs and signs the ASAV container automatically.</p>
            </div>
          </div>
          <div style="margin-top:20px;display:flex;flex-wrap:wrap;gap:12px;">
            <a class="vc-btn vc-btn-sunset" href="<?= vc_e($installerUrl) ?>">Download Setup.exe (v<?= vc_e($version) ?>)</a>
            <a class="vc-btn vc-btn-discord" href="<?= vc_e(VC_DISCORD_URL) ?>" target="_blank" rel="noopener noreferrer">Ask in Discord</a>
          </div>
        </section>
      </div>
    </div>
  </div>
</main>

<script defer src="assets/js/editor.js?v=<?= vc_e($version) ?>.4"></script>
<?php vc_render_footer($gh); ?>
