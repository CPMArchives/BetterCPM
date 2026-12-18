#!/usr/bin/env python3
"""Exercise VAR snapshots on disposable copies of the Stage 6 disks."""
import argparse
from binascii import crc_hqx
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

import check_banked_modules as guest
from check_banked_calls import check

test = guest.test


def sealed(body):
    return body + crc_hqx(body, 0xffff).to_bytes(2, 'little')


def snapshot(key, value):
    record = bytes([len(key), len(value)]) + key + value
    return sealed(b'BVAR\x01'.ljust(126, b'\0') + len(record).to_bytes(2, 'little') + record.ljust(254, b'\0'))


class Session:
    def __init__(self, case, ansi):
        self.case = case
        self.ansi = ansi

    def exercise(self, x):
        row = test.commands.ROW if self.ansi else bytes
        prompt = row(b'B31> _ ') + row(b'B31> ') if self.ansi else test.commands.prompt()

        def cmd(text, *expected):
            reply = x(text + b'\r', prompt)
            for message in expected:
                check(row(message) in reply, f'{text}: missing {message} in {reply[-300:]!r}')
            return reply

        x(b'', test.recovery.HINT)
        start = x(b'\r', prompt)
        if self.case == 'roundtrip':
            check(row(b'Ignoring invalid') not in start, 'missing cold file should be silent')
            cmd(b'var /help', b'VAR /SAVE', b'VAR /LOAD', b'VAR /MERGE', b'VAR /CLEAR', b'VAR /HELP')
            cmd(b'var tag=Lab')
            cmd(b'var /save work.var')
            cmd(b'var /save')
            cmd(b'var /clear')
            cmd(b'var tag', b'VAR undefined.')
            cmd(b'var a=First;var tag=Local;var z=Last')
            cmd(b'var /merge work')
            cmd(b'var', b'A=First', b'TAG=Lab', b'Z=Last')
            cmd(b'var /load b31:work.var')
            cmd(b'var a', b'VAR undefined.')
            cmd(b'var literal=%%TAG%%')
            cmd(b'var /save B7:ALT')
            cmd(b'var /clear')
            cmd(b'var /load B7:ALT.VAR')
            cmd(b'var literal', b'LITERAL=%TAG%')
            cmd(b'var /d literal')
            cmd(b'var tag=Two words')
            cmd(b'var /save')
            cmd(b'var /load work.var')
            cmd(b'big', test.commands.BIG)
            cmd(b'env', b'TAG=Lab')
            cmd(b'var /load')
            cmd(b'var tag', b'TAG=Two words')
            cmd(b'var /clear')
            x(b'cold\r', test.recovery.HINT)
            x(b'\r', prompt)
            cmd(b'var tag', b'TAG=Two words')
            x(b'cold\r', test.recovery.HINT)
            x(b'R', test.recovery.ANSI_MENU if self.ansi else test.recovery.MENU)
            x(b'M', prompt)
            cmd(b'var tag', b'VAR undefined.')
            cmd(b'var /load')
            cmd(b'var tag', b'TAG=Two words')
        elif self.case == 'startup':
            check(row(b'BOOT-Before') in start, 'ECHO did not see the cold variable')
            cmd(b'var copy', b'COPY=Before')
            cmd(b'var tag', b'TAG=AFTER')
            cmd(b'eChO %COPY% $5', b'Before $5')
            cmd(b'var say=echo;%say% %copy%', b'B31> Before')
            cmd(b'ndr /load b0:work.ndr')
            cmd(b'echo Lab:%tag%', b'Lab:AFTER')
            cmd(b'rEm Lab:%MISSING%;echo %tag%', b'B31> AFTER')
        elif self.case == 'helper':
            check(row(b'VAR helper unavailable.') in start, 'unchecked helper')
            cmd(b'var tag=Safe')
            cmd(b'var /clear', b'VAR helper unavailable.')
            cmd(b'var tag', b'TAG=Safe')
        else:
            check(row(b'Ignoring invalid B0:SYSTEM.VAR.') in start, 'damaged cold file')
            cmd(b'var tag=Safe')
            cmd(b'var /load absent;var tag=Lost', b'VAR file not found.')
            for name in (b'bad', b'long', b'short', b'lower'):
                for switch in (b'/load', b'/merge', b'/save'):
                    cmd(b'var '+switch+b' '+name, b'VAR file invalid.')
            for tail in (b'/clear x', b'/help x', b'/save *.var', b'/load .var',
                         b'/save b32:x', b'/merge x.var y', b'/save x.com'):
                cmd(b'var '+tail, b'VAR invalid.')
            cmd(b'var /save blocked', b'Check VARSAVE.TMP')
            for name in (b'first', b'second', b'third', b'fourth'):
                cmd(b'var '+name+b'='+b'x'*42)
            cmd(b'var /merge bigset', b'VAR full.')
            cmd(b'var tag', b'TAG=Safe')
            cmd(b'var imported', b'VAR undefined.')
            cmd(b'big', test.commands.BIG)
        x(b'b0:exit\r', b'System halted', b'System halted')


