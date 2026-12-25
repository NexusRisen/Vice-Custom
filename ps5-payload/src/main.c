/*
 * Save Garage - Jailbroken PS5 Companion Payload (savegarage-jb-ps5.elf)
 * Copyright (C) 2026 NotHGM (save-garage) & earthonion (garlic-savemgr CMP modules) - GNU GPL v3
 *
 * Runs on a jailbroken PS5 (port 9024) and lets Save Garage on your PC read,
 * decrypt/mount (on a temporary copy only), back up, and explicitly write back
 * GTA VI PS5 story saves without Data Transfer, GarlicSaves, or manual FTP.
 *
 * STRICT NON-OVERWRITE GUARANTEE:
 * - Scanning, raw backup, and pulling a save NEVER write to /user/home/.../savedata_prospero/.
 * - unmount_save() NEVER copies anything back to an original save path.
 * - /api/jb/push refuses without confirm_overwrite=1, always takes a pre-overwrite
 *   backup in /data/savegarage/backups/ first, verifies the rebuilt PFS image by
 *   remounting before replacing, and atomically swaps via rename().
 */

#include <stdio.h>
#include <stdlib.h>
#include <stdarg.h>
#include <string.h>
#include <strings.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <ctype.h>
#include <dirent.h>
#include <signal.h>
#include <time.h>
#include <sys/stat.h>
#include <sys/socket.h>
#include <sys/ioctl.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <arpa/inet.h>
#include <dlfcn.h>
#include <pthread.h>

#include <ps5/kernel.h>
#include "json_escape.h"
#include "sfo_account.h"
#include "CMP/common.h"
#include "CMP/native_types.h"
#include "CMP/chives.h"
#include "CMP/ps5param.h"
#include "CMP/native_key.h"
#include "CMP/key_capture.h"
#include "CMP/metadata_layout.h"
#include "CMP/pfs_rebuild.h"
#include "CMP/upload_io.h"

#define JB_PORT 9024
#define JB_PAYLOAD_VERSION "1.68.6"
#define MAX_PATH_LEN CMP_PATH_BYTES
#define IO_BUF_SIZE (512 * 1024)
#define MAX_ZIP_UPLOAD (96u * 1024u * 1024u)
#define MAX_ZIP_ENTRIES 4096
#define MOUNT_DIR "/data/mount_sd"
#define TMP_DIR "/data/vicecustom-jb/tmp"
#define BACKUP_DIR "/data/vicecustom-jb/backups"

/* ── PS5 SDK imports ────────────────────────────────────────────── */
int sceFsInitMountSaveDataOpt(MountOpt *opt);
int sceFsMountSaveData(MountOpt *opt, const char *path, const char *mount, uint8_t *key);
int sceFsInitCreatePfsSaveDataOpt(CreateOpt *opt);
int sceFsUfsAllocateSaveData(int fd, uint64_t size, int flags, void *operation_control);
int sceUserServiceInitialize(void *);
int sceUserServiceGetForegroundUser(int *user_id);
typedef struct { char unused[45]; char message[3075]; } notify_request_t;
int sceKernelSendNotificationRequest(int, notify_request_t *, size_t, int);
int sceNetInit(void);

/* ── Globals required by CMP bridges ────────────────────────────── */
PprCreateFn g_pprCreate = NULL;
int g_mounted = 0;
char g_mounted_path[MAX_PATH_LEN] = {0};
char g_mount_point[MAX_PATH_LEN] = {0};
char g_local_copy[MAX_PATH_LEN] = {0};
static char g_mount_error[512] = {0};
static char g_encrypted_name[256] = {0};
static int g_image_fresh = 0;
static chives_geometry_t g_pfs_geometry;
static int g_pfs_geometry_valid = 0;
static pthread_mutex_t g_mtx = PTHREAD_MUTEX_INITIALIZER;
static int g_srvfd = -1;

void logprintf(const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    vprintf(fmt, ap);
    va_end(ap);
}

static void notify(const char *fmt, ...) {
    notify_request_t req;
    memset(&req, 0, sizeof(req));
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(req.message, sizeof(req.message), fmt, ap);
    va_end(ap);
    sceKernelSendNotificationRequest(0, &req, sizeof(req), 0);
}

/* ── Elevating credentials ──────────────────────────────────────── */
static void elevate_creds(void) {
    pid_t pid = getpid();
    kernel_set_ucred_authid(pid, 0x4800000000000010ULL);
    uint8_t ucaps[16];
    kernel_get_ucred_caps(pid, ucaps);
    ucaps[7] |= 0x40;
    kernel_set_ucred_caps(pid, ucaps);
    setuid(0);
}

/* ── CRC32 ──────────────────────────────────────────────────────── */
static uint32_t crc_tab[256];
static void init_crc(void) {
    for (uint32_t i = 0; i < 256; i++) {
        uint32_t c = i;
        for (int j = 0; j < 8; j++) c = (c >> 1) ^ (c & 1 ? 0xEDB88320u : 0u);
        crc_tab[i] = c;
    }
}
static uint32_t calc_crc(const uint8_t *buf, size_t len) {
    uint32_t c = 0xFFFFFFFFu;
    for (size_t i = 0; i < len; i++) c = crc_tab[(c ^ buf[i]) & 0xFFu] ^ (c >> 8);
    return c ^ 0xFFFFFFFFu;
}

/* ── Filesystem helpers ─────────────────────────────────────────── */
static void recursive_mkdir(const char *path) {
    char tmp[MAX_PATH_LEN];
    snprintf(tmp, sizeof(tmp), "%s", path);
    for (char *p = tmp + 1; *p; p++) {
        if (*p == '/') {
            *p = 0;
            mkdir(tmp, 0777);
            *p = '/';
        }
    }
    mkdir(tmp, 0777);
}

static int copy_file(const char *src, const char *dst, mode_t mode) {
    int sfd = open(src, O_RDONLY);
    if (sfd < 0) return -1;
    int dfd = open(dst, O_CREAT | O_WRONLY | O_TRUNC, mode);
    if (dfd < 0) { int se = errno; close(sfd); errno = se; return -2; }
    fchmod(dfd, mode);
    char *buf = malloc(IO_BUF_SIZE);
    if (!buf) { close(sfd); close(dfd); errno = ENOMEM; return -3; }
    int res = 0, se = 0;
    for (;;) {
        ssize_t n = read(sfd, buf, IO_BUF_SIZE);
        if (n < 0 && errno == EINTR) continue;
        if (n < 0) { res = -4; se = errno; break; }
        if (n == 0) break;
        ssize_t off = 0;
        while (off < n) {
            ssize_t w = write(dfd, buf + off, (size_t)(n - off));
            if (w < 0 && errno == EINTR) continue;
            if (w <= 0) { res = -5; se = w < 0 ? errno : EIO; break; }
            off += w;
        }
        if (res < 0) break;
    }
    free(buf);
    close(sfd);
    if (fsync(dfd) < 0 && res == 0) { /* ignore fsync ENOTSUP on PFS */ }
    if (close(dfd) < 0 && res == 0) { res = -5; se = errno; }
    if (res < 0) errno = se;
    return res;
}

/* ── Path validation: ONLY /user/home/<uid>/savedata_prospero/<title>/sdimg_* ── */
static int parse_ps5_save_path(const char *path, char *uid_out, size_t uid_sz,
                               char *title_out, size_t title_sz,
                               char *name_out, size_t name_sz) {
    if (!path || strncmp(path, "/user/home/", 11) != 0) return -1;
    if (strstr(path, "..") || strstr(path, "//")) return -1;
    const char *p = path + 11;
    const char *sl1 = strchr(p, '/');
    if (!sl1 || sl1 == p || (size_t)(sl1 - p) >= uid_sz) return -1;
    for (const char *c = p; c < sl1; c++) {
        if (!isxdigit((unsigned char)*c)) return -1;
    }
    memcpy(uid_out, p, (size_t)(sl1 - p));
    uid_out[sl1 - p] = 0;

    if (strncmp(sl1, "/savedata_prospero/", 19) != 0) return -1;
    const char *t = sl1 + 19;
    const char *sl2 = strchr(t, '/');
    if (!sl2 || sl2 == t || (size_t)(sl2 - t) >= title_sz) return -1;
    for (const char *c = t; c < sl2; c++) {
        if (!isalnum((unsigned char)*c) && *c != '_' && *c != '-') return -1;
    }
    memcpy(title_out, t, (size_t)(sl2 - t));
    title_out[sl2 - t] = 0;

    const char *n = sl2 + 1;
    if (!*n || strchr(n, '/') || strlen(n) >= name_sz) return -1;
    if (strncmp(n, "sdimg_", 6) != 0) return -1;
    snprintf(name_out, name_sz, "%s", n);
    return 0;
}

