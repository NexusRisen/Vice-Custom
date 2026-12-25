<?php
declare(strict_types=1);

/**
 * Vice Custom Exclusive Worker HTTP API (/api/vc-worker/*)
 *
 * Only accepts authenticated Vice Custom worker binaries (vice-worker-ps5.elf / vice-worker-ps4.elf)
 * speaking protocol "vice-worker-v1":
 *   - Requires X-VC-Client: vice-custom-worker
 *   - Requires X-VC-Protocol: vice-worker-v1
 *   - Requires X-VC-Worker-Key matching VC_WORKER_KEYS (in gitignored website/includes/garlic_secret.php)
 *   - Emits X-VC-Server: vice-custom-v1 on every authorized response for mutual verification
 */

require_once __DIR__ . '/../includes/config.php';
require_once __DIR__ . '/../includes/vc_worker_queue.php';

@ini_set('display_errors', '0');
@ini_set('html_errors', '0');
@set_time_limit(120);
@ignore_user_abort(true);

$secretFile = __DIR__ . '/../includes/garlic_secret.php';
if (is_file($secretFile)) {
    require_once $secretFile;
}

header('Cache-Control: no-store, no-cache, must-revalidate');
header('X-LiteSpeed-Cache-Control: no-cache');
header('X-Robots-Tag: noindex, nofollow');

function vcw_header(string $name): string
{
    $serverKey = 'HTTP_' . strtoupper(str_replace('-', '_', $name));
    if (isset($_SERVER[$serverKey])) {
        return trim((string)$_SERVER[$serverKey]);
    }
    if (function_exists('getallheaders')) {
        $lower = strtolower($name);
        foreach (getallheaders() as $k => $v) {
            if (strtolower((string)$k) === $lower) {
                return trim((string)$v);
            }
        }
    }
    return '';
}

function vcw_json(int $status, array $payload, bool $withServerId = true): never
{
    while (ob_get_level() > 0) {
        @ob_end_clean();
    }
    http_response_code($status);
    if ($withServerId) {
        header('X-VC-Server: ' . VC_WORKER_SERVER_ID);
    }
    header('Content-Type: application/json; charset=utf-8');
    echo json_encode($payload, JSON_UNESCAPED_SLASHES);
    exit;
}

function vcw_empty(int $status): never
{
    while (ob_get_level() > 0) {
        @ob_end_clean();
    }
    http_response_code($status);
    header('X-VC-Server: ' . VC_WORKER_SERVER_ID);
    header('Content-Length: 0');
    exit;
}

// Strict mutual handshake verification: reject stock garlic-worker or any third-party client
if (vcw_header('X-VC-Client') !== VC_WORKER_CLIENT_ID ||
    vcw_header('X-VC-Protocol') !== VC_WORKER_PROTOCOL) {
    vcw_json(403, ['error' => 'vice_custom_worker_required'], false);
}

$workerKey = vcw_header('X-VC-Worker-Key');
if (!vc_worker_verify_key($workerKey)) {
    vcw_json(403, ['error' => 'invalid_worker_key'], true);
}

$method = strtoupper((string)($_SERVER['REQUEST_METHOD'] ?? 'GET'));
$route = trim((string)($_GET['route'] ?? ''), '/');
if ($route === '') {
    $uriPath = (string)parse_url((string)($_SERVER['REQUEST_URI'] ?? ''), PHP_URL_PATH);
    if (preg_match('#^/api/vc-worker/(.+)$#i', $uriPath, $m)) {
        $route = trim($m[1], '/');
    }
}

function vcw_client_ip(): string
{
    $cfIp = trim((string)($_SERVER['HTTP_CF_CONNECTING_IP'] ?? ''));
    return ($cfIp !== '' && filter_var($cfIp, FILTER_VALIDATE_IP))
        ? $cfIp
        : trim((string)($_SERVER['REMOTE_ADDR'] ?? ''));
}

function vcw_touch_hb(string $platform = 'ps5'): void
{
    vc_worker_touch_heartbeat($platform, vcw_client_ip(), (string)($_SERVER['HTTP_USER_AGENT'] ?? ''));
}

function vcw_job_platform(string $jobId): string
{
    $dir = vc_worker_job_dir($jobId);
    if ($dir !== null) {
        $raw = @file_get_contents($dir . DIRECTORY_SEPARATOR . 'meta.json');
        if (is_string($raw) && $raw !== '') {
            $meta = json_decode($raw, true);
            if (is_array($meta) && (($meta['platform'] ?? '') === 'ps4')) {
                return 'ps4';
            }
        }
    }
    return 'ps5';
}

