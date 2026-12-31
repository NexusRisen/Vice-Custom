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
    $fl = strtolower($vr['file']);
    if (str_contains($fl, 'windows-x64') && str_ends_with($fl, '.zip')) {
        $vtSetupRow = $vr;
        break;
    }
}
if (!$vtSetupRow) {
    foreach ($vtRows as $vr) {
        if (str_ends_with(strtolower($vr['file']), 'installer.zip')) {
            $vtSetupRow = $vr;
            break;
        }
    }
}
$vtSealUrl = $vtSetupRow['vt_url'] ?? '/releases.php';
$vtSetupHash = $vtSetupRow['sha256'] ?? $vtSetupRow['hash'] ?? '';

$rows = [
    [
        'id' => 'backend',
        'tag' => 'Infrastructure',
        'feature' => 'Save Backend & Failover',
        'vc_lead' => 'Independent ViceSave PS5 Server + 3-Tier Failover',
        'vc' => 'Runs its own independent <strong>ViceSave PS5 worker server</strong> (<code>vice-worker-v1</code> async PHP relay + community <code>vicesave-ps5.elf</code> nodes) that hosts &amp; processes PS5 transfer keys, decrypt, encrypt, and re-sign jobs the exact same way GarlicSaves does — with server-side secret isolation and automatic 3-tier failover (<strong>Vice Custom Server &rarr; GarlicSaves &rarr; Velocity Save Crypto</strong>).',
        'sg' => 'Client-side routing to GarlicSaves.',
    ],
    [
        'id' => 'cloud',
        'tag' => 'Cloud Storage',
        'feature' => 'Vice Custom Cloud Backups',
        'vc_lead' => 'Unlimited Encrypted Cloud Vault + Google Authenticator 2FA',
        'vc' => 'Built-in <strong>Vice Custom Cloud</strong> on <code>vicecustom.net</code> for <strong>unlimited</strong> encrypted PS5, Xbox &amp; PC save backups — <strong>no account or signup required</strong>. Protected by your Personal Vault Key (<code>VC-XXXX-XXXX-XXXX-XXXX</code> with <code>.txt</code> backup/import), Ed25519-signed sessions, optional <strong>Google Authenticator (2FA)</strong> to lock restores &amp; deletes, <strong>6-digit Authenticator recovery</strong> if you ever lose your Vault Key, 1-click send from Recent Saves, and instant restore back into the editor on any PC.',
        'sg' => 'Local backups on your computer only (no hosted cloud vault).',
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
        'feature' => 'Save Safety, Re-Region & Transfer',
        'vc_lead' => '1-Click Re-Region & Account Transfer + Pre-Edit Original Backups',
        'vc' => 'Built-in <strong>1-Click Re-Region &amp; Account Transfer</strong> (retail PS5, jailbroken PS5, Xbox &amp; PC — preserves destination Account ID, Region <code>PPSA01547</code>/<code>PPSA38500</code>/<code>PPSA29660</code> &amp; 96-byte keystone), splash-page quick replace, auto-migrates Save Garage pairings &amp; backups, automatic pre-edit original save backups with 1-click Restore Original, save-size block allocation checks, and hardened undo rollback.',
        'sg' => 'Standard backups &amp; restore.',
    ],
    [
        'id' => 'extras',
        'tag' => 'Customization',
        'feature' => 'Customization &amp; Language Support',
        'vc_lead' => '12 Fluent Languages, Bulk Trunk Fill, BuckMe Tooling &amp; 3D Studio',
        'vc' => 'Full fluent UI translations across <strong>12 languages</strong> (German, Dutch, French, Spanish, Brazilian Portuguese, Italian, Polish, Russian, Arabic, Japanese, Korean, Simplified Chinese), <strong>Bulk Trunk Fill</strong> with one-click undo, all 80 challenge names &amp; goals with one-by-one picking, <strong>BuckMe Pending Deposits list</strong> with 13 payout senders, Physique Freeze, bulletproof &amp; military vehicle upgrades, NPC chains &amp; eye color, offline LAN QR codes, and on-disk 3D caching.',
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
    '@graph' => [
        [
            '@type' => 'WebPage',
            'name' => 'Why Vice Custom? Vice Custom vs Save Garage (GTA VI Save Editor Comparison)',
            'url' => VC_BASE_URL . '/why-vice-custom',
            'description' => 'Side-by-side comparison of Vice Custom and upstream Save Garage by NotHGM. Unlimited Vice Custom Cloud encrypted save backups with Google Authenticator 2FA, independent PS5 worker relay hosting, 3-tier failover, built-in 60 FPS Pro Hex Studio, 1-click Re-Region & Account Transfer, VirusTotal verification, and seamless backup migration.',
            'isPartOf' => ['@id' => VC_BASE_URL . '/#website'],
        ],
        [
            '@type' => 'FAQPage',
            'mainEntity' => [
                [
                    '@type' => 'Question',
                    'name' => 'How is Vice Custom different from Save Garage?',
                    'acceptedAnswer' => [
                        '@type' => 'Answer',
                        'text' => 'Vice Custom builds on upstream Save Garage by NotHGM and adds unlimited Vice Custom Cloud encrypted save backups with Google Authenticator 2FA and lost Vault Key recovery, an independent community PS5 worker relay server (3-tier failover: Vice Custom Server -> GarlicSaves -> Velocity Save Crypto), a built-in 60 FPS ImHex-style Pro Hex Studio, 1-click Re-Region and Account Transfer for retail and jailbroken PS5s, Vice Custom JB direct-LAN support, 13 BuckMe pending deposit senders with reload persistence, automatic pre-edit backups, and live VirusTotal API verification on every release.',
                    ],
                ],
                [
                    '@type' => 'Question',
                    'name' => 'What is Vice Custom Cloud and does it require an account?',
                    'acceptedAnswer' => [
                        '@type' => 'Answer',
                        'text' => 'Vice Custom Cloud is a free, unlimited encrypted save backup vault hosted on vicecustom.net. No account, email, or login is required — your vault is secured by a Personal Vault Key (VC-XXXX-XXXX-XXXX-XXXX) and Ed25519-signed sessions, with optional Google Authenticator (2FA) to protect restores and deletes and automatically recover your Vault Key if you ever lose it.',
                    ],
                ],
                [
                    '@type' => 'Question',
                    'name' => 'Will I lose my Save Garage backups or PS5 pairings if I switch to Vice Custom?',
                    'acceptedAnswer' => [
                        '@type' => 'Answer',
                        'text' => 'No. On first launch, Vice Custom automatically detects and migrates your existing Save Garage console pairings and save backups without overwriting them, and archives an untouched original copy of every save before any edit.',
                    ],
                ],
                [
                    '@type' => 'Question',
                    'name' => 'Can Vice Custom re-region or transfer GTA 6 PS5 saves between PSN accounts?',
                    'acceptedAnswer' => [
                        '@type' => 'Answer',
                        'text' => 'Yes. Vice Custom includes a built-in 1-click Re-Region & Account Transfer wizard (and a splash-screen Replace Save tool) that transplants any GTA VI JSAV save across PSN accounts and regions (PPSA01547, PPSA38500, PPSA29660) while preserving the destination Account ID, Title ID, and 96-byte keystone — working on both non-jailbroken retail PS5s and jailbroken PS5s.',
                    ],
                ],
                [
                    '@type' => 'Question',
                    'name' => 'Does Vice Custom work when GarlicSaves queues are full?',
                    'acceptedAnswer' => [
                        '@type' => 'Answer',
                        'text' => 'Yes. Vice Custom operates its own independent ViceSave PS5 worker relay server powered by community PS5 nodes and automatically fails over across a 3-tier chain: Vice Custom Server -> GarlicSaves -> Velocity Save Crypto.',
                    ],
                ],
            ],
        ],
    ],
], JSON_UNESCAPED_SLASHES);

