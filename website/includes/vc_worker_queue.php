<?php
declare(strict_types=1);

/**
 * Vice Custom Exclusive Worker Queue (protocol: vice-worker-v1)
 *
 * File-backed job queue bridging website/api/relay.php (Vice Custom desktop app)
 * and website/api/vc_worker.php (PS5/PS4 vice-worker ELF).
 *
 * All transient files live under VC_CACHE_DIR/vc_worker_queue (blocked by .htaccess)
 * and are deleted immediately after job completion or expiry.
 */

const VC_WORKER_PROTOCOL  = 'vice-worker-v1';
const VC_WORKER_CLIENT_ID = 'vice-custom-worker';
const VC_WORKER_SERVER_ID = 'vice-custom-v1';
const VC_WORKER_QUEUE_DIR = VC_CACHE_DIR . DIRECTORY_SEPARATOR . 'vc_worker_queue';
const VC_WORKER_HB_FILE   = VC_CACHE_DIR . DIRECTORY_SEPARATOR . 'vc_worker_heartbeats.json';
const VC_WORKER_LOCK_FILE = VC_CACHE_DIR . DIRECTORY_SEPARATOR . 'vc_worker_queue.lock';
const VC_WORKER_JOB_TTL        = 600; // auto-prune abandoned jobs after 10 minutes
const VC_WORKER_MAX_SIZE       = 64 * 1024 * 1024;
const VC_WORKER_QUEUE_PER_NODE = 6;   // 1 running + up to 5 waiting in FIFO queue per online worker

function vc_worker_configured_keys(): array
{
    $keys = [];
    if (defined('VC_WORKER_KEYS') && is_array(VC_WORKER_KEYS)) {
        foreach (VC_WORKER_KEYS as $k) {
            $s = trim((string)$k);
            if (strlen($s) >= 16) {
                $keys[] = $s;
            }
        }
    }
    if (defined('VC_WORKER_KEY')) {
        $s = trim((string)VC_WORKER_KEY);
        if (strlen($s) >= 16) {
            $keys[] = $s;
        }
    }
    $env = trim((string)(getenv('VC_WORKER_KEY') ?: ''));
    if (strlen($env) >= 16) {
        $keys[] = $env;
    }
    return array_values(array_unique($keys));
}

function vc_worker_verify_key(string $candidate): bool
{
    $configured = vc_worker_configured_keys();
    // Open community hosting mode: when no VC_WORKER_KEYS are configured on the server,
    // any genuine Vice Custom worker (verified by X-VC-Client + X-VC-Protocol) can host jobs.
    if (count($configured) === 0) {
        return true;
    }
    $candidate = trim($candidate);
    if ($candidate === '' || strlen($candidate) < 16) {
        return false;
    }
    foreach ($configured as $valid) {
        if (hash_equals($valid, $candidate)) {
            return true;
        }
    }
    return false;
}

function vc_worker_ensure_dirs(): void
{
    if (!is_dir(VC_CACHE_DIR)) {
        @mkdir(VC_CACHE_DIR, 0755, true);
    }
    if (!is_dir(VC_WORKER_QUEUE_DIR)) {
        @mkdir(VC_WORKER_QUEUE_DIR, 0755, true);
    }
}

