<?php
declare(strict_types=1);

require_once __DIR__ . '/config.php';

/**
 * IndexNow SEO Submission Helper (Bing, Yandex, DuckDuckGo, Seznam, Naver, Yep).
 */
function vc_indexnow_urls(): array
{
    return [
        VC_BASE_URL . '/',
        VC_BASE_URL . '/why-vice-custom',
        VC_BASE_URL . '/showcase',
        VC_BASE_URL . '/gta-6-save-editor',
        VC_BASE_URL . '/ps5-gta-6-save-editor',
        VC_BASE_URL . '/xbox-gta-6-save-editor',
        VC_BASE_URL . '/jb',
        VC_BASE_URL . '/host',
        VC_BASE_URL . '/releases.php',
        VC_BASE_URL . '/support.php',
    ];
}

function vc_indexnow_submit(?array $urls = null): array
{
    $urlList = $urls ?: vc_indexnow_urls();
    $payload = json_encode([
        'host' => VC_DOMAIN,
        'key' => VC_INDEXNOW_KEY,
        'keyLocation' => VC_INDEXNOW_KEY_URL,
        'urlList' => array_values($urlList),
    ], JSON_UNESCAPED_SLASHES);

    $endpoints = [
        'indexnow' => 'https://api.indexnow.org/indexnow',
        'bing' => 'https://www.bing.com/indexnow',
    ];
    $results = [];

    foreach ($endpoints as $name => $endpoint) {
        if (function_exists('curl_init')) {
            $ch = curl_init($endpoint);
            curl_setopt_array($ch, [
                CURLOPT_POST => true,
                CURLOPT_POSTFIELDS => $payload,
                CURLOPT_RETURNTRANSFER => true,
                CURLOPT_TIMEOUT => 10,
                CURLOPT_HTTPHEADER => [
                    'Content-Type: application/json; charset=utf-8',
                    'User-Agent: ViceCustomIndexNow/1.0 (+https://vicecustom.net)',
                ],
            ]);
            $body = (string)curl_exec($ch);
            $code = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE);
            $err = curl_error($ch);
            curl_close($ch);
            $results[$name] = ['ok' => ($code >= 200 && $code < 300), 'http_code' => $code, 'body' => $body, 'error' => $err];
        } else {
            $ctx = stream_context_create([
                'http' => [
                    'method' => 'POST',
                    'timeout' => 10,
                    'header' => "Content-Type: application/json; charset=utf-8\r\nUser-Agent: ViceCustomIndexNow/1.0\r\n",
                    'content' => (string)$payload,
                    'ignore_errors' => true,
                ],
            ]);
            $body = (string)@file_get_contents($endpoint, false, $ctx);
            $code = 0;
            if (!empty($http_response_header[0]) && preg_match('/\s(\d{3})\s/', $http_response_header[0], $m)) {
                $code = (int)$m[1];
            }
            $results[$name] = ['ok' => ($code >= 200 && $code < 300), 'http_code' => $code, 'body' => $body, 'error' => ''];
        }
    }

    $logPath = VC_CACHE_DIR . DIRECTORY_SEPARATOR . 'indexnow_last.json';
    if (!is_dir(VC_CACHE_DIR)) {
        @mkdir(VC_CACHE_DIR, 0755, true);
    }
    $record = [
        'submitted_at' => gmdate('c'),
        'key_location' => VC_INDEXNOW_KEY_URL,
        'urls' => array_values($urlList),
        'results' => $results,
    ];
    @file_put_contents($logPath, json_encode($record, JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES), LOCK_EX);
    return $record;
}