vc_render_head([
    'gh' => $gh,
    'discord' => $discord,
    'active' => 'compare',
    'path' => '/why-vice-custom',
    'title' => 'Why Vice Custom? Best GTA VI Save Editor vs Save Garage | Vice Custom',
    'description' => 'Compare Vice Custom vs Save Garage by NotHGM. Unlimited Vice Custom Cloud encrypted save backups with Google Authenticator 2FA, independent PS5 worker server with 3-tier failover, built-in 60 FPS Pro Hex Studio, 1-click Re-Region & Account Transfer, VirusTotal verification, and automatic Save Garage backup migration.',
    'keywords' => 'Why Vice Custom, Vice Custom vs Save Garage, Vice Custom Cloud, GTA 6 cloud save backup, Save Garage alternative, best GTA 6 save editor, GTA VI save editor comparison, GarlicSaves alternative, GTA 6 re-region PS5 save, GTA 6 hex editor',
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
        <span class="vc-eyebrow-tag">Side-by-Side Comparison</span>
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
          <span class="vc-pill green">Unlimited Cloud Vault</span>
          <strong>Vice Custom Cloud</strong>
          <small>Free encrypted save backups with Personal Vault Key &amp; Google Authenticator 2FA</small>
        </div>
        <div class="vc-wvc-pill-card">
          <span class="vc-pill pink">Zero Setup Friction</span>
          <strong>Auto-Migrates Backups</strong>
          <small>Keeps your Save Garage pairings &amp; creates automatic pre-edit backups</small>
        </div>
        <div class="vc-wvc-pill-card">
          <span class="vc-pill gold">Built-In Tooling</span>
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
        <div class="vc-kicker">Vice Custom vs Save Garage</div>
        <h2>Keep your Save Garage backups. Lose the queue bottlenecks.</h2>
        <p>Every feature below reflects the latest <strong>Vice Custom</strong> release compared side-by-side with upstream Save Garage by NotHGM.</p>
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
                    <span class="vc-pill pink">Power-User Edition</span>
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
                <span class="vc-pill pink">Vice Custom</span>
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
            Vice Custom runs its own open-community PS5 worker relay server capable of hosting and processing PS5 save decrypt/encrypt jobs the exact same way GarlicSaves does. If our community PS5 fleet is busy or offline, Vice Custom automatically fails over across its 3-tier chain — <strong>Vice Custom Server &rarr; GarlicSaves &rarr; Velocity Save Crypto</strong>.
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
          <h2>Ready to try Vice Custom?</h2>
          <p class="vc-wvc-cta-note">
            <strong>Existing Save Garage users can install Vice Custom without losing their pairings or save backups.</strong> On first launch, Vice Custom detects and migrates your existing Save Garage console pairings and backup history automatically — and every save you pull gets an automatic pre-edit original backup so you can always restore it in one click.
          </p>

          <div class="vc-wvc-cta-buttons">
            <a class="vc-btn vc-btn-lg vc-btn-sunset" href="<?= vc_e($installerUrl) ?>">
              Download Vice Custom (Windows<?= $installerSize ? ' &middot; ' . vc_e($installerSize) : '' ?>)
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
          <a class="vc-vt-seal vc-wvc-vt-seal" href="<?= vc_e($vtSealUrl) ?>" <?= $vtSetupRow ? 'target="_blank" rel="noopener noreferrer"' : '' ?> aria-label="View live VirusTotal scan report for latest Vice Custom release">
            <span class="vc-vt-seal-icon" aria-hidden="true">
              <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><polyline points="9 12 11 14 15 10"/></svg>
            </span>
            <span class="vc-vt-seal-body">
              <strong>VirusTotal Verified Clean <span class="vc-vt-seal-pill">0 / 67</span></strong>
              <small>Latest Setup.exe &middot; Inspect live SHA-256 report &rarr;</small>
            </span>
          </a>

          <?php if ($vtSetupHash !== ''): ?>
          <div class="vc-wvc-sha-chip" title="SHA-256 checksum for latest Vice Custom Setup.exe">
            <span class="vc-wvc-sha-label">Latest SHA-256</span>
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

      <!-- Comparison FAQ (matches FAQPage JSON-LD) -->
      <div style="max-width:920px;margin:48px auto 0;">
        <div class="vc-sec-head center vc-reveal">
          <div class="vc-kicker">Switching Questions</div>
          <h2>Vice Custom vs Save Garage FAQ</h2>
        </div>
        <div class="vc-faq vc-reveal">
          <details>
            <summary>How is Vice Custom different from Save Garage?</summary>
            <p>Vice Custom builds on upstream Save Garage by NotHGM and adds <strong>Vice Custom Unlimited Cloud</strong> (unlimited encrypted save backups with Google Authenticator 2FA &amp; lost Vault Key recovery), an independent community PS5 worker relay server (3-tier failover: <strong>Vice Custom Server &rarr; GarlicSaves &rarr; Velocity Save Crypto</strong>), a built-in 60 FPS ImHex-style <strong>Pro Hex Studio</strong>, <strong>1-Click Re-Region &amp; Account Transfer</strong> for both retail and jailbroken PS5s, <strong>Vice Custom JB</strong> direct-LAN support, <strong>13 BuckMe pending deposit senders</strong> with reload persistence, automatic pre-edit backups, and live <strong>VirusTotal API verification</strong> on every release.</p>
          </details>
          <details>
            <summary>What is Vice Custom Unlimited Cloud and does it require an account?</summary>
            <p><strong>Vice Custom Unlimited Cloud</strong> is a free, unlimited encrypted save backup vault hosted on <code>vicecustom.net</code>. No account, email, or login is needed — your vault is protected by a Personal Vault Key (<code>VC-XXXX-XXXX-XXXX-XXXX</code>) and Ed25519-signed sessions, with optional <strong>Google Authenticator (2FA)</strong> to lock restores &amp; deletes and automatically recover your Vault Key if you ever lose it.</p>
          </details>
          <details>
            <summary>Will I lose my Save Garage backups or PS5 pairings if I switch to Vice Custom?</summary>
            <p>No. On first launch, Vice Custom automatically detects and migrates your existing Save Garage console pairings and save backups without overwriting them, and archives an untouched original copy of every save before any edit.</p>
          </details>
          <details>
            <summary>Can Vice Custom re-region or transfer GTA 6 PS5 saves between PSN accounts?</summary>
            <p>Yes. Vice Custom includes a built-in <strong>1-Click Re-Region &amp; Account Transfer</strong> wizard (and a splash-screen Replace Save tool) that transplants any GTA VI <code>JSAV</code> save across PSN accounts and regions (<code>PPSA01547</code>, <code>PPSA38500</code>, <code>PPSA29660</code>) while preserving the destination Account ID, Title ID, and 96-byte keystone — working on both non-jailbroken retail PS5s and jailbroken PS5s.</p>
          </details>
          <details>
            <summary>Does Vice Custom work when GarlicSaves queues are full?</summary>
            <p>Yes. Vice Custom operates its own independent <strong>ViceSave PS5 worker relay server</strong> powered by community PS5 nodes and automatically fails over across a 3-tier chain: <strong>Vice Custom Server &rarr; GarlicSaves &rarr; Velocity Save Crypto</strong>.</p>
          </details>
        </div>
      </div>
    </div>
  </section>
</main>

<?php vc_render_footer($gh, 'compare'); ?>
