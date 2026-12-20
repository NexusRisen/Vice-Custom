#!/usr/bin/env python3
"""Generate Vice Custom Add-On Pack PBR glTF 2.0 (.glb) 3D models & manifests for vicecustom.net/assets3d/packs/.

Zero external dependencies (pure Python stdlib). Every output GLB is self-contained (all buffers
embedded, no external URIs, no required decoder extensions) and verified against engine/models3d.py check_glb().
"""
from __future__ import annotations

import json
import math
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_ROOT = ROOT / 'website' / 'assets3d'
PACKS_DIR = OUT_ROOT / 'packs'
GLB_DIR = PACKS_DIR / 'glb'


class GlbBuilder:
    """Minimal spec-compliant glTF 2.0 binary (.glb) builder with PBR materials and semantic mesh names."""

    def __init__(self, generator: str = 'ViceCustom-PacksBuilder/1.0'):
        self.generator = generator
        self.materials: list[dict] = []
        self.mat_index: dict[str, int] = {}
        self.meshes: list[dict] = []
        self.nodes: list[dict] = []
        self.accessors: list[dict] = []
        self.buffer_views: list[dict] = []
        self.bin_chunks: list[bytes] = []
        self.bin_offset = 0

    def add_material(
        self,
        name: str,
        base_color: tuple[float, float, float, float],
        metallic: float = 0.2,
        roughness: float = 0.4,
        emissive: tuple[float, float, float] | None = None,
        alpha_mode: str | None = None,
        double_sided: bool = False,
    ) -> int:
        if name in self.mat_index:
            return self.mat_index[name]
        mat: dict = {
            'name': name,
            'pbrMetallicRoughness': {
                'baseColorFactor': [round(float(x), 4) for x in base_color],
                'metallicFactor': round(float(metallic), 4),
                'roughnessFactor': round(float(roughness), 4),
            },
        }
        if emissive is not None:
            mat['emissiveFactor'] = [round(float(x), 4) for x in emissive]
        if alpha_mode:
            mat['alphaMode'] = alpha_mode
        if double_sided:
            mat['doubleSided'] = True
        idx = len(self.materials)
        self.materials.append(mat)
        self.mat_index[name] = idx
        return idx

    def _append_bytes(self, data: bytes, target: int) -> int:
        pad = (4 - (self.bin_offset % 4)) % 4
        if pad:
            self.bin_chunks.append(b'\x00' * pad)
            self.bin_offset += pad
        offset = self.bin_offset
        self.bin_chunks.append(data)
        self.bin_offset += len(data)
        bv_idx = len(self.buffer_views)
        self.buffer_views.append({
            'buffer': 0,
            'byteOffset': offset,
            'byteLength': len(data),
            'target': target,
        })
        return bv_idx

    def add_mesh(
        self,
        name: str,
        positions: list[tuple[float, float, float]],
        normals: list[tuple[float, float, float]],
        indices: list[int],
        material_idx: int,
    ) -> int:
        pos_bytes = b''.join(struct.pack('<3f', *p) for p in positions)
        nrm_bytes = b''.join(struct.pack('<3f', *n) for n in normals)
        if len(positions) < 65536:
            idx_bytes = b''.join(struct.pack('<H', i) for i in indices)
            idx_comp = 5123  # UNSIGNED_SHORT
        else:
            idx_bytes = b''.join(struct.pack('<I', i) for i in indices)
            idx_comp = 5125  # UNSIGNED_INT

        bv_pos = self._append_bytes(pos_bytes, 34962)  # ARRAY_BUFFER
        bv_nrm = self._append_bytes(nrm_bytes, 34962)
        bv_idx = self._append_bytes(idx_bytes, 34963)  # ELEMENT_ARRAY_BUFFER

        xs = [p[0] for p in positions]
        ys = [p[1] for p in positions]
        zs = [p[2] for p in positions]

        acc_pos = len(self.accessors)
        self.accessors.append({
            'bufferView': bv_pos,
            'componentType': 5126,
            'count': len(positions),
            'type': 'VEC3',
            'min': [min(xs), min(ys), min(zs)],
            'max': [max(xs), max(ys), max(zs)],
        })
        acc_nrm = len(self.accessors)
        self.accessors.append({
            'bufferView': bv_nrm,
            'componentType': 5126,
            'count': len(normals),
            'type': 'VEC3',
        })
        acc_idx = len(self.accessors)
        self.accessors.append({
            'bufferView': bv_idx,
            'componentType': idx_comp,
            'count': len(indices),
            'type': 'SCALAR',
        })

        mesh_idx = len(self.meshes)
        self.meshes.append({
            'name': name,
            'primitives': [{
                'attributes': {'POSITION': acc_pos, 'NORMAL': acc_nrm},
                'indices': acc_idx,
                'material': material_idx,
            }],
        })
        node_idx = len(self.nodes)
        self.nodes.append({'name': name, 'mesh': mesh_idx})
        return node_idx

    def add_box(
        self,
        name: str,
        cx: float,
        cy: float,
        cz: float,
        sx: float,
        sy: float,
        sz: float,
        material_idx: int,
        rot_y: float = 0.0,
        rot_x: float = 0.0,
    ) -> int:
        hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
        # 6 faces, 4 verts each (flat sharp normals)
        faces = [
            ((0, 0, 1), [(-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz)]),
            ((0, 0, -1), [(hx, -hy, -hz), (-hx, -hy, -hz), (-hx, hy, -hz), (hx, hy, -hz)]),
            ((1, 0, 0), [(hx, -hy, hz), (hx, -hy, -hz), (hx, hy, -hz), (hx, hy, hz)]),
            ((-1, 0, 0), [(-hx, -hy, -hz), (-hx, -hy, hz), (-hx, hy, hz), (-hx, hy, -hz)]),
            ((0, 1, 0), [(-hx, hy, hz), (hx, hy, hz), (hx, hy, -hz), (-hx, hy, -hz)]),
            ((0, -1, 0), [(-hx, -hy, -hz), (hx, -hy, -hz), (hx, -hy, hz), (-hx, -hy, hz)]),
        ]
        cy_r, sy_r = math.cos(rot_y), math.sin(rot_y)
        cx_r, sx_r = math.cos(rot_x), math.sin(rot_x)

        def xform_v(x: float, y: float, z: float) -> tuple[float, float, float]:
            # Rotate X then Y then translate
            y1 = y * cx_r - z * sx_r
            z1 = y * sx_r + z * cx_r
            x2 = x * cy_r + z1 * sy_r
            z2 = -x * sy_r + z1 * cy_r
            return (x2 + cx, y1 + cy, z2 + cz)

        def xform_n(nx: float, ny: float, nz: float) -> tuple[float, float, float]:
            y1 = ny * cx_r - nz * sx_r
            z1 = ny * sx_r + nz * cx_r
            x2 = nx * cy_r + z1 * sy_r
            z2 = -nx * sy_r + z1 * cy_r
            ln = math.sqrt(x2 * x2 + y1 * y1 + z2 * z2) or 1.0
            return (x2 / ln, y1 / ln, z2 / ln)

        positions: list[tuple[float, float, float]] = []
        normals: list[tuple[float, float, float]] = []
        indices: list[int] = []
        for nrm, verts in faces:
            base = len(positions)
            tn = xform_n(*nrm)
            for v in verts:
                positions.append(xform_v(*v))
                normals.append(tn)
            indices.extend([base, base + 1, base + 2, base, base + 2, base + 3])
        return self.add_mesh(name, positions, normals, indices, material_idx)

    def add_cylinder(
        self,
        name: str,
        cx: float,
        cy: float,
        cz: float,
        r_top: float,
        r_bot: float,
        height: float,
        material_idx: int,
        segs: int = 24,
        axis: str = 'y',
    ) -> int:
        hy = height * 0.5
        positions: list[tuple[float, float, float]] = []
        normals: list[tuple[float, float, float]] = []
        indices: list[int] = []

        def orient(x: float, y: float, z: float) -> tuple[float, float, float]:
            if axis == 'x':
                return (y, x, z)
            if axis == 'z':
                return (x, z, y)
            return (x, y, z)

        def pt(x: float, y: float, z: float) -> tuple[float, float, float]:
            ox, oy, oz = orient(x, y, z)
            return (ox + cx, oy + cy, oz + cz)

        def nrm(x: float, y: float, z: float) -> tuple[float, float, float]:
            ox, oy, oz = orient(x, y, z)
            ln = math.sqrt(ox * ox + oy * oy + oz * oz) or 1.0
            return (ox / ln, oy / ln, oz / ln)

        # Side wall
        slope = (r_bot - r_top) / max(height, 1e-6)
        side_base = len(positions)
        for i in range(segs + 1):
            a = (2.0 * math.pi * i) / segs
            ca, sa = math.cos(a), math.sin(a)
            nv = nrm(ca, slope, sa)
            positions.append(pt(r_bot * ca, -hy, r_bot * sa))
            normals.append(nv)
            positions.append(pt(r_top * ca, hy, r_top * sa))
            normals.append(nv)
        for i in range(segs):
            b = side_base + i * 2
            indices.extend([b, b + 2, b + 3, b, b + 3, b + 1])

        # Top cap
        if r_top > 1e-5:
            tc = len(positions)
            positions.append(pt(0.0, hy, 0.0))
            normals.append(nrm(0.0, 1.0, 0.0))
            for i in range(segs + 1):
                a = (2.0 * math.pi * i) / segs
                positions.append(pt(r_top * math.cos(a), hy, r_top * math.sin(a)))
                normals.append(nrm(0.0, 1.0, 0.0))
            for i in range(segs):
                indices.extend([tc, tc + 1 + i + 1, tc + 1 + i])

        # Bottom cap
        if r_bot > 1e-5:
            bc = len(positions)
            positions.append(pt(0.0, -hy, 0.0))
            normals.append(nrm(0.0, -1.0, 0.0))
            for i in range(segs + 1):
                a = (2.0 * math.pi * i) / segs
                positions.append(pt(r_bot * math.cos(a), -hy, r_bot * math.sin(a)))
                normals.append(nrm(0.0, -1.0, 0.0))
            for i in range(segs):
                indices.extend([bc, bc + 1 + i, bc + 1 + i + 1])

        return self.add_mesh(name, positions, normals, indices, material_idx)

    def to_glb(self) -> bytes:
        bin_body = b''.join(self.bin_chunks)
        bin_pad = (4 - (len(bin_body) % 4)) % 4
        bin_body += b'\x00' * bin_pad

        doc = {
            'asset': {'version': '2.0', 'generator': self.generator},
            'scene': 0,
            'scenes': [{'nodes': list(range(len(self.nodes)))}],
            'nodes': self.nodes,
            'meshes': self.meshes,
            'materials': self.materials,
            'accessors': self.accessors,
            'bufferViews': self.buffer_views,
            'buffers': [{'byteLength': len(bin_body)}],
        }
        json_bytes = json.dumps(doc, separators=(',', ':')).encode('utf-8')
        json_pad = (4 - (len(json_bytes) % 4)) % 4
        json_bytes += b' ' * json_pad

        total_len = 12 + 8 + len(json_bytes) + 8 + len(bin_body)
        header = struct.pack('<3I', 0x46546C67, 2, total_len)
        j_chunk = struct.pack('<2I', len(json_bytes), 0x4E4F534A) + json_bytes
        b_chunk = struct.pack('<2I', len(bin_body), 0x004E4942) + bin_body
        return header + j_chunk + b_chunk


