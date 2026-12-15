#!/usr/bin/env python3
"""Qualify the Banked built-in Function 10 service with unchanged XSUB.COM."""
import argparse
import json
from pathlib import Path
import struct
import tempfile

import check_banked_console_startup as cold
from check_banked_calls import ROOT, assemble, check, digest
from check_banked_files import equates, RECORD

console, paths, named = cold.console, cold.paths, cold.named
DATA = ROOT/'docs/engineering/evidence/2.0-console-xsub'
STANDARD = ROOT/'src/rsx/batchio.mac'
BASE = 0x5600
TITLE = 'BetterCP/M Banked 1.0   cpmsim batch input'
HINT = 'Try SUBMIT ASK, SUBMIT MIX, STAT MEM or EXIT.'


def service(work, args, layout, ub):
    # Reuse Standard's DU/DMA isolation, record selection, FCB consumption
    # and counted copy. Commit before echo so failed closes cannot leak data.
    part = console.between
    src = STANDARD.read_text()
    calls = part(src, 'BI_FCALL:', '\n; =====')
    read = part(src, 'BI_READLN:', '        LD      E,A\n        LD      D,0')
    read = named.change(read, '        CP      126',
                        '        OR      A\n        JP      Z,BI_BADSUB\n        CP      126')
    read += part(src, 'BI_CONSUME:', '        XOR     A\n        LD      L,A')
    for label in ('BI_BADSUB', 'BI_CONDONE'):
        for condition in ('Z', 'NZ', 'NC'):
            target = '      '+condition+','+label
            read = read.replace('JR'+target, 'JP'+target)
    copy = part(src, '        LD      HL,(BI_USERBUF)', '  ; Open copied').replace('BI_CONSUME', 'XS_RETURN')
    source = (DATA/'input.mac').read_text()
    for name, code in [('calls', calls), ('read', read), ('copy', copy)]:
        source = named.change(source, '        INCLUDE '+name+'.inc', code)
    params = equates(BASE=BASE, UB_DMA=ub['UB_DMA'], UB_ENTRY=ub['UB_ENTRY'],
                     **{k: layout.sym[k] for k in ('WARM', 'GET', 'WINDOW')})
    code, labels = assemble(work, args.assembler, 'batchinput', params+source, BASE)
    check(labels['BI_IDLE'] == labels['XS_ON']+1 and len(code) <= 512, 'input service layout')
    return code, labels


class Input(cold.Cold):
    def __init__(self, work, args, layout, abi):
        super().__init__(work, args, layout, abi)
        ub = console.symbols(work/'unified.lst')
        self.code, self.xs = service(work, args, layout, ub)

    def kernel(self, src):
        src = named.change(super().kernel(src), '        JP Z,WARM\n        CP 1',
                           f"""        JP Z,{self.xs['XS_ZERO']}
        CP 177
        JP Z,{self.xs['XS_MANAGER']}
        CP 1""")
        return src

    def console(self, src):
        src = named.change(super().console(src), cold.TITLE, TITLE)
        src = named.change(src, cold.HINT, HINT)
        return named.change(src, '        LD C,10\n        CALL UB_ENTRY',
                            f"        LD C,10\n        CALL {self.xs['XS_LINE']}")

    def install(self, disk, sizes):
        super().install(disk, sizes)
        check(console.fs.recipes.POOL+sizes['pool'] <= BASE, 'catalog overlaps BATCHIO')
        console.commands.put(disk, BASE, self.code, console.WORKER)
        sizes['batch_input'] = len(self.code)


def clients(work, args):
    manager = json.loads((named.DATA/'results.json').read_text())
    programs = paths.build_programs(work, args, manager)
    tree = work/'clients'
    cold.batch_clients(tree, args, programs)
    programs['submit'] = cold.build_submit(tree, args)
    programs['xsub'] = (tree/'build/utilities/XSUB.COM').read_bytes()
    check(programs['xsub'] == (args.workspace/'build/utilities/XSUB.COM').read_bytes(),
          'Standard XSUB drift')
    return programs


