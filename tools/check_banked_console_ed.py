#!/usr/bin/env python3
"""Run the unmodified ED editor on the checked Banked XSUB profile."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import check_banked_console_xsub as xsub
from check_banked_calls import ROOT, check, digest
from check_banked_files import RECORD

console, cold, named = xsub.console, xsub.cold, xsub.named
CASES = ('script', 'keyboard', 'mixed', 'cancel', 'large', 'users', 'full')
ORIGINAL = b'Original text\r\n'
LARGE = b''.join(f'Line {n:04d} '.encode()+b'z'*52+b'\r\n' for n in range(768))
ED_HASH = 'debd887ccf6c919ea8b0d1682bf58dd33b1a8022bf1638b417e12266cd94eff9'


def editor(tree, args):
    env = os.environ.copy()
    env.pop('BETTERCPM_BUILD_CONTEXT', None)
    subprocess.run([sys.executable, '-B', 'tools/build_ed.py', '--assembler', str(args.assembler)],
                   cwd=tree, env=env, stdout=subprocess.DEVNULL, check=True, timeout=90)
    code = (tree/'build/utilities/ED.COM').read_bytes()
    check(digest(code) == ED_HASH, 'review changed Standard ED.COM')
    return code


def records(data):
    return data.ljust((len(data)+RECORD-1)//RECORD*RECORD, b'\x1a')


def allocation(files):
    return sum(2*((len(data)+2047)//2048) for data, flags in files.values())


def inventory(image, fmt):
    # The general console decoder requires dense nonempty extents. Separate
    # true empty files (new ED backups and abandoned work) on a private copy.
    copy = bytearray(image)
    empty = {}
    for slot in range(fmt.drm+1):
        track, logical = divmod(fmt.reserved_records+slot//4, fmt.spt)
        pos = track*fmt.raw_track_bytes+fmt.raw_record_map()[logical]*RECORD+32*(slot%4)
        entry = copy[pos:pos+32]
        if entry[0] == 0xe5 or entry[15]:
            continue
        check(entry[0] < 32 and not any(entry[12:]), 'invalid empty ED extent')
        name = f'{entry[0]}:'+entry[1:9].decode().rstrip()+'.'+entry[9:12].decode().rstrip()
        check(name not in empty, 'duplicate empty file '+name)
        empty[name] = (b'', 0)
        copy[pos] = 0xe5
    files, free = console.copies.inventory(copy, fmt)
    check(not empty.keys() & files.keys(), 'empty file aliases a nonempty extent')
    files.update(empty)
    return files, free


def media(work, args, before, code, case):
    # A remains exactly the qualified XSUB boot. Add padded files to a
    # disposable B image with a 32-user disk definition.
    additions = {'0:ED.COM': xsub.paths.pad(code), '31:TEST.TXT': records(ORIGINAL),
                 '31:EDIT.SUB': records(b'XSUB\r\nED NOTE.TXT\r\nIHELLO FROM XSUB^L^Z\r\nE\r\nWHO\r\n'),
                 '31:MIXED.SUB': records(b'XSUB\r\nED MIXED.TXT\r\nIHELLO^L^Z\r\n')}
    if case == 'cancel':
        additions['31:ABORT.SUB'] = records(b'XSUB\r\nED TEST.TXT\r\nI\r\nB0:EXIT\r\n')
    if case == 'large':
        additions['31:LARGE.TXT'] = LARGE
        additions['31:STRETCH.SUB'] = records(b'XSUB\r\nED LARGE.TXT\r\n#A\r\nIHEAD^L^Z\r\nE\r\nWHO\r\n')
    files, free = inventory(before, args.fmt)
    if case == 'full':
        # Leave one allocation block for cold SUBMIT, then ED's work file.
        additions['31:LARGE.TXT'] = LARGE
        used = allocation({name: (data, 0) for name, data in additions.items()})
        check(free > used+2, 'insufficient space for full disk case')
        additions['31:PAD.BIN'] = b'Q'*((free-used-2)*1024)
    drive = work/'disks/driveb.dsk'
    drive.write_bytes(before)
    check(not files.keys() & additions.keys(), 'occupied sample filename')
    for name, data in additions.items():
        (work/'seed').write_bytes(data)
        subprocess.run(['cpmcp', '-T', 'raw', '-f', 'banked', 'disks/driveb.dsk', 'seed', name],
                       cwd=work, check=True, timeout=15)
    expected = {name: (raw, 0) for name, raw in additions.items()}
    image = drive.read_bytes()
    check(inventory(image, args.fmt) == ({**files, **expected}, free-allocation(expected)), 'ED media drift')
    return image


class Session:
    def __init__(self, case, drive, fmt):
        self.case, self.drive, self.fmt = case, drive, fmt
        self.files, self.free = inventory(drive.read_bytes(), fmt)
        self.capacity = self.free+allocation(self.files)
        self.checks = []

    def checkpoint(self, action, pending=False):
        data = self.drive.read_bytes()
        files, free = inventory(data, self.fmt)
        if pending:
            queue, flags = files.pop('0:$$$.SUB')
            check(flags == 0 and len(queue) == RECORD and queue[:8] == b'\x07B0:EXIT',
                  'missing abort sentinel')
        changed = [name for name in files.keys() | self.files.keys()
                   if files.get(name) != self.files.get(name)]
        check(not changed, f'{action} changed {sorted(changed)}')
        check(free == self.capacity-allocation(self.files)-2*pending, 'allocation leak at '+action)
        self.checks.append(dict(action=action, free_kib=free, sha256=digest(data)))

    def save(self, source, content, target=None):
        original = self.files.pop(source, (b'', 0))
        self.files[source[:-3]+'BAK'] = original
        self.files[target or source] = (records(content), 0)
        self.checkpoint('save '+(target or source))

    def exercise(self, exchange):
        prompt = console.prompt()
        prefix = '\r\nB31> '
        path = cold.sets.LIST
        boot = (xsub.TITLE+'\r\n'+xsub.HINT+'\r\n'+prefix+'B0:NDR /LOAD B0:WORK.NDR\r\n'+
                cold.sets.LOADED+'\r\n'+prefix+'B0:PATH LAB: DEV: TOOLS:\r\n'+path+'\r\n')
        exchange(b'', boot.encode()+prompt)

        def command(cmd, reply, done=False):
            exchange(cmd.encode()+b'\r', (cmd+' \r\n'+reply).encode()+(prompt if done else b''))

        def edit(cmd, reply, done=False):
            exchange(cmd.encode()+b'\r', (cmd+'\r\n'+reply).encode()+(prompt if done else b''))

        star = '     : *'
        first = '    1: *'
        enable = prefix+'XSUB\r\n'+prefix+'ED '
        new = 'NEW FILE\r\n'+star
        who = prefix+'WHO\r\nFrom B1, user 31\r\n'
        if self.case == 'script':
            command('submit edit', enable+'NOTE.TXT\r\n'+new+'IHELLO FROM XSUB\x0c\x1a\r\n\n'+
                    star+'E\r\n\n'+who, True)
            self.save('31:NOTE.TXT', b'HELLO FROM XSUB\r\n')
            command('ed note.txt', star)
            edit('#a', first)
            edit('b#t', '    1:  HELLO FROM XSUB\r\n'+first)
            edit('q', '\r\nQ-(Y/N)?')
            exchange(b'y', b'y\r\n'+prompt)
            # ED removes old backups when opening the next session.
            del self.files['31:NOTE.BAK']
            self.checkpoint('reopen and quit')
        elif self.case == 'keyboard':
            command('ed test.txt', star)
            edit('i', '    1:  ')
            edit('A new line', '    2:  ')
            exchange(b'\x1a', ('\r\n'+star).encode())
            edit('e', '', True)
            self.save('31:TEST.TXT', b'A new line\r\n'+ORIGINAL)
        elif self.case == 'mixed':
            command('submit mixed', enable+'MIXED.TXT\r\n'+new+'IHELLO\x0c\x1a\r\n\n'+star)
            edit('i', '    2:  ')
            edit('From keyboard', '    3:  ')
            exchange(b'\x1a', ('\r\n'+star).encode())
            edit('b#t', '    1:  HELLO\r\n    2:  From keyboard\r\n'+first)
            edit('e', '', True)
            self.save('31:MIXED.TXT', b'HELLO\r\nFrom keyboard\r\n')
        elif self.case == 'cancel':
            command('submit abort', enable+'TEST.TXT\r\n'+star+'I\r\n\n    1:  ')
            self.files['31:TEST.$$$'] = (b'', 0)
            self.checkpoint('insert with queued EXIT', pending=True)
            exchange(b'\x03', prompt)
            self.checkpoint('Ctrl-C')
            command('ed test.txt', star)
            edit('#a', first)
            edit('iPrefix', '    2: *')
            edit('q', '\r\nQ-(Y/N)?')
            exchange(b'n', b'n\r\n    2: *')
            edit('q', '\r\nQ-(Y/N)?')
            exchange(b'y', b'y\r\n'+prompt)
            del self.files['31:TEST.$$$']
            self.checkpoint('reject then confirm quit')
        elif self.case == 'large':
            command('submit stretch', enable+'LARGE.TXT\r\n'+star+'#A\r\n\n'+first+
                    'IHEAD\x0c\x1a\r\n\n    2: *E\r\n\n'+who, True)
            self.save('31:LARGE.TXT', b'HEAD\r\n'+LARGE)
        elif self.case == 'full':
            check(self.free == 2, 'expected one free block')
            command('ed large.txt', star)
            edit('iNEW', star)
            edit('e', 'DISK OR DIRECTORY FULL\r\n', True)
            self.files['31:LARGE.$$$'] = ((b'NEW\r\n'+LARGE)[:2048], 0)
            self.checkpoint('partial write on full disk')
        elif self.case == 'users':
            command('ed test.txt b2:', star)
            edit('iNEW', star)
            edit('e', '', True)
            self.save('31:TEST.TXT', b'NEW\r\n'+ORIGINAL, '2:TEST.TXT')
            command('ed test.txt b2:', 'FILE EXISTS, ERASE IT\r\n', True)
            self.checkpoint('destination collision')
        else:
            raise ValueError(self.case)
        command('path', path+'\r\n', True)
        command('big', '62 KiB COM passed\r\n', True)
        command('who', 'From B1, user 31\r\n', True)
        exchange(b'exit\r', b'exit \r\n\r\nSystem halted', b'System halted')
        self.checkpoint('exit')


def run(work, args, split, case, boot, before):
    a, b = (work/'disks'/name for name in ('drivea.dsk', 'driveb.dsk'))
    a.write_bytes(boot)
    b.write_bytes(before)
    session = Session(case, b, args.fmt)
    keys, transcript, _, _ = console.run_console(work, args, split, case, scenario=session)
    check(a.read_bytes() == boot, 'boot disk modified')
    subprocess.run(['fsck.cpm', '-n', '-f', 'banked', 'disks/driveb.dsk'], cwd=work,
                   stdout=subprocess.DEVNULL, check=True, timeout=15)
    return dict(keys=keys, transcript_sha256=transcript, before_sha256=digest(before),
                checkpoints=session.checks)


def export(folder, simulator):
    console.launcher(argparse.Namespace(export=folder, simulator=simulator))
    script = folder/'Run-Banked-ED.command'
    source = (cold.sets.DATA/'launcher.py').read_text()
    source = named.change(source, "'@SIMULATOR@'", repr(str(simulator)))
    source = named.change(source, '        return subprocess.call(',
                          "        print('At B31 try SUBMIT EDIT or SUBMIT MIXED. In ED, E saves.')\n"
                          '        return subprocess.call(')
    script.write_text(source)
    script.chmod(0o755)


def qualify(work, args, observer, programs, abi, baseline):
    profile, layout, _, boots, _, limits, budget, _ = xsub.prepare(work, args, abi)
    check(budget == baseline['budget'] and digest(profile.code) == baseline['input_sha256'],
          'XSUB memory or service drift')
    (work/'diskdefs').write_text(console.fs.diskdefs(args.fmt).replace('os 2.2', 'os p2dos'))
    watched = argparse.Namespace(**vars(args))
    watched.simulator = observer
    cases, peaks = {}, {}
    stack = int.from_bytes(programs['ed'][1:3], 'little')
    check(programs['ed'][0] == 0x31 and stack == 256+len(programs['ed']), 'review ED stack')
    for split, (boot, _, _) in boots.items():
        key = f'{split:04X}'
        check(digest(boot) == baseline['boot_sha256'][key], 'boot drift '+key)
        base = xsub.media(work, args, profile, layout, programs, split, 'normal')
        check(digest(base) == baseline['cases']['normal']['before_sha256'], 'XSUB media drift')
        for case in CASES:
            before = media(work, args, base, programs['ed'], case)
            result = run(work, args, split, case, boot, before)
            replay = run(work, watched, split, case, boot, before)
            check(replay == result, 'stack observer changed '+case)
            trace = (work/'stack.trace').read_bytes()
            (work/'stack.trace').unlink()
            observed, transient = named.stacks.measure(trace.decode('ascii'), limits, layout.sym['GATE'])
            depths = {name: p['bytes'] for name, p in observed.items()}
            # ED's LD SP at 0100h selects its own final 128 bytes. SUBMIT
            # has a separate low stack. No other program uses this range.
            editor_sp = [sp for sp in transient if sp >= 0x2000]
            check(stack in editor_sp and stack-128 <= min(editor_sp) <= max(editor_sp) == stack,
                  'ED stack range '+case)
            check(min(editor_sp) < stack, 'missing ED stack use')
            depths['editor'] = stack-min(editor_sp)
            for name, value in depths.items():
                peaks[name] = max(peaks.get(name, 0), value)
            result.update(depths=depths, trace_sha256=digest(trace))
            check(cases.setdefault(case, result) == result, 'split drift '+case)
            if case == 'script' and args.export:
                out = args.export/f'abi{abi}'/key
                out.mkdir(parents=True)
                (out/'drivea.dsk').write_bytes(boot)
                (out/'driveb.dsk').write_bytes(before)
    if args.export:
        export(args.export/f'abi{abi}', args.simulator)
    return dict(budget=budget, peak_bytes=peaks, boot_sha256=baseline['boot_sha256'], cases=cases)


def main():
    args = named.arguments(__doc__)
    previous = xsub.DATA/'results.json'
    baseline = json.loads(previous.read_text())
    for directory in (console.DATA, named.DATA, xsub.paths.DATA, cold.sets.DATA, cold.DATA, xsub.DATA):
        receipt = json.loads((directory/'results.json').read_text())
        for name, expected in receipt['sources'].items():
            check(digest((ROOT/name).read_bytes()) == expected, 'stale evidence for '+name)
        if directory == console.DATA:
            for tool in ('simulator', 'assembler'):
                check(digest(getattr(args, tool).read_bytes()) == receipt[tool+'_sha256'], 'wrong '+tool)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        observer, provenance = named.stacks.instrument(work, args.source.resolve())
        programs = xsub.clients(work, args)
        programs['ed'] = editor(work/'standard', args)
        check(programs['ed'] == editor(work/'clients', args), 'ED differs between staged trees')
        one, two = [qualify(work/str(abi), args, observer, programs, abi, baseline[f'abi{abi}'])
                    for abi in (1, 2)]
    for case in CASES:
        for field in ('keys', 'transcript_sha256', 'depths'):
            check(one['cases'][case][field] == two['cases'][case][field], 'ABI drift '+case+' '+field)
    sources = [Path(__file__).resolve(), previous, ROOT/'tools/build_ed.py', ROOT/'src/utilities/ed.mac',
               *sorted((ROOT/'src/utilities/common').glob('ed-*.inc'))]
    print(json.dumps(dict(scope='ED on the polling Banked XSUB boot with stack replays',
                          sources={str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in sources},
                          observer=provenance, ed_sha256=ED_HASH, ed_bytes=len(programs['ed']),
                          abi1=one, abi2=two), indent=2))


if __name__ == '__main__':
    main()
