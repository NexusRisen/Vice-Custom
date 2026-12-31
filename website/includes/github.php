<?php
declare(strict_types=1);

require_once __DIR__ . '/config.php';

/**
 * Live GitHub Releases & Repo Metadata Integration for NexusRisen/Vice-Custom.
 * Cached atomically on disk with stale fallback so pages always render instantly.
 */
function vc_normalize_github_release(array $rel): array
{
    $tag = (string)($rel['tag_name'] ?? '');
    $ver = ltrim($tag, 'vV');
    $installer = null;
    $portable = null;
    $macos = null;
    $macosDmg = null;
    $linux = null;
    $checksums = null;
    $signature = null;
    $assets = [];
    $relDownloads = 0;

    foreach (($rel['assets'] ?? []) as $a) {
        $name = (string)($a['name'] ?? '');
        $dl = (int)($a['download_count'] ?? 0);
        $item = [
            'name' => $name,
            'url' => (string)($a['browser_download_url'] ?? ''),
            'size' => (int)($a['size'] ?? 0),
            'downloads' => $dl,
        ];
        $assets[] = $item;
        $low = strtolower($name);
        if (str_ends_with($low, 'installer.zip')) {
            $installer = $item;
            $relDownloads += $dl;
        } elseif ((str_ends_with($low, 'setup.exe') || str_ends_with($low, '.exe')) && $installer === null) {
            $installer = $item;
            $relDownloads += $dl;
        } elseif (str_ends_with($low, 'setup.exe') || str_ends_with($low, '.exe')) {
            $relDownloads += $dl;
        } elseif (str_contains($low, 'windows') && str_ends_with($low, '.zip')) {
            $portable = $item;
            $relDownloads += $dl;
        } elseif (str_contains($low, 'macos') && str_ends_with($low, '.zip')) {
            $macos = $item;
            $relDownloads += $dl;
        } elseif (str_contains($low, 'macos') && str_ends_with($low, '.dmg')) {
            $macosDmg = $item;
            $relDownloads += $dl;
        } elseif (str_contains($low, 'linux') && (str_ends_with($low, '.tar.gz') || str_ends_with($low, '.appimage'))) {
            $linux = $item;
            $relDownloads += $dl;
        } elseif ($portable === null && str_ends_with($low, '.zip')) {
            $portable = $item;
            $relDownloads += $dl;
        } elseif ($low === 'sha256sums.txt') {
            $checksums = $item;
        } elseif ($low === 'sha256sums.txt.sig') {
            $signature = $item;
        }
    }

    return [
        'tag' => $tag,
        'version' => $ver ?: $tag,
        'name' => (string)(($rel['name'] ?? '') ?: ('Vice Custom ' . $tag)),
        'published_at' => (string)($rel['published_at'] ?? ''),
        'prerelease' => !empty($rel['prerelease']),
        'html_url' => (string)($rel['html_url'] ?? VC_GITHUB_RELEASES_URL),
        'body' => (string)($rel['body'] ?? ''),
        'installer' => $installer,
        'portable' => $portable,
        'macos' => $macos,
        'macos_dmg' => $macosDmg,
        'linux' => $linux,
        'checksums' => $checksums,
        'signature' => $signature,
        'assets' => $assets,
        'downloads' => $relDownloads,
    ];
}

