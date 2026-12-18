#!/usr/bin/env python3
"""Check the relocated default CCP independently of CPX or transient programs."""
from test_ccp import call, symbol, require
from test_var import machine, command, expand


def test_rem():
    for capacity in (0, 1):
        cpu, _, output = machine(capacity)
        entry, dispatch = symbol('CCP_REM'), symbol('CCP_DISPATCH')
        count, data = symbol('CCP_COUNT'), symbol('CCP_DATA')
        # Stop at the next prompt, after running the real dispatch path.
        cpu.mem[symbol('CCP_LOOP')] = 0xc9
        remarks = (b'REM', b'rEm ', b'  rem %MISSING%', b'REM 100% done',
                   b'REM LAB:*.TXT', b'REM '+b'X'*123)
        others = (b'', b'  ', b'R', b'RE', b'REMARK', b'REM.COM', b'REM:',
                  b'REM=1', b':REM', b'.REM', b'A:REM', b'REM\ttext')
        for line in remarks + others:
            cpu.mem[count] = len(line)
            cpu.mem[data:data+len(line)] = line
            call(cpu, entry)
            require(bool(cpu.z) == (line in remarks), repr(line))
            if line in remarks:
                call(cpu, dispatch)
            require(not output, repr((line, output)))
            require(cpu.mem[count] == len(line) and
                    bytes(cpu.mem[data:data+len(line)]) == line, repr(line))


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
    test_rem()
    test_echo()
    test_dispatch()
    print('PASS core REM, ECHO, command boundaries and all monitor handlers')
