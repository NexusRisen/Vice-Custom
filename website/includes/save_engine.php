<?php
declare(strict_types=1);

require_once __DIR__ . '/config.php';

/**
 * Pure PHP GTA VI Story Save Engine (ASAV Inspector + JSAV Parser & Safe In-Place Patcher).
 * Supports PS5 / Xbox Series / VIctory / Whiplash ASAV inspection, ZIP archive scanning,
 * and decrypted JSAV money + BuckMe ledger + stats mirrors + garage plate editing.
 */

const VC_ASAV_HDR = 0x170;
const VC_ASAV_SEED = 0x4BF672ED;

const VC_SEC_INV      = 0xD3F59A5E;
const VC_SEC_STAT     = 0x0635CBD9;
const VC_SEC_LEDGER   = 0x6296C122;
const VC_SEC_VEH      = 0x7E56D644;
const VC_SEC_UNLOCK_A = 0x6DF5D2CF;
const VC_SEC_UNLOCK_B = 0x7F587594;

const VC_K_UNLOCK_IDS    = '$0xc17a88eb';
const VC_K_UNLOCK_STATES = '$0xd681b464';

const VC_K_MAIN   = '$0xfc8f2620';
const VC_K_GUID   = '$0xb4bfeab1';
const VC_K_PARENT = '$0xc5730137';
const VC_K_ITEM   = '$0xbe8e255c';
const VC_K_SLOT   = '$0x12ae4287';
const VC_K_QTY    = '$0xe3fead7a';
const VC_K_FLAG   = '$0x63b44f39';
const VC_K_PARENTS = '$0xd558e4da';

const VC_LEDGER_CHECKING = '$0x1e1e8a08';
const VC_LEDGER_SAVINGS  = '$0xf4a14422';
const VC_LEDGER_PENDING  = '$0x92a8e532';
const VC_K_ENTRY   = '$0x9d8e7980';
const VC_K_DELTA   = '$0xa662d8be';
const VC_K_BALANCE = '$0x818f6f6d';

const VC_K_RECORDS   = '$0x74b31be3';
const VC_K_REC_ID    = '$0x1b60404d';
const VC_K_REC_VER   = '$0x68c27e33';
const VC_K_REC_CRC   = '$0x5405a4f4';
const VC_K_REC_BYTES = '$0x08ccb621';

const VC_MAX_UPLOAD_BYTES = 48 * 1024 * 1024;
const VC_TMP_TTL_SECONDS  = 900; // 15 minutes auto-purge

/**
 * Jenkins one-at-a-time unsigned hash (lowercase ASCII).
 */
function vc_joaat(string $name): int
{
    $h = 0;
    $len = strlen($name);
    for ($i = 0; $i < $len; $i++) {
        $h = ($h + ord($name[$i])) & 0xFFFFFFFF;
        $h = ($h + (($h << 10) & 0xFFFFFFFF)) & 0xFFFFFFFF;
        $h ^= ($h >> 6) & 0x03FFFFFF;
    }
    $h = ($h + (($h << 3) & 0xFFFFFFFF)) & 0xFFFFFFFF;
    $h ^= ($h >> 11) & 0x001FFFFF;
    return ($h + (($h << 15) & 0xFFFFFFFF)) & 0xFFFFFFFF;
}

/**
 * Jenkins one-at-a-time over signed bytes (ASAV header checksum).
 */
function vc_joaat_signed(string $data, int $seed = VC_ASAV_SEED): int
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
        $x ^= ($x >> 6) & 0x03FFFFFF;
    }
    $x = ($x + (($x << 3) & 0xFFFFFFFF)) & 0xFFFFFFFF;
    $x ^= ($x >> 11) & 0x001FFFFF;
    return ($x + (($x << 15) & 0xFFFFFFFF)) & 0xFFFFFFFF;
}

function vc_u32(int $v): int
{
    return $v & 0xFFFFFFFF;
}

function vc_s32(int $v): int
{
    $v &= 0xFFFFFFFF;
    return ($v & 0x80000000) ? ($v - 0x100000000) : $v;
}

function vc_arr(mixed $x): array
{
    if (is_array($x) && array_key_exists('$data', $x)) {
        return is_array($x['$data']) ? $x['$data'] : [];
    }
    if (is_array($x) && array_key_exists('$content', $x)) {
        return [];
    }
    return is_array($x) ? $x : [];
}

/**
 * Known human-readable section labels for GTA VI JSAV blocks.
 */
function vc_section_name(int $hash): string
{
    static $map = [
        0xD3F59A5E => 'Player Inventories (Cash, BuckMe, Weapons, Garages, Wardrobe)',
        0x0635CBD9 => 'Player & World Stats',
        0x6296C122 => 'BuckMe Bank Ledger',
        0x7E56D644 => 'Garage & Tracked Vehicle Records',
        0x39F9D084 => 'Script Vehicle Tracking',
        0x6DF5D2CF => 'Property & Feature Unlocks A',
        0x7F587594 => 'Property & Feature Unlocks B',
    ];
    return $map[$hash] ?? sprintf('Game Save Section 0x%08x', $hash);
}

/**
 * Inspect an encrypted PS5 / Xbox Series / VIctory / Whiplash ASAV container header.
 */
function vc_parse_asav(string $raw, string $filename = 'save'): array
{
    if (strlen($raw) < VC_ASAV_HDR || substr($raw, 0, 4) !== 'ASAV') {
        throw new RuntimeException('Not a valid ASAV save container.');
    }
    $u = unpack('Vver/Vkind/Vmode/Vflags/VhdrSize/VclearEnd/VdecodedEnd', substr($raw, 4, 28));
    $tsParts = unpack('Vlo/Vhi', substr($raw, 0x20, 8));
    $timestamp = ($tsParts['hi'] * 4294967296) + $tsParts['lo'];

    $titleRaw = substr($raw, 0x28, 256);
    $title = '';
    if (function_exists('mb_convert_encoding')) {
        $title = mb_convert_encoding($titleRaw, 'UTF-8', 'UTF-16LE');
    } else {
        for ($i = 0; $i < 256; $i += 2) {
            $ch = ord($titleRaw[$i]) | (ord($titleRaw[$i + 1]) << 8);
            if ($ch === 0) {
                break;
            }
            $title .= ($ch < 128) ? chr($ch) : '?';
        }
    }
    $title = trim(explode("\0", $title, 2)[0]);

    $slot = trim(explode("\0", substr($raw, 0x128, 40), 2)[0]);
    $tail = unpack('Vautosave/VlistParam/gpercent/VslotIdx/Vchecksum/Vzero1/VlogicalEnd', substr($raw, 0x150, 28));

    $hdrForCheck = substr($raw, 0, VC_ASAV_HDR);
    $hdrForCheck = substr_replace($hdrForCheck, "\0\0\0\0", 0x160, 4);
    $expectedCsum = vc_joaat_signed($hdrForCheck);
    $checksumOk = (vc_u32((int)$tail['checksum']) === $expectedCsum);

    $platformCode = (int)$u['ver'];
    $platform = $platformCode === 1 ? 'PlayStation 5' : ($platformCode === 2 ? 'Xbox Series / VIctory / Whiplash' : 'Unknown (' . $platformCode . ')');
    $kindMap = [1 => 'Story Save', 2 => 'Settings', 3 => 'Player Profile'];
    $kind = $kindMap[(int)$u['kind']] ?? ('Type ' . (int)$u['kind']);
    $flags = (int)$u['flags'];

    return [
        'format' => 'asav',
        'filename' => $filename,
        'size' => strlen($raw),
        'size_human' => vc_format_bytes(strlen($raw)),
        'platform' => $platform,
        'platform_code' => $platformCode,
        'kind' => $kind,
        'slot' => $slot ?: 'Unknown',
        'slot_index' => (int)$tail['slotIdx'],
        'is_autosave' => ((int)$tail['autosave'] !== 0) || strtoupper($slot) === 'SARC0015',
        'title' => $title ?: 'GTA VI Story Save',
        'completion' => round((float)$tail['percent'], 2),
        'saved_at' => $timestamp > 1000000000 ? gmdate('Y-m-d H:i:s \U\T\C', (int)$timestamp) : 'Unknown',
        'encrypted' => (bool)($flags & 0x80),
        'has_integrity' => (bool)($flags & 0x100),
        'checksum_valid' => $checksumOk,
        'checksum_hex' => sprintf('0x%08x', vc_u32((int)$tail['checksum'])),
        'logical_end' => (int)$tail['logicalEnd'],
        'unpacked_jsav_size' => max(0, (int)$u['decodedEnd'] - VC_ASAV_HDR),
        'editable_directly' => false,
    ];
}

/**
 * Inspect a ZIP backup (VIctory F1 export, Whiplash backup, Xbox blobs, or decrypted JSAV zip).
 */
