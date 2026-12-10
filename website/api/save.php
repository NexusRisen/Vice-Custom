<?php
declare(strict_types=1);

require_once __DIR__ . '/../includes/config.php';
require_once __DIR__ . '/../includes/save_engine.php';

header('X-Robots-Tag: noindex, nofollow');

function vc_json_out(array $data, int $status = 200): never
{
    http_response_code($status);
    header('Content-Type: application/json; charset=utf-8');
    header('Cache-Control: no-store');
    echo json_encode($data, JSON_UNESCAPED_SLASHES);
    exit;
}

$action = (string)($_GET['action'] ?? $_POST['action'] ?? '');

try {
    // 1. Load built-in authentic sample Leonida JSAV save
    if ($action === 'demo') {
        $bytes = vc_build_demo_jsav();
        $token = vc_store_temp_save($bytes, 'ViceCustom_Sample_Leonida.jsav');
        $info = vc_analyze_jsav($bytes, 'ViceCustom_Sample_Leonida.jsav');
        $info['token'] = $token;
        $info['is_demo'] = true;
        vc_json_out(['ok' => true, 'save' => $info]);
    }

    // 2. Upload & inspect a user save file (JSAV, ASAV, or ZIP)
    if ($action === 'upload') {
        if (empty($_FILES['save']) || !is_uploaded_file($_FILES['save']['tmp_name'])) {
            vc_json_out(['ok' => false, 'error' => 'No save file uploaded.'], 400);
        }
        $file = $_FILES['save'];
        if (($file['error'] ?? UPLOAD_ERR_OK) !== UPLOAD_ERR_OK) {
            vc_json_out(['ok' => false, 'error' => 'File upload error code: ' . (int)$file['error']], 400);
        }
        if ((int)$file['size'] > VC_MAX_UPLOAD_BYTES) {
            vc_json_out(['ok' => false, 'error' => 'File exceeds maximum 48 MB upload limit.'], 413);
        }
        $name = preg_replace('/[^a-zA-Z0-9._\- ]/', '_', basename((string)($file['name'] ?? 'save.bin')));
        $tmpPath = (string)$file['tmp_name'];
        $head = (string)file_get_contents($tmpPath, false, null, 0, 8);

        if (substr($head, 0, 2) === 'PK') {
            $zipRes = vc_inspect_zip($tmpPath, $name);
            if ($zipRes['kind'] === 'jsav_from_zip') {
                $bytes = $zipRes['bytes'];
                $entryName = basename((string)$zipRes['entry']);
                $token = vc_store_temp_save($bytes, $entryName);
                $info = vc_analyze_jsav($bytes, $entryName);
                $info['token'] = $token;
                $info['from_zip'] = $name;
                vc_json_out(['ok' => true, 'save' => $info]);
            }
            vc_json_out(['ok' => true, 'save' => $zipRes]);
        }

        $bytes = (string)file_get_contents($tmpPath);
        if (substr($bytes, 0, 4) === 'JSAV') {
            $token = vc_store_temp_save($bytes, $name);
            $info = vc_analyze_jsav($bytes, $name);
            $info['token'] = $token;
            vc_json_out(['ok' => true, 'save' => $info]);
        }
        if (substr($bytes, 0, 4) === 'ASAV') {
            $info = vc_parse_asav($bytes, $name);
            vc_json_out(['ok' => true, 'save' => $info]);
        }
        vc_json_out([
            'ok' => false,
            'error' => 'Unrecognized file format. Upload a decrypted GTA VI JSAV save, a PS5/Xbox/VIctory ASAV save (memory.dat / SARC0000 / 0), or a VIctory/Xbox .zip export.',
        ], 422);
    }

    // 3. Read a single raw JSAV section JSON for the Raw Explorer tab
    if ($action === 'section') {
        $token = (string)($_GET['token'] ?? '');
        $idx = (int)($_GET['index'] ?? -1);
        $loaded = vc_load_temp_save($token);
        $jsav = vc_jsav_load($loaded['bytes']);
        if (!isset($jsav['secs'][$idx], $jsav['ents'][$idx])) {
            vc_json_out(['ok' => false, 'error' => 'Section index out of range.'], 404);
        }
        $rawSec = $jsav['secs'][$idx];
        $decoded = json_decode($rawSec, true);
        $pretty = $decoded !== null ? json_encode($decoded, JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES) : $rawSec;
        $truncated = false;
        if (strlen((string)$pretty) > 250000) {
            $pretty = substr((string)$pretty, 0, 250000) . "\n\n... [truncated preview at 250 KB - download section JSON for full text]";
            $truncated = true;
        }
        vc_json_out([
            'ok' => true,
            'hash' => sprintf('0x%08x', vc_u32((int)$jsav['ents'][$idx][0])),
            'name' => vc_section_name(vc_u32((int)$jsav['ents'][$idx][0])),
            'size' => strlen($rawSec),
            'truncated' => $truncated,
            'json' => $pretty,
        ]);
    }

    // 4. Apply in-place edits and update the temporary save session
    if ($action === 'patch') {
        $payload = json_decode((string)file_get_contents('php://input'), true);
        if (!is_array($payload) || empty($payload['token'])) {
            vc_json_out(['ok' => false, 'error' => 'Missing save session token.'], 400);
        }
        $token = (string)$payload['token'];
        $loaded = vc_load_temp_save($token);
        $patched = vc_patch_jsav($loaded['bytes'], (array)($payload['edits'] ?? []));
        $newToken = vc_store_temp_save($patched['bytes'], $loaded['filename']);
        vc_wipe_temp_save($token);
        $info = vc_analyze_jsav($patched['bytes'], $loaded['filename']);
        $info['token'] = $newToken;
        vc_json_out([
            'ok' => true,
            'applied' => $patched['applied'],
            'save' => $info,
        ]);
    }

    // 5. Download the patched JSAV binary directly to user's computer
    if ($action === 'download') {
        $token = (string)($_GET['token'] ?? '');
        $loaded = vc_load_temp_save($token);
        $fname = $loaded['filename'];
        $dated = isset($_GET['dated']) && $_GET['dated'] === '1';
        $isExactSlot = (bool)preg_match('/^(?:SARC[0-9]{4}|memory\.dat)$/', $fname);
        if ($dated) {
            $stamp = gmdate('Y-m-d_H-i');
            $fname = $stamp . '_' . $fname;
        } elseif (!$isExactSlot && !str_contains($fname, 'edited') && !str_contains($fname, 'vicecustom')) {
            $dot = strrpos($fname, '.');
            $fname = $dot !== false
                ? substr($fname, 0, $dot) . '_vicecustom' . substr($fname, $dot)
                : $fname . '_vicecustom.jsav';
        }
        header('Content-Type: application/octet-stream');
        header('Content-Disposition: attachment; filename="' . str_replace('"', '', $fname) . '"');
        header('Content-Length: ' . strlen($loaded['bytes']));
        header('Cache-Control: no-store');
        echo $loaded['bytes'];
        exit;
    }

    // 6. Explicitly wipe temp save from server memory/disk
    if ($action === 'wipe') {
        $payload = json_decode((string)file_get_contents('php://input'), true) ?: [];
        $token = (string)($payload['token'] ?? $_GET['token'] ?? '');
        vc_wipe_temp_save($token);
        vc_json_out(['ok' => true]);
    }

    vc_json_out(['ok' => false, 'error' => 'Unknown action.'], 400);
} catch (Throwable $e) {
    vc_json_out(['ok' => false, 'error' => $e->getMessage()], 400);
}
