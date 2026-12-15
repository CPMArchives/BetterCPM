"""Compare the Standard COPY transient and the resulting CCS disk in cpmsim."""

from banked_console_apps import dump_rows
from check_banked_calls import check, digest
from check_banked_files import RECORD

COPY_SHA256 = '5183ef5b4fa2aa9c984c3836a1d1ed1b24f21844b96b2a70221d94eddabd94d6'


def program(work):
    code = (work/'standard/build/utilities/COPY.COM').read_bytes()
    check(digest(code) == COPY_SHA256, 'review changed Standard COPY.COM')
    return code.ljust((len(code)+RECORD-1)//RECORD*RECORD, b'\0')


def inventory(image, fmt):
    """Decode dense EXM=1 files independently of guest BDOS and the DIR output."""
    check((fmt.dsm, fmt.drm, fmt.block_bytes, len(image)) == (165, 63, 2048, fmt.image_bytes),
          'expected CCS geometry')
    start = fmt.reserved_records*RECORD
    data = bytearray()
    for track in range(start, len(image), fmt.raw_track_bytes):
        for sector in fmt.sector_ids:
            pos = track+(sector-1)*fmt.sector_bytes
            data.extend(image[pos:pos+fmt.sector_bytes])
    used = {0}
    entries = {}
    for pos in range(0, fmt.block_bytes, 32):
        entry = data[pos:pos+32]
        if entry[0] == 0xe5:
            continue
        base = bytes(c & 127 for c in entry[1:12]).decode('ascii')
        name = f'{entry[0]}:{base[:8].rstrip()}.{base[8:].rstrip()}'
        flags = sum((c >> 7) << i for i, c in enumerate(entry[9:12]))
        group = entry[12]//2
        count = (entry[12] & 1)*128+entry[15]
        check(entry[0] < 32 and entry[14] == 0 and 0 < entry[15] <= 128, f'bad extent {name}')
        blocks = entry[16:16+(count+15)//16]
        check(not any(entry[16+len(blocks):]), f'unexpected block tail {name}')
        payload = bytearray()
        for block in blocks:
            check(block <= fmt.dsm and block not in used, f'invalid or reused block {block} in {name}')
            used.add(block)
            payload.extend(data[block*2048:(block+1)*2048])
        entries.setdefault(name, []).append((group, flags, bytes(payload[:count*RECORD])))
    files = {}
    for name, groups in entries.items():
        content = bytearray()
        for group, flags, chunk in sorted(groups):
            check(group*32768 == len(content) and flags == groups[0][1], f'extent mismatch {name}')
            content.extend(chunk)
        files[name] = (bytes(content), flags)
    return files, (fmt.dsm+1-len(used))*2


class DiskTrial:
    """Inspect the disposable B disk at each recovered prompt, before further writes."""

    def __init__(self, drive, fmt):
        self.drive = drive
        self.fmt = fmt
        self.image = drive.read_bytes()
        self.expected, free = inventory(self.image, fmt)
        check((len(self.expected), free) == self.initial, 'unexpected initial disk')
        self.steps = []

    def snapshot(self, action, free, unchanged=False):
        image = self.drive.read_bytes()
        files, available = inventory(image, self.fmt)
        check(files == self.expected and available == free, f'{action}: wrong contents or free space')
        if unchanged:
            check(image == self.image, f'{action}: declined operation changed the disk')
        self.image = image
        self.steps.append(dict(action=action, free_kib=available, disk_sha256=digest(image)))


class CopyTrial(DiskTrial):
    initial = (9, 166)

    def exercise(self, exchange, prompt, banked):
        exchange(b'B0:\r', b' \r\n'+prompt)
        observed = bytearray()

        def run(command, reply):
            observed.extend(exchange(command+b'\r', b'\rB0> '+command+b' \r\n\r\n'+reply+b'\r\n'+prompt))

        run(b'copy test.dat saved.dat /v', b'B0:TEST.DAT -> B0:SAVED.DAT [2K]')
        self.expected['0:SAVED.DAT'] = self.expected['0:TEST.DAT']
        self.snapshot('create', 164)
        run(b'dir *.dat', b'B0:\r\nSAVED    DAT  2K : TEST     DAT  2K\r\n'
                          b'---- 2 FILES, 4K TOTAL, 164K FREE ----')
        dump = b'dump saved.dat'
        rows = dump_rows(self.expected['0:SAVED.DAT'][0])
        observed.extend(exchange(dump+b'\r', b'\rB0> '+dump+b' \r\n'+rows+b'\r\n'+prompt))
        if banked:
            # Fill the TPA, then walk back past BIG and execute DUMP with Return alone.
            exchange(b'big\r', b' \r\n62 KiB COM passed\r\n'+prompt)
            for command in (b'big', dump):
                exchange(b'\x0b', b'\rB0> '+command+b'_ \rB0> '+command)
            exchange(b'\r', b'\rB0> '+dump+b' \r\n'+rows+b'\r\n'+prompt)
        check(self.drive.read_bytes() == self.image, 'reading SAVED.DAT changed the disk')

        observed.extend(exchange(b'copy hello.com saved.dat\r',
                                 b'B0:HELLO.COM -> B0:SAVED.DAT [Destination exists. Overwrite? Y/N/O/S/R/?] '))
        observed.extend(exchange(b'n', b'N\r\n\r\nSKIPPED\r\n'+prompt))
        self.snapshot('decline', 164, unchanged=True)
        run(b'copy hello.com saved.dat /o /v', b'B0:HELLO.COM -> B0:SAVED.DAT [2K]')
        self.expected['0:SAVED.DAT'] = self.expected['0:HELLO.COM']
        self.snapshot('replace with shorter file', 164)

        run(b'copy big.com lock.com[$ro,$arc] /v', b'B0:BIG.COM -> B0:LOCK.COM [62K]')
        self.expected['0:LOCK.COM'] = (self.expected['0:BIG.COM'][0], 5)
        self.snapshot('set read-only and archive', 102)
        run(b'copy test.dat lock.com /o', b'READ ONLY')
        self.snapshot('protect read-only file', 102, unchanged=True)
        run(b'copy lock.com b31: /v', b'B0:LOCK.COM -> B31:LOCK.COM [62K]')
        self.expected['31:LOCK.COM'] = self.expected['0:LOCK.COM']
        self.snapshot('inherit attributes in user 31', 40)
        run(b'dir b31:', b'B31:\r\nLOCK     COM  62K\r\n---- 1 FILE, 62K TOTAL, 40K FREE ----')

        run(b'copy big.com gamma.com /v', b'B0:BIG.COM -> B0:GAMMA.COM\r\nNO SPACE')
        self.snapshot('reclaim incomplete copy', 40)
        run(b'dir gamma.com', b'B0: NO FILE\r\n---- 40K FREE ----')
        run(b'copy test.dat again.dat /v', b'B0:TEST.DAT -> B0:AGAIN.DAT [2K]')
        self.expected['0:AGAIN.DAT'] = self.expected['0:TEST.DAT']
        self.snapshot('copy after exhaustion', 38)
        run(b'dir *.dat', b'B0:\r\nAGAIN    DAT  2K : SAVED    DAT  2K : TEST     DAT  2K\r\n'
                          b'---- 3 FILES, 6K TOTAL, 38K FREE ----')
        if banked:
            exchange(b'b31:lock\r', b' \r\n62 KiB COM passed\r\n'+prompt)
        return digest(observed)