/* ── chives geometry helpers ────────────────────────────────────── */
int chives_read_image(const char *image, chives_geometry_t *g) {
    uint8_t header[0x370];
    struct stat st;
    int fd = open(image, O_RDONLY);
    if (fd < 0) return -1;
    int ok = fstat(fd, &st) == 0 && st.st_size >= (off_t)sizeof(header) &&
        pread(fd, header, sizeof(header), 0) == (ssize_t)sizeof(header) &&
        chives_from_header(header, sizeof(header), (uint64_t)st.st_size, g) == 0;
    close(fd);
    return ok ? 0 : -1;
}

int chives_verify_created(const char *image, const chives_geometry_t *expected) {
    chives_geometry_t actual;
    if (chives_read_image(image, &actual) < 0) return -1;
    if (actual.version != expected->version ||
        actual.block_size_bytes != expected->block_size_bytes ||
        actual.block_count != expected->block_count ||
        (expected->has_fs_ext && (!actual.has_fs_ext || actual.fs_ext != expected->fs_ext))) {
        logprintf("[SaveGaragePS5] Formatter did not preserve requested PFS geometry\n");
        return -1;
    }
    return 0;
}

static void chives_escape(const char *in, char *out, size_t cap) {
    size_t n = 0;
    while (*in && n + 2 < cap) {
        unsigned char c = (unsigned char)*in++;
        if (c == '"' || c == '\\') out[n++] = '\\';
        if (c >= 32) out[n++] = (char)c;
    }
    out[n] = 0;
}

/* ── SFO helpers ────────────────────────────────────────────────── */
typedef struct {
    char title_id[16];
    char dir_name[64];
    char format[8];
    uint64_t blocks;
    uint64_t system_blocks;
    uint64_t account_id;
} sfo_info_t;

static int parse_sfo_mem(const uint8_t *buf, size_t size, sfo_info_t *info) {
    memset(info, 0, sizeof(*info));
    if (!buf || size < 20) return -1;
    if (buf[0] != 0x00 || buf[1] != 0x50 || buf[2] != 0x53 || buf[3] != 0x46) return -1;
    uint32_t key_off, data_off, n_entries;
    memcpy(&key_off, buf + 8, 4);
    memcpy(&data_off, buf + 12, 4);
    memcpy(&n_entries, buf + 16, 4);
    if (n_entries > (size - 20) / 16 || key_off >= size || data_off > size) return -1;
    for (uint32_t i = 0; i < n_entries; i++) {
        const uint8_t *idx = buf + 20 + i * 16;
        uint16_t koff;
        uint32_t plen, doff;
        memcpy(&koff, idx, 2);
        memcpy(&plen, idx + 4, 4);
        memcpy(&doff, idx + 12, 4);
        uint64_t kp = (uint64_t)key_off + koff;
        uint64_t vp = (uint64_t)data_off + doff;
        if (kp >= size || vp >= size) continue;
        const char *key = (const char *)(buf + kp);
        if (strnlen(key, size - (size_t)kp) == size - (size_t)kp) continue;
        uint32_t n = plen <= size - (size_t)vp ? plen : (uint32_t)(size - (size_t)vp);
        const uint8_t *val = buf + vp;
        if (!strcmp(key, "TITLE_ID"))
            snprintf(info->title_id, sizeof(info->title_id), "%.*s", (int)n, (const char *)val);
        else if (!strcmp(key, "SAVEDATA_DIRECTORY"))
            snprintf(info->dir_name, sizeof(info->dir_name), "%.*s", (int)n, (const char *)val);
        else if (!strcmp(key, "FORMAT"))
            snprintf(info->format, sizeof(info->format), "%.*s", (int)n, (const char *)val);
        else if (!strcmp(key, "SAVEDATA_BLOCKS") && n >= 4)
            memcpy(&info->blocks, val, n >= 8 ? 8 : 4);
        else if (!strcmp(key, "SYSTEM_BLOCKS") && n >= 4)
            memcpy(&info->system_blocks, val, n >= 8 ? 8 : 4);
        else if (!strcmp(key, "ACCOUNT_ID") && n >= 8)
            memcpy(&info->account_id, val, 8);
    }
    return 0;
}

int read_sfo_file(const char *path, uint8_t *buf, uint32_t cap) {
    int fd = open(path, O_RDONLY);
    if (fd < 0) return -1;
    struct stat st;
    int ok = fstat(fd, &st) == 0 && S_ISREG(st.st_mode) &&
             st.st_size >= 20 && (uint64_t)st.st_size <= cap;
    size_t total = 0, size = ok ? (size_t)st.st_size : 0;
    while (ok && total < size) {
        ssize_t n = read(fd, buf + total, size - total);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) { ok = 0; break; }
        total += (size_t)n;
    }
    if (close(fd) < 0) ok = 0;
    return (ok && sfo_bytes_valid(buf, total)) ? (int)total : -1;
}

static int parse_sfo_file(const char *path, sfo_info_t *info) {
    static uint8_t buf[0x8000];
    int n = read_sfo_file(path, buf, sizeof(buf));
    if (n <= 0) return -1;
    return parse_sfo_mem(buf, (size_t)n, info);
}

static int install_sfo_file(const char *path, const uint8_t *buf, uint32_t len) {
    if (!path || !sfo_bytes_valid(buf, len)) return -1;
    int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC, 0777);
    if (fd < 0) return -1;
    garlic_upload_t u = {.expected = len, .received = len, .crc = UINT32_C(0xffffffff)};
    uint8_t check[4096];
    garlic_upload_write(fd, buf, len, &u);
    if (garlic_upload_finish(fd, path, &u, check, sizeof(check)) < 0) return -1;
    fchmod(fd, 0777);
    return 0;
}

/* ── Native Mount / Unmount (NEVER copies back to original!) ───── */
int unmount_save(void) {
    if (!g_mounted) return 0;
    UmountOpt uopt;
    memset(&uopt, 0, sizeof(uopt));
    sceFsInitUmountSaveDataOpt(&uopt);
    int ret = sceFsUmountSaveData(&uopt, g_mount_point, 0, 0);
    if (ret < 0) {
        logprintf("[SaveGaragePS5] sceFsUmountSaveData failed: 0x%x\n", ret);
        return ret;
    }
    sync();
    g_mounted = 0;
    g_mounted_path[0] = 0;
    g_mount_point[0] = 0;
    g_local_copy[0] = 0;
    ps5param_clear_cache();
    g_image_fresh = 0;
    return 0;
}

int mount_by_path_at_checked(const char *path, const char *mount_point, int track, int require_key) {
    if (require_key) g_mount_error[0] = 0;
    if (track && g_mounted && unmount_save() < 0) return -12;
    if (track) { ps5param_clear_cache(); g_image_fresh = 0; }

    elevate_creds();

    uint8_t *data = malloc(0x100);
    if (!data) return -10;
    memset(data, 0, 0x100);
    uint8_t decrypted_key[0x20];
    memset(decrypted_key, 0, sizeof(decrypted_key));
    int key_ok = 0;

    int fd = open(path, O_RDONLY);
    if (fd < 0) {
        snprintf(g_mount_error, sizeof(g_mount_error), "Cannot open image (errno=%d)", errno);
        free(data);
        return -1;
    }
    int r = (int)pread(fd, data, 0x60, 0x800);
    close(fd);
    if (r != 0x60) {
        snprintf(g_mount_error, sizeof(g_mount_error), "Cannot read PS5 sealed key at 0x800");
        free(data);
        return -2;
    }
    int pfsmgr = open("/dev/pfsmgr", O_RDWR);
    if (pfsmgr < 0) {
        snprintf(g_mount_error, sizeof(g_mount_error), "Cannot open /dev/pfsmgr (errno=%d)", errno);
        free(data);
        return -3;
    }
    int iret = ioctl(pfsmgr, 0xc0845302, data);
    int kerr = errno;
    close(pfsmgr);
    if (iret >= 0) {
        memcpy(decrypted_key, data + 0x60, 0x20);
        key_ok = 1;
    } else if (require_key) {
        snprintf(g_mount_error, sizeof(g_mount_error), "pfsmgr key decrypt failed (ret=%d errno=%d)", iret, kerr);
    }
    free(data);

    if (!key_ok && require_key) return -11;

    recursive_mkdir(mount_point);
    MountOpt mopt;
    memset(&mopt, 0, sizeof(mopt));
    sceFsInitMountSaveDataOpt(&mopt);
    mopt.budgetid = "system";

    if (track) {
        ps5param_capture_for_image(path);
        save_key_cache_image(path);
    }

    signal(SIGPIPE, SIG_DFL);
    int ret = sceFsMountSaveData(&mopt, path, mount_point, decrypted_key);
    signal(SIGPIPE, SIG_IGN);

    if (ret >= 0) {
        if (track) {
            snprintf(g_mount_point, sizeof(g_mount_point), "%s", mount_point);
            snprintf(g_mounted_path, sizeof(g_mounted_path), "%s", path);
            g_local_copy[0] = 0;
            g_mounted = 1;
            g_image_fresh = require_key ? 1 : 0;
        }
        return 0;
    }
    if (track) ps5param_clear_cache();
    if (!g_mount_error[0])
        snprintf(g_mount_error, sizeof(g_mount_error), "sceFsMountSaveData failed: 0x%x (errno=%d)", ret, errno);
    return ret;
}