def build_valor_lightbar() -> bytes:
    """Modern V-shaped Federal Signal Valor style LED lightbar (width ~1.18m, y=0 at roof mount)."""
    g = GlbBuilder()
    m_frame = g.add_material('housing_black', (0.07, 0.08, 0.10, 1.0), metallic=0.65, roughness=0.35)
    m_chrome = g.add_material('chrome_mount', (0.78, 0.81, 0.85, 1.0), metallic=0.92, roughness=0.18)
    m_red = g.add_material('siren_l_red', (0.95, 0.10, 0.12, 0.86), metallic=0.1, roughness=0.12, emissive=(0.9, 0.08, 0.08), alpha_mode='BLEND')
    m_blue = g.add_material('siren_r_blue', (0.08, 0.30, 0.98, 0.86), metallic=0.1, roughness=0.12, emissive=(0.08, 0.25, 0.95), alpha_mode='BLEND')
    m_white = g.add_material('siren_c_white', (0.96, 0.98, 1.0, 0.90), metallic=0.05, roughness=0.1, emissive=(0.85, 0.92, 1.0), alpha_mode='BLEND')

    # Twin roof mounting feet + rubber pads
    for sx in (-0.46, 0.46):
        g.add_box(f'mount_pad_{"l" if sx < 0 else "r"}', sx, 0.015, 0.02, 0.12, 0.03, 0.20, m_frame)
        g.add_box(f'mount_bracket_{"l" if sx < 0 else "r"}', sx, 0.045, 0.02, 0.06, 0.04, 0.14, m_chrome)

    # Angled V-shape aluminum top/bottom chassis plates
    g.add_box('frame_l_bot', -0.29, 0.068, 0.01, 0.62, 0.018, 0.22, m_frame, rot_y=0.22)
    g.add_box('frame_l_top', -0.29, 0.128, 0.01, 0.62, 0.016, 0.22, m_frame, rot_y=0.22)
    g.add_box('frame_r_bot', 0.29, 0.068, 0.01, 0.62, 0.018, 0.22, m_frame, rot_y=-0.22)
    g.add_box('frame_r_top', 0.29, 0.128, 0.01, 0.62, 0.016, 0.22, m_frame, rot_y=-0.22)
    g.add_box('frame_center', 0.0, 0.098, -0.055, 0.16, 0.072, 0.18, m_frame)

    # Left red LED modules (front, corner, rear)
    g.add_box('siren_l_outer', -0.47, 0.098, 0.052, 0.20, 0.046, 0.19, m_red, rot_y=0.22)
    g.add_box('siren_l_inner', -0.21, 0.098, -0.008, 0.24, 0.046, 0.19, m_red, rot_y=0.22)
    # Right blue LED modules
    g.add_box('siren_r_outer', 0.47, 0.098, 0.052, 0.20, 0.046, 0.19, m_blue, rot_y=-0.22)
    g.add_box('siren_r_inner', 0.21, 0.098, -0.008, 0.24, 0.046, 0.19, m_blue, rot_y=-0.22)
    # Center front takedown + rear traffic advisor LEDs
    g.add_box('siren_c_takedown', 0.0, 0.098, -0.148, 0.14, 0.036, 0.025, m_white)
    g.add_box('siren_c_rear', 0.0, 0.098, 0.042, 0.14, 0.036, 0.025, m_white)
    return g.to_glb()