// 1. GET /api/vc-worker/next?platform=ps5|ps4
if ($route === 'next') {
    if ($method !== 'GET') {
        vcw_json(405, ['error' => 'method_not_allowed']);
    }
    $platform = strtolower(trim((string)($_GET['platform'] ?? 'ps5')));
    if ($platform !== 'ps4') {
        $platform = 'ps5';
    }
    $clientIp = vcw_client_ip();
    $ua = (string)($_SERVER['HTTP_USER_AGENT'] ?? '');
    vc_worker_touch_heartbeat($platform, $clientIp, $ua);
    $nodeId = $platform . '-' . substr(hash('sha256', $platform . '|' . ($clientIp ?: 'unknown')), 0, 8);
    $job = vc_worker_claim_next($platform, $nodeId, $clientIp);
    if ($job !== null) {
        vcw_json(200, $job);
    }
    // Instant pickup via short server-side long-poll for PS5 jobs (up to 8s, 100ms check interval).
    // PS4 returns 204 immediately so PS5 workers alternating platforms never stall on PS4.
    if ($platform === 'ps5') {
        $deadline = microtime(true) + 8.0;
        $lastHb = time();
        while (microtime(true) < $deadline) {
            if (connection_aborted()) {
                exit;
            }
            usleep(100000);
            $job = vc_worker_claim_next($platform, $nodeId, $clientIp);
            if ($job !== null) {
                vc_worker_touch_heartbeat($platform, $clientIp, $ua);
                vcw_json(200, $job);
            }
            if ((time() - $lastHb) >= 5) {
                vc_worker_touch_heartbeat($platform, $clientIp, $ua);
                $lastHb = time();
            }
        }
        vc_worker_touch_heartbeat($platform, $clientIp, $ua);
    }
    vcw_empty(204);
}

// 2. GET /api/vc-worker/jobs/{id}/files
if (preg_match('#^jobs/([a-f0-9]{16,40})/files$#', $route, $m)) {
    if ($method !== 'GET') {
        vcw_json(405, ['error' => 'method_not_allowed']);
    }
    vcw_touch_hb(vcw_job_platform($m[1]));
    $dir = vc_worker_job_dir($m[1]);
    $inZip = $dir ? ($dir . DIRECTORY_SEPARATOR . 'input.zip') : '';
    if (!$inZip || !is_file($inZip)) {
        vcw_json(404, ['error' => 'files_not_found']);
    }
    while (ob_get_level() > 0) {
        @ob_end_clean();
    }
    http_response_code(200);
    header('X-VC-Server: ' . VC_WORKER_SERVER_ID);
    header('Content-Type: application/zip');
    header('Content-Length: ' . (int)filesize($inZip));
    readfile($inZip);
    exit;
}

// 3. POST /api/vc-worker/jobs/{id}/log
if (preg_match('#^jobs/([a-f0-9]{16,40})/log$#', $route, $m)) {
    if ($method !== 'POST') {
        vcw_json(405, ['error' => 'method_not_allowed']);
    }
    vcw_touch_hb(vcw_job_platform($m[1]));
    $dir = vc_worker_job_dir($m[1]);
    if (!$dir || !is_dir($dir)) {
        vcw_json(404, ['error' => 'job_not_found']);
    }
    vcw_json(200, ['ok' => true]);
}

// 4. POST /api/vc-worker/jobs/{id}/status
if (preg_match('#^jobs/([a-f0-9]{16,40})/status$#', $route, $m)) {
    if ($method !== 'POST') {
        vcw_json(405, ['error' => 'method_not_allowed']);
    }
    vcw_touch_hb(vcw_job_platform($m[1]));
    $body = json_decode((string)file_get_contents('php://input', false, null, 0, 8192), true);
    $status = is_array($body) ? strtolower(trim((string)($body['status'] ?? ''))) : '';
    $err = is_array($body) ? trim((string)($body['error'] ?? '')) : '';
    if (!in_array($status, ['running', 'done', 'failed'], true)) {
        vcw_json(400, ['error' => 'invalid_status']);
    }
    if (!vc_worker_update_status($m[1], $status, $err)) {
        vcw_json(404, ['error' => 'job_not_found']);
    }
    vcw_json(200, ['ok' => true]);
}

// 5. POST /api/vc-worker/jobs/{id}/result/init
if (preg_match('#^jobs/([a-f0-9]{16,40})/result/init$#', $route, $m)) {
    if ($method !== 'POST') {
        vcw_json(405, ['error' => 'method_not_allowed']);
    }
    vcw_touch_hb(vcw_job_platform($m[1]));
    $dir = vc_worker_job_dir($m[1]);
    if (!$dir || !is_dir($dir)) {
        vcw_json(404, ['error' => 'job_not_found']);
    }
    $body = json_decode((string)file_get_contents('php://input', false, null, 0, 4096), true);
    $totalSize = is_array($body) ? (int)($body['total_size'] ?? 0) : 0;
    if ($totalSize <= 0 || $totalSize > VC_WORKER_MAX_SIZE) {
        vcw_json(400, ['error' => 'invalid_size']);
    }
    $uploadId = bin2hex(random_bytes(8));
    $upDir = $dir . DIRECTORY_SEPARATOR . 'up_' . $uploadId;
    if (!@mkdir($upDir, 0755, true)) {
        vcw_json(500, ['error' => 'io_error']);
    }
    @file_put_contents($upDir . DIRECTORY_SEPARATOR . 'info.json', json_encode(['total_size' => $totalSize]));
    vcw_json(200, ['upload_id' => $uploadId]);
}

