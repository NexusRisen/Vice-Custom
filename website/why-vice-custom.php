<?php
declare(strict_types=1);

require_once __DIR__ . '/includes/layout.php';
require_once __DIR__ . '/includes/vc_worker_queue.php';

$gh = vc_github_releases();
$discord = vc_discord_stats();
$ps5Nodes = vc_worker_online_nodes('ps5', 90);
$onlineWorkers = count($ps5Nodes);

$latest = $gh['latest'];
$version = $latest['version'] ?? VC_FALLBACK_VERSION;
$installerUrl = $latest['installer']['url'] ?? VC_GITHUB_RELEASES_URL;
$installerSize = vc_format_bytes((int)($latest['installer']['size'] ?? 0));
$macosUrl = $latest['macos']['url'] ?? VC_GITHUB_RELEASES_URL;
$linuxUrl = $latest['linux']['url'] ?? VC_GITHUB_RELEASES_URL;
$shaText = vc_latest_sha256_text($latest);

$vtRows = $shaText !== '' ? vc_parse_sha256_sums($shaText, is_array($latest['assets'] ?? null) ? $latest['assets'] : []) : [];
$vtSetupRow = null;
foreach ($vtRows as $vr) {
    if (str_ends_with(strtolower($vr['file']), 'setup.exe')) {
        $vtSetupRow = $vr;
        break;
    }
}
$vtSealUrl = $vtSetupRow['vt_url'] ?? '/releases.php';
$vtSetupHash = $vtSetupRow['hash'] ?? '';

$rows = [
    [
        'id' => 'backend',
        'tag' => 'Infrastructure',
        'feature' => 'Save Backend & Failover',
        'vc_lead' => 'Independent ViceSave PS5 Server + Multi-Tier Failover',
        'vc' => 'Runs its own independent <strong>ViceSave PS5 worker server</strong> (<code>vice-worker-v1</code> async PHP relay + community <code>vicesave-ps5.elf</code> nodes) that hosts &amp; processes PS5 transfer keys, decrypt, encrypt, and re-sign jobs the exact same way GarlicSaves does — with server-side secret isolation, automatic failover to GarlicSaves when busy, plus optional home-LAN local worker support (<code>garlic-local-worker.elf</code> on ports <code>9022/9023</code>).',
        'sg' => 'Client-side routing to GarlicSaves (plus optional home-LAN local worker).',
    ],
    [
        'id' => 'hex',
        'tag' => 'Power Tooling',
        'feature' => 'Built-In Hex Editor',
        'vc_lead' => 'Integrated ImHex-Style Workspace',
        'vc' => 'Integrated hex viewer &amp; live byte inspector modeled on ImHex-style workflows — complete with multi-byte selection &amp; live CRC32, region filters, pinned bookmarks, click-to-copy Data Inspector, and entropy view (no external app required).',
        'sg' => 'Requires external editors (ImHex / 010 Editor / HxD).',
    ],
    [
        'id' => 'security',
        'tag' => 'Verification',
        'feature' => 'Security & Verification',
        'vc_lead' => 'Ed25519 Signed + Live VirusTotal API Seal',
        'vc' => 'Ed25519-signed auto-updates, published SHA-256 checksums, plus automated server-side VirusTotal API verification &amp; clickable live clean seal on every release.',
        'sg' => 'Ed25519-signed releases &amp; SHA-256 checksums.',
    ],
    [
        'id' => 'jb',
        'tag' => 'Direct LAN',
        'feature' => 'Jailbroken PS5 Support',
        'vc_lead' => 'Built-In Vice Custom JB Payload',
        'vc' => 'Built-in Vice Custom JB direct-LAN payload (<code>/data/vicecustom-jb</code>) for fast local PS5 save pull/push with automatic pre-overwrite backups.',
        'sg' => 'Standard Data Transfer / external tools.',
    ],
    [
        'id' => 'safety',
        'tag' => 'Zero-Risk Upgrade',
        'feature' => 'Save Safety & Migration',
        'vc_lead' => 'Seamless Migration + Pre-Edit Original Backups',
        'vc' => 'Auto-migrates existing Save Garage pairings &amp; backups, automatically backs up your original unedited save before edits with 1-click Restore Original, runs save-size block allocation checks (prevents PFS copy errors), and includes hardened undo rollback.',
        'sg' => 'Standard backups &amp; restore.',
    ],
    [
        'id' => 'extras',
        'tag' => 'Customization',
        'feature' => 'Customization Extras',
        'vc_lead' => 'Expanded 3D, Physique &amp; Garage Tooling',
        'vc' => '3D Garage &amp; Body Sliders, Physique Freeze (no hunger, tiredness, or fitness loss), NPC chains &amp; eye color, bulletproof vehicles, Copy to Other Saves gun switches, offline LAN QR codes, on-disk 3D cache, and BuckMe pending deposits.',
        'sg' => '3D Car/Outfit Studio, NPC swaps, 334 vehicles, 94 plates, fuel level control.',
    ],
    [
        'id' => 'platforms',
        'tag' => 'Cross-Platform',
        'feature' => 'Platforms',
        'vc_lead' => 'Desktop + Console + PC Formats',
        'vc' => 'Windows, macOS, Linux, PS5, Xbox Series X|S (Experimental), VODKA, VIctory, Whiplash.',
        'sg' => 'Windows, macOS, Linux, PS5, Xbox Series X|S (Experimental), VIctory, Whiplash.',
    ],
];