function vc_inspect_zip(string $path, string $filename): array
{
    if (!class_exists('ZipArchive')) {
        throw new RuntimeException('ZIP extension is not enabled on this PHP server.');
    }
    $zip = new ZipArchive();
    if ($zip->open($path) !== true) {
        throw new RuntimeException('Could not open ZIP archive.');
    }
    $slots = [];
    $firstJsav = null;
    $count = min($zip->numFiles, 2048);

    for ($i = 0; $i < $count; $i++) {
        $stat = $zip->statIndex($i);
        if (!$stat || ($stat['size'] ?? 0) < 32 || ($stat['size'] ?? 0) > 32 * 1024 * 1024) {
            continue;
        }
        $name = (string)$stat['name'];
        $stream = $zip->getStream($name);
        if (!$stream) {
            continue;
        }
        $head = fread($stream, VC_ASAV_HDR);
        fclose($stream);
        if (!is_string($head) || strlen($head) < 4) {
            continue;
        }
        $magic = substr($head, 0, 4);
        if ($magic === 'ASAV' && strlen($head) >= VC_ASAV_HDR) {
            try {
                $info = vc_parse_asav($head . str_repeat("\0", max(0, (int)$stat['size'] - strlen($head))), basename($name));
                $info['zip_entry'] = $name;
                $info['size'] = (int)$stat['size'];
                $info['size_human'] = vc_format_bytes((int)$stat['size']);
                $slots[] = $info;
            } catch (Throwable) {
            }
        } elseif ($magic === 'JSAV' && $firstJsav === null) {
            $firstJsav = $name;
        }
    }

    $jsavBytes = null;
    if ($firstJsav !== null) {
        $jsavBytes = $zip->getFromName($firstJsav);
    }
    $zip->close();

    if (is_string($jsavBytes) && substr($jsavBytes, 0, 4) === 'JSAV') {
        return ['kind' => 'jsav_from_zip', 'entry' => $firstJsav, 'bytes' => $jsavBytes];
    }
    if (!empty($slots)) {
        return [
            'kind' => 'asav_zip',
            'format' => 'asav_zip',
            'filename' => $filename,
            'slot_count' => count($slots),
            'slots' => $slots,
            'editable_directly' => false,
        ];
    }
    throw new RuntimeException('No GTA VI ASAV or decrypted JSAV story saves were found inside this ZIP.');
}

/**
 * Load a decrypted JSAV binary into sections, gaps, header prefix, and 4-byte tail.
 */
function vc_jsav_load(string $raw): array
{
    if (strlen($raw) < 36 || substr($raw, 0, 4) !== 'JSAV') {
        throw new RuntimeException('File is not a decrypted GTA VI JSAV save.');
    }
    $counts = unpack('Vn1/Vn2', substr($raw, 8, 8));
    $n = (int)$counts['n1'] + (int)$counts['n2'];
    if ($n < 1 || $n > 512 || (16 + 20 * $n) > strlen($raw)) {
        throw new RuntimeException('Corrupt or unsupported JSAV section table.');
    }
    $ents = [];
    $secs = [];
    for ($i = 0; $i < $n; $i++) {
        $e = array_values(unpack('V5', substr($raw, 16 + 20 * $i, 20)));
        if ($e[3] + $e[4] > strlen($raw)) {
            throw new RuntimeException('JSAV section extends past end of file.');
        }
        $ents[] = $e;
        $secs[] = substr($raw, $e[3], $e[4]);
    }
    $gaps = [];
    for ($i = 0; $i < $n - 1; $i++) {
        $gStart = $ents[$i][3] + $ents[$i][4];
        $gLen = $ents[$i + 1][3] - $gStart;
        $gaps[] = $gLen > 0 ? substr($raw, $gStart, $gLen) : '';
    }
    $end = $ents[$n - 1][3] + $ents[$n - 1][4];
    $head = substr($raw, 0, $ents[0][3]);
    $tail = substr($raw, $end, 4);

    return [
        'ents' => $ents,
        'secs' => $secs,
        'gaps' => $gaps,
        'head' => $head,
        'tail' => $tail,
        'min_len' => strlen($raw),
    ];
}

function vc_jsav_padding(int $bodyEnd): string
{
    $pad = 2 + ((-($bodyEnd + 2)) % 16 + 16) % 16;
    return str_repeat("\0", $pad);
}

function vc_jsav_find_section(array $ents, int $hash): int
{
    foreach ($ents as $i => $e) {
        if (vc_u32((int)$e[0]) === vc_u32($hash)) {
            return $i;
        }
    }
    return -1;
}

function vc_jsav_rebuild(array $jsav): string
{
    $out = $jsav['head'];
    $ents = $jsav['ents'];
    $secs = $jsav['secs'];
    $gaps = $jsav['gaps'];
    $n = count($secs);

    for ($i = 0; $i < $n; $i++) {
        json_decode($secs[$i], false, 512, JSON_THROW_ON_ERROR);
        $ents[$i][3] = strlen($out);
        $ents[$i][4] = strlen($secs[$i]);
        $out .= $secs[$i];
        if ($i < $n - 1) {
            $out .= $gaps[$i];
        }
    }
    $out .= $jsav['tail'];
    for ($i = 0; $i < $n; $i++) {
        $packed = pack('V5', $ents[$i][0], $ents[$i][1], $ents[$i][2], $ents[$i][3], $ents[$i][4]);
        $out = substr_replace($out, $packed, 16 + 20 * $i, 20);
    }
    $out .= vc_jsav_padding(strlen($out));
    if (strlen($out) < $jsav['min_len']) {
        $out .= str_repeat("\0", $jsav['min_len'] - strlen($out));
    }
    return $out;
}

/**
 * Parse protagonist inventory arrays from section 0xd3f59a5e.
 */
function vc_read_inventories(string $invText): array
{
    $root = json_decode($invText, true);
    $list = $root['$0x7a47cb05']['$0xd3f59a5e']['$0x789bdd41'] ?? null;
    if (!is_array($list)) {
        return [];
    }
    $out = [];
    foreach ($list as $idx => $inv) {
        $main = $inv[VC_K_MAIN] ?? null;
        if (!is_array($main)) {
            continue;
        }
        $guids   = vc_arr($main[VC_K_GUID] ?? []);
        $parents = vc_arr($main[VC_K_PARENT] ?? []);
        $items   = array_map(static fn($x) => vc_u32((int)$x), vc_arr($main[VC_K_ITEM] ?? []));
        $slots   = array_map(static fn($x) => vc_u32((int)$x), vc_arr($main[VC_K_SLOT] ?? []));
        $qty     = array_map(static fn($x) => (int)$x, vc_arr($main[VC_K_QTY] ?? []));
        $pGuids  = vc_arr($inv[VC_K_PARENTS] ?? []);
        $out[$idx] = [
            'guids' => $guids,
            'parent_idx' => $parents,
            'parent_guids' => $pGuids,
            'items' => $items,
            'slots' => $slots,
            'qty' => $qty,
            'row_count' => count($qty),
        ];
    }
    return $out;
}

function vc_guid_key(mixed $g): string
{
    if (is_array($g)) {
        return json_encode($g);
    }
    return (string)$g;
}

/**
 * Inspect Lucia & Jason money accounts matching engine/money.py exact rules.
 */
