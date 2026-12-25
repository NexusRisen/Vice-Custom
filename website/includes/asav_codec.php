<?php
declare(strict_types=1);

/**
 * Pure-PHP GTA VI ASAV <-> JSAV Codec for Vice Custom Server (website/api/relay.php).
 *
 * Byte-for-byte port of engine/xboxsave.py + engine/localworker.py (_decode_dir / _encode_dir).
 * Never ships or embeds proprietary keys: loads keys only from a server-private gitignored file
 * (/includes/gtavi_keys.json or /cache/gtavi_keys.json or VC_GTAVI_KEYS_FILE) and verifies the
 * SHA-256 fingerprint before use.
 */

const VC_ASAV_HDR              = 0x170;
const VC_ASAV_TAG              = 32;
const VC_ASAV_SEED             = 0x4BF672ED;
const VC_ASAV_STORY_FLAGS      = 0x180; // 0x80 encrypted | 0x100 integrity trailer
const VC_ASAV_STORY_KIND       = 1;
const VC_ASAV_STORY_MODE       = 3;
const VC_ASAV_PS5_AUTOSAVE_SZ  = 2 * 1024 * 1024;
const VC_ASAV_MAX_FILE         = 32 * 1024 * 1024;
const VC_ASAV_MAX_JSAV         = 64 * 1024 * 1024;
const VC_ASAV_KEYS_FINGERPRINT = 'b988fa760a79070220eefecbf274a5fc549f49d4d983a1d54cb6ac878ec09ebb';

function vc_asav_u32(int $v): int
{
    return $v & 0xFFFFFFFF;
}

function vc_asav_joaat_signed(string $data, int $seed = VC_ASAV_SEED): int
{
    $x = $seed & 0xFFFFFFFF;
    $len = strlen($data);
    for ($i = 0; $i < $len; $i++) {
        $c = ord($data[$i]);
        if ($c > 127) {
            $c -= 256;
        }
        $x = ($x + $c) & 0xFFFFFFFF;
        $x = ($x + (($x << 10) & 0xFFFFFFFF)) & 0xFFFFFFFF;
        $x = ($x ^ (($x >> 6) & 0x03FFFFFF)) & 0xFFFFFFFF;
    }
    $x = ($x + (($x << 3) & 0xFFFFFFFF)) & 0xFFFFFFFF;
    $x = ($x ^ (($x >> 11) & 0x001FFFFF)) & 0xFFFFFFFF;
    $x = ($x + (($x << 15) & 0xFFFFFFFF)) & 0xFFFFFFFF;
    return $x & 0xFFFFFFFF;
}

function vc_asav_header_checksum(string $raw): int
{
    $h = substr($raw, 0, VC_ASAV_HDR);
    $h = substr($h, 0, 0x160) . "\x00\x00\x00\x00" . substr($h, 0x164);
    return vc_asav_joaat_signed($h);
}

function vc_asav_keys_fingerprint(array $keys): string
{
    $inBin = pack('N8', ...$keys['inner']);
    $outBin = pack('N8', ...$keys['outer']);
    return hash('sha256', "save-garage xbox keys v1\x00" . $keys['key'] . $keys['counter'] . $inBin . $outBin);
}

