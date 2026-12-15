#!/usr/bin/env python3
"""Check dirty random seeks between S2 groups on disposable sparse CCS disks."""
from banked_extent_trial import NAME, call, fcb, recovery, retry, run
from check_banked_calls import check
from check_banked_files import RECORD

# Each source grows into the last or second record of a populated block.
# The two reverse seeks distinguish the S2-only change and the 24-bit EOF.
SEEKS = [(4095, 4096), (32767, 32768), (61441, 57344), (65535, 57344)]
FAULTS = [('missing', 33), ('disk', 34), ('disk', 40), ('directory', 34), ('directory', 40)]
FIRST, SECOND, TARGET, ZERO = 0xa1, 0xa2, 0xab, 0x37


def requests(n, target, kind, fn):
    """Pair each guest instruction with its expected status, DMA and FCB."""
    blocks = range(9, 9+2*(n % 256//16+1), 2)
    low = fcb(0, 2, [1])
    previous = fcb(n-1, n % 128, blocks)
    dirty = fcb(n, n % 128+1, blocks, False)
    clean = fcb(n, n % 128+1, blocks)
    dest = fcb(target, 1, [2 if kind == 'missing' else 41], False)
    saved = fcb(target, 1, [2 if kind == 'missing' else 41])
    start = call(15, 0, low)
    error = call(fn, target, dirty, TARGET, retry.ERROR[kind])
    position = call(36, 0, dirty, rr=n)
    # Leave via warm boot, with no explicit Close to mask lost metadata.
    fail = [start, call(33, n-1, previous, result=(n-1) % 256),
            call(34, n, dirty, FIRST), error, position, call(35, 0, dirty, rr=n+1)]
    end = [call(33, 0, low, result=ZERO), call(16, 0, low),
           call(35, 0, low, rr=max(n, target)+1)]
    again = [start, call(33, n, clean, result=FIRST), call(34, n, dirty, SECOND),
             error, error, position]
    if kind != 'missing':
        again.append(call(19, target, dirty))
    again += [call(40 if fn == 40 else 34, target, dest, TARGET),
              call(33, target, dest, result=TARGET), call(36, 0, dest, rr=target),
              call(33, n, clean, result=SECOND)] + end
    cold = [start, call(33, n-1, fcb(n-1, n % 128+1, blocks), result=(n-1) % 256),
            call(33, n, clean, result=SECOND), call(33, target, saved, result=TARGET)] + end
    return dict(fail=fail, retry=again, cold=cold)


def images(work, args, n, target, kind, fn, plan):
    """Model the exact physical images without consulting guest output."""
    probes = {name: [step for step, _ in rows] for name, rows in plan.items()}
    raw = bytearray(retry.media(work, args, n % 256, kind, probes))

    def slot(index):
        return retry.record_offset(args.fmt, index//4)+32*(index % 4)

    def put(block, record, value):
        start = retry.record_offset(args.fmt, block*16+record)
        raw[start:start+RECORD] = bytes([value])*RECORD

    # The CCS disk cannot hold even one dense 512 KiB S2 group. Use the
    # real first entry as a low-record sentinel and relocate only EX/S2
    # on the existing, fragmented high entry. No intervening allocation.
    low, high = slot(0), slot(9)
    check(raw[low:low+17] == b'\0TEST    DAT\0\0\0\x02\x01' and
          raw[high:high+12] == b'\0'+NAME and raw[high+15] == n % 128, 'seed geometry')
    raw[low+1:low+12] = NAME
    put(1, 0, ZERO)
    raw[high+12], raw[high+14] = n//128 % 32, n//4096
    before = bytes(raw)
    (work/'disks/driveb.dsk').write_bytes(before)
    recovery.filesystem(work, 'disks/driveb.dsk')

    block = 9+2*(n % 256//16)
    put(block, n % 16, FIRST)
    raw[high+15] += 1
    failed = bytes(raw)
    put(block, n % 16, SECOND)
    # Missing reads need no release. Otherwise RELEASE.DAT supplies
    # the first available slot and block after the intentional deletion.
    pos, new = (slot(2), 2) if kind == 'missing' else (slot(10), 41)
    check(target % 4096 == 0, 'target must begin a new S2 group')
    raw[pos:pos+32] = b'\0'+NAME+bytes([0, 0, target//4096, 1, new])+bytes(15)
    put(new, 0, TARGET)
    if fn == 40:
        for i in range(1, 16):
            put(new, i, 0)
    final = bytes(raw)
    return before, dict(fail=failed, retry=final, cold=final)


if __name__ == '__main__':
    cases = [(n, target, kind, fn) for n, target in SEEKS for kind, fn in FAULTS]
    run(__file__, __doc__, 'Dirty random seeks and S2 rollover on sparse CCS media',
        cases, requests, images)
