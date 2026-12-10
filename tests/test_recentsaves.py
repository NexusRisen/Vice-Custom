# Vice Custom - Unit tests for engine/recentsaves.py & app integration (GNU GPL v3; see LICENSE).
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import app
import recentsaves


class TestRecentSaves(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name) / 'data'
        self.dl_dir = Path(self._tmp.name) / 'downloads'
        self.data_dir.mkdir()
        self.dl_dir.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def test_record_ps5_xbox_and_saved_copy_mirrors_to_downloads(self):
        e1 = recentsaves.record(
            self.data_dir, b'FAKE_SAVE_PS5', 'SARC0009',
            action='sent_ps5', platform='ps5', slot_file='sdimg_SAVEDATASARC0009',
            mission='Welcome to Leonida', changes=[{'label': 'Bank account', 'to': 2000000}],
            mirror_downloads=True, downloads_dir=self.dl_dir,
        )
        self.assertEqual(e1['action'], 'sent_ps5')
        self.assertEqual(e1['actionLabel'], 'Sent to PS5')
        self.assertEqual(e1['innerName'], 'SARC0009')
        self.assertIsNotNone(e1['downloadsPath'])
        dl_file = Path(e1['downloadsPath'])
        self.assertTrue(dl_file.is_file())
        self.assertEqual(dl_file.name, 'SARC0009')
        self.assertEqual(dl_file.read_bytes(), b'FAKE_SAVE_PS5')
        info_txt = (dl_file.parent / 'ViceCustom-Info.txt').read_text(encoding='utf-8')
        self.assertIn('Sent to PS5', info_txt)
        self.assertIn('Welcome to Leonida', info_txt)
        self.assertIn('Bank account: 2000000', info_txt)

        e2 = recentsaves.record(
            self.data_dir, b'FAKE_SAVE_XBOX', 'memory.dat',
            action='sent_xbox', platform='xbox', mission='Autosave Test',
            mirror_downloads=True, downloads_dir=self.dl_dir,
        )
        self.assertEqual(e2['actionLabel'], 'Sent to Xbox')
        self.assertEqual(e2['slotLabel'], 'Autosave')
        self.assertTrue(Path(e2['downloadsPath']).is_file())

        entries = recentsaves.list_entries(self.data_dir)
        self.assertEqual(len(entries), 2)
        self.assertEqual({e['id'] for e in entries}, {e1['id'], e2['id']})

    def test_saved_edit_checkpoint_deduplicates_per_session_and_slot(self):
        a = recentsaves.record(
            self.data_dir, b'WIP_V1', 'SARC0001',
            action='saved_edit', platform='local', mirror_downloads=False, session_key='sess1',
        )
        b = recentsaves.record(
            self.data_dir, b'WIP_V2', 'SARC0001',
            action='saved_edit', platform='local', mirror_downloads=False, session_key='sess1',
        )
        self.assertEqual(a['id'], b['id'])
        _, fp = recentsaves.get_entry(self.data_dir, b['id'])
        self.assertEqual(fp.read_bytes(), b'WIP_V2')
        self.assertEqual(len(recentsaves.list_entries(self.data_dir)), 1)

        # Explicit saved_copy with identical bytes replaces the redundant WIP entry (no duplicate card)
        c_same = recentsaves.record(
            self.data_dir, b'WIP_V2', 'SARC0001',
            action='saved_copy', platform='local', mirror_downloads=True,
            downloads_dir=self.dl_dir, session_key='sess1',
        )
        self.assertNotEqual(c_same['id'], b['id'])
        self.assertEqual(len(recentsaves.list_entries(self.data_dir)), 1)
        self.assertEqual(recentsaves.list_entries(self.data_dir)[0]['action'], 'saved_copy')

        # A second explicit saved_copy always stays as its own permanent snapshot
        c2 = recentsaves.record(
            self.data_dir, b'EXPLICIT_COPY', 'SARC0001',
            action='saved_copy', platform='local', mirror_downloads=True,
            downloads_dir=self.dl_dir, session_key='sess1',
            mission='SARC0001',
        )
        self.assertEqual(len(recentsaves.list_entries(self.data_dir)), 2)
        self.assertEqual(c2['mission'], '')
        self.assertNotIn('SARC0001_SARC0001', c2['downloadsPath'])

    def test_get_and_delete_validation_blocks_traversal(self):
        self.assertEqual(recentsaves.get_entry(self.data_dir, '../etc/passwd'), (None, None))
        self.assertFalse(recentsaves.delete_entry(self.data_dir, '../data'))
        ent = recentsaves.record(
            self.data_dir, b'DATA123', 'SARC0002',
            action='saved_copy', platform='local', mirror_downloads=True, downloads_dir=self.dl_dir,
        )
        dl_copy = Path(ent['downloadsPath'])
        self.assertTrue(recentsaves.delete_entry(self.data_dir, ent['id']))
        self.assertEqual(recentsaves.list_entries(self.data_dir), [])
        # Deleting from Recent Saves preserves the user's Downloads mirror copy
        self.assertTrue(dl_copy.is_file())

    def test_public_state_reports_recent_count(self):
        orig_data = app.DATA
        try:
            app.DATA = self.data_dir
            self.assertEqual(app.public_state()['recentSavesCount'], 0)
            recentsaves.record(
                self.data_dir, b'XYZ', 'SARC0000',
                action='sent_ps5', platform='ps5', mirror_downloads=False,
            )
            self.assertEqual(app.public_state()['recentSavesCount'], 1)
        finally:
            app.DATA = orig_data


if __name__ == '__main__':
    unittest.main()
