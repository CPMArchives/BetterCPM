#!/usr/bin/env python3
"""Exercise clean boot, interrupted staging and full-set restoration on cpmsim."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import banked_disk_set as sets
import check_banked_integration as test
from check_banked_calls import check, digest, ROOT
from check_banked_modules import expected_profiles


class Session:
    def __init__(self, report, save):
        self.report, self.save = report, save

    def exercise(self, x):
        ansi = self.report['recovery']['variant'] == 'ansi'
        row = test.commands.ROW if ansi else bytes
        prompt = row(b'B31> _ ')+row(b'B31> ') if ansi else test.commands.prompt()
        x(b'', test.recovery.HINT)
        check(x(b'\r', prompt).count(row(b'B31> B0:INFO')) == 1, 'startup count')

        def line(command, expected):
            reply = x(command+b'\r', prompt)
            check(row(expected) in reply, (command, reply[-200:]))

        split = self.report['split']
        line(b'STAT MEM', f'MMU split {split:04X}h   TPA 63488 bytes (62 KiB)'.encode())
        if self.save:
            line(b'NDR WORK C7:', b'Named directories updated')
            line(b'PATH WORK: B0:', b'PATH: C7:[WORK] | B0:')
            line(b'CROSS', b'C7 program saved B31 data')
        line(b'BIG', test.commands.BIG)
        line(b'XL', b'FILE WILL NOT FIT')
        line(b'BIG', test.commands.BIG)
        x(b'exit\r', b'System halted', b'System halted')


def boot(work, args, report, save=False):
    _, trace, _, _ = test.console.run_console(work, args, report['split'], 'two',
                                              scenario=Session(report, save))
    return trace


def interrupt(source, target, stop):
    # Terminate a separate process after an actual copy, before publication.
    copy = shutil.copyfile

    def interrupted(src, dst):
        copy(src, dst)
        if src.name == stop:
            os._exit(79)

    shutil.copyfile = interrupted
    sets.install(source, sets.inventory(source), target)
    raise RuntimeError('interruption point not reached')


def refuse(source, expected, target):
    try:
        sets.install(source, expected, target)
    except (ValueError, FileExistsError):
        return
    raise ValueError('accepted incomplete, mixed or occupied set')


def check_startup(original, after):
    slot = after.index(b'\xe5$$$     SUB')
    path = b'B0:PATH B0: E0: F0: G0:'
    job = (path+b'\r\nB0:INFO\r\n').ljust(128,b'\x1a')
    if job in original:
        # SUBMIT queues commands in reverse order and leaves the tail of
        # the source DMA record past the NUL and dollar terminators.
        payload = b''.join(bytes([len(line)])+line+b'\x00$'+job[len(line)+3:]
                           for line in (b'B0:INFO',path))
    else:
        payload = b'\x07B0:INFO\x00$'+b'\x1a'*118
    record = after.index(payload)
    end = record+len(payload)
    entry = after[slot:slot+32]
    check(slot % 32 == record % 128 == 0 and entry[12:16] == bytes([0, 0, 0, 1])
          and entry[16] and entry[17:] == bytes(15), 'startup queue')
    check(original[slot:slot+32] == b'\xe5'*32 and original[record:end] == b'\xe5'*len(payload),
          'startup reused a nonblank record')
    expected = bytearray(original)
    expected[slot:slot+32] = entry
    expected[record:end] = payload
    check(after == expected, 'unexpected startup writes')


def trial(work, args, key):
    source = args.images/key
    report = json.loads((source/'map.json').read_text())
    fresh = sets.inventory(source)
    check(fresh == sets.inventory(args.repeat/key), key+' rebuild')
    check(fresh['drivea.dsk'] == report['boot_sha256']
          and fresh['driveb.dsk'] == report['data_sha256'], key+' source')
    live = work/'disks'
    sets.install(source, fresh, live)
    clean = boot(work, args, report)
    # STARTUP creates and retires $$$.SUB. Account for its directory
    # entry and released record before taking a working-set snapshot.
    disk = live/'driveb.dsk'
    original = (source/'driveb.dsk').read_bytes()
    after = disk.read_bytes()
    check_startup(original, after)
    sets.verify(live, {**fresh, 'driveb.dsk': digest(after)})
    test.seed(work, args, report)
    check(boot(work, args, report) == clean, 'seeded startup changed')
    before = sets.inventory(live)
    raw = disk.read_bytes()
    old, new = b'B'*128+b'X'*128, b'B'*128+b'Z'*128
    check(raw.count(old) == 1, 'missing local data')
    saved = boot(work, args, report, True)
    check(disk.read_bytes() == raw.replace(old, new), 'unexpected guest write')
    checkpoint = sets.inventory(live)
    check([n for n in checkpoint if checkpoint[n] != before[n]] == ['driveb.dsk'], 'other writes')
    backup = work/'backup'
    sets.install(live, checkpoint, backup)
    refuse(source, fresh, live)
    # A different monitor build represents a distinct incoming boot image.
    console, suffix = key.split('/', 1)
    other = args.images/('basic' if console == 'ansi' else 'ansi')/suffix
    incoming = sets.inventory(other)
    check(incoming['drivea.dsk'] != fresh['drivea.dsk'], 'indistinguishable update')
    for stop in ('map.json', 'drivea.dsk', 'driveh.dsk', 'drivep.dsk'):
        folder = work/stop
        folder.mkdir()
        target = folder/'candidate'
        process = subprocess.run([sys.executable, '-B', __file__, '--interrupt', other, target, stop])
        pending, = folder.glob('.banked-*/pending')
        check(process.returncode == 79 and not target.exists(), 'partial publication')
        check(len(list(pending.iterdir())) == sets.NAMES.index(stop)+1, 'wrong stop')
        if stop != 'drivep.dsk':
            refuse(pending, incoming, target)
        else:
            sets.verify(pending, incoming)
        sets.verify(live, checkpoint)
        sets.verify(backup, checkpoint)
    mixed = work/'mixed'
    sets.install(backup, checkpoint, mixed)
    shutil.copyfile(other/'drivea.dsk', mixed/'drivea.dsk')
    refuse(mixed, checkpoint, work/'invalid')
    check(not (work/'invalid').exists(), 'published mixed set')
    sets.install(other, incoming, work/'candidate')
    sets.verify(work/'candidate', incoming)
    live.rename(work/'retained')
    sets.install(backup, checkpoint, live)
    restored = boot(work, args, report)
    check(restored == clean, 'restored console changed')
    for path in (live, backup, work/'retained'):
        sets.verify(path, checkpoint)
    shutil.copyfile(ROOT/'sdk/banked/diskdefs', work/'diskdefs')
    subprocess.run(['cpmcp', '-T', 'raw', '-f', 'banked', disk, '31:LOCAL.DAT', 'readback'],
                   cwd=work, check=True)
    check((work/'readback').read_bytes() == new, 'restored file readback')
    sets.verify(source, fresh)
    return dict(files=fresh, clean=clean, saved=saved, restored=restored, saved_file=digest(new),
                backup=digest(json.dumps(checkpoint, sort_keys=True).encode()),
                interrupted_after=[1, 2, 9, 17], incoming_boot=incoming['drivea.dsk'])


if __name__ == '__main__':
    if sys.argv[1:2] == ['--interrupt']:
        interrupt(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4])
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('images', 'repeat', 'profile', 'simulator'):
        parser.add_argument('--'+key, type=Path, required=True)
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    args = parser.parse_args()
    for key, value in vars(args).items():
        setattr(args, key, value.resolve())
    results = {}
    for key in sorted(expected_profiles()):
        print(key, file=sys.stderr, flush=True)
        with tempfile.TemporaryDirectory() as tmp:
            results[key] = trial(Path(tmp), args, key)
    print(json.dumps(dict(profiles=results, simulator=digest(args.simulator.read_bytes())),
                     sort_keys=True, indent=2))
