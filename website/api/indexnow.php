<?php
declare(strict_types=1);

require_once __DIR__ . '/../includes/config.php';
require_once __DIR__ . '/../includes/indexnow.php';

header('Content-Type: application/json; charset=utf-8');
header('X-Robots-Tag: noindex, nofollow');

$provided = (string)($_GET['key'] ?? $_POST['key'] ?? '');
if (!hash_equals(VC_INDEXNOW_KEY, $provided)) {
    http_response_code(403);
    echo json_encode(['ok' => false, 'error' => 'Invalid IndexNow authorization key.']);
    exit;
}

$result = vc_indexnow_submit();
echo json_encode(['ok' => true, 'submission' => $result], JSON_UNESCAPED_SLASHES | JSON_PRETTY_PRINT);
