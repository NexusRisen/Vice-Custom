# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Tests for the experimental replace-without-deleting send-back preparation."""
import json
import shutil
import sqlite3
import struct
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(ROOT / 'vendor'))

import app as sg_app
import savetimes
from poc import dt_metadata


def make_gfp5(entry_id, path, size, mtime, atime=0, ctime=0, final=False):
    h = bytearray(1304)
    struct.pack_into('<I', h, 0, 0x35504647)
    struct.pack_into('<I', h, 4, entry_id)
    if final:
        h[274] = 1
        return h.hex()
    struct.pack_into('<Q', h, 0x20, size)
    struct.pack_into('<Q', h, 0xC0, atime)
    struct.pack_into('<Q', h, 0xD0, mtime)
    struct.pack_into('<Q', h, 0xE0, ctime)
    struct.pack_into('<Q', h, 0xF0, size)
    struct.pack_into('<H', h, 0x110, 0x8180)
    enc = path.encode()
    h[276:276 + len(enc)] = enc
    return h.hex()


class OverwriteUploadTests(unittest.TestCase):
    def test_bumps_catalogue_headers_and_device_id_and_survives_dt_source_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            meta_db = tmp_path / 'generated-metadata.db'
            shutil.copyfile(ROOT / 'vendor' / 'poc' / 'templates' / 'single-save.db', meta_db)

            old_ts = 1778473214
            now_ts = 1796100000
            entry_id = 137
            save_path = '/user/home/138c0dbf/savedata_prospero/PPSA01289/sdimg_sce_sdmemory'
            payload = tmp_path / 'sdimg_sce_sdmemory'
            payload.write_bytes(b'A' * 4096)

            with closing(sqlite3.connect(meta_db)) as db:
                orig_dev = db.execute('SELECT device_id FROM device_info_tbl').fetchone()[0]
                db.execute('UPDATE users_savedata_tbl SET already_exists = 1, last_modified_time = ?', (old_ts,))
                db.commit()

            manifest_path = tmp_path / 'generated-upload-manifest.json'
            manifest_doc = {
                str(entry_id): {
                    'files': [
                        {
                            'path': save_path,
                            'file': 'sdimg_sce_sdmemory',
                            'size': 4096,
                            'sha256': '',
                            'header': make_gfp5(entry_id, save_path, 4096, old_ts, atime=old_ts, ctime=0),
                        }
                    ],
                    'final_header': make_gfp5(entry_id, '', 0, 0, final=True),
                }
            }
            manifest_path.write_text(json.dumps(manifest_doc, indent=2) + '\n', encoding='utf-8')

            got_old, got_new, updated = sg_app.prepare_overwrite_upload(meta_db, manifest_path, now=now_ts)

            self.assertEqual(got_old, old_ts)
            self.assertEqual(got_new, now_ts + 3600)
            self.assertEqual(updated, 1)

            with closing(sqlite3.connect(meta_db)) as db:
                new_dev = db.execute('SELECT device_id FROM device_info_tbl').fetchone()[0]
                already, lmt = db.execute('SELECT already_exists, last_modified_time FROM users_savedata_tbl').fetchone()
            self.assertNotEqual(new_dev, orig_dev)
            self.assertEqual(len(new_dev), 32)
            self.assertEqual(already, 0)
            self.assertEqual(lmt, got_new)

            after_doc = json.loads(manifest_path.read_text('utf-8'))
            item = after_doc[str(entry_id)]['files'][0]
            hdr = bytes.fromhex(item['header'])
            self.assertEqual(struct.unpack_from('<Q', hdr, savetimes.HEADER_MTIME)[0], got_new)
            self.assertEqual(struct.unpack_from('<Q', hdr, 0xC0)[0], got_new)   # valid atime bumped
            self.assertEqual(struct.unpack_from('<Q', hdr, 0xE0)[0], 0)         # zero ctime left alone
            self.assertEqual(struct.unpack_from('<Q', hdr, 0x20)[0], 4096)
            self.assertEqual(struct.unpack_from('<Q', hdr, 0xF0)[0], 4096)
            self.assertEqual(after_doc[str(entry_id)]['final_header'], manifest_doc[str(entry_id)]['final_header'])

            # Simulate what dt_source.py does right before streaming: validate_payload + sync_upload_metadata
            dt_metadata.validate_payload(payload, entry_id, item)
            dt_metadata.sync_upload_metadata(meta_db, entry_id, after_doc)

            hdr_after_sync = bytes.fromhex(item['header'])
            self.assertEqual(struct.unpack_from('<Q', hdr_after_sync, savetimes.HEADER_MTIME)[0], got_new)
            with closing(sqlite3.connect(meta_db)) as db:
                lmt_after_sync = db.execute('SELECT last_modified_time FROM users_savedata_tbl').fetchone()[0]
            self.assertEqual(lmt_after_sync, got_new)

    def test_stays_ahead_when_console_clock_is_ahead_of_pc(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            meta_db = tmp_path / 'generated-metadata.db'
            shutil.copyfile(ROOT / 'vendor' / 'poc' / 'templates' / 'single-save.db', meta_db)

            future_console_ts = 1800000000
            pc_now = 1796100000
            with closing(sqlite3.connect(meta_db)) as db:
                db.execute('UPDATE users_savedata_tbl SET last_modified_time = ?', (future_console_ts,))
                db.commit()

            manifest_path = tmp_path / 'generated-upload-manifest.json'
            manifest_path.write_text('{}\n', encoding='utf-8')

            got_old, got_new, updated = sg_app.prepare_overwrite_upload(meta_db, manifest_path, now=pc_now)
            self.assertEqual(got_old, future_console_ts)
            self.assertEqual(got_new, future_console_ts + 3600)
            self.assertEqual(updated, 0)


if __name__ == '__main__':
    unittest.main()
