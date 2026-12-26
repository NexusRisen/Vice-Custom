"""Unit tests for engine/savetransfer.py (Re-Region & Account Transfer helpers)."""
import io
import struct
import sys
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(ROOT / 'tests'))

import encsave
import savetransfer
import synth


def _make_sfo(account_hex='0123456789abcdef', title_id='PPSA38500'):
    """Build a minimal valid PS5 param.sfo with ACCOUNT_ID (8 binary bytes) and TITLE_ID (UTF-8)."""
    entries = [
        ('ACCOUNT_ID', 0x004, bytes.fromhex(account_hex), 8),
        ('TITLE_ID', 0x204, title_id.encode('utf-8') + b'\x00', 12),
    ]
    key_blob = bytearray()
    key_offs = []
    for k, _, _, _ in entries:
        key_offs.append(len(key_blob))
        key_blob.extend(k.encode('ascii') + b'\x00')
    while len(key_blob) % 4:
        key_blob.append(0)

    data_blob = bytearray()
    data_offs = []
    for _, _, raw, mx in entries:
        data_offs.append(len(data_blob))
        padded = raw.ljust(mx, b'\x00')
        data_blob.extend(padded)

    key_table_off = 20 + 16 * len(entries)
    data_table_off = key_table_off + len(key_blob)
    hdr = struct.pack('<4sIIII', b'\x00PSF', 0x00000101, key_table_off, data_table_off, len(entries))
    idx = bytearray()
    for i, (_, fmt, raw, mx) in enumerate(entries):
        idx.extend(struct.pack('<HHIII', key_offs[i], fmt, len(raw), mx, data_offs[i]))
    return bytes(hdr + idx + key_blob + data_blob)


class SaveTransferTests(unittest.TestCase):
    def setUp(self):
        self.save = synth.container([
            (0x0635cbd9, b'{"$0x7a47cb05":{"$0x0635cbd9":{"cash":50000}}}'),
        ])

    def test_extract_raw_jsav_and_summarize(self):
        ext = savetransfer.extract_jsav('SARC0000', self.save)
        self.assertEqual(ext['kind'], 'jsav')
        self.assertEqual(ext['jsav'], self.save)
        summary = savetransfer.summarize_jsav(ext['jsav'], ext['sourceFormat'], 'SARC0000')
        self.assertTrue(summary['ok'])
        self.assertEqual(summary['sections'], 1)

    def test_extract_jsav_from_zip(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as zf:
            zf.writestr('backup/SARC0003', self.save)
        ext = savetransfer.extract_jsav('my_backup.zip', buf.getvalue())
        self.assertEqual(ext['kind'], 'jsav')
        self.assertEqual(ext['inner'], 'SARC0003')

    def test_detect_encrypted_ps5_image(self):
        img = bytearray(encsave.PFS_BLOCK)
        img[8:12] = encsave.PFS_MAGIC
        ext = savetransfer.extract_jsav('sdimg_SAVEDATASARC0001', bytes(img))
        self.assertEqual(ext['kind'], 'encrypted_ps5')
        self.assertEqual(ext['imageName'], 'sdimg_SAVEDATASARC0001')

    def test_reject_invalid_data(self):
        with self.assertRaises(savetransfer.TransferError):
            savetransfer.extract_jsav('random.bin', b'not a save at all')

    def test_flip_account_id_and_read_sfo(self):
        self.assertEqual(savetransfer.flip_account_id('0123456789abcdef'), 'efcdab8967452301')
        sfo = _make_sfo('0123456789abcdef', 'PPSA38500')
        info = savetransfer.read_sfo_info(sfo)
        self.assertEqual(info['accountId'], '0123456789abcdef')
        self.assertEqual(info['accountIdFlipped'], 'efcdab8967452301')
        self.assertEqual(info['titleId'], 'PPSA38500')


if __name__ == '__main__':
    unittest.main()