def build_slim_lightbar() -> bytes:
    """Low-profile Whelen Legacy style linear slim LED bar."""
    g = GlbBuilder()
    m_frame = g.add_material('housing_black', (0.06, 0.07, 0.09, 1.0), metallic=0.72, roughness=0.30)
    m_red = g.add_material('siren_l_red', (0.95, 0.10, 0.12, 0.88), metallic=0.1, roughness=0.1, emissive=(0.95, 0.08, 0.08), alpha_mode='BLEND')
    m_blue = g.add_material('siren_r_blue', (0.08, 0.30, 0.98, 0.88), metallic=0.1, roughness=0.1, emissive=(0.08, 0.28, 0.98), alpha_mode='BLEND')
    m_white = g.add_material('siren_c_white', (0.96, 0.98, 1.0, 0.92), metallic=0.05, roughness=0.1, emissive=(0.90, 0.95, 1.0), alpha_mode='BLEND')

    for sx in (-0.48, 0.48):
        g.add_box(f'mount_{"l" if sx < 0 else "r"}', sx, 0.02, 0.0, 0.09, 0.04, 0.18, m_frame)
    g.add_box('chassis_bot', 0.0, 0.045, 0.0, 1.18, 0.014, 0.24, m_frame)
    g.add_box('chassis_top', 0.0, 0.095, 0.0, 1.16, 0.014, 0.22, m_frame)
    g.add_box('siren_l_outer', -0.44, 0.070, 0.0, 0.28, 0.038, 0.23, m_red)
    g.add_box('siren_l_inner', -0.18, 0.070, 0.0, 0.22, 0.038, 0.23, m_red)
    g.add_box('siren_r_outer', 0.44, 0.070, 0.0, 0.28, 0.038, 0.23, m_blue)
    g.add_box('siren_r_inner', 0.18, 0.070, 0.0, 0.22, 0.038, 0.23, m_blue)
    g.add_box('siren_c_center', 0.0, 0.070, 0.0, 0.12, 0.038, 0.235, m_white)
    return g.to_glb()