function vc_worker_touch_heartbeat(string $platform, string $clientIp = '', string $userAgent = ''): void
{
    vc_worker_ensure_dirs();
    $platform = ($platform === 'ps4') ? 'ps4' : 'ps5';
    $now = time();
    $ver = '';
    if (preg_match('#vice-custom-worker/([A-Za-z0-9._-]+)#i', $userAgent, $m)) {
        $ver = $m[1];
    }
    $cleanIp = trim($clientIp);
    if ($cleanIp === '' || !filter_var($cleanIp, FILTER_VALIDATE_IP)) {
        $cleanIp = 'unknown';
    }
    $nodeKey = $platform . '-' . substr(hash('sha256', $platform . '|' . $cleanIp), 0, 8);

    $fp = @fopen(VC_WORKER_HB_FILE, 'c+');
    if (!$fp) {
        return;
    }
    if (@flock($fp, LOCK_EX)) {
        $raw = stream_get_contents($fp);
        $data = is_string($raw) && $raw !== '' ? json_decode($raw, true) : null;
        if (!is_array($data)) {
            $data = [];
        }
        $data[$platform] = $now;
        $nodes = isset($data['nodes']) && is_array($data['nodes']) ? $data['nodes'] : [];
        $prev = isset($nodes[$nodeKey]) && is_array($nodes[$nodeKey]) ? $nodes[$nodeKey] : [];
        $prevLast = (int)($prev['last_seen'] ?? 0);
        $prevFirst = (int)($prev['first_seen'] ?? 0);
        // Treat a gap > 60s (or invalid first_seen) as a fresh worker session so uptime & polls reset cleanly.
        $freshSession = ($prevLast <= 0 || ($now - $prevLast) > 60 || $prevFirst <= 0 || $prevFirst > $now);
        $nodes[$nodeKey] = [
            'id' => $nodeKey,
            'platform' => $platform,
            'ip' => $cleanIp,
            'version' => $ver !== '' ? $ver : (string)($prev['version'] ?? ''),
            'first_seen' => $freshSession ? $now : $prevFirst,
            'last_seen' => $now,
            'polls' => $freshSession ? 1 : ((int)($prev['polls'] ?? 0) + 1),
        ];
        // Prune nodes silent for >2 minutes
        foreach ($nodes as $k => $info) {
            if (!is_array($info) || ($now - (int)($info['last_seen'] ?? 0)) > 120) {
                unset($nodes[$k]);
            }
        }
        $data['nodes'] = $nodes;
        ftruncate($fp, 0);
        rewind($fp);
        fwrite($fp, json_encode($data, JSON_UNESCAPED_SLASHES));
        @flock($fp, LOCK_UN);
    }
    @fclose($fp);
}

function vc_worker_online_nodes(string $platform = 'ps5', int $maxAgeSec = 90): array
{
    if (!is_file(VC_WORKER_HB_FILE)) {
        return [];
    }
    $raw = @file_get_contents(VC_WORKER_HB_FILE);
    if (!is_string($raw) || $raw === '') {
        return [];
    }
    $data = json_decode($raw, true);
    if (!is_array($data) || !isset($data['nodes']) || !is_array($data['nodes'])) {
        return [];
    }
    $now = time();
    $out = [];
    foreach ($data['nodes'] as $info) {
        if (!is_array($info)) {
            continue;
        }
        if ($platform !== 'all' && (($info['platform'] ?? 'ps5') !== $platform)) {
            continue;
        }
        $last = (int)($info['last_seen'] ?? 0);
        $age = max(0, $now - $last);
        if ($last <= 0 || $age > $maxAgeSec) {
            continue;
        }
        $first = (int)($info['first_seen'] ?? $last);
        if ($first <= 0 || $first > $last) {
            $first = $last;
        }
        $out[] = [
            'id' => (string)($info['id'] ?? ''),
            'platform' => (string)($info['platform'] ?? 'ps5'),
            'ip' => (string)($info['ip'] ?? 'unknown'),
            'version' => (string)($info['version'] ?? ''),
            'age' => $age,
            'uptime' => max(0, $now - $first),
            'polls' => max(1, (int)($info['polls'] ?? 1)),
            'first_seen' => $first,
            'last_seen' => $last,
        ];
    }
    usort($out, static fn(array $a, array $b): int => ($a['first_seen'] <=> $b['first_seen']) ?: strcmp($a['id'], $b['id']));
    return $out;
}

function vc_worker_is_online(string $platform = 'ps5', int $maxAgeSec = 30): bool
{
    if (!is_file(VC_WORKER_HB_FILE)) {
        return false;
    }
    $raw = @file_get_contents(VC_WORKER_HB_FILE);
    if (!is_string($raw) || $raw === '') {
        return false;
    }
    $data = json_decode($raw, true);
    if (!is_array($data)) {
        return false;
    }
    $ts = (int)($data[$platform] ?? 0);
    return ($ts > 0 && (time() - $ts) <= $maxAgeSec);
}

/**
 * Atomically acquire one queue slot for online Vice Custom workers (non-blocking flock).
 * Allows up to VC_WORKER_QUEUE_PER_NODE concurrent/queued jobs per online worker so users
 * wait briefly in the ViceSave FIFO queue instead of immediately bouncing to GarlicSaves.
 * Returns the held lock file resource, or null if the queue is completely full.
 */
