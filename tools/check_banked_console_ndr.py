#!/usr/bin/env python3
"""Boot the interactive Banked CCP with a live NDR provider on both MMU splits."""
import argparse
import json
from pathlib import Path
import shutil
import tempfile

import check_banked_console as console
import check_banked_ndr as ndr
import check_banked_ndr_clients as clients
import check_banked_stacks as stacks
from check_banked_calls import ROOT, assemble, check, digest
from check_banked_files import equates, replace

DATA = ROOT/'docs/engineering/evidence/2.0-console-ndr'
fs = console.fs
TITLE = 'BetterCP/M Banked 1.0   cpmsim named directories'
HINT = 'Try NDR TOOLS B0:, TOOLS:, DIR, STAT MEM or BIG. EXIT quits.'
ADAPTER, LOCAL = 0x1203, 0x1303


def change(src, old, new):
    check(src.count(old) == 1, 'review NDR integration site '+old)
    return src.replace(old, new)


def setup(work, args):
    layout, item, linked = console.setup(work, args, 'NDR')
    # Relink the complete private CCP with the same dual-version client
    # as the standalone Stage 3 tests. Recompute all shifted symbols.
    src = (work/'command.mac').read_text()
    src = replace(src, 'CN_LOOK:', '; Resolve NAME:', (clients.DATA/'client.inc').read_text())
    src = change(src, '        LD A,1\n        CALL CN_CALL',
                 '        LD HL,CN_REQUEST+12\n        LD A,1\n        CALL CN_CALL')
    code, _ = assemble(work, args.assembler, 'named', src, console.commands.COMMAND)
    labels = console.symbols(work/'named.lst')
    check(labels['CCP_STKTOP'] == console.commands.COMMAND+len(code) <= 0x4000 and
          labels['CN_REQUEST']+12 == labels['CCP_FCB'], 'CCP placement')
    return layout, item, (linked[0], code, labels, *linked[3:])


class Named(console.Interactive):
    def __init__(self, work, args, layout, abi):
        check(abi in (1, 2), 'unknown NDR ABI')
        self.abi = abi
        s = layout.sym
        self.floor = s['BOUND']+(256 if abi == 1 else 0)
        check(s['DOCOLD']+3 == ADAPTER and s['DOWARM']+3 == LOCAL, 'boot vectors moved')
        params = equates(ABI=abi, **{k:s[k] for k in
                         ('GATE','LEAF','GET','PUT','KIND','SAVEA','S0','WINDOW')})
        adapter, _ = assemble(work, args.assembler, 'ndr-adapter', params+
                              f'        ASEG\n        ORG {ADAPTER}\n'+
                              (ndr.DATA/'adapter.mac').read_text()+'        END\n', ADAPTER)
        src = (DATA/'dispatch.mac').read_text()
        local, addresses = assemble(work, args.assembler, 'ndr-dispatch', params+
            f'NDRCALL EQU {ADAPTER}\n        ASEG\n        ORG {LOCAL}\n'+src, LOCAL)
        self.addresses = addresses
        self.parts = [(ADAPTER, adapter, s['DOWARM']), (LOCAL, local, 0x1400)]

    def ndr_leaf(self, work, args, s, base, item):
        check(len(item.raw) == 512, 'NDR span')
        check(item.writable == 158 and base == 0x3000, 'NDR table location')
        params = equates(ABI=self.abi, KIND=s['KIND'], WINDOW=s['WINDOW'], RECEIVE=fs.recipes.RECEIVE,
                         NR_SERVICE=base+item.module.exports[0][3], NR_TABLE=base+item.writable,
                         NDRVIEW=s['BOUND'], STAGE=0x2700)
        body = change((ndr.DATA/'leaf.mac').read_text(), 'STAGE:  DS 320', '')
        src = change((DATA/'leaf.mac').read_text(), '        INCLUDE leaf.inc', body)
        code, _ = assemble(work, args.assembler, 'ndr-leaf', params+src, s['DOLEAF'])
        check(0x2400+len(code) <= fs.recipes.RECEIVE and 0x2700+320 <= base, 'leaf placement')
        return code

    def kernel(self, src):
        src = super().kernel(src)
        src = change(src, "CONTRACT: DB 'STAT',1,0", "CONTRACT: DB 'NDR ',1,0")
        src = change(src, "        DB 'STAT',2,0", f"        DB 'NDR ',{self.abi},0")
        # Check the current grant without discarding the caller's HL.
        return replace(src, 'DIRECT: LD A,(OPENED)', 'REFUSE: LD A,0FFH', f'''DIRECT: LD A,(OPENED)
        PUSH HL
        LD HL,GRANT
        CP (HL)
        POP HL
        JP Z,{self.addresses['TRANSIENT']}''')

    def loader(self, src):
        src = super().loader(src)
        src = replace(src, '        LD HL,BOUND\n        LD B,0\nFILLVIEW:', '        JP 04C00H',
                      f'        LD A,05AH\n        LD ({self.floor}),A')
        src = replace(src, '        LD HL,BOUND', '        LD A,(4)\n        LD (VECTORS+4),A',
                      f"""        CALL {self.addresses['CHECKVIEW']}
        JP NZ,FAIL
        LD A,({self.floor})
        CP 05AH
        JP NZ,FAIL""")
        return src

    def console(self, src):
        src = replace(src, 'BANNER: DB', 'CANCEL: LD SP', f"BANNER: DB '{TITLE}',13,10\n        DB '{HINT}',13,10,'$'")
        src = change(src, '        JP Z,RR_ENTRY', '        JP Z,LOCALLOOK')
        src = change(src, '        END\n', f'''LOCALLOOK:
        CALL RR_ENTRY
        OR A
        RET NZ
        LD DE,S0
        OR A
        SBC HL,DE
        JP NZ,FAIL
        LD HL,{self.addresses['LOCALCALL']}
        XOR A
        RET
        END
''')
        return replace(src, '        ; Check the whole reserved view', '        JR NZ,STACKBAD',
                       f"""        CALL {self.addresses['CHECKVIEW']}
        JR NZ,VIEWBAD
        LD A,({self.floor})
        CP 05AH""")

    def install(self, disk, sizes):
        for addr, code, limit in self.parts:
            console.commands.put(disk, addr, code, limit)
        sizes.update(ndr_abi=self.abi, transient_adapter=len(self.parts[0][1]),
                     local_adapter=len(self.parts[1][1]), ndr_stage=320)