def build_classic_lightbar() -> bytes:
    """Retro Vice City twin-rotator aero lightbar with chrome center speaker."""
    g = GlbBuilder()
    m_frame = g.add_material('housing_black', (0.10, 0.10, 0.12, 1.0), metallic=0.55, roughness=0.4)
    m_chrome = g.add_material('chrome_speaker', (0.82, 0.85, 0.88, 1.0), metallic=0.95, roughness=0.14)
    m_red = g.add_material('siren_l_dome', (0.96, 0.12, 0.10, 0.84), metallic=0.05, roughness=0.12, emissive=(0.9, 0.1, 0.08), alpha_mode='BLEND')
    m_blue = g.add_material('siren_r_dome', (0.10, 0.34, 0.98, 0.84), metallic=0.05, roughness=0.12, emissive=(0.1, 0.3, 0.95), alpha_mode='BLEND')

    for sx in (-0.45, 0.45):
        g.add_box(f'clamp_{"l" if sx < 0 else "r"}', sx, 0.025, 0.0, 0.08, 0.05, 0.22, m_chrome)
    g.add_box('base_rail', 0.0, 0.055, 0.0, 1.16, 0.022, 0.25, m_frame)
    g.add_box('center_speaker', 0.0, 0.115, 0.0, 0.22, 0.10, 0.24, m_chrome)
    g.add_box('siren_l_dome', -0.35, 0.120, 0.0, 0.44, 0.11, 0.24, m_red)
    g.add_box('siren_r_dome', 0.35, 0.120, 0.0, 0.44, 0.11, 0.24, m_blue)
    return g.to_glb()


