# ASM collection

Historical VideoBrain disassemblies, patent-source transcriptions and homebrew source. Original filenames, instructions, data and attribution are kept; only comments were added.

Sources: the [Orphaned Games source collection](https://orphanedgames.com/videobrain/f8_programming/f8_source.htm) and [Sean Riddle's VideoBrain page](https://seanriddle.com/videobrain.html). The disassemblies are by Sean Riddle and Kurt Woloch, the patent-source transcriptions by Adam Trionfo, and Tiny BASIC by Jerry D. Fox, ported to the VideoBrain by Sean Riddle.

## Added comments

- `vbfinancier.asm`: Sean's listing covers the first chip, $1000-$1FFF. Financier is an 8K cartridge: two Synertek mask ROMs, UV401VB81A (C41057, 7831E) and UV401VB81B (C41058, 7832E), with a 74LS04 and no RAM. The second chip maps at $3000-$3FFF. Sean dumped it in November 2026 with a small routine patched into the RES1 BIOS at $0068 (and $0047, to show the cartridge name first): RUN/STOP sends $1000-$1FFF and $3000-$3FFF out of I/O port 1, data on bit 5 and a ready strobe on bit 6, taking about four seconds for the full 8K. The dump is 8,192 bytes, CRC32 5237F97B. The listing now continues with $3000-$3FFF, generated from that dump by `tools/disassemble_financier.py` in Sean's format; the generator reproduces all 2,922 lines of his first-chip listing, labels included. Comments there mark the data block at $3000-$30F6, the $30F7 routine that NEXT calls from $1C9F and $1CD1, and the JMP $3222 entry into the operand of an LI.
- `uvres-1n-2129-7802.asm` and the `_rev1` listing: $4686 copies bytes with their bits reversed, with adjustable source and destination spacing. Nothing in RES1 calls it, but `vbdemo.asm` does, at $13A4 and $13B1.
- `vbexp1.asm` and `Money_Minder_vb1000mm.asm`: three identical blocks of 28, 106 and 139 bytes. The Expander I copies still use main-machine addresses, so they look like leftover code.
- `vbdemo.asm`: decoded demo text, including VIDEO BASIC samples, the kitchen inventory line and HELLO BOB.
- `viceversa-en06.asm`: message 10 reads YOU LPAY WHITE but is never shown; the colour announcement always selects message 9 (YOU PLAY BLACK). The opponent names are marked here and in `checkers-en04.asm`.

The Tiny BASIC archive also contains the text ` FAIRBUG USES3E6-3FF9ABCDEF` after the SORRY message, at file offset $043A of the VideoBrain binary. The MON command jumps to $0000 and is marked NO MONITOR.

## Checks

Every instruction and data line matches the source copies; files without added comments are byte-identical. The exception is the generated second half of `vbfinancier.asm`, which has no source copy; the generator checks the dump's CRC32 and that Sean's first-chip bytes match it. The $4688-$469C loop was checked against bit reversal for all 256 byte values. These listings are not assembled here, and the automatic disassembly sometimes decodes data as instructions. Information Manager has its own byte-verified build, described in the repository README.
