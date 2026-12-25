<?php
declare(strict_types=1);

require_once __DIR__ . '/includes/layout.php';
require_once __DIR__ . '/includes/vc_worker_queue.php';

$gh = vc_github_releases();
$discord = vc_discord_stats();
$ps5Nodes = vc_worker_online_nodes('ps5', 90);
$ps5Count = count($ps5Nodes);
$ps5Online = $ps5Count > 0 || vc_worker_is_online('ps5');

$breadcrumbs = [
    ['name' => 'Home', 'url' => '/'],
    ['name' => 'Host a PS5 Worker', 'url' => '/host'],
];

vc_render_head([
    'gh' => $gh,
    'discord' => $discord,
    'active' => 'host',
    'path' => '/host',
    'title' => 'Host a Vice Custom PS5 Worker (Zero Config) - Vice Custom',
    'description' => 'Have a jailbroken PS5? Run vice-worker-ps5.elf to help power Vice Custom save decrypt, encrypt, resign, and transfer-key jobs for the GTA 6 community. Zero config, no key required.',
    'keywords' => 'Vice Custom worker, vice-worker-ps5.elf, jailbroken PS5 host, GTA 6 save worker, PS5 elfldr payload, contribute to Vice Custom',
    'breadcrumbs' => $breadcrumbs,
]);
?>

