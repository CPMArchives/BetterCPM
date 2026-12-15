#!/usr/bin/env python3
"""Exercise cold BCST dispatch and SUBMIT on the Banked cpmsim console."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import banked_console_submit as batch
import check_banked_console_sets as sets
import startup_record
from check_banked_calls import ROOT, assemble, check, digest
from check_banked_files import equates, RECORD

paths = sets.paths
named = paths.named
console = paths.console
DATA = ROOT/'docs/engineering/evidence/2.0-console-startup'
SYSTEM = 0x1800
SECTOR = console.fs.boot.DISKSIZE//RECORD-2
COMMAND = 'B0:SUBMIT STARTUP'
TITLE = 'BetterCP/M Banked 1.0   cpmsim cold startup'
HINT = 'Try SUBMIT RUN DEMO.TXT, SUBMIT STOP, PATH or EXIT.'
SCRIPT = b'B0:NDR /LOAD B0:WORK.NDR\r\nB0:PATH LAB: DEV: TOOLS:\r\n'


def link(work, args, linked):
    # Reassemble the private staged CCP. Leave the shared CCP source intact.
    check(linked[0]['LY_SYS'] == SYSTEM, 'startup flags moved')
    src = (work/'named.mac').read_text()
    src = named.change(src, 'STARTBUF        EQU     LY_LOAD', 'STARTBUF        EQU     01C00H')
    src = named.change(src, '        LD      A,1                     ; only A0:$$$.SUB is an active stock stream',
                       '        LD      A,2                     ; B0 queue on raw-A trial')
    src = named.change(src, '        SET     0,A\n        LD      (STARTFLAG),A\n'
                       '        XOR     A\n        LD      (LY_PATH),A             ; true cold startup selects the default list',
                       (DATA/'cold.inc').read_text().rstrip())
    src = named.change(src, '        JP PW_BASE+18', (DATA/'read.inc').read_text().rstrip())
    # SUBMIT omits empty lines. BC=0 would make LDIR copy 64 KiB.
    src = named.change(src, '        CP      126                     ; stock SUBMIT',
                       '        OR      A\n        JR      Z,CS_ERROR\n'
                       '        CP      126                     ; stock SUBMIT')
    src = equates(BCSTDISK=console.fs.position(SECTOR), RAWREAD=console.commands.READER)+src
    code, _ = assemble(work, args.assembler, 'startup', src, console.commands.COMMAND)
    labels = console.symbols(work/'startup.lst')
    check(labels['CCP_STKTOP'] == console.commands.COMMAND+len(code) <= 0x4000, 'startup CCP placement')
    return linked[0], code, labels, *linked[3:]


def record(command=COMMAND, base=SYSTEM):
    return startup_record.build(command, system_base=base)


class Cold(paths.PathProfile):
    def __init__(self, work, args, layout, abi):
        super().__init__(work, args, layout, abi)
        self.cancel = console.symbols(work/'startup.lst')['CS_CANCEL']
        check('CCP_SUBACTIVE  EQU     004AH' in (work/'startup.mac').read_text(),
              'submitted command state moved')

    def kernel(self, src):
        src = super().kernel(src)
        failure = (DATA/'failure.inc').read_text()
        return equates(SUBACTIVE=0x4a, CMDFLAGS=SYSTEM+0x95)+named.change(
            src, '        CP 0F4H', failure+'        CP 0F4H')

    @staticmethod
    def bios():
        # Keep the saved Ctrl-C for CCP_SUPPR. Early BDOS console output
        # otherwise enters warm boot while the cold CCP is still unbound.
        return named.change(paths.PathProfile.bios(), 'BIOCONST:', f'''BIOCONST:
        LD A,({SYSTEM+0x95})
        AND 1
        RET Z''')

    def loader(self, src):
        src = super().loader(src)
        return named.change(src, 'LD A,1\n        LD (SYS+095H),A', 'XOR A\n        LD (SYS+095H),A')

    def console(self, src):
        src = named.change(super().console(src), named.TITLE, TITLE)
        src = named.change(src, '; The boot disk is a raw fixture without a saved BCST. Supply',
                           '; BCST controls the command only. Supply')
        # The private refusal path bypasses CCP_LREPORT. Mark it just
        # like a cooked BDOS abort. Consume the latch before PDSWARM
        # clears it, after all stack checks and on a fresh private stack.
        src = named.change(src, 'CANCEL: LD SP,07400H', '''CANCEL: LD SP,07400H
        LD HL,SYS+095H
        SET 2,(HL)''')
        src = named.change(src, '        CALL PDSWARM', f'''        LD A,(SYS+095H)
        BIT 2,A
        CALL NZ,{self.cancel}
        CALL PDSWARM''')
        return named.change(src, paths.HINT, HINT)

    def install(self, disk, sizes):
        super().install(disk, sizes)
        check(console.commands.COMMAND-sizes['provider'] == 0x1c00 and
              sizes['provider'] >= 2*RECORD, 'BCST workspace')
        check(not any(disk[SECTOR*RECORD:]), 'BCST overlaps boot payload')
        disk[SECTOR*RECORD:] = record()


def build_submit(tree, args):
    # Only the output FCB drive differs from the Standard program.
    raw = (args.workspace/'build/utilities/SUBMIT.COM').read_bytes()
    fcb = b'\x01$$$     SUB'
    check(digest(raw) == '7612a9ac607cef3a132e39e041c0139936cf636cfcb266794370d416f132de0c'
          and raw.count(fcb) == 1, 'review Standard SUBMIT output FCB')
    src = tree/'src/utilities/submit.mac'
    src.write_text(named.change(src.read_text(), "SU_OUTFCB:      DB      1,'$$$     '",
                                "SU_OUTFCB:      DB      2,'$$$     '"))
    env = os.environ.copy()
    env.pop('BETTERCPM_BUILD_CONTEXT', None)
    subprocess.run([sys.executable, '-B', 'tools/build_batch.py', '--assembler', str(args.assembler)],
                   cwd=tree, env=env, check=True, stdout=subprocess.DEVNULL, timeout=90)
    code = (tree/'build/utilities/SUBMIT.COM').read_bytes()
    check(code == raw.replace(fcb, b'\x02'+fcb[1:]), 'SUBMIT changed beyond queue drive')
    return code


def batch_clients(tree, args, programs):
    # Only transient errors signal cancellation. A successful command,
    # even if it prints a message, must leave the next record intact.
    notify = (DATA/'notify.inc').read_text()
    ndr = tree/'src/utilities/ndr.mac'
    src = ndr.read_text()
    for message, jump in (('ABSENT', 'NZ,'), ('EXISTS', 'Z,'), ('FULL', ''),
                          ('MISSING', 'NZ,'), ('XMSG', ''), ('USAGE', ''),
                          ('FILEEXISTS', ''), ('DISKERR', ''), ('INVALID', '')):
        site = f'        LD DE,NM_{message}\n        JP {jump}NM_PRINT'
        src = named.change(src, site, site.replace('NM_PRINT', 'NM_ABORT'))
    ndr.write_text(named.change(src, 'NM_PRINT:', 'NM_ABORT:\n'+notify+'NM_PRINT:'))
    path = tree/'src/utilities/path.mac'
    src = named.change(path.read_text(), '        LD      DE,EOL\nFINISH: CALL    PUTS',
                       '        LD      DE,EOL\n        JR      BP_DONE\nFINISH:\n'+
                       notify+'BP_DONE: CALL    PUTS')
    path.write_text(src)
    env = os.environ.copy()
    env.pop('BETTERCPM_BUILD_CONTEXT', None)
    for name in ('ndr', 'path'):
        subprocess.run([sys.executable, '-B', f'tools/build_{name}.py', '--assembler', str(args.assembler)],
                       cwd=tree, env=env, check=True, stdout=subprocess.DEVNULL, timeout=90)
        programs[name] = (tree/'build/utilities'/f'{name.upper()}.COM').read_bytes()


def prepare(work, args, abi):
    work.mkdir()
    layout, item, linked = named.setup(work, args)
    linked = link(work, args, linked)
    console.apps.standard(work, args)
    profile = Cold(work, args, layout, abi)
    boots = {s: console.build(work, args, layout, item, linked, s, profile=profile)
             for s in console.mem.SPLITS}
    sizes = boots[0x8000][1]
    check(sizes == boots[0xc000][1], 'split drift')
    stat = console.mem.build(work, args, layout, linked, sizes, {s: b[2] for s, b in boots.items()})
    limits, budget = named.stacks.placement(layout, linked, sizes, names=profile.floor-layout.sym['BOUND'])
    budget['packed_names'] = budget.pop('ndr_guard')
    class Diagnostic(Cold):
        def install(self, disk, sizes):
            super().install(disk, sizes)
            batch.inject(work, args, linked, disk, sizes)

    diag = Diagnostic(work, args, layout, abi)
    faults = {s: console.build(work, args, layout, item, linked, s, profile=diag)[0]
              for s in console.mem.SPLITS}
    return profile, layout, linked, boots, stat, limits, budget, faults


def media(work, args, split, extra, case):
    files = list(extra)
    if case in ('normal', 'batch', 'faults'):
        files.extend(batch.files(work, args, case))
    if case == 'suppress':
        files.append((18, b'$$$     SUB', 52, b'\x07B0:EXIT'.ljust(128, b'\0')))
    if case != 'noscript':
        files.append((12, b'STARTUP SUB', 49, SCRIPT.ljust(128, b'\x1a'), 31))
    if case != 'missing':
        data = sets.malformed()['user'] if case == 'invalid' else sets.WORK
        files.append((16, b'WORK    NDR', 51, data))
    return bytes(console.media(work, args, split, 'startup', additions=files))


def variant(disk, case):
    # Keep the tested code and change only the independent startup record.
    data = bytearray(disk)
    if case == 'corrupt':
        data[-1] ^= 1
    elif case in ('disabled', 'faults'):
        data[-256:] = record('')
    elif case == 'mismatch':
        data[-256:] = record(base=0x1900)
    elif case == 'alternate':
        data[-256:] = record('B0:HELLO DEMO.TXT')
    return bytes(data)


class Session:
    def __init__(self, case, split, abi, checkpoint):
        self.checkpoint = checkpoint
        self.case, self.split, self.abi = case, split, abi
        self.transcript = bytearray()

    def exercise(self, exchange):
        case = self.case
        success = case in ('normal', 'ordinary', 'batch')
        banner = TITLE+'\r\n'+HINT+'\r\n'
        message = banner
        if success or case in ('missing', 'invalid'):
            outcome = {'missing': sets.IOERR, 'invalid': sets.INVALID}.get(case, sets.LOADED)
            message += '\r\nB31> B0:NDR /LOAD B0:WORK.NDR\r\n'+outcome+'\r\n'
            if success:
                message += '\r\nB31> B0:PATH LAB: DEV: TOOLS:\r\n'+sets.LIST+'\r\n'
        elif case == 'noscript':
            message += "\r\nError On Line 001 No 'SUB' File Present"
        elif case == 'alternate':
            message += 'Hello DEMO.TXT\r\n'
        key = {'ordinary': b'x', 'suppress': b'\x03'}.get(case, b'')
        output = exchange(key, message.encode()+console.prompt())
        # Prequeued input leaves the emulator's host banner in the first read.
        self.transcript.extend(output[output.index(TITLE.encode()):])

        def line(cmd, reply):
            self.transcript.extend(exchange(cmd.encode()+b'\r', b' \r\n'+reply.encode()+console.prompt()))

        if case in ('batch', 'faults'):
            def send(keys, expected):
                self.transcript.extend(exchange(keys, expected))
            batch.exercise(send, case, sets.LIST, sets.IOERR, self.checkpoint)
            self.transcript.extend(exchange(b'exit\r', b'exit \r\n\r\nSystem halted', b'System halted'))
            return
        if success:
            line('path', sets.LIST+'\r\n')
            line('who', 'From B1, user 31\r\n')
            line('path /del lab:', 'PATH: B2:[DEV] | B0:[TOOLS]\r\n')
            line('ndr /del dev', sets.UPDATE+'\r\n')
        else:
            line('path', 'PATH: B0:\r\n')
            line('ndr', 'NDR: 0 of 32 names in use.\r\n')
            if case == 'suppress':
                line('ndr /load b0:work', sets.LOADED+'\r\n')
                line('path dev: tools:', 'PATH: B2:[DEV] | B0:[TOOLS]\r\n')
        line('big', '62 KiB COM passed\r\n')
        if success:
            line('path', 'PATH: B2: | B0:[TOOLS]\r\n')
            line('who', 'From B2, user 31\r\n')
        elif case == 'suppress':
            line('who', 'From B2, user 31\r\n')
        else:
            line('path', 'PATH: B0:\r\n')
            line('who', '\n?')
        if case == 'normal':
            mapping = named.change(named.expected_map(self.split, self.abi),
                                   '1E00-3FAD   8622', '1E00-3FBF   8640')
            line('stat mem', mapping)
        self.transcript.extend(exchange(b'exit\r', b'exit \r\n\r\nSystem halted', b'System halted'))


def run(work, args, split, abi, case, disk, before):
    a, b = [work/'disks'/name for name in ('drivea.dsk', 'driveb.dsk')]
    a.write_bytes(disk)
    b.write_bytes(before)
    inventory = console.copies.inventory(before, args.fmt)
    snapshots = []

    def checkpoint(command):
        image = b.read_bytes()
        check(console.copies.inventory(image, args.fmt) == inventory, 'queue leak after '+command)
        snapshots.append(dict(command=command, sha256=digest(image)))

    session = Session(case, split, abi, checkpoint)
    keys, _, _, _ = console.run_console(work, args, split, case, scenario=session)
    after = b.read_bytes()
    check(a.read_bytes() == disk, 'boot media changed')
    files, free = inventory
    if case == 'suppress':
        del files['0:$$$.SUB']
        free += 2
    check(console.copies.inventory(after, args.fmt) == (files, free), 'queue or allocation leak')
    if case in ('mismatch', 'disabled', 'corrupt', 'alternate', 'noscript'):
        check(before == after, 'unexpected writes on skipped batch')
    return dict(commands=len(keys), transcript_sha256=digest(session.transcript),
                before_sha256=digest(before), after_sha256=digest(after), free_kib=free,
                **({'disk_checks': snapshots} if snapshots else {}))


CASES = ('batch', 'faults', 'normal', 'suppress', 'ordinary', 'missing', 'invalid', 'noscript',
         'disabled', 'corrupt', 'mismatch', 'alternate')


def qualify(work, args, observer, programs, abi, baseline):
    profile, layout, linked, boots, stat, limits, budget, faults = prepare(work, args, abi)
    check(budget == baseline['budget'], 'common map drift')
    watched = argparse.Namespace(**vars(args))
    watched.simulator = observer
    cases, peaks, maps = {}, {}, {}
    for split, (boot, sizes, _) in boots.items():
        key = f'{split:04X}'
        extra = paths.Session(work, args, profile, layout, programs, 'named', split).extra
        extra.append((10, b'SUBMIT  COM', 45, paths.pad(programs['submit'])))
        for case in CASES:
            disk = variant(faults[split] if case == 'faults' else boot, case)
            before = media(work, args, split, extra, case)
            result = run(work, args, split, abi, case, disk, before)
            replay = run(work, watched, split, abi, case, disk, before)
            check(result == replay, 'observer changed '+case)
            trace = (work/'stack.trace').read_bytes()
            (work/'stack.trace').unlink()
            observed, _ = named.stacks.measure(trace.decode('ascii'), limits, layout.sym['GATE'])
            depths = {name: p['bytes'] for name, p in observed.items()}
            for name, value in depths.items():
                peaks[name] = max(peaks.get(name, 0), value)
            result.update(depths=depths, trace_sha256=digest(trace))
            if case == 'normal' and args.export:
                out = args.export/f'abi{abi}'/key
                out.mkdir(parents=True)
                (out/'drivea.dsk').write_bytes(disk)
                (out/'driveb.dsk').write_bytes(before)
            # STAT MEM includes the split and ABI. All other transcript
            # hashes, allocations and stack traces must agree across splits.
            if case == 'normal':
                maps[key] = result.pop('transcript_sha256')
            check(cases.setdefault(case, result) == result, 'MMU split drift '+case)
    cases['normal']['transcript_sha256'] = maps
    if args.export:
        folder = args.export/f'abi{abi}'
        console.launcher(argparse.Namespace(export=folder, simulator=args.simulator))
        script = folder/'Run-Banked-Startup.command'
        script.write_text(named.change((sets.DATA/'launcher.py').read_text(), "'@SIMULATOR@'",
                                       repr(str(args.simulator))))
        script.chmod(0o755)
    return dict(budget=budget, peak_bytes=peaks, sizes=sizes, stat=stat,
                boot_sha256={f'{k:04X}': digest(v[0]) for k, v in boots.items()},
                fault_sha256={f'{k:04X}': digest(variant(v, 'faults')) for k, v in faults.items()},
                ccp_sha256=digest(linked[1]), cases=cases)


def main():
    args = named.arguments(__doc__)
    tools, manager, clients, previous = [json.loads((data/'results.json').read_text())
                                         for data in (console.DATA, named.DATA, paths.DATA, sets.DATA)]
    for receipt in (tools, manager, clients, previous):
        for name, expected in receipt['sources'].items():
            check(digest((ROOT/name).read_bytes()) == expected, 'stale evidence for '+name)
    for tool in ('simulator', 'assembler'):
        check(digest(getattr(args, tool).read_bytes()) == tools[tool+'_sha256'], 'wrong '+tool)
    check(digest(sets.WORK) == previous['work_sha256'], 'saved directory set drift')
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        observer, provenance = named.stacks.instrument(work, args.source.resolve())
        programs = paths.build_programs(work, args, manager)
        check({k: digest(v) for k, v in programs.items()} == clients['programs'], 'utility drift')
        batch_clients(work/'clients', args, programs)
        programs['submit'] = build_submit(work/'clients', args)
        one, two = [qualify(work/str(abi), args, observer, programs, abi, previous[f'abi{abi}'])
                    for abi in (1, 2)]
    check(one['ccp_sha256'] == two['ccp_sha256'], 'different CCPs')
    for case in CASES:
        if case != 'normal':
            check(one['cases'][case]['transcript_sha256'] == two['cases'][case]['transcript_sha256'],
                  'ABI mismatch '+case)
    sources = [Path(__file__).resolve(), *batch.SOURCES, DATA/'cold.inc', DATA/'read.inc', DATA/'failure.inc',
               DATA/'notify.inc', ROOT/'src/ccp/ccp.mac',
               ROOT/'src/utilities/submit.mac', ROOT/'tools/build_batch.py', Path(startup_record.__file__).resolve(),
               sets.DATA/'results.json']
    print(json.dumps(dict(scope='BCST and B0 SUBMIT queue, polling boots plus SP replays',
                          sources={str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in sources},
                          observer=provenance, batch_clients={n: digest(programs[n]) for n in ('ndr', 'path')},
                          submit_sha256=digest(programs['submit']), bcst_sha256=digest(record()),
                          abi1=one, abi2=two), indent=2))


if __name__ == '__main__':
    main()
