#!/usr/bin/env python3
"""Append the $3000-$3FFF half of Financier (VB-81) to vbfinancier.asm.

Sean Riddle's listing covers the first chip, $1000-$1FFF. His complete 8K
dump (November 2026) adds the second chip, which the cartridge maps at
$3000-$3FFF. This tool disassembles that chip in the same format as his
listing: a linear sweep, db for undefined opcodes, and Axxxx labels where
a branch, call, jump or DCI lands on the start of a line.

His lines for $1000-$1FFF are kept unchanged; their bytes are checked
against the dump first. Anything after SECTION_MARK is regenerated, so
comments for the new half live in the NOTES table below.

Usage:
    python tools/disassemble_financier.py --rom <path-to-vb81.bin>
"""

import argparse
import re
import sys
import zlib
from pathlib import Path

ROM_SIZE = 8192
ROM_CRC32 = 0x5237F97B
HI_BASE = 0x3000

SECTION_MARK = '; ---- Second chip: $3000-$3FFF'

LISTING_LINE = re.compile(
    r'^(?:(A[0-9a-f]{4}):)?\s+\S.*?;\s*([0-9a-f]{4})((?: [0-9a-f]{2})+)\s*$')
LABEL_LINE = re.compile(r'^(A[0-9a-f]{4}):')

# Comments for the generated half, keyed by address. Each entry is a list of
# lines placed above the instruction at that address.
NOTES = {
    0x3000: [
        '; Data, not code, up to $30F6. The routines at $31E1 and $3156',
        '; read it through DCI $308B and $3091, so these instructions are',
        '; never executed.',
    ],
    0x30F7: [
        '; Called from $1C9F and $1CD1 on the first chip, the calls the 4K',
        '; dump could not resolve. $31E1 steps through the 6-byte entries',
        '; that start at $3091.',
    ],
    0x3221: [
        '; JMP $3222 from $19C0 and $1A14 lands on the operand of this LI,',
        '; so that path runs LIS $f instead.',
    ],
}


def reg(n):
    """Scratchpad operand in Sean's style: $0-$b, then the IS modes."""
    return {0xC: '(IS)', 0xD: '(IS)+', 0xE: '(IS)-'}.get(n, f'${n:x}')


FIXED = {
    0x00: 'LR   A,KU', 0x01: 'LR   A,KL', 0x02: 'LR   A,QU',
    0x03: 'LR   A,QL', 0x04: 'LR   KU,A', 0x05: 'LR   KL,A',
    0x06: 'LR   QU,A', 0x07: 'LR   QL,A', 0x08: 'LR   K,P',
    0x09: 'LR   P,K', 0x0A: 'LR   A,IS', 0x0B: 'LR   IS,A',
    0x0C: 'PK', 0x0D: 'LR   P0,Q', 0x0E: 'LR   Q,DC', 0x0F: 'LR   DC,Q',
    0x10: 'LR   DC,H', 0x11: 'LR   H,DC', 0x12: 'SR   1', 0x13: 'SL   1',
    0x14: 'SR   4', 0x15: 'SL   4', 0x16: 'LM', 0x17: 'ST', 0x18: 'COM',
    0x19: 'LNK', 0x1A: 'DI', 0x1B: 'EI', 0x1C: 'POP', 0x1D: 'LR   W,J',
    0x1E: 'LR   J,W', 0x1F: 'INC', 0x2B: 'NOP', 0x2C: 'XDC',
    0x88: 'AM', 0x89: 'AMD', 0x8A: 'NM', 0x8B: 'OM', 0x8C: 'XM',
    0x8D: 'CM', 0x8E: 'ADC',
}
IMM8 = {0x20: 'LI', 0x21: 'NI', 0x22: 'OI', 0x23: 'XI', 0x24: 'AI',
        0x25: 'CI', 0x26: 'IN', 0x27: 'OUT'}
ABS16 = {0x28: 'PI', 0x29: 'JMP', 0x2A: 'DCI'}
UNDEFINED = {0x2D, 0x2E, 0x2F, 0x3F, 0x4F, 0x5F, 0xCF, 0xDF, 0xEF, 0xFF}


def decode(rom, base, pc):
    """Return (length, kind, text template, target) for the opcode at pc.

    The template holds {t} where a target label or address goes.
    """
    off = pc - base
    op = rom[off]
    avail = len(rom) - off

    def arg(n):
        return rom[off + n]

    if op in UNDEFINED:
        return 1, 'db', f'db   ${op:02x}', None
    if op in FIXED:
        return 1, 'op', FIXED[op], None
    if op in IMM8:
        if avail < 2:
            return 1, 'db', f'db   ${op:02x}', None
        return 2, 'op', f'{IMM8[op]:<4} ${arg(1):02x}', None
    if op in ABS16:
        if avail < 3:
            return 1, 'db', f'db   ${op:02x}', None
        target = arg(1) << 8 | arg(2)
        return 3, 'op', f'{ABS16[op]:<4} {{t}}', target
    hi, lo = op >> 4, op & 0xF
    if hi == 0x3:
        return 1, 'op', f'DS   {reg(lo)}', None
    if hi == 0x4:
        return 1, 'op', f'LR   A,{reg(lo)}', None
    if hi == 0x5:
        return 1, 'op', f'LR   {reg(lo)},A', None
    if hi == 0x6:
        return 1, 'op', f'LISU {lo & 7}' if lo < 8 else f'LISL {lo & 7}', None
    if hi == 0x7:
        return 1, 'op', f'LIS  ${lo:x}', None
    if hi in (0x8, 0x9):
        if avail < 2:
            return 1, 'db', f'db   ${op:02x}', None
        disp = arg(1) - 256 if arg(1) & 0x80 else arg(1)
        target = (pc + 1 + disp) & 0xFFFF
        if op == 0x8F:
            return 2, 'op', 'BR7  {t}', target
        if hi == 0x8:
            return 2, 'op', f'BT   {lo},{{t}}', target
        return 2, 'op', f'BF   ${lo:x},{{t}}', target
    if hi == 0xA:
        return 1, 'op', f'INS  {lo}', None
    if hi == 0xB:
        return 1, 'op', f'OUTS {lo}', None
    name = {0xC: 'AS', 0xD: 'ASD', 0xE: 'XS', 0xF: 'NS'}[hi]
    return 1, 'op', f'{name:<4} {reg(lo)}', None