<main class="vc-section" style="padding-top:34px;">
  <div class="vc-wrap">
    <?php vc_render_breadcrumbs($breadcrumbs); ?>

    <div class="vc-sec-head" style="margin-bottom:28px;">
      <div class="vc-kicker">Community Powered · vice-worker-v1</div>
      <h1 style="font-family:'Archivo',sans-serif;font-size:clamp(2rem,4vw,3.1rem);margin:0 0 12px;">
        Host a <span class="vc-text-lagoon">Vice Custom PS5 Worker</span>
      </h1>
      <p style="max-width:740px;">
        Have a jailbroken PS5? Run <code>vice-worker-ps5.elf</code> in the background to help Vice Custom players pair, decrypt, and re-sign GTA VI saves faster — with <strong>zero setup</strong> and <strong>no worker key or account required</strong>.
      </p>
      <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin-top:18px;">
        <span class="vc-pill" style="background:<?= $ps5Online ? 'rgba(52,211,153,0.18)' : 'rgba(251,191,36,0.18)' ?>;color:<?= $ps5Online ? '#6ee7b7' : '#fde68a' ?>;">
          <span class="vc-dot" style="background:<?= $ps5Online ? '#34d399' : '#fbbf24' ?>;"></span>
          <?= $ps5Online ? (($ps5Count > 0 ? $ps5Count : 1) . ' PS5 Worker' . ($ps5Count > 1 ? 's' : '') . ' Online') : 'PS5 Worker Network: Volunteers Welcome' ?>
        </span>
        <a class="vc-btn vc-btn-sunset" href="/worker/vice-worker-ps5.elf" download>
          Download vice-worker-ps5.elf
        </a>
        <a class="vc-btn vc-btn-glass" href="https://github.com/NexusRisen/garlic-worker/releases/latest" target="_blank" rel="noopener noreferrer">
          GitHub Release &amp; Source
        </a>
      </div>
    </div>

    <div class="vc-grid-2" style="margin-bottom:28px;">
      <div class="vc-card" style="padding:24px;">
        <div class="vc-kicker" style="margin-bottom:6px;">Step 1 &amp; 2 · 60-Second Setup</div>
        <h2 style="font-family:'Archivo',sans-serif;font-size:1.45rem;margin:0 0 12px;">Send the ELF to your jailbroken PS5</h2>
        <ol style="margin:0 0 16px;padding-left:20px;display:grid;gap:10px;color:var(--vc-muted,#b8c4e0);">
          <li>Make sure your jailbroken PS5 is running <strong>elfldr</strong> on port <code>9021</code> (included with Y2JB / etaHEN).</li>
          <li>Download <a href="/worker/vice-worker-ps5.elf" download style="color:#67e8f9;">vice-worker-ps5.elf</a> and send it from your PC (replace <code>&lt;PS5_IP&gt;</code> with your console's IP):</li>
        </ol>
        <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;background:rgba(6,9,18,0.82);border:1px solid rgba(255,255,255,0.12);border-radius:12px;padding:10px 14px;margin-bottom:14px;">
          <code id="vc-host-cmd" style="font-family:ui-monospace,Consolas,monospace;font-size:13px;color:#a5f3fc;overflow-x:auto;white-space:nowrap;">cat vice-worker-ps5.elf | nc -w 2 &lt;PS5_IP&gt; 9021</code>
          <button type="button" class="vc-btn vc-btn-sm vc-btn-glass" style="flex-shrink:0;" onclick="navigator.clipboard?.writeText(document.getElementById('vc-host-cmd').textContent);this.textContent='Copied!';setTimeout(()=>this.textContent='Copy',1500)">Copy</button>
        </div>
        <p class="vc-muted" style="margin:0;font-size:0.93rem;">
          On Windows you can also send <code>vice-worker-ps5.elf</code> using any PS5 payload sender (NetCat GUI, Payload Guest, or elfldr sender) on port <strong>9021</strong>. A PS5 notification pops up confirming <em>Vice Custom Worker started</em>.
        </p>
      </div>

      <div class="vc-card" style="padding:24px;">
        <div class="vc-kicker" style="margin-bottom:6px;">Step 3 · Zero Config</div>
        <h2 style="font-family:'Archivo',sans-serif;font-size:1.45rem;margin:0 0 12px;">Runs automatically in the background</h2>
        <ul style="margin:0 0 16px;padding-left:20px;display:grid;gap:10px;color:var(--vc-muted,#b8c4e0);">
          <li><strong>No key or sign-up needed:</strong> First launch automatically creates <code>/data/vice-worker/config.ini</code> pointed at <code>vicecustom.net:80</code> (<code>pollInterval=5</code>).</li>
          <li><strong>No 24/7 requirement:</strong> Turn your PS5 off or put it in rest mode anytime — Vice Custom automatically fails over when you disconnect.</li>
          <li><strong>Auto-start on boot (optional):</strong> Add <code>vice-worker-ps5.elf</code> to your Y2JB <code>autoloader.txt</code> so it starts silently while you play games.</li>
          <li><strong>Live console logs:</strong> Stream logs anytime with <code>nc &lt;PS5_IP&gt; 9089</code> or view <code>/data/vice-worker/log.txt</code>.</li>
        </ul>
      </div>
    </div>

    <div class="vc-grid-2" style="margin-bottom:28px;">
      <div class="vc-card" style="padding:24px;">
        <div class="vc-kicker" style="margin-bottom:6px;">Exclusive &amp; Safe</div>
        <h2 style="font-family:'Archivo',sans-serif;font-size:1.35rem;margin:0 0 10px;">Locked strictly to Vice Custom</h2>
        <p class="vc-muted" style="margin:0;line-height:1.65;">
          <code>vice-worker-ps5.elf</code> is open-source and hard-locked to <code>vicecustom.net</code> using the mutually-verified <code>vice-worker-v1</code> protocol. It never modifies your personal console saves, processes jobs in isolated temporary directories under <code>/data/vice-worker/work</code>, and deletes every temporary file as soon as a job completes.
        </p>
      </div>

      <div class="vc-card" style="padding:24px;">
        <div class="vc-kicker" style="margin-bottom:6px;">Need help setting up?</div>
        <h2 style="font-family:'Archivo',sans-serif;font-size:1.35rem;margin:0 0 10px;">Join the Vice Custom Discord</h2>
        <p class="vc-muted" style="margin:0 0 16px;line-height:1.65;">
          Want to help host or troubleshoot your jailbroken PS5 setup? Hop into our Discord community — we appreciate every volunteer keeping Vice Custom fast and free for everyone.
        </p>
        <a class="vc-btn vc-btn-sm vc-btn-discord" href="<?= vc_e(VC_DISCORD_URL) ?>" target="_blank" rel="noopener noreferrer">
          <span class="vc-dot" style="background:#38e59b;"></span>
          Join Discord &middot; <?= (int)($discord['online'] ?? 0) ?> online
        </a>
      </div>
    </div>
  </div>
</main>

<?php vc_render_footer(['gh' => $gh, 'discord' => $discord]); ?>
