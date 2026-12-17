#!/usr/bin/env python3
"""Exercise Stage 5D on temporary cpmsim disks. No changes to the supplied images."""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

import build_banked_commands as commands
import check_banked_console as console
import check_banked_recovery_console as recovery
from check_banked_calls import check, digest, ROOT

HINT = b'Enter: boot\r\n'
BIG = b'62 KiB COM passed'
ROW = recovery.AnsiConsole.row


def prompt(text=b'B31> '):
    return b'\r\n' + text + b'\r' + text + b'_ \r' + text


class Default:
    def __init__(self, tick):
        self.tick = tick

    def exercise(self, x):
        def line(cmd, mark=b'B31> ', contains=b''):
            output = x(cmd+b'\r', prompt(mark))
            check(contains in output, f'{cmd}: missing {contains!r} in {output[-400:]!r}')
            return output

        x(b'', HINT)
        x(b'\r', prompt())
        line(b'stat mem', contains=b'TPA 63488 bytes')
        line(b'var dest=lab:;var tag=Workbench')
        result = line(b'ndr /load b0:work.ndr;path lab: dev: tools:;%dest%;who', b'B1 [LAB]> ', b'From B1, user 01')
        check(b'B1:[LAB] | B2:[DEV] | B0:[TOOLS]' in result, 'named PATH')
        line(b'prompt $D$U$N $[tag]>', b'B1 [LAB] Workbench> ')
        line(b'c15:;var tag=Changed;big', b'C15 Changed> ', BIG)
        line(b'env', b'C15 Changed> ', b'TAG=Changed\r\n')
        line(b'\x0b', b'C15 Changed> ', b'TAG=Changed\r\n')
        batch = line(b'b31:;submit ask', b'B31 Changed> ', b'From B1, user 31')
        for expected in (b'Read back [FROM BATCH]', b'Read back [PRICE $5]', BIG):
            check(expected in batch, 'incomplete XSUB sequence')
        line(b'var bad=%missing%;var tag=BAD', b'B31 Changed> ', b'VAR undefined.')
        line(b'badcmd;var tag=BAD', b'B31 Changed> ', b'?')
        line(b'xl;var tag=BAD', b'B31 Changed> ', b'FILE WILL NOT FIT')
        x(b'ask;var tag=BAD\r', b'First? ')
        x(b'\x03', prompt(b'B31 Changed> '))
        line(b'env', b'B31 Changed> ', b'TAG=Changed\r\n')
        line(b'prompt $B$O $V $$', b'BetterCP/M Banked 1.0 $ ')
        line(b'prompt $[absent]$N')
        line(b'prompt $O$O$O$O')
        line(b'prompt')
        if self.tick:
            # Stop at the first complete visible cursor, before the final replay.
            result = x(b'prompt $A $T>\r', b'\r\n', b'> _ \r')
            stamp = re.search(rb'(\d\d-\d\d-\d\d \d\d:\d\d:\d\d> )_ \r$', result)
            check(stamp, 'RTC prompt')
            time.sleep(1.05)
            result = x(b'\x0b\r', b'prompt $A $T>', b'> _ \r')
            check(stamp[1]+b'prompt $A $T>' in result and not result.endswith(stamp[1]+b'_ \r'),
                  'clock changed during history redraw or failed to advance')
            line(b'prompt')
        line(b'config /prompt first', contains=b'Prompt saved')
        line(b'config /prompt $D$U!', contains=b'Prompt saved')
        line(b'prompt override', b'override ')
        line(b'big', b'override ', BIG)
        x(b'cold\r', HINT)
        x(b'\r', prompt(b'B31! '))
        result = line(b'env', b'B31! ')
        check(b'TAG=' not in result, 'cold boot retained variables')
        x(b'cold\r', HINT)
        x(b'R', recovery.MENU)
        x(b'M', prompt())
        x(b'exit\r', b'System halted', b'System halted')


class Damaged:
    def __init__(self, ansi):
        self.menu = recovery.ANSI_MENU if ansi else recovery.MENU

    def exercise(self, x):
        x(b'', HINT)
        for key in (b'\r', b'V', b'M'):
            check(b'CCP failed' in x(key, self.menu), 'recovery accepted damaged CCP')
        x(b'H', b'System halted', b'System halted')


class Script:
    def exercise(self, x):
        x(b'', HINT)
        x(b'\r', prompt(b'SCRIPT> '))
        result = x(b'big\r', prompt(b'SCRIPT> '))
        check(BIG in result, 'startup override lost')
        x(b'exit\r', b'System halted', b'System halted')


class Ansi:
    def exercise(self, x):
        plain = ROW(b'B31> _ ') + ROW(b'B31> ')
        x(b'', HINT)
        x(b'\r', plain)
        start = b'\x1b[24;1H'
        bold = start + b'\x1b[0;7m' + ROW(b'B31> ')[len(start):] + b'\x1b[0m'
        mark = bold + b'_\x1b[24;7H \x1b[24;8H' + bold
        x(b'prompt $B$D$U>\r', mark)
        check(ROW(BIG) in x(b'big\r', mark), 'ANSI warm return')
        x(b'prompt\r', plain)
        x(b'exit\r', b'System halted', b'System halted')