def build_pushbar() -> bytes:
    """Heavy-duty PIT pushbar / ram bar with integrated dual grille LED strobe pods."""
    g = GlbBuilder()
    m_steel = g.add_material('pushbar_steel', (0.08, 0.09, 0.10, 1.0), metallic=0.72, roughness=0.38)
    m_pad = g.add_material('pushbar_rubber', (0.04, 0.04, 0.05, 1.0), metallic=0.05, roughness=0.88)
    m_red = g.add_material('siren_l_grille', (0.95, 0.10, 0.12, 0.92), metallic=0.1, roughness=0.12, emissive=(0.92, 0.08, 0.08))
    m_blue = g.add_material('siren_r_grille', (0.08, 0.30, 0.98, 0.92), metallic=0.1, roughness=0.12, emissive=(0.08, 0.28, 0.96))

    # Vertical heavy-duty uprights + rubber bumper pads (centered at z=0, faces -z)
    for sx, side in ((-0.38, 'l'), (0.38, 'r')):
        g.add_box(f'upright_{side}', sx, 0.26, 0.0, 0.055, 0.52, 0.16, m_steel)
        g.add_box(f'rubber_{side}', sx, 0.26, -0.09, 0.062, 0.48, 0.035, m_pad)
        # Mounting strut back toward bumper
        g.add_box(f'strut_{side}', sx, 0.16, 0.12, 0.045, 0.08, 0.18, m_steel)

    # Upper, middle & lower horizontal steel crossbars
    g.add_cylinder('bar_top', 0.0, 0.47, -0.02, 0.026, 0.026, 0.80, m_steel, segs=16, axis='x')
    g.add_cylinder('bar_mid', 0.0, 0.28, -0.03, 0.024, 0.024, 0.80, m_steel, segs=16, axis='x')
    g.add_cylinder('bar_bot', 0.0, 0.08, -0.02, 0.024, 0.024, 0.78, m_steel, segs=16, axis='x')

    # Side headlight wraparound wings
    for sx, side in ((-0.58, 'l'), (0.58, 'r')):
        g.add_cylinder(f'wing_top_{side}', sx, 0.42, 0.06, 0.018, 0.018, 0.38, m_steel, segs=12, axis='x')
        g.add_cylinder(f'wing_bot_{side}', sx, 0.24, 0.06, 0.018, 0.018, 0.38, m_steel, segs=12, axis='x')
        g.add_box(f'wing_end_{side}', sx + (-0.18 if sx < 0 else 0.18), 0.33, 0.08, 0.03, 0.20, 0.04, m_steel)

    # Integrated left/right LED grille strobe pods on top bar
    g.add_box('siren_l_grille', -0.20, 0.47, -0.065, 0.13, 0.038, 0.035, m_red)
    g.add_box('siren_r_grille', 0.20, 0.47, -0.065, 0.13, 0.038, 0.035, m_blue)
    return g.to_glb()