function vc_scan_money(array $inventories): array
{
    $MONEY_CAT = vc_joaat('currency_cash');
    $CASH_SLOT = vc_joaat('slotid_currency_cash_20000');
    $BANK_CHECKING = vc_joaat('bank_checking');
    $BANK_SAVINGS  = vc_joaat('bank_savings');
    $PROP_STORAGE  = vc_joaat('property_storage');

    $CHECKING_BOXES = [
        [0x26457C8E, 15000, 'standard'],
        [0x33894998, 85000, 'silver'],
        [0x00FC0216, 400000, 'gold'],
        [0xDB44180C, 1500000, 'black'],
    ];
    $SAVINGS_BOXES = [
        [0xCFEFDCF1, 5000],
        [0xB84A2DA6, 95000],
        [0xA61B8949, 400000],
        [0x6AB81283, 500000],
        [0x88E64EDF, 1000000],
    ];

    $names = [0 => 'Lucia', 1 => 'Jason'];
    $protagonists = [];
    $sharedChecking = ['value' => 0, 'max' => 0, 'tier' => 'standard', 'inv' => 0, 'boxes' => []];
    $sharedSavings  = ['value' => 0, 'max' => 0, 'inv' => 0, 'boxes' => []];

    foreach ($inventories as $n => $v) {
        $byGuid = [];
        foreach ($v['guids'] as $i => $g) {
            $byGuid[vc_guid_key($g)] = $i;
        }
        $parentOf = static function (int $row) use ($v, $byGuid): int {
            $pi = $v['parent_idx'][$row] ?? -1;
            if (!is_int($pi) || $pi < 0 || !isset($v['parent_guids'][$pi])) {
                return -1;
            }
            $gk = vc_guid_key($v['parent_guids'][$pi]);
            return $byGuid[$gk] ?? -1;
        };

        $cashVal = 0;
        $cashRows = [];
        $stashVal = 0;
        $stashRows = [];
        $checkingRows = [];
        $checkingMax = 0;
        $checkingTier = 'standard';
        $savingsRows = [];
        $savingsMax = 0;

        $rowCount = min($v['row_count'], count($v['items']), count($v['slots']));
        for ($r = 0; $r < $rowCount; $r++) {
            if (($v['items'][$r] ?? 0) !== $MONEY_CAT) {
                continue;
            }
            $slot = $v['slots'][$r] ?? 0;
            $pRow = $parentOf($r);
            $gpRow = $pRow >= 0 ? $parentOf($pRow) : -1;
            $pItem = $pRow >= 0 ? $v['items'][$pRow] : 0;
            $gpItem = $gpRow >= 0 ? $v['items'][$gpRow] : 0;

            if ($slot === $CASH_SLOT && $gpItem !== $PROP_STORAGE) {
                $cashVal += $v['qty'][$r];
                $cashRows[] = ['row' => $r, 'qty' => $v['qty'][$r], 'cap' => 20000];
                continue;
            }
            if ($gpItem === $PROP_STORAGE) {
                $stashVal += $v['qty'][$r];
                $stashRows[] = ['row' => $r, 'qty' => $v['qty'][$r], 'cap' => 20000];
                continue;
            }
            if ($gpItem === $BANK_CHECKING) {
                foreach ($CHECKING_BOXES as [$boxHash, $cap, $tier]) {
                    if ($pItem === $boxHash) {
                        $checkingRows[] = ['row' => $r, 'box' => $boxHash, 'qty' => $v['qty'][$r], 'cap' => $cap, 'tier' => $tier];
                        $checkingMax += $cap;
                        $checkingTier = $tier;
                        break;
                    }
                }
                continue;
            }
            if ($gpItem === $BANK_SAVINGS) {
                foreach ($SAVINGS_BOXES as [$boxHash, $cap]) {
                    if ($pItem === $boxHash) {
                        $savingsRows[] = ['row' => $r, 'box' => $boxHash, 'qty' => $v['qty'][$r], 'cap' => $cap];
                        $savingsMax += $cap;
                        break;
                    }
                }
            }
        }

        if (!empty($checkingRows) && ($sharedChecking['max'] === 0 || count($checkingRows) >= count($sharedChecking['boxes']))) {
            $sharedChecking = [
                'value' => array_sum(array_column($checkingRows, 'qty')),
                'max' => $checkingMax,
                'tier' => $checkingTier,
                'inv' => $n,
                'boxes' => $checkingRows,
            ];
        }
        if (!empty($savingsRows) && ($sharedSavings['max'] === 0 || count($savingsRows) >= count($sharedSavings['boxes']))) {
            $sharedSavings = [
                'value' => array_sum(array_column($savingsRows, 'qty')),
                'max' => $savingsMax,
                'inv' => $n,
                'boxes' => $savingsRows,
            ];
        }

        $protagonists[] = [
            'inv' => $n,
            'name' => $names[$n] ?? ('Character ' . ($n + 1)),
            'cash' => $cashVal,
            'cash_max' => max(20000, count($cashRows) * 20000),
            'cash_rows' => $cashRows,
            'stash' => $stashVal,
            'stash_max' => count($stashRows) * 20000,
            'stash_rows' => $stashRows,
            'item_count' => $rowCount,
        ];
    }

    return [
        'protagonists' => $protagonists,
        'checking' => $sharedChecking,
        'savings' => $sharedSavings,
    ];
}

/**
 * Scan vehicle records (section 0x7e56d644) and decode tag-7 license plates.
 */
function vc_scan_vehicles(string $vehText): array
{
    $root = json_decode($vehText, true);
    $recs = $root['$0x7a47cb05']['$0x7e56d644'][VC_K_RECORDS] ?? null;
    if (!is_array($recs)) {
        return [];
    }
    $out = [];
    foreach ($recs as $idx => $rec) {
        if (!is_array($rec) || ($rec[VC_K_REC_VER] ?? null) !== 1) {
            continue;
        }
        $bytesArr = $rec[VC_K_REC_BYTES]['$data'] ?? null;
        if (!is_array($bytesArr) || count($bytesArr) < 54) {
            continue;
        }
        $raw = '';
        foreach ($bytesArr as $b) {
            $raw .= chr(((int)$b) & 0xFF);
        }
        $crcExpected = vc_u32((int)($rec[VC_K_REC_CRC] ?? 0));
        $crcActual = vc_u32(crc32($raw));
        if ($crcActual !== $crcExpected) {
            continue;
        }
        $hdr = unpack('Vlen/Vz/Vten/Vone', substr($raw, 0, 16));
        if ($hdr['len'] !== strlen($raw) || $hdr['z'] !== 0 || $hdr['ten'] !== 10 || $hdr['one'] !== 1) {
            continue;
        }
        $modelHash = unpack('Vm', substr($raw, 20, 4))['m'];
        $wc = unpack('vwc', substr($raw, 38, 2))['wc'];
        $pos = 42 + 4 * $wc;
        $tlvs = [];
        $valid = false;
        while ($pos + 12 <= strlen($raw)) {
            $t = unpack('Vtag/Vn/Vflag', substr($raw, $pos, 12));
            if ($t['tag'] === 0xFFFFFFFF) {
                $valid = ($pos + 12 === strlen($raw) && $t['flag'] === 0);
                break;
            }
            if ($t['tag'] < 1 || $t['tag'] > 9 || $pos + 12 + $t['n'] > strlen($raw) - 12) {
                break;
            }
            $tlvs[] = ['tag' => $t['tag'], 'off' => $pos + 12, 'len' => $t['n'], 'flag' => $t['flag']];
            $pos += 12 + $t['n'];
        }
        if (!$valid) {
            continue;
        }
        $plateTlvs = array_values(array_filter($tlvs, static fn($x) => $x['tag'] === 7 && $x['len'] === 8 && $x['flag'] === 0));
        if (count($plateTlvs) !== 1) {
            continue;
        }
        $off = $plateTlvs[0]['off'];
        $plateRaw = substr($raw, $off, 8);
        $clean = rtrim(rtrim($plateRaw, "\0"), ' ');
        $isPlaceholder = ($clean === 'BOB  RU');
        $out[] = [
            'index' => $idx,
            'id' => vc_u32((int)($rec[VC_K_REC_ID] ?? 0)),
            'model_hash' => sprintf('0x%08x', $modelHash),
            'plate' => $isPlaceholder ? '' : $clean,
            'plate_state' => $isPlaceholder ? 'placeholder' : ($clean !== '' ? 'set' : 'none'),
            'form' => count($tlvs) === 1 ? 'garage' : 'street',
            'plate_offset' => $off,
            'byte_length' => strlen($raw),
        ];
    }
    return $out;
}

/**
 * Format a user-entered GTA VI plate into the exact 8-byte layout (matches engine/garage.py).
 */
function vc_format_plate_8(string $input): string
{
    $text = strtoupper(trim($input));
    if ($text === '' || !preg_match('/^[A-Z0-9 ]+$/', $text)) {
        throw new RuntimeException('Plate must use only letters A-Z, numbers 0-9, and an optional middle space.');
    }
    if (!preg_match('/^([A-Z0-9]+)(?: +([A-Z0-9]+))?$/', $text, $m)) {
        throw new RuntimeException('Plate may have at most two groups separated by a space.');
    }
    $left = $m[1];
    $right = $m[2] ?? null;
    if ($right === null) {
        if (strlen($left) > 8) {
            throw new RuntimeException('Plate cannot exceed 8 characters.');
        }
        if (strlen($left) > 6) {
            $b8 = str_pad($left, 8, ' ', STR_PAD_LEFT);
        } else {
            $l = substr($left, 0, max(0, strlen($left) - 3));
            $r = substr($left, -min(3, strlen($left)));
            if ($l === '') {
                $l = $r;
                $r = '';
            }
            $b8 = str_pad($l, 3, ' ', STR_PAD_RIGHT) . '  ' . str_pad($r, 3, ' ', STR_PAD_LEFT);
        }
    } else {
        if (strlen($left) > 3 || strlen($right) > 3) {
            throw new RuntimeException('Each half of a split plate can hold up to 3 characters.');
        }
        $b8 = str_pad($left, 3, ' ', STR_PAD_RIGHT) . '  ' . str_pad($right, 3, ' ', STR_PAD_LEFT);
    }
    if (rtrim($b8, " \0") === 'BOB  RU') {
        throw new RuntimeException('BOB RU is reserved as the game placeholder plate.');
    }
    return $b8;
}

/**
 * Extract highlights from stats section 0x0635cbd9.
 */