function vc_asav_parse_keys(string $data, bool $verify = true): ?array
{
    if (strlen($data) > 256 * 1024) {
        return null;
    }
    $doc = json_decode($data, true);
    $keyBin = null;
    $ctrBin = null;
    $inner = [];
    $outer = [];

    if (is_array($doc) && isset($doc['key'], $doc['counter'], $doc['inner'], $doc['outer'])) {
        $keyBin = @hex2bin((string)$doc['key']);
        $ctrBin = @hex2bin((string)$doc['counter']);
        if (is_array($doc['inner']) && is_array($doc['outer'])) {
            foreach ($doc['inner'] as $w) {
                $inner[] = hexdec((string)$w) & 0xFFFFFFFF;
            }
            foreach ($doc['outer'] as $w) {
                $outer[] = hexdec((string)$w) & 0xFFFFFFFF;
            }
        }
    } else {
        if (preg_match('/^SAVE_KEY\s*=\s*bytes\.fromhex\(\s*"([0-9a-fA-F]+)"\s*\)/m', $data, $m1)
            && preg_match('/^INITIAL_COUNTER\s*=\s*bytes\.fromhex\(\s*"([0-9a-fA-F]+)"\s*\)/m', $data, $m2)
            && preg_match('/^INNER_STATE\s*=\s*\(([^)]*)\)/m', $data, $m3)
            && preg_match('/^OUTER_STATE\s*=\s*\(([^)]*)\)/m', $data, $m4)) {
            $keyBin = @hex2bin($m1[1]);
            $ctrBin = @hex2bin($m2[1]);
            preg_match_all('/0[xX]([0-9a-fA-F]{1,8})\b/', $m3[1], $inM);
            preg_match_all('/0[xX]([0-9a-fA-F]{1,8})\b/', $m4[1], $outM);
            foreach ($inM[1] as $w) {
                $inner[] = hexdec($w) & 0xFFFFFFFF;
            }
            foreach ($outM[1] as $w) {
                $outer[] = hexdec($w) & 0xFFFFFFFF;
            }
        }
    }

    if (!is_string($keyBin) || strlen($keyBin) !== 32
        || !is_string($ctrBin) || strlen($ctrBin) !== 16
        || count($inner) !== 8 || count($outer) !== 8) {
        return null;
    }

    $keys = ['key' => $keyBin, 'counter' => $ctrBin, 'inner' => $inner, 'outer' => $outer];
    if ($verify && !hash_equals(VC_ASAV_KEYS_FINGERPRINT, vc_asav_keys_fingerprint($keys))) {
        return null;
    }
    return $keys;
}

function vc_asav_load_keys(?string $explicitPath = null): ?array
{
    static $cached = false;
    static $cachedKeys = null;
    if ($explicitPath === null && $cached) {
        return $cachedKeys;
    }

    $candidates = [];
    if ($explicitPath !== null && $explicitPath !== '') {
        $candidates[] = $explicitPath;
    } else {
        if (defined('VC_GTAVI_KEYS_FILE') && is_string(VC_GTAVI_KEYS_FILE) && VC_GTAVI_KEYS_FILE !== '') {
            $candidates[] = VC_GTAVI_KEYS_FILE;
        }
        $envPath = trim((string)(getenv('VC_GTAVI_KEYS_FILE') ?: ''));
        if ($envPath !== '') {
            $candidates[] = $envPath;
        }
        $candidates[] = __DIR__ . DIRECTORY_SEPARATOR . 'gtavi_keys.json';
        if (defined('VC_CACHE_DIR')) {
            $candidates[] = VC_CACHE_DIR . DIRECTORY_SEPARATOR . 'gtavi_keys.json';
        }
    }

    $found = null;
    foreach ($candidates as $p) {
        if (is_file($p) && is_readable($p)) {
            $raw = @file_get_contents($p);
            if (is_string($raw) && $raw !== '') {
                $k = vc_asav_parse_keys($raw, true);
                if ($k !== null) {
                    $found = $k;
                    break;
                }
            }
        }
    }

    if ($explicitPath === null) {
        $cached = true;
        $cachedKeys = $found;
    }
    return $found;
}

function vc_asav_parse_header(string $raw): ?array
{
    if (strlen($raw) < VC_ASAV_HDR || substr($raw, 0, 4) !== 'ASAV') {
        return null;
    }
    $u = unpack('V7', substr($raw, 4, 28));
    if (!is_array($u) || (int)$u[5] !== VC_ASAV_HDR) {
        return null;
    }
    $slotRaw = substr($raw, 0x128, 0x150 - 0x128);
    $nul = strpos($slotRaw, "\x00");
    $slot = $nul === false ? $slotRaw : substr($slotRaw, 0, $nul);

    $u2 = unpack('Vautosave/Vlist_param', substr($raw, 0x150, 8));
    $u3 = unpack('Vindex/Vchecksum', substr($raw, 0x15C, 8));
    $u4 = unpack('Vend', substr($raw, 0x168, 4));
    $checksum = (int)$u3['checksum'];

    return [
        'version'     => (int)$u[1],
        'kind'        => (int)$u[2],
        'mode'        => (int)$u[3],
        'flags'       => (int)$u[4],
        'clear'       => (int)$u[6],
        'decoded'     => (int)$u[7],
        'slot'        => $slot,
        'autosave'    => (int)$u2['autosave'],
        'index'       => (int)$u3['index'],
        'checksum'    => $checksum,
        'end'         => (int)$u4['end'],
        'checksum_ok' => ($checksum === vc_asav_header_checksum($raw)),
    ];
}

