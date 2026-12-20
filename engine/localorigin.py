# Vice Custom - Local PC origin connector for VODKA, VIctory, and Whiplash saves.
# Reads XGameSave story slots directly from a local 7952987A folder, decrypts them via xboxsave,
# and writes edited saves back atomically as v<N+1> after taking an automatic backup.
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

import platforms
import xboxsave as X

GAME_PROCESSES = ('game_scarlett_master.exe', 'vodka.exe', 'victory.exe', 'whiplash.exe')
LOCAL_PLATFORMS = ('vodka', 'victory', 'whiplash')
PLATFORM_LABELS = {'vodka': 'VODKA', 'victory': 'VIctory', 'whiplash': 'Whiplash'}
BACKUP_ID_RE = re.compile(r'[0-9]{8}-[0-9]{6}_[a-z]+_SARC[0-9]{4}_[0-9a-f]{6}')


class OriginError(platforms.PlatformError):
    """Error raised during local PC origin detection, reading, writing, or restore."""


def running_game_processes():
    """Return sorted list of currently running GTA VI / VODKA / VIctory / Whiplash process names on Windows."""
    if sys.platform != 'win32':
        return []
    try:
        out = subprocess.check_output(
            ['tasklist', '/FO', 'CSV', '/NH'],
            stderr=subprocess.DEVNULL,
            timeout=3,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        ).decode('utf-8', 'replace')
    except (OSError, subprocess.SubprocessError):
        return []
    found = set()
    targets = set(GAME_PROCESSES)
    for line in out.splitlines():
        line = line.strip()
        if not line.startswith('"'):
            continue
        name = line.split('"', 2)[1].strip().lower()
        if name in targets:
            found.add(name)
    return sorted(found)


def _norm_key(p):
    try:
        return os.path.normcase(os.path.normpath(str(Path(p).resolve(strict=False))))
    except OSError:
        return os.path.normcase(os.path.normpath(str(p)))


def resolve_title_root(path):
    """Normalize a user-supplied or detected path to the 7952987A title folder.

    Accepts:
      - .../7952987A
      - .../data (containing 7952987A)
      - .../7952987A/saves
      - .../7952987A/saves/0009000000000001
      - .../7952987A/saves/0009000000000001/00000000-0000-0000-0000-00007952987a
    """
    if not path or not isinstance(path, (str, Path)):
        raise OriginError('local_origin_bad_path', 'no folder path given')
    raw = os.path.expandvars(os.path.expanduser(str(path).strip().strip('"')))
    if not raw or '\0' in raw:
        raise OriginError('local_origin_bad_path', 'invalid folder path')
    p = Path(raw)
    try:
        p = p.resolve(strict=False)
    except OSError as e:
        raise OriginError('local_origin_bad_path', str(e)[:120])

    # Walk up if the user picked saves/, USER/, SCID/, or a container folder inside 7952987A
    for cand in [p] + list(p.parents)[:5]:
        if cand.name.upper() == platforms.TITLE_ID:
            return cand
    # Check if they picked the parent data/ folder that holds 7952987A
    child = p / platforms.TITLE_ID
    if child.is_dir():
        return child
    # Check if they picked a folder that directly contains saves/0009000000000001/...
    if (p / 'saves' / platforms.USER / platforms.SCID).is_dir():
        return p
    # If the path doesn't exist yet or has no 7952987A child, still allow returning p/7952987A when p ends in 'data'
    if p.name.lower() == 'data':
        return child
    return p


def saves_dir_for(title_root):
    return Path(title_root) / 'saves' / platforms.USER / platforms.SCID


def default_candidates(env=None):
    """Return [(platform, Path, is_default)] for known VODKA, VIctory, and Whiplash locations."""
    env = os.environ if env is None else env
    appdata = env.get('APPDATA') or ''
    localappdata = env.get('LOCALAPPDATA') or ''
    cands = []

    # VODKA: %APPDATA%\app.skuza.vodka\data\7952987A
    if env.get('VODKA_DATA_DIR'):
        cands.append(('vodka', Path(env['VODKA_DATA_DIR']) / platforms.TITLE_ID))
    if appdata:
        cands.append(('vodka', Path(appdata) / 'app.skuza.vodka' / 'data' / platforms.TITLE_ID))

    # VIctory: VICTORY_DATA_DIR, VICTORY_HOME/data, %LOCALAPPDATA%\victory\data\7952987A
    if env.get('VICTORY_DATA_DIR'):
        cands.append(('victory', Path(env['VICTORY_DATA_DIR']) / platforms.TITLE_ID))
    if env.get('VICTORY_HOME'):
        cands.append(('victory', Path(env['VICTORY_HOME']) / 'data' / platforms.TITLE_ID))
    if localappdata:
        cands.append(('victory', Path(localappdata) / 'victory' / 'data' / platforms.TITLE_ID))

    # Whiplash: env override + common AppData locations
    if env.get('WHIPLASH_DATA_DIR'):
        cands.append(('whiplash', Path(env['WHIPLASH_DATA_DIR']) / platforms.TITLE_ID))
    if localappdata:
        cands.append(('whiplash', Path(localappdata) / 'whiplash' / 'data' / platforms.TITLE_ID))
    if appdata:
        cands.append(('whiplash', Path(appdata) / 'whiplash' / 'data' / platforms.TITLE_ID))

    return cands


