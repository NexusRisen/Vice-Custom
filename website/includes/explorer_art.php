<?php
declare(strict_types=1);

/**
 * Vice Custom - GTA VI Explorer (six.mics.dev) Showcase Media Resolver.
 *
 * Resolves vehicle renders, Lucia & Jason character renders, and individual clothing
 * piece thumbnails from GTA VI Explorer (https://six.mics.dev) so Community Showcase
 * cards, detail pages, and API responses always show real GTA VI visuals instead of
 * blank placeholders or empty WebGL frames.
 */

function vc_explorer_vehicles_data(): array
{
    static $data = null;
    if ($data !== null) {
        return $data;
    }
    $path = __DIR__ . '/explorer_vehicles.json';
    if (!is_file($path)) {
        $data = ['base' => 'https://six.mics.dev/', 'pre' => ['R' => 'img/renders/clothes/', 'V' => 'img/renders/vehicles/'], 'chars' => [], 'v_name' => [], 'v_hash' => [], 'v_label' => [], 'class_fallback' => [], 'featured_vehicles' => []];
        return $data;
    }
    $decoded = json_decode((string)@file_get_contents($path), true);
    $data = is_array($decoded) ? $decoded : [];
    return $data;
}

function vc_explorer_garments_data(): array
{
    static $data = null;
    if ($data !== null) {
        return $data;
    }
    $path = __DIR__ . '/explorer_garments.json';
    if (!is_file($path)) {
        $data = ['base' => 'https://six.mics.dev/', 'pre' => ['R' => 'img/renders/clothes/', 'V' => 'img/renders/vehicles/'], 'paths' => [], 'kits' => []];
        return $data;
    }
    $decoded = json_decode((string)@file_get_contents($path), true);
    $data = is_array($decoded) ? $decoded : [];
    return $data;
}

/**
 * Expand a compact Explorer path ("H:...", "C:...", "T:...", "W:...") into a full URL.
 */
function vc_explorer_expand(string $compact): string
{
    $compact = trim($compact);
    if ($compact === '') {
        return '';
    }
    if (str_starts_with($compact, 'http://') || str_starts_with($compact, 'https://') || str_starts_with($compact, '/')) {
        return $compact;
    }
    $d = vc_explorer_vehicles_data();
    $base = (string)($d['base'] ?? 'https://six.mics.dev/');
    $pre  = is_array($d['pre'] ?? null) ? $d['pre'] : [
        'R' => 'img/renders/clothes/',
        'V' => 'img/renders/vehicles/',
    ];
    if (strlen($compact) >= 2 && $compact[1] === ':' && isset($pre[$compact[0]])) {
        return $base . $pre[$compact[0]] . substr($compact, 2);
    }
    return $base . ltrim($compact, '/');
}

/**
 * Normalize a vehicle label or title for matching against the Explorer catalog.
 */
function vc_explorer_norm_label(string $text): string
{
    $s = preg_replace('/\([^)]*\)/', ' ', strtolower($text)) ?? strtolower($text);
    $s = preg_replace('/[^a-z0-9]+/', ' ', $s) ?? $s;
    return trim($s);
}

/**
 * Detect whether a GD image resource is a blank / solid-color canvas capture
 * (e.g., an empty WebGL canvas filled with a single flat background color).
 */
function vc_is_blank_gd_image($img): bool
{
    if (!is_object($img) && !is_resource($img)) {
        return true;
    }
    $w = @imagesx($img);
    $h = @imagesy($img);
    if ($w < 8 || $h < 8) {
        return true;
    }
    $steps = 10;
    $minR = 255; $maxR = 0;
    $minG = 255; $maxG = 0;
    $minB = 255; $maxB = 0;
    for ($iy = 1; $iy <= $steps; $iy++) {
        $y = min($h - 1, max(0, (int)floor(($iy * $h) / ($steps + 1))));
        for ($ix = 1; $ix <= $steps; $ix++) {
            $x = min($w - 1, max(0, (int)floor(($ix * $w) / ($steps + 1))));
            $rgb = @imagecolorat($img, $x, $y);
            if ($rgb === false) {
                continue;
            }
            $r = ($rgb >> 16) & 0xFF;
            $g = ($rgb >> 8) & 0xFF;
            $b = $rgb & 0xFF;
            if ($r < $minR) $minR = $r;
            if ($r > $maxR) $maxR = $r;
            if ($g < $minG) $minG = $g;
            if ($g > $maxG) $maxG = $g;
            if ($b < $minB) $minB = $b;
            if ($b > $maxB) $maxB = $b;
        }
    }
    $spread = max($maxR - $minR, $maxG - $minG, $maxB - $minB);
    return $spread < 12;
}

