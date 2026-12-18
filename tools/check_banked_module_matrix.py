#!/usr/bin/env python3
"""Replay the integration matrix with an installed leaf and inject warm faults."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace

import build_banked_modules as modules
import check_banked_modules as guest
import check_banked_packages as packages
import check_banked_monitor_switch as monitor
import check_banked_integration as test
from check_banked_calls import check, digest


class Automatic(test.Automatic, modules.Builder):
    pass


def instrument(work, source):
    # Use a separate simulator for destructive tests. The normal and stack
    # runs never link the fault hook. No change to the guest disk or sources.
    builder = test.stacks.BUILDER
    hook = (test.FIXTURES/'banked-rsx-observer.h').read_text()
    header = test.stacks.HEADER.read_text().replace('    bc_bank = selbnk;', '    bc_bank = selbnk;\n'+hook)
    (work/'cpmsim_stack_trace.h').write_text(header)
    shutil.copyfile(builder, work/builder.name)
    out = work/'fault'
    subprocess.run([sys.executable, '-B', work/builder.name, source, '--output', out],
                   check=True, stdout=subprocess.DEVNULL)
    return Path(json.loads((out/'provenance.json').read_text())['binary'])


class Fault:
    def __init__(self, ansi, second):
        self.ansi, self.second = ansi, second

    def exercise(self, x):
        menu = test.recovery.ANSI_MENU if self.ansi else test.recovery.MENU
        row = test.commands.ROW if self.ansi else bytes
        prompt = row(b'B31> _ ')+row(b'B31> ') if self.ansi else test.commands.prompt()
        x(b'', test.recovery.HINT)
        x(b'\r', prompt)
        if self.second:
            check(row(b'RSX updated') in x(b'RSX OTHER.RSX\r', prompt), 'missing second leaf')
        reply = x(b'count\r', menu)
        check(row(b'01 counter') in reply and b'RSX binding lost' in reply, 'missing warm diagnostic')
        check(b'RSX binding lost' in x(b'L', menu), 'lost recovery event')
        x(b'M', prompt)
        check(row(b'Service unavailable') in x(b'count\r', prompt), 'minimal boot admitted leaf')
        x(b'exit\r', b'System halted', b'System halted')


class Rollback:
    def __init__(self, ansi, name):
        self.ansi, self.name = ansi, name.encode()

    def exercise(self, x):
        row = test.commands.ROW if self.ansi else bytes
        prompt = row(b'B31> _ ')+row(b'B31> ') if self.ansi else test.commands.prompt()
        x(b'', test.recovery.HINT)
        x(b'\r', prompt)
        load = b'RSX '+self.name+b'.RSX'
        for cmd, message in [(load, b'RSX updated'), (b'ROLLBACK', b'Old grant and state intact'),
                             (load+b' R', b'RSX updated'), (b'COUNT', b'03 counter')]:
            check(row(message) in x(cmd+b'\r', prompt), f'rollback: {cmd!r}')
        x(b'exit\r', b'System halted', b'System halted')


def audit(work, args, image, simulator, fault, name, service, files):
    root = work/('watch'+str(fault))
    shutil.copytree(image, root/'disks')
    report = json.loads((image/'map.json').read_text())
    guest.add(root, args, report, files)
    check((root/'diskdefs').read_bytes() == (guest.SDK/'diskdefs').read_bytes(), 'SDK disk format drift')
    info = report['rsx']
    watch = [info[n] for n in ('directory', 'OPENED', 'GRANT', 'XGRANT')]
    if fault in (5, 6):
        watch[0] = info['precommit']
    elif fault == 7:
        slot = report['components']['ansi']
        start = slot['offset']
        data = (root/'disks/drivea.dsk').read_bytes()[start:start+slot['size']]
        desc = bytes([84, 67, 2, 8, 24, 80, 15, 2])
        check(data.count(desc) == 1, 'ambiguous TCAP descriptor')
        watch[0] = slot['address']+data.index(desc)
    elif fault > 2:
        # Damage the idle neighbour while the first provider has just run.
        watch[0] += info['stride']
    watch.append(info['kind'])
    (root/'rsx-watch.cfg').write_text(str(fault)+' '+' '.join(f'{n:x}' for n in watch))
    ansi = report['recovery']['variant'] == 'ansi'
    if fault in (5, 6):
        session = Rollback(ansi, name)
    elif fault:
        session = Fault(ansi, fault in (3, 4))
    else:
        session = guest.Scenario('hot', ansi, name, service)
    _, trace, _, _ = test.console.run_console(root, SimpleNamespace(simulator=simulator),
                                          report['split'], 'watch', scenario=session)
    events = (root/'rsx-watch.log').read_text().splitlines()
    if fault in (5, 6):
        address = '334c' if fault == 5 else '3380'
        check(events == ['call 324c', 'candidate '+address, 'call 324c', 'call 334c'],
              f'candidate consumed a slot or lost the previous binding: {events}')
    elif fault:
        target = watch[0] if fault & 1 else (0x324c if fault == 2 else 0x334c)
        expected = ['call 324c', f'fault {target:04x}', 'dispatch closed']
        if fault == 7:
            expected.append('raw recovery')
        check(events == expected, f'fault trace {events}')
    else:
        check('call 324c' in events and 'call 334c' in events, 'replacement did not move')
    return dict(trace=trace, events=events)


def measure_changes(args, image, plain, observer, carriers):
    report = json.loads((image/'map.json').read_text())
    results = {}
    for mode in ('monitor', 'group', 'capacity', 'overlap'):
        traces = []
        for simulator in (plain, observer):
            runtime = SimpleNamespace(**vars(args), simulator=simulator)
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                if mode == 'monitor':
                    session = monitor.trial(root, image, runtime)
                else:
                    session = packages.trial(root, image, carriers, mode, runtime)
                traces.append(session['trace'])
                if simulator == observer:
                    results[mode] = test.measure(root, report)
                    results[mode]['trace'] = session['trace']
        check(traces[0] == traces[1], mode+' observer changed console')
    return results


def inventory(work, report):
    """Cross-check the build reservations with the observed physical MMU."""
    layout = report['memory']
    split = report['split']
    private = layout['private_banks']
    check([(r['bank'], r['start'], r['end']) for r in private] ==
          [(b, 0, split) for b in range(3)], 'duplicate or missing bank reservation')
    check([r['owner'] for r in private] == ['system', 'application', 'resident services']
          and not layout['spare_banks'] and not layout['firmware_exclusions'], 'bank owners')
    check([(r['start'], r['end']) for r in layout['shared']] ==
          [(split, 0xf900), (0xf900, 65536)], 'shared RAM overlap or gap')
    check(layout['private_bytes'] == 3*split and layout['shared_bytes'] == 65536-split
          and layout['ram_bytes'] == 65536+2*split, 'shared RAM counted more than once')
    check(layout['tpa_private'] == split-256 and layout['tpa_shared'] == 0xf900-split
          and layout['tpa_private']+layout['tpa_shared'] == 63488, 'TPA changed')
    readings = [tuple(map(int, row.split())) for row in (work/'inventory.trace').read_text().splitlines()]
    check(len(readings) >= 2 and all(count == 1 for count, _ in readings[:-1])
          and readings[-1] == (3, split), f'unexpected MMU allocation {readings}')
    events = [tuple(int(x, 16) for x in row.split())
              for row in (work/'mapping.trace').read_text().splitlines()]
    check({bank for bank, _, _ in events} == {0, 1, 2}, 'selected bank set')
    # Every observed entry into the service bank must return to its caller.
    returns = 0
    for i, (bank, pc, _) in enumerate(events):
        if bank == 2:
            check(0 < i < len(events)-1 and events[i-1][0] == events[i+1][0] == 0,
                  f'service bank did not restore bank 0 near {pc:04X}')
            returns += 1
    launches = sum(bank == 1 and pc == 256 for bank, pc, _ in events)
    check(launches >= 2 and returns, 'missing transient or service activity')
    return dict(allocated=readings[-1][0], split=split, launches=launches, service_returns=returns)


def run(work, args, image, plain, observer, diagnostic):
    report = json.loads((image/'map.json').read_text())
    sdk = work/'developer'
    name, service = guest.independent(sdk, image, args.assembler)
    installed = work/'installed'
    shutil.copytree(image, installed)
    boot = installed/'drivea.dsk'
    shutil.copyfile(sdk/'cold.dsk', boot)
    report['boot_sha256'] = digest(boot.read_bytes())
    (installed/'map.json').write_text(json.dumps(report, sort_keys=True, indent=2)+'\n')
    # The automatic reader must run with the same cold configuration.
    class Control(Automatic):
        def build(self, *a, **kw):
            result = super().build(*a, **kw)
            self.disk[349*128:350*128] = (sdk/'cold.rsx').read_bytes()
            result['boot_sha256'] = digest(self.disk)
            return result

    result = test.qualify(work/'sessions', args, installed, plain, observer, Control)
    result['memory'] = report['memory']
    result['no_spare'] = {'live': inventory(work/'sessions/watched', report)}
    for case in ('minimal', 'retry'):
        watched = work/('watch-'+case)
        runtime = SimpleNamespace(**dict(vars(args), transcripts=None))
        trace = test.trial(watched, runtime, installed, observer, case)
        check(trace == result['traces'][case], case+' observer changed console')
        result['no_spare'][case] = inventory(watched, report)
    files = guest.test_files(work, args, sdk, name, service)
    other = 'IDLE' if service != 'IDLE' else 'REST'
    subprocess.run([sys.executable, '-B', 'leaf.py', 'pack', 'SECOND', other,
                    'leaf.bin', 'other.rsx', '--fixup', '1'], cwd=sdk, check=True)
    files['OTHER.RSX'] = (sdk/'other.rsx').read_bytes()
    for mode in (1, 2, 3, 4):
        result['fault'+str(mode)] = audit(work, args, installed, diagnostic, mode, name, service, files)
    if report['recovery']['variant'] == 'ansi':
        result['tcap_fault'] = audit(work, args, installed, diagnostic, 7, name, service, files)
    fixture = (test.FIXTURES/'banked-rollback.mac').read_text().replace('TICK', service)
    code, labels = guest.assemble(work, args.assembler, 'rollback', fixture, 256)
    check(labels['IMAGE'] == len(code)+256, 'rollback carrier placement')
    files['ROLLBACK.COM'] = code + (sdk/'hot.rsx').read_bytes()
    for mode in (5, 6):
        result['rollback'+str(mode)] = audit(work, args, image, diagnostic, mode, name, service, files)
    result['placement'] = audit(work, args, image, diagnostic, 0, name, service, files)
    return result


if __name__ == '__main__':
    witness = test.FIXTURES/'banked-inventory.h'
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('profile', 'source', 'images', 'demo', 'transcripts'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    args = parser.parse_args()
    for key, value in vars(args).items():
        setattr(args, key, value.resolve())
    results = {}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        plain, observer, meta = test.simulators(root, args.source, witness.read_text())
        diagnostic = instrument(root, root/'z80pack')
        carriers = packages.fixtures(root, args)
        for path in sorted(args.images.glob('*/abi*/*/map.json'), reverse=True):
            key = str(path.parent.relative_to(args.images))
            print('Replaying '+key, file=sys.stderr)
            with tempfile.TemporaryDirectory() as trial:
                results[key] = run(Path(trial), args, path.parent, plain, observer, diagnostic)
            results[key]['changes'] = measure_changes(args, path.parent, plain, observer, carriers)
    check(set(results) == guest.expected_profiles(), 'missing profiles')
    inputs = [witness, Path(__file__), Path(test.__file__), Path(guest.__file__), Path(modules.__file__),
              test.FIXTURES/'banked-rsx-observer.h', test.FIXTURES/'banked-retire.mac',
              test.FIXTURES/'banked-overlap.mac',
              test.FIXTURES/'banked-rollback.mac', test.FIXTURES/'banked-monitor.mac',
              Path(monitor.__file__), Path(packages.__file__), guest.SDK/'crc.mac', guest.SDK/'crc-client.mac',
              guest.SDK/'diskdefs', guest.SDK/'leaf.py', guest.SDK/'counter.mac', guest.SDK/'client.mac']
    sources = {str(file.resolve().relative_to(guest.ROOT)): digest(file.read_bytes()) for file in inputs}
    print(json.dumps(dict(profiles=results, simulators=meta, sources=sources), indent=2, sort_keys=True))
