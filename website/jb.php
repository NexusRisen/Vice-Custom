<?php
declare(strict_types=1);

require_once __DIR__ . '/includes/layout.php';
require_once __DIR__ . '/includes/vc_worker_queue.php';

$gh = vc_github_releases();
$discord = vc_discord_stats();
$latest = $gh['latest'];
$version = $latest['version'] ?? VC_FALLBACK_VERSION;
$installerUrl = $latest['installer']['url'] ?? VC_GITHUB_RELEASES_URL;
$ps5Nodes = vc_worker_online_nodes('ps5', 90);
$ps5Count = count($ps5Nodes);
$ps5Online = $ps5Count > 0 || vc_worker_is_online('ps5');

$breadcrumbs = [
    ['name' => 'Home', 'url' => '/'],
    ['name' => 'Vice Custom JB', 'url' => '/jb'],
];

vc_render_head([
    'gh' => $gh,
    'discord' => $discord,
    'active' => 'jb',
    'path' => '/jb',
    'title' => 'Vice Custom JB - Direct-LAN GTA VI Save Editor for Jailbroken PS5',
    'description' => 'Edit GTA VI story saves directly on your jailbroken PS5 over Wi-Fi or LAN with Vice Custom JB. No PS5 Data Transfer, no cloud queues, no manual FTP. Supports FW <= 13.60 and 14.00-14.42.',
    'keywords' => 'Vice Custom JB, jailbroken PS5 GTA 6 save editor, PS5 JB save editor, vicecustom-jb-ps5.elf, PS5 Payload Manager, elfldr 9021, GTA VI PS5 LAN save editor',
    'breadcrumbs' => $breadcrumbs,
]);
?>

