<?php
declare(strict_types=1);

require_once __DIR__ . '/includes/layout.php';

$gh = vc_github_releases();
$discord = vc_discord_stats();
$latest = $gh['latest'];
$version = $latest['version'] ?? VC_FALLBACK_VERSION;
$releases = $gh['releases'] ?? [];
$shaText = vc_latest_sha256_text($latest);

vc_render_head([
    'gh' => $gh,
    'discord' => $discord,
    'active' => 'releases',
    'path' => '/releases.php',
    'title' => 'Downloads & Update Log - Vice Custom v' . $version,
    'description' => 'Download the latest Vice Custom Windows Setup.exe, Portable ZIP, SHA-256 checksums, and full GitHub release notes.',
]);
?>

<main class="vc-section" style="padding-top:52px;">
  <div class="vc-wrap">
    <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:flex-end;gap:18px;margin-bottom:32px;">
      <div>
        <div class="vc-kicker">GitHub Releases</div>
        <h1 style="font-family:'Archivo',sans-serif;font-size:clamp(2rem,4vw,3.15rem);margin:0 0 10px;">
          Downloads &amp; <span class="vc-text-sunset">Update Log</span>
        </h1>
        <p class="vc-muted" style="margin:0;max-width:650px;">
          Every official Vice Custom build is published on <a href="<?= vc_e(VC_GITHUB_URL) ?>" target="_blank" rel="noopener noreferrer">NexusRisen/Vice-Custom</a> and signed with our Ed25519 release key.
        </p>
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;">
        <a class="vc-btn vc-btn-sunset" href="<?= vc_e($latest['installer']['url'] ?? VC_GITHUB_RELEASES_URL) ?>">Download Setup.exe</a>
        <a class="vc-btn vc-btn-glass" href="<?= vc_e(VC_GITHUB_RELEASES_URL) ?>" target="_blank" rel="noopener noreferrer">Open on GitHub</a>
      </div>
    </div>

    <!-- Verification Guide -->
    <div class="vc-card glow-cyan" style="margin-bottom:30px;">
      <div class="vc-grid-2" style="align-items:center;">
        <div>
          <span class="vc-pill green" style="margin-bottom:10px;">Ed25519 Signed</span>
          <h2 style="font-family:'Archivo',sans-serif;font-size:1.38rem;margin:0 0 8px;">Check your download hash</h2>
          <p class="vc-muted" style="font-size:0.92rem;margin:0;">
            Every release includes <code>SHA256SUMS.txt</code> and <code>SHA256SUMS.txt.sig</code>. The built-in updater checks the signature automatically, or you can double-check the file hash yourself in PowerShell:
          </p>
        </div>
        <div>
          <pre id="vc-ps-verify" class="vc-sha-box" style="margin-top:0;">Get-FileHash .\<?= vc_e($latest['installer']['name'] ?? ('ViceCustom-' . $version . '-Setup.exe')) ?> -Algorithm SHA256</pre>
          <?php if ($shaText !== ''): ?>
          <pre class="vc-sha-box"><?= vc_e($shaText) ?></pre>
          <?php endif; ?>
        </div>
      </div>
    </div>

    <!-- Full Release Archive -->
    <div class="vc-timeline">
      <?php foreach ($releases as $idx => $rel): ?>
      <details class="vc-release-item" <?= $idx < 3 ? 'open' : '' ?>>
        <summary>
          <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;">
            <span class="<?= $idx === 0 ? 'vc-ver-chip' : 'vc-pill pink' ?>"><?= vc_e($rel['tag']) ?></span>
            <span style="font-family:'Archivo',sans-serif;font-size:1.06rem;"><?= vc_e($rel['name']) ?></span>
            <?php if ($idx === 0): ?><span class="vc-pill green">Latest</span><?php endif; ?>
          </div>
          <div style="display:flex;align-items:center;gap:14px;font-size:0.84rem;" class="vc-muted">
            <span><?= vc_e(vc_format_date($rel['published_at'])) ?></span>
            <span><?= (int)$rel['downloads'] ?> downloads</span>
          </div>
        </summary>
        <div class="vc-release-body">
          <?= vc_render_release_markdown((string)$rel['body']) ?>

          <div class="vc-asset-grid" style="margin:18px 0 6px;">
            <?php foreach (($rel['assets'] ?? []) as $asset): ?>
            <a class="vc-asset-card <?= str_ends_with(strtolower($asset['name']), 'setup.exe') ? 'primary' : '' ?>" href="<?= vc_e($asset['url']) ?>">
              <strong style="font-size:0.92rem;word-break:break-all;"><?= vc_e($asset['name']) ?></strong>
              <div style="display:flex;justify-content:space-between;font-size:0.8rem;" class="vc-muted">
                <span><?= vc_e(vc_format_bytes((int)$asset['size'])) ?></span>
                <span><?= (int)$asset['downloads'] ?> dl</span>
              </div>
            </a>
            <?php endforeach; ?>
          </div>
        </div>
      </details>
      <?php endforeach; ?>
    </div>
  </div>
</main>

<?php vc_render_footer($gh); ?>
