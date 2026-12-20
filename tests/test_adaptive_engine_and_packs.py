import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'engine'))

import models3d
import packs3d

NODE = shutil.which('node')


class TestAdaptiveGpuEngine(unittest.TestCase):
    @unittest.skipUnless(NODE, 'node not installed')
    def test_gpu_classification_and_no_gpu_fallback(self):
        q3 = str(ROOT / 'ui' / 'quality3d.js')
        script = f"""
        const Q = require({json.dumps(q3)});
        const mem = {{}};
        const store = {{
          getItem: k => (k in mem ? mem[k] : null),
          setItem: (k, v) => {{ mem[k] = String(v); }},
          removeItem: k => {{ delete mem[k]; }},
        }};

        const noWebgl = Q.classifyGpu({{webgl: false}});
        const swift = Q.classifyGpu({{webgl: true, renderer: 'ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device))'}});
        const msBasic = Q.classifyGpu({{webgl: true, renderer: 'Microsoft Basic Render Driver'}});
        const intelUhd = Q.classifyGpu({{webgl: true, webgl2: true, renderer: 'ANGLE (Intel, Intel(R) UHD Graphics 630 Direct3D11)', maxTex: 16384, mem: 8}});
        const lowMem = Q.classifyGpu({{webgl: true, webgl2: true, renderer: 'Generic GPU', maxTex: 4096, mem: 4}});
        const rtx = Q.classifyGpu({{webgl: true, webgl2: true, renderer: 'ANGLE (NVIDIA, NVIDIA GeForce RTX 4070 Direct3D11)', maxTex: 16384, mem: 16}});

        const resAutoNoGpu = Q.resolveEngine({{store, probe: swift}});
        const resAutoIgpu = Q.resolveEngine({{store, probe: intelUhd}});
        const resAutoRtx = Q.resolveEngine({{store, probe: rtx}});

        Q.chooseEngine('3d-ultra', store);
        const resUltra = Q.resolveEngine({{store, probe: rtx}});
        const resUltraNoWebgl = Q.resolveEngine({{store, probe: noWebgl}});

        Q.fallbackToNoGpu('lost', store);
        const resFallback = Q.resolveEngine({{store, probe: rtx}});

        console.log(JSON.stringify({{
          noWebgl, swift, msBasic, intelUhd, lowMem, rtx,
          resAutoNoGpu, resAutoIgpu, resAutoRtx, resUltra, resUltraNoWebgl, resFallback,
        }}));
        """
        proc = subprocess.run([NODE, '-e', script], capture_output=True, text=True, check=True)
        out = json.loads(proc.stdout)

        self.assertEqual(out['noWebgl']['tier'], 'studio2d')
        self.assertFalse(out['noWebgl']['is3d'])
        self.assertEqual(out['swift']['tier'], 'studio2d')
        self.assertEqual(out['msBasic']['tier'], 'studio2d')

        self.assertEqual(out['intelUhd']['tier'], '3d-light')
        self.assertTrue(out['intelUhd']['is3d'])
        self.assertEqual(out['lowMem']['tier'], '3d-light')

        self.assertEqual(out['rtx']['tier'], '3d-balanced')
        self.assertTrue(out['rtx']['dedicated'])
        self.assertTrue(out['rtx']['highEnd'])
        self.assertTrue(out['rtx']['hdReady'])

        self.assertFalse(out['resAutoNoGpu']['is3d'])
        self.assertEqual(out['resAutoNoGpu']['active'], 'studio2d')

        self.assertTrue(out['resAutoIgpu']['is3d'])
        self.assertEqual(out['resAutoIgpu']['quality'], 'simple')
        self.assertFalse(out['resAutoIgpu']['useRoom'])
        self.assertTrue(out['resAutoIgpu']['useStudioBackdrop'])

        self.assertTrue(out['resAutoRtx']['is3d'])
        self.assertEqual(out['resAutoRtx']['quality'], 'web')
        self.assertTrue(out['resAutoRtx']['useRoom'])

        self.assertEqual(out['resUltra']['active'], '3d-ultra')
        self.assertEqual(out['resUltra']['quality'], 'hd')
        # Even if user picked 3d-ultra, if WebGL is totally absent it stays safe on studio2d
        self.assertEqual(out['resUltraNoWebgl']['active'], 'studio2d')
        self.assertFalse(out['resUltraNoWebgl']['is3d'])

        self.assertEqual(out['resFallback']['active'], 'studio2d')
        self.assertEqual(out['resFallback']['why'], 'lost')