function vc_scan_stats_summary(string $statText): array
{
    $root = json_decode($statText, true)['$0x7a47cb05']['$0x0635cbd9'] ?? null;
    if (!is_array($root)) {
        return ['groups' => 0, 'total_rows' => 0, 'highlights' => []];
    }
    $groupKeys = [
        '$0x085ee24c' => 'int32',
        '$0x0d49085d' => 'float',
        '$0x77096582' => 'bool',
        '$0x21b27639' => 'bool',
        '$0x456ae73c' => 'u8',
        '$0xa17a2c2b' => 'int16',
        '$0x40ee3695' => 'u32',
        '$0x97232209' => 'int64',
        '$0x35e4daa8' => 'int64',
    ];
    $totalRows = 0;
    $groupsCount = 0;
    $groupStats = [];
    foreach ($groupKeys as $gk => $type) {
        if (isset($root[$gk]) && is_array($root[$gk])) {
            $vals = vc_arr($root[$gk]['$0x450ce2f0'] ?? []);
            $cnt = count($vals);
            $totalRows += $cnt;
            $groupsCount++;
            $groupStats[] = ['key' => $gk, 'type' => $type, 'rows' => $cnt];
        }
    }
    return [
        'groups' => $groupsCount,
        'total_rows' => $totalRows,
        'group_breakdown' => $groupStats,
    ];
}

/**
 * WAiNK Magazine Special Beards, Hairstyles & Makeup catalog (28 styles, matches engine/magstyles.py).
 */
function vc_magazine_styles_catalog(): array
{
    return [
        [
            'key' => 'jason_beards',
            'who' => 'jason',
            'kind' => 'beard',
            'label' => "Jason's Magazine Beards",
            'shop' => 'barber',
            'items' => [
                ['4f7220bc', 'Mutton Chops'],
                ['699ad875', 'Lumberjack'],
                ['7da27d1c', 'Square Goatee'],
                ['8bf319bd', 'Hipster Mustache'],
                ['9c1fba16', 'Van Dyke'],
                ['ca300f9a', 'Cowboy Horseshoe Mustache'],
            ],
        ],
        [
            'key' => 'jason_hair',
            'who' => 'jason',
            'kind' => 'style',
            'label' => "Jason's Magazine Hairstyles",
            'shop' => 'barber',
            'items' => [
                ['30d31103', 'Platinum Undercut Mullet'],
                ['317da28b', 'Rose Buzz Cut'],
                ['55ea8b7b', 'Red Braided Cornrows Top Knot'],
                ['5ff9f58b', 'Green & Red Shards Buzz Cut'],
                ['684bd597', 'Blonde-Brown Side Part Curtains'],
                ['6a8a0aab', 'Rainbow Leopard Buzz Cut'],
                ['8b49eecc', 'Light Blonde Wavy Spikes'],
            ],
        ],
        [
            'key' => 'lucia_hair',
            'who' => 'lucia',
            'kind' => 'style',
            'label' => "Lucia's Magazine Hairstyles",
            'shop' => 'salon',
            'items' => [
                ['254bc70b', 'High Bun & MyMy Clip'],
                ['27cb6724', 'Floral Bun & Wavy Framing'],
                ['61adddbe', 'Rose High Twin Buns'],
                ['69d7cbbd', 'Black Ear Web Buzz Cut'],
                ['acbf2958', 'Pixie Cut'],
                ['bd5de29f', 'Spiky Bun & Framing'],
                ['cdb118a2', 'Lilac-Brown 90s Beachy Waves'],
            ],
        ],
        [
            'key' => 'lucia_makeup',
            'who' => 'lucia',
            'kind' => 'makeup',
            'label' => "Lucia's Magazine Makeup",
            'shop' => 'salon',
            'items' => [
                ['034eba97', 'Orange-Purple Neon Cat Eye'],
                ['23a9fb35', 'Diamond Adorned Pink Cat Eye'],
                ['6b2b262a', 'Gothic Garnet'],
                ['6b9e2714', 'Pop Star'],
                ['7da64b20', 'Tiger Eyes'],
                ['a0e11195', 'Sunset Blush'],
                ['c45dd88e', 'Smoky Blue'],
                ['d7286217', '80s Pop Shimmer'],
            ],
        ],
    ];
}

function vc_mag_is_unlocked(?int $state): bool
{
    return $state !== null && (($state & 14) === 14);
}

/**
 * Scan unlock-list sections (6df5d2cf / 7f587594) for UnlockItemHashArray + UnlockItemPackedDataArray.
 */
function vc_scan_unlock_lists(array $jsav): array
{
    $found = [];
    $secMeta = [];
    foreach ($jsav['ents'] as $secIdx => $ent) {
        $txt = $jsav['secs'][$secIdx];
        $hasIds = str_contains($txt, VC_K_UNLOCK_IDS);
        $hasStates = str_contains($txt, VC_K_UNLOCK_STATES);
        if (!$hasIds && !$hasStates) {
            continue;
        }
        if (!$hasIds || !$hasStates) {
            throw new RuntimeException('Unlock list section has unexpected layout.');
        }
        $hashKey = sprintf('$0x%08x', vc_u32((int)$ent[0]));
        $doc = json_decode($txt, true);
        $payload = $doc['$0x7a47cb05'][$hashKey] ?? null;
        if (!is_array($payload)) {
            throw new RuntimeException('Unlock list payload missing.');
        }
        $ids = vc_arr($payload[VC_K_UNLOCK_IDS] ?? null);
        $states = vc_arr($payload[VC_K_UNLOCK_STATES] ?? null);
        if (count($ids) !== count($states)) {
            throw new RuntimeException('Unlock list ID and state array lengths differ.');
        }
        foreach ($ids as $pos => $rawId) {
            $u = vc_u32((int)$rawId);
            $st = (int)$states[$pos];
            if ($st < 0 || $st > 255) {
                throw new RuntimeException('Unlock list state out of byte range.');
            }
            if (isset($found[$u])) {
                throw new RuntimeException('Duplicate unlock item ID in save.');
            }
            $found[$u] = ['sec' => $secIdx, 'pos' => $pos, 'state' => $st];
        }
        $secMeta[$secIdx] = ['count' => count($states)];
    }
    return ['found' => $found, 'sections' => $secMeta];
}

/**
 * Read unlock state of all 28 WAiNK magazine beards, hairstyles & makeup.
 */
function vc_scan_magazine_styles(array $jsav): array
{
    $catalog = vc_magazine_styles_catalog();
    $found = [];
    $problem = null;
    try {
        $lists = vc_scan_unlock_lists($jsav);
        $found = $lists['found'];
    } catch (Throwable $e) {
        $problem = $e->getMessage();
    }

    $groupsOut = [];
    $totalItems = 0;
    $totalUnlocked = 0;
    $totalLocked = 0;
    foreach ($catalog as $g) {
        $itemsOut = [];
        $gUnlocked = 0;
        foreach ($g['items'] as [$hx, $name]) {
            $totalItems++;
            $u = (int)hexdec($hx);
            $rec = $found[$u] ?? null;
            $present = $rec !== null;
            $st = $present ? (int)$rec['state'] : null;
            $unl = vc_mag_is_unlocked($st);
            if ($unl) {
                $gUnlocked++;
                $totalUnlocked++;
            } elseif ($present) {
                $totalLocked++;
            }
            $itemsOut[] = [
                'id' => $hx,
                'name' => $name,
                'who' => $g['who'],
                'kind' => $g['kind'],
                'group' => $g['key'],
                'present' => $present,
                'state' => $st,
                'unlocked' => $unl,
            ];
        }
        $groupsOut[] = [
            'key' => $g['key'],
            'who' => $g['who'],
            'kind' => $g['kind'],
            'label' => $g['label'],
            'shop' => $g['shop'],
            'total' => count($itemsOut),
            'unlocked' => $gUnlocked,
            'items' => $itemsOut,
        ];
    }
    return [
        'total' => $totalItems,
        'unlocked' => $totalUnlocked,
        'locked' => $totalLocked,
        'groups' => $groupsOut,
        'problem' => $problem,
    ];
}

/**
 * Find the byte span [start, end) inside UnlockItemPackedDataArray's "$data":[...].
 */
function vc_unlock_states_span(string $secTxt): array
{
    $kPos = strpos($secTxt, '"' . VC_K_UNLOCK_STATES . '":');
    if ($kPos === false) {
        throw new RuntimeException('UnlockItemPackedDataArray not found.');
    }
    $dPos = strpos($secTxt, '"$data":', $kPos);
    if ($dPos === false) {
        throw new RuntimeException('Unlock states $data key not found.');
    }
    $open = strpos($secTxt, '[', $dPos);
    $close = $open !== false ? strpos($secTxt, ']', $open) : false;
    if ($open === false || $close === false) {
        throw new RuntimeException('Unlock states array bounds not found.');
    }
    return [$open + 1, $close];
}

/**
 * Unlock selected WAiNK magazine beards, hairstyles & makeup in place (state | 15).
 */
