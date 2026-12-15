#!/usr/bin/env python3
"""Compare Banked random record I/O against Standard on disposable cpmsim disks."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

import check_banked_console_ed as ed
from check_banked_calls import ROOT, assemble, check, digest
from check_banked_files import RECORD, equates, replace

xsub, console, named = ed.xsub, ed.console, ed.named
DATA = ROOT/'docs/engineering/evidence/2.0-console-random'
BASE = 0x4600
TITLE = 'BetterCP/M Banked 1.0   cpmsim random I/O'
HINT = 'Try RANDOM, BIG, STAT MEM or EXIT.'


def adapter(source):
    # Extend only the interactive link. Keep the older, separately sealed
    # sequential boot profiles reproducible from their original source.
    source = named.change(source, '        CP 35\n        JR Z,FETCH', '''        CP 33
        JR C,SHORT
        CP 37
        JR C,FETCH
        CP 40
        JP NZ,INVALID
        JR FETCH
SHORT:''')
    source = replace(source, '        LD A,(WINDOW)\n        IF INTERACTIVE EQ 1',
                     '        LD HL,DMAREC\n        LD DE,WINDOW',
                     (DATA/'random.inc').read_text()+'PUTDMA:')
    source = named.change(source, 'FCBOUT: LD HL,FCB', 'FCBOUT: LD HL,(ACTIVE)')
    source = named.change(source, 'FCB:    DS 36,0', (DATA/'publish.inc').read_text()+'ACTIVE: DW 0')
    return named.change(source, 'DMAREC: DS 128,0', '''FCB:    DS 36,0
DMAREC: DS 128,0
        DS 35,0''')


class Random(xsub.Input):
    def __init__(self, work, args, layout, abi):
        super().__init__(work, args, layout, abi)
        self.work, self.args = work, args

    def console(self, src):
        return named.change(named.change(super().console(src), xsub.TITLE, TITLE), xsub.HINT, HINT)

    def install(self, disk, sizes):
        super().install(disk, sizes)
        src = (self.work/'files.mac').read_text()
        original = (self.work/'files.bin').read_bytes()
        old = console.symbols(self.work/'files.lst')
        code, labels = assemble(self.work, self.args.assembler, 'random-files', adapter(src), BASE)
        check(all(labels[k] == old[k] for k in ('FSBDOS', 'RESETDMA')), 'adapter entry drift')
        check(labels['DMAREC'] == labels['FCB']+36 and labels['DMAREC']+163 == BASE+len(code),
              'private DMA guards')
        pos = BASE-RECORD
        check(len(original) == sizes['files'] and disk[pos:pos+len(original)] == original,
              'unexpected file adapter')
        disk[pos:pos+len(original)] = bytes(len(original))
        console.commands.put(disk, BASE, code, 0x4900)
        sizes['files'] = len(code)
        # Only this staged link redirects the offset calculation in Publish.
        # Relink from source and verify both sides of the substituted span.
        ub = console.symbols(self.work/'unified.lst')
        source = (self.work/'unified.mac').read_text()
        begin, end = source.index('UB_PUBLISH:'), source.index('UB_MAKE:')
        body = named.change(source[begin:end], '        LD      E,C\n        LD      D,0',
                            f"        CALL    {labels['PUBSPAN']}")
        updated, table = assemble(self.work, self.args.assembler, 'random-bdos',
                                  source[:begin]+body+source[end:], 0x6000)
        old = (self.work/'unified.bin').read_bytes()[-len(updated):]
        start, stop = ub['UB_PUBLISH']-0x6000, ub['UB_MAKE']-0x6000
        pos = 0x6000-RECORD
        check(table['UB_MAKE'] == ub['UB_MAKE'] and old[:start] == updated[:start]
              and old[stop:] == updated[stop:] and old[start:stop] == disk[pos+start:pos+stop],
              'unexpected BDOS publication layout')
        disk[pos+start:pos+stop] = updated[start:stop]


def program(work, args, name, source, **options):
    text = equates(**options)+(DATA/source).read_text()
    code, _ = assemble(work, args.assembler, name, text, 256)
    return xsub.paths.pad(code)


def client(work, args, name, mode, backward):
    return program(work, args, name, 'random.mac', MODE=mode, BACKWARD=int(backward),
                   BLOCK=0xbfee if mode == 2 else 0x7fee, BUFFER=0x7fc0 if mode == 2 else 0xbfc0)


def comparison(work, args, backward):
    programs = [client(work, args, name, mode, backward)
                for mode, name in enumerate(('random', 'rwrite', 'rread'))]
    programs += [program(work, args, 'ralias', 'spans.mac', EDGE=0, BUFFER=0x8000),
                 program(work, args, 'redge', 'spans.mac', EDGE=1, BUFFER=0xf880)]
    names = ('RANDOM', 'RWRITE', 'RREAD', 'RALIAS', 'REDGE')
    additions = [(9+i, (name.ljust(8)+'COM').encode(), 9+2*i, programs[i])
                 for i, name in enumerate(names)]
    return console.media(work, args, 0x8000, 'random', additions=additions)


def expected(backward):
    data = bytearray(257*RECORD)
    values = {i: i for i in range(15, 256, 16)}
    values.update({2: 0xa5, 128: 0x6b, 129: 0x7c, 256: 0xd4})
    if backward:
        values[127] = 0x5a
    for i, value in values.items():
        data[i*RECORD:(i+1)*RECORD] = bytes([value])*RECORD
    return bytes(data)


class Trial:
    def __init__(self, drive, fmt, split, backward):
        self.drive, self.fmt, self.split, self.backward = drive, fmt, split, backward
        self.control_bug = backward and not split
        self.files, self.free = ed.inventory(drive.read_bytes(), fmt)
        self.output = {}
        self.states = {}
        self.samples = []

    def exercise(self, exchange):
        p = console.prompt(0)
        exchange(b'', (TITLE+'\r\n'+HINT+'\r\n').encode()+console.prompt() if self.split else
                 b'\r\nA0> \rA0> _ \rA0> ')
        exchange(b'B0:\r', b' \r\n'+p)

        def run(cmd, status):
            out = exchange(cmd.encode()+b'\r', p)
            check(out.endswith(status+b'\r\n'+p), f'{cmd} unexpected response {out[-180:]!r}')
            if cmd in ('rwrite', 'rread'):
                rows = out.split(b'\r\n')[1:-3]
                check(rows and all(len(row) == 76 for row in rows), 'invalid FCB trace')
                self.samples.extend(bytes.fromhex(row.decode()) for row in rows)
            self.output[cmd] = out
            self.states[cmd] = self.drive.read_bytes()

        before = self.drive.read_bytes()
        if self.split:
            run('redge', b'Spans passed')
            check(self.states['redge'] == before, 'gate probe modified B')
        run('rwrite', b'Random I/O passed')
        written = self.states['rwrite']
        if not self.control_bug:
            self.files['0:RNDTEST.DAT'] = (expected(self.backward), 0)
            check(ed.inventory(written, self.fmt) == (self.files, self.free-34), 'random data or map')
        run('rread', b'Random I/O failed' if self.control_bug else b'Random I/O passed')
        if self.control_bug:
            # Require the precise known failure at record 255, not any failure.
            sample = self.samples[-1]
            check(len(sample) == 38 and sample[:2] == bytes([1, 33]) and
                  sample[14] == sample[17] == 1 and sample[-4:] == bytes([127, 255, 0, 0]),
                  'review Standard grouped-extent regression')
        run('random', b'RNDTEST.DAT exists, skipped')
        check(self.states['random'] == self.states['rread'] == written, 'read or refusal changed B')
        if not self.backward:
            run('ralias', b'Spans passed')
            files, free = ed.inventory(self.states['ralias'], self.fmt)
            data, flags = files.pop('0:TEST.DAT')
            self.files.pop('0:TEST.DAT')
            check((files, free) == (self.files, self.free-34) and flags == 0 and
                  all(data[i:i+12] == b'\x02TEST    DAT' for i in (0, 128)), 'aliased output')
        exchange(b'exit\r', b'exit \r\n\r\nSystem halted', b'System halted')


class Demo:
    def __init__(self, drive, fmt, split, abi):
        self.drive, self.fmt, self.split, self.abi = drive, fmt, split, abi
        self.before = ed.inventory(drive.read_bytes(), fmt)

    def exercise(self, exchange):
        p = console.prompt()
        prefix = '\r\nB31> '
        path = ed.cold.sets.LIST
        boot = (TITLE+'\r\n'+HINT+'\r\n'+prefix+'B0:NDR /LOAD B0:WORK.NDR\r\n'+
                ed.cold.sets.LOADED+'\r\n'+prefix+'B0:PATH LAB: DEV: TOOLS:\r\n'+path+'\r\n')
        exchange(b'', boot.encode()+p)

        def line(cmd, reply):
            exchange(cmd.encode()+b'\r', (' \r\n'+reply).encode()+p)

        line('random', 'Random I/O passed\r\n')
        check(ed.inventory(self.drive.read_bytes(), self.fmt) == self.before, 'temporary file leak')
        line('big', '62 KiB COM passed\r\n')
        exchange(b'\x0b\x0b\r', b'\rB31> random_ \rB31> random\rB31> random \r\nRandom I/O passed\r\n'+p)
        line('path', path+'\r\n')
        line('who', 'From B1, user 31\r\n')
        line('stat mem', named.change(named.expected_map(self.split, self.abi),
                                      '1E00-3FAD   8622', '1E00-3FBF   8640'))
        line('dir *.txt', '\r\nB31:\r\nTEST     TXT  2K\r\n---- 1 FILE, 2K TOTAL, 118K FREE ----\r\n')
        exchange(b'exit\r', b'exit \r\n\r\nSystem halted', b'System halted')
        check(ed.inventory(self.drive.read_bytes(), self.fmt) == self.before, 'demo allocation drift')


def boot_trial(work, args, boot, before, split, case, abi=None):
    a, b = (work/'disks'/name for name in ('drivea.dsk', 'driveb.dsk'))
    a.write_bytes(boot)
    b.write_bytes(before)
    session = (Demo(b, args.fmt, split, abi) if case == 'demo' else
               Trial(b, args.fmt, split, case == 'backward'))
    keys, trace, _, _ = console.run_console(work, args, split, case, scenario=session)
    check(a.read_bytes() == boot, 'boot disk changed')
    if not getattr(session, 'control_bug', False):
        subprocess.run(['fsck.cpm', '-n', '-f', 'banked', 'disks/driveb.dsk'], cwd=work,
                       stdout=subprocess.DEVNULL, check=True, timeout=15)
    receipt = dict(boot_sha256=digest(boot), keys=keys, transcript_sha256=trace, before_sha256=digest(before),
                   after_sha256=digest(b.read_bytes()))
    if case != 'demo':
        receipt['written_sha256'] = digest(session.states['rwrite'])
        receipt['fcb_samples'] = len(session.samples)
        receipt['fcb_sha256'] = digest(b''.join(session.samples))
        check(len(session.samples) == (28 if session.control_bug else 50 if session.backward else 48),
              'unexpected FCB trace length')
    return session, receipt


def compare(trial, standard):
    if not trial.backward:
        for cmd in standard.output:
            check(trial.output[cmd] == standard.output[cmd] and
                  trial.states[cmd] == standard.states[cmd], 'Standard comparison '+cmd)
        return
    # The failed control and corrected disk must differ at precisely the
    # RC of the first physical directory entry. All allocation and payload
    # bytes, including those made inaccessible by the bug, must match.
    good, bad = trial.states['rwrite'], standard.states['rwrite']
    index = good.index(b'\0RNDTEST DAT\x01\0\0\x80')+15
    check(bad[index] == 1 and bad[:index]+b'\x80'+bad[index+1:] == good, 'unexpected EXM delta')


def demo_disk(work, args, profile, layout, programs, split):
    base = xsub.media(work, args, profile, layout, programs, split, 'normal')
    base = ed.media(work, args, base, programs['ed'], 'script')
    files, free = ed.inventory(base, args.fmt)
    code = client(work, args, 'random', 0, True)
    (work/'seed').write_bytes(code)
    subprocess.run(['cpmcp', '-T', 'raw', '-f', 'banked', 'disks/driveb.dsk', 'seed', '0:RANDOM.COM'],
                   cwd=work, check=True, timeout=15)
    files['0:RANDOM.COM'] = (code, 0)
    before = (work/'disks/driveb.dsk').read_bytes()
    check(ed.inventory(before, args.fmt) == (files, free-2), 'demo install')
    return before


def export(folder, simulator):
    console.launcher(argparse.Namespace(export=folder, simulator=simulator))
    script = folder/'Run-Banked-Random.command'
    source = (ed.cold.sets.DATA/'launcher.py').read_text()
    script.write_text(named.change(source, "'@SIMULATOR@'", repr(str(simulator))))
    script.chmod(0o755)


def qualify(work, args, observer, programs, abi, baseline, controls):
    work.mkdir()
    layout, item, linked = named.setup(work, args)
    linked = ed.cold.link(work, args, linked)
    stock = console.apps.standard(work, args)
    profile = Random(work, args, layout, abi)
    boots = {s: console.build(work, args, layout, item, linked, s, profile=profile)
             for s in console.mem.SPLITS}
    sizes = boots[0x8000][1]
    check(sizes == boots[0xc000][1], 'split drift')
    console.mem.build(work, args, layout, linked, sizes, {s: b[2] for s, b in boots.items()})
    limits, budget = named.stacks.placement(layout, linked, sizes, names=profile.floor-layout.sym['BOUND'])
    budget['packed_names'] = budget.pop('ndr_guard')
    check(budget == baseline['budget'], 'common budget drift')
    (work/'diskdefs').write_text(console.fs.diskdefs(args.fmt).replace('os 2.2', 'os p2dos'))
    watched = argparse.Namespace(**vars(args))
    watched.simulator = observer
    cases = {}
    for case in ('normal', 'backward', 'demo'):
        if case != 'demo':
            before = comparison(work, args, case == 'backward')
            if case not in controls:
                controls[case] = boot_trial(work, args, stock, before, 0, case)
            standard, proof = controls[case]
            check(proof['before_sha256'] == digest(before), 'different comparison media')
        for split, (image, _, _) in boots.items():
            key = f'{split:04X}'
            boot = image if case == 'demo' else ed.cold.variant(image, 'disabled')
            if case == 'demo':
                before = demo_disk(work, args, profile, layout, programs, split)
            trial, result = boot_trial(work, args, boot, before, split, case, abi)
            if case != 'demo':
                compare(trial, standard)
            _, replay = boot_trial(work, watched, boot, before, split, case, abi)
            check(result == replay, 'observer changed '+case)
            trace = (work/'stack.trace').read_bytes()
            (work/'stack.trace').unlink()
            observed, _ = named.stacks.measure(trace.decode('ascii'), limits, layout.sym['GATE'])
            result.update(trace_sha256=digest(trace),
                          depths={k: v['bytes'] for k, v in observed.items()})
            cases.setdefault(key, {})[case] = result
            if case == 'demo' and args.export:
                out = args.export/f'abi{abi}'/key
                out.mkdir(parents=True)
                (out/'drivea.dsk').write_bytes(boot)
                (out/'driveb.dsk').write_bytes(before)
    if args.export:
        export(args.export/f'abi{abi}', args.simulator)
    return dict(budget=budget, adapter_bytes=sizes['files'], cases=cases)


def main():
    args = named.arguments(__doc__)
    previous = DATA.parent/'2.0-console-ed'/'results.json'
    baseline = json.loads(previous.read_text())
    for directory in (console.DATA, named.DATA, xsub.paths.DATA, ed.cold.sets.DATA,
                      ed.cold.DATA, xsub.DATA, previous.parent):
        receipt = json.loads((directory/'results.json').read_text())
        for name, expected_hash in receipt['sources'].items():
            check(digest((ROOT/name).read_bytes()) == expected_hash, 'stale evidence for '+name)
        if directory == console.DATA:
            for tool in ('simulator', 'assembler'):
                check(digest(getattr(args, tool).read_bytes()) == receipt[tool+'_sha256'], 'wrong '+tool)
    controls = {}
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        observer, provenance = named.stacks.instrument(work, args.source.resolve())
        programs = xsub.clients(work, args)
        programs['ed'] = ed.editor(work/'standard', args)
        tests = {key: qualify(work/key, args, observer, programs, abi, baseline[key], controls)
                 for abi, key in enumerate(('abi1', 'abi2'), 1)}
    for case in ('normal', 'backward'):
        results = [pair[case] for test in tests.values() for pair in test['cases'].values()]
        for field in ('transcript_sha256', 'before_sha256', 'after_sha256', 'fcb_sha256', 'depths'):
            check(all(row[field] == results[0][field] for row in results), 'configuration drift '+field)
    sources = [Path(__file__).resolve(), previous, console.fs.BDOS, console.fs.DATA/'files.mac',
               *sorted(DATA.glob('*.mac')), *sorted(DATA.glob('*.inc'))]
    print(json.dumps(dict(scope='Polling Banked random records and Standard grouped-extent control',
                          sources={str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in sources},
                          observer=provenance, standard={k: v[1] for k, v in controls.items()},
                          **tests), indent=2))


if __name__ == '__main__':
    main()