/* ── chives.json metadata & ownership collection ────────────────── */
static int chives_collect_ownership(const char *base, const char *relative, chives_geometry_t *g) {
    char directory[MAX_PATH_LEN];
    if (relative[0]) snprintf(directory, sizeof(directory), "%s/%s", base, relative);
    else snprintf(directory, sizeof(directory), "%s", base);
    DIR *d = opendir(directory);
    if (!d) return -1;
    struct dirent *ent;
    int result = 0;
    while ((ent = readdir(d))) {
        if (ent->d_name[0] == '.' && (!ent->d_name[1] || (ent->d_name[1] == '.' && !ent->d_name[2])))
            continue;
        char child[MAX_PATH_LEN], full[MAX_PATH_LEN];
        if (relative[0]) snprintf(child, sizeof(child), "%s/%s", relative, ent->d_name);
        else snprintf(child, sizeof(child), "%s", ent->d_name);
        if (!chives_path_safe(child) ||
            snprintf(full, sizeof(full), "%s/%s", directory, ent->d_name) >= (int)sizeof(full)) {
            result = -1; break;
        }
        struct stat st;
        if (lstat(full, &st) < 0 || g->ownership_count >= CHIVES_MAX_OWNERSHIP) {
            result = -1; break;
        }
        if (!S_ISREG(st.st_mode) && !S_ISDIR(st.st_mode)) continue;
        chives_ownership_t *entry = &g->ownership[g->ownership_count++];
        snprintf(entry->path, sizeof(entry->path), "%s", child);
        entry->uid = st.st_uid;
        entry->gid = st.st_gid;
        entry->mode = st.st_mode & 07777;
        if (S_ISDIR(st.st_mode) && chives_collect_ownership(base, child, g) < 0) {
            result = -1; break;
        }
    }
    closedir(d);
    return result;
}

static uint64_t chives_sfo_blocks_mem(const uint8_t *buf, size_t size, const char *field) {
    if (!sfo_bytes_valid(buf, size)) return 0;
    uint32_t keys, data, count;
    memcpy(&keys, buf + 8, 4); memcpy(&data, buf + 12, 4); memcpy(&count, buf + 16, 4);
    for (uint32_t i = 0; i < count; i++) {
        const uint8_t *e = buf + 20 + 16 * i;
        uint16_t k; uint32_t n, d;
        memcpy(&k, e, 2); memcpy(&n, e + 4, 4); memcpy(&d, e + 12, 4);
        if (!strcmp((const char *)buf + keys + k, field)) {
            if (n >= 8) return chives_le64(buf + data + d);
            if (n >= 4) return chives_le32(buf + data + d);
        }
    }
    return 0;
}

static int chives_export_json(const char *image, const char *mount, char *json, size_t cap) {
    chives_geometry_t g;
    if (chives_read_image(image, &g) < 0) return -1;
    char path[MAX_PATH_LEN], title[96], directory[768], format[96], name[512];
    sfo_info_t sfo = {0};
    uint64_t saved_blocks = 0, system_blocks = 0;
    snprintf(path, sizeof(path), "%s/sce_sys/param.sfo", mount);
    int real_sfo = ps5param_cached_for_mount(mount) && !strcmp(image, ps5param_cache_image());
    if (real_sfo) {
        parse_sfo_mem(ps5param_cache_data(), ps5param_cache_size(), &sfo);
        saved_blocks = chives_sfo_blocks_mem(ps5param_cache_data(), ps5param_cache_size(), "SAVEDATA_BLOCKS");
        system_blocks = chives_sfo_blocks_mem(ps5param_cache_data(), ps5param_cache_size(), "SYSTEM_BLOCKS");
    } else {
        static uint8_t sbuf[0x8000];
        int sn = read_sfo_file(path, sbuf, sizeof(sbuf));
        if (sn > 0) {
            parse_sfo_mem(sbuf, (size_t)sn, &sfo);
            saved_blocks = chives_sfo_blocks_mem(sbuf, (size_t)sn, "SAVEDATA_BLOCKS");
            system_blocks = chives_sfo_blocks_mem(sbuf, (size_t)sn, "SYSTEM_BLOCKS");
        }
    }
    chives_escape(sfo.title_id, title, sizeof(title));
    chives_escape(sfo.dir_name, directory, sizeof(directory));
    chives_escape(sfo.format, format, sizeof(format));
    chives_escape(g_encrypted_name, name, sizeof(name));

    garlic_key_capture_t candidate;
    char crypto[GARLIC_KEY_JSON_BYTES] = {0};
    int key_available = g_mounted
        ? save_key_cached_image(image, &candidate, &g.original_image_size_bytes)
        : (save_key_capture_image(image, &candidate, NULL) == 0);
    if (key_available && garlic_key_crypto_json(&candidate, crypto, sizeof(crypto)) < 0) {
        garlic_key_wipe(&candidate, sizeof(candidate));
        return -1;
    }
    garlic_key_wipe(&candidate, sizeof(candidate));
    if (chives_collect_ownership(mount, "", &g) < 0) return -1;

    int n = snprintf(json, cap,
        "{\n  \"schema_version\": 1,\n  \"platform\": \"PS5\",\n"
        "  \"title_id\": \"%s\",\n  \"save_directory\": \"%s\",\n"
        "  \"save_format\": \"%s\",\n  \"encrypted_name\": \"%s\",\n"
        "  \"original_image_size_bytes\": %llu,\n"
        "  \"pfs\": {\n    \"version\": %llu,\n    \"block_size_bytes\": %u,\n"
        "    \"block_count\": %llu,\n    \"mode_raw\": %u,\n"
        "    \"backup_header_count\": %u, \"fs_ext\": %u\n  },\n"
        "  \"sfo\": {\"savedata_blocks\": %llu, \"system_blocks\": %llu}%s%s\n}\n",
        title, directory, format, name,
        (unsigned long long)g.original_image_size_bytes, (unsigned long long)g.version,
        g.block_size_bytes, (unsigned long long)g.block_count, (unsigned)g.mode_raw,
        g.backup_header_count, g.fs_ext, (unsigned long long)saved_blocks,
        (unsigned long long)system_blocks, crypto[0] ? ",\n  \"crypto\": " : "", crypto);
    garlic_key_wipe(crypto, sizeof(crypto));
    if (n < 2 || (size_t)n >= cap || !g.ownership_count) return n;
    n -= 2;
    int w = snprintf(json + n, cap - (size_t)n, ",\n  \"ownership\": [\n");
    if (w < 0 || (size_t)w >= cap - (size_t)n) return -1;
    n += w;
    for (uint32_t i = 0; i < g.ownership_count; i++) {
        char esc[MAX_PATH_LEN * 2];
        chives_escape(g.ownership[i].path, esc, sizeof(esc));
        w = snprintf(json + n, cap - (size_t)n,
            "    {\"path\":\"%s\",\"uid\":%u,\"gid\":%u,\"mode\":%u}%s\n",
            esc, g.ownership[i].uid, g.ownership[i].gid, g.ownership[i].mode,
            i + 1 == g.ownership_count ? "" : ",");
        if (w < 0 || (size_t)w >= cap - (size_t)n) return -1;
        n += w;
    }
    w = snprintf(json + n, cap - (size_t)n, "  ]\n}\n");
    if (w < 0 || (size_t)w >= cap - (size_t)n) return -1;
    return n + w;
}

/* ── Socket / HTTP helpers ──────────────────────────────────────── */
static int send_all(int sock, const void *data, size_t size) {
    const uint8_t *p = (const uint8_t *)data;
    while (size) {
        ssize_t n = send(sock, p, size, 0);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) return -1;
        p += (size_t)n;
        size -= (size_t)n;
    }
    return 0;
}

static ssize_t recv_chunk(int sock, void *buf, size_t cap) {
    for (;;) {
        ssize_t n = recv(sock, buf, cap, 0);
        if (n < 0 && errno == EINTR) continue;
        return n;
    }
}

static void http_json(int sock, int status, const char *status_text, const char *json) {
    char hdr[512];
    size_t blen = strlen(json);
    int hlen = snprintf(hdr, sizeof(hdr),
        "HTTP/1.1 %d %s\r\n"
        "Content-Type: application/json; charset=utf-8\r\n"
        "Content-Length: %zu\r\n"
        "Connection: close\r\n\r\n",
        status, status_text, blen);
    send_all(sock, hdr, (size_t)hlen);
    send_all(sock, json, blen);
}

static void http_err(int sock, int status, const char *code, const char *msg) {
    char ec[128], em[768], out[1024];
    json_escape(code, ec, sizeof(ec));
    json_escape(msg, em, sizeof(em));
    snprintf(out, sizeof(out), "{\"ok\":false,\"error\":\"%s\",\"detail\":\"%s\"}", ec, em);
    http_json(sock, status, status == 400 ? "Bad Request" : (status == 404 ? "Not Found" : "Internal Server Error"), out);
}

