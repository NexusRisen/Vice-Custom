#!/usr/bin/env python3
"""Verify native 14.00-14.42 firmware support (or patch legacy v0.45 14.00-14.23 ELFs).

Context:
- Current prebuilt savegarage-jb-ps5.elf is built from official upstream
  ps5-payload-dev/sdk commit dfcd88c5 (with clang-18 / lld-18), which natively
  includes exact __kernel_init switch entries for 14.00, 14.10, 14.20, 14.22,
  14.23, 14.40, and 14.42 sharing the same kernel offsets.
- All firmware branches <= 13.60 are untouched.
- If given a legacy ps5-payload-sdk v0.45 ELF, this script still applies the
  14.00-14.23 check patch (14.40/14.42 requires building with SDK >= dfcd88c5).

Usage:
    python ps5-payload/patch_fw_1423.py assets/ps5/savegarage-jb-ps5.elf
"""
import hashlib
import pathlib
import struct
import sys

# File offset 0x6324 in legacy v0.45 ELF (.text vaddr 0x2324, __kernel_init+0x254)
OLD_SEQ = bytes.fromhex('81fb00000014740c81fb000010140f8580080000')
NEW_SEQ = bytes.fromhex('8d8b000000ec81f9000023000f87820800006690')

NATIVE_FW_CASES = (
    ('13.60', 0x13600000),
    ('14.00', 0x14000000),
    ('14.10', 0x14100000),
    ('14.20', 0x14200000),
    ('14.22', 0x14220000),
    ('14.23', 0x14230000),
    ('14.40', 0x14400000),
    ('14.42', 0x14420000),
)


def _has_cmp_imm32(data: bytes, value: int) -> bool:
    needle = struct.pack('<I', value)
    idx = 0
    while True:
        pos = data.find(needle, idx)
        if pos < 0:
            return False
        # x86-64: cmp r32, imm32 (81 /7 id, optional REX prefix 41 for r8-r15) or cmp eax, imm32 (3d id)
        is_cmp = (
            (pos >= 2 and data[pos - 2] == 0x81 and 0xF8 <= data[pos - 1] <= 0xFF)
            or (pos >= 1 and data[pos - 1] == 0x3D)
        )
        if is_cmp and pos + 5 <= len(data) and data[pos + 4] in (0x74, 0x75, 0x0F):
            return True
        idx = pos + 1


def main():
    if len(sys.argv) != 2:
        print('Usage: patch_fw_1423.py <path-to-savegarage-jb-ps5.elf>', file=sys.stderr)
        return 2
    path = pathlib.Path(sys.argv[1])
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()

    missing = [label for label, val in NATIVE_FW_CASES if not _has_cmp_imm32(data, val)]
    if not missing:
        print(f'Native SDK support verified for <=13.60 and 14.00-14.42: {path} ({digest})')
        return 0

    if data.count(NEW_SEQ) == 1:
        print(
            f'Legacy 14.00-14.23 patch present (missing native {", ".join(missing)}): '
            f'{path} ({digest})'
        )
        return 0

    hits = data.count(OLD_SEQ)
    if hits != 1:
        print(
            f'Expected native 14.00-14.42 cases (missing: {", ".join(missing)}) '
            f'or 1 match for v0.45 14.00/14.10 sequence in {path}, found {hits}. '
            'Build with ps5-payload-dev/sdk >= dfcd88c5 (clang-18 / lld-18) for 14.40/14.42.',
            file=sys.stderr,
        )
        return 1
    out = data.replace(OLD_SEQ, NEW_SEQ, 1)
    assert len(out) == len(data)
    path.write_bytes(out)
    print(f'Patched {path} for 14.00-14.23 only (rebuild with SDK >= dfcd88c5 for 14.40/14.42): {hashlib.sha256(out).hexdigest()}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