function vc_asav_check_story_header(array $h, ?int $rawLen = null, bool $checkSizes = true): bool
{
    if (!in_array($h['version'], [1, 2], true)) {
        return false;
    }
    if ($h['kind'] !== VC_ASAV_STORY_KIND || !preg_match('/^SARC[0-9]{4}$/', $h['slot'])) {
        return false;
    }
    if ($h['flags'] !== VC_ASAV_STORY_FLAGS || $h['mode'] !== VC_ASAV_STORY_MODE) {
        return false;
    }
    if (!$h['checksum_ok']) {
        return false;
    }
    if (!$checkSizes) {
        return true;
    }
    $end = $h['end'];
    if ($end < VC_ASAV_HDR + 16 + VC_ASAV_TAG || (($end - VC_ASAV_HDR - VC_ASAV_TAG) % 16) !== 0) {
        return false;
    }
    if ($rawLen !== null && $end > $rawLen) {
        return false;
    }
    if (!($h['clear'] > VC_ASAV_HDR && $h['clear'] <= $end - VC_ASAV_TAG)) {
        return false;
    }
    if (!($h['decoded'] > VC_ASAV_HDR && $h['decoded'] <= VC_ASAV_HDR + VC_ASAV_MAX_JSAV)) {
        return false;
    }
    return true;
}

function vc_asav_ctr_crypt(array $keys, string $data): string
{
    $out = openssl_encrypt($data, 'aes-256-ctr', $keys['key'], OPENSSL_RAW_DATA | OPENSSL_ZERO_PADDING, $keys['counter']);
    if (!is_string($out)) {
        throw new RuntimeException('AES-256-CTR failed');
    }
    return $out;
}

function vc_asav_pkcs7_pad(string $data): string
{
    $n = 16 - (strlen($data) % 16);
    return $data . str_repeat(chr($n), $n);
}

function vc_asav_pkcs7_unpad(string $data): ?string
{
    $len = strlen($data);
    if ($len === 0 || ($len % 16) !== 0) {
        return null;
    }
    $n = ord($data[$len - 1]);
    if ($n < 1 || $n > 16 || substr($data, -$n) !== str_repeat(chr($n), $n)) {
        return null;
    }
    return substr($data, 0, $len - $n);
}

