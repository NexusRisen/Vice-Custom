# Vice Custom - Community Showcase & Creator Codes client (GNU GPL v3; see LICENSE).
"""Client for the Vice Custom Community Showcase API (https://vicecustom.net/api/showcase.php).

Supports Creator Codes (VC-XXXX-XXXX) and short share codes for custom outfits
(VO-XXXX-XXXX, wrapping validated SG1-L-/SG1-J- codes) and modded vehicles (VV-XXXX-XXXX,
wrapping validated SGV1- codes).

Security:
  - The user's secret creator editToken is kept strictly inside config.json (mode 600) under
    "showcaseCreator" and is NEVER returned to the browser UI.
  - Outfits and vehicles are validated locally with engine/outfitshare.py and engine/vehicleshare.py
    before publishing, and any downloaded code still goes through Vice Custom's normal strict
    import checks before touching a save.
  - Network calls prefer system `curl` (same pattern as updater.py and garlic.py so TLS works
    cleanly on Windows, macOS, and Linux), with urllib fallback.
"""
import json
import os
import re
import shutil
import subprocess
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_API = 'https://vicecustom.net/api/showcase.php'
SHOWCASE_WEB = 'https://vicecustom.net/showcase'
CREATOR_KEY = 'showcaseCreator'
NOWIN = 0x08000000 if os.name == 'nt' else 0
SHORT_CODE_RE = re.compile(r'^(VO|VV|VA|VC)-?([A-Za-z0-9]{4})-?([A-Za-z0-9]{4})$', re.I)


def api_url(cfg=None):
    """Configured showcase API URL (defaults to https://vicecustom.net/api/showcase.php)."""
    if isinstance(cfg, dict):
        u = cfg.get('showcaseApiUrl')
        if isinstance(u, str) and (u.startswith('https://') or u.startswith('http://127.0.0.1') or u.startswith('http://localhost')):
            return u
    return DEFAULT_API


def normalize_code(raw):
    """Normalize VO-XXXX-XXXX, VV-XXXX-XXXX, or VC-XXXX-XXXX (accepting missing dashes), else None."""
    if not isinstance(raw, str):
        return None
    s = re.sub(r'[^A-Za-z0-9-]', '', raw.strip())
    m = SHORT_CODE_RE.fullmatch(s)
    if not m:
        return None
    return '%s-%s-%s' % (m.group(1).upper(), m.group(2).upper(), m.group(3).upper())


def _stored_creator(cfg):
    raw = cfg.get(CREATOR_KEY) if isinstance(cfg, dict) else None
    if not isinstance(raw, dict):
        return None
    code = normalize_code(raw.get('creatorCode') or '')
    token = raw.get('editToken') or ''
    if not code or not code.startswith('VC-') or not isinstance(token, str) or len(token) < 24:
        return None
    return {
        'creatorCode': code,
        'displayName': str(raw.get('displayName') or 'Leonida Creator')[:40],
        'bio': str(raw.get('bio') or '')[:200],
        'editToken': token,
    }


def creator_public(cfg):
    """Public creator info safe to return to the UI (never exposes editToken)."""
    c = _stored_creator(cfg)
    if not c:
        return {
            'registered': False,
            'creatorCode': '',
            'displayName': '',
            'bio': '',
            'url': '',
            'showcaseUrl': SHOWCASE_WEB,
        }
    return {
        'registered': True,
        'creatorCode': c['creatorCode'],
        'displayName': c['displayName'],
        'bio': c['bio'],
        'url': 'https://vicecustom.net/creator/' + urllib.parse.quote(c['creatorCode']),
        'showcaseUrl': SHOWCASE_WEB,
    }