function vc_worker_try_acquire_slot(string $platform = 'ps5', int $maxAgeSec = 30)
{
    vc_worker_ensure_dirs();
    $platform = ($platform === 'ps4') ? 'ps4' : 'ps5';
    $nodes = vc_worker_online_nodes($platform, $maxAgeSec);
    $workers = max(1, count($nodes));
    $cap = $workers * VC_WORKER_QUEUE_PER_NODE;
    for ($i = 0; $i < $cap; $i++) {
        $lockPath = VC_WORKER_QUEUE_DIR . DIRECTORY_SEPARATOR . $platform . '_crypt_' . $i . '.lock';
        $fp = @fopen($lockPath, 'c+b');
        if (!$fp) {
            continue;
        }
        if (@flock($fp, LOCK_EX | LOCK_NB)) {
            @ftruncate($fp, 0);
            @fwrite($fp, (string)time());
            @fflush($fp);
            return $fp;
        }
        @fclose($fp);
    }
    return null;
}

function vc_worker_release_slot(&$fp): void
{
    if (is_resource($fp)) {
        @flock($fp, LOCK_UN);
        @fclose($fp);
    }
    $fp = null;
}

/**
 * Count active (queued/claimed/running) save jobs for a platform on disk.
 * Covers async-polled jobs that do not hold a PHP flock while waiting.
 */
function vc_worker_count_active_jobs(string $platform = 'ps5', int $maxAgeSec = 300): int
{
    if (!is_dir(VC_WORKER_QUEUE_DIR)) {
        return 0;
    }
    $platform = ($platform === 'ps4') ? 'ps4' : 'ps5';
    $now = time();
    $count = 0;
    $entries = @scandir(VC_WORKER_QUEUE_DIR);
    if (!is_array($entries)) {
        return 0;
    }
    foreach ($entries as $d) {
        if ($d === '.' || $d === '..') {
            continue;
        }
        $metaPath = VC_WORKER_QUEUE_DIR . DIRECTORY_SEPARATOR . $d . DIRECTORY_SEPARATOR . 'meta.json';
        if (!is_file($metaPath)) {
            continue;
        }
        $raw = @file_get_contents($metaPath);
        $meta = is_string($raw) ? json_decode($raw, true) : null;
        if (!is_array($meta)) {
            continue;
        }
        if (($meta['platform'] ?? 'ps5') !== $platform) {
            continue;
        }
        if (($meta['operation'] ?? '') === 'ppr_derive') {
            continue;
        }
        $st = strtolower((string)($meta['status'] ?? ''));
        if (!in_array($st, ['queued', 'claimed', 'running'], true)) {
            continue;
        }
        $upd = (int)($meta['updated_at'] ?? ($meta['created_at'] ?? 0));
        if ($upd > 0 && ($now - $upd) > $maxAgeSec) {
            continue;
        }
        $count++;
    }
    return $count;
}

/**
 * Count how many worker queue slots are currently held without blocking.
 * Returns ['active' => int, 'capacity' => int, 'workers' => int, 'busy' => bool].
 */
function vc_worker_slot_usage(string $platform = 'ps5', int $maxAgeSec = 30): array
{
    vc_worker_ensure_dirs();
    $platform = ($platform === 'ps4') ? 'ps4' : 'ps5';
    $nodes = vc_worker_online_nodes($platform, $maxAgeSec);
    $workers = max(1, count($nodes));
    $cap = $workers * VC_WORKER_QUEUE_PER_NODE;
    $lockActive = 0;
    for ($i = 0; $i < $cap; $i++) {
        $lockPath = VC_WORKER_QUEUE_DIR . DIRECTORY_SEPARATOR . $platform . '_crypt_' . $i . '.lock';
        if (!is_file($lockPath)) {
            continue;
        }
        $fp = @fopen($lockPath, 'c+b');
        if (!$fp) {
            continue;
        }
        if (@flock($fp, LOCK_EX | LOCK_NB)) {
            @flock($fp, LOCK_UN);
            @fclose($fp);
        } else {
            @fclose($fp);
            $lockActive++;
        }
    }
    $jobActive = vc_worker_count_active_jobs($platform);
    $active = max($lockActive, $jobActive);
    return ['active' => $active, 'capacity' => $cap, 'workers' => $workers, 'busy' => ($active >= $cap)];
}