function vc_patch_magazine_styles(array &$jsav, mixed $choice): array
{
    $catalog = vc_magazine_styles_catalog();
    $byId = [];
    $byGroup = [];
    foreach ($catalog as $g) {
        $byGroup[$g['key']] = $g;
        foreach ($g['items'] as [$hx, $name]) {
            $byId[$hx] = ['id' => $hx, 'int' => (int)hexdec($hx), 'name' => $name, 'group' => $g['key'], 'label' => $g['label']];
        }
    }

    $want = [];
    $addId = static function (string $hx) use (&$want, $byId): void {
        $hx = strtolower($hx);
        if (isset($byId[$hx])) {
            $want[$byId[$hx]['int']] = $byId[$hx];
        }
    };

    if ($choice === true) {
        foreach ($byId as $hx => $_) {
            $addId($hx);
        }
    } elseif (is_array($choice)) {
        if (!empty($choice['all'])) {
            foreach ($byId as $hx => $_) {
                $addId($hx);
            }
        }
        if (!empty($choice['who'])) {
            $whos = is_array($choice['who']) ? $choice['who'] : [$choice['who']];
            foreach ($catalog as $g) {
                if (in_array($g['who'], $whos, true)) {
                    foreach ($g['items'] as [$hx, $_]) {
                        $addId($hx);
                    }
                }
            }
        }
        if (!empty($choice['groups']) && is_array($choice['groups'])) {
            foreach ($choice['groups'] as $gk) {
                if (is_string($gk) && isset($byGroup[$gk])) {
                    foreach ($byGroup[$gk]['items'] as [$hx, $_]) {
                        $addId($hx);
                    }
                }
            }
        }
        if (!empty($choice['ids']) && is_array($choice['ids'])) {
            foreach ($choice['ids'] as $rawHx) {
                if (is_string($rawHx) && preg_match('/^(?:0x)?([0-9a-fA-F]{8})$/', trim($rawHx), $m)) {
                    $addId($m[1]);
                }
            }
        }
    }

    if (empty($want)) {
        return [];
    }

    $lists = vc_scan_unlock_lists($jsav);
    $found = $lists['found'];
    $perSec = [];
    $perGroup = [];
    $expectedAfter = [];

    foreach ($want as $u => $info) {
        if (!isset($found[$u])) {
            continue;
        }
        $rec = $found[$u];
        $old = (int)$rec['state'];
        if (vc_mag_is_unlocked($old)) {
            continue;
        }
        $new = $old | 15;
        if ($new === $old) {
            continue;
        }
        $perSec[$rec['sec']][] = ['pos' => (int)$rec['pos'], 'old' => $old, 'new' => $new];
        $perGroup[$info['group']][] = $info['name'];
        $expectedAfter[$u] = $new;
    }

    if (empty($perSec)) {
        return [];
    }

    foreach ($perSec as $secIdx => $edits) {
        $txt = $jsav['secs'][$secIdx];
        [$spanStart, $spanEnd] = vc_unlock_states_span($txt);
        $slice = substr($txt, $spanStart, $spanEnd - $spanStart);
        $toks = explode(',', $slice);
        if (count($toks) !== (int)$lists['sections'][$secIdx]['count']) {
            throw new RuntimeException('Unlock state token count verification failed.');
        }
        foreach ($edits as $ed) {
            $pos = $ed['pos'];
            if (!isset($toks[$pos]) || trim($toks[$pos]) !== (string)$ed['old']) {
                throw new RuntimeException('Unlock state verification mismatch at index ' . $pos . '.');
            }
            // Preserve any leading/trailing whitespace around token if present
            $toks[$pos] = preg_replace('/\b' . preg_quote((string)$ed['old'], '/') . '\b/', (string)$ed['new'], $toks[$pos], 1);
        }
        $newTxt = substr($txt, 0, $spanStart) . implode(',', $toks) . substr($txt, $spanEnd);
        json_decode($newTxt, false, 512, JSON_THROW_ON_ERROR);
        $jsav['secs'][$secIdx] = $newTxt;
    }

    // Re-read unlock lists to verify every requested state took effect cleanly
    $check = vc_scan_unlock_lists($jsav)['found'];
    foreach ($expectedAfter as $u => $exp) {
        if (!isset($check[$u]) || (int)$check[$u]['state'] !== $exp) {
            throw new RuntimeException('Post-patch magazine style verification failed.');
        }
    }

    $applied = [];
    foreach ($catalog as $g) {
        $names = $perGroup[$g['key']] ?? [];
        if (!empty($names)) {
            $applied[] = $g['label'] . ' unlocked (' . count($names) . ')';
        }
    }
    return $applied;
}

/**
 * Full JSAV save analysis returned to editor.php UI.
 */
function vc_analyze_jsav(string $raw, string $filename): array
{
    $jsav = vc_jsav_load($raw);
    $sections = [];
    foreach ($jsav['ents'] as $i => $e) {
        $hash = vc_u32((int)$e[0]);
        $sections[] = [
            'index' => $i,
            'hash' => sprintf('0x%08x', $hash),
            'name' => vc_section_name($hash),
            'offset' => (int)$e[3],
            'size' => (int)$e[4],
            'size_human' => vc_format_bytes((int)$e[4]),
        ];
    }

    $invIdx = vc_jsav_find_section($jsav['ents'], VC_SEC_INV);
    $statIdx = vc_jsav_find_section($jsav['ents'], VC_SEC_STAT);
    $vehIdx = vc_jsav_find_section($jsav['ents'], VC_SEC_VEH);

    $money = ['protagonists' => [], 'checking' => ['value' => 0, 'max' => 0, 'tier' => 'standard', 'boxes' => []], 'savings' => ['value' => 0, 'max' => 0, 'boxes' => []]];
    if ($invIdx >= 0) {
        $invs = vc_read_inventories($jsav['secs'][$invIdx]);
        $money = vc_scan_money($invs);
    }
    $vehicles = $vehIdx >= 0 ? vc_scan_vehicles($jsav['secs'][$vehIdx]) : [];
    $stats = $statIdx >= 0 ? vc_scan_stats_summary($jsav['secs'][$statIdx]) : ['groups' => 0, 'total_rows' => 0, 'group_breakdown' => []];
    $magStyles = vc_scan_magazine_styles($jsav);

    return [
        'format' => 'jsav',
        'filename' => $filename,
        'size' => strlen($raw),
        'size_human' => vc_format_bytes(strlen($raw)),
        'section_count' => count($sections),
        'sections' => $sections,
        'money' => $money,
        'vehicles' => $vehicles,
        'stats' => $stats,
        'magazine_styles' => $magStyles,
        'editable_directly' => true,
        'autosave_warning' => strlen($raw) > 2050000,
    ];
}

/**
 * In-place integer array element replacement inside raw JSON bytes (preserves Rockstar formatting).
 */
function vc_replace_array_elem(string $txt, int $spanStart, int $spanEnd, int $idx, int $oldVal, int $newVal): string
{
    $slice = substr($txt, $spanStart, $spanEnd - $spanStart);
    $items = explode(',', $slice);
    if (!isset($items[$idx]) || trim($items[$idx]) !== (string)$oldVal) {
        throw new RuntimeException('Save verification failed: expected value ' . $oldVal . ' at index ' . $idx . '.');
    }
    $items[$idx] = (string)$newVal;
    return substr($txt, 0, $spanStart) . implode(',', $items) . substr($txt, $spanEnd);
}

/**
 * Find the Quantity array bracket span [start, end) of the nth inventory main list.
 */
function vc_qty_span(string $invTxt, int $nth): array
{
    $p = strpos($invTxt, '"$0x789bdd41":');
    if ($p === false) {
        throw new RuntimeException('Inventory list root not found.');
    }
    for ($k = 0; $k <= $nth; $k++) {
        $p = strpos($invTxt, '"' . VC_K_MAIN . '":', $p + 1);
        if ($p === false) {
            throw new RuntimeException('Protagonist inventory #' . $nth . ' not found.');
        }
    }
    $qKey = strpos($invTxt, '"' . VC_K_QTY . '":', $p);
    if ($qKey === false) {
        throw new RuntimeException('Quantity column not found.');
    }
    $end = strpos($invTxt, ']', $qKey);
    if ($end === false) {
        throw new RuntimeException('Quantity array end not found.');
    }
    $open = strrpos(substr($invTxt, 0, $end), '[');
    if ($open === false) {
        throw new RuntimeException('Quantity array start not found.');
    }
    return [$open + 1, $end];
}

/**
 * Update money mirror rows in stats section ($0x97232209 int64 group) in place.
 */