/**
 * Verify that an uploaded /uploads/showcase/ thumbnail exists on disk and is not a blank capture.
 */
function vc_is_valid_upload_thumb(string $thumbPath): bool
{
    static $cache = [];
    if ($thumbPath === '' || !str_starts_with($thumbPath, '/uploads/showcase/')) {
        return false;
    }
    if (array_key_exists($thumbPath, $cache)) {
        return $cache[$thumbPath];
    }
    $baseName = basename($thumbPath);
    if ($baseName === '' || !preg_match('/^[A-Za-z0-9._-]+$/', $baseName)) {
        return $cache[$thumbPath] = false;
    }
    $uploadDir = defined('VC_UPLOAD_DIR') ? VC_UPLOAD_DIR : (dirname(__DIR__) . '/uploads/showcase');
    $abs = rtrim($uploadDir, '/\\') . DIRECTORY_SEPARATOR . $baseName;
    if (!is_file($abs)) {
        return $cache[$thumbPath] = false;
    }
    $size = @filesize($abs);
    if ($size === false || $size < 1400) {
        return $cache[$thumbPath] = false;
    }
    // Small files (< 4.5 KB) could still be nearly uniform dark frames; check pixels with GD if available
    if ($size < 4500 && function_exists('imagecreatefromstring')) {
        $bytes = @file_get_contents($abs);
        if ($bytes !== false) {
            $im = @imagecreatefromstring($bytes);
            if ($im !== false) {
                $blank = vc_is_blank_gd_image($im);
                imagedestroy($im);
                if ($blank) {
                    return $cache[$thumbPath] = false;
                }
            }
        }
    }
    return $cache[$thumbPath] = true;
}

/**
 * Compute GTA JOAAT-32 lowercase 8-hex hash for a vehicle model slug.
 */
function vc_joaat_hex(string $s): string
{
    $s = strtolower(trim($s));
    $h = 0;
    $len = strlen($s);
    for ($i = 0; $i < $len; $i++) {
        $h = ($h + ord($s[$i])) & 0xFFFFFFFF;
        $h = ($h + (($h << 10) & 0xFFFFFFFF)) & 0xFFFFFFFF;
        $h = ($h ^ (($h >> 6) & 0x03FFFFFF)) & 0xFFFFFFFF;
    }
    $h = ($h + (($h << 3) & 0xFFFFFFFF)) & 0xFFFFFFFF;
    $h = ($h ^ (($h >> 11) & 0x001FFFFF)) & 0xFFFFFFFF;
    $h = ($h + (($h << 15) & 0xFFFFFFFF)) & 0xFFFFFFFF;
    return sprintf('%08x', $h & 0xFFFFFFFF);
}

/**
 * Resolve a vehicle model slug or 8-hex hash to our self-hosted Vice Custom 3D render
 * at /assets3d/carpics/v1/<hash>/0-640.webp when present on disk.
 */
function vc_carpic_url_for(string $key): string
{
    static $exists = [];
    $k = strtolower(trim($key));
    if ($k === '') {
        return '';
    }
    $hex = preg_replace('/^0x/', '', $k) ?? $k;
    if (!preg_match('/^[0-9a-f]{8}$/', $hex)) {
        $hex = vc_joaat_hex($k);
    }
    if (!isset($exists[$hex])) {
        $disk = dirname(__DIR__) . '/assets3d/carpics/v2/' . $hex . '/0-640.webp';
        $exists[$hex] = is_file($disk);
    }
    return $exists[$hex] ? ('/assets3d/carpics/v2/' . $hex . '/0-640.webp') : '';
}