def _infer_platform(path_str, fallback='whiplash'):
    low = (path_str or '').lower()
    if 'vodka' in low or 'skuza' in low:
        return 'vodka'
    if 'victory' in low:
        return 'victory'
    if 'whiplash' in low:
        return 'whiplash'
    return fallback if fallback in LOCAL_PLATFORMS else 'whiplash'


def _read_version_dir(ver_dir):
    files = {}
    for fname in ('0', '1', 'manifest'):
        fp = ver_dir / fname
        if fp.is_file():
            try:
                if fp.stat().st_size <= X.MAX_FILE + X.PS5_AUTOSAVE_SIZE:
                    files[fname] = fp.read_bytes()
            except OSError:
                pass
    return files


def _container_versions(container_dir):
    """Return sorted list of (version_int, Path) in descending version order."""
    out = []
    try:
        for entry in container_dir.iterdir():
            if not entry.is_dir():
                continue
            m = platforms.VERSION_RE.fullmatch(entry.name)
            if m:
                out.append((int(m.group(1)), entry))
    except OSError:
        return []
    out.sort(key=lambda item: item[0], reverse=True)
    return out


def _pick_current_version(container_dir):
    """Return (version_int, highest_int, files_dict) for the highest version whose manifest parses."""
    vers = _container_versions(container_dir)
    if not vers:
        return None, 0, None
    highest = vers[0][0]
    for n, vdir in vers:
        mpath = vdir / 'manifest'
        if not mpath.is_file():
            continue
        try:
            mdata = mpath.read_bytes()
        except OSError:
            continue
        if platforms.parse_manifest(mdata):
            return n, highest, _read_version_dir(vdir)
    return None, highest, None


def scan_title_root(title_root, platform=None, custom=False):
    """Inspect a 7952987A title root on disk and list all story saves without needing decryption keys."""
    root = resolve_title_root(title_root)
    plat = platform if platform in LOCAL_PLATFORMS else _infer_platform(str(root))
    sdir = saves_dir_for(root)
    exists = root.is_dir()
    has_saves = sdir.is_dir()
    saves = []

    if has_saves:
        try:
            entries = sorted(sdir.iterdir(), key=lambda p: p.name)
        except OSError:
            entries = []
        for cdir in entries:
            if not cdir.is_dir():
                continue
            m = platforms.CONTAINER_RE.fullmatch(cdir.name)
            if not m:
                continue
            slot = platforms._unescape(m.group(1))
            if not slot or not platforms.STORY_RE.fullmatch(slot) or cdir.name != platforms.container_folder(slot):
                continue
            ver, highest, files = _pick_current_version(cdir)
            item = {
                'slot': slot,
                'name': X.name_for(slot),
                'folder': cdir.name,
                'version': ver,
                'highest': highest,
                'title': None,
                'time': None,
                'percent': None,
                'autosave': slot == X.AUTOSAVE_SLOT,
                'supported': False,
                'why': None,
            }
            if ver is None or files is None:
                item['why'] = 'platform_bad_manifest'
            else:
                try:
                    asav, h = platforms.read_version(files, cdir.name)
                    desc = X.describe(h, len(asav))
                    item.update(
                        title=h.title,
                        time=h.time,
                        percent=desc['percent'],
                        autosave=desc['autosave'],
                        supported=desc['supported'],
                        why=desc['why'],
                    )
                except X.XboxSaveError as e:
                    item['why'] = e.code
            saves.append(item)

    # Sort Autosave (SARC0015) first, then SARC0000..SARC0014
    saves.sort(key=lambda s: (0 if s['autosave'] else 1, s['slot']))
    return {
        'platform': plat,
        'label': PLATFORM_LABELS.get(plat, plat),
        'path': str(root),
        'savesDir': str(sdir),
        'exists': exists,
        'hasSavesDir': has_saves,
        'saves': saves,
        'custom': bool(custom),
    }


