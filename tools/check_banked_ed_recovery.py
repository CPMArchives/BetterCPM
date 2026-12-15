#!/usr/bin/env python3
"""Test ED save failure and cold recovery on disposable Banked cpmsim media."""
import argparse
import json
from pathlib import Path
import struct
import subprocess
import tempfile

import check_banked_console_ed as ed
import recover_banked_ed as rescue
from check_banked_calls import ROOT, assemble, check, digest
from check_banked_files import equates, RECORD

console, xsub, named = ed.console, ed.xsub, ed.named
DATA = ROOT/'docs/engineering/evidence/2.0-console-ed-recovery'
CASES = {'close': (16, 'UB_CLOSE', '$$$', 1),
         'twice': (16, 'UB_CLOSE', '$$$', 2),
         'backup': (23, 'UB_RENAME', 'TXT', 1),
         'publish': (23, 'UB_RENAME', '$$$', 1)}
TEXT = b''.join(f'Original line {n:03d}\r\n'.encode() for n in range(130))
SAVED = ed.records(b'New text\r\n'+TEXT)


class Diagnostic(xsub.Input):
    def __init__(self, work, args, layout, abi, case, user):
        super().__init__(work, args, layout, abi)
        ub = console.symbols(work/'unified.lst')
        fcb = console.symbols(work/'files.lst')['FCB']
        number, target, ext, failures = CASES[case]
        self.offset = ub['UB_TABLE']+2*number-RECORD
        self.real = ub[target]
        source = named.change((DATA/'fault.mac').read_text(), '@EXT@', ext)
        params = equates(FCB=fcb, UB_USERNO=ub['UB_USERNO'], AREA=user, FAILURES=failures,
                         UB_BAD=ub['UB_BAD'], REALCALL=self.real)
        self.hook, labels = assemble(work, args.assembler, 'edfault', params+source, 0x48a0)
        self.address = labels['HOOK']

    def install(self, disk, sizes):
        super().install(disk, sizes)
        check(0x4600+sizes['files'] <= self.address, 'hook overlaps adapter')
        console.commands.put(disk, self.address, self.hook, 0x4900)
        check(struct.unpack_from('<H', disk, self.offset)[0] == self.real, 'BDOS vector drift')
        struct.pack_into('<H', disk, self.offset, self.address)


def media(work, args, base):
    files, free = ed.inventory(base, args.fmt)
    drive = work/'disks/driveb.dsk'
    drive.write_bytes(base)
    added = {'0:COPY.COM': (console.copies.program(work), 0), '31:CASE.TXT': (ed.records(TEXT), 0)}
    check(not files.keys() & added.keys(), 'occupied recovery name')
    for name, (raw, _) in added.items():
        (work/'seed').write_bytes(raw)
        subprocess.run(['cpmcp', '-T', 'raw', '-f', 'banked', 'disks/driveb.dsk', 'seed', name],
                       cwd=work, check=True, timeout=15)
    image = drive.read_bytes()
    check(ed.inventory(image, args.fmt) == ({**files, **added}, free-ed.allocation(added)), 'seed drift')
    return image


def prepare(work, args, abi):
    work.mkdir()
    layout, item, linked = named.setup(work, args)
    linked = ed.cold.link(work, args, linked)
    console.apps.standard(work, args)
    profile = xsub.Input(work, args, layout, abi)
    stock = {s: console.build(work, args, layout, item, linked, s, profile=profile)
             for s in console.mem.SPLITS}
    sizes = stock[0x8000][1]
    console.mem.build(work, args, layout, linked, sizes, {s: b[2] for s, b in stock.items()})
    limits, budget = named.stacks.placement(layout, linked, sizes, names=profile.floor-layout.sym['BOUND'])
    budget['packed_names'] = budget.pop('ndr_guard')
    (work/'diskdefs').write_text(console.fs.diskdefs(args.fmt).replace('os 2.2', 'os p2dos'))
    return profile, layout, item, linked, stock, limits, budget