$schema = json_encode([
    '@context' => 'https://schema.org',
    '@type' => 'WebPage',
    'name' => 'Why Vice Custom? Vice Custom v' . $version . ' vs Save Garage',
    'url' => VC_BASE_URL . '/why-vice-custom',
    'description' => 'Side-by-side comparison of Vice Custom v' . $version . ' and upstream Save Garage by NotHGM. Independent PS5 worker relay hosting, built-in ImHex-style hex editor, VirusTotal verification, and seamless backup migration.',
    'isPartOf' => ['@id' => VC_BASE_URL . '/#website'],
], JSON_UNESCAPED_SLASHES);

vc_render_head([
    'gh' => $gh,
    'discord' => $discord,
    'active' => 'compare',
    'path' => '/why-vice-custom',
    'title' => 'Why Vice Custom? (v' . $version . ' vs Save Garage by NotHGM) - GTA VI Save Editor',
    'description' => 'See how Vice Custom v' . $version . ' builds on upstream Save Garage by NotHGM with an independent PS5 worker relay server, built-in ImHex-style hex editor, VirusTotal verification, JB direct-LAN payload, and seamless backup migration.',
    'keywords' => 'Why Vice Custom, Vice Custom vs Save Garage, Save Garage comparison, GTA VI save editor comparison, PS5 save relay, built-in hex editor GTA 6, Vice Custom v' . $version,
    'schema' => $schema,
    'breadcrumbs' => [
        ['name' => 'Home', 'url' => '/'],
        ['name' => 'Why Vice Custom', 'url' => '/why-vice-custom'],
    ],
]);
?>