def build_spotlight() -> bytes:
    """Tactical A-pillar police spotlight (chrome/black housing + glowing forward lens)."""
    g = GlbBuilder()
    m_black = g.add_material('spot_housing', (0.07, 0.07, 0.08, 1.0), metallic=0.65, roughness=0.35)
    m_chrome = g.add_material('spot_chrome', (0.85, 0.87, 0.90, 1.0), metallic=0.94, roughness=0.14)
    m_lens = g.add_material('spotlight_lens', (0.98, 0.99, 1.0, 0.95), metallic=0.05, roughness=0.08, emissive=(0.95, 0.96, 1.0))

    g.add_cylinder('arm_shaft', 0.0, 0.0, 0.04, 0.014, 0.014, 0.16, m_chrome, segs=12, axis='z')
    g.add_cylinder('lamp_body', 0.0, 0.03, -0.04, 0.075, 0.048, 0.11, m_black, segs=20, axis='z')
    g.add_cylinder('lamp_bezel', 0.0, 0.03, -0.095, 0.078, 0.078, 0.022, m_chrome, segs=20, axis='z')
    g.add_cylinder('spotlight_lens', 0.0, 0.03, -0.106, 0.068, 0.068, 0.010, m_lens, segs=20, axis='z')
    return g.to_glb()


def build_antennas() -> bytes:
    """Roof comms whip antennas + sharkfin + twin ALPR camera pods."""
    g = GlbBuilder()
    m_dark = g.add_material('antenna_black', (0.08, 0.08, 0.09, 1.0), metallic=0.55, roughness=0.40)
    m_lens = g.add_material('alpr_lens', (0.12, 0.18, 0.28, 1.0), metallic=0.85, roughness=0.12, emissive=(0.08, 0.16, 0.26))

    # Center sharkfin + twin whip masts
    g.add_box('sharkfin', 0.0, 0.035, 0.0, 0.045, 0.07, 0.16, m_dark)
    for sx, side in ((-0.26, 'l'), (0.26, 'r')):
        g.add_cylinder(f'mast_base_{side}', sx, 0.015, 0.04, 0.024, 0.030, 0.03, m_dark, segs=14)
        g.add_cylinder(f'whip_{side}', sx, 0.25, 0.04, 0.003, 0.006, 0.46, m_dark, segs=10)
    # Corner ALPR license plate reader pods
    for sx, side, ry in ((-0.40, 'l', 0.42), (0.40, 'r', -0.42)):
        g.add_box(f'alpr_body_{side}', sx, 0.045, -0.05, 0.10, 0.065, 0.14, m_dark, rot_y=ry)
        g.add_box(f'alpr_lens_{side}', sx, 0.045, -0.12, 0.07, 0.04, 0.018, m_lens, rot_y=ry)
    return g.to_glb()


def build_studio_pedestal() -> bytes:
    """Sleek chamfered circular 3D showroom turntable pedestal with glowing neon rim (top sits at y=0)."""
    g = GlbBuilder()
    m_deck = g.add_material('pedestal_deck', (0.07, 0.08, 0.12, 1.0), metallic=0.45, roughness=0.28)
    m_base = g.add_material('pedestal_base', (0.04, 0.05, 0.08, 1.0), metallic=0.60, roughness=0.42)
    m_ring = g.add_material('pedestal_ring_glow', (1.0, 0.24, 0.62, 1.0), metallic=0.1, roughness=0.18, emissive=(1.0, 0.18, 0.56))

    g.add_cylinder('pedestal_top', 0.0, -0.018, 0.0, 0.66, 0.70, 0.036, m_deck, segs=48)
    g.add_cylinder('pedestal_ring_glow', 0.0, -0.042, 0.0, 0.708, 0.712, 0.014, m_ring, segs=48)
    g.add_cylinder('pedestal_plinth', 0.0, -0.068, 0.0, 0.71, 0.76, 0.040, m_base, segs=48)
    return g.to_glb()