class Session:
    def __init__(self, case, area, recovery):
        self.case, self.area, self.recovery = case, area, recovery

    def exercise(self, exchange):
        prompt = console.prompt()
        prefix = '\r\nB31> '
        path = ed.cold.sets.LIST
        boot = (xsub.TITLE+'\r\n'+xsub.HINT+'\r\n'+prefix+'B0:NDR /LOAD B0:WORK.NDR\r\n'+
                ed.cold.sets.LOADED+'\r\n'+prefix+'B0:PATH LAB: DEV: TOOLS:\r\n'+path+'\r\n')
        exchange(b'', boot.encode()+prompt)

        def command(cmd, reply):
            exchange(cmd.encode()+b'\r', (cmd+' \r\n'+reply).encode()+prompt)

        if self.recovery:
            source = 'case.$$$' if self.area == 31 else 'b2:case.$$$'
            command('copy '+source+' saved.txt /v',
                    f'\r\nB{self.area}:CASE.$$$ -> B31:SAVED.TXT [4K]\r\n')
            if self.case == 'publish':
                command('copy case.bak case.txt /v', '\r\nB31:CASE.BAK -> B31:CASE.TXT [4K]\r\n')
        else:
            cmd = b'ed case.txt' if self.area == 31 else b'ed case.txt b2:'
            exchange(cmd+b'\r', cmd+b' \r\n     : *')
            exchange(b'iNew text\r', b'iNew text\r\n     : *')
            marker = {'close': b'!+', 'twice': b'!!'}.get(self.case, b'!')
            message = (b'DISK OR DIRECTORY FULL' if self.case in ('close', 'twice') else
                       b'Rename failed. Edited text retained in work file.')
            exchange(b'e\r', b'e\r\n'+marker+message+b'\r\n'+prompt)
        command('path', path+'\r\n')
        command('big', '62 KiB COM passed\r\n')
        command('who', 'From B1, user 31\r\n')
        exchange(b'exit\r', b'exit \r\n\r\nSystem halted', b'System halted')


def boot_once(work, args, watched, split, session, boot, before, limits, gate):
    a, b = (work/'disks'/name for name in ('drivea.dsk', 'driveb.dsk'))

    def run(options):
        a.write_bytes(boot)
        b.write_bytes(before)
        _, transcript, _, _ = console.run_console(work, options, split, session.case, scenario=session)
        check(a.read_bytes() == boot, 'boot disk modified')
        return b.read_bytes(), transcript

    after, transcript = run(args)
    check(run(watched) == (after, transcript), 'observer drift '+session.case)
    trace = (work/'stack.trace').read_bytes()
    (work/'stack.trace').unlink()
    observed, _ = named.stacks.measure(trace.decode('ascii'), limits, gate)
    return after, dict(transcript_sha256=transcript, after_sha256=digest(after), trace_sha256=digest(trace),
                       depths={name: p['bytes'] for name, p in observed.items()})


