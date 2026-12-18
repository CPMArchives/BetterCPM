#!/usr/bin/env python3
"""Stage 5E cross-drive, character, recovery and memory checks on disposable sets."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace

import build_banked as base
import build_banked_integration as integrated
import check_banked_commands as commands
import check_banked_console as console
import check_banked_recovery_console as recovery
import check_banked_stacks as stacks
from check_banked_calls import check, digest, ROOT

FIXTURES = ROOT/'tools/fixtures'
MARK = b'B31 Test> '
AUX = b'LST-5E\n'*2


def simulators(work, source, extra_observer=''):
    # cpmsim's default auxout FIFO is shared by all running instances.
    # Select its file backend in a private source copy, for both CPUs.
    tree = work/'z80pack'
    for name in ('z80core', 'iodevices', 'cpmsim/srcsim', 'cpmsim/srctools'):
        shutil.copytree(source/name, tree/name, ignore=shutil.ignore_patterns('*.o', '*.d', '*.log', '.DS_Store'))
    folder = tree/'cpmsim/srcsim'
    header = folder/'sim.h'
    check(header.read_text().count('#define PIPES') == 1, 'auxiliary build option changed')
    header.write_text(header.read_text().replace('#define PIPES', '#undef PIPES'))
    # Two error branches in the upstream file backend still spell the
    # renamed ST_STOPPED constant STOPPED. Only repair our temporary copy.
    io = folder/'simio.c'
    io.write_text(io.read_text().replace('cpu_state = STOPPED;', 'cpu_state = ST_STOPPED;'))
    plain = tree/'cpmsim/cpmsim'
    subprocess.run(['make', '-j4', 'all', 'SIM='+str(plain)], cwd=folder, check=True,
                   stdout=subprocess.DEVNULL)
    if sys.platform == 'darwin':
        subprocess.run(['codesign', '--force', '--sign', '-', plain], check=True, capture_output=True)
    shutil.copyfile(stacks.BUILDER, work/stacks.BUILDER.name)
    injection = (FIXTURES/'banked-observe.h').read_text() + extra_observer
    hook = stacks.HEADER.read_text().replace('    bc_bank = selbnk;', '    bc_bank = selbnk;\n'+injection)
    (work/'cpmsim_stack_trace.h').write_text(hook)
    out = work/'observer'
    subprocess.run([sys.executable, '-B', work/stacks.BUILDER.name, tree, '--output', out],
                   check=True, stdout=subprocess.DEVNULL)
    meta = json.loads((out/'provenance.json').read_text())
    sources = {k: v for k, v in meta['input_sha256'].items() if k.endswith(('.c', '.h', 'Makefile'))}
    return plain, Path(meta['binary']), dict(cpu=digest(json.dumps(sources, sort_keys=True).encode()),
                                            observer=digest(hook.encode()))


def seed(work, args, report):
    builder = base.Builder(args.profile, work, args.assembler)
    for letter, stem, program, user in [('B', 'list', 'LST', 0), ('C', 'named', 'CROSS', 7)]:
        disk = work/'disks'/f'drive{letter.lower()}.dsk'
        fmt = base.fdf_format.select_fdf(ROOT/'metadata/DISK.FDF', report['saved_map']['formats'][letter])
        builder.write_diskdefs(fmt)
        code, _ = builder.assemble(stem, 256, (FIXTURES/f'banked-{stem}.mac').read_text())
        for filename, data in [(f'{user}:{program}.COM', code),
                               ('31:LOCAL.DAT', letter.encode()*128 + b'X'*128)]:
            (work/'seed').write_bytes(data)
            subprocess.run(['cpmcp', '-T', 'raw', '-f', 'banked', disk, 'seed', filename], cwd=work, check=True)


class Session:
    def __init__(self, work, ansi, case, boot, original, split):
        self.work, self.ansi, self.case = work, ansi, case
        self.boot, self.original, self.split = boot, original, split
        self.transcript = bytearray()

    def exercise(self, exchange):
        def x(*args):
            reply = exchange(*args)
            self.transcript.extend(reply)
            return reply

        ansi, case = self.ansi, self.case
        menu = recovery.ANSI_MENU if ansi else recovery.MENU
        row = commands.ROW if ansi else bytes

        def prompt(mark=b'B31> '):
            return row(mark+b'_ ') + row(mark) if ansi else commands.prompt(mark)

        def line(cmd, expected, mark=b'B31> '):
            reply = x(cmd+b'\r', prompt(mark))
            check(row(expected) in reply, f'{cmd}: missing {expected} in {reply[-230:]!r}')
            return reply

        if case != 'control':
            x(b'', recovery.HINT)
        if case == 'bare':
            check(x(b'R', menu) == recovery.TITLE + menu, 'late recovery entry')
            if ansi:
                x(b'S', recovery.OFF_MENU)
                menu = recovery.OFF_MENU
            for key in (b'V', b'M', b'B'):
                check(b'CCP failed' in x(key, menu), 'accepted absent CCP')
            check(b'CCP failed' in x(b'L', menu), 'lost cold failure')
            x(b'H', b'System halted', b'System halted')
            return
        if case == 'control':
            x(b'', prompt())
        elif case == 'live':
            first = x(b'\r', prompt())
            check(first.count(row(b'B31> B0:INFO')) == 1, 'startup count')
            line(b'dev', b'CRT  CON LST  * LST:')
            line(b'dev lst=ser', b'SER      LST  * LST:')
            line(b'dev con=nul', b'Route rejected.')
            line(b'dev', b'SER      LST  * LST:')
            aux = self.work/'auxiliaryout.txt'
            for route in (b'SER', b'NUL'):
                if route == b'NUL':
                    line(b'dev lst=nul', b'NUL      LST  * LST:')
                output = line(b'lst', b'List ready')
                check(row(b'LST-5E') not in output and aux.read_bytes() == AUX, 'unexpected physical output')
            line(b'dev lst=crt', b'CRT  CON LST  * LST:')
            line(b'ndr work c7:', b'Named directories updated')
            line(b'path work: b0:', b'PATH: C7:[WORK] | B0:')
            line(b'var tag=Test;prompt $d$u $[tag]>', MARK, MARK)
            line(b'cross', b'C7 program saved B31 data', MARK)
            line(b'env', b'TAG=Test', MARK)
            line(b'prompt', b'B31> ')
            line(b'stat mem', f'MMU split {self.split:04X}h   TPA 63488 bytes (62 KiB)'.encode())
        elif case == 'minimal':
            x(b'R', menu)
            events = []
            for _ in range(7):
                x(b'V', b'Checks passed\r\n'+b'Stack (hex) 08'+menu)
                events.extend([b'Verify', b'Checks passed'])
            recovery.check_menu_log(x, events, menu)
            first = x(b'M', prompt())
            check(row(b'B31> B0:INFO') not in first, 'minimal ran startup')
            events.extend([b'Minimal boot', b'Checks passed'])
            if ansi:
                events.append(b'ANSI active')
            events.append(b'Starting CCP')
            reply = line(b'stat log', b'Startup log')
            for message in recovery.log_text(events).splitlines():
                at = reply.find(row(message))
                check(at >= 0, 'lost log event '+repr(message))
                reply = reply[at+len(row(message)):]
        elif case == 'config':
            x(b'R', menu)
            check(b'Saved drive map' in x(b'B', menu), 'invalid map accepted')
            x(b'R', recovery.HINT)
            x(b'R', menu)
            check(b'Startup skipped' in x(b'M', prompt()), 'minimal boot did not bypass saved map')
            line(b'config /save', b'Saved. Drive changes take effect at cold boot.')
            x(b'cold\r', recovery.HINT)
            first = x(b'\r', prompt())
            check(first.count(row(b'B31> B0:INFO')) == 1, 'saved drive repair')
        elif case == 'retry':
            x(b'R', menu)
            for key in (b'V', b'M', b'B'):
                check(b'Mapper failed' in x(key, menu), 'missing mapper bypassed')
            # Repair only the disposable raw disk, retaining the same open file.
            with self.boot.open('r+b') as stream:
                stream.write(self.original)
            x(b'V', b'Checks passed\r\n'+b'Stack (hex) 08'+menu)
            first = x(b'B', prompt())
            check(first.count(row(b'B31> B0:INFO')) == 1, 'retry startup count')
        elif case == 'fallback':
            ansi, row = False, bytes
            warning = b'ANSI CRC failed, using basic console'
            check(warning in x(b'\r', prompt()), 'no basic fallback')
            line(b'stat log', warning)
        elif case == 'skip':
            x(b'R', menu)
            x(b'S', recovery.OFF_MENU)
            ansi, row = False, bytes
            check(b'ANSI skipped' in x(b'B', prompt()), 'monitor not suppressed')
            x(b'cold\r', recovery.HINT)
            ansi, row = True, commands.ROW
            x(b'\r', prompt())
            line(b'stat log', b'ANSI active')
        for cmd, message in [(b'big', commands.BIG), (b'xl', b'FILE WILL NOT FIT'), (b'big', commands.BIG)]:
            line(cmd, message)
        x(b'exit\r', b'System halted', b'System halted')


def trial(work, args, source, simulator, case):
    work.mkdir()
    disks = work/'disks'
    shutil.copytree(source, disks)
    boot = disks/'drivea.dsk'
    report = json.loads((source/'map.json').read_text())
    original = boot.read_bytes()
    check(digest(original) == report['boot_sha256'] and
          digest((disks/'driveb.dsk').read_bytes()) == report['data_sha256'], 'image identity')
    if case == 'config':
        start = report['saved_map']['record'] * 128
        boot.write_bytes(original[:start]+bytes(128)+original[start+128:])
    if case == 'bare':
        damaged = bytearray(original)
        for name in ('ccp', 'mapper', 'ansi'):
            if name in report['components']:
                part = report['components'][name]
                offset = part['offset']
                damaged[offset:offset+part['size']] = bytes(part['size'])
        boot.write_bytes(damaged)
        for path in disks.glob('drive?.dsk'):
            if path != boot:
                path.unlink()
    if case in ('retry', 'fallback'):
        part = report['components']['mapper' if case == 'retry' else 'ansi']
        addr = part['offset']
        damaged = bytearray(original)
        damaged[addr:addr+part['size']] = bytes(part['size'])
        boot.write_bytes(damaged)
    changes = {}
    if case == 'live':
        # The normal SUBMIT startup leaves a deleted queue entry and one
        # released record. Prime the same disks once before comparing bytes.
        seed(work, args, report)
        ansi = report['recovery']['variant'] == 'ansi'

        class Prime:
            def exercise(self, x):
                x(b'', recovery.HINT)
                mark = commands.ROW(b'B31> _ ') + commands.ROW(b'B31> ') if ansi else commands.prompt()
                x(b'\r', mark)
                x(b'exit\r', b'System halted', b'System halted')

        console.run_console(work, SimpleNamespace(simulator=simulator), report['split'], 'prime', scenario=Prime())
        changes = {p: p.read_bytes() for p in disks.glob('drive?.dsk')}
    ansi = report['recovery']['variant'] == 'ansi'
    scenario = Session(work, ansi, case, boot, original, report['split'])
    _, trace, _, _ = console.run_console(work, SimpleNamespace(simulator=simulator), report['split'],
                                         case, scenario=scenario)
    check(digest(scenario.transcript) == trace, 'incomplete transcript')
    if args.transcripts and work.name != 'watched':
        folder = args.transcripts / report['recovery']['variant'] / f"abi{report['abi']}" / f"{report['split']:04X}"
        folder.mkdir(parents=True, exist_ok=True)
        (folder/(case+'.bin')).write_bytes(scenario.transcript)
    for path, before in changes.items():
        if path.name == 'driveb.dsk':
            check(before.count(b'B'*128+b'X'*128) == 1, 'ambiguous local file')
            before = before.replace(b'B'*128+b'X'*128, b'B'*128+b'Z'*128)
        check(path.read_bytes() == before, 'unexpected disk contents '+path.name)
    check(boot.read_bytes() == (damaged if case in ('fallback', 'bare') else original), 'raw image changed')
    return trace


def measure(work, report):
    symbols = report['symbols']
    gates, ub, shell = (symbols[name] for name in ('gates', 'bdos', 'ccp'))
    stack = stacks.Stack
    entry = report['entry_guard']
    owners = dict(
        recovery=stack(0, base.RECOVERY_BASE-base.RECOVERY_STACK, base.RECOVERY_BASE),
        cold=stack(0, 128, 256),
        ccp=stack(0, shell['CCP_STACK'], shell['CCP_STKTOP'], 1),
        bdos=stack(0, ub['UB_STACK'], ub['UB_STKTOP'], 1),
        os=stack(0, gates['OSSP']-256, gates['OSSP']),
        boot=stack(0, gates['BOOTSP']-256, gates['BOOTSP']),
        leaf=stack(2, gates['LEAFSP']-256, gates['LEAFSP']),
        fdf=stack(0, 0xd59, 0xd99),
        exchange=stack(None, gates['XSTACK'], gates['XTOP']),
        entry=stack(1, entry, entry+32, 1))
    # Warm handoff selects 4000h, then the shell jump immediately selects
    # its private stack. No push or relative move may use the handoff SP.
    lines = (work/'stack.trace').read_text().splitlines()
    lines = [x for x in lines if not (x.startswith('0 ') and x.endswith(' 0000 4000 L'))]
    peaks, _ = stacks.measure('\n'.join(lines), owners, report['common'])
    events = [tuple(int(x, 16) for x in line.split()) for line in (work/'mapping.trace').read_text().splitlines()]
    banks = sorted({bank for bank, _, _ in events})
    flags = sorted({iff for _, _, iff in events})
    check(banks == [0, 1, 2] and flags == [0], 'mapping or IFF drift')
    check(all(pc >= report['split'] or (bank == 1 and pc == 256) for bank, pc, _ in events[1:]),
          'mapping change in private RAM')
    return dict(peaks=peaks, banks=banks, iff=flags,
                launches=sum(1 for b, pc, _ in events if b == 1 and pc == 256))


class Automatic(integrated.Builder):
    def assemble(self, name, origin, source=None, includes=None, **links):
        if name == 'recovery':
            source = (FIXTURES/'banked-automatic.mac').read_text()
        return super().assemble(name, origin, source, includes, **links)


def control(work, args, source, report, builder_type=Automatic):
    work.mkdir()
    builder = builder_type(args.profile, work, args.assembler, demo=args.demo,
                        separate_mapper=True, recovery=True, monitor=report['recovery']['variant']=='ansi',
                        drive_map=base.LETTERS, saved_media='2=MMF055,3=MMI008,14=MMF055')
    ctl = builder.build(report['abi'], report['split'], 'B0:SUBMIT STARTUP', installable=True)
    original = (source/'drivea.dsk').read_bytes()
    offset = report['components']['recovery']['offset']
    size = report['components']['recovery']['size']
    check(ctl['symbols'] == report['symbols'] and ctl['entry_guard'] == report['entry_guard'] and
          builder.disk[128:offset] == original[128:offset] and
          builder.disk[offset+size:] == original[offset+size:] and builder.disk != original,
          'automatic control changed runtime')
    dest = work/'control'
    shutil.copytree(source, dest)
    (dest/'drivea.dsk').write_bytes(builder.disk)
    ctl['data_sha256'] = report['data_sha256']
    (dest/'map.json').write_text(json.dumps(ctl))
    return dest


def qualify(work, args, source, plain, observer, builder_type=Automatic):
    work.mkdir()
    report = json.loads((source/'map.json').read_text())
    ansi = report['recovery']['variant'] == 'ansi'
    check(report['common'] == 0xf900 and report['shell']['name'] == 'default', 'command profile')
    auto = control(work/'build', args, source, report, builder_type)
    traces = {}
    for case in ['live', 'control', 'minimal', 'retry', 'config', 'bare'] + (['fallback', 'skip'] if ansi else []):
        traces[case] = trial(work/case, args, auto if case == 'control' else source, plain, case)
    watched = work/'watched'
    check(trial(watched, args, source, observer, 'live') == traces['live'], 'observer changed console')
    top = report['entry_guard']+32
    return dict(map_sha256=digest((source/'map.json').read_bytes()), boot=report['boot_sha256'], data=report['data_sha256'],
                automatic=digest((auto/'drivea.dsk').read_bytes()), traces=traces,
                tpa=report['common']-256, free=65536-top, below_proxy=0xfe00-top,
                live=measure(watched, report))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('profile', 'images', 'source', 'demo'):
        parser.add_argument('--'+key, type=Path, required=True)
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    parser.add_argument('--transcripts', type=Path, help='write exact console output by profile and case')
    args = parser.parse_args()
    for key, value in vars(args).items():
        if value is not None:
            setattr(args, key, value.resolve())
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        plain, observer, meta = simulators(root, args.source)
        results = {}
        for variant in ('basic', 'ansi'):
            for abi in (2, 1):
                for split in ('8000', 'C000'):
                    key = f'{variant}/abi{abi}/{split}'
                    print('Checking '+key, file=sys.stderr)
                    with tempfile.TemporaryDirectory() as folder:
                        results[key] = qualify(Path(folder)/'tests', args, args.images/key, plain, observer)
        inputs = [Path(__file__), Path(integrated.__file__), Path(integrated.commands.__file__),
                  Path(base.__file__), stacks.HEADER, stacks.BUILDER,
                  *[base.BANK/name for name in ('character-devices.mac', 'dev.mac', 'device-list.inc')],
                  *[FIXTURES/('banked-'+name) for name in ('automatic.mac', 'list.mac', 'named.mac', 'observe.h')]]
        sources = {str(p.resolve().relative_to(ROOT)): digest(p.read_bytes()) for p in inputs}
        print(json.dumps(dict(simulators=meta, sources=sources, profiles=results), sort_keys=True, indent=2))


if __name__ == '__main__':
    main()
