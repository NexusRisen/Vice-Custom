# Vice Custom - Copyright (C) 2026 NexusRisen - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Validate exported .glb 3D models and build manifest.json for Vice Custom (/assets3d/).

Usage:
    python tools/package_assets3d.py <folder> [--init] [--verify]

Folder layout (flat version 1 manifest, read by ui/app.js for View in 3D):
    <folder>/
      bases/
        lucia.glb
        jason.glb
      garments/
        <8-hex-item-hash>[_label].glb   (or <internal_garment_name>.glb)
      vehicles/
        <8-hex-model-hash>[_label].glb  (or <internal_vehicle_name>.glb, e.g. comet6.glb)

Every .glb is checked with engine/models3d.py check_glb(meshopt=True):
  - Self-contained glTF 2.0 binary (all buffers and images embedded, no external URI).
  - Standard extensions + EXT_texture_webp + optional EXT_meshopt_compression (gltfpack -cc).
  - Refuses Draco, Basis/KTX2, or external references before upload.

After running:
  1. Test locally:  python tools/serve_assets3d.py <folder> --port 8907
  2. Upload <folder> contents to https://vicecustom.net/assets3d/ (Cloudflare caches .glb/.webp for 30 days
     and manifest.json for 5 minutes with Access-Control-Allow-Origin: *).
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import garagedata  # noqa: E402
import garmentdata  # noqa: E402
import models3d  # noqa: E402
import money  # noqa: E402

SAFE_FILE = re.compile(r'^(?!.*\.\.)[A-Za-z0-9_-][A-Za-z0-9_./-]{0,200}\.glb$')
HEX_PREFIX = re.compile(r'^([0-9a-fA-F]{8})(?:$|[_-].*)')


def _vehicle_lookup():
    by_name = {}
    known_hashes = set()
    for row in garagedata.MODELS:
        name, h = row[0], row[1]
        hx = '%08x' % h
        known_hashes.add(hx)
        if name:
            by_name[name.lower()] = hx
    return by_name, known_hashes


def _garment_lookup():
    by_name = {}
    for hx, info in garmentdata.FOUND.items():
        if isinstance(info, (list, tuple)) and info and isinstance(info[0], str):
            by_name[info[0].lower()] = hx.lower()
    return by_name


def resolve_vehicle_hash(stem, by_name, known_hashes):
    m = HEX_PREFIX.match(stem)
    if m:
        return m.group(1).lower()
    low = stem.lower()
    if low in by_name:
        return by_name[low]
    hx = '%08x' % money.joaat(low)
    return hx if hx in known_hashes else None


def resolve_garment_hash(stem, by_name):
    m = HEX_PREFIX.match(stem)
    if m:
        return m.group(1).lower()
    return by_name.get(stem.lower())


def check_file(root, path):
    rel = path.relative_to(root).as_posix()
    if not SAFE_FILE.match(rel):
        return None, f'{rel}: filename contains characters rejected by Vice Custom (use A-Z, a-z, 0-9, _, -, .)'
    raw = path.read_bytes()
    try:
        models3d.check_glb(raw, meshopt=True)
    except models3d.Bad as e:
        return None, f'{rel}: invalid glTF/GLB ({e})'
    return {'file': rel, 'size': len(raw)}, None