def filesystem(work, name, unclosed=False):
    result = subprocess.run(['fsck.cpm', '-n', '-f', 'banked', name], cwd=work, timeout=15,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if unclosed:
        check(result.returncode == 2 and result.stdout.count(b'Error:') == 1 and
              b'Bad record count' in result.stdout and b'CASE    .$$$' in result.stdout,
              'expected an unclosed work file')
    else:
        check(result.returncode == 0, result.stdout.decode(errors='replace'))


def verify(work, args, watched, split, case, area, stock, diagnostic, before, limits, gate):
    files, free = ed.inventory(before, args.fmt)
    if case == 'publish':
        files['31:CASE.BAK'] = files.pop('31:CASE.TXT')
    work_name = f'{area}:CASE.$$$'
    files[work_name] = (SAVED, 0)
    free -= 4
    failed, failure = boot_once(work, args, watched, split, Session(case, area, False),
                                diagnostic, before, limits, gate)
    filesystem(work, 'disks/driveb.dsk', case == 'twice')
    if case == 'twice':
        source = work/'disks/driveb.dsk'
        with tempfile.TemporaryDirectory(dir=work) as folder:
            dest = Path(folder)/'candidate.dsk'
            count = rescue.recover(source, work_name, dest)
            check(source.read_bytes() == failed, 'source disk changed during recovery')
            filesystem(work, dest)
            recovered = dest.read_bytes()
            changes = [(i, a, b) for i, (a, b) in enumerate(zip(failed, recovered)) if a != b]
            check(count == len(SAVED)//RECORD and len(changes) == 1 and changes[0][1:] == (0, count),
                  'unexpected recovery edit')
            failure.update(candidate_sha256=digest(recovered), rc_offset=changes[0][0], records=count)
    else:
        recovered = failed
    check(ed.inventory(recovered, args.fmt) == (files, free), 'work or original drift '+case)
    # Start a new process on the unchanged ED trial boot. No saved RAM
    # or diagnostic hook can help COPY find the recovered records.
    after, recovery = boot_once(work, args, watched, split, Session(case, area, True),
                                stock, recovered, limits, gate)
    files['31:SAVED.TXT'] = (SAVED, 0)
    free -= 4
    if case == 'publish':
        files['31:CASE.TXT'] = files['31:CASE.BAK']
        free -= 4
    check(ed.inventory(after, args.fmt) == (files, free), 'COPY recovery drift '+case)
    filesystem(work, 'disks/driveb.dsk')
    return dict(failure=failure, recovery=recovery)


def qualify(work, args, observer, programs, abi, baseline):
    profile, layout, item, linked, boots, limits, budget = prepare(work, args, abi)
    check(budget == baseline['budget'], 'common memory drift')
    watched = argparse.Namespace(**vars(args))
    watched.simulator = observer
    cases, pins = {}, {}
    for split, (stock, sizes, _) in boots.items():
        key = f'{split:04X}'
        check(digest(stock) == baseline['boot_sha256'][key], 'stock boot drift')
        base = xsub.media(work, args, profile, layout, programs, split, 'normal')
        demo = ed.media(work, args, base, programs['ed'], 'script')
        check(digest(demo) == baseline['cases']['script']['before_sha256'], 'ED disk drift')
        before = media(work, args, demo)
        pins[key] = {}
        for area in (31, 2):
            for case in CASES:
                name = f'B{area}-{case}'
                target_user = 31 if case == 'backup' else area
                diag = Diagnostic(work, args, layout, abi, case, target_user)
                boot, measured, _ = console.build(work, args, layout, item, linked, split, profile=diag)
                check(sizes == measured, 'diagnostic changed component sizes')
                pins[key][name] = digest(boot)
                result = verify(work, args, watched, split, case, area, stock, boot, before,
                                limits, layout.sym['GATE'])
                check(cases.setdefault(name, result) == result, 'split drift '+name)
    return dict(budget=budget, diagnostic_sha256=pins, before_sha256=digest(before), cases=cases)


def main():
    args = named.arguments(__doc__)
    if args.export:
        raise ValueError('diagnostic boots are private')
    previous = DATA.parent/'2.0-console-ed/results.json'
    baseline = json.loads(previous.read_text())
    for directory in (console.DATA, named.DATA, xsub.paths.DATA, ed.cold.sets.DATA,
                      ed.cold.DATA, xsub.DATA, previous.parent):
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
        programs['ed'] = ed.editor(work/'standard', args)
        one, two = [qualify(work/str(abi), args, observer, programs, abi, baseline[f'abi{abi}'])
                    for abi in (1, 2)]
    for case in one['cases']:
        for stage in ('failure', 'recovery'):
            a, b = (item['cases'][case][stage] for item in (one, two))
            check(a['transcript_sha256'] == b['transcript_sha256'] and a['depths'] == b['depths'],
                  'ABI drift '+case)
    sources = [Path(__file__).resolve(), Path(rescue.__file__).resolve(), DATA/'fault.mac',
               previous, ROOT/'tools/banked_console_copy.py', ROOT/'src/bdos/unified.mac',
               ROOT/'tools/fdf_format.py', rescue.CATALOG]
    print(json.dumps(dict(scope='Banked ED save failures and recovery after cold restart',
                          sources={str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in sources},
                          observer=provenance, ed_sha256=digest(programs['ed']),
                          original_sha256=digest(ed.records(TEXT)), saved_sha256=digest(SAVED),
                          abi1=one, abi2=two), indent=2))


if __name__ == '__main__':
    main()