def detect_origins(custom_paths=None, env=None):
    """Detect installed VODKA, VIctory, and Whiplash 7952987A folders plus any custom paths."""
    seen = set()
    origins = []

    for plat, cand in default_candidates(env=env):
        key = _norm_key(cand)
        if key in seen:
            continue
        seen.add(key)
        info = scan_title_root(cand, platform=plat, custom=False)
        # Keep the primary default path for each platform even if not found, or any path that exists
        if info['exists'] or not any(o['platform'] == plat for o in origins):
            origins.append(info)

    for entry in (custom_paths or []):
        if isinstance(entry, dict):
            cpath = entry.get('path')
            cplat = entry.get('platform')
        else:
            cpath, cplat = entry, None
        if not cpath:
            continue
        try:
            root = resolve_title_root(cpath)
        except OriginError:
            continue
        key = _norm_key(root)
        if key in seen:
            continue
        seen.add(key)
        origins.append(scan_title_root(root, platform=cplat, custom=True))

    # Order: found folders with saves first, then found folders, then not-found defaults
    origins.sort(key=lambda o: (0 if o['saves'] else 1 if o['exists'] else 2, LOCAL_PLATFORMS.index(o['platform']) if o['platform'] in LOCAL_PLATFORMS else 9))
    return {
        'origins': origins,
        'runningProcesses': running_game_processes(),
    }


def read_origin_slot(title_root, slot_name, keys):
    """Read and decrypt a single story slot directly from a local 7952987A origin folder."""
    if keys is None:
        raise OriginError('xbox_keys_missing', 'Xbox keys are required to decrypt PC saves')
    if not isinstance(slot_name, str) or not platforms.STORY_RE.fullmatch(slot_name):
        raise OriginError('platform_bad_slot', str(slot_name))
    root = resolve_title_root(title_root)
    sdir = saves_dir_for(root)
    if not sdir.is_dir():
        raise OriginError('local_origin_no_saves', str(sdir))
    folder_name = platforms.container_folder(slot_name)
    cdir = sdir / folder_name
    if not cdir.is_dir():
        raise OriginError('local_origin_no_slot', slot_name)
    ver, highest, files = _pick_current_version(cdir)
    if ver is None or files is None:
        raise OriginError('platform_bad_manifest', 'no readable version in %s' % folder_name)
    asav, h = platforms.read_version(files, folder_name)
    jsav, _ = X.decode(asav, keys)
    return {
        'slot': slot_name,
        'name': X.name_for(slot_name),
        'title': h.title,
        'time': h.time,
        'jsav': jsav,
        'asav': asav,
        'version': ver,
        'highest': highest,
        'containerDir': str(cdir),
        'titleRoot': str(root),
    }


