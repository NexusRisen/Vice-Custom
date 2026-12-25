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
    'title' => 'Host ViceSave on PS5 (Zero Config) - Vice Custom',
    'description' => 'Have a jailbroken PS5? Run vicesave-ps5.elf to help power Vice Custom save decrypt, encrypt, resign, and transfer-key jobs for the GTA 6 community. Zero config, no key required.',
    'keywords' => 'ViceSave, vicesave-ps5.elf, jailbroken PS5 host, GTA 6 save worker, PS5 elfldr payload, contribute to Vice Custom',
    'breadcrumbs' => $breadcrumbs,
]);
?>

<main class="vc-section" style="padding-top:34px;">
  <div class="vc-wrap">
    <?php vc_render_breadcrumbs($breadcrumbs); ?>

    <div class="vc-sec-head" style="margin-bottom:28px;">
      <div class="vc-kicker">Community Powered · vice-worker-v1</div>
      <h1 style="font-family:'Archivo',sans-serif;font-size:clamp(2rem,4vw,3.1rem);margin:0 0 12px;">
        Host <span class="vc-text-lagoon">ViceSave</span> on PS5
      </h1>
      <p style="max-width:740px;">
        Have a jailbroken PS5? Run <code>vicesave-ps5.elf</code> in the background to help Vice Custom players pair, decrypt, and re-sign GTA VI saves faster — with <strong>zero setup</strong> and <strong>no worker key or account required</strong>.
      </p>
      <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin-top:18px;">
        <span class="vc-pill" style="background:<?= $ps5Online ? 'rgba(52,211,153,0.18)' : 'rgba(251,191,36,0.18)' ?>;color:<?= $ps5Online ? '#6ee7b7' : '#fde68a' ?>;">
          <span class="vc-dot" style="background:<?= $ps5Online ? '#34d399' : '#fbbf24' ?>;"></span>
          <?= $ps5Online ? (($ps5Count > 0 ? $ps5Count : 1) . ' PS5 Worker' . ($ps5Count > 1 ? 's' : '') . ' Online') : 'PS5 Worker Network: Volunteers Welcome' ?>
        </span>
        <a class="vc-btn vc-btn-sunset" href="/worker/vicesave-ps5.elf" download>
          Download vicesave-ps5.elf
        </a>
        <a class="vc-btn vc-btn-glass" href="https://github.com/NexusRisen/garlic-worker/releases/latest" target="_blank" rel="noopener noreferrer">
          GitHub Release &amp; Source
        </a>
        <a class="vc-btn vc-btn-glass" href="/jb">
          Edit Your Own Saves (Vice Custom JB)
        </a>
      </div>
    </div>

    <div class="vc-grid-2" style="margin-bottom:28px;">
      <div class="vc-card" style="padding:24px;">
        <div class="vc-kicker" style="margin-bottom:6px;">Step 1 &amp; 2 · 60-Second Setup</div>
        <h2 style="font-family:'Archivo',sans-serif;font-size:1.45rem;margin:0 0 12px;">Send the ELF to your jailbroken PS5</h2>
        <ol style="margin:0 0 14px;padding-left:20px;display:grid;gap:10px;color:var(--vc-muted,#b8c4e0);">
          <li>Make sure your jailbroken PS5 is running <strong>elfldr</strong> on port <code>9021</code> (included with Y2JB / etaHEN).</li>
          <li>Download <a href="/worker/vicesave-ps5.elf" download style="color:#67e8f9;">vicesave-ps5.elf</a> (no need to edit the file itself).</li>
          <li>Type your PS5's local IP below (from <em>Settings → Network → View Connection Status</em>) and run the command from your PC to send the file to your PS5:</li>
        </ol>
        <div style="margin-bottom:10px;display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
          <label for="vc-ps5-ip" style="font-size:12.5px;font-weight:600;color:#cbd5f5;">Your PS5 IP:</label>
          <input id="vc-ps5-ip" type="text" placeholder="192.168.1.50" inputmode="decimal" autocomplete="off" style="padding:7px 11px;border-radius:9px;border:1px solid rgba(255,255,255,0.16);background:rgba(6,9,18,0.85);color:#fff;font:13px ui-monospace,Consolas,monospace;width:165px;">
        </div>
        <div style="font-size:11.5px;text-transform:uppercase;letter-spacing:.06em;color:#93a6c8;font-weight:700;margin-bottom:5px;">Mac / Linux / Git Bash</div>
        <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;background:rgba(6,9,18,0.82);border:1px solid rgba(255,255,255,0.12);border-radius:12px;padding:10px 14px;margin-bottom:10px;">
          <code id="vc-host-cmd" style="font-family:ui-monospace,Consolas,monospace;font-size:13px;color:#a5f3fc;overflow-x:auto;white-space:nowrap;">cat vicesave-ps5.elf | nc -w 2 192.168.1.50 9021</code>
          <button type="button" class="vc-btn vc-btn-sm vc-btn-glass" style="flex-shrink:0;" onclick="navigator.clipboard?.writeText(document.getElementById('vc-host-cmd').textContent);this.textContent='Copied!';setTimeout(()=>this.textContent='Copy',1500)">Copy</button>
        </div>
        <div style="font-size:11.5px;text-transform:uppercase;letter-spacing:.06em;color:#93a6c8;font-weight:700;margin-bottom:5px;">Windows PowerShell</div>
        <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;background:rgba(6,9,18,0.82);border:1px solid rgba(255,255,255,0.12);border-radius:12px;padding:10px 14px;margin-bottom:14px;">
          <code id="vc-host-ps" style="font-family:ui-monospace,Consolas,monospace;font-size:12.5px;color:#a5f3fc;overflow-x:auto;white-space:nowrap;">$b=[IO.File]::ReadAllBytes("vicesave-ps5.elf");$c=New-Object Net.Sockets.TcpClient("192.168.1.50",9021);$s=$c.GetStream();$s.Write($b,0,$b.Length);$s.Close();$c.Close()</code>
          <button type="button" class="vc-btn vc-btn-sm vc-btn-glass" style="flex-shrink:0;" onclick="navigator.clipboard?.writeText(document.getElementById('vc-host-ps').textContent);this.textContent='Copied!';setTimeout(()=>this.textContent='Copy',1500)">Copy</button>
        </div>
        <script>
          document.getElementById('vc-ps5-ip')?.addEventListener('input', function () {
            const ip = (this.value || '').trim().replace(/[^0-9a-fA-F.:]/g, '') || '192.168.1.50';
            document.getElementById('vc-host-cmd').textContent = `cat vicesave-ps5.elf | nc -w 2 ${ip} 9021`;
            document.getElementById('vc-host-ps').textContent = `$b=[IO.File]::ReadAllBytes("vicesave-ps5.elf");$c=New-Object Net.Sockets.TcpClient("${ip}",9021);$s=$c.GetStream();$s.Write($b,0,$b.Length);$s.Close();$c.Close()`;
          });
        </script>
        <p class="vc-muted" style="margin:0;font-size:0.93rem;">
          You can also send <code>vicesave-ps5.elf</code> using any PS5 payload sender GUI (NetCat GUI / Payload Sender) on port <strong>9021</strong>, or drop it directly into your PS5's Y2JB <code>autoloader.txt</code>. A PS5 notification pops up confirming <em>ViceSave started</em>.
        </p>
      </div>

      <div class="vc-card" style="padding:24px;">
        <div class="vc-kicker" style="margin-bottom:6px;">Easy Alternative · No PC Commands</div>
        <h2 style="font-family:'Archivo',sans-serif;font-size:1.45rem;margin:0 0 12px;">Launch from PS5 Homebrew (<code>/data/homebrew</code>)</h2>
        <ol style="margin:0 0 14px;padding-left:20px;display:grid;gap:10px;color:var(--vc-muted,#b8c4e0);">
          <li>Connect to your jailbroken PS5 via FTP (or open PS5-Xplorer) and open the <code>/data/</code> folder.</li>
          <li>Create a folder labeled <code>homebrew</code> inside <code>/data/</code> so the path is <code>/data/homebrew</code>.</li>
          <li>Copy <a href="/worker/vicesave-ps5.elf" download style="color:#67e8f9;">vicesave-ps5.elf</a> into <code>/data/homebrew/</code>.</li>
          <li>Open your PS5 Homebrew Launcher — <code>vicesave-ps5.elf</code> appears and launches right away with zero extra config.</li>
        </ol>
        <div style="border-top:1px solid rgba(255,255,255,0.09);padding-top:14px;margin-top:14px;">
          <div class="vc-kicker" style="margin-bottom:6px;">Step 3 · Zero Config Background Service</div>
          <ul style="margin:0;padding-left:20px;display:grid;gap:9px;color:var(--vc-muted,#b8c4e0);font-size:0.94rem;">
            <li><strong>No key or sign-up needed:</strong> First launch creates <code>/data/vicesave/config.ini</code> pointed at <code>vicecustom.net:80</code> (<code>pollInterval=1</code>).</li>
            <li><strong>No 24/7 requirement:</strong> Turn your PS5 off or use rest mode anytime — Vice Custom automatically fails over to GarlicSaves when you disconnect or while busy.</li>
            <li><strong>Auto-start on boot (optional):</strong> Add <code>vicesave-ps5.elf</code> to your Y2JB <code>autoloader.txt</code> so it runs silently while you play.</li>
            <li><strong>Live console logs:</strong> Stream logs with <code>nc &lt;PS5_IP&gt; 9089</code> or read <code>/data/vicesave/log.txt</code>.</li>
          </ul>
        </div>
      </div>
    </div>

    <div class="vc-grid-2" style="margin-bottom:28px;">
      <div class="vc-card" style="padding:24px;">
        <div class="vc-kicker" style="margin-bottom:6px;">Exclusive &amp; Safe</div>
        <h2 style="font-family:'Archivo',sans-serif;font-size:1.35rem;margin:0 0 10px;">Locked strictly to Vice Custom</h2>
        <p class="vc-muted" style="margin:0;line-height:1.65;">
          <code>vicesave-ps5.elf</code> is open-source and hard-locked to <code>vicecustom.net</code> using the mutually-verified <code>vice-worker-v1</code> protocol. It never modifies your personal console saves, processes jobs in isolated temporary directories under <code>/data/vicesave/work</code>, and deletes every temporary file as soon as a job completes.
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