class Mini:
    def __init__(self, ansi):
        self.row = ROW if ansi else bytes

    def exercise(self, x):
        x(b'', HINT)
        data = x(b'\r', self.row(b'mini B31# '))
        check(self.row(b'Mini CCP 1') in data, 'wrong cold shell')
        for user in (b'15', b'31'):
            mark = self.row(b'mini B' + user + b'# ')
            x(b'b'+user+b':\r', mark)
            for cmd, expected in [(b'probe', b'From B0, user '+user), (b'big', BIG),
                                  (b'badcmd', b'No such program'), (b'xl', b'FILE WILL NOT FIT')]:
                result = x(cmd+b'\r', mark)
                check(self.row(expected) in result, f'mini {cmd} {user}: {result[-330:]!r}')
            x(b'ask\r', self.row(b'First? '))
            x(b'\x03', mark)
            check(self.row(b'From B0, user '+user) in x(b'probe\r', mark), 'Ctrl-C lost user')
        x(b'exit\r', b'System halted', b'System halted')


def trial(args, variant, abi, split):
    relative = Path(f'abi{abi}') / f'{split:04X}'
    source = args.images / variant / 'default' / relative
    other = args.images / variant / 'mini' / relative
    disk = (source / 'drivea.dsk').read_bytes()
    built = (other / 'drivea.dsk').read_bytes()
    report = json.loads((source / 'map.json').read_text())
    check(digest(disk) == report['boot_sha256'] and report['common'] == 0xf900, 'boot or TPA drift')
    pos = commands.OFFSET
    package = built[pos:pos+commands.SIZE]
    installed = commands.install(disk, package)
    check(disk != installed and built == installed, 'build-time and installed shell differ')
    check(disk[:pos] == installed[:pos] and disk[pos+commands.SIZE:] == installed[pos+commands.SIZE:],
          'replacement changed bytes outside CCP')
    for broken in (package[:-1], bytes([package[0] ^ 1])+package[1:], commands.package(bytes(16))):
        try:
            commands.install(disk, broken)
        except ValueError:
            continue
        raise ValueError('malformed package accepted')
    ansi = variant == 'ansi'
    counts = {}
    damaged = bytearray(installed)
    damaged[pos+128] ^= 1
    cases = [('default', disk, Ansi() if ansi else Default(abi == 2 and split == 0x8000)),
             ('installed', installed, Mini(ansi)), ('damaged', damaged, Damaged(ansi))]
    if not ansi:
        cases.append(('startup', disk, Script()))
    for name, image, scenario in cases:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            disks = work / 'disks'
            shutil.copytree(source, disks)
            (disks / 'drivea.dsk').write_bytes(image)
            if name in ('installed', 'startup'):
                builder = commands.base.Builder(args.profile, work, args.assembler)
                builder.write_diskdefs()
            if name == 'startup':
                (work / 'startup').write_bytes(b'PROMPT SCRIPT>\r\n\x1a')
                subprocess.run(['cpmrm', '-f', 'banked', 'disks/driveb.dsk', '31:startup.sub'], cwd=work, check=True)
                subprocess.run(['cpmcp', '-T', 'raw', '-f', 'banked', 'disks/driveb.dsk',
                                'startup', '31:STARTUP.SUB'], cwd=work, check=True)
            if name == 'installed':
                probe = (ROOT / 'docs/engineering/evidence/2.0-console-path/who.mac').read_text()
                # Return normally after changing both drive and user. A prompt alone cannot
                # distinguish a correct restore from a cached label or packed page zero.
                probe = probe.replace('        RET\nMSG:', '''        LD E,3
        LD C,32
        CALL 5
        LD E,2
        LD C,14
        CALL 5
        RET
MSG:''')
                builder.assemble('probe', 256, probe, AREA=0)
                subprocess.run(['cpmcp', '-T', 'raw', '-f', 'banked', 'disks/driveb.dsk',
                                'probe.bin', '0:PROBE.COM'], cwd=work, check=True)
            steps, _, _, _ = console.run_console(work, args, split, name, scenario=scenario)
            counts[name] = len(steps)
            check((disks / 'drivea.dsk').read_bytes() == image, 'session modified boot image')
    return dict(boot=digest(disk), replaced=digest(installed), data=report['data_sha256'],
                package=digest(package), steps=counts, tpa=report['common']-256)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('profile', type=Path)
    parser.add_argument('--images', type=Path, required=True)
    parser.add_argument('--simulator', type=Path, required=True)
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    args = parser.parse_args()
    for key, value in vars(args).items():
        setattr(args, key, value.resolve())
    results = {f'{variant}/abi{abi}/{split:04X}': trial(args, variant, abi, split)
               for variant in ('basic', 'ansi') for abi in (2, 1) for split in (0x8000, 0xc000)}
    check(len({item['package'] for item in results.values()}) == 1, 'mini depends on kernel profile')
    print(json.dumps(results, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