/**
 * Resolve a vehicle showcase item to a self-hosted Vice Custom WebP render URL
 * (falling back to GTA VI Explorer only when no local carpic exists).
 */
function vc_explorer_vehicle_url(array $item): string
{
    $d = vc_explorer_vehicles_data();
    $vName  = is_array($d['v_name'] ?? null) ? $d['v_name'] : [];
    $vHash  = is_array($d['v_hash'] ?? null) ? $d['v_hash'] : [];
    $vLabel = is_array($d['v_label'] ?? null) ? $d['v_label'] : [];
    $clsFb  = is_array($d['class_fallback'] ?? null) ? $d['class_fallback'] : [];

    $meta = is_array($item['meta'] ?? null) ? $item['meta'] : [];

    $resolveKey = static function (string $key) use ($vName, $vHash): string {
        $k = strtolower(trim($key));
        if ($k === '') {
            return '';
        }
        $local = vc_carpic_url_for($k);
        if ($local !== '') {
            return $local;
        }
        if (isset($vName[$k])) {
            return vc_explorer_expand((string)$vName[$k]);
        }
        $hex = preg_replace('/^0x/', '', $k) ?? $k;
        if (strlen($hex) === 8 && isset($vHash[$hex])) {
            $target = (string)$vHash[$hex];
            $localT = vc_carpic_url_for($target);
            if ($localT !== '') {
                return $localT;
            }
            if (isset($vName[$target])) {
                return vc_explorer_expand((string)$vName[$target]);
            }
            return vc_explorer_expand($target);
        }
        return '';
    };

    // 1. Exact model id or hash in metadata
    $model = (string)($meta['model'] ?? '');
    if ($model !== '') {
        $hit = $resolveKey($model);
        if ($hit !== '') {
            return $hit;
        }
    }

    // 2. Normalized model_label or title match
    $texts = [
        (string)($meta['model_label'] ?? ''),
        (string)($item['title'] ?? ''),
    ];
    foreach ($texts as $txt) {
        $norm = vc_explorer_norm_label($txt);
        if ($norm === '') {
            continue;
        }
        if (isset($vLabel[$norm])) {
            $hit = $resolveKey((string)$vLabel[$norm]);
            if ($hit !== '') {
                return $hit;
            }
        }
        $compact = str_replace(' ', '', $norm);
        if ($compact !== '' && isset($vName[$compact])) {
            return vc_explorer_expand((string)$vName[$compact]);
        }
        // Longest label phrase contained in the title (e.g. "Midnight Truffade Thrax" -> "thrax")
        $bestLen = 0;
        $bestTarget = '';
        foreach ($vLabel as $rawLblKey => $target) {
            $lblKey = (string)$rawLblKey;
            if (strlen($lblKey) >= 4 && strlen($lblKey) > $bestLen && str_contains(' ' . $norm . ' ', ' ' . $lblKey . ' ')) {
                $bestLen = strlen($lblKey);
                $bestTarget = (string)$target;
            }
        }
        if ($bestTarget !== '') {
            $hit = $resolveKey($bestTarget);
            if ($hit !== '') {
                return $hit;
            }
        }
    }

    // 3. Vehicle class fallback so vehicle cards never render blank
    $vClass = strtolower(trim((string)($meta['vehicle_class'] ?? '')));
    if ($vClass !== '' && isset($clsFb[$vClass])) {
        $hit = $resolveKey((string)$clsFb[$vClass]);
        if ($hit !== '') {
            return $hit;
        }
    }
    foreach (['thrax', 'emerus', 'cheetah2'] as $defModel) {
        $hit = $resolveKey($defModel);
        if ($hit !== '') {
            return $hit;
        }
    }
    return '';
}

/**
 * Rank a garment thumbnail path by visual prominence so primary clothing pieces
 * (dresses, jackets, hoodies, tops, pants, shoes) lead the 4-tile outfit preview.
 */