def run(work, args, image, case):
    report = json.loads((image/'map.json').read_text())
    shutil.copytree(image, work/'disks')
    shutil.copyfile(guest.SDK/'diskdefs', work/'diskdefs')
    disk = 'disks/driveb.dsk'

    def copy(source, target):
        subprocess.run(['cpmcp', '-T', 'raw', '-f', 'banked', disk, source, target], cwd=work, check=True)

    def put(name, data):
        (work/'payload').write_bytes(data)
        copy('payload', name)

    good = snapshot(b'TAG', b'Before')
    boot = work/'disks/drivea.dsk'
    if case == 'startup':
        put('0:SYSTEM.VAR', good)
        subprocess.run(['cpmrm', '-f', 'banked', disk, '31:startup.sub'], cwd=work, check=True)
        put('31:STARTUP.SUB', b'REM %MISSING%\r\nECHO Boot-%TAG%\r\nVAR COPY=%TAG%\r\nVAR TAG=After\r\n\x1a')
    elif case == 'helper':
        raw = bytearray(boot.read_bytes())
        raw[report['components']['var-file']['offset']+100] ^= 1
        boot.write_bytes(raw)
    elif case == 'errors':
        bad = good[:-1]+bytes([good[-1]^1])
        put('0:SYSTEM.VAR', bad)
        put('31:BAD.VAR', bad)
        put('31:LONG.VAR', good+bytes(128))
        put('31:SHORT.VAR', good[:256])
        put('31:LOWER.VAR', snapshot(b'tag', b'Bad'))
        put('31:BIGSET.VAR', snapshot(b'IMPORTED', b'x'*100))
        put('31:VARSAVE.TMP', b'preserve'.ljust(128))
    before = boot.read_bytes()
    scenario = Session(case, report['recovery']['variant'] == 'ansi')
    steps, trace, _, _ = test.console.run_console(work, args, report['split'], case, scenario=scenario)
    check(boot.read_bytes() == before, 'changed boot image')
    if case == 'roundtrip':
        for name, value in [('0:SYSTEM.VAR', b'Two words'), ('31:WORK.VAR', b'Lab')]:
            copy(name, 'saved')
            check((work/'saved').read_bytes() == snapshot(b'TAG', value), name+' format')
    if case == 'errors':
        copy('31:BAD.VAR', 'saved')
        check((work/'saved').read_bytes() == bad, 'damaged snapshot overwritten')
    return dict(steps=len(steps), transcript=trace)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--images', type=Path, required=True)
    parser.add_argument('--simulator', type=Path, required=True)
    args = parser.parse_args()
    args.simulator = args.simulator.resolve()
    results = {}
    for key in sorted(guest.expected_profiles(), reverse=True):
        results[key] = {}
        for case in ('roundtrip', 'startup', 'errors', 'helper'):
            with tempfile.TemporaryDirectory() as tmp:
                results[key][case] = run(Path(tmp), args, args.images/key, case)
    print(json.dumps(results, indent=2, sort_keys=True))