class TestAddonPacksBackend(unittest.TestCase):
    def test_official_packs_manifest_and_all_7_glbs(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = {'assets3d': {'packsBase': 'http://127.0.0.1:1/assets3d/packs/'}}
            mf = packs3d.manifest(cfg, cache_root=Path(td))
            self.assertTrue(mf['ok'])
            self.assertEqual(mf['format'], 'vice-custom-packs/1')
            pack_ids = [p['id'] for p in mf['packs']]
            self.assertIn('police_emergency', pack_ids)
            self.assertIn('vehicle_lighting', pack_ids)
            self.assertIn('character_studio', pack_ids)

            glb_count = 0
            for pk in mf['packs']:
                for it in pk.get('items') or []:
                    if not it.get('file'):
                        continue
                    self.assertTrue(it['url'].startswith('/api/assets3d/packs/file/glb/'))
                    raw, ctype = packs3d.pack_file_bytes(cfg, it['file'], cache_root=Path(td))
                    self.assertEqual(ctype, 'model/gltf-binary')
                    self.assertIsNotNone(raw)
                    self.assertTrue(models3d.check_glb(raw))
                    glb_count += 1
            self.assertEqual(glb_count, 7)

    def test_traversal_and_custom_pack_validation(self):
        cfg = {'assets3d': {'packsBase': 'http://127.0.0.1:1/assets3d/packs/'}}
        for bad in ('../secret.glb', 'glb/../../x.glb', 'glb/bad.php', 'custom/../x.glb', ''):
            raw, ctype = packs3d.pack_file_bytes(cfg, bad)
            self.assertIsNone(raw)
            self.assertIsNone(ctype)

        with tempfile.TemporaryDirectory() as td:
            custom_dir = Path(td) / 'custom-packs'
            custom_dir.mkdir()
            # Copy a valid GLB + drop an invalid fake GLB
            good_src = ROOT / 'website' / 'assets3d' / 'packs' / 'glb' / 'police_lightbar_valor.glb'
            (custom_dir / 'my_custom_bar.glb').write_bytes(good_src.read_bytes())
            (custom_dir / 'corrupt_prop.glb').write_bytes(b'NOT_A_REAL_GLB_FILE_12345678901234567890')
            (custom_dir / 'pack.json').write_text(json.dumps({
                'items': [{'file': 'my_custom_bar.glb', 'name': 'My Custom Lightbar', 'anchor': 'roof'}]
            }), encoding='utf-8')

            mf = packs3d.manifest(cfg, cache_root=Path(td) / 'cache', custom_dir=custom_dir)
            ids = [x['id'] for x in mf['customItems']]
            self.assertIn('custom_my_custom_bar', ids)

            ok_raw, ok_ct = packs3d.pack_file_bytes(cfg, 'custom/my_custom_bar.glb', custom_dir=custom_dir)
            self.assertEqual(ok_ct, 'model/gltf-binary')
            self.assertIsNotNone(ok_raw)

            bad_raw, bad_ct = packs3d.pack_file_bytes(cfg, 'custom/corrupt_prop.glb', custom_dir=custom_dir)
            self.assertIsNone(bad_raw)
            self.assertIsNone(bad_ct)


if __name__ == '__main__':
    unittest.main()
