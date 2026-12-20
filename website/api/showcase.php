<?php
declare(strict_types=1);

/**
 * Vice Custom Community Showcase JSON REST API
 *
 * GET  /api/showcase.php?action=health
 * GET  /api/showcase.php?action=stats
 * GET  /api/showcase.php?action=browse&kind=all|outfit|vehicle|avatar&character=lucia|jason&q=...&sort=trending|newest|downloads|likes&page=1
 * GET  /api/showcase.php?action=lookup&code=VO-XXXX-XXXX|VV-XXXX-XXXX|VA-XXXX-XXXX|VC-XXXX-XXXX[&count=1]
 * POST /api/showcase.php?action=publish  (JSON body)
 * POST /api/showcase.php?action=profile  (JSON body)
 * POST /api/showcase.php?action=like     (JSON body: {"code": "VO-..."})
 * POST /api/showcase.php?action=download (JSON body: {"code": "VO-..."})
 * POST /api/showcase.php?action=report   (JSON body: {"code": "VO-...", "reason": "..."})
 * POST /api/showcase.php?action=delete   (JSON body: {"code": "VO-...", "creator_code": "VC-...", "edit_token": "..."})
 */

require_once __DIR__ . '/../includes/showcase_lib.php';

header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store, max-age=0');
header('X-Content-Type-Options: nosniff');

function vc_api_send(array $data, int $status = 200): never
{
    http_response_code($status);
    echo json_encode($data, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE);
    exit;
}

function vc_api_body(): array
{
    $raw = file_get_contents('php://input');
    if ($raw === false || trim($raw) === '') {
        return $_POST ?: [];
    }
    if (strlen($raw) > 768 * 1024) {
        vc_api_send(['ok' => false, 'error' => 'Request body is too large (max 768 KB).'], 413);
    }
    $decoded = json_decode($raw, true);
    if (!is_array($decoded)) {
        vc_api_send(['ok' => false, 'error' => 'Invalid JSON request body.'], 400);
    }
    return $decoded;
}

$method = strtoupper($_SERVER['REQUEST_METHOD'] ?? 'GET');
$action = strtolower(trim((string)($_GET['action'] ?? '')));

try {
    if ($method === 'GET') {
        switch ($action) {
            case 'health':
                $pdo = vc_db();
                vc_db_ensure_schema($pdo, true);
                $stats = vc_showcase_stats();
                vc_api_send([
                    'ok'       => true,
                    'service'  => 'vicecustom-showcase',
                    'database' => 'connected',
                    'stats'    => $stats,
                ]);

            case 'stats':
                vc_api_send(vc_showcase_stats());

            case 'lookup':
                $code = (string)($_GET['code'] ?? '');
                $count = !empty($_GET['count']);
                $res = vc_showcase_lookup($code, $count);
                vc_api_send($res, (int)($res['status'] ?? ($res['ok'] ? 200 : 400)));

            case 'browse':
            case '':
                $res = vc_showcase_browse([
                    'kind'            => $_GET['kind'] ?? 'all',
                    'character'       => $_GET['character'] ?? '',
                    'q'               => $_GET['q'] ?? '',
                    'creator'         => $_GET['creator'] ?? '',
                    'sort'            => $_GET['sort'] ?? 'trending',
                    'page'            => $_GET['page'] ?? 1,
                    'limit'           => $_GET['limit'] ?? 24,
                    'include_payload' => !empty($_GET['include_payload']),
                ]);
                vc_api_send($res);

            default:
                vc_api_send(['ok' => false, 'error' => 'Unknown GET action.'], 400);
        }
    }

    if ($method === 'POST') {
        $body = vc_api_body();
        if ($action === '' && !empty($body['action'])) {
            $action = strtolower(trim((string)$body['action']));
        }
        switch ($action) {
            case 'publish':
                $res = vc_showcase_publish($body);
                vc_api_send($res, (int)($res['status'] ?? ($res['ok'] ? 200 : 400)));

            case 'profile':
                $res = vc_showcase_profile($body);
                vc_api_send($res, (int)($res['status'] ?? ($res['ok'] ? 200 : 400)));

            case 'like':
                $res = vc_showcase_like((string)($body['code'] ?? ''));
                vc_api_send($res, (int)($res['status'] ?? ($res['ok'] ? 200 : 400)));

            case 'download':
                $res = vc_showcase_record_download((string)($body['code'] ?? ''));
                vc_api_send($res, (int)($res['status'] ?? ($res['ok'] ? 200 : 400)));

            case 'report':
                $res = vc_showcase_report((string)($body['code'] ?? ''), (string)($body['reason'] ?? ''));
                vc_api_send($res, (int)($res['status'] ?? ($res['ok'] ? 200 : 400)));

            case 'delete':
                $res = vc_showcase_delete(
                    (string)($body['code'] ?? ''),
                    (string)($body['creator_code'] ?? ''),
                    (string)($body['edit_token'] ?? '')
                );
                vc_api_send($res, (int)($res['status'] ?? ($res['ok'] ? 200 : 400)));

            default:
                vc_api_send(['ok' => false, 'error' => 'Unknown POST action.'], 400);
        }
    }

    vc_api_send(['ok' => false, 'error' => 'Method not allowed.'], 405);
} catch (Throwable $e) {
    error_log('[ViceCustom Showcase API] ' . $e->getMessage());
    vc_api_send([
        'ok'    => false,
        'error' => 'Showcase service hit a temporary database error. Please try again in a moment.',
    ], 500);
}