function vc_worker_read_meta(string $jobId): ?array
{
    $dir = vc_worker_job_dir($jobId);
    if ($dir === null) {
        return null;
    }
    $metaPath = $dir . DIRECTORY_SEPARATOR . 'meta.json';
    if (!is_file($metaPath)) {
        return null;
    }
    $raw = @file_get_contents($metaPath);
    $meta = is_string($raw) ? json_decode($raw, true) : null;
    return is_array($meta) ? $meta : null;
}

function vc_worker_queue_position(string $jobId, string $platform = 'ps5'): int
{
    if (!is_dir(VC_WORKER_QUEUE_DIR)) {
        return 0;
    }
    $platform = ($platform === 'ps4') ? 'ps4' : 'ps5';
    $targetMeta = vc_worker_read_meta($jobId);
    if (!is_array($targetMeta) || strtolower((string)($targetMeta['status'] ?? '')) !== 'queued') {
        return 0;
    }
    $targetCreated = (int)($targetMeta['created_at'] ?? 0);
    $ahead = 0;
    $entries = @scandir(VC_WORKER_QUEUE_DIR);
    if (!is_array($entries)) {
        return 1;
    }
    foreach ($entries as $d) {
        if ($d === '.' || $d === '..' || $d === $jobId) {
            continue;
        }
        $metaPath = VC_WORKER_QUEUE_DIR . DIRECTORY_SEPARATOR . $d . DIRECTORY_SEPARATOR . 'meta.json';
        if (!is_file($metaPath)) {
            continue;
        }
        $raw = @file_get_contents($metaPath);
        $m = is_string($raw) ? json_decode($raw, true) : null;
        if (!is_array($m) || ($m['platform'] ?? 'ps5') !== $platform) {
            continue;
        }
        if (strtolower((string)($m['status'] ?? '')) === 'queued' && (int)($m['created_at'] ?? 0) <= $targetCreated) {
            $ahead++;
        }
    }
    return $ahead + 1;
}

function vc_worker_job_dir(string $jobId): ?string
{
    if (!preg_match('/^[a-f0-9]{16,40}$/', $jobId)) {
        return null;
    }
    return VC_WORKER_QUEUE_DIR . DIRECTORY_SEPARATOR . $jobId;
}

function vc_worker_rmdir_recursive(string $dir): void
{
    if (!is_dir($dir)) {
        return;
    }
    $items = @scandir($dir);
    if (!is_array($items)) {
        return;
    }
    foreach ($items as $item) {
        if ($item === '.' || $item === '..') {
            continue;
        }
        $p = $dir . DIRECTORY_SEPARATOR . $item;
        if (is_dir($p) && !is_link($p)) {
            vc_worker_rmdir_recursive($p);
        } else {
            @unlink($p);
        }
    }
    @rmdir($dir);
}

function vc_worker_prune_expired(): void
{
    if (!is_dir(VC_WORKER_QUEUE_DIR)) {
        return;
    }
    $now = time();
    $dirs = @scandir(VC_WORKER_QUEUE_DIR);
    if (!is_array($dirs)) {
        return;
    }
    foreach ($dirs as $d) {
        if ($d === '.' || $d === '..') {
            continue;
        }
        $p = VC_WORKER_QUEUE_DIR . DIRECTORY_SEPARATOR . $d;
        if (!is_dir($p)) {
            continue;
        }
        $mt = @filemtime($p);
        if ($mt !== false && ($now - $mt) > VC_WORKER_JOB_TTL) {
            vc_worker_rmdir_recursive($p);
        }
    }
}

function vc_worker_pack_stored_zip(string $srcPath, string $entryName, string $destZip): bool
{
    if (!class_exists('ZipArchive') || !is_file($srcPath)) {
        return false;
    }
    $zip = new ZipArchive();
    if ($zip->open($destZip, ZipArchive::CREATE | ZipArchive::OVERWRITE) !== true) {
        return false;
    }
    $ok = $zip->addFile($srcPath, $entryName);
    if ($ok) {
        $zip->setCompressionName($entryName, ZipArchive::CM_STORE);
    }
    $zip->close();
    return $ok && is_file($destZip);
}