function vc_explorer_garment_priority(string $path): int
{
    $p = strtolower($path);
    if (preg_match('/(dress|fullbody|bodysuit|jumpsuit|romper|suit)/', $p)) return 10;
    if (preg_match('/(jacket|coat|hoodie|blazer|vest|gilet|armor|shirt|tshirt|top|polo|sweater|corset|bustier|bikini|bra)/', $p)) return 20;
    if (preg_match('/(pants|jeans|shorts|skirt|trousers|leggings|bottoms|chinos|sweatpants)/', $p)) return 30;
    if (preg_match('/(shoes|boots|sneakers|heels|sandals|loafers|footwear)/', $p)) return 40;
    if (preg_match('/(hat|helmet|cap|beanie|mask|glasses|shades|goggles|headphones|bandana)/', $p)) return 50;
    if (preg_match('/(bag|backpack|duffel|holster|belt|watch|chain|necklace|gloves)/', $p)) return 60;
    return 80; // tiny accessories (nails, socks, piercings)
}

/**
 * Resolve character portrait + garment piece renders from GTA VI Explorer for an outfit item.
 */
function vc_explorer_outfit_media(array $item): array
{
    $vd = vc_explorer_vehicles_data();
    $char = strtolower(trim((string)($item['character'] ?? '')));
    if ($char !== 'lucia' && $char !== 'jason') {
        $payload = (string)($item['payload'] ?? '');
        if (str_starts_with($payload, 'SG1-J-') || str_starts_with($payload, 'SGA1-J-')) {
            $char = 'jason';
        } else {
            $char = 'lucia';
        }
    }

    $charsMap = is_array($vd['chars'] ?? null) ? $vd['chars'] : [];
    $cInfo = is_array($charsMap[$char] ?? null) ? $charsMap[$char] : [];
    $avatarUrl = (string)($cInfo['avatar'] ?? ('/assets/art/' . $char . '-avatar-256.webp'));
    $explorerCharUrl = vc_explorer_expand((string)($cInfo['explorer'] ?? $avatarUrl));

    $meta = is_array($item['meta'] ?? null) ? $item['meta'] : [];
    $garmentHashes = is_array($meta['garments'] ?? null) ? $meta['garments'] : [];
    $pieceNames = is_array($meta['piece_names'] ?? null) ? $meta['piece_names'] : [];

    // Decode garment kit hashes straight from SG1- or SGA1- payload if meta did not store them
    if (empty($garmentHashes) && !empty($item['payload'])) {
        $pl = (string)$item['payload'];
        if (str_starts_with($pl, 'SGA1-') && function_exists('vc_validate_avatar_payload')) {
            $parsed = vc_validate_avatar_payload($pl);
            if (!empty($parsed['ok']) && !empty($parsed['garments'])) {
                $garmentHashes = $parsed['garments'];
            }
        } elseif (function_exists('vc_validate_outfit_payload')) {
            $parsed = vc_validate_outfit_payload($pl);
            if (!empty($parsed['ok']) && !empty($parsed['garments'])) {
                $garmentHashes = $parsed['garments'];
            }
        }
    }

    $resolved = [];
    if (!empty($garmentHashes)) {
        $gd = vc_explorer_garments_data();
        $paths = is_array($gd['paths'] ?? null) ? $gd['paths'] : [];
        $kits  = is_array($gd['kits'] ?? null) ? $gd['kits'] : [];
        $models = is_array($gd['models'] ?? null) ? $gd['models'] : [];
        $kmeta = is_array($gd['kmeta'] ?? null) ? $gd['kmeta'] : [];
        $seenKeys = [];

        foreach ($garmentHashes as $idx => $rawHash) {
            $kh = strtolower(preg_replace('/^0x/', '', trim((string)$rawHash)) ?? '');
            if ($kh === '' || isset($seenKeys[$kh])) {
                continue;
            }
            $compact = '';
            $url = '';
            if (isset($kits[$kh])) {
                $pIdx = (int)$kits[$kh];
                if (isset($paths[$pIdx])) {
                    $compact = (string)$paths[$pIdx];
                    $url = vc_explorer_expand($compact);
                }
            }
            $km = is_array($kmeta[$kh] ?? null) ? $kmeta[$kh] : null;
            $pretty = '';
            $slot = '';
            $colour = '';
            $rgb1 = '';
            $rgb2 = '';
            if ($km !== null) {
                $mi = (int)($km[0] ?? -1);
                if (isset($models[$mi]) && is_array($models[$mi])) {
                    $pretty = (string)($models[$mi][0] ?? '');
                    $slot = (string)($models[$mi][1] ?? '');
                }
                $colour = (string)($km[1] ?? '');
                $rgb1 = (string)($km[2] ?? '');
                $rgb2 = (string)($km[3] ?? '');
            }
            $label = isset($pieceNames[$idx]) ? trim((string)$pieceNames[$idx]) : '';
            // If hash wasn't directly matched to a known model (no kmeta), let multilingual piece_name keywords
            // refine generic category fallbacks (e.g. "OP-Maske" -> surgical mask instead of a baseball cap).
            if ($label !== '' && ($url === '' || $km === null)) {
                $ll = strtolower($label);
                $gSfx = $char === 'jason' ? ':m' : ':f';
                $typesMap = is_array($gd['types'] ?? null) ? $gd['types'] : [];
                $catsMap = is_array($gd['cats'] ?? null) ? $gd['cats'] : [];
                $kwRules = [
                    'op-maske' => 'maskssurgical', 'surgical mask' => 'maskssurgical', 'medical mask' => 'maskssurgical',
                    'balaclava' => 'wrapbalaclava', 'ski mask' => 'wrapbalaclava', 'sturmhaube' => 'wrapbalaclava',
                    'gas mask' => 'masksgas', 'gasmaske' => 'masksgas', 'respirator' => 'masksrespirator',
                    'maske' => 'maskssurgical', 'masque' => 'maskssurgical', 'mascara' => 'maskssurgical', 'mask' => 'masksnovelty',
                    'bikini top' => 'brabikini', 'bikini bottom' => 'undiesgstring', 'thong' => 'undiesgstring',
                    'bikini' => 'brabikini', 'bra' => 'brabikini', 'lingerie' => 'lingerieteddy',
                    'dress' => 'dresssun', 'jacket' => 'jacketbomber', 'hoodie' => 'hoodiepullover',
                    'jeans' => 'pantsjeans', 'shorts' => 'shortscasual', 'pants' => 'pantsjeans', 'skirt' => 'skirtmini',
                    'sneakers' => 'shoessneakers', 'boots' => 'bootscasual', 'heels' => 'shoescourts', 'shoes' => 'shoessneakers',
                    'cap' => 'hatcapcasual', 'hat' => 'hatcapcasual', 'glasses' => 'shadesaviators', 'shades' => 'shadesaviators',
                    'chain' => 'necklacechain', 'necklace' => 'necklacechain', 'watch' => 'watchcasual',
                    't-shirt' => 'tshirtcrewneck', 'shirt' => 'shirtcasual', 'tank' => 'tanktopcasual',
                ];
                foreach ($kwRules as $kw => $tpKey) {
                    if (str_contains($ll, $kw)) {
                        $tIdx = $typesMap[$tpKey . $gSfx] ?? $typesMap[$tpKey . ($char === 'jason' ? ':f' : ':m')] ?? null;
                        if ($tIdx !== null && isset($paths[(int)$tIdx])) {
                            $compact = (string)$paths[(int)$tIdx];
                            $url = vc_explorer_expand($compact);
                            break;
                        }
                    }
                }
                if ($url === '' && isset($catsMap['tops' . $gSfx]) && isset($paths[(int)$catsMap['tops' . $gSfx]])) {
                    $compact = (string)$paths[(int)$catsMap['tops' . $gSfx]];
                    $url = vc_explorer_expand($compact);
                }
            }
            if ($url === '' && $pretty === '' && $label === '') {
                continue;
            }
            $seenKeys[$kh] = true;
            if ($label === '' && $pretty !== '') {
                $label = $colour !== '' ? ($pretty . ' (' . $colour . ')') : $pretty;
            }
            $resolved[] = [
                'hash'     => $kh,
                'url'      => $url,
                'name'     => $label,
                'slot'     => $slot,
                'colour'   => $colour,
                'rgb1'     => $rgb1 !== '' ? ('#' . ltrim($rgb1, '#')) : '',
                'rgb2'     => $rgb2 !== '' ? ('#' . ltrim($rgb2, '#')) : '',
                'priority' => vc_explorer_garment_priority($compact !== '' ? $compact : ($slot . ' ' . $pretty)),
                'order'    => (int)$idx,
            ];
        }

        usort($resolved, static function (array $a, array $b): int {
            if ($a['priority'] !== $b['priority']) {
                return $a['priority'] <=> $b['priority'];
            }
            return $a['order'] <=> $b['order'];
        });
    }

    $cleanGarments = [];
    foreach (array_slice($resolved, 0, 12) as $g) {
        $cleanGarments[] = [
            'hash'   => $g['hash'],
            'url'    => $g['url'],
            'name'   => $g['name'],
            'slot'   => $g['slot'],
            'colour' => $g['colour'],
            'rgb1'   => $g['rgb1'],
            'rgb2'   => $g['rgb2'],
        ];
    }

    $primaryUrl = $explorerCharUrl;
    foreach ($cleanGarments as $cg) {
        if ($cg['url'] !== '') {
            $primaryUrl = $cg['url'];
            break;
        }
    }

    $portraitUrl = (string)($cInfo['portrait'] ?? ('/assets/art/' . $char . '-portrait-1200.webp'));
    return [
        'character'         => $char,
        'avatar_url'        => $avatarUrl,
        'portrait_url'      => $portraitUrl,
        'explorer_char_url' => $explorerCharUrl,
        'garments'          => $cleanGarments,
        'primary_url'       => $primaryUrl,
    ];
}

