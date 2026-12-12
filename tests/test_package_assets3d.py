# Vice Custom - Copyright (C) 2026 NexusRisen - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Tests for tools/package_assets3d.py: .glb validation, hash resolution, and manifest generation."""
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'engine'))
import package_assets3d as P  # noqa: E402


def make_glb(j, bin_bytes=b'abcd'):
    js = json.dumps(j).encode('utf-8')
    js += b' ' * ((4 - len(js) % 4) % 4)
    out = struct.pack('<II', len(js), 0x4E4F534A) + js
    if bin_bytes:
        bin_bytes += b'\0' * ((4 - len(bin_bytes) % 4) % 4)
        out += struct.pack('<II', len(bin_bytes), 0x004E4942) + bin_bytes
    return b'glTF' + struct.pack('<II', 2, 12 + len(out)) + out


GOOD_GLB = make_glb({
    'asset': {'version': '2.0'},
    'extensionsUsed': ['EXT_meshopt_compression'],
    'extensionsRequired': ['EXT_meshopt_compression'],
    'buffers': [{'byteLength': 4}],
    'bufferViews': [{'buffer': 0, 'byteLength': 4}],
})

BAD_DRACO_GLB = make_glb({
    'asset': {'version': '2.0'},
    'extensionsUsed': ['KHR_draco_mesh_compression'],
})


class PackageAssets3DTests(unittest.TestCase):
    def test_init_build_and_verify(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = P.init_folder(tmp)
            (root / 'bases' / 'lucia.glb').write_bytes(GOOD_GLB)
            (root / 'vehicles' / 'airbus.glb').write_bytes(GOOD_GLB)
            (root / 'vehicles' / '1234abcd_custom.glb').write_bytes(GOOD_GLB)
            (root / 'garments' / '01c26b79_nosehoop.glb').write_bytes(GOOD_GLB)
            (root / 'vehicles' / 'unknown_no_hash.glb').write_bytes(GOOD_GLB)

            rc = P.main([str(root)])
            self.assertEqual(rc, 0)
            m = json.loads((root / 'manifest.json').read_text('utf-8'))
            self.assertEqual(m['version'], 1)
            self.assertEqual(m['bases']['lucia']['file'], 'bases/lucia.glb')
            self.assertEqual(m['vehicles']['4c80eb0e']['file'], 'vehicles/airbus.glb')
            self.assertEqual(m['vehicles']['1234abcd']['file'], 'vehicles/1234abcd_custom.glb')
            self.assertEqual(m['garments']['01c26b79']['file'], 'garments/01c26b79_nosehoop.glb')

            checked, errs = P.verify_existing(root)
            self.assertEqual(checked, 4)
            self.assertEqual(errs, [])

    def test_rejects_draco_glb(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = P.init_folder(tmp)
            (root / 'vehicles' / '1234abcd.glb').write_bytes(BAD_DRACO_GLB)
            rc = P.main([str(root)])
            self.assertEqual(rc, 1)


if __name__ == '__main__':
    unittest.main()