function vc_github_apply_webhook_release(?array $relPayload = null): array
{
    vc_github_purge_release_cache();
    $gh = vc_github_releases(true);
    $wantTag = (is_array($relPayload) && empty($relPayload['draft'])) ? (string)($relPayload['tag_name'] ?? '') : '';

    // GitHub's /releases REST endpoint can lag ~200-800ms behind the webhook delivery; retry once if needed
    if ($wantTag !== '' && (string)($gh['latest']['tag'] ?? '') !== $wantTag) {
        usleep(700000);
        vc_github_purge_release_cache();
        $gh = vc_github_releases(true);
    }

    // If REST API still hasn't propagated, merge the authoritative signed webhook payload directly so updates are truly instant
    if ($wantTag !== '' && (string)($gh['latest']['tag'] ?? '') !== $wantTag) {
        $norm = vc_normalize_github_release($relPayload);
        $existing = array_values(array_filter(
            is_array($gh['releases'] ?? null) ? $gh['releases'] : [],
            static fn($r) => (string)($r['tag'] ?? '') !== $wantTag
        ));
        array_unshift($existing, $norm);
        $gh['latest'] = $norm;
        $gh['releases'] = $existing;
        $gh['release_count'] = count($existing);
        $gh['fetched_at'] = gmdate('c');
        $gh['checked_at'] = gmdate('c');
        $gh['cache_mode'] = 'webhook_payload';
        vc_cache_write_raw('github_releases_v1', $gh, ['etag' => '']);
    }

    return $gh;
}

function vc_github_purge_release_cache(): int
{
    $removed = 0;
    if (vc_cache_forget('github_releases_v1')) {
        $removed++;
    }
    if (is_dir(VC_CACHE_DIR)) {
        foreach (@glob(VC_CACHE_DIR . DIRECTORY_SEPARATOR . 'sha256_*.json') ?: [] as $f) {
            if (is_file($f) && @unlink($f)) {
                $removed++;
            }
        }
    }
    return $removed;
}