function vc_asav_sha256_blocks(array $state, string $data): array
{
    static $K = [
        0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
        0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
        0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
        0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
        0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
        0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
        0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
        0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
    ];

    [$a0, $b0, $c0, $d0, $e0, $f0, $g0, $h0] = $state;
    $len = strlen($data);
    $w = [];

    for ($off = 0; $off < $len; $off += 64) {
        $blk = unpack('N16', substr($data, $off, 64));
        for ($i = 0; $i < 16; $i++) {
            $w[$i] = $blk[$i + 1];
        }
        for ($i = 16; $i < 64; $i++) {
            $x = $w[$i - 15];
            $y = $w[$i - 2];
            $s0 = (($x >> 7) & 0x01FFFFFF) | (($x << 25) & 0xFFFFFFFF);
            $s0 ^= (($x >> 18) & 0x00003FFF) | (($x << 14) & 0xFFFFFFFF);
            $s0 ^= (($x >> 3) & 0x1FFFFFFF);
            $s1 = (($y >> 17) & 0x00007FFF) | (($y << 15) & 0xFFFFFFFF);
            $s1 ^= (($y >> 19) & 0x00001FFF) | (($y << 13) & 0xFFFFFFFF);
            $s1 ^= (($y >> 10) & 0x003FFFFF);
            $w[$i] = ($w[$i - 16] + $w[$i - 7] + $s0 + $s1) & 0xFFFFFFFF;
        }
        $a = $a0; $b = $b0; $c = $c0; $d = $d0;
        $e = $e0; $f = $f0; $g = $g0; $h = $h0;
        for ($i = 0; $i < 64; $i++) {
            $S1 = ((($e >> 6) & 0x03FFFFFF) | (($e << 26) & 0xFFFFFFFF))
                ^ ((($e >> 11) & 0x001FFFFF) | (($e << 21) & 0xFFFFFFFF))
                ^ ((($e >> 25) & 0x0000007F) | (($e << 7) & 0xFFFFFFFF));
            $ch = ($g ^ ($e & ($f ^ $g))) & 0xFFFFFFFF;
            $t1 = ($h + $S1 + $ch + $K[$i] + $w[$i]) & 0xFFFFFFFF;
            $S0 = ((($a >> 2) & 0x3FFFFFFF) | (($a << 30) & 0xFFFFFFFF))
                ^ ((($a >> 13) & 0x0007FFFF) | (($a << 19) & 0xFFFFFFFF))
                ^ ((($a >> 22) & 0x000003FF) | (($a << 10) & 0xFFFFFFFF));
            $maj = (($a & $b) | ($c & ($a | $b))) & 0xFFFFFFFF;
            $t2 = ($S0 + $maj) & 0xFFFFFFFF;

            $h = $g;
            $g = $f;
            $f = $e;
            $e = ($d + $t1) & 0xFFFFFFFF;
            $d = $c;
            $c = $b;
            $b = $a;
            $a = ($t1 + $t2) & 0xFFFFFFFF;
        }
        $a0 = ($a0 + $a) & 0xFFFFFFFF;
        $b0 = ($b0 + $b) & 0xFFFFFFFF;
        $c0 = ($c0 + $c) & 0xFFFFFFFF;
        $d0 = ($d0 + $d) & 0xFFFFFFFF;
        $e0 = ($e0 + $e) & 0xFFFFFFFF;
        $f0 = ($f0 + $f) & 0xFFFFFFFF;
        $g0 = ($g0 + $g) & 0xFFFFFFFF;
        $h0 = ($h0 + $h) & 0xFFFFFFFF;
    }
    return [$a0, $b0, $c0, $d0, $e0, $f0, $g0, $h0];
}

function vc_asav_sha256_resume(array $state, string $message): string
{
    $total = 64 + strlen($message);
    $padZeros = (55 - ($total % 64) + 64) % 64;
    $bitLen = $total * 8;
    $hi = ($bitLen >> 32) & 0xFFFFFFFF;
    $lo = $bitLen & 0xFFFFFFFF;
    $padded = $message . "\x80" . str_repeat("\x00", $padZeros) . pack('NN', $hi, $lo);
    $st = vc_asav_sha256_blocks($state, $padded);
    return pack('N8', ...$st);
}

function vc_asav_save_tag(array $keys, string $covered): string
{
    return vc_asav_sha256_resume($keys['outer'], vc_asav_sha256_resume($keys['inner'], $covered));
}

function vc_asav_lz4_decompress(string $src, int $limit = VC_ASAV_MAX_JSAV): string
{
    $out = '';
    $outLen = 0;
    $i = 0;
    $n = strlen($src);

    while ($i < $n) {
        $t = ord($src[$i++]);
        $lit = $t >> 4;
        if ($lit === 15) {
            while (true) {
                if ($i >= $n) {
                    throw new RuntimeException('bad lz4 literal length');
                }
                $b = ord($src[$i++]);
                $lit += $b;
                if ($b !== 255) {
                    break;
                }
            }
        }
        if ($i + $lit > $n || $outLen + $lit > $limit) {
            throw new RuntimeException('bad lz4 literals');
        }
        if ($lit > 0) {
            $out .= substr($src, $i, $lit);
            $i += $lit;
            $outLen += $lit;
        }
        if ($i === $n) {
            break;
        }
        if ($i + 2 > $n) {
            throw new RuntimeException('bad lz4 offset');
        }
        $off = ord($src[$i]) | (ord($src[$i + 1]) << 8);
        $i += 2;
        $m = $t & 15;
        if ($m === 15) {
            while (true) {
                if ($i >= $n) {
                    throw new RuntimeException('bad lz4 match length');
                }
                $b = ord($src[$i++]);
                $m += $b;
                if ($b !== 255) {
                    break;
                }
            }
        }
        $m += 4;
        if ($off === 0 || $off > $outLen || $outLen + $m > $limit) {
            throw new RuntimeException('bad lz4 match');
        }
        $start = $outLen - $off;
        if ($off >= $m) {
            $out .= substr($out, $start, $m);
        } else {
            $piece = substr($out, $start);
            $q = intdiv($m, $off);
            $r = $m % $off;
            $out .= str_repeat($piece, $q) . ($r > 0 ? substr($piece, 0, $r) : '');
        }
        $outLen += $m;
    }
    return $out;
}