def main() -> int:
    GLB_DIR.mkdir(parents=True, exist_ok=True)
    builders = {
        'police_lightbar_valor.glb': build_valor_lightbar,
        'police_lightbar_slim.glb': build_slim_lightbar,
        'police_lightbar_classic.glb': build_classic_lightbar,
        'police_pushbar.glb': build_pushbar,
        'police_spotlight.glb': build_spotlight,
        'police_antennas.glb': build_antennas,
        'studio_pedestal.glb': build_studio_pedestal,
    }

    sys.path.insert(0, str(ROOT / 'engine'))
    import models3d  # verify every generated GLB against Vice Custom's strict security check!

    sizes: dict[str, int] = {}
    for fname, fn in builders.items():
        data = fn()
        models3d.check_glb(data)
        out_path = GLB_DIR / fname
        out_path.write_bytes(data)
        sizes[fname] = len(data)
        print(f'OK {fname} ({len(data):,} bytes) - check_glb passed')

    packs_manifest = {
        'format': 'vice-custom-packs/1',
        'version': 2,
        'updated': '2026-12-20',
        'baseUrl': 'https://vicecustom.net/assets3d/packs/',
        'packs': [
            {
                'id': 'police_emergency',
                'name': 'Police & Emergency Pack',
                'category': 'vehicle',
                'tagline': 'LED roof lightbars, PIT pushbars, A-pillar spotlights, ALPR antennas & wig-wag strobes',
                'supports': ['3d', 'studio2d'],
                'autoDetect': ['police', 'pol', 'sheriff', 'trooper', 'interceptor', 'cruiser', 'fbi', 'fib', 'riot', 'ambulance', 'firetruk', 'lifeguard', 'pranger'],
                'items': [
                    {'id': 'valor_vbar', 'slot': 'lightbar', 'name': 'Valor V-Bar LED', 'file': 'glb/police_lightbar_valor.glb', 'bytes': sizes['police_lightbar_valor.glb'], 'anchor': 'roof'},
                    {'id': 'slim_led', 'slot': 'lightbar', 'name': 'Slim Legacy LED', 'file': 'glb/police_lightbar_slim.glb', 'bytes': sizes['police_lightbar_slim.glb'], 'anchor': 'roof'},
                    {'id': 'classic_beacon', 'slot': 'lightbar', 'name': 'Classic Vice Aero', 'file': 'glb/police_lightbar_classic.glb', 'bytes': sizes['police_lightbar_classic.glb'], 'anchor': 'roof'},
                    {'id': 'visor_undercover', 'slot': 'lightbar', 'name': 'Undercover Visor & Grille', 'file': '', 'bytes': 0, 'anchor': 'visor'},
                    {'id': 'pushbar', 'slot': 'front_guard', 'name': 'PIT Pushbar + Grille LEDs', 'file': 'glb/police_pushbar.glb', 'bytes': sizes['police_pushbar.glb'], 'anchor': 'front_bumper'},
                    {'id': 'spotlights', 'slot': 'pillars', 'name': 'A-Pillar Spotlights', 'file': 'glb/police_spotlight.glb', 'bytes': sizes['police_spotlight.glb'], 'anchor': 'a_pillar'},
                    {'id': 'antennas', 'slot': 'roof_rear', 'name': 'Comms Antennas & ALPR', 'file': 'glb/police_antennas.glb', 'bytes': sizes['police_antennas.glb'], 'anchor': 'roof_rear'},
                ],
                'patterns': [
                    {'id': 'patrol', 'name': 'Red & Blue Patrol'},
                    {'id': 'state', 'name': 'State Trooper Blue'},
                    {'id': 'ems', 'name': 'Fire / EMS Red & White'},
                    {'id': 'amber', 'name': 'Amber Tow / Security'},
                    {'id': 'steady', 'name': 'Steady Burn (No Flash)'},
                ],
            },
            {
                'id': 'vehicle_lighting',
                'name': 'Vehicle Lighting & VFX Pack',
                'category': 'vehicle',
                'tagline': 'Xenon/Neon headlights, real 3D & 2D neon underglow, and exhaust flame previews',
                'supports': ['3d', 'studio2d'],
                'headlights': [
                    {'id': '', 'name': 'Off', 'hex': ''},
                    {'id': '#e8f4ff', 'name': 'Xenon White', 'hex': '#e8f4ff'},
                    {'id': '#38bdf8', 'name': 'Ice Blue', 'hex': '#38bdf8'},
                    {'id': '#ff2f92', 'name': 'Vice Pink', 'hex': '#ff2f92'},
                    {'id': '#facc15', 'name': 'GT Yellow', 'hex': '#facc15'},
                ],
                'flames': [
                    {'id': '', 'name': 'Off', 'hex': ''},
                    {'id': '#38bdf8', 'name': 'Nitro Blue', 'hex': '#38bdf8'},
                    {'id': '#ff2f92', 'name': 'Vice Pink', 'hex': '#ff2f92'},
                    {'id': '#f97316', 'name': 'Solar Orange', 'hex': '#f97316'},
                    {'id': '#a855f7', 'name': 'Ultraviolet', 'hex': '#a855f7'},
                ],
            },
            {
                'id': 'character_studio',
                'name': 'Character & Boutique Studio Pack',
                'category': 'character',
                'tagline': 'Illuminated 3D showroom pedestal, boutique lighting rigs & streamed backdrops for Light 3D',
                'supports': ['3d', 'studio2d'],
                'items': [
                    {'id': 'studio_pedestal', 'slot': 'floor', 'name': 'Neon Turntable Pedestal', 'file': 'glb/studio_pedestal.glb', 'bytes': sizes['studio_pedestal.glb'], 'anchor': 'floor'},
                ],
                'rigs': [
                    {'id': 'studio', 'name': 'Clean Studio', 'accent': '#60a5fa'},
                    {'id': 'vice_neon', 'name': 'Vice Neon Rim', 'accent': '#ff2f92'},
                    {'id': 'luxury_gold', 'name': 'Luxury Boutique Gold', 'accent': '#e8c488'},
                    {'id': 'editorial', 'name': 'Editorial Contrast', 'accent': '#e2e8f0'},
                    {'id': 'club_night', 'name': 'Midnight Club', 'accent': '#a855f7'},
                ],
            },
        ],
    }

    (PACKS_DIR / 'manifest.json').write_text(json.dumps(packs_manifest, indent=2), encoding='utf-8')

    # Root vicecustom.net/assets3d/index metadata & CORS .htaccess
    root_info = {
        'format': 'vice-custom-assets3d/1',
        'version': 1,
        'updated': '2026-12-20',
        'packsManifest': 'https://vicecustom.net/assets3d/packs/manifest.json',
        'studioManifest': 'https://vicecustom.net/studio/manifest.json',
        'packsCount': len(packs_manifest['packs']),
        'glbCount': len(sizes),
    }
    (OUT_ROOT / 'packs-index.json').write_text(json.dumps(root_info, indent=2), encoding='utf-8')

    htaccess = (
        '# Vice Custom assets3d & Add-On Packs\n'
        '<IfModule mod_mime.c>\n'
        '  AddType model/gltf-binary .glb\n'
        '  AddType application/json .json\n'
        '</IfModule>\n'
        '<IfModule mod_headers.c>\n'
        '  Header set Access-Control-Allow-Origin "*"\n'
        '  Header set Access-Control-Allow-Methods "GET, HEAD, OPTIONS"\n'
        '  <FilesMatch "\\.(glb|webp)$">\n'
        '    Header set Cache-Control "public, max-age=604800"\n'
        '  </FilesMatch>\n'
        '  <FilesMatch "manifest\\.json$">\n'
        '    Header set Cache-Control "public, max-age=300"\n'
        '  </FilesMatch>\n'
        '</IfModule>\n'
    )
    (OUT_ROOT / '.htaccess').write_text(htaccess, encoding='utf-8')
    print(f'Wrote {PACKS_DIR / "manifest.json"} and {OUT_ROOT / ".htaccess"}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