function vc_github_releases(bool $forceRefresh = false): array
{
    $fallback = [
        'repo' => [
            'full_name' => VC_GITHUB_OWNER . '/' . VC_GITHUB_REPO,
            'stars' => 1,
            'forks' => 0,
            'open_issues' => 0,
            'license' => 'GPL-3.0',
            'html_url' => VC_GITHUB_URL,
        ],
        'latest' => [
            'tag' => 'v' . VC_FALLBACK_VERSION,
            'version' => VC_FALLBACK_VERSION,
            'name' => 'Vice Custom ' . VC_FALLBACK_VERSION,
            'published_at' => gmdate('c'),
            'html_url' => VC_GITHUB_RELEASES_URL . '/tag/v' . VC_FALLBACK_VERSION,
            'body' => "Native Windows desktop executable, custom Setup wizard, live GarlicSaves queue tracking, and signed Ed25519 auto-updates.",
            'installer' => [
                'name' => 'ViceCustom-' . VC_FALLBACK_VERSION . '-Installer.zip',
                'url' => VC_GITHUB_RELEASES_URL . '/download/v' . VC_FALLBACK_VERSION . '/ViceCustom-' . VC_FALLBACK_VERSION . '-Installer.zip',
                'size' => 38534144,
                'downloads' => 0,
            ],
            'portable' => [
                'name' => 'ViceCustom-' . VC_FALLBACK_VERSION . '-windows-x64.zip',
                'url' => VC_GITHUB_RELEASES_URL . '/download/v' . VC_FALLBACK_VERSION . '/ViceCustom-' . VC_FALLBACK_VERSION . '-windows-x64.zip',
                'size' => 38353894,
                'downloads' => 0,
            ],
            'macos' => [
                'name' => 'ViceCustom-' . VC_FALLBACK_VERSION . '-macos.zip',
                'url' => VC_GITHUB_RELEASES_URL . '/download/v' . VC_FALLBACK_VERSION . '/ViceCustom-' . VC_FALLBACK_VERSION . '-macos.zip',
                'size' => 21850820,
                'downloads' => 0,
            ],
            'macos_dmg' => [
                'name' => 'ViceCustom-' . VC_FALLBACK_VERSION . '-macos-arm64.dmg',
                'url' => VC_GITHUB_RELEASES_URL . '/download/v' . VC_FALLBACK_VERSION . '/ViceCustom-' . VC_FALLBACK_VERSION . '-macos-arm64.dmg',
                'size' => 42000000,
                'downloads' => 0,
            ],
            'linux' => [
                'name' => 'ViceCustom-' . VC_FALLBACK_VERSION . '-linux-x64.tar.gz',
                'url' => VC_GITHUB_RELEASES_URL . '/download/v' . VC_FALLBACK_VERSION . '/ViceCustom-' . VC_FALLBACK_VERSION . '-linux-x64.tar.gz',
                'size' => 45000000,
                'downloads' => 0,
            ],
            'checksums' => [
                'name' => 'SHA256SUMS.txt',
                'url' => VC_GITHUB_RELEASES_URL . '/download/v' . VC_FALLBACK_VERSION . '/SHA256SUMS.txt',
                'size' => 192,
                'downloads' => 0,
            ],
            'signature' => [
                'name' => 'SHA256SUMS.txt.sig',
                'url' => VC_GITHUB_RELEASES_URL . '/download/v' . VC_FALLBACK_VERSION . '/SHA256SUMS.txt.sig',
                'size' => 64,
                'downloads' => 0,
            ],
            'assets' => [],
            'downloads' => 0,
        ],
        'releases' => [],
        'total_downloads' => 0,
        'release_count' => 1,
        'fetched_at' => gmdate('c'),
    ];

    $cacheKey = 'github_releases_v1';
    $cached = vc_cache_read_raw($cacheKey);
    $stale = (is_array($cached) && is_array($cached['data'] ?? null)) ? $cached['data'] : null;
    $cachedEtag = (is_array($cached) && is_string($cached['etag'] ?? null)) ? $cached['etag'] : '';

    if (!$forceRefresh && $stale !== null && (time() - (int)$cached['_cached_at']) < VC_GITHUB_CACHE_TTL) {
        return $stale;
    }

    $reqHeaders = [
        'Accept: application/vnd.github+json',
        'X-GitHub-Api-Version: 2022-11-28',
    ];
    if (!$forceRefresh && $cachedEtag !== '' && $stale !== null) {
        $reqHeaders[] = 'If-None-Match: ' . $cachedEtag;
    }

    $relRes = vc_http_get(
        'https://api.github.com/repos/' . VC_GITHUB_OWNER . '/' . VC_GITHUB_REPO . '/releases?per_page=20',
        8,
        $reqHeaders
    );

    // GitHub 304 Not Modified does NOT count against the 60 req/hr unauthenticated rate limit!
    if (!empty($relRes['not_modified']) && $stale !== null) {
        $stale['checked_at'] = gmdate('c');
        $stale['cache_mode'] = 'etag_304';
        vc_cache_write_raw($cacheKey, $stale, ['etag' => $cachedEtag]);
        return $stale;
    }

    if (!$relRes['ok']) {
        return $stale ?? $fallback;
    }

    $rawReleases = json_decode($relRes['body'], true);
    if (!is_array($rawReleases) || empty($rawReleases)) {
        return $stale ?? $fallback;
    }

    $newEtag = (string)($relRes['headers']['etag'] ?? $cachedEtag);

    $repoRes = vc_http_get('https://api.github.com/repos/' . VC_GITHUB_OWNER . '/' . VC_GITHUB_REPO, 6, [
        'Accept: application/vnd.github+json',
        'X-GitHub-Api-Version: 2022-11-28',
    ]);
    $repoRaw = $repoRes['ok'] ? (json_decode($repoRes['body'], true) ?: []) : [];

    $releases = [];
    $totalDownloads = 0;

    foreach ($rawReleases as $rel) {
        if (!empty($rel['draft'])) {
            continue;
        }
        $norm = vc_normalize_github_release($rel);
        $totalDownloads += (int)$norm['downloads'];
        $releases[] = $norm;
    }

    if (empty($releases)) {
        return $stale ?? $fallback;
    }

    // Never let a lagging GitHub anonymous CDN edge response downgrade a newer release
    // already cached from a signed webhook payload (explicit delete/unpublish refreshes pass $forceRefresh=true).
    if (!$forceRefresh && $stale !== null) {
        $staleVer = ltrim((string)($stale['latest']['version'] ?? ''), 'vV');
        $freshVer = ltrim((string)($releases[0]['version'] ?? ''), 'vV');
        if ($staleVer !== '' && $freshVer !== '' && version_compare($staleVer, $freshVer, '>')) {
            $stale['checked_at'] = gmdate('c');
            $stale['cache_mode'] = 'cdn_lag_guard';
            vc_cache_write_raw($cacheKey, $stale, ['etag' => '']);
            return $stale;
        }
    }

    $fresh = [
        'repo' => [
            'full_name' => (string)($repoRaw['full_name'] ?? (VC_GITHUB_OWNER . '/' . VC_GITHUB_REPO)),
            'stars' => (int)($repoRaw['stargazers_count'] ?? ($stale['repo']['stars'] ?? 0)),
            'forks' => (int)($repoRaw['forks_count'] ?? ($stale['repo']['forks'] ?? 0)),
            'open_issues' => (int)($repoRaw['open_issues_count'] ?? ($stale['repo']['open_issues'] ?? 0)),
            'license' => (string)($repoRaw['license']['spdx_id'] ?? 'GPL-3.0'),
            'html_url' => (string)($repoRaw['html_url'] ?? VC_GITHUB_URL),
        ],
        'latest' => $releases[0],
        'releases' => $releases,
        'total_downloads' => $totalDownloads,
        'release_count' => count($releases),
        'fetched_at' => gmdate('c'),
        'checked_at' => gmdate('c'),
        'cache_mode' => $forceRefresh ? 'webhook_refresh' : 'etag_200',
    ];
    vc_cache_write_raw($cacheKey, $fresh, ['etag' => $newEtag]);
    return $fresh;
}