def write_origin_slot(
    title_root,
    slot_name,
    jsav,
    keys,
    backup_root,
    *,
    platform=None,
    template_asav=None,
    original_sha256=None,
    title='',
    percent=0.0,
    force=False,
    now=None,
    running_procs=None,
):
    """Safely re-encode jsav and write it back to the origin 7952987A folder as v<N+1>.

    1. Refuses if the game is currently running (unless force=True).
    2. Creates a timestamped backup of the existing slot container folder under backup_root.
    3. Re-encodes ASAV v2 + 296-byte Save Game Header + manifest, dated now so the game treats it as newest.
    4. Atomically writes v<N+1> via a temporary sibling folder + os.replace().
    5. Re-reads v<N+1> from disk and verifies decryption matches jsav byte-for-byte.
    """
    if keys is None:
        raise OriginError('xbox_keys_missing', 'Xbox keys are required to encrypt PC saves')
    if not isinstance(slot_name, str) or not platforms.STORY_RE.fullmatch(slot_name):
        raise OriginError('platform_bad_slot', str(slot_name))

    procs = running_game_processes() if running_procs is None else list(running_procs)
    if procs and not force:
        raise OriginError('local_origin_game_running', ', '.join(procs))

    root = resolve_title_root(title_root)
    if not root.is_dir():
        raise OriginError('local_origin_not_found', str(root))
    plat = platform if platform in LOCAL_PLATFORMS else _infer_platform(str(root))
    sdir = saves_dir_for(root)
    sdir.mkdir(parents=True, exist_ok=True)

    folder_name = platforms.container_folder(slot_name)
    cdir = sdir / folder_name
    existed = cdir.is_dir()
    prev_ver, highest, existing_files = _pick_current_version(cdir) if existed else (None, 0, None)
    new_ver = highest + 1

    # Use existing slot's ASAV as header template if caller didn't pass one
    existing_asav = None
    if template_asav is None and existing_files is not None:
        try:
            existing_asav, _ = platforms.read_version(existing_files, folder_name)
        except X.XboxSaveError:
            existing_asav = None

    jsav_bytes = bytes(jsav)
    unchanged = template_asav is not None and original_sha256 == hashlib.sha256(jsav_bytes).hexdigest()
    asav = platforms.make_asav(
        jsav_bytes,
        keys,
        slot_name,
        X.XBOX,
        container=template_asav,
        original=jsav_bytes if unchanged else None,
        template=existing_asav,
        title=title,
        percent=percent if template_asav is None and existing_asav is None else None,
    )
    if not unchanged:
        asav = platforms.newest(asav, jsav_bytes, keys, now=now)

    files = platforms.slot_files(asav)
    h = X.parse_header(asav)

    # 1. Create automatic backup BEFORE modifying origin folder
    backup_root = Path(backup_root)
    backup_root.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime('%Y%m%d-%H%M%S', time.localtime(now if now is not None else time.time()))
    backup_id = '%s_%s_%s_%s' % (stamp, plat, slot_name, secrets.token_hex(3))
    backup_dir = backup_root / backup_id
    backup_dir.mkdir(parents=True, exist_ok=False)
    if existed:
        shutil.copytree(cdir, backup_dir / folder_name)
    backup_meta = {
        'id': backup_id,
        'platform': plat,
        'titleRoot': str(root),
        'containerFolder': folder_name,
        'slot': slot_name,
        'existed': existed,
        'previousVersion': prev_ver,
        'newVersion': new_ver,
        'created': int(time.time() if now is None else now),
    }
    (backup_dir / 'backup-info.json').write_text(json.dumps(backup_meta, indent=2), 'utf-8')

    # 2. Atomic write into v<new_ver>
    cdir.mkdir(parents=True, exist_ok=True)
    target_dir = cdir / ('v%d' % new_ver)
    tmp_dir = cdir / ('.vc_tmp_%s' % secrets.token_hex(6))
    try:
        tmp_dir.mkdir(parents=False, exist_ok=False)
        for fname, fdata in files.items():
            fp = tmp_dir / fname
            with open(fp, 'wb') as f:
                f.write(fdata)
                f.flush()
                os.fsync(f.fileno())
        os.replace(tmp_dir, target_dir)
    except OSError as e:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise OriginError('local_origin_write_failed', str(e)[:160])

    # 3. Verify written v<new_ver> round-trips back to exact jsav bytes
    try:
        written_files = _read_version_dir(target_dir)
        back_asav, back_h = platforms.read_version(written_files, folder_name)
        back_jsav, _ = X.decode(back_asav, keys)
        if back_jsav != jsav_bytes or back_h.slot != slot_name:
            raise OriginError('xbox_verify_failed', 'written origin save did not round-trip cleanly')
    except Exception:
        shutil.rmtree(target_dir, ignore_errors=True)
        raise

    return {
        'ok': True,
        'platform': plat,
        'label': PLATFORM_LABELS.get(plat, plat),
        'slot': slot_name,
        'title': h.title,
        'time': h.time,
        'titleRoot': str(root),
        'containerDir': str(cdir),
        'writtenDir': str(target_dir),
        'previousVersion': prev_ver,
        'version': new_ver,
        'backupId': backup_id,
        'backupDir': str(backup_dir),
        'unchanged': unchanged,
    }


def restore_origin_backup(backup_root, backup_id, *, force=False, running_procs=None):
    """Undo a send-back by removing the newly written v<newVersion> folder (and restoring the previous state)."""
    if not isinstance(backup_id, str) or not BACKUP_ID_RE.fullmatch(backup_id):
        raise OriginError('bad_request', 'invalid backup id')
    bdir = Path(backup_root) / backup_id
    meta_path = bdir / 'backup-info.json'
    if not meta_path.is_file():
        raise OriginError('local_origin_no_backup', backup_id)
    procs = running_game_processes() if running_procs is None else list(running_procs)
    if procs and not force:
        raise OriginError('local_origin_game_running', ', '.join(procs))

    meta = json.loads(meta_path.read_text('utf-8'))
    root = resolve_title_root(meta['titleRoot'])
    folder_name = meta['containerFolder']
    cdir = saves_dir_for(root) / folder_name
    new_ver = meta.get('newVersion')
    if isinstance(new_ver, int) and new_ver >= 1:
        vdir = cdir / ('v%d' % new_ver)
        if vdir.is_dir():
            shutil.rmtree(vdir)
    if not meta.get('existed') and cdir.is_dir():
        try:
            if not any(cdir.iterdir()):
                cdir.rmdir()
        except OSError:
            pass
    elif meta.get('existed') and (bdir / folder_name).is_dir():
        prev_ver = meta.get('previousVersion')
        if isinstance(prev_ver, int) and prev_ver >= 1:
            prev_src = bdir / folder_name / ('v%d' % prev_ver)
            prev_dst = cdir / ('v%d' % prev_ver)
            if prev_src.is_dir() and not prev_dst.is_dir():
                shutil.copytree(prev_src, prev_dst)
    return {
        'ok': True,
        'backupId': backup_id,
        'slot': meta.get('slot'),
        'titleRoot': str(root),
        'removedVersion': new_ver,
        'restoredVersion': meta.get('previousVersion'),
    }