def _http_json(url, method='GET', body=None, timeout=20, proxy=None):
    """Perform a JSON HTTP request using curl (preferred) with urllib fallback."""
    payload_bytes = json.dumps(body, separators=(',', ':')).encode('utf-8') if body is not None else None
    curl = shutil.which('curl.exe' if os.name == 'nt' else 'curl')

    if curl:
        cmd = [
            curl, '-sS', '-L', '--max-time', str(int(timeout)),
            '-A', 'ViceCustom-Showcase/1.1',
            '-H', 'Accept: application/json',
        ]
        if proxy:
            cmd += ['-x', str(proxy)]
        if method == 'POST':
            cmd += ['-X', 'POST', '-H', 'Content-Type: application/json; charset=utf-8', '--data-binary', '@-']
        cmd.append(url)
        try:
            proc = subprocess.run(
                cmd,
                input=payload_bytes,
                capture_output=True,
                timeout=timeout + 5,
                creationflags=NOWIN,
            )
            if proc.returncode == 0 and proc.stdout:
                txt = proc.stdout.decode('utf-8', 'replace').strip()
                try:
                    data = json.loads(txt)
                except ValueError:
                    return {'ok': False, 'error': 'Showcase server returned an unexpected response.'}
                if isinstance(data, dict):
                    return data
                return {'ok': False, 'error': 'Invalid response from Showcase server.'}
            err_msg = (proc.stderr or b'').decode('utf-8', 'replace').strip()
            return {'ok': False, 'error': 'Could not reach vicecustom.net Showcase (%s).' % (err_msg[:120] or 'network error')}
        except subprocess.TimeoutExpired:
            return {'ok': False, 'error': 'Timed out connecting to vicecustom.net Showcase.'}
        except OSError:
            pass  # fall through to urllib

    headers = {'User-Agent': 'ViceCustom-Showcase/1.1', 'Accept': 'application/json'}
    if method == 'POST':
        headers['Content-Type'] = 'application/json; charset=utf-8'
    req = urllib.request.Request(url, data=payload_bytes if method == 'POST' else None, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            txt = resp.read().decode('utf-8', 'replace')
            return json.loads(txt)
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode('utf-8', 'replace'))
        except Exception:
            return {'ok': False, 'error': 'Showcase HTTP error %s.' % e.code}
    except Exception as e:
        return {'ok': False, 'error': 'Could not reach vicecustom.net Showcase: %s' % str(e)[:120]}


def _persist_creator_from_response(cfg, save_cfg, resp_creator):
    """Save newly minted or updated Creator Code + secret editToken to config.json."""
    if not isinstance(resp_creator, dict):
        return
    existing = _stored_creator(cfg) or {}
    code = normalize_code(resp_creator.get('creator_code') or existing.get('creatorCode') or '')
    token = resp_creator.get('edit_token') or existing.get('editToken') or ''
    if not code or not token:
        return
    entry = {
        'creatorCode': code,
        'displayName': str(resp_creator.get('display_name') or existing.get('displayName') or 'Leonida Creator')[:40],
        'bio': str(resp_creator.get('bio') if 'bio' in resp_creator else existing.get('bio', ''))[:200],
        'editToken': token,
    }
    save_cfg(**{CREATOR_KEY: entry})


def _strip_secret(resp):
    """Ensure edit_token is never forwarded to the local UI."""
    if isinstance(resp, dict) and isinstance(resp.get('creator'), dict):
        c = dict(resp['creator'])
        c.pop('edit_token', None)
        resp = dict(resp)
        resp['creator'] = c
    return resp


def browse(cfg, params=None):
    params = params or {}
    qs = {'action': 'browse', 'include_payload': '1'}
    for k in ('kind', 'character', 'q', 'creator', 'sort', 'page', 'limit'):
        v = params.get(k)
        if v is not None and str(v).strip() != '':
            qs[k] = str(v).strip()
    url = api_url(cfg) + '?' + urllib.parse.urlencode(qs)
    return _http_json(url, 'GET', proxy=cfg.get('proxy') if isinstance(cfg, dict) else None)


def lookup(cfg, raw_code, count_download=False):
    code = normalize_code(raw_code)
    if not code:
        return {'ok': False, 'error': 'Enter a valid code like VO-XXXX-XXXX, VV-XXXX-XXXX, VA-XXXX-XXXX, or VC-XXXX-XXXX.'}
    qs = {'action': 'lookup', 'code': code}
    if count_download:
        qs['count'] = '1'
    url = api_url(cfg) + '?' + urllib.parse.urlencode(qs)
    return _http_json(url, 'GET', proxy=cfg.get('proxy') if isinstance(cfg, dict) else None)