function vc_asav_lz4_len(int $v): string
{
    $s = '';
    while ($v >= 255) {
        $s .= "\xFF";
        $v -= 255;
    }
    return $s . chr($v);
}

function vc_asav_lz4_compress(string $src): string
{
    $n = strlen($src);
    $out = '';
    $anchor = 0;
    $p = 0;
    $lastMatch = $n - 12;
    $endMatch = $n - 5;
    $table = [];

    while ($p < $lastMatch) {
        $key = substr($src, $p, 4);
        $c = $table[$key] ?? null;
        $table[$key] = $p;
        if ($c === null || ($p - $c) > 65535) {
            $p++;
            continue;
        }
        $ml = 4;
        $cap = $endMatch - $p;
        while ($ml + 32 <= $cap && substr($src, $c + $ml, 32) === substr($src, $p + $ml, 32)) {
            $ml += 32;
        }
        while ($ml < $cap && $src[$c + $ml] === $src[$p + $ml]) {
            $ml++;
        }
        $lit = $p - $anchor;
        $out .= chr((min($lit, 15) << 4) | min($ml - 4, 15));
        if ($lit >= 15) {
            $out .= vc_asav_lz4_len($lit - 15);
        }
        if ($lit > 0) {
            $out .= substr($src, $anchor, $lit);
        }
        $out .= pack('v', $p - $c);
        if (($ml - 4) >= 15) {
            $out .= vc_asav_lz4_len($ml - 19);
        }
        $p += $ml;
        $anchor = $p;
        if (($p - 2) < $lastMatch) {
            $table[substr($src, $p - 2, 4)] = $p - 2;
        }
    }
    $lit = $n - $anchor;
    $out .= chr(min($lit, 15) << 4);
    if ($lit >= 15) {
        $out .= vc_asav_lz4_len($lit - 15);
    }
    if ($lit > 0) {
        $out .= substr($src, $anchor);
    }
    return $out;
}

function vc_asav_slayer_wrap(string $name, string $data): string
{
    $len = strlen($data);
    $lo = $len & 0xFFFFFFFF;
    $hi = ($len >> 32) & 0xFFFFFFFF;
    return "SLAYER1\x00" . pack('VV', 1, strlen($name)) . $name . pack('VV', $lo, $hi) . $data;
}

function vc_asav_slayer_unwrap(string $chives): ?string
{
    if (substr($chives, 0, 8) !== "SLAYER1\x00") {
        return null;
    }
    $at = 12;
    $total = strlen($chives);
    while ($at + 4 <= $total) {
        $u = unpack('Vnlen', substr($chives, $at, 4));
        $at += 4 + (int)$u['nlen'];
        if ($at + 8 > $total) {
            return null;
        }
        $u2 = unpack('Vlo/Vhi', substr($chives, $at, 8));
        $size = ((int)$u2['hi'] << 32) | (int)$u2['lo'];
        $at += 8;
        if ($size < 0 || $at + $size > $total) {
            return null;
        }
        if (substr($chives, $at, 4) === 'ASAV') {
            return substr($chives, $at, $size);
        }
        $at += $size;
    }
    return null;
}