/**
 * Fetch SHA256SUMS.txt text for any release (cached).
 */
function vc_latest_sha256_text(array $latest): string
{
    $url = $latest['checksums']['url'] ?? '';
    $tag = $latest['tag'] ?? 'latest';
    if ($url === '') {
        return '';
    }
    $cached = vc_cache_remember('sha256_' . $tag, 1800, static function () use ($url): ?array {
        $res = vc_http_get($url, 6, ['Accept: text/plain']);
        if (!$res['ok'] || trim($res['body']) === '') {
            return null;
        }
        return ['text' => trim($res['body'])];
    }, ['text' => '']);
    return (string)($cached['text'] ?? '');
}

/**
 * Parse SHA256SUMS.txt into structured rows with platform labels & VirusTotal links.
 */
function vc_parse_sha256_sums(string $shaText, array $assets = []): array
{
    $sizeMap = [];
    $urlMap = [];
    foreach ($assets as $a) {
        $n = (string)($a['name'] ?? '');
        if ($n !== '') {
            $sizeMap[$n] = (int)($a['size'] ?? 0);
            $urlMap[$n] = (string)($a['url'] ?? '');
        }
    }
    $rows = [];
    foreach (preg_split('/\r?\n/', trim($shaText)) ?: [] as $line) {
        $line = trim($line);
        if (!preg_match('/^([0-9a-fA-F]{64})\s+\*?(.+)$/', $line, $m)) {
            continue;
        }
        $hash = strtolower($m[1]);
        $file = basename(trim($m[2]));
        $low = strtolower($file);
        if (str_ends_with($low, 'installer.zip')) {
            $plat = 'Windows Installer (ZIP)';
            $badge = 'gold';
        } elseif (str_ends_with($low, 'setup.exe') || str_ends_with($low, '.exe')) {
            $plat = 'Windows Installer';
            $badge = 'gold';
        } elseif (str_contains($low, 'windows') && str_ends_with($low, '.zip')) {
            $plat = 'Windows Portable';
            $badge = 'cyan';
        } elseif (str_contains($low, 'macos') && str_ends_with($low, '.dmg')) {
            $plat = 'macOS Apple Silicon';
            $badge = 'pink';
        } elseif (str_contains($low, 'macos')) {
            $plat = 'macOS Universal';
            $badge = 'pink';
        } elseif (str_contains($low, 'linux')) {
            $plat = 'Linux x64 / Steam Deck';
            $badge = 'green';
        } else {
            $plat = 'Release File';
            $badge = 'cyan';
        }
        $rows[] = [
            'file' => $file,
            'sha256' => $hash,
            'platform' => $plat,
            'badge' => $badge,
            'size' => $sizeMap[$file] ?? 0,
            'download_url' => $urlMap[$file] ?? '',
            'vt_url' => 'https://www.virustotal.com/gui/file/' . $hash,
        ];
    }
    return $rows;
}

