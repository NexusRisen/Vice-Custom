"""Exercise the body slider 3D preview with bundled Three.js and the real slider catalogue."""
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECK = r"""
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const read = p => readFileSync(p, 'utf8');
const three = read('ui/vendor/three/build/three.module.min.js');
const source = read('ui/body-preview.js').replace("import * as THREE from 'three';", '');
const moduleUrl = code => 'data:text/javascript;base64,' + Buffer.from(code).toString('base64');
globalThis.THREE = await import(moduleUrl(three));
const {bindShape, mannequin, poseDelta, blendPose} = await import(moduleUrl(source));
const home = () => [new THREE.Vector3(5,0,0), new THREE.Quaternion(), new THREE.Vector3(1,1,1)];
const rest = new Map([['chest', home()], ['head', home()]]);
const endpoint = (x, scale = 1) => ({chest:{t:[x,0,0], s:[scale,1,1]}, head:{t:[10,0,0]}});
const delta = (x, scale) => poseDelta(rest, endpoint(2), endpoint(x, scale));
const controls = new Map([['gcbreasts+1',delta(4,2)], ['gcchestheight+1',delta(3)],
                          ['gcweightchest+1',delta(6)], ['gcweightchest-1',delta(-1)]]);
const mix = values => blendPose(rest, controls, values);
assert.deepEqual(mix({'Chest: volume':0}).bones, {});
const combo = mix({'Chest: volume':.5, 'Chest: height':1}).bones;
assert.deepEqual(Object.keys(combo), ['chest']);
assert.deepEqual(combo.chest.t, [7,0,0]);
assert.deepEqual(combo.chest.s, [1.5,1,1]);
assert.equal(mix({'Weight: chest':-1}).bones.chest.t[0], 2);
assert.equal(mix({'Chest: volume':-1}).bones.chest.s[0], .5);
assert.deepEqual(mix({'Chest: lift':1}).fallback, {'Chest: lift':1});
assert.equal(rest.get('chest')[0].x, 5);
const {sliders} = JSON.parse(read('engine/bodysliders.json'));
for (const who of ['lucia', 'jason']) {
  const {root, arms} = mannequin(who);
  const apply = bindShape(root, arms);
  const snapshot = () => Buffer.concat(root.children.map(m => Buffer.from(m.geometry.attributes.position.array.buffer))).slice();
  const initial = snapshot();
  for (const {name} of sliders) {
    apply({[name]: 1});
    assert.equal(initial.equals(snapshot()), name.startsWith('Other:'), who + ' ' + name);
  }
  const all = Object.fromEntries(sliders.map(x => [x.name, 1]));
  apply(all);
  const combined = snapshot();
  for (const m of root.children) assert(m.geometry.attributes.position.array.every(Number.isFinite));
  apply({'Weight: belly': -1});
  apply(all);
  assert(combined.equals(snapshot()), 'dragging must not accumulate offsets');
  apply({});
  assert(initial.equals(snapshot()), 'undo must be exact');
}
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Preview(unittest.TestCase):
    def test_shape(self):
        result = subprocess.run(['node', '--input-type=module', '-e', CHECK], cwd=ROOT,
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr[-1200:])


if __name__ == '__main__':
    unittest.main()