def prepare(work, args, abi):
    work.mkdir()
    layout, item, linked = named.setup(work, args)
    linked = cold.link(work, args, linked)
    console.apps.standard(work, args)
    profile = Input(work, args, layout, abi)
    boots = {s: console.build(work, args, layout, item, linked, s, profile=profile)
             for s in console.mem.SPLITS}
    sizes = boots[0x8000][1]
    check(sizes == boots[0xc000][1], 'split drift')
    stat = console.mem.build(work, args, layout, linked, sizes, {s: b[2] for s, b in boots.items()})
    limits, budget = named.stacks.placement(layout, linked, sizes, names=profile.floor-layout.sym['BOUND'])
    budget['packed_names'] = budget.pop('ndr_guard')
    diag = Faults(work, args, layout, abi)
    faults = {s: console.build(work, args, layout, item, linked, s, profile=diag)[0]
              for s in console.mem.SPLITS}
    return profile, layout, linked, boots, stat, limits, budget, faults


def media(work, args, profile, layout, programs, split, case):
    extra = paths.Session(work, args, profile, layout, programs, 'named', split).extra
    extra.append((10, b'SUBMIT  COM', 45, paths.pad(programs['submit'])))
    extra.append((21, b'XSUB    COM', 130, paths.pad(programs['xsub'])))
    ask, _ = assemble(work, args.assembler, 'ask', (DATA/'ask.mac').read_text(), 256)
    extra.append((22, b'ASK     COM', 131, paths.pad(ask)))
    scripts = {'ASK': 'XSUB\r\nASK\r\nfrom batch\r\nprice $$5\r\nBIG\r\nWHO',
               'MIX': 'XSUB\r\nASK\r\nfrom batch'}
    if case == 'bounds':
        code, _ = assemble(work, args.assembler, 'verify', (DATA/'verify.mac').read_text(), 256)
        extra.append((28, b'VERIFY  COM', 140, paths.pad(code)))
        scripts['BOUNDS'] = 'XSUB\r\nVERIFY\r\nab$$def\r\n'+'Z'*125+'\r\nZERO\r\nWHO'
    elif case == 'faults':
        scripts['ERROR'] = 'XSUB\r\nASK\r\nNEVER\r\nB0:EXIT'
    elif case == 'off':
        scripts['MANUAL'] = 'ASK\r\nWHO'
    elif case == 'keys':
        scripts['KEYTEST'] = 'XSUB\r\nKEYS\r\nsupplied\r\nWHO'
    for i, (name, script) in enumerate(scripts.items()):
        text = script.encode('ascii')
        extra.append((23+i, name.ljust(8).encode()+b'SUB', 132+i,
                      text.ljust((len(text)+127)//128*128, b'\x1a'), 31))
    return cold.media(work, args, split, extra, 'normal')


class Faults(Input):
    def __init__(self, work, args, layout, abi):
        super().__init__(work, args, layout, abi)
        self.ub = console.symbols(work/'unified.lst')
        params = equates(FCB=self.xs['BI_SUBFCB'], BUFFER=self.xs['BI_BUFFER'],
                         **{k: self.ub[k] for k in ('UB_BAD', 'UB_READ', 'UB_CLOSE')})
        self.hook, self.labels = assemble(work, args.assembler, 'faultinput',
                                          params+(DATA/'faults.mac').read_text(), 0x48a0)

    def install(self, disk, sizes):
        super().install(disk, sizes)
        check(0x4600+sizes['files'] <= 0x48a0, 'fault hook overlaps file adapter')
        console.commands.put(disk, 0x48a0, self.hook, 0x4900)
        for function, name in ((16, 'CLOSE'), (20, 'READ')):
            offset = self.ub['UB_TABLE']+2*function-RECORD
            check(struct.unpack_from('<H', disk, offset)[0] == self.ub['UB_'+name], 'BDOS vector drift')
            struct.pack_into('<H', disk, offset, self.labels[name])


class Session:
    def __init__(self, case, split, abi, checkpoint):
        self.case, self.split, self.abi = case, split, abi
        self.checkpoint = checkpoint

    def exercise(self, exchange):
        prompt = console.prompt()
        prefix = '\r\nB31> '
        loaded = cold.sets.LOADED
        path = cold.sets.LIST
        boot = (TITLE+'\r\n'+HINT+'\r\n'+prefix+'B0:NDR /LOAD B0:WORK.NDR\r\n'+loaded+'\r\n'+
                prefix+'B0:PATH LAB: DEV: TOOLS:\r\n'+path+'\r\n')
        exchange(b'', boot.encode()+prompt)

        def send(keys, reply, done=True):
            raw = keys if isinstance(keys, bytes) else (keys+'\r').encode()
            exchange(raw, reply.encode()+(prompt if done else b''))
            if done:
                self.checkpoint(raw.decode().strip())

        def line(command, reply='', done=True):
            send(command, ' \r\n'+reply, done)

        enable = prefix+'XSUB\r\n'
        present = '\r\nXsub Already Present'
        ask = prefix+'ASK\r\nFirst? '
        first = 'FROM BATCH\r\n\r\nRead back [FROM BATCH]\r\nSecond? '
        end = ']\r\nBoth lines returned.\r\n'
        big = '62 KiB COM passed\r\n'
        who = prefix+'WHO\r\nFrom B1, user 31\r\n'
        success = ask+first+'PRICE $5\r\n\r\nRead back [PRICE $5'+end+prefix+'BIG\r\n'+big+who
        if self.case == 'normal':
            line('xsub b2:', '\r\nXsub Load Error')
            line('submit ask', enable+success)
            line('xsub', present)
            line('submit mix', enable+present+ask+first, False)
            send('typed', 'typed\r\r\nRead back [typed'+end)
            # Only an explicit Function 0 after fallback retires input.
            line('xsub')
            line('xsub', present)
            line('submit stop', prefix+'NDR /LOAD B0:ABSENT.NDR\r\n'+cold.sets.IOERR+'\r\n')
            mapping = named.change(named.expected_map(self.split, self.abi),
                                   '1E00-3FAD   8622', '1E00-3FBF   8640')
            line('stat mem', mapping)
        elif self.case == 'off':
            line('submit manual', ask, False)
            send('one', 'one\r\r\nRead back [one]\r\nSecond? ', False)
            send('two', 'two\r\r\nRead back [two'+end+who)
            line('submit ask', enable+success)
        elif self.case == 'bounds':
            line('submit bounds', enable+prefix+'VERIFY\r\nAB$DEF\r\n'+'Z'*125+
                 '\r\nZERO\r\nInput, DMA and user passed\r\n'+who)
        elif self.case == 'keys':
            cooked = prefix+'KEYS\r\nPress a key (cooked): '
            line('submit keytest', enable+cooked, False)
            send(b'K', 'K\r\nPress a key (direct): ', False)
            send(b'Q', 'Q\r\nType a line: SUPPLIED\r\n\nYou typed: SUPPLIED\r\n'+who)
            line('submit keytest', enable+present+cooked, False)
            send(b'\x03', '')
            line('submit mix', enable+present+ask+first, False)
            send(b'\x03', '')
            # Ctrl-C goes through WBOOT, leaving idle input installed.
            # SUBMIT itself then uses Function 0, so XSUB enables it anew.
            line('xsub', present)
            line('submit ask', enable+success)
        elif self.case == 'faults':
            for marker in 'RCMM':
                line('submit error', enable+ask+marker, False)
                send('one', 'one\r\r\nRead back [one]\r\nSecond? ', False)
                send('two', 'two\r\r\nRead back [two'+end)
            line('submit ask', enable+success)
        else:
            raise ValueError(self.case)
        line('path', path+'\r\n')
        line('big', big)
        exchange(b'exit\r', b'exit \r\n\r\nSystem halted', b'System halted')


CASES = ('normal', 'off', 'bounds', 'keys', 'faults')


def run(work, args, split, abi, case, disk, before):
    a, b = (work/'disks'/name for name in ('drivea.dsk', 'driveb.dsk'))
    a.write_bytes(disk)
    b.write_bytes(before)
    inventory = console.copies.inventory(before, args.fmt)
    snapshots = []

    def checkpoint(command):
        data = b.read_bytes()
        check(console.copies.inventory(data, args.fmt) == inventory, 'disk drift after '+command)
        snapshots.append(digest(data))

    session = Session(case, split, abi, checkpoint)
    keys, transcript, _, _ = console.run_console(work, args, split, case, scenario=session)
    check(a.read_bytes() == disk and console.copies.inventory(b.read_bytes(), args.fmt) == inventory,
          'disk drift at exit')
    return dict(commands=keys, transcript_sha256=transcript, checkpoints=snapshots,
                before_sha256=digest(before), after_sha256=digest(b.read_bytes()), free_kib=inventory[1])


def qualify(work, args, observer, programs, abi, baseline):
    profile, layout, linked, boots, stat, limits, budget, faults = prepare(work, args, abi)
    check(budget == baseline['budget'], 'common map drift')
    check(digest(linked[1]) == baseline['ccp_sha256'], 'CCP drift')
    watched = argparse.Namespace(**vars(args))
    watched.simulator = observer
    cases, peaks, maps = {}, {}, {}
    for split, (boot, sizes, _) in boots.items():
        key = f'{split:04X}'
        for case in CASES:
            disk = faults[split] if case == 'faults' else boot
            before = media(work, args, profile, layout, programs, split, case)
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
            if case == 'normal':
                maps[key] = result.pop('transcript_sha256')  # STAT MEM reports the split.
                if args.export:
                    out = args.export/f'abi{abi}'/key
                    out.mkdir(parents=True)
                    (out/'drivea.dsk').write_bytes(disk)
                    (out/'driveb.dsk').write_bytes(before)
            check(cases.setdefault(case, result) == result, 'split drift '+case)
    cases['normal']['transcript_sha256'] = maps
    if args.export:
        folder = args.export/f'abi{abi}'
        console.launcher(argparse.Namespace(export=folder, simulator=args.simulator))
        script = folder/'Run-Banked-XSUB.command'
        script.write_text(named.change((cold.sets.DATA/'launcher.py').read_text(), "'@SIMULATOR@'",
                                       repr(str(args.simulator))))
        script.chmod(0o755)
    return dict(budget=budget, peak_bytes=peaks, sizes=sizes, stat=stat,
                boot_sha256={f'{k:04X}': digest(v[0]) for k, v in boots.items()},
                fault_sha256={f'{k:04X}': digest(v) for k, v in faults.items()},
                input_sha256=digest(profile.code), cases=cases)


def main():
    args = named.arguments(__doc__)
    previous = cold.DATA/'results.json'
    baseline = json.loads(previous.read_text())
    for directory in (console.DATA, named.DATA, paths.DATA, cold.sets.DATA, cold.DATA):
        receipt = json.loads((directory/'results.json').read_text())
        for name, expected in receipt['sources'].items():
            check(digest((ROOT/name).read_bytes()) == expected, 'stale evidence for '+name)
        if directory == console.DATA:
            for tool in ('simulator', 'assembler'):
                check(digest(getattr(args, tool).read_bytes()) == receipt[tool+'_sha256'], 'wrong '+tool)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        observer, provenance = named.stacks.instrument(work, args.source.resolve())
        programs = clients(work, args)
        for name, expected in dict(baseline['batch_clients'], submit=baseline['submit_sha256']).items():
            check(digest(programs[name]) == expected, 'utility drift '+name)
        one, two = [qualify(work/str(abi), args, observer, programs, abi, baseline[f'abi{abi}'])
                    for abi in (1, 2)]
    check(one['input_sha256'] == two['input_sha256'], 'different input services')
    for case in CASES:
        if case != 'normal':
            check(one['cases'][case]['transcript_sha256'] == two['cases'][case]['transcript_sha256'],
                  'ABI mismatch '+case)
    sources = [Path(__file__).resolve(), previous, STANDARD, ROOT/'src/utilities/xsub.mac',
               DATA/'input.mac', DATA/'ask.mac', DATA/'verify.mac', DATA/'faults.mac',
               cold.sets.DATA/'launcher.py']
    print(json.dumps(dict(scope='Banked built-in batch input, polling boots plus SP replays',
                          sources={str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in sources},
                          observer=provenance, xsub_sha256=digest(programs['xsub']),
                          abi1=one, abi2=two), indent=2))


if __name__ == '__main__':
    main()
