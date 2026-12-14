#!/usr/bin/env python3
"""Exercise the generated help and version recognizers before private stack setup."""
import tempfile
from pathlib import Path

from build_ccp import assemble
from test_bios import Z80
from test_utility_versions import expected_identification
from utility_help import text as help_text
from utility_versions import expand_versions

TOP = 0xD644  # cpmsim system stack, D624h through D643h


def tails():
    yield from (b'', b'LIST', b'LOAD FOO', b'/ver X', b'X /VER', b'/VER /VER',
                b'/v /ver', b'/hEl\t/vEr', b'/H /VER', b'/VER /help', b'/h/HELP',
                b'/ver/VER', b'/help.x', b' /helP\t/VER ', b'/ver\0', b'/VER\r',
                b'/HELPER\t/VER', b'/h /helper', b' ' * 127, b'X' * 127,
                b'/he ' * 30 + b'X /help', b'/ve ' * 30 + b'XX /ver')
    for word in (b'/h', b'/help', b'/ver'):
        for i in range(len(word)):
            yield word[:i]
            yield word[:i] + b'\t' + word
            for byte in range(256):
                yield word[:i] + bytes([byte]) + word[i+1:]


def check(image, tail, expected, limit):
    class GuardedMemory(bytearray):
        def __getitem__(self, key):
            if isinstance(key, int) and 129 + len(tail) <= key < 256:
                raise AssertionError(('read past tail', tail, key))
            return super().__getitem__(key)

    cpu = Z80(b'')
    cpu.mem = GuardedMemory(cpu.mem)
    cpu.mem[256:256+len(image)] = image
    cpu.mem[:3] = bytes.fromhex('c3ffff')  # warm boot stops at the runner sentinel
    cpu.mem[5:8] = bytes((0xDB, 254, 0xC9))
    cpu.mem[128] = len(tail)
    cpu.mem[129:129+len(tail)] = tail
    page = cpu.mem[:256]
    cpu.sp = low = TOP
    push = cpu.push

    def checked_push(value):
        nonlocal low
        push(value)
        low = min(low, cpu.sp)

    output = []

    def bdos(port):
        assert (port & 0xFF, cpu.c) == (254, 9), (port, cpu.c)
        end = cpu.mem.index(36, cpu.de)
        output.append(bytes(cpu.mem[cpu.de:end]))
        cpu.bc, cpu.de, cpu.hl = 0, 0, 0
        return 0

    cpu.push = checked_push
    cpu.port_read = bdos
    registers = (0xA5, 0x1234, 0x5678, 0x789A)
    cpu.a, cpu.bc, cpu.de, cpu.hl = registers
    cpu.z, cpu.carry = True, False
    cpu.run(256, limit=100000)
    assert output == expected, (tail, output, expected)
    assert cpu.mem[:256] == page, tail
    assert (cpu.a, cpu.bc, cpu.de, cpu.hl) == registers, tail
    assert cpu.z and not cpu.carry, tail
    # WBOOT leaves the runner and CALL UV_CHECK return addresses stacked.
    assert cpu.sp == (TOP-4 if expected else TOP), (tail, cpu.sp)
    used = TOP-low
    assert used <= limit, (tail, used, limit)
    return used


def main():
    source = expand_versions('        ORG 0100H\nSTART: CALL UV_CHECK\n        RET\n'
                             '; @utility-version STAT@\n        END\n')
    help_screen = help_text('STAT').encode()
    version = expected_identification('STAT').encode()
    with tempfile.TemporaryDirectory(prefix='bettercpm-version-stack-') as temp:
        work = Path(temp)
        image = assemble(Path.home()/'bin/z80asm', source, work/'version.bin',
                         work/'version.lst', 0x100)
        peaks = {'fall-through': 0, 'help': 0, 'version': 0}
        for count, tail in enumerate(tails(), 1):
            assert len(tail) <= 127
            words = tail.lower().replace(b'\t', b' ').split(b' ')
            if b'/h' in words or b'/help' in words:
                path, expected = 'help', [help_screen]
            elif b'/ver' in words:
                path, expected = 'version', [version]
            else:
                path, expected = 'fall-through', []
            used = check(image, tail, expected, 22 if expected else 20)
            peaks[path] = max(peaks[path], used)
        print(f'PASS: {count} bounded tails, exact queries, registers and stack. '
              f'Peak bytes out of 32 (BDOS intercepted): {peaks}')


if __name__ == '__main__':
    main()