function vc_asav_decode(string $raw, array $keys, bool $checkTag = true): array
{
    if (strlen($raw) > VC_ASAV_MAX_FILE) {
        throw new RuntimeException('ASAV too large');
    }
    $h = vc_asav_parse_header($raw);
    if ($h === null || !vc_asav_check_story_header($h, strlen($raw), true)) {
        throw new RuntimeException('Invalid ASAV story header');
    }
    $end = $h['end'];
    $covered = substr($raw, 0, $end - VC_ASAV_TAG);
    if ($checkTag && !hash_equals(vc_asav_save_tag($keys, $covered), substr($raw, $end - VC_ASAV_TAG, VC_ASAV_TAG))) {
        throw new RuntimeException('ASAV integrity trailer mismatch');
    }
    $ct = substr($raw, VC_ASAV_HDR, $end - VC_ASAV_TAG - VC_ASAV_HDR);
    $comp = vc_asav_pkcs7_unpad(vc_asav_ctr_crypt($keys, $ct));
    if ($comp === null || (VC_ASAV_HDR + strlen($comp)) !== $h['clear']) {
        throw new RuntimeException('ASAV padding or packed size mismatch');
    }
    $jsav = vc_asav_lz4_decompress($comp, $h['decoded'] - VC_ASAV_HDR);
    if ((VC_ASAV_HDR + strlen($jsav)) !== $h['decoded'] || substr($jsav, 0, 4) !== 'JSAV') {
        throw new RuntimeException('ASAV unpacked size or JSAV magic mismatch');
    }
    return ['jsav' => $jsav, 'header' => $h];
}

function vc_asav_encode(string $jsav, string $template, array $keys, ?int $version = null): string
{
    $th = vc_asav_parse_header($template);
    if ($th === null || !vc_asav_check_story_header($th, null, false)) {
        throw new RuntimeException('Invalid ASAV template header');
    }
    $ver = $version ?? $th['version'];
    if (!in_array($ver, [1, 2], true) || substr($jsav, 0, 4) !== 'JSAV' || strlen($jsav) > VC_ASAV_MAX_JSAV) {
        throw new RuntimeException('Invalid JSAV input');
    }
    $comp = vc_asav_lz4_compress($jsav);
    $ct = vc_asav_ctr_crypt($keys, vc_asav_pkcs7_pad($comp));
    $end = VC_ASAV_HDR + strlen($ct) + VC_ASAV_TAG;

    $head = substr($template, 0, VC_ASAV_HDR);
    $head = substr_replace($head, pack('V', $ver), 4, 4);
    $head = substr_replace($head, pack('VV', VC_ASAV_HDR + strlen($comp), VC_ASAV_HDR + strlen($jsav)), 0x18, 8);
    $head = substr_replace($head, pack('V', $end), 0x168, 4);
    $csum = vc_asav_header_checksum($head);
    $head = substr_replace($head, pack('V', $csum), 0x160, 4);

    $covered = $head . $ct;
    $out = $covered . vc_asav_save_tag($keys, $covered);

    // Round-trip self-check (matches xboxsave.py encode)
    $back = vc_asav_decode($out, $keys, false);
    if ($back['jsav'] !== $jsav || $back['header']['version'] !== $ver) {
        throw new RuntimeException('ASAV self-check failed');
    }
    return $out;
}

function vc_asav_to_ps5_autosave(string $asav, ?string $old = null): string
{
    $len = strlen($asav);
    if ($len > VC_ASAV_PS5_AUTOSAVE_SZ) {
        throw new RuntimeException('Autosave exceeds 2 MiB');
    }
    $rest = ($old !== null && strlen($old) >= VC_ASAV_PS5_AUTOSAVE_SZ)
        ? substr($old, $len, VC_ASAV_PS5_AUTOSAVE_SZ - $len)
        : '';
    return $asav . $rest . str_repeat("\x00", VC_ASAV_PS5_AUTOSAVE_SZ - $len - strlen($rest));
}

/**
 * Post-process a PS5 decrypt result ZIP: convert any top-level ASAV story save to JSAV
 * and add chives.dat (SLAYER1 wrapper of the original ASAV) right beside it.
 */