/**
 * Render a sleek SHA-256 Checksums + VirusTotal verification panel for any release.
 */
function vc_render_sha256_vt_panel(array $release, string $idPrefix = 'vc-vt', bool $compact = false): string
{
    $shaText = vc_latest_sha256_text($release);
    if ($shaText === '') {
        return '';
    }
    $rows = vc_parse_sha256_sums($shaText, is_array($release['assets'] ?? null) ? $release['assets'] : []);
    if (empty($rows)) {
        return '';
    }
    $tag = (string)($release['tag'] ?? '');
    $sumsUrl = (string)($release['checksums']['url'] ?? '');
    $sigUrl = (string)($release['signature']['url'] ?? '');
    $rawId = $idPrefix . '-raw';

    $shieldSvg = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><polyline points="9 12 11 14 15 10"/></svg>';
    $copySvg = '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="9" width="13" height="13" rx="2" ry="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>';
    $extSvg = '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" y1="14" x2="21" y2="3"/></svg>';

    $rowsHtml = '';
    foreach ($rows as $r) {
        $sizeStr = $r['size'] > 0 ? vc_format_bytes((int)$r['size']) : '';
        $fileLink = $r['download_url'] !== ''
            ? '<a class="vc-vt-file" href="' . vc_e($r['download_url']) . '">' . vc_e($r['file']) . '</a>'
            : '<span class="vc-vt-file">' . vc_e($r['file']) . '</span>';
        $rowsHtml .= '<div class="vc-vt-row">'
            . '<div class="vc-vt-meta">'
            . '<div class="vc-vt-top-meta"><span class="vc-pill ' . vc_e($r['badge']) . '">' . vc_e($r['platform']) . '</span>'
            . ($sizeStr !== '' ? '<span class="vc-vt-size">' . vc_e($sizeStr) . '</span>' : '')
            . '</div>'
            . $fileLink
            . '</div>'
            . '<div class="vc-vt-hash-wrap">'
            . '<code class="vc-vt-hash" title="' . vc_e($r['sha256']) . '">' . vc_e($r['sha256']) . '</code>'
            . '<div class="vc-vt-actions">'
            . '<button type="button" class="vc-vt-btn vc-vt-copy" data-copy-text="' . vc_e($r['sha256']) . '" aria-label="Copy SHA-256 for ' . vc_e($r['file']) . '">' . $copySvg . '<span>Copy</span></button>'
            . '<a class="vc-vt-btn vc-vt-link" href="' . vc_e($r['vt_url']) . '" target="_blank" rel="noopener noreferrer" aria-label="View VirusTotal report for ' . vc_e($r['file']) . '">' . $shieldSvg . '<span>VirusTotal</span>' . $extSvg . '</a>'
            . '</div>'
            . '</div>'
            . '</div>';
    }

    $headerLinks = '';
    if ($sumsUrl !== '') {
        $headerLinks .= '<a class="vc-btn vc-btn-sm vc-btn-glass" href="' . vc_e($sumsUrl) . '">SHA256SUMS.txt</a>';
    }
    if ($sigUrl !== '') {
        $headerLinks .= '<a class="vc-btn vc-btn-sm vc-btn-glass" href="' . vc_e($sigUrl) . '">.sig</a>';
    }
    $headerLinks .= '<button class="vc-btn vc-btn-sm vc-btn-glass" type="button" data-copy-target="' . vc_e($rawId) . '">Copy All</button>';

    $cls = 'vc-vt-panel' . ($compact ? ' is-compact' : '');
    return '<div class="' . $cls . '">'
        . '<div class="vc-vt-head">'
        . '<div class="vc-vt-title-wrap">'
        . '<span class="vc-pill green">' . $shieldSvg . ' Ed25519 Signed</span>'
        . '<h4>SHA-256 Checksums &amp; VirusTotal' . ($tag !== '' ? ' <span class="vc-muted">(' . vc_e($tag) . ')</span>' : '') . '</h4>'
        . '</div>'
        . '<div class="vc-vt-head-acts">' . $headerLinks . '</div>'
        . '</div>'
        . '<div class="vc-vt-list">' . $rowsHtml . '</div>'
        . '<pre id="' . vc_e($rawId) . '" class="vc-vt-raw" aria-hidden="true">' . vc_e($shaText) . '</pre>'
        . '</div>';
}

