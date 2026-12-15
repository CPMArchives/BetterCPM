#!/usr/bin/env python3
"""Verify saved NDR sets across cold boots of the Banked PATH console."""
import argparse
import json
from pathlib import Path
import struct
import tempfile

import check_banked_console_path as paths
from check_banked_calls import ROOT, assemble, check, digest
from check_banked_files import equates, RECORD

named = paths.named
console = paths.console
DATA = ROOT/'docs/engineering/evidence/2.0-console-sets'
HEADER = b'BNDR\x01\x20\x08\x0a'+bytes(56)
WORK = HEADER+b'LAB     \x02\x01DEV     \x02\x02TOOLS   \x02\x00'+bytes(290)
FULL = HEADER+b''.join(f'AREA{i:02}  '.encode()+bytes([2, i]) for i in range(32))
UPDATE = 'Named directories updated (not saved).'
LOADED = 'Named-directory set loaded.'
IOERR = 'NDR disk operation failed.'
INVALID = 'Invalid or incomplete NDR set; live names unchanged.'
LIST = 'PATH: B1:[LAB] | B2:[DEV] | B0:[TOOLS]'
BARE = 'PATH: B1: | B2: | B0:'


def malformed():
    # A distinct candidate with corruption as late as the last byte.
    def patch(offset, data):
        return FULL[:offset]+data+FULL[offset+len(data):]
    return dict(short=FULL[:-128], long=FULL+bytes(128), magic=patch(0, b'X'),
                version=patch(4, b'\x02'), reserved=patch(63, b'\x01'),
                dupname=patch(374, FULL[64:72]), numeric=patch(374, b'B12     '),
                padding=patch(374, b'A B     '), lower=patch(374, b'a'),
                drive=patch(382, b'\x11'), user=patch(383, b'\x20'),
                dirty=patch(374, bytes(9)+b'\x01'))


class FaultProfile(paths.PathProfile):
    def __init__(self, work, args, layout, abi):
        super().__init__(work, args, layout, abi)
        self.ub = console.symbols(work/'unified.lst')
        params = equates(**{k: self.ub[k] for k in ('UB_CLOSE', 'UB_WRITE', 'UB_BAD')})
        code, self.labels = assemble(work, args.assembler, 'setfault',
                                     params+(DATA/'fault.mac').read_text(), 0x48a0)
        self.parts.append((0x48a0, code, 0x4900))

    def install(self, disk, sizes):
        check(0x4600+sizes['files'] <= 0x48a0, 'diagnostic overlap')
        super().install(disk, sizes)
        for number, label in ((16, 'CLOSE'), (21, 'WRITE')):
            offset = self.ub['UB_TABLE']+2*number-RECORD
            check(struct.unpack_from('<H', disk, offset)[0] == self.ub['UB_'+label], 'vector moved')
            struct.pack_into('<H', disk, offset, self.labels[label])


def media(work, args, split, extra, case):
    additions = list(extra)
    if case == 'invalid':
        for i, (name, data) in enumerate(dict(valid=FULL, **malformed()).items()):
            additions.append((18+i, name.upper().ljust(8).encode()+b'NDR', 128+i, data))
    if case == 'full':
        # Fill every remaining block and leave directory slots for Make.
        spans = [(2, 32), (3, 1), (13, 1), (27, 1), (45, 4), (63, 1), (128, 19), (129, 19)]
        for i, (block, count) in enumerate(spans):
            additions.append((18+2*i, f'FILL{i}   DAT'.encode(), block, bytes(2048*count)))
    return bytes(console.media(work, args, split, 'sets', additions=additions))