static int query_param(const char *url, const char *key, char *out, size_t cap) {
    const char *q = strchr(url, '?');
    if (!q) return -1;
    q++;
    size_t klen = strlen(key);
    while (*q) {
        const char *amp = strchr(q, '&');
        size_t part_len = amp ? (size_t)(amp - q) : strlen(q);
        if (part_len > klen + 1 && strncmp(q, key, klen) == 0 && q[klen] == '=') {
            const char *val = q + klen + 1;
            size_t vlen = part_len - (klen + 1);
            size_t w = 0;
            for (size_t i = 0; i < vlen && w + 1 < cap; i++) {
                if (val[i] == '%' && i + 2 < vlen &&
                    isxdigit((unsigned char)val[i + 1]) && isxdigit((unsigned char)val[i + 2])) {
                    char hx[3] = {val[i + 1], val[i + 2], 0};
                    out[w++] = (char)strtol(hx, NULL, 16);
                    i += 2;
                } else if (val[i] == '+') {
                    out[w++] = ' ';
                } else {
                    out[w++] = val[i];
                }
            }
            out[w] = 0;
            return 0;
        }
        if (!amp) break;
        q = amp + 1;
    }
    return -1;
}

/* ── ZIP writer for /api/jb/pull ────────────────────────────────── */
typedef struct { char name[512]; uint32_t crc; uint32_t size; uint32_t offset; } zip_entry_t;

static void collect_files(const char *base, const char *prefix, zip_entry_t *entries, int *count) {
    char dirpath[MAX_PATH_LEN];
    if (prefix[0]) snprintf(dirpath, sizeof(dirpath), "%s/%s", base, prefix);
    else snprintf(dirpath, sizeof(dirpath), "%s", base);
    DIR *d = opendir(dirpath);
    if (!d) return;
    struct dirent *ent;
    while ((ent = readdir(d)) && *count < MAX_ZIP_ENTRIES) {
        if (ent->d_name[0] == '.') continue;
        char rel[MAX_PATH_LEN], full[MAX_PATH_LEN];
        if (prefix[0]) snprintf(rel, sizeof(rel), "%s/%s", prefix, ent->d_name);
        else snprintf(rel, sizeof(rel), "%s", ent->d_name);
        snprintf(full, sizeof(full), "%s/%s", base, rel);
        struct stat st;
        if (stat(full, &st) < 0) continue;
        if (S_ISDIR(st.st_mode)) {
            collect_files(base, rel, entries, count);
        } else if (S_ISREG(st.st_mode)) {
            zip_entry_t *e = &entries[*count];
            snprintf(e->name, sizeof(e->name), "%s", rel);
            e->size = (uint32_t)st.st_size;
            e->crc = 0;
            e->offset = 0;
            (*count)++;
        }
    }
    closedir(d);
}

static int send_bundle_zip(int sock, const char *mount, const char *work_img, const char *metadata) {
    zip_entry_t *entries = calloc((size_t)(MAX_ZIP_ENTRIES + 8), sizeof(zip_entry_t));
    if (!entries) return -1;
    int count = 0;
    collect_files(mount, "", entries, &count);

    int real_sfo = ps5param_cached_for_mount(mount);
    if (real_sfo) {
        int found = 0;
        for (int i = 0; i < count; i++) {
            if (ps5param_is_sfo_name(entries[i].name)) found = 1;
        }
        if (!found) {
            snprintf(entries[count].name, sizeof(entries[count].name), "sce_sys/param.sfo");
            entries[count++].size = ps5param_cache_size();
        }
    }
    if (metadata) {
        for (int i = 0; i < count; i++) {
            if (chives_is_sidecar(entries[i].name)) entries[i--] = entries[--count];
        }
        snprintf(entries[count].name, sizeof(entries[count].name), "chives.json");
        entries[count++].size = (uint32_t)strlen(metadata);
    }

    uint8_t original_key[32] = {0};
    char original_size[32] = {0};
    int has_ps5image = 0;
    if (real_sfo && work_img && work_img[0]) {
        struct stat st;
        garlic_key_capture_t cand;
        uint64_t isz = 0;
        int kr = stat(work_img, &st) == 0 ? save_key_capture_image(work_img, &cand, &isz) : -1;
        if (!kr || kr == GARLIC_KEY_ERR_EMPTY) {
            snprintf(original_size, sizeof(original_size), "%lld", (long long)st.st_size);
            for (int i = 0; i < 32; i++) {
                char hx[3] = {cand.unwrapped_key_hex[i * 2], cand.unwrapped_key_hex[i * 2 + 1], 0};
                original_key[i] = (uint8_t)strtol(hx, NULL, 16);
            }
            garlic_key_wipe(&cand, sizeof(cand));
            snprintf(entries[count].name, sizeof(entries[count].name), "PS5IMAGE");
            entries[count++].size = (uint32_t)st.st_size;
            snprintf(entries[count].name, sizeof(entries[count].name), "PS5KEY");
            entries[count++].size = sizeof(original_key);
            snprintf(entries[count].name, sizeof(entries[count].name), "PS5PARAM_SIZE");
            entries[count++].size = (uint32_t)strlen(original_size);
            has_ps5image = 1;
        }
    }

    const char *hdr = "HTTP/1.1 200 OK\r\nContent-Type: application/zip\r\nConnection: close\r\n\r\n";
    if (send_all(sock, hdr, strlen(hdr)) < 0) { free(entries); return -1; }

    uint32_t offset = 0;
    for (int i = 0; i < count; i++) {
        zip_entry_t *e = &entries[i];
        e->offset = offset;
        uint16_t nlen = (uint16_t)strlen(e->name);
        uint8_t *fdata = NULL;

        if (metadata && chives_is_sidecar(e->name)) {
            fdata = malloc(e->size);
            if (fdata) memcpy(fdata, metadata, e->size);
        } else if (real_sfo && ps5param_is_sfo_name(e->name)) {
            e->size = ps5param_cache_size();
            fdata = malloc(e->size);
            if (fdata) memcpy(fdata, ps5param_cache_data(), e->size);
        } else if (has_ps5image && !strcmp(e->name, "PS5KEY")) {
            fdata = malloc(sizeof(original_key));
            if (fdata) memcpy(fdata, original_key, sizeof(original_key));
        } else if (has_ps5image && !strcmp(e->name, "PS5PARAM_SIZE")) {
            fdata = malloc(e->size);
            if (fdata) memcpy(fdata, original_size, e->size);
        } else {
            char full[MAX_PATH_LEN];
            if (has_ps5image && !strcmp(e->name, "PS5IMAGE"))
                snprintf(full, sizeof(full), "%s", work_img);
            else
                snprintf(full, sizeof(full), "%s/%s", mount, e->name);
            int fd = open(full, O_RDONLY);
            if (fd >= 0 && e->size > 0) {
                fdata = malloc(e->size);
                if (fdata) {
                    size_t got = 0;
                    while (got < e->size) {
                        ssize_t nr = read(fd, fdata + got, e->size - got);
                        if (nr < 0 && errno == EINTR) continue;
                        if (nr <= 0) break;
                        got += (size_t)nr;
                    }
                    if (got != e->size) { free(fdata); fdata = NULL; }
                }
                close(fd);
            } else if (fd >= 0) {
                close(fd);
            }
        }
        if (e->size && !fdata) { free(entries); return -1; }
        e->crc = fdata ? calc_crc(fdata, e->size) : 0;

        uint8_t lh[30];
        memset(lh, 0, sizeof(lh));
        lh[0] = 0x50; lh[1] = 0x4b; lh[2] = 0x03; lh[3] = 0x04;
        lh[4] = 20;
        memcpy(lh + 14, &e->crc, 4);
        memcpy(lh + 18, &e->size, 4);
        memcpy(lh + 22, &e->size, 4);
        memcpy(lh + 26, &nlen, 2);
        if (send_all(sock, lh, 30) < 0 || send_all(sock, e->name, nlen) < 0 ||
            (fdata && send_all(sock, fdata, e->size) < 0)) {
            free(fdata); free(entries); return -1;
        }
        free(fdata);
        offset += 30u + nlen + e->size;
    }

    uint32_t cd_offset = offset;
    for (int i = 0; i < count; i++) {
        zip_entry_t *e = &entries[i];
        uint16_t nlen = (uint16_t)strlen(e->name);
        uint8_t cd[46];
        memset(cd, 0, sizeof(cd));
        cd[0] = 0x50; cd[1] = 0x4b; cd[2] = 0x01; cd[3] = 0x02;
        cd[4] = 20; cd[6] = 20;
        memcpy(cd + 16, &e->crc, 4);
        memcpy(cd + 20, &e->size, 4);
        memcpy(cd + 24, &e->size, 4);
        memcpy(cd + 28, &nlen, 2);
        memcpy(cd + 42, &e->offset, 4);
        if (send_all(sock, cd, 46) < 0 || send_all(sock, e->name, nlen) < 0) {
            free(entries); return -1;
        }
        offset += 46u + nlen;
    }

    uint32_t cd_size = offset - cd_offset;
    uint16_t cnt16 = (uint16_t)count;
    uint8_t eocd[22];
    memset(eocd, 0, sizeof(eocd));
    eocd[0] = 0x50; eocd[1] = 0x4b; eocd[2] = 0x05; eocd[3] = 0x06;
    memcpy(eocd + 8, &cnt16, 2);
    memcpy(eocd + 10, &cnt16, 2);
    memcpy(eocd + 12, &cd_size, 4);
    memcpy(eocd + 16, &cd_offset, 4);
    send_all(sock, eocd, sizeof(eocd));
    free(entries);
    return 0;
}

