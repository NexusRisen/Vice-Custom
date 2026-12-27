"""Tests for automatic original unedited save backup before editing (engine/recentsaves.py)."""
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'engine'))
import recentsaves


class OriginalBackupTests(unittest.TestCase):
    def test_original_backup_archives_and_deduplicates(self):
        with tempfile.TemporaryDirectory() as td:
            data_dir = pathlib.Path(td) / 'data'
            dl_dir = pathlib.Path(td) / 'Downloads' / 'Vice Custom Saves'
            raw = b'JSAV' + b'\x00' * 128

            first = recentsaves.record(
                data_dir, raw, 'SARC0000',
                action='original_backup', platform='ps5', mission='The End of the Road',
                mirror_downloads=True, downloads_dir=dl_dir,
            )
            self.assertEqual(first['action'], 'original_backup')
            self.assertEqual(first['actionLabel'], 'Original backup (unedited)')
            self.assertTrue(first['downloadsPath'])
            self.assertIn('Original-Backup', first['downloadsPath'])
            self.assertTrue(pathlib.Path(first['downloadsPath']).is_file())
            self.assertEqual(pathlib.Path(first['downloadsPath']).read_bytes(), raw)

            # Re-downloading/reopening the exact same unedited save reuses the existing backup (no spam)
            second = recentsaves.record(
                data_dir, raw, 'SARC0000',
                action='original_backup', platform='ps5', mission='The End of the Road',
                mirror_downloads=True, downloads_dir=dl_dir,
            )
            self.assertEqual(second['id'], first['id'])
            self.assertEqual(len(recentsaves.list_entries(data_dir)), 1)

            # A different unedited save gets its own backup entry
            third = recentsaves.record(
                data_dir, b'JSAV' + b'\x01' * 128, 'SARC0000',
                action='original_backup', platform='ps5', mission='A Different Mission',
                mirror_downloads=True, downloads_dir=dl_dir,
            )
            self.assertNotEqual(third['id'], first['id'])
            self.assertEqual(len(recentsaves.list_entries(data_dir)), 2)

            # Reopening an already-saved edited file never spawns a duplicate 'original_backup' card
            edited_raw = b'JSAV' + b'\x02' * 128
            edited = recentsaves.record(
                data_dir, edited_raw, 'SARC0000',
                action='saved_edit', platform='local',
                mirror_downloads=False, session_key='sess-1',
            )
            self.assertEqual(len(recentsaves.list_entries(data_dir)), 3)
            dup = recentsaves.record(
                data_dir, edited_raw, 'SARC0000',
                action='original_backup', platform='local',
                mirror_downloads=True, downloads_dir=dl_dir,
            )
            self.assertEqual(dup['id'], edited['id'])
            self.assertEqual(len(recentsaves.list_entries(data_dir)), 3)


if __name__ == '__main__':
    unittest.main()