class Session(console.copies.DiskTrial):
    def __init__(self, work, fmt, case):
        self.case = case
        self.initial = {'save': (13, 156), 'reload': (14, 154), 'fault': (13, 156),
                        'full': (21, 0), 'invalid': (26, 130)}[case]
        self.free = self.initial[1]
        super().__init__(work/'disks/driveb.dsk', fmt)

    def exercise(self, exchange):
        prompt = console.prompt()

        def line(cmd, reply):
            exchange(cmd.encode()+b'\r', b' \r\n'+reply.encode()+b'\r\n'+prompt)

        def save(spec, key, data):
            line('ndr /save '+spec, 'Named-directory set saved.')
            self.expected[key] = (data, 0)
            self.free -= 2
            self.snapshot(key, self.free)

        def unchanged(action):
            self.snapshot(action, self.free, unchanged=True)

        exchange(b'', (named.TITLE+'\r\n'+paths.HINT+'\r\n').encode()+console.prompt())
        if self.case == 'reload':
            line('ndr', 'NDR: 0 of 32 names in use.')
            line('path', 'PATH: B0:')
            line('path b1: b2: b0:', BARE)
            line('ndr /load b0:work.ndr', LOADED)
            line('path', LIST)
            line('dev:who', 'From B2, user 31')
            unchanged('cold reload')
            save('b31:again', '31:AGAIN.NDR', WORK)
            line('ndr /clear', UPDATE)
            save('b0:empty', '0:EMPTY.NDR', HEADER+bytes(320))
            line('ndr /load b31:again', LOADED)
            line('ndr /load tools:empty', LOADED)
            line('ndr', 'NDR: 0 of 32 names in use.')
            line('path', BARE)
            line('ndr /load b31:again', LOADED)
        else:
            for name, user in (('lab', 1), ('dev', 2), ('tools', 0)):
                line(f'ndr {name} b{user}:', UPDATE)
            line('path lab: dev: tools:', LIST)
            if self.case == 'save':
                save('tools:work', '0:WORK.NDR', WORK)
                line('ndr /clear', UPDATE)
                line('path', BARE)
                line('ndr /save b0:work.ndr', 'File exists. Choose another name or erase it first.')
                unchanged('overwrite refused')
                line('ndr dev b1:', UPDATE)
                line('path', 'PATH: B1:[DEV] | B2: | B0:')
                line('ndr /load b0:work', LOADED)
            elif self.case == 'invalid':
                line('ndr /load tools:missing', IOERR)
                for name in malformed():
                    line('ndr /load b0:'+name, INVALID)
                    line('path', LIST)
                unchanged('rejected loads')
                save('b31:kept', '31:KEPT.NDR', WORK)
                prompt = console.prompt().replace(b'B31>', b'B31 [AREA31]>')
                line('ndr /load tools:valid', LOADED)
                line('path', 'PATH: B1:[AREA01] | B2:[AREA02] | B0:[AREA00]')
                save('b0:all', '0:ALL.NDR', FULL)
                prompt = console.prompt()
                line('ndr /load b31:kept', LOADED)
            elif self.case == 'fault':
                for marker in ('W', 'C'):
                    line('ndr /save b0:'+marker.lower()+'fail', marker+IOERR)
                    self.snapshot('cleanup '+marker, self.free)
                save('tools:retry', '0:RETRY.NDR', WORK)
            elif self.case == 'full':
                line('ndr /save b0:nospace', IOERR)
                self.snapshot('disk full cleanup', 0)
        line('path', LIST)
        line('big', '62 KiB COM passed')
        line('lab:who', 'From B1, user 31')
        line('who', 'From B1, user 31')
        unchanged('warm recovery')
        exchange(b'exit\r', b'exit \r\n\r\nSystem halted', b'System halted')


def run(work, args, split, case, disk, before):
    a, b = [work/'disks'/name for name in ('drivea.dsk', 'driveb.dsk')]
    a.write_bytes(disk)
    b.write_bytes(before)
    session = Session(work, args.fmt, case)
    keys, transcript, _, _ = console.run_console(work, args, split, case, scenario=session)
    check(a.read_bytes() == disk and b.read_bytes() == session.image, 'unexpected disk change')
    return dict(commands=len(keys), transcript_sha256=transcript, before_sha256=digest(before),
                after_sha256=digest(session.image), checkpoints=session.steps), session.image


