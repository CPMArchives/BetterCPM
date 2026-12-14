"""CCS extent and space-exhaustion fixtures for the banked filesystem trial."""
import struct

from check_banked_calls import check

CASES = ('rename', 'erase', 'directory-full', 'blocks-full', 'make-full')


def allocation(blocks):
    result = bytearray(21)
    for block in blocks:
        result[block // 8] |= 0x80 >> (block % 8)
    return bytes(result)


def directives(data):
    return '\n'.join('        DB '+','.join(map(str, data[i:i+8])) for i in range(0, len(data), 8))


class Mutation:
    """Predict the complete disk and live ALV independently of guest output."""

    def __init__(self, fmt, case, alv, *, return_file=False):
        check(fmt.dsm == 165 and fmt.block_bytes == 2048, 'unexpected CCS allocation geometry')
        self.fmt = fmt
        self.case = case
        self.full = {'directory-full': 1, 'blocks-full': 2}.get(case, 0)
        self.count = 0 if case == 'make-full' else (256 if self.full else 257)
        # The 496-record COM takes 31 even blocks. TEST.DAT uses block 1.
        self.initial = {0, 1, *range(2, 63, 2)}
        self.occupied = {0, 4, 10}
        if return_file:
            self.occupied.add(2)
            self.initial.add(3)
        free = sorted(set(range(fmt.dsm+1))-self.initial)
        self.filler = free[16:] if case == 'blocks-full' else []
        self.initial.update(self.filler)
        self.blocks = free[:(self.count+15)//16]
        check(not self.initial.intersection(self.blocks), 'aliased allocation')
        self.before = allocation(self.initial)
        self.after = allocation(self.initial.union(self.blocks))
        self.params = dict(ALV=alv, NOENTRY=int(self.count == 0), NREC=self.count,
                           FULLCODE=self.full, ERASE=int(case == 'erase'))

    def client(self, source):
        return source.replace('        INCLUDE before.inc', directives(self.before)).replace(
            '        INCLUDE after.inc', directives(self.after))

    def offset(self, record):
        track, logical = divmod(self.fmt.reserved_records+record, 36)
        slot = self.fmt.sector_ids[logical//2]-1
        return track*4608+slot*256+(logical%2)*128

    def entry(self, image, index, value):
        start = self.offset(index//4)+(index%4)*32
        check(len(value) == 32 and image[start] == 0xe5, 'directory slot in use')
        image[start:start+32] = value

    def seed(self, image):
        # Slot 1 and slot 5 force the two entries into distinct directory
        # records. Fill every other free slot for a directory limit.
        slots = [i for i in range(64) if i not in self.occupied]
        if self.count:
            slots.remove(1)
        if self.case not in ('directory-full', 'make-full'):
            slots.remove(5)
            slots = slots[:max(2, (len(self.filler)+15)//16)]
        for n, index in enumerate(slots):
            blocks = self.filler[n*16:n*16+16]
            records = len(blocks)*16
            name = f'PAD{index:05d}BIN'.encode('ascii')
            entry = struct.pack('<B11s4B16s', 0, name, int(records > 128), 0, 0,
                                min(records, 128), bytes(blocks))
            self.entry(image, index, entry)
        owned = [0]
        for i in range(64):
            pos = self.offset(i//4)+(i%4)*32
            if image[pos] != 0xe5:
                owned.extend(b for b in image[pos+16:pos+32] if b)
        check(sorted(owned) == sorted(self.initial), 'unexpected starting ownership')

    def apply(self, target):
        for index, start in [(1, 0), (5, 256)]:
            if self.count <= start:
                break
            blocks = bytes(self.blocks[start//16:start//16+16])
            user = 0xe5 if self.case == 'erase' else 0
            extent, rc = (1, 128) if start == 0 else (2, 1)
            self.entry(target, index, struct.pack('<B11s4B16s', user, b'RENAMED DAT',
                                                   extent, 0, 0, rc, blocks))
        for record in range(self.count):
            pos = self.offset(16*self.blocks[record//16]+record%16)
            seed = (record & 255) ^ (record >> 8)
            target[pos:pos+128] = struct.pack('<H', record)+bytes((seed+i)&255 for i in range(126))

    def report(self):
        return dict(records_written=self.count, blocks=self.blocks,
                    growth_error=self.full or None, make_refused=self.count == 0,
                    alv_initial=self.before.hex(), alv_written=self.after.hex(),
                    alv_final=(self.before if self.case == 'erase' else self.after).hex())
