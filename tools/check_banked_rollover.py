#!/usr/bin/env python3
"""Check sequential rollover after failed random growth on sparse Banked CCS disks."""
from banked_extent_trial import NAME, call, fcb, recovery, retry, run
from check_banked_calls import check
from check_banked_files import RECORD

# A new directory entry, a shared entry, and three S2 transitions.
LAST = (511, 3967, 4095, 32767, 61439)
FIRST, SECOND, APPEND, ZERO, FREE = 0xa1, 0xa2, 0xab, 0x37, 0x5d
# Sequential calls must ignore and preserve these unrelated random fields.
MARK = 0x5aa5


def requests(n, kind, fn):
    target = n+1
    shared = target % 256 != 0
    blocks = list(range(9, 24 if shared else 40, 2))
    following = (blocks if shared else [])+[41]
    low = fcb(0, 2, [1])
    original = fcb(n-16, 112, blocks[:-1])
    last = fcb(n, 128, blocks, False)
    boundary = fcb(n, 128, blocks, False, cr=128)
    # A shared directory entry activates the empty upper half. Otherwise
    # rollover cannot acquire the next extent and must restore CR = 128.
    stopped = fcb(target, 0, blocks) if shared else boundary
    grown = fcb(target, 1, following, False, cr=1)
    closed = fcb(target, 1, following, cr=1)
    saved = following if shared else blocks
    failure = call(fn, target, last, 0xad, status=retry.ERROR[kind])
    blocked = call(21, MARK, stopped, 0xae, status=2 if kind == 'disk' else 1)
    position = call(36, 0, stopped, rr=target)
    start = call(15, 0, low)

    # The first write takes a whole block. A failed random seek must
    # still leave CR pointing at the written record, ready for Read.
    eof = call(20, MARK, stopped, status=1)
    fail = [start, call(33, n-16, original, result=(n-16) % 256),
            call(fn, n, last, FIRST), failure, call(20, MARK, boundary, result=FIRST),
            eof, eof, blocked, position, call(35, 0, stopped, rr=target)]

    # Resubmit from a cold boot. Write of record n succeeds even if its
    # speculative advance fails. Only the next Write may report full.
    again = [start, call(33, n, fcb(n, 128, blocks), result=FIRST),
             call(34, n, last, FIRST), failure, call(21, MARK, stopped, SECOND),
             blocked, blocked, position, call(19, MARK, stopped),
             call(21, MARK, grown, APPEND), call(36, 0, grown, rr=target+1),
             call(16, 0, closed, status=1 if shared else 2),
             call(35, 0, closed, rr=target+1)]

    # Check the first skipped record in the newly allocated block and
    # read through the boundary. No write is allowed in this process.
    cold = [start, call(33, n-15, fcb(n-15, 128, saved), result=0 if fn == 40 else FREE),
            call(33, n, fcb(n, 128, saved), result=SECOND),
            call(20, MARK, fcb(n, 128, saved, cr=128), result=SECOND),
            call(20, MARK, closed, result=APPEND), call(20, MARK, closed, status=1),
            call(33, 0, low, result=ZERO), call(16, 0, low), call(35, 0, low, rr=target+1)]
    return dict(fail=fail, retry=again, cold=cold)


def images(work, args, n, kind, fn, plan):
    probes = {name: [step for step, _ in rows] for name, rows in plan.items()}
    raw = bytearray(retry.media(work, args, n % 256, kind, probes))

    def slot(index):
        return retry.record_offset(args.fmt, index//4)+32*(index % 4)

    def put(block, record, value):
        offset = retry.record_offset(args.fmt, block*16+record)
        raw[offset:offset+RECORD] = bytes([value])*RECORD

    # The original disk fixture is full in the requested dimension.
    # Remove the last source allocation before login. In disk cases
    # this is now the sole available block, with a known old payload.
    low, high, release = slot(0), slot(9), slot(10)
    index = (n % 256)//16
    block = 9+2*index
    check(raw[low:low+12] == b'\0TEST    DAT' and raw[high:high+12] == b'\0'+NAME and
          raw[high+15] == 127 and raw[high+16+index] == block and
          raw[release:release+17] == b'\0RELEASE DAT\0\0\0\x01\x29', 'seed geometry')
    raw[low+1:low+12] = NAME
    put(1, 0, ZERO)
    raw[high+12], raw[high+14] = n//128 % 32, n//4096
    raw[high+15] = 112
    raw[high+16+index] = 0
    for i in range(16):
        put(block, i, FREE)
    before = bytes(raw)
    (work/'disks/driveb.dsk').write_bytes(before)
    recovery.filesystem(work, 'disks/driveb.dsk')

    raw[high+15] = 128
    raw[high+16+index] = block
    if fn == 40:
        for i in range(15):
            put(block, i, 0)
    put(block, 15, FIRST)
    failed = bytes(raw)

    put(block, 15, SECOND)
    put(41, 0, APPEND)
    target = n+1
    if target % 256:
        raw[release] = 0xe5
        raw[high+12] += 1
        raw[high+15] = 1
        raw[high+17+index] = 41
    else:
        raw[release:release+32] = b'\0'+NAME+bytes([target//128 % 32, 0, target//4096, 1, 41])+bytes(15)
    final = bytes(raw)
    return before, dict(fail=failed, retry=final, cold=final)


if __name__ == '__main__':
    # An EXM sibling needs no additional directory slot.
    cases = [(n, kind, fn) for n in LAST for kind in ('disk', 'directory')
             for fn in (34, 40) if kind == 'disk' or (n+1) % 256 == 0]
    run(__file__, __doc__, 'Sequential rollover after failed Banked random growth on CCS',
        cases, requests, images)