/* ── PFS rebuild helpers (from garlic-savemgr) ──────────────────── */
typedef struct { uid_t uid; gid_t gid; mode_t mode; } pfs_metadata_t;

static pfs_metadata_t pfs_metadata_for_path(const char *relpath) {
    pfs_metadata_t m = {.uid = 1, .gid = 0, .mode = 0777};
    const char *base = strrchr(relpath, '/');
    base = base ? base + 1 : relpath;
    if (!strcmp(base, "memory.dat") ||
        (!strncmp(relpath, "sce_sys", 7) && (relpath[7] == '/' || !relpath[7])))
        m.uid = 0;
    if (g_pfs_geometry_valid) {
        for (uint32_t i = 0; i < g_pfs_geometry.ownership_count; i++) {
            if (!strcmp(relpath, g_pfs_geometry.ownership[i].path)) {
                m.uid = g_pfs_geometry.ownership[i].uid;
                m.gid = g_pfs_geometry.ownership[i].gid;
                m.mode = g_pfs_geometry.ownership[i].mode;
                break;
            }
        }
    }
    return m;
}

static void pfs_chown_parents(const char *dest, const char *name, pfs_metadata_t meta) {
    char path[MAX_PATH_LEN];
    if (snprintf(path, sizeof(path), "%s/%s", dest, name) >= (int)sizeof(path)) return;
    for (char *p = path + strlen(dest) + 1; *p; p++) {
        if (*p != '/') continue;
        *p = 0;
        mkdir(path, meta.mode);
        chown(path, meta.uid, meta.gid);
        *p = '/';
    }
}

static int chives_info_geometry(const sfo_info_t *info, chives_geometry_t *g) {
    if (!info->blocks || info->system_blocks > UINT64_MAX - info->blocks) return -1;
    memset(g, 0, sizeof(*g));
    g->version = 2;
    g->block_size_bytes = 65536;
    g->block_count = info->blocks + info->system_blocks;
    g->original_image_size_bytes = g->block_count * (uint64_t)g->block_size_bytes;
    g->backup_header_count = 1;
    g->mode_raw = 0x000d;
    g->has_fs_ext = 1;
    g->fs_ext = (uint32_t)info->system_blocks;
    return chives_geometry_valid(g) ? 0 : -1;
}

static int chives_zip_geometry(const uint8_t *data, size_t len, chives_geometry_t *g) {
    size_t off = 0, sz;
    int found = 0, image_found = 0, entries = 0, ret;
    const uint8_t *payload;
    char name[MAX_PATH_LEN];
    chives_geometry_t image = {0};
    while ((ret = chives_zip_next(data, len, &off, name, sizeof(name), &payload, &sz)) > 0) {
        entries++;
        const char *base = strrchr(name, '/');
        base = base ? base + 1 : name;
        if (chives_is_sidecar(name)) {
            if (found || chives_parse((const char *)payload, sz, g) < 0) return -1;
            found = 1;
        } else if (!strcmp(base, "PS5IMAGE")) {
            chives_geometry_t cand;
            if (chives_from_header(payload, sz, sz, &cand) < 0) return -1;
            if (image_found && memcmp(&image, &cand, sizeof(image))) return -1;
            image = cand;
            image_found = 1;
        }
    }
    if (ret < 0 || !entries) return -1;
    if (found && image_found) {
        snprintf(image.encrypted_name, sizeof(image.encrypted_name), "%s", g->encrypted_name);
        image.ownership_count = g->ownership_count;
        memcpy(image.ownership, g->ownership, sizeof(image.ownership));
        if (memcmp(g, &image, sizeof(image))) return -1;
    }
    if (!found && image_found) *g = image;
    if (!found && !image_found) {
        off = 0;
        while ((ret = chives_zip_next(data, len, &off, name, sizeof(name), &payload, &sz)) > 0) {
            const char *base = strrchr(name, '/');
            base = base ? base + 1 : name;
            if (strcmp(base, "param.sfo")) continue;
            sfo_info_t info;
            if (parse_sfo_mem(payload, sz, &info) < 0) return -1;
            return chives_info_geometry(&info, g) == 0 ? 1 : -1;
        }
    }
    return found || image_found;
}

static int chives_zip_physical_sfo(const uint8_t *data, size_t len, const chives_geometry_t *geometry) {
    size_t off = 0, size;
    const uint8_t *payload;
    char name[MAX_PATH_LEN];
    while (chives_zip_next(data, len, &off, name, sizeof(name), &payload, &size) > 0) {
        const char *base = strrchr(name, '/');
        base = base ? base + 1 : name;
        if (!strcmp(base, "param.sfo") && garlic_legacy_sfo_matches(geometry, payload, size))
            return 1;
    }
    return 0;
}

static int chives_zip_write_original_image(const uint8_t *data, size_t len, const char *path, uint64_t expected_size) {
    size_t off = 0, size;
    const uint8_t *payload;
    char name[MAX_PATH_LEN];
    while (chives_zip_next(data, len, &off, name, sizeof(name), &payload, &size) > 0) {
        const char *base = strrchr(name, '/');
        base = base ? base + 1 : name;
        if (strcmp(base, "PS5IMAGE")) continue;
        if (size != expected_size) return -1;
        int fd = open(path, O_CREAT | O_WRONLY | O_TRUNC, 0777);
        if (fd < 0) return -1;
        size_t done = 0;
        while (done < size) {
            ssize_t w = write(fd, payload + done, size - done);
            if (w <= 0) { close(fd); return -1; }
            done += (size_t)w;
        }
        return close(fd) < 0 ? -1 : 1;
    }
    return 0;
}

static int extract_zip_into_mount(const char *dest, const uint8_t *data, size_t len) {
    static const char sfo_suffix[] = "sce_sys/param.sfo";
    size_t off = 0, size, prefix_len = 0, sfo_size = 0;
    const uint8_t *payload, *sfo_payload = NULL;
    char name[MAX_PATH_LEN], prefix[MAX_PATH_LEN], sfo_name[MAX_PATH_LEN];
    int count = 0, ret, sfo_entries = 0, sfo_written = 0;
    while ((ret = chives_zip_next(data, len, &off, name, sizeof(name), &payload, &size)) > 0) {
        size_t nlen = strlen(name), slen = sizeof(sfo_suffix) - 1;
        if (nlen >= slen && !strcmp(name + nlen - slen, sfo_suffix) &&
            (nlen == slen || name[nlen - slen - 1] == '/')) {
            if (sfo_entries && (strcmp(name, sfo_name) || size != sfo_size || memcmp(payload, sfo_payload, size)))
                return -1;
            if (!sfo_entries) {
                snprintf(sfo_name, sizeof(sfo_name), "%s", name);
                sfo_payload = payload; sfo_size = size;
            }
            sfo_entries++;
            prefix_len = nlen - slen;
            memcpy(prefix, name, prefix_len);
            prefix[prefix_len] = 0;
        }
    }
    if (ret < 0) return -1;

    off = 0;
    while ((ret = chives_zip_next(data, len, &off, name, sizeof(name), &payload, &size)) > 0) {
        const char *base = strrchr(name, '/');
        base = base ? base + 1 : name;
        if (chives_is_sidecar(name) || !strcmp(base, "PS5PARAM") ||
            !strcmp(base, "PS5PARAM_SIZE") || !strcmp(base, "PS5KEY") || !strcmp(base, "PS5IMAGE"))
            continue;
        if (!size) continue;
        if (ps5param_cached_for_mount(dest) && !strcmp(name, sfo_name)) continue;
        if (sfo_entries && !strcmp(name, sfo_name) && sfo_written++) continue;
        if (prefix_len) {
            if (strncmp(name, prefix, prefix_len)) return -1;
            memmove(name, name + prefix_len, strlen(name + prefix_len) + 1);
            if (!name[0]) continue;
        }
        pfs_metadata_t meta = pfs_metadata_for_path(name);
        char path[MAX_PATH_LEN];
        if (snprintf(path, sizeof(path), "%s/%s", dest, name) >= (int)sizeof(path)) return -1;
        pfs_chown_parents(dest, name, meta);
        if (name[strlen(name) - 1] == '/') {
            chown(path, meta.uid, meta.gid);
            chmod(path, meta.mode);
            continue;
        }
        int fd = open(path, O_CREAT | O_WRONLY | O_TRUNC, 0777);
        if (fd < 0) return -1;
        size_t done = 0;
        while (done < size) {
            ssize_t w = write(fd, payload + done, size - done);
            if (w <= 0) { close(fd); return -1; }
            done += (size_t)w;
        }
        if (fchown(fd, meta.uid, meta.gid) < 0 || fchmod(fd, meta.mode) < 0) { close(fd); return -1; }
        if (close(fd) < 0) return -1;
        count++;
    }
    return ret < 0 ? -1 : count;
}

