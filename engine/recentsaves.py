# Vice Custom - Recent Saves & Dated Downloads Archive (GNU GPL v3; see LICENSE).
"""Saves dated copies of edited GTA VI saves whenever the player:
  1. Clicks Save / Download Copy while editing (so they can stop, keep a reusable copy, or come back later);
  2. Saves edits in progress (keeps an up-to-date work-in-progress copy for the open slot);
  3. Sends an edited save back to PS5 or Xbox Series X|S (archives a permanent dated copy in Recent Saves and
     mirrors it to the user's Downloads/Vice Custom Saves folder with date, platform, mission title, and change list).
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import secrets
import shutil
import time

import money

DIR_NAME = 'recent-saves'
DOWNLOADS_SUBDIR = 'Vice Custom Saves'
ID_RE = re.compile(r'^[0-9]{8}-[0-9]{6}-[0-9a-f]{6}$')
INNER_RE = re.compile(r'^(?:SARC[0-9]{4}|memory\.dat)$')
MAX_ENTRIES = 60

ACTION_LABELS = {
    'original_backup': 'Original backup (unedited)',
    'sent_ps5': 'Sent to PS5',
    'sent_xbox': 'Sent to Xbox',
    'saved_copy': 'Saved copy',
    'saved_edit': 'Saved in editor',
}
PLATFORM_TAGS = {
    'ps5': 'PS5',
    'xbox': 'Xbox',
    'local': 'PC',
}


def downloads_root(override=None):
    """Folder inside the user's Downloads directory where dated save copies are mirrored (Windows, macOS & Linux XDG)."""
    if override is not None:
        return Path(override)
    home = Path.home()
    dl_base = home / 'Downloads'
    if hasattr(Path, 'home') and not dl_base.exists():
        # Respect localized Linux XDG_DOWNLOAD_DIR (e.g. ~/Descargas, ~/Téléchargements) when defined
        import os
        xdg_cfg = Path(os.environ.get('XDG_CONFIG_HOME') or (home / '.config')) / 'user-dirs.dirs'
        if xdg_cfg.is_file():
            try:
                for line in xdg_cfg.read_text(encoding='utf-8', errors='ignore').splitlines():
                    m = re.match(r'^\s*XDG_DOWNLOAD_DIR\s*=\s*"([^"]+)"', line)
                    if m:
                        raw_dir = m.group(1).replace('$HOME', str(home))
                        if raw_dir:
                            dl_base = Path(raw_dir)
                            break
            except OSError:
                pass
    return dl_base / DOWNLOADS_SUBDIR


def _safe_inside(target, root):
    try:
        rel = target.relative_to(root)
        p = root
        for part in rel.parts:
            p = p / part
            if p.is_symlink() or (hasattr(p, 'is_junction') and p.is_junction()):
                return False
        return target.resolve().is_relative_to(root.resolve())
    except (OSError, ValueError):
        return False


def _slot_label(inner_name):
    if inner_name == 'memory.dat':
        return 'Autosave'
    try:
        return 'Manual save %d' % (int(inner_name[4:]) + 1)
    except (ValueError, IndexError):
        return inner_name


def _format_changes(changes):
    """Turn engine summarize() change dicts or strings into short readable lines."""
    out = []
    for c in (changes or [])[:25]:
        if isinstance(c, str) and c.strip():
            out.append(c.strip())
        elif isinstance(c, dict):
            lbl = str(c.get('label') or c.get('kind') or 'Edit').strip()
            to_v = c.get('to')
            cnt = c.get('count')
            if isinstance(cnt, int) and cnt > 1:
                out.append('%s (%d changes)' % (lbl, cnt))
            elif to_v is not None and str(to_v) != '':
                out.append('%s: %s' % (lbl, to_v))
            else:
                out.append(lbl)
    return out


def _safe_slug(text, limit=32):
    s = re.sub(r'[^A-Za-z0-9_-]+', '-', str(text or '').strip()).strip('-_')
    return s[:limit]


def _repad_if_jsav(raw_bytes):
    if raw_bytes[:4] == b'JSAV':
        try:
            return money.repad(raw_bytes)
        except Exception:
            return raw_bytes
    return raw_bytes