def expected_map(split, abi):
    # Check against the independently pinned base map, with exact linked
    # differences for the larger CCP and each NDR stack placement.
    base = console.mem.expected(split).decode()
    if abi == 1:
        rows = ('FEB0-FFAF    256  Packed NDR names\r\n'
                'FFB0-FFCF     32  Application entry stack\r\n'
                'FFD0-FFFF     48  Unassigned common RAM\r\n'
                'NDR ABI 1, 48 bytes free in common RAM\r')
    else:
        rows = ('FEB0-FECF     32  Application entry stack\r\n'
                'FED0-FFFF    304  Unassigned common RAM\r\n'
                'NDR ABI 2, 304 bytes free in common RAM\r')
    base = replace(base, 'FEB0-', '\r\nAddress    Bytes  Selected', rows)
    return change(base, '1E00-3F95   8598', '1E00-3FAD   8622')


class Session:
    def __init__(self, work, args, profile, layout, manager, case, split):
        self.case = case
        self.abi = profile.abi
        self.split = split
        self.extra = console.apps.programs(work, args, False)
        self.extra.append((2, b'NDR     COM', 29, manager.ljust((len(manager)+127)//128*128, b'\0')))
        self.extra.append((17, b'STAT    COM', 53, console.mem.program(work, False)))
        if case in ('live', 'entry', 'view'):
            top = profile.floor+console.launch.STACK
            position = profile.floor-8 if profile.abi == 1 else 0xf8f8
            params = equates(ABI=profile.abi, TOP=top, RESULT=position, S0=layout.sym['S0'])
            raw, _ = assemble(work, args.assembler, 'probe', params+(DATA/'probe.mac').read_text(), 256)
            check(len(raw) <= 256, 'oversized name probe')
            self.extra.append((4, b'CHECK   COM', 3, raw.ljust(256, b'\0')))

    def exercise(self, exchange):
        def prompt(label):
            m = label.encode()+b'> '
            return b'\r\n'+m+b'\r'+m+b'_ \r'+m

        def line(command, reply='', label='B31 [ARCHIVES]'):
            exchange(command.encode()+b'\r', b' \r\n'+reply.encode()+prompt(label))

        update = 'Named directories updated (not saved).\r\n'
        passed = '62 KiB COM passed\r\n'
        exchange(b'', (TITLE+'\r\n'+HINT+'\r\n').encode()+prompt('B31'))
        if self.case == 'legacy' and self.abi == 2:
            line('ndr archives b31:', 'NDR.RSX is not loaded. Use RSX LOAD NDR.\r\n', 'B31')
            line('big', passed, 'B31')
            exchange(b'exit\r', b'exit \r\n\r\nSystem halted', b'System halted')
            return
        if self.case == 'live':
            line('check m', 'Probe OK\r\n', 'B31')
        line('ndr archives b31:', update)
        if self.case == 'map':
            line('stat mem', expected_map(self.split, self.abi))
            line('big', passed)
            line('stat mem', expected_map(self.split, self.abi))
            exchange(b'exit\r', b'exit \r\n\r\nSystem halted', b'System halted')
            return
        if self.case in ('entry', 'view'):
            cmd, msg = (b'check g', b'ENTRY STACK GUARD') if self.case == 'entry' else (b'check d', b'NDR GUARD')
            exchange(cmd+b'\r', cmd+b' \r\nProbe OK\r\n'+msg+b'!]\r\nSystem halted', b'System halted')
            return
        if self.case == 'live':
            for i in range(1, 31):
                line(f'ndr area{i:02d} b{i}:', update)
        line('ndr tools b0:', update)
        if self.case == 'live':
            line('ndr spare c0:', 'NDR is full (32 names).\r\n')
        line('ndr tools b2:', 'Name exists. Delete it before reassignment.\r\n')
        line('tools:hello demo.txt', 'Hello DEMO.TXT\r\n')
        free = 162 if self.case == 'live' else 164
        line('dir tools:*.dat', f'\r\nB0:\r\nTEST     DAT  2K\r\n---- 1 FILE, 2K TOTAL, {free}K FREE ----\r\n')
        line('tools:big', passed)
        if self.case == 'live':
            line('check c', 'Probe OK\r\n')
        line('tools:', '', 'B0 [TOOLS]')
        line('big', passed, 'B0 [TOOLS]')
        exchange(b'\x0b\r', b'\rB0 [TOOLS]> big_ \rB0 [TOOLS]> big\rB0 [TOOLS]> big \r\n'+
                 passed.encode()+prompt('B0 [TOOLS]'))
        line('ndr /del tools', update, 'B0')
        line('archives:')
        line('ndr /clear', update, 'B31')
        line('ndr', 'NDR: 0 of 32 names in use.\r\n', 'B31')
        line('big', passed, 'B31')
        exchange(b'exit\r', b'exit \r\n\r\nSystem halted', b'System halted')


def prepare(work, args, abi, profile_type):
    work.mkdir()
    layout, item, linked = setup(work, args)
    console.apps.standard(work, args)
    profile = profile_type(work, args, layout, abi)
    boots = {split: console.build(work, args, layout, item, linked, split, profile=profile)
             for split in console.mem.SPLITS}
    sizes = boots[0x8000][1]
    check(sizes == boots[0xc000][1] and fs.recipes.RECEIVE+sizes['receiver'] <= 0x2700,
          'split layout drift or receiver overlap')
    stat = console.mem.build(work, args, layout, linked, sizes, {s:b[2] for s, b in boots.items()})
    limits, budget = stacks.placement(layout, linked, sizes, names=profile.floor-layout.sym['BOUND'])
    budget['packed_names'] = budget.pop('ndr_guard')
    check(limits['entry'].low == profile.floor and budget['unassigned'] == (48 if abi == 1 else 304),
          'wrong NDR budget')
    return profile, layout, item, linked, boots, stat, limits, budget


def qualify(work, args, observer, abi, manager, legacy=None, *,
            profile_type=Named, session_type=Session, cases=None):
    profile, layout, item, linked, boots, stat, limits, budget = prepare(work, args, abi, profile_type)
    sizes = boots[0x8000][1]
    if cases is None:
        cases = ['named', 'map', 'live', 'legacy', 'entry']
        if abi == 1:
            cases.append('view')
    results, peaks = {}, {}
    traced = argparse.Namespace(**vars(args))
    traced.simulator = observer
    for split, (disk, _, _) in boots.items():
        for case in cases:
            session = session_type(work, args, profile, layout,
                                   legacy if case == 'legacy' else manager, case, split)
            result = console.trial(work, args, disk, split, case, scenario=session)
            check(result['changed_bytes'] == 0, 'unexpected write')
            watched = console.trial(work, traced, disk, split, case, scenario=session)
            check(watched == result, 'observer changed console behaviour')
            raw = work/'stack.trace'
            trace = raw.read_bytes()
            raw.unlink()
            measured, _ = stacks.measure(trace.decode('ascii'), limits, layout.sym['GATE'])
            depths = {name:p['bytes'] for name, p in measured.items()}
            for name, value in depths.items():
                peaks[name] = max(peaks.get(name, 0), value)
            if case == 'named' and args.export:
                out = args.export/f'abi{abi}'/f'{split:04X}'
                out.mkdir(parents=True)
                for drive in ('drivea.dsk', 'driveb.dsk'):
                    shutil.copyfile(work/'disks'/drive, out/drive)
            # Keep both stack traces. Only STAT MEM text depends on the split.
            row = dict(transcript_sha256=result['transcript_sha256'], disk_sha256=result['before_sha256'],
                       trace_sha256=digest(trace), depths=depths, commands=len(result['keys']))
            results.setdefault(case, {})[f'{split:04X}'] = row
    for case, pair in results.items():
        for key in ('disk_sha256', 'depths', 'trace_sha256', 'commands', 'transcript_sha256'):
            if case != 'map' or key != 'transcript_sha256':
                check(pair['8000'][key] == pair['C000'][key], f'{case} {key} split mismatch')
    if args.export:
        console.launcher(argparse.Namespace(export=args.export/f'abi{abi}', simulator=args.simulator))
    return dict(budget=budget, sizes=sizes, peak_bytes=peaks, stat=stat, cases=results,
                boot_sha256={f'{k:04X}':digest(v[0]) for k, v in boots.items()},
                ccp_sha256=digest(linked[1]), provider_sha256=digest(item.raw))


def arguments(description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument('workspace', type=Path)
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    parser.add_argument('--simulator', required=True, type=Path)
    parser.add_argument('--source', required=True, type=Path, help='local z80pack sources for the stack observer')
    parser.add_argument('--export', type=Path, help='new directory for both pairs of demo disks')
    args = parser.parse_args()
    if not args.assembler:
        parser.error('z80asm required')
    args.workspace = args.workspace.resolve()
    args.simulator = args.simulator.resolve()
    args.assembler = args.assembler.resolve()
    args.fmt = fs.fdf_format.select_fdf(fs.CATALOG, fs.boot.CCS)
    if args.export:
        args.export.mkdir(parents=True)
    return args


def main():
    args = arguments(__doc__)
    proofs = [d/'results.json' for d in (console.DATA, clients.DATA, ndr.DATA, fs.integrity.DATA)]
    base, client, _, _ = [json.loads(p.read_text()) for p in proofs]
    for name, expected in base['sources'].items():
        check(digest((ROOT/name).read_bytes()) == expected, 'rerun console for '+name)
    for name in ('assembler', 'simulator'):
        check(digest(getattr(args, name).read_bytes()) == base[name+'_sha256'], 'wrong '+name)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        observer, provenance = stacks.instrument(work, args.source.resolve())
        tree = work/'clients'
        clients.distribution.stage_sources(tree)
        clients.build(tree, args.assembler, True)
        manager = (tree/'build/utilities/NDR.COM').read_bytes()
        legacy = (args.workspace/'build/utilities/NDR.COM').read_bytes()
        for key, data in (('reference', legacy), ('candidate', manager)):
            check(digest(data) == client[key]['utilities/NDR.COM']['sha256'], 'NDR manager drift')
        profiles = [qualify(work/str(abi), args, observer, abi, manager, legacy) for abi in (1, 2)]
    one, two = profiles
    for key in ('provider_sha256', 'ccp_sha256'):
        check(one[key] == two[key], 'mixed '+key)
    for case in ('live', 'named', 'entry'):
        check(one['cases'][case]['8000']['transcript_sha256'] ==
              two['cases'][case]['8000']['transcript_sha256'], 'console mismatch '+case)
    check(one['cases']['legacy']['8000']['transcript_sha256'] ==
          one['cases']['named']['8000']['transcript_sha256'], 'ABI 1 legacy mismatch')
    paths = [Path(__file__).resolve(), Path(stacks.__file__).resolve(), Path(clients.__file__).resolve(),
             stacks.BUILDER, stacks.HEADER, ROOT/'src/rsx/ndr.mac',
             *proofs, clients.DATA/'client.inc', ndr.DATA/'leaf.mac', ndr.DATA/'adapter.mac',
             DATA/'leaf.mac', DATA/'dispatch.mac', DATA/'probe.mac']
    print(json.dumps(dict(scope='NDR-only polling boots, each repeated under the SP observer',
                          sources={str(p.relative_to(ROOT)):digest(p.read_bytes()) for p in paths},
                          observer=provenance, ndr_sha256=digest(manager), legacy_sha256=digest(legacy),
                          abi1=one, abi2=two), indent=2))


if __name__ == '__main__':
    main()