static int restore_legacy_sfo_from_zip(const uint8_t *data, size_t len, const char *mount) {
    char root_sfo[MAX_PATH_LEN];
    snprintf(root_sfo, sizeof(root_sfo), "%s/sce_sys/param.sfo", mount);
    int fd = open(root_sfo, O_RDONLY);
    if (fd < 0) return 0;
    int zero = 1;
    uint8_t check[4096];
    ssize_t n;
    while ((n = read(fd, check, sizeof(check))) > 0)
        for (ssize_t i = 0; i < n; i++) if (check[i]) { zero = 0; break; }
    close(fd);
    if (!zero) return 0;

    size_t off = 0, size;
    const uint8_t *payload;
    char name[MAX_PATH_LEN];
    const char *temp = TMP_DIR "/_ps5image_legacy";
    while (chives_zip_next(data, len, &off, name, sizeof(name), &payload, &size) > 0) {
        const char *base = strrchr(name, '/');
        base = base ? base + 1 : name;
        if (strcmp(base, "PS5IMAGE")) continue;
        int out = open(temp, O_CREAT | O_WRONLY | O_TRUNC, 0755);
        if (out < 0) return -1;
        size_t done = 0;
        while (done < size) {
            ssize_t w = write(out, payload + done, size - done);
            if (w <= 0) { close(out); unlink(temp); return -1; }
            done += (size_t)w;
        }
        if (close(out) < 0) { unlink(temp); return -1; }
        static uint8_t sfo[0x8000];
        int sfo_sz = ps5param_read_sfo(temp, sfo, sizeof(sfo));
        unlink(temp);
        return sfo_sz > 0 ? install_sfo_file(root_sfo, sfo, (uint32_t)sfo_sz) : -1;
    }
    return 0;
}

/* ── Route handlers ─────────────────────────────────────────────── */
static void handle_health(int sock) {
    int fg_uid = 0;
    sceUserServiceGetForegroundUser(&fg_uid);
    char out[256];
    snprintf(out, sizeof(out),
        "{\"ok\":true,\"service\":\"vicecustom-jb-ps5\",\"protocol\":\"vice-jb-v1\",\"version\":\"" JB_PAYLOAD_VERSION "\","
        "\"pprCreate\":%s,\"foregroundUser\":\"%x\"}",
        g_pprCreate ? "true" : "false", (uint32_t)fg_uid);
    http_json(sock, 200, "OK", out);
}

static void handle_saves(int sock) {
    size_t cap = 65536;
    char *json = malloc(cap);
    if (!json) { http_err(sock, 500, "oom", "Out of memory"); return; }
    size_t pos = (size_t)snprintf(json, cap, "{\"ok\":true,\"saves\":[");
    int first = 1;

    DIR *home = opendir("/user/home");
    if (home) {
        struct dirent *ue;
        while ((ue = readdir(home))) {
            if (ue->d_name[0] == '.') continue;
            char prospero[MAX_PATH_LEN];
            snprintf(prospero, sizeof(prospero), "/user/home/%s/savedata_prospero", ue->d_name);
            DIR *pd = opendir(prospero);
            if (!pd) continue;
            struct dirent *te;
            while ((te = readdir(pd))) {
                if (te->d_name[0] == '.') continue;
                char tpath[MAX_PATH_LEN];
                snprintf(tpath, sizeof(tpath), "%s/%s", prospero, te->d_name);
                struct stat tst;
                if (stat(tpath, &tst) < 0 || !S_ISDIR(tst.st_mode)) continue;
                DIR *sd = opendir(tpath);
                if (!sd) continue;
                struct dirent *se;
                while ((se = readdir(sd))) {
                    if (strncmp(se->d_name, "sdimg_", 6) != 0) continue;
                    char fpath[MAX_PATH_LEN];
                    snprintf(fpath, sizeof(fpath), "%s/%s", tpath, se->d_name);
                    struct stat fst;
                    if (stat(fpath, &fst) < 0 || !S_ISREG(fst.st_mode)) continue;
                    uint8_t hdr = 0;
                    int hfd = open(fpath, O_RDONLY);
                    if (hfd >= 0) { pread(hfd, &hdr, 1, 0); close(hfd); }
                    if (hdr == 0x01) continue; /* PS5 saves only */

                    int is_auto = !strcmp(se->d_name, "sdimg_sce_sdmemory");
                    int is_story = is_auto || (strncmp(se->d_name, "sdimg_SAVEDATASARC", 18) == 0 && strlen(se->d_name) == 22);
                    char eu[64], et[64], en[256], ep[MAX_PATH_LEN * 2];
                    json_escape(ue->d_name, eu, sizeof(eu));
                    json_escape(te->d_name, et, sizeof(et));
                    json_escape(se->d_name, en, sizeof(en));
                    json_escape(fpath, ep, sizeof(ep));
                    if (pos + 2048 >= cap) {
                        cap *= 2;
                        char *nb = realloc(json, cap);
                        if (!nb) { free(json); closedir(sd); closedir(pd); closedir(home); http_err(sock, 500, "oom", "OOM"); return; }
                        json = nb;
                    }
                    pos += (size_t)snprintf(json + pos, cap - pos,
                        "%s{\"uid\":\"%s\",\"titleId\":\"%s\",\"saveName\":\"%s\",\"path\":\"%s\","
                        "\"size\":%lld,\"mtime\":%lld,\"isAutosave\":%s,\"isStory\":%s}",
                        first ? "" : ",", eu, et, en, ep,
                        (long long)fst.st_size, (long long)fst.st_mtime,
                        is_auto ? "true" : "false", is_story ? "true" : "false");
                    first = 0;
                }
                closedir(sd);
            }
            closedir(pd);
        }
        closedir(home);
    }
    snprintf(json + pos, cap - pos, "]}");
    http_json(sock, 200, "OK", json);
    free(json);
}

static void handle_raw(int sock, const char *url) {
    char path[MAX_PATH_LEN], uid[64], title[64], sname[256];
    if (query_param(url, "path", path, sizeof(path)) < 0 ||
        parse_ps5_save_path(path, uid, sizeof(uid), title, sizeof(title), sname, sizeof(sname)) < 0) {
        http_err(sock, 400, "bad_path", "Invalid PS5 save path");
        return;
    }
    struct stat st;
    int fd = open(path, O_RDONLY);
    if (fd < 0 || fstat(fd, &st) < 0 || !S_ISREG(st.st_mode)) {
        if (fd >= 0) close(fd);
        http_err(sock, 404, "not_found", "Save image not found");
        return;
    }
    char hdr[512];
    int hlen = snprintf(hdr, sizeof(hdr),
        "HTTP/1.1 200 OK\r\nContent-Type: application/octet-stream\r\n"
        "Content-Length: %lld\r\nConnection: close\r\n\r\n", (long long)st.st_size);
    send_all(sock, hdr, (size_t)hlen);
    char *buf = malloc(IO_BUF_SIZE);
    if (buf) {
        ssize_t nr;
        while ((nr = read(fd, buf, IO_BUF_SIZE)) > 0) {
            if (send_all(sock, buf, (size_t)nr) < 0) break;
        }
        free(buf);
    }
    close(fd);
}

static void handle_pull(int sock, const char *url) {
    char path[MAX_PATH_LEN], uid[64], title[64], sname[256];
    if (query_param(url, "path", path, sizeof(path)) < 0 ||
        parse_ps5_save_path(path, uid, sizeof(uid), title, sizeof(title), sname, sizeof(sname)) < 0) {
        http_err(sock, 400, "bad_path", "Invalid PS5 save path");
        return;
    }
    pthread_mutex_lock(&g_mtx);
    if (g_mounted) unmount_save();
    recursive_mkdir(TMP_DIR);
    char work_img[MAX_PATH_LEN];
    snprintf(work_img, sizeof(work_img), "%s/pull_%s", TMP_DIR, sname);
    unlink(work_img);
    if (copy_file(path, work_img, 0755) < 0) {
        pthread_mutex_unlock(&g_mtx);
        http_err(sock, 500, "copy_failed", strerror(errno));
        return;
    }
    snprintf(g_encrypted_name, sizeof(g_encrypted_name), "%s", sname);
    int mret = mount_by_path_at_checked(work_img, MOUNT_DIR, 1, 0);
    if (mret < 0) {
        unlink(work_img);
        pthread_mutex_unlock(&g_mtx);
        http_err(sock, 500, "mount_failed", g_mount_error[0] ? g_mount_error : "Mount failed");
        return;
    }
    char metadata[CHIVES_MAX_JSON];
    const char *exp_meta = NULL;
    int mlen = chives_export_json(work_img, MOUNT_DIR, metadata, sizeof(metadata));
    if (mlen < 0) {
        unmount_save();
        unlink(work_img);
        pthread_mutex_unlock(&g_mtx);
        http_err(sock, 500, "geometry_failed", "Cannot read PFS geometry");
        return;
    }
    if (mlen > 0) exp_meta = metadata;

    send_bundle_zip(sock, MOUNT_DIR, work_img, exp_meta);
    unmount_save();
    unlink(work_img);
    pthread_mutex_unlock(&g_mtx);
}