/**
 * Derive a 16-frame 360° transparent RGBA spin sheet URL for a vehicle render URL when available.
 */
function vc_explorer_vehicle_spin_url(string $vehUrl): string
{
    if (!preg_match('#/img/renders/vehicles/([a-z0-9._-]+?)(?:_t)?\.webp$#i', $vehUrl, $m)) {
        return '';
    }
    $slug = strtolower($m[1]);
    $vd = vc_explorer_vehicles_data();
    $spins = is_array($vd['v_spin'] ?? null) ? $vd['v_spin'] : [];
    if (!empty($spins[$slug])) {
        return 'https://six.mics.dev/img/renders/vehicles/' . rawurlencode($slug) . '_spin.webp';
    }
    return '';
}

/**
 * Unified Showcase preview resolver for both HTML rendering and JSON API responses.
 */
function vc_showcase_resolve_media(array $item): array
{
    $isCar = (($item['kind'] ?? '') === 'vehicle');
    $tp = (string)($item['thumb_path'] ?? '');
    $hasUpload = vc_is_valid_upload_thumb($tp);

    if ($isCar) {
        $vehUrl = vc_explorer_vehicle_url($item);
        $vehAbs = ($vehUrl !== '' && str_starts_with($vehUrl, '/'))
            ? ((defined('VC_BASE_URL') ? VC_BASE_URL : 'https://vicecustom.net') . $vehUrl)
            : $vehUrl;
        $spinUrl = vc_explorer_vehicle_spin_url($vehUrl);
        if ($hasUpload) {
            return [
                'mode'              => 'upload',
                'source'            => 'upload',
                'src'               => $tp,
                'abs_url'           => (defined('VC_BASE_URL') ? VC_BASE_URL : 'https://vicecustom.net') . $tp,
                'fallback_url'      => $vehUrl,
                'vehicle_url'       => $vehUrl,
                'vehicle_spin_url'  => $spinUrl,
                'avatar_url'        => '',
                'portrait_url'      => '',
                'explorer_char_url' => '',
                'garments'          => [],
            ];
        }
        return [
            'mode'              => 'explorer_vehicle',
            'source'            => 'explorer',
            'src'               => $vehUrl,
            'abs_url'           => $vehAbs,
            'fallback_url'      => $vehUrl,
            'vehicle_url'       => $vehUrl,
            'vehicle_spin_url'  => $spinUrl,
            'avatar_url'        => '',
            'portrait_url'      => '',
            'explorer_char_url' => '',
            'garments'          => [],
        ];
    }

    $outfit = vc_explorer_outfit_media($item);
    // Prefer the user's real Studio / custom screenshot when valid, while keeping
    // the full garment piece breakdown & portrait for Boutique Studio View and fallback.
    if ($hasUpload) {
        return [
            'mode'              => 'upload',
            'source'            => 'upload',
            'src'               => $tp,
            'abs_url'           => (defined('VC_BASE_URL') ? VC_BASE_URL : 'https://vicecustom.net') . $tp,
            'fallback_url'      => $outfit['avatar_url'],
            'vehicle_url'       => '',
            'vehicle_spin_url'  => '',
            'avatar_url'        => $outfit['avatar_url'],
            'portrait_url'      => $outfit['portrait_url'],
            'explorer_char_url' => $outfit['explorer_char_url'],
            'garments'          => $outfit['garments'],
        ];
    }

    if (!empty($outfit['garments'])) {
        return [
            'mode'              => 'explorer_outfit',
            'source'            => 'explorer',
            'src'               => $outfit['primary_url'],
            'abs_url'           => $outfit['primary_url'],
            'fallback_url'      => $outfit['avatar_url'],
            'vehicle_url'       => '',
            'vehicle_spin_url'  => '',
            'avatar_url'        => $outfit['avatar_url'],
            'portrait_url'      => $outfit['portrait_url'],
            'explorer_char_url' => $outfit['explorer_char_url'],
            'garments'          => $outfit['garments'],
        ];
    }

    return [
        'mode'              => 'explorer_outfit',
        'source'            => 'explorer',
        'src'               => $outfit['primary_url'],
        'abs_url'           => $outfit['primary_url'],
        'fallback_url'      => $outfit['explorer_char_url'],
        'vehicle_url'       => '',
        'vehicle_spin_url'  => '',
        'avatar_url'        => $outfit['avatar_url'],
        'portrait_url'      => $outfit['portrait_url'],
        'explorer_char_url' => $outfit['explorer_char_url'],
        'garments'          => $outfit['garments'],
    ];
}