function vc_worker_repack_stored_zip(string $srcZip, string $destZip): bool
{
    if (!class_exists('ZipArchive') || !is_file($srcZip)) {
        return false;
    }
    $zin = new ZipArchive();
    if ($zin->open($srcZip) !== true) {
        return false;
    }
    $zout = new ZipArchive();
    if ($zout->open($destZip, ZipArchive::CREATE | ZipArchive::OVERWRITE) !== true) {
        $zin->close();
        return false;
    }
    for ($i = 0; $i < $zin->numFiles; $i++) {
        $stat = $zin->statIndex($i);
        if (!is_array($stat)) {
            continue;
        }
        $name = (string)($stat['name'] ?? '');
        if ($name === '' || str_contains($name, '..') || str_starts_with($name, '/')) {
            continue;
        }
        if (str_ends_with($name, '/')) {
            $zout->addEmptyDir($name);
        } else {
            $data = $zin->getFromIndex($i);
            if ($data === false) {
                $zin->close();
                $zout->close();
                @unlink($destZip);
                return false;
            }
            $zout->addFromString($name, $data);
            $zout->setCompressionName($name, ZipArchive::CM_STORE);
        }
    }
    $zin->close();
    $zout->close();
    return is_file($destZip);
}

function vc_worker_enqueue_job(string $platform, string $operation, array $params, ?string $inputZipPath = null, array $extraMeta = []): ?string
{
    vc_worker_ensure_dirs();
    vc_worker_prune_expired();

    $jobId = bin2hex(random_bytes(12));
    $dir = vc_worker_job_dir($jobId);
    if ($dir === null || !@mkdir($dir, 0755, true)) {
        return null;
    }

    if ($inputZipPath !== null) {
        $destInput = $dir . DIRECTORY_SEPARATOR . 'input.zip';
        if (!@copy($inputZipPath, $destInput)) {
            vc_worker_rmdir_recursive($dir);
            return null;
        }
    }

    $meta = array_merge([
        'id' => $jobId,
        'platform' => ($platform === 'ps4') ? 'ps4' : 'ps5',
        'operation' => $operation,
        'params' => $params,
        'status' => 'queued',
        'error' => '',
        'created_at' => time(),
        'updated_at' => time(),
    ], $extraMeta);
    $metaPath = $dir . DIRECTORY_SEPARATOR . 'meta.json';
    if (@file_put_contents($metaPath, json_encode($meta, JSON_UNESCAPED_SLASHES), LOCK_EX) === false) {
        vc_worker_rmdir_recursive($dir);
        return null;
    }
    return $jobId;
}

function vc_worker_claim_next(string $platform, string $workerNode = '', string $workerIp = ''): ?array
{
    vc_worker_ensure_dirs();
    $platform = ($platform === 'ps4') ? 'ps4' : 'ps5';

    $lockFp = @fopen(VC_WORKER_LOCK_FILE, 'c+');
    if (!$lockFp) {
        return null;
    }
    $claimed = null;
    if (@flock($lockFp, LOCK_EX)) {
        $entries = @scandir(VC_WORKER_QUEUE_DIR);
        $candidates = [];
        if (is_array($entries)) {
            foreach ($entries as $d) {
                if ($d === '.' || $d === '..') {
                    continue;
                }
                $metaPath = VC_WORKER_QUEUE_DIR . DIRECTORY_SEPARATOR . $d . DIRECTORY_SEPARATOR . 'meta.json';
                if (!is_file($metaPath)) {
                    continue;
                }
                $raw = @file_get_contents($metaPath);
                $meta = is_string($raw) ? json_decode($raw, true) : null;
                if (!is_array($meta)) {
                    continue;
                }
                if (($meta['status'] ?? '') !== 'queued') {
                    continue;
                }
                if (($meta['platform'] ?? 'ps5') !== $platform) {
                    continue;
                }
                $candidates[] = ['path' => $metaPath, 'meta' => $meta];
            }
        }
        // Prioritize fast transfer-key derivations (ppr_derive) ahead of save jobs, then FIFO by created_at
        usort($candidates, static function (array $a, array $b): int {
            $pa = (($a['meta']['operation'] ?? '') === 'ppr_derive') ? 0 : 1;
            $pb = (($b['meta']['operation'] ?? '') === 'ppr_derive') ? 0 : 1;
            if ($pa !== $pb) {
                return $pa <=> $pb;
            }
            return ((int)($a['meta']['created_at'] ?? 0)) <=> ((int)($b['meta']['created_at'] ?? 0));
        });

        if (count($candidates) > 0) {
            $pick = $candidates[0];
            $meta = $pick['meta'];
            $meta['status'] = 'claimed';
            $meta['updated_at'] = time();
            if ($workerNode !== '') {
                $meta['worker_node'] = $workerNode;
            }
            if ($workerIp !== '') {
                $meta['worker_ip'] = $workerIp;
            }
            @file_put_contents($pick['path'], json_encode($meta, JSON_UNESCAPED_SLASHES), LOCK_EX);
            $claimed = [
                'id' => (string)$meta['id'],
                'operation' => (string)$meta['operation'],
                'params' => is_array($meta['params'] ?? null) ? $meta['params'] : new stdClass(),
            ];
        }
        @flock($lockFp, LOCK_UN);
    }
    @fclose($lockFp);
    return $claimed;
}

