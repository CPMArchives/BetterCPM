#!/usr/bin/env python3
"""Trace failed logical Close vs ignored BIOS writes on the built Standard BDOS.

Run after building the BDOS and BIOS used by test_unified_bdos.py.
The in-memory provider counts writes but never persists a sector. This tests
control flow only. It cannot determine what a real BIOS transferred.
"""
import contextlib
import io
import test_unified_bdos as foundation


def fixture():
    captured = []
    original = foundation.Z80

    def capture(*args, **kwargs):
        cpu = original(*args, **kwargs)
        captured.append(cpu)
        return cpu

    foundation.Z80 = capture
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            foundation.main()
    finally:
        foundation.Z80 = original
    cpu, = captured
    labels = foundation.symbols()
    # Restore the actual public entry after the legacy cache fixture.
    base = foundation.BASE
    image = foundation.IMAGE.read_bytes()
    cpu.mem[base:labels['UB_OLDSP']] = image[:labels['UB_OLDSP']-base]
    return cpu, labels


def main():
    cpu, labels = fixture()
    names = ('UB_CCORE','UB_PUBLISH','UB_BAD','UB_RETA','UB_RETHL',
             'UB_EXTENT','UB_CLCLEAN','UB_DIRWRITE','UB_IOWR',
             'UB_IGNOR','UB_MABORT','UB_NXOPEN')
    protected = 'UB_TRYWRITE' in labels
    watched = {labels[n]:n for n in names}
    if protected:
        # The new common dispatcher also carries reads. Count actual writes.
        del watched[labels['UB_IOWR']]
        watched[labels['UB_TRYWRITE']] = 'UB_IOWR'
    replies = []
    trace = []

    class TraceMemory(bytearray):
        def __getitem__(self, key):
            if isinstance(key, int) and key == cpu.pc and key in watched:
                trace.append(watched[key])
            if key==foundation.BIOS_BASE+9 and key==cpu.pc and replies:
                cpu.a = replies.pop(0)
                return 0xc9
            return super().__getitem__(key)

    initial, sp = bytes(cpu.mem), cpu.sp
    cpu.mem = TraceMemory(initial)
    passed = 0
    fcb = foundation.FCB

    def call(fn, arg=0):
        trace.clear()
        cpu.ix, cpu.c, cpu.de = 0xA55A, fn, arg
        cpu.run(foundation.BASE, limit=100000)
        return cpu.a

    for bsh, exm in ((3,0),(4,1)):
        for scenario in ('missing','clean','ok','ignore','abort'):
            for fn in (16,21,33,34,40):
                cpu.mem[:] = initial
                call(31)
                dpb = cpu.hl
                cpu.mem[dpb+2:dpb+5] = bytes((bsh,(1<<bsh)-1,exm))
                cpu.setword(dpb+5,31)
                cpu.setword(dpb+7,15)
                cpu.mem[dpb+9:dpb+11] = bytes((0x80,0))
                directory = bytearray([229])*512
                directory[:32] = bytes(32)
                directory[1:12] = b'OWNER   DAT'
                directory[15:17] = bytes([1,1])
                if scenario=='missing':
                    directory[0] = 229
                cpu.mem[foundation.FIXTURE:foundation.FIXTURE+512] = directory
                call(32,0)
                assert call(13)==0
                cpu.mem[fcb:fcb+36] = bytes(36)
                cpu.mem[fcb+1:fcb+12] = b'OWNER   DAT'
                cpu.mem[fcb+15:fcb+17] = bytes([1,1])
                cpu.mem[fcb+32] = 128 if fn==21 else 0
                cpu.mem[fcb+34] = 2
                if scenario=='clean':
                    cpu.mem[fcb+14] = 128
                if scenario in ('ignore','abort'):
                    bios = foundation.BIOS_BASE
                    # Fail each BIOS write, ignore console output and select
                    # an ordinary key or Ctrl-C at Bad Sector. Stop at WBOOT.
                    cpu.mem[bios+42:bios+45] = bytes([0x3E,1,0xC9])
                    cpu.mem[bios+12] = 0xC9
                    cpu.mem[bios+9:bios+12] = bytes([0x3E,3 if scenario=='abort' else 73,0xC9])
                    cpu.mem[bios+3:bios+6] = bytes([0xC3,255,255])
                reject_ignore = protected and scenario=='ignore'
                if reject_ignore:
                    # A rejected Ignore must leave the same caller suspended.
                    replies[:] = [ord('I'),13,ord('A')]
                before = cpu.mem[fcb:fcb+36]
                result = call(fn, fcb)
                status = 'WBOOT' if scenario=='abort' or reject_ignore else hex(result)
                print(bsh,scenario,fn,status,' '.join(trace))
                assert 'UB_CCORE' in trace
                if scenario=='abort' or reject_ignore:
                    assert not replies and 'UB_IGNOR' not in trace
                    assert trace.count('UB_IOWR')==1
                    assert trace[-1]=='UB_MABORT' and 'UB_EXTENT' not in trace
                    assert cpu.mem[labels['UB_DIRTY']]==0
                    assert 'UB_IOWR' in trace and 'UB_CLCLEAN' not in trace
                    passed += 1
                    cpu.sp = sp
                    continue
                assert cpu.sp==sp and cpu.ix==0xA55A
                if scenario=='missing':
                    expected = 3 if fn in (33, 34, 40) else 255
                    assert result == expected and trace[-2:] == ['UB_RETA', 'UB_RETHL']
                    assert 'UB_BAD' not in trace
                    assert 'UB_EXTENT' not in trace and 'UB_IOWR' not in trace
                    assert cpu.mem[fcb:fcb+36]==before
                else:
                    assert 'UB_CLCLEAN' in trace
                    assert ('UB_EXTENT' in trace)==(fn!=16)
                    assert ('UB_IGNOR' in trace)==(scenario=='ignore')
                    if scenario=='ignore':
                        # Characterization of the legacy policy, not a guarantee
                        # that ignored writes reached the medium.
                        assert trace.index('UB_IGNOR') < trace.index('UB_CLCLEAN')
                        if fn in (21,34,40):
                            assert result==0
                    if fn==16:
                        assert cpu.mem[fcb+14]&128
                        if scenario!='clean':
                            assert result<4
                passed += 1
    assert passed==50
    print('PASS 50 explicit Close, sequential and random call traces')


if __name__=='__main__':
    main()