def build_manifest(folder):
    root = Path(folder).resolve()
    veh_names, veh_hashes = _vehicle_lookup()
    garm_names = _garment_lookup()
    manifest = {'version': 1, 'bases': {}, 'garments': {}, 'vehicles': {}}
    errors = []
    skipped = []

    bases_dir = root / 'bases'
    if bases_dir.is_dir():
        for who in ('lucia', 'jason'):
            p = bases_dir / f'{who}.glb'
            if p.is_file():
                entry, err = check_file(root, p)
                if err:
                    errors.append(err)
                else:
                    manifest['bases'][who] = entry

    garments_dir = root / 'garments'
    if garments_dir.is_dir():
        for p in sorted(garments_dir.rglob('*.glb')):
            hx = resolve_garment_hash(p.stem, garm_names)
            if not hx:
                skipped.append(f'{p.relative_to(root).as_posix()}: could not resolve 8-hex item hash from filename')
                continue
            entry, err = check_file(root, p)
            if err:
                errors.append(err)
            else:
                manifest['garments'][hx] = entry

    vehicles_dir = root / 'vehicles'
    if vehicles_dir.is_dir():
        for p in sorted(vehicles_dir.rglob('*.glb')):
            hx = resolve_vehicle_hash(p.stem, veh_names, veh_hashes)
            if not hx:
                skipped.append(f'{p.relative_to(root).as_posix()}: could not resolve 8-hex vehicle model hash from filename')
                continue
            entry, err = check_file(root, p)
            if err:
                errors.append(err)
            else:
                manifest['vehicles'][hx] = entry

    return manifest, errors, skipped


def verify_existing(folder):
    root = Path(folder).resolve()
    mf = root / 'manifest.json'
    if not mf.is_file():
        return 0, [f'missing {mf}']
    data = json.loads(mf.read_text('utf-8'))
    files = set()

    def collect(obj):
        if isinstance(obj, dict):
            f = obj.get('file')
            if isinstance(f, str) and f.endswith('.glb'):
                files.add(f)
            f_hd = obj.get('file_hd')
            if isinstance(f_hd, str) and f_hd.endswith('.glb'):
                files.add(f_hd)
            for v in obj.values():
                collect(v)
        elif isinstance(obj, list):
            for v in obj:
                collect(v)

    collect(data)
    errors = []
    checked = 0
    for rel in sorted(files):
        p = (root / rel).resolve()
        if not p.is_file() or not str(p).startswith(str(root)):
            errors.append(f'{rel}: referenced in manifest.json but file is missing')
            continue
        _, err = check_file(root, p)
        checked += 1
        if err:
            errors.append(err)
    return checked, errors


def init_folder(folder):
    root = Path(folder).resolve()
    for sub in ('bases', 'garments', 'vehicles'):
        (root / sub).mkdir(parents=True, exist_ok=True)
    mf = root / 'manifest.json'
    if not mf.exists():
        mf.write_text(json.dumps({'version': 1, 'bases': {}, 'garments': {}, 'vehicles': {}}, indent=2) + '\n', 'utf-8')
    return root


def main(argv=None):
    ap = argparse.ArgumentParser(description='Validate .glb models and generate manifest.json for Vice Custom /assets3d/.')
    ap.add_argument('folder', help='Local assets3d directory')
    ap.add_argument('--init', action='store_true', help='Create bases/, garments/, vehicles/ folders and starter manifest.json')
    ap.add_argument('--verify', action='store_true', help='Validate an existing manifest.json and all referenced .glb files without writing')
    args = ap.parse_args(argv)

    if args.init:
        root = init_folder(args.folder)
        print(f'Initialized {root} (bases/, garments/, vehicles/, manifest.json)')
        return 0

    if args.verify:
        checked, errors = verify_existing(args.folder)
        print(f'Verified {checked} .glb file(s) referenced in manifest.json.')
        for e in errors:
            print(f'ERROR: {e}', file=sys.stderr)
        return 1 if errors else 0

    manifest, errors, skipped = build_manifest(args.folder)
    for s in skipped:
        print(f'SKIP: {s}')
    for e in errors:
        print(f'ERROR: {e}', file=sys.stderr)
    if errors:
        return 1

    out = Path(args.folder).resolve() / 'manifest.json'
    out.write_text(json.dumps(manifest, indent=2) + '\n', 'utf-8')
    print(f'Wrote {out}: {len(manifest["bases"])} bases, {len(manifest["garments"])} garments, {len(manifest["vehicles"])} vehicles.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