function vc_asav_decode_zip_inplace(string $zipPath, array $keys): bool
{
    if (!class_exists('ZipArchive') || !is_file($zipPath)) {
        return false;
    }
    $zip = new ZipArchive();
    if ($zip->open($zipPath) !== true) {
        return false;
    }
    $updates = [];
    for ($i = 0; $i < $zip->numFiles; $i++) {
        $st = $zip->statIndex($i);
        if (!is_array($st)) {
            continue;
        }
        $name = (string)($st['name'] ?? '');
        if ($name === '' || str_ends_with($name, '/') || str_contains($name, '/sce_sys/') || str_starts_with($name, 'sce_sys/')) {
            continue;
        }
        $base = basename($name);
        if ($base === 'chives.dat' || $base === 'chives.json') {
            continue;
        }
        $raw = $zip->getFromIndex($i);
        if (!is_string($raw) || strlen($raw) < VC_ASAV_HDR || substr($raw, 0, 4) !== 'ASAV') {
            continue;
        }
        try {
            $dec = vc_asav_decode($raw, $keys, true);
        } catch (Throwable) {
            continue;
        }
        $dir = dirname($name);
        $chivesEntry = ($dir === '.' || $dir === '') ? 'chives.dat' : ($dir . '/chives.dat');
        $updates[$name] = $dec['jsav'];
        $updates[$chivesEntry] = vc_asav_slayer_wrap($base, $raw);
    }
    foreach ($updates as $entryName => $bytes) {
        $zip->addFromString($entryName, $bytes);
    }
    $zip->close();
    return true;
}

/**
 * Pre-process an encrypt workspace ZIP into a CM_STORE ZIP for vicesave-ps5.elf:
 * encodes any JSAV story save back into native ASAV using chives.dat as template,
 * pads PS5 Autosave (memory.dat / SARC0015) to 2 MiB, and drops chives.dat.
 */
function vc_asav_encode_zip_to_stored(string $srcZip, string $destZip, array $keys): bool
{
    if (!class_exists('ZipArchive') || !is_file($srcZip)) {
        return false;
    }
    $zin = new ZipArchive();
    if ($zin->open($srcZip) !== true) {
        return false;
    }
    $entries = [];
    $templates = [];
    for ($i = 0; $i < $zin->numFiles; $i++) {
        $st = $zin->statIndex($i);
        if (!is_array($st)) {
            continue;
        }
        $name = (string)($st['name'] ?? '');
        if ($name === '' || str_contains($name, '..') || str_starts_with($name, '/')) {
            continue;
        }
        if (str_ends_with($name, '/')) {
            $entries[$name] = null;
            continue;
        }
        $data = $zin->getFromIndex($i);
        if (!is_string($data)) {
            $zin->close();
            return false;
        }
        $dir = dirname($name);
        $dirKey = ($dir === '.' ? '' : $dir);
        if (basename($name) === 'chives.dat') {
            $tpl = vc_asav_slayer_unwrap($data);
            if ($tpl !== null) {
                $templates[$dirKey] = $tpl;
            }
            continue; // drop chives.dat from PS5 PFS input
        }
        $entries[$name] = $data;
    }
    $zin->close();

    $zout = new ZipArchive();
    if ($zout->open($destZip, ZipArchive::CREATE | ZipArchive::OVERWRITE) !== true) {
        return false;
    }
    foreach ($entries as $name => $data) {
        if ($data === null) {
            $zout->addEmptyDir($name);
            continue;
        }
        $dir = dirname($name);
        $dirKey = ($dir === '.' ? '' : $dir);
        if (substr($data, 0, 4) === 'JSAV' && isset($templates[$dirKey])) {
            try {
                $tpl = $templates[$dirKey];
                $encoded = vc_asav_encode($data, $tpl, $keys, 1);
                $th = vc_asav_parse_header($tpl);
                if (basename($name) === 'memory.dat' || ($th !== null && $th['slot'] === 'SARC0015')) {
                    $encoded = vc_asav_to_ps5_autosave($encoded, $tpl);
                }
                $data = $encoded;
            } catch (Throwable) {
                $zout->close();
                @unlink($destZip);
                return false;
            }
        }
        $zout->addFromString($name, $data);
        $zout->setCompressionName($name, ZipArchive::CM_STORE);
    }
    $zout->close();
    return is_file($destZip);
}