function vc_worker_update_status(string $jobId, string $status, string $error = ''): bool
{
    $dir = vc_worker_job_dir($jobId);
    if ($dir === null) {
        return false;
    }
    $metaPath = $dir . DIRECTORY_SEPARATOR . 'meta.json';
    if (!is_file($metaPath)) {
        return false;
    }
    $fp = @fopen($metaPath, 'c+');
    if (!$fp) {
        return false;
    }
    $ok = false;
    if (@flock($fp, LOCK_EX)) {
        $raw = stream_get_contents($fp);
        $meta = is_string($raw) ? json_decode($raw, true) : null;
        if (is_array($meta)) {
            $meta['status'] = $status;
            if ($error !== '') {
                $meta['error'] = substr($error, 0, 500);
            }
            $meta['updated_at'] = time();
            ftruncate($fp, 0);
            rewind($fp);
            fwrite($fp, json_encode($meta, JSON_UNESCAPED_SLASHES));
            $ok = true;
        }
        @flock($fp, LOCK_UN);
    }
    @fclose($fp);
    return $ok;
}

function vc_worker_wait_job(string $jobId, float $timeoutSec): array
{
    $dir = vc_worker_job_dir($jobId);
    if ($dir === null) {
        return ['ok' => false, 'status' => 'failed', 'error' => 'invalid_job_id', 'result_path' => ''];
    }
    $metaPath = $dir . DIRECTORY_SEPARATOR . 'meta.json';
    $resultPath = $dir . DIRECTORY_SEPARATOR . 'result.bin';
    $deadline = microtime(true) + $timeoutSec;

    while (microtime(true) < $deadline) {
        if (connection_aborted()) {
            return ['ok' => false, 'status' => 'aborted', 'error' => 'client_aborted', 'result_path' => ''];
        }
        clearstatcache(true, $metaPath);
        $raw = @file_get_contents($metaPath);
        $meta = is_string($raw) ? json_decode($raw, true) : null;
        if (is_array($meta)) {
            $st = strtolower((string)($meta['status'] ?? ''));
            if ($st === 'done') {
                clearstatcache(true, $resultPath);
                if (is_file($resultPath) && filesize($resultPath) > 0) {
                    return [
                        'ok' => true,
                        'status' => 'done',
                        'error' => '',
                        'result_path' => $resultPath,
                        'worker_node' => (string)($meta['worker_node'] ?? ''),
                        'worker_ip' => (string)($meta['worker_ip'] ?? ''),
                    ];
                }
                return ['ok' => false, 'status' => 'failed', 'error' => 'missing_result', 'result_path' => ''];
            }
            if ($st === 'failed') {
                return ['ok' => false, 'status' => 'failed', 'error' => (string)($meta['error'] ?? 'worker_failed'), 'result_path' => ''];
            }
        }
        usleep(100000);
    }

    return ['ok' => false, 'status' => 'timeout', 'error' => 'worker_timeout', 'result_path' => ''];
}

function vc_worker_cleanup_job(string $jobId): void
{
    $dir = vc_worker_job_dir($jobId);
    if ($dir !== null) {
        vc_worker_rmdir_recursive($dir);
    }
}