// 6. POST /api/vc-worker/jobs/{id}/result/chunk/{index}?upload_id=...
if (preg_match('#^jobs/([a-f0-9]{16,40})/result/chunk/([0-9]{1,4})$#', $route, $m)) {
    if ($method !== 'POST') {
        vcw_json(405, ['error' => 'method_not_allowed']);
    }
    vcw_touch_hb(vcw_job_platform($m[1]));
    $dir = vc_worker_job_dir($m[1]);
    $uploadId = trim((string)($_GET['upload_id'] ?? ''));
    if (!$dir || !preg_match('/^[a-f0-9]{16}$/', $uploadId)) {
        vcw_json(400, ['error' => 'invalid_upload']);
    }
    $upDir = $dir . DIRECTORY_SEPARATOR . 'up_' . $uploadId;
    if (!is_dir($upDir)) {
        vcw_json(404, ['error' => 'upload_not_found']);
    }
    $chunkIdx = (int)$m[2];
    $chunkPath = $upDir . DIRECTORY_SEPARATOR . sprintf('chunk_%04d.bin', $chunkIdx);
    $src = @fopen('php://input', 'rb');
    $dst = @fopen($chunkPath, 'wb');
    if (!$src || !$dst) {
        if (is_resource($src)) @fclose($src);
        if (is_resource($dst)) @fclose($dst);
        vcw_json(500, ['error' => 'io_error']);
    }
    $written = 0;
    while (!feof($src)) {
        $buf = fread($src, 262144);
        if ($buf === false) break;
        $len = strlen($buf);
        if ($len > 0) {
            $written += $len;
            if ($written > VC_WORKER_MAX_SIZE) {
                @fclose($src);
                @fclose($dst);
                @unlink($chunkPath);
                vcw_json(413, ['error' => 'too_large']);
            }
            fwrite($dst, $buf);
        }
    }
    @fclose($src);
    @fclose($dst);
    vcw_json(200, ['ok' => true, 'bytes' => $written]);
}

// 7. POST /api/vc-worker/jobs/{id}/result/complete
if (preg_match('#^jobs/([a-f0-9]{16,40})/result/complete$#', $route, $m)) {
    if ($method !== 'POST') {
        vcw_json(405, ['error' => 'method_not_allowed']);
    }
    vcw_touch_hb(vcw_job_platform($m[1]));
    $dir = vc_worker_job_dir($m[1]);
    $body = json_decode((string)file_get_contents('php://input', false, null, 0, 4096), true);
    $uploadId = is_array($body) ? trim((string)($body['upload_id'] ?? '')) : '';
    if (!$dir || !preg_match('/^[a-f0-9]{16}$/', $uploadId)) {
        vcw_json(400, ['error' => 'invalid_upload']);
    }
    $upDir = $dir . DIRECTORY_SEPARATOR . 'up_' . $uploadId;
    $outPath = $dir . DIRECTORY_SEPARATOR . 'result.bin';
    if (!is_dir($upDir)) {
        // Idempotent retry: if a previous /complete succeeded and cleaned up $upDir
        // before the response reached the PS5, return 200 instead of 404.
        if (is_file($outPath) && filesize($outPath) > 0) {
            vcw_json(200, ['ok' => true, 'bytes' => (int)filesize($outPath), 'idempotent' => true]);
        }
        vcw_json(404, ['error' => 'upload_not_found']);
    }
    $chunks = @glob($upDir . DIRECTORY_SEPARATOR . 'chunk_*.bin');
    if (!is_array($chunks) || count($chunks) === 0) {
        vcw_json(400, ['error' => 'no_chunks']);
    }
    sort($chunks, SORT_STRING);
    $dst = @fopen($outPath, 'wb');
    if (!$dst) {
        vcw_json(500, ['error' => 'io_error']);
    }
    $total = 0;
    foreach ($chunks as $cf) {
        $src = @fopen($cf, 'rb');
        if (!$src) {
            @fclose($dst);
            @unlink($outPath);
            vcw_json(500, ['error' => 'io_error']);
        }
        while (!feof($src)) {
            $buf = fread($src, 262144);
            if ($buf === false) break;
            $len = strlen($buf);
            if ($len > 0) {
                $total += $len;
                if ($total > VC_WORKER_MAX_SIZE) {
                    @fclose($src);
                    @fclose($dst);
                    @unlink($outPath);
                    vcw_json(413, ['error' => 'too_large']);
                }
                fwrite($dst, $buf);
            }
        }
        @fclose($src);
    }
    @fclose($dst);
    vc_worker_rmdir_recursive($upDir);
    vcw_json(200, ['ok' => true, 'bytes' => $total]);
}

vcw_json(404, ['error' => 'not_found']);