function vc_patch_money_stats(string $statTxt, array $cashByInv, ?int $checkingTotal, ?int $savingsTotal): string
{
    $root = json_decode($statTxt, true)['$0x7a47cb05']['$0x0635cbd9'] ?? null;
    if (!is_array($root) || empty($root['$0x97232209'])) {
        return $statTxt;
    }
    $grp = $root['$0x97232209'];
    $bases = vc_arr($grp['$0x92f37a48'] ?? []);
    $owners = vc_arr($grp['$0x46be9d78'] ?? []);
    $vals = vc_arr($grp['$0x450ce2f0'] ?? []);
    $baseTable = array_map(static fn($h) => vc_u32((int)$h), vc_arr($root['$0x50983a95'] ?? []));

    $findBase = static function (string $name, int $fallback) use ($baseTable): int {
        $h = vc_joaat($name);
        $pos = array_search($h, $baseTable, true);
        return $pos !== false ? (int)$pos : $fallback;
    };

    $bCash = $findBase('moneyownednowpocket', 265);
    $bBank = $findBase('moneyownednowbank', 262);
    $bComb = $findBase('moneyownednow', 274);
    $bSav  = $findBase('moneyownednowsavings', 275);

    $p = strpos($statTxt, '"$0x97232209":');
    if ($p === false) {
        return $statTxt;
    }
    $vp = strpos($statTxt, '"$0x450ce2f0":', $p);
    if ($vp === false) {
        return $statTxt;
    }
    $s = strpos($statTxt, '[', $vp);
    $e = $s !== false ? strpos($statTxt, ']', $s) : false;
    if ($s === false || $e === false) {
        return $statTxt;
    }
    $spanStart = $s + 1;
    $spanEnd = $e;

    $items = explode(',', substr($statTxt, $spanStart, $spanEnd - $spanStart));
    if (count($items) !== count($vals)) {
        return $statTxt;
    }

    foreach ($vals as $idx => $oldVal) {
        $base = $bases[$idx] ?? -1;
        $owner = $owners[$idx] ?? -1; // 1 = Lucia (inv 0), 2 = Jason (inv 1)
        if ($owner !== 1 && $owner !== 2) {
            continue;
        }
        $invIdx = $owner - 1;
        $newVal = null;
        if ($base === $bCash && isset($cashByInv[$invIdx])) {
            $newVal = $cashByInv[$invIdx];
        } elseif ($base === $bBank && $checkingTotal !== null) {
            $newVal = $checkingTotal;
        } elseif ($base === $bSav && $savingsTotal !== null) {
            $newVal = $savingsTotal;
        } elseif ($base === $bComb && ($checkingTotal !== null || isset($cashByInv[$invIdx]))) {
            $bankNow = $checkingTotal ?? (int)$oldVal;
            $cashNow = $cashByInv[$invIdx] ?? 0;
            $newVal = $bankNow + $cashNow;
        }
        if ($newVal !== null && trim($items[$idx]) === (string)(int)$oldVal) {
            $items[$idx] = (string)$newVal;
        }
    }

    return substr($statTxt, 0, $spanStart) . implode(',', $items) . substr($statTxt, $spanEnd);
}

/**
 * Update the last entry of a BuckMe checking/savings ledger in place.
 */
function vc_patch_ledger_last(string $ledgerTxt, string $listKey, int $newBalance): string
{
    $root = json_decode($ledgerTxt, true)['$0x24d043f2']['$0x6296c122']['$0x45a134ec'] ?? null;
    if (!is_array($root) || empty($root[$listKey]) || !is_array($root[$listKey])) {
        return $ledgerTxt;
    }
    $entries = $root[$listKey];
    $last = null;
    for ($i = count($entries) - 1; $i >= 0; $i--) {
        if (isset($entries[$i][VC_K_ENTRY], $entries[$i][VC_K_DELTA], $entries[$i][VC_K_BALANCE]) && (int)$entries[$i][VC_K_BALANCE] >= 0) {
            $last = $entries[$i];
            break;
        }
    }
    if ($last === null) {
        return $ledgerTxt;
    }
    $entryId = (int)$last[VC_K_ENTRY];
    $oldDelta = (int)$last[VC_K_DELTA];
    $oldBal = (int)$last[VC_K_BALANCE];
    $newDelta = $oldDelta + ($newBalance - $oldBal);

    $s = strpos($ledgerTxt, '"' . $listKey . '":[');
    if ($s === false) {
        return $ledgerTxt;
    }
    $e = strpos($ledgerTxt, ']', $s);
    if ($e === false) {
        return $ledgerTxt;
    }
    $sub = substr($ledgerTxt, $s, $e - $s);
    $needle = '"' . VC_K_ENTRY . '":' . $entryId . ',';
    $k = strrpos($sub, $needle);
    if ($k === false) {
        return $ledgerTxt;
    }
    $oldTail = '"' . VC_K_DELTA . '":' . $oldDelta . ',"' . VC_K_BALANCE . '":' . $oldBal . '}';
    $pos = strpos($sub, $oldTail, $k);
    if ($pos === false) {
        return $ledgerTxt;
    }
    $newTail = '"' . VC_K_DELTA . '":' . $newDelta . ',"' . VC_K_BALANCE . '":' . $newBalance . '}';
    $absPos = $s + $pos;
    return substr($ledgerTxt, 0, $absPos) . $newTail . substr($ledgerTxt, $absPos + strlen($oldTail));
}

/**
 * Patch vehicle record plate (tag-7 8 bytes + CRC-32) in place inside section 0x7e56d644.
 */
function vc_patch_vehicle_plates(string $vehTxt, array $plateEdits): string
{
    if (empty($plateEdits)) {
        return $vehTxt;
    }
    $root = json_decode($vehTxt, true);
    $recs = $root['$0x7a47cb05']['$0x7e56d644'][VC_K_RECORDS] ?? null;
    if (!is_array($recs)) {
        return $vehTxt;
    }

    $scanned = vc_scan_vehicles($vehTxt);
    $byIdx = [];
    foreach ($scanned as $v) {
        $byIdx[$v['index']] = $v;
    }

    foreach ($plateEdits as $idxStr => $plateText) {
        $idx = (int)$idxStr;
        if (!isset($byIdx[$idx], $recs[$idx])) {
            continue;
        }
        $vInfo = $byIdx[$idx];
        $rec = $recs[$idx];
        $newB8 = vc_format_plate_8((string)$plateText);
        $oldArr = $rec[VC_K_REC_BYTES]['$data'];
        $newArr = $oldArr;
        $off = (int)$vInfo['plate_offset'];
        for ($j = 0; $j < 8; $j++) {
            $newArr[$off + $j] = ord($newB8[$j]);
        }
        $rawNew = '';
        foreach ($newArr as $b) {
            $rawNew .= chr(((int)$b) & 0xFF);
        }
        $oldCrcRaw = (int)$rec[VC_K_REC_CRC];
        $newCrcU32 = vc_u32(crc32($rawNew));
        $newCrcOut = ($oldCrcRaw < 0 || ($newCrcU32 & 0x80000000)) ? vc_s32($newCrcU32) : $newCrcU32;
        if ($oldCrcRaw >= 0 && $oldCrcRaw > 0x7FFFFFFF) {
            $newCrcOut = $newCrcU32;
        }

        $oldBytesStr = '"$data":[' . implode(',', $oldArr) . ']';
        $newBytesStr = '"$data":[' . implode(',', $newArr) . ']';
        $idNeedle = '"' . VC_K_REC_ID . '":' . (int)$rec[VC_K_REC_ID];
        $recPos = strpos($vehTxt, $idNeedle);
        if ($recPos === false) {
            continue;
        }
        $bPos = strpos($vehTxt, $oldBytesStr, $recPos);
        if ($bPos === false) {
            continue;
        }
        $vehTxt = substr($vehTxt, 0, $bPos) . $newBytesStr . substr($vehTxt, $bPos + strlen($oldBytesStr));

        $oldCrcStr = '"' . VC_K_REC_CRC . '":' . $oldCrcRaw;
        $newCrcStr = '"' . VC_K_REC_CRC . '":' . $newCrcOut;
        $cPos = strpos($vehTxt, $oldCrcStr, max(0, $recPos - 64));
        if ($cPos !== false && $cPos < $bPos + 64) {
            $vehTxt = substr($vehTxt, 0, $cPos) . $newCrcStr . substr($vehTxt, $cPos + strlen($oldCrcStr));
        }
    }

    return $vehTxt;
}

/**
 * Apply user edits safely in place to a decrypted JSAV save and return rebuilt bytes.
 */
