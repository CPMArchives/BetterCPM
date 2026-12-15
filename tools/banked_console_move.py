"""Run the unmodified Standard MOVE.COM on disposable cpmsim disks."""
import struct

from banked_console_copy import DiskTrial
from check_banked_calls import assemble, check, digest
from check_banked_ccp_files import put
from check_banked_files import RECORD, equates

MOVE_SHA256 = 'b51c5faa397ee68538bd34b7ea6222ef39ed8025b897523db444d6c21195433b'


def program(work):
    code = (work/'standard/build/utilities/MOVE.COM').read_bytes()
    check(digest(code) == MOVE_SHA256, 'review changed Standard MOVE.COM')
    return code.ljust((len(code)+RECORD-1)//RECORD*RECORD, b'\0')


def inject(work, args, disk, ub, source, files_end):
    """Redirect three private BDOS vectors in a separate, non-exported boot."""
    origin = 0x48a0
    check(files_end <= origin, 'MOVE diagnostics overlap file adapter')
    links = equates(**{k: ub[k] for k in ('UB_CLOSE', 'UB_DELETE', 'UB_ATTR', 'UB_BAD')})
    code, labels = assemble(work, args.assembler, 'movefault', links+source, origin)
    put(disk, origin, code, 0x4900)
    for number, name in ((16, 'CLOSE'), (19, 'DELETE'), (30, 'ATTR')):
        offset = ub['UB_TABLE']+2*number-RECORD
        original = ub['UB_'+name]
        check(struct.unpack_from('<H', disk, offset)[0] == original, 'BDOS vector drift')
        struct.pack_into('<H', disk, offset, labels[name])


class MoveTrial(DiskTrial):
    initial = (10, 158)

    def exercise(self, exchange, prompt, banked):
        exchange(b'B0:\r', b' \r\n'+prompt)
        observed = bytearray()

        def run(command, reply=b''):
            suffix = b'\rB0> '+command+b' \r\n'
            if reply:
                suffix += b'\r\n'+reply+b'\r\n'
            observed.extend(exchange(command+b'\r', suffix+prompt))

        run(b'move test.dat test.dat', b'FILE EXISTS')
        self.snapshot('refuse self-move', 158, unchanged=True)
        run(b'move test.dat hello.com', b'FILE EXISTS')
        self.snapshot('refuse existing destination', 158, unchanged=True)

        run(b'move test.dat b31:moved.dat')
        self.expected['31:MOVED.DAT'] = self.expected.pop('0:TEST.DAT')
        self.snapshot('rename into user 31', 158)
        run(b'dir b31:', b'B31:\r\nMOVED    DAT  2K\r\n---- 1 FILE, 2K TOTAL, 158K FREE ----')
        run(b'move b0:test.dat=b31:moved.dat')
        self.expected['0:TEST.DAT'] = self.expected.pop('31:MOVED.DAT')
        self.snapshot('return to user 0', 158)

        run(b'copy test.dat lock.dat[$ro,$arc] /v', b'B0:TEST.DAT -> B0:LOCK.DAT [2K]')
        self.expected['0:LOCK.DAT'] = (self.expected['0:TEST.DAT'][0], 5)
        self.snapshot('prepare read-only source', 156)
        run(b'move lock.dat b31:lock.dat', b'COPY MADE; SOURCE NOT ERASED')
        self.expected['31:LOCK.DAT'] = self.expected['0:LOCK.DAT']
        self.snapshot('keep both read-only files', 154)

        run(b'copy big.com full.com[$arc] /v', b'B0:BIG.COM -> B0:FULL.COM [62K]')
        self.expected['0:FULL.COM'] = (self.expected['0:BIG.COM'][0], 4)
        self.snapshot('prepare two-extent source', 92)
        run(b'move full.com b31:full.com')
        self.expected['31:FULL.COM'] = self.expected.pop('0:FULL.COM')
        self.snapshot('move both extents with archive bit', 92)
        run(b'copy big.com fill.com /v', b'B0:BIG.COM -> B0:FILL.COM [62K]')
        self.expected['0:FILL.COM'] = self.expected['0:BIG.COM']
        self.snapshot('leave less than one extent group free', 30)
        run(b'move big.com b31:fail.com', b'NO SPACE')
        self.snapshot('keep source and reclaim partial destination', 30)
        run(b'dir b31:fail.com', b'B31: NO FILE\r\n---- 30K FREE ----')
        run(b'move b31:again.dat=test.dat')
        self.expected['31:AGAIN.DAT'] = self.expected.pop('0:TEST.DAT')
        self.snapshot('move after exhaustion', 30)
        run(b'dir b31:', b'B31:\r\nAGAIN    DAT   2K : FULL     COM  62K : LOCK     DAT   2K\r\n'
                         b'---- 3 FILES, 66K TOTAL, 30K FREE ----')
        if banked:
            for name in (b'big', b'b31:full'):
                exchange(name+b'\r', b' \r\n62 KiB COM passed\r\n'+prompt)
        return digest(observed)


class MoveFaultTrial(DiskTrial):
    initial = MoveTrial.initial

    def exercise(self, exchange, prompt, banked):
        check(banked, 'requires instrumented Banked boot')
        exchange(b'B0:\r', b' \r\n'+prompt)
        for target, marker, action in ((b'cfail', b'C', 'close'), (b'afail', b'A', 'attributes')):
            command = b'move test.dat b31:'+target+b'.dat'
            exchange(command+b'\r', b'\rB0> '+command+b' \r\n'+marker+b'\r\nWRITE ERROR\r\n'+prompt)
            self.snapshot('recover from failed '+action, 158)
        exchange(b'move test.dat b31:done.dat\r', b' \r\n123'+prompt)
        self.expected['31:DONE.DAT'] = self.expected.pop('0:TEST.DAT')
        self.snapshot('close, set attributes, then delete', 158)
        exchange(b'big\r', b' \r\n62 KiB COM passed\r\n'+prompt)