/**
 * Curated GTA VI Explorer preview tiles (vehicles + Lucia/Jason characters & clothing)
 * shown in empty filter views and on the homepage Showcase band.
 */
function vc_explorer_featured_previews(): array
{
    $d = vc_explorer_vehicles_data();
    $vehicles = [];
    foreach (($d['featured_vehicles'] ?? []) as $fv) {
        $url = vc_explorer_expand((string)($fv['thumb'] ?? ''));
        if ($url !== '') {
            $vehicles[] = [
                'model' => (string)($fv['model'] ?? ''),
                'label' => (string)($fv['label'] ?? ''),
                'class' => (string)($fv['class'] ?? ''),
                'url'   => $url,
            ];
        }
    }

    $chars = [];
    foreach (['lucia', 'jason'] as $who) {
        $c = is_array($d['chars'][$who] ?? null) ? $d['chars'][$who] : [];
        $clothes = [];
        foreach (($c['sample_clothes'] ?? []) as $cp) {
            $u = vc_explorer_expand((string)$cp);
            if ($u !== '') {
                $clothes[] = $u;
            }
        }
        $chars[$who] = [
            'name'              => ucfirst($who),
            'avatar_url'        => (string)($c['avatar'] ?? ('/assets/art/' . $who . '-avatar-256.webp')),
            'explorer_char_url' => vc_explorer_expand((string)($c['explorer'] ?? '')),
            'clothes'           => $clothes,
        ];
    }

    return [
        'vehicles' => $vehicles,
        'chars'    => $chars,
    ];
}