def sweep(rom, base):
    """Linear sweep: list of (pc, length, kind, template, target).

    As in Sean's listings, a relative branch whose target is not the start
    of a line is shown as two db bytes, and a zero displacement as 0.
    """
    rows = []
    pc = base
    end = base + len(rom)
    while pc < end:
        length, kind, text, target = decode(rom, base, pc)
        rows.append((pc, length, kind, text, target))
        pc += length
    starts = {r[0] for r in rows}
    out = []
    for pc, length, kind, text, target in rows:
        op = rom[pc - base]
        if 0x80 <= op <= 0x9F and length == 2:
            if rom[pc - base + 1] == 0:
                text, target = text.format(t='0'), None
            elif target not in starts:
                out.append((pc, 1, 'db', f'db   ${op:02x}', None))
                out.append((pc + 1, 1, 'db',
                            f'db   ${rom[pc - base + 1]:02x}', None))
                continue
        out.append((pc, length, kind, text, target))
    return out


def read_lo_listing(path):
    """Sean's lines up to SECTION_MARK, his labels and his byte map."""
    lines = path.read_text(encoding='ascii').splitlines()
    if SECTION_MARK in lines:
        lines = lines[:lines.index(SECTION_MARK)]
    while lines and not lines[-1].strip():
        lines.pop()
    labels = set()
    data = {}
    refs = []
    for line in lines:
        m = LABEL_LINE.match(line)
        if m:
            labels.add(int(m.group(1)[1:], 16))
        m = LISTING_LINE.match(line)
        if m:
            pc = int(m.group(2), 16)
            for i, h in enumerate(m.group(3).split()):
                data[pc + i] = int(h, 16)
            for t in re.findall(r'\$(3[0-9a-f]{3})\b', line.split(';')[0]):
                refs.append(int(t, 16))
    return lines, labels, data, refs


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--rom', required=True, type=Path)
    parser.add_argument('--listing', type=Path,
                        default=Path('asm-collection/vbfinancier.asm'))
    args = parser.parse_args()

    rom = args.rom.read_bytes()
    if len(rom) != ROM_SIZE or zlib.crc32(rom) != ROM_CRC32:
        sys.exit(f'{args.rom}: expected {ROM_SIZE} bytes, CRC32 '
                 f'{ROM_CRC32:08X}')
    lo, hi = rom[:0x1000], rom[0x1000:]

    lines, lo_labels, lo_data, lo_refs = read_lo_listing(args.listing)
    bad = [a for a, b in lo_data.items() if lo[a - 0x1000] != b]
    if bad:
        sys.exit(f'listing bytes differ from the dump at '
                 f'{", ".join(f"${a:04X}" for a in bad[:8])}')

    rows = sweep(hi, HI_BASE)
    starts = {pc for pc, *_ in rows}
    wanted = set(lo_refs) | {t for *_, t in rows if t is not None}
    hi_labels = {t for t in wanted if t in starts}

    def operand(t):
        if t in hi_labels or t in lo_labels:
            return f'A{t:04x}'
        return f'${t:04x}'

    out = list(lines)
    out += ['', SECTION_MARK,
            '; Disassembled from Sean Riddle\'s complete 8K dump '
            '(November 2026) by',
            '; tools/disassemble_financier.py, in the format of the '
            'listing above.',
            '', 'org $3000', '']
    for pc, length, kind, text, target in rows:
        for note in NOTES.get(pc, []):
            out.append(note)
        label = f'A{pc:04x}:' if pc in hi_labels else ''
        if target is not None:
            text = text.format(t=operand(target))
        if kind == 'db':
            out.append(f'{label:<16}{text:<25}')
            continue
        raw = ' '.join(f'{b:02x}' for b in hi[pc - HI_BASE:pc - HI_BASE +
                                              length])
        out.append(f'{label:<16}{text:<25}; {pc:04x} {raw}')

    args.listing.write_text('\n'.join(out) + '\n', encoding='ascii',
                            newline='\n')

    missed = sorted(t for t in set(lo_refs) if t not in starts)
    print(f'{args.listing}: {len(rows)} lines for $3000-$3FFF, '
          f'{len(hi_labels)} labels')
    if missed:
        print('targets from $1000-$1FFF that fall inside an instruction: ' +
              ', '.join(f'${t:04X}' for t in missed))


if __name__ == '__main__':
    main()
