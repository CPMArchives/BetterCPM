#!/usr/bin/env python3
"""Check the relocated default CCP independently of CPX or transient programs."""
from test_ccp import call, symbol, require
from test_var import machine, command, expand


def test_echo():
    cpu, _, output = machine()
    command(cpu, b'VAR name=MiXeD $5')
    command(cpu, b'VAR say=eCho')
    entry = symbol('CCP_ECHO')
    for line, expected in (
        (b'ECHO', b''), (b'Echo ', b''), (b'eCHo  a  b ', b' a  b '),
        (b'%say% %name% %%', b'MiXeD $5 %'), (b'echo ON', b'ON'),
        (b'echo off', b'off'), (b'echo Lab:File.Ext', b'Lab:File.Ext'),
        (b'echo '+b'Z'*122, b'Z'*122),
        *((line, None) for line in (b'E', b'EC', b'ECH', b'ECHOX', b':ECHO',
                                    b'.ECHO', b'A:ECHO', b'ECHO.COM', b'ECHO=1')),
    ):
        output.clear()
        expanded = expand(cpu, line)
        require(not cpu.carry, repr(line))
        call(cpu, entry)
        require(bool(cpu.z) == (expected is not None), repr(line))
        require(bytes(output) == (b'' if expected is None else expected+b'\r\n'),
                repr((line, output)))
        data = symbol('CCP_DATA')
        require(bytes(cpu.mem[data:data+len(expanded)]) == expanded, 'edited ECHO text')


def test_dispatch():
    # Stand-ins record exactly which handler ran, without actually jumping to
    # the user's address or writing disk/memory. Verify the argument span too.
    cpu, _, _ = machine()
    entry, data = symbol('CCP_CORE'), symbol('CCP_DATA')
    names = (b'GET', b'JUMP', b'PEEK', b'POKE', b'SAVE', b'GO')
    for number, name in enumerate(names, 1):
        address = symbol('CCP_'+name.decode())
        cpu.mem[address:address+3] = bytes((0x3e, number, 0xc9))
    for name in names+(b'P',):
        for suffix in (b'', b'   ', b'   0123 ABC', b'X', b'.COM'):
            line = name+suffix
            cpu.mem[data:data+len(line)] = line
            cpu.mem[symbol('CCP_COUNT')] = len(line)
            call(cpu, entry)
            hit = not suffix or suffix.startswith(b' ')
            require(cpu.carry == hit, repr(line))
            if hit:
                tail = suffix.lstrip()
                require(cpu.a == names.index(b'PEEK' if name == b'P' else name)+1,
                        repr(line))
                require(cpu.b == len(tail) and cpu.hl == data+len(line)-len(tail),
                        repr((line, cpu.hl, cpu.b)))


if __name__ == '__main__':
    test_echo()
    test_dispatch()
    print('PASS core ECHO, command boundaries and all monitor handlers')
