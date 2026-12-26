#!/usr/bin/env python3
"""Exercise final BIOS failures in every assembled BDOS disk-I/O path."""
from pathlib import Path
import test_unified_bdos as foundation
from test_bios import Z80, BASE as BIOS, require

S = foundation.symbols()


def wrapper_checks():
    """Feed status and key sequences at the BIOS boundary in the Z80 fixture."""
    count = 0
    for name, kind in [('UB_IOREAD',255), ('UB_IODIR',254),
                       ('UB_IOWR',0), ('UB_IOWR',1), ('UB_IOWR',2)]:
        scenarios = [([0], b'', False)]
        for error in (1,2,255):
            scenarios.extend([([error], b'A', True), ([error], b'\x03', True),
                              ([error], b'a', True), ([error,0], b'r', False),
                              ([error,error,0], b'RR', False),
                              ([error,error], b'R\x03', True)])
            if name=='UB_IOREAD':
                scenarios.extend(([error], key, False) for key in (b'I',b'i',b'\r'))
            else:
                scenarios.extend([([error,0], b'Ii\r?R', False),
                                  ([error], b'I\rA', True)])
        for statuses, keys, abort in scenarios:
            cpu = Z80(b'')
            calls, console, pending = [], bytearray(), list(keys)

            class Provider(bytearray):
                def __getitem__(self, address):
                    if isinstance(address,int) and address == cpu.pc:
                        if address in (BIOS+39,BIOS+42):
                            calls.append((address,cpu.c))
                            cpu.a = statuses[len(calls)-1]
                            cpu.bc = 0x7654  # BIOS need not retain write type
                            return 0xc9
                        if address==BIOS+9:
                            cpu.a = pending.pop(0)
                            cpu.bc = 0x5678
                            return 0xc9
                        if address==BIOS+12:
                            console.append(cpu.c)
                            cpu.bc = 0
                            return 0xc9
                    return super().__getitem__(address)

            cpu.mem = Provider(cpu.mem)
            cpu.mem[0] = 0xc3
            cpu.setword(1, BIOS+3)
            cpu.mem[BIOS+3:BIOS+6] = bytes((0xc3,255,255))
            image = foundation.IMAGE.read_bytes()
            cpu.mem[foundation.BASE:foundation.BASE+len(image)] = image
            cpu.sp, cpu.bc, cpu.de, cpu.hl, cpu.ix = 0x9000, kind, 0x5678, 0x9abc, 0xabcd
            cpu.mem[S['UB_DIRTY']] = 1
            cpu.run(S[name], limit=20000)
            vector = BIOS+(42 if name=='UB_IOWR' else 39)
            require(calls==[(vector,kind)]*len(statuses), 'wrong direction, count or write type')
            require(not pending, 'returned before consuming the required response')
            prefix = b'I/R/A' if name=='UB_IOREAD' else b'R/A'
            require(console==(prefix+b' - Bad Sector\r\n')*len(keys), 'wrong choices or prompt count')
            if abort:
                require(cpu.mem[S['UB_DIRTY']]==0 and cpu.sp<0x9000, 'unsafe abort')
            else:
                require(cpu.a==0 and cpu.z and cpu.sp==0x9000, 'invalid return')
                require((cpu.bc,cpu.de,cpu.hl,cpu.ix)==(kind,0x5678,0x9abc,0xabcd),
                        'operator path damaged registers')
            count += 1
    print(count, 'BIOS direction, write type, retry, ignore and abort cases passed')


def all_paths():
    """Run the filesystem foundation with failures after every physical I/O."""
    source = Path(foundation.__file__).read_text()
    inject = '''
    def put(address, data):
        cpu.mem[address:address+len(data)] = bytes(data)
    # Fail BEFORE each physical operation. Only the retry reaches the BIOS.
    for name, vector, hook in (('UB_TRYREAD',39,0x9000), ('UB_TRYWRITE',42,0x9020)):
        cpu.setword(state[name]+1,hook)
        put(hook,[0x3a,0x90,0x90,0xee,1,0x32,0x90,0x90,0xb7,
                  0xca,(BIOS_BASE+vector)&255,(BIOS_BASE+vector)>>8,
                  0x32,0x91,0x90,0xc9])
    # Keep operator input separate from scripted console tests.
    cpu.setword(state['UB_SECKEY']+1,0x9040)
    put(0x9040,[0x3e,82,0xc9])
    start=state['UB_SECOUT']
    console_call=next(a for a in range(start,start+24) if cpu.mem[a]==0xcd)
    cpu.setword(console_call+1,0x9043)
    put(0x9043,[0xc9])
'''
    source = source.replace('    state = symbols()\n', '    state = symbols()\n' + inject)
    source = source.replace(
        '    print(f"BDOS private stack high-water:',
        '    require(cpu.mem[0x9091] == 1 and cpu.mem[0x9090] == 0, "no faults injected")\n'
        '    print(f"BDOS private stack high-water:')
    env = dict(foundation.__dict__, __name__='recovery_foundation')
    exec(compile(source, foundation.__file__, 'exec'), env)
    env['main']()


if __name__ == '__main__':
    wrapper_checks()
    all_paths()
