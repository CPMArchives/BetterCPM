"""Execute the production publication span between lookup and directory I/O."""
from test_unified_bdos import BASE, IMAGE, symbols
from test_bios import Z80


def main():
    image, sym = IMAGE.read_bytes(), symbols()
    fcb, entry = 0x7000, 0x7100
    cases = 0
    for mask in (0, 1, 3, 7, 15):
        for active in range(mask+1):
            for stored in range(mask+1):
                for flags in (0, 0xe0):
                    for span in (0x140c, 0x1010):
                        cpu = Z80(b'')
                        cpu.mem[BASE:BASE+len(image)] = image
                        cpu.sp, cpu.ix, cpu.bc = 0xa000, fcb, span
                        cpu.setword(sym['UB_ITFCB'], fcb)
                        cpu.setword(sym['UB_OPENENT'], entry)
                        cpu.hl = entry
                        # The iterator already matched this S2 and physical group.
                        cpu.mem[sym['UB_OPENCORE']:sym['UB_OPENCORE']+2] = b'\xaf\xc9'
                        cpu.mem[sym['UB_DIRWRITE']] = 0xc9
                        before = bytearray(range(32))
                        before[12:16] = bytes([16+stored | flags, 0, 3, 73])
                        caller = bytearray(range(80,116))
                        caller[12:16] = bytes([16+active | (flags ^ 0xe0), 0, 3, 127])
                        cpu.mem[entry:entry+32] = before
                        cpu.mem[fcb:fcb+36] = caller
                        cpu.run(sym['UB_PUBLISH'])
                        start = 16 if active < stored or span == 0x1010 else 12
                        assert cpu.mem[entry:entry+32] == before[:start]+caller[start:32]
                        assert cpu.mem[fcb:fcb+36] == caller
                        assert cpu.sp == 0xa000 and cpu.ix == fcb
                        cases += 1
    print(f'PASS {cases} publications, EXM 0/1/3/7/15, flags, allocation-only, FCB and stack')


if __name__ == '__main__':
    main()
