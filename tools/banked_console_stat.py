"""Check Standard STAT.COM reports against the CCS geometry and raw disk."""
from banked_console_copy import DiskTrial
from check_banked_calls import check, digest
from check_banked_files import RECORD

STAT_SHA256 = '13ba08e045d414dc1003f8c084cf387b03c0ac930b9c239470d71493bf8e48bd'


def program(work):
    code = (work/'standard/build/utilities/STAT.COM').read_bytes()
    check(digest(code) == STAT_SHA256, 'review changed Standard STAT.COM')
    return code.ljust((len(code)+RECORD-1)//RECORD*RECORD, b'\0')


def geometry(fmt, free):
    blocks = fmt.dsm+1
    records = blocks*fmt.block_bytes//RECORD
    return (f'\r\nB: Drive Characteristics\r\n'
            f'{records:05}: 128 Byte Record Capacity\r\n'
            f'{records*RECORD//1024:05}: Kilobyte Drive Capacity\r\n'
            f'{fmt.spt}: 128 Byte Records/Track\r\n'
            f'{blocks}: Allocation Blocks\r\n'
            f'{fmt.drm+1}: 32 Byte Directory Entries\r\n'
            f'{fmt.cks*4}: Checked Directory Entries\r\n'
            f'{(fmt.exm+1)*128}: Records/Extent\r\n'
            f'{fmt.block_bytes//RECORD}: Records/Allocation Block\r\n'
            f'{fmt.off}: Reserved Tracks\r\n'
            f'{free}: Kilobytes Remaining').encode()


class StatTrial(DiskTrial):
    initial = (11, 148)

    def row(self, key, size=False):
        # inventory() has already rejected holes, block aliases and bad groups.
        data, flags = self.expected[key]
        name, ext = key.split(':')[1].split('.')
        label = f'{name:8}.{ext}'
        if flags & 2:
            label = f'({label})'
        mode = 'R/O' if flags & 1 else 'R/W'
        records = len(data)//RECORD
        blocks = (len(data)+self.fmt.block_bytes-1)//self.fmt.block_bytes
        kib = blocks*self.fmt.block_bytes//1024
        groups = (records-1)//((self.fmt.exm+1)*128)+1
        prefix = f'{records:05} ' if size else ''
        return (f'\r\n{prefix}{records:05} Recs  {kib:05}K Bytes  {groups:05} Ext '
                f'{mode} B:{label}').encode()

    def exercise(self, exchange, prompt, banked):
        exchange(b'B0:\r', b' \r\n'+prompt)
        observed = bytearray()
        _, free = self.initial

        def run(cmd, reply, shared=True):
            output = exchange(cmd+b'\r', b'\rB0> '+cmd+b' \r\n'+reply+prompt)
            if shared:
                observed.extend(output)

        def report(cmd, lines=b''):
            run(cmd, lines+f'\r\nBytes Remaining On B: {free}K\r\n'.encode())

        def drives():
            # Standard also has a formatted A. Banked has only raw boot tracks there.
            a = b'' if banked else b'\r\nA: R/W, Space: 330K\r\n'
            run(b'stat', b'\r\nLogged-in drives:\r\n'+a+f'\r\nB: R/W, Space: {free}K\r\n'.encode(), False)

        drives()
        report(b'stat b:')
        run(b'stat b:dsk:', geometry(self.fmt, free))
        if banked:
            run(b'stat dsk:', geometry(self.fmt, free), False)
            run(b'stat a:=r/o', b'\r\nInvalid STAT command\r\n', False)
        report(b'stat b:*.com', b''.join(self.row(k) for k in sorted(self.expected) if k.endswith('.COM')))
        report(b'stat b:big.com $s', self.row('0:BIG.COM', True))
        report(b'stat b:xl.com $s', self.row('0:XL.COM', True))
        run(b'stat b:absent.dat', b'\r\nFile Not Found\r\n')
        self.snapshot('geometry and file reports', free, unchanged=True)

        original = self.image
        for option, flags in (('R/O', 1), ('SYS', 3), ('DIR', 1), ('R/W', 0)):
            report(b'stat b:x*.com $'+option.lower().encode(), b'\r\nXL      .COM set to '+option.encode())
            self.expected['0:XL.COM'] = (self.expected['0:XL.COM'][0], flags)
            previous = self.image
            self.snapshot('XL.COM '+option, free)
            check(sum(a != b for a, b in zip(previous, self.image)) == 2, 'expected one bit per XL extent')
            report(b'stat b:xl.com', self.row('0:XL.COM'))
        check(self.image == original, 'attribute round trip changed the disk')

        run(b'copy test.dat b31:second.dat /v', b'\r\nB0:TEST.DAT -> B31:SECOND.DAT [2K]\r\n')
        self.expected['31:SECOND.DAT'] = self.expected['0:TEST.DAT']
        free -= self.fmt.block_bytes//1024
        self.snapshot('allocate one block in user 31', free)
        report(b'stat b31:*.dat', self.row('31:SECOND.DAT'))
        report(b'stat b:*.dat', self.row('0:TEST.DAT'))
        run(b'stat b:dsk:', geometry(self.fmt, free))
        run(b'stat b:=r/o', b'')
        drives()
        self.snapshot('warm boot clears drive protection', free, unchanged=True)
        report(b'stat b:test.dat $sys', b'\r\nTEST    .DAT set to SYS')
        self.expected['0:TEST.DAT'] = (self.expected['0:TEST.DAT'][0], 2)
        self.snapshot('write after warm boot', free)
        report(b'stat b:*.dat', self.row('0:TEST.DAT'))
        if banked:
            # Standard's private memory map cannot describe this build.
            run(b'stat mem', b'Private utility build mismatch.\r\n', False)
            run(b'big', b'62 KiB COM passed\r\n', False)
        return digest(observed)
