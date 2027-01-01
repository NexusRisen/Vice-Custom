"""Optional, local-only Garlic SaveMgr bridge. SaveMgr owns all image and second-layer work."""
import hashlib
import http.client
import ipaddress
import json
import re
from contextlib import contextmanager
from urllib.parse import urlencode

import gtatitles

MAX_FILE = 16 * 1024 * 1024
NETWORKS = tuple(ipaddress.ip_network(s) for s in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16'))


class Error(Exception):
    pass


class NoReply(Error):
    """The console may have received the request even though no reply arrived."""


def address(host):
    try:
        ip = ipaddress.IPv4Address(host) if isinstance(host, str) else None
    except ValueError:
        ip = None
    if not ip or not any(ip in net for net in NETWORKS):
        raise Error('Enter the private IPv4 address shown on your PS5.')
    return str(ip)


def inner(name):
    if name == 'sdimg_sce_sdmemory':
        return 'memory.dat'
    match = re.fullmatch(r'sdimg_SAVEDATA(SARC[0-9]{4})', name)
    return match.group(1) if match else None


class Client:
    def __init__(self, host):
        self.host = address(host)
        self.transfer = None
        self.mount_path = None

    def request(self, path, body=None, binary=False):
        headers = {'Origin': 'http://%s:8082' % self.host, 'X-Garlic-Local': '1',
                   'Connection': 'close'}
        if self.transfer:
            headers['X-Garlic-Transfer'] = self.transfer
        if body is not None:
            headers['Content-Type'] = 'application/octet-stream'
        conn = http.client.HTTPConnection(self.host, 8082, timeout=18)
        try:
            conn.request('GET' if body is None else 'POST', '/api/' + path, body, headers)
            reply = conn.getresponse()
            if reply.status != 200:
                raise Error('SaveMgr returned HTTP %d.' % reply.status)
            data = reply.read(MAX_FILE + 1)
            if not data or len(data) > MAX_FILE:
                raise Error('SaveMgr returned an empty or oversized response.')
            if binary and reply.headers.get_content_type() == 'application/octet-stream':
                return data
            result = json.loads(data)
            if not isinstance(result, dict):
                raise Error('Unexpected response from SaveMgr.')
            if 'error' in result or result.get('ok') is False:
                raise Error(str(result.get('error') or 'SaveMgr refused the request.')[:200])
            if binary:
                raise Error('SaveMgr did not return the selected file.')
            return result
        except (OSError, http.client.HTTPException) as exc:
            raise NoReply('Could not reach SaveMgr. Check the PS5 address and that SaveMgr is running.') from exc
        except (ValueError, RecursionError) as exc:
            raise Error('Invalid response from SaveMgr.') from exc
        finally:
            conn.close()

    def slots(self):
        users = self.request('users').get('users')
        saves = self.request('saves').get('saves')
        if not isinstance(users, list) or not isinstance(saves, list):
            raise Error('SaveMgr did not return its profiles and saves.')
        profiles = {u.get('id'): u.get('name') for u in users
                    if isinstance(u, dict) and isinstance(u.get('id'), str)}
        slots = {}
        for index, save in enumerate(saves):
            if not isinstance(save, dict) or save.get('type') != 'ps5':
                continue
            if save.get('usb') is not False or save.get('backup') is not False:
                continue
            title, uid, name, path = (save.get(k) for k in ('title_id', 'uid', 'save_name', 'path'))
            if title not in gtatitles.KNOWN or not all(isinstance(x, str) and x for x in (uid, name, path)):
                continue
            file = inner(name)
            if not file or uid not in profiles or not re.fullmatch(r'[a-fA-F0-9]{1,16}', uid):
                continue
            identity = json.dumps([self.host, uid, title, name, path]).encode()
            key = hashlib.sha256(identity).hexdigest()
            if key in slots:
                raise Error('SaveMgr returned duplicate slots. Refresh the list.')
            profile = profiles[uid]
            label = profile[:80] if isinstance(profile, str) and profile else 'PS5 profile'
            slots[key] = {'index': index, 'path': path, 'title': title, 'uid': uid, 'slot': name,
                          'name': file, 'profile': label, 'id': key}
        return slots

    def catalog(self):
        slots = sorted(self.slots().values(), key=lambda s: (s['profile'].casefold(), s['title'], s['name']))
        return [{k: slot[k] for k in ('id', 'profile', 'title', 'name')} for slot in slots]

    def finish(self, cancel=False):
        if self.mount_path:
            status = self.request('status')
            if status.get('mounted') is True:
                if status.get('save_path') != self.mount_path:
                    raise Error('A different save is mounted. Check SaveMgr before continuing.')
                if self.request('unmount').get('ok') is not True:
                    raise Error('SaveMgr could not unmount the save.')
            elif status.get('mounted') is not False:
                raise Error('SaveMgr did not confirm the mount status.')
            self.mount_path = None
        endpoint = 'transfer_cancel' if cancel else 'transfer_end'
        result = self.request(endpoint, b'')
        if result.get('ok') is not True or (cancel and result.get('cancelled') is not True):
            raise Error('SaveMgr did not confirm transfer cleanup.')
        self.transfer = None

    @contextmanager
    def mounted(self, key):
        slot = self.slots().get(key)
        if not slot:
            raise Error('The selected save is no longer available. Refresh the list.')
        if self.request('status').get('mounted') is not False:
            raise Error('Close the mounted save in SaveMgr first.')
        start = self.request('transfer_begin', b'')
        token = start.get('id')
        if start.get('ok') is not True or not isinstance(token, str) or not re.fullmatch(r'[0-9a-fA-F]{16}', token):
            raise Error('SaveMgr did not confirm a new transfer.')
        self.transfer = token
        query = {k: slot[k] for k in ('title', 'uid', 'slot', 'name')}
        completed = False
        try:
            # The slot arguments make SaveMgr itself reject an index that changed after /saves.
            try:
                mounted = self.request('mount?' + urlencode(dict(idx=slot['index'], **query)))
            except NoReply:
                self.mount_path = slot['path']
                raise
            self.mount_path = slot['path']
            if mounted.get('title_id') != slot['title'] or mounted.get('save_name') != slot['slot']:
                raise Error('SaveMgr mounted an unexpected slot. No edits were sent.')
            yield slot, query
            completed = True
        finally:
            try:
                self.finish(cancel=not completed)
            except Error as exc:
                raise Error('SaveMgr cleanup needs attention. Check the console and retry cleanup. '
                            'An upload may already have been applied. ' + str(exc)) from exc

    def pull(self, key):
        with self.mounted(key) as (slot, query):
            data = self.request('plugins/read?' + urlencode(query), b'', binary=True)
        return slot, data

    def push(self, key, original_hash, edited):
        if not 0 < len(edited) <= MAX_FILE:
            raise Error('SaveMgr accepts files up to 16 MiB.')
        with self.mounted(key) as (_, query):
            original = self.request('plugins/read?' + urlencode(query), b'', binary=True)
            if hashlib.sha256(original).hexdigest() != original_hash:
                raise Error('The PS5 save changed since you opened it. Export your edits and reopen the save.')
            # SaveMgr compares these original bytes again at the moment of replacement.
            try:
                result = self.request('plugins/apply?' + urlencode(dict(query, size=len(original))), original + edited)
            except NoReply as exc:
                raise Error('The PS5 may have received the edit. Check the save in SaveMgr before retrying.') from exc
            if result.get('ok') is not True:
                raise Error('SaveMgr did not confirm the replacement.')
