<?php
declare(strict_types=1);

/**
 * Vice Custom MySQL PDO Connection & Idempotent Schema Bootstrap
 * Reads credentials exclusively from gitignored includes/db_secret.php.
 */

require_once __DIR__ . '/config.php';

if (is_file(__DIR__ . '/db_secret.php')) {
    require_once __DIR__ . '/db_secret.php';
}

/**
 * Whether MySQL database credentials are configured on this host.
 */
function vc_db_configured(): bool
{
    return defined('VC_DB_NAME') && VC_DB_NAME !== ''
        && defined('VC_DB_USER') && VC_DB_USER !== ''
        && defined('VC_DB_PASS') && VC_DB_PASS !== '';
}

/**
 * Shared PDO instance for the Vice Custom Showcase MySQL database.
 *
 * @throws RuntimeException when database credentials are missing or connection fails.
 */
function vc_db(): PDO
{
    static $pdo = null;
    if ($pdo instanceof PDO) {
        return $pdo;
    }

    if (!vc_db_configured()) {
        throw new RuntimeException('Showcase database is not configured on this server.');
    }

    $host = defined('VC_DB_HOST') && VC_DB_HOST !== '' ? VC_DB_HOST : 'localhost';
    $port = defined('VC_DB_PORT') ? (int)VC_DB_PORT : 3306;
    $dsn  = sprintf('mysql:host=%s;port=%d;dbname=%s;charset=utf8mb4', $host, $port, VC_DB_NAME);

    $pdo = new PDO($dsn, VC_DB_USER, VC_DB_PASS, [
        PDO::ATTR_ERRMODE            => PDO::ERRMODE_EXCEPTION,
        PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
        PDO::ATTR_EMULATE_PREPARES   => false,
        PDO::ATTR_TIMEOUT            => 5,
    ]);
    $pdo->exec("SET time_zone = '+00:00'");

    vc_db_ensure_schema($pdo);
    return $pdo;
}

/**
 * Create Showcase tables cleanly once (idempotent, fast via marker file in cache/).
 */
function vc_db_ensure_schema(PDO $pdo, bool $force = false): void
{
    $marker = VC_CACHE_DIR . DIRECTORY_SEPARATOR . 'showcase_schema_v2.ok';
    if (!$force && is_file($marker)) {
        return;
    }

    $statements = [
        "CREATE TABLE IF NOT EXISTS vc_creators (
            id INT UNSIGNED NOT NULL AUTO_INCREMENT,
            creator_code VARCHAR(16) NOT NULL,
            display_name VARCHAR(40) NOT NULL,
            bio VARCHAR(200) NOT NULL DEFAULT '',
            edit_token_hash CHAR(64) NOT NULL,
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            PRIMARY KEY (id),
            UNIQUE KEY uniq_creator_code (creator_code),
            KEY idx_creator_name (display_name)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci",

        "CREATE TABLE IF NOT EXISTS vc_shares (
            id INT UNSIGNED NOT NULL AUTO_INCREMENT,
            share_code VARCHAR(16) NOT NULL,
            creator_id INT UNSIGNED NOT NULL,
            kind ENUM('outfit', 'vehicle', 'avatar') NOT NULL,
            character_name VARCHAR(16) NOT NULL DEFAULT '',
            title VARCHAR(80) NOT NULL,
            description VARCHAR(280) NOT NULL DEFAULT '',
            tags VARCHAR(160) NOT NULL DEFAULT '',
            payload MEDIUMTEXT NOT NULL,
            payload_hash CHAR(64) NOT NULL,
            meta_json TEXT NULL,
            thumb_path VARCHAR(200) NOT NULL DEFAULT '',
            is_sensitive TINYINT(1) NOT NULL DEFAULT 0,
            downloads INT UNSIGNED NOT NULL DEFAULT 0,
            likes INT UNSIGNED NOT NULL DEFAULT 0,
            reports INT UNSIGNED NOT NULL DEFAULT 0,
            status ENUM('active', 'hidden', 'deleted') NOT NULL DEFAULT 'active',
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (id),
            UNIQUE KEY uniq_share_code (share_code),
            KEY idx_browse (status, kind, character_name, created_at),
            KEY idx_popular (status, kind, likes, downloads),
            KEY idx_creator (creator_id, status, created_at),
            KEY idx_creator_payload (creator_id, payload_hash, status),
            CONSTRAINT fk_vc_shares_creator
                FOREIGN KEY (creator_id) REFERENCES vc_creators(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci",

        "CREATE TABLE IF NOT EXISTS vc_likes (
            share_id INT UNSIGNED NOT NULL,
            voter_hash CHAR(64) NOT NULL,
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (share_id, voter_hash),
            CONSTRAINT fk_vc_likes_share
                FOREIGN KEY (share_id) REFERENCES vc_shares(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci",

        "CREATE TABLE IF NOT EXISTS vc_reports (
            share_id INT UNSIGNED NOT NULL,
            reporter_hash CHAR(64) NOT NULL,
            reason VARCHAR(120) NOT NULL DEFAULT '',
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (share_id, reporter_hash),
            CONSTRAINT fk_vc_reports_share
                FOREIGN KEY (share_id) REFERENCES vc_shares(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci",

        "CREATE TABLE IF NOT EXISTS vc_rate_limits (
            bucket VARCHAR(96) NOT NULL,
            hits INT UNSIGNED NOT NULL DEFAULT 0,
            window_start INT UNSIGNED NOT NULL,
            PRIMARY KEY (bucket)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci",
    ];

    foreach ($statements as $sql) {
        $pdo->exec($sql);
    }

    // Idempotent v2 schema migration: add 'avatar' kind to existing vc_shares tables
    try {
        $pdo->exec("ALTER TABLE vc_shares MODIFY COLUMN kind ENUM('outfit', 'vehicle', 'avatar') NOT NULL");
    } catch (Throwable $e) {
        // Already upgraded or restricted; safe to ignore when CREATE TABLE already created it
    }

    if (!is_dir(VC_CACHE_DIR)) {
        @mkdir(VC_CACHE_DIR, 0755, true);
    }
    @file_put_contents($marker, gmdate('c') . "\n");
}