def update_profile(cfg, save_cfg, display_name, bio=''):
    stored = _stored_creator(cfg)
    payload = {
        'display_name': str(display_name or '').strip()[:40],
        'bio': str(bio or '').strip()[:200],
    }
    if stored:
        payload['creator_code'] = stored['creatorCode']
        payload['edit_token'] = stored['editToken']
    url = api_url(cfg) + '?action=profile'
    res = _http_json(url, 'POST', payload, proxy=cfg.get('proxy') if isinstance(cfg, dict) else None)
    if res.get('ok'):
        _persist_creator_from_response(cfg, save_cfg, res.get('creator'))
        res = _strip_secret(res)
        res['me'] = creator_public(cfg)
    return res


def publish(cfg, save_cfg, body):
    if not isinstance(body, dict):
        return {'ok': False, 'error': 'Invalid publish request.'}
    kind = str(body.get('kind') or '').strip().lower()
    raw_payload = str(body.get('payload') or '').strip()
    if kind == 'outfit':
        import outfitshare
        try:
            outfitshare.decode(raw_payload)
        except Exception as e:
            return {'ok': False, 'error': 'Outfit code did not pass local check (%s).' % e}
    elif kind == 'vehicle':
        import vehicleshare
        try:
            vehicleshare.decode(raw_payload)
        except Exception as e:
            return {'ok': False, 'error': 'Vehicle code did not pass local check (%s).' % e}
    elif kind == 'avatar':
        import avatarshare
        try:
            avatarshare.decode(raw_payload)
        except Exception as e:
            return {'ok': False, 'error': 'Avatar code did not pass local check (%s).' % e}
    else:
        return {'ok': False, 'error': 'Share kind must be outfit, vehicle, or avatar.'}

    stored = _stored_creator(cfg)
    req_body = {
        'kind': kind,
        'title': str(body.get('title') or '').strip()[:80],
        'description': str(body.get('description') or '').strip()[:280],
        'tags': body.get('tags') or '',
        'payload': raw_payload,
        'meta': body.get('meta') if isinstance(body.get('meta'), dict) else {},
        'thumb': str(body.get('thumb') or '') if isinstance(body.get('thumb'), str) else '',
        'is_sensitive': bool(body.get('is_sensitive', False)),
        'creator_name': str(body.get('creator_name') or (stored['displayName'] if stored else 'Leonida Creator')).strip()[:40],
        'creator_bio': str(body.get('creator_bio') or (stored['bio'] if stored else '')).strip()[:200],
    }
    if stored:
        req_body['creator_code'] = stored['creatorCode']
        req_body['edit_token'] = stored['editToken']

    url = api_url(cfg) + '?action=publish'
    res = _http_json(url, 'POST', req_body, timeout=30, proxy=cfg.get('proxy') if isinstance(cfg, dict) else None)
    if res.get('ok'):
        _persist_creator_from_response(cfg, save_cfg, res.get('creator'))
        res = _strip_secret(res)
        res['me'] = creator_public(cfg)
    return res


def like(cfg, raw_code):
    code = normalize_code(raw_code)
    if not code or code.startswith('VC-'):
        return {'ok': False, 'error': 'Invalid share code.'}
    url = api_url(cfg) + '?action=like'
    return _http_json(url, 'POST', {'code': code}, proxy=cfg.get('proxy') if isinstance(cfg, dict) else None)


def report(cfg, raw_code, reason):
    code = normalize_code(raw_code)
    if not code or code.startswith('VC-'):
        return {'ok': False, 'error': 'Invalid share code.'}
    url = api_url(cfg) + '?action=report'
    return _http_json(url, 'POST', {'code': code, 'reason': str(reason or '')[:120]}, proxy=cfg.get('proxy') if isinstance(cfg, dict) else None)


def delete_share(cfg, raw_code):
    code = normalize_code(raw_code)
    if not code or code.startswith('VC-'):
        return {'ok': False, 'error': 'Invalid share code.'}
    stored = _stored_creator(cfg)
    if not stored:
        return {'ok': False, 'error': 'No Creator Code is registered on this computer yet.'}
    url = api_url(cfg) + '?action=delete'
    return _http_json(url, 'POST', {
        'code': code,
        'creator_code': stored['creatorCode'],
        'edit_token': stored['editToken'],
    }, proxy=cfg.get('proxy') if isinstance(cfg, dict) else None)