<main class="vc-section" style="padding-top:34px;">
  <div class="vc-wrap">
    <?php vc_render_breadcrumbs($breadcrumbs); ?>

    <div class="vc-sec-head" style="margin-bottom:28px;">
      <div class="vc-kicker">Direct LAN (:9024) · FW &le;13.60 &amp; 14.00–14.42 · Windows, macOS &amp; Linux</div>
      <h1 style="font-family:'Archivo',sans-serif;font-size:clamp(2rem,4.2vw,3.2rem);margin:0 0 12px;">
        Vice Custom <span class="vc-text-sunset">JB</span> for Jailbroken PS5
      </h1>
      <p style="max-width:780px;">
        Already jailbroken — or hosting a PS5 worker for Vice Custom? Switch to <strong>PS5 JB</strong> right in the Vice Custom top bar to pull, edit, and push GTA VI story saves directly over your home Wi-Fi / LAN.
        <strong>No PS5 Data Transfer, no cloud queues, no GarlicSaves account, and no manual FTP.</strong>
      </p>
      <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin-top:18px;">
        <a class="vc-btn vc-btn-sunset" href="<?= vc_e($installerUrl) ?>">
          Download Vice Custom v<?= vc_e($version) ?>
        </a>
        <a class="vc-btn vc-btn-glass" href="/worker/vicecustom-jb-ps5.elf" download="vicecustom-jb-ps5.elf">
          Download vicecustom-jb-ps5.elf
        </a>
        <a class="vc-btn vc-btn-glass" href="/host">
          <span class="vc-dot" style="background:<?= $ps5Online ? '#34d399' : '#fbbf24' ?>;"></span>
          Also Host ViceSave Worker<?= $ps5Online ? ' (' . ($ps5Count > 0 ? $ps5Count : 1) . ' online)' : '' ?>
        </a>
      </div>
    </div>

    <div class="vc-grid-3" style="margin-bottom:28px;">
      <div class="vc-card" style="padding:22px;">
        <div class="vc-kicker" style="margin-bottom:6px;">Step 1 · Auto-Starts for You</div>
        <h2 style="font-family:'Archivo',sans-serif;font-size:1.3rem;margin:0 0 10px;">Run Payload Manager or <code>elfldr</code></h2>
        <p class="vc-muted" style="margin:0;line-height:1.6;">
          Start <strong>Payload Manager</strong> (<code>:8084</code>) or <strong>elfldr</strong> (<code>:9021</code>) on your jailbroken PS5. When you click <strong>Connect &amp; Scan Saves</strong> inside Vice Custom JB, it automatically uploads and starts the bundled <code>vicecustom-jb-ps5.elf</code> for you.
        </p>
      </div>

      <div class="vc-card" style="padding:22px;">
        <div class="vc-kicker" style="margin-bottom:6px;">Step 2 · Read-Only Pull &amp; Backup</div>
        <h2 style="font-family:'Archivo',sans-serif;font-size:1.3rem;margin:0 0 10px;">Pick a Slot &amp; Edit Locally</h2>
        <p class="vc-muted" style="margin:0;line-height:1.6;">
          Enter your PS5 IP, click <strong>Connect &amp; Scan Saves</strong>, and load mission names. Opening a slot mounts a temporary copy on your PS5 only and saves an immutable timestamped backup ZIP on your PC before opening Vice Custom's full editor.
        </p>
      </div>

      <div class="vc-card" style="padding:22px;">
        <div class="vc-kicker" style="margin-bottom:6px;">Step 3 · Verified Atomic Write</div>
        <h2 style="font-family:'Archivo',sans-serif;font-size:1.3rem;margin:0 0 10px;">Send Straight Back Over LAN</h2>
        <p class="vc-muted" style="margin:0;line-height:1.6;">
          Close GTA VI on your PS5, pick your target slot, tick the confirmation box, and click <strong>Send Save to PS5 (LAN)</strong>. Your PS5 backs up the slot to <code>/data/vicecustom-jb/backups/</code>, rebuilds &amp; remount-verifies PFS, and swaps atomically.
        </p>
      </div>
    </div>

    <div class="vc-grid-2" style="margin-bottom:28px;">
      <div class="vc-card" style="padding:24px;">
        <div class="vc-kicker" style="margin-bottom:6px;">Optional Manual Launch</div>
        <h2 style="font-family:'Archivo',sans-serif;font-size:1.45rem;margin:0 0 12px;">Send <code>vicecustom-jb-ps5.elf</code> manually</h2>
        <p class="vc-muted" style="margin:0 0 12px;line-height:1.6;">
          Vice Custom JB auto-deploys the ELF for you, but if you prefer sending it manually via <code>elfldr</code> (<code>:9021</code>) or dropping it into <code>/data/homebrew/</code>:
        </p>
        <div style="margin-bottom:10px;display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
          <label for="vc-jb-site-ip" style="font-size:12.5px;font-weight:600;color:#cbd5f5;">Your PS5 IP:</label>
          <input id="vc-jb-site-ip" type="text" placeholder="192.168.1.50" inputmode="decimal" autocomplete="off" style="padding:7px 11px;border-radius:9px;border:1px solid rgba(255,255,255,0.16);background:rgba(6,9,18,0.85);color:#fff;font:13px ui-monospace,Consolas,monospace;width:165px;">
        </div>
        <div style="font-size:11.5px;text-transform:uppercase;letter-spacing:.06em;color:#93a6c8;font-weight:700;margin-bottom:5px;">Mac / Linux / Git Bash</div>
        <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;background:rgba(6,9,18,0.82);border:1px solid rgba(255,255,255,0.12);border-radius:12px;padding:10px 14px;margin-bottom:10px;">
          <code id="vc-jb-cmd" style="font-family:ui-monospace,Consolas,monospace;font-size:13px;color:#a5f3fc;overflow-x:auto;white-space:nowrap;">cat vicecustom-jb-ps5.elf | nc -w 2 192.168.1.50 9021</code>
          <button type="button" class="vc-btn vc-btn-sm vc-btn-glass" style="flex-shrink:0;" onclick="navigator.clipboard?.writeText(document.getElementById('vc-jb-cmd').textContent);this.textContent='Copied!';setTimeout(()=>this.textContent='Copy',1500)">Copy</button>
        </div>
        <div style="font-size:11.5px;text-transform:uppercase;letter-spacing:.06em;color:#93a6c8;font-weight:700;margin-bottom:5px;">Windows PowerShell</div>
        <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;background:rgba(6,9,18,0.82);border:1px solid rgba(255,255,255,0.12);border-radius:12px;padding:10px 14px;margin-bottom:12px;">
          <code id="vc-jb-ps" style="font-family:ui-monospace,Consolas,monospace;font-size:12.5px;color:#a5f3fc;overflow-x:auto;white-space:nowrap;">$b=[IO.File]::ReadAllBytes("vicecustom-jb-ps5.elf");$c=New-Object Net.Sockets.TcpClient("192.168.1.50",9021);$s=$c.GetStream();$s.Write($b,0,$b.Length);$s.Close();$c.Close()</code>
          <button type="button" class="vc-btn vc-btn-sm vc-btn-glass" style="flex-shrink:0;" onclick="navigator.clipboard?.writeText(document.getElementById('vc-jb-ps').textContent);this.textContent='Copied!';setTimeout(()=>this.textContent='Copy',1500)">Copy</button>
        </div>
        <script>
          document.getElementById('vc-jb-site-ip')?.addEventListener('input', function () {
            const ip = (this.value || '').trim().replace(/[^0-9a-fA-F.:]/g, '') || '192.168.1.50';
            document.getElementById('vc-jb-cmd').textContent = `cat vicecustom-jb-ps5.elf | nc -w 2 ${ip} 9021`;
            document.getElementById('vc-jb-ps').textContent = `$b=[IO.File]::ReadAllBytes("vicecustom-jb-ps5.elf");$c=New-Object Net.Sockets.TcpClient("${ip}",9021);$s=$c.GetStream();$s.Write($b,0,$b.Length);$s.Close();$c.Close()`;
          });
        </script>
        <p class="vc-muted" style="margin:0;font-size:0.9rem;">
          One universal ELF supports <strong>FW &le;13.60</strong> and <strong>14.00–14.42</strong> (built with official <code>ps5-payload-dev/sdk</code> <code>dfcd88c5</code>; works with ElNino on 14.00–14.42 without <code>kstuff</code> or ShadowMount; 14.23–14.42 is community-tested).
        </p>
      </div>

      <div class="vc-card" style="padding:24px;">
        <div class="vc-kicker" style="margin-bottom:6px;">For Jailbreakers Hosting Vice Custom</div>
        <h2 style="font-family:'Archivo',sans-serif;font-size:1.45rem;margin:0 0 12px;">Edit Your Own Saves &amp; Power the Community</h2>
        <p class="vc-muted" style="margin:0 0 12px;line-height:1.65;">
          Already jailbroken and helping host a <strong>ViceSave</strong> PS5 worker (<code>vicesave-ps5.elf</code>) for retail PS5 players?
        </p>
        <ul style="margin:0 0 16px;padding-left:20px;display:grid;gap:9px;color:var(--vc-muted,#b8c4e0);font-size:0.95rem;">
          <li><strong>Instant personal edits:</strong> Use <strong>Vice Custom JB</strong> (<code>:9024</code>) for your own GTA VI story saves at full LAN speed — zero queues, zero Data Transfer wipes, and full access to Vice Custom's 3D Garage, Wardrobe, Trunk Editor, Consumables, and Community Showcase.</li>
          <li><strong>Help retail PS5 players too:</strong> Run <a href="/host" style="color:#67e8f9;">vicesave-ps5.elf</a> in the background when you're not editing to help non-jailbroken PS5 players decrypt and re-sign saves faster.</li>
          <li><strong>Built-in safety guards:</strong> Scanning/pulling never writes to <code>/user/home/.../savedata_prospero/</code>; every push backs up your slot on both PC and PS5, remount-verifies the 96-byte <code>keystone</code>, and swaps atomically via <code>rename()</code>.</li>
        </ul>
        <div style="display:flex;gap:10px;flex-wrap:wrap;">
          <a class="vc-btn vc-btn-sm vc-btn-glass" href="/host">Host a PS5 Worker (/host)</a>
          <a class="vc-btn vc-btn-sm vc-btn-discord" href="<?= vc_e(VC_DISCORD_URL) ?>" target="_blank" rel="noopener noreferrer">
            <span class="vc-dot" style="background:#38e59b;"></span>
            Join Discord &middot; <?= (int)($discord['online'] ?? 0) ?> online
          </a>
        </div>
      </div>
    </div>

    <div class="vc-card" style="padding:22px;">
      <div class="vc-kicker" style="margin-bottom:6px;">Open Source &amp; Credits (GNU GPL v3)</div>
      <p class="vc-muted" style="margin:0;line-height:1.65;font-size:0.94rem;">
        <strong>Vice Custom JB</strong> integrates the open-source direct-LAN PS5 payload and bridge from
        <a href="https://github.com/chewlord76/save-garage-jb-ps5" target="_blank" rel="noopener noreferrer" style="color:#67e8f9;">chewlord76/save-garage-jb-ps5</a>
        and <code>garlic-savemgr</code> CMP modules by <strong>earthonion</strong>, built on <strong>Save Garage</strong> by
        <a href="https://github.com/NotHGM/save-garage" target="_blank" rel="noopener noreferrer" style="color:#67e8f9;">NotHGM</a>.
        Full source for <code>vicecustom-jb-ps5.elf</code> is included in <code>ps5-payload/</code> in the Vice Custom repository.
      </p>
    </div>
  </div>
</main>

<?php vc_render_footer(['gh' => $gh, 'discord' => $discord]); ?>