function vc_patch_jsav(string $raw, array $edits): array
{
    $jsav = vc_jsav_load($raw);
    $applied = [];

    $invIdx    = vc_jsav_find_section($jsav['ents'], VC_SEC_INV);
    $statIdx   = vc_jsav_find_section($jsav['ents'], VC_SEC_STAT);
    $ledgerIdx = vc_jsav_find_section($jsav['ents'], VC_SEC_LEDGER);
    $vehIdx    = vc_jsav_find_section($jsav['ents'], VC_SEC_VEH);

    if ($invIdx >= 0) {
        $invTxt = $jsav['secs'][$invIdx];
        $invs = vc_read_inventories($invTxt);
        $money = vc_scan_money($invs);

        $cashByInv = [];
        foreach ($money['protagonists'] as $p) {
            $cashByInv[$p['inv']] = $p['cash'];
        }
        $checkingNew = null;
        $savingsNew = null;

        // 1. Protagonist cash edits
        if (!empty($edits['cash']) && is_array($edits['cash'])) {
            foreach ($money['protagonists'] as $p) {
                $k = (string)$p['inv'];
                if (!array_key_exists($k, $edits['cash']) || empty($p['cash_rows'])) {
                    continue;
                }
                $target = max(0, min($p['cash_max'], (int)$edits['cash'][$k]));
                if ($target === $p['cash']) {
                    continue;
                }
                $rem = $target;
                [$spanStart, $spanEnd] = vc_qty_span($invTxt, $p['inv']);
                $sliceItems = explode(',', substr($invTxt, $spanStart, $spanEnd - $spanStart));
                foreach ($p['cash_rows'] as $rowInfo) {
                    $take = min($rowInfo['cap'], $rem);
                    $rem -= $take;
                    $rIdx = $rowInfo['row'];
                    if (trim($sliceItems[$rIdx] ?? '') !== (string)$rowInfo['qty']) {
                        throw new RuntimeException('Cash verification mismatch.');
                    }
                    $sliceItems[$rIdx] = (string)$take;
                }
                $invTxt = substr($invTxt, 0, $spanStart) . implode(',', $sliceItems) . substr($invTxt, $spanEnd);
                $cashByInv[$p['inv']] = $target;
                $applied[] = $p['name'] . ' cash -> $' . number_format($target);
            }
        }

        // 2. BuckMe Checking edit (fills own boxes in order)
        if (array_key_exists('checking', $edits) && $edits['checking'] !== null && !empty($money['checking']['boxes'])) {
            $chk = $money['checking'];
            $target = max(0, min($chk['max'], (int)$edits['checking']));
            if ($target !== $chk['value']) {
                $rem = $target;
                [$spanStart, $spanEnd] = vc_qty_span($invTxt, $chk['inv']);
                $sliceItems = explode(',', substr($invTxt, $spanStart, $spanEnd - $spanStart));
                foreach ($chk['boxes'] as $box) {
                    $take = min($box['cap'], $rem);
                    $rem -= $take;
                    $rIdx = $box['row'];
                    if (trim($sliceItems[$rIdx] ?? '') !== (string)$box['qty']) {
                        throw new RuntimeException('Checking balance verification mismatch.');
                    }
                    $sliceItems[$rIdx] = (string)$take;
                }
                $invTxt = substr($invTxt, 0, $spanStart) . implode(',', $sliceItems) . substr($invTxt, $spanEnd);
                $checkingNew = $target;
                $applied[] = 'BuckMe Checking -> $' . number_format($target);
            }
        }

        // 3. Family Savings edit
        if (array_key_exists('savings', $edits) && $edits['savings'] !== null && !empty($money['savings']['boxes'])) {
            $sav = $money['savings'];
            $target = max(0, min($sav['max'], (int)$edits['savings']));
            if ($target !== $sav['value']) {
                $rem = $target;
                [$spanStart, $spanEnd] = vc_qty_span($invTxt, $sav['inv']);
                $sliceItems = explode(',', substr($invTxt, $spanStart, $spanEnd - $spanStart));
                foreach ($sav['boxes'] as $box) {
                    $take = min($box['cap'], $rem);
                    $rem -= $take;
                    $rIdx = $box['row'];
                    if (trim($sliceItems[$rIdx] ?? '') !== (string)$box['qty']) {
                        throw new RuntimeException('Family Savings verification mismatch.');
                    }
                    $sliceItems[$rIdx] = (string)$take;
                }
                $invTxt = substr($invTxt, 0, $spanStart) . implode(',', $sliceItems) . substr($invTxt, $spanEnd);
                $savingsNew = $target;
                $applied[] = 'Family Savings -> $' . number_format($target);
            }
        }

        $jsav['secs'][$invIdx] = $invTxt;

        // Sync stats mirrors + ledgers
        if ($statIdx >= 0 && ($checkingNew !== null || $savingsNew !== null || !empty($applied))) {
            $jsav['secs'][$statIdx] = vc_patch_money_stats(
                $jsav['secs'][$statIdx],
                $cashByInv,
                $checkingNew ?? $money['checking']['value'],
                $savingsNew ?? $money['savings']['value']
            );
        }
        if ($ledgerIdx >= 0) {
            if ($checkingNew !== null) {
                $jsav['secs'][$ledgerIdx] = vc_patch_ledger_last($jsav['secs'][$ledgerIdx], VC_LEDGER_CHECKING, $checkingNew);
            }
            if ($savingsNew !== null) {
                $jsav['secs'][$ledgerIdx] = vc_patch_ledger_last($jsav['secs'][$ledgerIdx], VC_LEDGER_SAVINGS, $savingsNew);
            }
        }
    }

    // 4. Custom license plate edits
    if ($vehIdx >= 0 && !empty($edits['plates']) && is_array($edits['plates'])) {
        $jsav['secs'][$vehIdx] = vc_patch_vehicle_plates($jsav['secs'][$vehIdx], $edits['plates']);
        foreach ($edits['plates'] as $idx => $pTxt) {
            $applied[] = 'Vehicle #' . ((int)$idx + 1) . ' plate -> ' . strtoupper(trim((string)$pTxt));
        }
    }

    // 5. WAiNK Magazine Special Beards, Hairstyles & Makeup unlocks
    if (!empty($edits['magazineStyles'])) {
        $magApplied = vc_patch_magazine_styles($jsav, $edits['magazineStyles']);
        foreach ($magApplied as $line) {
            $applied[] = $line;
        }
    }

    $rebuilt = vc_jsav_rebuild($jsav);
    return ['bytes' => $rebuilt, 'applied' => $applied];
}

/**
 * Build a structurally authentic sample GTA VI JSAV save so visitors can test-drive editor.php live.
 */
