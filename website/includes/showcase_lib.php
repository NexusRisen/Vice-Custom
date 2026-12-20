<?php
declare(strict_types=1);

/**
 * Vice Custom Community Showcase Engine
 * Creator Codes (VC-XXXX-XXXX) & Short Share Codes for
 * Custom Outfits (VO-XXXX-XXXX) and Modded Vehicles (VV-XXXX-XXXX).
 */

require_once __DIR__ . '/db.php';
require_once __DIR__ . '/explorer_art.php';

// Unambiguous alphabet: excludes 0/O, 1/I/L so players never misread codes on stream or Discord
define('VC_CODE_ALPHABET', 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789');
define('VC_UPLOAD_DIR', dirname(__DIR__) . DIRECTORY_SEPARATOR . 'uploads' . DIRECTORY_SEPARATOR . 'showcase');
define('VC_MAX_THUMB_BYTES', 400 * 1024); // 400 KB max decoded thumbnail (Studio snapshots & PS5/Xbox screenshots)
define('VC_REPORT_HIDE_THRESHOLD', 5);

/**
 * Privacy-preserving hash of the caller's IP (never stores raw IP addresses in MySQL).
 */
function vc_client_hash(string $purpose = 'default'): string
{
    $ip = $_SERVER['HTTP_CF_CONNECTING_IP']
        ?? $_SERVER['HTTP_X_FORWARDED_FOR']
        ?? $_SERVER['REMOTE_ADDR']
        ?? 'unknown';
    if (str_contains($ip, ',')) {
        $ip = trim(explode(',', $ip)[0]);
    }
    $salt = defined('VC_DB_PASS') ? hash('sha256', VC_DB_PASS . '|vc-salt') : 'vicecustom-salt';
    return hash('sha256', $purpose . '|' . $ip . '|' . $salt);
}

/**
 * Clean user-supplied single-line plain text (no HTML tags, no control chars).
 */
function vc_clean_text(string $text, int $maxLen): string
{
    $text = preg_replace('/[\x00-\x1F\x7F<>]/u', '', $text) ?? '';
    $text = preg_replace('/\s+/u', ' ', trim($text)) ?? '';
    if (function_exists('mb_substr')) {
        return mb_substr($text, 0, $maxLen, 'UTF-8');
    }
    return substr($text, 0, $maxLen);
}

/**
 * Clean comma/space-separated tags into normalized lowercase tags (max 6 tags, 160 chars).
 */
function vc_clean_tags($raw): string
{
    if (is_array($raw)) {
        $parts = $raw;
    } else {
        $parts = preg_split('/[,;#\r\n]+/', (string)$raw) ?: [];
    }
    $out = [];
    foreach ($parts as $p) {
        $t = strtolower(trim(preg_replace('/[^a-zA-Z0-9 _\-]/', '', (string)$p) ?? ''));
        $t = preg_replace('/\s+/', '-', $t) ?? '';
        $t = trim($t, '-_');
        if ($t === '' || strlen($t) < 2) {
            continue;
        }
        $t = substr($t, 0, 22);
        if (!in_array($t, $out, true)) {
            $out[] = $t;
        }
        if (count($out) >= 6) {
            break;
        }
    }
    return substr(implode(',', $out), 0, 160);
}

/**
 * Normalize a typed short code (accepts VO-XXXX-XXXX, VV-XXXX-XXXX, VC-XXXX-XXXX with or without dashes).
 */
function vc_normalize_short_code(string $input): ?string
{
    $clean = strtoupper(preg_replace('/[^A-Za-z0-9]/', '', trim($input)) ?? '');
    if (strlen($clean) !== 10) {
        return null;
    }
    $prefix = substr($clean, 0, 2);
    if (!in_array($prefix, ['VO', 'VV', 'VA', 'VC'], true)) {
        return null;
    }
    $body = substr($clean, 2);
    // Allow forgiving 0->O / 1->I? No, our codes never emit 0/O/1/I/L; verify alnum strictly
    if (!preg_match('/^[A-Z0-9]{8}$/', $body)) {
        return null;
    }
    return $prefix . '-' . substr($body, 0, 4) . '-' . substr($body, 4, 4);
}

/**
 * Generate a collision-checked short code with prefix VC, VO, or VV.
 */
function vc_generate_code(PDO $pdo, string $prefix, string $table, string $column): string
{
    $alphabet = VC_CODE_ALPHABET;
    $maxIdx = strlen($alphabet) - 1;
    $stmt = $pdo->prepare("SELECT 1 FROM {$table} WHERE {$column} = ? LIMIT 1");

    for ($attempt = 0; $attempt < 20; $attempt++) {
        $a = '';
        $b = '';
        for ($i = 0; $i < 4; $i++) {
            $a .= $alphabet[random_int(0, $maxIdx)];
            $b .= $alphabet[random_int(0, $maxIdx)];
        }
        $code = $prefix . '-' . $a . '-' . $b;
        $stmt->execute([$code]);
        if ($stmt->fetchColumn() === false) {
            return $code;
        }
    }
    throw new RuntimeException('Could not allocate a unique share code. Please try again.');
}

/**
 * Fixed-window rate limiter backed by vc_rate_limits.
 */
function vc_rate_limit(PDO $pdo, string $action, int $maxHits, int $windowSec): bool
{
    $bucket = $action . ':' . substr(vc_client_hash('rl:' . $action), 0, 40);
    $now = time();

    $stmt = $pdo->prepare('SELECT hits, window_start FROM vc_rate_limits WHERE bucket = ?');
    $stmt->execute([$bucket]);
    $row = $stmt->fetch();

    if (!$row || ($now - (int)$row['window_start']) >= $windowSec) {
        $up = $pdo->prepare(
            'INSERT INTO vc_rate_limits (bucket, hits, window_start) VALUES (?, 1, ?)
             ON DUPLICATE KEY UPDATE hits = 1, window_start = VALUES(window_start)'
        );
        $up->execute([$bucket, $now]);
        // Opportunistic cleanup of stale buckets (1% of requests)
        if (random_int(1, 100) === 1) {
            $pdo->prepare('DELETE FROM vc_rate_limits WHERE window_start < ?')->execute([$now - 86400]);
        }
        return true;
    }

    if ((int)$row['hits'] >= $maxHits) {
        return false;
    }

    $pdo->prepare('UPDATE vc_rate_limits SET hits = hits + 1 WHERE bucket = ?')->execute([$bucket]);
    return true;
}

/**
 * Strict URL-safe base64 decode (RFC 4648 section 5, unpadded).
 */
function vc_b64url_decode(string $b64): ?string
{
    if ($b64 === '' || !preg_match('/^[A-Za-z0-9_-]+$/', $b64)) {
        return null;
    }
    $pad = strlen($b64) % 4;
    if ($pad === 1) {
        return null;
    }
    if ($pad > 0) {
        $b64 .= str_repeat('=', 4 - $pad);
    }
    $raw = base64_decode(strtr($b64, '-_', '+/'), true);
    return $raw === false ? null : $raw;
}

/**
 * Validate an SG1-L-... / SG1-J-... outfit share code with full binary & CRC-32 verification.
 *
 * @return array{ok:bool, error?:string, payload?:string, character?:string, piece_count?:int, label_hash?:string, garments?:string[]}
 */
function vc_validate_outfit_payload(string $rawCode): array
{
    $code = preg_replace('/\s+/', '', trim($rawCode)) ?? '';
    if ($code === '') {
        return ['ok' => false, 'error' => 'Outfit code is empty.'];
    }
    if (strlen($code) > 1000) {
        return ['ok' => false, 'error' => 'Outfit code is too long (max 1,000 characters).'];
    }
    if (!preg_match('/^SG1-([LJ])-([A-Za-z0-9_-]+)$/', $code, $m)) {
        return ['ok' => false, 'error' => 'Outfit code must start with SG1-L- (Lucia) or SG1-J- (Jason).'];
    }

    $letter = $m[1];
    $raw = vc_b64url_decode($m[2]);
    if ($raw === null || strlen($raw) < 12) {
        return ['ok' => false, 'error' => 'Outfit code could not be decoded.'];
    }

    $body = substr($raw, 0, -4);
    $crcPacked = substr($raw, -4);
    $expectedCrc = unpack('N', $crcPacked)[1] ?? -1;
    $actualCrc = crc32('SG1' . $letter . $body) & 0xFFFFFFFF;
    if ((int)$expectedCrc !== (int)$actualCrc) {
        return ['ok' => false, 'error' => 'Outfit code checksum failed. Copy the full code again.'];
    }

    // Parse binary body: u32 label, u16 flag, u8 nstates, u32*nstates, u8 nkits, (u32, u8)*nkits
    $len = strlen($body);
    if ($len < 8) {
        return ['ok' => false, 'error' => 'Outfit code structure is incomplete.'];
    }
    $hdr = unpack('Nlabel/nflag/Cnstates', substr($body, 0, 7));
    $label = (int)$hdr['label'];
    $flag  = (int)$hdr['flag'];
    $nstates = (int)$hdr['nstates'];
    if ($flag > 999 || $nstates > 60) {
        return ['ok' => false, 'error' => 'Outfit code header values are out of range.'];
    }
    $pos = 7 + ($nstates * 4);
    if ($pos + 1 > $len) {
        return ['ok' => false, 'error' => 'Outfit code state table is truncated.'];
    }
    $nkits = ord($body[$pos]);
    $pos += 1;
    if ($nkits < 1 || $nkits > 60 || $pos + ($nkits * 5) !== $len) {
        return ['ok' => false, 'error' => 'Outfit code piece list is invalid or empty.'];
    }

    $garments = [];
    for ($i = 0; $i < $nkits; $i++) {
        $g = unpack('Nid/Cst', substr($body, $pos + ($i * 5), 5));
        $gid = (int)$g['id'];
        $stIdx = (int)$g['st'];
        if ($gid === 0 || $stIdx >= $nstates) {
            return ['ok' => false, 'error' => 'Outfit code contains an invalid garment entry.'];
        }
        $hex = sprintf('%08x', $gid);
        if (in_array($hex, $garments, true)) {
            return ['ok' => false, 'error' => 'Outfit code contains duplicate garments.'];
        }
        $garments[] = $hex;
    }

    return [
        'ok'          => true,
        'payload'     => $code,
        'character'   => $letter === 'L' ? 'lucia' : 'jason',
        'piece_count' => $nkits,
        'label_hash'  => sprintf('%08x', $label),
        'garments'    => $garments,
    ];
}

/**
 * Validate an SGV1-... modded vehicle share code with full CRC-32 verification.
 *
 * @return array{ok:bool, error?:string, payload?:string}
 */
function vc_validate_vehicle_payload(string $rawCode): array
{
    $code = preg_replace('/\s+/', '', trim($rawCode)) ?? '';
    if ($code === '') {
        return ['ok' => false, 'error' => 'Vehicle code is empty.'];
    }
    if (strlen($code) > 8000) {
        return ['ok' => false, 'error' => 'Vehicle code is too long (max 8,000 characters).'];
    }
    if (!preg_match('/^SGV1-([A-Za-z0-9_-]+)$/', $code, $m)) {
        return ['ok' => false, 'error' => 'Vehicle code must start with SGV1-.'];
    }

    $raw = vc_b64url_decode($m[1]);
    if ($raw === null || strlen($raw) < 12) {
        return ['ok' => false, 'error' => 'Vehicle code could not be decoded.'];
    }

    $body = substr($raw, 0, -4);
    $crcPacked = substr($raw, -4);
    $expectedCrc = unpack('N', $crcPacked)[1] ?? -1;
    $actualCrc = crc32('SGV1' . $body) & 0xFFFFFFFF;
    if ((int)$expectedCrc !== (int)$actualCrc) {
        return ['ok' => false, 'error' => 'Vehicle code checksum failed. Copy the full code again.'];
    }

    return [
        'ok'      => true,
        'payload' => $code,
    ];
}

/**
 * Validate an SGA1-L-... / SGA1-J-... Character / Avatar share code with full JSON & CRC-32 verification.
 *
 * @return array{ok:bool, error?:string, payload?:string, character?:string, npc_preset?:string, npc_name?:string, skin?:string, complexion?:string, hair_from?:string, slider_count?:int, piece_count?:int, garments?:string[], studio_scene?:string}
 */
function vc_validate_avatar_payload(string $rawCode): array
{
    $code = preg_replace('/\s+/', '', trim($rawCode)) ?? '';
    if ($code === '') {
        return ['ok' => false, 'error' => 'Avatar code is empty.'];
    }
    if (strlen($code) > 3200) {
        return ['ok' => false, 'error' => 'Avatar code is too long (max 3,200 characters).'];
    }
    if (!preg_match('/^SGA1-([LJ])-([A-Za-z0-9_-]+)$/', $code, $m)) {
        return ['ok' => false, 'error' => 'Avatar code must start with SGA1-L- (Lucia) or SGA1-J- (Jason).'];
    }

    $letter = $m[1];
    $raw = vc_b64url_decode($m[2]);
    if ($raw === null || strlen($raw) < 6) {
        return ['ok' => false, 'error' => 'Avatar code could not be decoded.'];
    }
    $canon = rtrim(strtr(base64_encode($raw), '+/', '-_'), '=');
    if ($canon !== $m[2]) {
        return ['ok' => false, 'error' => 'Avatar code encoding is non-canonical.'];
    }

    $body = substr($raw, 0, -4);
    $crcPacked = substr($raw, -4);
    $expectedCrc = unpack('N', $crcPacked)[1] ?? -1;
    $actualCrc = crc32('SGA1' . $letter . $body) & 0xFFFFFFFF;
    if ((int)$expectedCrc !== (int)$actualCrc) {
        return ['ok' => false, 'error' => 'Avatar code checksum failed. Copy the full code again.'];
    }

    $obj = json_decode($body, true);
    if (!is_array($obj) || ($obj['v'] ?? null) !== 1) {
        return ['ok' => false, 'error' => 'Avatar code schema is invalid.'];
    }
    $allowed = ['v', 'p', 'pn', 'pts', 'sk', 'cx', 'hr', 'sh', 'oc', 'sc'];
    foreach (array_keys($obj) as $k) {
        if (!in_array((string)$k, $allowed, true)) {
            return ['ok' => false, 'error' => 'Avatar code contains an unknown field.'];
        }
    }

    $character = $letter === 'L' ? 'lucia' : 'jason';
    $preset = is_string($obj['p'] ?? null) ? trim($obj['p']) : '';
    if ($preset !== '' && !preg_match('/^[a-zA-Z0-9_-]{1,80}$/', $preset)) {
        return ['ok' => false, 'error' => 'Invalid NPC preset in avatar code.'];
    }
    $shape = is_array($obj['sh'] ?? null) ? $obj['sh'] : [];
    if (count($shape) > 40) {
        return ['ok' => false, 'error' => 'Avatar code has too many body sliders.'];
    }
    foreach ($shape as $sk => $sv) {
        if (!preg_match('/^[a-zA-Z0-9_]{1,48}$/', (string)$sk) || (!is_int($sv) && !is_float($sv)) || $sv < -2.5 || $sv > 2.5) {
            return ['ok' => false, 'error' => 'Avatar body slider value is out of range.'];
        }
    }

    $garments = [];
    $pieceCount = 0;
    $outfitCode = is_string($obj['oc'] ?? null) ? trim($obj['oc']) : '';
    if ($outfitCode !== '') {
        $op = vc_validate_outfit_payload($outfitCode);
        if (!$op['ok']) {
            return ['ok' => false, 'error' => 'Bundled outfit in avatar code failed verification.'];
        }
        if (($op['character'] ?? '') !== $character) {
            return ['ok' => false, 'error' => 'Bundled outfit character does not match avatar character.'];
        }
        $garments = $op['garments'] ?? [];
        $pieceCount = (int)($op['piece_count'] ?? 0);
    }

    if ($preset === '' && empty($shape) && $outfitCode === '') {
        return ['ok' => false, 'error' => 'Avatar build is empty.'];
    }

    return [
        'ok'           => true,
        'payload'      => $code,
        'character'    => $character,
        'npc_preset'   => $preset,
        'npc_name'     => vc_clean_text((string)($obj['pn'] ?? ''), 60),
        'skin'         => vc_clean_text((string)($obj['sk'] ?? ''), 32),
        'complexion'   => vc_clean_text((string)($obj['cx'] ?? ''), 40),
        'hair_from'    => vc_clean_text((string)($obj['hr'] ?? ''), 80),
        'slider_count' => count($shape),
        'piece_count'  => $pieceCount,
        'garments'     => $garments,
        'studio_scene' => vc_clean_text((string)($obj['sc'] ?? ''), 48),
    ];
}

/**
 * Sanitize & persist an optional base64 WebP/PNG preview thumbnail safely.
 * Re-encodes via GD to strip any EXIF/polyglot data and cap dimensions cleanly.
 */
function vc_save_thumbnail(string $shareCode, string $dataUri): string
{
    $dataUri = trim($dataUri);
    if ($dataUri === '') {
        return '';
    }
    if (!preg_match('#^data:image/(webp|png|jpeg|jpg);base64,([A-Za-z0-9+/=\r\n]+)$#i', $dataUri, $m)) {
        return '';
    }
    $bytes = base64_decode($m[2], true);
    if ($bytes === false || strlen($bytes) < 32 || strlen($bytes) > VC_MAX_THUMB_BYTES) {
        return '';
    }
    $info = @getimagesizefromstring($bytes);
    if (!is_array($info) || ($info[0] ?? 0) < 32 || ($info[1] ?? 0) < 32 || ($info[0] ?? 0) > 1600 || ($info[1] ?? 0) > 1600) {
        return '';
    }
    $mime = strtolower((string)($info['mime'] ?? ''));
    if (!in_array($mime, ['image/webp', 'image/png', 'image/jpeg'], true)) {
        return '';
    }

    if (!is_dir(VC_UPLOAD_DIR)) {
        @mkdir(VC_UPLOAD_DIR, 0755, true);
    }

    $safeName = preg_replace('/[^A-Z0-9\-]/', '', strtoupper($shareCode)) ?: ('item-' . bin2hex(random_bytes(4)));

    // Prefer GD re-encoding (strips metadata, guarantees clean WebP or PNG)
    if (function_exists('imagecreatefromstring')) {
        $src = @imagecreatefromstring($bytes);
        if ($src !== false) {
            $w = imagesx($src);
            $h = imagesy($src);
            $maxDim = 800;
            $dst = $src;
            if ($w > $maxDim || $h > $maxDim) {
                $scale = min($maxDim / $w, $maxDim / $h);
                $nw = max(1, (int)round($w * $scale));
                $nh = max(1, (int)round($h * $scale));
                $resized = imagecreatetruecolor($nw, $nh);
                if ($resized !== false) {
                    imagealphablending($resized, false);
                    imagesavealpha($resized, true);
                    $trans = imagecolorallocatealpha($resized, 0, 0, 0, 127);
                    imagefilledrectangle($resized, 0, 0, $nw, $nh, $trans);
                    imagecopyresampled($resized, $src, 0, 0, 0, 0, $nw, $nh, $w, $h);
                    imagedestroy($src);
                    $dst = $resized;
                }
            } else {
                imagealphablending($dst, false);
                imagesavealpha($dst, true);
            }

            // Reject solid-color / blank WebGL canvas captures so Explorer art shows instead
            if (vc_is_blank_gd_image($dst)) {
                imagedestroy($dst);
                return '';
            }

            if (function_exists('imagewebp')) {
                $target = VC_UPLOAD_DIR . DIRECTORY_SEPARATOR . $safeName . '.webp';
                if (@imagewebp($dst, $target, 82)) {
                    imagedestroy($dst);
                    return '/uploads/showcase/' . $safeName . '.webp';
                }
            }
            if (function_exists('imagepng')) {
                $target = VC_UPLOAD_DIR . DIRECTORY_SEPARATOR . $safeName . '.png';
                if (@imagepng($dst, $target, 7)) {
                    imagedestroy($dst);
                    return '/uploads/showcase/' . $safeName . '.png';
                }
            }
            imagedestroy($dst);
        }
    }

    return '';
}

/**
 * Sanitize optional JSON metadata passed by Vice Custom desktop app.
 */
function vc_clean_meta(string $kind, $meta, array $parsed): array
{
    $m = is_array($meta) ? $meta : [];
    if ($kind === 'outfit') {
        $pieceNames = [];
        if (is_array($m['piece_names'] ?? null)) {
            foreach (array_slice($m['piece_names'], 0, 24) as $pn) {
                $c = vc_clean_text((string)$pn, 64);
                if ($c !== '') {
                    $pieceNames[] = $c;
                }
            }
        }
        return [
            'piece_count'  => (int)($parsed['piece_count'] ?? 0),
            'label_hash'   => (string)($parsed['label_hash'] ?? ''),
            'garments'     => array_slice($parsed['garments'] ?? [], 0, 60),
            'piece_names'  => $pieceNames,
            'studio_scene' => vc_clean_text((string)($m['studio_scene'] ?? ''), 48),
        ];
    }

    if ($kind === 'avatar') {
        $pieceNames = [];
        if (is_array($m['piece_names'] ?? null)) {
            foreach (array_slice($m['piece_names'], 0, 24) as $pn) {
                $c = vc_clean_text((string)$pn, 64);
                if ($c !== '') {
                    $pieceNames[] = $c;
                }
            }
        }
        return [
            'npc_preset'   => (string)($parsed['npc_preset'] ?? ''),
            'npc_name'     => vc_clean_text((string)($m['npc_name'] ?? $parsed['npc_name'] ?? ''), 60),
            'skin'         => (string)($parsed['skin'] ?? ''),
            'complexion'   => (string)($parsed['complexion'] ?? ''),
            'hair_from'    => (string)($parsed['hair_from'] ?? ''),
            'slider_count' => (int)($parsed['slider_count'] ?? 0),
            'piece_count'  => (int)($parsed['piece_count'] ?? 0),
            'garments'     => array_slice($parsed['garments'] ?? [], 0, 60),
            'piece_names'  => $pieceNames,
            'studio_scene' => vc_clean_text((string)($m['studio_scene'] ?? $parsed['studio_scene'] ?? ''), 48),
        ];
    }

    // Vehicle metadata
    $upgrades = [];
    if (is_array($m['upgrades'] ?? null)) {
        foreach (array_slice($m['upgrades'], 0, 12) as $u) {
            $c = vc_clean_text((string)$u, 40);
            if ($c !== '') {
                $upgrades[] = $c;
            }
        }
    }
    $parts = [];
    if (is_array($m['parts'] ?? null)) {
        foreach (array_slice($m['parts'], 0, 16) as $p) {
            $c = vc_clean_text((string)$p, 48);
            if ($c !== '') {
                $parts[] = $c;
            }
        }
    }
    $modelId = strtolower(preg_replace('/[^a-zA-Z0-9_]/', '', (string)($m['model'] ?? '')) ?? '');
    $plate = strtoupper(preg_replace('/[^A-Z0-9 ]/', '', (string)($m['plate'] ?? '')) ?? '');
    return [
        'model'         => substr($modelId, 0, 48),
        'model_label'   => vc_clean_text((string)($m['model_label'] ?? ''), 64),
        'vehicle_class' => vc_clean_text((string)($m['vehicle_class'] ?? ''), 32),
        'plate'         => substr(trim($plate), 0, 8),
        'app_name'      => vc_clean_text((string)($m['app_name'] ?? ''), 48),
        'mod_count'     => max(0, min(999, (int)($m['mod_count'] ?? 0))),
        'upgrades'      => $upgrades,
        'parts'         => $parts,
        'studio_scene'  => vc_clean_text((string)($m['studio_scene'] ?? ''), 48),
    ];
}

/**
 * Format a DB share + creator row into a public JSON/template object.
 */
function vc_format_share_row(array $row, bool $includePayload = true, bool $likedByMe = false): array
{
    $meta = [];
    if (!empty($row['meta_json'])) {
        $decoded = json_decode((string)$row['meta_json'], true);
        if (is_array($decoded)) {
            $meta = $decoded;
        }
    }
    $tags = array_values(array_filter(explode(',', (string)($row['tags'] ?? ''))));
    $tp = (string)($row['thumb_path'] ?? '');
    $itemStub = [
        'kind'       => (string)$row['kind'],
        'character'  => (string)($row['character_name'] ?? ''),
        'title'      => (string)$row['title'],
        'meta'       => $meta,
        'thumb_path' => $tp,
        'payload'    => (string)($row['payload'] ?? ''),
    ];
    $media = vc_showcase_resolve_media($itemStub);
    $thumbUrl = (string)($media['abs_url'] ?? '');
    $effectiveThumbPath = ($media['source'] ?? '') === 'upload' ? $tp : '';

    $out = [
        'share_code'     => (string)$row['share_code'],
        'kind'           => (string)$row['kind'],
        'character'      => (string)($row['character_name'] ?? ''),
        'title'          => (string)$row['title'],
        'description'    => (string)($row['description'] ?? ''),
        'tags'           => $tags,
        'meta'           => $meta,
        'thumb_path'     => $effectiveThumbPath,
        'thumb_url'      => $thumbUrl,
        'thumb_source'   => (string)($media['source'] ?? 'explorer'),
        'explorer_media' => [
            'mode'              => (string)($media['mode'] ?? ''),
            'fallback_url'      => (string)($media['fallback_url'] ?? ''),
            'avatar_url'        => (string)($media['avatar_url'] ?? ''),
            'explorer_char_url' => (string)($media['explorer_char_url'] ?? ''),
            'garments'          => array_slice(is_array($media['garments'] ?? null) ? $media['garments'] : [], 0, 8),
        ],
        'is_sensitive'   => (bool)((int)($row['is_sensitive'] ?? 0)),
        'downloads'    => (int)($row['downloads'] ?? 0),
        'likes'        => (int)($row['likes'] ?? 0),
        'liked'        => $likedByMe,
        'created_at'   => (string)$row['created_at'],
        'time_ago'     => vc_time_ago(str_ends_with((string)$row['created_at'], 'Z') ? (string)$row['created_at'] : ((string)$row['created_at'] . ' UTC')),
        'creator'      => [
            'creator_code' => (string)$row['creator_code'],
            'display_name' => (string)$row['display_name'],
            'url'          => VC_BASE_URL . '/creator/' . rawurlencode((string)$row['creator_code']),
        ],
        'url'          => VC_BASE_URL . '/code/' . rawurlencode((string)$row['share_code']),
    ];
    if ($includePayload) {
        $out['payload'] = (string)$row['payload'];
    }
    return $out;
}

/**
 * Resolve or auto-create a Creator identity (`VC-XXXX-XXXX` + secret `edit_token`).
 *
 * @return array{ok:bool, error?:string, creator?:array, is_new?:bool, edit_token?:string}
 */
function vc_resolve_or_create_creator(PDO $pdo, string $creatorCode, string $editToken, string $displayName, string $bio = ''): array
{
    $name = vc_clean_text($displayName, 40);
    if ($name === '') {
        $name = 'Leonida Creator';
    }
    $bioClean = vc_clean_text($bio, 200);

    $normCode = vc_normalize_short_code($creatorCode);
    if ($normCode !== null && str_starts_with($normCode, 'VC-')) {
        if (strlen($editToken) < 24) {
            return ['ok' => false, 'error' => 'Creator edit token is missing or invalid.'];
        }
        $stmt = $pdo->prepare('SELECT * FROM vc_creators WHERE creator_code = ? LIMIT 1');
        $stmt->execute([$normCode]);
        $row = $stmt->fetch();
        if (!$row) {
            return ['ok' => false, 'error' => 'Creator code not found.'];
        }
        $tokenHash = hash('sha256', $editToken);
        if (!hash_equals((string)$row['edit_token_hash'], $tokenHash)) {
            return ['ok' => false, 'error' => 'Creator token did not match this Creator Code.'];
        }
        if ($displayName !== '' && $name !== (string)$row['display_name']) {
            $pdo->prepare('UPDATE vc_creators SET display_name = ? WHERE id = ?')->execute([$name, (int)$row['id']]);
            $row['display_name'] = $name;
        }
        if ($bio !== '' && $bioClean !== (string)$row['bio']) {
            $pdo->prepare('UPDATE vc_creators SET bio = ? WHERE id = ?')->execute([$bioClean, (int)$row['id']]);
            $row['bio'] = $bioClean;
        }
        return ['ok' => true, 'creator' => $row, 'is_new' => false];
    }

    // Create a brand new zero-signup Creator ID (VC-XXXX-XXXX)
    $newCode  = vc_generate_code($pdo, 'VC', 'vc_creators', 'creator_code');
    $newToken = bin2hex(random_bytes(24)); // 48-char hex secret returned ONCE to desktop app
    $tokenHash = hash('sha256', $newToken);

    $ins = $pdo->prepare('INSERT INTO vc_creators (creator_code, display_name, bio, edit_token_hash) VALUES (?, ?, ?, ?)');
    $ins->execute([$newCode, $name, $bioClean, $tokenHash]);
    $id = (int)$pdo->lastInsertId();

    return [
        'ok'         => true,
        'is_new'     => true,
        'edit_token' => $newToken,
        'creator'    => [
            'id'           => $id,
            'creator_code' => $newCode,
            'display_name' => $name,
            'bio'          => $bioClean,
            'created_at'   => gmdate('Y-m-d H:i:s'),
        ],
    ];
}

/**
 * Publish an outfit (`VO-`) or modded vehicle (`VV-`) to the Community Showcase.
 */
function vc_showcase_publish(array $input): array
{
    $pdo = vc_db();
    if (!vc_rate_limit($pdo, 'publish', 20, 3600)) {
        return ['ok' => false, 'status' => 429, 'error' => 'Too many publishes in the last hour. Please wait a bit before sharing more.'];
    }

    $kind = strtolower(trim((string)($input['kind'] ?? '')));
    if (!in_array($kind, ['outfit', 'vehicle', 'avatar'], true)) {
        return ['ok' => false, 'status' => 400, 'error' => 'Share kind must be outfit, vehicle, or avatar.'];
    }

    $title = vc_clean_text((string)($input['title'] ?? ''), 80);
    if (strlen($title) < 2) {
        return ['ok' => false, 'status' => 400, 'error' => 'Please enter a title (at least 2 characters).'];
    }

    $description = vc_clean_text((string)($input['description'] ?? ''), 280);
    $tags = vc_clean_tags($input['tags'] ?? '');
    $rawPayload = (string)($input['payload'] ?? '');

    if ($kind === 'outfit') {
        $parsed = vc_validate_outfit_payload($rawPayload);
        if (!$parsed['ok']) {
            return ['ok' => false, 'status' => 400, 'error' => $parsed['error']];
        }
        $character = (string)$parsed['character'];
        $prefix = 'VO';
    } elseif ($kind === 'avatar') {
        $parsed = vc_validate_avatar_payload($rawPayload);
        if (!$parsed['ok']) {
            return ['ok' => false, 'status' => 400, 'error' => $parsed['error']];
        }
        $character = (string)$parsed['character'];
        $prefix = 'VA';
    } else {
        $parsed = vc_validate_vehicle_payload($rawPayload);
        if (!$parsed['ok']) {
            return ['ok' => false, 'status' => 400, 'error' => $parsed['error']];
        }
        $character = '';
        $prefix = 'VV';
    }

    $creatorRes = vc_resolve_or_create_creator(
        $pdo,
        (string)($input['creator_code'] ?? ''),
        (string)($input['edit_token'] ?? ''),
        (string)($input['creator_name'] ?? ''),
        (string)($input['creator_bio'] ?? '')
    );
    if (!$creatorRes['ok']) {
        return ['ok' => false, 'status' => 403, 'error' => $creatorRes['error']];
    }
    $creator = $creatorRes['creator'];
    $creatorId = (int)$creator['id'];
    $canonicalPayload = (string)$parsed['payload'];
    $payloadHash = hash('sha256', $canonicalPayload);

    // Prevent exact duplicate from same creator; return existing short code cleanly
    $dup = $pdo->prepare(
        "SELECT s.*, c.creator_code, c.display_name
         FROM vc_shares s JOIN vc_creators c ON c.id = s.creator_id
         WHERE s.creator_id = ? AND s.payload_hash = ? AND s.status = 'active'
         LIMIT 1"
    );
    $dup->execute([$creatorId, $payloadHash]);
    $existing = $dup->fetch();
    if ($existing) {
        $res = [
            'ok'        => true,
            'duplicate' => true,
            'item'      => vc_format_share_row($existing, true),
            'creator'   => [
                'creator_code' => (string)$creator['creator_code'],
                'display_name' => (string)$creator['display_name'],
                'bio'          => (string)($creator['bio'] ?? ''),
            ],
        ];
        if (!empty($creatorRes['edit_token'])) {
            $res['creator']['edit_token'] = $creatorRes['edit_token'];
        }
        return $res;
    }

    $shareCode = vc_generate_code($pdo, $prefix, 'vc_shares', 'share_code');
    $thumbPath = '';
    if (!empty($input['thumb']) && is_string($input['thumb'])) {
        $thumbPath = vc_save_thumbnail($shareCode, $input['thumb']);
    }

    $meta = vc_clean_meta($kind, $input['meta'] ?? [], $parsed);
    $isSensitive = !empty($input['is_sensitive']) ? 1 : 0;

    $ins = $pdo->prepare(
        "INSERT INTO vc_shares
            (share_code, creator_id, kind, character_name, title, description, tags, payload, payload_hash, meta_json, thumb_path, is_sensitive)
         VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
    );
    $ins->execute([
        $shareCode,
        $creatorId,
        $kind,
        $character,
        $title,
        $description,
        $tags,
        $canonicalPayload,
        $payloadHash,
        json_encode($meta, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE),
        $thumbPath,
        $isSensitive,
    ]);

    $fetch = $pdo->prepare(
        "SELECT s.*, c.creator_code, c.display_name
         FROM vc_shares s JOIN vc_creators c ON c.id = s.creator_id
         WHERE s.share_code = ? LIMIT 1"
    );
    $fetch->execute([$shareCode]);
    $row = $fetch->fetch();

    $res = [
        'ok'        => true,
        'duplicate' => false,
        'item'      => vc_format_share_row($row ?: [], true),
        'creator'   => [
            'creator_code' => (string)$creator['creator_code'],
            'display_name' => (string)$creator['display_name'],
            'bio'          => (string)($creator['bio'] ?? ''),
        ],
    ];
    if (!empty($creatorRes['edit_token'])) {
        $res['creator']['edit_token'] = $creatorRes['edit_token'];
    }
    return $res;
}

/**
 * Look up a single design code (VO-XXXX-XXXX / VV-XXXX-XXXX) OR a Creator Code (VC-XXXX-XXXX).
 */
function vc_showcase_lookup(string $rawCode, bool $countDownload = false): array
{
    $code = vc_normalize_short_code($rawCode);
    if ($code === null) {
        return ['ok' => false, 'status' => 400, 'error' => 'Enter a valid code like VO-XXXX-XXXX (outfit), VV-XXXX-XXXX (vehicle), VA-XXXX-XXXX (character/avatar), or VC-XXXX-XXXX (creator).'];
    }

    $pdo = vc_db();
    $voter = vc_client_hash('like');

    if (str_starts_with($code, 'VC-')) {
        $cStmt = $pdo->prepare('SELECT id, creator_code, display_name, bio, created_at FROM vc_creators WHERE creator_code = ? LIMIT 1');
        $cStmt->execute([$code]);
        $creator = $cStmt->fetch();
        if (!$creator) {
            return ['ok' => false, 'status' => 404, 'error' => 'No creator was found with code ' . $code . '.'];
        }

        $sStmt = $pdo->prepare(
            "SELECT s.*, c.creator_code, c.display_name,
                    (SELECT 1 FROM vc_likes l WHERE l.share_id = s.id AND l.voter_hash = ? LIMIT 1) AS liked_me
             FROM vc_shares s
             JOIN vc_creators c ON c.id = s.creator_id
             WHERE s.creator_id = ? AND s.status = 'active'
             ORDER BY s.created_at DESC
             LIMIT 100"
        );
        $sStmt->execute([$voter, (int)$creator['id']]);
        $rows = $sStmt->fetchAll();

        $items = [];
        $totalDownloads = 0;
        $totalLikes = 0;
        $outfitCount = 0;
        $vehicleCount = 0;
        $avatarCount = 0;
        foreach ($rows as $r) {
            $items[] = vc_format_share_row($r, true, !empty($r['liked_me']));
            $totalDownloads += (int)$r['downloads'];
            $totalLikes += (int)$r['likes'];
            if ($r['kind'] === 'outfit') {
                $outfitCount++;
            } elseif ($r['kind'] === 'avatar') {
                $avatarCount++;
            } else {
                $vehicleCount++;
            }
        }

        return [
            'ok'      => true,
            'type'    => 'creator',
            'creator' => [
                'creator_code'    => (string)$creator['creator_code'],
                'display_name'    => (string)$creator['display_name'],
                'bio'             => (string)$creator['bio'],
                'created_at'      => (string)$creator['created_at'],
                'total_shares'    => count($items),
                'outfit_count'    => $outfitCount,
                'vehicle_count'   => $vehicleCount,
                'avatar_count'    => $avatarCount,
                'total_downloads' => $totalDownloads,
                'total_likes'     => $totalLikes,
                'url'             => VC_BASE_URL . '/creator/' . rawurlencode((string)$creator['creator_code']),
            ],
            'items'   => $items,
        ];
    }

    // Single share code (VO- or VV-)
    $stmt = $pdo->prepare(
        "SELECT s.*, c.creator_code, c.display_name,
                (SELECT 1 FROM vc_likes l WHERE l.share_id = s.id AND l.voter_hash = ? LIMIT 1) AS liked_me
         FROM vc_shares s
         JOIN vc_creators c ON c.id = s.creator_id
         WHERE s.share_code = ? AND s.status = 'active'
         LIMIT 1"
    );
    $stmt->execute([$voter, $code]);
    $row = $stmt->fetch();
    if (!$row) {
        return ['ok' => false, 'status' => 404, 'error' => 'No active creation was found for code ' . $code . '.'];
    }

    if ($countDownload && vc_rate_limit($pdo, 'dl:' . $code, 3, 600)) {
        $pdo->prepare('UPDATE vc_shares SET downloads = downloads + 1 WHERE id = ?')->execute([(int)$row['id']]);
        $row['downloads'] = (int)$row['downloads'] + 1;
    }

    return [
        'ok'   => true,
        'type' => 'share',
        'item' => vc_format_share_row($row, true, !empty($row['liked_me'])),
    ];
}

/**
 * Browse & search public Showcase creations with filters and sorting.
 */
function vc_showcase_browse(array $params = []): array
{
    $pdo = vc_db();
    $kind = strtolower(trim((string)($params['kind'] ?? 'all')));
    $character = strtolower(trim((string)($params['character'] ?? '')));
    $q = vc_clean_text((string)($params['q'] ?? ''), 80);
    $creatorCode = vc_normalize_short_code((string)($params['creator'] ?? ''));
    $sort = strtolower(trim((string)($params['sort'] ?? 'trending')));
    $page = max(1, (int)($params['page'] ?? 1));
    $limit = max(1, min(48, (int)($params['limit'] ?? 24)));
    $offset = ($page - 1) * $limit;
    $includePayload = !empty($params['include_payload']);

    $where = ["s.status = 'active'"];
    $args = [];

    if (in_array($kind, ['outfit', 'vehicle', 'avatar'], true)) {
        $where[] = 's.kind = ?';
        $args[] = $kind;
    }
    if (in_array($character, ['lucia', 'jason'], true)) {
        $where[] = 's.character_name = ?';
        $args[] = $character;
    }
    if ($creatorCode !== null && str_starts_with($creatorCode, 'VC-')) {
        $where[] = 'c.creator_code = ?';
        $args[] = $creatorCode;
    }
    if ($q !== '') {
        // Direct short code check first
        $normQ = vc_normalize_short_code($q);
        if ($normQ !== null) {
            if (str_starts_with($normQ, 'VC-')) {
                $where[] = 'c.creator_code = ?';
                $args[] = $normQ;
            } else {
                $where[] = 's.share_code = ?';
                $args[] = $normQ;
            }
        } else {
            $like = '%' . $q . '%';
            $where[] = '(s.title LIKE ? OR s.tags LIKE ? OR s.description LIKE ? OR c.display_name LIKE ? OR s.meta_json LIKE ? OR s.share_code LIKE ?)';
            array_push($args, $like, $like, $like, $like, $like, $like);
        }
    }

    $whereSql = implode(' AND ', $where);
    $orderSql = match ($sort) {
        'newest', 'new', 'recent' => 's.created_at DESC, s.id DESC',
        'downloads', 'imports', 'popular' => 's.downloads DESC, s.likes DESC, s.created_at DESC',
        'likes', 'top' => 's.likes DESC, s.downloads DESC, s.created_at DESC',
        default => '((s.likes * 3 + s.downloads * 2 + 1) / POW(TIMESTAMPDIFF(HOUR, s.created_at, UTC_TIMESTAMP()) + 6, 1.15)) DESC, s.created_at DESC',
    };

    $countStmt = $pdo->prepare("SELECT COUNT(*) FROM vc_shares s JOIN vc_creators c ON c.id = s.creator_id WHERE {$whereSql}");
    $countStmt->execute($args);
    $total = (int)$countStmt->fetchColumn();

    $voter = vc_client_hash('like');
    $sql = "SELECT s.*, c.creator_code, c.display_name,
                   (SELECT 1 FROM vc_likes l WHERE l.share_id = s.id AND l.voter_hash = ? LIMIT 1) AS liked_me
            FROM vc_shares s
            JOIN vc_creators c ON c.id = s.creator_id
            WHERE {$whereSql}
            ORDER BY {$orderSql}
            LIMIT {$limit} OFFSET {$offset}";
    $stmt = $pdo->prepare($sql);
    $stmt->execute(array_merge([$voter], $args));
    $rows = $stmt->fetchAll();

    $items = [];
    foreach ($rows as $r) {
        $items[] = vc_format_share_row($r, $includePayload, !empty($r['liked_me']));
    }

    return [
        'ok'    => true,
        'total' => $total,
        'page'  => $page,
        'pages' => max(1, (int)ceil($total / $limit)),
        'limit' => $limit,
        'items' => $items,
    ];
}

/**
 * Global Showcase statistics (for homepage + Showcase header).
 */
function vc_showcase_stats(): array
{
    try {
        $pdo = vc_db();
        $row = $pdo->query(
            "SELECT
                COUNT(*) AS total_shares,
                SUM(CASE WHEN kind = 'outfit' THEN 1 ELSE 0 END) AS total_outfits,
                SUM(CASE WHEN kind = 'vehicle' THEN 1 ELSE 0 END) AS total_vehicles,
                SUM(CASE WHEN kind = 'avatar' THEN 1 ELSE 0 END) AS total_avatars,
                COALESCE(SUM(downloads), 0) AS total_downloads,
                COALESCE(SUM(likes), 0) AS total_likes,
                COUNT(DISTINCT creator_id) AS active_creators
             FROM vc_shares WHERE status = 'active'"
        )->fetch() ?: [];
        return [
            'ok'              => true,
            'total_shares'    => (int)($row['total_shares'] ?? 0),
            'total_outfits'   => (int)($row['total_outfits'] ?? 0),
            'total_vehicles'  => (int)($row['total_vehicles'] ?? 0),
            'total_avatars'   => (int)($row['total_avatars'] ?? 0),
            'total_downloads' => (int)($row['total_downloads'] ?? 0),
            'total_likes'     => (int)($row['total_likes'] ?? 0),
            'active_creators' => (int)($row['active_creators'] ?? 0),
        ];
    } catch (Throwable $e) {
        return [
            'ok'              => false,
            'total_shares'    => 0,
            'total_outfits'   => 0,
            'total_vehicles'  => 0,
            'total_avatars'   => 0,
            'total_downloads' => 0,
            'total_likes'     => 0,
            'active_creators' => 0,
        ];
    }
}

/**
 * Toggle like on a share code.
 */
function vc_showcase_like(string $rawCode): array
{
    $code = vc_normalize_short_code($rawCode);
    if ($code === null || str_starts_with($code, 'VC-')) {
        return ['ok' => false, 'status' => 400, 'error' => 'Invalid share code.'];
    }
    $pdo = vc_db();
    if (!vc_rate_limit($pdo, 'like', 60, 600)) {
        return ['ok' => false, 'status' => 429, 'error' => 'Slow down a little before liking more items.'];
    }

    $stmt = $pdo->prepare("SELECT id, likes FROM vc_shares WHERE share_code = ? AND status = 'active' LIMIT 1");
    $stmt->execute([$code]);
    $row = $stmt->fetch();
    if (!$row) {
        return ['ok' => false, 'status' => 404, 'error' => 'Creation not found.'];
    }
    $shareId = (int)$row['id'];
    $voter = vc_client_hash('like');

    $check = $pdo->prepare('SELECT 1 FROM vc_likes WHERE share_id = ? AND voter_hash = ? LIMIT 1');
    $check->execute([$shareId, $voter]);
    if ($check->fetchColumn() !== false) {
        $pdo->prepare('DELETE FROM vc_likes WHERE share_id = ? AND voter_hash = ?')->execute([$shareId, $voter]);
        $pdo->prepare('UPDATE vc_shares SET likes = GREATEST(0, likes - 1) WHERE id = ?')->execute([$shareId]);
        $liked = false;
    } else {
        $pdo->prepare('INSERT IGNORE INTO vc_likes (share_id, voter_hash) VALUES (?, ?)')->execute([$shareId, $voter]);
        $pdo->prepare('UPDATE vc_shares SET likes = likes + 1 WHERE id = ?')->execute([$shareId]);
        $liked = true;
    }

    $cnt = $pdo->prepare('SELECT likes FROM vc_shares WHERE id = ?');
    $cnt->execute([$shareId]);
    $likes = (int)$cnt->fetchColumn();

    return ['ok' => true, 'share_code' => $code, 'liked' => $liked, 'likes' => $likes];
}

/**
 * Record an import/copy download event for a share code.
 */
function vc_showcase_record_download(string $rawCode): array
{
    $code = vc_normalize_short_code($rawCode);
    if ($code === null || str_starts_with($code, 'VC-')) {
        return ['ok' => false, 'status' => 400, 'error' => 'Invalid share code.'];
    }
    $pdo = vc_db();
    $stmt = $pdo->prepare("SELECT id, downloads FROM vc_shares WHERE share_code = ? AND status = 'active' LIMIT 1");
    $stmt->execute([$code]);
    $row = $stmt->fetch();
    if (!$row) {
        return ['ok' => false, 'status' => 404, 'error' => 'Creation not found.'];
    }

    $downloads = (int)$row['downloads'];
    if (vc_rate_limit($pdo, 'dl:' . $code, 3, 600)) {
        $pdo->prepare('UPDATE vc_shares SET downloads = downloads + 1 WHERE id = ?')->execute([(int)$row['id']]);
        $downloads++;
    }
    return ['ok' => true, 'share_code' => $code, 'downloads' => $downloads];
}

/**
 * Report inappropriate or broken showcase entry (auto-hides after threshold of unique reports).
 */
function vc_showcase_report(string $rawCode, string $reason): array
{
    $code = vc_normalize_short_code($rawCode);
    if ($code === null || str_starts_with($code, 'VC-')) {
        return ['ok' => false, 'status' => 400, 'error' => 'Invalid share code.'];
    }
    $pdo = vc_db();
    if (!vc_rate_limit($pdo, 'report', 10, 3600)) {
        return ['ok' => false, 'status' => 429, 'error' => 'Report limit reached. Please try again later.'];
    }
    $stmt = $pdo->prepare("SELECT id FROM vc_shares WHERE share_code = ? AND status = 'active' LIMIT 1");
    $stmt->execute([$code]);
    $row = $stmt->fetch();
    if (!$row) {
        return ['ok' => false, 'status' => 404, 'error' => 'Creation not found.'];
    }

    $shareId = (int)$row['id'];
    $reporter = vc_client_hash('report');
    $cleanReason = vc_clean_text($reason, 120) ?: 'Reported by community';

    $ins = $pdo->prepare('INSERT IGNORE INTO vc_reports (share_id, reporter_hash, reason) VALUES (?, ?, ?)');
    $ins->execute([$shareId, $reporter, $cleanReason]);
    if ($ins->rowCount() > 0) {
        $pdo->prepare('UPDATE vc_shares SET reports = reports + 1 WHERE id = ?')->execute([$shareId]);
        $cnt = $pdo->prepare('SELECT reports FROM vc_shares WHERE id = ?');
        $cnt->execute([$shareId]);
        if ((int)$cnt->fetchColumn() >= VC_REPORT_HIDE_THRESHOLD) {
            $pdo->prepare("UPDATE vc_shares SET status = 'hidden' WHERE id = ?")->execute([$shareId]);
        }
    }
    return ['ok' => true, 'share_code' => $code];
}

/**
 * Delete a creator's own shared design (requires matching Creator Code + edit_token).
 */
function vc_showcase_delete(string $rawShareCode, string $rawCreatorCode, string $editToken): array
{
    $shareCode = vc_normalize_short_code($rawShareCode);
    $creatorCode = vc_normalize_short_code($rawCreatorCode);
    if ($shareCode === null || $creatorCode === null || !str_starts_with($creatorCode, 'VC-') || strlen($editToken) < 24) {
        return ['ok' => false, 'status' => 400, 'error' => 'Valid share code, creator code, and edit token are required.'];
    }

    $pdo = vc_db();
    $cStmt = $pdo->prepare('SELECT id, edit_token_hash FROM vc_creators WHERE creator_code = ? LIMIT 1');
    $cStmt->execute([$creatorCode]);
    $creator = $cStmt->fetch();
    if (!$creator || !hash_equals((string)$creator['edit_token_hash'], hash('sha256', $editToken))) {
        return ['ok' => false, 'status' => 403, 'error' => 'Creator verification failed.'];
    }

    $sStmt = $pdo->prepare("SELECT id, thumb_path FROM vc_shares WHERE share_code = ? AND creator_id = ? AND status != 'deleted' LIMIT 1");
    $sStmt->execute([$shareCode, (int)$creator['id']]);
    $share = $sStmt->fetch();
    if (!$share) {
        return ['ok' => false, 'status' => 404, 'error' => 'That creation was not found under your Creator Code.'];
    }

    $pdo->prepare("UPDATE vc_shares SET status = 'deleted' WHERE id = ?")->execute([(int)$share['id']]);
    $tp = (string)($share['thumb_path'] ?? '');
    if ($tp !== '' && str_starts_with($tp, '/uploads/showcase/')) {
        $file = dirname(__DIR__) . str_replace('/', DIRECTORY_SEPARATOR, $tp);
        if (is_file($file)) {
            @unlink($file);
        }
    }
    return ['ok' => true, 'share_code' => $shareCode, 'deleted' => true];
}

/**
 * Update or register a Creator profile (display name & bio) and return their Creator Code.
 */
function vc_showcase_profile(array $input): array
{
    $pdo = vc_db();
    if (!vc_rate_limit($pdo, 'profile', 15, 3600)) {
        return ['ok' => false, 'status' => 429, 'error' => 'Too many profile updates. Please wait a little.'];
    }
    $res = vc_resolve_or_create_creator(
        $pdo,
        (string)($input['creator_code'] ?? ''),
        (string)($input['edit_token'] ?? ''),
        (string)($input['display_name'] ?? ''),
        (string)($input['bio'] ?? '')
    );
    if (!$res['ok']) {
        return ['ok' => false, 'status' => 403, 'error' => $res['error']];
    }
    $c = $res['creator'];
    $out = [
        'ok'      => true,
        'is_new'  => !empty($res['is_new']),
        'creator' => [
            'creator_code' => (string)$c['creator_code'],
            'display_name' => (string)$c['display_name'],
            'bio'          => (string)($c['bio'] ?? ''),
            'url'          => VC_BASE_URL . '/creator/' . rawurlencode((string)$c['creator_code']),
        ],
    ];
    if (!empty($res['edit_token'])) {
        $out['creator']['edit_token'] = $res['edit_token'];
    }
    return $out;
}