def _mirror_to_downloads(raw_bytes, inner_name, meta, dl_root):
    """Best-effort dated copy inside ~/Downloads/Vice Custom Saves/<date>_<platform>_<slot>/<inner_name>."""
    try:
        dl_root.mkdir(parents=True, exist_ok=True)
        dt_local = datetime.fromtimestamp(meta['timestamp'])
        stamp_txt = dt_local.strftime('%Y-%m-%d_%H-%M-%S')
        tag = PLATFORM_TAGS.get(meta['platform'], 'Save')
        act_tag = {
            'original_backup': 'Original-Backup',
            'sent_ps5': 'Sent-PS5',
            'sent_xbox': 'Sent-Xbox',
            'saved_copy': 'Saved',
            'saved_edit': 'WIP',
        }.get(meta['action'], tag)
        mission_slug = _safe_slug(meta.get('mission'), 24)
        base_slot = inner_name.replace('.dat', '')
        if mission_slug.lower() in (base_slot.lower(), inner_name.lower(), _safe_slug(_slot_label(inner_name), 24).lower()):
            mission_slug = ''
        folder_name = '%s_%s_%s%s' % (
            stamp_txt, act_tag, base_slot,
            ('_' + mission_slug) if mission_slug else '',
        )
        folder = dl_root / folder_name
        suffix = 2
        while folder.exists() and suffix < 100:
            folder = dl_root / ('%s_%d' % (folder_name, suffix))
            suffix += 1
        folder.mkdir(parents=True, exist_ok=True)
        out_file = folder / inner_name
        out_file.write_bytes(raw_bytes)
        lines = [
            'Vice Custom Saved Copy',
            'Date: %s' % dt_local.strftime('%Y-%m-%d %H:%M:%S'),
            'Action: %s' % ACTION_LABELS.get(meta['action'], meta['action']),
            'Platform: %s' % PLATFORM_TAGS.get(meta['platform'], meta['platform']),
            'Slot: %s (%s)' % (_slot_label(inner_name), inner_name),
        ]
        if meta.get('mission'):
            lines.append('Mission: %s' % meta['mission'])
        if meta.get('changes'):
            lines.append('')
            lines.append('Changes:')
            for ch in meta['changes']:
                lines.append('  - %s' % ch)
        lines.append('')
        lines.append('Open "%s" in Vice Custom anytime to keep editing or send to PS5 / Xbox.' % inner_name)
        (folder / 'ViceCustom-Info.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
        return str(out_file)
    except OSError:
        return None


def _prune(root):
    entries = list_entries(root.parent)
    if len(entries) <= MAX_ENTRIES:
        return
    for old in entries[MAX_ENTRIES:]:
        target = root / old['id']
        if _safe_inside(target, root):
            shutil.rmtree(target, ignore_errors=True)


def record(data_dir, raw_bytes, inner_name, *, action='saved_copy', platform='local', slot_file='',
           mission='', changes=None, mirror_downloads=True, downloads_dir=None, session_key=''):
    """Archive a dated copy of raw_bytes in data_dir/recent-saves and optionally mirror to Downloads."""
    if not isinstance(inner_name, str) or not INNER_RE.fullmatch(inner_name):
        raise ValueError('invalid save filename: %r' % (inner_name,))
    if not isinstance(raw_bytes, (bytes, bytearray)) or not raw_bytes:
        raise ValueError('empty save data')
    raw = _repad_if_jsav(bytes(raw_bytes))
    data_path = Path(data_dir)
    root = data_path / DIR_NAME
    root.mkdir(parents=True, exist_ok=True)

    now = int(time.time())
    dt_local = datetime.fromtimestamp(now)
    dt_utc = datetime.fromtimestamp(now, timezone.utc)
    clean_changes = _format_changes(changes)
    slot_lbl = _slot_label(inner_name)
    clean_mission = str(mission or '').strip()[:120]
    if clean_mission.lower() in (inner_name.lower(), inner_name.replace('.dat', '').lower(), slot_lbl.lower()):
        clean_mission = ''
    digest = hashlib.sha256(raw).hexdigest()[:16]

    # For automatic 'saved_edit' work-in-progress checkpoints of the exact same open session+slot,
    # replace the existing WIP checkpoint so repeated Save clicks stay tidy.
    # For permanent snapshots (saved_copy, sent_ps5, sent_xbox), remove any identical WIP checkpoint
    # so the user never sees two duplicate cards for the exact same save moment.
    reuse_id = None
    existing_list = list_entries(data_path)
    if action == 'original_backup':
        for existing in existing_list:
            if (existing.get('action') == 'original_backup'
                    and existing.get('innerName') == inner_name
                    and existing.get('sha256') == digest):
                return existing
    elif action == 'saved_edit' and session_key:
        for existing in existing_list:
            if (existing.get('action') == 'saved_edit'
                    and existing.get('sessionKey') == session_key
                    and existing.get('innerName') == inner_name):
                reuse_id = existing['id']
                break
    elif action in ('saved_copy', 'sent_ps5', 'sent_xbox'):
        for existing in existing_list:
            if (existing.get('action') == 'saved_edit'
                    and existing.get('innerName') == inner_name
                    and existing.get('sha256') == digest):
                target = root / existing['id']
                if _safe_inside(target, root):
                    shutil.rmtree(target, ignore_errors=True)

    entry_id = reuse_id or ('%s-%s' % (dt_local.strftime('%Y%m%d-%H%M%S'), secrets.token_hex(3)))
    folder = root / entry_id
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / (inner_name + '.tmp')
    tmp.write_bytes(raw)
    tmp.replace(folder / inner_name)

    meta = {
        'id': entry_id,
        'createdAt': dt_utc.strftime('%Y-%m-%dT%H:%M:%SZ'),
        'timestamp': now,
        'action': action if action in ACTION_LABELS else 'saved_copy',
        'actionLabel': ACTION_LABELS.get(action, 'Saved copy'),
        'platform': platform if platform in PLATFORM_TAGS else 'local',
        'platformLabel': PLATFORM_TAGS.get(platform, 'PC'),
        'slotFile': str(slot_file or ''),
        'innerName': inner_name,
        'slotLabel': slot_lbl,
        'mission': clean_mission,
        'changes': clean_changes,
        'size': len(raw),
        'sha256': digest,
        'downloadsPath': None,
        'sessionKey': str(session_key or '') if action == 'saved_edit' else '',
    }

    if mirror_downloads and action in ('original_backup', 'sent_ps5', 'sent_xbox', 'saved_copy'):
        dl = downloads_root(downloads_dir)
        meta['downloadsPath'] = _mirror_to_downloads(raw, inner_name, meta, dl)

    meta_tmp = folder / 'meta.json.tmp'
    meta_tmp.write_text(json.dumps(meta, indent=2), encoding='utf-8')
    meta_tmp.replace(folder / 'meta.json')
    _prune(root)
    return {k: v for k, v in meta.items() if k != 'sessionKey'}


def list_entries(data_dir):
    """Return recent saved copies newest-first."""
    root = Path(data_dir) / DIR_NAME
    if not root.is_dir():
        return []
    out = []
    for folder in root.iterdir():
        if not folder.is_dir() or not ID_RE.fullmatch(folder.name):
            continue
        meta_path = folder / 'meta.json'
        if not meta_path.is_file():
            continue
        try:
            meta = json.loads(meta_path.read_text(encoding='utf-8'))
            inner = meta.get('innerName')
            if not isinstance(inner, str) or not INNER_RE.fullmatch(inner):
                continue
            save_file = folder / inner
            if not save_file.is_file():
                continue
            meta['id'] = folder.name
            meta['size'] = save_file.stat().st_size
            out.append(meta)
        except (OSError, ValueError, TypeError, AttributeError):
            continue
    out.sort(key=lambda e: (int(e.get('timestamp') or 0), e.get('id') or ''), reverse=True)
    return out


def get_entry(data_dir, entry_id):
    """Return (meta, save_file_path) for entry_id, or (None, None) if missing/invalid."""
    if not isinstance(entry_id, str) or not ID_RE.fullmatch(entry_id):
        return None, None
    root = Path(data_dir) / DIR_NAME
    folder = root / entry_id
    if not folder.is_dir() or not _safe_inside(folder, root):
        return None, None
    try:
        meta = json.loads((folder / 'meta.json').read_text(encoding='utf-8'))
        inner = meta.get('innerName')
        if not isinstance(inner, str) or not INNER_RE.fullmatch(inner):
            return None, None
        fp = folder / inner
        if not fp.is_file() or not _safe_inside(fp, root):
            return None, None
        meta['id'] = entry_id
        return meta, fp
    except (OSError, ValueError, TypeError):
        return None, None


def delete_entry(data_dir, entry_id):
    """Delete an archived recent save from data_dir/recent-saves. Returns True if removed."""
    if not isinstance(entry_id, str) or not ID_RE.fullmatch(entry_id):
        return False
    root = Path(data_dir) / DIR_NAME
    folder = root / entry_id
    if not folder.is_dir() or not _safe_inside(folder, root):
        return False
    shutil.rmtree(folder, ignore_errors=True)
    return True