static void format_timestamp(char *out, size_t cap) {
    time_t now = time(NULL);
    struct tm tm_now;
    gmtime_r(&now, &tm_now);
    snprintf(out, cap, "%04d%02d%02d-%02d%02d%02d",
        tm_now.tm_year + 1900, tm_now.tm_mon + 1, tm_now.tm_mday,
        tm_now.tm_hour, tm_now.tm_min, tm_now.tm_sec);
}

static void handle_push(int sock, const char *url, const char *req, size_t hdr_bytes, size_t total_in_buf) {
    char confirm[16] = {0};
    if (query_param(url, "confirm_overwrite", confirm, sizeof(confirm)) < 0 || strcmp(confirm, "1") != 0) {
        http_err(sock, 400, "overwrite_not_confirmed", "Explicit confirm_overwrite=1 required before modifying any console save");
        return;
    }
    char path[MAX_PATH_LEN], uid[64], title[64], sname[256];
    if (query_param(url, "path", path, sizeof(path)) < 0 ||
        parse_ps5_save_path(path, uid, sizeof(uid), title, sizeof(title), sname, sizeof(sname)) < 0) {
        http_err(sock, 400, "bad_path", "Invalid PS5 save path");
        return;
    }

    char *cl_hdr = strcasestr(req, "Content-Length:");
    size_t clen = cl_hdr ? strtoul(cl_hdr + 15, NULL, 10) : 0;
    if (clen == 0 || clen > MAX_ZIP_UPLOAD) {
        http_err(sock, 400, "bad_size", "Invalid ZIP upload size");
        return;
    }
    uint8_t *zip_data = malloc(clen);
    if (!zip_data) { http_err(sock, 500, "oom", "Out of memory"); return; }
    size_t body_in = total_in_buf > hdr_bytes ? total_in_buf - hdr_bytes : 0;
    if (body_in > clen) body_in = clen;
    if (body_in) memcpy(zip_data, req + hdr_bytes, body_in);
    size_t received = body_in;
    while (received < clen) {
        ssize_t r = recv_chunk(sock, zip_data + received, clen - received);
        if (r <= 0) break;
        received += (size_t)r;
    }
    if (received != clen) {
        free(zip_data);
        http_err(sock, 400, "truncated", "Incomplete ZIP upload");
        return;
    }

    pthread_mutex_lock(&g_mtx);
    elevate_creds();

    chives_geometry_t original;
    int preserve_geo = chives_zip_geometry(zip_data, received, &original);
    if (preserve_geo <= 0 || original.is_ps4) {
        free(zip_data);
        pthread_mutex_unlock(&g_mtx);
        http_err(sock, 400, "bad_zip", "Invalid ZIP or missing PS5 PFS geometry");
        return;
    }
    g_pfs_geometry = original;
    g_pfs_geometry_valid = 1;
    snprintf(g_encrypted_name, sizeof(g_encrypted_name), "%s", sname);
    uint64_t img_size = original.block_count * (uint64_t)original.block_size_bytes;

    /* Mandatory pre-overwrite backup on PS5 */
    char backup_path[MAX_PATH_LEN] = {0};
    struct stat exist_st;
    if (stat(path, &exist_st) == 0 && S_ISREG(exist_st.st_mode)) {
        char ts[32], bdir[MAX_PATH_LEN];
        format_timestamp(ts, sizeof(ts));
        snprintf(bdir, sizeof(bdir), "%s/%s/%s", BACKUP_DIR, uid, title);
        recursive_mkdir(bdir);
        snprintf(backup_path, sizeof(backup_path), "%s/%s_prewrite_%s.img", bdir, sname, ts);
        if (copy_file(path, backup_path, 0644) < 0) {
            free(zip_data);
            pthread_mutex_unlock(&g_mtx);
            http_err(sock, 500, "backup_failed", "Mandatory pre-overwrite backup failed; original untouched");
            return;
        }
    }

    if (g_mounted && unmount_save() < 0) {
        free(zip_data);
        pthread_mutex_unlock(&g_mtx);
        http_err(sock, 500, "busy", "Failed to release previous mount");
        return;
    }

    recursive_mkdir(TMP_DIR);
    char tmp_img[MAX_PATH_LEN];
    snprintf(tmp_img, sizeof(tmp_img), "%s/push_rebuilt.img", TMP_DIR);
    unlink(tmp_img);

    int native_alloc = chives_zip_physical_sfo(zip_data, received, &original);
    int reuse_cow = 0;
    if (original.fs_ext) {
        reuse_cow = chives_zip_write_original_image(zip_data, received, tmp_img, img_size);
        if (reuse_cow <= 0) {
            free(zip_data); unlink(tmp_img);
            pthread_mutex_unlock(&g_mtx);
            http_err(sock, 400, "missing_ps5image", "CoW rebuild requires PS5IMAGE in bundle");
            return;
        }
    } else {
        int imgfd = open(tmp_img, O_CREAT | O_TRUNC | O_RDWR, 0777);
        if (imgfd < 0) {
            free(zip_data);
            pthread_mutex_unlock(&g_mtx);
            http_err(sock, 500, "create_failed", "Cannot create temporary PFS image");
            return;
        }
        int aret = sceFsUfsAllocateSaveData(imgfd, img_size, native_alloc ? 0x80 : 0, NULL);
        if (aret < 0 && native_alloc) {
            close(imgfd); free(zip_data); unlink(tmp_img);
            pthread_mutex_unlock(&g_mtx);
            http_err(sock, 500, "alloc_failed", "Native PS5 allocation failed");
            return;
        }
        if (aret < 0 && ftruncate(imgfd, (off_t)img_size) < 0) {
            close(imgfd); free(zip_data); unlink(tmp_img);
            pthread_mutex_unlock(&g_mtx);
            http_err(sock, 500, "alloc_failed", "Cannot size temporary PFS image");
            return;
        }
        close(imgfd);

        CreateOpt copt;
        memset(&copt, 0, sizeof(copt));
        sceFsInitCreatePfsSaveDataOpt(&copt);
        copt.blockSize = (int)original.block_size_bytes;
        copt.flags[1] = native_alloc ? 0 : 0x02;
        if (chives_ppr_create(&copt, tmp_img, img_size, &original, native_alloc) < 0 ||
            chives_verify_created(tmp_img, &original) < 0) {
            free(zip_data); unlink(tmp_img);
            pthread_mutex_unlock(&g_mtx);
            http_err(sock, 500, "format_failed", "PFS format/geometry check failed");
            return;
        }
    }

    if (mount_by_path_at_checked(tmp_img, MOUNT_DIR, 1, 1) < 0) {
        free(zip_data); unlink(tmp_img);
        pthread_mutex_unlock(&g_mtx);
        http_err(sock, 500, "mount_failed", g_mount_error[0] ? g_mount_error : "Rebuilt image mount failed");
        return;
    }

    int files = extract_zip_into_mount(MOUNT_DIR, zip_data, received);
    if (files >= 0 && restore_legacy_sfo_from_zip(zip_data, received, MOUNT_DIR) < 0)
        files = -1;
    free(zip_data);
    if (files < 0) {
        unmount_save(); unlink(tmp_img);
        pthread_mutex_unlock(&g_mtx);
        http_err(sock, 500, "extract_failed", "Failed writing save files into mounted PFS");
        return;
    }
    sync();

    /* Optional Account ID patch */
    char aid_hex[32] = {0};
    if (query_param(url, "aid", aid_hex, sizeof(aid_hex)) == 0 && strlen(aid_hex) == 16) {
        uint8_t new_aid[8];
        if (sfo_account_from_hex(aid_hex, new_aid) == 0) {
            if (original.fs_ext && ps5param_cached_for_mount(MOUNT_DIR)) {
                const char *tf = TMP_DIR "/_sfo_patch";
                int sfd = open(tf, O_CREAT | O_WRONLY | O_TRUNC, 0755);
                if (sfd >= 0) {
                    write(sfd, ps5param_cache_data(), ps5param_cache_size());
                    close(sfd);
                    if (patch_sfo_account(tf, new_aid, NULL) == 0) {
                        static uint8_t up[0x8000];
                        int rfd = open(tf, O_RDONLY);
                        ssize_t rn = rfd >= 0 ? read(rfd, up, sizeof(up)) : -1;
                        if (rfd >= 0) close(rfd);
                        if (rn == (ssize_t)ps5param_cache_size())
                            ps5param_cache_replace(up, (uint32_t)rn);
                    }
                    unlink(tf);
                }
            } else {
                char sfo_p[MAX_PATH_LEN];
                snprintf(sfo_p, sizeof(sfo_p), "%s/sce_sys/param.sfo", MOUNT_DIR);
                patch_sfo_account(sfo_p, new_aid, NULL);
            }
        }
    }

    int fresh = g_image_fresh;
    static uint8_t final_sfo[0x8000];
    uint32_t final_sfo_len = 0;
    if (original.fs_ext && ps5param_cached_for_mount(MOUNT_DIR)) {
        final_sfo_len = ps5param_cache_size();
        memcpy(final_sfo, ps5param_cache_data(), final_sfo_len);
    } else {
        char sfo_p[MAX_PATH_LEN];
        snprintf(sfo_p, sizeof(sfo_p), "%s/sce_sys/param.sfo", MOUNT_DIR);
        int sn = read_sfo_file(sfo_p, final_sfo, sizeof(final_sfo) - 20);
        if (sn > 0) final_sfo_len = (uint32_t)sn;
    }

    if (unmount_save() < 0) {
        unlink(tmp_img);
        pthread_mutex_unlock(&g_mtx);
        http_err(sock, 500, "unmount_failed", "Failed finalizing rebuilt PFS image");
        return;
    }
    if (final_sfo_len && finalize_ps5_sfo(tmp_img, final_sfo, final_sfo_len, fresh) < 0) {
        unlink(tmp_img);
        pthread_mutex_unlock(&g_mtx);
        http_err(sock, 500, "finalize_failed", ps5param_error()[0] ? ps5param_error() : "PS5PARAM finalization failed");
        return;
    }

    /* Post-rebuild verification: size, geometry, and read-only remount check for keystone */
    struct stat vst;
    if (stat(tmp_img, &vst) < 0 || (uint64_t)vst.st_size != img_size ||
        chives_verify_created(tmp_img, &original) < 0 ||
        mount_by_path_at_checked(tmp_img, MOUNT_DIR, 1, 1) < 0) {
        unmount_save();
        unlink(tmp_img);
        pthread_mutex_unlock(&g_mtx);
        http_err(sock, 500, "verify_failed", "Rebuilt image failed post-write verification; original untouched");
        return;
    }
    char kpath[MAX_PATH_LEN];
    snprintf(kpath, sizeof(kpath), "%s/sce_sys/keystone", MOUNT_DIR);
    struct stat kst;
    int key_ok = (stat(kpath, &kst) == 0 && kst.st_size == 96);
    unmount_save();
    if (!key_ok) {
        unlink(tmp_img);
        pthread_mutex_unlock(&g_mtx);
        http_err(sock, 500, "verify_no_keystone", "Rebuilt image missing 96-byte keystone; original untouched");
        return;
    }

    /* Atomic swap into target slot */
    char stage_path[MAX_PATH_LEN];
    snprintf(stage_path, sizeof(stage_path), "/user/home/%s/savedata_prospero/%s/.sg_stage_%s", uid, title, sname);
    unlink(stage_path);
    if (copy_file(tmp_img, stage_path, 0644) < 0 || rename(stage_path, path) < 0) {
        unlink(stage_path);
        unlink(tmp_img);
        pthread_mutex_unlock(&g_mtx);
        http_err(sock, 500, "write_failed", "Failed replacing target save; original backup preserved");
        return;
    }
    unlink(tmp_img);
    sync();
    pthread_mutex_unlock(&g_mtx);

    char ep[MAX_PATH_LEN * 2], eb[MAX_PATH_LEN * 2], resp[MAX_PATH_LEN * 4 + 256];
    json_escape(path, ep, sizeof(ep));
    json_escape(backup_path, eb, sizeof(eb));
    snprintf(resp, sizeof(resp),
        "{\"ok\":true,\"path\":\"%s\",\"backupPath\":\"%s\",\"size\":%llu}",
        ep, eb, (unsigned long long)img_size);
    http_json(sock, 200, "OK", resp);
}