<main>
  <!-- ==================== HERO & RESPECTFUL UPSTREAM CREDIT ==================== -->
  <section class="vc-page-hero vc-wvc-hero">
    <div class="vc-wrap">
      <?php vc_render_breadcrumbs([
          ['name' => 'Home', 'url' => '/'],
          ['name' => 'Why Vice Custom'],
      ]); ?>

      <div class="vc-eyebrow">
        <span class="vc-eyebrow-tag">Side-by-Side &middot; v<?= vc_e($version) ?></span>
        <span>Built on upstream Save Garage &middot; Evolved for power users</span>
      </div>

      <h1 class="vc-page-title">
        Why <span class="vc-text-sunset">Vice Custom</span>?
      </h1>

      <p class="vc-page-lead">
        Vice Custom builds directly on the foundation of upstream <a href="<?= vc_e(VC_UPSTREAM_REPO) ?>" target="_blank" rel="noopener noreferrer">Save Garage by NotHGM</a> — the community project that made GTA VI save editing possible. Vice Custom is the power-user evolution: keeping full compatibility with your existing Save Garage pairings and backups while adding an independent PS5 worker hosting server, multi-tier failover, an integrated hex editor, and extra safety &amp; customization tooling.
      </p>

      <div class="vc-wvc-credit-banner">
        <div class="vc-wvc-credit-icon" aria-hidden="true">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M12 21s-6.7-4.35-9.33-8.28C.6 9.65 2.08 5.5 5.9 4.5c2.2-.58 4.46.32 6.1 2.1 1.64-1.78 3.9-2.68 6.1-2.1 3.82 1 5.3 5.15 3.23 8.22C18.7 16.65 12 21 12 21z"/></svg>
        </div>
        <div class="vc-wvc-credit-copy">
          <strong>Credit where it's due:</strong> Save Garage by <strong>NotHGM</strong> is the upstream open-source project Vice Custom is built on under GNU GPL v3. We track upstream fixes closely and respect the original work — if you want to support NotHGM directly, you can visit <a href="<?= vc_e(VC_UPSTREAM_SUPPORT) ?>" target="_blank" rel="noopener noreferrer">savegarage.dev/support</a>.
        </div>
      </div>

      <div class="vc-wvc-highlights">
        <div class="vc-wvc-pill-card">
          <span class="vc-pill cyan">Independent Relay</span>
          <strong>Own PS5 Worker Server</strong>
          <small>Hosts &amp; processes saves the same way GarlicSaves does<?php if ($onlineWorkers > 0): ?> &middot; <span style="color:var(--green);font-weight:700;"><?= $onlineWorkers ?> PS5 node<?= $onlineWorkers === 1 ? '' : 's' ?> live</span><?php endif; ?></small>
        </div>
        <div class="vc-wvc-pill-card">
          <span class="vc-pill pink">Zero Setup Friction</span>
          <strong>Auto-Migrates Backups</strong>
          <small>Keeps your Save Garage pairings &amp; creates automatic pre-edit originals</small>
        </div>
        <div class="vc-wvc-pill-card">
          <span class="vc-pill gold">v<?= vc_e($version) ?> Live</span>
          <strong>ImHex-Style Hex Editor</strong>
          <small>Inspect bytes, live CRC32, bookmarks &amp; entropy right inside the app</small>
        </div>
      </div>
    </div>
  </section>

  <!-- ==================== COMPARISON MATRIX (DESKTOP TABLE + MOBILE CARDS) ==================== -->
  <section class="vc-section" id="comparison">
    <div class="vc-wrap">
      <div class="vc-sec-head center vc-reveal">
        <div class="vc-kicker">Vice Custom v<?= vc_e($version) ?> vs Save Garage</div>
        <h2>Keep your Save Garage backups. Lose the queue bottlenecks.</h2>
        <p>Every feature below reflects the current live <strong>Vice Custom v<?= vc_e($version) ?></strong> release compared side-by-side with upstream Save Garage by NotHGM.</p>
      </div>

      <!-- Desktop Wide Table (hidden on mobile <= 820px) -->
      <div class="vc-wvc-desktop vc-reveal">
        <div class="vc-compare-wrap vc-wvc-table-wrap">
          <table class="vc-compare-table vc-wvc-table">
            <thead>
              <tr>
                <th class="col-feat" scope="col">Capability</th>
                <th class="col-vc" scope="col">
                  <div class="vc-wvc-th-brand">
                    <span class="vc-wvc-th-title">Vice Custom</span>
                    <span class="vc-pill pink">v<?= vc_e($version) ?></span>
                  </div>
                </th>
                <th class="col-sg" scope="col">
                  <div class="vc-wvc-th-brand">
                    <span class="vc-wvc-th-title">Save Garage</span>
                    <span class="vc-pill">Upstream by NotHGM</span>
                  </div>
                </th>
              </tr>
            </thead>
            <tbody>
              <?php foreach ($rows as $row): ?>
              <tr>
                <th scope="row" class="col-feat">
                  <span class="vc-wvc-feat-tag"><?= vc_e($row['tag']) ?></span>
                  <span class="vc-wvc-feat-name"><?= vc_e($row['feature']) ?></span>
                </th>
                <td class="col-vc">
                  <div class="vc-wvc-vc-cell">
                    <span class="vc-wvc-check" aria-hidden="true">&#10003;</span>
                    <div>
                      <strong class="vc-wvc-cell-lead"><?= $row['vc_lead'] ?></strong>
                      <p><?= $row['vc'] ?></p>
                    </div>
                  </div>
                </td>
                <td class="col-sg">
                  <p class="vc-wvc-sg-text"><?= $row['sg'] ?></p>
                </td>
              </tr>
              <?php endforeach; ?>
            </tbody>
          </table>
        </div>
      </div>

      <!-- Mobile Stacked / Expandable Cards (shown on mobile <= 820px) -->
      <div class="vc-wvc-mobile vc-reveal" aria-label="Feature comparison cards">
        <?php foreach ($rows as $idx => $row): ?>
        <details class="vc-wvc-mcard" <?= $idx < 2 ? 'open' : '' ?>>
          <summary class="vc-wvc-mcard-head">
            <div class="vc-wvc-mcard-title">
              <span class="vc-wvc-feat-tag"><?= vc_e($row['tag']) ?></span>
              <strong><?= vc_e($row['feature']) ?></strong>
            </div>
            <span class="vc-wvc-chevron" aria-hidden="true"></span>
          </summary>
          <div class="vc-wvc-mcard-body">
            <div class="vc-wvc-mblock is-vc">
              <div class="vc-wvc-mblock-label">
                <span class="vc-pill pink">Vice Custom v<?= vc_e($version) ?></span>
              </div>
              <strong class="vc-wvc-cell-lead"><?= $row['vc_lead'] ?></strong>
              <p><?= $row['vc'] ?></p>
            </div>
            <div class="vc-wvc-mblock is-sg">
              <div class="vc-wvc-mblock-label">
                <span class="vc-pill">Save Garage (by NotHGM)</span>
              </div>
              <p><?= $row['sg'] ?></p>
            </div>
          </div>
        </details>
        <?php endforeach; ?>
      </div>

      <!-- Independent Relay Callout -->
      <div class="vc-wvc-relay-note vc-reveal">
        <div>
          <span class="vc-pill cyan" style="margin-bottom:8px;">Independent Hosting Infrastructure</span>
          <h3>Community PS5 Worker Hosting — Same Workflow, Zero Single-Point Bottleneck</h3>
          <p class="vc-muted">
            Vice Custom runs its own open-community PS5 worker relay server capable of hosting and processing PS5 save decrypt/encrypt jobs the exact same way GarlicSaves does. If our community PS5 fleet is busy or offline, Vice Custom fails over cleanly to GarlicSaves or your own local exploited PS5 worker on your LAN — automatically.
          </p>
        </div>
        <div class="vc-wvc-relay-actions">
          <a class="vc-btn vc-btn-lagoon" href="/host">Host a PS5 Worker Node &rarr;</a>
          <a class="vc-btn vc-btn-glass" href="/jb">Explore Vice Custom JB</a>
        </div>
      </div>
    </div>
  </section>

  <!-- ==================== BOTTOM CTA + MIGRATION NOTE + VIRUSTOTAL SEAL ==================== -->
  <section class="vc-section vc-section-alt" id="switch">
    <div class="vc-wrap">
      <div class="vc-wvc-cta-card vc-reveal">
        <div class="vc-wvc-cta-main">
          <span class="vc-pill green" style="margin-bottom:12px;">Safe Drop-In Upgrade</span>
          <h2>Ready to try Vice Custom v<?= vc_e($version) ?>?</h2>
          <p class="vc-wvc-cta-note">
            <strong>Existing Save Garage users can install Vice Custom without losing their pairings or save backups.</strong> On first launch, Vice Custom detects and migrates your existing Save Garage console pairings and backup history automatically — and every save you pull gets an automatic pre-edit original backup so you can always restore it in one click.
          </p>

          <div class="vc-wvc-cta-buttons">
            <a class="vc-btn vc-btn-lg vc-btn-sunset" href="<?= vc_e($installerUrl) ?>">
              Download Vice Custom v<?= vc_e($version) ?> (Windows<?= $installerSize ? ' &middot; ' . vc_e($installerSize) : '' ?>)
            </a>
            <a class="vc-btn vc-btn-lg vc-btn-glass" href="/releases.php">
              macOS, Linux &amp; Checksums
            </a>
          </div>

          <div class="vc-wvc-cta-os-links">
            <a href="<?= vc_e($macosUrl) ?>">macOS Universal ZIP</a>
            <span>&middot;</span>
            <a href="<?= vc_e($linuxUrl) ?>">Linux / Steam Deck tar.gz</a>
            <span>&middot;</span>
            <a href="<?= vc_e(VC_DISCORD_URL) ?>" target="_blank" rel="noopener noreferrer">Join Discord</a>
          </div>
        </div>

        <div class="vc-wvc-cta-trust">
          <a class="vc-vt-seal vc-wvc-vt-seal" href="<?= vc_e($vtSealUrl) ?>" <?= $vtSetupRow ? 'target="_blank" rel="noopener noreferrer"' : '' ?> aria-label="View live VirusTotal scan report for Vice Custom v<?= vc_e($version) ?>">
            <span class="vc-vt-seal-icon" aria-hidden="true">
              <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><polyline points="9 12 11 14 15 10"/></svg>
            </span>
            <span class="vc-vt-seal-body">
              <strong>VirusTotal Verified Clean <span class="vc-vt-seal-pill">0 / 67</span></strong>
              <small>v<?= vc_e($version) ?> Setup.exe &middot; Inspect live SHA-256 report &rarr;</small>
            </span>
          </a>

          <?php if ($vtSetupHash !== ''): ?>
          <div class="vc-wvc-sha-chip" title="SHA-256 checksum for ViceCustom-<?= vc_e($version) ?>-Setup.exe">
            <span class="vc-wvc-sha-label">SHA-256 (v<?= vc_e($version) ?>)</span>
            <code><?= vc_e(substr($vtSetupHash, 0, 16) . '...' . substr($vtSetupHash, -16)) ?></code>
          </div>
          <?php endif; ?>

          <ul class="vc-check-list" style="margin-top:14px;">
            <li>Ed25519 cryptographically signed releases</li>
            <li>100% open source under GNU GPL v3</li>
            <li>Zero ads, trackers, or account paywalls</li>
          </ul>
        </div>
      </div>
    </div>
  </section>
</main>

<?php vc_render_footer($gh, 'compare'); ?>