function vc_build_demo_jsav(): string
{
    $hCash = vc_joaat('currency_cash');
    $hWallet = vc_joaat('wallet');
    $hCashSlot = vc_joaat('slotid_currency_cash_20000');
    $hChecking = vc_joaat('bank_checking');
    $hSavings = vc_joaat('bank_savings');
    $hBoxSlot = vc_joaat('slotid_currency_cash_container');
    $hBankSlot = vc_joaat('slotid_banks');

    $invSection = json_encode([
        '$0x7a47cb05' => [
            '$0xd3f59a5e' => [
                '$0x789bdd41' => [
                    // Lucia (inv 0)
                    [
                        VC_K_PARENTS => ['G-ROOT-L', 'G-WALL-L', 'G-WBOX-L', 'G-CHK-L', 'G-CB1', 'G-CB2', 'G-CB3', 'G-CB4', 'G-SAV-L', 'G-SB1', 'G-SB2'],
                        VC_K_MAIN => [
                            VC_K_GUID   => ['G-WALL-L', 'G-WBOX-L', 'G-WCASH-L', 'G-CHK-L', 'G-CB1', 'G-CB1-M', 'G-CB2', 'G-CB2-M', 'G-CB3', 'G-CB3-M', 'G-CB4', 'G-CB4-M', 'G-SAV-L', 'G-SB1', 'G-SB1-M', 'G-SB2', 'G-SB2-M'],
                            VC_K_PARENT => [0, 1, 2, 0, 3, 4, 3, 5, 3, 6, 3, 7, 0, 8, 9, 8, 10],
                            VC_K_ITEM   => [$hWallet, 0x11111111, $hCash, $hChecking, 0x26457C8E, $hCash, 0x33894998, $hCash, 0x00FC0216, $hCash, 0xDB44180C, $hCash, $hSavings, 0xCFEFDCF1, $hCash, 0xB84A2DA6, $hCash],
                            VC_K_SLOT   => [0, $hBoxSlot, $hCashSlot, $hBankSlot, $hBoxSlot, 0x006854CF, $hBoxSlot, 0x81CC2559, $hBoxSlot, 0x9E5F7B71, $hBoxSlot, 0x33AFF5CF, $hBankSlot, $hBoxSlot, vc_joaat('slotid_currency_cash_5000'), $hBoxSlot, vc_joaat('slotid_currency_cash_95000')],
                            VC_K_QTY    => [1, 1, 8450, 1, 1, 15000, 1, 85000, 1, 240000, 1, 0, 1, 1, 5000, 1, 42500],
                            VC_K_FLAG   => array_fill(0, 17, 1),
                        ],
                    ],
                    // Jason (inv 1)
                    [
                        VC_K_PARENTS => ['G-ROOT-J', 'G-WALL-J', 'G-WBOX-J'],
                        VC_K_MAIN => [
                            VC_K_GUID   => ['G-WALL-J', 'G-WBOX-J', 'G-WCASH-J'],
                            VC_K_PARENT => [0, 1, 2],
                            VC_K_ITEM   => [$hWallet, 0x11111112, $hCash],
                            VC_K_SLOT   => [0, $hBoxSlot, $hCashSlot],
                            VC_K_QTY    => [1, 1, 5200],
                            VC_K_FLAG   => [1, 1, 1],
                        ],
                    ],
                ],
            ],
        ],
    ], JSON_UNESCAPED_SLASHES);

    $statSection = json_encode([
        '$0x7a47cb05' => [
            '$0x0635cbd9' => [
                '$0x50983a95' => [
                    '$data' => [
                        vc_joaat('moneyownednowpocket'),
                        vc_joaat('moneyownednowbank'),
                        vc_joaat('moneyownednow'),
                        vc_joaat('moneyownednowsavings'),
                    ],
                ],
                '$0x97232209' => [
                    '$0x92f37a48' => ['$data' => [0, 1, 2, 3, 0, 1, 2, 3]],
                    '$0x4d20ff5b' => ['$data' => [0, 0, 0, 0, 0, 0, 0, 0]],
                    '$0x46be9d78' => ['$data' => [1, 1, 1, 1, 2, 2, 2, 2]],
                    '$0x450ce2f0' => ['$data' => [8450, 340000, 348450, 47500, 5200, 340000, 345200, 47500]],
                ],
            ],
        ],
    ], JSON_UNESCAPED_SLASHES);

    $ledgerSection = json_encode([
        '$0x24d043f2' => [
            '$0x6296c122' => [
                '$0x45a134ec' => [
                    VC_LEDGER_CHECKING => [
                        [VC_K_ENTRY => 12, VC_K_DELTA => 40000, VC_K_BALANCE => 340000],
                    ],
                    VC_LEDGER_SAVINGS => [
                        [VC_K_ENTRY => 4, VC_K_DELTA => 12500, VC_K_BALANCE => 47500],
                    ],
                ],
            ],
        ],
    ], JSON_UNESCAPED_SLASHES);

    $makeVehRec = static function (int $id, int $modelHash, string $plate8): array {
        // Header (26) + tag-1 TLV (16, 0 words) + tag-7 plate TLV (20) + end TLV (12) = 74 bytes
        $totalLen = 74;
        $raw = pack('VVVV', $totalLen, 0, 10, 1)
            . pack('V', 0)
            . pack('V', $modelHash)
            . pack('v', 0)
            . pack('VVVV', 1, 4, 0, 0)
            . pack('VVV', 7, 8, 0) . substr(str_pad($plate8, 8, ' '), 0, 8)
            . pack('VVV', 0xFFFFFFFF, 0, 0);
        $bytes = array_values(unpack('C*', $raw));
        return [
            VC_K_REC_ID => $id,
            VC_K_REC_VER => 1,
            VC_K_REC_CRC => vc_u32(crc32($raw)),
            VC_K_REC_BYTES => ['$content' => 'char_array', '$data' => $bytes],
        ];
    };

    $vehSection = json_encode([
        '$0x7a47cb05' => [
            '$0x7e56d644' => [
                VC_K_RECORDS => [
                    $makeVehRec(1001, 0x39747E73, 'VIC  E06'),
                    $makeVehRec(1002, 0x5C84B2A1, 'LEO  NDA'),
                    $makeVehRec(1003, 0x8F12D409, 'OCN  DRV'),
                ],
            ],
        ],
    ], JSON_UNESCAPED_SLASHES);

    // Include WAiNK Magazine styles in authentic unlock list sections (0x6df5d2cf & 0x7f587594)
    $unlockIdsA = [];
    $unlockStatesA = [];
    $unlockIdsB = [];
    $unlockStatesB = [];
    $demoPreUnlocked = ['4f7220bc' => 15, '254bc70b' => 15, '034eba97' => 15];
    $magIdx = 0;
    foreach (vc_magazine_styles_catalog() as $g) {
        foreach ($g['items'] as [$hx, $_]) {
            $s32 = vc_s32((int)hexdec($hx));
            $st = $demoPreUnlocked[$hx] ?? 2;
            if (($magIdx % 2) === 0) {
                $unlockIdsA[] = $s32;
                $unlockStatesA[] = $st;
            } else {
                $unlockIdsB[] = $s32;
                $unlockStatesB[] = $st;
            }
            $magIdx++;
        }
    }
    $unlockSecA = json_encode([
        '$0x7a47cb05' => [
            '$0x6df5d2cf' => [
                '$0x56585b94' => 0,
                VC_K_UNLOCK_IDS => ['$content' => 'int_array', '$data' => $unlockIdsA],
                VC_K_UNLOCK_STATES => ['$content' => 'char_array', '$data' => $unlockStatesA],
            ],
        ],
    ], JSON_UNESCAPED_SLASHES);
    $unlockSecB = json_encode([
        '$0x7a47cb05' => [
            '$0x7f587594' => [
                '$0x56585b94' => 1,
                VC_K_UNLOCK_IDS => ['$content' => 'int_array', '$data' => $unlockIdsB],
                VC_K_UNLOCK_STATES => ['$content' => 'char_array', '$data' => $unlockStatesB],
            ],
        ],
    ], JSON_UNESCAPED_SLASHES);

    $secs = [
        [VC_SEC_INV, $invSection],
        [VC_SEC_STAT, $statSection],
        [VC_SEC_LEDGER, $ledgerSection],
        [VC_SEC_VEH, $vehSection],
        [VC_SEC_UNLOCK_A, $unlockSecA],
        [VC_SEC_UNLOCK_B, $unlockSecB],
    ];

    $n = count($secs);
    $dirSize = 16 + 20 * $n;
    $head = 'JSAV' . pack('VVV', 1, $n, 0) . str_repeat("\0", 20 * $n);
    $ents = [];
    $secBodies = [];
    $gaps = [];
    $offset = strlen($head);
    foreach ($secs as $i => [$h, $body]) {
        $ents[] = [$h, 0, 0, $offset, strlen($body)];
        $secBodies[] = $body;
        $offset += strlen($body);
        if ($i < $n - 1) {
            $gaps[] = "\0";
            $offset += 1;
        }
    }
    return vc_jsav_rebuild([
        'ents' => $ents,
        'secs' => $secBodies,
        'gaps' => $gaps,
        'head' => $head,
        'tail' => "\0\0\0\0",
        'min_len' => 0,
    ]);
}

/**
 * Temporary save storage (auto-pruned after 15 min, stored in HTTP-denied cache/tmp_saves).
 */
function vc_tmp_save_dir(): string
{
    $dir = VC_CACHE_DIR . DIRECTORY_SEPARATOR . 'tmp_saves';
    if (!is_dir($dir)) {
        @mkdir($dir, 0755, true);
    }
    // Prune expired temp files on every access
    $now = time();
    foreach (@glob($dir . DIRECTORY_SEPARATOR . '*') ?: [] as $f) {
        if (is_file($f) && ($now - @filemtime($f)) > VC_TMP_TTL_SECONDS) {
            @unlink($f);
        }
    }
    return $dir;
}

function vc_store_temp_save(string $bytes, string $filename): string
{
    $token = bin2hex(random_bytes(16));
    $dir = vc_tmp_save_dir();
    @file_put_contents($dir . DIRECTORY_SEPARATOR . $token . '.bin', $bytes, LOCK_EX);
    @file_put_contents($dir . DIRECTORY_SEPARATOR . $token . '.meta', json_encode(['filename' => $filename, 'created' => time()]), LOCK_EX);
    return $token;
}

function vc_load_temp_save(string $token): array
{
    if (!preg_match('/^[a-f0-9]{32}$/', $token)) {
        throw new RuntimeException('Invalid save session token.');
    }
    $dir = vc_tmp_save_dir();
    $bin = $dir . DIRECTORY_SEPARATOR . $token . '.bin';
    $meta = $dir . DIRECTORY_SEPARATOR . $token . '.meta';
    if (!is_file($bin) || !is_file($meta)) {
        throw new RuntimeException('Save session expired or was wiped. Please upload your save again.');
    }
    $bytes = @file_get_contents($bin);
    $m = json_decode((string)@file_get_contents($meta), true) ?: [];
    if (!is_string($bytes)) {
        throw new RuntimeException('Could not read temporary save buffer.');
    }
    return ['bytes' => $bytes, 'filename' => (string)($m['filename'] ?? 'save.jsav')];
}

function vc_wipe_temp_save(string $token): void
{
    if (!preg_match('/^[a-f0-9]{32}$/', $token)) {
        return;
    }
    $dir = vc_tmp_save_dir();
    @unlink($dir . DIRECTORY_SEPARATOR . $token . '.bin');
    @unlink($dir . DIRECTORY_SEPARATOR . $token . '.meta');
}