static void *client_thread(void *arg) {
    int sock = *(int *)arg;
    free(arg);
    char *req = malloc(16384);
    if (!req) { close(sock); return NULL; }
    size_t total = 0;
    char *hdr_end = NULL;
    while (total < 16383) {
        ssize_t n = recv_chunk(sock, req + total, 16383 - total);
        if (n <= 0) break;
        total += (size_t)n;
        req[total] = 0;
        hdr_end = strstr(req, "\r\n\r\n");
        if (hdr_end) break;
    }
    if (!hdr_end) { free(req); close(sock); return NULL; }
    size_t hdr_bytes = (size_t)((hdr_end + 4) - req);

    char method[16] = {0}, url[2048] = {0};
    sscanf(req, "%15s %2047s", method, url);

    /* Lock payload strictly to Vice Custom (vice-jb-v1) */
    int vc_ok = 0;
    const char *vc_hdr = strcasestr(req, "\r\nX-ViceCustom-JB:");
    if (vc_hdr && vc_hdr < hdr_end) {
        vc_hdr += 18;
        while (*vc_hdr == ' ' || *vc_hdr == '\t') vc_hdr++;
        if (strncmp(vc_hdr, "vice-jb-v1", 10) == 0 && (vc_hdr[10] == '\r' || vc_hdr[10] == '\n' || vc_hdr[10] == ' ' || vc_hdr[10] == '\0'))
            vc_ok = 1;
    }
    if (!vc_ok) {
        http_err(sock, 403, "vicecustom_only", "This payload only accepts connections from Vice Custom (https://vicecustom.net/jb)");
        free(req);
        close(sock);
        return NULL;
    }

    if (!strcmp(method, "GET") && !strcmp(url, "/api/jb/health")) {
        handle_health(sock);
    } else if (!strcmp(method, "GET") && !strcmp(url, "/api/jb/saves")) {
        handle_saves(sock);
    } else if (!strcmp(method, "GET") && !strncmp(url, "/api/jb/raw", 11)) {
        handle_raw(sock, url);
    } else if (!strcmp(method, "POST") && !strncmp(url, "/api/jb/pull", 12)) {
        handle_pull(sock, url);
    } else if (!strcmp(method, "POST") && !strncmp(url, "/api/jb/push", 12)) {
        handle_push(sock, url, req, hdr_bytes, total);
    } else {
        http_err(sock, 404, "not_found", "Unknown endpoint");
    }

    free(req);
    close(sock);
    return NULL;
}

int main(void) {
    umask(0);
    sceUserServiceInitialize(0);
    elevate_creds();
    signal(SIGPIPE, SIG_IGN);
    signal(SIGHUP, SIG_IGN);
    init_crc();
    sceNetInit();

    void *vsh = dlopen("libSceFsInternalForVsh.sprx", RTLD_LAZY);
    if (vsh) g_pprCreate = (PprCreateFn)dlsym(vsh, "sceFsCreatePprPfsSaveDataImage");

    /* Release any stale mount from an earlier run */
    struct stat st0;
    if (stat(MOUNT_DIR, &st0) == 0) {
        UmountOpt u0;
        memset(&u0, 0, sizeof(u0));
        sceFsInitUmountSaveDataOpt(&u0);
        sceFsUmountSaveData(&u0, MOUNT_DIR, 0, 0);
    }

    g_srvfd = socket(AF_INET, SOCK_STREAM, 0);
    if (g_srvfd < 0) {
        notify("Vice Custom JB: socket failed");
        return 1;
    }
    int opt = 1;
    setsockopt(g_srvfd, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt));
    struct sockaddr_in addr;
    memset(&addr, 0, sizeof(addr));
    addr.sin_family = AF_INET;
    addr.sin_addr.s_addr = INADDR_ANY;
    addr.sin_port = htons(JB_PORT);
    if (bind(g_srvfd, (struct sockaddr *)&addr, sizeof(addr)) < 0 || listen(g_srvfd, 16) < 0) {
        notify("Vice Custom JB: port %d busy", JB_PORT);
        close(g_srvfd);
        return 1;
    }

    notify("Vice Custom JB ready on port %d", JB_PORT);
    printf("[ViceCustomJB] Listening on port %d (vice-jb-v1)\n", JB_PORT);

    for (;;) {
        struct sockaddr_in cli;
        socklen_t clen = sizeof(cli);
        int cfd = accept(g_srvfd, (struct sockaddr *)&cli, &clen);
        if (cfd < 0) {
            if (errno == EINTR) continue;
            sleep(1);
            continue;
        }
        int *pfd = malloc(sizeof(int));
        if (!pfd) { close(cfd); continue; }
        *pfd = cfd;
        pthread_t tid;
        pthread_attr_t attr;
        pthread_attr_init(&attr);
        pthread_attr_setstacksize(&attr, 2 * 1024 * 1024);
        if (pthread_create(&tid, &attr, client_thread, pfd) == 0)
            pthread_detach(tid);
        else
            client_thread(pfd);
        pthread_attr_destroy(&attr);
    }
    return 0;
}