def qualify(work, args, observer, programs, abi, pin):
    profile, layout, item, linked, boots, stat, limits, budget = named.prepare(
        work, args, abi, paths.PathProfile)
    check(budget == pin['budget'] and stat == pin['stat'], 'PATH memory profile drift')
    fault = FaultProfile(work, args, layout, abi)
    watched = argparse.Namespace(**vars(args))
    watched.simulator = observer
    cases, peaks, diagnostics = {}, {}, {}
    for split, (normal, sizes, _) in boots.items():
        key = f'{split:04X}'
        check(digest(normal) == pin['boot_sha256'][key] and sizes == pin['sizes'], 'PATH boot drift')
        extra = paths.Session(work, args, profile, layout, programs, 'named', split).extra
        original = media(work, args, split, extra, 'save')
        check(digest(original) == pin['cases']['named'][key]['disk_sha256'], 'PATH media drift')
        diagnostic, _, _ = console.build(work, args, layout, item, linked, split, profile=fault)
        saved = None
        for case in ('save', 'reload', 'invalid', 'full', 'fault'):
            disk = diagnostic if case == 'fault' else normal
            before = original
            if case == 'reload':
                before = saved
            elif case in ('full', 'invalid'):
                before = media(work, args, split, extra, case)
            result, after = run(work, args, split, case, disk, before)
            repeat, replay = run(work, watched, split, case, disk, before)
            check(result == repeat and after == replay, 'observer changed '+case)
            trace = (work/'stack.trace').read_bytes()
            (work/'stack.trace').unlink()
            observed, _ = named.stacks.measure(trace.decode('ascii'), limits, layout.sym['GATE'])
            depths = {name: p['bytes'] for name, p in observed.items()}
            for name, value in depths.items():
                peaks[name] = max(peaks.get(name, 0), value)
            if case == 'save':
                saved = after
                if args.export:
                    out = args.export/f'abi{abi}'/key
                    out.mkdir(parents=True)
                    (out/'drivea.dsk').write_bytes(normal)
                    (out/'driveb.dsk').write_bytes(saved)
            result.update(depths=depths, trace_sha256=digest(trace))
            if key == '8000':
                cases[case] = result
            else:
                check(cases[case] == result, 'split drift '+case)
        diagnostics[key] = digest(diagnostic)
    if args.export:
        folder = args.export/f'abi{abi}'
        console.launcher(argparse.Namespace(export=folder, simulator=args.simulator))
        script = folder/'Run-Banked-Sets.command'
        script.write_text(named.change((DATA/'launcher.py').read_text(), "'@SIMULATOR@'",
                                       repr(str(args.simulator))))
        script.chmod(0o755)
    return dict(budget=budget, peak_bytes=peaks, boot_sha256=pin['boot_sha256'],
                faults_sha256=diagnostics, cases=cases)


def main():
    args = named.arguments(__doc__)
    proof = paths.DATA/'results.json'
    tools, pins, ndr = [json.loads((data/'results.json').read_text())
                        for data in (console.DATA, paths.DATA, named.DATA)]
    for record in (tools, pins, ndr):
        for name, expected in record['sources'].items():
            check(digest((ROOT/name).read_bytes()) == expected, 'stale evidence for '+name)
    for tool in ('simulator', 'assembler'):
        check(digest(getattr(args, tool).read_bytes()) == tools[tool+'_sha256'], 'wrong '+tool)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        observer, provenance = named.stacks.instrument(work, args.source.resolve())
        programs = paths.build_programs(work, args, ndr)
        check({k: digest(v) for k, v in programs.items()} == pins['programs'], 'utility drift')
        one, two = [qualify(work/str(abi), args, observer, programs, abi, pins[f'abi{abi}'])
                    for abi in (1, 2)]
    for case, row in one['cases'].items():
        other = two['cases'][case]
        check(row['transcript_sha256'] == other['transcript_sha256'], 'ABI mismatch '+case)
    sources = [Path(__file__).resolve(), DATA/'fault.mac', DATA/'launcher.py',
               ROOT/'src/utilities/ndr.mac', proof]
    print(json.dumps(dict(scope='NDR saved sets, identical 8000h and C000h results within each ABI',
                          sources={str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in sources},
                          observer=provenance, work_sha256=digest(WORK), full_sha256=digest(FULL),
                          malformed=list(malformed()), abi1=one, abi2=two), indent=2))


if __name__ == '__main__':
    main()