/**
 * Safe lightweight Markdown renderer for GitHub release notes (no raw HTML injection).
 */
function vc_render_release_markdown(string $md): string
{
    $md = preg_replace('/^\xEF\xBB\xBF/', '', $md) ?? $md;
    $md = str_replace(["\r\n", "\r"], "\n", trim($md));
    // Strip redundant SHA-256 / VirusTotal markdown section on web (rendered by dedicated vc-vt-panel)
    $md = preg_replace('/\n*#{1,4}\s+SHA-256 Checksums.*$/is', '', $md) ?? $md;
    $md = trim($md);
    // Normalize em-dashes to clean hyphen spacing for typography consistency
    $md = str_replace("\xE2\x80\x94", ' - ', $md);
    if ($md === '') {
        return '<p class="vc-muted">Release artifacts published on GitHub.</p>';
    }

    $lines = explode("\n", $md);
    $html = [];
    $inList = false;

    $inline = static function (string $text): string {
        $safe = vc_e($text);
        // Markdown links [label](https://...)
        $safe = preg_replace_callback('/\[([^\]]+)\]\((https?:\/\/[^\s\)]+)\)/', static function (array $m): string {
            return '<a href="' . $m[2] . '" target="_blank" rel="noopener noreferrer">' . $m[1] . '</a>';
        }, $safe) ?? $safe;
        // Inline code `...`
        $safe = preg_replace('/`([^`]+)`/', '<code>$1</code>', $safe) ?? $safe;
        // Bold **...**
        $safe = preg_replace('/\*\*([^\*]+)\*\*/', '<strong>$1</strong>', $safe) ?? $safe;
        // Italic *...*
        $safe = preg_replace('/(?<!\*)\*([^\*\n]+)\*(?!\*)/', '<em>$1</em>', $safe) ?? $safe;
        return $safe;
    };

    foreach ($lines as $rawLine) {
        $line = trim($rawLine);
        if ($line === '') {
            if ($inList) {
                $html[] = '</ul>';
                $inList = false;
            }
            continue;
        }
        if (preg_match('/^[-*_]{3,}$/', $line)) {
            if ($inList) {
                $html[] = '</ul>';
                $inList = false;
            }
            $html[] = '<hr class="vc-md-hr">';
            continue;
        }
        if (preg_match('/^#{1,4}\s+(.+)$/', $line, $m)) {
            if ($inList) {
                $html[] = '</ul>';
                $inList = false;
            }
            $html[] = '<h4 class="vc-md-h">' . $inline($m[1]) . '</h4>';
            continue;
        }
        if (preg_match('/^[-*]\s+(.+)$/', $line, $m)) {
            if (!$inList) {
                $html[] = '<ul class="vc-md-list">';
                $inList = true;
            }
            $html[] = '<li>' . $inline($m[1]) . '</li>';
            continue;
        }
        if ($inList) {
            $html[] = '</ul>';
            $inList = false;
        }
        $html[] = '<p>' . $inline($line) . '</p>';
    }
    if ($inList) {
        $html[] = '</ul>';
    }
    return implode("\n", $html);
}
